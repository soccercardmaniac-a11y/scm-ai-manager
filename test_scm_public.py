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
        # These historical fixtures exercise pre-migration deposits only.
        # The live engine rejects these operations (see test_scm_winpay).
        self.assertTrue(self.db.bid_mode)
        self.db.bid_mode=False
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

    def rehearsal(self,amount):
        from test_scm_desk import PHOTO
        old=mutate(self.engine,OWNER,cmd('save',photos=[PHOTO],title='[Thử QR] DAKA',opening=1000000,step=10000))['id']
        request=cmd('exercise',id=old,rev=1,opening=0,step=10000,duration=120,amount=amount)
        lot=mutate(self.engine,OWNER,request)['id']
        self.assertEqual(lot,mutate(self.engine,OWNER,request)['id'])
        self.assertRaises(Stop,mutate,self.engine,OWNER,dict(request,key=str(uuid.uuid4())))
        self.assertEqual(detail(self.db,dict(id=old))['item']['phase'],'draft')
        d=detail(self.db,dict(id=lot))['item']
        self.assertEqual([d['opening'],d['step'],d['stop']-d['start'],d['deposit']],[0,10000,120,amount])
        return lot

    def day_request(self,audience):
        from scm_exercise import cutoff
        from test_scm_desk import PHOTO
        old=mutate(self.engine,OWNER,cmd('save',photos=[PHOTO],title='[Thử QR] DAKA',opening=1000000,step=10000))['id']
        return cmd('exercise',id=old,rev=1,opening=0,step=10000,duration='today',
                   stop=cutoff(self.t),amount=HOLD,audience=audience)

    def test_no_deposit_cutover_protects_previous_hold(self):
        req=self.day_request('public')
        lot=mutate(self.engine,OWNER,req)['id']
        bid=cmd('practiceBid',lot=lot,price=10000,version=0,method='qr')
        q=self.engine.handle(OWNER,bid)['ticket']
        old=self.make_order(q['code'])
        self.t+=5
        self.db.reconcile(*old)
        self.db.bid_mode=True
        for viewer in (None,'22'):
            self.assertFalse(self.db.snapshot(viewer)['lots'])
        self.assertRaises(Stop,self.engine.handle,'22',bid)
        held=self.engine.handle(OWNER,dict(op='view'))
        self.assertEqual(held['wallet']['held'],HOLD)
        self.assertTrue(held['lots'][0]['readOnly'])
        self.assertNotIn('Cọc thật',held['lots'][0]['description'])
        self.t=req['stop']
        self.db.tick()
        self.db.tick()
        released=self.engine.handle(OWNER,dict(op='view'))
        self.assertEqual(released['wallet']['free'],HOLD)
        self.assertEqual(released['wallet']['held'],0)
        self.assertFalse(released['lots'])
        w=self.engine.handle(OWNER,cmd('withdraw',amount=HOLD))['wallet']
        self.assertEqual(w['wait'],HOLD)
        self.assertEqual(w['free'],0)
        self.assertTrue(self.db.validate())

    def test_day_rehearsal_owner_cutoff_and_no_sale(self):
        from scm_exercise import cutoff
        req=self.day_request('owner')
        end=req['stop']
        self.assertEqual((end+7*3600)%86400,0)
        self.assertTrue(self.t<end<=self.t+86400)
        self.assertEqual((cutoff(end-1),cutoff(end)),(end,end+86400))
        for bad in [dict(stop=end+86400),dict(audience=None),dict(amount=0),dict(stop=end-1)]:
            self.assertRaises(Stop,mutate,self.engine,OWNER,dict(req,**bad))
        lot=mutate(self.engine,OWNER,req)['id']
        self.assertEqual(lot,mutate(self.engine,OWNER,req)['id'])
        self.assertRaises(Stop,mutate,self.engine,OWNER,dict(req,key=str(uuid.uuid4())))
        self.assertEqual(detail(self.db,dict(id=req['id']))['item']['phase'],'draft')
        self.reopen()
        row=self.engine.public()['lots'][0]
        self.assertTrue(row['throughDay'] and row['readOnly'])
        self.assertFalse(row['qrReady'])
        self.assertNotIn('only_cid',row)
        self.assertEqual((row['end'],row['price'],row['next']),(end,0,10000))
        ticket=cmd('practiceBid',lot=lot,price=10000,version=0,method='qr')
        for method in ('wallet','qr','held'):
            self.assertRaises(Stop,self.engine.handle,'22',dict(ticket,method=method))
        self.assertRaises(Stop,self.engine.handle,'901',dict(ticket,activate=True))
        self.assertFalse(detail(self.db,dict(id=lot))['orders'])
        self.assertTrue(self.db.snapshot(OWNER)['lots'][0]['qrReady'])
        q=self.engine.handle(OWNER,ticket)['ticket']
        self.assertEqual((q['amount'],q['expires']),(HOLD,min(end,self.t+300)))
        proof=self.make_order(q['code'])
        self.t+=5
        self.db.reconcile(*proof)
        self.t=end-1
        s=self.engine.handle(OWNER,cmd('practiceBid',lot=lot,version=0,price=10000,method='held'))
        self.assertTrue(s['lots'][0]['leading'])
        self.assertEqual(s['wallet']['held'],HOLD)
        self.t=end
        self.db.tick()
        self.db.tick()
        s=self.db.snapshot(OWNER)
        self.assertEqual((s['wallet']['free'],s['wallet']['held']),(HOLD,0))
        self.assertEqual(s['lots'][0]['status'],'finished')
        self.assertIsNone(detail(self.db,dict(id=lot))['item']['due'])
        self.assertRaises(Stop,self.engine.handle,OWNER,cmd('pay',lot=lot))
        self.assertRaises(Stop,mutate,self.engine,OWNER,dict(req,key=str(uuid.uuid4())))

    def test_day_rehearsal_explicit_public_scope(self):
        req=self.day_request('public')
        lot=mutate(self.engine,OWNER,req)['id']
        self.assertFalse(self.db.snapshot('22')['lots'][0]['readOnly'])
        self.assertEqual(self.engine.handle('22',cmd('practiceBid',lot=lot,version=0,
                         price=10000,method='qr'))['ticket']['amount'],HOLD)
        self.t=req['stop']
        self.db.tick()
        self.assertEqual(self.db.snapshot('22')['wallet']['held'],0)

    def test_fast_bids_are_not_sales(self):
        lot=self.rehearsal(0)
        first=self.engine.public()['lots'][0]
        self.assertEqual((first['price'],first['next'],first['deposit']),(0,10000,0))
        req=cmd('practiceBid',lot=lot,version=0,price=10000,method='free')
        for wrong in [dict(op='bid'),dict(price=0),dict(method='qr'),dict(method='wallet'),dict(price=20000)]:
            self.assertRaises(Stop,self.engine.handle,OWNER,dict(req,**wrong))
        self.engine.handle(OWNER,req)
        self.assertRaises(Stop,self.engine.handle,'22',req)
        req=cmd('practiceBid',lot=lot,version=1,price=20000,method='free')
        self.assertRaises(Stop,self.engine.handle,OWNER,req)
        self.engine.handle('22',req)
        self.reopen()
        self.t+=120
        self.assertRaises(Stop,self.engine.handle,'22',cmd('pay',lot=lot))
        end=self.engine.public()['lots'][0]
        self.assertEqual([end['price'],end['bids'],end['status']],[20000,2,'finished'])
        self.assertNotIn('leader',end)
        d=detail(self.db,dict(id=lot))
        self.assertIsNone(d['item']['due'])
        self.assertEqual((len(d['orders']),len(d['holds']),d['item']['participants']),(0,0,2))
        self.assertEqual(self.api.writes,[])
        self.t+=301
        self.assertFalse(self.engine.public()['lots'])

    def test_no_wallet_or_charge_for_free_room(self):
        lot=self.rehearsal(0)
        req=cmd('practiceBid',lot=lot,version=0,price=10000,method='free')
        self.assertRaises(Stop,self.engine.handle,'901',dict(req,method='qr',activate=True))
        view=self.engine.handle('901',req)
        self.assertTrue(view['lots'][0]['leading'])
        self.assertFalse(view['opened'])
        self.assertIsNone(view['wallet'])
        self.assertFalse(self.api.writes)
        self.assertEqual(detail(self.db,dict(id=lot))['bids'][0]['price'],10000)
        self.assertRaises(Stop,self.engine.handle,'901',cmd('withdraw',amount=10000))
        self.t+=120
        self.assertTrue(self.db.snapshot('901')['lots'][0]['highest'])

    def test_rehearsal_refund_highest_and_late(self):
        lot=self.rehearsal(HOLD)
        req=cmd('practiceBid',lot=lot,version=0,price=10000,method='qr')
        for i,cid in enumerate((OWNER,'22')):
            code=self.engine.handle(cid,req)['ticket']['code']
            receipt=self.make_order(code,cid,602+i,802+i)
            if cid==OWNER:
                self.t+=4
                self.db.reconcile(*receipt)
        self.engine.handle(OWNER,cmd('practiceBid',lot=lot,version=0,price=10000,method='held'))
        self.t=self.begin+120
        self.db.tick()
        self.db.reconcile(*receipt)
        self.db.reconcile(*receipt)
        for cid in (OWNER,'22'):
            w=self.db.snapshot(cid)['wallet']
            self.assertEqual((w['free'],w['held']),(HOLD,0))
        self.assertIsNone(detail(self.db,dict(id=lot))['item']['due'])
        self.assertRaises(Stop,self.engine.handle,OWNER,cmd('pay',lot=lot))

    def test_direct_qr_uses_isolated_checkout_once(self):
        import httpx,scm_checkout
        self.launch()
        code=self.reserve()['ticket']['code']
        req=dict(op='directQR',code=code)
        self.assertRaises(Stop,self.engine.handle,'22',req)
        seen=[]
        cart=dict(item_count=1,total_price=20000,total_discount=0,note=code,
                  items=[dict(variant_id=VARIANT,quantity=1,sku='SCM-AUCTION-HOLD-20000',requires_shipping=False)])
        def stub(r):
            if r.url.path=='/checkout':
                if r.method=='GET':
                    return httpx.Response(200,text='<form method="post" action="/checkout"><input type="hidden" name="_method" value="patch"><input name="email"><input name="billingName"><input name="note"><input name="paymentMethod" value="7665769"></form>')
                seen.append(r.content)
                return httpx.Response(302,headers={'Location':'/checkout/thankyou/sample'})
            return httpx.Response(200,json=cart)
        shop=httpx.Client(base_url='https://scmhobbystore.com',transport=httpx.MockTransport(stub))
        with patch.object(scm_checkout,'contact',return_value={'billingName':'Test','email':'example@example.org'}),\
                patch.object(scm_checkout.httpx,'Client',return_value=shop),\
                patch.object(scm_checkout,'verified_order',return_value=('501',{})):
            result=self.engine.handle(OWNER,req)
            self.assertEqual(result,self.engine.handle(OWNER,req))
            self.assertTrue(result['receiptPage'].endswith('/thankyou/sample'))
            self.assertEqual(len(seen),1)
            self.assertNotIn(b'billingAddress',seen[0])
            self.assertNotIn(b'_method',seen[0])
            self.assertNotIn(b'reductionCode',seen[0])
            self.assertIn(b'paymentMethod=7665769',seen[0])
            self.assertIn(code.encode(),seen[0])
        self.assertRaises(Stop,self.engine.handle,'22',req)
        self.assertRaises(Stop,self.checkout,OWNER,code)
        self.assertEqual(self.db.snapshot(OWNER)['wallet']['held'],0)
        receipt=self.make_order(code,OWNER,501,701)
        self.t+=6
        self.db.reconcile(*receipt)
        self.assertEqual(self.db.snapshot(OWNER)['wallet']['held'],20000)
        self.t+=LENGTH
        self.assertRaises(Stop,self.engine.handle,OWNER,req)
        scm_checkout.cache.pop(code,None)

    def test_form_rejection_never_creates_another_order_or_holds_stock(self):
        import httpx,scm_checkout
        self.launch()
        code=self.reserve()['ticket']['code']
        req=dict(op='directQR',code=code)
        seen=[]
        def reject(r):
            seen.append(r.method)
            return httpx.Response(200,text='<form><input name="paymentMethod"><span class="field__message--error">Vui lòng nhập địa chỉ</span></form>')
        shop=httpx.Client(base_url='https://scmhobbystore.com',transport=httpx.MockTransport(reject))
        with patch.object(scm_checkout,'contact',return_value={}),\
                patch.object(scm_checkout.httpx,'Client',return_value=shop),\
                patch.object(scm_checkout,'form_fields',return_value=('/checkout',{},'https://scmhobbystore.com/checkout')):
            for _ in range(2):
                with self.assertRaises(Stop) as exc:self.engine.handle(OWNER,req)
                self.assertEqual(exc.exception.reason,'provider_form')
            self.assertEqual(seen,['POST'])
            self.assertEqual(self.engine.info['store_qr_validation'],['address'])
        sweep(self.engine)
        self.assertFalse(self.api.deposit['published_on'])
        self.assertEqual(self.api.v['inventory_quantity'],0)
        self.assertEqual(self.db.snapshot(OWNER)['wallet']['held'],0)

    def test_private_qr_restricted_and_never_becomes_a_sale(self):
        from scm_public import PRIVATE
        req=cmd('privateQR',amount=HOLD)
        def issue(cid):
            return handle(KEY,self.engine,self.engine.info,dict(req,proof=proof(cid)))
        with patch('scm_checkout.contact',return_value={}):
            self.assertRaises(Stop,issue,'22')
            q=issue(OWNER)
            self.assertEqual(q,issue(OWNER))
        self.assertFalse(self.engine.public()['lots'])
        self.assertNotIn('pilot',self.engine.public())
        self.assertFalse(overview(self.engine)['items'])
        self.assertFalse(self.api.writes)
        self.assertRaises(Stop,self.engine.handle,'22',cmd('bid',lot=PRIVATE,price=1000000,version=0,method='qr'))
        self.assertRaises(Stop,self.engine.handle,'22',dict(op='directQR',code=q['code']))
        real=self.make_order(q['code'])
        self.t+=301
        self.db.tick()
        self.db.reconcile(*real)
        self.assertEqual(self.db.snapshot(OWNER)['wallet']['free'],HOLD)
        self.assertRaises(Stop,issue,OWNER)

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
