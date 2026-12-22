"""SCM's Sapo gateway. Inspect only data from the server-side /orders and /transactions reads."""
import hashlib
import json
import re
from datetime import datetime

GATEWAY='Chuyển khoản QR tự động'
METHOD='7665769'

def norm(s):
    return s.strip().casefold() if type(s) is str else ''

def text(x):
    return str(x).strip() if type(x) in (str,int) and str(x).strip().lower() not in ('','0','none','null') else ''

def body(raw):
    if isinstance(raw,str):
        try:raw=json.loads(raw)
        except (ValueError,TypeError):return {}
    if not isinstance(raw,dict):return {}
    normalized={}
    for key,value in raw.items():
        k=re.sub('[^a-z0-9]','',str(key).lower())
        if k in normalized:return {}
        normalized[k]=text(value)
    return normalized

def clean_timestamp(value):
    if not isinstance(value,str):return None
    try:
        dt=datetime.fromisoformat(value.replace('Z','+00:00'))
        if dt.tzinfo:return dt.timestamp()
    except (TypeError,ValueError,OverflowError):pass
    return None

def rail(raw):
    # Report only known processor enums. Unknown or manual categories never authorize credit.
    # On this shop's Sapo auto-QR web checkout payment_type is the provider.
    if norm(raw)=='mbbank':return 'transfer'
    value=re.sub(r'[ _.-]','',norm(raw))
    if value in {'qr','vietqr','vietqrpro','qrpro','dynamicqr','qrtransfer','qrpayment','qrcode','vietqrpayment','sapoqr','sapovietqr'}:return 'qr'
    if value in {'banktransfer','transfer','bank','chuyểnkhoản','banking','banktransferauto','autotransfer','accounttransfer','transfermoney','banktransferpro','autobanktransfer','bankpayment','credittransfer','internetbanking'}:return 'transfer'
    if value in {'va','virtualaccount','virtualbankaccount','vatransfer','vapayment','virtualaccounttransfer','virtualaccountpayment','bankva','transferbyva','virtualbanking'}:return 'virtual_account'
    if re.fullmatch('[0-9]{1,3}',value):return 'type_'+value
    return value if value in {'online','sale','automatic','payment','capture','credit','transaction','moneyin','cashin','in','atm','sapo','sapopay','deposit','card','cash','manual','offline','order','pay','bankaccount','mb','bankingtransfer','other','collect','collection','receive','realtime','wallet','cod'} else 'unknown'

def match(o,r):
    """Pure checks. No raw reference, bank data, names, or order identifiers in diagnostic flags."""
    data=body(r.get('receipt'))
    ref=data.get('reference','')
    link=data.get('orderid','').lstrip('#')
    identifiers={text(o.get(k)).lstrip('#') for k in ('id','name','order_number')}
    kind=data.get('paymenttype','').lower()
    paid=clean_timestamp(o.get('paid_on'))
    opened=clean_timestamp(o.get('created_on'))
    gateway=norm(r.get('gateway'))
    return dict(
        exact_gateway=(gateway==norm(GATEWAY) and norm(o.get('gateway'))==gateway),
        web=(o.get('source_name')=='web' and r.get('source_name')=='web'),
        automatic=('user_id' in r and r.get('user_id') is None),
        valid_method=all(d.get('payment_method_id') is None or text(d['payment_method_id'])==METHOD for d in (r,o)),
        sale=(r.get('kind') in ('sale','capture') and r.get('status')=='success' and o.get('financial_status')=='paid'
              and not r.get('test') and not o.get('test') and not o.get('cancelled_on')),
        order_link=bool(link and link in identifiers),
        order_link_via_parent=bool(link and link==text(r.get('parent_id'))),
        order_link_via_tx=bool(link and link==text(r.get('id'))),
        rail=rail(kind),
        has_type=bool(kind),
        bank_present=bool(data.get('bankcode')),
        reference_present=bool(4<=len(ref)<=200 and ref.casefold() not in ('false','none','null','manual','test') and
                               all(c.isprintable() for c in ref)),
        payment_time=bool(paid and opened and paid>=opened)
    )

def reference(o,r):
    flags=match(o,r)
    good=('exact_gateway','web','automatic','valid_method','sale','order_link',
          'bank_present','reference_present','payment_time')
    if not all(flags[k] for k in good) or flags['rail'] not in ('qr','transfer','virtual_account'):return None
    data=body(r.get('receipt'))
    # Keep only a one-way fingerprint for uniqueness, never store bank receipt content.
    stable=data['bankcode'].strip().upper()+'\0'+data['reference'].strip().upper()
    return hashlib.sha256(stable.encode()).hexdigest()

def bank_id(o,rows):
    if not isinstance(rows,list) or any(type(r) is not dict or r.get('kind') in ('refund','void') for r in rows):
        return None
    sales=[r for r in rows if r.get('kind') in ('sale','capture') and r.get('status') in ('pending','success')]
    return reference(o,sales[0]) if len(sales)==1 else None
