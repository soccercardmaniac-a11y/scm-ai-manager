"""Copy one confirmed SPX label to the physical Sapo Web receipts.

Only the server's sealed parcel can enqueue these writes. Sapo Web's manual
fulfillment can mark the receipt fulfilled immediately. It must never be used
to infer physical handoff, delivery or eligibility for partner payouts.
See https://support.sapo.vn/fulfillment/ (custom tracking URL and company).
"""
import hashlib
import json
from queue import Empty, Full, Queue
import re
import time

import httpx
from scm_partner_orders import _delivery, _needs_time, _qr_time
import scm_partner_stack as stack
import scm_notices
import scm_shipping_orders as feed
from scm_evidence import canonical_id, instant, vnd
from scm_identity import ADMIN, Stop, require
from scm_winpay import provider_id
import scm_ny_stack as gifts


SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_sapo_ship_sync(
 oid TEXT PRIMARY KEY, pack TEXT NOT NULL REFERENCES scma_pack(id),
 label TEXT NOT NULL, tracking TEXT NOT NULL, fingerprint TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('pending','synced','review')), reason TEXT NOT NULL,
 attempted INTEGER NOT NULL DEFAULT 0, checks INTEGER NOT NULL DEFAULT 0,
 due BIGINT NOT NULL, updated BIGINT NOT NULL);
