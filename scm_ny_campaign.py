"""SCM New Year gift packs, signed storefront adapter and once-only coupon issuance."""
from pathlib import Path
import re
import secrets
import time
import logging

from starlette.responses import Response
import scm_identity as auth
import scm_newyear as draw
import scm_ny_stack as gifts
import scm_offer_codes as codes
from scm_evidence import canonical_id, instant
from scm_identity import require, Stop

# Independent of auctions and deposits. The clock gate is server-side.
LIVE = True
COUPON_END = draw.END
# (discount, minimum merchandise subtotal), sourced only from the immutable draw.
TERMS = {'v50': (50_000, 200_000), 'v30': (30_000, 150_000)}
# Keep the original, expired receipts available in My discount codes.
SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_ny2027_voucher_v2(
 id TEXT PRIMARY KEY REFERENCES scma_ny2027_spin_v2(id),
 code TEXT NOT NULL UNIQUE, state TEXT NOT NULL CHECK(state IN ('issuing','review','active')),
 issued BIGINT NOT NULL, expires BIGINT NOT NULL, rule_id TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS scma_ny2027_voucher_d2(
 id TEXT PRIMARY KEY REFERENCES scma_ny2027_spin_d2(id),
 code TEXT NOT NULL UNIQUE, state TEXT NOT NULL CHECK(state IN ('issuing','review','active')),
 issued BIGINT NOT NULL, expires BIGINT NOT NULL, rule_id TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS scma_ny2027_attach_d2(
 id TEXT PRIMARY KEY REFERENCES scma_ny2027_voucher_d2(id),
 rule_id TEXT NOT NULL UNIQUE, at BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS scma_ny2027_attach_status_d2(
 id TEXT PRIMARY KEY REFERENCES scma_ny2027_attach_d2(id),
 tries INTEGER NOT NULL, retry_at BIGINT)
"""

# Existing Day 2 parents independently checked in the Sapo dashboard:
# no discount code attached and all 1/1 redemptions remaining. Only a
# pre-audit write with this same parent and receipt can be reconciled.
_EMPTY_AT_AUDIT = frozenset(('2322637','2322662','2322664','2322668','2322677','2322685'))
_AUDIT_CUTOFF = draw.START + 81*60  # 13:21 VN, 02/01/2027


def _minimum(value, threshold):
    # An unbounded right endpoint can be explicit in a Sapo projection.
    # Compare the exact integer, including any zero-only decimal extension.
    if type(value) is not dict or set(value)-{'greater_than_or_equal_to','less_than_or_equal_to'}:
        return False
    lower=value.get('greater_than_or_equal_to')
    return (value.get('less_than_or_equal_to') is None and type(lower) in (int,str,float)
            and bool(re.fullmatch(rf'{threshold}(?:[.]0+)?',str(lower))))


def _shape(x):
    # Diagnostics show schema only. Never log a reservation, user or provider response.
    if type(x) is dict:
        return {k:_shape(v) for k,v in x.items() if re.fullmatch('[a-z_]{1,48}',k)}
    if type(x) is list:return 'list:'+str(len(x))
    if x is None:return 'null'
    if re.fullmatch(r'[0-9]+(?:[.]0+)?',str(x)):return type(x).__name__+':integer'
    return type(x).__name__


def _exclusive(rule):
    # Sapo omits its default exclusion flag in some projections. We explicitly
    # request exclusion, then reject any contradictory create or read response.
    require(rule.get('exclude_type', True) is True, 'stack')
    for k in ('automatic','is_automatic','combinable'):
        require(rule.get(k, False) is False, 'automatic')
    if 'combines_with' in rule:
        flags=rule['combines_with']
        require(type(flags) is dict and all(v is False for v in flags.values()), 'stack')


def _verify(rule, rid, code, start, end, prize):
    amount, threshold = TERMS[prize]
    # Compare the reserved bearer value with the shop's own rule. Sapo may
    # normalize decimals and truncate activation to the current minute.
    require(canonical_id(rule.get('id')) == rid and rule.get('title') == code
            and rule.get('code') in (None, '', code), 'identity')
    require(rule.get('target_type') == 'line_item' and rule.get('target_selection') == 'all'
            and rule.get('allocation_method') == 'across', 'target')
    require(rule.get('value_type') == 'fixed_amount'
            and re.fullmatch(rf'-{amount}(?:[.]0+)?',str(rule.get('value'))), 'amount')
    require(type(rule.get('usage_limit')) is int and rule.get('usage_limit') == 1
            and rule.get('once_per_customer') is True,'limit')
    require(rule.get('customer_selection') == 'all', 'customers')
    _exclusive(rule)
    minimum=rule.get('prerequisite_subtotal_range')
    if not _minimum(minimum,threshold):
        logging.warning('NY-D2 minimum rejected: %s',_shape(minimum))
        raise Stop('minimum')
    require(draw.START<=start<end==COUPON_END,'expiry')
    stamps = [instant(rule[k]) for k in ('starts_at','starts_on') if rule.get(k)]
    require(stamps and all(start-59 <= v <= start+59 and draw.START <= v < end for v in stamps), 'start')
    ends = [instant(rule[k]) for k in ('ends_at','ends_on') if rule.get(k)]
    require(ends and all(v==end for v in ends), 'expiry')
    for k, val in rule.items():
        if k!='prerequisite_subtotal_range' and k.startswith(('entitled_', 'prerequisite_')):
            if val not in (None, [], {}):
                logging.warning('NY-D2 unexpected condition: %s',_shape({k:val}))
                raise Stop('minimum' if k.startswith('prerequisite_') else 'scope')


def _check_discount(row,rid,code):
    # Called only with a single row obtained from this exact nested Sapo
    # endpoint after the parent rule has been checked. Object IDs may be
    # omitted in a projection. A conflicting parent or code always fails.
    require(type(row) is dict,'format')
    value=row.get('code')
    require(isinstance(value,str) and value.strip(),'missing')
    require(value.strip().upper()==code and re.fullmatch(r'SCM27[A-F0-9]{18}',code),'discount')
    parent=row.get('price_rule_id')
    require(parent in (None,'',0,'0') or canonical_id(parent)==rid,'parent')
    count=row.get('usage_count')
    if type(count) is str and count in ('0','1'):count=int(count)
    if count is None:return None
    require(type(count) is int and 0<=count<=1,'uses')
    return count


def _attach(engine,client,ticket,rid,*,verified_empty=False):
    # Serialize *all* code writes including the initial issue. If Sapo times
    # out after accepting this POST, future passes are read-only for this win.
    db=engine.db
    with db.tx() as tx:
        now=db.now()
        require(LIVE and draw.START<=now<COUPON_END-5,'expiry')
        claim=tx.do("""INSERT INTO scma_ny2027_attach_d2(id,rule_id,at)
             SELECT v.id,?,? FROM scma_ny2027_voucher_d2 v JOIN scma_ny2027_spin_d2 s ON s.id=v.id
             WHERE v.id=? AND v.code=? AND s.prize=? AND s.claimed_at IS NULL
             AND v.state IN ('review','issuing') AND v.rule_id IS NULL
             AND s.at>=? AND s.at<=v.issued AND v.issued=? AND v.issued<=? AND v.expires=?
             AND NOT EXISTS(SELECT 1 FROM scma_ny2027_voucher_d2 WHERE rule_id=?)
             ON CONFLICT DO NOTHING""",rid,now,ticket['id'],ticket['code'],ticket['prize'],
             draw.START,ticket['issued'],now,COUPON_END,rid)
        if claim.rowcount==1:
            tx.do("INSERT INTO scma_ny2027_attach_status_d2 VALUES(?,1,NULL)",ticket['id'])
        else:
            require(verified_empty,'review')
            prior=tx.one("""SELECT a.at,r.tries,r.retry_at FROM scma_ny2027_attach_d2 a
                          LEFT JOIN scma_ny2027_attach_status_d2 r ON r.id=a.id
                          JOIN scma_ny2027_voucher_d2 v ON v.id=a.id
                          JOIN scma_ny2027_spin_d2 s ON s.id=a.id
                          WHERE a.id=? AND a.rule_id=? AND v.state='review' AND v.code=?
                          AND v.rule_id IS NULL AND v.expires=? AND s.prize=? AND v.issued=?
                          AND s.at>=? AND s.at<=v.issued AND s.claimed_at IS NULL
                          AND NOT EXISTS(SELECT 1 FROM scma_ny2027_voucher_d2 WHERE rule_id=?)""",
                          ticket['id'],rid,ticket['code'],COUPON_END,ticket['prize'],ticket['issued'],
                          draw.START,rid)
            require(prior,'review')
            if prior['tries'] is None:
                require(rid in _EMPTY_AT_AUDIT and prior['at']<_AUDIT_CUTOFF
                        and prior['at']<=now-90,'review')
                tx.do("INSERT INTO scma_ny2027_attach_status_d2 VALUES(?,1,NULL)",ticket['id'])
            else:
                require(prior['retry_at'] and prior['retry_at']<=now and prior['tries']<4,'review')
                tx.do("""UPDATE scma_ny2027_attach_status_d2 SET tries=tries+1,retry_at=NULL
                      WHERE id=?""",ticket['id'])
    require(engine.db is db and LIVE and db.now()<COUPON_END,'expiry')
    response=client.post(auth.ADMIN+'price_rules/'+rid+'/discount_codes.json',
                         json={'discount_code':{'code':ticket['code']}},follow_redirects=False)
    # Only explicit rate-limit rejections are retryable. A timeout, ambiguous
    # reply or successful POST never unlocks another write.
    if response.status_code==429:
        with db.tx() as tx:
            tx.do("""UPDATE scma_ny2027_attach_status_d2 SET retry_at=?+tries*15 WHERE id=?""",
                  db.now(),ticket['id'])
        raise Stop('throttled')
    require(response.status_code in (200,201),'review')
    require(type(response.json().get('discount_code')) is dict,'review')


def _inspect(api,client,ticket,rid):
    path='price_rules/'+rid
    rule=api.read(client,path+'.json')['price_rule']
    code=ticket['code']
    _verify(rule,rid,code,ticket['issued'],ticket['expires'],ticket['prize'])
    found=api.read(client,path+'/discount_codes.json')['discount_codes']
    require(type(found) is list and len(found)<=1,'count')
    if found:
        _check_discount(found[0],rid,code)
        return True
    require(not any(rule.get(k) for k in ('code','discount_code','discount_codes')), 'count')
    require(rule.get('usage_count') in (None,0,'0') and rule.get('disabled') is not True,'uses')
    return False


def _restore_one(engine,client,ticket,rid,pace=0):
    api=engine.provider
    if _inspect(api,client,ticket,rid):return
    # A legacy projection failure stopped between rule creation and code
    # assignment. Require a stale receipt and two independent empty reads.
    require(ticket['state']=='review' and ticket['issued']<=engine.db.now()-30,'count')
    if pace:time.sleep(pace)
    if _inspect(api,client,ticket,rid):return
    if pace:time.sleep(pace)
    _attach(engine,client,ticket,rid,verified_empty=True)
    if pace:time.sleep(pace)
    require(_inspect(api,client,ticket,rid),'count')


def _scan(api, client, wanted):
    exact={}
    for page in range(1,9):
        rules=api.read(client,'price_rules.json',limit=250,page=page)['price_rules']
        require(type(rules) is list,'listing')
        for rule in rules:
            name=rule.get('title')
            if name in wanted and canonical_id(rule.get('id')):
                exact.setdefault(name,set()).add(canonical_id(rule['id']))
        if len(rules)<250:break
    else:raise Stop('listing')
    require(all(len(v)==1 for v in exact.values()),'listing')
    return {k:next(iter(v)) for k,v in exact.items() if len(v)==1}


def _cover_gap(engine, ticket, client, pace):
    # A stale, unfulfilled win only. Before one compensating write, independently
    # confirm absence twice using Sapo's full inventory, with every other known
    # active receipt present. Truncated catalogs, duplicates or timeouts fail closed.
    api,db=engine.provider,engine.db
    code=ticket['code']
    if not LIVE or not draw.START<=ticket['issued']<=db.now()-120 or ticket['rule_id'] is not None:
        return None
    with db.tx() as tx:
        if tx.one('SELECT 1 FROM scma_ny2027_attach_d2 WHERE id=?',ticket['id']):return None
        known={v['code']:v['rule_id'] for v in tx.rows("""SELECT code,rule_id FROM
            scma_ny2027_voucher_d2 WHERE state='active' AND expires=?""",COUPON_END)}
    if not known:return None
    for _ in range(2):
        if pace:time.sleep(pace*2)
        # The January 1 and 2 receipts together can exceed Sapo's 250-row
        # page size. Reject duplicate pages, partial scans or ambiguous rules.
        listed,seen=set(),set()
        for page in range(1,9):
            rows=api.read(client,'price_rules.json',limit=250,page=page)['price_rules']
            require(type(rows) is list and len(rows)<=250,'listing')
            for item in rows:
                require(type(item) is dict and canonical_id(item.get('id')) and
                        isinstance(item.get('title'),str), 'listing')
                rule_id=canonical_id(item['id'])
                require(rule_id not in seen,'listing')
                seen.add(rule_id)
                title=item['title'].strip().upper()
                attached=str(item.get('code') or '').strip().upper()
                require(code not in (title,attached),'listing')
                if title in known:
                    require(title not in listed and rule_id==known[title],'listing')
                    listed.add(title)
            if len(rows)<250:break
        else:
            raise Stop('listing')
        require(listed==set(known),'listing')
    with db.tx() as tx:
        now=db.now()
        require(db is engine.db and LIVE and now<COUPON_END-5,'expiry')
        tx.do("""CREATE TABLE IF NOT EXISTS scma_ny2027_repair_d2(
              id TEXT PRIMARY KEY REFERENCES scma_ny2027_voucher_d2(id), at BIGINT NOT NULL)""")
        if tx.one('SELECT 1 FROM scma_ny2027_repair_d2 WHERE id=?',ticket['id']):return None
        if not tx.one("""SELECT 1 FROM scma_ny2027_voucher_d2 v JOIN scma_ny2027_spin_d2 s ON v.id=s.id
             WHERE v.id=? AND v.code=? AND s.prize=? AND s.claimed_at IS NULL AND s.at>=? AND s.at<?
             AND v.state IN ('issuing','review') AND v.rule_id IS NULL AND v.issued=? AND v.expires=?""",
             ticket['id'],code,ticket['prize'],draw.START,draw.END,ticket['issued'],COUPON_END):return None
        tx.do('INSERT INTO scma_ny2027_repair_d2 VALUES(?,?)',ticket['id'],now)
        tx.do("UPDATE scma_ny2027_voucher_d2 SET state='review',issued=? WHERE id=?",now,ticket['id'])
    # Reuse the immutable reservation, including its expiry, and never spin again.
    # On any ambiguous response, future passes can only read this exact code.
    return _issue(engine,ticket['id'],code,now,COUPON_END,ticket['prize'])


def reconcile(engine, pace=0):
    # Existing rules are never altered, replaced or assigned by phone/email.
    db,api=engine.db,engine.provider
    now=db.now()
    if not LIVE or not draw.START<=now<COUPON_END:return
    # A restart can fall between the committed draw and the reservation.
    # Sapo is only called after _reserve has committed a unique row. Recover
    # strictly missing reservations, never recreate a pending or active code.
    with db.tx() as tx:
        missing=tx.rows("""SELECT s.id,s.cid,s.request_id FROM scma_ny2027_spin_d2 s
                   LEFT JOIN scma_ny2027_voucher_d2 v ON v.id=s.id
                   WHERE s.prize IN ('v30','v50') AND s.at>=? AND s.at<? AND s.at<=?
                   AND s.claimed_at IS NULL AND v.id IS NULL ORDER BY s.at LIMIT 10""",
                   draw.START,draw.END,now-30)
    for row in missing:
        if engine.db is not db or not LIVE or db.now()>=COUPON_END:break
        if (canonical_id(row['cid'])==row['cid'] and draw._TOKEN.fullmatch(row['id'])
                and draw._TOKEN.fullmatch(row['request_id'])):
            _reserve(engine,row['cid'],row['id'])
            if pace:time.sleep(pace)
    with db.tx() as tx:
        rows=tx.rows("""SELECT v.*,s.prize FROM scma_ny2027_voucher_d2 v
          JOIN scma_ny2027_spin_d2 s ON s.id=v.id AND s.prize IN ('v30','v50')
          WHERE s.at>=? AND s.at<? AND v.expires=? AND v.issued>=s.at AND s.claimed_at IS NULL
          AND (v.state='review' OR (v.state='issuing' AND v.issued<?)) ORDER BY v.issued""",
          draw.START,draw.END,COUPON_END,now-90)
    if not rows:
        engine.ny_check=''
        return
    engine.ny_check='checking'
    with api.client() as client:
        matches=_scan(api,client,{t['code'] for t in rows})
        for ticket in rows:
            if db.now()>=COUPON_END or db is not engine.db:break
            code=ticket['code']
            rid=matches.get(code)
            if not re.fullmatch(r'SCM27[A-F0-9]{18}',code):
                engine.ny_check='identity'
                continue
            try:
                if rid:
                    _restore_one(engine,client,ticket,rid,pace)
                else:
                    rid=_cover_gap(engine,ticket,client,pace)
                    if not rid:
                        engine.ny_check='listing'
                        continue
                with db.tx() as tx:
                    tx.do("""UPDATE scma_ny2027_voucher_d2 SET state='active',rule_id=?
                      WHERE id=? AND code=? AND rule_id IS NULL AND state IN ('review','issuing')
                      AND expires>?""",rid,ticket['id'],code,db.now())
            except Stop as exc:
                engine.ny_check=exc.reason
                logging.warning('NY-D2 blocked: %s',exc.reason)
                if pace and exc.reason=='throttled':time.sleep(6)
            except Exception as exc:
                engine.ny_check='readback'
                logging.warning('NY-D2 readback: %s %s',type(exc).__name__,
                                getattr(getattr(exc,'response',None),'status_code',''))
            if pace:time.sleep(pace)


def recovery_worker(engine):
    # Continue to verify Jan 1 custody on a restart before the second round.
    if LIVE and engine.db and draw.DAY1_START <= engine.db.now() < draw.START:
        gifts.reconcile(engine)
    # Deploying before 12:00 must leave a worker ready for the opening.
    while LIVE and engine.db and engine.db.now()<draw.START:
        time.sleep(min(60,max(1,draw.START-engine.db.now())))
    if LIVE and engine.db and engine.db.now()>=draw.START:
        gifts.reconcile(engine)
    while LIVE and engine.db and draw.START<=engine.db.now()<COUPON_END:
        try:
            reconcile(engine,1.2)
        except Exception as exc:
            engine.ny_check='provider'
            logging.warning('NY-D2 provider: %s',type(exc).__name__)
        time.sleep(15 if getattr(engine,'ny_check','') in ('','checking') else 45)


def _owner_report(engine):
    with engine.db.tx() as tx:
        snap=tx.one("""SELECT COUNT(*) AS total,
             COUNT(CASE WHEN v.state='active' THEN 1 END) AS ready
             FROM scma_ny2027_spin_d2 s LEFT JOIN scma_ny2027_voucher_d2 v ON v.id=s.id
             WHERE s.prize IN ('v30','v50') AND s.at>=? AND s.at<?""",draw.START,draw.END)
    why=getattr(engine,'ny_check','') if snap['ready']<snap['total'] else ''
    return dict(ready=snap['ready'],total=snap['total'],check=why)


def _issue(engine, reward, code, start, end, prize):
    api=engine.provider
    amount, threshold = TERMS[prize]
    # Sapo enforces the minimum on eligible merchandise, not shipping.
    require(draw.START<=start<end==COUPON_END,'expiry')
    request = dict(title=code,target_type='line_item',target_selection='all',
                   value_type='fixed_amount',value=str(-amount),allocation_method='across',
                   prerequisite_subtotal_range={'greater_than_or_equal_to':str(threshold)},
                   usage_limit=1,customer_selection='all',once_per_customer=True,
                   exclude_type=True,starts_on=codes._iso(start),ends_on=codes._iso(end))
    with api.client() as client:
        created = codes._post(client,'price_rules.json','price_rule',request)
        _exclusive(created)
        rid = canonical_id(created.get('id'))
        require(rid and created.get('title',code)==code,'review')
        path = 'price_rules/'+rid
        sub = path+'/discount_codes.json'
        def read():
            rule=api.read(client,path+'.json')['price_rule']
            _verify(rule,rid,code,start,end,prize)
            rows=api.read(client,sub)['discount_codes']
            require(type(rows) is list and len(rows)<=1,'review')
            if rows:
                require(_check_discount(rows[0],rid,code) in (0,None),'used')
                return True
            for value in (created,rule):
                require(not any(value.get(k) for k in ('code','discount_code','discount_codes')),'review')
            return None
        if read() is None:
            _attach(engine,client,dict(id=reward,code=code,prize=prize,issued=start),rid)
            require(read() is True,'review')
    return rid


def _reserve(engine, actor, reward):
    # Persist the intent before any provider writes. A dropped response must
    # never issue a second discount for the same spin, even on process restart.
    db = engine.db
    with db.tx() as tx:
        now = db.now()
        spin=tx.one("""SELECT prize FROM scma_ny2027_spin_d2 WHERE id=? AND cid=?
                       AND claimed_at IS NULL AND at>=? AND at<? AND at<=?""",
                       reward,actor,draw.START,draw.END,now)
        require(spin and spin['prize'] in TERMS,'forbidden',403)
        if tx.one('SELECT 1 FROM scma_ny2027_voucher_d2 WHERE id=?',reward):return
        if not LIVE or not draw.START<=now<COUPON_END:return
        code = 'SCM27'+secrets.token_hex(9).upper()
        tx.do("INSERT INTO scma_ny2027_voucher_d2 VALUES(?,?,'issuing',?,?,NULL)",reward,code,now,COUPON_END)
    try:
        rid=_issue(engine,reward,code,now,COUPON_END,spin['prize'])
    except Exception as exc:
        logging.warning('NY-D2 issue: %s',exc.reason if isinstance(exc,Stop) else type(exc).__name__)
        # No provider payload or voucher code in logs. Retain the unique
        # winning receipt so SCM can handle a pending issue manually.
        rid=None
    with db.tx() as tx:
        tx.do("""UPDATE scma_ny2027_voucher_d2 SET state=?,rule_id=?
                 WHERE id=? AND code=? AND state='issuing'""",
              'active' if rid else 'review',rid,reward,code)


def _decorate(engine, actor, out):
    entries=out.get('history',[])+out.get('winners',[])
    if out.get('result'): entries=entries+[out['result']]
    gifts.decorate(engine.db,entries)
    if not any(x['prize'] in TERMS for x in entries): return
    admin='winners' in out and out.get('owner') is True
    with engine.db.tx() as tx:
        # The campaign UI only needs delivery state. The actual checkout
        # code is served by the signed-in recipient's wallet alone.
        rows=tx.rows("""SELECT v.id,v.state,v.expires FROM scma_ny2027_voucher_d2 v
                      JOIN scma_ny2027_spin_d2 s ON v.id=s.id WHERE s.prize IN ('v30','v50') AND (s.cid=? OR ?=1)""",
                     actor,int(admin))
    index={x['id']:x for x in rows}
    for entry in entries:
        if entry['prize'] not in TERMS:continue
        ticket=index.get(entry['id'])
        entry['voucherState']=ticket['state'] if ticket else 'review'
        entry['expires']=ticket['expires'] if ticket else COUPON_END
        if engine.db.now()>=entry['expires']:entry['voucherState']='expired'


def handle(engine, secret, data):
    require(type(data) is dict and data.get('op')=='newYear' and 'action' in data,'invalid',400)
    cmd=dict(data)
    cmd['op']=cmd.pop('action')
    actor=None
    if cmd.get('proof') not in ('',None):
        require(type(cmd['proof']) is dict,'session',401)
        actor=auth.verify(cmd['proof'],secret,time.time())
        auth.throttle('ny2027:'+actor,40)
    manager=bool(actor and auth.is_manager(secret,actor))
    require(engine and engine.db and engine.db.desk and engine.provider,'offline',503)
    if cmd['op']=='spin':
        require(actor,'session',401)
        require(not manager,'forbidden',403)
        # A delayed retry from January 1 must never spend a January 2 pack.
        require(type(cmd.get('round')) is int and cmd.pop('round')==2,'invalid',400)
        auth.throttle('ny2027draw:'+actor,8)
    if cmd['op']=='claim':
        require(LIVE and manager,'forbidden',403)
        raise Stop('stack_only')
    # Keep the physical handoff list independent of the voucher ledger.
    group=None
    if cmd['op']=='winners' and 'group' in cmd:
        require(manager,'forbidden',403)
        group=cmd.pop('group')
        require(group=='gifts' or type(group) is int and 0<=group<10,'invalid',400)
    out=draw.handle(engine,actor,cmd,owner=manager,enabled=LIVE,stack_gifts=LIVE)
    if group is not None:
        if group=='gifts':
            out['winners']=[r for r in out['winners'] if r['prize'] not in TERMS]
        else:
            # Oldest pages first, so an opening during a review cannot shift existing pages.
            codes_only=[r for r in reversed(out['winners']) if r['prize'] in TERMS]
            out['winners']=codes_only[group*20:(group+1)*20]
            out['more']=len(codes_only)>(group+1)*20

    # A plain status lookup, admin list or a dry run never writes to Sapo.
    prize=out.get('result')
    if LIVE and cmd['op']=='spin' and prize and prize['prize'] in TERMS:
        _reserve(engine,actor,prize['id'])
    _decorate(engine,actor,out)
    if manager and out.get('owner') is True and 'inventory' in out:
        out['inventory']['coupons']=_owner_report(engine)
        out['inventory']['custody']=gifts.summary(engine.db)
    return dict(out,verified=bool(actor),couponEnd=COUPON_END)


def install(mcp):
    root=Path(__file__).resolve().parent/'auction'
    headers={'Access-Control-Allow-Origin':auth.HOST,'Cache-Control':'no-store',
             'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'}
    @mcp.custom_route('/scm/auction/newyear.js',methods=['GET'])
    async def newyear_script(request):
        return Response((root/'newyear.js').read_bytes(),headers=headers,media_type='text/javascript')
    @mcp.custom_route('/scm/auction/ny-entry.js',methods=['GET'])
    async def newyear_entry(request):
        return Response((root/'ny-entry.js').read_bytes(),headers=headers,media_type='text/javascript')
