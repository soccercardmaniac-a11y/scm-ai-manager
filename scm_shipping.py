"""One verified buyer, one physical parcel. Never book a carrier or collect money on a read."""
import hmac
import json
import os
import re
import secrets
import time

import scm_access
import scm_desk
import scm_parcel_photos as parcel_photos
import scm_direct
import scm_identity as auth
import scm_partner_stack as stack
import scm_shipping_orders as feed
import scm_spx_direct as direct_spx
import scm_sapo_ship_sync as sapo_sync
import scm_stack_ship as postage
from scm_evidence import canonical_id, vnd
from scm_identity import Stop, require
from scm_winpay import provider_id

SCHEMA = parcel_photos.SCHEMA + """;

CREATE TABLE IF NOT EXISTS scma_pack(
 id TEXT PRIMARY KEY,actor TEXT NOT NULL,customer TEXT NOT NULL,selection TEXT NOT NULL,
 anchor TEXT NOT NULL,signature TEXT NOT NULL,started INTEGER NOT NULL,expires INTEGER NOT NULL,
 carrier TEXT,tracking TEXT UNIQUE,sent INTEGER);
CREATE INDEX IF NOT EXISTS scma_pack_by_customer ON scma_pack(customer,expires);
CREATE TABLE IF NOT EXISTS scma_spx_lock(
 pack TEXT PRIMARY KEY REFERENCES scma_pack(id) ON DELETE CASCADE,created BIGINT NOT NULL);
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
""" + ";" + direct_spx.SCHEMA + ";" + sapo_sync.SCHEMA
LEASE=900
_ID=re.compile('(?:[oh][1-9][0-9]{0,18}|s[0-9a-f]{32})')


