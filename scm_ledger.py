"""Single-store auction ledger. Money in VND integers. No funding or settlement from client assertions."""
from contextlib import contextmanager
import re,time,secrets,hashlib,json,os,uuid,sqlite3
from scm_identity import require,Stop,load_member
from scm_evidence import HOLD,canonical_id,verdict,Sapo,instant,vnd,order_note
from scm_bank import GATEWAY,norm,bank_id
from scm_public import PILOT,PRIVATE,WALLET,VARIANT,verified
import scm_topup
import scm_exercise
import scm_proxy
import scm_categories,scm_nonpayment
import scm_auctions,scm_winpay,scm_phone,scm_signup,scm_contact
import scm_outbid
SCHEMA="""
CREATE TABLE IF NOT EXISTS scma_member(cid TEXT PRIMARY KEY,created BIGINT NOT NULL,free BIGINT DEFAULT 0 NOT NULL CHECK(free>=0),held BIGINT DEFAULT 0 NOT NULL CHECK(held>=0),wait BIGINT DEFAULT 0 NOT NULL CHECK(wait>=0));
CREATE TABLE IF NOT EXISTS scma_lot(id TEXT PRIMARY KEY,title TEXT NOT NULL,image TEXT NOT NULL,start BIGINT NOT NULL,stop BIGINT NOT NULL,opening BIGINT NOT NULL CHECK(opening>=1000000),step BIGINT NOT NULL CHECK(step>0),status TEXT NOT NULL,leader TEXT,price BIGINT NOT NULL,bids BIGINT NOT NULL DEFAULT 0,due BIGINT,paid INTEGER NOT NULL DEFAULT 0,variant TEXT,sku TEXT);
CREATE TABLE IF NOT EXISTS scma_hold(lot TEXT REFERENCES scma_lot(id),cid TEXT REFERENCES scma_member(cid),source TEXT NOT NULL,status TEXT NOT NULL,PRIMARY KEY(lot,cid));
CREATE TABLE IF NOT EXISTS scma_bid(lot TEXT REFERENCES scma_lot(id),n BIGINT NOT NULL,cid TEXT REFERENCES scma_member(cid),price BIGINT NOT NULL,at BIGINT NOT NULL,PRIMARY KEY(lot,n));
CREATE TABLE IF NOT EXISTS scma_event(id TEXT PRIMARY KEY,cid TEXT REFERENCES scma_member(cid),at BIGINT NOT NULL,name TEXT NOT NULL,df BIGINT NOT NULL,dh BIGINT NOT NULL,dw BIGINT NOT NULL,lot TEXT);
CREATE INDEX IF NOT EXISTS scma_history ON scma_event(cid,at);
CREATE TABLE IF NOT EXISTS scma_intent(code TEXT PRIMARY KEY,cid TEXT REFERENCES scma_member(cid),lot TEXT REFERENCES scma_lot(id),kind TEXT NOT NULL,amount BIGINT NOT NULL CHECK(amount>0),created BIGINT NOT NULL,expires BIGINT NOT NULL,variant TEXT NOT NULL,sku TEXT NOT NULL,status TEXT NOT NULL,oid TEXT UNIQUE,receipt TEXT UNIQUE);
CREATE UNIQUE INDEX IF NOT EXISTS scma_pending ON scma_intent(cid,lot,kind) WHERE status IN ('created','waiting','review');
CREATE INDEX IF NOT EXISTS scma_intent_member ON scma_intent(cid,lot,kind,status);
CREATE INDEX IF NOT EXISTS scma_intent_timing ON scma_intent(status,expires);
CREATE TABLE IF NOT EXISTS scma_withdrawal(id TEXT PRIMARY KEY,cid TEXT REFERENCES scma_member(cid),amount BIGINT NOT NULL CHECK(amount>0),at BIGINT NOT NULL,status TEXT NOT NULL,payout TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS scma_command(cid TEXT NOT NULL,opid TEXT NOT NULL,digest TEXT NOT NULL,code TEXT,PRIMARY KEY(cid,opid));
CREATE TABLE IF NOT EXISTS scma_funding(code TEXT PRIMARY KEY REFERENCES scma_intent(code),started BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS scma_bank(reference_hash TEXT PRIMARY KEY,code TEXT NOT NULL UNIQUE REFERENCES scma_intent(code));
"""+scm_proxy.SCHEMA

