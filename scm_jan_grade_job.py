"""Single offline delivery for the approved January grading batch. No HTTP surface."""
import base64
import json
import os
from pathlib import Path
import secrets
import shutil
import time
from scm_identity import require
import scm_grading_photos as media

DEADLINE=1798863398
ROOT=Path(__file__).parent
INDEX=ROOT/'jan_grade_pins.json'
KEY_FILE='.jan-grade-02-transfer.key'
NEW={'SCGR1290', 'SCGR1291', 'SCGR1292', 'SCGR1293', 'SCGR1294', 'SCGR1295', 'SCGR1296', 'SCGR1297', 'SCGR1298', 'SCGR1299', 'SCGR1300', 'SCGR1301', 'SCGR1302', 'SCGR1303', 'SCGR1304', 'SCGR1305', 'SCGR1306', 'SCGR1307', 'SCGR1308', 'SCGR1309', 'SCGR1310', 'SCGR1311', 'SCGR1312', 'SCGR1313', 'SCGR1314', 'SCGR1315', 'SCGR1316', 'SCGR1317', 'SCGR1318', 'SCGR1319', 'SCGR1320', 'SCGR1321', 'SCGR1322', 'SCGR1323', 'SCGR1324'}
EXISTING=()

def open_delivery(path,index_bytes):
    from cryptography.hazmat.primitives import serialization, hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.asymmetric import padding
    require(path.is_file() and not path.is_symlink(),'file')
    data=b''.join((ROOT/'grading-transfer'/('%02d.bin'%i)).read_bytes() for i in range(18))
    private=serialization.load_pem_private_key(path.read_bytes(),password=None)
    key=private.decrypt(data[:256],padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()),
                       algorithm=hashes.SHA256(),label=None))
    return json.loads(AESGCM(key).decrypt(data[256:268],data[268:],index_bytes))

def inspect(reg,tx,index):
    require(tx.one('SELECT version FROM scmg_register ORDER BY seq DESC LIMIT 1')['version']==reg.version
        and tx.one('SELECT revision FROM scmg_sync WHERE id=1')['revision']==reg.revision,'changed')
    rows={r['code']:dict(r) for r in tx.rows('SELECT * FROM scmg_photo_pairs')}
    used={p[side]:r['code'] for r in rows.values() for p in media._decode(r) if p for side in media.SIDES if side in p}
    selected={}
    for code,pin in index.items():
        row=rows.get(code)
        require(code in NEW,'scope')
        require(code in reg.cards and code not in reg.hidden and code not in reg.pending and
                media._identity(reg.cards[code])==pin['id'],'mismatch')
        require(not row or not row['waiting'],'pending')
        _,old=media._decode(row)
        if old and old.get('batch')=='grading-20270102' and all(
                old.get(side)==pin[side] for side in media.SIDES if side in pin):continue
        require(not row,'existing')
        require(all(used.get(pin[side],code)==code for side in media.SIDES if side in pin),'conflict')
        selected[code]=row
    return selected

def write(path,raw):
    with path.open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())

def publish(photos,index,payload):
    reg=photos.registry
    require(len(payload)==len(index)==35 and set(index)==NEW and payload.keys()==index.keys() and
            sum(map(len,payload.values()))==35,'size')
    with photos.db.tx() as tx:
        selection=inspect(reg,tx,index)
    reserve=max(128*1024**2,Path(photos.db.path).stat().st_size*3+48*1024**2)
    require(shutil.disk_usage(photos.root).free>reserve+35*media.LIMIT,'space')
    created=[]
    pairs={}
    now=int(time.time())
    try:
        for cert,row in selection.items():
            pin=index[cert]
            require(set(payload[cert])==set(pin)-{'id'} and set(payload[cert])=={'front'},'sides')
            raw={k:media._side(v) for k,v in payload[cert].items()}
            require(all(media._digest(v)==pin[k] for k,v in raw.items()),'pin')
            pair=dict(version=secrets.token_hex(16),identity=pin['id'],by='SCM Google Photos',time=now,
                      source='grading-photos',batch='grading-20270102')
            if 'back' not in raw:pair['front_only']=True
            for side,content in raw.items():
                pair[side]=media._digest(content)
                target=photos._path(pair,side)
                require(not target.exists(),'file')
                created.append(target)
                write(target,content)
                require(photos._bytes(pair,side)==content,'readback')
            require(photos._approved(reg.cards[cert],json.dumps(pair))==pair,'verify')
            pairs[cert]=pair
        fd=os.open(photos.root,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
        with photos.db.tx() as tx:
            require(0<DEADLINE-time.time()<=3600 and inspect(reg,tx,index)==selection,'changed')
            for cert,pair in pairs.items():
                result=tx.do("INSERT INTO scmg_photo_pairs(revision,approved,code) VALUES(?,?,?)",
                             secrets.token_hex(16),json.dumps(pair),cert)
                require(result.rowcount==1,'changed')
    except BaseException:
        for file in created:photos._unlink(file)
        raise
    return len(pairs)

def verify(photos,index):
    counts=dict(cards=0,fronts=0,backs=0,matched=0,existing=0)
    for cert,pin in index.items():
        result=photos.registry.lookup({'code':cert})
        version=result.get('photos')
        if not version:
            print('JAN02MEDIA not visible',cert,flush=True)
            continue
        counts['cards']+=1
        matched=True
        for side in media.SIDES:
            if side=='back' and result.get('frontOnly'):
                if 'back' in pin:matched=False
                continue
            raw=photos.read(cert,version,side)
            counts[side+'s']+=1
            if side in pin:
                if media._digest(raw)==pin[side]:counts['matched']+=1
                else:matched=False
        if not matched:counts['existing']+=1
    return counts

def run(photos):
    if not (photos.ready and 0<DEADLINE-time.time()<=3600):return
    path=photos.root/KEY_FILE
    index_bytes=INDEX.read_bytes()
    index=json.loads(index_bytes)
    with photos.registry.lock:
        def prior():
            with photos.db.tx() as tx:
                return {row['code']:dict(row) for row in tx.rows('SELECT * FROM scmg_photo_pairs')
                        if row['code'] in EXISTING}
        old=prior()
        if path.exists():
            count=publish(photos,index,open_delivery(path,index_bytes))
            print('JAN02MEDIA updated',count,flush=True)
        require(old==prior(),'concurrent_change')
        stats=verify(photos,index)
        print('JAN02MEDIA verified',stats,'unchanged',len(old),flush=True)
        if stats==dict(cards=35,fronts=35,backs=0,matched=35,existing=0):
            path.unlink(missing_ok=True)
