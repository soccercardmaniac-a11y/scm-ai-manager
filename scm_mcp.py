"""Small MCP surface for SCM. The anonymous transport has NO owner authority.

A public request only allocates a short-lived envelope in RAM. The existing
Sapo-authenticated desk inspects it by public reference, then separately
authorizes disclosure or execution. A distinct receipt can fetch exactly
one approved result. Neither identifier is a general account credential.
"""
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import hmac
import json
import re
import secrets
import threading
import time

from mcp.types import ToolAnnotations
import scm_desk
import scm_featured
import scm_identity as auth
from scm_identity import require, Stop
import scm_mcp_catalog as catalog
import scm_mcp_orders as orders
import scm_mcp_team as team
import scm_single_import as singles
import scm_single_priced as priced

TTL = 600
CAPACITY = 64
MAX_OUT = 8192
REVIEW = auth.HOST + '/dau-gia?quan-tri=1&muc=mcp#'
REF = re.compile('[0-9a-f]{24}')
STATUS = ('state','ledger','audit','backup','scheduler','shipping_desk',
          'shipment_sync','shipment_recovery','stack_shipping','gift_stack','winner_cart','payment_hours','outbid_mail','offer_mail','reminder_mail')
# Do not include dynamic errors, customer records or internal job data in a public response.
def _flags(data, names):
    if not isinstance(data,dict):return {}
    return {k: v for k in names if (v:=data.get(k)) is not None and
            (type(v) in (bool,int) or (type(v) is str and re.fullmatch('[a-zA-Z0-9_.-]{1,52}',v)))}


def connection(checks, theme):
    a = theme.get('auction_release',{})
    ok = checks.get('products') == checks.get('themes') == 'ok'
    return dict(system='SCM AI Manager', status='connected', mode='scm_compact_v2',
                sapo_connected=ok, write_enabled=False, changes='owner_review',
                themes={'auction_release':_flags(a,STATUS),
                        'home_access':_flags(theme.get('home_access'),('state','reason','guest','login','register'))},
                grading=_flags(theme.get('grading',{}), ('state', 'sync')),
                tools=['scm_brief','scm_request','scm_result'])


def health(engine, actor, p):
    require(not p)
    a = engine.info
    return dict(**_flags(a,STATUS+('restore_test','sqlite_test','qr_checkout','partner_dispatch')),
                storage=_flags(a.get('housekeeping',{}),('state','level','freeMiB','totalMiB','checkedAt')),
                retail=_flags(a.get('retail_timeout',{}),('state','auto_cancel','needs_review','last_check')),
                winners=_flags(a.get('winner_products',{}),('eligible','ready','review','remaining','checkedAt')))


def _json(x):
    return json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True,allow_nan=False)


def _bounded(x, size):
    try:
        require(len(_json(x).encode())<=size,'narrow_query')
    except (ValueError,TypeError,OverflowError,RecursionError):
        raise Stop('invalid') from None
    return x


def _hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _error(exc):
    if isinstance(exc,Stop) and type(exc.reason) is str and re.fullmatch('[a-z_]{1,42}',exc.reason):
        return exc.reason
    return 'service'


def _registry():
    reads, writes = {'health':health}, {}
    help_text = {'health':'Internal service, storage, checkout and reconciliation counters.'}
    for module in (catalog, orders, team, singles, priced):
        names = set(module.READS) | set(module.WRITES)
        if names.intersection(help_text) or set(module.HELP)!=names or set(module.READS)&set(module.WRITES):
            raise RuntimeError('Check SCM operation registry')
        reads.update(module.READS)
        writes.update(module.WRITES)
        help_text.update(module.HELP)
    return reads, writes, help_text


@dataclass
class Job:
    ref: str
    expires: float
    commands: list
    write: bool
    receipt_hash: str = ''
    actor: str = ''
    phase: str = 'waiting'
    approval: str = ''
    preview: object = None
    result: object = None


