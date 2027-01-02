"""Separate, moderated grading photos. Only approved media have a public URL."""
import base64
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import time

from scm_identity import Stop, is_manager, require

LIMIT = 180000
SIDES = ('front', 'back')
VERSION = re.compile('[a-f0-9]{32}')
ACCOUNT = re.compile('[1-9][0-9]{0,18}')
MEDIA = re.compile(r'([a-f0-9]{32})-(front|back)\.jpg')
STAFF = ('photo_card', 'photo_submit')
ADMIN = ('photo_status', 'photo_grant', 'photo_decline', 'photo_revoke',
         'photo_review', 'photo_approve', 'photo_reject', 'photo_remove')


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _identity(card):
    # An image also shows the grade. Hide it if any detail printed on the slab changes.
    return _digest(json.dumps(card, sort_keys=True, separators=(',', ':')).encode())


def _version(pair):
    token = pair.get('version')
    require(type(token) is str and VERSION.fullmatch(token), 'disk', 503)
    return token


def _decode(row):
    if not row:
        return None, None
    return tuple(json.loads(row[k]) if row[k] else None for k in ('waiting', 'approved'))


def _approved_sides(pair):
    # An owner import can explicitly declare a single front. Never infer this
    # from a missing file, an incomplete pair, or a camera submission.
    single = pair.get('front_only', False)
    require(type(single) is bool and ('back' in pair) != single, 'disk', 503)
    sides = ('front',) if single else SIDES
    require(all(isinstance(pair.get(k), str) and re.fullmatch('[a-f0-9]{64}', pair[k])
                for k in sides), 'disk', 503)
    return sides


