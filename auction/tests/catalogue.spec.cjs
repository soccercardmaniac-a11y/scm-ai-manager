/* Simulated guest and synthetic auction snapshots only. No live requests. */
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright');
const read=ext=>fs.readFileSync(path.join(__dirname,'../bid.'+ext),'utf8');
const pageHtml=read('bwt').replace('/*SCM_PORTAL_CSS*/',()=>read('css')).replace('/*SCM_PORTAL_JS*/',()=>read('js'))
 .replace(/{% comment %}.*{% endcomment %}/,'')
 .replace(/{% assign scm_page[\s\S]*?{% endif %}/,'<span id="sl-page" hidden>1</span>')
 .replace(/{% if customer %}(.*?){% else %}(.*?){% endif %}/,(_,a,b)=>b);
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{if(browser)await browser.close()});
async function shop(t,width=375){
 const now=1893400000,lots=[
  ['box','DAKA FC Barcelona Final Whistle 2025–26',0,480,0],
  ['single','Thẻ lẻ bóng đá',99000,120,4],
  ['pack','SCM 2025/26',75000,290,8],
  ['supplies','SCM Toploader 35PT',35000,700,2],
  ['other','SCM',14000,-50,6]
 ].map(([category,title,price,delta,bids],k)=>({sale:true,proxy:true,deposit:0,id:category,title,category,image:'/img',description:'Chi tiết sản phẩm '+title,status:delta<0?'won':'open',opening:0,price,next:price+1000,start:now-80+k,end:now+delta,participants:bids,bids}));
 const page=await browser.newPage({viewport:{width,height:820}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(3500);
 const headers={'access-control-allow-origin':'*','access-control-allow-methods':'POST,OPTIONS','access-control-allow-headers':'content-type'};
 await page.route('**/*',route=>{
  const req=route.request(),url=new URL(req.url());
  if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/dau-gia')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><body style="margin:0">'+pageHtml});
  if(url.pathname==='/img')return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="120" height="200"><rect x="12" y="14" width="96" height="172" fill="#163254"/></svg>'});
  if(url.pathname==='/scm/auction/v1'&&req.postDataJSON().op==='view')return route.fulfill({headers,json:{now,live:true,lots}});
  errors.push(url.pathname);return route.abort()
 });
 t.after(async()=>{await page.close();assert.deepEqual(errors,[])});
 await page.goto('https://shop.test/dau-gia');
 await page.waitForSelector('.sl-lot');
 const ids=()=>page.locator('.sl-lot').evaluateAll(nodes=>nodes.map(x=>x.dataset.lot));
 const click=name=>page.getByRole('button',{name,exact:true}).click();
 return {page,lots,ids,click}
}
test('list and grid keep filters, square pictures, direct actions, details and live updates at mobile and desktop widths',async t=>{
 const {page,lots,ids,click}=await shop(t,320);
 assert.equal(await page.locator('.sl-grid').count(),0);
 await click('Đang mở');await click('Lưới');
 assert.equal((await ids()).length,4);
 for(const width of [320,375,430,560,980,1280]){
  await page.setViewportSize({width,height:840});
  const rects=await page.locator('.sl-photo').evaluateAll(nodes=>nodes.map(n=>n.getBoundingClientRect().toJSON()));
  assert.equal(rects[0].y,rects[1].y);
  if(width===1280)assert.equal(rects[0].y,rects[2].y);
  assert.ok(Math.abs(rects[0].width-rects[0].height)<2);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
 }
 assert.equal(await page.locator('.sl-grid .sl-btn[href*="/account/login"]').count(),4);
 await page.locator('[data-lot="box"] summary').click();
 lots[0].price=80000;lots[0].bids=1;
 await page.locator('#sl-refresh').click();await page.locator('[data-lot="box"] .sl-price').getByText('80.000₫').waitFor();
 assert.ok(await page.isVisible('[data-lot="box"] .sl-description'));
 await page.reload();await page.waitForSelector('.sl-grid .sl-lot');
 await click('Danh sách');assert.equal(await page.locator('.sl-grid').count(),0)
});
test('sort and compose category, active status and accent-insensitive search filters',async t=>{
 const {page,ids,click}=await shop(t),sort=page.getByLabel('Sắp xếp'),kind=page.getByLabel('Loại sản phẩm');
 await sort.selectOption('end');assert.deepEqual(await ids(),['single','pack','box','supplies','other']);
 await click('Đang mở');await sort.selectOption('up');assert.deepEqual(await ids(),['box','supplies','pack','single']);
 await sort.selectOption('down');assert.deepEqual(await ids(),['single','pack','supplies','box']);
 await sort.selectOption('start');assert.equal((await ids())[0],'supplies');
 await sort.selectOption('popular');assert.equal((await ids())[0],'pack');
 for(const key of ['box','pack','single','supplies']){
  await kind.selectOption(key);assert.deepEqual(await ids(),[key])
 }
 await page.getByRole('searchbox').fill('The Le Bong da');await page.getByText('Không có phiên phù hợp').waitFor();
 await kind.selectOption('single');assert.deepEqual(await ids(),['single']);
 await click('Xóa bộ lọc');assert.equal((await ids()).length,4)
});
test('range rejects malformed and inverted VND, includes 0 and both endpoints, reapplies on live bids',async t=>{
 const {page,lots,ids,click}=await shop(t);
 const range=async(a,b)=>{
  await page.getByLabel('Từ (₫)').fill(a);await page.getByLabel('Đến (₫)').fill(b);await click('Áp dụng')
 };
 await click('Đang mở');await click('Khoảng giá');
 for(const bad of ['1.0','-1','1e6','1,5','999999999999999999999']){
  await range(bad,'');assert.match(await page.locator('.sl-range-error').innerText(),/số tiền/)
 }
 await range('2','1');assert.match(await page.locator('.sl-range-error').innerText(),/thấp nhất/);
 await range('','0');assert.deepEqual(await ids(),['box']);
 await click('Khoảng giá');await range('35.000','75000');assert.deepEqual(await ids(),['pack','supplies']);
 lots[2].price=76000;await page.locator('#sl-refresh').click();
 await page.locator('[data-lot="pack"]').waitFor({state:'detached'});assert.deepEqual(await ids(),['supplies']);
 await click('Khoảng giá');await click('Bỏ khoảng giá');assert.equal((await ids()).length,4)
});
