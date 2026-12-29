"""Compact owner-only commands. The MCP bridge verifies owner and preview before apply."""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
from threading import Lock
from time import monotonic

import httpx

import scm_auctions as auctions
import scm_categories as categories
import scm_desk as desk
import scm_nonpayment as unpaid
import scm_retail_filter as retail
import scm_shipping_orders as feed
from scm_evidence import canonical_id, vnd
from scm_identity import ADMIN, Stop, require

_MAX = 50
_PRODUCT_LOCK = Lock()


def _fields(p, allowed):
    require(type(p) is dict and p.keys() <= set(allowed.split()), 'invalid')


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _active(engine,actor,apply):
    require(type(actor) is str and canonical_id(actor),'forbidden',403)
    require(type(apply) is bool,'invalid')
    require(desk.ready(engine) and engine.db.bid_mode and engine.provider is not None, 'offline')


def _check(plan, expected):
    require(type(expected) is dict and _digest(plan) == _digest(expected), 'changed')


def _ids(value):
    require(type(value) is list and 1 <= len(value) <= _MAX and
            all(type(x) is str and re.fullmatch(r'SCM-[A-F0-9]{12}', x) for x in value)
            and len(set(value)) == len(value), 'invalid')
    return value


def _log(tx, actor, action, digest, subject, t, i=0):
    # Use an operation digest so a lost response cannot duplicate a batch.
    opid = 'mcp/' + digest + '/' + str(i)
    require(not tx.one('SELECT 1 FROM scma_staff_log WHERE opid=?', opid), 'duplicate')
    tx.do('INSERT INTO scma_staff_log VALUES(?,?,?,?,?,?)', opid, actor, digest, t, action, subject)


def _lots(tx, actor, p):
    if 'batch' not in p:
        return _ids(p.get('ids'))
    key = p['batch']
    require('ids' not in p and type(key) is str and re.fullmatch('[0-9a-f]{64}', key), 'invalid')
    rows = tx.rows("""SELECT subject,opid FROM scma_staff_log
                      WHERE action='mcpDraft' AND digest=? AND cid=? LIMIT 51""", key, actor)
    return _ids([r['subject'] for r in sorted(rows, key=lambda r: int(r['opid'].split('/')[-1]))])


def list_auctions(engine, actor, p):
    require(type(actor) is str and canonical_id(actor),'forbidden',403)
    _fields(p, 'state q category limit offset ids batch ids_only')
    simple=p.get('ids_only',False)
    require(type(simple) is bool,'invalid')
    states = ('all','open','scheduled','won','expired','paid','empty','cancelled','preview','draft','archived')
    state = p.get('state','all')
    category = p.get('category')
    require(state in states and (category is None or category in categories.KINDS), 'invalid')
    offset = desk.integer(p.get('offset',0),0,1000000)
    limit = desk.integer(p.get('limit',50 if simple else 10),1,50 if simple else 25)
    query = desk.string(p.get('q',''),80,True).casefold()
    db = engine.db
    result = []
    with db.tx() as tx:
        t = db.now()
        ids = _lots(tx,actor,p) if 'ids' in p or 'batch' in p else []
        where = 'AND i.id IN ('+','.join('?' for _ in ids)+')' if ids else ''
        # State is read as recorded. Running the scheduler is never a read side effect.
        if state in ('draft','preview','archived'):
            where+=' AND i.phase=?'
            ids=[*ids,state]
        elif state!='all':
            where+=' AND s.status=?'
            ids=[*ids,'open' if state=='scheduled' else state]
        cursor = tx.do(f"""SELECT i.id,i.title,i.opening,i.stop,i.phase,c.category,i.photos,
                     s.price,s.status,s.start,s.bids,{desk.SHARE_FIELDS} FROM scma_item i
                     LEFT JOIN scma_sale s ON i.id=s.lot
                     LEFT JOIN scma_share h ON i.id=h.lot
                     LEFT JOIN scma_category c ON i.id=c.lot
                     WHERE (i.phase<>'listed' OR s.lot IS NOT NULL) """ + where +
                     ' ORDER BY i.updated DESC,i.id',*ids)
        for row in cursor:
            tag = row['status'] or row['phase']
            if tag=='open' and row['start']>t:tag='scheduled'
            if state!='all' and state!=tag:continue
            if query and query not in (row['title']+' '+row['id']).casefold():continue
            kind = row['category'] or categories.infer(row['title'])
            if category and kind!=category:continue
            if offset:
                offset-=1
                continue
            if len(result)==limit:break
            if simple:
                result.append(row['id'])
                continue
            photos=len(json.loads(row['photos']))
            share=desk._share_code(row,t,True) if photos else None
            if share and unpaid.conflict(tx,row['id']):share=None
            price = row['price'] if row['bids'] else row['opening']
            result.append([row['id'],row['title'][:62],kind,tag,price,row['bids'] or 0,
                           row['stop'],photos,share])
        else:
            limit=None
    out=dict(ids=result) if simple else dict(columns='id title category state vnd bids end photos share',rows=result)
    if limit:out.update(next_offset=p.get('offset',0)+limit)
    return out


