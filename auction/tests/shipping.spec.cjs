const {chromium}=require('playwright'),assert=require('node:assert/strict'), fs=require('fs');
const read=k=>fs.readFileSync(__dirname+'/../'+k,'utf8');
require('node:test').test('Staff desktop and mobile fulfilment, reservations and access checks',async()=>{
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 try{
 const p=await browser.newPage({viewport:{width:1440,height:1000}});
 p.setDefaultTimeout(3000);
 let mode='ok',env='ok',calls=[],errs=[];
 p.on('pageerror',e=>errs.push(e.message));p.on('console',msg=>{if(msg.type()==='error')console.error(msg.text())});
 const now=1798290000;
 const first='Đỗ Thị Mai · •••• 6789';
 const row=(id,customer,state,label,kind='stack')=>({id,customer,number:'#'+id.slice(1),created:now-43201,kind,state,label,lines:[{name:'Toploader 35PT',variant:'Trong suốt',quantity:2}]});
 const rows=[
  {...row('r9010','12345678','ready',first),orders:['#9001','#9002'],lines:[{name:'1 Box DAKA FC Barcelona Final Whistle 2025–26',quantity:1},{name:'Thẻ lẻ Lionel Messi 2019/20',quantity:1}]},
  row('o9011','12345678','ready',first,'ship'),
  row('o9012','12345678','held',first),
  row('o9013','12345678','waiting',first),
  row('o9014','56789999','review','Bùi Minh Nhật · •••• 1334'),
  row('o9015','56789999','ready','','ship'),
  row('o9016','55678888','held','Trần Ngọc Quỳnh · •••• 3534'),
  row('o9017','10001234','waiting','Võ Văn Thắng · •••• 7583'),
  row('o9018','55678888','sent','Trần Ngọc Quỳnh · •••• 3534'),
  row('o9019','88889977','unpaid','Nguyễn Kim Thủy · •••• 9982','ship'),
  row('o9020','32357823','sent','Trần Phi Hùng · •••• 3424'),
  {...row('o9021','23456784','pickup','Test esc'),lines:[{name:'<img src=x onerror=alert(22)>',quantity:1}]}
 ];
 let requests=[];
 await p.route('**/*',async r=>{
  const req=r.request(),url=new URL(req.url());
  let headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST, OPTIONS'};
  if(req.method()==='OPTIONS')return r.fulfill({status:204,headers});
  if(url.pathname==='/')return r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><style>body{margin:0}'+read('bid.css')+'</style><section id="scm-live"><div class="sl-wrap"><div id="host"></div></div></section><script type="module">import {mount} from "/s.js"; mount(document.querySelector("#host"),async force=>({test:force}))</script>'});
  if(url.pathname==='/s.js')return r.fulfill({contentType:'text/javascript',body:read('shipping.js').replace('__SHIPPING_CSS__',()=>JSON.stringify(read('shipping.css')))});
  if(url.pathname==='/scm/auction/shipping'){
   const payload=req.postDataJSON();calls.push(payload);assert.deepEqual(payload.proof,{test:true});
   const {op,ids,page}=payload;
   if(env==='forbidden')return r.fulfill({headers,json:{error:'forbidden'}});
   if(op==='queue')return r.fulfill({headers,json:{rows:page===1?rows:[rows[0],row('o9030','12345678','held',first)],page,more:page===1,now,limited:false}});
   if(op==='preview'){
    if(mode==='mismatch')return r.fulfill({headers,json:{error:'different_address'}});
    const chosen=rows.filter(x=>ids.includes(x.id));
    return r.fulfill({headers,json:{tracking:mode==='booked'?'SPXAB987654':null,orders:chosen.flatMap(x=>x.orders||[x.number]),recipient:{name:'Đỗ Thị Mai',address:'99 Nguyễn Chí Thanh, Ba Đình, Hà Nội',phone:'0901234567'},binding:'12345',anchor:'#9001',sapoUrl:'https://scmgroup.mysapo.net/admin/orders/12345#scm-ship-spx',extraCount:1,includedStack:['#9002'],lines:chosen.flatMap(x=>x.lines)}})
   }
   if(op==='release')return r.fulfill({headers,json:{saved:true}});
   if(op==='send'){
    for(const row of rows)if(ids.includes(row.id)){row.state='sent';row.tracking=payload.tracking}
    return r.fulfill({headers,json:{saved:true,tracking:payload.tracking}})
   }
  }
  errs.push(url.pathname);await r.abort()
 });
 await p.goto('https://test.app/');
 const visible=selector=>p.locator(selector).waitFor();
 const btn=(txt)=>p.getByRole('button',{name:txt});
 await visible('article:first-child');
 assert.equal(await p.locator('article').count(),7);
 assert.equal(await p.locator('img').count(),0);
 await p.locator('#query').fill('Do Thi MAI');
 assert.equal(await p.locator('article').count(),1);
 await p.locator('#more').click();
 await p.locator('#more').waitFor({state:'hidden'});
 assert.equal(await p.locator('article').count(),1);
 await p.locator("nav [data-tab=ready]").click();
 await p.locator('.toggle').click();
 assert.equal(await p.locator('.item').count(),2);
 assert.equal(await p.locator('#total').innerText(),'1 khách · 3 đơn');
 await p.locator('#everything').check();
 assert.equal(await p.locator('.item input:checked').count(),2);
 await p.locator('.preview').click();
 await visible('dialog');
 assert.equal(await p.locator('dialog .action').getAttribute('href'),'https://scmgroup.mysapo.net/admin/orders/12345#scm-ship-spx-direct');
 assert.match(await p.locator('#spx-channel').textContent(),/SPX trực tiếp qua Sapo/);

 assert.deepEqual(calls.at(-1).ids,['r9010','o9011']);
 assert.ok((await p.locator('dialog').innerText()).includes('0901234567'));
 await p.locator('#close').click();
 assert.ok(!(await p.locator('main').innerText()).includes('0901234567'));
 await p.setViewportSize({width:375,height:810});
 mode='mismatch';await p.locator('.preview').click();await p.getByText(/Khác thông tin/).waitFor();mode='ok';
 await p.locator('.toggle').click();
 await p.locator('.pack').click();
 assert.deepEqual(await p.locator('.item input:checked').evaluateAll(els=>els.map(e=>e.value)),['o9011']);
 assert.equal(await p.locator('dialog[open]').count(),0);
 await p.locator('#everything').check();await p.locator('.preview').click();await visible('dialog');
 assert.equal(await p.locator('dialog .action').getAttribute('href'),'https://scmgroup.mysapo.net/admin/orders/12345#scm-ship-spx-direct');
 assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await p.locator('#tracking').fill('SPXABC10000');assert.ok(!(await p.locator('#send').isEnabled()));
 await p.locator('#handed').check();await p.locator('#send').click();
 await p.getByText(/Đã ghi nhận vận đơn/).waitFor();assert.equal(calls.filter(x=>x.op==='send').length,1);assert.deepEqual(calls.find(x=>x.op==='send'),{op:'send',ids:['r9010','o9011'],confirm:'send',tracking:'SPXABC10000',carrier:'SPX Express',binding:'12345',proof:{test:true}});
 await p.locator('#query').fill('');await p.locator('.pack').click();await visible('dialog');
 assert.equal(await p.locator('dialog .action').getAttribute('href'),'https://scmgroup.mysapo.net/admin/orders/12345#scm-ship-spx-direct');
 await p.locator('#release').click();
 assert.equal(calls.filter(x=>x.op==='release').length,0);
 await p.locator('#cancelRelease').click();
 await p.locator('#release').click();
 await p.locator('#doRelease').click();
 await p.getByText('Đã bỏ giữ kiện.').waitFor();
 assert.deepEqual(calls.find(x=>x.op==='release'),{op:'release',ids:['o9015'],confirm:'release',binding:'12345',proof:{test:true}});
 mode='booked';await p.locator('.pack').click();await visible('dialog');
 assert.equal(await p.locator('#release').count(),0);
 assert.equal(await p.locator('dialog .action').count(),0);
 assert.equal(await p.locator('#tracking').inputValue(),'SPXAB987654');
 assert.equal(await p.locator('#tracking').isEditable(),false);
 await p.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pagehide')));
 assert.equal(await p.locator('article').count(),0);assert.equal(await p.locator('#copy').count(),0);assert.deepEqual(errs,[]);
 env='forbidden';await p.reload();await p.getByText(/chưa được cấp quyền/).waitFor();assert.equal(await p.locator('article').count(),0);
 }finally{await browser.close()}
})

