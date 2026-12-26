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
 assert.equal(await p.locator('.item').count(),5);
 await p.locator('#everything').check();
 assert.equal(await p.locator('.item input:checked').count(),2);
 await p.locator('.preview').click();
 await visible('dialog');
 assert.equal(await p.locator('dialog .action').getAttribute('href'),'https://scmgroup.mysapo.net/admin/orders/12345#scm-ship-spx');
 assert.deepEqual(calls.at(-1).ids,['r9010','o9011']);
 assert.ok((await p.locator('dialog').innerText()).includes('0901234567'));
 await p.locator('#close').click();
 assert.ok(!(await p.locator('main').innerText()).includes('0901234567'));
 await p.setViewportSize({width:375,height:810});
 mode='mismatch';await p.locator('.preview').click();await p.getByText(/Khác thông tin/).waitFor();mode='ok';
 await p.locator('.toggle').click();
 await p.locator('.pack').click();await visible('dialog');
 assert.equal(await p.locator('dialog .action').getAttribute('href'),'https://scmgroup.mysapo.net/admin/orders/12345#scm-ship-spx');
 assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await p.locator('#tracking').fill('SPXABC10000');assert.ok(!(await p.locator('#send').isEnabled()));
 await p.locator('#handed').check();await p.locator('#send').click();
 await p.getByText(/Đã ghi nhận vận đơn/).waitFor();assert.equal(calls.filter(x=>x.op==='send').length,1);assert.deepEqual(calls.find(x=>x.op==='send'),{op:'send',ids:['r9010','o9011'],confirm:'send',tracking:'SPXABC10000',carrier:'SPX Express',binding:'12345',proof:{test:true}});
 await p.locator('#query').fill('');await p.locator('.pack').click();await visible('dialog');
 assert.equal(await p.locator('dialog .action').getAttribute('href'),'https://scmgroup.mysapo.net/admin/orders/12345#scm-ship-spx');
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
