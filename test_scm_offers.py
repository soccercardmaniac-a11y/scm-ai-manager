"""Live controller protocol, isolated SQLite, signed fixture users and fake Sapo."""
import json
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from copy import deepcopy
from unittest.mock import patch
from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient
import scm_offers as m
import scm_offer_receipts as receipts
import scm_partner_finance as finance
import scm_partner_orders as partners
import scm_shipping_orders as shipping
import scm_retail_timeout as expiry
import test_scm_desk as fixture
from test_scm_ledger import iso
from test_scm_partner import sign
from test_scm_retail_timeout import Feed
from scm_identity import HOST,Stop

OWNER=fixture.OWNER
KEY=fixture.KEY


class Shop(Feed):
    def __init__(self,db):
        super().__init__(db)
        db.offer_non_singles=frozenset({'92','93','94'})
        self.product=dict(id=92,name='Toploader SCM',alias='scm-toploader',published_on=iso(db.now()-500),
                      variants=[dict(id=88,product_id=92,sku='SCM-REG',title='Trắng',price=35000,
                                 inventory_management='bizweb',inventory_quantity=1,requires_shipping=True)])
    def read(self,c,path,**kw):
        if path=='products/92.json':return dict(product=deepcopy(self.product))
        return super().read(c,path,**kw)


