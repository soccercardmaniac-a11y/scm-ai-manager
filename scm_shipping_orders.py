"""Read-only Sapo feed for SCM shipping. A list row never authorizes delivery."""
import json
import re
import time
from contextlib import contextmanager
from urllib.parse import quote

import httpx
import scm_offer_receipts as offers
import scm_direct
import scm_notices
import scm_intake
import scm_partner_orders as orders
import scm_partner_stack as stack
import scm_winpay
from scm_evidence import canonical_id, instant, vnd
from scm_identity import ADMIN, Stop, require

PAGE = 100
_FIELDS = orders.FIELDS + ',customer_id,customer,discount_codes,fulfillments,gateway'
_LINE = ('variant_id','product_id','title','name','variant_title','quantity','price','sku',
         'total_discount','requires_shipping','gift_card','fulfillment_status','fulfilled_quantity',
         'fulfillable_quantity')
_METHOD = ('title','name','code','shipping_method_name','shipping_rate_name','service_name','price')
_SERVICE = ('SCM-WIN-SHIP-','SCM-AUCTION-HOLD','SCM-TOPUP','SCM-DEPOSIT','SCM-HOLD','SCMA-WIN-')
_OPEN = (None,'unfulfilled','not_fulfilled')
# Only SCM product files, never free-form URLs, attachments or account metadata.
_CDN = re.compile(r'(?:https?:)?//bizweb\.dktcdn\.net(?:/thumb/[a-z0-9_-]+)?'
                  r'/100/731/089/products/([a-z0-9_-][a-z0-9_.-]{0,238}\.(?:jpe?g|webp|png|gif|avif))',
                  re.I | re.ASCII)


def _photo(value,pid):
    if type(value) is dict:
        if value.get('product_id') is not None and canonical_id(value['product_id'])!=pid:return ''
        value=value.get('src') or value.get('url')
    if type(value) is not str or not pid or len(value)>1024:return ''
    path,_,version=value.partition('?')
    match=_CDN.fullmatch(path)
    if not match:return ''
    suffix='?'+version if re.fullmatch('v=[0-9]{1,20}',version) else ''
    return 'https://bizweb.dktcdn.net/100/731/089/products/'+match[1]+suffix


def _line_photo(line):
    pid=canonical_id(line.get('product_id'))
    for key in ('variant_image','variant_image_url','image','image_src','image_url',
                'product_image','product_image_url'):
        url=_photo(line.get(key),pid)
        if url:return url
    return ''


def _batch(api,resource,ids,fields):
    # One bounded, optional GET per resource. Do not retry 429 responses ahead
    # of fulfillment or allow a feed field to choose a destination or query.
    values=list(dict.fromkeys(item for value in ids if (item:=canonical_id(value))))[:PAGE]
    if not values or resource not in ('orders','products'):return {}
    try:
        with api.client() as c:
            response=c.get(ADMIN+resource+'.json',params=dict(ids=','.join(values),
                fields=fields,limit=len(values)),timeout=1.6,follow_redirects=False)
            response.raise_for_status()
            rows=response.json()[resource]
        if type(rows) is not list or len(rows)>PAGE:return {}
        results={}
        for row in rows:
            key=canonical_id(row.get('id')) if type(row) is dict else None
            if key in values:
                if key in results:return {}
                results[key]=row if resource=='products' else _project(row)
        return results
    except Exception:
        return {}


def _product_images(pid,product):
    images={}
    primary=_photo(product.get('image'),pid)
    details=product.get('images') or []
    options=product.get('variants') or []
    if type(details) is not list or type(options) is not list:return {}
    for item in [product.get('image'),*details]:
        if type(item) is not dict:continue
        key=canonical_id(item.get('id'))
        image=_photo(item,pid)
        if key and image:images[key]=image
        if not primary:primary=image
    variants={} if options else {None:primary}
    for item in options:
        if type(item) is not dict or canonical_id(item.get('product_id',pid))!=pid:continue
        vid=canonical_id(item.get('id'))
        if vid:
            key=canonical_id(item.get('image_id'))
            variants[vid]=images.get(key,'') if key else primary
    return variants


