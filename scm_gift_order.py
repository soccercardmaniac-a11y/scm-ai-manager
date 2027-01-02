"""A zero-value Sapo shipping order for one verified, prepaid gift request.

The caller reserves the shipment before the one POST and persists the returned
ID. After any ambiguous result only search by the stable shipment marker. The
postage receipt remains separate and must never be fulfilled by this module.
"""
from collections import Counter
import re

from scm_direct import _recipient
from scm_evidence import canonical_id, instant, order_note, vnd
from scm_identity import ADMIN, Stop, require
from scm_partner_stack import buyer


_REVIEW = 'gift_order_review'
_PENDING = 'gift_order_pending'
_ADDRESS = ('street', 'ward', 'district', 'province')


def marker(shipment):
    require(type(shipment) is str and re.fullmatch('[a-f0-9]{32}', shipment), _REVIEW)
    return 'SCM-GIFT-' + shipment.upper()


def _marked(order, ref):
    tags = order.get('tags') or ''
    if type(tags) is str:
        tags = [v.strip() for v in tags.split(',')]
    return order_note(order) == ref or (type(tags) is list and ref in tags)


def _items(preview):
    require(type(preview) is dict and preview.get('giftOnlyPaid') is True
            and vnd(preview.get('goodsValue')) == vnd(preview.get('cod')) == 0, _REVIEW)
    rows = preview.get('lines')
    require(type(rows) is list and 1 <= len(rows) <= 40, _REVIEW)
    items = Counter()
    for row in rows:
        require(type(row) is dict and type(row.get('name')) is str and row['name'].strip()
                and type(row.get('quantity')) is int and row['quantity'] > 0
                and type(row.get('variant', '')) is str, _REVIEW)
        title = ' · '.join(v for v in (row['name'], row.get('variant')) if v)
        require(len(title) <= 255 and title.isprintable(), _REVIEW)
        items[title] += row['quantity']
    require(sum(items.values()) <= 40, _REVIEW)
    return items


def _destination(preview, location):
    # Identity comes only from the server's packing preview. The caller has
    # already checked the location against the original request and confirmed
    # any missing province with the operator.
    who = preview.get('recipient')
    require(type(who) is dict and type(who.get('name')) is str and who['name'].strip()
            and type(who.get('phone')) is str and re.fullmatch('0[35789][0-9]{8}', who['phone'])
            and type(location) is dict and set(location) == set(_ADDRESS)
            and all(type(v) is str and (v.strip() or k == 'district')
                    for k, v in location.items()), _REVIEW)
    return dict(name=who['name'], phone=who['phone'],
                address=', '.join(location[k] for k in _ADDRESS if location[k]))


def make_order(api, shipment, customer, preview, location, grams):
    ref = marker(shipment)
    cid = canonical_id(customer)
    require(cid and type(grams) is int and 1 <= grams <= 50000, _REVIEW)
    items = _items(preview)
    dest = _destination(preview, location)
    address = dict(name=dest['name'], last_name=dest['name'], phone=dest['phone'],
                   address1=location['street'], ward=location['ward'],
                   district=location['district'], province=location['province'],
                   country='Vietnam', country_code='VN')
    # One custom line per gift, never a sale of the stock already reserved.
    # Only a single prize has a known unit weight. For a multi-item parcel the
    # helper sets the measured gross weight directly on the shipping form.
    lines = [dict(title=title, price=0, quantity=qty, requires_shipping=True,
                  taxable=False) for title, qty in items.items()]
    if sum(items.values()) == 1:
        lines[0]['grams'] = grams
    order = dict(customer=dict(id=int(cid)), shipping_address=address, line_items=lines,
                 note=ref, tags=ref, source_name='scm_gift', currency='VND',
                 financial_status='paid', inventory_behaviour='bypass',
                 send_receipt=False, send_fulfillment_receipt=False, send_webhooks=False)
    try:
        with api.client() as client:
            response = client.post(ADMIN + 'orders.json', json={'order': order})
        # Only an explicit validation rejection allows a corrected submission.
        # Network errors, redirections and malformed responses may hide success.
        status = response.status_code
        body = response.json()
    except Exception:
        raise Stop(_PENDING) from None
    if (status in (400, 422) and type(body) is dict and body.get('errors')
            and not body.get('order') and not body.get('id')):
        raise Stop('gift_order_refused')
    created = body.get('order') if type(body) is dict else None
    oid = canonical_id(created.get('id')) if type(created) is dict else None
    require(status in (200, 201) and oid, _PENDING)
    return oid


def recover_order(api, shipment, created):
    """Find exactly one candidate from recent Sapo orders. Never retry a POST."""
    ref = marker(shipment)
    require(type(created) in (float, int) and created > 0, _PENDING)
    matches = set()
    try:
        with api.client() as client:
            for page in range(1, 6):
                rows = api.read(client, 'orders.json', status='any', fields='id,tags,note,created_on',
                                limit=100, page=page)['orders']
                require(type(rows) is list and len(rows) <= 100, _PENDING)
                for row in rows:
                    require(type(row) is dict, _PENDING)
                    if _marked(row, ref):
                        oid = canonical_id(row.get('id'))
                        require(oid and instant(row.get('created_on')) >= created - 300, _PENDING)
                        matches.add(oid)
                if len(rows) < 100 or all(0 < instant(row.get('created_on')) < created - 300
                                          for row in rows):
                    break
            else:
                raise Stop(_PENDING)
    except Exception:
        raise Stop(_PENDING) from None
    require(len(matches) == 1, _PENDING)
    return matches.pop()


def verify_order(order, shipment, customer, preview, location):
    """Verify the full GET before use. Only address corrections return False.

    The caller separately checks the persisted order ID and any existing carrier
    booking, including fulfillment status and shipped quantities.
    """
    ref = marker(shipment)
    cid = canonical_id(customer)
    require(type(order) is dict and canonical_id(order.get('id')) and cid and buyer(order) == cid
            and order.get('source_name') not in ('web', 'pos', 'iphone', 'android')
            and _marked(order, ref) and not order.get('test') and order.get('currency') == 'VND'
            and order.get('financial_status') == 'paid' and order.get('cancelled_on', True) is None
            and order.get('status') != 'cancelled' and not order.get('refunds')
            and (not order.get('closed_on') or order.get('fulfillments'))
            and not order.get('discount_codes') and vnd(order.get('total_price')) == 0
            and all(vnd(order.get(k, 0)) == 0 for k in
                    ('subtotal_price', 'total_discounts', 'total_line_items_price', 'total_tax')), _REVIEW)
    rates = order.get('shipping_lines')
    require(rates is None or type(rates) is list and all(
        type(r) is dict and vnd(r.get('price')) == 0 for r in rates), _REVIEW)
    lines = order.get('line_items')
    require(type(lines) is list and 1 <= len(lines) <= 40, _REVIEW)
    actual = Counter()
    for line in lines:
        require(type(line) is dict and type(line.get('title')) is str
                and type(line.get('quantity')) is int and line['quantity'] > 0
                and line.get('requires_shipping') is True and not line.get('gift_card')
                and line.get('variant_id') is None and line.get('product_id') is None
                and vnd(line.get('price')) == vnd(line.get('total_discount', 0)) == 0, _REVIEW)
        actual[line['title']] += line['quantity']
    require(actual == _items(preview), _REVIEW)
    expected = _destination(preview, location)
    try:
        recipient = _recipient(order)
    except Stop:
        return False
    country = order['shipping_address'].get('country_code')
    return country in (None, '', 'VN', 'VNM') and all(
        recipient[k].casefold() == expected[k].casefold() for k in expected)
