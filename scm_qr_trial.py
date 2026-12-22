"""Owner-initiated Sapo checkout. Separate from all auctions, credits and payouts."""
from datetime import datetime,timezone
from threading import Lock
import re
import secrets
import time

from scm_bank import GATEWAY,bank_id
from scm_evidence import HOLD,canonical_id,verdict,vnd
from scm_hold import SKU,ALIAS,TAG
from scm_identity import ADMIN,require

PRODUCT='100742234'
VARIANT='244307329'
LOCK=Lock()
SCHEMA="""CREATE TABLE IF NOT EXISTS scma_qr_test(
    code TEXT PRIMARY KEY, cid TEXT NOT NULL, opid TEXT NOT NULL UNIQUE,
    started INTEGER NOT NULL, expires INTEGER NOT NULL, status TEXT NOT NULL,
    oid TEXT UNIQUE, receipt TEXT UNIQUE, reference_hash TEXT UNIQUE,
    cleanup INTEGER NOT NULL DEFAULT 1)"""

def get_item(api,c):
    item=api.read(c,'products/'+PRODUCT+'.json')['product']
    require(canonical_id(item.get('id'))==PRODUCT and item.get('alias')==ALIAS and
            TAG in str(item.get('tags') or '') and len(item['variants'])==1,'hold_setup')
    v=item['variants'][0]
    require(canonical_id(v.get('id'))==VARIANT and v.get('sku')==SKU and
            v.get('requires_shipping') is False and vnd(v.get('price'))==HOLD and
            v.get('inventory_management')=='bizweb' and v.get('inventory_policy')=='deny','hold_setup')
    return bool(item.get('published_on')),v.get('inventory_quantity')

def put(c,payload):
    r=c.put(ADMIN+'products/'+PRODUCT+'.json',json={'product':dict(id=int(PRODUCT),**payload)})
    r.raise_for_status()

def prepare(api,c):
    # Called only after a preflight of the existing hidden, zero-stock item under LOCK.
    put(c,dict(variants=[dict(id=int(VARIANT),inventory_quantity=1)]))
    require(get_item(api,c)==(False,1),'hold_setup')
    put(c,dict(published_on=datetime.now(timezone.utc).isoformat(timespec='seconds')))
    require(get_item(api,c)==(True,1),'hold_setup')

def hide(api,c):
    shown,stock=get_item(api,c)
    require(stock in (0,1),'hold_setup')
    if shown:put(c,dict(published_on=None))
    if stock==1:put(c,dict(variants=[dict(id=int(VARIANT),inventory_quantity=0)]))
    require(get_item(api,c)==(False,0),'hold_setup')

def summary(tx,now):
    r=tx.one('SELECT * FROM scma_qr_test ORDER BY rowid DESC LIMIT 1')
    if not r:return None
    status=r['status']
    if status in ('waiting','ready','starting') and now>=r['expires']:status='review' if r['oid'] else 'expired'
    out=dict(status=status,expires=r['expires'],amount=HOLD,cleanup=bool(r['cleanup']))
    if status=='ready':out.update(variant=VARIANT,code=r['code'])
    return out

