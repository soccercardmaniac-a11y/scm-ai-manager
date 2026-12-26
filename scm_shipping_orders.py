"""Read-only Sapo feed for SCM shipping. A list row never authorizes delivery."""
import json
import re

import httpx
import scm_direct
import scm_intake
import scm_partner_orders as orders
import scm_partner_stack as stack
import scm_winpay
from scm_evidence import canonical_id, instant, vnd
from scm_identity import Stop, require

PAGE = 100
_FIELDS = orders.FIELDS + ',customer_id,customer,discount_codes,fulfillments'
_LINE = ('variant_id','product_id','title','name','variant_title','quantity','price','sku',
         'total_discount','requires_shipping','gift_card','fulfillment_status','fulfilled_quantity',
         'fulfillable_quantity')
_METHOD = ('title','name','code','shipping_method_name','shipping_rate_name','service_name','price')
_SERVICE = ('SCM-WIN-SHIP-','SCM-AUCTION-HOLD','SCM-TOPUP','SCM-DEPOSIT','SCM-HOLD','SCMA-WIN-')
_OPEN = (None,'unfulfilled','not_fulfilled')


def _label(order):
    customer=order.get('customer')
    if type(customer) is not dict:return ''
    default=customer.get('default_address')
    if type(default) is not dict:default={}
    name=' '.join(orders._text(customer.get(k)) for k in ('last_name','first_name')).strip()
    if re.search(r'[<>@0-9]',name):name=''
    digits=re.sub('[^0-9]','',orders._text(customer.get('phone') or default.get('phone')))
    return ' · '.join(x for x in (name[:100],'•••• '+digits[-4:] if len(digits)>=9 else '') if x)


def _tracking(order):
    records=order.get('fulfillments')
    if type(records) is not list or len(records)!=1 or type(records[0]) is not dict:return ''
    record=records[0]
    if record.get('status') in ('cancelled','voided','failure','error'):return ''
    code=orders._text(record.get('tracking_number'))
    return code if re.fullmatch('[A-Za-z0-9][A-Za-z0-9./_-]{2,63}',code) else ''


def _project(order):
    # Ignore all incidental fields returned by Sapo even on the full-page fallback.
    # Do not keep nested customer records, addresses, notes or receipt data.
    row={k:order[k] for k in orders.FIELDS.split(',') if k in order}
    row.update(customer_id=stack.buyer(order),_label=_label(order),_tracking=_tracking(order))
    for k in ('refunds','discount_codes','fulfillments'):
        row[k]=bool(order.get(k))
    for k,keys in (('line_items',_LINE),('shipping_lines',_METHOD)):
        values=order.get(k)
        row[k]=[{f:v[f] for f in keys if f in v} if type(v) is dict else None
                for v in values] if type(values) is list else []
    return row


def recent(engine,page=1,*,diagnostics=None):
    """One physical page. The continuation flag is based on the unfiltered feed."""
    require(type(page) is int and 1<=page<=10000,'invalid')
    api=engine.provider
    try:
        with api.client() as c:
            rows=api._find_orders(c,PAGE,page,_FIELDS)
            def complete(batch):
                return bool(batch) and all(orders.REQUIRED.issubset(o) and
                    ('customer' in o or 'customer_id' in o) for o in batch) and any(
                    stack.buyer(o) and o.get('source_name')=='web' and o.get('line_items') for o in batch)
            def measure(label,batch):
                if diagnostics is not None:
                    diagnostics[label]=(len(batch),sum(o.get('source_name')=='web' for o in batch),
                        sum(bool(stack.buyer(o)) for o in batch),sum(bool(o.get('line_items')) for o in batch))
            measure('fields',rows)
            # A 200 with an empty projection is not proof that the shop has no orders.
            # Read the full page with no filter if status=any is silently ignored.
            if not complete(rows):
                try:
                    full=api.read(c,'orders.json',status='any',limit=PAGE,page=page)['orders']
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code not in (400,422):raise
                    full=[]
                measure('all',full)
                if full:rows=full
                if not complete(full):
                    plain=api.read(c,'orders.json',limit=PAGE,page=page)['orders']
                    measure('plain',plain)
                    if plain and (complete(plain) or not rows):rows=plain
        require(type(rows) is list and len(rows)<=PAGE and all(type(o) is dict for o in rows))
        result={}
        for row in rows:
            oid=canonical_id(row.get('id'))
            if oid and row.get('source_name')=='web' and stack.buyer(row):
                result.setdefault(oid,_project(row))
        return list(result.values()),len(rows)==PAGE
    except Exception:
        raise Stop('orders_unavailable',503) from None


