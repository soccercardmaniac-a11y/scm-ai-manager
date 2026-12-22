from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from datetime import datetime,timedelta,timezone
import json, hashlib,sys
import auction_release as ar

def digest(v):return hashlib.sha256(v.replace('\r\n','\n').lstrip('\ufeff').rstrip('\r\n').encode()).hexdigest()
def mock_head():
    if Path('scm_v2.json').exists():return json.loads(Path('scm_v2.json').read_text())['head.bwt']
    return Path('header.original').read_text()

class Shop:
    def __init__(self):
        self.assets={ar.NAV:mock_head(),ar.PAGE:'<article>{{ page.content }}</article>'}
        self.pages=[dict(alias=ar.SLUG,title=ar.TITLE,content=ar.COPY,template_layout='page.scmauction',published_on='now')]
        self.assets[ar.ALT]=ar.bundle()
        self.writes=[]
        self.mode='normal'
    def api(self,client,method,path,params):
        assert method=='GET'
        return {'themes':[{'id':ar.THEME,'role':'main'}],'pages':self.pages,'assets':[{'key':k} for k in self.assets]}
    def asset(self,client,theme,key):
        return self.assets[key]
    def check(self,phase):
        if not self.pages:return (404,False,False,False,False)
        has=(self.mode=='normal' or (self.mode=='wrap' and 'scm-auction' in self.assets[ar.PAGE]))
        return (200,has,has,'scm-au-nav' in self.assets[ar.NAV],not has)
    def put(self,url,json):
        assert url==ar.BASE+'themes/%s/assets.json'%ar.THEME
        key=json['asset']['key']
        self.writes.append(key)
        self.assets[key]=json['asset']['value']
        return SimpleNamespace(status_code=200)
    def post(self,url,json):
        assert url==ar.BASE+'pages.json'
        page=json['page'].copy()
        self.writes.append('page')
        page['published_on']='now'
        if self.mode!='normal':page['template_layout']=None
        self.pages.append(page)
        return SimpleNamespace(status_code=201,json=lambda:{'page':page})
    def run(self):
        out={}
        with patch.object(ar,'check_page',self.check),patch.object(ar.time,'sleep',lambda t:None):
            ar.release(self,self.api,self.asset,digest,out)
        return out

def run():
    with TemporaryDirectory() as d,patch.object(ar,'ROOT',Path(d)),patch.object(ar,'PAGE_HASH',digest(Shop().assets[ar.PAGE])):
        assert Shop().run()['state']=='idle'
        def request(sec):
            (Path(d)/'auction_request.json').write_text(json.dumps({'release':'scm-auction-practice-v1','valid_until':(datetime.now(timezone.utc)+timedelta(seconds=sec)).isoformat()}))
        request(-5)
        assert Shop().run()['state']=='expired'
        request(1200)
        for mode in ['normal','fail']:
            s=Shop()
            s.mode=mode
            out=s.run()
            if mode=='fail':
                assert out['state']=='stopped' and s.assets[ar.NAV]==mock_head() and digest(s.assets[ar.PAGE])==ar.PAGE_HASH
                continue
            assert out['state']=='live_verified',out
            assert ar.reverse_nav(s.assets[ar.NAV])==mock_head()
            writes=s.writes[:]
            assert s.run()['state']=='live_verified' and s.writes==writes
            assert writes==[ar.NAV]
        s=Shop()
        s.pages=[dict(alias='dau-gia',title='different')]
        assert s.run()['reason']=='page_conflict' and not s.writes
        s=Shop()
        s.assets[ar.NAV]+='other'
        assert s.run()['reason']=='nav_conflict' and not s.writes
    print('PASS: practice-only page, template, unchanged siblings, safe retry, rollback, protected edits, expiry')
if __name__=='__main__':run()
