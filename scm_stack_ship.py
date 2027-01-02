"""One paid Sapo shipping service per parcel of already-paid Keep Stack items.

Custody stays with the warehouse until the operator records a tracking number.
The buyer's address is private, disclosed only for an accepted paid request and
removed at dispatch or cancellation. No bank or Sapo order is created here.
"""
from datetime import datetime, timezone
import json
import re
import secrets
import threading
import time

from scm_bank import bank_id, norm, GATEWAY
from scm_evidence import canonical_id, instant, vnd
from scm_identity import ADMIN, HOST, require, Stop
import scm_partner_stack as stack
import scm_ny_stack as gifts
import scm_winpay as pay

FEE=20000
LEASE=900
LOCKS=[threading.Lock() for _ in range(64)]
OPS=('startShip','payShip','cancelShip','acceptShip','shipAddress','sendShip')
SCHEMA="""
CREATE INDEX IF NOT EXISTS scma_stack_by_lot ON scma_partner_stack(lot);
CREATE TABLE IF NOT EXISTS scma_shipment(
 id TEXT PRIMARY KEY, seller TEXT NOT NULL, customer TEXT NOT NULL,
 name TEXT NOT NULL, phone TEXT NOT NULL, address TEXT NOT NULL,
 started INTEGER NOT NULL, expires INTEGER NOT NULL, n INTEGER NOT NULL CHECK(n BETWEEN 1 AND 40),
 state TEXT NOT NULL CHECK(state IN ('preparing','ready','pending','paid','accepted','sent','review','cancelled')),
 sku TEXT NOT NULL UNIQUE, pid TEXT UNIQUE, variant TEXT UNIQUE,
 oid TEXT UNIQUE, ref TEXT UNIQUE, receipt TEXT UNIQUE, paid_at INTEGER,
 carrier TEXT, tracking TEXT, sent_at INTEGER, checked INTEGER NOT NULL DEFAULT 0,
 cleanup INTEGER NOT NULL DEFAULT 0,
 CHECK(state NOT IN ('paid','accepted','sent') OR
       (oid IS NOT NULL AND ref IS NOT NULL AND receipt IS NOT NULL AND paid_at IS NOT NULL)),
 CHECK(state<>'sent' OR (tracking IS NOT NULL AND carrier IS NOT NULL AND sent_at IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS scma_ship_work ON scma_shipment(state,checked);
CREATE TABLE IF NOT EXISTS scma_ship_line(
 shipment TEXT NOT NULL REFERENCES scma_shipment(id),
 seller TEXT NOT NULL, oid TEXT NOT NULL, origin TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
 PRIMARY KEY(shipment,seller,oid,origin),
 FOREIGN KEY(seller,oid,origin) REFERENCES scma_partner_stack(seller,oid,origin)
);
CREATE UNIQUE INDEX IF NOT EXISTS scma_ship_once ON scma_ship_line(seller,oid,origin) WHERE active=1;
CREATE TABLE IF NOT EXISTS scma_ship_event(
 shipment TEXT NOT NULL REFERENCES scma_shipment(id), actor TEXT NOT NULL,
 action TEXT NOT NULL, at INTEGER NOT NULL)
"""


def _lock(key):
    return LOCKS[hash(key)%len(LOCKS)]


def _get(tx,key):
    return tx.one('SELECT * FROM scma_shipment WHERE id=?',key)


def _event(tx,key,who,action,t):
    tx.do('INSERT INTO scma_ship_event VALUES(?,?,?,?)',key,who,action,t)


def _rows(tx,key):
    return tx.rows("""SELECT k.* FROM scma_ship_line l JOIN scma_partner_stack k
                 ON k.seller=l.seller AND k.oid=l.oid AND k.origin=l.origin
                 WHERE l.active=1 AND l.shipment=? ORDER BY k.created,k.oid,k.origin""",key)


def _clean(value,low,high,reason):
    require(type(value) is str and len(value)<=high and all(
            c.isprintable() or c in '\n\r\t' for c in value),reason)
    value=' '.join(value.split())
    require(low<=len(value)<=high and not re.search('[<>]',value),reason)
    return value


