"""Bidder contact per signed Sapo ID, independent of the sign-in method.

Only an account with a missing/invalid Sapo address needs a local contact.
This is a contact address, never proof of mailbox control or a login credential.
"""
from collections import OrderedDict
import re
from threading import Lock, Event

import httpx

from scm_evidence import canonical_id
from scm_identity import require

SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_bid_email(
 cid TEXT PRIMARY KEY, email TEXT NOT NULL, created BIGINT NOT NULL);
"""

_cache_guard = Lock()
_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')
_LOCAL = re.compile(r"[a-zA-Z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-zA-Z0-9!#$%&'*+/=?^_`{|}~-]+)*")


def normalized(value):
    if type(value) is not str or len(value) > 254:
        return None
    value = value.strip(' ')
    local, _, domain = value.partition('@')
    if len(local) > 64 or not _LOCAL.fullmatch(local) or not domain.isascii():
        return None
    labels = domain.lower().split('.')
    if len(labels) < 2 or any(not _LABEL.fullmatch(part) for part in labels):
        return None
    if len(labels[-1]) < 2 or labels[-1].isdigit():
        return None
    return local + '@' + domain.lower()


def _state(source, email=None):
    masked = ''
    if email:
        local, domain = email.split('@')
        masked = local[:1] + '•••@' + domain[:1] + '•••.' + domain.rsplit('.', 1)[1]
    return dict(required=True, present=bool(email), masked=masked, source=source)


def _remote(engine, cid):
    # Do not hold the write lock across Sapo requests. Cache only a masked
    # status per ID, so a three-second view poll doesn't hammer the shop API.
    db = engine.db
    now = db.now()
    with _cache_guard:
        if not hasattr(db, '_email_states'):
            db._email_states = OrderedDict()
            db._email_pending = {}
        cache = db._email_states
        previous = cache.get(cid)
        if previous and previous[0] <= now < previous[1]:
            return previous[2].copy()
        pending = db._email_pending.get(cid)
        if not pending:
            db._email_pending[cid] = Event()
    # A concurrent offer may overlap a background refresh. Join its lookup
    # without holding the cache guard or a database transaction.
    if pending:
        if pending.wait(4):
            with _cache_guard:
                hit = cache.get(cid)
                if hit and hit[0] <= db.now() < hit[1]:
                    return hit[2].copy()
        return _state('unavailable')
    result = _state('unavailable')
    try:
        path = 'customers/' + cid + '.json'
        with engine.provider.client() as client:
            try:
                obj = engine.provider.read(client, path, fields='id,email')['customer']
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code not in (400, 422):
                    raise
                obj = engine.provider.read(client, path)['customer']
        if canonical_id(obj.get('id')) == cid:
            email = normalized(obj.get('email'))
            result = _state('sapo', email) if email else _state('missing')
    except Exception:
        # An unsuccessful customer lookup must never become an assertion
        # that a Sapo profile has no address. Never log provider bodies.
        pass
    finally:
        with _cache_guard:
            done = db._email_pending.pop(cid)
            ttl = 5 if result['source'] == 'unavailable' else 45
            cache[cid] = (now, now + ttl, result.copy())
            done.set()
            cache.move_to_end(cid)
            if len(cache) > 2048:
                cache.popitem(last=False)
    return result


def _stored(tx, cid):
    row = tx.one('SELECT email FROM scma_bid_email WHERE cid=?', cid)
    return normalized(row['email']) if row else None


def status(engine, cid):
    require(canonical_id(cid) == cid and cid, 'session', 401)
    result = _remote(engine, cid)
    if result['source'] == 'missing':
        with engine.db.tx() as tx:
            fallback = _stored(tx, cid)
        if fallback:
            return _state('auction', fallback)
    return result


def save(engine, cid, value):
    email = normalized(value)
    require(email, 'email_invalid', 400)
    current = status(engine, cid)
    require(current['source'] != 'unavailable', 'email_unavailable', 503)
    if not current['present']:
        with engine.db.tx() as tx:
            # A retried request or concurrent tab cannot replace a contact.
            tx.do('INSERT OR IGNORE INTO scma_bid_email(cid,email,created) VALUES(?,?,?)',
                  cid, email, engine.db.now())
            saved = _stored(tx, cid)
            require(saved, 'email_unavailable', 503)
            current = _state('auction', saved)
    return dict(verified=True, now=engine.db.now(), email=current)


def required(engine, cid):
    result = status(engine, cid)
    require(result['source'] != 'unavailable', 'email_unavailable', 503)
    require(result['present'], 'email_required', 403)
    return result


def owner_contact(tx, cid, result):
    """The caller first verifies staff access and this bidder's participation."""
    email = normalized(result.get('email'))
    if email:
        result.update(email=email, emailSource='sapo')
    else:
        fallback = _stored(tx, cid)
        result.update(email=fallback or '', emailSource='auction' if fallback else 'missing')
    row = tx.one('SELECT phone FROM scma_phone WHERE cid=?', cid)
    original = result.get('phone')
    if row:
        if original and original != row['phone']:
            result['sapoPhone'] = original
        result.update(verifiedPhone=row['phone'], phone=row['phone'], phoneSource='verified')
    else:
        result['phoneSource'] = 'sapo' if original else 'missing'
