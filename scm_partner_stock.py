"""Seller-private, whole-lot reservations shared by retail and single-card auctions.

Ledger.tx serializes writers. Claim before the first possible Sapo mutation,
or before committing an auction. Never treat a remote timeout, a sale, or an
unverified payment deadline as evidence that physical stock is available.
"""
import json
import re
import unicodedata

import scm_nonpayment
from scm_identity import require


SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_partner_stock(
    cid TEXT NOT NULL REFERENCES scma_partner(cid),
    token TEXT UNIQUE REFERENCES scma_partner_product(token),
    lot TEXT UNIQUE REFERENCES scma_partner_lot(lot),
    code TEXT NOT NULL, code_key TEXT NOT NULL,
    title_key TEXT NOT NULL, photos TEXT NOT NULL,
    CHECK ((lot IS NULL) <> (token IS NULL))
);
CREATE INDEX IF NOT EXISTS scma_stock_by_code ON scma_partner_stock(cid,code_key);
CREATE INDEX IF NOT EXISTS scma_stock_by_title ON scma_partner_stock(cid,title_key);
"""


def code(raw):
    require(type(raw) is str,'stock_code')
    value=raw.strip()
    require(re.fullmatch(r'[a-zA-Z0-9 ._-]{1,48}',value) and re.search('[a-zA-Z0-9]',value),'stock_code')
    return value.upper()


def _key(value):
    plain=unicodedata.normalize('NFKD',value.casefold().replace('đ','d'))
    return ''.join(ch for ch in plain if ch.isalnum())


def lot_code(tx,lot):
    row=tx.one('SELECT code FROM scma_partner_stock WHERE lot=?',lot)
    return row['code'] if row else None


def _held(tx,lot):
    row=tx.one("""SELECT i.phase,s.status,r.child FROM scma_item i
                  LEFT JOIN scma_sale s ON i.id=s.lot LEFT JOIN scma_relist r ON i.id=r.source
                  WHERE i.id=?""",lot)
    if row['status'] in ('cancelled','empty'):
        return False
    if row['status']=='expired' and row['child']:
        # A verified relist transfers the claim to its child. Late payment or
        # unresolved evidence on any ancestor reinstates the block.
        return scm_nonpayment.conflict(tx,row['child'])
    return row['status'] is not None or row['phase']!='archived'


def _check(tx,cid,value,title,photos,*,token=None,lot=None):
    """Exclude only the same request. Distinct physical copies may share a title."""
    key=_key(value)
    name=_key(title)
    lookup="""SELECT a.*,p.stage FROM scma_partner_stock a
              LEFT JOIN scma_partner_product p ON p.token=a.token WHERE a.cid=?"""
    rows=(tx.rows(lookup+' AND (a.code_key=? OR a.title_key=?)',cid,key,name) if key
          else tx.rows(lookup,cid))
    fingerprints=sorted(photos)
    # Imported stock is held before first publication and while hidden. Only
    # the exact server-generated publication key for that draft can claim it.
    for r in tx.rows("""SELECT d.cid,d.code,d.name,d.photos,p.token FROM scma_catalog_draft d
                     LEFT JOIN scma_partner_product p ON p.cid=d.cid AND p.opkey=d.opkey"""):
        if token and token==r['token']:continue
        require(not set(photos).intersection(json.loads(r['photos'])),'stock_conflict')
        if r['cid']==cid:
            require(not ((key and _key(r['code'])==key) or (not key and _key(r['name'])==name)),'stock_conflict')
    for r in rows:
        if (token and token==r['token']) or (lot and lot==r['lot']) or r['stage']=='reserved':
            continue
        same_title=name==r['title_key']
        same_photos=bool(photos) and fingerprints==json.loads(r['photos'])
        if r['code_key']==key or (same_title and same_photos) or (not key and (same_title or same_photos)):
            require(r['lot'] and not _held(tx,r['lot']),'stock_conflict')

    # Earlier releases did not ask for inventory codes. Preserve their holds
    # by normalized title and (when retained locally) exact auction photos.
    for r in tx.rows("""SELECT p.name,p.token FROM scma_partner_product p
                        LEFT JOIN scma_partner_stock a ON a.token=p.token
                        WHERE p.cid=? AND p.stage<>'reserved' AND a.token IS NULL""",cid):
        require(r['token']==token or _key(r['name'])!=name,'stock_conflict')
    for r in tx.rows("""SELECT b.lot,i.title,i.photos FROM scma_partner_lot b
                        JOIN scma_item i ON i.id=b.lot
                        LEFT JOIN scma_partner_stock a ON a.lot=b.lot
                        WHERE b.cid=? AND a.lot IS NULL""",cid):
        if r['lot']!=lot and (_key(r['title'])==name or set(photos).intersection(json.loads(r['photos']))):
            require(not _held(tx,r['lot']),'stock_conflict')


def check_single_import(tx,cid,raw,title,photos):
    """Reject reuse of either physical card photo even under a different seller or code."""
    _check(tx,cid,code(raw),title,photos)
    keys=set(photos)
    require(len(photos)==len(keys)==2,'photo_count')
    for row in tx.do('SELECT photos FROM scma_partner_stock WHERE token IS NOT NULL'):
        require(not keys.intersection(json.loads(row['photos'])),'stock_conflict')
    for row in tx.do('SELECT id,photos FROM scma_item'):
        if keys.intersection(json.loads(row['photos'])):
            require(not _held(tx,row['id']),'stock_conflict')


def _claim(tx,cid,raw,title,photos,*,token=None,lot=None):
    value=code(raw)
    _check(tx,cid,value,title,photos,token=token,lot=lot)
    tx.do("""INSERT INTO scma_partner_stock(cid,token,lot,code,code_key,title_key,photos)
             VALUES(?,?,?,?,?,?,?)""",cid,token,lot,value,_key(value),_key(title),json.dumps(sorted(photos)))


def reserve_product(tx,cid,token,raw,title,photos):
    _claim(tx,cid,raw,title,photos,token=token)


def check_product(tx,row):
    # 'reserved' is local-only. Recheck after reading Sapo, atomically with
    # 'creating', in case an auction opened while preflight was in progress.
    r=tx.one('SELECT * FROM scma_partner_stock WHERE token=? AND cid=?',row['token'],row['cid'])
    require(r,'review')
    _check(tx,row['cid'],r['code'],row['name'],json.loads(r['photos']),token=row['token'])


def _item(tx,lot):
    return tx.one("""SELECT b.cid,i.title,i.photos,c.category,p.active FROM scma_partner_lot b
                     JOIN scma_partner_single s ON b.cid=s.cid JOIN scma_partner p ON p.cid=b.cid
                     JOIN scma_item i ON i.id=b.lot LEFT JOIN scma_category c ON c.lot=i.id
                     WHERE b.lot=?""",lot)


def claim_lot(tx,cid,lot,raw):
    r=_item(tx,lot)
    require(r and r['cid']==cid and r['active'] and r['category']=='single','forbidden',403)
    _claim(tx,cid,raw,r['title'],json.loads(r['photos']),lot=lot)


def check_publish(tx,lot):
    r=_item(tx,lot)
    if not r:return
    require(r['active'] and r['category']=='single','forbidden',403)
    scm_nonpayment.check_source(tx,lot)
    value=lot_code(tx,lot) or ''
    photos=json.loads(r['photos'])
    _check(tx,r['cid'],value,r['title'],photos,lot=lot)
    if value:
        tx.do('UPDATE scma_partner_stock SET title_key=?,photos=? WHERE lot=?',
              _key(r['title']),json.dumps(sorted(photos)),lot)


def relist(tx,lot,draft):
    parent=_item(tx,lot)
    if not parent:return
    child=_item(tx,draft)
    require(child and child['cid']==parent['cid'],'review')
    scm_nonpayment.check_source(tx,draft)
    value=lot_code(tx,lot)
    if value:
        claim_lot(tx,parent['cid'],draft,value)
    else:
        check_publish(tx,draft)
