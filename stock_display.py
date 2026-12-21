"""Repository-authorized bounded update to existing active SCM theme."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DETAIL = "\n<!-- SCM STOCK DETAIL -->\n<div class=\"scm-stock-detail\" style=\"margin:10px 0 14px;font-size:14px;line-height:1.6;color:#193a58;\">\n{% for scm_v in product.variants %}\n{% if scm_v.inventory_management == 'bizweb' %}\n<div>{% if product.variants.size > 1 %}{{ scm_v.title | escape }} · {% endif %}<strong>Tồn kho: {% if scm_v.inventory_quantity > 0 %}{{ scm_v.inventory_quantity }}{% else %}0{% endif %}</strong>{% if scm_v.inventory_quantity <= 0 and scm_v.available == false %} – Hết hàng{% endif %}</div>\n{% elsif product.variants.size > 1 %}\n<div>{{ scm_v.title | escape }} · {% if scm_v.available %}Có thể đặt hàng{% else %}Hết hàng{% endif %}</div>\n{% endif %}\n{% endfor %}\n</div>\n<!-- /SCM STOCK DETAIL -->\n"
TILE = "\n<!-- SCM STOCK TILE -->\n{% assign scm_total = 0 %}{% assign scm_all_tracked = true %}\n{% for scm_v in product.variants %}{% if scm_v.inventory_management == 'bizweb' %}{% if scm_v.inventory_quantity > 0 %}{% assign scm_total = scm_total | plus: scm_v.inventory_quantity %}{% endif %}{% else %}{% assign scm_all_tracked = false %}{% endif %}{% endfor %}\n{% if scm_all_tracked and product.variants.size > 0 %}<div class=\"scm-stock-tile\" style=\"margin:6px 0 0;font-size:13px;color:#52637b;\">Tồn kho: <strong>{{ scm_total }}</strong></div>{% endif %}\n<!-- /SCM STOCK TILE -->\n"
KEYS = ('templates/product.bwt','snippets/scm26-detail.bwt','snippets/scm26-tile.bwt')

def block(key):
    return TILE if key == KEYS[2] else DETAIL

def stock_verified(key, value, expected, digest):
    if key not in KEYS: return False
    value=remove_toploader_style(key,value)
    b=block(key)
    return value.count(b)==1 and digest(value.replace(b,'',1))==expected

def add_stock(key, value, fail):
    b=block(key)
    if key == KEYS[0]:
        matches=list(re.finditer(r'<h1\b[^>]*\btitle-product\b[^>]*>.*?</h1\s*>',value,re.I|re.S))
        if len(matches)!=1: raise fail('Expected unique generic product title')
        i=matches[0].end()
    elif key == KEYS[1]:
        marker='<div class="s-stats">'
        if value.count(marker)!=1: raise fail('Expected unique product stats')
        i=value.index(marker)
    else:
        marker='</div></div>\n</a></article>'
        if value.count(marker)!=1: raise fail('Expected unique card price end')
        i=value.index(marker)+len('</div>')
    return value[:i]+b+value[i:]

def run_stock_display(client, read, get_asset, digest, out, fail):
    request=ROOT/'stock_display_request.json'
    if not request.is_file():
        out['state']='idle'
        return
    j=json.loads(request.read_text(encoding='utf-8'))
    if set(j)!={'job_id','expires_at'} or j['job_id']!='scm-stock-visibility-v1':
        raise fail('Invalid stock-display request')
    ttl=(datetime.fromisoformat(j['expires_at'])-datetime.now(timezone.utc)).total_seconds()
    if not 0<ttl<=86400:
        out['state']='expired'
        return
    theme_id=1190063
    themes=read(client,'GET','themes.json')['themes']
    if [t['id'] for t in themes if t.get('role')=='main']!=[theme_id]:
        raise fail('Active theme changed')
    expected=json.loads((ROOT/'scm_v2.json').read_text(encoding='utf-8'))['targets']
    old={}; new={}
    out['state']='preflight'
    for key in KEYS:
        value=get_asset(client,theme_id,key)
        if stock_verified(key,value,expected[key],digest):
            continue
        if digest(value)!=expected[key]:
            raise fail('Unexpected theme asset: '+key)
        old[key]=value
        new[key]=add_stock(key,value,fail)
        if not stock_verified(key,new[key],expected[key],digest):
            raise fail('Reversible patch verification failed: '+key)
    def put(key,value):
        response=client.put(f'https://scmgroup.mysapo.net/admin/themes/{theme_id}/assets.json',json={'asset':{'key':key,'value':value}})
        if not 200<=response.status_code<300: raise fail(f'Asset update HTTP {response.status_code}: {key}')
        if digest(get_asset(client,theme_id,key)) != digest(value): raise fail('Asset readback mismatch: '+key)
    changed=[]
    try:
        out['state']='applying'
        for key,value in new.items():
            if digest(get_asset(client,theme_id,key))!=digest(old[key]):
                raise fail('Concurrent theme change: '+key)
            changed.append(key)
            put(key,value)
        for key in KEYS:
            if not stock_verified(key,get_asset(client,theme_id,key),expected[key],digest):
                raise fail('Final stock asset verification failed: '+key)
        out.update(state='verified',assets=len(KEYS),changed=len(changed),theme_id=theme_id)
    except Exception:
        out['rollback_review']=[]
        for key in reversed(changed):
            try:
                current=get_asset(client,theme_id,key)
                if digest(current)==digest(new[key]): put(key,old[key])
                elif digest(current)!=digest(old[key]): out['rollback_review'].append(key)
            except Exception: out['rollback_review'].append(key)
        raise

TOPLOADER_KEY = KEYS[0]
TOPLOADER_STYLE_V1 = """
{% if product.id == 100656459 %}
<style id="scm-toploader-text-options">
.swatch .swatch-element.color.trang-trong,.swatch .swatch-element.color.xanh-trang-trong {width:auto!important;height:auto!important;}
.swatch .swatch-element.color label[for="swatch-0-trang-trong"],
.swatch .swatch-element.color label[for="swatch-0-xanh-trang-trong"] {
  width:auto!important; min-width:94px!important; height:auto!important; min-height:36px!important;
  padding:7px 12px!important; box-sizing:border-box!important; border:1px solid #b6c5d3!important;
  border-radius:6px!important; background:#fff!important; color:#25415a!important;
  line-height:1.4!important; font-size:14px!important; font-weight:500!important;
  text-align:center!important; display:flex!important; align-items:center!important; justify-content:center!important;
  white-space:normal!important; cursor:pointer!important; position:relative!important;
}
.swatch .swatch-element.color label[for="swatch-0-trang-trong"]::before,
.swatch .swatch-element.color label[for="swatch-0-xanh-trang-trong"]::before {
  content:attr(title)!important; display:inline!important; position:static!important;
  background:none!important; border:0!important; width:auto!important; height:auto!important;
  color:inherit!important; font-size:inherit!important; line-height:inherit!important;
}
.swatch .swatch-element.color label[for="swatch-0-trang-trong"]::after,
.swatch .swatch-element.color label[for="swatch-0-xanh-trang-trong"]::after {content:none!important;}
.swatch .swatch-element.color input:checked + label[for="swatch-0-trang-trong"],
.swatch .swatch-element.color input:checked + label[for="swatch-0-xanh-trang-trong"] {
  border:2px solid #164b78!important; background:#e9f3fb!important; color:#123b5b!important;
  padding:6px 11px!important;
}
</style>
{% endif %}
"""
TOPLOADER_STYLE = TOPLOADER_STYLE_V1.replace('xanh-trang-trong','xanh-trong')
def remove_toploader_style(key,value):
    if key==TOPLOADER_KEY:
        for style in (TOPLOADER_STYLE_V1,TOPLOADER_STYLE):
            if value.count(style)==1:
                return value.replace(style,'',1)
    return value

def run_toploader_display(client, read, get_asset, digest, out, fail):
    request=ROOT/'toploader_display_request.json'
    out['state']='idle'
    if not request.is_file(): return
    j=json.loads(request.read_text(encoding='utf-8'))
    if set(j)!={'job_id','expires_at'} or j['job_id']!='scm-toploader-text-options-v2':
        raise fail('Invalid Toploader display request')
    ttl=(datetime.fromisoformat(j['expires_at'])-datetime.now(timezone.utc)).total_seconds()
    if not 0<ttl<=86400:
        out['state']='expired'
        return
    out.update(state='preflight',job_id=j['job_id'])
    tid=1190063
    if [t['id'] for t in read(client,'GET','themes.json')['themes'] if t.get('role')=='main'] != [tid]:
        raise fail('Active theme changed')
    p=read(client,'GET','products/100656459.json')['product']
    if p.get('id')!=100656459 or p.get('alias')!='scm-toploader-35pt-25-cai' or {v.get('sku') for v in p.get('variants',[])}!={'SCM-TL35-CLEAR','SCM-TL35-BLUE-CLEAR'}:
        raise fail('Unexpected product identity')
    expected=json.loads((ROOT/'scm_v2.json').read_text(encoding='utf-8'))['targets'][TOPLOADER_KEY]
    old=get_asset(client,tid,TOPLOADER_KEY)
    if not stock_verified(TOPLOADER_KEY,old,expected,digest):
        raise fail('Unexpected product template')
    if old.count(TOPLOADER_STYLE)==1:
        out['state']='already_verified'
        return
    if old.count(TOPLOADER_STYLE_V1)!=1: raise fail('Expected unique previous Toploader style')
    new=old.replace(TOPLOADER_STYLE_V1,TOPLOADER_STYLE,1)
    if not stock_verified(TOPLOADER_KEY,new,expected,digest) or digest(get_asset(client,tid,TOPLOADER_KEY))!=digest(old):
        raise fail('Theme changed or patch verification failed')
    out['state']='applying'
    def put(text):
        r=client.put(f'https://scmgroup.mysapo.net/admin/themes/{tid}/assets.json',json={'asset':{'key':TOPLOADER_KEY,'value':text}})
        if not 200<=r.status_code<300: raise fail('Template update failed')
    try:
        put(new)
        if digest(get_asset(client,tid,TOPLOADER_KEY))!=digest(new):
            raise fail('Readback mismatch')
        out.update(state='verified',theme_id=tid,product_id=100656459)
    except Exception:
        current=get_asset(client,tid,TOPLOADER_KEY)
        if digest(current)==digest(new): put(old)
        raise
