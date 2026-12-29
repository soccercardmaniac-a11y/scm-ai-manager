"""End-to-end grading image HTTP checks using only the test ledger and local proofs."""
import os
from collections import OrderedDict
from unittest import TestCase
from unittest.mock import patch

from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient

import scm_grading as grading
import scm_identity as auth
import test_scm_desk as desk
from test_scm_grading import bootstrap, sample
from test_scm_grading_photos import BACK, CODE, FRONT, META, OWNER, STAFF, encoded
from test_scm_partner import sign


BASE = '/scm/grading/'
MANAGE = BASE+'manage'


def url(version, side='front', code=CODE):
    return f'{BASE}images/{code}/{version}/{side}.jpg'


class PhotoRoutes(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ,bootstrap()))
        self.enterContext(patch.object(auth,'_rates',OrderedDict()))
        self.enterContext(patch.object(auth,'_challenges',OrderedDict()))
        desk.Desk.setUp(self)
        app = FastMCP('grading-images',host='0.0.0.0',stateless_http=True,json_response=True)
        auth.install(app,'local',desk.KEY,{},self.engine)
        self.reg = grading.install(app,desk.KEY,self.engine,{})
        self.client = self.enterContext(TestClient(app.streamable_http_app()))
        self.client.headers['origin'] = auth.HOST

    def tearDown(self):
        self.assertTrue(self.db.validate())

    def manage(self,op,actor=OWNER,*,status=200,**data):
        r = self.client.post(MANAGE,json=dict(op=op,proof=sign(actor),**data))
        self.assertEqual(r.status_code,status,(op,r.text[:120]))
        self.assertIn('no-store',r.headers['cache-control'])
        self.assertEqual(r.headers['access-control-allow-origin'],auth.HOST)
        return r.json()

    def lookup(self,code='#17'):
        r = self.client.post(BASE+'lookup',json=dict(code=code))
        self.assertEqual(r.status_code,200)
        return r.json()

    def upload(self,actor=OWNER):
        info = self.manage('photo_card',actor,code='scgr 17')
        self.assertEqual(info['card']['code'],CODE)
        self.assertFalse(info['pending'])
        self.assertTrue(self.manage('photo_submit',actor,code=CODE,revision=info['revision'],
            front=encoded(FRONT[:2]+META+FRONT[2:]),back=encoded(BACK))['ok'])
        return self.manage('photo_review',code=CODE)

    def publish(self):
        review = self.upload()
        self.manage('photo_approve',code=CODE,revision=review['revision'])
        return self.lookup()['photos']

    def test_recent_route_limited_and_photos_follow_owner_approval(self):
        path=BASE+'recent'
        self.assertEqual(self.client.get(path,headers={'origin':'https://other.example'}).status_code,403)
        self.assertEqual(self.client.options(path).status_code,204)
        self.assertEqual(self.client.get(path+'?page=2').status_code,400)
        self.assertEqual(self.client.post(path,json={}).status_code,405)
        res=self.client.get(path)
        self.assertEqual(res.status_code,200)
        self.assertEqual(res.headers['access-control-allow-origin'],auth.HOST)
        self.assertIn('no-store',res.headers['cache-control'])
        card=self.lookup()['card']
        self.assertEqual(set(card),set(grading.KEYS))
        before={'items':[{'card':card}]}
        self.assertEqual(res.json(),before)
        review=self.upload()
        self.assertEqual(self.client.get(path).json(),before)
        self.manage('photo_approve',code=CODE,revision=review['revision'])
        version=self.lookup()['photos']
        with patch.object(self.reg.photos,'_read_one',side_effect=AssertionError('N+1')):
            self.assertEqual(self.client.get(path).json(),dict(items=[dict(card=card,photos=version)]))
        self.manage('photo_remove',code=CODE,revision=self.manage('photo_card',code=CODE)['revision'])
        self.assertEqual(self.client.get(path).json(),before)
        self.assertEqual(self.client.get(url(version)).status_code,404)

    def test_gallery_suppresses_incomplete_or_stale_images(self):
        version=self.publish()
        path=next(self.reg.photos.root.glob(version+'-back.jpg'))
        back=path.read_bytes()
        path.unlink()
        self.assertNotIn('photos',self.reg.recent()['items'][0])
        path.write_bytes(back)
        self.assertIn('photos',self.reg.recent()['items'][0])
        row=sample()
        row[3]='10'
        params=dict(rows=[row],version=self.manage('status')['version'])
        self.manage('publish',**params,digest=self.manage('preview',**params)['digest'],confirm='publish')
        self.assertEqual(self.reg.recent()['items'],[dict(card=self.lookup()['card'])])

    def test_access_requires_store_origin_and_signed_account(self):
        self.assertEqual(self.client.options(MANAGE).status_code,204)
        self.assertEqual(self.client.post(MANAGE,headers={'origin':'https://bad.example'},
            json=dict(op='photo_access',proof=sign(OWNER))).status_code,403)
        self.assertEqual(self.client.post(MANAGE,headers={'content-type':'text/plain'},
            json=dict(op='photo_access',proof=sign(OWNER))).status_code,415)
        for proof in (None,{},desk.proof(OWNER)):
            r = self.client.post(MANAGE,json=dict(op='photo_access',proof=proof,cid=OWNER))
            self.assertEqual(r.status_code,401)
        self.assertEqual(self.manage('photo_access'),dict(owner=True,allowed=True,cid=OWNER))
        self.assertEqual(self.manage('photo_access',STAFF,cid=OWNER),
                         dict(owner=False,allowed=False,cid=STAFF))
        self.assertEqual(self.manage('photo_request',STAFF)['cid'],STAFF)
        self.assertIn(STAFF,self.manage('photo_status')['applicants'])
        self.manage('photo_card',STAFF,status=403,code=CODE)
        self.manage('photo_grant',cid=STAFF)
        self.assertEqual(self.manage('photo_access',STAFF),dict(owner=False,allowed=True,cid=STAFF))
        for op in ('photo_grant','photo_status','photo_review','photo_approve','status','sync_setup'):
            self.manage(op,STAFF,status=403,cid=OWNER,code=CODE)
        self.manage('photo_revoke',cid=STAFF)
        self.assertFalse(self.manage('photo_access',STAFF)['allowed'])
        self.manage('photo_card',STAFF,status=403,code=CODE)

    def test_moderated_pair_and_public_images(self):
        before = self.lookup()
        self.assertNotIn('photos',before)
        self.manage('photo_request',STAFF)
        self.manage('photo_grant',cid=STAFF)
        review = self.upload(STAFF)
        self.assertEqual(self.lookup(),before)
        self.assertEqual((review['front'],review['back']),(encoded(FRONT),encoded(BACK)))
        token = next(self.reg.photos.root.glob('*-back.jpg')).name.split('-')[0]
        self.assertEqual(self.client.get(url(token)).status_code,404)
        self.assertEqual(self.client.head(url(token)).status_code,404)
        self.manage('photo_approve',STAFF,code=CODE,revision=review['revision'],status=403)
        self.manage('photo_approve',code=CODE,revision=review['revision'])
        self.assertRegex(token,'^[0-9a-f]{32}$')
        self.assertEqual(self.lookup(),dict(before,photos=token))
        self.assertEqual(self.lookup('SCGR18'),dict(status='not_found'))
        self.assertEqual(self.client.head(url(token)).status_code,200)
        for side,expected in [('front',FRONT),('back',BACK)]:
            response = self.client.get(url(token,side))
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.headers['content-type'],'image/jpeg')
            self.assertIn('no-store',response.headers['cache-control'])
            self.assertEqual(response.headers['x-content-type-options'],'nosniff')
            self.assertEqual(response.content,expected)
        # A standard <img> load may omit Origin. Access follows approval, never a browser cookie.
        del self.client.headers['origin']
        self.assertEqual(self.client.get(url(token)).content,FRONT)
        self.client.headers['origin'] = auth.HOST
        for path in (url(token,'unknown'),url(token,code='SCGR18'),url('x'),url('0'*32)):
            self.assertEqual(self.client.get(path).status_code,404,path)
        self.assertEqual(self.client.post(url(token)).status_code,405)
        current = self.manage('photo_card',code=CODE)
        self.manage('photo_remove',code=CODE,revision=current['revision'])
        self.assertEqual(self.lookup(),before)
        for side in ('front','back'):
            self.assertEqual(self.client.get(url(token,side)).status_code,404)

    def test_changed_grade_withdraws_both_images(self):
        token = self.publish()
        row = sample()
        row[3] = '9'
        params = dict(rows=[row],version=self.manage('status')['version'])
        preview = self.manage('preview',**params)
        self.manage('publish',**params,digest=preview['digest'],confirm='publish')
        self.assertNotIn('photos',self.lookup())
        self.assertEqual(self.lookup()['card']['grade'],'9')
        for side in ('front','back'):
            self.assertEqual(self.client.get(url(token,side)).status_code,404)
        self.assertEqual(self.manage('photo_status')['obsolete'][0]['code'],CODE)

    def test_signed_account_navigation(self):
        def role():
            return self.client.post('/scm/auction/v1',json=dict(op='role',proof=sign(STAFF))).json()
        expected = dict(verified=True,manager=False)
        with patch.object(auth, 'shipping_member',return_value=False):
            self.assertEqual(role(),expected)
            self.manage('photo_request',STAFF)
            self.assertEqual(role(),expected)
            self.manage('photo_grant',cid=STAFF)
            self.assertEqual(role(),dict(expected,gradingCamera=True))
            self.manage('photo_revoke',cid=STAFF)
            self.assertEqual(role(),expected)

    def test_camera_modules(self):
        for name in ('camera','crop','photos','qr-reader'):
            with self.subTest(name=name):
                r = self.client.get(BASE+name+'.js')
                self.assertEqual(r.status_code,200)
                self.assertIn('javascript',r.headers['content-type'])
                self.assertEqual(r.headers['access-control-allow-origin'],auth.HOST)
                self.assertGreater(len(r.content),100)
                self.assertNotIn(desk.KEY,r.text)

    def test_media_offline_does_not_interrupt_grade_lookup(self):
        app = FastMCP('media-offline',host='0.0.0.0',stateless_http=True,json_response=True)
        with patch('scm_grading_photos.Photos',side_effect=OSError('disk offline')):
            grading.install(app,desk.KEY,self.engine,{})
        with TestClient(app.streamable_http_app()) as client:
            client.headers['origin'] = auth.HOST
            result = client.post(BASE+'lookup',json=dict(code=CODE))
            self.assertEqual(result.json(),self.lookup())
            self.assertEqual(client.get(url('0'*32)).status_code,404)
            response = client.post(MANAGE,json=dict(op='photo_access',proof=sign(OWNER)))
            self.assertEqual(response.status_code,503)
            self.assertNotIn('disk offline',response.text)
