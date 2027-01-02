"""A time-limited, append-only homepage entry for the SCM New Year event."""
from pathlib import Path
import time
from starlette.responses import Response

from auction_release import BASE, PUBLIC, THEME
from scm_identity import require, Stop
# Match the original Jan 1 tag for the Sapo audit. Day 2 uses the existing JS loader.
from scm_newyear import DAY1_START as START, DAY1_END as END, END as DAY2_END
from scm_portal import digest

INDEX = 'templates/index.bwt'
MARK = 'id="scm-lixi-2027"'
MODULE = 'https://scm-ai-manager.onrender.com/scm/lixi-home.js?v=20270101'
TAG = ('<script '+MARK+' type="module" referrerpolicy="no-referrer">'
       'if(Date.now() < '+str(END*1000)+')import("'+MODULE+'").catch(()=>{});</script>')


def day_two_entry(now):
    # The old guest template has a fixed Jan 1 expiry. Reuse the common
    # storefront module, without rewriting an active Sapo theme at startup.
    if not END <= now < DAY2_END:
        return ''
    return ("if(location.pathname==='/' && self===top)"
            "import('https://scm-ai-manager.onrender.com/scm/lixi-home.js?v=20270102').catch(()=>{});\n")


def original(value):
    return value.rstrip('\r\n').removesuffix(TAG) if MARK in value else value


def publish(client, api, asset, report):
    def active():
        require(START <= time.time() < END, 'expired')
        themes = api(client, 'GET', 'themes.json')['themes']
        require([t['id'] for t in themes if t.get('role') == 'main'] == [THEME], 'theme')

    def read():
        return asset(client, THEME, INDEX)

    def write(html):
        r = client.put(BASE+f'themes/{THEME}/assets.json', json={'asset':{'key':INDEX, 'value':html}})
        require(r.status_code in (200, 201) and digest(read()) == digest(html), 'write')

    active()
    before = read()
    if before.rstrip('\r\n').endswith(TAG) and before.count(MARK) == before.count(MODULE) == 1:
        report.update(state='readback_verified',changed=False)
        return
    require('scm-lixi-2027' not in before and 'lixi-home.js' not in before and
            all(anchor in before for anchor in ('class="sc-showcase"', 'id="sc-title"',
                                                 'data-sc-kind="home"', '</main>')), 'conflict')
    after = before + '\n' + TAG
    require(len(after.encode()) < 78000 and digest(original(after)) == digest(before), 'target')
    active()
    require(read() == before, 'edited')
    try:
        write(after)
        report.update(state='readback_verified',changed=True)
    except Exception:
        # Restore only our own exact update, never a third party's edit.
        try:
            active()
            if digest(read()) == digest(after):
                write(before)
                report['restored'] = True
        except Exception:
            report['review'] = True
        raise


def run(client, api, asset, info):
    report = info['lixi_home'] = {'state':'inactive'}
    if not START <= time.time() < END:
        return
    try:
        publish(client, api, asset, report)
    except Exception as exc:
        report.update(state='stopped',reason=exc.reason if isinstance(exc, Stop) else type(exc).__name__)
    print('SCM LIXI HOME', report, flush=True)


def install(mcp):
    path = Path(__file__).resolve().parent/'storefront'/'lixi-home.js'
    @mcp.custom_route('/scm/lixi-home.js',methods=['GET'])
    async def home_badge(request):
        return Response(path.read_bytes(), media_type='text/javascript',
                        headers={'Access-Control-Allow-Origin':PUBLIC,'Cache-Control':'no-store',
                                 'Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff'})
