"""SCM-native customer attestations and customer-owned wallet registration."""
import hmac,re,time,threading,collections,json,os,secrets
import httpx
from starlette.responses import JSONResponse,Response
from starlette.concurrency import run_in_threadpool

HOST='https://scmhobbystore.com'
ADMIN='https://scmgroup.mysapo.net/admin/'
AUDIENCE='scm-wallet-v1.'
WALLET_NS='scm_auction_v1'
WALLET_KEY='member_since'
LOCK=threading.Lock()
_rates=collections.OrderedDict()
_seen=collections.OrderedDict()
_challenges=collections.OrderedDict()
CHALLENGE_LIFE=90
CHALLENGE_DOMAIN='scm-wallet-member-v2.'

class Stop(Exception):
    def __init__(self,reason,status=409):
        self.reason,self.status=reason,status
        super().__init__(reason)

def require(condition,reason='invalid',status=409):
    if not condition:raise Stop(reason,status)

def identity_key(secret):
    require(isinstance(secret,str) and len(secret)>=16,'setup',503)
    # A domain-separated key for the server-rendered template only. Never ship an admin credential.
    return hmac.digest(secret.encode(),b'scm:scmhobbystore.com:liquid:member-id:1','sha256').hex()

def account_ref(secret,cid):
    """Stable pseudonymous label, never an authenticator. Only compare to server configuration."""
    require(re.fullmatch('[1-9][0-9]{0,18}',cid),'session',401)
    return hmac.digest(secret.encode(),b'scm:auction:owner-ref:v1:'+cid.encode(),'sha256').hex()[:24]

def is_manager(secret,cid):
    owner=os.getenv('SCM_AUCTION_OWNER_REF','')
    return bool(re.fullmatch('[a-f0-9]{24}',owner) and
                hmac.compare_digest(owner,account_ref(secret,cid)))

def shipping_member(cid):
    """Only a signed SCM account can match this private, narrow role.
    The shipping API separately rechecks the current Sapo profile before use.
    """
    member=os.getenv('SCM_SHIPPING_MEMBER','').strip()
    email=os.getenv('SCM_SHIPPING_EMAIL','').strip()
    return bool(type(cid) is str and re.fullmatch('[1-9][0-9]{0,18}',cid)
                and re.fullmatch('[1-9][0-9]{0,18}',member) and hmac.compare_digest(cid,member)
                and re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email))

def challenge(now):
    # Sapo caches the Liquid clock, but exposes the integer current_page on each render.
    # Two independent page values, paired and issued by this server. No account or
    # credential in the URL. A one-worker process loses all outstanding requests on restart.
    token=secrets.token_hex(24)
    pages=[100000000+secrets.randbelow(400000000),500000000+secrets.randbelow(400000000)]
    with LOCK:
        while _challenges and (len(_challenges)>=4096 or next(iter(_challenges.values()))[0]+CHALLENGE_LIFE<=now):
            _challenges.popitem(last=False)
        _challenges[token]=(now,tuple(pages),None)
    return dict(challenge=token,pages=pages)

def verify_challenge(proof,secret,now,report):
    token=proof.get('challenge')
    responses=proof.get('responses')
    require(type(token) is str and re.fullmatch('[a-f0-9]{48}',token) and
            type(responses) is list and len(responses)==2,'session',401)
    with LOCK:
        entry=_challenges.get(token)
    require(entry and 0<=now-entry[0]<CHALLENGE_LIFE,'session',401)
    started,pages,cid=entry
    key=identity_key(secret).encode()
    for page,signed in zip(pages,responses):
        require(type(signed) is str and len(signed)<124,'session',401)
        match=re.fullmatch(r'([1-9][0-9]{0,18})\.([0-9]{9})\.([a-fA-F0-9]{64})',signed)
        require(match,'session',401)
        user,number,signature=match.groups()
        require(number==str(page) and (not cid or user==cid),'session',401)
        expected=hmac.digest(key,(CHALLENGE_DOMAIN+user+'.'+number).encode(),'sha256').hex()
        require(hmac.compare_digest(signature.lower(),expected),'session',401)
        cid=user
    with LOCK:
        current=_challenges.get(token)
        require(current and current[2] in (None,cid),'session',401)
        _challenges[token]=(started,pages,cid)
    if report is not None:
        report.update(fresh_member_verified=True,sapo_age_seconds=int(now-started))
    return cid

def verify(proof,secret,now,report=None):
    if type(proof) is dict:return verify_challenge(proof,secret,now,report)
    require(type(proof) is str and len(proof)<124,'session',401)
    match=re.fullmatch(r'([1-9][0-9]{0,18})\.([0-9]{10})\.([a-fA-F0-9]{64})',proof)
    require(match,'session',401)
    cid,stamp,signature=match.groups()
    expected=hmac.digest(identity_key(secret).encode(),(AUDIENCE+cid+'.'+stamp).encode(),'sha256').hex()
    require(hmac.compare_digest(signature.lower(),expected),'session',401)
    if report is not None:report['sapo_age_seconds']=int(now)-int(stamp)
    require(-15<=now-int(stamp)<=90,'session',401)
    return cid