def _catalog(api,pending):
    # Cache only sanitized variant URLs, scoped to this Sapo provider. No
    # customer, order or line data is retained beyond the current request.
    cache=getattr(api,'_shipping_images',{})
    now=time.monotonic()
    live={pid:value for pid,value in cache.items() if value[0]>now}
    products=_batch(api,'products',(pid for pid in pending if pid not in live),
                    'id,image,images,variants')
    for pid,product in products.items():
        live[pid]=(now+300,_product_images(pid,product))
    for pid,refs in pending.items():
        images=live.get(pid,(0,{}))[1]
        for line,vid in refs:
            if (image:=images.get(vid,images.get(None))):line['image']=image
    if products:api._shipping_images=dict(list(live.items())[-1000:])


@contextmanager
def pictures(api,remote,enabled=True):
    # Enter before db.tx(). On a normal return, the DB has already committed
    # and the signed packing manifest is sealed before any decoration or HTTP.
    batch=Pictures() if enabled else None
    yield batch
    if batch is not None:batch.attach(api,remote)


class Pictures:
    """Attach display-only images after commit, never to stored Stack rows or signatures."""
    def __init__(self):
        self.groups=[]
        self.wins={}
        self.partners={}

    def add(self,row,lines=None):
        if lines is None:
            self.groups.append((row['lines'],row['id'][1:],row['customer'],None,None,None))
        else:
            self.groups.append((lines,scm_winpay.provider_id(row['oid']),row['customer'],
                                row['origin'],row['seller'],row['lot']))

    def prepare(self,tx):
        # Resolve each sale within its own receipt. Grouped payments share
        # one Sapo order but keep separate lot IDs and photos.
        ids=list(dict.fromkeys(g[1] for g in self.groups))
        if any(g[3] in ('retail','partner') for g in self.groups):
            try:self.partners=(getattr(tx,'_shipping_partners',None) or _partners(tx))[1]
            except (ValueError,TypeError,AttributeError):self.partners={}
        for start in range(0,len(ids),200):
            chunk=ids[start:start+200]
            marks=','.join('?' for _ in chunk)
            wins=tx.rows(f"""SELECT w.oid,w.cid,w.lot,w.variant,w.pid,w.sku,i.photos,i.title,a.cid AS seller
                     FROM scma_winpay w JOIN scma_item i ON i.id=w.lot
                     JOIN scma_sale s ON s.lot=w.lot LEFT JOIN scma_partner_lot a ON a.lot=w.lot
                     WHERE i.phase='listed' AND s.status IN ('open','won','expired','paid')
                     AND (w.oid IN ({marks}) OR w.lot IN
                         (SELECT lot FROM scma_win_group WHERE oid IN ({marks})))""",*chunk,*chunk)
            for win in wins:
                key=(scm_winpay.provider_id(win['oid']),win['cid'])
                self.wins.setdefault(key,{})[win['variant']]=win

    @staticmethod
    def _cover(win):
        from scm_desk import photo_url
        try:keys=json.loads(win['photos'])
        except (ValueError,TypeError):return ''
        if (type(keys) is list and keys and type(keys[0]) is str and
                re.fullmatch('[0-9a-f]{64}',keys[0]) and re.fullmatch('SCM-[A-F0-9]{12}',win['lot'])):
            return photo_url(win['lot'],keys[0])
        return ''

    def _sources(self,order,wins,origin,seller):
        for raw in order.get('line_items') or ():
            if type(raw) is not dict or raw.get('requires_shipping') is False or raw.get('gift_card'):continue
            sku=orders._text(raw.get('sku'))
            if sku.upper().startswith(_SERVICE):continue
            vid=canonical_id(raw.get('variant_id'))
            pid=canonical_id(raw.get('product_id'))
            win=wins.get(vid)
            partner=self.partners.get(vid)
            source='retail'
            name=orders._text(raw.get('title') or raw.get('name'))
            url=_line_photo(raw)
            if win:
                if (pid and pid!=win['pid']) or (sku and sku!=win['sku']):
                    yield None
                    continue
                pid=win['pid']
                url=self._cover(win) or url
                source='partner' if win['seller'] else 'winner'
                name=win['title']
                if seller and (win['seller'] or 'scm')!=seller:continue
            elif partner and origin:
                item,expected=partner
                if item['cid']!=seller or (pid and pid!=item['pid']) or (sku and sku!=expected):continue
                source='partner'
                name=item['name']
                pid=item['pid']
            if origin and origin!=source:continue
            label=orders._text(raw.get('variant_title'))
            yield (name,'' if label=='Default Title' else label,raw.get('quantity')),url,pid,vid

    def attach(self,api,remote):
        try:
            orders_by_id={canonical_id(o.get('id')):o for o in remote}
            old=(oid for _,oid,_,origin,_,_ in self.groups
                 if origin in ('partner','retail') and oid not in orders_by_id)
            orders_by_id.update(_batch(api,'orders',old,'id,customer_id,customer,line_items'))
            pending={}
            def add(line,url,pid,vid):
                if url:line['image']=url
                elif pid and vid:pending.setdefault(pid,[]).append((line,vid))
            for lines,oid,cid,origin,seller,lot in self.groups:
                wins=self.wins.get((oid,cid),{})
                if origin=='winner':
                    win=next((w for w in wins.values() if w['lot']==lot and not w['seller']),None)
                    if win and len(lines)==1:add(lines[0],self._cover(win),win['pid'],win['variant'])
                    continue
                order=orders_by_id.get(oid)
                if not order or stack.buyer(order)!=cid:continue
                sources=list(self._sources(order,wins,origin,seller))
                if not origin:
                    if len(lines)==len(sources):
                        for line,src in zip(lines,sources):
                            if src:add(line,*src[1:])
                    continue
                # Stack retains names, quantities and option labels only. Do
                # not guess across orders or choose between identical names.
                for line in lines:
                    identity=(line['name'],line['variant'],line['quantity'])
                    matched=[src for src in sources if src and src[0]==identity]
                    if len(matched)==1:add(line,*matched[0][1:])
            if pending:_catalog(api,pending)
        except Exception:
            # A bad optional image or unavailable catalog must never prevent
            # labeling a fully verified parcel or change its reservation.
            pass


