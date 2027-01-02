"""SCM 02/01/2027. Immutable prize slots and account history in the shop ledger.

The caller verifies the signed Sapo account/manager and the launch gate. Customer
and order data is read from the shop only, never from a browser or order form.
"""
from datetime import datetime, timedelta, timezone
import re
import secrets

import httpx

from scm_bank import GATEWAY, body, match, norm, text
from scm_evidence import canonical_id, instant, vnd
from scm_identity import Stop, require
from scm_partner_stack import buyer
import scm_ny_stack as gifts


VN = timezone(timedelta(hours=7))
DAY1_START = int(datetime(2027, 1, 1, tzinfo=VN).timestamp())
DAY1_END = DAY1_START + 86400
DAY1_SLOTS = ('box',) + ('packs',)*2 + ('top',)*10 + ('v10',)*187
START = int(datetime(2027, 1, 2, 15, tzinfo=VN).timestamp())
END = int(datetime(2027, 1, 3, tzinfo=VN).timestamp())
CAPACITY = 200
STOCK = {'box': 1, 'packs': 2, 'v50': 10}
STOCK['v30'] = CAPACITY - sum(STOCK.values())
SLOTS = tuple(prize for prize, count in STOCK.items() for _ in range(count))
_TOKEN = re.compile('[0-9a-f]{32}')
_SERVICES = ('SCM-WIN-SHIP-', 'SCM-AUCTION-HOLD', 'SCM-TOPUP', 'SCM-DEPOSIT',
             'SCM-HOLD', 'SCMA-WIN-', 'SCM-WALLET-', 'SCM-THU-COC-', 'SCM-QR-RIENG-')

# Preserve the original receipts for Stack and wallet history. Day 2 has
# independent slots, attempt counts and idempotency keys.
SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_ny2027_spin_v2(
 slot INTEGER PRIMARY KEY CHECK(slot BETWEEN 1 AND 200),
 id TEXT NOT NULL UNIQUE, cid TEXT NOT NULL, request_id TEXT NOT NULL,
 attempt INTEGER NOT NULL CHECK(attempt IN (1,2)),
 granted INTEGER NOT NULL CHECK(granted IN (1,2) AND granted>=attempt),
 prize TEXT NOT NULL CHECK(prize=CASE WHEN slot=1 THEN 'box' WHEN slot<=3 THEN 'packs'
     WHEN slot<=13 THEN 'top' ELSE 'v10' END),
 at BIGINT NOT NULL, claimed_at BIGINT, claimed_by TEXT,
 CHECK((claimed_at IS NULL AND claimed_by IS NULL) OR
       (claimed_at IS NOT NULL AND claimed_by IS NOT NULL)),
 UNIQUE(cid,attempt), UNIQUE(cid,request_id));
CREATE TABLE IF NOT EXISTS scma_ny2027_spin_d2(
 slot INTEGER PRIMARY KEY CHECK(slot BETWEEN 1 AND 200),
 id TEXT NOT NULL UNIQUE, cid TEXT NOT NULL, request_id TEXT NOT NULL,
 attempt INTEGER NOT NULL CHECK(attempt IN (1,2)),
 granted INTEGER NOT NULL CHECK(granted IN (1,2) AND granted>=attempt),
 prize TEXT NOT NULL CHECK(prize=CASE WHEN slot=1 THEN 'box' WHEN slot<=3 THEN 'packs'
     WHEN slot<=13 THEN 'v50' ELSE 'v30' END),
 at BIGINT NOT NULL, claimed_at BIGINT, claimed_by TEXT,
 CHECK((claimed_at IS NULL AND claimed_by IS NULL) OR
       (claimed_at IS NOT NULL AND claimed_by IS NOT NULL)),
 UNIQUE(cid,attempt), UNIQUE(cid,request_id))
