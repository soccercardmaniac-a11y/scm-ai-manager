"""Negotiations for existing SCM retail variants. No new product or auction is created."""
import json
import re
import secrets
import time
import unicodedata
from pathlib import Path

from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response

import scm_desk
import scm_identity as auth
import scm_mcp_catalog as catalog
import scm_shipping_orders as feed
import scm_offer_codes as codes
import scm_offer_mail as mail
import scm_offer_policy as policy
import scm_offer_receipts as receipts
import scm_retail_filter as retail
from scm_evidence import canonical_id
from scm_identity import HOST, Stop, require

DAY = 86400
PAY_WINDOW = 12*3600
PAGE = 40
SCHEMA = policy.SCHEMA + """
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
CREATE INDEX IF NOT EXISTS scma_buy_history ON scma_buy_offer(cid,variant);
CREATE INDEX IF NOT EXISTS scma_buy_customer ON scma_buy_offer(cid,updated);
CREATE INDEX IF NOT EXISTS scma_buy_expiry ON scma_buy_offer(state,expires);
CREATE INDEX IF NOT EXISTS scma_buy_variant ON scma_buy_offer(variant,state);
CREATE INDEX IF NOT EXISTS scma_buy_product ON scma_buy_offer(product,updated);
CREATE TABLE IF NOT EXISTS scma_buy_event(
 offer TEXT NOT NULL, rev INTEGER NOT NULL, actor TEXT NOT NULL, at INTEGER NOT NULL,
 action TEXT NOT NULL, price INTEGER NOT NULL, PRIMARY KEY(offer,rev),
 FOREIGN KEY(offer) REFERENCES scma_buy_offer(id))
"""
FEATURES = {'mine','basket','inbox','eligibility','create','accept','decline','counter','pay','attach','settings','configure','offerMail'}

ORDER_ID = re.compile(r'[a-f0-9]{24}')


def _retail_product(product,pid):
    return (pid and pid!='100742234' and type(product) is dict and
            canonical_id(product.get('id'))==pid and product.get('published_on') and
            product.get('name') and type(product.get('variants')) is list and
            not any(retail._private(product.get(k)) for k in ('name','alias','product_type','tags')))


def _partner(tx,pid):
    return tx.one("""SELECT p.stage,p.variants,p.cid,a.active FROM scma_partner_product p
                     LEFT JOIN scma_partner a ON a.cid=p.cid WHERE p.pid=?""",pid)


def _retail_variant(tx,pid,v,partner):
    if type(v) is not dict:return False
    vid=canonical_id(v.get('id'))
    sku=str(v.get('sku') or '')
    if (not vid or canonical_id(v.get('product_id'))!=pid or v.get('requires_shipping') is not True
            or v.get('gift_card') or retail._private(v.get('sku')) or retail._private(v.get('title'))
            or sku.upper().startswith(feed._SERVICE) or retail._reserved_product(tx,pid,vid)):return False
    if partner:
        return bool(partner['active'] and partner['stage']=='published' and sku and
                    json.loads(partner['variants']).get(vid)==sku)
    return not sku.upper().startswith(('SCM-SP-','SCM-SI-'))


def _url(product):
    alias=product.get('alias') or ''
    return '/'+alias if re.fullmatch('[a-z0-9_-]{1,210}',alias,re.I) else ''


def _listing(engine,pid,vid,buyer):
    """Use the sellable retail price and stock at Sapo at each price commitment."""
    require(pid and vid and pid!='100742234','unavailable')
    with engine.provider.client() as c:
        product=catalog._product(engine.provider,c,pid)
    require(_retail_product(product,pid),'unavailable')
    candidates=[v for v in product['variants'] if type(v) is dict and canonical_id(v.get('id'))==vid]
    require(len(candidates)==1,'unavailable')
    v=candidates[0]
    with engine.db.tx() as tx:
        partner=_partner(tx,pid)
        require(_retail_variant(tx,pid,v,partner),'unavailable')
        require(not partner or partner['cid']!=buyer,'owner',403)
    stock=v.get('inventory_quantity')
    require(type(stock) is int and stock>0,'stock')
    price=catalog.vnd(v.get('price'))
    require(1<price<=10**9,'price')
    option=v.get('title') or v.get('option1') or ''
    return dict(title=product['name'][:220],option=option[:120] if option!='Default Title' else '',
                listed=price,image=feed._product_images(pid,product).get(vid,''),
                url=_url(product),stock=stock)


