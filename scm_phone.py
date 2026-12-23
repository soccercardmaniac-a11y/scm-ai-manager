"""Phone proof bound to an authenticated Sapo customer, separate from delivery details.

The owner can issue a one-time code for a customer-initiated request. The
customer must return it from that same signed account. Never expose a code
to a member endpoint, log it, or store it in plaintext in the ledger.
"""
import hmac
import os
import re
import secrets
import scm_sms

from scm_identity import Stop, require

REQUEST_LIFE = 24*3600
LIFE = 300
ATTEMPTS = 5
SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_phone(
 cid TEXT PRIMARY KEY, phone TEXT UNIQUE NOT NULL, verified_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS scma_bid_phone(
 cid TEXT PRIMARY KEY, phone TEXT NOT NULL, created BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS scma_phone_request(
 cid TEXT PRIMARY KEY, id TEXT NOT NULL UNIQUE, phone TEXT NOT NULL,
 created INTEGER NOT NULL, expires INTEGER NOT NULL, issued INTEGER,
 digest TEXT, attempts INTEGER NOT NULL DEFAULT 0,
 CHECK((issued IS NULL)=(digest IS NULL)), CHECK(attempts BETWEEN 0 AND 5));
CREATE INDEX IF NOT EXISTS scma_phone_expires ON scma_phone_request(expires);
CREATE TABLE IF NOT EXISTS scma_phone_limit(
 id TEXT PRIMARY KEY, cid TEXT NOT NULL, target TEXT NOT NULL, at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS scma_phone_window ON scma_phone_limit(at);
"""

def normalize(number):
    require(type(number) is str and 0<len(number)<=30,'phone_invalid',400)
    local=re.sub(r'[ .()\-]','',number)
    local=re.sub(r'^\+84','0',local)
    require(re.fullmatch(r'0[35789][0-9]{8}',local),'phone_invalid',400)
    return local

def masked(phone):
    return phone[:2]+'••• ••'+phone[-3:]

def mode():
    # Loading provider keys alone must not change enrollment requirements.
    if os.getenv('SCM_BID_PHONE_VERIFY')!='1':return 'contact'
    return 'sms' if scm_sms.ready() else 'manual'

def valid(number):
    try:return normalize(number)
    except Stop:return None

def contact(tx,cid):
    row=tx.one('SELECT phone FROM scma_bid_phone WHERE cid=?',cid)
    return valid(row['phone']) if row else None

def tag(secret,*parts):
    return hmac.digest(secret.encode(),('scm-phone-v1:'+':'.join(parts)).encode(),'sha256').hex()

def clean(tx,now):
    tx.do('DELETE FROM scma_phone_request WHERE expires<=?',now)
    tx.do('DELETE FROM scma_phone_limit WHERE at<=?',now-86400)

def status(tx,cid,now):
    saved=tx.one('SELECT phone FROM scma_phone WHERE cid=?',cid)
    policy=mode()
    if policy=='contact':
        value=saved['phone'] if saved else contact(tx,cid)
        return dict(required=True,mode=policy,present=bool(value),verified=bool(saved),
                    source='verified' if saved else 'auction' if value else 'missing',
                    masked=masked(value) if value else '',pending=None)
    if policy=='sms':
        p=tx.one('SELECT id,phone,expires,remote AS issued FROM scma_otp WHERE subject=? AND expires>?',cid,now)
    else:
        p=tx.one('SELECT * FROM scma_phone_request WHERE cid=? AND expires>?',cid,now)
    return dict(required=True,mode=policy,verified=bool(saved),masked=masked(saved['phone']) if saved else '',
                pending=dict(id=p['id'],masked=masked(p['phone']),expires=p['expires'],
                             stage='sent' if p['issued'] else 'queued') if p and not saved else None)

def required(tx,cid,sapo_mask=''):
    if mode()=='contact' and (sapo_mask or contact(tx,cid)):return
    require(tx.one('SELECT 1 FROM scma_phone WHERE cid=?',cid),'phone_required',403)

def request(tx,secret,cid,phone,t):
    clean(tx,t)
    require(not tx.one('SELECT 1 FROM scma_phone WHERE cid=?',cid),'changed')
    previous=tx.one('SELECT * FROM scma_phone_request WHERE cid=?',cid)
    if previous and previous['phone']==phone:return
    # Per-number limits apply across all accounts, even after a service restart.
    target=tag(secret,'rate',phone)
    row=tx.one('SELECT COUNT(*) AS n,MAX(at) AS last FROM scma_phone_limit WHERE cid=? OR target=?',cid,target)
    require(row['n']<6,'slow',429)
    require(row['last'] is None or t-row['last']>=60,'phone_wait',429)
    require(tx.one('SELECT count(*) n FROM scma_phone_limit WHERE at>?',t-3600)['n']<200,'slow',429)
    token=secrets.token_hex(16)
    tx.do('INSERT INTO scma_phone_limit VALUES (?,?,?,?)',token,cid,target,t)
    tx.do('DELETE FROM scma_phone_request WHERE cid=?',cid)
    tx.do('INSERT INTO scma_phone_request(cid,id,phone,created,expires) VALUES (?,?,?,?,?)',
          cid,token,phone,t,t+REQUEST_LIFE)

def confirm(tx,secret,cid,data,t):
    token,code=data.get('id'),data.get('code')
    require(type(token) is str and re.fullmatch('[0-9a-f]{32}',token),'phone_expired')
    require(type(code) is str and re.fullmatch('[0-9]{6}',code),'phone_code')
    row=tx.one('SELECT * FROM scma_phone_request WHERE id=? AND cid=? AND expires>?',token,cid,t)
    require(row,'phone_expired')
    require(row['digest'] and row['issued']<=t,'phone_wait')
    phone=row['phone']
    expected=tag(secret,'code',token,cid,phone,code)
    if not hmac.compare_digest(expected,row['digest']):
        if row['attempts']+1>=ATTEMPTS:
            tx.do('DELETE FROM scma_phone_request WHERE id=?',token)
            return 'phone_attempts'
        tx.do('UPDATE scma_phone_request SET attempts=attempts+1 WHERE id=?',token)
        return 'phone_code'
    tx.do('DELETE FROM scma_phone_request WHERE id=?',token)
    if tx.one('SELECT 1 FROM scma_phone WHERE phone=? OR cid=?',phone,cid):
        return 'phone_in_use'
    tx.do('INSERT INTO scma_phone (cid,phone,verified_at) VALUES(?,?,?)',cid,phone,t)

def member(db,secret,cid,data):
    error=None
    with db.tx() as tx:
        t=db.now()
        if data['op']=='phoneRequest':
            request(tx,secret,cid,normalize(data.get('phone')),t)
        else:
            require(data['op']=='phoneConfirm','invalid')
            error=confirm(tx,secret,cid,data,t)
        result=dict(verified=True,now=t,phone=status(tx,cid,t))
    # Commit failed attempts before reporting the error.
    if error:raise Stop(error)
    return result

def queue(tx,t):
    if mode()!='manual':return []
    return [dict(id=p['id'],cid=p['cid'],masked=masked(p['phone']),created=p['created'],
                 expires=p['expires'],stage='sent' if p['issued'] else 'queued')
            for p in tx.rows('SELECT * FROM scma_phone_request WHERE expires>? ORDER BY issued IS NOT NULL,created LIMIT 200',t)]

def issue(db,secret,owner,data):
    require(mode()=='manual','offline')
    token=data.get('id')
    require(type(token) is str and re.fullmatch('[0-9a-f]{32}',token) and data.get('confirm')=='phoneIssue','invalid')
    with db.tx() as tx:
        t=db.now()
        p=tx.one('SELECT * FROM scma_phone_request WHERE id=? AND expires>?',token,t)
        require(p and p['issued'] is None,'changed')
        code=f'{secrets.randbelow(1000000):06d}'
        digest=tag(secret,'code',token,p['cid'],p['phone'],code)
        tx.do('UPDATE scma_phone_request SET issued=?,expires=?,digest=? WHERE id=?',t,t+LIFE,digest,token)
        tx.do('INSERT INTO scma_staff_log(opid,cid,digest,at,action,subject) VALUES(?,?,?,?,?,?)',
              'phone:'+token,owner,tag(secret,'issued',token),t,'phoneIssue',p['cid'])
        return dict(phone=p['phone'],code=code,expires=t+LIFE)
