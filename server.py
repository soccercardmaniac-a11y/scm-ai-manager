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
from starlette.responses import JSONResponse, HTMLResponse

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
    if method!='GET':raise JobError('This release is read-only')
    # Background theme verification shares the Sapo quota with checkout.
    # Retry only a rate-limited read. Never replay a write or an ambiguous error.
    delay = 0.6
    for attempt in range(4):
        time.sleep(delay)
        try:
            r = client.request(method, SHOP + '/admin/' + path,
                               json=payload, params=params)
        except httpx.HTTPError:
            raise JobError(f'{method} {path}: transport failure; inspect admin before retrying') from None
        if r.status_code != 429 or attempt == 3:
            break
        hint = r.headers.get('Retry-After', '').strip()
        delay = 3 * 2**attempt
        if hint:
            try:
                wait = float(hint)
            except ValueError:
                from email.utils import parsedate_to_datetime
                try:
                    wait = parsedate_to_datetime(hint).timestamp() - time.time()
                except (ValueError, TypeError, OverflowError, OSError):
                    break
            if not wait <= 60:
                break
            delay = max(delay, wait)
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

PID = 100249666
PRICE = 199000
ROOT = Path(__file__).resolve().parent
theme_info = {}
new_catalog = {'state':'not_started'}
stock_display = {'state':'not_started'}
toploader_display = {'state':'not_started'}
payment_pilot = {'mode':'read_only','auto_cancel':False,'countdown_live':False,'order_api':'not_checked','order_count_api':'not_checked','order_minimal_api':'not_checked','transaction_api':'not_checked','provider_expiry':'unverified'}


def digest(value):
    return hashlib.sha256(value.replace('\r\n','\n').lstrip('\ufeff').rstrip('\r\n').encode()).hexdigest()

def get_asset(client, tid, key):
    a = api(client,'GET',f'themes/{tid}/assets.json',params={'theme_id':tid,'key':key}).get('asset',{})
    if a.get('key') != key or not isinstance(a.get('value'),str):
        raise JobError('Asset unavailable: '+key)
    return a['value']


def title_change(value, reverse=False):
    import re
    opening = "{% if template == 'index' %}SCM Hobby Store{% else %}"
    closing = "{% endif %}"
    matches = list(re.finditer(r'<title\b[^>]*>(.*?)</title\s*>', value, flags=re.I|re.S))
    if len(matches) != 1:
        raise JobError('Expected exactly one title tag')
    m = matches[0]
    body = m.group(1)
    if reverse:
        if not body.startswith(opening) or not body.endswith(closing):
            raise JobError('Title marker not found')
        replacement = body[len(opening):-len(closing)]
    else:
        if 'page_title' not in body or opening in body:
            raise JobError('Unexpected title template; no write')
        replacement = opening + body + closing
    return value[:m.start(1)] + replacement + value[m.end(1):]

def title_adjustment_verified(value, expected):
    try:
        return digest(title_change(value, reverse=True)) == expected
    except JobError:
        return False

def update_home_title(client):
    import json
    report = theme_info['home_title'] = {'state':'checking','theme_id':1190063,'title':'SCM Hobby Store'}
    key = 'layouts/theme.bwt'
    expected = json.loads((ROOT/'scm_v2.json').read_text(encoding='utf-8'))['targets'][key]
    themes = api(client,'GET','themes.json')['themes']
    if [str(t['id']) for t in themes if t.get('role')=='main'] != ['1190063']:
        raise JobError('Active theme changed; no write')
    original = get_asset(client,1190063,key)
    from scm_social import original as without_social
    if title_adjustment_verified(without_social(original),expected):
        report['state']='already_verified'
        return
    if digest(original) != expected:
        raise JobError('Layout differs from known release; no write')
    updated = title_change(original)
    if get_asset(client,1190063,key) != original:
        raise JobError('Layout changed during check; no write')
    # Fixed owner-requested change only. No publicly callable write tools.
    response = client.put(SHOP+'/admin/themes/1190063/assets.json',
                          json={'asset':{'key':key,'value':updated}})
    report['http_status']=response.status_code
    actual = get_asset(client,1190063,key)
    if digest(actual) != digest(updated):
        raise JobError('Title readback did not match; inspect layout before retry')
    report['state']='updated_verified'
    print('SCM HOME TITLE VERIFIED',flush=True)


