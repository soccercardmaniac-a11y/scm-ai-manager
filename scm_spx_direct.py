"""Standalone SPX shipments. Sapo is an order source and a tracking sink only.

An operator approves a bounded quote for the sealed set of orders. Never retry a
create after a lost response. Recover using the same merchant order number.
"""
import base64
import hmac
import json
import os
import re
import secrets
import time
from decimal import Decimal, InvalidOperation, ROUND_CEILING
from concurrent.futures import ThreadPoolExecutor

import scm_identity as auth
from scm_identity import Stop, require
from scm_evidence import canonical_id, vnd
import scm_shipping_orders as feed
from scm_stack_ship import _clean

SCHEMA="""
CREATE TABLE IF NOT EXISTS scma_spx_quote(
 pack TEXT PRIMARY KEY REFERENCES scma_pack(id) ON DELETE CASCADE,
 id TEXT UNIQUE NOT NULL, expires INTEGER NOT NULL, fingerprint TEXT NOT NULL,
 offers TEXT NOT NULL, pickup TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS scma_spx_direct(
 pack TEXT PRIMARY KEY REFERENCES scma_pack(id) ON DELETE RESTRICT,
 ref TEXT UNIQUE NOT NULL, tracking TEXT UNIQUE, state TEXT NOT NULL, origin TEXT NOT NULL,
 created INTEGER NOT NULL, grams INTEGER, rate INTEGER, details TEXT, receipts TEXT NOT NULL, quoted INTEGER);
CREATE INDEX IF NOT EXISTS scma_spx_by_tracking ON scma_spx_direct(tracking);
"""
CODE=re.compile(r'SPX[A-Z0-9][A-Z0-9-]{4,45}')
TOKEN=re.compile(r'[a-f0-9]{32}')
FIRM='SPX Express'
MAX_OFFERS=40
ADDRESS=('street','ward','district','province')


def _api():
    import scm_spx_client as spx
    client=spx.Client()
    # No customer details are ever sent to the integration environment.
    require(client.mode=='live','spx_disconnected')
    return client


def _location(data):
    require(type(data) is dict and set(data)==set(ADDRESS),'ship_address')
    return {k:_clean(data[k],0 if k=='district' else 1,256 if k=='street' else 64,'ship_address')
            for k in ADDRESS}


def _contact(person):
    require(type(person) is dict,'ship_address')
    name=_clean(person.get('name'),1,64,'ship_address')
    phone=re.sub(r'[ ().-]','',_clean(person.get('phone'),9,24,'ship_phone'))
    phone=re.sub(r'^\+?84','0',phone)
    require(re.fullmatch(r'0(?:[35789][0-9]{8}|2[0-9]{9})',phone),'ship_phone')
    return dict(name=name,phone=phone)


def _sender():
    try:
        data=json.loads(os.getenv('SCM_SPX_SENDER',''))
        return {**_contact(data),**_location({k:data.get(k,'') for k in ADDRESS})}
    except (ValueError,TypeError,AttributeError,Stop):
        raise Stop('spx_config') from None


def setup():
    """Return environment key names only. Never relay credentials to the store."""
    mode=os.getenv('SCM_SPX_MODE','')
    if mode not in ('live','test'):mode='off'
    names=['SCM_SPX_APP_ID','SCM_SPX_APP_SECRET','SCM_SPX_USER_ID','SCM_SPX_USER_SECRET']
    missing=[k for k in names if not os.getenv(k,'').strip()]
    if mode=='off':missing.append('SCM_SPX_MODE')
    try:_sender()
    except Stop:missing.append('SCM_SPX_SENDER')
    configured=False
    if not missing:
        import scm_spx_client as spx
        try:spx.Client();configured=True
        except spx.SPXError:pass
    return dict(mode=mode,configured=configured,missing=missing)


def _enabled():
    try:
        _sender()
        _api()
        return True
    except Exception:return False


def _cipher(secret):
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hmac.digest(secret.encode(),b'scm-spx-address-v1','sha256')))


def _text(data):
    return json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':'))


def _fingerprint(secret,obj):
    return hmac.digest(secret.encode(),b'scm-spx-form-v1:'+_text(obj).encode(),'sha256').hex()