def _staff(engine,cid):
    """Bind the exact signed shop account AND its current Sapo login email, never bid contacts."""
    expected=scm_access.shipping_email(engine,cid)
    if not expected:return False
    api=engine.provider
    try:
        with api.client() as c:
            user=api.read(c,'customers/'+cid+'.json')['customer']
        return (canonical_id(user.get('id'))==cid
                and str(user.get('state') or '').strip().lower() in ('','enabled')
                and user.get('enabled') is not False
                and str(user.get('email') or '').strip().casefold()==expected.strip().casefold())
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
                    p.tracking AS bundled,COALESCE(s.carrier,p.carrier) AS carrier
         FROM scma_partner_stack k
         LEFT JOIN scma_ship_line l ON l.seller=k.seller AND l.oid=k.oid
                    AND l.origin=k.origin AND l.active=1
         LEFT JOIN scma_shipment s ON s.id=l.shipment AND s.customer=k.customer AND s.seller IN ('scm',k.seller)
         LEFT JOIN scma_stack_bundle b ON b.seller=k.seller AND b.oid=k.oid AND b.origin=k.origin
         LEFT JOIN scma_pack p ON p.id=b.pack AND p.customer=k.customer AND p.sent IS NOT NULL
         WHERE k.state<>'sent' """+('AND k.customer=? ' if cid else '')+
         'ORDER BY k.customer,k.created,k.oid,k.seller,k.origin',*([cid] if cid else []))


def _num(o):
    text=str(o.get('name') or o.get('order_number') or '').lstrip('#')
    return '#'+(text if re.fullmatch('[a-zA-Z_-]{0,8}[0-9]{1,22}',text) else str(o['id']))


def _paid_source(tx,r):
    # Intake alone cannot clear a disputed partner payment.
    return r['seller']=='scm' or bool(tx.one("""SELECT 1 FROM scma_revenue
             WHERE cid=? AND oid=? AND payment='paid' AND binding IS NOT NULL""",r['seller'],r['oid']))


def _unavailable(order):
    return (order.get('fulfillments') or order.get('fulfillment_status','missing') not in feed._OPEN
            or order.get('financial_status')!='paid' or order.get('refunds')
            or order.get('cancelled_on') or order.get('closed_on'))


def _local(tx,remote,pictures=None,anchors=()):
    # One paid shipping request may cover several Sapo receipts and auction wins.
    result={}
    known=set()
    labels={r['customer_id']:r['_label'] for r in remote if r.get('_label')}
    by_order={str(o['id']):o for o in remote}
    for r in _rows(tx):
        oid=provider_id(r['oid'])
        known.add(oid)
        key='s'+r['shipment'] if r['shipment'] else 'k'+r['token']
        source=by_order.get(oid)
        same=source and source['customer_id']==r['customer']
        tracking=r['tracking'] or r['bundled'] or ''
        carrier=r['carrier'] or ''
        if not tracking and same:
            tracking,carrier=source.get('_tracking',''),source.get('_carrier','')
        if r['stage']=='sent' or r['bundled']:state='sent'
        elif not r['valid'] or (source and not same):state='review'
        elif same and oid not in anchors and source.get('fulfillment_status')=='fulfilled':state='sent'
        elif same and oid not in anchors and _unavailable(source):state='review'
        elif r['state']=='collected':state='collected'
        elif not _paid_source(tx,r):state='review'
        elif r['state']=='requested':state='pickup'
        elif r['shipment'] and r['stage'] not in ('paid','accepted'):
            state='unpaid' if r['stage'] in ('ready','preparing','pending') else 'review'
        elif not stack.ready(tx,r):state='waiting'
        elif r['shipment']:state='ready'
        else:state='held'
        number=_num(source) if same else r['number']
        row=result.setdefault(key,dict(id=key,customer=r['customer'],label=labels.get(r['customer'],''),
            number=number,orders=[],created=r['started'] or r['created'],kind='stack',state=state,
            lines=[],tracking=tracking,carrier=carrier,_count=0,_n=r['n']))
        row['paid']=bool(row.get('paid',True) and same and source.get('financial_status')=='paid')
        if r['shipment'] and r['stage'] not in ('paid','accepted','sent'):row['paid']=False
        if state=='held':row['stackId']='h'+oid
        if tracking and row['tracking']!=tracking:
            if row['tracking']:row['state']='review'
            else:row.update(tracking=tracking,carrier=carrier)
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
        if row['state']=='review':
            row['reviewReason']='stack_fee' if n and count==n and not row['paid'] else 'warehouse'
    return result,known


def preflight(engine):
    """Verify the configured principal and first read without reserving or saving a parcel."""
    try:
        cid=os.getenv('SCM_SHIPPING_MEMBER','').strip()
        if not cid:return
        if not _staff(engine,cid):
            engine.info['shipping_desk']='check_account'
            return
        _owner_checkout_repair(engine)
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
        reasons=Counter(r.get('reviewReason','other') for r in queue+list(local.values()) if r and r['state']=='review')
        print('SCM SHIP REASONS',dict(reasons),flush=True)
        print('SCM SHIP CHECK',counts_by_source,len(remote),dict(counts),check,flush=True)
        engine.info['shipping_desk']='ready'
        try:_retail_readiness(engine,remote)
        except Exception:pass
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
            if booked or _spx_pending(tx,plan['id']):
                booked=True
                changed=tx.do('UPDATE scma_pack SET expires=?'+condition,now+2*86400,*args)
            else:
                changed=tx.do('DELETE FROM scma_pack'+condition,*args)
            if changed.rowcount:_event(tx,plan['id'],plan['actor'],'pendingBooking' if booked else 'expired',now)


def recover_sapo(engine):
    """Poll a single approved, unresolved attempt if the staff tab was closed.

    This worker can only observe an existing Sapo label. The confirmation,
    operator's access and signed parcel are checked again before any copy.
    Slow or missing replies never cause a second carrier request.
    """
    secret=os.getenv('SAPO_API_SECRET')
    if not secret:return
    db=engine.db
    with db.tx() as tx:
        now=db.now()
        row=tx.one("""SELECT * FROM (SELECT p.id,p.actor,p.anchor,p.selection,x.created,
                  COALESCE((SELECT MAX(at) FROM scma_pack_event WHERE pack=p.id
                            AND action='sapo_probe'),x.created) AS probe
             FROM scma_spx_lock x JOIN scma_pack p ON p.id=x.pack
             WHERE p.sent IS NULL AND p.expires>? AND x.created BETWEEN ? AND ?
               AND EXISTS(SELECT 1 FROM scma_pack_event WHERE pack=p.id
                     AND action='spx_sync_approved' AND actor=p.actor AND at=x.created)
               AND NOT EXISTS(SELECT 1 FROM scma_spx_direct WHERE pack=p.id)
               AND NOT EXISTS(SELECT 1 FROM scma_sapo_ship_sync WHERE pack=p.id)) AS waiting
             WHERE probe<=? - CASE WHEN created>? THEN 20 ELSE 600 END
             ORDER BY probe LIMIT 1""",now,now-86400,now-20,now,now-240)
        if not row:return
        _event(tx,row['id'],row['actor'],'sapo_probe',now)
    try:
        if not feed._tracking(_read(engine,row['anchor'])):return
        actor=row['actor']
        if not auth.is_manager(secret,actor) and not _staff(engine,actor):return
        _pack(secret,engine,actor,dict(op='preview',ids=json.loads(row['selection'])),
              verified={},recovery=(row['id'],row['created']))
    except Exception:
        # Leave the booking lock intact even if Sapo or the approved account
        # becomes unavailable. Staff can inspect the reserved parcel later.
        return


def _attach_sapo(tx,rows,actor,owner):
    cache={}
    for row in rows:
        if not row.get('tracking') or row.get('direct'):continue
        pair=(row['customer'],row['tracking'].upper())
        if pair not in cache:
            p=tx.one("""SELECT p.id FROM scma_pack p
                 JOIN scma_sapo_ship_sync s ON p.id=s.pack AND s.oid=p.anchor
                 WHERE p.customer=? AND s.tracking=? AND (p.actor=? OR ?=1 OR p.sent IS NOT NULL)
                 AND NOT EXISTS(SELECT 1 FROM scma_spx_direct WHERE pack=p.id)""",*pair,actor,int(owner))
            cache[pair]=dict(binding=p['id'],sync=sapo_sync.status(tx,p['id'])) if p else None
        if cache[pair]:row.update(cache[pair])


def _queue(engine,actor,page,*,owner=False):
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
        current={}
        anchors=set()
        direct_keys={row['pack'] for row in tx.rows('SELECT d.pack FROM scma_spx_direct d JOIN scma_pack p ON d.pack=p.id WHERE p.sent IS NULL')}
        bundling=set()
        for p in tx.rows("""SELECT p.id,p.actor,p.customer,p.selection,p.anchor,l.item,x.created AS attempted
                FROM scma_pack p JOIN scma_pack_item l ON p.id=l.pack
                LEFT JOIN scma_spx_lock x ON x.pack=p.id WHERE p.sent IS NULL AND p.expires>?""",now):
            current[p['item']]=p
            if p['anchor']:anchors.add(p['anchor'])
            if p['item'].startswith(('o','h')):bundling.add(p['customer'])
        anchors.update(r['oid'] for r in tx.rows('''SELECT s.oid FROM scma_sapo_ship_sync s
                  JOIN scma_pack p ON p.id=s.pack WHERE p.sent IS NULL'''))
        result,known=_local(tx,remote,pictures if page==1 else None,anchors)
        if page!=1:result={}
        for order in remote:
            if str(order['id']) in known:continue
            row=feed.summary(tx,order,now)
            if row:
                if row['id'] in current and row['state'] in ('sent','review') and row['tracking']:
                    row['state']='ready'
                if row['state']=='held':
                    row['stackId']='h'+str(order['id'])
                result[row['id']]=row
                pictures.add(row)
        # A different packer's uncertain attempt can be reviewed only by
        # the owner. The reset endpoint repeats a fresh single-order check.
        clean={(o['customer_id'],str(o['id'])) for o in remote if not _unavailable(o)}
        offered=set()
        for row in result.values():
            reservation=current.get(row['id'])
            if not reservation and row['state']=='held' and row['customer'] in bundling:
                # Newly arrived items must not appear in a sealed reservation.
                row['state']='waiting'
            if reservation and reservation['actor']!=actor and row['state'] in ('ready','held'):
                row['state']='waiting'
                if (owner and reservation['id'] not in direct_keys and reservation['attempted'] is not None and now>=reservation['attempted']+900
                        and reservation['customer']==row['customer'] and reservation['id'] not in offered
                        and (row['customer'],reservation['anchor']) in clean):
                    ids=json.loads(reservation['selection'])
                    anchor=reservation['anchor']
                    if 'o'+anchor not in ids or row['id']=='o'+anchor:
                        row['spxRecovery']=dict(binding=reservation['id'],ids=ids,anchorId=anchor)
                        offered.add(reservation['id'])
            if row['state']=='held':
                # A fresh Sapo-only receipt becomes local custody on preview. Its
                # stable trigger lets the same operator reopen the exact draft.
                if reservation:
                    trigger=next((i for i in json.loads(reservation['selection']) if i.startswith('h')),None)
                    if trigger:row['stackId']=trigger
                row['canPack']=True
            else:row.pop('stackId',None)
            if row['tracking']:
                row['trackingUrl']=feed.tracking_url(row['tracking'],row.get('carrier'))
        pictures.prepare(tx)
        parcel_photos.attach_sent(tx,result.values(),now)
        direct_spx.attach_sent(tx,result.values())
        _attach_sapo(tx,result.values(),actor,owner)
        return dict(now=now,page=page,rows=list(result.values()),more=more,limited=limited,
                    **({'spxSetup':direct_spx.setup()} if owner else {}))


def _event(tx,pack,actor,op,now):
    tx.do('INSERT INTO scma_pack_event VALUES(?,?,?,?)',pack,actor,op,now)


def _spx_pending(tx,key):
    return tx.one('SELECT created FROM scma_spx_lock WHERE pack=?',key)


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
            and r['state']=='kept' and stack.ready(tx,r) and _paid_source(tx,r) for r in items),'ship_waiting')
        rows.append((q,items))
    return rows


def _extras(tx,cid):
    return [r for r in _rows(tx,cid) if r['valid'] and not r['shipment'] and not r['bundled']
            and r['state']=='kept' and stack.ready(tx,r) and _paid_source(tx,r)]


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
                   and o.get('fulfillment_status') in feed._OPEN and not o.get('fulfillments') and _delivery(o)=='stack'
                   and stack._missing(tx,o)]
            for oid in missing:stack._discover(engine,cid,oid)
            if len(orders)<100:break
        else:raise Stop('incomplete_stack')


def _signature(secret,data):
    raw=json.dumps(data,sort_keys=True,separators=(',',':'),ensure_ascii=False)
    return hmac.digest(secret.encode(),b'scm-ship-bundle-v1:'+raw.encode(),'sha256').hex()


def _read(engine,oid):
    return scm_direct._read(engine,oid)


def _booking(orders,plan,tracking,external=None,linked=None):
    """Only an existing reservation can finish after Sapo has booked the anchor.
    Do not treat another booking or a partial shipment as proof of dispatch.
    """
    carrier_code=''
    if external:
        carrier_code=external['tracking'] or ''
        require(not tracking or (carrier_code and carrier_code==tracking),'wrong_tracking')
    if linked:
        # Once a carrier booking is bound, the source may never be replaced
        # by a stale client value or confused with a manually fulfilled sibling.
        require(plan and not external and set(orders)==set(linked),'changed')
        anchor=plan['anchor']
        carrier_code=linked[anchor]
        require(feed._tracking(orders[anchor]).upper()==carrier_code and
                feed.tracking_url(carrier_code,feed._carrier(orders[anchor])) and
                (not tracking or tracking==carrier_code),'wrong_tracking')
    for oid,o in list(orders.items()):
        if not o.get('fulfillments') and o.get('fulfillment_status') in feed._OPEN:continue
        code=feed._tracking(o)
        if external or (linked and oid!=plan['anchor']):
            require(code and carrier_code==code.upper() and feed.tracking_url(code,feed._carrier(o))
                    and o['fulfillments'][0].get('service') in (None,'manual')
                    and (not linked or linked[oid]==carrier_code),'wrong_tracking')
        else:
            require(plan and plan['anchor']==oid and code and (not tracking or code.upper()==tracking),
                    'wrong_tracking')
        f=o['fulfillments'][0]
        require(f.get('status') in ('pending','open','success','in_transit','fulfilled')
                and (f.get('order_id') is None or canonical_id(f['order_id'])==oid)
                and o.get('fulfillment_status') in (*feed._OPEN,'fulfilled')
                and not o.get('cancelled_on') and not o.get('refunds'),'review')
        def parts(lines):
            return sorted((str(i.get('variant_id')),i['quantity']) for i in lines)
        if f.get('line_items'):
            sent=f['line_items']
            if all(i.get('variant_id') for i in sent):
                require(parts(sent)==parts(o['line_items']),'review')
            else:
                def units(lines):
                    return sorted((canonical_id(i['id']),i['quantity']) for i in lines)
                require(all(canonical_id(i.get('id')) for i in sent+o['line_items']) and
                        units(sent)==units(o['line_items']),'review')
        else:require(o.get('fulfillment_status')=='fulfilled','review')
        carrier_code=code.upper()
        # Validate the original order again and compare its sealed contents below.
        # This is a local projection only. Sapo orders are never edited here.
        lines=[dict(i,fulfillment_status=None,fulfilled_quantity=0,fulfillable_quantity=i['quantity'])
               for i in o['line_items']]
        orders[oid]=dict(o,line_items=lines,fulfillments=[],fulfillment_status=None,closed_on=None)
    return carrier_code


_weight=direct_spx.weight


def _manifest(tx,actor,ids,orders,fees,now,previous=None,pictures=None,excluded=()):
    qset=_paid(tx,ids)
    immediate=[key[1:] for key in ids if key.startswith('o')]
    requested={key[1:] for key in ids if key.startswith('h')}
    rows=[feed.verify(tx,orders[oid],now) for oid in immediate]
    buyers={r['customer'] for r in rows}|{q['customer'] for q,_ in qset}
    buyers.update(stack.buyer(orders[oid]) for oid in requested)
    require(None not in buyers and len(buyers)==1,'different_customer')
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
    require(len(set(map(comparable,recipients)))<=1,'different_address')
    extra=_extras(tx,cid) if immediate or requested else []
    if previous:
        # Preserve the exact picked items when a new purchase comes in during packing.
        extra=[r for r in extra if 'k'+r['token'] in previous]
    elif excluded:
        extra=[r for r in extra if provider_id(r['oid']) not in excluded]
    require(requested.issubset({provider_id(r['oid']) for r in extra}),'changed')
    all_stack=picked+extra
    require(all(provider_id(r['oid']) in orders for r in all_stack),'changed')
    for oid in set(orders)-set(immediate):
        require(feed.verify_stack(tx,orders[oid],now)['customer']==cid,'different_customer')
    postage._verify(tx,all_stack,orders,now)
    counts={}
    for r in all_stack:
        items.append('k'+r['token'])
        stored=json.loads(r['lines'])
        oid=provider_id(r['oid'])
        counts[oid]=counts.get(oid,0)+sum(line['quantity'] for line in stored)
        if pictures is not None:pictures.add(r,stored)
        lines.extend(stored)
    # A Sapo source may be split into several lots. Never create a shipping
    # label against a partially selected receipt, or mark other Stack as sent.
    sources=list(dict.fromkeys(immediate+[provider_id(r['oid']) for r in all_stack]))
    require(set(sources)==set(orders) and len(items)==len(set(items)),'changed')
    complete=set(immediate)|{oid for oid,n in counts.items()
                    if n==sum(line['quantity'] for line in orders[oid]['line_items'])}
    anchor=next((oid for oid in sources if oid in complete),None)
    # Prefer an explicit delivery instruction. A standalone Keep Stack draft
    # can still be picked and photographed without a verified destination.
    stack_only=not recipients
    issue=''
    if stack_only:
        try:
            recipients=[scm_direct._recipient(orders[oid]) for oid in sources]
            require(len(set(map(comparable,recipients)))==1,'different_address')
        except Stop as exc:
            issue=exc.reason
            recipients=[]
            anchor=None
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
    # Never quote an entire Sapo receipt as the value of a partial parcel.
    shipping=sum(vnd(o['shipping_lines'][0]['price']) for o in orders.values())
    total=sum(vnd(o['total_price']) for o in orders.values())-shipping
    weights=[_weight(o) for o in orders.values()]
    whole=complete==set(sources)
    sapo_eligible=False
    if whole and anchor and recipients:
        try:sapo_eligible=comparable(scm_direct._recipient(orders[anchor]))==comparable(recipients[0])
        except Stop:pass
    result=dict(recipient=recipients[0] if recipients else None,lines=lines,orders=[_num(orders[k]) for k in sources],
          stackOnly=stack_only,addressIssue=issue,anchorId=anchor or '',sapoEligible=sapo_eligible,
          goodsValue=total if whole else None,shippingPaid=shipping+postage.FEE*len(qset),cod=0,
          weightGrams=sum(weights) if whole and all(weights) else None,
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


def _sapo_progress(engine,key,out):
    # The carrier label remains saved even if Sapo has not yet reflected
    # one of the manual postings or if its API becomes unavailable.
    try:out['sync']=sapo_sync.sync(engine,key)
    except Exception:
        with engine.db.tx() as tx:out['sync']=sapo_sync.status(tx,key)


def _sapo_link(tx,plan,orders,out,code,company,now,*,approve=None,recovery=None):
    key=plan['id']
    pending=_spx_pending(tx,key)
    auto=bool(pending and tx.one("""SELECT 1 FROM scma_pack_event
         WHERE pack=? AND actor=? AND action='spx_sync_approved' AND at=?""",
         key,plan['actor'],pending['created']))
    eligible=(out['sapoEligible'] and out['goodsValue'] and code and
              direct_spx.CODE.fullmatch(code) and feed.tracking_url(code,company))
    if recovery:
        require(auto and recovery==(key,pending['created']) and eligible,'changed')
    if approve:
        require(approve==(key,code) and eligible,'wrong_tracking')
    progress=sapo_sync.status(tx,key)
    if progress['total']:
        out['sync']=progress
        return False
    if not eligible:return False
    if not (auto or approve):
        out['canSyncSapo']=True
        return False
    direct_spx._unique(tx,code)
    if not pending:
        # A manually initiated, explicitly approved fallback needs the same
        # durable lock as an extension-created booking, even if later cancelled.
        tx.do('INSERT INTO scma_spx_lock(pack,created) VALUES(?,?)',key,now)
    out['sync']=sapo_sync.enqueue(tx,key,plan['customer'],orders,code,now,
                                  integrated_anchor=plan['anchor'])
    _event(tx,key,plan['actor'],'sapo_linked',now)
    return True


def _sync_sapo(secret,engine,actor,data):
    key,code=data.get('binding'),data.get('tracking')
    require(set(data)<={'proof','op','binding','tracking','confirm'} and
            data.get('confirm')=='syncSapo' and type(key) is str and direct_spx.TOKEN.fullmatch(key)
            and type(code) is str and direct_spx.CODE.fullmatch(code),'invalid')
    with engine.db.tx() as tx:
        plan=direct_spx._plan(tx,key,actor,None,engine.db.now(),auth.is_manager(secret,actor),history=True)
        require(not direct_spx.record(tx,key),'wrong_tracking')
        source=tx.one('SELECT tracking FROM scma_sapo_ship_sync WHERE pack=? AND oid=?',key,plan['anchor'])
        if source:require(source['tracking']==code,'wrong_tracking')
        else:require(not plan['sent'] and plan['actor']==actor,'forbidden',403)
    if not source:
        _pack(secret,engine,actor,dict(op='preview',ids=json.loads(plan['selection'])),
              verified={},approve=(key,code))
    result=dict(saved=True,tracking=code)
    _sapo_progress(engine,key,result)
    return result


def _pack(secret,engine,actor,data,*,verified=None,approve=None,recovery=None):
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
        if all(key.startswith('h') for key in ids):
            allowed.add('confirmStack')
            require(data.get('confirmStack') is True,'confirm_stack')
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
                result=dict(saved=True,tracking=tracking)
                if not direct_spx.record(tx,binding):
                    sync=sapo_sync.status(tx,binding)
                    if sync['total']:result['sync']=sync
                return result
        plan=_find(tx,actor,selection,now)
        if op!='preview':require(plan and plan['id']==binding,'expired')
        external=direct_spx.record(tx,plan['id']) if plan else None
        if approve or recovery:
            require(plan and not external and plan['id']==(approve or recovery)[0],'expired')
        linked={r['oid']:r['tracking'] for r in tx.rows(
            'SELECT oid,tracking FROM scma_sapo_ship_sync WHERE pack=?',plan['id'])} if plan and not external else {}
        if external and op=='send':require(carrier==direct_spx.FIRM,'wrong_tracking')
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
            require(not _spx_pending(tx,binding),'spx_pending')
            require(tx.do('DELETE FROM scma_pack WHERE id=? AND actor=? AND sent IS NULL',
                          binding,actor).rowcount==1,'changed')
            _event(tx,binding,actor,op,db.now())
        return dict(saved=True)
    immediate=[k[1:] for k in ids if k.startswith('o')]
    requested=[k[1:] for k in ids if k.startswith('h')]
    require(set(immediate).isdisjoint(requested),'invalid')
    orders={oid:_read(engine,oid) for oid in immediate+requested}
    customers={stack.buyer(o) for o in orders.values()}|{q['customer'] for q,_ in paid}
    require(None not in customers and len(customers)==1,'different_customer')
    customer=next(iter(customers))
    if orders and not plan:
        # Never grant a shipping user a customer lookup through an arbitrary order.
        with db.tx() as tx:
            for oid in immediate:feed.verify(tx,orders[oid],db.now())
            for oid in requested:feed.verify_stack(tx,orders[oid],db.now())
        try:_sync_stock(engine,customer)
        except Exception:raise Stop('incomplete_stack') from None
    with db.tx() as tx:
        extras=_extras(tx,customer) if immediate or requested else []
        previous=None
        if plan:
            previous={r['item'] for r in tx.rows('SELECT item FROM scma_pack_item WHERE pack=?',plan['id'])}
            extras=[r for r in extras if 'k'+r['token'] in previous]
    ticket_items=[r for _,items in paid for r in items]
    held=extras+ticket_items
    for oid in dict.fromkeys(provider_id(r['oid']) for r in held):
        require(canonical_id(oid)==oid and oid not in immediate,'changed')
        if oid not in orders:orders[oid]=_read(engine,oid)
    # An old, locally mirrored receipt may have been sent or refunded directly
    # on Sapo. Only omit those from automatic additions to a *new* draft.
    # An explicit selection or an existing reservation must match in full.
    excluded=set()
    if not plan:
        selected=set(immediate+requested)|{provider_id(r['oid']) for r in ticket_items}
        for oid in set(orders)-selected:
            if stack.buyer(orders[oid])==customer and _unavailable(orders[oid]):
                excluded.add(oid)
                del orders[oid]
    fees={}
    if paid:
        with engine.provider.client() as client:
            for q,_ in paid:fees[q['id']]=postage._read_fee(engine.provider,client,q['oid'])
    company=feed._carrier(orders[plan['anchor']]) if plan and plan['anchor'] in orders else ''
    code=_booking(orders,plan,tracking,external,linked)
    if verified is not None:verified.update(orders)
    if external:company=direct_spx.FIRM
    from contextlib import ExitStack
    with ExitStack() as after, feed.pictures(engine.provider,orders.values(),enabled=op=='preview' and verified is None) as pictures, db.tx() as tx:
        now=db.now()
        require(plan==_find(tx,actor,selection,now),'changed')
        if plan:
            require(external==direct_spx.record(tx,plan['id']),'changed')
            if not external:
                require(bool(linked)==bool(tx.one('SELECT 1 FROM scma_sapo_ship_sync WHERE pack=?',plan['id'])),'changed')
        cid,items,anchor,proof,out,qset,extra=_manifest(tx,actor,ids,orders,fees,now,previous,pictures,excluded)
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
        copied=False
        if plan and not external:
            copied=_sapo_link(tx,plan,orders,out,code,company,now,approve=approve,recovery=recovery)
        if op=='preview':
            expires=plan['expires'] if plan else now+LEASE
            pending=_spx_pending(tx,key)
            if code or pending:
                expires=max(expires,now+2*86400)
                tx.do('UPDATE scma_pack SET expires=? WHERE id=?',expires,key)
                out.update(tracking=code,sapoUrl='',spxPending=not code)
                if code:out.update(carrier=company,trackingUrl=feed.tracking_url(code,company))
                elif now>=pending['created']+900 and auth.is_manager(secret,actor):out['canResetSPX']=True
            direct_spx.describe(tx,secret,key,out,orders)
            if pictures is not None:pictures.prepare(tx)
            rev=parcel_photos.revision(tx,key)
            if rev:out['parcelPhoto']=rev
            out.update(binding=key,remaining=expires-now,expires=expires)
            if verified is None and 'direct' in out:
                after.callback(direct_spx.enrich_weight,engine.provider,list(orders.values()),out)
            if copied and verified is None:
                after.callback(_sapo_progress,engine,key,out)
            return out
        require(out['recipient'],out['addressIssue'] or 'ship_address')
        require(code or not _spx_pending(tx,key),'spx_pending')
        require(not tx.one("""SELECT 1 FROM scma_pack WHERE tracking=? UNION ALL
             SELECT 1 FROM scma_outbound WHERE upper(tracking)=? UNION ALL
             SELECT 1 FROM scma_shipment WHERE upper(tracking)=? UNION ALL
             SELECT 1 FROM scma_direct WHERE upper(tracking)=? LIMIT 1""",*[tracking]*4),'duplicate')
        require(not tx.one('SELECT 1 FROM scma_spx_direct WHERE tracking=? AND pack<>?',tracking,key),'duplicate')
        require(not tx.one('SELECT 1 FROM scma_sapo_ship_sync WHERE tracking=? AND pack<>?',tracking,key),'duplicate')
        if out.get('sync'):require(feed.tracking_url(tracking,carrier),'wrong_tracking')
        if external:
            require(external['state']=='booked' and external['tracking']==tracking,'wrong_tracking')
            tx.do('UPDATE scma_spx_direct SET details=NULL WHERE pack=?',key)
        for oid in immediate:tx.do('INSERT INTO scma_outbound VALUES(?,?,?,?)',oid,actor,now,tracking)
        tx.do('DELETE FROM scma_pack_item WHERE pack=?',key)
        _collect(tx,actor,key,qset,extra,now,carrier,tracking)
        require(tx.do('UPDATE scma_pack SET tracking=?,carrier=?,sent=? WHERE id=? AND sent IS NULL',
                      tracking,carrier,now,key).rowcount==1,'changed')
        tx.do('DELETE FROM scma_spx_lock WHERE pack=?',key)
    result=dict(saved=True,tracking=tracking)
    if out.get('sync'):_sapo_progress(engine,key,result)
    return result


def handle(secret,engine,info,data):
    require(type(data) is dict and data.get('op') in ('queue','preview','send','release','parcelPhoto','saveParcelPhoto','spxTicket','directSPX','syncSapo'),'invalid',400)
    require(type(data.get('proof')) is dict,'session',401)
    actor=auth.verify(data['proof'],secret,time.time(),info)
    owner=auth.is_manager(secret,actor)
    auth.throttle('shipping:'+actor,40)
    require(engine.ready() and engine.db.bid_mode and engine.provider and scm_desk.ready(engine),'offline',503)
    require(owner or _staff(engine,actor),'forbidden',403)
    if data['op'] in ('parcelPhoto','saveParcelPhoto'):
        return parcel_photos.handle(engine.db,actor,data)
    reconcile(engine)
    if data['op']=='directSPX':
        return direct_spx.handle(secret,engine,actor,data)
    if data['op']=='syncSapo':
        return _sync_sapo(secret,engine,actor,data)
    if data['op']=='spxTicket':
        import scm_spx
        return scm_spx.issue(secret,engine,actor,data)
    if data['op']=='queue':
        require(set(data)<={'op','page','proof'},'invalid')
        return _queue(engine,actor,data.get('page',1),owner=owner)
    return _pack(secret,engine,actor,data)

def _owner_checkout_repair(engine):
    """Pinned release-only decisions. Strip after read-back. Never change Sapo."""
    import traceback
    import scm_receipt_fix as fix
    from scm_evidence import instant
    from scm_review import _read as full_pair
    for _ in range(30):
        if scm_desk.ready(engine):break
        time.sleep(1)
    if not scm_desk.ready(engine) or not engine.db.bid_mode:return
    db=engine.db
    for key,opened,spec in [
        ('A','2026-12-25T08:26:00+07:00',dict(oid='469026912',number='1045',prices=[60000],
                total=80000,reason='owner_confirmed')),
        ('B','2026-12-25T23:09:00+07:00',dict(oid='470416447',number='1048',
                prices=[160000,170000,560000,680000],total=1520000,reason='owner_discount',
                coupon='SCMNEW50',discount=50000))]:
        d={'slot':key}
        try:
            with engine.provider.client() as c:o,rows=full_pair(engine.provider,c,spec['oid'])
            codes=o.get('discount_codes') or []
            d.update(coupon=bool(codes and type(codes[0]) is dict and str(codes[0].get('code','')).upper()=='SCMNEW50'),
                     count=len(codes),name=str(o.get('name')).lstrip('#')==spec['number'],
                     date=instant(opened)<=instant(o['created_on'])<instant(opened)+60)
            with db.tx() as tx:
                require(d['date'] and scm_desk.ready(engine) and db is engine.db,'review')
                d['action']=fix.apply(tx,o,rows,db.now(),**spec)
                d['projection']=feed.summary(tx,feed._project(o),db.now())['state']
            order=_read(engine,spec['oid'])
            with db.tx() as tx:
                r=feed.verify(tx,order,db.now())
                d['verified']=r['state']=='ready' and r['paid'] and r['paymentApproval']==spec['reason']
                d['items']=len(r['lines'])
        except Exception as e:
            d['stop']=type(e).__name__+':'+'.'.join(f.name+str(f.lineno) for f in traceback.extract_tb(e.__traceback__)[-5:])
        print('SCM DECISION',d,flush=True)


def _retail_readiness(engine,remote):
    import scm_retail_timeout as retail
    import traceback
    db=engine.db
    oids=[str(o['id']) for o in remote if o.get('financial_status')=='pending' and not o.get('cancelled_on')]
    for oid in oids[:3]:
        try:
            with engine.provider.client() as c:o,rows=retail._read(engine.provider,c,oid)
            d=dict(clear=retail._no_funds(o,rows),pending=retail._candidate(o,1,db.now()),
                 outstanding=vnd(o.get('total_outstanding'))==vnd(o.get('total_price')),
                 zero=vnd(o.get('total_outstanding'))==0,address=bool(retail.mail.prepare(o)),active=retail._active(engine))
            with db.tx() as tx:d.update(retail=retail.is_retail(tx,o))
            print('SCM RETAIL GATE',d,flush=True)
        except Exception as e:print('SCM RETAIL GATE',type(e).__name__,traceback.extract_tb(e.__traceback__)[-1].lineno,flush=True)
    by_order={str(o['id']):o for o in remote}
    with db.tx() as tx:
        flags=set()
        for r in _rows(tx):
            source=by_order.get(provider_id(r['oid']))
            same=source and source['customer_id']==r['customer']
            flags.add((bool(r['valid']),bool(same),bool(same and _unavailable(source)),_paid_source(tx,r),
                       r['stage'] if r['stage'] in ('paid','ready','pending','review','sent','accepted') else '-',
                       r['state'] if r['state'] in ('kept','requested','collected') else '-'))
        print('SCM STACK GATE',sorted(flags),flush=True)

