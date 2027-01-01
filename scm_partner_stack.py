"""Central SCM custody. Original seller bindings are internal; Sapo orders are read-only."""
import json
import secrets
import httpx

from scm_evidence import canonical_id
from scm_identity import require, Stop
import scm_partner_orders as orders
import scm_winpay
import scm_ny_stack as gifts

SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_partner_stack(
 token TEXT NOT NULL UNIQUE, seller TEXT NOT NULL, oid TEXT NOT NULL, customer TEXT NOT NULL,
 origin TEXT NOT NULL CHECK(origin IN ('partner','retail','winner')), lot TEXT,
 number TEXT NOT NULL, created BIGINT NOT NULL, lines TEXT NOT NULL, fingerprint TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('kept','requested','collected','sent')),
 valid INTEGER NOT NULL DEFAULT 1 CHECK(valid IN (0,1)),
 stars INTEGER CHECK(stars IS NULL OR (stars BETWEEN 1 AND 5 AND seller<>customer AND origin='partner')),
 PRIMARY KEY(seller,oid,origin));
CREATE INDEX IF NOT EXISTS scma_stack_order ON scma_partner_stack(oid,origin);
CREATE INDEX IF NOT EXISTS scma_stack_customer ON scma_partner_stack(customer,valid,created);
CREATE INDEX IF NOT EXISTS scma_stack_seller ON scma_partner_stack(seller,valid,state,created);
CREATE TABLE IF NOT EXISTS scma_stack_event(
 seller TEXT NOT NULL, oid TEXT NOT NULL, origin TEXT NOT NULL,
 action TEXT NOT NULL, actor TEXT NOT NULL, at BIGINT NOT NULL)
"""

PAGE=40


def buyer(order):
    """An email, shipping name or phone is never a Sapo account binding."""
    customer=order.get('customer')
    ids=[canonical_id(value) for value in
         (order.get('customer_id'),customer.get('id') if isinstance(customer,dict) else None)
         if value is not None]
    return ids[0] if ids and len(set(ids))==1 else None


def rating(tx,cid):
    row=tx.one("""SELECT COUNT(stars) AS n, AVG(stars) AS average FROM scma_partner_stack
                WHERE seller=? AND origin='partner' AND valid=1 AND seller<>customer""",cid)
    return dict(score=round(float(row['average']),2) if row['n'] else None,count=row['n'])


def _insert(tx,seller,customer,origin,row,signature,state,lot=None):
    lines=[{k:line[k] for k in ('name','variant','quantity')} for line in row['lines']]
    tx.do("""INSERT INTO scma_partner_stack
        (token,seller,oid,customer,origin,lot,number,created,lines,fingerprint,state)
        VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(seller,oid,origin) DO NOTHING""",
        secrets.token_hex(16),seller,row['id'],customer,origin,lot,row['number'],row['created'],
        json.dumps(lines,ensure_ascii=False),signature,state)


def _wins(tx,oid,seller):
    # A seller's part of one Sapo order is an indivisible inventory row. The
    # master has a numeric order ID, siblings have per-lot internal line IDs.
    # Do not apply the same grouping to SCM's independent winner stack rows.
    return tx.rows("""SELECT w.lot,w.cid,w.pid,w.variant,w.sku,w.oid,w.state,w.fulfillment,
               w.started AS created,w.collected_at,i.title AS name,s.status,s.price
           FROM scma_winpay w JOIN scma_sale s ON w.lot=s.lot JOIN scma_item i ON i.id=w.lot
           LEFT JOIN scma_partner_lot a ON w.lot=a.lot
           WHERE (w.oid=? OR (?<>'scm' AND w.lot IN
                 (SELECT lot FROM scma_win_group WHERE oid=?)))
           AND COALESCE(a.cid,'scm')=? AND w.cid=s.leader ORDER BY w.lot""",oid,seller,oid,seller)


def _paid_wins(wins,customer,order,delivery):
    variants={canonical_id(line.get('variant_id')) for line in order.get('line_items') or ()
              if isinstance(line,dict)}
    return all(w['cid']==customer and w['state']==w['status']=='paid' and w['variant'] in variants
               and w['fulfillment']==delivery and scm_winpay.provider_id(w['oid'])==canonical_id(order.get('id'))
               for w in wins)


def record(tx,cid,order,projection,now):
    """Allow a paid, verified buyer to request shipping even before physical intake."""
    oid=canonical_id(order.get('id'))
    if not oid:return
    dispatch=orders._previous(tx,cid,oid)
    if not dispatch:return
    old=tx.one("""SELECT customer,lot,fingerprint FROM scma_partner_stack
                  WHERE seller=? AND oid=? AND origin='partner'""",cid,oid)
    who=buyer(order)
    if not who and not old:return
    row,signature,active=projection or ({},None,False)
    holding=row.get('delivery')=='stack'
    if not old and not holding and dispatch['state']!='sent':return
    wins=_wins(tx,oid,cid)
    lot=wins[0]['lot'] if wins else None
    valid=(row.get('id')==oid and signature==dispatch['fingerprint']
           and ((holding and dispatch['state']!='sent') or
                (row.get('delivery')=='ship' and dispatch['state']=='sent'))
           and row.get('payment')=='paid' and not order.get('refunds')
           and not order.get('cancelled_on') and _paid_wins(wins,who or old['customer'],order,row['delivery']))
    if old:
        # Narrow scans may lack paid_on when the transaction API supplied the
        # timestamp. Only an authenticated fresh read may restore eligibility.
        if (not who and orders._needs_time(order) and signature==old['fingerprint']
                and 'customer_id' not in order and 'customer' not in order):return
        if 'customer_id' in order or 'customer' in order:
            valid=valid and who==old['customer']
        valid=valid and signature==old['fingerprint'] and old['lot']==lot
        if who or not valid:
            tx.do("""UPDATE scma_partner_stack SET valid=?
                     WHERE seller=? AND oid=? AND origin='partner'""",int(bool(valid)),cid,oid)
    elif valid and who and (active or not holding):
        _insert(tx,cid,who,'partner',row,signature,'kept' if holding else 'sent',lot)


def ready(tx,r):
    """SCM's physical intake is independent of placing or prepaying a shipping request."""
    if r['seller']=='scm':return True
    from scm_intake import received
    return received(tx,r['seller'],r['oid'])


