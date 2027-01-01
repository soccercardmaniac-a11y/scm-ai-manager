"""A negotiated retail price is not an auction, a bank receipt or a shipping release."""
import hashlib
import re
from scm_evidence import canonical_id, instant, vnd
from scm_identity import Stop, require

CODE=re.compile('SCMO[A-F0-9]{24}')
WIN_SKU=re.compile('SCM-WIN-[A-F0-9]{24}')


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


def _other_deal(tx,cid,variant,created):
    # Recheck the buyer's commitments at checkout. A later agreement on
    # this variant must never block release of an earlier paid order.
    return tx.one("""SELECT 1 FROM scma_buy_offer b
        WHERE b.cid=? AND b.variant=? AND b.agreed<=? AND b.expires>?
          AND NOT EXISTS (SELECT 1 FROM scma_buy_event e WHERE e.offer=b.id
                          AND e.action IN ('ordered','paid','cancelled') AND e.at<?)
        LIMIT 1""",cid,variant,created,created,created)


def mixed_evidence(o):
    """Check fields dropped from the privacy-limited shipping list."""
    from scm_retail_filter import _private
    if o.get('_offer_conflict') or o.get('returns'):return False
    coupons=o.get('discount_codes')
    # Partner projections carry only the marker, shipping projections
    # additionally retain a boolean. Never let either mask a raw code.
    if '_offer_tag' in o and 'discount_codes' in o and (coupons is not True or '_label' not in o):return False
    if type(coupons) is list:
        if len(coupons)!=1:return False
        coupon=coupons[0]
        if (type(coupon) is dict and 'amount' in coupon
                and vnd(coupon['amount'])!=vnd(o.get('total_discounts'))):return False
    ids=set()
    for line in o['line_items']:
        if (type(line) is not dict or any(line.get(k) for k in
                ('is_gift','refunded_quantity','returned_quantity','returns','refunds'))):
            return False
        # Only an exact winner SKU may have private auction metadata. It
        # still needs full lot, buyer and checkout verification in _mixed.
        if (not WIN_SKU.fullmatch(str(line.get('sku') or ''))
                and any(_private(line.get(k)) for k in ('name','product_title','variant_title','product_type',
                                                        'alias','handle','tags'))):return False
        if line.get('order_id') is not None and canonical_id(line['order_id'])!=canonical_id(o.get('id')):
            return False
        if 'id' in line:
            lid=canonical_id(line['id'])
            if not lid or lid in ids:return False
            ids.add(lid)
    return True


def mixed_discount(line):
    """Resolve either Sapo line projection under a verified variant-only rule."""
    raw=line.get('total_discount')
    total=0 if raw in (None,'') else vnd(raw)
    allocations=line.get('discount_allocations')
    if allocations is None or allocations==[]:return total
    if type(allocations) is not list or len(allocations)!=1 or type(allocations[0]) is not dict:
        return -1
    amount=vnd(allocations[0].get('amount'))
    # Sapo can populate only one of the two fields. Never add them together
    # or accept two different positive values. _mixed checks the exact cut.
    if total<0 or amount<0 or (total and amount and total!=amount):return -1
    return max(total,amount)