def start(engine,cid,data):
    from scm_ledger import trial
    require(not trial() and engine.db.desk and not engine.db.live and engine.info.get('audit')=='balanced' and
            engine.info.get('backup')=='verified' and engine.info.get('scheduler')=='ready' and
            engine.info.get('qr_metadata')=='verified_retail_receipt','offline')
    key=data.get('key')
    require(data.get('confirm')=='testQr' and data.get('amount')==HOLD and type(key) is str and
            re.fullmatch('[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}',key),'confirm')
    db,api=engine.db,engine.provider
    with LOCK:
        with db.tx() as tx:
            row=tx.one('SELECT * FROM scma_qr_test ORDER BY rowid DESC LIMIT 1')
            if row and row['cid']==cid and row['opid']==key:return summary(tx,db.now())
            require(not row or (row['status'] in ('expired','failed') and not row['cleanup']),'pending')
            require(not tx.one("SELECT 1 FROM scma_lot WHERE status='open'") and
                    not tx.one("SELECT 1 FROM scma_intent WHERE status IN ('created','waiting')"),'pending')
        with api.client() as c:
            require(get_item(api,c)==(False,0),'hold_setup')
            code='SCMT'+secrets.token_hex(12).upper()
            t=db.now()
            with db.tx() as tx:
                tx.do("INSERT INTO scma_qr_test(code,cid,opid,started,expires,status) VALUES(?,?,?,?,?,'starting')",code,cid,key,t,t+300)
            try:
                prepare(api,c)
                require(db.now()<t+300,'deadline')
                engine.info['hold_item']='owner_checkout'
                with db.tx() as tx:
                    tx.do("UPDATE scma_qr_test SET status='ready' WHERE code=?",code)
                    return summary(tx,db.now())
            except Exception:
                with db.tx() as tx:tx.do("UPDATE scma_qr_test SET status='failed' WHERE code=?",code)
                cleanup(engine,code)
                raise

def cleanup(engine,code):
    try:
        with engine.provider.client() as c:hide(engine.provider,c)
        with engine.db.tx() as tx:
            tx.do("UPDATE scma_qr_test SET cleanup=0 WHERE code=?",code)
        engine.info['hold_item']='draft_verified'
    except Exception:
        engine.info['hold_item']='check_cleanup'

def record(db,code,oid,order,rows):
    with db.tx() as tx:
        row=tx.one('SELECT * FROM scma_qr_test WHERE code=?',code)
        if not row or row['status'] not in ('ready','waiting'):return
        def review():
            tx.do("UPDATE scma_qr_test SET status='review' WHERE code=?",code)
        t=db.now()
        if not canonical_id(oid) or not order or canonical_id(order.get('id'))!=oid:return review()
        if row['oid'] and row['oid']!=oid:return review()
        if tx.one("SELECT 1 FROM scma_intent WHERE oid=?",oid) or tx.one("SELECT 1 FROM scma_qr_test WHERE oid=? AND code<>?",oid,code):return review()
        q=dict(row,created=row['started'],amount=HOLD,variant=VARIANT,sku=SKU,kind='deposit')
        outcome=verdict(q,order,rows,GATEWAY,t)
        if outcome=='waiting':
            tx.do("UPDATE scma_qr_test SET oid=?,status='waiting' WHERE code=?",oid,code)
            return
        fingerprint=bank_id(order,rows)
        if not canonical_id(outcome) or not fingerprint:return review()
        if tx.one("SELECT 1 FROM scma_bank WHERE reference_hash=?",fingerprint) or tx.one("SELECT 1 FROM scma_intent WHERE receipt=?",outcome):return review()
        tx.do("UPDATE scma_qr_test SET oid=?,receipt=?,reference_hash=?,status='verified' WHERE code=?",oid,outcome,fingerprint,code)

def poll(engine):
    db=engine.db
    with LOCK:
        with db.tx() as tx:
            row=tx.one("SELECT * FROM scma_qr_test WHERE cleanup=1 ORDER BY rowid DESC LIMIT 1")
            if not row:return
            code=row['code']
            if row['status']=='starting':
                tx.do("UPDATE scma_qr_test SET status='failed' WHERE code=?",code)
            elif row['status'] in ('ready','waiting') and db.now()>=row['expires']:
                tx.do("UPDATE scma_qr_test SET status=? WHERE code=?",'review' if row['oid'] else 'expired',code)
        if row['status'] in ('ready','waiting') and db.now()<row['expires']:
            engine.provider.observe([dict(code=code,oid=row['oid'])],lambda *a: record(db,*a))
        with db.tx() as tx:
            r=tx.one("SELECT status FROM scma_qr_test WHERE code=?",code)
        if r['status'] not in ('ready','waiting'):cleanup(engine,code)

def worker(engine):
    while engine.db and not engine.db.pg:
        try:
            poll(engine)
            engine.info['qr_test_service']='ready'
        except Exception:engine.info['qr_test_service']='retry'
        time.sleep(8)
