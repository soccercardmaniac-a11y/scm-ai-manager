"""Per-warehouse receivables in VND. Sapo is read-only, transfers are made outside SCM."""
import hashlib
import json
import re

from scm_evidence import canonical_id, instant, vnd
from scm_identity import Stop, require
import scm_partner_orders as orders

SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_commission(
 cid TEXT NOT NULL REFERENCES scma_partner(cid), version INTEGER NOT NULL,
 rate INTEGER NOT NULL CHECK(rate BETWEEN 0 AND 10000), manager TEXT NOT NULL,
 at BIGINT NOT NULL, applied INTEGER NOT NULL, PRIMARY KEY(cid,version));
CREATE TABLE IF NOT EXISTS scma_revenue(
 cid TEXT NOT NULL, oid TEXT NOT NULL, created BIGINT NOT NULL, checked BIGINT NOT NULL,
 payment TEXT NOT NULL CHECK(payment IN ('paid','pending','review','cancelled')),
 gross BIGINT, version INTEGER, commission BIGINT, binding TEXT, received BIGINT,
 PRIMARY KEY(cid,oid), FOREIGN KEY(cid,oid) REFERENCES scma_partner_dispatch(cid,oid),
 FOREIGN KEY(cid,version) REFERENCES scma_commission(cid,version),
 CHECK(commission IS NULL OR (commission>=0 AND commission<=gross)),
 CHECK((version IS NULL)=(commission IS NULL)));
CREATE INDEX IF NOT EXISTS scma_revenue_time ON scma_revenue(cid,created,oid);
CREATE TABLE IF NOT EXISTS scma_partner_payout(
 cid TEXT NOT NULL, oid TEXT NOT NULL, manager TEXT NOT NULL, amount BIGINT NOT NULL CHECK(amount>0),
 reference TEXT NOT NULL UNIQUE, at BIGINT NOT NULL, PRIMARY KEY(cid,oid),
 FOREIGN KEY(cid,oid) REFERENCES scma_revenue(cid,oid))
"""

PAGE = 30

# One definition of eligibility for dashboard, statement and the transactional final check.
_STATEMENT = """
 SELECT d.cid,d.oid AS id,d.number,COALESCE(r.created,d.changed) AS created,r.gross,c.rate,r.commission,
        (r.gross-r.commission) AS net,d.state AS stage,p.reference,p.at AS paid_at,
        p.amount AS transferred,r.checked,r.received,i.at AS intakeAt,
        CASE WHEN x.oid IS NULL THEN 'scm' ELSE 'direct' END AS route,
        x.carrier,x.tracking,x.shipped,x.verified,
        CASE WHEN r.oid IS NULL THEN 'review'
             WHEN r.payment<>'paid' THEN r.payment
             WHEN x.oid IS NOT NULL AND (x.fingerprint<>d.fingerprint OR d.mixed<>0
                  OR d.delivery<>'ship' OR i.oid IS NOT NULL
                  OR EXISTS(SELECT 1 FROM scma_outbound b WHERE b.oid=d.oid)
                  OR EXISTS(SELECT 1 FROM scma_partner_dispatch y WHERE y.oid=d.oid AND y.cid<>d.cid))
                THEN 'review'
             WHEN x.oid IS NULL AND EXISTS(SELECT 1 FROM scma_direct y WHERE y.oid=d.oid)
                THEN 'review'
             WHEN r.version IS NULL THEN 'unset'
             WHEN p.amount IS NOT NULL THEN 'paid'
             WHEN x.oid IS NOT NULL AND (x.verified IS NULL OR x.verified_by IS NULL
                  OR x.verified_by=d.cid OR x.shipped IS NULL OR x.verified<x.shipped
                  OR x.tracking IS NULL OR x.carrier IS NULL) THEN 'waiting'
             WHEN x.oid IS NULL AND i.oid IS NULL THEN 'waiting'
             WHEN NOT ((d.state='sent' AND d.delivery='ship')
                    OR (d.state='kept' AND d.delivery='stack')) THEN 'waiting'
             WHEN r.gross=r.commission THEN 'paid'
             ELSE 'due' END AS state
 FROM scma_partner_dispatch d LEFT JOIN scma_revenue r ON d.cid=r.cid AND d.oid=r.oid
 LEFT JOIN scma_direct x ON x.cid=d.cid AND x.oid=d.oid
 LEFT JOIN scma_intake i ON i.cid=d.cid AND i.oid=d.oid AND i.fingerprint=d.fingerprint
 LEFT JOIN scma_commission c ON c.cid=r.cid AND c.version=r.version
 LEFT JOIN scma_partner_payout p ON p.cid=r.cid AND p.oid=r.oid
 WHERE d.cid=?