def throttle(bucket,limit):
    with LOCK:
        t=time.monotonic()
        count,until=_rates.pop(bucket,(0,t+60))
        if t>=until:count,until=0,t+60
        _rates[bucket]=(count+1,until)
        if len(_rates)>5000:_rates.popitem(last=False)
        require(count<limit,'slow',429)

def load_member(client,cid,activate):
    # Store only a creation timestamp in a private namespace. No balances in storefront metadata.
    with LOCK:
        hit=_seen.get(cid)
        if hit and hit[0]>time.monotonic():return hit[1]
    require(re.fullmatch('[1-9][0-9]{0,18}',cid),'session',401)
    path=ADMIN+'customers/'+cid
    r=client.get(path+'.json',params={'fields':'id'})
    if r.status_code==400:r=client.get(path+'.json')
    require(r.status_code==200 and str((r.json().get('customer') or {}).get('id'))==cid,'account',403)
    def read():
        r=client.get(path+'/metafields.json',params={'namespace':WALLET_NS,'key':WALLET_KEY,'limit':100})
        if r.status_code in (400,422):r=client.get(path+'/metafields.json')
        require(r.status_code==200,'member_store',503)
        fields=r.json().get('metafields')
        require(type(fields) is list and len(fields)<100,'member_store',503)
        own=[row for row in fields if row.get('namespace')==WALLET_NS and row.get('key')==WALLET_KEY]
        require(len(own)<=1,'member_store',503)
        if not own:return None
        f=own[0]
        require(str(f.get('owner_id'))==cid and f.get('owner_resource')=='customer' and
                re.fullmatch('[0-9]{10}',str(f.get('value'))),'member_store',503)
        return int(f['value'])
    since=read()
    if not since and activate:
        throttle('register:'+cid,3)
        registration={'namespace':WALLET_NS,'key':WALLET_KEY,'value_type':'string','value':str(int(time.time()))}
        reply=client.post(path+'/metafields.json',json={'metafield':registration})
        require(reply.status_code in (200,201,422,409),'registration',503)
        since=read()
        require(since,'registration',503)
    if since:
        with LOCK:
            _seen[cid]=(time.monotonic()+300,since)
            if len(_seen)>2000:_seen.popitem(last=False)
    return since

