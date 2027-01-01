"""SCM 01/01/2027. Immutable prize slots and account history in the shop ledger.

The caller verifies the signed Sapo account/manager and the launch gate. Customer
and order data is read from the shop only, never from a browser or order form.
"""
from datetime import datetime, timedelta, timezone
import re
import secrets

from scm_evidence import canonical_id, instant, vnd
from scm_identity import Stop, require
from scm_partner_stack import buyer


VN = timezone(timedelta(hours=7))
START = int(datetime(2027, 1, 1, tzinfo=VN).timestamp())
END = START + 86400
CAPACITY = 200
STOCK = {'box': 1, 'packs': 2, 'top': 10}
STOCK['v10'] = CAPACITY - sum(STOCK.values())
SLOTS = tuple(prize for prize, count in STOCK.items() for _ in range(count))
_TOKEN = re.compile('[0-9a-f]{32}')
_SERVICES = ('SCM-WIN-SHIP-', 'SCM-AUCTION-HOLD', 'SCM-TOPUP', 'SCM-DEPOSIT',
             'SCM-HOLD', 'SCMA-WIN-', 'SCM-WALLET-', 'SCM-THU-COC-', 'SCM-QR-RIENG-')

# SQLite keeps the original CHECK constraint on CREATE IF NOT EXISTS.
# Version the award and voucher tables together, leaving preview data intact.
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
 UNIQUE(cid,attempt), UNIQUE(cid,request_id))
