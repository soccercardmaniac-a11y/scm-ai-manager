// node --test auction/tests/wins.spec.cjs. Local routes only; no live credentials or orders.
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const {join}=require('node:path');
const {chromium}=require('playwright');
const js=readFileSync(join(__dirname,'../wins.js'),'utf8');
const css=readFileSync(join(__dirname,'../wins.css'),'utf8');
const shop='https://shop.test',api='https://scm-ai-manager.onrender.com/scm/auction/v1';
const now=1850000000,id='SCM-112233445566',sku='SCM-WIN-'+'B'.repeat(24),variant='123456789';
const win={id,title:'DAKA <script>alert(1)</script>',sale:true,winner:true,status:'won',price:111000,due:111000,end:now-15,paymentHours:12,deadline:now+43185};
const lease={verified:true,sku,variant,amount:win.price,expires:win.deadline};
const pending={...win,checkoutStatus:'pending'};
const receipt={verified:true,receiptPage:'https://scmhobbystore.com/checkout/thankyou/abcd1234-WXYZ_9876',orderNumber:'1087',expires:win.deadline};
const line={sku,variant_id:Number(variant),quantity:1,price:win.price,line_price:win.price};
const retail={sku:'TOPLOADER',variant_id:58585,quantity:2,price:35000,line_price:70000};
const cartOf=(...items)=>({currency:'VND',note:'Giữ nguyên ghi chú',item_count:items.reduce((n,l)=>n+l.quantity,0),
 total_price:items.reduce((n,l)=>n+l.line_price,0),items});
