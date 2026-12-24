"""Isolated owner API tests. No production accounts, products or funds."""
import base64
import hmac
import os
import tempfile
import time
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import patch
from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient
from scm_desk import install, mutate, detail, overview, safe_jpeg, folder, check_photos
from scm_identity import Stop, HOST, identity_key, account_ref, AUDIENCE
from scm_ledger import Ledger, HOLD
from test_scm_ledger import emit, T, GATE, V

PHOTO='/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAMCAgICAgMCAgIDAwMDBAYEBAQEBAgGBgUGCQgKCgkICQkKDA8MCgsOCwkJDRENDg8QEBEQCgwSExIQEw8QEBD/wAALCABAAEABAREA/8QAFQABAQAAAAAAAAAAAAAAAAAAAAn/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oACAEBAAA/AKpgAAAAAAAAAAAAAAAAAAAAP//Z'
URL='/scm/auction/desk'
KEY='only-for-local-unit-tests'
OWNER='111'

def proof(who=OWNER,delta=0):
    label=who+'.'+str(int(time.time())+delta)
    return label+'.'+hmac.digest(identity_key(KEY).encode(),(AUDIENCE+label).encode(),'sha256').hex()


def cmd(op,**kw):
    return dict(op=op,key=str(uuid.uuid4()),confirm=op,**kw)