require('node:test').test('Payment is distinct from warehouse review. Never infer cancellation, expose raw reasons or release a hold',async t=>{
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});t.after(()=>browser.close());
 const p=await browser.newPage({viewport:{width:320,height:750},timezoneId:'America/New_York'});
 p.setDefaultTimeout(4000);
 const calls=[],now=Date.parse('2026-12-25T17:15:00Z')/1000;
 const notes={discount:'giảm giá',receipt:'biên nhận',winner:'người thắng',warehouse:'nhập kho',order:'tổng tiền',
  fulfillment:'vận đơn',address:'địa chỉ',stack_fee:'phí gửi hàng'};
 const row=(n,customer,fields)=>({id:'o'+n,customer,number:'#'+n,created:now-1800,kind:'ship',state:'review',
  lines:[{name:'Thẻ mẫu',quantity:1}],...fields});
 const rows=[
  ...Object.keys(notes).map((reviewReason,i)=>row(i+100,'12',{reviewReason,paid:true})),
  row(108,'12',{paid:true,reviewReason:'<img src=private>'}),
  row(110,'13',{state:'unpaid',paymentDue:now-900,paymentApproval:'owner_confirmed'}),row(111,'13',{state:'unpaid'}),
  row(112,'13',{state:'unpaid',paymentDue:'not a date'}),row(113,'13',{reviewReason:'receipt',paid:'true'}),
  row(114,'13',{state:'ready',paid:true,paymentApproval:'owner_discount',paymentDiscount:50000}),
  row(115,'13',{paid:true,reviewReason:'winner',paymentApproval:'owner_confirmed',paymentReferenceTail:'NOREF'})];
 await p.route('**/*',async r=>{
  const req=r.request(),path=new URL(req.url()).pathname;
  const headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST, OPTIONS'};
  if(req.method()==='OPTIONS')return r.fulfill({status:204,headers});
  if(path==='/')return r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><div id="host"></div><script type="module">import {mount} from "/s.js";mount(document.querySelector("#host"),async()=>({test:true}))</script>'});
  if(path==='/s.js')return r.fulfill({contentType:'text/javascript',body:read('shipping.js').replace('__SHIPPING_CSS__',()=>JSON.stringify(read('shipping.css')))});
  if(path==='/scm/auction/shipping'){calls.push(req.postDataJSON().op);return r.fulfill({headers,json:{rows,now,page:1}})}
  return r.abort()
 });
 await p.goto('https://test.app/');
 const group=id=>p.locator('article').filter({hasText:'Khách #'+id});
 const held=group('12'),mixed=group('13');
 await held.locator('.states .paid').waitFor();
 assert.equal(await mixed.locator('.states .paid').count(),0);
 await held.locator('.toggle').click();
 assert.equal(await held.locator('.item .paid').count(),9);
 assert.equal(await held.locator('.item .review').count(),9);
 assert.equal(await held.locator('.item input,.preview,.pack,img').count(),0);
 assert.doesNotMatch(await held.innerText(),/private|Chờ thanh toán/);
 for(const [i,part] of Object.values(notes).entries()){
  const note=held.locator('.item').filter({hasText:'#'+(100+i)}).locator('.review-reason');
  assert.ok((await note.innerText()).includes(part))
 }
 assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await mixed.locator('.toggle').click();
 assert.equal(await mixed.locator('.item .paid').count(),2);
 assert.equal(await mixed.locator('.item .unpaid').count(),3);
 assert.match(await mixed.locator('.item.selectable').innerText(),/duyệt giảm riêng 50\.000₫ cho cả đơn/);
 assert.match(await mixed.locator('.item').filter({hasText:'#115'}).innerText(),/Chủ shop xác nhận đã nhận đủ tiền\. Không có mã tham chiếu ngân hàng\./);
 assert.equal(await mixed.getByText(/Chủ shop xác nhận/).count(),1);
 assert.match(await mixed.locator('.payment-due').innerText(),/15 phút.*00:00.*26\/12\/26/);
 assert.doesNotMatch(await mixed.innerText(),/đã hủy|quá hạn|Invalid Date|NOREF/i);
 await mixed.locator('#everything').check();
 assert.deepEqual(await mixed.locator('.item input:checked').evaluateAll(els=>els.map(e=>e.value)),['o114']);
 assert.deepEqual(calls,['queue'])
});

