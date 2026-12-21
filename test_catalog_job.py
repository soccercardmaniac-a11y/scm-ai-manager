import copy, json, hashlib, tempfile
from pathlib import Path
from datetime import datetime, timezone, timedelta
import catalog_job as c
class Stop(Exception): pass
class Response:
    status_code=200
    def __init__(self,data): self.data=data
    def json(self): return self.data
class Store:
    def __init__(self):
        self.products=[]; self.images=[]; self.collects=[]; self.writes=[]
    def request(self,method,url,json):
        path=url.split('/admin/')[1]; self.writes.append((method,path))
        if path=='products.json':
            p=copy.deepcopy(json['product']); p['id']=55; self.products.append(p); return Response({'product':p})
        if path.endswith('images.json'):
            i=json['image']; row={'id':len(self.images)+100,'src':'https://cdn.example/'+i['filename'],'position':len(self.images)+1}; self.images.append(row); return Response({'image':row})
        if path=='collects.json':
            self.collects.append(json['collect']); return Response({'collect':json['collect']})
        if path=='products/55.json' and method=='PUT':
            self.products[0].update(json['product']); return Response({'product':self.products[0]})
        raise AssertionError(path)
def read(client,method,path,params=None):
    if path.endswith('images.json'): return {'images':copy.deepcopy(client.images)}
    if path=='products/55.json': return {'product':copy.deepcopy(client.products[0])}
    raise AssertionError(path)
def listed(client,typ,**kw):
    if typ=='products': return copy.deepcopy(client.products)
    if typ=='custom_collections': return [{'id':1,'alias':'box-pack'},{'id':2,'alias':'football-cards'}]
    if typ=='collects': return [x for x in client.collects if all(x[k]==v for k,v in kw.items())]
    raise AssertionError(typ)
def one(data,key): return data[key]
with tempfile.TemporaryDirectory() as d:
    c.BASE=Path(d); c.JOB=c.BASE/'catalog_request.json'; (c.BASE/'media').mkdir()
    p=c.BASE/'media'/'test-box-01.webp'; p.write_bytes(b'RIFF0000WEBP0000')
    now=datetime.now(timezone.utc)
    req={'job_id':'job-test-001','expires_at':(now+timedelta(hours=2)).isoformat(),'name':'Test Box','alias':'test-box','sku':'TEST01','price':1000,'inventory':6,'vendor':'DAKA','product_type':'Football Cards','description':'Test','collections':['box-pack','football-cards'],'images':[{'file':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}]}
    c.JOB.write_text(json.dumps(req)); c.time.sleep=lambda _:None
    store=Store(); out={}
    c.run_catalog_job(store,read,listed,one,out,Stop,now)
    assert out['state']=='published_verified' and out['images_verified']==1 and len(store.collects)==2
    n=len(store.writes); store.products[0]['variants'][0]['inventory_quantity']=4
    c.run_catalog_job(store,read,listed,one,{},Stop,now); assert len(store.writes)==n
    store2=Store(); store2.products=copy.deepcopy(store.products); store2.products[0]['tags']='unrelated'
    try: c.run_catalog_job(store2,read,listed,one,{},Stop,now)
    except Stop: pass
    else: raise AssertionError('unrelated existing product not blocked')
    assert store2.writes==[]
    out={}; c.run_catalog_job(Store(),read,listed,one,out,Stop,now+timedelta(days=2)); assert out['state']=='expired_or_invalid_window'
    c.JOB.unlink(); out={}; c.run_catalog_job(Store(),read,listed,one,out,Stop,now); assert out['state']=='idle'
    print('PASS: create, image/link verification, publish, retry no inventory reset, conflict, expiration, idle')
    c.JOB.write_text(json.dumps(dict(req,inventory=596,compare_at_price=1500,variants=[{'sku':'TEST01','option1':'Trắng trong','inventory':215},{'sku':'TEST02','option1':'Xanh trắng trong','inventory':381}])))
    s=Store(); out={}
    c.run_catalog_job(s,read,listed,one,out,Stop,now)
    assert out['state']=='published_verified' and out['compare_at_price']==1500
    assert [(v['option1'],v['inventory_quantity'],v['compare_at_price']) for v in s.products[0]['variants']]==[('Trắng trong',215,1500),('Xanh trắng trong',381,1500)]
    assert s.products[0]['options']==[{'name':'Màu sắc'}]
    n=len(s.writes); s.products[0]['variants'][1]['inventory_quantity']=380
    c.run_catalog_job(s,read,listed,one,{},Stop,now); assert len(s.writes)==n
    print('PASS: two variants, compare price, independent stocks, retry no stock reset')
    c.JOB.write_text(json.dumps(dict(req,inventory=8,option_name='Phân loại',variants=[{'sku':'TEST01','option1':'Bóng đá - 1 pack','inventory':2,'price':75000},{'sku':'TEST02','option1':'Bóng đá - 1 box','inventory':2,'price':220000},{'sku':'TEST03','option1':'Bóng rổ - 1 pack','inventory':2,'price':75000},{'sku':'TEST04','option1':'Bóng rổ - 1 box','inventory':2,'price':220000}])))
    s=Store(); out={}
    c.run_catalog_job(s,read,listed,one,out,Stop,now)
    assert out['state']=='published_verified'
    assert [v['price'] for v in s.products[0]['variants']]==[75000,220000,75000,220000]
    assert s.products[0]['options']==[{'name':'Phân loại'}]
    print('PASS: distinct variant prices and custom option name')
