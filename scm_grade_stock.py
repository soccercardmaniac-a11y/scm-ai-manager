"""Owner-confirmed publication of existing two-sided slab photos.

No sheet mutation, file upload, user-provided URLs, product or auction writes.
The immutable retail draft remains the source after publication in Sapo.
"""
import base64
from collections import Counter
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import time
import unicodedata

import scm_desk as desk
import scm_grading as grades
import scm_grading_photos as media
from scm_identity import Stop, is_manager, require


_CERT=re.compile(r'(?<![a-z0-9])(?:SCGR|SGCR)[ \t]*[0-9]+(?![a-z0-9])',re.I)
_GRADE=re.compile(r'\bSCM\s*(?:grade\s*)?(10(?:[.,]0)?|[0-9](?:[.,][05])?)\b(?![.,]\d)',re.I)
_NO=re.compile(r'#\s*([A-Z0-9]+(?:-[A-Z0-9]+)*)\b',re.I)
_YEAR=re.compile(r'\b(?:19|20)\d{2}\b')
_KEY=re.compile('[0-9a-f]{64}')
_PRIVATE=re.compile(r'@|(?:\d[ ().-]*){9}|\b(?:sđt|email|zalo|khách hàng|mã khách|địa chỉ)\b',re.I)


def _norm(raw):
    raw=unicodedata.normalize('NFKD',raw.casefold().replace('đ','d'))
    return ''.join(c for c in raw if c.isalnum())


def _numbers(raw):
    return {_norm(m) for m in _NO.findall(_CERT.sub('',raw)) if any(c.isdigit() for c in m)}


def _matches(title,card):
    # The inventory title starts with the player's full name. Punctuation and
    # accents may differ, but partial names and different grades are not proof.
    player=re.split(r'\s+(?:[–—|]|-\s|\d{4}[/\-])',title,1)[0].strip()
    name=card['player'].split('#',1)[0].strip()
    title_no=_numbers(title)
    years=set(_YEAR.findall(title))
    series_years=set(_YEAR.findall(card['series']))
    if years and series_years and years.isdisjoint(series_years):return False
    # Same player, set, grade and card number can still refer to different parallels.
    for parallel in ('spackle','refractor','argyle','raindrop','mojo','wave','nightvision','goldfoil'):
        if parallel in _norm(title) and parallel not in _norm(card['series']+card['insert']):return False
    card_no=_numbers(' '.join(card[k] for k in ('player','series','insert')))
    scores={grades.score(m) for m in _GRADE.findall(title)}
    return bool(name and _norm(name)==_norm(player) and scores=={card['grade']}
                and not (title_no and card_no and title_no.isdisjoint(card_no)))


def _access(engine,cid):
    photos=getattr(engine,'grading_photos',None)
    require(photos and photos.ready and photos.db is engine.db and photos.registry.cards is not None,
            'grading_offline',503)
    require(type(cid) is str and is_manager(photos.registry.secret,cid),'forbidden',403)
    return photos


def _paths(root,row):
    keys=json.loads(row['photos'])
    if (not re.fullmatch('SCM-[A-F0-9]{12}',row['source']) or keys!=json.loads(row['original'])
            or type(keys) is not list or len(keys)!=2 or root.is_symlink()
            or not all(type(k) is str and _KEY.fullmatch(k) for k in keys) or keys[0]==keys[1]):
        return []
    for key in keys:
        path=root/(key+'.jpg')
        if path.is_symlink() or not path.is_file() or not 128<path.stat().st_size<=desk.IMAGE_LIMIT:return []
    return keys


def _plan(photos,tx,cid,who):
    from scm_partner import _delegate
    require(_delegate(tx,cid,who)['kind']=='single','forbidden',403)
    reg=photos.registry
    # Verify the in-memory register is current even if another process updated it.
    require(tx.one('SELECT version FROM scmg_register ORDER BY seq DESC LIMIT 1')['version']==reg.version
            and tx.one('SELECT revision FROM scmg_sync WHERE id=1')['revision']==reg.revision,'changed')
    raw=tx.rows("""SELECT d.source,d.draft,d.code,d.name,d.description,d.photos,d.rev,i.photos AS original,s.specs
        FROM scma_stock_draft d JOIN scma_item i ON i.id=d.source LEFT JOIN scma_specs s ON s.lot=d.source
        WHERE d.cid=? ORDER BY d.created,d.rowid""",who)
    occupied={}
    used={}
    registered={}
    for record in tx.rows('SELECT * FROM scmg_photo_pairs WHERE approved IS NOT NULL OR waiting IS NOT NULL'):
        code=record['code']
        occupied[code]='pending' if record['waiting'] else 'existing'
        for pair in media._decode(record):
            if pair:
                # A single approved front still reserves its image and code.
                # Only a complete stock pair can establish a prior draft match.
                hashes=[pair[k] for k in media.SIDES if k in pair]
                for digest in hashes:used[digest]=code
                if len(hashes)==2 and pair.get('source')=='stock' and pair.get('draft'):
                    registered[pair['draft']]=(code,hashes)
    root=Path(photos.db.path).parent/'scm-auction-media'
    counts=Counter()
    image_counts=Counter()
    for r in raw:
        descriptors='\n'.join((r['name'],r['description'],json.loads(r['specs'] or '{}').get('notes','')))
        r['embedded']=sorted({grades.code(m) for m in _CERT.findall(descriptors)})
        r['keys']=_paths(root,r)
        prior=registered.get(r['draft'])
        if prior and prior[1]==r['keys'] and not r['embedded']:r['embedded']=[prior[0]]
        counts.update(r['embedded'])
        image_counts.update(r['keys'])
    rows=[]
    for r in raw:
        keys=r['keys']
        embedded=r['embedded']
        code=embedded[0] if len(embedded)==1 else ''
        card=reg.cards.get(code)
        matched=bool(card and card['code']==code and _matches(r['name'],card))
        if not keys:state='missing'
        elif (not _GRADE.search(r['name']) or any(image_counts[k]>1 for k in keys)
              or (embedded and (not matched or counts[code]>1 or code in reg.hidden))):
            state='conflict'
        elif code in reg.pending:state='pending'
        elif code in occupied:state=occupied[code]
        elif any(k in used for k in keys):state='conflict'
        else:state='ready' if matched else 'manual'
        rows.append(dict(draft=r['draft'],stockCode=r['code'],title=r['name'],
                         photos=[desk.photo_url(r['source'],k) for k in keys],
                         description='\n'.join(line for line in r['description'].splitlines() if not _PRIVATE.search(line)),
                         code=code if matched and state!='conflict' else '',
                         card={k:card[k] for k in ('code','player','grade','series','insert')}
                              if matched and state!='conflict' else None,state=state))
    body=json.dumps([cid,who,reg.version,reg.revision,raw,rows],sort_keys=True,separators=(',',':')).encode()
    token=hmac.digest(reg.secret.encode(),b'grade-stock-v1/'+body,'sha256').hex()
    return dict(id=who,rows=rows,token=token),raw,occupied,counts