class Offers(unittest.TestCase):
    def setUp(self):
        fixture.Desk.setUp(self)
        self.db.live=self.db.bid_mode=True
        self.actor=str(secrets.randbelow(10**8)+100000)
        self.alt=str(int(self.actor)+1)
        self.api=self.engine.provider=Shop(self.db)
        self.v=self.api.product['variants'][0]
        self.limit=patch.object(m.auth,'throttle')
        self.limit.start()
        self.addCleanup(self.limit.stop)
        self.assertTrue(m.scm_desk.ready(self.engine))

    def call(self,actor,op,row=None,**args):
        if row:args.update(id=row['id'],rev=row['rev'])
        return m.handle(KEY,self.engine,dict(op=op,proof=sign(actor),**args))

    def new(self,actor=None,price=27000):
        return self.call(actor or self.actor,'create',product='92',variant='88',price=price)['offer']

    def accept(self):
        return self.call(OWNER,'accept',self.new())['offer']

    def code(self):
        r=self.accept()
        with patch.object(m.codes,'issue',return_value='332') as send:
            result=self.call(self.actor,'pay',r)
            self.assertEqual(send.call_args.kwargs['variant'],'88')
            self.assertEqual(send.call_args.kwargs['discount'],8000)
            self.assertEqual(send.call_args.kwargs['expires'],self.t+43200)
            self.assertEqual(result['coupon'],self.call(self.actor,'pay',result['offer'])['coupon'])
            self.assertEqual(send.call_count,1)
        return result['coupon']

    def order(self,paid=True):
        code=self.code()
        o=self.api.add(customer={'id':self.actor},total_discounts=8000,total_price=47000,
                       discount_codes=[dict(code=code,amount=8000)])
        o['line_items'][0].update(quantity=1,sku=self.v['sku'])
        if paid:o.update(financial_status='paid',paid_on=iso(self.t))
        return o

    def test_basket_visible_only_to_signed_buyer_and_does_not_issue(self):
        self.assertEqual(self.call(self.actor,'basket')['items'],[])
        r=self.accept()
        self.assertEqual(self.call(self.alt,'basket')['items'],[])
        with self.assertRaises(Stop):
            self.call(self.alt,'basket',cid=self.actor)
        basket=self.call(self.actor,'basket')
        self.assertFalse(basket['more'])
        self.assertEqual([item['id'] for item in basket['items']],[r['id']])
        self.assertTrue({'code','coupon','customer','suggested','tag'}.isdisjoint(basket['items'][0]))
        self.assertNotIn('SCMO',json.dumps(basket))
        self.t+=43200
        self.assertEqual(self.call(self.actor,'basket')['items'],[])
        self.assertEqual(self.api.posts,[])

    def test_counter_round_and_acceptance_require_the_other_side(self):
        r=self.new()
        self.assertNotIn('customer',r)
        self.assertEqual(self.call(self.alt,'mine')['items'],[])
        for actor,op in ((self.actor,'accept'),(self.alt,'accept'),(OWNER,'withdraw'),(self.alt,'withdraw')):
            with self.assertRaises(Stop):self.call(actor,op,r)
        with self.assertRaises(Stop):self.call(self.alt,'inbox')
        with self.assertRaises(Stop):self.call(OWNER,'counter',r,price=r['price'])
        s=self.call(OWNER,'counter',r,price=31000)['offer']
        self.assertEqual((s['customer'],s['state'],s['side']),(self.actor,'counter','shop'))
        with self.assertRaises(Stop):self.call(OWNER,'accept',r)
        with self.assertRaisesRegex(Stop,'duplicate'):self.call(self.actor,'counter',s,price=29000)
        with self.assertRaisesRegex(Stop,'duplicate'):self.new(price=29000)
        self.assertEqual(self.call(self.actor,'mine')['items'][0]['rev'],s['rev'])
        self.t+=80300
        accepted=self.call(self.actor,'accept',s)['offer']
        self.assertEqual((accepted['price'],accepted['expires']),(31000,self.t+43200))
        self.assertNotIn('code',accepted)
        self.assertEqual(self.api.posts,[])
        self.assertEqual(self.v['price'],35000)

    def test_double_click_and_stock_contention(self):
        def send(actor):
            try:return self.new(actor)
            except Stop as e:return e.reason
        with ThreadPoolExecutor(2) as pool:rows=list(pool.map(send,[self.actor]*2))
        self.assertIn('duplicate',rows)
        first=next(v for v in rows if type(v) is dict)
        second=self.new(self.alt)
        def accept(row):
            try:return self.call(OWNER,'accept',row)['offer']['state']
            except Stop as e:return e.reason
        with ThreadPoolExecutor(2) as pool:results=list(pool.map(accept,[first,second]))
        self.assertCountEqual(results,['accepted','stock'])

    def test_invalid_qty_price_and_owner(self):
        for n in (True,1.0,0,-1,'25000',35000,35001):
            with self.assertRaises(Stop):self.new(price=n)
        with self.assertRaises(Stop):self.new(OWNER)
        with self.assertRaises(Stop):self.call(self.actor,'create',product='92',variant='88',price=2,quantity=9)
        with self.assertRaises(Stop):self.call(self.actor,'create',product='92',variant='87',price=2)
        self.v.update(price=1000)
        self.assertEqual(self.new(price=1)['price'],1)

    def test_stock_sale_and_auction_guards(self):
        for changes in ({'inventory_quantity':0},{'inventory_quantity':-1},{'requires_shipping':False},
                        {'sku':'SCM-WIN-ABC'},{'sku':'SCM-WIN-SHIP-2'},{'gift_card':True}):
            with patch.dict(self.v,changes),self.assertRaises(Stop):self.new()
        for changes in ({'name':'Phiên 25/12/2026 00:00 · DAKA'},{'published_on':None},{'product_type':'Thanh toán đấu giá'}):
            with patch.dict(self.api.product,changes),self.assertRaises(Stop):self.new()
        self.api.product.update(name='Box Pre-order',tags='preorder')
        r=self.new()
        self.v.update(price=33000)
        with self.assertRaises(Stop):self.call(OWNER,'accept',r)
        self.v.update(price=35000,inventory_quantity=0)
        with self.assertRaises(Stop):self.call(OWNER,'accept',r)
        self.assertEqual(self.call(OWNER,'decline',r)['offer']['state'],'declined')

    def test_expiry_does_not_reset_the_buyer_limit(self):
        r=self.new()
        self.t+=86400
        with self.assertRaises(Stop):self.call(OWNER,'accept',r)
        self.assertEqual(self.call(self.actor,'mine')['items'][0]['state'],'expired')
        with self.assertRaisesRegex(Stop,'duplicate'):self.new()
        r=self.call(OWNER,'accept',self.new(self.alt))['offer']
        self.t+=43200
        with self.assertRaises(Stop):self.call(self.alt,'pay',r)
        with self.assertRaisesRegex(Stop,'duplicate'):self.new(self.alt)
        self.assertEqual(self.api.posts,[])

    def test_history_is_per_signed_account_and_variant_and_not_paged(self):
        self.v.update(inventory_quantity=10)
        self.api.product['variants'].append(dict(self.v,id=89,sku='SCM-B',title='Xanh'))
        self.call(OWNER,'decline',self.new())
        self.t+=60*m.DAY
        self.call(self.actor,'create',product=92,variant=89,price=25000)
        with patch.object(m,'PAGE',1):
            self.assertTrue(self.call(self.actor,'mine')['more'])
            self.assertEqual(self.call(self.actor,'eligibility',product='92'),
                             dict(now=self.t,offered=['88','89']))
        self.assertEqual(self.call(self.alt,'eligibility',product=92)['offered'],[])
        self.assertEqual(self.call(self.actor,'eligibility',product=93)['offered'],[])
        with self.assertRaises(Stop):self.call(self.alt,'eligibility',product='92',cid=self.actor)
        with patch.object(m,'_listing',side_effect=AssertionError):
            with self.assertRaisesRegex(Stop,'duplicate'):
                self.call(self.actor,'create',product=92,variant=88,price=30000)
        self.assertEqual(self.new(self.alt)['state'],'pending')

    def test_all_states_and_preexisting_duplicate_history_are_preserved(self):
        first=self.new()
        other=self.call(OWNER,'decline',self.new(self.alt))['offer']
        with self.db.tx() as tx:
            tx.do('UPDATE scma_buy_offer SET cid=? WHERE id=?',self.actor,other['id'])
            for cmd in m.SCHEMA.split(';'):
                if cmd.strip():tx.do(cmd)
        self.assertEqual(self.call(self.actor,'eligibility',product='92')['offered'],['88'])
        self.assertEqual({r['id'] for r in self.call(self.actor,'mine')['items']},{first['id'],other['id']})
        with self.assertRaisesRegex(Stop,'duplicate'):self.new()
        with self.db.tx() as tx:
            tx.do('UPDATE scma_buy_offer SET cid=? WHERE id=?',self.alt,other['id'])
        for state in ('pending','counter','accepted','declined','withdrawn','expired',
                      'ordered','cancelled','review','paid'):
            with self.db.tx() as tx:
                tx.do('UPDATE scma_buy_offer SET state=? WHERE cid=?',state,self.actor)
            with self.subTest(state=state),self.assertRaisesRegex(Stop,'duplicate'):self.new()
        self.assertEqual([r['id'] for r in self.call(self.actor,'mine')['items']],[first['id']])

    def test_offer_created_and_declined_during_catalog_read_still_counts(self):
        lookup=m._listing
        def race(*args):
            result=lookup(*args)
            with patch.object(m,'_listing',lookup):
                self.call(OWNER,'decline',self.new(price=22000))
            return result
        with patch.object(m,'_listing',side_effect=race),self.assertRaisesRegex(Stop,'duplicate'):
            self.new()
        rows=self.call(self.actor,'mine')['items']
        self.assertEqual([(r['price'],r['state']) for r in rows],[(22000,'declined')])

    def test_buyer_cannot_retract_pending_offer_or_counteroffer(self):
        def blocked(op):
            before=self.call(self.actor,'mine')['items'][0]
            with self.assertRaises(Stop) as err:self.call(self.actor,op,before)
            if op=='withdraw':self.assertEqual(err.exception.status,400)
            self.assertEqual(self.call(self.actor,'mine')['items'][0],before)

        first=self.new()
        blocked('withdraw')
        blocked('decline')
        counter=self.call(OWNER,'counter',first,price=31000)['offer']
        blocked('withdraw')
        self.assertEqual(self.call(self.actor,'decline',counter)['offer']['state'],'declined')
        with self.assertRaisesRegex(Stop,'duplicate'):self.new()

    def test_manual_private_code_restricted_to_owner_and_then_buyer(self):
        self.engine.offers_auto=False
        r=self.accept()
        c=r['suggested']
        self.assertNotIn(c,json.dumps(self.call(self.actor,'mine')))
        self.assertTrue(self.call(self.actor,'pay',r)['manual'])
        with self.assertRaises(Stop):self.call(self.actor,'attach',r,coupon=c)
        with self.assertRaises(Stop):self.call(OWNER,'attach',r,coupon='ANY')
        s=self.call(OWNER,'attach',r,coupon=c)['offer']
        with self.assertRaises(Stop):self.call(self.alt,'pay',s)
        self.assertEqual(self.call(self.actor,'pay',s)['coupon'],c)
        self.assertNotIn(c,json.dumps(self.call(OWNER,'inbox')))

    def test_uncertain_issue_never_repeated_or_exposed(self):
        r=self.accept()
        with patch.object(m.codes,'issue',side_effect=TimeoutError) as send:
            for _ in range(2):
                with self.assertRaises(Stop):self.call(self.actor,'pay',r)
            self.assertEqual(send.call_count,1)
        self.assertEqual(self.call(self.actor,'mine')['items'][0]['state'],'review')
        self.assertNotIn('SCMO',str(self.call(self.actor,'mine')))

    def test_simultaneous_checkout_only_issues_once(self):
        from threading import Event
        issuing,release=Event(),Event()
        row=self.accept()
        def issue(*args,**kwargs):
            issuing.set()
            self.assertTrue(release.wait(5))
            return '777'
        with patch.object(m.codes,'issue',side_effect=issue) as send, ThreadPoolExecutor(2) as pool:
            first=pool.submit(self.call,self.actor,'pay',row)
            try:
                self.assertTrue(issuing.wait(5))
                with self.assertRaises(Stop):self.call(self.actor,'pay',row)
            finally:release.set()
            result=first.result()
            self.assertEqual(self.call(self.actor,'pay',result['offer'])['coupon'],result['coupon'])
            self.assertEqual(send.call_count,1)

    def test_native_order_payment_and_fulfillment(self):
        o=self.order(False)
        with self.db.tx() as tx:self.assertFalse(receipts.release_ok(tx,o))
        expiry.sweep(self.engine)
        self.assertEqual(self.call(self.actor,'mine')['items'][0]['state'],'ordered')
        o.update(financial_status='paid',paid_on=iso(self.t))
        expiry.sweep(self.engine)
        self.assertEqual(self.call(self.actor,'mine')['items'][0]['state'],'paid')
        self.assertFalse(self.api.posts)
        with self.db.tx() as tx:
            self.assertTrue(receipts.release_ok(tx,o))
            self.assertFalse(receipts.release_ok(tx,dict(o,discount_codes=[],total_discounts=0)))
            self.assertEqual(shipping.summary(tx,shipping._project(o),self.t)['state'],'ready')
            short=shipping._project(dict(o,paid_on=None))
            self.assertEqual(shipping.summary(tx,short,self.t)['state'],'ready')
            with self.assertRaises(Stop):shipping.verify(tx,short,self.t)
            self.assertEqual(shipping.summary(tx,dict(short,total_price=1),self.t)['state'],'review')
            self.assertNotIn('SCMO',str(shipping._project(o)))
        self.assertNotIn(o['discount_codes'][0]['code'],str(self.call(OWNER,'inbox')))

    def test_reused_code_or_wrong_account_stops_fulfillment(self):
        o=self.order()
        for change in (dict(customer={'id':self.alt}),dict(total_price=35000),dict(total_discounts=0),
                       dict(paid_on=iso(self.t+43200)),dict(line_items=[dict(o['line_items'][0],quantity=2)]),
                       dict(line_items=[dict(o['line_items'][0],variant_id=999)])):
            bad=dict(o,**change)
            receipts.observe(self.db,[bad])
            with self.db.tx() as tx:
                self.assertFalse(receipts.release_ok(tx,bad))
                self.assertEqual(shipping.summary(tx,shipping._project(bad),self.t)['state'],'review')
        receipts.observe(self.db,[o])
        with self.db.tx() as tx:self.assertFalse(receipts.release_ok(tx,dict(o,id=993)))

    def test_partner_net_amount_verified_even_if_line_allocations_missing(self):
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,active) VALUES('44',1)")
            tx.do("""INSERT INTO scma_partner_product
                     (cid,opkey,digest,token,pid,name,price,created,stage,variants)
                     VALUES('44','a','abc','def','92','Toploader',35000,?,'published',?)""",
                     self.t-120,json.dumps({'88':'SCM-SP-1'}))
        self.v['sku']='SCM-SP-1'
        with self.assertRaises(Stop):self.new('44')
        o=self.order()
        receipts.observe(self.db,[o])
        with self.db.tx() as tx:
            owned=partners._owned(tx,'44',owner=True)
            result=partners._project(o,owned,self.t)
            self.assertEqual(finance._amount(tx,'44',o,result[0],result[1],owned)[0],27000)
            self.assertIsNone(finance._amount(tx,'44',dict(o,customer={'id':self.alt}),result[0],result[1],owned))
            self.assertEqual(finance._fee(27000,500),1350)

    def test_offers_http_auth_and_no_role_injection(self):
        srv=FastMCP('offer test',stateless_http=True,json_response=True)
        m.install(srv,KEY,self.engine)
        with TestClient(srv.streamable_http_app()) as c:
            path='/scm/offers'
            def req(body,origin=HOST):
                return c.post(path,json=body,headers={'Origin':origin})
            self.assertEqual(req({'op':'mine'}).status_code,401)
            self.assertEqual(req({'op':'eligibility','product':'92'}).status_code,401)
            self.assertEqual(req({'op':'eligibility','proof':sign(self.actor),'product':'92'}).json(),
                             dict(now=self.t,offered=[]))
            self.assertEqual(req({'op':'mine','proof':fixture.proof()}).status_code,401)
            self.assertEqual(req({'op':'mine','proof':sign(self.actor)},'https://other.example').status_code,403)
            self.assertEqual(req({'op':'inbox','proof':sign(self.actor)}).status_code,403)
            self.assertNotEqual(req({'op':'mine','owner':True,'proof':sign(self.actor)}).status_code,200)
            self.assertTrue(req({'op':'inbox','proof':sign(OWNER)}).json()['owner'])
            self.assertIn('no-store',req({'op':'mine','proof':sign(self.actor)}).headers['cache-control'])
            self.assertEqual(c.get(path+'.js').status_code,200)
