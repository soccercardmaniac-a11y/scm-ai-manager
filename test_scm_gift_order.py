"""Offline Sapo order contract. This suite never contacts a shop or a carrier."""
from copy import deepcopy
import json
import unittest

import httpx

import scm_gift_order as gifts
from scm_evidence import Sapo, instant
from scm_identity import ADMIN, Stop


class GiftOrder(unittest.TestCase):
    def setUp(self):
        self.shipment = 'ad' * 16
        self.recipient = dict(name='Lê Thanh Bình', phone='0900000999',
                              address='Số 3, phố Mới, Phường Mới')
        self.preview = dict(giftOnlyPaid=True, cod=0, goodsValue=0, recipient=self.recipient,
                            lines=[dict(name='SCM Toploader', variant='1 bịch · 25 cái', quantity=1)])
        self.location = dict(street='Số 3, phố Mới', ward='Phường Mới', district='', province='Hà Nội')
        self.api = Sapo('fake', 'test', 'test')
        self.api.client = lambda: httpx.Client(transport=httpx.MockTransport(self.transport))
        self.requests = []
        self.rows = []
        self.status = 201
        self.errors = None

    def transport(self, request):
        self.requests.append(request.method)
        if request.method == 'GET':
            self.assertEqual(str(request.url.copy_with(query=None)), ADMIN + 'orders.json')
            self.assertEqual(set(request.url.params['fields'].split(',')), {'id','tags','note','created_on'})
            start = (int(request.url.params['page'])-1)*100
            return httpx.Response(200, json={'orders': self.rows[start:start+100]})
        self.assertEqual((request.method, str(request.url)), ('POST', ADMIN + 'orders.json'))
        self.payload = json.loads(request.content)['order']
        self.order = dict(self.payload, id=123, total_price='0.00', cancelled_on=None,
                          created_on='2027-01-02T01:00:00+00:00')
        if self.status is None:
            raise httpx.ReadTimeout('uncertain')
        return httpx.Response(self.status, json=self.errors or {'order': self.order})

    def create(self):
        return gifts.make_order(self.api, self.shipment, '222', self.preview, self.location, 185)

    def check(self, **changes):
        return gifts.verify_order(dict(self.order, **changes), self.shipment, '222',
                                  self.preview, self.location)

    def test_shipping_only_no_stock_or_notification(self):
        self.assertEqual(self.create(), '123')
        self.assertEqual(self.requests, ['POST'])
        self.assertTrue(self.check())
        item, = self.payload['line_items']
        self.assertEqual(item, dict(title='SCM Toploader · 1 bịch · 25 cái', quantity=1,
                                    requires_shipping=True, taxable=False, price=0, grams=185))
        self.assertEqual(self.payload['customer'], {'id':222})
        self.assertEqual(self.payload['tags'], 'SCM-GIFT-' + self.shipment.upper())
        self.assertEqual(self.payload['inventory_behaviour'], 'bypass')
        for field in ('send_receipt', 'send_fulfillment_receipt', 'send_webhooks'):
            self.assertIs(self.payload[field], False)
        for field in ('transactions', 'billing_address', 'email', 'fulfillments'):
            self.assertNotIn(field, self.payload)
        self.assertTrue(self.check(fulfillments=[{'id': 55}], closed_on='2027-01-02T02:00:00Z'))
        self.assertTrue(self.check(shipping_address=dict(self.payload['shipping_address'], phone='+84900000999')))

    def test_no_create_for_ineligible_preview_or_ids(self):
        for invalid in (None, 0, False, '0022', 'x'):
            with self.assertRaisesRegex(Stop, 'gift_order_review'):
                gifts.make_order(self.api, self.shipment, invalid, self.preview, self.location, 185)
        for change in (dict(giftOnlyPaid=False), dict(goodsValue=20000), dict(cod=100), dict(lines=[])):
            with self.assertRaisesRegex(Stop, 'gift_order_review'):
                gifts.make_order(self.api, self.shipment, 222, dict(self.preview, **change), self.location, 185)
        self.assertEqual(self.requests, [])

    def test_reject_changed_account_gifts_amount_and_refunds(self):
        self.preview['lines'].append(deepcopy(self.preview['lines'][0]))
        self.create()
        self.assertTrue(self.check())
        item, = self.payload['line_items']
        self.assertEqual(item['quantity'], 2)
        bad = [dict(line_items=[dict(item, **change)]) for change in
               (dict(variant_id=66), dict(product_id=11), dict(title='khác'), dict(price=1),
                dict(quantity=1), dict(requires_shipping=False), dict(gift_card=True))]
        for change in bad + [dict(tags='', note='other'), dict(customer_id=333), dict(canceled=True, status='cancelled'),
                            dict(cancelled_on='2027-01-02'), dict(refunds=[{}]), dict(financial_status='pending'),
                            dict(test=True), dict(total_price=20000), dict(shipping_lines=[dict(price=20000)]),
                            dict(source_name='web'), dict(currency='USD'), dict(closed_on='2027-01-02')]:
            with self.subTest(change=change), self.assertRaisesRegex(Stop, 'gift_order_review'):
                self.check(**change)
        for change in (dict(ward=''), dict(province='Thái Nguyên'), dict(country_code='US'), dict(name='Khác'),
                       dict(phone='0900000000'), dict(address2='Khác')):
            self.assertFalse(self.check(shipping_address=dict(self.payload['shipping_address'], **change)))

    def test_ambiguity_recovered_by_exact_marker_without_another_post(self):
        self.status = None
        with self.assertRaisesRegex(Stop, 'gift_order_pending'):
            self.create()
        created = instant(self.order['created_on'])
        recover = lambda: gifts.recover_order(self.api, self.shipment, created)
        self.rows = [dict(self.order, id=i+300, tags=self.order['tags']+'X', note='') for i in range(100)]
        with self.assertRaisesRegex(Stop, 'gift_order_pending'):
            recover()
        self.rows.append(dict(self.order, tags='other, '+self.order['tags'], note=''))
        self.assertEqual(recover(), '123')
        self.rows.append(dict(self.order, id=999))
        with self.assertRaisesRegex(Stop, 'gift_order_pending'):
            recover()
        self.assertEqual(self.requests.count('POST'), 1)

    def test_only_clear_validation_rejection_is_retryable(self):
        for status, body, reason in [(422, {'errors': {'price':['invalid']}}, 'refused'),
                                     (422, {'errors':['unknown'], 'order':{'id':55}}, 'pending'),
                                     (500, {'errors':['timeout']}, 'pending'),
                                     (201, {'order':{'id':'0'}}, 'pending')]:
            self.status, self.errors = status, body
            with self.assertRaisesRegex(Stop, 'gift_order_' + reason):
                self.create()
        self.assertEqual(self.requests, ['POST'] * 4)
