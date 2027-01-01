// No browser request leaves this fixture. The native cart and the signed
// account's saved items persist separately across simulated purchases.
const assert=require('node:assert/strict'),test=require('node:test'),fs=require('node:fs');
const {chromium}=require('playwright');
const source=fs.readFileSync(__dirname+'/../offers.js','utf8');
const shop='https://scmhobbystore.com',api='https://scm-ai-manager.onrender.com';
const now=1800000000,customer='1234',challenge='a'.repeat(48),pages=[122222222,622222222];
const proof=(n,account=customer)=>account+'.'+n+'.'+'c'.repeat(64);
const headers={'Access-Control-Allow-Origin':shop,'Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST,OPTIONS'};
const bobby={product:'101111111',variant:'246111111',title:'Bobby Zamora',price:180000,url:'/bobby-zamora'};
const pablo={product:'102222222',variant:'246222222',title:'Pablo Maia',price:190000,url:'/pablo-maia'};
const rev='b'.repeat(24);
const later=(item,quantity=1)=>({...item,quantity,option:'',image:'',rev});
function native(item,quantity=1,price=item.price){
 const amount=quantity*price;
 return {product_id:+item.product,variant_id:+item.variant,title:item.title,product_name:item.title,
  variant_title:'Default Title',sku:'SCM-CARD-'+item.variant,url:item.url,requires_shipping:true,properties:{},
  quantity,price,price_original:price,price_final:price,line_price:amount,line_price_original:amount,
  line_price_orginal:amount,line_price_final:amount,total_discount:0}
}
function cart(items){
 const total=items.reduce((n,l)=>n+l.line_price,0);
 return {items,item_count:items.reduce((n,l)=>n+l.quantity,0),currency:'VND',note:'Gom chung',
  attributes:{source:'fixture'},total_price:total,original_total_price:total,total_discount:0}
}
const money=n=>n.toLocaleString('vi-VN')+'₫';
const html='<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'+
 '<div id="scm-offers" data-member="1" data-account="1" data-basket="1" data-customer="'+customer+'"></div>'+
 '<div id="scm-wins" data-account="'+customer+'"><div id="sw-list"></div></div>'+
 '<div class="main-cart-page"><form action="/cart"><button name="checkout">Thanh toán</button></form></div>'+
 '<script type="module" src="'+api+'/scm/offers.js"></script>';