def _recipient(data):
    name=_clean(data.get('name'),2,100,'ship_address')
    phone=re.sub(r'[ ().-]','',_clean(data.get('phone'),9,24,'ship_phone'))
    phone=re.sub(r'^\+?84','0',phone)
    require(re.fullmatch('0[35789][0-9]{8}',phone),'ship_phone')
    address=_clean(data.get('address'),12,350,'ship_address')
    return name,phone,address


def _available(tx,cid,ids,now):
    from scm_shipping import locked
    rows=[]
    for token in ids:
        r=tx.one('SELECT * FROM scma_partner_stack WHERE token=? AND valid=1 AND customer=?',token,cid)
        require(r,'forbidden',403)
        require(r['state']=='kept' and not stack.reserved(tx,r) and not locked(tx,'k'+token,now),'ship_busy')
        rows.append(r)
    return rows


def _originals(api,rows):
    # Multiple auction wins may point to one Sapo order. Read it only once.
    return {oid:stack._read(api,oid) for oid in dict.fromkeys(
            pay.provider_id(r['oid']) for r in rows if not gifts.is_gift(r['oid']))}


def _verify(tx,rows,orders,t):
    for row in rows:
        if gifts.is_gift(row['oid']):
            require(row['state']=='kept','changed')
            gifts.verify(tx,row)
            continue
        order=orders.get(pay.provider_id(row['oid']))
        require(order and row['valid'] and row['state']=='kept' and
                stack._verify(tx,row,order,t,'ship'),'changed')


def _authorized(tx,key,cid,owner,op):
    q=_get(tx,key)
    require(q,'forbidden',403)
    if op in ('payShip','cancelShip'):
        require(q['customer']==cid,'forbidden',403)
    else:
        require(owner,'forbidden',403)
    return q


def _payload(q):
    return dict(name='Phí giao hàng Keep Stack · '+q['id'][:8].upper(),
        alias=q['sku'].lower(),published_on=None,product_type='Dịch vụ giao hàng',
        vendor='SCM Hobby Store',tags=pay.TAG,
        content='<p>Phí giao một kiện hàng Keep Stack. Chỉ thanh toán từ yêu cầu gửi hàng của bạn.</p>',
        variants=[dict(sku=q['sku'],price=FEE,requires_shipping=False,
            inventory_management='bizweb',inventory_policy='deny',inventory_quantity=0)])


def _stock(api,c,q):
    p=api.read(c,'products/'+q['pid']+'.json')['product']
    require(canonical_id(p.get('id'))==q['pid'] and p.get('alias')==q['sku'].lower()
            and pay.TAG in str(p.get('tags') or '') and len(p.get('variants') or [])==1,'review')
    v=p['variants'][0]
    require(canonical_id(v.get('id'))==q['variant'] and v.get('sku')==q['sku']
        and v.get('requires_shipping') is False and vnd(v.get('price'))==FEE
        and v.get('inventory_policy')=='deny' and v.get('inventory_management')=='bizweb'
        and type(v.get('inventory_quantity')) is int and v['inventory_quantity'] in (0,1),'review')
    return bool(p.get('published_on')),v['inventory_quantity']


def _hide(db,api,c,q):
    if not q['cleanup']:return
    shown,stock=_stock(api,c,q)
    if shown:pay._put(c,q,published_on=None)
    if stock:pay._stock(c,q,0)
    require(_stock(api,c,q)==(False,0),'review')
    with db.tx() as tx:
        tx.do('UPDATE scma_shipment SET cleanup=0 WHERE id=? AND pid=?',q['id'],q['pid'])


def _cancel(tx,q,t,actor):
    require(q['state'] in ('ready','preparing','pending','review') and not q['ref'],'changed')
    tx.do("""UPDATE scma_shipment SET state='cancelled',name='',phone='',address=''
             WHERE id=?""",q['id'])
    tx.do('UPDATE scma_ship_line SET active=0 WHERE shipment=?',q['id'])
    _event(tx,q['id'],actor,'cancelled',t)


