"""Private, two-sided imports against the in-memory Sapo test double only."""
import base64
import hashlib
import json
import re
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import urlsplit

from scm_desk import SERVICE
from scm_identity import Stop
from scm_partner_catalog import transfer_photo
import test_scm_single_import as imports


class ManualImages(TestCase):
    def setUp(self):
        case = imports.ImportTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.apply()
        self.f, self.api, self.db = case.f, case.api, case.db
        self.keys = [hashlib.sha256(base64.b64decode(raw)).hexdigest()
                     for raw in case.cmd['items'][0]['photos']]
        d = case.pending()[0]
        self.f.call('saveDraftPrices', rows=[dict(id=d['id'], version=d['version'],
                                                  price=112000, allowOffers=False)])
        self.args = dict(id=d['id'], version=d['version'] + 1)

    def show(self):
        return self.f.call('showDraft', **self.args)

    def test_retry_rejected_attachment_reuses_product_and_preserves_order(self):
        with patch('scm_partner_catalog._publish_images', side_effect=Stop('image_pending')):
            with self.assertRaises(Stop):
                self.show()
        with self.db.tx() as tx:
            tx.do("UPDATE scma_partner_product SET pending='rejected-image-1' WHERE stage='uploading'")
        self.assertEqual(self.f.publication()['pending'], 'rejected-image-1')
        self.assertIsNone(self.api.products[0]['published_on'])
        post = self.api.request
        served = []

        def fetch(method, url, json):
            if 'image' in json:
                ticket, filename = urlsplit(json['image']['src']).path.split('/')[-2:]
                key = filename.removesuffix('.jpg')
                served.append((ticket, key, transfer_photo(ticket, key)))
            return post(method, url, json)

        with patch.object(self.api, 'request', side_effect=fetch):
            self.assertEqual(self.show(), dict(saved=True, published=True, id='70'))
        self.assertEqual([hashlib.sha256(raw).hexdigest() for _, _, raw in served], self.keys)
        for ticket, key, _ in served:
            self.assertIsNone(transfer_photo(ticket, key))

        self.assertEqual(self.show()['id'], '70')
        self.assertEqual([p for _, p, _ in self.api.writes],
                         ['products.json', 'products/70/images.json', 'products/70/images.json',
                          'collects.json', 'products/70.json'])
        self.assertEqual(self.api.products[0]['variants'][0]['price'], 112000)
        for image, key in zip(self.f.uploads(), self.keys, strict=True):
            self.assertEqual(set(image), {'src'})
            self.assertRegex(image['src'].split('?')[0],
                             '^' + re.escape(SERVICE) + '/import-photo/[0-9a-f]{64}/' + key + r'\.jpg$')
        self.assertEqual([urlsplit(i['src']).path.rsplit('/', 1)[1] for i in self.api.images],
                         [key + '.jpg' for key in self.keys])
        self.assertEqual(json.loads(self.f.publication()['receipts']), {'1': '72', '2': '73'})

    def test_uncertain_upload_never_resends_or_falls_back_to_attachment(self):
        self.api.reject = [503]
        for _ in range(2):
            with self.assertRaisesRegex(Stop, 'image_pending'):
                self.show()
        self.assertEqual([set(img) for img in self.f.uploads()], [{'src'}])
        self.assertFalse(self.api.products[0]['published_on'])
        ticket = urlsplit(self.f.uploads()[0]['src']).path.split('/')[-2]
        self.assertIsNone(transfer_photo(ticket, self.keys[0]))

    def test_lost_receipt_reconciles_only_matching_front_on_same_product(self):
        self.api.timeout = 'products/70/images.json'
        with self.assertRaisesRegex(Stop, 'image_pending'):
            self.show()
        front = self.api.images[0]
        for change in (dict(product_id=71), dict(position=2), dict(id=None),
                       dict(src='https://cdn.test/' + self.keys[1] + '.jpg')):
            with patch.dict(front, change), self.assertRaisesRegex(Stop, 'catalog_image'):
                self.show()
        self.assertEqual(len(self.f.uploads()), 1)
        self.assertFalse(self.api.products[0]['published_on'])
        self.assertTrue(self.show()['published'])
        self.assertEqual(len(self.f.uploads()), 2)
        self.assertEqual(json.loads(self.f.publication()['receipts']), {'1': '72', '2': '73'})

    def test_readback_must_match_receipt_before_uploading_back(self):
        read = self.api.read

        def mismatched(c, path, **kwargs):
            result = read(c, path, **kwargs)
            if result.get('images'):
                result['images'][0]['id'] = 999
            return result

        with patch.object(self.api, 'read', side_effect=mismatched), self.assertRaisesRegex(Stop, 'catalog_image'):
            self.show()
        self.assertEqual(len(self.f.uploads()), 1)
        self.assertIsNone(self.api.products[0]['published_on'])
        self.assertTrue(self.show()['published'])
        self.assertEqual([(i['id'], i['position']) for i in self.api.images], [(72, 1), (73, 2)])

    def test_only_inflight_side_can_be_read_and_urls_expire(self):
        from mcp.server.fastmcp import FastMCP
        from starlette.testclient import TestClient
        from scm_desk import install
        from test_scm_partner import KEY
        srv=FastMCP('test',host='0.0.0.0',stateless_http=True,json_response=True)
        install(srv,KEY,self.f.engine,self.f.engine.info)
        post=self.api.request
        seen=[]
        with TestClient(srv.streamable_http_app()) as client:
            def receive(method,url,json):
                if 'image' in json:
                    path=urlsplit(json['image']['src']).path
                    idx=len(seen)
                    key=self.keys[idx]
                    self.assertEqual(client.head(path).status_code,200)
                    r=client.get(path)
                    self.assertEqual(r.status_code,200)
                    self.assertIn('no-store',r.headers['cache-control'])
                    self.assertEqual(hashlib.sha256(r.content).hexdigest(),key)
                    self.assertEqual(client.get(path.replace(key,self.keys[1-idx])).status_code,404)
                    for old in seen:self.assertEqual(client.get(old).status_code,404)
                    seen.append(path)
                return post(method,url,json)
            with patch.object(self.api,'request',side_effect=receive):
                self.assertTrue(self.show()['published'])
            self.assertEqual(len(seen),2)
            for old in seen:self.assertEqual(client.get(old).status_code,404)
