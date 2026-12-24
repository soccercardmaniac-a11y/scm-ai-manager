"""Synthetic sales only. No Sapo requests or real offers."""
import unittest
from unittest.mock import patch

from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient

import scm_featured as feed
import test_scm_sale_desk
import test_scm_nonpayment
from test_scm_desk import T, cmd

URL = '/scm/auction/featured.json'


def client(engine):
    srv = FastMCP('test', host='0.0.0.0', stateless_http=True, json_response=True)
    feed.install(srv, engine)
    return TestClient(srv.streamable_http_app())


class Featured(unittest.TestCase):
    fixture = test_scm_sale_desk.SaleDesk
    setUp = fixture.setUp
    tearDown = fixture.tearDown
    write = fixture.write
    start = fixture.start
    bid = fixture.bid

    def test_cardshow_assets_are_small_metadata_free_and_allowlisted(self):
        root = '/scm/auction/show/'
        with client(None) as c:
            self.assertEqual(len(feed.CARD_SHOW),10)
            self.assertTrue({'cardshow73-box-360.webp','cardshow73-box-472.webp',
                             'cardshow73-single-360.webp','cardshow73-single-720.webp'} <= feed.CARD_SHOW)
            self.assertEqual(c.get(root+'cardshow73-box-720.webp').status_code,404)
            self.assertTrue({'cardshow59-box-360.webp','cardshow59-box-720.webp'} <= feed.CARD_SHOW)
            for name in feed.CARD_SHOW:
                r = c.get(root + name)
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.headers['content-type'],'image/webp')
                self.assertIn('immutable',r.headers['cache-control'])
                self.assertLessEqual(len(r.content),105*1024)
                self.assertEqual(r.content[:4],b'RIFF')
                self.assertEqual(r.content[8:12],b'WEBP')
                self.assertNotIn(b'EXIF',r.content)
                self.assertNotIn(b'XMP ',r.content)
                self.assertEqual(c.head(root+name).content,b'')
            for name in ['release.json','p06.HEIC','home.bwt','cardshow58-box-721.webp','cardshow59-box-721.webp','cardshow59-single-720.webp']:
                self.assertEqual(c.get(root+name).status_code,404)

    def test_static_spotlight_is_only_the_approved_front_without_a_live_auction(self):
        url = '/scm/auction/spotlight.jpg'
        expected = (feed.scm_desk.ROOT / 'auction' / 'mn15-front.jpg').read_bytes()
        with client(None) as c:
            r = c.get(url + '?file=mn15-back.jpg')
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.content, expected)
            self.assertEqual(r.headers['content-type'], 'image/jpeg')
            self.assertEqual(r.headers['cache-control'], 'public, max-age=86400')
            self.assertEqual(r.headers['x-content-type-options'], 'nosniff')
            head = c.head(url)
            self.assertEqual(head.status_code, 200)
            self.assertFalse(head.content)
            self.assertEqual(int(head.headers['content-length']), len(expected))
            self.assertEqual(c.get(url + '/mn15-back.jpg').status_code, 404)

    def test_sale_price_privacy_origin_and_single_read_per_second(self):
        self.fields.update(opening=0, title='Kevin De Bruyne', category='single')
        lot = self.start()
        with client(self.engine) as c, patch.object(feed, 'read_lots', wraps=feed.read_lots) as read:
            self.assertEqual(c.get(URL, headers={'origin': 'https://example.com'}).status_code, 403)
            self.assertEqual(c.post(URL).status_code, 405)
            r = c.get(URL, headers={'origin': feed.HOST})
            self.assertEqual(r.headers['access-control-allow-origin'], feed.HOST)
            self.assertEqual(r.headers['cache-control'], 'no-store')
            self.assertEqual(r.json(), dict(now=self.t, lots=[dict(
                title=self.fields['title'], category='single', image=feed.scm_desk.SERVICE+'/share/10001.jpg',
                shareCode=10001, price=0, bids=0, end=self.fields['stop'])]))
            self.assertEqual(c.get(URL).json(), r.json())
            self.assertEqual(read.call_count, 1)
            self.bid(lot)
            self.t += 1
            current = c.get(URL).json()['lots'][0]
            self.assertEqual(current, dict(r.json()['lots'][0], bids=1, price=1000))
            self.assertEqual(read.call_count, 2)
            self.db.live = False
            self.assertEqual(c.get(URL).json()['lots'], [])

    def test_open_window_only_never_advances_or_copies_other_categories(self):
        for kind, stop in [('box', 159), ('pack', 90), ('supplies', 159), ('other', 90)]:
            lot = self.write('save', **dict(self.fields, category=kind, stop=T+stop))
            self.write('publishSale', id=lot, rev=1)
        hidden = self.write('save', **self.fields)
        self.write('preview', id=hidden, rev=1)
        self.write('save', **self.fields)
        with client(self.engine) as c:
            self.assertEqual(c.get(URL).json()['lots'], [])
            self.t = T+10
            self.assertEqual([x['category'] for x in c.get(URL).json()['lots']], ['pack', 'box', 'supplies'])
            self.t = T+90
            self.assertEqual([x['category'] for x in c.get(URL).json()['lots']], ['box', 'supplies'])
            self.t = T+159
            self.assertEqual(c.get(URL).json()['lots'], [])
        with self.db.tx() as tx:
            self.assertEqual(tx.one("SELECT COUNT(*) n FROM scma_sale WHERE status='open'")['n'], 4)

    def test_follows_inferred_category_and_cancellation(self):
        lot = self.start()
        self.assertEqual(feed.read_lots(self.db, self.t)[0]['category'], 'single')
        self.write('cancel', id=lot, bids=0, participants=0)
        self.assertEqual(feed.read_lots(self.db, self.t), [])


class Relisted(unittest.TestCase):
    fixture = test_scm_nonpayment.Nonpayment
    setUp = fixture.setUp
    tearDown = fixture.tearDown
    start = fixture.start
    call = fixture.call
    won = fixture.won
    action = fixture.action
    execute = fixture.execute
    prepared = fixture.prepared
    item = fixture.item

    def test_relisted_item_disappears_during_payment_dispute(self):
        self.t = self.deadline
        draft = self.prepared()
        self.execute(cmd('publishNow', id=draft, rev=2))
        self.assertEqual(len(feed.read_lots(self.db, self.t)), 1)
        with patch('scm_nonpayment.conflict', return_value=True) as check:
            self.assertEqual(feed.read_lots(self.db, self.t), [])
            self.assertEqual(check.call_args.args[1], draft)
