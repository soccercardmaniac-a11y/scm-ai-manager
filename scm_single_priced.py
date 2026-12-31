"""Owner-approved new SCM singles only. Never edit stock or adopt an existing product."""
import base64
from contextlib import nullcontext
from datetime import datetime, timezone
import hashlib
import httpx
from html import escape, unescape
import re
import time
import unicodedata

import scm_desk as desk
import scm_mcp_catalog as catalog
import scm_partner_catalog as partner
from scm_partner_stock import _key
import scm_retail_filter as retail
from scm_single_import import _text
from scm_identity import ADMIN, HOST, require, Stop
from scm_evidence import canonical_id

OP = 'single_priced'
MAX_BATCH = 8
CATEGORIES = ('single-cards','autograph','patch-relic','insert','numbered','case-hit',
              'parallel','graded-cards','base','football-cards','basketball-cards',
              'other-sports','non-sports-cards')
HEADER = 'Thời gian giao hàng dự kiến 3–7 ngày'
FOOTER = ('Vui lòng xem ảnh hai mặt để kiểm tra tình trạng thẻ và liên hệ SCM qua '
          '0924 225 621 để xác nhận còn thẻ và thời gian nhận dự kiến trước khi thanh toán.')
SKU = re.compile(r'SCM-(?:M4|R7)-(?!0000)[0-9]{4}')
# Only original public product images. Do not permit arbitrary hosts, redirects
# in query strings, credentials or source marketplace listing links.
ALI = re.compile(r'(https://img\.alicdn\.com/(?:bao/uploaded|imgextra)/i[1-4]/(?:[0-9]{1,24}/)?'
                 r'[A-Za-z0-9][A-Za-z0-9_!-]{1,200}\.(?:jpe?g|png|webp))'
                 r'(?:_(?:[0-9]{1,5}x[0-9]{1,5})?(?:[qQ][0-9]{1,3})?\.jpg)?(?:_\.webp)?')
SAPO = re.compile(r'https://bizweb\.dktcdn\.net/100/731/089/products/'
                  r'[A-Za-z0-9][A-Za-z0-9_.-]{0,238}\.(?:jpe?g|png|webp)(?:\?v=[0-9]{1,20})?')


def preview_photo(src):
    """Read only a reviewed public product image when browser canvas needs CORS."""
    require(type(src) is str and (ALI.fullmatch(src) or SAPO.fullmatch(src)), 'photo')
    # No Sapo client, cookies, authorization, redirects, or arbitrary destinations.
    cap=6*1024*1024
    raw=bytearray()
    try:
        deadline=time.monotonic()+14
        with httpx.stream('GET',src,headers={'Accept-Encoding':'identity'},
                          follow_redirects=False,timeout=7.0,trust_env=False) as res:
            require(res.status_code==200 and res.headers.get('content-encoding','identity')=='identity','photo')
            require(int(res.headers.get('content-length','0'))<=cap,'photo_bytes')
            for chunk in res.iter_raw(65536):
                require(len(raw)+len(chunk)<=cap and time.monotonic()<=deadline,'photo_bytes')
                raw.extend(chunk)
    except Stop:
        raise
    except Exception:
        raise Stop('photo') from None
    if raw.startswith(b'\xff\xd8\xff'):fmt='jpeg'
    elif raw.startswith(b'\x89PNG\r\n\x1a\n'):fmt='png'
    elif raw[:4]==b'RIFF' and raw[8:12]==b'WEBP':fmt='webp'
    else:raise Stop('photo')
    return dict(src='data:image/'+fmt+';base64,'+base64.b64encode(raw).decode('ascii'))


def reviewed_images(pairs,count):
    """Only the signed owner can add canvas output at approval. Never mutate the source plan."""
    require(type(pairs) is list and len(pairs)==count and 1<=count<=MAX_BATCH,'photo_count')
    result=[]
    total=0
    for pair in pairs:
        require(type(pair) is list and len(pair)==2,'photo_count')
        images=[desk.safe_jpeg(value) if value is not None else None for value in pair]
        require(images[0] is None or images[0]!=images[1],'duplicate_photo')
        total+=sum(len(raw) for raw in images if raw)
        require(total<=2220000,'photo_bytes')
        result.append(images)
    return result


def _alias(title, sku):
    folded = title.casefold().translate(str.maketrans({'đ':'d','ø':'o','ł':'l','æ':'ae','œ':'oe'}))
    plain = unicodedata.normalize('NFKD', folded)
    slug = re.sub('[^a-z0-9]+', '-', plain.encode('ascii', 'ignore').decode()).strip('-')
    return slug[:209-len(sku)].rstrip('-')+'-'+sku.lower() if slug else sku.lower()


def _keys(item):
    def photo_id(src):
        match = ALI.fullmatch(src)
        return match[1] if match else src.partition('?')[0]
    return [('sku', item['sku']), ('name', _key(item['name'])),
            *(('photo', photo_id(src)) for src in item['photos'])]


