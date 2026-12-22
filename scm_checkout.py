"""Isolated Sapo cart adapter. Never share a storefront client with the admin API."""
import time
import threading
import base64
import json
import re
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
import httpx
from scm_identity import HOST,require,Stop
from scm_evidence import canonical_id,vnd,HOLD,verdict,order_note,instant
from scm_billing import PROVINCES,province,previous_billing
from scm_bank import GATEWAY,METHOD,norm
from scm_public import checkout,PRIVATE
from scm_qr_trial import VARIANT

SCHEMA="""CREATE TABLE IF NOT EXISTS scma_inline(
  code TEXT PRIMARY KEY REFERENCES scma_intent(code), stage TEXT NOT NULL)"""
VIEW_SCHEMA="""CREATE TABLE IF NOT EXISTS scma_qr_view(
  code TEXT PRIMARY KEY REFERENCES scma_intent(code), payload TEXT NOT NULL, verified INTEGER NOT NULL)"""
cache={}
receipt_check={}
cache_lock=threading.Lock()

def private_ticket(engine,cid,data):
    """A single owner-initiated, non-public payment intent. Never start on deploy."""
    from scm_desk import ready
    from scm_public import preflight
    from scm_identity import load_member
    require(ready(engine) and data.get('confirm')=='privateQR' and
            data.get('amount')==HOLD and engine.info.get('qr_checkout')=='ready','confirm')
    db=engine.db
    def existing(tx):
        row=tx.one("SELECT code,cid,amount,expires,kind,status FROM scma_intent WHERE lot=?",PRIVATE)
        if not row:return None
        require(row.pop('cid')==cid and row['status'] in ('created','waiting')
                and row['expires']>db.now(),'expired')
        return row
    with db.tx() as tx:
        old=existing(tx)
        if old:return old
        member=tx.one('SELECT 1 FROM scma_member WHERE cid=?',cid)
    preflight(engine)
    contact(engine.provider,cid)
    if not member:
        with engine.provider.client() as c:since=load_member(c,cid,True)
        db.register(cid,since)
    with db.tx() as tx:
        old=existing(tx)
        if old:return old
        t=db.now()
        tx.do("""INSERT INTO scma_lot(id,title,image,start,stop,opening,step,status,price)
            VALUES(?,'Kiểm tra QR riêng','',?,?,1000000,1,'open',0)""",PRIVATE,t,t+300)
        lot=tx.one('SELECT * FROM scma_lot WHERE id=?',PRIVATE)
        code=db.ticket(tx,cid,lot,'deposit',t)
        tx.do("""INSERT INTO scma_staff_log(opid,cid,digest,at,action,subject)
            VALUES(?,?,'privateQR',?,'privateQR',?)""",code,cid,t,PRIVATE)
        return existing(tx)

class PaymentForm(HTMLParser):
    def __init__(self):
        super().__init__()
        self.controls={}
        self.forms=[]
        self.auto=False
        self.override=''
        self.images=[]
        self.required=[]
        self.region=None
        self.region_select=False
        self.has_override=False
        self.billing_ids=set()
        self.invalid=[]
        self.csrf=None
        self.hidden={}
        self.number_hint=''
        self.qr_wrappers=[]
    def handle_endtag(self,tag):
        if tag=='select':self.region_select=False
        if tag in ('div','section','figure','picture','span','td') and self.qr_wrappers:
            self.qr_wrappers.pop()
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ('div','section','figure','picture','span','td'):
            marker=' '.join(a.get(k) or '' for k in ('id','class')).lower()
            self.qr_wrappers.append(bool(re.search(r'qr[-_ ]?(?:code|image)|(?:payment|transfer)[-_ ]?qr',marker)))
        if tag=='form':
            self.forms.append((a.get('method','get').lower(),a.get('action','')))
        name=a.get('name') or ''
        if tag=='meta' and name.lower() in ('csrf-token','csrf_token','_csrf'):
            self.csrf=a.get('content')
        if tag=='img':
            link=a.get('src') or a.get('data-src') or ''
            label=' '.join(str(a.get(k) or '') for k in ('id','class','alt','title'))
            if any(self.qr_wrappers):label+=' qr-code'
            if 'qr' in (label+link[:64]).lower() or link.startswith('data:image/png;base64,'):
                self.images.append((label,link))
        if tag=='input' and name=='orderNumber':self.number_hint=a.get('placeholder') or ''
        if tag=='input' and name and a.get('type')=='hidden':
            self.hidden[name]=a.get('value') or ''
        if name=='_method':self.has_override=True
        if name=='_method' and (a.get('value') or '').upper() in ('PUT','POST','PATCH'):
            self.override=a['value']
        if tag=='select':
            self.region_select=name=='billingPhoneRegion'
        if tag=='option' and self.region_select and (a.get('value') or '').lower() in ('vn','84','+84'):
            self.region=a['value']
        if tag=='option' and (a.get('value') or '').isdigit():self.billing_ids.add(a['value'])
        if tag in ('input','textarea','select','button') and re.fullmatch(r'[\w.\[\]-]{1,50}',name):
            self.controls[name]=a.get('type') or tag
            if any(k in a for k in ('required','data-val-required','data-required')) or a.get('aria-required')=='true':
                self.required.append(name)
            if 'error' in (a.get('class') or '') or a.get('aria-invalid')=='true':self.invalid.append(name)
            if a.get('value')==METHOD:self.auto=True

