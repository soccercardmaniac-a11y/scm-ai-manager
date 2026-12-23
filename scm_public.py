"""SCM checkout leases for a single, non-shippable, Sapo deposit SKU."""
from datetime import datetime,timezone
import re
from scm_identity import require
from scm_evidence import HOLD
from scm_hold import SKU
from scm_qr_trial import LOCK,VARIANT,get_item,put

WALLET='SCM-WALLET-TOPUP'
PILOT='SCM-THU-COC-01'
PRIVATE='SCM-QR-RIENG-01'
LENGTH=30*60
SCHEMA="""CREATE TABLE IF NOT EXISTS scma_checkout(
    code TEXT PRIMARY KEY REFERENCES scma_intent(code), started INTEGER NOT NULL)"""

def verified(tx):
    return bool(tx.one("""SELECT 1 FROM scma_qr_test WHERE status='verified' AND
            cleanup=0 AND oid IS NOT NULL AND receipt IS NOT NULL AND length(reference_hash)=64""")
            and not tx.one("SELECT 1 FROM scma_qr_test WHERE cleanup=1"))

def preflight(engine):
    """Validate the existing item without publishing it when scheduling a room."""
    db=engine.db
    require(db.live and db.variant==VARIANT and engine.info.get('state')=='live_verified'
            and engine.info.get('manager_configured'),'offline')
    with LOCK:
        with db.tx() as tx:
            require(verified(tx),'offline')
            n=tx.one('SELECT count(*) AS n FROM scma_checkout')['n']
        with engine.provider.client() as c:
            visible,stock=get_item(engine.provider,c)
        require(type(stock) is int and 0<=stock<=n and (n or not visible),'hold_setup')

def launch(db,tx,data,t):
    require(data.get('confirm')=='openPilot' and data.get('amount')==HOLD and
            data.get('duration')==LENGTH and db.live and verified(tx),'confirm')
    require(not tx.one("SELECT 1 FROM scma_lot WHERE id=? OR status='open'",PILOT)
            and not tx.one("SELECT 1 FROM scma_item WHERE id=?",PILOT),'duplicate')
    # Reserved ledger key. The common table has non-null minimums for real lots.
    # This session is never eligible for a bid, award, or balance payment.
    tx.do("""INSERT INTO scma_lot(id,title,image,start,stop,opening,step,status,price)
             VALUES(?,?,'',?,?,1000000,1,'open',0)""",PILOT,'Phiên thử cọc công khai',t,t+LENGTH)
    return PILOT

def eligible(db,tx,cid,code):
    t=db.now()
    if db.live and tx.one("""SELECT 1 FROM scma_intent i JOIN scma_lot l ON i.lot=l.id
            WHERE i.code=? AND i.cid=? AND i.kind='topup' AND i.lot=? AND l.status='wallet'
              AND i.status='created' AND i.oid IS NULL AND i.receipt IS NULL
              AND i.variant=? AND i.sku=? AND i.amount=? AND i.expires>?""",
            code,cid,WALLET,VARIANT,SKU,HOLD,t+2):return True
    return db.live and tx.one("""SELECT 1 FROM scma_intent i JOIN scma_lot l ON l.id=i.lot
            WHERE i.code=? AND i.cid=? AND i.kind='deposit' AND i.status='created'
              AND i.variant=? AND i.sku=? AND i.amount=? AND i.expires>?
              AND l.status='open' AND l.start<=? AND l.stop>?
              AND NOT EXISTS(SELECT 1 FROM scma_hold h WHERE h.lot=i.lot AND h.cid=i.cid)""",
            code,cid,VARIANT,SKU,HOLD,t+2,t,t+2)

def leases(tx,t):
    rows=tx.rows("""SELECT a.code FROM scma_checkout a JOIN scma_intent i ON i.code=a.code
             JOIN scma_lot l ON l.id=i.lot WHERE i.status='created' AND i.expires>?
             AND NOT EXISTS(SELECT 1 FROM scma_inline x WHERE x.code=a.code
                 AND x.stage IN ('profile','provider_form','province','amount','note','qr_image'))
             AND ((i.kind='deposit' AND l.status='open' AND l.stop>?)
               OR (i.kind='topup' AND i.lot=? AND l.status='wallet'))""",t,t,WALLET)
    return {r['code'] for r in rows}

def stock_to(c,n):
    put(c,dict(variants=[dict(id=int(VARIANT),inventory_quantity=n)]))

def checkout(engine,cid,code,*,direct=False):
    """Explicitly requested after cart validation. No Sapo order or payment is made here."""
    from scm_desk import ready
    db,api=engine.db,engine.provider
    require(type(code) is str and re.fullmatch(r'SCMA[A-F0-9]{24}',code),'invalid')
    require(ready(engine) and db.variant==VARIANT,'offline')
    with LOCK:
        with db.tx() as tx:
            require(verified(tx) and eligible(db,tx,cid,code),'expired')
            if not direct:require(not tx.one("SELECT 1 FROM scma_inline WHERE code=?",code),'pending')
            old=tx.one('SELECT 1 FROM scma_checkout WHERE code=?',code)
            previous=tx.one('SELECT COUNT(*) AS n FROM scma_checkout')['n']
            tx.do('INSERT INTO scma_checkout(code,started) VALUES(?,?) ON CONFLICT DO NOTHING',code,db.now())
            tx.do("""INSERT INTO scma_funding(code,started)
                  SELECT code,? FROM scma_intent WHERE code=? AND kind='topup' ON CONFLICT DO NOTHING""",db.now(),code)
            n=len(leases(tx,db.now()))
        # Commit the lease first so that a restart during either PUT always
        # leaves a durable cleanup task. Never refill a consumed reservation.
        with api.client() as c:
            shown,stock=get_item(api,c)
            require(type(stock) is int and 0<=stock<=previous and (previous or not shown),'hold_setup')
            if old and shown and not stock:require(False,'pending')
            target=min(n,stock+int(not old or not shown))
            require(target>0,'hold_setup')
            if stock!=target:stock_to(c,target)
            if not shown:
                require(get_item(api,c)==(False,target),'hold_setup')
                put(c,dict(published_on=datetime.now(timezone.utc).isoformat(timespec='seconds')))
            active,remaining=get_item(api,c)
            require(active and 0<remaining<=n,'hold_setup')
        engine.info['hold_item']='checkout_active'
        with db.tx() as tx:require(eligible(db,tx,cid,code),'expired')
        return dict(verified=True,ready=True,now=db.now())

def sweep(engine):
    """Expire stock for completed or expired checkouts, including after a restart."""
    db,api=engine.db,engine.provider
    with LOCK:
        with db.tx() as tx:
            tx.do("""DELETE FROM scma_qr_view WHERE code IN
                  (SELECT code FROM scma_intent WHERE expires<=? OR status NOT IN ('created','waiting'))""",db.now())
            reserved={r['code'] for r in tx.rows("SELECT code FROM scma_checkout")}
            if not reserved:return
            active=leases(tx,db.now()) if db.live else set()
            stale=reserved-active
            if not stale:return
        with api.client() as c:
            shown,stock=get_item(api,c)
            require(type(stock) is int and 0<=stock<=len(reserved),'hold_setup')
            if not active and shown:put(c,dict(published_on=None))
            if stock>len(active):stock_to(c,len(active))
            shown,stock=get_item(api,c)
            require(0<=stock<=len(active) and (active or not shown),'hold_setup')
        with db.tx() as tx:
            for code in stale:tx.do("DELETE FROM scma_checkout WHERE code=?",code)
        engine.info['hold_item']='checkout_active' if active else 'draft_verified'