def _normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFD',text.casefold().replace('đ','d'))
                   if not unicodedata.combining(c))


def _option(tx,product,query=''):
    """Return public listing fields and owner-only preferences, no internal SKU or seller ID."""
    pid=canonical_id(product.get('id')) if type(product) is dict else None
    if not _retail_product(product,pid):return
    if query:
        parts=[pid,product['name'],product.get('alias')]
        for v in product['variants']:
            if type(v) is dict:parts.extend([v.get('sku'),v.get('title')])
        if query not in _normalize(' '.join(str(s) for s in parts if s)):return
    partner=_partner(tx,pid)
    variants=[v for v in product['variants'] if _retail_variant(tx,pid,v,partner)
              and 1<catalog.vnd(v.get('price'))<=10**9]
    if not variants:return
    stock=sum(max(0,v['inventory_quantity']) for v in variants if type(v.get('inventory_quantity')) is int)
    vid=canonical_id(variants[0]['id'])
    return dict(product=pid,title=product['name'][:220],url=_url(product),stock=stock,
                image=feed._product_images(pid,product).get(vid,''),
                enabled=policy.enabled(tx,pid),
                sellerPaused=bool(partner and not policy.seller_enabled(tx,partner['cid'])))


def _settings(engine,data):
    require(data.keys()<={'op','proof','page','q'})
    page,q=data.get('page',1),data.get('q','')
    require(type(page) is int and 1<=page<=1000 and type(q) is str and len(q)<=80)
    query=_normalize(q.strip())
    pid=canonical_id(query)
    db,api=engine.db,engine.provider
    # Limit reads even if most of a catalogue page consists of private payment items.
    with api.client() as c:
        for current in range(page,min(page+3,1001)):
            if pid:
                import httpx
                try:rows=[catalog._product(api,c,pid)]
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code!=404:raise
                    rows=[]
            else:
                rows=api.read(c,'products.json',published_status='published',limit=50,page=current)['products']
            require(type(rows) is list and len(rows)<=50,'service')
            with db.tx() as tx:
                items=[item for obj in rows if (item:=_option(tx,obj,query))]
                result=dict(owner=True,now=db.now(),enabled=policy.shop_enabled(tx),rev=policy.revision(tx),
                            products=items,page=page,more=not pid and len(rows)==50 and current<1000,
                            nextPage=current+1)
            if items or not result['more']:break
    return result


def _configure(engine,actor,data):
    require(set(data)=={'op','proof','product','rev','enabled'})
    target,value,rev=data['product'],data['enabled'],data['rev']
    require(type(value) is bool and type(rev) is int and 0<=rev<2**53)
    require(target=='all' or canonical_id(target))
    db,api=engine.db,engine.provider
    if target!='all':
        pid=canonical_id(target)
        with api.client() as c:product=catalog._product(api,c,pid)
    with db.tx() as tx:
        require(rev==policy.revision(tx),'changed')
        now=db.now()
        if target=='all':
            policy.set_shop(tx,value,actor,now)
        else:
            require(_option(tx,product),'unavailable')
            policy.set_product(tx,pid,value,actor,now)
        return dict(now=now,enabled=value,rev=policy.revision(tx))


def _public(r,shop=False,*,reviewer=False):
    row={k:r[k] for k in ('id','product','variant','title','option','image','url','listed',
                          'price','state','side','rev','updated','expires')}
    if shop:
        row['customer']=r['cid']
        if r['oid']:row['order']=r['oid']
    if not reviewer and r['state']=='accepted' and r['issue']=='manual':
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
    mail.enqueue(tx,row,actor,action)
    return row


# Use the exact same scope for inbox pagination and each reply. The warehouse
# binding and variant mapping are server-side records, never client claims.
_REVIEW_SCOPE="""o.cid<>? AND EXISTS (
    SELECT 1 FROM scma_partner_product p
     WHERE p.pid=o.product AND p.cid=? AND p.stage='published'
       AND NOT EXISTS (SELECT 1 FROM scma_retail_hidden WHERE pid=p.pid)
       AND EXISTS (SELECT 1 FROM json_each(CASE WHEN json_valid(p.variants) THEN p.variants ELSE '{}' END) v
                   WHERE v.key=o.variant AND v.type='text' AND length(v.value)>0)
)"""


