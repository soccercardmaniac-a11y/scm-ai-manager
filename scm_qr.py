"""Read-only capability checks for the store's Sapo QR flow.
Only fixed capability flags leave this module. No IDs, amounts or API responses.
"""
import re
import json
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
    return dict(gateway=gateway_tag(gateway),tx_present=fields(r,SAFE_FIELDS),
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

def profile(sapo):
    """Check only the shape of up to three recent web receipts. Never count one as a deposit."""
    signals=[]
    with sapo.client() as client:
        orders=sapo._find_orders(client,20,1,'id,source_name,financial_status,cancelled_on')
        ids=[canonical_id(o.get('id')) for o in orders if o.get('source_name')=='web' and
             o.get('financial_status')=='paid' and o.get('cancelled_on') is None]
        for oid in [i for i in ids if i][:3]:
            path='orders/'+oid
            rows=sapo.read(client,path+'/transactions.json')['transactions']
            if not isinstance(rows,list) or not all(isinstance(r,dict) for r in rows):continue
            if any(r.get('kind') in ('refund','void') for r in rows):continue
            paid=[r for r in rows if r.get('kind') in ('sale','capture') and r.get('status')=='success']
            if len(paid)!=1:continue
            r=paid[0]
            if canonical_id(r.get('order_id'))!=oid or r.get('test'):continue
            if 'qr' not in str(r.get('gateway')).lower() and canonical_id(r.get('payment_method_id'))!=METHOD:continue
            order=sapo.read(client,path+'.json')['order']
            if canonical_id(order.get('id'))!=oid:continue
            signature=shape(order,r)
            if signature not in signals:signals.append(signature)
    return signals
