// Only synthetic SCM responses are permitted here. A Sapo tab or real SPX request fails the test.
const {chromium}=require('playwright'),{test}=require('node:test'),fs=require('fs'),assert=require('node:assert/strict');
const read=name=>fs.readFileSync(__dirname+'/../'+name,'utf8');
const binding='f'.repeat(32),quoteId='a'.repeat(32),tracking='SPXVNSAMPLE01';
async function workspace(t,options={}){
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width:1366,height:930}});
 page.setDefaultTimeout(5000);
 const calls=[],errors=[],links=[];
 page.on('pageerror',e=>errors.push(e.message));
 const now=Math.floor(Date.now()/1000);
 const row=(id,kind,state,title)=>({id,kind,state,number:'#'+id.slice(1),customer:'19',label:'Khách thử nghiệm',created:now,
  ...(kind==='stack'?{canPack:true,stackId:'h'+id.slice(1)}:{}),lines:[{name:title,quantity:1}]});
 const rows=[row('o201','ship','ready','1 Box DAKA Final Whistle'),row('k203','stack','held','Kevin De Bruyne · Mystic Nights SCM 8.5')];
 if(options.stack)rows.shift();
 const ids=options.stack?['h203']:['o201','h203'],location={street:'30 Đường số 1',ward:'Phường Thử',district:'',province:'Hà Nội'};
 const recipient={name:'Người nhận thử',phone:'0900000000',address:'30 Đường số 1, Phường Thử, Hà Nội'};
 if(options.gift){
  rows.splice(0,rows.length,{...row('s'+'b'.repeat(32),'stack','ready','SCM Toploader 35PT · 1 bịch · 25 cái'),paid:true,number:'Lì xì SCM · 05'});
  ids.splice(0,ids.length,rows[0].id);
  recipient.address='Số 1, Đường số 1, Phường Thử'
 }
 const manual=!!options.disabled;
 const giftLink={anchorId:'720',anchor:'#720',sapoUrl:'https://scmgroup.mysapo.net/admin/orders/720#scm-ship-spx'};
 let linked=!!options.linked;
 let state='draft',sync=null,last,bookedCode='';
 function setSync(done){
  const items=rows.map((r,i)=>({order:r.number,state:done||i===0?'synced':'review',reason:done||i===0?'':'sapo_unknown'}));
  sync={total:items.length,synced:done?items.length:1,review:done?0:items.length-1,pending:0,items}
 }
 function complete(data){
  state='booked';bookedCode=data.tracking||tracking;if(!options.gift)setSync(false)
 }
 const head={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST, OPTIONS'};
 await page.context().route('**/*',async route=>{
  const req=route.request(),url=new URL(req.url());
  const json=body=>route.fulfill({headers:head,json:body});
  if(url.hostname==='labels.spx.vn'){
   links.push([req.url(),req.headers().referer]);
   return route.fulfill({contentType:'text/html',body:'mock label'})
  }
  if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:'<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{margin:0}'+read('bid.css')+'</style><section id="scm-live"><div class="sl-wrap"><div id="host"></div></div></section><script type="module">import {mount} from "/ship.js";mount(document.querySelector("#host"),async force=>({test:force}))</script></html>'});
  if(url.pathname==='/ship.js')return route.fulfill({contentType:'text/javascript',body:read('shipping.js').replace('__SHIPPING_CSS__',()=>JSON.stringify(read('shipping.css')))});
  if(url.pathname!=='/scm/auction/shipping'){errors.push(url.href);return route.abort()}
  if(req.method()==='OPTIONS')return route.fulfill({headers:head,status:204});
  const data=req.postDataJSON();
  calls.push(data);
  if(data.op==='queue')return json({rows,page:1,now,spxSetup:options.setup});
  if(options.giftSapo&&data.op==='spxTicket'){
   if(data.confirm!==data.action||data.binding!==binding||data.proof?.test!==true)errors.push(data);
   if(data.action==='quote'){
    if(!data.confirmGift||!linked&&!data.location)errors.push(data);
    linked=true;
    if(options.mismatch)return json({error:'gift_order_review'})
   }
   if(data.action==='book'){if(!linked||data.syncSapo)errors.push(data);complete(data)}
   return json({...giftLink,ticket:'c'.repeat(64)})
  }
  if(data.op==='directSPX'&&data.action==='verify')return json({ok:true,voucherCount:6,pickupCount:4});
  if(data.op==='preview')return json({binding,orders:rows.map(r=>r.number),anchorId:ids[0].slice(1),extraCount:1,includedStack:['#203'],
   lines:rows.flatMap(r=>r.lines),goodsValue:380000,shippingPaid:options.stack?0:20000,cod:0,stackOnly:!!options.stack,
   tracking:bookedCode,carrier:bookedCode?'SPX Express':'',spxPending:state==='pending',
   sapoUrl:state==='draft'?'https://scmgroup.mysapo.net/admin/orders/201#scm-ship-spx':'',
   recipient:last?.recipient||recipient,weightGrams:last?.grams||300,
   ...(options.gift?{giftOnlyPaid:true,anchorId:'',sapoUrl:'',sapoEligible:false,extraCount:0,includedStack:[],
    giftCount:1,sapoOrderCount:0,goodsValue:0,weightGrams:last?.grams||null}:{}),
   giftSapo:options.giftSapo,
   ...(linked?{...giftLink,sapoEligible:!options.mismatch,recipient:{...recipient,address:recipient.address+', Hà Nội'}}:
    {direct:{state,sync,manual,reference:binding,gramsSource:'catalog',location:last?.location||(options.raw?{}:location),
    enabled:!manual,vouchers:!manual,reason:manual?'not_connected':'ready',rate:last?.total,quotedRate:options.quotedRate,dimensions:last?.dimensions}})});
  if(data.op==='send'){
   if(data.tracking!==bookedCode||data.carrier!=='SPX Express')errors.push('invalid handoff');
   for(const r of rows)Object.assign(r,{state:'sent',tracking:bookedCode,carrier:'SPX Express',direct:{binding,sync,manual}});
   return json({saved:true,tracking:bookedCode})
  }
  if(data.op!=='directSPX'||data.confirm!==data.action||data.binding!==binding||data.proof?.test!==true){
   errors.push(data);return json({error:'invalid'})
  }
  switch(data.action){
   case 'quote':return json({quoteId,expires:options.stale?now-100:now+180,origin:'Kho thử SCM',unavailable:1,
    pickup:[{id:'p1',name:'Ca sáng'},{id:'p2',name:'Ca chiều'}],
    offers:[{id:'',name:'Không dùng mã',base:22000,discount:0,total:22000},
     {id:'20',name:'Giảm 20%',base:22000,discount:4400,total:17600},
     {id:'16',name:'Đồng giá 16K <img src=x>',base:22000,discount:6000,total:options.bad?15999:16000}]});
   case 'book':
    if(manual)errors.push('book without connection');
    if(options.rejected)return json({error:'spx_rejected'});
    last=data;
    if(options.uncertain){state='pending';return json({error:'spx_uncertain'})}
    complete(data);
    break;
   case 'lookup':complete(last);break;
   case 'register':last=data;complete(data);break;
   case 'label':return json({labelUrl:options.badLabel?'https://spx.vn.example.org/':'https://labels.spx.vn/waybill'});
   case 'sync':setSync(true);break;
   default:errors.push(data)
  }
  return json({saved:true,tracking:bookedCode,sync})
 });
 await page.addInitScript(({helper,quoteId})=>{
  window.bridge=[];
  window.addEventListener('message',e=>{
   if(e.data?.type!=='scm-spx-request')return;
   const {action,requestId}=e.data;
   window.bridge.push(action);
   if(!helper)return;
   if(Object.keys(e.data).some(k=>!['action','requestId','ticket','type'].includes(k)))throw Error('Unexpected bridge fields');
   const result={ok:true,type:'scm-spx-result',requestId};
   if(action==='ping')Object.assign(result,{version:'2.1.0',dimensions:true});
   if(action==='quote')Object.assign(result,{quoteId,base:22000,discount:6000,total:16000,voucher:'BEST',
    offers:[{code:'BEST',discount:6000,total:16000},{code:'PCT20',discount:4400,total:17600}]});
   window.postMessage(result,location.origin)
  })
 },{helper:options.helper,quoteId});
 const el=s=>page.locator(s);
 const snap=async name=>{if(process.env.SCM_SHIP_SHOTS)await page.screenshot({path:process.env.SCM_SHIP_SHOTS+'/'+name+'.png'})};
 const narrow=async width=>{
  await page.setViewportSize({width,height:860});
  assert.ok(await el('dialog').evaluate(d=>d.scrollWidth<=d.clientWidth));
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
 };
 await page.goto('https://test.app/');
 await el('.toggle').click();await el('#everything').check();await el('.preview').click();
 if(manual&&!options.stack&&!options.gift){
  await el('#booking').waitFor();
  assert.ok(await el('#directPane').isHidden());
  assert.ok(await el('#installSPX').isVisible());
  assert.match(await el('#sapoRecipient').innerText(),/Người nhận thử/);
  await el('#useDirect').click()
 }
 await el(options.giftSapo?'#booking':'#directEditor').waitFor();
 assert.deepEqual(calls.at(-1).ids,ids);
 const clean=async()=>{
  assert.deepEqual(errors,[]);
  assert.deepEqual(await page.evaluate(()=>[window.bridge,Object.keys(localStorage),Object.keys(sessionStorage)]),[manual&&!options.stack&&!options.gift?['ping']:[],[],[]])
 };
 return {page,el,snap,narrow,calls,errors,ids,links,clean}
}