def inspect_store(client):
    from stock_display import stock_verified
    from auction_release import verified_nav
    from scm_storefront import known
    import json
    meta=json.loads((ROOT/'scm_v2.json').read_text(encoding='utf-8'))
    themes=api(client,'GET','themes.json')['themes']
    theme_info['roles']={str(t['id']):t.get('role') for t in themes if t.get('role')=='main' or t['id'] in (1189901,1190063)}
    report=theme_info['deployment']={'state':'verifying','verified':0,'different':[]}
    if theme_info['roles'].get('1190063')!='main':
        report['state']='different_theme'
        return
    for key,expected in meta['targets'].items():
        value = get_asset(client,1190063,key)
        if key==scm_lixi_home.INDEX:
            value=scm_home_auth.original(value)
            value=scm_lixi_home.original(value)
        if key=='layouts/theme.bwt':
            import scm_social
            value=scm_social.original(value)
        if key=='templates/cart.bwt':
            from scm_store_actions import original
            value=original(key,value.replace('\r\n','\n'))
        if digest(value)==expected or (key=='layouts/theme.bwt' and title_adjustment_verified(value,expected)) or stock_verified(key,value,expected,digest) or verified_nav(key,value,expected,digest) or known(key,value) or scm_grading_theme.known(key,value) or scm_offer_theme.known(key,value,expected) or scm_shop106.known(key,value) or scm_notice_theme.known(key,value):
            report['verified']+=1
        else:
            report['different'].append(key)
    report['state']='live_verified' if not report['different'] else 'changed_since_release'

def read_daka(client):
    p = one(api(client,'GET',f'products/{PID}.json'), 'product')
    if p['id']!=PID or p.get('alias')!=ALIAS or p.get('name')!=NAME or not any(v.get('sku')==SKU for v in p.get('variants',[])):
        raise JobError('DAKA identity changed')
    return p

