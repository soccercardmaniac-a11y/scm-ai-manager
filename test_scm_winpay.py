"""Offline integration: actual Ledger, seller APIs, simulated Sapo admin product & receipt reads."""
from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import uuid
import test_scm_desk as seller
from test_scm_ledger import emit, iso, GATE
import scm_ledger
from scm_identity import Stop
import scm_winpay as pay
import scm_store_actions as store
import test_scm_account_action as old


class Fake:
    gateway=GATE
    def __init__(self):
        self.calls=0
        self.orders=[]
        self.rows=[]
    def client(self):return nullcontext(self)
    def post(self,url,json):
        assert url.endswith('/admin/products.json')
        self.calls+=1
        self.p=dict(json['product'],id=10)
        assert self.p['published_on'] is None and self.p['variants'][0]['inventory_quantity']==0
        self.p['variants'][0]['id']=11
        return SimpleNamespace(raise_for_status=lambda:None,json=lambda:{'product':deepcopy(self.p)})
    def put(self,url,json):
        assert url.endswith('/admin/products/10.json')
        change=deepcopy(json['product'])
        if 'variants' in change:self.p['variants'][0].update(change.pop('variants')[0])
        self.p.update(change)
        return SimpleNamespace(raise_for_status=lambda:None)
    def _find_orders(self,c,n,page,fields):return deepcopy(self.orders)
    def read(self,c,path,**params):
        if path.startswith('customers/') and path.endswith('.json'):
            cid=path.split('/')[1].split('.')[0]
            return dict(customer=dict(id=cid,email='bidder'+cid+'@example.net'))
        if path=='orders.json':return dict(orders=deepcopy(self.orders))
        if path=='products/10.json':return dict(product=deepcopy(self.p))
        if path=='orders/501.json':return dict(order=deepcopy(self.orders[0]))
        if path=='orders/501/transactions.json':return dict(transactions=deepcopy(self.rows))
        raise AssertionError(path)


