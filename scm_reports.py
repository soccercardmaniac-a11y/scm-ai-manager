"""Public, read-only SCM reports. Never accept sale evidence from the storefront."""
from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta, timezone
import ipaddress
import json
from pathlib import Path
import re
import sqlite3
import threading
import time
import unicodedata

from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response

import scm_categories
import scm_grading
import scm_identity as auth
from scm_evidence import canonical_id, instant, vnd
from scm_identity import Stop, require
from scm_retail_filter import _private, _reserved_product
from scm_winpay import paid_group_ok

VN = timezone(timedelta(hours=7))
PAGE = 10
MAX_AGE = 900
ORDER_PAGES = 2
ORDER_LIMIT = 100
_sales = None
_FLAG = re.compile(r'\b(?:test|testing|dummy|sandbox|đơn thử|thử nghiệm|offer|chốt giá|trả giá|'
                   r'phí ship|phí vận chuyển|phí giao hàng|đặt cọc|nạp ví|thanh toán riêng|'
                   r'scmo[a-f0-9]{24}|scm[-_](?:offer|pay|hold|topup|deposit|stack)[-_])', re.I)


def _search(value):
    text = unicodedata.normalize('NFKD', value.casefold()).translate(
        str.maketrans({'đ':'d', 'ø':'o', 'ł':'l'}))
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return ' '.join(re.findall(r'[^\W_]+', text))


def _terms(query):
    require(type(query) is str and len(query) <= 160 and
            not any(unicodedata.category(c) in ('Cc','Cf','Cs') for c in query), 'invalid', 400)
    tokens = _search(query).split()
    require(not query.strip() or tokens, 'invalid', 400)
    return tokens


def _page(rows, page, updated):
    require(type(page) is int and 0 <= page < 2000, 'invalid', 400)
    return dict(items=rows[page*PAGE:(page+1)*PAGE], total=len(rows), updated=updated)


def _parallel(insert):
    # Normalize individual copy numbers only. Preserve the run, colour, card
    # code, seasons and ambiguous short numbers such as 24/25.
    def replace(m):
        n, run = int(m[1]), int(m[2])
        if not 0 < n <= run or (not m[0].startswith('#') and
                (1900 <= n <= 2100 or len(m[1]) == len(m[2]) == 2 and n+1 == run)):
            return m[0]
        return '/'+m[2]
    return re.sub(r'(?<![\w/])#?(\d{1,4})\s*/\s*(\d{1,5})(?![\w/])', replace, insert)


class Population:
    """Index a single published grading revision. Search normalization is never a join key."""
    def __init__(self):
        self.lock = threading.Lock()
        self.token = None

    def _index(self, registry):
        require(registry is not None, 'service', 503)
        with self.lock:
            with registry.lock:
                require(registry.cards is not None, 'service', 503)
                token = (registry.revision, registry.version)
                if self.token == token:
                    return self.snapshot
                cards = registry.cards
                blocked = set(registry.hidden).union(registry.pending)
                updated = registry.updated
            groups, certs = {}, {}
            for cert, card in cards.items():
                if cert in blocked:
                    continue
                fields = (card['player'], card['series'], _parallel(card['insert']))
                key = tuple(unicodedata.normalize('NFC', value).casefold() for value in fields)
                if key not in groups:
                    groups[key] = dict(player=fields[0], series=fields[1], insert=fields[2],
                                       total=0, grades=Counter())
                row = groups[key]
                row['total'] += 1
                row['grades'][card['grade']] += 1
                certs[cert] = (row, card['grade'])
            index = []
            for row in groups.values():
                row['grades'] = dict(sorted(row['grades'].items(), key=lambda item:float(item[0]), reverse=True))
                index.append((_search(' '.join((row['player'], row['series'], row['insert']))), row))
            index.sort(key=lambda pair: (-pair[1]['total'], pair[0]))
            self.snapshot = (certs, index, updated)
            self.token = token
            return self.snapshot

    def query(self, registry, data):
        if set(data) == {'kind','code'}:
            cert = scm_grading.code(data['code'], lookup=True)
            require(cert, 'invalid', 400)
            certs, _, updated = self._index(registry)
            if cert not in certs:
                return dict(items=[], total=0, updated=updated)
            row, grade = certs[cert]
            return dict(items=[dict(row, grade=grade, same=row['grades'][grade],
                                    higher=sum(n for g,n in row['grades'].items() if float(g)>float(grade)))],
                        total=1, updated=updated)
        require(set(data) == {'kind','q','page'}, 'invalid', 400)
        tokens = _terms(data['q'])
        _, index, updated = self._index(registry)
        return _page([r for title,r in index if all(t in title for t in tokens)], data['page'], updated)


