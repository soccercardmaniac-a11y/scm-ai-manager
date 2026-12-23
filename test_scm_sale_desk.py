"""Owner flows against a temporary ledger. No real Sapo orders, deposits or messages."""
import base64
import json
import unittest
import uuid
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import patch

import scm_auctions as sale
import scm_desk as desk
from scm_identity import Stop
import test_scm_desk
from test_scm_desk import KEY, OWNER, PHOTO, T, cmd, proof


class SaleDesk(unittest.TestCase):
    def setUp(self):
        test_scm_desk.Desk.setUp(self)
        self.db.live=self.db.bid_mode=True
        self.engine.provider=SimpleNamespace(client=lambda:nullcontext(None))
        self.fields.update(opening=1)
        self.fields.pop('step')

    def tearDown(self):
        self.assertTrue(self.db.validate())

    def write(self,op,**args):
        return desk.mutate(self.engine,OWNER,cmd(op,**args))['id']

    def start(self):
        lot=self.write('save',**self.fields)
        self.write('publishSale',id=lot,rev=1)
        self.t=T+10
        return lot

    def bid(self,lot):
        with self.db.tx() as tx:
            sale.place(tx,'222',dict(lot=lot,price=246810,key=str(uuid.uuid4()),version=0),self.t)

    def test_private_maximum_through_http_including_reloads(self):
        from mcp.server.fastmcp import FastMCP
        from starlette.testclient import TestClient
        import scm_identity
        from test_scm_partner import sign
        lot=self.start()
        with self.db.tx() as tx:
            for version,(cid,price) in enumerate([('222',400000),('333',330000)]):
                sale.place(tx,cid,dict(lot=lot,price=price,key=str(uuid.uuid4()),version=version),self.t)
        self.engine.public=lambda:self.db.snapshot()
        def response(user,request):
            dto=self.db.snapshot(user)
            dto['lots'][0]['orderId']='internal-only'
            return dto
        self.engine.handle=response
        server=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        scm_identity.install(server,'test',KEY,self.info,self.engine)
        with TestClient(server.streamable_http_app()) as c, patch('scm_sms.ready',return_value=False), patch(
                'scm_contact.profile',return_value=({'present':True},'')):
            for user,limit in [('222',400000),('333',330000),('999',None),(OWNER,None),(None,None),('222',400000)]:
                r=c.post('/scm/auction/v1',json=dict(op='view',proof=sign(user) if user else None),
                         headers={'origin':scm_identity.HOST})
                self.assertEqual(r.status_code,200)
                self.assertIn('no-store',r.headers['cache-control'])
                item=r.json()['lots'][0]
                self.assertEqual(item['price'],340000)
                self.assertEqual(item.get('myMax'),limit)
                self.assertEqual(bool(item.get('leading')),user=='222')
                for key in ['leader','orderId','cid','receipt','fulfillment']:self.assertNotIn(key,item)
                if user!='222':
                    self.assertNotIn('400000',r.text)
                    self.assertNotIn('400001',r.text)
                if user!='333':self.assertNotIn('330000',r.text)

    def test_policy_and_access(self):
        for op in desk.LEGACY_STARTS:
            with self.subTest(op=op):
                self.assertRaisesRegex(Stop,'offline',self.write,op)
                self.assertRaisesRegex(Stop,'offline',desk.handle,KEY,self.engine,self.info,
                                       dict(cmd(op),proof=proof()))
        for op in ['publishSale','publishNow','finishSale','collected','overview','customer','detail']:
            self.assertRaisesRegex(Stop,'forbidden',desk.handle,KEY,self.engine,self.info,
                                   dict(cmd(op),proof=proof('222')))
        self.db.bid_mode=False
        for op in ['publishSale','publishNow','finishSale','collected']:
            self.assertRaisesRegex(Stop,'offline',self.write,op)

    def finish_command(self,lot):
        item=desk.detail(self.db,dict(id=lot))['item']
        return cmd('finishSale',**{field:item[field] for field in ('id','rev','price','bids','participants','stop')})

    def test_finish_sale_private_winner_cart_and_replay(self):
        lot=self.start()
        self.bid(lot)
        self.t+=30
        with self.db.tx() as tx:
            sale.place(tx,'333',dict(lot=lot,price=75000,key=str(uuid.uuid4()),version=1),self.t)
        self.t+=10
        closed=self.t
        price=75000+sale.increment(75000)
        command=self.finish_command(lot)
        self.assertEqual(command['price'],price)
        first=desk.handle(KEY,self.engine,self.info,dict(command,proof=proof()))
        self.assertEqual(first,dict(id=lot,saved=True))
        self.t+=20
        self.assertEqual(first,desk.handle(KEY,self.engine,self.info,dict(command,proof=proof())))
        self.assertRaises(Stop,desk.mutate,self.engine,OWNER,{**command,'key':str(uuid.uuid4())})
        self.assertRaisesRegex(Stop,'duplicate',desk.mutate,self.engine,OWNER,{**command,'price':price+1})
        details=desk.detail(self.db,dict(id=lot))
        item=details['item']
        self.assertEqual((item['status'],item['leader'],item['price'],item['due']),('won','222',price,price))
        self.assertEqual(item['paymentHours'],12)
        self.assertEqual((item['scheduledStop'],item['stop'],item['deadline']),(T+600,closed,closed+43200))
        self.assertTrue(item['winnerCart'])
        self.assertEqual([a['at'] for a in details['history'] if a['action']=='finishSale'],[closed])
        winner=self.db.snapshot('222')
        self.assertIsNone(winner.get('wallet'))
        card=winner['lots'][0]
        self.assertTrue(card['winner'])
        self.assertEqual(card['paymentHours'],12)
        self.assertEqual((card['end'],card['due'],card['deadline'],card['deposit']),(closed,price,closed+43200,0))
        for cid in (None,'333'):
            other=self.db.snapshot(cid)['lots'][0]
            for key in ['winner','due','deadline','leader','orderId']:self.assertNotIn(key,other)
            self.assertNotIn('246810',json.dumps(other))
        with self.db.tx() as tx:
            self.assertRaisesRegex(Stop,'closed',sale.place,tx,'333',
                                   dict(lot=lot,price=300000,key=str(uuid.uuid4()),version=2),self.t)
            self.assertEqual(tx.one("SELECT stop,rev FROM scma_item WHERE id=?",lot),
                             dict(stop=closed,rev=command['rev']+1))
            for table in ['scma_member','scma_hold','scma_intent','scma_event','scma_winpay']:
                self.assertIsNone(tx.one('SELECT 1 FROM '+table))
        self.t=closed+43199
        self.assertEqual(self.db.snapshot('222')['lots'][0]['status'],'won')
        self.t+=1
        self.assertEqual(self.db.snapshot('222')['lots'][0]['status'],'expired')

    def test_finish_sale_empty(self):
        lot=self.start()
        self.t+=1
        desk.mutate(self.engine,OWNER,self.finish_command(lot))
        item=desk.overview(self.engine)['items'][0]
        self.assertEqual((item['status'],item['stop'],item['scheduledStop']),('empty',self.t,T+600))
        for field in ['leader','due','deadline']:self.assertIsNone(item[field])
        self.assertFalse(self.db.snapshot('222')['lots'][0].get('winner'))
        self.assertRaisesRegex(Stop,'closed',self.bid,lot)
        self.assertRaises(Stop,desk.mutate,self.engine,OWNER,self.finish_command(lot))

    def test_finish_sale_requires_current_snapshot_and_consent(self):
        lot=self.start()
        self.t+=5
        stale=self.finish_command(lot)
        self.bid(lot)
        self.assertRaisesRegex(Stop,'changed',desk.mutate,self.engine,OWNER,stale)
        command=self.finish_command(lot)
        for field in ['rev','price','bids','participants','stop']:
            with self.subTest(field=field):
                self.assertRaisesRegex(Stop,'changed',desk.mutate,self.engine,OWNER,
                                       {**command,field:command[field]+1})
        for wrong in [None,'cancel','publishSale']:
            self.assertRaisesRegex(Stop,'confirm',desk.mutate,self.engine,OWNER,{**command,'confirm':wrong})
        with patch.object(self.db,'live',False):
            self.assertRaisesRegex(Stop,'offline',desk.mutate,self.engine,OWNER,command)
        with patch.object(self.engine,'provider',None):
            self.assertRaisesRegex(Stop,'offline',desk.mutate,self.engine,OWNER,command)
        self.assertRaisesRegex(Stop,'forbidden',desk.handle,KEY,self.engine,self.info,
                               dict(command,proof=proof('222')))
        self.assertEqual(desk.detail(self.db,dict(id=lot))['item']['status'],'open')
        self.assertEqual(self.finish_command(lot)['stop'],T+600)
        self.write('cancel',id=lot,bids=1,participants=1)
        self.assertRaisesRegex(Stop,'changed',desk.mutate,self.engine,OWNER,command)

    def test_finish_sale_only_between_open_and_close(self):
        lot=self.write('save',**self.fields)
        self.assertRaises(Stop,desk.mutate,self.engine,OWNER,self.finish_command(lot))
        self.write('preview',id=lot,rev=1)
        self.assertRaises(Stop,desk.mutate,self.engine,OWNER,self.finish_command(lot))
        self.write('publishSale',id=lot,rev=2)
        command=self.finish_command(lot)
        for stamp in [T,T+10]:
            self.t=stamp
            self.assertRaises(Stop,desk.mutate,self.engine,OWNER,command)
        self.t+=5
        self.db.schedule('legacy-item','Legacy','https://scmhobbystore.com/item.jpg',T+10,T+600,1000000,10000)
        self.assertRaises(Stop,desk.mutate,self.engine,OWNER,self.finish_command('legacy-item'))
        self.bid(lot)
        command=self.finish_command(lot)
        self.t=T+600
        self.assertRaises(Stop,desk.mutate,self.engine,OWNER,command)
        item=desk.detail(self.db,dict(id=lot))['item']
        self.assertEqual((item['status'],item['stop'],item['deadline']),('won',self.t,self.t+43200))

    def test_publish_now_from_draft_or_preview(self):
        for preview,start in [(False,None),(True,T-60),(False,T)]:
            with self.subTest(preview=preview,start=start):
                self.t=T
                lot=self.write('save',**{**self.fields,'start':start,'opening':17500})
                if preview:self.write('preview',id=lot,rev=1)
                rev=2 if preview else 1
                command=cmd('publishNow',id=lot,rev=rev)
                first=desk.handle(KEY,self.engine,self.info,dict(command,proof=proof()))
                self.assertEqual(first,dict(id=lot,saved=True))
                self.t+=5
                self.assertEqual(first,desk.handle(KEY,self.engine,self.info,dict(command,proof=proof())))
                with self.db.tx() as tx:
                    for table,key in [('scma_item','id'),('scma_sale','lot')]:
                        row=tx.one(f'SELECT start,stop,opening FROM {table} WHERE {key}=?',lot)
                        self.assertEqual(row,dict(start=T,stop=T+600,opening=17500))
                    self.assertIsNone(tx.one('SELECT 1 FROM scma_lot WHERE id=?',lot))
                    self.assertEqual(tx.one("SELECT COUNT(*) AS n FROM scma_staff_log WHERE subject=? AND action='publishNow'",lot)['n'],1)
                item=desk.detail(self.db,dict(id=lot))['item']
                self.assertEqual((item['phase'],item['status'],item['rev']),('listed','open',rev+1))
                card=next(i for i in self.db.snapshot()['lots'] if i['id']==lot)
                self.assertEqual((card['price'],card['deposit'],card['end']),(17500,0,T+600))
                self.bid(lot)
                self.assertRaisesRegex(Stop,'locked',self.write,'publishNow',id=lot,rev=rev+1)
                self.assertRaisesRegex(Stop,'duplicate',desk.mutate,self.engine,OWNER,{**command,'rev':rev+1})

    def test_publish_now_requires_explicit_consent_and_valid_draft(self):
        for args,error in [({'start':T+1},'time'),({'stop':None},'time'),
                           ({'stop':T},'time'),({'stop':T-1},'time'),({'photos':[]},'photo_required')]:
            with self.subTest(args=args):
                lot=self.write('save',**{**self.fields,'start':None,**args})
                self.assertRaisesRegex(Stop,error,self.write,'publishNow',id=lot,rev=1)
                item=desk.detail(self.db,dict(id=lot))['item']
                self.assertEqual((item['phase'],item['start'],item['rev']),('draft',args.get('start'),1))
        lot=self.write('save',**{**self.fields,'start':T-60})
        command=cmd('publishNow',id=lot,rev=1)
        for consent in [None,'publishSale','publish']:
            self.assertRaisesRegex(Stop,'confirm',desk.mutate,self.engine,OWNER,{**command,'confirm':consent})
        self.assertRaisesRegex(Stop,'time',self.write,'publishSale',id=lot,rev=1)
        self.assertRaisesRegex(Stop,'changed',self.write,'publishNow',id=lot,rev=2)
        with patch.object(self.engine,'provider',None):
            self.assertRaisesRegex(Stop,'offline',self.write,'publishNow',id=lot,rev=1)
        self.write('archive',id=lot,rev=1)
        self.assertRaisesRegex(Stop,'locked',self.write,'publishNow',id=lot,rev=2)
        with self.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT 1 FROM scma_sale'))
            self.assertIsNone(tx.one("SELECT 1 FROM scma_staff_log WHERE action='publishNow'"))

    def test_publish_and_cancel(self):
        lot=self.write('save',**self.fields,step=55)
        draft=desk.detail(self.db,dict(id=lot))['item']
        key=draft['photos'][0]
        self.assertEqual(draft['step'],sale.increment(1))
        self.assertEqual(draft['paymentHours'],12)
        self.assertRaisesRegex(Stop,'missing',desk.photo_bytes,self.db,lot,key,True)
        self.write('preview',id=lot,rev=1)
        self.assertEqual(self.db.snapshot()['lots'][0]['deposit'],0)
        self.assertEqual(self.db.snapshot()['lots'][0]['paymentHours'],12)
        self.assertRaisesRegex(Stop,'changed',self.write,'publishSale',id=lot,rev=1)
        command=cmd('publishSale',id=lot,rev=2)
        self.assertEqual(desk.mutate(self.engine,OWNER,command),desk.mutate(self.engine,OWNER,command))
        out=desk.overview(self.engine)
        self.assertEqual((out['saleMode'],out['minimum'],out['hold']),(True,0,0))
        self.assertNotIn('qrTest',out)
        self.assertEqual(out['items'][0]['status'],'upcoming')
        self.assertEqual(desk.photo_bytes(self.db,lot,key,True),base64.b64decode(PHOTO))
        self.assertRaisesRegex(Stop,'missing',desk.photo_bytes,self.db,lot,'1'*64,True)
        public=self.db.snapshot()['lots'][0]
        self.assertEqual(public['description'],self.fields['description'])
        self.assertEqual(public['photos'],[desk.photo_url(lot,key)])
        with self.db.tx() as tx:
            self.assertIsNone(tx.one("SELECT 1 FROM scma_lot WHERE id=?",lot))
        self.t=T+10
        self.bid(lot)
        self.assertRaisesRegex(Stop,'changed',self.write,'cancel',id=lot,bids=0,participants=0)
        self.write('cancel',id=lot,bids=1,participants=1)
        self.assertRaisesRegex(Stop,'missing',desk.photo_bytes,self.db,lot,key,True)
        self.assertEqual(desk.photo_bytes(self.db,lot,key,False),base64.b64decode(PHOTO))
        self.assertFalse(self.db.snapshot()['lots'])

    def test_zero_advertised(self):
        lot=self.write('save',**{**self.fields,'opening':0,'start':None})
        self.write('publishNow',id=lot,rev=1)
        item=desk.overview(self.engine)['items'][0]
        self.assertEqual((item['opening'],item['price']),(0,0))
        card=self.db.snapshot()['lots'][0]
        self.assertEqual((card['opening'],card['price'],card['next']),(0,0,1000))

    def test_publish_preconditions(self):
        for opening in (None,True,-1,sale.LIMIT+1):
            self.assertRaises(Stop,self.write,'save',**{**self.fields,'opening':opening})
        empty=self.write('save',**{**self.fields,'photos':[]})
        self.assertRaisesRegex(Stop,'photo_required',self.write,'publishSale',id=empty,rev=1)
        lot=self.write('save',**self.fields)
        with patch.object(self.engine,'provider',None):
            self.assertRaisesRegex(Stop,'offline',self.write,'publishSale',id=lot,rev=1)
        self.info['scheduler']='offline'
        self.assertRaisesRegex(Stop,'offline',self.write,'publishSale',id=lot,rev=1)
        self.info['scheduler']='ready'
        self.t=T+11
        self.assertRaisesRegex(Stop,'time',self.write,'publishSale',id=lot,rev=1)

    def test_full_price_winner_and_customer(self):
        lot=self.start()
        self.bid(lot)
        self.t=T+600
        details=desk.detail(self.db,dict(id=lot))
        item=details['item']
        self.assertEqual((item['leader'],item['due'],item['deadline']),('222',1,self.t+43200))
        self.assertEqual(details['bids'][0]['price'],1)
        self.assertNotIn('246810',json.dumps(details))
        self.assertEqual(details['holds'],[])
        self.assertRaisesRegex(Stop,'changed',self.write,'invoice',id=lot,due=1,product='123')
        self.assertRaisesRegex(Stop,'missing',desk.customer,self.engine,dict(customer='333'))
        self.engine.provider.read=lambda *a,**kw:dict(customer=dict(id='222',first_name='An'))
        self.assertEqual(desk.customer(self.engine,dict(customer='222'))['first_name'],'An')
        self.t+=43200
        self.assertEqual(desk.detail(self.db,dict(id=lot))['item']['status'],'expired')

    def test_stack_requires_matching_paid_order_and_only_once(self):
        lot=self.start()
        self.bid(lot)
        self.t=T+600
        details=desk.detail(self.db,dict(id=lot))
        collect=cmd('collected',id=lot,customer='222',orderId='1234')
        self.assertRaisesRegex(Stop,'changed',desk.mutate,self.engine,OWNER,collect)
        with self.db.tx() as tx:
            tx.do("UPDATE scma_sale SET status='paid' WHERE lot=?",lot)
        record=dict(orderId='1234',fulfillment='ship',checkoutStatus='paid',collectedAt=None)
        with patch('scm_winpay.admin',return_value=record),patch('scm_winpay.collected') as mark:
            self.assertRaisesRegex(Stop,'changed',desk.mutate,self.engine,OWNER,collect)
            record.update(fulfillment='stack',checkoutStatus='review')
            self.assertEqual(desk.overview(self.engine)['items'][0]['checkoutStatus'],'review')
            self.assertRaisesRegex(Stop,'changed',desk.mutate,self.engine,OWNER,collect)
            record.update(checkoutStatus='paid')
            for field in ['orderId','customer']:
                self.assertRaisesRegex(Stop,'changed',desk.mutate,self.engine,OWNER,{**collect,field:'456'})
            self.assertEqual(desk.detail(self.db,dict(id=lot))['item']['orderId'],'1234')
            mark.assert_not_called()
            desk.mutate(self.engine,OWNER,collect)
            record.update(collectedAt=self.t)
            desk.mutate(self.engine,OWNER,collect)
            self.assertRaisesRegex(Stop,'changed',self.write,'collected',id=lot,customer='222',orderId='1234')
            mark.assert_called_once()
            self.assertEqual(mark.call_args[0][1:],(lot,self.t))
