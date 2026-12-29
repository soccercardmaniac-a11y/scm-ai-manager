"""Owner desk only. Move unpaid SCM slabs into private Buy Now drafts.

A signed-in owner reviews a snapshot, then confirms the payment check. The
old sale, its seller and its payment evidence are never reassigned. No
auction, public price or Sapo listing is created by this command.
"""
from collections import Counter
import hashlib
import json
import re

import scm_categories
import scm_desk as desk
from scm_identity import Stop, require
from scm_mcp_catalog import _photo_keys
import scm_nonpayment as unpaid
import scm_partner as partner
import scm_partner_stock as stock
import scm_stock_drafts as drafts


_GRADE = re.compile(
    r'\b(?:SCM|PSA|BGS|SGC|CGC|CSG|TAG|HGA|BVG)\s*(?:grade\s*)?'
    r'(?:10(?:[.,]0)?|[1-9](?:[.,][05])?)\b(?![.,]\d)', re.I)
_SKIP = {
    'review': 'Chờ đối soát thanh toán của phiên này hoặc phiên gốc.',
    'changed': 'Dữ liệu phiên đã thay đổi, cần kiểm tra lại.',
    'stock_conflict': 'Trùng hàng đang được giữ trong kho đối tác.',
    'photo_required': 'Ảnh gốc bị thiếu hoặc không còn nguyên vẹn.',
    'photo': 'Ảnh gốc không hợp lệ.',
    'stock_code': 'Mã kho không hợp lệ.',
    'foreign': 'Phiên gốc đã thuộc kho đối tác.',
}


def _slab(item):
    title=item['title']
    if item['category'] not in (None,'single'):
        return False
    # A box may advertise a graded pull. Such a title can match the generic
    # "single" category inference before the word "box" is considered.
    if (scm_categories.infer(title) in ('supplies','box','pack') or
            re.search(r'\b(?:box(?:es)?|packs?|slabay|holders?|hộp|gói)\b',title,re.I)):
        return False
    if _GRADE.search(title) or re.search(r'\b(?:slab|graded)\b',title,re.I):
        return True
    specs=json.loads(item['specs'] or '{}')
    return item['category']=='single' and specs.get('graded')==1 and not specs.get('packs')


def _fingerprints(item):
    yield ('title',stock._key(item['title']))
    for key in set(json.loads(item['photos'])):
        yield ('photo',key)


def _proof(tx,lot):
    # Do not include the poller's volatile "checked" timestamp. A replacement
    # checkout or newly voided order, however, requires a new owner preview.
    pay=tx.one("""SELECT cid,sku,started,pid,variant,until_ts,state FROM scma_winpay
                  WHERE lot=?""",lot)
    voids=tx.rows('SELECT oid,at FROM scma_void_order WHERE lot=? ORDER BY oid',lot)
    return pay,voids


def _plan(engine,tx,cid,data):
    db=engine.db
    require(db.bid_mode and desk.ready(engine) and engine.provider is not None,'offline')
    who=data.get('partnerId')
    seller=partner._delegate(tx,cid,who)
    require(seller['kind']=='single','partner_category')
    t=db.now()
    db.advance(tx,t)
    # A previously relisted parent is represented by its child, never by
    # two competing copies. Protect other live, paid and reserved inventory.
    items=tx.rows("""SELECT i.id,i.title,i.rev,i.photos,i.description,i.phase,
               s.status,s.stop,s.leader,s.price,s.deadline,k.category,d.specs,
               p.cid AS seller,r.child
            FROM scma_item i LEFT JOIN scma_sale s ON i.id=s.lot
            LEFT JOIN scma_partner_lot p ON p.lot=i.id
            LEFT JOIN scma_category k ON k.lot=i.id
            LEFT JOIN scma_specs d ON d.lot=i.id
            LEFT JOIN scma_relist r ON r.source=i.id
            WHERE i.phase IN ('draft','preview') OR s.status IN ('open','won','paid','expired')
            ORDER BY s.stop,i.id""")
    held=Counter(key for item in items if not item['child'] for key in _fingerprints(item))
    rows,skipped,inputs=[],[],{}
    for item in items:
        if item['status'] not in ('won','expired') or not item['leader'] or not _slab(item):
            continue
        lot,title=item['id'],item['title']
        reason=None
        if item['child']:
            reason='Đã đăng lại ở phiên '+item['child']+'.'
        elif drafts.has_source(tx,lot):
            reason='Đã chuyển vào kho sản phẩm mua ngay.'
        elif item['seller']:
            reason='Phiên đã thuộc kho đối tác.'
        elif item['status']!='expired' or item['deadline']>t:
            reason='Vẫn còn hạn thanh toán.'
        elif any(held[k]>1 for k in _fingerprints(item)):
            reason='Trùng tên hoặc ảnh với phiên khác đang giữ hàng.'
        if reason:
            skipped.append(dict(id=lot,title=title,reason=reason))
            continue
        cmd=dict(id=lot,confirm='relist',checkedPayment=True,customer=item['leader'],
                 rev=item['rev'],price=item['price'],deadline=item['deadline'],
                 banApplies=unpaid._eligible(tx,lot,item['leader']))
        try:
            target=unpaid._target(tx,cmd,t,'relist')
            ancestors=list(unpaid._sources(tx,lot))
            for case in ancestors:
                require(not tx.one('SELECT 1 FROM scma_partner_lot WHERE lot=?',case['lot']),'foreign')
            photos=_photo_keys(db,item)
            code=stock.code(ancestors[-1]['lot'] if ancestors else lot)
            stock._check(tx,who,code,title,photos)
        except Stop as exc:
            if exc.reason not in _SKIP:raise
            skipped.append(dict(id=lot,title=title,reason=_SKIP[exc.reason]))
            continue
        rows.append(dict(id=lot,title=title,stockCode=code))
        inputs[lot]=dict(item=item,cmd=cmd,evidence=target['evidence'],newCase=target['new_case'],
                         ancestors=ancestors,proofs=[_proof(tx,r['lot']) for r in [target,*ancestors]])
    sheet=dict(partnerId=who,partnerName=seller['name'],rows=rows,skipped=skipped)
    sheet['token']=hashlib.sha256(json.dumps([cid,sheet,inputs],sort_keys=True).encode()).hexdigest()
    return sheet,inputs


