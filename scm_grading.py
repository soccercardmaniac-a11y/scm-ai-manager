"""Public certificate lookup and bounded recent results. The source sheet stays private."""
import base64
import collections
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import threading
import time
import unicodedata
import zlib

from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response

import scm_identity as auth
from scm_identity import HOST, Stop, require

ROOT=Path(__file__).resolve().parent/'grading'
KEYS=('code','rating','grade','surface','edges','corners','insert','player','series')
RATINGS={'Gem MT','MT','NM-MT','NM','EX-MT','EX','VG-EX','VG','G','FR','PR','Poor','Good','Fair'}
MAX_BODY=3_000_000
MAX_ROWS=12000
RECENT_LIMIT=40
CORS={'Vary':'Origin','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
      'Access-Control-Allow-Origin':HOST,'Access-Control-Allow-Methods':'POST, OPTIONS',
      'Access-Control-Allow-Headers':'content-type','Cache-Control':'no-store'}


def code(value, *, lookup=False):
    if type(value)!=str or len(value)>40:return ''
    raw=value.strip().upper()
    if lookup:raw=raw.removeprefix('#').strip()
    match=re.fullmatch(r'(SCGR|SGCR)?[ \t]*([0-9]{1,10})',raw)
    if not match or not (lookup or match[1]) or not int(match[2]):return ''
    return (match[1] or 'SCGR')+match[2]


def score(value):
    value=value.strip().replace(',','.')
    if not re.fullmatch(r'(?:[1-9](?:\.[05])?|10(?:\.0)?|0\.5)',value):return ''
    return value.removesuffix('.0')


def label(value):
    value=' '.join(unicodedata.normalize('NFC',value).split())
    require(len(value)<=160 and not re.search(
        r'[@<>]|https?:|www\.|\.com\b|\.vn\b|^(?:[=+]|#(?:N/A|REF|VALUE|DIV/0|ERROR))|'
        r'(?:[0-9][ .()-]?){9}|\b(?:sđt|email|zalo|khách hàng|mã khách|grade\s*[0-9]+)\b',value,re.I)
        and not any(unicodedata.category(c) in ('Cc','Cf','Cs') for c in value),'invalid_text')
    return value


def prepare(rows):
    """Input has only sheet row no. and A,D,E,F,G,H,J,K,L,M. Never transmit notes or buyer IDs."""
    require(type(rows) is list and 0<len(rows)<=MAX_ROWS,'empty',400)
    counts=collections.Counter()
    seen=set()
    for row in rows:
        require(type(row) is list and len(row)==11 and type(row[0]) is int and 3<=row[0]<=1000000
                and row[0] not in seen and all(type(v) is str and len(v)<=512 for v in row[1:]),'invalid',400)
        counts[code(row[1])]+=1
        seen.add(row[0])
    cards={}
    issues=[]
    for n,raw,rating,grade,surface,edges,corners,_,insert,player,series in rows:
        try:
            cert=code(raw)
            require(cert,'invalid_code')
            require(counts[cert]==1,'duplicate')
            require(grade.strip() not in ('','0','0.0','0,0','#N/A'),'draft')
            grades=list(map(score,(grade,surface,edges,corners)))
            require(all(grades) and rating.strip() in RATINGS,'invalid_score')
            insert,player,series=map(label,(insert,player,series))
            require(player.strip('-# /') and series.strip('-# /'),'incomplete')
            cards[cert]=dict(zip(KEYS,[cert,rating.strip(),*grades,insert,player,series]))
        except Stop as error:
            issues.append(dict(row=n,reason=error.reason))
    return cards,issues


def encode(cards):
    body=json.dumps(list(sorted(cards.values(),key=lambda c:c['code'])),
            separators=(',',':'),ensure_ascii=False,sort_keys=True).encode()
    # A merged snapshot must also remain readable after a restart.
    require(len(cards)<=MAX_ROWS and len(body)<MAX_BODY*2,'size',413)
    return zlib.compress(body,9)