require('node:test').test('Allowlisted product thumbnails and private photo of a packed parcel, on mobile and desktop',async()=>{
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 try{
  const p=await browser.newPage({viewport:{width:320,height:760},hasTouch:true,isMobile:true});
  p.setDefaultTimeout(5000);
  const calls=[],errors=[],assets=[];
  p.on('pageerror',e=>errors.push(e.message));
  const image='https://bizweb.dktcdn.net/100/731/089/products/test-pack.jpg?v=111',
   auction='https://scm-ai-manager.onrender.com/scm/auction/media/SCM-123ABCFED456/'+'e'.repeat(64)+'.jpg',
   missing='https://bizweb.dktcdn.net/100/731/089/products/missing.jpg',
   binding='a'.repeat(32),other='c'.repeat(32);
  const lines=[{name:'Thẻ cầu thủ 2025',quantity:1,image},{name:'Giải đấu',quantity:2,image:auction},
   {name:'Thiếu ảnh',quantity:3,image:missing},{name:'Tên <x>',quantity:1,image:'https://tracker.invalid/owner'},
   {name:'Sai cửa hàng',quantity:1,image:image.replace('/089/','/012/')},
   {name:'Đường dẫn sai',quantity:1,image:image+'&secret=1'}];
  const data=await p.evaluate(()=>{
   const c=document.createElement('canvas');c.width=2550;c.height=1810;
   const ctx=c.getContext('2d');ctx.fillStyle='#036a9d';ctx.fillRect(0,0,c.width,c.height);
   ctx.fillStyle='#d5a765';ctx.fillRect(250,180,2100,1350);
   return c.toDataURL('image/jpeg').split(',')[1]
  });
  let revision='',jpeg='',conflict=false,denied=false;
  const now=1798290000;
  const rows=[{id:'o10',kind:'ship',customer:'72',number:'#10',state:'ready',label:'Khách thử nghiệm',lines,created:now},
   {id:'o90',kind:'stack',customer:'72',number:'#90',state:'sent',tracking:'SPX7890',parcelBinding:other,lines:[lines[0]],created:now-86400}];
  await p.route('**/*',async r=>{
   const req=r.request(),url=new URL(req.url());
   const headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST, OPTIONS'};
   const json=x=>r.fulfill({headers,json:x});
   if(req.method()==='OPTIONS')return r.fulfill({status:204,headers});
   if(url.pathname==='/')return r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{margin:0}'+read('bid.css')+'</style><section id="scm-live"><div class="sl-wrap"><div id="host"></div></div></section><script type="module">import {mount} from "/s.js";mount(document.querySelector("#host"),async force=>({test:force}))</script>'});
   if(url.pathname==='/s.js')return r.fulfill({contentType:'text/javascript',body:read('shipping.js').replace('__SHIPPING_CSS__',()=>JSON.stringify(read('shipping.css')))});
   if([image,auction,missing].includes(req.url())){
    assets.push(req.url());
    if(req.headers().referer)errors.push('image referrer');
    return r.fulfill({contentType:'image/jpeg',body:Buffer.from(req.url()===missing?'':data,'base64')})
   }
   if(url.pathname==='/scm/auction/shipping'){
    const payload=req.postDataJSON();calls.push(payload);
    if(denied)return json({error:'forbidden'});
    switch(payload.op){
     case 'queue':return json({rows,page:1,now});
     case 'preview':return json({recipient:{name:'Tên thử nghiệm',phone:'0900000000',address:'Hà Nội'},lines,binding,remaining:850,orders:['#10'],parcelPhoto:revision});
     case 'saveParcelPhoto':
      if(conflict)return json({error:'photo_conflict'});
      jpeg=payload.photo;revision='b'.repeat(32);return json({saved:true,revision});
     case 'parcelPhoto':return json({photo:jpeg,revision})
    }
   }
   errors.push(req.url());return r.abort()
  });
  const btn=s=>p.locator(s), visible=s=>btn(s).waitFor({state:'visible'});
  const snap=async name=>{if(process.env.SCM_SHIP_SHOTS)await p.screenshot({path:process.env.SCM_SHIP_SHOTS+'/'+name+'.png',fullPage:true})};
  const fits=async()=>assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await p.goto('https://test.app/');await visible('.samples .product-picture:first-child');
  await btn('.samples .product-picture').first().locator('img').evaluate(img=>img.decode());
  for(const width of [320,375,412,600,601,768,960,1024,1366,320]){
   await p.setViewportSize({width,height:760});await fits()
  }
  await snap('thumbs');
  await btn('.samples .product-picture').first().click();await visible('.large-photo');
  assert.equal(await btn('.large-photo img').getAttribute('src'),image);
  await p.keyboard.press('Escape');await btn('.large-photo').waitFor({state:'detached'});
  assert.equal(await btn('.item').count(),0);
  await btn('.toggle').click();
  await btn('.item.selectable .no-picture').nth(3).waitFor();
  await btn('.item.selectable .product-picture').last().click();
  await visible('.large-photo');await btn('.large-photo button').click();
  assert.ok(!(await btn('.item input').isChecked()));
  await btn('.item.selectable .meta').click();assert.ok(await btn('.item input').isChecked());
  await fits();await snap('rows');
  await btn('.preview').click();await visible('#parcel-camera');
  await btn('.packing .product-picture').first().click();await visible('.large-photo');
  await btn('.large-photo button').click();
  assert.ok(await btn('#parcel-camera').isVisible());
  assert.equal(await btn('#parcel-capture').getAttribute('capture'),'environment');
  await btn('.packing .no-picture').nth(3).waitFor();
  assert.equal(await btn('.packing .product-picture').count(),2);
  assert.equal(await btn('.packing .no-picture').count(),4);
  assert.ok(assets.includes(auction)&&assets.includes(image));
  const fixture={name:'parcel.jpg',mimeType:'image/jpeg',buffer:Buffer.from(data,'base64')};
  await btn('#parcel-capture').setInputFiles(fixture);await visible('#save-parcel');await fits();
  assert.equal(calls.length,2);assert.ok(await btn('#release').isDisabled());
  assert.equal(await btn('#parcel-thumb img').evaluate(async img=>{await img.decode();return Math.max(img.naturalHeight,img.naturalWidth)}),1500);
  await btn('#parcel-thumb').click();await visible('.large-photo');await p.keyboard.press('Escape');
  await snap('upload');
  await btn('#discard-photo').click();await btn('#save-parcel').waitFor({state:'hidden'});
  assert.ok(await btn('#release').isEnabled());
  await btn('#parcel-file').setInputFiles(fixture);await btn('#save-parcel').click();
  await p.getByText('Ảnh đã gắn với phiếu soạn này.').waitFor();
  assert.equal(calls.at(-1).revision,'');assert.equal(calls.at(-1).confirm,'saveParcelPhoto');assert.equal(calls.at(-1).binding,binding);
  assert.ok(Buffer.from(jpeg,'base64').length<=170000);assert.ok(!jpeg.startsWith('data:'));
  await btn('#close').click();assert.equal(await btn('img[src^="data:"]').count(),0);
  await p.setViewportSize({width:1366,height:910});await btn('.preview').click();await visible('#view-parcel');
  await btn('#view-parcel').click();await visible('.large-photo');assert.equal(calls.at(-1).binding,binding);
  await btn('.large-photo button').click();
  await btn('#parcel-file').setInputFiles(fixture);await visible('#save-parcel');
  assert.ok(await btn('#save-parcel').isDisabled());await btn('#replace-photo input').check();
  conflict=true;await btn('#save-parcel').click();await p.getByText(/Ảnh kiện đã thay đổi/).waitFor();
  assert.equal(calls.at(-1).revision,revision);
  await btn('#close').click();await btn('.sent-picture').click();await visible('.large-photo');
  assert.equal(calls.at(-1).binding,other);
  await btn('.large-photo button').click();
  await snap('desktop');await fits();
  denied=true;await btn('.sent-picture').click();await p.getByText(/chưa được cấp quyền/).waitFor();
  assert.equal(await btn('article').count(),0);assert.equal(await btn('img').count(),0);
  assert.ok(calls.every(c=>c.proof?.test===true));
  assert.deepEqual(errors,[])
 }finally{await browser.close()}
});