const boxes=['Juventus','Croatia','AC Milan','Hà Lan'].map((name,k)=>{
 const price=k===2?190000:170000;
 return {...win,id:'SCM-'+String(100+k).padStart(12,'0'),title:'1 Box DAKA '+name,
  end:win.end-360+120*k,deadline:win.deadline-360+120*k,price,due:price}
});
const batchOf=lots=>{
 const tickets=lots.map(i=>({lot:i.id,sku:'SCM-WIN-'+i.id.slice(4).repeat(2),
  variant:String(Number(i.id.slice(4))+100),amount:i.due,deadline:i.deadline,expires:i.deadline}));
 return {verified:true,tickets,expires:Math.min(...tickets.map(t=>t.expires))}
};
const lotLine=i=>{
 const t=batchOf([i]).tickets[0];
 return {sku:t.sku,variant_id:Number(t.variant),quantity:1,price:t.amount,line_price:t.amount}
};
const pages=[123456789,709876543],challenge='c'.repeat(48);
const signature=n=>'111.'+n+'.'+'a'.repeat(64);
const html='<!doctype html><html lang="vi"><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">'+
 '<section id="scm-wins" data-account="111"><h2>Giỏ thắng đấu giá</h2><div id="sw-list" aria-live="polite">Đang kiểm tra phiên thắng…</div>'+
 '<style>'+css+'</style><script>'+js+'</script></section></html>';
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{if(browser)await browser.close()});
async function mount(t,options={}){
 const page=await browser.newPage({viewport:{width:340,height:720},serviceWorkers:'block'});
 const f={page,views:0,tickets:0,receipts:0,adds:0,reads:0,navigated:0,errors:[],confirm:[],batches:[],cart:cartOf(),lots:[win],now,...options};
 page.setDefaultTimeout(3000);
 page.on('pageerror',err=>f.errors.push(String(err)));
 page.on('dialog',async d=>{f.confirm.push(d.message());if(f.accept)await d.accept();else await d.dismiss()});
 await page.route('**/*',async route=>{
  const req=route.request(),url=new URL(req.url());
  const json=data=>route.fulfill({json:data,headers:{'Access-Control-Allow-Origin':shop}});
  try{
   if(url.href===api){
    if(req.method()==='OPTIONS')return route.fulfill({status:204,headers:{
      'Access-Control-Allow-Origin':shop,'Access-Control-Allow-Methods':'POST','Access-Control-Allow-Headers':'content-type'}});
    assert.equal(req.method(),'POST');
    const body=req.postDataJSON();
    if(body.op==='challenge')return json({challenge,pages});
    assert.deepEqual(body.proof,{challenge,responses:pages.map(signature)});
    if(body.op==='view'){f.views++;return json({verified:true,lots:f.lots,now:f.now})}
    if(body.op==='winBatch'){
     assert.deepEqual(Object.keys(body).sort(),['lots','op','proof']);
     f.batches.push(body.lots);
     return json(f.batch||batchOf(body.lots.map(lot=>f.lots.find(i=>i.id===lot))))
    }
    if(body.op==='winReceipt'){assert.equal(body.lot,id);f.receipts++;return json(f.receipt||receipt)}
    assert.equal(body.op,'winCheckout');assert.equal(body.lot,id);f.tickets++;
    return json(f.ticket||lease)
   }
   if(req.resourceType()==='image'&&url.href===f.cover)return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="30" height="60"></svg>'});
   if(url.href===receipt.receiptPage){
    assert.equal(req.method(),'GET');f.navigated++;return route.fulfill({contentType:'text/html',body:'<p>Existing order</p>'})
   }
   assert.equal(url.origin,shop);
   if(req.method()==='GET'){
    if(url.pathname==='/cart')return route.fulfill({contentType:'text/html',body:html.replace('</html>',(f.native||'')+'</html>')});
    if(url.pathname==='/dau-gia'){
     const n=Number(url.searchParams.get('page'));assert.ok(pages.includes(n));
     const token=f.wrong?signature(n).replace('111.','222.'):signature(n);
     return route.fulfill({contentType:'text/html',body:'<template id="sl-proof">'+token+'</template>'})
    }
    if(url.pathname==='/cart.js'){f.reads++;return json(f.cart)}
    if(url.pathname==='/checkout'){
     f.navigated++;return route.fulfill({contentType:'text/html',body:'<p>Test checkout</p>'})
    }
   }
   if(req.method()==='POST'&&url.pathname==='/cart/add.js'){
    const params=Object.fromEntries(new URLSearchParams(req.postData()));
    const added=f.batches.length?f.lots.map(lotLine).find(l=>String(l.variant_id)===params.variantId):line;
    assert.deepEqual(params,{variantId:String(added.variant_id),quantity:'1'});
    f.adds++;
    f.cart=f.added||cartOf(...(f.cart.items||[]),added);
    if(f.failAt===f.adds)return route.abort();
    return json(added)
   }
   throw Error('Unexpected '+req.method()+' '+url.pathname)
  }catch(e){f.errors.push(String(e));return route.abort()}
 });
 t.after(async()=>{await page.close();assert.deepEqual(f.errors,[])});
 if(f.mockTime)await page.clock.install();
 await page.goto(shop+'/cart');
 await page.waitForFunction(()=>!document.getElementById('sw-list').textContent.includes('Đang kiểm tra phiên thắng'));
 f.pay=()=>page.locator('.sw-pay').click();
 f.status=()=>page.locator('#sw-list').innerText();
 f.error=()=>page.waitForFunction(()=>{const s=document.querySelector('.sw-notice')?.textContent;return s&&!s.startsWith('Đang kiểm tra giỏ hàng')});
 return f
}
test('Liquid-safe inline script, authenticated wins only, mobile countdown and no writes on load',async t=>{
 assert.doesNotMatch(js+css,/\{\{|\{%|<\/script|innerHTML|\/cart\/update|\/cart\/change/);
 const f=await mount(t,{lots:[win,{...win,winner:false,title:'Losing item'},{...win,sale:false,title:'Old deposit'}]});
 assert.match(await f.status(),/DAKA <script>alert\(1\)<\/script>/);
 assert.doesNotMatch(await f.status(),/Losing|deposit/);
 assert.equal(await f.page.locator('#sw-list script').count(),0);
 assert.match(await f.status(),/Còn 11:59:\d\d/);
 assert.match(await f.status(),/Keep Stack/);
 assert.equal(await f.page.evaluate(()=>document.body.scrollWidth<=window.innerWidth),true);
 assert.deepEqual([f.views,f.tickets,f.adds,f.reads],[1,0,0,0])
});
test('empty view has auction link and verifies identity again after BFCache restoration',async t=>{
 const f=await mount(t,{lots:[]});
 assert.equal(await f.page.getByRole('link',{name:/Xem phiên đấu giá/}).getAttribute('href'),'/dau-gia');
 assert.equal(await f.page.getByRole('link',{name:'Kho Keep Stack của tôi'}).getAttribute('href'),'/dau-gia?kho=1');
 f.lots=[win];
 await f.page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true})));
 await f.page.locator('.sw-pay').waitFor();
 f.wrong=true;
 await f.page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
 await f.page.getByText('Tải lại trang',{exact:true}).waitFor();
 assert.doesNotMatch(await f.status(),/DAKA/);
 assert.equal(f.tickets,0)
});
test('one explicit payment click, double click guarded, native checkout with exact verified variant',async t=>{
 const f=await mount(t,{cart:{items:null,item_count:'0',total_price:'0.0',note:'Giữ nguyên ghi chú'}});
 await f.page.evaluate(()=>{const b=document.querySelector('.sw-pay');b.click();b.click()});
 await f.page.waitForURL(shop+'/checkout');
 assert.deepEqual([f.tickets,f.adds,f.navigated,f.confirm.length],[1,1,1,0]);
 assert.equal(f.cart.note,'Giữ nguyên ghi chú')
});
test('retail requires explicit opt-in and displays combined amount',async t=>{
 const f=await mount(t,{cart:cartOf(retail)});
 await f.pay();await f.error();
 assert.deepEqual([f.adds,f.navigated],[0,0]);
 assert.match(f.confirm[0],/181\.000/);
 f.accept=true;await f.pay();await f.page.waitForURL(shop+'/checkout');
 assert.deepEqual(f.cart,cartOf(retail,line));
 assert.deepEqual([f.adds,f.navigated],[1,1])
});
test('mixed and normal carts show identical SCM terms without warehouse hints',async t=>{
 const supplies={...retail,sku:'SCM-SP-12345678'};
 for(const [partnerSupply,item] of [[true,retail],[false,supplies],[true,supplies],[false,retail]]){
  const f=await mount(t,{cart:cartOf(item),lots:[{...win,partnerSupply}]});
  assert.doesNotMatch(await f.status(),/Kho Supplies|đối tác|giao riêng|nhiều kho/);
  await f.pay();await f.error();
  assert.doesNotMatch(f.confirm[0],/mỗi kho|đối tác|giao riêng|nhiều kho/);
  assert.match(f.confirm[0],/Thanh toán một lần.*SCM sẽ gửi khi đủ hàng.*Keep Stack/);
  assert.deepEqual([f.adds,f.navigated],[0,0])
 }
});
test('existing winning line is reused without adding a duplicate',async t=>{
 const f=await mount(t,{cart:cartOf(line)});
 await f.pay();await f.page.waitForURL(shop+'/checkout');
 assert.deepEqual([f.tickets,f.adds,f.navigated],[1,0,1])
});
test('pending, review, preparing, expired, paid and collected lines never initiate payment',async t=>{
 const f=await mount(t,{lots:[
  {...win,checkoutStatus:'pending',orderId:'40501'},{...win,checkoutStatus:'review'},
  {...win,checkoutStatus:'preparing'},{...win,status:'expired',deadline:now-10},
  {...win,status:'paid',fulfillment:'stack'},{...win,status:'paid',fulfillment:'stack',collectedAt:now-20}
 ]});
 await f.page.locator('summary').click();
 assert.doesNotMatch(await f.status(),/40501|Sapo/);
 for(const label of ['Chờ xác nhận thanh toán','đối soát','Đang chuẩn bị','Đã hết hạn','SCM giữ miễn phí','Đã nhận hàng'])assert.ok((await f.status()).includes(label));
 assert.equal(await f.page.locator('.sw-pay').count(),0);
 assert.equal(f.tickets,0)
});
test('timer expires on server clock and polls after 30 seconds',async t=>{
 const f=await mount(t,{lots:[{...win,deadline:now+2}],mockTime:true});
 f.now+=3;f.lots=[{...win,status:'expired',deadline:now+2}];
 await f.page.clock.fastForward(3100);
 await f.page.getByText('Đã hết hạn thanh toán').waitFor();
 assert.equal(await f.page.locator('.sw-pay').count(),0);
 const count=f.views;
 f.lots=[];await f.page.clock.fastForward(31000);
 await f.page.getByText('Bạn chưa có món thắng đấu giá.').waitFor();
 assert.ok(f.views>count)
});
test('pending result after click removes the stale payment button',async t=>{
 const f=await mount(t,{ticket:{error:'pending'}});
 await f.pay();await f.page.getByText('Kiểm tra lại',{exact:true}).waitFor();
 assert.match(await f.status(),/đừng chuyển lại/);
 assert.equal(await f.page.locator('.sw-pay').count(),0);
 assert.deepEqual([f.adds,f.navigated],[0,0])
});
for(const [name,options] of Object.entries({
 'different winner SKU':{cart:cartOf({...line,variant_id:321})},
 'different winner without SKU':{cart:cartOf({...line,sku:null,variant_id:321,title:'SCM · Thanh toán phiên SCM-123 (chỉ người thắng)'})},
 'non-shippable item':{cart:cartOf({...line,requires_shipping:false})},
 'old deposit':{cart:cartOf({...line,sku:null,variant_id:244307329})},
 'discount':{cart:{...cartOf(retail),total_discount:2000}},
 'foreign currency':{cart:{...cartOf(),currency:'USD'}},
 'wrong quantity':{cart:cartOf({...line,quantity:2})},
 'wrong verified price':{ticket:{...lease,amount:1}},
 'mismatched sku':{cart:cartOf({...line,sku:'OTHER'})},
 'expired authorization':{ticket:{...lease,expires:now-1}},
 'changed retail after addition':{cart:cartOf(retail),added:cartOf({...retail,variant_id:99},line),accept:true},
 'incorrect total after addition':{added:{...cartOf(line),total_price:150000}},
 'note changed after addition':{added:{...cartOf(line),note:'Altered'}}
})){
 test('blocks '+name,async t=>{
  const f=await mount(t,options);
  await f.pay();await f.error();
  assert.equal(f.navigated,0);
  assert.equal(f.adds,options.added?1:0)
 })
}

