import time,unittest,tempfile,uuid,threading
from unittest.mock import patch
from types import SimpleNamespace as R
from scm_ledger import Ledger,Engine
from scm_identity import Stop
from scm_ops import process,localtime
from scm_hold import proposed,run,SKU
from scm_evidence import Sapo
from test_scm_ledger import T,GATE,emit
class Gateway(Sapo):
    def __init__(self):self.gateway=GATE;self.orders=[]
    def client(self):return self
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def read(self,c,path,**args):
        if path=='orders.json':return {'orders':self.orders}
        if path=='orders/501.json':return {'order':self.orders[0]}
        if path=='orders/501/transactions.json':return {'transactions':self.payment}
        if path=='products/100742234.json':return {'product':self.deposit}
        raise AssertionError('Unexpected API resource')
class Ops(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.t=T
        self.db=Ledger(self.directory.name+'/test.sqlite',GATE,'244307329',True,lambda:self.t)
        self.s=Gateway()
        self.s.deposit=proposed()
        self.s.deposit.update(id=100742234)
        self.s.deposit['variants'][0]['id']=244307329
        self.arg=R(action='schedule',lot='test_1',title='Thẻ',image='https://scmhobbystore.com/a.webp',start='2026-12-22T11:00',stop='2026-12-23T21:00',step=10000,opening=1000000)
        self.t=localtime('2026-12-22T12:00')
    def open(self):
        self.s.deposit.update(published_on='2026-12-20T12:00:00+07:00')
        self.s.deposit['variants'][0]['inventory_quantity']=15
        process(self.db,self.s,self.arg)
    def test_schedule(self):
        out={}
        run(None,lambda *a:{'product':self.s.deposit},None,out)
        self.assertEqual(out['hold_item'],'draft_verified')
        self.assertRaises(Stop,process,self.db,self.s,self.arg)
        self.open()
        self.assertEqual(len(self.db.snapshot()['lots']),1)
        self.assertRaises(Stop,process,self.db,self.s,R(action='cancel',lot='test_1',bids=1))
        process(self.db,self.s,R(action='cancel',lot='test_1',bids=0))
        self.assertEqual(self.db.snapshot()['lots'],[])
    def test_poll(self):
        self.open()
        self.db.register('11',self.t)
        code=self.db.command('11',{'key':str(uuid.uuid4()),'op':'bid','lot':'test_1','price':1000000,'version':0,'method':'qr'})
        order=emit(code,t=self.t)
        order[2]['line_items'][0]['variant_id']=244307329
        self.s.orders=[order[2]]
        self.s.payment=order[3]
        self.t+=10
        self.s.observe(self.db.reconcile_list(),self.db.reconcile)
        self.assertEqual(self.db.snapshot('11')['wallet']['held'],20000)
        self.assertEqual(self.db.reconcile_list(),[])
        self.db.validate()
    def test_two_orders_review(self):
        self.open()
        self.db.register('11',self.t)
        code=self.db.command('11',{'key':str(uuid.uuid4()),'op':'bid','lot':'test_1','price':1000000,'version':0,'method':'qr'})
        self.s.orders=[emit(code,t=self.t)[2],emit(code,order='502',t=self.t)[2]]
        self.s.observe(self.db.reconcile_list(),self.db.reconcile)
        self.assertEqual(self.db.snapshot('11')['lots'][0]['intent']['status'],'review')
        self.assertEqual(self.db.snapshot('11')['wallet']['held'],0)
    def test_enrolment(self):
        engine=Engine.__new__(Engine)
        engine.db=self.db;engine.provider=self.s
        with patch('scm_ledger.load_member',side_effect=[None,T]):
            self.assertFalse(engine.handle('11',{'op':'view'})['opened'])
            self.assertTrue(engine.handle('11',{'op':'open'})['opened'])
            self.assertEqual(engine.handle('11',{'op':'view'})['wallet']['free'],0)
            self.assertIsNone(engine.public()['wallet'])
if __name__=='__main__':unittest.main()
