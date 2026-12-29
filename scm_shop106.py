"""Time-limited, two-snippet Sapo release. All shopper interactions stay on Sapo."""
import json
import re
import time

import httpx

from auction_release import BASE, PUBLIC, THEME
from scm_grading_theme import menu_target
from scm_identity import require, Stop
from scm_portal import digest, ROOT
from scm_storefront import HEAD, TILE, once, templates

DIR = ROOT/'storefront'
RELEASE = DIR/'shop-release.json'
BEFORE = {
    HEAD: '2fb4c4165afac64fc88fa7e9d37dbb33f3c6e11cf721e29959a9c9970ebbcfdf',
    TILE: 'aefb580d57260c79829bc163d3ebfe0ab70ddb8ee2d6621c11c39a595469dfb6',
}
MARK = 'id="scm-shop106"'
# First published pair, before correcting the inherited absolute-position sort menu.
PREVIOUS = {
    HEAD: '464855bf5142a2899012283d44028bed7bce55b8891a37b9611c3e33c1684ce1',
    TILE: 'efc1c0a29f0699a441271e6120d31db365785655eab6b28220e94bc7bb69f052',
}
VENDOR = '<small>{{ product.vendor | escape }}</small>'


def hashes(values):
    return {key: digest(value) for key, value in values.items()}


def targets():
    def read(name):
        return (DIR/name).read_text(encoding='utf8')

    def embed(name):
        text = read(name)
        require(not any(t in text.lower() for t in ('{{','{%','</script','</style','document.cookie')), 'delimiter')
        return text

    source = {HEAD: menu_target(), TILE: templates()[1][TILE]}
    require(hashes(source) == BEFORE, 'source')
    head = ('<script>' + embed('language-init.js') + '</script>\n' + source[HEAD] +
            '\n<style '+ MARK +'>' + embed('language.css') + embed('quick-cart.css') + '</style>\n' +
            '<script>' + embed('language.js') + '</script>\n<script>' + embed('quick-cart.js') + '</script>')
    brand = ("{% assign sc_vendor = product.vendor | strip | downcase %}"
             "{% unless sc_vendor == 'scm hobby store' or sc_vendor == '' %}" + VENDOR + "{% endunless %}")
    tile = once(source[TILE], VENDOR, brand)
    tile = once(tile, '</a></article>', '</a>\n' + read('quick-cart.bwt') + '</article>')
    require(head.count(MARK) == 1 and tile.count('class="sc-quick"') == 1 and
            max(len(s.encode()) for s in (head, tile)) < 78000, 'target')
    return {HEAD: head, TILE: tile}


def known(key, value):
    return key in BEFORE and digest(value) == digest(targets()[key])


def inspect_page(report):
    # Public, no credentials or cart cookies. Sapo sometimes serves an older cached copy.
    with httpx.Client(trust_env=False, follow_redirects=False, timeout=8) as client:
        for attempt in range(3):
            response = client.get(PUBLIC+'/football-cards', params={'scmview': str(time.time_ns())},
                                  headers={'Cache-Control':'no-cache'})
            report['http'] = response.status_code
            page = response.text
            if MARK in page and response.status_code == 200:
                report.update(cards=page.count('class="s-tile"'), forms=page.count('class="sc-quick"'),
                              vendor=page.count('<small>SCM Hobby Store</small>'))
                if re.search(r'Liquid (?:syntax )?error',page,re.I):
                    raise Stop('liquid')
                ids = re.findall(r'<input type="hidden" name="variantId" value="([^"]*)"',page)
                if report['forms'] and len(ids) == report['forms'] and all(i.isdigit() for i in ids):
                    return True
            if attempt < 2:
                time.sleep(1)
    return False


def publish(client, api, asset, report, manifest):
    def active():
        require(0 < manifest['expires']-time.time() < 3600, 'expired')
        require([t['id'] for t in api(client,'GET','themes.json')['themes'] if t.get('role')=='main'] == [THEME], 'theme')

    def read(key):
        return asset(client, THEME, key)

    def put(key, value):
        res = client.put(BASE + f'themes/{THEME}/assets.json', json={'asset': {'key': key, 'value': value}})
        require(res.status_code in (200,201), 'write')
        require(digest(read(key)) == digest(value), 'readback')

    new = targets()
    require(hashes(new) == manifest['targets'], 'manifest')
    active()
    old = {k:read(k) for k in BEFORE}
    for k, current in hashes(old).items():
        if current not in (BEFORE[k], PREVIOUS[k], digest(new[k])):
            report.update(conflict=k, current=current)
            raise Stop('conflict')
    touched = []
    try:
        for k, value in new.items():
            if digest(old[k]) == digest(value):
                continue
            active()
            require(read(k) == old[k], 'edited')
            touched.append(k)
            put(k, value)
        report['changed'] = len(touched)
        try:
            visible = inspect_page(report)
        except httpx.HTTPError:
            visible = False
        report['state'] = 'live_verified' if visible else 'readback_verified'
    except Exception:
        for k in reversed(touched):
            try:
                active()
                if digest(read(k)) == digest(new[k]):
                    put(k, old[k])
                    report.setdefault('reverted', []).append(k)
            except Exception:
                report['review'] = True
        raise


def run(client, api, asset, theme_info):
    report = theme_info['shop106'] = {'state':'inactive'}
    try:
        manifest = json.loads(RELEASE.read_text())
        if not 0 < manifest['expires']-time.time() < 3600:
            return
        publish(client, api, asset, report, manifest)
    except Exception as exc:
        report.update(state='stopped', error=exc.reason if isinstance(exc, Stop) else type(exc).__name__)
    print('SCM SHOP106',report,flush=True)
