"""Negotiations for existing SCM retail variants. No new product or auction is created."""
import json
import re
import secrets
import time
from pathlib import Path

from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response

import scm_desk
import scm_identity as auth
import scm_mcp_catalog as catalog
import scm_shipping_orders as feed
import scm_offer_codes as codes
import scm_offer_receipts as receipts
import scm_retail_filter as retail
from scm_evidence import canonical_id
from scm_identity import HOST, Stop, require

DAY = 86400
PAY_WINDOW = 12*3600
PAGE = 40
SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_buy_offer(
 id TEXT PRIMARY KEY, cid TEXT NOT NULL, product TEXT NOT NULL, variant TEXT NOT NULL,
 title TEXT NOT NULL, option TEXT NOT NULL, url TEXT NOT NULL, image TEXT NOT NULL,
 listed INTEGER NOT NULL, price INTEGER NOT NULL CHECK(price>=1 AND price<listed),
 state TEXT NOT NULL CHECK(state IN ('pending','counter','accepted','declined','withdrawn',
 'expired','ordered','cancelled','review','paid')),
 side TEXT NOT NULL CHECK(side IN ('shop','buyer')), rev INTEGER NOT NULL,
 created INTEGER NOT NULL, updated INTEGER NOT NULL, expires INTEGER NOT NULL,
 agreed INTEGER, code TEXT UNIQUE, tag TEXT UNIQUE, rule TEXT, issue TEXT, issued INTEGER,
 oid TEXT UNIQUE);
CREATE UNIQUE INDEX IF NOT EXISTS scma_buy_active ON scma_buy_offer(cid,variant)
 WHERE state IN ('pending','counter','accepted','ordered');
CREATE INDEX IF NOT EXISTS scma_buy_customer ON scma_buy_offer(cid,updated);
CREATE INDEX IF NOT EXISTS scma_buy_expiry ON scma_buy_offer(state,expires);
CREATE INDEX IF NOT EXISTS scma_buy_variant ON scma_buy_offer(variant,state);
CREATE TABLE IF NOT EXISTS scma_buy_event(
 offer TEXT NOT NULL, rev INTEGER NOT NULL, actor TEXT NOT NULL, at INTEGER NOT NULL,
 action TEXT NOT NULL, price INTEGER NOT NULL, PRIMARY KEY(offer,rev),
 FOREIGN KEY(offer) REFERENCES scma_buy_offer(id))
