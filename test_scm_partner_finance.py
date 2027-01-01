"""Real SQLite, offline read-only Sapo feed. No customer data or real transfers."""
from copy import deepcopy
from unittest.mock import patch
import unittest

import scm_intake as intake
import scm_partner_finance as finance
import scm_partner_orders as orders
from scm_identity import Stop
from test_scm_ledger import emit,iso
import test_scm_partner_orders as fixtures


class Finance(unittest.TestCase):
    cid='44'
    move=fixtures.PartnerInbox.move

    def setUp(self):
        fixtures.PartnerInbox.setUp(self)
        self.order.update(total_price=90000,total_discounts='0.00',refunds=[])
        self.order['shipping_lines'][0]['price']=20000

    def handle(self,op='finance',*,who='9',**kw):
        data=dict(dict(op=op,id=self.cid,confirm=op),**kw)
        return finance.handle(self.engine,who,who=='9',data)

    def rate(self,bps=1250,version=0,**kw):
        return self.handle('setCommission',rate=bps,version=version,**kw)

    def pay(self,**kw):
        data=dict(orderId='1401',amount=61250,rate=1250,commission=8750,reference='FT01')
        return self.handle('recordPayout',**dict(data,**kw))

    def receive(self,oid='1401'):
        data=dict(id=self.cid,orderId=oid,op='inspectIntake')
        proof=intake.handle(self.engine,'9',True,data)
        req=dict(data,binding=proof['binding'],op='receiveStock',confirm='receiveStock',checked=True)
        intake.handle(self.engine,'9',True,req)

    def with_scm_stock(self):
        # A centrally consolidated shipment with an SCM insert, unchanged accounting.
        self.order['line_items'].append(dict(product_id=1122,variant_id=992,sku='SCM-INSERT',
                                             price=0,quantity=1,fulfillment_status=None))

    def sent(self):
        self.with_scm_stock()
        orders.dispatch(self.engine)
        self.rate(applyUnset=True)
        for stage in ('packed','sent'):self.move(stage)
        self.receive()

    def test_seller_statement_does_not_distinguish_central_handover_reasons(self):
        self.with_scm_stock()
        self.provider.orders.append(dict(self.order,id=1402,name='#1013',line_items=[self.line],
            shipping_lines=[dict(title='Keep Stack',price=0)],total_price=70000))
        orders.dispatch(self.engine)
        self.rate(applyUnset=True)
        with self.db.tx() as tx:
            tx.do("UPDATE scma_partner_dispatch SET state='accepted' WHERE oid='1402'")
        self.assertEqual({r['stage'] for r in self.handle(who='44')['rows']},{'new'})
        for oid in ('1401','1402'):
            for stage in ('packed','sent'):self.move(stage,oid=oid)
            self.receive(oid)
        seller=self.handle(who='44')
        self.assertEqual(seller['totals']['due'],122500)
        self.assertEqual({(r['route'],r['stage']) for r in seller['rows']},{('scm','sent')})
        self.assertNotRegex(str(seller),'kept|accepted|Keep Stack|SCM-INSERT|Buyer A')
        for row in seller['rows']:
            self.assertFalse({'delivery','mixed','recipient','customer','fulfillment','origin'} & row.keys())
        self.assertEqual({r['stage'] for r in self.handle()['rows']},{'sent','kept'})

    def test_authorization_scoping_and_rate_conflicts(self):
        for who in ('44','45','46'):
            with self.assertRaisesRegex(Stop,'forbidden'):self.rate(who=who)
            with self.assertRaisesRegex(Stop,'forbidden'):self.pay(who=who)
        for bad in (True,'10',10.0,-1,10001,None):
            with self.assertRaisesRegex(Stop,'invalid'):self.rate(bad)
        self.assertRaisesRegex(Stop,'invalid',self.rate,confirm='yes')
        self.assertRaisesRegex(Stop,'forbidden',self.handle,who='45')
        self.assertRaisesRegex(Stop,'forbidden',self.handle,'reconcile',who='44',orderId='999')
        self.assertFalse(self.provider.calls)
        self.rate(0)
        self.assertRaisesRegex(Stop,'changed',self.rate)
        self.assertEqual(self.handle(who='44')['rate'],0)
        with self.db.tx() as tx:
            tx.do("UPDATE scma_partner SET active=0 WHERE cid='44'")
        self.assertRaisesRegex(Stop,'forbidden',self.handle,who='44')
        self.assertEqual(self.handle()['rate'],0)

    def test_no_implicit_rate_on_prior_or_late_orders(self):
        orders.dispatch(self.engine)
        view=self.handle()
        self.assertIsNone(view['rate'])
        self.assertIsNone(view['rows'][0]['net'])
        self.assertEqual(view['totals']['unsetGross'],70000)
        self.assertRaisesRegex(Stop,'unset_confirm',self.rate)
        self.rate(applyUnset=True)
        self.t+=50
        self.rate(1000,version=1)
        self.provider.orders.extend([
            dict(self.order,id=1402,paid_on=iso(self.t-12)),
            dict(self.order,id=1403,paid_on=iso(self.t-70)),
            dict(self.order,id=1404,paid_on=iso(self.t))])
        orders.dispatch(self.engine)
        view=self.handle()
        self.assertEqual({r['id']:r['rate'] for r in view['rows']},
                         {'1401':1250,'1402':1250,'1403':None,'1404':1000})
        self.assertEqual(view['totals']['unset'],1)
        self.rate(0,version=2)
        self.assertEqual(self.handle()['totals']['unset'],1)
        self.rate(0,version=3,applyUnset=True)
        rows={r['id']:r for r in self.handle()['rows']}
        self.assertEqual(rows['1403']['net'],70000)
        self.assertEqual(rows['1401']['net'],61250)
        self.assertEqual(self.handle()['totals']['waiting'],255500)

    def test_mixed_sellers_discount_allocation_shipping_and_rounding(self):
        fixtures.PartnerInbox.add_seller(self)
        self.order['line_items'].pop()
        self.line['total_discount']='1000.00'
        self.order['line_items'][1]['discount_allocations']=[dict(amount=101)]
        self.order.update(total_price=138899,total_discounts=1101)
        orders.dispatch(self.engine)
        self.rate(125,applyUnset=True)
        self.rate(0,id='45',applyUnset=True)
        one,two=self.handle(who='44'),self.handle(who='45',id='45')
        self.assertNotRegex(str(one)+str(two),'PRIVATE|SECRET|0900000000|Buyer A|138899')
        self.assertEqual(one['totals']['gross'],69000)
        self.assertEqual(one['totals']['commission'],863)
        self.assertEqual(one['totals']['waiting'],68137)
        self.assertEqual(two['totals']['gross'],49899)
        self.assertEqual(two['totals']['net'],49899)
        self.assertRaisesRegex(Stop,'forbidden',self.handle,'reconcile',who='44',id='45',orderId='1401')

    def test_payout_only_when_ready_once_and_full_amount(self):
        self.with_scm_stock()
        orders.dispatch(self.engine)
        self.rate(applyUnset=True)
        self.assertRaisesRegex(Stop,'changed',self.pay)
        for stage in ('packed','sent'):self.move(stage)
        self.assertEqual(self.handle()['totals']['due'],0)
        self.assertRaisesRegex(Stop,'changed',self.pay)
        self.receive()
        self.assertEqual(self.handle()['totals']['due'],61250)
        self.assertEqual(self.handle()['totals']['outstanding'],61250)
        for data in [dict(amount=61249),dict(rate=0),dict(commission=0),dict(reference='<>')]:
            with self.assertRaises(Stop):self.pay(**data)
        self.provider.calls.clear()
        self.assertTrue(self.pay()['saved'])
        self.assertEqual(self.provider.calls,[('orders/1401.json',dict(fields=orders.FIELDS+',customer_id,customer,discount_codes'))])
        self.assertEqual(self.pay(reference=' ft01 '),dict(saved=True))
        self.assertRaisesRegex(Stop,'duplicate',self.pay,reference='FT02')
        view=self.handle()
        self.assertEqual(view['totals']['paid'],61250)
        self.assertEqual(view['totals']['due'],0)
        self.assertEqual(view['rows'][0]['reference'],'FT01')
        self.assertEqual(view['rows'][0]['paidAt'],self.t)
        self.provider.orders.append(dict(self.order,id=1402,paid_on=iso(self.t)))
        orders.dispatch(self.engine)
        for stage in ('packed','sent'):self.move(stage,oid='1402')
        self.receive('1402')
        self.assertRaisesRegex(Stop,'duplicate',self.pay,orderId='1402')
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT COUNT(*) n FROM scma_partner_payout')['n'],1)
            self.assertEqual(finance.summary(tx,'44')['totals']['due'],61250)

    def test_payout_refresh_detects_mutations_even_if_customer_order_has_disappeared(self):
        self.sent()
        original=deepcopy(self.order)
        for changes in [
            dict(total_price=80000),dict(refunds=[dict(id=5)]),
            dict(cancelled_on=iso(self.t)),dict(financial_status='partially_paid'),
            dict(paid_on=iso(self.t-1)),dict(paid_on=None),dict(currency='USD'),
            dict(line_items=[self.other]),dict(line_items=[dict(self.line,quantity=1)],total_price=55000),
            dict(line_items=[dict(self.line,total_discount=1000)],total_discounts=1000,total_price=89000),
            dict(shipping_lines=[dict(title='Giao hàng',price=0)],total_price=70000),
        ]:
            with self.subTest(changes=changes):
                self.provider.orders=[dict(original,**changes)]
                self.assertRaisesRegex(Stop,'changed',self.pay)
                self.assertEqual(self.handle()['rows'][0]['state'],'review')
                self.provider.orders=[original]
                self.handle('reconcile',orderId='1401')
                self.assertEqual(self.handle()['rows'][0]['state'],'due')
        self.provider.orders=[]
        self.assertRaisesRegex(Stop,'orders_unavailable',self.pay)
        self.assertEqual(self.handle()['totals']['paid'],0)

    def test_refund_after_payout_retains_history_but_never_reopens_debt(self):
        self.sent()
        self.pay()
        self.order.update(financial_status='refunded',refunds=[dict(id=123)])
        self.handle('reconcile',orderId='1401',who='44')
        view=self.handle()
        self.assertEqual(view['totals']['reviewGross'],70000)
        self.assertEqual(view['totals']['paid'],61250)
        self.assertEqual(view['totals']['outstanding'],0)
        self.assertEqual(view['totals']['gross'],0)
        self.assertRaisesRegex(Stop,'changed',self.pay)
        self.order.update(financial_status='paid',refunds=[])
        self.handle('reconcile',orderId='1401')
        self.assertEqual(self.handle()['rows'][0]['state'],'paid')

    def test_delayed_response_cannot_overwrite_a_concurrent_refund(self):
        self.sent()
        read=self.provider.read
        def after(*args,**kw):
            response=read(*args,**kw)
            self.order['refunds']=[dict(id=3)]
            orders.dispatch(self.engine)
            return response
        with patch.object(self.provider,'read',side_effect=after):
            self.assertRaisesRegex(Stop,'changed',self.pay)
        self.assertEqual(self.handle()['totals']['review'],1)
        self.assertEqual(self.handle()['totals']['paid'],0)

    def test_legacy_assignment_requires_reconciliation_and_exposes_no_customer(self):
        self.order['customer_id']='77'
        with self.db.tx() as tx:
            projection=orders._project(self.order,orders._owned(tx,self.cid),self.t)
            orders._record(tx,self.cid,projection,self.t)
            tx.do("UPDATE scma_partner_dispatch SET state='sent'")
        self.assertEqual(self.handle()['totals']['review'],1)
        self.handle('reconcile',orderId='1401')
        self.assertEqual(self.handle()['totals']['unset'],1)
        self.assertNotRegex(str(self.handle()),'SECRET|customer|Buyer A|0900000000')
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT customer FROM scma_partner_stack')['customer'],'77')

    def test_qr_receipt_missing_timestamp_requires_reverification(self):
        self.with_scm_stock()
        _,_,o,sales=emit('test',order='1401',t=self.t-60)
        self.order.update(gateway=o['gateway'],paid_on=None)
        sales[0]['amount']=90000
        read=self.provider.read
        def receipt(c,path,**kw):
            if path.endswith('/transactions.json'):return dict(transactions=sales)
            return read(c,path,**kw)
        with patch.object(self.provider,'read',side_effect=receipt):
            orders.inbox(self.engine,self.cid)
            self.rate(applyUnset=True)
            for stage in ('packed','sent'):self.move(stage)
            self.receive()
            orders.dispatch(self.engine)
            self.assertEqual(self.handle()['totals']['due'],61250)
            sales[0]['amount']=1
            self.assertRaisesRegex(Stop,'changed',self.pay)
            self.assertEqual(self.handle()['totals']['review'],1)

    def test_ambiguous_discount_bad_payment_and_pagination(self):
        self.provider.orders=[
            dict(self.order,total_price=80000,total_discounts=10000),
            dict(self.order,id=1402,total_price='bad'),
            dict(self.order,id=1403,financial_status='pending',paid_on=None),
            dict(self.order,id=1404,cancelled_on=iso(self.t)),
            dict(self.order,id=1405,line_items=[dict(self.line,total_discount=-1)]),
        ]
        orders.dispatch(self.engine)
        view=self.handle()
        self.assertEqual(view['totals']['review'],3)
        self.assertEqual(view['totals']['gross'],0)
        self.assertEqual(view['totals']['due'],0)
        self.assertCountEqual([r['state'] for r in view['rows']],['review']*3+['pending','cancelled'])
        with patch.object(finance,'PAGE',3):
            self.assertTrue(self.handle()['more'])
            self.assertFalse(self.handle(page=2)['more'])
            self.assertEqual(len(self.handle(page=2)['rows']),2)

    def test_stack_and_full_commission_never_require_zero_payment(self):
        self.order.update(shipping_lines=[dict(title='Keep Stack',price=0)],total_price=70000)
        orders.inbox(self.engine,self.cid)
        self.rate(10000,applyUnset=True)
        for stage in ('packed','sent'):self.move(stage)
        self.assertEqual(self.handle()['rows'][0]['state'],'waiting')
        self.receive()
        view=self.handle()
        self.assertEqual(view['rows'][0]['state'],'paid')
        self.assertEqual(view['totals']['commission'],70000)
        self.assertEqual(view['totals']['due'],0)
        self.assertRaisesRegex(Stop,'changed',self.pay,amount=0,rate=10000,commission=70000)

    def test_revocation_while_reading_blocks_partner_but_owner_can_settle_older_sales(self):
        self.line['total_discount']=1000
        self.order.update(total_price=89000,total_discounts=1000)
        self.sent()
        self.rate(0,version=1)
        read=self.provider.read
        def revoke(*args,**kw):
            with self.db.tx() as tx:tx.do("UPDATE scma_partner SET active=0 WHERE cid='44'")
            return read(*args,**kw)
        with patch.object(self.provider,'read',side_effect=revoke):
            self.assertRaisesRegex(Stop,'forbidden',self.handle,'reconcile',orderId='1401',who='44')
        self.assertRaisesRegex(Stop,'forbidden',self.handle,who='44')
        for _ in range(2):self.handle('reconcile',orderId='1401')
        self.assertEqual(self.handle()['totals']['due'],60375)
        self.pay(amount=60375,commission=8625)
        self.assertEqual(self.handle()['totals']['paid'],60375)
        self.assertRaisesRegex(Stop,'forbidden',self.handle,who='44')
