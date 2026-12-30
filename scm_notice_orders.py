"""Customer order notifications from existing Sapo reads and the local parcel ledger.

No network calls, checkout or fulfillment writes. Store only the account binding,
order number, verified milestones and tracking numbers. A manual fulfillment is
not proof that a parcel was handed off or delivered.
"""
import re

from scm_evidence import canonical_id, instant
from scm_partner_orders import _delivery
from scm_partner_stack import buyer
import scm_shipping_orders as feed

SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_notice_order(
 oid TEXT PRIMARY KEY, cid TEXT NOT NULL, label TEXT NOT NULL, touched INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS scma_notice_customer ON scma_notice_order(cid,touched);
CREATE INDEX IF NOT EXISTS scma_notice_expire ON scma_notice_order(touched);
CREATE TABLE IF NOT EXISTS scma_notice_step(
 oid TEXT NOT NULL REFERENCES scma_notice_order(oid) ON DELETE CASCADE,
 stage TEXT NOT NULL, tracking TEXT NOT NULL, at INTEGER NOT NULL,
 PRIMARY KEY(oid,stage,tracking));
CREATE INDEX IF NOT EXISTS scma_notice_requests ON scma_shipment(customer,started);
CREATE INDEX IF NOT EXISTS scma_notice_ship_log ON scma_ship_event(shipment,at);
CREATE INDEX IF NOT EXISTS scma_notice_pickup ON scma_stack_event(seller,oid,origin,at);
CREATE INDEX IF NOT EXISTS scma_notice_wins ON scma_winpay(cid,paid_at)
"""

ORDERS = '/account/orders'
STACK = '/dau-gia?kho=1'
WINDOW = 90 * 86400
LIMIT = 200
TRACK = re.compile(r'[A-Za-z0-9][A-Za-z0-9./_-]{2,63}')
NUMBER = re.compile(r'#?[a-zA-Z_-]{0,8}[0-9]{1,22}')
_ORDER = {
    'created': 'Đặt hàng thành công',
    'paid': 'Đã xác nhận thanh toán',
    'partial': 'Đã thanh toán một phần',
    'cancelled': 'Đơn hàng đã hủy',
    'refunded': 'Đã hoàn tiền',
    'partial_refund': 'Đã hoàn một phần tiền',
    'closed': 'Đơn hàng đã đóng',
    'partial_ship': 'Đã xử lý một phần đơn hàng',
    'fulfilled': 'Đơn hàng đã được xử lý',
}
_PARCEL = {
    'label': 'Đã có mã vận đơn',
    'transit': 'Đang vận chuyển',
    'last_mile': 'Đang giao đến bạn',
    'delivered': 'Giao hàng thành công',
    'returning': 'Đang chuyển hoàn',
    'returned': 'Đã hoàn hàng',
    'cancelled': 'Vận đơn đã hủy',
}
_REQUEST = {
    'start': 'Đã tạo yêu cầu gửi hàng',
    'paid': 'Đã thanh toán phí vận chuyển',
    'acceptShip': 'SCM đã tiếp nhận yêu cầu gửi hàng',
    'cancelled': 'Đã hủy yêu cầu gửi hàng',
}
_PICKUP = {
    'requestPickup': 'Đã hẹn nhận hàng',
    'cancelPickup': 'Đã hủy hẹn nhận hàng',
    'releaseStack': 'Đã nhận hàng tại kho',
}


def _label(value, oid):
    text = str(value or '')
    return '#' + (text.lstrip('#') if NUMBER.fullmatch(text) else oid)


def _stamp(value, created, now, default):
    at = int(instant(value))
    return at if created <= at <= now else default


def _parcels(o, oid, created, now, updated):
    records = o.get('fulfillments')
    if records is True:  # Sanitized scm_shipping_orders._project result.
        tracking, stage = o.get('_tracking'), o.get('_stage')
        if isinstance(tracking, str) and TRACK.fullmatch(tracking):
            yield stage if stage in _PARCEL else 'label', tracking, updated
    elif isinstance(records, list):
        for item in records:
            if not isinstance(item, dict) or (item.get('order_id') is not None
                    and canonical_id(item.get('order_id')) != oid):
                continue
            single = dict(fulfillments=[item])
            if item.get('status') in ('cancelled', 'canceled', 'voided'):
                stage = 'cancelled'
                single = dict(fulfillments=[dict(item, status='')])
            else:
                stage = feed.shipment_stage(single) or 'label'
                if stage == 'transit' and (item.get('shipment_status') or
                        item.get('delivery_status') or item.get('status')) == 'out_for_delivery':
                    stage = 'last_mile'
            tracking = feed._tracking(single)
            if tracking:
                stamp = item.get('created_on') if stage == 'label' else item.get('modified_on')
                yield stage, tracking, _stamp(stamp, created, now, updated)


def _milestones(o, oid, created, now, fallback):
    updated = _stamp(o.get('modified_on'), created, now, fallback)
    yield 'created', '', created
    status = o.get('financial_status')
    cancelled = bool(o.get('cancelled_on')) or status == 'voided'
    if status == 'paid' and not cancelled:
        at = _stamp(o.get('paid_on') or o.get('_receipt_at'), created, now, updated)
        yield 'paid', '', at
        if _delivery(o) == 'stack':
            yield 'stack', '', at
    elif status in ('refunded', 'partially_refunded', 'partially_paid'):
        yield {'refunded': 'refunded', 'partially_refunded': 'partial_refund',
               'partially_paid': 'partial'}[status], '', updated
    if cancelled:
        yield 'cancelled', '', _stamp(o.get('cancelled_on'), created, now, updated)
        return
    parcels = list(_parcels(o, oid, created, now, updated))
    yield from parcels
    if o.get('fulfillment_status') in ('partial', 'partially_fulfilled'):
        yield 'partial_ship', '', updated
    elif not parcels and o.get('fulfillment_status') == 'fulfilled':
        yield 'fulfilled', '', updated
    if o.get('closed_on'):
        yield 'closed', '', _stamp(o['closed_on'], created, now, updated)


def _observe(tx, o, now, cutoff):
    if not isinstance(o, dict) or o.get('source_name') != 'web' or o.get('currency') != 'VND' or o.get('test'):
        return
    oid, cid = canonical_id(o.get('id')), buyer(o)
    if not oid or ('customer' not in o and 'customer_id' not in o):
        return
    # Some narrow projections carry a customer object with no identity fields.
    # This is not evidence that an account has been detached.
    if 'customer_id' not in o and isinstance(o.get('customer'), dict) and 'id' not in o['customer']:
        return
    old = tx.one('SELECT cid FROM scma_notice_order WHERE oid=?', oid)
    if old and old['cid'] != cid:
        # A detached, changed or contradictory owner invalidates the history.
        # A stale response on a different worker cannot restore it.
        if old['cid']:
            tx.do("UPDATE scma_notice_order SET cid='',label='',touched=? WHERE oid=?", now, oid)
            tx.do('DELETE FROM scma_notice_step WHERE oid=?', oid)
        return
    if not cid:
        return
    created = int(instant(o.get('created_on')))
    lines = o.get('line_items')
    if not 0 < created <= now or not isinstance(lines, list) or not any(
            isinstance(line, dict) and line.get('requires_shipping', True) is True
            and not line.get('gift_card') and not str(line.get('sku') or '').strip().upper().startswith(feed._SERVICE)
            for line in lines):
        return
    # Use first observation for changes without a time, never re-date an old
    # order to the deployment date on initial backfill.
    steps = [step for step in _milestones(o, oid, created, now, now if old else created)
             if step[2] >= cutoff]
    if not steps:
        return
    latest = max(step[2] for step in steps)
    if not old:
        label = _label(o.get('name') or o.get('order_number'), oid)
        tx.do('INSERT INTO scma_notice_order VALUES(?,?,?,?)', oid, cid, label, latest)
    for stage, tracking, at in steps:
        inserted = tx.do('INSERT OR IGNORE INTO scma_notice_step VALUES(?,?,?,?)',
                         oid, stage, tracking.upper(), at)
        if old and inserted.rowcount:
            tx.do('UPDATE scma_notice_order SET touched=MAX(touched,?) WHERE oid=?', at, oid)


def observe(db, batch):
    """Capture only verified server-side Sapo data. Do not call with client input."""
    now = db.now()
    cutoff = now - WINDOW
    with db.tx() as tx:
        tx.do('DELETE FROM scma_notice_order WHERE touched<?', cutoff)
        for o in batch:
            try:
                _observe(tx, o, now, cutoff)
            except (AttributeError, ValueError, TypeError, OverflowError):
                # A malformed upstream row must not mask the rest of the batch.
                continue


def collect(tx, customer_id, since):
    """Build the feed inside the caller's existing transaction."""
    cid = canonical_id(customer_id)
    if cid != customer_id or not cid:
        return []
    events = {}

    def add(key, at, kind, title, body, target=ORDERS):
        if at >= since and key not in events:
            events[key] = dict(key=key, at=at, kind=kind, title=title, body=body, target=target)

    def parcel(stage, code, at, target=ORDERS):
        if isinstance(code, str) and TRACK.fullmatch(code) and stage in _PARCEL:
            code = code.upper()
            numbers = sorted(labels.get(code, ()))
            detail = 'Mã vận đơn ' + code
            if numbers:
                orders = 'Đơn ' + ', '.join(numbers) if len(numbers) <= 3 else f'{len(numbers)} đơn hàng'
                detail = orders + ' · ' + detail
            add('parcel:' + code + ':' + stage, at, 'shipping', _PARCEL[stage], detail, target)

    rows = tx.rows("""SELECT o.oid,o.label,s.at,s.stage,s.tracking
         FROM scma_notice_order o JOIN scma_notice_step s ON s.oid=o.oid
         WHERE o.cid=? AND o.touched>=? AND s.at>=? ORDER BY s.at DESC,o.oid DESC,
             CASE WHEN s.stage='created' THEN 1 ELSE 0 END,s.stage,s.tracking LIMIT ?""",
             cid, since, since, LIMIT * 2)
    labels = {}
    for r in rows:
        if r['tracking']:
            labels.setdefault(r['tracking'], set()).add(r['label'])
    for r in rows:
        stage, at = r['stage'], r['at']
        key = 'order:' + r['oid'] + ':' + stage
        if r['tracking']:
            parcel(stage, r['tracking'], at)
        elif stage == 'stack':
            add(key, at, 'shipping', 'Đã chọn Keep Stack', 'Đơn ' + r['label'] + ' · Gom hàng để gửi sau', STACK)
        elif stage in _ORDER:
            add(key, at, 'order', _ORDER[stage], 'Đơn ' + r['label'])

    # One paid receipt may settle several auctions. Only the master stores
    # the numeric Sapo ID. An owner-approved receipt can precede the web feed.
    for r in tx.rows("""SELECT w.oid,w.paid_at,o.label FROM scma_winpay w
         JOIN scma_sale s ON s.lot=w.lot AND s.leader=w.cid AND s.status='paid'
         LEFT JOIN scma_notice_order o ON o.oid=w.oid
         WHERE w.cid=? AND w.state='paid' AND w.paid_at>=? AND (o.cid IS NULL OR o.cid=w.cid)
         AND instr(w.oid,':')=0 ORDER BY w.paid_at DESC,w.oid DESC LIMIT ?""", cid, since, LIMIT):
        if canonical_id(r['oid']):
            add('order:' + r['oid'] + ':paid', r['paid_at'], 'order', _ORDER['paid'],
                'Đơn ' + r['label'] if r['label'] else 'Đơn đấu giá', ORDERS)

    # Distinct label and handoff. Several Sapo orders or Stack requests can
    # travel together. A tracking number receives only one notice per stage.
    for r in tx.rows("""SELECT p.sent,p.tracking,d.created,d.tracking AS booked
         FROM scma_pack p LEFT JOIN scma_spx_direct d ON d.pack=p.id AND d.state='booked'
         LEFT JOIN scma_notice_order o ON o.oid=p.anchor
         WHERE p.customer=? AND (o.cid IS NULL OR o.cid=p.customer)
           AND (p.sent>=? OR d.created>=?)
         ORDER BY COALESCE(p.sent,d.created) DESC,p.id LIMIT ?""", cid, since, since, LIMIT):
        if r['booked']:
            parcel('label', r['booked'], r['created'])
        if r['sent']:
            parcel('transit', r['tracking'], r['sent'])
    for r in tx.rows("""SELECT b.tracking,b.at FROM scma_notice_order o
         JOIN scma_outbound b ON b.oid=o.oid WHERE o.cid=? AND b.at>=?
         UNION ALL SELECT d.tracking,d.shipped FROM scma_notice_order o
         JOIN scma_direct d ON d.oid=o.oid JOIN scma_partner_dispatch i
         ON i.cid=d.cid AND i.oid=d.oid AND i.fingerprint=d.fingerprint AND i.state='sent'
         WHERE o.cid=? AND d.shipped>=? ORDER BY 2 DESC,1 LIMIT ?""", cid, since, cid, since, LIMIT * 2):
        parcel('transit', r['tracking'], r['at'])

    for r in tx.rows("""SELECT h.id,h.n,h.tracking,e.action,e.at FROM scma_shipment h
         JOIN scma_ship_event e ON e.shipment=h.id
         WHERE h.customer=? AND e.at>=? AND e.action IN ('start','paid','acceptShip','cancelled','sendShip')
         ORDER BY e.at DESC,h.id LIMIT ?""", cid, since, LIMIT):
        if r['action'] == 'sendShip':
            parcel('transit', r['tracking'], r['at'], STACK)
        else:
            add('stack:' + r['id'] + ':' + r['action'], r['at'], 'shipping', _REQUEST[r['action']],
                'Keep Stack · ' + str(r['n']) + ' mục', STACK)
    for r in tx.rows("""SELECT k.oid,k.number,e.at,e.action FROM scma_partner_stack k
         JOIN scma_stack_event e ON e.seller=k.seller AND e.origin=k.origin AND e.oid=k.oid
         LEFT JOIN scma_notice_order o ON o.oid=substr(k.oid,1,instr(k.oid||':',':')-1)
         WHERE k.customer=? AND k.valid=1 AND e.at>=? AND (o.cid IS NULL OR o.cid=k.customer)
           AND e.action IN ('requestPickup','cancelPickup','releaseStack')
         ORDER BY e.at DESC,k.oid LIMIT ?""", cid, since, LIMIT):
        oid = canonical_id(r['oid'].partition(':')[0])
        if oid:
            add('pickup:' + oid + ':' + r['action'] + ':' + str(r['at']), r['at'], 'shipping',
                _PICKUP[r['action']], 'Keep Stack · Đơn ' + _label(r['number'], oid), STACK)
    return list(events.values())
