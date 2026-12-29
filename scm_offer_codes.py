"""One private, single-redemption Sapo Web voucher per accepted retail offer.

The caller durably reserves a high-entropy code before issue(). A Sapo
voucher is a bearer credential, not proof of buyer identity or payment.
The caller must verify the order separately, including the customer ID.
This adapter never changes catalog prices and never retries a write.
"""
from datetime import datetime, timezone
import re

from scm_evidence import canonical_id, instant, vnd
from scm_identity import ADMIN, Stop, require


def probe(api, c):
    """Read scope only. Never expose titles, voucher codes, or customer data."""
    try:
        rows = api.read(c, 'price_rules.json', limit=1)['price_rules']
        return (type(rows) is list and len(rows) <= 1
                and all(type(row) is dict and canonical_id(row.get('id')) for row in rows))
    except Exception:
        return False


def _iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def _date(row, key, t):
    # Sapo Web documents *_on but some responses use *_at.
    fields = [row[k] for k in (key + '_on', key + '_at') if k in row]
    return fields and all(instant(value) == t for value in fields)


def _post(c, path, key, obj):
    res = c.post(ADMIN + path, json={key: obj}, follow_redirects=False)
    if res.status_code in (401, 403) or (key=='price_rule' and res.status_code in (400,404,405,422)):
        raise Stop('manual')
    require(res.status_code in (200, 201), 'review')
    return res.json()[key]


def _verify_rule(rule, rid, code, variant, discount, now, expires):
    options = rule.get('entitled_variant_ids')
    amt = str(rule.get('value'))
    require(canonical_id(rule.get('id')) == rid and rule.get('title') == code
            and rule.get('target_type') == 'line_item'
            and rule.get('target_selection') == 'entitled'
            and rule.get('allocation_method') == 'across'
            and rule.get('value_type') == 'fixed_amount'
            and amt.startswith('-') and vnd(amt[1:]) == discount
            and type(rule.get('usage_limit')) is int and rule['usage_limit'] == 1
            and rule.get('once_per_customer') is True and rule.get('exclude_type') is True
            and rule.get('customer_selection') == 'all'
            and type(options) is list and len(options) == 1 and canonical_id(options[0]) == variant
            and _date(rule, 'starts', now) and _date(rule, 'ends', expires), 'review')
    for field in ('entitled_product_ids', 'entitled_collection_ids', 'entitled_country_ids',
                  'entitled_province_ids', 'prerequisite_saved_search_ids',
                  'prerequisite_customer_ids', 'prerequisite_quantity_range',
                  'prerequisite_shipping_price_range', 'prerequisite_subtotal_range'):
        require(rule.get(field) in (None, []), 'review')
    # A server returning an unexpected automatic promotion or combination
    # policy must not receive a new discount code.
    for field in ('automatic', 'is_automatic', 'combinable'):
        require(rule.get(field, False) is False, 'review')
    if 'code' in rule:
        require(rule['code'] in (None, '', code), 'review')


def _verify_code(voucher, rid, code):
    vid = canonical_id(voucher.get('id'))
    require(vid and canonical_id(voucher.get('price_rule_id')) == rid
            and voucher.get('code') == code and type(voucher.get('usage_count')) is int
            and voucher['usage_count'] == 0, 'review')
    return vid


def issue(api, c, *, code, variant, discount, now, expires):
    """Return the verified rule ID. Any ambiguous write requires manual review."""
    variant = canonical_id(variant)
    require(variant and type(code) is str and re.fullmatch(r'[A-Z0-9-]{20,64}', code)
            and type(discount) is int and 0 < discount <= 10**9
            and type(now) is int and type(expires) is int
            and 0 < now < expires <= now + 12*3600, 'review')
    try:
        request = dict(title=code, target_type='line_item', target_selection='entitled',
                       entitled_variant_ids=[int(variant)], value_type='fixed_amount',
                       value=str(-discount), allocation_method='across', usage_limit=1,
                       customer_selection='all', once_per_customer=True, exclude_type=True,
                       starts_on=_iso(now), ends_on=_iso(expires))
        created = _post(c, 'price_rules.json', 'price_rule', request)
        rid = canonical_id(created.get('id'))
        require(rid and created.get('title', code) == code, 'review')
        path = 'price_rules/' + rid
        code_path = path + '/discount_codes.json'

        def verify():
            rule = api.read(c, path + '.json')['price_rule']
            _verify_rule(rule, rid, code, variant, discount, now, expires)
            rows = api.read(c, code_path)['discount_codes']
            require(type(rows) is list and len(rows) <= 1, 'review')
            if rows:
                return _verify_code(rows[0], rid, code)
            # If the provider reports an attached code but the list has not
            # caught up, never create a second one.
            for row in (created, rule):
                require(not any(row.get(k) for k in ('code', 'discount_codes', 'discount_code')), 'review')
            return None

        if verify() is None:
            voucher = _post(c, code_path, 'discount_code', dict(code=code))
            require(_verify_code(voucher, rid, code) == verify(), 'review')
        return rid
    except Stop as exc:
        if exc.reason == 'manual':
            raise Stop('manual') from None
        raise Stop('review') from None
    except Exception:
        # Don't forward provider messages, URLs, payloads or credentials.
        raise Stop('review') from None
