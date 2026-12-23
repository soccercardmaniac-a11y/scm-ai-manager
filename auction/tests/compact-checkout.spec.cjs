// Integration fixture: node --test auction/tests/compact-checkout.spec.cjs
// Requires Playwright Chromium (or SCM_CHROMIUM). All pages are fulfilled
// locally. No shop sessions, third-party pages, real orders or transfers.
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const {join}=require('node:path');
const {chromium}=require('playwright');
const shop='https://shop.test';
const code='SCMA'+'F'.repeat(24);
const buyer='buyer@example.test';
const product='SCM · Đặt cọc tham gia đấu giá 20.000đ';
const qr='#paymentMethod-7665769',manual='#paymentMethod-manual';

function form({province=false,hanoi='available',qrSelected=false,qrDisabled=false,qrLabel='Chuyển khoản QR tự động',
 invalid=false,shipping=false,note=code,amount='20.000₫',name=product,email=buyer}){
 const field=(id,label,html)=>'<div class="field"><div class="field__input-wrapper"><label for="'+id+'">'+label+'</label>'+html+'</div></div>';
 const input=(id,label,value='')=>field(id,label,'<input id="'+id+'" name="'+id+'" value="'+value+'">');
 const select=(id,label,options='')=>field(id,label,'<select id="'+id+'" name="'+id+'"><option value="">---</option>'+options+'</select>');
 // Use nonstandard IDs to ensure the province is resolved from the actual options.
 const cities='<option value="31" '+(province?'selected':'')+'>Đà Nẵng</option>'+
  (hanoi==='absent'?'':'<option value="72" '+(hanoi==='disabled'?'disabled':'')+'>Hà Nội</option>');
 return `<!doctype html><html lang="vi"><meta charset="UTF-8"><body>
 <form method="post" action="/checkout/test" id="checkoutForm">
 <section class="section"><div class="section__header"><div class="layout-flex">
 <h2 class="section__title">Thông tin nhận hàng</h2></div></div><div class="fieldset">
 ${field('customer-address','Sổ địa chỉ','<select id="customer-address"><option value="">Địa chỉ khác...</option>'+(province?'<option value="45" selected>Địa chỉ đã lưu</option>':'')+'</select>')}
 ${field('email','Email','<input id="email" disabled value="'+email+'">')}
 ${input('billingName','Họ và tên','Test User')}
 ${input('billingPhone','Số điện thoại (tùy chọn)')}
 ${input('billingAddress','Địa chỉ (tùy chọn)',province?'Địa chỉ đã lưu':'')}
 ${select('billingProvince','Tỉnh thành',hanoi==='deferred'?'':cities)}
 ${select('billingDistrict','Quận huyện (tùy chọn)')}
 ${select('billingWard','Phường xã (tùy chọn)')}
 </div></section>
 <div class="fieldset">${field('note','Ghi chú (tùy chọn)','<textarea name="note" id="note">'+note+'</textarea>')}</div>
 ${shipping?'<input name="shippingMethod" type="radio" checked>':''}
 <section><h2>Thanh toán</h2>
 <input id="paymentMethod-7665769" name="paymentMethod" type="radio" value="7665769" ${qrSelected?'checked':''} ${qrDisabled?'disabled':''}>
 <label for="paymentMethod-7665769">${qrLabel}</label>
 <input id="paymentMethod-manual" name="paymentMethod" type="radio" value="888">
 <label for="paymentMethod-manual">Chuyển khoản thủ công</label>
 </section>
 <table><tbody><tr class="product"><th class="product__description"><span class="product__description__name">${name}</span></th></tr>
 <tr class="total-line payment-due"><td><span class="payment-due__price">${amount}</span></td></tr></tbody></table>
 <button type="submit" class="btn btn-checkout">Đặt hàng</button>
 </form>
 <script>
 if(${invalid})document.getElementById('billingName').closest('.field').classList.add('field--error');
 if(${hanoi==='deferred'})setTimeout(()=>{
  const select=document.getElementById('billingProvince');
  select.add(new Option('Đà Nẵng','31'));
  select.add(new Option('Hà Nội','72'))
 },200);
 const snapshot=()=>Array.from(document.querySelectorAll('input,select,textarea'),e=>[e.id,e.name,e.value,e.disabled,e.checked]);
 window.original=snapshot();window.snapshot=snapshot;
 for(const event of ['click','change'])document.addEventListener(event,e=>{
  if(e.target.matches('input[type=radio],select'))parent.fieldEvents.push([event,e.target.id,e.target.value])
 },true);
 document.addEventListener('submit',e=>{e.preventDefault();parent.submissions++},true)
 </script></body></html>`
}