def _label(order):
    customer=order.get('customer')
    if type(customer) is not dict:return ''
    default=customer.get('default_address')
    if type(default) is not dict:default={}
    name=' '.join(orders._text(customer.get(k)) for k in ('last_name','first_name')).strip()
    if re.search(r'[<>@0-9]',name):name=''
    digits=re.sub('[^0-9]','',orders._text(customer.get('phone') or default.get('phone')))
    return ' · '.join(x for x in (name[:100],'•••• '+digits[-4:] if len(digits)>=9 else '') if x)


def tracking_url(tracking,carrier=''):
    """Construct only a public SPX tracking link. Never forward a supplied URL."""
    if (type(tracking) is str and re.fullmatch('[A-Za-z0-9][A-Za-z0-9./_-]{2,63}',tracking)
            and (((not carrier or re.fullmatch(r'Sapo(?:\s*Express)?',orders._text(carrier),re.I))
                  and tracking.upper().startswith('SPX')) or
                 re.search(r'\b(?:SPX|Shopee\s*(?:Express|Xpress))\b',orders._text(carrier),re.I))):
        return 'https://spx.vn/track?'+quote(tracking,safe='')
    return ''


def _tracking(order):
    records=order.get('fulfillments')
    if type(records) is not list or len(records)!=1 or type(records[0]) is not dict:return ''
    record=records[0]
    if record.get('status') in ('cancelled','canceled','voided','failure','failed','error'):return ''
    code=orders._text(record.get('tracking_number'))
    codes=record.get('tracking_numbers')
    if codes:
        if type(codes) is not list or len(codes)!=1:return ''
        if code and code!=orders._text(codes[0]):return ''
        code=orders._text(codes[0])
    return code if re.fullmatch('[A-Za-z0-9][A-Za-z0-9./_-]{2,63}',code) else ''


