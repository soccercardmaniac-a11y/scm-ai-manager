"""SCM New Year gift packs, signed storefront adapter and once-only coupon issuance."""
from pathlib import Path
import secrets
import time

from starlette.responses import Response
import scm_identity as auth
import scm_newyear as draw
import scm_offer_codes as codes
from scm_evidence import canonical_id, vnd
from scm_identity import require, Stop

# Independent of auctions and deposits. The clock gate is server-side.
LIVE = False
COUPON_END = draw.END
SCHEMA = """
CREATE TABLE IF NOT EXISTS scma_ny2027_voucher_v2(
 id TEXT PRIMARY KEY REFERENCES scma_ny2027_spin_v2(id),
 code TEXT NOT NULL UNIQUE, state TEXT NOT NULL CHECK(state IN ('issuing','review','active')),
 issued BIGINT NOT NULL, expires BIGINT NOT NULL, rule_id TEXT UNIQUE)
"""


def _verify(rule, rid, code, start, end):
    price = str(rule.get('value'))
    require(canonical_id(rule.get('id')) == rid and rule.get('title') == code
            and rule.get('target_type') == 'line_item' and rule.get('target_selection') == 'all'
            and rule.get('allocation_method') == 'across' and rule.get('value_type') == 'fixed_amount'
            and price.startswith('-') and vnd(price[1:]) == 10000
            and type(rule.get('usage_limit')) is int and rule.get('usage_limit') == 1
            and rule.get('once_per_customer') is True and rule.get('exclude_type') is True
            and rule.get('customer_selection') == 'all'
            and codes._date(rule, 'starts', start) and codes._date(rule, 'ends', end)
            and rule.get('code') in (None, '', code), 'review')
    for k, val in rule.items():
        if k.startswith(('entitled_', 'prerequisite_')):
            require(val in (None, [], {}), 'review')
    for k in ('automatic','is_automatic','combinable'):
        require(rule.get(k, False) is False, 'review')


def _issue(api, code, start, end):
    # The code is a high-entropy bearer voucher. No minimum subtotal, products
    # or segment prerequisite, and a single use globally, even across accounts.
    request = dict(title=code,target_type='line_item',target_selection='all',
                   value_type='fixed_amount',value='-10000',allocation_method='across',
                   usage_limit=1,customer_selection='all',once_per_customer=True,
                   exclude_type=True,starts_on=codes._iso(start),ends_on=codes._iso(end))
    with api.client() as client:
        created = codes._post(client,'price_rules.json','price_rule',request)
        rid = canonical_id(created.get('id'))
        require(rid and created.get('title',code)==code,'review')
        path = 'price_rules/'+rid
        sub = path+'/discount_codes.json'
        def read():
            rule=api.read(client,path+'.json')['price_rule']
            _verify(rule,rid,code,start,end)
            rows=api.read(client,sub)['discount_codes']
            require(type(rows) is list and len(rows)<=1,'review')
            if rows:
                return codes._verify_code(rows[0],rid,code)
            for value in (created,rule):
                require(not any(value.get(k) for k in ('code','discount_code','discount_codes')),'review')
            return None
        if read() is None:
            obj=codes._post(client,sub,'discount_code',dict(code=code))
            require(codes._verify_code(obj,rid,code)==read(),'review')
    return rid


def _reserve(engine, actor, reward):
    # Persist the intent before any provider writes. A dropped response must
    # never issue a second discount for the same spin, even on process restart.
    db = engine.db
    with db.tx() as tx:
        now = db.now()
        require(tx.one("""SELECT 1 FROM scma_ny2027_spin_v2 WHERE id=? AND cid=?
                       AND prize='v10' AND at>=? AND at<?""",reward,actor,draw.START,draw.END),'forbidden',403)
        if tx.one('SELECT 1 FROM scma_ny2027_voucher_v2 WHERE id=?',reward):return
        if now>=COUPON_END:return
        code = 'SCM27'+secrets.token_hex(9).upper()
        tx.do("INSERT INTO scma_ny2027_voucher_v2 VALUES(?,?,'issuing',?,?,NULL)",reward,code,now,COUPON_END)
    try:
        rid=_issue(engine.provider,code,now,COUPON_END)
    except Exception:
        # No provider payload or voucher code in logs. Retain the unique
        # winning receipt so SCM can handle a pending issue manually.
        rid=None
    with db.tx() as tx:
        tx.do("""UPDATE scma_ny2027_voucher_v2 SET state=?,rule_id=?
                 WHERE id=? AND code=? AND state='issuing'""",
              'active' if rid else 'review',rid,reward,code)


def _decorate(engine, actor, out):
    entries=out.get('history',[])+out.get('winners',[])
    if out.get('result'): entries=entries+[out['result']]
    if not any(x['prize']=='v10' for x in entries): return
    admin='winners' in out and out.get('owner') is True
    with engine.db.tx() as tx:
        rows=tx.rows("""SELECT v.*,s.cid FROM scma_ny2027_voucher_v2 v
                      JOIN scma_ny2027_spin_v2 s ON v.id=s.id WHERE s.prize='v10' AND (s.cid=? OR ?=1)""",
                     actor,int(admin))
    index={x['id']:x for x in rows}
    for entry in entries:
        if entry['prize']!='v10':continue
        ticket=index.get(entry['id'])
        entry['voucherState']=ticket['state'] if ticket else 'review'
        entry['expires']=ticket['expires'] if ticket else COUPON_END
        if ticket and ticket['state']=='active' and (admin or ticket['cid']==actor):
            entry['code']=ticket['code']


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
        auth.throttle('ny2027draw:'+actor,8)
    if cmd['op']=='claim':require(LIVE and manager,'forbidden',403)
    out=draw.handle(engine,actor,cmd,owner=manager,enabled=LIVE)
    # Only authenticated, explicit spin requests may cause an issuance.
    # A plain status lookup, admin list or a dry run never writes to Sapo.
    prize=out.get('result')
    if LIVE and cmd['op']=='spin' and prize and prize['prize']=='v10':
        _reserve(engine,actor,prize['id'])
    _decorate(engine,actor,out)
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
