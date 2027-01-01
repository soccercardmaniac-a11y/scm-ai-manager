"""Partner dispatch inbox. Sapo is read-only here; no client-supplied payment or line data."""
import hashlib
import json
import re
import time

import httpx
import scm_offer_receipts as offers
import scm_intake
import scm_direct

from scm_bank import GATEWAY, match, norm
from scm_evidence import canonical_id, instant, vnd
from scm_identity import Stop, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_partner_dispatch(
  cid TEXT NOT NULL, oid TEXT NOT NULL, fingerprint TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('new','accepted','packed','sent','kept')),
  waiting INTEGER NOT NULL, checked INTEGER NOT NULL, changed INTEGER NOT NULL,
  number TEXT NOT NULL, mixed INTEGER NOT NULL, delivery TEXT NOT NULL,
  PRIMARY KEY(cid,oid));
CREATE INDEX IF NOT EXISTS scma_partner_waiting ON scma_partner_dispatch(cid,waiting,checked);
""" + scm_intake.SCHEMA + scm_direct.SCHEMA
# Inbox projections never include a recipient. Only scm_direct may release one packed label.
FIELDS = ('id,name,order_number,created_on,source_name,test,currency,cancelled_on,closed_on,'
          'financial_status,paid_on,refunds,fulfillment_status,shipping_lines,line_items,total_price,total_discounts')
BATCH = 100
PAGES = 3
FOLLOW_UP = 6
DIRECT_SECONDS = 24*3600
HUB_SECONDS = 48*3600
REQUIRED = frozenset(('id','line_items','created_on','source_name','currency','financial_status',
                      'cancelled_on','closed_on','fulfillment_status','shipping_lines'))


def _owned(tx, cid, *, owner=False):
    from scm_partner import require_partner
    if not owner:require_partner(tx,cid)
    items = {}
    for row in tx.rows("""SELECT pid,name,created,variants FROM scma_partner_product
                          WHERE cid=? AND stage='published' AND pid IS NOT NULL""",cid):
        for variant,sku in json.loads(row['variants']).items():
            if canonical_id(variant) and canonical_id(row['pid']) and sku:
                items[variant] = dict(row,sku=sku)
    for row in tx.rows("""SELECT w.pid,w.variant,w.oid,w.sku,w.started AS created,w.state,w.fulfillment,
                              w.collected_at,i.title AS name,s.price,s.status
                       FROM scma_partner_lot a JOIN scma_item i ON i.id=a.lot
                       JOIN scma_sale s ON s.lot=a.lot JOIN scma_winpay w ON w.lot=a.lot
                       WHERE a.cid=? AND w.cid=s.leader""",cid):
        if canonical_id(row['variant']) and canonical_id(row['pid']):
            from scm_winpay import provider_id
            row['oid']=provider_id(row['oid'])
            items[row['variant']] = row
    return items


def _delivery(order):
    methods=order.get('shipping_lines')
    if not isinstance(methods,list) or len(methods)!=1 or not isinstance(methods[0],dict):
        return 'unknown'
    label=' '.join(norm(methods[0].get(k)) for k in
                   ('title','name','code','shipping_method_name','shipping_rate_name','service_name'))
    if re.search(r'\bkeep[\s_-]*stack\b',label):return 'stack'
    if re.search(r'\b(pick[ _-]?up|tại cửa hàng|tự đến|nhận tại|lấy sau)\b',label):return 'unknown'
    if re.search(r'\b(ship|shipping|giao hàng|giao ngay|giao tận|vận chuyển|freeship|delivery)\b',label):return 'ship'
    return 'unknown'


def _text(value):
    return ' '.join(value.split())[:300] if type(value) is str else ''


def _project(order, items, now):
    """Exact Sapo identities only. A matching name, category or SKU alone never grants access."""
    oid=canonical_id(order.get('id'))
    lines=order.get('line_items')
    created=instant(order.get('created_on'))
    if (not oid or not 0<created<now+1 or order.get('source_name')!='web' or order.get('test')
            or order.get('currency')!='VND' or not isinstance(lines,list) or not lines):
        return
    delivery=_delivery(order)
    visible=[]
    binding=[]
    review=collected=False
    open_lines=True
    explicit=True
    for line in lines:
        if not isinstance(line,dict):
            review=True
            continue
        variant=canonical_id(line.get('variant_id'))
        item=items.get(variant)
        # Sapo can list a physical order before the winpay worker links its ID.
        # Do not fingerprint just the retail subset or finalize partner custody
        # while this partner's own winning line is unresolved.
        if item and 'oid' in item and (item['oid']!=oid or item['state'] not in ('pending','paid')):
            return
        if not item and str(line.get('sku','')).startswith('SCM-WIN-') and any(
                'oid' in v and v['sku']==line['sku'] for v in items.values()):
            return
        if not item or created<item['created']:continue
        if ((line.get('product_id') is not None and canonical_id(line['product_id'])!=item['pid'])
            or (line.get('sku') and line['sku']!=item['sku'])
            or (line.get('product_id') is None and line.get('sku')!=item['sku'])):
            review=True
            continue
        qty,price=line.get('quantity'),vnd(line.get('price'))
        if type(qty) is not int or qty<1 or price<0:
            review=True
            continue
        if 'oid' in item:
            if item['oid']!=oid or qty!=1 or price!=item['price'] or line.get('sku')!=item['sku']:
                review=True
                continue
            collected=collected or bool(item['collected_at'])
            if order.get('financial_status')=='paid' and not (
                    item['state']==item['status']=='paid' and item['fulfillment']==delivery):
                review=True
        # Published partner products are physical. Sapo may omit the flag on
        # retail projections, but an explicit conflict must never authorize a parcel.
        if line.get('requires_shipping',True) is not True or line.get('gift_card'):
            review=True
        if (line.get('fulfillment_status') not in (None,'unfulfilled','not_fulfilled')
                or line.get('fulfilled_quantity')
                or line.get('fulfillable_quantity',qty)!=qty):
            open_lines=False
        if 'fulfillment_status' not in line and 'fulfillable_quantity' not in line:explicit=False
        label=_text(line.get('variant_title'))
        visible.append(dict(name=item['name'],variant='' if label=='Default Title' else label,
                            quantity=qty,price=price))
        binding.append((variant,price,qty))
    if not visible:return
    mixed=len(visible)!=len(lines)
    status=order.get('financial_status')
    stamp=instant(order.get('paid_on') or order.get('_receipt_at'))
    if order.get('cancelled_on') or status=='voided':payment='cancelled'
    elif review or order.get('refunds') or order.get('cancelled_on',True) is not None:payment='review'
    elif status=='paid' and created<=stamp<now+1:payment='paid'
    elif status in ('pending','unpaid') and not order.get('paid_on'):payment='pending'
    else:payment='review'
    # On split shipments the main shop may already have sent its own lines.
    # A partially fulfilled order needs explicit evidence our part is still open.
    status=order.get('fulfillment_status','missing')
    active=open_lines and not collected and order.get('closed_on',True) is None and (
        status in (None,'unfulfilled','not_fulfilled') or (mixed and status in ('partial','partially_fulfilled') and explicit))
    number=str(order.get('name') or order.get('order_number') or '').lstrip('#')
    if not re.fullmatch(r'[a-zA-Z_-]{0,8}[0-9]{1,22}',number):number=oid
    row=dict(id=oid,number='#'+number,created=int(created),lines=visible,mixed=mixed,
             delivery=delivery,payment=payment,recipient=None)
    fingerprint=hashlib.sha256(json.dumps([oid,delivery,mixed,sorted(binding)]).encode()).hexdigest()
    return row, fingerprint, active


def _task(projection, old):
    row,signature,active=projection
    row['state']=old['state'] if old else 'new'
    if old and old['fingerprint']!=signature and row['payment']!='cancelled':
        row['payment']='review'
    row['actionable']=bool(active and row['payment']=='paid' and row['delivery']!='unknown'
                           and row['state'] not in ('sent','kept'))
    return row


def _needs_time(order):
    return (order.get('financial_status')=='paid' and order.get('paid_on') in (None,'')
            and not order.get('cancelled_on') and not order.get('refunds'))


def _qr_time(api,c,oid,order):
    """If the full order omits paid_on, require a single matching successful Sapo bank receipt."""
    if norm(order.get('gateway'))!=norm(GATEWAY) or vnd(order.get('total_price'))<=0:return
    try:
        rows=api.read(c,'orders/'+oid+'/transactions.json')['transactions']
    except (httpx.HTTPError,ValueError,TypeError,KeyError):
        return
    if not isinstance(rows,list) or not all(
            type(r) is dict and canonical_id(r.get('order_id'))==oid and canonical_id(r.get('id'))
            and not r.get('test') and r.get('kind') in ('sale','capture','authorization')
            and r.get('status') in ('success','pending','failure','error') for r in rows):return
    sales=[r for r in rows if r['kind'] in ('sale','capture') and r['status'] in ('success','pending')]
    if len(sales)!=1:return
    r=sales[0]
    flags=match(order,r)
    if (r.get('currency')=='VND' and vnd(r.get('amount'))==vnd(order.get('total_price'))
            and flags['rail'] in ('qr','transfer','virtual_account')
            and all(flags[k] for k in ('exact_gateway','web','automatic','valid_method','sale',
                                       'order_link','bank_present','reference_present'))):
        return r.get('created_on')  # _project checks order creation and the current clock.


def _offer_projection(order,result):
    """Retain contradictory evidence, never the customer's private code."""
    label=offers.marker(order)
    if not label:return
    result['_offer_tag']=label
    lines=order.get('line_items')
    if type(lines) is not list or len(lines)<2:return
    from scm_partner_stack import buyer
    if (not offers.mixed_evidence(order) or
            (order.get('customer_id') is not None and not buyer(order))):
        result['_offer_conflict']=True
    # A line allocation may also contain the coupon. Keep only the checked
    # amount or an invalid sentinel, matching the shipping projection.
    result['line_items']=[]
    for line in lines:
        if type(line) is dict and 'discount_allocations' in line:
            line=dict(line,total_discount=offers.mixed_discount(line))
            line.pop('discount_allocations')
        result['line_items'].append(line)


