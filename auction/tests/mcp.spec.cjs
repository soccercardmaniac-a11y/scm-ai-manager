const {chromium}=require('playwright'),test=require('node:test'),fs=require('node:fs'),assert=require('node:assert/strict');
const read=name=>fs.readFileSync(__dirname+'/../'+name,'utf8');
const origin='https://scmhobbystore.com/dau-gia?quan-tri=1&muc=mcp',ref='abcd'.repeat(6);
async function start(t,width){
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width,height:830}});
 page.setDefaultTimeout(5200);
 const calls=[],errors=[];
 const el=sel=>page.locator(sel);
 page.on('pageerror',e=>errors.push(String(e)));
 await page.route('**/*',async route=>{
  const req=route.request(),url=new URL(req.url()),headers={'Access-Control-Allow-Origin':'https://scmhobbystore.com','Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST,OPTIONS'};
  if(req.method()==='OPTIONS')return route.fulfill({headers,status:204});
  if(url.pathname==='/dau-gia')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><main id="host"></main><script type="module">import {mount} from "https://scm-ai-manager.onrender.com/scm/auction/desk.js?v=11";mount(document.querySelector("#host"),async force=>({force}))</script>'});
  if(url.pathname==='/scm/auction/desk.js')return route.fulfill({headers,contentType:'text/javascript',body:read('desk.js').replace('__SCM_CSS__',()=>JSON.stringify(read('desk.css')))});
  if(url.pathname==='/scm/auction/mcp.js')return route.fulfill({headers,contentType:'text/javascript',body:read('mcp.js')});
  if(url.pathname!=='/scm/auction/desk')return route.abort();
  const d=req.postDataJSON();calls.push(d);
  assert.equal(d.op,'mcp');assert.equal(d.proof.force,true);
  const ok=json=>route.fulfill({headers,json});
  const data={write:true,external:true,ref,seconds:600,calls:[{op:'product_update',id:'123',variant:'456',expect_price:55000,price:65000}]};
  if(d.mode==='inspect')return ok({...data,phase:'waiting'});
  if(d.mode==='preview')return ok({...data,phase:'review',approval:'x'.repeat(40),preview:{product_update:{name:'<img src=x onerror=alert(1)>',sku:'SCM-Test',price:65000}}});
  if(d.mode==='approve')return ok({phase:'done',write:true,external:true,result:{product_update:{verified:true,price:65000}}});
  if(d.mode==='local'&&d.calls[0]?.op==='single_drafts'){
   const img='/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAMCAgICAgMCAgIDAwMDBAYEBAQEBAgGBgUGCQgKCgkICQkKDA8MCgsOCwkJDRENDg8QEBEQCgwSExIQEw8QEBD/wAALCABAAEABAREA/8QAFQABAQAAAAAAAAAAAAAAAAAAAAn/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oACAEBAAA/AKpgAAAAAAAAAAAAAAAAAAAAP//Z';
   return ok({...data,calls:[{op:'single_drafts',pairs:[[img,img]]}],external:false,phase:'review',
     preview:{single_drafts:{warehouse:'Seller',count:1,photos:2,hidden:true,priced:false,items:[{name:'New card',code:'C-01',description:'Two sides'}]}}})
  }
  if(d.mode==='local'&&d.calls[0]?.op==='products'){
   const done=d.calls[0].page===3;
   return ok({phase:'done',external:false,result:{products:{columns:'id variant name option sku price stock',rows:done?[['123','456','Box <img src=x>','Đỏ','ABC',75000,0]]:[],...(done?{}:{next_page:3,next_offset:0})}}})
  }
  if(d.mode==='local')return ok({phase:'done',external:false,result:{sales:{partial:true,goods_net_vnd:450000}}});
  if(d.mode==='deny')return ok({denied:true});
  return ok({error:'invalid'})
 });
 return {page,calls,el,errors}
}
test('Owner only inspects on load, previews on click, approves once on explicit confirmation',async t=>{
 const {page,calls,el,errors}=await start(t,375);
 await page.goto(origin+'#'+ref);
 await page.getByRole('button',{name:'Xem trước',exact:true}).waitFor();
 assert.deepEqual(calls.map(d=>d.mode),['inspect']);
 assert.equal(await el('.m-confirm').count(),0);
 await page.getByText('Xem trước',{exact:true}).click();
 const apply=page.getByRole('button',{name:'Áp dụng thay đổi'});
 await apply.waitFor();
 assert.equal(await apply.isEnabled(),false);
 assert.match(await el('#m-pane').innerText(),/<img src=x/);
 assert.equal(await el('#m-pane img').count(),0);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
 await el('.m-confirm input').check();
 await apply.click();
 await page.getByText('Đã xử lý yêu cầu').waitFor();
 assert.deepEqual(calls.map(d=>d.mode),['inspect','preview','approve']);
 assert.equal(calls[2].confirm,'apply');
 assert.equal(calls[2].approval,'x'.repeat(40));
 assert.equal(calls[2].calls,undefined);
 assert.equal(await apply.count(),0);
 assert.deepEqual(errors,[])
});
test('Private quick reports, no requests on mount, denial and no fragments as commands',async t=>{
 const {page,calls,el,errors}=await start(t,1100);
 await page.goto(origin);
 await el('.m-grid').waitFor();
 assert.equal(calls.length,0);
 await page.getByText('Hôm nay',{exact:true}).click();
 await page.getByText('Kết quả tra cứu').waitFor();
 assert.match(await el('#m-pane').innerText(),/450\.000₫/);
 assert.deepEqual(calls[0].calls,[{op:'sales'},{op:'payments'}]);
 assert.equal(await el('.m-confirm').count(),0);
 await el('details').first().locator('summary').click();
 await el('details input[type=text]').fill(ref);
 await page.getByText('Mở yêu cầu',{exact:true}).click();
 await page.getByRole('button',{name:'Từ chối'}).click();
 await page.getByText('Đã từ chối yêu cầu').waitFor();
 assert.deepEqual(calls.map(d=>d.mode),['local','inspect','deny']);
 await page.goto(origin+'#forged');
 await page.getByText(/Yêu cầu đã hết hạn/).waitFor();
 assert.equal(calls.length,3);assert.deepEqual(errors,[])
});
test('Product pages give the owner a bounded continuation and readable rows on mobile',async t=>{
 const {page,calls,el,errors}=await start(t,360);
 await page.goto(origin);
 await page.getByText('Sản phẩm',{exact:true}).click();
 await page.getByText(/Còn dữ liệu ở trang sau/).waitFor();
 await page.getByRole('button',{name:'Xem trang tiếp theo'}).click();
 await page.getByText('Tồn 0').waitFor();
 assert.deepEqual(calls[1].calls,[{op:'products',limit:8,offset:0,page:3}]);
 assert.match(await el('#m-pane').innerText(),/75\.000₫/);
 assert.equal(await el('#m-pane img').count(),0);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
 assert.equal(await page.getByText('Xem trang tiếp theo').count(),0);
 assert.deepEqual(errors,[])
});

test('Private file import previews both images and requires explicit owner confirmation',async t=>{
 const {page,calls,el,errors}=await start(t,360);
 await page.goto(origin);
 await page.locator('summary').filter({hasText:'Nhập thẻ lẻ vào kho ẩn'}).click();
 const upload=op=>el('#m-cards').setInputFiles({name:'batch.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify([{op}]))});
 await upload('product_update');
 await el('#m-upload').click();
 await page.getByText('Tệp nhập thẻ không hợp lệ.').waitFor();
 assert.equal(calls.length,0);
 await upload('single_drafts');
 await el('#m-upload').click();
 await page.getByText('1. New card',{exact:true}).waitFor();
 assert.equal(await el('.m-single img').count(),2);
 assert.equal(await el('.m-confirm input').isChecked(),false);
 assert.equal(await page.getByRole('button',{name:'Áp dụng thay đổi'}).isEnabled(),false);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
 assert.doesNotMatch(await el('#m-pane').innerText(),/9j\/4AAQ/);
 assert.deepEqual(calls.map(c=>c.mode),['local']);assert.deepEqual(errors,[])
});