"""
FEATURES = {'mine','inbox','create','accept','decline','withdraw','counter','pay','attach'}

ORDER_ID = re.compile(r'[a-f0-9]{24}')


def _listing(engine,pid,vid,buyer):
    """Use the sellable retail price and stock at Sapo at each price commitment."""
    require(pid and vid and pid!='100742234','unavailable')
    with engine.provider.client() as c:
        product=catalog._product(engine.provider,c,pid)
    require(product.get('published_on') and product.get('name') and
            not any(retail._private(product.get(k)) for k in ('name','alias','product_type','tags')),
            'unavailable')
    candidates=[v for v in (product.get('variants') or []) if canonical_id(v.get('id'))==vid]
    require(len(candidates)==1,'unavailable')
    v=candidates[0]
    require(canonical_id(v.get('product_id'))==pid and v.get('requires_shipping') is True and
            not v.get('gift_card') and not retail._private(v.get('sku')) and
            not retail._private(v.get('title')) and not str(v.get('sku') or '').upper().startswith(feed._SERVICE),
            'unavailable')
    with engine.db.tx() as tx:
        require(not retail._reserved_product(tx,pid,vid),'unavailable')
        partner=tx.one('''SELECT p.stage,p.variants,p.cid,a.active FROM scma_partner_product p
                          LEFT JOIN scma_partner a ON a.cid=p.cid WHERE p.pid=?''',pid)
        if partner:
            require(partner['active'] and partner['stage']=='published' and v.get('sku') and
                    json.loads(partner['variants']).get(vid)==v.get('sku'),'unavailable')
            require(partner['cid']!=buyer,'owner',403)
        else:
            require(not str(v.get('sku') or '').upper().startswith(('SCM-SP-','SCM-SI-')),'unavailable')
    stock=v.get('inventory_quantity')
    require(type(stock) is int and stock>0,'stock')
    price=catalog.vnd(v.get('price'))
    require(1<price<=10**9,'price')
    option=v.get('title') or v.get('option1') or ''
    alias=product.get('alias') or ''
    url='/'+alias if re.fullmatch('[a-z0-9_-]{1,210}',alias,re.I) else ''
    return dict(title=product['name'][:220],option=option[:120] if option!='Default Title' else '',
                listed=price,image=feed._product_images(pid,product).get(vid,''),
                url=url,stock=stock)


def _public(r,shop=False):
    row={k:r[k] for k in ('id','product','variant','title','option','image','url','listed',
                          'price','state','side','rev','updated','expires')}
    if shop:
        row['customer']=r['cid']
        if r['oid']:row['order']=r['oid']
    if r['state']=='accepted' and r['issue']=='manual':
        row['manual']=True
        if shop:row['suggested']=r['code']
    return row


def _expire(tx,now):
    tx.do("""UPDATE scma_buy_offer SET state='expired',rev=rev+1,updated=?
             WHERE state IN ('pending','counter','accepted') AND expires<=?""",now,now)
    # A crashed worker may have posted a discount. Never issue a second one.
    tx.do("""UPDATE scma_buy_offer SET state='review',rev=rev+1,updated=?
             WHERE state='accepted' AND issue='creating' AND issued<?""",now,now-180)


def _event(tx,actor,action,oid):
    row=tx.one('SELECT * FROM scma_buy_offer WHERE id=?',oid)
    tx.do('INSERT INTO scma_buy_event VALUES(?,?,?,?,?,?)',oid,row['rev'],actor,
          row['updated'],action,row['price'])
    return row


def _list(db,actor,owner,inbox,offset):
    require(not inbox or owner,'forbidden',403)
    require(type(offset) is int and 0<=offset<=100000)
    with db.tx() as tx:
        now=db.now()
        _expire(tx,now)
        rows=tx.rows("""SELECT * FROM scma_buy_offer WHERE (?=1 OR cid=?)
           ORDER BY CASE WHEN state=? OR (state='accepted' AND issue='manual') OR state='review'
           THEN 0 WHEN state IN ('accepted','pending','counter','ordered') THEN 1 ELSE 2 END,
           updated DESC,id LIMIT ? OFFSET ?""",int(inbox),actor,
           'pending' if inbox else 'counter',PAGE+1,offset)
    return dict(owner=owner,now=now,items=[_public(row,inbox) for row in rows[:PAGE]],more=len(rows)>PAGE)


def _price(amount,ceiling):
    require(type(amount) is int and 1<=amount<ceiling,'price')
    return amount


def _create(engine,actor,data):
    pid,vid=canonical_id(data['product']),canonical_id(data['variant'])
    _price(data['price'],10**10)
    require(pid and vid)
    db=engine.db
    def check(tx,now):
        _expire(tx,now)
        require(not tx.one("""SELECT 1 FROM scma_buy_offer WHERE cid=? AND variant=?
                AND state IN ('pending','counter','accepted','ordered','review')""",actor,vid),'duplicate')
        require(tx.one('SELECT COUNT(*) AS n FROM scma_buy_offer WHERE cid=? AND variant=? AND created>?',
                       actor,vid,now-DAY)['n']<3,'daily_limit',429)
    with db.tx() as tx:check(tx,db.now())
    info=_listing(engine,pid,vid,actor)
    price=_price(data['price'],info['listed'])
    oid=secrets.token_hex(12)
    with db.tx() as tx:
        now=db.now()
        check(tx,now)
        tx.do("""INSERT INTO scma_buy_offer(id,cid,product,variant,title,option,url,image,
               listed,price,state,side,rev,created,updated,expires)
               VALUES(?,?,?,?,?,?,?,?,?,?,'pending','buyer',1,?,?,?)""",
              oid,actor,pid,vid,info['title'],info['option'],info['url'],info['image'],
              info['listed'],price,now,now,now+DAY)
        return dict(offer=_public(_event(tx,actor,'create',oid)),now=now)


def _check(tx,actor,owner,data,now):
    oid,rev,op=data['id'],data['rev'],data['op']
    require(type(oid) is str and ORDER_ID.fullmatch(oid) and type(rev) is int and rev>=1)
    row=tx.one('SELECT * FROM scma_buy_offer WHERE id=?',oid)
    require(row and (owner or row['cid']==actor),'forbidden',403)
    require(row['expires']>now and row['state']!='expired','expired')
    require(row['rev']==rev,'changed')
    state=row['state']
    if op in ('pay','attach'):
        require(state=='accepted' and owner==(op=='attach'),'forbidden',403)
        require(row['issue']!='creating','pending')
    elif op=='withdraw':
        require(not owner and state in ('pending','counter'),'forbidden',403)
    else:
        require(state==('pending' if owner else 'counter'),'forbidden',403)
    return row


def _act(engine,actor,owner,data):
    db=engine.db
    op=data['op']
    # Signed account and exact version are checked before and after external reads.
    with db.tx() as tx:
        row=_check(tx,actor,owner,data,db.now())
    info=None
    if op not in ('withdraw','decline'):
        info=_listing(engine,row['product'],row['variant'],row['cid'])
        require((info['title'],info['option'],info['listed'])==(row['title'],row['option'],row['listed']),'changed')
    with db.tx() as tx:
        now=db.now()
        _expire(tx,now)
        row=_check(tx,actor,owner,data,now)
        oid=row['id']
        if op=='pay':
            if row['issue']=='manual':
                return dict(now=now,offer=_public(row),manual=True)
            if row['issue']=='ready':
                return dict(now=now,offer=_public(row),coupon=row['code'])
            require(row['issue'] is None and row['code'] and now+60<row['expires'],'expired')
            tx.do("UPDATE scma_buy_offer SET issue='creating',issued=? WHERE id=?",now,oid)
        else:
            if op=='counter':
                price=_price(data['price'],row['listed'] if owner else row['price'])
                require(not owner or price>row['price'],'price')
                tx.do("""UPDATE scma_buy_offer SET state=?,price=?,side=?,expires=? WHERE id=?""",
                      'counter' if owner else 'pending',price,'shop' if owner else 'buyer',now+DAY,oid)
            elif op=='accept':
                # Do not commit more live offers than the current physical stock.
                # This is not an inventory adjustment; the native order deducts it once.
                n=tx.one("""SELECT COUNT(*) AS n FROM scma_buy_offer
                       WHERE variant=? AND state='accepted' AND expires>?""",row['variant'],now)['n']
                require(n<info['stock'],'stock')
                manual='manual' if getattr(engine,'offers_auto',None) is False else None
                code='SCMO'+secrets.token_hex(12).upper()
                tx.do("""UPDATE scma_buy_offer SET state='accepted',agreed=?,expires=?,code=?,tag=?,issue=? WHERE id=?""",
                      now,now+PAY_WINDOW,code,receipts.tag(code),manual,oid)
            elif op=='attach':
                require(row['issue']=='manual' and row['code'] and data['coupon']==row['code'],'invalid')
                tx.do("UPDATE scma_buy_offer SET issue='ready',issued=? WHERE id=?",now,oid)
            else:
                require(op in ('decline','withdraw'))
                tx.do('UPDATE scma_buy_offer SET state=? WHERE id=?',
                      'declined' if op=='decline' else 'withdrawn',oid)
            tx.do('UPDATE scma_buy_offer SET rev=rev+1,updated=? WHERE id=?',now,oid)
            return dict(now=now,offer=_public(_event(tx,actor,op,oid),owner))
    return _issue(engine,actor,row,now)


def _issue(engine,actor,row,started):
    db,api=engine.db,engine.provider
    rule=None
    stage='review'
    try:
        with api.client() as c:
            rule=canonical_id(codes.issue(api,c,code=row['code'],variant=row['variant'],
                               discount=row['listed']-row['price'],now=started,expires=row['expires']))
        if rule:stage='ready'
    except Stop as exc:
        if exc.reason=='manual':stage='manual'
    except Exception:
        pass
    with db.tx() as tx:
        now=db.now()
        state='review' if stage=='review' else 'accepted' if now<row['expires'] else 'expired'
        require(tx.do("""UPDATE scma_buy_offer SET issue=?,rule=?,state=?,updated=?,rev=rev+1
               WHERE id=? AND rev=? AND issue='creating'""",stage,rule,state,now,row['id'],row['rev']).rowcount==1,'changed')
        current=_event(tx,actor,'issue_'+stage,row['id'])
    require(state!='expired','expired')
    require(state=='accepted','review')
    answer=dict(now=now,offer=_public(current))
    if stage=='manual':answer['manual']=True
    else:answer['coupon']=current['code']
    return answer


def handle(secret,engine,data):
    require(type(data) is dict and type(data.get('proof')) is dict,'session',401)
    op=data.get('op')
    require(type(op) is str and op in FEATURES,'invalid',400)
    actor=auth.verify(data['proof'],secret,time.time())
    owner=auth.is_manager(secret,actor)
    auth.throttle('buyoffer:'+actor,60 if owner else 30)
    require(engine.db and engine.provider and engine.db.desk and engine.db.bid_mode,'offline',503)
    if op in ('mine','inbox'):
        require(data.keys()<={'op','proof','offset'})
        return _list(engine.db,actor,owner,op=='inbox',data.get('offset',0))
    require(scm_desk.ready(engine),'offline',503)
    auth.throttle('buyoffer-write:'+actor,48 if owner else 12)
    if op=='create':
        require(set(data)=={'op','proof','product','variant','price'})
        require(not owner,'owner',403)
        return _create(engine,actor,data)
    extra={'price'} if op=='counter' else {'coupon'} if op=='attach' else set()
    require(set(data)=={'op','proof','id','rev'}|extra,'invalid',400)
    if op=='accept':
        with catalog._PRODUCT_LOCK:return _act(engine,actor,owner,data)
    return _act(engine,actor,owner,data)


def preflight(engine):
    try:
        with engine.provider.client() as c:ok=codes.probe(engine.provider,c)
        engine.offers_auto=ok
        engine.info['offers']='ready' if ok else 'manual'
    except Exception:
        engine.info['offers']='unknown'
    print('SCM BUY OFFERS',engine.info['offers'],flush=True)
    # During the bounded rollout, confirm the same variant lookup and price
    # checks as a shopper, without creating an offer, order or discount.
    try:
        until=json.loads(Path(__file__).with_name('portal_release.json').read_text()).get('offers_until',0)
        if not 0<until-time.time()<=3600:return
        pid='100656459'
        with engine.provider.client() as c:
            item=catalog._product(engine.provider,c,pid)
        vid=next(canonical_id(v['id']) for v in item['variants'] if v.get('inventory_quantity',0)>0)
        info=_listing(engine,pid,vid,None)
        result='verified' if info['stock']>0 and info['listed']>1 else 'changed'
    except Stop as exc:result=exc.reason
    except Exception as exc:result=type(exc).__name__
    print('SCM BUY OFFERS product',result,flush=True)


def install(mcp,secret,engine):
    headers={'Cache-Control':'private, no-store, max-age=0','Vary':'Origin',
             'Access-Control-Allow-Origin':HOST,'Access-Control-Allow-Methods':'POST, OPTIONS',
             'Access-Control-Allow-Headers':'content-type','X-Content-Type-Options':'nosniff',
             'Referrer-Policy':'no-referrer'}
    @mcp.custom_route('/scm/offers.js',methods=['GET'])
    async def offer_script(request):
        return Response((Path(__file__).parent/'storefront'/'offers.js').read_bytes(),
                        headers=headers,media_type='text/javascript')

    @mcp.custom_route('/scm/offers',methods=['POST','OPTIONS'])
    async def offers_api(request):
        try:
            require(request.headers.get('origin')==HOST,'forbidden',403)
            if request.method=='OPTIONS':return Response(status_code=204,headers=headers)
            require(request.headers.get('content-type','').split(';')[0].strip()=='application/json','invalid',400)
            body=bytearray()
            async for chunk in request.stream():
                require(len(body)+len(chunk)<=3072,'invalid',413)
                body.extend(chunk)
            try:data=json.loads(body)
            except (ValueError,RecursionError):raise Stop('invalid',400)
            out=await run_in_threadpool(handle,secret,engine,data)
            return JSONResponse(out,headers=headers)
        except Stop as exc:
            return JSONResponse(dict(error=exc.reason),headers=headers,status_code=exc.status)
        except Exception:
            return JSONResponse(dict(error='service'),headers=headers,status_code=503)