require('node:test').test('One paid delivery + three held orders, quote, SPX booking, verified label and tracking',async()=>{
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:940}});
  page.setDefaultTimeout(5000);
  const calls=[],errors=[],links=[];
  const now=1798290000,binding='1'.repeat(32),quoteId='a'.repeat(32),ticket='e'.repeat(64);
  const waybill='SPXVNTESTONLY',url='https://spx.vn/track?'+waybill;
  const row=(id,customer,state,kind='stack')=>({id,customer,label:'Khách mẫu',state,kind,created:now,number:'#'+id.slice(1),
   lines:[{name:'Thẻ thử '+id.slice(1),quantity:1}],...(state==='held'?{canPack:true,stackId:'h'+id.slice(1)}:{})});
  const parcel=[row('o201','71','ready','ship'),...['301','302','303'].map(id=>row('k'+id,'71','held'))];
  const rows=[...parcel,row('o304','71','unpaid'),row('o305','71','pickup'),row('o306','71','waiting'),row('o307','71','review'),
   {...row('k308','71','held'),canPack:false},row('k309','72','held'),
   {...row('o310','73','sent'),tracking:'ZZZ-100',carrier:'Hãng khác',trackingUrl:'javascript:alert(1)'},
   {...row('o311','73','sent'),tracking:'SPXVN-SAMPLE',carrier:'Sapo Express',trackingUrl:'https://spx.vn.invalid/track?SPXVN-SAMPLE'},
   {...row('o312','73','sent'),tracking:'SPX"><img src=x>'}];
  let booked=false,waitingForCode=false;
  page.on('pageerror',e=>errors.push(e.message));
  await page.context().route('**/*',async route=>{
   const req=route.request(),u=new URL(req.url());
   const headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST, OPTIONS'};
   const json=x=>route.fulfill({headers,json:x});
   if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
   if(u.hostname==='spx.vn'){
    links.push({url:req.url(),referer:req.headers().referer});
    return route.fulfill({contentType:'text/html',body:'test'})
   }
   if(u.pathname==='/')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><style>body{margin:0}'+read('bid.css')+'</style><section id="scm-live"><div class="sl-wrap"><div id="host"></div></div></section><script type="module">import {mount} from "/s.js"; mount(document.querySelector("#host"),async force=>({test:force}))</script>'});
   if(u.pathname==='/s.js')return route.fulfill({contentType:'text/javascript',body:read('shipping.js').replace('__SHIPPING_CSS__',()=>JSON.stringify(read('shipping.css')))});
   if(u.pathname==='/scm/auction/shipping'){
    const data=req.postDataJSON();
    calls.push(data);
    if(data.op==='queue')return json({rows,page:1,now});
    if(data.op==='preview'){
     const spxPending=waitingForCode;waitingForCode=false;
     return json({binding,orders:parcel.map(r=>r.number),lines:parcel.flatMap(r=>r.lines),stackOnly:false,weightGrams:600,
     goodsValue:420000,shippingPaid:20000,cod:0,extraCount:3,includedStack:['#301','#302','#303'],anchor:'#201',anchorId:'201',
     spxPending,tracking:booked&&!spxPending?waybill:'',sapoUrl:booked?'':'https://scmgroup.mysapo.net/admin/orders/201#scm-ship-spx',
     recipient:{name:'Người nhận thử',phone:'0900000000',address:'Địa chỉ thử'}});
    }
    if(data.op==='spxTicket'){
     if(data.action==='book')waitingForCode=booked=calls.filter(c=>c.action==='book').length===2;
     return json({ticket})
    }
    if(data.op==='send'){
     for(const r of parcel)Object.assign(r,{state:'sent',tracking:waybill,carrier:'SPX Express'});
     return json({saved:true,tracking:waybill})
    }
   }
   errors.push(req.url());return route.abort()
  });
  await page.addInitScript(({quoteId})=>{
   window.calls=[];
   window.addEventListener('message',e=>{
    const {type,requestId,action}=e.data||{};
    if(type!=='scm-spx-request')return;
    window.calls.push(e.data);
    const result={type:'scm-spx-result',requestId,ok:true};
    if(action==='book'&&window.calls.filter(c=>c.action==='book').length===1)Object.assign(result,{ok:false,cancelled:true,message:'Đã hủy trước khi đặt.'});
    if(action==='quote')Object.assign(result,{quoteId,base:24000,discount:5000,total:window.invalid?100:19000,voucher:window.invalid?'SPX5 <test>':'SPX5',pickup:'Kho thử nghiệm',dimensions:'20 × 10 × 8 cm',email:true,insured:420000});
    window.postMessage({...result,requestId:'different',total:1},location.origin);
    window.postMessage(result,location.origin)
   })
  },{quoteId});
  const el=s=>page.locator(s);
  const snap=async name=>{if(process.env.SCM_SHIP_SHOTS)await page.screenshot({path:process.env.SCM_SHIP_SHOTS+'/'+name+'.png'})};
  await page.goto('https://test.app/');
  await el('#query').fill('201');
  await el('.toggle').click();
  await el('#everything').check();
  assert.equal(await el('.item input:checked').count(),4);
  assert.equal(await el('.item input').count(),4);
  assert.match(await el('.preview').textContent(),/Giao hàng · 4 đơn/);
  await snap('select-all');
  await el('.preview').click();
  await el('#verified').waitFor();
  assert.deepEqual(calls.at(-1).ids,['o201','h301','h302','h303']);
  assert.match(await el('#title').textContent(),/Giao hàng/);
  assert.match(await el('.bundled').textContent(),/3 món Keep Stack/);
  assert.match(await el('dialog').innerText(),/420.000₫/);
  assert.match(await el('dialog').innerText(),/20.000₫/);
  assert.equal(await el('#grams').inputValue(),'600');
  assert.ok(await el('#quote').isDisabled());
  await el('#grams').fill('50001');await el('#verified').check();
  assert.ok(await el('#quote').isDisabled());
  await el('#grams').fill('750');
  await el('#verified').check();
  await el('#quote').evaluate(b=>b.click());
  assert.equal(calls.filter(c=>c.op==='spxTicket').length,0);
  await page.evaluate(()=>window.invalid=true);
  await el('#quote').click();await page.getByText(/Không xác minh được báo giá/).waitFor();
  assert.ok(await el('#book').isHidden());
  await page.evaluate(()=>window.invalid=false);
  await el('#quote').click();await el('#book').waitFor();
  await el('#grams').fill('751');await el('#grams').fill('750');
  assert.ok(await el('#book').isHidden());assert.ok(await el('#quote').isDisabled());
  await el('#verified').check();await el('#quote').click();await el('#book').waitFor();
  assert.equal(await el('#voucher').textContent(),'Mã giảm giá · SPX5');
  assert.match(await el('#serviceInfo').textContent(),/Kho thử nghiệm.*20 × 10 × 8 cm.*420.000₫.*Bật/);
  assert.match(await el('#quoteReview').innerText(),/Sapo có thể gửi email/);
  assert.equal(await el('#voucher test').count(),0);
  assert.equal(await el('#totalRate').textContent(),'19.000₫');
  assert.equal(calls.at(-1).channel,'direct');
  assert.equal(calls.at(-1).grams,750);
  assert.equal(calls.filter(c=>c.action==='book').length,0);
  await el('#book').click();await page.getByText('Đã hủy trước khi đặt.').waitFor();
  assert.equal(calls.at(-1).op,'preview');
  assert.equal(await el('#grams').inputValue(),'750');
  assert.ok(await el('#book').isHidden());
  assert.ok(await el('#quote').isDisabled());
  await el('#verified').check();await el('#quote').click();await el('#book').waitFor();
  await snap('quote');
  for(const width of [320,375,600,740,1280]){
   await page.setViewportSize({width,height:850});await el('#book').scrollIntoViewIfNeeded();
   assert.ok(await el('dialog').evaluate(el=>el.scrollWidth<=el.clientWidth));
   if(width===375)await snap('quote-mobile')
  }
  await el('#book').click();
  await page.getByText(/Đang chờ Sapo cấp mã/).waitFor();
  assert.ok(await el('#release').isHidden());assert.ok(await el('#book').isHidden());
  await el('#printLabel').waitFor();
  assert.equal(calls.filter(c=>c.action==='book').length,2);
  assert.deepEqual(calls.filter(c=>c.action==='book').at(-1),{op:'spxTicket',proof:{test:true},action:'book',confirm:'book',binding,ids:['o201','h301','h302','h303'],channel:'direct',grams:750,quoteId,total:19000,syncSapo:true});
  assert.equal(calls.at(-1).op,'preview');
  assert.equal(await el('.booked .track').getAttribute('href'),url);
  assert.ok(await el('#book').isHidden());assert.ok(await el('#release').isHidden());
  assert.equal(await el('#tracking').inputValue(),waybill);
  assert.equal(await el('#send').isEnabled(),false);
  await snap('label');
  await el('#printLabel').click();await el('#printStatus').getByText(/Kiểm tra phiếu/).waitFor();
  assert.deepEqual(calls.at(-1),{op:'spxTicket',proof:{test:true},action:'print',confirm:'print',binding,ids:['o201','h301','h302','h303'],channel:'direct',grams:null,quoteId:''});
  const bridge=await page.evaluate(()=>window.calls);
  for(const request of bridge){
   const {requestId,action}=request;
   assert.deepEqual(request,{type:'scm-spx-request',requestId,action,...(action==='ping'?{}:{ticket})})
  }
  await el('#handed').check();await el('#send').click();await el('#status a.track').waitFor();
  assert.equal(await el('#status a').getAttribute('href'),url);
  await el('nav [data-tab=sent]').click();
  assert.equal(await el('.sent-summary a').count(),1);
  await el('.toggle').click();
  assert.equal(await el('.item a.track').count(),4);
  const link=el('.item a.track').first();
  assert.equal(await link.getAttribute('rel'),'noopener noreferrer');
  const popup=page.waitForEvent('popup');
  await link.click();
  const next=await popup;await next.close();
  assert.deepEqual(links,[{url,referer:undefined}]);
  await el('#query').fill('ZZZ-100');await el('.toggle').click();
  assert.equal(await el('.item a.track').count(),1);
  assert.equal(await el('.item a.track').getAttribute('href'),'https://spx.vn/track?SPXVN-SAMPLE');
  assert.equal(await el('.item img').count(),0);
  assert.deepEqual(errors,[])
 }finally{await browser.close()}
});

