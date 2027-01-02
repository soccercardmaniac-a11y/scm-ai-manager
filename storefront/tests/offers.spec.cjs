const fs=require('node:fs'),assert=require('node:assert/strict'),test=require('node:test'),{chromium}=require('playwright');
const asset='https://scm-ai-manager.onrender.com/scm/offers.js?v=1',site='https://scmhobbystore.com';
const src=fs.readFileSync(__dirname+'/../offers.js','utf8'),now=1800000000;
const entry={id:'B123',rev:1,product:'100656459',variant:'222',title:'SCM Box',image:'javascript:alert(1)',option:'Xanh',listed:35000,price:28000,side:'buyer',state:'pending',expires:now+7200,updated:now};
const code='SCMO'+'ABCD1234'.repeat(3);
const accepted={...entry,state:'accepted'};
const cartLine={product_id:+entry.product,variant_id:+entry.variant,quantity:1,title:entry.title,product_name:entry.title,
 price:35000,price_original:35000,price_final:35000,line_price:35000,line_price_final:35000,line_price_original:35000,
 total_discount:0,properties:{},requires_shipping:true,sku:'SCM-REGULAR'};
function nativeForm(){
 return '<!doctype html><meta charset="utf-8"><form id="checkoutForm" action="/checkout/fixture" method="post">'+
  '<table><tr class="product"><td class="product__description__name">SCM Box</td><td class="product__price">35.000₫</td></tr></table>'+
  '<div class="order-summary__section--discount-code"><input name="reductionCode" id="reductionCode">'+
  '<button class="field__input-btn" type="button" disabled>Áp dụng</button></div><table>'+
  '<tr class="total-line--shipping-fee"><td>Keep Stack</td><td class="total-line__price">0₫</td></tr>'+
  '<tr><td>Tổng</td><td class="payment-due__price">35.000₫</td></tr></table>'+
  '<button type="submit">Đặt hàng</button></form><script>'+
  'const b=document.querySelector(".field__input-btn"),field=document.querySelector("#reductionCode");'+
  'field.oninput=field.onchange=()=>{b.disabled=!field.value};b.onclick=()=>{'+
  'const ok=field.value==='+JSON.stringify(code)+';window.fixtureApply(ok);if(!ok)return;'+
  'document.querySelector(".total-line--shipping-fee").insertAdjacentHTML("beforebegin",'+JSON.stringify(
   '<tr class="total-line--discount"><td>Giảm giá '+code+'</td><td class="total-line__price">-7.000₫</td></tr>')+');'+
  'document.querySelector(".payment-due__price").textContent="28.000₫";field.value="";b.disabled=true};'+
  'document.querySelector("form").onsubmit=e=>{e.preventDefault();window.fixtureSubmit()}</script>'
}
async function start(t,{account=false,basket=false,guest=false,admin=false,as='seller',title='Toploader &amp; sleeves',en=false,stock=true,items=[],mismatch=false,cart='empty',manual=false,width=358,price=35000,sellerRole=false,policy={},hash}={}){
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width,height:820},serviceWorkers:'block'});
 page.setDefaultTimeout(4200);
 const errors=[],calls=[],adds=[],urls=[],applied=[],submits=[];
 await page.exposeFunction('fixtureApply',correct=>applied.push(correct));
 await page.exposeFunction('fixtureSubmit',()=>submits.push(true));
 page.on('pageerror',e=>errors.push(String(e)));
 const customer='1234';
 let current=cart;
 let enabled=policy.enabled??true,productEnabled=policy.productEnabled??true,rev=4;
 const hook='<div id="scm-offers" data-member="'+(guest?'0':'1')+'" data-customer="'+(guest?'':customer)+'" ';
 const cartPage=hook+'data-account="1" data-basket="1"></div><div id="scm-wins" data-account="'+customer+
  '"><div id="sw-list"></div></div><div class="main-cart-page"><form action="/cart"><button name="checkout">Thanh toán</button></form></div>';
 const template=account?
  '<div id="sc89"><div class="ca-nav"><ul class="ca-list"></ul></div><div class="ca-staff"><ul>'+(admin?'<li><a href="/grading?manage=1">Manage</a></li>':sellerRole?'<li><a href="/grading?manage=1&photos=1">Photos</a></li>':'')+'</ul></div></div>'+hook+' data-account="1"></div>':
  hook+'data-product="100656459" data-title="'+title+'" data-image="https://images.example.com/wrong.png"><template>'+
  '<span data-variant="111" data-price="46000" data-name="Trắng" data-stock="'+(policy.both?1:0)+'" data-available="1" data-tracked="1"></span>'+
  '<span data-variant="222" data-price="'+price+'" data-name="Xanh" data-stock="'+(stock?3:0)+'" data-available="1" data-tracked="1"></span></template></div>'+
  '<form method="post" action="/cart/add"><select name="variantId"><option value="111">Trắng</option><option selected value="222">Xanh</option></select><button>Mua ngay</button></form>';
 await page.route('**/*',async r=>{
  const req=r.request(),url=new URL(req.url());
  urls.push(url.href);
  const headers={'Access-Control-Allow-Origin':site,'Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST,OPTIONS'};
  const ok=json=>r.fulfill({headers,json});
  if(req.method()==='OPTIONS')return r.fulfill({headers,status:204});
  if(url.href===asset)return r.fulfill({headers,contentType:'text/javascript',body:src});
  if(['/product','/account','/cart'].includes(url.pathname))return r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8">'+
   (url.pathname==='/cart'?cartPage:template)+'<script type="module" src="'+asset+'"></script>'});
  if(url.pathname==='/scm/offers/availability'){
   assert.equal(req.method(),'GET');assert.equal(url.search,'?product=100656459');
   assert.ok(!req.headers().referer&&!req.headers().cookie&&!req.postData());
   if(policy.wait)await policy.wait;
   if(policy.error)return r.fulfill({headers,status:503,json:{enabled:true}});
   return ok({enabled:enabled&&productEnabled&&!policy.paused,...(policy.fixedCard?{fixedCard:true}:{})})
  }
  if(url.pathname==='/scm/auction/v1'){
   const d=req.postDataJSON();
   if(d.op==='challenge')return ok({pages:[122222222,622222222],challenge:'c'.repeat(48)});
   assert.equal(d.op,'view');assert.equal(d.proof.responses.length,2);
   return ok({verified:true,now,lots:policy.lots||[]})
  }
  if(url.pathname==='/dau-gia')return r.fulfill({contentType:'text/html',body:'<template id="sl-proof">'+(mismatch||policy.mismatch?'4321':customer)+'.'+url.searchParams.get('page')+'.'+'a'.repeat(64)+'</template>'});
  if(url.pathname==='/scm/offers'){
   const d=req.postDataJSON();assert.equal(d.proof.responses.length,2);
   calls.push(d);
   if(d.op==='eligibility'){
    if(policy.closed)return ok({error:'disabled'});
    const {proof,...query}=d;
    assert.deepEqual(query,{op:'eligibility',product:entry.product});
    return ok({now,offered:policy.offered??items.filter(i=>i.product===d.product).map(i=>i.variant)})
   }
   if(d.op==='basket')return ok({now,items:items.filter(i=>i.state==='accepted'),more:false});
   if(['mine','inbox'].includes(d.op))return ok({now,owner:admin,partnerReviews:!!policy.reviewer,offerMail:policy.offerMail,
    items:d.op==='inbox'&&policy.incoming?policy.incoming:items});
   if(d.op==='offerMail'){
    if(policy.mailError)return ok({error:'service'});
    policy.offerMail.enabled=d.enabled;
    return ok({now,offerMail:policy.offerMail})
   }
   if(['accept','decline','counter'].includes(d.op)&&policy.reject)return ok({error:policy.reject});
   if(d.op==='settings'){
    assert.equal(admin,true);
    const hidden=policy.skip&&d.page===1&&!d.q;
    const products=hidden?[]:[{product:entry.product,title:'Toploader',url:'/product',image:'javascript:evil()',stock:14,enabled:productEnabled,sellerPaused:!!policy.paused}];
    if(policy.locked&&products.length)products[0].intakeLocked=true;
    return ok({now,owner:true,rev,enabled,products,page:d.page,more:hidden,nextPage:4})
   }
   if(d.op==='configure'){
    assert.equal(admin,true);
    assert.equal(d.rev,rev);
    assert.equal(typeof d.enabled,'boolean');
    if(policy.changed)return ok({error:'changed'});
    if(d.product==='all')enabled=d.enabled;
    else {assert.equal(d.product,entry.product);productEnabled=d.enabled}
    return ok({now,enabled:d.enabled,rev:++rev})
   }
   if(d.op==='create'&&policy.stale)return ok({error:'disabled'});
   if(d.op==='create'&&policy.duplicate)return ok({error:'duplicate'});
   if(d.op==='create')return ok({now,offer:{...entry,price:d.price,title:'<img src=x> Safe as text'}});
   const first=policy.incoming?.find(o=>o.id===d.id)||items.find(o=>o.id===d.id)||items[0]||entry;
   if(d.op==='pay')return ok(policy.payError?{error:policy.payError}:{now,mixed:true,offer:{...first,state:'accepted',rev:d.rev,...policy.payChange},...(manual?{manual:true}:{coupon:policy.coupon??code})});
   const asShop=admin||policy.reviewer&&policy.incoming?.some(o=>o.id===d.id);
   const state={counter:asShop?'counter':'pending',accept:'accepted',decline:'declined',attach:'accepted'}[d.op];
   const offer={...first,state,rev:first.rev+1,price:d.price||first.price,manual:false,suggested:null};
   if(!asShop&&d.op==='accept')items=items.map(item=>item.id===offer.id?offer:item);
   return ok({now,offer})
  }
  if(url.pathname==='/cart.js'){
   assert.equal(req.method(),'GET');
   return ok(policy.cart??(current==='empty'||current==='null'?{item_count:0,total_price:0,items:current==='null'?null:[]}:
    {item_count:1,total_price:35000,items:[current==='other'?{...cartLine,variant_id:999,sku:'SCM-WIN-SHIP-TEST'}:cartLine]}))
  }
  if(url.pathname==='/cart/add.js'){
   assert.equal(req.method(),'POST');adds.push(req.postData());
   if(!policy.neverAdded)current='same';
   return policy.lostResponse?r.abort():ok(cartLine)
  }
  if(url.pathname==='/checkout'){
   assert.equal(req.method(),'GET');assert.notEqual(req.frame(),page.mainFrame());
   if(policy.removeDuringApply)current='empty';
   return r.fulfill({contentType:'text/html; charset=UTF-8',body:nativeForm()})
  }
  if(url.pathname.startsWith('/checkout/')||url.pathname.startsWith('/cart/'))errors.push('Unexpected request '+url.pathname);
  return r.abort()
 });
 await page.goto(site+(basket?'/cart':account?'/account':'/product')+(en?'?lang=en':'')+(hash??(account?'#scm-offers'+(admin&&as==='seller'?'-inbox':''):'')));
 t.after(()=>{
  assert.deepEqual(errors,[]);assert.deepEqual(submits,[]);
  assert.equal(urls.some(url=>url.includes(code)),false)
 });
 const button=name=>page.getByRole('button',{name,exact:true});
 const text=name=>page.getByText(name,{exact:true});
 const fits=()=>page.locator('dialog').evaluate(d=>d.scrollWidth<=d.clientWidth+1&&d.getBoundingClientRect().right<=innerWidth);
 return {page,button,text,fits,calls,adds,urls,applied,submits}
}
test('Buy now stays separate. Validate amount, signed variant, confirmation, XSS and small screen',async t=>{
 const {page,button,text,fits,calls,adds}=await start(t);
 const pick=page.locator('select');
 await pick.selectOption('111');
 await button('Trả giá').waitFor({state:'hidden'});
 await pick.selectOption('222');
 await button('Trả giá').click();
 const price=page.getByLabel('Giá bạn đề nghị');
 assert.equal(await price.inputValue(),'');
 assert.equal(await button('Gửi trả giá').isEnabled(),false);
 await price.fill('35000');
 assert.equal(await button('Gửi trả giá').isEnabled(),false);
 await price.fill('29e3');assert.equal(await button('Gửi trả giá').isEnabled(),false);
 await price.fill('');await price.pressSequentially('28500');
 assert.equal(await price.inputValue(),'28.500');assert.equal(await fits(),true);
 await page.getByText(/Bạn không thể rút lại đề nghị sau khi gửi/).waitFor();
 await button('Gửi trả giá').click();
 await text('<img src=x> Safe as text').waitFor();
 assert.equal(await page.locator('dialog img').count(),0);
 assert.deepEqual(calls.map(({op,product,variant,price})=>[op,product,variant,price]),[['eligibility','100656459',undefined,undefined],['create','100656459','222',28500]]);
 assert.equal(calls.at(-1).lang,'vi');
 await text('Chờ SCM phản hồi').waitFor();
 assert.equal(await page.locator('article button').count(),0);
 await button('Đóng').click();
 assert.equal(await button('Trả giá').count(),0);
 assert.equal(await button('Mua ngay').isEnabled(),true);
 assert.deepEqual(adds,[])
});
test('English offer records its language. Buyer email link includes closed offers and a signed switch',async t=>{
 const product=await start(t,{en:true});
 await product.button('Make an offer').click();
 await product.page.getByLabel('Your offer').fill('24000');
 await product.button('Send offer').click();
 await product.text('Waiting for SCM').waitFor();
 assert.equal(product.calls.at(-1).lang,'en');
 const policy={offerMail:{enabled:true,available:true}};
 const {page,button,text,fits,calls}=await start(t,{en:true,account:true,width:320,policy,
  items:[entry,{...entry,id:'D2',state:'declined'},{...entry,id:'E3',state:'expired'}]});
 await text('Declined').waitFor();await text('Expired').waitFor();
 const mail=page.getByRole('switch',{name:'Offer emails'});
 assert.equal(await mail.getAttribute('aria-checked'),'true');
 assert.equal(await fits(),true);
 await mail.click();await text('Offer emails turned off.').waitFor();
 assert.equal(await mail.getAttribute('aria-checked'),'false');
 const {proof,...change}=calls.at(-1);
 assert.deepEqual(change,{op:'offerMail',enabled:false,lang:'en'});
 await button('Refresh').click();
 await button('Active (1)').waitFor();
 assert.equal(await mail.getAttribute('aria-checked'),'false');
 assert.deepEqual(calls.map(c=>c.op),['mine','offerMail','mine'])
});
test('Shop and partner manage personal offer email from the inbox without changing shop settings',async t=>{
 for(const admin of [true,false]){
  const policy={reviewer:!admin,offerMail:{enabled:false,available:true},incoming:[entry,{...entry,id:'D2',state:'declined'}]};
  const {page,text,button,fits,calls}=await start(t,{account:true,admin,width:320,hash:'#scm-offers-inbox',policy});
  await text('Đã từ chối').waitFor();
  const mail=page.getByRole('switch',{name:'Email thông báo trả giá'});
  await mail.click();await text('Đã bật email trả giá.').waitFor();
  assert.equal(await fits(),true);
  const {proof,...change}=calls.at(-1);
  assert.deepEqual(change,{op:'offerMail',enabled:true,lang:'vi'});
  await button('Trả giá của tôi').click();
  await text('Chưa có đề nghị nào ở mục này.').waitFor();
  assert.equal(await mail.getAttribute('aria-checked'),'true');
  assert.deepEqual(calls.map(c=>c.op),['inbox','offerMail','mine'])
 }
});
test('Failed or unavailable offer email controls do not change the list or silently flip state',async t=>{
 const policy={offerMail:{enabled:true,available:true},mailError:true};
 const {page,calls,button,text}=await start(t,{account:true,items:[entry],policy});
 const mail=page.getByRole('switch',{name:'Email thông báo trả giá'});
 await mail.click();await page.getByText(/Chưa xác nhận được kết quả/).waitFor();
 assert.equal(await mail.getAttribute('aria-checked'),'true');
 policy.offerMail.available=false;
 await button('Cập nhật').click();
 await text('SCM đang tạm dừng gửi email.').waitFor();
 assert.equal(await mail.isDisabled(),false);
 policy.mailError=false;
 await mail.click();await text('Đã tắt email trả giá.').waitFor();
 assert.equal(await mail.isDisabled(),true);
 delete policy.offerMail;
 await button('Cập nhật').click();
 await text('Chờ SCM phản hồi').waitFor();
 assert.equal(await mail.count(),0);
 assert.deepEqual(calls.map(c=>c.op),['mine','offerMail','mine','offerMail','mine'])
});
test('Buyer can decline a shop counter but cannot make another price proposal',async t=>{
 const {page,button,text,calls}=await start(t,{account:true,en:true,items:[{...entry,state:'counter',side:'shop'}]});
 await button('Decline').waitFor();
 assert.equal(await button('Counteroffer').count(),0);
 await button('Decline').click();await button('Confirm').click();
 await page.locator('article').getByText('Declined',{exact:true}).waitFor();
 assert.equal(await page.locator('article button').count(),0);
 assert.deepEqual(calls.map(c=>c.op),['mine','decline'])
});
test('Historical offers block the used variant, including inactive offers, but keep the other variant available',async t=>{
 for(const state of ['expired','declined','cancelled']){
  const {page,button,calls,fits}=await start(t,{items:[{...entry,state}],policy:{both:true},width:320});
  await button('Trả giá').waitFor();
  assert.deepEqual(calls,[]);
  await button('Trả giá').click();
  const dialog=page.locator('dialog');
  await dialog.getByText(/Bạn đã trả giá cho thẻ này/).waitFor();
  assert.equal(await fits(),true);
  assert.equal(await page.getByLabel('Giá bạn đề nghị').count(),0);
  await dialog.getByRole('button',{name:'Trả giá của tôi'}).click();
  await dialog.locator('article').waitFor();
  await button('Đóng').click();
  assert.equal(await button('Trả giá').count(),0);
  assert.equal(await button('Mua ngay').isEnabled(),true);
  await page.locator('select').selectOption('111');
  await button('Trả giá').click();
  await page.getByLabel('Giá bạn đề nghị').waitFor();
  await dialog.getByText(/Mỗi tài khoản chỉ được trả giá một lần/).waitFor();
  assert.deepEqual(calls.map(c=>c.op),['eligibility','mine','eligibility'])
 }
});
test('A duplicate reported on submit removes the stale form, even when the earlier check was clear',async t=>{
 const {page,button,calls}=await start(t,{en:true,policy:{duplicate:true}});
 await button('Make an offer').click();
 await page.getByLabel('Your offer').fill('20000');
 await button('Send offer').click();
 await page.locator('dialog').getByText(/You have already made an offer/).waitFor();
 assert.equal(await button('Send offer').count(),0);
 await page.locator('header').getByRole('button',{name:'Close'}).click();
 assert.equal(await button('Make an offer').count(),0);
 assert.deepEqual(calls.map(c=>c.op),['eligibility','create'])
});
test('Guest sign-in returns to the selected variant. Unavailable items have no CTA',async t=>{
 const {page,calls}=await start(t,{guest:true,en:true});
 const link=await page.getByRole('link',{name:'Make an offer'}).getAttribute('href');
 assert.equal(new URL(link,site).searchParams.get('returnUrl'),'/product?lang=en&variantId=222#scm-make-offer');
 assert.equal(calls.length,0);
 const off=await start(t,{stock:false});
 assert.equal(await off.button('Trả giá').count(),0)
});
test('Owner replies at a valid price with exact revision. No buyer payment exposed',async t=>{
 const {page,calls,button,text,fits}=await start(t,{account:true,admin:true,items:[{...entry,customer:'555'}]});
 await button('Đề xuất giá khác').click();
 const amount=page.getByLabel('Mức giá mới');
 await amount.fill('28000');assert.equal(await button('Gửi đề nghị').isEnabled(),false);
 await amount.fill('31000');await button('Gửi đề nghị').click();
 await text('Chờ khách').waitFor();
 assert.equal(await fits(),true);
 assert.equal(await button('Thanh toán').count(),0);
 assert.deepEqual(calls.map(c=>c.op),['inbox','counter']);
 assert.equal(calls[1].rev,1);assert.equal(calls[1].price,31000);
 assert.equal(calls[1].id,entry.id)
});
// Agreement only opens the signed basket. Sapo receives a cart write and
// applies the discount only after deliberate confirmation on that screen.
async function basketControls(ctx,fromAccount=false){
 const {page,button}=ctx;
 if(fromAccount)await button('Thanh toán').click();
 const root=page.locator('#scm-offers[data-basket="1"]');
 const row=root.locator('.uc-row[data-kind="offer"]');
 await row.waitFor();
 assert.equal(new URL(page.url()).pathname,'/cart');
 assert.equal(await row.count(),1);
 assert.equal(await row.locator('del').first().innerText(),'35.000₫');
 assert.match(await row.innerText(),/28[.,]000/);
 const selection=row.locator('input[type=checkbox],input[type=radio]').first();
 if(await selection.count()&&await selection.isEnabled()&&!await selection.isChecked())await selection.check();
 const terms=root.locator('.uc-terms input[type="checkbox"]'),pay=root.locator('.uc-pay');
 await terms.waitFor();
 assert.equal(await root.getByText(code).count(),0);
 assert.equal(await root.getByText(/Sao chép mã|Copy code/i).count(),0);
 return {root,row,pay,terms,status:root.locator('.uc-status'),checkout:root.locator('dialog.uc-checkout[open]')}
}
async function agree(cart){
 if(!await cart.terms.isChecked())await cart.terms.check();
 await cart.pay.click()
}
async function success(ctx,cart){
 await agree(cart);
 await cart.checkout.locator('iframe').waitFor({state:'visible'});
 const form=cart.checkout.frameLocator('iframe').locator('#checkoutForm');
 await form.locator('.total-line--discount').waitFor();
 assert.equal(await form.locator('.payment-due__price').textContent(),'28.000₫');
 assert.deepEqual(ctx.applied,[true]);
 assert.equal(new URL(ctx.page.url()).pathname,'/cart');
 return form
}
async function rejectCheckout(ctx,cart){
 await agree(cart);
 await ctx.page.waitForFunction(()=>{
  const root=document.querySelector('#scm-offers').shadowRoot;
  return !root.querySelector('.uc[aria-busy=true]')&&root.querySelector('.uc-status')?.textContent.trim()
 });
 assert.equal(await cart.checkout.count(),0);
 assert.equal(await ctx.text(code).count(),0);
 assert.equal(new URL(ctx.page.url()).pathname,'/cart')
}
test('Accept explicitly, then select terms in the signed basket before adding or paying',async t=>{
 const ctx=await start(t,{account:true,en:true,width:320,items:[{...entry,state:'counter',side:'shop'}],policy:{payChange:{rev:3}}});
 const {page,button,calls,adds,urls}=ctx;
 await button('Accept').click();assert.equal(calls.length,1);
 await button('Confirm').click();
 const cart=await basketControls(ctx);
 assert.equal(new URL(page.url()).search,'?lang=en');
 assert.equal(await cart.terms.isChecked(),false);
 assert.equal(await cart.root.locator('.uc').evaluate(el=>el.scrollWidth<=el.clientWidth+1),true);
 assert.deepEqual(calls.map(c=>[c.op,c.rev]),[['mine',undefined],['accept',1],['basket',undefined]]);
 assert.deepEqual(adds,[]);
 assert.ok(!urls.some(url=>url.includes('/checkout')));
 if(await cart.pay.isEnabled())await cart.pay.click();
 assert.ok(!calls.some(c=>c.op==='pay'));assert.deepEqual(adds,[]);
 await success(ctx,cart);
 assert.deepEqual(adds,['quantity=1&variantId=222']);
 assert.equal(calls.find(c=>c.op==='pay').rev,2);
 assert.equal(await page.evaluate(()=>localStorage.length+sessionStorage.length),0);
 assert.ok(!JSON.stringify(calls).includes(code))
});
test('The unified cart shows one signed row and reuses a matching native line',async t=>{
 const ctx=await start(t,{basket:true,cart:'same',items:[accepted]});
 const cart=await basketControls(ctx);
 assert.equal(await cart.root.locator('.uc-row[data-kind="retail"]').count(),0);
 assert.deepEqual(ctx.calls.map(c=>c.op),['basket']);
 assert.deepEqual(ctx.adds,[]);
 await success(ctx,cart);
 assert.deepEqual(ctx.adds,[])
});
test('Buy now isolates the requested quantity ahead of other retail, offers and wins on mobile',async t=>{
 const item={...cartLine,variant_id:333,title:'Blue sleeve',quantity:2,line_price_final:70000};
 const other={...cartLine,variant_id:444,title:'Red sleeve'};
 const policy={cart:{items:[other,item],item_count:3,total_price:105000},
  lots:[{id:'W1',title:'Auction card',winner:true,sale:true,status:'won',deadline:now+900,price:50000}]};
 const ctx=await start(t,{basket:true,hash:'#buy-now-333-2',policy,items:[accepted],width:320});
 const {page}=ctx,rows=page.locator('.uc-row'),pay=page.locator('.uc-pay');
 await pay.waitFor();
 assert.equal(new URL(page.url()).hash,'');
 assert.equal(await rows.count(),4);
 assert.equal(await rows.first().locator('h3').innerText(),item.title);
 assert.equal(await rows.locator('input:checked').count(),1);
 assert.equal(await rows.first().locator('input').isChecked(),true);
 assert.match(await page.locator('.uc-total').innerText(),/70[.,]000/);
 assert.equal(await page.locator('.uc-terms input').isChecked(),false);
 const bottom=await pay.evaluate(el=>el.getBoundingClientRect().bottom);
 assert.ok(bottom<=820&&bottom<=(await rows.nth(1).boundingBox()).y);
 assert.equal(await page.locator('.uc').evaluate(el=>el.scrollWidth<=el.clientWidth+1),true);
 await rows.last().locator('input').check();
 await ctx.button('Cập nhật').click();
 await page.getByText('Đã chọn 3 món',{exact:true}).waitFor();
 assert.deepEqual(ctx.adds,[]);assert.ok(ctx.calls.every(c=>c.op==='basket'))
});
test('Buy now uses only the matching agreed price and leaves checkout to the buyer',async t=>{
 const policy={cart:{items:[{...cartLine,variant_id:444},cartLine],item_count:2,total_price:70000}};
 const ctx=await start(t,{basket:true,en:true,hash:'#buy-now-222-1',policy,width:1200,
  items:[{...accepted,id:'B222',variant:'333',title:'Another offer'},accepted]});
 const {page}=ctx,rows=page.locator('.uc-row');
 await page.locator('.uc-pay').waitFor();
 assert.equal(page.url(),site+'/cart?lang=en');
 assert.equal(await rows.count(),3);
 assert.equal(await rows.first().locator('h3').innerText(),entry.title);
 assert.equal(await rows.locator('input:checked').count(),1);
 assert.equal(await rows.first().locator('input').isChecked(),true);
 assert.match(await page.locator('.uc-total').innerText(),/28[.,]000/);
 assert.equal(await page.locator('.uc-terms input').isChecked(),false);
 assert.deepEqual(ctx.calls.map(c=>c.op),['basket']);assert.deepEqual(ctx.adds,[])
});
test('Buy now warns on quantity changes and non-separable lines without cart writes',async t=>{
 const policy={cart:{items:[cartLine],item_count:1,total_price:35000}};
 const ctx=await start(t,{basket:true,hash:'#buy-now-222-2',policy});
 const {page}=ctx;
 await page.getByRole('alert').waitFor();
 assert.equal(await page.locator('.uc-row input:checked').count(),0);
 assert.equal(await page.locator('.uc-pay').isDisabled(),true);
 policy.cart={items:[cartLine,{...cartLine,variant_id:444,properties:{custom:'yes'}}],item_count:2,total_price:70000};
 await page.goto(site+'/cart?lang=en#buy-now-222-1');
 await page.getByRole('alert').waitFor();
 assert.equal(await page.locator('.uc-fast').count(),0);
 assert.equal(await page.locator('.uc-row').count(),2);
 assert.equal(await page.locator('.uc-terms input').isChecked(),false);
 assert.deepEqual(ctx.adds,[]);assert.ok(ctx.calls.every(c=>c.op==='basket'))
});
test('Restored offer is read-only until confirmation. Removal during Apply prevents exposure and re-add',async t=>{
 const ctx=await start(t,{account:true,items:[accepted],policy:{removeDuringApply:true}});
 await ctx.text('Giá đã chốt').first().waitFor();
 assert.equal(await ctx.page.locator('article del').textContent(),'35.000₫');
 assert.deepEqual(ctx.calls.map(c=>c.op),['mine']);
 assert.ok(!ctx.urls.some(url=>url.includes('/cart')));
 const cart=await basketControls(ctx,true);
 assert.deepEqual(ctx.adds,[]);
 await rejectCheckout(ctx,cart);
 assert.deepEqual(ctx.applied,[true]);
 assert.deepEqual(ctx.adds,['quantity=1&variantId=222'])
});
test('A lost response never auto-retries. A fresh signed basket reuses the persisted native item',async t=>{
 const ctx=await start(t,{account:true,items:[accepted],policy:{lostResponse:true}});
 const preview=await basketControls(ctx,true);
 await rejectCheckout(ctx,preview);
 assert.deepEqual(ctx.applied,[]);
 assert.equal(ctx.adds.length,1);
 await ctx.page.reload();
 await success(ctx,await basketControls(ctx));
 assert.equal(ctx.adds.length,1)
});
test('An uncertain add with no visible line cannot be resubmitted in the same tab',async t=>{
 const ctx=await start(t,{basket:true,items:[accepted],policy:{lostResponse:true,neverAdded:true}});
 const page=await basketControls(ctx);
 await rejectCheckout(ctx,page);
 await rejectCheckout(ctx,page);
 assert.equal(ctx.adds.length,1);assert.deepEqual(ctx.applied,[])
});
test('Reject changed identity, amount, revision, expiry, state and malformed coupon before writes',async t=>{
 const policy={},ctx=await start(t,{basket:true,items:[accepted],policy});
 const cart=await basketControls(ctx);
 for(const change of [{product:'333'},{variant:'333'},{price:27000},{listed:31000},{rev:4},{expires:now-1},{state:'review'},{}]){
  policy.payChange=change;
  if(!Object.keys(change).length)policy.coupon='BAD';
  const count=ctx.calls.filter(x=>x.op==='pay').length;
  await rejectCheckout(ctx,cart);
  assert.equal(ctx.calls.filter(x=>x.op==='pay').length,count+1)
 }
 assert.deepEqual(ctx.adds,[]);
 assert.ok(!ctx.urls.some(u=>u.includes('/checkout')))
});
test('Reject discounts, gifts and malformed carts before adding the offer',async t=>{
 const policy={},ctx=await start(t,{basket:true,items:[accepted],policy});
 const cart=await basketControls(ctx);
 for(const extra of [{gift_cards:[{amount:1500}]},{discount_codes:['X']},{item_count:null},{discount_amount:1000}]){
  policy.cart={item_count:0,total_price:0,items:[],...extra};
  await rejectCheckout(ctx,cart)
 }
 assert.deepEqual(ctx.adds,[]);assert.deepEqual(ctx.applied,[])
});
test('Lock contention and a changed signed account prevent all cart writes',async t=>{
 const policy={},ctx=await start(t,{account:true,items:[accepted],policy});
 const cart=await basketControls(ctx,true);
 await ctx.page.evaluate(()=>new Promise(locked=>{
  navigator.locks.request('scm-win-checkout',()=>new Promise(done=>{window.releaseCart=done;locked()}))
 }));
 try{await rejectCheckout(ctx,cart)}finally{await ctx.page.evaluate(()=>window.releaseCart())}
 assert.match(await cart.status.innerText(),/cửa sổ khác/);
 policy.mismatch=true;
 await rejectCheckout(ctx,cart);
 assert.match(await cart.status.innerText(),/tài khoản|đăng nhập/i);
 assert.deepEqual(ctx.adds,[]);assert.deepEqual(ctx.applied,[]);
 assert.ok(!ctx.calls.some(x=>x.op==='pay'))
});
test('A removed native copy after preview is not re-added behind the buyer’s back',async t=>{
 const policy={},ctx=await start(t,{account:true,items:[accepted],cart:'same',policy});
 const cart=await basketControls(ctx,true);
 policy.cart={items:[],item_count:0,total_price:0};
 await rejectCheckout(ctx,cart);
 assert.deepEqual(ctx.adds,[]);assert.deepEqual(ctx.applied,[])
});
test('An offer entering review after preview cannot create or reveal a checkout',async t=>{
 const policy={},ctx=await start(t,{account:true,items:[accepted],policy});
 const cart=await basketControls(ctx,true);
 policy.payError='review';
 await rejectCheckout(ctx,cart);
 assert.ok(ctx.calls.some(c=>c.op==='pay'));
 assert.ok(!ctx.urls.some(u=>u.includes('/checkout')));
 assert.deepEqual(ctx.adds,[])
});
test('A changed native amount after Apply blocks submission inside the same Sapo document',async t=>{
 const ctx=await start(t,{basket:true,items:[accepted]});
 const cart=await basketControls(ctx);
 const form=await success(ctx,cart);
 await form.locator('.payment-due__price').evaluate(el=>{el.textContent='35.000₫'});
 await form.locator('button[type=submit]').click();
 await cart.checkout.getByText(/Giá đã thay đổi/).waitFor();
 assert.deepEqual(ctx.submits,[])
});
test('Owner distinguishes review without order from an existing Sapo order. Shop acceptance has no cart side effects',async t=>{
 const {page,button,calls,urls}=await start(t,{account:true,admin:true,items:[entry,{...entry,id:'B2',state:'review'},{...entry,id:'B3',state:'review',order:'123'}]});
 await page.getByText(/Chưa có đơn liên kết/).waitFor();
 await page.getByText(/Đã có đơn Sapo/).waitFor();
 await button('Chấp nhận').click();await button('Xác nhận').click();
 await page.locator('article .pill.accepted').waitFor();
 assert.equal(await page.locator('article del').count(),0);
 assert.deepEqual(calls.map(c=>c.op),['inbox','accept']);
 assert.equal(urls.some(url=>url.includes('/cart')),false)
});
test('A zero-count empty cart can omit the items array',async t=>{
 const ctx=await start(t,{cart:'null',account:true,items:[accepted]});
 await success(ctx,await basketControls(ctx,true));
 assert.equal(ctx.adds.length,1)
});
test('An unrelated shipping fee cannot be combined or replaced with a retail offer',async t=>{
 const ctx=await start(t,{cart:'other',account:true,width:320,items:[accepted]});
 const cart=await basketControls(ctx,true);
 if(await cart.pay.isEnabled())await rejectCheckout(ctx,cart);
 assert.deepEqual(ctx.adds,[]);assert.deepEqual(ctx.applied,[]);
 assert.ok(!ctx.urls.some(u=>u.includes('/checkout')))
});
test('Existing line is reused. A mismatched account cannot load another buyer’s offers',async t=>{
 const ctx=await start(t,{account:true,cart:'same',items:[accepted]});
 await success(ctx,await basketControls(ctx,true));
 assert.deepEqual(ctx.adds,[]);
 const other=await start(t,{account:true,mismatch:true});
 await other.page.getByText(/Tài khoản đã thay đổi/).waitFor();
 assert.equal(other.calls.length,0)
});
test('Private manual code is owner-only, immutable and confirmed by exact re-entry',async t=>{
 const {button,calls,page}=await start(t,{account:true,admin:true,items:[{...entry,state:'accepted',manual:true,suggested:code}]});
 await button('Nhập mã ưu đãi Sapo').click();
 const insert=page.getByLabel('Mã dùng một lần');await insert.fill('WRONG');
 assert.equal(await button('Xác nhận mã').isEnabled(),false);
 await insert.fill(code);await button('Xác nhận mã').click();
 await insert.waitFor({state:'detached'});
 assert.equal(calls[1].op,'attach');assert.equal(calls[1].coupon,code);
 const buyer=await start(t,{account:true,manual:true,items:[{...entry,state:'accepted',manual:true}]});
 await buyer.button('Thanh toán').click();
 await buyer.text('Nhắn SCM').waitFor();
 assert.equal(await buyer.text(code).count(),0);assert.equal(buyer.adds.length,0)
});
test('In-stock low value preorders can receive 1 VND. No privileged shortcut for camera staff',async t=>{
 const low=await start(t,{price:1000,title:'Pre-order thẻ'});
 await low.button('Trả giá').click();
 const amount=low.page.getByLabel('Giá bạn đề nghị');
 await amount.fill('0');assert.equal(await low.button('Gửi trả giá').isEnabled(),false);
 await amount.fill('1');assert.equal(await low.button('Gửi trả giá').isEnabled(),true);
 await amount.fill('1000');assert.equal(await low.button('Gửi trả giá').isEnabled(),false);
 const staff=await start(t,{account:true,sellerRole:true});
 await staff.page.getByText('Chưa có đề nghị nào ở mục này.').waitFor();
 assert.equal(await staff.page.locator('a[href="#scm-offers-inbox"]').count(),0);
 assert.equal(await staff.button('Quản lý trả giá').count(),0);
 const concealed=await start(t,{title:'SCM · Thanh toán phiên SCM-DDDDDDDDDDDD'});
 assert.equal(await concealed.button('Trả giá').count(),0)
});
test('Fixed price cards show the price note to guests and members only for in-stock variants',async t=>{
 const label='Thẻ hiện chưa nhận trả giá.';
 for(const guest of [true,false]){
  const {page,button,text,calls}=await start(t,{guest,width:guest?320:1280,title:'Single',policy:{enabled:false,fixedCard:true}});
  await text(label).waitFor();
  await text('Liên hệ fanpage SCM Hobby Store để nhận thêm thông tin.').waitFor();
  const pageLink=page.getByRole('link',{name:'fanpage SCM Hobby Store',exact:true});
  assert.equal(await pageLink.getAttribute('href'),'https://m.me/scmhobbystore');
  assert.equal(await pageLink.getAttribute('rel'),'noopener noreferrer');
  assert.equal(await page.locator('.launch .cta:visible').count(),0);
  assert.equal(await button('Trả giá của tôi').count(),guest?0:1);
  assert.equal(await button('Mua ngay').isEnabled(),true);
  assert.equal(await text(label).evaluate(e=>e.getBoundingClientRect().right<=innerWidth),true);
  await page.locator('select').selectOption('111');
  await text(label).waitFor({state:'hidden'});
  assert.equal(await pageLink.isVisible(),false);
  await page.locator('select').selectOption('222');
  await text(label).waitFor();
  assert.deepEqual(calls,[])
 }
 const open=await start(t,{policy:{fixedCard:true}});
 await open.button('Trả giá').waitFor();
 assert.equal(await open.text(label).isVisible(),false)
});
test('Disabled products keep Buy Now and existing offers. Guests see no offer link while loading or unavailable',async t=>{
 let release;
 const wait=new Promise(resolve=>{release=resolve});
 const member=await start(t,{policy:{wait,productEnabled:false},hash:'#scm-make-offer',items:[entry]});
 await member.button('Trả giá của tôi').waitFor();
 assert.equal(await member.button('Trả giá').count(),0);
 const request=member.page.waitForResponse(r=>r.url().includes('/offers/availability'));
 release();await request;
 await member.button('Trả giá của tôi').click();
 await member.text('Chờ SCM phản hồi').waitFor();
 assert.equal(await member.button('Rút đề nghị').count(),0);
 assert.equal(await member.button('Cài đặt trả giá').count(),0);
 assert.deepEqual(member.calls.map(c=>c.op),['mine']);
 await member.button('Đóng').click();
 assert.equal(await member.button('Trả giá').count(),0);
 assert.equal(await member.button('Mua ngay').isEnabled(),true);
 for(const policy of [{enabled:false},{error:true}]){
  const guest=await start(t,{guest:true,policy});
  await guest.page.waitForLoadState('networkidle');
  assert.equal(await guest.page.getByRole('link',{name:'Trả giá'}).count(),0);
  assert.equal(await guest.button('Mua ngay').isEnabled(),true);
  assert.equal(await guest.page.locator('.price-note:visible').count(),0);
  assert.deepEqual(guest.calls,[])
 }
});
test('SCM single policy locks only its own switch and closes stale product tabs',async t=>{
 const admin=await start(t,{admin:true,account:true,policy:{locked:true,productEnabled:false}});
 await admin.button('Cài đặt trả giá').click();
 await admin.text('SCM không nhận trả giá mới cho sản phẩm này.').waitFor();
 const toggle=admin.page.getByRole('switch',{name:'Toploader',exact:true});
 assert.equal(await toggle.getAttribute('aria-checked'),'false');
 assert.equal(await toggle.isDisabled(),true);
 assert.equal(await admin.page.getByRole('switch',{name:'Nhận trả giá toàn shop'}).isEnabled(),true);
 const buyer=await start(t,{policy:{closed:true}});
 await buyer.button('Trả giá').click();
 await buyer.text('Sản phẩm này đã ngừng nhận đề nghị mới. Bạn vẫn có thể mua ngay theo giá niêm yết.').waitFor();
 await buyer.page.locator('dialog header').getByRole('button',{name:'Đóng'}).click();
 assert.equal(await buyer.button('Trả giá').count(),0);
 assert.equal(await buyer.button('Mua ngay').isEnabled(),true);
 assert.deepEqual(buyer.calls.map(c=>c.op),['eligibility'])
});
test('Owner can find a product, toggle, and pause the store without changing the product preference',async t=>{
 const {page,button,text,calls,fits}=await start(t,{admin:true,account:true,width:320,policy:{paused:true,skip:true}});
 const toggle=name=>page.getByRole('switch',{name,exact:true});
 await button('Cài đặt trả giá').click();
 await button('Trang sau').click();
 await text('Đối tác đang tắt trả giá cho cả kho.').waitFor();
 assert.equal(calls.at(-1).page,4);
 await button('Trang trước').click();
 await button('Trang sau').waitFor();
 await page.getByRole('searchbox').fill('  Toploader  ');
 await button('Tìm').click();
 await toggle('Toploader').click();
 await text('Đã lưu').waitFor();
 assert.equal(await toggle('Toploader').getAttribute('aria-checked'),'false');
 assert.equal(await page.getByRole('searchbox').inputValue(),'Toploader');
 assert.equal(await fits(),true);
 assert.equal(await page.locator('dialog img').count(),0);
 await toggle('Nhận trả giá toàn shop').click();
 assert.equal(calls.filter(c=>c.op==='configure').length,1);
 await button('Tạm dừng toàn shop').click();
 await text('Đã lưu').waitFor();
 assert.equal(await toggle('Nhận trả giá toàn shop').getAttribute('aria-checked'),'false');
 assert.equal(await toggle('Toploader').getAttribute('aria-checked'),'false');
 await toggle('Nhận trả giá toàn shop').click();
 await button('Bật lại cho toàn shop').click();
 await text('Đã lưu').waitFor();
 assert.equal(await toggle('Nhận trả giá toàn shop').getAttribute('aria-checked'),'true');
 assert.equal(await toggle('Toploader').getAttribute('aria-checked'),'false');
 assert.deepEqual(calls.filter(c=>c.op==='configure').map(c=>[c.product,c.enabled,c.rev]),[['100656459',false,4],['all',false,5],['all',true,6]]);
 assert.equal(calls.at(-1).q,'Toploader')
});
test('English owner settings from product use its ID and refresh availability after saving',async t=>{
 const {page,button,calls,text}=await start(t,{admin:true,en:true,policy:{productEnabled:false}});
 await button('My offers').click();
 await button('Offer settings').click();
 await page.getByRole('switch',{name:'Toploader'}).click();
 await text('Saved').waitFor();
 assert.equal(calls.find(c=>c.op==='settings').q,'100656459');
 await button('Close').click();
 await button('Make an offer').waitFor();
 assert.equal(await button('Mua ngay').isEnabled(),true)
});
test('Stale buyer cannot resubmit once product is disabled. Stale owner gets a fresh read, never a retry write',async t=>{
 const {page,button,calls}=await start(t,{policy:{stale:true}});
 await button('Trả giá').click();
 await page.getByLabel('Giá bạn đề nghị').fill('20000');
 await button('Gửi trả giá').click();
 await page.getByText(/đã ngừng nhận đề nghị mới/).waitFor();
 assert.equal(await button('Gửi trả giá').count(),0);
 assert.deepEqual(calls.map(c=>c.op),['eligibility','create']);
 const admin=await start(t,{admin:true,account:true,hash:'#scm-offers-settings',policy:{changed:true}});
 await admin.page.getByRole('switch',{name:'Toploader'}).click();
 await admin.page.getByText(/trạng thái vừa thay đổi/).waitFor();
 await admin.page.locator('footer').getByRole('button',{name:'Cập nhật'}).click();
 await admin.page.getByRole('switch',{name:'Toploader'}).waitFor();
 assert.equal(admin.calls.filter(c=>c.op==='configure').length,1);
 assert.equal(admin.calls.at(-1).op,'settings');
 assert.equal(await admin.page.getByRole('switch',{name:'Toploader'}).getAttribute('aria-checked'),'true')
});

