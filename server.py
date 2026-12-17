import base64
import hashlib
import os
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit
import time
from datetime import datetime, timezone
from decimal import Decimal
import httpx
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from starlette.responses import JSONResponse

SHOP = 'https://scmgroup.mysapo.net'
KEY = os.environ.get('SAPO_API_KEY', '')
SECRET = os.environ.get('SAPO_API_SECRET', '')
CATEGORIES = [{'name': 'PRE-ORDER', 'alias': 'pre-order', 'description': 'SCM Hobby Store – PRE-ORDER'}, {'name': 'NEW ARRIVALS', 'alias': 'new-arrivals', 'description': 'SCM Hobby Store – NEW ARRIVALS'}, {'name': 'BOX & PACK', 'alias': 'box-pack', 'description': 'SCM Hobby Store – BOX & PACK'}, {'name': 'FOOTBALL CARDS', 'alias': 'football-cards', 'description': 'SCM Hobby Store – FOOTBALL CARDS'}, {'name': 'BASKETBALL CARDS', 'alias': 'basketball-cards', 'description': 'SCM Hobby Store – BASKETBALL CARDS'}, {'name': 'OTHER SPORTS', 'alias': 'other-sports', 'description': 'SCM Hobby Store – OTHER SPORTS'}, {'name': 'NON-SPORTS CARDS', 'alias': 'non-sports-cards', 'description': 'SCM Hobby Store – NON-SPORTS CARDS'}, {'name': 'SINGLE CARDS', 'alias': 'single-cards', 'description': 'SCM Hobby Store – SINGLE CARDS'}, {'name': 'AUTOGRAPH', 'alias': 'autograph', 'description': 'SCM Hobby Store – AUTOGRAPH'}, {'name': 'NUMBERED', 'alias': 'numbered', 'description': 'SCM Hobby Store – NUMBERED'}, {'name': 'PATCH & RELIC', 'alias': 'patch-relic', 'description': 'SCM Hobby Store – PATCH & RELIC'}, {'name': 'BASE & INSERT', 'alias': 'base-insert', 'description': 'SCM Hobby Store – BASE & INSERT'}, {'name': 'GRADED CARDS', 'alias': 'graded-cards', 'description': 'SCM Hobby Store – GRADED CARDS'}, {'name': 'SCM EXCLUSIVE', 'alias': 'scm-exclusive', 'description': 'SCM Hobby Store – SCM EXCLUSIVE'}, {'name': 'SLABAY', 'alias': 'slabay', 'description': 'SCM Hobby Store – SLABAY'}, {'name': 'BOWYS', 'alias': 'bowys', 'description': 'SCM Hobby Store – BOWYS'}, {'name': 'SCM ORIGINAL PRODUCTS', 'alias': 'scm-original-products', 'description': 'SCM Hobby Store – SCM ORIGINAL PRODUCTS'}, {'name': 'ACCESSORIES', 'alias': 'accessories', 'description': 'SCM Hobby Store – ACCESSORIES'}, {'name': 'SLEEVES', 'alias': 'sleeves', 'description': 'SCM Hobby Store – SLEEVES'}, {'name': 'TOPLOADERS', 'alias': 'toploaders', 'description': 'SCM Hobby Store – TOPLOADERS'}, {'name': 'MAGNETIC HOLDERS', 'alias': 'magnetic-holders', 'description': 'SCM Hobby Store – MAGNETIC HOLDERS'}, {'name': 'SLAB ACCESSORIES', 'alias': 'slab-accessories', 'description': 'SCM Hobby Store – SLAB ACCESSORIES'}, {'name': 'STORAGE & DISPLAY', 'alias': 'storage-display', 'description': 'SCM Hobby Store – STORAGE & DISPLAY'}, {'name': 'SALE', 'alias': 'sale', 'description': 'SCM Hobby Store – SALE'}]
SKU = 'DAKA-BARCA-2627-BOX'
ALIAS = 'daka-fc-barcelona-2026-27-pre-order-box'
NAME = 'DAKA FC Barcelona 2026/27 - Pre-order Box'
status = {'products': 'not_checked', 'themes': 'not_checked'}
job = {'state': 'not_run', 'collections_created': 0, 'collections_reused': 0,
       'product': 'not_run', 'image_uploaded': False, 'links_verified': 0}
mcp = FastMCP('SCM AI Manager', host='0.0.0.0',
              port=int(os.environ.get('PORT', '10000')),
              stateless_http=True, json_response=True)

class JobError(Exception):
    pass

def api(client, method, path, payload=None, params=None):
    # All destinations and methods are fixed by the deployment code, never MCP inputs.
    time.sleep(0.4)
    try:
        r = client.request(method, SHOP + '/admin/' + path,
                           json=payload, params=params)
    except httpx.HTTPError:
        raise JobError(f'{method} {path}: transport failure; inspect admin before retrying') from None
    if not 200 <= r.status_code < 300:
        fields = []
        if r.status_code == 422:
            try:
                errors = r.json().get('errors', {})
                if isinstance(errors,dict):
                    fields = [k for k in errors if k in ('src','attachment','file','filename','image','name','base','position','collection_id','product_id','asset','value','alias')]
            except (AttributeError,ValueError):
                pass
        raise JobError(f'{method} {path}: HTTP {r.status_code} ' + ' '.join(fields))
    try:
        result = r.json()
    except ValueError:
        raise JobError(f'{method} {path}: invalid JSON') from None
    if not isinstance(result, dict):
        raise JobError('Unexpected API response')
    return result