class Desk(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.t=T
        self.db=Ledger(temp.name+'/auction',GATE,V,False,lambda:self.t)
        self.info=dict(backup='verified',audit='balanced',scheduler='ready')
        self.engine=SimpleNamespace(db=self.db,info=self.info,provider=None,ready=lambda:True)
        env=patch.dict(os.environ,SCM_AUCTION_OWNER_REF=account_ref(KEY,OWNER),SCM_AUCTION_TRIAL='0')
        env.start()
        self.addCleanup(env.stop)
        self.fields=dict(title='Thẻ số 01',description='Mặt trước & sau <3',opening=1000000,step=10000,
                         photos=[PHOTO],start=T+10,stop=T+600)

    def tearDown(self):
        self.assertTrue(self.db.validate())

    def write(self,op,**kw):
        return mutate(self.engine,OWNER,cmd(op,**kw))['id']

    def get(self,id):
        return detail(self.db,{'id':id})

    def test_checkout_script_integrity(self):
        from scm_portal import template
        from hashlib import sha384
        srv=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        install(srv,KEY,self.engine,self.info)
        with TestClient(srv.streamable_http_app()) as client:
            res=client.get('/scm/auction/compact.js',headers={'origin':HOST})
            self.assertEqual(res.status_code,200)
            self.assertEqual(res.headers['Access-Control-Allow-Origin'],HOST)
            self.assertIn('window.scmWalletPanel',res.text)
            self.assertNotIn(KEY,res.text)
            sri='sha384-'+base64.b64encode(sha384(res.content).digest()).decode()
            page=template()
            self.assertNotIn(sri,page)
            self.assertNotIn('compact.js',page)
            self.assertNotIn('scmWalletPanel',page)
            self.assertIn('Giỏ thắng đấu giá',page)
            self.assertLess(len(page.encode()),78000)
            for name, marker in [('batch','sl-batch-results'), ('dialogs','function priceGuide')]:
                script=client.get('/scm/auction/'+name+'.js?v=1')
                self.assertEqual(script.status_code,200)
                self.assertEqual(script.headers['Access-Control-Allow-Origin'],HOST)
                self.assertIn('text/javascript',script.headers['content-type'])
                self.assertIn(marker,script.text)
                self.assertNotIn('__BATCH_CSS__',script.text)
                self.assertNotIn(KEY,script.text)
                self.assertIn(name+'.js?v=1',page)
            practice=client.get('/scm/auction/practice.js')
            self.assertEqual(practice.status_code,200)
            pin='sha384-'+base64.b64encode(sha384(practice.content).digest()).decode()
            self.assertNotIn(pin,page)
            self.assertIn('#scm-auction{background:',practice.text)
            self.assertNotIn('practice.js',page)

    def test_access_and_gallery(self):
        srv=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        install(srv,KEY,self.engine,self.info)
        with TestClient(srv.streamable_http_app()) as client:
            self.assertEqual(client.post(URL,json={}).status_code,403)
            client.headers.update({'origin':HOST})
            self.assertEqual(client.options(URL).status_code,204)
            self.assertNotIn('__SCM_CSS__',client.get(URL+'.js').text)
            self.assertNotIn(KEY,client.get(URL+'.js').text)
            self.assertEqual(client.post(URL,json={'op':'overview'}).status_code,401)
            self.assertEqual(client.post(URL,json={'op':'overview','proof':proof(delta=-100)}).status_code,401)
            for op in ['overview','photo','checkPhotos','save','cancel','approved','customer']:
                self.assertEqual(client.post(URL,json={'op':op,'proof':proof('112'),'manager':True,'cid':OWNER}).status_code,403)
            def call(op,**kw):return client.post(URL,json=dict(cmd(op,**kw),proof=proof()))
            self.assertFalse(call('overview').json()['live'])
            self.assertEqual(call('checkPhotos',photos=[PHOTO]).json(),{'checked':1})
            self.assertFalse(call('overview').json()['items'])
            self.assertFalse(list(folder(self.db).iterdir()))
            lot=call('save',**self.fields).json()['id']
            self.assertEqual(self.db.snapshot()['lots'],[])
            key=call('detail',id=lot).json()['item']['photos'][0]
            url='/scm/auction/media/'+lot+'/'+key+'.jpg'
            self.assertEqual(client.get(url).status_code,404)
            self.assertEqual(call('photo',id=lot,photo=key).json()['image'],PHOTO)
            self.assertEqual(call('publish',id=lot,rev=1).json()['error'],'offline')
            self.assertTrue(call('preview',id=lot,rev=1).json()['saved'])
            resp=client.get(url)
            self.assertEqual(resp.headers['content-type'],'image/jpeg')
            self.assertIn('no-store',resp.headers['cache-control'])
            self.assertEqual(resp.content,base64.b64decode(PHOTO))
            listed=self.db.snapshot()['lots'][0]
            self.assertEqual(listed['status'],'preview')
            self.assertEqual(listed['description'],self.fields['description'])
            self.assertNotIn('cid',listed)
            self.assertTrue(listed['image'].endswith(url))
            self.assertEqual(call('hide',id=lot,rev=1).json()['error'],'changed')
            self.assertTrue(call('hide',id=lot,rev=2).json()['saved'])
            self.assertEqual(client.get(url).status_code,404)
            self.assertFalse(self.db.snapshot()['lots'])

    def test_public_metadata_covers_all_visible_batches_and_only_current_previews(self):
        import scm_desk
        items=[{'id':'SCM-%012X'%k} for k in range(410)]
        with self.db.tx() as tx:
            for i in items:
                tx.do("INSERT INTO scma_item VALUES(?,?,?, '[]',?,?,?,?, 'listed',1,?)",
                      i['id'],'title',i['id'],T,T+600,1000,1000,T)
            for name,phase,stop in [('preview','preview',T+1),('expired','preview',T),
                                    ('draft','draft',T+1),('old','listed',T-120000)]:
                tx.do("INSERT INTO scma_item VALUES(?,?,?,?,?,?,?,?,?,1,?)",
                      name,name,name,'not-json' if name=='old' else '["cover"]',T-200000,stop,1000,1000,phase,T)
            dto=dict(lots=items,now=T)
            scm_desk.decorate(tx,dto)
            self.assertEqual([i['description'] for i in items[:-1]],[i['id'] for i in items[:-1]])
            self.assertEqual((len(items),items[-1]['id']),(411,'preview'))
            only=dict(lots=[],now=T)
            scm_desk.decorate(tx,only)
            self.assertEqual([i['id'] for i in only['lots']],['preview'])

    def test_phone_exif_and_thumbnail(self):
        def segment(code,body):
            return bytes([255,code])+(len(body)+2).to_bytes(2,'big')+body
        original=base64.b64decode(PHOTO)
        exif=segment(0xe1,b'Exif\0\0GPS'+original)
        comments=segment(0xfe,b'camera note')
        data=original[:2]+exif+comments+original[2:]
        encoded=base64.b64encode(data).decode()
        self.assertEqual(safe_jpeg(encoded),original)
        lot=self.write('save',**dict(self.fields,photos=[encoded]))
        key=self.get(lot)['item']['photos'][0]
        self.assertEqual((folder(self.db)/(key+'.jpg')).read_bytes(),original)
        self.assertEqual(self.db.snapshot()['lots'],[])
        self.assertRaises(Stop,check_photos,self.db,[PHOTO,encoded])
        self.assertEqual(len(list(folder(self.db).iterdir())),1)

    def test_bad_images_and_trial_cleanup(self):
        original=base64.b64decode(PHOTO)
        for raw in [original[:-2],original+original,b'<svg>'+original,original[:2]+b'\xff\xe1\xff\xff'+original,
                    original.replace(b'\xff\xc0',b'\xff\xee'),original[:-2]+b'\xff\x01\x00\x01\xff\xd9']:
            self.assertRaises(Stop,safe_jpeg,base64.b64encode(raw).decode())
        self.assertRaises(Stop,check_photos,self.db,[PHOTO,'corrupt'])
        self.assertRaises(Stop,check_photos,self.db,[PHOTO]*5)
        self.assertRaises(Stop,check_photos,self.db,[])
        self.assertRaises(Stop,self.write,'save',**dict(self.fields,photos=[PHOTO,'invalid']))
        self.assertEqual(list(folder(self.db).iterdir()),[])
        self.assertFalse(overview(self.engine)['items'])

    def test_edit_archive(self):
        data=cmd('save',**self.fields)
        first=mutate(self.engine,OWNER,data)
        self.assertEqual(first,mutate(self.engine,OWNER,data))
        self.assertRaises(Stop,mutate,self.engine,OWNER,dict(data,title='Thay đổi'))
        lot=first['id']
        self.assertRaises(Stop,self.write,'save',**dict(self.fields,photos=['not-jpeg']))
        self.assertRaises(Stop,self.write,'save',**dict(self.fields,step=-1))
        self.assertRaises(Stop,self.write,'save',**dict(self.fields,stop=T))
        self.assertRaises(Stop,self.write,'save',**dict(self.fields,photos=[PHOTO]*2))
        pic=self.get(lot)['item']['photos'][0]
        self.assertRaises(Stop,self.write,'save',**dict(self.fields,photos=[pic]))
        self.write('save',id=lot,rev=1,**dict(self.fields,opening=150000,photos=[pic]))
        self.write('archive',id=lot,rev=2)
        self.assertRaises(Stop,self.write,'preview',id=lot,rev=3)
        self.write('restore',id=lot,rev=3)
        self.write('preview',id=lot,rev=4)
        self.assertRaises(Stop,self.write,'save',id=lot,rev=5,**self.fields)
        self.t+=610
        self.assertFalse(self.db.snapshot()['lots'])
        self.assertEqual(self.get(lot)['item']['status'],'expired')

    def funded(self):
        self.db.live=True
        lot=self.write('save',**self.fields)
        self.write('preview',id=lot,rev=1)
        with patch('scm_ops.inspect_item',return_value=V):
            self.write('publish',id=lot,rev=2)
        self.assertEqual(self.get(lot)['item']['status'],'upcoming')
        self.assertEqual(len(self.db.snapshot()['lots']),1)
        self.t+=15
        for n,cid in enumerate(['11','22']):
            self.db.register(cid,T)
            args=dict(price=1000000+10000*n,version=n,lot=lot)
            code=self.db.command(cid,cmd('bid',method='qr',**args))
            order=emit(code,cid,str(501+n),str(701+n),self.t)
            self.t+=3
            self.db.reconcile(*order)
            self.db.command(cid,cmd('bid',method='held',**args))
        return lot

    def test_cancel_and_withdrawal(self):
        lot=self.funded()
        self.assertRaises(Stop,self.write,'cancel',id=lot,bids=1,participants=2)
        self.assertRaises(Stop,self.write,'cancel',id=lot,bids=2,participants=1)
        self.write('cancel',id=lot,bids=2,participants=2)
        self.assertFalse(self.db.snapshot()['lots'])
        self.assertEqual(self.get(lot)['item']['status'],'cancelled')
        for who in ('11','22'):
            self.assertEqual(self.db.snapshot(who)['wallet']['free'],HOLD)
        self.db.command('11',cmd('withdraw',amount=HOLD))
        w=overview(self.engine)['withdrawals'][0]
        args=dict(id=w['id'],customer='11',status='pending',amount=HOLD)
        self.assertRaises(Stop,self.write,'sent',**args,receipt='abc123')
        self.write('approved',**args)
        self.assertRaises(Stop,self.write,'rejected',**args)
        args['status']='approved'
        self.write('sent',**args,receipt='abc123')
        self.assertEqual(self.db.snapshot('11')['wallet']['wait'],0)
        self.assertRaises(Stop,self.write,'sent',**args,receipt='abc123')

    def test_close_and_invoice(self):
        lot=self.funded()
        self.t+=610
        d=self.get(lot)
        self.assertEqual([r['cid'] for r in d['bids']],['22','11'])
        self.assertEqual(d['item']['leader'],'22')
        self.assertEqual(d['item']['due'],1010000-HOLD)
        self.assertEqual(self.db.snapshot('11')['wallet']['free'],HOLD)
        self.assertEqual(self.db.snapshot('22')['wallet']['free'],0)
        self.assertRaises(Stop,self.write,'cancel',id=lot,bids=2,participants=2)
        with patch('scm_ops.inspect_item',return_value='9042'):
            self.write('invoice',id=lot,due=990000,product='4302')
        self.assertFalse(self.get(lot)['item']['paid'])
        self.assertTrue(self.db.snapshot('22')['lots'][0]['paymentReady'])
        self.assertRaises(Stop,self.write,'paid',id=lot)