def form_summary(form,page):
    action=form.forms[0][1] if len(form.forms)==1 else ''
    resolved=urljoin(str(page.url),action)
    return dict(method=form.override or ('other' if form.has_override else 'none'),region=form.region,
                post_to='same' if resolved==str(page.url) else 'checkout' if urlsplit(resolved).path=='/checkout'
                else 'within_checkout' if resolved.startswith(HOST+'/checkout/') else 'other',
                required=sorted(set(form.required)),invalid=sorted(set(form.invalid)),numeric_options=len(form.billing_ids),
                qr_radio=form.auto,shipping_options='shippingMethod' in form.controls)

def validation_errors(text):
    # Expose recognized field names only. No form values, labels or order data.
    parser=PaymentForm()
    parser.feed(text)
    errors=set(parser.invalid)
    for m in re.finditer(r'<(?:p|div|span)\b[^>]*class=["\'][^"\']*(?:field__message--error|field-validation-error|alert-danger|alert--danger)[^"\']*["\'][^>]*>([^<]+)',text,re.I):
        clue=m[0].casefold()
        names={'address':'địa chỉ','province':'tỉnh','district':'quận','phone':'điện thoại','ward':'phường','email':'email',
               'shipping':'vận chuyển','payment':'thanh toán','name':'họ tên','stock':'số lượng','challenge':'captcha'}
        found=[k for k,v in names.items() if v in clue or k in clue]
        if m[1].strip():errors.update(found or ['other'])
    return sorted(errors)

def load_page(c,path):
    url=urljoin(HOST,path)
    for _ in range(4):
        require(url.startswith(HOST+'/'),'domain')
        r=c.get(url)
        if not r.is_redirect:
            r.raise_for_status()
            return r
        url=urljoin(url,r.headers['location'])
    raise Stop('redirect')

def boot_cart(c,variant):
    require(canonical_id(variant),'variant')
    r=c.post('/cart/add.js',data={'variantId':variant,'quantity':'1'})
    r.raise_for_status()
    cart=c.get('/cart.js').raise_for_status().json()
    require(cart.get('item_count')==1 and len(cart['items'])==1 and
            canonical_id(cart['items'][0]['variant_id'])==str(variant),'cart')
    return cart

def contact(provider,cid):
    with provider.client() as c:
        obj=provider.read(c,'customers/'+cid+'.json')['customer']
    require(canonical_id(obj.get('id'))==cid,'account')
    addr=obj.get('default_address') or next((a for a in (obj.get('addresses') or []) if a.get('default')), {})
    phone=str(obj.get('phone') or addr.get('phone') or '').strip()
    name=' '.join(str(obj.get(k) or '').strip() for k in ('last_name','first_name')).strip()
    email=str(obj.get('email') or '').strip()
    require(name and re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email),'profile')
    fields=dict(email=email,billingName=name)
    if phone:fields.update(billingPhone=phone)
    fields['savedBilling']=addr
    return fields

def form_fields(c,customer,code,report):
    from scm_hold import SKU
    def check_cart(cart):
        items=cart.get('items') or []
        require(len(items)==1 and items[0].get('quantity')==1 and
                canonical_id(items[0].get('variant_id'))==VARIANT and items[0].get('sku') in (None,SKU) and
                items[0].get('requires_shipping') is not True and vnd(cart.get('total_price'))==HOLD
                and vnd(cart.get('total_discount',0))==0,'amount')
    check_cart(boot_cart(c,VARIANT))
    c.post('/cart/update.js',data={'note':code}).raise_for_status()
    current=c.get('/cart.js').raise_for_status().json()
    check_cart(current)
    require(current.get('note')==code,'note')
    page=load_page(c,'/checkout')
    form=PaymentForm()
    form.feed(page.text)
    require(len(form.forms)==1 and form.forms[0][0]=='post' and form.auto and
            {'email','paymentMethod','note','billingName'}<=form.controls.keys(),'provider_form')
    target=urljoin(str(page.url),form.forms[0][1])
    require(target.startswith(HOST+'/checkout') and re.match(r'^/checkout(?:/|$)',urlsplit(target).path),'provider_form')
    fields={k:v for k,v in customer.items() if k in ('email','billingName','billingPhone') and k in form.controls}
    if 'billingPhone' in fields and 'billingPhoneRegion' in form.controls:
        fields['billingPhoneRegion']=form.region or 'VN'
    saved=customer.get('savedBilling') or {}
    # This selector is hydrated by Sapo's client. It is server-required even
    # when the raw form has no options and no "required" attribute.
    report['store_qr_form']=form_summary(form,page)
    area=customer.get('billingProvince') or province(saved)
    if 'billingProvince' in form.controls:
        require(area in PROVINCES,'province')
        fields['billingProvince']=area
    for name,key in (('billingAddress','address1'),('billingDistrict','district_id'),('billingWard','ward_id')):
        if name not in form.required:continue
        value=saved.get(key)
        require(value and (key=='address1' or canonical_id(value)),'profile')
        fields[name]=str(value)
    for field in ('billingAddress','billingDistrict','billingWard'):
        if field in form.controls:fields.setdefault(field,'')
    fields.update(paymentMethod=METHOD,note=code)
    report['store_qr_billing']=dict(province='billingProvince' in fields,
                                    phone='billingPhone' in fields,shipping=False)
    # Sapo's handleCheckoutSubmit excludes _method and reductionCode.
    # _method=patch only recalculates the checkout, even on a perfect form.
    require(not form.has_override or form.override.lower()=='patch','provider_form')
    report['store_method']='POST'
    return target,fields,str(page.url),form.csrf