def _single(api,c,oid,*,verify_payment=True,buyer_id=False):
    fields=FIELDS
    path='orders/'+oid+'.json'
    try:
        obj=api.read(c,path,fields=fields+(',customer_id,customer,discount_codes' if buyer_id else ''))['order']
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code not in (400,422):raise
        obj=None
    if (obj is None or not REQUIRED.issubset(obj) or (verify_payment and _needs_time(obj))
            or (vnd(obj.get('total_discounts',0))>0 and
                ('discount_codes' not in obj or not obj.get('customer') and not obj.get('customer_id')))
            or (buyer_id and not obj.get('customer') and not obj.get('customer_id'))):
        obj=api.read(c,path)['order']
    require(type(obj) is dict and canonical_id(obj.get('id'))==oid,'orders_unavailable',503)
    result={k:obj[k] for k in fields.split(',') if k in obj and k!='discount_codes'}
    _offer_projection(obj,result)
    if buyer_id or result.get('_offer_tag'):
        from scm_partner_stack import buyer
        result['customer_id']=buyer(obj)
    if verify_payment and _needs_time(obj):result['_receipt_at']=_qr_time(api,c,oid,obj)
    return result


def _scan(api,c,page,earliest):
    orders={}
    more=False
    for k in range((page-1)*PAGES+1,page*PAGES+1):
        rows=api._find_orders(c,BATCH,k,FIELDS+',customer_id,discount_codes')
        if rows and any(not REQUIRED.issubset(r) for r in rows):
            # Some Sapo Web versions accept projections but omit nested fields.
            try:
                rows=api.read(c,'orders.json',status='any',limit=BATCH,page=k)['orders']
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code not in (400,422):raise
                rows=api.read(c,'orders.json',limit=BATCH,page=k)['orders']
            rows=[{f:r[f] for f in (FIELDS+',customer_id,customer,discount_codes,returns').split(',') if f in r} for r in rows]
        require(type(rows) is list and len(rows)<=BATCH and all(type(r) is dict for r in rows),
                'orders_unavailable',503)
        for order in rows:
            oid=canonical_id(order.get('id'))
            if oid and instant(order.get('created_on'))>=earliest:
                clean={k:order[k] for k in (FIELDS+',customer_id').split(',') if k in order}
                _offer_projection(order,clean)
                if clean.get('_offer_tag') and not clean.get('customer_id') and not clean.get('_offer_conflict'):
                    clean=_single(api,c,oid,verify_payment=False,buyer_id=True)
                orders.setdefault(oid,clean)
        more=len(rows)==BATCH and not all(0<instant(r.get('created_on'))<earliest for r in rows)
        if not more:break
    return orders,more


