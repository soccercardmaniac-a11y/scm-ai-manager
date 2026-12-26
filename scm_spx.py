"""Single-use capabilities between the signed shipping desk and SCM's local Sapo helper.
All actual transport requests remain in Sapo. No session cookies or provider keys are relayed.
"""
import hashlib
import json
import re
import secrets

import scm_identity as auth
import scm_shipping as ship
from scm_identity import require

SCHEMA="""
CREATE TABLE IF NOT EXISTS scma_spx_ticket(
 digest TEXT PRIMARY KEY, pack TEXT NOT NULL REFERENCES scma_pack(id) ON DELETE CASCADE,
 action TEXT NOT NULL, payload TEXT NOT NULL, expires BIGINT NOT NULL);
CREATE INDEX IF NOT EXISTS scma_spx_exp ON scma_spx_ticket(expires);
"""


def _hash(value):
    return hashlib.sha256(value.encode('ascii')).hexdigest()


def _ticket(tx,key,action,payload,expires):
    value=secrets.token_hex(32)
    tx.do('INSERT INTO scma_spx_ticket VALUES(?,?,?,?,?)',_hash(value),key,action,json.dumps(payload),expires)
    return value


def _get(tx,binding):
    plan=tx.one('SELECT * FROM scma_pack WHERE id=? AND sent IS NULL',binding)
    require(plan and plan['anchor'],'expired')
    return plan


def issue(secret,engine,actor,data):
    db=engine.db
    key,ids,action=data.get('binding'),data.get('ids'),data.get('action')
    require(action in ('quote','book','print','reset') and data.get('confirm')==action,'confirm')
    require(type(key) is str and re.fullmatch('[0-9a-f]{32}',key) and type(ids) is list
            and 1<=len(ids)<=40 and all(type(i) is str for i in ids),'invalid')
    reset=action=='reset'
    if reset:require(auth.is_manager(secret,actor),'forbidden',403)
    with db.tx() as tx:
        plan=_get(tx,key)
        require(not ship.direct_spx.record(tx,key),'spx_pending')
        require(reset or plan['actor']==actor,'forbidden',403)
        require(sorted(ids)==json.loads(plan['selection']) and plan['expires']>db.now(),'expired')
        if reset:
            lock=ship._spx_pending(tx,key)
            require(lock and db.now()>=lock['created']+900,'spx_pending')
    if reset:
        # A delayed or disputed response is never retried automatically. Recheck
        # the anchor and release only the attempt lock, without moving any stock.
        order=ship._read(engine,plan['anchor'])
        require(str(order.get('id'))==plan['anchor'] and not order.get('fulfillments')
                and order.get('fulfillment_status') in ship.feed._OPEN and not order.get('cancelled_on')
                and not order.get('refunds') and not order.get('closed_on') and ship.stack.buyer(order)==plan['customer'] and order.get('financial_status')=='paid','wrong_tracking')
        with db.tx() as tx:
            require(_get(tx,key)==plan and not ship.direct_spx.record(tx,key),'changed')
            require(tx.do('DELETE FROM scma_spx_lock WHERE pack=? AND created=?',key,lock['created']).rowcount==1,'changed')
            tx.do('DELETE FROM scma_spx_ticket WHERE pack=?',key)
            tx.do('UPDATE scma_pack SET expires=? WHERE id=?',db.now()+900,key)
            ship._event(tx,key,actor,'spx_reset',db.now())
        return dict(saved=True)
    grams=data.get('grams')
    if action!='print':
        require(data.get('channel')=='direct' and type(grams) is int and 1<=grams<=50000,'invalid')
        # Only use the paid delivery order as the carrier order. A Stack release
        # address may differ from the delivery address of the old receipt.
        require('o'+plan['anchor'] in ids,'ship_address')
    if action=='book':
        require(type(data.get('quoteId')) is str and re.fullmatch('[0-9a-f]{32}',data['quoteId']) and
                type(data.get('total')) is int and 0<=data['total']<=50000000,'invalid')
    preview=ship._pack(secret,engine,actor,dict(op='preview',ids=ids))
    require(preview['binding']==key and preview['anchorId']==plan['anchor'],'changed')
    payload=dict(order=plan['anchor'],binding=key)
    if action=='print':
        code=preview.get('tracking')
        require(code and re.fullmatch('[a-zA-Z0-9-]{4,50}',code),'wrong_tracking')
        payload.update(tracking=code)
    else:
        require(not preview.get('tracking') and not preview.get('spxPending'),'spx_pending')
        require(preview['recipient'] and preview['cod']==0 and type(preview['goodsValue']) is int
                and preview['goodsValue']>0 and preview['sapoUrl'],'review')
        payload.update(grams=grams,goods=preview['goodsValue'])
        if action=='book':payload.update(quoteId=data['quoteId'],total=data['total'])
        else:payload.update(quoteId=secrets.token_hex(16))
    with db.tx() as tx:
        now=db.now()
        current=_get(tx,key)
        require(current['signature']==plan['signature'] and current['expires']>now,'changed')
        if action!='print':require(not ship._spx_pending(tx,key),'spx_pending')
        tx.do('DELETE FROM scma_spx_ticket WHERE expires<=? OR pack=?',now,key)
        return dict(ticket=_ticket(tx,key,action,payload,min(now+90,current['expires'])))


def redeem(secret,engine,data):
    require(type(data) is dict and set(data)=={'ticket','action'} and
            type(data['ticket']) is str and re.fullmatch('[a-f0-9]{64}',data['ticket']) and
            data['action'] in ('quote','book','arm','print'),'invalid',400)
    action=data['action']
    digest=_hash(data['ticket'])
    require(engine.ready() and engine.db.bid_mode and ship.scm_desk.ready(engine),'offline',503)
    db=engine.db
    with db.tx() as tx:
        row=tx.one('SELECT * FROM scma_spx_ticket WHERE digest=? AND action=? AND expires>?',digest,action,db.now())
        require(row,'expired')
        key=row['pack']
        plan=_get(tx,key)
    actor=plan['actor']
    require(auth.is_manager(secret,actor) or ship._staff(engine,actor),'forbidden',403)
    payload=json.loads(row['payload'])
    if action=='arm':
        # Re-read all receipts after staff confirmation and before crossing the write boundary.
        fresh=ship._pack(secret,engine,actor,dict(op='preview',ids=json.loads(plan['selection'])))
        require(fresh['binding']==key and fresh['goodsValue']==payload['goods'] and
                not fresh.get('tracking') and not fresh.get('spxPending'),'changed')
    with db.tx() as tx:
        now=db.now()
        require(_get(tx,key)==plan and plan['expires']>now and plan['anchor']==payload['order'],'changed')
        require(tx.do('DELETE FROM scma_spx_ticket WHERE digest=? AND expires>?',digest,now).rowcount==1,'expired')
        if action!='print':require(not ship._spx_pending(tx,key),'spx_pending')
        if action=='book':
            payload['arm']=_ticket(tx,key,'arm',payload,min(now+60,plan['expires']))
        if action=='arm':
            tx.do('INSERT INTO scma_spx_lock VALUES(?,?)',key,now)
            tx.do('UPDATE scma_pack SET expires=? WHERE id=?',now+172800,key)
            ship._event(tx,key,actor,'spx_attempt',now)
            return dict(armed=True)
        return payload
