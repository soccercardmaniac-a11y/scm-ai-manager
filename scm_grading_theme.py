"""Pinned one-page Grading launch. No generic page editor or changes to the base layout."""
import json
import re
import time

import httpx

from auction_release import THEME, BASE, PUBLIC
from scm_portal import ROOT, digest
from scm_storefront import HEAD, FOOT, INDEX, templates

SLUG = 'grading'
LAYOUT = 'page.scmgrading'
ALT = 'templates/' + LAYOUT + '.bwt'
URL = PUBLIC + '/' + SLUG
MODULE = 'https://scm-ai-manager.onrender.com/scm/grading/view.js'
ADMIN_MODULE = 'https://scm-ai-manager.onrender.com/scm/grading/admin.js'
OLD = 'https://www.facebook.com/scmhobbystore/posts/916578957609391/'
TITLE = 'SCM Grading – Tra cứu kết quả chấm điểm thẻ'
DESCRIPTION = ('Tra cứu kết quả chấm điểm thẻ bằng mã SCGR trên nhãn slab. '
               'Xem điểm tổng, các điểm thành phần và hướng dẫn gửi thẻ tại SCM Hobby Store.')
CONTENT = '<p>' + DESCRIPTION + '</p>'
# Scope is exactly four known links on the store's active theme.
BEFORE = {
    INDEX: '8ef4f8fbea196c144bda5b200778cd99d80499d0830607c0dca945489fb6958f',
    FOOT: '68e55ce232bf522c85e2e2caee9123cb47497d3ffa3103ba48f6e85add60af32',
    HEAD: '953f03566d4927b1d84f1ac727597c85bfc1dd503a9d3f47785e67d6ce8f0836'
}

# Keep useful content when JS is disabled or a module request is interrupted.
TEMPLATE = '''<div id="scm-grading">
<section style="max-width:1040px;margin:auto;padding:48px 20px;font:16px/1.6 Arial,sans-serif;color:#102645">
<h1 style="font-size:28px;line-height:1.25;margin:0 0 14px">''' + TITLE + '''</h1>
''' + CONTENT + '''
<p id="scm-grade-load" role="status"></p>
<noscript>Bật JavaScript để tra cứu hoặc gửi mã thẻ cho SCM.</noscript>
<a href="https://m.me/scmhobbystore" rel="noopener noreferrer">Liên hệ SCM</a>
</section>
</div>
<script type="module">
const host=document.getElementById('scm-grading');
const status=document.getElementById('scm-grade-load');
const fallback=host.querySelector('section');
status.textContent='Đang tải công cụ tra cứu…';
try{
 const manage=new URLSearchParams(location.search).get('manage')==='1';
 const {mount}=manage?await import("''' + ADMIN_MODULE + '''"):await import("''' + MODULE + '''");
 await mount(host);
}catch{
 status.textContent='Chưa tải được công cụ tra cứu. Hãy tải lại trang hoặc nhắn mã thẻ cho SCM.';
 (host.shadowRoot||host).replaceChildren(fallback)
}
</script>
'''


class Stop(Exception):
    pass


def require(condition, why):
    if not condition:
        raise Stop(why)


def patch(key, source):
    require(key in BEFORE and digest(source) == BEFORE[key], 'source_changed')
    if key == INDEX:
        source = source.replace('Quy trình gửi thẻ, chấm điểm và đóng slab tại SCM.</p>',
                                 'Tra cứu điểm trên nhãn slab hoặc tìm hiểu cách gửi thẻ đến SCM.</p>')
        action = ('<a href="/grading" class="s-btn" data-sc-route '
                  'data-sc-en="Look up a grade">Tra cứu kết quả</a>')
        source, n = re.subn('<a href="' + re.escape(OLD) + '" class="s-btn">.*?</a>', action, source)
    else:
        source, n = re.subn('<a href="' + re.escape(OLD) + '">((?:SCM )?Grading) <svg .*?</svg></a>',
                            r'<a href="/grading" data-sc-route>\1</a>', source)
    require(n == (2 if key == HEAD else 1) and OLD not in source and len(source.encode()) < 78000,
            'grading_anchors')
    return source