def response_shape(reply):
    """No values, order details, cookies or URLs in the status report."""
    raw=reply.text.lower()
    fields='paymentmethod payment-method ordernumber checkoutstatus checkout-status goto redirect thankyou processing checkout-token qrcode qr-code qr_code vietqr bank transfer mbbank qrimage base64 data:image data-qr payon payurl paymenturl payment_url payment-link paymentid 000201 5303704 location.href location.replace location.assign window.open window.location document.location submit() onload paymentgateway virtualaccount qrpro 970422 napas paymentprocessing processingurl paymentstatus gateway qrpay mb-bank partner payment-qr paymentqr checkoutpayment paymentlink'.split()
    names='location x-next-redirect x-redirect-url x-redirect x-location x-sapo-redirect x-next-url x-checkout-redirect refresh x-checkout-token x-next-step x-url x-return-url x-payment-url content-location'.split()
    out=dict(flags=[k for k in fields if k in raw],headers=[k for k in names if k in reply.headers],
             counts={k:len(re.findall('<'+k+r'\b',raw)) for k in 'img iframe script canvas object button form input meta'.split()},
             marker=[k for k in ('hết hạn','không thể','lỗi','đã được tạo','thanh toán lại','thanh toán ngay','đang chuyển','đang xử lý','chưa được','tạo mã','quét mã','xem mã','đặt hàng thành công','tạo đơn','liên kết','chuyển hướng','hệ thống','đơn thành công','hết hàng','bắt buộc','vui lòng kiểm tra','không thành công','không hợp lệ') if k in raw])
    out['hosts']=[h for h in ('mysapo.net','sapo.vn','mbbank.com.vn','bizweb.vn','sapoapps.vn','vietqr.io','vietqr.vn','payon.vn','dktcdn.net','pay.sapo.vn','payos.vn') if h+'/' in raw]
    out['signals']=[k for k in ('startpollingcheckoutstatus','page.visit','refreshon','paymentmethod-7665769','startpoll','thankyouurl','checkoutform','payment-icon--33','checkoutprocessing','paynow','pending','error-message','alert--danger','alert-danger','alert--warning','payment-error','paymenterror','processingcheckout','paymentpending','authentication','transaction','verification','window.open','payment-popup','transactionid','progress','popup','paymentfailed','redirecturl','callback') if k in raw]
    out['routes']=[k for k in ('/checkout/','/payment/','/payments/','/processing','/thankyou','/gateway','/redirect','/transaction','/orders/','/confirm','/bank','/qr','/pay/','/mbbank','/session/','/status') if k in raw]
    return out

def submit_checkout(c,target,fields,referer,csrf=None):
    headers={'Origin':HOST,'Referer':referer,'X-XHR-Referer':referer,
             'X-Requested-With':'XMLHttpRequest','Accept':'text/html, application/xhtml+xml, application/xml',
             'Content-Type':'application/x-www-form-urlencoded; charset=UTF-8'}
    if csrf:headers['X-CSRF-Token']=csrf
    return c.post(target,data=fields,headers=headers)

def follow_checkout(c,link,base,initial=None):
    for _ in range(6):
        target=urljoin(base,link)
        require(target.startswith(HOST+'/checkout/'),'provider_form')
        page=initial if initial is not None else load_page(c,target)
        initial=None
        if page.headers.get('X-Next-Redirect'):
            link=page.headers['X-Next-Redirect']
            base=str(page.url)
            continue
        if 'thankyou' in page.url.path.lower():return page
        if 'processing' not in page.url.path.lower() and 'startPollingCheckoutStatus(' not in page.text:return page
        # Sapo can queue the order. Only read its status, never resubmit.
        time.sleep(1)
        poll=re.search(r"""startPollingCheckoutStatus\(\s*["']([^"']+)["']""",page.text)
        status=urljoin(str(page.url),poll.group(1)) if poll else str(page.url)
        require(status.startswith(HOST+'/checkout/'),'provider_form')
        rsp=c.get(status,headers={'X-Requested-With':'FetchApiRequest'})
        link=rsp.headers.get('X-Next-Redirect') or rsp.headers.get('location')
        if not link:
            rsp.raise_for_status()
            if 'thankyou' in rsp.url.path.lower():return rsp
            if 'json' in rsp.headers.get('content-type',''):
                obj=rsp.json()
                if isinstance(obj,dict):
                    link=next((obj[k] for k in ('redirectUrl','redirect_url','redirect','returnUrl') if isinstance(obj.get(k),str)),None)
        link=link or str(page.url)
        base=status
    return page