def _list(db,actor,owner,inbox,offset):
    require(type(offset) is int and 0<=offset<=100000)
    with db.tx() as tx:
        partner=not owner and policy.may_review(tx,actor)
        require(not inbox or owner or partner,'forbidden',403)
        now=db.now()
        _expire(tx,now)
        scope,args=('o.cid=?',(actor,)) if not inbox else (
            ('1',()) if owner else (_REVIEW_SCOPE,(actor,actor)))
        rows=tx.rows("""SELECT o.* FROM scma_buy_offer o WHERE """+scope+"""
           ORDER BY CASE WHEN state=? OR (state='accepted' AND issue='manual') OR state='review'
           THEN 0 WHEN state IN ('accepted','pending','counter','ordered') THEN 1 ELSE 2 END,
           updated DESC,id LIMIT ? OFFSET ?""",*args,
           'pending' if inbox else 'counter',PAGE+1,offset)
        pref=mail.preference(tx,actor)
    return dict(owner=owner,partnerReviews=partner,now=now,more=len(rows)>PAGE,offerMail=pref,
                items=[_public(row,inbox and owner,reviewer=inbox and partner) for row in rows[:PAGE]])


def _price(amount,ceiling):
    require(type(amount) is int and 1<=amount<ceiling,'price')
    return amount


def _create(engine,actor,data):
    pid,vid=canonical_id(data['product']),canonical_id(data['variant'])
    _price(data['price'],10**10)
    require(pid and vid)
    db=engine.db
    def check(tx):
        require(policy.accepting(tx,pid),'disabled')
        # Any previous offer counts, including duplicates allowed under the old policy.
        require(not tx.one('SELECT 1 FROM scma_buy_offer WHERE cid=? AND variant=? LIMIT 1',
                           actor,vid),'duplicate')
    with db.tx() as tx:check(tx)
    info=_listing(engine,pid,vid,actor)
    price=_price(data['price'],info['listed'])
    oid=secrets.token_hex(12)
    with db.tx() as tx:
        now=db.now()
        # Ledger transactions serialize this final check and insert across workers.
        check(tx)
        _expire(tx,now)
        if 'lang' in data:mail.language(tx,actor,data['lang'])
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
    require(row,'forbidden',403)
    reviewer=not owner and row['cid']!=actor
    if reviewer:
        require(op in ('accept','decline','counter') and policy.may_review(tx,actor)
                and tx.one('SELECT 1 FROM scma_buy_offer o WHERE o.id=? AND '+_REVIEW_SCOPE,
                           oid,actor,actor),'forbidden',403)
    shop=owner or reviewer
    if shop:require(row['cid']!=actor,'forbidden',403)
    require(row['expires']>now and row['state']!='expired','expired')
    require(row['rev']==rev,'changed')
    state=row['state']
    if op in ('pay','attach'):
        require(state=='accepted' and owner==(op=='attach'),'forbidden',403)
        require(row['issue']!='creating','pending')
    else:
        require(state==('pending' if shop else 'counter'),'forbidden',403)
        require(shop or op!='counter','duplicate')
    return row,shop