def audit(client):
    p = read_daka(client)
    job['listing_image_count']=len(p.get('images') or [])
    job['product']='still_published' if p.get('published_on') else 'preorder_closed'
    job['price_verified']=bool(p['variants'] and Decimal(str(p['variants'][0]['price']))==PRICE)
    rows = api(client,'GET',f'products/{PID}/images.json',params={'limit':100})['images']
    rows.sort(key=lambda x:int(x['position']))
    job['verified_count']=sum(1 for i,img in enumerate(rows) if img.get('id') and int(img['position'])==i+1 and urlsplit(img['src']).path.split('/')[-1].lower().startswith(f'scmbarca26{i:02d}.'))
    job['cdn_count']=sum(1 for r in rows if 'dktcdn.net/' in r.get('src','') or 'sapocdn.net/' in r.get('src','') or 'sapofiles.net/' in r.get('src',''))
    job['image_uploaded']=len(rows)==job['verified_count']==20
    custom = listing(client,'custom_collections')
    mapping = {}
    for cat in CATEGORIES:
        matches = [x for x in custom if x.get('alias')==cat['alias'] and norm(x.get('name'))==norm(cat['name'])]
        if len(matches)!=1:
            raise JobError('Verify collection '+cat['alias'])
        mapping[cat['alias']] = matches[0]['id']
    job['collections_reused']=len(mapping)
    links = listing(client,'collects',product_id=PID)
    job['links_verified']=sum(any(x['product_id']==PID and x['collection_id']==mapping[key] for x in links) for key in ('pre-order','box-pack','football-cards'))
    job['state']='verified' if job['product']=='preorder_closed' and job['links_verified']==3 and job['image_uploaded'] else 'review'
    theme_info['stocked_groups']=[item['alias'] for item in custom if item.get('alias') in mapping and item.get('products_count')]
    theme_info['published_count']=api(client,'GET','products/count.json',params={'published_status':'published'}).get('count')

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
        if not all(v=='ok' for v in status.values()):
            job['state']='blocked_connection'
            return
        try:
            from stock_display import run_stock_display
            run_stock_display(client, api, get_asset, digest, stock_display, JobError)
        except Exception as exc:
            stock_display.update(state='stopped',error=str(exc) if isinstance(exc,JobError) else type(exc).__name__)
        print('SCM STOCK DISPLAY:',stock_display,flush=True)
        try:
            from stock_display import run_toploader_display
            run_toploader_display(client, api, get_asset, digest, toploader_display, JobError)
        except Exception as exc:
            toploader_display.update(state='stopped',error=str(exc) if isinstance(exc,JobError) else type(exc).__name__)
        print('SCM TOPLOADER DISPLAY:',toploader_display,flush=True)
        # Repository-authorized, expiring job only; public MCP still read-only.
        try:
            from catalog_job import run_catalog_job
            run_catalog_job(client, api, listing, one, new_catalog, JobError)
        except JobError as exc:
            new_catalog.update(state='stopped',error=str(exc))
        except Exception as exc:
            new_catalog.update(state='stopped',error=type(exc).__name__)
        print('SCM NEW CATALOG:',new_catalog,flush=True)
        import scm_storefront
        scm_storefront.run(client,api,get_asset,read_daka,theme_info)
        if theme_info.get('grading',{}).get('state')=='ready':
            scm_grading_theme.run(client,api,get_asset,theme_info)
        scm_offers.preflight(auction_engine)
        scm_offer_theme.run(client,api,get_asset,theme_info)
        scm_shop106.run(client,api,get_asset,theme_info)
        scm_notice_theme.run(client,api,get_asset,theme_info,auction_engine)
        scm_lixi_home.run(client,api,get_asset,theme_info)
        scm_home_auth.run(client,api,get_asset,theme_info)
        scm_collector_theme.run(client,api,get_asset,theme_info,auction_engine)
        job['state']='running'
        try:
            audit(client)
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
            update_home_title(client)
        except Exception as exc:
            theme_info.setdefault('home_title',{})['state']='stopped'
            theme_info['home_title']['error']=str(exc) if isinstance(exc,JobError) else type(exc).__name__
        try:
            inspect_store(client)
        except Exception as exc:
            theme_info['error']=str(exc) if isinstance(exc,JobError) else type(exc).__name__

def run_payment_probe():
    from payment_timeout_pilot import probe
    if not KEY or not SECRET:
        payment_pilot.update(order_api='missing_credentials')
        return
    with httpx.Client(auth=(KEY,SECRET), timeout=25, follow_redirects=False, trust_env=False) as client:
        report=probe(client,api)
    # Expose connectivity only; no order counts, references or buyer information.
    payment_pilot.update({k:report[k] for k in ('mode','auto_cancel','countdown_live','order_api','order_count_api','order_minimal_api','transaction_api','provider_expiry')})

