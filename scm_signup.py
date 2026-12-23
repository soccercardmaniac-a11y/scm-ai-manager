"""One-use, provider-checked SMS challenges for Sapo signup and existing members.

Anonymous signup has no Sapo ID yet. Store a keyed tag of the signup address,
never an email, password or OTP. Only claim the tag from a signed-in *new*
Sapo record matching both fields, read through the shop's private API.
"""
import re
import secrets

from scm_identity import Stop, require
from scm_evidence import instant
import scm_phone as phone
import scm_sms as sms

SIGNUP_LIFE=900
CLAIM_LIFE=30*86400
SCHEMA="""
CREATE TABLE IF NOT EXISTS scma_otp(
 id TEXT PRIMARY KEY, subject TEXT NOT NULL UNIQUE, phone TEXT NOT NULL,
 sent INTEGER NOT NULL, expires INTEGER NOT NULL, remote TEXT UNIQUE,
 attempts INTEGER NOT NULL DEFAULT 0, checking INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS scma_otp_expiry ON scma_otp(expires);
CREATE TABLE IF NOT EXISTS scma_enrollment(
 binding TEXT PRIMARY KEY, verified INTEGER NOT NULL, until_ts INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS scma_enrollment_age ON scma_enrollment(verified);
CREATE TABLE IF NOT EXISTS scma_otp_budget(id TEXT PRIMARY KEY, at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS scma_otp_time ON scma_otp_budget(at);
"""

def clean(tx,now):
    tx.do('DELETE FROM scma_otp WHERE expires<=?',now)
    tx.do('DELETE FROM scma_enrollment WHERE verified<=?',now-CLAIM_LIFE)
    tx.do('DELETE FROM scma_otp_budget WHERE at<=?',now-86400)

