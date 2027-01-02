"""One email per explicitly watched auction. Only an authenticated follow opts in."""
import hashlib
import json
import time

import scm_outbid as mail
from scm_identity import HOST

WINDOW = 600
# Match only the two encodings created by the signed collector endpoint.
# Older rows ('{}'), saved searches and hearts never imply consent to email.
OPTIONS = {lang: json.dumps(dict(email=True, lang=lang), separators=(',', ':'))
           for lang in ('vi', 'en')}
SCHEMA = """
CREATE INDEX IF NOT EXISTS scma_watch_email ON scma_follow(ref,cid)
 WHERE kind='sale' AND criteria<>'{}';
CREATE TABLE IF NOT EXISTS scma_watch_delivery(
 cid TEXT NOT NULL, lot TEXT NOT NULL, at INTEGER NOT NULL, next_at INTEGER NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('pending','sending','sent','skipped','failed','unknown')),
 attempts INTEGER NOT NULL, payload_tag TEXT, PRIMARY KEY(cid,lot)
) WITHOUT ROWID;
"""


def ready(engine):
    import scm_desk
    return (scm_desk.ready(engine) and engine.db.bid_mode and mail.available()
            and engine.info.get('outbid_mail') not in
            (None,'not_configured','checking_sender','sender_pending'))


def allowed(tx,cid):
    import scm_nonpayment
    return mail.preference(tx,cid)['enabled'] and not scm_nonpayment.blocked(tx,cid)


def recipient(engine,cid):
    address=mail._recipient(engine,cid)
    return address if address and '*' not in address else None


def _claim(db):
    import scm_desk
    with db.tx() as tx:
        now=db.now()
        # Follow the live deadline, including extensions. No timer is tied to a browser tab.
        job=tx.one("""SELECT f.cid,f.ref,f.criteria,s.lot,s.stop,COALESCE(q.attempts,0) AS attempts,q.payload_tag
            FROM scma_follow f JOIN scma_share h ON h.id=CAST(f.ref AS INTEGER)-?
            JOIN scma_sale s ON s.lot=h.lot JOIN scma_item i ON i.id=h.lot
            LEFT JOIN scma_watch_delivery q ON q.cid=f.cid AND q.lot=s.lot
            WHERE f.kind='sale' AND f.criteria<>'{}' AND f.criteria IN (?,?)
              AND i.phase='listed' AND s.status='open' AND s.start<=? AND s.stop>? AND s.stop<=?
              AND (q.cid IS NULL OR (q.state IN ('pending','sending') AND q.next_at<=?))
            ORDER BY s.stop,f.created,f.cid LIMIT 1""",
            scm_desk.SHARE_OFFSET,*OPTIONS.values(),now,now,now+WINDOW,now)
        if not job:return None
        job['attempts']+=1
        state='failed' if job['attempts']>mail.MAX_ATTEMPTS else 'sending'
        tx.do("""INSERT INTO scma_watch_delivery(cid,lot,at,next_at,state,attempts)
                 VALUES(?,?,?,?,?,?) ON CONFLICT(cid,lot) DO UPDATE SET
                 next_at=excluded.next_at,state=excluded.state,attempts=excluded.attempts""",
              job['cid'],job['lot'],now,now+mail.LEASE,state,job['attempts'])
        return job if state=='sending' else {}


def _eligible(tx,job,now):
    import scm_collector
    follow=tx.one("""SELECT 1 FROM scma_follow WHERE cid=? AND kind='sale' AND ref=? AND criteria=?""",
                  job['cid'],job['ref'],job['criteria'])
    if not follow or not allowed(tx,job['cid']):return
    row=scm_collector.auction(tx,job['ref'],now)
    if row and row['lot']==job['lot'] and row['stop']-now<=WINDOW:return row