# A failed form with no order may be replaced by a wallet hold. A request
# that may already have created an order remains locked for reconciliation.
FORM_FAILURES=('profile','provider_form','amount','note','province')
DISCOVERY=1800

def uncertain(tx,cid,key):
    # Includes outstanding submissions from versions that marked every
    # unlinked, timed-out checkout expired. Do not issue a second payable QR.
    return tx.one("""SELECT i.* FROM scma_intent i LEFT JOIN scma_inline x ON x.code=i.code
        WHERE i.cid=? AND i.lot=? AND i.kind='deposit' AND i.status='expired'
        AND (i.oid IS NOT NULL OR i.receipt IS NOT NULL OR x.stage NOT IN
            ('profile','provider_form','amount','note','province','starting','cart'))
        ORDER BY i.created DESC LIMIT 1""",cid,key)

def unpaid_void(q,oid,order,rows,t):
    """Only an independently matched, terminally cancelled Sapo order permits a retry.
    No money movement is made here. Absence of a receipt alone is insufficient.
    """
    if (q['kind'] not in ('deposit','topup') or q['lot'] in (PILOT,PRIVATE) or q['receipt'] or
            not isinstance(order,dict) or not isinstance(rows,list) or not oid or
            canonical_id(order.get('id'))!=oid or (q['oid'] and q['oid']!=oid)):return False
    created=instant(order.get('created_on'))
    cancelled=instant(order.get('cancelled_on'))
    void=order.get('financial_status')=='voided'
    if not (q['created']<=created<min(t+1,q['expires']) and
            (void or (order.get('financial_status') in ('pending','unpaid') and created<=cancelled<t+1)) and
            order.get('source_name')=='web' and order.get('test') in (False,None) and
            not order.get('paid_on') and order_note(order)==q['code'] and
            order.get('currency')=='VND' and vnd(order.get('total_price'))==q['amount']==HOLD and
            vnd(order.get('total_discounts'))==0 and not order.get('discount_codes')):return False
    customer=order.get('customer')
    ids=[v for v in (order.get('customer_id'),customer.get('id') if isinstance(customer,dict) else None) if v is not None]
    if not ids or any(canonical_id(v)!=q['cid'] for v in ids):return False
    lines=order.get('line_items')
    if not isinstance(lines,list) or len(lines)!=1 or not isinstance(lines[0],dict):return False
    line=lines[0]
    if not (canonical_id(line.get('variant_id'))==q['variant'] and line.get('sku')==q['sku']
            and line.get('requires_shipping') is False and type(line.get('quantity')) is int
            and line['quantity']==1 and vnd(line.get('price'))==HOLD):return False
    return all(isinstance(r,dict) and canonical_id(r.get('order_id'))==oid and
               ((r.get('kind')=='void' and r.get('status')=='success') or
                (r.get('kind') in ('sale','capture','authorization') and r.get('status') in ('error','failure')))
               for r in rows)

