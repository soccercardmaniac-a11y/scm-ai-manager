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
async function shop(t,{logged=true,manager=false,lots=[{...lot}],wallet=null,phone=confirmed,email=emailOnFile,outbidMail,clock=false,change,path='/dau-gia',width=375}={}){
 const page=await browser.newPage({viewport:{width,height:832}}),calls=[],errors=[];
 const state={verified:logged,manager,live:true,opened:false,lots,wallet,now};
 if(logged&&!manager)Object.assign(state,{phone,email,outbidMail});
 page.setDefaultTimeout(2800);page.on('pageerror',e=>errors.push(e.message));
 const html=markup.replace(/{% comment %}.*{% endcomment %}/,'')
  .replace(/{% assign scm_page[\s\S]*?{% endif %}/,()=>logged?proof(1):'<span id="sl-page" hidden>1</span>')
  .replace(/{% if customer %}(.*?){% else %}(.*?){% endif %}/,(_,a,b)=>logged?a:b);
 const headers={'access-control-allow-origin':'*','access-control-allow-methods':'GET,POST,OPTIONS','access-control-allow-headers':'content-type'};
 const session={account:11};
 await page.route('**/*',async route=>{
  const request=route.request(),url=new URL(request.url());
  if(request.method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/dau-gia')return route.fulfill({contentType:'text/html',body:request.resourceType()!=='document'&&url.searchParams.has('page')?proof(url.searchParams.get('page'),session.account):'<!doctype html><meta charset="UTF-8"><body style="margin:0">'+html});
  if(url.pathname==='/img')return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="210" height="210"></svg>'});
  if(url.pathname==='/scm/auction/desk.js'&&url.search==='?v=11')return route.fulfill({contentType:'application/javascript',headers,body:'export function mount(h,t){if(typeof t==="function")h.textContent="desk mount ok"}'});
  if(url.pathname==='/scm/auction/english.js')return route.fulfill({contentType:'application/javascript',headers,body:fs.readFileSync(__dirname+'/../english.js','utf8')});
  if(url.pathname==='/scm/auction/dialogs.js'&&url.search==='?v=1')return route.fulfill({contentType:'application/javascript',headers,body:fs.readFileSync(__dirname+'/../dialogs.js','utf8')});
  if(url.pathname==='/scm/auction/batch.js'&&url.search==='?v=1'){
   const body=fs.readFileSync(__dirname+'/../batch.js','utf8').replace('__BATCH_CSS__',()=>JSON.stringify(fs.readFileSync(__dirname+'/../batch.css','utf8')));
   return route.fulfill({contentType:'application/javascript',headers,body})
  }
  if(url.pathname==='/scm/auction/partner.js')return route.fulfill({contentType:'application/javascript',headers,body:'export async function mount(h,t){if((await t()).challenge)h.textContent="partner loaded"}'});
  if(url.pathname==='/scm/auction/v1'){
   const req=request.postDataJSON();calls.push(req);
   if(req.op==='challenge')return route.fulfill({headers,json:{challenge:'a'.repeat(48),pages:[100000001,600000001]}});
   if(req.op==='view'){
    if(session.fail){session.fail--;return route.fulfill({headers,status:503,body:'offline'})}
    return route.fulfill({headers,json:state})
   }
   if(change)return route.fulfill({headers,json:await change(req,state)});
  }
  errors.push(request.method()+' '+url.pathname);return route.abort()
 });
 t.after(async()=>{await page.close();assert.deepEqual(errors,[])});
 if(clock)await page.clock.install();
 await page.goto('https://shop.test'+path);
 if(!path.includes('quan-tri')&&!path.includes('doi-tac'))await page.waitForSelector('#sl-lots .sl-lot,#sl-lots .sl-empty h2');
 return {page,calls,state,session,click:label=>page.getByRole('button',{name:label,exact:true}).click()}
}
test('bundle fits template and avoids legacy simulator, funding, storage and sensitive customer fields',()=>{
 // Match scm_portal.template and reserve space for the deployed proof key.
 const shipped=markup.replace(script,()=>script.replace(/^[ \t]+/gm,'')).replace('__SERVER_ONLY__','x'.repeat(64));
 assert.ok(Buffer.byteLength(shipped)<78000-2048); // Sapo ceiling less a 2 KiB reserve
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
 await page.locator('#sl-steps').click();await page.locator('#sl-body table').waitFor();
 assert.equal(await page.locator('tbody tr').count(),10);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
});
test('signed-in customer without wallet submits private maximum only after explicit confirmation',async t=>{
 const {page,click,calls}=await shop(t,{change:(req,s)=>{
  Object.assign(s.lots[0],{leading:true,myMax:req.price,bids:4,price:25000,next:req.price+1});
  return s
 }});
 assert.equal(await page.isVisible('#sl-legacy'),false);
 await click('Đấu giá');const field=page.locator('#sl-max');
 assert.equal(await field.inputValue(),'25.000');
 await click('Tăng một bước');assert.equal(await field.inputValue(),'30.000');
 for(const n of ['2.0','24.999','10.000.000.001','1e7']){
  await field.fill(n);await click('Xem lại giá');assert.match(await page.locator('#sl-error').innerText(),/Nhập số tiền/)
 }
 await field.fill('32783');await click('Xem lại giá');assert.match(await page.locator('#sl-body').innerText(),/12 giờ từ lúc thắng/);assert.match(await page.locator('#sl-body').innerText(),/vĩnh viễn/);await click('Sửa giá');await click('Xem lại giá');
 assert.deepEqual(calls.map(r=>r.op),['challenge','view']);
 await click('Xác nhận đặt giá');await page.waitForSelector('#sl-modal',{state:'hidden'});
 const req=calls.find(r=>r.op==='offer');assert.deepEqual(Object.keys(req).sort(),['key','lang','lot','op','price','proof','terms','version']);assert.equal(req.lang,'vi');assert.equal(req.terms,'responsibility-v1');
 assert.equal(req.price,32783);assert.equal(req.version,3);assert.equal(req.lot,lot.id);assert.match(req.key,/^[0-9a-f-]{36}$/);assert.equal(req.proof.responses.length,2);
 assert.match(await page.locator('#sl-notice').innerText(),/Bạn đang dẫn đầu/);
 for(const mode of ['Tất cả','Của tôi','Lưới','Đang mở']){
  await click(mode);
  assert.doesNotMatch(await page.locator('#sl-lots').textContent(),/dẫn đầu|32\.784/);
  assert.equal(await page.locator('.sl-cap').textContent(),'Giá tối đa của bạn32.783₫')
 }
 await click('Đấu giá');assert.equal(await field.inputValue(),'32.784');
 assert.match(await page.locator('#sl-body').innerText(),/32\.783/)
});
test('compact bid buttons open the private maximum form in both languages without placing an offer',async t=>{
 const item={...lot,shareCode:10006,category:'single'};
 for(const [suffix,bid,share,label] of [
  ['','Đấu giá','Chia sẻ','Giá tối đa của bạn (đồng)'],
  ['?lang=en&hien-thi=danh-sach','Place bid','Share','Your maximum bid (VND)']
 ]){
  const {page,calls}=await shop(t,{lots:[item],path:'/dau-gia'+suffix,width:320});
  const card=page.locator('.sl-lot');
  await card.locator('.sl-price').getByRole('button',{name:share,exact:true}).waitFor();
  assert.equal(await card.locator('.sl-bids').innerText(),suffix?'3 bids':'3 lượt đặt');
  assert.doesNotMatch(await card.innerText(),/\d+ (người|bidders?)/);
  assert.doesNotMatch(await card.innerText(),/Đặt từ|Minimum bid|25\.000|Xem nhanh|Quick view|Thẻ lẻ|Singles/);
  await card.getByRole('button',{name:bid,exact:true}).click();
  assert.equal(await page.locator('#sl-modal').getByLabel(label,{exact:true}).inputValue(),'25.000');
  assert.match(await page.locator('#sl-bound').innerText(),/25\.000₫.*5\.000₫/);
  assert.equal(new URL(page.url()).searchParams.has('page'),false);
  assert.ok(calls.every(c=>['challenge','view'].includes(c.op)))
 }
});
test('version conflict refreshes minimum and requires a new choice before sending another bid',async t=>{
 const {page,click,calls}=await shop(t,{change:(_,s)=>{Object.assign(s.lots[0],{price:30000,bids:4,next:35000});return {error:'price'}}});
 await click('Đấu giá');await click('Xem lại giá');await click('Xác nhận đặt giá');
 await page.getByText(/Giá vừa thay đổi/).waitFor();
 assert.match(await page.locator('#sl-bound').innerText(),/35.000/);
 assert.equal(calls.filter(r=>r.op==='offer').length,1)
});
test('public cards never show order details even to the winner, who can still pay privately',async t=>{
 const win={...lot,winner:true,status:'won',paymentHours:12,deadline:now+41800,end:now-1400,due:20000};
 const {page,click}=await shop(t,{lots:[win,{...win,id:'paid',status:'paid',fulfillment:'stack'},
  {...win,id:'ship',status:'paid',fulfillment:'ship',collectedAt:now-20},
  {...win,id:'expired',status:'expired',deadline:now-1},{...win,id:'other',winner:false,myMax:93855}]});
 assert.equal(await page.locator('#sl-badge').textContent(),'1');
 assert.equal(await page.locator('#sl-wins a[href="/cart"]').count(),1);
 assert.equal(await page.locator('#sl-alerts a[href="/cart"]').count(),1);
 const checkCards=async()=>{
  assert.equal(await page.locator('.sl-lot').count(),5);
  assert.equal(await page.locator('#sl-lots a[href="/cart"],#sl-lots time').count(),0);
  assert.doesNotMatch(await page.locator('#sl-lots').textContent(),/thanh toán|Keep Stack|bàn giao|giữ món|93\.855/i);
  assert.doesNotMatch(await page.locator('#sl-wins').textContent(),/Keep Stack|bàn giao|hết hạn/i);
  assert.match(await page.locator('[data-lot="paid"]').textContent(),/Đã kết thúc.+Giá chốt 3 lượt đặt20\.000₫/);
  assert.deepEqual(await page.locator('#sl-lots .sl-bids').allInnerTexts(),Array(5).fill('3 lượt đặt'));
  assert.doesNotMatch(await page.locator('#sl-lots').textContent(),/\d+ người/)
 };
 await checkCards();await click('Lưới');await checkCards();await click('Của tôi');await checkCards();
 await page.getByRole('searchbox').fill('Daka');await checkCards();
 await click('Đã thắng');assert.equal(await page.locator('.sl-lot').count(),4);
 assert.equal(await page.locator('#sl-lots a[href="/cart"]').count(),1);
 assert.match(await page.locator('[data-lot="box"] time').textContent(),/^11:36:/);
 assert.match(await page.locator('[data-lot="paid"]').innerText(),/Keep Stack/);
 assert.match(await page.locator('[data-lot="expired"]').innerText(),/hết hạn/);
 assert.match(await page.locator('[data-lot="ship"]').innerText(),/Đã bàn giao vận chuyển/);
 await click('Tất cả');await checkCards();
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
});
test('opening a shared link as its winner never surfaces private order, wallet or other lot details',async t=>{
 const paid={...lot,shareCode:45670102,status:'paid',winner:true,paid:true,checkoutStatus:'paid',fulfillment:'stack',orderId:'SCM999',myMax:83129,end:now-1500,deadline:now+41700};
 const unpaid={...paid,id:'other',title:'Một món riêng khác',shareCode:45670103,status:'won',paid:false,checkoutStatus:'pending'};
 const {page,click,calls}=await shop(t,{path:'/dau-gia?page=45670102',width:320,lots:[paid,unpaid],wallet:{free:55555}});
 assert.equal(await page.locator('.sl-lot').count(),1);
 assert.match(await page.locator('#sl-lots').textContent(),/Đã kết thúc.+Giá chốt20\.000₫/);
 assert.equal(await page.locator('#sl-wins:visible,#sl-legacy:visible,#sl-alerts a,#sl-badge:visible,#sl-lots a[href="/cart"]').count(),0);
 assert.doesNotMatch(await page.locator('#sl-lots').textContent(),/thanh toán|Keep Stack|giữ món|83\.129|SCM999|Một món riêng khác/i);
 assert.match(await page.locator('.sl-stats').textContent(),/3 lượt đặt/);
 assert.doesNotMatch(await page.locator('.sl-lot').textContent(),/\d+ người/);
 await click('3 lượt đặt');
 await page.locator('#sl-modal').waitFor();
 assert.match(await page.locator('#sl-modal').innerText(),/Lịch sử trả giá[\s\S]*20\.000₫/);
 assert.doesNotMatch(await page.locator('#sl-modal').innerText(),/83\.129|SCM999|55\.555|Keep Stack/);
 await click('Đóng');
 await click('Chia sẻ');
 assert.equal(await page.getByLabel('Liên kết phiên đấu giá').inputValue(),'https://scmhobbystore.com/dau-gia?page=45670102');
 assert.doesNotMatch(await page.locator('#sl-modal').textContent(),/thanh toán|Keep Stack|SCM999|83\.129|55\.555|Một món riêng khác/i);
 assert.ok(calls.every(c=>['challenge','view'].includes(c.op)))
});
test('manager cannot bid and can open signed in administration',async t=>{
 const {page}=await shop(t,{manager:true,width:1280});assert.equal(await page.isVisible('#sl-manager'),true);
 assert.equal(await page.getByRole('link',{name:'Quản lý đối tác',exact:true}).getAttribute('href'),'/dau-gia?doi-tac=1');
 await page.locator('.sl-lot').getByRole('button',{name:'Đấu giá',exact:true}).click();
 assert.match(await page.locator('#sl-body').innerText(),/quản trị không thể trả giá/);
 assert.equal(await page.locator('#sl-max').count(),0);
 const desk=await shop(t,{manager:true,path:'/dau-gia?quan-tri=1'});await desk.page.getByText('desk mount ok').waitFor();
 assert.equal(desk.calls.find(r=>r.op==='view').desk,true)
});
test('owner navigation is scoped to the signed-in manager and never replaces auction management',async t=>{
 const {page,session}=await shop(t,{manager:true,path:'/dau-gia?lang=en',width:320});
 await page.getByRole('link',{name:'Manage auctions'}).waitFor();
 const control=page.getByRole('link',{name:'Manage partners'});
 await control.waitFor();
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 session.account=12;await page.locator('#sl-refresh').click();
 await control.waitFor({state:'hidden'});
 for(const logged of [true,false]){
  const other=await shop(t,{logged});
  assert.equal(await other.page.locator('#sl-partners').isVisible(),false)
 }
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

test('prior winners keep their original 24 hour deadline',async t=>{
 const {page,click}=await shop(t,{lots:[{...lot,winner:true,status:'won',deadline:now+85000,end:now-1400,due:20000}]});
 await click('Đã thắng');
 assert.match(await page.locator('.sl-lot').innerText(),/24 giờ từ lúc thắng/);
 assert.match(await page.locator('.sl-lot time').textContent(),/^23:36:/)
});
const unverified={required:true,verified:false,masked:'',mode:'manual',pending:null};
const queued={id:'b'.repeat(32),stage:'queued',masked:'09••• ••678',expires:now+86400};
const sent={...queued,stage:'sent',expires:now+300};
const confirmed={...unverified,verified:true,masked:'09••• ••678'};
const emailOnFile={required:true,present:true,masked:'s•••@e•••.test',source:'sapo'};
const emailMissing={required:true,present:false,masked:'',source:'missing'};
const phonePath='/dau-gia?xac-minh=1';
test('safe multiline description and zero-start help remain legible on phones',async t=>{
 const {page}=await shop(t,{width:320,logged:false,path:'/dau-gia?page=10042',lots:[{...lot,shareCode:10042,opening:0,price:0,next:1000,bids:0,description:'Một hộp FC Barcelona.\r\n\r\n<sample>\nDòng cuối.'}]});
 assert.equal(await page.locator('.sl-description p').count(),2);
 assert.equal(await page.locator('sample').count(),0);
 assert.match(await page.locator('.sl-rules').innerText(),/email và số điện thoại/);
 assert.doesNotMatch(await page.locator('.sl-rules').innerText(),/xác minh số điện thoại/);
 await page.locator('#sl-steps').click();
 await page.locator('#sl-body table').waitFor();
 assert.match(await page.locator('#sl-body').innerText(),/0₫, lượt đầu từ 1.000₫/);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
});
async function gated(page,calls){
 const cta=page.locator('[data-lot="box"] .sl-btn');
 assert.equal(await cta.innerText(),'Đấu giá');
 assert.equal(await page.locator('#sl-max').count(),0);
 assert.equal(await page.getByRole('button',{name:'Xác nhận đặt giá',exact:true}).count(),0);
 assert.equal(calls.filter(r=>r.op==='offer').length,0)
}
test('email form uses a fresh signed session and never submits an offer or repeats phone verification',async t=>{
 const win={...lot,id:'older',winner:true,status:'won',deadline:now+85000,end:now-1400,due:20000};
 const {page,click,calls}=await shop(t,{email:emailMissing,width:320,lots:[lot,win],change:(r,s)=>{
  assert.equal(r.op,'emailSave');
  s.email={...emailOnFile,source:'auction'};return {verified:true,now,email:s.email}
 }});
 assert.equal(await page.locator('#sl-wins a[href="/cart"]').count(),1);
 await gated(page,calls);
 await click('Đấu giá');
 await page.locator('#sl-email').waitFor();await gated(page,calls);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 for(const invalid of ['','sample','abc@example','@example.test']){
  await page.fill('#sl-email',invalid);await click('Lưu email');
  assert.match(await page.locator('#sl-error').innerText(),/email hợp lệ/)
 }
 assert.equal(calls.filter(r=>r.op==='emailSave').length,0);
 await page.fill('#sl-email',' bidder@example.test ');await click('Lưu email');
 await click('Quay lại đấu giá');
 assert.equal(calls.find(r=>r.op==='emailSave').email,'bidder@example.test');
 assert.deepEqual(calls.map(r=>r.op),['challenge','view','challenge','emailSave']);
 assert.ok(!page.url().includes('bidder'));
 assert.doesNotMatch(await page.locator('body').innerText(),/bidder@example/);
 await click('Đấu giá');await page.locator('#sl-max').waitFor()
});
test('when both contacts are missing, save the email then verify the phone without automatic submission',async t=>{
 const {page,click,calls}=await shop(t,{email:emailMissing,phone:unverified,path:phonePath,change:(r,s)=>{
  s.email={...emailOnFile,source:'auction'};return {verified:true,now,email:s.email}
 }});
 await page.fill('#sl-email','bidder@example.test');await click('Lưu và tiếp tục');
 await page.locator('#sl-number').waitFor();
 await gated(page,calls);
 assert.deepEqual(calls.map(r=>r.op),['challenge','view','challenge','emailSave'])
});
test('contact-only mode saves missing contacts in sequence with no OTP, fake verified label or automatic offer',async t=>{
 const {page,click,calls}=await shop(t,{width:320,email:emailMissing,phone:{...unverified,mode:'contact',present:false},change:(req,s)=>{
  if(req.op==='emailSave'){s.email=emailOnFile;return {verified:true,now,email:s.email}}
  if(req.op==='phoneSave'){s.phone={...s.phone,present:true,masked:'09••• ••678'};return {verified:true,now,phone:s.phone}}
  return {error:'invalid'}
 }});
 await click('Đấu giá');
 await page.fill('#sl-email','contact@example.test');await click('Lưu và tiếp tục');
 await page.fill('#sl-number','0123');await click('Lưu số điện thoại');
 assert.match(await page.locator('#sl-error').innerText(),/di động Việt Nam/);
 await page.fill('#sl-number','+84 912 345 678');await click('Lưu số điện thoại');
 await click('Quay lại đấu giá');
 assert.doesNotMatch(await page.locator('body').innerText(),/xác minh|OTP|912345678/i);
 assert.ok(await page.locator('#sl-phone').isHidden());
 assert.doesNotMatch(await page.locator('#sl-phone').textContent(),/•••/);
 await click('Đấu giá');await page.locator('#sl-max').waitFor();
 assert.equal(calls.find(r=>r.op==='phoneSave').phone,'+84912345678');
 assert.deepEqual(calls.filter(r=>!['challenge','view'].includes(r.op)).map(r=>r.op),['emailSave','phoneSave']);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
});
test('a Sapo number in contact-only mode enables bidding without an OTP',async t=>{
 const {page,click,calls}=await shop(t,{phone:{...unverified,mode:'contact',source:'sapo',present:true,masked:'09••• ••678'}});
 assert.doesNotMatch(await page.locator('#sl-phone').innerText(),/xác minh|OTP/i);
 await click('Đấu giá');await page.locator('#sl-max').waitFor();
 assert.deepEqual(calls.map(r=>r.op),['challenge','view'])
});
test('an active code can still be confirmed before adding a missing email',async t=>{
 const {page,click,calls}=await shop(t,{email:emailMissing,phone:{...unverified,pending:sent},path:phonePath,change:(r,s)=>{
  s.phone=confirmed;return {verified:true,now,phone:confirmed}
 }});
 await page.fill('#sl-code','001234');await click('Xác nhận mã');
 await page.locator('#sl-email').waitFor();
 await gated(page,calls);
 assert.equal(calls.filter(r=>r.op==='offer').length,0)
});
test('account change during email edit clears the form and discards the new address',async t=>{
 const {page,click,calls,session}=await shop(t,{email:emailMissing,path:phonePath});
 await page.fill('#sl-email','bidder@example.test');session.account=12;await click('Lưu email');
 await page.getByText(/Phiên đăng nhập đã hết/).first().waitFor();
 assert.equal(await page.locator('#sl-email').count(),0);
 assert.equal(calls.filter(r=>r.op==='emailSave').length,0)
});
test('stale email response from offer opens the update form and never retries the bid',async t=>{
 const {page,click,calls}=await shop(t,{change:(r,s)=>{s.email=emailMissing;return {error:'email_required'}}});
 await click('Đấu giá');await click('Xem lại giá');await click('Xác nhận đặt giá');
 await page.locator('#sl-email').waitFor();await click('Đóng');
 await click('Đấu giá');
 await page.locator('#sl-email').waitFor();
 assert.equal(await page.locator('#sl-max').count(),0);
 assert.equal(calls.filter(r=>r.op==='offer').length,1)
});
test('unavailable contact checks keep bidding locked until a successful refresh',async t=>{
 const {page,click,calls,state}=await shop(t,{email:{...emailMissing,source:'unavailable'}});
 await gated(page,calls);
 assert.match(await page.locator('#sl-phone').innerText(),/chưa kiểm tra được email/);
 await click('Đấu giá');
 assert.match(await page.locator('#sl-body').innerText(),/chưa kiểm tra được email/);
 await gated(page,calls);
 state.email=emailOnFile;
 await page.getByRole('dialog').getByRole('button',{name:'Kiểm tra lại'}).click();
 await page.locator('#sl-phone').waitFor({state:'hidden'});
 await click('Đấu giá');await page.locator('#sl-max').waitFor();
 assert.equal(calls.filter(r=>r.op==='offer').length,0)
});
test('customer must verify before offering, older wins stay payable without a phone',async t=>{
 const win={...lot,id:'older',winner:true,status:'won',deadline:now+85000,end:now-1400,due:20000};
 const {page,calls,click}=await shop(t,{lots:[lot,win],phone:unverified});
 await gated(page,calls);
 assert.equal(await page.locator('#sl-wins a[href="/cart"]').count(),1);
 assert.match(await page.locator('#sl-phone').innerText(),/Xác minh số điện thoại/);
 await click('Đấu giá');
 await page.locator('#sl-number').waitFor();await gated(page,calls);
 await page.fill('#sl-number','1234');await click('Gửi yêu cầu xác minh');
 assert.match(await page.locator('#sl-error').innerText(),/di động Việt Nam/);
 assert.deepEqual(calls.map(r=>r.op),['challenge','view'])
});
test('guest verification link keeps return path and manager is not prompted',async t=>{
 const guest=await shop(t,{logged:false,path:phonePath});
 for(const url of await guest.page.locator('a[href*="/account/login"]').evaluateAll(links=>links.map(a=>a.href))){
  assert.equal(new URL(url).searchParams.get('returnUrl'),phonePath)
 }
 assert.ok(await guest.page.isVisible('#sl-phone'));
 const manager=await shop(t,{manager:true,path:phonePath});
 assert.equal(await manager.page.locator('#sl-phone a').getAttribute('href'),'/dau-gia?quan-tri=1&muc=xac-minh');
 assert.equal(await manager.page.isVisible('dialog'),false)
});
test('manual request, automatic queued transition, incorrect code and verified status never auto-bid',async t=>{
 const {state,page,calls,click}=await shop(t,{clock:true,path:phonePath,phone:unverified,change:(r,s)=>{
  if(r.op==='phoneRequest')s.phone={...unverified,pending:queued};
  if(r.op==='phoneConfirm'){
   if(r.code!=='001234')return {error:'phone_code'};
   s.phone=confirmed
  }
  return {verified:true,phone:s.phone,now}
 }});
 await page.locator('#sl-number').waitFor();
 assert.match(await page.locator('#sl-body').innerText(),/nhân viên SCM/);
 assert.match(await page.locator('#sl-body').innerText(),/đồng ý/);
 await page.fill('#sl-number','+84 912 345 678');await click('Gửi yêu cầu xác minh');
 await page.getByRole('button',{name:'Kiểm tra trạng thái'}).waitFor();
 assert.equal(calls.find(r=>r.op==='phoneRequest').phone,'+84912345678');
 assert.doesNotMatch(await page.locator('#sl-body').innerText(),/912345678/);
 assert.equal(await page.locator('#sl-code').count(),0);
 state.phone={...unverified,pending:sent};
 await page.clock.fastForward(6500);await page.locator('#sl-code').waitFor();
 assert.match(await page.locator('#sl-body').innerText(),/5 phút/);
 await page.fill('#sl-code','000');await click('Xác nhận mã');
 assert.equal(calls.filter(r=>r.op==='phoneConfirm').length,0);
 await page.fill('#sl-code','000000');await click('Xác nhận mã');
 await page.getByText(/Mã chưa đúng/).waitFor();
 await page.fill('#sl-code','001234');await click('Xác nhận mã');
 await page.getByText('Xác minh thành công',{exact:true}).waitFor();
 assert.equal(await page.locator('#sl-code').count(),0);
 assert.equal(await page.locator('#sl-number').count(),0);
 await click('Quay lại đấu giá');
 await page.getByRole('button',{name:'Đấu giá',exact:true}).waitFor();
 assert.equal(calls.filter(r=>r.op==='offer').length,0);
 const req=calls.filter(r=>r.op==='phoneConfirm').at(-1);
 assert.equal(req.id,sent.id);assert.equal(req.code,'001234');
 assert.equal(calls.filter(r=>r.op==='challenge').length,4);
 assert.ok(!page.url().includes('001234'));
 assert.ok(await page.locator('#sl-phone').isHidden());
 assert.doesNotMatch(await page.locator('#sl-phone').textContent(),/•••/);
 assert.equal(await page.locator('#sl-phone button').count(),0)
});
test('SMS delivery and number correction preserve a pending request until the server accepts a change',async t=>{
 let delayed=true;
 const {page,click,calls}=await shop(t,{path:phonePath,phone:{...unverified,mode:'sms',pending:queued},change:(r,s)=>{
  if(delayed)return {error:'phone_wait'};
  s.phone={...unverified,mode:'sms',pending:{...sent,id:'c'.repeat(32),masked:'•••789'}};
  return {verified:true,phone:s.phone,now}
 }});
 await click('Sửa số điện thoại');
 assert.doesNotMatch(await page.locator('#sl-body').innerText(),/gọi|nhân viên/i);
 await page.fill('#sl-number','098 1234 789');await click('Gửi yêu cầu xác minh');
 await page.getByText(/Chưa thể gửi mã/).waitFor();
 delayed=false;await click('Gửi yêu cầu xác minh');
 await page.locator('#sl-code').waitFor();
 assert.equal(calls.filter(r=>r.op==='phoneRequest').at(-1).phone,'0981234789');
 assert.match(await page.locator('#sl-body').innerText(),/•••789/);
 assert.doesNotMatch(await page.locator('#sl-body').innerText(),/gọi|nhân viên/i)
});
test('server-side phone gate invalidates stale bidding UI without resubmitting',async t=>{
 const {page,click,calls}=await shop(t,{change:(_,s)=>{s.phone=unverified;return {error:'phone_required'}}});
 await click('Đấu giá');await click('Xem lại giá');await click('Xác nhận đặt giá');
 await page.locator('#sl-number').waitFor();await click('Đóng');
 await page.getByRole('button',{name:'Đấu giá',exact:true}).waitFor();
 assert.equal(calls.filter(r=>r.op==='offer').length,1)
});
test('server timer expiry disables old code and permits an explicit new request',async t=>{
 const {page,click,calls}=await shop(t,{clock:true,path:phonePath,phone:{...unverified,pending:{...sent,expires:now+2}}});
 await page.locator('#sl-code').waitFor();await page.clock.fastForward(3200);
 await page.getByText('Yêu cầu đã hết hạn',{exact:true}).waitFor();
 assert.equal(await page.locator('#sl-code').count(),0);
 await page.locator('dialog').getByRole('button',{name:'Yêu cầu mã mới'}).click();
 await page.locator('#sl-number').waitFor();
 assert.equal(calls.filter(r=>r.op==='phoneConfirm').length,0)
});

for(const [error,message] of [['phone_expired',/Yêu cầu đã hết hạn/],['phone_attempts',/quá nhiều lần/],['phone_in_use',/đã được sử dụng/]]){
 test('blocked codes never grant bidding access after '+error,async t=>{
  const {page,calls,click}=await shop(t,{path:phonePath,phone:{...unverified,pending:sent},change:()=>({error})});
  await page.fill('#sl-code','012345');await click('Xác nhận mã');
  await page.locator('#sl-number').waitFor();
  assert.match(await page.locator('#sl-error').innerText(),message);
  assert.equal(calls.filter(r=>r.op==='offer').length,0);
  await gated(page,calls);
  await click('Đóng');await click('Đấu giá');
  await page.locator('#sl-number').waitFor();await gated(page,calls)
 })
}

test('auction ban updates in place and does not hide existing wins',async t=>{
 const win={...lot,id:'alreadywon',winner:true,due:10000,status:'won',end:now-60,deadline:now+43140};
 const {page,state,click,calls}=await shop(t,{lots:[{...lot},win]});
 await page.getByRole('button',{name:'Đấu giá',exact:true}).waitFor();
 state.auctionBanned=true;
 await page.locator('#sl-refresh').click();
 await page.locator('#sl-phone').getByText(/khóa vĩnh viễn/).waitFor();
 assert.equal(await page.getByRole('button',{name:'Đấu giá',exact:true}).count(),0);
 assert.equal(await page.locator('#sl-wins a[href="/cart"]').count(),1);
 assert.equal(calls.filter(o=>o.op==='offer').length,0)
});
test('persist signed-in positions across reload, filters, being outbid and close, with private active ceiling only',async t=>{
 const leading={...lot,myMax:76543,leading:true,next:76544,shareCode:10006};
 const other={...lot,id:'other',title:'Phiên hai',myMax:18901,leading:false};
 const {page,click,calls}=await shop(t,{width:320,lots:[leading,other,{...lot,id:'new'}]});
 const check=async()=>{
  await page.locator('[data-lot="box"] .sl-flags').getByText('Bạn đang thắng',{exact:true}).waitFor();
  assert.equal(await page.locator('[data-lot="other"] .sl-behind').textContent(),'Bạn đang thua');
  assert.doesNotMatch(await page.locator('#sl-lots').innerText(),/76\.544/);
  assert.equal(await page.locator('[data-lot="box"] .sl-cap strong').textContent(),'76.543₫');
  assert.equal(await page.locator('[data-lot="other"] .sl-cap strong').textContent(),'18.901₫');
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
 };
 await check();
 assert.equal(await page.locator('[data-lot="new"] .sl-flags span').count(),1);
 await page.reload();await check();await click('Lưới');await click('Của tôi');await check();
 leading.leading=false;leading.price=81000;leading.next=86000;
 await page.locator('#sl-refresh').click();
 await page.locator('[data-lot="box"] .sl-behind').waitFor();
 Object.assign(leading,{status:'won',end:now-1});
 Object.assign(other,{status:'paid',end:now-1,winner:true,paid:true,fulfillment:'stack'});
 await page.locator('#sl-refresh').click();await page.getByText('Bạn không thắng',{exact:true}).waitFor();
 assert.equal(await page.locator('[data-lot="other"] .sl-ahead').textContent(),'Bạn đã thắng');
 assert.doesNotMatch(await page.locator('#sl-lots').innerText(),/Keep Stack|Đã thanh toán|76\.54/);
 assert.ok(calls.every(x=>['view','challenge'].includes(x.op)))
});
test('a shared page computes position from the viewing account only',async t=>{
 const data={...lot,leading:true,myMax:78245,shareCode:10006};
 const path='/dau-gia?page=10006';
 const own=await shop(t,{lots:[data],path});
 await own.page.reload();await own.page.locator('.sl-ahead').waitFor();
 assert.equal(await own.page.locator('.sl-ahead').textContent(),'Bạn đang thắng');
 assert.equal(await own.page.locator('.sl-cap strong').textContent(),'78.245₫');
 await own.click('Chia sẻ');
 await own.page.locator('#sl-modal').waitFor();
 assert.doesNotMatch(await own.page.locator('#sl-modal').innerText(),/78245|78\.245/);
 assert.equal(await own.page.getByLabel('Liên kết phiên đấu giá').inputValue(),'https://scmhobbystore.com/dau-gia?page=10006');
 for(const options of [{logged:false},{manager:true},{lots:[{...lot,shareCode:10006,leading:false,myMax:null}]}]){
  const {page}=await shop(t,{lots:[data],path,...options});
  assert.equal(await page.locator('.sl-ahead,.sl-behind,.sl-cap').count(),0);
  assert.doesNotMatch(await page.locator('#sl-lots').innerText(),/78\.245/)
 }
});

test('Vietnamese and English keep the current listing, update visible positions and leave the seller copy intact',async t=>{
 const item={...lot,title:'Đang mở',description:'Giá tham khảo',leading:true,myMax:73000,shareCode:10006,specs:{boxes:1,cards:6,packs:10,referencePrice:1450000}};
 const {page,calls}=await shop(t,{lots:[item],path:'/dau-gia?page=10006',width:320});
 const choose=async lang=>{await page.locator('#sl-lang').selectOption(lang);await page.waitForURL(s=>s.searchParams.get('page')==='10006'&&(s.searchParams.get('lang')||'vi')===lang)};
 await page.getByText('1.450.000₫',{exact:true}).waitFor();
 await choose('en');
 const check=async text=>{await page.locator('.sl-flags').getByText(text,{exact:true}).waitFor();assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))};
 await check('Winning');
 await page.reload();await check('Winning');
 await page.getByText('Reference price',{exact:true}).waitFor();
 assert.equal(await page.locator('.sl-cap').textContent(),'Your max bid73.000₫');
 assert.equal(await page.locator('.sl-details h2').innerText(),'Đang mở');
 assert.equal(await page.locator('.sl-description > p').last().innerText(),'Giá tham khảo');
 item.leading=false;item.price=74000;
 await page.locator('#sl-refresh').click();await check('You’ve been outbid');
 Object.assign(item,{end:now-1,status:'won',winner:false});
 await page.locator('#sl-refresh').click();await check('You didn’t win');
 Object.assign(item,{winner:true,paid:true,status:'paid'});
 await page.locator('#sl-refresh').click();await check('You won');
 await choose('vi');await check('Bạn đã thắng');
 assert.ok(calls.every(x=>['challenge','view'].includes(x.op)));
});
test('partner portal uses a customer proof without granting access to the owner desk',async t=>{
 const {page,calls}=await shop(t,{path:'/dau-gia?doi-tac=1'});
 await page.getByText('partner loaded').waitFor();
 assert.deepEqual(calls.map(x=>x.op),['challenge']);
 const guest=await shop(t,{logged:false,path:'/dau-gia?doi-tac=1'});
 assert.match(await guest.page.getByRole('link',{name:'Đăng nhập SCM'}).getAttribute('href'),/doi-tac%3D1/)
});

test('transient background refresh stays quiet and stale prices never allow bidding',async t=>{
 const leading={...lot,myMax:400000,price:340000,leading:true,next:400001};
 const {page,session,calls}=await shop(t,{lots:[leading],clock:true});
 await page.clock.pauseAt(new Date(await page.evaluate(()=>Date.now()+1200)));
 const update=async()=>{
  const n=calls.length;
  await page.clock.fastForward(4000);
  await page.locator('#sl-refresh:not([aria-busy])').waitFor();
  assert.ok(calls.length>n)
 };
 session.fail=2;
 await update();
 assert.equal(await page.locator('#sl-notice').innerText(),'');
 assert.equal(await page.locator('.sl-cap strong').textContent(),'400.000₫');
 await update();
 await page.getByText('Giá gần nhất',{exact:true}).waitFor();
 assert.equal(await page.locator('.sl-cap,.sl-ahead,.sl-lot .sl-btn').count(),0);
 assert.doesNotMatch(await page.locator('#scm-live').innerText(),/kết nối|503|offline|Sapo|•••/i);
 leading.leading=false;leading.price=410000;leading.next=420000;
 await update();
 await page.getByText('Bạn đang thua',{exact:true}).waitFor();
 assert.equal(await page.locator('.sl-cap strong').textContent(),'400.000₫');
 assert.ok(calls.every(c=>['view','challenge'].includes(c.op)))
});
test('an unconfirmed bid is never hidden or automatically resubmitted',async t=>{
 const {page,click,calls}=await shop(t,{change:()=>({error:'service'})});
 await click('Đấu giá');await click('Xem lại giá');await click('Xác nhận đặt giá');
 await page.getByText(/Chưa xác nhận được thao tác/).waitFor();
 assert.equal(calls.filter(c=>c.op==='offer').length,1)
});

test('only the correct partner sees the singles warehouse shortcut and their own listing',async t=>{
 const mine={...lot,category:'single',partnerSingle:true,ownListing:true,title:'Thẻ Pedri',shareCode:10024};
 const {page,state,calls}=await shop(t,{lots:[mine],path:'/dau-gia?page=10024',width:320});
 Object.assign(state,{partner:true,partnerKind:'single'});
 await page.locator('#sl-refresh').click();
 await page.getByText('Kho thẻ lẻ',{exact:true}).waitFor();
 assert.equal(await page.locator('#sl-manager').getAttribute('href'),'/dau-gia?doi-tac=1');
 assert.equal(await page.locator('#sl-partners').isVisible(),false);
 assert.match(await page.locator('#sl-lots').innerText(),/Phiên của bạn · Thẻ lẻ/);
 assert.equal(await page.getByRole('button',{name:'Đấu giá',exact:true}).count(),0);
 await page.locator('#sl-lang').selectOption('en');
 await page.getByText('Your listing · Singles',{exact:true}).waitFor();
 await page.getByText('Singles inventory',{exact:true}).waitFor();
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert.ok(calls.every(c=>['challenge','view'].includes(c.op)));
 const customer=await shop(t,{lots:[{...mine,ownListing:false}],path:'/dau-gia?page=10024'});
 await customer.page.getByRole('button',{name:'Đấu giá',exact:true}).waitFor();
 assert.equal(await customer.page.locator('#sl-manager').isVisible(),false);
 assert.doesNotMatch(await customer.page.locator('#sl-lots').innerText(),/Phiên của bạn|Kho Supplies|nhiều kho|giao riêng/)
});
test('buyer does not see seller hints or ratings and guests retain their return URL',async t=>{
 const {page}=await shop(t,{logged:false,lots:[{...lot,partnerSingle:true,sellerRating:{score:4.25,count:4}}]});
 assert.doesNotMatch(await page.locator('#sl-lots').innerText(),/4\.25|đánh giá người bán|kho đối tác|nhiều kho/);
 await page.goto('https://shop.test/dau-gia?doi-tac=1&uy-tin=old-link');
 await page.getByText('SCM hỗ trợ mọi đơn hàng trên website.').waitFor();
 assert.doesNotMatch(await page.locator('#scm-live').innerText(),/đánh giá người bán|đối tác|kho/i);
 await page.goto('https://shop.test/dau-gia?doi-tac=1&kho=1');
 const dest=await page.getByRole('link',{name:'Đăng nhập SCM',exact:true}).getAttribute('href');
 assert.equal(new URL(dest,'https://shop.test').searchParams.get('returnUrl'),'/dau-gia?kho=1')
 await page.goto('https://shop.test/dau-gia?kho=1');
 await page.getByText('Đăng nhập để xem Keep Stack của bạn.').waitFor();
 assert.doesNotMatch(await page.locator('#scm-live').innerText(),/đối tác/i)
});

test('graded boxes show their actual card count without inferring packs',async t=>{
 const item={...lot,title:'SCM SLABAY',shareCode:10007,specs:{boxes:1,graded:3,referencePrice:320000}};
 for(const lang of ['vi','en']){
  const {page}=await shop(t,{lots:[item],logged:false,path:'/dau-gia?page=10007&lang='+lang,width:320});
  await page.locator('.sl-facts').getByText(lang==='vi'?'Đã chấm điểm':'Graded',{exact:true}).waitFor();
  assert.match(await page.locator('.sl-facts').innerText(),/3 (thẻ|cards)/);
  assert.doesNotMatch(await page.locator('.sl-facts').innerText(),/pack/i);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 }
});

test('the bid call to action stays visible to visitors and owner previews on both browse layouts',async t=>{
 for(const [path,label] of [['/dau-gia','Đấu giá'],['/dau-gia?lang=en&hien-thi=danh-sach','Place bid']]){
  const guest=await shop(t,{logged:false,path});
  assert.match(await guest.page.locator('.sl-lot').getByRole('link',{name:label,exact:true}).getAttribute('href'),/^\/account\/login/);
  const owner=await shop(t,{manager:true,path});
  await owner.page.locator('.sl-lot').getByRole('button',{name:label,exact:true}).click();
  assert.equal(await owner.page.locator('#sl-max').count(),0);
  assert.ok(owner.calls.every(d=>['view','challenge'].includes(d.op)));
 }
});

test('guide shows how your maximum can win for less and explains ties on mobile and desktop',async t=>{
 for(const [path,heading,outcome,tie] of [
  ['/dau-gia','Đặt tối đa 100k, thắng với 75k?',/Bạn đặt tối đa 100k.*Người khác.*30k.*50k.*70k.*75k.*5k.*Nếu không ai bid thêm, bạn thắng với giá 75k/s,/họ cũng đặt 100k, bạn thắng ở mức 100k vì đặt trước/],
  ['/dau-gia?lang=en','Bid up to 100k and win for 75k?',/You set a maximum of 100k.*Someone else.*30k.*50k.*70k.*75k.*5k.*If no one bids again, you win for 75k/s,/match your 100k, you win at 100k because you bid first/]
 ]){
  const {page,calls}=await shop(t,{logged:false,path,width:320});
  const example=page.locator('.sl-rules li:nth-child(2) .sl-example');
  await example.getByText(heading,{exact:true}).waitFor();
  const text=await example.innerText();
  assert.match(text,outcome);
  assert.match(text,tie);
  for(const width of [320,390,1366]){
   await page.setViewportSize({width,height:800});
   assert.ok(await example.evaluate(e=>e.offsetHeight>0&&e.scrollWidth<=e.clientWidth&&e.getBoundingClientRect().right<=innerWidth+1));
  }
  assert.ok(await page.locator('#sl-steps').isVisible());
  assert.ok(calls.every(c=>c.op==='view'));
 }
});

test('the guide and confirmation explain automatic private cart, deadline and free combined storage',async t=>{
 for(const [path,bid,review,title,auto,locked,fee,stack] of [
  ['/dau-gia','Đấu giá','Xem lại giá','Thanh toán trong 12 giờ từ lúc chốt',/SCM tự thêm món bạn thắng vào Giỏ thắng đấu giá/,/không thể xóa/,/phí ship cho từng thẻ/,/một mã QR.*SCM sẽ gửi khi đủ hàng/s],
  ['/dau-gia?lang=en','Place bid','Review bid','Pay within 12 hours of closing',/automatically adds your win to your Auction cart/,/can’t (remove|be removed)/,/individual shipping fees/,/one QR payment.*once all items are ready/s]
 ]){
  const {page,click,calls}=await shop(t,{path,width:320});
  const help=page.locator('.sl-rules');
  await help.getByText(title,{exact:true}).waitFor();
  assert.equal(await help.getByRole('link').getAttribute('href'),'/cart#scm-wins');
  const guide=await help.innerText();
  for(const pattern of [auto,locked,stack,/Keep Stack/])assert.match(guide,pattern);
  assert.match(await help.locator('.sl-state').innerText(),fee);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await click(bid);await click(review);
  const consent=await page.locator('#sl-body').innerText();
  assert.match(consent,locked);assert.match(consent,/12 (hours|giờ)/);assert.match(consent,/Keep Stack/);
  assert.deepEqual(calls.map(c=>c.op),['challenge','view'])
 }
});

const submitted=calls=>calls.filter(r=>['offer','offerBatch'].includes(r.op));
const pickLot=(page,id)=>page.locator('[data-lot="'+id+'"] input.sl-batch-pick');
const filterTab=(page,id)=>page.locator('#sl-filters [data-filter="'+id+'"]');
const visibleLots=page=>page.locator('.sl-lot').evaluateAll(els=>els.map(el=>el.dataset.lot).sort());
const mobileFits=page=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&
 [...document.querySelectorAll('dialog[open]')].every(el=>el.scrollWidth<=el.clientWidth+1));
async function batchReview(page,amount){
 const input=page.locator('#sl-batch-max');
 await input.fill(amount);await input.press('Enter');
}
test('winning and outbid tabs follow open bids across refresh, search, layout and closing',async t=>{
 const winning={...lot,leading:true,myMax:92000,next:92001};
 const outbid={...lot,id:'pack',title:'Merlin Pack',leading:false,myMax:19100};
 const {page,calls,click}=await shop(t,{width:360,lots:[
  winning,outbid,{...lot,id:'none',leading:false,myMax:null},
  {...winning,id:'closed',winner:true,status:'paid',paid:true,end:now-90},
  {...outbid,id:'past',status:'won',winner:false,end:now-90},
  {...winning,id:'timeout',end:now-2},{...outbid,id:'delay',paused:true},
  {...winning,id:'soon',status:'upcoming',start:now+60},{...outbid,id:'sample',practice:true}
 ]});
 const ahead=filterTab(page,'winning'),behind=filterTab(page,'outbid');
 assert.match(await ahead.innerText(),/Đang thắng/);assert.match(await behind.innerText(),/Đang thua/);
 assert.equal(await ahead.getAttribute('data-n'),'1');assert.equal(await behind.getAttribute('data-n'),'1');
 await ahead.click();assert.deepEqual(await visibleLots(page),['box']);
 await click('Danh sách');assert.equal(await ahead.getAttribute('aria-pressed'),'true');
 await behind.click();assert.deepEqual(await visibleLots(page),['pack']);
 Object.assign(winning,{leading:false,price:96000,next:101000,bids:4});
 await page.locator('#sl-refresh').click();
 await page.locator('[data-lot="box"] .sl-behind').waitFor();
 assert.deepEqual(await visibleLots(page),['box','pack']);
 assert.equal(await ahead.getAttribute('data-n'),'0');assert.equal(await behind.getAttribute('data-n'),'2');
 const query=page.getByRole('searchbox');
 await query.fill('Merlin');assert.deepEqual(await visibleLots(page),['pack']);
 await query.clear();await ahead.click();assert.deepEqual(await visibleLots(page),[]);
 await behind.click();Object.assign(outbid,{end:now-1,status:'won'});
 await page.locator('#sl-refresh').click();
 await page.locator('[data-lot="pack"]').waitFor({state:'detached'});
 assert.deepEqual(await visibleLots(page),['box']);
 assert.ok(await mobileFits(page));assert.equal(submitted(calls).length,0)
});

test('batch selection survives filters and refresh, then a single confirmation returns per-lot positions and rejections',async t=>{
 const first={...lot,shareCode:10021},second={...lot,id:'pack',shareCode:10022,title:'Merlin Pack',bids:6,leading:false,myMax:17500};
 const third={...lot,id:'card',shareCode:10023,title:'Topps <sample> Single',bids:1};
 const {page,calls,click}=await shop(t,{width:360,lots:[first,second,third,{...lot,id:'untouched'}],change:(req,s)=>{
  Object.assign(first,{bids:5,leading:true,myMax:req.price,price:32000,next:req.price+1});
  Object.assign(second,{bids:7,leading:false,myMax:req.price,price:65000,next:70000});
  Object.assign(third,{bids:2,price:71000,next:76000});
  return {...s,offerResults:req.items.map(({lot:id})=>id==='card'?{lot:id,accepted:false,error:'price'}:{lot:id,accepted:true})}
 }});
 await page.locator('#sl-batch-toggle').click();
 await pickLot(page,'box').check();
 await filterTab(page,'outbid').click();await pickLot(page,'pack').check();
 await click('Tất cả');await click('Danh sách');await pickLot(page,'card').check();
 Object.assign(first,{bids:4,price:26000,next:31000});
 await page.locator('#sl-refresh').click();
 await page.locator('[data-lot="box"] .sl-price').getByText('26.000₫').waitFor();
 assert.deepEqual(await page.locator('input.sl-batch-pick:checked').evaluateAll(els=>els.map(el=>el.closest('[data-lot]').dataset.lot).sort()),['box','card','pack']);
 assert.equal(new URL(page.url()).searchParams.has('page'),false);
 assert.ok(await mobileFits(page));
 await page.locator('#sl-batch-open').click();
 for(const invalid of ['0','1e7','60.00','10000000001']){
  await batchReview(page,invalid);
  assert.equal(await page.locator('#sl-batch-confirm:enabled').count(),0)
 }
 await batchReview(page,'60.000');
 const confirm=page.locator('#sl-batch-confirm');await confirm.waitFor();
 const review=await page.locator('#sl-body').innerText();
 for(const item of [first,second,third])assert.ok(review.includes(item.title));
 assert.match(review,/180\.000/);assert.match(review,/60\.000/);assert.match(review,/12 giờ/);
 assert.ok(await mobileFits(page));assert.equal(submitted(calls).length,0);
 // Two clicks in the same task must never issue two requests.
 await confirm.evaluate(el=>{el.click();el.click()});
 const table=page.locator('#sl-batch-results');await table.waitFor();
 assert.equal(submitted(calls).length,1);
 const [req]=submitted(calls);
 assert.equal(req.op,'offerBatch');assert.equal(req.lang,'vi');assert.equal(req.price,60000);assert.equal(req.terms,'responsibility-v1');
 assert.match(req.key,/^[0-9a-f-]{36}$/);assert.equal(req.proof.responses.length,2);
 assert.deepEqual(req.items.slice().sort((a,b)=>a.lot.localeCompare(b.lot)),[{lot:'box',version:4},{lot:'card',version:1},{lot:'pack',version:6}]);
 const result=id=>table.locator('tr[data-result-lot="'+id+'"]');
 assert.equal(await table.locator('tr[data-result-lot]').count(),3);
 assert.match(await result('box').innerText(),/Đang thắng/);assert.match(await result('pack').innerText(),/Đang thua/);
 assert.match(await result('card').innerText(),/giá|bỏ qua|chưa đặt/i);
 assert.doesNotMatch(await result('card').innerText(),/Đang thắng|Đang thua/);
 assert.equal(await table.locator('sample').count(),0);
 assert.ok(await mobileFits(page));
 await page.locator('[data-sl="close"]').click();
 await filterTab(page,'winning').click();assert.deepEqual(await visibleLots(page),['box']);
 await filterTab(page,'outbid').click();assert.deepEqual(await visibleLots(page),['pack']);
 assert.equal(submitted(calls).length,1)
});

test('batch bids never include own listings, closed, read-only, preview, practice or paused items',async t=>{
 const {page,calls}=await shop(t,{lots:[
  {...lot}, {...lot,id:'own',ownListing:true,partnerSingle:true}, {...lot,id:'paused',paused:true},
  {...lot,id:'soon',start:now+20,status:'upcoming'}, {...lot,id:'closed',status:'won',end:now-1},
  {...lot,id:'practice',practice:true}, {...lot,id:'preview',sale:false}, {...lot,id:'readonly',readOnly:true}
 ]});
 await page.locator('#sl-batch-toggle').click();
 await pickLot(page,'box').waitFor();
 assert.equal(await page.locator('input.sl-batch-pick:enabled').count(),1);
 await pickLot(page,'box').check();await page.locator('#sl-batch-open').click();
 await batchReview(page,'40100');await page.locator('#sl-batch-confirm').waitFor();
 await page.locator('[data-sl="close"]').click();await page.locator('#sl-refresh').click();
 assert.equal(submitted(calls).length,0)
});

test('English batch review and results on mobile keep seller titles, distinct positions and the total maximum',async t=>{
 const a={...lot,leading:true,myMax:42000,next:42001,title:'Đang mở'},b={...lot,id:'two',title:'Merlin',leading:false,myMax:15000};
 const {page,calls}=await shop(t,{lots:[a,b],width:360,path:'/dau-gia?lang=en&hien-thi=danh-sach',change:(req,s)=>{
  Object.assign(a,{myMax:req.price,next:req.price+1});
  Object.assign(b,{myMax:req.price,price:105000,next:110000,bids:4});
  return {...s,offerResults:req.items.map(row=>({lot:row.lot,accepted:true}))}
 }});
 await filterTab(page,'winning').filter({hasText:/winning/i}).waitFor();
 assert.match(await filterTab(page,'outbid').innerText(),/outbid/i);
 await page.locator('#sl-batch-toggle').click();
 for(const id of ['box','two'])await pickLot(page,id).check();
 await page.locator('#sl-batch-open').click();await batchReview(page,'100000');
 await page.locator('#sl-batch-confirm').waitFor();
 assert.match(await page.locator('#sl-body').innerText(),/200\.000/);
 assert.match(await page.locator('#sl-body').innerText(),/12 hours/);
 assert.ok(await mobileFits(page));
 await page.locator('#sl-batch-confirm').click();
 const results=page.locator('#sl-batch-results');
 await results.waitFor();
 assert.equal(submitted(calls)[0].lang,'en');
 assert.match(await results.locator('tr[data-result-lot="box"]').innerText(),/winning/i);
 assert.match(await results.locator('tr[data-result-lot="box"]').innerText(),/Đang mở/);
 assert.match(await results.locator('tr[data-result-lot="two"]').innerText(),/outbid/i);
 assert.doesNotMatch(await results.innerText(),/Đang thắng|Đang thua/);
 Object.assign(a,{leading:false,price:110000,next:115000,bids:4});
 await page.getByRole('button',{name:'Refresh results',exact:true}).click();
 await results.locator('tr[data-result-lot="box"]').filter({hasText:/outbid/i}).waitFor();
 assert.match(await results.locator('tr[data-result-lot="box"]').innerText(),/110\.000/);
 assert.ok(await mobileFits(page));assert.equal(submitted(calls).length,1)
});

test('sign-in and seller permissions apply before revealing any personal filters or enabling bulk orders',async t=>{
 const guest=await shop(t,{logged:false,lots:[{...lot,leading:true,myMax:111111}]});
 for(const tab of ['winning','outbid']){
  await filterTab(guest.page,tab).click();
  await guest.page.locator('#sl-lots a[href*="/account/login"]').waitFor();
  assert.deepEqual(await visibleLots(guest.page),[]);
  assert.equal(await guest.page.locator('input.sl-batch-pick:enabled').count(),0)
 }
 assert.equal(submitted(guest.calls).length,0);
 const manager=await shop(t,{manager:true});
 if(await manager.page.locator('#sl-batch-toggle').isVisible())await manager.page.locator('#sl-batch-toggle').click();
 assert.equal(await manager.page.locator('input.sl-batch-pick:enabled,#sl-batch-max,#sl-batch-confirm').count(),0);
 assert.equal(submitted(manager.calls).length,0)
});

test('bulk selection and any ready-to-send instructions are cleared after session changes',async t=>{
 const {page,calls,session}=await shop(t,{lots:[{...lot},{...lot,id:'two'}]});
 await page.locator('#sl-batch-toggle').click();await pickLot(page,'box').check();
 session.account=42;
 await page.locator('#sl-refresh').click();
 await page.getByText(/Phiên đăng nhập đã hết/).first().waitFor();
 assert.equal(await page.locator('input.sl-batch-pick:checked,#sl-batch-open:enabled:visible,#sl-batch-max,#sl-batch-confirm').count(),0);
 assert.equal(await page.locator('#sl-filters [data-n]').count(),0);
 assert.equal(submitted(calls).length,0)
});

test('a batch caps at twenty unique auctions and can be abandoned without committing a bid',async t=>{
 const lots=Array.from({length:21},(_,n)=>({...lot,id:'item'+n,title:'SCM '+n}));
 const {page,calls}=await shop(t,{width:1280,lots});
 await page.locator('#sl-batch-toggle').click();
 await pickLot(page,'item0').waitFor();
 for(const item of lots)await pickLot(page,item.id).evaluate(el=>el.click());
 assert.equal(await page.locator('input.sl-batch-pick:checked').count(),20);
 await page.locator('#sl-batch-open').click();await batchReview(page,'100000');
 await page.locator('#sl-batch-confirm').waitFor();
 assert.match(await page.locator('#sl-body').innerText(),/2\.000\.000/);
 await page.locator('dialog').press('Escape');await page.locator('#sl-modal').waitFor({state:'hidden'});
 assert.equal(submitted(calls).length,0)
});

test('a shared maximum never lowers a previous limit or submits a below-minimum bid',async t=>{
 const a={...lot,title:'Topps'},old={...lot,id:'old',title:'Merlin',leading:true,myMax:100000,next:100001};
 const high={...lot,id:'high',title:'DAKA',price:72000,next:77000};
 const {page,calls}=await shop(t,{lots:[a,old,high],width:320,change:(req,s)=>{
  Object.assign(a,{leading:true,myMax:req.price,price:25000,next:req.price+1,bids:4});
  return {...s,offerResults:[{lot:a.id,accepted:true}]}
 }});
 await page.locator('#sl-batch-toggle').click();
 for(const item of [a,old,high])await pickLot(page,item.id).check();
 await page.locator('#sl-batch-open').click();await batchReview(page,'55000');
 const review=page.locator('#sl-body');
 assert.match(await review.innerText(),/Giữ mức tối đa cũ/);
 assert.match(await review.innerText(),/77\.000/);
 assert.doesNotMatch(await review.innerText(),/165\.000/);
 assert.ok(await mobileFits(page));
 await page.locator('#sl-batch-confirm').click();
 await page.locator('#sl-batch-results').waitFor();
 assert.equal(submitted(calls).length,1);
 assert.deepEqual(submitted(calls)[0].items,[{lot:'box',version:3}]);
 assert.equal(await page.locator('#sl-batch-results tr[data-result-lot]').count(),3);
 assert.ok(await mobileFits(page))
});

test('a rejected batch with an unchanged feed exits selection and offers only read-only refresh',async t=>{
 const {page,calls}=await shop(t,{change:(req,s)=>({...s,offerResults:[{lot:'box',accepted:false,error:'review'}]})});
 await page.locator('#sl-batch-toggle').click();await pickLot(page,'box').check();
 await page.locator('#sl-batch-open').click();await batchReview(page,'48000');
 await page.locator('#sl-batch-confirm').click();
 const row=page.locator('#sl-batch-results tr[data-result-lot="box"]');
 await row.waitFor();assert.match(await row.innerText(),/Bỏ qua/);
 await page.locator('[data-sl="close"]').click();
 assert.equal(await page.locator('input.sl-batch-pick:visible,#sl-batch-open:visible').count(),0);
 assert.equal(submitted(calls).length,1)
});

test('uncertain bulk outcome never retries or infers a successful position from old data',async t=>{
 const {page,calls}=await shop(t,{lots:[{...lot,leading:true,myMax:38000,next:38001}],change:()=>({error:'service'})});
 await page.locator('#sl-batch-toggle').click();await pickLot(page,'box').check();
 await page.locator('#sl-batch-open').click();await batchReview(page,'49000');
 await page.locator('#sl-batch-confirm').click();
 await page.locator('#sl-dialog-title').filter({hasText:/Chưa xác nhận/}).waitFor();
 assert.equal(await page.locator('#sl-batch-results,#sl-batch-confirm').count(),0);
 await page.locator('#sl-body').getByRole('button',{name:/Của tôi/}).click();
 await page.locator('#sl-refresh').click();await page.locator('#sl-refresh:not([aria-busy])').waitFor();
 assert.equal(submitted(calls).length,1);
 assert.equal(await filterTab(page,'mine').getAttribute('aria-pressed'),'true');
 assert.equal(await page.locator('.sl-cap strong').textContent(),'38.000₫')
});

async function startRebidTest(t,{ids=['box'],lots=ids.map(id=>({...lot,id,title:id})),width=360,path,change}={}){
 const app=await shop(t,{lots,width,path,change:change||((req,s)=>{
  const offerResults=req.items.map(({lot:id})=>{
   const i=s.lots.find(row=>row.id===id);
   Object.assign(i,{leading:false,myMax:req.price,price:req.price+5000,next:req.price+10000,bids:i.bids+1});
   return {lot:id,accepted:true}
  });
  return {...s,offerResults}
 })});
 const {page}=app;
 await page.locator('#sl-batch-toggle').click();
 for(const id of ids)await pickLot(page,id).evaluate(el=>el.click());
 await page.locator('#sl-batch-open').click();await batchReview(page,'50000');
 await page.locator('#sl-batch-confirm').click();
 await page.locator('#sl-batch-results').waitFor();
 return {...app,rebid:page.locator('#sl-batch-rebid')}
}

test('rebid chooses only eligible outbid lots in this result, uses fresh prices and commits once after review',async t=>{
 const ids=['lead','fallen','lost','prior','skipped','unknown','closed','paused','owner','changed','review','empty'];
 const lots=[...ids,'elsewhere'].map(id=>({...lot,id,title:'Item '+id}));
 const byId=Object.fromEntries(lots.map(i=>[i.id,i]));
 for(const id of ['elsewhere','prior','skipped','unknown','review'])Object.assign(byId[id],{myMax:15000,leading:false});
 byId.skipped.next=85000;byId.skipped.price=80000;
 let round=0;
 const {page,calls,rebid}=await startRebidTest(t,{ids,lots,width:320,change:(req,s)=>{
  round++;
  const offerResults=[];
  for(const {lot:id} of req.items){
   const i=byId[id];
   if(id==='unknown')continue;
   if(round===1&&['prior','review','empty'].includes(id)){
    offerResults.push({lot:id,accepted:false,error:id==='review'?'review':'price'});
    continue
   }
   const leading=['lead','fallen'].includes(id)||round>1;
   Object.assign(i,{bids:i.bids+1,leading,myMax:req.price,price:leading?25000:55000,next:leading?req.price+1:60000});
   offerResults.push({lot:id,accepted:true})
  }
  return {...s,offerResults}
 }});
 await rebid.waitFor();assert.ok(await mobileFits(page));
 Object.assign(byId.lost,{bids:8,price:65000,next:70000});
 Object.assign(byId.fallen,{bids:6,leading:false,price:80000,next:85000});
 Object.assign(byId.closed,{status:'won',end:now-1});
 Object.assign(byId.owner,{ownListing:true});
 Object.assign(byId.paused,{paused:true});
 Object.assign(byId.changed,{leading:true,myMax:100000,next:100001});
 Object.assign(byId.prior,{bids:7,price:87000,next:92000});
 const before=calls.length;
 await rebid.evaluate(el=>{el.click();el.click()});
 const input=page.locator('#sl-batch-max');await input.waitFor();
 assert.equal(calls.slice(before).filter(c=>c.op==='view').length,1);
 assert.equal(submitted(calls).length,1);
 assert.equal(await input.inputValue(),'');
 assert.equal(await page.locator('input.sl-batch-pick:visible,#sl-batch-open:visible').count(),0);
 const names=await page.locator('#sl-body tbody tr th').allTextContents();
 assert.deepEqual(names.sort(),['Item fallen','Item lost','Item prior','Item skipped']);
 assert.match(await page.locator('#sl-body').innerText(),/92\.000/);
 assert.ok(await mobileFits(page));
 await batchReview(page,'100.000');await page.locator('#sl-batch-confirm').waitFor();
 assert.match(await page.locator('#sl-body').innerText(),/400\.000/);
 assert.equal(submitted(calls).length,1);assert.ok(await mobileFits(page));
 await page.locator('#sl-batch-confirm').evaluate(el=>{el.click();el.click()});
 await page.locator('#sl-batch-results').waitFor();
 const bids=submitted(calls);assert.equal(bids.length,2);
 const req=bids[1];assert.equal(req.op,'offerBatch');assert.notEqual(req.key,bids[0].key);
 assert.equal(req.price,100000);assert.equal(req.terms,'responsibility-v1');
 assert.deepEqual(req.items.slice().sort((a,b)=>a.lot.localeCompare(b.lot)),[
  {lot:'fallen',version:6},{lot:'lost',version:8},{lot:'prior',version:7},{lot:'skipped',version:3}]);
 assert.equal(await page.locator('#sl-batch-results tr[data-result-lot]').count(),4);
 assert.equal(await page.locator('#sl-batch-rebid:enabled:visible').count(),0)
});

test('rebid is unavailable after the last outbid lot has closed and refresh never repeats an offer',async t=>{
 const {page,state,calls,rebid}=await startRebidTest(t);
 Object.assign(state.lots[0],{status:'won',end:now-10});
 await rebid.click();
 await page.locator('#sl-batch-rebid:enabled:visible').waitFor({state:'hidden'});
 await page.locator('#sl-batch-results').getByText('Không thắng',{exact:true}).waitFor();
 assert.equal(await page.locator('#sl-batch-max,#sl-batch-confirm').count(),0);
 assert.equal(submitted(calls).length,1)
});

test('English rebid follows refresh on mobile, and cancelling the new price does not place a bid',async t=>{
 const {page,state,calls,rebid,click}=await startRebidTest(t,{ids:['one','two'],width:320,path:'/dau-gia?lang=en'});
 assert.match(await rebid.innerText(),/Bid again on all outbid items/i);
 Object.assign(state.lots[0],{leading:true,myMax:90000,next:90001});
 await click('Refresh results');
 await page.locator('#sl-batch-results tr[data-result-lot="one"]').filter({hasText:/winning/i}).waitFor();
 assert.ok(await mobileFits(page));
 await rebid.click();await page.locator('#sl-batch-max').waitFor();
 assert.deepEqual(await page.locator('#sl-body tbody tr th').allTextContents(),['two']);
 await batchReview(page,'100000');await page.locator('#sl-batch-confirm').waitFor();
 assert.ok(await mobileFits(page));
 await page.locator('dialog').press('Escape');await page.locator('#sl-modal').waitFor({state:'hidden'});
 assert.equal(await page.locator('input.sl-batch-pick:visible,#sl-batch-open:visible').count(),0);
 assert.equal(submitted(calls).length,1)
});

test('rebid discards the previous account results if the session changes while reviewing',async t=>{
 const {page,calls,session,rebid}=await startRebidTest(t);
 session.account=345;
 await rebid.click();await page.getByText(/Phiên đăng nhập đã hết/).first().waitFor();
 assert.equal(await page.locator('#sl-batch-results,#sl-batch-max,#sl-batch-confirm,input.sl-batch-pick:checked').count(),0);
 assert.equal(submitted(calls).length,1)
});

test('rebid never proceeds with stale positions when the fresh check fails',async t=>{
 const {page,calls,session,rebid}=await startRebidTest(t);
 session.fail=1;
 await rebid.click();
 await page.locator('#sl-error:not(:empty)').waitFor();
 assert.equal(await page.locator('#sl-batch-max,#sl-batch-confirm').count(),0);
 assert.equal(submitted(calls).length,1);
 await rebid.click();await page.locator('#sl-batch-max').waitFor();
 assert.equal(submitted(calls).length,1)
});

test('rebid can be repeated with a new maximum and never sends a below-minimum amount',async t=>{
 const {page,calls,rebid}=await startRebidTest(t);
 for(const [round,max] of [[1,80000],[2,110000]]){
  await rebid.click();await page.locator('#sl-batch-max').waitFor();
  assert.equal(await page.locator('#sl-batch-max').inputValue(),'');
  if(round===1){
   await batchReview(page,'50000');
   assert.equal(await page.locator('#sl-batch-confirm:enabled').count(),0);
   assert.equal(submitted(calls).length,1);
   const edit=page.getByRole('button',{name:'Sửa giá và danh sách',exact:true});
   if(await edit.isVisible())await edit.click()
  }
  await batchReview(page,String(max));await page.locator('#sl-batch-confirm').waitFor();
  assert.equal(submitted(calls).length,round);
  await page.locator('#sl-batch-confirm').click();await page.locator('#sl-batch-results').waitFor();
  const bids=submitted(calls);assert.equal(bids.length,round+1);
  assert.equal(bids.at(-1).price,max);
  assert.deepEqual(bids.at(-1).items,[{lot:'box',version:3+round}]);
  assert.equal(new Set(bids.map(r=>r.key)).size,bids.length)
 }
});

test('pending combined orders use the first deadline even on a later win',async t=>{
 const win={...lot,winner:true,status:'won',paymentHours:12,deadline:now+41800,end:now-1400,due:20000,
    checkoutStatus:'pending',checkoutGroupDeadline:now+3700,checkoutGroup:'group',checkoutGroupSize:3};
 const {page,click}=await shop(t,{lots:[win]});
 assert.match(await page.locator('#sl-alerts time').innerText(),/^01:01:/);
 await click('Đã thắng');
 assert.match(await page.locator('.sl-lot time').innerText(),/^01:01:/);
 assert.match(await page.locator('.sl-lot').innerText(),/Hạn đơn gộp/);
 await page.locator('#sl-lang').selectOption('en');
 await page.waitForURL('https://shop.test/dau-gia?lang=en');
 await page.locator('#sl-filters [data-filter=wins]').click();
 await page.locator('.sl-lot').getByText(/Combined payment due by/).waitFor()
});

test('outbid email preferences save only after verified confirmation and never place an offer',async t=>{
 const prefs={available:true,enabled:true};
 let attempts=0;
 const {page,calls,click}=await shop(t,{width:320,outbidMail:prefs,change:(req,s)=>{
  assert.equal(req.op,'outbidMail');
  assert.equal(req.lang,'vi');
  assert.equal(req.proof.responses.length,2);
  assert.deepEqual(Object.keys(req).sort(),['enabled','lang','op','proof']);
  if(!attempts++)return {verified:true,outbidMail:s.outbidMail};
  s.outbidMail={available:true,enabled:req.enabled};
  return {verified:true,outbidMail:s.outbidMail}
 }});
 assert.ok(await mobileFits(page));
 await click('Thông báo');
 await page.getByRole('button',{name:'Tắt thông báo'}).waitFor();
 assert.match(await page.locator('#sl-body').innerText(),/s•••@e•••.test/);
 assert.ok(await mobileFits(page));
 assert.equal(calls.some(c=>c.op==='outbidMail'),false);
 await click('Tắt thông báo');
 await page.locator('#sl-error').filter({hasText:'Chưa xác nhận'}).waitFor();
 assert.doesNotMatch(await page.locator('#sl-body').innerText(),/Đã tắt/);
 await page.getByRole('button',{name:'Tắt thông báo'}).evaluate(b=>{b.click();b.click()});
 await page.getByText('Đã tắt email khi bị vượt giá.').waitFor();
 assert.equal(attempts,2);
 await click('Đóng');await click('Thông báo');await click('Bật thông báo');
 await page.getByText('Đã bật email khi bị vượt giá.').waitFor();
 assert.deepEqual(calls.filter(c=>c.op==='outbidMail').map(c=>c.enabled),[false,false,true]);
 assert.equal(submitted(calls).length,0)
});
test('outbid email settings stay private and paused alerts can still be turned off through the email link',async t=>{
 const paused={available:false,enabled:true};
 for(const options of [{logged:false},{manager:true},{outbidMail:paused},{}]){
  const {page,calls}=await shop(t,options);
  assert.ok(await page.locator('#sl-mail').isHidden());
  assert.equal(calls.some(c=>c.op==='outbidMail'),false)
 }
 const path='/dau-gia?thong-bao=1&lang=en';
 const guest=await shop(t,{path,logged:false});
 const login=guest.page.locator('#sl-body a');
 await login.waitFor();
 const redirect='/account/login?returnUrl='+encodeURIComponent(path);
 assert.equal(await login.getAttribute('href'),redirect);
 assert.equal(await guest.page.locator('[data-scm-account="guest"]').getAttribute('href'),redirect);
 assert.equal(guest.calls.some(c=>c.op!=='view'),false);
 const {page,click,calls}=await shop(t,{path,width:320,outbidMail:paused,change:(req,s)=>{
  assert.equal(req.enabled,false);assert.equal(req.lang,'en');
  s.outbidMail={available:false,enabled:false};
  return {verified:true,outbidMail:s.outbidMail}
 }});
 await page.getByText('Outbid emails are temporarily paused.').waitFor();
 assert.ok(await mobileFits(page));
 assert.equal(calls.some(c=>c.op==='outbidMail'),false);
 await click('Turn off alerts');
 await page.getByText('Outbid emails turned off.').waitFor();
 assert.equal(await page.getByRole('button',{name:'Turn on alerts'}).count(),0);
 assert.equal(calls.filter(c=>c.op==='outbidMail').length,1);
 assert.equal(submitted(calls).length,0)
});
test('an English bidder can enable outbid emails from the item view and place an ordinary bid in English',async t=>{
 const item={...lot,shareCode:10097};
 const {page,click,calls}=await shop(t,{path:'/dau-gia?page=10097&lang=en',lots:[item],width:1366,
  outbidMail:{available:true,enabled:false},change:(req,s)=>{
   if(req.op==='outbidMail'){
    s.outbidMail={available:true,enabled:true};
    return {verified:true,outbidMail:s.outbidMail}
   }
   return s
  }});
 await click('Alerts');
 await click('Turn on alerts');
 await page.getByText('Outbid emails turned on.').waitFor();
 await click('Close');await click('Place bid');
 await page.locator('#sl-body form button[type="submit"]').click();
 await page.locator('#sl-body .sl-btn:not(.sl-alt)').click();
 await page.locator('#sl-modal').waitFor({state:'hidden'});
 assert.deepEqual(calls.filter(c=>!['view','challenge'].includes(c.op)).map(c=>[c.op,c.lang]),[['outbidMail','en'],['offer','en']])
});
