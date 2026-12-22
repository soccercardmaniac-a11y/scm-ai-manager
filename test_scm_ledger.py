from scm_ledger import Ledger,Engine,Stop,HOLD
from scm_evidence import verdict
from scm_hold import prepare,SKU,proposed
from types import SimpleNamespace as Obj
from datetime import datetime,timezone
from tempfile import TemporaryDirectory
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import unittest,uuid,time,copy,json
def iso(n):return datetime.fromtimestamp(n,tz=timezone.utc).isoformat()
T=1797912000
from scm_bank import GATEWAY as GATE
V='65797'
def emit(code,customer='11',order='501',tx='701',t=T):
    o={'id':order,'customer':{'id':int(customer)},'source_name':'web','currency':'VND','financial_status':'paid','cancelled_on':None,'closed_on':None,'total_price':'20000.00','created_on':iso(t+1),'total_discounts':0,'note':code,'shipping_lines':[],'line_items':[{'price':20000,'quantity':1,'requires_shipping':False,'variant_id':int(V),'sku':SKU}]}
    r={'id':tx,'order_id':order,'currency':'VND','amount':20000.0,'gateway':GATE,'kind':'sale','status':'success','created_on':iso(t+2)}
    o.update(gateway=GATE,paid_on=iso(t+2))
    r.update(user_id=None,source_name='web',receipt={'order_id':order,'bank_code':'TEST','payment_type':'vietqr','reference':'test-'+tx})
    return [code,order,o,[r]]
