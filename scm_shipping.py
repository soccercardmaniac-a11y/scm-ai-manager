"""One verified buyer, one physical parcel. Never book a carrier or collect money on a read."""
import hmac
import json
import os
import re
import secrets
import time

import scm_desk
import scm_parcel_photos as parcel_photos
import scm_direct
import scm_identity as auth
import scm_partner_stack as stack
import scm_shipping_orders as feed
import scm_stack_ship as postage
from scm_evidence import canonical_id
from scm_identity import Stop, require
from scm_winpay import provider_id

SCHEMA = parcel_photos.SCHEMA + """;

CREATE TABLE IF NOT EXISTS scma_pack(
 id TEXT PRIMARY KEY,actor TEXT NOT NULL,customer TEXT NOT NULL,selection TEXT NOT NULL,
 anchor TEXT NOT NULL,signature TEXT NOT NULL,started INTEGER NOT NULL,expires INTEGER NOT NULL,
 carrier TEXT,tracking TEXT UNIQUE,sent INTEGER);
CREATE INDEX IF NOT EXISTS scma_pack_by_customer ON scma_pack(customer,expires);
CREATE TABLE IF NOT EXISTS scma_pack_item(
 pack TEXT NOT NULL REFERENCES scma_pack(id) ON DELETE CASCADE,
 item TEXT NOT NULL,PRIMARY KEY(pack,item));
CREATE INDEX IF NOT EXISTS scma_pack_lookup ON scma_pack_item(item);
CREATE TABLE IF NOT EXISTS scma_stack_bundle(
 seller TEXT NOT NULL,oid TEXT NOT NULL,origin TEXT NOT NULL,
 pack TEXT NOT NULL REFERENCES scma_pack(id),PRIMARY KEY(seller,oid,origin),
 FOREIGN KEY(seller,oid,origin) REFERENCES scma_partner_stack(seller,oid,origin));
CREATE TABLE IF NOT EXISTS scma_pack_event(
 pack TEXT NOT NULL,actor TEXT NOT NULL,action TEXT NOT NULL,at INTEGER NOT NULL)
"""
LEASE=900
_ID=re.compile('(?:o[1-9][0-9]{0,18}|s[0-9a-f]{32})')


def _staff(engine,cid):
    """Bind the exact signed shop account AND its current Sapo login email, never bid contacts."""
    if not auth.shipping_member(cid):return False
    api=engine.provider
    try:
        with api.client() as c:
            user=api.read(c,'customers/'+cid+'.json')['customer']
        return (canonical_id(user.get('id'))==cid
                and user.get('state') not in ('disabled','declined','invited')
                and user.get('enabled') is not False
                and str(user.get('email') or '').strip().casefold()==os.environ['SCM_SHIPPING_EMAIL'].strip().casefold())
    except Exception:
        raise Stop('orders_unavailable',503) from None


def locked(tx,item,now):
    return tx.one("""SELECT p.id FROM scma_pack p JOIN scma_pack_item l ON p.id=l.pack
            WHERE l.item=? AND p.sent IS NULL""",item)


def bundled(tx,r):
    return tx.one("""SELECT p.id,p.carrier,p.tracking FROM scma_stack_bundle b
        JOIN scma_pack p ON p.id=b.pack WHERE b.seller=? AND b.oid=? AND b.origin=?
        AND p.customer=? AND p.sent IS NOT NULL""",r['seller'],r['oid'],r['origin'],r['customer'])


def _rows(tx,cid=None):
    return tx.rows("""SELECT k.*,l.shipment,s.state AS stage,s.n,s.tracking,s.started,
                    p.tracking AS bundled
         FROM scma_partner_stack k
         LEFT JOIN scma_ship_line l ON l.seller=k.seller AND l.oid=k.oid
                    AND l.origin=k.origin AND l.active=1
         LEFT JOIN scma_shipment s ON s.id=l.shipment AND s.customer=k.customer
         LEFT JOIN scma_stack_bundle b ON b.seller=k.seller AND b.oid=k.oid AND b.origin=k.origin
         LEFT JOIN scma_pack p ON p.id=b.pack AND p.customer=k.customer
         WHERE k.state<>'sent' """+('AND k.customer=? ' if cid else '')+
         'ORDER BY k.customer,k.created,k.oid,k.seller,k.origin',*([cid] if cid else []))


