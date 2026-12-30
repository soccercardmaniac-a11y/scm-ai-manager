"""Owner-reviewed private inventory. No remote product writes or auction transitions."""
import base64
import hashlib
import json
from pathlib import Path
import re
import shutil
import uuid

import scm_access
import scm_desk as desk
import scm_partner
import scm_partner_stock as stock
import scm_stock_drafts as drafts
from scm_evidence import canonical_id
from scm_identity import require


OP = 'single_drafts'
MAX_CALL = 3_100_000
MAX_BATCH = 8


def _text(s, limit):
    s = desk.string(s, limit)
    require(not re.search(r'(?i)https?\s*:|www\.|://|javascript:|\{[%{]|[<>\u202a-\u202e\u2066-\u2069]', s), 'invalid')
    if limit < 1000:
        require(not re.search(r'["\r\n\t]', s), 'invalid')
    return s


def _encoded(raw):
    return base64.b64encode(raw).decode('ascii')


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _prepare(p):
    """No customer or ledger queries until a signed owner requests preview."""
    require(type(p) is dict and p.keys() == {'warehouse', 'email', 'items'}, 'invalid')
    email = scm_access._login(desk.string(p['email'], 254))
    require(email, 'email_invalid')
    warehouse = _text(p['warehouse'], 60)
    require(type(p['items']) is list and 1 <= len(p['items']) <= MAX_BATCH, 'invalid')
    rows, codes, seen, names = [], set(), set(), set()
    for item in p['items']:
        require(type(item) is dict and item.keys() == {'code','name','description','photos','thumb'}, 'invalid')
        code = stock.code(item['code'])
        title = _text(item['name'], 155)
        description = _text(item['description'], 1200)
        require(stock._key(code) not in codes and stock._key(title) not in names, 'stock_conflict')
        codes.add(stock._key(code))
        names.add(stock._key(title))
        require(type(item['photos']) is list and len(item['photos']) == 2, 'photo_count')
        require(type(item['thumb']) is str and len(item['thumb']) <= 16384, 'photo_bytes')
        thumb = _encoded(desk.safe_jpeg(item['thumb']))
        images = [desk.safe_jpeg(photo) for photo in item['photos']]
        keys = [_sha(raw) for raw in images]
        require(len(set(keys)) == 2 and not seen.intersection(keys), 'duplicate_photo')
        seen.update(keys)
        rows.append(dict(code=code, name=title, description=description, images=images, keys=keys, thumb=thumb))
    return email, warehouse, rows


def inspect(command, preview=False):
    """Keep encoded image data out of the generic command renderer."""
    p = {k:v for k,v in command.items() if k != 'op'}
    email, warehouse, rows = _prepare(p)
    request = dict(op=OP, email=email, warehouse=warehouse, count=len(rows), photos=2*len(rows))
    if preview:
        request['pairs'] = [[_encoded(raw) for raw in r['images']] for r in rows]
    return request


def _destination(engine, actor, email):
    who = scm_access.resolve(engine.provider, email)['id']
    require(canonical_id(who) == who and who != actor, 'forbidden', 403)
    return who


def _space(db, rows):
    path = Path(db.path)
    size = sum(len(r['thumb']) + sum(map(len, r['images'])) for r in rows)
    reserve = max(128*1024**2, path.stat().st_size * 3 + 48*1024**2)
    require(shutil.disk_usage(path.parent).free > reserve + size*5, 'disk')


def single_drafts(engine, actor, p, apply=False, *, expected=None):
    require(type(actor) is str and canonical_id(actor) and type(apply) is bool, 'forbidden', 403)
    db = engine.db
    require(desk.ready(engine) and db.bid_mode and not db.pg and engine.provider is not None, 'offline')
    email, warehouse, rows = _prepare(p)
    who = _destination(engine, actor, email)
    details = [dict(code=r['code'], name=r['name'], description=r['description'], photos=2) for r in rows]
    binding = [who, email, warehouse, details, [[r['keys'], _sha(r['thumb'].encode())] for r in rows]]
    batch = _sha(json.dumps(binding, sort_keys=True, separators=(',',':')).encode())
    with db.tx() as tx:
        partner = scm_partner._delegate(tx, actor, who)
        require(partner['kind'] == 'single' and
                ' '.join(partner['name'].casefold().split()) == ' '.join(warehouse.casefold().split()),
                'wrong_warehouse')
        _space(db, rows)
        existing = {stock._key(r['name']) for r in tx.do(
            'SELECT name FROM scma_catalog_draft WHERE cid=? UNION SELECT name FROM scma_partner_product WHERE cid=?',
            who, who)}
        for row in rows:
            require(stock._key(row['name']) not in existing, 'stock_conflict')
            stock.check_single_import(tx, who, row['code'], row['name'], row['keys'])
        proposal = dict(warehouse=partner['name'], id=who, count=len(rows), photos=2*len(rows),
                        hidden=True, priced=False, items=details, batch=batch)
        if not apply:
            return proposal
        require(expected == proposal, 'changed')
        now = db.now()
        created = []
        for r in rows:
            key = uuid.uuid4().hex
            tx.do("""INSERT INTO scma_single_draft
                (source,cid,draft,opkey,code,name,description,photos,created,front,back,thumb)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                'private-'+uuid.uuid4().hex, who, key, str(uuid.uuid4()), r['code'], r['name'],
                r['description'], json.dumps(r['keys']), now, *r['images'], r['thumb'])
            created.append(key)
        # Only return success when the same partner query can see every new draft,
        # in the original order, with exactly two intact images and no product.
        pending = {d['id']:d for d in drafts.list_drafts(tx,who) if d['id'] in created}
        require(list(pending) == created, 'review')
        for key,r in zip(created,rows):
            item = pending[key]
            require(item['price'] is None and not item['locked'] and not item['hasProduct']
                    and item['stockCode'] == r['code'] and item['name'] == r['name']
                    and item.get('thumb') == r['thumb'], 'review')
            entry = tx.one('SELECT * FROM scma_catalog_draft WHERE cid=? AND draft=? AND manual=1', who,key)
            require(entry and drafts._private_images(tx,entry) == r['images'], 'photo_required')
        tx.do('INSERT INTO scma_partner_audit VALUES(?,?,?,?)',actor,who,'import_singles_'+batch,now)
    return dict(verified=True, warehouse=partner['name'], created=len(created), hidden=len(created),
                priced=0, photos=len(created)*2, codes=[r['code'] for r in rows], batch=batch)


READS = {}
WRITES = {OP:single_drafts}
HELP = {OP:'Hidden unpriced singles only. Exact seller email, warehouse, items[1..8] {code,name,description,photos:[front,back],thumb}. JPEG base64, 3.1 MB total. Owner preview before import.'}