def _flag(value):
    if type(value) is list:
        return any(isinstance(v,str) and _FLAG.search(v) for v in value)
    return isinstance(value, str) and _FLAG.search(unicodedata.normalize('NFKC',value))


def _public_title(value):
    if not isinstance(value,str) or not value.strip() or _flag(value) or _private(value):
        return False
    return len(value)<=220 and not re.search(r'[@<>]|https?:|www\.|(?:\d[ .()-]?){9}|'
        r'\b(?:sđt|email|zalo|khách hàng|mã khách|scgr\d+|sgcr\d+)\b', value, re.I)


def _excluded(record):
    return (any(record.get(k) for k in ('test','cancelled_on','cancelled_at','cancel_reason',
            'refunds','returns','returned_quantity','refunded_quantity','discount_allocations',
            'gift_card','is_gift','discount_codes','_offer_tag','_offer_conflict','edited_on')) or
            any(vnd(record.get(k) or 0) != 0 for k in
                ('total_discount','total_refunded','total_outstanding','total_discounts')) or
            any(_flag(record.get(k)) for k in
                ('note','tags','sku','name','product_title','title','variant_title','product_type')))


def _sale_lines(tx, order, catalog, skus, now):
    """Return only canonical listing titles, day and verified gross item prices."""
    oid = canonical_id(order.get('id'))
    created = instant(order.get('created_on'))
    if (not oid or not 0 < created <= now or order.get('financial_status') != 'paid'
            or order.get('source_name') != 'web' or order.get('currency') != 'VND'
            or order.get('cancelled_on', True) is not None or _excluded(order)
            or vnd(order.get('total_discounts')) != 0
            or order.get('discount_codes') not in (None,[])
            or order.get('status') in ('cancelled','canceled','voided','refunded','returned')):
        return []
    if order.get('paid_on') and not created <= instant(order['paid_on']) <= now:
        return []
    lines, shipping = order.get('line_items'), order.get('shipping_lines')
    if (type(lines) is not list or not 1 <= len(lines) <= 100
            or type(shipping) is not list or len(shipping)!=1 or type(shipping[0]) is not dict
            or vnd(shipping[0].get('price')) < 0):
        return []
    if tx.one("""SELECT 1 FROM scma_buy_offer WHERE oid=?
            UNION ALL SELECT 1 FROM scma_void_order WHERE oid=?
            UNION ALL SELECT 1 FROM scma_qr_test WHERE oid=?
            UNION ALL SELECT 1 FROM scma_intent WHERE oid=?
            UNION ALL SELECT 1 FROM scma_shipment WHERE oid=?
            UNION ALL SELECT 1 FROM scma_notice_step WHERE oid=? AND stage IN
                ('refunded','cancelled','partial_refund') LIMIT 1""", *(oid,)*6):
        return []
    if not paid_group_ok(tx,oid,order):
        return []
    day = datetime.fromtimestamp(created,VN).date().isoformat()
    seen, ids, results, subtotal = set(), set(), [], 0
    for line in lines:
        if type(line) is not dict or _excluded(line) or line.get('requires_shipping') is not True:
            return []
        pid, vid = canonical_id(line.get('product_id')), canonical_id(line.get('variant_id'))
        price, qty, sku = vnd(line.get('price')), line.get('quantity'), line.get('sku')
        if (not pid or not vid or vid in seen or price <= 0 or type(qty) is not int or qty <= 0
                or line.get('order_id') is not None and canonical_id(line['order_id']) != oid):
            return []
        if 'id' in line:
            lid = canonical_id(line['id'])
            if not lid or lid in ids:
                return []
            ids.add(lid)
        subtotal += price * qty
        seen.add(vid)
        if type(sku) is str and re.fullmatch(r'SCM-WIN-[A-F0-9]{24}',sku):
            item = tx.one("""SELECT i.title, c.category FROM scma_winpay w
                JOIN scma_sale s ON s.lot=w.lot AND s.leader=w.cid AND s.status='paid'
                JOIN scma_item i ON i.id=w.lot AND i.phase='listed'
                JOIN scma_win_receipt r ON r.oid=? AND r.match_state='matched' AND r.total=?
                LEFT JOIN scma_category c ON c.lot=i.id
                WHERE w.variant=? AND w.pid=? AND w.sku=? AND w.state='paid'
                  AND (w.oid=r.oid OR w.oid=r.oid||':'||w.lot) AND s.price=?""",
                oid,vnd(order.get('total_price')),vid,pid,sku,price)
            if not item or qty != 1:
                return []
            title, channel = item['title'], 'auction'
            category = item['category'] or scm_categories.infer(title)
            if category == 'other' and not item['category']:
                from scm_discovery import attributes
                meta = attributes(title)
                if meta['player'] and meta['brand'] and meta['season']:
                    category = 'single'
            if category != 'single':
                continue
        else:
            if _reserved_product(tx,pid,vid) or any(_private(line.get(k)) for k in
                    ('sku','name','title','product_title','product_type','variant_title','handle','alias')):
                return []
            if pid not in catalog:
                continue
            title, channel = catalog[pid], 'retail'
            if (not sku or skus.get(pid,{}).get(vid) != sku or qty != 1
                    or ' '.join(str(line.get('product_title') or line.get('title') or line.get('name') or '').split())
                        != ' '.join(title.split())):
                continue
        if _public_title(title):
            results.append(dict(title=title, channel=channel, price=price, date=day))
    if subtotal + vnd(shipping[0]['price']) != vnd(order.get('total_price')):
        return []
    return results


