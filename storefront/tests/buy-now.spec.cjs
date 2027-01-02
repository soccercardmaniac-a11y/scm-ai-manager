// The storefront runs unmodified. Every network request stays in this fixture.
const fs=require('node:fs'),assert=require('node:assert/strict'),test=require('node:test'),{chromium}=require('playwright');
const asset=name=>fs.readFileSync(__dirname+'/../'+name,'utf8');
const js='(()=>{\n'+asset('collector-cart.js')+'\n;\n'+asset('collector.js')+'\n})();';
const variant=(id,available=true,price=35000)=>({id:String(id),available,price});
const product=(id,changes={})=>({id:String(id),title:'SCM '+id,url:'/card-'+id,price:35000,types:[],
 single:true,quick:true,available:true,order:false,lead:false,categories:['single'],variants:[variant(id+100)],...changes});
const rows=[product(101),product(102,{order:true}),product(103,{available:false}),product(104,{lead:true}),
 product(105,{categories:['single','pre-order']}),product(106,{variants:[variant(206,false)]}),
 product(107,{price:1,variants:[variant(207,true,1)]}),product(108,{order:undefined})];
const listing='<section class="sc-catalog"></section>';
const native=`<article class="s-tile" style="width:min(47%,310px)"><a href="/card-101"><div class="s-info">SCM 101</div></a>
 <form class="sc-quick" method="post" action="/cart/add" data-product="101" data-stock="1" data-sc-bound="1">
 <input type="hidden" name="variantId" value="201"><input type="hidden" name="quantity" value="1">
 <button type="submit">Thêm vào giỏ hàng</button><span class="sc-quick-state"></span><a href="/cart" hidden>Xem giỏ hàng</a></form></article>`;
const detail=`<h1 class="title-product">SCM 101</h1><div id="scm-offers" data-product="101"><template>
 <span data-variant="201" data-price="35000" data-stock="1" data-available="1" data-tracked="1"></span>
 <span data-variant="202" data-price="35000" data-stock="4" data-available="1" data-tracked="1"></span>
 <span data-variant="203" data-price="35000" data-stock="0" data-available="0" data-tracked="1"></span></template></div>
 <form id="add-to-cart-form" action="/cart/add" method="post">
 <select name="variantId"><option value="201">A</option><option value="202">B</option><option value="203">C</option></select>
 <div class="flex-quantity"><div class="qty-ant"><input name="quantity" value="1"></div>
 <div class="btn-mua button_actions"><button class="btn-cart" type="submit">Thêm vào giỏ hàng</button></div>
 <div class="btn-mua"><button class="btn-buy-now" type="button" onclick="location.assign('/checkout')">Mua ngay</button></div></div></form>`;
