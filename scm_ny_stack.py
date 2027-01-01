"""Custody of pre-reserved New Year gifts, independent of paid Sapo receipts."""
import hashlib
import json
import re

from scm_evidence import canonical_id
from scm_identity import require, Stop

# Stack projects a line as name, variant and quantity. Bind the exact SKU to
# the receipt as well. The packs reserved by the shop are not retail sales.
PRODUCTS = {
    # Campaign-only identifier. Do not bind this prize to a retail season or a Sapo sale.
    'box': ('SCM-NY27-DAKA-BARCA-TOP-AUDIENCE', 'DAKA Barça Top Audience', '1 Box'),
    'packs': ('SCM-SLABAY-FB-PACK', 'SCM SLABAY BOX 2025/26', 'Bóng đá - 1 Pack'),
    'top': ('SCM-TOPLOADER-35PT', 'SCM Toploader 35PT', '1 bịch · 25 cái'),
}


def is_gift(oid):
    return isinstance(oid, str) and bool(re.fullmatch(r'ny27-(?:[1-9]|1[0-3])',oid))


def _receipt(spin):
    from scm_newyear import START, END, SLOTS
    slot = spin['slot']
    require(1<=slot<=13 and SLOTS[slot-1]==spin['prize'] and START<=spin['at']<END
            and canonical_id(spin['cid'])==spin['cid'] and re.fullmatch('[0-9a-f]{32}',spin['id']), 'changed')
    sku, name, variant = PRODUCTS[spin['prize']]
    row = dict(id='ny27-'+str(slot), number=f'Lì xì SCM · {slot:02d}',
               created=spin['at'], lines=[dict(name=name,variant=variant,quantity=1)])
    raw = json.dumps([spin['id'],spin['cid'],sku,row],sort_keys=True,ensure_ascii=False)
    return row, hashlib.sha256(raw.encode()).hexdigest()


def _check(spin,r):
    expected, sig = _receipt(spin)
    require(r and r['valid']==1 and r['seller']=='scm' and r['origin']=='retail' and r['lot'] is None
            and r['customer']==spin['cid'] and r['oid']==expected['id'] and r['created']==expected['created']
            and r['number']==expected['number'] and r['fingerprint']==sig
            and r['lines']==json.dumps(expected['lines'],ensure_ascii=False),'changed')


def verify(tx,r):
    require(is_gift(r['oid']) and r['state'] in ('kept','requested'),'changed')
    spin=tx.one('SELECT * FROM scma_ny2027_spin_v2 WHERE slot=?',int(r['oid'][5:]))
    require(spin and spin['claimed_at'] is None,'changed')
    _check(spin,r)


def collect(tx,r,now,actor):
    verify(tx,r)
    require(tx.do("""UPDATE scma_ny2027_spin_v2 SET claimed_at=?,claimed_by=?
               WHERE slot=? AND cid=? AND claimed_at IS NULL""",
               now,actor,int(r['oid'][5:]),r['customer']).rowcount==1,'changed')


def _stored(tx,slot):
    return tx.one("""SELECT * FROM scma_partner_stack WHERE seller='scm'
                  AND origin='retail' AND oid=?""",'ny27-'+str(slot))


def grant(tx,spin):
    from scm_partner_stack import _insert
    if spin['prize'] not in PRODUCTS or spin['claimed_at'] is not None:
        return False
    receipt, fingerprint = _receipt(spin)
    current = _stored(tx,spin['slot'])
    if not current:
        _insert(tx,'scm',spin['cid'],'retail',receipt,fingerprint,'kept')
        tx.do("""INSERT INTO scma_stack_event VALUES('scm',?,'retail','newYearGift','scm',?)""",
              receipt['id'],spin['at'])
    verify(tx,_stored(tx,spin['slot']))
    return not current


def _physical(tx):
    return tx.rows("SELECT * FROM scma_ny2027_spin_v2 WHERE prize IN ('box','top','packs')")


def reconcile(engine):
    # Replay after a deployment or interrupted session. The same SQLite write
    # lock protects awards, pickup/dispatch and claims. Never reset a receipt.
    db = engine.db
    try:
        with db.tx() as tx:
            for spin in _physical(tx):
                grant(tx,spin)
        with db.tx() as tx:
            for spin in _physical(tx):
                row=_stored(tx,spin['slot'])
                if spin['claimed_at'] is None:
                    require(row,'missing')
                    verify(tx,row)
                elif row:
                    _check(spin,row)
                    require(row['state']=='collected','changed')
        engine.info['gift_stack']='verified'
    except Exception:
        engine.info['gift_stack']='review'


def decorate(db,entries):
    awards=[item for item in entries if item['prize'] in PRODUCTS]
    if not awards:
        return
    with db.tx() as tx:
        for item in awards:
            spin=tx.one('SELECT * FROM scma_ny2027_spin_v2 WHERE id=?',item['id'])
            if not spin:continue
            item['claimed']=spin['claimed_at'] is not None
            row=_stored(tx,spin['slot'])
            if not row:continue
            try:
                _check(spin,row)
                if not item['claimed']:
                    verify(tx,row)
                item['stacked']=True
            except Stop:
                pass


def summary(db):
    # Only for a verified manager. Count distinct accounts and inspect actual
    # custody, never infer deliveries from the number of prizes left.
    report = dict(box=0,top=0,packs=0,delivered=0,review=0)
    accounts=set()
    with db.tx() as tx:
        for spin in _physical(tx):
            if spin['claimed_at'] is not None:
                report['delivered']+=1
                continue
            row=_stored(tx,spin['slot'])
            try:
                require(row,'missing')
                verify(tx,row)
            except Stop:
                report['review']+=1
                continue
            accounts.add(spin['cid'])
            report[spin['prize']]+=1
    return dict(report,accounts=len(accounts))
