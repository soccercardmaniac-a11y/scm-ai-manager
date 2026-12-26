"""Private SCM packing photos. No public paths, Sapo updates or tracking by URL."""
import base64
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import threading
import time

from scm_identity import Stop,require

MAX=170000
TTL=30*86400
TOKEN=re.compile('[a-f0-9]{32}')
NAME=re.compile('[a-f0-9]{32}[.]jpg')
SCHEMA="""
CREATE TABLE IF NOT EXISTS scma_pack_photo(
 pack TEXT PRIMARY KEY REFERENCES scma_pack(id) ON DELETE CASCADE,
 revision TEXT NOT NULL UNIQUE, digest TEXT NOT NULL, actor TEXT NOT NULL, created INTEGER NOT NULL)
"""
_next={}
_gc=threading.Lock()


def _folder(db,create=False):
    p=Path(db.path).parent/'scm-private-parcels'
    if create:p.mkdir(mode=0o700,exist_ok=True)
    require(not p.is_symlink() and p.is_dir(),'disk',503)
    return p


def _path(root,rev):
    require(type(rev) is str and TOKEN.fullmatch(rev),'disk',503)
    p=root/(rev+'.jpg')
    require(not p.is_symlink(),'disk',503)
    return p


def _remove(p):
    if p:
        try:p.unlink(missing_ok=True)
        except OSError:pass


def expire(db,*,force=False):
    # Called from the existing shipment worker. A missing photo must never
    # prevent a reservation from expiring or an order from being dispatched.
    if db.pg:return
    now=time.monotonic()
    if not force and _next.get(db.path,0)>now:return
    if not _gc.acquire(False):return
    try:
        _next[db.path]=now+3600
        root=_folder(db)
        with db.tx() as tx:
            tx.do('''DELETE FROM scma_pack_photo WHERE pack IN
                (SELECT id FROM scma_pack WHERE sent IS NOT NULL AND sent<=?)''',db.now()-TTL)
            # Take the directory snapshot under the same lock used by uploads.
            used={p['revision']+'.jpg' for p in tx.rows('SELECT revision FROM scma_pack_photo')}
            stale=[f for f in root.iterdir() if NAME.fullmatch(f.name) and f.name not in used]
        for file in stale:_remove(file)
    except (OSError,sqlite3.Error,Stop):pass
    finally:_gc.release()


def attach_sent(tx,rows,now):
    wanted={(str(r['customer']),r['tracking']):[] for r in rows if r.get('state')=='sent' and r.get('tracking')}
    if not wanted:return
    for r in rows:
        if r.get('state')=='sent' and r.get('tracking'):wanted[(str(r['customer']),r['tracking'])].append(r)
    for p in tx.rows('''SELECT p.id,p.customer,p.tracking FROM scma_pack_photo a
                      JOIN scma_pack p ON p.id=a.pack WHERE p.sent>?''',now-TTL):
        for row in wanted.get((p['customer'],p['tracking']),()):
            row['parcelBinding']=p['id']


def revision(tx,key):
    row=tx.one('SELECT revision FROM scma_pack_photo WHERE pack=?',key)
    return row['revision'] if row else ''


def handle(db,actor,data):
    from scm_desk import safe_jpeg
    key=data.get('binding')
    require(type(key) is str and TOKEN.fullmatch(key),'invalid',400)
    write=data['op']=='saveParcelPhoto'
    fields={'op','proof','binding'}
    if write:fields.update({'confirm','photo','revision'})
    require(set(data)==fields,'invalid',400)
    if write:
        require(data['confirm']=='saveParcelPhoto' and type(data['revision']) is str,'invalid',400)
        require(type(data['photo']) is str and len(data['photo'])<=4*((MAX+2)//3),'photo_bytes',413)
        raw=safe_jpeg(data['photo'])
        require(len(raw)<=MAX,'photo_bytes',413)
    created=old=None
    try:
        with db.tx() as tx:
            now=db.now()
            pack=tx.one('SELECT actor,expires,sent FROM scma_pack WHERE id=?',key)
            # Drafts are restricted to the original packer. Completed parcels
            # are readable to verified shipping staff, immutable from handoff.
            require(pack and ((pack['sent'] is None and pack['actor']==actor and pack['expires']>now) or
                    (not write and pack['sent'] is not None and pack['sent']>now-TTL)),'expired')
            row=tx.one('SELECT * FROM scma_pack_photo WHERE pack=?',key)
            rev=row['revision'] if row else ''
            if not write:
                if not row:return dict(photo='',revision='')
                path=_path(_folder(db),rev)
                with path.open('rb') as fp:raw=fp.read(MAX+1)
                require(len(raw)<=MAX and hashlib.sha256(raw).hexdigest()==row['digest'],'disk',503)
                return dict(photo=base64.b64encode(raw).decode('ascii'),revision=rev)
            require(rev==data['revision'],'photo_conflict')
            root=_folder(db,True)
            reserve=max(128*1024**2,3*Path(db.path).stat().st_size+48*1024**2)
            require(shutil.disk_usage(root).free>reserve+MAX,'disk',503)
            if rev:old=_path(root,rev)
            rev=secrets.token_hex(16)
            dest=_path(root,rev)
            with dest.open('xb') as fp:
                created=dest
                fp.write(raw)
                fp.flush()
                os.fsync(fp.fileno())
            tx.do('INSERT OR REPLACE INTO scma_pack_photo VALUES(?,?,?,?,?)',
                  key,rev,hashlib.sha256(raw).hexdigest(),actor,now)
            tx.do('INSERT INTO scma_pack_event VALUES(?,?,?,?)',key,actor,'replacePhoto' if old else 'addPhoto',now)
    except BaseException as exc:
        _remove(created)
        if isinstance(exc,OSError):raise Stop('disk',503) from exc
        raise
    _remove(old)
    return dict(saved=True,revision=rev)
