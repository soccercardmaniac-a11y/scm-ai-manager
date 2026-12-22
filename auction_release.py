"""Publish a single, customer-safe Sapo practice page. No order or account writes."""
from datetime import datetime, timezone
from pathlib import Path
import json
import re
import time
import httpx

ROOT=Path(__file__).resolve().parent
ASSETS=ROOT/'auction'
THEME=1190063
BASE='https://scmgroup.mysapo.net/admin/'
PUBLIC='https://scmhobbystore.com'
NAV='snippets/scm26-head.bwt'
ALT='templates/page.scmauction.bwt'
PAGE='templates/page.bwt'
HEAD_HASH='9ad002154eb11d6e5fde9055b236b16d9989a7bff9bc1405dd12baf51a21b450'
PAGE_HASH='c570c2891df7fc5685ea2c861d3e096a4b4189c1fcc386ab363ccd571b60ccb9'
TITLE='Đấu giá thẻ'
SLUG='dau-gia'
MARKER='SCM-AUCTION-PRACTICE-V1'
COPY='<p>Phòng đấu giá thử của SCM Hobby Store. Chưa có phiên mở bán, không thu tiền hoặc tạo đơn hàng thật.</p><!-- '+MARKER+' -->'
ICON='<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="m14 13-8 8a2 2 0 0 1-3-3l8-8m-4-5 3-3 12 12-3 3zM6 6l5-5M18 18l5-5M13 22h9"/></svg>'
EXTRA='<a href="/dau-gia" class="scm-au-nav">Đấu giá</a>'
LINK='<a href="/dau-gia" class="scm-au-nav" style="color:#55deef">'+ICON+'Đấu giá</a>'
PHONE='<a href="/dau-gia" class="scm-au-mini" aria-label="Đấu giá" title="Đấu giá">'+ICON+'</a>'
STYLE='<style>.s-bar .scm-au-mini{display:none}.s-groups .scm-au-nav{color:#075bdf;font-weight:700}@media(min-width:801px) and (max-width:1480px){.s-links{gap:clamp(12px,1.32vw,20px);padding-left:1.35vw}.s-links .scm-au-nav{gap:4px}.s-links .s-opt{display:none}}@media(max-width:1010px){.s-links .scm-au-nav{display:flex}.s-links .scm-au-nav svg{display:none}.s-links{gap:13px}}@media(max-width:800px){.s-bar .scm-au-mini{display:grid;place-items:center;height:42px;flex:none;color:#55deef}.scm-au-mini svg{width:23px;height:23px}.s-row{gap:clamp(8px,2.4vw,14px)}}@media(max-width:460px){.s-find{flex:1;width:auto}.s-find button{width:31px}}@media(max-width:359px){.s-logo{width:49px}.s-find input::placeholder{font-size:11px}}</style>'
class Stop(Exception): pass

def require(ok,why):
    if not ok:raise Stop(why)

def navigation(source):
    if 'scm-au-nav' in source:return source
    require('/dau-gia' not in source,'navigation_conflict')
    for a,v in (('<strong>Khám phá</strong>',lambda a:a+EXTRA),
                ('<i></i>Pre-order</a>',lambda a:a+'\n'+LINK),
                ('<a class="s-acct"',lambda a:PHONE+'\n'+a),
                ('</header>',lambda a:STYLE+'\n'+a)):
        require(source.count(a)==1,'nav_marker')
        source=source.replace(a,v(a),1)
    return source

def reverse_nav(text):
    for a in (EXTRA,'\n'+LINK,PHONE+'\n',STYLE+'\n'):
        if text.count(a)!=1:return None
        text=text.replace(a,'',1)
    return text

def verified_nav(key,text,expected,digest):
    if key!=NAV:return False
    base=reverse_nav(text)
    return bool(base and digest(base)==expected and navigation(base)==text)

def bundle():
    def read(p):return (ASSETS/p).read_text(encoding='utf-8')
    scripts=[]
    for file in ('lib/cards.mjs','lib/sapo.mjs','lib/engine.mjs','room.js'):
        js=re.sub(r'^import [^\n]+$','',read(file),flags=re.M)
        scripts.append(re.sub(r'^export ','',js,flags=re.M))
    js="(function(){'use strict';\n"+'\n'.join(scripts)+'\n})();'
    css=read('room.css')
    require(not any(s in js+css for s in ('{{','{%','</script','</style','fetch(','XMLHttpRequest','innerText = location')),'unsafe_template')
    template=read('room.bwt').replace('/*SCMROOMCSS*/',css).replace('/*SCMROOMJS*/',js)
    require(template.count('id="scm-auction"')==1 and template.count('{% if customer %}')==2 and len(template.encode())<=78000,'bad_template')
    return template

