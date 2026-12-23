/* Offline only. Run with SCM_CHROMIUM=/path/to/chromium node --test auction/tests/bid.spec.cjs */
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright');
const read=ext=>fs.readFileSync(path.join(__dirname,'../bid.'+ext),'utf8');
const css=read('css'),script=read('js'),bwt=read('bwt');
const markup=bwt.replace('/*SCM_PORTAL_CSS*/',()=>css).replace('/*SCM_PORTAL_JS*/',()=>script);
const proof=(page,account=11)=>'<template id="sl-proof">'+account+'.'+page+'.'+'a'.repeat(64)+'</template>';
const now=1893400000;
const lot={sale:true,proxy:true,deposit:0,id:'box',title:'DAKA Barcelona 2025–26',image:'/img',description:'<sample>',status:'open',opening:10000,step:5000,price:20000,next:25000,start:now-120,end:now+1200,participants:2,bids:3,recentBids:[{price:20000,at:now-5,mine:false}]};
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{if(browser)await browser.close()});
async function shop(t,{logged=true,manager=false,lots=[{...lot}],wallet=null,change,path='/dau-gia',width=375}={}){
 const page=await browser.newPage({viewport:{width,height:832}}),calls=[],errors=[];
 const state={verified:logged,manager,live:true,opened:false,lots,wallet,now};
 page.setDefaultTimeout(2800);page.on('pageerror',e=>errors.push(e.message));
 const html=markup.replace(/{% comment %}.*{% endcomment %}/,'')
  .replace(/{% assign scm_page[\s\S]*?{% endif %}/,()=>logged?proof(1):'<span id="sl-page" hidden>1</span>')
  .replace(/{% if customer %}(.*?){% else %}(.*?){% endif %}/,(_,a,b)=>logged?a:b);
 const headers={'access-control-allow-origin':'*','access-control-allow-methods':'GET,POST,OPTIONS','access-control-allow-headers':'content-type'};
 const session={account:11};
 await page.route('**/*',async route=>{
  const request=route.request(),url=new URL(request.url());
  if(request.method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/dau-gia')return route.fulfill({contentType:'text/html',body:url.searchParams.has('page')?proof(url.searchParams.get('page'),session.account):'<!doctype html><meta charset="UTF-8"><body style="margin:0">'+html});
  if(url.pathname==='/img')return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="210" height="210"></svg>'});
  if(url.pathname==='/scm/auction/desk.js'&&url.search==='?v=9')return route.fulfill({contentType:'application/javascript',headers,body:'export function mount(h,t){if(typeof t==="function")h.textContent="desk mount ok"}'});
  if(url.pathname==='/scm/auction/v1'){
   const req=request.postDataJSON();calls.push(req);
   if(req.op==='challenge')return route.fulfill({headers,json:{challenge:'a'.repeat(48),pages:[100000001,600000001]}});
   if(req.op==='view')return route.fulfill({headers,json:state});
   if(change)return route.fulfill({headers,json:await change(req,state)});
  }
  errors.push(request.method()+' '+url.pathname);return route.abort()
 });
 t.after(async()=>{await page.close();assert.deepEqual(errors,[])});
 await page.goto('https://shop.test'+path);
 if(!path.includes('quan-tri'))await page.waitForSelector('#sl-lots .sl-lot,#sl-lots .sl-empty h2');
 return {page,calls,state,session,click:label=>page.getByRole('button',{name:label,exact:true}).click()}
}
test('bundle fits template and avoids legacy simulator, funding, storage and sensitive customer fields',()=>{
 assert.ok(Buffer.byteLength(markup)<72000);
 assert.equal((markup.match(/__SERVER_ONLY__/g)||[]).length,1);
 assert.doesNotMatch(css+script,/\{\{|\{%|<\/script|<\/style|localStorage|sessionStorage|document\.cookie/);
 assert.doesNotMatch(markup,/customer\.(email|phone|address)|sl-demo|practice\.js|Nạp tiền|Kích hoạt ví/);
});
test('guest and practice are read only, gallery and complete price guide fit mobile',async t=>{
 const {page,calls,click}=await shop(t,{logged:false,lots:[{...lot,photos:['/img','/img']},{...lot,id:'test',practice:true,sale:false}]});
 assert.deepEqual(calls,[{op:'view',proof:''}]);assert.equal(await page.locator('#sl-lots a').count(),1);
 assert.match(await page.locator('[data-lot="test"]').innerText(),/Phiên thử • Không bán/);
 assert.equal(await page.locator('sample').count(),0);
 await page.locator('.sl-photo').first().click();await click('Sau ›');await click('Đóng');
 await page.locator('#sl-steps').click();assert.equal(await page.locator('tbody tr').count(),10);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
});
test('signed-in customer without wallet submits private maximum only after explicit confirmation',async t=>{
 const {page,click,calls}=await shop(t,{change:(req,s)=>{
  Object.assign(s.lots[0],{leading:true,myMax:req.price,bids:4,price:25000,next:req.price+1});
  return s
 }});
 assert.equal(await page.isVisible('#sl-legacy'),false);
 await click('Đặt giá tối đa');const field=page.locator('#sl-max');
 assert.equal(await field.inputValue(),'25.000');
 await click('Tăng một bước');assert.equal(await field.inputValue(),'30.000');
 for(const n of ['2.0','24.999','10.000.000.001','1e7']){
  await field.fill(n);await click('Xem lại giá');assert.match(await page.locator('#sl-error').innerText(),/Nhập số tiền/)
 }
 await field.fill('32783');await click('Xem lại giá');await click('Sửa giá');await click('Xem lại giá');
 assert.deepEqual(calls.map(r=>r.op),['challenge','view']);
 await click('Xác nhận đặt giá');await page.waitForSelector('#sl-modal',{state:'hidden'});
 const req=calls.find(r=>r.op==='offer');assert.deepEqual(Object.keys(req).sort(),['key','lot','op','price','proof','version']);
 assert.equal(req.price,32783);assert.equal(req.version,3);assert.equal(req.lot,lot.id);assert.match(req.key,/^[0-9a-f-]{36}$/);assert.equal(req.proof.responses.length,2);
 assert.match(await page.locator('#sl-lots').innerText(),/Bạn đang dẫn đầu/);
 await click('Nâng giá tối đa');assert.equal(await field.inputValue(),'32.784')
});
test('version conflict refreshes minimum and requires a new choice before sending another bid',async t=>{
 const {page,click,calls}=await shop(t,{change:(_,s)=>{Object.assign(s.lots[0],{price:30000,bids:4,next:35000});return {error:'price'}}});
 await click('Đặt giá tối đa');await click('Xem lại giá');await click('Xác nhận đặt giá');
 await page.getByText(/Giá vừa thay đổi/).waitFor();
 assert.match(await page.locator('#sl-bound').innerText(),/35.000/);
 assert.equal(calls.filter(r=>r.op==='offer').length,1)
});
test('only winner sees valid payment deadline, expired and paid Keep Stack never offer another checkout',async t=>{
 const win={...lot,winner:true,status:'won',deadline:now+85000,end:now-1400,due:20000};
 const {page,click}=await shop(t,{lots:[win,{...win,id:'paid',status:'paid',fulfillment:'stack'},{...win,id:'expired',status:'expired',deadline:now-1},{...win,id:'other',winner:false}]});
 assert.equal(await page.locator('#sl-badge').textContent(),'1');assert.equal(await page.locator('#sl-lots a[href="/cart"]').count(),1);
 assert.match(await page.locator('[data-lot="box"] time').textContent(),/^23:36:/);
 assert.match(await page.locator('[data-lot="paid"]').innerText(),/Keep Stack/);
 assert.match(await page.locator('[data-lot="expired"]').innerText(),/hết hạn/);
 await click('Đã thắng');assert.equal(await page.locator('.sl-lot').count(),3);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
});
test('manager cannot bid and can open signed in administration',async t=>{
 const {page}=await shop(t,{manager:true,width:1280});assert.equal(await page.isVisible('#sl-manager'),true);
 assert.equal(await page.locator('.sl-lot .sl-btn').count(),0);
 const desk=await shop(t,{manager:true,path:'/dau-gia?quan-tri=1'});await desk.page.getByText('desk mount ok').waitFor();
 assert.equal(desk.calls.find(r=>r.op==='view').desk,true)
});
test('previous funds are accessible for withdrawal and revocation only',async t=>{
 const {page,click,calls}=await shop(t,{wallet:{free:20000,held:0,wait:0,pending:[],history:[]},change:(req,s)=>{
  s.wallet=req.op==='withdraw'?{free:0,wait:20000,pending:[{id:'old',amount:20000}]}:null;return s
 }});
 await click('Yêu cầu rút tiền');await click('Gửi yêu cầu rút');
 await click('Lịch sử và yêu cầu rút');await click('Hủy yêu cầu rút 20.000₫');
 await page.waitForSelector('#sl-legacy',{state:'hidden'});
 assert.equal(calls.find(r=>r.op==='withdraw').amount,20000);
 assert.equal(calls.find(r=>r.op==='revoke').reference,'old')
});
test('fresh challenge detects a new account and clears personal details',async t=>{
 const {session,page}=await shop(t,{lots:[{...lot,myMax:77777,leading:true,next:77778}]});
 session.account=12;await page.locator('#sl-refresh').click();await page.getByText(/Phiên đăng nhập đã hết/).first().waitFor();
 assert.doesNotMatch(await page.locator('body').innerText(),/77.777/)
});
