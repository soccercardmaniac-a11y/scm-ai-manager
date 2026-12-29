/* Synthetic proof, stock, photos and network only. */
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),{chromium}=require('playwright');
const read=name=>fs.readFileSync(__dirname+'/../'+name,'utf8');
const headers={'access-control-allow-origin':'https://shop.test','access-control-allow-methods':'POST,OPTIONS','access-control-allow-headers':'content-type'};
const proof={fresh:true},owner={role:'owner',partners:[{id:'25',active:true,name:'Kho',kind:'single'},{id:'26',active:true,name:'Kho B',kind:'supplies'},{id:'27',active:false,name:'Kho C',kind:'single'}],staff:[],gradingReady:true,lookupReady:true};
const photo=k=>'/scm/auction/media/SCM-123456ABCDEF/'+k+'.jpg';
const row=(state,k,code='')=>({state,draft:'d'+k,stockCode:'S'+k,title:'Slab '+k+' <b id="hack">',photos:[photo(k+'front'),photo(k+'back')],code,
 card:code?{code,player:'Player <b id="hack">',grade:9,insert:'Refractor',series:'Demo'}:null});
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{await browser?.close()});
async function portal(t,rows,{width=1160,state=owner,error}={}){
 const page=await browser.newPage({viewport:{width,height:790},isMobile:width<800});
 page.setDefaultTimeout(4000);
 const calls=[],errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 t.after(async()=>{await page.close();assert.deepEqual(errors,[])});
 await page.route('**/*',route=>{
  const req=route.request(),url=new URL(req.url()),json=body=>route.fulfill({headers,json:body});
  if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/dau-gia')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><div id="host"></div><script type="module">import {mount} from "/partner.js"; mount(document.querySelector("#host"),async force=>({fresh:force}))</script>'});
  if(url.pathname==='/partner.js')return route.fulfill({contentType:'text/javascript',body:read('partner.js').replace('__PARTNER_CSS__',()=>JSON.stringify(read('partner.css')))});
  if(url.origin==='https://scm-ai-manager.onrender.com'&&url.pathname.startsWith('/scm/auction/media/')){
   if(url.pathname.endsWith('/bad.jpg'))return route.abort();
   return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="860" height="1400"><rect width="860" height="1400" fill="navy"/><rect width="860" height="290" fill="teal"/></svg>'})
  }
  if(url.pathname==='/scm/auction/partner'){
   const body=req.postDataJSON(),{op,id}=body;calls.push(body);
   if(op==='view')return json(state);
   if(op==='orders')return json({orders:[],page:1});
   if(op==='previewGradeStock')return json({id,token:'preview',rows});
   if(op==='syncGradeStock')return json(error?{error}:{saved:true,count:body.items.length,codes:body.items.map(x=>x.code)})
  }
  errors.push(req.method()+' '+req.url());return route.abort()
 });
 await page.goto('https://shop.test/dau-gia?doi-tac=1');
 const button=name=>page.getByRole('button',{name,exact:true}),entry=button('Ghép ảnh Grading');
 await page.locator('main:not([inert]) header').first().waitFor();
 if(state.role==='owner'){
  assert.equal(await entry.count(),1);await entry.click();
  await page.locator('main:not([inert]) #grade-stock').waitFor();
  assert.deepEqual(calls.at(-1),{op:'previewGradeStock',id:'25',proof})
 }
 return {calls,page,button,entry,review:button('Xem lại và ghép ảnh'),publish:button('Xác nhận công khai ảnh'),apply:button('Điền mã để kiểm tra')}
}
test('Only owner for an active single-card warehouse. Checks both sides, zooms labels and confirms exactly the selected pairs',async t=>{
 const rows=[row('ready',1,'SCGR1'),row('manual',2),row('existing',3,'SCGR3'),row('pending',4,'SCGR4'),row('conflict',5),row('missing',6),{...row('manual',7),photos:['https://untrusted.test/x',photo(8)]}];
 const {calls,page,button,review,publish}=await portal(t,rows);
 assert.equal(await page.locator('#hack,img[src*="untrusted"]').count(),0);
 assert.equal(await page.locator('[data-pick]').count(),2);
 assert.ok(await page.getByLabel('Ghép ảnh · S1').isChecked());
 assert.ok(!await page.getByLabel('Ghép ảnh · S2').isChecked());
 assert.equal(await page.locator('[data-grade-row="0"] .grade-images img').count(),2);
 const label=button('Phóng to tem · S1');
 const {width,height}=await label.boundingBox();assert.ok(width>300&&height<width/2);
 await label.click();await button('100%').click();assert.equal((await page.locator('.grade-view img').boundingBox()).width,860);
 await button('200%').click();assert.equal((await page.locator('.grade-view img').boundingBox()).width,1720);
 await button('Đóng').click();await button('Phóng to mặt sau · S1').click();
 assert.match(await page.locator('.grade-view img').getAttribute('src'),/1back/);await page.keyboard.press('Escape');
 await page.getByLabel('Mã Grading · S2').fill('# scgr 2');await review.click();await button('Quay lại').click();
 assert.equal(calls.filter(c=>c.op==='syncGradeStock').length,0);
 await review.click();await publish.click();await page.getByText('Đã ghép ảnh cho 2 thẻ').waitFor();
 assert.deepEqual(calls.at(-1),{op:'syncGradeStock',confirm:'syncGradeStock',id:'25',proof,token:'preview',items:[{draft:'d1',code:'SCGR1'},{draft:'d2',code:'SCGR2'}]})
});
test('Mobile paste stays ordered, supports skip, rejects reused codes and stops on stale preview',async t=>{
 const {page,button,review,apply,publish,calls}=await portal(t,[row('manual',1),row('pending',2,'SCGR2'),row('manual',3),row('manual',4)],{width:340,error:'changed'});
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await page.getByText(/Nhập hàng loạt/).click();const area=page.locator('#grade-list');
 await area.fill('SCGR11\nSCGR12');await apply.click();
 assert.ok(await review.isDisabled());assert.equal(await page.getByLabel('Mã Grading · S1').inputValue(),'');
 await area.fill('SCGR11\n-\nSGCR12');await apply.click();
 assert.equal(await page.getByLabel('Mã Grading · S3').inputValue(),'');
 const field=page.getByLabel('Mã Grading · S4');assert.equal(await field.inputValue(),'SGCR12');
 for(const text of ['SCGR2','SCGR11','X123','0']){
  await field.fill(text);assert.ok(await review.isDisabled())
 }
 await field.fill('SGCR12');await review.click();await publish.click();await page.getByText(/Hãy cập nhật trước/).waitFor();
 assert.ok(await review.isDisabled());assert.deepEqual(calls.at(-1).items,[{draft:'d1',code:'SCGR11'},{draft:'d4',code:'SGCR12'}]);
 await button('Cập nhật').click();await page.locator('#grade-list').waitFor({state:'attached'});assert.equal(calls.filter(c=>c.op==='syncGradeStock').length,1)
});
test('No publication if a selected image cannot be inspected',async t=>{
 const {page,review}=await portal(t,[{...row('ready',1,'SCGR101'),photos:[photo(1),photo('bad')]}]);
 await page.getByText(/Chưa tải được ảnh/).waitFor();assert.ok(await review.isDisabled())
});
test('No grading publication control on partner account',async t=>{
 const state={role:'partner',name:'Kho thẻ',kind:'single',categories:['single-cards'],lots:[],products:[],drafts:[]};
 const {entry,button,calls}=await portal(t,[],{state});
 await button('Sản phẩm').click();assert.equal(await entry.count(),0);assert.ok(!calls.some(c=>/GradeStock/.test(c.op)))
});
