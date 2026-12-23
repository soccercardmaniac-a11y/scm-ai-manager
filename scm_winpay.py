"""Winner-only cart. No Sapo order is submitted and no money is taken here.

The authenticated cart is the sale row. Only a deliberate checkout request
leases a single quantity of a dedicated shippable Sapo variant. Never touch
normal merchandise. Only Sapo's authenticated order and bank reads settle it.
"""
from datetime import datetime, timezone
import re
import secrets
import threading
import time
import scm_nonpayment

from scm_bank import bank_id, norm, GATEWAY
from scm_auctions import payment_hours
from scm_evidence import canonical_id, instant, vnd
from scm_identity import ADMIN, require, Stop

TAG='scm-win-v1'
LEASE=900
LOCKS=[threading.Lock() for _ in range(64)]
SCHEMA="""
CREATE TABLE IF NOT EXISTS scma_winpay(
 lot TEXT PRIMARY KEY REFERENCES scma_sale(lot),
 cid TEXT NOT NULL, sku TEXT NOT NULL UNIQUE, started INTEGER NOT NULL,
 pid TEXT UNIQUE, variant TEXT UNIQUE, until_ts INTEGER NOT NULL,
 cleanup INTEGER NOT NULL DEFAULT 0, checked INTEGER NOT NULL DEFAULT 0,
 state TEXT NOT NULL CHECK(state IN ('preparing','ready','hidden','pending','paid','review')),
 oid TEXT UNIQUE, receipt TEXT UNIQUE, ref TEXT UNIQUE, paid_at INTEGER,
 fulfillment TEXT CHECK(fulfillment IN ('stack','ship')), collected_at INTEGER,
 CHECK(state<>'paid' OR (oid IS NOT NULL AND paid_at IS NOT NULL AND ref IS NOT NULL
       AND receipt IS NOT NULL AND fulfillment IS NOT NULL)),
 CHECK(collected_at IS NULL OR (fulfillment='stack' AND state='paid'))
);
CREATE INDEX IF NOT EXISTS scma_winpay_work ON scma_winpay(state,checked);
CREATE TABLE IF NOT EXISTS scma_void_order(
 oid TEXT PRIMARY KEY, lot TEXT NOT NULL REFERENCES scma_sale(lot), at INTEGER NOT NULL
)
"""


def admin(tx,lot):
    row=tx.one('SELECT state,fulfillment,oid,collected_at FROM scma_winpay WHERE lot=?',lot) or {}
    state=row.get('state')
    return dict(checkoutStatus=None if state=='hidden' else state, fulfillment=row.get('fulfillment'),
                orderId=row.get('oid'),collectedAt=row.get('collected_at'))


def collected(tx,lot,t):
    require(tx.do("""UPDATE scma_winpay SET collected_at=?
        WHERE lot=? AND state='paid' AND fulfillment='stack' AND collected_at IS NULL
        AND paid_at<=? AND EXISTS(SELECT 1 FROM scma_sale WHERE lot=? AND status='paid')""",
        t,lot,t,lot).rowcount==1,'changed')


def _row(tx,lot):
    return tx.one("""SELECT p.*,s.price,s.stop,s.deadline,s.status,s.leader
        FROM scma_winpay p JOIN scma_sale s ON s.lot=p.lot WHERE p.lot=?""",lot)


def _lock(lot):
    return LOCKS[hash(lot)%len(LOCKS)]


def _payload(q):
    return dict(name='SCM · Thanh toán phiên '+q['lot']+' (chỉ người thắng)',
                alias=q['sku'].lower(),published_on=None,product_type='Thanh toán đấu giá',
                vendor='SCM Hobby Store',tags=TAG,
                content='<p>Chỉ thanh toán từ giỏ thắng đấu giá của tài khoản đã thắng phiên. '
                'SCM đối soát tài khoản và số tiền trước khi giao. Không áp dụng mã ưu đãi.</p>',
                variants=[dict(sku=q['sku'],price=q['price'],requires_shipping=True,
                               inventory_management='bizweb',inventory_policy='deny',inventory_quantity=0)])