def _previous(tx,cid,oid):
    return tx.one('SELECT state,fingerprint FROM scma_partner_dispatch WHERE cid=? AND oid=?',cid,oid)


def _observe(tx,cid,order,result,now):
    import scm_partner_finance,scm_partner_stack
    scm_partner_finance.record(tx,cid,order,result,now)
    scm_partner_stack.record(tx,cid,order,result,now)


def _record(tx,cid,result,now,order=None):
    """Task state and the original line fingerprint are independent for each seller."""
    oid=result[0]['id']
    old=_previous(tx,cid,oid)
    if order is not None and result[0]['payment']=='paid' and not offers.release_ok(tx,order):
        result[0]['payment']='review'
    row=_task(result,old)
    waiting=result[2] and row['payment']!='cancelled' and row['state'] not in ('sent','kept')
    tx.do("""INSERT INTO scma_partner_dispatch(cid,oid,fingerprint,state,waiting,checked,changed,number,mixed,delivery)
             VALUES(?,?,?,'new',?,?,?,?,?,?) ON CONFLICT(cid,oid) DO UPDATE
             SET waiting=excluded.waiting,checked=excluded.checked""",
             cid,oid,result[1],int(waiting),now,now,row['number'],int(row['mixed']),row['delivery'])
    if not old and order is not None and result[2]:scm_direct.pin(tx,cid,row,result[1])
    if order is not None:_observe(tx,cid,order,result,now)
    return row


