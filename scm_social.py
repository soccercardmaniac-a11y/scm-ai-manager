"""Native SCM share links. Render metadata before JS without publishing any member data."""
from html.parser import HTMLParser
import json
import re
import time
import httpx
from auction_release import BASE, PUBLIC, THEME
from scm_desk import SERVICE, example, public_cover
from scm_identity import Stop, require
from scm_portal import ROOT, digest

LAYOUT = 'layouts/theme.bwt'
ROOT_URL = PUBLIC + '/dau-gia'
COVER = SERVICE + '/share/'
BRAND = ROOT / 'auction' / 'share.jpg'
FLAG = 'SCM-SHARE-45'
# The page number is the one numeric parameter Sapo also renders server-side.
# The private proof challenge range is deliberately excluded on BOTH sides.
START = """{% if template contains 'scmauction' or page.alias == 'dau-gia' %}
{% comment %}SCM-SHARE-45{% endcomment %}
{% assign scm_share_number = current_page | plus: 0 %}
{% assign scm_share_path = 'https://scmhobbystore.com/dau-gia' %}
{% assign scm_share_photo = 'https://scm-ai-manager.onrender.com/scm/auction/share/store.jpg' %}
{% assign scm_share_title = 'Đấu giá | SCM Hobby Store' %}
{% assign scm_share_intro = 'Khám phá các phiên đấu giá thẻ thể thao, box, pack và phụ kiện tại SCM Hobby Store.' %}
{% if scm_share_number > 10000 and scm_share_number < 100000000 %}
{% capture scm_share_path %}https://scmhobbystore.com/dau-gia?page={{ scm_share_number }}{% endcapture %}
{% capture scm_share_photo %}https://scm-ai-manager.onrender.com/scm/auction/share/{{ scm_share_number }}.jpg{% endcapture %}
{% capture scm_share_title %}Phiên đấu giá #{{ scm_share_number }} | SCM Hobby Store{% endcapture %}
{% assign scm_share_intro = 'Xem hình ảnh sản phẩm, mức giá và thời gian kết thúc phiên tại SCM Hobby Store.' %}
{% endif %}
<link rel="canonical" href="{{ scm_share_path }}">
<meta name="viewport" content="width=device-width, initial-scale=1">
{% if current_page != 1 %}<meta name="robots" content="follow, noindex">{% else %}<meta name="robots" content="index,follow">{% endif %}
<title>{{ scm_share_title }}</title>
<meta name="description" content="{{ scm_share_intro }}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="SCM Hobby Store">
<meta property="og:locale" content="vi_VN">
<meta property="og:title" content="{{ scm_share_title }}">
<meta property="og:description" content="{{ scm_share_intro }}">
<meta property="og:url" content="{{ scm_share_path }}">
<meta property="og:image" content="{{ scm_share_photo }}">
<meta property="og:image:secure_url" content="{{ scm_share_photo }}">
<meta property="og:image:type" content="image/jpeg">
<meta property="og:image:alt" content="{{ scm_share_title }}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{{ scm_share_title }}">
<meta name="twitter:description" content="{{ scm_share_intro }}">
<meta name="twitter:image" content="{{ scm_share_photo }}">
{% else %}"""
END = '{% endif %}{% comment %}SCM-END-SHARE-45{% endcomment %}'


# Only the winner checkout flow needs this temporary Sapo variant. Do not emit
# its retail detail, product JSON, price or social metadata in the web layout.
PRIVATE_ID = 'SCM-PRIVATE-CHECKOUT-57'
PRIVATE_HEAD = """{% comment %}SCM-PRIVATE-CHECKOUT-57{% endcomment %}{% assign scm_private_checkout = false %}{% if template contains 'product' %}{% if product.url contains 'scm-win-' or product.tags contains 'scm-win-v1' or product.type == 'Thanh toán đấu giá' %}{% assign scm_private_checkout = true %}{% endif %}{% endif %}{% if scm_private_checkout %}
<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>SCM Hobby Store</title>
<meta name="robots" content="noindex,nofollow,noarchive"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{margin:0;background:#f2f5fa;font:16px/1.5 Arial,sans-serif;color:#0b2039}
main{max-width:460px;margin:12vh auto;padding:26px}a{color:#0659dc}h1{font-size:26px}
main a:first-of-type{display:inline-block;margin:6px 14px 12px 0;background:#0659dc;color:#fff;border-radius:9px;text-decoration:none;padding:12px 16px}</style></head>
<body><main><strong>SCM HOBBY STORE</strong><h1>Giỏ thắng đấu giá</h1><p>Đăng nhập bằng tài khoản đã thắng để xem và thanh toán trong giỏ của bạn.</p>
<a href="/cart">Mở giỏ hàng</a> <a href="/dau-gia">Xem đấu giá</a></main></body></html>
{% else %}"""
PRIVATE_END = "{% endif %}{% comment %}SCM-END-PRIVATE-CHECKOUT{% endcomment %}"


