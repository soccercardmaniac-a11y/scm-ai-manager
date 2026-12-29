"""Owner-only resolution of a winner checkout. No payment is initiated here.

A review always reads the order from Sapo, including its entire frozen group.
The digest only detects stale confirmations. It never proves payment or identity.
"""
from contextlib import ExitStack
import hashlib
import json
import re
import threading

import httpx

import scm_nonpayment
import scm_winpay as pay
from scm_evidence import canonical_id, instant, vnd
from scm_identity import ADMIN, Stop, require

DECISIONS=('approveWinner','cancelWinner')
# One single-store process. Bound the number of concurrent owner decisions,
# then use the same per-checkout locks as the normal reconciliation worker.
_DECIDING=threading.Lock()


def _target(tx,data,t):
    lot=data.get('id')
    require(type(lot) is str and 0<len(lot)<=48,'invalid')
    q=pay._row(tx,lot)
    row=tx.one("""SELECT s.*,i.rev FROM scma_sale s JOIN scma_item i ON i.id=s.lot
                  WHERE s.lot=? AND i.phase='listed'""",lot)
    require(q and row and row['status'] in ('won','expired') and q['state']!='paid'
            and row['leader']==q['cid']==data.get('customer') and q['cid']
            and 'orderId' in data and q['oid']==data['orderId']
            and all(type(data.get(k)) is int and data[k]==row[k] for k in ('rev','price','deadline')),
            'review_changed')
    require(q['state']=='review' or (row['deadline']<=t and not
            scm_nonpayment._evidence(tx,lot,q['cid'],row['deadline'])),'review_changed')
    require(q['pid'] and q['variant'] and not q['ref'] and not q['paid_at'] and not q['receipt']
            and (not q['oid'] or canonical_id(q['oid'])==q['oid']),'review_order')
    scm_nonpayment.check_source(tx,lot)
    return q


def _members(q):
    return q.get('members') or [q]


def _read(api,c,oid):
    require(canonical_id(oid)==oid and oid,'review_order')
    order=api.read(c,'orders/'+oid+'.json')['order']
    rows=api.read(c,'orders/'+oid+'/transactions.json')['transactions']
    require(type(order) is dict and type(rows) is list and all(type(r) is dict for r in rows),
            'review_order')
    return order,rows


def _bind(tx,q,oid,o):
    if not oid:return q
    q=pay._bind_lines(tx,q,oid,o)
    group=_members(q)
    master=group[0]['lot']
    require(any(m['lot']==q['lot'] for m in group) and not tx.one(
        'SELECT 1 FROM scma_winpay WHERE oid=? AND lot<>?',oid,master) and
        not tx.one('SELECT 1 FROM scma_void_order WHERE oid=?',oid) and
        not tx.one('SELECT 1 FROM scma_intent WHERE oid=?',oid) and
        not tx.one('SELECT 1 FROM scma_shipment WHERE oid=?',oid) and
        not tx.one('SELECT 1 FROM scma_qr_test WHERE oid=?',oid),'review_order')
    for m in group:
        scm_nonpayment.check_source(tx,m['lot'])
        require(m['state'] not in ('paid','preparing') and m['leader']==m['cid']==q['cid']
                and m['status'] in ('won','expired') and m.get('master',master)==master
                and not tx.one('SELECT 1 FROM scma_relist WHERE source=?',m['lot'])
                and not tx.one('SELECT 1 FROM scma_stock_draft WHERE source=?',m['lot']),'review_changed')
    return q