def _prefill(order,recipient):
    """Split only unambiguous administrative data. Never drop an address fragment."""
    a=order.get('shipping_address') or {}
    if type(a) is not dict or not recipient:return {}
    fields={k:' '.join(str(a.get(k) or a.get(k+'_name') or '').split())
            for k in ('address1','address2','ward','district','city','province')}
    street=list(dict.fromkeys(v for v in (fields['address1'],fields['address2']) if v))
    district=fields['district']
    if fields['city'] and fields['city'] not in (district,fields['province'],fields['ward']):
        if district:return {}
        district=fields['city']
    place=dict(street=', '.join(street),ward=fields['ward'],district=district,province=fields['province'])
    return place if ', '.join(x for x in place.values() if x)==recipient['address'] else {}


def _grams(line):
    n=vnd(line.get('grams'))
    if 0<n<=50000:return n
    unit=str(line.get('weight_unit') or '').lower()
    if unit not in ('g','kg'):return None
    try:
        n=Decimal(str(line.get('weight')))
        if n.is_finite() and 0<n<=50000:
            n=int((n*(1000 if unit=='kg' else 1)).to_integral_value(rounding=ROUND_CEILING))
            if n<=50000:return n
    except (ValueError,InvalidOperation,OverflowError):pass


def weight(order):
    n=vnd(order.get('total_weight'))
    if n>0:return n
    total=0
    for line in order['line_items']:
        g=_grams(line)
        if not g:return None
        total+=g*line['quantity']
    return total or None


def enrich_weight(api,orders,out):
    """One optional catalog batch outside transactions. Never guess a slab's weight."""
    if out.get('goodsValue') is None or out.get('weightGrams') or out['direct']['state']!='draft':return
    total=0
    missing=[]
    for order in orders:
        n=weight(order)
        if n:total+=n;continue
        for line in order['line_items']:
            g=_grams(line)
            if g:total+=g*line['quantity'];continue
            p=canonical_id(line.get('product_id'))
            v=canonical_id(line.get('variant_id'))
            if not p or not v:return
            missing.append((p,v,line['quantity']))
    products=feed._batch(api,'products',(p for p,_,_ in missing),'id,variants')
    for p,v,n in missing:
        variants=products.get(p,{}).get('variants')
        if not isinstance(variants,list):return
        options=[o for o in variants if type(o) is dict and canonical_id(o.get('id'))==v
                 and canonical_id(o.get('product_id',p))==p]
        if len(options)!=1 or not (g:=_grams(options[0])):return
        total+=g*n
    if total:
        out['weightGrams']=total
        out['direct']['gramsSource']='catalog'


def record(tx,key):
    return tx.one('SELECT * FROM scma_spx_direct WHERE pack=?',key)


def _eligible(out,orders):
    """Use only the freshly verified manifest, never client flags or a fee SKU."""
    if not out['recipient'] or out['cod']!=0:return False
    if out.get('giftOnlyPaid') is True:
        return (not orders and not out['anchorId'] and not out['stackOnly'] and
                out['goodsValue']==0 and out['giftCount']>0 and not out['sapoOrderCount'])
    return bool(out['anchorId'] in orders and out['goodsValue'] and out['goodsValue']>0)


def describe(tx,secret,key,out,orders):
    row=record(tx,key)
    if not row and (out.get('spxPending') or out.get('tracking')):return
    whole=_eligible(out,orders)
    active=whole and _enabled()
    location=_prefill(orders.get(out['anchorId'],{}),out['recipient']) if whole else {}
    direct=out['direct']=dict(state='draft',enabled=active,vouchers=active,
          reason='ready' if active else 'not_connected' if whole else 'unsupported',
          gramsSource='order' if out.get('weightGrams') else 'missing',location=location,sync=None)
    if not row:return
    import scm_sapo_ship_sync as sync
    direct.update(state=row['state'],reference=row['ref'],manual=row['origin']=='manual')
    out.update(sapoUrl='',spxPending=row['state']=='pending')
    out.pop('canResetSPX',None)
    if row['details']:
        details=json.loads(_cipher(secret).decrypt(row['details'].encode()))
        require(details['pack']==key,'changed')
        out['recipient']=details['recipient']
        direct['location']=details['location']
        direct['dimensions']=details.get('dimensions')
    if row['grams']:out['weightGrams']=row['grams']
    if row['tracking']:
        out.update(tracking=row['tracking'],carrier=FIRM,trackingUrl=feed.tracking_url(row['tracking'],FIRM))
        direct.update(rate=row['rate'],quotedRate=row['quoted'],sync=sync.status(tx,key) if orders else None)