def _mixed(tx,r,o,created,ship):
    """A verified single-variant rule can discount only its one entitled unit."""
    from scm_offers import _partner, _retail_variant
    from scm_partner_orders import _delivery
    import scm_winpay

    discount=r['listed']-r['price']
    method=_delivery(o)
    if (tx is None or not canonical_id(r.get('rule')) or marker(o)!=r['tag']
            or method=='unknown' or ship<0 or (method=='stack' and ship)
            or discount<=0 or vnd(o.get('total_discounts'))!=discount
            or not mixed_evidence(o) or o.get('test') not in (None,False)):
        return False
    try:
        wins=scm_winpay.offer_lines(tx,o,r['cid'],created)
    except (Stop,TypeError,KeyError,ValueError,AttributeError):
        return False
    if wins and (r['variant'] in wins or
            tx.one('SELECT 1 FROM scma_win_approval WHERE oid=?',canonical_id(o['id']))):
        return False
    subtotal=0
    seen=set()
    for line in o['line_items']:
        pid=canonical_id(line.get('product_id'))
        vid=canonical_id(line.get('variant_id'))
        qty,price=line.get('quantity'),vnd(line.get('price'))
        sku=line.get('sku')
        # Retired pre-order and known Stack fee, in addition to the live
        # auction, deposit and fee identities checked by _retail_variant.
        if (pid in ('100249666','101907332') or not vid or vid=='246378251'
                or vid in seen or type(qty) is not int or qty<1 or price<=0
                or type(sku) is not str or not sku.strip()
                or sku.strip().upper().startswith(('SCM-OFFER-','SCM-STACK-','SCM-FEE-','SCM-ADMIN-'))):
            return False
        # Sapo may omit the line amount. The verified rule is restricted to
        # this variant, which appears exactly once. Reject contradictory cuts.
        cut=mixed_discount(line)
        if vid in wins:
            if (cut!=0 or qty!=1 or not WIN_SKU.fullmatch(sku) or line.get('gift_card')
                    or line.get('requires_shipping') is not True or (pid and _partner(tx,pid))):return False
        else:
            if not pid:return False
            partner=_partner(tx,pid)
            if (partner and partner['cid']==r['cid']
                    or not _retail_variant(tx,pid,dict(line,id=vid),partner)):
                return False
            if vid==r['variant']:
                if pid!=r['product'] or qty!=1 or price!=r['listed'] or cut not in (0,discount):return False
            elif cut!=0 or _other_deal(tx,r['cid'],vid,created):
                return False
        seen.add(vid)
        subtotal+=price*qty
    return r['variant'] in seen and vnd(o.get('total_price'))==subtotal-discount+ship


def _match(r,o,tx=None):
    from scm_partner_stack import buyer
    created=instant(o.get('created_on'))
    items,fees=o.get('line_items'),o.get('shipping_lines')
    if (not canonical_id(o.get('id')) or r['issue']!='ready' or not r['issued']
            or r['oid'] and canonical_id(o['id'])!=r['oid']
            or buyer(o)!=r['cid'] or o.get('currency')!='VND' or o.get('test') or o.get('source_name')!='web'
            or not r['issued']<=created<r['expires'] or o.get('refunds')
            or type(items) is not list or not items or type(items[0]) is not dict
            or type(fees) is not list or len(fees)!=1 or type(fees[0]) is not dict):return False
    line=items[0]
    ship=vnd(fees[0].get('price'))
    if len(items)>1:return _mixed(tx,r,o,created,ship)
    return (canonical_id(line.get('variant_id'))==r['variant'] and canonical_id(line.get('product_id'))==r['product']
            and line.get('quantity')==1 and line.get('requires_shipping') is True and not line.get('gift_card')
            and vnd(line.get('price'))==r['listed'] and ship>=0
            and vnd(o.get('total_discounts'))==r['listed']-r['price']
            and vnd(o.get('total_price'))==r['price']+ship)


def _state(r,o,tx=None):
    if not _match(r,o,tx):return 'review'
    status=o.get('financial_status')
    if o.get('cancelled_on') or status=='voided':
        return 'review' if status=='paid' or o.get('paid_on') else 'cancelled'
    if status in ('pending','unpaid') and not o.get('paid_on'):return 'ordered'
    if status=='paid' and o.get('cancelled_on',True) is None:
        paid=instant(o.get('paid_on') or o.get('_receipt_at'))
        if instant(o.get('created_on'))<=paid<r['expires']:return 'paid'
    return 'review'