test('Paid gift uses the regular Sapo helper, best voucher, guarded booking, label and handoff',async t=>{
 const {page,el,snap,narrow,calls,errors}=await workspace(t,{gift:true,giftSapo:true,disabled:true,raw:true,helper:true});
 await el('#helperBadge').waitFor();
 assert.match(await el('#helperBadge').innerText(),/Trợ lý SPX 2.1/);
 assert.match(await el('#quote').innerText(),/Xem cước và tự áp mã tốt nhất/);
 assert.ok(await el('#handoff').isHidden());assert.ok(await el('#directPane').isHidden());
 assert.equal(await el('#manual a').getAttribute('href'),null);
 await el('#grams').fill('200');
 await snap('gift-sapo');
 await el('#verified').check();
 assert.ok(await el('#quote').isDisabled());assert.ok(await el('#manualSwitch').isDisabled());
 await el('#giftFields input').fill('Hà Nội');
 assert.ok(!await el('#verified').isChecked());
 for(const width of [360,1366])await narrow(width);
 assert.ok(!calls.some(c=>c.op==='spxTicket'));
 await el('#verified').check();await el('#quote').click();await el('#book').waitFor();
 const q=calls.find(c=>c.action==='quote');
 assert.equal(q.confirmProvince,true);assert.equal(q.confirmGift,true);
 assert.deepEqual(q.location,{street:'Số 1, Đường số 1',ward:'Phường Thử',district:'',province:'Hà Nội'});
 assert.match(await el('#spx-channel').innerText(),/#720/);
 assert.equal(await el('#giftFields input').isEditable(),false);
 assert.match(await el('#voucher').innerText(),/Đã áp mã tốt nhất · BEST/);
 assert.equal(await el('#totalRate').innerText(),'16.000₫');
 assert.ok(await el('#useDirect').isHidden());assert.ok(await el('#handoff').isHidden());
 await snap('gift-sapo-best');
 await el('#grams').fill('210');assert.ok(await el('#book').isHidden());
 await el('#verified').check();await el('#quote').click();await el('#book').waitFor();
 assert.equal(calls.at(-1).location,undefined);assert.equal(calls.at(-1).confirmGift,true);
 await el('#book').click();await el('#printLabel').waitFor();
 const books=calls.filter(c=>c.action==='book');
 assert.equal(books.length,1);assert.equal(books[0].total,16000);assert.equal(books[0].syncSapo,false);
 assert.equal(await el('#tracking').inputValue(),tracking);
 assert.ok(await el('#send').isDisabled());
 await el('#printLabel').click();await el('#printStatus').getByText(/Kiểm tra phiếu/).waitFor();
 assert.ok(!calls.some(c=>c.op==='send'||c.syncSapo||c.op==='directSPX'));
 assert.deepEqual(await page.evaluate(()=>window.bridge),['ping','quote','quote','book','ping','print']);
 assert.deepEqual(errors,[])
});
test('Gift with no helper offers setup or explicit manual preparation without a second shipment route',async t=>{
 const {el,errors,calls}=await workspace(t,{gift:true,giftSapo:true,disabled:true,raw:true});
 assert.ok(await el('#quote').isVisible());assert.ok(await el('#installSPX').isVisible());
 await el('#useDirect').click();assert.ok(await el('#manualSPX').isVisible());await el('#useSapo').click();
 await el('#giftFields input').fill('Hà Nội');await el('#grams').fill('200');await el('#verified').check();
 assert.ok(await el('#quote').isDisabled());assert.ok(!calls.some(c=>c.op==='spxTicket'));
 await el('#manualSwitch').click();await el('#manual a').waitFor();
 assert.equal(await el('#manual a').getAttribute('href'),'https://scmgroup.mysapo.net/admin/orders/720#scm-ship-spx-direct');
 assert.ok(await el('#useDirect').isHidden());assert.ok(await el('#handoff').isHidden());
 assert.deepEqual(calls.filter(c=>c.op==='spxTicket').map(c=>c.action),['quote']);
 assert.deepEqual(errors,[])
});
test('Sapo address mismatch links only the same gift order for corrections before quoting',async t=>{
 const opts={gift:true,giftSapo:true,disabled:true,raw:true,helper:true,mismatch:true};
 const {el,errors,calls}=await workspace(t,opts);
 await el('#giftFields input').fill('Hà Nội');await el('#grams').fill('200');await el('#verified').check();
 await el('#quote').click();await el('#booking a.action').waitFor();
 assert.equal(await el('#booking a.action').getAttribute('href'),'https://scmgroup.mysapo.net/admin/orders/720');
 assert.ok(await el('#handoff').isHidden());assert.ok(await el('#quote').isHidden());
 opts.mismatch=false;
 await el('#checkTracking').click();await el('#helperBadge').waitFor();
 assert.equal(await el('#giftFields').count(),0);
 assert.match(await el('#spx-channel').innerText(),/#720/);
 assert.ok(!calls.some(c=>c.action==='book'));
 assert.deepEqual(errors,[])
});

test('Paid gift uses a separate SPX parcel and never the fee receipt',async t=>{
 const {el,calls,clean,narrow}=await workspace(t,{gift:true,raw:true});
 assert.ok(await el('dialog.direct-mode .booking-pane #directPane').isVisible());
 assert.match(await el('.packing-pane').innerText(),/Lì xì SCM · 05/);
 assert.match(await el('.booking-pane').innerText(),/Tạo vận đơn/);
 assert.equal(await el('#checkTracking,#sapoSync,#manual a,#recvName,#recvPhone').count(),0);
 assert.ok(await el('#handoff').isHidden());
 assert.ok(await el('#directQuote').isDisabled());
 for(const width of [1366,375])await narrow(width);
 await el('#recvprovince').fill('Hà Nội');await el('#directGrams').fill('210');
 await el('#giftChecked').check();await el('#directQuote').click();await el('#directBook').waitFor();
 const q=calls.find(c=>c.action==='quote');
 assert.equal(q.confirmProvince,true);
 assert.equal(q.recipient.address,'Số 1, Đường số 1, Phường Thử');
 assert.equal(q.location.street,'Số 1, Đường số 1');
 assert.match(await el('#quoteDelivery').innerText(),/Phường Thử, Hà Nội/);
 await el('#directConfirm').check();await el('#recvprovince').fill('Tỉnh thử');
 assert.ok(await el('#offers').isHidden());assert.ok(await el('#directQuote').isDisabled());
 await el('#giftChecked').check();await el('#directQuote').click();await el('#directConfirm').check();
 await el('#directBook').click();await el('.booked .track').waitFor();
 assert.equal(calls.filter(c=>c.action==='book').length,1);
 assert.match(await el('.address').innerText(),/Phường Thử, Tỉnh thử/);
 assert.equal(await el('.retry-sync,#directBook,#sapoSync').count(),0);
 assert.ok(await el('#send').isDisabled());
 assert.ok(!calls.some(c=>c.syncSapo||c.op==='send'||c.action==='sync'));
 await clean()
});
test('Disconnected SPX still supports a gift workspace and registering an existing label',async t=>{
 const {el,calls,clean}=await workspace(t,{gift:true,raw:true,disabled:true});
 assert.ok(await el('.direct-mode #directCopy').isVisible());
 assert.equal(await el('#directQuote,#directBook,#checkTracking').count(),0);
 assert.ok(await el('#handoff').isHidden());
 await el('#useSapo').click();assert.ok(await el('#handoff').isVisible());await el('#useDirect').click();
 await el('#directGrams').fill('200');
 await el('#manualSPX summary').click();await el('#manualTracking').fill('SPXVNMANUAL9');
 await el('#registerCheck').check();await el('#registerCode').click();await el('.booked .track').waitFor();
 const reg=calls.find(c=>c.action==='register');
 assert.equal(reg.tracking,'SPXVNMANUAL9');assert.equal(reg.recipient,undefined);
 assert.ok(!calls.some(c=>c.action==='book'||c.action==='sync'||c.op==='send'));
 assert.ok(await el('#send').isDisabled());
 await clean()
});

test('Direct SPX combines paid immediate + Stack, edits, quote, pick time, sync, print, separate handoff',async t=>{
 const {page,el,snap,narrow,calls,ids,links,clean}=await workspace(t,{quotedRate:16100});
 assert.equal(await el('#spxSettings summary').count(),0);
 assert.match(await el('#title').textContent(),/1 kiện/);
 assert.match(await el('.contents-pane').innerText(),/2 đơn · 2 món[\s\S]*380.000₫[\s\S]*20.000₫[\s\S]*0₫/);
 assert.equal(await el('#recvName').inputValue(),'Người nhận thử');
 assert.equal(await el('#directGrams').inputValue(),'300');
 assert.equal(await el('#recvprovince').inputValue(),'Hà Nội');
 assert.ok(await el('#booking').isHidden());
 assert.ok(await el('#handoff').isHidden());
 await snap('direct-start');
 await el('#recvName').fill('Khách mới');
 await el('#recvPhone').fill('0987654321');
 await el('#recvstreet').fill('Số 42, đường mới');
 await el('#dimensions summary').click();
 await el('#size0').fill('15');
 await el('#directQuote').click();await el('.direct-note').getByText(/Điền đủ/).waitFor();
 await el('#size1').fill('14');await el('#size2').fill('5');
 await el('#directGrams').fill('15001');
 await el('#directQuote').click();await el('.direct-note').getByText(/15.000/).waitFor();
 assert.equal(calls.length,2);
 await el('#directGrams').fill('401');
 await el('#directQuote').click();await el('#directBook').waitFor();
 assert.equal(await el('#offersList img').count(),0);
 assert.equal(await el('#offersList label').count(),3);
 assert.equal(await el('#directTotal').innerText(),'16.000₫');
 assert.ok(await el('#directBook').isDisabled());
 assert.ok(await el('#useSapo').isDisabled());
 await el('#directConfirm').check();await el('#offersList input').nth(1).check();
 assert.equal(await el('#directTotal').innerText(),'17.600₫');
 assert.ok(await el('#directBook').isDisabled());
 await el('#directConfirm').check();
 await el('#directGrams').fill('402');assert.ok(await el('#offers').isHidden());
 await el('#directQuote').click();await el('#directBook').waitFor();
 await el('#directPickup').selectOption('p2');
 const expected={op:'directSPX',proof:{test:true},action:'quote',confirm:'quote',binding,ids,grams:402,dimensions:[15,14,5],
  location:{street:'Số 42, đường mới',ward:'Phường Thử',district:'',province:'Hà Nội'},
  recipient:{name:'Khách mới',phone:'0987654321',address:'Số 42, đường mới, Phường Thử, Hà Nội'}};
 assert.deepEqual(calls.at(-1),expected);
 for(const width of [320,375,510,740,822,980,1366]){
  await narrow(width);await el('#directBook').scrollIntoViewIfNeeded();
  if(width===375||width===1366)await snap('direct-quote-'+width)
 }
 await el('#directConfirm').check();await el('#directBook').evaluate(b=>b.click());
 assert.equal(calls.filter(x=>x.action==='book').length,0);
 await el('#directBook').click();await el('.booked .track').waitFor();
 assert.deepEqual(calls.find(c=>c.action==='book'),{...expected,action:'book',confirm:'book',total:16000,offerId:'16',pickupId:'p2',quoteId});
 assert.equal(await el('.booked .track').getAttribute('href'),'https://spx.vn/track?'+tracking);
 assert.match(await el('.booked .lease').innerText(),/16.000₫ khác báo giá 16.100₫/);
 assert.equal(await el('#tracking').inputValue(),tracking);
 assert.ok(await el('#send').isDisabled());
 assert.equal(await el('#release,#directQuote,#directBook,#registerCode').count(),0);
 assert.match(await el('.sync-panel').innerText(),/1\/2 đơn/);
 await snap('direct-receipt');
 await el('.retry-sync').click();await page.getByText(/2\/2 đơn đã đồng bộ/).waitFor();
 assert.deepEqual(calls.at(-1),{op:'directSPX',proof:{test:true},action:'sync',confirm:'sync',binding});
 assert.equal(calls.filter(c=>c.action==='book').length,1);
 const win=page.waitForEvent('popup');await el('.spx-label').click();
 const tab=await win;await tab.close();
 assert.deepEqual(links,[['https://labels.spx.vn/waybill',undefined]]);
 assert.deepEqual(calls.at(-1),{op:'directSPX',proof:{test:true},action:'label',confirm:'label',binding});
 await el('#handed').check();await el('#send').click();await el('#status .track').waitFor();
 await el('.toggle').click();
 assert.equal(await el('.item .track').count(),2);
 assert.equal(await el('.sync-panel').count(),1);
 await clean()
});

test('Unconnected API allows preparing and registering only one existing external code, retry after handoff',async t=>{
 const {page,el,snap,narrow,calls,ids,clean}=await workspace(t,{disabled:true});
 assert.equal(await el('#directQuote,#directBook').count(),0);
 assert.match(await el('.direct-box').innerText(),/Chưa kết nối API/);
 await snap('direct-not-connected');
 for(const w of [320,375,580,822,1366])await narrow(w);
 await el('#manualTracking').fill('Invalid');
 await el('#registerCheck').check();
 assert.ok(await el('#registerCode').isDisabled());
 await el('#manualTracking').fill('spxvnmanual9');
 assert.ok(await el('#registerCode').isDisabled());assert.ok(await el('#release').isHidden());
 await el('#registerCheck').check();await el('#registerCode').click();
 await el('.booked .track').waitFor();
 assert.deepEqual(calls.find(c=>c.action==='register'),{op:'directSPX',action:'register',confirm:'register',tracking:'SPXVNMANUAL9',binding,ids,proof:{test:true}});
 assert.equal(await el('.spx-label').count(),0);
 await el('#handed').check();await el('#send').click();await el('#status .track').waitFor();await el('.toggle').click();
 await el('.retry-sync').click();await page.getByText(/Sapo đã đồng bộ 2\/2/).waitFor();
 assert.deepEqual(calls.at(-1),{op:'directSPX',action:'sync',confirm:'sync',binding,proof:{test:true}});
 assert.equal(calls.filter(c=>c.action==='book').length,0);
 await clean()
});

test('Lost carrier response requires read-only lookup, never a second booking or unsafe label URL',async t=>{
 const {page,el,calls,ids,clean}=await workspace(t,{uncertain:true,badLabel:true});
 await el('#directQuote').click();await el('#directConfirm').check();await el('#directBook').click();
 await el('#checkDirect').waitFor();
 assert.equal(await el('#directBook,#release,#registerCode,#checkTracking,#resetBooking,#handoff').count(),0);
 await el('#checkDirect').click();await el('.booked .track').waitFor();
 assert.deepEqual(calls.find(c=>c.action==='lookup'),{op:'directSPX',proof:{test:true},action:'lookup',confirm:'lookup',ids,binding});
 assert.equal(calls.filter(c=>c.action==='book').length,1);
 await el('.spx-label').click();await page.getByText(/Chưa lấy được phiếu/).waitFor();
 assert.equal(await el('.print-message a').count(),0);await clean()
});

test('Stack only needs consent and structured address. Reject malformed or expired quotes',async t=>{
 const options={stack:true,bad:true,raw:true};
 const {el,calls,clean}=await workspace(t,options);
 assert.ok(await el('#directQuote').isDisabled());
 await el('#confirmStack').check();await el('#directQuote').click();
 await el('.direct-note').getByText(/địa chỉ nhận hàng/).waitFor();
 assert.equal(calls.length,2);await el('#recvstreet').fill('Địa chỉ mẫu');
 await el('#recvprovince').fill('Hà Nội');await el('#recvward').fill('Phường kiểm thử');
 await el('#directQuote').click();await el('.direct-note').getByText(/Không xác minh được báo giá/).waitFor();
 assert.ok(await el('#directBook').isHidden());
 options.bad=false;options.stale=true;
 await el('#directQuote').click();await el('.direct-note').getByText(/Báo giá hết hiệu lực/).waitFor();
 assert.ok(await el('#directBook').isHidden());
 options.stale=false;options.rejected=true;
 await el('#directQuote').click();await el('#directConfirm').check();await el('#directBook').click();
 await el('.direct-note').getByText(/SPX đã từ chối/).waitFor();
 assert.ok(await el('#directBook').isHidden());assert.ok(await el('#directQuote').isEnabled());
 assert.ok(calls.filter(c=>c.action).every(c=>c.confirmStack===true));
 await clean()
});

test('Owner-only setup shows environment key names and verify does not book',async t=>{
 const options={disabled:true,setup:{configured:false,mode:'off',missing:['SCM_SPX_SENDER','SCM_SPX_USER_SECRET','untrusted']}};
 const {page,el,calls,snap,clean}=await workspace(t,options);
 await el('#close').click();
 await el('#spxSettings summary').click();
 assert.equal(await el('#spxSettings input,#verifySPX').count(),0);
 assert.equal(await el('#spxSettings .missing code').count(),2);
 assert.match(await el('#spxSettings .sample').innerText(),/"district":""/);
 assert.equal(await el('#spxSettings a').getAttribute('href'),'https://dashboard.render.com/web/srv-dchkec2jnfac73b6uoqg/env');
 await page.setViewportSize({width:375,height:800});await snap('setup');
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 options.setup={configured:true,mode:'test',missing:[]};
 await el('#refresh').click();
 await el('#spxSettings summary').getByText(/Thử nghiệm/).waitFor();
 await el('#spxSettings summary').click();
 await el('#verifySPX').click();await el('#verifyStatus').getByText(/6 mã giảm giá · 4 khung giờ/).waitFor();
 assert.deepEqual(calls.at(-1),{op:'directSPX',proof:{test:true},action:'verify',confirm:'verify'});
 assert.equal(calls.filter(x=>x.action).length,1);await clean()
});

test('Edited manual parcel reuses delivery data for the packing slip, even without SPX API',async t=>{
 const {el,ids,calls,clean}=await workspace(t,{disabled:true,raw:true});
 await el('#recvAddress').fill('Số 4, phường thử nghiệm, Hà Nội');
 await el('#directGrams').fill('345');
 await el('#manualTracking').fill('spxvnmanual7');
 await el('#registerCheck').check();await el('#registerCode').click();
 await el('.booked .track').waitFor();
 assert.deepEqual(calls.find(c=>c.action==='register'),{op:'directSPX',action:'register',confirm:'register',tracking:'SPXVNMANUAL7',binding,ids,proof:{test:true},
  recipient:{name:'Người nhận thử',phone:'0900000000',address:'Số 4, phường thử nghiệm, Hà Nội'},grams:345});
 assert.match(await el('.address').textContent(),/Số 4, phường thử nghiệm/);
 await clean()
});
