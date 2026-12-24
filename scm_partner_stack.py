"""Keep Stack custody and anonymous partner ratings. Sapo orders are read-only."""
import json
import secrets
import httpx

from scm_evidence import canonical_id
from scm_identity import require, Stop
import scm_partner_orders as orders
import scm_winpay

SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_partner_stack(
 token TEXT NOT NULL UNIQUE, seller TEXT NOT NULL, oid TEXT NOT NULL, customer TEXT NOT NULL,
 origin TEXT NOT NULL CHECK(origin IN ('partner','retail','winner')), lot TEXT,
 number TEXT NOT NULL, created BIGINT NOT NULL, lines TEXT NOT NULL, fingerprint TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('kept','requested','collected','sent')),
 valid INTEGER NOT NULL DEFAULT 1 CHECK(valid IN (0,1)),
 stars INTEGER CHECK(stars IS NULL OR (stars BETWEEN 1 AND 5 AND seller<>customer AND origin='partner')),
 PRIMARY KEY(seller,oid,origin));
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


def _win(tx,oid,seller):
    return tx.one("""SELECT w.lot,w.cid,w.pid,w.variant,w.sku,w.oid,w.state,w.fulfillment,
               w.started AS created,w.collected_at,i.title AS name,s.status,s.price
           FROM scma_winpay w JOIN scma_sale s ON w.lot=s.lot JOIN scma_item i ON i.id=w.lot
           LEFT JOIN scma_partner_lot a ON w.lot=a.lot
           WHERE w.oid=? AND COALESCE(a.cid,'scm')=? AND w.cid=s.leader""",oid,seller)


def record(tx,cid,order,projection,now):
    """Pin a verified buyer only at dispatch. Anonymous scans can invalidate, never reassign."""
    oid=canonical_id(order.get('id'))
    if not oid:return
    dispatch=orders._previous(tx,cid,oid)
    if not dispatch or dispatch['state'] not in ('kept','sent'):return
    old=tx.one("""SELECT customer,lot,fingerprint FROM scma_partner_stack
                  WHERE seller=? AND oid=? AND origin='partner'""",cid,oid)
    who=buyer(order)
    if not who and not old:return
    row,signature,_=projection or ({},None,False)
    stack=dispatch['state']=='kept'
    win=_win(tx,oid,cid)
    valid=(row.get('id')==oid and signature==dispatch['fingerprint']
           and row.get('delivery')==('stack' if stack else 'ship')
           and row.get('payment')=='paid' and not order.get('refunds')
           and not order.get('cancelled_on'))
    if old:
        # Narrow scans may lack paid_on when the transaction API supplied the
        # timestamp. Only an authenticated fresh read may restore eligibility.
        if (not who and orders._needs_time(order) and signature==old['fingerprint']
                and 'customer_id' not in order and 'customer' not in order):return
        if 'customer_id' in order or 'customer' in order:
            valid=valid and who==old['customer']
        valid=valid and signature==old['fingerprint'] and old['lot']==(win and win['lot'])
    if win:
        valid=valid and win['cid']==(who or old['customer']) and win['state']==win['status']=='paid'
    if old:
        if who or not valid:
            tx.do("""UPDATE scma_partner_stack SET valid=?
                     WHERE seller=? AND oid=? AND origin='partner'""",int(bool(valid)),cid,oid)
    elif valid and who:
        _insert(tx,cid,who,'partner',row,signature,dispatch['state'],win and win['lot'])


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
    scope=' AND seller=?' if warehouse else ' AND customer=?'
    tx.do("""UPDATE scma_partner_stack SET state='collected'
             WHERE lot IS NOT NULL AND state IN ('kept','requested')
               AND EXISTS(SELECT 1 FROM scma_winpay w WHERE w.lot=scma_partner_stack.lot
                          AND w.collected_at IS NOT NULL)"""+scope,warehouse or viewer)
    tx.do("""UPDATE scma_partner_stack SET valid=0 WHERE valid=1 AND lot IS NOT NULL
             AND NOT EXISTS(SELECT 1 FROM scma_winpay w JOIN scma_sale s ON s.lot=w.lot
               LEFT JOIN scma_partner_lot a ON a.lot=w.lot
               WHERE w.lot=scma_partner_stack.lot AND w.oid=scma_partner_stack.oid AND w.state='paid'
               AND s.status='paid' AND s.leader=w.cid AND w.cid=scma_partner_stack.customer
               AND COALESCE(a.cid,'scm')=scma_partner_stack.seller)"""+scope,warehouse or viewer)


