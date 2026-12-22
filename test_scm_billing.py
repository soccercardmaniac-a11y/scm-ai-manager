"""End-to-end join against a simulated Sapo storefront and separate order API."""
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs
import httpx
import scm_checkout as pay
from scm_billing import province
from scm_identity import Stop
from scm_public import sweep
import test_scm_public as public
from test_scm_desk import OWNER,cmd

class Billing(unittest.TestCase):
    def setUp(self):
        self.s=public.Public()
        self.s.setUp()
        self.addCleanup(self.s.doCleanups)
        self.addCleanup(self.s.tearDown)
        self.lot=public.mutate(self.s.engine,OWNER,self.s.day_request('public'))['id']
        self.code=self.s.engine.handle(OWNER,cmd('join',lot=self.lot,method='qr',amount=20000))['ticket']['code']
        self.request={'op':'directQR','code':self.code}
        self.addCleanup(pay.cache.pop,self.code,None)
        self.addCleanup(pay.receipt_check.pop,self.code,None)
        self.posts=[]
        self.contact={'email':'buyer@example.org','billingName':'Test','savedBilling':{'province':'Thành phố Hà Nội'}}
        self.enterContext(patch.object(pay,'contact',return_value=self.contact))
        self.enterContext(patch.object(pay,'previous_billing',return_value=None))
        self.shop=httpx.Client(base_url=pay.HOST,transport=httpx.MockTransport(self.route))
        self.enterContext(patch.object(pay.httpx,'Client',return_value=self.shop))
        self.order=self.s.make_order(self.code)[2]
        self.order.update(financial_status='pending',paid_on=None)
        self.s.api.orders=[self.order]
        self.s.api.payment=[]
        self.s.t+=2

    def route(self,r):
        if r.url.path=='/checkout':
            if r.method=='GET':
                return httpx.Response(200,text="""<meta name="csrf-token" content="mock"><form method="post"><input type="hidden" name="_method" value="patch">
                  <input name="email"><input name="billingName"><input name="note">
                  <select name="billingProvince"></select><input name="billingAddress">
                  <input name="paymentMethod" value="7665769"></form>""")
            self.posts.append(parse_qs(r.content.decode()))
            self.assertEqual(r.headers.get('X-CSRF-Token'),'mock')
            self.assertEqual(r.headers.get('X-Requested-With'),'XMLHttpRequest')
            return httpx.Response(200,headers={'X-Next-Redirect':'/checkout/thankyou/sample'})
        if r.url.path.endswith('/sample'):return httpx.Response(200,text='<div>Payment</div>')
        return httpx.Response(200,json=dict(item_count=1,note=self.code,total_price=20000,
            items=[dict(variant_id=pay.VARIANT,quantity=1,requires_shipping=False)]))

    def test_billing_province_once_and_restart(self):
        self.assertEqual(province({'province':'TP. Hồ Chí Minh'}),'2')
        self.assertIsNone(province({'province_code':'20'}))
        first=self.s.engine.handle(OWNER,self.request)
        self.assertTrue(first['receiptPage'].endswith('/sample'))
        self.assertEqual(self.posts[0]['billingProvince'],['1'])
        self.assertNotIn('_method',self.posts[0])
        self.assertFalse(self.posts[0].get('billingAddress'))
        self.assertNotIn('shippingMethod',self.posts[0])
        self.assertEqual(self.posts[0]['note'],[self.code])
        pay.cache.clear()
        self.s.reopen()
        self.assertRaises(Stop,self.s.engine.handle,'22',self.request)
        self.assertEqual(self.s.engine.handle(OWNER,self.request),first)
        self.assertEqual(len(self.posts),1)
        self.assertFalse(self.s.db.snapshot(OWNER)['lots'][0]['held'])
        self.s.t+=301
        sweep(self.s.engine)
        with self.s.db.tx() as tx:self.assertIsNone(tx.one('SELECT 1 FROM scma_qr_view'))
        self.assertRaises(Stop,self.s.engine.handle,OWNER,self.request)

    def test_missing_province_before_cart(self):
        self.contact['savedBilling']={}
        for _ in range(2):
            self.assertEqual(self.s.engine.handle(OWNER,self.request)['provinces']['1'],'Hà Nội')
        self.assertFalse(self.posts)
        self.assertFalse(self.s.api.writes)
        self.assertRaises(Stop,self.s.engine.handle,OWNER,dict(self.request,province='999'))
        self.s.engine.handle(OWNER,dict(self.request,province='17'))
        self.assertEqual(self.posts[0]['billingProvince'],['17'])

    def test_unverified_order_never_exposed_or_posted_twice(self):
        self.order['customer']={'id':'22'}
        for _ in range(2):
            self.assertRaises(Stop,self.s.engine.handle,OWNER,self.request)
        self.assertEqual(len(self.posts),1)
        self.assertFalse(self.s.db.snapshot(OWNER)['lots'][0]['held'])

    def test_timeout_rechecks_only_original_order(self):
        with patch.object(pay,'verified_order',side_effect=httpx.ReadTimeout('pending')):
            self.assertRaises(Stop,self.s.engine.handle,OWNER,self.request)
        self.assertTrue(self.s.engine.handle(OWNER,self.request)['receiptPage'])
        self.assertEqual(len(self.posts),1)

    def test_inline_processing_status_reads_only(self):
        calls=[]
        def route(r):
            calls.append((r.method,r.url.path))
            if r.url.path.endswith('status'):
                return httpx.Response(200,json={'redirectUrl':'/checkout/thankyou/done'})
            return httpx.Response(200,text='Order received')
        client=type(self.shop)(base_url=pay.HOST,transport=httpx.MockTransport(route))
        self.addCleanup(client.close)
        response=httpx.Response(200,request=httpx.Request('POST',pay.HOST+'/checkout/one'),
          text="""<script>startPollingCheckoutStatus('/checkout/one/status')</script>""")
        with patch.object(pay.time,'sleep'):
            page=pay.official_page(client,response)
        self.assertEqual(page.url.path,'/checkout/thankyou/done')
        self.assertEqual(calls,[('GET','/checkout/one/status'),('GET','/checkout/thankyou/done')])
        with patch.object(pay.time,'sleep'),self.assertRaises(Stop):
            pay.official_page(client,httpx.Response(200,request=response.request,
                text="""<script>startPollingCheckoutStatus('https://example.org/checkout/one')</script>"""))
        self.assertEqual(len(calls),2)

    def test_http_200_form_can_have_real_pending_order(self):
        self.order.update(token='test-receipt-123',checkout_token='not-the-receipt')
        def route(r):
            if r.method=='POST' and r.url.path=='/checkout':
                self.posts.append(1)
                return httpx.Response(200,text='<form><input name="paymentMethod"></form>')
            if r.url.path.startswith('/checkout/thankyou/'):
                return httpx.Response(200,text='Mã đơn hàng')
            return self.route(r)
        self.shop._transport=httpx.MockTransport(route)
        with patch.object(self.s.api,'_find_orders',return_value=[]):
            self.s.api.observe(self.s.db.reconcile_list(),lambda *a:self.assertEqual(a[0],self.code))
        r=self.s.engine.handle(OWNER,self.request)
        self.assertTrue(r['receiptPage'].endswith('/thankyou/test-receipt-123'))
        self.assertEqual(self.s.engine.handle(OWNER,self.request),r)
        self.assertEqual(self.posts,[1])
        self.s.t+=310
        self.s.db.tick()
        self.assertRaises(Stop,self.s.engine.handle,OWNER,self.request)
        self.assertRaises(Stop,pay.inspect_expired,self.s.engine,'22',self.code)
        with patch.object(pay.httpx,'Client',return_value=type(self.shop)(base_url=pay.HOST,transport=httpx.MockTransport(route))):
            result=pay.inspect_expired(self.s.engine,OWNER,self.code)
            self.assertTrue(result['preview'])
            self.assertEqual(result['expires'],r['expires'])
        self.assertFalse(self.s.db.snapshot(OWNER)['lots'][0]['held'])
        self.assertEqual(self.posts,[1])

    def test_read_only_refresh_cannot_create_a_checkout_or_extend_expiry(self):
        readonly=dict(self.request,refreshOnly=True)
        self.assertRaises(Stop,self.s.engine.handle,OWNER,readonly)
        self.assertFalse(self.s.api.writes)
        self.assertFalse(self.posts)
        self.order.update(token='test-receipt-123',name='#1234',order_number=1234)
        receipts=[]
        def route(r):
            if r.url.path=='/checkout/thankyou/test-receipt-123':
                receipts.append(r.method)
                return httpx.Response(200,text='Đơn hàng #1234')
            return self.route(r)
        def shop():
            return type(self.shop)(base_url=pay.HOST,transport=httpx.MockTransport(route))
        with patch.object(pay.httpx,'Client',side_effect=lambda **kw:shop()),patch.object(pay,'payment_image',return_value=None):
            first=self.s.engine.handle(OWNER,self.request)
            self.assertEqual(first['orderNumber'],'1234')
            self.assertEqual(self.s.engine.handle(OWNER,readonly),first)
            self.assertEqual(receipts,['GET'])
            self.assertRaises(Stop,self.s.engine.handle,'22',readonly)
            pay.receipt_check[self.code]-=4
            with patch.object(pay,'payment_image',return_value='mock-provider-image'):
                second=self.s.engine.handle(OWNER,readonly)
                self.assertEqual(second['image'],'mock-provider-image')
                self.assertEqual(second['expires'],first['expires'])
                self.assertEqual(second['orderNumber'],first['orderNumber'])
                self.assertEqual(self.s.engine.handle(OWNER,readonly),second)
            self.assertEqual(receipts,['GET','GET'])
            self.s.t+=301
            self.assertRaises(Stop,self.s.engine.handle,OWNER,readonly)
        self.assertEqual(len(self.posts),1)
        self.assertFalse(self.s.db.snapshot(OWNER)['lots'][0]['held'])

    def test_read_only_recovery_of_timeout(self):
        self.order.update(token='receipt-abc')
        with self.s.db.tx() as tx:tx.do("INSERT INTO scma_inline VALUES(?,'pending')",self.code)
        self.assertTrue(self.s.engine.handle(OWNER,self.request)['receiptPage'].endswith('/thankyou/receipt-abc'))
        self.assertEqual(self.posts,[])
        self.assertEqual(self.s.api.writes,[])

    def test_nested_qr_and_non_qr_badges(self):
        import base64,struct,zlib
        def chunk(label,data):
            return struct.pack('>I',len(data))+label+data+struct.pack('>I',zlib.crc32(label+data))
        def png(n):
            raw=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',n,n,8,0,0,0,0))
            raw+=chunk(b'IDAT',zlib.compress(bytes((n+1)*n)))+chunk(b'IEND',b'')
            return 'data:image/png;base64,'+base64.b64encode(raw).decode()
        src=png(220)
        def parse(markup):return pay.payment_image(httpx.Response(200,text=markup))
        markup=f'<div class="payment-qr"><div><img src="{src}"></div></div>'
        self.assertEqual(parse(markup),src)
        self.assertIsNone(parse(f'<img class="qr-logo" src="{src}">'))
        self.assertIsNone(parse(f'<img src="{src}">'))
        self.assertIsNone(parse(markup+f'<img alt="QR" src="{png(180)}">'))

    def test_original_checkout_must_bind_order_and_amount_never_resubmit(self):
        order={'checkout_token':'original-checkout-123'}
        for location,markup,expected in [
            ('/checkout/payment/sample','Đơn hàng #1234 · 20.000₫','provider-image'),
            ('/checkout/payment/sample','Đơn hàng #12345 · 20.000₫',None),
            ('/checkout/payment/sample','Đơn hàng #1234 · 120.000₫',None),
            ('/checkout/payment/sample','Đơn hàng #1234 · 20.000₫ đã hết hạn',None),
            ('/checkout/payment/sample','Đơn hàng #1234 · 20.000₫ <input name="paymentMethod">',None),
            ('https://example.org/checkout/payment/other','Đơn hàng #1234 · 20.000₫',None),
            ('/cart','Đơn hàng #1234 · 20.000₫',None),
            ('/checkout/thankyou/example','Đơn hàng #1234 · 20.000₫',None)]:
            calls=[]
            def route(r):
                self.assertEqual(r.method,'GET')
                self.assertEqual(r.url.host,'scmhobbystore.com')
                self.assertTrue(r.url.path.startswith('/checkout/'))
                calls.append(r.url.path)
                if len(calls)==1:return httpx.Response(302,headers={'Location':location})
                return httpx.Response(200,text=markup,headers={'Content-Type':'text/html'})
            with type(self.shop)(base_url=pay.HOST,transport=httpx.MockTransport(route)) as client,patch.object(pay,'payment_image',return_value='provider-image'):
                report={}
                self.assertEqual(pay.native_payment(client,order,'1234',report),expected)
                self.assertEqual(len(calls),2 if location=='/checkout/payment/sample' else 1)
                self.assertNotIn('1234',str(report))
                self.assertNotIn(order['checkout_token'],str(report))

    def test_receipt_lookup_scope(self):
        sent=[]
        def route(r):
            sent.append((str(r.url),parse_qs(r.content.decode())))
            return httpx.Response(200,text='Order 3001')
        report={}
        order=dict(email='client@example.org',order_number=3001)
        with type(self.shop)(base_url=pay.HOST,transport=httpx.MockTransport(route)) as client:
            for path in ['https://example.org/checkout/authenticate/abcdefgh','/checkout','/cart','/checkout/authenticate/abcdefgh']:
                page=httpx.Response(200,request=httpx.Request('GET',pay.HOST+'/checkout/thankyou/abc'),
                  text=f'<form method="post" action="{path}"><input name="email"><input name="orderNumber"></form>')
                form=pay.PaymentForm()
                form.feed(page.text)
                pay.confirm_receipt(client,page,form,order,report)
        self.assertEqual(sent,[(pay.HOST+'/checkout/authenticate/abcdefgh',{'email':[order['email']],'orderNumber':['3001']})])
        self.assertNotIn(order['email'],str(report))

    def test_rejected_post_only_released_after_complete_no_order_check(self):
        from scm_order_recovery import release_empty_requests
        from test_scm_ledger import iso
        with self.s.db.tx() as tx:tx.do("INSERT INTO scma_inline VALUES(?,'pending')",self.code)
        earlier=dict(created_on=iso(self.s.t-600),total_price=35000)
        self.s.api.orders=[earlier]
        release_empty_requests(self.s.engine)
        self.assertIsNotNone(self.s.db.snapshot(OWNER)['lots'][0]['intent'])
        self.s.t+=320
        self.s.db.tick()
        for rows in ([],[dict(total_price=35000)], [dict(self.order,note=None),earlier], [self.order,earlier]):
            self.s.api.orders=rows
            release_empty_requests(self.s.engine)
            self.assertEqual(self.s.db.snapshot(OWNER)['lots'][0]['intent']['status'],'review')
        self.s.api.orders=[earlier]
        release_empty_requests(self.s.engine)
        self.assertIsNone(self.s.db.snapshot(OWNER)['lots'][0]['intent'])
        self.assertFalse(self.posts)
        self.assertFalse(self.s.api.writes)
