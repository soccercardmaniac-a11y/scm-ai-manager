"""Private ceilings and public standing prices. All writes share the ledger lock."""
from scm_identity import require

LIMIT=10**10
SCHEMA="""
CREATE TABLE IF NOT EXISTS scma_proxy(
    lot TEXT NOT NULL REFERENCES scma_lot(id), n BIGINT NOT NULL,
    cid TEXT NOT NULL REFERENCES scma_member(cid), ceiling BIGINT NOT NULL CHECK(ceiling>0),
    at BIGINT NOT NULL, PRIMARY KEY(lot,n));
CREATE INDEX IF NOT EXISTS scma_proxy_rank ON scma_proxy(lot,ceiling DESC,n);
CREATE INDEX IF NOT EXISTS scma_proxy_member ON scma_proxy(lot,cid,ceiling DESC);
"""

def own(tx,lot,cid):
    if not cid or not lot['bids']:return None
    row=tx.one('SELECT ceiling FROM scma_proxy WHERE lot=? AND cid=? ORDER BY ceiling DESC LIMIT 1',
               lot['id'],cid)
    if row:return row['ceiling']
    # Exact bids placed before the update are already public. Never infer
    # any higher authorization from a legacy bid or an unspent deposit.
    return tx.one('SELECT MAX(price) AS price FROM scma_bid WHERE lot=? AND cid=?',lot['id'],cid)['price']

def minimum(lot,demo,mine):
    if not lot['bids']:return lot['step'] if demo else lot['opening']
    return max(lot['price'],mine or 0)+lot['step']

def decorate(tx,data,cid,lot,demo):
    key=lot['id']
    mine=own(tx,lot,cid)
    rows=tx.rows('SELECT cid,price,at FROM scma_bid WHERE lot=? ORDER BY n DESC LIMIT 8',key)
    data.update(proxy=True,next=minimum(lot,demo,mine),
                participants=tx.one('SELECT COUNT(*) AS n FROM scma_hold WHERE lot=?',key)['n'],
                recentBids=[dict(price=r['price'],at=r['at'],mine=r['cid']==cid) for r in rows])
    if cid:data['myMax']=mine

def place(tx,cid,req,t,lot,demo):
    """Accept a ceiling only after entry. The leader pays at most one step above second place."""
    key=lot['id']
    require(tx.one("SELECT 1 FROM scma_hold WHERE lot=? AND cid=? AND status='held'",key,cid),'entry')
    ceiling=req.get('price')
    floor=minimum(lot,demo,own(tx,lot,cid))
    require(type(req.get('version')) is int and req['version']==lot['bids'] and
            type(ceiling) is int and floor<=ceiling<=LIMIT and (ceiling-floor)%lot['step']==0,'price')
    # Backfill exact, deposit-backed bids lazily. Free exercises never use this path.
    if lot['bids'] and not tx.one('SELECT 1 FROM scma_proxy WHERE lot=?',key):
        tx.do('INSERT INTO scma_proxy SELECT lot,n,cid,price,at FROM scma_bid WHERE lot=?',key)
    seq=tx.one('SELECT COALESCE(MAX(n),0)+1 AS n FROM scma_proxy WHERE lot=?',key)['n']
    tx.do('INSERT INTO scma_proxy(lot,n,cid,ceiling,at) VALUES(?,?,?,?,?)',key,seq,cid,ceiling,t)
    if (demo or lot)['leader']==cid:
        # A private raise must not change the public price, count, or timeline.
        return
    # Each member's ceilings only increase. Excluding the winner's entire
    # history prevents self-competition. The first offer at an equal limit wins.
    first=tx.one('SELECT cid,ceiling FROM scma_proxy WHERE lot=? ORDER BY ceiling DESC,n LIMIT 1',key)
    runner=tx.one('SELECT ceiling FROM scma_proxy WHERE lot=? AND cid<>? ORDER BY ceiling DESC,n LIMIT 1',
                  key,first['cid'])
    price=minimum(lot,demo,None)
    if runner:price=max(price,min(first['ceiling'],runner['ceiling']+lot['step']))
    require(price<=first['ceiling'],'price')
    # This is the current public leader's price, never the private offer log.
    tx.do('INSERT INTO scma_bid VALUES (?,?,?,?,?)',key,lot['bids']+1,first['cid'],price,t)
    if demo:
        tx.do('UPDATE scma_exercise SET leader=? WHERE lot=?',first['cid'],key)
        tx.do('UPDATE scma_lot SET price=?,bids=bids+1 WHERE id=?',price,key)
    else:
        tx.do('UPDATE scma_lot SET leader=?,price=?,bids=bids+1 WHERE id=?',first['cid'],price,key)
