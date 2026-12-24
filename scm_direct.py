"""A whole, single-warehouse parcel can bypass SCM intake. Never store addresses."""
import hashlib
import hmac
import json
import re
import secrets

from scm_evidence import canonical_id
from scm_identity import Stop, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_direct(
 cid TEXT NOT NULL, oid TEXT NOT NULL UNIQUE, fingerprint TEXT NOT NULL,
 carrier TEXT, tracking TEXT, shipped BIGINT, verified BIGINT, verified_by TEXT,
 accessed BIGINT, access_count INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(cid,oid), FOREIGN KEY(cid,oid) REFERENCES scma_partner_dispatch(cid,oid));
"""
# A restart only invalidates a label preview. There is no recoverable address in the database.
_PREVIEW_KEY=secrets.token_bytes(32)


def pin(tx,cid,row,fingerprint):
    """Called on first assignment only. A historical SCM job must never be redirected."""
    if row['mixed'] or row['delivery']!='ship':return
    oid=row['id']
    if tx.one('SELECT 1 FROM scma_partner_dispatch WHERE oid=? AND cid<>?',oid,cid):return
    if tx.one('SELECT 1 FROM scma_outbound WHERE oid=?',oid):return
    tx.do('INSERT INTO scma_direct(cid,oid,fingerprint) VALUES(?,?,?)',cid,oid,fingerprint)


def _marker(tx,oid):
    return tx.one("""SELECT x.*,
       (EXISTS(SELECT 1 FROM scma_partner_dispatch d WHERE d.oid=x.oid AND d.cid<>x.cid)
        OR EXISTS(SELECT 1 FROM scma_intake i WHERE i.oid=x.oid)
        OR EXISTS(SELECT 1 FROM scma_outbound b WHERE b.oid=x.oid)) AS conflict
       FROM scma_direct x WHERE x.oid=?""",oid)


def decorate(tx,cid,row,fingerprint):
    """The shared inbox carries routing and tracking only. Never attach a recipient."""
    x=_marker(tx,row['id'])
    row.update(route='scm',carrier=None,tracking=None,shipped=None,verified=None)
    if x:
        if (x['cid']!=cid or x['fingerprint']!=fingerprint or x['conflict']
                or row['mixed'] or row['delivery']!='ship'
                or bool(x['shipped'])!=(row['state']=='sent')):
            row['route']='review'
        else:
            row.update(route='direct',**{k:x[k] for k in ('carrier','tracking','shipped','verified')})
    if row['delivery']=='unknown' or row.get('payment') in ('review','cancelled'):
        row['route']='review'
    if row['route']=='review' and 'actionable' in row:row['actionable']=False
    return row


def _gate(tx,cid,oid,sending,carrier,tracking):
    from scm_partner import require_partner
    require_partner(tx,cid)
    x=_marker(tx,oid)
    require(x and x['cid']==cid,'forbidden',403)
    d=tx.one("""SELECT d.state,d.fingerprint,d.delivery,d.mixed,r.payment FROM scma_partner_dispatch d
                LEFT JOIN scma_revenue r ON r.cid=d.cid AND r.oid=d.oid WHERE d.cid=? AND d.oid=?""",cid,oid)
    require(d and not x['conflict'] and x['fingerprint']==d['fingerprint']
            and d['delivery']=='ship' and not d['mixed'],'changed')
    if sending and x['shipped'] and d['state']=='sent':
        require(x['carrier']==carrier and x['tracking']==tracking,'duplicate')
        return True
    require(d['state']=='packed' and not x['shipped'] and not x['verified']
            and (not sending or x['accessed']),'changed')
    require(d['payment']=='paid','review')
    return False


def _read(engine,oid):
    import scm_partner_orders as orders
    api=engine.provider
    try:
        with api.client() as c:
            # Use the authenticated single order, never a bulk address projection or a client payload.
            order=api.read(c,'orders/'+oid+'.json')['order']
            require(type(order) is dict and canonical_id(order.get('id'))==oid
                    and orders.REQUIRED.issubset(order))
            if orders._needs_time(order):
                order['_receipt_at']=orders._qr_time(api,c,oid,order)
            return order
    except Exception:
        raise Stop('orders_unavailable',503) from None


def _text(value):
    if value is None:return ''
    require(type(value) is str and not re.search(r'[<>\x00-\x1f\x7f]',value),'ship_address')
    return ' '.join(value.split())


def _recipient(order):
    a=order.get('shipping_address')
    require(type(a) is dict,'ship_address')
    name=_text(a.get('name') or a.get('full_name')) or ' '.join(
        _text(a.get(k)) for k in ('last_name','first_name')).strip()
    phone=re.sub(r'[. ()-]','',_text(a.get('phone')))
    phone=re.sub(r'^\+?84','0',phone)
    require(re.fullmatch(r'0(?:[35789][0-9]{8}|2[0-9]{9})',phone),'ship_phone')
    parts=[_text(a.get('address1'))]
    for k in ('address2','ward','district','city','province'):
        part=_text(a.get(k) or a.get(k+'_name'))
        if part and part.casefold() not in {v.casefold() for v in parts}:parts.append(part)
    address=', '.join(parts)
    require(name and len(name)<=150 and parts[0] and 5<=len(address)<=600,'ship_address')
    return dict(name=name,phone=phone,address=address)


def _preview(tx,cid,oid,order,now):
    import scm_intake
    import scm_partner_orders as orders
    row,revenue=scm_intake._validate(tx,cid,oid,order,now)
    require(row['actionable'] and row['state']=='packed' and row['delivery']=='ship'
            and not row['mixed'] and not order.get('fulfillments'),'review')
    lines=order['line_items']
    variants={canonical_id(l.get('variant_id')) for l in lines}
    require(None not in variants and len(variants)==len(lines)
            and all(l.get('requires_shipping',True) is True and not l.get('gift_card')
                    and not l.get('fulfilled_quantity') for l in lines),'review')
    # A conflicting local assignment must never yield a customer address, even before
    # the other warehouse has opened its inbox.
    for seller in tx.rows('SELECT cid FROM scma_partner WHERE cid<>?',cid):
        require(variants.isdisjoint(orders._owned(tx,seller['cid'],owner=True)),'review')
    result=_recipient(order)
    customer=order.get('customer')
    buyer=customer.get('id') if type(customer) is dict else None
    identities=sorted((canonical_id(l['variant_id']),l.get('id'),l.get('product_id'),l.get('sku')) for l in lines)
    proof=[cid,oid,revenue,order.get('customer_id'),buyer,identities,order['shipping_lines'],result]
    result['binding']=hmac.new(_PREVIEW_KEY,json.dumps(proof,sort_keys=True).encode(),hashlib.sha256).hexdigest()
    return result


def handle(engine,cid,data):
    """Obtain a label after packing, then recheck the exact order before recording shipment."""
    db=engine.db
    op=data.get('op')
    oid=canonical_id(data.get('id'))
    sending=op=='sendDirect'
    require(oid and op in ('directAddress','sendDirect'),'invalid')
    require(data.get('confirm')==op,'confirm')
    fields={'op','id','proof','confirm'}
    carrier=tracking=None
    if sending:
        fields.update(('binding','carrier','tracking'))
        carrier,tracking=data.get('carrier'),data.get('tracking')
        require(type(carrier) is str and 2<=len(carrier.strip())<=60 and
                not re.search(r'[<>\x00-\x1f\x7f]',carrier) and type(tracking) is str
                and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._/-]{2,63}',tracking),'ship_tracking')
        carrier=carrier.strip()
        require(type(data.get('binding')) is str and re.fullmatch('[0-9a-f]{64}',data['binding']),'changed')
    require(set(data)<=fields,'invalid')
    answer=dict(saved=True,id=oid,state='sent')
    with db.tx() as tx:
        if _gate(tx,cid,oid,sending,carrier,tracking):return answer
    order=_read(engine,oid)
    with db.tx() as tx:
        if _gate(tx,cid,oid,sending,carrier,tracking):return answer
        now=db.now()
        preview=_preview(tx,cid,oid,order,now)
        if not sending:
            tx.do('UPDATE scma_direct SET accessed=?,access_count=access_count+1 WHERE cid=? AND oid=?',
                  now,cid,oid)
            return preview
        require(hmac.compare_digest(data['binding'],preview['binding']),'changed')
        require(tx.do("""UPDATE scma_direct SET carrier=?,tracking=?,shipped=?
               WHERE cid=? AND oid=? AND shipped IS NULL""",carrier,tracking,now,cid,oid).rowcount==1,'changed')
        require(tx.do("""UPDATE scma_partner_dispatch SET state='sent',waiting=0,checked=?,changed=?
               WHERE cid=? AND oid=? AND state='packed'""",now,now,cid,oid).rowcount==1,'changed')
        return answer