def _ticket(q):
    return dict(id=q['id'],state='ready',variant=q['variant'],sku=q['sku'],amount=FEE,expires=q['expires'])


def _publish(db,api,q):
    key=q['id']
    with api.client() as c:
        res=c.post(ADMIN+'products.json',json={'product':_payload(q)})
        res.raise_for_status()
        p=res.json()['product']
        pid=canonical_id(p.get('id'))
        vs=p.get('variants') or []
        if pid and not vs:vs=api.read(c,'products/'+pid+'.json')['product']['variants']
        require(pid and len(vs)==1 and vs[0].get('sku')==q['sku'] and canonical_id(vs[0].get('id')),'review')
        with db.tx() as tx:
            require(tx.do("""UPDATE scma_shipment SET pid=?,variant=?,cleanup=1
                          WHERE id=? AND state='preparing' AND pid IS NULL""",
                          pid,str(vs[0]['id']),key).rowcount==1,'changed')
            q=_get(tx,key)
        require(_stock(api,c,q)==(False,0),'review')
        pay._stock(c,q,1)
        require(_stock(api,c,q)==(False,1),'review')
        pay._put(c,q,published_on=datetime.now(timezone.utc).isoformat(timespec='seconds'))
        require(_stock(api,c,q)==(True,1),'review')
        with db.tx() as tx:
            require(db.now()<q['expires'] and len(_rows(tx,key))==q['n'],'changed')
            require(tx.do("""UPDATE scma_shipment SET state='ready' WHERE id=?
                          AND state='preparing'""",key).rowcount==1,'changed')
        return _ticket(q)


def _start(engine,cid,data):
    ids=data.get('ids')
    require(type(ids) is list and 1<=len(ids)<=40 and all(
            type(k) is str and re.fullmatch('[a-f0-9]{32}',k) for k in ids) and len(set(ids))==len(ids),'invalid')
    name,phone,address=_recipient(data)
    db,api=engine.db,engine.provider
    with db.tx() as tx:rows=_available(tx,cid,ids,db.now())
    originals=_originals(api,rows)
    key=secrets.token_hex(16)
    with _lock(key):
        with db.tx() as tx:
            t=db.now()
            rows=_available(tx,cid,ids,db.now())
            _verify(tx,rows,originals,t)
            tx.do("""INSERT INTO scma_shipment(id,seller,customer,name,phone,address,started,expires,n,state,sku)
                    VALUES(?,?,?,?,?,?,?,?,?,'preparing',?)""",
                    key,'scm',cid,name,phone,address,t,t+LEASE,len(rows),
                    'SCM-WIN-SHIP-'+secrets.token_hex(12).upper())
            for r in rows:
                tx.do('INSERT INTO scma_ship_line(shipment,seller,oid,origin) VALUES(?,?,?,?)',
                      key,r['seller'],r['oid'],r['origin'])
            _event(tx,key,cid,'start',t)
            q=_get(tx,key)
        try:
            return _publish(db,api,q)
        except Exception:
            # Before the ticket is issued the variant cannot have reached a
            # browser via this flow. Hide any bound stock before unlocking.
            with db.tx() as tx:q=_get(tx,key)
            if q['state']=='preparing':
                if q['cleanup']:
                    with api.client() as c:_hide(db,api,c,q)
                with db.tx() as tx:_cancel(tx,q,db.now(),'system')
            raise