def attach_sent(tx,rows):
    import scm_sapo_ship_sync as sync
    cache={}
    for r in rows:
        if r.get('state')!='sent' or not r.get('tracking'):continue
        pair=(r['customer'],r['tracking'])
        if pair not in cache:
            hit=tx.one("""SELECT d.pack,d.origin,p.anchor FROM scma_spx_direct d JOIN scma_pack p ON p.id=d.pack
                 WHERE p.customer=? AND d.tracking=? AND p.sent IS NOT NULL AND p.tracking=d.tracking""",*pair)
            cache[pair]=(dict(binding=hit['pack'],sync=sync.status(tx,hit['pack']) if hit['anchor'] else None,
                              manual=hit['origin']=='manual')
                         if hit else None)
        if cache[pair]:r['direct']=cache[pair]


def _fields(contact,prefix):
    three=bool(contact['district'])
    info=dict(address_version=0 if three else 2,name=contact['name'],phone=contact['phone'],
              state=contact['province'],city=contact['district'] if three else contact['ward'],
              detail_address=contact['street'])
    if three:info['district']=contact['ward']
    return {prefix+'_'+k:v for k,v in info.items()}


def _edited(data,preview,*,manual=False):
    loc={} if manual and 'location' not in data else _location(data.get('location'))
    person=_contact(data.get('recipient'))
    full=_clean(data['recipient'].get('address'),5,600,'ship_address')
    destination=full
    if preview.get('giftOnlyPaid'):
        # No Sapo shipping address exists to cross-check. Keep the exact Stack
        # destination, allowing staff to supply only an explicitly confirmed
        # missing province after a street and ward. The quote binds it as well.
        require(dict(person,address=full)==preview['recipient'],'ship_address')
        if loc:
            require(all(',' not in loc[k] for k in ('ward','district','province')),'ship_address')
            # A comma in a street name must never turn a trailing ward into
            # the province just because the joined string would still match.
            street,_,ward=full.rpartition(', ')
            if re.fullmatch(r'(?:phường|xã|đặc khu|thị trấn) [^,]+',ward,re.I):
                require(data.get('confirmProvince') is True and not loc['district']
                        and loc['street']==street and loc['ward']==ward,'ship_address')
                destination+=', '+loc['province']
    require(not loc or ', '.join(loc[k] for k in ADDRESS if loc[k])==destination,'ship_address')
    grams=data.get('grams')
    require(type(grams) is int and 1<=grams<=15000,'invalid')
    dims=data.get('dimensions')
    require(dims is None or (type(dims) is list and len(dims)==3
            and all(type(v) is int and 1<=v<=60 for v in dims)),'invalid')
    return dict(pack=preview['binding'],recipient=dict(person,address=full),location=loc,dimensions=dims)


def _payload(data,preview,sender):
    receipt=_edited(data,preview)
    dims=receipt['dimensions']
    grams=data['grams']
    lines=preview['lines']
    parcel=dict(parcel_weight=grams/1000,parcel_item_quantity=sum(r['quantity'] for r in lines),
                parcel_item_name=', '.join(dict.fromkeys(r['name'] for r in lines))[:256],
                express_insured_value=preview['goodsValue'])
    if dims:parcel.update(zip(('parcel_length','parcel_width','parcel_height'),dims))
    order=dict(order_id=preview['binding'],base_info=dict(service_type=1),
        sender_info=_fields(sender,'sender'),deliver_info=_fields({**receipt['recipient'],**receipt['location']},'deliver'),
        fulfillment_info=dict(cod_collection=0,high_value_processing_collection=1,collect_type=1,
                              payment_role=1,allow_mutual_check=1),parcel_info=parcel)
    return order,receipt