test('mixed purchases show independent 12 and 24 hour payment windows',async t=>{
 const f=await mount(t,{lots:[win,{...win,id:'SCM-123456789ABC',paymentHours:undefined,deadline:win.end+86400}]});
 const rows=f.page.locator('.sw-row');
 assert.match(await rows.nth(0).innerText(),/12 giờ từ lúc thắng/);
 assert.match(await rows.nth(1).innerText(),/24 giờ từ lúc thắng/);
 assert.match(await rows.nth(1).innerText(),/Còn 23:59:/);
 assert.equal(f.tickets,0)
});

test('singles and mixed warehouse carts keep one payment without promising two parcels',async t=>{
 const single={...retail,sku:'SCM-SI-CARD-1',variant_id:58888};
 const supply={...retail,sku:'SCM-SP-CASE-1',variant_id:58889};
 for(const [won,items] of [[win,[single]],[{...win,partnerSingle:true},[retail,supply,single]],[{...win,partnerSupply:true},[single]]]){
  const f=await mount(t,{cart:cartOf(...items),lots:[won]});
  assert.doesNotMatch(await f.status(),/đối tác|Kho Supplies|giao riêng/);
  await f.pay();await f.error();
  assert.match(f.confirm[0],/một lần.*SCM sẽ gửi khi đủ hàng/);
  assert.doesNotMatch(f.confirm[0],/2 kiện|hai kiện|nhiều kho|giao riêng|đối tác/);
  assert.deepEqual([f.adds,f.navigated],[0,0])
 }
});

