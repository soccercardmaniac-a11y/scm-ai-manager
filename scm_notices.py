"""Customer inbox. Resolve current ownership at read time. Only acknowledgements
are stored here, so a changed assignment never leaves a cached private message."""
import hashlib
import json
import re
import time
from pathlib import Path

from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response

import scm_identity as auth
from scm_identity import HOST, require, Stop

LIMIT = 200
WINDOW = 90 * 86400
DIR = Path(__file__).with_name('storefront')
DEST = re.compile(r'/(?:account(?:/orders|#scm-offers(?:-inbox)?|#scm-vault|#scm-saved(?:-[0-9]{1,13})?)?|cart(?:#scm-wins)?|dau-gia(?:\?(?:page=[0-9]{1,12}|kho=1))?)')
SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_notice_read(
 cid TEXT NOT NULL, event_id INTEGER NOT NULL, event_at INTEGER NOT NULL,
 PRIMARY KEY(cid,event_id)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS scma_notice_retention ON scma_notice_read(event_at);
"""


def observe(engine, batch):
    # Isolate this projection from checkout, QR expiry, shipping and receipts.
    try:
        import scm_notice_orders
        if engine.db and engine.db.desk and batch:
            scm_notice_orders.observe(engine.db, batch)
            engine.info['notice_orders'] = 'ready'
    except Exception:
        if isinstance(getattr(engine, 'info', None), dict):
            engine.info['notice_orders'] = 'retry'


def _event_id(cid, key):
    # Stable, account-specific, JSON-safe integer. Never used for authentication.
    return int(hashlib.sha256((cid + ':' + key).encode()).hexdigest()[:13], 16)


def events(tx, cid, now, owner=False):
    import scm_notice_orders as orders
    import scm_notice_bids as bids
    since = now - WINDOW
    source = [*orders.collect(tx, cid, since), *bids.collect(tx, cid, since, now, owner=owner)]
    import scm_collector,scm_vault
    # A temporary discovery outage must not interrupt order and bid notices.
    try:
        source.extend(scm_collector.events(tx,cid,now))
        source.extend(scm_vault.events(tx,cid,since,owner=owner))
    except Exception as exc:
        print('SCM collector notices unavailable',type(exc).__name__,flush=True)
    found = {}
    for event in source:
        if not since <= event['at'] <= now:
            continue
        eid = _event_id(cid, event['key'])
        dest = event['target']
        found[eid] = dict(id=eid, at=event['at'], kind=event['kind'],
                          title=event['title'][:150], body=event['body'][:420],
                          target=dest if DEST.fullmatch(dest) else '/account')
    return sorted(found.values(), key=lambda item: item['at'], reverse=True)[:LIMIT]


def handle(secret, engine, data):
    require(type(data) is dict and type(data.get('proof')) is dict, 'session', 401)
    op = data.get('op')
    require(op in ('count', 'list', 'read', 'coupons') and
            set(data) == ({'op', 'proof', 'ids'} if op == 'read' else {'op', 'proof'}), 'invalid', 400)
    cid = auth.verify(data['proof'], secret, time.time())
    if op == 'coupons':
        from scm_my_coupons import list_mine
        auth.throttle('coupons:' + cid, 15)
        return list_mine(engine, cid)
    auth.throttle('notices:' + cid, 60)
    ids = data.get('ids', [])
    if op == 'read':
        require(type(ids) is list and 1 <= len(ids) <= LIMIT and
                all(type(n) is int and 0 <= n < 2**52 for n in ids), 'invalid', 400)
        ids = set(ids)
    db = engine.db
    require(db and db.desk and db.bid_mode, 'service', 503)
    with db.tx() as tx:
        now = db.now()
        rows = events(tx, cid, now, owner=auth.is_manager(secret, cid))
        seen = {r['event_id'] for r in tx.rows(
            'SELECT event_id FROM scma_notice_read WHERE cid=? AND event_at>=?', cid, now - WINDOW)}
        if op == 'read':
            # The browser sends just the IDs in its snapshot. Messages arriving
            # after "mark all" was pressed must remain unread.
            tx.do('DELETE FROM scma_notice_read WHERE event_at<?', now - WINDOW)
            for item in rows:
                eid = item['id']
                if eid in ids and eid not in seen:
                    tx.do('INSERT OR IGNORE INTO scma_notice_read VALUES(?,?,?)', cid, eid, item['at'])
                    seen.add(eid)
        for item in rows:
            item['read'] = item['id'] in seen
        result = dict(unread=sum(not item['read'] for item in rows))
        if op != 'count':
            result['items'] = rows
        return result


def install(mcp, secret, engine):
    headers = {'Cache-Control':'private, no-store, max-age=0', 'Vary':'Origin',
               'Access-Control-Allow-Origin':HOST, 'Access-Control-Allow-Methods':'POST, OPTIONS',
               'Access-Control-Allow-Headers':'content-type', 'Access-Control-Max-Age':'120',
               'X-Content-Type-Options':'nosniff', 'Referrer-Policy':'no-referrer'}

    @mcp.custom_route('/scm/notices.js', methods=['GET'])
    async def notice_script(request):
        # One public module, one request, no account data.
        return Response((DIR/'notice-panel.js').read_bytes() + b'\n;\n' + (DIR/'notices.js').read_bytes()
                        + b'\n;\n' + (DIR/'my-coupons.js').read_bytes(),
                        headers={'Access-Control-Allow-Origin': HOST, 'Cache-Control':'public, max-age=60',
                                 'X-Content-Type-Options':'nosniff'}, media_type='text/javascript')

    @mcp.custom_route('/scm/notices', methods=['POST', 'OPTIONS'])
    async def notices_api(request):
        try:
            require(request.headers.get('origin') == HOST, 'forbidden', 403)
            if request.method == 'OPTIONS':
                return Response(status_code=204, headers=headers)
            require(request.headers.get('content-type','').split(';')[0].strip().lower() == 'application/json',
                    'invalid', 415)
            body = bytearray()
            async for chunk in request.stream():
                require(len(body) + len(chunk) <= 5120, 'invalid', 413)
                body.extend(chunk)
            try:
                data = json.loads(body)
            except (ValueError, RecursionError):
                raise Stop('invalid', 400)
            return JSONResponse(await run_in_threadpool(handle, secret, engine, data), headers=headers)
        except Stop as exc:
            return JSONResponse(dict(error=exc.reason), status_code=exc.status, headers=headers)
        except Exception:
            return JSONResponse(dict(error='service'), status_code=503, headers=headers)