def address(secret,value):
    require(type(value) is str and len(value)<=254,'invalid',400)
    value=value.strip().lower()
    require(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',value),'invalid',400)
    return 'signup-'+phone.tag(secret,'email',value)

def request(db,secret,subject,number):
    target=phone.tag(secret,'rate',number)
    token=secrets.token_hex(16)
    with db.tx() as tx:
        t=db.now()
        phone.clean(tx,t)
        clean(tx,t)
        require(not tx.one('SELECT 1 FROM scma_phone WHERE cid=?',subject),'changed')
        row=tx.one('SELECT COUNT(*) n, MAX(at) last FROM scma_phone_limit WHERE cid=? OR target=?',subject,target)
        require(row['n']<6,'slow',429)
        require(row['last'] is None or t-row['last']>=60,'phone_wait',429)
        require(tx.one('SELECT COUNT(*) n FROM scma_otp_budget')['n']<sms.daily_limit(),'sms_unavailable',503)
        # Reserve cost even for timeouts, without a network call inside a write lock.
        tx.do('INSERT INTO scma_otp_budget VALUES(?,?)',token,t)
        tx.do('INSERT INTO scma_phone_limit VALUES(?,?,?,?)',token,subject,target,t)
        tx.do('DELETE FROM scma_otp WHERE subject=?',subject)
        tx.do('DELETE FROM scma_phone_request WHERE cid=?',subject)
        tx.do('INSERT INTO scma_otp(id,subject,phone,sent,expires) VALUES(?,?,?,?,?)',token,subject,number,t,t+60)
    result=sms.send(number,token)
    with db.tx() as tx:
        if result:
            expires=t+result['ttl']
            require(tx.do('UPDATE scma_otp SET remote=?,expires=? WHERE id=? AND expires>?',
                    result['request_id'],expires,token,db.now()).rowcount==1,'phone_expired')
        else:
            tx.do('DELETE FROM scma_otp WHERE id=?',token)
    require(result,'sms_unavailable',503)
    return dict(id=token,expires=expires,now=db.now())

def check(db,secret,subject,token,code):
    require(type(token) is str and re.fullmatch('[a-f0-9]{32}',token),'phone_expired')
    require(type(code) is str and re.fullmatch('[0-9]{6}',code),'phone_code',400)
    with db.tx() as tx:
        t=db.now()
        p=tx.one('SELECT * FROM scma_otp WHERE id=? AND expires>?',token,t)
        require(p and (p['subject']==subject if subject else p['subject'].startswith('signup-')),'phone_expired')
        require(p['remote'] and p['checking']<=t,'phone_wait')
        require(p['attempts']<phone.ATTEMPTS,'phone_attempts')
        tx.do('UPDATE scma_otp SET attempts=attempts+1,checking=? WHERE id=?',t+30,token)
    answer=sms.verify(p['phone'],p['remote'],code)
    error=None
    with db.tx() as tx:
        t=db.now()
        row=tx.one('SELECT * FROM scma_otp WHERE id=? AND expires>? AND attempts=?',token,t,p['attempts']+1)
        require(row,'phone_expired')
        if answer is True:
            tx.do('DELETE FROM scma_otp WHERE id=?',token)
            if tx.one('SELECT 1 FROM scma_phone WHERE phone=? OR cid=?',p['phone'],p['subject']):
                error='phone_in_use'
            elif subject:
                tx.do('INSERT INTO scma_phone VALUES (?,?,?)',subject,p['phone'],t)
            else:
                binding=phone.tag(secret,'pair',p['subject'],p['phone'])
                tx.do('INSERT OR REPLACE INTO scma_enrollment VALUES(?,?,?)',binding,t,t+SIGNUP_LIFE)
        elif row['attempts']>=phone.ATTEMPTS:
            tx.do('DELETE FROM scma_otp WHERE id=?',token)
            error='phone_attempts'
        else:
            tx.do('UPDATE scma_otp SET checking=0 WHERE id=?',token)
            error='phone_code' if answer is False else 'sms_unavailable'
    if error:raise Stop(error,503 if error=='sms_unavailable' else 409)
    return dict(confirmed=True,now=t,expires=t+SIGNUP_LIFE)

def action(db,secret,data,cid=None):
    require(sms.ready(),'sms_unavailable',503)
    op=data.get('op')
    if op==('phoneRequest' if cid else 'signupRequest'):
        subject=cid or address(secret,data.get('email'))
        result=request(db,secret,subject,phone.normalize(data.get('phone')))
    else:
        require(op==('phoneConfirm' if cid else 'signupConfirm'),'invalid',400)
        result=check(db,secret,cid,data.get('id'),data.get('code'))
    if not cid:return result
    with db.tx() as tx:
        t=db.now()
        return dict(verified=True,phone=phone.status(tx,cid,t),now=t)

def claim(engine,secret,cid):
    """Only match a newly created account, never a self-reported identity."""
    db=engine.db
    with db.tx() as tx:
        t=db.now()
        if tx.one('SELECT 1 FROM scma_phone WHERE cid=?',cid):return
        latest=tx.one('SELECT MAX(verified) stamp FROM scma_enrollment WHERE verified>?',t-CLAIM_LIFE)['stamp']
        if not latest:return
        seen=getattr(db,'signup_checked',{})
        if seen.get(cid,0)>max(latest,t-300):return
        if len(seen)>2048:seen={}
        seen[cid]=t
        db.signup_checked=seen
    try:
        with engine.provider.client() as c:
            obj=engine.provider.read(c,'customers/'+cid+'.json',fields='id,email,phone,created_on')['customer']
        if str(obj.get('id'))!=cid:return
        created=instant(obj.get('created_on'))
        if created<0 or created>db.now()+5:return
        number=phone.normalize(obj.get('phone'))
        binding=phone.tag(secret,'pair',address(secret,obj.get('email')),number)
    except Exception:
        # Failed or incomplete Sapo profiles can always verify while signed in.
        return
    with db.tx() as tx:
        valid=tx.one('SELECT 1 FROM scma_enrollment WHERE binding=? AND verified<=? AND until_ts>?',
                     binding,created,created)
        if not valid:return
        if tx.do('INSERT OR IGNORE INTO scma_phone VALUES(?,?,?)',cid,number,t).rowcount:
            tx.do('DELETE FROM scma_enrollment WHERE binding=?',binding)
            tx.do('DELETE FROM scma_phone_request WHERE cid=?',cid)
            tx.do('DELETE FROM scma_otp WHERE subject=?',cid)
