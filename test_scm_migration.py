"""Simulate failed inline receipts before the wallet switch. Never contact Sapo."""
import unittest
from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient
import scm_identity
import test_scm_public as public
from scm_ledger import HOLD
from scm_identity import Stop
from test_scm_desk import cmd,proof,KEY,OWNER


class Migration(unittest.TestCase):
    setUp=public.Public.setUp
    tearDown=public.Public.tearDown
    reopen=public.Public.reopen
    make_order=public.Public.make_order
    day_request=public.Public.day_request

    def pending(self,stage='receipt'):
        self.lot=public.mutate(self.engine,OWNER,self.day_request('public'))['id']
        q=self.engine.handle('22',cmd('join',lot=self.lot,method='qr',amount=HOLD))['ticket']
        self.old=q['code']
        self.transfer=self.make_order(self.old,'22')
        order=dict(self.transfer[2],financial_status='pending',paid_on=None)
        self.api.orders=[order]
        self.api.payment=[]
        with self.db.tx() as tx:tx.do("INSERT INTO scma_inline VALUES(?,?)",self.old,stage)
        self.t+=4
        self.db.reconcile(self.old,'501',order,[])
        self.req=cmd('topup',amount=HOLD,lot=self.lot,previous=self.old)
        self.join=cmd('join',amount=HOLD,method='wallet',lot=self.lot,previous=self.old)
        self.assertRaises(Stop,self.engine.handle,'22',self.req)
        self.t=q['expires']+8
        self.db.tick()

    def test_switch_bound_order_only_then_no_duplicate_money(self):
        self.pending()
        view=self.db.snapshot('22')
        self.assertTrue(view['lots'][0]['intent']['legacySwitch'])
        self.assertTrue(view['lots'][0]['topupReady'])
        self.assertNotIn(self.old,str(self.db.snapshot('33')))
        self.assertRaises(Stop,self.engine.handle,'33',self.req)
        self.assertRaises(Stop,self.engine.handle,'22',dict(self.req,previous='wrong'))
        self.assertRaises(Stop,self.engine.handle,'22',dict(self.req,previous=None))
        self.assertRaises(Stop,self.db.command,'22',self.req)
        self.assertRaises(Stop,self.engine.handle,'22',self.join)
        t=self.engine.handle('22',self.req)['ticket']
        self.assertNotEqual(t['code'],self.old)
        self.engine.handle('22',dict(op='checkout',code=t['code']))
        new=self.make_order(t['code'],'22',502,702)
        self.t+=4
        self.db.reconcile(*new)
        self.assertRaises(Stop,self.engine.handle,'22',dict(self.join,previous=None))
        self.assertEqual(self.db.snapshot('22')['wallet']['free'],HOLD)
        for _ in range(2):
            out=self.engine.handle('22',self.join)
            self.assertTrue(out['lots'][0]['held'])
        # Old delayed proof can never double-fund or auto-bid.
        self.db.reconcile(*self.transfer)
        view=self.db.snapshot('22')
        self.assertEqual(view['wallet']['free'],0)
        self.assertEqual(view['wallet']['held'],HOLD)
        self.assertEqual(view['lots'][0]['bids'],0)
        self.assertEqual(public.overview(self.engine)['review'][0]['code'],self.old)
        self.t=view['lots'][0]['end']
        self.assertEqual(self.db.snapshot('22')['wallet']['free'],HOLD)

    def test_cannot_switch_if_order_already_paid_or_wrong_buyer(self):
        self.pending()
        orig=self.api.orders[0]
        for o in (self.transfer[2],dict(orig,customer={'id':33}),dict(orig,note='other')):
            self.api.orders=[o]
            self.assertRaises(Stop,self.engine.handle,'22',self.req)
        self.assertIsNone(self.db.snapshot('22')['wallet']['topup'])
        self.assertFalse(self.api.writes)

    def test_image_success_never_offers_switch(self):
        self.pending('image')
        self.assertNotIn('legacySwitch',self.db.snapshot('22')['lots'][0]['intent'])
        self.assertRaises(Stop,self.engine.handle,'22',self.req)

    def test_signed_http_checkout(self):
        lot=public.mutate(self.engine,OWNER,self.day_request('public'))['id']
        app=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        scm_identity.install(app,'test',KEY,self.engine.info,self.engine)
        with TestClient(app.streamable_http_app()) as c:
            def send(**req):return c.post('/scm/auction/v1',json=req,headers={'origin':scm_identity.HOST})
            req=cmd('topup',amount=HOLD,lot=lot)
            self.assertFalse(send(**req).is_success)
            self.assertFalse(send(**cmd('join',lot=lot,method='qr',amount=HOLD,proof=proof('22'))).is_success)
            r=send(**req,proof=proof('22')).json()
            self.assertTrue(r['verified'])
            self.assertTrue(r['lots'][0]['topupReady'])
            self.assertEqual(r['wallet']['topup'],r['ticket'])
            code=r['ticket']['code']
            self.assertFalse(send(op='directQR',proof=proof('22'),code=code).is_success)
            self.assertFalse(send(op='checkout',proof=proof('33'),code=code).is_success)
            self.assertFalse(self.api.writes)
            r=send(op='checkout',proof=proof('22'),code=code).json()
            self.assertTrue(r['ready'] and r['verified'])
            self.assertEqual(self.db.snapshot('22')['wallet']['free'],0)