def _num(o):
    text=str(o.get('name') or o.get('order_number') or '').lstrip('#')
    return '#'+(text if re.fullmatch('[a-zA-Z_-]{0,8}[0-9]{1,22}',text) else str(o['id']))


def _local(tx,remote,pictures=None):
    # One paid shipping request may cover several Sapo receipts and auction wins.
    result={}
    known=set()
    labels={r['customer_id']:r['_label'] for r in remote if r.get('_label')}
    numbers={str(o['id']):_num(o) for o in remote}
    for r in _rows(tx):
        oid=provider_id(r['oid'])
        known.add(oid)
        key='s'+r['shipment'] if r['shipment'] else 'k'+r['token']
        if not r['valid']:state='review'
        elif r['stage']=='sent' or r['bundled']:state='sent'
        elif r['state']=='collected':state='collected'
        elif r['state']=='requested':state='pickup'
        elif r['shipment'] and r['stage'] not in ('paid','accepted'):
            state='unpaid' if r['stage'] in ('ready','preparing','pending') else 'review'
        elif not stack.ready(tx,r):state='waiting'
        elif r['shipment']:state='ready'
        else:state='held'
        number=numbers.get(oid,r['number'])
        row=result.setdefault(key,dict(id=key,customer=r['customer'],label=labels.get(r['customer'],''),
            number=number,orders=[],created=r['started'] or r['created'],kind='stack',state=state,
            lines=[],tracking=r['tracking'] or r['bundled'] or '',_count=0,_n=r['n']))
        if r['customer']!=row['customer']:raise Stop('review')
        if state!=row['state']:
            row['state']='waiting' if {state,row['state']}=={'waiting','ready'} else 'review'
        if number not in row['orders']:row['orders'].append(number)
        lines=json.loads(r['lines'])
        if pictures is not None:pictures.add(r,lines)
        row['lines'].extend(lines)
        row['_count']+=1
    for row in result.values():
        count,n=row.pop('_count'),row.pop('_n')
        if n and count!=n:row['state']='review'
    return result,known


def preflight(engine):
    """Verify the configured principal and first read without reserving or saving a parcel."""
    try:
        cid=os.getenv('SCM_SHIPPING_MEMBER','').strip()
        if not cid:return
        if not _staff(engine,cid):
            engine.info['shipping_desk']='check_account'
            return
        counts_by_source={}
        remote,_=feed.recent(engine,diagnostics=counts_by_source)
        with engine.db.tx() as tx:
            now=engine.db.now()
            local,known=_local(tx,remote)
            queue=[feed.summary(tx,o,now) for o in remote if str(o['id']) not in known]
        from collections import Counter
        counts=Counter(r['state'] for r in queue+list(local.values()) if r)
        # Prove that a ready entry can go through the fresh single-order read.
        # No label output, customer identifiers, reservations, or writes.
        check='empty'
        for r in [i for i in queue if i and i['state']=='ready'][:2]:
            try:
                order=_read(engine,r['id'][1:])
                with engine.db.tx() as tx:feed.verify(tx,order,engine.db.now())
                check='passed'
                break
            except Stop as e:check=e.reason
            except Exception:check='read_error'
        print('SCM SHIP CHECK',counts_by_source,len(remote),dict(counts),check,flush=True)
        engine.info['shipping_desk']='ready'
    except Exception:
        engine.info['shipping_desk']='check_source'


def reconcile(engine):
    """A timed-out draft may already have been booked on Sapo. Fail closed on read errors."""
    db=engine.db
    parcel_photos.expire(db)
    with db.tx() as tx:
        due=tx.rows("""SELECT id,anchor,expires,actor FROM scma_pack
            WHERE sent IS NULL AND expires<=? ORDER BY expires LIMIT 5""",db.now())
    for plan in due:
        anchor=plan['anchor']
        if anchor:
            try:order=_read(engine,anchor)
            except Exception:continue
            booked=bool(order.get('fulfillments')) or order.get('fulfillment_status','missing') not in feed._OPEN
        else:booked=False
        with db.tx() as tx:
            now=db.now()
            condition=' WHERE id=? AND sent IS NULL AND expires=? AND expires<=?'
            args=(plan['id'],plan['expires'],now)
            if booked:
                changed=tx.do('UPDATE scma_pack SET expires=?'+condition,now+2*86400,*args)
            else:
                changed=tx.do('DELETE FROM scma_pack'+condition,*args)
            if changed.rowcount:_event(tx,plan['id'],plan['actor'],'pendingBooking' if booked else 'expired',now)


