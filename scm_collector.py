"""SCM card discovery, private favourites and opt-in reminders."""
from hashlib import sha256
import json
import re
import time
from pathlib import Path
from threading import Thread

from starlette.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool
import scm_identity as auth
import scm_reminder_mail as reminders
from scm_identity import HOST, Stop, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_follow(
 cid TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('card','sale','search')),
 ref TEXT NOT NULL, criteria TEXT NOT NULL, created INTEGER NOT NULL,
 PRIMARY KEY(cid,kind,ref)) WITHOUT ROWID;
""" + reminders.SCHEMA
DIR=Path(__file__).parent/'storefront'
FIELDS={'q','type','team','nation','player','season','set','brand','grade','run','stock','offer','category','min','max'}
LIMITS={'card':300,'sale':100,'search':30}
HEAD={'Access-Control-Allow-Origin':HOST,'X-Content-Type-Options':'nosniff','Vary':'Origin',
      'Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'GET, OPTIONS, POST',
      'Referrer-Policy':'no-referrer','Cache-Control':'private, no-store'}
def clean(data):
    require(type(data) is dict and data.keys()<=FIELDS,'invalid',400)
    result={}
    for k,v in data.items():
        require(type(v) is str and len(v)<=120 and not re.search(r'[\x00-\x1f\ud800-\udfff]',v),'invalid',400)
        v=v.strip()
        if not v: continue
        if k in ('min','max'):require(re.fullmatch('[0-9]{1,12}',v),'invalid',400)
        if k=='run':require(re.fullmatch(r'(?:<=|/)?[1-9][0-9]{0,5}',v),'invalid',400)
        result[k]=v
    require(int(result.get('min',0))<=int(result.get('max',10**12)),'range',400)
    return result

def watches(tx,cid):
    items=[]
    for r in tx.rows('SELECT * FROM scma_follow WHERE cid=? ORDER BY created DESC,ref',cid):
        kind,ref=r['kind'],r['ref']
        if kind=='card' and ref.startswith('lot:'):
            kind,ref='lot',ref[4:]
        items.append(dict(kind=kind,ref=ref,filters=json.loads(r['criteria']),at=r['created']))
    return items

def auction(tx,ref,now):
    from scm_desk import SHARE_OFFSET, SHARE_LIMIT
    from scm_nonpayment import conflict
    if not SHARE_OFFSET<int(ref)<SHARE_LIMIT:return
    row=tx.one("""SELECT s.stop,s.lot,i.title,r.source,
        CASE WHEN s.bids=0 THEN i.opening ELSE s.price END AS price FROM scma_share h
        JOIN scma_sale s ON s.lot=h.lot JOIN scma_item i ON i.id=s.lot
        LEFT JOIN scma_relist r ON r.child=i.id
        WHERE h.id=? AND i.phase='listed' AND s.status='open' AND s.start<=? AND s.stop>?""",int(ref)-SHARE_OFFSET,now,now)
    if row and not (row['source'] and conflict(tx,row['lot'])):return row

def events(tx,cid,now):
    import scm_discovery as index
    subs=tx.rows("SELECT * FROM scma_follow WHERE cid=? AND kind IN ('sale','search')",cid)
    if not subs:return []
    result=[]
    for r in subs:
        if r['kind']!='sale':continue
        row=auction(tx,r['ref'],now)
        if row and row['stop']-now<=reminders.WINDOW:
            result.append(dict(key='watch:'+r['ref']+':'+str(row['stop']),at=max(r['created'],row['stop']-600),
                kind='bid',title='Phiên theo dõi sắp kết thúc',body=row['title'],
                target='/dau-gia?page='+r['ref']))
    searches=[(r['created'],json.loads(r['criteria'])) for r in subs if r['kind']=='search']
    if searches:
        latest=sorted((p for p in index.catalog() if p['available'] and now-90*86400<=p['created']<=now),
                      key=lambda p:p['created'],reverse=True)
        for p in latest:
            if any(p['created']>since and index.matches(p,f) for since,f in searches):
                result.append(dict(key='discovery:'+p['id'],at=p['created'],kind='discovery',
                    title='Hàng mới khớp tìm kiếm đã lưu',body=p['title'],target='/account#scm-saved-'+p['id']))
                if len(result)>=45:break
    return result

def _email_request(engine,cid,data):
    # Cached clients still post a bell-only follow. Never infer consent from those,
    # accept a recipient address from the request, or look up a profile inside a write.
    require(set(data)=={'op','kind','ref','email','lang'} and data['op']=='follow'
            and data['kind']=='sale' and data['email'] is True and data['lang'] in ('en','vi')
            and type(data['ref']) is str and re.fullmatch('[1-9][0-9]{0,12}',data['ref']))
    db=engine.db
    with db.tx() as tx:
        require(auction(tx,data['ref'],db.now()),'closed')
        if not reminders.ready(engine) or not reminders.allowed(tx,cid):return None
    auth.throttle('watch-email:'+cid,24)
    try:
        address=reminders.recipient(engine,cid)
    except Exception:
        return None
    if address and engine.db is db and reminders.ready(engine):
        return data['lang']


def change(tx,cid,data,now,*,email_lang=None):
    import scm_discovery as index
    kind=data.get('kind')
    add=data['op']=='follow'
    require(type(kind) is str and (kind in LIMITS or kind=='lot'))
    encoded='{}'
    if kind=='search' and add:
        require(set(data)=={'op','kind','filters'})
        filters=clean(data['filters'])
        require(filters and filters!={'category':'all'})
        encoded=json.dumps(filters,ensure_ascii=False,sort_keys=True,separators=(',',':'))
        ref=sha256(encoded.encode()).hexdigest()[:24]
    else:
        require(set(data)=={'op','kind','ref'})
        ref=data['ref']
        require(type(ref) is str and re.fullmatch('[a-f0-9]{24}' if kind=='search' else '[1-9][0-9]{0,12}',ref))
        if add and kind=='sale' and email_lang and reminders.allowed(tx,cid):
            encoded=reminders.OPTIONS[email_lang]
        if add and kind=='card':require(any(p['id']==ref for p in index.catalog()),'unavailable')
        if add and kind in ('sale','lot'):require(auction(tx,ref,now),'closed')
        # Both types of favourites share the card quota. Only 'sale' opts into reminders.
        if kind=='lot':kind,ref='card','lot:'+ref
    if not add:
        tx.do('DELETE FROM scma_follow WHERE cid=? AND kind=? AND ref=?',cid,kind,ref)
    else:
        if kind=='sale':
            tx.do("""DELETE FROM scma_follow WHERE cid=? AND kind='sale' AND created<?
                AND NOT EXISTS (SELECT 1 FROM scma_share h JOIN scma_sale s ON h.lot=s.lot
                 WHERE s.status='open' AND s.stop>? AND h.id+10000=CAST(scma_follow.ref AS INTEGER))""",cid,now-7*86400,now)
        tx.do('INSERT OR IGNORE INTO scma_follow VALUES(?,?,?,?,?)',cid,kind,ref,encoded,now)
        if kind=='sale' and encoded!='{}':
            tx.do("UPDATE scma_follow SET criteria=? WHERE cid=? AND kind='sale' AND ref=? AND criteria='{}'",
                  encoded,cid,ref)
        require(tx.one('SELECT count(*) AS n FROM scma_follow WHERE cid=? AND kind=?',cid,kind)['n']<=LIMITS[kind],'limit')

def handle(engine,secret,data):
    import scm_discovery as index
    require(type(data) is dict and type(data.get('op')) is str,'invalid',400)
    op=data['op']
    if op=='search':
        require(set(data)=={'op','filters'})
        f=clean(data['filters'])
        items=index.catalog()
        require(items,'starting',503)
        return dict(ids=[p['id'] for p in items if index.matches(p,f)])
    if op=='lots':
        import scm_featured
        require(set(data)=={'op','filters'})
        filters=clean(data['filters'])
        db=engine.db
        require(db and db.desk and db.bid_mode,'service',503)
        now=db.now()
        if not db.live:return dict(now=now,lots=[])
        return dict(now=now,lots=[p for p in scm_featured.read_lots(db,now) if index.matches_auction(p,filters)])
    proof=data.pop('proof',None)
    require(type(proof) is dict,'session',401)
    cid=auth.verify(proof,secret,time.time())
    db=engine.db
    require(db and db.desk and db.bid_mode,'service',503)
    auth.throttle('collector:'+cid,60)
    if op.startswith('vault'):
        import scm_vault
        return scm_vault.handle(engine,cid,data,auth.is_manager(secret,cid))
    require(op in ('follow','unfollow') or data=={'op':'mine'},'invalid',400)
    lang=None
    if 'email' in data:
        lang=_email_request(engine,cid,data)
        data={key:data[key] for key in ('op','kind','ref')}
    with db.tx() as tx:
        if op!='mine':change(tx,cid,data,db.now(),email_lang=lang)
        return dict(items=watches(tx,cid))

def refresh(engine):
    import scm_discovery as index
    import scm_reports
    while True:
        try:
            if not engine.db or not engine.db.desk:
                time.sleep(20)
                continue
            index.refresh(engine)
            cat=index.catalog()
            print('SCM DISCOVERY',dict(count=len(cat),singles=sum(bool(x['single']) for x in cat),
                 offers=sum(bool(x['offer']) for x in cat if x['single']),sale=sum(x['compare']>x['price'] for x in cat),
                 images=sum(bool(x['image']) for x in cat),dated=sum(bool(x['created']) for x in cat)),flush=True)
        except Exception as e:
            print('SCM DISCOVERY retry',type(e).__name__,flush=True)
            time.sleep(90)
            continue
        try:
            scm_reports.refresh(engine)
            print('SCM REPORTS refreshed',flush=True)
        except Exception as e:
            print('SCM REPORTS retry',type(e).__name__,flush=True)
        time.sleep(300)

def install(mcp,secret,engine):
    import scm_discovery as index
    import scm_reports
    scm_reports.install(mcp,engine)
    Thread(target=refresh,args=(engine,),daemon=True).start()

    @mcp.custom_route('/scm/collect.js',methods=['GET'])
    async def script(request):
        from scm_lixi_home import day_two_entry
        js='\n;\n'.join((DIR/(name+'.js')).read_text(encoding='utf8') for name in ('collector-cart','collector','collector-detail','reports','vault'))
        return Response(day_two_entry(time.time())+js,headers={**HEAD,'Cache-Control':'public,max-age=60'},media_type='text/javascript')

    @mcp.custom_route('/scm/collect',methods=['POST','GET','OPTIONS'])
    async def endpoint(request):
        try:
            if request.method=='GET':
                items=await run_in_threadpool(index.catalog)
                require(items,'starting',503)
                return JSONResponse(items,headers={**HEAD,'Cache-Control':'public,max-age=30'})
            require(request.headers.get('origin')==HOST,'forbidden',403)
            if request.method=='OPTIONS':return Response(status_code=204,headers=HEAD)
            require(request.headers.get('content-type','').split(';')[0].lower().strip()=='application/json','invalid',415)
            raw=bytearray()
            async for chunk in request.stream():
                require(len(raw)+len(chunk)<=8192,'invalid',413)
                raw.extend(chunk)
            try:data=json.loads(raw)
            except (ValueError,RecursionError):raise Stop('invalid',400)
            if isinstance(data,dict) and data.get('op') in ('lots','search') and request.client:
                auth.throttle('browse:'+request.client.host,240)
            response=await run_in_threadpool(handle,engine,secret,data)
            return JSONResponse(response,headers=HEAD)
        except Stop as exc:return JSONResponse(dict(error=exc.reason),status_code=exc.status,headers=HEAD)
        except Exception:return JSONResponse(dict(error='service'),status_code=503,headers=HEAD)