"""


def _rate(tx,cid,at=None):
    clause,args=('',()) if at is None else (' AND at<=?',(at,))
    return tx.one('SELECT rate,version FROM scma_commission WHERE cid=?'+clause+
                  ' ORDER BY version DESC LIMIT 1',cid,*args) or dict(rate=None,version=0)


def _fee(gross,rate):
    # Round once, half up to a whole VND, after summing the seller's discounted lines.
    return (gross*rate+5000)//10000


def _discount(line):
    discount=vnd(line.get('total_discount',0))
    allocations=line.get('discount_allocations')
    if allocations is None:return discount
    if type(allocations) is not list:return -1
    amounts=[vnd(a.get('amount')) if type(a) is dict else -1 for a in allocations]
    if any(a<0 for a in amounts):return -1
    if 'total_discount' in line and discount!=sum(amounts):return -1
    return sum(amounts)


def _amount(tx,cid,order,row,fingerprint,own,*,summary=False):
    """Prove the seller's share and the overall paid total. Never prorate an ambiguous coupon."""
    total=vnd(order.get('total_price'))
    discount=vnd(order.get('total_discounts',0))
    shipping=order.get('shipping_lines')
    if (total<=0 or discount<0 or row['delivery']=='unknown' or type(shipping) is not list
            or len(shipping)!=1 or type(shipping[0]) is not dict):return
    ship=vnd(shipping[0].get('price'))
    if ship<0:return
    target=None
    if len(order['line_items'])>1 and (label:=orders.offers.marker(order)):
        # Match the whole signed receipt first. When reduced line data omit
        # the cut, only the one authenticated variant bears it. The other
        # seller's retail lines retain their full gross.
        if not orders.offers.release_ok(tx,order,summary=summary):return
        deal=tx.one("""SELECT variant FROM scma_buy_offer
                       WHERE tag=? AND oid=? AND state='paid' AND issue='ready' AND rule IS NOT NULL""",
                    label,canonical_id(order.get('id')))
        if not deal:return
        target=deal['variant']
    subtotal=allocated=own_discount=0
    binding=[]
    for line in order['line_items']:
        if type(line) is not dict:return
        price,qty=vnd(line.get('price')),line.get('quantity')
        cut=orders.offers.mixed_discount(line) if target else _discount(line)
        if price<0 or type(qty) is not int or qty<1 or not 0<=cut<=price*qty:return
        variant=canonical_id(line.get('variant_id'))
        if target and variant==target:cut=discount
        subtotal+=price*qty
        allocated+=cut
        if cut:
            if own is None:own=orders._owned(tx,cid,owner=True)
            if variant in own and row['created']>=own[variant]['created']:own_discount+=cut
        binding.append((variant or '',price,qty,cut))
    if allocated==0 and discount>0 and len(binding)==1:
        # Only a fully reconciled single-variant offer can prove allocation
        # when Sapo omits total_discount on a line.
        import scm_offer_receipts as bids
        if bids.marker(order) and bids.release_ok(tx,order):
            variant,price,qty,_=binding[0]
            if own is None:own=orders._owned(tx,cid,owner=True)
            if variant in own and row['created']>=own[variant]['created']:
                allocated=own_discount=discount
                binding[0]=(variant,price,qty,discount)
    if allocated!=discount or subtotal-allocated+ship!=total:return
    gross=sum(line['price']*line['quantity'] for line in row['lines'])-own_discount
    if not 0<=gross<=total-ship:return
    proof=[fingerprint,row['created'],sorted(binding),total,ship,gross]
    return gross,hashlib.sha256(json.dumps(proof).encode()).hexdigest()