def _partners(tx):
    # One index per queue transaction. A full verification always constructs a
    # new index including revoked sellers and products published mid-checkout.
    variants={}
    products=set()
    for item in tx.rows("SELECT cid,pid,name,stage,variants FROM scma_partner_product WHERE pid IS NOT NULL"):
        products.add(item['pid'])
        for variant,sku in json.loads(item['variants']).items():
            variants[variant]=(item,sku) if variant not in variants else None
    return products,variants


def _line(tx,line,partners,sellers,seen,delivery,oid):
    variant=canonical_id(line.get('variant_id'))
    pid=canonical_id(line.get('product_id'))
    qty=line.get('quantity')
    sku=orders._text(line.get('sku'))
    require(variant and variant not in seen and type(qty) is int and qty>0 and vnd(line.get('price'))>=0
            and line.get('requires_shipping') is True and not line.get('gift_card')
            and not sku.upper().startswith(_SERVICE),'review')
    seen.add(variant)
    products,variants=partners
    win=tx.one("""SELECT w.pid,w.sku,w.oid,w.collected_at,w.fulfillment,a.cid,i.title
        FROM scma_winpay w JOIN scma_item i ON i.id=w.lot
        LEFT JOIN scma_partner_lot a ON a.lot=w.lot WHERE w.variant=?""",variant)
    seller=None
    if win:
        require(scm_winpay.provider_id(win['oid'])==oid and win['fulfillment']==delivery
                and not win['collected_at'] and win['sku']==sku and variant not in variants
                and (line.get('product_id') is None or pid==win['pid']),'review')
        seller,name=win['cid'],win['title']
    elif variant in variants:
        require(variants[variant],'review')
        item,expected=variants[variant]
        require(item['stage']=='published' and (line.get('product_id') is None or item['pid']==pid)
                and (not sku or expected==sku) and (pid or sku==expected),'review')
        seller,name=item['cid'],item['name']
    else:
        require(pid and pid not in products and not sku.upper().startswith(('SCM-SP-','SCM-SI-','SCM-WIN-'))
                and not tx.one('SELECT 1 FROM scma_winpay WHERE pid=?',pid),'review')
        name=orders._text(line.get('title') or line.get('name') or sku)
    if seller:sellers.add(seller)
    require(name,'review')
    label=orders._text(line.get('variant_title'))
    return dict(name=name,variant='' if label=='Default Title' else label,quantity=qty)