def _queue(engine,actor,page):
    db=engine.db
    require(type(page) is int and 1<=page<=10000,'invalid')
    limited=False
    try:remote,more=feed.recent(engine,page)
    except Stop:
        if page!=1:raise
        remote,more,limited=[],False,True
    with feed.pictures(engine.provider,remote) as pictures, db.tx() as tx:
        now=db.now()
        stack._mirror(tx,actor,'scm')
        result,known=_local(tx,remote,pictures if page==1 else None)
        if page!=1:result={}
        current={}
        for p in tx.rows("SELECT actor,selection FROM scma_pack WHERE sent IS NULL AND expires>?",now):
            for key in json.loads(p['selection']):current[key]=p['actor']
        for order in remote:
            if str(order['id']) in known:continue
            row=feed.summary(tx,order,now)
            if row:
                if row['id'] in current and row['state']=='sent' and row['tracking']:
                    row['state']='ready'
                result[row['id']]=row
                pictures.add(row)
        for row in result.values():
            if current.get(row['id'],actor)!=actor and row['state']=='ready':row['state']='waiting'
        pictures.prepare(tx)
        parcel_photos.attach_sent(tx,result.values(),now)
        return dict(now=now,page=page,rows=list(result.values()),more=more,limited=limited)


def _event(tx,pack,actor,op,now):
    tx.do('INSERT INTO scma_pack_event VALUES(?,?,?,?)',pack,actor,op,now)


def _find(tx,actor,selection,now):
    return tx.one("""SELECT * FROM scma_pack WHERE actor=? AND selection=? AND sent IS NULL
                     AND expires>?""",actor,selection,now)


def _paid(tx,ids):
    rows=[]
    for key in ids:
        if not key.startswith('s'):continue
        q=postage._get(tx,key[1:])
        require(q and q['state'] in ('paid','accepted'),'changed')
        items=postage._rows(tx,q['id'])
        require(items and len(items)==q['n'] and all(
            r['customer']==q['customer'] and q['seller'] in ('scm',r['seller']) and r['valid']
            and r['state']=='kept' and stack.ready(tx,r) for r in items),'ship_waiting')
        rows.append((q,items))
    return rows


def _extras(tx,cid):
    return [r for r in _rows(tx,cid) if r['valid'] and not r['shipment'] and not r['bundled']
            and r['state']=='kept' and stack.ready(tx,r)]


def _sync_stock(engine,cid):
    """Discover still-open retail stack, including older pages. Always check actual customer ID."""
    db=engine.db
    api=engine.provider
    found=set()
    with api.client() as c:
        for page in range(1,51):
            # Same endpoint as SCM's buyer Stack. Some Sapo Web accounts return
            # an empty success for status=any + fulfillment_status=unfulfilled.
            orders=api.read(c,'orders.json',customer_id=cid,limit=100,page=page)['orders']
            require(type(orders) is list and len(orders)<=100,'incomplete_stack')
            batch={canonical_id(o.get('id')) for o in orders}
            require(not orders or batch-found,'incomplete_stack')
            found.update(batch)
            from scm_partner_orders import _delivery
            with db.tx() as tx:
                missing=[canonical_id(o.get('id')) for o in orders if stack.buyer(o)==cid
                   and canonical_id(o.get('id')) and o.get('financial_status')=='paid'
                   and not o.get('cancelled_on') and not o.get('closed_on') and not o.get('refunds')
                   and o.get('fulfillment_status') in feed._OPEN and _delivery(o)=='stack'
                   and stack._missing(tx,o)]
            for oid in missing:stack._discover(engine,cid,oid)
            if len(orders)<100:break
        else:raise Stop('incomplete_stack')


def _signature(secret,data):
    raw=json.dumps(data,sort_keys=True,separators=(',',':'),ensure_ascii=False)
    return hmac.digest(secret.encode(),b'scm-ship-bundle-v1:'+raw.encode(),'sha256').hex()


def _read(engine,oid):
    return scm_direct._read(engine,oid)


