"""Server-only SPX Vietnam Open API client.

The shop owns both its SPX application and its sender account. Do not reuse
Sapo credentials. Callers own the durable reservation and order reference.
One request per call, especially for Create Order. After an uncertain outcome
only look up the reference. Never submit again in response to a timeout.

Public documentation: https://spx.vn/integration/
Guide "API authentication guide", API sections 1.1–1.3, 1.5, 1.10, 2.1,
3.2 and 5.1. V1 create returns the tracking number, unlike V2's batch ID.
"""
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import time
from urllib.parse import urlsplit

import httpx

_HOST = {'test': 'https://test-stable.spx.vn', 'live': 'https://spx.vn'}
_PATH = {
    'verify': '/open/api/v1/account/verify',
    'addresses': '/open/api/address/get_address_download_url',
    'pickup': '/open/api/v1/order/get_pickup_time',
    'vouchers': '/open/api/v1/order/list_voucher',
    'quote': '/open/api/v1/order/batch_check_order',
    'create': '/open/api/v1/order/batch_create_order',
    'lookup': '/open/api/v1/order/batch_search_order',
    'label': '/open/api/v1/order/batch_get_shipping_label',
}
_AUTH_CODES = {1001, 1005, 1006, 1007, 12051, 12052}
_FEES = ('estimated_shipping_fee', 'basic_shipping_fee', 'voucher_shipping_fee',
         'high_value_processing_fee', 'vat_fee', 'cod_service_fee',
         'collect_fee_service_fee', 'mutual_check_service_fee',
         'partial_delivery_service_fee', 'try_on_service_fee')
_VOUCHER = ('voucher_code', 'voucher_name', 'discount_by', 'voucher_amount',
            'voucher_cap', 'min_spend', 'valid_start_time', 'valid_end_time')
_MAX_RESPONSE = 2 * 1024 * 1024
_TRACKING = re.compile(r'SPX[A-Z0-9][A-Z0-9-]{4,45}')


class SPXError(Exception):
    """Safe for the dispatch service to map to localized operator guidance."""

    def __init__(self, code, *, uncertain=False):
        self.uncertain = uncertain
        self.code = 'spx_uncertain' if uncertain else code
        super().__init__(self.code)


def _check(ok, *, submitted=False):
    if not ok:
        raise SPXError('spx_invalid', uncertain=submitted)


def _error(number, *, submitted=False):
    """A repeated request, duplicate ID or server error can hide a booking."""
    if type(number) is int:
        if number in _AUTH_CODES:
            return SPXError('spx_auth')
        if number in {1003, 1004, 1008, 1009, 11001, 13050, 13051} or 10001 <= number < 11000:
            return SPXError('spx_rejected')
        if not submitted and number and number < 99000:
            return SPXError('spx_rejected')
    return SPXError('spx_unavailable', uncertain=submitted)


def _select(mapping, keys):
    _check(type(mapping) is dict)
    return {key: mapping[key] for key in keys if key in mapping}


def _reference(value):
    _check(type(value) is str and re.fullmatch(r'[a-zA-Z0-9_.-]{1,32}', value))
    return value


def _order(order, quote):
    """Allow only the documented fields used by SCM. Never quote customer names or phones."""
    _check(type(order) is dict)
    ref = _reference(order.get('order_id'))
    base = order.get('base_info')
    _check(type(base) is dict and base.get('service_type') == 1)
    payload = dict(order_id=ref, base_info={'service_type': 1})
    for party in ('sender', 'deliver'):
        fields = ['state', 'city', 'district', 'address_version', 'detail_address']
        if not quote:
            fields += ['name', 'phone']
            if party == 'deliver':
                fields.append('instruction')
        key = party + '_info'
        payload[key] = _select(order.get(key), (party + '_' + f for f in fields))
    keys = ['cod_collection', 'high_value_processing_collection', 'collect_type',
            'voucher_code', 'allow_partial_delivery']
    if not quote:
        keys.extend(['payment_role', 'pickup_time', 'pickup_time_range_id',
                     'pickup_time_range', 'allow_mutual_check', 'allow_try_on'])
    ff = payload['fulfillment_info'] = _select(order.get('fulfillment_info'), keys)
    _check(ff.get('cod_collection') == 0 and ff.get('collect_type') in (1, 2))
    if not quote:
        _check(ff.get('payment_role') == 1)
        if ff['collect_type'] == 1:
            _check(all(type(ff.get(k)) is int and ff[k] > 0
                       for k in ('pickup_time', 'pickup_time_range_id')))
    parcel = payload['parcel_info'] = _select(order.get('parcel_info'),
        ('parcel_weight', 'parcel_length', 'parcel_width', 'parcel_height',
         'parcel_item_name', 'parcel_item_quantity', 'express_insured_value'))
    # SPX VN documents 15 kg for quotes, 17 kg for bookings. Require both.
    for key in ('parcel_weight', 'parcel_length', 'parcel_width', 'parcel_height'):
        if key == 'parcel_weight' or key in parcel:
            value = parcel.get(key)
            _check(type(value) in (int, float) and 0 < value <= (15 if key == 'parcel_weight' else 60))
    return payload