def official_page(c,r):
    if r.is_redirect:return follow_checkout(c,r.headers['location'],str(r.url))
    r.raise_for_status()
    for name in ('x-next-redirect','location','x-redirect','x-location'):
        link=r.headers.get(name)
        if link:return follow_checkout(c,link,str(r.url))
    if 'json' in r.headers.get('content-type',''):
        obj=r.json()
        require(isinstance(obj,dict),'provider_form')
        loc=next((obj.get(k) for k in ('redirectUrl','redirect_url','url','redirect','returnUrl')
                  if isinstance(obj.get(k),str)),None)
        require(loc and urljoin(HOST,loc).startswith(HOST+'/checkout/'),'provider_form')
        return follow_checkout(c,loc,str(r.url))
    if re.search(r"""startPollingCheckoutStatus\(\s*["']""",r.text) or 'processing' in r.url.path.lower():
        return follow_checkout(c,str(r.url),str(r.url),initial=r)
    return r

def verified_order(provider,q,db,report=None,*,historical=False):
    # Verify independently before displaying a QR. Receiving a code, visiting
    # a success URL or submitting a form never credits the wallet.
    with provider.client() as c:
        ids=set()
        if q.get('oid'):ids.add(q['oid'])
        for wait in (0,.75,1.5):
            if ids:break
            if wait:time.sleep(wait)
            recent=provider.read(c,'orders.json',limit=30,page=1)['orders']
            candidates=[]
            for o in recent:
                oid=canonical_id(o.get('id'))
                if not oid:continue
                if order_note(o)==q['code']:ids.add(oid)
                elif not order_note(o) and vnd(o.get('total_price'))==HOLD and (
                        q['created']<=instant(o.get('created_on'))<q['expires']):
                    candidates.append(oid)
            if not ids:
                for oid in candidates[:5]:
                    if order_note(provider.read(c,'orders/'+oid+'.json')['order'])==q['code']:ids.add(oid)
        if report is not None:report['store_qr_matches']=len(ids)
        require(len(ids)<=1,'review')
        require(ids,'pending')
        oid=next(iter(ids))
        o=provider.read(c,'orders/'+oid+'.json')['order']
        rows=provider.read(c,'orders/'+oid+'/transactions.json')['transactions']
        checks=dict(order=canonical_id(o.get('id'))==oid,pending=o.get('financial_status')=='pending' and
                    not o.get('paid_on') and all(r.get('status')=='pending' for r in rows),
                    gateway=norm(o.get('gateway'))==norm(GATEWAY),
                    method=not o.get('payment_method_id') or str(o['payment_method_id'])==METHOD,
                    verified=verdict(q,o,rows,provider.gateway,q['expires']-1 if historical else db.now())=='waiting')
        if report is not None:
            report['store_qr_checks']=checks
            report['store_qr_order']=dict(
                buyer=canonical_id(o.get('customer_id') or (o.get('customer') or {}).get('id'))==q['cid'],
                currency=o.get('currency')=='VND',total=vnd(o.get('total_price'))==HOLD,
                note=order_note(o)==q['code'],web=o.get('source_name')=='web',
                line=len(o.get('line_items') or [])==1,open=not (o.get('closed_on') or o.get('cancelled_on')),
                pending_tx=bool(rows and all(r.get('status')=='pending' for r in rows)),
                order_gateway=bool(o.get('gateway')),tx_gateway=any(norm(r.get('gateway'))==norm(GATEWAY) for r in rows))
        require(all(checks.values()),'review')
        return oid,o