def _booking(orders,plan,tracking):
    """Only an existing reservation can finish after Sapo has booked the anchor.
    Do not treat another booking or a partial shipment as proof of dispatch.
    """
    carrier_code=''
    for oid,o in list(orders.items()):
        if not o.get('fulfillments') and o.get('fulfillment_status') in feed._OPEN:continue
        code=feed._tracking(o)
        require(plan and plan['anchor']==oid and code and (not tracking or code.upper()==tracking),
                'wrong_tracking')
        f=o['fulfillments'][0]
        require(f.get('status') in ('pending','open','success','in_transit','fulfilled')
                and o.get('fulfillment_status') in (*feed._OPEN,'fulfilled')
                and not o.get('cancelled_on') and not o.get('refunds'),'review')
        def parts(lines):
            return sorted((str(i.get('variant_id')),i['quantity']) for i in lines)
        if f.get('line_items'):require(parts(f['line_items'])==parts(o['line_items']),'review')
        else:require(o.get('fulfillment_status')=='fulfilled','review')
        carrier_code=code.upper()
        # Validate the original order again and compare its sealed contents below.
        # This is a local projection only. Sapo orders are never edited here.
        lines=[dict(i,fulfillment_status=None,fulfilled_quantity=0,fulfillable_quantity=i['quantity'])
               for i in o['line_items']]
        orders[oid]=dict(o,line_items=lines,fulfillments=[],fulfillment_status=None,closed_on=None)
    return carrier_code


def _manifest(tx,actor,ids,orders,fees,now,previous=None,pictures=None):
    qset=_paid(tx,ids)
    immediate=[key[1:] for key in ids if key.startswith('o')]
    rows=[feed.verify(tx,orders[oid],now) for oid in immediate]
    buyers={r['customer'] for r in rows}|{q['customer'] for q,_ in qset}
    require(len(buyers)==1,'different_customer')
    cid=next(iter(buyers))
    recipients=[r['recipient'] for r in rows]
    lines=[line for r in rows for line in r['lines']]
    if pictures is not None:
        for row in rows:pictures.add(row)
    items=list(ids)
    picked=[]
    for q,held in qset:
        pay=postage._evidence(q,q['oid'],*fees[q['id']],now)
        require(pay['state']=='paid' and all(pay[k]==q[k] for k in ('receipt','ref','paid_at')),'review')
        recipients.append({k:q[k] for k in ('name','phone','address')})
        picked.extend(held)
    def comparable(r):
        return tuple(' '.join(r[k].casefold().split()) for k in ('name','phone','address'))
    require(len(set(map(comparable,recipients)))==1,'different_address')
    extra=_extras(tx,cid) if immediate else []
    if previous:
        # Preserve the exact picked items when a new purchase comes in during packing.
        extra=[r for r in extra if 'k'+r['token'] in previous]
    all_stack=picked+extra
    require(all(provider_id(r['oid']) in orders for r in all_stack),'changed')
    require(all(not tx.one('SELECT 1 FROM scma_direct WHERE oid=?',provider_id(r['oid']))
                for r in all_stack),'changed')
    postage._verify(tx,all_stack,orders,now)
    for r in all_stack:
        items.append('k'+r['token'])
        stored=json.loads(r['lines'])
        if pictures is not None:pictures.add(r,stored)
        lines.extend(stored)
    # A Sapo source may be split into several lots. Never create a shipping
    # label against a partially selected receipt, or mark other Stack as sent.
    sources=list(dict.fromkeys(immediate+[provider_id(r['oid']) for r in all_stack]))
    require(set(sources)==set(orders) and len(items)==len(set(items)),'changed')
    anchor=immediate[0] if immediate else next((oid for oid in sources
        if sum(line['quantity'] for r in picked if provider_id(r['oid'])==oid
               for line in json.loads(r['lines']))==sum(line['quantity'] for line in orders[oid]['line_items'])),None)
    # No complete physical receipt: keep the packing slip, allow recording an
    # external tracking number but never deep-link to an unrelated/full order.
    evidence=[]
    for oid in sources:
        o=orders[oid]
        proof=[o.get(k) for k in ('id','total_price','total_discounts','shipping_lines','currency','paid_on')]
        proof.append([[l.get(k) for k in ('id','variant_id','product_id','sku','quantity','price')]
                      for l in o['line_items']])
        evidence.append(proof)
    data=[actor,cid,sorted(items),recipients,lines,evidence,anchor]
    additional=[_num(orders[provider_id(r['oid'])]) for r in extra]
    result=dict(recipient=recipients[0],lines=lines,orders=[_num(orders[k]) for k in sources],
          anchor=_num(orders[anchor]) if anchor else '',
          sapoUrl=auth.ADMIN+'orders/'+anchor+'#scm-ship-spx' if anchor else '',
          extraCount=sum(l['quantity'] for r in extra for l in json.loads(r['lines'])),
          includedStack=list(dict.fromkeys(additional)))
    return cid,items,anchor or '',data,result,qset,extra


