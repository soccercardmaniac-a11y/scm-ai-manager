"""Owner-only MCP views. Authentication and single-use approval live in the gateway.

Reads never call the shipping desk refresh / checkout / receipt reconciliation
mutators. Sapo pages are fetched before acquiring the ledger transaction.
"""
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import re

import scm_desk
import scm_partner_orders as partner
import scm_sapo_ship_sync as sync
import scm_shipping_orders as feed
from scm_evidence import canonical_id, instant, vnd
from scm_identity import Stop, require

VN = timezone(timedelta(hours=7))
_LIMIT = 100
_LABEL = re.compile(r'[A-Za-z_-]{0,8}[0-9]{1,19}')
_PAY = ('paid','pending','unpaid','authorized','partially_paid','partially_refunded',
        'refunded','voided','cancelled','review')
_SHIP = ('ready','waiting','sent','held','unpaid','review','draft','booked','booking',
         'pickup','collected','split','requested','shipping_paid','direct','other','cancelled','refunded')


def _int(p, name, default, low, high):
    x = p.get(name, default)
    require(type(x) is int and low <= x <= high, 'invalid')
    return x


def _id(x):
    value = canonical_id(x)
    require(value is not None, 'invalid')
    return value


def _number(x):
    if type(x) not in (str,int): return ''
    n = str(x).removeprefix('#')
    return '#'+n if _LABEL.fullmatch(n) else ''


def _no(o):
    return _number(o.get('name')) or _number(o.get('order_number'))


_PAGES = ContextVar('scm_mcp_order_pages', default=None)


@contextmanager
def report_scope():
    """Share sanitized projections across one authorized bundle only."""
    cache = {}
    token = _PAGES.set(cache)
    try:
        yield
    finally:
        cache.clear()
        _PAGES.reset(token)


def _page(engine,c,index,oid=None):
    api = engine.provider
    cache = _PAGES.get()
    key = (id(engine),id(api),index,oid)
    if cache is not None and key in cache:
        return deepcopy(cache[key])
    if oid:
        raw = api.read(c,'orders/'+oid+'.json')['order']
        require(type(raw) is dict and canonical_id(raw.get('id'))==oid,'orders_unavailable')
        batch = [raw]
    else:
        batch = api.read(c,'orders.json',page=index,limit=_LIMIT)['orders']
    require(type(batch) is list and len(batch)<=_LIMIT,'orders_unavailable')
    seen, rows = set(), []
    for o in batch:
        i = canonical_id(o.get('id')) if type(o) is dict else None
        require(i and i not in seen and 'source_name' in o,'orders_unavailable')
        seen.add(i)
        if o['source_name']!='web' or o.get('test'): continue
        # No contact details, addresses, notes or customer labels.
        order = feed._project(o)
        # A blank label preserves the marker for a projected discount flag.
        order['_label']=''
        order['id'] = i
        order['total_refunded'] = o.get('total_refunded')
        rows.append(order)
    value = rows,seen,len(batch)==_LIMIT
    if cache is not None and len(cache)<12:
        cache[key] = deepcopy(value)
    return value


def _orders(engine, page, pages=1, oid=None, related=None):
    """Default Sapo web feed. Unsupported status/fields filters may return [].
    Never extrapolate a page to all historical sales. Reject shifting pages.
    """
    seen = set()
    result = []
    try:
        with engine.provider.client() as c:
            customer = None
            if related:
                source,_,_ = _page(engine,c,1,oid=related)
                require(len(source)==1 and source[0]['customer_id'],'orders_unavailable')
                customer = source[0]['customer_id']
            for index in range(page, page+pages):
                # Use the same underlying page boundaries for every report.
                # Sapo can silently ignore the customer filter or return [].
                rows,ids,more = _page(engine,c,index,oid)
                require(seen.isdisjoint(ids),'orders_unavailable')
                seen.update(ids)
                result.extend(r for r in rows if not related or r['customer_id']==customer)
                if not more: break
    except Exception:
        raise Stop('orders_unavailable',503) from None
    return result, ({} if oid else dict(page=page, pages=index-page+1, more=more))


def _payment(o):
    state = o.get('financial_status')
    if state in ('refunded','partially_refunded'): return state
    if o.get('refunds') or vnd(o.get('total_refunded',0))>0: return 'refund_review'
    if o.get('cancelled_on'): return 'cancelled'
    if 'cancelled_on' not in o or state not in _PAY: return 'review'
    return state


def _summary(rows, offset, limit):
    out = dict(count=len(rows))
    if limit:
        out['rows'] = rows[offset:offset+limit]
        if offset+limit<len(rows): out['next_offset'] = offset+limit
    return out


