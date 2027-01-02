"""Private collections and grading enquiries. No fee, sale, hold or shipment actions."""
import json
import re
import secrets

from scm_identity import require
from scm_evidence import canonical_id, vnd
import scm_partner_stack as stack
import scm_shipping_orders as feed
import scm_winpay

SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_collection_card(
 cid TEXT NOT NULL, id TEXT NOT NULL, name TEXT NOT NULL, detail TEXT NOT NULL,
 qty INTEGER NOT NULL CHECK(qty BETWEEN 1 AND 999), price BIGINT, acquired BIGINT NOT NULL,
 image TEXT NOT NULL, source TEXT, rev INTEGER NOT NULL, PRIMARY KEY(cid,id),
 UNIQUE(cid,source));
CREATE TABLE IF NOT EXISTS scma_vault_enquiry(
 id TEXT PRIMARY KEY, cid TEXT NOT NULL, token TEXT NOT NULL, pos INTEGER NOT NULL,
 stage TEXT NOT NULL CHECK(stage IN ('asked','seen','closed','declined','cancelled')),
 created INTEGER NOT NULL, updated INTEGER NOT NULL, UNIQUE(cid,token,pos));
CREATE INDEX IF NOT EXISTS scma_enquiry_inbox ON scma_vault_enquiry(stage,updated);
"""
_ID = re.compile(r'[a-f0-9]{32}')
_DEST = '/account#scm-vault'
_LABEL = {'asked':'Đã gửi yêu cầu', 'seen':'SCM đã tiếp nhận', 'closed':'Đã tư vấn',
          'declined':'Chưa thể tiếp nhận', 'cancelled':'Đã hủy yêu cầu'}


def _key(value):
    require(type(value) is str and _ID.fullmatch(value))
    return value


def _fields(data,*names):
    require(set(data)=={'op',*names}, 'invalid',400)


def _text(value,n):
    require(type(value) is str and len(value)<=n and not re.search(r'[<>\x00-\x1f\ud800-\udfff]',value))
    return ' '.join(value.split())


def _manual(tx,cid,data,now):
    edit=data['op']=='vaultEdit'
    _fields(data,'name','detail','quantity','price',*(['id','rev'] if edit else ['id']))
    name=_text(data['name'],240)
    detail=_text(data['detail'],180)
    quantity,price=data['quantity'],data['price']
    require(name and type(quantity) is int and 1<=quantity<=999)
    require(price is None or (type(price) is int and 0<=price<=10**12))
    key=_key(data['id'])
    if edit:
        require(type(data['rev']) is int and 1<=data['rev']<=2**31)
        require(tx.do("""UPDATE scma_collection_card SET name=?,detail=?,qty=?,price=?,rev=rev+1
                     WHERE cid=? AND id=? AND rev=?""",name,detail,quantity,price,cid,key,data['rev']).rowcount==1,'changed')
    else:
        _quota(tx,cid)
        require(tx.do("""INSERT OR IGNORE INTO scma_collection_card
                   (cid,id,name,detail,qty,price,acquired,image,source,rev) VALUES(?,?,?,?,?,?,?,'',NULL,1)""",
                   cid,key,name,detail,quantity,price,now).rowcount==1,'changed')
    return dict(saved=True)


def _quota(tx,cid):
    require(tx.one('SELECT COUNT(*) AS n FROM scma_collection_card WHERE cid=?',cid)['n']<3000,'limit')


def _extras(api,pictures,groups):
    # One bounded read per resource for this customer's rows only. Display data
    # never grant permissions. Skip ambiguous matches and unattributed discounts.
    from scm_ny_stack import is_gift
    ids={scm_winpay.provider_id(r['oid']) for r,_ in groups if not is_gift(r['oid'])}
    if not ids:return
    remote=feed._batch(api,'orders',sorted(ids),'id,customer_id,customer,line_items,currency,financial_status,total_discounts,cancelled_on,refunds,source_name,test')
    # Supply empty placeholders for missing rows so Pictures.attach will not
    # issue another lookup if the optional request timed out.
    safe={oid:dict(id=oid) for oid in ids}
    for r,items in groups:
        oid=scm_winpay.provider_id(r['oid'])
        order=remote.get(oid)
        if not (order and stack.buyer(order)==r['customer'] and canonical_id(order.get('id'))==oid
                and order.get('currency')=='VND' and order.get('financial_status')=='paid'
                and not order.get('test') and order.get('source_name')=='web'
                and 'cancelled_on' in order and not order['cancelled_on'] and not order.get('refunds')):
            continue
        safe[oid]=order
        wins=pictures.wins.get((oid,r['customer']),{})
        sources=list(pictures._sources(order,wins,r['origin'],r['seller']))
        for line in items:
            key=(line['name'],line['variant'],line['quantity'])
            match=[s for s in sources if s and s[0]==key]
            if len(match)!=1 or not match[0][3]:continue
            pid,vid=match[0][2:]
            found=[x for x in order['line_items'] if isinstance(x,dict) and canonical_id(x.get('variant_id'))==vid]
            if len(found)!=1:continue
            src=found[0]
            if canonical_id(src.get('product_id'))!=pid:continue
            gross,off,total=vnd(src.get('price')),vnd(src.get('total_discount',0)),vnd(order.get('total_discounts'))
            q=line['quantity']
            # Never display list price as amount paid on an ambiguous offer.
            if gross>=0 and total>=0 and q>0 and off>=0:
                if len(order['line_items'])==1 and off in (0,total):off=total
                if (off==total or (off>0 and sum(vnd(x.get('total_discount')) for x in order['line_items']
                    if isinstance(x,dict))==total)) and off<=gross*q and off%q==0:
                    line['price']=gross-off//q
            line['preorder']=bool(re.match('^SCM-(M4|R7)-',str(src.get('sku') or '')) or
                                  'đặt trước' in line['variant'].casefold())
    pictures.attach(api,list(safe.values()))


def _blocked(tx,r,now):
    from scm_shipping import locked
    return bool(r['state']!='kept' or stack.reserved(tx,r) or locked(tx,'k'+r['token'],now)
                or tx.one('SELECT 1 FROM scma_shipping_refunded WHERE oid=?',scm_winpay.provider_id(r['oid'])))


def _eligible(line):
    from scm_categories import infer
    return line['quantity']==1 and infer(line['name']) not in ('box','pack','supplies') and not re.search(
        r'\b(box|packs?|slabay|toploader|magnetic|sleeves?|hộp|bịch|gói|chân đế|phụ kiện)\b',
        line['name']+' '+line['variant'],re.I)


def _source(row,pos):
    # Pickup requests rotate the public token. A personal copy belongs to
    # the immutable receipt line, and its internal seller key stays private.
    return json.dumps([row['seller'],row['oid'],row['origin'],pos])


def _view(engine,cid,page,owner):
    db=engine.db
    if page==1 and engine.provider and hasattr(engine.provider,'client'):
        # Same throttled discovery as the existing Keep Stack panel.
        stack.discover_mine(engine,cid)
    pictures=feed.Pictures()
    groups=[]
    with db.tx() as tx:
        now=db.now()
        snapshot=stack._list(tx,cid,False,dict(op='myStack',page=page))
        result=dict(owner=owner,more=snapshot['more'],page=page,items=[])
        copied={r['source'] for r in tx.rows("SELECT source FROM scma_collection_card WHERE cid=? AND source IS NOT NULL",cid)}
        if page==1:
            result['cards']=tx.rows("""SELECT id,name,detail,qty AS quantity,price,acquired AS created,
                image,rev FROM scma_collection_card WHERE cid=? ORDER BY acquired DESC,id""",cid)
        for row in snapshot['rows']:
            r=tx.one("SELECT * FROM scma_partner_stack WHERE token=? AND customer=? AND valid=1",row['id'],cid)
            if not r:continue
            lines=row['lines']
            gift=stack.gifts.is_gift(r['oid'])
            if not gift:
                pictures.add(r,lines)
                groups.append((r,lines))
            busy=_blocked(tx,r,now)
            winner=None
            if r['origin']=='winner' and len(lines)==1:
                winner=tx.one("SELECT price FROM scma_sale WHERE lot=? AND status='paid' AND leader=?",r['lot'],cid)
            for i,line in enumerate(lines):
                enquiry=tx.one('SELECT id,stage FROM scma_vault_enquiry WHERE cid=? AND token=? AND pos=?',cid,r['token'],i)
                line.update(token=row['id'],pos=i,number=row['number'],created=row['created'],state=row['state'],
                            delivery=(row['ship'] or {}).get('state'),ready=row['ready'],gift=gift,enquiry=enquiry,
                            copied=_source(r,i) in copied,
                            mayAsk=not busy and row['ready'] and not gift and
                                  (not enquiry or enquiry['stage']=='cancelled') and _eligible(line))
                if winner:line['price']=winner['price']
                if gift:line['price']=0
                result['items'].append(line)
        if groups:pictures.prepare(tx)
    if groups:
        try:_extras(engine.provider,pictures,groups)
        except (TypeError,KeyError,ValueError,AttributeError,ArithmeticError):pass
    return result


def _line(tx,cid,data):
    token=_key(data['token'])
    pos=data['pos']
    require(type(pos) is int and 0<=pos<=10000)
    row=tx.one("""SELECT * FROM scma_partner_stack WHERE token=? AND customer=? AND valid=1
                  AND state IN ('kept','requested','collected')""",token,cid)
    require(row,'changed')
    lines=json.loads(row['lines'])
    require(pos<len(lines),'changed')
    return row,lines[pos]


def _copy(engine,cid,data):
    # Re-read display information from the authenticated stack page. Never
    # accept a customer-supplied image, acquisition timestamp or receipt.
    _fields(data,'token','pos','page')
    page=data['page']
    require(type(page) is int and 1<=page<=10000)
    with engine.db.tx() as tx:_line(tx,cid,data)
    source=next((x for x in _view(engine,cid,page,False)['items']
                 if x['token']==data['token'] and x['pos']==data['pos']),None)
    require(source,'changed')
    with engine.db.tx() as tx:
        r,line=_line(tx,cid,data)
        require(all(source[k]==line[k] for k in ('name','variant','quantity')),'changed')
        _quota(tx,cid)
        require(tx.do("""INSERT OR IGNORE INTO scma_collection_card
            (cid,id,name,detail,qty,price,acquired,image,source,rev) VALUES(?,?,?,?,?,?,?,?,?,1)""",
            cid,secrets.token_hex(16),line['name'],line['variant'],line['quantity'],source.get('price'),
            r['created'],source.get('image',''),_source(r,data['pos'])).rowcount==1,'changed')
    return dict(saved=True)


def _inbox(tx,now):
    rows=tx.rows("""SELECT q.id,q.pos,q.created,q.stage,k.number,k.lines,k.state,k.valid,
                           k.seller,k.oid,k.origin,k.token
        FROM scma_vault_enquiry q JOIN scma_partner_stack k ON k.token=q.token AND k.customer=q.cid
        WHERE q.stage IN ('asked','seen') ORDER BY q.created LIMIT 200""")
    result=[]
    for r in rows:
        lines=json.loads(r['lines'])
        if r['pos']>=len(lines):continue
        line=lines[r['pos']]
        result.append(dict(id=r['id'],name=line['name'],variant=line['variant'],created=r['created'],
                           stage=r['stage'],number=r['number'],pos=r['pos'],
                           stale=not r['valid'] or _blocked(tx,r,now) or not stack.ready(tx,r)))
    return dict(requests=result)


def _ask(tx,cid,data,now):
    _fields(data,'token','pos')
    row,line=_line(tx,cid,data)
    require(not stack.gifts.is_gift(row['oid']) and not _blocked(tx,row,now)
            and stack.ready(tx,row) and _eligible(line),'changed')
    # An enquiry is a request to discuss grading, never authorization to
    # grade, charge, move cards, or release them to a third party.
    require(tx.do("""INSERT INTO scma_vault_enquiry
        (id,cid,token,pos,stage,created,updated) VALUES(?,?,?,?,'asked',?,?)
        ON CONFLICT(cid,token,pos) DO UPDATE SET id=excluded.id,stage='asked',
        created=excluded.created,updated=excluded.updated WHERE scma_vault_enquiry.stage='cancelled'""",
        secrets.token_hex(16),cid,row['token'],data['pos'],now,now).rowcount==1,'changed')
    return dict(saved=True)


def _stage(tx,cid,data,owner,now):
    _fields(data,'id','stage')
    key=_key(data['id'])
    stage=data['stage']
    require(stage in ('seen','closed','declined','cancelled'))
    r=tx.one('SELECT * FROM scma_vault_enquiry WHERE id=?',key)
    if stage=='cancelled':
        require(r and r['cid']==cid,'forbidden',403)
        require(r['stage']=='asked','changed')
    else:
        require(owner and r,'forbidden',403)
        require((r['stage'],stage) in (('asked','seen'),('asked','declined'),('seen','closed'),('seen','declined')),'changed')
        if stage!='declined':
            item,line=_line(tx,r['cid'],r)
            require(not _blocked(tx,item,now) and stack.ready(tx,item) and _eligible(line),'changed')
    tx.do('UPDATE scma_vault_enquiry SET stage=?,updated=? WHERE id=?',stage,now,key)
    return dict(saved=True)


def events(tx,cid,since,owner=False):
    scope="(q.cid=? OR q.stage='asked')" if owner else "q.cid=?"
    for r in tx.rows("""SELECT q.id,q.stage,q.updated,k.number FROM scma_vault_enquiry q
           JOIN scma_partner_stack k ON k.token=q.token AND k.customer=q.cid
           WHERE """+scope+" AND k.valid=1 AND q.updated>=? ORDER BY q.updated DESC LIMIT 50",cid,since):
        label='Yêu cầu grading mới' if owner and r['stage']=='asked' else _LABEL[r['stage']]
        yield dict(key='vault:'+r['id']+':'+r['stage'],kind='order',at=r['updated'],
                   title='SCM Grading',body=r['number']+' · '+label,target=_DEST)


def handle(engine,cid,data,owner):
    """The caller verifies a short-lived proof and supplies the owner flag."""
    require(canonical_id(cid)==cid and cid and type(data) is dict,'session',401)
    op=data.get('op')
    db=engine.db
    if op=='vaultLoad':
        _fields(data,'page')
        require(type(data['page']) is int and 1<=data['page']<=10000)
        return _view(engine,cid,data['page'],owner)
    if op=='vaultCopy':return _copy(engine,cid,data)
    with db.tx() as tx:
        if op=='vaultInbox':
            require(owner,'forbidden',403)
            _fields(data)
            return _inbox(tx,db.now())
        if op in ('vaultCreate','vaultEdit'):return _manual(tx,cid,data,db.now())
        if op=='vaultRemove':
            _fields(data,'id','rev')
            require(type(data['rev']) is int and 1<=data['rev']<=2**31)
            require(tx.do('DELETE FROM scma_collection_card WHERE cid=? AND id=? AND rev=?',
                          cid,_key(data['id']),data['rev']).rowcount==1,'changed')
            return dict(saved=True)
        if op=='vaultAsk':return _ask(tx,cid,data,db.now())
        if op=='vaultStage':return _stage(tx,cid,data,owner,db.now())
        require(False,'invalid',400)