def collect(tx,row,now,shipment=None,*,actor='stack'):
    require(ready(tx,row),'ship_waiting')
    if gifts.is_gift(row['oid']):
        gifts.collect(tx,row,now,actor)
        return
    if row['lot']:
        wins=_wins(tx,row['oid'],row['seller'])
        require(wins and wins[0]['lot']==row['lot'],'changed')
        for win in wins:
            scm_winpay.collected(tx,win['lot'],now,shipment=shipment,pickup=shipment is None)


def _mirror(tx,viewer,warehouse):
    # Already reconciled SCM wins need no shipment inbox. Keep the original
    # auction desk's collection marker authoritative in both directions.
    if not warehouse or warehouse=='scm':
        wins=tx.rows("""SELECT w.lot,w.oid,w.cid,w.paid_at,w.collected_at,i.title
              FROM scma_winpay w JOIN scma_sale s ON s.lot=w.lot JOIN scma_item i ON i.id=w.lot
              WHERE w.state='paid' AND s.status='paid' AND s.leader=w.cid AND w.fulfillment='stack'
              AND NOT EXISTS(SELECT 1 FROM scma_partner_lot a WHERE a.lot=w.lot)
              AND NOT EXISTS(SELECT 1 FROM scma_partner_stack k
                             WHERE k.seller='scm' AND k.oid=w.oid AND k.origin='winner')"""
              +('' if warehouse else ' AND w.cid=?'),*(() if warehouse else (viewer,)))
        for win in wins:
            row=dict(id=win['oid'],number='#'+scm_winpay.provider_id(win['oid']),created=win['paid_at'],
                     lines=[dict(name=win['title'],variant='',quantity=1)])
            _insert(tx,'scm',win['cid'],'winner',row,'','collected' if win['collected_at'] else 'kept',win['lot'])
    scope,args=(' AND customer=?',(viewer,)) if not warehouse else (
        ('',()) if warehouse=='scm' else (' AND seller=?',(warehouse,)))
    tx.do("""UPDATE scma_partner_stack SET state='collected'
             WHERE lot IS NOT NULL AND state IN ('kept','requested')
               AND EXISTS(SELECT 1 FROM scma_winpay w WHERE w.lot=scma_partner_stack.lot
                          AND w.collected_at IS NOT NULL)"""+scope,*args)
    tx.do("""UPDATE scma_partner_stack SET valid=0 WHERE valid=1 AND lot IS NOT NULL
             AND NOT EXISTS(SELECT 1 FROM scma_winpay w JOIN scma_sale s ON s.lot=w.lot
               LEFT JOIN scma_partner_lot a ON a.lot=w.lot
               WHERE w.lot=scma_partner_stack.lot AND w.state='paid'
               AND (w.oid=scma_partner_stack.oid OR (scma_partner_stack.origin='partner'
                    AND EXISTS(SELECT 1 FROM scma_win_group g
                      WHERE g.lot=w.lot AND g.oid=scma_partner_stack.oid)))
               AND s.status='paid' AND s.leader=w.cid AND w.cid=scma_partner_stack.customer
               AND COALESCE(a.cid,'scm')=scma_partner_stack.seller)"""+scope,*args)