def _item(api,c,q):
    p=api.read(c,'products/'+q['pid']+'.json')['product']
    require(canonical_id(p.get('id'))==q['pid'] and p.get('alias')==q['sku'].lower()
            and TAG in str(p.get('tags') or '') and len(p.get('variants') or [])==1,'review')
    v=p['variants'][0]
    require(canonical_id(v.get('id'))==q['variant'] and v.get('sku')==q['sku']
            and v.get('requires_shipping') is True and vnd(v.get('price'))==q['price']
            and v.get('inventory_policy')=='deny' and v.get('inventory_management')=='bizweb'
            and type(v.get('inventory_quantity')) is int and v['inventory_quantity'] in (0,1),'review')
    return bool(p.get('published_on')),v['inventory_quantity']


def _put(c,q,**change):
    c.put(ADMIN+'products/'+q['pid']+'.json',json={'product':dict(id=int(q['pid']),**change)}).raise_for_status()


def _stock(c,q,n):
    _put(c,q,variants=[dict(id=int(q['variant']),inventory_quantity=n)])


def _hide(db,api,c,q):
    # The cleanup marker is committed before ever setting stock or visibility.
    shown,stock=_item(api,c,q)
    if shown:_put(c,q,published_on=None)
    if stock:_stock(c,q,0)
    require(_item(api,c,q)==(False,0),'review')
    with db.tx() as tx:
        tx.do("""UPDATE scma_winpay SET cleanup=0,state=CASE WHEN state IN ('ready','preparing')
            THEN 'hidden' ELSE state END WHERE lot=? AND sku=?""",q['lot'],q['sku'])


def _create(db,api,c,q):
    res=c.post(ADMIN+'products.json',json={'product':_payload(q)})
    res.raise_for_status()
    p=res.json()['product']
    pid=canonical_id(p.get('id'))
    vs=p.get('variants') or []
    if pid and not vs:vs=api.read(c,'products/'+pid+'.json')['product']['variants']
    require(pid and len(vs)==1 and vs[0].get('sku')==q['sku'] and canonical_id(vs[0].get('id')),'review')
    with db.tx() as tx:
        require(tx.do("""UPDATE scma_winpay SET pid=?,variant=?,cleanup=1
             WHERE lot=? AND sku=? AND state='preparing' AND pid IS NULL""",
             pid,str(vs[0]['id']),q['lot'],q['sku']).rowcount==1,'changed')
        return _row(tx,q['lot'])


def _checkout(q):
    return dict(verified=True,variant=q['variant'],amount=q['price'],sku=q['sku'],
                expires=min(q['until_ts'],q['deadline']),deadline=q['deadline'],paymentHours=payment_hours(q))


def prepare(engine,cid,data):
    lot=data.get('lot')
    require(type(lot) is str and re.fullmatch('[a-zA-Z0-9_-]{3,48}',lot),'invalid')
    db,api=engine.db,engine.provider
    require(canonical_id(cid) and db.live and norm(api.gateway)==norm(GATEWAY),'offline')
    reuse=False
    with _lock(lot):
        with db.tx() as tx:
            t=db.now()
            db.advance(tx,t)
            sale=tx.one("SELECT * FROM scma_sale WHERE lot=? AND leader=? AND status='won'",lot,cid)
            require(sale and t<sale['deadline'],'closed')
            scm_nonpayment.check_source(tx,lot)
            q=_row(tx,lot)
            if q:
                require(q['cid']==cid,'session')
                require(q['state']!='review','review')
                require(q['state'] in ('ready','hidden') and not q['oid'],'pending')
                if q['state']=='ready':
                    require(q['until_ts']>t+2,'pending')
                    reuse=True
                else:
                    require(q['pid'] and not q['cleanup'],'pending')
                    tx.do("UPDATE scma_winpay SET state='preparing',cleanup=1,until_ts=? WHERE lot=?",
                          min(t+LEASE,sale['deadline']),lot)
            else:
                tx.do("""INSERT INTO scma_winpay(lot,cid,sku,started,until_ts,state)
                        VALUES(?,?,?,?,?,'preparing')""",lot,cid,'SCM-WIN-'+secrets.token_hex(12).upper(),
                        t,min(t+LEASE,sale['deadline']))
            q=_row(tx,lot)
        try:
            with api.client() as c:
                if reuse:
                    require(not _find(api,c,q,db) and _item(api,c,q)==(True,1) and db.now()<q['until_ts'],'pending')
                    return _checkout(q)
                if q['pid']:
                    # A late order may have consumed the previous lease.
                    if _find(api,c,q,db):
                        with db.tx() as tx:tx.do("UPDATE scma_winpay SET state='hidden',checked=0 WHERE lot=?",lot)
                        raise Stop('pending')
                else:q=_create(db,api,c,q)
                require(_item(api,c,q)==(False,0),'review')
                require(db.now()<q['until_ts'],'closed')
                _stock(c,q,1)
                require(_item(api,c,q)==(False,1),'review')
                _put(c,q,published_on=datetime.now(timezone.utc).isoformat(timespec='seconds'))
                require(_item(api,c,q)==(True,1),'review')
                with db.tx() as tx:
                    require(db.now()<q['until_ts'],'closed')
                    require(tx.do("UPDATE scma_winpay SET state='ready',checked=0 WHERE lot=? AND state='preparing'",
                                  lot).rowcount==1,'changed')
            return _checkout(q)
        except Exception:
            # Never retry an ambiguous POST automatically. The worker only hides
            # already-bound variants and reconciles open orders.
            with db.tx() as tx:
                tx.do("""UPDATE scma_winpay SET state=CASE WHEN pid IS NULL THEN 'review'
                        ELSE 'hidden' END,until_ts=0 WHERE lot=? AND state='preparing'""",lot)
            raise