def payment_image(page):
    parser=PaymentForm()
    parser.feed(page.text)
    candidates=set()
    for label,src in parser.images:
        if 'qr' not in label.lower() or re.search('logo|icon|badge',label,re.I):continue
        if re.fullmatch(r'data:image/png;base64,[A-Za-z0-9+/=]{100,260000}',src):
            try:raw=base64.b64decode(src.split(',',1)[1],validate=True)
            except ValueError:continue
            if raw.startswith(b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR') and raw[16:20]==raw[20:24] and 100<=int.from_bytes(raw[16:20],'big')<=1300:
                candidates.add(src)
    return next(iter(candidates)) if len(candidates)==1 else None

def confirm_receipt(client,page,form,order,report):
    """Use Sapo's order lookup form for this verified customer's own order only."""
    if len(form.forms)!=1 or not {'email','orderNumber'}<=form.controls.keys():return page
    method,path=form.forms[0]
    link=urljoin(str(page.url),path)
    target=urlsplit(link)
    email=order.get('email') or (order.get('customer') or {}).get('email')
    number=str(order.get('order_number') or order.get('name') or '').lstrip('#')
    summary=report['store_receipt_lookup']=dict(prefix='#' in form.number_hint)
    if not (method=='post' and link.startswith(HOST+'/') and
            re.fullmatch('/checkout/authenticate/[A-Za-z0-9_-]{8,128}',target.path)
            and not any(s in page.text.lower() for s in ('captcha','one-time-code','g-recaptcha'))
            and not {'paymentMethod','billingName','password','_method'}&form.controls.keys()
            and all(k in ('email','orderNumber') or kind in ('hidden','submit','button') for k,kind in form.controls.items())
            and number.isdecimal() and isinstance(email,str) and re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email)):
        return page
    headers={'Origin':HOST,'Referer':str(page.url)}
    if form.csrf:headers['X-CSRF-Token']=form.csrf
    values=dict(form.hidden,email=email,orderNumber=('#' if summary['prefix'] else '')+number)
    reply=client.post(link,data=values,headers=headers)
    summary['response']=reply.status_code
    summary['json']='json' in reply.headers.get('content-type','')
    if reply.is_redirect or reply.headers.get('X-Next-Redirect'):
        redirect=urljoin(link,reply.headers.get('X-Next-Redirect') or reply.headers['location'])
        if not redirect.startswith(HOST+'/checkout/'):return page
        summary['query']=bool(urlsplit(redirect).query)
        reply=load_page(client,redirect)
    if reply.status_code!=200:return page
    summary.update(number=number in reply.text,confirmation='name="orderNumber"' in reply.text,
                   qr='qr' in reply.text.lower(),same=reply.url.path==page.url.path,
                   failed=bool(validation_errors(reply.text)))
    return reply

def preview_shape(page,order,number):
    """Describe the structure of an owner's preview with fixed labels only."""
    raw=page.text.casefold()
    out=response_shape(page)
    paths='qr pay paid order paymentstatus polling paymentsuccess paymentprocessing payon cancellation failure checkout cart billing completed processingstatus mbbankqr mbbankvietqr qrpayment qrcode authenticate shipping auth login orderconfirmation paymentconfirm confirmation step finish external banktransfer banktransferqr transferqr transaction paynow paymentresult validate result thanks paymentrequest loading paymentretry retry pending mbbankpayment paymentgateway notification gateway waiting process processingpayment thankyou redirecttopayment paymentredirect paymentverification expired wait checking qrtransfer paymentinfo'.split()
    out['segments']=[p if p in paths else '*' for p in page.url.path.casefold().split('/') if p]
    out['query']=bool(page.url.query)
    out['matches']=[k for k,v in (('order',number),('oid',order.get('id')),('checkout',order.get('checkout_token')),('token',order.get('token')),('note',order_note(order))) if v and str(v) in page.text]
    out['same']=[k for k in ('token','checkout_token') if order.get(k) and order[k] in page.url.path]
    out['nodes']={tag:len(re.findall('<'+tag+r'\b',raw)) for tag in ('a','div','svg','use','path','canvas','rect','image','object','table','textarea','noscript')}
    keys='qr getqr refreshqr qrcode qr_code qr-code mbbank mb-bank vietqr payon callback paymenturl transfer 000201 sapopay sapo-payment vaaccount amount viet_qr bankcode paymentinfo orderid transactionid paymentorder order_id paymentid paymentdata payment_data payment-link transfercontent retry redirecturi redirecturl polling status fetch( axios xhr xmlhttprequest setinterval settimeout reload() hosted payment_status payment_status_url data-status data-token countdown pending failure checkout.min.js checkout.vendor.min.js createpayment nexturl checkpayment confirmorder waiting bankname startpolling paymentgateway mbpay checkstatus message generateqr payqr returnurl sapoqr error invalid timedout javascript:void paymenterror'.split()
    out['key']=[k for k in keys if k in raw]
    phrases='quét|thanh toán|mã đơn|chuyển tiền|giao dịch|chuyển khoản|nội dung|phương thức|ngân hàng|đang chờ|đang xử lý|vui lòng|đăng nhập|tiếp tục|đang chuyển|trở lại|xác nhận|cảm ơn|thành công|lỗi|chưa thanh toán|kiểm tra|hiện tại|không thể|cổng thanh toán|được tạo|thất bại|không tìm thấy|bấm vào|thử lại|chọn lại|mã qr|hỗ trợ|đang tạo|chưa hoàn thành|đặt hàng|tạo đơn|chờ xử lý|vận chuyển|sản phẩm|xác minh|địa chỉ|giỏ hàng|chuyển hướng|giây|bị hủy|xin lỗi|không khả dụng|thông báo|cọc đấu giá|còn lại|tải lại|đã hoàn tất|tự động|đã được|quá trình|hết thời gian|theo dõi|trang chủ|lưu ý|thao tác|trình duyệt|hết hàng|hỗ trợ thanh toán|khởi tạo|hoàn tất|quay lại|đã nhận|ghi nhận|chuyển trang|mở ứng dụng|nhập thông tin'.split('|')
    out['display']=[]
    class Reader(HTMLParser):
        hide=False
        def handle_starttag(self,tag,a):
            if tag in ('script','style'):self.hide=True
        def handle_endtag(self,tag):
            if tag in ('script','style'):self.hide=False
        def handle_data(self,text):
            if self.hide:return
            matching=[k for k in phrases if k in text]
            if matching and len(out['display'])<22:out['display'].append(matching[:6])
    Reader().feed(raw)
    return out

