"""Fixed one-time update for the verified Alena theme. No runtime paths or writes from MCP."""
import json
from pathlib import Path
TI = 1190063
BASE = Path(__file__).parent
LAYOUT='layouts/theme.bwt'
PASS='templates/password.bwt'
PRODUCT='templates/product.bwt'
CART='templates/cart.bwt'
PAGES={'templates/index.bwt':'home','templates/search.bwt':'search',
       'templates/collection.bwt':'collection','templates/list_collections.bwt':'list'}

def once(s,a,b):
    if s.count(a)!=1:
        raise ValueError('Source differs from Alena snapshot')
    return s.replace(a,b,1)

def prepare(data,old):
    font="{{ 'scm26-fonts.css' | asset_url | stylesheet_tag }}"
    style="{{ 'scm26-store.css' | asset_url | stylesheet_tag }}"
    aux={'assets/scm26-fonts.css':data['fonts.css'],'assets/scm26-store.css':data['store.css']+'\n'+data['small.css']}
    for item in ['view','script','head','foot','tile','detail']:
        aux['snippets/scm26-'+item+'.bwt']=data[item+'.bwt']
    changed={}
    layout=once(old[LAYOUT],'<body>','<body class="scm26" id="top">')
    layout=once(layout,"include 'header'","include 'scm26-head'")
    layout=once(layout,"include 'footer'","include 'scm26-foot'")
    layout=once(layout,'</head>',font+'\n'+style+'\n</head>')
    layout=once(layout,'</body>',"{% include 'scm26-script' %}\n</body>")
    changed[LAYOUT]=layout
    for key,n in PAGES.items():
        changed[key]=data[n+'.bwt']
    changed[PRODUCT]="{% if product.id == 100249666 and product.variants.size == 1 and product.images.size == 20 %}\n{% include 'scm26-detail' %}\n{% else %}\n"+old[PRODUCT]+"\n{% endif %}"
    changed[CART]=once(old[CART],'<div class="main container cartpcstyle">','<div class="main container cartpcstyle"><div class="s-ui" style="padding:12px 0 24px"><h1 class="s-title">Giỏ hàng</h1></div>')
    entry=once(old[PASS],'</head>','<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n'+font+'\n<style>'+data['entry.css']+'</style></head>')
    entry=once(entry,'<h1>{{ store.name }}</h1>','<img width="88" height="68" src="'+data['logo.txt']+'" alt="SCM"><h1>SCM Hobby Store</h1>')
    entry=once(entry,'value="Nhập"','value="Vào cửa hàng"')
    if entry.split("{% form 'store_password' %}")[1].split('{% endform %}')[0].replace('value="Vào cửa hàng"','value="Nhập"')!=old[PASS].split("{% form 'store_password' %}")[1].split('{% endform %}')[0]:
        raise ValueError('Password form changed')
    changed[PASS]=entry
    return aux, changed

def deploy(client,api,get_asset,digest,report,JobError):
    data=json.loads((BASE/'scm_v2.json').read_text('utf-8'))
    def ready():
        t=api(client,'GET',f'themes/{TI}.json').get('theme',{})
        if t.get('id')!=TI or t.get('role')!='main' or t.get('processing'):
            raise JobError('Expected active Alena theme not ready')
    ready()
    def read(k):
        return get_asset(client,TI,k)
    def same(x,y):
        return digest(x)==digest(y)
    def put(k,v):
        api(client,'PUT',f'themes/{TI}/assets.json',{'asset':{'key':k,'value':v}})
        for _ in range(3):
            if same(read(k),v):return
        raise JobError('Readback failed: '+k)
    old={}
    report['state']='preflight'
    for k in [LAYOUT,*PAGES,PRODUCT,CART,PASS]:
        old[k]=read(k)
        if digest(old[k])!=data['previous'][k]:
            if k==LAYOUT and digest(old[k])==data['targets'][k]:
                report['state']='installed_no_write'
                return
            raise JobError('Source mismatch: '+k)
    aux,changed=prepare(data,old)
    if {k:digest(v) for k,v in {**aux,**changed}.items()} != data['targets']:
        raise JobError('Build verification failed')
    report['state']='staging'
    assets=api(client,'GET',f'themes/{TI}/assets.json').get('assets')
    if not isinstance(assets,list) or not any(x.get('key')==LAYOUT for x in assets):
        raise JobError('Unexpected asset index')
    keys={x.get('key') for x in assets}
    for k,v in aux.items():
        report['file']=k
        if k not in keys:
            put(k,v)
        elif not same(read(k),v):
            raise JobError('Asset name already used: '+k)
        report['verified']+=1
    ready()
    report['state']='applying'
    written=[]
    try:
        for k,v in changed.items():
            report['file']=k
            if not same(read(k),old[k]):
                raise JobError('Concurrent edit: '+k)
            written.append(k)
            put(k,v)
            report['verified']+=1
        ready()
        for k in changed:
            if digest(read(k))!=data['targets'][k]:
                raise JobError('Final verification failed: '+k)
        report['state']='live_verified'
        report.pop('file',None)
    except Exception:
        report['state']='rolling_back'
        review=[]
        for k in reversed(written):
            try:
                now=read(k)
                if same(now,changed[k]):put(k,old[k])
                elif not same(now,old[k]):review.append(k)
            except Exception:
                review.append(k)
        report['state']='rollback_review' if review else 'originals_restored'
        report['review']=review
        raise