test('new win automatically appears from an empty cart after close with photo and VN date/time',async t=>{
 const cover=api.replace(/v1$/,'media/')+id+'/'+'c'.repeat(64)+'.jpg';
 const f=await mount(t,{mockTime:true,cover,lots:[{...win,status:'open',winner:false,leading:true,end:now+2}]});
 assert.equal(await f.page.locator('article').count(),0);
 f.now+=4;f.lots=[{...win,image:cover}];
 await f.page.clock.fastForward(4000);
 const item=f.page.locator('.sw-row');
 await item.waitFor();
 assert.equal(await item.locator('img').getAttribute('src'),cover);
 assert.equal(await item.locator('h3').textContent(),'Phiên 16/08/2028 07:53 · '+win.title);
 assert.equal(await item.getByRole('button').count(),1);
 assert.match(await f.status(),/Không thể xóa hoặc đổi số lượng/);
 assert.match(await f.status(),/không cần trả phí vận chuyển cho từng thẻ/);
 assert.deepEqual([f.tickets,f.adds,f.navigated,f.reads],[0,0,0,0]);
 assert.equal(await f.page.evaluate(()=>document.body.scrollWidth<=window.innerWidth),true)
});
test('history is paged, archived without an image and never charged again',async t=>{
 const f=await mount(t,{lots:Array.from({length:37},(_,k)=>({...win,id:'SCM-'+String(k).padStart(12,'0'),status:'paid',paid:true,fulfillment:'stack',photos:[],image:null}))});
 const rows=f.page.locator('.sw-row');
 assert.equal(await rows.count(),12);
 await f.page.getByRole('button',{name:'Xem thêm lịch sử'}).click();
 assert.equal(await rows.count(),24);
 assert.equal(await rows.locator('.sw-pay').count(),0);
 assert.deepEqual([f.tickets,f.adds,f.navigated],[0,0,0])
});

const copied={...win,checkoutSku:sku,checkoutVariant:variant};
const nativeRows='<div class="main-cart-page"><div class="cartpcstyle">'+
 ['toploader',sku.toLowerCase()].map((slug,n)=>'<div class="ajaxcart__product" data-line="'+(n+1)+'"><a href="/'+slug+'">'+slug+'</a>'+
 '<a href="#" role="button" class="cart__btn-remove remove-item-cart" data-line="'+(n+1)+'">Xóa</a></div>').join('')+
 '</div></div>';