def preview(engine,cid,data):
    photos=_access(engine,cid)
    require(data.keys()<={'op','proof','id'} and data.get('op')=='previewGradeStock','invalid')
    with photos.registry.lock,photos.db.tx() as tx:
        return _plan(photos,tx,cid,data.get('id'))[0]


def _select(photos,tx,cid,data):
    sheet,raw,occupied,counts=_plan(photos,tx,cid,data.get('id'))
    require(hmac.compare_digest(sheet['token'],data['token']),'changed')
    by_id={r['draft']:(row,r) for row,r in zip(sheet['rows'],raw)}
    chosen={}
    reg=photos.registry
    for item in data['items']:
        require(type(item) is dict and set(item)=={'draft','code'} and type(item['draft']) is str,'invalid')
        cert=grades.code(item['code'],lookup=True)
        require(cert and cert not in chosen and item['draft'] in by_id,'invalid')
        row,r=by_id.pop(item['draft'])
        card=reg.cards.get(cert)
        require(row['state'] in ('ready','manual') and cert not in occupied and cert not in reg.pending
                and cert not in reg.hidden and (row['code']==cert or (not row['code'] and not counts[cert]))
                and card and card['code']==cert and _matches(row['title'],card),'changed')
        chosen[cert]=(r,card)
    return chosen


def _copy(photos,cid,row,card,created):
    # Use the same version, identity and digest contract as moderated camera
    # photos. Larger auction originals are private until the batch commits.
    now=int(time.time())
    pair=dict(version=secrets.token_hex(16),identity=media._identity(card),by=cid,time=now,
              reviewer=cid,reviewed=now,source='stock',draft=row['draft'])
    for side,key in zip(media.SIDES,row['keys']):
        raw=desk.photo_bytes(photos.db,row['source'],key,False)
        require(hashlib.sha256(raw).hexdigest()==key and desk.safe_jpeg(
            base64.b64encode(raw).decode('ascii'))==raw,'photo')
        path=photos._path(pair,side)
        with path.open('xb') as out:
            created.append(path)
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
        pair[side]=key
        photos._bytes(pair,side)
    return pair


def sync(engine,cid,data):
    photos=_access(engine,cid)
    require(data.keys()<={'op','proof','id','confirm','token','items'} and data.get('op')=='syncGradeStock'
            and data.get('confirm')=='syncGradeStock','confirm')
    require(type(data.get('token')) is str and _KEY.fullmatch(data['token'])
            and type(data.get('items')) is list and 1<=len(data['items'])<=100,'invalid')
    created=[]
    with photos.registry.lock:
        try:
            with photos.db.tx() as tx:chosen=_select(photos,tx,cid,data)
            reserve=max(128*1024**2,Path(photos.db.path).stat().st_size*3+48*1024**2)
            require(shutil.disk_usage(photos.root).free>reserve+2*desk.IMAGE_LIMIT*len(chosen),'disk',503)
            pairs={code:_copy(photos,cid,row,card,created) for code,(row,card) in chosen.items()}
            fd=os.open(photos.root,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(fd)
            finally:os.close(fd)
            # No ledger writer lock during file operations. Recheck warehouse,
            # stock, register and moderation queue together before publication.
            with photos.db.tx() as tx:
                require(_select(photos,tx,cid,data)==chosen,'changed')
                for code,pair in pairs.items():
                    require(tx.do("""INSERT INTO scmg_photo_pairs(code,revision,approved) VALUES(?,?,?)
                          ON CONFLICT(code) DO UPDATE SET revision=excluded.revision,approved=excluded.approved
                          WHERE scmg_photo_pairs.waiting IS NULL AND scmg_photo_pairs.approved IS NULL""",
                          code,secrets.token_hex(16),json.dumps(pair)).rowcount==1,'changed')
        except BaseException as exc:
            for path in created:photos._unlink(path)
            if isinstance(exc,OSError):raise Stop('disk',503) from exc
            raise
    return dict(saved=True,count=len(pairs),codes=list(pairs))