def _carrier(order):
    if not _tracking(order):return ''
    company=orders._text(order['fulfillments'][0].get('tracking_company'))
    return company if re.fullmatch(r'[\w .()-]{2,60}',company) else ''


def customer_history(engine,customer):
    """Read all pages for the verified Sapo ID, independent of current queue page.
    A filtered response may contain unrelated orders. Filter before projecting.
    Never use the display number, phone or name for a join.
    """
    require(type(customer) is str and canonical_id(customer)==customer,'invalid')
    api=engine.provider
    result={}
    seen=set()
    try:
        with api.client() as c:
            params={'customer_id':customer}
            for page in range(1,51):
                batch=api.read(c,'orders.json',limit=PAGE,page=page,**params)['orders']
                if page==1 and batch==[]:
                    # This installation can silently ignore an unsupported filter.
                    params={}
                    batch=api.read(c,'orders.json',limit=PAGE,page=page)['orders']
                require(type(batch) is list and len(batch)<=PAGE,'orders_unavailable')
                scm_notices.observe(engine,batch)
                fresh=set()
                for o in batch:
                    require(type(o) is dict and canonical_id(o.get('id')),'orders_unavailable')
                    oid=str(o['id'])
                    fresh.add(oid)
                    if stack.buyer(o)!=customer or o.get('source_name')!='web':continue
                    require(orders.REQUIRED.issubset(o) and type(o.get('line_items')) is list,'orders_unavailable')
                    projected=_project(o)
                    if oid in result:require(result[oid]==projected,'orders_unavailable')
                    result[oid]=projected
                if not batch or len(batch)<PAGE:return list(result.values()),False
                require(fresh-seen,'orders_unavailable')
                seen.update(fresh)
    except Exception:
        pass
    return list(result.values()),True


def shipment_stage(order):
    """An issued manual fulfillment isn't evidence of pickup or final delivery."""
    if not _tracking(order):return ''
    f=order['fulfillments'][0]
    # Only explicit carrier milestones. Never interpret Sapo success/fulfilled as delivered.
    tags={'in_transit':'transit','out_for_delivery':'transit','picked_up':'transit',
          'delivered':'delivered','returning':'returning','returned':'returned',
          'return_to_sender':'returning','cancelled':'cancelled','canceled':'cancelled'}
    raw=f.get('shipment_status') or f.get('delivery_status') or f.get('status')
    return tags.get(str(raw).strip().lower(),'')


_STAGES = {
    'picked_up':'transit', 'in_transit':'transit', 'in_delivery':'transit',
    'out_for_delivery':'transit', 'delivering':'transit', 'in_transit_to_customer':'transit',
    'delivered':'delivered','returned':'returned','returning':'returning',
    'return_to_sender':'returning', 'cancelled':'cancelled','canceled':'cancelled'
}


def carrier_stage(order):
    """Read-only progress. Never use these additional fields to approve a dispatch."""
    if not _tracking(order):return ''
    f=order['fulfillments'][0]
    if f.get('order_id') is not None and canonical_id(f['order_id'])!=canonical_id(order.get('id')):return ''
    for k in ('shipment_status','delivery_status','shipping_status','tracking_status','status'):
        value=str(f.get(k) or '').strip().lower().replace('-','_')
        if value in _STAGES:return _STAGES[value]
    return ''


