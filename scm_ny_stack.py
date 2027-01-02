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


# Keep old OIDs and fingerprints byte-for-byte stable. Only the first three
# slots of the second draw are physical products.
_TABLES = {1: 'scma_ny2027_spin_v2', 2: 'scma_ny2027_spin_d2'}


def is_gift(oid):
    return isinstance(oid, str) and bool(re.fullmatch(r'ny27-(?:[1-9]|1[0-3]|d2-[1-3])',oid))


def _key(oid):
    require(is_gift(oid),'changed')
    return (2 if oid.startswith('ny27-d2-') else 1, int(oid.rsplit('-',1)[1]))


def _receipt(spin):
    from scm_newyear import DAY1_START, DAY1_END, DAY1_SLOTS, START, END, SLOTS
    slot = spin['slot']
    if DAY1_START <= spin['at'] < DAY1_END:
        prefix, label, slots = 'ny27-', 'Lì xì SCM', DAY1_SLOTS
    else:
        require(START <= spin['at'] < END,'changed')
        prefix, label, slots = 'ny27-d2-', 'Lì xì SCM 02/01', SLOTS
    require(1<=slot<=len(slots) and slots[slot-1]==spin['prize'] and spin['prize'] in PRODUCTS
            and canonical_id(spin['cid'])==spin['cid'] and re.fullmatch('[0-9a-f]{32}',spin['id']), 'changed')
    sku, name, variant = PRODUCTS[spin['prize']]
    row = dict(id=prefix+str(slot), number=f'{label} · {slot:02d}',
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
    require(r and r['state'] in ('kept','requested'),'changed')
    day,slot=_key(r['oid'])
    spin=tx.one(f'SELECT * FROM {_TABLES[day]} WHERE slot=?',slot)
    require(spin and spin['claimed_at'] is None,'changed')
    _check(spin,r)


def collect(tx,r,now,actor):
    verify(tx,r)
    day,slot=_key(r['oid'])
    require(tx.do(f"""UPDATE {_TABLES[day]} SET claimed_at=?,claimed_by=?
               WHERE slot=? AND cid=? AND claimed_at IS NULL""",
               now,actor,slot,r['customer']).rowcount==1,'changed')


def _stored(tx,spin):
    receipt,_ = _receipt(spin)
    return tx.one("""SELECT * FROM scma_partner_stack WHERE seller='scm'
                  AND origin='retail' AND oid=?""",receipt['id'])


def grant(tx,spin):
    from scm_partner_stack import _insert
    if spin['prize'] not in PRODUCTS or spin['claimed_at'] is not None:
        return False
    receipt, fingerprint = _receipt(spin)
    current = _stored(tx,spin)
    if not current:
        _insert(tx,'scm',spin['cid'],'retail',receipt,fingerprint,'kept')
        tx.do("""INSERT INTO scma_stack_event VALUES('scm',?,'retail','newYearGift','scm',?)""",
              receipt['id'],spin['at'])
    verify(tx,_stored(tx,spin))
    return not current


def _physical(tx,days=(1,2)):
    for day in days:
        for row in tx.rows(f"SELECT * FROM {_TABLES[day]} WHERE prize IN ('box','top','packs')"):
            require(_key(_receipt(row)[0]['id'])[0]==day,'changed')
            yield row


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
                row=_stored(tx,spin)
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
            spin=tx.one('SELECT * FROM scma_ny2027_spin_d2 WHERE id=?',item['id'])
            if not spin:continue
            item['claimed']=spin['claimed_at'] is not None
            row=_stored(tx,spin)
            if not row:continue
            try:
                _check(spin,row)
                if not item['claimed']:
                    verify(tx,row)
                item['stacked']=True
            except Stop:
                pass


def summary(db, day=2):
    # Only for a verified manager. Count distinct accounts and inspect actual
    # custody, never infer deliveries from the number of prizes left.
    report = dict(box=0,packs=0,delivered=0,review=0)
    if day==1:report['top']=0
    accounts=set()
    with db.tx() as tx:
        for spin in _physical(tx,(day,)):
            if spin['claimed_at'] is not None:
                report['delivered']+=1
                continue
            row=_stored(tx,spin)
            try:
                require(row,'missing')
                verify(tx,row)
            except Stop:
                report['review']+=1
                continue
            accounts.add(spin['cid'])
            report[spin['prize']]+=1
    return dict(report,accounts=len(accounts))