def reserved(tx,row):
    return tx.one('''SELECT shipment FROM scma_ship_line WHERE seller=? AND oid=?
                    AND origin=? AND active=1''',row['seller'],row['oid'],row['origin'])


def _recent_parcels(tx,cid):
    # The carrier label is authoritative on the anchor order. A manual copy
    # to another receipt may still be pending. Never surface the sync ledger,
    # recipient or seller to the buyer. Both sources have the same 10-row cap.
    rows=tx.rows("""SELECT d.tracking,d.receipts,p.sent,d.created AS at FROM scma_pack p
                    JOIN scma_spx_direct d ON p.id=d.pack
                    WHERE p.customer=? AND d.state='booked'
                    ORDER BY d.created DESC LIMIT 10""",cid)
    parcels=[(r['at'],dict(tracking=r['tracking'],orders=json.loads(r['receipts']),
                          sent=bool(r['sent']))) for r in rows]
    grouped=tx.rows("""SELECT p.id,p.sent,p.started,a.tracking FROM scma_pack p
                JOIN scma_sapo_ship_sync a ON a.pack=p.id AND a.oid=p.anchor
                WHERE p.customer=? AND a.state='synced' AND a.tracking LIKE 'SPX%'
                AND (p.sent IS NULL OR p.tracking=a.tracking)
                AND NOT EXISTS(SELECT 1 FROM scma_spx_direct d WHERE d.pack=p.id)
                ORDER BY p.started DESC LIMIT 10""",cid)
    for pack in grouped:
        labels=tx.rows("""SELECT label FROM scma_sapo_ship_sync
                         WHERE pack=? AND tracking=? ORDER BY oid""",pack['id'],pack['tracking'])
        parcels.append((pack['started'],dict(tracking=pack['tracking'],
                      orders=[r['label'] for r in labels],sent=bool(pack['sent']))))
    return [item for _,item in sorted(parcels,key=lambda pair:pair[0],reverse=True)[:10]]