_seen_shapes=set()
def _shape(record,level='fulfillment'):
    # Bounded, anonymous adapter diagnostics. No identifiers, addresses, links or payloads.
    import logging
    if not isinstance(record,dict) or len(_seen_shapes)>=12:return
    fields=[]
    for k,v in record.items():
        if not re.fullmatch('[a-z_]{2,44}',k):continue
        if k in ('status','delivery_status','shipping_status','shipment_status','tracking_status','fulfillment_status','fulfillment_service','shipment_type','status_code','delivery_type'):
            if v is not None and re.fullmatch('[a-z_]{2,35}|[0-9]{1,4}',str(v)):
                fields.append(k+'='+str(v));continue
        if level!='order' or re.search('deliver|fulfill|ship|track|pick|carrier|dispatch',k):
            fields.append(k+('+' if v else '-'))
    shape=level+' '+','.join(sorted(fields))
    if shape not in _seen_shapes:
        _seen_shapes.add(shape)
        logging.getLogger(__name__).warning('SCM carrier fields %s',shape)


def _project(order):
    # Ignore all incidental fields returned by Sapo even on the full-page fallback.
    # Do not keep nested customer records, addresses, notes or receipt data.
    row={k:order[k] for k in orders.FIELDS.split(',') if k in order}
    if (label:=offers.marker(order)):row['_offer_tag']=label
    row.update(_stage=carrier_stage(order),gateway=order.get('gateway'),customer_id=stack.buyer(order),_label=_label(order),_tracking=_tracking(order),_carrier=_carrier(order))
    # Retain only whether a cancelled, fully refunded receipt has no live shipment.
    records=order.get('fulfillments')
    if (order.get('cancelled_on') and order.get('financial_status')=='refunded' and not order.get('test')
            and order.get('fulfillment_status','missing') in _OPEN and type(records) is list
            and all(type(f) is dict and f.get('status') in ('cancelled','canceled','voided') for f in records)):
        row['_cancelled_unshipped']=True
    if row['_tracking']:
        if re.fullmatch('SPXVN[A-Z0-9]{8,28}',row['_tracking']):
            _shape(order,'order')
            _shape(order['fulfillments'][0])
            if row['_carrier'].casefold() in ('chuẩn','tiêu chuẩn','standard'):
                row['_carrier']='SPX Express'
        origin=order['fulfillments'][0].get('order_id')
        if origin is not None and canonical_id(origin)!=canonical_id(order.get('id')):
            row.update(_tracking='',_carrier='',_stage='')
    for k in ('refunds','discount_codes','fulfillments'):
        row[k]=bool(order.get(k))
    for k,keys in (('line_items',_LINE),('shipping_lines',_METHOD)):
        values=order.get(k)
        row[k]=[{f:v[f] for f in keys if f in v} if type(v) is dict else None
                for v in values] if type(values) is list else []
        if k=='line_items' and type(values) is list:
            mixed=row.get('_offer_tag') and len(values)>1
            if mixed and not offers.mixed_evidence(order):row['_offer_conflict']=True
            for item,raw in zip(row[k],values):
                # Retain only the amount (or an invalid sentinel), never a
                # discount payload containing a customer's private code.
                if item and mixed:item['total_discount']=offers.mixed_discount(raw)
                if item and (image:=_line_photo(raw)):item['image']=image
    return row