const shell=`<!doctype html><html lang="vi"><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
 <style>${readFileSync(join(__dirname,'../member.css'),'utf8')}</style>
 <section id="scm-live"><dialog id="sl-modal"><div class="sl-head"><h2 id="sl-dialog-title"></h2>
 <button type="button" data-sl="close">Đóng</button></div><div id="sl-body"></div><p id="sl-error"></p></dialog></section></html>`;
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{if(browser)await browser.close()});

async function mount(t,options={}){
 const page=await browser.newPage({viewport:{width:options.width||390,height:844},serviceWorkers:'block'});
 page.setDefaultTimeout(4000);
 const unexpected=[];
 page.on('pageerror',err=>unexpected.push(err.message));
 await page.route('**/*',route=>{
  const req=route.request(),url=new URL(req.url());
  if(req.method()==='GET'&&url.origin===shop){
   if(url.pathname==='/dau-gia')return route.fulfill({contentType:'text/html',body:shell});
   if(url.pathname==='/checkout')return route.fulfill({contentType:'text/html',body:form(options),
       headers:options.csp?{'Content-Security-Policy':"frame-ancestors 'none'"}:{}});
   if(url.pathname==='/checkout/receipt')return route.fulfill({contentType:'text/html',body:'<h1>Mock QR receipt</h1>'});
  }
  unexpected.push([req.method(),url.pathname]);
  return route.abort()
 });
 t.after(async()=>{
  try{
   assert.deepEqual(unexpected,[]);
   assert.equal(await page.evaluate(()=>window.submissions),0);
   if(options.blocked)assert.deepEqual(await page.evaluate(()=>window.fieldEvents),[])
  }finally{await page.close()}
 });
 if(options.mockTime)await page.clock.install();
 await page.goto(shop+'/dau-gia');
 await page.addScriptTag({path:join(__dirname,'../compact.js')});
 const mounted=await page.evaluate(({code,buyer,cartShipping})=>{
  window.submissions=0;window.fieldEvents=[];window.mockStatus='created';
  const modal=document.getElementById('sl-modal');
  const clock=()=>Math.floor(Date.now()/1000);
  const ticket={kind:'topup',status:'created',code,variant:'244307329',amount:20000,expires:clock()+300};
  const cart={item_count:1,note:code,currency:'VND',total_price:20000,total_discount:0,
   items:[{variant_id:244307329,sku:'SCM-AUCTION-HOLD-20000',quantity:1,price:20000,requires_shipping:cartShipping}]};
  const show=(title,...children)=>{
   document.getElementById('sl-dialog-title').textContent=title;
   document.getElementById('sl-body').replaceChildren(...children);
   if(!modal.open)modal.showModal()
  };
  show('Nạp ví SCM');
  return window.scmWalletPanel({modal,show,clock,ticket,buyer,reload(){},readCart:async()=>structuredClone(cart),
     view:async()=>({verified:true,wallet:{free:0,topup:{...ticket,status:window.mockStatus}}})})
 },{code,buyer,cartShipping:!!options.cartShipping});
 assert.equal(mounted,true);
 const frame=page.frameLocator('#sl-modal iframe');
 if(!options.blocked)await page.locator('#sl-modal iframe').waitFor({state:'visible'});
 return {frame,page}
}