def _list(tx,cid,owner,data):
    mine=data['op']=='myStack'
    page=data.get('page',1)
    require(type(page) is int and 1<=page<=10000)
    if mine:
        warehouse=None
        where,args="k.customer=? AND k.state<>'sent'",[cid]
    else:
        require(owner,'forbidden',403)
        warehouse=data.get('id')
        require(warehouse=='scm' or (warehouse and canonical_id(warehouse)==warehouse))
        where,args="k.state<>'sent'",[]
        if warehouse!='scm':
            where+=' AND k.seller=?'
            args.append(warehouse)
        if data.get('customer') not in ('',None):
            customer=canonical_id(data['customer'])
            require(customer)
            where+=' AND k.customer=?'
            args.append(customer)
    _mirror(tx,cid,warehouse)
    rows=tx.rows("""SELECT k.*,p.name,s.id AS shipment,s.state AS stage,s.n,s.expires,s.carrier,s.tracking
                    FROM scma_partner_stack k LEFT JOIN scma_partner p ON p.cid=k.seller
                    LEFT JOIN scma_ship_line l ON l.seller=k.seller AND l.oid=k.oid AND l.origin=k.origin AND l.active=1
                    LEFT JOIN scma_shipment s ON s.id=l.shipment AND s.customer=k.customer AND s.seller IN ('scm',k.seller)
                    WHERE k.valid=1 AND """+where+"""
                    ORDER BY CASE WHEN s.state IN ('paid','accepted') THEN 0 WHEN k.state='requested' THEN 1
                             WHEN s.state IN ('pending','ready','preparing','review') THEN 2
                             WHEN k.state='kept' THEN 3 ELSE 4 END,
                             COALESCE(s.started,k.created) DESC,s.id,k.created DESC,k.oid DESC,k.seller,k.origin LIMIT ? OFFSET ?""",
                 *args,PAGE+1,(page-1)*PAGE)
    from scm_stack_ship import FEE, _rows
    result=[]
    groups={}
    numbers={}
    for r in rows[:PAGE]:
        # A mixed receipt may have a display number distinct from its Sapo ID.
        # Give all parts the same customer-facing number, including local sibling IDs.
        oid=scm_winpay.provider_id(r['oid'])
        if oid not in numbers:
            dispatch=tx.one('SELECT number FROM scma_partner_dispatch WHERE oid=? ORDER BY cid LIMIT 1',oid)
            numbers[oid]=dispatch['number'] if dispatch else r['number']
        row=dict(id=r['token'],number=numbers[oid],created=r['created'],state=r['state'],
                 lines=json.loads(r['lines']),warehouse='SCM Hobby Store',warehouseKey='scm',
                 ready=ready(tx,r),ship=None)
        if r['shipment']:
            key=r['shipment']
            if key not in groups:
                # Check every linked row, even outside this page or owner filter.
                items=_rows(tx,key)
                groups[key]=len(items)==r['n'] and all(
                    item['valid'] and item['customer']==r['customer'] and ready(tx,item) for item in items)
            row['ship']=dict(id=key,state=r['stage'],count=r['n'],expires=r['expires'],
                             fee=FEE,carrier=r['carrier'],tracking=r['tracking'],ready=groups[key])
        if not r['shipment'] and r['state']=='collected':
            from scm_shipping import bundled
            combined=bundled(tx,r)
            if combined:row['ship']=dict(combined,state='sent',bundled=True,fee=0,ready=True)
        if mine:
            row.update(canRate=False)
            if r['state']=='kept':
                label=tx.one('''SELECT COALESCE(d.tracking,a.tracking) AS tracking,p.id AS pack
                        FROM scma_pack_item i JOIN scma_pack p ON p.id=i.pack
                        LEFT JOIN scma_spx_direct d ON d.pack=p.id AND d.state='booked'
                        LEFT JOIN scma_sapo_ship_sync a ON a.pack=p.id AND a.oid=p.anchor
                              AND a.state='synced' AND a.tracking LIKE 'SPX%'
                        WHERE p.sent IS NULL AND p.customer=? AND i.item=?
                              AND (d.tracking IS NOT NULL OR a.tracking IS NOT NULL)''',cid,'k'+r['token'])
                if label:row['ship']=dict(state='booked',tracking=label['tracking'],
                                  id=label['pack'],carrier='SPX Express',ready=True)
        else:
            row.update(customer=r['customer'],warehouse=r['name'] or 'SCM Hobby Store')
        result.append(row)
    out=dict(rows=result,more=len(rows)>PAGE,page=page)
    if mine and page==1:
        parcels=_recent_parcels(tx,cid)
        if parcels:out['parcels']=parcels
    return out


def _read(api,oid):
    try:
        with api.client() as c:return orders._single(api,c,oid,buyer_id=True)
    except Exception:
        raise Stop('orders_unavailable',503) from None


def _retail(tx,order,now):
    from scm_offer_receipts import release_ok
    if not release_ok(tx,order):return
    # Never claim warehouse lines for SCM even when a partner is revoked,
    # or if a SKU or variant was edited after purchase.
    pids=set()
    variants=set()
    for item in tx.rows("SELECT pid,variants FROM scma_partner_product WHERE pid IS NOT NULL"):
        pids.add(item['pid'])
        variants.update(json.loads(item['variants'] or '{}'))
    for item in tx.rows("SELECT pid,variant FROM scma_winpay WHERE pid IS NOT NULL"):
        pids.add(item['pid'])
        variants.add(item['variant'])
    items={}
    for line in order.get('line_items') or []:
        if not isinstance(line,dict):return
        pid=canonical_id(line.get('product_id'))
        variant=canonical_id(line.get('variant_id'))
        sku=orders._text(line.get('sku'))
        title=orders._text(line.get('title') or line.get('name'))
        if (not pid or not variant or not title or pid in pids or variant in variants
                or line.get('requires_shipping') is not True
                or sku.upper().startswith(('SCM-SP-','SCM-SI-','SCM-WIN-','SCMA-WIN-','SCM-AUCTION-HOLD'))):
            continue
        items[variant]=dict(pid=pid,name=title,created=0,sku=sku)
    return orders._project(order,items,now)


