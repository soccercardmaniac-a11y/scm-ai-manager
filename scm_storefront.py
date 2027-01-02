"""Pin the storefront update to the verified SCM theme and the one closed pre-order."""
from pathlib import Path
import json
import re
import time
from decimal import Decimal

import auction_release
from scm_portal import digest
from scm_identity import ADMIN
from stock_display import add_stock

ROOT = Path(__file__).resolve().parent
THEME = auction_release.THEME
PID = 100249666
SKU = 'DAKA-BARCA-2627-BOX'
ALIAS = 'daka-fc-barcelona-2026-27-pre-order-box'
INDEX = 'templates/index.bwt'
CAT = 'templates/collection.bwt'
LIST = 'templates/list_collections.bwt'
HEAD = 'snippets/scm26-head.bwt'
FOOT = 'snippets/scm26-foot.bwt'
TILE = 'snippets/scm26-tile.bwt'
SEARCH = 'templates/search.bwt'
# Read back from the last live storefront release. The Cardshow job cannot
# re-install base theme files, touch the catalog or overwrite later shop edits.
CARD_SHOW_FROM = {
    CAT: 'c7f6e1d9de7ce1e9288a86e64e54379d216bdc1acd578e7f88ee4eda8bf49cc2',
    INDEX: '05e21d14a6c9532c785c0e04a79ceca2cf4fc9843f420cb94afa48046bbeec78',
}
# Header-only announcement. Accept only the exact prior shared header.
NOTICE_FROM = {HEAD: '1031f89b8dcc169b774c0dcaee57f75c0fda53a76272030ef0db54146ef6203d'}
# Update the auction hero and shared announcement only, preserving category covers.
BANNER_FROM = {
    INDEX: '789c31d92305018cd198c03dbf707d9d357daccfbf5d0e19fa632975ffff4c86',
    HEAD: '86182b35ab6dfc36b0165cd519a161e616f4b385d137c4c2fec39a42a0eb4500',
}
COLLECTION_FROM = {CAT: 'b69b053f49eafe0e6fb0fa22aa1c6d2256d1bbc9915e873919381bc921792885'}
MOBILE_ACCOUNT_FROM = {HEAD: '46ab83c6dcf55cbd76ef9d8c76e74f28793bd2503e1df26d6e469942e80a5207'}
LEGAL_FROM = {FOOT: 'cca0bf3182f13c0305371dad48e1e40e71fce5360cce82b546a5d62f7c295199'}
BID_COUNT_FROM = {
    CAT: '9131109b6361bd72fd910f78f732f7ff13ab963332b00e45ceb79a7549d24eac',
    INDEX: 'e095071dcdc6fa92f83b3527bdf9a93997e55e3e46af185237729834c92a4bbb',
}
SEARCH_FROM = {SEARCH: 'a59289fcb473e537489c2ebc55e3de1cc6dd79702ed2e3e2b04b992145c5d475'}
RETAIL = "{% unless product.id == 100249666 or product.id == 100742234 or product.url contains 'scm-win-' or product.type == 'Thanh toán đấu giá' %}"

PRE = """{% assign sc_pre = false %}{% for sc_p in collections['pre-order'].products limit:50 %}{% unless sc_p.id == 100249666 %}{% assign sc_pre = true %}{% endunless %}{% endfor %}"""
SINGLES = '<a href="/football-cards" data-sc-route data-sc-en="Trading Cards">Thẻ lẻ</a>'


class Stop(Exception):
    pass


def check(ok, why):
    if not ok:
        raise Stop(why)


def once(value, anchor, text):
    check(value.count(anchor) == 1, 'template_anchor')
    return value.replace(anchor, text, 1)


def menu(value):
    value = re.sub(r'''<a href="{{ collections\['football-cards'\].*?</a>''', '', value, count=1)
    value = re.sub(r'''<a href="{{ collections\['single-cards'\].*?</a>''', SINGLES, value, count=1)
    value = once(value, '<strong>Single Cards</strong>', '<strong data-sc-en="Trading Cards">Thẻ lẻ</strong>')
    return value


def pre_order(value):
    # Retain the general category for future drops, never advertise this old one.
    pattern = r'''<a href="{{ collections\['pre-order'\].*?</a>'''
    return PRE + re.sub(pattern, lambda m: '{% if sc_pre %}' + m[0] + '{% endif %}', value)


def mobile_account(header):
    # Reuse the actual Sapo account anchor and its customer-specific destination.
    # The existing language helper updates the visible label and accessible name.
    header = once(header, 'aria-label="Tài khoản"', 'aria-labelledby="sc-account-label"')
    end = '</svg></a>\n<a class="s-bag"'
    label = '<span id="sc-account-label" data-sc-en="Account">Tài khoản</span>'
    header = once(header, end, end.replace('</svg>', '</svg>'+label))
    style = (ROOT/'storefront'/'mobile-account.css').read_text(encoding='utf8')
    check(not any(s in style for s in ('{{','{%','</style')), 'liquid_delimiter')
    return once(header, '<header class="s-bar s-ui">', '<style>'+style+'</style>\n<header class="s-bar s-ui">')