test('on returning from checkout only the verified native copy is locked and opt-in separation preserves the debt',async t=>{
 const f=await mount(t,{lots:[copied],native:nativeRows,cart:cartOf(retail,line)});
 const separate=f.page.getByRole('button',{name:'Tách lượt thanh toán'});
 await separate.waitFor();
 assert.equal(await f.page.getByRole('button',{name:'Xóa'}).count(),1);
 assert.equal(await f.page.locator('.ajaxcart__product[data-line="1"]').isVisible(),true);
 assert.equal(await f.page.locator('.ajaxcart__product[data-line="2"]').isVisible(),false);
 assert.deepEqual([f.adds,f.tickets,f.navigated,f.confirm.length],[0,0,0,0]);
 const clicked=[];
 await f.page.exposeFunction('nativeClick',n=>{clicked.push(n);f.cart=cartOf(retail)});
 await f.page.evaluate(()=>document.querySelectorAll('.remove-item-cart').forEach(a=>a.addEventListener('click',evt=>{
  evt.preventDefault();window.nativeClick(a.dataset.line);a.parentElement.remove()
 })));
 await separate.click(); // confirm dismissed
 assert.deepEqual(clicked,[]);
 f.accept=true;await separate.click();
 await f.page.getByText(/^Đã tách lượt thanh toán/).waitFor();
 assert.deepEqual(clicked,['2']);
 assert.deepEqual(f.cart,cartOf(retail));
 assert.equal(await f.page.locator('.sw-pay').count(),1);
 assert.equal(await f.page.locator('time[data-end]').getAttribute('data-end'),String(win.deadline));
 assert.deepEqual([f.adds,f.tickets,f.navigated],[0,0,0])
});
test('stale native title, alias or line position alone cannot authorize changes to retail',async t=>{
 const f=await mount(t,{lots:[copied],native:nativeRows,cart:cartOf(retail,{...line,variant_id:54321})});
 await f.page.waitForFunction(()=>document.querySelector('.sw-row')!==null);
 assert.equal(await f.page.getByRole('button',{name:'Xóa'}).count(),2);
 assert.equal(await f.page.getByRole('button',{name:'Tách lượt thanh toán'}).count(),0);
 assert.deepEqual([f.tickets,f.adds,f.navigated],[0,0,0])
});
test('account or line change just before separation aborts Sapo action',async t=>{
 for(const change of ['account','line']){
  const f=await mount(t,{lots:[copied],native:nativeRows,cart:cartOf(retail,line),accept:true});
  const separate=f.page.getByRole('button',{name:'Tách lượt thanh toán'});
  await separate.waitFor();
  await f.page.evaluate(()=>document.addEventListener('click',evt=>{
   if(evt.target.matches('.remove-item-cart'))document.title='incorrect'
  }));
  if(change==='account')f.wrong=true;else f.cart=cartOf(line,retail);
  await separate.click();
  if(change==='account')await f.page.getByText('Tải lại trang',{exact:true}).waitFor();
  else await f.page.getByText(/Giỏ hàng đã thay đổi/).waitFor();
  assert.notEqual(await f.page.title(),'incorrect');
  assert.deepEqual([f.tickets,f.adds,f.navigated],[0,0,0])
 }
});
test('empty retail label is hidden without altering links and is restored after wins leave the cart',async t=>{
 const f=await mount(t,{native:'<div class="main-cart-page"><h3>Giỏ hàng của bạn đang trống!</h3><a href="/">Giỏ hàng trống</a></div>'});
 const empty=f.page.locator('.main-cart-page h3');
 await empty.waitFor({state:'hidden'});
 assert.equal(await f.page.locator('.main-cart-page a').isVisible(),true);
 assert.equal(await f.page.locator('.main-cart-page a').innerText(),'Giỏ hàng trống');
 await empty.evaluate(e=>e.textContent='Bạn chưa có sản phẩm nào trong giỏ hàng');
 await empty.waitFor({state:'hidden'});
 assert.equal(await f.page.locator('.sw-pay').count(),1);
 f.lots=[];await f.page.getByRole('button',{name:'Cập nhật'}).click();
 await empty.waitFor({state:'visible'});
 assert.equal(await empty.innerText(),'Bạn chưa có sản phẩm nào trong giỏ hàng');
 assert.deepEqual([f.adds,f.navigated,f.tickets,f.reads],[0,0,0,0])
});
const nativeEmpty='<section class="bread-crumb"><ul class="breadcrumb"><li><a href="/">Trang chủ</a></li><li><strong>Giỏ hàng</strong></li></ul></section>'+
 '<section class="main-cart-page main-container col1-layout"><div class="main container cartpcstyle"><div class="s-ui"><h1 class="s-title">Giỏ hàng</h1></div>'+
 '<div class="wrap_background_aside margin-bottom-40"><p>Giỏ hàng đang trống</p><p hidden>Bạn chưa có sản phẩm nào trong giỏ hàng</p></div></div></section>';