class Gateway:
    def __init__(self, engine, secret, clock=time.monotonic):
        self.engine, self.secret, self.clock = engine, secret, clock
        self.reads, self.writes, self.help = _registry()
        self.lock = threading.RLock()
        self.publishing = threading.Lock()
        self.jobs = {}
        self.cleaning = False
        self.cached = None
        self.cache_lock = threading.Lock()

    def brief(self,topic='help',q='',limit=0,offset=0):
        require(type(topic) is str and len(topic)<=40)
        if topic=='help':
            return dict(public='live',read=sorted(self.reads),change=sorted(self.writes),
                        usage='topic=op for parameters. scm_request calls=[{"op":"sales"}].')
        if topic in self.help:
            return dict(op=topic,mode='change' if topic in self.writes else 'read',args=self.help[topic])
        require(topic=='live' and type(q) is str and len(q)<=80 and
                type(limit) is int and 0<=limit<=20 and type(offset) is int and 0<=offset<=100000)
        db=self.engine.db
        require(db and db.live and db.bid_mode,'offline')
        # Same read-only projection as the public home page. No bidder IDs or hidden maxima.
        with self.cache_lock:
            now=db.now()
            if not self.cached or self.cached[:2]!=(db,now):
                self.cached=(db,now,scm_featured.read_lots(db,now))
            rows=self.cached[2]
        q=q.casefold().strip()
        if q:rows=[r for r in rows if q in (r['title']+' '+r['category']+' '+str(r['shareCode'])).casefold()]
        out=dict(asof=now,count=len(rows),by_category=dict(Counter(r['category'] for r in rows)),
                 bids=sum(r['bids'] for r in rows))
        if rows:out.update(first_end=rows[0]['end'],last_end=rows[-1]['end'])
        if limit:
            out.update(columns='page title type vnd bids end',
                       rows=[[r['shareCode'],r['title'][:76],r['category'],r['price'],r['bids'],r['end']]
                             for r in rows[offset:offset+limit]])
            if len(rows)>offset+limit:out['next_offset']=offset+limit
        return out

    def _sweep(self):
        now=self.clock()
        for key,j in list(self.jobs.items()):
            if j.expires<=now and j.phase not in ('checking','applying'):del self.jobs[key]

    def _schedule_cleanup(self):
        # One timer for the bounded queue. Sweep even when all users leave.
        if self.cleaning or not self.jobs:return
        self.cleaning=True
        def clean():
            with self.lock:
                self.cleaning=False
                self._sweep()
                self._schedule_cleanup()
        timer=threading.Timer(30,clean)
        timer.daemon=True
        timer.start()

    def _new(self, calls, local=False):
        require(type(calls) is list and 1<=len(calls)<=6)
        upload = len(calls)==1 and type(calls[0]) is dict and calls[0].get('op')==singles.OP
        _bounded(calls,singles.MAX_CALL if upload else 49152)
        if upload:
            singles.inspect(calls[0])
        if len(calls)==1 and type(calls[0]) is dict and calls[0].get('op')==priced.OP:
            priced.prepare({k:v for k,v in calls[0].items() if k!='op'})
        seen=set()
        for command in calls:
            require(type(command) is dict and type(command.get('op')) is str and
                    command['op'] in self.help and not set(command).intersection(
                        ('actor','proof','expected','apply','confirm','password','secret','token','receipt')))
            require(command['op'] not in seen,'duplicate')
            seen.add(command['op'])
        change=not seen.isdisjoint(self.writes)
        require(not change or len(calls)==1,'one_change')
        ref=secrets.token_hex(12)
        receipt='' if local else secrets.token_urlsafe(24)
        job=Job(ref,self.clock()+TTL,deepcopy(calls),change,_hash(receipt) if receipt else '')
        with self.lock:
            self._sweep()
            require(len(self.jobs)<CAPACITY+(8 if local else 0),'slow',429)
            if upload:
                # Do not let photo batches consume the general queue's memory budget.
                require(sum(1 for j in self.jobs.values() if j.commands and
                            j.commands[0]['op']==singles.OP) < 3, 'slow',429)
            self.jobs[ref]=job
            self._schedule_cleanup()
        return job,receipt

    def request(self,calls):
        auth.throttle('scm:mcp:request',24)
        job,ticket=self._new(calls)
        return dict(review=REVIEW+job.ref,receipt=ticket,expires_in=TTL,
                    kind='change' if job.write else 'read')

    def result(self,receipt):
        require(type(receipt) is str and re.fullmatch(r'[\w-]{32}',receipt,re.ASCII),'expired')
        digest=_hash(receipt)
        with self.lock:
            self._sweep()
            job=next((j for j in self.jobs.values() if hmac.compare_digest(j.receipt_hash,digest)),None)
            require(job,'expired')
            if job.phase not in ('done','denied'):return {'status':'waiting_owner'}
            del self.jobs[job.ref]
            return job.result

    def _lookup(self,ref,actor):
        self._sweep()
        require(type(ref) is str and REF.fullmatch(ref) and ref in self.jobs,'expired')
        job=self.jobs[ref]
        require(job.actor in ('',actor),'forbidden',403)
        return job

    def _inspect(self,j):
        commands=j.commands
        if commands and commands[0]['op']==singles.OP:
            commands=[singles.inspect(commands[0],j.phase=='review')]
        return dict(ref=j.ref,calls=commands,write=j.write,external=bool(j.receipt_hash),
                    seconds=max(0,int(j.expires-self.clock())),phase=j.phase)

    def _preview(self,job,actor):
        outputs={}
        for cmd in job.commands:
            name=cmd['op']
            params={k:deepcopy(v) for k,v in cmd.items() if k!='op'}
            if job.write:
                require(scm_desk.ready(self.engine),'offline')
                outputs[name]=self.writes[name](self.engine,actor,params,apply=False)
            else:
                try:outputs[name]=self.reads[name](self.engine,actor,params)
                except Exception as exc:outputs[name]=dict(error=_error(exc))
        return _bounded(outputs,40000 if job.write else MAX_OUT)

    def _execute(self,job,actor,photo_edits=None):
        # Never hold the SQLite writer lock across a network request. A durable
        # nonce prevents duplicate submission even if a provider times out.
        require(scm_desk.ready(self.engine),'offline')
        cmd=job.commands[0]
        name=cmd['op']
        params={k:deepcopy(v) for k,v in cmd.items() if k!='op'}
        require(self.publishing.acquire(False),'busy')
        try:
            db=self.engine.db
            # Store only a non-reversible fingerprint, never email, inputs or results.
            digest=hmac.digest(self.secret.encode(),b'scm:mcp:run:v2:'+_json(cmd).encode(),'sha256').hex()
            with db.tx() as tx:
                now=db.now()
                tx.do("""CREATE TABLE IF NOT EXISTS scma_mcp_run(
                    ref TEXT PRIMARY KEY, op TEXT NOT NULL, digest TEXT NOT NULL,
                    actor TEXT NOT NULL, at INTEGER NOT NULL, state TEXT NOT NULL)""")
                tx.do('CREATE INDEX IF NOT EXISTS scma_mcp_guard ON scma_mcp_run(digest,at)')
                require(not tx.one("SELECT 1 FROM scma_mcp_run WHERE digest=? AND (at>? OR state='pending')",
                                   digest,now-TTL),'duplicate')
                tx.do('INSERT INTO scma_mcp_run VALUES(?,?,?,?,?,?)',job.ref,name,digest,actor,now,'pending')
            status='review'
            try:
                options={'photo_edits':photo_edits} if photo_edits is not None else {}
                out=self.writes[name](self.engine,actor,params,apply=True,expected=deepcopy(job.preview[name]),**options)
                status='done'
                if len(_json(out).encode())>MAX_OUT:out={'done':True,'details':'owner_desk'}
                return {name:out}
            finally:
                with db.tx() as tx:tx.do('UPDATE scma_mcp_run SET state=? WHERE ref=?',status,job.ref)
        finally:
            self.publishing.release()

    def owner(self,actor,data):
        # Only called through /desk after verifying a fresh signed Sapo proof.
        require(auth.is_manager(self.secret,actor),'forbidden',403)
        require(type(data.get('proof')) is dict,'session',401)
        require(self.engine.db.bid_mode,'offline')
        mode=data.get('mode')
        if mode=='photo':
            require(set(data)=={'op','mode','proof','ref','index','side'},'invalid')
            auth.throttle('mcp:photos:'+actor,64)
            with self.lock:
                job=self._lookup(data['ref'],actor)
                require(job.phase=='review' and job.actor==actor and job.commands[0]['op']==priced.OP,'expired')
                items=job.preview[priced.OP]['items']
                index,side=data['index'],data['side']
                require(type(index) is int and 0<=index<len(items) and type(side) is int and side in (0,1),'photo')
                src=items[index]['photos'][side]
            return priced.preview_photo(src)
        photo_edits=None
        require(mode in ('inspect','local','preview','approve','deny'))
        allowed={'op','mode','proof'} | ({'calls'} if mode=='local' else {'ref'})
        if mode=='approve':allowed|={'approval','confirm'}
        if mode=='approve' and 'photoEdits' in data:allowed.add('photoEdits')
        require(set(data)==allowed,'invalid')
        auth.throttle('mcp:owner:'+actor,48)
        with self.lock:
            if mode=='local':
                job,_=self._new(data['calls'],True)
            else:
                job=self._lookup(data['ref'],actor)
            if mode=='inspect':
                out=self._inspect(job)
                if job.phase=='review':out.update(preview=job.preview,approval=job.approval)
                if job.phase=='done':out.update(result=job.result)
                return out
            require(job.phase in ('waiting','review'),'expired')
            if mode=='deny':
                job.phase='denied'
                job.approval=''
                job.preview=job.commands=None
                job.result={'status':'denied'}
                return {'denied':True}
            if mode=='approve':
                require(job.phase=='review' and job.actor==actor and data['confirm']==('apply' if job.write else 'share')
                        and job.approval and type(data['approval']) is str and
                        hmac.compare_digest(data['approval'].encode(),job.approval.encode()),'confirm')
                if 'photoEdits' in data:
                    require(job.commands[0]['op']==priced.OP,'invalid')
                    photo_edits=priced.reviewed_images(data['photoEdits'],job.preview[priced.OP]['count'])
                job.phase='applying'
                job.approval=''
            else:
                require(job.phase=='waiting','expired')
                job.actor=actor
                job.phase='checking'
        if mode!='approve':
            try:
                with orders.report_scope():preview=self._preview(job,actor)
            except Exception as exc:
                with self.lock:job.phase='waiting'
                raise Stop(_error(exc)) from None
            with self.lock:
                job.phase='review'
                require(self.clock()<job.expires,'expired')
                job.preview=preview
                if not job.write and not job.receipt_hash:
                    del self.jobs[job.ref]
                    return dict(external=False,write=False,phase='done',result=preview)
                job.approval=secrets.token_hex(20)
                return dict(**self._inspect(job),approval=job.approval,preview=preview)
        try:result=self._execute(job,actor,photo_edits) if job.write else job.preview
        except Exception as exc:
            result={'status':'review','reason':_error(exc),'retry':False}
        with self.lock:
            job.result=result
            job.phase='done'
            job.expires=self.clock()+300
            job.preview=job.commands=None
            return dict(phase='done',result=result,external=bool(job.receipt_hash),write=job.write)


