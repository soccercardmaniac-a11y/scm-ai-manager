"""One non-retail Sapo shipping order per paid gift request, across packing sessions."""
import json

import scm_gift_order as orders
import scm_spx_direct as direct
from scm_identity import Stop, require
from scm_evidence import canonical_id

SCHEMA="""
CREATE TABLE IF NOT EXISTS scma_gift_order(
 shipment TEXT PRIMARY KEY REFERENCES scma_shipment(id), oid TEXT UNIQUE,
 created BIGINT NOT NULL, destination TEXT, grams INTEGER NOT NULL)
"""


def entry(tx,shipment):
    return tx.one('SELECT * FROM scma_gift_order WHERE shipment=?',shipment)


def selected(tx,paid,ids):
    # Never absorb a gift with its own physical order into an unrelated shipment.
    for q,_ in paid:
        row=entry(tx,q['id'])
        if row:
            require(ids==['s'+q['id']] and row['destination'],'gift_order_review')
            return row


def location_for(secret,row):
    obj=json.loads(direct._cipher(secret).decrypt(row['destination'].encode()))
    require(obj['shipment']==row['shipment'],'changed')
    return obj['location']


def recover(engine,row):
    if not row or row['oid']:return row
    shipment=row['shipment']
    oid=orders.recover_order(engine.provider,shipment,row['created'])
    require(canonical_id(oid)==oid and oid,'gift_order_pending')
    with engine.db.tx() as tx:
        tx.do('UPDATE scma_gift_order SET oid=? WHERE shipment=? AND created=? AND oid IS NULL',
              oid,shipment,row['created'])
        current=entry(tx,shipment)
        require(current and current['oid']==oid,'gift_order_pending')
        return current


def prepare(secret,engine,actor,plan,data):
    """The first explicitly approved quote can create an order, never a shipping label."""
    import scm_shipping as ship
    db=engine.db
    ids=data['ids']
    key=plan['id']
    require(data.get('confirmGift') is True and len(ids)==1 and ids[0].startswith('s')
            and not data.get('syncSapo'),'confirm')
    preview=ship._pack(secret,engine,actor,dict(op='preview',ids=ids,binding=key),verified={})
    require(preview.get('giftOnlyPaid') and preview.get('giftSapo') and not preview.get('tracking')
            and not preview.get('spxPending') and preview['cod']==preview['goodsValue']==0,'review')
    if preview['anchorId']:return
    shipment=ids[0][1:]
    # Only an explicitly verified missing province can supplement the paid address.
    edited=direct._edited(dict(data,recipient=preview['recipient']),preview)
    location=edited['location']
    sealed=direct._cipher(secret).encrypt(direct._text(dict(shipment=shipment,location=location)).encode()).decode()
    with db.tx() as tx:
        now=db.now()
        require(direct._plan(tx,key,actor,ids,now)==plan and not plan['anchor'],'changed')
        direct._unlocked(tx,key)
        require(not entry(tx,shipment),'gift_order_pending')
        tx.do('INSERT INTO scma_gift_order(shipment,created,destination,grams) VALUES(?,?,?,?)',
              shipment,now,sealed,data['grams'])
        tx.do('DELETE FROM scma_spx_quote WHERE pack=?',key)
        ship._event(tx,key,actor,'gift_order_requested',now)
    try:
        oid=orders.make_order(engine.provider,shipment,plan['customer'],preview,location,data['grams'])
    except Stop as exc:
        if exc.reason=='gift_order_refused':
            # Only a definitive rejection frees this request. On timeout future
            # calls search by the stable shipment marker and never POST again.
            with db.tx() as tx:
                tx.do('DELETE FROM scma_gift_order WHERE shipment=? AND destination=? AND oid IS NULL',shipment,sealed)
        raise
    require(oid and canonical_id(oid)==oid,'gift_order_pending')
    with db.tx() as tx:
        tx.do('UPDATE scma_gift_order SET oid=? WHERE shipment=? AND destination=? AND oid IS NULL',
              oid,shipment,sealed)
        current=entry(tx,shipment)
        require(current and current['oid']==oid,'gift_order_pending')
        ship._event(tx,key,actor,'gift_order_linked',db.now())


def describe(secret,row,order,customer,out):
    import scm_shipping as ship
    require(out.get('giftOnlyPaid') and not out['anchorId'] and row['oid']==canonical_id(order.get('id')),
            'gift_order_review')
    location=location_for(secret,row)
    direct._edited(dict(location=location,recipient=out['recipient'],grams=row['grams'],confirmProvince=True),dict(out,binding=row['shipment']))
    match=orders.verify_order(order,row['shipment'],customer,out,location)
    require(order.get('fulfillments') or (not order.get('tracking_number') and not order.get('tracking_numbers')
            and not order.get('closed_on')),'gift_order_review')
    out.update(anchorId=row['oid'],anchor=ship._num(order),sapoEligible=match is True,
               sapoUrl=ship.auth.ADMIN+'orders/'+row['oid']+'#scm-ship-spx',weightGrams=row['grams'],
               recipient=dict(out['recipient'],address=', '.join(location[k] for k in direct.ADDRESS if location[k])))