class Payment(TestCase):
    def setUp(self):
        seller.Desk.setUp(self)
        self.db.live=self.db.bid_mode=True
        self.api=self.engine.provider=Fake()
        args=dict(self.fields,opening=10000)
        lot=self.lot=seller.Desk.write(self,'save',**args)
        seller.Desk.write(self,'publishSale',id=lot,rev=1)
        self.t+=11
        self.checkout=dict(op='winCheckout',lot=lot,amount=1,customer='244')
        for n,(cid,price) in enumerate([('222',300000),('333',100000)]):
            with self.db.tx() as tx:
                tx.do('INSERT INTO scma_phone VALUES(?,?,?)',cid,'0900000'+cid,self.t)
            self.call(cid,dict(op='offer',terms='responsibility-v1',price=price,version=n,key=str(uuid.uuid4()),lot=lot))
        self.t=seller.T+600
        self.db.tick()

    def call(self,cid,data):return scm_ledger.Engine.handle(self.engine,cid,data)
    def won(self):return self.db.snapshot('222')['lots'][0]
    def start(self):return self.call('222',self.checkout)

    def rows(self,stack=True,retail=0):
        item=self.start()
        amount=item['amount']
        _,oid,o,rows=emit('untouched','222',t=self.t)
        fee=0 if stack or amount+retail>=500000 else 20000
        o.update(shipping_lines=[dict(title='Keep Stack tại cửa hàng' if stack else 'Giao hàng',price=fee)],
                 total_price=amount+retail+fee,line_items=[dict(price=amount,quantity=1,requires_shipping=True,
                 variant_id=int(item['variant']),sku=item['sku'])])
        if retail:o['line_items'].append(dict(price=retail,quantity=1,variant_id=99,sku='BOX'))
        rows[0]['amount']=o['total_price']
        self.api.orders=[o]
        self.api.rows=rows
        self.t+=3
        return o,rows

    def test_private_cart_and_no_deposits(self):
        self.assertEqual(self.won()['deadline'],self.t+43200)
        for op in ('open','bid','pay','topup','maxBid','join','directQR','holdTest','checkout','practiceBid'):
            self.assertRaises(Stop,self.call,'222',dict(op=op))
        self.assertRaises(Stop,self.call,'333',self.checkout)
        self.assertFalse(self.db.snapshot('333')['lots'][0].get('winner'))
        self.assertIsNone(self.db.snapshot('222')['wallet'])
        self.assertEqual(self.won()['due'],110000)
        self.assertEqual(self.api.calls,0)
        self.assertEqual(self.start()['paymentHours'],12)
        self.assertEqual(self.start(),self.start())
        self.assertEqual(self.api.calls,1)
        self.assertTrue(self.api.p['published_on'])
        self.t+=901
        pay.sweep(self.engine)
        self.assertFalse(self.api.p['published_on'])
        self.assertEqual(self.api.p['variants'][0]['inventory_quantity'],0)
        self.assertEqual(self.start()['amount'],110000)
        self.assertEqual(self.api.calls,1)
        self.t=self.won()['deadline']
        self.assertRaises(Stop,self.start)
        pay.sweep(self.engine)
        self.assertFalse(self.api.p['published_on'])
        self.assertEqual(self.won()['status'],'expired')
        self.assertFalse(self.db.snapshot('333')['lots'])

    def test_payment_cannot_change_public_or_other_bidders_lot(self):
        def visible_lots():
            return [self.db.snapshot()['lots'][0], self.db.snapshot('333')['lots'][0]]

        before = visible_lots()
        for lot in before:
            self.assertEqual(lot['status'], 'won')
            self.assertEqual(lot['price'], 110000)
            self.assertTrue({'winner', 'paid', 'deadline', 'due', 'orderId', 'checkoutStatus',
                             'fulfillment', 'collectedAt', 'leader', 'cid'}.isdisjoint(lot))
        self.assertNotIn('myMax', before[0])
        self.assertEqual(before[1]['myMax'], 100000)
        self.rows(stack=True)
        pay.sweep(self.engine)
        self.assertEqual(self.won()['status'], 'paid')
        self.assertEqual(self.won()['fulfillment'], 'stack')
        self.assertEqual(visible_lots(), before)
        seller.Desk.write(self,'collected',id=self.lot,customer='222',orderId='501')
        self.assertEqual(self.won()['collectedAt'], self.t)
        self.assertEqual(visible_lots(), before)

    def test_stack_and_handover(self):
        o,rows=self.rows(True,35000)
        self.api.rows=[]
        o['financial_status']='pending'
        paid=o.pop('paid_on')
        pay.sweep(self.engine)
        self.assertEqual(self.won()['checkoutStatus'],'pending')
        self.assertRaises(Stop,self.start)
        self.assertFalse(self.api.p['published_on'])
        o.update(financial_status='paid',paid_on=paid)
        self.api.rows=rows
        self.t+=11
        pay.sweep(self.engine)
        self.t+=86400*365
        self.assertEqual(self.won()['fulfillment'],'stack')
        self.assertEqual(self.won()['status'],'paid')
        self.assertEqual(self.won()['orderId'],'501')
        self.assertNotIn('orderId',self.db.snapshot()['lots'][0] if self.db.snapshot()['lots'] else {})
        self.assertRaises(Stop,self.start)
        a=dict(id=self.lot,customer='222',orderId='501')
        seller.Desk.write(self,'collected',**a)
        self.assertEqual(self.won()['collectedAt'],self.t)
        self.assertRaises(Stop,seller.Desk.write,self,'collected',**a)
        self.assertTrue(self.db.validate())

    def test_late_discovery_ship(self):
        o,rows=self.rows(False)
        self.assertEqual(o['total_price'],130000)
        self.t=self.won()['deadline']+50
        self.assertEqual(self.won()['status'],'expired')
        pay.sweep(self.engine)
        self.assertEqual(self.won()['fulfillment'],'ship')
        self.assertEqual(self.won()['status'],'paid')
        with self.db.tx() as tx:self.assertRaises(Stop,pay.collected,tx,self.lot,self.t)

    def test_delayed_projection_blocks_second_order(self):
        o,rows=self.rows()
        self.api._find_orders=lambda *_:[dict(id='501')]
        self.assertRaisesRegex(Stop,'pending',self.start)
        pay.sweep(self.engine)
        self.assertEqual(self.api.calls,1)
        self.assertEqual(self.won()['status'],'paid')
        self.assertFalse(self.api.p['published_on'])

    def test_ship_free(self):
        o,rows=self.rows(False,390000)
        self.assertEqual(o['total_price'],500000)
        pay.sweep(self.engine)
        self.assertEqual(self.won()['status'],'paid')

    def test_cancelled_unpaid_may_retry(self):
        o,rows=self.rows()
        o.update(financial_status='voided',paid_on=None,cancelled_on=iso(self.t))
        self.api.rows=[]
        pay.sweep(self.engine)
        self.assertIsNone(self.won()['checkoutStatus'])
        self.assertEqual(self.start()['amount'],110000)

    def test_forgeries_late_and_duplicate_credit(self):
        o,r=self.rows()
        at=self.won()['deadline']
        for alt in [dict(customer_id=333),dict(financial_status='refunded'),dict(discount_codes=['a']),
                    dict(paid_on=iso(at)),dict(line_items=o['line_items']*2),dict(shipping_lines=[]),
                    dict(currency='USD'),dict(total_price=109999),dict(test=True),dict(cancelled_on=iso(self.t))]:
            pay.record(self.db,self.lot,'501',dict(o,**alt),r)
            self.assertEqual(self.won()['checkoutStatus'],'review')
        for alt in [r*2,[dict(r[0],user_id=777)],[dict(r[0],amount=1)],[dict(r[0],order_id='8')]]:
            pay.record(self.db,self.lot,'501',o,alt)
            self.assertEqual(self.won()['checkoutStatus'],'review')
        self.assertRaises(Stop,self.start)
        self.assertNotIn('501',str(self.won().get('orderId')))
        self.t=at+1
        pay.record(self.db,self.lot,'501',dict(o,paid_on=iso(at)),r)
        self.assertEqual(self.won()['status'],'expired')
        self.assertEqual(self.won()['checkoutStatus'],'review')


class Templates(TestCase):
    def test_reapply_guard(self):
        with patch.dict(store.BASELINES,{store.ACCOUNT:store.digest(old.BASE),store.CART:store.digest(old.CART)}):
            for k,base in ((store.ACCOUNT,old.BASE),(store.CART,old.CART)):
                new=store.sale_updated(k,store.updated(k,base))
                self.assertEqual(store.original(k,new),base)
                self.assertEqual(store.sale_updated(k,new),new)
                self.assertRaises(Stop,store.sale_updated,k,new+'!')
                self.assertNotIn('nap-vi',new)
                self.assertIn('Giỏ thắng đấu giá',new)
                self.assertIn('Đăng xuất' if k==store.ACCOUNT else 'scm-line-actions',new)