class TestLedger(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.t=T
        self.db=Ledger(self.temp.name+'/a',GATE,V,True,lambda:self.t)
        for cid in ('11','22','33'):self.db.register(cid,T)
        self.db.schedule('lot','Thẻ kiểm thử','https://scmhobbystore.com/a.webp',T,T+3600,1000000,10000)
    def tearDown(self):
        self.assertTrue(self.db.validate())
    def cmd(self,op='bid',method='qr',n=0,lot='lot',**args):
        return dict(op=op,method=method,price=1000000+10000*n,lot=lot,key=str(uuid.uuid4()),version=n,**args)
    def post(self,uid='11',**opts):return self.db.command(uid,self.cmd(**opts))
    def wallet(self,uid='11'):return self.db.snapshot(uid)['wallet']
    def deposit(self,uid='11',oid='501',tx='701'):
        code=self.post(uid)
        args=emit(code,uid,oid,tx,self.t)
        self.t+=3
        self.db.reconcile(*args)
        return args
    def test_pending_no_bid(self):
        code=self.post()
        self.assertEqual(code,self.post())
        args=emit(code)
        args[2]['financial_status']='pending'
        args[3][0]['status']='pending'
        self.t+=3
        self.db.reconcile(*args)
        self.assertEqual(self.wallet()['held'],0)
        self.assertEqual(self.db.snapshot('11')['lots'][0]['intent']['status'],'waiting')
        self.assertRaises(Stop,self.post,method='wallet')
        self.db.reconcile(*emit(code))
        self.assertEqual(self.wallet()['held'],HOLD)
        self.assertEqual(self.db.snapshot()['lots'][0]['bids'],0)

    def test_wrong_account_wrong_purpose(self):
        q=self.post()
        d=emit(q,'22')
        self.t+=3
        self.db.reconcile(*d)
        self.assertEqual(self.wallet()['held'],0)
        self.assertEqual(self.db.snapshot('11')['lots'][0]['intent']['status'],'review')
        self.assertNotIn(q,json.dumps(self.db.snapshot('22')))
        self.assertNotIn(q,json.dumps(self.db.snapshot()))

    def test_invalid_order(self):
        code=self.post()
        with self.db.tx() as db:q=db.one('select * from scma_intent where code=?',code)
        _,oid,o,r=emit(code)
        self.assertEqual(verdict(q,o,r,GATE,T+3),'701')
        line=o['line_items'][0]
        invalid=[{'customer':None},{'source_name':'api'},{'customer_id':22},{'test':True},{'financial_status':'pending'},{'total_price':'020000.00'},{'total_discounts':1},{'currency':'USD'},{'cancelled_on':iso(T)},{'closed_on':iso(T)},{'created_on':iso(T-5)},{'note':'other'},{'shipping_lines':[{'price':20000}]},{'line_items':[]},{'line_items':[line,line]}]
        for x in ({'quantity':2},{'sku':'OTHER'},{'variant_id':'22'},{'price':10000},{'requires_shipping':True}):
            invalid.append({'line_items':[{**line,**x}]})
        for p in invalid:self.assertEqual(verdict(q,{**o,**p},r,GATE,T+3),'review',p)
        for p in ({'status':'failure'},{'kind':'authorization'},{'payment_method_id':76},{'amount':20001},{'currency':'USD'},{'test':True},{'amount':19999},{'gateway':'Manual'},{'order_id':502},{'created_on':iso(T-2)}):
            self.assertEqual(verdict(q,o,[{**r[0],**p}],GATE,T+3),'review',p)
        for kind in ('sale','capture','refund','void'):
            self.assertEqual(verdict(q,o,r+[{**r[0],'id':'990','kind':kind}],GATE,T+3),'review')

    def test_double_notification(self):
        code=self.post()
        self.t+=3
        with ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(lambda _:self.db.reconcile(*emit(code)),range(8)))
        self.assertEqual(len(self.wallet()['history']),2)
        self.assertEqual(self.wallet()['held'],HOLD)
        code2=self.post('22')
        self.db.reconcile(*emit(code2,'22','502','701',T-1))
        self.assertEqual(self.wallet('22')['held'],0)

    def test_reused_bank_receipt(self):
        self.deposit()
        second=self.post('22')
        event=emit(second,'22','502','702',self.t)
        event[3][0]['receipt']['reference']='TEST-701'
        self.t+=3
        self.db.reconcile(*event)
        self.assertEqual(self.wallet('22')['held'],0)
        self.assertEqual(self.db.snapshot('22')['lots'][0]['intent']['status'],'review')
        with self.db.tx() as tx:
            self.assertEqual(len(tx.rows('SELECT code FROM scma_bank')),1)

    def test_manual_and_mismatched_receipts(self):
        code=self.post()
        _,oid,o,rows=emit(code)
        with self.db.tx() as tx:q=tx.one('SELECT * FROM scma_intent WHERE code=?',code)
        sale=rows[0]
        for change in (dict(receipt=None),dict(user_id=80),dict(source_name='admin'),dict(receipt={}),
                       dict(receipt=dict(sale['receipt'],reference='')),
                       dict(receipt=dict(sale['receipt'],payment_type='manual')),
                       dict(receipt=dict(sale['receipt'],order_id='123'))):
            self.assertEqual(verdict(q,o,[dict(sale,**change)],GATE,T+4),'review')
        self.assertEqual(verdict(q,dict(o,paid_on=iso(T+301)),rows,GATE,T+4),'review')
        self.assertEqual(verdict(q,o,[],GATE,T+4),'waiting')
        self.assertEqual(verdict(q,o,[dict(sale,receipt=json.dumps(sale['receipt']))],GATE,T+4),'701')

    def test_bid_race(self):
        self.deposit()
        self.deposit('22','502','702')
        def compete(uid):
            try:self.post(uid,method='held');return uid
            except Stop:return None
        with ThreadPoolExecutor(2) as pool:players=list(pool.map(compete,['11','22']))
        self.assertEqual(players.count(None),1)
        self.assertEqual(self.db.snapshot()['lots'][0]['bids'],1)

    def test_lose_and_win(self):
        self.deposit()
        self.deposit('22','502','702')
        for i in range(9):self.post('11' if i%2==0 else '22',method='held',n=i)
        self.assertEqual(self.wallet()['held'],HOLD)
        self.assertEqual(self.wallet('22')['held'],HOLD)
        self.t=T+3600
        self.db.tick()
        self.db.tick()
        win=self.db.snapshot('11')['lots'][0]
        self.assertTrue(win['winner'])
        self.assertEqual(win['due'],1060000)
        self.assertFalse(win['paid'])
        self.assertEqual(self.wallet('22')['free'],HOLD)
        self.assertEqual(self.wallet()['free'],0)
        self.assertRaises(Stop,self.post,method='held',n=9)
        self.assertRaises(Stop,self.post,'22',op='pay')
        with self.db.tx() as tx:tx.do("UPDATE scma_lot SET variant='801',sku='SCMA-WIN' WHERE id='lot'")
        code=self.post(op='pay')
        args=emit(code,'11','503','703',self.t)
        args[2]['total_price']=args[3][0]['amount']=args[2]['line_items'][0]['price']=win['due']
        args[2]['line_items'][0].update(variant_id=801,sku='SCMA-WIN')
        self.t+=3
        self.db.reconcile(*args)
        self.assertTrue(self.db.snapshot('11')['lots'][0]['paid'])
        self.assertEqual(self.wallet()['free'],0)

    def refund(self):
        self.deposit()
        with self.db.tx() as tx:self.db.settle(tx,tx.one('select * from scma_lot'),self.t,True)
        self.assertEqual(self.wallet()['free'],HOLD)

    def test_withdraw_race(self):
        self.refund()
        def request(i):
            try:self.post(op='withdraw',amount=HOLD);return True
            except Stop:return False
        with ThreadPoolExecutor(4) as pool:self.assertEqual(sum(pool.map(request,range(8))),1)
        self.assertEqual(self.wallet()['free'],0)
        self.assertEqual(self.wallet()['wait'],HOLD)
        wid=self.wallet()['pending'][0]['id']
        self.assertRaises(Stop,self.post,'22',op='revoke',reference=wid)
        self.post(op='revoke',reference=wid)
        self.assertRaises(Stop,self.post,op='revoke',reference=wid)
        self.assertEqual(self.wallet()['free'],HOLD)

    def test_withdraw_settles_once(self):
        self.refund()
        self.post(op='withdraw',amount=HOLD)
        for action in ('approved','sent'):
            with self.db.tx() as tx:self.db.resolve(tx,tx.one('select * from scma_withdrawal'),action,self.t,'PAYOUT-1' if action=='sent' else None)
        with self.assertRaises(Stop):
            with self.db.tx() as tx:self.db.resolve(tx,tx.one('select * from scma_withdrawal'),'sent',self.t,'PAYOUT-2')
        self.assertEqual(self.wallet()['wait'],0)
    def test_durable(self):
        self.refund()
        self.db=Ledger(self.db.path,GATE,V,True,lambda:self.t)
        self.assertEqual(self.wallet()['free'],HOLD)
        self.db.schedule('next','Thẻ','https://scmhobbystore.com/b.webp',T,T+5000,1000000,10000)
        c=self.cmd(lot='next',method='wallet')
        self.db.command('11',c);self.db.command('11',c)
        self.assertEqual(self.wallet()['held'],HOLD)
        self.assertEqual(self.wallet()['free'],0)
        self.assertRaises(Stop,self.db.command,'11',{**c,'price':1001000})

    def test_late(self):
        code=self.post()
        self.t+=300
        self.db.reconcile(*emit(code))
        self.assertEqual(self.wallet()['held'],0)
        self.assertEqual(self.db.snapshot('11')['lots'][0]['intent']['status'],'review')
    def test_gates(self):
        for op in ('confirmQR','fund','approve','sent','pay','close'):
            self.assertRaises(Stop,self.post,op=op)
        self.assertRaises(Stop,self.db.schedule,'xyz','Thẻ','https://scmhobbystore.com/b.webp',T,T+100,999999,1)
        self.db.live=False
        self.assertRaises(Stop,self.post)
        self.assertRaises(Stop,self.post,method='wallet')
        with patch.dict('os.environ',{},clear=True):
            engine=Engine('','',{})
            self.assertFalse(engine.ready())

class Draft(unittest.TestCase):
    def test_only_hidden(self):
        items=[]
        class Client:
            def post(self,path,json):
                p=json['product'];self.last=copy.deepcopy(p)
                assert p['published_on']==None and p['variants'][0]['inventory_quantity']==0
                item={**p,'id':111}
                item['variants'][0]['id']=222
                items.append(item)
                return Obj(status_code=201,json=lambda:{'product':item})
        c=Client()
        out={}
        for _ in range(2):
            prepare(c,lambda *a:{'product':items[0]},lambda *a:items,out,{'item':SKU,'expires':int(time.time())+60})
        self.assertEqual(len(items),1)
        self.assertEqual(out['hold_item'],'draft_verified')
        self.assertFalse(out['shippable'])
if __name__=='__main__':unittest.main()
