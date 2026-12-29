"""Complete signed sheet snapshots on isolated SQLite, no Google or production traffic."""
import concurrent.futures
import hmac
import json
import os
import secrets
import time
import unittest
from unittest.mock import patch

from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient

import scm_grading as grades
from scm_identity import Stop,HOST
from test_scm_grading import sample,bootstrap
from test_scm_partner import sign
import test_scm_desk as desk


def changed(code='SCGR17',number=3):
    row=sample(number,code)
    row[3]='9'
    row[9]='Cầu thủ #7'
    return row


class SheetSync(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(grades.auth._rates,clear=True))
        self.key=secrets.token_hex(32)
        self.enterContext(patch.dict(os.environ,bootstrap(),SCM_GRADING_SYNC_KEY=self.key))
        desk.Desk.setUp(self)
        self.gr=grades.Registry(self.db,desk.KEY,{})
        self.gr.load()
        self.ts=int(time.time())-10

    def post(self,rows,ts=None,**more):
        msg=json.dumps(dict(ts=self.ts if ts is None else ts,rows=rows,**more),ensure_ascii=False).encode()
        return self.gr.receive(msg,hmac.digest(self.key.encode(),msg,'sha256').hex())

    def owner(self,op='sync_status',actor=desk.OWNER,**kw):
        return self.gr.manage(dict(op=op,proof=sign(actor),**kw))

    def restart(self):
        self.gr=grades.Registry(self.db,desk.KEY,{})
        self.gr.load()

    def replace(self,rows):
        payload=dict(version=self.gr.version,rows=rows)
        digest=self.owner('preview',**payload)['digest']
        self.owner('publish',confirm='publish',digest=digest,**payload)

    def test_recent_is_numeric_bounded_and_refreshes_after_sync_and_reload(self):
        def codes():
            return [row['card']['code'] for row in self.gr.recent()['items']]
        rows=[sample(i,'SCGR'+str(i)) for i in range(975,1021)]
        rows.extend([sample(1021,'SGCR1021'),sample(1022,'SCGR1022'),sample(1023,'SCGR1022')])
        rows[0][7]='private'
        rows[45][7]='private'
        rows[44][3]='0'
        self.post(list(reversed(rows)))
        self.assertEqual(codes(),['SGCR1021','SCGR1020']+['SCGR'+str(i) for i in range(1018,980,-1)])
        self.assertNotIn('private',str(self.gr.recent()))
        self.post([sample(1025,'SCGR1025'),changed('SCGR1020',1020)],self.ts+1)
        self.assertNotIn('SCGR1020',codes())
        self.assertEqual(codes()[0],'SCGR1025')
        self.assertEqual(len(codes()),40)
        self.restart()
        self.assertNotIn('SCGR1020',codes())
        self.owner('sync_approve',revision=self.gr.revision,code='SCGR1020')
        self.assertEqual(self.gr.recent()['items'][2]['card']['grade'],'9')
        self.replace([sample()])
        self.post([sample(),sample(1025,'SCGR1025')],self.ts+2)
        self.assertEqual(codes(),['SCGR17'])

    def test_route_exact_bytes_auth_and_public_boundaries(self):
        server=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        info={}
        grades.install(server,desk.KEY,self.engine,info)
        url='/scm/grading/sync'
        with TestClient(server.streamable_http_app()) as client:
            body=json.dumps({'ts':self.ts,'rows':[changed()]},ensure_ascii=False).encode()
            sig=hmac.digest(self.key.encode(),body,'sha256').hex()
            headers={'Content-Type':'application/json; charset=utf-8','X-SCM-Signature':sig}
            def send(raw=body,h=headers):
                return client.post(url,content=raw,headers=h)
            self.assertEqual(client.get(url).status_code,405)
            self.assertEqual(send(h={}).status_code,403)
            self.assertEqual(send(body+b' ').status_code,403)
            self.assertEqual(send(h={**headers,'Content-Type':'text/plain'}).status_code,415)
            self.assertEqual(send(h={**headers,'Content-Length':str(grades.MAX_BODY+1)}).status_code,413)
            with patch.dict(os.environ,SCM_GRADING_SYNC_KEY=''):
                self.assertEqual(send().status_code,503)
                self.assertFalse(self.owner()['enabled'])
            result=send()
            self.assertEqual(result.status_code,200)
            self.assertTrue(result.json()['ok'])
            self.assertEqual(result.json()['pending'],1)
            self.assertNotIn('access-control-allow-origin',result.headers)
            self.assertNotIn('SCGR',result.text)
            self.assertNotIn(self.key,str(info))
            self.assertNotIn('SCGR',str(info))
            self.assertEqual(info['grading']['sync']['pending'],1)
            self.assertEqual(send().status_code,409)
        self.assertTrue(self.db.validate())

    def test_private_pairing_only_owner_can_start_and_only_once(self):
        self.assertRaisesRegex(Stop,'paired',self.owner,'sync_setup')
        os.environ.pop('SCM_GRADING_SYNC_KEY')
        server=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        info={}
        registry=grades.install(server,desk.KEY,self.engine,info)
        with TestClient(server.streamable_http_app()) as client:
            def setup(actor=desk.OWNER):
                return client.post('/scm/grading/manage',headers={'origin':HOST},
                                   json=dict(op='sync_setup',proof=sign(actor)))
            def redeem(token,**headers):
                return client.post('/scm/grading/pair',json=dict(token=token),headers=headers)
            self.assertEqual(setup('307').status_code,403)
            first=setup().json()['token']
            replacement=setup()
            self.assertEqual(replacement.headers['cache-control'],'no-store')
            token=replacement.json()['token']
            self.assertRegex(token,'^[0-9a-f]{64}$')
            with self.db.tx() as tx:
                row=tx.one('SELECT * FROM scmg_pair')
                self.assertNotIn(token,str(row))
                self.assertIsNone(row['nonce'])
                self.assertAlmostEqual(row['expires']-int(time.time()),3600,delta=5)
            self.assertEqual(redeem(first).status_code,403)
            self.assertEqual(redeem(token,origin=HOST).status_code,403)
            result=redeem(token)
            self.assertEqual(result.status_code,200)
            self.assertEqual(result.headers['cache-control'],'no-store')
            self.assertNotIn('access-control-allow-origin',result.headers)
            self.key=result.json()['key']
            self.assertRegex(self.key,'^[0-9a-f]{64}$')
            self.assertNotEqual(token,self.key)
            self.assertEqual(redeem(token).status_code,409)
            self.assertEqual(setup().status_code,409)
            self.assertTrue(info['grading']['sync']['enabled'])
            with self.db.tx() as tx:
                row=tx.one('SELECT * FROM scmg_pair')
                self.assertIsNone(row['digest'])
                self.assertEqual(row['expires'],0)
                self.assertNotIn(self.key,str(row))
            for secret in (self.key,token):
                self.assertNotIn(secret,str(info))
                self.assertNotIn(secret,str(registry.manage(dict(op='sync_status',proof=sign(desk.OWNER)))))
        self.restart()
        self.assertTrue(self.owner()['enabled'])
        self.assertTrue(self.post([sample()])['ok'])
        self.assertRaisesRegex(Stop,'paired',self.owner,'sync_setup')
        with patch.dict(os.environ,SCM_GRADING_SYNC_KEY=secrets.token_hex(32)):
            self.assertRaisesRegex(Stop,'signature',self.post,[sample()],self.ts+1)

    def test_expired_token_and_concurrent_redemption(self):
        os.environ.pop('SCM_GRADING_SYNC_KEY')
        token=self.owner('sync_setup')['token']
        with self.db.tx() as tx:
            tx.do('UPDATE scmg_pair SET expires=?',int(time.time())-1)
        self.assertRaisesRegex(Stop,'activation',self.gr.pair,dict(token=token))
        token=self.owner('sync_setup')['token']
        second=grades.Registry(self.db,desk.KEY,{})
        second.load()
        def redeem(reg):
            try:
                return reg.pair(dict(token=token))['key']
            except Stop:
                return None
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            keys=list(pool.map(redeem,[self.gr,second]))
        self.assertEqual(keys.count(None),1)
        self.restart()
        self.assertIn(self.gr.sync_key().decode(),keys)
        self.assertRaisesRegex(Stop,'paired',self.gr.pair,dict(token=token))

    def test_invalid_rejected_without_update(self):
        initial=self.owner()
        for ts in (self.ts-301,self.ts+400,True,0,'now'):
            self.assertRaises(Stop,self.post,[changed()],ts=ts)
        self.assertRaises(Stop,self.post,[sample()],op='publish')
        for rows in ([],[sample()+['private column']],[sample(3,'SCGR2'),sample(4,'SCGR2')]):
            self.assertRaises(Stop,self.post,rows)
        self.assertEqual(self.owner(),initial)

    def test_add_only_private_changes_and_durable_replay_guard(self):
        before=self.owner()
        incomplete=sample(10,'SCGR24')
        incomplete[3]=''
        private=sample(11,'SCGR26')
        private[9]='customer@example.test'
        wrong=sample(12,'SCGR28')
        wrong[5]='157'
        rows=[sample(6,'SGCR21'),changed(),sample(8,'SCGR23'),sample(9,' scgr 23'),
              incomplete,private,wrong]
        response=self.post(rows)
        self.assertEqual((response['count'],response['added'],response['skipped'],response['pending']),(2,1,5,1))
        after=self.owner()
        self.assertNotEqual(before['version'],after['version'])
        self.assertEqual(self.gr.lookup({'code':'17'})['card']['grade'],'8.5')
        self.assertEqual(self.gr.lookup({'code':'SGCR21'})['card']['grade'],'8.5')
        self.assertEqual(after['pending'][0]['new']['player'],'Cầu thủ #7')
        self.assertNotIn('customer@',str(after))
        self.assertGreater(after['lastSync'],0)
        self.restart()
        self.assertEqual(self.owner(),after)
        for ts in (self.ts,self.ts-1):
            self.assertRaisesRegex(Stop,'replay',self.post,rows,ts=ts)
        # Newest snapshot missing a previously published result must preserve it.
        self.post([sample(6,'SGCR21')],ts=self.ts+1)
        self.assertEqual(self.owner()['pending'],[])
        self.assertEqual(self.owner()['version'],after['version'])
        self.assertEqual(self.gr.lookup({'code':'17'})['card']['grade'],'8.5')
        self.assertRaisesRegex(Stop,'conflict',self.owner,'sync_approve',code='SCGR17',revision=after['revision'])

    def test_only_reviewed_change_and_owner_can_publish(self):
        self.post([changed(),sample(4,'SCGR18')])
        first=self.owner()
        self.post([changed(),sample(4,'SCGR18')],self.ts+1)
        self.assertEqual(first['revision'],self.owner()['revision'])
        self.post([changed(),changed('SCGR18',4)],self.ts+2)
        both=self.owner()
        self.assertEqual(len(both['pending']),2)
        for op in ('sync_status','sync_approve'):
            self.assertRaisesRegex(Stop,'forbidden',self.owner,op,actor='307')
            self.assertRaisesRegex(Stop,'session',self.gr.manage,dict(op=op))
        self.assertRaisesRegex(Stop,'conflict',self.owner,'sync_approve',code='SCGR17',revision=first['revision'])
        self.assertRaisesRegex(Stop,'conflict',self.owner,'sync_approve',code='SCGR19',revision=both['revision'])
        out=self.owner('sync_approve',code='SCGR17',revision=both['revision'])
        self.assertEqual([q['code'] for q in out['pending']],['SCGR18'])
        self.assertNotEqual(out['version'],both['version'])
        self.assertRaisesRegex(Stop,'conflict',self.owner,'sync_approve',code='SCGR18',revision=both['revision'])
        self.restart()
        self.assertEqual(self.owner(),out)
        self.assertEqual(self.gr.lookup({'code':'17'})['card']['grade'],'9')
        self.assertEqual(self.gr.lookup({'code':'18'})['card']['grade'],'8.5')

    def test_manual_removal_not_restored_by_sync_and_old_preview_rejected(self):
        version=self.gr.version
        rows=[sample()]
        diff=self.owner('preview',rows=rows,version=version)
        self.post([changed(),sample(4,'SCGR18')])
        self.assertRaisesRegex(Stop,'conflict',self.owner,'publish',confirm='publish',rows=rows,
                               digest=diff['digest'],version=version)
        self.replace([sample(4,'SCGR18')])
        self.assertFalse(self.owner()['pending'])
        self.restart()
        out=self.post([changed(),sample(4,'SCGR18')],self.ts+1)
        self.assertEqual((out['added'],out['skipped']),(0,1))
        self.assertEqual(self.gr.lookup(dict(code='17'))['status'],'not_found')
        self.replace([sample(),sample(4,'SCGR18')])
        self.assertEqual(self.post([changed(),sample(4,'SCGR18')],self.ts+2)['pending'],1)

    def test_concurrency_and_rollbacks(self):
        stale=grades.Registry(self.db,desk.KEY,{})
        stale.load()
        def push():
            try:
                self.post([sample(3,'SCGR40')])
                return 'ok'
            except Stop as err:
                return err.reason
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(list(pool.map(lambda _:push(),(1,2))),['ok','replay'])
        before=self.owner()
        with patch.object(self,'gr',stale):
            self.assertRaisesRegex(Stop,'conflict',self.post,[changed()],self.ts+1)
        with patch.object(grades,'MAX_ROWS',2):
            self.assertRaisesRegex(Stop,'size',self.post,[sample(3,'SCGR41')],self.ts+2)
        self.restart()
        self.assertEqual(self.owner(),before)
        self.assertTrue(self.db.validate())
