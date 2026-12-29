"""Owner desk sheet for six new units. Prior lots supply only catalog content."""
import hashlib
import json

import scm_dec25
from scm_identity import require


FIRST = 1798606800  # 2026-12-30 at noon in Vietnam
NAMES = (scm_dec25.NEW, *scm_dec25.BOX[3:])
SOURCES = (
    'SCM-08045EAD1DE0', 'SCM-AB34002B9C94', 'SCM-9218BC5BD343',
    'SCM-E74B8A81B559', 'SCM-B2725C1DD916', 'SCM-A9E2F12717E2',
)


def available(tx, t):
    return FIRST - 36*3600 <= t < FIRST and not tx.one(
        "SELECT 1 FROM scma_staff_log WHERE action='publishBoxSet'")


def plan(engine, tx, t, cid):
    import scm_desk as desk
    from scm_mcp_catalog import _photo_keys
    require(engine.db.bid_mode and desk.ready(engine) and engine.provider is not None
            and available(tx, t), 'offline')
    require(len(NAMES) == len(SOURCES) == 6, 'changed')
    for other in tx.rows("""SELECT i.title,s.stop FROM scma_item i
                            LEFT JOIN scma_sale s ON s.lot=i.id
                            WHERE i.phase IN ('draft','preview') OR s.status='open'"""):
        require(other['title'] not in NAMES, 'duplicate')
        require(other['stop'] not in range(FIRST, FIRST + 360, 60), 'time_conflict')
    rows, sources = [], []
    for index, (lot, title) in enumerate(zip(SOURCES, NAMES)):
        src = tx.one("""SELECT i.id,i.rev,i.title,i.description,i.photos,p.specs
                        FROM scma_item i JOIN scma_sale s ON s.lot=i.id
                        JOIN scma_category c ON c.lot=i.id AND c.category='box'
                        JOIN scma_specs p ON p.lot=i.id
                        WHERE i.id=? AND i.phase='listed' AND s.status IN ('paid','expired')
                          AND NOT EXISTS (SELECT 1 FROM scma_partner_lot WHERE lot=i.id)""", lot)
        require(src and src['title'] == title and src['description'].strip(), 'sheet_box')
        photos = _photo_keys(engine.db, src)
        specs = json.loads(src['specs'])
        require(specs and specs.get('boxes', 1) == 1, 'sheet_box')
        sources.append(src)
        rows.append(dict(title=title, opening=0, stop=FIRST+60*index,
                         photos=len(photos), specs=specs))
    token = hashlib.sha256(json.dumps([cid, sources, rows], sort_keys=True).encode()).hexdigest()
    return dict(token=token, rows=rows), sources


def preview(engine, cid):
    with engine.db.tx() as tx:
        return plan(engine, tx, engine.db.now(), cid)[0]


def publish(engine, cid, data, previous, digest):
    import scm_desk as desk
    require(data.get('confirm') == 'publishBoxSet' and type(data.get('token')) is str, 'confirm')
    db = engine.db
    with db.tx() as tx:
        replay = previous(tx)
        if replay:
            return replay
        t = db.now()
        db.advance(tx, t)
        sheet, sources = plan(engine, tx, t, cid)
        require(data['token'] == sheet['token'], 'changed')
        ids = []
        for n, src in enumerate(sources):
            lot = scm_dec25.copy_box(tx, src, sheet['rows'][n]['stop'], t)
            args = dict(id=lot, rev=1, confirm='publishNow')
            desk.write(engine, tx, args, t, 'publishNow', lot, cid)
            opid = data['key'] if n == 0 else data['key']+'/'+str(n)
            tx.do('INSERT INTO scma_staff_log VALUES(?,?,?,?,?,?)',
                  opid, cid, digest, t, 'publishBoxSet', lot)
            ids.append(lot)
        return dict(saved=True, id=ids[0])
