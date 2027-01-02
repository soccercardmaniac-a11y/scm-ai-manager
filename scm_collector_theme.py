"""One short-lived, reversible addition to the active storefront header."""
import re
import time
import httpx
from auction_release import BASE, THEME, PUBLIC
from scm_identity import require, Stop
from scm_portal import digest
from scm_storefront import HEAD

UNTIL = 1798862500
MARK = 'id="scm-collect-v1"'
BLOCK = '\n<script '+MARK+' type="module" referrerpolicy="no-referrer" src="https://scm-ai-manager.onrender.com/scm/collect.js?v=1"></script>'

def render(old):
    require(old.count('id="sc-notice-bell"')==1 and '</header>' in old and
            'id="sc-notice-style"' in old,'anchor')
    if MARK in old:
        require(old.count(MARK)==1 and BLOCK.strip() in old,'conflict')
        return old
    require('/scm/collect.js' not in old and len((old+BLOCK).encode())<78000,'target')
    return old+BLOCK

def run(client,api,asset,theme_info,engine):
    report=theme_info['collector']={'state':'inactive'}
    if not 0<UNTIL-time.time()<3600:return
    def active():
        require(0<UNTIL-time.time()<3600,'expired')
        require([t['id'] for t in api(client,'GET','themes.json')['themes'] if t['role']=='main']==[THEME],'theme')
    def get():return asset(client,THEME,HEAD)
    def put(html):
        r=client.put(BASE+f'themes/{THEME}/assets.json',json={'asset':{'key':HEAD,'value':html}})
        require(r.status_code in (200,201) and digest(get())==digest(html),'write')
    try:
        require(engine.db and engine.db.desk and engine.db.bid_mode and engine.info.get('backup')=='verified','ledger')
        with engine.db.tx() as tx:
            tx.one('SELECT 1 FROM scma_follow LIMIT 1')
            tx.one('SELECT 1 FROM scma_collection_card LIMIT 1')
        active()
        old=get()
        after=render(old)
        if old!=after:
            active()
            require(get()==old,'edited')
            put(after)
        report['state']='readback_verified'
        with httpx.Client(timeout=8,trust_env=False,follow_redirects=False) as web:
            for delay in (0,2,5):
                if delay:time.sleep(delay)
                r=web.get(PUBLIC+'/',params={'scmview':str(time.time_ns())})
                if r.status_code!=200 or MARK not in r.text:continue
                if r.text.count(MARK)>1 or re.search(r'Liquid (?:syntax )?error',r.text,re.I):
                    if old!=after:
                        active()
                        if digest(get())==digest(after):
                            put(old)
                            report['state']='restored'
                    raise Stop('render')
                report['state']='live_verified'
                break
    except Exception as exc:
        report['reason']=exc.reason if isinstance(exc,Stop) else type(exc).__name__
    print('SCM COLLECTOR THEME',report,flush=True)