def dispatch(engine):
    """One background scan for all eligible partners. Never return orders or buyer data."""
    db,api=engine.db,engine.provider
    with db.tx() as tx:
        partners=tx.rows('SELECT cid FROM scma_partner WHERE active=1')
    eligible=0
    by_variant={}
    pending={}
    earliest=db.now()
    for partner in partners:
        cid=partner['cid']
        try:
            with db.tx() as tx:
                items=_owned(tx,cid)
                unfinished=tx.rows("""SELECT oid,checked FROM scma_partner_dispatch
                              WHERE cid=? AND waiting=1 ORDER BY checked,oid LIMIT ?""",cid,FOLLOW_UP)
        except Stop as exc:
            if exc.reason=='forbidden':continue
            raise
        eligible+=1
        if not items:continue
        for variant,item in items.items():
            by_variant.setdefault(variant,set()).add(cid)
            earliest=min(earliest,item['created'])
        for task in unfinished:
            pending.setdefault(task['oid'],{})[cid]=task['checked']
    if not by_variant:return eligible
    try:
        with api.client() as c:
            orders,_=_scan(api,c,1,earliest)
            # A mixed order needs at most one follow-up, with a store-wide budget.
            # Payment evidence and shipping details are checked on demand in inbox/change.
            checked=sorted(pending.keys()-orders.keys(),key=lambda k:(min(pending[k].values()),k))[:FOLLOW_UP]
            for oid in checked:
                try:
                    orders[oid]=_single(api,c,oid,verify_payment=False)
                except (httpx.HTTPError,Stop,ValueError,KeyError,TypeError):
                    # A stale assignment must not strand unrelated new orders.
                    continue
    except Exception:
        raise Stop('orders_unavailable',503) from None

    if checked:
        # Rotate even a deleted or unavailable order to the back of the retry queue.
        # Do not change assignment, acceptance or access when a read fails.
        with db.tx() as tx:
            for oid in checked:
                for cid in pending[oid]:
                    tx.do('UPDATE scma_partner_dispatch SET checked=? WHERE cid=? AND oid=? AND waiting=1',
                          db.now(),cid,oid)

    # This index only narrows the scan. Revalidate the live seller and exact line bindings
    # in a separate transaction per seller before recording any tasks.
    candidates={}
    for oid,order in orders.items():
        lines=order.get('line_items')
        if not isinstance(lines,list):continue
        for line in lines:
            if not isinstance(line,dict):continue
            for cid in by_variant.get(canonical_id(line.get('variant_id')),()):
                candidates.setdefault(cid,set()).add(oid)
    for cid,ids in candidates.items():
        try:
            with db.tx() as tx:
                items=_owned(tx,cid)
                now=db.now()
                for oid in ids:
                    result=_project(orders[oid],items,now)
                    if result:_record(tx,cid,result,now,orders[oid])
        except Stop as exc:
            if exc.reason!='forbidden':raise
    return eligible


