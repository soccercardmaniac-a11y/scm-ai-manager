"""Create isolated Sapo retail listings. No external product selector or price/stock resets."""
import base64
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
NOTICE = ('Gửi từ kho Supplies. Nếu đơn có hàng ở cả hai kho, bạn thanh toán một lần và nhận hai kiện riêng. '
          'Phí giao hàng tính theo đơn.')
CATEGORIES = ('accessories','sleeves','toploaders','magnetic-holders','slab-accessories','storage-display')
# A single shop with rate-limited admin APIs. Durable stage + pending guard retries across restarts.
_busy = threading.Lock()


def _role(tx,cid):
    from scm_partner import require_partner
    require_partner(tx,cid)


def _url(row):
    return HOST+'/scm-supplies-'+row['token'] if row['stage']=='published' else None


def list_products(tx,cid):
    rows=tx.rows("""SELECT pid,name,price,stage,token FROM scma_partner_product
                    WHERE cid=? ORDER BY created DESC,token LIMIT 200""",cid)
    return [dict(id=r['pid'],name=r['name'],price=r['price'],stage=r['stage'],url=_url(r)) for r in rows]


def _validate(data):
    from scm_desk import integer, string, safe_jpeg
    def text(raw,n,empty=False):
        value=string(raw,n,empty)
        require(not re.search(r'(?i)(?:https?\s*:|www\.|://|javascript:|\{[%{])',value),'invalid')
        if n!=2400:
            require(not re.search(r'[<>"\r\n]',value),'invalid')
        return value

    require(type(data) is dict,'invalid')
    require(not data.keys() & {'id','pid','product_id','variant_id','alias','sku','url','src',
                               'collection_id','tags','published_on','owner','cid'},'invalid')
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
    category=data.get('category','accessories')
    require(category in CATEGORIES,'invalid')
    values=dict(name=text(data.get('name'),155),description=text(data.get('description',''),2400,True),
                price=price,compare=compare or None,grams=integer(data.get('grams'),1,50000),
                variants=cleaned,category=category)
    photos=data.get('photos')
    require(type(photos) is list and 1<=len(photos)<=4,'photo_count')
    images=[safe_jpeg(p) for p in photos]
    hashes=[hashlib.sha256(raw).hexdigest() for raw in images]
    require(len(set(hashes))==len(hashes),'duplicate_photo')
    digest=hashlib.sha256(json.dumps([values,hashes],sort_keys=True).encode()).hexdigest()
    return key,values,images,digest


