"""Rollout boundary between automatic bundles and opt-in Keep Stack."""
import json
from unittest import TestCase
from unittest.mock import patch

import scm_shipping as shipping
from scm_identity import Stop
import test_scm_sapo_ship_sync as fixture


class ExistingPackingSlip(TestCase):
    def setUp(self):
        # Simulate an older slip with one explicit receipt and four automatically
        # reserved lots. The server used to sign the lot keys but no h501 key.
        signature = shipping._signature
        def old_signature(secret, data):
            proof = list(data)
            proof[2] = [item for item in proof[2] if item != 'h501']
            return signature(secret, proof)

        self.c = fixture.Sync()
        self.addCleanup(self.c.doCleanups)
        with patch.object(shipping, '_signature', side_effect=old_signature):
            self.c.setUp()
        self.act = self.c.case.act
        self.ids = ['o601']
        self.pack = self.c.pack
        with self.c.db.tx() as tx:
            tx.do('UPDATE scma_pack SET selection=? WHERE id=?', json.dumps(self.ids), self.pack)
            tx.do("DELETE FROM scma_pack_item WHERE pack=? AND item='h501'", self.pack)

    def test_draft_cannot_inherit_automatic_extra_items(self):
        queue = self.act()
        self.assertTrue(queue['manualStack'])
        alias = next(row['binding'] for row in queue['rows'] if row['id']=='o601')
        for extra in ({}, {'binding':alias}, {'binding':self.pack}):
            with self.assertRaisesRegex(Stop, 'reselect_stack'):
                self.act('preview', ids=self.ids, **extra)
        with self.assertRaisesRegex(Stop, 'reselect_stack'):
            self.c.case.spx(dict(binding=self.pack))
        with self.assertRaisesRegex(Stop, 'reselect_stack'):
            self.act('send', ids=self.ids, binding=self.pack, confirm='send',
                     tracking=fixture.CODE, carrier='SPX Express', syncSapo=True)
        self.assertEqual(self.c.posts, [])
        self.act('release', ids=self.ids, binding=self.pack, confirm='release')
        preview = self.act('preview', ids=self.ids)
        self.assertEqual((preview['orders'],preview['includedStack']), (['#601'], []))

    def test_existing_carrier_label_remains_bound_to_original_lots(self):
        self.c.record('601',service='spx_express')
        with self.assertRaisesRegex(Stop, 'reselect_stack'):
            self.act('preview',ids=self.ids)
        preview = self.act('preview',ids=self.ids,binding=self.pack)
        self.assertEqual(preview['orders'], ['#601','#501'])
        self.assertEqual(preview['tracking'],fixture.CODE)
        self.assertFalse(self.c.posts)
        sent = self.act('send',ids=self.ids,confirm='send',tracking=fixture.CODE,
                        carrier='SPX Express',syncSapo=True,binding=self.pack)
        self.assertTrue(sent['saved'])
        self.assertEqual([oid for oid,_ in self.c.posts],['501'])