async function checkDefaults(frame,{province=false,hanoi='available',qrSelected=false}={}){
 const result=await frame.locator('form').evaluate(f=>{
  const w=f.ownerDocument.defaultView;
  return {before:w.original,after:w.snapshot(),events:w.parent.fieldEvents}
 });
 // All values and input states except the two requested defaults must survive.
 const expected=result.before;
 const setHanoi=!province&&hanoi==='available';
 if(setHanoi)expected.find(e=>e[0]==='billingProvince')[2]='72';
 expected.find(e=>e[0]==='paymentMethod-7665769')[4]=true;
 assert.deepEqual(result.after,expected);
 assert.deepEqual(result.events.filter(([event,id])=>event==='change'&&id==='billingProvince'),
    setHanoi?[['change','billingProvince','72']]:[]);
 assert.deepEqual(result.events.filter(([event])=>event==='click'),
    qrSelected?[]:[['click','paymentMethod-7665769','7665769']])
}

for(const province of [false,true]){
 test(province?'Saved address and non-Hanoi province stay intact, QR is selected':'An empty billing province defaults to Hanoi and native QR',async t=>{
  const {frame,page}=await mount(t,{province,width:province?1280:390});
  const submit=frame.getByRole('button',{name:'Đặt hàng'});
  await submit.waitFor({state:'visible'});
  await frame.locator('#billingAddress').waitFor({state:'hidden'});
  for(const id of ['customer-address','email','billingName','billingPhone','billingAddress','billingProvince','billingWard','billingDistrict','note']){
   assert.equal(await frame.locator('#'+id).isVisible(),false,id)
  }
  assert.equal(await frame.locator('.payment-due__price').isVisible(),true);
  assert.equal(await frame.locator(qr).isVisible(),true);
  assert.equal(await frame.locator(qr).isChecked(),true);
  assert.equal(await submit.isEnabled(),true);
  await checkDefaults(frame,{province});
  await page.getByText('Xem đầy đủ',{exact:true}).click();
  await frame.locator('#billingAddress').waitFor({state:'visible'});
  await frame.locator('#billingProvince').waitFor({state:'visible'});
  await frame.locator('#note').waitFor({state:'visible'});
  await checkDefaults(frame,{province})
 })
}
for(const hanoi of ['absent','disabled']){
 test('Leave the province editable when Hanoi is '+hanoi,async t=>{
  const {frame}=await mount(t,{hanoi});
  await frame.locator('#billingProvince').waitFor({state:'visible'});
  await checkDefaults(frame,{hanoi})
 })
}
test('Leave preselected QR intact without clicking twice',async t=>{
 const {frame}=await mount(t,{qrSelected:true});
 await checkDefaults(frame,{qrSelected:true})
});
test('Use native Hanoi option when the province list arrives after initial load',async t=>{
 const {frame}=await mount(t,{hanoi:'deferred'});
 await frame.locator('#billingProvince option[value="72"]:checked').waitFor({state:'attached'});
 await frame.locator('#billingProvince').waitFor({state:'hidden'});
 await checkDefaults(frame)
});
for(const options of [{qrDisabled:true},{qrLabel:'Thanh toán khi nhận hàng'}]){
 test('Reject unavailable or mislabeled QR before setting defaults '+JSON.stringify(options),async t=>{
  const {page}=await mount(t,{...options,blocked:true});
  await page.getByText(/Chưa thể chọn Chuyển khoản QR tự động/).waitFor({state:'visible'});
  assert.equal(await page.locator('#sl-modal iframe').count(),0)
 })
}
test('An initial Sapo validation error keeps the full form and all existing values',async t=>{
 const {frame,page}=await mount(t,{invalid:true});
 await frame.locator('#billingAddress').waitFor({state:'visible'});
 await frame.locator('#billingProvince').waitFor({state:'visible'});
 assert.equal(await frame.locator('form').evaluate(f=>{
  const w=f.ownerDocument.defaultView;
  return JSON.stringify(w.snapshot())===JSON.stringify(w.original)
 }),true);
 assert.deepEqual(await page.evaluate(()=>window.fieldEvents),[])
});
test('User can change both defaults with Xem đầy đủ without a later reset',async t=>{
 const {frame,page}=await mount(t,{mockTime:true});
 await checkDefaults(frame);
 await page.getByText('Xem đầy đủ',{exact:true}).click();
 await frame.getByLabel('Tỉnh thành').selectOption({label:'Đà Nẵng'});
 await frame.locator(manual).check();
 await frame.locator('form').evaluate(f=>f.append(f.ownerDocument.createElement('div')));
 await page.clock.fastForward(8500);
 assert.equal(await frame.getByLabel('Tỉnh thành').inputValue(),'31');
 assert.equal(await frame.locator(manual).isChecked(),true);
 assert.equal(await frame.locator(qr).isChecked(),false)
});
test('Sapo validation restores hidden fields',async t=>{
 const {frame}=await mount(t,{province:true});
 await frame.locator('#billingAddress').waitFor({state:'hidden'});
 await frame.locator('#billingPhone').evaluate(input=>input.setAttribute('aria-invalid','true'));
 await frame.locator('#billingPhone').waitFor({state:'visible'});
 await frame.locator('#billingAddress').waitFor({state:'visible'});
 await checkDefaults(frame,{province:true})
});
test('Block physical items in the cart before compacting',async t=>{
 const {page}=await mount(t,{cartShipping:true,blocked:true});
 await page.getByText(/Giỏ hàng hoặc thời hạn nạp đã thay đổi/).waitFor({state:'visible'});
 assert.equal(await page.locator('#sl-modal iframe').count(),0)
});
for(const options of [{shipping:true},{note:'UNRELATED'},{name:'Toploader'},{amount:'35.000₫'},{email:'other@example.test'}]){
 test('Block unrelated checkout '+JSON.stringify(options),async t=>{
  const {page}=await mount(t,{...options,blocked:true});
  await page.getByText(/Đơn này không khớp/).waitFor({state:'visible'});
  assert.equal(await page.locator('#sl-modal iframe').count(),0)
 })
}
test('Framing denied by CSP offers Sapo without automatic redirect',async t=>{
 const {page}=await mount(t,{csp:true,blocked:true});
 await page.getByRole('button',{name:'Mở trang Sapo'}).waitFor({state:'visible'});
 assert.equal(await page.locator('#sl-modal iframe').isVisible(),false);
 assert.equal(page.url(),shop+'/dau-gia')
});
test('An order linked in another tab closes the unsubmitted checkout',async t=>{
 const {page}=await mount(t,{mockTime:true});
 await page.evaluate(()=>window.mockStatus='waiting');
 await page.clock.fastForward(8000);
 await page.getByText(/Sapo đã nhận đơn/).waitFor({state:'visible'});
 assert.equal(await page.locator('#sl-modal iframe').count(),0);
 assert.equal(await page.getByText(/Đã nạp/).isVisible(),false)
});
test('Receipt stays embedded until the server confirms payment',async t=>{
 const {page,frame}=await mount(t,{mockTime:true,province:true});
 // Simulate the provider's navigation without submitting a form or creating an order.
 await page.evaluate(()=>{window.mockStatus='waiting';document.querySelector('iframe').src='/checkout/receipt'});
 await frame.getByText('Mock QR receipt').waitFor({state:'visible'});
 await page.clock.fastForward(8000);
 await page.getByText(/Sapo đã nhận đơn/).waitFor({state:'visible'});
 assert.equal(await frame.getByText('Mock QR receipt').isVisible(),true);
 assert.equal(await page.getByText(/Đã nạp/).isVisible(),false);
 await page.evaluate(()=>window.mockStatus='paid');
 await page.clock.fastForward(8000);
 await page.getByText(/Đã nạp 20.000/).waitFor({state:'visible'});
 assert.equal(await page.locator('#sl-modal iframe').count(),0)
});