def _retail(tx, product):
    """Return physical SCM variants only. Reserved IDs survive renamed payment products."""
    if type(product) is not dict:return []
    pid=canonical_id(product.get('id'))
    if not pid or not product.get('name') or not product.get('published_on'):return []
    if tx.one('SELECT 1 FROM scma_partner_product WHERE pid=?',pid):return []
    if any(retail._private(product.get(k)) for k in ('name','alias','product_type','tags')):return []
    if str(product.get('alias','')).startswith(('scm-single-','scm-supplies-')):return []
    variants = product.get('variants')
    if type(variants) is not list or not 1<=len(variants)<=100:return []
    result = {}
    for v in variants:
        if type(v) is not dict:return []
        vid = canonical_id(v.get('id'))
        sku = v.get('sku') or ''
        if (not vid or vid in result or canonical_id(v.get('product_id'))!=pid
                or v.get('requires_shipping') is not True or v.get('gift_card')
                or retail._reserved_product(tx,pid,vid) or retail._private(sku)
                or sku.upper().startswith(('SCM-SP-', 'SCM-SI-',*feed._SERVICE))
                or retail._private(v.get('title')) or vnd(v.get('price'))<0):return []
        result[vid]=v
    return result


def _stock(v):
    n=v.get('inventory_quantity')
    return n if v.get('inventory_management')=='bizweb' and type(n) is int else None


def _product(provider,c,pid):
    require(pid, 'invalid')
    obj=provider.read(c,'products/'+pid+'.json').get('product')
    require(type(obj) is dict and canonical_id(obj.get('id'))==pid,'changed')
    return obj


def products(engine,actor,p):
    require(type(actor) is str and canonical_id(actor),'forbidden',403)
    _fields(p,'id q page limit stock_max offset')
    page = desk.integer(p.get('page',1),1,1000)
    offset = desk.integer(p.get('offset',0),0,10000)
    limit = desk.integer(p.get('limit',12),1,25)
    query = desk.string(p.get('q',''),80,True).casefold()
    threshold = desk.integer(p['stock_max'],0,1000000) if 'stock_max' in p else None
    api = engine.provider
    # Do not spend an MCP round trip on a page of protected payment
    # products. Read a bounded window and continue from the exact position.
    result=[]
    single='id' in p
    if single:require(page==1 and canonical_id(p['id']),'invalid')
    with api.client() as c:
        for current in range(page,min(page+4,1001)):
            if single:
                rows=[_product(api,c,canonical_id(p['id']))]
            else:
                rows=api.read(c,'products.json',published_status='published',limit=50,page=current)['products']
            require(type(rows) is list and len(rows)<=50,'review')
            with engine.db.tx() as tx:
                for obj in rows:
                    variants = _retail(tx,obj)
                    if not variants:continue
                    for vid,v in variants.items():
                        sku = v.get('sku') or ''
                        label = v.get('title') or v.get('option1') or ''
                        n = _stock(v)
                        if threshold is not None and (n is None or n>threshold):continue
                        if query and query not in (' '.join((obj['name'],sku,label))).casefold():continue
                        result.append([str(obj['id']),vid,obj['name'][:54],label[:28],sku[:40],vnd(v['price']),n])
            if len(rows)<50 or result or offset:break
    out=dict(columns='id variant name option sku price stock',rows=result[offset:offset+limit])
    if len(result)>offset+limit:out.update(next_page=current,next_offset=offset+limit)
    elif len(rows)==50:
        if current<1000:out.update(next_page=current+1,next_offset=0)
        else:out.update(partial=True)
    return out


