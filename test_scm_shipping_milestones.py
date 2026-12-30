"""Offline queue views. A label, physical handoff and delivery are distinct."""
from copy import deepcopy
from unittest import TestCase

import scm_shipping
from scm_identity import Stop
from test_scm_shipping import USER, OWNER
import test_scm_sapo_ship_sync as fixture

CODE=fixture.CODE


class ShippingMilestones(TestCase):
    def setUp(self):
        self.c=c=fixture.Sync()
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.act=c.case.act
        self.draft=dict(ids=c.ids,binding=c.pack)

    def queue(self, **params):
        return self.act('queue',**params)['rows']

    def release(self):
        self.act('release',confirm='release',**self.draft)

    def assert_open(self):
        with self.c.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT sent FROM scma_pack WHERE id=?',self.c.pack)['sent'])
            self.assertIsNone(tx.one('SELECT 1 FROM scma_outbound'))
            self.assertIsNone(tx.one("SELECT 1 FROM scma_partner_stack WHERE state<>'kept'"))

    def test_sapo_tracking_appears_before_local_sync_or_handoff(self):
        first=self.queue()
        self.assertTrue(all(r['draft'] and 'shipmentPhase' not in r for r in first))
        self.c.record('601',service='spx_express')
        original=deepcopy(self.c.orders)
        for rows in (self.queue(),self.queue(customer=USER)):
            self.assertEqual(len(rows),5)
            self.assertTrue(all(r['shipmentPhase']=='packing' and r['tracking']==CODE and
                r['booked'] and r['trackingUrl'] and not r.get('draft') for r in rows))
            self.assertTrue(all(r['binding']!=self.c.pack and r['resumeIds']==self.c.ids for r in rows))
        self.assertFalse(any('resumeIds' in r for r in self.queue(who=OWNER)))
        self.assertEqual(self.c.orders,original)
        self.assert_open()
        self.assertFalse(self.c.posts)
        self.assertEqual(self.act('preview',ids=self.c.ids,binding=rows[0]['binding'])['tracking'],CODE)
        with self.assertRaises(Stop):
            self.act('release',confirm='release',**self.draft)
        with self.assertRaisesRegex(Stop,'spx_pending'):
            self.act('directSPX',action='register',confirm='register',tracking='SPXANOTHER',**self.draft)
        self.assertFalse(self.c.posts)

    def test_prior_pack_handoff_outranks_draft_only_for_matching_buyer(self):
        self.c.record('601')
        with self.c.db.tx() as tx:
            tx.do('''INSERT INTO scma_pack(id,actor,customer,selection,anchor,signature,started,
                  expires,tracking,sent) VALUES('previous','99','333','[]','101','proof',?,?,?,?)''',
                  self.c.db.now()-90,self.c.db.now()+90,CODE,self.c.db.now()-10)
        self.assertEqual({r['shipmentPhase'] for r in self.queue()},{'packing'})
        with self.c.db.tx() as tx:
            tx.do("UPDATE scma_pack SET customer=? WHERE id='previous'",USER)
        self.assertEqual({r['shipmentPhase'] for r in self.queue()},{'transit'})
        self.assert_open()

    def test_carrier_pickup_outranks_unclosed_reservation_without_sending_it(self):
        for field,status,phase in [('shipment_status','picked_up','transit'),
                                   ('delivery_status','in_transit','transit'),
                                   ('status','out_for_delivery','transit'),
                                   ('shipment_status','delivered','delivered'),
                                   ('delivery_status','return_to_sender','returning'),
                                   ('delivery_status','returned','returned'),
                                   ('shipment_status','cancelled','cancelled')]:
            with self.subTest(field=field,status=status):
                self.c.record('601',service='spx_express',**{field:status})
                rows=self.queue()
                self.assertEqual({r['shipmentPhase'] for r in rows},{phase})
                self.assertTrue(all(r['booked'] and r['state']!='sent' for r in rows))
                self.assert_open()
        self.assertFalse(self.c.posts)

    def test_register_then_confirm_spx_handoff_one_combined_parcel(self):
        self.act('directSPX',action='register',confirm='register',tracking=CODE,**self.draft)
        rows=self.queue()
        self.assertTrue(all(r['booked'] and r['shipmentPhase']=='packing' for r in rows))
        self.assert_open()
        posts=deepcopy(self.c.posts)
        self.assertTrue(self.c.case.send(self.draft,ids=self.c.ids,tracking=CODE)['saved'])
        for rows in (self.queue(),self.queue(customer=USER)):
            self.assertEqual(len(rows),5)
            self.assertTrue(all(r['state']=='sent' and r['shipmentPhase']=='transit' and
                                'deliveryStage' not in r and 'resumeIds' not in r for r in rows))
        self.c.record('601',service='spx_express',shipment_status='delivered')
        self.assertTrue(all(r['shipmentPhase']==r['deliveryStage']=='delivered' for r in self.queue()))
        with self.assertRaises(Stop):self.act('preview',ids=self.c.ids)
        self.assertEqual(self.c.posts,posts)

    def test_fulfilled_alone_stays_locked_and_is_not_handoff(self):
        self.release()
        self.c.record('601',service='manual')
        self.c.record('501',service='manual')
        rows=self.queue()
        self.assertEqual(len(rows),5)
        self.assertTrue(all(r['shipmentPhase']=='packing' and r['state']=='sent' and
                        'resumeIds' not in r and not r.get('canPack') for r in rows))
        with self.assertRaises(Stop):self.act('preview',ids=self.c.ids)
        with self.c.db.tx() as tx:
            tx.do("INSERT INTO scma_outbound VALUES('601','99',?,?)",self.c.db.now(),CODE)
        self.assertTrue(all(r['shipmentPhase']=='transit' for r in self.queue()))
        self.assertFalse(self.c.posts)

    def test_ambiguous_or_foreign_evidence_never_promotes_a_label(self):
        self.c.record('601',order_id=999,shipment_status='delivered')
        self.assertTrue(all('shipmentPhase' not in r for r in self.queue()))
        rows=[dict(customer=USER,state='sent',tracking=CODE),
              dict(customer='333',state='sent',tracking=CODE),
              dict(customer=USER,state='sent',tracking='SPXOTHER'),
              dict(customer=USER,state='sent',tracking='')]
        signals=[dict(customer_id=USER,_tracking=CODE,_stage='transit'),
                 dict(customer_id=USER,_tracking=CODE,_stage='returned'),
                 dict(customer_id='333',_tracking=CODE,_stage='delivered',test=True)]
        with self.c.db.tx() as tx:scm_shipping._milestones(tx,rows,signals)
        self.assertEqual([r.get('shipmentPhase') for r in rows],['review','packing','packing',None])
        self.assert_open()
