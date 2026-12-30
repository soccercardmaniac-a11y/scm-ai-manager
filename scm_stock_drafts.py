"""One physical card -> one private, unpriced Buy Now draft -> one Sapo product.

Never bind a draft to a buyer, price from a bid, or a client-supplied Sapo ID.
Only an explicit show action can reserve or publish a product in Sapo.
"""
import hashlib
import json
import uuid
from datetime import datetime,timezone

import scm_nonpayment as unpaid
import scm_partner_catalog as catalog
import scm_partner_stock as stock
from scm_evidence import canonical_id
from scm_identity import Stop,require

OPS=('saveDraftPrices','showDraft','setVisibility')
SCHEMA="""
CREATE TABLE IF NOT EXISTS scma_stock_draft(
 source TEXT PRIMARY KEY REFERENCES scma_unpaid(lot), cid TEXT NOT NULL REFERENCES scma_partner_single(cid),
 draft TEXT UNIQUE NOT NULL, opkey TEXT UNIQUE NOT NULL, code TEXT NOT NULL,
 name TEXT NOT NULL, description TEXT NOT NULL, photos TEXT NOT NULL,
 price INTEGER CHECK(price BETWEEN 1 AND 1000000000), offers INTEGER NOT NULL DEFAULT 1 CHECK(offers IN (0,1)),
 rev INTEGER NOT NULL DEFAULT 1, created INTEGER NOT NULL, UNIQUE(cid,code)
);
CREATE INDEX IF NOT EXISTS scma_stock_drafts_by_seller ON scma_stock_draft(cid,created);
CREATE TABLE IF NOT EXISTS scma_single_draft(
 source TEXT PRIMARY KEY NOT NULL CHECK(length(source)=40 AND substr(source,1,8)='private-'
                                      AND substr(source,9) NOT GLOB '*[^0-9a-f]*'),
 cid TEXT NOT NULL REFERENCES scma_partner_single(cid),
 draft TEXT UNIQUE NOT NULL, opkey TEXT UNIQUE NOT NULL, code TEXT NOT NULL,
 name TEXT NOT NULL, description TEXT NOT NULL, photos TEXT NOT NULL,
 price INTEGER CHECK(price BETWEEN 1 AND 1000000000), offers INTEGER NOT NULL DEFAULT 1 CHECK(offers IN (0,1)),
 rev INTEGER NOT NULL DEFAULT 1, created INTEGER NOT NULL,
 front BLOB NOT NULL, back BLOB NOT NULL, thumb TEXT NOT NULL, UNIQUE(cid,code)
);
CREATE INDEX IF NOT EXISTS scma_single_drafts_by_seller ON scma_single_draft(cid,created);
CREATE VIEW IF NOT EXISTS scma_catalog_draft AS
 SELECT source,cid,draft,opkey,code,name,description,photos,price,offers,rev,created,
        rowid AS seq,0 AS manual,NULL AS thumb FROM scma_stock_draft
 UNION ALL
 SELECT source,cid,draft,opkey,code,name,description,photos,price,offers,rev,created,
        rowid AS seq,1 AS manual,thumb FROM scma_single_draft;
CREATE TABLE IF NOT EXISTS scma_retail_hidden(
 pid TEXT PRIMARY KEY REFERENCES scma_partner_product(pid), at INTEGER NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('showing','hiding','hidden'))
)
"""


def has_source(tx,lot):
    return bool(tx.one('SELECT 1 FROM scma_stock_draft WHERE source=?',lot))


def _evidence(tx,lot):
    source=tx.one('SELECT * FROM scma_unpaid WHERE lot=?',lot)
    require(source and unpaid._valid(tx,source) and not tx.one(
        'SELECT 1 FROM scma_relist WHERE source=?',lot),'review')
    unpaid.check_source(tx,lot)
    return [r['lot'] for r in (source,*unpaid._sources(tx,lot)) if r['evidence']=='closed_checkout']


def by_key(tx,key):
    """Both sources share publication keys. Reject a collision across the two tables."""
    rows=tx.rows('SELECT * FROM scma_catalog_draft WHERE opkey=?',key)
    require(len(rows)<=1,'review')
    return rows[0] if rows else None


def _values(row):
    values=dict(name=row['name'],description=row['description'],price=row['price'],
                stockCode=row['code'],compare=None,grams=100,variants=[dict(stock=1,label='')],
                category='single-cards')
    if not row['offers']:values['allowOffers']=False
    return values


def _private_images(tx,row):
    """Read the authenticated warehouse's pair in order, never from the public media route."""
    pair=tx.one("""SELECT front,back FROM scma_single_draft WHERE cid=? AND source=? AND draft=?
                   AND opkey=? AND rev=?""",row['cid'],row['source'],row['draft'],row['opkey'],row['rev'])
    require(pair,'changed')
    images=[pair['front'],pair['back']]
    require(all(type(raw) is bytes and raw.startswith(b'\xff\xd8') and raw.endswith(b'\xff\xd9')
                for raw in images) and images[0]!=images[1] and
            [hashlib.sha256(raw).hexdigest() for raw in images]==json.loads(row['photos']),'photo_required')
    return images


