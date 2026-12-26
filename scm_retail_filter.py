"""Read-only buy-now classification for full, server-fetched Sapo Web orders.

A positive result never establishes nonpayment. The caller checks payment,
gateway, age and identity independently, including after a cancellation.
"""
import re
import unicodedata

from scm_evidence import canonical_id, vnd
from scm_partner_orders import _delivery
from scm_qr_trial import PRODUCT, VARIANT

_OPEN = (None, 'unfulfilled', 'not_fulfilled')
_CHECKOUT_NOTE = re.compile(r'\bscm[at][a-f0-9]{24}\b',re.I)
_PRIVATE = re.compile(
    r'\bscma?[-_ ]+(?:win|auction|deposit|hold|wallet|top[-_ ]?up|dat-coc|thu-coc|qr-rieng)(?:\b|[-_])'
    r'|\bscm[at][a-f0-9]{24}\b|\bscm-[a-f0-9]{12}\b'
    r'|\bphiên\s+\d{1,2}/\d{1,2}/\d{2,4}\s+\d{1,2}:\d{2}'
    r'|\b(?:thanh toán phiên|đấu giá|nạp ví|đặt cọc|phí (?:giao hàng|ship) keep stack|dịch vụ giao hàng)\b'
)


def _private(value):
    if value is None:return False
    if type(value) is not str:return True
    text=unicodedata.normalize('NFKC',value).casefold()
    return bool(_PRIVATE.search(' '.join(text.split())))


def _reserved(tx,oid):
    # Include historical/voided receipts and sibling IDs. Never treat an
    # already packed, received or dispatched parcel as unpaid stock.
    return tx.one("""WITH target AS (SELECT ? AS id)
        SELECT 1 FROM target t WHERE
           EXISTS (SELECT 1 FROM scma_winpay WHERE oid=t.id OR (oid>=? AND oid<?))
        OR EXISTS (SELECT 1 FROM scma_win_group WHERE oid=t.id)
        OR EXISTS (SELECT 1 FROM scma_void_order WHERE oid=t.id)
        OR EXISTS (SELECT 1 FROM scma_win_receipt WHERE oid=t.id)
        OR EXISTS (SELECT 1 FROM scma_shipment WHERE oid=t.id)
        OR EXISTS (SELECT 1 FROM scma_intent WHERE oid=t.id)
        OR EXISTS (SELECT 1 FROM scma_qr_test WHERE oid=t.id)
        OR EXISTS (SELECT 1 FROM scma_partner_stack WHERE oid=t.id)
        OR EXISTS (SELECT 1 FROM scma_partner_dispatch d
                   LEFT JOIN scma_revenue r ON r.cid=d.cid AND r.oid=d.oid
                   WHERE d.oid=t.id AND (d.state<>'new' OR r.payment='paid'
                       OR r.binding IS NOT NULL OR r.received IS NOT NULL))
        OR EXISTS (SELECT 1 FROM scma_outbound WHERE oid=t.id)
        OR EXISTS (SELECT 1 FROM scma_sapo_ship_sync WHERE oid=t.id)
        OR EXISTS (SELECT 1 FROM scma_pack_item WHERE item=?)""",oid,oid+':',oid+';','o'+oid)


def _reserved_product(tx,pid,vid):
    # A winning item is physical too. Its title and SKU can change in Sapo.
    return pid==PRODUCT or vid==VARIANT or tx.one("""
        SELECT 1 FROM scma_winpay WHERE pid=? OR variant=?
        UNION ALL SELECT 1 FROM scma_shipment WHERE pid=? OR variant=?
        UNION ALL SELECT 1 FROM scma_lot WHERE variant=?
        UNION ALL SELECT 1 FROM scma_intent WHERE variant=? LIMIT 1""",pid,vid,pid,vid,vid,vid)


def _untouched(record):
    return (all(record.get(k) in (None,[]) for k in ('fulfillments','refunds','returns'))
            and all(record.get(k) in (None,0) and type(record.get(k)) in (int,type(None))
                    for k in ('fulfilled_quantity','refunded_quantity','returned_quantity')))


def is_retail(tx,order,*,allow_cancelled=False):
    """Return False on any protected or unclear line, including mixed carts.

    allow_cancelled is only for checking the same order after a cancel.
    Missing schema or database failures propagate to abort the operation.
    """
    if (type(order) is not dict or order.get('source_name')!='web' or order.get('currency')!='VND'
            or order.get('test') is not None and order['test'] is not False
            or not {'cancelled_on','closed_on','fulfillment_status'}<=order.keys()
            or order['fulfillment_status'] not in _OPEN or not _untouched(order)
            or _delivery(order) not in ('stack','ship')
            or vnd(order.get('total_price'))<=0):
        return False
    note=order.get('note')
    if note is not None and (type(note) is not str or _CHECKOUT_NOTE.search(note)):return False
    cancelled=allow_cancelled is True and bool(order['cancelled_on'])
    if not cancelled and (order['cancelled_on'] is not None or order['closed_on'] is not None):
        return False
    oid=canonical_id(order.get('id'))
    lines=order.get('line_items')
    if not oid or type(lines) is not list or not lines or _reserved(tx,oid):return False
    seen,variants=set(),set()
    for line in lines:
        if (type(line) is not dict or line.get('requires_shipping') is not True or line.get('gift_card')
                or line.get('fulfillment_status') not in _OPEN or not _untouched(line)
                or line.get('order_id') is not None and canonical_id(line['order_id'])!=oid
                or vnd(line.get('price'))<0):
            return False
        qty=line.get('quantity')
        available=line.get('fulfillable_quantity',qty)
        if (type(qty) is not int or qty<=0 or type(available) is not int
                or available!=qty and not (cancelled and available==0)):
            return False
        if 'id' in line:
            lid=canonical_id(line['id'])
            if not lid or lid in seen:return False
            seen.add(lid)
        pid,vid=canonical_id(line.get('product_id')),canonical_id(line.get('variant_id'))
        if not pid or not vid or vid in variants or _reserved_product(tx,pid,vid):return False
        variants.add(vid)
        if any(_private(line.get(k)) for k in ('sku','title','name','product_title','variant_title',
                                                'product_type','alias','handle','tags')):
            return False
        if not any((line.get(k) or '').strip() for k in ('sku','title','name','product_title')):
            return False
    return True