def legal_footer(footer):
    root = ROOT/'storefront'
    legal = (root/'legal.bwt').read_text(encoding='utf8')
    script = (root/'terms.js').read_text(encoding='utf8')
    check(not any(x in legal+script for x in ('{{','{%','</script','<script')), 'legal_markup')
    credit = '<div class="s-credit">'
    footer = once(footer, credit, legal + credit)
    return footer + '<script>' + script + '</script>\n'


def templates():
    def source(name):
        return (ROOT/'storefront'/name).read_text(encoding='utf8')
    meta = json.loads((ROOT/'scm_v2.json').read_text(encoding='utf8'))
    bases = {SEARCH:meta['search.bwt'], CAT:meta['collection.bwt'], HEAD:meta['head.bwt'], INDEX:meta['home.bwt'],
             LIST:meta['list.bwt'], FOOT:meta['foot.bwt'], TILE:meta['tile.bwt']}
    check(all(digest(s) == meta['targets'][k] for k,s in bases.items()),'baseline')
    bases[HEAD] = auction_release.navigation(bases[HEAD])
    bases[TILE] = add_stock(TILE,bases[TILE],Stop)
    header = menu(bases[HEAD])
    header = re.sub(r"""{% if collections\['single-cards'\].*?{% endif %}""", '', header, count=1)
    header = re.sub(r'''<a href="{{ collections\['football-cards'\].*?</a>''', SINGLES, header)
    header = re.sub(r"""{% if collections\['accessories'\].*?{% endif %}""", '<a href="/accessories" data-sc-route data-sc-en="Supplies">Phụ kiện</a>', header, count=1)
    header = pre_order(header)
    header = header.replace('class="s-logo"','class="s-logo" data-sc-route',1)
    header = header.replace('>Box &amp; Pack</a>',' data-sc-route>Box &amp; Pack</a>')

    header += '\n<style>@media(min-width:801px) and (max-width:1010px){.s-links a[data-sc-route]{display:flex}.s-row .s-find{width:130px}.s-links{gap:10px}}</style>\n'
    header += '<script>'+source('nav.js')+'</script>\n'
    check('Football Cards' not in header and 'FOOTBALL CARDS' not in header and header.count(SINGLES)==2,'nav')
    header = mobile_account(source('announcement.bwt') + header)
    home = once(source('home.bwt'),'<!--SCM_GRADING-->',bases[INDEX][bases[INDEX].index('<aside class="s-service">'):bases[INDEX].rindex('</main>')])
    style, script = source('shelf.css'), source('shelf.js')
    check(not any(t in style+script for t in ('{{','{%','</script','</style')),'liquid_delimiter')
    def bundle(html):
        return '<style>'+style+'</style>\n'+html+'\n<script>'+script+'</script>\n'
    collection = source('collection.bwt').split("{% if sc_kind == 'single' %}",1)
    catalog = collection[0]+"{% if sc_kind == '' %}\n"+bases[CAT]+"{% else %}\n"+bundle("{% if sc_kind == 'single' %}"+collection[1])+"{% endif %}\n"
    # Only display normal stock in shared retail cards. Preserve winner checkout pages.
    tile = RETAIL+'\n'+bases[TILE]+'{% endunless %}\n'
    # Sapo's search total includes hidden payment variants. Count only cards
    # visible on this page. Keep pagination available if a page is all private.
    search=once(bases[SEARCH], 'value="{{ search.terms | escape }}"', 'id="sc-product-query"')
    # Preserve the theme's search form and native pagination. Sapo applies
    # the price constraint and order before splitting results into pages.
    controls=source('search-tools.bwt')
    check(not any(s in controls for s in ('{{','{%')), 'liquid_delimiter')
    form=search[search.index('<form '):search.index('</form>')+len('</form>')]
    search=once(search,form,once(controls,'<!--SCM_SEARCH_FORM-->',form))
    pages="{% if paginate.pages > 1 %}{% include 'paginate-pages' %}{% endif %}"
    search=once(search, pages, '')
    search=once(search, '{% endpaginate %}', pages+'{% endpaginate %}')
    search=once(search, 'Không tìm thấy “{{ search.terms | escape }}”', 'Không tìm thấy sản phẩm phù hợp')
    search=once(search, '{% if search.results_count > 0 %}<p>{{ search.results_count }} kết quả cho “{{ search.terms | escape }}”</p>',
        """{% assign sc_results = 0 %}{% for product in search.results %}"""+RETAIL+"""
{% assign sc_results = sc_results | plus: 1 %}{% endunless %}{% endfor %}
{% if sc_results > 0 %}<p>{{ sc_results }} kết quả{% if paginate.pages > 1 %} trên trang này{% endif %}</p>""")
    out = {TILE:tile,CAT:catalog,INDEX:bundle(home),LIST:pre_order(menu(bases[LIST])),
           FOOT:legal_footer(pre_order(bases[FOOT])),HEAD:header,SEARCH:search}
    check(all(0 < len(v.encode()) < 78000 for v in out.values()), 'size')
    return bases,out


