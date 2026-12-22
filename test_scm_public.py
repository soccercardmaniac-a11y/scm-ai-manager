"""Local Sapo stub and temporary store. No customer, product or bank calls."""
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch

from scm_desk import mutate,handle,overview,detail
from scm_disk import backup
from scm_identity import account_ref,Stop
from scm_ledger import Engine,Ledger,HOLD
from scm_public import PILOT,LENGTH,sweep
from scm_qr_trial import start,poll,VARIANT
from test_scm_desk import cmd,proof,KEY,OWNER
from test_scm_ledger import T,GATE,emit,iso
from test_scm_qr import Sandbox

class Public(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=tmp.name+'/db'
        self.env=self.enterContext(patch.dict('os.environ',dict(
            SCM_AUCTION_OWNER_REF=account_ref(KEY,OWNER),SCM_AUCTION_TRIAL='0',
            SCM_AUCTION_ENABLE='verified',SCM_SETTLEMENT_CHECK='passed',
            SCM_QR_GATEWAY=GATE,SCM_HOLD_VARIANT=VARIANT),clear=True))
        self.enterContext(patch('scm_ledger.db_path',return_value=self.path))
        self.t=T
        self.api=Sandbox()
        db=Ledger(self.path,GATE,VARIANT,clock=lambda:self.t)
        self.assertFalse(Engine('','',{}).db.live)
        old=SimpleNamespace(provider=self.api,db=db,info=dict(backup='verified',audit='balanced',
            scheduler='ready',qr_metadata='verified_retail_receipt'))
        q=start(old,OWNER,cmd('testQr',amount=HOLD))
        _,_,o,self.api.payment=self.make_order(q['code'],OWNER,599,799)
        self.api.orders=[o]
        self.t+=3
        with patch.object(self.api,'read',side_effect=lambda c,path,**kw:
                {'order':o} if path=='orders/599.json' else
                {'transactions':self.api.payment} if path=='orders/599/transactions.json' else
                Sandbox.read(self.api,c,path,**kw)):poll(old)
        self.assertEqual(old.info['qr_trial_state'],'verified')
        self.api.orders=[]
        self.api.writes.clear()
        self.reopen()
        for cid in (OWNER,'22','33'):self.db.register(cid,T)
        self.begin=self.t
        self.stop=self.begin+LENGTH
        self.start=cmd('openPilot',amount=HOLD,duration=1800)

    def reopen(self):
        self.engine=Engine('','',{})
        self.engine.info.update(state='live_verified',scheduler='ready',qr_checkout='ready',manager_configured=True)
        self.engine.provider=self.api
        self.db=self.engine.db
        self.db.now=lambda:self.t
        self.assertTrue(self.db.live)

    def tearDown(self):
        self.assertTrue(self.db.validate())
        backup(self.path,restore=True)

    def make_order(self,code,cid=OWNER,order=501,tx=701):
        args=emit(code,cid,str(order),str(tx),self.t)
        args[2]['line_items'][0]['variant_id']=int(VARIANT)
        args[3][0]['receipt']['payment_type']='MBBANK'
        return args

    def launch(self):
        return handle(KEY,self.engine,self.engine.info,dict(self.start,proof=proof()))

    def reserve(self,cid=OWNER,method='qr'):
        req=cmd('holdTest',lot=PILOT,amount=HOLD,method=method)
        return self.engine.handle(cid,req)

    def checkout(self,cid,code):
        return self.engine.handle(cid,dict(op='checkout',code=code))

    def test_private_and_one_time(self):
        self.assertRaises(Stop,handle,KEY,self.engine,self.engine.info,dict(self.start,proof=proof('22')))
        self.assertRaises(Stop,mutate,self.engine,OWNER,dict(self.start,amount=12))
        self.assertRaises(Stop,mutate,self.engine,OWNER,dict(self.start,duration=600))
        self.assertRaises(Stop,self.reserve)
        self.assertNotIn('pilot',self.engine.public())
        self.assertEqual(self.launch()['id'],PILOT)
        self.assertEqual(self.launch()['id'],PILOT)
        public=self.engine.public()
        self.assertEqual(public['pilot']['end']-public['pilot']['start'],1800)
        self.assertIsNone(public['wallet'])
        self.assertFalse(public['lots'])
        self.assertNotIn('intent',public['pilot'])
        self.assertNotIn('price',public['pilot'])
        for op in ('bid','pay'):
            self.assertRaises(Stop,self.engine.handle,'22',cmd(op,lot=PILOT,price=1000000,version=0,method='qr'))
        self.assertEqual(self.api.writes,[])
        self.assertTrue(overview(self.engine)['items'][0]['pilot'])
        self.t=self.stop
        self.assertNotIn('pilot',self.engine.public())
        self.assertRaises(Stop,mutate,self.engine,OWNER,dict(self.start,key=str(uuid.uuid4())))
        self.assertRaises(Stop,self.reserve)

    def test_realistic_payment_and_return(self):
        self.launch()
        code=self.reserve()['ticket']['code']
        self.assertEqual(code,self.reserve()['ticket']['code'])
        self.assertRaises(Stop,self.checkout,'22',code)
        self.assertEqual(self.api.writes,[])
        self.assertTrue(self.checkout(OWNER,code)['ready'])
        self.assertTrue(self.api.deposit['published_on'])
        self.assertEqual(self.api.v['inventory_quantity'],1)
        self.checkout(OWNER,code)
        self.assertEqual(len(self.api.writes),2)
        _,_,order,self.api.payment=self.make_order(code)
        self.api.orders=[order]
        self.api.v.update(inventory_quantity=0)
        self.assertRaises(Stop,self.checkout,OWNER,code)
        self.t+=6
        with patch.object(self.api,'_find_orders',return_value=[]):
            self.api.observe(self.db.reconcile_list(),self.db.reconcile)
        sweep(self.engine)
        self.assertFalse(self.api.deposit['published_on'])
        self.assertEqual(self.db.snapshot(OWNER)['wallet']['held'],HOLD)
        self.assertRaises(Stop,self.reserve)
        self.assertRaises(Stop,self.db.command,OWNER,cmd('withdraw',amount=HOLD))
        self.reopen()
        self.t=self.stop-1
        self.assertTrue(self.db.snapshot(OWNER)['pilot']['held'])
        self.t=self.stop
        with ThreadPoolExecutor(5) as p:list(p.map(lambda _:self.db.tick(),range(8)))
        self.assertNotIn('pilot',self.engine.public())
        data=detail(self.db,dict(id=PILOT))
        self.assertIsNone(data['item']['leader'])
        self.assertIsNone(data['item']['due'])
        self.assertEqual(data['holds'][0]['status'],'returned')
        w=self.db.snapshot(OWNER)['wallet']
        self.assertEqual((w['free'],w['held'],w['wait']),(HOLD,0,0))
        self.db.command(OWNER,cmd('withdraw',amount=HOLD))
        self.assertEqual(self.db.snapshot(OWNER)['wallet']['wait'],HOLD)

    def test_order_discovered_after_close(self):
        self.launch()
        self.t=self.stop-60
        code=self.reserve()['ticket']['code']
        self.checkout(OWNER,code)
        args=self.make_order(code)
        self.t=self.stop+12
        self.db.tick()
        self.assertTrue(self.db.reconcile_list())
        sweep(self.engine)
        self.db.reconcile(*args)
        self.db.reconcile(*args)
        w=self.db.snapshot(OWNER)['wallet']
        self.assertEqual((w['free'],w['held']),(HOLD,0))
        self.assertEqual(len(w['history']),3)

    def test_multiple_members_and_cleanup(self):
        self.launch()
        codes=[self.reserve(cid)['ticket']['code'] for cid in ('22','33')]
        for cid,code in zip(('22','33'),codes):self.checkout(cid,code)
        self.assertEqual(self.api.v['inventory_quantity'],2)
        self.t+=4
        for i,cid in enumerate(('22','33')):
            args=self.make_order(codes[i],cid,501+i,701+i)
            self.t+=5
            self.db.reconcile(*args)
            sweep(self.engine)
            self.assertEqual(self.api.v['inventory_quantity'],1-i)
            self.assertEqual(bool(self.api.deposit['published_on']),not i)
        self.t=self.stop
        self.db.tick()
        for cid in ('22','33'):
            self.assertEqual(self.db.snapshot(cid)['wallet']['free'],HOLD)

    def test_do_not_reuse_owner_receipt(self):
        self.launch()
        code=self.reserve()['ticket']['code']
        self.checkout(OWNER,code)
        args=self.make_order(code,OWNER,599,799)
        self.t+=6
        self.db.reconcile(*args)
        self.assertEqual(self.db.snapshot(OWNER)['pilot']['intent']['status'],'review')
        self.assertEqual(self.db.snapshot(OWNER)['wallet']['held'],0)

    def test_late_or_unpaid(self):
        self.launch()
        code=self.reserve()['ticket']['code']
        self.checkout(OWNER,code)
        args=self.make_order(code)
        args[2]['paid_on']=iso(self.t+301)
        self.t+=302
        self.db.tick()
        self.assertRaises(Stop,self.checkout,OWNER,code)
        self.reopen()
        sweep(self.engine)
        self.assertFalse(self.api.deposit['published_on'])
        self.assertRaises(Stop,self.reserve)
        self.db.reconcile(*args)
        self.assertEqual(self.db.snapshot(OWNER)['pilot']['intent']['status'],'review')
        self.t=self.stop
        self.assertEqual(self.db.snapshot(OWNER)['wallet']['free'],0)

    def test_cancel_releases_wallet_and_qr(self):
        self.db.schedule('warmup','test','https://scmhobbystore.com/test.jpg',T,T+60,1000000,10000)
        q=self.db.command('22',cmd('bid',method='qr',price=1000000,version=0,lot='warmup'))
        args=self.make_order(q,'22',505,705)
        self.t+=5
        self.db.reconcile(*args)
        self.t+=60
        self.db.tick()
        self.launch()
        self.reserve('22','wallet')
        args=self.make_order(self.reserve()['ticket']['code'])
        self.t+=4
        self.db.reconcile(*args)
        mutate(self.engine,OWNER,cmd('cancel',id=PILOT,bids=0,participants=2))
        for cid in ('22',OWNER):self.assertEqual(self.db.snapshot(cid)['wallet']['free'],HOLD)
        self.assertNotIn('pilot',self.engine.public())