def native_payment(client,order,number,report,*,preview=False):
    """Read the original pending Sapo checkout, never resubmit or expose its form.

    Only accept a labelled QR from a payment page bound to the independently
    verified order. Never follow an untrusted payment URL or send new form
    data when navigating the original checkout.
    """
    token=order.get('checkout_token')
    if not isinstance(token,str) or not re.fullmatch('[A-Za-z0-9_-]{8,128}',token):return
    if not re.fullmatch('[0-9]{1,18}',number):return
    route=HOST+'/checkout/'+token
    seen=set()
    steps=[]
    report['store_native']=dict(steps=steps)
    for _ in range(4):
        if route in seen:return
        seen.add(route)
        u=urlsplit(route)
        if not route.startswith(HOST+'/checkout/') or not re.fullmatch(r'/checkout/[A-Za-z0-9_/-]{4,350}',u.path):
            steps.append('outside_checkout')
            return
        parts=u.path.casefold().split('/')
        kind=next((k for k in ('authenticate','thankyou','processing','payment','payments','complete','status','mbbank','bank','qr','transfer','error','confirm','redirect','failed','success','verify') if k in parts),'checkout' if token in u.path else 'other')
        steps.append(kind)
        if kind in ('thankyou','error','failed','complete','success'):return
        page=client.get(route,headers={'Cache-Control':'no-cache'})
        target=page.headers.get('X-Next-Redirect') or (page.headers.get('location') if page.is_redirect else None)
        if target:
            route=urljoin(route,target)
            continue
        if page.status_code!=200 or 'html' not in page.headers.get('content-type','').lower():return
        form=PaymentForm()
        form.feed(page.text)
        summary=report['store_native']
        if preview:
            try:summary['layout']=preview_shape(page,order,number)
            except Exception:pass
        summary.update(lookup='orderNumber' in form.controls,checkout='paymentMethod' in form.controls,
                       candidates=len(form.images),inline=bool(payment_image(page)))
        if {'paymentMethod','billingName','password','orderNumber'}&form.controls.keys():return
        content=' '.join(re.sub(r'<[^>]*>',' ',page.text).split())
        has_order=bool(re.search(r'(?:#|đơn hàng\s*:?\s*#?)\s*'+number+r'(?!\d)',content,re.I))
        amount=bool(re.search(r'(?<![0-9.,])20[., ]?000\s*(?:₫|đ|VND)(?!\w)',content,re.I))
        closed=bool(re.search('hết hạn|quá hạn|đã hủy|đã huỷ|đã thanh toán|đã nhận tiền|expired',content,re.I))
        summary.update(bound=has_order,amount=amount,closed=closed)
        if has_order and amount and not closed:return payment_image(page)
        return

def receipt_result(q,order,report,client=None,*,preview=False):
    # The order token, not the cart's checkout token, identifies the Sapo
    # thank-you page. It must come from the independently matched order.
    token=order.get('token')
    require(isinstance(token,str) and re.fullmatch('[a-zA-Z0-9_-]{8,128}',token),'qr_image')
    link=HOST+'/checkout/thankyou/'+token
    result=dict(verified=True,code=q['code'],amount=HOLD,expires=q['expires'],receiptPage=link)
    number=str(order.get('order_number') or order.get('name') or '').lstrip('#')
    if re.fullmatch('[0-9]{1,18}',number):result['orderNumber']=number
    if preview:result['preview']=True
    if client is not None:
        try:
            page=load_page(client,link)
            if str(page.url).split('?')[0]!=link:return result
            form=PaymentForm()
            form.feed(page.text)
            if 'orderNumber' in form.controls:
                page=confirm_receipt(client,page,form,order,report)
                form=PaymentForm()
                form.feed(page.text)
            number=str(order.get('order_number') or order.get('name') or '').lstrip('#')
            image=payment_image(page)
            report['store_receipt']=dict(number=bool(number and number in page.text),qr=bool(image),
                verify='orderNumber' in form.controls,qr_images=len(form.images))
            if image and number and number in page.text:
                result.pop('receiptPage')
                result['image']=image
        except (ValueError,Stop,httpx.HTTPError):pass
        if not result.get('image') and (preview or time.time()<q['expires']-2):
            try:
                image=native_payment(client,order,number,report,preview=preview)
                if image:
                    result.pop('receiptPage',None)
                    result['image']=image
            except (ValueError,Stop,httpx.HTTPError):pass
    return result