test('pending DAKA replaces the empty native cart, restores on retail changes and resumes a single existing order',async t=>{
 const others=[1,2,3].map(n=>({...win,id:'SCM-123456789AB'+n,checkoutStatus:'ready'}));
 const f=await mount(t,{lots:[...others,pending],native:nativeEmpty});
 const {page}=f;
 const resume=page.getByRole('button',{name:'Mở lại đơn thanh toán'});
 await resume.waitFor();
 assert.equal(await page.locator('.sw-pay:enabled').count(),3);
 assert.equal(await page.locator('.sw-resume').count(),1);
 assert.equal(await page.evaluate(()=>document.body.scrollWidth<=window.innerWidth),true);
 assert.match(await f.status(),/đừng chuyển lại/);
 assert.match(await f.status(),/mã QR/);
 assert.equal(await page.locator('.main-cart-page').isVisible(),false);
 assert.equal(await page.locator('.bread-crumb').isVisible(),false);
 await page.locator('.cartpcstyle').evaluate(e=>e.append(document.createElement('input')));
 await page.locator('.main-cart-page input').waitFor();
 assert.equal(await page.locator('.bread-crumb').isVisible(),true);
 await page.locator('.cartpcstyle').evaluate(e=>e.querySelector('input').remove());
 await page.locator('.main-cart-page').waitFor({state:'hidden'});
 await page.locator('.cartpcstyle p:not([hidden])').evaluate(e=>e.firstChild.data='Toploader');
 await page.getByText('Toploader').waitFor();
 await resume.evaluate(b=>{b.click();b.click()});
 await page.waitForURL(receipt.receiptPage);
 assert.deepEqual([f.receipts,f.tickets,f.adds,f.reads,f.navigated],[1,0,0,0,1])
});
test('receipt is never offered on review, expired, paid or paused lines; no active wins restores native cart',async t=>{
 const f=await mount(t,{native:nativeEmpty,lots:[{...pending,status:'expired',deadline:now-1},{...pending,status:'paid',paid:true}]});
 assert.equal(await f.page.locator('.main-cart-page').isVisible(),true);
 assert.equal(await f.page.locator('.sw-resume').count(),0);
 f.lots=[{...pending,paused:true},{...pending,checkoutStatus:'review'}];
 await f.page.getByRole('button',{name:'Cập nhật'}).click();
 await f.page.getByText('SCM đang đối soát').waitFor();
 assert.equal(await f.page.locator('.sw-resume').count(),0)
});
test('receipt requires a fresh account proof and refuses mismatched or unavailable links with a safe fallback',async t=>{
 const f=await mount(t,{lots:[pending]});
 const resume=f.page.locator('.sw-resume');
 const fallback=f.page.locator('.sw-notice a');
 for(const response of [
   {error:'pending'},{...receipt,receiptPage:receipt.receiptPage+'?x=1'},
   {...receipt,receiptPage:receipt.receiptPage.replace('.com/','.com.site.test/')},
   {...receipt,receiptPage:receipt.receiptPage+'/more'},
   {...receipt,expires:now-1},{...receipt,expires:win.deadline+1}
 ]){
  const count=f.receipts;f.receipt=response;
  await resume.click();await fallback.waitFor();
  assert.equal(f.receipts,count+1);
  assert.equal(await fallback.getAttribute('href'),'/account');
  assert.equal(await f.page.getByRole('button',{name:'Cập nhật'}).isVisible(),true);
  assert.deepEqual([f.navigated,f.tickets,f.adds,f.reads],[0,0,0,0])
 }
 f.wrong=true;await resume.click();
 await f.page.getByText('Tải lại trang',{exact:true}).waitFor();
 assert.equal(await resume.count(),0);
 assert.equal(f.receipts,6)
});
test('four DAKA boxes default to a 700k order, free shipping, one checkout, first deadline',async t=>{
 const batch=batchOf(boxes);batch.tickets.reverse();
 const f=await mount(t,{lots:boxes,batch,native:nativeEmpty});
 const panel=f.page.locator('.sw-batch');
 assert.equal(await f.page.getByRole('checkbox',{checked:true}).count(),4);
 assert.equal(await f.page.locator('.sw-pay').count(),4);
 assert.match(await panel.innerText(),/Đã chọn 4\/4/);
 assert.match(await panel.innerText(),/700\.000/);
 assert.match(await panel.innerText(),/Miễn phí giao hàng/);
 assert.match(await panel.innerText(),/1 mã QR/);
 assert.ok((await panel.innerText()).includes(new Intl.DateTimeFormat('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',dateStyle:'short',timeStyle:'medium'}).format(boxes[0].deadline*1000)));
 for(const width of [320,390,768,1440]){
  await f.page.setViewportSize({width,height:740});
  assert.equal(await f.page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
 }
 assert.equal(f.adds,0);
 await f.page.locator('.sw-submit').evaluate(b=>{b.click();b.click()});
 await f.page.waitForURL(shop+'/checkout');
 assert.deepEqual(f.batches,[boxes.map(i=>i.id)]);
 assert.deepEqual([f.tickets,f.adds,f.navigated,f.cart.total_price,f.cart.item_count],[0,4,1,700000,4])
});
test('SCM and two partner wins are combined, pending, paused and review rows stay separate',async t=>{
 const lots=[boxes[0],{...boxes[1],partnerSupply:true},{...boxes[2],partnerSingle:true},
  {...boxes[3],checkoutStatus:'pending'}, {...win,paused:true},{...win,checkoutStatus:'review'}];
 const f=await mount(t,{lots,cart:cartOf(lotLine(boxes[1]))});
 assert.equal(await f.page.locator('.sw-resume').count(),1);
 assert.equal(await f.page.getByRole('checkbox').count(),3);
 const panel=await f.page.locator('.sw-batch').innerText();
 assert.match(panel,/530\.000/);assert.match(panel,/đã có đơn/);assert.match(panel,/1 mã QR/);assert.doesNotMatch(await f.status(),/giao riêng|nhiều kho|đối tác|Kho Supplies/);
 await f.page.locator('.sw-submit').click();
 await f.page.waitForURL(shop+'/checkout');
 assert.deepEqual(f.batches,[boxes.slice(0,3).map(i=>i.id)]);
 assert.deepEqual([f.adds,f.navigated,f.receipts,f.cart.total_price],[2,1,0,530000])
});
test('custom selection, under-threshold shipping and opt-in retail purchase keep the exact cart',async t=>{
 const f=await mount(t,{lots:boxes,cart:cartOf(retail)});
 await f.page.getByRole('button',{name:'Bỏ chọn tất cả'}).click();
 const submit=f.page.locator('.sw-submit');
 assert.equal(await submit.isDisabled(),true);
 await f.page.getByRole('button',{name:'Chọn tất cả'}).click();
 await f.page.getByRole('checkbox').nth(3).uncheck();
 await f.page.getByRole('checkbox').nth(2).uncheck();
 assert.match(await f.page.locator('.sw-batch').innerText(),/20\.000₫ cho cả đơn/);
 assert.match(await submit.innerText(),/340\.000/);
 await submit.click();await f.error();
 assert.equal(f.adds,0);assert.match(f.confirm[0],/410\.000/);
 f.accept=true;await submit.click();await f.page.waitForURL(shop+'/checkout');
 assert.deepEqual(f.cart,cartOf(retail,...boxes.slice(0,2).map(lotLine)));
 assert.equal(f.navigated,1)
});
test('one receipt per grouped pending order, using earliest expiry even if leader closed later',async t=>{
 const early=boxes[0].deadline;
 const lots=[pending,{...boxes[0],checkoutStatus:'pending'}].map(i=>({...i,checkoutGroup:id,checkoutGroupSize:2,checkoutGroupDeadline:early}));
 const f=await mount(t,{lots,receipt:{...receipt,expires:early}});
 assert.equal(await f.page.locator('.sw-resume').count(),1);
 assert.equal(await f.page.locator('.sw-submit,.sw-pay').count(),0);
 assert.deepEqual(await f.page.locator('time').evaluateAll(rows=>rows.map(row=>Number(row.dataset.end))),[early,early]);
 await f.page.locator('.sw-resume').click();await f.page.waitForURL(receipt.receiptPage);
 assert.deepEqual([f.adds,f.receipts,f.navigated],[0,1,1])
});
test('retry after a partial batch response reuses both existing lines and never adds twice',async t=>{
 const f=await mount(t,{lots:boxes,failAt:2});
 const submit=f.page.locator('.sw-submit');
 await submit.click();await f.error();
 assert.equal(f.navigated,0);assert.equal(f.cart.item_count,2);
 await submit.click();await f.page.waitForURL(shop+'/checkout');
 assert.equal(f.navigated,1);assert.equal(f.adds,4);
 assert.deepEqual(f.cart,cartOf(...boxes.map(lotLine)))
});
test('rejects stale, mispriced, duplicate or incomplete batch tickets before writing',async t=>{
 const f=await mount(t,{lots:boxes});
 for(const change of [
  b=>b.tickets.pop(),b=>b.tickets[0].amount++,b=>b.tickets[0].lot=id,b=>b.tickets[0].deadline++,
  b=>b.tickets[0].sku=b.tickets[1].sku,b=>b.tickets[0].variant=b.tickets[1].variant,
  b=>b.expires++,b=>b.expires=b.tickets[0].expires=now-1
 ]){
  f.batch=batchOf(boxes);change(f.batch);
  await f.page.locator('.sw-submit').click();await f.error();
  assert.equal(f.adds,0);assert.equal(f.navigated,0)
 }
});
test('unexpected extra win, duplicate native line or changed cart blocks a batch checkout',async t=>{
 const item=lotLine(boxes[0]);
 const f=await mount(t,{lots:boxes,cart:cartOf(item,item)});
 const submit=f.page.locator('.sw-submit');
 await submit.click();await f.error();
 f.cart=cartOf(line);await submit.click();await f.error();
 assert.equal(f.adds,0);
 f.cart=cartOf();f.added=cartOf({...item,quantity:2,line_price:item.price*2});
 await submit.click();await f.error();assert.equal(f.adds,1);
 assert.equal(f.navigated,0)
});
test('selects at most twenty SCM wins and updates the selected total',async t=>{
 const lots=Array.from({length:21},(_,k)=>({...boxes[0],id:'SCM-'+String(201+k).padStart(12,'0')}));
 const f=await mount(t,{lots});
 assert.equal(await f.page.getByRole('checkbox',{checked:true}).count(),20);
 const boxesUI=f.page.getByRole('checkbox');
 assert.equal(await boxesUI.last().isDisabled(),true);
 await boxesUI.first().uncheck();
 assert.equal(await boxesUI.last().isEnabled(),true);
 assert.match(await f.page.locator('.sw-submit').innerText(),/3\.230\.000/)
});
test('retail and previous winner lines survive partial batch retry',async t=>{
 const f=await mount(t,{lots:boxes,cart:cartOf(retail,lotLine(boxes[2])),failAt:1,accept:true});
 const submit=f.page.locator('.sw-submit');
 await submit.click();await f.error();
 assert.equal(f.navigated,0);assert.equal(f.cart.item_count,4);
 await submit.click();await f.page.waitForURL(shop+'/checkout');
 assert.equal(f.navigated,1);assert.equal(f.adds,3);assert.equal(f.cart.total_price,770000);
 assert.equal(f.confirm.length,2);
 assert.deepEqual(f.cart,cartOf(retail,...[2,0,1,3].map(k=>lotLine(boxes[k]))))
});

