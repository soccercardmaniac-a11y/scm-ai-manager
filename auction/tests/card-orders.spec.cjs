// Synthetic receipts only. Intercept all routes before loading the real owner bundle.
const {chromium}=require('playwright'),test=require('node:test'),fs=require('node:fs'),assert=require('node:assert/strict');
const read=name=>fs.readFileSync(__dirname+'/../'+name,'utf8');
const url='https://scmhobbystore.com/dau-gia?quan-tri=1&muc=the-order';
const script='https://scm-ai-manager.onrender.com/scm/auction/desk.js?v=11';
async function start(t,width){
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width,height:920}});
 page.setDefaultTimeout(5500);
 const calls=[],errors=[];
 const row={oid:'901',number:'#2001',sku:'SCM-M4-0123',title:'Thẻ mẫu – 2023/24 UEFA Autograph | Juventus',
   quantity:1,token:'a'.repeat(64),rev:0,state:'paid',ordered:false,orderedAt:null,created:1798912100};
 const items=[row,{...row,title:'Tiền vệ đội tuyển <b>mẫu</b>',sku:'SCM-R7-1234',token:'b'.repeat(64),quantity:2},
  {...row,oid:'902',number:'#2002',state:'pending',token:'c'.repeat(64)},
  {...row,oid:'903',number:'#2003',state:'cancelled',token:'d'.repeat(64)}];
 const options={};
 page.on('pageerror',e=>errors.push(String(e)));
 await page.route('**/*',async route=>{
  const req=route.request(),u=new URL(req.url());
  const headers={'Access-Control-Allow-Origin':'https://scmhobbystore.com','Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST,OPTIONS'};
  if(req.method()==='OPTIONS')return route.fulfill({headers,status:204});
  if(u.pathname==='/dau-gia')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><div id="host"></div><script type="module">import {mount} from "'+script+'";mount(document.getElementById("host"),async force=>({force}))</script>'});
  if(u.pathname==='/scm/auction/desk.js')return route.fulfill({headers,contentType:'text/javascript',body:read('desk.js').replace('__SCM_CSS__',()=>JSON.stringify(read('desk.css')))});
  if(u.pathname==='/scm/auction/card-orders.js')return route.fulfill({headers,contentType:'text/javascript',body:read('card-orders.js')});
  if(u.pathname!=='/scm/auction/desk')return route.abort();
  const data=req.postDataJSON();calls.push(data);
  assert.equal(data.proof.force,true);
  if(options.denied)return route.fulfill({headers,status:403,json:{error:'forbidden'}});
  if(data.op==='cardOrders'){
   const older={...items[0],oid:'899',number:'#1999',created:row.created-3600,token:'e'.repeat(64)};
   return route.fulfill({headers,json:{items:data.page===1?items:[items[1],older],updated:row.created+600,more:data.page===1}})
  }
  assert.equal(data.op,'setCardOrdered');
  const r=items.find(r=>r.oid===data.oid&&r.token===data.token);
  assert.equal(r.state,'paid');assert.equal(data.rev,r.rev);
  const saved={ordered:data.ordered,orderedAt:data.ordered?row.created+300:null,rev:r.rev+1};
  Object.assign(r,saved);
  if(options.lost)return route.abort();
  return route.fulfill({headers,json:saved})
 });
 await page.goto(url);
 await page.locator('article').first().waitFor();
 return {page,calls,errors,options}
}
for(const width of [380,1180])test('owner checklist '+width,async t=>{
 const {page:p,calls,errors}=await start(t,width);
 const nav=key=>p.locator('[data-tab="'+key+'"]').click();
 const rows=p.locator('article'),boxes=p.getByRole('checkbox'),search=p.getByRole('searchbox');
 assert.equal(await boxes.count(),2);
 assert.equal(await p.locator('article h3 b').count(),0);
 assert.equal(await p.locator('article a').first().getAttribute('href'),'https://scmgroup.mysapo.net/admin/orders/901');
 assert.equal(await p.locator('body').evaluate(b=>b.scrollWidth<=b.clientWidth),true);
 if(process.env.SCM_PREVIEW)await p.screenshot({path:'/tmp/order-'+width+'.png',fullPage:true});
 await search.fill('tien ve');assert.equal(await rows.count(),1);
 await boxes.first().click();await rows.first().waitFor({state:'detached'});
 assert.equal(calls.at(-1).token,'b'.repeat(64));
 await search.fill('');assert.equal(await rows.count(),1);
 await nav('pending');assert.equal(await boxes.count(),0);
 await nav('all');assert.equal(await rows.count(),4);
 await p.locator('#older').click();await rows.nth(4).waitFor();
 assert.equal(await rows.count(),5);
 await p.reload();await p.locator('[data-tab="done"]').click();await boxes.first().waitFor();
 assert.equal(await boxes.first().isChecked(),true);
 await boxes.first().click();await rows.first().waitFor({state:'detached'});
 assert.equal(calls.at(-1).ordered,false);
 assert.equal(calls.at(-1).rev,1);
 assert.deepEqual(errors,[])
});
test('unknown result is re-read once and a revoked session clears the list',async t=>{
 const {page:p,calls,errors,options}=await start(t,390);
 options.lost=true;
 await p.getByRole('checkbox').first().click();
 await p.locator('#notice.bad').waitFor();
 assert.equal(calls.filter(c=>c.op==='setCardOrdered').length,1);
 assert.equal(calls.at(-1).op,'cardOrders');
 assert.equal(await p.getByRole('checkbox').count(),1);
 options.denied=true;
 await p.locator('#latest').click();
 await p.getByText('Tài khoản này không có quyền quản lý.').waitFor();
 assert.equal(await p.locator('article').count(),0);
 assert.deepEqual(errors,[])
});
