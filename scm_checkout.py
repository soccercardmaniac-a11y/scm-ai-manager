"""Isolated Sapo cart adapter. Never share a storefront client with the admin API."""
import time
import re
from html.parser import HTMLParser
from pathlib import Path
import json
from urllib.parse import urljoin,urlsplit
import httpx
from scm_identity import HOST,require,Stop
from scm_evidence import canonical_id,vnd
from scm_bank import METHOD

class PaymentForm(HTMLParser):
    def __init__(self):
        super().__init__()
        self.controls={}
        self.forms=[]
        self.auto=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='form':
            self.forms.append((a.get('method','get').lower(),a.get('action','')))
        name=a.get('name') or ''
        if tag in ('input','textarea','select','button') and re.fullmatch(r'[\w.\[\]-]{1,50}',name):
            self.controls[name]=a.get('type') or tag
            if a.get('value')==METHOD:self.auto=True

def load_page(c,path):
    url=urljoin(HOST,path)
    for _ in range(4):
        require(url.startswith(HOST+'/'),'domain')
        r=c.get(url)
        if not r.is_redirect:
            r.raise_for_status()
            return r
        url=urljoin(url,r.headers['location'])
    raise Stop('redirect')

def boot_cart(c,variant):
    require(canonical_id(variant),'variant')
    r=c.post('/cart/add.js',data={'variantId':variant,'quantity':'1'})
    r.raise_for_status()
    cart=c.get('/cart.js').raise_for_status().json()
    require(cart.get('item_count')==1 and len(cart['items'])==1 and
            canonical_id(cart['items'][0]['variant_id'])==str(variant),'cart')
    return cart

def check_cart(provider,report):
    """One integration check, no customer cookies, shipping details, orders or payments."""
    cfg=json.loads(Path(__file__).with_name('portal_release.json').read_text())
    if not 0<cfg.get('cart_check_until',0)-time.time()<1800:return
    try:
        with provider.client() as c:
            rows=provider.read(c,'products.json',limit=100)['products']
            v=next(v for p in rows if p.get('alias')=='scm-toploader-35pt-25-cai' and p.get('published_on')
                   for v in p['variants'] if v.get('inventory_quantity',0)>0 and vnd(v['price'])==35000)
        with httpx.Client(base_url=HOST,timeout=10,trust_env=False,follow_redirects=False) as shop:
            boot_cart(shop,str(v['id']))
            try:
                r=load_page(shop,'/checkout')
                form=PaymentForm()
                form.feed(r.text)
                # Report only field types and known capabilities. Never output any values,
                # order identifiers, tokens, HTML, tracking parameters or URLs.
                report['store_payment_form']=dict(
                    checkout=r.url.path.startswith('/checkout'),
                    forms=[m if m in ('post','get') else 'other' for m,_ in form.forms],
                    fields={k:v for k,v in form.controls.items() if re.fullmatch('[a-zA-Z]+',v)},
                    qr=form.auto,method=METHOD in r.text)
            finally:
                cart=shop.post('/cart/change.js',data={'line':'1','quantity':'0'}).raise_for_status().json()
                report['store_cart_remove']='passed' if cart.get('item_count')==0 else 'review'
    except Exception as exc:
        report['store_checkout_check']=exc.reason if isinstance(exc,Stop) else type(exc).__name__