def record(tx,cid,order,projection,now,*,items=None):
    """Called in the dispatch transaction. Freeze the first confirmed amount and rate."""
    row,fingerprint,_=projection
    oid=row['id']
    dispatch=orders._previous(tx,cid,oid)
    if not dispatch:return
    sale=tx.one('SELECT * FROM scma_revenue WHERE cid=? AND oid=?',cid,oid)
    confirmed=sale and sale['binding']
    status=row['payment']
    matched=dispatch['fingerprint']==fingerprint
    if not matched:status='review'
    if status=='paid':
        received=int(instant(order.get('paid_on') or order.get('_receipt_at')))
        amount=_amount(tx,cid,order,row,fingerprint,items)
        if not amount or not row['created']<=received<=now:
            status='review'
        elif confirmed:
            if amount!=(sale['gross'],sale['binding']) or received!=sale['received']:
                status='review'
        else:
            gross,binding=amount
            history=_rate(tx,cid,received)
            rate=history['rate']
            tx.do("""INSERT INTO scma_revenue
                     (cid,oid,created,checked,payment,gross,version,commission,binding,received)
                     VALUES(?,?,?,?,'paid',?,?,?,?,?) ON CONFLICT(cid,oid) DO UPDATE SET
                     checked=excluded.checked,payment=excluded.payment,gross=excluded.gross,
                     version=excluded.version,commission=excluded.commission,
                     binding=excluded.binding,received=excluded.received""",
                  cid,oid,row['created'],now,gross,history['version'] or None,
                  None if rate is None else _fee(gross,rate),binding,received)
            return
    elif confirmed:
        # Batch scans omit the transaction lookup. Missing a previously verified QR
        # timestamp alone is not a refund. A full read always runs before a payout.
        if (matched and orders._needs_time(order) and '_receipt_at' not in order
                and _amount(tx,cid,order,row,fingerprint,items,summary=True)==(sale['gross'],sale['binding'])):
            return
        status='review'
    tx.do("""INSERT INTO scma_revenue(cid,oid,created,checked,payment)
             VALUES(?,?,?,?,?) ON CONFLICT(cid,oid) DO UPDATE SET
             checked=excluded.checked,payment=excluded.payment""",cid,oid,row['created'],now,status)


def summary(tx,cid):
    """The paid column preserves actual cash history even after a refund flags an order."""
    sums=tx.one("""SELECT
         SUM(CASE WHEN state IN ('due','waiting','paid','unset') THEN gross END) AS gross,
         SUM(CASE WHEN state IN ('due','waiting','paid') THEN commission END) AS commission,
         SUM(CASE WHEN state IN ('due','waiting','paid') THEN net END) AS net,
         SUM(CASE WHEN state='due' THEN net END) AS due,
         SUM(CASE WHEN state='waiting' THEN net END) AS waiting,
         SUM(transferred) AS paid,
         SUM(CASE WHEN state='review' THEN 1 END) AS review,
         SUM(CASE WHEN state='unset' THEN 1 END) AS unset,
         SUM(CASE WHEN state='review' THEN gross END) AS review_gross,
         SUM(CASE WHEN state='unset' THEN gross END) AS unset_gross,
         SUM(CASE WHEN state IN ('due','waiting','paid','unset') THEN 1 END) AS count
         FROM ("""+_STATEMENT+") AS entries",cid)
    totals={key:int(value or 0) for key,value in sums.items()}
    totals.update(outstanding=totals['waiting']+totals['due'],
                  reviewGross=totals.pop('review_gross'),unsetGross=totals.pop('unset_gross'))
    return dict(_rate(tx,cid),totals=totals)


def _statement(tx,cid,name,page,*,owner=False):
    require(type(page) is int and 1<=page<=100000,'invalid')
    rows=tx.rows(_STATEMENT+' ORDER BY created DESC,d.oid DESC LIMIT ? OFFSET ?',
                 cid,PAGE+1,(page-1)*PAGE)
    for row in rows:
        row['paidAt']=row.pop('paid_at')
        del row['cid']
        if not owner:
            # Keep the custody marker for SCM's settlement checks only. Both
            # forms of central handover look identical to the warehouse.
            row['stage']=orders.partner_state(row['stage'])
    return dict(summary(tx,cid),name=name,rows=rows[:PAGE],page=page,more=len(rows)>PAGE)