test('Keep Stack links, shipping status and tracking stay separate from checkout',async t=>{
 const saved=boxes.map(b=>({...b,status:'paid',fulfillment:'stack',paid:true}));
 saved[1].stackShipment={state:'accepted'};
 saved[2].stackShipment={state:'sent',carrier:'GHN',tracking:'GHN-2026'};
 saved[2].collectedAt=now-10;
 saved[3].collectedAt=now-20;
 const f=await mount(t,{lots:saved});
 const ship=f.page.getByRole('link',{name:'Ship hàng Keep Stack',exact:true});
 assert.equal(await ship.count(),1);
 assert.equal(await ship.getAttribute('href'),'/dau-gia?kho=1');
 for(const label of ['20.000₫','SCM đang đóng gói','GHN-2026','Đã nhận hàng'])assert.ok((await f.status()).includes(label));
 assert.deepEqual([f.tickets,f.adds,f.navigated],[0,0,0])
});

test('buyer sees one neutral shipping status for every warehouse',async t=>{
 const lots=boxes.map((b,k)=>({...b,status:'paid',fulfillment:'ship',paid:true,partnerSingle:k===1,
   partnerSupply:k===2,deliveryStatus:['preparing','preparing','ready','sent'][k],deliveryTracking:k===3?'GHN-99112':'SECRET'}));
 const f=await mount(t,{lots});
 const details=await f.status();
 assert.match(details,/SCM đang chuẩn bị đơn và sẽ gửi khi đủ hàng/);
 assert.match(details,/SCM đã gom đủ hàng/);
 assert.match(details,/SCM đã gửi hàng/);
 assert.match(details,/Mã vận đơn GHN-99112/);
 assert.doesNotMatch(details,/SECRET/);
 assert.doesNotMatch(details,/đối tác|nhiều kho|Kho Supplies|giao riêng/);
 assert.deepEqual([f.tickets,f.adds,f.navigated],[0,0,0])
});