def _classify(q,oid,o,rows,t):
    require(not o.get('refunds') and not o.get('test'),'review_order')
    result=pay.evidence(q,oid,o,rows,t,owner_review=True)
    total,method=pay._amount(q,o)
    if result['state']=='paid':
        return 'paid',result,total,method
    if result['state']=='void':
        require(instant(o['created_on'])<=instant(o['cancelled_on'])<=t+1,'review_order')
        return 'void',result,total,method
    # Never cancel retail goods, a dispatched parcel, a successful or ambiguous
    # payment, or a live QR while the winner still has time to complete payment.
    only_wins=len(o['line_items'])==len(_members(q))
    def qr(r):
        method=canonical_id(r.get('payment_method_id'))
        return ((r.get('payment_method_id') is None or method==pay.METHOD) and
                (pay.norm(r.get('gateway'))==pay.norm(pay.GATEWAY)
                 or (r.get('gateway') in (None,'') and method==pay.METHOD)))
    unpaid=(o.get('financial_status')=='pending' and not o.get('paid_on') and qr(o)
            and o.get('closed_on',True) is None and o.get('cancelled_on',True) is None
            and o.get('fulfillment_status') in (None,'unfulfilled') and not o.get('fulfillments')
            and all(line.get('fulfillment_status') in (None,'unfulfilled')
                    and line.get('fulfilled_quantity') in (None,0)
                    and line.get('fulfillable_quantity',line['quantity'])==line['quantity']
                    for line in o['line_items'])
            and sum(r.get('status')=='pending' for r in rows)<=1
            and all(r.get('status') in ('error','failure') or
                    (r.get('status')=='pending' and r.get('kind')=='sale' and qr(r)
                     and r.get('currency')=='VND' and vnd(r.get('amount'))==total)
                    for r in rows))
    if unpaid and only_wins and t>=q['deadline']:
        return 'pending',result,total,method
    return 'unsettled',result,total,method


def _snapshot(engine,c,cid,data):
    db,api=engine.db,engine.provider
    with db.tx() as tx:
        t=db.now()
        db.advance(tx,t)
        base=_target(tx,data,t)
    # Resolve a missing binding without treating an absent receipt as proof
    # that a known order was cancelled. Include closed orders and all siblings.
    candidates=pay._find(api,c,dict(base,oid=None),db,strict=True)
    require(len(candidates)<=1 and (not base['oid'] or candidates=={base['oid']}),'review_order')
    oid=next(iter(candidates),None)
    if oid:
        order,rows=_read(api,c,oid)
    else:
        order,rows={},[]
    with db.tx() as tx:
        current=_target(tx,data,db.now())
        q=_bind(tx,current,oid,order)
        group=_members(q)
        items=[dict(id=m['lot'],title=tx.one('SELECT title FROM scma_item WHERE id=?',m['lot'])['title'],
                    price=m['price']) for m in group]
        if not oid:
            # A cancelled checkout can come back into review after a disputed
            # earlier receipt. Never silently clear that receipt from the record.
            require(not tx.one('SELECT 1 FROM scma_void_order WHERE lot=?',q['lot']),'review_order')
    if len(group)>1 and not base.get('members'):
        require(pay._find(api,c,dict(q,oid=None),db,strict=True)=={oid},'review_order')
    if oid:
        state,result,total,method=_classify(q,oid,order,rows,db.now())
    else:
        require(q['status']=='expired' and q['deadline']<=db.now(),'review_wait')
        state,result,total,method='empty',None,q['price'],None
    number=canonical_id(str(order.get('order_number') or order.get('name') or '').lstrip('#'))
    view=dict(orderId=oid,orderNumber=number,items=items,count=len(items),total=total,
              fulfillment=method,decision=state,canApprove=state=='paid',
              canManual=state=='pending',canCancel=state in ('pending','void','empty'))
    signature=[cid,view,order.get('created_on'),result,
               [(m['lot'],m['cid'],m['deadline'],m['variant'],m['sku'],m['oid']) for m in group],
               [(r.get('id'),r.get('status'),r.get('kind'),r.get('amount')) for r in rows]]
    view['reviewToken']=hashlib.sha256(json.dumps(signature,sort_keys=True).encode()).hexdigest()
    return view,q,order,result