def _pickup(client):
    slots={}
    for day in client.pickup():
        if type(day) is not dict or type(day.get('pickup_time')) is not int:continue
        if not re.fullmatch('[0-9./-]{6,12}',str(day.get('date',''))):continue
        for slot in day.get('slots') or []:
            if type(slot) is not dict or type(slot.get('pickup_time_range_id')) is not int:continue
            span=slot.get('pickup_time_range')
            if type(span) is not str or not span or len(span)>128:continue
            key=str(day['pickup_time'])+'-'+str(slot['pickup_time_range_id'])
            slots[key]=dict(name=str(day['date'])+' · '+span,pickup_time=day['pickup_time'],
                 pickup_time_range_id=slot['pickup_time_range_id'],pickup_time_range=span)
    require(slots,'spx_pickup')
    return slots


def _vary(payload,code='',pickup=None):
    fulfillment=dict(payload['fulfillment_info'])
    if code:fulfillment['voucher_code']=code
    if pickup:fulfillment.update({k:v for k,v in pickup.items() if k!='name'})
    return dict(payload,fulfillment_info=fulfillment)


def _price(client,order):
    result=client.quote(order)
    fee=vnd(result.get('estimated_shipping_fee'))
    require(0<=fee<=50000000,'spx_invalid')
    return fee


def _offers(client,payload,now):
    from scm_spx_client import SPXError
    base=_price(client,payload)
    prices=[dict(id='',name='Không dùng mã',total=base,discount=0,base=base)]
    codes={}
    try:vouchers=client.vouchers()
    except SPXError:raise Stop('spx_voucher_unavailable') from None
    for v in vouchers:
        if type(v) is not dict:continue
        begin=vnd(v.get('valid_start_time'))
        end=vnd(v.get('valid_end_time'))
        if (0<end<=now) or begin>now:continue
        code=v.get('voucher_code')
        if not isinstance(code,str) or not re.fullmatch('[A-Za-z0-9_.-]{1,128}',code):continue
        name=' '.join(str(v.get('voucher_name') or '').split())[:120]
        codes[code]=code+(' · '+name if name and name!=code else '')
    deadline=time.monotonic()+20
    def check(code):
        if time.monotonic()>=deadline:return
        try:
            fee=_price(client,_vary(payload,code))
            if fee<base:return dict(id=code,name=codes[code],total=fee,discount=base-fee,base=base)
        except (SPXError,Stop):pass
    if codes:
        with ThreadPoolExecutor(max_workers=2) as pool:
            prices.extend(p for p in pool.map(check,list(codes)[:MAX_OFFERS]) if p)
    return sorted(prices,key=lambda p:p['total']),len(codes)+1-len(prices)


def _plan(tx,key,actor,ids,now,owner=False,history=False):
    p=tx.one('SELECT * FROM scma_pack WHERE id=?',key)
    require(p and (owner or actor==p['actor'] or history and p['sent']),'forbidden',403)
    if not history:
        require(not p['sent'] and p['expires']>now,'expired')
        require(type(ids) is list and all(type(i) is str for i in ids)
                and json.loads(p['selection'])==sorted(ids),'changed')
    return p


def _unlocked(tx,key):
    require(not tx.one("""SELECT 1 FROM scma_pack_item i JOIN scma_gift_order g
        ON i.item='s'||g.shipment WHERE i.pack=?""",key),'spx_pending')
    require(not tx.one('SELECT 1 FROM scma_spx_lock WHERE pack=?',key) and not record(tx,key)
            and not tx.one('SELECT 1 FROM scma_sapo_ship_sync WHERE pack=?',key),'spx_pending')


def _unique(tx,tracking):
    require(CODE.fullmatch(tracking),'ship_tracking')
    require(not tx.one("""SELECT 1 FROM scma_pack WHERE tracking=? UNION ALL
           SELECT 1 FROM scma_outbound WHERE upper(tracking)=? UNION ALL
           SELECT 1 FROM scma_shipment WHERE upper(tracking)=? UNION ALL
           SELECT 1 FROM scma_direct WHERE upper(tracking)=? UNION ALL
           SELECT 1 FROM scma_sapo_ship_sync WHERE tracking=? UNION ALL
           SELECT 1 FROM scma_spx_direct WHERE tracking=? LIMIT 1""",*[tracking]*6),'duplicate')


