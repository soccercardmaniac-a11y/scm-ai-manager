"""Offline Sapo and parcel notification tests. All identifiers are fixtures."""
from copy import deepcopy
from tempfile import TemporaryDirectory
from unittest import TestCase

import scm_notice_orders as notices
from scm_ledger import Ledger
from scm_shipping_orders import _project
from test_scm_ledger import GATE, T, iso
from test_scm_retail_timeout import Feed
import test_scm_stack_ship as shipping
import test_scm_retail_timeout as retail


class Notices(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.now = T
        self.db = Ledger(directory.name + '/ledger', GATE, clock=lambda: self.now)
        self.feed = Feed(self.db)
        self.order = self.feed.add(name='#1107', customer=dict(id='111', phone='PRIVATE'),
                                   payment_token='PRIVATE', note='PRIVATE')

    def read(self, cid='111', since=0):
        with self.db.tx() as tx:
            events = notices.collect(tx, cid, since)
        self.assertEqual(len(events), len(set(e['key'] for e in events)))
        self.assertNotIn('PRIVATE', str(events))
        return {e['key']: e for e in events}

    def update(self, **changes):
        self.now += 10
        self.order.update(changes, modified_on=iso(self.now))
        before = deepcopy(self.order)
        notices.observe(self.db, [self.order])
        self.assertEqual(before, self.order)
        return self.read()

    def test_new_paid_refund_and_cancelled(self):
        created = self.update()
        self.assertEqual(list(created), ['order:8001:created'])
        item = created['order:8001:created']
        self.assertEqual((item['at'], item['body'], item['target']), (T, 'Đơn #1107', '/account/orders'))
        self.assertEqual(self.read('222'), {})
        paid = self.update(financial_status='paid', paid_on=iso(T+15))
        self.assertEqual(paid['order:8001:paid']['at'], T+15)
        self.assertEqual(paid, self.update())
        partial = self.update(financial_status='partially_refunded')
        self.assertIn('order:8001:partial_refund', partial)
        final = self.update(cancelled_on=iso(self.now+8), financial_status='refunded', closed_on=iso(self.now+8))
        self.assertEqual(len(final), 5)
        self.assertIn('order:8001:cancelled', final)
        self.assertIn('order:8001:refunded', final)
        self.assertEqual(len(self.read(since=self.now-5)), 2)
        with self.db.tx() as tx:
            self.assertNotIn('PRIVATE', str(tx.rows('SELECT * FROM scma_notice_order')))
            self.assertNotIn('PRIVATE', str(tx.rows('SELECT * FROM scma_notice_step')))
        self.now += notices.WINDOW + 1
        notices.observe(self.db, [self.order])
        self.assertEqual(self.read(), {})

    def test_reassigned_or_ambiguous_order_is_withdrawn(self):
        for invalid in [dict(customer_id=222), dict(customer=None), dict(customer={'id': '222'})]:
            o = self.feed.add()
            notices.observe(self.db, [o])
            self.assertTrue(self.read())
            notices.observe(self.db, [dict(o, **invalid)])
            notices.observe(self.db, [o])
            self.assertEqual(self.read(), {})
            self.assertEqual(self.read('222'), {})

    def test_never_assign_by_name_contact_or_service_order(self):
        for invalid in [dict(customer={}), dict(customer_id=222), dict(customer=None), dict(source_name='pos'),
                        dict(test=True), dict(created_on='unknown'), dict(currency='EUR'),
                        dict(line_items=[dict(requires_shipping=False)]),
                        dict(line_items=[dict(sku='SCM-WIN-SHIP-ABCD')])]:
            notices.observe(self.db, [dict(self.order, **invalid)])
        self.assertEqual(self.read(), {})
        self.assertEqual(self.read('222'), {})
        self.assertEqual(self.read(True), {})
        self.update(name='<a>PRIVATE')
        self.assertIn('#8001', str(self.read()))

    def test_existing_retail_poll_records_every_step_without_extra_remote_calls(self):
        f = retail.RetailTimeout()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.db = f.db
        self.assertIn('order:8001:created', self.read())
        f.feed.add()
        f.feed.events.clear()
        f.tick(1)
        self.assertEqual(f.feed.events, ['orders.json'])
        self.assertIn('order:8002:created', self.read())
        f.now += 900
        f.tick(1)
        self.assertIn('order:8002:cancelled', self.read())
        self.assertEqual(len(f.feed.posts), 1)
        self.assertEqual(f.engine.info['notice_orders'], 'ready')

    def test_sparse_feed_cannot_create_or_erase_a_binding(self):
        first = self.update()
        notices.observe(self.db, [dict(self.order, customer={'email': 'PRIVATE'})])
        self.assertEqual(self.read(), first)

    def test_manual_fulfillment_is_not_delivery(self):
        label = dict(order_id=8001, status='success', tracking_number='SPX100100', tracking_url='PRIVATE')
        first = self.update(fulfillment_status='fulfilled', fulfillments=[label])
        self.assertEqual([e['title'] for e in first.values() if e['kind']=='shipping'], ['Đã có mã vận đơn'])
        notices.observe(self.db, [_project(self.order)])
        self.assertEqual(first, self.read())
        for status, stage in [('in_transit','transit'), ('out_for_delivery','last_mile'),
                              ('delivered','delivered'), ('returning','returning'), ('returned','returned')]:
            result = self.update(fulfillments=[dict(label, shipment_status=status)])
            self.assertIn('parcel:SPX100100:' + stage, result)
        self.assertEqual(self.read('222'), {})

    def test_sapo_delivering_is_one_last_mile_event(self):
        label = dict(status='success', order_id=8001, tracking_number='SPXVN00000000000C',
                     shipment_status='delivering', tracking_company='Chuẩn')
        events = self.update(fulfillment_status='fulfilled', fulfillments=[label])
        self.assertIn('parcel:SPXVN00000000000C:last_mile', events)
        notices.observe(self.db, [_project(self.order)])
        self.assertEqual(events, self.read())
        self.assertEqual(self.read('222'), {})

    def test_combined_orders_receive_one_carrier_notice_and_no_unrelated_code(self):
        label = dict(status='success', tracking_number='spx100100', shipment_status='delivered')
        invalid = [dict(label, tracking_number='WRONG1', order_id=8009),
                   dict(label, tracking_number='<img>PRIVATE')]
        self.update(fulfillments=[label, *invalid])
        second = self.feed.add(fulfillments=[label], shipping_lines=[dict(title='Keep Stack')],
                               financial_status='paid', paid_on=iso(self.now))
        notices.observe(self.db, [_project(second)])
        events = self.read()
        self.assertEqual(len([key for key in events if key.startswith('parcel:')]), 1)
        self.assertIn('#1107, #2002', events['parcel:SPX100100:delivered']['body'])
        self.assertNotIn('WRONG1', str(events))
        self.assertEqual(events['order:8002:stack']['target'], '/dau-gia?kho=1')
        self.update(fulfillments=[dict(label, status='cancelled')])
        self.assertIn('parcel:SPX100100:cancelled', self.read())

    def test_manual_handoff_matches_later_tracking_and_deduplicates(self):
        self.update(financial_status='paid', paid_on=iso(self.now))
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_outbound VALUES('8001','99',?,'SPX100100')", self.now)
            tx.do("""INSERT INTO scma_pack VALUES('demo','99','111','[]','8001','proof',?,?,
                        'SPX Express','SPX100100',?)""", self.now-20, self.now+100, self.now)
        events = self.read()
        self.assertEqual(len(events), 3)
        self.assertIn('parcel:SPX100100:transit', events)
        label = dict(status='in_transit', tracking_number='SPX100100')
        self.assertEqual(len(self.update(fulfillments=[label])), 3)
        self.update(customer={'id': 222})
        self.assertEqual(self.read(), {})
        self.assertEqual(self.read('222'), {})

    def test_four_auction_wins_one_receipt_one_stack_request(self):
        f = shipping.Shipping()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.addCleanup(f.tearDown)
        self.db = f.db
        cid = shipping.CUSTOMER
        self.assertEqual(list(self.read(cid)), ['order:501:paid'])
        key = f.paid()
        notices.observe(self.db, [f.source, f.fee_order])
        f.action(shipping.OWNER, 'acceptShip', id=key)
        f.send_parcel(key)
        events = self.read(cid)
        self.assertCountEqual(events, ['order:501:created', 'order:501:paid', 'order:501:stack',
                                       'stack:'+key+':start', 'stack:'+key+':paid', 'stack:'+key+':acceptShip',
                                       'parcel:SCM92001234:transit'])
        self.assertEqual(self.read('333'), {})
        for value in shipping.RECIPIENT.values():
            self.assertNotIn(value, str(events))