def _stack_state(tx, order):
    """Project existing local custody without discovering or reserving new lots."""
    oid = order['id']
    items = tx.rows("""SELECT k.customer,k.valid,k.state,s.state AS ticket,
        p.sent,l.shipment,COALESCE(s.tracking,p.tracking) AS tracking FROM scma_partner_stack k
        LEFT JOIN scma_ship_line l ON l.seller=k.seller AND l.oid=k.oid AND l.origin=k.origin AND l.active=1
        LEFT JOIN scma_shipment s ON s.id=l.shipment AND s.customer=k.customer
        LEFT JOIN scma_stack_bundle b ON b.seller=k.seller AND b.oid=k.oid AND b.origin=k.origin
        LEFT JOIN scma_pack p ON p.id=b.pack AND p.customer=k.customer
        WHERE k.oid=? OR (k.oid>=? AND k.oid<?) LIMIT 101""",oid,oid+':',oid+';')
    require(len(items)<=100, 'review')
    states = set()
    for r in items:
        if not r['valid'] or r['customer']!=order['customer_id']: return 'review',False
        if r['sent'] or r['ticket']=='sent' or r['state']=='sent': states.add('sent')
        elif r['state']=='collected': states.add('collected')
        elif r['state']=='requested': states.add('pickup')
        elif r['ticket'] in ('paid','accepted'): states.add('shipping_paid')
        elif r['ticket'] in ('preparing','ready','pending'): states.add('requested')
        elif r['shipment']: states.add('review')
        else: states.add('held')
    state = 'split' if len(states)>1 else next(iter(states),None)
    return state, state=='sent' and all(r['tracking'] for r in items)


def _shipping(tx, order, now):
    oid = order['id']
    try:
        entry = feed.summary(tx,order,now)
    except (Stop, TypeError, ValueError, KeyError, AttributeError):
        entry = dict(state='review')
    method = partner._delivery(order)
    state = entry['state'] if entry else 'other'
    if not entry and tx.one('SELECT 1 FROM scma_direct WHERE oid=?',oid): state='direct'
    tracked=False
    if state in ('held','sent') and method=='stack':
        custody,tracked = _stack_state(tx,order)
        if state=='held': state = custody or state
    local = tx.one("""SELECT s.state,p.sent,s.tracking FROM scma_sapo_ship_sync s
        JOIN scma_pack p ON p.id=s.pack WHERE s.oid=? AND p.customer=?""",oid,order['customer_id'])
    pack = tx.one("""SELECT p.expires,d.state AS direct,x.created FROM scma_pack_item i
        JOIN scma_pack p ON p.id=i.pack LEFT JOIN scma_spx_lock x ON x.pack=p.id
        LEFT JOIN scma_spx_direct d ON d.pack=p.id
        WHERE p.sent IS NULL AND p.customer=? AND (i.item IN (?,?) OR i.item IN
          (SELECT 's'||l.shipment FROM scma_ship_line l WHERE l.active=1 AND
            (l.oid=? OR (l.oid>=? AND l.oid<?))) OR i.item IN
          (SELECT 'k'||k.token FROM scma_partner_stack k WHERE
            k.oid=? OR (k.oid>=? AND k.oid<?))) ORDER BY p.expires DESC,p.started DESC LIMIT 1""",
        order['customer_id'],'o'+oid,'h'+oid,oid,oid+':',oid+';',oid,oid+':',oid+';')
    if state not in ('review','unpaid','split') and _payment(order)=='paid':
        if local: state = 'sent' if local['sent'] else 'booked'
        elif pack:
            if pack['direct']=='booked' or order.get('_tracking'): state='booked'
            elif pack['direct'] or pack['created']: state='booking'
            else: state='draft' if pack['expires']>now else 'review'
    result = dict(method=method, shipping=state)
    if entry and entry.get('reviewReason'): result['reason']=entry['reviewReason']
    if local:
        result['sync']=local['state']
        if order.get('_tracking') and order['_tracking'].upper()!=local['tracking'].upper():
            result.update(shipping='review',reason='tracking_conflict')
    if order.get('_stage'): result['carrier']=order['_stage']
    if order.get('_tracking') or local or tracked or (entry and entry.get('tracking')): result['tracking']=True
    elif state=='sent': result['tracking']=False
    if (_payment(order)=='refunded' and not result.get('tracking') and not local
            and not (pack and (pack['direct'] or pack['created'])) and state not in ('sent','collected')):
        result['shipping']='cancelled' if order.get('cancelled_on') else 'refunded'
        if pack:result['archived_draft']=True
    return result


