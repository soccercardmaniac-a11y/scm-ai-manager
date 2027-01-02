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


def _get(tx,binding,*,initial_gift=False):
    plan=tx.one('SELECT * FROM scma_pack WHERE id=? AND sent IS NULL',binding)
    require(plan and (plan['anchor'] or initial_gift),'expired')
    return plan


def _unbooked(tx,key):
    # A delayed refresh, reset, or a second tab must not open a second route
    # to SPX after a tracking number is already reserved on either channel.
    require(not ship.direct_spx.record(tx,key) and not tx.one(
        'SELECT 1 FROM scma_sapo_ship_sync WHERE pack=? LIMIT 1',key),'spx_pending')


def issue(secret,engine,actor,data):
    db=engine.db
    key,ids,action=data.get('binding'),data.get('ids'),data.get('action')
    require(action in ('quote','book','print','reset') and data.get('confirm')==action,'confirm')
    require(type(key) is str and re.fullmatch('[0-9a-f]{32}',key) and type(ids) is list
            and 1<=len(ids)<=40 and all(type(i) is str for i in ids),'invalid')
    reset=action=='reset'
    gift_quote=action=='quote' and data.get('confirmGift') is True
    if reset:require(auth.is_manager(secret,actor),'forbidden',403)
    with db.tx() as tx:
        plan=_get(tx,key,initial_gift=gift_quote)
        if action=='print':require(not ship.direct_spx.record(tx,key),'spx_pending')
        else:_unbooked(tx,key)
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
            require(_get(tx,key)==plan,'changed')
            _unbooked(tx,key)
            require(tx.do('DELETE FROM scma_spx_lock WHERE pack=? AND created=?',key,lock['created']).rowcount==1,'changed')
            tx.do('DELETE FROM scma_spx_ticket WHERE pack=?',key)
            tx.do('UPDATE scma_pack SET expires=? WHERE id=?',db.now()+900,key)
            ship._event(tx,key,actor,'spx_reset',db.now())
        return dict(saved=True)
    grams=data.get('grams')
    if action!='print':
        require(data.get('channel')=='direct' and type(grams) is int and 1<=grams<=50000,'invalid')
        if 'dimensions' in data:
            dims=data['dimensions']
            require(type(dims) is list and len(dims)==3 and
                    all(type(n) is int and 1<=n<=60 for n in dims),'invalid')
        require(type(data.get('syncSapo',False)) is bool,'invalid')
    if action=='book':
        require(type(data.get('quoteId')) is str and re.fullmatch('[0-9a-f]{32}',data['quoteId']) and
                type(data.get('total')) is int and 0<=data['total']<=50000000,'invalid')
    if not plan['anchor']:
        require(gift_quote,'review')
        ship.gift_sapo.prepare(secret,engine,actor,plan,data)
    preview=ship._pack(secret,engine,actor,dict(op='preview',ids=ids,binding=key),verified={})
    gift=preview.get('giftSapo') is True and preview.get('giftOnlyPaid') is True
    if gift:
        require(not data.get('syncSapo') and (action!='quote' or gift_quote),'confirm')
        with db.tx() as tx:
            plan=_get(tx,key)
            require(plan['actor']==actor and plan['expires']>db.now(),'expired')
            if gift_quote and 'location' in data:
                # A stale tab might still be confirming a different province.
                remembered=ship.gift_sapo.entry(tx,ids[0][1:])
                require(remembered and ship.gift_sapo.location_for(secret,remembered)==
                        ship.direct_spx._location(data['location']),'ship_address')
    require(preview['binding']==key and preview['anchorId']==plan['anchor'],'changed')
    payload=dict(order=plan['anchor'],binding=key)
    if action=='print':
        code=preview.get('tracking')
        require(code and re.fullmatch('[a-zA-Z0-9-]{4,50}',code),'wrong_tracking')
        payload.update(tracking=code)
    else:
        require(not preview.get('tracking') and not preview.get('spxPending'),'spx_pending')
        require(preview['recipient'] and preview['cod']==0 and type(preview['goodsValue']) is int
                and (preview['goodsValue']==0 if gift else preview['goodsValue']>0) and preview['sapoUrl'],'review')
        # Sapo sends to its own address. Never silently use an old Stack
        # recipient or substitute another contact for the verified destination.
        require(preview.get('sapoEligible') is True and
                (not preview['stackOnly'] or data.get('confirmStack') is True),'ship_address')
        payload.update(grams=grams,goods=preview['goodsValue'])
        if 'dimensions' in data:payload['dimensions']=data['dimensions']
        if action=='book':
            payload.update(quoteId=data['quoteId'],total=data['total'])
            if data.get('syncSapo') is True:
                payload.update(syncSapo=True,orderCount=preview.get('sapoOrderCount',len(preview['orders'])))
        else:payload.update(quoteId=secrets.token_hex(16))
    with db.tx() as tx:
        now=db.now()
        current=_get(tx,key)
        require(current['signature']==plan['signature'] and current['expires']>now,'changed')
        if action!='print':
            _unbooked(tx,key)
            require(not ship._spx_pending(tx,key),'spx_pending')
        if action=='book':
            quote=tx.one("""SELECT payload FROM scma_spx_ticket
                      WHERE pack=? AND action='quoted' AND expires>?""",key,now)
            quoted={k:v for k,v in payload.items() if k not in ('total','syncSapo','orderCount')}
            require(quote and quoted==json.loads(quote['payload']),'spx_quote_expired')
        tx.do('DELETE FROM scma_spx_ticket WHERE expires<=? OR pack=?',now,key)
        result=dict(ticket=_ticket(tx,key,action,payload,min(now+90,current['expires'])))
        if gift and action=='quote':
            result.update({k:preview[k] for k in ('anchor','anchorId','sapoUrl')})
        return result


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
        fresh=ship._pack(secret,engine,actor,dict(op='preview',ids=json.loads(plan['selection'])),verified={})
        require(fresh['binding']==key and fresh['goodsValue']==payload['goods'] and
                fresh.get('sapoEligible') is True and
                not fresh.get('tracking') and not fresh.get('spxPending'),'changed')
    with db.tx() as tx:
        now=db.now()
        require(_get(tx,key)==plan and plan['expires']>now and plan['anchor']==payload['order'],'changed')
        require(tx.do('DELETE FROM scma_spx_ticket WHERE digest=? AND expires>?',digest,now).rowcount==1,'expired')
        if action!='print':
            _unbooked(tx,key)
            require(not ship._spx_pending(tx,key),'spx_pending')
        if action=='quote':
            # Bind the redeemable offer to the exact parcel, grams and optional
            # dimensions. This row is local only; no bearer token is given out.
            _ticket(tx,key,'quoted',payload,min(now+240,plan['expires']))
        if action=='book':
            payload['arm']=_ticket(tx,key,'arm',payload,min(now+60,plan['expires']))
        if action=='arm':
            tx.do('INSERT INTO scma_spx_lock VALUES(?,?)',key,now)
            tx.do('UPDATE scma_pack SET expires=? WHERE id=?',now+172800,key)
            ship._event(tx,key,actor,'spx_attempt',now)
            if payload.get('syncSapo') is True:
                ship._event(tx,key,actor,'spx_sync_approved',now)
            return dict(armed=True)
        return payload