def _act(engine,actor,owner,data):
    db=engine.db
    op=data['op']
    # Signed account and exact version are checked before and after external reads.
    with db.tx() as tx:
        row,shop=_check(tx,actor,owner,data,db.now())
    info=None
    if op!='decline':
        info=_listing(engine,row['product'],row['variant'],row['cid'])
        require((info['title'],info['option'],info['listed'])==(row['title'],row['option'],row['listed']),'changed')
    with db.tx() as tx:
        now=db.now()
        _expire(tx,now)
        row,shop=_check(tx,actor,owner,data,now)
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
                price=_price(data['price'],row['listed'])
                require(price>row['price'],'price')
                tx.do("""UPDATE scma_buy_offer SET state='counter',price=?,side='shop',expires=? WHERE id=?""",
                      price,now+DAY,oid)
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
                require(op=='decline')
                tx.do("UPDATE scma_buy_offer SET state='declined' WHERE id=?",oid)
            tx.do('UPDATE scma_buy_offer SET rev=rev+1,updated=? WHERE id=?',now,oid)
            return dict(now=now,offer=_public(_event(tx,actor,op,oid),owner,reviewer=shop and not owner))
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
    if op in ('settings','configure'):
        require(owner,'forbidden',403)
        if op=='settings':return _settings(engine,data)
        require(scm_desk.ready(engine),'offline',503)
        auth.throttle('buyoffer-write:'+actor,48)
        return _configure(engine,actor,data)
    if op=='basket':
        require(set(data)=={'op','proof'})
        with engine.db.tx() as tx:
            now=engine.db.now()
            rows=tx.rows("""SELECT * FROM scma_buy_offer WHERE cid=? AND state='accepted'
                       AND expires>? AND oid IS NULL ORDER BY expires,id LIMIT ?""",actor,now,PAGE+1)
        return dict(now=now,items=[_public(r) for r in rows[:PAGE]],more=len(rows)>PAGE)
    if op in ('mine','inbox'):
        require(data.keys()<={'op','proof','offset'})
        return _list(engine.db,actor,owner,op=='inbox',data.get('offset',0))
    if op=='eligibility':
        pid=canonical_id(data.get('product'))
        require(pid and set(data)=={'op','proof','product'})
        with engine.db.tx() as tx:
            rows=tx.rows("""SELECT DISTINCT variant FROM scma_buy_offer
                            WHERE cid=? AND product=? ORDER BY variant""",actor,pid)
        return dict(now=engine.db.now(),offered=[r['variant'] for r in rows])
    require(scm_desk.ready(engine),'offline',503)
    auth.throttle('buyoffer-write:'+actor,48 if owner else 12)
    if op=='offerMail':
        return mail.save(engine.db,actor,data)
    if op=='create':
        require(set(data)-{'lang'}=={'op','proof','product','variant','price'}
                and data.get('lang','vi') in ('vi','en'))
        require(not owner,'owner',403)
        return _create(engine,actor,data)
    extra={'price'} if op=='counter' else {'coupon'} if op=='attach' else set()
    require(set(data)=={'op','proof','id','rev'}|extra,'invalid',400)
    if op=='accept':
        with catalog._PRODUCT_LOCK:return _act(engine,actor,owner,data)
    return _act(engine,actor,owner,data)


