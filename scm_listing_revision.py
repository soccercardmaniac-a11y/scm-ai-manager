"""Approved display-only correction without unlocking an auction.

Only trusted release metadata can request this. Never handle network input.
The release contains the complete previous wording for audit and recovery.
"""
from pathlib import Path
import base64
import hashlib
import json

import scm_desk
from scm_identity import require, Stop

ROOT = Path(__file__).resolve().parent
EXTRA = ROOT/'auction'/'whistle-messi.jpg'


def _extra(job):
    """Only the fixed, release-pinned asset. The stored JPEG has metadata stripped."""
    source = EXTRA.read_bytes()
    require(hashlib.sha256(source).hexdigest() == job['append_sha256'], 'asset')
    return scm_desk.safe_jpeg(base64.b64encode(source).decode('ascii'))


def apply(db, job, *, evidence=None):
    if not db or not db.bid_mode or not db.live or not job:
        return 'inactive'
    with db.tx() as tx:
        now = db.now()
        if not 0 < job['expires'] - now < 3600 or now >= job['end']:
            return 'expired'
        lot = job['lot']
        text = job['after']
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 2400:
            return 'invalid'
        rec = tx.one('SELECT description,photos,rev,title,opening,stop,phase FROM scma_item WHERE id=?', lot)
        if not rec or rec['phase'] != 'listed' or rec['title'] != job['title'] or rec['opening'] != job['opening'] or rec['stop'] != job['end']:
            return 'mismatch'

        operation = [lot, job['before'], text]
        photos = rec['photos']
        action = 'Cập nhật mô tả sản phẩm'
        extra = 'append_sha256' in job
        if extra:
            try:
                raw = _extra(job)
            except (Stop, OSError):
                return 'invalid'
            key = hashlib.sha256(raw).hexdigest()
            keys = json.loads(photos)
            specs = job.get('specs', {})
            existing = scm_desk.get_specs(tx, lot)
            if not keys or len(keys)>4 or existing and existing != specs:
                return 'conflict'
            if evidence is not None:
                evidence.update(cover=keys[0], second=key)
            if key in keys:
                return 'current' if (keys.index(key)==1 and rec['description']==text and existing==specs) else 'conflict'
            if len(keys)>=4:
                return 'conflict'
            keys.insert(1,key)
            photos = json.dumps(keys)
            operation.extend([job['append_sha256'],specs])
            action = 'Bổ sung ảnh và cấu hình sản phẩm'
        elif rec['description'] == text:
            return 'current'
        digest = hashlib.sha256(json.dumps(operation, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if rec['description'] != job['before'] or tx.one('SELECT 1 FROM scma_staff_log WHERE opid=?', digest):
            return 'conflict'
        if not tx.one("SELECT 1 FROM scma_sale WHERE lot=? AND status='open' AND start<=? AND stop=?", lot,now,job['end']):
            return 'inactive'
        updated = tx.do("""UPDATE scma_item SET description=?, photos=?, rev=rev+1, updated=?
                           WHERE id=? AND rev=? AND description=? AND photos=?""",
                        text, photos, now, lot, rec['rev'], job['before'], rec['photos'])
        if updated.rowcount != 1:
            return 'conflict'
        if extra:
            # A failure rolls back all public changes. No existing photo is modified.
            if 'specs' in job:
                scm_desk.set_specs(tx,lot,specs)
                require(scm_desk.get_specs(tx,lot)==specs,'invalid')
            require(scm_desk.store_photo(db,raw)==key,'disk')
            path=scm_desk.folder(db)/(key+'.jpg')
            require(not path.is_symlink() and path.read_bytes()==raw,'disk')
        tx.do("INSERT INTO scma_staff_log(opid,cid,digest,at,action,subject) VALUES(?,?,?,?,?,?)",
              digest, 'release', digest, now, action, lot)
        return 'published'


def _verify(db, job, evidence):
    """Inspect public display fields and served bytes without advancing any sale."""
    lot = job['lot']
    with db.tx() as tx:
        rec = tx.one("""SELECT i.photos FROM scma_item i JOIN scma_sale s ON s.lot=i.id
                        WHERE i.id=? AND i.phase='listed' AND s.status='open'""",lot)
        require(rec,'missing')
        keys = json.loads(rec['photos'])
        item = dict(id=lot,status='open')
        scm_desk.decorate(tx,dict(lots=[item],now=db.now(),saleMode=True))
    specs = item.get('specs',{})
    require(item.get('description')==job['after'] and specs==job.get('specs',{}),'details')
    require(keys[:2]==[evidence['cover'],evidence['second']] and item.get('shareCode'),'photos')
    require(item['photos']==[scm_desk.photo_url(lot,k) for k in keys],'photos')
    cover = scm_desk.public_cover(db,item['shareCode'])
    require(hashlib.sha256(cover).hexdigest()==keys[0],'cover')
    require(scm_desk.photo_bytes(db,lot,keys[1],True)==_extra(job),'photo')
    return dict(verified=True,photo_count=len(keys),share_code=item['shareCode'],
                **{k:specs[k] for k in ('boxes','packs','cards') if k in specs})


def add_reference(db,job):
    """Add the missing reference value to one live listing without changing its sale."""
    if not db or not db.bid_mode or not db.live:return 'inactive'
    price=scm_desk.integer(job['referencePrice'],1,10**10)
    lot=job['lot']
    with db.tx() as tx:
        now=db.now()
        if not 0<job['expires']-now<3600 or now>=job['end']:return 'expired'
        row=tx.one("""SELECT i.title,i.stop,i.opening,i.rev,h.id AS share_id FROM scma_item i
                   JOIN scma_sale s ON s.lot=i.id JOIN scma_share h ON h.lot=i.id
                   WHERE i.id=? AND i.phase='listed' AND s.status='open'
                   AND s.start<=? AND s.stop=i.stop""",lot,now)
        if (not row or row['title']!=job['title'] or row['stop']!=job['end']
                or row['opening']!=job['opening'] or row['share_id']+scm_desk.SHARE_OFFSET!=job['shareCode']):
            return 'mismatch'
        specs=scm_desk.get_specs(tx,lot)
        if 'referencePrice' in specs:return 'current' if specs['referencePrice']==price else 'conflict'
        digest=hashlib.sha256(f'price/{lot}/{price}'.encode()).hexdigest()
        if tx.one('SELECT 1 FROM scma_staff_log WHERE opid=?',digest):return 'conflict'
        scm_desk.set_specs(tx,lot,dict(specs,referencePrice=price))
        require(tx.do('UPDATE scma_item SET rev=rev+1,updated=? WHERE id=? AND rev=?',now,lot,row['rev']).rowcount==1,'changed')
        tx.do('INSERT INTO scma_staff_log VALUES(?,?,?,?,?,?)',digest,'release',digest,now,'Thêm giá tham khảo',lot)
        public=dict(id=lot,status='open')
        scm_desk.decorate(tx,dict(lots=[public],now=now,saleMode=True))
        require(public.get('specs')==dict(specs,referencePrice=price) and public.get('shareCode')==job['shareCode'],'details')
        return 'published'


def publish(engine):
    if engine.info.get('backup') != 'verified' or engine.info.get('audit') != 'balanced':
        return 'storage'
    config = json.loads((ROOT/'portal_release.json').read_text())
    if config.get('reference'):
        return add_reference(engine.db,dict(config['reference'],expires=config['expires']))
    if not config.get('listing'):
        return 'inactive'
    job = dict(config['listing'], expires=config['expires'])
    if 'append_sha256' not in job:
        return apply(engine.db,job)
    engine.info['product_detail'] = dict(verified=False)
    evidence = {}
    result = apply(engine.db,job,evidence=evidence)
    if result in ('published','current'):
        engine.info['product_detail'] = _verify(engine.db,job,evidence)
    return result
