/* Only a simulated storefront and simulated owner API. No real session. */
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright');
const read=ext=>fs.readFileSync(path.join(__dirname,'../desk.'+ext),'utf8');
const desk=read('js').replace('__SCM_CSS__',()=>JSON.stringify(read('css')));
const id='SCM-123ABC456EDF', now=Date.parse('2026-12-23T11:46:00+07:00')/1000;
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{if(browser)await browser.close()});
async function detail(t,props={},live=true){
 const page=await browser.newPage({viewport:{width:375,height:840}});
 const item={id,rev:5,title:'daka barca',description:'test',phase:'draft',status:'draft',opening:1000,
   participants:0,bids:0,step:1000,price:1000,photos:['a'.repeat(64)],proxy:true,start:now-60,stop:now+86340,...props};
 const errors=[],writes=[];
 page.setDefaultTimeout(4500);
 page.on('pageerror',e=>errors.push(e.message));
 const headers={'access-control-allow-origin':'*','access-control-allow-methods':'POST, OPTIONS','access-control-allow-headers':'content-type'};
 await page.route('**/*',async r=>{
  const req=r.request(), u=new URL(req.url());
  if(req.method()==='OPTIONS')return r.fulfill({status:204,headers});
  if(u.host==='shop.test'&&u.pathname==='/dau-gia')return r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><div id="root"></div><script type="module">import {mount} from "/desk.js";mount(document.querySelector("#root"),async()=>({demo:true}));</script>'});
  if(u.host==='shop.test'&&u.pathname==='/desk.js')return r.fulfill({contentType:'application/javascript',body:desk});
  if(u.pathname!=='/scm/auction/desk'){errors.push(u.pathname);return r.abort()}
  const d=req.postDataJSON(),ok=json=>r.fulfill({headers,json});
  if(d.op==='overview')return ok({live,saleMode:true,minimum:1,maximum:1e10,items:[item],review:[],withdrawals:[],now});
  if(d.op==='detail')return ok({item,history:[],bids:[],holds:[],orders:[],now});
  if(d.op==='photo')return ok({image:'/9j/2Q=='});
  writes.push(d);
  if(d.op==='publishNow')Object.assign(item,{phase:'listed',sale:true,status:'open',start:now});
  return ok({id,saved:true})
 });
 t.after(async()=>{await page.close();assert.deepEqual(errors,[])});
 await page.goto('https://shop.test/dau-gia?quan-tri=1&phien='+id);
 await page.getByText('daka barca',{exact:true}).waitFor();
 const button=name=>page.getByRole('button',{name,exact:true});
 return {page,item,writes,button}
}
test('missed start needs explicit live sale confirmation, never changes original close',async t=>{
 const {page,item,writes,button}=await detail(t);
 assert.ok(await button('Mở ngay').isEnabled());
 assert.equal(await button('Lên lịch đấu giá').count(),0);
 await button('Mở ngay').click();
 const dialog=page.getByRole('dialog');
 const message=await dialog.innerText();
 assert.match(message,/bán thật/);assert.match(message,/11:45:00 24\/12\/26/);assert.match(message,/1\.000₫/);
 assert.ok(!message.includes('\\n'));
 await button('Quay lại').click();
 assert.equal(writes.length,0);
 await button('Mở ngay').click();await button('Xác nhận mở bán').click();
 await page.getByText('Đã mở phiên đấu giá.',{exact:true}).waitFor();
 assert.equal(writes.length,1);
 assert.equal(writes[0].op,'publishNow');assert.equal(writes[0].confirm,'publishNow');
 assert.equal(writes[0].rev,5);assert.equal(writes[0].id,id);
 assert.ok(!('start' in writes[0]||'stop' in writes[0]));
 assert.equal(item.stop,now+86340);assert.equal(item.start,now)
});
test('switches from schedule to open on reaching start without submitting',async t=>{
 const {button,writes}=await detail(t,{start:now+2});
 assert.ok(await button('Lên lịch đấu giá').isEnabled());
 await button('Mở ngay').waitFor();assert.ok(await button('Mở ngay').isEnabled());assert.deepEqual(writes,[])
});
test('no start allows immediate opening',async t=>{
 const {button}=await detail(t,{start:null,phase:'preview',status:'preview'});
 assert.ok(await button('Mở ngay').isEnabled())
});
for(const [reason,props,live,marker] of [
 ['expired',{stop:now},true,'Đã qua giờ kết thúc'],['missing end',{stop:null},true,'đặt giờ kết thúc'],
 ['offline',{},false,'Tạm ngừng mở phiên mới'],['missing image',{photos:[]},true,'thêm ít nhất một ảnh']
]){
 test('explains why opening is disabled — '+reason,async t=>{
  const {page,button,writes}=await detail(t,props,live);
  assert.ok(await button('Mở ngay').isDisabled());assert.ok(await page.getByText(marker).isVisible());assert.deepEqual(writes,[])
 })
}