test('Authorized partner switches from personal offers to warehouse replies without seeing customer or store controls',async t=>{
 const incoming=[{...entry,customer:'55555'},{...entry,id:'B124',state:'accepted',manual:true,suggested:code}];
 const {page,button,calls,fits,text}=await start(t,{account:true,width:320,items:[{...entry,id:'M1',title:'My purchase'}],
   policy:{reviewer:true,incoming}});
 await text('My purchase').waitFor();
 assert.equal(await button('Rút đề nghị').count(),0);
 assert.equal(await page.locator('a[href="#scm-offers-inbox"]').count(),0);
 assert.equal(await page.getByText(/phản hồi đầu tiên/).count(),0);
 await button('Quản lý trả giá').click();
 await page.getByText(/phản hồi đầu tiên/).waitFor();
 assert.equal(await text('My purchase').count(),0);
 assert.equal(await button('Cài đặt trả giá').count(),0);
 assert.equal(await button('Nhập mã ưu đãi Sapo').count(),0);
 assert.equal(await button('Thanh toán').count(),0);
 assert.equal(await button('Rút đề nghị').count(),0);
 assert.doesNotMatch(await page.locator('dialog').innerText(),/55555|SCMO|My purchase/);
 assert.equal(await fits(),true);
 await button('Đề xuất giá khác').click();
 const price=page.getByLabel('Mức giá mới');
 await price.fill('28000');assert.equal(await button('Gửi đề nghị').isEnabled(),false);
 await price.fill('31500');await button('Gửi đề nghị').click();
 await text('Chờ khách').waitFor();
 assert.deepEqual(calls.map(c=>c.op),['mine','inbox','counter']);
 const {proof,...action}=calls.at(-1);
 assert.deepEqual(action,{op:'counter',id:'B123',rev:1,price:31500});
 await button('Trả giá của tôi').click();
 await text('My purchase').waitFor();
 assert.equal(await button('Rút đề nghị').count(),0);
 assert.equal(await page.getByText(/phản hồi đầu tiên/).count(),0)
});

