// All requests, including the Sapo form, terminate at the in-memory router.
const fs=require('node:fs'),assert=require('node:assert/strict'),test=require('node:test');
const {chromium}=require('playwright');
const source=fs.readFileSync(__dirname+'/../offers.js','utf8');
const shop='https://scmhobbystore.com',service='https://scm-ai-manager.onrender.com';
const now=1800000000,customer='1234',coupon='SCMO'+'ABCD1234'.repeat(3);
const deal={id:'a'.repeat(24),product:'101904932',variant:'246374962',price:80000,listed:160000,rev:3,
 title:'Kaio Jorge – 2022/23 Topps Finest UCL & UEL Base Card Autograph A-KJ | Juventus',state:'accepted',side:'buyer',expires:now+7200,updated:now,option:'',image:'',url:'/kaio'};
const ticket={verified:true,variant:'20303',sku:'SCM-WIN-'+'A'.repeat(24),amount:120000,expires:now+850};
const win={sale:true,winner:true,status:'won',id:'lot10001',title:'DAKA Champions',price:ticket.amount,
 due:ticket.amount,paid:false,paused:false,end:now-120,deadline:now+43080};
function line(product_id,variant_id,title,sku,price){
 return {product_id,variant_id,title,product_name:title,variant_title:'Default Title',sku,url:'/'+sku.toLowerCase(),
  requires_shipping:true,quantity:1,properties:{},price,price_original:price,price_final:price,
  line_price:price,line_price_original:price,line_price_orginal:price,line_price_final:price,total_discount:0}
}
const ordinary=line(10202,20202,'Toploader 35PT','SCM-TL35-CLEAR',35000);
const kaio=line(+deal.product,+deal.variant,deal.title,'SCM-M4-0101',deal.listed);
const won=line(10303,+ticket.variant,win.title,ticket.sku,ticket.amount);
const money=n=>n.toLocaleString('vi-VN')+'₫';
function checkout(items,badAmount){
 const subtotal=items.reduce((sum,l)=>sum+l.line_price,0),shipping=20000;
 const discount=badAmount?70000:80000;
 const products=items.map(l=>'<tr class="product" data-variant-id="'+l.variant_id+'"><td class="product__description__name">'+
  l.title+'</td><td class="product__quantity">1</td><td class="product__price">'+money(l.price)+'</td></tr>').join('');
 return '<!doctype html><meta charset="utf-8"><form id="checkoutForm" method="post" action="/checkout/fixture">'+
  '<table>'+products+'</table><div class="order-summary__section--discount-code">'+
  '<input id="reductionCode" name="reductionCode"><button class="field__input-btn" type="button" disabled>Áp dụng</button></div>'+
  '<table><tr class="total-line total-line--subtotal"><td>Tạm tính</td><td class="total-line__price">'+money(subtotal)+'</td></tr>'+
  '<tr class="total-line total-line--shipping-fee"><td>Phí giao hàng</td><td class="total-line__price">'+money(shipping)+'</td></tr>'+
  '<tr class="total-line total-line--payment-due"><td>Tổng cộng</td><td class="total-line__price"><span class="payment-due__price">'+
  money(subtotal+shipping)+'</span></td></tr></table><button type="submit">Đặt hàng</button></form>'+
  '<script>const input=document.querySelector("#reductionCode"),btn=document.querySelector(".field__input-btn");'+
  'input.oninput=input.onchange=()=>btn.disabled=!input.value;'+
  'btn.onclick=()=>{const match=input.value==='+JSON.stringify(coupon)+';window.mockApply(match);if(!match)return;'+
  'const row=document.querySelector(".total-line--shipping-fee");'+
  'row.insertAdjacentHTML("beforebegin",'+JSON.stringify(
   '<tr class="total-line total-line--discount"><td class="total-line__name">Giảm giá <span class="reduction-code">'+coupon+
   '</span></td><td class="total-line__price">-'+money(discount)+'</td></tr>')+');'+
  'document.querySelector(".payment-due__price").textContent='+JSON.stringify(money(subtotal+shipping-discount))+';'+
  'input.value="";btn.disabled=true}</script>'
}
module.exports={shop,service,source,now,customer,coupon,deal,ticket,win,ordinary,kaio,won,money,checkout};
if(require.main!==module)return;
async function setup(t,{existing=false,withWin=true,badAmount=false}={}){
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 t.after(()=>browser.close());
 const context=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block'});
 const calls=[],urls=[],errors=[],adds=[],applied=[];
 const state={items:[ordinary,...(existing?[kaio,...(withWin?[won]:[])]:[])].map(x=>structuredClone(x)),discount:0};
 const page=await context.newPage();
 page.setDefaultTimeout(6000);
 page.on('pageerror',e=>errors.push(e.message));
 await page.exposeFunction('mockApply',match=>applied.push(match));
 const headers={'Access-Control-Allow-Origin':shop,'Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST,OPTIONS'};
 const challenge='b'.repeat(48),pages=[122222222,622222222];
 const proof=n=>customer+'.'+n+'.'+'d'.repeat(64);
 await context.route('**/*',async route=>{
  const req=route.request(),url=new URL(req.url()),path=url.pathname;
  urls.push(url.href);
  const ok=json=>route.fulfill({headers,json});
  const html=body=>route.fulfill({contentType:'text/html; charset=UTF-8',body});
  try{
   if(url.origin===service){
    if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
    if(path==='/scm/offers.js')return route.fulfill({headers,contentType:'text/javascript',body:source});
    assert.equal(req.method(),'POST');
    const d=req.postDataJSON();
    if(path==='/scm/auction/v1'&&d.op==='challenge')return ok({challenge,pages});
    assert.deepEqual(d.proof,{challenge,responses:pages.map(proof)});
    calls.push(d.op);
    if(path==='/scm/auction/v1'){
     if(d.op==='view')return ok({verified:true,now,lots:withWin?[existing?
      {...win,checkoutStatus:'ready',checkoutVariant:ticket.variant,checkoutSku:ticket.sku}:win]:[]});
     if(d.op==='winCheckout'){
      assert.equal(d.lot,win.id);assert.equal(withWin,true);
      return ok({...ticket,verified:!state.rejectWin})
     }
    }
    if(path==='/scm/offers'){
     if(d.op==='basket')return ok({now,items:[deal],more:false});
     if(d.op==='pay'){
      assert.equal(d.id,deal.id);assert.equal(d.rev,deal.rev);
      return ok({now,offer:deal,coupon,mixed:true})
     }
    }
    throw Error('Unexpected mock operation '+d.op)
   }
   assert.equal(url.origin,shop);
   if(path==='/cart')return html('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'+
    '<div id="scm-offers" data-member="1" data-account="1" data-customer="'+customer+'" data-basket="1"></div>'+
    '<div id="scm-wins" data-account="'+customer+'"><div id="sw-list"></div></div>'+
    '<div class="main-cart-page"><form action="/cart"><button name="checkout">Thanh toán</button></form></div>'+
    '<script type="module" src="'+service+'/scm/offers.js?v=1"></script>');
   if(path==='/dau-gia')return html('<template id="sl-proof">'+proof(url.searchParams.get('page'))+'</template>');
   if(path==='/cart.js'){
    assert.equal(req.method(),'GET');
    const full=state.items.reduce((sum,l)=>sum+l.price*l.quantity,0);
    const items=state.items.map(l=>state.discount&&l.variant_id===ordinary.variant_id?
     {...l,line_price_final:l.price-state.discount,price_final:l.price-state.discount,total_discount:state.discount}:l);
    return ok({currency:'VND',note:'Giữ nguyên ghi chú',attributes:{source:'test'},item_count:items.length,
     items,total_price:full-state.discount,total_discount:state.discount,original_total_price:full})
   }
   if(path==='/cart/add.js'){
    assert.equal(req.method(),'POST');
    const data=new URLSearchParams(req.postData()),id=data.get('variantId');
    adds.push(id);
    assert.deepEqual(Object.fromEntries(data),{quantity:'1',variantId:id});
    const item=[kaio,...(withWin?[won]:[])].find(l=>String(l.variant_id)===id);
    assert.ok(item);assert.ok(!state.items.some(l=>l.variant_id===item.variant_id),'duplicate add');
    state.items.unshift(structuredClone(item));return ok(item)
   }
   if(path==='/checkout'){
    assert.equal(req.method(),'GET');assert.notEqual(req.frame(),page.mainFrame());
    return html(checkout(state.items,badAmount))
   }
   if(path==='/favicon.ico')return route.abort();
   throw Error('Unexpected mock endpoint '+path)
  }catch(e){errors.push(e.message);return route.abort()}
 });
 t.after(()=>{
  assert.deepEqual(errors,[]);
  assert.ok(urls.every(url=>!url.includes(coupon)),'coupon must not appear in a URL');
  assert.deepEqual(state.items.find(l=>l.variant_id===ordinary.variant_id),ordinary)
 });
 await page.goto(shop+'/cart');
 const root=page.locator('#scm-offers'),pay=root.locator('.uc-pay'),status=root.locator('.uc-status');
 const row=kind=>root.locator('.uc-row[data-kind="'+kind+'"]');
 await row('offer').waitFor();await row('retail').waitFor();
 if(withWin)await row('win').waitFor();
 assert.equal(await root.locator('.uc-row').count(),withWin?3:2);
 assert.match(await row('offer').innerText(),/160[.,]000/);
 assert.match(await row('offer').innerText(),/80[.,]000/);
 for(const kind of withWin?['retail','win','offer']:['retail','offer']){
  const pick=row(kind).locator('input[type=checkbox],input[type=radio]');
  if(await pick.count()&&await pick.first().isEnabled())await pick.first().check()
 }
 const checks=root.locator('input[type=checkbox]:visible:enabled');
 for(const box of await checks.all())if(!await box.isChecked())await box.check();
 await pay.waitFor();
 assert.match(await root.locator('.uc-total').innerText(),withWin?/235[.,]000/:/115[.,]000/);
 assert.deepEqual(adds,[]);assert.deepEqual(applied,[]);
 return {page,state,pay,status,root,adds,applied,calls,urls}
}
async function paidPreview(ctx,withWin){
 const {page,pay,root,applied,calls,state}=ctx;
 await pay.click();
 const dialog=root.locator('dialog.uc-checkout[open]'),frame=dialog.locator('iframe');
 await frame.waitFor({state:'visible'});
 const form=dialog.frameLocator('iframe').locator('form#checkoutForm');
 await form.locator('.total-line--discount').waitFor();
 await form.getByText(money(withWin?255000:135000),{exact:true}).first().waitFor();
 assert.equal(await form.locator('tr.product').count(),withWin?3:2);
 assert.deepEqual(applied,[true]);
 assert.deepEqual(state.items.map(l=>l.variant_id).sort(),(withWin?[246374962,20202,20303]:[246374962,20202]).sort());
 assert.equal(calls.filter(op=>op==='winCheckout').length,withWin?1:0);
 assert.ok(calls.includes('pay'));
 assert.equal(page.url(),shop+'/cart')
}
test('Kaio 160k → 80k, signed win and ordinary cart line share one native checkout',async t=>{
 const ctx=await setup(t);
 if(process.env.SCM_UI_CART){
  await ctx.page.screenshot({path:process.env.SCM_UI_CART+'phone.png',fullPage:true});
  await ctx.page.setViewportSize({width:1300,height:775});
  await ctx.page.screenshot({path:process.env.SCM_UI_CART+'desktop.png',fullPage:true})
 }
 await paidPreview(ctx,true);
 assert.deepEqual(ctx.adds.sort(),[deal.variant,ticket.variant].sort())
});
test('Reopening with all three lines reuses both exact variants without writes',async t=>{
 const ctx=await setup(t,{existing:true});
 await paidPreview(ctx,true);
 assert.deepEqual(ctx.adds,[])
});
test('An approved offer can be paid with the existing retail item and no auction',async t=>{
 const ctx=await setup(t,{withWin:false});
 await paidPreview(ctx,false);
 assert.deepEqual(ctx.adds,[deal.variant])
});
async function blocked(ctx,timeout=6500){
 const {page,root,pay,status}=ctx;
 const initial=await status.textContent();
 await pay.click();
 await page.waitForFunction(old=>{
  const shadow=document.querySelector('#scm-offers').shadowRoot;
  const current=shadow.querySelector('.uc-status')?.textContent?.trim();
  return current&&current!==old&&!shadow.querySelector('.uc[aria-busy=true]')
 },initial.trim(),{timeout});
 assert.equal(page.url(),shop+'/cart');
 assert.equal(await root.locator('dialog.uc-checkout[open] iframe:visible').count(),0)
}
test('Shared cart lock prevents concurrent preparations and any cart write',async t=>{
 const ctx=await setup(t);
 await ctx.page.evaluate(()=>new Promise(resolve=>{
  navigator.locks.request('scm-win-checkout',()=>new Promise(done=>{window.releaseLock=done;resolve()}))
 }));
 try{await blocked(ctx)}finally{await ctx.page.evaluate(()=>window.releaseLock())}
 assert.deepEqual(ctx.adds,[]);assert.deepEqual(ctx.applied,[])
});
test('A new non-stackable promotion blocks before adding or leasing any item',async t=>{
 const ctx=await setup(t);
 ctx.state.discount=5000;
 await blocked(ctx);
 assert.deepEqual(ctx.adds,[]);assert.ok(!ctx.calls.includes('winCheckout'));
 assert.deepEqual(ctx.applied,[])
});
test('Unverified ticket blocks both additions',async t=>{
 const ctx=await setup(t);
 ctx.state.rejectWin=true;
 await blocked(ctx);
 assert.ok(ctx.calls.includes('winCheckout'));
 assert.deepEqual(ctx.adds,[]);assert.deepEqual(ctx.applied,[])
});
test('Sapo applying the wrong amount must not expose checkout at the wrong price',async t=>{
 const ctx=await setup(t,{badAmount:true,existing:true});
 await blocked(ctx,21000);
 assert.deepEqual(ctx.applied,[true]);assert.deepEqual(ctx.adds,[])
});

