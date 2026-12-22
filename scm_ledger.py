"""Single-store auction ledger. Money in VND integers. No funding or settlement from client assertions."""
from contextlib import contextmanager
import re,time,secrets,hashlib,json,os,uuid,sqlite3
from scm_identity import require,Stop,load_member
from scm_evidence import HOLD,canonical_id,verdict,Sapo
from scm_bank import GATEWAY,norm,bank_id
from scm_public import PILOT,PRIVATE
import scm_exercise
SCHEMA="""
CREATE TABLE IF NOT EXISTS scma_member(cid TEXT PRIMARY KEY,created BIGINT NOT NULL,free BIGINT DEFAULT 0 NOT NULL CHECK(free>=0),held BIGINT DEFAULT 0 NOT NULL CHECK(held>=0),wait BIGINT DEFAULT 0 NOT NULL CHECK(wait>=0));
CREATE TABLE IF NOT EXISTS scma_lot(id TEXT PRIMARY KEY,title TEXT NOT NULL,image TEXT NOT NULL,start BIGINT NOT NULL,stop BIGINT NOT NULL,opening BIGINT NOT NULL CHECK(opening>=1000000),step BIGINT NOT NULL CHECK(step>0),status TEXT NOT NULL,leader TEXT,price BIGINT NOT NULL,bids BIGINT NOT NULL DEFAULT 0,due BIGINT,paid INTEGER NOT NULL DEFAULT 0,variant TEXT,sku TEXT);
CREATE TABLE IF NOT EXISTS scma_hold(lot TEXT REFERENCES scma_lot(id),cid TEXT REFERENCES scma_member(cid),source TEXT NOT NULL,status TEXT NOT NULL,PRIMARY KEY(lot,cid));
CREATE TABLE IF NOT EXISTS scma_bid(lot TEXT REFERENCES scma_lot(id),n BIGINT NOT NULL,cid TEXT REFERENCES scma_member(cid),price BIGINT NOT NULL,at BIGINT NOT NULL,PRIMARY KEY(lot,n));
CREATE TABLE IF NOT EXISTS scma_event(id TEXT PRIMARY KEY,cid TEXT REFERENCES scma_member(cid),at BIGINT NOT NULL,name TEXT NOT NULL,df BIGINT NOT NULL,dh BIGINT NOT NULL,dw BIGINT NOT NULL,lot TEXT);
CREATE INDEX IF NOT EXISTS scma_history ON scma_event(cid,at);
CREATE TABLE IF NOT EXISTS scma_intent(code TEXT PRIMARY KEY,cid TEXT REFERENCES scma_member(cid),lot TEXT REFERENCES scma_lot(id),kind TEXT NOT NULL,amount BIGINT NOT NULL CHECK(amount>0),created BIGINT NOT NULL,expires BIGINT NOT NULL,variant TEXT NOT NULL,sku TEXT NOT NULL,status TEXT NOT NULL,oid TEXT UNIQUE,receipt TEXT UNIQUE);
CREATE UNIQUE INDEX IF NOT EXISTS scma_pending ON scma_intent(cid,lot,kind) WHERE status IN ('created','waiting','review');
CREATE TABLE IF NOT EXISTS scma_withdrawal(id TEXT PRIMARY KEY,cid TEXT REFERENCES scma_member(cid),amount BIGINT NOT NULL CHECK(amount>0),at BIGINT NOT NULL,status TEXT NOT NULL,payout TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS scma_command(cid TEXT NOT NULL,opid TEXT NOT NULL,digest TEXT NOT NULL,code TEXT,PRIMARY KEY(cid,opid));
CREATE TABLE IF NOT EXISTS scma_bank(reference_hash TEXT PRIMARY KEY,code TEXT NOT NULL UNIQUE REFERENCES scma_intent(code));
"""
class Tx:
    def __init__(self,con,pg):
        self.conn=con
        self.pg=pg
    def do(self,sql,*args):
        return self.conn.execute(sql.replace('?', '%s') if self.pg else sql,args)
    def rows(self,sql,*args):return [dict(r) for r in self.do(sql,*args).fetchall()]
    def one(self,sql,*args):
        row=self.do(sql,*args).fetchone()
        return dict(row) if row else None