require('node:test').test('Keep Stack without ticket, missing address, consent and recovery when SPX is pending',async()=>{
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 try{
  const p=await browser.newPage({viewport:{width:375,height:800}});
  p.setDefaultTimeout(5000);
  const calls=[],errors=[],now=1798290000,binding='0'.repeat(32);
  let address=false,owner=false,locked=true;
  const stuck={kind:'ship',customer:'93',state:'waiting',id:'o455',number:'#455',created:now,lines:[{name:'Kiện của nhân viên',quantity:2}],
   spxRecovery:{binding:'b'.repeat(32),ids:['o455'],anchorId:'455'}};
  const stack=['451','452'].map(key=>({kind:'stack',customer:'91',state:'held',id:'k'+key,stackId:'h'+key,canPack:true,number:'#'+key,created:now,lines:[{name:'Món thử',quantity:1}]}));
  const ready={kind:'ship',customer:'92',state:'ready',id:'o450',number:'#450',created:now,lines:[{name:'Giao ngay',quantity:2}]};
  p.on('pageerror',e=>errors.push(e.message));
  await p.route('**/*',async route=>{
   const req=route.request(),u=new URL(req.url());
   const headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST, OPTIONS'};
   const json=x=>route.fulfill({headers,json:x});
   if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
   if(u.pathname==='/')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><div id="host"></div><script type="module">import {mount} from "/s.js"; mount(document.querySelector("#host"),async force=>({test:force}))</script>'});
   if(u.pathname==='/s.js')return route.fulfill({contentType:'text/javascript',body:read('shipping.js').replace('__SHIPPING_CSS__',()=>JSON.stringify(read('shipping.css')))});
   if(u.pathname==='/scm/auction/shipping'){
    const data=req.postDataJSON();calls.push(data);
    if(data.op==='queue')return json({rows:[...stack,ready,...(owner?[stuck]:[])],page:1,now});
    if(data.op==='preview'){
     const stackOnly=!data.ids.includes('o450'),selected=stackOnly?stack:[ready],pending=!stackOnly&&locked;
     return json({binding,orders:selected.map(r=>r.number),lines:selected.flatMap(r=>r.lines),
      stackOnly,extraCount:stackOnly?2:0,includedStack:stackOnly?['#451','#452']:[],spxPending:pending,canResetSPX:pending&&owner,
      recipient:address?{name:'Người nhận thử',phone:'0900000000',address:'Địa chỉ thử'}:null,
      addressIssue:address?'':'different_address',goodsValue:240000,shippingPaid:0,cod:0,
      anchorId:stackOnly?'451':'450',sapoUrl:pending?'':'https://scmgroup.mysapo.net/admin/orders/'+(stackOnly?'451':'450')})
    }
    if(data.op==='spxTicket'&&data.action==='reset'){locked=false;return json({saved:true})}
    if(data.op==='release'||data.op==='send')return json({saved:true})
   }
   errors.push(req.url());return route.abort()
  });
  const el=s=>p.locator(s);
  await p.goto('https://test.app/');
  await el('nav [data-tab=stack]').click();
  await el('.toggle').click();
  await el('.item input').last().check();
  assert.equal(await el('.item input:checked').count(),1);
  await el('.item input').first().check();
  assert.equal(await el('.item input:checked').count(),2);
  await el('.preview').click();
  await el('#parcel-camera').waitFor();
  assert.deepEqual(calls.at(-1).ids,['h451','h452']);
  assert.match(await el('dialog').innerText(),/thông tin giao hàng khác nhau/);
  assert.equal(await el('dialog a, #send, #checkTracking, #copy').count(),0);
  assert.ok(await el('#print').isEnabled());assert.ok(await el('#shoot-parcel').isEnabled());
  await el('#release').click();await el('#doRelease').click();await p.getByText('Đã bỏ giữ kiện.').waitFor();
  assert.deepEqual(calls.find(c=>c.op==='release').ids,['h451','h452']);
  address=true;
  await el('.pack').click();
  assert.equal(await el('.item input:checked').count(),0);
  await el('#everything').check();await el('.preview').click();await el('#confirmStack').waitFor();
  assert.ok(await el('#send').isHidden());assert.equal(await el('a.action').getAttribute('href'),null);
  assert.match(await el('dialog').innerText(),/không thu phí/);
  await el('#confirmStack').check();await el('a.action').waitFor();
  assert.equal(await el('a.action').getAttribute('href'),'https://scmgroup.mysapo.net/admin/orders/451#scm-ship-spx-direct');
  await el('#tracking').fill('SPXVNTEST-02');await el('#handed').check();
  assert.ok(await el('#send').isEnabled());
  await el('#confirmStack').uncheck();assert.ok(await el('#send').isDisabled());
  await el('#confirmStack').check();assert.ok(await el('#send').isDisabled());
  await el('#handed').check();await el('#send').click();
  await el('#status a.track').waitFor();
  assert.deepEqual(calls.find(c=>c.op==='send'),{proof:{test:true},op:'send',confirm:'send',binding,ids:['h451','h452'],carrier:'SPX Express',tracking:'SPXVNTEST-02',confirmStack:true});
  assert.ok(!calls.some(c=>c.op==='spxTicket'));
  await el('nav [data-tab=ready]').click();await el('.pack').click();await el('#checkTracking').waitFor();
  assert.equal(await el('#send,#book,#resetBooking,#release,a.action').count(),0);
  await el('#close').click();owner=true;
  await el('.preview').click();await el('#resetCheck').waitFor();
  assert.ok(await el('#resetBooking').isDisabled());
  await el('#resetCheck').check();await el('#resetBooking').click();await el('a.action').waitFor();
  assert.deepEqual(calls.filter(c=>c.op==='spxTicket'),[{proof:{test:true},op:'spxTicket',binding,ids:['o450'],action:'reset',confirm:'reset'}]);
  assert.ok(await el('#installSPX').isVisible());
  assert.ok(await el('#quote').isHidden());
  await el('#close').click();await el('#refresh').click();
  await el('nav [data-tab=waiting]').click();await el('.toggle').click();
  await el('.recovery summary').click();
  assert.equal(await el('.recovery a').getAttribute('href'),'https://scmgroup.mysapo.net/admin/orders/455');
  assert.ok(await el('.recover').isDisabled());
  await el('.recovery input').check();
  await el('.recover').click();
  await p.getByText(/Đã mở lại quyền/).waitFor();
  assert.deepEqual(calls.filter(c=>c.op==='spxTicket').at(-1),{proof:{test:true},op:'spxTicket',binding:'b'.repeat(32),ids:['o455'],action:'reset',confirm:'reset'});
  assert.deepEqual(errors,[])
 }finally{await browser.close()}
});