def prepare(params):
    """Strict local validation also runs before staging an anonymous request."""
    require(type(params) is dict and params.keys() == {'published', 'items'}
            and type(params['published']) is bool and type(params['items']) is list
            and 1 <= len(params['items']) <= MAX_BATCH, 'invalid')
    seen, items = set(), []
    for row in params['items']:
        require(type(row) is dict and row.keys() - {'brand'} == {'sku','name','description','price','tags','photos'})
        sku, tags, photos = row['sku'], row['tags'], row['photos']
        require(type(sku) is str and SKU.fullmatch(sku), 'stock_code')
        name, description = _text(row['name'], 155), _text(row['description'], 550)
        brand = _text(row.get('brand','SCM Hobby Store'),80)
        alias = _alias(name, sku)
        require(not re.search(r'goofish\.com|alicdn\.com|xianyu|闲鱼|\bpre[- ]?order\b',
                              ' '.join((name,description,brand)),re.I))
        require(_key(name) and not any(retail._private(v) for v in (name, alias, description, brand))
                and not alias.startswith(('scm-single-', 'scm-supplies-', 'scm-offer-')), 'invalid')
        require(type(tags) is list and len(tags) <= 6 and all(t in CATEGORIES for t in tags)
                and len(set(tags)) == len(tags), 'invalid')
        require(type(photos) is list and len(photos) == 2, 'photo_count')
        require(all(type(u) is str and (ALI.fullmatch(u) or SAPO.fullmatch(u)) for u in photos), 'photo')
        price = desk.integer(row['price'],10000,10**9)
        require(price%10000==0,'price')
        item = dict(sku=sku, name=name, alias=alias, price=price,
                    stock=1, grams=100, brand=brand, description='\n'.join((HEADER,description,FOOTER)),
                    photos=list(photos), tags=['Pre-order', *sorted({'single-cards', *tags})])
        for key in _keys(item):
            require(key not in seen, 'duplicate_photo' if key[0]=='photo' else 'stock_conflict')
            seen.add(key)
        items.append(item)
    return items


def _check_local(tx, item, actor=None, now=None):
    """A lost response cannot be retried by changing a price, SKU or batch."""
    for key in _keys(item):
        digest = catalog._digest([OP, key])
        if actor:
            catalog._log(tx,actor,'mcpSingleAttempt',digest,item['sku'],now)
        else:
            require(not tx.one('SELECT 1 FROM scma_staff_log WHERE opid=?','mcp/'+digest+'/0'), 'duplicate')


def _preflight(engine, client, items):
    with engine.db.tx() as tx:
        for item in items:
            _check_local(tx,item)
    names = {_key(row['name']) for row in items}
    skus = {row['sku'] for row in items}
    aliases = {row['alias'] for row in items}
    # Include hidden products. A filtered public listing is not an inventory check.
    ids = set()
    for p in partner._pages(engine.provider,client,'products',fields='id,name,alias,variants'):
        require(type(p.get('variants')) is list and p['variants'] and p.get('name'), 'review')
        ids.add(canonical_id(p['id']))
        alias = str(p.get('alias') or '').lower()
        require(_key(p['name']) not in names and alias not in aliases
                and not any(alias.endswith('-'+sku.lower()) for sku in skus)
                and not any(str(v.get('sku') or '').strip().upper() in skus for v in p['variants']), 'duplicate')
    tags = {tag for row in items for tag in row['tags'] if tag!='Pre-order'}
    matches = {tag:[] for tag in sorted(tags)}
    for group in partner._pages(engine.provider,client,'custom_collections'):
        if group.get('alias') in matches:
            matches[group['alias']].append(group)
    require(all(len(v)==1 and v[0].get('published_on') for v in matches.values()), 'review')
    collections = {tag:canonical_id(v[0]['id']) for tag,v in matches.items()}
    require(all(collections.values()) and len(set(collections.values()))==len(tags), 'review')
    return ids, collections


def _payload(row):
    variant = dict(sku=row['sku'], price=row['price'], requires_shipping=True,
                   inventory_management='bizweb', inventory_policy='deny', inventory_quantity=1,
                   grams=row['grams'], weight=row['grams'], weight_unit='g')
    html = '<p><strong>'+HEADER+'</strong></p>'
    html += ''.join('<p>'+escape(line)+'</p>' for line in row['description'].splitlines()[1:])
    return dict(name=row['name'], alias=row['alias'], vendor=row['brand'], product_type='Thẻ lẻ',
                tags=', '.join(row['tags']), content=html, published_on=None, variants=[variant])


def _write(client, method, path, body):
    # Client authentication belongs only to Sapo. Public CDN URLs are image sources in JSON.
    time.sleep(.4)
    response = client.request(method, ADMIN+path, json=body)
    response.raise_for_status()
    return response.json()


