"""MCP transport, privacy boundary and one-off owner approvals. Isolated fixtures only."""
from concurrent.futures import ThreadPoolExecutor
import json
from unittest import TestCase
from unittest.mock import patch
from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient

import scm_mcp as module
import scm_desk
import scm_identity as auth
from scm_identity import Stop, HOST
from test_scm_partner import KEY, OWNER, sign
import test_scm_mcp_catalog as fixtures


class GatewayTests(TestCase):
    def setUp(self):
        case=self.case=fixtures.TestCommands()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.api,self.db,self.engine=case.api,case.db,case.engine
        self.now=1
        self.srv=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        scm_desk.install(self.srv,KEY,self.engine,self.engine.info)
        self.g=module.install(self.srv,self.engine,KEY)
        self.g.clock=lambda:self.now
        self.edit=dict(op='product_update',id='301',variant='202',expect_stock=4,delta=-1)
        self.enterContext(patch.object(auth,'_rates',auth.collections.OrderedDict()))

    def stage(self,*commands):
        issued=self.g.request(list(commands or [self.edit]))
        ref=issued['review'].split('#')[-1]
        self.assertNotIn(issued['receipt'],issued['review'])
        return ref,issued['receipt']

    def owner(self,mode,actor=OWNER,**kw):
        return scm_desk.handle(KEY,self.engine,self.engine.info,
                               dict(op='mcp',mode=mode,proof=sign(actor),**kw))

    def test_public_connection_is_constant_size_and_allowlisted(self):
        theme=dict(private='PRIVATE',auction_release=dict(ledger='attached',scheduler='ready',
                        qr_capabilities={'source':'PRIVATE'},winner_products={'token':'PRIVATE'}))
        out=module.connection(dict(products='ok',themes='ok'),theme)
        self.assertTrue(out['sapo_connected'])
        self.assertFalse(out['write_enabled'])
        self.assertNotIn('PRIVATE',str(out))
        self.assertLess(len(module._json(out)),700)

    def test_mcp_over_http_stages_only_and_gets_one_copy_after_signed_consent(self):
        with TestClient(self.srv.streamable_http_app()) as c:
            def rpc(method,params):
                r=c.post('/mcp',headers={'Accept':'application/json, text/event-stream'},
                         json={'jsonrpc':'2.0','id':1,'method':method,'params':params})
                self.assertEqual(r.status_code,200)
                return r.json()['result']
            def call(name,**kwargs):
                r=rpc('tools/call',dict(name=name,arguments=kwargs))
                self.assertFalse(r['isError'])
                self.assertNotIn('structuredContent',r)
                self.assertEqual(len(r['content']),1)
                return json.loads(r['content'][0]['text'])
            tools=rpc('tools/list',{})['tools']
            self.assertEqual({t['name'] for t in tools},{'scm_brief','scm_request','scm_result'})
            self.assertEqual(len(call('scm_brief')['read']),11)
            self.assertIn('args',call('scm_brief',topic='sales'))
            req=call('scm_request',calls=[{'op':'products'}])
            ref,ticket=req['review'].split('#')[-1],req['receipt']
            self.assertFalse(self.api.reads)
            def web(mode,cid=OWNER,origin=HOST,**kw):
                return c.post('/scm/auction/desk',headers={'Origin':origin},
                            json=dict(proof=sign(cid),op='mcp',mode=mode,ref=ref,**kw))
            self.assertEqual(web('inspect','555').status_code,403)
            self.assertEqual(web('inspect',origin='https://example.org').status_code,403)
            self.assertEqual(web('inspect').json()['phase'],'waiting')
            self.assertFalse(self.api.reads)
            a=web('preview').json()
            self.assertTrue(a['external'])
            self.assertNotIn(ticket,str(a))
            self.assertEqual(call('scm_result',receipt=ticket),{'status':'waiting_owner'})
            self.assertEqual(web('approve',approval=a['approval'],confirm='apply').json()['error'],'confirm')
            self.assertEqual(web('approve',approval=a['approval'],confirm='share').json()['result'],a['preview'])
            self.assertEqual(call('scm_result',receipt=ticket),a['preview'])
            self.assertEqual(call('scm_result',receipt=ticket),{'error':'expired'})
            script=c.get('/scm/auction/mcp.js')
            self.assertEqual(script.status_code,200)
            self.assertEqual(script.headers['access-control-allow-origin'],HOST)
            self.assertNotIn(KEY,script.text)
            self.assertNotIn(ticket,script.text)

    def test_no_leak_before_review_or_after_denial_timeout_and_reset(self):
        ref,receipt=self.stage()
        with self.assertRaises(Stop):self.g.result(ref)
        with self.assertRaises(Stop):self.owner('inspect',ref=receipt)
        with self.assertRaises(Stop):self.owner('preview','222',ref=ref)
        self.assertFalse(self.api.reads)
        self.owner('deny',ref=ref)
        self.assertEqual(self.g.result(receipt),dict(status='denied'))
        ref,receipt=self.stage()
        preview=self.owner('preview',ref=ref)
        self.now+=module.TTL
        with self.assertRaisesRegex(Stop,'expired'):
            self.owner('approve',ref=ref,approval=preview['approval'],confirm='apply')
        with self.assertRaisesRegex(Stop,'expired'):self.g.result(receipt)
        self.assertFalse(self.g.jobs)
        self.assertFalse(self.api.puts)

    def test_one_approval_covered_exact_mutation_concurrent_submissions(self):
        ref,receipt=self.stage()
        plan=self.owner('preview',ref=ref)
        self.assertFalse(self.api.puts)
        self.assertEqual(plan['preview']['product_update']['change']['estimated_stock'],3)
        args=dict(ref=ref,approval=plan['approval'],confirm='apply')
        with self.assertRaises(Stop):self.owner('approve',**args,calls=[dict(self.edit,delta=3)])
        with self.assertRaises(Stop):self.owner('approve','555',**args)
        with self.assertRaises(Stop):self.owner('approve',**dict(args,approval='wrong'))
        def approve(i):
            try:return self.owner('approve',**args)['phase']
            except Stop as e:return e.reason
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(list(pool.map(approve,[1,2])),['done','expired'])
        self.assertEqual(len(self.api.puts),1)
        self.assertEqual(self.g.result(receipt)['product_update']['stock'],3)
        self.assertFalse(self.g.jobs)
        with self.db.tx() as tx:
            log=tx.rows('SELECT * FROM scma_mcp_run')
            self.assertEqual([r['state'] for r in log],['done'])
            self.assertNotIn(receipt,str(log))

    def test_changed_input_or_provider_timeout_is_not_retried(self):
        ref,receipt=self.stage()
        plan=self.owner('preview',ref=ref)
        self.api.obj['variants'][1]['inventory_quantity']=0
        out=self.owner('approve',ref=ref,approval=plan['approval'],confirm='apply')
        self.assertEqual(out['result']['status'],'review')
        self.assertFalse(self.api.puts)
        self.assertFalse(self.g.result(receipt)['retry'])
        self.api.obj['variants'][1]['inventory_quantity']=4
        ref,receipt=self.stage()
        plan=self.owner('preview',ref=ref)
        out=self.owner('approve',ref=ref,approval=plan['approval'],confirm='apply')
        self.assertEqual(out['result']['reason'],'duplicate')
        self.assertFalse(self.api.puts)

    def test_no_remote_access_to_local_report_and_input_limits(self):
        res=self.owner('local',calls=[dict(op='health'),dict(op='team')])
        self.assertEqual(set(res['result']),{'team','health'})
        self.assertFalse(res['external'])
        self.assertFalse(self.g.jobs)
        for calls in ([],[self.edit,{'op':'health'}],[dict(op='team',actor='333')],
                      [{'op':'nonexistent'}],[{'op':'health'}]*7,[dict(op='team',q='x'*50000)]):
            with self.assertRaises(Stop):self.g.request(calls)
        with patch.object(module,'CAPACITY',1):
            self.stage()
            with self.assertRaisesRegex(Stop,'slow'):self.stage()
            self.assertIn('result',self.owner('local',calls=[dict(op='team')]))

    def test_public_view_only_published_lots_and_bounded(self):
        lot=self.case.draft('Box DAKA fixture')
        self.case.draft('PRIVATE')
        self.case.submit('auction_batch',dict(ids=[lot],end=self.db.now()+3600))
        with patch.object(module.scm_featured,'read_lots',wraps=module.scm_featured.read_lots) as read:
            self.assertEqual(self.g.brief('live')['count'],1)
            self.assertEqual(self.g.brief('live',q='PRIVATE')['count'],0)
            page=self.g.brief('live',q='daka',limit=1)
            self.assertEqual(read.call_count,1)
        self.assertEqual(page['rows'][0][1],'Box DAKA fixture')
        self.assertNotRegex(str(page),'PRIVATE|leader|customer|email|phone')
        with self.assertRaises(Stop):self.g.brief('live',limit=500)