def product_checks(tx,product):
    """Check the source and ownership again before making a product visible."""
    draft=by_key(tx,product['opkey'])
    if not draft:return []
    require(draft['cid']==product['cid'] and catalog._kind(product['token'])=='single','review')
    if not draft['manual']:return _evidence(tx,draft['source'])
    require(product['digest']==catalog._digest(_values(draft),json.loads(draft['photos'])),'changed')
    _private_images(tx,draft)
    return []


def import_slab(tx,cid,item,stock_code,now):
    catalog._role(tx,cid,'single')
    src=item['id']
    _evidence(tx,src)
    code=stock.code(stock_code)
    keys=json.loads(item['photos'])
    require(keys and not has_source(tx,src),'changed')
    stock._check(tx,cid,code,item['title'],keys)
    draft=uuid.uuid4().hex
    notes=json.loads(item['specs'] or '{}').get('notes','').strip()
    description=item['description'].strip()
    if notes and notes not in description:
        description=(description+'\n\n'+notes).strip()
    tx.do("""INSERT INTO scma_stock_draft(source,cid,draft,opkey,code,name,description,photos,created)
             VALUES(?,?,?,?,?,?,?,?,?)""",src,cid,draft,str(uuid.uuid4()),code,
             item['title'],description,item['photos'],now)
    return draft


def list_drafts(tx,cid):
    from scm_desk import photo_url
    rows=tx.rows("""SELECT d.*,p.stage,p.pending,p.pid FROM scma_catalog_draft d LEFT JOIN scma_partner_product p
                    ON p.opkey=d.opkey AND p.cid=d.cid WHERE d.cid=?
                    AND (p.stage IS NULL OR p.stage<>'published') ORDER BY d.created,d.manual,d.seq""",cid)
    return [dict(id=r['draft'],stockCode=r['code'],name=r['name'],price=r['price'],
                 allowOffers=bool(r['offers']),
                 photo='' if r['manual'] else photo_url(r['source'],json.loads(r['photos'])[0]),
                 **({'thumb':r['thumb']} if r['manual'] else {}),
                 version=r['rev'],locked=bool(r['stage']),stage=r['stage'],hasProduct=bool(r['pid']),
                 awaitingImage='image' in (r['pending'] or '')) for r in rows]


def published_drafts(tx,cid):
    from scm_shipping_orders import Pictures
    return [dict(stockCode=r['code'],name=r['name'],price=r['price'],url=catalog._url(r),
                 photo='' if r['manual'] else Pictures._cover(r),**({'thumb':r['thumb']} if r['manual'] else {}))
            for r in tx.rows("""SELECT d.code,d.source AS lot,d.photos,d.manual,d.thumb,p.name,p.stage,p.price,p.token
             FROM scma_catalog_draft d
             JOIN scma_partner_product p ON p.cid=d.cid AND p.opkey=d.opkey WHERE d.cid=?
             AND p.stage='published' AND NOT EXISTS (SELECT 1 FROM scma_retail_hidden WHERE pid=p.pid)
             ORDER BY d.created DESC,d.manual,d.seq LIMIT 200""",cid)]


def _draft(tx,cid,item):
    require(type(item) is dict and type(item.get('id')) is str and type(item.get('version')) is int,'invalid')
    rows=tx.rows("""SELECT d.*,p.stage,p.pid FROM scma_catalog_draft d LEFT JOIN scma_partner_product p
                  ON p.opkey=d.opkey AND p.cid=d.cid WHERE d.cid=? AND d.draft=?""",cid,item['id'])
    require(len(rows)==1,'forbidden',403)
    row=rows[0]
    require(row['rev']==item['version'],'changed')
    return row


def _prices(tx,cid,rows):
    from scm_desk import integer
    catalog._role(tx,cid,'single')
    require(type(rows) is list and 1<=len(rows)<=100,'invalid')
    seen=set()
    for item in rows:
        row=_draft(tx,cid,item)
        require(item['id'] not in seen,'invalid')
        seen.add(item['id'])
        require(item.keys()=={'id','version','price','allowOffers'} and type(item['allowOffers']) is bool,'invalid')
        require(not row['stage'],'changed')
        if not row['manual']:_evidence(tx,row['source'])
        price=integer(item['price'],1,10**9)
        table='scma_single_draft' if row['manual'] else 'scma_stock_draft'
        tx.do(f'UPDATE {table} SET price=?,offers=?,rev=rev+1 WHERE draft=? AND cid=?',
              price,int(item['allowOffers']),row['draft'],cid)
    return dict(saved=True,count=len(rows))


def _check_remote(engine,lots):
    from scm_winpay import verify_closed
    for lot in lots:
        verify_closed(engine,lot)