def _view(engine,p,mode):
    require(type(p) is dict and set(p)<={'page','id','number','limit','offset','state','related_to'},'invalid')
    page = _int(p,'page',1,1,10000)
    oid = _id(p['id']) if 'id' in p else None
    related = _id(p['related_to']) if 'related_to' in p else None
    number = _number(p['number']) if 'number' in p else None
    require(number!='' and not (oid and ('page' in p or number or related))
            and not (related and number), 'invalid')
    offset = _int(p,'offset',0,0,_LIMIT-1)
    limit = _int(p,'limit',1 if oid or number else 0,0,12)
    require(not offset or limit, 'invalid')
    states = _PAY+('refund_review',) if mode=='orders' else _SHIP
    require('state' not in p or p['state'] in states, 'invalid')
    orders, coverage = _orders(engine,page,oid=oid,related=related)
    rows = []
    now = engine.db.now()
    with engine.db.tx() as tx:
        for order in orders:
            if number and _no(order)!=number: continue
            if mode=='stack' and partner._delivery(order)!='stack': continue
            charge = vnd(order.get('total_price'))
            row = dict(id=order['id'], number=_no(order), payment=_payment(order))
            if order.get('currency')=='VND' and charge>=0: row['vnd']=charge
            if mode!='orders' or oid or number:
                row.update(_shipping(tx,order,now))
            field = 'payment' if mode=='orders' else 'shipping'
            if 'state' in p and p['state']!=row[field]: continue
            rows.append(row)
    result = dict(source='sapo_web',**coverage,**_summary(rows,offset,limit))
    result['payment'] = dict(Counter(r['payment'] for r in rows))
    if related: result['related_to']=related
    if mode!='orders':
        result['shipping'] = dict(Counter(r['shipping'] for r in rows))
        result['sync'] = dict(Counter(r['sync'] for r in rows if 'sync' in r))
        result['missing_tracking'] = sum(r.get('tracking') is False for r in rows)
    return result


def _dates(engine,p):
    now = datetime.fromtimestamp(engine.db.now(),VN)
    def parse(name, fallback):
        if name not in p: return fallback
        raw = p[name]
        require(type(raw) is str and re.fullmatch(r'\d{4}-\d{2}-\d{2}',raw),'invalid')
        try: return date.fromisoformat(raw)
        except ValueError: raise Stop('invalid') from None
    end = parse('to',now.date())
    start = parse('from',end)
    require(start<=end<=now.date() and (end-start).days<31, 'invalid')
    midnight = lambda d: int(datetime(d.year,d.month,d.day,tzinfo=VN).timestamp())
    return midnight(start), midnight(end+timedelta(days=1)), {'from':str(start),'to':str(end)}


def _amounts(o):
    lines, methods = o['line_items'], o['shipping_lines']
    require(lines and all(type(l) is dict and type(l.get('quantity')) is int and
            0<l['quantity']<=100000 and vnd(l.get('price'))>=0 for l in lines),'review')
    require(all(type(m) is dict and vnd(m.get('price'))>=0 for m in methods),'review')
    fee = sum(vnd(m['price']) for m in methods)
    gross = sum(vnd(l['price'])*l['quantity'] for l in lines)
    discount = vnd(o.get('total_discounts',0))
    total = vnd(o.get('total_price'))
    require(0<=discount<=gross and total==gross-discount+fee and total>0,'review')
    skus = [str(l.get('sku') or '').strip().upper() for l in lines]
    if len(lines)==1 and skus[0].startswith('SCM-WIN-SHIP-'): return 0,0,total
    if any(sku.startswith(feed._SERVICE) or line.get('requires_shipping') is False
           or line.get('gift_card') for sku,line in zip(skus,lines)): raise Stop('non_goods')
    return gross,discount,fee