def _evidence(q,oid,o,rows,t):
    """Validate the standalone fee, never infer payment from a form or cart."""
    require(canonical_id(oid)==oid and oid and canonical_id(o.get('id'))==oid
        and (not q['oid'] or q['oid']==oid) and not o.get('test') and o.get('source_name')=='web'
        and o.get('currency')=='VND' and stack.buyer(o)==q['customer']
        and vnd(o.get('total_price'))==FEE and vnd(o.get('total_discounts'))==0
        and not o.get('discount_codes') and not o.get('refunds'),'review')
    created=instant(o.get('created_on'))
    require(q['started']<=created<min(t+1,q['expires']),'review')
    shipping=o.get('shipping_lines')
    require(shipping in (None,[]) or (type(shipping) is list and len(shipping)==1
            and vnd(shipping[0].get('price'))==0),'review')
    lines=o.get('line_items')
    require(type(lines) is list and len(lines)==1,'review')
    line=lines[0]
    require(line.get('sku')==q['sku'] and canonical_id(line.get('variant_id'))==q['variant']
            and (line.get('product_id') is None or canonical_id(line['product_id'])==q['pid'])
            and type(line.get('quantity')) is int and line['quantity']==1
            and vnd(line.get('price'))==FEE and vnd(line.get('total_discount') or 0)==0
            and line.get('requires_shipping') is False,'review')
    require(type(rows) is list and all(type(r) is dict and not r.get('test') and
        canonical_id(r.get('id')) and canonical_id(r.get('order_id'))==oid for r in rows),'review')
    if o.get('cancelled_on'):
        require(created<=instant(o['cancelled_on'])<=t and not o.get('paid_on')
                and o.get('financial_status') in ('voided','unpaid','pending')
                and all((r.get('kind')=='void' and r.get('status')=='success') or
                    (r.get('kind') in ('sale','capture','authorization') and
                     r.get('status') in ('failure','error')) for r in rows),'review')
        return dict(state='cancelled')
    require(o.get('cancelled_on',True) is None and
            all(r.get('kind') in ('sale','capture','authorization') and
                r.get('status') in ('pending','success','failure','error') for r in rows),'review')
    if o.get('financial_status')=='pending' and not o.get('paid_on'):
        require(not any(r.get('status')=='success' and r['kind'] in ('sale','capture') for r in rows),'review')
        return dict(state='pending')
    ref=bank_id(o,rows)
    require(ref,'review')
    bank=next(r for r in rows if r['kind'] in ('sale','capture') and r['status']=='success')
    paid=instant(o.get('paid_on'))
    require(created<=paid<t+1 and created<=instant(bank.get('created_on'))<t+1
            and bank.get('currency')=='VND' and vnd(bank.get('amount'))==FEE,'review')
    return dict(state='paid',ref=ref,receipt=str(bank['id']),paid_at=int(paid))


def _unique(tx,key,oid,result):
    ref,receipt=result.get('ref'),result.get('receipt')
    require(not tx.one('SELECT 1 FROM scma_bank WHERE reference_hash=?',ref)
        and not tx.one('SELECT 1 FROM scma_intent WHERE receipt=? OR oid=?',receipt,oid)
        and not tx.one('SELECT 1 FROM scma_qr_test WHERE reference_hash=? OR receipt=? OR oid=?',ref,receipt,oid)
        and not tx.one('SELECT 1 FROM scma_winpay WHERE ref=? OR receipt=? OR oid=?',ref,receipt,oid)
        and not tx.one('SELECT 1 FROM scma_shipment WHERE id<>? AND (ref=? OR receipt=? OR oid=?)',
                       key,ref,receipt,oid),'review')


def _read_fee(api,c,oid):
    return (api.read(c,'orders/'+oid+'.json')['order'],
            api.read(c,'orders/'+oid+'/transactions.json')['transactions'])


def _record(db,q,oid,o,rows):
    key=q['id']
    with db.tx() as tx:
        t=db.now()
        require(_get(tx,key)==q and q['state'] in ('ready','pending','review'),'changed')
        try:
            result=_evidence(q,oid,o,rows,t)
            _unique(tx,key,oid,result)
        except (Stop,TypeError,KeyError,ValueError,AttributeError,StopIteration):
            # Do not expose or bind an order belonging to another account.
            result=dict(state='review')
            oid=q['oid']
        state=result['state']
        if state=='cancelled':
            tx.do('UPDATE scma_shipment SET oid=? WHERE id=?',oid,key)
            _cancel(tx,q,t,'sapo')
        else:
            tx.do("""UPDATE scma_shipment SET state=?,oid=?,ref=?,receipt=?,paid_at=?,checked=?
                     WHERE id=?""",state,oid,result.get('ref'),result.get('receipt'),
                     result.get('paid_at'),t,key)
            if q['state']!=state:_event(tx,key,'sapo',state,t)
        return _get(tx,key)


