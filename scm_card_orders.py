"""Owner's card purchasing checklist. Sapo is read-only, including on a tick."""
from collections import Counter
import hashlib
import json
import re

import httpx

from scm_evidence import canonical_id, instant
from scm_identity import Stop, require
import scm_partner_orders as orders
import scm_shipping_orders as feed


SKU = re.compile(r'SCM-(?:M4|R7)-[0-9]+')
OPEN = (None, 'unfulfilled', 'not_fulfilled')
PAGE = 100


def _complete(rows):
    return bool(rows) and all(orders.REQUIRED.issubset(row) and
        (row.get('source_name') != 'web' or row.get('line_items')) for row in rows)


def _read(api, *, page=None, oid=None):
    """Read one physical Sapo page or re-check one receipt, outside the ledger lock."""
    try:
        with api.client() as c:
            if oid:
                return [orders._single(api, c, oid, verify_payment=False)]
            rows = api._find_orders(c, PAGE, page, orders.FIELDS)
            if not _complete(rows):
                try:
                    full = api.read(c, 'orders.json', limit=PAGE, page=page, status='any')['orders']
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code not in (400, 422):
                        raise
                    full = []
                rows = full or rows
                if not _complete(rows):
                    plain = api.read(c, 'orders.json', limit=PAGE, page=page)['orders']
                    if _complete(plain) or not rows:
                        rows = plain
            require(type(rows) is list and len(rows) <= PAGE and all(
                type(o) is dict and canonical_id(o.get('id')) and 'source_name' in o
                and (o['source_name'] != 'web' or type(o.get('line_items')) is list)
                for o in rows))
            return rows
    except Exception:
        raise Stop('orders_unavailable', 503) from None


def _status(order, line, sent, refunded):
    payment = order.get('financial_status')
    if order.get('cancelled_on') or payment in ('voided', 'refunded', 'cancelled'):
        return 'cancelled'
    if refunded or order.get('refunds') or order.get('returns') or payment == 'partially_refunded':
        return 'review'
    if (sent or order.get('closed_on') or order.get('fulfillment_status') == 'fulfilled'
            or line.get('fulfillment_status') == 'fulfilled'):
        return 'closed'
    if (order.get('cancelled_on', True) is not None or order.get('closed_on', True) is not None
            or order.get('currency') != 'VND' or order.get('_offer_conflict') or order.get('fulfillments')
            or order.get('fulfillment_status', 'unknown') not in OPEN
            or line.get('fulfillment_status') not in OPEN or line.get('fulfilled_quantity')
            or line.get('fulfillable_quantity', line.get('quantity')) != line.get('quantity')):
        return 'review'
    if payment == 'paid':
        return 'paid'
    return 'pending' if payment in ('pending', 'unpaid', 'partially_paid', 'authorized') else 'review'