const line=(variant_id,quantity)=>({variant_id,quantity,product_id:101});
async function setup(t,width,path,html,{catalog=rows,items=[],lostReply=false,rejected=false,guest=false}={}){
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width,height:900}}),errors=[],calls=[];
 page.setDefaultTimeout(4000);
 page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
 const body='<!doctype html><meta charset="utf-8"><style>'+asset('quick-cart.css')+'</style><body><div id="sc-notice-bell" data-customer="'+(guest?'':'1234')+'"></div>'+html;
 await page.route('**/*',r=>{
  const req=r.request(),url=new URL(req.url()),p=url.pathname;
  if(req.isNavigationRequest())return r.fulfill({contentType:'text/html',body:p===path?body:'<body>Cart</body>'});
  if(p==='/scm/collect'&&req.method()==='GET')return r.fulfill({headers:{'access-control-allow-origin':'*'},json:catalog});
  if(p==='/cart.js'&&req.method()==='GET'){
   calls.push('read');
   return r.fulfill({json:{total_price:35000*items.reduce((n,x)=>n+x.quantity,0),item_count:items.reduce((n,x)=>n+x.quantity,0),items}})
  }
  if(p==='/cart/add.js'&&req.method()==='POST'){
   const params=Object.fromEntries(new URLSearchParams(req.postData()));
   calls.push(params);
   if(rejected)return r.fulfill({status:422,json:{}})
   const item=items.find(x=>x.variant_id===+params.variantId)??line(+params.variantId,0);
   if(!item.quantity)items.push(item);
   item.quantity+=+params.quantity;
   return lostReply?r.abort():r.fulfill({json:item})
  }
  return r.abort()
 });
 await page.goto('https://example.test'+path);
 await page.addScriptTag({content:js});
 return {page,calls}
}
async function checkButtons(form,selector){
 const buy=form.locator(selector),add=form.locator('button[type=submit]');
 await buy.waitFor();
 assert.equal(await buy.textContent(),'Mua ngay');assert.equal(await add.textContent(),'Thêm vào giỏ hàng');
 const [a,b,box]=await Promise.all([add,buy,form].map(x=>x.boundingBox()));
 assert.ok(a&&b&&a.width>0&&b.width>0);
 assert.ok(a.x+a.width<=b.x+1&&Math.abs(a.y-b.y)<2,'side-by-side purchase actions');
 assert.ok(await form.evaluate(n=>n.getBoundingClientRect().right<=innerWidth+1),'form fits viewport');
 for(const x of [a,b])assert.ok(x.x>=box.x-1&&x.x+x.width<=box.x+box.width+1,'actions fit inside form');
 for(const x of [add,buy])assert.ok(await x.evaluate(n=>n.scrollWidth<=n.clientWidth+1&&n.scrollHeight<=n.clientHeight+1),'button text fits');
 return buy
}
for(const width of [320,1440]){
 test('Only in-stock cards can buy now, repeated click and lost add response, width '+width,async t=>{
  const {page,calls}=await setup(t,width,'/trading-cards',listing,{lostReply:true});
  const buy=await checkButtons(page.locator('form.sx-quick[data-product="101"]'),'.sx-buy-now');
  assert.equal(await page.locator('.sx-card').count(),rows.length);
  assert.equal(await page.locator('.sx-card .sx-buy-now').count(),1);
  await buy.evaluate(n=>{n.click();n.click()});
  await page.waitForURL('https://example.test/cart#buy-now-201-1');
  assert.deepEqual(calls,['read',{variantId:'201',quantity:'1'},'read'])
 });
 test('Existing native product buttons use the selected variant and add only the missing quantity, width '+width,async t=>{
  const catalog=[product(101,{quick:false,single:false,variants:[variant(201),variant(202),variant(203,false)]})];
  const {page,calls}=await setup(t,width,'/card-101',detail,{catalog,items:[line(201,1),line(202,1)]});
  const form=page.locator('#add-to-cart-form');
  const buy=await checkButtons(form,'.btn-buy-now.sx-buy-now');
  await form.locator('select').selectOption('203');await buy.waitFor({state:'hidden'});
  await form.locator('select').selectOption('202');await form.locator('[name=quantity]').fill('3');
  assert.equal(await form.getByRole('button',{name:'Mua ngay'}).count(),1);
  await buy.click();await page.waitForURL('https://example.test/cart#buy-now-202-3');
  assert.deepEqual(calls,['read',{variantId:'202',quantity:'2'},'read'])
 })
}
test('A native tile with an existing quick-cart binding reuses a cart item',async t=>{
 const {page,calls}=await setup(t,320,'/single-cards',native,{items:[line(201,1)]});
 const buy=await checkButtons(page.locator('article.s-tile .sc-quick'),'.sx-buy-now');
 await buy.click();await page.waitForURL('https://example.test/cart#buy-now-201-1');
 assert.deepEqual(calls,['read'])
});
test('A rejected add is checked once and never redirects or retries',async t=>{
 const {page,calls}=await setup(t,320,'/trading-cards',listing,{rejected:true});
 await page.locator('.sx-card .sx-buy-now').click();
 await page.locator('.sx-alert').waitFor();
 assert.equal(page.url(),'https://example.test/trading-cards');
 assert.deepEqual(calls,['read',{variantId:'201',quantity:'1'},'read'])
});
test('Guest confirms terms before checkout. Recheck a changed cart instead of paying for extras',async t=>{
 const items=[],{page,calls}=await setup(t,320,'/trading-cards',listing,{guest:true,items});
 await page.locator('.sx-buy-now').click();
 const dialog=page.getByRole('dialog'),pay=dialog.getByRole('button',{name:'Thanh toán'});
 await pay.click();
 assert.ok(dialog&&await dialog.isVisible());
 assert.equal(await dialog.getByRole('checkbox').isChecked(),false);
 assert.match(await dialog.innerText(),/35.000₫/);
 await dialog.getByRole('checkbox').check();
 items.push(line(244,2));
 await pay.click();await page.waitForURL('https://example.test/cart');
 assert.deepEqual(calls,['read',{variantId:'201',quantity:'1'},'read','read'])
});
test('Guest can go directly to checkout with a single verified item',async t=>{
 const {page,calls}=await setup(t,375,'/trading-cards',listing,{guest:true,items:[line(201,1)]});
 await page.locator('.sx-buy-now').click();
 const dialog=page.getByRole('dialog');
 await dialog.getByRole('checkbox').check();
 await dialog.getByRole('button',{name:'Thanh toán'}).click();
 await page.waitForURL('https://example.test/checkout');
 assert.deepEqual(calls,['read','read'])
});
test('Guest keeps unrelated items and gets a choice of reviewing the basket or signing in',async t=>{
 const {page,calls}=await setup(t,375,'/trading-cards',listing,{guest:true,items:[line(244,1)]});
 await page.locator('.sx-buy-now').click();
 const dialog=page.getByRole('dialog');
 await dialog.getByRole('link',{name:'Đăng nhập'}).waitFor();
 assert.equal(await dialog.getByRole('button',{name:'Thanh toán'}).count(),0);
 await dialog.getByRole('link',{name:'Xem giỏ hàng'}).click();await page.waitForURL('https://example.test/cart');
 assert.deepEqual(calls,['read',{variantId:'201',quantity:'1'},'read'])
});
test('Regular add still uses its own cart flow, with no checkout prompt',async t=>{
 const {page,calls}=await setup(t,375,'/trading-cards',listing,{guest:true});
 const form=page.locator('.sx-quick[data-product="101"]');
 await form.getByRole('button',{name:'Thêm vào giỏ hàng'}).click();
 await form.getByRole('link',{name:'Xem giỏ hàng'}).waitFor();
 assert.equal(await page.getByRole('dialog').count(),0);
 assert.deepEqual(calls,['read',{variantId:'201',quantity:'1'},'read'])
});
test('Home shows paired buttons for available single-option stock, no forced pack selection or preorder',async t=>{
 const catalog=[product(101,{kind:'box',quick:false,single:false,categories:['box-pack']}),
  product(102,{kind:'pack',quick:false,single:false,categories:['box-pack'],variants:[variant(202),variant(203)]}),
  product(104,{order:true,categories:['box-pack']})];
 const {page}=await setup(t,375,'/','<section class="sc-retail"></section>',{catalog});
 await checkButtons(page.locator('form.sx-quick[data-product="101"]'),'.sx-buy-now');
 assert.equal(await page.locator('.sx-buy-now').count(),1)
});