def install(mcp,key,secret,info,engine):
    import scm_ny_campaign
    scm_ny_campaign.install(mcp)
    origin=HOST
    default={'Cache-Control':'private, no-store, max-age=0','Vary':'Origin','X-Content-Type-Options':'nosniff',
             'Referrer-Policy':'no-referrer'}
    headers={**default,'Access-Control-Allow-Origin':origin,'Access-Control-Allow-Methods':'POST, OPTIONS',
             'Access-Control-Allow-Headers':'content-type','Access-Control-Max-Age':'120'}
    def handle(data):
        action=data.get('op')
        if action=='newYear':return scm_ny_campaign.handle(engine,secret,data)
        if action=='challenge':return challenge(time.time())
        if action in ('signupRequest','signupConfirm'):
            from scm_signup import action as signup
            require(engine and engine.ready() and getattr(engine.db,'bid_mode',False),'sms_unavailable',503)
            return signup(engine.db,secret,data)
        require(type(action) is str and action in ('role','outbidMail','emailSave','phoneSave','phoneRequest','phoneConfirm','offer','offerBatch','winCheckout','winBatch','winReceipt','view','open','bid','practiceBid','join','topup','maxBid','withdraw','revoke','pay','holdTest','checkout','directQR'),'invalid',400)
        if not data.get('proof') and action=='view':
            if engine and engine.ready():return engine.public()
            return dict(verified=False,opened=False,live=False,lots=[],now=int(time.time()))
        cid=verify(data.get('proof'),secret,time.time(),info)
        throttle('member:'+cid,50)
        if action not in ('role','view','open'):throttle('change:'+cid,15)
        if action=='offerBatch':throttle('offerBatch:'+cid,5)
        info['signed_member_verified']=True
        manager=is_manager(secret,cid)
        # Account navigation needs no bids, store contacts, or writes. Management
        # requests continue to verify identity and permissions independently.
        if action=='role':
            role=dict(verified=True,manager=manager)
            if not manager:
                import scm_access
                role.update(scm_access.account_roles(engine,cid))
            photos=getattr(engine,'grading_photos',None)
            if not manager and photos and photos.ready and photos.role(cid):role['gradingCamera']=True
            return role
        require(not manager or action not in ('emailSave','phoneSave','bid','offer','offerBatch','winCheckout','winBatch','winReceipt'),'owner_bid',403)
        if engine and engine.ready():
            email=None
            if action=='outbidMail':
                import scm_outbid
                require(not manager,'forbidden',403)
                require(getattr(engine.db,'bid_mode',False),'offline')
                return scm_outbid.save(engine.db,cid,data)
            if action in ('emailSave','phoneSave'):
                require(getattr(engine.db,'bid_mode',False),'offline')
                from scm_contact import save, save_phone
                if action=='phoneSave':return save_phone(engine,cid,data.get('phone'))
                return save(engine,cid,data.get('email'))
            if getattr(engine.db,'bid_mode',False):
                from scm_signup import action as auto_phone, claim
                import scm_sms
                if action=='view' and not manager and scm_sms.ready():
                    claim(engine,secret,cid)
                if action in ('phoneRequest','phoneConfirm'):
                    from scm_phone import member, mode
                    require(not manager,'owner_bid',403)
                    require(mode()!='contact','changed')
                    if mode()=='sms':return auto_phone(engine.db,secret,data,cid)
                    return member(engine.db,secret,cid,data)
                require(action in ('view','withdraw','revoke','offer','offerBatch','winCheckout','winBatch','winReceipt'),'offline')
                if not manager and action in ('view','withdraw','revoke'):
                    from scm_contact import profile, with_sapo_phone
                    email,sapo_mask=profile(engine,cid)
            if action=='directQR' and data.get('preview') is True:
                require(manager,'forbidden',403)
                from scm_checkout import inspect_expired
                return inspect_expired(engine,cid,data.get('code'))
            if manager and action in ('join','maxBid','topup'):
                from scm_exercise import find
                require(type(data.get('lot')) is str,'invalid',400)
                with engine.db.tx() as tx:
                    require(find(engine.db,tx,data['lot']),'owner_bid',403)
            # Old public tabs must not generate more server-side Sapo orders.
            if action in ('bid','practiceBid','join'):
                require(data.get('method')!='qr','offline')
            if action=='directQR' and data.get('refreshOnly') is not True:
                from scm_public import PRIVATE
                require(type(data.get('code')) is str,'invalid')
                with engine.db.tx() as tx:
                    require(tx.one("""SELECT 1 FROM scma_intent WHERE code=? AND cid=?
                           AND (oid IS NOT NULL OR lot=?)""",data['code'],cid,PRIVATE),'offline')
            result=engine.handle(cid,data)
            if action=='winReceipt':return result
            # Store order IDs belong to the private fulfilment and owner APIs only.
            for lot in result.get('lots',[]):
                lot.pop('orderId',None)
            result['manager']=manager
            if email is not None:
                result['email']=email
                if result.get('phone'):with_sapo_phone(result['phone'],sapo_mask)
            if manager:
                result.pop('outbidMail',None)
                phone=result.pop('phone',None)
                if phone:result['phoneMode']=phone.get('mode')
            if action=='view' and data.get('desk') is True and not os.environ.get('SCM_AUCTION_OWNER_REF'):
                result['accountRef']=account_ref(secret,cid)
            return result
        require(action=='view','offline',503)
        with httpx.Client(auth=(key,secret),timeout=8,trust_env=False,follow_redirects=False) as c:
            since=load_member(c,cid,action=='open')
        info['member_storage']='available'
        return dict(verified=True,opened=bool(since),since=since,live=False,wallet=None,lots=[],now=int(time.time()))
    @mcp.custom_route('/scm/auction/v1',methods=['POST','OPTIONS'])
    async def member_api(request):
        if request.headers.get('origin')!=origin:return Response(status_code=403,headers=default)
        if request.method=='OPTIONS':return Response(status_code=204,headers=headers)
        try:
            require(request.headers.get('content-type','').split(';')[0].strip().lower()=='application/json','invalid',415)
            size=request.headers.get('content-length','0')
            # 20 long lot IDs with versions and signed Sapo proof can exceed
            # the normal 2 KiB. Only grant the larger limit to this operation.
            require(size.isdecimal() and int(size)<=4096,'invalid',413)
            chunks=bytearray()
            async for chunk in request.stream():
                require(len(chunks)+len(chunk)<=4096,'invalid',413)
                chunks.extend(chunk)
            try:data=json.loads(chunks)
            except (UnicodeError,ValueError,RecursionError):raise Stop('invalid',400)
            require(type(data) is dict,'invalid',400)
            require(data.get('op')=='offerBatch' or max(int(size),len(chunks))<=2048,'invalid',413)
            if data.get('op') in ('signupRequest','signupConfirm'):
                throttle(data['op']+':'+str(request.client.host if request.client else 'unknown'),
                         12 if data.get('op')=='signupRequest' else 40)
            return JSONResponse(await run_in_threadpool(handle,data),headers=headers)
        except Stop as exc:
            if exc.reason in ('member_store','registration','account','session'):info['last_check']=exc.reason
            return JSONResponse({'error':exc.reason},status_code=exc.status,headers=headers)
        except Exception:
            return JSONResponse({'error':'service'},status_code=503,headers=headers)
