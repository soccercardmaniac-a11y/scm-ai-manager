import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

# Fixed, repository-authorized, expiring price correction; no MCP write route.
def run_price_correction(client, read, one, out, fail):
    path = Path(__file__).resolve().parent / 'price_request.json'
    if not path.is_file():
        out['state'] = 'idle'
        return
    j = json.loads(path.read_text(encoding='utf-8'))
    if set(j) != {'job_id','expires_at'} or j['job_id'] != 'daka-barca-2526-original-price':
        raise fail('Unexpected price request')
    now = datetime.now(timezone.utc)
    expires = datetime.fromisoformat(j['expires_at'])
    if not 0 < (expires-now).total_seconds() <= 86400:
        out['state'] = 'expired'
        return
    pid = 100512685
    product_path = f'products/{pid}.json'
    def product():
        p = one(read(client,'GET',product_path),'product')
        vs = p.get('variants') or []
        if p.get('id') != pid or p.get('alias') != 'daka-fc-barcelona-final-whistle-box-w-2025-26' or not p.get('published_on') or len(vs) != 1 or vs[0].get('sku') != 'DAKA-BARCA-2526-W-BOX':
            raise fail('Product identity changed')
        v = vs[0]
        if type(v.get('id')) is not int or v['id'] <= 0 or Decimal(str(v['price'])) != 1160000 or 'compare_at_price' not in v:
            raise fail('Unexpected variant or sale price')
        return p, v
    p, v = product()
    vid = v['id']
    original = v['compare_at_price']
    out.update(state='checking',product_id=pid,variant_id=vid,price=1160000)
    if Decimal(str(original or 0)) != 1450000:
        # Confirm identity, sale price and compare-price immediately before write.
        p2, v2 = product()
        if v2['id'] != vid or v2['compare_at_price'] != original:
            raise fail('Variant changed during preflight')
        # Only compare_at_price is sent, never inventory, SKU, title or images.
        out['state'] = 'updating'
        r = client.put(f'https://scmgroup.mysapo.net/admin/variants/{vid}.json',
                       json={'variant':{'id':vid,'compare_at_price':1450000}})
        out['http_status'] = r.status_code
        if not 200 <= r.status_code < 300:
            raise fail(f'Variant update HTTP {r.status_code}')
    after, av = product()
    if av['id'] != vid or Decimal(str(av['compare_at_price'] or 0)) != 1450000:
        raise fail('Price readback mismatch')
    out.update(state='verified',compare_at_price=1450000,inventory=av.get('inventory_quantity'),
               inventory_before=v.get('inventory_quantity'),images=len(after.get('images') or []),
               images_unchanged=(after.get('images') == p.get('images')),
               published=True)
