/* Exercise the actual cart, Keep Stack, dispatch and owner screens with offline receipts. */
const {test,before,after}=require('node:test'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),fs=require('node:fs');
const read=name=>fs.readFileSync(__dirname+'/../'+name,'utf8');
const id='SCM-001122334455',now=1780000012;
const headers={'access-control-allow-origin':'https://shop.test','access-control-allow-methods':'POST,OPTIONS','access-control-allow-headers':'content-type'};
const controls=[
 {tracking:'VN/987-1',carrier:'Shopee Xpress'},
 {tracking:'SPX0001',carrier:''},
 {tracking:'SPX0002',carrier:'Viettel Post'},
 {tracking:'SPX00&redirect=bad',carrier:'SPX'},
 {tracking:'<img src=x>',carrier:'SPX'},
 {tracking:'SCM12345',carrier:''}
].map(row=>({...row,state:'sent',trackingUrl:'https://bad.invalid/'}));
const expected=['VN/987-1','SPX0001'];
const lot={id,sale:true,winner:true,status:'paid',checkoutStatus:'paid',paid:true,price:20000,fulfillment:'ship',
 title:'Đơn thử',end:now-300,deadline:now-1,start:now-500,stop:now-300,phase:'listed',photos:[],leader:'22',orderId:'501'};
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{await browser?.close()});
async function screen(t,view,data){
 const p=await browser.newPage({viewport:{width:375,height:760}}),errors=[];
 p.setDefaultTimeout(5000);
 p.on('pageerror',e=>errors.push(e.message));
 t.after(async()=>{await p.close();assert.deepEqual(errors,[])});
 const mod=view==='cart'?'wins':view==='desk'?'desk':'partner';
 const host=view==='cart'?'<section id="scm-wins" data-account="22"><div id="sw-list"></div></section><script src="/wins.js"></script>':
  '<div id="host"></div><script type="module">import {mount} from "/'+mod+'.js";mount(document.querySelector("#host"),async()=>({test:true}))</script>';
 await p.route('**/*',r=>{
  const req=r.request(),url=new URL(req.url()),json=value=>r.fulfill({headers,json:value});
  if(req.method()==='OPTIONS')return r.fulfill({status:204,headers});
  if(url.pathname==='/')return r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8">'+host});
  if(url.pathname==='/'+mod+'.js')return r.fulfill({contentType:'text/javascript',body:read(mod+'.js').replace(/__(SCM|PARTNER)_CSS__/,()=>JSON.stringify(read(mod+'.css')))});
  if(url.pathname==='/dau-gia')return r.fulfill({contentType:'text/html',body:'<template id="sl-proof">22.'+url.searchParams.get('page')+'.'+'a'.repeat(64)+'</template>'});
  if(url.pathname.startsWith('/scm/auction/')){
   switch(req.postDataJSON().op){
    case 'challenge':return json({challenge:'b'.repeat(48),pages:[100000001,500000002]});
    case 'view':return json(data);
    case 'myStack':return json(data);
    case 'overview':return json({items:[data],now,live:true,saleMode:true,withdrawals:[],review:[]});
    case 'detail':return json({item:data,bids:[],orders:[],history:[],now})
   }
  }
  errors.push(url.pathname);return r.abort()
 });
 await p.goto('https://shop.test/?'+(view==='desk'?'phien='+id:view==='stack'?'kho=1':'doi-tac=1'));
 return p
}
async function links(p,values){
 const anchors=p.locator('a[target="_blank"]');
 await anchors.first().waitFor();
 assert.deepEqual(await anchors.allTextContents(),values);
 for(let i=0;i<values.length;i++){
  const a=anchors.nth(i);
  assert.equal(await a.getAttribute('href'),'https://spx.vn/track?'+encodeURIComponent(values[i]));
  assert.equal(await a.getAttribute('rel'),'noopener noreferrer');
  assert.equal(await a.getAttribute('referrerpolicy'),'no-referrer')
 }
 assert.equal(await p.locator('img,[href*="bad.invalid"]').count(),0)
}
test('Paid wins show only safe bare SPX queries on dispatched stack and immediate shipments',async t=>{
 const lots=controls.map((c,i)=>({...lot,id:'SCM-'+String(i+1).padStart(12,'0'),deliveryStatus:'sent',deliveryTracking:c.tracking,deliveryCarrier:c.carrier}));
 lots.push({...lot,fulfillment:'stack',stackShipment:{tracking:'SPX400',carrier:'SPX',state:'sent'}},
    {...lot,id:'SCM-112233445566',deliveryStatus:'ready',deliveryTracking:'SPX999'});
 const p=await screen(t,'cart',{verified:true,now,lots});
 await links(p,[...expected,'SPX400']);
 assert.ok((await p.locator('#sw-list').innerText()).includes('SPX0002'));
 assert.ok(!(await p.locator('#sw-list').innerText()).includes('SPX999'))
});
test('Keep Stack links are safe for bundled and standalone shipments',async t=>{
 const rows=controls.map((c,i)=>({number:'#'+i,state:'sent',lines:[],ship:{...c,id:String(i+1).repeat(32),count:1,fee:20000,bundled:!i}}));
 await links(await screen(t,'stack',{rows,page:1}),expected)
});
test('Direct dispatch never follows a supplied tracking URL',async t=>{
 const assignments=controls.map((c,i)=>({...c,number:'#'+i,route:'direct',cid:'44'}));
 await links(await screen(t,'owner',{role:'owner',partners:[],staff:[],assignments}),expected)
});
test('Paid auction detail links the code for both immediate and Keep Stack parcels',async t=>{
 for(const shipment of [{deliveryStatus:'sent',deliveryCarrier:'SPX Express',deliveryTracking:'VN/987-1'},
  {fulfillment:'stack',stackShipment:controls[0]}]){
  await links(await screen(t,'desk',{...lot,...shipment}),[expected[0]])
 }
});
test('Owner receipt notes in detail, payment history and Keep Stack distinguish approval from a bank match',async t=>{
 const cases=[
  [{paymentApproval:'owner_confirmed',manualPayment:true,manualMatch:'matched',paymentReferenceTail:'FAKE'},
   /Chủ shop xác nhận đã nhận đủ tiền\. Không có mã tham chiếu ngân hàng\./,/FAKE|Mã giao dịch|Đã khớp Sapo/],
  [{paymentApproval:'owner_discount',paymentDiscount:50000},/duyệt giảm riêng 50\.000₫ cho cả đơn/,/Mã giao dịch/],
  [{manualPayment:true,paymentReferenceTail:'ABC9876',manualMatch:'matched'},/Mã giao dịch ••••9876 · Đã khớp Sapo/,/ABC|Chủ shop xác nhận/]
 ];
 for(const [attributes,expected,absent] of cases){
  const p=await screen(t,'desk',{...lot,...attributes,fulfillment:'stack'});
  const check=async selector=>{
   const txt=await p.locator(selector).innerText();
   assert.match(txt,expected);
   assert.doesNotMatch(txt,absent)
  };
  await check('#sale-outcome');
  await p.locator('[data-act="list"]').click();
  for(const id of ['dues','kept']){
   await p.locator('nav [data-id="'+id+'"]').click();
   await check('#pane table')
  }
 }
});