def inspect_expired(engine,cid,code):
    """Owner-only inspection of the owner's own no-sale trial. No new payment window."""
    from scm_desk import ready
    db=engine.db
    require(ready(engine) and db.desk and isinstance(code,str) and re.fullmatch('SCMA[A-F0-9]{24}',code),'invalid')
    with db.tx() as tx:
        q=tx.one("""SELECT i.* FROM scma_intent i JOIN scma_lot l ON l.id=i.lot
            JOIN scma_exercise e ON e.lot=l.id JOIN scma_inline x ON x.code=i.code
            WHERE i.cid=? AND i.code=? AND i.kind='deposit' AND i.amount=? AND i.variant=?
            AND i.status IN ('expired','review') AND i.expires<=? AND i.oid IS NOT NULL AND i.receipt IS NULL
            AND l.status='open' AND l.stop>? AND e.deposit=?
            AND NOT EXISTS (SELECT 1 FROM scma_hold h WHERE h.lot=l.id AND h.cid=i.cid)""",
            cid,code,HOLD,VARIANT,db.now(),db.now(),HOLD)
    require(q,'expired')
    _,order=verified_order(engine.provider,q,db,engine.info,historical=True)
    with httpx.Client(base_url=HOST,follow_redirects=False,trust_env=False,timeout=8) as c:
        return receipt_result(q,order,engine.info,c,preview=True)

def finalize(engine,q,result,client=None):
    db=engine.db
    code=q['code']
    oid,order=verified_order(engine.provider,q,db,engine.info)
    if not result or result.get('intermediate') or (result.get('receiptPage') and order.get('token')):
        result=receipt_result(q,order,engine.info,client)
    with db.tx() as tx:
        require(db.now()<q['expires'] and tx.do("""UPDATE scma_intent SET oid=?,status='waiting'
             WHERE code=? AND status IN ('created','waiting') AND (oid IS NULL OR oid=?)
             AND lot IN (SELECT id FROM scma_lot WHERE status='open' AND stop>?)""",
             oid,code,oid,db.now()).rowcount==1,'expired')
        tx.do("""INSERT INTO scma_qr_view VALUES(?,?,1) ON CONFLICT(code)
                 DO UPDATE SET payload=excluded.payload,verified=1""",code,json.dumps(result))
        stage='image' if 'image' in result else 'receipt'
        tx.do("UPDATE scma_inline SET stage=? WHERE code=?",stage,code)
    engine.info['store_qr_stage']=stage
    with cache_lock:
        cache[code]=result
        if 'receiptPage' in result:receipt_check[code]=time.monotonic()
        else:receipt_check.pop(code,None)
    return result