def one(result, key):
    obj = result.get(key)
    if not isinstance(obj, dict) or not obj.get('id'):
        raise JobError(f'Unexpected {key} response')
    return obj

def listing(client, resource, **filters):
    out, seen = [], set()
    for page in range(1, 201):
        rows = api(client, 'GET', resource + '.json',
                   params={'limit': 100, 'page': page, **filters}).get(resource)
        if not isinstance(rows, list):
            raise JobError(f'Invalid list: {resource}')
        if not rows:
            return out
        for row in rows:
            if not isinstance(row, dict) or not row.get('id') or row['id'] in seen:
                raise JobError(f'Pagination ambiguity: {resource}; no guessing')
            seen.add(row['id'])
            out.append(row)
    raise JobError(f'Pagination cap: {resource}')

def norm(s):
    return str(s or '').strip().casefold()

def daka_match(p):
    n = norm(p.get('name'))
    return (norm(p.get('alias')) == ALIAS or n == norm(NAME) or
            any(norm(v.get('sku')) == norm(SKU) for v in p.get('variants', [])) or
            ('daka' in n and any(x in n for x in ('barca','barça','barcelona')) and
             any(x in n for x in ('2026','26/27','26-27'))))

def valid_variant(p, price):
    vs = p.get('variants') or []
    if len(vs) != 1 or p.get('alias') != ALIAS or p.get('name') != NAME:
        return False
    v = vs[0]
    try:
        return (v.get('sku') == SKU and Decimal(str(v['price'])) == Decimal(price)
                and int(v['inventory_quantity']) == 10 and int(v['grams']) == 200
                and v.get('requires_shipping') is True
                and v.get('inventory_management') == 'bizweb'
                and v.get('inventory_policy') == 'deny')
    except (ValueError, KeyError, TypeError, ArithmeticError):
        return False

PID = 100249666
PRICE = 199000
ROOT = Path(__file__).resolve().parent
PUBLIC = 'https://raw.githubusercontent.com/soccercardmaniac-a11y/scm-ai-manager/96de5e349c06b133587426160caadd7d2cf9fa69/media/'
THEME_KEYS = ['layouts/theme.bwt','templates/index.bwt','snippets/header.bwt','snippets/footer.bwt',
              'snippets/site-nav.bwt','snippets/header_style.bwt','templates/product.bwt',
              'templates/collection.bwt','templates/cart.bwt','configs/settings_data.json',
              'snippets/product_grid_office.bwt','snippets/footer_script.bwt','templates/search.bwt']
theme_info = {}

def digest(value):
    return hashlib.sha256(value.replace('\r\n','\n').lstrip('\ufeff').rstrip('\r\n').encode()).hexdigest()

def get_asset(client, tid, key):
    a = api(client,'GET',f'themes/{tid}/assets.json',params={'theme_id':tid,'key':key}).get('asset',{})
    if a.get('key') != key or not isinstance(a.get('value'),str):
        raise JobError('Asset unavailable: '+key)
    return a['value']

def inspect_store(client):
    themes = api(client,'GET','themes.json')['themes']
    theme_info['roles'] = {str(t['id']):t.get('role') for t in themes if t.get('role')=='main' or t['id'] in (1189901,1190063)}
    for tid in (1190063,1189901):
        if str(tid) in theme_info['roles']:
            info = theme_info[str(tid)] = {}
            for key in THEME_KEYS:
                info[key] = digest(get_asset(client,tid,key))[:14]

def read_daka(client):
    p = one(api(client,'GET',f'products/{PID}.json'), 'product')
    if p['id']!=PID or p.get('alias')!=ALIAS or p.get('name')!=NAME or not any(v.get('sku')==SKU for v in p.get('variants',[])):
        raise JobError('DAKA identity changed')
    return p