async function fixture(t,{restore=false,fault='',quantity=1}={}){
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 t.after(()=>browser.close());
 const context=await browser.newContext({viewport:{width:360,height:800},serviceWorkers:'block'});
 const page=await context.newPage();
 page.setDefaultTimeout(5000);
 const errors=[],writes=[],checkouts=[];
 const state={saved:restore?[later(pablo,quantity)]:[],items:restore?[]:[native(bobby),native(pablo,quantity)]};
 page.on('pageerror',e=>errors.push(e.message));
 await context.route('**/*',async r=>{
  const req=r.request(),url=new URL(req.url()),path=url.pathname;
  const ok=json=>r.fulfill({headers,json}),doc=body=>r.fulfill({contentType:'text/html; charset=utf-8',body});
  const basket=()=>ok({now,items:[],more:false,saved:state.saved});
  try{
   if(url.origin===api){
    if(req.method()==='OPTIONS')return r.fulfill({status:204,headers});
    if(path==='/scm/offers.js')return r.fulfill({headers,contentType:'text/javascript',body:source});
    assert.equal(req.method(),'POST');
    const body=req.postDataJSON(),{op,lines}=body;
    if(path==='/scm/auction/v1'&&op==='challenge')return ok({challenge,pages});
    assert.deepEqual(body.proof,{challenge,responses:pages.map(n=>proof(n))});
    if(path==='/scm/auction/v1'&&op==='view')return ok({now,verified:true,lots:[]});
    assert.equal(path,'/scm/offers');
    if(op==='basket')return basket();
    assert.deepEqual(Object.keys(body).sort(),['lines','op','proof']);
    writes.push(op);
    if(op==='saveLater'){
     assert.deepEqual(lines,[{product:pablo.product,variant:pablo.variant,quantity,rev:''}]);
     assert.deepEqual(state.items,[native(bobby),native(pablo,quantity)]);
     assert.deepEqual(state.saved,[]);
     state.saved=[later(pablo,quantity)];
     if(fault==='save-lost')return r.abort();
     if(fault==='invalid-price')state.saved[0].price=0;
     if(fault==='wrong-product')state.saved[0].product=bobby.product;
     if(fault==='wrong-quantity')state.saved[0].quantity++;
     if(fault==='missing')state.saved=[];
     if(fault==='changed-during-save')state.items.reverse();
     return ok({now,saved:state.saved})
    }
    if(op==='dropLater'){
     assert.deepEqual(lines,[{variant:pablo.variant,rev}]);
     assert.deepEqual(state.items,[native(pablo,quantity)],'only drop a verified native copy');
     assert.deepEqual(state.saved,[later(pablo,quantity)]);
     state.saved=[];
     if(fault==='drop-lost')return r.abort();
     return ok({now,saved:state.saved})
    }
    throw Error('Unexpected service operation '+op)
   }
   assert.equal(url.origin,shop);
   if(path==='/cart')return doc(html);
   if(path==='/dau-gia')return doc('<template id="sl-proof">'+proof(url.searchParams.get('page'),state.account)+'</template>');
   if(path==='/cart.js'){
    assert.equal(req.method(),'GET');return ok(cart(state.items))
   }
   if(path==='/cart/change.js'){
    writes.push('change');
    assert.equal(req.method(),'POST');
    assert.deepEqual(Object.fromEntries(new URLSearchParams(req.postData())),{line:'2',quantity:'0'});
    assert.deepEqual(state.saved,[later(pablo,quantity)],'persist the matching revision before removal');
    assert.deepEqual(state.items,[native(bobby),native(pablo,quantity)]);
    if(fault!=='remove-ignored')state.items.splice(1,1);
    if(fault==='remove-lost')return r.abort();
    return ok(cart(state.items))
   }
   if(path==='/cart/add.js'){
    writes.push('add');
    assert.equal(req.method(),'POST');
    assert.deepEqual(Object.fromEntries(new URLSearchParams(req.postData())),{variantId:pablo.variant,quantity:String(quantity)});
    assert.deepEqual(state.items,[],'no re-add of paid items or duplicate native copy');
    assert.deepEqual(state.saved,[later(pablo,quantity)]);
    const line=native(pablo,quantity,fault==='price-on-add'?200000:pablo.price);
    state.items.push(line);
    if(fault==='add-lost')return r.abort();
    return ok(line)
   }
   if(path==='/checkout'){
    assert.equal(req.method(),'GET');assert.equal(req.frame(),page.mainFrame());assert.equal(url.search,'');
    checkouts.push(structuredClone(state.items));
    return doc('<h1>Native checkout</h1>')
   }
   if(path==='/favicon.ico')return r.abort();
   throw Error('Unexpected mock endpoint '+path)
  }catch(e){errors.push(e.message);return r.abort()}
 });
 t.after(()=>assert.deepEqual(errors,[]));
 const root=page.locator('#scm-offers');
 const rows=root.locator('.uc-row[data-kind=retail]');
 const pick=item=>rows.filter({hasText:item.title}).locator('input[type=checkbox]');
 const pay=root.locator('.uc-pay'),terms=root.locator('.uc-terms input'),total=root.locator('.uc-total');
 const visit=async()=>{
  await page.goto(shop+'/cart');
  await pick(pablo).waitFor()
 };
 await visit();
 assert.deepEqual(writes,[]);
 return {page,root,rows,pick,terms,pay,total,state,visit,writes,checkouts}
}
async function submit(c){
 await c.terms.check();await c.pay.click()
}
async function checkout(c){
 await submit(c);await c.page.waitForURL(shop+'/checkout');
 await c.page.getByRole('heading',{name:'Native checkout'}).waitFor()
}
async function reject(c){
 await submit(c);
 await c.page.waitForFunction(()=>{
  const shadow=document.querySelector('#scm-offers')?.shadowRoot;
  return shadow&&!shadow.querySelector('.uc[aria-busy=true]')&&shadow.querySelector('.uc-status')?.textContent.trim()
 });
 assert.equal(c.page.url(),shop+'/cart');assert.deepEqual(c.checkouts,[])
}
test('Retail picks start checked, update the subtotal and reset consent without a write',async t=>{
 const c=await fixture(t);
 assert.equal(await c.rows.count(),2);
 assert.equal(await c.pick(bobby).isChecked(),true);assert.equal(await c.pick(pablo).isChecked(),true);
 assert.equal(await c.total.innerText(),money(370000));
 await c.terms.check();await c.pick(pablo).uncheck();
 assert.equal(await c.terms.isChecked(),false);assert.equal(await c.total.innerText(),money(180000));
 if(await c.pay.isEnabled())await c.pay.click();
 await c.terms.check();await c.pick(pablo).check();
 assert.equal(await c.terms.isChecked(),false);assert.equal(await c.total.innerText(),money(370000));
 await c.pick(bobby).uncheck();assert.equal(await c.total.innerText(),money(190000));
 await c.pick(pablo).uncheck();
 assert.ok(await c.pay.isDisabled()||!await c.pay.isVisible());
 assert.deepEqual(c.writes,[]);assert.deepEqual(c.checkouts,[]);assert.deepEqual(c.state.items,[native(bobby),native(pablo)])
});
test('Choosing both items takes the native cart straight to checkout',async t=>{
 const c=await fixture(t);
 await checkout(c);
 assert.deepEqual(c.checkouts,[[native(bobby),native(pablo)]]);assert.deepEqual(c.writes,[])
});
test('Pay Bobby first, then buy the unchecked saved Pablo from an empty Sapo cart',async t=>{
 const c=await fixture(t);
 await c.pick(pablo).uncheck();
 await checkout(c);
 assert.deepEqual(c.writes,['saveLater','change']);assert.deepEqual(c.checkouts,[[native(bobby)]]);
 assert.deepEqual(c.state.saved,[later(pablo)]);
 // The test harness simulates completion, never submitting a real order.
 c.state.items=[];await c.visit();
 assert.equal(await c.rows.count(),1);assert.equal(await c.pick(bobby).count(),0);
 assert.equal(await c.pick(pablo).isChecked(),false);assert.equal(await c.terms.isChecked(),false);
 await c.pick(pablo).check();assert.equal(await c.total.innerText(),money(190000));
 assert.deepEqual(c.writes,['saveLater','change']);
 await checkout(c);
 assert.deepEqual(c.writes,['saveLater','change','add','dropLater']);
 assert.deepEqual(c.checkouts,[[native(bobby)],[native(pablo)]]);assert.deepEqual(c.state.saved,[]);
 c.state.items=[];await c.page.goto(shop+'/cart');
 await c.root.getByText('Giỏ hàng của bạn đang trống.').waitFor();
 assert.equal(await c.rows.count(),0)
});
test('Restoring two units uses the signed quantity and unit price, once',async t=>{
 const c=await fixture(t,{restore:true,quantity:2});
 await c.pick(pablo).check();assert.equal(await c.total.innerText(),money(380000));
 await checkout(c);assert.deepEqual(c.writes,['add','dropLater']);
 assert.deepEqual(c.checkouts,[[native(pablo,2)]])
});
test('A changed native cart before confirmation blocks every write',async t=>{
 const c=await fixture(t);
 await c.pick(pablo).uncheck();c.state.items.reverse();
 await reject(c);assert.deepEqual(c.writes,[]);assert.deepEqual(c.state.items,[native(pablo),native(bobby)])
});
for(const fault of ['missing','wrong-quantity','wrong-product','invalid-price','save-lost','changed-during-save']){
 test('No removal when saving the unchecked line fails verification: '+fault,async t=>{
  const c=await fixture(t,{fault});
  await c.pick(pablo).uncheck();await reject(c);
  assert.deepEqual(c.writes,['saveLater']);
  const expected=[native(bobby),native(pablo)];
  assert.deepEqual(c.state.items,fault==='changed-during-save'?expected.reverse():expected)
 })
}
for(const fault of ['remove-ignored','remove-lost']){
 test('No checkout or second removal after an unconfirmed change: '+fault,async t=>{
  const c=await fixture(t,{fault});await c.pick(pablo).uncheck();
  await reject(c);
  assert.deepEqual(c.writes,['saveLater','change']);assert.deepEqual(c.state.saved,[later(pablo)]);
  assert.deepEqual(c.state.items,fault==='remove-lost'?[native(bobby)]:[native(bobby),native(pablo)])
 })
}
for(const fault of ['add-lost','price-on-add','drop-lost']){
 test('No checkout or repeated additions after a failed restoration: '+fault,async t=>{
  const c=await fixture(t,{restore:true,fault});
  await c.pick(pablo).check();await reject(c);
  assert.deepEqual(c.writes,fault==='drop-lost'?['add','dropLater']:['add']);
  assert.deepEqual(c.state.saved,fault==='drop-lost'?[]:[later(pablo)]);
  assert.deepEqual(c.state.items,[native(pablo,1,fault==='price-on-add'?200000:pablo.price)])
 })
}