def _variant_plan(db,obj,vid,p):
    with db.tx() as tx:
        options = _retail(tx,obj)
        require(options and vid in options,'protected_product')
        v=options[vid]
        if 'price' in p:
            require(not tx.one("""SELECT 1 FROM scma_buy_offer WHERE variant=? AND expires>?
                      AND state IN ('accepted','ordered','review') LIMIT 1""",vid,db.now()),'active_offer')
    require(v.get('sku') and vnd(v['price'])>0,'review')
    price,n = vnd(v['price']),_stock(v)
    if 'price' in p:
        _fields(p,'id variant price expect_price')
        require(price==desk.integer(p.get('expect_price'),1,10**10),'changed')
        value=desk.integer(p['price'],1,10**9)
        require(value!=price and (v.get('compare_at_price') is None
                or vnd(v['compare_at_price']) in (0,) or vnd(v['compare_at_price'])>value),'price')
        patch=dict(price=value)
        change=dict(price=value)
    else:
        _fields(p,'id variant delta expect_stock')
        require(n==desk.integer(p.get('expect_stock'),0,100000) and
                v.get('inventory_policy')=='deny','changed')
        delta=desk.integer(p.get('delta'),-100000,100000)
        require(delta!=0 and 0<=n+delta<=100000,'stock')
        # A relative adjustment never overwrites sales occurring during transport.
        patch=dict(inventory_quantity_adjustment=delta)
        change=dict(delta=delta,estimated_stock=n+delta)
    plan=dict(id=str(obj['id']),variant=vid,name=obj['name'],sku=v['sku'],option=v.get('title'),
              before=dict(price=price,stock=n),change=change,
              version=v.get('modified_on') or v.get('updated_on') or obj.get('modified_on'))
    return plan,patch


def product_update(engine,actor,p,apply=False,*,expected=None):
    _fields(p,'id variant expect_stock delta expect_price price')
    _active(engine,actor,apply)
    pid,vid=canonical_id(p.get('id')),canonical_id(p.get('variant'))
    require(pid and vid,'invalid')
    api,db=engine.provider,engine.db
    with _PRODUCT_LOCK,api.client() as c:
        plan,patch=_variant_plan(db,_product(api,c,pid),vid,p)
        if not apply:return plan
        _check(plan,expected)
        key=_digest(['variant',plan])
        with db.tx() as tx:
            # Durable fence before the single PUT. Never retry ambiguous deltas.
            _log(tx,actor,'mcpVariantAttempt',key,vid,db.now())
        try:
            response=c.put(ADMIN+'variants/'+vid+'.json',json={'variant':dict(id=int(vid),**patch)})
            response.raise_for_status()
            obj=_product(api,c,pid)
            with db.tx() as tx:
                variants=_retail(tx,obj)
                require(variants and vid in variants,'review')
                v=variants[vid]
                require(v['sku']==plan['sku'] and
                        vnd(v['price'])==patch.get('price',plan['before']['price']) and
                        ('delta' not in p or _stock(v)==plan['change']['estimated_stock']),'review')
                _log(tx,actor,'mcpVariantVerified',key,vid,db.now(),1)
        except Exception:
            raise Stop('review') from None
        return dict(verified=True,id=pid,variant=vid,price=vnd(v['price']),stock=_stock(v))


