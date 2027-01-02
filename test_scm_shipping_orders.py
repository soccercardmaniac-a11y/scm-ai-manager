"""Offline order projections and shipment gates. No live Sapo traffic."""
import json
import unittest
from unittest.mock import patch

import scm_direct
import scm_intake
import scm_partner_orders as partner
import scm_shipping_orders as shipping
import test_scm_partner_orders as fixtures
import test_scm_winbatch as wins
from scm_identity import Stop
from test_scm_ledger import emit, iso


class ShippingOrders(unittest.TestCase):
    cid='44'
    move=fixtures.PartnerInbox.move

    def setUp(self):
        fixtures.PartnerInbox.setUp(self)
        self.order.update(customer=dict(id=222,first_name='An',last_name='Bùi',phone='0900111222',
                         email='SECRET',default_address={'address1':'PRIVATE'}),total_discounts=0,refunds=[])
        self.line['requires_shipping']=True
        self.retail=dict(self.line,product_id=4444,variant_id=1112,sku='SCM-BOX',title='Box',
                         properties=[{'name':'PRIVATE'}])
        self.order['line_items']=[self.retail]

    def show(self,order=None,*,full=False):
        with self.db.tx() as tx:
            return (shipping.verify if full else shipping.summary)(tx,self.order if order is None else order,self.t)

    def test_minimal_feed_uses_one_page_and_excludes_unbound(self):
        self.provider.orders=[dict(self.order,id=i) for i in range(1,102)]
        self.provider.orders[0]['customer_id']='223'
        self.provider.orders[1]['source_name']='pos'
        rows,more=shipping.recent(self.engine)
        self.assertTrue(more)
        self.assertEqual(len(rows),98)
        self.assertNotRegex(json.dumps(rows),'PRIVATE|SECRET|Buyer A|0900000000|0900111222|shipping_address')
        self.assertEqual(self.show(rows[0])['label'],'Bùi An · •••• 1222')
        rows,more=shipping.recent(self.engine,2)
        self.assertFalse(more)
        self.assertEqual(len(rows),1)
        self.assertEqual(self.provider.scans,[1,2])
        self.assertFalse(self.provider.calls)
        self.assertRaises(Stop,shipping.recent,self.engine,True)
        self.assertRaises(Stop,shipping.recent,self.engine,0)

    def test_order_list_partial_projection_fallback_and_no_contact(self):
        with patch.object(self.provider,'_find_orders',return_value=[{'id':1401}]):
            rows,more=shipping.recent(self.engine)
        self.assertFalse(more)
        self.assertEqual(self.provider.calls[0][0],'orders.json')
        self.assertEqual(self.show(rows[0]),self.show())
        self.assertRaises(Stop,self.show,rows[0],full=True)
        self.assertNotRegex(json.dumps(rows),'PRIVATE|SECRET|Buyer A|0900000000|0900111222')
        with patch.object(self.provider,'_find_orders',side_effect=ValueError('PRIVATE')):
            self.assertRaisesRegex(Stop,'orders_unavailable',shipping.recent,self.engine)

    def test_empty_success_retries_the_plain_page_without_disclosing_order_details(self):
        counts={}
        with patch.object(self.provider,'_find_orders',return_value=[]), patch.object(
              self.provider,'read',side_effect=[dict(orders=[]),dict(orders=[self.order])]) as read:
            rows,more=shipping.recent(self.engine,diagnostics=counts)
            self.assertEqual(read.call_args.kwargs,dict(limit=100,page=1))
        self.assertFalse(more)
        self.assertEqual(self.show(rows[0])['state'],'ready')
        self.assertEqual(counts['plain'],(1,1,1,1))
        self.assertNotRegex(json.dumps([counts,rows]),'PRIVATE|SECRET|Buyer A|0900000000|0900111222|shipping_address')

    def test_new_qr_expiry_is_projected_only_for_retail(self):
        from scm_bank import GATEWAY
        from scm_evidence import instant
        self.assertTrue(self.show()['paid'])
        checkout=dict(self.order,financial_status='pending',paid_on=None,gateway=GATEWAY)
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_retail_policy VALUES(1,1)')
        projected=shipping._project(checkout)
        self.assertEqual(self.show(projected)['paymentDue'],instant(checkout['created_on'])+900)
        projected['line_items'][0]['sku']='SCM-WIN-X'
        self.assertNotIn('paymentDue',self.show(projected))

    def test_paid_retail_fresh_label_only_and_no_double_sending(self):
        row=self.show()
        self.assertEqual((row['id'],row['customer'],row['number'],row['kind'],row['state']),
                         ('o1401','222','#1012','ship','ready'))
        self.assertEqual(row['lines'],[dict(name='Box',variant='Trắng',quantity=2)])
        self.assertNotRegex(str(row),'PRIVATE|SECRET|Buyer A|0900000000|0900111222')
        full=self.show(full=True)
        self.assertEqual(full.pop('recipient'),dict(name='Buyer A',phone='0900000000',address='2 Phố Mới, Hà Nội'))
        self.assertEqual(row,full)
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_outbound VALUES('1401','111',?,'SPX0001')",self.t)
        self.assertEqual(self.show()['tracking'],'SPX0001')
        self.assertEqual(self.show()['state'],'sent')
        self.assertRaises(Stop,self.show,full=True)

    def test_already_fulfilled_sapo_tracking_is_display_only(self):
        self.order.update(fulfillment_status='fulfilled',
                          fulfillments=[dict(status='success',tracking_number='SPX1201',address='PRIVATE')])
        rows,_=shipping.recent(self.engine)
        self.assertEqual(self.show(rows[0])['tracking'],'SPX1201')
        self.assertNotIn('PRIVATE',str(rows))
        self.assertEqual(self.show()['state'],'sent')
        self.assertRaises(Stop,self.show,full=True)
        self.order['fulfillments'][0]['tracking_number']='https://invalid.example'
        self.assertEqual(self.show()['tracking'],'')

    def test_carrier_projection_only(self):
        f=dict(status='success',shipment_status='pending',tracking_company='Chuẩn',
               tracking_number='SPXVN00000000000C',order_id=self.order['id'])
        self.order.update(fulfillment_status='fulfilled',fulfillments=[f])
        self.assertEqual(shipping._project(self.order)['_stage'],'')
        self.assertEqual(shipping._project(self.order)['_carrier'],'SPX Express')
        for key in ('shipping_status','delivery_status','tracking_status'):
            f[key]='delivering'
            self.assertEqual(shipping._project(self.order)['_stage'],'transit')
            self.assertEqual(shipping.shipment_stage(self.order),'')
            del f[key]
        f.update(order_id=987654321,shipment_status='delivered')
        self.assertEqual(shipping._project(self.order)['_stage'],'')
        self.assertEqual(shipping._project(self.order)['_tracking'],'')

    def test_sapo_shared_parcel_delivery_progress(self):
        import scm_shipping as desk
        code='SPXVN00000000000C'
        label=dict(status='success',order_id=self.order['id'],tracking_company='Chuẩn',tracking_number=code)
        row=dict(customer='222',state='sent',tracking=code)
        for raw,phase in [('pending','packing'),('picked_up','transit'),('delivering','transit'),
                          ('delivered','delivered'),('returning','returning'),('returned','returned')]:
            o=dict(self.order,fulfillment_status='fulfilled',fulfillments=[dict(label,shipment_status=raw)])
            rows=[dict(row),dict(row,state='ready',booked=True),dict(row,customer='333')]
            with self.db.tx() as tx:
                desk._milestones(tx,rows,[shipping._project(o)])
            self.assertEqual([r['shipmentPhase'] for r in rows],[phase,phase,'packing'])
            self.assertEqual([r.get('lastMile',False) for r in rows],[raw=='delivering']*2+[False])
            self.assertEqual([r['state'] for r in rows],['sent','ready','sent'])

    def test_spx_links_use_valid_code_and_never_forward_sapo_urls(self):
        self.order.update(fulfillment_status='fulfilled',fulfillments=[dict(status='success',
              tracking_numbers=['VN-1001'],tracking_company='SPX Express',tracking_url='https://invalid.example')])
        rows,_=shipping.recent(self.engine)
        self.assertNotIn('invalid.example',str(rows))
        row=self.show(rows[0])
        self.assertEqual(shipping.tracking_url(row['tracking'],row['carrier']),'https://spx.vn/track?VN-1001')
        self.assertEqual(shipping.tracking_url('SPX12345'),'https://spx.vn/track?SPX12345')
        self.assertEqual(shipping.tracking_url('VN1001','Viettel Post'),'')
        for code in (None,'','SPX../?abc','SPX123#456','https://invalid.example'):
            self.assertFalse(shipping.tracking_url(code,'SPX'))
        self.order['fulfillments'][0]['tracking_numbers'].append('VN-1002')
        self.assertFalse(self.show()['tracking'])

    def test_sent_direct_parcel_visible_read_only(self):
        self.order['line_items']=[self.line]
        partner.dispatch(self.engine)
        self.move('packed')
        self.assertIsNone(self.show())
        data=dict(op='directAddress',confirm='directAddress',id='1401')
        parcel=scm_direct.handle(self.engine,self.cid,data)
        scm_direct.handle(self.engine,self.cid,dict(data,op='sendDirect',confirm='sendDirect',
                         binding=parcel['binding'],tracking='SPX02468',carrier='SPX'))
        row=self.show()
        self.assertEqual((row['state'],row['tracking'],row['carrier']),('sent','SPX02468','SPX'))
        self.assertNotIn('recipient',row)
        self.assertRaises(Stop,self.show,full=True)

    def test_discounted_retail_and_keep_stack_never_instant_ship(self):
        self.order.update(total_discounts=1000,total_price=89000,discount_codes=[{'code':'FED'}])
        self.assertEqual(self.show(full=True)['state'],'ready')
        self.order.update(shipping_lines=[{'title':'Keep Stack','price':0}],total_price=69000)
        self.assertEqual(self.show()['state'],'held')
        self.assertRaises(Stop,self.show,full=True)

    def test_fee_only_and_internal_orders_unbound_and_direct_excluded(self):
        for changes in [dict(customer_id='333'),dict(customer={}),dict(source_name='api'),dict(test=True),
                        dict(cancelled_on=iso(self.t)),dict(currency='USD'),
                        dict(line_items=[dict(self.retail,sku='SCM-WIN-SHIP-X')]),
                        dict(line_items=[dict(self.retail,requires_shipping=False)])]:
            self.assertIsNone(self.show(dict(self.order,**changes)))
            self.assertRaises(Stop,self.show,dict(self.order,**changes),full=True)
        self.order.update(line_items=[self.line])
        self.assertEqual(self.show()['state'],'waiting')
        partner.dispatch(self.engine)
        self.assertIsNone(self.show())
        self.assertRaises(Stop,self.show,full=True)

    def test_edited_cancelled_mismatched_and_incomplete_fail_closed(self):
        self.assertEqual(self.show(dict(self.order,paid_on=None,financial_status='pending'))['state'],'unpaid')
        for changes in [dict(fulfillments=[{}]),dict(fulfillment_status='partial'),dict(closed_on=iso(self.t)),
                        dict(paid_on=iso(self.t+5)),dict(refunds=[{'id':1}]),dict(line_items=[self.retail]*2),
                        dict(total_price=89999),dict(shipping_lines=[{'title':'Lấy sau','price':20000}]),
                        dict(financial_status='partially_paid')]:
            o=dict(self.order,**changes)
            self.assertEqual(self.show(o)['state'],'review')
            self.assertRaises(Stop,self.show,o,full=True)
        for changes in [dict(quantity=True),dict(fulfilled_quantity=1),dict(fulfillable_quantity=1),
                        dict(fulfillment_status='partial'),dict(product_id=1001),dict(variant_id=991),
                        dict(sku='SCM-SP-1'),dict(sku='SCM-WIN-9')]:
            self.assertRaises(Stop,self.show,dict(self.order,line_items=[dict(self.retail,**changes)]),full=True)
        for extra in [dict(self.retail,requires_shipping=False),None]:
            self.assertRaises(Stop,self.show,dict(self.order,line_items=[self.retail,extra]),full=True)
        self.assertRaises(Stop,self.show,dict(self.order,shipping_address={}),full=True)

    def test_stack_method_edits_do_not_double_dispatch(self):
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_partner_stack
                (token,seller,oid,customer,origin,number,created,lines,fingerprint,state)
                VALUES('abc','scm','1401:2','222','winner','#1012',?,'[]','','collected')""",self.t)
        self.assertEqual(self.show()['state'],'review')
        self.assertRaises(Stop,self.show,full=True)

    def test_missing_payment_time_needs_bank_receipt_before_label(self):
        _,_,original,rows=emit('test',customer='222',order='1401',t=self.t-25)
        self.order.update(paid_on=None,gateway=original['gateway'])
        self.assertRaises(Stop,self.show,full=True)
        rows[0]['amount']=self.order['total_price']
        read=self.provider.read
        def receipt(c,path,**kw):
            if path.endswith('/transactions.json'):return dict(transactions=rows)
            return read(c,path,**kw)
        with patch.object(self.provider,'read',side_effect=receipt):
            order=scm_direct._read(self.engine,'1401')
            self.assertEqual(self.show(order,full=True)['state'],'ready')
            rows[0]['amount']-=100
            order=scm_direct._read(self.engine,'1401')
            self.assertRaises(Stop,self.show,order,full=True)

    def test_partner_and_retail_ship_only_after_scm_intake_and_recheck(self):
        self.order.update(line_items=[self.line,self.retail],total_price=160000)
        self.assertEqual(self.show()['state'],'waiting')
        self.assertRaisesRegex(Stop,'ship_waiting',self.show,full=True)
        partner.dispatch(self.engine)
        self.move('packed')
        self.move('sent')
        self.assertRaisesRegex(Stop,'ship_waiting',self.show,full=True)
        with self.db.tx() as tx:scm_intake._insert(tx,'44','1401','111',self.t)
        self.assertEqual(self.show()['state'],'ready')
        self.assertEqual(self.show(full=True)['lines'][0]['name'],'Toploader')
        self.line.update(quantity=1)
        self.order.update(total_price=125000)
        self.assertRaises(Stop,self.show,full=True)


class ShippingWins(unittest.TestCase):
    setUp=wins.CombinedWins.setUp
    call=wins.CombinedWins.call
    view=wins.CombinedWins.view
    order=wins.CombinedWins.order
    batch=wins.CombinedWins.batch
    sweep=wins.CombinedWins.sweep

    def test_four_wins_paid_once_require_all_auction_lines(self):
        order,_=self.order(self.batch())
        order['shipping_address']=dict(name='Buyer A',phone='0900000000',address1='8 Phố Mới')
        self.sweep()
        with self.db.tx() as tx:
            result=shipping.verify(tx,order,self.t)
            self.assertEqual(result['state'],'ready')
            self.assertEqual(len(result['lines']),4)
            self.assertIn('1 Box DAKA Croatia',[r['name'] for r in result['lines']])
            for change in [dict(customer={'id':333}),dict(line_items=order['line_items'][1:]),
                           dict(total_price=699999),dict(discount_codes=[{'code':'ANY'}])]:
                self.assertRaises(Stop,shipping.verify,tx,dict(order,**change),self.t)
            tx.do("UPDATE scma_winpay SET state='review' WHERE lot=?",self.ids[-1])
            self.assertRaises(Stop,shipping.verify,tx,order,self.t)
