"""Durable email for retail negotiations. No network I/O in an offer write."""
import hashlib
import json
import os
import threading
import time

import scm_identity as auth
import scm_offer_policy as policy
import scm_offer_template as template
import scm_outbid as bids
from scm_evidence import canonical_id
from scm_identity import require

SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_offer_mail_pref(
 cid TEXT PRIMARY KEY, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
 lang TEXT NOT NULL CHECK(lang IN ('vi','en')));
CREATE TABLE IF NOT EXISTS scma_offer_mail(
 offer TEXT NOT NULL, rev INTEGER NOT NULL, kind TEXT NOT NULL, cid TEXT NOT NULL,
 reviewer INTEGER NOT NULL, due INTEGER NOT NULL, next_at INTEGER NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('pending','sending','sent','skipped','failed','unknown')),
 attempts INTEGER NOT NULL DEFAULT 0, payload_tag TEXT,
 PRIMARY KEY(offer,rev,kind,cid),
 FOREIGN KEY(offer,rev) REFERENCES scma_buy_event(offer,rev));
CREATE INDEX IF NOT EXISTS scma_offer_mail_due ON scma_offer_mail(next_at)
 WHERE state IN ('pending','sending');
CREATE INDEX IF NOT EXISTS scma_offer_mail_age ON scma_offer_mail(due);
"""
TTL = 1800
WAKE = threading.Event()
_OWNER = -1
_BUYER = 0


def _settings(tx, cid):
    # Respect an existing opt-out until an offer preference is set. Never
    # mutate bid preferences or re-enable either channel on an offer.
    return (tx.one('SELECT enabled,lang FROM scma_offer_mail_pref WHERE cid=?', cid)
            or tx.one('SELECT enabled,lang FROM scma_mail_pref WHERE cid=?', cid)
            or dict(enabled=1, lang='vi'))


def preference(tx, cid):
    return dict(enabled=bool(_settings(tx, cid)['enabled']), available=bids.available())


def language(tx, cid, lang):
    tx.do("""INSERT INTO scma_offer_mail_pref VALUES(?,?,?)
             ON CONFLICT(cid) DO UPDATE SET lang=excluded.lang WHERE lang<>excluded.lang""",
          cid, _settings(tx, cid)['enabled'], lang)


def save(db, cid, data):
    require(set(data)=={'op','proof','enabled','lang'} and type(data['enabled']) is bool
            and data['lang'] in ('vi','en'), 'invalid', 400)
    with db.tx() as tx:
        tx.do("""INSERT INTO scma_offer_mail_pref VALUES(?,?,?) ON CONFLICT(cid)
                 DO UPDATE SET enabled=excluded.enabled,lang=excluded.lang""",
              cid, int(data['enabled']), data['lang'])
        if not data['enabled']:
            tx.do("""UPDATE scma_offer_mail SET state='skipped'
                     WHERE cid=? AND state IN ('pending','sending')""", cid)
        return dict(now=db.now(), offerMail=preference(tx, cid))


def _manager(cid):
    secret = os.getenv('SAPO_API_SECRET', '')
    return bool(len(secret)>=16 and canonical_id(cid) and auth.is_manager(secret, cid))


def _owner(tx):
    # The configured owner reference is not an address. Only use IDs from
    # actual shop activity and require an exact current manager match.
    # Stream newest operations first. The normal case needs one row.
    seen = set()
    for query in ("SELECT cid FROM scma_staff_log ORDER BY rowid DESC",
                  "SELECT actor AS cid FROM scma_buy_reviewer ORDER BY rev DESC",
                  "SELECT actor AS cid FROM scma_buy_preference WHERE scope IN ('shop','product')",
                  """SELECT e.actor AS cid FROM scma_buy_event e JOIN scma_buy_offer o ON o.id=e.offer
                     WHERE e.actor<>o.cid AND e.action IN ('accept','decline','counter','attach')"""):
        for row in tx.do(query):
            cid = row['cid']
            if cid not in seen and _manager(cid):
                return cid
            seen.add(cid)


def _grant(tx, oid, cid):
    import scm_offers
    if (policy.may_review(tx, cid) and
            tx.one('SELECT 1 FROM scma_buy_offer o WHERE o.id=? AND '+scm_offers._REVIEW_SCOPE,
                   oid, cid, cid)):
        return policy.review_settings(tx, cid)['reviewVersion']


def _messages(row, actor, action):
    """Map the committed actor, not the side that made the last price."""
    mine = actor == row['cid']
    if action == 'create':
        yield 'created', 'buyer'
        yield 'incoming', 'shop'
    elif action in ('counter','decline'):
        yield ('buyer_'+action, 'shop') if mine else ('shop_'+action, 'buyer')
    elif action == 'accept':
        yield ('accepted' if mine else 'shop_accept'), 'buyer'
        if mine:
            yield 'buyer_accept', 'shop'
        elif row['issue'] == 'manual':
            yield 'manual', 'owner'
    elif action == 'issue_manual':
        yield 'manual', 'owner'
    elif action == 'attach':
        yield 'ready', 'buyer'
    elif action == 'issue_review':
        yield 'review', 'buyer'


def enqueue(tx, row, actor, action):
    """Insert alongside scma_buy_event. No replay of old negotiation history."""
    if not bids._config():
        return
    oid, rev, buyer = row['id'], row['rev'], row['cid']

    def queue(kind, cid, reviewer, due):
        if cid and _settings(tx, cid)['enabled']:
            tx.do("""INSERT INTO scma_offer_mail(offer,rev,kind,cid,reviewer,due,next_at,state)
                     VALUES(?,?,?,?,?,?,?,'pending') ON CONFLICT DO NOTHING""",
                  oid, rev, kind, cid, reviewer, due, due)

    for kind, audience in _messages(row, actor, action):
        if audience == 'buyer':
            queue(kind, buyer, _BUYER, row['updated'])
            continue
        owner = _owner(tx)
        if owner != buyer:
            queue(kind, owner, _OWNER, row['updated'])
        if audience == 'shop':
            partner = tx.one('SELECT cid FROM scma_partner_product WHERE pid=?', row['product'])
            if partner and partner['cid'] not in (buyer, owner):
                grant = _grant(tx, oid, partner['cid'])
                if grant:
                    queue(kind, partner['cid'], grant, row['updated'])

    # Expiry is lazy in the offers API. A deadline job works whether or not
    # someone visits the account, and never changes the negotiation itself.
    if row['state'] in ('pending','counter','accepted'):
        tx.do("""UPDATE scma_offer_mail SET state='skipped' WHERE offer=? AND rev<?
                 AND kind IN ('lapsed','expired') AND state='pending'""", oid, rev)
        # Give the retail poll time to reconcile an on-time payment.
        accepted = row['state']=='accepted'
        queue('lapsed' if accepted else 'expired', buyer, _BUYER,
              row['expires'] + (120 if accepted else 0))
    WAKE.set()


def _eligible(tx, job, now):
    if not 0 <= now-job['due'] < TTL:
        return
    cid, kind, grant = job['cid'], job['kind'], job['reviewer']
    settings = _settings(tx, cid)
    if not settings['enabled']:
        return
    row = tx.one("""SELECT o.cid,o.rev,o.state,o.issue,o.expires,o.title,o.option,o.image,
                       o.listed,o.price,e.action,e.actor,p.price AS previous
                  FROM scma_buy_offer o JOIN scma_buy_event e ON e.offer=o.id AND e.rev=?
                  LEFT JOIN scma_buy_event p ON p.offer=e.offer AND p.rev=e.rev-1
                  WHERE o.id=? AND e.price=o.price""", job['rev'], job['offer'])
    if not row:
        return
    if kind in ('expired','lapsed'):
        live = ('accepted',) if kind=='lapsed' else ('pending','counter')
        if (grant!=_BUYER or row['expires']>now or
                not (row['rev']==job['rev'] and row['state'] in live or
                     row['rev']==job['rev']+1 and row['state']=='expired')):
            return
    else:
        if row['state'] not in ('declined','review') and row['expires']<=now:
            return
        if row['rev'] != job['rev']:
            # Automatic issuance is silent. A manual attachment already has
            # its own buyer email, so suppress the earlier buyer notice.
            if (row['action']!='accept' or row['state']!='accepted'
                    or row['rev']!=job['rev']+1):
                return
            current = tx.one('SELECT action FROM scma_buy_event WHERE offer=? AND rev=?',
                             job['offer'], row['rev'])
            if not current or current['action'] not in ('issue_ready','attach','issue_manual'):
                return
            if current['action']=='attach' and kind!='buyer_accept':
                return
            if current['action']=='issue_manual' and grant==_OWNER:
                return
        audience = dict(_messages(row, row['actor'], row['action'])).get(kind)
        if (not audience or (audience=='buyer')!=(grant==_BUYER)
                or audience=='owner' and grant!=_OWNER):
            return
    if grant==_BUYER:
        if cid!=row['cid']:
            return
    elif cid==row['cid'] or not (_manager(cid) if grant==_OWNER else
                                 _grant(tx, job['offer'], cid)==grant):
        return
    return dict(kind=kind, lang=settings['lang'], manual=grant<=0 and row['issue']=='manual',
                **{key:row[key] for key in ('title','option','image','listed','price','previous','expires')})


def _claim(db):
    with db.tx() as tx:
        now = db.now()
        job = tx.one("""SELECT rowid AS id,* FROM scma_offer_mail
                        WHERE state IN ('pending','sending') AND next_at<=?
                        ORDER BY next_at,rowid LIMIT 1""", now)
        if not job:
            return None
        if job['attempts']>=bids.MAX_ATTEMPTS or not _eligible(tx, job, now):
            state = 'failed' if job['attempts']>=bids.MAX_ATTEMPTS else 'skipped'
            tx.do('UPDATE scma_offer_mail SET state=? WHERE rowid=?', state, job['id'])
            return {}
        job['attempts'] += 1
        tx.do("""UPDATE scma_offer_mail SET state='sending',attempts=?,next_at=? WHERE rowid=?""",
              job['attempts'], now+bids.LEASE, job['id'])
        return job


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _deliver(engine, db, job, config):
    mode, sender, secret = config
    try:
        to = bids._recipient(engine, job['cid'])
    except Exception:
        return 'retry'
    if not to or '*' in to or engine.db is not db or not _ready(engine):
        return 'skipped'
    # Revalidate the exact grant, recipient, latest price and opt-in after
    # the remote lookup, then commit a payload fingerprint before sending.
    with db.tx() as tx:
        now = db.now()
        row = _eligible(tx, job, now)
        if not row or config!=bids._config():
            return 'skipped'
        mail = template.render(row)
        tag = _hash([mode, sender, to, mail])
        if job['payload_tag'] and job['payload_tag']!=tag:
            return 'skipped'
        lease = TTL+1 if mode=='gmail' else bids.LEASE
        if not tx.do("""UPDATE scma_offer_mail SET payload_tag=?,next_at=? WHERE rowid=?
                     AND state='sending' AND attempts=? AND next_at>?""",
                     tag, now+lease, job['id'], job['attempts'], now).rowcount:
            return 'skipped'
    key = 'scm-offer-'+_hash([job[k] for k in ('offer','rev','kind','cid')])
    send = bids._resend if mode=='resend' else bids._gmail
    return send(sender, secret, to, mail, key)


def _ready(engine):
    import scm_desk
    return (scm_desk.ready(engine) and bids.available() and
            engine.info.get('outbid_mail') not in (None,'not_configured','checking_sender','sender_pending'))


def process(engine):
    db, config = engine.db, bids._config()
    if not config or not _ready(engine):
        return None
    job = _claim(db)
    if job is None:
        return None
    if not job:
        return 'skipped'
    try:
        status = _deliver(engine, db, job, config)
    except Exception:
        status = 'unknown'
    delay = 0
    if status=='retry':
        if job['attempts']>=bids.MAX_ATTEMPTS:
            status = 'failed'
        else:
            status, delay = 'pending', (5, 30, 120)[job['attempts']-1]
    with db.tx() as tx:
        tx.do("""UPDATE scma_offer_mail SET state=?,next_at=? WHERE rowid=?
                 AND state='sending' AND attempts=?""", status, db.now()+delay,
              job['id'], job['attempts'])
    return status


def worker(engine):
    """Keep slow Sapo lookups off both the bid sender and the checkout path."""
    if not bids._config():
        engine.info['offer_mail'] = 'not_configured'
        return
    cleanup = 0
    engine.info['offer_mail'] = 'waiting'
    while engine.db:
        try:
            if not _ready(engine):
                time.sleep(4)
                continue
            db = engine.db
            if db.now()>=cleanup:
                with db.tx() as tx:
                    tx.do('DELETE FROM scma_offer_mail WHERE due<?', db.now()-7*86400)
                    owner = bool(_owner(tx))
                cleanup = db.now()+86400
                engine.info['offer_mail'] = 'ready' if owner else 'owner_unresolved'
                print('SCM OFFER MAIL', engine.info['offer_mail'], flush=True)
            result = process(engine)
            if result is None:
                WAKE.wait(10)
                WAKE.clear()
            elif result!='skipped':
                engine.info['offer_mail'] = 'ready' if result=='sent' else result
                time.sleep(0.8)
        except Exception:
            engine.info['offer_mail'] = 'retry'
            time.sleep(5)
