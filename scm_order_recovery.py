"""Read-only reconciliation for rejected Sapo forms in no-sale trial sessions."""
from scm_evidence import HOLD,instant,vnd,order_note

def no_matching_order(orders,ticket):
    # Do not unlock if the page does not cover the relevant time, if fields
    # are missing or if any order for that amount might be the deposit.
    if not isinstance(orders,list) or not orders:return False
    covered=False
    for row in orders:
        if not isinstance(row,dict):return False
        stamp=instant(row.get('created_on'))
        amount=vnd(row.get('total_price'))
        if stamp<=0 or amount<0 or ticket['code'] in order_note(row):return False
        if stamp<ticket['created']-30:covered=True
        elif amount==HOLD:return False
    return covered

def release_empty_requests(engine):
    """Release only an expired attempt with no receipt, order, hold or payment URL.
    Does not delete any records or change any wallet, actual order, or sale.
    """
    db=engine.db
    if not db or not db.desk or not db.live:return
    with db.tx() as tx:
        tickets=tx.rows("""SELECT i.code,i.created FROM scma_intent i
            JOIN scma_exercise e ON e.lot=i.lot JOIN scma_inline x ON x.code=i.code
            JOIN scma_lot l ON l.id=i.lot WHERE x.stage='pending' AND l.status='open'
            AND i.kind='deposit' AND i.status='expired' AND i.expires<=? AND i.oid IS NULL
            AND i.receipt IS NULL AND NOT EXISTS (SELECT 1 FROM scma_qr_view v WHERE v.code=i.code)
            AND NOT EXISTS (SELECT 1 FROM scma_hold h WHERE h.cid=i.cid AND h.lot=i.lot)""",db.now()-15)
    if not tickets:return
    with engine.provider.client() as c:
        orders=engine.provider.read(c,'orders.json',limit=100,page=1)['orders']
    for ticket in tickets:
        if not no_matching_order(orders,ticket):continue
        with db.tx() as tx:
            updated=tx.do("""UPDATE scma_inline SET stage='provider_form' WHERE code=? AND stage='pending'
                AND code IN (SELECT i.code FROM scma_intent i WHERE i.status='expired'
                AND i.oid IS NULL AND i.receipt IS NULL
                AND NOT EXISTS (SELECT 1 FROM scma_hold h WHERE h.cid=i.cid AND h.lot=i.lot)
                AND NOT EXISTS (SELECT 1 FROM scma_qr_view v WHERE v.code=i.code))""",ticket['code'])
            if updated.rowcount:engine.info['store_rejected_form']='no_order'