def _photo_keys(db,item):
    keys=json.loads(item['photos'])
    root=Path(db.path).parent/'scm-auction-media'
    require(not root.is_symlink() and type(keys) is list and 1<=len(keys)<=4,'photo_required')
    for k in keys:
        require(type(k) is str and re.fullmatch('[0-9a-f]{64}',k),'photo')
        path=root/(k+'.jpg')
        require(not path.is_symlink() and path.is_file() and path.stat().st_size<=desk.IMAGE_LIMIT
                and hashlib.sha256(path.read_bytes()).hexdigest()==k,'photo_required')
    return keys


def _auction_plan(engine,actor,p,tx):
    _fields(p,'ids batch end start gap opening checked_payment')
    ids=_lots(tx,actor,p)
    end=desk.integer(p.get('end'),1,10**10)
    gap=desk.integer(p.get('gap',60),1,86400)
    now=engine.db.now()
    start=desk.integer(p['start'],1,10**10) if 'start' in p else None
    require((start is None or start>=now) and end>(start or now) and end+gap*(len(ids)-1)<=10**10,'time')
    require(type(p.get('checked_payment',False)) is bool,'invalid')
    plan=[]
    commands={}
    ancestors=[]
    versions=[]
    for i,key in enumerate(ids):
        row=tx.one("""SELECT i.*,s.status,s.bids,s.leader,s.price,s.deadline,
                      a.cid AS partner,c.category,d.specs FROM scma_item i
                      LEFT JOIN scma_sale s ON s.lot=i.id
                      LEFT JOIN scma_partner_lot a ON a.lot=i.id
                      LEFT JOIN scma_category c ON c.lot=i.id
                      LEFT JOIN scma_specs d ON d.lot=i.id WHERE i.id=?""",key)
        require(row and row['phase'] in ('draft','listed'),'locked')
        desk._check_assignment(tx,key)
        _photo_keys(engine.db,row)
        action='publish'
        if unpaid.source(tx,key):ancestors.append(key)
        if row['phase']=='draft':
            require(not row['status'],'locked')
            unpaid.check_source(tx,key)
        elif row['status']=='expired':
            # Never adjudicate an overdue payment or ban a customer in a batch.
            case=tx.one('SELECT * FROM scma_unpaid WHERE lot=?',key)
            require(case and p.get('checked_payment') is True,'review')
            cmd=dict(id=key,confirm='relist',customer=row['leader'],price=row['price'],
                     rev=row['rev'],deadline=row['deadline'],checkedPayment=True,
                     banApplies=unpaid._eligible(tx,key,row['leader']))
            unpaid._target(tx,cmd,now,'relist')
            commands[key]=cmd
            action='relist'
        elif row['status']=='empty':
            require(not row['partner'] and not row['bids'] and not row['leader'] and
                    not unpaid.source(tx,key) and not tx.one("""SELECT 1 FROM scma_staff_log
                    WHERE action='mcpCopyEmpty' AND subject=?""",key),'locked')
            action='copy_unsold'
        else:raise Stop('locked')
        opening=desk.integer(p.get('opening',row['opening']),0,auctions.LIMIT)
        stop=end+gap*i
        require(not tx.one("SELECT 1 FROM scma_sale WHERE status='open' AND stop=?",stop),'time_conflict')
        plan.append(dict(id=key,action=action,title=row['title'],opening=opening,end=stop,
                         partner=row['partner'] or 'SCM'))
        versions.append(_digest(row))
    return dict(start=start or 'now',count=len(plan),lots=plan,version=_digest(versions)),commands,ancestors


