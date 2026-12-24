"""Transactional leadership-change alerts. Never send or look up a customer in a bid transaction."""
import hashlib
import json
import os
import re
import threading
import time

import httpx

import scm_contact
import scm_nonpayment
from scm_evidence import canonical_id
from scm_identity import HOST, require


SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_mail_pref(
    cid TEXT PRIMARY KEY,
    enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
    lang TEXT NOT NULL DEFAULT 'vi' CHECK(lang IN ('vi','en'))
);
CREATE TABLE IF NOT EXISTS scma_outbid(
    lot TEXT NOT NULL,
    n INTEGER NOT NULL,
    cid TEXT NOT NULL,
    at INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('pending','sending','sent','skipped','failed','unknown')),
    next_at INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, payload_tag TEXT,
    PRIMARY KEY(lot,n),
    FOREIGN KEY(lot,n) REFERENCES scma_sale_bid(lot,n)
);
CREATE INDEX IF NOT EXISTS scma_outbid_ready ON scma_outbid(state,next_at);
CREATE INDEX IF NOT EXISTS scma_outbid_member ON scma_outbid(cid,lot,state);
CREATE INDEX IF NOT EXISTS scma_outbid_age ON scma_outbid(at);
CREATE TABLE IF NOT EXISTS scma_sender_check(
    channel TEXT PRIMARY KEY, config_tag TEXT NOT NULL, accepted INTEGER NOT NULL
);
"""
TTL = 300
LEASE = 45
MAX_ATTEMPTS = 4
wake = threading.Event()
_sender_pending = False


def available():
    return not _sender_pending and bool(_config())


def preference(tx,cid):
    row=tx.one('SELECT enabled FROM scma_mail_pref WHERE cid=?',cid)
    return dict(enabled=not row or bool(row['enabled']),available=available())


def save(db,cid,data):
    require(canonical_id(cid)==cid and cid,'session',401)
    require(set(data) <= {'op','proof','enabled','lang'} and type(data.get('enabled')) is bool
            and data.get('lang') in ('vi','en'),'invalid',400)
    with db.tx() as tx:
        tx.do("""INSERT INTO scma_mail_pref(cid,enabled,lang) VALUES(?,?,?)
                 ON CONFLICT(cid) DO UPDATE SET enabled=excluded.enabled,lang=excluded.lang""",
              cid,int(data['enabled']),data['lang'])
        if not data['enabled']:
            tx.do("UPDATE scma_outbid SET state='skipped' WHERE cid=? AND state IN ('pending','sending')",cid)
        return dict(verified=True,outbidMail=preference(tx,cid))


def language(tx,cid,lang):
    # A bid can select a language but must never re-enable mail.
    if lang in ('vi','en'):
        tx.do("""INSERT INTO scma_mail_pref(cid,lang) VALUES(?,?)
                 ON CONFLICT(cid) DO UPDATE SET lang=excluded.lang WHERE lang<>excluded.lang""",cid,lang)


def changed(tx,lot,leader,now):
    """Called after a successful public price write, before releasing its savepoint."""
    old=lot['leader']
    if old==leader or not available():
        return
    # Never mail a person who has already regained the lead, even if outbid again.
    tx.do("""UPDATE scma_outbid SET state='skipped'
             WHERE lot=? AND cid=? AND state IN ('pending','sending')""",lot['lot'],leader)
    if not old or not preference(tx,old)['enabled']:
        return
    tx.do("""INSERT INTO scma_outbid(lot,n,cid,at,state,next_at)
             VALUES(?,?,?,?,'pending',?) ON CONFLICT(lot,n) DO NOTHING""",
          lot['lot'],lot['bids']+1,old,now,now)


def _eligible(tx,job,now):
    if not 0<=now-job['at']<TTL:
        return
    return _active_transition(tx,job,now)


def _active_transition(tx,job,now):
    import scm_desk
    # Validate the transition against the public history, not a client-supplied recipient.
    row=tx.one("""SELECT s.lot,s.price,s.stop,i.title,h.id AS share_id,
                    COALESCE(p.lang,'vi') AS lang
                  FROM scma_sale s JOIN scma_item i ON i.id=s.lot
                  JOIN scma_share h ON h.lot=s.lot
                  JOIN scma_sale_bid prior ON prior.lot=s.lot AND prior.n=?
                  JOIN scma_sale_bid current ON current.lot=s.lot AND current.n=?
                  LEFT JOIN scma_mail_pref p ON p.cid=prior.cid
                  WHERE s.lot=? AND prior.cid=? AND prior.cid<>current.cid
                    AND current.at=? AND s.leader<>prior.cid AND COALESCE(p.enabled,1)=1
                    AND i.phase='listed' AND s.status='open' AND s.start<=? AND s.stop>?""",
               job['n']-1,job['n'],job['lot'],job['cid'],job['at'],now,now)
    if (not row or not 0<row['share_id']<scm_desk.SHARE_LIMIT-scm_desk.SHARE_OFFSET
            or scm_nonpayment.blocked(tx,job['cid']) or scm_nonpayment.conflict(tx,job['lot'])):
        return
    return row


def _claim(db):
    with db.tx() as tx:
        now=db.now()
        job=tx.one("""SELECT q.* FROM scma_outbid q JOIN scma_sale s ON s.lot=q.lot
                      WHERE q.state IN ('pending','sending') AND q.next_at<=?
                      ORDER BY s.stop,q.at,q.n LIMIT 1""",now)
        if not job:return None
        if job['attempts']>=MAX_ATTEMPTS or not _eligible(tx,job,now):
            tx.do("UPDATE scma_outbid SET state=? WHERE lot=? AND n=?",
                  'failed' if job['attempts']>=MAX_ATTEMPTS else 'skipped',job['lot'],job['n'])
            return {}
        job['attempts']+=1
        tx.do("""UPDATE scma_outbid SET state='sending',attempts=?,next_at=?
                 WHERE lot=? AND n=?""",job['attempts'],now+LEASE,job['lot'],job['n'])
        return job


def _recipient(engine,cid):
    # Do not use masked addresses, a request payload or the new leader's contact.
    if not cid or canonical_id(cid)!=cid:
        return None
    api=engine.provider
    path='customers/'+cid+'.json'
    with api.client() as c:
        try:
            obj=api.read(c,path,fields='id,email,verified_email')['customer']
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (400,422):raise
            obj=api.read(c,path)['customer']
        if type(obj) is not dict or canonical_id(obj.get('id'))!=cid:
            return None
        # Sapo versions differ on whether they expose the verification flag.
        # Never substitute a free-form contact from the auction form. SMS
        # verification cannot establish ownership of that email address.
        if 'verified_email' in obj and str(obj['verified_email']).strip().lower() not in ('true','1'):
            return None
        return scm_contact.normalized(obj.get('email'))


def _render(row):
    import scm_auctions,scm_desk,scm_outbid_template
    code=str(scm_desk.SHARE_OFFSET+row['share_id'])
    root=HOST+'/dau-gia?'
    suffix='&lang=en' if row['lang']=='en' else ''
    price=row['price']
    return scm_outbid_template.render(title=row['title'],price=price,
        minimum=price+scm_auctions.increment(price),stop=row['stop'],url=root+'page='+code+suffix,
        image=scm_desk.SERVICE+'/share/'+code+'.jpg',
        preferences=root+'thong-bao=1'+suffix,lang=row['lang'])


def _finish(db,job,state):
    with db.tx() as tx:
        now=db.now()
        delay=0
        if state=='retry':
            if job['attempts']>=MAX_ATTEMPTS:
                state='failed'
            else:
                delay=(4,15,45)[job['attempts']-1]
                state='pending'
        tx.do("""UPDATE scma_outbid SET state=?,next_at=?
                 WHERE lot=? AND n=? AND state='sending' AND attempts=?""",
              state,now+delay,job['lot'],job['n'],job['attempts'])
        return state


def _config():
    """Only explicit, service-specific credentials opt this deployment into delivery."""
    key=os.getenv('SCM_OUTBID_RESEND_KEY','').strip()
    user=scm_contact.normalized(os.getenv('SCM_OUTBID_GMAIL_USER',''))
    password=os.getenv('SCM_OUTBID_GMAIL_APP_PASSWORD','').replace(' ','')
    if key and password:
        return None
    if re.fullmatch(r're_[0-9a-zA-Z_-]{16,160}',key):
        return 'resend','dau-gia@scmhobbystore.com',key
    if user and user.endswith('@gmail.com') and re.fullmatch('[a-zA-Z0-9]{16}',password):
        return 'gmail',user,password
    return None


def _resend(sender,key,to,mail,event):
    try:
        with httpx.Client(follow_redirects=False,trust_env=False,timeout=8) as client:
            response=client.post('https://api.resend.com/emails',
                     headers={'Authorization':'Bearer '+key,'Idempotency-Key':event},
                     json={'from':f'SCM Hobby Store <{sender}>','to':[to],**mail})
        if response.status_code in (200,201):
            return 'sent' if response.json().get('id') else 'retry'
        if response.status_code in (408,409,429) or response.status_code>=500:return 'retry'
        return 'failed'
    except (httpx.HTTPError,ValueError,AttributeError):
        return 'retry'


def _check_sender(db,config):
    """Test each new Resend configuration once, using only the official simulator."""
    mode,sender,key=config
    if mode!='resend':
        return 'n/a'
    tag=hashlib.sha256((sender+'\x00'+key).encode()).hexdigest()
    with db.tx() as tx:
        if tx.one("SELECT 1 AS ok FROM scma_sender_check WHERE channel='resend' AND config_tag=?",tag):
            return 'accepted'
    event='scm-sender-check-'+hashlib.sha256(('probe-'+tag).encode()).hexdigest()
    mail={'subject':'SCM Hobby Store · Kiểm tra địa chỉ gửi',
          'text':'SCM Hobby Store · Kết nối thông báo đấu giá qua Resend. Đây là thư thử nghiệm.'}
    result=_resend(sender,key,'delivered@resend.dev',mail,event)
    if result!='sent':
        return result
    with db.tx() as tx:
        tx.do("""INSERT OR REPLACE INTO scma_sender_check(channel,config_tag,accepted)
                 VALUES('resend',?,?)""",tag,db.now())
    return 'accepted'


def _gmail(sender,password,to,mail,event):
    import smtplib
    import ssl
    from email.message import EmailMessage
    from email.utils import formatdate
    message=EmailMessage()
    message['Subject']=mail['subject']
    message['From']=f'SCM Hobby Store <{sender}>'
    message['To']=to
    message['Date']=formatdate(localtime=False,usegmt=True)
    message['Message-ID']=f'<{event}@scmhobbystore.com>'
    message.set_content(mail['text'])
    message.add_alternative(mail['html'],subtype='html')
    server=None
    submitting=False
    try:
        server=smtplib.SMTP_SSL('smtp.gmail.com',465,timeout=8,context=ssl.create_default_context())
        server.login(sender,password)
        submitting=True
        refused=server.send_message(message,from_addr=sender,to_addrs=[to])
        return 'failed' if refused else 'sent'
    except smtplib.SMTPRecipientsRefused as exc:
        return 'retry' if 400<=exc.recipients.get(to,(500,))[0]<500 else 'failed'
    except smtplib.SMTPResponseException as exc:
        return 'retry' if 400<=exc.smtp_code<500 else 'failed'
    except OSError:
        # A lost SMTP acknowledgement cannot distinguish a delivery from a failure.
        return 'unknown' if submitting else 'retry'
    finally:
        if server:
            try:server.quit()
            except Exception:server.close()


def _deliver(engine,job,config):
    mode,sender,secret=config
    db=engine.db
    try:
        to=_recipient(engine,job['cid'])
    except Exception:
        return 'retry'
    if not to:return 'skipped'
    if not db or engine.db is not db:return 'skipped'
    with db.tx() as tx:
        row=_eligible(tx,job,db.now())
    if not row:return 'skipped'
    mail=_render(row)
    # Persist no customer address or email body. Retries may only re-submit the
    # exact message. A changed price, language or recipient invalidates the retry.
    tag=hashlib.sha256(json.dumps([mode,sender,to,mail],sort_keys=True).encode()).hexdigest()
    event='scm-outbid-'+hashlib.sha256(f"{job['lot']}/{job['n']}".encode()).hexdigest()
    with db.tx() as tx:
        now=db.now()
        if _eligible(tx,job,now)!=row or not available():return 'skipped'
        if job['payload_tag'] and job['payload_tag']!=tag:return 'skipped'
        # Keep the SMTP crash window at-most-once. Only an explicit rejection
        # can put an SMTP submission back into the queue.
        lease=now+(TTL+1 if mode=='gmail' else LEASE)
        ok=tx.do("""UPDATE scma_outbid SET payload_tag=?,next_at=?
                     WHERE lot=? AND n=? AND state='sending' AND attempts=? AND next_at>?""",
                 tag,lease,job['lot'],job['n'],job['attempts'],now)
        if ok.rowcount!=1:return 'skipped'
    send=_resend if mode=='resend' else _gmail
    return send(sender,secret,to,mail,event)


def process(engine):
    db=engine.db
    config=_config()
    if not db or not config:return None
    job=_claim(db)
    if job is None:return None
    if not job:return 'skipped'
    try:
        status=_deliver(engine,job,config)
    except Exception:
        status='unknown'
    return _finish(db,job,status)


def worker(engine):
    """Single background sender on the persistent auction disk. No bidder data in logs."""
    global _sender_pending
    import scm_desk
    config=_config()
    if not config:
        engine.info['outbid_mail']='not_configured'
        return
    if config[0]=='resend':
        _sender_pending=True
        engine.info['outbid_mail']='checking_sender'
        while engine.db:
            try:
                result=_check_sender(engine.db,config)
            except Exception:
                result='retry'
            engine.info['outbid_sender']=result
            if result=='accepted':
                _sender_pending=False
                break
            engine.info['outbid_mail']='sender_pending'
            time.sleep(60 if result=='retry' else 600)
        if not engine.db:return
    engine.info['outbid_mail']='ready'
    cleanup=0
    rollout=config[0]=='resend' and engine.db and 1798102800<=engine.db.now()<1798106400
    while engine.db:
        try:
            if not scm_desk.ready(engine):
                time.sleep(3)
                continue
            db=engine.db
            if rollout:
                # Bounded historical rollout, independent of the live sender.
                rollout=False
                import scm_slab78
                threading.Thread(target=scm_slab78.run,args=(engine,),daemon=True).start()
            if db.now()>=cleanup:
                with db.tx() as tx:
                    tx.do('DELETE FROM scma_outbid WHERE at<?',db.now()-7*86400)
                cleanup=db.now()+86400
            result=process(engine)
            if result is None:
                wake.wait(4)
                wake.clear()
            elif result!='skipped':
                engine.info['outbid_mail']='ready' if result=='sent' else result
                time.sleep(0.55)
        except Exception:
            engine.info['outbid_mail']='retry'
            time.sleep(5)