def _amount(q,o):
    lines=o.get('line_items')
    require(type(lines) is list and lines,'review')
    subtotal=0
    matched=0
    for line in lines:
        require(isinstance(line,dict) and type(line.get('quantity')) is int and line['quantity']>0
                and vnd(line.get('price'))>=0 and vnd(line.get('total_discount') or 0)==0,'review')
        sku=str(line.get('sku') or '')
        if canonical_id(line.get('variant_id'))==q['variant']:
            require(sku==q['sku'] and line['quantity']==1 and line.get('requires_shipping') is True
                    and vnd(line['price'])==q['price'],'review')
            matched+=1
        else:
            require(not sku.upper().startswith(('SCM-WIN-','SCM-AUCTION-HOLD','SCMA-WIN-')),'review')
        subtotal+=vnd(line['price'])*line['quantity']
    require(matched==1 and not o.get('discount_codes') and vnd(o.get('total_discounts'))==0,'review')
    shipping=o.get('shipping_lines')
    require(isinstance(shipping,list) and len(shipping)==1 and isinstance(shipping[0],dict),'review')
    method=shipping[0]
    label=' '.join(norm(method.get(k)) for k in ('title','name','code','shipping_method_name','shipping_rate_name','service_name')).strip()
    require(label,'review')
    stack=bool(re.search(r'\bkeep[\s_-]*stack\b',label))
    fee=0 if stack or subtotal>=500000 else 20000
    require(vnd(method.get('price'))==fee and vnd(o.get('total_price'))==subtotal+fee,'review')
    return subtotal+fee,'stack' if stack else 'ship'


def evidence(q,oid,o,rows,t):
    """Classify a fresh pair of provider reads. No client-supplied totals, flags or times."""
    require(oid and canonical_id(o.get('id'))==oid and q['cid']==q['leader']
            and (not q['oid'] or q['oid']==oid) and not o.get('test') and o.get('source_name')=='web'
            and o.get('currency')=='VND' and isinstance(rows,list),'review')
    customer=o.get('customer')
    ids=[v for v in (o.get('customer_id'),customer.get('id') if isinstance(customer,dict) else None) if v is not None]
    require(ids and all(canonical_id(v)==q['cid'] for v in ids),'review')
    created=instant(o.get('created_on'))
    require(q['stop']<=q['started']<=created<min(t+1,q['deadline']),'review')
    amount,delivery=_amount(q,o)
    require(all(isinstance(r,dict) and canonical_id(r.get('order_id'))==oid and not r.get('test')
                and canonical_id(r.get('id')) for r in rows),'review')
    if o.get('cancelled_on'):
        require(o.get('financial_status') in ('voided','pending','unpaid') and not o.get('paid_on')
                and all((r.get('kind')=='void' and r.get('status')=='success') or
                        (r.get('kind') in ('sale','capture','authorization') and r.get('status') in ('failure','error'))
                        for r in rows),'review')
        return dict(state='void')
    require(o.get('cancelled_on',True) is None and not o.get('refunds')
            and all(r.get('kind') in ('sale','capture','authorization') for r in rows),'review')
    if o.get('financial_status')=='pending' and not o.get('paid_on') and not any(
            r.get('status')=='success' and r.get('kind') in ('sale','capture') for r in rows):
        return dict(state='pending' if t<q['deadline'] else 'review')
    ref=bank_id(o,rows)
    require(ref,'review')
    r=next(r for r in rows if r['kind'] in ('sale','capture') and r['status']=='success')
    paid=instant(o.get('paid_on'))
    require(vnd(r.get('amount'))==amount and r.get('currency')=='VND' and
            created<=instant(r.get('created_on'))<min(q['deadline'],t+1) and
            created<=paid<min(q['deadline'],t+1),'review')
    return dict(state='paid',fulfillment=delivery,ref=ref,receipt=str(r['id']),paid_at=int(paid))


