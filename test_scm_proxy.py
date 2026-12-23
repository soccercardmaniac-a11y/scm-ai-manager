"""Offline fixtures only. No network, provider orders, or live funds."""
from concurrent.futures import ThreadPoolExecutor
import json
import unittest
from unittest.mock import patch
from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient
import scm_identity
import test_scm_public as public
from scm_desk import mutate,detail
from scm_identity import Stop
from scm_ledger import HOLD
from scm_public import PILOT,PRIVATE
from test_scm_desk import cmd,OWNER,KEY,proof
from test_scm_ledger import iso

class Proxy(unittest.TestCase):
    setUp=public.Public.setUp
    tearDown=public.Public.tearDown
    reopen=public.Public.reopen
    make_order=public.Public.make_order
    day_request=public.Public.day_request
    rehearsal=public.Public.rehearsal

    def demo(self,scope='public'):
        return mutate(self.engine,OWNER,self.day_request(scope))['id']

    def sale(self,lot='sale'):
        self.db.schedule(lot,'DAKA','https://scmhobbystore.com/p.jpg',self.t,self.t+3600,1000000,10000)
        return lot

    def show(self,lot,cid=None):
        return next(i for i in self.db.snapshot(cid)['lots'] if i['id']==lot)

    def join(self,lot,cid,method='qr'):
        return self.engine.handle(cid,cmd('join',lot=lot,amount=HOLD,method=method))

    def fund(self,lot,cid,n=0):
        q=self.join(lot,cid)['ticket']
        receipt=self.make_order(q['code'],cid,401+n,601+n)
        self.t+=4
        self.db.reconcile(*receipt)
        self.db.reconcile(*receipt)
        self.assertTrue(self.show(lot,cid)['held'])
        return q

    def offer(self,lot,cid,price,n):
        return self.engine.handle(cid,cmd('maxBid',lot=lot,price=price,version=n))

    def test_demo_private_proxy_and_refund(self):
        lot=self.demo()
        for n,uid in enumerate((OWNER,'22','33')):self.fund(lot,uid,n)
        before=self.show(lot)
        self.assertEqual((before['price'],before['next'],before['bids'],before['participants']),(0,10000,0,3))
        self.assertNotIn('myMax',before)
        first=cmd('maxBid',lot=lot,price=130000,version=0)
        self.engine.handle(OWNER,first)
        self.engine.handle(OWNER,first)
        self.assertRaises(Stop,self.engine.handle,OWNER,dict(first,price=230000))
        self.assertEqual(self.show(lot)['price'],10000)
        self.assertEqual(self.show(lot,OWNER)['next'],140000)
        self.assertEqual(self.show(lot,'22')['next'],20000)
        self.offer(lot,OWNER,150000,1)
        self.assertEqual(self.show(lot,OWNER)['myMax'],150000)
        self.assertEqual(self.show(lot)['bids'],1)
        self.assertEqual(self.show(lot)['price'],10000)
        self.offer(lot,'22',80000,1)
        self.assertEqual(self.show(lot)['price'],90000)
        self.assertTrue(self.show(lot,OWNER)['leading'])
        self.assertFalse(self.show(lot,'22')['leading'])
        self.assertEqual(self.show(lot,OWNER)['next'],160000)
        self.assertEqual(self.show(lot,'22')['myMax'],80000)
        for out in (self.show(lot),self.show(lot,'33'),detail(self.db,dict(id=lot))):
            self.assertNotIn('150000',json.dumps(out))
            self.assertNotIn('130000',json.dumps(out))
        self.reopen()
        self.offer(lot,'33',150000,2)
        self.assertTrue(self.show(lot,OWNER)['leading'])
        self.assertEqual(self.show(lot)['price'],150000)
        self.offer(lot,'22',210000,3)
        self.assertTrue(self.show(lot,'22')['leading'])
        self.assertEqual(self.show(lot)['price'],160000)
        self.assertEqual(len(self.show(lot)['recentBids']),4)
        self.assertTrue(self.show(lot,'22')['recentBids'][0]['mine'])
        self.assertFalse(self.show(lot,OWNER)['recentBids'][0]['mine'])
        self.t=self.show(lot)['end']
        self.db.tick()
        self.db.tick()
        self.assertTrue(self.show(lot,'22')['highest'])
        self.assertIsNone(detail(self.db,dict(id=lot))['item']['due'])
        for uid in (OWNER,'22','33'):
            wallet=self.db.snapshot(uid)['wallet']
            self.assertEqual((wallet['free'],wallet['held'],len(wallet['history'])),(HOLD,0,3))
            self.assertRaises(Stop,self.engine.handle,uid,cmd('pay',lot=lot))

    def test_sale_winner_charged_public_price_only(self):
        lot=self.sale()
        self.fund(lot,'22')
        self.fund(lot,'33',1)
        self.offer(lot,'22',1290000,0)
        self.assertEqual(self.show(lot)['price'],1000000)
        self.engine.handle('33',cmd('bid',method='held',lot=lot,price=1010000,version=1))
        self.assertEqual(self.show(lot)['price'],1020000)
        self.assertTrue(self.show(lot,'22')['leading'])
        self.offer(lot,'33',1910000,2)
        self.t=self.show(lot)['end']
        self.db.tick()
        sale=self.show(lot,'33')
        self.assertEqual((sale['price'],sale['due'],sale['winner']),(1300000,1280000,True))
        self.assertEqual(self.db.snapshot('22')['wallet']['free'],HOLD)
        self.assertEqual(self.db.snapshot('33')['wallet']['free'],0)
        self.assertNotIn('1910000',json.dumps(self.show(lot)))

    def test_legacy_bids_migrate_without_increasing_limit(self):
        lot=self.demo()
        self.fund(lot,'22')
        self.fund(lot,'33',1)
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_bid VALUES(?,1,?,10000,?)',lot,'22',self.t)
            tx.do('UPDATE scma_lot SET price=10000,bids=1 WHERE id=?',lot)
            tx.do('UPDATE scma_exercise SET leader=? WHERE lot=?','22',lot)
        self.assertEqual(self.show(lot,'22')['myMax'],10000)
        self.offer(lot,'33',170000,1)
        self.assertEqual(self.show(lot)['price'],20000)
        self.engine.handle('22',cmd('practiceBid',lot=lot,price=30000,version=2,method='held'))
        self.assertEqual(self.show(lot)['price'],40000)
        self.assertTrue(self.show(lot,'33')['leading'])

    def test_no_entry_no_implicit_bid_and_no_overwrite(self):
        lot=self.demo()
        self.assertRaises(Stop,self.offer,lot,'22',30000,0)
        req=cmd('join',lot=lot,amount=HOLD,method='qr')
        for bad in (dict(amount=1),dict(amount=20000.0),dict(method='free'),dict(method='held')):
            self.assertRaises(Stop,self.engine.handle,'22',dict(req,**bad))
        self.assertRaises(Stop,self.join,lot,'22','wallet')
        with ThreadPoolExecutor(3) as pool:
            codes=list(pool.map(lambda n:self.join(lot,'22')['ticket']['code'],range(5)))
        self.assertEqual(len(set(codes)),1)
        self.assertRaises(Stop,self.offer,lot,'22',30000,0)
        self.fund(lot,'22')
        self.assertRaises(Stop,self.join,lot,'22')
        for price in (-1,0,10001,'10000',10000.0,True,10000010000):
            self.assertRaises(Stop,self.offer,lot,'22',price,0)
        self.fund(lot,'33',1)
        def race(who):
            try:self.offer(lot,who,30000,0)
            except Stop as error:return error.reason
            return 'OK'
        with ThreadPoolExecutor(2) as pool:self.assertCountEqual(list(pool.map(race,['22','33'])),['OK','price'])
        self.assertEqual(self.show(lot)['bids'],1)
        self.t=self.show(lot)['end']-15
        self.assertRaises(Stop,self.join,lot,OWNER)
        self.t+=15
        self.assertRaises(Stop,self.offer,lot,'22',50000,1)

    def test_owner_visibility_and_eligibility(self):
        lot=self.demo('owner')
        self.assertRaises(Stop,self.join,lot,'33')
        self.assertRaises(Stop,self.offer,lot,'33',30000,0)
        self.assertFalse(self.show(lot,'33')['qrReady'])
        sale=self.sale()
        api=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        scm_identity.install(api,'test',KEY,self.engine.info,self.engine)
        with TestClient(api.streamable_http_app()) as c:
            c.headers.update({'origin':scm_identity.HOST})
            for op in ('join','maxBid','topup'):
                resp=c.post('/scm/auction/v1',json=cmd(op,proof=proof(),lot=sale,amount=HOLD,method='qr',price=1000000,version=0))
                self.assertEqual((resp.status_code,resp.json()['error']),(403,'owner_bid'))
            # Stale public forms are retired even for the owner in a rehearsal.
            resp=c.post('/scm/auction/v1',json=cmd('join',proof=proof(),lot=lot,amount=HOLD,method='qr'))
            self.assertEqual((resp.status_code,resp.json()['error']),(409,'offline'))
            resp=c.post('/scm/auction/v1',json=cmd('topup',proof=proof(),lot=lot,amount=HOLD))
            self.assertEqual(resp.status_code,200)
            self.assertEqual(resp.json()['ticket']['kind'],'topup')
        for item in (PILOT,PRIVATE):self.assertRaises(Stop,self.join,item,OWNER)

    def test_free_demo_not_chargeable(self):
        lot=self.rehearsal(0)
        self.assertRaises(Stop,self.join,lot,OWNER)
        self.assertRaises(Stop,self.offer,lot,OWNER,50000,0)
        self.assertFalse(self.show(lot).get('proxy'))
        self.assertFalse(detail(self.db,dict(id=lot))['orders'])

    def test_wallet_after_failed_form_and_expiry(self):
        warmup=self.sale()
        for idx,uid in enumerate(('22','33')):self.fund(warmup,uid,idx)
        self.t=self.show(warmup)['end']
        self.db.tick()
        lot=self.demo()
        for uid in ('22','33'):
            q=self.join(lot,uid)['ticket']
            self.assertRaises(Stop,self.join,lot,uid,'wallet')
            with self.db.tx() as tx:
                tx.do("INSERT INTO scma_inline VALUES(?,'provider_form')",q['code'])
            self.assertTrue(self.show(lot,uid)['intent']['canUseWallet'])
            if uid=='33':
                self.t+=301
                self.assertIsNone(self.show(lot,uid)['intent'])
            req=cmd('join',lot=lot,amount=HOLD,method='wallet')
            for _ in range(2):self.engine.handle(uid,req)
            self.assertRaises(Stop,self.join,lot,uid,'wallet')
            self.assertTrue(self.show(lot,uid)['held'])
            self.assertEqual(self.show(lot,uid)['bids'],0)
            self.assertEqual(self.db.snapshot(uid)['wallet']['held'],HOLD)

    def test_demo_join_late_discovery_of_in_time_receipt(self):
        lot=self.demo()
        code=self.join(lot,'22')['ticket']['code']
        args=self.make_order(code,'22')
        pending=dict(args[2],financial_status='pending',paid_on=None)
        self.t+=4
        self.db.reconcile(code,'501',pending,[])
        self.t+=300
        self.db.tick()
        self.db.reconcile(code,'501',pending,[])
        self.assertRaises(Stop,self.join,lot,'22')
        self.assertIn(code,[q['code'] for q in self.db.reconcile_list()])
        self.db.reconcile(*args)
        self.assertTrue(self.show(lot,'22')['held'])
        self.assertEqual(self.show(lot,'22')['bids'],0)

    def test_order_must_be_void_before_retry(self):
        for idx,lot in enumerate((self.sale(),self.demo())):
            code=self.join(lot,'22')['ticket']['code']
            oid=str(451+idx)
            args=self.make_order(code,'22',oid)
            pending=dict(args[2],financial_status='pending',paid_on=None)
            self.t+=4
            self.db.reconcile(code,oid,pending,[])
            self.t+=300
            self.db.tick()
            self.assertRaises(Stop,self.join,lot,'22')
            self.assertIn(code,[q['code'] for q in self.db.reconcile_list()])
            cancelled=dict(pending,cancelled_on=iso(self.t-1))
            self.db.reconcile(code,oid,cancelled,args[3])
            self.assertRaises(Stop,self.join,lot,'22')
            self.db.reconcile(code,oid,dict(cancelled,note='unrelated'),[])
            self.assertRaises(Stop,self.join,lot,'22')
            self.db.reconcile(code,oid,cancelled,[])
            self.assertNotEqual(code,self.join(lot,'22')['ticket']['code'])
            self.db.reconcile(*args)
            self.assertEqual(self.db.snapshot('22')['wallet']['held'],0)

    def test_activate_join(self):
        lot=self.demo()
        with patch('scm_ledger.load_member',return_value=self.t) as activate:
            result=self.engine.handle('444',cmd('join',lot=lot,amount=HOLD,method='qr',activate=True))
        self.assertTrue(result['opened'])
        self.assertEqual(result['ticket']['amount'],HOLD)
        self.assertFalse(self.show(lot,'444')['held'])
        activate.assert_called_once()

    def test_unresolved_after_window_cannot_credit_or_pay_twice(self):
        lot=self.demo()
        code=self.join(lot,'22')['ticket']['code']
        receipt=self.make_order(code,'22')
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_inline VALUES(?,'submitting')",code)
        self.t+=302
        self.assertEqual(self.show(lot,'22')['intent']['status'],'review')
        self.assertRaises(Stop,self.join,lot,'22')
        self.t+=1800
        self.db.tick()
        self.db.reconcile(*receipt)
        self.assertRaises(Stop,self.join,lot,'22')
        self.assertFalse(self.show(lot,'22')['held'])
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT status FROM scma_intent WHERE code=?',code)['status'],'review')

    def test_superseded_request_cannot_compete_with_current_payment(self):
        lot=self.demo()
        code=self.join(lot,'22')['ticket']['code']
        previous=self.make_order(code,'22')
        self.t+=302
        second=self.join(lot,'22')['ticket']
        self.assertNotEqual(second['code'],code)
        self.db.reconcile(*previous)
        self.db.reconcile(*self.make_order(second['code'],'22',502,702))
        self.assertFalse(self.show(lot,'22')['held'])
        self.assertEqual(self.show(lot,'22')['intent']['status'],'review')
        self.assertRaises(Stop,self.join,lot,'22')
