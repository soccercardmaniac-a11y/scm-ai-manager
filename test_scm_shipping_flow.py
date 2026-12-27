"""Packing desk lifecycle. Uses temporary fixtures and a local, fake Sapo."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch
import json

from scm_identity import Stop
import test_scm_sapo_ship_sync as fixture
from test_scm_shipping import OWNER, USER
from scm_shipping_orders import PAGE

CODE=fixture.CODE


class PackingDesk(TestCase):
    def setUp(self):
        c=self.c=fixture.Sync()
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.act=c.case.act
        self.draft=dict(binding=c.pack,ids=self.c.ids)

    def progress(self):
        return self.act('progress',binding=self.c.pack)

    def history(self):
        return self.act('queue',customer=USER)['rows']

    def handoff(self):
        return self.act('send',confirm='send',tracking=CODE,carrier='SPX Express',
                        syncSapo=True,**self.draft)

    def test_preview_is_resumable_only_by_packer_and_cannot_silently_recreate(self):
        self.assertFalse(self.progress()['sent'])
        rows=self.history()
        self.assertEqual(len(rows),5)
        self.assertTrue(all(r['draft'] and r['resumeIds']==self.c.ids for r in rows))
        self.assertFalse(any('resumeIds' in r for r in self.act(who=OWNER,customer=USER)['rows']))
        alias=rows[0]['binding']
        self.assertNotEqual(alias,self.c.pack)
        with self.assertRaises(Stop):self.act('progress',binding=alias)
        with self.assertRaises(Stop):self.act('release',confirm='release',binding=alias,ids=self.c.ids)
        slip=self.act('preview',binding=alias,ids=self.c.ids)
        self.assertEqual(slip['resumeToken'],alias)
        self.assertEqual(slip['binding'],self.c.pack)
        self.assertEqual(slip['lineOrders'],['#601']+['#501']*4)
        self.assertEqual(len(slip['lineOrders']),len(slip['lines']))
        self.act('release',confirm='release',**self.draft)
        with self.assertRaisesRegex(Stop,'expired'):self.act('preview',**self.draft)
        self.assertFalse(any('draft' in r for r in self.history()))
        self.assertEqual(self.c.posts,[])

    def test_manual_spx_handoff_copies_once_per_receipt_not_per_lot(self):
        result=self.handoff()
        self.assertEqual(result['sync']['synced'],2)
        self.assertEqual(self.handoff(),result)
        self.assertEqual(self.progress()['sync']['total'],2)
        self.assertTrue(self.progress()['sent'])
        self.assertEqual(self.c.f.signed(USER,'myStack')['parcels'],
                         [dict(orders=['#501','#601'],sent=True,tracking=CODE)])
        self.assertEqual(sorted(o for o,_ in self.c.posts),['501','601'])

    def test_anchor_is_not_rebooked_and_manual_fulfillment_does_not_imply_delivery(self):
        self.c.record('601',service='spx_express')
        self.assertEqual(self.handoff()['sync']['synced'],2)
        self.assertEqual([o for o,_ in self.c.posts],['501'])
        rows=self.history()
        self.assertTrue(all(r['state']=='sent' and 'deliveryStage' not in r for r in rows))
        for evidence,expected in [('in_transit','transit'),('delivered','delivered'),('returned','returned')]:
            self.c.record('601',service='spx_express',shipment_status=evidence)
            rows=self.history()
            self.assertEqual(len(rows),5)
            self.assertTrue(all(r['deliveryStage']==expected and r['trackingUrl'] for r in rows))
        self.assertEqual(len(self.c.posts),1)

    def test_booked_is_not_handed_over_and_can_resume(self):
        self.c.record('601',service='spx_express')
        self.act('syncSapo',confirm='syncSapo',binding=self.c.pack,tracking=CODE)
        self.assertEqual(self.progress()['tracking'],CODE)
        self.assertFalse(self.progress()['sent'])
        rows=self.history()
        self.assertEqual(len(rows),5)
        self.assertTrue(all(r['booked'] and r['resumeIds']==self.c.ids and r['state']!='sent' for r in rows))
        self.assertEqual(self.act('preview',**self.draft)['tracking'],CODE)
        self.assertTrue(self.handoff()['saved'])
        self.assertEqual(self.progress()['sync']['synced'],2)
        self.assertEqual(len(self.c.posts),1)

    def test_return_and_line_mismatch_prevent_copy_and_handoff(self):
        for change in [dict(shipment_status='returned'),dict(shipment_status='canceled'),
                       dict(line_items=[dict(self.c.orders['601']['line_items'][0],line_item_id=3333)])]:
            self.c.record('601',service='spx_express',**change)
            with self.assertRaises(Stop):self.handoff()
            self.assertFalse(self.progress()['sent'])
        self.assertEqual(self.c.posts,[])

    def test_prior_client_does_not_opt_in_to_external_writes(self):
        result=self.c.case.send(self.draft,ids=self.c.ids,tracking=CODE)
        self.assertTrue(result['saved'])
        self.assertNotIn('sync',result)
        self.assertEqual(self.c.posts,[])

    def test_all_pages_for_one_buyer_redacted_and_limited_on_unreliable_feed(self):
        original=self.c.api.read
        orders=[dict(deepcopy(self.c.orders['601']),id=i,name='#'+str(i)) for i in range(1000,1000+PAGE)]
        orders.append(dict(deepcopy(self.c.orders['601']),customer=dict(id=9999,first_name='DO NOT SHARE')))
        orders.append(self.c.orders['601'])
        orders[0]['note']='PRIVATE NOTE'
        def read(c,url,**params):
            if url!='orders.json':return original(c,url,**params)
            self.assertEqual(params['customer_id'],USER)
            n=(params['page']-1)*PAGE
            return dict(orders=deepcopy(orders[n:n+PAGE]))
        with patch.object(self.c.api,'read',side_effect=read):
            q=self.act(customer=USER)
            self.assertFalse(q['limited'])
            self.assertEqual(len(q['rows']),PAGE+5)
            self.assertEqual({r['customer'] for r in q['rows']},{USER})
            self.assertNotRegex(json.dumps(q),'0905111345|address|phone|email|PRIVATE NOTE|DO NOT SHARE')
            orders[:]=orders[:PAGE]*2
            self.assertTrue(self.act(customer=USER)['limited'])
        with self.assertRaises(Stop):self.act(customer='00001')
        self.assertEqual(self.c.posts,[])