def record(db,lot,oid,o,rows):
    """Caller supplies only data read via the server's authenticated Sapo client."""
    with db.tx() as tx:
        t=db.now()
        q=_row(tx,lot)
        if not q or q['state']=='paid' or tx.one('SELECT 1 FROM scma_void_order WHERE oid=?',oid):return
        try:
            result=evidence(q,oid,o,rows,t)
            if result['state']=='paid':
                ref,receipt=result['ref'],result['receipt']
                require(not tx.one('SELECT 1 FROM scma_bank WHERE reference_hash=?',ref)
                    and not tx.one('SELECT 1 FROM scma_intent WHERE receipt=? OR oid=?',receipt,oid)
                    and not tx.one('SELECT 1 FROM scma_qr_test WHERE reference_hash=? OR receipt=? OR oid=?',ref,receipt,oid)
                    and not tx.one('SELECT 1 FROM scma_winpay WHERE ref=? OR receipt=? OR (oid=? AND lot<>?)',
                                   ref,receipt,oid,lot),'review')
                require(tx.do("""UPDATE scma_sale SET status='paid' WHERE lot=? AND leader=? AND price=?
                               AND status IN ('won','expired') AND deadline>?""",
                               lot,q['cid'],q['price'],result['paid_at']).rowcount==1,'review')
                tx.do("""UPDATE scma_winpay SET state='paid',oid=?,ref=?,receipt=?,paid_at=?,fulfillment=?
                         WHERE lot=?""",oid,ref,receipt,result['paid_at'],result['fulfillment'],lot)
                return
            if result['state']=='void':
                tx.do('INSERT INTO scma_void_order(oid,lot,at) VALUES(?,?,?)',oid,lot,t)
                tx.do("UPDATE scma_winpay SET state='hidden',oid=NULL,cleanup=1,until_ts=0 WHERE lot=?",lot)
                return
        except (Stop,TypeError,KeyError,ValueError,StopIteration,AttributeError):
            result=dict(state='review')
        # A foreign order must never appear as the winner's order.
        if result['state']=='pending':
            tx.do("UPDATE scma_winpay SET state='pending',oid=? WHERE lot=?",oid,lot)
        else:
            tx.do("UPDATE scma_winpay SET state='review' WHERE lot=?",lot)


def _find(api,c,q,db,*,strict=False):
    if q['oid']:return {q['oid']}
    with db.tx() as tx:skip={r['oid'] for r in tx.rows('SELECT oid FROM scma_void_order WHERE lot=?',q['lot'])}
    found,seen=set(),set()
    for page in range(1,6):
        if strict:
            # Never declare nonpayment from a fallback projection that may
            # have omitted closed orders, an incomplete page or a bad read.
            rows=api.read(c,'orders.json',status='any',limit=100,page=page)['orders']
            require(type(rows) is list and len(rows)<=100 and all(type(o) is dict for o in rows),'review')
        else:
            rows=api._find_orders(c,100,page,'id,line_items,created_on')
        if not strict and page==1 and (not rows or not any(o.get('line_items') for o in rows)):
            # Sapo may accept the field projection but omit line items.
            rows=api.read(c,'orders.json',limit=100,page=page)['orders']
            require(isinstance(rows,list),'pending')
        for o in rows:
            oid=canonical_id(o.get('id'))
            if strict:
                require(oid and oid not in seen,'review')
                seen.add(oid)
            if not oid or oid in skip:continue
            if not o.get('line_items') and (strict or instant(o.get('created_on'))>=q['started'] or not o.get('created_on')):
                o=api.read(c,'orders/'+oid+'.json')['order']
            if strict:
                require(canonical_id(o.get('id'))==oid and type(o.get('line_items')) is list and o['line_items']
                        and all(isinstance(i,dict) and (i.get('sku') or canonical_id(i.get('variant_id')))
                                for i in o['line_items']),'review')
            if any(isinstance(i,dict) and (i.get('sku')==q['sku'] or canonical_id(i.get('variant_id'))==q['variant'])
                   for i in o.get('line_items') or []):found.add(oid)
        if len(rows)<100:break
        if all(0<instant(o.get('created_on'))<q['started'] for o in rows):break
    else:
        require(not strict,'review')
    return found


