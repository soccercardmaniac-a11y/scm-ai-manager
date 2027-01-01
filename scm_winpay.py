"""Winner-only cart. No Sapo order is submitted and no money is taken here.

The authenticated cart is the sale row. Only a deliberate checkout request
leases a single quantity of a dedicated shippable Sapo variant. Never touch
normal merchandise. The automatic path requires verified QR receipts.
Owner attestations on pending orders are isolated in scm_review.
"""
from datetime import datetime, timezone, timedelta
import base64
import hashlib
import json
from urllib.parse import urlsplit
import httpx
import re
import secrets
import threading
import time
import scm_nonpayment

from scm_bank import bank_id, body, norm, GATEWAY, METHOD
from scm_auctions import payment_hours
from scm_evidence import canonical_id, instant, vnd
from scm_identity import ADMIN, HOST, require, Stop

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
CREATE TABLE IF NOT EXISTS scma_win_display(
 lot TEXT PRIMARY KEY REFERENCES scma_sale(lot),
 image_id TEXT, uploading INTEGER NOT NULL DEFAULT 0, synced INTEGER NOT NULL DEFAULT 0,
 unleased INTEGER NOT NULL DEFAULT 0, retry_at INTEGER NOT NULL DEFAULT 0,
 issue TEXT
);
CREATE TABLE IF NOT EXISTS scma_void_order(
 oid TEXT PRIMARY KEY, lot TEXT NOT NULL REFERENCES scma_sale(lot), at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS scma_win_batch(
 cid TEXT NOT NULL, selection TEXT NOT NULL, issued INTEGER NOT NULL, expires INTEGER NOT NULL,
 PRIMARY KEY(cid,selection,issued)
);
CREATE INDEX IF NOT EXISTS scma_batch_expiry ON scma_win_batch(expires);
CREATE TABLE IF NOT EXISTS scma_win_receipt(
 oid TEXT PRIMARY KEY, fingerprint TEXT NOT NULL UNIQUE,
 origin TEXT NOT NULL CHECK(origin IN ('manual','sapo')), tail TEXT, at INTEGER NOT NULL,
 total INTEGER, match_state TEXT NOT NULL DEFAULT 'pending' CHECK(match_state IN ('pending','matched','review'))
);
CREATE INDEX IF NOT EXISTS scma_win_match ON scma_win_receipt(origin,match_state,at);
CREATE TABLE IF NOT EXISTS scma_win_group(
 oid TEXT NOT NULL, lot TEXT NOT NULL REFERENCES scma_winpay(lot),
 master TEXT NOT NULL REFERENCES scma_winpay(lot), PRIMARY KEY(oid,lot)
);
CREATE TABLE IF NOT EXISTS scma_win_approval(
 oid TEXT PRIMARY KEY REFERENCES scma_win_receipt(oid), approved_at INTEGER NOT NULL,
 reason TEXT NOT NULL, discount INTEGER NOT NULL, coupon TEXT NOT NULL,
 CHECK((reason='owner_confirmed' AND discount=0 AND coupon='') OR
       (reason='owner_discount' AND discount>0 AND coupon<>''))
)
"""

def receipt_key(text):
    # A bank statement and QR may use different case or punctuation.
    upper=text.strip().upper()
    normalized=re.sub(r'[^A-Z0-9]','',upper)
    return hashlib.sha256(('SCM-win-ref:'+(normalized or upper)).encode()).hexdigest()


def provider_id(line_id):
    # Keep the legacy UNIQUE constraints on both checkout and pickup lines.
    # Only the first line stores the real Sapo ID, bank reference and receipt.
    # Sibling identifiers are internal, never used as Sapo IDs.
    return line_id.partition(':')[0] if line_id else None


def _members(tx,oid):
    return tx.rows("""SELECT g.master,p.lot,p.sku,p.variant,p.cid,p.started,p.oid,p.state,
                      s.leader,s.price,s.stop,s.deadline,s.status
                   FROM scma_win_group g JOIN scma_winpay p ON p.lot=g.lot
                   JOIN scma_sale s ON s.lot=p.lot WHERE g.oid=? ORDER BY s.deadline,g.lot""",oid)


def _stack_line(tx,lot):
    """A single partner custody row can contain several wins from one order.
    Native SCM wins keep independent stack rows, including local sibling IDs.
    """
    row=tx.one("""SELECT w.oid,w.cid,a.cid AS seller FROM scma_winpay w
               LEFT JOIN scma_partner_lot a ON a.lot=w.lot WHERE w.lot=?""",lot)
    if not row or not row['oid']:return None,None
    partner=row['seller']
    ship=tx.one("""SELECT s.state,s.seller,s.tracking,s.carrier,l.shipment
           FROM scma_partner_stack k
           JOIN scma_ship_line l ON l.seller=k.seller AND l.origin=k.origin AND l.oid=k.oid
           JOIN scma_shipment s ON s.id=l.shipment AND s.customer=k.customer
           WHERE k.seller=? AND k.origin=? AND k.oid=? AND k.customer=?
             AND l.active=1 AND s.seller IN ('scm',k.seller)""",
           partner or 'scm','partner' if partner else 'winner',
           provider_id(row['oid']) if partner else row['oid'],row['cid'])
    if not ship:
        ship=tx.one("""SELECT 'sent' AS state,k.seller,p.tracking,p.carrier,p.id AS shipment
               FROM scma_stack_bundle k JOIN scma_pack p ON p.id=k.pack
               WHERE k.seller=? AND k.origin=? AND k.oid=? AND p.customer=? AND p.sent IS NOT NULL""",
               partner or 'scm','partner' if partner else 'winner',
               provider_id(row['oid']) if partner else row['oid'],row['cid'])
    return row,ship


def admin(tx,lot,*,winner_cid=None):
    row=tx.one('SELECT state,fulfillment,oid,collected_at,cid FROM scma_winpay WHERE lot=?',lot) or {}
    if row and winner_cid is not None and row['cid']!=winner_cid:return {}
    state=row.get('state')
    oid=provider_id(row.get('oid'))
    result=dict(checkoutStatus=None if state=='hidden' else state, fulfillment=row.get('fulfillment'),
                orderId=oid,collectedAt=row.get('collected_at'))
    if row.get('fulfillment')=='stack':
        _,ship=_stack_line(tx,lot)
        if ship:
            ship.pop('shipment')
            result.update(stackShipment=ship)
    if oid:
        group=_members(tx,oid)
        if group:
            result.update(checkoutGroup=group[0]['master'],checkoutGroupSize=len(group),
                          checkoutGroupDeadline=group[0]['deadline'])
        if state=='pending':
            deal=tx.one("SELECT expires FROM scma_buy_offer WHERE oid=? AND cid=?",oid,row['cid'])
            if deal:
                end=group[0]['deadline'] if group else tx.one(
                    'SELECT deadline FROM scma_sale WHERE lot=?',lot)['deadline']
                result.update(checkoutGroupDeadline=min(end,deal['expires']))
    if result['checkoutStatus']=='paid' and result['orderId'] and result['fulfillment']=='ship':
        from scm_intake import delivery_status
        # A buyer sees only the progress of the whole order.
        cid=row['cid']
        result['deliveryStatus']=delivery_status(tx,oid) or 'preparing'
        if result['deliveryStatus']=='sent':
            # An older manual dispatch may have no pack. Bind carrier details only
            # to the matching buyer and handoff, including sibling wins.
            tracking=tx.one("""SELECT d.tracking,d.carrier,d.direct FROM (
                        SELECT b.oid,b.tracking,k.carrier,0 AS direct FROM scma_outbound b
                        LEFT JOIN scma_pack k ON k.tracking=b.tracking AND k.customer=?
                          AND k.sent=b.at AND k.actor=b.actor
                        WHERE b.oid=? AND NOT EXISTS(SELECT 1 FROM scma_direct x WHERE x.oid=b.oid)
                        UNION ALL
                        SELECT a.oid,a.tracking,a.carrier,1 AS direct FROM scma_direct a
                        JOIN scma_partner_dispatch p ON p.oid=a.oid AND p.cid=a.cid
                         AND p.fingerprint=a.fingerprint AND p.state='sent' AND p.mixed=0 AND p.delivery='ship'
                        JOIN scma_revenue r ON r.oid=a.oid AND r.cid=a.cid AND r.payment='paid'
                        WHERE a.oid=? AND a.shipped IS NOT NULL AND a.tracking IS NOT NULL
                         AND NOT EXISTS(SELECT 1 FROM scma_outbound b WHERE b.oid=a.oid)
                         AND EXISTS(SELECT 1 FROM scma_partner_lot l WHERE l.lot=? AND l.cid=a.cid)
                    ) d JOIN scma_winpay w ON d.oid=w.oid
                       JOIN scma_sale s ON w.lot=s.lot WHERE w.cid=? AND s.leader=w.cid
                       AND w.state='paid' AND s.status='paid' AND w.fulfillment='ship'""",cid,oid,oid,lot,cid)
            if tracking:
                result['deliveryTracking']=tracking['tracking']
                if tracking['carrier']:
                    carrier=tracking['carrier']
                    if winner_cid is not None and tracking['direct']:
                        # The partner can enter free text. Never expose their identity or notes.
                        from scm_shipping_orders import tracking_url
                        carrier='SPX Express' if tracking_url(tracking['tracking'],carrier) else 'Khác'
                    result['deliveryCarrier']=carrier
    return result


def winner(tx,lot,cid):
    # Only the matching authenticated winner can recognise a leftover native
    # cart copy. The durable, non-removable purchase is the sale, not that copy.
    if not cid:return {}
    result=admin(tx,lot,winner_cid=cid)
    if not result:return {}
    if 'stackShipment' in result:result['stackShipment'].pop('seller')
    row=tx.one("""SELECT p.sku,p.variant FROM scma_winpay p JOIN scma_sale s ON p.lot=s.lot
                  LEFT JOIN scma_win_display d ON d.lot=p.lot
                  WHERE p.lot=? AND s.leader=? AND p.cid=s.leader AND p.variant IS NOT NULL
                    AND COALESCE(d.unleased,0)=0""",lot,cid)
    if row:
        result.update(checkoutSku=row['sku'],checkoutVariant=row['variant'])
    return result


def collected(tx,lot,t,*,shipment=None,pickup=False):
    row,locked=_stack_line(tx,lot)
    require(row and (locked and locked['shipment'])==shipment,'changed')
    if row['seller']:
        from scm_intake import received
        # Partner custody is released as a unit by central shipment/pickup,
        # never by a manual per-lot shortcut on the auction desk.
        require((shipment or pickup) and received(tx,row['seller'],provider_id(row['oid'])),'changed')
    require(tx.do("""UPDATE scma_winpay SET collected_at=?
        WHERE lot=? AND state='paid' AND fulfillment='stack' AND collected_at IS NULL
        AND paid_at<=? AND EXISTS(SELECT 1 FROM scma_sale WHERE lot=? AND status='paid')""",
        t,lot,t,lot).rowcount==1,'changed')


def _row(tx,lot):
    q=tx.one("""SELECT p.*,s.price,s.stop,s.deadline,s.status,s.leader,i.title,i.photos
        FROM scma_winpay p JOIN scma_sale s ON s.lot=p.lot
        JOIN scma_item i ON i.id=s.lot WHERE p.lot=?""",lot)
    if q and q['oid']:
        q['oid']=provider_id(q['oid'])
        group=_members(tx,q['oid'])
        if group:
            q.update(members=group,deadline=group[0]['deadline'])
    return q


def _lock(lot):
    return LOCKS[hash(lot)%len(LOCKS)]


def _name(q):
    stamp=datetime.fromtimestamp(q['stop'],tz=timezone(timedelta(hours=7)))
    title=' '.join(q['title'].split())
    require(title and len(title)<=220,'review')
    return f'Phiên {stamp:%d/%m/%Y %H:%M} · {title}'


def _payload(q):
    return dict(name=_name(q),
                alias=q['sku'].lower(),published_on=None,product_type='Thanh toán đấu giá',
                vendor='SCM Hobby Store',tags=TAG,
                content='<p>Chỉ thanh toán từ giỏ thắng đấu giá của tài khoản đã thắng phiên. '
                'SCM đối soát tài khoản và số tiền trước khi giao. Không áp dụng mã ưu đãi.</p>',
                variants=[dict(sku=q['sku'],price=q['price'],requires_shipping=True,
                               inventory_management='bizweb',inventory_policy='deny',inventory_quantity=0)])


def _inspect(api,c,q):
    p=api.read(c,'products/'+q['pid']+'.json')['product']
    require(canonical_id(p.get('id'))==q['pid'] and p.get('alias')==q['sku'].lower()
            and TAG in str(p.get('tags') or '') and len(p.get('variants') or [])==1,'review')
    v=p['variants'][0]
    require(canonical_id(v.get('id'))==q['variant'] and v.get('sku')==q['sku']
            and v.get('requires_shipping') is True and vnd(v.get('price'))==q['price']
            and v.get('inventory_policy')=='deny' and v.get('inventory_management')=='bizweb'
            and type(v.get('inventory_quantity')) is int and v['inventory_quantity'] in (0,1),'review')
    return p


def _item(api,c,q):
    p=_inspect(api,c,q)
    return bool(p.get('published_on')),p['variants'][0]['inventory_quantity']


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
    if getattr(res,'status_code',None)==429:
        # An explicit provider rejection created no object. Only that result
        # allows a later fresh create. Ambiguous outcomes stay quarantined.
        with db.tx() as tx:
            tx.do("DELETE FROM scma_winpay WHERE lot=? AND sku=? AND state='preparing' AND pid IS NULL AND oid IS NULL",q['lot'],q['sku'])
        raise Stop('quota')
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


def _ensure_display(db,api,c,q):
    """Synchronise exactly one existing SCM checkout SKU, never a retail item."""
    from scm_desk import photo_bytes,photo_url
    with db.tx() as tx:
        tx.do('INSERT OR IGNORE INTO scma_win_display(lot) VALUES(?)',q['lot'])
        d=tx.one('SELECT * FROM scma_win_display WHERE lot=?',q['lot'])
        if d['synced']:return
        current=_row(tx,q['lot'])
        require(current and current['status']=='won' and current['deadline']>db.now()
                and current['state'] not in ('paid','review') and current['pid']==q['pid']
                and current['cid']==q['cid']==current['leader'],'closed')
        scm_nonpayment.check_source(tx,q['lot'])
    p=_inspect(api,c,q)
    name=_name(q)
    if p.get('name')!=name:
        _put(c,q,name=name)
        require(_inspect(api,c,q).get('name')==name,'name')
    keys=json.loads(q['photos'])
    require(keys and re.fullmatch('[0-9a-f]{64}',keys[0]),'image')
    key=keys[0]
    path='products/'+q['pid']+'/images.json'
    filename=q['sku'].lower()+'-'+key[:12]+'.jpg'
    def read_photo():
        rows=api.read(c,path,limit=100)['images']
        require(isinstance(rows,list) and len(rows)<=1,'image_count')
        if not rows:return None
        row=rows[0]
        require(canonical_id(row.get('product_id',q['pid']))==q['pid'] and
                canonical_id(row.get('id')) and str(row.get('position',1))=='1' and
                row.get('src'),'image_readback')
        return row
    photo=read_photo()
    receipt=d['image_id']
    if not photo:
        # Old attachment-only uploads use marker 1. Before the one-time
        # switch to a first-party source, confirm the product still has no
        # images. A timeout in either new method never replays a write.
        legacy=(d['uploading']==1 and d['issue'] in ('http_422','image_pending') and d['retry_at']>0)
        require((not d['uploading'] or legacy) and not receipt,'image_pending')
        raw=photo_bytes(db,q['lot'],key,False)
        require(hashlib.sha256(raw).hexdigest()==key and raw.startswith(b'\xff\xd8'),'image')
        if legacy:
            require(not read_photo(),'image_pending')
        with db.tx() as tx:
            require(tx.do("""UPDATE scma_win_display SET uploading=2 WHERE lot=? AND uploading=?
                          AND synced=0 AND image_id IS NULL""",q['lot'],d['uploading']).rowcount==1,'changed')
        src=photo_url(q['lot'],key)
        # Use the exact published auction cover, never a remote URL supplied
        # by a bidder. Sapo can import this JPEG without a base64 body.
        res=c.post(ADMIN+path,json={'image':{'src':src}})
        if getattr(res,'status_code',None)==422 and not legacy:
            require(not read_photo(),'image_pending')
            with db.tx() as tx:
                require(tx.do('UPDATE scma_win_display SET uploading=3 WHERE lot=? AND uploading=2',
                              q['lot']).rowcount==1,'changed')
            res=c.post(ADMIN+path,json={'image':dict(filename=filename,position=1,
                        attachment=base64.b64encode(raw).decode('ascii'))})
        if getattr(res,'status_code',None)==429:
            with db.tx() as tx:tx.do('UPDATE scma_win_display SET uploading=0 WHERE lot=?',q['lot'])
            raise Stop('quota')
        res.raise_for_status()
        record=res.json().get('image') or {}
        require(canonical_id(record.get('product_id',q['pid']))==q['pid'],'image_readback')
        receipt=canonical_id(record.get('id'))
        if receipt:
            with db.tx() as tx:tx.do('UPDATE scma_win_display SET image_id=? WHERE lot=?',receipt,q['lot'])
        photo=read_photo()
    require(photo,'image_pending')
    if receipt:
        require(receipt==canonical_id(photo['id']),'image_id')
    else:
        require(urlsplit(photo['src']).path.split('/')[-1].lower().startswith((filename[:-4],key)),'image_id')
    with db.tx() as tx:
        tx.do("""UPDATE scma_win_display SET image_id=?,uploading=0,synced=?,retry_at=0,issue=NULL
              WHERE lot=?""",canonical_id(photo['id']),db.now(),q['lot'])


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
                    _ensure_display(db,api,c,q)
                    require(not _find(api,c,q,db) and _item(api,c,q)==(True,1) and db.now()<q['until_ts'],'pending')
                    return _checkout(q)
                if q['pid']:
                    # A late order may have consumed the previous lease.
                    if _find(api,c,q,db):
                        with db.tx() as tx:tx.do("UPDATE scma_winpay SET state='hidden',checked=0 WHERE lot=?",lot)
                        raise Stop('pending')
                else:q=_create(db,api,c,q)
                _ensure_display(db,api,c,q)
                require(_item(api,c,q)==(False,0),'review')
                require(db.now()<q['until_ts'],'closed')
                with db.tx() as tx:
                    scm_nonpayment.check_source(tx,lot)
                    tx.do('UPDATE scma_win_display SET unleased=0 WHERE lot=?',lot)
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


def _selection(lots):
    return ','.join(sorted(lots))


def _eligible(tx,cid,lot,t):
    sale=tx.one("""SELECT * FROM scma_sale WHERE lot=? AND leader=? AND status='won'
                    AND price>0 AND deadline>? AND NOT EXISTS
                    (SELECT 1 FROM scma_partner_lot a WHERE a.lot=? AND a.cid=scma_sale.leader)""",lot,cid,t,lot)
    require(sale,'closed')
    scm_nonpayment.check_source(tx,lot)
    q=_row(tx,lot)
    if q:
        require(q['cid']==cid and not q['oid'] and q['state'] in ('ready','hidden'),'pending')
        if q['state']=='ready':require(q['until_ts']>t+2,'pending')
        else:require(q['pid'] and not q['cleanup'],'pending')
    return q


def prepare_batch(engine,cid,data):
    """Only lease individually checked SCM lines. Sapo still owns the one order and QR."""
    lots=data.get('lots')
    require(set(data)<={'op','lots','proof'} and type(lots) is list and 2<=len(lots)<=20
            and all(type(lot) is str and re.fullmatch('[a-zA-Z0-9_-]{3,48}',lot) for lot in lots)
            and len(set(lots))==len(lots),'invalid',400)
    db=engine.db
    require(canonical_id(cid) and db.live and norm(engine.provider.gateway)==norm(GATEWAY),'offline')
    with db.tx() as tx:
        t=db.now()
        db.advance(tx,t)
        for lot in lots:_eligible(tx,cid,lot,t)
    # Do not hold any SQL transaction across provider calls. Failed attempts
    # leave ordinary time-limited leases that can be reused or swept safely.
    tickets=[dict(prepare(engine,cid,dict(lot=lot)),lot=lot) for lot in lots]
    with db.tx() as tx:
        t=db.now()
        for ticket in tickets:
            q=_eligible(tx,cid,ticket['lot'],t)
            require(q and q['state']=='ready' and dict(_checkout(q),lot=q['lot'])==ticket,'changed')
        expires=min(ticket['expires'] for ticket in tickets)
        tx.do('DELETE FROM scma_win_batch WHERE expires<?',t-7*86400)
        tx.do("""INSERT INTO scma_win_batch(cid,selection,issued,expires) VALUES(?,?,?,?)
                 ON CONFLICT(cid,selection,issued) DO NOTHING""",cid,_selection(lots),t,expires)
    return dict(verified=True,tickets=tickets,expires=expires)


def _bind_lines(tx,q,oid,o):
    """Require an exact batch intent for a first binding, then freeze the membership."""
    if q.get('members'):
        require(q['oid']==oid and all(provider_id(m['oid'])==oid for m in q['members']),'review')
        # An edited receipt must not reclassify another winning line as retail.
        variants={m['variant'] for m in q['members']}
        for line in o.get('line_items') or []:
            variant=canonical_id(line.get('variant_id'))
            if variant and variant not in variants:
                require(not tx.one('SELECT 1 FROM scma_winpay WHERE variant=?',variant),'review')
        return q
    require(not tx.one('SELECT 1 FROM scma_win_group WHERE oid=?',oid),'review')
    lines=o.get('line_items')
    require(type(lines) is list and lines,'review')
    wins=[]
    for line in lines:
        sku=str(line.get('sku') or '')
        variant=canonical_id(line.get('variant_id'))
        if sku.upper().startswith('SCM-WIN-'):
            item=tx.one('SELECT lot FROM scma_winpay WHERE sku=? AND variant=?',sku,variant)
            require(item,'review')
            wins.append(item['lot'])
        elif variant:
            require(not tx.one('SELECT 1 FROM scma_winpay WHERE variant=?',variant),'review')
    if len(wins)<=1:return q
    require(not q['oid'] and len(wins)<=20 and len(set(wins))==len(wins) and q['lot'] in wins,'review')
    created=instant(o.get('created_on'))
    require(tx.one("""SELECT 1 FROM scma_win_batch WHERE cid=? AND selection=?
                      AND issued<=? AND expires>?""",q['cid'],_selection(wins),created,created),'review')
    members=[]
    for lot in wins:
        member=_row(tx,lot)
        require(member and member['cid']==q['cid']==member['leader'] and not member['oid']
                and member['state'] in ('ready','hidden','review') and member['status'] in ('won','expired')
                and not tx.one('SELECT 1 FROM scma_partner_lot WHERE lot=? AND cid=?',lot,q['cid']),'review')
        scm_nonpayment.check_source(tx,lot)
        members.append(member)
    members.sort(key=lambda m:(m['deadline'],m['lot']))
    return dict(q,members=members,deadline=members[0]['deadline'])


def approval(tx,oid):
    return tx.one("""SELECT a.reason,a.coupon,a.discount,r.total FROM scma_win_approval a
                 JOIN scma_win_receipt r ON r.oid=a.oid WHERE a.oid=? AND r.match_state='matched'""",oid)


def offer_lines(tx,order,cid,created):
    """Prove each auction identity independently of the retail discount.

    A matching title or prefix is never authority. Check both directions so
    an edited order cannot reclassify or drop a bound win as merchandise.
    """
    from scm_offer_receipts import mixed_discount
    oid=canonical_id(order.get('id'))
    require(oid and cid and created,'review')
    by_lot={}
    for line in order['line_items']:
        sku=line.get('sku')
        require(type(sku) is str,'review')
        vid=canonical_id(line.get('variant_id'))
        pid=canonical_id(line.get('product_id'))
        hit=tx.one('SELECT lot FROM scma_winpay WHERE variant=? OR pid=? OR sku=?',vid,pid,sku)
        if not hit:
            require(not str(sku).strip().upper().startswith(('SCM-WIN-','SCMA-WIN-')),'review')
            continue
        lot=hit['lot']
        require(lot not in by_lot and len(by_lot)<20,'review')
        w=_row(tx,lot)
        require(w and w['pid'] and vid and w['variant']==vid and w['sku']==sku
                and ('product_id' not in line or pid==w['pid'])
                and type(line.get('quantity')) is int and line['quantity']==1
                and line.get('requires_shipping') is True and not line.get('gift_card')
                and vnd(line.get('price'))==w['price']>0 and mixed_discount(line)==0
                and w['cid']==w['leader']==cid and w['stop']<=w['started']<=created<w['deadline']
                and not tx.one('SELECT 1 FROM scma_partner_lot WHERE lot=? AND cid=?',lot,cid)
                and not tx.one('SELECT 1 FROM scma_win_display WHERE lot=? AND unleased<>0',lot),'review')
        scm_nonpayment.check_source(tx,lot)
        by_lot[lot]=w
    bound=tx.one('SELECT lot FROM scma_winpay WHERE oid=?',oid)
    require(not bound or bound['lot'] in by_lot,'review')
    voids=tx.rows("SELECT lot FROM scma_void_order WHERE oid=? OR oid LIKE ?",oid,oid+':%')
    if voids:
        # Reverification of an already cancelled order must never start a
        # new lease or depend on the current lease of a subsequent checkout.
        require(order.get('cancelled_on') and {v['lot'] for v in voids}==set(by_lot),'review')
    elif by_lot:
        q=_bind_lines(tx,next(iter(by_lot.values())),oid,order)
        require({m['lot'] for m in q.get('members') or [q]}==set(by_lot),'review')
        for w in by_lot.values():
            require(w['until_ts']-LEASE<=created<w['until_ts']
                    and ((not bound and not w['oid'] and w['state'] in ('ready','hidden')
                          and w['status'] in ('won','expired'))
                         or (bound and w['oid']==oid and w['state']=='pending'
                             and w['status'] in ('won','expired'))
                         or (bound and w['oid']==oid and w['state']==w['status']=='paid'
                             and order.get('financial_status')=='paid'
                             and int(created)<=w['paid_at']<w['deadline'])),'review')
    if by_lot:
        subtotal=sum(vnd(line.get('price'))*line['quantity'] for line in order['line_items'])
        _delivery_amount(order,subtotal,vnd(order.get('total_discounts')))
    return {w['variant'] for w in by_lot.values()}


def _deal(tx,q,o):
    """Only a checked Sapo read backed by the buyer's issued rule can reduce a total."""
    if tx is None:return None
    from scm_offer_receipts import marker,win_discount
    if not marker(o):
        require(not tx.one('SELECT 1 FROM scma_buy_offer WHERE oid=?',canonical_id(o.get('id'))),'review')
        return None
    deal=win_discount(tx,o,q['cid'])
    require(deal and deal['issued']<=instant(o.get('created_on'))<deal['expires'],'review')
    return deal


def _amount(q,o,*,approved=None,deal=None):
    lines=o.get('line_items')
    require(type(lines) is list and lines,'review')
    subtotal=0
    members=q.get('members') or [q]
    expected={m['variant']:m for m in members}
    variants=set(expected)
    require(None not in variants and len(variants)==len(members),'review')
    target=deal['variant'] if deal else None
    discount=approved['discount'] if approved else 0
    if deal:
        from scm_offer_receipts import mixed_discount
        discount=deal['listed']-deal['price']
        require(not approved and target and target not in variants and 0<discount<deal['listed'],'review')
    for line in lines:
        require(isinstance(line,dict) and type(line.get('quantity')) is int and line['quantity']>0
                and vnd(line.get('price'))>=0,'review')
        sku=str(line.get('sku') or '')
        variant=canonical_id(line.get('variant_id'))
        cut=mixed_discount(line) if deal else vnd(line.get('total_discount') or 0)
        if target and variant==target:
            require(line['quantity']==1 and vnd(line['price'])==deal['listed'] and cut in (0,discount),'review')
            target=None
        else:require(cut==0,'review')
        if variant in expected:
            item=expected.pop(variant)
            require(sku==item['sku'] and line['quantity']==1 and line.get('requires_shipping') is True
                    and vnd(line['price'])==item['price'],'review')
        else:
            require(variant not in variants and not sku.upper().startswith(
                ('SCM-WIN-','SCM-AUCTION-HOLD','SCMA-WIN-','SCM-TOPUP','SCM-DEPOSIT','SCM-HOLD')),'review')
        subtotal+=vnd(line['price'])*line['quantity']
    codes=o.get('discount_codes')
    require(not expected and not target and vnd(o.get('total_discounts'))==discount,'review')
    if approved:
        require(len(lines)==len(members) and vnd(o.get('total_price'))==approved['total'],'review')
    if deal:
        # Partner projections retain the validated code fingerprint only.
        require(codes or o.get('_offer_tag'),'review')
    elif discount:
        # A projection only contains a flag. Single-order reads must recheck the exact coupon.
        if codes is not True or '_label' not in o:
            require(type(codes) is list and len(codes)==1 and type(codes[0]) is dict
                    and norm(codes[0].get('code'))==norm(approved['coupon']),'review')
    else:require(not codes,'review')
    return _delivery_amount(o,subtotal,discount)


def _delivery_amount(o,subtotal,discount):
    shipping=o.get('shipping_lines')
    require(isinstance(shipping,list) and len(shipping)==1 and isinstance(shipping[0],dict),'review')
    method=shipping[0]
    label=' '.join(norm(method.get(k)) for k in ('title','name','code','shipping_method_name','shipping_rate_name','service_name')).strip()
    require(label,'review')
    stack=bool(re.search(r'\bkeep[\s_-]*stack\b',label))
    fee=0 if stack or subtotal>=500000 else 20000
    total=subtotal+fee-discount
    require(vnd(method.get('price'))==fee and vnd(o.get('total_price'))==total,'review')
    return total,'stack' if stack else 'ship'


def paid_group_ok(tx,oid,order):
    """Recheck all auction lines before intake/payout, not just one seller's.

    Require a fresh buyer ID matching the account pinned by the QR payment.
    Only SCM's authenticated provider reads may be used for this check.
    Orders without auctions continue through the separate retail checks.
    """
    try:
        require(canonical_id(oid)==oid and canonical_id(order.get('id'))==oid,'review')
        master=tx.one("SELECT lot FROM scma_winpay WHERE oid=?",oid)
        if not master:
            return not any(str(line.get('sku') or '').upper().startswith(('SCM-WIN-','SCMA-WIN-')) or
                     tx.one("SELECT 1 FROM scma_winpay WHERE variant=?",canonical_id(line.get('variant_id')))
                     for line in order['line_items'])
        require(not tx.one("""SELECT 1 FROM scma_win_receipt WHERE oid=? AND origin='manual'
                           AND match_state<>'matched'""",oid),'review')
        q=_row(tx,master['lot'])
        members=q.get('members') or [q]
        require(q['status']==q['state']=='paid' and order.get('financial_status')=='paid'
                and not order.get('cancelled_on') and not order.get('refunds'),'review')
        customer=order.get('customer')
        ids=[value for value in (order.get('customer_id'),customer.get('id') if isinstance(customer,dict) else None)
             if value is not None]
        require(ids and all(canonical_id(value)==q['cid'] for value in ids),'review')
        require(all(m['cid']==q['cid']==m['leader'] and m['status']==m['state']=='paid'
                    and provider_id(m['oid'])==oid and m.get('master',q['lot'])==q['lot']
                    for m in members),'review')
        expected={m['variant'] for m in members}
        for line in order['line_items']:
            variant=canonical_id(line.get('variant_id'))
            require(variant in expected or not tx.one(
                'SELECT 1 FROM scma_winpay WHERE variant=?',variant),'review')
        deal=_deal(tx,q,order)
        total,method=_amount(q,order,approved=approval(tx,oid),deal=deal)
        if deal:
            deadline=min(q['deadline'],deal['expires'])
            if order.get('paid_on') or order.get('_receipt_at'):
                paid=instant(order.get('paid_on') or order.get('_receipt_at'))
                require(instant(order.get('created_on'))<=paid<deadline
                        and (not order.get('paid_on') or int(paid)==q['paid_at']),'review')
            require(q['paid_at']<deadline and tx.one("""SELECT 1 FROM scma_win_receipt
                    WHERE oid=? AND origin='sapo' AND match_state='matched' AND total=?""",oid,total),'review')
        return method==q['fulfillment']
    except (Stop,TypeError,KeyError,ValueError,AttributeError):
        return False


def evidence(q,oid,o,rows,t,*,owner_review=False,approved=None,tx=None):
    """Classify a fresh pair of provider reads. No client-supplied totals, flags or times."""
    require(oid and canonical_id(o.get('id'))==oid and q['cid']==q['leader']
            and (not q['oid'] or q['oid']==oid) and not o.get('test') and o.get('source_name')=='web'
            and o.get('currency')=='VND' and isinstance(rows,list),'review')
    customer=o.get('customer')
    ids=[v for v in (o.get('customer_id'),customer.get('id') if isinstance(customer,dict) else None) if v is not None]
    require(ids and all(canonical_id(v)==q['cid'] for v in ids),'review')
    created=instant(o.get('created_on'))
    for member in q.get('members') or [q]:
        require(member['leader']==member['cid']==q['cid'] and
                member['stop']<=member['started']<=created<min(t+1,member['deadline']),'review')
    require(not approved or owner_review,'review')
    deal=_deal(tx,q,o)
    require(not deal or not owner_review,'review')
    deadline=min(q['deadline'],deal['expires']) if deal else q['deadline']
    amount,delivery=_amount(q,o,approved=approved,deal=deal)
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
        if deal:require(_pending_qr(o,rows),'review')
        return dict(state='pending' if t<deadline else 'review')
    # Only the separately authenticated review flow can accept late money.
    # Order creation, amounts, customer, receipt and real payment time still have to match.
    if owner_review and o.get('financial_status')=='paid' and o.get('paid_on') in ('',None):
        success=[r for r in rows if r['kind'] in ('sale','capture') and r.get('status')=='success']
        require(len(success)==1,'review')
        o=dict(o,paid_on=success[0].get('created_on'))
    ref=bank_id(o,rows)
    manual=bool(approved and approved['reason']=='owner_confirmed')
    if manual:
        from scm_bank import match
        require(len(rows)==1 and rows[0]['kind']=='sale' and not ref,'review')
        flags=match(o,rows[0])
        require(all(flags[k] for k in ('exact_gateway','web','valid_method','sale','payment_time','bank_present'))
                and not flags['reference_present'] and not body(rows[0].get('receipt')).get('reference'),'review')
    else:require(ref,'review')
    r=next(r for r in rows if r['kind'] in ('sale','capture') and r['status']=='success')
    paid=instant(o.get('paid_on'))
    limit=t+1 if owner_review else min(deadline,t+1)
    require(vnd(r.get('amount'))==amount and r.get('currency')=='VND' and
            created<=instant(r.get('created_on'))<limit and
            created<=paid<limit,'review')
    if manual:
        # Separate namespace. An owner attestation is not a bank reference.
        key='owner-sapo:'+oid+':'+str(r['id'])
        return dict(state='paid',fulfillment=delivery,manual=True,ref=key,receipt=str(r['id']),
                    paid_at=int(paid),fingerprint=hashlib.sha256(key.encode()).hexdigest(),total=amount)
    return dict(state='paid',fulfillment=delivery,ref=ref,receipt=str(r['id']),paid_at=int(paid),
                fingerprint=receipt_key(body(r.get('receipt'))['reference']),total=amount)


def unused_receipt(tx,ref,receipt):
    return (not tx.one('SELECT 1 FROM scma_bank WHERE reference_hash=?',ref)
            and not tx.one('SELECT 1 FROM scma_intent WHERE receipt=?',receipt)
            and not tx.one('SELECT 1 FROM scma_qr_test WHERE reference_hash=? OR receipt=?',ref,receipt)
            and not tx.one('SELECT 1 FROM scma_shipment WHERE ref=? OR receipt=?',ref,receipt)
            and not tx.one('SELECT 1 FROM scma_winpay WHERE ref=? OR receipt=?',ref,receipt))


def _apply(tx,q,oid,result,t,*,owner_review=False):
    members=q.get('members') or [q]
    master=members[0]['lot']
    state=result['state']
    require(state in ('paid','pending','void'),'review')
    require(not tx.one('SELECT 1 FROM scma_winpay WHERE oid=? AND lot<>?',oid,master)
            and not tx.one('SELECT 1 FROM scma_intent WHERE oid=?',oid)
            and not tx.one('SELECT 1 FROM scma_shipment WHERE oid=?',oid)
            and not tx.one('SELECT 1 FROM scma_qr_test WHERE oid=?',oid),'review')
    if state=='paid':
        ref,receipt=result['ref'],result['receipt']
        manual=bool(result.get('manual'))
        require(not manual or owner_review,'review')
        require(unused_receipt(tx,ref,receipt) and
                not tx.one('SELECT 1 FROM scma_win_receipt WHERE fingerprint=? OR oid=?',result['fingerprint'],oid),
                'review_duplicate' if manual else 'review')
        tx.do("""INSERT INTO scma_win_receipt(oid,fingerprint,origin,tail,at,total,match_state)
                 VALUES(?,?,?,?,?,?,?)""",oid,result['fingerprint'],'manual' if manual else 'sapo',
              result.get('tail'),t,result['total'],'pending' if manual else 'matched')
    for m in members:
        lot=m['lot']
        require(m['state']!='paid' and m['status'] in ('won','expired'),'review')
        if len(members)>1:
            scm_nonpayment.check_source(tx,lot)
            if not q['oid']:
                tx.do('INSERT INTO scma_win_group(oid,lot,master) VALUES(?,?,?)',oid,lot,master)
        key=oid if lot==master else oid+':'+lot
        if state=='paid':
            require(tx.do("""UPDATE scma_sale SET status='paid' WHERE lot=? AND leader=? AND price=?
                           AND status IN ('won','expired') AND (deadline>? OR ?=1)""",
                           lot,q['cid'],m['price'],result['paid_at'],int(owner_review)).rowcount==1,'review')
            # A single real bank reference and a single receipt remain globally
            # unique. Dependent rows use local line keys outside both namespaces.
            tx.do("""UPDATE scma_winpay SET state='paid',oid=?,ref=?,receipt=?,paid_at=?,fulfillment=?
                     WHERE lot=?""",key,ref if lot==master else 'line:'+key,
                     receipt if lot==master else 'line:'+key,result['paid_at'],result['fulfillment'],lot)
        elif state=='void':
            tx.do('INSERT INTO scma_void_order(oid,lot,at) VALUES(?,?,?)',key,lot,t)
            tx.do("UPDATE scma_winpay SET state='hidden',oid=NULL,cleanup=1,until_ts=0 WHERE lot=?",lot)
        else:
            tx.do("UPDATE scma_winpay SET state='pending',oid=? WHERE lot=?",key,lot)


def record(db,lot,oid,o,rows,*,expected_pending=None):
    """One authenticated provider observation settles all its lines, or none."""
    with db.tx() as tx:
        t=db.now()
        q=_row(tx,lot)
        if expected_pending is not None:
            require(q==expected_pending and q['state']=='pending' and q['oid']==oid,'changed')
            scm_nonpayment.check_source(tx,lot)
        if not q or q['state']=='paid' or tx.one('SELECT 1 FROM scma_void_order WHERE oid=?',oid):return
        tx.do('SAVEPOINT win_lines')
        try:
            q=_bind_lines(tx,q,oid,o)
            from scm_offer_receipts import bind_win_discount
            result=evidence(q,oid,o,rows,t,tx=tx)
            if result['state'] in ('pending','paid','void'):bind_win_discount(tx,o,result,t)
            _apply(tx,q,oid,result,t)
        except (Stop,TypeError,KeyError,ValueError,StopIteration,AttributeError):
            tx.do('ROLLBACK TO win_lines')
            for m in q.get('members') or [q]:
                tx.do("UPDATE scma_winpay SET state='review' WHERE lot=? AND state<>'paid'",m['lot'])
        tx.do('RELEASE win_lines')


def _find(api,c,q,db,*,strict=False,resuming=False):
    if q['oid']:return {q['oid']}
    members=q.get('members') or [q]
    skus={m['sku'] for m in members}
    variants={m['variant'] for m in members}
    with db.tx() as tx:
        skip={provider_id(r['oid']) for m in members
              for r in tx.rows('SELECT oid FROM scma_void_order WHERE lot=?',m['lot'])}
    found,seen=set(),set()
    for page in range(1,6):
        if strict:
            # Never declare nonpayment from a fallback projection that may
            # have omitted closed orders, an incomplete page or a bad read.
            rows=api.read(c,'orders.json',status='any',limit=100,page=page)['orders']
            require(type(rows) is list and len(rows)<=100 and all(type(o) is dict for o in rows),'review')
        else:
            rows=api._find_orders(c,100,page,'id,line_items,created_on')
        if not strict and (page==1 or resuming) and (not rows or not any(o.get('line_items') for o in rows)):
            # Sapo may accept the field projection but omit line items.
            rows=api.read(c,'orders.json',limit=100,page=page)['orders']
            require(isinstance(rows,list),'pending')
        if resuming:
            require(type(rows) is list and len(rows)<=100 and all(type(o) is dict for o in rows),'review')
        for o in rows:
            oid=canonical_id(o.get('id'))
            if strict or resuming:
                require(oid and oid not in seen,'review')
                seen.add(oid)
            if not oid or oid in skip:continue
            # The dedicated SKU/variant did not exist before this win's
            # checkout record. An old missing line cannot belong to it.
            if resuming and 0<instant(o.get('created_on'))<min(m['started'] for m in members):continue
            if not o.get('line_items') and (strict or resuming or instant(o.get('created_on'))>=q['started'] or not o.get('created_on')):
                o=api.read(c,'orders/'+oid+'.json')['order']
            if strict or resuming:
                require(canonical_id(o.get('id'))==oid and type(o.get('line_items')) is list and o['line_items']
                        and all(isinstance(i,dict) and (i.get('sku') or canonical_id(i.get('variant_id')))
                                for i in o['line_items']),'review')
            if any(isinstance(i,dict) and (i.get('sku') in skus or canonical_id(i.get('variant_id')) in variants)
                   for i in o.get('line_items') or []):found.add(oid)
        if len(rows)<100:break
        if all(0<instant(o.get('created_on'))<min(m['started'] for m in members) for o in rows):break
    else:
        require(not (strict or resuming),'review')
    return found


def receipt_orders(api,c,q,db):
    # Use the same Sapo-compatible order projection as the initial binding.
    # A receipt is never opened without the matching ID AND fresh direct
    # order and transaction reads. Penalties still require the full history.
    return _find(api,c,dict(q,oid=None),db,resuming=True)


def _pending_qr(o,rows):
    def qr(x):
        method=x.get('payment_method_id')
        gateway=x.get('gateway')
        return ((method is None or canonical_id(method)==METHOD) and
                (norm(gateway)==norm(GATEWAY) or
                 (gateway in (None,'') and canonical_id(method)==METHOD)))
    return (o.get('financial_status')=='pending' and not o.get('paid_on') and
            o.get('closed_on',True) is None and o.get('cancelled_on',True) is None and
            qr(o) and len(rows)<=1 and all(r.get('status')=='pending' and qr(r)
                and r.get('currency')=='VND' and vnd(r.get('amount'))==vnd(o['total_price'])
                for r in rows))


def receipt_fields(o,rows):
    """Validate the original Sapo receipt after evidence() bound a pending order."""
    require(_pending_qr(o,rows),'receipt_unavailable')
    # Only the order token identifies the original Sapo thank-you page.
    # Never follow an API-supplied URL or return the cart's checkout token.
    token=o.get('token')
    number=str(o.get('order_number') or o.get('name') or '').removeprefix('#')
    require(type(token) is str and re.fullmatch('[A-Za-z0-9_-]{8,128}',token) and
            re.fullmatch('[1-9][0-9]{0,17}',number),'receipt_unavailable')
    return token,number


def receipt(engine,cid,data):
    """Reopen the winner's existing Sapo receipt on request. No order or stock writes.

    Never persist the receipt URL or include it in an auction snapshot. The
    authenticated buyer and bound order ID are the only source of authority.
    """
    lot=data.get('lot')
    require(set(data)<={'op','lot','proof'} and type(lot) is str and
            re.fullmatch('[a-zA-Z0-9_-]{3,48}',lot),'invalid',400)
    db,api=engine.db,engine.provider
    require(canonical_id(cid) and db.live and norm(api.gateway)==norm(GATEWAY),'offline')
    with _lock(lot):
        with db.tx() as tx:
            q=_row(tx,lot)
            require(q and q['cid']==cid==q['leader'],'changed')
            deal=tx.one('SELECT expires FROM scma_buy_offer WHERE oid=? AND cid=?',q['oid'],cid)
            deadline=min(q['deadline'],deal['expires']) if deal else q['deadline']
            require(db.now()<deadline,'expired')
            require(q['status']=='won' and q['state']=='pending' and q['variant'] and
                    canonical_id(q['oid']) and not q['cleanup'],'changed')
            scm_nonpayment.check_source(tx,lot)
            oid=q['oid']
            require(not tx.one('SELECT 1 FROM scma_void_order WHERE oid=?',oid) and
                    not tx.one('SELECT 1 FROM scma_intent WHERE oid=?',oid) and
                    not tx.one('SELECT 1 FROM scma_qr_test WHERE oid=?',oid),'review')
        with api.client() as c:
            # Search by SKU too. A stored order ID alone cannot rule out a
            # second checkout from an earlier tab. Never pick between orders.
            ids=receipt_orders(api,c,q,db)
            require(not (ids-{oid}),'review')
            o=api.read(c,'orders/'+oid+'.json')['order']
            rows=api.read(c,'orders/'+oid+'/transactions.json')['transactions']
        # Commit a newly verified payment or cancellation before telling the
        # buyer to refresh. Revalidate the binding after the provider reads.
        record(db,lot,oid,o,rows,expected_pending=q)
        with db.tx() as tx:
            current=_row(tx,lot)
            require(db.now()<deadline,'expired')
            require(current and current['state']!='review','review')
            require(current==q,'changed')
        require(ids=={oid},'receipt_unavailable')
        token,number=receipt_fields(o,rows)
        return dict(verified=True,receiptPage=HOST+'/checkout/thankyou/'+token,
                    orderNumber=number,expires=deadline)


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
                oid=provider_id(old['oid'])
                with db.tx() as tx:group=_members(tx,oid)
                historical=dict(q,members=group) if group else q
                order=api.read(c,'orders/'+oid+'.json')['order']
                rows=api.read(c,'orders/'+oid+'/transactions.json')['transactions']
                try:
                    with db.tx() as tx:
                        require(not order.get('refunds') and
                                evidence(historical,oid,order,rows,db.now(),tx=tx)['state']=='void','review')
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
            if q['state']=='paid':
                if q['oid'] and (not q.get('members') or q['members'][0]['lot']==lot):
                    from scm_review import match_manual
                    match_manual(db,api,c,q)
                return
            if not q['variant']:return
            if q.get('members') and q['members'][0]['master']!=lot:return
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
             LEFT JOIN scma_win_display d ON d.lot=p.lot
             WHERE (p.cleanup=1 AND (p.state<>'ready' OR p.until_ts<=?))
                OR p.state='preparing'
                OR (p.variant IS NOT NULL AND COALESCE(d.unleased,0)=0 AND p.state<>'paid' AND s.deadline+86400>?
                    AND p.checked<=? - CASE WHEN p.state IN ('ready','pending') THEN 10
                            WHEN p.state='review' THEN 120 ELSE 90 END)
             ORDER BY cleanup DESC,p.checked LIMIT 20""",now,now,now)
        # Add at most two manual receipt reads without displacing active checkouts.
        manual=tx.rows("""SELECT p.lot FROM scma_win_receipt r JOIN scma_winpay p ON p.oid=r.oid
              WHERE r.origin='manual' AND r.match_state<>'matched' AND p.state='paid'
              AND p.checked<=? - CASE WHEN r.at>? THEN 300 ELSE 21600 END
              ORDER BY p.checked LIMIT 2""",now,now-86400)
        due.extend(r for r in manual if r not in due)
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


def _stage(engine,lot):
    """Bind a private, unpublished product to a win. Never place an order.

    The same per-lot lock serialises background jobs, winner checkouts and
    reconciliation. The durable sale is already in the buyer's cart at close.
    """
    db,api=engine.db,engine.provider
    with _lock(lot):
        with db.tx() as tx:
            t=db.now()
            row=tx.one("""SELECT s.* FROM scma_sale s JOIN scma_item i ON i.id=s.lot
                       WHERE s.lot=? AND s.status='won' AND s.leader IS NOT NULL
                       AND s.bids>0 AND s.price>0 AND s.stop<=? AND s.deadline>?
                       AND i.phase='listed' AND i.photos<>'[]'""",lot,t,t)
            if not row or not db.live:return 'skip'
            require(canonical_id(row['leader']),'review')
            scm_nonpayment.check_source(tx,lot)
            tx.do('INSERT OR IGNORE INTO scma_win_display(lot) VALUES(?)',lot)
            if tx.one('SELECT synced FROM scma_win_display WHERE lot=?',lot)['synced']:return 'skip'
            q=_row(tx,lot)
            create=not q
            if q:
                require(q['cid']==row['leader'] and q['pid'] and q['variant'] and q['state'] in
                        ('hidden','ready','pending') and (not q['cleanup'] or q['state']=='ready'),'review')
            else:
                # This row and its single-use random SKU are committed before
                # the API call, so a restart cannot create duplicate products.
                tx.do("""INSERT INTO scma_winpay(lot,cid,sku,started,until_ts,state)
                       VALUES(?,?,?,?,0,'preparing')""",lot,row['leader'],'SCM-WIN-'+secrets.token_hex(12).upper(),t)
                tx.do('UPDATE scma_win_display SET unleased=1 WHERE lot=?',lot)
                q=_row(tx,lot)
        try:
            with api.client() as c:
                if create:
                    q=_create(db,api,c,q)
                    # Verify stock zero and unpublished status before making the
                    # item eligible for the customer's explicit checkout.
                    _hide(db,api,c,q)
                _ensure_display(db,api,c,q)
            return 'created' if create else 'upgraded'
        except Exception:
            if create:
                with db.tx() as tx:
                    tx.do("""UPDATE scma_winpay SET state=CASE WHEN pid IS NULL THEN 'review'
                            ELSE 'hidden' END WHERE lot=? AND state='preparing'""",lot)
            raise


def sync_catalog(engine):
    db=engine.db
    if (not db or not db.live or not db.bid_mode or norm(engine.provider.gateway)!=norm(GATEWAY)
            or engine.info.get('audit')!='balanced' or engine.info.get('backup')!='verified'):
        engine.info['winner_products']=dict(state='paused')
        return
    # Process one product per pass, oldest deadline first. No public IDs,
    # customer details, prices, filenames or payment references in health data.
    with db.tx() as tx:
        now=db.now()
        entries=tx.rows("""SELECT s.lot,s.leader,p.state,p.pid,p.cid,d.synced,d.retry_at,d.issue,d.uploading,d.image_id
                 FROM scma_sale s LEFT JOIN scma_winpay p ON p.lot=s.lot
                 LEFT JOIN scma_win_display d ON s.lot=d.lot
                 WHERE s.status='won' AND s.deadline>? AND s.stop<=? AND s.bids>0
                 ORDER BY s.deadline,s.lot""",now,now)
        review=ready=0
        todo=[]
        for e in entries:
            if (e['state']=='review' or (e['cid'] and e['cid']!=e['leader']) or
                    scm_nonpayment.conflict(tx,e['lot'])):
                review+=1
            elif e['synced'] and e['pid']:
                ready+=1
            elif (e['retry_at'] or 0)<=now and e['state']!='preparing':
                todo.append(e['lot'])
        previous=engine.info.get('winner_products',{})
        report=dict(eligible=len(entries),ready=ready,review=review,checkedAt=now,
                    linked=sum(bool(e['pid']) for e in entries),
                    pictures=sum(bool(e['image_id']) for e in entries),
                    pendingImages=sum(bool(e['uploading']) for e in entries),
                    created=previous.get('created',0),upgraded=previous.get('upgraded',0))
        issue=next((e['issue'] for e in entries if e['issue'] and not e['synced']),None)
        if issue:report['issue']=issue
    if todo:
        lot=todo[0]
        try:
            outcome=_stage(engine,lot)
            if outcome!='skip':
                report[outcome]+=1
                report['ready']+=1
        except Exception as ex:
            if isinstance(ex,httpx.HTTPStatusError):
                action=ex.request.method.lower()
                target='image' if ex.request.url.path.endswith('/images.json') else 'product'
                try:
                    errors=ex.response.json().get('errors',{})
                    fields=sorted(set(errors) & {'base','image','src','file','filename','attachment','position',
                                  'product','product_id','name','alias','tags','sku','variants','price','variant'})
                except Exception:fields=[]
                reason='_'.join([action,target,str(ex.response.status_code),*fields])
            elif isinstance(ex,Stop):reason=ex.reason
            else:reason=type(ex).__name__
            with db.tx() as tx:
                tx.do('UPDATE scma_win_display SET retry_at=?,issue=? WHERE lot=?',db.now()+90,reason,lot)
            report['issue']=reason
    report['remaining']=report['eligible']-report['ready']-review
    report['state']='syncing' if report['remaining'] else 'review' if review else 'ready'
    engine.info['winner_products']=report


def catalog_worker(engine):
    # Startup verifies the live Sapo theme and store. Do not compete for its
    # read quota during that one-off burst. Cart visibility and manual checkout
    # do not depend on the background pass or on this startup grace period.
    engine.info['winner_products']=dict(state='starting')
    time.sleep(54)
    while engine.db:
        try:sync_catalog(engine)
        except Exception as ex:
            engine.info['winner_products']=dict(state='retry',reason=type(ex).__name__)
        time.sleep(5)