MENU_FROM = '2b04830405715201ed6a4c693a5966d7e5f021278ea165fc408823380fdb27fc'
MENU_MARK = 'id="scm-menu89"'


def menu_target():
    source = patch(HEAD, templates()[1][HEAD])
    require(digest(source) == MENU_FROM, 'unexpected_header')
    snippet = (ROOT/'storefront'/'menu89.bwt').read_text(encoding='utf8').strip()
    require(snippet.count(MENU_MARK)==1 and not any(t in snippet for t in ('{{','{%','document.cookie')), 'unsafe_header')
    target = source.rstrip('\r\n')+'\n'+snippet
    require(len(target.encode())<78000, 'header_size')
    return target


def refresh_menu(client, api, asset, report, until):
    # This is a separate, time-limited release. Do not touch page settings or other snippets.
    if type(until) is not int or not 0 < until - time.time() < 3600:
        report.update(state='inactive')
        return
    def check():
        require([t['id'] for t in api(client,'GET','themes.json')['themes'] if t.get('role')=='main']==[THEME], 'theme')
        require(0 < until-time.time() < 3600,'expired')
    def read():
        return asset(client, THEME, HEAD)
    def write(value):
        require(0 < until-time.time() < 3600, 'expired')
        r=client.put(BASE+'themes/%d/assets.json'%THEME, json={'asset':{'key':HEAD,'value':value}})
        require(r.status_code in (200,201), 'write')
        require(digest(read())==digest(value), 'readback')
    target=menu_target()
    check()
    prior=read()
    changed=digest(prior)!=digest(target)
    if changed:
        require(digest(prior)==MENU_FROM,'header_conflict')
        check()
        require(read()==prior,'edited')
    try:
        if changed: write(target)
        require(visible(report,links=True,menu=True),'preview')
    except Exception:
        if changed:
            try:
                check()
                if digest(read())==digest(target):
                    write(prior)
                    report.update(reverted=True)
            except Exception:
                report.update(review=True)
        raise
    report.update(state='live_verified',changed=changed)


def known(key, value):
    if key not in BEFORE:
        return False
    if key==HEAD and MENU_MARK in value:
        return digest(value)==digest(menu_target())
    original = templates()[1][key]
    return digest(original) == BEFORE[key] and digest(patch(key, original)) == digest(value)


def visible(report, links=False, menu=False):
    """Never send the shop's API credentials to the public domain."""
    with httpx.Client(timeout=10, trust_env=False, follow_redirects=False) as client:
        for attempt in range(3):
            response = client.get(URL, params={'scmview': str(time.time_ns())},
                                  headers={'Cache-Control': 'no-cache'})
            report['public_http'] = response.status_code
            if (response.status_code == 200 and 'id="scm-grading"' in response.text
                    and MODULE in response.text and (not menu or MENU_MARK in response.text)
                    and (not links or response.text.count('href="/grading"') >= 3)):
                return True
            if attempt < 2:
                time.sleep(2)
    return False


