"""Version-pinned release of just the SCM auction template."""
from pathlib import Path
import time,re,json,hashlib,httpx,secrets,base64
from auction_release import BASE,THEME,ALT,PUBLIC,bundle
from scm_identity import require,Stop,identity_key
ROOT=Path(__file__).resolve().parent
PRACTICE='895c0d78b50f80f4581c3b5828058806608b416620c31a185af3f7ec6018f57d'
MARK='SCM-PORTAL-20'
def digest(v):
    return hashlib.sha256(v.replace('\r\n','\n').lstrip('\ufeff').rstrip('\r\n').encode()).hexdigest()

def practice_parts(base):
    require(digest(base)==PRACTICE,'changed')
    return (base.split('<style>',1)[1].split('</style>',1)[0],
            base.split('<script>',1)[1].split('</script>',1)[0])

def sandbox_js():
    # Load styles for the optional simulator only when that panel is opened.
    css,js=practice_parts(bundle())
    return ('(()=>{const s=document.createElement("style");s.textContent='+
            json.dumps(css)+';document.getElementById("scm-auction").prepend(s)})();\n'+js)

def compact_js():
    return (ROOT/'auction'/'compact.js').read_bytes()

def template():
    def read(key):return (ROOT/'auction'/('member.'+key)).read_text(encoding='utf-8')
    css,js=read('css'),read('js')
    # Sapo limits template size. Preserve line boundaries and literal content.
    if chr(96) not in js and not any(line.endswith(chr(92)) for line in js.splitlines()):
        js=re.sub(r'(?m)^[ \t]+','',js)
    require(not any(s in css+js for s in ('{{','{%','</script','</style','localStorage','sessionStorage','document.cookie')),'unsafe')
    base=bundle()
    require(digest(base)==PRACTICE,'changed')
    page=read('bwt').replace('/*SCM_PORTAL_CSS*/',css).replace('/*SCM_PORTAL_JS*/',js).replace('__PORTAL_VERSION__',MARK)
    page=page.replace('__COMPACT_HASH__','sha384-'+base64.b64encode(hashlib.sha384(compact_js()).digest()).decode())
    practice_css,practice_js=practice_parts(base)
    base=base.replace('<main id="scm-auction"','<main hidden id="scm-auction"').replace('<h1>Đấu giá thẻ</h1>','<h2>Tập trả giá</h2>')
    # The legacy local simulator is only used on request. Keep its script
    # separate and pin the exact reviewed bytes to avoid growing Sapo's page.
    integrity=base64.b64encode(hashlib.sha384(sandbox_js().encode()).digest()).decode()
    base=base.replace('<script>'+practice_js+'</script>','').replace('<style>'+practice_css+'</style>','')
    result=page.replace('__PRACTICE_HASH__','sha384-'+integrity)+'\n'+base
    require(result.count('__SERVER_ONLY__')==1 and len(result.encode())<78000,'size')
    return result

def publish(client,api,asset,secret,report):
    cfg=ROOT/'portal_release.json'
    if not cfg.exists():return
    job=json.loads(cfg.read_text())
    if not job:return
    if not 0<int(job['expires'])-time.time()<3600:return
    sk=identity_key(secret)
    def read():return asset(client,THEME,ALT)
    def put(content):
        r=client.put(BASE+f'themes/{THEME}/assets.json',json={'asset':{'key':ALT,'value':content}})
        require(r.status_code in (200,201),'write')
        require(digest(read())==digest(content),'readback')
    def active():
        require([t['id'] for t in api(client,'GET','themes.json')['themes'] if t.get('role')=='main']==[THEME],'theme')
    active()
    base=read()
    raw=template()
    require(digest(raw)==job['next'],'artifact')
    proposed=raw.replace('__SERVER_ONLY__',sk)
    if digest(base)==digest(proposed):return
    require(digest(base.replace(sk,'__SERVER_ONLY__'))==job['previous'],'conflict')
    require(read()==base,'edit')
    try:
        put(proposed)
        require(verify_public(report,secret),'public')
    except Exception:
        active()
        if digest(read())==digest(proposed):
            put(base)
            report['restored']=True
        raise

def verify_public(report,secret):
    sk=identity_key(secret)
    with httpx.Client(timeout=12,trust_env=False,follow_redirects=False) as client:
        for attempt in range(4):
            r=client.get(PUBLIC+'/dau-gia',params={'scmview':str(time.time_ns())},headers={'Cache-Control':'no-cache'})
            t=r.text
            ok=(r.status_code==200 and MARK in t and 'id="scm-live"' in t and 'id="scm-auction"' in t
                and 'data-scm-account="guest"' in t and '<template id="sl-proof">' not in t.split('<section id="scm-live"',1)[-1].split('<script>',1)[0] and sk not in t
                and 'Nạp tiền vào ví SCM' in t and 'id="sl-demo"' in t and 'Kích hoạt ví đấu giá' in t and 'class="scm-au-nav"' in t)
            report.update(public_http=r.status_code,guest_verified=ok,rendered=MARK in t,nav_visible='class="scm-au-nav"' in t)
            if ok:
                report['challenge_pages']=0
                for start in (100000000,500000000):
                    page=start+secrets.randbelow(400000000)
                    sample=client.get(PUBLIC+'/dau-gia',params={'page':page},headers={'Cache-Control':'no-cache'})
                    if sample.status_code!=200 or sk in sample.text or f'id="sl-page">{page}</span>' not in sample.text:
                        report['challenge_http']=sample.status_code
                        return False
                    report['challenge_pages']+=1
                return True
            time.sleep(1)
    return False

def start(key,secret,api,asset,report):
    try:
        with httpx.Client(auth=(key,secret),timeout=20,trust_env=False,follow_redirects=False) as c:
            publish(c,api,asset,secret,report)
        report['state']='live_verified' if verify_public(report,secret) else 'review'
    except Exception as e:
        report.update(state='stopped',reason=e.reason if isinstance(e,Stop) else type(e).__name__)