CREATE INDEX IF NOT EXISTS scma_sync_due ON scma_sapo_ship_sync(state,due);
CREATE INDEX IF NOT EXISTS scma_sync_tracking ON scma_sapo_ship_sync(tracking);
CREATE INDEX IF NOT EXISTS scma_sync_pack ON scma_sapo_ship_sync(pack);
CREATE TABLE IF NOT EXISTS scma_sapo_sync_source(
 pack TEXT PRIMARY KEY REFERENCES scma_pack(id), oid TEXT NOT NULL, tracking TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS scma_sync_recent ON scma_pack(started,id);
CREATE INDEX IF NOT EXISTS scma_spx_confirm ON scma_pack_event(pack,action,at)
"""
CARRIER = 'SPX Express'
_BACKOFF = (3, 9, 30, 90, 240)
# Validate recent writes quickly, then spread out read-only drift checks.
# All retries after an attempted POST, including HTTP 429, are strictly GETs.
_WATCH = 3*86400


def _audit_delay(age, state):
    if age < 60:return 20
    if age < 300:return 90
    if state=='review' and age < 3600:return 300
    if age < 3600:return 900
    return 21600


def status(tx, pack):
    items = tx.rows("""SELECT label AS "order",state,reason FROM scma_sapo_ship_sync
        WHERE pack=? ORDER BY oid""", pack)
    return dict(total=len(items), items=items, **{
        state: sum(item['state'] == state for item in items)
        for state in ('synced','pending','review')})


def _label(o, oid):
    s = str(o.get('name') or o.get('order_number') or '').lstrip('#')
    return '#' + (s if re.fullmatch('[a-zA-Z_-]{0,8}[0-9]{1,22}', s) else oid)


def _reserved(tx, pack, customer):
    """An order can have several internal lots. Never fulfill a subset as a whole."""
    counts = {}
    for item in tx.rows("SELECT item FROM scma_pack_item WHERE pack=?", pack):
        key = item['item']
        if key.startswith('o'):
            counts[key[1:]] = None    # SCM only offers a full immediate order.
        if key.startswith('k'):
            r = tx.one('SELECT * FROM scma_partner_stack WHERE token=?', key[1:])
            require(r and r['customer'] == customer and r['valid'] and
                    r['state'] == 'kept' and stack.ready(tx, r), 'changed')
            if gifts.is_gift(r['oid']):
                gifts.verify(tx,r)
                continue
            oid = provider_id(r['oid'])
            counts[oid] = counts.get(oid, 0) + sum(i['quantity'] for i in json.loads(r['lines']))
    return counts


def _seal(o, oid, customer, *, anchor=False):
    """Bind Sapo line IDs, not SKU, display order number, or a client projection."""
    require(canonical_id(o['id']) == oid and stack.buyer(o) == customer
            and o['currency'] == 'VND' and o['source_name'] == 'web' and not o.get('test')
            and o['financial_status'] == 'paid' and o['cancelled_on'] is None
            and not o.get('refunds') and vnd(o['total_price']) > 0, 'changed')
    paid = instant(o.get('paid_on') or o.get('_receipt_at'))
    require(0 < instant(o.get('created_on')) <= paid, 'changed')
    method = _delivery(o)
    require(method in ('ship','stack') and type(o['line_items']) is list and o['line_items'], 'changed')
    lines = {}
    for line in o['line_items']:
        lid = canonical_id(line.get('id'))
        require(lid and lid not in lines and line['requires_shipping'] is True and not line.get('gift_card')
                and type(line['quantity']) is int and line['quantity'] > 0
                and (anchor or line.get('fulfillment_service') in (None,'','manual'))
                and canonical_id(line.get('variant_id')) and vnd(line.get('price')) >= 0, 'changed')
        lines[lid] = [line['quantity'], str(line['variant_id']), str(line.get('product_id')),
                      line.get('sku'), vnd(line['price'])]
    # Only hash the original receipt destination. Edits for this specific
    # carrier label need not overwrite the address on the customer's orders.
    address = o.get('shipping_address') or {}
    recipient = [address.get(k) or address.get(k+'_name') for k in
                 ('name','full_name','last_name','first_name','phone','address1','address2','ward','district','city','province')]
    evidence = [customer,oid,method,recipient,vnd(o['total_price']),vnd(o.get('total_discounts',0)),
                vnd(o['shipping_lines'][0]['price']),paid,lines]
    return hashlib.sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()


def _open(o):
    require(o['fulfillment_status'] in feed._OPEN and o['closed_on'] is None
            and not o.get('fulfillments'), 'partial')
    for line in o['line_items']:
        require(line.get('fulfillment_status') in feed._OPEN and not line.get('fulfilled_quantity')
                and line.get('fulfillable_quantity',line['quantity']) == line['quantity'], 'partial')


def enqueue(tx, pack, customer, orders, tracking, now, *, integrated_anchor=None):
    """Called inside the transaction recording the SPX label, before releasing Stack.

    A missing line ID or an incomplete order is a reconciliation problem, not
    permission to discard a successful external booking and create another.
    """
    require(canonical_id(customer) == customer and type(orders) is dict and orders
            and all(canonical_id(k) == k for k in orders)
            and type(tracking) is str and re.fullmatch('[A-Z0-9][A-Z0-9-]{3,49}',tracking), 'invalid')
    require(tx.one('SELECT 1 FROM scma_pack WHERE id=? AND customer=? AND (tracking IS NULL OR tracking=?)',
                   pack, customer, tracking), 'changed')
    if integrated_anchor:
        # The caller has verified a full live booking against the signed reservation.
        # The original SPX order belongs to Sapo. It is never a POST target.
        require(integrated_anchor in orders and tx.one("""SELECT 1 FROM scma_pack p
                WHERE p.id=? AND p.anchor=? AND NOT EXISTS
                (SELECT 1 FROM scma_spx_direct WHERE pack=p.id)""",pack,integrated_anchor),'changed')
    old = tx.rows('SELECT oid,tracking FROM scma_sapo_ship_sync WHERE pack=?',pack)
    if old:
        require({r['oid'] for r in old} == set(orders) and all(r['tracking']==tracking for r in old), 'changed')
        return status(tx,pack)
    require(not tx.one('SELECT 1 FROM scma_sapo_ship_sync WHERE tracking=?', tracking), 'duplicate')
    if integrated_anchor:
        # Preserve the genuine carrier source even if the older staff event
        # falls out of retention. The source is never posted as a manual order.
        tx.do('INSERT INTO scma_sapo_sync_source(pack,oid,tracking) VALUES(?,?,?)',
              pack,integrated_anchor,tracking)
    try:
        counts = _reserved(tx, pack, customer)
        require(set(counts) == set(orders), 'partial')
    except (Stop,ValueError,KeyError,TypeError):
        counts = {}
    for oid,o in orders.items():
        anchor = oid == integrated_anchor
        reason = fingerprint = ''
        try:
            require(oid in counts, 'partial')
            fingerprint = _seal(o,oid,customer,anchor=anchor)
            _open(o)
            require(counts[oid] is None or counts[oid] == sum(i['quantity'] for i in o['line_items']), 'partial')
            require((counts[oid] is None) == (_delivery(o) == 'ship'), 'changed')
        except Stop as exc:
            reason = exc.reason
        except (TypeError,KeyError,ValueError,AttributeError):
            reason = 'changed'
        require(not tx.one('SELECT 1 FROM scma_sapo_ship_sync WHERE oid=?',oid), 'duplicate')
        # A count or line mismatch at sealing can never be repaired by
        # observing somebody else's later full-order fulfillment.
        if reason:fingerprint=''
        state = 'review' if reason else 'synced' if anchor else 'pending'
        tx.do("""INSERT INTO scma_sapo_ship_sync
              (oid,pack,label,tracking,fingerprint,state,reason,due,updated) VALUES(?,?,?,?,?,?,?,?,?)""",
              oid,pack,_label(o,oid),tracking,fingerprint,state,reason,
              now if state=='pending' else now+_audit_delay(0,state),now)
    return status(tx,pack)


def _observed(api, client, row, *, anchor=False, engine=None):
    oid, code = row['oid'], row['tracking']
    o = api.read(client, 'orders/'+oid+'.json')['order']
    if _needs_time(o):
        o['_receipt_at'] = _qr_time(api,client,oid,o)
    require(_seal(o,oid,row['customer'],anchor=anchor) == row['fingerprint'], 'changed')
    if o.get('fulfillments') is None or (o.get('fulfillments')==[] and o.get('fulfillment_status')=='fulfilled'):
        o['fulfillments'] = api.read(client,'orders/'+oid+'/fulfillments.json')['fulfillments']
    require(type(o['fulfillments']) is list, 'changed')
    if engine is not None:
        scm_notices.observe(engine,[o])
    if not o['fulfillments']:
        require(not anchor, 'wrong_tracking')
        _open(o)
        return o
    require(feed._tracking(o).upper() == code, 'wrong_tracking')
    f = o['fulfillments'][0]
    require(feed.shipment_stage(o) not in ('cancelled','returning','returned'),'changed')
    require(f.get('status') in ('pending','open','success','in_transit','fulfilled',
                                 'out_for_delivery','picked_up','delivered')
            and (anchor or f.get('service') in (None,'','manual')) and
            (f.get('order_id') is None or canonical_id(f['order_id']) == oid)
            and feed.tracking_url(code,feed._carrier(o)), 'wrong_tracking')
    require(o['fulfillment_status'] in (*feed._OPEN,'fulfilled'), 'partial')
    if f.get('line_items'):
        sent=f['line_items']
        require(type(sent) is list and len(sent)==len(o['line_items']) and
                all(type(x) is dict and type(x.get('quantity')) is int and x['quantity']>0 for x in sent),'partial')
        # Integrations may return a fulfillment-row id distinct from the
        # original order line. Explicit order-line ids take precedence.
        def units(lines,field):
            return sorted((str(x.get(field)),x['quantity']) for x in lines)
        if any('line_item_id' in x for x in sent):
            require(units(sent,'line_item_id')==units(o['line_items'],'id'),'partial')
        elif not anchor or not all(x.get('variant_id') for x in sent):
            require(units(sent,'id')==units(o['line_items'],'id'),'partial')
        if any(x.get('variant_id') for x in sent):
            require(units(sent,'variant_id')==units(o['line_items'],'variant_id'),'partial')
    else:
        require(o['fulfillment_status']=='fulfilled', 'partial')
    return None  # Exact external tracking already attached. No PUT and no POST.


def _post(client, oid, o, tracking):
    # An explicit manual fulfillment records existing external tracking only.
    # No Sapo carrier, payment, product, stock adjustment or completion API.
    fulfillment = dict(service='manual', tracking_company=CARRIER, tracking_number=tracking,
        tracking_url=feed.tracking_url(tracking,CARRIER), notify_customer=False,
        line_items=[dict(id=int(i['id']),quantity=i['quantity']) for i in o['line_items']])
    response = client.post(ADMIN+'orders/'+oid+'/fulfillments.json',
                           json={'fulfillment':fulfillment}, timeout=8)
    if response.status_code in (401,403):
        return 'sapo_access'
    if 400 <= response.status_code < 500 and response.status_code not in (408,429):
        return 'sapo_refused'
    return 'sapo_unknown'


def _process(engine, row):
    db,api = engine.db,engine.provider
    oid,check = row['oid'],row['checks']
    reason = 'sapo_unknown' if row['attempted'] else 'sapo_unavailable'
    if not row['fingerprint']:
        return 'review',row['reason'] or 'changed'
    try:
        require(row['proven'], 'wrong_tracking')
        with api.client() as c:
            # Integrated anchors are always read-only. Never downgrade an
            # unavailable or cancelled carrier label into an external number.
            source=row.get('source')
            if source and source['oid']==oid:
                _observed(api,c,row,anchor=True,engine=engine)
                return 'synced',''
            o = _observed(api,c,row,engine=engine)
            if o and row['state']!='pending':
                return 'review',row['reason'] or 'wrong_tracking'
            if source and (not o or not row['attempted']):
                _observed(api,c,source,anchor=True,engine=engine)
            if not o:
                return 'synced',''
            if not row['attempted']:
                # Durable fence BEFORE the network call. A timeout, worker crash,
                # or a delayed Sapo response can only lead to more reads.
                with db.tx() as tx:
                    require(engine.db is db and tx.do("""UPDATE scma_sapo_ship_sync SET attempted=1
                        WHERE oid=? AND pack=? AND tracking=? AND fingerprint=?
                        AND checks=? AND state='pending' AND attempted=0""",
                        oid,row['pack'],row['tracking'],row['fingerprint'],check).rowcount == 1, 'changed')
                reason = 'sapo_unknown'
                reason = _post(c,oid,o,row['tracking'])
                if not _observed(api,c,row,engine=engine):
                    return 'synced',''
    except Stop as exc:
        return 'review',exc.reason
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (401,403):
            return 'review','sapo_access'
    except Exception:
        # Provider errors may contain addresses, credentials, or response
        # bodies. Never persist or send the exception back to a staff screen.
        pass
    if row['state']=='review':
        return 'review',row['reason']
    if row['state']=='synced':
        # A temporary read outage is not proof a confirmed label was removed.
        return 'synced',''
    if reason=='sapo_unavailable' and not row['attempted'] and db.now()-row['started']<86400:
        # A provider read outage before any write must not strand an
        # otherwise eligible order. Keep verifying the fresh, pinned pair.
        return 'pending',reason
    if reason in ('sapo_access','sapo_refused') or check > len(_BACKOFF):
        return 'review',reason
    return 'pending',reason


def _proof(tx,row):
    """Check the durable carrier linkage independently of the UI or staff tab."""
    pack,code=row['pack'],row['tracking']
    if row['sent'] is not None and row['bound']!=code:return False
    pinned=tx.one("SELECT oid,tracking FROM scma_sapo_sync_source WHERE pack=?",pack)
    direct=tx.one("SELECT state,tracking FROM scma_spx_direct WHERE pack=?",pack)
    integrated=pinned or tx.one("SELECT 1 FROM scma_pack_event WHERE pack=? AND action='sapo_linked'",pack)
    if direct:
        return not integrated and direct['state']=='booked' and direct['tracking']==code
    if not integrated:
        return True  # Explicitly confirmed manual handoff without an integrated anchor.
    if pinned and (pinned['oid']!=row['anchor'] or pinned['tracking']!=code):return False
    source=tx.one("""SELECT * FROM scma_sapo_ship_sync WHERE pack=? AND oid=?""",pack,row['anchor'])
    if not source or source['tracking']!=code or not source['fingerprint']:return False
    row['source']=dict(source,customer=row['customer'])
    return True


def _run(engine, pack, limit):
    db = engine.db
    deadline = time.monotonic()+5
    with db.tx() as tx:
        now=db.now()
        # Background reviews never re-arm failed writes. A late, independently
        # observed match can still clear a hold after a delayed Sapo response.
        if pack is None:
            # Use the pending and recent indexes independently. Old receipts
            # must not force a scan of the entire history every three seconds.
            due=tx.rows("""SELECT oid,checks FROM scma_sapo_ship_sync
                WHERE state='pending' AND due<=? ORDER BY due,oid LIMIT ?""",now,limit)
            if len(due)<limit:
                due.extend(tx.rows("""SELECT s.oid,s.checks FROM scma_pack p
                    CROSS JOIN scma_sapo_ship_sync s WHERE p.started>=? AND s.pack=p.id
                    AND s.state<>'pending' AND s.fingerprint<>'' AND s.due<=?
                    ORDER BY s.due,s.oid LIMIT ?""",now-_WATCH,now,limit-len(due)))
        else:
            due=tx.rows("""SELECT oid,checks FROM scma_sapo_ship_sync
                WHERE pack=? AND (due<=? OR state='review') AND fingerprint<>''
                ORDER BY CASE state WHEN 'pending' THEN 0 WHEN 'review' THEN 1 ELSE 2 END,
                due,oid LIMIT ?""",pack,now,limit)
    for entry in due:
        if time.monotonic() >= deadline or engine.db is not db:
            break
        oid = entry['oid']
        with db.tx() as tx:
            now = db.now()
            row = tx.one("""SELECT s.*,p.customer,p.anchor,p.sent,p.tracking AS bound,p.started
                FROM scma_sapo_ship_sync s JOIN scma_pack p ON p.id=s.pack
                WHERE s.oid=? AND s.checks=?""",oid,entry['checks'])
            if not row or (row['due']>now and not (pack and row['state']=='review')):
                continue
            row['proven']=_proof(tx,row)
            row['checks'] += 1
            tx.do('UPDATE scma_sapo_ship_sync SET checks=?,due=?,updated=? WHERE oid=?',
                  row['checks'],now+90,now,oid)
        state,reason = _process(engine,row)
        with db.tx() as tx:
            now = db.now()
            delay = (_BACKOFF[min(row['checks'],len(_BACKOFF))-1] if state=='pending'
                     else _audit_delay(now-row['started'],state))
            tx.do("""UPDATE scma_sapo_ship_sync SET state=?,reason=?,due=?,updated=?
                WHERE oid=? AND checks=?""",state,reason,now+delay,now,oid,row['checks'])


def sync(engine,pack):
    """Wake the worker after commit. Never block staff on a batch of remote GETs."""
    require(type(pack) is str and pack,'invalid')
    requests=getattr(engine,'_sapo_sync_requests',None)
    if requests is None:
        # Also supports isolated, offline tests and single-run maintenance.
        _run(engine,pack,8)
    else:
        # Only a hint. The authoritative queue survives restarts in SQLite.
        try:requests.put_nowait(pack)
        except Full:pass
    with engine.db.tx() as tx:
        return status(tx,pack)


def reconcile(engine):
    """Scheduled catch-up outside the order or auction transaction."""
    from scm_shipping import recover_sapo
    try:recover_sapo(engine)
    finally:_run(engine,None,8)


def worker(engine):
    """Independent of retail/fee sweeps. Only operate on a verified live ledger."""
    import scm_desk
    requests=engine._sapo_sync_requests=Queue(maxsize=64)
    pack=None
    try:
        while engine.db:
            started=time.monotonic()
            try:
                if scm_desk.ready(engine) and engine.db.bid_mode:
                    if pack:_run(engine,pack,8)
                    reconcile(engine)
                    engine.info['shipment_sync']='ready'
                    try:
                        from scm_spx_direct import recover as recover_direct
                        recover_direct(engine)
                        engine.info['shipment_recovery']='ready'
                    except Exception:
                        # A direct-provider outage must not stop Sapo catch-up.
                        engine.info['shipment_recovery']='retry'
            except Exception:
                engine.info['shipment_sync']='retry'
            pack=None
            try:pack=requests.get(timeout=max(1,3-(time.monotonic()-started)))
            except Empty:pass
    finally:
        if getattr(engine,'_sapo_sync_requests',None) is requests:
            del engine._sapo_sync_requests