@mcp.custom_route('/payment-timeout-preview',methods=['GET'])
async def payment_timeout_preview(request):
    return HTMLResponse((ROOT/'payment_timeout_preview.html').read_text(encoding='utf-8'),
                        headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def check_connection() -> dict:
    """Compact SCM health. Sapo and background service states only."""
    return scm_mcp.connection(status,theme_info)

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def test_product_action() -> dict:
    """Compatibility simulation only. No actual write."""
    return {'status':'success','simulation':True,'product':'SCM Test Product','inventory':10,'weight_grams':200}

@mcp.custom_route('/health',methods=['GET'])
async def health(request):
    return JSONResponse({'status':'ok'})

import scm_identity,scm_portal,scm_ledger,scm_hold,scm_desk,logging
logging.getLogger("httpx").setLevel(logging.WARNING)
auction_status=theme_info['auction_release']={'tag':'scm-bid-58b','state':'starting','money':False,'mode':'member_registration','member_storage':'not_checked'}
import scm_sms_preflight
# Free sandbox verification for a newly configured project, never a live OTP.
if os.getenv('SCM_EOTP_ENABLED')!='1':
    auction_status['sms_sandbox']=scm_sms_preflight.probe()
else:
    auction_status['sms_sandbox']='not_requested_live'
auction_engine=scm_ledger.Engine(KEY,SECRET,auction_status)
scm_identity.install(mcp, KEY, SECRET, auction_status, auction_engine)
scm_desk.install(mcp,SECRET,auction_engine,auction_status)
import scm_grading,scm_grading_theme
auction_engine.grade_registry=scm_grading.install(mcp,SECRET,auction_engine,theme_info)
import scm_featured
scm_featured.install(mcp,auction_engine)
import scm_offers,scm_offer_theme
import scm_shop106,scm_notices,scm_notice_theme
scm_notices.install(mcp,SECRET,auction_engine)
import scm_collector,scm_collector_theme
scm_collector.install(mcp,SECRET,auction_engine)
import scm_lixi_home
import scm_home_auth
scm_lixi_home.install(mcp)
scm_offers.install(mcp,SECRET,auction_engine)
import scm_mcp
scm_mcp.install(mcp,auction_engine,SECRET)
def check_auction_support():
    scm_portal.start(KEY,SECRET,api,get_asset,auction_status)
    if auction_status['state']=='live_verified':
        try:
            import scm_listing_revision
            auction_status['listing_copy']=scm_listing_revision.publish(auction_engine)
        except Exception as exc:
            auction_status['listing_copy']=type(exc).__name__
        with httpx.Client(auth=(KEY,SECRET),timeout=22,follow_redirects=False,trust_env=False) as c:
            import scm_social
            scm_social.publish(c,api,get_asset,auction_status,auction_engine,title_adjustment_verified)
            scm_hold.run(c,api,listing,auction_status)
            from scm_store_actions import run
            run(c,api,get_asset,auction_status)
            try:
                import scm_register
                scm_register.provision(c,api,get_asset,auction_status)
            except Exception as error:
                auction_status['store_signup']=error.reason if isinstance(error,scm_identity.Stop) else type(error).__name__
            try:
                from scm_sms_setup import policy_pages
                pages=api(c,'GET','pages.json',params={'limit':100})['pages']
                auction_status['public_policies']=policy_pages(pages if len(pages)<100 else listing(c,'pages'))
            except Exception:
                auction_status['public_policies']='unavailable'
        try:
            import scm_partner_catalog
            auction_status['partners']=scm_partner_catalog.preflight(auction_engine.provider)
        except Exception:
            auction_status['partners']={'state':'unavailable'}
        try:
            time.sleep(3)
            from scm_qr import sample
            cap=sample(auction_engine.provider)
            auction_status['qr_capabilities']=cap
            auction_status['qr_metadata']='verified_retail_receipt' if any(s.get('verified') for s in cap['signals']) else cap['result']
        except httpx.HTTPStatusError as err:
            auction_status['qr_metadata']='http_'+str(err.response.status_code)
        except Exception as err:
            auction_status['qr_metadata']='unavailable_'+type(err).__name__

if __name__=='__main__':
    Thread(target=startup, daemon=True).start()
    Thread(target=run_payment_probe, daemon=True).start()
    Thread(target=check_auction_support, daemon=True).start()
    Thread(target=auction_engine.run, daemon=True).start()
    mcp.run(transport='streamable-http')