require('node:test').test('Sapo 2.1 is primary without SPX credentials, verifies offers, dimensions and a single grouped sync, including Stack consent',async t=>{
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width:1366,height:940}});
 page.setDefaultTimeout(6000);
 const binding='d'.repeat(32),quoteId='a'.repeat(32),ticket='f'.repeat(64),tracking='SPXVNTEST001';
 const now=Math.floor(Date.now()/1000),calls=[],errors=[];
 let mode='bundle',booked=false,handed=false,progress;
 const sync=count=>({total:2,synced:count,review:2-count,pending:0,items:['#11','#12'].map((order,i)=>
  ({order,state:i<count?'synced':'review',reason:i<count?'':'sapo_access'}))});
 const rows=()=>['11','12'].map((id,i)=>{
  const stack=!!i||mode==='stack';
  return {id:(stack?'k':'o')+id,number:'#'+id,kind:stack?'stack':'ship',customer:'1',label:'Một khách',
   lines:[{name:'Thẻ thử '+id,quantity:1}],state:handed?'sent':stack?'held':'ready',created:now-i,
   ...(stack?{canPack:true,stackId:'h'+id}:{}),...(handed?{binding,sync:progress,tracking,carrier:'SPX Express'}:{})}
 });
 page.on('pageerror',e=>errors.push(e.message));
 await page.context().route('**/*',async route=>{
  const req=route.request(),u=new URL(req.url());
  const headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST, OPTIONS'};
  const json=x=>route.fulfill({headers,json:x});
  if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(u.pathname==='/')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><div id="host"></div><script type="module">import {mount} from "/s.js"; mount(document.querySelector("#host"),async force=>({test:force}))</script>'});
  if(u.pathname==='/s.js')return route.fulfill({contentType:'text/javascript',body:read('shipping.js').replace('__SHIPPING_CSS__',()=>JSON.stringify(read('shipping.css')))});
  if(u.pathname!=='/scm/auction/shipping'){errors.push(req.url());return route.abort()}
  const payload=req.postDataJSON();calls.push(payload);
  switch(payload.op){
   case 'queue':return json({rows:rows(),page:1,now});
   case 'preview':return json({binding,anchorId:'11',anchor:'#11',orders:['#11','#12'],lines:rows().flatMap(r=>r.lines),
    stackOnly:mode==='stack',extraCount:1,includedStack:['#12'],sapoEligible:true,goodsValue:180000,shippingPaid:20000,cod:0,weightGrams:125,
    recipient:{name:'Khách mẫu',phone:'0900000000',address:'Hà Nội'},
    ...(booked?{tracking,carrier:'SPX Express',sync:progress,canSyncSapo:mode==='manual'&&!progress}:
      {sapoUrl:'https://scmgroup.mysapo.net/admin/orders/11#scm-ship-spx',direct:{state:'draft',enabled:false,reason:'not_connected'}})});
   case 'spxTicket':
    if(payload.action==='book'){booked=true;progress=sync(1)}
    return json({ticket});
   case 'syncSapo':
    progress=sync(handed?2:1);
    return json({saved:true,tracking,sync:progress});
   case 'send':handed=true;return json({saved:true,tracking,sync:progress});
   default:errors.push(payload.op);return json({error:'service'})
  }
 });
 await page.addInitScript(({quoteId})=>{
  window.addEventListener('message',e=>{
   if(e.data?.type!=='scm-spx-request')return;
   const {action,requestId}=e.data;
   const response={ok:true,type:'scm-spx-result',requestId};
   if(action==='ping')Object.assign(response,{version:'2.1.0',dimensions:true});
   if(action==='quote')Object.assign(response,{quoteId,base:22000,total:16000,discount:6000,voucher:'BEST',dimensions:'20 × 12 × 5 cm',
    insured:180000,pickup:'Kho chính',offers:[{code:'BEST',total:16000,discount:6000},
      {code:'PCT20',discount:window.invalid?7000:4400,total:window.invalid?15000:17600},{code:'PCT10',discount:2200,total:19800}]});
   // Unknown transport response after the one booking. Recover by reading the parcel.
   if(action==='book')Object.assign(response,{ok:false,message:'Mất kết nối.'});
   window.postMessage(response,location.origin)
  })
 },{quoteId});
 const el=s=>page.locator(s);
 await page.goto('https://test.app/');
 await el('.pack').click();await el('#everything').check();await el('.preview').click();await el('#verified').waitFor();
 assert.match(await el('#sapoRecipient').innerText(),/Khách mẫu/);
 assert.ok(await el('#directEditor').isHidden());assert.ok(await el('#handoff').isHidden());
 assert.equal(await el('#grams').inputValue(),'125');
 await el('#sapoDimensions summary').click();
 await el('#sapoSize0').fill('20');await el('#verified').check();
 assert.ok(await el('#quote').isDisabled());assert.ok(await el('#sizeWarning').isVisible());
 await el('#sapoSize1').fill('12');await el('#sapoSize2').fill('5');
 assert.ok(await el('#quote').isDisabled());
 await el('#verified').check();await page.evaluate(()=>window.invalid=true);
 await el('#quote').click();await el('#quoteStatus').getByText(/Không xác minh được/).waitFor();
 assert.ok(await el('#book').isHidden());
 await page.evaluate(()=>window.invalid=false);await el('#quote').click();await el('#book').waitFor();
 assert.deepEqual(calls.at(-1).dimensions,[20,12,5]);
 assert.match(await el('#voucher').innerText(),/Đã áp mã tốt nhất · BEST/);
 await el('#otherOffers summary').click();
 assert.match(await el('#otherOffers').innerText(),/PCT20[\s\S]*17.600₫[\s\S]*19.800₫/);
 await el('#sapoSize1').fill('10');assert.ok(await el('#book').isHidden());assert.ok(!(await el('#verified').isChecked()));
 await el('#sapoSize1').fill('12');await el('#verified').check();
 await el('#quote').click();await el('#book').waitFor();
 if(process.env.SCM_SHIP_SHOTS)await page.screenshot({path:process.env.SCM_SHIP_SHOTS+'/sapo21.png'});
 for(const width of [320,375,600,835,1160]){
  await page.setViewportSize({width,height:850});
  assert.ok(await el('dialog').evaluate(d=>d.scrollWidth<=d.clientWidth))
 }
 await el('#book').click();await el('#printLabel').waitFor();
 const books=calls.filter(c=>c.action==='book');
 assert.equal(books.length,1);assert.equal(books[0].syncSapo,true);
 assert.deepEqual(books[0].dimensions,[20,12,5]);assert.equal(books[0].total,16000);
 assert.equal(await el('#tracking').inputValue(),tracking);assert.ok(!(await el('#carrier').isEditable()));
 assert.match(await el('#sapoSync').innerText(),/1\/2 đơn đã đồng bộ/);
 await el('#sapoSync .retry-sync').click();await el('#sapoSync .sync-status').getByText(/Đang đối/).waitFor({state:'hidden'});
 await el('#handed').check();await el('#send').click();await el('#status .track').waitFor();
 assert.match(await el('#status').innerText(),/1\/2 đơn/);
 await el('.toggle').click();assert.equal(await el('.sync-panel').count(),1);
 await el('.retry-sync').click();await page.getByText(/Sapo đã đồng bộ 2\/2/).waitFor();
 assert.equal(calls.filter(c=>c.op==='syncSapo').length,2);
 assert.deepEqual(calls.at(-1),{op:'syncSapo',proof:{test:true},confirm:'syncSapo',tracking,binding});
 mode='manual';handed=false;progress=null;
 await el('#refresh').click();await el('.pack').click();await el('#everything').check();await el('.preview').click();await el('#syncCheck').waitFor();
 assert.ok(await el('#sapoSync .retry-sync').isDisabled());
 assert.equal(calls.filter(c=>c.op==='syncSapo').length,2);
 await el('#syncCheck').check();await el('#sapoSync .retry-sync').click();
 await el('#sapoSync strong').getByText(/1\/2 đơn/).waitFor();
 assert.equal(calls.filter(c=>c.op==='syncSapo').length,3);
 await el('#close').click();
 mode='stack';booked=false;
 await el('#refresh').click();await el('.pack').click();await el('#everything').check();await el('.preview').click();await el('#confirmStack').waitFor();
 assert.ok(await el('#quote').isHidden());
 await el('#confirmStack').check();await el('#verified').check();await el('#quote').click();
 await el('#book').waitFor();assert.equal(calls.at(-1).confirmStack,true);
 await el('#confirmStack').uncheck();await el('#confirmStack').check();
 assert.ok(await el('#book').isHidden());assert.ok(await el('#quote').isDisabled());
 assert.equal(calls.filter(c=>c.action==='book').length,1);assert.deepEqual(errors,[])
});