test('A different signed-in account cannot save or remove another buyer’s line',async t=>{
 const c=await fixture(t);
 await c.pick(pablo).uncheck();
 c.state.account='3333';
 await reject(c);
 assert.deepEqual(c.writes,[]);assert.deepEqual(c.state.items,[native(bobby),native(pablo)])
});
test('A saved revision replaced in another session cannot be added or dropped',async t=>{
 const c=await fixture(t,{restore:true});
 await c.pick(pablo).check();
 c.state.saved[0].rev='c'.repeat(24);
 await reject(c);
 assert.deepEqual(c.writes,[]);assert.deepEqual(c.state.items,[]);
 assert.equal(c.state.saved[0].rev,'c'.repeat(24))
});
test('Select all and clear all are local and leave no prior checkout consent',async t=>{
 const c=await fixture(t);
 const toggle=c.root.locator('.uc-select-all');
 await c.terms.check();await toggle.click();
 assert.equal(await c.pick(bobby).isChecked(),false);
 assert.equal(await c.pick(pablo).isChecked(),false);
 assert.equal(await c.terms.isChecked(),false);
 await toggle.click();
 assert.equal(await c.pick(bobby).isChecked(),true);
 assert.equal(await c.pick(pablo).isChecked(),true);
 assert.equal(await c.terms.isChecked(),false);
 assert.equal(await c.total.innerText(),money(370000));
 assert.deepEqual(c.writes,[]);assert.deepEqual(c.checkouts,[])
});
test('An interrupted restore merges the native and saved copy on return without another add',async t=>{
 const c=await fixture(t,{restore:true,fault:'add-lost'});
 await c.pick(pablo).check();await reject(c);
 assert.deepEqual(c.writes,['add']);
 await c.visit();
 assert.equal(await c.rows.count(),1);
 assert.equal(await c.pick(pablo).isChecked(),false);
 await c.pick(pablo).check();
 assert.equal(await c.total.innerText(),money(190000));
 await checkout(c);
 assert.deepEqual(c.writes,['add','dropLater']);
 assert.deepEqual(c.state.saved,[]);
 assert.deepEqual(c.checkouts,[[native(pablo)]])
});
