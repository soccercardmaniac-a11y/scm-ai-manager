"""No network, account, credential or billable carrier action is needed."""
import hashlib
import hmac
import json
import os
import unittest
from unittest.mock import patch

import httpx

import scm_spx_client as spx

ENV = {'SCM_SPX_APP_ID': '5827', 'SCM_SPX_USER_ID': '123456789012345',
       'SCM_SPX_APP_SECRET': 'fake-application-secret', 'SCM_SPX_USER_SECRET': 'fake-sender-token',
       'SCM_SPX_MODE': 'test'}
REF = 'cb' * 16
CODE = 'SPXVN123456789'
HOST = 'https://test-stable.spx.vn'
P = '/open/api/v1/order/'


def order():
    return dict(order_id=REF, base_info={'service_type': 1},
        sender_info=dict(sender_name='SCM', sender_phone='0900000000',
                         sender_address_version=0, sender_state='Hà Nội',
                         sender_city='Đống Đa', sender_district='Cát Linh',
                         sender_detail_address='Kho thử'),
        deliver_info=dict(deliver_name='Người nhận thử', deliver_phone='0911111111',
                          deliver_address_version=2, deliver_state='Hà Nội',
                          deliver_city='Phường Ô Chợ Dừa', deliver_detail_address='Điểm thử'),
        fulfillment_info=dict(payment_role=1, cod_collection=0, high_value_processing_collection=1,
                              collect_type=1, voucher_code='SCMTEST', pickup_time=2000000000,
                              pickup_time_range_id=1, pickup_time_range='10h đến trước 19h',
                              allow_mutual_check=1),
        parcel_info=dict(parcel_weight=.55, parcel_length=20, parcel_width=10, parcel_height=8,
                         parcel_item_name='Thẻ sưu tầm', parcel_item_quantity=4,
                         express_insured_value=200000))


def ok(data):
    return {'ret_code': 0, 'message': 'success.', 'data': data}


def booked(**fields):
    return ok({'orders': [dict({'tracking_no': CODE, 'order_id': REF}, **fields)], 'fail_list': []})