def _clock(tx,cid,row,now):
    """The verified payment starts the handoff clock. Packing never resets it."""
    receipt=tx.one("""SELECT received FROM scma_revenue WHERE cid=? AND oid=? AND payment='paid'
                      AND binding IS NOT NULL AND received>=created AND received<=?""",cid,row['id'],now)
    paid=receipt['received'] if receipt and row.get('payment','paid')=='paid' else None
    limit={'direct':DIRECT_SECONDS,'scm':HUB_SECONDS}.get(row['route'])
    due=paid+limit if paid and limit else None
    handed=row['state'] in ('sent','kept')
    row.update(paidAt=paid,dueAt=due,overdue=bool(due and not handed and now>=due))
    return row


def partner_state(state):
    return {'accepted':'new','kept':'sent'}.get(state,state)


def _partner_row(tx,cid,row,fingerprint,now):
    """Expose only this warehouse's work. Never disclose why SCM requested a transfer."""
    task=scm_direct.decorate(tx,cid,dict(row),fingerprint)
    _clock(tx,cid,task,now)
    task['state']=partner_state(task['state'])
    if not task['dueAt'] or (not task['actionable'] and task['state']!='sent'):
        if task['payment']=='paid':task['payment']='review'
        task.update(route='review',actionable=False,paidAt=None,dueAt=None,overdue=False)
    task['received']=scm_intake.received(tx,cid,task['id'])
    return {k:task[k] for k in ('id','number','created','lines','payment','state','actionable',
                                'route','carrier','tracking','shipped','verified','received',
                                'paidAt','dueAt','overdue')}


def inbox(engine,cid,page=1,*,recipients=True):
    """One logical page scans up to three Sapo pages. Keep only opaque local task markers."""
    require(type(page) is int and 1<=page<=10000,'invalid')
    db,api=engine.db,engine.provider
    with db.tx() as tx:
        items=_owned(tx,cid)
        if not items:return dict(orders=[],newCount=0,page=page,more=False,now=db.now())
        unfinished=tx.rows("""SELECT oid FROM scma_partner_dispatch
                              WHERE cid=? AND waiting=1 ORDER BY checked LIMIT ?""",cid,FOLLOW_UP)
    try:
        with api.client() as c:
            orders,more=_scan(api,c,page,min(p['created'] for p in items.values()))
            if page==1:
                for r in unfinished:
                    oid=r['oid']
                    if oid not in orders:
                        orders[oid]=_single(api,c,oid)
            for oid,order in orders.items():
                if _needs_time(order) and '_receipt_at' not in order and _project(order,items,db.now()):
                    orders[oid]=order=_single(api,c,oid)
    except Exception:
        raise Stop('orders_unavailable',503) from None
    # Never hold a write transaction over HTTP. Re-check account and item bindings
    # after the network wait, including revocation and auction payment changes.
    with db.tx() as tx:
        items=_owned(tx,cid)
        now=db.now()
        visible=[]
        for oid,order in orders.items():
            result=_project(order,items,now)
            if not result:continue
            row=_record(tx,cid,result,now,order)
            visible.append(_partner_row(tx,cid,row,result[1],now))
        count=tx.one("""SELECT COUNT(*) n FROM scma_partner_dispatch d
                     JOIN scma_revenue r ON r.cid=d.cid AND r.oid=d.oid
                     WHERE d.cid=? AND d.state IN ('new','accepted') AND d.waiting=1
                       AND d.delivery IN ('ship','stack') AND r.payment='paid'
                       AND r.binding IS NOT NULL AND r.received>=r.created AND r.received<=?""",cid,now)['n']
    visible.sort(key=lambda o:(o['created'],int(o['id'])),reverse=True)
    return dict(orders=visible,page=page,more=more,newCount=count,now=now)


