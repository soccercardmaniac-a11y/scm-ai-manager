"""Create isolated Sapo retail listings. No external product selector or price/stock resets."""
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
from html import escape
import json
import re
import secrets
import threading
import time
from urllib.parse import urlsplit
import uuid

from scm_evidence import canonical_id, vnd
from scm_identity import ADMIN, HOST, require, Stop
import scm_partner_stock as stock
import scm_offer_policy as policy

SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_partner_product(
    cid TEXT NOT NULL, opkey TEXT NOT NULL, digest TEXT NOT NULL, token TEXT UNIQUE NOT NULL,
    pid TEXT UNIQUE, name TEXT NOT NULL, price INTEGER NOT NULL, created INTEGER NOT NULL,
    stage TEXT NOT NULL CHECK(stage IN ('reserved','creating','uploading','publishing','published')),
    variants TEXT NOT NULL DEFAULT '{}', receipts TEXT NOT NULL DEFAULT '{}', pending TEXT,
    PRIMARY KEY(cid,opkey)
);
CREATE INDEX IF NOT EXISTS scma_partner_product_by_owner ON scma_partner_product(cid,created);
"""
SHIPPING = 'SCM gom đủ hàng rồi gửi chung. Bạn có thể chọn Keep Stack miễn phí và yêu cầu ship sau.'
NOTICE = SINGLE_NOTICE = SHIPPING
CATEGORIES = ('accessories','sleeves','toploaders','magnetic-holders','slab-accessories','storage-display')
SINGLE_CATEGORIES = ('single-cards','football-cards','basketball-cards','other-sports','non-sports-cards',
                     'autograph','numbered','patch-relic','base-insert','graded-cards')
# A single shop with rate-limited admin APIs. Durable stage + pending guard retries across restarts.
_busy = threading.Lock()


def _role(tx,cid,expected=None):
    from scm_partner import require_partner
    kind=require_partner(tx,cid)['kind']
    require(kind in ('single','supplies') and (expected is None or kind==expected),'forbidden',403)
    return kind


def _kind(token):
    # Legacy tokens consist entirely of hex digits. Prefix new singles at reservation
    # so the saved URL and every retry stay bound to their original permission.
    return 'single' if token.startswith('s-') else 'supplies'


def _alias(token):
    return 'scm-'+_kind(token)+'-'+token.removeprefix('s-')


def _url(row):
    return HOST+'/'+_alias(row['token']) if row['stage']=='published' else None


def list_products(tx,cid):
    from scm_shipping_orders import Pictures
    rows=tx.rows("""SELECT p.pid,p.name,p.price,p.stage,p.token,a.code,o.rev,o.enabled,h.state AS hidden,
                           d.source AS lot,d.photos,d.manual,d.thumb FROM scma_partner_product p
                    LEFT JOIN scma_partner_stock a ON a.token=p.token AND a.cid=p.cid
                    LEFT JOIN scma_catalog_draft d ON d.opkey=p.opkey AND d.cid=p.cid
                    LEFT JOIN scma_retail_hidden h ON h.pid=p.pid
                    LEFT JOIN scma_buy_preference o ON o.rev=(SELECT rev FROM scma_buy_preference
                        WHERE scope='product' AND reference=p.pid ORDER BY rev DESC LIMIT 1)
                    WHERE p.cid=? AND (p.stage='published' OR d.source IS NULL)
                    ORDER BY p.created DESC,p.token LIMIT 200""",cid)
    return [dict(id=r['pid'],name=r['name'],price=r['price'],stage=r['stage'],url=None if r['hidden'] else _url(r),
                 photo=Pictures._cover(r) if r['lot'] and not r['manual'] else '',
                 **({'thumb':r['thumb']} if r['manual'] else {}),
                 visible=bool(r['stage']=='published' and r['hidden'] in (None,'hiding')),
                 visibilityPending=r['hidden'] in ('showing','hiding'),
                 **(dict(allowOffers=r['enabled']!=0,offerVersion=r['rev'] or 0)
                    if r['stage']=='published' and canonical_id(r['pid']) else {}),
                 **({'stockCode':r['code']} if r['code'] else {})) for r in rows]


def attach_covers(api,products):
    """Decorate only authorized retail items, after releasing the ledger lock.

    Converted slabs have their front image locally. Request remaining covers
    in batches from Sapo. A failed image lookup must never block the catalogue.
    """
    from scm_shipping_orders import PAGE,_batch,_photo
    missing={p['id']:p for p in products if p['stage']=='published' and not p['photo'] and not p.get('thumb')
             and canonical_id(p['id'])}
    if not missing or not getattr(api,'client',None):return
    now=time.monotonic()
    live={pid:v for pid,v in getattr(api,'_partner_covers',{}).items() if v[0]>now}
    todo=[pid for pid in missing if pid not in live]
    for start in range(0,len(todo),PAGE):
        batch=todo[start:start+PAGE]
        found=_batch(api,'products',batch,'id,image,images')
        for pid in batch:
            product=found.get(pid,{})
            photo=_photo(product.get('image'),pid)
            images=product.get('images')
            if not photo and type(images) is list:
                first=next((i for i in images if type(i) is dict and str(i.get('position'))=='1'),None)
                photo=_photo(first or (images[0] if images else None),pid)
            live[pid]=(now+(300 if photo else 30),photo)
    # Cache only validated public image URLs. No descriptions or customer data.
    if todo:
        try:api._partner_covers=dict(list(live.items())[-1000:])
        except AttributeError:pass
    for pid,item in missing.items():item['photo']=live[pid][1]


def offer_settings(tx,cid):
    return dict(warehouseOffers=policy.seller_enabled(tx,cid),warehouseOfferVersion=policy.seller_version(tx,cid))


def set_offers(tx,cid,data,now):
    """Use the signed partner as the only warehouse selector. Never accept a seller ID."""
    kind=_role(tx,cid)
    op=data['op']
    product=op=='setProductOffers'
    fields={'op','proof','confirm','version','enabled'}
    if product:fields.add('id')
    require((product or op=='setWarehouseOffers') and data.keys()==fields and data['confirm']==op
            and type(data['enabled']) is bool and type(data['version']) is int and data['version']>=0,'invalid')
    enabled=data['enabled']
    if product:
        pid=data['id']
        require(type(pid) is str and canonical_id(pid),'invalid')
        row=tx.one("SELECT token FROM scma_partner_product WHERE cid=? AND pid=? AND stage='published'",cid,pid)
        require(row and _kind(row['token'])==kind,'forbidden',403)
        require(data['version']==policy.version(tx,pid) and enabled!=policy.enabled(tx,pid),'changed')
        policy.set_product(tx,pid,enabled,cid,now)
        return dict(allowOffers=policy.enabled(tx,pid),offerVersion=policy.version(tx,pid),id=pid)
    require(data['version']==policy.seller_version(tx,cid) and enabled!=policy.seller_enabled(tx,cid),'changed')
    policy.set_seller(tx,cid,enabled,cid,now)
    return offer_settings(tx,cid)


def _digest(values,hashes):
    return hashlib.sha256(json.dumps([values,hashes],sort_keys=True).encode()).hexdigest()


def _validate(data,kind):
    from scm_desk import integer, string, safe_jpeg
    def text(raw,n,empty=False):
        value=string(raw,n,empty)
        require(not re.search(r'(?i)(?:https?\s*:|www\.|://|javascript:|\{[%{])',value),'invalid')
        if n!=2400:
            require(not re.search(r'[<>"\r\n]',value),'invalid')
        return value

    require(type(data) is dict,'invalid')
    fields={'op','proof','confirm','key','name','description','price','compare','grams',
            'variants','category','photos','allowOffers'}
    if kind=='single':fields.add('stockCode')
    require(data.keys()<=fields,'invalid')
    key=data.get('key')
    require(type(key) is str and re.fullmatch('[0-9a-f-]{36}',key),'invalid')
    try:require(str(uuid.UUID(key))==key,'invalid')
    except ValueError:raise Stop('invalid') from None
    variants=data.get('variants')
    require(type(variants) is list and 1<=len(variants)<=10,'invalid')
    cleaned=[]
    for v in variants:
        require(type(v) is dict and v.keys()<={'label','stock'},'invalid')
        label=text(v.get('label',''),80,len(variants)==1)
        cleaned.append(dict(label=label,stock=integer(v.get('stock'),0,100000)))
    require(len({v['label'].casefold() for v in cleaned})==len(cleaned)
            and sum(v['stock'] for v in cleaned)>0,'invalid')
    price=integer(data.get('price'),1,10**9)
    compare=data.get('compare')
    if compare is not None:
        require(type(compare) is int,'invalid')
        if compare:integer(compare,price+1,10**9)
    categories=SINGLE_CATEGORIES if kind=='single' else CATEGORIES
    category=data.get('category',categories[0])
    require(category in categories,'invalid')
    values=dict(name=text(data.get('name'),155),description=text(data.get('description',''),2400,True),
                price=price,compare=compare or None,grams=integer(data.get('grams'),1,50000),
                variants=cleaned,category=category)
    if kind=='single':values['stockCode']=stock.code(data.get('stockCode'))
    # Keep the historical digest when enabled, including retries of old requests.
    require(type(data.get('allowOffers',True)) is bool,'invalid')
    if data.get('allowOffers') is False:values['allowOffers']=False
    photos=data.get('photos')
    require(type(photos) is list and 1<=len(photos)<=4,'photo_count')
    images=[safe_jpeg(p) for p in photos]
    hashes=[hashlib.sha256(raw).hexdigest() for raw in images]
    require(len(set(hashes))==len(hashes),'duplicate_photo')
    return key,values,images,_digest(values,hashes),hashes


def _payload(values,token):
    opts=[]
    kind=_kind(token)
    single=kind=='single'
    sku_prefix='SCM-SI-' if single else 'SCM-SP-'
    alias=_alias(token)
    for n,s in enumerate(values['variants'],1):
        item=dict(sku=sku_prefix+token.removeprefix('s-').upper()+'-'+str(n),price=values['price'],
                  inventory_quantity=s['stock'],inventory_management='bizweb',inventory_policy='deny',
                  requires_shipping=True,grams=values['grams'],weight=values['grams'],weight_unit='g')
        if values['compare']:item['compare_at_price']=values['compare']
        if s['label']:item['option1']=s['label']
        opts.append(item)
    html='<p>'+'<br>'.join(escape(line) for line in values['description'].splitlines())+'</p>'
    html+='<p><strong>'+(SINGLE_NOTICE if single else NOTICE)+'</strong></p>'
    product=dict(name=values['name'],alias=alias,content=html,
                 vendor='SCM Hobby Store',product_type='Thẻ lẻ' if single else 'Supplies',
                 tags='scm-'+kind+', '+alias,
                 published_on=None,variants=opts)
    if 'option1' in opts[0]:product['options']=[dict(name='Phân loại')]
    return product


def _readback(p,product,visible=False):
    require(p.get('name')==product['name'] and p.get('alias')==product['alias']
            and set(product['tags'].split(', ')) <= {x.strip() for x in str(p.get('tags','')).split(',')},'review')
    variants=p.get('variants')
    expected={v['sku']:v for v in product['variants']}
    require(type(variants) is list and len(variants)==len(expected),'review')
    mapping={}
    for v in variants:
        sku=v.get('sku')
        item=expected.pop(sku,None)
        vid=canonical_id(v.get('id'))
        require(item and vid and vid not in mapping and vnd(v.get('price'))==item['price']
                and v.get('inventory_management')=='bizweb' and v.get('inventory_policy')=='deny'
                and v.get('requires_shipping') is True and vnd(v.get('grams'))==item['grams']
                and ('option1' not in item or v.get('option1')==item['option1'])
                and ('compare_at_price' not in item or vnd(v.get('compare_at_price'))==item['compare_at_price'])
                and (visible or vnd(v.get('inventory_quantity'))==item['inventory_quantity']),'review')
        mapping[vid]=sku
    return mapping


def _pages(provider,c,resource,**args):
    seen=set()
    for page in range(1,201):
        rows=provider.read(c,resource+'.json',limit=100,page=page,**args).get(resource)
        require(type(rows) is list,'review')
        if not rows:return
        for obj in rows:
            k=canonical_id(obj.get('id'))
            require(k and k not in seen,'review')
            seen.add(k)
            yield obj
        # Do not assume providers use our requested page size.
    raise Stop('review')


def _collections(provider,c):
    # Alias allow-list, excluding hidden and ambiguous collections. Never disclose
    # other Sapo catalog metadata, even in an owner-facing readiness report.
    matches={alias:[] for alias in CATEGORIES+SINGLE_CATEGORIES}
    for item in _pages(provider,c,'custom_collections'):
        alias=item.get('alias')
        if alias in matches:matches[alias].append(item)
    return {alias:rows[0] for alias,rows in matches.items()
            if len(rows)==1 and rows[0].get('published_on',True)}


def preflight(provider):
    """GET-only startup check. This does not establish write or QR capability."""
    try:
        with provider.client() as c:
            collections=_collections(provider,c)
    except Exception:
        return dict(state='unavailable',available=[],missing=list(CATEGORIES),singles=[])
    missing=[x for x in CATEGORIES if x not in collections]
    status='unavailable' if 'accessories' not in collections else 'partial' if missing else 'verified'
    singles=[x for x in SINGLE_CATEGORIES if x in collections] if 'single-cards' in collections else []
    return dict(state=status,available=[x for x in CATEGORIES if x in collections],missing=missing,
                singles=singles)


def _reserve(db,cid,key,values,digest,kind,hashes,*,draft_version=None):
    import scm_stock_drafts as drafts
    with db.tx() as tx:
        _role(tx,cid,kind)
        draft=drafts.by_key(tx,key)
        if draft or draft_version is not None:
            require(draft and kind=='single' and draft['cid']==cid and draft['rev']==draft_version
                    and draft['price']==values['price'] and draft['code']==values['stockCode']
                    and json.loads(draft['photos'])==hashes,'changed')
            if draft['manual']:
                require(draft['price'] and values==drafts._values(draft) and digest==_digest(values,hashes),'changed')
                drafts._private_images(tx,draft)
            else:drafts._evidence(tx,draft['source'])
        row=tx.one('SELECT * FROM scma_partner_product WHERE cid=? AND opkey=?',cid,key)
        if row:
            require(_kind(row['token'])==kind,'forbidden',403)
            # A pre-code request may have reached Sapo. Bind the new code once,
            # only for an exact replay of the original payload and image bytes.
            if kind=='single' and row['digest']!=digest:
                previous={k:v for k,v in values.items() if k!='stockCode'}
                require(row['digest']==_digest(previous,hashes) and not tx.one(
                    'SELECT 1 FROM scma_partner_stock WHERE token=?',row['token']),'duplicate')
                stock.reserve_product(tx,cid,row['token'],values['stockCode'],row['name'],hashes)
                tx.do('UPDATE scma_partner_product SET digest=? WHERE token=?',digest,row['token'])
                row['digest']=digest
            require(row['digest']==digest,'duplicate')
            return row
        token=('s-' if kind=='single' else '')+secrets.token_hex(10)
        tx.do("""INSERT INTO scma_partner_product(cid,opkey,digest,token,name,price,created,stage)
                 VALUES(?,?,?,?,?,?,?,'reserved')""",cid,key,digest,token,values['name'],values['price'],db.now())
        if kind=='single':
            stock.reserve_product(tx,cid,token,values['stockCode'],values['name'],hashes)
        return tx.one('SELECT * FROM scma_partner_product WHERE token=?',token)


def _advance(db,row,*,disable_offers_by=None,**changes):
    """Persist intent before any request. Never keep SQLite locked across the network."""
    with db.tx() as tx:
        _role(tx,row['cid'],_kind(row['token']))
        current=tx.one('SELECT * FROM scma_partner_product WHERE token=?',row['token'])
        require(current==row,'review')
        if changes.get('stage')=='creating' and _kind(row['token'])=='single':
            stock.check_product(tx,row)
        if changes.get('stage')=='publishing':
            from scm_stock_drafts import product_checks
            product_checks(tx,row)
        nextrow=dict(row,**changes)
        tx.do("""UPDATE scma_partner_product SET stage=?,pid=?,variants=?,receipts=?,pending=?
                 WHERE token=?""",nextrow['stage'],nextrow['pid'],nextrow['variants'],
              nextrow['receipts'],nextrow['pending'],row['token'])
        if disable_offers_by is not None:
            require(nextrow['stage']=='published' and canonical_id(nextrow['pid']),'review')
            policy.set_product(tx,nextrow['pid'],False,disable_offers_by,db.now())
    row.update(changes)


def _write(db,row,c,method,path,body):
    # Neither a URL from the form nor a URL from a Sapo response can receive the admin credentials.
    require((method=='POST' and (path in ('products.json','collects.json') or
             path=='products/'+str(row['pid'])+'/images.json')) or
            (method=='PUT' and path=='products/'+str(row['pid'])+'.json'),'invalid')
    time.sleep(.4)
    with db.tx() as tx:_role(tx,row['cid'],_kind(row['token']))
    response=c.request(method,ADMIN+path,json=body)
    response.raise_for_status()
    return response


_transfers = {}
_transfer_lock = threading.Lock()


def transfer_photo(ticket,key):
    """Read a single in-flight JPEG. There is no lookup by draft, seller, or product."""
    if not re.fullmatch('[a-f0-9]{64}',ticket) or not re.fullmatch('[a-f0-9]{64}',key):
        return None
    with _transfer_lock:
        entry = _transfers.get(ticket)
        if entry and entry[0] > time.monotonic() and entry[1] == key:
            return entry[2]
    return None


@contextmanager
def transfer_source(key,photo):
    """Give Sapo a short-lived source for just the requested side, never a public archive."""
    from scm_desk import SERVICE
    require(hashlib.sha256(photo).hexdigest()==key,'catalog_image')
    ticket = secrets.token_hex(32)
    src = SERVICE+'/import-photo/'+ticket+'/'+key+'.jpg'
    with _transfer_lock:
        _transfers[ticket] = (time.monotonic()+90,key,photo)
    try:
        yield src
    finally:
        with _transfer_lock:
            _transfers.pop(ticket,None)


def _send_private_photo(db,row,c,path,key,photo):
    with transfer_source(key,photo) as src:
        return _write(db,row,c,'POST',path,dict(image=dict(src=src)))


def _slab_images(db,row,images):
    """Only validated stored photos can be used as a source for Sapo."""
    from scm_desk import photo_bytes,photo_url
    from scm_stock_drafts import by_key
    with db.tx() as tx:
        d=by_key(tx,row['opkey'])
    if not d:return []
    keys=json.loads(d['photos'])
    require(d['cid']==row['cid'] and _kind(row['token'])=='single' and 1<=len(images)<=4
            and keys==[hashlib.sha256(raw).hexdigest() for raw in images]
            and len(set(keys))==len(keys),'catalog_image')
    if d['manual']:
        from scm_stock_drafts import _private_images
        with db.tx() as tx:
            require(len(images)==2 and _private_images(tx,d)==images,'catalog_image')
        # No permanent URL. Create a short-lived transfer only at the actual POST.
        return [(key,None) for key in keys]
    sources=[]
    for raw,key in zip(images,keys):
        require(raw.startswith(b'\xff\xd8') and photo_bytes(db,d['source'],key,True)==raw,'catalog_image')
        sources.append((key,photo_url(d['source'],key)))
    return sources


def _image_io(operation,request):
    """Never leak URLs, credentials or provider response bodies to the logs."""
    try:return request()
    except Stop:raise
    except Exception as exc:
        status=getattr(getattr(exc,'response',None),'status_code',None)
        status=status if type(status) is int and 100<=status<=599 else 0
        print('SCM CATALOG IMAGE',operation,status,flush=True)
        if operation!='read' and 400<=status<500 and status!=408:
            return status
        raise Stop('image_pending') from None


def _publish_images(db,provider,c,row,product,images,sources):
    pid=row['pid']
    path='products/'+pid+'/images.json'
    receipts=json.loads(row['receipts'])
    private=bool(sources and sources[0][1] is None)

    def save_receipts(updates):
        if updates!=receipts:
            _advance(db,row,receipts=json.dumps(updates))
            receipts.update(updates)

    def image_count():
        response=_image_io('read',lambda:provider.read(c,path,limit=100))
        rows=response.get('images') if type(response) is dict else None
        require(type(rows) is list and len(rows)<=len(images)
                and all(type(img) is dict and str(img.get('position')) in ('1','2','3','4')
                        for img in rows),'catalog_image')
        seen=set()
        checked=dict(receipts)
        for n,img in enumerate(sorted(rows,key=lambda o:int(o['position'])),1):
            src=img.get('src')
            require(isinstance(src,str) and src,'catalog_image')
            name=urlsplit(src).path.rsplit('/',1)[-1].lower()
            image_id=canonical_id(img.get('id'))
            receipt=receipts.get(str(n))
            # A response lost after the POST may still be recovered by a
            # product-specific GET with the exact filename or source hash.
            known=name.startswith(product['alias']+'-'+str(n)+'.') or (
                sources and name.startswith(sources[n-1][0]))
            require(name and image_id and image_id not in seen and str(img['position'])==str(n)
                    and canonical_id(img.get('product_id',pid))==pid and
                    (receipt==image_id if receipt else known),'catalog_image')
            seen.add(image_id)
            checked[str(n)]=image_id
        save_receipts(checked)
        return len(rows)

    count=image_count()
    for n,photo in enumerate(images,1):
        suffix='image-'+str(n)
        src_marker='src-'+suffix
        attachment_marker='attachment-'+suffix
        rejected='rejected-'+suffix
        # The previous private uploader recorded a definitive failed attachment
        # as rejected-image-N. Never repeat a POST whose outcome is uncertain.
        legacy=bool(sources and row['pending']==(rejected if private else suffix))
        source_rejected='rejected-src-'+suffix
        if count<n and legacy:
            # The legacy uploader only used attachments. Require two GETs
            # showing an empty slot before a single switch to URL import.
            require(row['stage']=='uploading' and count==n-1 and not receipts.get(str(n)),'image_pending')
            count=image_count()
        if count<n:
            require(row['pending']!=source_rejected and (legacy or row['pending']!=rejected),'catalog_image')
            require(row['stage']=='uploading' and count==n-1 and not receipts.get(str(n))
                    and (not row['pending'] or legacy),'image_pending')
            methods=[]
            if private:
                methods.append((src_marker,None))
            elif sources:
                methods.append((src_marker,dict(src=sources[n-1][1])))
            if not legacy and not private:
                methods.append((attachment_marker,dict(attachment=base64.b64encode(photo).decode('ascii'),
                                filename=product['alias']+'-'+str(n)+'.jpg',position=n)))
            for marker,payload in methods:
                _advance(db,row,pending=marker)
                operation='src' if marker==src_marker else 'attachment'
                if private:
                    response=_image_io('private-src',lambda:_send_private_photo(db,row,c,path,sources[n-1][0],photo))
                else:
                    response=_image_io(operation,lambda:_write(db,row,c,'POST',path,dict(image=payload)))
                if type(response) is int:
                    if response==429:
                        # The request was explicitly rate-limited. Keep the legacy
                        # guard intact, and require fresh readback on a later call.
                        _advance(db,row,pending=suffix if legacy and not private else None)
                        raise Stop('image_pending')
                    count=image_count()
                    if count==n:break
                    require(count==n-1 and not receipts.get(str(n)),'image_pending')
                    # Never try a second transport after an ambiguous write.
                    if response==422 and marker==src_marker and not legacy and not private:continue
                    _advance(db,row,pending=source_rejected if private else rejected)
                    raise Stop('catalog_image')
                try:uploaded=response.json().get('image') or {}
                except (ValueError,AttributeError):uploaded={}
                require(type(uploaded) is dict and canonical_id(uploaded.get('product_id',pid))==pid
                        and str(uploaded.get('position',n))==str(n),'catalog_image')
                image_id=canonical_id(uploaded.get('id'))
                if image_id:
                    require(image_id not in receipts.values(),'catalog_image')
                    save_receipts({**receipts,str(n):image_id})
                count=image_count()
                require(count==n,'image_pending')
                break
        if row['pending'] in (suffix,src_marker,attachment_marker,rejected,source_rejected):
            require(count>=n and receipts.get(str(n)),'image_pending')
            _advance(db,row,pending=None)
    return image_count


def _create_product(db,row,c,product):
    try:
        response=_write(db,row,c,'POST','products.json',{'product':product})
        return canonical_id(response.json()['product']['id'])
    except Stop:raise
    except Exception as exc:
        res=getattr(exc,'response',None)
        status=getattr(res,'status_code',None)
        status=status if type(status) is int and 100<=status<=599 else 0
        allowed={'base','product','name','alias','content','variants','tags','product_type','sku',
                 'weight','weight_unit','grams','price','inventory_quantity','inventory_management'}
        try:
            errors=res.json().get('errors')
            fields=sorted(allowed.intersection(errors)) if type(errors) is dict else []
        except Exception:fields=[]
        print('SCM CATALOG',json.dumps(dict(operation='create',status=status,fields=fields)),flush=True)
        # An explicit quota rejection is the only safe reason to allow a new POST.
        if status==429:_advance(db,row,stage='reserved')
        raise Stop('service',503) from None


def _publish(db,provider,c,row,values,images,*,actor=None):
    product=_payload(values,row['token'])
    sources=_slab_images(db,row,images)
    single=_kind(row['token'])=='single'
    aliases={'single-cards' if single else 'accessories',values['category']}
    available=_collections(provider,c)
    require(aliases<=available.keys(),'review')
    collections=[available[a] for a in aliases]

    creating_now=row['stage']=='reserved'
    if creating_now:
        # Never adopt a product that was present before this request.
        for existing in _pages(provider,c,'products'):
            require(existing.get('alias')!=product['alias'] and
                    (single or str(existing.get('name','')).casefold()!=product['name'].casefold()),'duplicate')
        _advance(db,row,stage='creating')
        pid=_create_product(db,row,c,product)
    elif row['stage']=='creating' and not row['pid']:
        # Ambiguous POST: only reconcile the recorded unpredictable marker, never repeat creation.
        candidates=[p for p in _pages(provider,c,'products') if p.get('alias')==product['alias']]
        require(len(candidates)==1,'review')
        pid=canonical_id(candidates[0]['id'])
    else:
        pid=canonical_id(row['pid'])
    require(pid,'review')
    if creating_now:
        _advance(db,row,pid=pid)
    path='products/'+pid

    def inspect():
        p=provider.read(c,path+'.json')['product']
        require(canonical_id(p.get('id'))==pid,'review')
        visible=bool(p.get('published_on'))
        mapping=_readback(p,product,visible)
        if row['stage']=='creating':
            _advance(db,row,pid=pid,variants=json.dumps(mapping,sort_keys=True),stage='uploading')
        require(mapping==json.loads(row['variants']),'review')
        if visible and row['stage']!='publishing':
            # Unexpected publication by Sapo. Only hide the exact new item we just created.
            if creating_now and not row['pending'] and not json.loads(row['receipts']):
                _write(db,row,c,'PUT',path+'.json',dict(product=dict(id=int(pid),published_on=None)))
            raise Stop('review')
        return visible

    visible=inspect()
    image_count=_publish_images(db,provider,c,row,product,images,sources)

    def linked(collection):
        return any(canonical_id(e.get('product_id'))==pid and canonical_id(e.get('collection_id'))==collection
                   for e in _pages(provider,c,'collects',product_id=int(pid),collection_id=int(collection)))

    for coll in sorted(collections,key=lambda x:x['alias']):
        collection=canonical_id(coll['id'])
        pending='link-'+collection
        if not linked(collection):
            require(row['stage']=='uploading' and not row['pending'],'review')
            _advance(db,row,pending=pending)
            _write(db,row,c,'POST','collects.json',dict(collect=dict(product_id=int(pid),collection_id=int(collection))))
            require(linked(collection),'review')
        if row['pending']==pending:_advance(db,row,pending=None)
    require(not row['pending'] and image_count()==len(images),'review')
    if not visible:
        require(row['stage'] in ('uploading','publishing') and not inspect(),'review')
        _advance(db,row,stage='publishing')
        stamp=datetime.fromtimestamp(db.now(),timezone.utc).isoformat(timespec='seconds')
        _write(db,row,c,'PUT',path+'.json',dict(product=dict(id=int(pid),published_on=stamp)))
        require(inspect(),'review')
    disable_by=(actor or row['cid']) if values.get('allowOffers') is False else None
    _advance(db,row,stage='published',disable_offers_by=disable_by)


def create(engine,cid,data,*,actor=None):
    db=engine.db
    with db.tx() as tx:kind=_role(tx,cid)
    key,values,images,digest,hashes=_validate(data,kind)
    require(_busy.acquire(blocking=False),'service',503)
    try:
        row=_reserve(db,cid,key,values,digest,kind,hashes)
        if row['stage']!='published':
            with engine.provider.client() as c:
                _publish(db,engine.provider,c,row,values,images,actor=actor)
        return dict(id=row['pid'],published=True,url=_url(row))
    except Stop:
        raise
    except Exception:
        raise Stop('service',503) from None
    finally:
        _busy.release()
