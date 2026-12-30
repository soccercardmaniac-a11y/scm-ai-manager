"""Scoped SCM warehouses. A Sapo customer proof identifies a person, never a privilege."""
import hashlib
import json
import re
import secrets
import os
import shutil
import time

import scm_access
import scm_contact
import scm_desk
import scm_nonpayment
import scm_partner_catalog as catalog
import scm_offer_policy as offer_policy
import scm_partner_orders as orders
import scm_partner_finance as finance
import scm_partner_stack as stack
import scm_partner_stock as stock
from scm_identity import require, verify, throttle, is_manager

SCHEMA = scm_access.SCHEMA + """
CREATE TABLE IF NOT EXISTS scma_partner(
 cid TEXT PRIMARY KEY, name TEXT NOT NULL DEFAULT 'Kho Supplies',
 active INTEGER NOT NULL CHECK(active IN (0,1)), since BIGINT NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS scma_partner_single(
 cid TEXT PRIMARY KEY REFERENCES scma_partner(cid));
CREATE TABLE IF NOT EXISTS scma_partner_lot(
 lot TEXT PRIMARY KEY REFERENCES scma_item(id), cid TEXT NOT NULL REFERENCES scma_partner(cid));
CREATE INDEX IF NOT EXISTS scma_partner_by_cid ON scma_partner_lot(cid);
CREATE TABLE IF NOT EXISTS scma_partner_pair(
 cid TEXT PRIMARY KEY, digest TEXT NOT NULL UNIQUE, expires BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS scma_partner_audit(
 owner TEXT NOT NULL, cid TEXT NOT NULL, action TEXT NOT NULL, at BIGINT NOT NULL);
"""


