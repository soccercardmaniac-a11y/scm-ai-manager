"""Owner-only purchasing checklist, using a temporary ledger and a fake Sapo feed."""
from copy import deepcopy
import os
import unittest
from unittest.mock import patch

from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient

import scm_desk
import scm_identity
import test_scm_desk as desk
from scm_identity import HOST, Stop
from scm_ledger import Ledger
from test_scm_ledger import GATE, V, iso
from test_scm_partner_orders import OrderFeed


def card(n, sku, quantity=1):
    return dict(id=100+n, product_id=200+n, variant_id=300+n, sku=sku,
                title='Thẻ mẫu '+str(n), price=50000, quantity=quantity,
                fulfillment_status=None, requires_shipping=True, gift_card=False)


class CardOrders(unittest.TestCase):
    def setUp(self):
        desk.Desk.setUp(self)
        self.db.live = self.db.bid_mode = True
        self.enterContext(patch.dict(scm_identity._rates, clear=True))
        self.line = card(1, 'SCM-M4-0001')
        self.order = dict(id=901, name='#2001', currency='VND', source_name='web',
                          created_on=iso(self.t-50), paid_on=iso(self.t-5),
                          financial_status='paid', total_price=50000, total_discounts=0,
                          test=False, closed_on=None, cancelled_on=None, refunds=[],
                          fulfillment_status=None, line_items=[self.line],
                          shipping_lines=[dict(title='Keep Stack tại SCM', price=0)],
                          customer=dict(id=777, email='private@example.invalid'),
                          shipping_address=dict(address1='PRIVATE ADDRESS'),
                          note='PRIVATE NOTE')
        self.feed = self.engine.provider = OrderFeed([self.order])

    def call(self, **args):
        return scm_desk.handle(desk.KEY, self.engine, self.info, dict(args, proof=desk.proof()))

    def rows(self):
        return self.call(op='cardOrders', page=1)['items']

    @staticmethod
    def change(row, value=True):
        return dict(op='setCardOrdered', oid=row['oid'], token=row['token'],
                    rev=row['rev'], ordered=value)

    def test_private_http_list_and_write(self):
        server = FastMCP('test', host='0.0.0.0', stateless_http=True, json_response=True)
        scm_desk.install(server, desk.KEY, self.engine, self.info)
        self.enterContext(patch.dict(os.environ, SCM_SHIPPING_MEMBER='778',
                                     SCM_SHIPPING_EMAIL='staff@example.invalid'))
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,active) VALUES('779',1)")
        with TestClient(server.streamable_http_app(), headers={'origin': HOST}) as client:
            script = client.get('/scm/auction/desk.js')
            self.assertIn('/account?muc=the-order', script.text)
            self.assertNotRegex(script.text, r'/dau-gia\?quan-tri=1&(?:amp;)?muc=the-order')
            self.assertIn("import('./card-orders.js?v=1')", script.text)
            module = client.get('/scm/auction/card-orders.js?v=1')
            self.assertEqual(module.status_code, 200)
            self.assertIn('no-store', module.headers['cache-control'])
            self.assertIn('export async function mountCardOrders', module.text)
            self.assertNotIn('/dau-gia?quan-tri=1', module.text)
            self.assertNotIn(self.line['sku'], module.text)
            query = dict(op='cardOrders', page=1)
            result = client.post(desk.URL, json=dict(query, proof=desk.proof()))
            self.assertEqual(result.status_code, 200)
            self.assertIn('no-store', result.headers['cache-control'])
            self.assertNotRegex(result.text, r'(?i)private|customer|shipping_address')
            item, = result.json()['items']
            original_reads = (len(self.feed.calls), len(self.feed.scans))
            for action in (query, self.change(item)):
                self.assertEqual(client.post(desk.URL, json=action).status_code, 401)
                for user in ('777', '778', '779'):
                    forged = dict(action, proof=desk.proof(user))
                    if user == '777':
                        forged.update(manager=True, cid=desk.OWNER)
                    denied = client.post(desk.URL, json=forged)
                    self.assertEqual(denied.status_code, 403)
                    self.assertNotIn(item['token'], denied.text)
            self.assertEqual((len(self.feed.calls), len(self.feed.scans)), original_reads)
            saved = client.post(desk.URL, json=dict(self.change(item), proof=desk.proof()))
            self.assertEqual(saved.status_code, 200)
            self.assertTrue(saved.json()['ordered'])
            self.assertIn('no-store', saved.headers['cache-control'])
            self.assertNotRegex(saved.text, r'(?i)private|customer|shipping_address')
            self.assertNotIn(item['sku'], str(self.db.snapshot('777')))

    def test_only_web_preorder_card_lines_in_mixed_baskets(self):
        self.order['line_items'] += [
            card(2, 'SCM-R7-0002', 2), card(3, 'SCM-M4-1234-BOX'),
            card(4, 'SCM-WIN-1234'), card(5, 'SCM-TL35-CLEAR'), card(6, 'SCM-SP-1'),
            dict(card(7, 'SCM-M4-0007'), requires_shipping=False),
            dict(card(8, 'SCM-M4-0008'), gift_card=True)]
        self.order['total_price'] = 450000
        self.feed.orders.extend([dict(self.order, id=902, source_name='pos'),
                                 dict(self.order, id=903, test=True)])
        result = self.call(op='cardOrders', page=1)
        self.assertFalse(result['more'])
        self.assertCountEqual([(r['oid'], r['number'], r['sku'], r['quantity'], r['state'])
                               for r in result['items']],
                              [('901', '#2001', 'SCM-M4-0001', 1, 'paid'),
                               ('901', '#2001', 'SCM-R7-0002', 2, 'paid')])

    def test_older_card_after_a_full_page_of_unrelated_orders(self):
        self.feed.orders[:0] = [dict(self.order, id=2000+i, line_items=[card(i, 'BOX')])
                                for i in range(100)]
        first = self.call(op='cardOrders', page=1)
        self.assertEqual(first['items'], [])
        self.assertTrue(first['more'])
        second = self.call(op='cardOrders', page=2)
        self.assertFalse(second['more'])
        self.assertEqual([r['oid'] for r in second['items']], ['901'])

    def test_empty_projection_does_not_hide_web_lines(self):
        with patch.object(self.feed, '_find_orders', return_value=[dict(self.order, line_items=[])]):
            row, = self.rows()
            self.assertEqual(row['sku'], self.line['sku'])
        self.line.pop('quantity')
        self.assertEqual(self.rows()[0]['state'], 'review')

    def test_replaced_checked_line_is_not_another_purchase(self):
        row, = self.rows()
        self.call(**self.change(row))
        self.line['id'] += 1
        changed, = self.rows()
        self.assertEqual(changed['state'], 'review')
        with self.assertRaises(Stop):
            self.call(**self.change(changed))

    def test_partner_inventory_is_excluded_even_if_the_sku_looks_right(self):
        row, = self.rows()
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_partner(cid,active) VALUES('779',0)")
            tx.do("""INSERT INTO scma_partner_product
                  (cid,opkey,digest,token,pid,name,price,created,stage,variants)
                  VALUES(?,?,?,?,?,?,?,?,?,?)""", '779', 'a', 'abc', 'def', '201', 'Thẻ mẫu',
                  50000, self.t-120, 'published', '{"301":"SCM-M4-0001"}')
        self.assertEqual(self.rows(), [])
        with self.assertRaises(Stop):
            self.call(**self.change(row))

    def test_toggle_is_per_line_durable_and_has_no_sapo_side_effects(self):
        self.feed.orders.append(dict(self.order, id=902, name='#2002',
                                     line_items=[dict(self.line, id=103)]))
        self.order['line_items'].append(card(2, 'SCM-R7-0002'))
        self.order['total_price'] = 100000
        original = deepcopy(self.feed.orders)
        def target(rows):
            return next(r for r in rows if r['oid'] == '901' and r['sku'] == self.line['sku'])

        row = target(self.rows())
        self.assertEqual((row['rev'], row['ordered'], row['orderedAt']), (0, False, None))
        mark = self.change(row)
        saved = self.call(**mark)
        self.assertTrue(saved['ordered'])
        self.assertGreater(saved['rev'], 0)
        self.assertGreater(saved['orderedAt'], 0)
        # Retrying a request after a dropped response must never flip the bit.
        try:
            retry = self.call(**mark)
        except Stop:
            pass  # Stale revision rejected.
        else:
            self.assertEqual(retry, saved)
        self.order['line_items'].reverse()
        self.engine.db = Ledger(self.db.path, GATE, V, False, lambda: self.t)
        self.engine.db.live = self.engine.db.bid_mode = True
        rows = self.rows()
        checked = target(rows)
        self.assertEqual(len(rows), 3)
        self.assertEqual([r for r in rows if r['ordered']], [checked])
        self.assertEqual(checked['orderedAt'], saved['orderedAt'])
        self.assertEqual(checked['rev'], saved['rev'])
        self.t += 10
        undone = self.call(**self.change(checked, False))
        self.assertFalse(undone['ordered'])
        self.assertIsNone(undone['orderedAt'])
        self.assertGreater(undone['rev'], checked['rev'])
        with self.assertRaises(Stop):
            self.call(**mark)
        self.assertFalse(any(r['ordered'] for r in self.rows()))
        self.order['line_items'].reverse()
        self.assertEqual(self.feed.orders, original)

    def test_active_receipt_is_rechecked_for_every_write(self):
        item, = self.rows()
        for delta in (dict(financial_status='pending', paid_on=None),
                      dict(cancelled_on=iso(self.t)), dict(refunds=[dict(id=11)]),
                      dict(financial_status='refunded'), dict(fulfillment_status='fulfilled'),
                      dict(closed_on=iso(self.t)), dict(test=True), dict(source_name='pos')):
            with self.subTest(delta=delta), patch.dict(self.order, delta):
                with self.assertRaises(Stop):
                    self.call(**self.change(item))
        for delta in (dict(sku='SCM-R7-0999'), dict(quantity=2), dict(variant_id=888),
                      dict(fulfillment_status='fulfilled'), dict(fulfilled_quantity=1)):
            with self.subTest(delta=delta), patch.dict(self.line, delta):
                with self.assertRaises(Stop):
                    self.call(**self.change(item))
        self.assertFalse(self.rows()[0]['ordered'])

    def test_unpaid_and_cancelled_are_visible_but_locked(self):
        for expected, delta in [('pending', dict(financial_status='pending', paid_on=None)),
                                ('cancelled', dict(cancelled_on=iso(self.t))),
                                ('closed', dict(fulfillment_status='fulfilled'))]:
            with self.subTest(state=expected), patch.dict(self.order, delta):
                row, = self.rows()
                self.assertEqual(row['state'], expected)
                with self.assertRaises(Stop):
                    self.call(**self.change(row))

    def test_invalid_inputs_cannot_set_the_flag(self):
        row, = self.rows()
        for delta in (dict(ordered='false'), dict(ordered=1), dict(rev=False),
                      dict(token=''), dict(oid='../../'), dict(state='paid')):
            with self.subTest(delta=delta), self.assertRaises(Stop):
                self.call(**dict(self.change(row), **delta))
        self.assertFalse(self.rows()[0]['ordered'])