def can_switch(tx,intent):
    if intent['status']!='created' or intent['oid'] or intent['receipt'] or tx.pg:return False
    stage=tx.one('SELECT stage FROM scma_inline WHERE code=?',intent['code'])
    return bool(stage and stage['stage'] in FORM_FAILURES)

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
    def __init__(self,path,gateway,variant='',accept=False,clock=time.time,*,before_upgrade=None):
        self.path=path
        self.pg=path.startswith(('postgresql://','postgres://'))
        self.gateway=gateway
        self.variant=canonical_id(variant)
        self.live=bool(accept and self.variant and norm(gateway)==norm(GATEWAY))
        self.now=lambda:int(clock())
        self.desk=not self.pg
        self.bid_mode=False
        if self.desk and os.path.isfile(path):
            scm_auctions.migrate_deadlines(path,before_upgrade)
        with self.tx() as tx:
            for cmd in SCHEMA.split(';'):
                if cmd.strip():tx.do(cmd)
            if self.desk:
                from scm_desk import DB_SCHEMA
                import scm_newyear,scm_ny_campaign,scm_vault,scm_collector
                import scm_offers,scm_offer_mail,scm_stock_drafts,scm_notices,scm_notice_orders,scm_notice_bids
                import scm_partner,scm_partner_catalog,scm_partner_orders,scm_retail_timeout
                import scm_partner_finance,scm_partner_stack,scm_partner_stock,scm_stack_ship,scm_shipping,scm_spx
                for cmd in DB_SCHEMA:tx.do(cmd)
                for schema in (scm_auctions.SCHEMA,scm_winpay.SCHEMA,scm_phone.SCHEMA,scm_signup.SCHEMA,scm_contact.SCHEMA,
                               scm_categories.SCHEMA,scm_nonpayment.SCHEMA,scm_partner.SCHEMA,
                               scm_partner_catalog.SCHEMA,scm_stock_drafts.SCHEMA,scm_partner_orders.SCHEMA,
                               scm_partner_finance.SCHEMA,scm_partner_stack.SCHEMA,scm_partner_stock.SCHEMA,
                               scm_stack_ship.SCHEMA,scm_outbid.SCHEMA,scm_shipping.SCHEMA,scm_spx.SCHEMA,scm_retail_timeout.SCHEMA,scm_offers.SCHEMA,
                               scm_offer_mail.SCHEMA,scm_notices.SCHEMA,scm_notice_orders.SCHEMA,scm_notice_bids.SCHEMA,
                               scm_newyear.SCHEMA,scm_ny_campaign.SCHEMA,scm_vault.SCHEMA,scm_collector.SCHEMA):
                    for cmd in schema.split(';'):
                        if cmd.strip():tx.do(cmd)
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
        require(lot not in (PILOT,PRIVATE,WALLET),'invalid')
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
        if getattr(self,'bid_mode',False):
            scm_auctions.advance(tx,t)
            scm_phone.clean(tx,t)
            scm_signup.clean(tx,t)
        for lot in tx.rows("SELECT * FROM scma_lot WHERE status='open' AND stop<=?",t):self.settle(tx,lot,t)
        if getattr(self,'desk',False):
            # No-sale exercises may discover an on-time transfer after QR
            # expiry. Keep the known order locked until evidence arrives.
            tx.do("""UPDATE scma_intent SET status='expired' WHERE kind='deposit'
                     AND status IN ('created','waiting') AND expires<=?
                     AND lot IN (SELECT lot FROM scma_exercise)""",t)
            tx.do("""UPDATE scma_intent SET status='review' WHERE kind='deposit'
                     AND lot NOT IN (?,?) AND status IN ('created','waiting') AND expires<=?
                     AND code IN (SELECT code FROM scma_inline WHERE stage NOT IN
                         ('profile','provider_form','amount','note','province','starting','cart'))""",
                  PILOT,PRIVATE,t)
            # Once the late receipt window closes, surface any unresolved
            # payment in the owner's review queue. Never credit from review.
            tx.do("""UPDATE scma_intent SET status='review' WHERE code IN (
                SELECT MAX(i.code) FROM scma_intent i LEFT JOIN scma_inline x ON i.code=x.code
                WHERE i.status='expired' AND i.expires<=? AND i.kind='deposit' AND i.lot NOT IN (?,?)
                  AND (i.oid IS NOT NULL OR x.stage NOT IN
                       ('profile','provider_form','amount','note','province','starting','cart'))
                  AND NOT EXISTS (SELECT 1 FROM scma_intent p WHERE p.cid=i.cid AND p.lot=i.lot
                      AND p.kind='deposit' AND p.status IN ('created','waiting','review'))
                GROUP BY i.cid,i.lot)""",t-DISCOVERY,PILOT,PRIVATE)
            tx.do("""UPDATE scma_intent SET status='expired' WHERE kind='topup'
                    AND status IN ('created','waiting') AND expires<=?""",t)
            tx.do("""UPDATE scma_intent SET status='review' WHERE kind='topup' AND
                    status='expired' AND oid IS NOT NULL AND expires<=? AND NOT EXISTS
                    (SELECT 1 FROM scma_intent newer WHERE newer.cid=scma_intent.cid AND
                      newer.kind='topup' AND newer.status IN ('created','waiting','review'))""",t-DISCOVERY)
        tx.do("UPDATE scma_intent SET status=CASE WHEN oid IS NOT NULL AND lot<>? THEN 'review' ELSE 'expired' END WHERE status IN ('created','waiting') AND expires<=?",PILOT,t)
    def ticket(self,tx,cid,l,kind,t):
        deposit=kind in ('deposit','topup')
        amount=HOLD if deposit else l['due']
        variant=self.variant if deposit else l['variant']
        sku='SCM-AUCTION-HOLD-20000' if deposit else l['sku']
        require(variant and sku and self.live,'offline')
        prev=tx.one("SELECT * FROM scma_intent WHERE cid=? AND lot=? AND kind=? AND status IN ('created','waiting','review')",cid,l['id'],kind)
        if prev:return prev['code']
        expires=min(t+300,l['stop']) if kind=='deposit' else t+300
        require(expires>t+15,'closed')
        code='SCMA'+secrets.token_hex(12).upper()
        tx.do("INSERT INTO scma_intent(code,cid,lot,kind,amount,created,expires,variant,sku,status) VALUES(?,?,?,?,?,?,?,?,?,'created')",code,cid,l['id'],kind,amount,t,expires,variant,sku)
        return code

    def entry(self,tx,cid,req,t,lot):
        key=lot['id']
        require(t<lot['stop']-15,'closed')
        require(not tx.one('SELECT 1 FROM scma_hold WHERE cid=? AND lot=?',cid,key),'duplicate')
        pending=tx.one("""SELECT * FROM scma_intent WHERE cid=? AND lot=? AND kind='deposit'
                          AND status IN ('waiting','created','review')""",cid,key)
        if pending:require(pending['status']!='review','review')
        if getattr(self,'desk',False):
            require(not uncertain(tx,cid,key),'review')
        if req.get('method')=='qr':return self.ticket(tx,cid,lot,'deposit',t)
        require(req.get('method')=='wallet','invalid')
        if pending:
            require(req['op']=='join' and can_switch(tx,pending),'pending')
            tx.do("UPDATE scma_intent SET status='expired' WHERE code=?",pending['code'])
        self.hold(tx,key,cid,t,'wallet')

    def paid_bid(self,tx,cid,req,t,lot,demo=None):
        require(self.live,'offline')
        require(lot['status']=='open' and lot['start']<=t<lot['stop'],'closed')
        op=req['op']
        if op=='join':
            require(type(req.get('amount')) is int and req['amount']==HOLD,'invalid')
            require(scm_proxy.minimum(lot,demo,None)<=scm_proxy.LIMIT,'closed')
            return self.entry(tx,cid,req,t,lot)
        if op=='maxBid':
            return scm_proxy.place(tx,cid,req,t,lot,demo)
        # Old tabs still send one-step bids. Preserve their exact authorization
        # and route them through the same ceiling and tie-break rules.
        require(op==('practiceBid' if demo else 'bid'),'invalid')
        expected=scm_proxy.minimum(lot,demo,None)
        require(type(req.get('price')) is int and type(req.get('version')) is int
                and req['price']==expected and expected<=scm_proxy.LIMIT
                and req['version']==lot['bids'] and cid!=(demo or lot)['leader'],'price')
        if req.get('method')!='held':
            code=self.entry(tx,cid,req,t,lot)
            if code:return code
        return scm_proxy.place(tx,cid,req,t,lot,demo)

    def _apply(self,tx,cid,op,c,t,checked=None):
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
        require(lot not in (PRIVATE,WALLET),'closed')
        demo=scm_exercise.find(self,tx,lot)
        if op=='topup':return scm_topup.request(self,tx,cid,c,t,l,demo,checked)
        if op=='join' and c.get('previous') is not None:
            require(self.live and self.desk and demo and demo['deposit']==HOLD and
                    scm_exercise.allowed(demo,cid) and l['start']<=t and
                    scm_proxy.minimum(l,demo,None)<=scm_proxy.LIMIT,'closed')
            require(c.get('method')=='wallet' and type(c.get('amount')) is int and c['amount']==HOLD,'invalid')
            old=scm_topup.check_previous(tx,cid,c,t,checked)
            # Preserve the old order for manual review or a confirmed cancellation.
            # This never credits money, pays Sapo or charges the customer again.
            tx.do("UPDATE scma_intent SET status='review' WHERE code=?",old['code'])
            return self.hold(tx,lot,cid,t,'wallet')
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
        return self.paid_bid(tx,cid,c,t,l)

    def command(self,cid,c,*,checked=None):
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
            code=self._apply(tx,cid,op,c,t,checked)
            tx.do('INSERT INTO scma_command VALUES(?,?,?,?)',cid,c['key'],digest,code)
            return code

    def tick(self):
        with self.tx() as tx:self.advance(tx,self.now())

    def idle(self):
        with self.tx() as tx:
            if self.bid_mode and tx.one("SELECT 1 FROM scma_sale WHERE status IN ('open','won') LIMIT 1"):return False
            return not (tx.one("SELECT 1 FROM scma_lot WHERE status='open' LIMIT 1") or
                        tx.one("SELECT 1 FROM scma_intent WHERE status IN ('created','waiting') OR "
                               "(status='expired' AND expires>?) LIMIT 1",self.now()-DISCOVERY))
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
            if not q or q['status'] in ('paid','voided'):return
            # A review may be released only for its already linked, cancelled
            # order. It cannot be credited from a subsequently supplied receipt.
            if q['status']=='review' and not q['oid']:return
            if unpaid_void(q,oid,order,rows,t) and not tx.one(
                    'SELECT 1 FROM scma_intent WHERE oid=? AND code<>?',oid,code):
                tx.do("UPDATE scma_intent SET status='voided',oid=? WHERE code=?",oid,code)
                return
            if q['status']=='review':return
            def review():
                # If Sapo unexpectedly links an expired order after a fresh
                # request, suspend the active request instead of billing twice.
                if q['status']=='expired' and tx.do("""UPDATE scma_intent SET status='review'
                        WHERE cid=? AND lot=? AND kind=? AND status IN ('created','waiting','review')""",
                        q['cid'],q['lot'],q['kind']).rowcount:return
                tx.do("UPDATE scma_intent SET status='review' WHERE code=?",code)
            if not oid or not order or canonical_id(order.get('id'))!=oid or (q['oid'] and q['oid']!=oid):return review()
            if tx.one('SELECT code FROM scma_intent WHERE oid=? AND code<>?',oid,code):return review()
            tx.do('UPDATE scma_intent SET oid=? WHERE code=?',oid,code)
            funding=q['kind']=='topup'
            if funding and (q['lot']!=WALLET or q['variant']!=self.variant or not tx.one(
                    "SELECT 1 FROM scma_funding WHERE code=? AND started<=?",code,instant(order.get('created_on')))):
                return review()
            pilot=funding or q['kind']=='deposit' and (q['lot'] in (PILOT,PRIVATE) or bool(scm_exercise.find(self,tx,q['lot'])))
            if q['status']=='expired' and (t>=q['expires']+DISCOVERY or tx.one(
                    """SELECT 1 FROM scma_intent WHERE cid=? AND lot=? AND kind=?
                       AND status IN ('created','waiting','review')""",q['cid'],q['lot'],q['kind'])):
                return review()
            result=verdict(q,order,rows,self.gateway,t,pilot_recheck=pilot)
            if (q['status']=='expired' and pilot and t<q['expires']+DISCOVERY
                    and order.get('financial_status')=='pending' and not order.get('paid_on')
                    and isinstance(rows,list) and all(isinstance(r,dict) and r.get('status')=='pending' for r in rows)):
                return
            if result=='waiting' and q['status']!='expired':
                tx.do("UPDATE scma_intent SET status='waiting' WHERE code=?",code)
                return
            if result=='review' or not canonical_id(result) or (q['status']=='expired' and not pilot):return review()
            if tx.one('SELECT code FROM scma_intent WHERE receipt=?',result):return review()
            ref=bank_id(order,rows)
            if not ref or tx.one('SELECT code FROM scma_bank WHERE reference_hash=?',ref):return review()
            if getattr(self,'bid_mode',False) and tx.one('SELECT 1 FROM scma_winpay WHERE ref=? OR oid=? OR receipt=?',ref,oid,result):return review()
            if getattr(self,'desk',False) and tx.one('SELECT 1 FROM scma_shipment WHERE ref=? OR oid=? OR receipt=?',ref,oid,result):return review()
            if getattr(self,'desk',False) and tx.one('SELECT 1 FROM scma_qr_test WHERE reference_hash=? OR oid=? OR receipt=?',ref,oid,result):return review()
            l=tx.one("SELECT * FROM scma_lot WHERE id=?",q['lot'])
            cid=q['cid']
            if funding:
                if not l or l['status']!='wallet':return review()
                self.move(tx,'qr:'+result,cid,t,'Nạp ví qua QR Sapo',HOLD)
            elif q['kind']=='deposit':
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
            result={k:i[k] for k in ('code','amount','variant','expires','status','kind')}
            if i['status']=='expired' and i['lot'] not in (PILOT,PRIVATE) and (i['kind']!='topup' or i['oid']):
                result['status']='review'
            if i['kind']=='deposit' and i['lot'] not in (PILOT,PRIVATE) and getattr(self,'desk',False):
                result['canUseWallet']=can_switch(tx,i)
                if i['status'] in ('expired','review') and i['oid']:
                    old=scm_topup.legacy(tx,cid,i['lot'],t)
                    if old and old['code']==i['code']:result['legacySwitch']=True
            return result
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
                if getattr(self,'desk',False):
                    w['topup']=check(tx.one("""SELECT * FROM scma_intent WHERE cid=? AND kind='topup'
                        ORDER BY CASE WHEN status IN ('created','waiting','review') THEN 0 ELSE 1 END,
                            created DESC,rowid DESC LIMIT 1""",cid))
                out['wallet']=w
            if ticket and member:
                out['ticket']=check(tx.one("SELECT * FROM scma_intent WHERE cid=? AND code=? AND status IN ('created','review','waiting')",cid,ticket))
            for l in tx.rows("SELECT * FROM scma_lot WHERE status='open' OR (status='won' AND (leader=? OR stop>?)) ORDER BY start DESC",cid,t-86400):
                lot=l['id']
                if lot in (PRIVATE,WALLET):continue
                data={k:l[k] for k in ('id','title','image','price','start','step','bids','status')}
                data.update(end=l['stop'],deposit=HOLD,next=l['price']+l['step'] if l['bids'] else l['opening'],qrReady=self.live)
                demo=scm_exercise.find(self,tx,lot)
                if demo:
                    allowed=scm_exercise.allowed(demo,cid)
                    data.update(practice=True,deposit=demo['deposit'],next=l['price']+l['step'],
                                throughDay=bool(demo['through_day']),readOnly=not allowed,
                                qrReady=bool(allowed and self.live and demo['deposit']))
                    if cid:data['leading']=demo['leader']==cid
                data['topupReady']=bool(getattr(self,'desk',False) and lot!=PILOT and data['qrReady'] and self.variant==VARIANT
                                        and l['status']=='open' and l['start']<=t<l['stop']-15 and verified(tx))
                if l['start']>t:data['status']='upcoming'
                if member:
                    data['held']=bool(tx.one("SELECT lot FROM scma_hold WHERE cid=? AND lot=? AND status='held'",cid,lot))
                    data['leading']=(demo or l)['leader']==cid and l['status']=='open'
                    if l['leader']==cid and l['status']=='won':
                        data.update(winner=True,due=l['due'],paid=bool(l['paid']),paymentReady=self.live and bool(l['variant']))
                    data['intent']=check(tx.one("SELECT * FROM scma_intent WHERE cid=? AND lot=? AND status IN ('created','waiting','review') ORDER BY created DESC LIMIT 1",cid,lot))
                    if not data['intent'] and not data['held'] and lot!=PILOT and l['status']=='open' and getattr(self,'desk',False):
                        data['intent']=check(uncertain(tx,cid,lot))
                if lot==PILOT:
                    if member and not data.get('held') and not data.get('intent'):
                        data['intent']=check(tx.one("SELECT * FROM scma_intent WHERE cid=? AND lot=? AND status='expired'",cid,lot))
                    out['pilot']={k:data[k] for k in ('id','title','start','end','status','deposit','held','intent') if k in data}
                else:
                    if data['deposit']:scm_proxy.decorate(tx,data,cid,l,demo)
                    out['lots'].append(data)
            if getattr(self,'desk',False):
                from scm_desk import decorate
                scm_exercise.attach(self,tx,out,cid)
                if getattr(self,'bid_mode',False):
                    out['saleMode']=True
                    out['paymentHours']=scm_auctions.PAYMENT_HOURS
                    if cid:out['auctionBanned']=scm_nonpayment.blocked(tx,cid)
                    if cid:out['phone']=scm_phone.status(tx,cid,t)
                    if cid:out['outbidMail']=scm_outbid.preference(tx,cid)
                    out.pop('pilot',None)
                    if out.get('wallet'):
                        w=out['wallet']
                        w.pop('topup',None)
                        if not any(w[k] for k in ('held','wait','free','pending')):out['wallet']=None
                    # Old no-sale rehearsals must not advertise deposits.
                    # Only the holder can see the remaining refund timer.
                    out['lots']=[i for i in out['lots'] if not i.get('practice') or i.get('held')]
                    for lot in out['lots']:
                        lot.update(qrReady=False,topupReady=False,readOnly=True)
                        lot.pop('intent',None)
                    for lot in scm_auctions.public(tx,cid,t):
                        if lot.get('winner'):lot.update(scm_winpay.winner(tx,lot['id'],cid))
                        out['lots'].append(lot)
                decorate(tx,out)
                if out.get('saleMode'):
                    import scm_partner
                    scm_partner.decorate(tx,out,cid)
                    for lot in out['lots']:
                        if lot.get('practice'):
                            lot['description']='Phiên cũ đã ngừng nhận giá. SCM sẽ hoàn đủ tiền cọc khi chốt. Bạn có thể yêu cầu rút trong phần Số dư cũ.'
            return out

    def reconcile_list(self):
        with self.tx() as tx:
            now=self.now()
            revisit=now>=getattr(self,'_next_cancel_check',0)
            if revisit:self._next_cancel_check=now+120
            return tx.rows("""SELECT code,oid,amount,created,expires FROM scma_intent
                     WHERE status IN ('created','waiting') OR (status='expired' AND expires>?)
                     OR (status IN ('expired','review') AND kind IN ('deposit','topup') AND oid IS NOT NULL
                         AND expires>? AND lot IN (SELECT id FROM scma_lot WHERE status IN ('open','wallet')))
                     ORDER BY created""",now-DISCOVERY,now-(86400 if revisit else DISCOVERY))

    def validate(self):
        with self.tx() as tx:
            for a in tx.rows('SELECT * FROM scma_member'):
                cid=a['cid']
                sums=tx.one("SELECT COALESCE(sum(df),0) AS free,COALESCE(sum(dh),0) AS held,COALESCE(sum(dw),0) AS wait FROM scma_event WHERE cid=?",cid)
                holds=tx.one("SELECT COUNT(*) AS n FROM scma_hold WHERE cid=? AND status='held'",cid)['n']
                pending=tx.one("SELECT COALESCE(sum(amount),0) AS n FROM scma_withdrawal WHERE cid=? AND status IN ('pending','approved')",cid)['n']
                require(all(a[k]==sums[k] for k in sums) and a['held']==holds*HOLD and a['wait']==pending,'unbalanced')
            net=tx.one("SELECT COALESCE(sum(free+held+wait),0) AS n FROM scma_member")['n']
            inbound=tx.one("SELECT COALESCE(sum(amount),0) AS n FROM scma_intent WHERE status='paid' AND kind IN ('deposit','topup')")['n']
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
            before_upgrade=None
            if not self.path.startswith(('postgresql://','postgres://')):
                from scm_disk import check_existing,backup,isolated_test
                reopened=check_existing(self.path)
                before_upgrade=backup
            candidate=Ledger(self.path,self.provider.gateway,os.getenv('SCM_HOLD_VARIANT',''),enabled(),
                             before_upgrade=before_upgrade)
            candidate.bid_mode=candidate.desk
            candidate.validate()
            if candidate.bid_mode:
                with candidate.tx() as tx:
                    candidate.live=bool(reopened and enabled() and norm(self.provider.gateway)==norm(GATEWAY) and verified(tx) and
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
            self.info.update(bid_mode=candidate.bid_mode,winner_cart='active' if candidate.bid_mode else 'offline')
            if candidate.bid_mode:
                policy=scm_phone.mode()
                self.info.update(mode='no_deposit',new_deposits=False,payment_hours=scm_auctions.PAYMENT_HOURS,
                                 phone_verification={'contact':'contact_only','sms':'eotp','manual':'owner_code'}[policy],
                                 phone_verification_required=policy!='contact',phone_required_for_bids=True,email_required_for_bids=True)
                with candidate.tx() as tx:
                    self.info['legacy_holds']=tx.one("SELECT count(*) n FROM scma_hold WHERE status='held'")['n']
                    self.info['legacy_open_sales']=tx.one("SELECT count(*) n FROM scma_lot WHERE status='open' AND id NOT IN (SELECT lot FROM scma_exercise) AND id NOT IN (?,?)",PILOT,PRIVATE)['n']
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
        if getattr(self.db,'bid_mode',False):
            # Keep withdrawals and settlement for historical balances. Even a
            # cached storefront must never be able to start a new deposit.
            require(op in ('view','withdraw','revoke','offer','offerBatch','winCheckout','winBatch','winReceipt'),'offline')
            if op=='view':return self.db.snapshot(cid)
            if op in ('offer','offerBatch','winCheckout','winBatch','winReceipt'):
                from scm_desk import ready
                require(ready(self),'offline',503)
                if op=='winCheckout':return scm_winpay.prepare(self,cid,data)
                if op=='winBatch':return scm_winpay.prepare_batch(self,cid,data)
                if op=='winReceipt':return scm_winpay.receipt(self,cid,data)
                # Require both for every offer, including private ceiling
                # increases from old clients. No HTTP inside the bid lock.
                contact,sapo_mask=scm_contact.required(self,cid)
                with self.db.tx() as tx:
                    scm_phone.required(tx,cid,sapo_mask)
                    t=self.db.now()
                    self.db.advance(tx,t)
                    if op=='offerBatch':
                        offers=scm_auctions.place_batch(tx,cid,data,self.db.now)
                    else:
                        scm_auctions.place(tx,cid,data,t,require_terms=True)
                if scm_outbid.available():scm_outbid.wake.set()
                result=dict(self.db.snapshot(cid),email=contact)
                if op=='offerBatch':result['offerResults']=offers
                scm_contact.with_sapo_phone(result['phone'],sapo_mask)
                return result
        if op=='directQR':
            from scm_checkout import transaction
            return transaction(self,cid,data.get('code'),data.get('province'),refresh_only=data.get('refreshOnly',False))
        if op=='checkout':
            from scm_public import checkout
            return checkout(self,cid,data.get('code'))
        if op in ('bid','practiceBid','join') and data.get('method')=='qr' and data.get('activate') is True:
            require(type(data.get('lot')) is str and self.db.live,'invalid')
            with self.db.tx() as tx:
                lot=tx.one("SELECT * FROM scma_lot WHERE id=? AND status='open' AND start<=? AND stop>?",
                           data['lot'],self.db.now(),self.db.now()+15)
                require(lot and lot['id'] not in (PILOT,PRIVATE),'closed')
                exercise=scm_exercise.find(self.db,tx,lot['id'])
                if exercise:require(scm_exercise.allowed(exercise,cid),'forbidden',403)
                require((op in ('practiceBid','join') and exercise and exercise['deposit']==HOLD) or
                        (op in ('bid','join') and not exercise),'invalid')
                if op=='join':require(type(data.get('amount')) is int and data['amount']==HOLD,'invalid')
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
        else:
            if op=='topup':
                from scm_desk import ready
                require(ready(self) and self.info.get('qr_checkout')=='ready','offline')
            checked=None
            if op in ('topup','join') and data.get('previous') is not None:
                require(type(data.get('key')) is str,'invalid')
                with self.db.tx() as tx:
                    seen=tx.one("SELECT 1 FROM scma_command WHERE cid=? AND opid=?",cid,data['key'])
                # A committed retry still has to match the full command digest.
                if not seen:checked=scm_topup.previous_order(self,cid,data)
            code=self.db.command(cid,data,checked=checked)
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
            if self.db.bid_mode:
                from scm_ny_campaign import recovery_worker as gift_recovery
                Thread(target=gift_recovery,args=(self,),daemon=True).start()
                from scm_partner import dispatch_worker
                from scm_shipping import preflight
                Thread(target=preflight,args=(self,),daemon=True).start()
                from scm_sapo_ship_sync import worker as sync_worker
                Thread(target=sync_worker,args=(self,),daemon=True).start()
                from scm_stack_ship import worker as ship_worker
                Thread(target=ship_worker,args=(self,),daemon=True).start()
                from scm_housekeeping import worker as clean_media
                Thread(target=clean_media,args=(self,),daemon=True).start()
                Thread(target=scm_winpay.worker,args=(self,),daemon=True).start()
                Thread(target=scm_winpay.catalog_worker,args=(self,),daemon=True).start()
                Thread(target=dispatch_worker,args=(self,),daemon=True).start()
                Thread(target=scm_outbid.worker,args=(self,),daemon=True).start()
                from scm_reminder_mail import worker as reminder_worker
                Thread(target=reminder_worker,args=(self,),daemon=True).start()
                from scm_offer_mail import worker as offer_mail_worker
                Thread(target=offer_mail_worker,args=(self,),daemon=True).start()
                from scm_retail_timeout import worker as retail_worker
                Thread(target=retail_worker,args=(self,),daemon=True).start()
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