def _missing(tx,order):
    """Select only missing inventory candidates. Line verification happens on full reads."""
    oid=canonical_id(order.get('id'))
    existing={r['seller'] for r in tx.rows("""SELECT seller FROM scma_partner_stack
                WHERE oid=? AND origin IN ('partner','retail')""",oid)}
    sources=set()
    for line in order.get('line_items') or ():
        if not isinstance(line,dict):continue
        pid=canonical_id(line.get('product_id'))
        variant=canonical_id(line.get('variant_id'))
        if not variant:continue
        win=tx.one("""SELECT w.oid,a.cid FROM scma_winpay w
                      LEFT JOIN scma_partner_lot a ON a.lot=w.lot
                      WHERE w.variant=?""",variant)
        if win:
            if win['cid'] and scm_winpay.provider_id(win['oid'])==oid:sources.add(win['cid'])
            continue
        seller=tx.one("""SELECT cid FROM scma_partner_product
                     WHERE pid=? AND stage='published'""",pid) if pid else None
        if seller:sources.add(seller['cid'])
        elif line.get('requires_shipping') is True and pid:sources.add('scm')
    return sources-existing


def _discover(engine,cid,oid):
    order=_read(engine.provider,oid)
    require(canonical_id(order.get('id'))==oid and buyer(order)==cid and
            order.get('financial_status')=='paid' and not order.get('cancelled_on')
            and not order.get('closed_on') and not order.get('refunds')
            and orders._delivery(order)=='stack','changed')
    with engine.db.tx() as tx:
        now=engine.db.now()
        for seller in _missing(tx,order):
            if seller=='scm':
                result=_retail(tx,order,now)
                if result and result[2] and result[0]['payment']=='paid':
                    _insert(tx,'scm',cid,'retail',result[0],result[1],'kept')
                    tx.do("INSERT INTO scma_stack_event VALUES('scm',?,'retail','syncStack',?,?)",oid,cid,now)
            else:
                # Sapo identity, paid line, seller and auction ownership must
                # all agree. This cannot mark goods received, handed over or paid out.
                result=orders._project(order,orders._owned(tx,seller,owner=True),now)
                if result and result[2] and result[0]['payment']=='paid':
                    orders._record(tx,seller,result,now,order)


def discover_mine(engine,cid):
    """Best-effort import of a signed buyer's recent paid, unfulfilled SCM orders.

    Neither the filter nor a customer-supplied order number grants access.
    Only full Sapo reads can create missing rows. Never overwrite existing
    inventory, shipment reservations or handovers with a search result.
    """
    from scm_identity import throttle
    api=engine.provider
    if not hasattr(api,'client'):return
    try:
        throttle('my-stack-sync:'+cid,1)
        with api.client() as c:
            fields='id,customer_id,financial_status,cancelled_on,closed_on,shipping_lines,line_items'
            query=dict(customer_id=cid,limit=100,page=1)
            try:
                recent=api.read(c,'orders.json',fields=fields,**query)['orders']
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code not in (400,422):raise
                recent=None
            if recent is None or any('customer_id' not in r or 'shipping_lines' not in r or
                    'line_items' not in r for r in recent):
                recent=api.read(c,'orders.json',**query)['orders']
            require(type(recent) is list and len(recent)<=100,'orders_unavailable')
            possible=[]
            for r in recent:
                if (buyer(r)!=cid or not canonical_id(r.get('id')) or r.get('financial_status')!='paid'
                        or r.get('cancelled_on') or r.get('closed_on') or orders._delivery(r)!='stack'):
                    continue
                possible.append(r)
        with engine.db.tx() as tx:
            missing=list(dict.fromkeys(canonical_id(r['id']) for r in possible if _missing(tx,r)))
        for oid in missing[:6]:
            try:_discover(engine,cid,oid)
            except Stop:continue
    except (Stop,httpx.HTTPError,KeyError,ValueError,TypeError,AttributeError):
        # Existing custody remains available during provider rate limits.
        return


def _sync(engine,cid,oid):
    order=_read(engine.provider,oid)
    who=buyer(order)
    with engine.db.tx() as tx:
        now=engine.db.now()
        row,signature,active=_retail(tx,order,now) or ({},None,False)
        old=tx.one("SELECT * FROM scma_partner_stack WHERE seller='scm' AND origin='retail' AND oid=?",oid)
        valid=bool(who and row.get('payment')=='paid' and row.get('delivery')=='stack' and
                   (active or (old and old['state']=='collected')))
        if old:
            valid=valid and who==old['customer'] and signature==old['fingerprint']
            tx.do('UPDATE scma_partner_stack SET valid=? WHERE token=?',int(valid),old['token'])
        elif valid:_insert(tx,'scm',who,'retail',row,signature,'kept')
        if valid:tx.do("INSERT INTO scma_stack_event VALUES('scm',?,'retail','syncStack',?,?)",oid,cid,now)
    require(valid,'changed')
    return dict(saved=True)


