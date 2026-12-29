/* Synthetic owner session only. All HTTP traffic is intercepted. */
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),{chromium}=require('playwright');
const read=name=>fs.readFileSync(__dirname+'/../'+name,'utf8');
const headers={'access-control-allow-origin':'https://shop.test','access-control-allow-methods':'POST,OPTIONS','access-control-allow-headers':'content-type'};

const single={name:'Kho A <img src=x>',id:'9007199254740993',kind:'single'};
const supplies={name:'Phụ kiện',id:'234',kind:'supplies'};
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{await browser?.close()});
async function desk(t,opts={}){
 const page=await browser.newPage({viewport:{width:360,height:760},isMobile:true,timezoneId:'America/Los_Angeles'});
 page.setDefaultTimeout(4000);
 const calls=[],errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 t.after(async()=>{await page.close();assert.deepEqual(errors,[])});
 const overview={items:[],now:1798550700,withdrawals:[],review:[],saleMode:true,live:true,assignablePartners:[supplies,single],...opts.overview};
 await page.route('**/*',route=>{
  const req=route.request(),url=new URL(req.url());
  const json=body=>route.fulfill({headers,json:body});
  if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/dau-gia')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><div id="host"></div><script type="module">import {mount} from "/desk.js"; mount(document.querySelector("#host"),async force=>({fresh:force}))</script>'});
  if(url.pathname==='/desk.js')return route.fulfill({contentType:'text/javascript',body:read('desk.js').replace('__SCM_CSS__',()=>JSON.stringify(read('desk.css')))});
  if(url.pathname==='/scm/auction/desk'){
   const body=req.postDataJSON();calls.push(body);
   const {op}=body;
   if(op==='overview')return json(overview);
   if(op==='previewSlabs')return json({partnerId:single.id,partnerName:single.name,token:'signed',
    rows:[0,1].map(n=>({id:'Lot'+n,title:'Slab '+n,stockCode:'SKU'+n})),
    skipped:[{id:'Old1',title:'Slab 3',reason:'Đang đối soát <svg id="x">'}],...opts.preview});
   if(op==='publishSlabs')return json({saved:true,id:'New1',ids:['New1','New2']})
  }
  errors.push(req.method()+' '+url.pathname);return route.abort()
 });
 await page.goto('https://shop.test/dau-gia?quan-tri=1');
 await page.locator('main:not([inert]) nav').waitFor();
 const button=name=>page.getByRole('button',{name,exact:true});
 const open=button('Chuyển slab sang Mua ngay'),preview=button('Xem trước danh sách'),dialog=page.getByRole('dialog');
 if(overview.saleMode)await open.click();
 const select=page.locator('#seller');
 if(overview.saleMode&&overview.assignablePartners.includes(single))await select.selectOption(single.id);
 return {page,calls,open,select,preview,dialog,button}
}
test('Single partner only, explicit consent, hidden drafts without pricing and signed request',async t=>{
 const {page,calls,select,preview,dialog,button}=await desk(t);
 assert.equal(await select.locator('option').count(),2);
 assert.equal(await select.locator('option[value="234"]').count(),0);
 assert.equal(await page.locator('input[type=datetime-local],input[type=number]').count(),0);
 await preview.click();await dialog.waitFor();
 assert.deepEqual(calls.at(-1),{op:'previewSlabs',proof:{fresh:true},partnerId:single.id});
 const summary=await dialog.innerText();
 for(const text of ['Slab 0','SKU0','Slab 1','SKU1','Không mở phiên đấu giá mới','chưa có giá','Bỏ qua 1 slab','Slab 3','Đang đối soát',single.name,single.id,'Không cấm người chơi'])assert.ok(summary.includes(text),text);
 assert.equal(await dialog.locator('img,#x').count(),0);
 assert.ok(await dialog.evaluate(el=>el.scrollWidth<=el.clientWidth));
 await button('Tạo 2 bản nháp').click();
 assert.equal(calls.at(-1).op,'previewSlabs');
 await button('Quay lại').click();
 await preview.click();await dialog.getByRole('checkbox').check();await button('Tạo 2 bản nháp').click();
 await page.getByText('Đã tạo 2 bản nháp Mua ngay').waitFor();
 const writes=calls.filter(c=>c.op==='publishSlabs');
 assert.equal(writes.length,1);
 const {key,...args}=writes[0];
 assert.ok(key);
 assert.deepEqual(args,{op:'publishSlabs',proof:{fresh:true},partnerId:single.id,confirm:'publishSlabs',token:'signed',noBan:true,checkedPayment:true});
 assert.equal(calls.at(-1).op,'publishSlabs')
});
test('No candidate shows only excluded slabs and no write action',async t=>{
 const {page,preview,calls,dialog}=await desk(t,{overview:{live:false},preview:{rows:[],token:''}});
 await preview.click();await dialog.waitFor();
 assert.match(await dialog.innerText(),/Không có slab đủ điều kiện/);
 assert.equal(await dialog.getByRole('checkbox').count(),0);
 assert.equal(await dialog.locator('[type=submit]').count(),0);
 assert.equal(calls.at(-1).op,'previewSlabs')
});
test('A stale seller preview never opens confirmation',async t=>{
 const {page,preview,calls,dialog}=await desk(t,{preview:{partnerId:supplies.id}});
 await preview.click();await page.locator('#notice.bad').waitFor();
 assert.ok(await dialog.isHidden());assert.equal(calls.at(-1).op,'previewSlabs')
});
test('No active single partner offers a link to manage accounts',async t=>{
 const {page,preview}=await desk(t,{overview:{assignablePartners:[supplies]}});
 await page.getByText('Chưa có đối tác Thẻ lẻ').waitFor();
 assert.ok(await preview.isHidden());
 assert.equal(await page.getByRole('link',{name:'Quản lý đối tác'}).getAttribute('href'),'/dau-gia?doi-tac=1')
});
test('No batch action in non-sale mode',async t=>{
 const {open}=await desk(t,{overview:{saleMode:false}});
 assert.ok(await open.isHidden())
});
