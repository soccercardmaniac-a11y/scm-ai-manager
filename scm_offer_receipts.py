"""A negotiated retail price is not an auction, a bank receipt or a shipping release."""
import hashlib
import re
from scm_evidence import canonical_id, instant, vnd

CODE=re.compile('SCMO[A-F0-9]{24}')


def tag(code):
    return hashlib.sha256(code.encode()).hexdigest()


def marker(order):
    if '_offer_tag' in order:return order['_offer_tag']
    coupons=order.get('discount_codes')
    if type(coupons) is not list:return None
    for c in coupons:
        value=c.get('code') if type(c) is dict else c
        if type(value) is str and CODE.fullmatch(value.strip().upper()):
            return tag(value.strip().upper()) if len(coupons)==1 else 'multiple'


def _match(r,o):
    from scm_partner_stack import buyer
    created=instant(o.get('created_on'))
    items,fees=o.get('line_items'),o.get('shipping_lines')
    if (not canonical_id(o.get('id')) or r['issue']!='ready' or not r['issued']
            or r['oid'] and canonical_id(o['id'])!=r['oid']
            or buyer(o)!=r['cid'] or o.get('currency')!='VND' or o.get('test') or o.get('source_name')!='web'
            or not r['issued']<=created<r['expires'] or o.get('refunds')
            or type(items) is not list or len(items)!=1 or type(items[0]) is not dict
            or type(fees) is not list or len(fees)!=1 or type(fees[0]) is not dict):return False
    line=items[0]
    ship=vnd(fees[0].get('price'))
    return (canonical_id(line.get('variant_id'))==r['variant'] and canonical_id(line.get('product_id'))==r['product']
            and line.get('quantity')==1 and line.get('requires_shipping') is True and not line.get('gift_card')
            and vnd(line.get('price'))==r['listed'] and ship>=0
            and vnd(o.get('total_discounts'))==r['listed']-r['price']
            and vnd(o.get('total_price'))==r['price']+ship)


def _state(r,o):
    if not _match(r,o):return 'review'
    status=o.get('financial_status')
    if o.get('cancelled_on') or status=='voided':
        return 'review' if status=='paid' or o.get('paid_on') else 'cancelled'
    if status in ('pending','unpaid') and not o.get('paid_on'):return 'ordered'
    if status=='paid' and o.get('cancelled_on',True) is None:
        paid=instant(o.get('paid_on') or o.get('_receipt_at'))
        if instant(o.get('created_on'))<=paid<r['expires']:return 'paid'
    return 'review'


def release_ok(tx,o,*,summary=False):
    """Recheck a one-use code against the signed shopper before sending any parcel."""
    label=marker(o)
    oid=canonical_id(o.get('id'))
    row=tx.one('SELECT * FROM scma_buy_offer WHERE tag=? OR oid=?',label,oid)
    if not row:return not label
    if label!=row['tag'] or row['oid']!=oid or row['state']!='paid':return False
    # The list view can omit paid_on even for a QR transaction previously
    # verified on the full order. The final parcel read always requires time.
    if summary and not o.get('paid_on') and not o.get('_receipt_at'):
        return o.get('financial_status')=='paid' and o.get('cancelled_on',True) is None and _match(row,o)
    return _state(row,o)=='paid'


def observe(db,batch,api=None,client=None):
    # Share the retail poll. Limit detailed reads to marked orders missing
    # identity or bank timestamps. Never change anything on Sapo here.
    orders=[(o,label) for o in batch if type(o) is dict and (label:=marker(o))]
    if not orders:return
    if api is not None:
        from scm_partner_stack import buyer
        from scm_partner_orders import _qr_time
        checked=[]
        budget=3
        for o,label in orders:
            oid=canonical_id(o.get('id'))
            if oid and (not buyer(o) or o.get('financial_status')=='paid' and not o.get('paid_on')):
                with db.tx() as tx:
                    row=tx.one('SELECT state,updated,oid FROM scma_buy_offer WHERE tag=?',label)
                if not row:continue
                if row['oid']==oid and not o.get('refunds') and not o.get('cancelled_on'):
                    if row['state']=='paid' and o.get('financial_status')=='paid':continue
                    if row['state']=='ordered' and o.get('financial_status') in ('pending','unpaid'):continue
                if not budget or (row['state']=='review' and db.now()-row['updated']<90):continue
                budget-=1
                try:
                    detail=api.read(client,'orders/'+oid+'.json')['order']
                    if canonical_id(detail.get('id'))!=oid or marker(detail)!=label:continue
                    if detail.get('financial_status')=='paid' and not detail.get('paid_on'):
                        detail['_receipt_at']=_qr_time(api,client,oid,detail)
                    o=detail
                except Exception:continue
            checked.append((o,label))
        orders=checked
    if not orders:return
    with db.tx() as tx:
        for o,label in orders:
            oid=canonical_id(o.get('id'))
            if not oid:continue
            row=tx.one('SELECT * FROM scma_buy_offer WHERE tag=?',label)
            if not row or row['issue']!='ready':continue
            state=_state(row,o)
            if row['oid'] and row['oid']!=oid:
                if row['state']=='paid':continue
                state='review'
            if row['state']=='paid' and state in ('ordered','cancelled'):state='review'
            if row['state']=='cancelled' and state!='cancelled':state='review'
            if row['state']==state and row['oid']:continue
            if tx.one('SELECT 1 FROM scma_buy_offer WHERE oid=? AND id<>?',oid,row['id']):continue
            if row['state']=='expired' and state=='ordered':
                # Sale discovered after the cutoff. Avoid reopening an old offer.
                state='review'
            now=db.now()
            tx.do("""UPDATE scma_buy_offer SET state=?,oid=coalesce(oid,?),updated=?,rev=rev+1
                     WHERE id=?""",state,oid,now,row['id'])
            tx.do("INSERT INTO scma_buy_event VALUES(?,?,'sapo',?,?,?)",
                  row['id'],row['rev']+1,now,state,row['price'])
