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

    def call(self,cid,op,**data):
        return portal.handle(KEY,self.engine,self.info,dict(proof=sign(cid),op=op,**data))

    def pair(self):
        return dict(code=self.call(self.cid,'pair')['code'],id=self.cid,name='Phụ kiện SCM',confirm='grant',wide=False)

    def grant(self):
        self.call(OWNER,'grant',**self.pair())

    def lot(self,**extra):
        return dict(dict(key=str(uuid.uuid4()),category='supplies',title='Toploader',opening=0,
                         start=None,stop=self.t+7200,photos=[fixture.PHOTO],confirm='createLot'),**extra)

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
        self.assertTrue(self.db.snapshot()['lots'][0]['partnerSupply'])
        self.assertNotIn('ownListing',self.db.snapshot()['lots'][0])
        self.assertNotIn('partnerName',self.db.snapshot()['lots'][0])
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
            asset=c.get(path+'.js')
            self.assertIn('function readBlob',asset.text)
            self.assertNotIn('__PARTNER_CSS__',asset.text)
            self.assertNotIn(KEY,asset.text)
            self.assertEqual(asset.headers['Access-Control-Allow-Origin'],auth.HOST)
