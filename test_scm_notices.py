"""Only synthetic signed members and stub Sapo data. No network requests."""
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient

import scm_notices as api
import scm_notice_theme as theme
import scm_notice_orders as orders
import scm_shop106
from scm_identity import HOST, Stop
from scm_ledger import Ledger
from test_scm_partner import KEY, sign
import test_scm_offers as offers


class Inbox(unittest.TestCase):
    setUp = offers.Offers.setUp
    call = offers.Offers.call
    new = offers.Offers.new

    def req(self, op='list', actor=None, **kw):
        return api.handle(KEY,self.engine,dict(op=op,proof=sign(actor or self.actor),**kw))

    def test_conversation_payment_and_read_state_across_logins(self):
        r = self.new()
        self.t += 1
        self.call(offers.OWNER,'accept',r)
        self.t += 1
        order = self.api.add(customer={'id':self.actor}, note='PRIVATE', email='PRIVATE')
        api.observe(self.engine,[order,order])
        snap = self.req()
        self.assertEqual(self.req('count'),dict(unread=3))
        self.assertEqual([i['kind'] for i in snap['items']],['order','offer','offer'])
        self.assertNotIn('PRIVATE',repr(snap))
        self.assertEqual(snap['items'][0]['target'],'/account/orders')
        self.assertEqual(snap['items'][1]['target'],'/account#scm-offers')
        ids = [i['id'] for i in snap['items']]
        self.assertEqual(self.req('read',self.alt,ids=ids),{'items':[],'unread':0})
        self.assertEqual(self.req('count')['unread'],3)
        self.assertEqual(self.req('read',ids=ids[:1])['unread'],2)
        self.assertEqual(self.req('read',ids=ids[:1])['unread'],2)
        self.t += 30
        order.update(financial_status='paid',paid_on=offers.iso(self.t))
        api.observe(self.engine,[order])
        result = self.req('read',ids=ids)
        self.assertEqual(result['unread'],1)
        self.assertFalse(result['items'][0]['read'])
        self.assertTrue(all(i['read'] for i in result['items'][1:]))
        # Reopen the SQLite file as on deploy. No session-specific read state.
        self.engine.db = Ledger(self.db.path,'',clock=lambda:self.t)
        self.engine.db.bid_mode=True
        self.assertEqual(self.req(),result)
        self.t += api.WINDOW+86400
        self.assertEqual(self.req(),dict(items=[],unread=0))

    def test_malformed_client_inputs(self):
        for params in [dict(owner=True),dict(customer_id=self.alt),dict(ids=[])]:
            with self.assertRaises(Stop):self.req(**params)
        for ids in [[],[None],[True],[-1],['3'],[2**52],[3]*201]:
            with self.assertRaises(Stop):self.req('read',ids=ids)

    def test_outage_is_isolated(self):
        with patch.object(orders,'observe',side_effect=RuntimeError):
            api.observe(self.engine, [self.api.add()])
        self.assertEqual(self.info['notice_orders'],'retry')
        self.assertTrue(self.db.validate())

    def test_http(self):
        app=FastMCP('notice test',stateless_http=True,json_response=True)
        api.install(app,KEY,self.engine)
        with TestClient(app.streamable_http_app()) as c:
            path='/scm/notices'
            def req(body,origin=HOST):
                return c.post(path,json=body,headers={'Origin':origin})
            good=dict(op='list',proof=sign(self.actor))
            self.assertEqual(req(good,'https://example.org').status_code,403)
            self.assertEqual(req(dict(op='list')).status_code,401)
            bad=sign(self.actor)
            bad['responses'][0]=bad['responses'][1]
            self.assertEqual(req(dict(op='list',proof=bad)).status_code,401)
            self.assertEqual(req(dict(good,more='x'*5200)).status_code,413)
            self.assertEqual(req(dict(good,owner=True)).status_code,400)
            self.assertEqual(c.options(path,headers={'Origin':HOST}).status_code,204)
            response=req(good)
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.headers['access-control-allow-origin'],HOST)
            self.assertIn('no-store',response.headers['cache-control'])
            self.assertEqual(response.json(),dict(items=[],unread=0))
            code=c.get(path+'.js')
            self.assertIn('text/javascript',code.headers['content-type'])
            self.assertIn('export function createPanel',code.text)
            self.assertIn('sc-notice-bell',code.text)
            self.assertNotIn(KEY,code.text)
            for expr in ('localStorage','sessionStorage','document.cookie'):
                self.assertNotIn(expr,code.text)


class Header(unittest.TestCase):
    def setUp(self):
        self.before=self.html=scm_shop106.targets()[theme.HEAD]
        self.writes=[]
        self.report={}
        self.job=dict(expires=int(time.time())+1200,target=theme.digest(theme.target()))

    def put(self,url,json):
        self.assertEqual(url,theme.BASE+f'themes/{theme.THEME}/assets.json')
        self.assertEqual(json['asset']['key'],theme.HEAD)
        self.html=json['asset']['value']
        self.writes.append(self.html)
        return SimpleNamespace(status_code=200)

    def run_release(self):
        def api(c,verb,path):
            self.assertEqual((verb,path),('GET','themes.json'))
            return dict(themes=[dict(id=theme.THEME,role='main')])
        theme.publish(self,api,lambda *args:self.html,self.report,self.job)

    @patch('scm_notice_theme.inspect_page',return_value=True)
    def test_once(self,inspect):
        self.run_release()
        self.run_release()
        self.assertEqual(len(self.writes),1)
        self.assertTrue(theme.known(theme.HEAD,self.html))
        self.assertEqual(self.html.count(theme.MARK),1)
        self.assertIn('{% if customer %}<script type="module"',self.html)
        self.assertIn('class="s-acct"',self.html)
        self.assertIn('class="s-bag"',self.html)
        self.assertLess(len(self.html.encode()),78000)

    def test_window_and_conflict(self):
        self.html+='external'
        with self.assertRaisesRegex(Stop,'conflict'):self.run_release()
        self.html=self.before
        self.job['expires']=0
        with self.assertRaisesRegex(Stop,'expired'):self.run_release()
        self.assertEqual(self.writes,[])

    @patch('scm_notice_theme.inspect_page',side_effect=Stop('render'))
    def test_restore(self,inspect):
        with self.assertRaisesRegex(Stop,'render'):self.run_release()
        self.assertTrue(self.report['restored'])
        self.assertEqual(self.html,self.before)
