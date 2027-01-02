// Browser regression for the shipping queue. No live accounts or carrier calls.
const fs=require('node:fs'),test=require('node:test'),assert=require('node:assert/strict');
const {chromium}=require('playwright');
const read=name=>fs.readFileSync(__dirname+'/../shipping.'+name,'utf8');
const bundle=read('js').replace('__SHIPPING_CSS__',()=>JSON.stringify(read('css')));
const ticket=n=>'s'+n.toString(16).padStart(32,'0');
const row=(n,state,extra={})=>({id:ticket(n),customer:'101',label:'Khách mẫu',created:1798860000+n,number:'#'+n,
 kind:'stack',state,paid:state!=='unpaid',lines:[{name:'Thẻ '+n,quantity:1}],...extra});
const requested=[row(1,'ready',{orders:['#1','#2'],lines:[{name:'Thẻ mẫu',quantity:2}]}),row(3,'unpaid'),row(4,'waiting'),row(5,'review'),
 row(6,'ready',{draft:true}),row(7,'ready',{bookingPending:true}),
 row(8,'ready',{booked:true,tracking:'SPX123456',shipmentPhase:'packing'})];
const others=[row(9,'held',{id:'k'+'c'.repeat(32),canPack:true,stackId:'h9'}),
 row(10,'ready',{id:'o10',kind:'ship'}),row(11,'review',{id:'o11'}),row(12,'pickup'),row(13,'collected'),
 row(14,'sent'),row(15,'sent',{tracking:'SPX0015',shipmentPhase:'review'}),
 ...['transit','delivered','returning','returned','cancelled'].map((shipmentPhase,i)=>row(16+i,'ready',{shipmentPhase,lastMile:i===0,tracking:'SPX900'+i})),
 row(21,'orderRefunded'),row(22,'orderCancelled'),row(23,'held',{draft:true,id:'k'+'b'.repeat(32)}),
 row(24,'unpaid',{id:'o24'}),row(25,'ready',{kind:'ship',customer:'102',id:'o25',label:'Khách khác'})];
for(const width of [1280,375])test('Keep Stack requests · '+width,async t=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined});
 t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width,height:900}});
 page.setDefaultTimeout(4000);
 const errors=[],calls=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',route=>route.abort());
 await page.setContent('<meta charset="utf-8"><div id="app"></div>');
 const setRows=rows=>page.evaluate(v=>{window.fixture=v},rows);
 await setRows([...others,...requested]);
 await page.exposeFunction('capture',op=>calls.push(op));
 await page.evaluate(async src=>{
  window.fetch=async(_,opts)=>{
   const req=JSON.parse(opts.body);
   await window.capture(req.op);
   if(req.op!=='queue')throw Error('unexpected action');
   return {ok:true,json:async()=>({live:true,manualStack:true,now:1798861120,page:1,more:false,
    rows:window.fixture.filter(r=>!req.customer||req.customer===r.customer)})}
  };
  const mod=await import(URL.createObjectURL(new Blob([src],{type:'text/javascript'})));
  await mod.mount(document.querySelector('#app'),async()=>'test')
 },bundle);
 const el=s=>page.locator(s),filter=el('[data-tab=stackRequest]');
 const n=async()=>el('[data-tab=stackRequest] b').innerText();
 assert.equal(await n(),'8 đơn');
 assert.equal(await el('.request-flag').count(),1);
 await el('article:has(.request-flag) .toggle').click();
 await el('.history-status').filter({hasText:'Đã tải'}).waitFor();
 assert.equal(await el('.bucket').first().getAttribute('data-bucket'),'stackRequest');
 assert.equal(await el('[data-bucket=stackRequest] .item').count(),7);
 assert.equal(await el('[data-bucket=stackOpen] [data-key^=k]').count(),2);
 assert.equal(await el('.item').count(),requested.length+others.length-1);
 assert.equal(await el('.item .row-tools').filter({hasText:'Đang giao hàng'}).count(),1);
 await filter.click();
 assert.equal(await el('#total').innerText(),'1 khách · 8 đơn');
 await el('.toggle').click();
 await el('.history-status').filter({hasText:'Đã tải'}).waitFor();
 assert.deepEqual((await el('.item').evaluateAll(els=>els.map(e=>e.dataset.key))).sort(),requested.map(x=>x.id).sort());
 assert.equal(await el('.item .unpaid').count(),1);
 await el('#everything').check();
 assert.deepEqual(await el('.item input:checked').evaluateAll(ins=>ins.map(i=>i.value)),[ticket(1)]);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
 if(process.env.PREVIEW)await page.screenshot({path:process.env.PREVIEW+width+'.png'});
 await el('.all-orders').click();
 assert.equal(await el('.item input:checked').count(),0);
 await filter.click();
 await el('#query').fill('#25');
 assert.equal(await n(),'0 đơn');
 await el('#query').fill('');
 assert.equal(await n(),'8 đơn');
 // The complete page now has a handed-off ticket and a released warehouse lot
 // instead of the earlier customer history. Neither belongs in this filter.
 const released=row(3,'held',{id:'k'+'d'.repeat(32),canPack:true,stackId:'h3'});
 await setRows([...others,released,row(1,'sent',{orders:['#1','#2'],tracking:'SPX123456',shipmentPhase:'transit'})]);
 await el('#refresh').click();
 await el('.empty').waitFor();
 assert.equal(await n(),'0 đơn');
 await el('[data-tab=held]').click();
 await el('.toggle').click();
 await el('.history-status').filter({hasText:'Đã tải'}).waitFor();
 assert.equal(await el('.item').count(),2);
 assert.equal(await el('[data-key="'+released.id+'"]').count(),1);
 assert.equal(await el('.request-flag').count(),0);
 assert.deepEqual(errors,[]);
 assert(calls.every(op=>op==='queue'));
});