def recent(engine,page=1,*,diagnostics=None):
    """One physical page. The continuation flag is based on the unfiltered feed."""
    require(type(page) is int and 1<=page<=10000,'invalid')
    api=engine.provider
    try:
        with api.client() as c:
            rows=api._find_orders(c,PAGE,page,_FIELDS)
            def complete(batch):
                return bool(batch) and all(orders.REQUIRED.issubset(o) and
                    ('customer' in o or 'customer_id' in o) for o in batch) and any(
                    stack.buyer(o) and o.get('source_name')=='web' and o.get('line_items') for o in batch)
            def measure(label,batch):
                if diagnostics is not None:
                    diagnostics[label]=(len(batch),sum(o.get('source_name')=='web' for o in batch),
                        sum(bool(stack.buyer(o)) for o in batch),sum(bool(o.get('line_items')) for o in batch))
            measure('fields',rows)
            # A 200 with an empty projection is not proof that the shop has no orders.
            # Read the full page with no filter if status=any is silently ignored.
            if not complete(rows):
                try:
                    full=api.read(c,'orders.json',status='any',limit=PAGE,page=page)['orders']
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code not in (400,422):raise
                    full=[]
                measure('all',full)
                if full:rows=full
                if not complete(full):
                    plain=api.read(c,'orders.json',limit=PAGE,page=page)['orders']
                    measure('plain',plain)
                    if plain and (complete(plain) or not rows):rows=plain
        require(type(rows) is list and len(rows)<=PAGE and all(type(o) is dict for o in rows))
        scm_notices.observe(engine,rows)
        result={}
        for row in rows:
            oid=canonical_id(row.get('id'))
            if oid and row.get('source_name')=='web' and stack.buyer(row):
                result.setdefault(oid,_project(row))
        return list(result.values()),len(rows)==PAGE
    except Exception:
        raise Stop('orders_unavailable',503) from None


def _partners(tx):
    # One index per queue transaction. A full verification always constructs a
    # new index including revoked sellers and products published mid-checkout.
    variants={}
    products=set()
    for item in tx.rows("SELECT cid,pid,name,stage,variants FROM scma_partner_product WHERE pid IS NOT NULL"):
        products.add(item['pid'])
        for variant,sku in json.loads(item['variants']).items():
            variants[variant]=(item,sku) if variant not in variants else None
    return products,variants


def _line(tx,line,partners,sellers,seen,delivery,oid):
    variant=canonical_id(line.get('variant_id'))
    pid=canonical_id(line.get('product_id'))
    qty=line.get('quantity')
    sku=orders._text(line.get('sku'))
    require(variant and variant not in seen and type(qty) is int and qty>0 and vnd(line.get('price'))>=0
            and line.get('requires_shipping') is True and not line.get('gift_card')
            and not sku.upper().startswith(_SERVICE),'review')
    seen.add(variant)
    products,variants=partners
    win=tx.one("""SELECT w.pid,w.sku,w.oid,w.collected_at,w.fulfillment,a.cid,i.title
        FROM scma_winpay w JOIN scma_item i ON i.id=w.lot
        LEFT JOIN scma_partner_lot a ON a.lot=w.lot WHERE w.variant=?""",variant)
    seller=None
    if win:
        # Several Stack lots may share one receipt. Only the selected lots
        # must still be uncollected, checked by scm_partner_stack._verify.
        require(scm_winpay.provider_id(win['oid'])==oid and win['fulfillment']==delivery
                and (delivery=='stack' or not win['collected_at']) and win['sku']==sku and variant not in variants
                and (line.get('product_id') is None or pid==win['pid']),'review')
        seller,name=win['cid'],win['title']
    elif variant in variants:
        require(variants[variant],'review')
        item,expected=variants[variant]
        require(item['stage']=='published' and (line.get('product_id') is None or item['pid']==pid)
                and (not sku or expected==sku) and (pid or sku==expected),'review')
        seller,name=item['cid'],item['name']
    else:
        require(pid and pid not in products and not sku.upper().startswith(('SCM-SP-','SCM-SI-','SCM-WIN-'))
                and not tx.one('SELECT 1 FROM scma_winpay WHERE pid=?',pid),'review')
        name=orders._text(line.get('title') or line.get('name') or sku)
    if seller:sellers.add(seller)
    require(name,'review')
    label=orders._text(line.get('variant_title'))
    return dict(name=name,variant='' if label=='Default Title' else label,quantity=qty)


