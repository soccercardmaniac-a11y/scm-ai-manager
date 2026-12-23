"""Read-only capability checks for the store's Sapo QR flow.
Diagnostics are fixed flags. The private manager also sees an order label and processor type.
"""
import re
import json
import httpx
from scm_identity import require
from scm_bank import match,reference,body
from scm_evidence import canonical_id,instant,vnd

METHOD='7665769'
SAFE_FIELDS=('authorization','receipt','user_id','source_name','message','payment_id',
             'payment_method_id','payment_gateway_id','gateway_id','transaction_id','reference',
             'payment_details','bank_transaction_id','payment_reference','processed_on',
             'transaction_code','provider_transaction_id','payment_method','external_id',
             'paid_on','modified_on','device_id','parent_id','payment_type','gateway_code',
             'payment_gateway','reference_number','bank_code','payment_provider','reference_id',
             'order_reference','transaction_no','provider','payment_code','payment_status')
SAFE_RECEIPT=('order_id','amount','reference','reference_number','reference_id','bank_code',
              'transaction_id','payment_id','method','type','gateway','status','transaction_code',
              'authorization','provider','code','payment_method_id','response_code','payment_code',
              'id','transaction_no','amount_paid','bank_transaction_id','payment_reference',
              'payment_type','bank','result','bank_reference','payment_time','trans_id','message',
              'transfer_content','transaction_time','payment_date','payment_status','partner_code',
              'partner_transaction_id','bank_transaction_no','transaction_date','response','content',
              'description','transaction_ref','payment_gateway','partner','order_code','data','time')

def has(value):
    return value not in (None,'','null','{}','[]',0,{},[])

def gateway_tag(value):
    value=str(value).lower().strip()
    names={'chuyển khoản qr tự động':'transfer_auto','vietqr pro':'vietqr_pro',
           'vietqr':'vietqr','sapo qr':'sapo_qr','sapo vietqr pro':'sapo_vietqr_pro',
           'chuyển khoản tự động':'automatic_bank','qr pro':'qr_pro',
           'chuyển khoản qua mã qr':'transfer_qr'}
    if value in names:return names[value]
    if 'vietqr' in value:return 'mentions_vietqr'
    return 'mentions_qr' if 'qr' in value else 'other'

def fields(obj,allow):
    return [k for k in allow if has(obj.get(k))]

def receipt_info(raw):
    if isinstance(raw,str):
        try:raw=json.loads(raw)
        except (ValueError,TypeError):return ['text'] if has(raw) else []
    if not isinstance(raw,dict):return ['other'] if has(raw) else []
    normalized={re.sub('[^a-z0-9]','',str(k).lower()):v for k,v in raw.items()}
    recognized=[k for k in SAFE_RECEIPT if has(normalized.get(k.replace('_','')))]
    if any(k not in {s.replace('_','') for s in SAFE_RECEIPT} and has(v) for k,v in normalized.items()):
        recognized.append('other_fields')
    return recognized

def shape(o,r):
    customer=o.get('customer')
    linked=bool(canonical_id(o.get('customer_id')) or isinstance(customer,dict) and canonical_id(customer.get('id')))
    gateway=r.get('gateway')
    lines=o.get('shipping_lines') or []
    shipping=lines[0] if isinstance(lines,list) and len(lines)==1 and isinstance(lines[0],dict) else {}
    method_keys=('title','name','code','shipping_method_name','shipping_rate_name','service_name')
    return dict(delivery_price=vnd(shipping.get('price'))>=0,
        delivery_method=any(type(shipping.get(k)) is str and bool(shipping[k].strip()) for k in method_keys),
        gateway=gateway_tag(gateway),tx_present=fields(r,SAFE_FIELDS),
        receipt_fields=receipt_info(r.get('receipt')),method=canonical_id(r.get('payment_method_id'))==METHOD,
        on_web=r.get('source_name')=='web',staff='absent' if 'user_id' not in r else 'set' if r['user_id'] else 'empty',
        order_fields=fields(o,SAFE_FIELDS),order_method=canonical_id(o.get('payment_method_id'))==METHOD,
        same_gateway=bool(gateway and gateway==o.get('gateway')),
        gateway_in_list=bool(gateway and isinstance(o.get('payment_gateway_names'),list) and gateway in o['payment_gateway_names']),
        has_customer=linked,has_note_field='note' in o,has_shipping_field=isinstance(o.get('shipping_lines'),list),
        matches_total=vnd(r.get('amount'))==vnd(o.get('total_price'))>0,
        paid_after_open=instant(r.get('created_on'))>instant(o.get('created_on'))>0,
        closed='closed_on' not in o or o['closed_on'] is not None,
        has_line_shipping=bool(o.get('line_items') and 'requires_shipping' in o['line_items'][0]))