def _payload(values,token):
    opts=[]
    for n,s in enumerate(values['variants'],1):
        item=dict(sku='SCM-SP-'+token.upper()+'-'+str(n),price=values['price'],
                  inventory_quantity=s['stock'],inventory_management='bizweb',inventory_policy='deny',
                  requires_shipping=True,grams=values['grams'],weight=values['grams'],weight_unit='g')
        if values['compare']:item['compare_at_price']=values['compare']
        if s['label']:item['option1']=s['label']
        opts.append(item)
    html='<p>'+'<br>'.join(escape(line) for line in values['description'].splitlines())+'</p>'
    html+='<p><strong>'+NOTICE+'</strong></p>'
    product=dict(name=values['name'],alias='scm-supplies-'+token,content=html,
                 vendor='SCM Hobby Store',product_type='Supplies',tags='scm-partner-supplies, scm-supplies-'+token,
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
    matches={alias:[] for alias in CATEGORIES}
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
        return dict(state='unavailable',available=[],missing=list(CATEGORIES))
    missing=[x for x in CATEGORIES if x not in collections]
    status='unavailable' if 'accessories' not in collections else 'partial' if missing else 'verified'
    return dict(state=status,available=list(collections),missing=missing)


def _reserve(db,cid,key,values,digest):
    with db.tx() as tx:
        _role(tx,cid)
        row=tx.one('SELECT * FROM scma_partner_product WHERE cid=? AND opkey=?',cid,key)
        if row:
            require(row['digest']==digest,'duplicate')
            return row
        token=secrets.token_hex(10)
        tx.do("""INSERT INTO scma_partner_product(cid,opkey,digest,token,name,price,created,stage)
                 VALUES(?,?,?,?,?,?,?,'reserved')""",cid,key,digest,token,values['name'],values['price'],db.now())
        return tx.one('SELECT * FROM scma_partner_product WHERE token=?',token)


def _advance(db,row,**changes):
    """Persist intent before any request. Never keep SQLite locked across the network."""
    with db.tx() as tx:
        _role(tx,row['cid'])
        current=tx.one('SELECT * FROM scma_partner_product WHERE token=?',row['token'])
        require(current==row,'review')
        nextrow=dict(row,**changes)
        tx.do("""UPDATE scma_partner_product SET stage=?,pid=?,variants=?,receipts=?,pending=?
                 WHERE token=?""",nextrow['stage'],nextrow['pid'],nextrow['variants'],
              nextrow['receipts'],nextrow['pending'],row['token'])
    row.update(changes)


def _write(db,row,c,method,path,body):
    # Neither a URL from the form nor a URL from a Sapo response can receive the admin credentials.
    require((method=='POST' and (path in ('products.json','collects.json') or
             path=='products/'+str(row['pid'])+'/images.json')) or
            (method=='PUT' and path=='products/'+str(row['pid'])+'.json'),'invalid')
    time.sleep(.4)
    with db.tx() as tx:_role(tx,row['cid'])
    response=c.request(method,ADMIN+path,json=body)
    response.raise_for_status()
    return response


def _publish(db,provider,c,row,values,images):
    product=_payload(values,row['token'])
    aliases={'accessories',values['category']}
    available=_collections(provider,c)
    require(aliases<=available.keys(),'review')
    collections=[available[a] for a in aliases]

    creating_now=row['stage']=='reserved'
    if creating_now:
        # Never adopt a product that was present before this request.
        for existing in _pages(provider,c,'products'):
            require(existing.get('alias')!=product['alias'] and
                    str(existing.get('name','')).casefold()!=product['name'].casefold(),'duplicate')
        _advance(db,row,stage='creating')
        response=_write(db,row,c,'POST','products.json',{'product':product})
        pid=canonical_id(response.json()['product']['id'])
    elif row['stage']=='creating':
        # Ambiguous POST: only reconcile the recorded unpredictable marker, never repeat creation.
        candidates=[p for p in _pages(provider,c,'products') if p.get('alias')==product['alias']]
        require(len(candidates)==1,'review')
        pid=canonical_id(candidates[0]['id'])
    else:
        pid=canonical_id(row['pid'])
    require(pid,'review')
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
    receipts=json.loads(row['receipts'])
    def image_count():
        rows=provider.read(c,path+'/images.json',limit=100).get('images')
        require(type(rows) is list and len(rows)<=len(images),'review')
        seen=set()
        for n,img in enumerate(sorted(rows,key=lambda o:o['position']),1):
            name=urlsplit(img.get('src','')).path.rsplit('/',1)[-1].lower()
            image_id=canonical_id(img.get('id'))
            receipt=receipts.get(str(n))
            require(name and image_id and image_id not in seen and str(img['position'])==str(n)
                    and canonical_id(img.get('product_id',pid))==pid
                    and (receipt==image_id if receipt else name.startswith(product['alias']+'-'+str(n)+'.')),'review')
            seen.add(image_id)
        return len(rows)

    count=image_count()
    for n,photo in enumerate(images,1):
        pending='image-'+str(n)
        if count<n:
            require(row['stage']=='uploading' and not row['pending'] and count==n-1,'review')
            _advance(db,row,pending=pending)
            payload=dict(attachment=base64.b64encode(photo).decode('ascii'),
                         filename=product['alias']+'-'+str(n)+'.jpg',position=n)
            response=_write(db,row,c,'POST',path+'/images.json',{'image':payload})
            # Some Sapo stores rename attachment filenames. An exact response ID plus
            # the product-specific GET is more reliable than guessing the CDN path.
            uploaded=response.json().get('image') or {}
            image_id=canonical_id(uploaded.get('id'))
            require(canonical_id(uploaded.get('product_id',pid))==pid,'review')
            if image_id:
                receipts[str(n)]=image_id
                _advance(db,row,receipts=json.dumps(receipts))
            count=image_count()
            require(count==n,'review')
        if row['pending']==pending:_advance(db,row,pending=None)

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
        require(row['stage']=='uploading' and not inspect(),'review')
        _advance(db,row,stage='publishing')
        stamp=datetime.fromtimestamp(db.now(),timezone.utc).isoformat(timespec='seconds')
        _write(db,row,c,'PUT',path+'.json',dict(product=dict(id=int(pid),published_on=stamp)))
        require(inspect(),'review')
    _advance(db,row,stage='published')


def create(engine,cid,data):
    db=engine.db
    with db.tx() as tx:_role(tx,cid)
    key,values,images,digest=_validate(data)
    require(_busy.acquire(blocking=False),'service',503)
    try:
        row=_reserve(db,cid,key,values,digest)
        if row['stage']!='published':
            with engine.provider.client() as c:
                _publish(db,engine.provider,c,row,values,images)
        return dict(id=row['pid'],published=True,url=_url(row))
    except Stop:
        raise
    except Exception:
        raise Stop('service',503) from None
    finally:
        _busy.release()
