"""Fund a signed-in customer's wallet through Sapo's native checkout.

Keep the funding instrument separate from a bid or a hold. A checkout
reservation is temporary. Its authorization survives cleanup for reconciliation.
"""
from scm_identity import require
from scm_public import WALLET,PRIVATE,PILOT,HOLD,VARIANT,SKU,verified
import scm_exercise
import scm_proxy


def legacy(tx,cid,lot,t):
    # Only a bound, timed-out no-sale checkout that never returned an image.
    # A second outstanding order, an unknown receipt, or a hold blocks switching.
    return tx.one("""SELECT i.* FROM scma_intent i JOIN scma_lot l ON l.id=i.lot
        JOIN scma_exercise e ON e.lot=i.lot JOIN scma_inline x ON x.code=i.code
        WHERE i.cid=? AND i.lot=? AND e.deposit=? AND l.status='open' AND l.stop>?
          AND x.stage='receipt' AND i.status IN ('expired','review') AND i.expires<=?
          AND i.kind='deposit' AND i.amount=? AND i.variant=? AND i.sku=?
          AND i.oid IS NOT NULL AND i.receipt IS NULL
          AND NOT EXISTS(SELECT 1 FROM scma_hold WHERE cid=i.cid AND lot=i.lot)
          AND NOT EXISTS(SELECT 1 FROM scma_intent p WHERE p.cid=i.cid AND p.lot=i.lot
             AND p.kind='deposit' AND p.code<>i.code AND (p.status IN ('review','created','waiting')
             OR (p.status='expired' AND p.oid IS NOT NULL)))""",
        cid,lot,HOLD,t+15,t,HOLD,VARIANT,SKU)


def previous_order(engine,cid,data):
    from scm_checkout import verified_order
    db=engine.db
    require(db.desk and type(data.get('lot')) is str and type(data.get('previous')) is str,'invalid')
    with db.tx() as tx:
        old=legacy(tx,cid,data['lot'],db.now())
    require(old and old['code']==data['previous'],'review')
    # Independent, read-only check outside the ledger write transaction.
    oid,_=verified_order(engine.provider,old,db,historical=True)
    require(oid==old['oid'],'review')
    return old['code'],oid


def check_previous(tx,cid,req,t,checked):
    old=legacy(tx,cid,req['lot'],t)
    require(old and old['code']==req.get('previous') and checked==(old['code'],old['oid']),'review')
    return old


def request(db,tx,cid,req,t,lot,demo,checked):
    from scm_ledger import uncertain
    require(db.desk and db.live and db.variant==VARIANT and verified(tx),'offline')
    require(req.get('confirm')=='topup' and type(req.get('amount')) is int and req['amount']==HOLD,'invalid')
    key=lot['id']
    require(key not in (PILOT,PRIVATE,WALLET) and lot['status']=='open' and
            lot['start']<=t<lot['stop']-15 and scm_proxy.minimum(lot,demo,None)<=scm_proxy.LIMIT,'closed')
    if demo:require(demo['deposit']==HOLD and scm_exercise.allowed(demo,cid),'forbidden',403)
    require(tx.one('SELECT 1 FROM scma_member WHERE cid=? AND free<?',cid,HOLD),'funds')
    require(not tx.one('SELECT 1 FROM scma_hold WHERE cid=? AND lot=?',cid,key),'duplicate')
    if req.get('previous') is not None:
        check_previous(tx,cid,req,t,checked)
    else:
        require(not uncertain(tx,cid,key) and not tx.one("""SELECT 1 FROM scma_intent WHERE
                cid=? AND lot=? AND kind='deposit' AND status IN ('created','waiting','review')""",cid,key),'review')
    require(not tx.one("""SELECT 1 FROM scma_intent WHERE cid=? AND kind='topup'
                    AND (status='review' OR (status='expired' AND oid IS NOT NULL))""",cid),'review')
    # All funding attempts share one ledger key, so the unique pending index
    # serializes even different tabs that are viewing different lots.
    tx.do("""INSERT INTO scma_lot(id,title,image,start,stop,opening,step,status,price)
          VALUES(?,'Nạp ví SCM','',0,0,1000000,1,'wallet',0) ON CONFLICT(id) DO NOTHING""",WALLET)
    require(tx.one("SELECT 1 FROM scma_lot WHERE id=? AND status='wallet'",WALLET),'offline')
    return db.ticket(tx,cid,{'id':WALLET},'topup',t)