def _check(tx,order,now,row,oid,full):
    delivery=orders._delivery(order)
    require(delivery in ('ship','stack') and order.get('closed_on',True) is None
            and order.get('cancelled_on',True) is None and not order.get('refunds')
            and order.get('fulfillment_status','missing') in _OPEN and not order.get('fulfillments')
            and order.get('financial_status')=='paid','review')
    # A list projection may omit paid_on. Before disclosing a label, a fresh
    # single-order read must supply it or validate a matching bank receipt.
    if full or order.get('paid_on') or order.get('_receipt_at'):
        require(instant(order['created_on'])<=instant(order.get('paid_on') or
                order.get('_receipt_at'))<now+1,'review')
    require(scm_winpay.paid_group_ok(tx,oid,order) and offers.release_ok(tx,order,summary=not full),'review')
    if full or not hasattr(tx,'_shipping_partners'):tx._shipping_partners=_partners(tx)
    seen,sellers=set(),set()
    lines=[]
    subtotal=0
    for line in order['line_items']:
        require(type(line) is dict and not line.get('fulfilled_quantity')
                and line.get('fulfillment_status') in _OPEN
                and line.get('fulfillable_quantity',line.get('quantity'))==line.get('quantity'),'review')
        lines.append(_line(tx,line,tx._shipping_partners,sellers,seen,delivery,oid))
        subtotal+=vnd(line['price'])*line['quantity']
    row['lines']=lines
    fee=vnd(order['shipping_lines'][0].get('price'))
    discount=vnd(order.get('total_discounts',0))
    require(fee>=0 and 0<=discount<=subtotal and subtotal-discount+fee==vnd(order.get('total_price'))>0,'review')
    if delivery=='stack':
        row['state']='waiting' if not full and sellers and not all(
            scm_intake.received(tx,seller,oid) for seller in sellers) else 'held'
        return
    # A method edit must not turn a reserved or already collected Stack into
    # a second, independently shippable order. Include local auction siblings.
    require(not tx.one("""SELECT 1 FROM scma_partner_stack
            WHERE (oid=? OR (oid>=? AND oid<?))
            AND NOT (origin='partner' AND state='sent' AND customer=? AND valid=1) LIMIT 1""",oid,oid+':',oid+';',row['customer']),'review')
    assignments=tx.rows('SELECT cid,delivery FROM scma_partner_dispatch WHERE oid=?',oid)
    require(all(r['delivery']=='ship' and r['cid'] in sellers for r in assignments),'review')
    if sellers:
        if sellers!={r['cid'] for r in assignments} or scm_intake.delivery_status(tx,oid)!='ready':
            row['state']='waiting'
            return
        if full:scm_intake._outbound(tx,oid,order,now)
    row['state']='ready'


