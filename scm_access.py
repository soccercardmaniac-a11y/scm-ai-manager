"""Owner-only grants to an existing SCM login. No emailed links, passwords or claim codes."""
import hashlib
import json
import os
import re
import secrets
import time

import scm_contact
import scm_identity as auth
import scm_nonpayment
from scm_evidence import canonical_id
from scm_identity import Stop, require

OPS = ('lookupEmail', 'grantEmail', 'revokeStaff')
SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_access_preview(
 owner TEXT NOT NULL, cid TEXT NOT NULL, stamp TEXT NOT NULL, expires BIGINT NOT NULL,
 PRIMARY KEY(owner,cid));
CREATE TABLE IF NOT EXISTS scma_staff_access(
 cid TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('shipping','grading')),
 active INTEGER NOT NULL CHECK(active IN (0,1)), email TEXT NOT NULL, name TEXT NOT NULL,
 PRIMARY KEY(cid,role));
"""


def _login(email):
    return (scm_contact.normalized(email) or '').lower()


def resolve(provider, email):
    """Sapo Web documents page, limit and fields on customers.json.
    Do not assume a vendor silently ignoring a filter returned the requested login.
    Only fetch names and activation state for the one exact match.
    """
    require(email and _login(email)==email,'email_invalid')
    deadline=time.monotonic()+30
    found=None
    try:
        with provider.client() as c:
            seen=set()
            for page in range(1,101):
                require(time.monotonic()<deadline,'lookup_failed',503)
                rows=provider.read(c,'customers.json',page=page,limit=250,fields='id,email')['customers']
                require(type(rows) is list and len(rows)<=250,'lookup_failed',503)
                for row in rows:
                    cid=canonical_id(row.get('id'))
                    require(cid and cid not in seen,'lookup_failed',503)
                    seen.add(cid)
                    if _login(row.get('email'))==email:
                        require(not found,'email_ambiguous')
                        found=cid
                if len(rows)<250:break
            else:raise Stop('lookup_failed',503)
            require(found,'email_not_found')
            user=provider.read(c,'customers/'+found+'.json')['customer']
            require(canonical_id(user.get('id'))==found and _login(user.get('email'))==email,'email_changed')
            state=str(user.get('state') or '').strip().lower()
            require((state=='enabled' or (not state and user.get('enabled') is True))
                    and user.get('enabled') is not False,'email_inactive')
            parts=[user.get(k) or '' for k in ('last_name','first_name')]
            name=' '.join((' '.join(parts).strip() or user.get('name') or '').split())[:120]
            return dict(id=found,email=email,name=name)
    except Stop:raise
    except Exception:
        raise Stop('lookup_failed',503) from None


def _camera(engine):
    photos=getattr(engine,'grading_photos',None)
    return bool(photos and photos.ready and photos.db is engine.db)


def _legacy(cid):
    return os.getenv('SCM_SHIPPING_EMAIL','').strip().lower() if auth.shipping_member(cid) else ''


def _shipping(tx,cid):
    row=tx.one("SELECT active,email FROM scma_staff_access WHERE cid=? AND role='shipping'",cid)
    if row is None:return _legacy(cid)
    return row['email'] if row['active'] else ''


def shipping_email(engine,cid):
    if not getattr(getattr(engine,'db',None),'desk',False):return _legacy(cid)
    with engine.db.tx() as tx:return _shipping(tx,cid)


def account_roles(engine,cid):
    """Menu hints only. Each endpoint authorizes its own actions."""
    if not getattr(getattr(engine,'db',None),'desk',False):
        return {'shipping':True} if _legacy(cid) else {}
    import scm_partner
    result={}
    with engine.db.tx() as tx:
        if _shipping(tx,cid):result['shipping']=True
        if scm_partner.active(tx,cid) and not scm_nonpayment.blocked(tx,cid):result['partner']=True
    return result


def _staff(tx,engine):
    # Keep the original ID/email binding until the owner explicitly revokes it.
    members={}
    cid=os.getenv('SCM_SHIPPING_MEMBER','').strip()
    if _legacy(cid):members[(cid,'shipping')]=dict(id=cid,role='shipping',name='',email=_legacy(cid))
    camera=set()
    if _camera(engine):
        camera={r['cid'] for r in tx.rows("SELECT cid FROM scmg_photo_access WHERE state='staff'")}
        for who in sorted(camera):members[(who,'grading')]=dict(id=who,role='grading',name='',email='')
    for row in tx.rows('SELECT cid AS id,role,email,name,active FROM scma_staff_access ORDER BY cid,role'):
        key=(row['id'],row['role'])
        if row.pop('active') and (key[1]=='shipping' or key[0] in camera):members[key]=row
        elif key[1]=='shipping':members.pop(key,None)
    return list(members.values())


def directory(tx,engine):
    return dict(staff=_staff(tx,engine),gradingReady=_camera(engine),
                lookupReady=callable(getattr(engine.provider,'read',None)))


def _stamp(owner,target,token):
    identity=json.dumps([owner,target,token],sort_keys=True,ensure_ascii=True).encode()
    return hashlib.sha256(identity).hexdigest()


def _preview(tx,owner,who,t):
    return tx.one('SELECT stamp FROM scma_access_preview WHERE owner=? AND cid=? AND expires>?',owner,who,t)


def _save_staff(tx,engine,owner,who,role,t,user=None):
    active=user is not None
    require(role in ('shipping','grading'),'invalid')
    if role=='grading':
        require(_camera(engine),'grading_offline')
        exists=tx.one("SELECT 1 FROM scmg_photo_access WHERE cid=? AND state='staff'",who)
    else:exists=_shipping(tx,who)
    require(bool(exists)!=active,'role_exists' if active else 'changed')
    if role=='grading':
        if active:
            tx.do("""INSERT INTO scmg_photo_access VALUES(?,'staff',?)
                     ON CONFLICT(cid) DO UPDATE SET state='staff',updated=excluded.updated""",who,t)
        else:tx.do("DELETE FROM scmg_photo_access WHERE cid=? AND state='staff'",who)
    tx.do("""INSERT INTO scma_staff_access(cid,role,active,email,name) VALUES(?,?,?,?,?)
             ON CONFLICT(cid,role) DO UPDATE SET active=excluded.active,email=excluded.email,name=excluded.name""",
          who,role,int(active),user['email'] if active else '',user['name'] if active else '')
    tx.do('INSERT INTO scma_partner_audit VALUES(?,?,?,?)',owner,who,('grant_' if active else 'revoke_')+role,t)


def handle(engine,owner,data):
    # Caller has verified both the signed SCM storefront ID and owner's private reference.
    import scm_partner
    op=data['op']
    role=data.get('role')
    db=engine.db
    if op!='lookupEmail':
        who=data.get('id')
        require(type(who) is str and canonical_id(who)==who,'invalid')
        require(who!=owner,'self')
        if op=='revokeStaff':
            require(data.get('confirm')=='revoke','confirm')
            with db.tx() as tx:
                _save_staff(tx,engine,owner,who,role,db.now())
                tx.do('DELETE FROM scma_access_preview WHERE cid=?',who)
            return dict(saved=True)
        require(op=='grantEmail' and data.get('confirm')=='grant','confirm')
        require(role in ('partner','shipping','grading') and data.get('wide',False) is False,'invalid')
        token=data.get('token')
        require(type(token) is str and re.fullmatch('[0-9a-f]{48}',token),'lookup_expired')
        with db.tx() as tx:require(_preview(tx,owner,who,db.now()),'lookup_expired')
    email=_login(data.get('email'))
    require(email,'email_invalid')
    # No Sapo calls while a ledger transaction is open. Repeat the identity check on commit.
    user=resolve(engine.provider,email)
    require(user['id']!=owner,'self')
    if op=='grantEmail':require(who==user['id'],'email_changed')
    who=user['id']
    with db.tx() as tx:
        t=db.now()
        require(not scm_nonpayment.blocked(tx,who),'blocked')
        if op=='lookupEmail':
            token=secrets.token_hex(24)
            old=scm_partner._warehouse(tx,who)
            roles=['partner'] if old and old['active'] else []
            roles.extend(r['role'] for r in _staff(tx,engine) if r['id']==who)
            tx.do('DELETE FROM scma_access_preview WHERE cid=? OR expires<=?',who,t)
            tx.do('INSERT INTO scma_access_preview VALUES(?,?,?,?)',owner,who,_stamp(owner,user,token),t+300)
            result=dict(user,token=token,roles=roles,kind=old['kind'] if old else None,
                        partnerName=old['name'] if old else '')
            if old and not old['active'] and old['kind']=='supplies':
                history=scm_partner._supplies_history(tx,who)
                if history:result['suppliesHistory']=history
                else:result['canConvertUnusedSupplies']=True
            return result
        row=_preview(tx,owner,who,t)
        require(row and secrets.compare_digest(row['stamp'],_stamp(owner,user,token)),'lookup_expired')
        if role=='partner':
            require(data.get('kind') in ('single','supplies'),'invalid')
            scm_partner._permission(tx,owner,'grant',data,t,email_target=who)
        else:_save_staff(tx,engine,owner,who,role,t,user)
        tx.do('DELETE FROM scma_access_preview WHERE cid=?',who)
        return dict(saved=True)
