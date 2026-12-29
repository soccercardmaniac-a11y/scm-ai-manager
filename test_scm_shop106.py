import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import scm_shop106 as s


class ShopTest(unittest.TestCase):
    def setUp(self):
        self.data = {s.HEAD:s.menu_target(), s.TILE:s.templates()[1][s.TILE]}
        self.original = self.data.copy()
        self.writes = []
        self.manifest = dict(expires=int(time.time())+600, targets=s.hashes(s.targets()))
        self.report = {}

    def put(self, url, json):
        self.assertEqual(url, s.BASE+f'themes/{s.THEME}/assets.json')
        change = json['asset']
        k = change['key']
        self.writes.append(k)
        self.data[k] = change['value']
        return SimpleNamespace(status_code=200)

    def api(self, client, method, path):
        self.assertEqual((method,path),('GET','themes.json'))
        return dict(themes=[dict(id=s.THEME,role='main')])

    def read(self, client, theme, k):
        self.assertEqual(theme,s.THEME)
        return self.data[k]

    def publish(self):
        s.publish(self,self.api,self.read,self.report,self.manifest)

    def test_layout(self):
        head,tile = (s.targets()[key] for key in (s.HEAD,s.TILE))
        self.assertTrue(head.startswith('<script>// Before'))
        self.assertIn(self.original[s.HEAD], head)
        self.assertIn('id="scm-menu89"', head)
        self.assertIn("sc_vendor == 'scm hobby store'", tile)
        self.assertIn(s.VENDOR,tile)
        self.assertIn('scm-stock-tile', tile)
        self.assertLess(tile.index('</a>'), tile.index('<form'))
        self.assertIn('name="variantId" value="{{ sq_variant.id }}"',tile)
        for guard in ["sc_kind == 'single'",'sq_v.available','sq_v.inventory_quantity > 0',
                      'product.variants.size == 1','scm-win-', 'scm-offer-','scm-auction-', 'sq_skip == false']:
            self.assertIn(guard,tile)

    @patch('scm_shop106.inspect_page',return_value=True)
    def test_only_two_assets_idempotent(self, _):
        self.publish()
        self.assertEqual(self.report['state'],'live_verified')
        self.assertEqual(self.writes,[s.HEAD,s.TILE])
        self.assertTrue(all(s.known(k,v) for k,v in self.data.items()))
        self.publish()
        self.assertEqual(self.report['changed'],0)
        self.assertEqual(self.writes,[s.HEAD,s.TILE])

    def test_external_edits_abort_before_any_write(self):
        self.data[s.TILE]+='external changes'
        with self.assertRaisesRegex(s.Stop,'conflict'):
            self.publish()
        self.assertFalse(self.writes)

    def test_release_guard(self):
        self.manifest['expires']=0
        with self.assertRaisesRegex(s.Stop,'expired'):
            self.publish()
        self.manifest['targets'][s.TILE]='other'
        with self.assertRaisesRegex(s.Stop,'manifest'):
            self.publish()
        self.assertFalse(self.writes)

    @patch('scm_shop106.inspect_page',side_effect=s.Stop('liquid'))
    def test_rollback(self, _):
        with self.assertRaisesRegex(s.Stop,'liquid'):
            self.publish()
        self.assertEqual(self.data,self.original)
        self.assertEqual(self.report['reverted'],[s.TILE,s.HEAD])

    def test_preserve_later_edit_on_rollback(self):
        def edit(report):
            self.data[s.TILE]='new content'
            raise s.Stop('liquid')
        with patch('scm_shop106.inspect_page',side_effect=edit), self.assertRaises(s.Stop):
            self.publish()
        self.assertEqual(self.data[s.TILE],'new content')
        self.assertEqual(self.data[s.HEAD],self.original[s.HEAD])