def _configure(tx,manager,cid,data,now):
    rate,version,apply=data.get('rate'),data.get('version'),data.get('applyUnset',False)
    require(type(rate) is int and 0<=rate<=10000 and type(version) is int and type(apply) is bool)
    current=_rate(tx,cid)
    require(version==current['version'],'changed')
    unset=tx.rows("""SELECT oid,gross FROM scma_revenue WHERE cid=? AND payment='paid'
                     AND version IS NULL AND binding IS NOT NULL""",cid)
    require(version or not unset or apply,'unset_confirm')
    # Consent is scoped to known, confirmed and still unpriced sales, never
    # to later-discovered orders that predate the first commission agreement.
    selected=unset if apply else []
    if not selected and rate==current['rate']:return dict(saved=True)
    tx.do('INSERT INTO scma_commission(cid,version,rate,manager,at,applied) VALUES(?,?,?,?,?,?)',
          cid,version+1,rate,manager,now,len(selected))
    for sale in selected:
        tx.do("""UPDATE scma_revenue SET version=?,commission=?
                 WHERE cid=? AND oid=? AND version IS NULL""",
              version+1,_fee(sale['gross'],rate),cid,sale['oid'])
    return dict(saved=True)


def _check(tx,cid,owner):
    if not owner:
        from scm_partner import require_partner
        return require_partner(tx,cid)
    row=tx.one('SELECT name,active FROM scma_partner WHERE cid=?',cid)
    require(row,'forbidden',403)
    return row


def _payout(tx,cid,oid,data):
    row=tx.one(_STATEMENT+' AND r.oid=?',cid,oid)
    require(row and row['state'] in ('due','paid'),'changed')
    require(all(type(data.get(key)) is int and data[key]==row[field]
                for key,field in [('amount','net'),('rate','rate'),('commission','commission')])
            and row['net']>0,'changed')
    reference=data.get('reference')
    require(type(reference) is str and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9 ._/-]{2,79}',reference.strip()))
    reference=' '.join(reference.upper().split())
    require(len(reference)>=3)
    if row['state']=='paid':
        require(row['reference']==reference and row['transferred']==row['net'],'duplicate')
        return None
    require(not tx.one('SELECT 1 FROM scma_partner_payout WHERE reference=?',reference),'duplicate')
    return reference


def handle(engine,cid,owner,data):
    """Caller has verified the customer ID and manager role. No network inside a write lock."""
    op=data.get('op')
    require(op in ('finance','setCommission','recordPayout','reconcile'))
    target=canonical_id(data.get('id',None if owner else cid))
    require(target and (owner or cid==target),'forbidden',403)
    if op in ('setCommission','recordPayout'):
        require(owner,'forbidden',403)
        require(data.get('confirm')==op)
    db=engine.db
    with db.tx() as tx:
        partner=_check(tx,target,owner)
        if op=='finance':return _statement(tx,target,partner['name'],data.get('page',1),owner=owner)
        if op=='setCommission':return _configure(tx,cid,target,data,db.now())
        oid=canonical_id(data.get('orderId'))
        require(oid and orders._previous(tx,target,oid),'forbidden',403)
        if op=='recordPayout' and not _payout(tx,target,oid,data):return dict(saved=True)
    try:
        with engine.provider.client() as client:
            order=orders._single(engine.provider,client,oid,buyer_id=True)
    except Exception:
        raise Stop('orders_unavailable',503) from None
    changed=False
    import scm_partner_stack
    with db.tx() as tx:
        _check(tx,target,owner)
        # A concurrent refund/revocation can be observed while this request
        # waits for Sapo. Never let a delayed response reinstate a stale payout.
        if op=='recordPayout' and not _payout(tx,target,oid,data):return dict(saved=True)
        items=orders._owned(tx,target,owner=owner)
        now=db.now()
        projection=orders._project(order,items,now)
        if projection and projection[0]['payment']=='paid' and not orders.offers.release_ok(tx,order):
            projection[0]['payment']='review'
        scm_partner_stack.record(tx,target,order,projection,now)
        if projection:
            record(tx,target,order,projection,now,items=items)
        else:
            tx.do("UPDATE scma_revenue SET payment='review',checked=? WHERE cid=? AND oid=?",now,target,oid)
        if op=='recordPayout':
            import scm_winpay
            require(scm_winpay.paid_group_ok(tx,oid,order) and orders.offers.release_ok(tx,order),'changed')
            row=tx.one(_STATEMENT+' AND r.oid=?',target,oid)
            if row['state'] not in ('due','paid'):
                changed=True
            else:
                reference=_payout(tx,target,oid,data)
                if reference:
                    tx.do("""INSERT INTO scma_partner_payout(cid,oid,manager,amount,reference,at)
                             VALUES(?,?,?,?,?,?)""",target,oid,cid,row['net'],reference,now)
    # Keep the evidence of a change even though the action was rejected.
    require(not changed,'changed')
    return dict(saved=True)
