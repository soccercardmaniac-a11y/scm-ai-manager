"""Native Sapo wallet funding. Only the local storefront stub ever sees these orders."""
import unittest
from concurrent.futures import ThreadPoolExecutor

import test_scm_public as public
from scm_identity import Stop
from scm_ledger import DISCOVERY, HOLD
from scm_public import sweep
from scm_qr_trial import VARIANT
from test_scm_desk import OWNER, cmd
from test_scm_ledger import iso


class Topup(unittest.TestCase):
    def setUp(self):
        self.s=public.Public()
        self.s.setUp()
        self.addCleanup(self.s.doCleanups)
        self.addCleanup(self.s.tearDown)
        req=self.s.day_request('public')
        self.stop=req['stop']
        self.draft=req['id']
        self.lot=public.mutate(self.s.engine,OWNER,req)['id']

    def request(self):
        return cmd('topup',lot=self.lot,amount=HOLD)

    def reserve(self,cid='22'):
        ticket=self.s.engine.handle(cid,self.request())['ticket']
        self.assertTrue(self.s.checkout(cid,ticket['code'])['ready'])
        return ticket

    def balance(self,cid='22',free=0,held=0):
        w=self.s.db.snapshot(cid)['wallet']
        self.assertEqual((w['free'],w['held'],w['wait']),(free,held,0))
        return w

    def test_open_wallet_and_fixed_amount_required(self):
        s=self.s
        self.assertRaises(Stop,s.engine.handle,'901',self.request())
        for bad in [dict(confirm=None),dict(amount=1),dict(amount='20000'),dict(amount=20000.0),
                    dict(lot=self.draft),dict(lot='missing'),dict(key='')]:
            with self.subTest(bad=bad):
                self.assertRaises(Stop,s.engine.handle,'22',dict(self.request(),**bad))
        s.t=self.stop
        self.assertRaises(Stop,s.engine.handle,'22',self.request())
        self.assertFalse(s.db.reconcile_list())
        self.assertFalse(s.api.writes)

    def test_private_idempotent_intent_and_one_checkout_lease(self):
        s=self.s
        req=self.request()
        with ThreadPoolExecutor(4) as p:
            responses=list(p.map(lambda _:s.engine.handle('22',req),range(5)))
        ticket=responses[0]['ticket']
        code=ticket['code']
        self.assertRegex(code,r'^SCMA[0-9A-F]{24}$')
        self.assertEqual((ticket['kind'],ticket['status'],ticket['amount'],ticket['variant']),
                         ('topup','created',HOLD,VARIANT))
        self.assertEqual({r['ticket']['code'] for r in responses},{code})
        self.assertEqual(s.db.snapshot('22')['wallet']['topup'],ticket)
        self.assertRaises(Stop,s.engine.handle,'22',dict(req,amount=1))
        self.assertEqual(s.engine.handle('22',self.request())['ticket']['code'],code)
        self.assertEqual([q['code'] for q in s.db.reconcile_list()],[code])
        for snapshot in (s.engine.public(),s.db.snapshot('33'),s.db.snapshot('22')):
            self.assertEqual([row['id'] for row in snapshot['lots']],[self.lot])
            self.assertNotIn(code,str(snapshot['lots']))
        self.assertNotIn(code,str(s.db.snapshot('33')))
        self.assertIsNone(s.engine.public()['wallet'])
        self.assertEqual({i['id'] for i in public.overview(s.engine)['items']},{self.lot,self.draft})
        self.assertRaises(Stop,s.checkout,'33',code)
        self.assertRaises(Stop,s.engine.handle,'22',dict(op='directQR',code=code))
        self.assertFalse(s.api.writes)
        s.checkout('22',code)
        s.reopen()
        s.checkout('22',code)
        self.assertEqual(s.api.v['inventory_quantity'],1)
        self.assertTrue(s.api.deposit['published_on'])
        s.api.v.update(inventory_quantity=0)
        self.assertRaises(Stop,s.checkout,'22',code)
        self.assertEqual(s.api.v['inventory_quantity'],0)
        self.balance()

    def test_order_must_follow_native_checkout_authorization(self):
        s=self.s
        for i,cid in enumerate(('22','33')):
            code=s.engine.handle(cid,self.request())['ticket']['code']
            proof=s.make_order(code,cid,501+i,701+i)
            s.t+=4
            if i:s.checkout(cid,code)  # Too late. The order predates checkout.
            s.db.reconcile(*proof)
            self.assertEqual(self.balance(cid)['topup']['status'],'review')
            sweep(s.engine)

    def test_poll_credit_once_then_explicit_join_and_release(self):
        s=self.s
        code=self.reserve()['code']
        proof=s.make_order(code,'22')
        order=proof[2]
        s.api.orders=[dict(order,financial_status='pending',paid_on=None)]
        s.api.payment=[]
        s.api.v.update(inventory_quantity=0)
        s.t+=4
        s.api.observe(s.db.reconcile_list(),s.db.reconcile)
        self.assertEqual(self.balance()['topup']['status'],'waiting')
        self.assertRaises(Stop,s.checkout,'22',code)
        sweep(s.engine)
        self.assertFalse(s.api.deposit['published_on'])
        s.reopen()
        s.api.orders=[order]
        s.api.payment=proof[3]
        s.api.observe(s.db.reconcile_list(),s.db.reconcile)
        with ThreadPoolExecutor(4) as p:
            list(p.map(lambda _:s.db.reconcile(*proof),range(6)))
        s.reopen()
        self.assertEqual(len(self.balance(free=HOLD)['history']),1)
        self.assertFalse(s.db.snapshot('22')['lots'][0]['held'])
        self.assertFalse(public.detail(s.db,dict(id=self.lot))['orders'])
        self.assertRaises(Stop,s.engine.handle,'22',self.request())
        join=cmd('join',lot=self.lot,method='wallet',amount=HOLD)
        for _ in range(2):
            self.assertTrue(s.engine.handle('22',join)['lots'][0]['held'])
        self.balance(held=HOLD)
        self.assertRaises(Stop,s.engine.handle,'22',self.request())
        s.t=self.stop
        s.db.tick()
        s.db.reconcile(*proof)
        self.assertEqual(len(self.balance(free=HOLD)['history']),3)
        self.assertIsNone(public.detail(s.db,dict(id=self.lot))['item']['due'])

    def test_reject_mismatched_or_unverified_sapo_receipts(self):
        s=self.s
        for i,change in enumerate((
                lambda o,r:o.update(customer={'id':33}),
                lambda o,r:o.update(total_discounts=1),
                lambda o,r:o.update(total_price=19999),
                lambda o,r:r.update(amount=19999),
                lambda o,r:r.update(user_id=1),
                lambda o,r:r['receipt'].pop('reference'),
                lambda o,r:o['line_items'][0].update(requires_shipping=True),
                lambda o,r:o['line_items'][0].update(variant_id=123),
                lambda o,r:o.update(note='different'),
                lambda o,r:o.update(shipping_lines=[{'price':1}]))):
            with self.subTest(case=i):
                cid=str(1000+i)
                s.db.register(cid,s.t)
                proof=s.make_order(self.reserve(cid)['code'],cid,501+i,701+i)
                change(proof[2],proof[3][0])
                s.t+=4
                s.db.reconcile(*proof)
                self.assertEqual(self.balance(cid)['topup']['status'],'review')
                sweep(s.engine)
                self.assertFalse(s.api.deposit['published_on'])
        self.balance('33')

    def test_concurrent_buyers_never_share_receipts_or_stock(self):
        s=self.s
        first=s.make_order(self.reserve()['code'],'22')
        second=s.make_order(self.reserve('33')['code'],'33',502,702)
        self.assertEqual(s.api.v['inventory_quantity'],2)
        s.t+=4
        s.db.reconcile(*first)
        sweep(s.engine)
        self.assertEqual(s.api.v['inventory_quantity'],1)
        self.assertTrue(s.api.deposit['published_on'])
        second[3][0]['receipt']['reference']=first[3][0]['receipt']['reference']
        s.db.reconcile(*second)
        self.balance(free=HOLD)
        self.assertEqual(self.balance('33')['topup']['status'],'review')
        sweep(s.engine)
        self.assertEqual(s.api.v['inventory_quantity'],0)
        self.assertFalse(s.api.deposit['published_on'])

    def test_late_discovery_uses_bank_time_even_after_cleanup(self):
        s=self.s
        ticket=self.reserve()
        proof=s.make_order(ticket['code'],'22')
        s.t=ticket['expires']+2
        s.db.tick()
        s.reopen()
        sweep(s.engine)
        self.assertFalse(s.api.deposit['published_on'])
        self.assertEqual(s.api.v['inventory_quantity'],0)
        self.assertRaises(Stop,s.checkout,'22',ticket['code'])
        self.assertIn(ticket['code'],[q['code'] for q in s.db.reconcile_list()])
        s.db.reconcile(*proof)
        s.db.reconcile(*proof)
        self.assertEqual(len(self.balance(free=HOLD)['history']),1)

    def test_delayed_poll_of_linked_order_cannot_miss_on_time_payment(self):
        s=self.s
        ticket=self.reserve()
        proof=s.make_order(ticket['code'],'22')
        pending=dict(proof[2],financial_status='pending',paid_on=None)
        s.t+=4
        s.db.reconcile(ticket['code'],'501',pending,[])
        sweep(s.engine)
        s.t=ticket['expires']+10
        s.db.tick()
        s.db.reconcile(ticket['code'],'501',pending,[])
        self.assertIn(ticket['code'],[q['code'] for q in s.db.reconcile_list()])
        self.balance()
        s.db.reconcile(*proof)
        self.balance(free=HOLD)

    def test_retry_after_confirmed_unpaid_cancellation(self):
        s=self.s
        code=self.reserve()['code']
        proof=s.make_order(code,'22')
        s.t+=3
        void=dict(proof[2],financial_status='voided',cancelled_on=iso(s.t),paid_on=None)
        s.db.reconcile(code,'501',void,[])
        sweep(s.engine)
        replacement=self.reserve()['code']
        self.assertNotEqual(code,replacement)
        s.db.reconcile(*proof)
        self.balance()
        paid=s.make_order(replacement,'22',502,702)
        s.t+=4
        s.db.reconcile(*paid)
        self.balance(free=HOLD)

    def test_late_payment_cannot_credit_wallet(self):
        s=self.s
        ticket=self.reserve()
        proof=s.make_order(ticket['code'],'22')
        proof[2]['paid_on']=proof[3][0]['created_on']=iso(ticket['expires'])
        s.t=ticket['expires']+1
        s.db.tick()
        s.db.reconcile(*proof)
        self.assertEqual(self.balance()['topup']['status'],'review')
        self.assertRaises(Stop,s.engine.handle,'22',self.request())

    def test_receipt_beyond_discovery_window_needs_review(self):
        s=self.s
        ticket=self.reserve()
        proof=s.make_order(ticket['code'],'22')
        s.t=ticket['expires']+DISCOVERY
        s.db.reconcile(*proof)
        self.assertEqual(self.balance()['topup']['status'],'review')