def decode(raw):
    dec=zlib.decompressobj()
    body=dec.decompress(raw,MAX_BODY*2)
    require(dec.eof and not dec.unused_data and len(body)<MAX_BODY*2,'service',503)
    values=json.loads(body)
    require(type(values) is list and 0<len(values)<=MAX_ROWS and all(type(c) is dict and
             set(c)==set(KEYS) for c in values),'service',503)
    cards,errors=prepare([[i,*[c[k] for k in KEYS[:6]],'',*[c[k] for k in KEYS[6:]]]
                         for i,c in enumerate(values,3)])
    require(not errors and all(cards.get(c['code'])==c for c in values),'service',503)
    return cards


def seed():
    # One-time, whitelisted bootstrap in the private deployment. Owner uploads take precedence.
    meta=os.environ.get('SCM_GRADING_SEED','')
    require(re.fullmatch('[a-f0-9]{64}:[1-9][0-9]?',meta),'service',503)
    sha,n=meta.split(':')
    raw=base64.b64decode(''.join(os.environ['SCM_GRADING_PART_'+str(i)] for i in range(int(n))),validate=True)
    require(hashlib.sha256(raw).hexdigest()==sha,'service',503)
    return decode(raw)


class Registry:
    def __init__(self,db,secret,info):
        self.db=db
        self.secret=secret
        self.info=info
        self.lock=threading.RLock()
        self.cards=None
        self.version=''
        self.updated=0
        self.photos=None
        self.nonce=None

    def load(self):
        require(self.db and not self.db.pg,'service',503)
        with self.lock:
            self._load()

    def _load(self):
        with self.db.tx() as tx:
            tx.do("""CREATE TABLE IF NOT EXISTS scmg_register(
                seq INTEGER PRIMARY KEY,version TEXT UNIQUE NOT NULL,updated INTEGER NOT NULL,
                snapshot BLOB NOT NULL)""")
            latest=tx.one('SELECT * FROM scmg_register ORDER BY seq DESC LIMIT 1')
            if latest:
                cards=decode(latest['snapshot'])
                version,updated=latest['version'],latest['updated']
            else:
                cards=seed()
                version,updated=secrets.token_hex(16),int(time.time())
                tx.do('INSERT INTO scmg_register(version,updated,snapshot) VALUES (?,?,?)',version,updated,encode(cards))
            tx.do("""CREATE TABLE IF NOT EXISTS scmg_sync(
                id INTEGER PRIMARY KEY CHECK(id=1),source_ts INTEGER NOT NULL,
                synced INTEGER NOT NULL,added INTEGER NOT NULL,skipped INTEGER NOT NULL,
                revision TEXT NOT NULL,pending BLOB NOT NULL)""")
            tx.do('CREATE TABLE IF NOT EXISTS scmg_hidden(code TEXT PRIMARY KEY)')
            tx.do("""CREATE TABLE IF NOT EXISTS scmg_pair(
                 id INTEGER PRIMARY KEY CHECK(id=1),digest BLOB,expires INTEGER NOT NULL,nonce BLOB)""")
            tx.do('INSERT OR IGNORE INTO scmg_pair VALUES(1,NULL,0,NULL)')
            nonce=tx.one('SELECT nonce FROM scmg_pair WHERE id=1')['nonce']
            tx.do("INSERT OR IGNORE INTO scmg_sync VALUES(1,0,0,0,0,?,?)",secrets.token_hex(16),b'')
            state=tx.one('SELECT * FROM scmg_sync WHERE id=1')
            hidden={r['code'] for r in tx.rows('SELECT code FROM scmg_hidden')}
        self.nonce=nonce
        self.hidden=hidden
        self.source_ts=state['source_ts']
        self.stats=dict(lastSync=state['synced'],added=state['added'],skipped=state['skipped'])
        self.revision=state['revision']
        self.pending=decode(state['pending']) if state['pending'] else {}
        require(self.pending.keys()<=cards.keys(),'service',503)
        self._set(cards,version,updated)

    def _set(self,cards,version,updated):
        self.cards=cards
        # IDs are issued in ascending numeric order. Sorting on the source's
        # sync time would reorder every old slab at every 5-minute refresh.
        self.recent_ids=tuple(sorted((k for k in cards if k not in self.hidden and k not in self.pending),
                              key=lambda k:(int(k[4:]),k),reverse=True)[:RECENT_LIMIT])
        self.version=version
        self.updated=updated
        self.info.update(state='ready',records=len(cards),updated=updated,
                sync=dict(self.stats,enabled=bool(self.sync_key()),pending=len(self.pending)))

    def sync_key(self):
        key=os.environ.get('SCM_GRADING_SYNC_KEY','')
        if key:
            return key.encode('ascii') if re.fullmatch('[a-fA-F0-9]{64}',key) else None
        if self.nonce is not None:
            # The persistent HMAC credential is never stored in the database or exposed to the owner UI.
            return hmac.digest(self.secret.encode(),b'scm:grading:sheet:v1/'+self.nonce,'sha256').hex().encode('ascii')
        return None

    def _require_unpaired(self):
        require(self.cards is not None and isinstance(self.secret,str) and len(self.secret)>=16,'service',503)
        require(not os.environ.get('SCM_GRADING_SYNC_KEY') and self.nonce is None,'paired')

    def _setup(self):
        self._require_unpaired()
        token=secrets.token_hex(32)
        with self.db.tx() as tx:
            updated=tx.do('UPDATE scmg_pair SET digest=?, expires=? WHERE id=1 AND nonce IS NULL',
                          hashlib.sha256(token.encode()).digest(),int(time.time())+3600)
            require(updated.rowcount==1,'paired')
        return dict(token=token)

    def pair(self,data):
        require(type(data) is dict and set(data)=={'token'} and type(data['token']) is str
                and re.fullmatch('[a-f0-9]{64}',data['token']),'activation',403)
        supplied=hashlib.sha256(data['token'].encode()).digest()
        with self.lock:
            self._require_unpaired()
            with self.db.tx() as tx:
                row=tx.one('SELECT * FROM scmg_pair WHERE id=1')
                require(row and row['nonce'] is None and row['digest'] and
                        hmac.compare_digest(row['digest'],supplied) and row['expires']>int(time.time()),
                        'activation',403)
                nonce=secrets.token_bytes(32)
                tx.do('UPDATE scmg_pair SET digest=NULL,expires=0,nonce=? WHERE id=1',nonce)
            self.nonce=nonce
            self.info['sync']['enabled']=True
            return dict(key=self.sync_key().decode('ascii'))

    def _commit(self,cards,pending,*,source_ts=None,stats=None,manual=False,packed=None):
        """Called under self.lock. Publish the register and the owner's review queue atomically."""
        publish=cards is not self.cards
        if publish and packed is None:packed=encode(cards)
        changes=encode(pending) if pending else b''
        version=secrets.token_hex(16) if publish else self.version
        updated=int(time.time()) if publish else self.updated
        # Keep an identical review open through a timer tick. The timestamp still guards concurrent writes.
        revision=secrets.token_hex(16) if publish or pending!=self.pending else self.revision
        stats=self.stats if stats is None else stats
        source_ts=self.source_ts if source_ts is None else source_ts
        hidden=self.hidden
        if manual:
            # Never let a row left on the sheet silently undo an owner's unpublishing.
            hidden=(self.hidden | self.cards.keys())-cards.keys()
        with self.db.tx() as tx:
            current=tx.one('SELECT version FROM scmg_register ORDER BY seq DESC LIMIT 1')
            prior=tx.one('SELECT revision,source_ts FROM scmg_sync WHERE id=1')
            require(current and current['version']==self.version and
                    prior and prior['revision']==self.revision and prior['source_ts']==self.source_ts,'conflict')
            if publish:
                tx.do('INSERT INTO scmg_register(version,updated,snapshot) VALUES (?,?,?)',version,updated,packed)
                tx.do('DELETE FROM scmg_register WHERE seq NOT IN (SELECT seq FROM scmg_register ORDER BY seq DESC LIMIT 4)')
            if manual:
                for cert in hidden-self.hidden:tx.do('INSERT INTO scmg_hidden VALUES(?)',cert)
                for cert in self.hidden-hidden:tx.do('DELETE FROM scmg_hidden WHERE code=?',cert)
            tx.do('UPDATE scmg_sync SET source_ts=?,synced=?,added=?,skipped=?,revision=?,pending=? WHERE id=1',
                  source_ts,stats['lastSync'],stats['added'],stats['skipped'],revision,changes)
        self.hidden=hidden
        self.source_ts=source_ts
        self.stats=stats
        self.revision=revision
        self.pending=pending
        self._set(cards,version,updated)

    def receive(self,body,signature):
        """Signed, complete snapshots only. The sender can add, never replace or delete."""
        key=self.sync_key()
        require(key,'disabled',503)
        require(0<len(body)<=MAX_BODY,'size',413)
        require(type(signature) is str and re.fullmatch('[a-f0-9]{64}',signature)
                and hmac.compare_digest(hmac.digest(key,body,'sha256').hex(),signature),'signature',403)
        data=json.loads(body.decode('utf8'))
        require(type(data) is dict and set(data)=={'rows','ts'} and type(data['ts']) is int,'invalid',400)
        ts=data['ts']
        require(abs(int(time.time())-ts)<=300,'expired',403)
        incoming,issues=prepare(data['rows'])
        require(incoming,'empty',400)
        with self.lock:
            require(self.cards is not None,'service',503)
            require(ts>self.source_ts,'replay')
            fresh=incoming.keys()-self.cards.keys()-self.hidden
            pending={k:v for k,v in incoming.items() if k in self.cards and v!=self.cards[k]}
            # Do not invalidate a manual import preview when the public data didn't change.
            cards=self.cards | {k:incoming[k] for k in fresh} if fresh else self.cards
            stats=dict(lastSync=int(time.time()),added=len(fresh),
                       skipped=len(issues)+len(incoming.keys() & self.hidden))
            self._commit(cards,pending,source_ts=ts,stats=stats)
            return dict(stats,ok=True,count=len(cards),pending=len(pending))

    def _status(self):
        return dict(count=len(self.cards),version=self.version,updated=self.updated,slabOnly=False)

    def _sync_status(self):
        return dict(self._status(),**self.stats,enabled=bool(self.sync_key()),revision=self.revision,
                    pending=[dict(code=k,old=self.cards[k],new=self.pending[k]) for k in sorted(self.pending)])

    def lookup(self,data):
        require(type(data) is dict and set(data)=={'code'},'invalid',400)
        cert=code(data['code'],lookup=True)
        require(cert,'invalid',400)
        with self.lock:
            cards=self.cards
            require(cards is not None,'service',503)
            if cert not in cards:return dict(status='not_found')
            result=dict(status='found',card=cards[cert])
            version,single=self.photos.public_info(cert) if self.photos else ('',False)
            if version:
                result['photos']=version
                if single:result['frontOnly']=True
            return result

    def recent(self):
        with self.lock:
            require(self.cards is not None,'service',503)
            # No source rows, uploader IDs, notes or moderation objects leave the registry.
            versions=self.photos.public_versions(self.recent_ids) if self.photos else {}
            items=[]
            for cert in self.recent_ids:
                item={'card':{key:self.cards[cert][key] for key in KEYS}}
                if cert in versions:
                    item['photos']=versions[cert]
                items.append(item)
            return {'items':items}

    def manage(self,data):
        require(type(data) is dict and type(data.get('proof')) is dict,'session',401)
        actor=auth.verify(data['proof'],self.secret,time.time())
        op=data.get('op')
        if type(op) is str and op.startswith('photo_'):
            require(self.photos and self.photos.ready,'disk',503)
            auth.throttle('grading-camera:'+actor,35)
            if op=='photo_request':auth.throttle('grading-request:'+actor,3)
            if op=='photo_access':
                owner=auth.is_manager(self.secret,actor)
                return dict(cid=actor,owner=owner,allowed=owner or self.photos.role(actor))
            return self.photos.manage(actor,{k:v for k,v in data.items() if k!='proof'})
        require(auth.is_manager(self.secret,actor),'forbidden',403)
        auth.throttle('grading-admin:'+actor,25)
        require(op in ('status','preview','publish','sync_status','sync_approve','sync_setup'),'invalid',400)
        with self.lock:
            require(self.cards is not None,'service',503)
            if op=='status':return self._status()
            if op=='sync_status':return self._sync_status()
            if op=='sync_setup':return self._setup()
            if op=='sync_approve':
                cert=data.get('code')
                require(type(cert) is str and cert in self.pending and
                        data.get('revision')==self.revision,'conflict')
                pending=self.pending.copy()
                self._commit(self.cards | {cert:pending.pop(cert)},pending)
                return self._sync_status()
            require(data.get('version')==self.version,'conflict')
            cards,issues=prepare(data.get('rows'))
            require(cards,'empty',400)
            packed=encode(cards)
            digest=hmac.digest(self.secret.encode(),b'grading-import-v1/'+self.version.encode()+packed,'sha256').hex()
            if op=='preview':
                before=self.cards
                changed=sum(cards[k]!=before[k] for k in cards.keys()&before.keys())
                issues.sort(key=lambda i:i['reason']=='draft')
                return dict(total=len(cards),created=len(cards.keys()-before.keys()),updated=changed,
                        unchanged=len(cards.keys()&before.keys())-changed,removed=len(before.keys()-cards.keys()),
                        skipped=len(issues),issues=issues[:100],digest=digest)
            require(data.get('confirm')=='publish' and type(data.get('digest')) is str and
                    hmac.compare_digest(data['digest'].encode(),digest.encode()),'conflict')
            self._commit(cards,{},manual=True,packed=packed)
            return self._status()


