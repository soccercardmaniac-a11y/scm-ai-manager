"""Prepare just the unpublished, zero-stock, non-shippable Sapo deposit item. No orders."""
from pathlib import Path
import time,json
from scm_identity import ADMIN,require,Stop
from scm_evidence import HOLD,vnd,canonical_id
SKU='SCM-AUCTION-HOLD-20000'
NAME='SCM · Đặt cọc tham gia đấu giá 20.000đ'
ALIAS='scm-dat-coc-dau-gia-20000'
TAG='scm-wallet-hold-v1'
def proposed():
    return {'name':NAME,'alias':ALIAS,'published_on':None,'product_type':'Đặt cọc đấu giá','vendor':'SCM Hobby Store',
            'tags':TAG,'content':'<p>Chỉ thanh toán khoản cọc này từ trang đấu giá khi đã có mã phiên hợp lệ. Mỗi người cọc một lần trong một phiên. Không áp dụng mã ưu đãi hoặc phí giao hàng.</p>',
            'variants':[{'sku':SKU,'price':HOLD,'requires_shipping':False,'inventory_management':'bizweb','inventory_quantity':0,'inventory_policy':'deny'}]}
def prepare(c,api,listing,info,job):
    if not job or job.get('item')!=SKU or not 0<int(job.get('expires',0))-time.time()<=1800:return
    def owned(p):
        return (p.get('alias')==ALIAS and p.get('name')==NAME and TAG in str(p.get('tags') or '') and
                len(p.get('variants') or [])==1 and p['variants'][0].get('sku')==SKU)
    rows=[p for p in listing(c,'products') if p.get('alias')==ALIAS or p.get('name')==NAME or
          any(str(v.get('sku','')).upper()==SKU for v in (p.get('variants') or []))]
    require(len(rows)<=1,'conflict')
    if rows:
        require(owned(rows[0]),'conflict')
        pid=canonical_id(rows[0]['id'])
    else:
        r=c.post(ADMIN+'products.json',json={'product':proposed()})
        require(200<=r.status_code<300,'draft')
        p=r.json()['product']
        pid=canonical_id(p.get('id'))
        if pid and p.get('published_on') and owned(p):
            c.put(ADMIN+'products/'+pid+'.json',json={'product':{'id':int(pid),'published_on':None}})
    require(pid,'no_id')
    item=api(c,'GET','products/'+pid+'.json')['product']
    require(owned(item) and not item.get('published_on'),'changed')
    v=item['variants'][0]
    require(vnd(v.get('price'))==HOLD and v.get('requires_shipping') is False and 
            v.get('inventory_quantity')==0 and v.get('inventory_policy')=='deny' and v.get('inventory_management')=='bizweb','draft_values')
    info.update(hold_item='draft_verified',deposit=HOLD,shippable=False,hold_product_id=pid,hold_variant_id=canonical_id(v['id']))
def run(c,api,listing,report):
    # No creation during normal app restarts, even if a stale manifest returns.
    try:
        p=api(c,'GET','products/100742234.json')['product']
        v=p['variants'][0]
        require(canonical_id(p.get('id'))=='100742234' and len(p['variants'])==1 and
                p['alias']==ALIAS and v.get('sku')==SKU and canonical_id(v.get('id'))=='244307329' and
                vnd(v.get('price'))==HOLD and v.get('requires_shipping') is False,'identity')
        hidden=not p.get('published_on') and v.get('inventory_quantity')==0 and v.get('inventory_policy')=='deny'
        report.update(hold_item='draft_verified' if hidden else 'review',deposit=HOLD,shippable=False)
    except Exception:report['hold_item']='review'