def _reply(f,*args):
    try:return _json(f(*args))
    except Exception as exc:return _json({'error':_error(exc)})


def install(mcp,engine,secret):
    gate=Gateway(engine,secret)
    engine.mcp_gateway=gate
    read=ToolAnnotations(readOnlyHint=True,openWorldHint=False)
    stage=ToolAnnotations(readOnlyHint=False,destructiveHint=False,openWorldHint=False)
    # A single compact text block, without a duplicate structured result.
    @mcp.tool(annotations=read,structured_output=False)
    def scm_brief(topic:str='help',q:str='',limit:int=0,offset:int=0)->str:
        """SCM ops index. topic=op for args, live for public auction totals (q, limit 1-20 for rows)."""
        return _reply(gate.brief,topic,q,limit,offset)

    @mcp.tool(annotations=stage,structured_output=False)
    def scm_request(calls:list[dict])->str:
        """Stage up to 6 private reports or 1 change e.g. [{"op":"sales"}]. Show owner review URL only. Never share receipt or approve on their behalf."""
        return _reply(gate.request,calls)

    @mcp.tool(annotations=stage,structured_output=False)
    def scm_result(receipt:str)->str:
        """Fetch one owner-approved SCM result once. Keep receipt out of chat. Never restage a change after uncertainty."""
        return _reply(gate.result,receipt)
    return gate