def install(mcp,secret,engine,theme):
    report=theme['grading']={'state':'starting'}
    registry=Registry(engine.db,secret,report)
    try:
        registry.load()
    except Exception as exc:
        report.update(state='offline',reason=type(exc).__name__)
    report['photos']='offline'
    if registry.cards is not None:
        try:
            from scm_grading_photos import Photos
            registry.photos=Photos(registry)
            if registry.photos.ready:
                report['photos']='ready'
                engine.grading_photos=registry.photos
                if 0 < 1798866723 - time.time() <= 3650:
                    try:
                        import scm_grade_frame_job
                        scm_grade_frame_job.run(registry.photos)
                    except Exception as exc:
                        print("FRAME35 stopped",type(exc).__name__,getattr(exc,"reason",""),flush=True)
        except Exception as exc:
            report['photo_error']=type(exc).__name__
    public=(ROOT/'view.js').read_text(encoding='utf8').replace('__GRADING_CSS__',
            json.dumps((ROOT/'view.css').read_text(encoding='utf8'),ensure_ascii=False))
    admin=(ROOT/'admin.js').read_text(encoding='utf8')

    @mcp.custom_route('/scm/grading/view.js',methods=['GET','HEAD'])
    async def ui(request):
        return Response(public,media_type='text/javascript',headers=CORS)

    @mcp.custom_route('/scm/grading/admin.js',methods=['GET','HEAD'])
    async def importer(request):
        return Response(admin,media_type='text/javascript',headers=CORS)

    def static_module(name,source):
        @mcp.custom_route('/scm/grading/'+name,methods=['GET','HEAD'])
        async def module(request):
            return Response(source,media_type='text/javascript',headers=CORS)

    for name in ('photos.js','camera.js','crop.js'):
        static_module(name,(ROOT/name).read_text(encoding='utf8'))
    # Unmodified jsQR 1.4.0 UMD distribution inside a local ES module. No remote reader or images.
    vendor=ROOT/'vendor'
    static_module('qr-reader.js','/* jsQR 1.4.0 · https://github.com/cozmo/jsQR · Apache-2.0\n'+
                  (vendor/'LICENSE-jsQR.txt').read_text(encoding='utf8')+
                  '\n*/\nconst module={exports:{}},exports=module.exports;\n'+
                  (vendor/'jsQR.js').read_text(encoding='utf8')+'\nexport default module.exports;\n')

    @mcp.custom_route('/scm/grading/images/{cert}/{version}/{side}.jpg',methods=['GET','HEAD'])
    async def image(request):
        headers={**CORS,'Content-Security-Policy':"default-src 'none'",'Access-Control-Allow-Methods':'GET, HEAD'}
        cert,version,side=(request.path_params[k] for k in ('cert','version','side'))
        if (registry.photos and registry.photos.ready and cert and code(cert)==cert and
                re.fullmatch('[a-f0-9]{32}',version) and side in ('front','back')):
            try:
                raw=await run_in_threadpool(registry.photos.read,cert,version,side)
                return Response(raw,media_type='image/jpeg',headers=headers)
            except (Stop,OSError,ValueError,KeyError,TypeError):
                pass
        return Response(status_code=404,headers=headers)

    async def dispatch(request,manager=False,*,sheet=False,pairing=False,recent=False):
        private=sheet or pairing
        headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'} if private else CORS
        if recent:
            headers={**CORS,'Access-Control-Allow-Methods':'GET, OPTIONS'}
        if not private:
            if request.headers.get('origin')!=HOST:return Response(status_code=403,headers=headers)
            if request.method=='OPTIONS':return Response(status_code=204,headers=headers)
        try:
            # Use the final address from the reverse proxy, never a client-selected account.
            peer=request.headers.get('x-forwarded-for','').split(',')[-1].strip() or (
                 request.client.host if request.client else '')
            try:peer=str(ipaddress.ip_address(peer))
            except ValueError:peer='other'
            if recent:
                auth.throttle('scmg:recent:'+peer,60)
                require(not request.url.query,'invalid',400)
                return JSONResponse(await run_in_threadpool(registry.recent),headers=headers)
            if pairing:
                auth.throttle('scmg:pair:'+peer,8)
                require('origin' not in request.headers,'forbidden',403)
            elif sheet:
                auth.throttle('scmg:sheet:'+peer,20)
                require(registry.sync_key(),'disabled',503)
                signature=request.headers.get('x-scm-signature','')
                require(re.fullmatch('[a-f0-9]{64}',signature),'signature',403)
            else:
                auth.throttle('scmg:'+('admin:' if manager else 'view:')+peer,45 if manager else 90)
            require(request.headers.get('content-type','').split(';')[0].lower().strip()=='application/json','invalid',415)
            length=request.headers.get('content-length','')
            limit=MAX_BODY if manager or sheet else 200
            require(length.isdecimal() and 0<int(length)<=limit,'invalid',413)
            body=bytearray()
            async for chunk in request.stream():
                require(len(body)+len(chunk)<=limit,'invalid',413)
                body.extend(chunk)
            require(len(body)==int(length),'invalid',400)
            if pairing:
                response=await run_in_threadpool(registry.pair,json.loads(body.decode('utf8')))
            elif sheet:
                response=await run_in_threadpool(registry.receive,body,signature)
            else:
                data=json.loads(body)
                response=await run_in_threadpool(registry.manage if manager else registry.lookup,data)
            return JSONResponse(response,headers=headers)
        except (ValueError,UnicodeError,RecursionError):
            return JSONResponse({'error':'invalid'},status_code=400,headers=headers)
        except Stop as e:
            return JSONResponse({'error':e.reason},status_code=e.status,headers=headers)
        except Exception:
            return JSONResponse({'error':'service'},status_code=503,headers=headers)

    @mcp.custom_route('/scm/grading/recent',methods=['GET','OPTIONS'])
    async def recent(request):
        return await dispatch(request,recent=True)

    @mcp.custom_route('/scm/grading/lookup',methods=['POST','OPTIONS'])
    async def lookup(request):
        return await dispatch(request,False)

    @mcp.custom_route('/scm/grading/manage',methods=['POST','OPTIONS'])
    async def manage(request):
        return await dispatch(request,True)

    @mcp.custom_route('/scm/grading/sync',methods=['POST'])
    async def sync(request):
        return await dispatch(request,sheet=True)

    @mcp.custom_route('/scm/grading/pair',methods=['POST'])
    async def pair(request):
        return await dispatch(request,pairing=True)

    return registry