def transaction(engine,cid,code,choice=None,*,refresh_only=False):
    from scm_desk import ready
    db,api,report=engine.db,engine.provider,engine.info
    require(ready(engine) and db.desk and type(code) is str and re.fullmatch('SCMA[A-F0-9]{24}',code),'invalid')
    require(choice is None or type(choice) is str and choice in PROVINCES,'invalid')
    require(type(refresh_only) is bool and (not refresh_only or choice is None),'invalid')
    refresh=False
    with db.tx() as tx:
        q=tx.one("""SELECT i.* FROM scma_intent i JOIN scma_lot l ON i.lot=l.id
            WHERE i.cid=? AND i.code=? AND i.kind='deposit' AND i.amount=? AND i.variant=?
            AND i.status IN ('created','waiting') AND l.status='open' AND l.stop>? AND i.expires>?""",
            cid,code,HOLD,VARIANT,db.now(),db.now())
        require(q,'expired')
        with cache_lock:
            for old in list(cache):
                if cache[old]['expires']<=db.now():
                    cache.pop(old)
                    receipt_check.pop(old,None)
            if code in cache and q['oid'] and cache[code].get('image'):return cache[code]
        old=tx.one('SELECT stage FROM scma_inline WHERE code=?',code)
        saved=tx.one("SELECT * FROM scma_qr_view WHERE code=?",code)
        if refresh_only:
            require(saved and saved['verified'] and q['oid'] and q['status']=='waiting','pending')
        def select_area():
            return dict(verified=True,code=code,amount=HOLD,expires=q['expires'],provinces=PROVINCES)
        resume=old and old['stage'] in ('pending','qr_image','verifying','submitting') and not saved
        if saved:
            result=json.loads(saved['payload'])
            if saved['verified'] and q['oid']:
                if not result.get('receiptPage') or result.get('image'):return result
                # A receipt can precede the QR. Refresh only this verified order
                # without touching the cart or calling the order-creating POST.
                with cache_lock:
                    now=time.monotonic()
                    if code in cache and now-receipt_check.get(code,-10)<2:return cache[code]
                    cache[code]=result
                    receipt_check[code]=now
                refresh=True
            require(old and old['stage']!='review','review')
        elif not resume:
            if old and old['stage']=='province' and choice is None:return select_area()
            if old and old['stage']!='province':
                raise Stop(old['stage'] if old['stage'] in ('profile','provider_form','review','qr_image') else 'pending')
            require(q['status']=='created' and not q['oid'] and q['expires']>db.now()+12 and
                    not tx.one('SELECT 1 FROM scma_checkout WHERE code=?',code),'pending')
            if old:
                tx.do("UPDATE scma_inline SET stage='starting' WHERE code=?",code)
            else:tx.do("INSERT INTO scma_inline VALUES(?,'starting')",code)
    if refresh and not result.get('orderNumber'):
        # Some historical receipts don't carry a number or an API token.
        # Never synthesize a replacement checkout for them.
        return result
    if resume or refresh:
        # An existing submission, even one that timed out, must never POST again.
        with httpx.Client(base_url=HOST,follow_redirects=False,trust_env=False,timeout=8) as client:
            return finalize(engine,q,None,client)
    stage='starting'
    rejected_form=False
    def mark(value):
        nonlocal stage
        stage=value
        report['store_qr_stage']=value
        with db.tx() as tx:tx.do("UPDATE scma_inline SET stage=? WHERE code=?",value,code)
    try:
        if saved:
            stage='verifying'
            return finalize(engine,q,result)
        owner=contact(api,cid)
        area=choice or province(owner.get('savedBilling'))
        if not area and owner.get('savedBilling') is not None:
            try:area=previous_billing(db,api,cid)
            except (httpx.HTTPError,TypeError,ValueError,KeyError):pass
            if not area:
                mark('province')
                return select_area()
        if area:owner['billingProvince']=area
        checkout(engine,cid,code,direct=True)
        mark('cart')
        with httpx.Client(base_url=HOST,follow_redirects=False,trust_env=False,timeout=8) as c:
            request=form_fields(c,owner,code,report)
            with db.tx() as tx:
                from scm_public import eligible
                require(eligible(db,tx,cid,code) and db.now()<q['expires']-8,'expired')
            # Durable at-most-once marker before the sole order-creating POST.
            mark('submitting')
            reply=submit_checkout(c,*request)
            if q['lot']==PRIVATE:
                try:report['store_first']=response_shape(reply)
                except Exception:pass
            report['store_qr_response']=reply.status_code
            report['store_qr_format']=reply.headers.get('content-type','').split(';')[0][:40]
            report['store_qr_redirect']=bool(reply.headers.get('location') or reply.headers.get('X-Next-Redirect'))
            page=official_page(c,reply)
            report['store_post_qr']=dict(
                png='data:image/png' in page.text,iframe='<iframe' in page.text,
                qr='vietqr' in page.text.lower(),inline=bool(payment_image(page)),
                canvas='<canvas' in page.text,svg='<svg' in page.text)
            if ('name="paymentMethod"' in page.text and 'thankyou' not in page.url.path.lower()
                and not validation_errors(page.text) and page.url.path.startswith('/checkout/')
                and 'captcha' not in page.text.lower() and not payment_image(page)):
                # GET the same session, never submit the order another time.
                page=official_page(c,load_page(c,str(page.url)))
            report['store_qr_result']=dict(
                segments=len(page.url.path.split('/'))-1,
                checkout=page.url.path.startswith('/checkout/'),
                receipt='thankyou' in page.url.path.lower(),
                processing='processing' in page.url.path.lower(),
                qr='vietqr' in page.text.lower(),payment='paymentMethod' in page.text,
                challenge='g-recaptcha-response' in page.text.lower())
            is_receipt=bool(re.fullmatch(r'/checkout/(?:[^/]+/)?thankyou(?:/[^/]*)?/?',page.url.path,re.I))
            kind='thanks' if is_receipt else 'form' if 'name="paymentMethod"' in page.text else 'payment'
            report['store_qr_page']=kind
            if kind=='form' and not payment_image(page):
                errors=validation_errors(page.text)
                report['store_qr_validation']=errors
                if not errors:
                    mark('verifying')
                    return finalize(engine,q,None,c)
                rejected_form=bool(errors)
                if errors==['province']:
                    mark('province')
                    from scm_public import sweep
                    sweep(engine)
                    return select_area()
                raise Stop('provider_form' if rejected_form else 'pending')
            mark('verifying')
            result=dict(verified=True,code=code,amount=HOLD,expires=q['expires'])
            image=payment_image(page)
            if image:result['image']=image
            elif is_receipt and str(page.url).startswith(HOST+'/checkout/') and not page.url.fragment:
                result['receiptPage']=str(page.url)
            else:
                return finalize(engine,q,None,c)
            # Persist only the official checkout response, scoped to this
            # customer's one active intent. Never repeat POST after a timeout.
            with db.tx() as tx:
                tx.do("INSERT INTO scma_qr_view VALUES(?,?,0)",code,json.dumps(result))
            return finalize(engine,q,result,c)
    except Exception as exc:
        err=exc.reason if isinstance(exc,Stop) else 'pending' if stage in ('submitting','verifying') else 'provider_form'
        if stage=='submitting' and err=='provider_form' and not rejected_form:err='pending'
        report['store_qr_error_at']=stage
        mark(err)
        raise Stop(err) from None
