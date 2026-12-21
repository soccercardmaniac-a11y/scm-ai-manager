"""SCM catalog deploy jobs. No HTTP write methods exposed.
Jobs are explicitly committed by a repository writer and expire.
Only creates a new product; no delete, price or stock resets.
"""
import base64
import hashlib
import json
import os
import time
import re
from pathlib import Path
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import urlsplit

BASE = Path(__file__).resolve().parent
JOB = BASE / 'catalog_request.json'

def run_catalog_job(client, read, list_all, one, out, fail, now=None):
    if not JOB.is_file():
        out['state'] = 'idle'
        return
    out['state'] = 'preflight'
    now = now or datetime.now(timezone.utc)
    j = json.loads(JOB.read_text(encoding='utf-8'))
    required = {'job_id','expires_at','name','alias','sku','price','inventory','vendor','product_type','description','collections','images'}
    if not isinstance(j,dict) or not required <= j.keys() or j.keys() - required - {'grams','variants','compare_at_price','option_name'}:
        raise fail('Invalid catalog request fields')
    if not re.fullmatch(r'[a-z0-9-]{8,64}',j['job_id']) or not re.fullmatch(r'[a-z0-9-]{3,140}',j['alias']) or not re.fullmatch(r'[A-Za-z0-9_-]{3,80}',j['sku']):
        raise fail('Invalid identity')
    out['job_id'] = j['job_id']
    until = datetime.fromisoformat(j['expires_at'].replace('Z','+00:00'))
    if until <= now or (until-now).total_seconds() > 86400:
        out['state'] = 'expired_or_invalid_window'
        return
    for k,n in [('price',1000000000),('inventory',100000),('grams',50000)]:
        if k in j and (type(j[k]) is not int or not 0 < j[k] <= n):
            raise fail('Invalid '+k)
    for k,n in [('name',250),('vendor',100),('product_type',100),('description',15000)]:
        if not isinstance(j[k],str) or not j[k].strip() or len(j[k]) > n:
            raise fail('Invalid '+k)
    if 'compare_at_price' in j and (type(j['compare_at_price']) is not int or not j['price'] < j['compare_at_price'] <= 1000000000):
        raise fail('Invalid compare price')
    multi='variants' in j
    specs=j.get('variants',[{'sku':j['sku'],'inventory':j['inventory']}])
    if multi:
        if not isinstance(specs,list) or not 2 <= len(specs) <= 10:
            raise fail('Invalid variants')
        for s in specs:
            if not isinstance(s,dict) or not {'sku','inventory','option1'} <= set(s) or set(s)-{'sku','inventory','option1','price'} or not isinstance(s['sku'],str) or not re.fullmatch(r'[A-Za-z0-9_-]{3,80}',s['sku']) or type(s['inventory']) is not int or not 0 < s['inventory'] <= 100000 or not isinstance(s['option1'],str) or not 1 <= len(s['option1'].strip()) <= 80:
                raise fail('Invalid variant')
            if 'price' in s and (type(s['price']) is not int or not 0 < s['price'] <= 1000000000 or ('compare_at_price' in j and j['compare_at_price'] <= s['price'])):
                raise fail('Invalid variant price')
        if 'option_name' in j and (not isinstance(j['option_name'],str) or not 1 <= len(j['option_name'].strip()) <= 80):
            raise fail('Invalid option name')
        if len({s['sku'].casefold() for s in specs})!=len(specs) or len({s['option1'].casefold() for s in specs})!=len(specs) or sum(s['inventory'] for s in specs)!=j['inventory'] or specs[0]['sku']!=j['sku']:
            raise fail('Conflicting variants')
    bysku={s['sku']:s for s in specs}
    skus={s.casefold() for s in bysku}
    # Only the authorized local files referenced by the committed job.
    if not isinstance(j['images'],list) or not 1 <= len(j['images']) <= 20:
        raise fail('Invalid images')
    img = []
    for x in j['images']:
        if set(x) != {'file','sha256'} or not re.fullmatch(r'[a-z0-9-]{5,90}\.(jpg|jpeg|png|webp)',x['file']):
            raise fail('Invalid image filename')
        p = BASE / 'media' / x['file']
        data = p.read_bytes()
        if not 1 <= len(data) <= 8_000_000 or hashlib.sha256(data).hexdigest() != x['sha256']:
            raise fail('Image missing or modified')
        if not (data.startswith(b'\xff\xd8\xff') or data.startswith(b'\x89PNG\r\n\x1a\n') or (data.startswith(b'RIFF') and data[8:12]==b'WEBP')):
            raise fail('Invalid image bytes')
        img.append((x['file'],data))
    if len({f for f,d in img}) != len(img):
        raise fail('Duplicate image filenames')
    aliases=j['collections']
    if not isinstance(aliases,list) or not 1 <= len(aliases) <= 10 or len(set(aliases)) != len(aliases) or not all(isinstance(a,str) and re.fullmatch(r'[a-z0-9-]{2,100}',a) for a in aliases):
        raise fail('Invalid collections')
    custom=list_all(client,'custom_collections')
    ids=[]
    for a in aliases:
        match=[x['id'] for x in custom if x.get('alias')==a]
        if len(match)!=1:
            raise fail('Collection missing or ambiguous: '+a)
        ids.append(match[0])
    marker='scm-job-'+j['job_id']
    done=marker+'-completed'
    def tags(p):
        return {v.strip() for v in str(p.get('tags') or '').split(',')}
    def identity(p):
        vs=p.get('variants') or []
        return (p.get('alias')==j['alias'] and p.get('name')==j['name'] and len(vs)==len(specs)
                and {v.get('sku') for v in vs}==set(bysku)
                and (not multi or all(v.get('option1')==bysku[v['sku']]['option1'] for v in vs)))
    def draft_values(p):
        if not identity(p): return False
        return all(Decimal(str(v['price']))==bysku[v['sku']].get('price',j['price']) and int(v['inventory_quantity'])==bysku[v['sku']]['inventory']
                and v.get('requires_shipping') is True and v.get('inventory_management')=='bizweb'
                and v.get('inventory_policy')=='deny' and ('grams' not in j or int(v['grams'])==j['grams'])
                and ('compare_at_price' not in j or Decimal(str(v['compare_at_price']))==j['compare_at_price'])
                for v in p['variants'])
    def write(method,path,payload):
        # Only fixed endpoints and an authenticated Sapo client, never MCP parameters.
        if not ((method=='POST' and (path in ('products.json','collects.json') or re.fullmatch(r'products/[0-9]+/images\.json',path))) or
                (method=='PUT' and re.fullmatch(r'products/[0-9]+\.json',path))):
            raise fail('Catalog write refused')
        time.sleep(0.4)
        r=client.request(method,'https://scmgroup.mysapo.net/admin/'+path,json=payload)
        if not 200 <= r.status_code < 300:
            raise fail(f'{method} {path}: HTTP {r.status_code}')
        return r.json()
    matches=[p for p in list_all(client,'products') if p.get('alias')==j['alias'] or str(p.get('name') or '').casefold()==j['name'].casefold() or any(str(v.get('sku') or '').casefold() in skus for v in p.get('variants') or [])]
    if len(matches)>1: raise fail('Duplicate product conflict; no writes')
    if matches:
        pid=matches[0]['id']
        p=one(read(client,'GET',f'products/{pid}.json'),'product')
        if not identity(p) or marker not in tags(p): raise fail('Existing product not owned by this job; no writes')
        if done in tags(p) or p.get('published_on'):
            out.update(state='already_completed_no_write',product_id=pid,alias=p['alias'],published=bool(p.get('published_on')))
            return
    else:
        variants=[]
        for s in specs:
            variant={'sku':s['sku'],'price':s.get('price',j['price']),'requires_shipping':True,'inventory_management':'bizweb','inventory_policy':'deny','inventory_quantity':s['inventory']}
            if multi: variant['option1']=s['option1']
            if 'compare_at_price' in j: variant['compare_at_price']=j['compare_at_price']
            if 'grams' in j: variant.update(grams=j['grams'],weight=j['grams'],weight_unit='g')
            variants.append(variant)
        product={'name':j['name'],'alias':j['alias'],'content':j['description'],'vendor':j['vendor'],'product_type':j['product_type'],'tags':marker,'published_on':None,'variants':variants}
        if multi: product['options']=[{'name':j.get('option_name','Màu sắc')}]
        pid=one(write('POST','products.json',{'product':product}),'product')['id']
        p=one(read(client,'GET',f'products/{pid}.json'),'product')
        if p.get('published_on'):
            write('PUT',f'products/{pid}.json',{'product':{'id':pid,'published_on':None}})
            raise fail('Unexpected publication: attempted hide, review')
    out.update(product_id=pid,alias=j['alias'],state='draft_check')
    if not draft_values(p): raise fail('Draft price, stock, identity or shipping mismatch')
    path=f'products/{pid}/images.json'
    def read_images():
        rows=read(client,'GET',path,params={'limit':100}).get('images')
        if not isinstance(rows,list) or len(rows)>len(img): raise fail('Unexpected images')
        rows=sorted(rows,key=lambda x:int(x['position']))
        for i,row in enumerate(rows):
            basename=urlsplit(row['src']).path.rsplit('/',1)[-1].lower()
            if not row.get('id') or int(row['position'])!=i+1 or not basename.startswith(img[i][0].rsplit('.',1)[0].lower()+'.'):
                raise fail('Image mismatch; no replacement')
        return rows
    out['state']='uploading'
    for i,(fn,data) in enumerate(img):
        rows=read_images()
        if len(rows)>i: continue
        if len(rows)!=i: raise fail('Unexpected image count')
        commit=os.environ.get('RENDER_GIT_COMMIT','')
        methods=[]
        if re.fullmatch(r'[0-9a-f]{40}',commit):
            methods.append({'src':'https://raw.githubusercontent.com/soccercardmaniac-a11y/scm-ai-manager/'+commit+'/media/'+fn})
        methods.append({'attachment':base64.b64encode(data).decode('ascii'),'filename':fn,'position':i+1})
        for n, payload in enumerate(methods):
            try:
                write('POST',path,{'image':payload})
            except Exception as exc:
                if len(read_images())==i+1: break
                if n+1<len(methods) and 'HTTP 422' in str(exc): continue
                raise
            if len(read_images())==i+1: break
            raise fail('Image readback failed; no repeat upload')
        if len(read_images())!=i+1: raise fail('Image verification failed')
        out['images_verified']=i+1
    out['images_verified']=len(read_images())
    out['state']='linking'
    for a,cid in zip(aliases,ids):
        def linked():
            return any(r['product_id']==pid and r['collection_id']==cid for r in list_all(client,'collects',product_id=pid,collection_id=cid))
        if not linked(): write('POST','collects.json',{'collect':{'product_id':pid,'collection_id':cid}})
        if not linked(): raise fail('Collection readback failed: '+a)
    p=one(read(client,'GET',f'products/{pid}.json'),'product')
    if not draft_values(p) or p.get('published_on') or marker not in tags(p): raise fail('Draft changed before publication')
    out.update(state='publishing',links_verified=len(ids))
    write('PUT',f'products/{pid}.json',{'product':{'id':pid,'published_on':now.isoformat(timespec='seconds'),'tags':', '.join(sorted(tags(p)|{done}))}})
    p=one(read(client,'GET',f'products/{pid}.json'),'product')
    if not p.get('published_on') or not identity(p) or done not in tags(p) or not draft_values(p): raise fail('Publish verification failed')
    out.update(state='published_verified',price=j['price'],inventory=j['inventory'],published=True)
    if multi: out['variants']=specs
    if 'compare_at_price' in j: out['compare_at_price']=j['compare_at_price']