// Exercise the production loader, the previous theme's DOM and the native
// cart endpoint together, including the normal purchase-only path.
async function mounted(t,{offers=[],sale=false,lots=[],loadingCheck=false}={}){
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width:320,height:850},serviceWorkers:'block'});
 const errors=[],writes=[],ops=[];
 let release;
 const pending=new Promise(done=>{release=done});
 let goods=[structuredClone(ordinary)];
 const headers={'Access-Control-Allow-Origin':shop,'Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST,OPTIONS'};
 page.setDefaultTimeout(4500);
 page.on('pageerror',e=>errors.push(e.message));
 const notices=fs.readFileSync(__dirname+'/../notices.js','utf8');
 await page.route('**/*',async r=>{
  const req=r.request(),path=new URL(req.url()).pathname;
  const ok=json=>r.fulfill({headers,json}),html=body=>r.fulfill({contentType:'text/html',body});
  if(req.method()==='OPTIONS')return r.fulfill({status:204,headers});
  if(path==='/cart')return html('<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width">'+
   '<a id="sc-notice-bell" data-customer="1234"><svg><path></path></svg><span></span></a>'+
   '<a class="scm-wins" href="/cart#scm-wins"><span>Giỏ thắng đấu giá</span></a><a class="s-bag"><span class="count_item_pr">1</span></a>'+
   '<section id="scm-wins" data-account="1234"><h2>Giỏ thắng đấu giá</h2><div id="sw-list"><p>Không có phiên</p><details open><summary>Lịch sử</summary></details></div></section>'+
   '<div class="main-cart-page"><h1>Giỏ hàng</h1><form action="/cart"><button name="checkout">Thanh toán</button></form></div>'+
   '<script type="module" src="'+service+'/scm/notices.js"></script>');
  if(path==='/scm/notices.js'||path==='/scm/offers.js')return r.fulfill({contentType:'text/javascript',headers,body:path.includes('notices')?notices:source});
  if(path==='/dau-gia')return html('<template id="sl-proof">1234.'+new URL(req.url()).searchParams.get('page')+'.'+'1'.repeat(64)+'</template>');
  if(path==='/scm/notices')return ok({unread:0,items:[]});
  if(path==='/scm/auction/v1'||path==='/scm/offers'){
   const op=req.postDataJSON().op;ops.push(op);
   if(op==='challenge')return ok({challenge:'f'.repeat(48),pages:[122222222,622222222]});
   if(op==='view')return ok({now,verified:true,lots});
   if(op==='basket'){if(loadingCheck)await pending;return ok({now,items:offers,more:false})}
  }
  if(path==='/cart.js'){
   const quantity=goods[0]?.quantity||0,price=sale?27000:35000;
   return ok({item_count:quantity,items:goods.map(l=>({...l,price,price_final:price,line_price:quantity*price,
    line_price_final:quantity*price,line_price_original:quantity*35000,total_discount:quantity*(35000-price)})),
    total_price:quantity*price,total_discount:quantity*(35000-price),note:'Keep note',attributes:{keep:'untouched'}})
  }
  if(path==='/cart/change.js'){
   const values=Object.fromEntries(new URLSearchParams(req.postData()));
   writes.push(values);
   if(values.quantity==='0')goods=[];else goods[0].quantity=Number(values.quantity);
   return ok({})
  }
  if(path==='/checkout'&&req.method()==='GET')return html('<h1>Native checkout</h1>');
  if(path==='/favicon.ico')return r.abort();
  errors.push('Unexpected operation '+path);return r.abort()
 });
 t.after(()=>assert.deepEqual(errors,[]));
 await page.goto(shop+'/cart');
 const cart=page.locator('#scm-offers');
 if(loadingCheck){
  try{
   await cart.getByText('Đang kiểm tra giỏ hàng…').waitFor();
   assert.equal(await page.locator('#scm-wins h2').isVisible(),false);
   assert.equal(await page.locator('.main-cart-page').isVisible(),false);
   assert.equal(await page.getByRole('heading',{level:1}).count(),1);
   assert.equal(await page.getByRole('button',{name:'Thanh toán'}).count(),0)
  }finally{release()}
 }
 await cart.locator('.uc-row[data-kind=retail]').waitFor();
 assert.equal(await page.getByRole('heading',{level:1}).count(),1);
 assert.equal(await page.locator('#scm-wins h2').isVisible(),false);
 assert.equal(await page.locator('.scm-wins').innerText(),'Giỏ hàng');
 assert.equal(await page.locator('#sw-list details').getAttribute('open'),null);
 assert.equal(await page.locator('.main-cart-page').isVisible(),false);
 assert.equal(await cart.locator('.uc').evaluate(n=>n.scrollWidth<=n.clientWidth+1),true);
 return {page,cart,writes,ops}
}
test('A retail-only buyer can change a single quantity, remove it and see one empty cart',async t=>{
 const {page,cart,writes}=await mounted(t);
 await cart.getByRole('button',{name:'Tăng số lượng'}).click();
 await cart.locator('.uc-total').getByText('70.000₫').waitFor();
 assert.equal(await page.locator('.count_item_pr').innerText(),'2');
 await cart.getByRole('button',{name:'Xóa'}).click();
 await cart.getByText('Giỏ hàng của bạn đang trống.').waitFor();
 assert.deepEqual(writes,[{line:'1',quantity:'2'},{line:'1',quantity:'0'}]);
 assert.equal(await page.locator('.count_item_pr').innerText(),'0')
});
test('An automatic retail sale stays payable without issuing or adding an incompatible offer',async t=>{
 const {page,cart,writes,ops}=await mounted(t,{offers:[deal],sale:true});
 assert.equal(await cart.locator('.uc-total').innerText(),'27.000₫');
 assert.equal(await cart.locator('[data-kind=offer] input').isChecked(),false);
 await cart.locator('[data-kind=offer] input').check();
 assert.equal(await cart.locator('.uc-pay').isDisabled(),true);
 await cart.locator('[data-kind=offer] input').uncheck();
 await cart.locator('.uc-terms input').check();await cart.locator('.uc-pay').click();
 await page.waitForURL(shop+'/checkout');assert.ok(!ops.includes('pay'));assert.deepEqual(writes,[])
});
test('Selecting a different price leaves the first deal available and resets consent',async t=>{
 const second={...deal,variant:'27660060',product:'2891610',id:'b'.repeat(24),title:'Another deal',price:42000};
 const {cart,writes}=await mounted(t,{offers:[deal,second]});
 const checks=cart.locator('[data-kind=offer] input'),terms=cart.locator('.uc-terms input');
 await terms.check();await checks.last().check();
 assert.equal(await checks.first().isChecked(),false);assert.equal(await terms.isChecked(),false);
 assert.equal(await checks.count(),2);assert.equal(await cart.locator('.uc-total').innerText(),'77.000₫');
 assert.deepEqual(writes,[])
});
test('An existing pending win does not enter the new total and keeps the receipt link',async t=>{
 const {cart,writes}=await mounted(t,{lots:[{...win,checkoutStatus:'pending',checkoutGroupDeadline:now+60}]});
 assert.equal(await cart.locator('.uc-total').innerText(),'35.000₫');
 assert.equal(await cart.locator('[data-kind=win] input').isDisabled(),true);
 assert.equal(await cart.getByRole('button',{name:'Mở lại đơn thanh toán'}).count(),1);assert.deepEqual(writes,[])
});
test('The legacy section and native full-price action stay hidden while loading customer prices',async t=>{
 const {page,cart}=await mounted(t,{offers:[deal],loadingCheck:true});
 assert.equal(await page.getByRole('button',{name:'Thanh toán'}).count(),1);
 assert.equal(await cart.locator('.uc-total').innerText(),'115.000₫')
});