def _collect(tx,actor,pack,qset,extra,now,carrier,tracking):
    for q,held in qset:
        key=q['id']
        for r in held:
            stack.collect(tx,r,now,shipment=key)
        require(tx.do("""UPDATE scma_shipment SET state='sent',sent_at=?,carrier=?,tracking=?,
                name='',phone='',address='' WHERE id=? AND state IN ('paid','accepted')""",
                now,carrier,tracking,key).rowcount==1,'changed')
        postage._event(tx,key,actor,'sendShip',now)
    for r in extra:
        stack.collect(tx,r,now)
        tx.do('INSERT INTO scma_stack_bundle VALUES(?,?,?,?)',r['seller'],r['oid'],r['origin'],pack)
    for r in extra+[r for q,held in qset for r in held]:
        require(tx.do("""UPDATE scma_partner_stack SET state='collected',token=?
            WHERE token=? AND state='kept' AND valid=1""",secrets.token_hex(16),r['token']).rowcount==1,'changed')
        tx.do('INSERT INTO scma_stack_event VALUES(?,?,?,?,?,?)',
              r['seller'],r['oid'],r['origin'],'sendBundle',actor,now)


def _pack(secret,engine,actor,data):
    db=engine.db
    ids=data.get('ids')
    require(type(ids) is list and 1<=len(ids)<=40 and all(
            type(i) is str and _ID.fullmatch(i) for i in ids) and len(set(ids))==len(ids),'invalid')
    ids=sorted(ids)
    selection=json.dumps(ids,separators=(',',':'))
    op=data['op']
    allowed={'proof','op','ids'}
    carrier=tracking=None
    binding=data.get('binding')
    if op!='preview':
        allowed.update(('confirm','binding'))
        require(data.get('confirm')==op and type(binding) is str and re.fullmatch('[a-f0-9]{32}',binding),'invalid')
    if op=='send':
        allowed.update(('carrier','tracking'))
        carrier=postage._clean(data.get('carrier'),2,60,'ship_tracking')
        tracking=postage._clean(data.get('tracking'),4,50,'ship_tracking').upper()
        require(re.fullmatch('[0-9A-Z][0-9A-Z-]{3,49}',tracking),'ship_tracking')
    require(set(data)<=allowed,'invalid')
    with db.tx() as tx:
        now=db.now()
        if op=='send':
            old=tx.one('SELECT * FROM scma_pack WHERE id=? AND sent IS NOT NULL',binding)
            if old:
                require(old['actor']==actor and old['selection']==selection and old['tracking']==tracking
                        and old['carrier']==carrier,'duplicate')
                return dict(saved=True,tracking=tracking)
        plan=_find(tx,actor,selection,now)
        if op!='preview':require(plan and plan['id']==binding,'expired')
        if op=='release':
            anchor=plan['anchor']
        else:
            stack._mirror(tx,actor,'scm')
            paid=_paid(tx,ids)
    if op=='release':
        if anchor:
            o=_read(engine,anchor)
            require(not o.get('fulfillments') and o.get('fulfillment_status') in feed._OPEN,'wrong_tracking')
        with db.tx() as tx:
            require(tx.do('DELETE FROM scma_pack WHERE id=? AND actor=? AND sent IS NULL',
                          binding,actor).rowcount==1,'changed')
            _event(tx,binding,actor,op,db.now())
        return dict(saved=True)
    immediate=[k[1:] for k in ids if k.startswith('o')]
    orders={oid:_read(engine,oid) for oid in immediate}
    customers={stack.buyer(o) for o in orders.values()}|{q['customer'] for q,_ in paid}
    require(None not in customers and len(customers)==1,'different_customer')
    customer=next(iter(customers))
    if immediate and not plan:
        # Never grant a shipping user a customer lookup through an arbitrary order.
        with db.tx() as tx:
            for o in orders.values():feed.verify(tx,o,db.now())
        try:_sync_stock(engine,customer)
        except Exception:raise Stop('incomplete_stack') from None
    with db.tx() as tx:
        extras=_extras(tx,customer) if immediate else []
        previous=None
        if plan:
            previous={r['item'] for r in tx.rows('SELECT item FROM scma_pack_item WHERE pack=?',plan['id'])}
            extras=[r for r in extras if 'k'+r['token'] in previous]
    held=extras+[r for _,items in paid for r in items]
    for oid in dict.fromkeys(provider_id(r['oid']) for r in held):
        require(canonical_id(oid)==oid and oid not in immediate,'changed')
        orders[oid]=_read(engine,oid)
    fees={}
    if paid:
        with engine.provider.client() as client:
            for q,_ in paid:fees[q['id']]=postage._read_fee(engine.provider,client,q['oid'])
    code=_booking(orders,plan,tracking)
    with feed.pictures(engine.provider,orders.values(),enabled=op=='preview') as pictures, db.tx() as tx:
        now=db.now()
        require(plan==_find(tx,actor,selection,now),'changed')
        cid,items,anchor,proof,out,qset,extra=_manifest(tx,actor,ids,orders,fees,now,previous,pictures)
        require(cid==customer,'changed')
        signature=_signature(secret,proof)
        if plan:
            require(plan['signature']==signature and plan['customer']==cid,'changed')
            key=plan['id']
        else:
            require(op=='preview','expired')
            require(not any(locked(tx,i,now) for i in items),'ship_busy')
            key=secrets.token_hex(16)
            tx.do("""INSERT INTO scma_pack(id,actor,customer,selection,anchor,signature,started,expires)
                     VALUES(?,?,?,?,?,?,?,?)""",key,actor,cid,selection,anchor,signature,now,now+LEASE)
            for i in items:tx.do('INSERT INTO scma_pack_item VALUES(?,?)',key,i)
        _event(tx,key,actor,op,now)
        if op=='preview':
            expires=plan['expires'] if plan else now+LEASE
            if code:
                expires=max(expires,now+2*86400)
                tx.do('UPDATE scma_pack SET expires=? WHERE id=?',expires,key)
                out.update(tracking=code,sapoUrl='')
            pictures.prepare(tx)
            rev=parcel_photos.revision(tx,key)
            if rev:out['parcelPhoto']=rev
            return dict(out,binding=key,remaining=expires-now,expires=expires)
        require(not tx.one("""SELECT 1 FROM scma_pack WHERE tracking=? UNION ALL
             SELECT 1 FROM scma_outbound WHERE upper(tracking)=? UNION ALL
             SELECT 1 FROM scma_shipment WHERE upper(tracking)=? UNION ALL
             SELECT 1 FROM scma_direct WHERE upper(tracking)=? LIMIT 1""",*[tracking]*4),'duplicate')
        for oid in immediate:tx.do('INSERT INTO scma_outbound VALUES(?,?,?,?)',oid,actor,now,tracking)
        tx.do('DELETE FROM scma_pack_item WHERE pack=?',key)
        _collect(tx,actor,key,qset,extra,now,carrier,tracking)
        require(tx.do('UPDATE scma_pack SET tracking=?,carrier=?,sent=? WHERE id=? AND sent IS NULL',
                      tracking,carrier,now,key).rowcount==1,'changed')
    return dict(saved=True,tracking=tracking)


def handle(secret,engine,info,data):
    require(type(data) is dict and data.get('op') in ('queue','preview','send','release','parcelPhoto','saveParcelPhoto'),'invalid',400)
    require(type(data.get('proof')) is dict,'session',401)
    actor=auth.verify(data['proof'],secret,time.time(),info)
    owner=auth.is_manager(secret,actor)
    require(owner or auth.shipping_member(actor),'forbidden',403)
    auth.throttle('shipping:'+actor,40)
    require(engine.ready() and engine.db.bid_mode and engine.provider and scm_desk.ready(engine),'offline',503)
    require(owner or _staff(engine,actor),'forbidden',403)
    if data['op'] in ('parcelPhoto','saveParcelPhoto'):
        return parcel_photos.handle(engine.db,actor,data)
    reconcile(engine)
    if data['op']=='queue':
        require(set(data)<={'op','page','proof'},'invalid')
        return _queue(engine,actor,data.get('page',1))
    return _pack(secret,engine,actor,data)