def reserved(tx,row):
    return tx.one('''SELECT shipment FROM scma_ship_line WHERE seller=? AND oid=?
                    AND origin=? AND active=1''',row['seller'],row['oid'],row['origin'])


def _list(tx,cid,owner,data):
    from scm_partner import require_partner
    mine=data['op']=='myStack'
    page=data.get('page',1)
    require(type(page) is int and 1<=page<=10000)
    if mine:
        warehouse=None
        where,args='k.customer=?',[cid]
    else:
        warehouse=data.get('id') if owner else data.get('id',cid)
        require(warehouse=='scm' or (warehouse and canonical_id(warehouse)==warehouse))
        if not owner:
            require(warehouse==cid,'forbidden',403)
            require_partner(tx,cid)
        where,args="k.seller=? AND k.state<>'sent'",[warehouse]
        if data.get('customer') not in ('',None):
            customer=canonical_id(data['customer'])
            require(customer)
            where+=' AND k.customer=?'
            args.append(customer)
    _mirror(tx,cid,warehouse)
    rows=tx.rows("""SELECT k.*,p.name,s.id AS shipment,s.state AS stage,s.n,s.expires,s.carrier,s.tracking
                    FROM scma_partner_stack k LEFT JOIN scma_partner p ON p.cid=k.seller
                    LEFT JOIN scma_ship_line l ON l.seller=k.seller AND l.oid=k.oid AND l.origin=k.origin AND l.active=1
                    LEFT JOIN scma_shipment s ON s.id=l.shipment AND s.customer=k.customer AND s.seller=k.seller
                    WHERE k.valid=1 AND """+where+"""
                    ORDER BY CASE WHEN s.state IN ('paid','accepted') THEN 0 WHEN k.state='requested' THEN 1
                             WHEN s.state IN ('pending','ready','preparing','review') THEN 2
                             WHEN k.state='kept' THEN 3 ELSE 4 END,
                             COALESCE(s.started,k.created) DESC,s.id,k.created DESC,k.oid DESC,k.seller,k.origin LIMIT ? OFFSET ?""",
                 *args,PAGE+1,(page-1)*PAGE)
    from scm_stack_ship import FEE
    result=[]
    warehouses={'scm':'scm'}
    for r in rows[:PAGE]:
        row=dict(id=r['token'],number=r['number'],created=r['created'],state=r['state'],
                 lines=json.loads(r['lines']),warehouse=r['name'] or 'SCM Hobby Store')
        row['warehouseKey']=warehouses.setdefault(r['seller'],'w'+str(len(warehouses)))
        row['ship']=dict(id=r['shipment'],state=r['stage'],count=r['n'],expires=r['expires'],
                         fee=FEE,carrier=r['carrier'],tracking=r['tracking']) if r['shipment'] else None
        if mine:
            row.update(stars=r['stars'],canRate=r['origin']=='partner' and r['seller']!=cid and not r['stars'])
        else:row.update(customer=r['customer'])
        result.append(row)
    return dict(rows=result,more=len(rows)>PAGE,page=page)


def _read(api,oid):
    try:
        with api.client() as c:return orders._single(api,c,oid,buyer_id=True)
    except Exception:
        raise Stop('orders_unavailable',503) from None


def _retail(tx,order,now):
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
                if not any(l.get('requires_shipping') is True and not
                        str(l.get('sku') or '').upper().startswith(('SCM-WIN-','SCM-SI-','SCM-SP-','SCMA-WIN-'))
                        for l in r.get('line_items') or []):continue
                possible.append(canonical_id(r['id']))
        with engine.db.tx() as tx:
            missing=[oid for oid in dict.fromkeys(possible) if not tx.one(
                "SELECT 1 FROM scma_partner_stack WHERE seller='scm' AND origin='retail' AND oid=?",oid)]
        for oid in missing[:6]:
            try:_sync(engine,cid,oid,discover=True)
            except Stop:continue
    except (Stop,httpx.HTTPError,KeyError,ValueError,TypeError,AttributeError):
        # Existing custody remains available during provider rate limits.
        return


