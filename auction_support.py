"""Read-only SCM storefront capability check. Never return buyer or order data."""
import re
from datetime import datetime, timezone

TID=1190063
PAGE='templates/page.bwt'
NAV='snippets/scm26-head.bwt'

def code(e):
    m=re.search(r'HTTP (\d{3})',str(e))
    return m.group(1) if m else 'unavailable'

def probe(client, api, asset, digest, out):
    out.update(state='checking', money=False, version='read3')
    if datetime.now(timezone.utc).timestamp() > 1797983999:
        out.update(state='expired')
        return
    def get(path,**p):
        return api(client,'GET',path,params=p or None)
    try:
        rows=get('pages.json',alias='dau-gia',limit=50)['pages']
        out['pages']='occupied' if any(p.get('alias')=='dau-gia' for p in rows) else 'free'
    except Exception as e: out['pages']=code(e)
    try:
        if [x['id'] for x in get('themes.json')['themes'] if x.get('role')=='main']!=[TID]:
            out.update(state='theme_changed')
            return
        keys={a['key'] for a in get('themes/%s/assets.json'%TID)['assets']}
        out['alternate_available']='templates/page.scmauction.bwt' not in keys
        out['unused_snippet']='snippets/scm26-auction.bwt' not in keys
        out['has_account_templates']=any(('customers/' in k or 'customer/' in k) and 'account' in k for k in keys)
        out['has_login_template']=any('login' in k and k.endswith('.bwt') for k in keys)
        out['has_page']=PAGE in keys
        page=asset(client,TID,PAGE)
        out['page_base']=digest(page)
        out['page_body']='page.content' in page
        nav=asset(client,TID,NAV)
        out['account_menu']='if customer' in nav and '/account/login' in nav
        out['nav_base']=digest(nav)
    except Exception as e: out['theme_error']=code(e)
    try:
        hooks=get('webhooks.json',limit=100,fields='topic')['webhooks']
        out['order_paid_hook']='present' if any(h.get('topic')=='orders/paid' for h in hooks) else 'not_seen'
    except Exception as e: out['order_paid_hook']=code(e)
    try:
        out['customer_read']='ok' if isinstance(get('customers/count.json').get('count'),int) else 'unavailable'
    except Exception as e: out['customer_read']=code(e)
    try:
        # Project all responses immediately. No logging of IDs, raw API results or reference values.
        # Match the storefront version which rejects 'fields' on the order collection.
        fields=('id','source_name','financial_status','gateway','currency','customer_id','payment_gateway_names','payment_method','gateway_code','total_price')
        orders=[]
        for r in get('orders.json',limit=10)['orders']:
            if not isinstance(r,dict):continue
            summary={k:r[k] for k in fields if k in r}
            summary['has_buyer_link']=bool(r.get('customer_id') or (isinstance(r.get('customer'),dict) and r['customer'].get('id')))
            summary['has_metadata']=any(k in r for k in ('note_attributes','note','attributes','tags'))
            orders.append(summary)

        web=[r for r in orders if r.get('source_name')=='web' and type(r.get('id')) is int and r['id']>0]
        qr=lambda s: bool(re.search('qr|vietqr',str(s or ''),re.I))
        out['has_web']=bool(web)
        out['buyer_link_seen']=any(x.get('has_buyer_link') for x in web)
        out['reference_fields_seen']=any(x.get('has_metadata') for x in web)
        out['web_gateway_qr']=any(any(qr(r.get(k)) for k in ('gateway','gateway_code','payment_gateway_names','payment_method')) for r in web)
        out['web_customer_field']=any('customer_id' in r for r in web)
        out['web_paid_sample']=any(r.get('financial_status')=='paid' for r in web)
        out['tx_checked']=False
        out['successful_qr_evidence']=False
        for row in sorted(web,key=lambda x:(x.get('financial_status')!='paid',not qr(x.get('gateway'))))[:3]:
            path='orders/%d/transactions.json'%row['id']
            txfields=('id','order_id','amount','kind','gateway','status','created_on','currency','payment_method','payment_method_id','gateway_code')
            records=[{k:x.get(k) for k in txfields if k in x} for x in get(path)['transactions'] if isinstance(x,dict)]
            if records:out['tx_schema']=sorted(set(out.get('tx_schema',[])).union(*(r.keys() for r in records)))
            out['tx_checked']=True
            for r in records:
                if not isinstance(r,dict):continue
                out['sufficient_tx_fields']=out.get('sufficient_tx_fields',False) or all(r.get(k)!=None for k in ('id','order_id','amount','kind','status','gateway','currency','created_on'))
                out['tx_gateway_qr']=out.get('tx_gateway_qr',False) or any(qr(r.get(k)) for k in ('gateway','gateway_code','payment_method'))
                out['pay_link_by_method']=out.get('pay_link_by_method',False) or str(r.get('payment_method_id'))=='7665769'
                if r.get('status')=='success' and r.get('kind') in ('sale','capture') and str(r.get('order_id'))==str(row['id']):
                    out['has_receipt']=True
                    out['can_match_total']=out.get('can_match_total',False) or (r.get('amount')!=None and row.get('total_price')!=None and str(r['amount'])==str(row['total_price']))
                    out['has_paid_method']=out.get('has_paid_method',False) or bool(r.get('gateway') or r.get('payment_method_id'))
                    out['vnd']=out.get('vnd',False) or r.get('currency')=='VND' or row.get('currency')=='VND'
                if r.get('order_id')==row['id'] and r.get('status')=='success' and r.get('kind') in ('sale','capture') and qr(r.get('gateway')) and r.get('currency')=='VND' and row.get('financial_status')=='paid':
                    out['successful_qr_evidence']=True
                    from decimal import Decimal
                    if (row.get('has_buyer_link') and row.get('total_price') is not None and r.get('amount') is not None and
                        Decimal(str(row['total_price']))==Decimal(str(r['amount'])) and r.get('id') and r.get('created_on')):
                        out['linked_qr_matching_total']=True
    except Exception as e: out['tx_error']=code(e)
    out['state']='checked'