require('node:test').test('Live buyer history, sealed parcel resume, pending label and shared tracking for each Stack order',async()=>{
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 try{
  const p=await browser.newPage({viewport:{width:1366,height:900}});
  p.setDefaultTimeout(4500);
  const errors=[],calls=[],now=1798290000,customer='2001',binding='a'.repeat(32);
  const tracking='SPXVNTEST001',carrier='SPX Express',ids=['o1201','h1202','h1203','h1204'],resumeToken='c'.repeat(32);
  const label='Khách mẫu · •••• 0000';
  const lines=['Thẻ lẻ Kevin De Bruyne · Mystic Nights','1 Box DAKA Top Audience 2026','Toploader 35PT · 25 cái/gói','SCM SLABAY BOX 2025/26','Thẻ lẻ Topps Chrome'];
  const order=(n,name)=>({id:'o'+n,number:'#'+n,label,customer,created:now-60*n,kind:n===1201?'ship':'stack',paid:true,
   lines:[{name,quantity:n===1201?3:1}],...(n===1201?{state:'ready'}:{state:'held',stackId:'h'+n,canPack:true})});
  const rows=lines.slice(0,4).map((line,i)=>order(1201+i,line));
  const older={...order(1190,lines[4]),tracking:'SPXVNTEST098',carrier,deliveryStage:'delivered',state:'sent'};
  const foreign={...order(1288,'Phụ kiện'),customer:'2002',label:'Tài khoản mẫu · •••• 9999',draft:true};
  const historical={...order(1105,'Thẻ cũ'),state:'sent',tracking:'',customer:'2002',label:foreign.label};
  let stage='new',synced=1,limited=false,revoked=false;
  const sync=()=>({synced,pending:4-synced,total:4,review:0,items:rows.map((r,i)=>({order:r.number,state:i<synced?'synced':'pending'}))});
  const booked=()=>({binding,tracking,carrier,sync:sync()});
  const parcel=()=>({binding,recipient:{address:'Kho thử nghiệm, Hà Nội',name:'Khách mẫu',phone:'0000000000'},
   lines:rows.flatMap(r=>r.lines),lineOrders:rows.flatMap(r=>r.lines.map(()=>r.number)),
   orders:rows.map(r=>r.number),includedStack:rows.slice(1).map(r=>r.number),
   anchorId:'1201',anchor:'#1201',goodsValue:460000,shippingPaid:20000,weightGrams:350,extraCount:3,cod:0,
   ...(stage==='pending'?{spxPending:true,resumeToken}:booked())});
  p.on('pageerror',e=>errors.push(e.message));
  await p.route('**/*',async route=>{
   const req=route.request(),url=new URL(req.url()),headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST, OPTIONS'};
   if(req.method()==='OPTIONS')return route.fulfill({headers,status:204});
   if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><style>body{margin:0}'+read('bid.css')+'</style><section id="scm-live"><div class="sl-wrap"><div id="host"></div></div></section><script type="module">import {mount} from "/s.js"; mount(document.querySelector("#host"),async force=>({test:force}))</script>'});
   if(url.pathname==='/s.js')return route.fulfill({contentType:'text/javascript',body:read('shipping.js').replace('__SHIPPING_CSS__',()=>JSON.stringify(read('shipping.css')))});
   if(url.pathname!=='/scm/auction/shipping')return route.abort();
   const d=req.postDataJSON(),ok=json=>route.fulfill({headers,json});
   calls.push(d);
   if(revoked)return ok({error:'forbidden'});
   if(d.op==='queue'){
    const updated=rows.map(r=>({...r,...(stage==='sent'?{...booked(),state:'sent',deliveryStage:'transit'}:stage==='booked'?{...booked(),booked:true,resumeIds:ids}:stage==='pending'?{binding:resumeToken,bookingPending:true,resumeIds:ids}:{})}));
    if(d.customer&&d.customer!==customer)return ok({live:true,manualStack:true,now,page:1,rows:[foreign,historical]});
    return ok({now,page:1,more:true,live:true,manualStack:true,limited,rows:d.customer?(limited?updated.slice(0,1):[...updated,older]):[...updated,foreign,historical]})
   }
   if(d.op==='preview'){
    if(stage==='new')stage='pending';
    return ok(parcel())
   }
   if(d.op==='progress')return ok({...booked(),sent:false,pending:false});
   if(d.op==='send'){stage='sent';return ok({...booked(),saved:true})}
   return ok({error:'invalid'})
  });
  const el=s=>p.locator(s);
  const visible=()=>p.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
  const view=async(name,mobile=false)=>{
   const width=mobile?390:1366,height=mobile?844:900;
   await p.setViewportSize({width,height});
   assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   assert(await el('main').evaluate(e=>e.scrollWidth<=e.clientWidth+1));
   if(await el('dialog').isVisible())assert(await el('dialog').evaluate(e=>e.scrollWidth<=e.clientWidth+1));
   if(process.env.SCM_SHIP_SHOTS)await p.screenshot({path:process.env.SCM_SHIP_SHOTS+'/'+name+'.png',fullPage:!await el('dialog').isVisible()});
  };
  await p.goto('https://scmhobbystore.com/');
  await el('[data-tab=missing]').click();
  assert.match(await el('#total').innerText(),/1 khách · 1 đơn thiếu mã/);
  assert.equal(await el('.summary .pack').count(),0);
  await el('.toggle').click();
  await el('.item .sync-help').waitFor();
  assert.equal(await el('.item .sync-help a').getAttribute('href'),'https://scmgroup.mysapo.net/admin/orders/1105');
  assert.equal(await el('.item.selectable,.resume,.pack,.preview,.retry-sync').count(),0);
  assert.equal(calls.filter(d=>d.op!=='queue').length,0);
  await el('[data-tab=all]').click();
  await el('article').filter({hasText:'Khách mẫu'}).locator('.toggle').click();
  await el('[data-bucket=stackSent]').waitFor();
  assert.match(await el('.expanded .stack-count').innerText(),/3 chưa gửi.*1 đã gửi/);
  assert.match(await el('[data-bucket=stackSent]').innerText(),/Đã giao cho khách/);
  assert.deepEqual(calls.filter(d=>d.customer).at(-1),{proof:{test:true},customer,op:'queue'});
  await el('#everything').check();
  assert.match(await el('.preview').innerText(),/4 đơn · 6 món · 1 kiện/);
  await view('live-desktop');
  await view('live-mobile',true);
  limited=true;
  await visible();
  await el('.history-status').filter({hasText:'Chưa tải đủ'}).waitFor();
  assert.equal(await el('.item.selectable input:checked').count(),4);
  assert.equal(await el('[data-bucket=stackSent]').count(),1);
  limited=false;
  await el('.preview').click();
  await el('.progress-note').filter({hasText:'Tự kiểm tra'}).waitFor();
  assert.deepEqual(calls.filter(d=>d.op==='preview')[0].ids,ids);
  await el('#close').click();
  await el('.item .resume').click();
  await el('.progress-note').filter({hasText:'Tự kiểm tra'}).waitFor();
  assert.equal(calls.filter(d=>d.op==='preview').at(-1).binding,resumeToken);
  stage='booked';await visible();
  await el('#handed').waitFor();
  assert.match(await el('dialog .sync-panel').innerText(),/1\/4/);
  assert.deepEqual(await el('.packing .line-order').allTextContents(),rows.map(r=>r.number));
  await view('live-label-mobile',true);
  await view('live-label');
  await el('#close').click();
  await el('.item .booked').first().waitFor();
  await el('.item .resume').waitFor();
  assert.equal(await el('.item.selectable').count(),0);
  assert.equal(await el('.item .booked').count(),4);
  await el('#query').fill('https://spx.vn/track?SPXVNTEST001');
  assert.equal(await el('#query').inputValue(),tracking);
  await el('.summary .resume').click();
  await el('#handed').check();
  assert.deepEqual(calls.filter(d=>d.op==='preview').slice(2),[1,2].map(()=>({proof:{test:true},op:'preview',ids,binding})));
  assert.equal(calls.filter(d=>d.op==='send').length,0);
  synced=4;await visible();
  await el('dialog .sync-panel').filter({hasText:'4/4'}).waitFor();
  assert(await el('#handed').isChecked());
  await el('#send').click();
  await el('#status.good a.track').waitFor();
  assert.deepEqual(calls.filter(d=>d.op==='send'),[{proof:{test:true},op:'send',ids,binding,confirm:'send',tracking,carrier,syncSapo:true}]);
  assert.equal(await el('#query').inputValue(),tracking);
  await el('.toggle').click();
  await el('[data-bucket=stackSent]').waitFor();
  // The latest parcel is part of the queue, but the older delivery is
  // loaded by the separate buyer history request after expanding.
  await el('.history-status').filter({hasText:'Đã tải lịch sử'}).waitFor();
  assert.equal(await el('.item a.track[href="https://spx.vn/track?SPXVNTEST001"]').count(),4);
  assert.equal(await el('.item .transit').count(),4);
  assert.equal(await el('.item .delivered').count(),1);
  assert.equal(await el('.item.selectable input').count(),0);
  await view('live-sent');
  await el('#query').fill('2002');
  await el('.toggle').click();
  await el('.details').filter({hasText:'Nhân viên khác'}).waitFor();
  assert.equal(await el('.resume,.pack,.preview').count(),0);
  revoked=true;await visible();
  await el('#work').waitFor({state:'hidden'});
  assert.equal(await el('#list').innerHTML(),'');
  assert.equal(await el('#query').inputValue(),'');
  assert.deepEqual(errors,[])
 }finally{await browser.close()}
});