def _render(row,job):
    import scm_desk,scm_outbid_template
    lang=json.loads(job['criteria'])['lang']
    ref=job['ref']
    suffix='&lang=en' if lang=='en' else ''
    return scm_outbid_template.render(title=row['title'],price=row['price'],stop=row['stop'],
        url=HOST+'/dau-gia?page='+ref+suffix,image=scm_desk.SERVICE+'/share/'+ref+'.jpg',
        preferences=HOST+'/account'+('?lang=en' if lang=='en' else '')+'#scm-saved',
        lang=lang,minimum=None,reminder=True)


def _deliver(engine,db,job,config):
    mode,sender,secret=config
    with db.tx() as tx:
        if not _eligible(tx,job,db.now()):return 'skipped'
    try:
        to=recipient(engine,job['cid'])
    except Exception:
        return 'retry'
    if not to or engine.db is not db or not ready(engine) or mail._config()!=config:return 'skipped'
    # Consent, account preference, stop and lease may change during the Sapo lookup.
    with db.tx() as tx:
        now=db.now()
        row=_eligible(tx,job,now)
        if not row:
            if now<job['stop'] and tx.one("SELECT 1 FROM scma_sale WHERE lot=? AND status='open' AND stop>?",
                                         job['lot'],now+WINDOW):
                return 'retry'
            return 'skipped'
        body=_render(row,job)
        tag=hashlib.sha256(json.dumps([mode,sender,to,body],sort_keys=True).encode()).hexdigest()
        if job['payload_tag'] and job['payload_tag']!=tag:return 'skipped'
        # A lost SMTP acknowledgement cannot safely be retried, even after a restart.
        lease=row['stop']+86400 if mode=='gmail' else now+mail.LEASE
        if tx.do("""UPDATE scma_watch_delivery SET next_at=?,payload_tag=?
                    WHERE cid=? AND lot=? AND attempts=? AND state='sending' AND next_at>?""",
                 lease,tag,job['cid'],job['lot'],job['attempts'],now).rowcount!=1:return 'skipped'
    key='scm-watch-'+hashlib.sha256((job['cid']+':'+job['lot']).encode()).hexdigest()
    send=mail._resend if mode=='resend' else mail._gmail
    return send(sender,secret,to,body,key)


def process(engine):
    if not ready(engine):return None
    db=engine.db
    config=mail._config()
    if not config:return None
    job=_claim(db)
    if job is None:return None
    if not job:return 'failed'
    try:
        state=_deliver(engine,db,job,config)
    except Exception:
        state='unknown'
    delay=0
    if state=='retry':
        if job['attempts']>=mail.MAX_ATTEMPTS:state='failed'
        else:state,delay='pending',(5,15,45)[job['attempts']-1]
    with db.tx() as tx:
        tx.do("""UPDATE scma_watch_delivery SET state=?,next_at=?
                WHERE cid=? AND lot=? AND attempts=? AND state='sending'""",
              state,db.now()+delay,job['cid'],job['lot'],job['attempts'])
    return state


def worker(engine):
    # Keep slow Sapo lookups off the bid, existing outbid alert and checkout paths.
    if not mail._config():
        engine.info['reminder_mail']='not_configured'
        return
    cleanup=0
    while engine.db:
        try:
            if not ready(engine):
                engine.info['reminder_mail']='waiting'
                time.sleep(4)
                continue
            db=engine.db
            if db.now()>=cleanup:
                with db.tx() as tx:
                    tx.do("""DELETE FROM scma_watch_delivery WHERE at<? AND NOT EXISTS
                             (SELECT 1 FROM scma_sale s WHERE s.lot=scma_watch_delivery.lot AND s.status='open')""",
                          db.now()-7*86400)
                cleanup=db.now()+86400
            result=process(engine)
            engine.info['reminder_mail']='ready' if result in (None,'sent','skipped') else result
            time.sleep(5 if result is None else 0.8)
        except Exception:
            engine.info['reminder_mail']='retry'
            time.sleep(5)