def _sync(engine,cid,oid,*,discover=False):
    order=_read(engine.provider,oid)
    who=buyer(order)
    with engine.db.tx() as tx:
        now=engine.db.now()
        row,signature,active=_retail(tx,order,now) or ({},None,False)
        old=tx.one("SELECT * FROM scma_partner_stack WHERE seller='scm' AND origin='retail' AND oid=?",oid)
        if discover:require(not old and who==cid,'changed')
        valid=bool(who and row.get('payment')=='paid' and row.get('delivery')=='stack' and
                   (active or (old and old['state']=='collected')))
        if old:
            valid=valid and who==old['customer'] and signature==old['fingerprint']
            tx.do('UPDATE scma_partner_stack SET valid=? WHERE token=?',int(valid),old['token'])
        elif valid:_insert(tx,'scm',who,'retail',row,signature,'kept')
        if valid:tx.do("INSERT INTO scma_stack_event VALUES('scm',?,'retail','syncStack',?,?)",oid,cid,now)
    require(valid,'changed')
    return dict(saved=True)


def _authorize(tx,cid,owner,token,op):
    from scm_partner import require_partner
    row=tx.one('SELECT * FROM scma_partner_stack WHERE token=? AND valid=1',token)
    require(row,'forbidden',403)
    if op=='releaseStack':
        if not owner:
            require(row['seller']==cid,'forbidden',403)
            require_partner(tx,cid)
    else:require(row['customer']==cid,'forbidden',403)
    if op=='rateSeller':
        require(row['origin']=='partner' and row['seller']!=cid,'forbidden',403)
        require(row['stars'] is None,'changed')
    else:
        require(row['state']==('kept' if op=='requestPickup' else 'requested'),'changed')
        require(not reserved(tx,row),'ship_busy')
    return row


def _verify(tx,r,order,now,op):
    oid=scm_winpay.provider_id(r['oid']) if r['origin']=='winner' else r['oid']
    if buyer(order)!=r['customer'] or canonical_id(order.get('id'))!=oid:return False
    win=_win(tx,r['oid'],r['seller']) if r['lot'] else None
    if r['lot'] and (not win or win['cid']!=r['customer'] or win['lot']!=r['lot']
                      or win['state']!='paid' or win['status']!='paid'):return False
    if r['origin']=='retail':p=_retail(tx,order,now)
    elif r['origin']=='winner':p=orders._project(order,{win['variant']:dict(win,oid=oid)},now)
    else:
        p=orders._project(order,orders._owned(tx,r['seller'],owner=True),now)
        dispatch=orders._previous(tx,r['seller'],r['oid'])
        if (not dispatch or dispatch['fingerprint']!=r['fingerprint']
                or dispatch['state']!=('sent' if r['state']=='sent' else 'kept')):return False
    if not p or p[0]['payment']!='paid':return False
    if p[0]['delivery']!=('ship' if r['state']=='sent' else 'stack'):return False
    if r['fingerprint'] and p[1]!=r['fingerprint']:return False
    return op=='rateSeller' or p[2]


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
    stars=data.get('stars')
    if op=='rateSeller':require(type(stars) is int and 1<=stars<=5)
    with engine.db.tx() as tx:
        row=_authorize(tx,cid,owner,token,op)
    # Nothing in the request can choose the Sapo order or supply its contents.
    oid=scm_winpay.provider_id(row['oid']) if row['origin']=='winner' else row['oid']
    order=None if op=='cancelPickup' else _read(engine.provider,oid)
    with engine.db.tx() as tx:
        now=engine.db.now()
        if row['lot']:_mirror(tx,row['customer'],None)
        row=_authorize(tx,cid,owner,token,op)
        valid=order is None or _verify(tx,row,order,now,op)
        if not valid:
            tx.do('UPDATE scma_partner_stack SET valid=0 WHERE token=?',token)
        else:
            if op=='rateSeller':
                require(tx.do('UPDATE scma_partner_stack SET stars=? WHERE token=? AND stars IS NULL',stars,token).rowcount==1,'changed')
            else:
                if op=='releaseStack' and row['lot']:scm_winpay.collected(tx,row['lot'],now)
                state={'requestPickup':'requested','cancelPickup':'kept','releaseStack':'collected'}[op]
                # Rotate the reference on each transition to defeat stale releases
                # after cancelling and then requesting pickup again.
                require(tx.do('UPDATE scma_partner_stack SET state=?,token=? WHERE token=? AND state=?',
                        state,secrets.token_hex(16),token,row['state']).rowcount==1,'changed')
            tx.do('INSERT INTO scma_stack_event VALUES(?,?,?,?,?,?)',
                  row['seller'],row['oid'],row['origin'],op,cid,now)
    require(valid,'changed')
    return dict(saved=True)