def preview(engine,cid,data):
    require(data.keys()<={'op','proof','partnerId'},'invalid')
    with engine.db.tx() as tx:
        return _plan(engine,tx,cid,data)[0]


def publish(engine,cid,data,previous,digest):
    require(data.keys()<={'op','proof','key','confirm','partnerId','checkedPayment','noBan','token'},'invalid')
    require(data.get('confirm')=='publishSlabs' and data.get('checkedPayment') is True
            and data.get('noBan') is True and type(data.get('token')) is str,'confirm')
    db=engine.db
    key=data['key']

    def replay(tx):
        result=previous(tx)
        if result:
            log=tx.rows("""SELECT subject FROM scma_staff_log WHERE cid=? AND digest=?
                        AND action='publishSlabs' AND (opid=? OR opid LIKE ?)
                        ORDER BY length(opid),opid""",cid,digest,key,key+'/%')
            return dict(result,ids=[r['subject'] for r in log])

    def reviewed(tx):
        sheet,inputs=_plan(engine,tx,cid,data)
        require(sheet['rows'] and sheet['token']==data['token'],'changed')
        return sheet,inputs

    with db.tx() as tx:
        retry=replay(tx)
        if retry:return retry
        sheet,inputs=reviewed(tx)
    # No network under a ledger lock. Ordinary relist checks cover the latest
    # checkout. The publish check also visits every earlier closed checkout.
    checked={}
    for lot,src in inputs.items():
        checks=[]
        if src['ancestors']:
            checks.append(('publishSale',dict(id=lot,confirm='publishSale')))
        checks.append(('relist',src['cmd']))
        for op,cmd in checks:
            checked[lot]=unpaid.preflight(engine,cmd,op,previous)
            if checked[lot]!=lot:
                with db.tx() as tx:
                    retry=replay(tx)
                    if retry:return retry
                raise Stop('changed')

    with db.tx() as tx:
        retry=replay(tx)
        if retry:return retry
        sheet,inputs=reviewed(tx)
        t=db.now()
        ids=[]
        for n,row in enumerate(sheet['rows']):
            src=row['id']
            require(checked[src]==src,'changed')
            target=unpaid._target(tx,inputs[src]['cmd'],t,'relist')
            # unpaid.apply('relist') would create another auction. Record only
            # the same immutable nonpayment evidence, explicitly without a ban.
            if target['new_case']:
                tx.do("""INSERT INTO scma_unpaid(lot,cid,manager,at,deadline,price,banned,evidence)
                      VALUES(?,?,?,?,?,?,0,?)""",src,target['leader'],cid,t,target['deadline'],
                      target['price'],target['evidence'])
            item={k:inputs[src]['item'][k] for k in ('id','title','description','photos','specs','category')}
            draft=drafts.import_slab(tx,sheet['partnerId'],item,row['stockCode'],t)
            opid=key+'/'+str(n) if n else key
            tx.do('INSERT INTO scma_staff_log VALUES(?,?,?,?,?,?)',opid,cid,digest,t,'publishSlabs',draft)
            ids.append(draft)
        return dict(saved=True,id=ids[0],ids=ids)
