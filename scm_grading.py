"""SCM public certificate register. Exact lookup; no Drive credentials or sheet publication."""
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
    return zlib.compress(json.dumps(list(sorted(cards.values(),key=lambda c:c['code'])),
            separators=(',',':'),ensure_ascii=False,sort_keys=True).encode(),9)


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

    def load(self):
        require(self.db and not self.db.pg,'service',503)
        with self.lock,self.db.tx() as tx:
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
        self._set(cards,version,updated)

    def _set(self,cards,version,updated):
        self.cards=cards
        self.version=version
        self.updated=updated
        self.info.update(state='ready',records=len(cards),updated=updated)

    def lookup(self,data):
        require(type(data) is dict and set(data)=={'code'},'invalid',400)
        cert=code(data['code'],lookup=True)
        require(cert,'invalid',400)
        cards=self.cards
        require(cards is not None,'service',503)
        if cert not in cards:return dict(status='not_found')
        return dict(status='found',card=cards[cert])

    def manage(self,data):
        require(type(data) is dict and type(data.get('proof')) is dict,'session',401)
        actor=auth.verify(data['proof'],self.secret,time.time())
        require(auth.is_manager(self.secret,actor),'forbidden',403)
        auth.throttle('grading-admin:'+actor,25)
        op=data.get('op')
        require(op in ('status','preview','publish'),'invalid',400)
        with self.lock:
            require(self.cards is not None,'service',503)
            if op=='status':
                return dict(count=len(self.cards),version=self.version,updated=self.updated,slabOnly=False)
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
            version,updated=secrets.token_hex(16),int(time.time())
            with self.db.tx() as tx:
                current=tx.one('SELECT version FROM scmg_register ORDER BY seq DESC LIMIT 1')
                require(current and current['version']==self.version,'conflict')
                tx.do('INSERT INTO scmg_register(version,updated,snapshot) VALUES (?,?,?)',version,updated,packed)
                tx.do('DELETE FROM scmg_register WHERE seq NOT IN (SELECT seq FROM scmg_register ORDER BY seq DESC LIMIT 4)')
            self._set(cards,version,updated)
            return dict(count=len(cards),version=version,updated=updated,slabOnly=False)


def install(mcp,secret,engine,theme):
    report=theme['grading']={'state':'starting'}
    registry=Registry(engine.db,secret,report)
    try:
        registry.load()
    except Exception as exc:
        report.update(state='offline',reason=type(exc).__name__)
    public=(ROOT/'view.js').read_text(encoding='utf8').replace('__GRADING_CSS__',
            json.dumps((ROOT/'view.css').read_text(encoding='utf8'),ensure_ascii=False))
    admin=(ROOT/'admin.js').read_text(encoding='utf8')

    @mcp.custom_route('/scm/grading/view.js',methods=['GET','HEAD'])
    async def ui(request):
        return Response(public,media_type='text/javascript',headers=CORS)

    @mcp.custom_route('/scm/grading/admin.js',methods=['GET','HEAD'])
    async def importer(request):
        return Response(admin,media_type='text/javascript',headers=CORS)

    async def dispatch(request,manager):
        if request.headers.get('origin')!=HOST:return Response(status_code=403,headers=CORS)
        if request.method=='OPTIONS':return Response(status_code=204,headers=CORS)
        try:
            # Use the final address from the reverse proxy, never a client-selected account.
            peer=request.headers.get('x-forwarded-for','').split(',')[-1].strip() or (
                 request.client.host if request.client else '')
            try:peer=str(ipaddress.ip_address(peer))
            except ValueError:peer='other'
            auth.throttle('scmg:'+('admin:' if manager else 'view:')+peer,45 if manager else 90)
            require(request.headers.get('content-type','').split(';')[0].lower().strip()=='application/json','invalid',415)
            length=request.headers.get('content-length','')
            limit=MAX_BODY if manager else 200
            require(length.isdecimal() and 0<int(length)<=limit,'invalid',413)
            body=bytearray()
            async for chunk in request.stream():
                require(len(body)+len(chunk)<=limit,'invalid',413)
                body.extend(chunk)
            data=json.loads(body)
            response=(await run_in_threadpool(registry.manage,data)) if manager else registry.lookup(data)
            return JSONResponse(response,headers=CORS)
        except (ValueError,UnicodeError,RecursionError):
            return JSONResponse({'error':'invalid'},status_code=400,headers=CORS)
        except Stop as e:
            return JSONResponse({'error':e.reason},status_code=e.status,headers=CORS)
        except Exception:
            return JSONResponse({'error':'service'},status_code=503,headers=CORS)

    @mcp.custom_route('/scm/grading/lookup',methods=['POST','OPTIONS'])
    async def lookup(request):
        return await dispatch(request,False)

    @mcp.custom_route('/scm/grading/manage',methods=['POST','OPTIONS'])
    async def manage(request):
        return await dispatch(request,True)

    return registry