"""


def init(db):
    with db.tx() as tx:
        for stmt in SCHEMA.split(';'):
            if stmt.strip():
                tx.do(stmt)


def _candidate(order, cid, now):
    # A completed, archived sale is valid. A wallet deposit, Keep Stack fee,
    # cancelled or partially refunded order is not evidence of a purchase.
    if (buyer(order) != cid or order.get('source_name') != 'web' or order.get('test')
            or order.get('currency') != 'VND' or order.get('financial_status') != 'paid'
            or order.get('cancelled_on', True) is not None or order.get('cancelled_at')
            or order.get('refunds') or order.get('returns')
            or order.get('total_refunded') is not None and vnd(order['total_refunded']) != 0
            or vnd(order.get('total_price')) <= 0
            or not 0 < instant(order.get('created_on')) < now + 1):
        return False
    total = vnd(order['total_price'])
    if (any(order.get(k) is not None and vnd(order[k]) != total
            for k in ('total_paid','total_received','paid_amount')) or
            order.get('total_outstanding') is not None and vnd(order['total_outstanding']) != 0):
        return False
    paid_on = order.get('paid_on')
    if paid_on not in (None,'') and not instant(order['created_on']) <= instant(paid_on) < now+1:
        return False
    lines = order.get('line_items')
    if type(lines) is not list:
        return False
    # A genuine, paid merchandise line must remain after discounts. Shipping,
    # wallet and deposit transactions alone never qualify.
    products = sum(vnd(i.get('price')) * i['quantity'] for i in lines
        if type(i) is dict and i.get('requires_shipping', True) is True
        and type(i.get('quantity')) is int and i['quantity'] > 0 and vnd(i.get('price')) > 0
        and not i.get('gift_card') and not i.get('refunded_quantity')
        and not str(i.get('sku') or '').strip().upper().startswith(_SERVICES))
    discounts = vnd(order.get('total_discounts') or 0)
    return (0 <= discounts < products
            and (order.get('subtotal_price') is None or vnd(order['subtotal_price']) > 0))


def _paid(api, client, cid, order, oid, now):
    if (order.get('source_name') != 'web' or order.get('financial_status') != 'paid'
            or order.get('test') or order.get('cancelled_on') or order.get('cancelled_at')
            or order.get('refunds') or order.get('returns')):
        return False
    customer = order.get('customer')
    if (order.get('customer_id') is not None or
            type(customer) is dict and customer.get('id') is not None) and buyer(order) != cid:
        return False
    # The list and paid_on are discovery hints, never proof of payment.
    path = 'orders/'+oid
    full = api.read(client,path+'.json')['order']
    require(type(full) is dict and canonical_id(full.get('id')) == oid, 'orders_unavailable',503)
    if not _candidate(full,cid,now):
        return False
    rows = api.read(client,path+'/transactions.json')['transactions']
    if type(rows) is not list or not all(
            type(r) is dict and canonical_id(r.get('order_id')) == oid and canonical_id(r.get('id'))
            and not r.get('test') and r.get('kind') in ('sale','capture','authorization')
            and r.get('status') in ('success','pending','failure','error') for r in rows):
        return False
    sales = [r for r in rows if r['kind'] in ('sale','capture') and r['status'] in ('success','pending')]
    if not sales or len({canonical_id(r['id']) for r in sales}) != len(sales):
        return False
    evidence = set()
    for r in sales:
        if (r['status'] != 'success' or r.get('currency') != 'VND' or vnd(r.get('amount')) <= 0
                or not instant(full['created_on']) <= instant(r.get('created_on')) < now+1):
            return False
        # Don't count a manual mark-paid, authorization or missing bank evidence.
        if norm(full.get('gateway')) == norm(GATEWAY):
            flags = match(full,r)
            ref = body(r.get('receipt')).get('reference','').casefold()
            if (flags['rail'] not in ('qr','transfer','virtual_account') or
                    not all(flags[k] for k in ('exact_gateway','web','automatic','valid_method',
                                               'sale','order_link','bank_present','reference_present'))):
                return False
        else:
            ref = text(r.get('authorization')).casefold()
            gateway = norm(r.get('gateway'))
            if (not gateway or gateway != norm(full.get('gateway'))
                    or gateway in ('manual','cod','cash','offline','test','bogus')
                    or r.get('source_name') != 'web' or r.get('user_id',True) is not None
                    or ref in ('','test','null','manual','false')):
                return False
        if ref in evidence:
            return False
        evidence.add(ref)
    return sum(vnd(r['amount']) for r in sales) == vnd(full['total_price'])


def _purchase(api, client, cid, now, empty_account=False):
    # This shop can return [] for an unsupported filter, or ignore the filter.
    # Always check actual customer IDs and follow every page until a match.
    page_size = 100
    seen = set()
    params = {'customer_id': cid}
    page = 1
    scope = {'status':'any'}
    while True:
        try:
            orders = api.read(client,'orders.json',page=page,limit=page_size,**params,**scope)['orders']
        except httpx.HTTPStatusError as exc:
            if page != 1 or exc.response.status_code not in (400,422):
                raise
            if scope:
                scope = {}
            elif params:
                params = {}
            else:
                raise
            continue
        if page == 1 and orders == [] and params:
            if empty_account:
                return False
            params = {}
            continue
        require(type(orders) is list and len(orders) <= page_size, 'orders_unavailable', 503)
        for order in orders:
            oid = canonical_id(order.get('id')) if type(order) is dict else None
            require(oid and oid not in seen, 'orders_unavailable', 503)
            seen.add(oid)
            if _paid(api, client, cid, order, oid, now):
                return True
        if len(orders) < page_size:
            return False
        page += 1


def _limit(engine, cid):
    api = engine.provider
    try:
        with api.client() as client:
            customer = api.read(client,'customers/'+cid+'.json')['customer']
            require(type(customer) is dict and canonical_id(customer.get('id')) == cid
                    and customer.get('enabled') is not False
                    and str(customer.get('state') or '').strip().lower() in ('','enabled'),
                    'account', 403)
            now = engine.db.now()
            # Every signed, active customer is eligible from the first visit,
            # regardless of sign-up date. Unavailable order data never grants a bonus.
            try:
                paid = _purchase(api, client, cid, now, str(customer.get('orders_count')) == '0')
            except (httpx.HTTPError, OSError, KeyError, TypeError, ValueError, Stop):
                return None
            return 2 if paid else 1
    except Stop:
        raise
    except Exception:
        raise Stop('orders_unavailable', 503) from None


def _public(row):
    return dict(id=row['id'], prize=row['prize'], at=row['at'], claimed=row['claimed_at'] is not None)


def _inventory(taken):
    # Owner-only snapshot of the same immutable slots used for the draw.
    # A claim is fulfilment of an existing prize, not another opening.
    prizes = {key: dict(total=n, left=n) for key, n in STOCK.items()}
    for slot in taken:
        prizes[SLOTS[slot-1]]['left'] -= 1
    return dict(capacity=len(SLOTS), opened=len(taken), available=len(SLOTS)-len(taken), prizes=prizes)


def _phase(now, enabled, available):
    if now >= END:
        return 'ended'
    if not enabled:
        return 'disabled'
    if now < START:
        return 'upcoming'
    return 'open' if available else 'soldout'


def _draw(tx, now, cid, rid, owner, enabled, limit=None, *, stack_gifts=False):
    # Only the SQLite shop ledger supports this campaign. Under the same
    # write lock as the draw, refuse to start a second pool if version 1
    # unexpectedly awarded anything. Never reset an existing prize history.
    if tx.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='scma_ny2027_spin'"):
        require(not tx.one('SELECT 1 FROM scma_ny2027_spin LIMIT 1'), 'offline', 503)
    mine = tx.rows('SELECT * FROM scma_ny2027_spin_d2 WHERE cid=? ORDER BY attempt',cid) if cid else []
    prior = next((row for row in mine if row['request_id'] == rid), None)
    taken = {row['slot'] for row in tx.rows('SELECT slot FROM scma_ny2027_spin_d2')}
    available = len(SLOTS) - len(taken)
    phase = _phase(now, enabled, available)
    if rid and not prior:
        require(phase == 'open', phase)
        require(len(mine) < 2, 'spent')
    # Only contact Sapo for a signed participant who may still be able to
    # spin. A lost response can always be replayed, even after midnight.
    if limit is None:
        if cid and not owner and phase == 'open' and not prior and len(mine) < 2:
            return None
        # Only replay a saved receipt here, never carry an old bonus into a new open.
        limit = len(mine)
    if rid and not prior:
        require(limit, 'ineligible')
        require(len(mine) < limit, 'spent')
        # Ledger.tx serializes the last count, the draw and the insert. No
        # reroll on refresh, retries, a network timeout or a voucher failure.
        slot = secrets.choice([i for i in range(1, len(SLOTS)+1) if i not in taken])
        reward = secrets.token_hex(16)
        tx.do("""INSERT INTO scma_ny2027_spin_d2(slot,id,cid,request_id,attempt,granted,prize,at)
                 VALUES(?,?,?,?,?,?,?,?)""",
              slot,reward,cid,rid,len(mine)+1,limit,SLOTS[slot-1],now)
        prior = tx.one('SELECT * FROM scma_ny2027_spin_d2 WHERE id=?', reward)
        if stack_gifts:
            gifts.grant(tx,prior)
        mine.append(prior)
        available -= 1
        phase = _phase(now, enabled, available)
    remaining = min(available, max(0, limit-len(mine))) if phase == 'open' else 0
    out = dict(now=now, start=START, end=END, enabled=enabled, phase=phase, owner=owner,
               limit=limit, remaining=remaining, history=[_public(r) for r in mine])
    # Customers see only their own entitlements and whether gifts remain.
    if owner:
        out['available'] = available
        if rid is None:
            out['inventory'] = _inventory(taken)
    if prior:
        out['result'] = _public(prior)
    return out


def handle(engine, actor, data, *, owner=False, enabled=False, stack_gifts=False):
    """actor is the verified CID, or None for public stock only. No identity from data."""
    require(actor is None or type(actor) is str and canonical_id(actor) == actor, 'session', 401)
    require(type(owner) is bool and type(enabled) is bool, 'invalid', 400)
    require(type(data) is dict and data.get('op') in ('status','spin','winners','claim'), 'invalid', 400)
    op = data['op']
    extra = {'requestId'} if op == 'spin' else {'id'} if op == 'claim' else set()
    require(set(data)-{'proof'} == {'op'}|extra, 'invalid', 400)
    for field in extra:
        require(type(data[field]) is str and _TOKEN.fullmatch(data[field]), 'invalid', 400)
    require(actor or (op == 'status' and not owner), 'session', 401)
    db = engine.db
    require(db, 'offline', 503)
    if op in ('winners', 'claim'):
        require(owner, 'forbidden', 403)
        # Old tabs may still send a manual redemption. Only a verified Stack
        # handoff can mark physical awards delivered. Coupons live in My codes.
        require(op != 'claim', 'stack_only')
        with db.tx() as tx:
            rows = tx.rows('SELECT * FROM scma_ny2027_spin_d2 ORDER BY at DESC,id')
            return dict(owner=True, inventory=_inventory({r['slot'] for r in rows}),
                        winners=[dict(_public(r), cid=r['cid']) for r in rows])
    rid = data.get('requestId')
    with db.tx() as tx:
        cached = _draw(tx, db.now(), actor, rid, owner, enabled, stack_gifts=stack_gifts)
    if cached is not None:
        return cached
    limit = _limit(engine, actor)
    # Recheck the time, idempotency and stock inside a new transaction after
    # external reads. Never lock the wallet or auction ledger across HTTP.
    with db.tx() as tx:
        require(engine.db is db, 'offline', 503)
        result = _draw(tx, db.now(), actor, rid, owner, enabled, limit or 1, stack_gifts=stack_gifts)
        if limit is None and result['phase'] == 'open' and len(result['history']) < 2:
            result['paymentPending'] = True
        return result