def _authorize(tx,cid,owner,token,op,now):
    from scm_shipping import locked
    row=tx.one('SELECT * FROM scma_partner_stack WHERE token=? AND valid=1',token)
    require(row,'forbidden',403)
    if op=='releaseStack':require(owner,'forbidden',403)
    else:require(row['customer']==cid,'forbidden',403)
    require(row['state']==('kept' if op=='requestPickup' else 'requested'),'changed')
    require(not reserved(tx,row) and not locked(tx,'k'+token,now),'ship_busy')
    if op!='cancelPickup':require(ready(tx,row),'ship_waiting')
    if gifts.is_gift(row['oid']):gifts.verify(tx,row)
    return row


def _verify(tx,r,order,now,op):
    oid=scm_winpay.provider_id(r['oid'])
    if (buyer(order)!=r['customer'] or canonical_id(order.get('id'))!=oid
            or not scm_winpay.paid_group_ok(tx,oid,order) or not orders.offers.release_ok(tx,order)):return False
    wins=_wins(tx,r['oid'],r['seller']) if r['origin']!='retail' else []
    if ((wins[0]['lot'] if wins else None)!=r['lot'] or not _paid_wins(wins,r['customer'],order,'stack')
            or any(w['collected_at'] is not None for w in wins)):return False
    if r['origin']=='retail':p=_retail(tx,order,now)
    elif r['origin']=='winner':
        if len(wins)!=1:return False
        win=wins[0]
        p=orders._project(order,{win['variant']:dict(win,oid=oid)},now)
    else:
        p=orders._project(order,orders._owned(tx,r['seller'],owner=True),now)
        dispatch=orders._previous(tx,r['seller'],r['oid'])
        if (not dispatch or dispatch['fingerprint']!=r['fingerprint']
                or dispatch['state'] not in ('new','accepted','packed','kept')):return False
    return bool(p and p[2] and p[0]['payment']=='paid' and p[0]['delivery']=='stack'
                and (not r['fingerprint'] or p[1]==r['fingerprint']))


def handle(engine,cid,owner,data):
    """Caller authenticates the viewer and owner bit, never take them from data."""
    op=data.get('op')
    require(cid and canonical_id(cid)==cid,'forbidden',403)
    if op in ('stack','myStack'):
        with engine.db.tx() as tx:return _list(tx,cid,owner,data)
    require(op in ('syncStack','requestPickup','cancelPickup','releaseStack','rateSeller') and data.get('confirm')==op)
    token=data.get('id')
    if op=='syncStack':
        require(owner,'forbidden',403)
        require(canonical_id(token))
        return _sync(engine,cid,canonical_id(token))
    require(type(token) is str and len(token)==32)
    require(op!='rateSeller','forbidden',403)
    with engine.db.tx() as tx:
        row=_authorize(tx,cid,owner,token,op,engine.db.now())
    # Nothing in the request can choose the Sapo order or supply its contents.
    oid=scm_winpay.provider_id(row['oid']) if row['origin']=='winner' else row['oid']
    order=None if op=='cancelPickup' or gifts.is_gift(oid) else _read(engine.provider,oid)
    with engine.db.tx() as tx:
        now=engine.db.now()
        if row['lot']:_mirror(tx,row['customer'],None)
        row=_authorize(tx,cid,owner,token,op,engine.db.now())
        valid=(op=='cancelPickup' or gifts.is_gift(row['oid']) or
               order is not None and _verify(tx,row,order,now,op))
        if not valid:
            tx.do('UPDATE scma_partner_stack SET valid=0 WHERE token=?',token)
        else:
            if op=='releaseStack':collect(tx,row,now,actor=cid)
            state={'requestPickup':'requested','cancelPickup':'kept','releaseStack':'collected'}[op]
            # Rotate references to defeat stale releases after cancellation.
            require(tx.do('UPDATE scma_partner_stack SET state=?,token=? WHERE token=? AND state=?',
                    state,secrets.token_hex(16),token,row['state']).rowcount==1,'changed')
            tx.do('INSERT INTO scma_stack_event VALUES(?,?,?,?,?,?)',
                  row['seller'],row['oid'],row['origin'],op,cid,now)
    require(valid,'changed')
    return dict(saved=True)