def _save(tx,key,p,orders,tracking,now):
    import scm_shipping as ship
    import scm_sapo_ship_sync as sync
    _unique(tx,tracking)
    require(tx.do("""UPDATE scma_spx_direct SET state='booked',tracking=?
                 WHERE pack=? AND state='pending'""",tracking,key).rowcount==1,'changed')
    # Anchorless paid gifts are tracked solely by the sealed Stack parcel.
    require(bool(orders)==bool(p['anchor']),'changed')
    if orders:sync.enqueue(tx,key,p['customer'],orders,tracking,now)
    ship._event(tx,key,p['actor'],'spx_booked',now)


_SUBMITTED="""SELECT p.id,p.actor,p.anchor,p.customer,p.selection,p.signature,
                     d.created,d.details,d.receipts
    FROM scma_spx_direct d JOIN scma_pack p ON p.id=d.pack
    JOIN scma_spx_lock x ON x.pack=p.id AND x.created=d.created
    WHERE d.origin='spx' AND d.state='pending' AND d.ref=p.id AND d.tracking IS NULL
      AND d.details IS NOT NULL AND p.sent IS NULL AND p.tracking IS NULL AND p.expires>?
      AND EXISTS(SELECT 1 FROM scma_pack_event e WHERE e.pack=p.id AND e.actor=p.actor
                 AND e.action='spx_submit' AND e.at=d.created)
      AND NOT EXISTS(SELECT 1 FROM scma_sapo_ship_sync s WHERE s.pack=p.id)"""


def recover(engine):
    """Read back one previously submitted booking. Never create, print or dispatch.

    A successful lookup binds a label and queues the same receipts as an
    interactive lookup. The regular sync worker handles the Sapo writes.
    """
    import scm_shipping as ship
    secret=os.getenv('SAPO_API_SECRET')
    db=engine.db
    if not secret or not db or not db.bid_mode or not ship.scm_desk.ready(engine):return
    with db.tx() as tx:
        now=db.now()
        # Persist a probe before doing any remote reads so offline providers,
        # restarts and multiple workers cannot fan out queries for one parcel.
        row=tx.one("""SELECT * FROM (SELECT q.*,
                   COALESCE((SELECT MAX(e.at) FROM scma_pack_event e WHERE e.pack=q.id
                             AND e.action='spx_lookup_probe' AND e.at>=q.created),q.created) AS probe
                   FROM ("""+_SUBMITTED+""" AND d.created BETWEEN ? AND ?) AS q) AS waiting
                 WHERE probe<=? - CASE WHEN created>? THEN 20 WHEN created>? THEN 300 ELSE 3600 END
                 ORDER BY probe,id LIMIT 1""",now,now-86400,now-20,now,now-240,now-3600)
        if not row:return
        row.pop('probe')
        actor,key=row['actor'],row['id']
        ship._event(tx,key,actor,'spx_lookup_probe',now)
    try:
        if not TOKEN.fullmatch(key) or not (auth.is_manager(secret,actor) or ship._staff(engine,actor)):return
        api=_api()
        orders={}
        ids=json.loads(row['selection'])
        fresh=ship._pack(secret,engine,actor,dict(op='preview',ids=ids),verified=orders)
        detail=fresh.get('direct') or {}
        if not (fresh['binding']==key and fresh['anchorId']==row['anchor'] and _eligible(fresh,orders)
                and fresh.get('spxPending') and not fresh.get('tracking') and _text(fresh['orders'])==row['receipts']
                and detail.get('state')=='pending' and detail.get('reference')==key and not detail.get('manual')):return
        result=api.lookup(key)
        if not (type(result) is dict and result.get('order_id')==key
                and type(result.get('tracking_no')) is str and CODE.fullmatch(result['tracking_no'])
                and re.fullmatch('[0-9]{4}',str(result.get('status_code','')))
                and str(result['status_code'])!='7001'):return
        if db is not engine.db or not db.bid_mode or not ship.scm_desk.ready(engine):return
        if not (auth.is_manager(secret,actor) or ship._staff(engine,actor)):return
        with db.tx() as tx:
            now=db.now()
            # An operator, another worker or the original request can win this race.
            if tx.one(_SUBMITTED+' AND p.id=?',now,key)!=row:return
            _save(tx,key,row,orders,result['tracking_no'],now)
    except Exception:
        # Ambiguous replies or changed permissions keep the original lock intact.
        return