def _fees(row, *, required):
    values = {}
    for name in _FEES:
        value = row.get(name)
        if type(value) is str and re.fullmatch(r'-?[0-9]{1,10}(?:\.0+)?', value):
            value = int(value.split('.')[0])
        if type(value) is float and math.isfinite(value) and value.is_integer():
            value = int(value)
        if type(value) is int and (name == 'voucher_shipping_fee' or value >= 0):
            values[name] = value
    if required:
        _check('estimated_shipping_fee' in values)
    return values


def _tracking(row, ref, *, submitted=False):
    tracking = row.get('tracking_no')
    _check(row.get('order_id') == ref and type(tracking) is str
           and _TRACKING.fullmatch(tracking), submitted=submitted)
    # Never relay provider-supplied tracking URLs, debug text or private addresses.
    return {'order_id': ref, 'tracking_no': tracking}


def _resource(url, mode):
    # AWBs are private, time-limited links. Do not log, cache or fetch them here.
    _check(type(url) is str and 10 < len(url) <= 8192 and
           not re.search(r'[\x00-\x20\x7f\\]', url))
    try:
        parsed = urlsplit(url)
    except ValueError:
        raise SPXError('spx_invalid') from None
    hosts = {'spx.vn'} if mode == 'live' else {'test.spx.vn', 'test-stable.spx.vn'}
    _check(parsed.scheme == 'https' and parsed.netloc in hosts and
           parsed.path.startswith('/') and not parsed.path.startswith('//') and
           not parsed.fragment)
    return url


