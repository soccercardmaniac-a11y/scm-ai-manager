"""SCM intake and direct-delivery verification. Direct parcels never enter SCM custody."""
import hashlib
import json

from scm_evidence import canonical_id
from scm_identity import require, Stop

SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_intake(
 cid TEXT NOT NULL, oid TEXT NOT NULL, fingerprint TEXT NOT NULL,
 actor TEXT NOT NULL, at BIGINT NOT NULL, PRIMARY KEY(cid,oid),
 FOREIGN KEY(cid,oid) REFERENCES scma_partner_dispatch(cid,oid));
CREATE TABLE IF NOT EXISTS scma_outbound(
 oid TEXT PRIMARY KEY, actor TEXT NOT NULL, at BIGINT NOT NULL, tracking TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS scma_dispatch_order ON scma_partner_dispatch(oid);
"""

OPS = ('intake','inspectIntake','receiveStock','recordDispatch','verifyDirect')


def received(tx,seller,oid):
    if seller=='scm':return True
    return bool(tx.one("""SELECT 1 FROM scma_intake i JOIN scma_partner_dispatch d
       ON i.cid=d.cid AND i.oid=d.oid AND i.fingerprint=d.fingerprint
       WHERE i.cid=? AND i.oid=? AND d.state IN ('sent','kept')
         AND NOT EXISTS(SELECT 1 FROM scma_direct WHERE oid=i.oid)""",seller,oid))


def _insert(tx,seller,oid,actor,now):
    record=tx.one("""SELECT fingerprint FROM scma_partner_dispatch d WHERE cid=? AND oid=?
         AND NOT EXISTS(SELECT 1 FROM scma_direct WHERE oid=d.oid)
         AND ((delivery='ship' AND state='sent') OR (delivery='stack' AND state='kept'))""",seller,oid)
    require(record and seller!=actor,'changed')
    tx.do("""INSERT INTO scma_intake VALUES(?,?,?,?,?) ON CONFLICT(cid,oid) DO NOTHING""",
          seller,oid,record['fingerprint'],actor,now)
    require(received(tx,seller,oid),'changed')


def delivery_status(tx,oid):
    direct=tx.one("""SELECT x.shipped,x.tracking,x.carrier,d.state FROM scma_direct x
        LEFT JOIN scma_partner_dispatch d ON x.oid=d.oid AND d.cid=x.cid AND d.fingerprint=x.fingerprint
        AND d.delivery='ship' AND d.mixed=0 WHERE x.oid=?""",oid)
    if direct:
        return ('sent' if direct['state']=='sent' and direct['shipped'] and direct['tracking']
                and direct['carrier'] else 'preparing')
    if tx.one('SELECT 1 FROM scma_outbound WHERE oid=?',oid):return 'sent'
    rows=tx.rows("""SELECT d.cid,r.payment FROM scma_partner_dispatch d LEFT JOIN scma_revenue r
            ON d.cid=r.cid AND d.oid=r.oid WHERE d.oid=? AND d.delivery='ship'""",oid)
    if not rows:return None
    return 'ready' if all(r['payment']=='paid' and received(tx,r['cid'],oid) for r in rows) else 'preparing'


def queue(tx,now,page=1,view='all'):
    """Only managers see this paginated work list. Timers never initiate payments."""
    from scm_partner_orders import DIRECT_SECONDS,HUB_SECONDS
    require(type(page) is int and 1<=page<=100000)
    require(view in ('all','transfer','receive','send','review','received','direct','verify'))
    # Each seller contribution is separately counted at intake. Outbound is once per order.
    sql="""WITH stages AS (
      SELECT d.cid,d.oid,d.number,d.state,d.delivery,d.changed,p.name,r.payment,
             COALESCE(r.received,r.created,d.changed) AS since,r.received AS paidAt,i.at AS arrived,
             COALESCE(x.shipped,b.at) AS shipped,x.carrier,x.tracking,x.verified,
             CASE WHEN x.oid IS NULL THEN 'scm' ELSE 'direct' END AS route,
             CASE WHEN r.payment IS NULL OR r.payment='review' OR d.delivery='unknown'
                       OR r.received IS NULL OR r.received<=0 THEN 'review'
                  WHEN x.oid IS NOT NULL THEN CASE
                    WHEN x.cid<>d.cid OR d.mixed<>0 OR d.delivery<>'ship' OR x.fingerprint<>d.fingerprint
                      OR i.oid IS NOT NULL OR b.oid IS NOT NULL
                      OR EXISTS(SELECT 1 FROM scma_partner_dispatch d2 WHERE d2.oid=d.oid AND d2.cid<>d.cid)
                      THEN 'review'
                    WHEN x.shipped IS NULL AND x.verified IS NULL AND d.state IN ('new','accepted','packed')
                      THEN 'direct'
                    WHEN x.shipped IS NULL OR d.state<>'sent' OR x.tracking IS NULL OR x.carrier IS NULL
                      THEN 'review'
                    WHEN x.verified IS NULL THEN 'verify'
                    ELSE 'received' END
                  WHEN i.oid IS NULL AND d.state IN ('sent','kept') THEN 'receive'
                  WHEN i.oid IS NULL THEN 'transfer'
                  WHEN d.delivery='ship' AND b.oid IS NULL AND NOT EXISTS (
                    SELECT 1 FROM scma_partner_dispatch x
                    LEFT JOIN scma_intake y ON x.oid=y.oid AND x.cid=y.cid AND x.fingerprint=y.fingerprint
                    LEFT JOIN scma_revenue z ON z.oid=x.oid AND z.cid=x.cid
                    WHERE x.oid=d.oid AND (y.oid IS NULL OR COALESCE(z.payment,'')<>'paid'))
                    AND d.cid=(SELECT MIN(a.cid) FROM scma_partner_dispatch a WHERE a.oid=d.oid)
                    THEN 'send'
                  ELSE 'received' END AS task
        FROM scma_partner_dispatch d JOIN scma_partner p ON p.cid=d.cid
        LEFT JOIN scma_revenue r ON d.cid=r.cid AND d.oid=r.oid
        LEFT JOIN scma_intake i ON i.cid=d.cid AND i.oid=d.oid AND i.fingerprint=d.fingerprint
        LEFT JOIN scma_outbound b ON b.oid=d.oid
        LEFT JOIN scma_direct x ON x.oid=d.oid
        WHERE COALESCE(r.payment,'review') IN ('review','paid')),
        deadlines AS (
          SELECT *,CASE WHEN task='direct' THEN paidAt+?
                        WHEN task='transfer' THEN paidAt+? END AS dueAt
          FROM stages
        ), tasks AS (
          SELECT *,CASE WHEN dueAt<=? THEN 1 ELSE 0 END AS overdue FROM deadlines
        )
        """
    # Only the partner's outstanding handoff is timed. A parcel waiting for
    # inspection at SCM or for delivery verification is already with the carrier.
    params=(DIRECT_SECONDS,HUB_SECONDS,now)
    sums=tx.rows(sql+"""SELECT task,COUNT(*) AS n,
             SUM(overdue) AS overdueCount FROM tasks GROUP BY task""",*params)
    counts={r['task']:r['n'] for r in sums}
    where="task<>'received'" if view=='all' else "task=?"
    rows=tx.rows(sql+'SELECT * FROM tasks WHERE '+where+
       """ ORDER BY overdue DESC,CASE WHEN overdue=1 THEN dueAt END,
           CASE task WHEN 'send' THEN 0 WHEN 'receive' THEN 1 WHEN 'review' THEN 2
                WHEN 'verify' THEN 3 ELSE 4 END,
           CASE WHEN task='received' THEN -COALESCE(verified,arrived) ELSE COALESCE(dueAt,since) END,oid,cid LIMIT 31 OFFSET ?""",
       *params,*([] if view=='all' else [view]),(page-1)*30)
    for row in rows:row['overdue']=bool(row['overdue'])
    shipments=tx.one("""SELECT COUNT(*) AS n,MIN(started) AS oldest FROM scma_shipment
                         WHERE state IN ('paid','accepted')""")
    pickups=tx.one("""SELECT COUNT(*) AS n FROM scma_partner_stack
                       WHERE state='requested' AND valid=1""")['n']
    return dict(rows=rows[:30],counts=counts,view=view,page=page,more=len(rows)>30,now=now,
                ships=shipments['n'],pickups=pickups,overdue=sum(r['overdueCount'] for r in sums))


def _read(engine,oid):
    import scm_partner_orders as orders
    try:
        with engine.provider.client() as client:
            return orders._single(engine.provider,client,oid,buyer_id=True)
    except Exception:
        raise Stop('orders_unavailable',503) from None


def _validate(tx,seller,oid,order,now):
    import scm_partner_orders as orders
    import scm_winpay
    items=orders._owned(tx,seller,owner=True)
    projection=orders._project(order,items,now)
    old=orders._previous(tx,seller,oid)
    require(projection and old and projection[0]['id']==oid and
            old['fingerprint']==projection[1] and projection[0]['payment']=='paid' and
            projection[0]['delivery'] in ('ship','stack'),'review')
    require(scm_winpay.paid_group_ok(tx,oid,order) and orders.offers.release_ok(tx,order),'review')
    # A recheck that started before a refund must not reopen a blocked task.
    current=tx.one('SELECT payment FROM scma_revenue WHERE cid=? AND oid=?',seller,oid)
    require(current and current['payment']=='paid','review')
    row=orders._record(tx,seller,projection,now,order)
    revenue=tx.one("SELECT payment,binding FROM scma_revenue WHERE cid=? AND oid=?",seller,oid)
    require(revenue and revenue['payment']=='paid' and revenue['binding'],'review')
    return row,revenue['binding']


def _outbound(tx,oid,order,now):
    """Resolve the complete seller set from current Sapo lines, not just the visible task."""
    import scm_partner_orders as orders
    require(not tx.one('SELECT 1 FROM scma_direct WHERE oid=?',oid),'changed')
    rows=tx.rows('SELECT cid FROM scma_partner_dispatch WHERE oid=?',oid)
    sellers={r['cid'] for r in rows}
    require(sellers and delivery_status(tx,oid)=='ready','ship_waiting')
    variants={canonical_id(l.get('variant_id')) for l in order['line_items'] if type(l) is dict}
    require(None not in variants and len(variants)==len(order['line_items']),'review')
    seen=set()
    for r in tx.rows('SELECT cid FROM scma_partner'):
        seller=r['cid']
        owned=orders._owned(tx,seller,owner=True)
        matching=variants.intersection(owned)
        if not matching:continue
        require(seller in sellers and not seen.intersection(matching),'ship_waiting')
        row,_=_validate(tx,seller,oid,order,now)
        require(row['delivery']=='ship' and len(row['lines'])==len(matching),'review')
        seen.update(matching)
        sellers.remove(seller)
    require(not sellers and delivery_status(tx,oid)=='ready','ship_waiting')
    require(all(canonical_id(l.get('variant_id')) in seen or not str(l.get('sku','')).startswith(
        ('SCM-SP-','SCM-SI-')) for l in order['line_items']),'review')
    return [dict(name=orders._text(l.get('name') or l.get('title') or l.get('sku')),
                 variant=orders._text(l.get('variant_title')),quantity=l['quantity']) for l in order['line_items']]


def _direct(tx,seller,oid,row,binding):
    """Bind the manager's confirmation to the exact shipment shown in the preview."""
    direct=tx.one("""SELECT x.cid,x.carrier,x.tracking,x.shipped,x.verified,d.fingerprint
        FROM scma_direct x LEFT JOIN scma_partner_dispatch d
          ON d.oid=x.oid AND d.cid=x.cid AND d.fingerprint=x.fingerprint
        WHERE x.oid=?""",oid)
    if not direct:return None,binding
    require(direct['cid']==seller and direct['fingerprint'] and not row['mixed'] and row['delivery']=='ship'
            and not tx.one('SELECT 1 FROM scma_partner_dispatch WHERE oid=? AND cid<>?',oid,seller)
            and not tx.one('SELECT 1 FROM scma_intake WHERE oid=?',oid)
            and not tx.one('SELECT 1 FROM scma_outbound WHERE oid=?',oid),'review')
    proof=['direct',seller,oid,binding,direct['carrier'],direct['tracking'],direct['shipped']]
    return direct,hashlib.sha256(json.dumps(proof).encode()).hexdigest()


def handle(engine,cid,owner,data):
    """Read Sapo before preview and again before accepting the explicit physical check."""
    require(owner,'forbidden',403)
    op=data['op']
    db=engine.db
    with db.tx() as tx:
        if op=='intake':return queue(tx,db.now(),data.get('page',1),data.get('view','all'))
        oid,seller=canonical_id(data.get('orderId')),canonical_id(data.get('id'))
        require(oid and seller and tx.one('SELECT 1 FROM scma_partner_dispatch WHERE cid=? AND oid=?',seller,oid),'invalid')
        if op!='inspectIntake':
            require(data.get('confirm')==op and data.get('checked') is True,'confirm')
    order=_read(engine,oid)
    with db.tx() as tx:
        now=db.now()
        row,binding=_validate(tx,seller,oid,order,now)
        direct,binding=_direct(tx,seller,oid,row,binding)
        if op=='inspectIntake':
            stage=delivery_status(tx,oid)
            result=dict(number=row['number'],lines=row['lines'],binding=binding,stage=stage,
                        arrived=received(tx,seller,oid),route='direct' if direct else 'scm',
                        **{key:(direct or {}).get(key) for key in ('carrier','tracking','shipped','verified')})
            if stage=='ready':
                result['allLines']=_outbound(tx,oid,order,now)
            return result
        require(data.get('binding')==binding,'changed')
        if op=='verifyDirect':
            require(direct and row['state']=='sent' and direct['shipped'] and direct['shipped']<=now
                    and direct['carrier'] and direct['tracking'] and cid!=seller,'changed')
            if not direct['verified']:
                require(tx.do("""UPDATE scma_direct SET verified=?,verified_by=?
                    WHERE cid=? AND oid=? AND fingerprint=? AND verified IS NULL""",
                    now,cid,seller,oid,direct['fingerprint']).rowcount==1,'changed')
            return dict(saved=True)
        require(not direct,'changed')
        if op=='receiveStock':
            require(row['state'] in ('kept','sent'),'changed')
            _insert(tx,seller,oid,cid,now)
            return dict(saved=True)
        require(op=='recordDispatch' and row['delivery']=='ship','invalid')
        import re
        tracking=data.get('tracking')
        require(type(tracking) is str and re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9._/-]{2,63}',tracking),'ship_tracking')
        prior=tx.one('SELECT tracking FROM scma_outbound WHERE oid=?',oid)
        if prior:
            require(prior['tracking']==tracking,'duplicate')
            return dict(saved=True)
        from scm_shipping import locked
        require(not locked(tx,'o'+oid,now),'ship_busy')
        _outbound(tx,oid,order,now)
        tx.do('INSERT INTO scma_outbound VALUES(?,?,?,?)',oid,cid,now,tracking)
        return dict(saved=True)