def _collect(db, orders, products, skus, now):
    from scm_ledger import Tx
    catalog = {str(p['id']):p['title'] for p in products if p.get('single')}
    counts = Counter(canonical_id(o.get('id')) for o in orders if type(o) is dict)
    rows = []
    uri = Path(db.path).resolve().as_uri()+'?mode=ro'
    with closing(sqlite3.connect(uri,uri=True,timeout=1)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA query_only=ON')
        tx = Tx(conn,False)
        for order in orders:
            if type(order) is not dict or counts[canonical_id(order.get('id'))] != 1:
                continue
            # One coherent read per order. No network requests or writes while reading.
            conn.execute('BEGIN')
            try:
                rows.extend(_sale_lines(tx, order, catalog, skus, now))
            finally:
                conn.rollback()
    rows.sort(key=lambda r:r['date'],reverse=True)
    return tuple((_search(row['title']),row) for row in rows)


def refresh(engine):
    """Called by the catalog worker only. Withdraw stale prices on any read failure."""
    global _sales
    try:
        import scm_discovery
        require(engine.db and not engine.db.pg, 'service', 503)
        products, skus = scm_discovery.catalog(), scm_discovery.single_skus()
        require(products and skus, 'service', 503)
        orders = []
        with engine.provider.client() as c:
            for page in range(1, ORDER_PAGES+1):
                batch = engine.provider.read(c,'orders.json',limit=ORDER_LIMIT,page=page)['orders']
                require(type(batch) is list and len(batch)<=ORDER_LIMIT, 'service', 503)
                orders.extend(batch)
                if len(batch)<ORDER_LIMIT:
                    break
        now = int(time.time())
        _sales = (_collect(engine.db,orders,products,skus,now), now)
        return True
    except Exception:
        _sales = None
        raise Stop('service',503) from None


def sales(data):
    require(set(data)=={'kind','q','page','channel'} and data['channel'] in ('','auction','retail'),
            'invalid', 400)
    tokens = _terms(data['q'])
    snapshot = _sales
    require(snapshot and 0 <= time.time()-snapshot[1] <= MAX_AGE, 'service', 503)
    index, updated = snapshot
    return _page([row for text,row in index if (not data['channel'] or row['channel']==data['channel'])
                  and all(t in text for t in tokens)], data['page'], updated)


def install(mcp, engine):
    population = Population()

    def query(data):
        require(type(data) is dict and data.get('kind') in ('population','sales'), 'invalid', 400)
        if data['kind']=='sales':
            return sales(data)
        return population.query(getattr(engine,'grade_registry',None),data)

    @mcp.custom_route('/scm/reports', methods=['POST','OPTIONS'])
    async def reports(request):
        headers = scm_grading.CORS
        if request.headers.get('origin') != auth.HOST:
            return Response(status_code=403,headers=headers)
        if request.method=='OPTIONS':
            return Response(status_code=204,headers=headers)
        try:
            peer=request.headers.get('x-forwarded-for','').split(',')[-1].strip() or (
                request.client.host if request.client else '')
            try: peer=str(ipaddress.ip_address(peer))
            except ValueError: peer='other'
            auth.throttle('reports:'+peer,60)
            require(not request.url.query and request.headers.get('content-type','').split(';')[0]
                    .strip().lower()=='application/json', 'invalid', 415)
            length=request.headers.get('content-length','')
            require(length.isdecimal() and 0<int(length)<=1024, 'invalid', 413)
            body=bytearray()
            async for chunk in request.stream():
                require(len(body)+len(chunk)<=1024,'invalid',413)
                body.extend(chunk)
            require(len(body)==int(length),'invalid',400)
            return JSONResponse(await run_in_threadpool(query,json.loads(body)),headers=headers)
        except (ValueError,UnicodeError,RecursionError):
            return JSONResponse({'error':'invalid'},status_code=400,headers=headers)
        except Stop as exc:
            return JSONResponse({'error':exc.reason},status_code=exc.status,headers=headers)
        except Exception:
            return JSONResponse({'error':'service'},status_code=503,headers=headers)
