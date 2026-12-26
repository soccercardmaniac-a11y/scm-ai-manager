"""Sapo carrier booking on A and an external tracking reference only on B/C/D.

The signed desk uses a temporary ledger and an in-memory Sapo. There are no
carrier requests, customer operations, network calls or credentials.
"""
import os
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import scm_sapo_ship_sync as sync
import scm_shipping as shipping
from scm_identity import Stop
import test_scm_sapo_ship_sync as fixture
from test_scm_shipping import KEY, OWNER, USER

CODE=fixture.CODE


class Integrated(TestCase):
    def setUp(self):
        self.c=fixture.Sync()
        self.c.setUp()
        self.addCleanup(self.c.doCleanups)
        self.case=self.c.case
        self.f=self.case.f
        self.db=self.f.db
        self.ids=['o601']

    def plan(self):
        return self.case.act('preview',ids=self.ids)

    def arm(self,consent=True,**options):
        def exchange(action,**params):
            ticket=self.case.spx(self.plan(),action,ids=self.ids,**options,**params)
            return self.case.redeem(ticket['ticket'],action)
        quote=exchange('quote')
        booking=exchange('book',quoteId=quote['quoteId'],total=15000,syncSapo=consent)
        self.assertTrue(self.case.redeem(booking['arm'],'arm')['armed'])

    def retry(self,code=CODE,**changes):
        data=dict(confirm='syncSapo',binding=self.c.pack,tracking=code)
        data.update(changes)
        return self.case.act('syncSapo',**data)

    def test_approved_one_integrated_label_shared_across_four_sapo_receipts(self):
        self.case.act('release',ids=self.ids,binding=self.c.pack,confirm='release')
        for oid in ('902','903'):
            order=self.c.orders[oid]=self.case.add(oid)
            order.update(shipping_lines=[dict(title='Keep Stack',price=0)],total_price=120000)
            order['line_items'][0]['id']=int(oid)*10
            order['shipping_address']['address1']='Địa chỉ cũ'
        p=self.plan()
        self.c.pack=p['binding']
        self.assertTrue(p['sapoEligible'])
        self.assertEqual(len(p['orders']),4)
        self.arm()
        self.assertTrue(self.plan()['spxPending'])
        self.assertFalse(self.c.posts)
        self.c.record('601',service='spx_express')
        anchor=deepcopy(self.case.now)
        result=self.plan()
        self.assertEqual(result['sync']['synced'],4)
        self.assertNotIn('direct',result)
        self.assertEqual([oid for oid,_ in self.c.posts],['501','902','903'])
        for oid,data in self.c.posts:
            f=data['fulfillment']
            self.assertEqual((f['tracking_number'],f['service'],f['notify_customer']),(CODE,'manual',False))
            self.assertEqual(len(f['line_items']),4 if oid=='501' else 1)
        self.assertEqual(self.case.now,anchor)
        self.assertEqual(self.retry()['sync'],result['sync'])
        self.assertEqual(self.plan()['sync'],result['sync'])
        self.assertFalse(any(r['state']=='sent' for r in self.case.act()['rows']))
        self.assertEqual(self.case.redeem(self.case.spx(result,'print')['ticket'],'print')['tracking'],CODE)
        with self.assertRaises(Stop):self.case.spx(result)
        with self.assertRaises(Stop):self.case.act('release',confirm='release',ids=self.ids,binding=self.c.pack)
        self.assertTrue(all(r['state']=='kept' for r in self.f.mine()))
        sent=self.case.send(result,tracking=CODE)
        self.assertEqual(sent['sync']['synced'],4)
        self.assertEqual(self.case.send(result,tracking=CODE),sent)
        self.assertEqual(self.retry(),sent)
        rows=self.case.act()['rows']
        self.assertEqual(len(rows),7)
        self.assertEqual({(r['binding'],r['sync']['synced'],r['state'],r['tracking']) for r in rows},
                         {(self.c.pack,4,'sent',CODE)})
        self.assertEqual({r['ship']['tracking'] for r in self.f.mine()},{CODE})
        self.assertEqual(len(self.c.posts),3)

    def test_only_buyer_sees_shared_tracking_before_and_after_handoff(self):
        self.arm()
        self.c.record('601',service='spx_express')
        p=self.plan()
        expected=dict(tracking=CODE,orders=['#501','#601'],sent=False)
        mine=self.f.signed(USER,'myStack')
        self.assertEqual(mine['parcels'],[expected])
        self.assertEqual({(r['ship']['tracking'],r['ship']['state']) for r in mine['rows']},
                         {(CODE,'booked')})
        self.assertFalse(self.f.signed('223','myStack').get('parcels'))
        with self.db.tx() as tx,self.assertRaisesRegex(Stop,'duplicate'):
            shipping.direct_spx._unique(tx,CODE)
        self.case.send(p,tracking=CODE)
        self.assertEqual(self.f.signed(USER,'myStack')['parcels'],[dict(expected,sent=True)])

    def test_require_fresh_quote_for_the_same_physical_parcel(self):
        p=self.plan()
        for dims in ([1,2],[-1,2,3],[10,15,61],[10,True,10],[2,3,4,5],None):
            with self.assertRaisesRegex(Stop,'invalid'):
                self.case.spx(p,dimensions=dims)
        dims=[25,20,10]
        t=self.case.spx(p,dimensions=dims)
        q=self.case.redeem(t['ticket'])
        self.assertEqual(q['dimensions'],dims)
        book=dict(quoteId=q['quoteId'],total=16000,dimensions=dims,syncSapo=True)
        with self.assertRaisesRegex(Stop,'invalid'):
            self.case.spx(p,'book',**dict(book,syncSapo=1))
        for change in [dict(grams=1151),dict(dimensions=[25,20,11]),dict(quoteId='0'*32)]:
            with self.assertRaisesRegex(Stop,'spx_quote_expired'):
                self.case.spx(p,'book',**dict(book,**change))
        self.f.t+=241
        with self.assertRaisesRegex(Stop,'spx_quote_expired'):
            self.case.spx(p,'book',**book)
        self.assertFalse(self.c.posts)

    def test_preexisting_or_old_client_booking_needs_consent_and_exact_label(self):
        self.arm(consent=False)
        self.c.record('601',service='integrated')
        self.assertTrue(self.plan()['canSyncSapo'])
        self.assertNotIn('sync',self.plan())
        with self.assertRaises(Stop):self.retry(confirm='other')
        with self.assertRaises(Stop):self.retry(code='SPXVN111111')
        with self.assertRaises(Stop):self.retry(who=USER)
        with self.assertRaises(Stop):self.retry(who=OWNER)
        self.assertFalse(self.c.posts)
        self.assertEqual(self.retry()['sync']['synced'],2)
        self.assertEqual(self.retry()['sync']['synced'],2)
        self.assertEqual([x[0] for x in self.c.posts],['501'])

    def test_unassisted_label_without_authorization_remains_read_only(self):
        self.c.record('601')
        p=self.plan()
        self.assertTrue(p['canSyncSapo'])
        self.assertTrue(self.case.send(p,tracking=CODE)['saved'])
        with self.assertRaises(Stop):self.retry()
        self.assertFalse(self.c.posts)

    def test_foreign_or_cancelled_or_partial_or_conflicting_anchor_never_copied(self):
        self.arm()
        self.c.record('601',service='integrated')
        f=self.case.now['fulfillments'][0]
        for edit in [dict(order_id=777),dict(status='cancelled'),dict(tracking_number=''),
                     dict(line_items=[dict(f['line_items'][0],quantity=3)])]:
            with patch.dict(f,edit),self.assertRaises(Stop):self.plan()
        with patch.dict(f,tracking_company='Other courier'):
            self.assertNotIn('sync',self.plan())
            with self.assertRaises(Stop):self.retry()
        with patch.dict(self.f.source,refunds=[{}]),self.assertRaises(Stop):self.plan()
        self.assertFalse(self.c.posts)
        self.assertEqual(self.plan()['sync']['synced'],2)
        with patch.dict(f,tracking_number='SPXVN111111'),self.assertRaises(Stop):self.plan()
        with patch.dict(self.f.source,fulfillment_status=None,closed_on=None,fulfillments=[]):
            self.assertEqual(self.retry()['sync']['synced'],2)
        self.assertEqual(len(self.c.posts),1)

    def test_partial_stack_never_authorizes_manual_sync(self):
        self.case.act('release',ids=self.ids,binding=self.c.pack,confirm='release')
        self.f.action(USER,'requestPickup',id=self.f.kept[0])
        p=self.plan()
        self.c.pack=p['binding']
        self.assertFalse(p['sapoEligible'])
        self.c.record('601')
        self.assertNotIn('canSyncSapo',self.plan())
        with self.assertRaises(Stop):self.retry()
        self.assertFalse(self.c.posts)

    def test_worker_recovers_when_staff_tab_closed_and_rechecks_carrier(self):
        self.arm()
        self.c.record('601',service='spx_express')
        self.f.t+=30
        with patch.dict(os.environ,SAPO_API_SECRET=KEY):
            shipping.recover_sapo(self.f.engine)
        self.assertEqual(self.c.posts,[])
        self.assertEqual(self.plan()['sync']['pending'],1)
        with patch.dict(self.case.now['fulfillments'][0],status='cancelled'):
            sync.reconcile(self.f.engine)
        self.assertEqual(self.c.posts,[])
        self.assertEqual(self.retry()['sync']['review'],1)

    def test_worker_closes_gap_without_a_second_carrier_call(self):
        self.arm()
        self.f.t+=25
        self.c.record('601',service='integrated')
        with patch.dict(os.environ,SAPO_API_SECRET=KEY):
            sync.reconcile(self.f.engine)
            sync.reconcile(self.f.engine)
        self.assertEqual([x[0] for x in self.c.posts],['501'])
        self.assertEqual(self.plan()['sync']['synced'],2)
        self.assertTrue(self.case.send(self.plan(),tracking=CODE)['saved'])

    def test_post_timeout_on_stack_checks_again_without_rebooking(self):
        self.arm()
        self.c.record('601',service='integrated')
        def timeout(*a,**kw):
            self.c.post(*a,**kw)
            raise TimeoutError()
        self.c.api.post.side_effect=timeout
        state=self.plan()['sync']
        self.assertEqual((state['synced'],state['pending']),(1,1))
        self.f.t+=20
        self.assertEqual(self.retry()['sync']['synced'],2)
        self.assertEqual(self.case.send(self.plan(),tracking=CODE)['sync']['synced'],2)
        self.assertEqual(len(self.c.posts),1)

    def test_stack_only_matching_anchor_can_use_helper_without_receipt_fee(self):
        self.case.act('release',ids=self.ids,binding=self.c.pack,confirm='release')
        self.f.source['shipping_address']=deepcopy(self.case.now['shipping_address'])
        self.ids=['h501']
        p=self.plan()
        self.c.pack=p['binding']
        self.assertTrue(p['sapoEligible'])
        self.arm(confirmStack=True)
        self.c.record('501',service='integrated')
        self.assertEqual(self.plan()['sync']['synced'],1)
        self.assertFalse(self.c.posts)
        self.assertTrue(self.case.act('send',confirm='send',confirmStack=True,ids=self.ids,
                       binding=self.c.pack,carrier='SPX Express',tracking=CODE)['saved'])