def _cards(tx, batch):
    products, variants = feed._partners(tx)
    for order in batch:
        if order.get('source_name') != 'web' or order.get('test'):
            continue
        oid = canonical_id(order.get('id'))
        created = int(instant(order.get('created_on')))
        number = str(order.get('name') or order.get('order_number') or '').lstrip('#')
        if not re.fullmatch(r'[a-zA-Z_-]{0,8}[0-9]{1,22}', number):
            number = oid
        lines = order.get('line_items') or []
        keys = []
        for line in lines:
            # For older orders without line IDs only a unique variant can be ticked.
            require(type(line) is dict, 'orders_unavailable', 503)
            lid = canonical_id(line.get('id'))
            keys.append('l'+lid if lid else 'v'+str(canonical_id(line.get('variant_id'))))
        counts = Counter(keys)
        saved = None
        for key, line in zip(keys, lines):
            sku = orders._text(line.get('sku')).upper()
            if (not SKU.fullmatch(sku) or line.get('requires_shipping', True) is not True
                    or line.get('gift_card')):
                continue
            pid, vid = canonical_id(line.get('product_id')), canonical_id(line.get('variant_id'))
            if pid in products or vid in variants:
                continue
            if saved is None:
                saved = {r['line_key']: r for r in tx.rows(
                    'SELECT * FROM scma_card_order WHERE oid=?', oid)}
                missing = any(k not in counts and r['ordered_at'] is not None for k, r in saved.items())
                sent = tx.one("""SELECT 1 FROM scma_outbound WHERE oid=?
                    UNION ALL SELECT 1 FROM scma_partner_stack WHERE seller='scm'
                    AND oid=? AND origin='retail' AND state IN ('collected','sent') LIMIT 1""", oid, oid)
                refunded = tx.one("""SELECT 1 FROM scma_shipping_refunded WHERE oid=?
                    UNION ALL SELECT 1 FROM scma_notice_step WHERE oid=?
                    AND stage IN ('refunded','cancelled','partial_refund') LIMIT 1""", oid, oid)
            qty = line.get('quantity')
            valid = type(qty) is int and qty > 0
            qty = qty if valid else 0
            state = _status(order, line, sent, refunded)
            token = hashlib.sha256(json.dumps([oid, key, pid, vid, sku, qty]).encode()).hexdigest()
            old = saved.get(key, {})
            changed = old.get('ordered_at') is not None and old['fingerprint'] != token
            if (not pid or not vid or not valid or created <= 0 or counts[key] != 1
                    or (line.get('order_id') is not None and canonical_id(line['order_id']) != oid)
                    or changed or (missing and key not in saved)):
                state = 'review'
            yield key, dict(oid=oid, number='#'+number, created=created, sku=sku,
                            title=orders._text(line.get('title') or line.get('name')) or sku,
                            pid=pid, variant=vid, quantity=qty, image=feed._line_photo(line),
                            state=state, token=token, rev=old.get('rev', 0),
                            ordered=old.get('ordered_at') is not None, orderedAt=old.get('ordered_at'),
                            changed=changed)


def handle(engine, data):
    """Called only after the owner check in scm_desk.handle. No customer-facing writes."""
    api, db = engine.provider, engine.db
    require(api is not None, 'orders_unavailable', 503)
    if data['op'] == 'cardOrders':
        page = data.get('page', 1)
        require(set(data) <= {'op','proof','page'} and type(page) is int and 1 <= page <= 10000)
        batch = _read(api, page=page)
        with db.tx() as tx:
            items = [item for _, item in _cards(tx, batch)]
        pending = {}
        for item in items:
            if not item['image'] and item['pid'] and item['variant']:
                pending.setdefault(item['pid'], []).append((item, item['variant']))
        if pending:
            feed._catalog(api, pending)
        items.sort(key=lambda r: (r['created'], int(r['oid'])), reverse=True)
        return dict(items=items, more=len(batch) == PAGE, updated=db.now())

    require(data['op'] == 'setCardOrdered' and set(data) == {'op','proof','oid','token','rev','ordered'})
    oid, token, rev, ordered = (data[k] for k in ('oid','token','rev','ordered'))
    require(type(oid) is str and canonical_id(oid) and type(token) is str
            and re.fullmatch('[a-f0-9]{64}', token) and type(rev) is int and rev >= 0
            and type(ordered) is bool)
    batch = _read(api, oid=oid)
    with db.tx() as tx:
        matches = [(k, r) for k, r in _cards(tx, batch) if r['token'] == token]
        require(len(matches) == 1, 'changed')
        key, row = matches[0]
        require(row['state'] == 'paid' and row['rev'] == rev, 'changed')
        if row['ordered'] == ordered:
            return dict(ordered=ordered, orderedAt=row['orderedAt'], rev=rev)
        stamp = db.now() if ordered else None
        # Explicit target and optimistic version, never toggle by SKU or client index.
        tx.do("""INSERT INTO scma_card_order(oid,line_key,fingerprint,rev,ordered_at)
                 VALUES(?,?,?,?,?) ON CONFLICT(oid,line_key) DO UPDATE SET
                 fingerprint=excluded.fingerprint, rev=excluded.rev, ordered_at=excluded.ordered_at""",
              oid, key, token, rev+1, stamp)
        return dict(ordered=ordered, orderedAt=stamp, rev=rev+1)