def known(key,value):
    if key not in (INDEX,CAT,LIST,HEAD,FOOT,TILE,SEARCH):
        return False
    return digest(templates()[1][key]) == digest(value)


def manifest():
    return json.loads((ROOT/'storefront'/'release.json').read_text())


def apply(client,api,asset,read_daka,report):
    request = manifest()
    def in_window():
        return 0 < request['expires'] - time.time() <= 3600
    if not in_window():
        report['state']='expired'
        return
    bases, targets = templates()
    scope = request.get('scope')
    prior_hashes = {'cardshow59':CARD_SHOW_FROM,'notice67':NOTICE_FROM,'banner73':BANNER_FROM,
                    'covers74':COLLECTION_FROM,'mobile-account77':MOBILE_ACCOUNT_FROM,'legal81':LEGAL_FROM,
                    'bid-count86':BID_COUNT_FROM,'search-filters':SEARCH_FROM}.get(scope)
    check(request['targets']=={k:digest(v) for k,v in targets.items()}, 'artifact')
    check((prior_hashes and request.get('previous')==prior_hashes and 'retire' not in request)
          or ('scope' not in request and request.get('retire')==PID), 'artifact')
    def active():
        check(in_window(),'window')
        mains=[x['id'] for x in api(client,'GET','themes.json')['themes'] if x['role']=='main']
        check(mains == [THEME], 'theme')
    def read(key):
        return asset(client,THEME,key)
    def put(key,value):
        res=client.put(ADMIN+f'themes/{THEME}/assets.json',json={'asset':{'key':key,'value':value}})
        check(res.status_code in (200,201),'asset_write')
        check(digest(read(key))==digest(value),'asset_readback')
    def product():
        p=read_daka(client)
        check(p['id']==PID and p['alias']==ALIAS and len(p['variants'])==1 and
              p['variants'][0]['sku']==SKU and Decimal(str(p['variants'][0]['price']))==199000,'product')
        return p
    if scope in ('banner73','covers74'):
        from scm_featured import CARD_SHOW
        def photos(key):
            return set(re.findall(r'/scm/auction/show/([-a-z0-9]+\.webp)',targets[key]))
        images=photos(INDEX)
        if scope=='covers74':
            check(photos(CAT)==images,'cover_mismatch')
        check(len(images)==4 and images.issubset(CARD_SHOW),'banner_files')
        for name in images:
            path=ROOT/'storefront'/name
            check(path.is_file() and path.read_bytes()[8:12]==b'WEBP','banner_files')
    active()
    if not prior_hashes:
        p=product()
    prior={}
    selected=prior_hashes if scope in ('notice67','banner73','covers74','mobile-account77','legal81','bid-count86','search-filters') else targets
    for k in selected:
        v=targets[k]
        report['asset']=k
        original=read(k)
        if digest(original)==digest(v):continue
        expected=prior_hashes.get(k) if prior_hashes else digest(bases[k])
        check(digest(original)==expected,'theme_conflict')
        prior[k]=original
    # Retire only the web publication. Never change variants, stock, orders, or fulfillment.
    if not prior_hashes:
        if p.get('published_on'):
            p=product()
            active()
            if p.get('published_on'):
                r=client.put(ADMIN+f'products/{PID}.json',json={'product':dict(id=PID,published_on=None)})
                check(r.status_code in (200,201),'unpublish')
        check(not product().get('published_on'),'still_published')
        report['retired']=PID
    changed=[]
    try:
        for k,before in prior.items():
            report['asset']=k
            active()
            check(read(k)==before,'edited')
            changed.append(k)
            put(k,targets[k])
        report.update(state='verified',verified=len(selected),updated=len(changed))
        report.pop('asset',None)
    except Exception:
        report['rollback']=[]
        for k in reversed(changed):
            try:
                active()
                if digest(read(k))==digest(targets[k]):
                    put(k,prior[k])
                    report['rollback'].append(k)
            except Exception:
                report['review']=True
        raise


def run(client,api,asset,read_daka,theme_info):
    report=theme_info['storefront']={'state':'checking'}
    try:
        apply(client,api,asset,read_daka,report)
    except Exception as e:
        report.update(state='stopped',reason=str(e) if isinstance(e,Stop) else type(e).__name__)
