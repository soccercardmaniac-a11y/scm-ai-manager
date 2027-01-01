// No network access. Exercise the real cart UI with a discounted native line.
const test=require('node:test'),assert=require('node:assert/strict');
const {chromium}=require('playwright');
const {shop,service,source,now,customer,coupon,deal,win,ordinary,kaio,money,checkout}=require('./unified-cart.spec.cjs');
const sale={...ordinary,price:27000,price_final:27000,line_price:27000,line_price_final:27000,total_discount:8000};
const identity={product:String(sale.product_id),variant:String(sale.variant_id),quantity:1};
const kept={...identity,price:ordinary.price,title:sale.title,option:'',url:sale.url,image:'',rev:'e'.repeat(24)};

async function split(t,{rejectSave=false}={}){
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width:390,height:844},serviceWorkers:'block'});
 page.setDefaultTimeout(6000);
 const errors=[],mutations=[],applied=[],calls=[];
 const state={items:[structuredClone(sale)],saved:[]};
 page.on('pageerror',e=>errors.push(e.message));
 page.on('dialog',d=>d.accept());
 await page.exposeFunction('mockApply',ok=>applied.push(ok));
 const headers={'Access-Control-Allow-Origin':shop,'Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST,OPTIONS'};
 const challenge='b'.repeat(48),pages=[122222222,622222222];
 const proof=n=>customer+'.'+n+'.'+'d'.repeat(64);
 const cart=()=>{
  const items=state.items;
  const total_price=items.reduce((v,l)=>v+l.line_price_final,0);
  const total_discount=items.reduce((v,l)=>v+l.total_discount,0);
  return {currency:'VND',note:'Giữ nguyên',attributes:{source:'test'},items,item_count:items.length,
   total_discount,total_price,original_total_price:total_price+total_discount}
 };
 await page.route('**/*',async route=>{
  const req=route.request(),url=new URL(req.url()),path=url.pathname;
  const ok=json=>route.fulfill({headers,json});
  const html=body=>route.fulfill({contentType:'text/html; charset=utf-8',body});
  try{
   assert.ok(!url.href.includes(coupon),'private coupon in URL');
   if(url.origin===service){
    if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
    if(path==='/scm/offers.js')return route.fulfill({headers,contentType:'text/javascript',body:source});
    assert.equal(req.method(),'POST');
    const d=req.postDataJSON();
    if(path==='/scm/auction/v1'&&d.op==='challenge')return ok({challenge,pages});
    assert.deepEqual(d.proof,{challenge,responses:pages.map(proof)});
    calls.push(d.op);
    if(path==='/scm/auction/v1'&&d.op==='view')return ok({verified:true,now,lots:[win]});
    assert.equal(path,'/scm/offers');
    if(d.op==='basket')return ok({now,items:[deal],more:false,saved:state.saved});
    if(d.op==='saveLater'){
     assert.deepEqual(d.lines,[{...identity,rev:''}]);
     assert.deepEqual(state.items,[sale],'the native sale line must remain until save succeeds');
     mutations.push('saveLater');
     if(rejectSave)return route.fulfill({headers,status:409,json:{error:'changed'}});
     state.saved=[kept];
     return ok({now,saved:state.saved})
    }
    if(d.op==='pay'){
     assert.equal(d.id,deal.id);assert.equal(d.rev,deal.rev);
     return ok({now,offer:deal,coupon,mixed:true})
    }
    throw Error('unexpected operation '+d.op)
   }
   assert.equal(url.origin,shop);
   if(path==='/cart')return html('<!doctype html><meta charset=utf-8><meta name="viewport" content="width=device-width">'+
    '<div id="scm-offers" data-member="1" data-account="1" data-customer="'+customer+'" data-basket="1"></div>'+
    '<div id="scm-wins" data-account="'+customer+'"><div id="sw-list"></div></div><div class="main-cart-page"></div>'+
    '<script type="module" src="'+service+'/scm/offers.js"></script>');
   if(path==='/dau-gia')return html('<template id="sl-proof">'+proof(url.searchParams.get('page'))+'</template>');
   if(path==='/cart.js'){assert.equal(req.method(),'GET');return ok(cart())}
   if(path==='/cart/change.js'||path==='/cart/add.js'){
    assert.equal(req.method(),'POST');
    const fields=Object.fromEntries(new URLSearchParams(req.postData()));
    assert.deepEqual(state.saved,[kept]);
    if(path==='/cart/change.js'){
     assert.deepEqual(fields,{line:'1',quantity:'0'});assert.deepEqual(state.items,[sale]);
     mutations.push('remove');state.items=[];return ok(cart())
    }
    assert.deepEqual(fields,{variantId:deal.variant,quantity:'1'});assert.deepEqual(state.items,[]);
    mutations.push('addKaio');state.items=[kaio];return ok(kaio)
   }
   if(path==='/checkout'){
    assert.equal(req.method(),'GET');assert.notEqual(req.frame(),page.mainFrame());
    assert.deepEqual(state.items,[kaio]);mutations.push('preview');
    return html(checkout(state.items,false))
   }
   if(path==='/favicon.ico')return route.abort();
   throw Error('unexpected endpoint '+path)
  }catch(e){errors.push(e.message);return route.abort()}
 });
 t.after(()=>assert.deepEqual(errors,[]));
 await page.goto(shop+'/cart');
 const root=page.locator('#scm-offers'),pay=root.locator('.uc-pay');
 const pick=kind=>root.locator('.uc-row[data-kind="'+kind+'"] input[type=checkbox]');
 await pick('retail').waitFor();
 assert.equal(await pick('retail').isChecked(),true);
 assert.equal(await pick('offer').isChecked(),false);assert.equal(await pick('win').isChecked(),false);
 assert.equal(await root.locator('.uc-total').innerText(),money(27000));
 await pick('retail').uncheck();await pick('offer').check();
 assert.equal(await root.locator('.uc-total').innerText(),money(80000));
 assert.equal(await pick('win').isChecked(),false);
 await root.locator('.uc-terms input').check();
 assert.equal(await pay.isEnabled(),true);
 assert.deepEqual(mutations,[]);
 await pay.click();
 return {page,root,state,calls,mutations,applied}
}

