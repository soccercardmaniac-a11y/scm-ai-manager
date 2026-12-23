"""Read-only Sapo reconciliation. Never trust a browser or a webhook as proof of money."""
from datetime import datetime
import re,time,httpx
from scm_identity import ADMIN
from scm_bank import GATEWAY, norm, reference

HOLD=20_000

def canonical_id(value):
    if type(value) not in (int,str):return None
    return str(value) if re.fullmatch(r'[1-9][0-9]{0,18}',str(value)) else None

def vnd(value):
    if type(value) not in (str,int,float):return -1
    t=str(value)
    return int(t.split('.')[0]) if re.fullmatch(r'(?:0|[1-9][0-9]{0,14})(?:\.0{1,2})?',t) else -1

def instant(value):
    if type(value) is not str:return -1
    try:
        dt=datetime.fromisoformat(value.replace('Z','+00:00'))
        return dt.timestamp() if dt.tzinfo else -1
    except (ValueError,OverflowError):return -1

def order_note(order):
    value=order.get('note')
    return value.strip() if type(value) is str else ''

def verdict(q,order,rows,gateway,t,*,trial_recheck=False,pilot_recheck=False):
    """Return a receipt only for the one QR transaction on the bound web order."""
    if not isinstance(order,dict) or norm(gateway)!=norm(GATEWAY):return 'review'
    oid=canonical_id(order.get('id'))
    if not oid or (q['oid'] and oid!=q['oid']):return 'review'
    if order.get('source_name')!='web' or order.get('test') not in (False,None):return 'review'
    if order.get('cancelled_on',True) is not None or order.get('closed_on',True) is not None:return 'review'
    if order.get('currency')!='VND' or order_note(order)!=q['code']:return 'review'
    customer=order.get('customer')
    ids=[v for v in (order.get('customer_id'),customer.get('id') if isinstance(customer,dict) else None) if v is not None]
    if not ids or not all(canonical_id(v)==q['cid'] for v in ids):return 'review'
    if not q['created']<=instant(order.get('created_on'))<q['expires']:return 'review'
    if q['kind'] not in ('deposit','topup','balance') or q['amount']<=0:return 'review'
    if q['kind'] in ('deposit','topup') and q['amount']!=HOLD:return 'review'
    if q['kind']=='topup':
        from scm_public import WALLET,VARIANT,SKU
        if (q.get('lot')!=WALLET or q.get('variant')!=VARIANT or q.get('sku')!=SKU or
                not re.fullmatch(r'SCMA[0-9A-F]{24}',q['code'])):return 'review'
    if vnd(order.get('total_price'))!=q['amount'] or vnd(order.get('total_discounts'))!=0 or order.get('discount_codes'):return 'review'
    lines=order.get('line_items')
    if not isinstance(lines,list) or len(lines)!=1 or not isinstance(lines[0],dict):return 'review'
    line=lines[0]
    if canonical_id(line.get('variant_id'))!=q['variant'] or line.get('sku')!=q['sku']:return 'review'
    if type(line.get('quantity')) is not int or line['quantity']!=1 or vnd(line.get('price'))!=q['amount']:return 'review'
    if q['kind'] in ('deposit','topup') and line.get('requires_shipping') is not False:return 'review'
    shipping=order.get('shipping_lines')
    if not isinstance(shipping,list) or any(not isinstance(x,dict) or vnd(x.get('price'))!=0 for x in shipping):return 'review'
    if not isinstance(rows,list):return 'review'
    paid=[]
    for r in rows:
        if not isinstance(r,dict) or canonical_id(r.get('order_id'))!=oid or not canonical_id(r.get('id')):return 'review'
        if r.get('test') not in (False,None) or r.get('kind') not in ('sale','capture','authorization'):return 'review'
        if r.get('status') not in ('success','pending','error','failure'):return 'review'
        if r['kind'] in ('sale','capture') and r['status'] in ('pending','success'):paid.append(r)
    if len(paid)>1:return 'review'
    if not paid or paid[0]['status']=='pending':
        if paid and norm(paid[0].get('gateway'))!=norm(gateway):return 'review'
        if order.get('financial_status')=='paid' and rows and not paid:return 'review'
        return 'waiting' if order.get('financial_status') in ('pending','paid') and t<q['expires'] and not any(
            r.get('status') in ('failure','error') for r in rows) else 'review'
    r=paid[0]
    if order.get('financial_status')!='paid' or norm(r.get('gateway'))!=norm(gateway):return 'review'
    if vnd(r.get('amount'))!=q['amount'] or r.get('currency')!='VND':return 'review'
    if r.get('payment_method_id') is not None and canonical_id(r['payment_method_id'])!='7665769':return 'review'
    at=instant(r.get('created_on'))
    if not instant(order.get('created_on'))<=at<q['expires'] or at>=t+1:return 'review'
    # Only wallet funding and tests without winners allow late discovery. A late payment, a
    # closed sale or a normal bid never qualify for a retrospective hold.
    if t>=q['expires']:
        from scm_public import PILOT,PRIVATE,WALLET
        owner=trial_recheck and re.fullmatch(r'SCMT[0-9A-F]{24}',q['code'])
        # pilot_recheck is set only by the ledger after checking the reserved
        # pilot or a stored no-sale rehearsal. The client cannot set it.
        public=pilot_recheck and (q.get('lot') in (PILOT,PRIVATE,WALLET) or re.fullmatch(r'SCM-[0-9A-F]{12}',q.get('lot',''))) and re.fullmatch(r'SCMA[0-9A-F]{24}',q['code'])
        if q['kind'] not in ('deposit','topup') or not (owner or public):return 'review'
    if not reference(order,r):return 'review'
    paid_at=instant(order.get('paid_on'))
    if not q['created']<=paid_at<min(q['expires'],t+1):return 'review'
    return canonical_id(r['id'])