def _capacity(tx,db,t):
    """Manager-only counters. No customer details or bid ceilings."""
    row=tx.one("""SELECT COUNT(*) AS visible,
            COUNT(CASE WHEN s.start<=? AND s.stop>? AND s.status='open' THEN 1 END) AS live,
            COUNT(CASE WHEN s.start>? AND s.status='open' THEN 1 END) AS upcoming
            FROM scma_sale s JOIN scma_item i ON i.id=s.lot
            WHERE i.phase='listed' AND s.status<>'cancelled'
            AND (s.status='open' OR COALESCE(s.deadline,s.stop+86400)>?)""",t,t,t,t)
    row.update(tx.one("""SELECT COUNT(*) AS offers,COUNT(DISTINCT cid) AS bidders
                      FROM scma_sale_offer WHERE at>? AND at<=?""",t-86400,t))
    try:
        space=shutil.disk_usage(os.path.dirname(os.path.abspath(db.path)))
        row.update(totalMiB=space.total//1048576,freeMiB=space.free//1048576,
                   dbKiB=os.stat(db.path).st_size//1024)
    except OSError:pass
    return row


def _warehouse(tx,cid):
    # Original Supplies accounts have no marker. The marker is never removed
    # on revocation, so a regrant cannot change the scope of historical stock.
    return tx.one("""SELECT p.name,p.active,
                  CASE WHEN s.cid IS NULL THEN 'supplies' ELSE 'single' END AS kind
                  FROM scma_partner p LEFT JOIN scma_partner_single s ON s.cid=p.cid
                  WHERE p.cid=?""",cid)


def active(tx,cid):
    row=_warehouse(tx,cid)
    return row if row and row['active'] else None


def require_partner(tx,cid):
    row=active(tx,cid)
    require(row and not scm_nonpayment.blocked(tx,cid),'forbidden',403)
    return row


def decorate(tx,out,cid):
    p=active(tx,cid) if cid and not out.get('auctionBanned') else None
    if p:out.update(partner=True,partnerKind=p['kind'])
    assignments={}
    for marks,ids in scm_desk.visible_batches(i['id'] for i in out['lots']):
        rows=tx.rows("""SELECT p.lot,p.cid,s.cid AS singles
                 FROM scma_partner_lot p LEFT JOIN scma_partner_single s ON p.cid=s.cid
                 WHERE p.lot IN ("""+marks+")",*ids)
        assignments.update((a['lot'],a) for a in rows)
    for item in out['lots']:
        assignment=assignments.get(item['id'])
        if assignment and assignment['cid']==cid:
            item['ownListing']=True
            item['partnerSingle' if assignment['singles'] else 'partnerSupply']=True


def _lots(tx,cid,now,lot=None):
    rows=tx.rows(f"""SELECT i.id,i.title,i.start,i.stop,i.phase,i.opening,s.price,{scm_desk.SHARE_FIELDS}
               FROM scma_partner_lot p JOIN scma_item i ON i.id=p.lot
               LEFT JOIN scma_sale s ON s.lot=p.lot LEFT JOIN scma_share h ON h.lot=p.lot
               WHERE p.cid=? """+("AND p.lot=? " if lot else "")+"ORDER BY i.updated DESC",
               cid,*([lot] if lot else []))
    result=[]
    for r in rows:
        status=r['sale_status'] or r['phase']
        if status=='open' and r['start']>now:status='upcoming'
        result.append(dict(id=r['id'],title=r['title'],status=status,start=r['start'],end=r['stop'],
                           stockCode=stock.lot_code(tx,r['id']),opening=r['opening'],price=r['price'] if r['sale_bids'] else r['opening'],
                           bids=r['sale_bids'] or 0,shareCode=scm_desk._share_code(r,now,True)))
    return result


def _digest(code):
    require(type(code) is str and re.fullmatch('[a-fA-F0-9]{12}',code),'invalid_code')
    return hashlib.sha256(code.upper().encode()).hexdigest()


def _pair(tx,cid,t):
    require(not active(tx,cid) and not scm_nonpayment.blocked(tx,cid),'forbidden',403)
    code=secrets.token_hex(6).upper()
    tx.do('DELETE FROM scma_partner_pair WHERE cid=? OR expires<=?',cid,t)
    tx.do('INSERT INTO scma_partner_pair VALUES(?,?,?)',cid,_digest(code),t+600)
    return dict(code=code,expires=t+600)


def _target(tx,data,t):
    row=tx.one('SELECT cid FROM scma_partner_pair WHERE digest=? AND expires>?',_digest(data.get('code')),t)
    require(row and not scm_nonpayment.blocked(tx,row['cid']),'invalid_code')
    return row['cid']


def _supplies_history(tx,who):
    """A warehouse can be corrected only before use. Even an archived lot counts."""
    # Examine seller bindings only. Buying, bidding and staff roles are unrelated.
    # Dispatch and stack lines also protect their dependent shipments and finances.
    row=tx.one("""WITH target(who) AS (VALUES (?))
        SELECT 'product' AS reason FROM scma_partner_product,target WHERE cid=who
        UNION ALL SELECT 'auction' FROM scma_partner_lot,target WHERE cid=who
        UNION ALL SELECT 'stock' FROM scma_partner_stock,target WHERE cid=who
        UNION ALL SELECT 'stock' FROM scma_catalog_draft,target WHERE cid=who
        UNION ALL SELECT 'order' FROM scma_partner_dispatch,target WHERE cid=who
        UNION ALL SELECT 'commission' FROM scma_commission,target WHERE cid=who
        UNION ALL SELECT 'stack' FROM scma_partner_stack,target WHERE seller=who
        UNION ALL SELECT 'stack' FROM scma_stack_event,target WHERE seller=who
        UNION ALL SELECT 'shipment' FROM scma_shipment,target WHERE seller=who
        UNION ALL SELECT 'offers' FROM scma_buy_preference,target WHERE scope='seller' AND reference=who
        UNION ALL SELECT 'delegate' FROM scma_staff_log,target WHERE action='catalogFor' AND subject=who
        LIMIT 1""",who)
    return row['reason'] if row else None


def _permission(tx,cid,op,data,t,*,email_target=None):
    who=data.get('id')
    require(type(who) is str and re.fullmatch('[1-9][0-9]{0,18}',who) and who!=cid,'invalid')
    require(data.get('confirm')==op,'confirm')
    if op=='grant':
        require(data.get('wide',False) is False and who==(email_target or _target(tx,data,t)),'invalid_code')
        kind=data.get('kind','supplies')
        require(kind in ('supplies','single'),'invalid')
        old=_warehouse(tx,who)
        require(not old or not old['active'],'partner_exists')
        converting=data.get('convertUnusedSupplies') is True
        if converting:
            # Only the owner-confirmed email flow allows conversion. Check again
            # inside the grant transaction, after the final Sapo lookup.
            require(email_target==who and data.get('op')=='grantEmail'
                    and kind=='single' and old and old['kind']=='supplies'
                    and not _supplies_history(tx,who),'kind_locked')
        else:
            require(not old or old['kind']==kind,'kind_locked')
        if kind=='supplies':
            require(not tx.one("""SELECT 1 FROM scma_partner p WHERE active=1
                                AND NOT EXISTS(SELECT 1 FROM scma_partner_single s WHERE s.cid=p.cid)"""),
                    'partner_exists')
        name=scm_desk.string(data.get('name'),60)
        tx.do("""INSERT INTO scma_partner(cid,name,active,since) VALUES(?,?,1,?)
              ON CONFLICT(cid) DO UPDATE SET active=1,since=excluded.since,name=excluded.name""",who,name,t)
        if kind=='single' and (not old or converting):
            tx.do('INSERT INTO scma_partner_single(cid) VALUES(?)',who)
        if converting:
            tx.do("INSERT INTO scma_partner_audit VALUES(?,?,'supplies_to_single',?)",cid,who,t)
    else:
        require(tx.do('UPDATE scma_partner SET active=0 WHERE cid=? AND active=1',who).rowcount==1,'changed')
        offer_policy.reset_review(tx,who,cid,t)
    tx.do('DELETE FROM scma_access_preview WHERE cid=?',who)
    tx.do('DELETE FROM scma_partner_pair WHERE cid=?',who)
    tx.do('INSERT INTO scma_partner_audit VALUES(?,?,?,?)',cid,who,op,t)
    return dict(saved=True)


def _create_lot(engine,cid,data):
    db=engine.db
    key=data.get('key')
    require(type(key) is str and re.fullmatch('[a-f0-9-]{32,64}',key),'invalid')
    fields={'title','description','opening','start','stop','photos','category','specs'}
    if data.get('category')=='single':fields.add('stockCode')
    specs=data.get('specs',{})
    require(type(specs) is dict and specs.keys()<={'referencePrice'},'invalid')
    require(set(data)<=fields|{'key','proof','op','confirm'},'invalid')
    payload={k:v for k,v in data.items() if k in fields}
    for field in ('title','description'):
        s=payload.get(field,'')
        require(type(s) is str and not re.search(r'https?\s*:|www\.|://|javascript:|\{[%{]',s,re.I),'invalid')
    digest=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
    with db.tx() as tx:
        partner=require_partner(tx,cid)
        require(payload.get('category')==partner['kind'],'invalid')
        log_action='partnerSingle' if partner['kind']=='single' else 'partnerSupplies'
        t=db.now()
        old=tx.one('SELECT * FROM scma_staff_log WHERE opid=?',key)
        if old:
            require(old['action']==log_action and old['cid']==cid and old['digest']==digest,'duplicate')
            lot=old['subject']
        else:
            # Explicit start means a scheduled sale. Do not silently open a missed schedule.
            start=payload.get('start')
            require(start is None or (type(start) is int and start>t),'time')
            require(type(payload.get('stop')) is int and payload['stop']>(start or t),'time')
            require(payload.get('photos'),'photo_count')
            if partner['kind']=='single':stock.code(payload.get('stockCode'))
            lot=scm_desk.save(db,tx,payload,t)
            action='publishNow' if start is None else 'publishSale'
            scm_desk.write(engine,tx,dict(id=lot,rev=1,confirm=action),t,action,None,cid)
            tx.do('INSERT INTO scma_partner_lot(lot,cid) VALUES(?,?)',lot,cid)
            if partner['kind']=='single':stock.claim_lot(tx,cid,lot,payload.get('stockCode'))
            tx.do('INSERT INTO scma_staff_log VALUES(?,?,?,?,?,?)',key,cid,digest,t,log_action,lot)
        return dict(id=lot,shareCode=_lots(tx,cid,t,lot)[0]['shareCode'])


def _categories(info,kind):
    known=info.get('partners',{})
    if kind=='single':
        options=known.get('singles',catalog.SINGLE_CATEGORIES)
        return [cat for cat in catalog.SINGLE_CATEGORIES if cat in options]
    return known['available'] if known.get('state') in ('verified','partial') else catalog.CATEGORIES


def _delegate(tx,owner,who):
    require(type(who) is str and re.fullmatch('[1-9][0-9]{0,18}',who) and who!=owner,'invalid')
    partner=active(tx,who)
    require(partner and not scm_nonpayment.blocked(tx,who),'changed')
    return partner


def _record_delegate(tx,cid,who,data,t):
    # Bind the manager's idempotency key to exactly one seller and payload.
    # This is an intent, not evidence that a product was published in Sapo.
    key=data.get('key')
    require(type(key) is str and re.fullmatch('[0-9a-f-]{36}',key),'invalid')
    values={k:v for k,v in data.items() if k!='proof'}
    digest=hashlib.sha256(json.dumps(values,sort_keys=True).encode()).hexdigest()
    old=tx.one('SELECT * FROM scma_staff_log WHERE opid=?',key)
    if old:
        require(old['action']=='catalogFor' and old['cid']==cid and old['digest']==digest,'duplicate')
    else:
        tx.do('INSERT INTO scma_staff_log VALUES(?,?,?,?,?,?)',key,cid,digest,t,'catalogFor',who)


def handle(secret,engine,info,data):
    require(type(data) is dict and type(data.get('op')) is str,'invalid',400)
    require(type(data.get('proof')) is dict,'session',401)
    cid=verify(data['proof'],secret,time.time(),info)
    owner=is_manager(secret,cid)
    require(engine.ready() and getattr(engine.db,'bid_mode',False),'storage',503)
    throttle('supplies:'+cid,100)
    db=engine.db
    op=data['op']
    import scm_stock_drafts as drafts
    if op in ('previewGradeStock','syncGradeStock'):
        require(owner,'forbidden',403)
        require(scm_desk.ready(engine),'offline',503)
        throttle('grade-stock:'+cid,20)
        import scm_grade_stock
        if op=='previewGradeStock':return scm_grade_stock.preview(engine,cid,data)
        return scm_grade_stock.sync(engine,cid,data)
    if op=='showDraftFor':
        require(owner,'forbidden',403)
        require(scm_desk.ready(engine) and engine.provider is not None,'offline')
        throttle('partner-draft:'+cid,80)
        return drafts.handle(engine,cid,data)
    if op in drafts.OPS:
        require(not owner,'forbidden',403)
        require(scm_desk.ready(engine) and engine.provider is not None,'offline')
        throttle('partner-draft:'+cid,80)
        return drafts.handle(engine,cid,data)
    if op in scm_access.OPS:
        require(owner,'forbidden',403)
        throttle('access:'+cid,24)
        return scm_access.handle(engine,cid,data)
    import scm_stack_ship,scm_intake
    # A warehouse account may still shop for itself. Only SCM can examine
    # customer custody or act on a shipping request for someone else.
    if op in ('stack','syncStack','releaseStack','acceptShip','shipAddress','sendShip'):
        require(owner,'forbidden',403)
    if op in scm_intake.OPS:
        require(owner,'forbidden',403)
        if op!='intake':
            require(scm_desk.ready(engine) and engine.provider is not None,'offline')
            throttle('intake:'+cid,60)
        return scm_intake.handle(engine,cid,owner,data)
    if op in scm_stack_ship.OPS:
        require(scm_desk.ready(engine) and engine.provider is not None,'offline')
        throttle('partner-update:'+cid,30)
        return scm_stack_ship.handle(engine,cid,owner,data)
    if op in ('finance','setCommission','recordPayout','reconcile','stack','myStack','syncStack',
              'requestPickup','cancelPickup','releaseStack','rateSeller'):
        if op not in ('finance','stack','myStack'):
            require(scm_desk.ready(engine) and engine.provider is not None,'offline')
            throttle('partner-update:'+cid,30)
        if op=='myStack' and data.get('page',1)==1 and scm_desk.ready(engine) and engine.provider:
            stack.discover_mine(engine,cid)
        handler=finance if op in ('finance','setCommission','recordPayout','reconcile') else stack
        return handler.handle(engine,cid,owner,data)
    if op=='view':
        with db.tx() as tx:
            t=db.now()
            if owner:
                people=tx.rows("""SELECT p.cid AS id,p.name,p.active,
                                  CASE WHEN s.cid IS NULL THEN 'supplies' ELSE 'single' END AS kind
                                  FROM scma_partner p LEFT JOIN scma_partner_single s ON p.cid=s.cid
                                  ORDER BY p.active DESC,p.since DESC,p.cid""")
                return dict(role='owner',capacity=_capacity(tx,db,t),partners=[dict(p,active=bool(p['active']),wide=False,
                            finance=finance.summary(tx,p['id']),rating=stack.rating(tx,p['id']),
                            **offer_policy.review_settings(tx,p['id'])) for p in people],
                            assignments=orders.owner_summary(tx,t),**scm_access.directory(tx,engine))
            if not active(tx,cid):return dict(role='member')
            p=require_partner(tx,cid)
            options=_categories(info,p['kind'])
            result=dict(role='partner',name=p['name'],kind=p['kind'],rating=stack.rating(tx,cid),wide=False,categories=options,
                        partnerReviews=offer_policy.may_review(tx,cid),shopOffers=offer_policy.shop_enabled(tx),
                        products=catalog.list_products(tx,cid),drafts=drafts.list_drafts(tx,cid),
                        lots=_lots(tx,cid,t),**catalog.offer_settings(tx,cid))
        catalog.attach_covers(engine.provider,result['products'])
        return result
    with db.tx() as tx:
        t=db.now()
        if op=='setOfferReviewer':
            require(owner,'forbidden',403)
            throttle('access:'+cid,24)
            return offer_policy.configure_reviewer(tx,cid,data,t)
        if op in ('setProductOffers','setWarehouseOffers'):
            require(not owner,'forbidden',403)
            require(scm_desk.ready(engine),'offline')
            throttle('partner-update:'+cid,30)
            return catalog.set_offers(tx,cid,data,t)
        if op=='catalogFor':
            require(owner,'forbidden',403)
            who=data.get('id')
            p=_delegate(tx,cid,who)
            return dict(id=who,name=p['name'],kind=p['kind'],categories=_categories(info,p['kind']),
                        drafts=drafts.list_drafts(tx,who),publishedDrafts=drafts.published_drafts(tx,who),
                        **catalog.offer_settings(tx,who))
        if op=='pair':
            require(not owner,'forbidden',403)
            throttle('supplies-pair:'+cid,6)
            return _pair(tx,cid,t)
        if op in ('inspect','grant','revoke'):
            require(owner,'forbidden',403)
            if op!='inspect':return _permission(tx,cid,op,data,t)
            who=_target(tx,data,t)
            previous=_warehouse(tx,who)
        elif op=='createProduct' and 'partnerId' in data:
            require(owner and data.get('confirm')==op,'forbidden',403)
            require(scm_desk.ready(engine) and engine.provider is not None,'offline')
            throttle('supplies-create:'+cid,12)
            who=data['partnerId']
            _delegate(tx,cid,who)
            _record_delegate(tx,cid,who,data,t)
        else:
            require(not owner,'forbidden',403)
            require_partner(tx,cid)
    if op=='inspect':
        try:label=scm_contact.profile(engine,who)[0].get('masked','')
        except Exception:label=''
        return dict(id=who,label=label,kind=previous['kind'] if previous else None)
    if op=='orders':
        throttle('supplies-orders:'+cid,18)
        return orders.inbox(engine,cid,data.get('page',1))
    require(scm_desk.ready(engine) and engine.provider is not None,'offline')
    if op in ('directAddress','sendDirect'):
        import scm_direct
        throttle('partner-update:'+cid,30)
        return scm_direct.handle(engine,cid,data)
    if op=='orderState':return orders.change(engine,cid,data)
    require(op in ('createLot','createProduct') and data.get('confirm')==op,'forbidden',403)
    if owner:
        return catalog.create(engine,who,{k:v for k,v in data.items() if k!='partnerId'},actor=cid)
    throttle('supplies-create:'+cid,12)
    if op=='createLot':return _create_lot(engine,cid,data)
    return catalog.create(engine,cid,data)


def dispatch_worker(engine):
    """Index assigned items even with the portal closed. Never request recipient details."""
    while engine.ready():
        try:
            engine.info['partner_dispatch']='ready' if orders.dispatch(engine) else 'idle'
        except Exception:
            engine.info['partner_dispatch']='retry'
        time.sleep(120)