def gallery(client):
    path = f'products/{PID}/images.json'
    def check():
        rows = api(client,'GET',path,params={'limit':100}).get('images')
        if not isinstance(rows,list) or len(rows)>20:
            raise JobError('Review existing gallery')
        rows.sort(key=lambda x:int(x['position']))
        for i,img in enumerate(rows):
            name = urlsplit(img.get('src') or '').path.split('/')[-1].lower()
            if not img.get('id') or img.get('product_id',PID)!=PID or int(img['position'])!=i+1 or not name.startswith(f'scmbarca26{i:02d}.'):
                raise JobError(f'Unexpected existing image at {i+1}. No replacement made')
        if len(set(x['id'] for x in rows))!=len(rows):
            raise JobError('Non-unique image IDs')
        job['verified_count']=len(rows)
        return len(rows)

    for i in range(check(),20):
        fn = f'scmbarca26{i:02d}.jpg'
        data = (ROOT/'media'/fn).read_bytes()
        if not data.startswith(b'\xff\xd8') or not data.endswith(b'\xff\xd9') or len(data)>1000000:
            raise JobError('Invalid image file')
        for mode in ('src','attachment'):
            image = {'src':PUBLIC+fn} if mode=='src' else {'attachment':base64.b64encode(data).decode(),'filename':fn}
            failure = None
            try:
                api(client,'POST',path,{'image':image})
            except JobError as exc:
                failure=str(exc)
            count = check()
            if count==i+1:
                job['upload_method']=mode
                break
            if count!=i or not failure or 'HTTP 422' not in failure or mode=='attachment':
                raise JobError(failure or 'Upload uncertain, check gallery')
            job['src_error']=failure
    job['image_uploaded']=check()==20

def run_catalog(client):
    p = read_daka(client)
    if p.get('published_on') or 'scm-daka-launch-completed' in str(p.get('tags')):
        job['product']='already_published_or_launch_completed'
        return
    if (os.getenv('SCM_DAKA_PRICE','').strip() or '199000') != str(PRICE) or not valid_variant(p,PRICE):
        raise JobError('Draft variant mismatch')
    job['product']='draft_verified'
    custom = listing(client,'custom_collections')
    mapping = {}
    for cat in CATEGORIES:
        matches = [x for x in custom if x.get('alias')==cat['alias'] and norm(x.get('name'))==norm(cat['name'])]
        if len(matches)!=1:
            raise JobError('Verify collection '+cat['alias'])
        mapping[cat['alias']] = matches[0]['id']
    job['collections_reused']=len(mapping)
    gallery(client)
    pid = PID
    for alias in ('pre-order','box-pack','football-cards'):
        cid = mapping[alias]
        def linked():
            return any(x.get('product_id') == pid and x.get('collection_id') == cid for x in listing(client,'collects',product_id=pid,collection_id=cid))
        if not linked():
            one(api(client,'POST','collects.json',{'collect':{'product_id':pid,'collection_id':cid}}), 'collect')
        if not linked():
            raise JobError('Verify association '+alias)
        job['links_verified'] += 1
    p=read_daka(client)
    if not valid_variant(p, PRICE) or p.get('published_on') or not job['image_uploaded'] or job['links_verified']!=3:
        raise JobError('Listing changed or incomplete')
    tags = str(p.get('tags') or '').strip()
    new_tags = (tags + ', ' if tags else '') + 'scm-daka-launch-completed'
    api(client,'PUT',f'products/{pid}.json',{'product':{'id':pid,'published_on':datetime.now(timezone.utc).isoformat(timespec='seconds'),'tags':new_tags}})
    p=read_daka(client)
    if not p.get('published_on') or not valid_variant(p,PRICE):
        raise JobError('Publication check needed')
    job['product']='published_verified'

def startup():
    if not KEY or not SECRET:
        status.update(products='missing_credentials',themes='missing_credentials')
        return
    with httpx.Client(auth=(KEY,SECRET), timeout=25, follow_redirects=False, trust_env=False) as client:
        for resource in ('products','themes'):
            try:
                r = api(client,'GET',resource+'.json',params={'limit':1} if resource=='products' else None)
                status[resource] = 'ok' if isinstance(r.get(resource),list) else 'unexpected_response'
            except JobError:
                status[resource] = 'failed'
        if os.environ.get('SCM_CATALOG_APPLY', 'YES') != 'YES':
            return
        if not all(v=='ok' for v in status.values()):
            job['state']='blocked_connection'
            return
        job['state']='running'
        try:
            run_catalog(client)
            job['state']='completed'
        except JobError as exc:
            job['state']='stopped_check_logs'
            job['error'] = str(exc)
            print('CATALOG STOP:', str(exc), flush=True)
        except Exception as exc:
            job['state']='stopped_check_logs'
            job['error'] = type(exc).__name__
            print('CATALOG STOP:', type(exc).__name__, flush=True)
        print('SCM CATALOG RESULT:', job, flush=True)
        try:
            inspect_store(client)
        except Exception as exc:
            theme_info['error']=str(exc) if isinstance(exc,JobError) else type(exc).__name__

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def check_connection() -> dict:
    """Read SCM connection and fixed catalog deployment status. Does not modify data."""
    return {'system':'SCM AI Manager','status':'connected','mode':'scm_gallery_4',
            'sapo_connected':all(v=='ok' for v in status.values()),'checks':status.copy(),
            'write_enabled':False,'catalog_job':job.copy(),'themes':theme_info.copy()}

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def test_product_action() -> dict:
    """Compatibility simulation only. No actual write."""
    return {'status':'success','simulation':True,'product':'SCM Test Product','inventory':10,'weight_grams':200}

@mcp.custom_route('/health',methods=['GET'])
async def health(request):
    return JSONResponse({'status':'ok'})

if __name__=='__main__':
    Thread(target=startup, daemon=True).start()
    mcp.run(transport='streamable-http')

