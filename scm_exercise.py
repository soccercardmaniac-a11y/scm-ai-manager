"""Timed rehearsals. No sale, no winning balance, no inventory allocation."""
import json
import secrets
from scm_identity import require
from scm_evidence import HOLD,canonical_id

SECONDS=120
STEP=10000
SCHEMA="""CREATE TABLE IF NOT EXISTS scma_exercise(
    lot TEXT PRIMARY KEY REFERENCES scma_lot(id), source TEXT NOT NULL REFERENCES scma_item(id),
    deposit INTEGER NOT NULL CHECK(deposit IN (0,20000)), leader TEXT REFERENCES scma_member(cid))"""
FREE_BIDS="""CREATE TABLE IF NOT EXISTS scma_free_bid(
    lot TEXT NOT NULL REFERENCES scma_exercise(lot), n INTEGER NOT NULL,
    cid TEXT NOT NULL, price INTEGER NOT NULL, at INTEGER NOT NULL, PRIMARY KEY(lot,n))"""
DAY_SCHEMA="""CREATE TABLE IF NOT EXISTS scma_exercise_day(
    lot TEXT PRIMARY KEY REFERENCES scma_exercise(lot), owner TEXT)"""

def cutoff(t):
    """Exclusive end of the current store day, UTC+07:00."""
    offset=7*3600
    return ((t+offset)//86400+1)*86400-offset

def find(db,tx,lot):
    if getattr(db,'desk',False):
        row=tx.one("""SELECT e.*,d.owner AS only_cid,d.lot AS through_day FROM scma_exercise e
                       LEFT JOIN scma_exercise_day d ON d.lot=e.lot WHERE e.lot=?""",lot)
        if row and not row['deposit']:
            top=tx.one('SELECT cid FROM scma_free_bid WHERE lot=? ORDER BY n DESC LIMIT 1',lot)
            if top:row['leader']=top['cid']
        return row

def start(engine,tx,data,t,cid):
    from scm_desk import revision,photo_url,folder,ready
    db=engine.db
    require(ready(engine) and data.get('confirm')=='exercise','offline')
    deposit=data.get('amount')
    today=data.get('duration')=='today'
    require(type(deposit) is int and deposit in (0,HOLD) and (today or data.get('duration')==SECONDS)
            and data.get('opening')==0 and data.get('step')==STEP,'confirm')
    stop=cutoff(t) if today else t+SECONDS
    if today:
        require(deposit==HOLD and canonical_id(cid) and data.get('audience') in ('owner','public'),'confirm')
        require(stop==data.get('stop') and stop>t+15,'time')
    else:
        require('audience' not in data and 'stop' not in data,'confirm')
    owner=cid if today and data['audience']=='owner' else None
    item=revision(tx,data)
    require(item['phase']=='draft','locked')
    require(not tx.one("""SELECT 1 FROM scma_exercise e JOIN scma_lot l ON l.id=e.lot
            WHERE l.status='open' OR (e.source=? AND l.stop>?)""",item['id'],t-5),'duplicate')
    photos=json.loads(item['photos'])
    require(photos and all((folder(db)/(p+'.jpg')).is_file() for p in photos),'photo_required')
    prefix='[Thử đến hết ngày] ' if today else '[Thử 2 phút] '
    title=prefix+item['title'].removeprefix('[Thử QR] ')[:155-len(prefix)]
    note='Chỉ quản trị viên được thử cọc và trả giá. ' if owner else ''
    note+='Trả giá thử từ 0₫, mỗi lượt tăng 10.000₫. Không bán sản phẩm. '
    note+=('Cọc thật 20.000₫ một lần. Hết giờ, mọi người được hoàn đủ vào ví SCM, kể cả người dẫn đầu.'
           if deposit else 'Không thu tiền cọc và không phát sinh đơn hàng.')
    lot='SCM-'+secrets.token_hex(6).upper()
    tx.do("""INSERT INTO scma_item VALUES(?,?,?,?,?,?,0,?,'listed',1,?)""",
          lot,title,note,item['photos'],t,stop,STEP,t)
    # As for the original public deposit pilot, this row supplies the FK for
    # holds and events. Its live-sale minimum is never used for practice bids.
    # Test price starts at zero. The sale leader column always stays NULL.
    tx.do("""INSERT INTO scma_lot(id,title,image,start,stop,opening,step,status,price)
             VALUES(?,?,?,?,?,1000000,?,'open',0)""",
          lot,title,photo_url(lot,photos[0]),t,stop,STEP)
    tx.do('INSERT INTO scma_exercise(lot,source,deposit) VALUES(?,?,?)',lot,item['id'],deposit)
    if today:
        tx.do('INSERT INTO scma_exercise_day(lot,owner) VALUES(?,?)',lot,owner)
    return lot

def allowed(practice,cid):
    return not practice.get('only_cid') or practice['only_cid']==cid

def bid(db,tx,cid,req,t,lot,practice):
    require(allowed(practice,cid),'forbidden',403)
    require(db.live and req['op']=='practiceBid' and lot['status']=='open'
            and lot['start']<=t<lot['stop'],'closed')
    expected=lot['price']+STEP
    key=lot['id']
    require(type(req.get('price')) is int and type(req.get('version')) is int and
            req['price']==expected and req['version']==lot['bids'] and practice['leader']!=cid,'price')
    if practice['deposit']:
        held=tx.one("SELECT 1 FROM scma_hold WHERE cid=? AND lot=? AND status='held'",cid,key)
        if not held:
            require(t<lot['stop']-15,'closed')
            if req.get('method')=='qr':return db.ticket(tx,cid,lot,'deposit',t)
            require(req.get('method')=='wallet','invalid')
            require(not tx.one('SELECT 1 FROM scma_intent WHERE cid=? AND lot=?',cid,key),'pending')
            db.hold(tx,key,cid,t,'wallet')
        else:require(req.get('method')=='held','duplicate')
        tx.do('INSERT INTO scma_bid VALUES(?,?,?,?,?)',key,lot['bids']+1,cid,expected,t)
        tx.do('UPDATE scma_exercise SET leader=? WHERE lot=?',cid,key)
    else:
        require(req.get('method')=='free','invalid')
        tx.do('INSERT INTO scma_free_bid VALUES(?,?,?,?,?)',key,lot['bids']+1,cid,expected,t)
    tx.do('UPDATE scma_lot SET price=?,bids=bids+1 WHERE id=?',expected,key)

def people(tx,lot):
    return tx.one("""SELECT COUNT(*) AS n FROM (SELECT cid FROM scma_hold WHERE lot=?
                  UNION SELECT cid FROM scma_bid WHERE lot=?
                  UNION SELECT cid FROM scma_free_bid WHERE lot=?)""",lot,lot,lot)['n']

def attach(db,tx,out,cid):
    """Include just the most recent closed rehearsal briefly, without identifying bidders."""
    result=tx.one("""SELECT l.id,l.title,l.image,l.price,l.start,l.step,l.bids,l.stop,e.deposit,e.leader
                FROM scma_lot l JOIN scma_exercise e ON e.lot=l.id
                WHERE l.status='empty' AND l.stop>? ORDER BY l.stop DESC LIMIT 1""",out['now']-300)
    if result and not any(i.get('practice') for i in out['lots']):
        info=find(db,tx,result['id'])
        result['leader']=info['leader']
        result.update(practice=True,throughDay=bool(info['through_day']),status='finished',end=result.pop('stop'),
                      highest=bool(result.pop('leader')==cid and cid))
        out['lots'].append(result)