def paid_list(sapo,c,*,for_matching=False):
    """A projection can be accepted but incomplete on some Web releases."""
    cols='id,name,order_number,financial_status,source_name,cancelled_on'
    if for_matching:cols+=',note,total_price,created_on'
    filters={'financial_status':'paid','status':'any'}
    for params in ({**filters,'fields':cols},filters,{'financial_status':'paid'},{}):
        try:
            values=sapo.read(c,'orders.json',limit=100,page=1,**params)['orders']
        except httpx.HTTPStatusError as exc:
            if not params or exc.response.status_code not in (400,422):raise
            continue
        require(type(values) is list,'order_list')
        result=[{k:v for k,v in o.items() if k in cols.split(',')} for o in values if type(o) is dict]
        if not params or any(eligible(r) for r in result):return result
    return []

def eligible(o):
    return bool(canonical_id(o.get('id')) and o.get('financial_status')=='paid' and
                o.get('source_name')=='web' and o.get('cancelled_on') is None)

def single(rows):
    if type(rows) is not list or not all(type(r) is dict for r in rows):return None
    if any(r.get('kind') in ('refund','void') for r in rows):return None
    matches=[r for r in rows if r.get('kind') in ('sale','capture') and r.get('status') in ('pending','success')]
    return matches[0] if len(matches)==1 and matches[0]['status']=='success' else None

def matches_number(meta,number):
    return number in (str(meta.get('order_number','')),str(meta.get('name','')).lstrip('#').upper(),str(meta.get('id','')))

def inspect_order(sapo,c,oid):
    oid=canonical_id(oid)
    require(oid,'invalid')
    path='orders/'+oid
    o=sapo.read(c,path+'.json')['order']
    require(type(o) is dict and canonical_id(o.get('id'))==oid,'order')
    rows=sapo.read(c,path+'/transactions.json')['transactions']
    return o,rows

def sample(sapo,number='',private=False):
    """Find an existing QR payment without using a retail receipt to credit a bidder."""
    if number:
        require(private and isinstance(number,str) and re.fullmatch(r'#[A-Za-z0-9_-]{1,24}|[A-Za-z0-9_-]{1,24}',number),'invalid')
        number=number.upper().lstrip('#')
    report=dict(result='no_orders',signals=[])
    with sapo.client() as c:
        orders=paid_list(sapo,c)
        if orders:report['result']='no_paid_web'
        candidates=[o for o in orders if eligible(o) and (not number or matches_number(o,number))]
        if number and not candidates:
            if not canonical_id(number) or len(number)<7:return dict(result='not_found')
            candidates=[{'id':number}]
        for item in candidates[:5]:
            oid=canonical_id(item['id'])
            report['result']='no_qr' if not report['signals'] else 'observed'
            try:
                o,rows=inspect_order(sapo,c,oid)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code!=404:raise
                if number:return dict(result='not_found')
                continue
            if not eligible(o) or o.get('test') or (number and not matches_number(o,number)):
                if number:return dict(result='not_paid_web')
                continue
            r=single(rows)
            if not r or canonical_id(r.get('order_id'))!=oid or r.get('test'):continue
            if 'qr' not in str(r.get('gateway')).lower() and not any(canonical_id(d.get('payment_method_id'))==METHOD for d in (o,r)):continue
            sig=shape(o,r)
            sig.update(bank=match(o,r),reference_verified=bool(reference(o,r)))
            sig.update(receipt_id=bool(canonical_id(r.get('id'))),vnd=r.get('currency')==o.get('currency')=='VND',
                       matches_time=instant(r.get('created_on'))>=instant(o.get('created_on'))>0)
            sig['verified']=all(sig[k] for k in ('reference_verified','matches_total','receipt_id','vnd','matches_time'))
            if sig not in report['signals']:report['signals'].append(sig)
            report['result']='observed'
            if private and (sig['verified'] or 'order' not in report):
                # Only the verified store owner can see the provider's payment_type label.
                report['signals']=[sig]
                report.pop('paymentType',None)
                label=body(r.get('receipt')).get('paymenttype','')
                if re.fullmatch(r'[\w .:/-]{1,60}',label) and not re.search(r'[0-9]{4}',label):
                    report['paymentType']=label
                report['order']=str(o.get('name') or o.get('order_number') or oid)[:30]
                report['status']='matched' if sig['verified'] else 'review'
            if sig['verified'] or number:break
    return report
