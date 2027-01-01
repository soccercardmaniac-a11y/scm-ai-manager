"""Add guest shortcuts to the homepage once. The shop handles both account forms."""
from pathlib import Path
import time
import re
import httpx

from auction_release import BASE, PUBLIC, THEME
from scm_identity import require, Stop
from scm_portal import digest

INDEX = 'templates/index.bwt'
ANCHOR = '<section class="sc-showcase" aria-labelledby="sc-title">'
MARK = 'id="scm-home-auth"'
BLOCK = '\n' + (Path(__file__).parent/'storefront'/'home-auth.bwt').read_text(encoding='utf8').rstrip()
UNTIL = 1798820100  # Only the publishing window expires. No display time limit.


def original(html):
    if MARK not in html:
        return html
    return html.replace('\r\n','\n').replace(ANCHOR+BLOCK,ANCHOR,1)


def render(html):
    require(html.count(ANCHOR)==1 and all(s in html for s in
            ('class="s-wrap sc-stage"','id="sc-title"','data-sc-kind="home"','</main>')), 'anchor')
    if MARK in html:
        require(html.count(MARK)==1 and ANCHOR+BLOCK in html.replace('\r\n','\n'), 'conflict')
        return html
    require('scm-home-auth' not in html, 'conflict')
    after = html.replace(ANCHOR, ANCHOR + BLOCK, 1)
    require(len(after.encode()) < 78000 and digest(original(after))==digest(html),'target')
    return after


def guest_page(path):
    with httpx.Client(timeout=9,trust_env=False,follow_redirects=False) as public:
        r = public.get(PUBLIC+path,params={'scmview':str(time.time_ns())},headers={'Cache-Control':'no-cache'})
        return r.text if r.status_code == 200 else ''


def verify(report):
    for route in ('login','register'):
        page = guest_page('/account/'+route)
        ok = ('<form' in page and ('type="password"' in page or "type='password'" in page)
              and (route=='login' or 'scm-signup' in page or 'customer_register' in page))
        report[route] = 'verified' if ok else 'unconfirmed'
    for delay in (0,1,3):
        if delay:
            time.sleep(delay)
        page = guest_page('/')
        if MARK not in page:
            continue
        bar = page.split(MARK,1)[1].split('</nav>',1)[0]
        require(page.count(MARK)==1 and all(s in bar for s in
                ('href="/account/login"','href="/account/register"','Đăng nhập','Đăng ký'))
                and not re.search('Liquid (?:syntax )?error',page,re.I), 'render')
        report['guest'] = 'verified'
        if report['login']==report['register']=='verified':
            report['state'] = 'live_verified'
        return


def publish(client,api,asset,report):
    def active():
        require(0 < UNTIL-time.time() < 3600,'expired')
        themes = api(client,'GET','themes.json')['themes']
        require([t['id'] for t in themes if t.get('role')=='main']==[THEME],'theme')

    def read():
        return asset(client, THEME, INDEX)

    def put(html):
        r = client.put(BASE+f'themes/{THEME}/assets.json',json={'asset':{'key':INDEX,'value':html}})
        require(r.status_code in (200,201) and digest(read())==digest(html),'write')

    active()
    before = read()
    after = render(before)
    if after != before:
        active()
        require(read()==before,'edited')
    try:
        if after != before:
            put(after)
        report['state'] = 'readback_verified'
        verify(report)
    except Exception as exc:
        # CDN delays or unavailable public GETs cannot justify overwriting a valid template.
        if before!=after and (report['state']!='readback_verified' or
                              isinstance(exc,Stop) and exc.reason=='render'):
            active()
            if digest(read())==digest(after):
                put(before)
                report['state']='restored'
        raise


def run(client,api,asset,info):
    if not 0 < UNTIL-time.time() < 3600:
        return
    report = info['home_access'] = {'state':'checking'}
    try:
        publish(client,api,asset,report)
    except Exception as exc:
        report['reason'] = exc.reason if isinstance(exc,Stop) else 'unconfirmed'
        if report['state']=='checking':
            report['state']='stopped'
    print('SCM HOME ACCESS',report,flush=True)