def _safe_snapshot(engine,c,cid,data):
    try:
        return _snapshot(engine,c,cid,data)
    except Stop as e:
        if e.reason in ('review','pending'):raise Stop('review_order') from e
        raise
    except (httpx.HTTPError,OSError) as e:
        raise Stop('review_sapo',503) from e
    except (ValueError,TypeError,KeyError,AttributeError,StopIteration) as e:
        raise Stop('review_order') from e


def preview(engine,cid,data):
    with engine.provider.client() as c:
        return _safe_snapshot(engine,c,cid,data)[0]


def _manual(tx,view,value,t):
    """Owner's recorded receipt time. Never create a Sapo transaction."""
    require(view['canManual'] and view['orderId'],'review_unpaid')
    require(type(value) is str and re.fullmatch(r'[A-Za-z0-9._/-]{6,80}',value.strip()),'review_reference')
    text=value.strip().upper()
    bare=re.sub('[^A-Z0-9]','',text)
    require(len(bare)>=6 and len(set(bare))>1 and bare not in
            ('MANUAL','PENDING','UNPAID',view['orderId'],view['orderNumber']),'review_reference')
    # Historical auto-QR records use a bank-scoped hash only. Check common
    # representations of the store's receiving bank in addition to the
    # independent reference index used by every new winner checkout.
    for bank in ('MB','MBBANK','MB BANK','MBB','970422'):
        candidate=hashlib.sha256((bank+'\0'+text).encode()).hexdigest()
        require(pay.unused_receipt(tx,candidate,'manual:'+view['orderId']),'review_duplicate')
    fingerprint=pay.receipt_key(text)
    return dict(state='paid',manual=True,fulfillment=view['fulfillment'],total=view['total'],
                ref='manual:'+fingerprint,receipt='manual:'+view['orderId'],paid_at=t,
                fingerprint=fingerprint,tail=text[-4:])


def match_manual(db,api,c,q):
    """Reconcile, never debit, reopen, cancel, or grant a second sale."""
    oid=q['oid']
    with db.tx() as tx:
        stored=tx.one("""SELECT * FROM scma_win_receipt
                         WHERE oid=? AND origin='manual' AND match_state<>'matched'""",oid)
    if not stored:return
    order,rows=_read(api,c,oid)
    state='review'
    try:
        status,result,total,method=_classify(q,oid,order,rows,db.now())
        require(total==stored['total'] and len(order['line_items'])==len(_members(q))
                and method==q['fulfillment'],'review')
        if status=='pending':
            state='pending'
        if status=='paid' and result['fingerprint']==stored['fingerprint']:
            state='matched'
    except (Stop,TypeError,ValueError,KeyError,AttributeError,StopIteration):
        state='review'
    with db.tx() as tx:
        current=tx.one("SELECT * FROM scma_win_receipt WHERE oid=?",oid)
        if current!=stored:return
        if state=='matched':
            if pay.unused_receipt(tx,result['ref'],result['receipt']):
                require(tx.do("""UPDATE scma_winpay SET ref=?,receipt=?
                             WHERE oid=? AND state='paid' AND receipt=? AND ref=?""",
                             result['ref'],result['receipt'],oid,'manual:'+oid,
                             'manual:'+stored['fingerprint']).rowcount==1,'review')
                for m in _members(q):
                    require(tx.do("""UPDATE scma_winpay SET paid_at=? WHERE lot=? AND state='paid'
                                    AND oid=?""",result['paid_at'],m['lot'],m['oid']).rowcount==1,'review')
            else:
                state='review'
        if current['match_state']!=state:
            tx.do('UPDATE scma_win_receipt SET match_state=? WHERE oid=?',state,oid)