def sales(engine,actor,p):
    """Sapo paid merchandise, not a bank statement. Scope is by creation day."""
    _actor(actor)
    require(type(p) is dict and set(p)<={'from','to','page','pages'},'invalid')
    start, stop, period = _dates(engine,p)
    page = _int(p,'page',1,1,10000)
    pages = _int(p,'pages',3,1,4)
    orders, coverage = _orders(engine,page,pages)
    gross = discount = fees = goods = fee_only = 0
    refunds = unknown_refunds = 0
    excluded, face = Counter(),Counter()
    for o in orders:
        t = instant(o.get('created_on'))
        if t<=0 or t>=engine.db.now()+1:
            excluded['bad_date']+=1
            continue
        if not start<=t<stop: continue
        if o.get('currency')!='VND':
            excluded['other_currency']+=1
            continue
        payment = _payment(o)
        if payment!='paid':
            excluded[payment]+=1
            if payment in ('refunded','partially_refunded','partially_paid','refund_review'):
                total = vnd(o.get('total_price'))
                if total>=0: face[payment]+=total
                else: excluded['unknown_face_value']+=1
                if payment!='partially_paid':
                    amount = vnd(o.get('total_refunded'))
                    if 0<amount<=total: refunds+=amount
                    else: unknown_refunds+=1
            continue
        try: g,d,f = _amounts(o)
        except Stop as exc:
            excluded[exc.reason]+=1
            continue
        gross+=g
        discount+=d
        fees+=f
        if g: goods+=1
        else: fee_only+=1
    result = dict(source='sapo_web_created_vn',**period,**coverage,
                  partial=bool(page>1 or coverage['more'] or excluded['bad_date'] or excluded['review']),
                  paid_goods=goods, fee_only=fee_only, gross_vnd=gross, discounts_vnd=discount,
                  goods_net_vnd=gross-discount, shipping_vnd=fees, paid_vnd=gross-discount+fees,
                  excluded=dict(excluded))
    if face: result['excluded_invoice_vnd']=dict(face)
    if refunds or unknown_refunds:
        result.update(known_refunds_vnd=refunds, unknown_refund_count=unknown_refunds)
    return result


def payments(engine,actor,p):
    """One local result per grouped order, or one lot while no checkout exists."""
    _actor(actor)
    require(type(p) is dict and set(p)<={'id','from','to','limit','offset','state'},'invalid')
    oid = _id(p['id']) if 'id' in p else None
    require(not oid or not {'from','to'}.intersection(p),'invalid')
    states = ('pending','paid','review','unpaid','expired')
    require('state' not in p or p['state'] in states, 'invalid')
    offset = _int(p,'offset',0,0,100000)
    limit = _int(p,'limit',1 if oid else 0,0,12)
    require(not offset or limit,'invalid')
    start,stop,period = _dates(engine,p)
    # Sibling oid values are local pseudo-identifiers, e.g. 123:SCM-....
    # Aggregate the complete group before filtering dates or joining receipts.
    with engine.db.tx() as tx:
        rows = tx.rows("""WITH lines AS (
            SELECT s.lot, s.price, s.status, s.stop, w.state, w.paid_at,
                   substr(w.oid,1,instr(w.oid||':',':')-1) AS oid
            FROM scma_sale s LEFT JOIN scma_winpay w ON s.lot=w.lot
            WHERE s.status IN ('won','expired','paid')
        ), grouped AS (
            SELECT oid, min(lot) AS first_lot, count(*) AS lots, sum(price) AS wins_vnd,
                   min(stop) AS first_end, max(paid_at) AS paid,
                   sum(CASE WHEN status='paid' AND state='paid' THEN 1 ELSE 0 END) AS settled,
                   sum(CASE WHEN status='expired' THEN 1 ELSE 0 END) AS expired,
                   sum(CASE WHEN state='pending' THEN 1 ELSE 0 END) AS pending,
                   sum(CASE WHEN state='review' THEN 1 ELSE 0 END) AS review
            FROM lines GROUP BY COALESCE(oid,'lot:'||lot)
        )
        SELECT g.*,r.total,r.match_state,a.discount
          FROM grouped g LEFT JOIN scma_win_receipt r ON r.oid=g.oid
          LEFT JOIN scma_win_approval a ON a.oid=g.oid
          WHERE (g.oid=? OR (? IS NULL AND coalesce(g.paid,g.first_end)>=? AND coalesce(g.paid,g.first_end)<?))
          ORDER BY coalesce(g.paid,g.first_end) DESC, g.first_lot""",oid,oid,start,stop)
        timeout = tx.rows("""SELECT state,count(*) AS n FROM scma_retail_expiry
            WHERE (oid=? OR (? IS NULL AND created>=? AND created<?)) GROUP BY state""",oid,oid,start,stop)
    groups = []
    for r in rows:
        state = 'unpaid'
        if r['review']: state='review'
        elif r['settled'] or r['match_state']:
            state = 'paid' if (r['settled']==r['lots'] and r['match_state']=='matched'
                                and vnd(r['total'])>0) else 'review'
        elif r['pending']: state='pending'
        elif r['expired']: state='expired'
        if 'state' in p and state!=p['state']: continue
        row = dict(state=state, lots=r['lots'], wins_vnd=r['wins_vnd'])
        if r['oid']: row['id']=_id(r['oid'])
        if (not r['oid'] or state=='review') and re.fullmatch('[A-Za-z0-9_-]{3,48}',r['first_lot']):
            row['lot']=r['first_lot']
        if state=='paid':
            row['paid_vnd']=vnd(r['total'])
            if r['discount']: row['discount_vnd']=r['discount']
        groups.append(row)
    result = dict(source='ledger_vn',**_summary(groups,offset,limit),
                  auction=dict(Counter(r['state'] for r in groups)),
                  lots=sum(r['lots'] for r in groups),
                  matched_receipts_vnd=sum(r.get('paid_vnd',0) for r in groups),
                  retail_expiry={r['state']:r['n'] for r in timeout})
    if not oid: result.update(period,basis='paid_at_or_first_end;retail_created')
    return result