def auction_batch(engine,actor,p,apply=False,*,expected=None):
    _active(engine,actor,apply)
    db=engine.db
    with db.tx() as tx:
        plan,commands,ancestors=_auction_plan(engine,actor,p,tx)
    if not apply:return plan
    _check(plan,expected)
    # Reconcile relists outside the DB write lock, before the atomic publication.
    checked={}
    for key in ancestors:
        checked[key]=unpaid.preflight(engine,dict(id=key,confirm='publishSale'),
                                      'publishSale',lambda tx:None)
        require(checked[key]==key,'changed')
    for key,cmd in commands.items():
        checked[key]=unpaid.preflight(engine,cmd,'relist',lambda tx:None)
        require(checked[key]==key,'changed')
    digest=_digest(plan)
    with db.tx() as tx:
        t=db.now()
        _active(engine,actor,apply)
        current,_,_=_auction_plan(engine,actor,p,tx)
        _check(current,expected)
        published=[]
        for i,item in enumerate(plan['lots']):
            key=item['id']
            lot=key
            if item['action']=='relist':
                lot=unpaid.apply(tx,commands[key],t,'relist',checked[key],actor)
            row=tx.one('SELECT * FROM scma_item WHERE id=?',lot)
            data={k:row[k] for k in ('title','description')}
            data.update(opening=item['opening'],stop=item['end'],start=p.get('start'))
            if item['action']=='copy_unsold':
                _log(tx,actor,'mcpCopyEmpty',digest,key,t,_MAX+i)
                data['photos']=[base64.b64encode((desk.folder(db)/(h+'.jpg')).read_bytes()).decode()
                                for h in json.loads(row['photos'])]
                data['specs']=desk.get_specs(tx,key)
                kind=tx.one('SELECT category FROM scma_category WHERE lot=?',key)
                data['category']=kind['category'] if kind else 'auto'
                rev=1
            else:
                data.update(id=lot,rev=row['rev'],photos=json.loads(row['photos']))
                rev=row['rev']+1
            lot=desk.save(db,tx,data,t)
            op='publishSale' if 'start' in p else 'publishNow'
            confirm=lot if key in checked and checked[key]==key else None
            desk.write(engine,tx,dict(id=lot,rev=rev,confirm=op),t,op,confirm,actor)
            _log(tx,actor,'mcpPublish',digest,lot,t,i)
            published.append(lot)
        return dict(published=len(published),ids=published,first=p['end'],last=plan['lots'][-1]['end'])


def _specs(specs):
    _fields(specs,'boxes packs cards graded referencePrice notes')
    for k in ('boxes','packs','cards','graded'):
        if k in specs:desk.integer(specs[k],1,10000)
    if 'referencePrice' in specs:desk.integer(specs['referencePrice'],1,auctions.LIMIT)
    if 'notes' in specs:desk.string(specs['notes'],800,True)
    if {'graded','packs','cards'}<=specs.keys():
        require(specs['graded']<=specs.get('boxes',1)*specs['packs']*specs['cards'],'invalid')
    return specs


def _draft_plan(engine,p):
    _fields(p,'items opening')
    items=p.get('items')
    require(type(items) is list and 1<=len(items)<=_MAX,'invalid')
    default=desk.integer(p.get('opening',0),0,auctions.LIMIT)
    pids=set()
    for item in items:
        _fields(item,'product variant title category description opening specs')
        if 'product' in item:
            pid=canonical_id(item['product'])
            require(pid and canonical_id(item.get('variant')),'invalid')
            pids.add(pid)
        else:require('variant' not in item,'invalid')
    stock=feed._batch(engine.provider,'products',sorted(pids),
               'id,name,alias,tags,product_type,published_on,variants,image,images') if pids else {}
    require(set(stock)==pids,'review')
    rows=[]
    used=set()
    with engine.db.tx() as tx:
        for item in items:
            name=''
            details={}
            if 'product' in item:
                pid,vid=canonical_id(item['product']),canonical_id(item['variant'])
                obj=stock[pid]
                variants=_retail(tx,obj)
                require(variants and vid in variants,'protected_product')
                v=variants[vid]
                n=_stock(v)
                require(n is not None and n>0 and vid not in used,'stock')
                used.add(vid)
                name=obj['name']
                if len(variants)>1:
                    label=v.get('title') or v.get('option1') or v.get('sku')
                    require(type(label) is str and label.strip(),'variant')
                    name+=' – '+label
                url=feed._product_images(pid,obj).get(vid) or ''
                details=dict(product=pid,variant=vid,stock=n,sku=v.get('sku'),
                             photo=url if re.search(r'\.jpe?g(?:\?|$)',url,re.I) else '')
            title=desk.string(item.get('title',name),155)
            kind=item.get('category',categories.infer(title))
            require(kind in categories.KINDS,'invalid')
            row=dict(title=title,category=kind,opening=desk.integer(item.get('opening',default),0,auctions.LIMIT),
                     description=desk.string(item.get('description',''),2400,True),
                     specs=_specs(item.get('specs',{})),**details)
            rows.append(row)
    require(len(set(_digest(row) for row in rows))==len(rows),'duplicate')
    return dict(count=len(rows),drafts=rows,stock_reserved=False)