class Client:
    """Stateless signed requests. Construct per operation, never from browser input."""

    __slots__ = ('_mode', '_app', '_key', '_user', '_secret', '_transport')

    def __init__(self, *, transport=None):
        self._mode = os.getenv('SCM_SPX_MODE', '')
        app = os.getenv('SCM_SPX_APP_ID', '')
        user = os.getenv('SCM_SPX_USER_ID', '')
        secret = os.getenv('SCM_SPX_APP_SECRET', '')
        self._secret = os.getenv('SCM_SPX_USER_SECRET', '')
        if (self._mode not in _HOST
                or not all(re.fullmatch(r'[1-9][0-9]{0,19}', v) and int(v) < 2**64 for v in (app, user))
                or not all(re.fullmatch(r'[!-~]{1,512}', v) for v in (secret, self._secret))):
            raise SPXError('spx_config')
        self._app = app
        self._key = secret.encode('ascii')
        self._user = int(user)
        self._transport = transport

    @property
    def mode(self):
        return self._mode

    def _post(self, action, **params):
        path = _PATH[action]
        submitted = action == 'create'
        request = {} if action == 'addresses' else dict(
            user_id=self._user, user_secret=self._secret, **params)
        try:
            body = json.dumps(request, ensure_ascii=False, separators=(',', ':'),
                              allow_nan=False).encode('utf-8')
        except (TypeError, ValueError, RecursionError):
            raise SPXError('spx_invalid') from None
        stamp, nonce = str(int(time.time())), str(1 + secrets.randbelow(2**63 - 1))
        prefix = f'{self._app}_{stamp}_{nonce}_'.encode('ascii')
        headers = {
            'Content-Type': 'application/json; charset=utf-8',
            'app-id': self._app, 'timestamp': stamp, 'random-num': nonce,
            'check-sign': hmac.new(self._key, prefix + body, hashlib.sha256).hexdigest(),
        }
        # One fresh client prevents retries on stale connections and cookie reuse.
        # Do not accept host, credentials, forwarded headers or proxy from browser.
        timeout = httpx.Timeout(15 if submitted else 8, connect=4)
        try:
            with httpx.Client(timeout=timeout, transport=self._transport, trust_env=False,
                              follow_redirects=False) as client:
                with client.stream('POST', _HOST[self.mode] + path, content=body,
                                   headers=headers) as response:
                    if response.status_code != 200:
                        raise SPXError('spx_unavailable', uncertain=submitted)
                    result = bytearray()
                    for chunk in response.iter_bytes():
                        _check(len(result) + len(chunk) <= _MAX_RESPONSE, submitted=submitted)
                        result.extend(chunk)
            parsed = json.loads(result)
        except SPXError:
            raise
        except Exception:
            # Never propagate a request, address, signature, debug text or body.
            raise SPXError('spx_unavailable', uncertain=submitted) from None
        _check(type(parsed) is dict and type(parsed.get('ret_code')) is int, submitted=submitted)
        if parsed['ret_code'] != 0:
            raise _error(parsed['ret_code'], submitted=submitted)
        data = parsed.get('data')
        _check(type(data) is (list if action == 'pickup' else dict), submitted=submitted)
        return data

    def verify(self):
        if self._post('verify').get('match_result') is not True:
            raise SPXError('spx_auth')
        return True

    def address_url(self):
        return _resource(self._post('addresses').get('address_download_url'), self.mode)

    def vouchers(self):
        vouchers = self._post('vouchers').get('vouchers')
        _check(type(vouchers) is list)
        result = []
        for row in vouchers:
            voucher = _select(row, _VOUCHER)
            _check(type(voucher.get('voucher_code')) is str and
                   0 < len(voucher['voucher_code']) <= 256 and
                   all(type(v) in (str, int, float, type(None)) for v in voucher.values()))
            result.append(voucher)
        return result

    def pickup(self):
        result = []
        for day in self._post('pickup', service_type=1):
            _check(type(day) is dict and type(day.get('slots')) is list)
            stamp = day.get('pickup_time')
            if type(stamp) is str and re.fullmatch('[0-9]{1,10}', stamp):
                stamp = int(stamp)
            _check(type(stamp) is int and 0 < stamp < 2**32)
            slots = []
            for raw in day['slots']:
                slot = _select(raw, ('pickup_time_range_id', 'pickup_time_range'))
                _check(type(slot.get('pickup_time_range_id')) is int and slot['pickup_time_range_id'] > 0
                       and type(slot.get('pickup_time_range')) is str)
                slots.append(slot)
            result.append({'date': day.get('date'), 'pickup_time': stamp, 'slots': slots})
        return result

    def _one(self, action, ref, **params):
        data = self._post(action, **params)
        submitted = action == 'create'
        orders, failures = data.get('orders'), data.get('fail_list')
        if not orders and type(failures) is list and len(failures) == 1:
            failed = failures[0]
            _check(type(failed) is dict and failed.get('order_id', ref) == ref,
                   submitted=submitted)
            code = failed.get('ret_code')
            if action == 'lookup' and code == 13251:
                return None
            raise _error(code, submitted=submitted)
        _check(failures in (None, []) and type(orders) is list and len(orders) == 1
               and type(orders[0]) is dict, submitted=submitted)
        return orders[0]

    def quote(self, order):
        payload = _order(order, quote=True)
        ref = payload['order_id']
        row = self._one('quote', ref, orders=[payload])
        _check(row.get('order_id') in (None, '', ref))
        return _fees(row, required=True)

    def create(self, order):
        """Create one SPX order. Caller MUST reserve the stable reference first."""
        payload = _order(order, quote=False)
        ref = payload['order_id']
        row = self._one('create', ref, orders=[payload])
        return {**_tracking(row, ref, submitted=True), **_fees(row, required=False)}

    def lookup(self, order_id):
        ref = _reference(order_id)
        row = self._one('lookup', ref, order_id_list=[ref])
        if row is None:
            # 13251 can be temporary. Never treat this as permission to recreate.
            return None
        result = _tracking(row, ref)
        status = str(row.get('status_code', ''))
        _check(row.get('order_type', 1) == 1 and re.fullmatch('[0-9]{4}', status)
               and status != '7001')
        return {**result, 'status_code': status, 'status': str(row.get('status', ''))[:80]}

    def label(self, tracking_no):
        _check(type(tracking_no) is str and _TRACKING.fullmatch(tracking_no))
        data = self._post('label', tracking_no_list=[tracking_no])
        _check(data.get('fail_list') in (None, []))
        return _resource(data.get('awb_link'), self.mode)
