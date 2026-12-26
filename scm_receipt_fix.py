"""Offline shop-owner exceptions for exact, already-paid, previously reviewed Sapo wins.
No public route, Sapo write, new payment, or shipment. The caller must supply a pinned
decision separately from the authenticated Sapo reads. Never pass customer input.
"""
import hashlib

from scm_evidence import canonical_id, instant, vnd
from scm_identity import require
import scm_review as review
import scm_winpay as pay


def apply(tx,o,rows,now,*,oid,number,prices,total,reason,coupon='',discount=0):
    require(reason in ('owner_confirmed','owner_discount') and
            (reason=='owner_discount')==bool(coupon and discount>0),'review')
    require(canonical_id(o.get('id'))==oid and str(o.get('name') or o.get('order_number')).lstrip('#')==number
            and not o.get('closed_on') and not o.get('fulfillments') and not o.get('refunds') and
            o.get('fulfillment_status','missing') in (None,'unfulfilled','not_fulfilled') and
            o.get('financial_status')=='paid' and 0<instant(o.get('paid_on'))<=now+1
            and not o.get('cancelled_on') and vnd(o.get('total_price'))==total,'review')
    lines=o['line_items']
    require(sorted(vnd(line['price']) for line in lines)==sorted(prices) and
            all(line.get('quantity')==1 and not line.get('fulfilled_quantity') for line in lines),'review')
    decision=dict(reason=reason,total=total,coupon=coupon,discount=discount)
    previous=pay.approval(tx,oid)
    if previous:
        require(previous==decision and pay.paid_group_ok(tx,oid,o),'review')
        return 'already'
    lot=tx.one("SELECT lot FROM scma_winpay WHERE sku=? AND variant=?",lines[0]['sku'],
               canonical_id(lines[0]['variant_id']))
    require(lot,'review')
    q=review._bind(tx,pay._row(tx,lot['lot']),oid,o)
    members=review._members(q)
    pairs={(m['variant'],m['pid']) for m in members}
    require(len(members)==len(lines) and all(m['state']=='review' and not m.get('collected_at')
            and not tx.one('SELECT 1 FROM scma_partner_lot WHERE lot=?',m['lot']) for m in members)
            and all((canonical_id(line['variant_id']),canonical_id(line['product_id'])) in pairs for line in lines),
            'review')
    manual=reason=='owner_confirmed'
    require(not manual or (len(members)==1 and q['oid']==oid),'review')
    result=pay.evidence(q,oid,o,rows,now,owner_review=True,approved=decision)
    require(result['state']=='paid' and result['fulfillment']=='ship' and result['total']==total and
            bool(result.get('manual'))==manual and (manual or result['paid_at']<q['deadline']),'review')
    pay._apply(tx,q,oid,result,now,owner_review=True)
    if manual:
        # This matches the successful Sapo sale to the owner's confirmation.
        # Keep origin manual and tail empty. Never invent a bank reference.
        require(tx.do("""UPDATE scma_win_receipt SET match_state='matched' WHERE oid=? AND
                origin='manual' AND match_state='pending' AND fingerprint=?""",
                oid,result['fingerprint']).rowcount==1,'review')
    tx.do('INSERT INTO scma_win_approval(oid,approved_at,reason,discount,coupon) VALUES(?,?,?,?,?)',
          oid,now,reason,discount,coupon)
    require(pay.paid_group_ok(tx,oid,o),'review')
    action=('Chủ shop xác nhận đã nhận đủ tiền · Sapo thiếu mã tham chiếu ngân hàng' if manual
            else 'Chủ shop duyệt riêng mã '+coupon+' · giảm '+format(discount,',').replace(',','.')+'đ')
    digest=hashlib.sha256(str((oid,decision,result['fingerprint'])).encode()).hexdigest()
    for m in members:
        tx.do('INSERT INTO scma_staff_log(opid,cid,digest,at,action,subject) VALUES(?,?,?,?,?,?)',
              'owner-review/'+oid+'/'+m['lot'],'release',digest,now,action,m['lot'])
    return 'applied'
