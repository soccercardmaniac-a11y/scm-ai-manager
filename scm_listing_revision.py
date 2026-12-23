"""Apply an approved wording correction without unlocking the live listing.

Only trusted release metadata can request this. Never handle network input.
The release contains the complete previous wording for audit and recovery.
"""
from pathlib import Path
import hashlib
import json


def apply(db, job):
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
        digest = hashlib.sha256(json.dumps([lot, job['before'], text], ensure_ascii=False).encode()).hexdigest()
        rec = tx.one('SELECT description,rev,title,opening,stop,phase FROM scma_item WHERE id=?', lot)
        if not rec or rec['phase'] != 'listed' or rec['title'] != job['title'] or rec['opening'] != job['opening'] or rec['stop'] != job['end']:
            return 'mismatch'
        if rec['description'] == text:
            return 'current'
        if rec['description'] != job['before'] or tx.one('SELECT 1 FROM scma_staff_log WHERE opid=?', digest):
            return 'conflict'
        if not tx.one("SELECT 1 FROM scma_sale WHERE lot=? AND status='open' AND start<=? AND stop=?", lot,now,job['end']):
            return 'inactive'
        updated = tx.do("""UPDATE scma_item SET description=?, rev=rev+1, updated=?
                           WHERE id=? AND rev=? AND description=?""",
                        text, now, lot, rec['rev'], job['before'])
        if updated.rowcount != 1:
            return 'conflict'
        tx.do("INSERT INTO scma_staff_log(opid,cid,digest,at,action,subject) VALUES(?,?,?,?,?,?)",
              digest, 'release', digest, now, 'Cập nhật mô tả sản phẩm', lot)
        return 'published'


def publish(engine):
    if engine.info.get('backup') != 'verified' or engine.info.get('audit') != 'balanced':
        return 'storage'
    config = json.loads(Path(__file__).with_name('portal_release.json').read_text())
    if not config.get('listing'):
        return 'inactive'
    return apply(engine.db, dict(config['listing'], expires=config['expires']))
