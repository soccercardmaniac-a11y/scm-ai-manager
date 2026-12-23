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


BOX_CODES = frozenset(range(10007, 10014))


def _box_change(tx, job, now):
    """Resolve an exact public listing to an active shop lot inside the writer lock."""
    code = job['shareCode']
    row = tx.one("""SELECT i.id,i.description,i.photos,i.rev,i.title,i.opening,i.stop
                    FROM scma_share h JOIN scma_item i ON i.id=h.lot
                    JOIN scma_sale s ON s.lot=i.id
                    WHERE h.id=? AND i.phase='listed' AND s.status='open'
                    AND i.start=s.start AND s.start<=? AND i.stop=s.stop AND s.stop>?
                    AND NOT EXISTS (SELECT 1 FROM scma_partner_lot p WHERE p.lot=i.id)""",
                 code-scm_desk.SHARE_OFFSET,now,now)
    require(row, 'inactive')
    lot = row['id']
    require(job.get('lot',lot)==lot and row['title']==job['title']
            and type(job['opening']) is int and row['opening']==job['opening']==0
            and row['stop']==scm_desk.integer(job['end'],1,10**10), 'mismatch')
    old, new = job['beforeSpecs'], job['specs']
    require(type(old) is dict and type(new) is dict and new.get('boxes')==1)
    require(new.get('referencePrice')==old.get('referencePrice'),'reference')
    for field in ('boxes','packs','cards','graded'):
        if field in old:require(new.get(field)==old[field],'quantities')
    require(scm_desk.string(job['before'],2400,True)==job['before'])
    require(scm_desk.string(job['after'],2400)==job['after'])
    require(job['before']!=job['after'] or old!=new)
    op = ['box-details',lot,code,job['before'],old,job['after'],new]
    digest = hashlib.sha256(json.dumps(op,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    previous = tx.one("SELECT subject,cid,digest FROM scma_staff_log WHERE opid=?",digest)
    specs = scm_desk.get_specs(tx,lot)
    if previous:
        require(previous==dict(subject=lot,cid='release',digest=digest)
                and row['description']==job['after'] and specs==new,'conflict')
        return row,False
    require(row['description']==job['before'],'description_conflict')
    require(specs==old,'specs_conflict')
    updated = tx.do("""UPDATE scma_item SET description=?,rev=rev+1,updated=?
                       WHERE id=? AND rev=? AND description=? AND phase='listed'""",
                    job['after'],now,lot,row['rev'],job['before'])
    require(updated.rowcount==1,'conflict')
    scm_desk.set_specs(tx,lot,new)
    tx.do("INSERT INTO scma_staff_log(opid,cid,digest,at,action,subject) VALUES(?,?,?,?,?,?)",
          digest,'release',digest,now,'Cập nhật mô tả và quy cách box',lot)
    return row,True


def _boxes(db, bundle):
    """Apply the seven corrections together, including their public readback and audit."""
    if not db or not db.bid_mode or not db.live:return 'inactive'
    code = None
    try:
        jobs = bundle['listings']
        expires = scm_desk.integer(bundle['expires'],1,10**10)
        require(type(jobs) is list and len(jobs)==len(BOX_CODES))
        require(all(type(j) is dict and type(j.get('shareCode')) is int for j in jobs))
        require({j['shareCode'] for j in jobs}==BOX_CODES,'mismatch')
        with db.tx() as tx:
            now=db.now()
            require(0<expires-now<3600,'expired')
            changed=0
            records=[]
            for job in jobs:
                code=job['shareCode']
                row,written=_box_change(tx,job,now)
                records.append((job,row,dict(id=row['id'],status='open')))
                changed+=int(written)
            # Use the storefront's serializer. Never run settlement, payment or bid logic.
            scm_desk.decorate(tx,dict(lots=[item for _,_,item in records],now=now,saleMode=True))
            for job,row,item in records:
                code=job['shareCode']
                photos=[scm_desk.photo_url(row['id'],key) for key in json.loads(row['photos'])]
                require(item.get('description')==job['after'] and item.get('specs')==job['specs']
                        and item.get('shareCode')==code and photos and item.get('photos')==photos,'details')
            require(db.now()<min(expires,min(j['end'] for j in jobs)),'expired')
        return dict(state='published' if changed else 'current',count=len(jobs),
                    changed=changed,verified=True,shareCodes=sorted(BOX_CODES))
    except (Stop,KeyError,TypeError,ValueError) as exc:
        # Leave the transaction before reporting failures. Never return raw order or member data.
        result=dict(state=exc.reason if isinstance(exc,Stop) else 'invalid',count=0,verified=False)
        if code is not None:result['shareCode']=code
        return result


def _mn15_slab_photos(db):
    """Owner correction for #10014 only. Do not reopen, reschedule or reprice."""
    lot = 'SCM-2FFCADC42E40'
    before = ['6e8f7b84c6d8c1c6a9fe0d93f1bb03f664fc5e0e0a99c2f150f70a8b81a9745b',
              '80134f213ba8b6531cdf39b56b1f8672431b0b74ed73242c7b95c0fddfaca8a0']
    originals = [('front','344dc66060d0f7168bd376ab84e961ff262e987c9a963b7317f9ad273147414c'),
                 ('back','830ef49bc26775bc0b7f99ee2d1ac8a9473e2278e3de01c008d6d70ebf09d628')]
    require(db.live and db.bid_mode,'inactive')
    pictures = []
    for side, expected in originals:
        source = (ROOT/'auction'/f'mn15-{side}.jpg').read_bytes()
        require(hashlib.sha256(source).hexdigest()==expected,'asset')
        pictures.append(scm_desk.safe_jpeg(base64.b64encode(source).decode('ascii')))
    after = [hashlib.sha256(raw).hexdigest() for raw in pictures]
    digest = hashlib.sha256(('/'.join([lot,'slab',*before,*after])).encode()).hexdigest()
    with db.tx() as tx:
        now = db.now()
        require(1798049545 <= now < 1798051800,'expired')
        item = tx.one("""SELECT i.title,i.photos,i.rev FROM scma_item i
                         JOIN scma_share h ON h.lot=i.id JOIN scma_sale s ON s.lot=i.id
                         WHERE i.id=? AND h.id=? AND i.phase='listed' AND s.status='open'
                         AND i.start=s.start AND s.start=1798049545
                         AND i.stop=s.stop AND s.stop=1798131600
                         AND i.opening=0 AND s.opening=1000
                         AND NOT EXISTS (SELECT 1 FROM scma_partner_lot p WHERE p.lot=i.id)""",
                      lot,10014-scm_desk.SHARE_OFFSET)
        require(item and item['title']=='Kevin De Bruyne – Topps Merlin 2023/24 Mystic Nights #MN-15 | SCM 8.5','mismatch')
        previous = tx.one('SELECT subject,cid FROM scma_staff_log WHERE opid=?',digest)
        if previous:
            require(previous==dict(subject=lot,cid='release') and json.loads(item['photos'])==after,'conflict')
        else:
            require(item['rev']==2 and json.loads(item['photos'])==before,'conflict')
            for key,raw in zip(after,pictures):
                require(scm_desk.store_photo(db,raw)==key,'disk')
                path=scm_desk.folder(db)/(key+'.jpg')
                require(not path.is_symlink() and path.read_bytes()==raw,'disk')
            require(tx.do("""UPDATE scma_item SET photos=?,rev=rev+1,updated=?
                             WHERE id=? AND rev=2 AND photos=? AND phase='listed'""",
                          json.dumps(after),now,lot,item['photos']).rowcount==1,'changed')
            tx.do('INSERT INTO scma_staff_log(opid,cid,digest,at,action,subject) VALUES(?,?,?,?,?,?)',
                  digest,'release',digest,now,'Cập nhật hai ảnh đầy đủ vỏ slab SCM',lot)
        visible=dict(id=lot,status='open')
        scm_desk.decorate(tx,dict(lots=[visible],now=now,saleMode=True))
        require(visible.get('shareCode')==10014 and
                visible.get('photos')==[scm_desk.photo_url(lot,k) for k in after],'details')
    require(scm_desk.public_cover(db,10014)==pictures[0] and
            scm_desk.photo_bytes(db,lot,after[1],True)==pictures[1],'photo')
    return dict(state='current' if previous else 'published',verified=True,photo_count=2,shareCode=10014)


def publish(engine):
    if engine.info.get('backup') != 'verified' or engine.info.get('audit') != 'balanced':
        return 'storage'
    config = json.loads((ROOT/'portal_release.json').read_text())
    if (engine.db and 1798049545 <= engine.db.now() < 1798051800
            and config.get('next')=='f7903b3571512d98a30904c8a9001f87a26cec6a1d358077a1e5caa219bf8568'):
        try:
            return _mn15_slab_photos(engine.db)
        except Stop as exc:
            return dict(state=exc.reason,verified=False,shareCode=10014)
    if config.get('reference'):
        return add_reference(engine.db,dict(config['reference'],expires=config['expires']))
    if not config.get('listing'):
        boxes=ROOT/'auction_box_revision.json'
        if boxes.is_file():
            return _boxes(engine.db,json.loads(boxes.read_text(encoding='utf-8')))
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
