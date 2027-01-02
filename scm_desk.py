"""SCM auction management. All data and mutations require verified Sapo owner identity."""
import base64
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import tempfile
import time

from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response

from scm_identity import HOST, Stop, require, verify, is_manager, throttle
from scm_evidence import HOLD, canonical_id
from scm_qr_trial import SCHEMA as QR_TRIAL_SCHEMA, summary as qr_summary
from scm_public import PILOT,PRIVATE,WALLET,SCHEMA as CHECKOUT_SCHEMA,launch,preflight
import scm_exercise
import scm_checkout
import scm_auctions
import scm_categories
import scm_nonpayment
import scm_review
import scm_phone
import scm_sms

ROOT = Path(__file__).resolve().parent
SERVICE = 'https://scm-ai-manager.onrender.com/scm/auction'
IMAGE_LIMIT = 560 * 1024
MAX_BODY = 3200000
LEGACY_STARTS = ('publish','openPilot','exercise','testQr','privateQR')
UNPAID_ACTIONS = ('confirmUnpaid','relist','recheckWinner','banWinner')
DB_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS scma_card_order(
       oid TEXT NOT NULL, line_key TEXT NOT NULL, fingerprint TEXT NOT NULL,
       rev INTEGER NOT NULL, ordered_at INTEGER, PRIMARY KEY(oid,line_key))""",
    QR_TRIAL_SCHEMA,
    CHECKOUT_SCHEMA,
    """CREATE TABLE IF NOT EXISTS scma_item(
       id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL,
       photos TEXT NOT NULL, start BIGINT, stop BIGINT, opening BIGINT NOT NULL, step BIGINT NOT NULL,
       phase TEXT NOT NULL CHECK(phase IN ('draft','preview','listed','archived')),
       rev BIGINT NOT NULL, updated BIGINT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS scma_specs(
       lot TEXT PRIMARY KEY REFERENCES scma_item(id), specs TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS scma_staff_log(
       opid TEXT PRIMARY KEY, cid TEXT NOT NULL, digest TEXT NOT NULL, at BIGINT NOT NULL,
       action TEXT NOT NULL, subject TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS scma_item_by_phase ON scma_item(phase,updated)",
    # A published item keeps its link across restarts, preview -> sale, and
    # VACUUM. A relist has its own lot and cannot inherit an old link.
    """CREATE TABLE IF NOT EXISTS scma_share(
       id INTEGER PRIMARY KEY AUTOINCREMENT,
       lot TEXT UNIQUE NOT NULL REFERENCES scma_item(id))""",
    """INSERT INTO scma_share(lot) SELECT i.id FROM scma_item i
       WHERE i.phase IN ('preview','listed') AND NOT EXISTS
             (SELECT 1 FROM scma_share WHERE lot=i.id)
       ORDER BY i.updated,i.id""",
    """CREATE TRIGGER IF NOT EXISTS scma_share_on_publish AFTER UPDATE OF phase ON scma_item
       WHEN NEW.phase IN ('preview','listed') AND NOT EXISTS (SELECT 1 FROM scma_share WHERE lot=NEW.id)
       BEGIN INSERT INTO scma_share(lot) VALUES(NEW.id); END""",
    scm_exercise.SCHEMA,
    scm_exercise.FREE_BIDS,
    scm_exercise.DAY_SCHEMA,
    scm_checkout.SCHEMA,
    scm_checkout.VIEW_SCHEMA,
)


def photo_url(item, photo):
    return SERVICE + '/media/' + item + '/' + photo + '.jpg'


# Sapo's current_page also carries short-lived login challenges >= 100000000.
# A share number is public and must never be interpreted as proof of identity.
SHARE_OFFSET = 10000
SHARE_LIMIT = 100000000


def _share_code(row, now, sales):
    """Mirror the anonymous window of scm_auctions.public without running advance."""
    n=row['share_id']
    if n is None or not 0<n<SHARE_LIMIT-SHARE_OFFSET:
        return None
    if row['phase']=='preview':
        if row['stop'] and row['stop']<=now:return None
    elif sales and row['phase']=='listed' and row['sale_status'] in ('open','won','empty','expired','paid'):
        # Crawlers may arrive before the scheduler has closed a stale open lot.
        until=row['sale_deadline'] or row['sale_stop']+(
            scm_auctions.PAYMENT_SECONDS if row['sale_bids'] else scm_auctions.DAY)
        if until<=now:return None
    else:
        return None
    return SHARE_OFFSET+n


SHARE_FIELDS = """h.id AS share_id,s.status AS sale_status,s.deadline AS sale_deadline,
                  s.stop AS sale_stop,s.bids AS sale_bids"""


def _read_share(db,sql,*args):
    # No writer lock, order settlement or member lookup on social crawler GETs.
    path=Path(db.path).resolve().as_uri()+'?mode=ro'
    with closing(sqlite3.connect(path,uri=True,timeout=3)) as con:
        con.row_factory=sqlite3.Row
        return con.execute(sql,args).fetchone()


def example(db):
    """A public open sale number for storefront release verification."""
    if not getattr(db,'bid_mode',False):return None
    now=db.now()
    row=_read_share(db,"""SELECT h.id FROM scma_share h JOIN scma_item i ON i.id=h.lot
                       JOIN scma_sale s ON s.lot=i.id WHERE i.phase='listed' AND s.status='open'
                       AND s.start<=? AND s.stop>? AND h.id BETWEEN 1 AND ?
                       ORDER BY s.start DESC,h.id DESC LIMIT 1""",now,now,SHARE_LIMIT-SHARE_OFFSET-1)
    return SHARE_OFFSET+row['id'] if row else None


def public_cover(db,code):
    require(type(code) in (int,str) and re.fullmatch('[1-9][0-9]{4,7}',str(code))
            and SHARE_OFFSET<int(code)<SHARE_LIMIT,'missing',404)
    row=_read_share(db,f"""SELECT i.phase,i.stop,i.photos,{SHARE_FIELDS}
                        FROM scma_share h JOIN scma_item i ON i.id=h.lot
                        LEFT JOIN scma_sale s ON s.lot=h.lot WHERE h.id=?""",int(code)-SHARE_OFFSET)
    require(row and _share_code(row,db.now(),getattr(db,'bid_mode',False))==int(code),'missing',404)
    photos=json.loads(row['photos'])
    require(photos and re.fullmatch('[a-f0-9]{64}',photos[0]),'missing',404)
    path=Path(db.path).parent/'scm-auction-media'/(photos[0]+'.jpg')
    require(not path.parent.is_symlink() and path.is_file() and not path.is_symlink(),'missing',404)
    return path.read_bytes()


def visible_batches(ids):
    """Bound the parameter count even for buyers with many historical wins."""
    keys=list(ids)
    for n in range(0,len(keys),400):
        batch=keys[n:n+400]
        yield ','.join('?' for _ in batch),batch


def decorate(tx, out):
    """Only public metadata. A preview never participates in bidding or payments."""
    visible = {item['id']:item for item in out['lots']}
    base=f"""SELECT i.*,c.category,r.source,p.specs,{SHARE_FIELDS} FROM scma_item i LEFT JOIN scma_category c ON c.lot=i.id
                    LEFT JOIN scma_specs p ON p.lot=i.id
                    LEFT JOIN scma_share h ON h.lot=i.id LEFT JOIN scma_sale s ON s.lot=i.id
                    LEFT JOIN scma_relist r ON r.child=i.id """
    # Only previews append to the result. Listed items are already ordered by
    # the public query. Fetch just their metadata, never the entire archive.
    rows=tx.rows(base+"""WHERE i.phase='preview' AND (i.stop=0 OR i.stop IS NULL OR i.stop>?)
                      ORDER BY i.updated DESC""",out['now'])
    for marks,ids in visible_batches(visible):
        rows.extend(r for r in tx.rows(base+'WHERE i.id IN ('+marks+')',*ids) if r['phase']=='listed')
    for row in rows:
        lot=row['id']
        keys=json.loads(row['photos'])
        photos=[photo_url(lot,key) for key in keys]
        if row['phase']=='preview' and photos and (not row['stop'] or row['stop']>out['now']):
            item=dict(id=lot, title=row['title'], image=photos[0], start=row['start'], end=row['stop'],
                      price=row['opening'], step=row['step'], status='preview', bids=0)
            if out.get('saleMode'):
                item.update(step=scm_auctions.increment(row['opening']),deposit=0,proxy=True,
                            paymentHours=scm_auctions.PAYMENT_HOURS)
            out['lots'].append(item)
        elif lot in visible:
            item=visible[lot]
        else:
            continue
        code=_share_code(row,out['now'],out.get('saleMode'))
        if code and photos:item['shareCode']=code
        if row['specs']:item['specs']=json.loads(row['specs'])
        if row['source'] and item['status'] in ('open','upcoming','preview','won') and scm_nonpayment.conflict(tx,lot):
            item.update(readOnly=True,paused=True)
            if item.get('winner'):item['checkoutStatus']='review'
        item.update(photos=photos, description=row['description'],
                    category=row['category'] or scm_categories.infer(row['title']))


def safe_jpeg(data):
    """Validate capped camera/canvas JPEGs. Discard EXIF (including GPS) and comments."""
    require(type(data) is str,'photo')
    require(len(data)<=((IMAGE_LIMIT+2)//3)*4,'photo_bytes')
    try:
        raw=base64.b64decode(data,validate=True)
    except (ValueError,TypeError):
        raise Stop('photo')
    require(128<len(raw)<=IMAGE_LIMIT and raw.startswith(b'\xff\xd8') and raw.endswith(b'\xff\xd9'),'photo')
    pos=2
    components=0
    scans=0
    result=bytearray(raw[:2])
    while pos<len(raw):
        require(raw[pos]==255,'photo')
        while pos<len(raw) and raw[pos]==255:pos+=1
        require(pos<len(raw),'photo')
        marker=raw[pos]
        pos+=1
        if marker==0xd9:
            require(scans and pos==len(raw) and len(result)>126,'photo')
            return bytes(result)+b'\xff\xd9'
        size=int.from_bytes(raw[pos:pos+2],'big')
        end=pos+size
        require(size>=2 and end<=len(raw)-2,'photo')
        segment=raw[pos-2:end]
        body=raw[pos+2:end]
        pos=end
        if 0xe0<=marker<=0xef or marker==0xfe:
            # A plain JFIF header contains no thumbnail or free-form metadata.
            if marker==0xe0 and len(body)==14 and body.startswith(b'JFIF\0') and body[-2:]==b'\0\0':
                result.extend(segment)
            continue
        if marker in (0xc0,0xc1,0xc2):
            require(not components and len(body)>=9 and body[0]==8,'photo')
            components=body[5]
            require(components in (1,3) and size==8+3*components,'photo')
            h,w=int.from_bytes(body[1:3],'big'),int.from_bytes(body[3:5],'big')
            require(32<=w<=1680 and 32<=h<=1680,'photo_dimensions')
        elif marker==0xda:
            require(components and len(body)>=6 and 1<=body[0]<=components and size==6+2*body[0],'photo')
            scans+=1
            require(scans<=128,'photo')
            # Skip byte stuffing and restart markers inside a scan, but do not
            # mistake an embedded EXIF thumbnail for the end of the outer JPEG.
            boundary=re.compile(rb'\xff(?![\x00\xd0-\xd7])').search(raw,pos)
            require(boundary and boundary.start()>pos,'photo')
            pos=boundary.start()
            result.extend(segment)
            result.extend(raw[end:pos])
            continue
        else:
            require(marker in (0xdb,0xc4,0xdd) and body,'photo')
        result.extend(segment)
    raise Stop('photo')


def folder(db):
    require(not db.pg,'disk')
    root=Path(db.path).parent/'scm-auction-media'
    require(not root.is_symlink(),'disk')
    root.mkdir(exist_ok=True,mode=0o700)
    return root


def store_photo(db,raw,*,temporary_root=None):
    root=folder(db) if temporary_root is None else temporary_root
    key=hashlib.sha256(raw).hexdigest()
    dest=root/(key+'.jpg')
    require(not dest.is_symlink(),'disk')
    if not dest.exists():
        # Keep the live DB, its journal, and a verified backup/restore pair writable.
        reserve=max(128*1024**2,Path(db.path).stat().st_size*3+48*1024**2)
        require(shutil.disk_usage(root).free>reserve+len(raw),'disk')
        with tempfile.NamedTemporaryFile(dir=root,delete=False) as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name,dest)
        fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    return key


def check_photos(db,pictures):
    """Owner-requested storage round trip. Never leave a draft or a public URL."""
    require(type(pictures) is list and 1<=len(pictures)<=4,'photo_count')
    with tempfile.TemporaryDirectory(prefix='check-',dir=folder(db)) as scratch:
        root=Path(scratch)
        seen=set()
        for pic in pictures:
            raw=safe_jpeg(pic)
            key=store_photo(db,raw,temporary_root=root)
            require(key not in seen,'duplicate_photo')
            require((root/(key+'.jpg')).read_bytes()==raw,'disk')
            seen.add(key)
    return dict(checked=len(seen))


def photo_bytes(db,lot,key,public):
    require(type(lot) is str and re.fullmatch('SCM-[A-F0-9]{12}',lot) and type(key) is str and
            re.fullmatch('[a-f0-9]{64}',key),'missing',404)
    with db.tx() as tx:
        item=tx.one('SELECT photos,phase,stop FROM scma_item WHERE id=?',lot)
        require(item and key in json.loads(item['photos']),'missing',404)
        if public:
            if item['phase']=='preview':
                require(not item['stop'] or item['stop']>db.now(),'missing',404)
            else:
                require(item['phase']=='listed','missing',404)
                listed=tx.one(
                    """SELECT id FROM scma_lot WHERE id=? AND (status IN ('open','won') OR
                        (status='empty' AND stop>? AND id IN (SELECT lot FROM scma_exercise)))""",
                    lot,db.now()-300)
                if not listed and getattr(db,'bid_mode',False):
                    listed=tx.one("""SELECT lot FROM scma_sale WHERE lot=? AND
                        (status IN ('open','won','expired','paid') OR (status='empty' AND stop>?))""",
                        lot,db.now()-scm_auctions.DAY)
                require(listed,'missing',404)
    path=folder(db)/(key+'.jpg')
    require(path.is_file() and not path.is_symlink(),'missing',404)
    return path.read_bytes()


def integer(value,lo,hi):
    require(type(value) is int and lo<=value<=hi,'invalid')
    return value


def string(value,limit,allow_blank=False):
    require(type(value) is str and len(value)<=limit and
            not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]',value),'invalid')
    value=value.strip()
    require(allow_blank or value,'invalid')
    return value


def set_specs(tx, lot, specs):
    """Save only explicit, public product attributes. An empty object clears them."""
    require(type(specs) is dict and specs.keys() <= {'boxes','packs','cards','graded','notes','referencePrice'}, 'invalid')
    clean={k:integer(specs[k],1,10000) for k in ('boxes','packs','cards','graded') if k in specs}
    if 'graded' in clean and 'packs' in clean and 'cards' in clean:
        require(clean['graded']<=clean.get('boxes',1)*clean['packs']*clean['cards'],'invalid')
    if 'referencePrice' in specs:
        clean['referencePrice']=integer(specs['referencePrice'],1,scm_auctions.LIMIT)
    notes=string(specs.get('notes',''),800,True)
    if notes:clean['notes']=notes
    if not clean:
        tx.do('DELETE FROM scma_specs WHERE lot=?',lot)
        return
    tx.do("""INSERT INTO scma_specs(lot,specs) VALUES(?,?)
             ON CONFLICT(lot) DO UPDATE SET specs=excluded.specs""",
          lot,json.dumps(clean,ensure_ascii=False))


def get_specs(tx, lot):
    row=tx.one('SELECT specs FROM scma_specs WHERE lot=?',lot)
    return json.loads(row['specs']) if row else {}


def lots(tx,now,sale_mode=False):
    items=tx.rows("""SELECT i.*,c.category AS categoryMode,p.specs FROM scma_item i LEFT JOIN scma_category c
                     ON c.lot=i.id LEFT JOIN scma_specs p ON p.lot=i.id ORDER BY i.updated DESC,i.id""")
    active={l['id']:l for l in tx.rows('SELECT * FROM scma_lot ORDER BY start DESC')}
    sales=scm_auctions.admin(tx,now) if sale_mode else {}
    partners={r['lot']:r for r in tx.rows("""SELECT p.lot,p.cid,a.name,s.code FROM scma_partner_lot p
                JOIN scma_partner a ON a.cid=p.cid LEFT JOIN scma_partner_stock s ON s.lot=p.lot""")}
    for item in items:
        partner=partners.get(item['id'])
        if partner:
            item.update(partnerName=partner['name'],partnerId=partner['cid'],stockCode=partner['code'])
        specs=item.pop('specs')
        if specs:item['specs']=json.loads(specs)
        item['photos']=json.loads(item['photos'])
        item['category']=item['categoryMode'] or scm_categories.infer(item['title'])
        item['categoryMode']=item['categoryMode'] or 'auto'
        item['status']=item['phase']
        item['bids']=item['participants']=0
        item['price']=item['opening']
        if item['phase']=='listed' and item['id'] in sales:
            import scm_winpay
            advertised=item['opening']
            item.update(sales[item['id']],opening=advertised)
            if not item['bids']:item['price']=advertised
            item.update(scm_winpay.admin(tx,item['id']))
            if item.get('orderId') and item['checkoutStatus']=='paid':
                note=scm_winpay.approval(tx,item['orderId'])
                if note:item.update(paymentApproval=note['reason'],paymentDiscount=note['discount'])
                proof=tx.one("""SELECT tail,match_state FROM scma_win_receipt
                                WHERE oid=? AND origin='manual'""",item['orderId'])
                if proof:
                    item.update(manualPayment=True,paymentReferenceTail=proof['tail'],manualMatch=proof['match_state'])
        elif item['phase']=='listed':
            l=active.pop(item['id'])
            item.update(l)
        elif sale_mode:
            item.update(step=scm_auctions.increment(item['opening']),deposit=0,proxy=True,
                        paymentHours=scm_auctions.PAYMENT_HOURS)
        if item['phase']=='preview' and item['stop'] and item['stop']<=now:
            item['status']='expired'
        if sale_mode:scm_nonpayment.details(tx,item)
    for l in active.values():
        if l['id'] in (PRIVATE,WALLET):continue
        items.append(dict(**l,photos=[],description='',phase='listed',rev=0))
    for item in items:
        if item.get('sale'):continue
        if item['id']==PILOT:
            item.update(pilot=True,description='Thử cọc thật trong 30 phút. Không bán thẻ. Hoàn toàn bộ tiền cọc về ví SCM khi kết thúc.')
        if item['phase']=='listed':
            item.setdefault('deposit',HOLD)
            item['participants']=scm_exercise.people(tx,item['id'])
            demo=tx.one("""SELECT e.deposit,d.lot AS through_day FROM scma_exercise e
                           LEFT JOIN scma_exercise_day d ON d.lot=e.lot WHERE e.lot=?""",item['id'])
            if demo:
                item.update(practice=True,opening=0,deposit=demo['deposit'],throughDay=bool(demo['through_day']))
                if item['status']=='empty':item['status']='finished'
            if item['status']=='open' and item['start']>now:item['status']='upcoming'
    return items


def revision(tx,data):
    lot=string(data.get('id'),48)
    item=tx.one("SELECT * FROM scma_item WHERE id=?",lot)
    require(item and item['rev']==integer(data.get('rev'),1,10**10),'changed')
    return item


def _assignable(tx):
    return [p for p in tx.rows("""SELECT p.cid AS id,p.name,
            CASE WHEN s.cid IS NULL THEN 'supplies' ELSE 'single' END AS kind
            FROM scma_partner p LEFT JOIN scma_partner_single s ON p.cid=s.cid
            WHERE p.active=1 ORDER BY p.name,p.cid""") if not scm_nonpayment.blocked(tx,p['id'])]


def _check_assignment(tx,lot):
    import scm_partner
    row=tx.one("""SELECT p.cid,c.category FROM scma_partner_lot p
                  LEFT JOIN scma_category c ON c.lot=p.lot WHERE p.lot=?""",lot)
    if row:
        partner=scm_partner.active(tx,row['cid'])
        require(partner and not scm_nonpayment.blocked(tx,row['cid']),'partner_inactive')
        require(row['category']==partner['kind'],'partner_category')


def _assign(tx,data,t,cid):
    """One owner command for unassigned drafts. No public ownership transfers."""
    import scm_partner_stock
    require(data.get('confirm')=='assignPartner','confirm')
    require(data.keys()<={'op','proof','key','confirm','partnerId','items'},'invalid')
    who=data.get('partnerId')
    partner=next((p for p in _assignable(tx) if p['id']==who and who!=cid),None)
    require(partner,'partner_inactive')
    rows=data.get('items')
    require(type(rows) is list and 1<=len(rows)<=50,'invalid')
    lots=[]
    for row in rows:
        require(type(row) is dict and row.keys()<={'id','rev','stockCode'},'invalid')
        item=revision(tx,row)
        lot=item['id']
        require(item['phase']=='draft' and not scm_nonpayment.source(tx,lot)
                and not tx.one('SELECT 1 FROM scma_partner_lot WHERE lot=?',lot)
                and not tx.one('SELECT 1 FROM scma_sale WHERE lot=?',lot),'locked')
        category=tx.one('SELECT category FROM scma_category WHERE lot=?',lot)
        kind=category['category'] if category else scm_categories.infer(item['title'])
        require(partner['kind']==kind,'partner_category')
        if not category:scm_categories.store(tx,lot,kind)
        tx.do('INSERT INTO scma_partner_lot(lot,cid) VALUES(?,?)',lot,who)
        if kind=='single':
            scm_partner_stock.claim_lot(tx,who,lot,row.get('stockCode'))
        else:
            require('stockCode' not in row,'invalid')
        require(tx.do("""UPDATE scma_item SET rev=rev+1,updated=?
                       WHERE id=? AND rev=? AND phase='draft'""",t,lot,item['rev']).rowcount==1,'changed')
        lots.append(lot)
    return lots


def save(db,tx,data,t):
    # Partner linkage always needs a separate verified assignment or a
    # partner-owned create command. Never consume owner fields on a stale edit.
    require(not data.keys() & {'partnerId','partnerName','partnerKind','seller'},'invalid')
    old=revision(tx,data) if data.get('id') else None
    require(not old or old['phase']=='draft','locked')
    title=string(data.get('title'),155)
    description=string(data.get('description',''),2400,True)
    sale_mode=getattr(db,'bid_mode',False)
    opening=integer(data.get('opening'),0 if sale_mode else 1,scm_auctions.LIMIT if sale_mode else 10**9)
    step=scm_auctions.increment(opening) if sale_mode else integer(data.get('step'),1,10**8)
    start,stop=data.get('start'),data.get('stop')
    for stamp in (start,stop):
        if stamp is not None:integer(stamp,1,10**10)
    require(not (start and stop) or stop>start,'time')
    pics=data.get('photos',[])
    require(type(pics) is list and len(pics)<=4,'photo_count')
    known=json.loads(old['photos']) if old else []
    keys=[]
    uploads=[]
    for pic in pics:
        require(type(pic) is str,'photo')
        if pic in known:key=pic
        else:
            raw=safe_jpeg(pic)
            key=hashlib.sha256(raw).hexdigest()
            uploads.append(raw)
        require(key not in keys,'duplicate_photo')
        keys.append(key)
    for raw in uploads:store_photo(db,raw)
    values=(title,description,json.dumps(keys),start,stop,opening,step)
    if old:
        tx.do("UPDATE scma_item SET title=?,description=?,photos=?,start=?,stop=?,opening=?,step=?,rev=rev+1,updated=? WHERE id=?",
              *values,t,old['id'])
        if 'category' in data:scm_categories.store(tx,old['id'],data['category'])
        if sale_mode:
            import scm_partner_stock
            _check_assignment(tx,old['id'])
            scm_partner_stock.check_publish(tx,old['id'])
        if 'specs' in data:set_specs(tx,old['id'],data['specs'])
        return old['id']
    lot='SCM-'+secrets.token_hex(6).upper()
    tx.do("INSERT INTO scma_item VALUES(?,?,?,?,?,?,?,?,'draft',1,?)",lot,*values,t)
    if 'category' in data:scm_categories.store(tx,lot,data['category'])
    if 'specs' in data:set_specs(tx,lot,data['specs'])
    return lot


def ready(engine):
    from scm_ledger import trial
    return bool(engine.db and engine.db.live and not trial() and
                engine.info.get('backup')=='verified' and engine.info.get('audit')=='balanced' and
                engine.info.get('scheduler')=='ready')


def overview(engine):
    db=engine.db
    sale_mode=getattr(db,'bid_mode',False)
    with db.tx() as tx:
        t=db.now()
        db.advance(tx,t)
        out=dict(now=t,items=lots(tx,t,sale_mode),saleMode=sale_mode,
            live=ready(engine) and (not sale_mode or engine.provider is not None),
            hold=0 if sale_mode else HOLD,minimum=0 if sale_mode else 1000000,
            withdrawals=tx.rows("SELECT id,cid,amount,at,status,payout FROM scma_withdrawal ORDER BY CASE WHEN status IN ('pending','approved') THEN 0 ELSE 1 END,at DESC"),
            review=tx.rows("SELECT lot,cid,oid,amount,code,kind,created FROM scma_intent WHERE status='review' ORDER BY created DESC"))
        if sale_mode:
            import scm_dec25
            import scm_box_repeat
            if scm_dec25.available(tx,t):out['dec25']=True
            if scm_box_repeat.available(tx,t):out['repeatBoxes']=True
            out.update(assignablePartners=_assignable(tx),housekeeping=engine.info.get('housekeeping'),maximum=scm_auctions.LIMIT,paymentHours=scm_auctions.PAYMENT_HOURS,phoneMode=scm_phone.mode(),
                       phones=[] if scm_phone.mode()=='contact' else scm_phone.queue(tx,t),
                       smsActive=scm_sms.ready(),smsLimit=scm_sms.daily_limit(),signupState=engine.info.get("store_signup"),
                       bands=(*scm_auctions.BANDS,(scm_auctions.LIMIT+1,scm_auctions.increment(scm_auctions.LIMIT))))
        else:
            out.update(privateQR=tx.one('SELECT status,expires FROM scma_intent WHERE lot=?',PRIVATE),
                       qrTest=qr_summary(tx,t),retailVerified=engine.info.get('qr_metadata')=='verified_retail_receipt')
        return out


def detail(db,data):
    lot=string(data.get('id'),48)
    with db.tx() as tx:
        t=db.now()
        db.advance(tx,t)
        item=next((it for it in lots(tx,t,getattr(db,'bid_mode',False)) if it['id']==lot),None)
        require(item,'missing',404)
        share=tx.one(f"""SELECT i.phase,i.stop,{SHARE_FIELDS} FROM scma_item i
                        JOIN scma_share h ON h.lot=i.id LEFT JOIN scma_sale s ON s.lot=i.id
                        WHERE i.id=?""",lot)
        if share and item['photos']:
            code=_share_code(share,t,getattr(db,'bid_mode',False))
            if code:item['shareCode']=code
        history=tx.rows('SELECT action,at FROM scma_staff_log WHERE subject=? ORDER BY at DESC,rowid DESC LIMIT 30',lot)
        if item.get('sale'):
            item['winnerCart']=bool(item['phase']=='listed' and item['status']=='won' and t<item['deadline']
                                    and scm_auctions.owns_result(item,item['leader']))
            return dict(now=t,item=item,holds=[],bids=scm_auctions.history(tx,lot),orders=[],history=history)
        return dict(now=t,item=item,
            holds=tx.rows('SELECT cid,source,status FROM scma_hold WHERE lot=? ORDER BY cid',lot),
            bids=tx.rows("""SELECT n,cid,price,at FROM scma_bid WHERE lot=?
                         UNION ALL SELECT n,cid,price,at FROM scma_free_bid WHERE lot=? ORDER BY n DESC""",lot,lot),
            orders=tx.rows('SELECT cid,oid,amount,status,kind,created FROM scma_intent WHERE lot=? ORDER BY created DESC',lot),
            history=history)


def payment_detail(engine, data):
    """Read a pending order for the owner without exposing a buyer's receipt link."""
    result=detail(engine.db,data)
    item=result['item']
    if not (item.get('winnerCart') and item.get('checkoutStatus')=='pending' and item.get('orderId')):
        return result
    import scm_winpay as pay
    db,api=engine.db,engine.provider
    lot,oid=item['id'],item['orderId']
    item['receiptCheck']='unverified'
    try:
        with db.tx() as tx:
            q=pay._row(tx,lot)
            require(q and q['state']=='pending' and q['oid']==oid and q['leader']==item['leader']
                    and q['status']=='won' and not q['cleanup'],'changed')
        with api.client() as c:
            o=api.read(c,'orders/'+oid+'.json')['order']
            rows=api.read(c,'orders/'+oid+'/transactions.json')['transactions']
            with db.tx() as tx:
                if pay.evidence(q,oid,o,rows,db.now(),tx=tx)['state']!='pending':
                    return result
            number=str(o.get('order_number') or o.get('name') or '').removeprefix('#')
            if re.fullmatch('[1-9][0-9]{0,17}',number):
                item['orderNumber']=number
            item['receiptCheck']='unavailable'
            pay.receipt_fields(o,rows)
            item['receiptCheck']='unverified'
            if pay.receipt_orders(api,c,q,db)!={oid}:
                return result
        with db.tx() as tx:
            fresh=pay._row(tx,lot)
            if fresh and fresh['state']=='pending' and fresh['oid']==oid and fresh['status']=='won' and db.now()<fresh['deadline']:
                item['receiptCheck']='ready'
    except Exception:
        # A provider timeout must not take the management screen offline.
        pass
    return result


def customer(engine,data):
    cid=canonical_id(data.get('customer'))
    require(cid,'invalid')
    with engine.db.tx() as tx:
        tables=('scma_hold','scma_withdrawal','scma_intent','scma_free_bid')
        if getattr(engine.db,'bid_mode',False):tables+=('scma_sale_offer',)
        require(any(tx.one('SELECT 1 FROM '+table+' WHERE cid=? LIMIT 1',cid)
                for table in tables),'missing',404)
    with engine.provider.client() as c:
        obj=engine.provider.read(c,'customers/'+cid+'.json',fields='id,first_name,last_name,email,phone')['customer']
    require(canonical_id(obj.get('id'))==cid,'account')
    result={k:obj.get(k) or '' for k in ('first_name','last_name','email','phone')}
    if getattr(engine.db,'bid_mode',False):
        with engine.db.tx() as tx:
            import scm_contact
            scm_contact.owner_contact(tx,cid,result)
    return result


def check_product(engine,op,data):
    """Do not hold the ledger write lock during Sapo network calls."""
    from scm_ops import inspect_item
    from scm_hold import SKU
    db=engine.db
    require(ready(engine),'offline')
    if op=='exercise':
        if data.get('amount')==HOLD:
            require(engine.info.get('qr_checkout')=='ready','offline')
            preflight(engine)
        return None
    if op=='openPilot' or (op=='publish' and engine.info.get('qr_checkout')):
        preflight(engine)
        return None
    if op=='publish':
        require(inspect_item(engine.provider,'100742234',SKU,HOLD,True)==db.variant,'hold_setup')
        return None
    lot=string(data.get('id'),48)
    with db.tx() as tx:
        l=tx.one("SELECT * FROM scma_lot WHERE id=? AND status='won' AND paid=0 AND variant IS NULL",lot)
        require(l and l['due']==data.get('due'),'changed')
    sku='SCMA-WIN-'+lot.upper()
    return (inspect_item(engine.provider,data.get('product'),sku,l['due']),sku)


def write(engine,tx,data,t,op,checked,cid):
    db=engine.db
    sale_mode=getattr(db,'bid_mode',False)
    if op=='save':
        return save(db,tx,data,t)
    if op=='exercise':
        return scm_exercise.start(engine,tx,data,t,cid)
    if op=='openPilot':
        require(ready(engine) and engine.info.get('qr_checkout')=='ready','offline')
        return launch(db,tx,data,t)
    id_=string(data.get('id'),48)
    require(data.get('confirm')==op,'confirm')
    if op in UNPAID_ACTIONS:
        require(sale_mode and ready(engine) and engine.provider is not None,'offline')
        return scm_nonpayment.apply(tx,data,t,op,checked,cid)
    if op in ('approved','rejected','sent'):
        w=tx.one('SELECT * FROM scma_withdrawal WHERE id=?',id_)
        require(w and w['amount']==integer(data.get('amount'),1,10**10) and
                w['cid']==data.get('customer') and w['status']==data.get('status'),'changed')
        payout=None
        if op=='sent':
            payout=string(data.get('receipt'),80)
            require(not tx.one("SELECT id FROM scma_withdrawal WHERE payout=?",payout),'duplicate')
        db.resolve(tx,w,op,t,payout)
    elif op=='finishSale':
        require(sale_mode and ready(engine) and engine.provider is not None,'offline')
        scm_auctions.finish(tx,revision(tx,data),data,t)
    elif op=='collected':
        import scm_winpay
        winner=tx.one("SELECT leader FROM scma_sale WHERE lot=? AND status='paid'",id_)
        require(winner and winner['leader']==data.get('customer'),'changed')
        payment=scm_winpay.admin(tx,id_)
        require(payment.get('fulfillment')=='stack' and payment.get('checkoutStatus')=='paid' and
                not payment.get('collectedAt') and
                payment.get('orderId') and payment['orderId']==data.get('orderId'),'changed')
        from scm_shipping import locked
        for item in tx.rows("SELECT token FROM scma_partner_stack WHERE lot=?",id_):
            require(not locked(tx,'k'+item['token'],t),'ship_busy')
        scm_winpay.collected(tx,id_,t)
    elif op=='cancel' and sale_mode and tx.one("SELECT lot FROM scma_sale WHERE lot=?",id_):
        scm_auctions.cancel(tx,id_,data.get('bids'),data.get('participants'),t)
    elif op=='cancel':
        l=tx.one("SELECT * FROM scma_lot WHERE id=? AND status='open'",id_)
        count=scm_exercise.people(tx,id_)
        require(l and l['stop']>t and l['bids']==data.get('bids') and count==data.get('participants'),'changed')
        db.settle(tx,l,t,True)
    elif op=='invoice':
        require(ready(engine) and checked,'offline')
        vid,sku=checked
        require(not tx.one("SELECT code FROM scma_intent WHERE lot=? AND kind='balance'",id_),'payment_started')
        require(not tx.one("SELECT id FROM scma_lot WHERE variant=?",vid),'already_used')
        require(tx.do("UPDATE scma_lot SET variant=?,sku=? WHERE id=? AND status='won' AND paid=0 AND variant IS NULL AND due=?",
                      vid,sku,id_,data['due']).rowcount==1,'changed')
    else:
        transitions={'preview':(('draft',),'preview'),'hide':(('preview',),'draft'),
                     'publish':(('draft','preview'),'listed'),'archive':(('draft',),'archived'),
                     'publishSale':(('draft','preview'),'listed'),
                     'publishNow':(('draft','preview'),'listed'),
                     'restore':(('archived',),'draft')}
        require(op in transitions,'invalid')
        item=revision(tx,data)
        phases,phase=transitions[op]
        require(item['phase'] in phases,'locked')
        if op in ('preview','publish','publishSale','publishNow'):
            import scm_partner_stock
            _check_assignment(tx,id_)
            scm_partner_stock.check_publish(tx,id_)
            if sale_mode and scm_nonpayment.source(tx,id_):
                require(checked==id_,'review')
                scm_nonpayment.check_source(tx,id_)
            pics=json.loads(item['photos'])
            paths=[folder(db)/(p+'.jpg') for p in pics]
            require(paths and all(p.is_file() and not p.is_symlink() for p in paths),'photo_required')
            require(not item['stop'] or item['stop']>t,'time')
        if op in ('publishSale','publishNow'):
            require(ready(engine) and engine.provider is not None,'offline')
            if op=='publishNow':
                # An explicit owner confirmation opens a missed or unscheduled
                # start at server time. Never backdate, extend the close or
                # silently turn an old scheduling request into immediate sale.
                require((item['start'] is None or item['start']<=t)
                        and item['stop'] and item['stop']>t,'time')
                require(tx.do('UPDATE scma_item SET start=? WHERE id=? AND rev=?',
                              t,id_,item['rev']).rowcount==1,'changed')
                item['start']=t
            scm_auctions.publish(tx,item,t)
        elif op=='publish':
            require(ready(engine),'offline')
            require(item['start'] and item['stop'] and item['start']>=t,'time')
            require(item['opening']>=1000000,'minimum')
            db.schedule_in(tx,id_,item['title'],photo_url(id_,pics[0]),item['start'],item['stop'],
                           item['opening'],item['step'],local=True)
        tx.do('UPDATE scma_item SET phase=?,rev=rev+1,updated=? WHERE id=?',phase,t,id_)
    return id_


def mutate(engine,cid,data):
    from scm_ledger import trial
    require(not trial(),'offline')
    db=engine.db
    op=data['op']
    if getattr(db,'bid_mode',False):
        require(op not in LEGACY_STARTS,'offline')
    else:
        require(op not in ('publishSale','publishNow','finishSale','collected',*UNPAID_ACTIONS),'offline')
    key=string(data.get('key'),64)
    require(re.fullmatch('[a-f0-9-]{32,64}',key),'invalid')
    content={k:v for k,v in data.items() if k!='proof'}
    digest=hashlib.sha256(json.dumps(content,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    def previous(tx):
        old=tx.one("SELECT * FROM scma_staff_log WHERE opid=?",key)
        if old:
            require(old['cid']==cid and old['digest']==digest,'duplicate')
            return {'id':old['subject'],'saved':True}
    if op=='publishDec25':
        import scm_dec25
        return scm_dec25.publish(engine,cid,data,previous,digest)
    if op=='publishBoxSet':
        import scm_box_repeat
        return scm_box_repeat.publish(engine,cid,data,previous,digest)
    if op=='publishSlabs':
        import scm_slab_relist
        return scm_slab_relist.publish(engine,cid,data,previous,digest)
    if op in scm_review.DECISIONS:
        require(getattr(db,'bid_mode',False) and ready(engine) and engine.provider is not None,'offline')
        return scm_review.decide(engine,cid,data,previous,digest)
    checked=None
    if op in ('publish','invoice','openPilot','exercise'):
        with db.tx() as tx:
            old=previous(tx)
            if old:return old
        checked=check_product(engine,op,data)
    elif getattr(db,'bid_mode',False) and op in ('preview','publishNow','publishSale',*UNPAID_ACTIONS):
        require(string(data.get('id'),48)==data['id'],'invalid')
        if op in UNPAID_ACTIONS:
            require(ready(engine) and engine.provider is not None,'offline')
        checked=scm_nonpayment.preflight(engine,data,op,previous)
    with db.tx() as tx:
        old=previous(tx)
        if old:return old
        t=db.now()
        db.advance(tx,t)
        if op=='assignPartner':
            require(getattr(db,'bid_mode',False),'offline')
            subjects=_assign(tx,data,t,cid)
            for n,lot in enumerate(subjects[1:],1):
                tx.do('INSERT INTO scma_staff_log VALUES(?,?,?,?,?,?)',key+'/'+str(n),cid,digest,t,op,lot)
            subject=subjects[0]
        else:
            subject=write(engine,tx,data,t,op,checked,cid)
        tx.do('INSERT INTO scma_staff_log VALUES(?,?,?,?,?,?)',key,cid,digest,t,op,subject)
        return {'id':subject,'saved':True}


def handle(secret,engine,info,data):
    require(type(data) is dict,'invalid',400)
    cid=verify(data.get('proof'),secret,time.time(),info)
    require(is_manager(secret,cid),'forbidden',403)
    require(engine.ready() and getattr(engine.db,'desk',False),'storage',503)
    throttle('desk:'+cid,160)
    op=data.get('op')
    require(type(op) is str,'invalid')
    if getattr(engine.db,'bid_mode',False):require(op not in LEGACY_STARTS,'offline')
    if op in ('cardOrders','setCardOrdered'):
        import scm_card_orders
        throttle('card-orders:'+cid,40)
        return scm_card_orders.handle(engine,data)
    if op=='mcp':
        require(getattr(engine,'mcp_gateway',None),'offline',503)
        return engine.mcp_gateway.owner(cid,data)
    if op=='overview':
        result=overview(engine)
        info['desk_verified']=True
        return result
    if op=='detail':return payment_detail(engine,data)
    if op=='previewDec25':
        import scm_dec25
        return scm_dec25.preview(engine,cid)
    if op=='previewBoxSet':
        import scm_box_repeat
        return scm_box_repeat.preview(engine,cid)
    if op=='previewSlabs':
        import scm_slab_relist
        return scm_slab_relist.preview(engine,cid,data)
    if op=='reviewWinner':
        require(getattr(engine.db,'bid_mode',False) and ready(engine) and engine.provider is not None,'offline')
        throttle('review-winner:'+cid,30)
        return scm_review.preview(engine,cid,data)
    if op=='phoneIssue':
        require(getattr(engine.db,'bid_mode',False),'offline')
        throttle('phone-issue:'+cid,20)
        return scm_phone.issue(engine.db,secret,cid,data)
    if op=='checkPhotos':
        throttle('photo-test:'+cid,12)
        return check_photos(engine.db,data.get('photos'))
    if op=='photo':
        raw=photo_bytes(engine.db,data.get('id'),data.get('photo'),False)
        return {'image':base64.b64encode(raw).decode('ascii')}
    if op=='customer':
        throttle('lookup:'+cid,25)
        return customer(engine,data)
    if op=='qrCheck':
        from scm_qr import sample
        throttle('qr-check:'+cid,5)
        report=sample(engine.provider,string(data.get('number',''),25,True),True)
        if report.get('status')=='matched':engine.info['qr_metadata']='verified_retail_receipt'
        return report
    if op=='testQr':
        from scm_qr_trial import start
        throttle('qr-test:'+cid,3)
        return start(engine,cid,data)
    if op=='privateQR':
        throttle('qr-self:'+cid,3)
        return scm_checkout.private_ticket(engine,cid,data)
    throttle('edit:'+cid,30)
    return mutate(engine,cid,data)


def install(mcp,secret,engine,info):
    info['manager_configured']=bool(re.fullmatch('[a-f0-9]{24}',os.getenv('SCM_AUCTION_OWNER_REF','')))
    common={'Cache-Control':'private, no-store, max-age=0','Vary':'Origin',
            'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'}
    headers={**common,'Access-Control-Allow-Origin':HOST,'Access-Control-Allow-Methods':'POST, OPTIONS',
             'Access-Control-Allow-Headers':'content-type','Access-Control-Max-Age':'120'}
    js=(ROOT/'auction'/'desk.js').read_text(encoding='utf-8')
    css=(ROOT/'auction'/'desk.css').read_text(encoding='utf-8')
    bundle=js.replace('__SCM_CSS__',json.dumps(css,ensure_ascii=False))

    import scm_partner
    partner_bundle=("const jpeg='data:image/jpeg;base64,';\n"+
                    js[js.index('function readBlob('):js.index('export async function mount')]+
                    (ROOT/'auction'/'partner.js').read_text(encoding='utf-8').replace('__PARTNER_CSS__',
                    json.dumps((ROOT/'auction'/'partner.css').read_text(encoding='utf-8'),ensure_ascii=False)))

    batch_bundle=(ROOT/'auction'/'batch.js').read_text(encoding='utf-8').replace(
        '__BATCH_CSS__',json.dumps((ROOT/'auction'/'batch.css').read_text(encoding='utf-8'),ensure_ascii=False))

    @mcp.custom_route('/scm/auction/batch.js',methods=['GET'])
    async def batch_script(request):
        return Response(batch_bundle,headers={**common,'Access-Control-Allow-Origin':HOST},media_type='text/javascript')

    @mcp.custom_route('/scm/auction/dialogs.js',methods=['GET'])
    async def optional_dialogs(request):
        return Response((ROOT/'auction'/'dialogs.js').read_bytes(),headers={**common,'Access-Control-Allow-Origin':HOST},media_type='text/javascript')

    @mcp.custom_route('/scm/auction/english.js',methods=['GET'])
    async def english_script(request):
        return Response((ROOT/'auction'/'english.js').read_bytes(),headers={**common,'Access-Control-Allow-Origin':HOST},media_type='text/javascript')

    @mcp.custom_route('/scm/auction/partner.js',methods=['GET'])
    async def partner_script(request):
        return Response(partner_bundle,headers={**common,'Access-Control-Allow-Origin':HOST},media_type='text/javascript')

    @mcp.custom_route('/scm/auction/partner/rating/{token}',methods=['GET'])
    async def public_seller_score(request):
        # Retired legacy links cannot be used to correlate stock by a seller's ratings.
        return JSONResponse({},status_code=404,headers={**common,'Access-Control-Allow-Origin':HOST})

    @mcp.custom_route('/scm/auction/compact.js',methods=['GET'])
    async def compact_script(request):
        from scm_portal import compact_js
        return Response(compact_js(),headers={**common,'Access-Control-Allow-Origin':HOST},media_type='text/javascript')

    @mcp.custom_route('/scm/auction/practice.js',methods=['GET'])
    async def practice_script(request):
        from scm_portal import sandbox_js
        return Response(sandbox_js(),headers={**common,'Access-Control-Allow-Origin':HOST},media_type='text/javascript')

    @mcp.custom_route('/scm/auction/card-crop.js',methods=['GET'])
    async def owner_crop_script(request):
        return Response((ROOT/'auction'/'card-crop.js').read_bytes(),headers={**common,'Access-Control-Allow-Origin':HOST},media_type='text/javascript')

    @mcp.custom_route('/scm/auction/card-orders.js',methods=['GET'])
    async def owner_card_orders_script(request):
        return Response((ROOT/'auction'/'card-orders.js').read_bytes(),headers={**common,'Access-Control-Allow-Origin':HOST},media_type='text/javascript')

    @mcp.custom_route('/scm/auction/mcp.js',methods=['GET'])
    async def owner_mcp_script(request):
        return Response((ROOT/'auction'/'mcp.js').read_bytes(),headers={**common,'Access-Control-Allow-Origin':HOST},media_type='text/javascript')

    @mcp.custom_route('/scm/auction/desk.js',methods=['GET'])
    async def script(request):
        return Response(bundle,headers={**common,'Access-Control-Allow-Origin':HOST},media_type='text/javascript')

    @mcp.custom_route('/scm/auction/import-photo/{ticket}/{key}.jpg',methods=['GET','HEAD'])
    async def import_photo(request):
        from scm_partner_catalog import transfer_photo
        raw=transfer_photo(request.path_params['ticket'],request.path_params['key'])
        if raw is None:
            return Response(status_code=404,headers=common)
        return Response(raw,media_type='image/jpeg',headers={
            **common,'Content-Security-Policy':"default-src 'none'",'X-Robots-Tag':'noindex, nofollow, noarchive'})

    @mcp.custom_route('/scm/auction/media/{lot}/{key}.jpg',methods=['GET'])
    async def image(request):
        try:
            args=request.path_params
            raw=await run_in_threadpool(photo_bytes,engine.db,args['lot'],args['key'],True)
            return Response(raw,headers={**common,'Content-Security-Policy':"default-src 'none'"},media_type='image/jpeg')
        except Exception:
            return Response(status_code=404,headers=common)

    @mcp.custom_route('/scm/auction/share/{code}.jpg',methods=['GET','HEAD'])
    async def cover(request):
        try:
            code=request.path_params['code']
            if code=='store':
                raw=await run_in_threadpool((ROOT/'auction'/'share.jpg').read_bytes)
            else:
                raw=await run_in_threadpool(public_cover,engine.db,code)
            return Response(raw,headers={'Cache-Control':'public, max-age=120',
                          'X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'none'"},
                          media_type='image/jpeg')
        except Exception:
            return Response(status_code=404,headers=common)

    @mcp.custom_route('/scm/auction/desk',methods=['POST','OPTIONS'])
    async def staff_api(request):
        return await guarded_api(request,handle)

    @mcp.custom_route('/scm/auction/partner',methods=['POST','OPTIONS'])
    async def partner_api(request):
        return await guarded_api(request,scm_partner.handle)

    import scm_shipping
    shipping_bundle=(ROOT/'auction'/'shipping.js').read_text(encoding='utf-8').replace(
        '__SHIPPING_CSS__',json.dumps((ROOT/'auction'/'shipping.css').read_text(encoding='utf-8'),ensure_ascii=False))

    @mcp.custom_route('/scm/auction/shipping',methods=['POST','OPTIONS'])
    async def shipping_api(request):
        return await guarded_api(request,scm_shipping.handle)

    @mcp.custom_route('/scm/auction/shipping.js',methods=['GET'])
    async def shipping_script(request):
        return Response(shipping_bundle,headers={**common,'Access-Control-Allow-Origin':HOST},media_type='text/javascript')

    @mcp.custom_route('/scm/auction/spx/redeem',methods=['POST'])
    async def spx_capability(request):
        # Only the extension worker needs access to this one-time exchange.
        # No credentialed requests or cross-origin website access.
        if not re.fullmatch('chrome-extension://[a-p]{32}',request.headers.get('origin','')):
            return Response(status_code=403,headers=common)
        try:
            import scm_spx
            size=request.headers.get('content-length','')
            require(size.isdecimal() and 0<int(size)<=320 and request.headers.get('content-type')=='application/json','invalid',400)
            payload=await request.json()
            value=await run_in_threadpool(scm_spx.redeem,secret,engine,payload)
            return JSONResponse(value,headers=common)
        except Stop as exc:
            return JSONResponse({'error':exc.reason},status_code=exc.status,headers=common)
        except Exception:
            return Response(status_code=409,headers=common)

    @mcp.custom_route('/scm/auction/shipping-helper.zip',methods=['GET'])
    async def shipping_helper(request):
        import io,zipfile
        buff=io.BytesIO()
        with zipfile.ZipFile(buff,'w',zipfile.ZIP_DEFLATED) as z:
            for name in ('manifest.json','discount.js','assistant.js','bridge.js','worker.js','sapo.js','README.md'):
                z.write(ROOT/'shipping-helper'/name,name)
        return Response(buff.getvalue(),headers={**common,'Content-Disposition':'attachment; filename="SCM-SPX.zip"'},
                        media_type='application/zip')

    async def guarded_api(request,handler):
        if request.headers.get('origin')!=HOST:return Response(status_code=403,headers=common)
        if request.method=='OPTIONS':return Response(status_code=204,headers=headers)
        try:
            require(request.headers.get('content-type','').split(';')[0].strip().lower()=='application/json','invalid',415)
            size=request.headers.get('content-length','0')
            limit=230000 if handler is scm_shipping.handle else MAX_BODY
            require(size.isdecimal() and int(size)<=limit,'photo_total',413)
            buf=bytearray()
            async for chunk in request.stream():
                require(len(buf)+len(chunk)<=limit,'photo_total',413)
                buf.extend(chunk)
            try:data=json.loads(buf)
            except (UnicodeError,ValueError,RecursionError):raise Stop('invalid',400)
            if handler is scm_shipping.handle and int(size)>4096:
                require(type(data) is dict and (data.get('op')=='saveParcelPhoto' or
                     data.get('op')=='directSPX' and len(buf)<=12288),'photo_total',413)
            result=await run_in_threadpool(handler,secret,engine,info,data)
            return JSONResponse(result,headers=headers)
        except Stop as exc:
            return JSONResponse({'error':exc.reason},status_code=exc.status,headers=headers)
        except sqlite3.IntegrityError:
            return JSONResponse({'error':'changed'},status_code=409,headers=headers)
        except Exception:
            return JSONResponse({'error':'service'},status_code=503,headers=headers)