class TestSPXClient(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, ENV)
        env.start()
        self.addCleanup(env.stop)
        self.calls = []
        self.response = None
        self.transport = httpx.MockTransport(self.respond)
        self.c = spx.Client(transport=self.transport)

    def respond(self, request):
        self.calls.append(request)
        if isinstance(self.response, Exception):
            raise self.response
        if isinstance(self.response, httpx.Response):
            return self.response
        return httpx.Response(200, json=self.response)

    def test_config_required_without_network(self):
        for name, value in [*((k, '') for k in ENV), ('SCM_SPX_MODE', 'prod'),
                            ('SCM_SPX_APP_ID', '-1'), ('SCM_SPX_USER_ID', str(2**64)),
                            ('SCM_SPX_APP_SECRET', 'abc\nxyz'), ('SCM_SPX_USER_SECRET', ' x')]:
            with self.subTest(name=name, value=value), patch.dict(os.environ, {name: value}):
                with self.assertRaisesRegex(spx.SPXError, '^spx_config$'):
                    spx.Client(transport=self.transport)
        self.assertEqual([], self.calls)

    def test_auth_check_returns_only_matching_sender(self):
        self.response = ok({'match_result': True})
        self.assertIs(self.c.verify(), True)
        self.assertEqual(self.calls[-1].url, HOST+'/open/api/v1/account/verify')
        self.assertEqual(json.loads(self.calls[-1].content),
                         {'user_id': int(ENV['SCM_SPX_USER_ID']), 'user_secret': ENV['SCM_SPX_USER_SECRET']})
        for self.response in [ok({'match_result': False}), ok({'match_result': 'true'}),
                              {'ret_code': 12051}, {'ret_code': 1007}]:
            with self.assertRaisesRegex(spx.SPXError, '^spx_auth$'):
                self.c.verify()

    def test_single_signed_booking_exact_utf8(self):
        self.response = booked(estimated_shipping_fee='16000.00', tracking_link='https://other.invalid',
                               deliver_info={'private': 'test'})
        with patch.object(spx.time, 'time', return_value=1800000000.451), \
             patch.object(spx.secrets, 'randbelow', return_value=31):
            result = self.c.create(order())
        self.assertEqual(result, dict(order_id=REF, tracking_no=CODE, estimated_shipping_fee=16000))
        self.assertEqual(len(self.calls), 1)
        req = self.calls[0]
        self.assertEqual(req.method, 'POST')
        self.assertEqual(req.url, HOST+P+'batch_create_order')
        self.assertEqual(req.headers['app-id'], '5827')
        self.assertEqual(req.headers['timestamp'], '1800000000')
        self.assertEqual(req.headers['random-num'], '32')
        self.assertNotIn('app-secret', req.headers)
        self.assertNotIn(ENV['SCM_SPX_APP_SECRET'].encode(), req.content)
        self.assertNotIn('cookie', req.headers)
        self.assertIn('Thẻ sưu tầm'.encode(), req.content)
        self.assertEqual(json.loads(req.content)['orders'], [order()])
        expected = hmac.new(ENV['SCM_SPX_APP_SECRET'].encode(), b'5827_1800000000_32_'+req.content,
                            hashlib.sha256).hexdigest()
        self.assertEqual(req.headers['check-sign'], expected)

    def test_pickup_and_vouchers(self):
        self.response = ok([{'date': '01-02-2030', 'pickup_time': '1896138000',
            'slots': [{'pickup_time_range_id': 1, 'pickup_time_range': '10h–19h'}]}])
        days = self.c.pickup()
        self.assertEqual(self.calls[-1].url, HOST+P+'get_pickup_time')
        self.assertEqual(json.loads(self.calls[-1].content)['service_type'], 1)
        self.assertEqual(days[0]['pickup_time'], 1896138000)
        self.assertEqual(days[0]['slots'][0]['pickup_time_range_id'], 1)
        voucher = {'voucher_code': 'SCMTEST', 'voucher_name': 'Giảm 20%', 'discount_by': 1,
                   'voucher_amount': '20%', 'voucher_cap': '10000', 'min_spend': '20000',
                   'valid_start_time': 1800000000, 'valid_end_time': 1900000000}
        self.response = ok({'vouchers': [dict(voucher, debug='ignore')]})
        self.assertEqual(self.c.vouchers(), [voucher])
        self.assertEqual(self.calls[-1].url, HOST+P+'list_voucher')
        self.response = ok({'vouchers': []})
        self.assertEqual(self.c.vouchers(), [])

    def test_quote_minimization(self):
        self.response = ok({'orders': [{'order_id': REF, 'estimated_shipping_fee': 17600.0,
                        'voucher_shipping_fee': '4400', 'basic_shipping_fee': 22000}], 'fail_list': []})
        payload = order()
        data = self.c.quote(payload)
        self.assertEqual(data, {'estimated_shipping_fee': 17600, 'voucher_shipping_fee': 4400,
                                'basic_shipping_fee': 22000})
        req = self.calls[-1]
        self.assertEqual(req.url, HOST+P+'batch_check_order')
        self.assertEqual(payload, order())
        body = json.loads(req.content)['orders'][0]
        self.assertNotIn('sender_name', body['sender_info'])
        self.assertNotIn('deliver_phone', body['deliver_info'])
        self.assertNotIn('pickup_time', body['fulfillment_info'])
        self.assertEqual(body['fulfillment_info']['voucher_code'], 'SCMTEST')
        self.assertEqual(body['sender_info']['sender_address_version'], 0)
        self.assertEqual(body['deliver_info']['deliver_address_version'], 2)
        self.assertEqual(body['deliver_info']['deliver_city'], 'Phường Ô Chợ Dừa')
        self.assertEqual(body['parcel_info']['parcel_weight'], 0.55)
        for value in (False, None, -1, 123.45, 'NaN'):
            self.response = ok({'orders': [{'estimated_shipping_fee': value}]})
            with self.assertRaisesRegex(spx.SPXError, '^spx_invalid'):
                self.c.quote(order())

    def test_no_create_for_bad_payload(self):
        for section, field, value in [('parcel_info', 'parcel_weight', 15.01),
                                      ('parcel_info', 'parcel_height', 61),
                                      ('parcel_info', 'parcel_weight', float('nan')),
                                      ('fulfillment_info', 'pickup_time', ''),
                                      ('fulfillment_info', 'payment_role', 2),
                                      ('fulfillment_info', 'cod_collection', 1)]:
            payload = order()
            payload[section][field] = value
            with self.assertRaises(spx.SPXError) as e:
                self.c.create(payload)
            self.assertFalse(e.exception.uncertain)
        self.assertEqual([], self.calls)

    def test_create_ambiguous_and_duplicates_never_retried(self):
        for response in (httpx.ReadTimeout('fake-sender-token'), httpx.Response(500),
                         httpx.Response(302, headers={'location':'https://other.invalid/'}),
                         httpx.Response(200, text='fake-sender-token'),
                         httpx.Response(200, content=b' '*(2*1024*1024+1)),
                         {'ret_code': 99004}, {'ret_code': 1002}, {'ret_code': False},
                         booked(order_id='WRONG'), booked(tracking_no='https://other.invalid'),
                         ok({'orders': []}), ok({'orders': [{'order_id': REF}]}),
                         ok({'orders': [], 'fail_list': [{'ret_code': 13103, 'order_id': REF}]}),
                         ok({'orders': [{'tracking_no': CODE, 'order_id': REF}], 'fail_list': [{}]})):
            self.calls.clear()
            self.response = response
            with self.assertRaisesRegex(spx.SPXError, '^spx_uncertain$') as e:
                self.c.create(order())
            self.assertTrue(e.exception.uncertain)
            self.assertEqual(len(self.calls), 1)
            self.assertEqual(self.calls[0].url, HOST+P+'batch_create_order')

    def test_clear_rejection_safe_errors(self):
        self.response = ok({'orders': [], 'fail_list': [{'ret_code': 11001, 'order_id': REF,
                            'message': 'fake-sender-token', 'debug_msg': 'private data'}]})
        with self.assertRaisesRegex(spx.SPXError, '^spx_rejected$') as e:
            self.c.create(order())
        self.assertFalse(e.exception.uncertain)
        self.assertEqual(e.exception.args, ('spx_rejected',))
        self.response = httpx.ReadTimeout('fake-sender-token')
        with self.assertRaisesRegex(spx.SPXError, '^spx_unavailable$'):
            self.c.quote(order())
        self.assertEqual(len(self.calls), 2)

    def test_recovery_search_only(self):
        self.response = booked(status_code='1001', status='Pending Pickup', private='not returned')
        self.assertEqual(self.c.lookup(REF), {'order_id': REF, 'tracking_no': CODE,
                                          'status_code': '1001', 'status': 'Pending Pickup'})
        self.assertEqual(self.calls[-1].url, HOST+P+'batch_search_order')
        self.assertEqual(json.loads(self.calls[-1].content)['order_id_list'], [REF])
        self.response = ok({'orders': [], 'fail_list': [{'ret_code': 13251, 'order_id': REF}]})
        self.assertIsNone(self.c.lookup(REF))
        for self.response in (booked(status_code=7001), booked(order_id='OTHER', status_code='1001'),
                              booked(status_code='1001', order_type=2), ok({'orders': [{}, {}]})):
            with self.assertRaises(spx.SPXError):
                self.c.lookup(REF)
        self.assertTrue(all(r.url == HOST+P+'batch_search_order' for r in self.calls))

    def test_short_lived_label_and_address_list(self):
        label = 'https://test.spx.vn/shipment/order/open/order/batch_get_shipping_label?x=test'
        self.response = ok({'awb_link': label, 'fail_list': []})
        self.assertEqual(self.c.label(CODE), label)
        self.assertEqual(self.calls[-1].url, HOST+P+'batch_get_shipping_label')
        self.assertEqual(json.loads(self.calls[-1].content)['tracking_no_list'], [CODE])
        self.response = ok({'address_download_url': HOST+'/downloads/locations.xlsx'})
        self.assertEqual(self.c.address_url(), HOST+'/downloads/locations.xlsx')
        self.assertEqual(self.calls[-1].url, HOST+'/open/api/address/get_address_download_url')
        self.assertEqual(self.calls[-1].content, b'{}')
        with patch.dict(os.environ, {'SCM_SPX_MODE': 'live'}):
            c = spx.Client(transport=self.transport)
        for url in (label, 'http://spx.vn/test', 'https://spx.vn.other.invalid/label',
                    'https://spx.vn@other.invalid/label','//spx.vn/label','javascript:alert(0)',
                    'https://spx.vn//other.invalid', 'https://spx.vn/a\nb'):
            self.response = ok({'awb_link': url})
            with self.assertRaisesRegex(spx.SPXError, '^spx_invalid$'):
                c.label(CODE)
        self.assertTrue(str(self.calls[-1].url).startswith('https://spx.vn/'))
        self.response = ok({'awb_link': 'https://spx.vn/shipment/label?x=test'})
        self.assertEqual(c.label(CODE), self.response['data']['awb_link'])


if __name__ == '__main__':
    unittest.main()