class Ledger:
    def __init__(self,path,gateway,variant='',accept=False,clock=time.time):
        self.path=path
        self.pg=path.startswith(('postgresql://','postgres://'))
        self.gateway=gateway
        self.variant=canonical_id(variant)
        self.live=bool(accept and self.variant and norm(gateway)==norm(GATEWAY))
        self.now=lambda:int(clock())
        self.desk=not self.pg
        with self.tx() as tx:
            for cmd in SCHEMA.split(';'):
                if cmd.strip():tx.do(cmd)
            if self.desk:
                from scm_desk import DB_SCHEMA
                for cmd in DB_SCHEMA:tx.do(cmd)
    @contextmanager
    def tx(self):
        if self.pg:
            import psycopg
            from psycopg.rows import dict_row
            db=psycopg.connect(self.path,row_factory=dict_row,connect_timeout=6)
        else:
            db=sqlite3.connect(self.path,timeout=8,isolation_level=None)
            db.row_factory=sqlite3.Row
        try:
            if self.pg:
                db.execute("SET LOCAL lock_timeout='6s'")
                db.execute("SELECT pg_advisory_xact_lock(614582512)")
            else:
                db.execute('PRAGMA foreign_keys=ON')
                db.execute('PRAGMA synchronous=FULL')
                db.execute('BEGIN IMMEDIATE')
            yield Tx(db,self.pg)
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:db.close()

    def register(self,cid,created):
        require(canonical_id(cid) and type(created) is int,'invalid')
        with self.tx() as tx:
            tx.do('INSERT INTO scma_member(cid,created) VALUES(?,?) ON CONFLICT(cid) DO NOTHING',cid,created)

    def schedule(self,lot,title,image,start,stop,opening,step):
        with self.tx() as tx:
            self.schedule_in(tx,lot,title,image,start,stop,opening,step)

    def schedule_in(self,tx,lot,title,image,start,stop,opening,step,local=False):
        require(lot not in (PILOT,PRIVATE),'invalid')
        require(re.fullmatch('[A-Za-z0-9_-]{3,48}',lot) and 0<len(title)<160,'invalid')
        if local:
            from scm_desk import SERVICE
            require(re.fullmatch(re.escape(SERVICE+'/media/'+lot+'/')+r'[a-f0-9]{64}\.jpg',image),'invalid')
        else:
            require(re.fullmatch(r'https://(?:[a-z0-9-]+\.)*(?:dktcdn\.net|sapocdn\.net|scmhobbystore\.com)/[^\s]+',image),'invalid')
            if getattr(self,'desk',False):require(not tx.one('SELECT id FROM scma_item WHERE id=?',lot),'duplicate')
        require(all(type(n) is int for n in (start,stop,opening,step)) and stop>start and
                1000000<=opening<=10**9 and 0<step<=10**8 and stop>self.now(),'invalid')
        tx.do("INSERT INTO scma_lot(id,title,image,start,stop,opening,step,status,price) VALUES(?,?,?,?,?,?,?,'open',?)",lot,title,image,start,stop,opening,step,opening)

    def move(self,tx,key,cid,t,label,f=0,h=0,w=0,lot=None):
        changed=tx.do("UPDATE scma_member SET free=free+?,held=held+?,wait=wait+? WHERE cid=? AND free+?>=0 AND held+?>=0 AND wait+?>=0",f,h,w,cid,f,h,w)
        require(changed.rowcount==1,'funds')
        tx.do('INSERT INTO scma_event VALUES(?,?,?,?,?,?,?,?)',key,cid,t,label,f,h,w,lot)

    def hold(self,tx,lot,cid,t,source):
        tx.do("INSERT INTO scma_hold VALUES(?,?,?,'held')",lot,cid,source)
        self.move(tx,'hold:'+lot+':'+cid,cid,t,'Giữ cọc',-HOLD,HOLD,lot=lot)

    def settle(self,tx,record,t,abort=False):
        lot=record['id']
        test=lot in (PILOT,PRIVATE) or bool(scm_exercise.find(self,tx,lot))
        winner=None if abort or test else record['leader']
        status='cancelled' if abort else 'won' if winner else 'empty'
        require(tx.do("UPDATE scma_lot SET status=?,due=? WHERE id=? AND status='open'",status,record['price']-HOLD if winner else None,lot).rowcount==1,'closed')
        for row in tx.rows("SELECT cid FROM scma_hold WHERE lot=? AND status='held'",lot):
            cid=row['cid']
            won=cid==winner
            self.move(tx,'settle:'+lot+':'+cid,cid,t,'Trừ cọc vào giá thắng' if won else 'Hoàn cọc',0 if won else HOLD,-HOLD,lot=lot)
            tx.do("UPDATE scma_hold SET status=? WHERE cid=? AND lot=?",'applied' if won else 'returned',cid,lot)
        tx.do("UPDATE scma_intent SET status=? WHERE lot=? AND status IN ('waiting','created')",
              'expired' if test else 'review',lot)

    def advance(self,tx,t):
        for lot in tx.rows("SELECT * FROM scma_lot WHERE status='open' AND stop<=?",t):self.settle(tx,lot,t)
        tx.do("UPDATE scma_intent SET status=CASE WHEN oid IS NOT NULL AND lot<>? THEN 'review' ELSE 'expired' END WHERE status IN ('created','waiting') AND expires<=?",PILOT,t)
    def ticket(self,tx,cid,l,kind,t):
        deposit=kind=='deposit'
        amount=HOLD if deposit else l['due']
        variant=self.variant if deposit else l['variant']
        sku='SCM-AUCTION-HOLD-20000' if deposit else l['sku']
        require(variant and sku and self.live,'offline')
        prev=tx.one("SELECT * FROM scma_intent WHERE cid=? AND lot=? AND kind=? AND status IN ('created','waiting','review')",cid,l['id'],kind)
        if prev:return prev['code']
        expires=min(t+300,l['stop']) if deposit else t+300
        require(expires>t+15,'closed')
        code='SCMA'+secrets.token_hex(12).upper()
        tx.do("INSERT INTO scma_intent(code,cid,lot,kind,amount,created,expires,variant,sku,status) VALUES(?,?,?,?,?,?,?,?,?,'created')",code,cid,l['id'],kind,amount,t,expires,variant,sku)
        return code

    def _apply(self,tx,cid,op,c,t):
        if op=='withdraw':
            a=c.get('amount')
            require(type(a) is int and 0<a<=10**10,'invalid')
            require(not tx.one("SELECT id FROM scma_withdrawal WHERE cid=? AND status IN ('pending','approved')",cid),'pending')
            wid=uuid.uuid4().hex
            self.move(tx,'request:'+wid,cid,t,'Giữ tiền chờ rút',-a,w=a)
            tx.do("INSERT INTO scma_withdrawal(id,cid,amount,at,status) VALUES(?,?,?,?,'pending')",wid,cid,a,t)
            return
        if op=='revoke':
            require(type(c.get('reference')) is str,'invalid')
            r=tx.one("SELECT * FROM scma_withdrawal WHERE cid=? AND id=? AND status='pending'",cid,c['reference'])
            require(r,'duplicate')
            self.resolve(tx,r,'revoked',t)
            return
        require(type(c.get('lot')) is str,'invalid')
        l=tx.one('SELECT * FROM scma_lot WHERE id=?',c['lot'])
        require(l,'closed')
        lot=l['id']
        require(lot!=PRIVATE,'closed')
        demo=scm_exercise.find(self,tx,lot)
        if demo:return scm_exercise.bid(self,tx,cid,c,t,l,demo)
        require(op!='practiceBid','invalid')
        if lot==PILOT:
            require(op=='holdTest' and self.live and c.get('amount')==HOLD,'invalid')
            require(l['status']=='open' and l['start']<=t<l['stop']-15,'closed')
            require(not tx.one("SELECT 1 FROM scma_hold WHERE lot=? AND cid=?",lot,cid),'duplicate')
            old=tx.one("SELECT code,status FROM scma_intent WHERE cid=? AND lot=?",cid,lot)
            if old:
                require(old['status'] in ('created','waiting') and c.get('method')=='qr','review')
                return old['code']
            if c.get('method')=='qr':return self.ticket(tx,cid,l,'deposit',t)
            require(c.get('method')=='wallet','invalid')
            self.hold(tx,lot,cid,t,'wallet')
            return
        if op=='pay':
            require(l['status']=='won' and cid==l['leader'] and not l['paid'] and l['due']>0,'closed')
            return self.ticket(tx,cid,l,'balance',t)
        require(op=='bid' and self.live,'offline')
        require(l['status']=='open' and l['start']<=t<l['stop'],'closed')
        expected=l['price']+l['step'] if l['bids'] else l['opening']
        require(type(c.get('price')) is int and type(c.get('version')) is int and c['price']==expected and
                expected<=10**10 and c['version']==l['bids'] and cid!=l['leader'],'price')
        held=tx.one("SELECT * FROM scma_hold WHERE cid=? AND lot=? AND status='held'",cid,lot)
        if not held:
            if c.get('method')=='qr':return self.ticket(tx,cid,l,'deposit',t)
            require(c.get('method')=='wallet','invalid')
            require(not tx.one("SELECT code FROM scma_intent WHERE cid=? AND lot=? AND status IN ('waiting','created','review')",cid,lot),'pending')
            self.hold(tx,lot,cid,t,'wallet')
        else:require(c.get('method')=='held','duplicate')
        tx.do("INSERT INTO scma_bid VALUES (?,?,?,?,?)",lot,l['bids']+1,cid,expected,t)
        tx.do("UPDATE scma_lot SET leader=?,price=?,bids=bids+1 WHERE id=?",cid,expected,lot)

    def command(self,cid,c):
        op=c.get('op')
        require(type(c.get('key')) is str and re.fullmatch('[0-9a-f-]{36}',c['key']),'invalid')
        spec={k:v for k,v in c.items() if k!='proof'}
        digest=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
        self.tick()
        with self.tx() as tx:
            t=self.now()
            if not tx.one('SELECT cid FROM scma_member WHERE cid=?',cid):
                require(op=='practiceBid' and c.get('method')=='free' and type(c.get('lot')) is str
                        and canonical_id(cid) and (scm_exercise.find(self,tx,c['lot']) or {}).get('deposit')==0,'account')
            previous=tx.one('SELECT digest,code FROM scma_command WHERE cid=? AND opid=?',cid,c['key'])
            if previous:
                require(previous['digest']==digest,'duplicate')
                return previous['code']
            code=self._apply(tx,cid,op,c,t)
            tx.do('INSERT INTO scma_command VALUES(?,?,?,?)',cid,c['key'],digest,code)
            return code

    def tick(self):
        with self.tx() as tx:self.advance(tx,self.now())

    def idle(self):
        with self.tx() as tx:
            return not (tx.one("SELECT 1 FROM scma_lot WHERE status='open' LIMIT 1") or
                        tx.one("SELECT 1 FROM scma_intent WHERE status IN ('created','waiting') OR "
                               "(status='expired' AND expires>?) LIMIT 1",self.now()-1800))
    def resolve(self,tx,r,action,t,payout=None):
        require((r['status']=='pending' and action in ('approved','rejected','revoked')) or
                (r['status']=='approved' and action in ('sent','rejected')),'duplicate')
        a=r['amount']
        if action=='sent':
            require(payout and re.fullmatch('[a-zA-Z0-9_-]{6,80}',payout),'invalid')
            self.move(tx,'sent:'+r['id'],r['cid'],t,'Đã chi tiền',w=-a)
        elif action!='approved':
            self.move(tx,'return:'+r['id'],r['cid'],t,'Hoàn tiền chờ rút',f=a,w=-a)
        tx.do('UPDATE scma_withdrawal SET status=?,payout=? WHERE id=?',action,payout,r['id'])

    def reconcile(self,code,oid,order,rows):
        with self.tx() as tx:
            t=self.now()
            self.advance(tx,t)
            q=tx.one('SELECT * FROM scma_intent WHERE code=?',code)
            if not q or q['status'] in ('paid','review'):return
            def review():
                tx.do("UPDATE scma_intent SET status='review' WHERE code=?",code)
            if not oid or not order or canonical_id(order.get('id'))!=oid or (q['oid'] and q['oid']!=oid):return review()
            if tx.one('SELECT code FROM scma_intent WHERE oid=? AND code<>?',oid,code):return review()
            tx.do('UPDATE scma_intent SET oid=? WHERE code=?',oid,code)
            pilot=q['kind']=='deposit' and (q['lot'] in (PILOT,PRIVATE) or bool(scm_exercise.find(self,tx,q['lot'])))
            result=verdict(q,order,rows,self.gateway,t,pilot_recheck=pilot)
            if result=='waiting' and q['status']!='expired':
                tx.do("UPDATE scma_intent SET status='waiting' WHERE code=?",code)
                return
            if result=='review' or not canonical_id(result) or (q['status']=='expired' and not pilot):return review()
            if tx.one('SELECT code FROM scma_intent WHERE receipt=?',result):return review()
            ref=bank_id(order,rows)
            if not ref or tx.one('SELECT code FROM scma_bank WHERE reference_hash=?',ref):return review()
            if getattr(self,'desk',False) and tx.one('SELECT 1 FROM scma_qr_test WHERE reference_hash=? OR oid=? OR receipt=?',ref,oid,result):return review()
            l=tx.one("SELECT * FROM scma_lot WHERE id=?",q['lot'])
            cid=q['cid']
            if q['kind']=='deposit':
                closed=l['status']!='open' or not l['start']<=t<l['stop']
                if (closed and not pilot) or q['variant']!=self.variant:return review()
                if tx.one("SELECT cid FROM scma_hold WHERE cid=? AND lot=?",cid,l['id']):return review()
                self.move(tx,'qr:'+result,cid,t,'Nhận cọc QR',HOLD,lot=l['id'])
                self.hold(tx,l['id'],cid,t,'qr')
                if closed:
                    # Sapo proved that the payment was in time. The test has
                    # already ended, so release it in this same transaction.
                    self.move(tx,'settle:'+l['id']+':'+cid,cid,t,'Hoàn cọc',HOLD,-HOLD,lot=l['id'])
                    tx.do("UPDATE scma_hold SET status='returned' WHERE lot=? AND cid=?",l['id'],cid)
            else:
                if l['status']!='won' or l['leader']!=cid or l['paid'] or l['due']!=q['amount'] or l['variant']!=q['variant'] or l['sku']!=q['sku']:return review()
                tx.do("UPDATE scma_lot SET paid=1 WHERE id=?",l['id'])
                self.move(tx,'paid:'+result,cid,t,'Đã trả phần còn lại',lot=l['id'])
            tx.do("INSERT INTO scma_bank(reference_hash,code) VALUES(?,?)",ref,code)
            tx.do("UPDATE scma_intent SET status='paid',receipt=? WHERE code=?",result,code)

    def snapshot(self,cid=None,ticket=None):
        def check(i):
            if not i:return None
            return {k:i[k] for k in ('code','amount','variant','expires','status','kind')}
        with self.tx() as tx:
            t=self.now()
            self.advance(tx,t)
            out=dict(now=t,verified=bool(cid),opened=False,live=self.live,lots=[],wallet=None)
            member=tx.one("SELECT * FROM scma_member WHERE cid=?",cid) if cid else None
            if member:
                out.update(opened=True,since=member['created'])
                w={k:member[k] for k in ('free','held','wait')}
                w['history']=tx.rows("SELECT name,at,df AS amount,dh AS held,dw AS pending,lot FROM scma_event WHERE cid=? ORDER BY at DESC,id DESC LIMIT 50",cid)
                w['pending']=tx.rows("SELECT id,amount,at FROM scma_withdrawal WHERE cid=? AND status='pending'",cid)
                out['wallet']=w
            if ticket and member:
                out['ticket']=check(tx.one("SELECT * FROM scma_intent WHERE cid=? AND code=? AND status IN ('created','review','waiting')",cid,ticket))
            for l in tx.rows("SELECT * FROM scma_lot WHERE status='open' OR (status='won' AND (leader=? OR stop>?)) ORDER BY start DESC",cid,t-86400):
                lot=l['id']
                if lot==PRIVATE:continue
                data={k:l[k] for k in ('id','title','image','price','start','step','bids','status')}
                data.update(end=l['stop'],deposit=HOLD,next=l['price']+l['step'] if l['bids'] else l['opening'],qrReady=self.live)
                demo=scm_exercise.find(self,tx,lot)
                if demo:
                    allowed=scm_exercise.allowed(demo,cid)
                    data.update(practice=True,deposit=demo['deposit'],next=l['price']+l['step'],
                                throughDay=bool(demo['through_day']),readOnly=not allowed,
                                qrReady=bool(allowed and self.live and demo['deposit']))
                    if cid:data['leading']=demo['leader']==cid
                if l['start']>t:data['status']='upcoming'
                if member:
                    data['held']=bool(tx.one("SELECT lot FROM scma_hold WHERE cid=? AND lot=? AND status='held'",cid,lot))
                    data['leading']=(demo or l)['leader']==cid and l['status']=='open'
                    if l['leader']==cid and l['status']=='won':
                        data.update(winner=True,due=l['due'],paid=bool(l['paid']),paymentReady=self.live and bool(l['variant']))
                    data['intent']=check(tx.one("SELECT * FROM scma_intent WHERE cid=? AND lot=? AND status IN ('created','waiting','review') ORDER BY created DESC LIMIT 1",cid,lot))
                if lot==PILOT:
                    if member and not data.get('held') and not data.get('intent'):
                        data['intent']=check(tx.one("SELECT * FROM scma_intent WHERE cid=? AND lot=? AND status='expired'",cid,lot))
                    out['pilot']={k:data[k] for k in ('id','title','start','end','status','deposit','held','intent') if k in data}
                else:out['lots'].append(data)
            if getattr(self,'desk',False):
                from scm_desk import decorate
                scm_exercise.attach(self,tx,out,cid)
                decorate(tx,out)
            return out

    def reconcile_list(self):
        with self.tx() as tx:
            return tx.rows("SELECT code,oid,amount,created,expires FROM scma_intent WHERE status IN ('created','waiting') OR (status='expired' AND expires>?) ORDER BY created",self.now()-1800)

    def validate(self):
        with self.tx() as tx:
            for a in tx.rows('SELECT * FROM scma_member'):
                cid=a['cid']
                sums=tx.one("SELECT COALESCE(sum(df),0) AS free,COALESCE(sum(dh),0) AS held,COALESCE(sum(dw),0) AS wait FROM scma_event WHERE cid=?",cid)
                holds=tx.one("SELECT COUNT(*) AS n FROM scma_hold WHERE cid=? AND status='held'",cid)['n']
                pending=tx.one("SELECT COALESCE(sum(amount),0) AS n FROM scma_withdrawal WHERE cid=? AND status IN ('pending','approved')",cid)['n']
                require(all(a[k]==sums[k] for k in sums) and a['held']==holds*HOLD and a['wait']==pending,'unbalanced')
            net=tx.one("SELECT COALESCE(sum(free+held+wait),0) AS n FROM scma_member")['n']
            inbound=tx.one("SELECT COALESCE(sum(amount),0) AS n FROM scma_intent WHERE status='paid' AND kind='deposit'")['n']
            used=tx.one("SELECT COUNT(*) AS n FROM scma_hold WHERE status='applied'")['n']
            sent=tx.one("SELECT COALESCE(sum(amount),0) AS n FROM scma_withdrawal WHERE status='sent'")['n']
            require(inbound==net+sent+used*HOLD,'unbalanced')
            return True