def _side(data):
    from scm_desk import safe_jpeg
    require(type(data) is str and len(data) <= (LIMIT//3)*4, 'photo_bytes', 413)
    raw = safe_jpeg(data)
    require(len(raw) <= LIMIT, 'photo_bytes', 413)
    return raw


class Photos:
    """The caller verifies fresh Sapo proofs. Never accept an acting ID from a payload."""
    def __init__(self, registry):
        self.registry = registry
        self.db = registry.db
        self.ready = False
        if not self.db or self.db.pg:
            return
        try:
            self.root = Path(self.db.path).parent/'scm-grading-media'
            self.root.mkdir(exist_ok=True, mode=0o700)
            require(self.root.is_dir() and not self.root.is_symlink(), 'disk', 503)
            self.uri = Path(self.db.path).resolve().as_uri()+'?mode=ro'
            with registry.lock, self.db.tx() as tx:
                tx.do("""CREATE TABLE IF NOT EXISTS scmg_photo_access(
                    cid TEXT PRIMARY KEY, state TEXT NOT NULL CHECK(state IN ('applicant','staff')),
                    updated INTEGER NOT NULL)""")
                tx.do("""CREATE TABLE IF NOT EXISTS scmg_photo_pairs(
                    code TEXT PRIMARY KEY, revision TEXT NOT NULL, waiting TEXT, approved TEXT)""")
                # Only our random filenames. A power failure can interrupt cleanup between
                # committing the index and deleting a displaced pair, or leave a partial upload.
                retained = {_version(p) for row in tx.rows('SELECT * FROM scmg_photo_pairs')
                            for p in _decode(row) if p}
                for path in self.root.iterdir():
                    m = MEDIA.fullmatch(path.name)
                    if m and m[1] not in retained and not path.is_symlink() and path.is_file():
                        self._unlink(path)
            self.ready = True
        except (OSError, sqlite3.Error, Stop, TypeError, AttributeError, ValueError):
            # A media directory issue must not take down the public grade register.
            self.ready = False

    def _read_one(self, sql, arg):
        # Anonymous lookups must not acquire the auction ledger's write lock.
        with closing(sqlite3.connect(self.uri, uri=True, timeout=1)) as db:
            db.row_factory = sqlite3.Row
            return db.execute(sql, (arg,)).fetchone()

    def role(self, cid):
        if not self.ready or type(cid) is not str or not ACCOUNT.fullmatch(cid):
            return False
        try:
            return bool(self._read_one("SELECT 1 FROM scmg_photo_access WHERE cid=? AND state='staff'",cid))
        except sqlite3.Error:
            return False

    def _path(self, pair, side):
        require(side in SIDES and not self.root.is_symlink(), 'disk', 503)
        return self.root/(_version(pair)+'-'+side+'.jpg')

    @staticmethod
    def _unlink(path):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass  # No longer addressable, recovered by the next startup sweep.

    def _store(self, card, actor, data, created):
        images = {k:_side(data.get(k)) for k in SIDES}
        require(images['front'] != images['back'], 'duplicate_photo')
        db_bytes = Path(self.db.path).stat().st_size
        reserve = max(128*1024**2, db_bytes*3+48*1024**2)
        require(shutil.disk_usage(self.root).free > reserve+2*LIMIT, 'disk', 503)
        pair = dict(version=secrets.token_hex(16), identity=_identity(card), by=actor, time=int(time.time()))
        for side, raw in images.items():
            path = self._path(pair,side)
            pair[side] = _digest(raw)
            with path.open('xb') as out:
                created.append(path)
                out.write(raw)
                out.flush()
                os.fsync(out.fileno())
        fd = os.open(self.root, os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        return pair

    def _bytes(self, pair, side):
        path = self._path(pair, side)
        require(not path.is_symlink() and path.is_file(), 'disk', 503)
        from scm_desk import IMAGE_LIMIT
        limit = IMAGE_LIMIT if pair.get('source')=='stock' else LIMIT
        with path.open('rb') as f:
            raw = f.read(limit+1)
        require(len(raw) <= limit and _digest(raw) == pair[side], 'disk', 503)
        return raw

    def _published(self, code):
        if not self.ready or type(code) is not str or len(code)>14:
            return None
        card = (self.registry.cards or {}).get(code)
        if not card:
            return None
        row = self._read_one('SELECT approved FROM scmg_photo_pairs WHERE code=?',code)
        if not row or not row['approved']:
            return None
        return self._approved(card,row['approved'])

    def _approved(self, card, approved):
        pair = json.loads(approved)
        if pair['identity'] != _identity(card):
            return None
        for side in _approved_sides(pair):
            path = self._path(pair,side)
            if path.is_symlink() or not path.is_file():
                return None
        return pair

    def public_versions(self, codes):
        """One read-only query for the gallery, with the same visibility checks as lookup."""
        if not self.ready or not codes:
            return {}
        with self.registry.lock:
            try:
                params = ','.join('?' for _ in codes)
                with closing(sqlite3.connect(self.uri,uri=True,timeout=1)) as db:
                    rows = db.execute('SELECT code,approved FROM scmg_photo_pairs '
                                      f'WHERE approved IS NOT NULL AND code IN ({params})',codes).fetchall()
            except sqlite3.Error:
                return {}
            result = {}
            for code, approved in rows:
                try:
                    pair = self._approved(self.registry.cards[code],approved)
                    if pair:
                        result[code] = _version(pair)
                except (Stop, OSError, ValueError, KeyError, TypeError, AttributeError):
                    continue
            return result

    def public_info(self, code):
        """Return the version and its front-only flag from a single approved record."""
        try:
            with self.registry.lock:
                pair = self._published(code)
                if pair:
                    return _version(pair), pair.get('front_only') is True
        except (Stop, OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError):
            pass
        return '', False

    def public(self, code):
        return self.public_info(code)[0]

    def read(self, code, version, side):
        require(side in SIDES and type(version) is str and VERSION.fullmatch(version),'not_found',404)
        with self.registry.lock:
            pair = self._published(code)
            require(pair and _version(pair)==version and side in pair,'not_found',404)
            return self._bytes(pair,side)

    def _status(self, tx):
        users = tx.rows('SELECT cid,state FROM scmg_photo_access ORDER BY updated,cid')
        queue, obsolete, published = [], [], []
        for row in tx.rows('SELECT * FROM scmg_photo_pairs WHERE waiting IS NOT NULL OR approved IS NOT NULL'):
            waiting, approved = _decode(row)
            card = self.registry.cards.get(row['code'])
            identity = _identity(card)
            ref = dict(code=row['code'], revision=self._revision(row,identity))
            if waiting:
                queue.append(dict(**ref, player=(card or {}).get('player',''), grade=(card or {}).get('grade',''),
                                  by=waiting['by'], time=waiting['time'], stale=waiting['identity']!=identity))
            if approved:
                if identity == approved['identity']:
                    published.append(ref)
                else:
                    obsolete.append(ref)
        queue.sort(key=lambda q:(q['time'],q['code']))
        return dict(staff=[u['cid'] for u in users if u['state']=='staff'],
                    applicants=[u['cid'] for u in users if u['state']=='applicant'],
                    queue=queue, obsolete=obsolete, published=published, count=len(published))

    @staticmethod
    def _revision(row, identity):
        return _digest((identity+':'+(row['revision'] if row else '')).encode())

    def _act(self, tx, cid, data, created, discard):
        op = data.get('op')
        require(op in (*STAFF, *ADMIN, 'photo_request'), 'invalid', 400)
        owner = is_manager(self.registry.secret,cid)
        now = int(time.time())
        if op == 'photo_request':
            if not owner:
                tx.do("INSERT OR IGNORE INTO scmg_photo_access VALUES(?,'applicant',?)", cid, now)
            return dict(ok=True,cid=cid)
        if not owner:
            require(op in STAFF and tx.one("SELECT 1 FROM scmg_photo_access WHERE cid=? AND state='staff'",cid),
                    'forbidden',403)
        if op == 'photo_status':
            return self._status(tx)
        if op in ('photo_grant','photo_decline','photo_revoke'):
            target = data.get('cid')
            require(type(target) is str and ACCOUNT.fullmatch(target) and
                    not is_manager(self.registry.secret,target), 'invalid',400)
            if op=='photo_grant':
                result = tx.do("UPDATE scmg_photo_access SET state='staff',updated=? WHERE cid=? AND state='applicant'",
                               now,target)
                require(result.rowcount==1,'photo_request')
            else:
                state = 'staff' if op=='photo_revoke' else 'applicant'
                require(tx.do('DELETE FROM scmg_photo_access WHERE cid=? AND state=?',target,state).rowcount==1,
                        'conflict')
            return dict(ok=True)

        from scm_grading import code
        cert = code(data.get('code'),lookup=True)
        require(cert,'invalid',400)
        card = self.registry.cards.get(cert)
        row = tx.one('SELECT * FROM scmg_photo_pairs WHERE code=?',cert)
        waiting, approved = _decode(row)
        identity = _identity(card)
        revision = self._revision(row,identity)
        require(card or (owner and (waiting or approved) and op in ('photo_review','photo_reject','photo_remove')),
                'not_found',404)
        if op in ('photo_card','photo_review'):
            result = dict(card=card or {'code':cert,'player':'','series':'','grade':'','rating':'','insert':''},
                          revision=revision,pending=bool(waiting),published=bool(approved))
            if op=='photo_review':
                target = waiting or approved
                require(target,'not_found',404)
                result.update(stale=target['identity']!=identity,by=target['by'],time=target['time'])
                for side in (SIDES if waiting else _approved_sides(target)):
                    result[side] = base64.b64encode(self._bytes(target,side)).decode('ascii')
            return result

        require(data.get('revision')==revision,'conflict')
        if op=='photo_submit':
            require(not waiting,'pending')
            waiting = self._store(card,cid,data,created)
        elif op=='photo_approve':
            require(waiting and waiting['identity']==identity,'conflict')
            for side in SIDES:
                self._bytes(waiting,side)
            if approved:
                discard.append(approved)
            approved,waiting = waiting,None
            approved.update(reviewer=cid,reviewed=now)
        elif op=='photo_reject':
            require(waiting,'conflict')
            discard.append(waiting)
            waiting = None
        elif op=='photo_remove':
            require(approved,'conflict')
            discard.append(approved)
            approved = None
        tx.do('INSERT OR REPLACE INTO scmg_photo_pairs(code,revision,waiting,approved) VALUES(?,?,?,?)',
              cert,secrets.token_hex(16),json.dumps(waiting) if waiting else None,
              json.dumps(approved) if approved else None)
        return dict(ok=True)

    def manage(self,cid,data):
        require(type(cid) is str and ACCOUNT.fullmatch(cid),'session',401)
        require(type(data) is dict,'invalid',400)
        require(self.ready,'disk',503)
        with self.registry.lock:
            require(self.registry.cards is not None,'service',503)
            created,discard = [],[]
            try:
                with self.db.tx() as tx:
                    result = self._act(tx,cid,data,created,discard)
            except BaseException as exc:
                for path in created:
                    self._unlink(path)
                if isinstance(exc,OSError):
                    raise Stop('disk',503) from exc
                raise
            for pair in discard:
                for side in SIDES:
                    self._unlink(self._path(pair,side))
            return result