def change(engine,cid,data):
    """Only transition this partner's own previously seen task after a fresh provider read."""
    from scm_partner import require_partner
    db,api=engine.db,engine.provider
    oid,target=canonical_id(data.get('id')),data.get('state')
    # A single public handoff action prevents inferring customer preferences by
    # probing different targets. Only SCM needs the old internal custody codes.
    require(oid and target in ('packed','sent'),'invalid')
    def saved(tx,now):
        task=tx.one("""SELECT oid AS id,state,delivery,mixed,fingerprint FROM scma_partner_dispatch
                       WHERE cid=? AND oid=?""",cid,oid)
        scm_direct.decorate(tx,cid,task,task.pop('fingerprint'))
        _clock(tx,cid,task,now)
        return dict(saved=True,id=oid,state=target,route=task['route'] if task['dueAt'] else 'review',
                    paidAt=task['paidAt'],dueAt=task['dueAt'],overdue=task['overdue'])
    def done(tx,old):
        if target=='sent':require(not tx.one('SELECT 1 FROM scma_direct WHERE oid=?',oid),'changed')
        return old['state']==target or (target=='sent' and old['state']=='kept')
    with db.tx() as tx:
        require_partner(tx,cid)
        old=_previous(tx,cid,oid)
        require(old,'forbidden',403)
        if done(tx,old):return saved(tx,db.now())
    try:
        with api.client() as c:
            order=_single(api,c,oid,buyer_id=True)
    except Exception:
        raise Stop('orders_unavailable',503) from None
    with db.tx() as tx:
        items=_owned(tx,cid)
        old=_previous(tx,cid,oid)
        t=db.now()
        result=_project(order,items,t)
        require(old and result,'changed')
        if done(tx,old):return saved(tx,t)
        row=_record(tx,cid,result,t,order)
        import scm_winpay
        require(scm_winpay.paid_group_ok(tx,oid,order),'changed')
        task=_partner_row(tx,cid,row,result[1],t)
        require(task['actionable'] and {'new':'packed','packed':'sent'}.get(task['state'])==target,'changed')
        state='kept' if target=='sent' and row['delivery']=='stack' else target
        tx.do("""UPDATE scma_partner_dispatch SET state=?,waiting=?,checked=?,changed=?
                 WHERE cid=? AND oid=?""",state,int(target!='sent'),t,t,cid,oid)
        if target=='sent':
            import scm_partner_stack
            row['state']=state
            scm_partner_stack.record(tx,cid,order,result,t)
        return saved(tx,t)


def owner_summary(tx,now=None):
    """Owner-only index of partner assignments. No customer or receipt fields."""
    rows=tx.rows("""SELECT number,oid AS id,state,changed AS at,cid,mixed,delivery,fingerprint,
                     (SELECT i.at FROM scma_intake i WHERE i.cid=scma_partner_dispatch.cid AND i.oid=scma_partner_dispatch.oid) AS arrived
                    FROM scma_partner_dispatch ORDER BY changed DESC,oid DESC,cid LIMIT 50""")
    if now is None:now=int(time.time())
    for row in rows:
        row['mixed']=bool(row['mixed'])
        scm_direct.decorate(tx,row['cid'],row,row.pop('fingerprint'))
        _clock(tx,row['cid'],row,now)
        if row['state']=='accepted':row['state']='new'
    return rows
