"""Offline dispatch tests against a synthetic Sapo order feed and SQLite."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

import scm_partner_orders as dispatch
from scm_identity import Stop
import scm_winpay
import test_scm_winpay
from test_scm_ledger import emit, iso


class OrderFeed(test_scm_winpay.Fake):
    def __init__(self,orders):
        super().__init__()
        self.orders=orders
        self.calls=[]
        self.scans=[]
        self.after=None

    def _find_orders(self,c,n,page,fields):
        assert 'shipping_address' not in fields
        self.scans.append(page)
        rows=[{k:deepcopy(v) for k,v in o.items() if k in fields.split(',')}
              for o in self.orders[(page-1)*n:page*n]]
        if self.after:self.after()
        return rows

    def read(self,c,path,**kw):
        self.calls.append((path,kw))
        if path=='orders.json':return dict(orders=deepcopy(self.orders))
        for o in self.orders:
            if path=='orders/'+str(o['id'])+'.json':
                if 'fields' not in kw:return dict(order=deepcopy(o))
                return dict(order={k:deepcopy(v) for k,v in o.items() if k in kw['fields'].split(',')})
        raise ValueError('never leak provider body')

    def post(self,*a,**kw):raise AssertionError('A warehouse task must not create Sapo orders')
    def put(self,*a,**kw):raise AssertionError('A warehouse task must not change Sapo orders')


class PartnerInbox(unittest.TestCase):
    cid='44'

    def setUp(self):
        test_scm_winpay.seller.Desk.setUp(self)
        self.line=dict(product_id=1001,variant_id=991,sku='SCM-SP-1',price='35000.00',
                       variant_title='Trắng',quantity=2,fulfillment_status=None)
        self.other=dict(product_id=1122,variant_id=992,sku='SCM-SP-1',price=123456,quantity=4,
                        name='PRIVATE ITEM',variant_title='PRIVATE LABEL',fulfillment_status='fulfilled')
        self.order=dict(id=1401,name='#1012',currency='VND',source_name='web',
                        financial_status='paid',created_on=iso(self.t-60),paid_on=iso(self.t-10),
                        closed_on=None,cancelled_on=None,fulfillment_status=None,
                        line_items=[self.line],shipping_lines=[dict(title='Giao hàng')],
                        note='PRIVATE NOTE',customer=dict(email='SECRET EMAIL'),
                        total_price='824984',shipping_address=dict(name='Buyer A',phone='0900000000',
                        address1='2 Phố Mới',province='Hà Nội',email='SECRET ADDRESS'))
        self.provider=self.engine.provider=OrderFeed([self.order])
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,active) VALUES(?,1)",self.cid)
            tx.do("INSERT INTO scma_partner(cid,active) VALUES('45',1)")
            tx.do("""INSERT INTO scma_partner_product
                     (cid,opkey,digest,token,pid,name,price,created,stage,variants)
                     VALUES(?,?,?,?,?,?,?,?,?,?)""",self.cid,'a','abc','def','1001','Toploader',
                     35000,self.t-120,'published',json.dumps({'991':'SCM-SP-1'}))

    def row(self):return dispatch.inbox(self.engine,self.cid)['orders'][0]

    def move(self,state,oid='1401',cid=None):
        return dispatch.change(self.engine,cid or self.cid,dict(id=oid,state=state,payment='paid',cid=self.cid))

    def add_seller(self):
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner_single(cid) VALUES('45')")
            tx.do("""INSERT INTO scma_partner_product
                     (cid,opkey,digest,token,pid,name,price,created,stage,variants)
                     VALUES(?,?,?,?,?,?,?,?,?,?)""",'45','b','abc','ghi','1003','Thẻ số 5',
                     50000,self.t-120,'published',json.dumps({'993':'SCM-5'}))
        self.order['line_items']+=[dict(product_id=1003,variant_id=993,sku='SCM-5',price=50000,quantity=1),
                                    self.other]

    def test_one_scan_for_mixed_checkout_independent_acceptance_and_shipping(self):
        self.add_seller()
        self.assertEqual(dispatch.dispatch(self.engine),2)
        self.assertEqual(self.provider.scans,[1])
        self.assertFalse(self.provider.calls)
        with self.db.tx() as tx:
            tasks=dispatch.owner_summary(tx)
            self.assertEqual([(r['cid'],r['id'],r['state'],r['mixed']) for r in tasks],
                             [('44','1401','new',True),('45','1401','new',True)])
        self.move('accepted',cid='45')
        self.assertIsNone(self.row()['recipient'])
        self.assertNotIn('Thẻ số 5',str(self.row()))
        second=dispatch.inbox(self.engine,'45')['orders'][0]
        self.assertEqual(second['lines'],[dict(name='Thẻ số 5',price=50000,variant='',quantity=1)])
        self.assertNotRegex(str(second),'PRIVATE|SECRET|Toploader|35000|824984')
        self.assertIsNone(second['recipient'])
        self.assertRaisesRegex(Stop,'changed',self.move,'packed')
        self.move('packed',cid='45')
        self.move('sent',cid='45')
        self.provider.calls.clear()
        self.provider.scans.clear()
        dispatch.dispatch(self.engine)
        self.assertTrue(self.provider.scans==[1] and not self.provider.calls)
        self.assertEqual(dispatch.inbox(self.engine,'45')['newCount'],0)
        self.assertEqual(dispatch.inbox(self.engine,'44')['newCount'],1)
        with self.db.tx() as tx:
            rows=tx.rows('SELECT * FROM scma_partner_dispatch')
            self.assertEqual({r['cid']:r['state'] for r in rows},{'44':'new','45':'sent'})
            self.assertNotRegex(str(rows),'PRIVATE|SECRET|Buyer A|0900000000|Toploader|Thẻ số 5')

    def test_dispatch_no_remote_if_idle_and_rechecks_revocation_without_blocking_other_tasks(self):
        with self.db.tx() as tx:tx.do("UPDATE scma_partner SET active=0")
        self.assertEqual(dispatch.dispatch(self.engine),0)
        self.assertFalse(self.provider.scans)
        self.add_seller()
        with self.db.tx() as tx:tx.do("UPDATE scma_partner SET active=1")
        def revoke_one():
            with self.db.tx() as tx:tx.do("UPDATE scma_partner SET active=0 WHERE cid='44'")
        self.provider.after=revoke_one
        dispatch.dispatch(self.engine)
        self.assertEqual(self.provider.scans,[1])
        with self.db.tx() as tx:
            self.assertEqual([r['cid'] for r in dispatch.owner_summary(tx)],['45'])
        self.assertRaisesRegex(Stop,'forbidden',self.row)
        self.assertRaisesRegex(Stop,'forbidden',self.move,'accepted')
        self.move('accepted',cid='45')
        self.assertEqual(dispatch.dispatch(self.engine),1)

    def test_background_deduplicates_old_orders_and_does_not_need_addresses_or_bank_details(self):
        self.add_seller()
        self.order['paid_on']=None
        dispatch.dispatch(self.engine)
        self.assertFalse(self.provider.calls)
        with patch.object(self.provider,'_find_orders',return_value=[]):
            dispatch.dispatch(self.engine)
        self.assertEqual(self.provider.calls,[('orders/1401.json',dict(fields=dispatch.FIELDS))])
        self.assertRaisesRegex(Stop,'changed',self.move,'accepted')
        self.assertRaisesRegex(Stop,'changed',self.move,'accepted','1401','45')
        # Disappearance of a previous order must not prevent the next dispatch.
        self.provider.orders=[dict(self.order,id=1402,name='#1013',paid_on=iso(self.t-5))]
        dispatch.dispatch(self.engine)
        with self.db.tx() as tx:
            self.assertEqual({r['cid'] for r in dispatch.owner_summary(tx) if r['id']=='1402'},{'44','45'})

    def test_split_dispatch_private_and_cannot_guess_or_skip(self):
        self.order['line_items'].append(self.other)
        self.order['fulfillment_status']='partial'
        self.assertRaisesRegex(Stop,'forbidden',self.move,'accepted')
        self.assertFalse(self.provider.calls)
        row=self.row()
        self.assertTrue(row['actionable'] and row['mixed'])
        self.assertEqual(row['lines'],[dict(name='Toploader',variant='Trắng',price=35000,quantity=2)])
        self.assertNotRegex(json.dumps(row),'SECRET|PRIVATE|Buyer A|824984|123456')
        self.assertFalse(self.provider.calls)
        self.assertEqual(dispatch.inbox(self.engine,'45')['orders'],[])
        self.assertRaisesRegex(Stop,'forbidden',self.move,'accepted','1401','45')
        self.assertRaisesRegex(Stop,'changed',self.move,'sent')
        self.assertEqual(self.move('accepted'),self.move('accepted'))
        self.provider.calls.clear()
        index=dispatch.inbox(self.engine,self.cid,recipients=False)
        self.assertIsNone(index['orders'][0]['recipient'])
        self.assertNotRegex(json.dumps(index),'Buyer A|0900000000|SECRET|PRIVATE')
        self.assertFalse(self.provider.calls)
        row=self.row()
        self.assertIsNone(row['recipient'])
        self.assertNotRegex(str(row),'Buyer A|0900000000|Phố Mới')
        self.assertNotRegex(json.dumps(row),'SECRET|PRIVATE|824984|123456')
        self.move('packed')
        self.assertRaisesRegex(Stop,'changed',self.move,'kept')
        self.move('sent')
        self.assertIsNone(self.row()['recipient'])
        with self.db.tx() as tx:
            summary=dispatch.owner_summary(tx)
            self.assertEqual(summary[0]['state'],'sent')
            self.assertTrue(summary[0]['mixed'])
            self.assertNotRegex(json.dumps(tx.rows('SELECT * FROM scma_partner_dispatch')),
                                'SECRET|PRIVATE|Buyer A|0900000000|824984')
        self.assertEqual(dispatch.inbox(self.engine,self.cid)['newCount'],0)

    def test_stack_never_needs_customer_and_only_after_payment(self):
        self.order.update(shipping_lines=[dict(title='Keep Stack tại cửa hàng')],paid_on=None,financial_status='pending')
        self.assertEqual(self.row()['payment'],'pending')
        self.assertRaisesRegex(Stop,'changed',self.move,'accepted')
        self.order.update(paid_on=iso(self.t),financial_status='paid')
        self.move('accepted')
        self.assertIsNone(self.row()['recipient'])
        self.move('packed')
        self.assertRaisesRegex(Stop,'changed',self.move,'sent')
        self.move('kept')
        self.assertFalse(self.row()['actionable'])
        self.assertTrue(all('shipping_address' not in q['fields'] for _,q in self.provider.calls))

    def test_missing_nested_list_projection_and_line_fulfilled(self):
        with patch.object(self.provider,'_find_orders',return_value=[dict(id=1401)]):
            self.assertEqual(self.row()['payment'],'paid')
        self.move('accepted')
        self.line['fulfillment_status']='fulfilled'
        row=self.row()
        self.assertFalse(row['actionable'])
        self.assertIsNone(row['recipient'])
        self.assertRaisesRegex(Stop,'changed',self.move,'packed')

    def test_missing_projection_time_requires_fresh_order_only_for_owned_items(self):
        read=self.provider.read
        def omit(c,path,**kw):
            data=read(c,path,**kw)
            if 'fields' in kw:data['order'].pop('paid_on',None)
            return data
        rows=[dict(self.order,paid_on=None),dict(self.order,id=2212,paid_on=None,line_items=[self.other])]
        with patch.object(self.provider,'_find_orders',return_value=rows),patch.object(self.provider,'read',side_effect=omit):
            row=self.row()
            self.assertEqual(row['payment'],'paid')
            self.assertIsNone(row['recipient'])
            self.assertEqual(self.provider.calls[-1],('orders/1401.json',{}))
            self.order.update(financial_status='pending',paid_on=None)
            self.assertEqual(self.row()['payment'],'pending')

    def test_missing_full_time_requires_authenticated_qr_and_rechecks_before_contact(self):
        _,_,o,rows=emit('test',order='1401',t=self.t-60)
        self.order.update(gateway=o['gateway'],total_price='90000',paid_on=None)
        rows[0]['amount']=90000
        read=self.provider.read
        def receipt(c,path,**kw):
            if path.endswith('/transactions.json'):return dict(transactions=rows)
            return read(c,path,**kw)
        with patch.object(self.provider,'read',side_effect=receipt):
            self.assertTrue(self.row()['actionable'])
            self.move('accepted')
            self.assertIsNone(self.row()['recipient'])
            sale=rows[0]
            for delta in (dict(amount=1),dict(receipt={}),dict(user_id=12),dict(order_id=99),
                          dict(created_on=iso(self.t+60)),dict(kind='refund'),dict(test=True)):
                rows[0]=dict(sale,**delta)
                row=self.row()
                self.assertIsNone(row['recipient'])
                self.assertFalse(row['actionable'])
                self.assertRaisesRegex(Stop,'changed',self.move,'packed')

    def test_never_route_old_or_unbound_items_or_mismatches(self):
        for delta in (dict(variant_id=992),dict(product_id=999),dict(sku='foreign'),
                      dict(variant_id=None),dict(quantity=0),dict(price='-1')):
            self.order['line_items']=[dict(self.line,**delta)]
            self.assertEqual(dispatch.inbox(self.engine,self.cid)['orders'],[])
        self.order.update(line_items=[self.line],created_on=iso(self.t-121))
        self.assertEqual(dispatch.inbox(self.engine,self.cid)['orders'],[])
        self.order.update(created_on=iso(self.t-50))
        with self.db.tx() as tx:tx.do("UPDATE scma_partner_product SET stage='uploading'")
        self.assertEqual(dispatch.inbox(self.engine,self.cid)['orders'],[])

    def test_provider_revalidation_and_revocation_during_request(self):
        self.row()
        self.move('accepted')
        for fields in (dict(refunds=[dict(id=1)]),dict(fulfillment_status='fulfilled'),
                       dict(cancelled_on=iso(self.t)),dict(closed_on=iso(self.t)),dict(paid_on=None),
                       dict(shipping_lines=[dict(title='unknown')]),dict(line_items=[dict(self.line,quantity=1)])):
            self.provider.orders=[dict(self.order,**fields)]
            row=self.row()
            self.assertFalse(row['actionable'])
            self.assertIsNone(row['recipient'])
            self.assertRaisesRegex(Stop,'changed',self.move,'packed')
        self.provider.orders=[self.order]
        def revoke():
            with self.db.tx() as tx:tx.do("UPDATE scma_partner SET active=0")
        self.provider.after=revoke
        self.assertRaises(Stop,self.row)
        self.assertRaises(Stop,self.move,'packed')

    def test_older_assignments_and_safe_http_errors(self):
        self.provider.orders=[dict(self.order,id=111+i,line_items=[self.other]) for i in range(6)]+[self.order]
        with patch.object(dispatch,'BATCH',2):
            self.assertTrue(dispatch.inbox(self.engine,self.cid)['more'])
            self.assertEqual(dispatch.inbox(self.engine,self.cid,2)['orders'][0]['id'],'1401')
            self.assertEqual(self.row()['id'],'1401')
        self.provider.orders=[]
        self.assertRaisesRegex(Stop,'orders_unavailable',self.move,'accepted')


class PartnerAuction(unittest.TestCase):
    start=test_scm_winpay.Payment.start
    call=test_scm_winpay.Payment.call

    def test_two_singles_sellers_separate_winning_and_retail_lines(self):
        test_scm_winpay.Payment.setUp(self)
        o,rows=test_scm_winpay.Payment.rows(self,stack=True,retail=35000)
        o.update(name='#501',closed_on=None,fulfillment_status=None)
        o['line_items'][1].update(product_id=98,sku='SCM-SINGLE-1')
        with self.db.tx() as tx:
            for cid in ('44','45'):
                tx.do("INSERT INTO scma_partner(cid,active) VALUES(?,1)",cid)
                tx.do("INSERT INTO scma_partner_single(cid) VALUES(?)",cid)
            tx.do("INSERT INTO scma_partner_lot(cid,lot) VALUES('44',?)",self.lot)
            tx.do("""INSERT INTO scma_partner_product
                     (cid,opkey,digest,token,pid,name,price,created,stage,variants)
                     VALUES(?,?,?,?,?,?,?,?,?,?)""",'45','a','abc','def','98','Card 5',
                     35000,self.t-120,'published',json.dumps({'99':'SCM-SINGLE-1'}))
        scm_winpay.record(self.db,self.lot,'501',o,rows)
        with patch.object(self.api,'_find_orders',wraps=self.api._find_orders) as scan:
            self.assertEqual(dispatch.dispatch(self.engine),2)
            self.assertEqual(scan.call_count,1)
        with self.db.tx() as tx:
            self.assertEqual({a['cid'] for a in dispatch.owner_summary(tx)},{'44','45'})
        dispatch.change(self.engine,'44',dict(id='501',state='accepted'))
        for cid,name,state in [('44',self.fields['title'],'accepted'),('45','Card 5','new')]:
            task=dispatch.inbox(self.engine,cid)['orders'][0]
            self.assertEqual([line['name'] for line in task['lines']],[name])
            self.assertEqual(task['state'],state)
            self.assertTrue(task['actionable'] and task['mixed'])
            self.assertIsNone(task['recipient'])

    def test_combined_retail_and_auction_wait_for_order_binding(self):
        test_scm_winpay.Payment.setUp(self)
        o,rows=test_scm_winpay.Payment.rows(self,stack=False,retail=35000)
        o.update(name='#501',closed_on=None,fulfillment_status=None,
                 shipping_address=dict(name='Buyer A',phone='0900000000',address1='1 Phố Mới'))
        o['line_items'][1].update(product_id=98,sku='SCM-SP-1')
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,active) VALUES('44',1)")
            tx.do("INSERT INTO scma_partner_lot(cid,lot) VALUES('44',?)",self.lot)
            tx.do("""INSERT INTO scma_partner_product
                     (cid,opkey,digest,token,pid,name,price,created,stage,variants)
                     VALUES(?,?,?,?,?,?,?,?,?,?)""",'44','a','abc','def','98','Toploader',
                     35000,self.t-120,'published',json.dumps({'99':'SCM-SP-1'}))
        self.assertFalse(dispatch.inbox(self.engine,'44',recipients=False)['orders'])
        with self.db.tx() as tx:self.assertFalse(dispatch.owner_summary(tx))
        scm_winpay.record(self.db,self.lot,'501',dict(o,financial_status='pending',paid_on=None),[])
        self.assertFalse(dispatch.inbox(self.engine,'44')['orders'][0]['actionable'])
        scm_winpay.record(self.db,self.lot,'501',o,rows)
        item=dispatch.inbox(self.engine,'44')['orders'][0]
        self.assertTrue(item['actionable'])
        self.assertEqual(len(item['lines']),2)
        self.assertFalse(item['mixed'])
        self.assertEqual(item['route'],'direct')
        dispatch.change(self.engine,'44',dict(id='501',state='accepted'))
        self.assertIsNone(dispatch.inbox(self.engine,'44',recipients=False)['orders'][0]['recipient'])
        self.assertIsNone(dispatch.inbox(self.engine,'44')['orders'][0]['recipient'])

        import scm_direct
        dispatch.change(self.engine,'44',dict(id='501',state='packed'))
        data=dict(op='directAddress',id='501',confirm='directAddress')
        self.assertEqual(scm_direct.handle(self.engine,'44',data)['name'],'Buyer A')
        self.api.orders=[dict(o,customer_id=1337)]
        self.assertRaises(Stop,scm_direct.handle,self.engine,'44',data)

    def test_no_winner_details_until_verified_and_bound_to_same_order(self):
        test_scm_winpay.Payment.setUp(self)
        o,rows=test_scm_winpay.Payment.rows(self,stack=False)
        o.update(name='#501',closed_on=None,fulfillment_status=None)
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,active) VALUES('44',1)")
            tx.do("INSERT INTO scma_partner_lot(cid,lot) VALUES('44',?)",self.lot)
        self.assertFalse(dispatch.inbox(self.engine,'44')['orders'])
        scm_winpay.record(self.db,self.lot,'501',o,rows)
        self.api.orders=[dict(o,id=999),o]
        orders=dispatch.inbox(self.engine,'44')['orders']
        self.assertEqual([x['id'] for x in orders],['501'])
        self.assertEqual(orders[0]['payment'],'paid')
        self.assertEqual(orders[0]['lines'][0]['name'],self.fields['title'])
        self.assertNotIn('SCM-WIN-',json.dumps(orders))