def original(source):
    if PRIVATE_ID in source:
        wrapped = source.replace('\r\n','\n').lstrip('\ufeff').rstrip('\n')
        require(wrapped.startswith(PRIVATE_HEAD) and wrapped.endswith(PRIVATE_END)
                and wrapped.count(PRIVATE_ID)==1, 'unexpected_checkout_layout')
        source=wrapped[len(PRIVATE_HEAD):-len(PRIVATE_END)]
    if FLAG not in source:
        return source
    normal = source.replace('\r\n', '\n')
    require(normal.count(START) == normal.count(END) == 1, 'unexpected_share_layout')
    return normal.replace(START, '').replace(END, '')


def transform(source, private=True):
    canonical = list(re.finditer(r'''<link\s+rel=["']canonical["']\s+href=["']{{\s*canonical_url\s*}}["']\s*/?>''', source))
    social = list(re.finditer(r'''{%\s*include\s+['"]fb-open-graph-tags['"]\s*%}''', source))
    require(FLAG not in source and len(canonical)==len(social)==1, 'share_markers')
    a,b = canonical[0].start(), social[0].end()
    # Only the standard metadata block is shadowed. Keep all other template code intact.
    require(0 < a < b <= source.index('</head>') and '<title>' in source[a:b]
            and not re.search('<(?:script|style|base)\\b',source[a:b],re.I), 'head_structure')
    result = source[:a] + START + source[a:b] + END + source[b:]
    if private:
        result=PRIVATE_HEAD+result+PRIVATE_END
    require(digest(original(result)) == digest(source), 'reversibility')
    return result


class Head(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.values = {}
        self.feed(html.split('</head>',1)[0])

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == 'meta':
            name = data.get('property') or data.get('name')
            self.values.setdefault(name, []).append(data.get('content'))
        if tag == 'link' and data.get('rel') == 'canonical':
            self.values.setdefault('canonical', []).append(data.get('href'))


def verify_page(client, number, report):
    url = ROOT_URL + ('?page='+str(number) if number else '')
    image = COVER + str(number or 'store') + '.jpg'
    title = ('Phiên đấu giá #'+str(number) if number else 'Đấu giá')+' | SCM Hobby Store'
    r=client.get(ROOT_URL, params={**({'page':number} if number else {}),'scmview':time.time_ns()})
    values=Head(r.text).values
    expected={'canonical':url, 'og:url':url, 'og:image':image, 'og:image:secure_url':image,
              'og:title':title, 'twitter:image':image, 'og:site_name':'SCM Hobby Store'}
    diff=[k for k,v in expected.items() if values.get(k)!=[v]]
    report['mismatch']=diff
    require(r.status_code==200 and 'id="scm-live"' in r.text and 'data-scm-account="guest"' in r.text
            and 'shareButton' in r.text and not diff, 'public_metadata')
    report['lot' if number else 'index']=url


def verify(report, db, number):
    # No shop credentials or cookies in public requests. Only GET known first-party assets.
    with httpx.Client(timeout=10,trust_env=False,follow_redirects=False,
                      headers={'Cache-Control':'no-cache'}) as public:
        for n in (None,number or 10001):
            verify_page(public,n,report)
        for code in ('store',number):
            if not code: continue
            try:
                r=public.get(COVER+str(code)+'.jpg')
                correct=(r.status_code==200 and r.headers.get('content-type')=='image/jpeg'
                         and r.content==(BRAND.read_bytes() if code=='store' else public_cover(db,code)))
            except Exception:
                correct=False
            report['brand_image' if code=='store' else 'lot_image']=correct


def publish(client, api, asset, info, engine, layout_known):
    report=info['social']={'state':'checking'}
    try:
        job=json.loads((ROOT/'portal_release.json').read_text())
        if not job.get('share') or not 0<int(job['expires'])-time.time()<3600:
            report['state']='no_job'
            return
        def active():
            require([t['id'] for t in api(client,'GET','themes.json')['themes'] if t.get('role')=='main']==[THEME],'theme')
        def read():
            return asset(client,THEME,LAYOUT)
        def put(content):
            r=client.put(BASE+f'themes/{THEME}/assets.json',json={'asset':{'key':LAYOUT,'value':content}})
            require(r.status_code in (200,201) and digest(read())==digest(content),'readback')
        active()
        base=read()
        before=original(base)
        expected=json.loads((ROOT/'scm_v2.json').read_text())['targets'][LAYOUT]
        require(layout_known(before,expected),'different_layout')
        updated=transform(before)
        number=example(engine.db)
        write=digest(updated)!=digest(base)
        if write:
            require((FLAG not in base or digest(base)==digest(transform(before,private=False))) and read()==base,'edit')
        try:
            if write:put(updated)
            for attempt in range(4):
                try:
                    verify(report,engine.db,number)
                    if report.get('brand_image') and (not number or report.get('lot_image')):break
                except Exception:
                    if attempt==3:raise
                time.sleep(2)
            report['state']='verified' if report.get('brand_image') and (not number or report.get('lot_image')) else 'check_images'
        except Exception:
            if write:
                active()
                if digest(read())==digest(updated):
                    put(base)
                    report['restored']=True
            raise
    except Exception as err:
        report.update(state='stopped',reason=err.reason if isinstance(err,Stop) else type(err).__name__)