def _check(tx,order,now,row,oid,full):
    delivery=orders._delivery(order)
    require(delivery in ('ship','stack') and order.get('closed_on',True) is None
            and order.get('cancelled_on',True) is None and not order.get('refunds')
            and order.get('fulfillment_status','missing') in _OPEN and not order.get('fulfillments')
            and order.get('financial_status')=='paid','review')
    # A list projection may omit paid_on. Before disclosing a label, a fresh
    # single-order read must supply it or validate a matching bank receipt.
    if full or order.get('paid_on') or order.get('_receipt_at'):
        require(instant(order['created_on'])<=instant(order.get('paid_on') or
                order.get('_receipt_at'))<now+1,'review')
    require(scm_winpay.paid_group_ok(tx,oid,order),'review')
    if full or not hasattr(tx,'_shipping_partners'):tx._shipping_partners=_partners(tx)
    seen,sellers=set(),set()
    lines=[]
    subtotal=0
    for line in order['line_items']:
        require(type(line) is dict and not line.get('fulfilled_quantity')
                and line.get('fulfillment_status') in _OPEN
                and line.get('fulfillable_quantity',line.get('quantity'))==line.get('quantity'),'review')
        lines.append(_line(tx,line,tx._shipping_partners,sellers,seen,delivery,oid))
        subtotal+=vnd(line['price'])*line['quantity']
    row['lines']=lines
    fee=vnd(order['shipping_lines'][0].get('price'))
    discount=vnd(order.get('total_discounts',0))
    require(fee>=0 and 0<=discount<=subtotal and subtotal-discount+fee==vnd(order.get('total_price'))>0,'review')
    if delivery=='stack':
        row['state']='held'
        return
    # A method edit must not turn a reserved or already collected Stack into
    # a second, independently shippable order. Include local auction siblings.
    require(not tx.one("""SELECT 1 FROM scma_partner_stack
            WHERE (oid=? OR (oid>=? AND oid<?))
            AND NOT (origin='partner' AND state='sent' AND customer=? AND valid=1) LIMIT 1""",oid,oid+':',oid+';',row['customer']),'review')
    assignments=tx.rows('SELECT cid,delivery FROM scma_partner_dispatch WHERE oid=?',oid)
    require(all(r['delivery']=='ship' and r['cid'] in sellers for r in assignments),'review')
    if sellers:
        if sellers!={r['cid'] for r in assignments} or scm_intake.delivery_status(tx,oid)!='ready':
            row['state']='waiting'
            return
        if full:scm_intake._outbound(tx,oid,order,now)
    row['state']='ready'


def _row(tx,order,now,full):
    if type(order) is not dict:return
    oid=canonical_id(order.get('id'))
    cid=stack.buyer(order)
    created=instant(order.get('created_on'))
    lines=order.get('line_items')
    if (not oid or not cid or not 0<created<now+1 or order.get('source_name')!='web'
            or order.get('currency')!='VND' or order.get('test') or order.get('cancelled_on')
            or order.get('financial_status')=='voided' or type(lines) is not list
            or tx.one('SELECT 1 FROM scma_direct WHERE oid=?',oid)):return
    visible=[]
    for line in lines:
        if type(line) is not dict:continue
        sku=orders._text(line.get('sku'))
        if line.get('requires_shipping') is False or sku.upper().startswith(_SERVICE) or line.get('gift_card'):continue
        label=orders._text(line.get('variant_title'))
        qty=line.get('quantity')
        visible.append(dict(name=orders._text(line.get('title') or line.get('name') or sku) or 'Sản phẩm',
                            variant='' if label=='Default Title' else label,
                            quantity=qty if type(qty) is int and qty>0 else 0))
    if not visible:return
    number=str(order.get('name') or order.get('order_number') or '').lstrip('#')
    if not re.fullmatch(r'[a-zA-Z_-]{0,8}[0-9]{1,22}',number):number=oid
    row=dict(id='o'+oid,customer=cid,label=_label(order) if 'customer' in order else order.get('_label',''),
             number='#'+number,created=int(created),kind='stack' if orders._delivery(order)=='stack' else 'ship',
             state='review',lines=visible,tracking='')
    previous=tx.one('SELECT tracking FROM scma_outbound WHERE oid=?',oid)
    if previous or order.get('fulfillment_status')=='fulfilled':
        tracking=order.get('_tracking','') if type(order.get('fulfillments')) is bool else _tracking(order)
        row.update(state='sent',tracking=previous['tracking'] if previous else tracking)
    elif order.get('financial_status') in ('pending','unpaid') and not order.get('paid_on'):
        row['state']='unpaid'
    else:
        try:_check(tx,order,now,row,oid,full)
        except Stop:
            if full:raise
            row['state']='review'
    return row


def summary(tx,order,now):
    """Read-only queue entry; missing evidence never opens a label or mutates custody."""
    return _row(tx,order,now,False)


def verify(tx,order,now):
    """Check a fresh scm_direct._read result inside the final local transaction."""
    row=_row(tx,order,now,True)
    require(row and row['kind']=='ship' and row['state']=='ready',
            'ship_waiting' if row and row['state']=='waiting' else 'changed')
    return dict(row,recipient=scm_direct._recipient(order))
