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
        self.images=[]
        self.rows=[]
    def client(self):return nullcontext(self)
    def post(self,url,json):
        if url.endswith('/admin/products/10/images.json'):
            source=json['image'].get('src','')
            assert not self.images and (source.startswith('https://scm-ai-manager.onrender.com/scm/auction/media/SCM-') or json['image']['attachment'])
            image=dict(id=12,product_id=10,position=1,src='https://cdn.example/'+(source.rsplit('/',1)[-1] or json['image']['filename']))
            self.images.append(image)
            return SimpleNamespace(raise_for_status=lambda:None,json=lambda:{'image':deepcopy(image)})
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
        if path=='products/10/images.json':return dict(images=deepcopy(self.images))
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

    def pending_order(self):
        o,rows=self.rows(False,35000)
        o.update(financial_status='pending',paid_on=None,token='sapo-order-token',
                 checkout_token='never-return-this',name='#1028')
        self.api.rows=[]
        pay.sweep(self.engine)
        self.assertEqual(self.won()['checkoutStatus'],'pending')
        self.request=dict(op='winReceipt',lot=self.lot)
        return o,rows

    def test_receipt_is_private_and_never_recreates_checkout(self):
        import scm_identity
        from mcp.server.fastmcp import FastMCP
        from starlette.testclient import TestClient
        from collections import OrderedDict
        self.pending_order()
        server=FastMCP('receipt-test',host='127.0.0.1',stateless_http=True,json_response=True)
        self.engine.public=self.db.snapshot
        self.engine.handle=self.call
        self.enterContext(patch.object(scm_identity,'_rates',OrderedDict()))
        scm_identity.install(server,'test',seller.KEY,self.info,self.engine)
        client=self.enterContext(TestClient(server.streamable_http_app()))
        client.headers['origin']=scm_identity.HOST
        def post(body,status):
            r=client.post('/scm/auction/v1',json=body)
            self.assertEqual(r.status_code,status)
            self.assertIn('no-store',r.headers['cache-control'])
            if status!=200:self.assertNotIn('sapo-order-token',r.text)
            return r.json()
        req=dict(self.request,proof=seller.proof('222'))
        with patch.object(self.api,'read',side_effect=AssertionError('unexpected read')):
            post(self.request,401)
            post(dict(req,proof=seller.proof('222',delta=-120)),401)
            post(dict(req,proof=seller.proof('333')),409)
            post(dict(req,proof=seller.proof(seller.OWNER)),403)
            post(dict(req,orderId='501'),400)
        with patch.object(self.api,'post',side_effect=AssertionError('unexpected POST')), \
             patch.object(self.api,'put',side_effect=AssertionError('unexpected PUT')):
            for _ in range(2):
                self.assertEqual(post(req,200),dict(verified=True,
                    receiptPage=scm_identity.HOST+'/checkout/thankyou/sapo-order-token',
                    orderNumber='1028',expires=self.won()['deadline']))
            for body in [dict(op='view'),dict(op='view',proof=seller.proof('333')),
                         dict(op='view',proof=seller.proof('222'))]:
                snapshot=post(body,200)
                for key in ('orderId','receiptPage','sapo-order-token','never-return-this'):
                    self.assertNotIn(key,str(snapshot))
        self.assertEqual(self.api.calls,1)
        self.assertRaisesRegex(Stop,'pending',self.start)
        self.assertFalse(self.api.p['published_on'])
        self.assertNotIn('sapo-order-token',str(self.info))
        with self.db.tx() as tx:self.assertNotIn('sapo-order-token',' '.join(tx.conn.iterdump()))

    def test_owner_can_check_pending_order_without_receipt_or_mutation(self):
        import scm_desk
        o,_=self.pending_order()
        def detail():
            result=scm_desk.payment_detail(self.engine,dict(id=self.lot))
            for key in ('sapo-order-token','never-return-this','/checkout/thankyou/'):
                self.assertNotIn(key,str(result))
            return result['item']
        self.assertEqual(detail()['receiptCheck'],'ready')
        self.assertEqual(detail()['orderNumber'],'1028')
        self.assertNotIn('receiptCheck',self.won())
        self.assertNotIn('orderNumber',self.won())
        with patch.object(self.api,'read',side_effect=TimeoutError):
            self.assertEqual(detail()['receiptCheck'],'unverified')
        o.pop('token')
        self.assertEqual(detail()['receiptCheck'],'unavailable')
        o['customer_id']=333
        self.assertNotIn('orderNumber',detail())
        self.assertEqual(self.won()['checkoutStatus'],'pending')
        self.assertEqual(self.api.calls,1)

    def test_receipt_uses_matching_projection_without_requiring_old_product_metadata(self):
        import scm_desk
        o,_=self.pending_order()
        older=dict(id=901,created_on=iso(self.t-3600),line_items=[{'variant_id':None,'sku':''}])
        self.api.orders.append(older)
        read=self.api.read
        def sapo(c,path,**args):
            if path=='orders.json' and args.get('status')=='any':
                raise ValueError('unsupported query')
            return read(c,path,**args)
        with patch.object(self.api,'read',side_effect=sapo):
            self.assertEqual(self.call('222',self.request)['orderNumber'],'1028')
            self.assertEqual(scm_desk.payment_detail(self.engine,dict(id=self.lot))['item']['receiptCheck'],'ready')
            older['created_on']=o['created_on']
            self.assertRaisesRegex(Stop,'review',self.call,'222',self.request)
            self.assertEqual(self.api.calls,1)

    def test_receipt_reconciles_paid_and_does_not_return_link(self):
        o,rows=self.pending_order()
        o.update(financial_status='paid',paid_on=rows[0]['created_on'])
        self.api.rows=rows
        self.assertRaisesRegex(Stop,'changed',self.call,'222',self.request)
        self.assertEqual(self.won()['status'],'paid')
        self.assertRaises(Stop,self.call,'222',self.request)
        self.assertRaises(Stop,self.start)

    def test_receipt_reconciles_void_and_no_automatic_reorder(self):
        o,_=self.pending_order()
        o.update(financial_status='voided',cancelled_on=iso(self.t))
        self.assertRaisesRegex(Stop,'changed',self.call,'222',self.request)
        self.assertIsNone(self.won()['checkoutStatus'])
        self.assertFalse(self.api.p['published_on'])
        self.assertRaises(Stop,self.call,'222',self.request)
        pay.sweep(self.engine)
        self.assertEqual(self.start()['amount'],110000)
        self.assertEqual(self.api.calls,1)

    def test_receipt_rejects_ambiguous_or_changed_orders(self):
        o,rows=self.pending_order()
        def reopen():return self.call('222',self.request)
        self.api.orders.append(dict(o,id=502))
        self.assertRaisesRegex(Stop,'review',reopen)
        self.api.orders.pop()
        for entry in [dict(gateway='Manual'),dict(token='x/../../test'),dict(token=None),
                      dict(order_number='42/junk'),dict(closed_on=iso(self.t)),dict(payment_method_id=42)]:
            with patch.dict(o,entry):self.assertRaisesRegex(Stop,'receipt_unavailable',reopen)
        pending=dict(rows[0],status='pending')
        for items in [[pending]*2,[dict(pending,status='failure')],[dict(pending,gateway='manual')],
                      [dict(pending,amount=1)],[dict(pending,currency='USD')]]:
            self.api.rows=items
            self.assertRaisesRegex(Stop,'receipt_unavailable',reopen)
        self.api.rows=[pending]
        self.assertEqual(reopen()['orderNumber'],'1028')
        with patch.dict(o,gateway=None,payment_method_id=pay.METHOD):
            self.assertEqual(reopen()['orderNumber'],'1028')
            o['gateway']='manual'
            self.assertRaisesRegex(Stop,'receipt_unavailable',reopen)
        with patch.dict(o,gateway=None):
            self.assertRaisesRegex(Stop,'receipt_unavailable',reopen)
        o['customer_id']=333
        self.assertRaisesRegex(Stop,'review',reopen)
        self.assertEqual(self.won()['checkoutStatus'],'review')

    def test_receipt_checked_again_at_deadline_and_after_binding_change(self):
        self.pending_order()
        read=self.api.read
        def switch(c,path,**kw):
            if path.endswith('/transactions.json'):
                with self.db.tx() as tx:tx.do("UPDATE scma_winpay SET oid='502' WHERE lot=?",self.lot)
            return read(c,path,**kw)
        with patch.object(self.api,'read',side_effect=switch):
            self.assertRaisesRegex(Stop,'changed',self.call,'222',self.request)
        self.assertEqual(self.won()['orderId'],'502')
        with self.db.tx() as tx:tx.do("UPDATE scma_winpay SET oid='501' WHERE lot=?",self.lot)
        deadline=self.won()['deadline']
        def expire(c,path,**kw):
            if path.endswith('/transactions.json'):self.t=deadline
            return read(c,path,**kw)
        with patch.object(self.api,'read',side_effect=expire):
            self.assertRaisesRegex(Stop,'expired',self.call,'222',self.request)
        self.assertRaisesRegex(Stop,'expired',self.call,'222',self.request)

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



    def test_auto_stage_current_and_older_wins(self):
        before=self.won()
        self.t+=3600
        pay.sync_catalog(self.engine)
        result=self.engine.info['winner_products']
        self.assertEqual((result['state'],result['eligible'],result['created'],result['ready']),('ready',1,1,1))
        self.assertEqual(self.api.calls,1)
        self.assertRegex(self.api.p['name'],r'^Phiên \d\d/\d\d/\d{4} \d\d:\d\d · Thẻ số 01$')
        self.assertIsNone(self.api.p['published_on'])
        self.assertEqual(self.api.p['variants'][0]['inventory_quantity'],0)
        self.assertEqual(len(self.api.images),1)
        self.assertEqual(self.api.orders,[])
        self.assertEqual(before,self.won())
        self.assertRaises(Stop,self.call,'333',self.checkout)
        with patch.object(pay,'_find',side_effect=AssertionError('no orders when unleased')):
            pay.sync_catalog(self.engine)
            pay.sweep(self.engine)
        self.assertEqual(self.engine.info['winner_cart'],'active')
        self.assertEqual(self.api.calls,1)
        lease=self.start()
        self.assertEqual(self.api.calls,1)
        self.assertEqual(len(self.api.images),1)
        self.assertEqual(lease['deadline'],before['deadline'])
        self.assertEqual(lease['variant'],self.won()['checkoutVariant'])
        self.assertEqual(lease['sku'],self.won()['checkoutSku'])
        for view in (self.db.snapshot(),self.db.snapshot('333')):
            self.assertNotIn(lease['sku'],str(view))
            self.assertNotIn('checkoutVariant',str(view))

    def test_backfill_existing_variant_in_place_and_preserve_deadline(self):
        ticket=self.start()
        self.api.p['name']='SCM · Thanh toán phiên '+self.lot+' (chỉ người thắng)'
        self.api.images.clear()
        with self.db.tx() as tx:
            tx.do('DELETE FROM scma_win_display')
        self.t+=910
        pay.sweep(self.engine)
        pay.sync_catalog(self.engine)
        self.assertEqual(self.engine.info['winner_products']['upgraded'],1)
        self.assertNotIn(self.lot,self.api.p['name'])
        self.assertIn('Thẻ số 01',self.api.p['name'])
        self.assertEqual(len(self.api.images),1)
        self.assertFalse(self.api.p['published_on'])
        self.assertEqual(ticket['deadline'],self.won()['deadline'])
        self.assertEqual(self.api.calls,1)
        self.assertEqual(self.start()['variant'],ticket['variant'])
        self.assertEqual(self.api.calls,1)

    def test_no_new_receivables_on_expiry_or_disabled_storage(self):
        with patch.dict(self.engine.info,backup='review'):
            pay.sync_catalog(self.engine)
            self.assertEqual(self.engine.info['winner_products']['state'],'paused')
        self.t=self.won()['deadline']
        pay.sync_catalog(self.engine)
        self.assertEqual(self.engine.info['winner_products']['eligible'],0)
        self.assertEqual(self.api.calls,0)

    def test_paid_and_duplicate_sweeps_never_reopen(self):
        pay.sync_catalog(self.engine)
        self.rows()
        pay.sweep(self.engine)
        self.assertEqual(self.won()['status'],'paid')
        p=deepcopy(self.api.p)
        with self.db.tx() as tx:tx.do('DELETE FROM scma_win_display')
        pay.sync_catalog(self.engine)
        self.assertEqual(self.api.p,p)
        self.assertEqual(self.engine.info['winner_products']['eligible'],0)
        self.assertEqual(self.api.calls,1)
        self.assertEqual(self.won()['status'],'paid')

    def test_ambiguous_image_response_is_reconciled_not_reposted(self):
        post=self.api.post
        def disconnect(url,json):
            r=post(url,json)
            if url.endswith('images.json'):raise TimeoutError()
            return r
        with patch.object(self.api,'post',side_effect=disconnect):
            pay.sync_catalog(self.engine)
            self.assertEqual(self.engine.info['winner_products']['issue'],'TimeoutError')
            self.assertEqual(len(self.api.images),1)
            self.assertFalse(self.api.p['published_on'])
            self.t+=95
            pay.sync_catalog(self.engine)
            self.assertEqual(self.engine.info['winner_products']['ready'],1)
        self.assertEqual(self.api.calls,1)
        self.assertEqual(len(self.api.images),1)

    def test_recover_legacy_rejection_on_existing_product_only(self):
        pay.sync_catalog(self.engine)
        self.api.images.clear()
        with self.db.tx() as tx:
            tx.do("""UPDATE scma_win_display SET uploading=1,image_id=NULL,issue='image_pending',
                     synced=0,retry_at=? WHERE lot=?""",self.t-1,self.lot)
        pay.sync_catalog(self.engine)
        self.assertEqual(self.engine.info['winner_products']['ready'],1)
        self.assertEqual(self.api.calls,1)
        self.assertEqual(len(self.api.images),1)
        self.assertFalse(self.api.p['published_on'])

    def test_timeout_on_product_post_holds_without_duplicate_or_stock(self):
        post=self.api.post
        def disconnect(url,json):
            post(url,json)
            raise TimeoutError()
        with patch.object(self.api,'post',side_effect=disconnect):
            pay.sync_catalog(self.engine)
            self.t+=95
            pay.sync_catalog(self.engine)
        self.assertEqual(self.api.calls,1)
        self.assertEqual(self.api.p['variants'][0]['inventory_quantity'],0)
        self.assertEqual(self.engine.info['winner_products']['review'],1)
        self.assertRaises(Stop,self.start)

    def test_concurrent_winner_and_catalog(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=3) as ex:
            jobs=[ex.submit(pay.sync_catalog,self.engine),ex.submit(self.start),ex.submit(pay.sync_catalog,self.engine)]
            for task in jobs:task.result()
        self.assertEqual((self.api.calls,len(self.api.images)),(1,1))
        self.assertEqual(self.won()['checkoutStatus'],'ready')
        self.assertTrue(self.api.p['published_on'])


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