"""


def init(db):
    with db.tx() as tx:
        tx.do(SCHEMA)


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
    lines = order.get('line_items')
    return type(lines) is list and any(
        type(item) is dict and item.get('requires_shipping') is True
        and type(item.get('quantity')) is int and item['quantity'] > 0
        and not item.get('gift_card') and not item.get('refunded_quantity')
        and not str(item.get('sku') or '').strip().upper().startswith(_SERVICES)
        for item in lines)


def _paid(api, client, cid, order, oid, now):
    if order.get('source_name') != 'web' or order.get('financial_status') != 'paid':
        return False
    customer = order.get('customer')
    if (order.get('customer_id') is not None or
            type(customer) is dict and customer.get('id') is not None) and buyer(order) != cid:
        return False
    # Sapo summaries can omit paid_on for QR sales. When even the full order
    # lacks it, verify payment using a successful, matching Sapo receipt.
    if not buyer(order) or not order.get('paid_on'):
        if order.get('cancelled_on') or order.get('refunds') or order.get('test'):
            return False
        order = api.read(client,'orders/'+oid+'.json')['order']
        require(type(order) is dict and canonical_id(order.get('id')) == oid, 'orders_unavailable', 503)
    if not _candidate(order, cid, now):
        return False
    paid = order.get('paid_on')
    if not paid:
        rows = api.read(client,'orders/'+oid+'/transactions.json')['transactions']
        if type(rows) is not list or not all(
                type(r) is dict and canonical_id(r.get('order_id')) == oid and canonical_id(r.get('id'))
                and not r.get('test') and r.get('kind') in ('sale','capture','authorization')
                and r.get('status') in ('success','pending','failure','error') for r in rows):
            return False
        sales = [r for r in rows if r['kind'] in ('sale','capture') and r['status'] in ('success','pending')]
        if (len(sales) != 1 or sales[0]['status'] != 'success' or sales[0].get('currency') != 'VND'
                or vnd(sales[0].get('amount')) != vnd(order['total_price'])):
            return False
        paid = sales[0].get('created_on')
    return instant(order['created_on']) <= instant(paid) < now + 1


def _purchase(api, client, cid, now, empty_account=False):
    # This shop can return [] for an unsupported filter, or ignore the filter.
    # Always check actual customer IDs and follow every page until a match.
    page_size = 100
    seen = set()
    params = {'customer_id': cid}
    page = 1
    while True:
        orders = api.read(client,'orders.json',page=page,limit=page_size,**params)['orders']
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
            created = instant(customer.get('created_on') or customer.get('created_at'))
            # New registrations can use a free turn, then qualify for a
            # second one. A same-day purchase never grants three turns.
            new = START <= created < min(now+1, END)
            if _purchase(api, client, cid, now, new and str(customer.get('orders_count')) == '0'):
                return 2
            require(0 < created < now+1, 'account', 403)
            return int(new)
    except Stop:
        raise
    except Exception:
        raise Stop('orders_unavailable', 503) from None


def _public(row):
    return dict(id=row['id'], prize=row['prize'], at=row['at'], claimed=row['claimed_at'] is not None)


def _phase(now, enabled, available):
    if now >= END:
        return 'ended'
    if not enabled:
        return 'disabled'
    if now < START:
        return 'upcoming'
    return 'open' if available else 'soldout'


def _draw(tx, now, cid, rid, owner, enabled, limit=None):
    # Only the SQLite shop ledger supports this campaign. Under the same
    # write lock as the draw, refuse to start a second pool if version 1
    # unexpectedly awarded anything. Never reset an existing prize history.
    if tx.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='scma_ny2027_spin'"):
        require(not tx.one('SELECT 1 FROM scma_ny2027_spin LIMIT 1'), 'offline', 503)
    mine = tx.rows('SELECT * FROM scma_ny2027_spin_v2 WHERE cid=? ORDER BY attempt',cid) if cid else []
    prior = next((row for row in mine if row['request_id'] == rid), None)
    taken = {row['slot'] for row in tx.rows('SELECT slot FROM scma_ny2027_spin_v2')}
    available = len(SLOTS) - len(taken)
    phase = _phase(now, enabled, available)
    if rid and not prior:
        require(phase == 'open', phase)
        require(len(mine) < 2, 'spent')
    # Only contact Sapo for a signed participant who may still be able to
    # spin. A lost response can always be replayed, even after midnight.
    if limit is None:
        if cid and not owner and phase == 'open' and not prior and (not mine or mine[-1]['granted'] < 2):
            return None
        limit = mine[-1]['granted'] if mine else 0
    elif mine:
        limit = max(limit, mine[-1]['granted'])
    if rid and not prior:
        require(limit, 'ineligible')
        require(len(mine) < limit, 'spent')
        # Ledger.tx serializes the last count, the draw and the insert. No
        # reroll on refresh, retries, a network timeout or a voucher failure.
        slot = secrets.choice([i for i in range(1, len(SLOTS)+1) if i not in taken])
        reward = secrets.token_hex(16)
        tx.do("""INSERT INTO scma_ny2027_spin_v2(slot,id,cid,request_id,attempt,granted,prize,at)
                 VALUES(?,?,?,?,?,?,?,?)""",
              slot,reward,cid,rid,len(mine)+1,limit,SLOTS[slot-1],now)
        prior = tx.one('SELECT * FROM scma_ny2027_spin_v2 WHERE id=?', reward)
        mine.append(prior)
        available -= 1
        phase = _phase(now, enabled, available)
    remaining = min(available, max(0, limit-len(mine))) if phase == 'open' else 0
    out = dict(now=now, start=START, end=END, enabled=enabled, phase=phase, owner=owner,
               limit=limit, remaining=remaining, history=[_public(r) for r in mine])
    # Customers see only their own entitlements and whether gifts remain.
    if owner:
        out['available'] = available
    if prior:
        out['result'] = _public(prior)
    return out


def handle(engine, actor, data, *, owner=False, enabled=False):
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
        with db.tx() as tx:
            if op == 'claim':
                row = tx.one('SELECT prize FROM scma_ny2027_spin_v2 WHERE id=?',data['id'])
                require(row, 'invalid', 400)
                tx.do("""UPDATE scma_ny2027_spin_v2 SET claimed_at=?,claimed_by=?
                         WHERE id=? AND claimed_at IS NULL""", db.now(), actor, data['id'])
            rows = tx.rows('SELECT * FROM scma_ny2027_spin_v2 ORDER BY at DESC,id')
            return dict(owner=True, winners=[dict(_public(r), cid=r['cid']) for r in rows])
    rid = data.get('requestId')
    with db.tx() as tx:
        cached = _draw(tx, db.now(), actor, rid, owner, enabled)
    if cached is not None:
        return cached
    limit = _limit(engine, actor)
    # Recheck the time, idempotency and stock inside a new transaction after
    # external reads. Never lock the wallet or auction ledger across HTTP.
    with db.tx() as tx:
        require(engine.db is db, 'offline', 503)
        return _draw(tx, db.now(), actor, rid, owner, enabled, limit)