def verify_closed(engine,lot):
    """Reconcile again before a penalty, relist or resale. No stock writes."""
    api,db=engine.provider,engine.db
    with _lock(lot):
        with db.tx() as tx:
            q=_row(tx,lot)
            require(q and q['status']=='expired' and q['deadline']<=db.now() and q['state']=='hidden'
                    and q['leader']==q['cid'] and not q['cleanup'] and not q['oid']
                    and q['pid'] and q['variant'],'review')
            voids=tx.rows('SELECT oid FROM scma_void_order WHERE lot=?',lot)
        with api.client() as c:
            require(_item(api,c,q)==(False,0),'review')
            found=_find(api,c,q,db,strict=True)
            for old in voids:
                oid=old['oid']
                order=api.read(c,'orders/'+oid+'.json')['order']
                rows=api.read(c,'orders/'+oid+'/transactions.json')['transactions']
                try:
                    require(not order.get('refunds') and
                            evidence(q,oid,order,rows,db.now())['state']=='void','review')
                except (Stop,TypeError,KeyError,ValueError,StopIteration,AttributeError):
                    with db.tx() as tx:
                        tx.do("UPDATE scma_winpay SET state='review' WHERE lot=? AND state='hidden'",lot)
                    raise Stop('review')
            if len(found)==1:
                oid=next(iter(found))
                record(db,lot,oid,api.read(c,'orders/'+oid+'.json')['order'],
                       api.read(c,'orders/'+oid+'/transactions.json')['transactions'])
            elif found:
                with db.tx() as tx:
                    tx.do("UPDATE scma_winpay SET state='review' WHERE lot=? AND state='hidden'",lot)
            require(not found,'review')


def check(engine,lot):
    api,db=engine.provider,engine.db
    with _lock(lot):
        with db.tx() as tx:
            t=db.now()
            q=_row(tx,lot)
            if not q:return
            tx.do('UPDATE scma_winpay SET checked=? WHERE lot=?',t,lot)
        if q['state']=='preparing' and not q['pid']:
            with db.tx() as tx:tx.do("UPDATE scma_winpay SET state='review' WHERE lot=?",lot)
            return
        with api.client() as c:
            if q['cleanup'] and (q['state']!='ready' or q['until_ts']<=t):_hide(db,api,c,q)
            if q['state']=='paid' or not q['variant']:return
            ids=_find(api,c,q,db)
            if len(ids)==1:
                oid=next(iter(ids))
                order=api.read(c,'orders/'+oid+'.json')['order']
                rows=api.read(c,'orders/'+oid+'/transactions.json')['transactions']
                record(db,lot,oid,order,rows)
            elif ids:
                with db.tx() as tx:tx.do("UPDATE scma_winpay SET state='review' WHERE lot=?",lot)
            if ids:
                with db.tx() as tx:q=_row(tx,lot)
                if q['cleanup']:_hide(db,api,c,q)


def sweep(engine):
    db=engine.db
    with db.tx() as tx:
        now=db.now()
        # Continue looking for delayed bank notifications after the deadline.
        # This reconciliation period does not extend the accepted paid_at time.
        due=tx.rows("""SELECT p.lot FROM scma_winpay p JOIN scma_sale s ON p.lot=s.lot
             WHERE (p.cleanup=1 AND (p.state<>'ready' OR p.until_ts<=?))
                OR p.state='preparing'
                OR (p.variant IS NOT NULL AND p.state<>'paid' AND s.deadline+86400>?
                    AND p.checked<=? - CASE WHEN p.state IN ('ready','pending') THEN 10
                            WHEN p.state='review' THEN 120 ELSE 90 END)
             ORDER BY cleanup DESC,p.checked LIMIT 20""",now,now,now)
    failed=False
    for row in due:
        try:check(engine,row['lot'])
        except Exception:failed=True
    engine.info['winner_cart']='retry' if failed else 'active'


def worker(engine):
    while engine.db:
        try:sweep(engine)
        except Exception:engine.info['winner_cart']='retry'
        time.sleep(4)