def _cancel(api,c,oid,q,db,view):
    # One Sapo order, zero refunds/restocks/emails. A timeout is not proof of
    # failure or success. Read back instead of repeating the external write.
    try:
        c.post(ADMIN+'orders/'+oid+'/cancel.json',json={'order_cancel':{
            'reason':'other','restock':False,'email':False}}).raise_for_status()
    except (httpx.HTTPError,OSError):
        pass
    try:
        order,rows=_read(api,c,oid)
        state,result,total,method=_classify(q,oid,order,rows,db.now())
        require(state=='void','review_paid' if state=='paid' else 'review_cancel')
        require(total==view['total'] and method==view['fulfillment']
                and len(order['line_items'])==len(_members(q)),'review_cancel')
        return order,result
    except Stop as exc:
        if exc.reason=='review_paid':raise
        raise Stop('review_cancel') from exc
    except (httpx.HTTPError,OSError,KeyError,TypeError,ValueError,AttributeError) as exc:
        raise Stop('review_cancel') from exc


def _commit(engine,cid,data,previous,digest,q,view,o,result):
    db=engine.db
    op,key,oid=data['op'],data['key'],view['orderId']
    with db.tx() as tx:
        replay=previous(tx)
        if replay:return replay
        t=db.now()
        db.advance(tx,t)
        current=_bind(tx,_target(tx,data,t),oid,o)
        require(current==q,'review_changed')
        if oid:
            if op=='approveWinner' and view['canManual']:
                result=_manual(tx,view,data.get('manualReference'),t)
            require(result['state']==('paid' if op=='approveWinner' else 'void'),'review_changed')
            pay._apply(tx,q,oid,result,t,owner_review=True)
        else:
            require(op=='cancelWinner' and view['decision']=='empty','review_order')
            tx.do("""UPDATE scma_winpay SET state='hidden',cleanup=1,until_ts=0
                     WHERE lot=? AND oid IS NULL AND state<>'paid'""",q['lot'])
        subjects=[q['lot']]+[m['lot'] for m in _members(q) if m['lot']!=q['lot']]
        for n,lot in enumerate(subjects):
            tx.do('INSERT INTO scma_staff_log VALUES(?,?,?,?,?,?)',
                  key if n==0 else key+'/'+str(n),cid,digest,t,op,lot)
        return dict(saved=True,id=q['lot'])


def decide(engine,cid,data,previous,digest):
    op=data['op']
    require(data.get('confirm')==op and data.get('checkedPayment') is True
            and type(data.get('reviewToken')) is str and len(data['reviewToken'])==64,'confirm')
    db,api=engine.db,engine.provider
    with _DECIDING:
        with db.tx() as tx:
            replay=previous(tx)
            if replay:return replay
        with api.client() as c, ExitStack() as locks:
            # Take locks for the exact group before the last order read. This
            # keeps the sweeper from observing a half-finished cancellation.
            with db.tx() as tx:base=_target(tx,data,db.now())
            if not base['oid']:
                _,base,_,_=_safe_snapshot(engine,c,cid,data)
            for lock in sorted({pay._lock(m['lot']) for m in _members(base)},key=id):
                locks.enter_context(lock)
            view,q,order,result=_safe_snapshot(engine,c,cid,data)
            require({m['lot'] for m in _members(base)}=={m['lot'] for m in _members(q)}
                    and data['reviewToken']==view['reviewToken'],'review_changed')
            if op=='approveWinner':
                if 'manualReference' in data:
                    require(view['canManual'],'review_changed')
                else:
                    require(view['canApprove'],'review_unpaid')
            else:
                require('manualReference' not in data,'review_changed')
                require(op=='cancelWinner' and view['canCancel'],'review_paid')
                if view['decision']=='pending':
                    order,result=_cancel(api,c,view['orderId'],q,db,view)
            saved=_commit(engine,cid,data,previous,digest,q,view,order,result)
            if op=='cancelWinner':
                # Cleanup is resumable. Never roll back a committed cancellation
                # or make a buyer pay again because a product hide timed out.
                for m in _members(q):
                    try:
                        with db.tx() as tx:line=pay._row(tx,m['lot'])
                        pay._hide(db,api,c,line)
                    except Exception:
                        break
            return saved