def _create(engine, client, actor, item, plan, existing, edits=None):
    db, api = engine.db, engine.provider
    product = _payload(item)
    with db.tx() as tx:
        _check_local(tx,item,actor,db.now())
    created = _write(client,'POST','products.json',dict(product=product))['product']
    pid = canonical_id(created.get('id'))
    require(pid and pid not in existing, 'review')
    existing.add(pid)
    path = 'products/'+pid

    def inspect(visible):
        obj = catalog._product(api,client,pid)
        require('published_on' in obj and bool(obj['published_on'])==visible, 'review')
        public = unescape(re.sub(r'<[^>]*>', ' ', obj.get('content') or ''))
        require(obj.get('vendor')==item['brand'] and obj.get('product_type')=='Thẻ lẻ'
                and public.split()==item['description'].split(), 'review')
        mapping = partner._readback(obj,product,visible)
        vid = next(iter(mapping))
        variant = obj['variants'][0]
        require(canonical_id(variant.get('product_id'))==pid and not variant.get('gift_card'), 'review')
        with db.tx() as tx:
            require(not retail._reserved_product(tx,pid,vid) and
                    not tx.one('SELECT 1 FROM scma_partner_product WHERE pid=?',pid), 'review')
        return vid

    vid = inspect(False)
    images = path+'/images.json'
    receipts = []
    def check_images():
        rows = api.read(client,images,limit=10)['images']
        require(type(rows) is list and len(rows)==len(receipts), 'catalog_image')
        stored = set()
        for n, image in enumerate(sorted(rows,key=lambda r:int(r['position'])),1):
            # The storefront must use distinct Sapo copies, never hotlink to the supplier.
            url = catalog.feed._photo(image,pid).partition('?')[0]
            require(str(image['position'])==str(n) and canonical_id(image.get('product_id',pid))==pid
                    and canonical_id(image.get('id'))==receipts[n-1] and url and url not in stored, 'catalog_image')
            stored.add(url)
    check_images()
    for pos, src in enumerate(item['photos'],1):
        photo=edits[pos-1] if edits else None
        # Use the same transient, single-image transport as the private inventory.
        # A failed upload stops the batch. Never silently substitute the uncropped original.
        source=partner.transfer_source(hashlib.sha256(photo).hexdigest(),photo) if photo else nullcontext(src)
        with source as approved_src:
            image = _write(client,'POST',images,dict(image=dict(src=approved_src)))['image']
        iid = canonical_id(image.get('id'))
        require(iid and iid not in receipts and canonical_id(image.get('product_id',pid))==pid
                and str(image.get('position',pos))==str(pos), 'catalog_image')
        receipts.append(iid)
    check_images()

    def linked():
        return {canonical_id(link.get('collection_id')) for link in
                partner._pages(api,client,'collects',product_id=int(pid))
                if canonical_id(link.get('product_id'))==pid}
    required = {plan['collections'][tag] for tag in item['tags'] if tag!='Pre-order'}
    for cid in sorted(required-linked()):
        _write(client,'POST','collects.json',dict(collect=dict(product_id=int(pid),collection_id=int(cid))))
    require(required <= linked() and inspect(False)==vid, 'review')
    check_images()
    if plan['published']:
        stamp = datetime.fromtimestamp(db.now(),timezone.utc).isoformat(timespec='seconds')
        _write(client,'PUT',path+'.json',dict(product=dict(id=int(pid),published_on=stamp)))
        require(inspect(True)==vid, 'review')
    with db.tx() as tx:
        catalog._log(tx,actor,'mcpSingleVerified',catalog._digest([OP,('sku',item['sku'])]),pid,db.now(),1)
    result = dict(sku=item['sku'],id=pid,variant=vid,price=item['price'],published=plan['published'])
    if plan['published']:
        result['url'] = HOST+'/'+item['alias']
    return result


def single_priced(engine, actor, p, apply=False, *, expected=None, photo_edits=None):
    catalog._active(engine,actor,apply)
    require(not engine.db.pg,'offline')
    items = prepare(p)
    # Gateway serializes owner writes. These new products have no live offers
    # to lock, so the remote catalogue scan must not delay customer acceptance.
    with engine.provider.client() as client:
        existing, collections = _preflight(engine,client,items)
        plan = dict(count=len(items), published=p['published'], items=items, collections=collections)
        if not apply:
            return plan
        catalog._check(plan,expected)
        results = []
        for index,item in enumerate(items):
            try:
                result=_create(engine,client,actor,item,plan,existing,
                               photo_edits[index] if photo_edits else None)
                results.append(result)
            except Exception:
                # A preceding item may already have gone live. Never re-submit
                # an uncertain mutation or keep creating the rest of this batch.
                return dict(verified=False, review=True, retry=False, created=len(results),
                            items=results, check_sku=item['sku'], remaining=len(items)-len(results)-1)
        return dict(verified=True, created=len(results), published=p['published'],items=results)


READS = {}
WRITES = {OP:single_priced}
HELP = {OP:'Create new SCM singles. published=true|false required. items[1..8] {sku:SCM-M4-0001 or SCM-R7-0001, name, description:card details, price:integer VND in multiples of 10000, tags:[up to 6 of autograph,patch-relic,insert,numbered,case-hit,parallel,graded-cards,base], photos:[front URL,back URL], optional brand}. HTTPS img.alicdn.com or SCM Bizweb product CDN only. Owner previews both sides with automatic edge detection and manual crop before approval. Adds single-cards, Pre-order tag, delivery text and stock 1.'}