def check_page(phase):
    # Separate, anonymous browser-like read, never reuse the admin client outside the store API.
    url=PUBLIC+'/dau-gia'
    with httpx.Client(timeout=10,trust_env=False,follow_redirects=False) as c:
        r=c.get(url,params={'scmview':phase},headers={'Cache-Control':'no-cache'})
        return (r.status_code,'id="scm-auction"' in r.text,'data-scm-account="guest"' in r.text,
                'class="scm-au-nav"' in r.text, 'Phòng đấu giá thử của SCM Hobby Store.' in r.text)

def publish(client,api,asset,digest,out):
    cfg=ROOT/'auction_request.json'
    out.update(state='idle',mode='practice_only',money=False)
    if not cfg.is_file():return
    job=json.loads(cfg.read_text(encoding='utf-8'))
    require(job.keys()=={'release','valid_until'} and job['release']=='scm-auction-practice-v1','invalid_job')
    ttl=(datetime.fromisoformat(job['valid_until'])-datetime.now(timezone.utc)).total_seconds()
    if not 0<ttl<=5400:
        out['state']='expired'
        return
    out.update(state='preflight')
    def get(path,**q):return api(client,'GET',path,params=q or None)
    def active():
        require([t['id'] for t in get('themes.json')['themes'] if t.get('role')=='main']==[THEME],'wrong_theme')
    def assets():
        return {x['key'] for x in get('themes/%d/assets.json'%THEME)['assets']}
    def read(key):return asset(client,THEME,key)
    def put(key,content):
        require(key in (NAV,ALT,PAGE),'key_forbidden')
        r=client.put(BASE+'themes/%d/assets.json'%THEME,json={'asset':{'key':key,'value':content}})
        out['last_http']=r.status_code
        require(200<=r.status_code<300,'write_asset')
        require(digest(read(key))==digest(content),'asset_readback')
    def page():
        rows=get('pages.json',alias=SLUG,limit=50).get('pages')
        require(isinstance(rows,list) and len(rows)<50,'page_lookup')
        found=[p for p in rows if p.get('alias')==SLUG]
        require(len(found)<=1,'ambiguous_alias')
        if not found:return None
        p=found[0]
        require(p.get('title')==TITLE and (MARKER in (p.get('content') or '') or p.get('template_layout')=='scmauction' and 'Phòng đấu giá thử của SCM Hobby Store.' in (p.get('content') or '')),'page_conflict')
        return p
    active()
    original=read(NAV)
    require(digest(original)==HEAD_HASH or verified_nav(NAV,original,HEAD_HASH,digest),'nav_conflict')
    proposed=navigation(original)
    require(verified_nav(NAV,proposed,HEAD_HASH,digest),'nav_not_reversible')
    template=bundle()
    existing=page()
    if not existing:
        status=check_page('before')[0]
        out['before']=status
        require(status==404,'url_in_use')
    out['state']='template'
    if ALT in assets():
        require(digest(read(ALT))==digest(template),'template_conflict')
    else:put(ALT,template)
    out['template_verified']=True
    out['state']='page'
    if existing is None and page() is None:
        active()
        r=client.post(BASE+'pages.json',json={'page':{'title':TITLE,'alias':SLUG,'content':COPY,'template_layout':'scmauction','published':True}})
        out['page_http']=r.status_code
        require(200<=r.status_code<300,'page_create')
        require(r.json().get('page',{}).get('alias')==SLUG,'alias_mismatch')
    actual=page()
    require(actual is not None,'page_readback')
    out['layout_bound']=actual.get('template_layout')=='scmauction'
    out['page_published']=bool(actual.get('published_on'))
    def see():
        for i in range(3):
            code,rendered,guest,nav,fallback=check_page(str(int(time.time()))+str(i))
            out.update(public_http=code,rendered=rendered,guest_verified=guest,nav_visible=nav,fallback=fallback)
            if code==200 and rendered and guest:return True
            time.sleep(2)
        return False
    out['state']='confirm_public'
    if not see():
        # Some API versions ignore template_layout. Use a bounded alias-only wrapper.
        require(out['public_http']==200 and out['fallback'] and not out['rendered'] and not out['layout_bound'],'public_unverified')
        active()
        base=read(PAGE)
        require(digest(base)==PAGE_HASH and read(PAGE)==base,'base_changed')
        wrapper="{% if page.alias == 'dau-gia' %}\n"+template+"\n{% else %}\n"+base+"\n{% endif %}"
        put(PAGE,wrapper)
        if not see():
            if digest(read(PAGE))==digest(wrapper):put(PAGE,base)
            raise Stop('wrapper_unverified')
        out['wrapped']=True
    out['state']='navigation'
    if original!=proposed:
        active()
        require(read(NAV)==original,'nav_edited')
        try:put(NAV,proposed)
        except Exception:
            if digest(read(NAV))==digest(proposed):put(NAV,original)
            raise
    out['nav_verified']=True
    out['state']='live_verified' if see() and out['nav_visible'] else 'nav_pending'

def release(client,api,asset,digest,out):
    try:publish(client,api,asset,digest,out)
    except Exception as e:
        out.update(step=out.get('state','init'),state='stopped',reason=str(e) if isinstance(e,Stop) else type(e).__name__)