def _restore_checkout(engine):
    """Single repair of a reviewed payment, using only existing Sapo records."""
    db,api=engine.db,engine.provider
    start,rid=1798816500,'2322530'
    if not start+60<=db.now()<start+PAY_WINDOW:return
    with db.tx() as tx:
        matches=tx.rows("""SELECT * FROM scma_buy_offer WHERE title LIKE '%Gvardiol%'
                    AND title LIKE '%A-JV%' AND listed=300000 AND price=250000
                    AND agreed>=? AND issued<?""",start,start+60)
        require(len(matches)==1,'candidate')
        row=matches[0]
        if row['state']!='review' or row['issue']!='review':return
        require(row['oid'] is None and row['rule'] is None and row['issued']>=row['agreed']
                and row['expires']==row['agreed']+PAY_WINDOW and receipts.CODE.fullmatch(row['code'])
                and row['tag']==receipts.tag(row['code']),'identity')
        require(tx.one("""SELECT 1 FROM scma_buy_event WHERE offer=? AND rev=?
                     AND action='issue_review' AND actor=?""",row['id'],row['rev'],row['cid']),'history')
    info=_listing(engine,row['product'],row['variant'],row['cid'])
    require(all(info[k]==row[k] for k in ('title','option','listed')),'listing')
    with api.client() as c:
        # The filtered orders feed can be spuriously empty on Sapo Web.
        recent=api.read(c,'orders.json',limit=50,page=1)['orders']
        require(type(recent) is list and 0<len(recent)<=50
                and any(0<codes.instant(o.get('created_on'))<row['agreed'] for o in recent),'coverage')
        for order in recent:
            stamp=codes.instant(order.get('created_on'))
            require(stamp>0,'date')
            if stamp<row['agreed']:continue
            require(receipts.marker(order) not in (row['tag'],'multiple') and order.get('line_items')
                    and all(canonical_id(i.get('variant_id')) not in (None,row['variant'])
                            for i in order['line_items']),'order')
        rule=api.read(c,'price_rules/'+rid+'.json')['price_rule']
        if rule.get('status') not in ('active','enabled','running','ongoing') or not all(
                x is False for x in rule.get('combines_with',{}).values()):
            status=rule.get('status')
            print('SCM OFFER REPAIR policy',status if re.fullmatch('[a-z_]{1,22}',str(status)) else 'other',
                  {k:(v if type(v) is bool else 'null' if v is None else 'empty' if v in ([],{},'')
                   else type(v).__name__) for k,v in rule.get('combines_with',{}).items()
                   if re.fullmatch('[a-z_]{1,45}',k)},flush=True)
            return
        require(rule.get('times_used')==0 and rule.get('suggest_enabled') is False,'unused')
        codes.readback(api,c,rid=rid,code=row['code'],variant=row['variant'],
                       discount=row['listed']-row['price'],now=row['issued'],expires=row['expires'])
    with db.tx() as tx:
        now=db.now()
        require(tx.one('SELECT * FROM scma_buy_offer WHERE id=?',row['id'])==row,'changed')
        busy=tx.one("""SELECT COUNT(*) AS n FROM scma_buy_offer WHERE variant=? AND
                       ((state='accepted' AND expires>?) OR (state='ordered' AND oid IS NULL))""",
                    row['variant'],now)['n']
        require(busy<info['stock'] and not tx.one('SELECT 1 FROM scma_buy_offer WHERE rule=?',rid),'stock')
        require(tx.do("""UPDATE scma_buy_offer SET state='accepted',issue='ready',rule=?,rev=rev+1,updated=?
                 WHERE id=? AND rev=? AND state='review' AND issue='review' AND oid IS NULL AND expires>?""",
                 rid,now,row['id'],row['rev'],now).rowcount==1,'changed')
        tx.do("INSERT INTO scma_buy_event VALUES(?,?,'sapo',?,'issue_ready',?)",
              row['id'],row['rev']+1,now,row['price'])
    with db.tx() as tx:
        saved=tx.one('SELECT * FROM scma_buy_offer WHERE id=?',row['id'])
        require(saved==dict(row,state='accepted',issue='ready',rule=rid,rev=row['rev']+1,updated=now),'verify')
        require(_public(saved)['state']=='accepted' and _public(saved,True)['state']=='accepted','display')
    print('SCM OFFER REPAIR verified accepted ready unchanged_expiry existing_unused_code',flush=True)


def preflight(engine):
    try:
        with engine.provider.client() as c:ok=codes.probe(engine.provider,c)
        engine.offers_auto=ok
        engine.info['offers']='ready' if ok else 'manual'
    except Exception:
        engine.info['offers']='unknown'
    print('SCM BUY OFFERS',engine.info['offers'],flush=True)
    try:
        if engine.offers_auto:
            with catalog._PRODUCT_LOCK:_restore_checkout(engine)
    except Stop as exc:
        print('SCM OFFER REPAIR stopped',exc.reason if exc.reason in ('candidate','identity','history','listing',
              'coverage','date','order','unused','review','changed','stock','verify','display','unavailable') else 'check',flush=True)
    except Exception as exc:print('SCM OFFER REPAIR stopped',type(exc).__name__,flush=True)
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

    @mcp.custom_route('/scm/offers/availability',methods=['GET','OPTIONS'])
    async def offer_availability(request):
        public={**headers,'Access-Control-Allow-Methods':'GET, OPTIONS'}
        if request.method=='OPTIONS':return Response(status_code=204,headers=public)
        pid=canonical_id(request.query_params.get('product'))
        db=engine.db
        allowed=False
        if (pid and pid!='100742234' and request.query_params.multi_items()==[('product',pid)]
                and db and db.desk and db.bid_mode and scm_desk.ready(engine)):
            try:allowed=await run_in_threadpool(policy.availability,db,pid)
            except Exception:return JSONResponse(dict(enabled=False),headers=public,status_code=503)
        return JSONResponse(dict(enabled=allowed),headers=public)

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