def _result(engine,key):
    import scm_sapo_ship_sync as sync
    with engine.db.tx() as tx:
        item=record(tx,key)
        require(item and item['state']=='booked','spx_pending')
        if not tx.one('SELECT anchor FROM scma_pack WHERE id=?',key)['anchor']:
            return dict(saved=True,tracking=item['tracking'])
    try:progress=sync.sync(engine,key)
    except Exception:
        with engine.db.tx() as tx:progress=sync.status(tx,key)
    return dict(saved=True,tracking=item['tracking'],sync=progress)


def _resolve(secret,engine,actor,data):
    import scm_shipping as ship
    key=data.get('binding')
    ids=data.get('ids')
    action=data.get('action')
    if action=='verify':
        import scm_spx_client as spx
        require(data.get('confirm')=='verify' and auth.is_manager(secret,actor),'forbidden',403)
        require(set(data)<= {'op','proof','confirm','action'},'invalid')
        auth.throttle('spx_verify:'+actor,4)
        _sender()
        client=spx.Client()
        client.verify()
        return dict(ok=True,voucherCount=len(client.vouchers()),pickupCount=len(_pickup(client)))
    require(action in ('quote','book','lookup','label','sync','register') and data.get('confirm')==action,'confirm')
    require(type(key) is str and TOKEN.fullmatch(key),'invalid')
    db=engine.db
    history=action in ('sync','label')
    with db.tx() as tx:
        p=_plan(tx,key,actor,ids,db.now(),auth.is_manager(secret,actor) and history,history)
        current=record(tx,key)
    if history:
        require(current and current['state']=='booked','wrong_tracking')
        if action=='sync':
            require(p['anchor'],'review')
            return _result(engine,key)
        require(current['origin']=='spx','spx_label')
        return dict(labelUrl=_api().label(current['tracking']))
    if current and current['state']=='booked':
        if action=='register':require(data.get('tracking')==current['tracking'],'wrong_tracking')
        require(action in ('book','lookup','register'),'spx_pending')
        return _result(engine,key)
    require((action=='lookup')==bool(current),'spx_pending')
    # All identity, custody and payment checks use current Sapo data.
    orders={}
    fresh=ship._pack(secret,engine,actor,dict(op='preview',ids=ids),verified=orders)
    require(fresh['binding']==key and fresh['anchorId']==p['anchor'] and _eligible(fresh,orders),'review')
    if fresh['stackOnly'] and action!='lookup':require(data.get('confirmStack') is True,'confirm_stack')
    require(not fresh.get('tracking') and (not fresh.get('spxPending') or action=='lookup'),'spx_pending')
    if action=='lookup':
        result=_api().lookup(key)
        require(result and result.get('order_id')==key,'spx_not_found')
        with db.tx() as tx:
            require(_plan(tx,key,actor,ids,db.now())['signature']==p['signature'],'changed')
            _save(tx,key,p,orders,result['tracking_no'],db.now())
        return _result(engine,key)
    allowed={'op','action','ids','binding','confirm','proof','confirmStack'}
    if fresh.get('giftOnlyPaid') and action in ('quote','book'):
        allowed.add('confirmProvince')
        require(type(data.get('confirmProvince',False)) is bool,'invalid')
    if action=='register':
        edited={'recipient','location','grams','dimensions'}
        require(set(data)<=allowed|edited|{'tracking'},'invalid')
        details=_edited(data,fresh,manual=True) if set(data)&edited else None
        require(type(data.get('tracking')) is str,'ship_tracking')
        tracking=data['tracking'].strip().upper()
    else:
        allowed.update(('recipient','location','grams','dimensions'))
        if action=='book':allowed.update(('quoteId','total','offerId','pickupId'))
        require(set(data)<=allowed,'invalid')
        client=_api()
        sender=_sender()
        order,details=_payload(data,fresh,sender)
        fingerprint=_fingerprint(secret,[p['signature'],order])
        if action=='quote':
            with db.tx() as tx:_unlocked(tx,key)
            auth.throttle('spx_quote:'+actor,8)
            client.verify()
            slots=_pickup(client)
            offers,unavailable=_offers(client,order,db.now())
            token=secrets.token_hex(16)
            with db.tx() as tx:
                _unlocked(tx,key)
                plan=_plan(tx,key,actor,ids,db.now())
                expiry=min(plan['expires'],db.now()+180)
                tx.do('INSERT OR REPLACE INTO scma_spx_quote VALUES(?,?,?,?,?,?)',
                      key,token,expiry,fingerprint,_text(offers),_text(slots))
            return dict(quoteId=token,expires=expiry,offers=offers,unavailable=unavailable,
                    origin=sender['street']+', '+sender['ward']+', '+sender['province'],
                    pickup=[dict(id=k,name=v['name']) for k,v in slots.items()])
        with db.tx() as tx:
            q=tx.one('SELECT * FROM scma_spx_quote WHERE pack=? AND id=? AND expires>?',key,
                    str(data.get('quoteId')),db.now())
        require(q and hmac.compare_digest(q['fingerprint'],fingerprint),'spx_quote_expired')
        require(type(data.get('pickupId')) is str,'spx_pickup')
        slot=json.loads(q['pickup']).get(data.get('pickupId'))
        chosen=next((v for v in json.loads(q['offers']) if v['id']==data.get('offerId')),None)
        require(slot and chosen and type(data.get('total')) is int and data['total']==chosen['total'],'spx_quote_expired')
        require(_pickup(client).get(data.get('pickupId'))==slot,'spx_pickup')
        order=_vary(order,chosen['id'],slot)
        require(_price(client,order)==chosen['total'],'spx_quote_expired')
    # A register operation never calls the carrier. It only binds an already
    # issued label to one verified pack with an explicit staff confirmation.
    with db.tx() as tx:
        now=db.now()
        _unlocked(tx,key)
        require(_plan(tx,key,actor,ids,now)['signature']==p['signature'],'changed')
        require(not any(tx.one('SELECT 1 FROM scma_sapo_ship_sync WHERE oid=?',oid)
                        for oid in orders),'duplicate')
        if action=='book':
            require(tx.one('SELECT 1 FROM scma_spx_quote WHERE pack=? AND id=? AND expires>?',key,q['id'],now),
                    'spx_quote_expired')
        tx.do('DELETE FROM scma_spx_quote WHERE pack=?',key)
        tx.do('DELETE FROM scma_spx_ticket WHERE pack=?',key)
        tx.do('INSERT INTO scma_spx_lock VALUES(?,?)',key,now)
        tx.do('UPDATE scma_pack SET expires=? WHERE id=?',now+172800,key)
        tx.do("""INSERT INTO scma_spx_direct(pack,ref,state,origin,created,grams,rate,details,receipts)
                 VALUES(?,?,'pending',?,?,?,?,?,?)""",key,key,'manual' if action=='register' else 'spx',now,
              data.get('grams'),data.get('total'),
              _cipher(secret).encrypt(_text(details).encode()).decode() if details else None,
              _text(fresh['orders']))
        if action=='register':_save(tx,key,p,orders,tracking,now)
        else:ship._event(tx,key,actor,'spx_submit',now)
    if action=='book':
        import scm_spx_client as spx
        try:result=client.create(order)
        except spx.SPXError as exc:
            if exc.uncertain:raise Stop('spx_uncertain') from None
            # Only a definitive negative response from SPX can unlock a draft.
            with db.tx() as tx:
                if tx.do("DELETE FROM scma_spx_direct WHERE pack=? AND state='pending'",key).rowcount:
                    tx.do('DELETE FROM scma_spx_lock WHERE pack=?',key)
                    tx.do('UPDATE scma_pack SET expires=? WHERE id=?',db.now()+900,key)
                    ship._event(tx,key,actor,'spx_rejected',db.now())
            raise Stop('spx_rejected') from None
        except Exception:raise Stop('spx_uncertain') from None
        require(result.get('order_id')==key,'spx_uncertain')
        with db.tx() as tx:
            _save(tx,key,p,orders,result['tracking_no'],db.now())
            actual=vnd(result.get('estimated_shipping_fee'))
            if actual>=0:tx.do('UPDATE scma_spx_direct SET quoted=rate,rate=? WHERE pack=?',actual,key)
    return _result(engine,key)


def handle(secret,engine,actor,data):
    import scm_spx_client as spx
    try:return _resolve(secret,engine,actor,data)
    except spx.SPXError as e:raise Stop(e.code) from None
