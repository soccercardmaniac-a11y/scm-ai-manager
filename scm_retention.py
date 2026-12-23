"""Bounded local maintenance for SCM auction JPEGs, never orders or bid history.

Every persistent photo writer (including deduplication on a relist) uses
Ledger.tx. Detach references in a committed transaction *before* unlinking.
Perform expensive file reads outside the writer lock and finally recheck all
live references under that same lock. A crash therefore leaves an orphan for
the next sweep, never a dangling live auction.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat

import scm_nonpayment

DAY = 86400
MIB = 1024**2
BATCH = 240
MAX_FILES = 480
KEY = re.compile('[0-9a-f]{64}')
ARCHIVE = """CREATE TABLE IF NOT EXISTS scma_media_archive(
    lot TEXT PRIMARY KEY REFERENCES scma_item(id), photos TEXT NOT NULL,
    retired INTEGER NOT NULL
)"""


def _ledger(db):
    if db.pg or not db.bid_mode:
        raise ValueError('not_local_sale_storage')
    path = Path(db.path)
    if path.parent.is_symlink() or path.is_symlink() or not path.is_file() or not path.stat().st_size:
        raise ValueError('ledger_missing')
    return path


def usage(db):
    """Cheap scheduler probe; do not enumerate photos on regular heartbeats."""
    path = _ledger(db)
    disk = shutil.disk_usage(path.parent)
    warning = max(disk.total//4,128*MIB,path.stat().st_size*3+64*MIB)
    return dict(totalBytes=disk.total,freeBytes=disk.free,pressure=disk.free<=warning)


def _keys(raw):
    keys = json.loads(raw)
    if (not isinstance(keys,list) or len(keys)>4 or
            any(not isinstance(k,str) or not KEY.fullmatch(k) for k in keys)):
        raise ValueError('bad_media_index')
    return keys


def _references(tx):
    # Include private drafts, archived drafts, drafts awaiting a new date,
    # product inventory fingerprints, legacy checkout lots and all warehouses.
    used = set()
    for r in tx.do("""SELECT photos FROM scma_item WHERE photos<>'[]'
                      UNION ALL SELECT photos FROM scma_partner_stock"""):
        used.update(_keys(r['photos']))
    for row in tx.do('SELECT image FROM scma_lot'):
        used.update(re.findall(r'([a-f0-9]{64})\.jpg',row['image']))
    return used


def _eligible(tx,now,pressure):
    """Only demonstrably final SCM-owned listings can lose photo attachments."""
    old, quiet = now-30*DAY, now-(7 if pressure else 30)*DAY
    # Never infer delivery from paid_at. A handover explicitly recorded by
    # the owner or stack workflow is required. Any contradictory projection
    # on the lot or its order blocks retirement.
    blocked = set()
    for r in tx.do("""SELECT k.lot,k.oid,w.lot AS win FROM scma_partner_stack k
                      LEFT JOIN scma_winpay w ON w.oid=k.oid
                      WHERE k.valid<>1 OR k.state<>'collected' OR k.origin<>'winner'
                         OR k.seller<>'scm' OR w.lot IS NOT k.lot OR w.cid IS NOT k.customer"""):
        blocked.update((r['lot'],r['win']))
    ready, parents = {}, {}
    for r in tx.do("""SELECT i.id,i.photos,i.updated,s.status,s.stop,s.deadline,
                         r.child,r.at AS relisted,b.source,w.lot AS checkout,
                         w.state,w.cleanup,w.started,w.oid,w.receipt,w.ref,w.paid_at,w.collected_at,w.fulfillment,
                         w.cid,w.pid,w.variant,s.leader,s.bids,u.at AS confirmed
                       FROM scma_item i JOIN scma_sale s ON s.lot=i.id
                       LEFT JOIN scma_winpay w ON w.lot=i.id
                       LEFT JOIN scma_unpaid u ON u.lot=i.id
                       LEFT JOIN scma_relist r ON r.source=i.id
                       LEFT JOIN scma_relist b ON b.child=i.id
                       WHERE i.phase='listed' AND i.photos<>'[]' AND i.stop=s.stop
                         AND s.status IN ('empty','cancelled','paid','expired')
                         AND s.stop<=? AND i.updated<=?
                         AND NOT EXISTS (SELECT 1 FROM scma_lot l WHERE l.id=i.id)
                         AND NOT EXISTS (SELECT 1 FROM scma_partner_lot p WHERE p.lot=i.id)
                         AND NOT EXISTS (SELECT 1 FROM scma_partner_stock p WHERE p.lot=i.id)
                         AND i.id NOT IN (SELECT lot FROM scma_void_order)
                       ORDER BY s.stop,i.id""",quiet,quiet):
        lot = r['id']
        if lot in blocked or not _keys(r['photos']):
            continue
        if r['source'] and scm_nonpayment.conflict(tx,lot):
            continue
        if r['status'] in ('empty','cancelled'):
            if (r['checkout'] or r['leader'] is not None or r['bids'] or r['confirmed'] is not None
                    or tx.one('SELECT 1 FROM scma_sale_offer WHERE lot=?',lot)
                    or tx.one('SELECT 1 FROM scma_sale_bid WHERE lot=?',lot)):
                continue
            ready[lot] = r['photos']
        elif max(r['updated'],r['stop'],r['deadline'])<=old:
            if (r['status']=='paid' and r['state']=='paid' and r['cid']==r['leader']
                    and r['leader'] and r['bids']>0 and r['oid'] and r['receipt'] and r['ref']
                    and r['confirmed'] is None and not r['cleanup'] and r['pid'] and r['variant']
                    and r['fulfillment']=='stack' and r['collected_at'] is not None
                    and r['stop']<=r['started']<=r['paid_at']<r['deadline']
                    and r['paid_at']<=r['collected_at']<=old):
                ready[lot] = r['photos']
            elif (r['status']=='expired' and r['child'] and r['confirmed'] is not None
                    and r['confirmed']<=r['relisted']<=old and not scm_nonpayment.conflict(tx,r['child'])):
                parents[lot] = (r['child'],r['photos'])
    # Never touch an expired, still-relistable parent. Walk from terminal
    # children only after verifying the entire evidence chain.
    done = {r['lot'] for r in tx.do("""SELECT a.lot FROM scma_media_archive a
                                       JOIN scma_item i ON i.id=a.lot
                                       WHERE i.phase='listed' AND i.photos='[]'""")} if parents else set()
    for lot,(child,raw) in reversed(list(parents.items())):
        if child in ready or child in done:
            ready[lot] = raw
    return ready


def _fingerprint(info):
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)


def _inventory(fd):
    files = {}
    with os.scandir(fd) as entries:
        for entry in entries:
            if not entry.name.endswith('.jpg') or not KEY.fullmatch(entry.name[:-4]):
                continue
            try:
                info=entry.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            if stat.S_ISREG(info.st_mode) and info.st_nlink==1:
                files[entry.name[:-4]] = info
    return files


def _same(fd,key,info):
    try:
        current=os.stat(key+'.jpg',dir_fd=fd,follow_symlinks=False)
    except FileNotFoundError:
        return False
    return current.st_nlink==1 and _fingerprint(current)==_fingerprint(info)


def _valid(fd,key,info):
    if not _same(fd,key,info) or not 128<info.st_size<=560*1024:
        return False
    try:
        handle=os.open(key+'.jpg',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
    except FileNotFoundError:
        return False
    with os.fdopen(handle,'rb') as f:
        if _fingerprint(os.fstat(handle))!=_fingerprint(info):
            return False
        data=f.read(info.st_size+1)
        return (data[:2]==b'\xff\xd8' and data[-2:]==b'\xff\xd9'
                and hashlib.sha256(data).hexdigest()==key)


def run(db):
    """One idempotent sweep. No network, user-controlled paths or business deletes."""
    metrics=usage(db)
    root=_ledger(db).parent/'scm-auction-media'
    report=dict(removedFiles=0,reclaimedBytes=0,hiddenLots=0,mediaBytes=0,protectedFiles=0,more=False)
    if root.is_symlink():
        raise ValueError('media_symlink')
    if not root.exists():
        return {**metrics,**report}
    fd=os.open(root,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY)
    try:
        files=_inventory(fd)
        now=db.now()
        report['mediaBytes']=sum(f.st_size for f in files.values())
        old={k for k,f in files.items() if f.st_mtime<=now-7*DAY}
        if not old:
            report['protectedFiles']=len(files)
            return {**metrics,**report}
        with db.tx() as tx:
            tx.do(ARCHIVE)
            used=_references(tx)
            eligible=_eligible(tx,now,metrics['pressure'])
            eligible={lot:raw for lot,raw in eligible.items() if old.issuperset(_keys(raw))}
        report['protectedFiles']=len(files.keys() & used)
        orphan=old-used
        report['more']=len(eligible)>BATCH or len(orphan)>MAX_FILES
        selected=dict(list(eligible.items())[:BATCH])
        # No SQLite lock while checking digests. Invalid or substituted media
        # are never removed by guessing based solely on filenames.
        inspect=set(sorted(orphan)[:MAX_FILES])
        for raw in selected.values():
            inspect.update(_keys(raw))
        valid={k for k in inspect if _valid(fd,k,files[k])}
        if not valid:
            return {**metrics,**report}
        if selected:
            with db.tx() as tx:
                # A concurrent order, edit, dispute or partner assignment may
                # have changed which records are eligible during file checks.
                current=_eligible(tx,db.now(),usage(db)['pressure'])
                for lot,raw in selected.items():
                    if current.get(lot)!=raw or not all(
                            k in valid and _same(fd,k,files[k]) for k in _keys(raw)):
                        continue
                    tx.do('INSERT INTO scma_media_archive VALUES(?,?,?)',lot,raw,now)
                    if tx.do("""UPDATE scma_item SET photos='[]',rev=rev+1
                                WHERE id=? AND phase='listed' AND photos=?""",lot,raw).rowcount!=1:
                        raise ValueError('listing_changed')
                    report['hiddenLots']+=1
        with db.tx() as tx:
            # The prior transaction has committed. Any re-upload, partner
            # reservation or draft sharing an image since then wins.
            used=_references(tx)
            report['protectedFiles']=len(files.keys() & used)
            free=sorted(valid-used)
            report['more'] |= len(free)>MAX_FILES
            for k in free[:MAX_FILES]:
                if _same(fd,k,files[k]):
                    os.unlink(k+'.jpg',dir_fd=fd)
                    report['removedFiles']+=1
                    report['reclaimedBytes']+=files[k].st_size
        if report['removedFiles']:
            os.fsync(fd)
        report['mediaBytes']-=report['reclaimedBytes']
        return {**usage(db),**report}
    finally:
        os.close(fd)
