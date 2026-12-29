/* Sapo-like retail fixtures only. Every browser request is intercepted locally. */
const {before,after,test}=require('node:test');
const fs=require('node:fs'),assert=require('node:assert/strict'),{chromium}=require('playwright');
const js=fs.readFileSync(__dirname+'/../quick-cart.js','utf8');
const css=fs.readFileSync(__dirname+'/../quick-cart.css','utf8');
const url='https://scmhobbystore.com';
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>browser.close());
const line=(variant_id,quantity=1)=>({variant_id,product_id:100+variant_id,quantity});
async function open(t,{items=[],lang='vi',stock='1',mode='',path='/football-cards',variants=[21,23],width=320}={}){
 const page=await browser.newPage({viewport:{width,height:820}});
 page.setDefaultTimeout(3500);
 const requests=[],writes=[],errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 t.after(async()=>{await page.close();assert.deepEqual(errors,[])});
 const tile=n=>'<article class="s-tile"><a href="/item'+n+'"><h3>Trading card #'+n+'</h3></a><form class="sc-quick" data-stock="'+stock+'" data-product="'+(100+n)+'" method="post" action="/cart/add"><input type="hidden" name="variantId" value="'+n+'"><input name="quantity" value="1" type="hidden"><button type="submit">Thêm vào giỏ hàng</button></form></article>';
 await page.route('**/*',async route=>{
  const req=route.request(),p=new URL(req.url()).pathname;
  if(p===path)return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><style>.s-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}'+css+'</style><script>'+js+'</script><a href="/cart" class="s-bag"><span class="count_item_pr">0</span></a><section class="sc-live" data-sc-kind="single"><a href="/dau-gia">Đấu giá</a></section><div class="sc-shop"><div class="s-grid">'+variants.map(tile).join('')+'<article class="s-tile"><a class="sc-quick-options" href="/multi">Chọn phân loại</a></article><article class="s-tile">Hết hàng</article></div></div>'});
  requests.push(req.method()+' '+p);
  if(p==='/cart.js'&&req.method()==='GET'){
   if(mode==='invalid'||(mode==='receipt'&&writes.length))return route.fulfill({json:{item_count:5,items:[]}});
   return route.fulfill({json:{item_count:items.reduce((n,i)=>n+i.quantity,0),items:items.length?items:null}})
  }
  if(p==='/cart/add.js'&&req.method()==='POST'){
   const payload=Object.fromEntries(new URLSearchParams(req.postData()));writes.push(payload);
   if(mode==='sold')return route.fulfill({status:422,json:{error:'confidential upstream detail'}});
   const variant=Number(payload.variantId),old=items.find(i=>i.variant_id===variant);
   if(old)old.quantity++;else items.push(line(variant));
   if(mode==='lost')return route.abort();
   return route.fulfill({json:{}})
  }
  errors.push(req.url());return route.abort()
 });
 await page.goto(url+path+(lang==='en'?'?lang=en':''));
 const buttons=page.locator('form.sc-quick button'),links=page.locator('form.sc-quick a');
 return {page,buttons,links,items,writes,requests,count:()=>page.locator('.count_item_pr').innerText()}
}
test('Retail tiles add the right variant once, maintain the count and keep browsing with a cart link',async t=>{
 const {buttons,page,links,writes,requests,items,count}=await open(t,{items:[line(43,2)]});
 assert.equal(await buttons.count(),2);
 assert.equal(await page.locator('.sc-live button').count(),0);
 assert.equal(await page.locator('a.sc-quick-options').getAttribute('href'),'/multi');
 assert.deepEqual(requests,[]);
 assert.ok(await buttons.first().evaluate(b=>b.clientWidth>=b.scrollWidth&&b.clientHeight>=42));
 await buttons.first().evaluate(b=>{b.click();b.click();b.form.requestSubmit()});
 await links.first().waitFor();
 assert.equal(await links.first().innerText(),'Xem giỏ hàng');
 assert.equal(await links.first().getAttribute('href'),'/cart');
 assert.deepEqual(writes,[{variantId:'21',quantity:'1'}]);
 assert.deepEqual(requests,['GET /cart.js','POST /cart/add.js','GET /cart.js']);
 assert.equal(await count(),'3');
 assert.deepEqual(items,[line(43,2),line(21)]);
 assert.equal(page.url(),url+'/football-cards');
 assert.ok(await buttons.first().isHidden());
 assert.ok(await buttons.last().isEnabled())
});
test('English single card already in cart never generates another add request',async t=>{
 const {buttons,links,requests,count}=await open(t,{lang:'en',path:'/single-cards',items:[line(21)]});
 assert.equal(await buttons.first().innerText(),'Add to cart');
 await buttons.first().click();await links.first().waitFor();
 assert.equal(await links.first().getAttribute('href'),'/cart?lang=en');
 assert.equal(await links.first().innerText(),'View cart');
 assert.deepEqual(requests,['GET /cart.js']);
 assert.equal(await count(),'1')
});
test('Two different tiles are serialized, including a lost POST reply and a first empty cart',async t=>{
 const {buttons,links,count,writes,requests}=await open(t,{mode:'lost'});
 await buttons.evaluateAll(bs=>bs.forEach(b=>b.click()));
 await links.last().waitFor();assert.equal(await count(),'2');
 assert.deepEqual(writes.map(x=>x.variantId),['21','23']);
 assert.deepEqual(requests,['GET /cart.js','POST /cart/add.js','GET /cart.js','GET /cart.js','POST /cart/add.js','GET /cart.js'])
});
test('Multiple units stop at the stock limit',async t=>{
 const {buttons,links,count,writes}=await open(t,{stock:'2'});
 await buttons.first().click();await links.first().waitFor();assert.ok(await buttons.first().isEnabled());
 await buttons.first().click();await buttons.first().waitFor({state:'hidden'});assert.equal(await count(),'2');
 assert.equal(writes.length,2)
});
test('Declined stock, invalid cart and ambiguous readbacks show safe messages without replay',async t=>{
 for(const [mode,message] of [['sold','Không đủ hàng'],['invalid','Chưa thể kiểm tra'],['receipt','Chưa xác nhận được']]){
  const {page,buttons,writes}=await open(t,{mode});
  await buttons.first().click();
  await page.getByText(new RegExp(message)).waitFor();
  assert.ok(!(await page.locator('body').innerText()).includes('confidential'));
  assert.equal(writes.length,mode==='invalid'?0:1)
 }
});
test('Zero stock, excluded payment variant and unrelated pages do not initialize a cart mutation',async t=>{
 for(const opts of [{stock:'0'},{variants:[244307329]}]){
  const {buttons,page,requests}=await open(t,opts);await buttons.first().click();
  await page.getByText('Không đủ hàng để thêm.').waitFor();assert.deepEqual(requests,[])
 }
 const {links}=await open(t,{path:'/dau-gia'});assert.equal(await links.count(),0)
});