test('Splitting off a 27k Toploader sale lets Kaio check out alone at 80k without losing the sale line',async t=>{
 const {page,root,state,calls,mutations,applied}=await split(t);
 const dialog=root.locator('dialog.uc-checkout[open]');
 await dialog.locator('iframe').waitFor({state:'visible'});
 const form=dialog.frameLocator('iframe').locator('form#checkoutForm');
 await form.locator('.total-line--discount').waitFor();
 assert.equal(await form.locator('tr.product').count(),1);
 assert.equal(await form.locator('tr.product').getAttribute('data-variant-id'),deal.variant);
 assert.equal(await form.locator('.total-line--subtotal .total-line__price').innerText(),money(deal.listed));
 assert.equal(await form.locator('.total-line--discount .total-line__price').innerText(),'-'+money(80000));
 assert.equal(await form.locator('.payment-due__price').innerText(),money(100000));
 assert.equal(page.url(),shop+'/cart');
 assert.deepEqual(applied,[true]);assert.deepEqual(state.saved,[kept]);assert.deepEqual(state.items,[kaio]);
 assert.deepEqual(mutations,['saveLater','remove','addKaio','preview']);
 assert.equal(calls.filter(op=>op==='pay').length,1);assert.ok(!calls.includes('winCheckout'));
 // The buyer can leave Sapo without submitting, then return on a fresh page.
 await page.reload();
 const later=root.locator('.uc-row[data-kind=retail]');
 await later.waitFor();
 assert.equal(await later.count(),1);assert.match(await later.innerText(),/Toploader 35PT/);
 assert.equal(await later.locator('input[type=checkbox]').isChecked(),false);
 assert.equal(await root.locator('.uc-row[data-kind=offer]').count(),1);
 assert.deepEqual(state.items,[kaio]);assert.deepEqual(state.saved,[kept]);
 assert.deepEqual(mutations,['saveLater','remove','addKaio','preview'])
});

test('A rejected save never removes the Toploader or starts a checkout',async t=>{
 const {page,root,state,mutations,applied}=await split(t,{rejectSave:true});
 await page.waitForFunction(()=>{
  const cart=document.querySelector('#scm-offers').shadowRoot;
  return !cart.querySelector('[aria-busy=true]')&&cart.querySelector('.uc-status')?.textContent.trim()
 });
 assert.deepEqual(mutations,['saveLater']);assert.deepEqual(state.saved,[]);assert.deepEqual(state.items,[sale]);
 assert.deepEqual(applied,[]);assert.equal(await root.locator('iframe').count(),0)
});