def _show(engine,cid,data,*,actor=None):
    from scm_desk import photo_bytes
    db=engine.db
    with db.tx() as tx:
        catalog._role(tx,cid,'single')
        row=_draft(tx,cid,data)
        require(row['price'],'invalid')
        if actor is not None:
            require(actor!=cid and type(data['price']) is int and data['price']==row['price']
                    and data['allowOffers'] is bool(row['offers']),'changed')
        if row['stage']=='published':
            return dict(saved=True,published=True,id=row['pid'])
        if row['manual']:images=_private_images(tx,row)
        else:checks=_evidence(tx,row['source'])
    keys=json.loads(row['photos'])
    if not row['manual']:
        _check_remote(engine,checks)
        images=[photo_bytes(db,row['source'],key,False) for key in keys]
        require([hashlib.sha256(raw).hexdigest() for raw in images]==keys,'photo_required')
    values=_values(row)
    digest=catalog._digest(values,keys)
    # _reserve checks draft ownership, version and evidence under the write
    # lock. After reservation, retries must reuse exactly this snapshot.
    record=catalog._reserve(db,cid,row['opkey'],values,digest,'single',keys,draft_version=row['rev'])
    if record['stage']!='published':
        with engine.provider.client() as client:
            catalog._publish(db,engine.provider,client,record,values,images,actor=actor)
    return dict(saved=True,published=True,id=record['pid'])


def _inspect(provider,c,row,show):
    product=provider.read(c,'products/'+row['pid']+'.json')['product']
    require(canonical_id(product.get('id'))==row['pid'] and product.get('alias')==catalog._alias(row['token'])
            and 'published_on' in product,'review')
    variants=product.get('variants')
    require(type(variants) is list and variants and len(variants)==len(json.loads(row['variants']))
            and {canonical_id(v.get('id')):v.get('sku') for v in variants}==json.loads(row['variants']),'review')
    if show:
        require(all(catalog.vnd(v.get('price'))==row['price'] and v.get('inventory_management')=='bizweb'
                    and v.get('inventory_policy')=='deny' for v in variants),'review')
        require(any(type(v.get('inventory_quantity')) is int and v['inventory_quantity']>0 for v in variants),'stock')
    return bool(product.get('published_on'))


def _visibility(engine,cid,pid,visible):
    import scm_offers
    require(type(pid) is str and canonical_id(pid)==pid and type(visible) is bool,'invalid')
    db=engine.db
    with db.tx() as tx:
        kind=catalog._role(tx,cid)
        row=tx.one("SELECT * FROM scma_partner_product WHERE pid=? AND cid=? AND stage='published'",pid,cid)
        require(row and catalog._kind(row['token'])==kind,'forbidden',403)
        checks=product_checks(tx,row) if visible else []
    _check_remote(engine,checks)
    with engine.provider.client() as c:
        current=_inspect(engine.provider,c,row,visible)
        with db.tx() as tx:
            catalog._role(tx,cid,kind)
            if visible:require(checks==product_checks(tx,row),'changed')
            if not visible:
                scm_offers._expire(tx,db.now())
                require(not tx.one("""SELECT 1 FROM scma_buy_offer WHERE product=?
                            AND state IN ('pending','counter','accepted','ordered','review')""",pid),'active_offer')
            # Close offer intake before any external change, including an
            # ambiguous timeout. The same explicit action can be retried.
            tx.do("""INSERT INTO scma_retail_hidden VALUES(?,?,?)
                     ON CONFLICT(pid) DO UPDATE SET at=excluded.at,state=excluded.state""",pid,db.now(),'showing' if visible else 'hiding')
        if current!=visible:
            timestamp=datetime.fromtimestamp(db.now(),timezone.utc).isoformat(timespec='seconds') if visible else None
            catalog._write(db,row,c,'PUT','products/'+pid+'.json',
                           dict(product=dict(id=int(pid),published_on=timestamp)))
            require(_inspect(engine.provider,c,row,visible)==visible,'review')
        with db.tx() as tx:
            catalog._role(tx,cid,kind)
            if visible:tx.do('DELETE FROM scma_retail_hidden WHERE pid=?',pid)
            else:tx.do("UPDATE scma_retail_hidden SET state='hidden' WHERE pid=?",pid)
    return dict(saved=True,visible=visible)


def handle(engine,cid,data):
    op=data['op']
    fields={'saveDraftPrices':{'rows'},'showDraft':{'id','version'},'setVisibility':{'id','visible'},
            'showDraftFor':{'partnerId','id','version','price','allowOffers'}}[op]
    require(data.get('confirm')==op and data.keys()==fields|{'op','confirm','proof'},'confirm')
    if op=='saveDraftPrices':
        with engine.db.tx() as tx:return _prices(tx,cid,data['rows'])
    require(catalog._busy.acquire(blocking=False),'service',503)
    try:
        if op=='showDraftFor':
            from scm_partner import _delegate
            who=data['partnerId']
            with engine.db.tx() as tx:
                require(_delegate(tx,cid,who)['kind']=='single','forbidden',403)
            result=_show(engine,who,data,actor=cid)
            with engine.db.tx() as tx:
                tx.do('INSERT INTO scma_partner_audit VALUES(?,?,?,?)',cid,who,'list_slab_'+result['id'],engine.db.now())
            return result
        if op=='showDraft':return _show(engine,cid,data)
        return _visibility(engine,cid,data['id'],data['visible'])
    except Stop:raise
    except Exception:raise Stop('service',503) from None
    finally:catalog._busy.release()