def db_path():
    dsn=os.environ.get('SCM_AUCTION_DSN','')
    if dsn.startswith(('postgres://','postgresql://')):return dsn
    from scm_disk import mounted
    if os.environ.get('SCM_AUCTION_DISK')=='/var/data' and mounted('/var/data'):
        return '/var/data/scm-auctions-v1.sqlite3'
    return None

def trial():
    return os.getenv('SCM_AUCTION_TRIAL','0')!='0'

def enabled():
    return (not trial() and os.getenv('SCM_AUCTION_ENABLE')=='verified' and
            os.getenv('SCM_SETTLEMENT_CHECK')=='passed')

class Engine:
    def __init__(self,key,secret,report):
        self.info=report
        self.provider=Sapo(key,secret,os.getenv('SCM_QR_GATEWAY',''))
        self.db=None
        self.info.update(ledger='not_attached',money=False,trial=trial())
        self.path=db_path()
        if self.path:self.attach()
        elif os.getenv('SCM_AUCTION_DISK'):self.info.update(ledger='mount_missing')

    def attach(self):
        try:
            if not self.path.startswith(('postgresql://','postgres://')):
                from scm_disk import check_existing,backup,isolated_test
                reopened=check_existing(self.path)
            candidate=Ledger(self.path,self.provider.gateway,os.getenv('SCM_HOLD_VARIANT',''),enabled())
            candidate.validate()
            if candidate.live and candidate.desk:
                from scm_public import verified,VARIANT
                with candidate.tx() as tx:
                    candidate.live=bool(reopened and candidate.variant==VARIANT and verified(tx) and
                                        re.fullmatch('[0-9a-f]{24}',os.getenv('SCM_AUCTION_OWNER_REF','')))
            if candidate.pg:
                from scm_pgcheck import check
                self.info['postgres_test']='checking'
                require(check(self.path),'postgres_test')
                self.info['postgres_test']='passed_rolled_back'
            else:
                require(isolated_test(),'sqlite_test')
                backup(self.path,restore=True)
                self.info.update(sqlite_test='isolated_passed',backup='verified',restore_test='passed',
                                 volume='reopened' if reopened else 'initialized')
            self.info.pop('database_error',None)
            self.info.update(ledger='attached',mode='auction_live' if candidate.live else 'wallet_only',
                             money=candidate.live,storage='postgres' if candidate.pg else 'disk',
                             audit='balanced',member_storage='available')
            self.db=candidate
        except Exception as ex:
            self.db=None
            if self.info.get('postgres_test')=='checking':self.info['postgres_test']='failed'
            self.info.update(ledger='unavailable',database_error=type(ex).__name__,money=False)
    def ready(self):return self.db is not None
    def copies(self):
        from scm_disk import backup
        while self.db:
            time.sleep(300)
            if not self.db:return
            try:
                backup(self.path)
                self.info.update(backup='verified')
            except Exception:
                if self.db:self.db.live=False
                self.info.update(backup='review',money=False,mode='wallet_only')
    def public(self):return self.db.snapshot()
    def handle(self,cid,data):
        op=data.get('op')
        require(not trial() or op in ('open','view'),'offline',503)
        if op=='directQR':
            from scm_checkout import transaction
            return transaction(self,cid,data.get('code'))
        if op=='checkout':
            from scm_public import checkout
            return checkout(self,cid,data.get('code'))
        if op in ('bid','practiceBid') and data.get('method')=='qr' and data.get('activate') is True:
            require(type(data.get('lot')) is str and self.db.live,'invalid')
            with self.db.tx() as tx:
                lot=tx.one("SELECT * FROM scma_lot WHERE id=? AND status='open' AND start<=? AND stop>?",
                           data['lot'],self.db.now(),self.db.now()+15)
                require(lot and lot['id'] not in (PILOT,PRIVATE),'closed')
                exercise=scm_exercise.find(self.db,tx,lot['id'])
                if exercise:require(scm_exercise.allowed(exercise,cid),'forbidden',403)
                require((op=='practiceBid' and exercise and exercise['deposit']==HOLD) or
                        (op=='bid' and not exercise),'invalid')
                member=tx.one('SELECT cid FROM scma_member WHERE cid=?',cid)
            if not member:
                with self.provider.client() as c:since=load_member(c,cid,True)
                self.db.register(cid,since)
        code=None
        if op in ('open','view'):
            with self.db.tx() as tx:member=tx.one('SELECT cid FROM scma_member WHERE cid=?',cid)
            if not member:
                with self.provider.client() as c:
                    since=load_member(c,cid,op=='open')
                if since:self.db.register(cid,since)
        else:code=self.db.command(cid,data)
        return self.db.snapshot(cid,code)
    def run(self):
        if not self.path:return
        while not self.db:
            self.info.update(scheduler='retry')
            time.sleep(30)
            self.attach()
        if not self.db.pg:
            from threading import Thread
            from scm_qr_trial import worker
            Thread(target=self.copies,daemon=True).start()
            Thread(target=worker,args=(self,),daemon=True).start()
        last_audit=0
        last_read=0
        while True:
            try:
                if not last_audit or time.monotonic()-last_audit>=90:
                    self.db.validate()
                    self.info.update(audit='balanced')
                    last_audit=time.monotonic()
                if self.db.idle():
                    self.info.update(scheduler='ready',idle=True)
                    time.sleep(2 if self.db.live else 60)
                    continue
                self.db.tick()
                if time.monotonic()-last_read>=10:
                    tickets=self.db.reconcile_list()
                    if tickets and self.provider.gateway:
                        self.provider.observe(tickets,self.db.reconcile)
                    last_read=time.monotonic()
                self.info.update(scheduler='ready',idle=False)
            except Exception as exc:
                if isinstance(exc,Stop) and exc.reason=='unbalanced':
                    self.db.live=False
                    self.db=None
                    self.info.update(money=False,scheduler='audit_required',ledger='paused',audit='failed')
                    return
                self.info.update(scheduler='retry')
                time.sleep(6)
            time.sleep(1)