def publish(client, api, asset, report, until):
    def window():
        return type(until) is int and 0 < until - time.time() <= 3600

    if not window():
        report.update(state='inactive')
        return

    def get(path, **params):
        return api(client, 'GET', path, params=params or None)

    def active():
        main = [t['id'] for t in get('themes.json')['themes'] if t.get('role') == 'main']
        require(main == [THEME], 'changed_theme')
        require(window(), 'expired')

    def read(key):
        return asset(client, THEME, key)

    path = 'themes/%d/assets.json' % THEME

    def keys():
        return {r['key'] for r in get(path)['assets']}

    def put(key, value):
        require(window() and key in (*BEFORE, ALT), 'scope')
        response = client.put(BASE + path, json={'asset': {'key': key, 'value': value}})
        report.update(last_http=response.status_code)
        require(response.status_code in (200, 201), 'asset_write')
        require(digest(read(key)) == digest(value), 'readback')

    def find():
        matches = get('pages.json', limit=100)['pages']
        require(isinstance(matches, list) and len(matches) < 100, 'page_lookup')
        pages = [p for p in matches if str(p.get('alias') or '').strip('/').lower() == SLUG]
        require(len(pages) <= 1, 'ambiguous_page')
        if not pages:
            return None
        p = pages[0]
        require(type(p.get('id')) is int and p['id'] > 0 and p.get('alias') == SLUG
                and p.get('title') == TITLE and DESCRIPTION in (p.get('content') or '')
                and p.get('published_on'), 'existing_page')
        return p

    active()
    report['step'] = 'preflight'
    existing = find()
    if existing:
        require(existing.get('template_layout') == LAYOUT, 'existing_layout')
    prior, targets = {}, {}
    baseline = templates()[1]
    for key in BEFORE:
        current = read(key)
        targets[key] = patch(key, baseline[key])
        if digest(current) != digest(targets[key]):
            require(digest(current) == BEFORE[key], 'theme_conflict')
            prior[key] = current
    report['step'] = 'template'
    if ALT in keys():
        require(digest(read(ALT)) == digest(TEMPLATE), 'template_conflict')
    else:
        active()
        require(ALT not in keys(), 'edited')
        put(ALT, TEMPLATE)

    report['step'] = 'page'
    if not existing:
        active()
        require(not find() and window(), 'edited')
        data = dict(alias=SLUG, title=TITLE, content=CONTENT, template_layout=LAYOUT, published=True)
        # Do not replay a creation, including a timeout that might have committed.
        response = client.post(BASE + 'pages.json', json={'page': data})
        report.update(last_http=response.status_code)
        require(response.status_code in (200, 201), 'page_create')
        created = response.json()['page']
        existing = find()
        require(existing and existing['id'] == created.get('id'), 'page_readback')
        if existing.get('template_layout') in (None, '', 'page', 'scmgrading'):
            # Some Sapo versions ignore the layout on creation. Only repair the
            # exact page just created by this call, never a pre-existing page.
            active()
            require(find() == existing and window(), 'edited')
            page_id = existing['id']
            response = client.put(BASE + 'pages/%d.json' % page_id,
                json={'page': dict(id=page_id, template_layout=LAYOUT)})
            report.update(last_http=response.status_code)
            require(response.status_code in (200, 201), 'bind')
            existing = find()
            require(existing and existing['id'] == page_id, 'page_readback')
    require(existing.get('template_layout') == LAYOUT, 'page_layout')
    report['step'] = 'page_preview'
    require(visible(report), 'public_page')
    changed = []
    try:
        for key, original in prior.items():
            report['step'] = key
            active()
            require(read(key) == original, 'edited')
            changed.append(key)
            put(key, targets[key])
        report['step'] = 'links'
        require(visible(report, links=True), 'public_menu')
    except Exception:
        # Restore only the three link-bearing assets, and only if no one has
        # edited our version. A verified standalone page may still be used.
        report['reverted'] = 0
        for key in reversed(changed):
            try:
                active()
                if digest(read(key)) == digest(targets[key]):
                    put(key, prior[key])
                    report['reverted'] += 1
            except Exception:
                report['review'] = True
        raise
    report.update(state='live_verified', url=URL, updated=len(changed))
    report.pop('step', None)


def run(client, api, asset, theme_info):
    request = {}
    report = theme_info['grading_theme'] = {'state': 'checking'}
    try:
        request = json.loads((ROOT / 'portal_release.json').read_text(encoding='utf8'))
        publish(client, api, asset, report, request.get('grading_until'))
    except Exception as exc:
        report.update(state='stopped', reason=str(exc) if isinstance(exc, Stop) else type(exc).__name__)

    menu = theme_info['store_menu'] = {'state': 'checking'}
    try:
        refresh_menu(client, api, asset, menu, request.get('menu_until'))
    except Exception as exc:
        menu.update(state='stopped',reason=str(exc) if isinstance(exc,Stop) else type(exc).__name__)
