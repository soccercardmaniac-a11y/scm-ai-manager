"""One expiring, conflict-checked publication of the common SCM header."""
import json
import re
import time

import httpx

from auction_release import BASE, PUBLIC, THEME
from scm_identity import require, Stop
from scm_portal import digest
from scm_shop106 import DIR, targets
from scm_storefront import HEAD, once
import scm_notices

BEFORE = 'f2de84548a8e5a9ee0fe530f9dbbae9a968d5c4e877cc39a8e6bb227e092eaff'
RELEASE = DIR/'notice-release.json'
MARK = 'id="sc-notice-bell"'
MODULE = 'https://scm-ai-manager.onrender.com/scm/notices.js?v=1'


def target():
    head = targets()[HEAD]
    require(digest(head) == BEFORE, 'source')
    bell = (DIR/'notice-bell.bwt').read_text(encoding='utf8')
    css = (DIR/'notice-bell.css').read_text(encoding='utf8')
    head = once(head, '<a class="s-acct"', bell + '<a class="s-acct"')
    head += ('\n<style id="sc-notice-style">' + css + '</style>\n'
             '{% if customer %}<script type="module" referrerpolicy="no-referrer" src="'+MODULE+'"></script>{% endif %}')
    require(head.count(MARK) == head.count(MODULE) == 1 and len(head.encode()) < 78000, 'target')
    return head


def known(key, value):
    return key == HEAD and digest(value) == digest(target())


def inspect_page(report):
    with httpx.Client(timeout=9, trust_env=False, follow_redirects=False) as public:
        for path, name in (('/','home'), ('/dau-gia','auction')):
            for attempt in range(3):
                r = public.get(PUBLIC+path, params={'scmview':str(time.time_ns())},
                               headers={'Cache-Control':'no-cache'})
                page = r.text
                if r.status_code == 200 and MARK in page:
                    require(page.count(MARK) == 1 and MODULE not in page and
                            'id="sc-notice-style"' in page and '/account/login?returnUrl=' in page and
                            not re.search(r'Liquid (?:syntax )?error', page, re.I), 'render')
                    report[name] = 'verified'
                    break
                report[name] = r.status_code
                if attempt < 2:
                    time.sleep(1)
    return report.get('home') == report.get('auction') == 'verified'


def publish(client, api, asset, report, manifest):
    def active():
        require(0 < manifest['expires'] - time.time() < 3600, 'expired')
        themes = api(client, 'GET', 'themes.json')['themes']
        require([t['id'] for t in themes if t.get('role') == 'main'] == [THEME], 'theme')

    def read():
        return asset(client, THEME, HEAD)

    def put(html):
        r = client.put(BASE+f'themes/{THEME}/assets.json', json={'asset':{'key':HEAD,'value':html}})
        require(r.status_code in (200,201) and digest(read()) == digest(html), 'write')

    html = target()
    require(digest(html) == manifest['target'], 'manifest')
    active()
    old = read()
    require(digest(old) in (BEFORE, manifest['target']), 'conflict')
    changed = digest(old) != manifest['target']
    try:
        if changed:
            active()
            require(read() == old, 'edited')
            put(html)
        report['changed'] = changed
        try:
            live = inspect_page(report)
        except httpx.HTTPError:
            live = False
        report['state'] = 'live_verified' if live else 'readback_verified'
    except Exception:
        if changed:
            try:
                active()
                if digest(read()) == manifest['target']:
                    put(old)
                    report['restored'] = True
            except Exception:
                report['review'] = True
        raise


def run(client, api, asset, theme_info, engine):
    report = theme_info['notices'] = {'state':'inactive'}
    try:
        manifest = json.loads(RELEASE.read_text(encoding='utf8'))
        if not 0 < manifest['expires'] - time.time() < 3600:
            return
        require(engine.db and engine.db.desk and engine.db.bid_mode and
                engine.info.get('backup') == 'verified', 'ledger')
        # Exercise the actual schema without writing or returning account data.
        with engine.db.tx() as tx:
            tx.do('PRAGMA query_only=ON')
            scm_notices.events(tx, '1', engine.db.now())
            tx.one('SELECT 1 FROM scma_notice_read LIMIT 1')
        report['feed'] = 'ready'
        publish(client, api, asset, report, manifest)
    except Exception as exc:
        report.update(state='stopped', reason=exc.reason if isinstance(exc,Stop) else type(exc).__name__)
    print('SCM NOTICES', report, flush=True)