def _find(api,c,q,db,full=False):
    probe=dict(q,lot=q['id'],oid=None if full else q['oid'])
    return pay._find(api,c,probe,db,resuming=full)


def _review(db,q):
    with db.tx() as tx:
        tx.do("UPDATE scma_shipment SET state='review',checked=? WHERE id=?",db.now(),q['id'])
        if q['state']!='review':_event(tx,q['id'],'system','review',db.now())


def _check(engine,q,op=None):
    db,api=engine.db,engine.provider
    key=q['id']
    with api.client() as c:
        if q['state']=='preparing':
            if q['cleanup']:_hide(db,api,c,q)
            with db.tx() as tx:_cancel(tx,q,db.now(),'system')
            return
        if q['state'] not in ('ready','pending','review'):
            _hide(db,api,c,q)
            return
        release=q['state']=='ready' and (op=='cancelShip' or db.now()>=q['expires'])
        ids=_find(api,c,q,db,full=bool(op or release))
        if q['oid']:ids.add(q['oid'])
        if not ids and release:
            # Only a still-unused service can be withdrawn. Hide first, then
            # check the provider again before making custody available.
            unused=_stock(api,c,q)==(True,1)
            _hide(db,api,c,q)
            with db.tx() as tx:q=_get(tx,key)
            ids=_find(api,c,q,db,full=True)
            if not ids:
                if not unused:
                    _review(db,q)
                    raise Stop('review')
                with db.tx() as tx:_cancel(tx,q,db.now(),q['customer'] if op=='cancelShip' else 'system')
                return dict(saved=True)
        if len(ids)>1:
            _review(db,q)
            _hide(db,api,c,q)
            raise Stop('review')
        if ids:
            oid=next(iter(ids))
            o,rows=_read_fee(api,c,oid)
            q=_record(db,q,oid,o,rows)
            _hide(db,api,c,q)
            if op=='payShip' and q['state']=='pending':
                token,_=pay.receipt_fields(o,rows)
                return dict(id=key,state='pending',amount=FEE,receiptPage=HOST+'/checkout/thankyou/'+token)
            if op=='cancelShip' and q['state']=='cancelled':return dict(saved=True)
            if op:raise Stop('pending' if q['state']=='pending' else 'changed')
        elif q['state']=='ready':
            if op=='payShip':
                require(_stock(api,c,q)==(True,1) and db.now()<q['expires'],'pending')
                return _ticket(q)
        else:_hide(db,api,c,q)
    if op:raise Stop('changed')


