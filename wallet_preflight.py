"""Bounded capability check for SCM's own auction template. No buyer data."""
from pathlib import Path
from importlib.util import find_spec
import os,time,re,hmac,hashlib,httpx
from auction_release import THEME,ALT,BASE,PUBLIC,bundle,require,Stop
PROBE="""<span hidden aria-hidden="true" data-scm-ready="probe-v2" data-mac="{{ 'scm-example' | hmac_sha256: 'scm-probe-v1' | escape }}" data-stamp="{{ 'now' | date: '%s' | escape }}" data-clock="{{ 'now' | date: '%Y%m%d%H%M%S' | escape }}" data-hash="{{ 'scm-example' | sha256 | escape }}"></span>"""
def check(client,api,read,digest,report):
    report.update(state='preflight',tag='wallet-check',mode='practice_only',money=False,
                  database_configured=any(os.getenv(k) for k in ('SCM_AUCTION_DB','DATABASE_URL','SCM_AUCTION_DSN')),
                  persistent_volume=any(os.path.ismount(p) for p in ('/var/data','/data','/opt/render/project/data')),
                  drivers=[n for n in ('psycopg','psycopg2','asyncpg','pg8000','cryptography') if find_spec(n)])
    if time.time()>1797929474:report['state']='expired';return
    def get():return read(client,THEME,ALT)
    def put(v):
        r=client.put(BASE+f'themes/{THEME}/assets.json',json={'asset':{'key':ALT,'value':v}})
        require(200<=r.status_code<300,'update')
    def verify(flag):
        with httpx.Client(timeout=8,follow_redirects=False,trust_env=False) as browser:
            for i in range(3):
                r=browser.get(PUBLIC+'/dau-gia',params={'scmview':str(time.time_ns())},headers={'Cache-Control':'no-cache'})
                if r.status_code==200 and 'id="scm-auction"' in r.text and 'data-scm-account="guest"' in r.text and ('data-scm-ready="probe-v2"' in r.text)==flag:return r.text
                time.sleep(1)
        return ''
    require([t['id'] for t in api(client,'GET','themes.json')['themes'] if t.get('role')=='main']==[THEME],'theme')
    original=get()
    base=bundle()
    require(digest(base)=='895c0d78b50f80f4581c3b5828058806608b416620c31a185af3f7ec6018f57d','version')
    candidate=base+'\n'+PROBE
    require(digest(original) in (digest(base),digest(candidate)),'template')
    try:
        if digest(original)==digest(base):
            require(get()==original,'changed')
            put(candidate)
        src=verify(True)
        report['test_visible']=bool(src)
        def attr(k):
            m=re.search('data-'+k+'="([^"]{0,100})"',src)
            return m[1] if m else ''
        report.update(hmac_ok=attr('mac').lower()==hmac.digest(b'scm-probe-v1',b'scm-example','sha256').hex(),
            sha_ok=attr('hash').lower()==hashlib.sha256(b'scm-example').hexdigest(),
            unix_clock_ok=attr('stamp').isdigit() and abs(int(attr('stamp'))-time.time())<120,
            date_ok=attr('clock').isdigit() and len(attr('clock'))==14)
    finally:
        if digest(get())==digest(candidate):put(base)
        report['restored']=digest(get())==digest(base)
    report['state']='live_verified' if report['restored'] and verify(False) else 'review'