def _row(tx,order,now,full):
    if type(order) is not dict:return
    oid=canonical_id(order.get('id'))
    cid=stack.buyer(order)
    created=instant(order.get('created_on'))
    lines=order.get('line_items')
    if (not oid or not cid or not 0<created<now+1 or order.get('source_name')!='web'
            or order.get('currency')!='VND' or order.get('test') or order.get('cancelled_on')
            or order.get('financial_status')=='voided' or type(lines) is not list):return
    direct=scm_direct._marker(tx,oid)
    if direct and (direct['conflict'] or scm_intake.delivery_status(tx,oid)!='sent'):return
    visible=[]
    for line in lines:
        if type(line) is not dict:continue
        sku=orders._text(line.get('sku'))
        if line.get('requires_shipping') is False or sku.upper().startswith(_SERVICE) or line.get('gift_card'):continue
        label=orders._text(line.get('variant_title'))
        qty=line.get('quantity')
        visible.append(dict(name=orders._text(line.get('title') or line.get('name') or sku) or 'Sản phẩm',
                            variant='' if label=='Default Title' else label,
                            quantity=qty if type(qty) is int and qty>0 else 0))
    if not visible:return
    number=str(order.get('name') or order.get('order_number') or '').lstrip('#')
    if not re.fullmatch(r'[a-zA-Z_-]{0,8}[0-9]{1,22}',number):number=oid
    row=dict(id='o'+oid,customer=cid,label=_label(order) if 'customer' in order else order.get('_label',''),
             number='#'+number,created=int(created),kind='stack' if orders._delivery(order)=='stack' else 'ship',
             state='review',lines=visible,tracking='')
    previous=direct or tx.one("""SELECT b.tracking,p.carrier FROM scma_outbound b
                        LEFT JOIN scma_pack p ON p.tracking=b.tracking AND p.customer=?
                          AND p.sent IS NOT NULL WHERE b.oid=?""",cid,oid)
    if previous:
        # An outbound entry or confirmed partner dispatch records a handoff.
        # Sapo 'fulfilled' below is only a lock against a second shipment.
        row.update(state='sent',tracking=previous['tracking'],carrier=previous['carrier'] or '')
        if row['tracking']:row['shipmentPhase']='transit'
    elif order.get('fulfillment_status')=='fulfilled' or order.get('fulfillments'):
        projected=type(order.get('fulfillments')) is bool
        row.update(state='sent' if order.get('fulfillment_status')=='fulfilled' else 'review',
                   tracking=order.get('_tracking','') if projected else _tracking(order),
                   carrier=order.get('_carrier','') if projected else _carrier(order))
    elif order.get('financial_status') in ('pending','unpaid') and not order.get('paid_on'):
        row['state']='unpaid'
    else:
        try:_check(tx,order,now,row,oid,full)
        except Stop:
            if full:raise
            row['state']='review'
    if order.get('financial_status')=='paid':
        row['paid']=True
        note=scm_winpay.approval(tx,oid)
        if note:row.update(paymentApproval=note['reason'],paymentDiscount=note['discount'])
    if not full:
        if row['state']=='review':
            row['reviewReason']=_reason(tx,order,oid)
        elif row['state']=='unpaid':
            from scm_retail_timeout import due
            projected=dict(order,**{k:[] for k in ('refunds','fulfillments') if order.get(k) is False})
            deadline=due(tx,projected,now)
            if deadline:row['paymentDue']=deadline
    return row


def _reason(tx,o,oid):
    if o.get('fulfillments') or o.get('fulfillment_status') not in _OPEN:return 'fulfillment'
    if o.get('financial_status')!='paid' or o.get('refunds'):return 'receipt'
    wins=[l for l in o['line_items'] if isinstance(l,dict) and
          str(l.get('sku') or '').upper().startswith(('SCM-WIN-','SCMA-WIN-'))]
    if wins and not scm_winpay.paid_group_ok(tx,oid,o):
        if o.get('discount_codes') or vnd(o.get('total_discounts',0))>0:return 'discount'
        if tx.one("SELECT 1 FROM scma_winpay WHERE oid=? AND state IN ('review','pending','paid')",oid):
            return 'receipt'
        return 'winner'
    return 'order'


def summary(tx,order,now):
    """Read-only queue entry; missing evidence never opens a label or mutates custody."""
    return _row(tx,order,now,False)


def verify(tx,order,now):
    """Check a fresh scm_direct._read result inside the final local transaction."""
    row=_row(tx,order,now,True)
    require(row and row['kind']=='ship' and row['state']=='ready',
            'ship_waiting' if row and row['state']=='waiting' else 'changed')
    return dict(row,recipient=scm_direct._recipient(order))


def verify_stack(tx,order,now):
    """Authenticate the paid source. Eligibility of each uncollected lot is checked separately."""
    row=_row(tx,order,now,True)
    require(row and row['kind']=='stack' and row['state']=='held','changed')
    return row
