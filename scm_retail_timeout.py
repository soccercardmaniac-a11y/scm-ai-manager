"""SCM buy-now QR timeout. Keep all network access outside SQLite transactions.

Discovery never authorizes cancellation. Re-read the complete order and transaction
history twice after the deadline. Claim a single outbound attempt durably. If a
response is lost, only read back. Mail needs a fresh confirmed unpaid cancellation.
"""
import hashlib
import json
import time
from math import ceil

import scm_offer_receipts
import scm_notices
import scm_desk
import scm_retail_mail as mail
from scm_bank import GATEWAY, METHOD, norm
from scm_evidence import canonical_id, instant, vnd
from scm_identity import ADMIN
from scm_retail_filter import is_retail

PERIOD = 900
POLL = 20
SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_retail_policy(
 id INTEGER PRIMARY KEY CHECK(id=1), started INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS scma_retail_expiry(
 oid TEXT PRIMARY KEY, created INTEGER NOT NULL, signature TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('attempt','verify','sending','sent','protected','review','mail_failed')),
 attempted INTEGER NOT NULL, due INTEGER NOT NULL, checks INTEGER NOT NULL DEFAULT 0,
 sends INTEGER NOT NULL DEFAULT 0, mail_hash TEXT, transport TEXT);
CREATE INDEX IF NOT EXISTS scma_retail_follow_up ON scma_retail_expiry(state,due)
"""


def _active(engine):
    return (scm_desk.ready(engine) and engine.db.bid_mode and
            norm(engine.provider.gateway)==norm(GATEWAY))


def _qr(o):
    return (norm(o.get('gateway'))==norm(GATEWAY) and
            (o.get('payment_method_id') is None or canonical_id(o['payment_method_id'])==METHOD))


def _candidate(o,start,now):
    created=instant(o.get('created_on'))
    return (created>=start and created<=now and o.get('financial_status')=='pending' and
            not o.get('paid_on') and not o.get('cancelled_on') and _qr(o))


def due(tx,o,now):
    policy=tx.one('SELECT started FROM scma_retail_policy WHERE id=1')
    if policy and _candidate(o,policy['started'],now) and is_retail(tx,o):
        return ceil(instant(o['created_on']))+PERIOD


def _no_funds(o,rows,after=False):
    # "Unpaid" filters can also select partial payments or a successful authorization.
    # Reject those, pending transactions and any undecodable payment information.
    if (not _qr(o) or o.get('paid_on') or o.get('financial_status') not in
            (('pending','voided','unpaid') if after else ('pending',)) or
            any(o.get(k) is not None and vnd(o[k])!=0 for k in
                ('total_paid','total_received','paid_amount','total_refunded')) or
            type(rows) is not list):
        return False
    if not after and o.get('total_outstanding') is not None and vnd(o['total_outstanding'])!=vnd(o.get('total_price')):
        return False
    # Even an error or failed authorization can be inconclusive. Before a
    # cancellation require an empty history. Only the corresponding confirmed
    # void may appear on the subsequent read.
    if not rows:return True
    if not after or len(rows)!=1:return False
    r=rows[0]
    oid=canonical_id(o.get('id'))
    return bool(type(r) is dict and oid and canonical_id(r.get('id')) and
                canonical_id(r.get('order_id'))==oid and r.get('test') in (False,None) and
                r.get('kind')=='void' and r.get('status')=='success')


def _tag(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def _signature(o):
    # No name, email, address, receipt or payment token is kept in the timeout table.
    return _tag([[o.get(k) for k in ('id','name','order_number','created_on','email','gateway',
               'currency','total_price','total_discounts','shipping_lines','shipping_address')],
                 [[l.get(k) for k in ('id','product_id','variant_id','sku','quantity','price')]
                  for l in o['line_items']]])


def _read(api,c,oid):
    path='orders/'+oid
    o=api.read(c,path+'.json')['order']
    rows=api.read(c,path+'/transactions.json')['transactions']
    if (type(o) is not dict or canonical_id(o.get('id'))!=oid or
            not {'closed_on','cancelled_on','fulfillment_status','fulfillments','refunds'}<=o.keys()):
        raise ValueError('incomplete')
    return o,rows


def _valid(tx,o,rows,start,now):
    return (_candidate(o,start,now) and instant(o['created_on'])+PERIOD<=now and
            _no_funds(o,rows) and is_retail(tx,o))


def _attempt(engine,c,oid,created,start):
    db=engine.db
    first,rows=_read(engine.provider,c,oid)
    with db.tx() as tx:
        if not _valid(tx,first,rows,start,db.now()) or instant(first['created_on'])!=created:return False
    # Keep the final observation adjacent to the sole POST. A changed order,
    # one new authorization, or a sale prevents the transition.
    o,latest=_read(engine.provider,c,oid)
    with db.tx() as tx:
        now=db.now()
        if (engine.db is not db or not _active(engine) or not _valid(tx,o,latest,start,now)
                or _signature(first)!=_signature(o) or latest!=rows
                or first.get('modified_on')!=o.get('modified_on')):return False
        won=tx.do("""INSERT OR IGNORE INTO scma_retail_expiry
          (oid,created,signature,state,attempted,due) VALUES(?,?,?,'attempt',?,?)""",
          oid,int(created),_signature(o),now,now+45)
        if won.rowcount!=1:return False
    try:
        res=c.post(ADMIN+'orders/'+oid+'/cancel.json',json={'order_cancel':{
            'reason':'other','restock':True,'email':False}},timeout=8)
        res.raise_for_status()
    except Exception:
        # Even a timeout may have reached Sapo. Never repeat the cancellation.
        pass
    with db.tx() as tx:
        tx.do("UPDATE scma_retail_expiry SET state='verify',due=? WHERE oid=? AND state='attempt'",db.now(),oid)
    return True


def _finish(db,r,state,wait=0):
    with db.tx() as tx:
        tx.do("""UPDATE scma_retail_expiry SET state=?,due=?
                 WHERE oid=? AND checks=? AND state IN ('attempt','verify','sending')""",
              state,db.now()+wait,r['oid'],r['checks'])


def _verify(engine,c,oid):
    db=engine.db
    with db.tx() as tx:
        now=db.now()
        r=tx.one("""SELECT * FROM scma_retail_expiry WHERE oid=? AND state IN ('attempt','verify','sending')
                   AND due<=?""",oid,now)
        if not r:return
        if (r['state']=='sending' and r['transport']!='resend') or r['sends']>=5 or now-r['attempted']>=86400:
            tx.do("UPDATE scma_retail_expiry SET state='review' WHERE oid=?",oid)
            return
        r['checks']+=1
        tx.do("UPDATE scma_retail_expiry SET checks=?,due=? WHERE oid=?",r['checks'],now+90,oid)
    try:
        o,rows=_read(engine.provider,c,oid)
    except Exception:
        _finish(db,r,'verify' if r['checks']<9 else 'review',45)
        return
    scm_notices.observe(engine,[o])
    if not _no_funds(o,rows,True):
        _finish(db,r,'review')
        return
    if o.get('cancelled_on') is None:
        _finish(db,r,'verify' if r['checks']<5 else 'review',25)
        return
    when=instant(o.get('cancelled_on'))
    with db.tx() as tx:
        confirmed=(r['attempted']-2<=when<=min(db.now()+1,r['attempted']+120)
           and o.get('cancel_reason') in ('other',None,'') and is_retail(tx,o,allow_cancelled=True)
           and _signature(o)==r['signature'])
    if not confirmed:
        _finish(db,r,'review')
        return
    message=mail.prepare(o)
    if not message:
        _finish(db,r,'mail_failed')
        return
    if not mail.ready() or engine.db is not db or not _active(engine):
        _finish(db,r,'verify',60)
        return
    transport=mail.provider()
    tag=_tag([transport,message])
    if r['mail_hash'] and r['mail_hash']!=tag:
        _finish(db,r,'review')
        return
    with db.tx() as tx:
        ok=tx.do("""UPDATE scma_retail_expiry SET state='sending',sends=sends+1,mail_hash=?,transport=?,due=?
             WHERE oid=? AND checks=? AND state IN ('attempt','verify','sending')""",
             tag,transport,db.now()+120,oid,r['checks'])
        if ok.rowcount!=1:return
    result=mail.send(*message,'scm-retail-timeout-'+_tag(oid))
    if result=='retry' and r['sends']<4:
        _finish(db,r,'verify',(30,120,600,1800)[r['sends']])
    else:
        _finish(db,r,'sent' if result=='sent' else 'mail_failed')


def sweep(engine):
    if not _active(engine):return
    db,api=engine.db,engine.provider
    with db.tx() as tx:
        now=db.now()
        # A persistent cutover avoids retroactive cancellations, including on redeploy.
        tx.do('INSERT OR IGNORE INTO scma_retail_policy VALUES(1,?)',now+1)
        start=tx.one('SELECT started FROM scma_retail_policy WHERE id=1')['started']
        retry=tx.rows("""SELECT oid FROM scma_retail_expiry WHERE state IN ('verify','attempt','sending')
                         AND due<=? ORDER BY due LIMIT 6""",now)
    with api.client() as c:
        for item in retry:_verify(engine,c,item['oid'])
        # Sapo Web's status=any and fields filters can silently return an empty page.
        # Always inspect its plain orders feed. No customer fields are logged or stored.
        candidates=[]
        seen=set()
        # Most polls stop at the newest page. Every five minutes, also
        # rotate through older pages for delayed records or a service restart.
        deep=now>=getattr(engine,'_expiry_rescan',0)
        cursor=getattr(engine,'_expiry_cursor',2) if deep else 2
        page=1
        for _ in range(5):
            batch=api.read(c,'orders.json',limit=100,page=page)['orders']
            if not isinstance(batch,list) or len(batch)>100:raise ValueError('order feed')
            scm_notices.observe(engine,batch)
            try:
                scm_offer_receipts.observe(db,batch,api,c)
            except Exception:
                # An offer requiring inspection must not pause normal QR expiration.
                engine.info['offer_receipts']='review'
            for o in batch:
                if type(o) is not dict or not _candidate(o,start,now):continue
                created=instant(o['created_on'])
                oid=canonical_id(o.get('id'))
                if not oid or oid in seen or now<created+PERIOD:continue
                seen.add(oid)
                with db.tx() as tx:
                    if tx.one('SELECT 1 FROM scma_retail_expiry WHERE oid=?',oid) or not is_retail(tx,o):continue
                candidates.append((oid,created))
            if len(batch)<100 or all(0<instant(o.get('created_on'))<start for o in batch):
                if deep:engine._expiry_cursor=2
                break
            recent=any(instant(o.get('created_on'))>=now-2*PERIOD for o in batch)
            if not deep and not recent:break
            page=page+1 if recent else max(cursor,page+1)
        else:
            if deep:engine._expiry_cursor=page
        if deep:engine._expiry_rescan=now+300
        # New orders get priority over ambiguous receipts, which are rechecked
        # infrequently and never block other customers. No persistent contact data.
        later={k:v for k,v in getattr(engine,'_expiry_backoff',{}).items() if v>now}
        engine._expiry_backoff=later
        processed=0
        for oid,created in sorted(candidates,key=lambda pair:-pair[1]):
            if oid in later:continue
            try:
                if _attempt(engine,c,oid,created,start):
                    _verify(engine,c,oid)
                else:later[oid]=now+300
            except Exception:
                later[oid]=now+45
            processed+=1
            if processed>=8:break
    with db.tx() as tx:
        problem=tx.one("SELECT 1 FROM scma_retail_expiry WHERE state IN ('review','mail_failed') LIMIT 1")
    engine.info['retail_timeout']=dict(seconds=PERIOD,auto_cancel=True,
        state='ready' if mail.ready() else 'waiting_mail',mail=mail.provider() or 'unavailable',
        needs_review=bool(problem),last_check=db.now())


def worker(engine):
    while engine.db:
        started=time.monotonic()
        try:sweep(engine)
        except Exception:
            engine.info['retail_timeout']=dict(seconds=PERIOD,auto_cancel=False,state='retry')
        time.sleep(max(2,POLL-(time.monotonic()-started)))