def win_discount(tx,order,cid):
    """Read-only proof for the QR matcher, including on its first observation.

    _match verifies the exact prepared lots. Calling paid_group_ok here
    would require settlement before the QR matcher can establish it.
    """
    label=marker(order)
    oid=canonical_id(order.get('id'))
    if not oid or not label:return
    row=tx.one('SELECT * FROM scma_buy_offer WHERE tag=? AND cid=?',label,cid)
    if (not row or row['state'] not in ('accepted','ordered','paid','expired','cancelled')
            or tx.one('SELECT 1 FROM scma_buy_offer WHERE oid=? AND id<>?',oid,row['id'])
            or not _match(row,order,tx) or len(order['line_items'])<2
            or not any(WIN_SKU.fullmatch(line['sku']) for line in order['line_items'])):return
    if row['state'] in ('paid','expired') and order.get('financial_status')!='paid':return
    if row['state']=='cancelled' and not order.get('cancelled_on'):return
    if order.get('financial_status')=='paid':
        stamp=order.get('paid_on') or order.get('_receipt_at')
        if (order.get('cancelled_on',True) is not None or
                (stamp and not instant(order.get('created_on'))<=instant(stamp)<row['expires'])):return
    return {key:row[key] for key in ('variant','price','listed','issued','expires')}


def bind_win_discount(tx,order,result,now):
    """Pin a successful win observation in the same savepoint as its ledger.

    A second batch must not reuse the same one-use deal before the next
    retail poll. Rollback of the win payment rolls back this binding too.
    """
    label=marker(order)
    if not label:return
    oid=canonical_id(order.get('id'))
    row=tx.one('SELECT * FROM scma_buy_offer WHERE tag=?',label)
    state={'pending':'ordered','void':'cancelled','paid':'paid'}.get(result['state'])
    require(oid and row and state and row['issue']=='ready' and canonical_id(row['rule'])
            and row['oid'] in (None,oid) and row['state'] in ('accepted','ordered','expired',state)
            and (row['state']!='expired' or state=='paid')
            and not tx.one('SELECT 1 FROM scma_buy_offer WHERE oid=? AND id<>?',oid,row['id']),'review')
    if row['state']==state and row['oid']==oid:return
    require(tx.do("""UPDATE scma_buy_offer SET state=?,oid=?,updated=?,rev=rev+1
                     WHERE id=? AND rev=? AND (oid IS NULL OR oid=?)""",
                  state,oid,now,row['id'],row['rev'],oid).rowcount==1,'review')
    tx.do("INSERT INTO scma_buy_event VALUES(?,?,'sapo',?,?,?)",
          row['id'],row['rev']+1,now,state,row['price'])


def release_ok(tx,o,*,summary=False):
    """Recheck a one-use code against the signed shopper before sending any parcel."""
    label=marker(o)
    oid=canonical_id(o.get('id'))
    row=tx.one('SELECT * FROM scma_buy_offer WHERE tag=? OR oid=?',label,oid)
    if not row:return not label
    if label!=row['tag'] or row['oid']!=oid or row['state']!='paid':return False
    if type(o.get('line_items')) is list and (len(o['line_items'])>1 or
            tx.one('SELECT 1 FROM scma_winpay WHERE oid=?',oid)):
        import scm_winpay
        if not scm_winpay.paid_group_ok(tx,oid,o):return False
    # The list view can omit paid_on even for a QR transaction previously
    # verified on the full order. The final parcel read always requires time.
    if summary and not o.get('paid_on') and not o.get('_receipt_at'):
        return o.get('financial_status')=='paid' and o.get('cancelled_on',True) is None and _match(row,o,tx)
    return _state(row,o,tx)=='paid'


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
            state=_state(row,o,tx)
            if (state=='paid' and len(o['line_items'])>1
                    and any(WIN_SKU.fullmatch(line['sku']) for line in o['line_items'])):
                # The retail poll does not inspect the bank transaction. Pin
                # the order, but let the QR matcher settle the whole group.
                import scm_winpay
                if not scm_winpay.paid_group_ok(tx,oid,o):
                    if row['state']=='expired':continue
                    state='ordered'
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
