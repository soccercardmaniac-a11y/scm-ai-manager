const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {chromium}=require('playwright');
const read=name=>fs.readFileSync(__dirname+'/../'+name,'utf8');

test('Shipping filters count receipts and project only matching rows, even after buyer history and refresh',async t=>{
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 t.after(()=>browser.close());
 const p=await browser.newPage({viewport:{width:1366,height:900}});
 p.setDefaultTimeout(4500);
 const now=1798290000,errors=[],requests=[];
 const order=(n,extra={})=>({id:'o'+n,number:'#'+n,customer:'201',label:'Alpha',created:now-n,
  lines:[{name:'Sản phẩm thử '+n,quantity:3}],paid:true,kind:'ship',state:'ready',...extra});
 const tracked=(n,shipmentPhase,extra={})=>order(n,{state:'sent',carrier:'SPX Express',
  tracking:'SPXVNSAMPLE'+n,shipmentPhase,...extra});
 const lots=['k5203a','k5203b'],bundle='s'+'c'.repeat(32);
 // Some orders are locally reserved or already marked sent. The carrier's
 // current stage, not those older flags, determines where they appear.
 const rows=[
  order(5100),
  order(5101,{draft:true,binding:'a'.repeat(32),resumeIds:['o5101']}),
  order(5102,{bookingPending:true,binding:'b'.repeat(32),resumeIds:['o5102']}),
  tracked(5103,'packing',{state:'ready',booked:true,binding:'c'.repeat(32),resumeIds:['o5103']}),
  tracked(5104,'packing'),
  tracked(5105,'transit',{state:'ready',booked:true,binding:'d'.repeat(32),resumeIds:['o5105']}),
  tracked(5106,'transit',{tracking:'SPXVN'+'Z'.repeat(40)}),
  tracked(5107,'delivered',{sync:{total:1,synced:0,pending:1,review:0}}),
  order(5108,{state:'sent',tracking:' '}),
  tracked(5109,'delivered',{state:'ready',draft:true}),
  ...['returning','returned','cancelled','review'].map((stage,i)=>tracked(5110+i,stage,{state:'ready'})),
  // A single Keep Stack request covers three orders. Two other lots belong
  // to ONE order. Counting customers, parcel IDs or queue rows all differ.
  tracked(5201,'delivered',{id:bundle,customer:'202',label:'Beta',kind:'stack',orders:['#5201','#5202','#5204']}),
  ...lots.map(id=>tracked(5203,'transit',{id,customer:'202',label:'Beta',kind:'stack'}))
 ];
 const history=[order(5098),tracked(5099,'delivered')];
 let extend=false;
 p.on('pageerror',e=>errors.push(e.message));
 await p.route('**/*',async route=>{
  const req=route.request(),path=new URL(req.url()).pathname;
  const headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST, OPTIONS'};
  if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(path==='/')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'+
   '<style>body{margin:0}'+read('bid.css')+'</style><section id="scm-live"><div class="sl-wrap"><div id="host"></div></div></section>'+
   '<script type="module">import {mount} from "/s.js";mount(document.querySelector("#host"),async()=>({test:true}))</script>'});
  if(path==='/s.js')return route.fulfill({contentType:'text/javascript',body:read('shipping.js').replace('__SHIPPING_CSS__',()=>JSON.stringify(read('shipping.css')))});
  if(path!=='/scm/auction/shipping'){errors.push(path);return route.abort()}
  const payload=req.postDataJSON();requests.push(payload);
  if(payload.op!=='queue')return route.fulfill({headers,json:{error:'invalid'}});
  const selected=payload.customer?rows.filter(r=>r.customer===payload.customer):rows;
  if(extend&&payload.customer==='201')selected.push(...history);
  return route.fulfill({headers,json:{live:true,manualStack:true,page:1,now:now+requests.length,rows:selected,more:false,limited:false}})
 });
 const el=s=>p.locator(s),tab=key=>el('nav [data-tab="'+key+'"]');
 const card=label=>el('article').filter({hasText:label});
 const counts=async expected=>{
  for(const [key,n] of Object.entries(expected))assert.equal(await tab(key).locator('b').innerText(),String(n),key)
 };
 async function total(customers,orders){
  assert.equal(await el('article').count(),customers);
  assert.deepEqual((await el('#total').innerText()).match(/\d+/g).map(Number),[customers,orders])
 }
 async function fits(){
  assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.deepEqual(await el('main,article,.details,.item').evaluateAll(els=>els.filter(e=>e.scrollWidth>e.clientWidth+1).map(e=>e.className||e.tagName)),[])
 }
 const noCreate='.pack,.preview,.item.selectable,#everything,.recover,#registerCode,#bookDirect';
 async function expand(label,ids,canCreate=false){
  const group=card(label);
  if(!canCreate)assert.equal(await group.locator(noCreate).count(),0);
  // The mock advances its clock after every queue read, so this waits for
  // live customer history to merge without depending on translated copy.
  const stamp=await el('#time').textContent();
  await group.locator('.toggle').click();
  await p.waitForFunction(previous=>document.querySelector('#host').shadowRoot.querySelector('#time').textContent!==previous,stamp);
  assert.deepEqual(await group.locator('.item').evaluateAll(els=>els.map(e=>e.dataset.key).sort()),[...ids].sort());
  if(!canCreate)assert.equal(await group.locator(noCreate).count(),0);
  await fits()
 }
 async function check(key,customers,n,ids){
  await tab(key).click();
  assert.equal(await tab(key).getAttribute('aria-pressed'),'true');
  await total(customers,n);
  const numbers=(await card('Alpha').locator('.orders').innerText()).match(/#\d+/g)||[];
  assert.deepEqual(numbers.sort(),ids.map(id=>'#'+id.slice(1)).sort(),key);
  await expand('Alpha',ids,key==='ready')
 }
 await p.goto('https://scmhobbystore.com/');
 await tab('all').waitFor();
 await total(2,18);
 await counts({all:18,ready:1,draft:2,packing:2,sent:3,delivered:5,stack:4,missing:1,sync:1,returns:3,review:1});
 await expand('Alpha',rows.filter(r=>r.customer==='201').map(r=>r.id),true);
 // All exception stages remain visible but cannot create a second label.
 for(let n=5110;n<=5113;n++)assert.equal(await el('.item[data-key=o'+n+'] input').count(),0);
 await check('ready',1,1,['o5100']);
 await el('#everything').check();
 assert.deepEqual(await el('.item input:checked').evaluateAll(els=>els.map(e=>e.value)),['o5100']);
 await check('draft',1,2,['o5101','o5102']);
 await check('packing',1,2,['o5103','o5104']);
 const stage=()=>el('.item[data-key=o5104] .meta .pill:not(.paid)').allTextContents();
 const before=await stage();
 assert.deepEqual(before,['Đang soạn']);
 await card('Alpha').locator('.all-orders').click();
 assert.equal(await tab('all').getAttribute('aria-pressed'),'true');
 assert.equal(await card('Alpha').locator('.item').count(),14);
 assert.equal(await card('Alpha').locator('.item input:checked').count(),0);
 await check('missing',1,1,['o5108']);
 assert.equal(await el('.item .track,.item .resume,.retry-sync').count(),0);
 await check('sync',1,1,['o5107']);
 await check('returns',1,3,['o5110','o5111','o5112']);
 await check('review',1,1,['o5113']);
 await p.setViewportSize({width:320,height:740});
 await check('sent',2,3,['o5105','o5106']);
 await expand('Beta',lots);
 await check('delivered',2,5,['o5107','o5109']);
 await expand('Beta',[bundle]);
 await tab('stack').click();await total(1,4);await expand('Beta',[bundle,...lots]);
 await p.setViewportSize({width:390,height:844});
 await tab('packing').click();
 Object.assign(rows.find(r=>r.id==='o5104'),{shipmentPhase:'transit'});
 Object.assign(rows.find(r=>r.id==='o5107').sync,{synced:1,pending:0});
 await el('#refresh').click();
 await tab('sent').locator('b').filter({hasText:/^4$/}).waitFor();
 await counts({all:18,packing:1,sent:4,delivered:5,sync:0});
 await total(1,1);await expand('Alpha',['o5103']);
 await check('sent',2,4,['o5104','o5105','o5106']);
 const after=await stage();
 assert.deepEqual(after,['Đang vận chuyển']);
 extend=true;
 await tab('delivered').click();
 await expand('Alpha',['o5099','o5107','o5109']);
 await total(2,6);await counts({all:20,ready:2,sent:4,delivered:6});
 assert.equal(requests.some(r=>r.op!=='queue'),false);
 assert.deepEqual(errors,[])
});
