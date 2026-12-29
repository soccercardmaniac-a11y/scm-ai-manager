"""Cross-role and end-to-end offline tests with real customer proof validation."""
import hmac
import time
import unittest
import uuid
from unittest.mock import patch
from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient
import scm_desk
import scm_identity as auth
import scm_partner as portal
import scm_auctions
import test_scm_desk as fixture

OWNER=fixture.OWNER
KEY=fixture.KEY


def sign(cid):
    challenge=auth.challenge(time.time())
    def make(page):
        body=cid+'.'+str(page)
        return body+'.'+hmac.digest(auth.identity_key(KEY).encode(),(auth.CHALLENGE_DOMAIN+body).encode(),'sha256').hex()
    return dict(challenge=challenge['challenge'],responses=list(map(make,challenge['pages'])))


class Portal(unittest.TestCase):
    def setUp(self):
        fixture.Desk.setUp(self)
        self.db.bid_mode=self.db.live=True
        self.engine.provider=object()
        self.cid=str(uuid.uuid4().int%1000000000+234)

    def call(self,cid,op,/,**data):
        return portal.handle(KEY,self.engine,self.info,dict(proof=sign(cid),op=op,**data))

    def pair(self):
        return dict(code=self.call(self.cid,'pair')['code'],id=self.cid,name='Phụ kiện SCM',confirm='grant',wide=False)

    def grant(self):
        self.call(OWNER,'grant',**self.pair())

    def lot(self,**extra):
        return dict(dict(key=str(uuid.uuid4()),category='supplies',title='Toploader',opening=0,
                         start=None,stop=self.t+7200,photos=[fixture.PHOTO],confirm='createLot'),**extra)

    def test_intake_has_no_implicit_authority(self):
        self.grant()
        for op in ('intake','inspectIntake','receiveStock','recordDispatch','verifyDirect'):
            for who in (self.cid,'8800009'):
                with self.assertRaisesRegex(auth.Stop,'forbidden'):
                    self.call(who,op,confirm=op,id=self.cid,orderId='111',checked=True)
        self.assertEqual(self.call(OWNER,'intake')['rows'],[])
        with self.assertRaises(auth.Stop):self.call(OWNER,'intake',view='any')

    def test_seller_warehouse_access_does_not_imply_access_to_customer_custody(self):
        self.grant()
        for op in ('stack','syncStack','releaseStack','acceptShip','shipAddress','sendShip'):
            with self.assertRaisesRegex(auth.Stop,'forbidden'):
                self.call(self.cid,op,id='a'*32,confirm=op,customer='555',owner=True)
        with self.db.tx() as tx:
            for oid,customer in (('91',self.cid),('92','555')):
                row=dict(id=oid,number='#'+oid,created=self.t,
                         lines=[dict(name='Item '+oid,variant='',quantity=1)])
                portal.stack._insert(tx,'scm',customer,'retail',row,'UT','kept')
        mine=self.call(self.cid,'myStack',customer='555',owner=True)
        self.assertEqual([r['number'] for r in mine['rows']],['#91'])
        self.assertNotIn('customer',mine['rows'][0])
        all_rows=self.call(OWNER,'stack',id='scm')['rows']
        self.assertEqual({r['number'] for r in all_rows},{'#91','#92'})

    def test_manager_capacity_only_and_scoped_tools(self):
        self.grant()
        self.call(self.cid,'createLot',**self.lot())
        stats=self.call(OWNER,'view')['capacity']
        self.assertEqual(stats['live'],1)
        self.assertEqual(stats['bidders'],0)
        self.assertIn('freeMiB',stats)
        self.assertNotIn('capacity',self.call(self.cid,'view'))
        self.assertNotIn('capacity',self.db.snapshot(self.cid))
        self.assertIsNone(self.call(self.cid,'finance')['rate'])
        with self.assertRaises(auth.Stop):
            self.call(self.cid,'setCommission',rate=0,version=0,confirm='setCommission')
        self.call(OWNER,'setCommission',id=self.cid,rate=240,version=0,confirm='setCommission')
        self.assertEqual(self.call(self.cid,'finance')['rate'],240)
        self.assertEqual(self.call(OWNER,'stack',id='scm')['rows'],[])
        self.assertEqual(self.call(self.cid,'myStack')['rows'],[])

    def test_public_ownership_across_multiple_visible_batches(self):
        self.grant()
        lot=self.call(self.cid,'createLot',**self.lot())['id']
        dto=dict(lots=[dict(id='SCM-%012X'%k) for k in range(409)]+[dict(id=lot)])
        with self.db.tx() as tx:
            portal.decorate(tx,dto,self.cid)
            self.assertTrue(dto['lots'][-1]['partnerSupply'])
            self.assertTrue(dto['lots'][-1]['ownListing'])
            self.assertFalse(any('partnerSupply' in i for i in dto['lots'][:-1]))
            portal.decorate(tx,dict(lots=[]),None)

    def test_owner_only_and_one_time(self):
        self.assertEqual(self.call(self.cid,'view'),{'role':'member'})
        self.assertEqual(self.call(OWNER,'view')['partners'],[])
        old=self.pair()
        code=self.pair()
        for who,data in [(self.cid,code),(OWNER,old),(OWNER,dict(code,id='88')),(OWNER,dict(code,wide=True))]:
            with self.assertRaises(auth.Stop):self.call(who,'grant',**data)
        with patch('scm_contact.profile',return_value=({'masked':'a•••@e•••.com'},'')):
            self.assertEqual(self.call(OWNER,'inspect',code=code['code'].lower())['id'],self.cid)
        self.call(OWNER,'grant',**code)
        self.assertEqual(self.call(self.cid,'view')['role'],'partner')
        with self.assertRaises(auth.Stop):self.call(OWNER,'grant',**code)
        with self.assertRaises(auth.Stop):self.call(self.cid,'revoke',id=self.cid,confirm='revoke')
        with self.assertRaises(auth.Stop):scm_desk.handle(KEY,self.engine,self.info,dict(proof=sign(self.cid),op='overview'))
        self.assertTrue(self.call(OWNER,'view')['partners'][0]['active'])
        self.call(OWNER,'revoke',id=self.cid,confirm='revoke')
        for op in ['orders','createProduct','orderState','createLot']:
            with self.assertRaises(auth.Stop):self.call(self.cid,op)
        self.assertEqual(self.call(self.cid,'view'),{'role':'member'})
        with self.assertRaises(auth.Stop):self.call(OWNER,'grant',**code)

    def test_expiry_and_second_partner(self):
        code=self.pair()
        self.t+=600
        with self.assertRaises(auth.Stop):self.call(OWNER,'grant',**code)
        self.grant()
        self.cid='689342'
        with self.assertRaises(auth.Stop):self.grant()

    def test_own_stock_only_and_replay(self):
        self.grant()
        old=fixture.Desk.write(self,'save',**dict(self.fields,category='supplies'))
        for extra in [dict(category='box'),dict(id=old,rev=1),dict(photos=[]),dict(start=self.t-10),dict(stop=self.t),dict(title='https://a.test')]:
            with self.assertRaises(auth.Stop):self.call(self.cid,'createLot',**self.lot(**extra))
        cmd=self.lot()
        created=self.call(self.cid,'createLot',**cmd)
        self.assertTrue(created['shareCode'])
        self.assertEqual(created,self.call(self.cid,'createLot',**cmd))
        with self.assertRaises(auth.Stop):self.call(self.cid,'createLot',**dict(cmd,opening=900))
        view=self.call(self.cid,'view')
        self.assertEqual(len(view['lots']),1)
        self.assertEqual(view['lots'][0]['price'],0)
        self.assertNotIn('leader',view['lots'][0])
        lot=created['id']
        self.assertNotEqual(lot,old)
        self.assertEqual(scm_desk.detail(self.db,{'id':lot})['item']['partnerName'],'Phụ kiện SCM')
        self.assertTrue(self.db.snapshot(self.cid)['lots'][0]['ownListing'])
        for uid in [None,'7777']:
            public=self.db.snapshot(uid)['lots'][0]
            self.assertEqual(public['category'],'supplies')
            self.assertFalse({'partnerSupply','partnerSingle','ownListing','partnerName','partnerId',
                              'sellerRating','stockCode'} & public.keys())
        self.assertEqual(self.call(self.cid,'orders')['orders'],[])
        bid=dict(lot=lot,price=18000,version=0,key=str(uuid.uuid4()))
        for _ in range(2):
            with self.db.tx() as tx:
                with self.assertRaises(auth.Stop) as stop:scm_auctions.place(tx,self.cid,bid,self.t)
                self.assertEqual(stop.exception.reason,'owner_bid')
            if not _:self.call(OWNER,'revoke',id=self.cid,confirm='revoke')
        with self.db.tx() as tx:scm_auctions.place(tx,'7777',bid,self.t)
        self.assertTrue(self.db.snapshot('7777')['lots'][0]['leading'])

    def test_routes_and_origins(self):
        srv=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        scm_desk.install(srv,KEY,self.engine,self.info)
        path='/scm/auction/partner'
        with TestClient(srv.streamable_http_app()) as c:
            headers={'origin':auth.HOST}
            self.assertEqual(c.post(path,json={}).status_code,403)
            self.assertEqual(c.post(path,json={'op':'view','proof':fixture.proof()},headers=headers).status_code,401)
            self.assertEqual(c.post(path,json={'op':'view','proof':sign(OWNER)},headers=headers).json()['role'],'owner')
            key='s-'+'f'*20
            endpoint=path+'/rating/'+key
            self.assertEqual(c.get(endpoint).status_code,404)
            with self.db.tx() as tx:
                tx.do("INSERT INTO scma_partner_product(cid,opkey,digest,token,name,price,created,stage) VALUES(?,?,?,?,?,?,?,?)",
                      self.cid,'test','none',key,'sample',1000,self.t,'uploading')
            self.assertEqual(c.get(endpoint).status_code,404)
            with self.db.tx() as tx:
                tx.do("UPDATE scma_partner_product SET stage='published' WHERE token=?",key)
            hidden=c.get(endpoint)
            self.assertEqual(hidden.status_code,404)
            self.assertEqual(hidden.json(),{})
            self.assertIn('no-store',hidden.headers['cache-control'])
            asset=c.get(path+'.js')
            self.assertIn('function readBlob',asset.text)
            self.assertNotIn('__PARTNER_CSS__',asset.text)
            self.assertNotIn(KEY,asset.text)
            self.assertEqual(asset.headers['Access-Control-Allow-Origin'],auth.HOST)

    def test_multi_singles_owner_approval_scope_separate_from_supplies(self):
        a,b,s=self.cid,'601134901','601134902'
        self.info['partners']=dict(state='verified',available=['accessories'],singles=['single-cards','football-cards'])
        for uid,name,kind in ((a,'Thẻ A','single'),(s,'Kho phụ kiện','supplies'),(b,'Thẻ B','single')):
            self.cid=uid
            req=dict(self.pair(),kind=kind,name=name)
            with patch('scm_contact.profile',return_value=({},'')):
                self.assertIsNone(self.call(OWNER,'inspect',code=req['code'])['kind'])
            with self.assertRaises(auth.Stop):self.call(OWNER,'grant',**dict(req,kind='owner'))
            self.call(OWNER,'grant',**req)
            self.assertEqual(self.call(uid,'view')['kind'],kind)
            with self.assertRaises(auth.Stop):self.call(OWNER,'grant',**req)
        self.assertEqual({p['id']:p['kind'] for p in self.call(OWNER,'view')['partners']},
                         {a:'single',b:'single',s:'supplies'})
        self.assertEqual(self.call(a,'view')['categories'],['single-cards','football-cards'])
        self.assertEqual(self.call(s,'view')['categories'],['accessories'])
        self.cid='601134903'
        with self.assertRaises(auth.Stop):self.grant()
        with self.assertRaises(auth.Stop):self.call(b,'revoke',id=a,confirm='revoke')
        self.call(OWNER,'revoke',id=a,confirm='revoke')
        self.assertEqual(self.call(a,'view'),dict(role='member'))
        self.assertEqual(self.call(b,'view')['kind'],'single')
        self.cid=a
        new=self.pair()
        with patch('scm_contact.profile',return_value=({},'')):
            self.assertEqual(self.call(OWNER,'inspect',code=new['code'])['kind'],'single')
        with self.assertRaises(auth.Stop) as blocked:self.call(OWNER,'grant',**dict(new,kind='supplies'))
        self.assertEqual(blocked.exception.reason,'kind_locked')
        self.call(OWNER,'grant',**dict(new,kind='single',name='Kho A'))
        self.assertEqual(self.call(a,'view')['name'],'Kho A')
        self.assertEqual(self.call(s,'view')['name'],'Kho phụ kiện')

    def test_singles_auctions_isolation_and_no_self_bidding(self):
        a,b=self.cid,'604417720'
        for uid in (a,b):
            self.cid=uid
            self.call(OWNER,'grant',**dict(self.pair(),kind='single',name='Thẻ '+uid))
        for bad in [dict(category='box'),dict(category='supplies'),dict(category='pack'),dict(cid=b),
                    dict(owner=b),dict(partnerKind='supplies'),dict(specs=dict(packs=6))]:
            with self.assertRaises(auth.Stop):
                self.call(a,'createLot',**self.lot(**dict(dict(category='single'),**bad)))
        payload=self.lot(title='Thẻ Lamine Yamal',stockCode='A1',category='single',specs={'referencePrice':80000})
        lot=self.call(a,'createLot',**payload)
        self.assertEqual(self.call(a,'createLot',**payload),lot)
        with self.assertRaises(auth.Stop):self.call(b,'createLot',**payload)
        other=self.call(b,'createLot',**dict(payload,key=str(uuid.uuid4()),start=self.t+20))
        self.assertEqual([r['id'] for r in self.call(a,'view')['lots']],[lot['id']])
        self.assertEqual([r['id'] for r in self.call(b,'view')['lots']],[other['id']])
        self.assertEqual(self.call(b,'view')['lots'][0]['status'],'upcoming')
        self.assertEqual(self.db.snapshot(a)['partnerKind'],'single')
        self.assertNotIn('partnerKind',self.db.snapshot())
        for uid in [None,a,b]:
            results={r['id']:r for r in self.db.snapshot(uid)['lots']}
            for item,seller in [(lot,a),(other,b)]:
                row=results[item['id']]
                self.assertEqual(row['category'],'single')
                self.assertEqual(row['specs']['referencePrice'],80000)
                self.assertEqual('partnerSingle' in row,uid==seller)
                if uid==seller:self.assertTrue(row['partnerSingle'])
                self.assertEqual(bool(row.get('ownListing')),uid==seller)
                self.assertFalse({'partnerSupply','partnerName','cid','seller','partnerId','sellerRating','stockCode'} & row.keys())
        bid=dict(lot=lot['id'],price=10000,version=0,key=str(uuid.uuid4()))
        for revoked in [False,True]:
            if revoked:self.call(OWNER,'revoke',id=a,confirm='revoke')
            with self.db.tx() as tx:
                with self.assertRaises(auth.Stop) as err:scm_auctions.place(tx,a,bid,self.t)
                self.assertEqual(err.exception.reason,'owner_bid')
        with self.assertRaises(auth.Stop):self.call(a,'createLot',**payload)
        with self.db.tx() as tx:scm_auctions.place(tx,b,bid,self.t)
        self.assertTrue(next(x for x in self.db.snapshot(b)['lots'] if x['id']==lot['id'])['leading'])
        self.assertIsNone(next(x for x in self.db.snapshot(a)['lots'] if x['id']==lot['id']).get('myMax'))
        self.assertTrue(self.db.validate())

    def test_product_photos_are_scoped_batched_cached_and_optional(self):
        from contextlib import nullcontext
        from types import SimpleNamespace
        import sqlite3
        self.grant()
        other='82123123121'
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,active) VALUES(?,1)",other)
            for n in range(10,16):
                pid=str(n)
                tx.do("""INSERT INTO scma_partner_product(cid,opkey,digest,token,pid,name,price,created,stage)
                      VALUES(?,?,?,?,?,?,?,?,?)""",other if n==15 else self.cid,pid,'digest','abcd'+pid,
                      pid,'Item',10000,self.t,'publishing' if n==14 else 'published')
        cdn='https://bizweb.dktcdn.net/100/731/089/products/'
        requests=[]
        def catalog(url,*,params,follow_redirects,timeout):
            c=sqlite3.connect(self.db.path,timeout=0)
            try:c.execute('BEGIN IMMEDIATE')
            finally:c.close()
            requests.append((url,params,follow_redirects))
            if len(requests)>1:raise TimeoutError
            rows=[dict(id=10,image=dict(src=cdn+'ten.jpg?v=5')),
                  dict(id=11,images=[dict(position=2,src=cdn+'back.jpg'),
                                     dict(position=1,src=cdn+'front.jpg?key=SECRET')]),
                  dict(id=12,image=dict(src=cdn+'foreign.jpg',product_id=15)),
                  dict(id=13,image='https://not-scm.test/photo.jpg'),dict(id=15,image=cdn+'other.jpg')]
            return SimpleNamespace(raise_for_status=lambda:None,json=lambda:dict(products=rows))
        self.engine.provider=SimpleNamespace(client=lambda:nullcontext(SimpleNamespace(get=catalog)))
        view=lambda:{i['id']:i['photo'] for i in self.call(self.cid,'view')['products']}
        expected={'10':cdn+'ten.jpg?v=5','11':cdn+'front.jpg','12':'','13':'','14':''}
        self.assertEqual(view(),expected)
        self.assertEqual(view(),expected)
        self.assertEqual(len(requests),1)
        url,params,redirect=requests[0]
        self.assertFalse(redirect)
        self.assertEqual(url,auth.ADMIN+'products.json')
        self.assertCountEqual(params['ids'].split(','),['10','11','12','13'])
        self.engine.provider._partner_covers.clear()
        self.assertEqual(view(),dict.fromkeys(expected,''))

    def test_offer_settings_signed_scope_replay_and_warehouse_pause(self):
        self.grant()
        other='82123123121'
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,active) VALUES(?,1)",other)
            tx.do("INSERT INTO scma_partner_single(cid) VALUES(?)",other)
            for pid,who,stage in [('88',self.cid,'published'),('89',self.cid,'published'),
                                  ('90',self.cid,'publishing'),('91',other,'published')]:
                token=('s-' if who==other else '')+'abcd'+pid
                tx.do("""INSERT INTO scma_partner_product(cid,opkey,digest,token,pid,name,price,created,stage)
                    VALUES(?,?,?,?,?,?,?,?,?)""",who,pid,'digest',token,pid,'Item',10000,self.t,stage)
        p,w='setProductOffers','setWarehouseOffers'
        view=self.call(self.cid,'view')
        self.assertTrue(view['warehouseOffers'])
        items={i['id']:i for i in view['products']}
        self.assertTrue(items['88']['allowOffers'])
        self.assertNotIn('allowOffers',items['90'])
        self.assertNotIn('91',items)
        off=dict(id='88',confirm=p,enabled=False,version=0)
        pause=dict(confirm=w,enabled=False,version=0)
        for actor,args in [(other,off),(OWNER,off),('9012321',off),(self.cid,dict(off,id='91')),
                           (self.cid,dict(off,id='90')),(self.cid,dict(off,id='94')),
                           (self.cid,dict(off,enabled=0)),(self.cid,dict(off,version=False)),
                           (self.cid,dict(off,partnerId=other)),(self.cid,dict(off,confirm=w))]:
            with self.assertRaises(auth.Stop):self.call(actor,p,**args)
        with self.assertRaises(auth.Stop):self.call(self.cid,w,**pause,id=other)
        with self.assertRaises(auth.Stop):self.call(self.cid,'createLot',**self.lot(allowOffers=False))
        switched=self.call(self.cid,p,**off)
        self.assertFalse(switched['allowOffers'])
        with self.assertRaisesRegex(auth.Stop,'changed'):self.call(self.cid,p,**off)
        blocked=self.call(self.cid,w,**pause)
        self.assertFalse(blocked['warehouseOffers'])
        flags=portal.catalog.policy
        with self.db.tx() as tx:
            self.assertFalse(flags.accepting(tx,'89'))
            self.assertTrue(flags.accepting(tx,'91'))
        self.call(self.cid,w,confirm=w,enabled=True,version=blocked['warehouseOfferVersion'])
        with self.assertRaisesRegex(auth.Stop,'changed'):self.call(self.cid,w,**pause)
        with self.db.tx() as tx:
            self.assertFalse(flags.accepting(tx,'88'))
            self.assertTrue(flags.accepting(tx,'89'))
        self.call(self.cid,p,confirm=p,enabled=True,version=switched['offerVersion'],id='88')
        with self.assertRaisesRegex(auth.Stop,'changed'):self.call(self.cid,p,**off)
        self.call(OWNER,'revoke',id=self.cid,confirm='revoke')
        with self.assertRaisesRegex(auth.Stop,'forbidden'):self.call(self.cid,p,**off)
        with self.assertRaisesRegex(auth.Stop,'forbidden'):self.call(self.cid,w,**pause)

    def test_offers_creation_defaults_and_delegated_replay(self):
        from contextlib import nullcontext
        from types import SimpleNamespace
        self.grant()
        self.engine.provider=SimpleNamespace(client=nullcontext)
        catalog=portal.catalog
        product=dict(confirm='createProduct',key=str(uuid.uuid4()),name='Bìa',
                     price=1000,grams=25,variants=[dict(stock=1)],photos=[fixture.PHOTO])
        legacy=catalog._validate(product,'supplies')[3]
        self.assertEqual(legacy,catalog._validate(dict(product,allowOffers=True),'supplies')[3])
        self.assertNotEqual(legacy,catalog._validate(dict(product,allowOffers=False),'supplies')[3])
        for invalid in [0,'false',None]:
            with self.assertRaises(auth.Stop):self.call(self.cid,'createProduct',**product,allowOffers=invalid)
        def publish(db,api,c,row,values,images,*,actor=None):
            catalog._advance(db,row,pid='88',stage='publishing')
            catalog._advance(db,row,stage='published',disable_offers_by=actor if values.get('allowOffers') is False else None)
        delegate=dict(product,partnerId=self.cid,allowOffers=False)
        with patch.object(catalog,'_publish',side_effect=publish) as post:
            self.call(OWNER,'createProduct',**delegate)
            entry=self.call(self.cid,'view')['products'][0]
            self.assertFalse(entry['allowOffers'])
            with self.db.tx() as tx:
                self.assertEqual(tx.one("SELECT actor FROM scma_buy_preference WHERE reference='88'")['actor'],OWNER)
            self.call(self.cid,'setProductOffers',id='88',enabled=True,version=entry['offerVersion'],confirm='setProductOffers')
            self.call(OWNER,'createProduct',**delegate)
            self.assertTrue(self.call(self.cid,'view')['products'][0]['allowOffers'])
            with self.assertRaisesRegex(auth.Stop,'duplicate'):self.call(OWNER,'createProduct',**dict(delegate,allowOffers=True))
            self.assertEqual(post.call_count,1)
