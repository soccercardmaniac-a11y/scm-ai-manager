"""One-piece, no-deposit auctions for authenticated Sapo customers.

Caller owns a serialized Ledger transaction (including role/identity checks).
Only the sale's public price can enter the winner's private cart. No payment,
withdrawal or inventory change is triggered by a bid, settlement or expiry.
"""
from contextlib import closing
import hashlib
import json
import re
import sqlite3

from scm_identity import Stop, require
import scm_outbid


DAY = 86400
PAYMENT_HOURS = 12
PAYMENT_SECONDS = PAYMENT_HOURS * 3600
LIMIT = 10_000_000_000
BATCH_LIMIT = 20
# Exclusive upper boundaries in VND. These are local price bands, not FX rates.
BANDS = (
    (20_000, 1_000),
    (100_000, 5_000),
    (500_000, 10_000),
    (2_000_000, 20_000),
    (5_000_000, 50_000),
    (10_000_000, 100_000),
    (20_000_000, 200_000),
    (50_000_000, 500_000),
    (100_000_000, 1_000_000),
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_sale(
    lot TEXT PRIMARY KEY REFERENCES scma_item(id),
    start BIGINT NOT NULL,
    stop BIGINT NOT NULL CHECK(stop>start),
    opening BIGINT NOT NULL CHECK(opening>=1),
    status TEXT NOT NULL CHECK(status IN ('open','won','empty','expired','paid','cancelled')),
    leader TEXT,
    price BIGINT NOT NULL CHECK(price>=opening),
    bids BIGINT NOT NULL DEFAULT 0 CHECK(bids>=0),
    deadline BIGINT,
    CHECK((leader IS NULL AND bids=0) OR (leader IS NOT NULL AND bids>0)),
    CHECK((status IN ('open','empty','cancelled') AND deadline IS NULL) OR
          (status IN ('won','expired','paid') AND leader IS NOT NULL
           AND deadline IS NOT NULL AND deadline-stop IN (43200,86400)))
);
CREATE TABLE IF NOT EXISTS scma_sale_finish(
    lot TEXT PRIMARY KEY REFERENCES scma_sale(lot),
    scheduled_stop BIGINT NOT NULL,
    finished_at BIGINT NOT NULL CHECK(finished_at<scheduled_stop)
);
CREATE INDEX IF NOT EXISTS scma_sale_close ON scma_sale(status,stop);
CREATE INDEX IF NOT EXISTS scma_sale_expiry ON scma_sale(status,deadline);
CREATE INDEX IF NOT EXISTS scma_sale_owner ON scma_sale(leader,status);
CREATE TABLE IF NOT EXISTS scma_sale_offer(
    lot TEXT NOT NULL REFERENCES scma_sale(lot),
    seq BIGINT NOT NULL,
    cid TEXT NOT NULL,
    ceiling BIGINT NOT NULL CHECK(ceiling>0),
    at BIGINT NOT NULL,
    opid TEXT NOT NULL,
    version BIGINT NOT NULL,
    PRIMARY KEY(lot,seq),
    UNIQUE(cid,opid)
);
CREATE INDEX IF NOT EXISTS scma_sale_rank ON scma_sale_offer(lot,ceiling DESC,seq);
CREATE INDEX IF NOT EXISTS scma_sale_member ON scma_sale_offer(lot,cid,ceiling DESC);
CREATE TABLE IF NOT EXISTS scma_sale_batch(
    cid TEXT NOT NULL, opid TEXT NOT NULL, digest TEXT NOT NULL,
    errors TEXT NOT NULL, at BIGINT NOT NULL, PRIMARY KEY(cid,opid)
);
CREATE TABLE IF NOT EXISTS scma_sale_bid(
    lot TEXT NOT NULL REFERENCES scma_sale(lot),
    n BIGINT NOT NULL,
    cid TEXT NOT NULL,
    price BIGINT NOT NULL CHECK(price>0),
    at BIGINT NOT NULL,
    PRIMARY KEY(lot,n)
);
"""


def _old_sale_table(db):
    row = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='scma_sale'").fetchone()
    if not row:
        return None
    sql = row[0]
    if 'deadline-stopin(43200,86400)' in ''.join(sql.lower().split()):
        return None
    # Fail closed on a different schema. Never try to infer the store's columns.
    require(len(re.findall(r'\bdeadline\s*=\s*stop\s*\+\s*86400\b', sql, re.I)) == 1,
            'sale_schema')
    return sql


def migrate_deadlines(path, before_upgrade=None):
    """Allow both 12h and historical 24h deadlines without changing any data.

    SQLite needs a table rebuild to widen a CHECK. This one-use connection
    disables FK actions only during the locked rebuild. No referencing table
    is renamed. Any error, including a failed post-check, rolls back the DDL.
    """
    with closing(sqlite3.connect(path, timeout=8, isolation_level=None)) as db, db:
        if not _old_sale_table(db):
            return
        db.execute('PRAGMA synchronous=FULL')
        db.execute('PRAGMA foreign_keys=OFF')
        db.execute('PRAGMA legacy_alter_table=ON')
        db.execute('BEGIN IMMEDIATE')
        old = _old_sale_table(db)
        if not old:
            return
        if before_upgrade:
            before_upgrade(path, restore=True)
        require(db.execute('PRAGMA foreign_key_check').fetchone() is None, 'sale_reference')
        objects = db.execute("""SELECT sql FROM sqlite_master WHERE tbl_name='scma_sale'
                                AND type IN ('index','trigger') AND sql IS NOT NULL
                                ORDER BY rowid""").fetchall()
        new = re.sub(r'\bdeadline\s*=\s*stop\s*\+\s*86400\b',
                     'deadline-stop IN (43200,86400)', old, flags=re.I)
        new, replacements = re.subn(r'^CREATE TABLE\s+"?scma_sale"?\s*\(',
                                    'CREATE TABLE scma_sale_upgrade(', new, flags=re.I)
        require(replacements == 1, 'sale_schema')
        db.execute(new)
        db.execute("""INSERT INTO scma_sale_upgrade(rowid,lot,start,stop,opening,status,leader,price,bids,deadline)
                      SELECT rowid,* FROM scma_sale""")
        for a,b in [('scma_sale','scma_sale_upgrade'),('scma_sale_upgrade','scma_sale')]:
            require(db.execute(f'SELECT rowid,* FROM {a} EXCEPT SELECT rowid,* FROM {b}').fetchone() is None,
                    'sale_copy')
        db.execute('DROP TABLE scma_sale')
        db.execute('ALTER TABLE scma_sale_upgrade RENAME TO scma_sale')
        for (sql,) in objects:
            db.execute(sql)
        require(db.execute('PRAGMA foreign_key_check').fetchone() is None, 'sale_reference')
        require(db.execute('PRAGMA integrity_check').fetchall() == [('ok',)], 'sale_integrity')


def payment_hours(row):
    # Historical deadlines remain authoritative even after expiry or collection.
    return (row['deadline'] - row['stop']) // 3600 if row['deadline'] is not None else PAYMENT_HOURS


def increment(price):
    for upper, step in BANDS:
        if price < upper:
            return step
    return 2_000_000


def publish(tx, item, t):
    """Publish a saved draft. The caller flips its phase in this transaction."""
    key = item['id']
    require(isinstance(key, str) and re.fullmatch(r'[A-Za-z0-9_-]{3,48}', key), 'invalid')
    row = tx.one('SELECT * FROM scma_item WHERE id=?', key)
    require(row and row['phase'] in ('draft', 'preview'), 'locked')
    require(all(item.get(k) == row[k] for k in ('opening', 'start', 'stop')), 'changed')
    start, stop, opening = row['start'], row['stop'], row['opening']
    require(type(start) is int and type(stop) is int and t <= start < stop <= 10**10, 'time')
    require(type(opening) is int and 0 <= opening <= LIMIT, 'minimum')
    photos = json.loads(row['photos'])
    require(isinstance(photos, list) and 1 <= len(photos) <= 4 and
            all(isinstance(p, str) and re.fullmatch('[a-f0-9]{64}', p) for p in photos), 'photo_required')
    require(not tx.one('SELECT lot FROM scma_sale WHERE lot=?', key), 'duplicate')
    # A fresh listing must not reuse a unique card already in the retail queue.
    for draft in tx.do('SELECT photos FROM scma_catalog_draft'):
        require(not set(photos).intersection(json.loads(draft['photos'])),'stock_conflict')
    # scma_item keeps the advertised opening. The sale ledger stores the
    # first payable price, which must be positive even for a zero start.
    opening = opening or increment(0)
    tx.do("""INSERT INTO scma_sale(lot,start,stop,opening,status,price)
             VALUES(?,?,?,?,'open',?)""", key, start, stop, opening, opening)
    return key


def advance(tx, t):
    # A restart must never extend the payment window. Even a sweep delayed by
    # more than a day finalizes the lot and immediately expires its unpaid win.
    tx.do("""UPDATE scma_sale SET
             status=CASE WHEN leader IS NULL THEN 'empty' ELSE 'won' END,
             deadline=CASE WHEN leader IS NULL THEN NULL ELSE stop+? END
             WHERE status='open' AND stop<=?""", PAYMENT_SECONDS, t)
    tx.do("UPDATE scma_sale SET status='expired' WHERE status='won' AND deadline<=?", t)


def _people(tx, key):
    return tx.one('SELECT COUNT(DISTINCT cid) AS n FROM scma_sale_offer WHERE lot=?', key)['n']


def finish(tx, item, request, t):
    """Shorten this one live window and run the ordinary settlement atomically.

    Only the server determines who won and when. The owner must confirm
    the exact public price and activity that are still on the screen.
    """
    lot = item['id']
    require(item['phase'] == 'listed', 'changed')
    sale = tx.one("SELECT * FROM scma_sale WHERE lot=? AND status='open'", lot)
    require(sale and sale['start'] < t < sale['stop'] and sale['stop'] == item['stop'], 'changed')
    for key in ('price', 'bids', 'stop'):
        require(type(request.get(key)) is int and request[key] == sale[key], 'changed')
    require(type(request.get('participants')) is int and
            request['participants'] == _people(tx, lot), 'changed')
    tx.do("INSERT INTO scma_sale_finish(lot,scheduled_stop,finished_at) VALUES(?,?,?)",
          lot, sale['stop'], t)
    require(tx.do("""UPDATE scma_item SET stop=?,rev=rev+1,updated=?
                     WHERE id=? AND phase='listed' AND rev=? AND stop=?""",
                  t, t, lot, item['rev'], sale['stop']).rowcount == 1, 'changed')
    require(tx.do("""UPDATE scma_sale SET stop=? WHERE lot=? AND status='open'
                     AND stop=? AND bids=? AND price=?""",
                  t, lot, sale['stop'], sale['bids'], sale['price']).rowcount == 1, 'changed')
    advance(tx, t)
    return lot


def owns_result(row, cid):
    return bool(cid and row['leader'] == cid and row['status'] in ('won', 'paid', 'expired'))


def cancel(tx, id, bids, participants, t):
    """Cancel only the still-open revision reviewed by the shop owner."""
    require(type(id) is str and type(bids) is int and type(participants) is int, 'invalid')
    require(_people(tx, id) == participants, 'changed')
    require(tx.do("""UPDATE scma_sale SET status='cancelled'
                     WHERE lot=? AND status='open' AND stop>? AND bids=?""",
                  id, t, bids).rowcount == 1, 'changed')
    return id


def _own(tx, lot, cid):
    if not cid or not lot['bids']:
        return None
    row = tx.one("""SELECT ceiling FROM scma_sale_offer WHERE lot=? AND cid=?
                    ORDER BY ceiling DESC LIMIT 1""", lot['lot'], cid)
    return row['ceiling'] if row else None


def _floor(lot, cid, mine):
    if not lot['bids']:
        return lot['opening']
    if cid and cid == lot['leader']:
        # Raising your private ceiling by even one dong is allowed, and never
        # changes the amount owed unless another human places a competing bid.
        return mine + 1
    return lot['price'] + increment(lot['price'])


def _offer_key(cid, request):
    require(type(cid) is str and re.fullmatch('[1-9][0-9]{0,18}', cid), 'session', 401)
    require(isinstance(request, dict), 'invalid')
    opid = request.get('key')
    require(type(opid) is str and re.fullmatch(
        r'[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}', opid), 'invalid')
    require(type(request.get('price')) is int and 0 < request['price'] <= LIMIT, 'price')
    return opid.lower()


def _lot_version(item):
    key, version = item.get('lot'), item.get('version')
    require(type(key) is str and re.fullmatch('[A-Za-z0-9_-]{3,48}', key), 'invalid')
    require(type(version) is int and 0 <= version < 2**63, 'price')
    return key, version


def place(tx, cid, request, t, *, require_terms=False):
    """Commit one authenticated maximum, or replay the same accepted operation."""
    opid = _offer_key(cid, request)
    key, version = _lot_version(request)
    price = request['price']
    require(not tx.one('SELECT 1 FROM scma_sale_batch WHERE cid=? AND opid=?', cid, opid), 'duplicate')
    old = tx.one('SELECT lot,ceiling,version FROM scma_sale_offer WHERE cid=? AND opid=?', cid, opid)
    if old:
        require((old['lot'], old['ceiling'], old['version']) == (key, price, version), 'duplicate')
        return
    import scm_nonpayment
    require(not scm_nonpayment.blocked(tx,cid), 'auction_banned', 403)
    if require_terms:
        require(request.get('terms')==scm_nonpayment.TERMS,'terms',409)
    _apply_offer(tx, cid, request, t)
    scm_outbid.language(tx,cid,request.get('lang'))


def place_batch(tx, cid, request, now):
    """One serialized command. Remember failures as well as accepted bids.

    Replays only re-read the outcome flags. The authenticated snapshot supplies
    current positions, never another bidder's ceiling or private identifiers.
    """
    import scm_nonpayment
    opid = _offer_key(cid, request)
    require(request.get('op') == 'offerBatch' and
            request.keys() <= {'op','proof','key','terms','price','items','lang'}, 'invalid')
    require(request.get('terms') == scm_nonpayment.TERMS, 'terms')
    items = request.get('items')
    require(type(items) is list and 1 <= len(items) <= BATCH_LIMIT, 'invalid')
    seen = set()
    for item in items:
        require(type(item) is dict and item.keys() == {'lot','version'}, 'invalid')
        key, _ = _lot_version(item)
        require(key not in seen, 'invalid')
        seen.add(key)
    # Bind the entire selection in display order, independently of expiring
    # Sapo proofs. Do not persist the contact information or request body.
    spec = [request['price'], request['terms'], items]
    digest = hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
    old = tx.one('SELECT digest,errors FROM scma_sale_batch WHERE cid=? AND opid=?', cid, opid)
    if old:
        require(old['digest'] == digest, 'duplicate')
        errors = json.loads(old['errors'])
        require(len(errors) == len(items), 'service', 503)
    else:
        require(not tx.one('SELECT 1 FROM scma_sale_offer WHERE cid=? AND opid=?', cid, opid), 'duplicate')
        require(not scm_nonpayment.blocked(tx,cid), 'auction_banned', 403)
        errors = []
        for index, item in enumerate(items):
            # Internal IDs cannot collide with a client's single-offer UUID.
            entry = dict(item, price=request['price'], terms=request['terms'], key=f'batch:{opid}:{index}')
            tx.do('SAVEPOINT batch_item')
            try:
                _apply_offer(tx, cid, entry, now())
            except Stop as exc:
                if exc.reason not in ('closed','price','owner_bid','review'):
                    raise
                tx.do('ROLLBACK TO batch_item')
                errors.append(exc.reason)
            else:
                errors.append(None)
            tx.do('RELEASE batch_item')
        tx.do('INSERT INTO scma_sale_batch(cid,opid,digest,errors,at) VALUES(?,?,?,?,?)',
              cid, opid, digest, json.dumps(errors), now())
        if None in errors:
            scm_outbid.language(tx,cid,request.get('lang'))
    return [dict(lot=item['lot'],accepted=False,error=reason) if reason else
            dict(lot=item['lot'],accepted=True) for item,reason in zip(items,errors)]


def _apply_offer(tx, cid, request, t):
    """Common per-lot decision, proxy ranking and responsibility record."""
    import scm_nonpayment
    key, opid = request['lot'], request['key'].lower()
    price, version = request['price'], request['version']
    lot = tx.one("""SELECT s.* FROM scma_sale s JOIN scma_item i ON s.lot=i.id
                    WHERE s.lot=? AND i.phase='listed' AND s.status='open' AND s.start<=? AND s.stop>?""",
                 key, t, t)
    require(lot, 'closed')
    require(not tx.one('SELECT 1 FROM scma_partner_lot WHERE lot=? AND cid=?',key,cid),'owner_bid',403)
    scm_nonpayment.check_source(tx,key)
    mine = _own(tx, lot, cid)
    require(version == lot['bids'] and price >= _floor(lot, cid, mine)
            and (mine is None or price > mine), 'price')
    seq = tx.one('SELECT COALESCE(MAX(seq),0)+1 AS n FROM scma_sale_offer WHERE lot=?', key)['n']
    tx.do("""INSERT INTO scma_sale_offer(lot,seq,cid,ceiling,at,opid,version)
             VALUES(?,?,?,?,?,?,?)""", key, seq, cid, price, t, opid, version)
    scm_nonpayment.accept(tx,cid,request)
    if lot['leader'] == cid:
        return
    # Break ties by acceptance sequence, including two offers in the same second.
    # The runner-up must be a different person, not a winner's earlier maximum.
    first = tx.one("""SELECT cid,ceiling FROM scma_sale_offer WHERE lot=?
                      ORDER BY ceiling DESC,seq LIMIT 1""", key)
    second = tx.one("""SELECT ceiling FROM scma_sale_offer WHERE lot=? AND cid<>?
                       ORDER BY ceiling DESC,seq LIMIT 1""", key, first['cid'])
    standing = lot['opening']
    if second:
        other = second['ceiling']
        standing = min(first['ceiling'], other + increment(other))
    require(lot['price'] <= standing <= first['ceiling'], 'price')
    tx.do("""INSERT INTO scma_sale_bid(lot,n,cid,price,at) VALUES(?,?,?,?,?)""",
          key, lot['bids'] + 1, first['cid'], standing, t)
    require(tx.do("""UPDATE scma_sale SET leader=?,price=?,bids=bids+1
                     WHERE lot=? AND status='open' AND bids=? AND stop>?""",
                  first['cid'], standing, key, version, t).rowcount == 1, 'price')
    scm_outbid.changed(tx,lot,first['cid'],t)


def _status(row, t):
    return 'upcoming' if row['status'] == 'open' and row['start'] > t else row['status']


def public(tx, cid, t):
    """Sale cards and the authenticated winner's cart. No customer identifiers."""
    from scm_desk import photo_url
    advance(tx, t)
    # SQLite: drive the join from the indexed active/recent sales and the
    # authenticated buyer's own results, not every historical listed item.
    rows = tx.rows("""SELECT s.*,i.title,i.photos,i.opening AS advertised
                    FROM scma_sale s CROSS JOIN scma_item i
                    WHERE i.id=s.lot AND i.phase='listed' AND s.status<>'cancelled'
                      AND (s.status='open' OR (s.status='empty' AND s.stop>?)
                           OR (s.status IN ('won','paid','expired') AND s.deadline>?)
                           OR s.leader=?)
                    ORDER BY s.start DESC, s.lot""", t-DAY, t, cid)
    result = []
    for row in rows:
        key = row['lot']
        mine = _own(tx, row, cid)
        status = _status(row, t)
        winner = owns_result(row, cid)
        recent = tx.rows('SELECT cid,price,at FROM scma_sale_bid WHERE lot=? ORDER BY n DESC LIMIT 8', key)
        photos = json.loads(row['photos'])
        item = dict(id=key, title=row['title'], image=photo_url(key, photos[0]) if photos else None,
                    start=row['start'], end=row['stop'], price=row['price'] if row['bids'] else row['advertised'],
                    opening=row['advertised'],
                    step=increment(row['price']), bids=row['bids'], deposit=0, sale=True, proxy=True,
                    paymentHours=payment_hours(row),
                    status='won' if not winner and status in ('paid', 'expired') else status,
                    next=_floor(row, cid, mine),
                    recentBids=[dict(price=b['price'], at=b['at'], mine=b['cid'] == cid) for b in recent])
        if cid:
            item.update(leading=row['leader'] == cid, myMax=mine)
        if winner:
            item.update(winner=True, deadline=row['deadline'], due=row['price'], paid=status == 'paid')
        result.append(item)
    return result


def admin(tx, t):
    """Private management summary. The owner's view never exposes secret maxima."""
    advance(tx, t)
    rows = tx.rows("""SELECT s.*,f.scheduled_stop AS scheduledStop,COALESCE(tot.n,0) AS participants FROM scma_sale s
                      LEFT JOIN scma_sale_finish f ON f.lot=s.lot
                      LEFT JOIN (SELECT lot,COUNT(DISTINCT cid) AS n FROM scma_sale_offer GROUP BY lot)
                      tot ON tot.lot=s.lot""")
    result = {}
    for row in rows:
        status = _status(row, t)
        row.update(status=status, sale=True, deposit=0, proxy=True, step=increment(row['price']),
                   paymentHours=payment_hours(row),
                   due=row['price'] if status in ('won', 'paid', 'expired') else None,
                   paid=status == 'paid')
        result[row['lot']] = row
    return result


def history(tx, id):
    """Public standing prices with leader IDs, for authenticated shop staff only."""
    return tx.rows('SELECT n,cid,price,at FROM scma_sale_bid WHERE lot=? ORDER BY n DESC', id)
