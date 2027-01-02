"""One-time readiness check for the owner's 2 January grading photos. No public upload URL."""
import base64
import json
import os
from pathlib import Path
import time
from scm_identity import require
import scm_grading_photos as media

DEADLINE=1798863398
ROOT=Path(__file__).parent
INDEX=ROOT/'jan_grade_pins.json'
KEY_FILE='.jan-grade-02-transfer.key'

def inspect(photos, index):
    reg=photos.registry
    blocked={}
    with photos.db.tx() as tx:
        require(tx.one('SELECT version FROM scmg_register ORDER BY seq DESC LIMIT 1')['version']==reg.version
            and tx.one('SELECT revision FROM scmg_sync WHERE id=1')['revision']==reg.revision,'changed')
        rows=tx.rows('SELECT * FROM scmg_photo_pairs')
    occupied={r['code']:r for r in rows}
    used={p[side] for r in rows for p in media._decode(r) if p for side in media.SIDES if side in p}
    for code,pin in index.items():
        if not reg.cards.get(code) or code in reg.hidden or code in reg.pending:
            blocked[code]='unavailable'
        elif media._identity(reg.cards[code])!=pin['id']:
            blocked[code]='mismatch'
        elif code in occupied:
            blocked[code]='approved' if occupied[code]['approved'] else 'review_or_removed'
        elif any(pin.get(k) in used for k in media.SIDES):
            blocked[code]='duplicate'
    return blocked

def run(photos):
    if not (photos.ready and 0<DEADLINE-time.time()<=3600):return
    index=json.loads(INDEX.read_text())
    with photos.registry.lock:
        blocked=inspect(photos,index)
    print('JAN02MEDIA ready',len(index)-len(blocked),'exceptions',blocked,flush=True)
    if len(index)==len(blocked):return
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives import serialization as fmt
    path=photos.root/KEY_FILE
    if not path.exists():
        private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as stream:
            stream.write(private.private_bytes(fmt.Encoding.PEM,fmt.PrivateFormat.PKCS8,fmt.NoEncryption()))
            stream.flush()
            os.fsync(stream.fileno())
    require(path.is_file() and not path.is_symlink(),'file')
    private=fmt.load_pem_private_key(path.read_bytes(),password=None)
    public=private.public_key().public_bytes(fmt.Encoding.DER,fmt.PublicFormat.SubjectPublicKeyInfo)
    print('JAN02MEDIA delivery-public',base64.b64encode(public).decode(),flush=True)