require('node:test').test('Mixed shipping is opt-in per Stack receipt, even after polling and legacy draft recovery',async t=>{
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width:390,height:850}});
 page.setDefaultTimeout(5000);
 const now=1798290000,customer='51',binding='d'.repeat(32),errors=[],previews=[];
 const row=(id,n)=>({id,customer,created:now,number:'#'+n,lines:[{name:'Món '+id,quantity:1}],
  ...(id.startsWith('k')?{state:'held',kind:'stack',canPack:true,stackId:'h'+n}:
   {state:'ready',kind:id.startsWith('o')?'ship':'stack'})});
 const rows=[row('o10',10),row('k11a',11),row('k11b',11),row('k12',12),row('s'+'c'.repeat(32),13)];
 let mode='legacy-api';
 const el=s=>page.locator(s),checked=()=>el('.item input:checked').evaluateAll(els=>els.map(e=>e.value).sort());
 const refresh=()=>page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',async route=>{
  const req=route.request(),url=new URL(req.url()),headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST, OPTIONS'};
  if(req.method()==='OPTIONS')return route.fulfill({headers,status:204});
  if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><main id="host"></main><script type="module">import {mount} from "/s.js"; mount(document.querySelector("#host"),async force=>({test:force}))</script>'});
  if(url.pathname==='/s.js')return route.fulfill({contentType:'text/javascript',body:read('shipping.js').replace('__SHIPPING_CSS__',()=>JSON.stringify(read('shipping.css')))});
  if(url.pathname!=='/scm/auction/shipping')return route.abort();
  const data=req.postDataJSON(),ok=json=>route.fulfill({headers,json});
  if(data.op==='queue')return ok({now,rows,page:1,live:true,...(mode==='legacy-api'?{}:{manualStack:true})});
  if(data.op!=='preview')return ok({error:'invalid'});
  if(data.manualStack!==true)return ok({error:'manual_stack_required'});
  previews.push(data.ids);
  if(mode==='legacy-draft')return ok({error:'reselect_stack'});
  const picked=rows.filter(r=>data.ids.includes(r.stackId||r.id)||mode==='unexpected'&&r.id==='k12');
  return ok({binding,recipient:{name:'Thử nghiệm',address:'Hà Nội',phone:'0000000000'},
   orders:[...new Set(picked.map(r=>r.number))],lines:picked.flatMap(r=>r.lines),cod:0})
 });
 await page.goto('https://scmhobbystore.com/');
 await el('.pack').filter({hasText:'Chọn đơn'}).click();
 assert.deepEqual(await checked(),['o10']);
 assert.deepEqual(previews,[]);
 await el('.preview').click();await el('.details .error').filter({hasText:'SCM đang cập nhật'}).waitFor();
 assert.deepEqual(previews,[]);
 mode='unexpected';
 rows.push(row('k14',14));await refresh();await el('[value="k14"]').waitFor();
 assert.deepEqual(await checked(),['o10']);
 await el('.preview').click();await el('.details .error').filter({hasText:'Đơn đã thay đổi'}).waitFor();
 assert.deepEqual(previews.at(-1),['o10']);assert.equal(await el('dialog[open]').count(),0);
 mode='ok';
 await el('.preview').click();await el('#close').click();
 assert.deepEqual(previews.at(-1),['o10']);
 await el('[value^="s"]').check();await el('.preview').click();await el('#close').click();
 assert.deepEqual(previews.at(-1),['o10','s'+'c'.repeat(32)]);
 await el('[value^="s"]').uncheck();
 await el('[value="k11a"]').check();
 assert.deepEqual(await checked(),['k11a','k11b','o10']);
 assert.match(await el('.preview').textContent(),/2 đơn · 3 món/);
 await el('[value="k11b"]').uncheck();assert.deepEqual(await checked(),['o10']);
 await el('[value="k11a"]').check();
 rows.push(row('k11c',11));await refresh();await el('[value="k11c"]').waitFor();
 assert.deepEqual(await checked(),['o10']);
 await el('[value="k11c"]').check();await el('.preview').click();await el('#close').click();
 assert.deepEqual(previews.at(-1),['o10','h11']);
 mode='legacy-draft';
 await el('.preview').click();await el('.reselect').click();
 await el('main[aria-busy="false"]').waitFor();
 assert.deepEqual(await checked(),[]);
 assert.ok(await el('.preview').isDisabled());assert.deepEqual(errors,[])
});
