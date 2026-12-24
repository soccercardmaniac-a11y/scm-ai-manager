"""A public storefront projection of active SCM auctions. Never settle a sale here."""
from contextlib import closing
from pathlib import Path
from threading import Lock
import sqlite3
import time

from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, JSONResponse, Response

import scm_categories
import scm_desk
import scm_nonpayment
from scm_identity import HOST
from scm_ledger import Tx

# Keep earlier immutable URLs working for visitors with cached templates.
CARD_SHOW = frozenset(f'{cover}-{width}.webp'
                      for cover in ('cardshow58-box', 'cardshow58-single', 'cardshow59-box',
                                    'cardshow73-single', 'cardshow73-box')
                      for width in (360, 472 if cover=='cardshow73-box' else 720))


def read_lots(db, now):
    # The guest auction snapshot advances expired sales and includes recent bids.
    # Catalog traffic must never acquire that writer lock or see bid histories.
    uri = Path(db.path).resolve().as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as con:
        con.row_factory = sqlite3.Row
        con.execute('BEGIN')
        tx = Tx(con, False)
        rows = tx.rows("""
            SELECT h.id AS number, i.id AS lot, i.title, c.category, s.stop, s.bids,
                   CASE WHEN s.bids > 0 THEN s.price ELSE i.opening END AS price,
                   r.source
              FROM scma_sale s JOIN scma_item i ON i.id=s.lot
              JOIN scma_share h ON h.lot=i.id
              LEFT JOIN scma_category c ON c.lot=i.id
              LEFT JOIN scma_relist r ON r.child=i.id
             WHERE s.status='open' AND i.phase='listed' AND s.start<=? AND s.stop>?
               AND h.id BETWEEN 1 AND ?
             ORDER BY s.stop,h.id
        """, now, now, scm_desk.SHARE_LIMIT - scm_desk.SHARE_OFFSET - 1)
        result = []
        for row in rows:
            category = row['category'] or scm_categories.infer(row['title'])
            if category not in ('single', 'box', 'pack', 'supplies'):
                continue
            if row['source'] and scm_nonpayment.conflict(tx, row['lot']):
                continue
            code = scm_desk.SHARE_OFFSET + row['number']
            result.append(dict(shareCode=code, title=row['title'], category=category,
                               image=f'{scm_desk.SERVICE}/share/{code}.jpg',
                               price=row['price'], bids=row['bids'], end=row['stop']))
        return result


def install(mcp, engine):
    headers = {'Vary': 'Origin', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'}
    public = {**headers, 'Access-Control-Allow-Origin': HOST}
    lock = Lock()
    cached_db = cached = None

    def snapshot():
        nonlocal cached_db, cached
        with lock:
            db = engine.db
            if not db or not db.bid_mode or not db.live:
                cached_db = cached = None
                return dict(now=int(time.time()), lots=[])
            # Collapse concurrent reads into a single projection per DB clock second.
            now = db.now()
            if db is not cached_db or cached['now'] != now:
                cached = dict(now=now, lots=read_lots(db, now))
                cached_db = db
            return cached

    @mcp.custom_route('/scm/auction/featured.json', methods=['GET'])
    async def featured(request):
        if request.headers.get('origin') not in (None, HOST):
            return Response(status_code=403, headers=headers)
        try:
            return JSONResponse(await run_in_threadpool(snapshot), headers=public)
        except Exception:
            return JSONResponse({'error': 'service'}, status_code=503, headers=public)

    @mcp.custom_route('/scm/auction/spotlight.jpg', methods=['GET', 'HEAD'])
    async def spotlight(request):
        # Fixed store artwork, independent of the original sale's public window.
        return FileResponse(scm_desk.ROOT / 'auction' / 'mn15-front.jpg', media_type='image/jpeg',
                            headers={'Cache-Control': 'public, max-age=86400',
                                     'X-Content-Type-Options': 'nosniff',
                                     'Content-Security-Policy': "default-src 'none'"})

    @mcp.custom_route('/scm/auction/show/{asset}', methods=['GET', 'HEAD'])
    async def show(request):
        # Only the four prepared, metadata-free product views are public.
        name = request.path_params['asset']
        if name not in CARD_SHOW:
            return Response(status_code=404, headers=headers)
        return FileResponse(scm_desk.ROOT / 'storefront' / name, media_type='image/webp',
                            headers={'Cache-Control': 'public, max-age=31536000, immutable',
                                     'X-Content-Type-Options': 'nosniff',
                                     'Content-Security-Policy': "default-src 'none'"})