def _fulfil(engine,key,cid,owner,op,data):
    db,api=engine.db,engine.provider
    if op=='sendShip':
        carrier=_clean(data.get('carrier'),2,60,'ship_tracking')
        tracking=_clean(data.get('tracking'),4,50,'ship_tracking')
        require(re.fullmatch('[0-9A-Za-z][0-9A-Za-z-]{3,49}',tracking),'ship_tracking')
    need='paid' if op=='acceptShip' else 'accepted'
    with db.tx() as tx:
        q=_authorized(tx,key,cid,owner,op)
        require(q['state']==need,'changed')
        rows=_rows(tx,key)
        require(len(rows)==q['n'],'changed')
        require(all(stack.ready(tx,r) for r in rows),'ship_waiting')
    originals=_originals(api,rows)
    with api.client() as c:
        order,transactions=_read_fee(api,c,q['oid'])
    with db.tx() as tx:
        now=db.now()
        from scm_shipping import locked
        require(not locked(tx,'s'+key,now),'ship_busy')
        if op=='sendShip':
            require(not tx.one('SELECT 1 FROM scma_gift_order WHERE shipment=?',key),'ship_busy')
        require(_authorized(tx,key,cid,owner,op)==q,'changed')
        rows=_rows(tx,key)
        require(len(rows)==q['n'] and all(r['customer']==q['customer'] and
                q['seller'] in ('scm',r['seller']) for r in rows),'changed')
        require(all(stack.ready(tx,r) for r in rows),'ship_waiting')
        _verify(tx,rows,originals,now)
        payment=_evidence(q,q['oid'],order,transactions,now)
        require(payment['state']=='paid' and payment['ref']==q['ref'] and
                payment['receipt']==q['receipt'] and payment['paid_at']==q['paid_at'],'review')
        if op=='shipAddress':
            # No address in any list, public snapshot, payment SKU or audit event.
            _event(tx,key,cid,op,now)
            return dict(name=q['name'],phone=q['phone'],address=q['address'],
                        lines=[line for row in rows for line in json.loads(row['lines'])])
        if op=='acceptShip':
            tx.do("UPDATE scma_shipment SET state='accepted' WHERE id=?",key)
        else:
            for r in rows:
                stack.collect(tx,r,now,shipment=key,actor=cid)
                require(tx.do("""UPDATE scma_partner_stack SET state='collected',token=?
                         WHERE token=? AND state='kept' AND valid=1""",
                         secrets.token_hex(16),r['token']).rowcount==1,'changed')
                tx.do('INSERT INTO scma_stack_event VALUES(?,?,?,?,?,?)',
                      r['seller'],r['oid'],r['origin'],op,cid,now)
            tx.do("""UPDATE scma_shipment SET state='sent',sent_at=?,carrier=?,tracking=?,
                    name='',phone='',address='' WHERE id=?""",now,carrier,tracking,key)
        _event(tx,key,cid,op,now)
    return dict(saved=True)


def handle(engine,cid,owner,data):
    op=data.get('op')
    require(op in OPS and data.get('confirm')==op and cid and canonical_id(cid)==cid,'invalid')
    require(engine.db.live and norm(engine.provider.gateway)==norm(GATEWAY),'offline')
    allowed={'op','confirm','proof','id'}
    if op=='startShip':
        require(set(data)<=(allowed-{'id'})|{'ids','name','phone','address'},'invalid')
        return _start(engine,cid,data)
    if op=='sendShip':allowed.update(('carrier','tracking'))
    key=data.get('id')
    require(set(data)<=allowed and type(key) is str and re.fullmatch('[a-f0-9]{32}',key),'invalid')
    with _lock(key):
        if op in ('payShip','cancelShip'):
            with engine.db.tx() as tx:
                q=_authorized(tx,key,cid,owner,op)
                require(q['state']=='ready' or (op=='payShip' and q['state']=='pending'),'changed')
            result=_check(engine,q,op)
            if op=='payShip' and result.get('saved'):raise Stop('expired')
            return result
        return _fulfil(engine,key,cid,owner,op,data)


def sweep(engine):
    db=engine.db
    with db.tx() as tx:
        t=db.now()
        due=tx.rows("""SELECT id FROM scma_shipment WHERE
                   (cleanup=1 AND state NOT IN ('ready','preparing')) OR
                   (state='preparing' AND started<=?-180) OR
                   (state='ready' AND (expires<=? OR checked<=?-10)) OR
                   (state='pending' AND checked<=?-15) OR
                   (state='review' AND checked<=?-180 AND started>=?-86400)
                   ORDER BY checked LIMIT 12""",t,t,t,t,t,t)
    failed=False
    for row in due:
        key=row['id']
        lock=_lock(key)
        if not lock.acquire(blocking=False):continue
        try:
            with db.tx() as tx:
                tx.do('UPDATE scma_shipment SET checked=? WHERE id=?',db.now(),key)
                q=_get(tx,key)
            _check(engine,q)
        except Exception:failed=True
        finally:lock.release()
    engine.info['stack_shipping']='retry' if failed else 'active'


def worker(engine):
    while engine.db:
        try:
            sweep(engine)
            from scm_shipping import reconcile
            reconcile(engine)
        except Exception:engine.info['stack_shipping']='retry'
        time.sleep(8)