def _actor(actor):
    require(type(actor) is str and canonical_id(actor)==actor,'forbidden',403)


def orders(engine,actor,p):
    _actor(actor)
    return _view(engine,p,'orders')


def stack(engine,actor,p):
    _actor(actor)
    return _view(engine,p,'stack')


def shipping(engine,actor,p):
    _actor(actor)
    return _view(engine,p,'shipping')


def sync_parcel(engine,actor,p,apply=False,expected=None):
    """Wake an existing, sealed Sapo sync only. Never enqueue or create labels.

    Sapo sync groups are immutable once written. The existing worker rechecks
    every fingerprint and carrier anchor, and fences each POST before sending.
    """
    _actor(actor)
    require(type(p) is dict and set(p)=={'id'} and type(apply) is bool,'invalid')
    oid = _id(p['id'])
    require(engine.db.bid_mode and scm_desk.ready(engine) and engine.provider,'offline',503)
    with engine.db.tx() as tx:
        plan = tx.one("""SELECT p.id,p.customer,p.sent,p.tracking,p.anchor,p.signature
            FROM scma_sapo_ship_sync s JOIN scma_pack p ON p.id=s.pack
            WHERE s.oid=? AND p.sent IS NOT NULL AND p.tracking=s.tracking""",oid)
        require(plan and plan['tracking'],'not_found')
        key = plan['id']
        rows = tx.rows("""SELECT oid,tracking,state,attempted,fingerprint FROM scma_sapo_ship_sync
            WHERE pack=? ORDER BY oid LIMIT 41""",key)
        require(0<len(rows)<=40 and all(canonical_id(r['oid']) and r['tracking']==plan['tracking']
            and r['fingerprint'] for r in rows), 'changed')
        require(any(r['state']!='synced' for r in rows),'already_synced')
        require(sync._proof(tx,dict(pack=key,tracking=plan['tracking'],sent=plan['sent'],
                                    bound=plan['tracking'],anchor=plan['anchor'],customer=plan['customer'])),'wrong_tracking')
        # Do not disclose tracking codes, pack keys, payment or customer IDs.
        proof = hashlib.sha256(json.dumps([actor,plan,rows],sort_keys=True).encode()).hexdigest()[:32]
        preview = dict(id=oid,orders=[r['oid'] for r in rows], scope=proof,
                       states=dict(Counter(r['state'] for r in rows)),
                       possible_sapo_copies=sum(r['state']=='pending' and not r['attempted'] for r in rows))
        if not apply: return preview
        require(preview==expected,'changed')
        tx.do("INSERT INTO scma_pack_event(pack,actor,action,at) VALUES(?,?,?,?)",
              key,actor,'mcp_sync_check',engine.db.now())
    current = sync.sync(engine,key)
    return dict(id=oid,action='sync_requested',
                **{k:current[k] for k in ('total','pending','synced','review')})


READS = {'orders':orders, 'sales':sales, 'shipping':shipping, 'stack':stack, 'payments':payments}
WRITES = {'sync_parcel':sync_parcel}
HELP = {
    'orders':'Sapo web, payment counts. {"number":1234} or id; related_to=order id for same buyer on page (100), state, limit 0..12, offset.',
    'shipping':'Sapo web + warehouse, count receipts. {"state":"ready","limit":5}. id/number/related_to/page/offset.',
    'stack':'Keep Stack by receipt. {"related_to":"123456","limit":5} for same buyer. id/number/state/page/offset. Never auto-packs.',
    'payments':'Local auction groups by paid date or first end, retail expiry by creation. {"state":"review","limit":5}. id or from/to (VN, today), offset.',
    'sales':'Sapo web paid orders by VN creation day. {"from":"2026-12-25","to":"2026-12-27"} inclusive ≤31 days, default today. page=1,pages=3 (max 4); check partial. Refunds excluded.',
    'sync_parcel':'{"id":"123456"} Recheck sent parcel via Sapo order ID. Existing tracking only. May copy to pending group members.'
}