test('Partner direct inbox link accepts or declines without staff actions or checkout',async t=>{
 for(const [op,buttonName,result] of [['accept','Accept','Accepted'],['decline','Decline','Declined']]){
  const {page,button,calls,adds}=await start(t,{account:true,en:true,hash:'#scm-offers-inbox',
    policy:{reviewer:true,incoming:[entry]}});
  await page.getByText(/Only the first response counts/).waitFor();
  await button(buttonName).click();
  assert.equal(calls.length,1);
  await button('Confirm').click();
  await page.locator('article').getByText(result,{exact:true}).waitFor();
  assert.deepEqual(calls.map(c=>c.op),['inbox',op]);
  const {proof,...action}=calls.at(-1);
  assert.deepEqual(action,{op,id:'B123',rev:1});
  assert.equal(await button('Checkout').count(),0);
  assert.equal(await button('Offer settings').count(),0);
  assert.equal(await button('Confirm').count(),0);
  assert.deepEqual(adds,[])
 }
});

test('Shared replies discard stale decisions, refresh without a write, and clear the inbox on revocation',async t=>{
 const policy={reviewer:true,incoming:[entry],reject:'changed'};
 const {page,button,calls,text}=await start(t,{account:true,hash:'#scm-offers-inbox',policy});
 await button('Chấp nhận').click();await button('Xác nhận').click();
 await page.getByText(/Đề nghị vừa thay đổi/).waitFor();
 assert.equal(await button('Xác nhận').count(),0);
 policy.incoming=[{...entry,rev:2,state:'counter'}];
 await button('Cập nhật').click();
 await text('Chờ khách').waitFor();
 assert.deepEqual(calls.map(c=>c.op),['inbox','accept','inbox']);
 policy.incoming=[{...entry,rev:3}];policy.reject='forbidden';
 await button('Cập nhật').click();
 await button('Từ chối').click();
 policy.reviewer=false;
 await button('Xác nhận').click();
 await page.getByText(/không có quyền/).waitFor();
 assert.equal(await text('SCM Box').count(),0);
 assert.equal(await button('Xác nhận').count(),0);
 await button('Trả giá của tôi').click();
 await text('Chưa có đề nghị nào ở mục này.').waitFor();
 assert.equal(await button('Quản lý trả giá').count(),0);
 assert.deepEqual(calls.map(c=>c.op),['inbox','accept','inbox','inbox','decline','mine'])
});

test('Inbox hash never implies a role or grants a partner shop settings',async t=>{
 const denied=await start(t,{account:true,hash:'#scm-offers-inbox',items:[entry]});
 await denied.page.getByText(/không có quyền/).waitFor();
 assert.equal(await denied.button('Chấp nhận').count(),0);
 assert.equal(await denied.text('SCM Box').count(),0);
 const reviewer=await start(t,{account:true,hash:'#scm-offers-settings',policy:{reviewer:true,incoming:[entry]}});
 await reviewer.button('Chấp nhận').waitFor();
 assert.equal(await reviewer.button('Cài đặt trả giá').count(),0);
 assert.deepEqual(reviewer.calls.map(c=>c.op),['inbox'])
});
