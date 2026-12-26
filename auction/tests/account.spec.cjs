/* Offline only. Use the actual account snippet with synthetic Sapo proofs. */
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),{chromium}=require('playwright');
const src=fs.readFileSync(path.join(__dirname,'../../scm_store_actions.py'),'utf8');
const control=src.split('PARTNER_CONTROL=r"""')[1].split('"""')[0]
 .replace('{% if customer %}','').replace('{% endif %}','').replace('{{ customer.id }}','11');
const modern=fs.readFileSync(path.join(__dirname,'../../storefront/account89.bwt'),'utf8');
const headers={'access-control-allow-origin':'https://shop.test','access-control-allow-methods':'POST,OPTIONS','access-control-allow-headers':'content-type'};
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{if(browser)await browser.close()});
async function account(t,{manager=true,verified=true,partner=false,shipping=false,gradingCamera=false,id=11,lang='vi',mobile=false}={}){
 const page=await browser.newPage({viewport:{width:320,height:700}});
 const calls=[],errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 t.after(async()=>{await page.close();assert.deepEqual(errors,[])});
 const menu='<ul><li class="scm-wins-row"><a class="scm-wins" href="/cart#scm-wins">Giỏ thắng đấu giá</a></li><li class="scm-logout-row"><a class="scm-logout" href="/account/logout">Đăng xuất</a></li></ul>';
 const html='<!doctype html><meta charset="utf-8">'+(mobile?
  '<section class="page_customer_account"><div class="container"><div class="col-left-ac"><div class="block-account">'+
   menu.replace('<ul>','<ul><li><a href="/dau-gia?kho=1">Ship hàng Keep Stack</a></li>')+
   '</div></div><div class="col-right-ac"><div class="name-account"></div></div></div></section>'+control+modern:menu+control);
 const pages=[100001111,500002222],challenge='d'.repeat(48);
 await page.route('**/*',route=>{
  const req=route.request(),url=new URL(req.url());
  if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/account')return route.fulfill({contentType:'text/html',body:html});
  if(url.pathname==='/dau-gia'){
   const n=Number(url.searchParams.get('page'));
   if(pages.includes(n))return route.fulfill({contentType:'text/html',body:'<template id="sl-proof">'+id+'.'+n+'.'+'c'.repeat(64)+'</template>'})
  }
  if(url.pathname==='/scm/auction/v1'){
   const body=req.postDataJSON();calls.push(body);
   if(body.op==='challenge')return route.fulfill({headers,json:{challenge,pages}});
   if(body.op==='role')return route.fulfill({headers,json:{verified,manager,partner,shipping,gradingCamera}})
  }
  errors.push(req.method()+' '+url.pathname);return route.abort()
 });
 await page.goto('https://shop.test/account?lang='+lang,{waitUntil:'networkidle'});
 return {page,calls,pages,challenge}
}
test('only the verified owner gains the shortcut and the signed check has no side effects',async t=>{
 for(const lang of ['vi','en']){
  const {page,calls,pages,challenge}=await account(t,{lang});
  assert.deepEqual(calls,[{op:'challenge'},{op:'role',proof:{challenge,responses:pages.map(n=>'11.'+n+'.'+'c'.repeat(64))}}]);
  const name=lang==='en'?'Partners and staff':'Đối tác và nhân viên';
  assert.equal(await page.getByRole('link',{name,exact:true}).getAttribute('href'),'/dau-gia?doi-tac=1');
  const dispatch=lang==='en'?'Shipping':'Giao hàng';
  assert.equal(await page.getByRole('link',{name:dispatch,exact:true}).getAttribute('href'),'/dau-gia?doi-tac=1&giao-hang=1');
  const grading=lang==='en'?'Manage grading':'Quản lý Grading';
  assert.equal(await page.getByRole('link',{name:grading,exact:true}).getAttribute('href'),'/grading?manage=1');
  assert.deepEqual(await page.locator('li a').allTextContents(),['Giỏ thắng đấu giá',name,dispatch,grading,'Đăng xuất']);
  await page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true})));
  assert.equal(await page.getByRole('link',{name}).count(),0);
  assert.equal(await page.getByRole('link',{name:dispatch}).count(),0)
 }
});
test('shipping staff gets only the dispatch shortcut and no partner controls',async t=>{
 const {page}=await account(t,{manager:false,shipping:true});
 assert.deepEqual(await page.locator('li a').allTextContents(),['Giỏ thắng đấu giá','Giao hàng','Đăng xuất']);
 await page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true})));
 assert.deepEqual(await page.locator('li a').allTextContents(),['Giỏ thắng đấu giá','Đăng xuất'])
});
test('regular, unverified and changed accounts never show the privileged shortcut',async t=>{
 for(const config of [{manager:false},{verified:false,shipping:true,partner:true},{id:12,shipping:true,partner:true},{manager:false,shipping:'true',partner:'true'}]){
  const {page,calls}=await account(t,config);
  assert.deepEqual(await page.locator('li a').allTextContents(),['Giỏ thắng đấu giá','Đăng xuất']);
  assert.equal(calls.length,config.id?1:2)
 }
});
test('camera role is separate from shipping and owner-only shortcuts',async t=>{
 const {page}=await account(t,{manager:false,gradingCamera:true});
 assert.deepEqual(await page.locator('li a').allTextContents(),['Giỏ thắng đấu giá','Ảnh Grading','Đăng xuất']);
 assert.equal(await page.getByRole('link',{name:'Ảnh Grading'}).getAttribute('href'),'/grading?manage=1&photos=1')
});
test('Only a verified partner sees their warehouse shortcut and it coexists with separate staff rights',async t=>{
 for(const lang of ['vi','en']){
  const {page}=await account(t,{manager:false,partner:true,shipping:true,gradingCamera:true,mobile:true,lang});
  const list=page.locator('.ca-staff a');
  assert.deepEqual(await list.allTextContents(),lang==='vi'?['Kho đối tác','Giao hàng','Ảnh Grading']:['Partner warehouse','Shipping','Grading photos']);
  assert.equal(await list.first().getAttribute('href'),'/dau-gia?doi-tac=1');
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true})));
  await page.locator('.ca-staff').waitFor({state:'hidden'});
  assert.equal(await list.count(),0)
 }
});