def _covers(rows):
    # Never forward the provider's credentials. Only the fixed SCM product
    # CDN URLs rederived from Sapo are allowed. No redirects or retry.
    covers={}
    urls={r['photo'] for r in rows if r.get('photo')}
    if not urls:return covers
    deadline=monotonic()+12
    with httpx.Client(trust_env=False,follow_redirects=False,timeout=4) as c:
        def load(url):
            if monotonic()>=deadline:return None
            try:
                with c.stream('GET',url,headers={'Accept-Encoding':'identity'}) as response:
                    require(response.status_code==200 and response.headers.get('content-encoding','identity')=='identity','photo')
                    raw=bytearray()
                    for chunk in response.iter_raw(chunk_size=32768):
                        require(monotonic()<deadline and len(raw)+len(chunk)<=desk.IMAGE_LIMIT,'photo_bytes')
                        raw.extend(chunk)
                data=base64.b64encode(raw).decode()
                desk.safe_jpeg(data)
                return data
            except (Stop,httpx.HTTPError):
                # The approved action only creates drafts. Missing photos block publication.
                return None
        targets=sorted(urls)
        with ThreadPoolExecutor(max_workers=4) as pool:
            covers={url:photo for url,photo in zip(targets,pool.map(load,targets)) if photo}
    return covers


def draft_batch(engine,actor,p,apply=False,*,expected=None):
    _active(engine,actor,apply)
    plan=_draft_plan(engine,p)
    if not apply:return plan
    _check(plan,expected)
    covers=_covers(plan['drafts'])
    batch=_digest(['draft',actor,plan['drafts']])
    ids=[]
    missing=[]
    db=engine.db
    with db.tx() as tx:
        t=db.now()
        for i,row in enumerate(plan['drafts']):
            data={k:row[k] for k in ('title','category','opening','description','specs')}
            pic=covers.get(row.get('photo'))
            if pic:data['photos']=[pic]
            lot=desk.save(db,tx,data,t)
            _log(tx,actor,'mcpDraft',batch,lot,t,i)
            ids.append(lot)
            if not pic:missing.append(lot)
    return dict(created=len(ids),batch=batch,ids=ids,needs_photo=missing,stock_reserved=False)


READS=dict(auctions=list_auctions,products=products)
WRITES=dict(auction_batch=auction_batch,draft_batch=draft_batch,product_update=product_update)
HELP={
    'auctions':'Optional state, category, q, ids|batch, offset, limit<=25 or ids_only=true for 50 IDs. Unix seconds.',
    'products':'SCM retail. Optional id, q, stock_max, limit<=25, page, offset. Follow next_page/next_offset.',
    'draft_batch':'items[1..50] with title or product+variant, optional description, category, opening, specs. Draft only. Check photos and reserve stock separately.',
    'auction_batch':'ids[1..50] or batch from draft_batch, end (first close, Unix seconds), optional start (default now), gap (60s), opening. Drafts, unsold SCM or confirmed unpaid with checked_payment=true. No ban.',
    'product_update':'id, variant, either expect_price+price (VND) or expect_stock+delta. Physical SCM retail only. Verify any uncertain result before retry.'
}