class Sapo:
    def __init__(self,key,secret,gateway):
        self.auth=(key,secret)
        self.gateway=gateway
    def client(self):
        return httpx.Client(auth=self.auth,follow_redirects=False,trust_env=False,timeout=10)
    def read(self,c,path,**args):
        r=c.get(ADMIN+path,params=args)
        if r.status_code==429:
            time.sleep(3)
            r=c.get(ADMIN+path,params=args)
        r.raise_for_status()
        return r.json()
    def _find_orders(self,c,limit,page,fields):
        # Some Sapo Web releases reject status=any or the fields projection.
        opts=dict(limit=limit,page=page)
        for extra in ({'status':'any','fields':fields},{'fields':fields},{}):
            try:
                rows=self.read(c,'orders.json',**opts,**extra)['orders']
                if not isinstance(rows,list):raise ValueError('invalid orders list')
                return [{k:o[k] for k in fields.split(',') if k in o} for o in rows if isinstance(o,dict)]
            except httpx.HTTPStatusError as exc:
                if not extra or exc.response.status_code not in (400,422):raise
    def _payment_fields(self,c,oid):
        fields='id,order_id,kind,status,amount,currency,created_on,gateway,payment_method_id,test'
        path='orders/'+oid+'/transactions.json'
        try:
            data=self.read(c,path,fields=fields)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (400,422):raise
            data=self.read(c,path)
        return [{k:r[k] for k in fields.split(',') if k in r}
                for r in data['transactions'] if isinstance(r,dict)]
    def qr_compatibility(self):
        """Read minimal metadata. Never treat a normal shop order as a deposit."""
        with self.client() as c:
            orders=self._find_orders(c,20,1,'id,source_name,financial_status,cancelled_on')
            sample=[canonical_id(o.get('id')) for o in orders if o.get('source_name')=='web'
                    and o.get('financial_status')=='paid' and o.get('cancelled_on') is None]
            state='no_eligible_sample'
            usable=False
            for oid in [i for i in sample if i][:3]:
                rows=self._payment_fields(c,oid)
                state='unconfirmed' if state=='no_eligible_sample' else state
                if not isinstance(rows,list):continue
                sales=[r for r in rows if r.get('kind') in ('sale','capture') and r.get('status')=='success']
                if len(sales)!=1 or any(r.get('kind') in ('refund','void') for r in rows):continue
                row=sales[0]
                method=canonical_id(row.get('payment_method_id'))=='7665769'
                qr='qr' in str(row.get('gateway') or '').casefold()
                if (method or qr) and state=='unconfirmed':state='qr_fields_incomplete'
                if not (row.get('kind') in ('sale','capture') and row.get('status')=='success' and
                        row.get('test') in (None,False) and row.get('currency')=='VND' and
                        canonical_id(row.get('order_id'))==oid and canonical_id(row.get('id')) and
                        instant(row.get('created_on'))>0 and vnd(row.get('amount'))>0):continue
                usable=True
                if qr:
                    state='qr_name_only'
                    if method:return 'qr_method_observed'
                elif method and state!='qr_name_only':
                    state='qr_method_without_gateway'
            return 'receipt_metadata_only' if usable and state=='unconfirmed' else state
    def observe(self,tickets,commit,*,checks=None):
        # Only codes minted by our server are considered. No public order lookup or confirm API.
        if not tickets:return
        with self.client() as c:
            refs={q['code']:q for q in tickets}
            found={code:set() for code in refs}
            cache={}
            for page in range(1,6):
                orders=self._find_orders(c,100,page,'id,note')
                if not isinstance(orders,list):return
                for o in orders:
                    if not isinstance(o,dict):continue
                    note=order_note(o)
                    if note in refs and canonical_id(o.get('id')):found[note].add(str(o['id']))
                if len(orders)<100:break
            if checks is not None:checks['list_match']=any(found.values())
            # A projected listing can omit the note or exclude unpaid orders.
            # Discover them in the ordinary web order list, then validate the
            # detail and transactions independently just like paid receipts.
            if any(not found[k] and not q['oid'] for k,q in refs.items()):
                recent=self.read(c,'orders.json',limit=80,page=1)['orders']
                for item in recent:
                    if not isinstance(item,dict):continue
                    note=order_note(item)
                    oid=canonical_id(item.get('id'))
                    if oid and note in refs and item.get('financial_status')=='pending':found[note].add(oid)
            # The unfiltered web listing may not return a note for every order.
            # A paid-web query is an independent discovery path, never proof.
            if any(not found[k] and not q['oid'] for k,q in refs.items()):
                from scm_qr import paid_list,eligible
                paid=paid_list(self,c,for_matching=True)
                candidates=[]
                for item in paid:
                    if not eligible(item):continue
                    note=order_note(item)
                    oid=canonical_id(item['id'])
                    if note in refs:
                        found[note].add(oid)
                    elif any(
                        (not q.get('amount') or 'total_price' not in item or vnd(item['total_price'])==q['amount'])
                        and (not q.get('created') or 'created_on' not in item or instant(item['created_on'])>=q['created']-1)
                        and (not q.get('expires') or 'created_on' not in item or instant(item['created_on'])<q['expires'])
                        and (not note or q['code'] in note)
                        for q in tickets):
                        candidates.append(oid)
                if checks is not None:checks.update(paid_list_match=any(found.values()),candidates=bool(candidates))
                if any(not found[k] and not q['oid'] for k,q in refs.items()):
                    for oid in candidates[:5]:
                        order=self.read(c,'orders/'+oid+'.json')['order']
                        if not isinstance(order,dict) or canonical_id(order.get('id'))!=oid:continue
                        note=order_note(order)
                        if checks is not None and any(code in note for code in refs):
                            checks.update(contains_code=True,standalone=any(code in note.splitlines() for code in refs))
                        if note in refs:
                            cache[oid]=order
                            found[note].add(oid)
                if checks is not None:checks['detail_match']=bool(cache)
            for code,q in refs.items():
                ids=found[code]
                if q['oid']:ids.add(q['oid'])
                if len(ids)>1:
                    commit(code,None,None,None)
                    continue
                if not ids:continue
                oid=next(iter(ids))
                if not canonical_id(oid):continue
                order=cache.get(oid) or self.read(c,'orders/'+oid+'.json')['order']
                rows=self.read(c,'orders/'+oid+'/transactions.json')['transactions']
                commit(code,oid,order,rows)
