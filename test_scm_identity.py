import hashlib,hmac,time,unittest
from unittest.mock import patch
import scm_identity as au
from scm_portal import template
from types import SimpleNamespace as Obj
class TestMember(unittest.TestCase):
    def setUp(self):
        au._seen.clear()
        self.secret='test-credentials-only'
        self.t=int(time.time())
        self.payload='123456.'+str(self.t)
        self.proof=self.payload+'.'+hmac.digest(au.identity_key(self.secret).encode(),('scm-wallet-v1.'+self.payload).encode(),'sha256').hex()
    def test_verify(self):
        self.assertEqual(au.verify(self.proof,self.secret,self.t),'123456')
        for p,t in [(self.proof,self.t+91),(self.proof,self.t-61),(self.proof.replace('123456.','123457.'),self.t),(self.proof[:-2],self.t),('0.10.x',self.t),(None,self.t)]:
            with self.assertRaises(au.Stop):au.verify(p,self.secret,t)
    def test_portal(self):
        t=template()
        self.assertEqual(t.count('__SERVER_ONLY__'),1)
        self.assertIn('id="scm-auction"',t)
        self.assertNotIn(self.secret,t)
        self.assertIn("hmac_sha256: '__SERVER_ONLY__'",t)
    def test_storefront_challenge(self):
        def proof(c,uid):
            out={'challenge':c['challenge'],'responses':[]}
            for p in c['pages']:
                payload=uid+'.'+str(p)
                signed=hmac.digest(au.identity_key(self.secret).encode(),(au.CHALLENGE_DOMAIN+payload).encode(),'sha256').hex()
                out['responses'].append(payload+'.'+signed)
            return out
        c=au.challenge(self.t)
        p=proof(c,'123456')
        self.assertEqual(au.verify(p,self.secret,self.t+13),'123456')
        self.assertRaises(au.Stop,au.verify,p,self.secret,self.t+90)
        self.assertRaises(au.Stop,au.verify,proof(c,'678'),self.secret,self.t+20)
        other=au.challenge(self.t+105)
        self.assertRaises(au.Stop,au.verify,dict(p,challenge=other['challenge']),self.secret,self.t+109)
        self.assertEqual(au.verify(proof(other,'123456'),self.secret,self.t+110),'123456')
    def test_membership(self):
        rows=[]
        class Client:
            def get(self,path,params=None):
                j={'customer':{'id':123456}} if path.endswith('123456.json') else {'metafields':rows}
                return Obj(status_code=200,json=lambda:j)
            def post(self,path,json):
                assert path.endswith('/customers/123456/metafields.json')
                rows.append(dict(owner_id=123456,owner_resource='customer',**json['metafield']))
                return Obj(status_code=201)
        client=Client()
        self.assertIsNone(au.load_member(client,'123456',False))
        self.assertEqual(len(rows),0)
        created=au.load_member(client,'123456',True)
        au._seen.clear()
        self.assertEqual(created,au.load_member(client,'123456',True))
        self.assertEqual(len(rows),1)
        au._seen.clear()
        rows[0]['owner_id']=123457
        with self.assertRaises(au.Stop):au.load_member(client,'123456',False)
    def test_request(self):
        from mcp.server.fastmcp import FastMCP
        from starlette.testclient import TestClient
        srv=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        au.install(srv,'test',self.secret,{},None)
        with TestClient(srv.streamable_http_app()) as c:
            url='/scm/auction/v1'
            self.assertEqual(c.post(url,json={'op':'view'}).status_code,403)
            c.headers.update({'origin':au.HOST})
            self.assertEqual(c.options(url).status_code,204)
            self.assertFalse(c.post(url,json={'op':'view'}).json()['live'])
            self.assertEqual(c.post(url,json={'op':'open','proof':'1234'}).status_code,401)
            self.assertEqual(c.post(url,json={'op':'confirmQR','proof':self.proof}).status_code,400)
            self.assertEqual(c.post(url,json={'op':'bid','proof':self.proof}).status_code,503)

    def test_role_lookup_is_authenticated_and_never_loads_auction_data(self):
        from mcp.server.fastmcp import FastMCP
        from starlette.testclient import TestClient
        srv=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        au.install(srv,'test',self.secret,{},Obj(ready=lambda:self.fail("no ledger access")))
        with TestClient(srv.streamable_http_app()) as c:
            url='/scm/auction/v1'
            params=dict(op='role',proof=self.proof,manager=True)
            self.assertEqual(c.post(url,json=params).status_code,403)
            c.headers.update({'origin':au.HOST})
            self.assertEqual(c.post(url,json={'op':'role'}).status_code,401)
            self.assertEqual(c.post(url,json=dict(params,proof='fake')).status_code,401)
            for cid in ('123456','987654'):
                with patch.dict(au.os.environ,SCM_AUCTION_OWNER_REF=au.account_ref(self.secret,cid)):
                    response=c.post(url,json=params)
                    self.assertIn('no-store',response.headers['cache-control'])
                    self.assertEqual(response.json(),dict(verified=True,manager=cid=='123456'))
if __name__=='__main__':unittest.main()
