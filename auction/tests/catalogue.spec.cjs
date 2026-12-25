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
 ].map(([category,title,price,delta,bids],k)=>({sale:true,proxy:true,deposit:0,id:category,shareCode:45670101+k,title,category,image:'/img',description:'Chi tiết sản phẩm '+title,status:delta<0?'won':'open',opening:0,price,next:price+1000,start:now-80+k,end:now+delta,participants:bids,bids}));
 const page=await browser.newPage({viewport:{width,height:820}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(3500);
 const headers={'access-control-allow-origin':'*','access-control-allow-methods':'POST,OPTIONS','access-control-allow-headers':'content-type'};
 await page.route('**/*',route=>{
  const req=route.request(),url=new URL(req.url());
  if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/dau-gia')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><body style="margin:0">'+pageHtml});
  if(url.pathname==='/img')return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="120" height="200"><rect x="12" y="14" width="96" height="172" fill="#163254"/></svg>'});
  if(url.pathname==='/scm/auction/dialogs.js')return route.fulfill({contentType:'application/javascript',headers,body:fs.readFileSync(path.join(__dirname,'../dialogs.js'),'utf8')});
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
test('grid and list keep sharing beside the price and reserve extra information for the detail page',async t=>{
 const {page,click}=await shop(t,320);
 const cards=page.locator('.sl-lot');
 for(const view of ['Lưới','Danh sách']){
  await click(view);
  assert.equal(await cards.locator('.sl-price').getByRole('button',{name:'Chia sẻ',exact:true}).count(),5);
  assert.equal(await cards.locator('.sl-stats,.sl-more,details,.sl-description').count(),0);
  assert.doesNotMatch((await cards.allInnerTexts()).join('\n'),/Chưa có lượt đặt|\d+ người|Xem nhanh|Đặt từ|Bước giá hiện tại|Supplies/);
  assert.deepEqual(await cards.locator('.sl-bids').allInnerTexts(),[4,8,0,2,6].map(n=>n+' lượt đặt'));
  for(const width of [320,390,1280]){
   await page.setViewportSize({width,height:840});
   const inline=await cards.locator('.sl-price').evaluateAll(prices=>prices.every(price=>{
    const label=price.querySelector('p').getBoundingClientRect(),share=price.querySelector('.sl-share').getBoundingClientRect();
    const bids=price.querySelector('.sl-bids');
    return bids.offsetWidth>0&&bids.scrollWidth<=bids.clientWidth+1&&bids.getBoundingClientRect().right<=label.right+1&&share.width>0&&share.left>=label.right-1&&share.top<label.bottom&&share.bottom>label.top
   }));
   assert.ok(inline,view+' at '+width)
  }
 }
 await page.locator('[data-lot="pack"] h2 a').click();
 const detail=page.locator('.sl-product [data-lot="pack"]');
 await detail.locator('.sl-description').waitFor();
 assert.match(await detail.locator('.sl-stats').textContent(),/Pack8 lượt đặt/);
 assert.doesNotMatch(await detail.innerText(),/\d+ người/);
 assert.match(await detail.innerText(),/Bước giá hiện tại/);
 assert.match(await detail.innerText(),/Đặt từ\s*76\.000₫/)
});
test('list and grid keep filters, square pictures, direct actions and live updates at mobile and desktop widths',async t=>{
 const {page,lots,ids,click}=await shop(t,320);
 assert.equal(await page.locator('.sl-grid .sl-lot').count(),5);
 assert.equal(await page.getByRole('button',{name:'Lưới',exact:true}).getAttribute('aria-pressed'),'true');
 assert.equal(await page.locator('.sl-lot .sl-share').count(),5);
 await click('Đang mở');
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
 assert.equal(await page.locator('.sl-grid .sl-share').count(),4);
 lots[0].price=80000;lots[0].bids=1;
 await page.locator('#sl-refresh').click();await page.locator('[data-lot="box"] .sl-price').getByText('80.000₫').waitFor();
 assert.ok(await page.locator('[data-lot="box"] .sl-price').getByText('Giá hiện tại').isVisible());
 assert.equal(await page.locator('[data-lot="box"] .sl-bids').innerText(),'1 lượt đặt');
 assert.equal(await page.locator('.sl-lot :is(.sl-stats,details,.sl-description)').count(),0);
 await page.reload();await page.waitForSelector('.sl-grid .sl-lot');
 await click('Danh sách');assert.equal(await page.locator('.sl-grid').count(),0);
 assert.equal(new URL(page.url()).searchParams.get('hien-thi'),'danh-sach');
 await page.reload();await page.waitForSelector('.sl-lot');
 assert.equal(await page.locator('.sl-grid').count(),0);
 assert.equal(await page.getByRole('button',{name:'Danh sách',exact:true}).getAttribute('aria-pressed'),'true');
 await click('Lưới');assert.equal(new URL(page.url()).searchParams.has('hien-thi'),false);
 await page.reload();await page.waitForSelector('.sl-grid .sl-lot')
});
test('only an explicit list preference opts out of the default grid',async t=>{
 const {page,click}=await shop(t,1280);
 for(const suffix of ['','?hien-thi=luoi','?hien-thi=other','?ref=scm#catalogue']){
  await page.goto('https://shop.test/dau-gia'+suffix);
  await page.waitForSelector('.sl-grid .sl-lot');
 }
 await click('Đang mở');await click('Danh sách');
 assert.equal(await page.locator('.sl-lot').count(),4);
 assert.equal(new URL(page.url()).search,'?ref=scm&hien-thi=danh-sach');
 await click('Lưới');
 assert.equal(await page.locator('.sl-grid .sl-lot').count(),4);
 assert.equal(page.url(),'https://shop.test/dau-gia?ref=scm#catalogue')
});
test('native sharing and copy give the same canonical URL without current host, tracking or private URL data',async t=>{
 const {page,click,lots}=await shop(t,320);
 await page.goto('https://shop.test/dau-gia?hien-thi=luoi&tracking=test&account=11#private');
 await page.evaluate(()=>{
  Object.defineProperty(navigator,'share',{value:async data=>{window.shared=data}});
  Object.defineProperty(navigator,'clipboard',{value:{writeText:async url=>{window.copied=url}}})
 });
 const url='https://scmhobbystore.com/dau-gia?page=45670102',title=lots[1].title;
 await page.locator('.sl-grid [data-lot="single"] .sl-share').click();
 const field=page.getByLabel('Liên kết phiên đấu giá');
 assert.equal(await field.inputValue(),url);assert.ok(await field.evaluate(el=>el.readOnly));
 assert.ok(await page.locator('#sl-modal').evaluate(el=>el.scrollWidth<=el.clientWidth&&document.documentElement.scrollWidth<=innerWidth));
 await click('Chia sẻ qua ứng dụng');
 assert.deepEqual(await page.evaluate(()=>window.shared),{title:title+' | SCM Hobby Store',text:title,url});
 await click('Sao chép liên kết');
 await page.getByText('Đã sao chép liên kết.').waitFor();
 assert.equal(await page.evaluate(()=>window.copied),url);
 await click('Đóng');
 await page.locator('[data-lot="box"] .sl-share').click();
 assert.equal(await field.inputValue(),'https://scmhobbystore.com/dau-gia?page=45670101')
});
test('manual selection remains available with no native share and clipboard permission denied',async t=>{
 const {page,click,lots}=await shop(t,320);
 await page.evaluate(()=>{
  Object.defineProperty(navigator,'share',{value:undefined});
  Object.defineProperty(navigator,'clipboard',{value:{writeText:async()=>{throw new DOMException('Denied','NotAllowedError')}}})
 });
 await page.locator('[data-lot="other"] .sl-share').click();
 assert.equal(await page.getByRole('button',{name:'Chia sẻ qua ứng dụng'}).count(),0);
 await click('Sao chép liên kết');await page.getByText('Hãy sao chép đường dẫn đã chọn.').waitFor();
 assert.equal(await page.getByLabel('Liên kết phiên đấu giá').evaluate(el=>el.value.slice(el.selectionStart,el.selectionEnd)),
              'https://scmhobbystore.com/dau-gia?page=45670105');
 await click('Đóng');
 for(const [k,bad] of [10000,100000000,12.5,'45670102&redirect=bad',null].entries())lots[k].shareCode=bad;
 await page.locator('#sl-refresh').click();
 await page.locator('.sl-share').first().waitFor({state:'detached'});
 assert.equal(await page.locator('.sl-lot').count(),5)
});
test('shared guest link opens one mobile lot, returns both login controls to that lot and handles expiry',async t=>{
 const {page,ids,lots}=await shop(t,320);
 const path='/dau-gia?page=45670103';
 await page.goto('https://shop.test'+path+'&hien-thi=luoi&tracking=test#private');
 await page.locator('[data-lot="pack"]').waitFor();
 assert.deepEqual(await ids(),['pack']);
 assert.equal(await page.title(),lots[2].title+' | SCM Hobby Store');
 assert.equal(await page.locator('#sl-filters:visible,.sl-tools:visible,.sl-grid:visible,#sl-wins:visible').count(),0);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert.equal(await page.locator('#sl-lots .sl-share').count(),1);
 assert.equal(await page.getByRole('link',{name:/Tất cả phiên đấu giá/}).getAttribute('href'),'/dau-gia');
 const links=await page.locator('a[href*="/account/login"]').evaluateAll(els=>els.map(el=>el.href));
 assert.ok(links.length>=2);
 for(const link of links)assert.equal(new URL(link).searchParams.get('returnUrl'),path);
 lots.splice(2,1);await page.locator('#sl-refresh').click();
 const missing=async()=>{
  await page.getByText('Phiên này không còn hiển thị').waitFor();
  assert.deepEqual(await ids(),[]);
  assert.equal(await page.title(),'Đấu giá | SCM Hobby Store');
  assert.equal(await page.locator('#sl-lots .sl-share').count(),0);
  assert.equal(await page.getByRole('link',{name:'Xem các phiên khác'}).getAttribute('href'),'/dau-gia')
 };
 await missing();
 await page.goto('https://shop.test/dau-gia?page=87654321');await missing()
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
test('a lot opens from the photo, title and card without interfering with actions',async t=>{
 const {page,lots,click}=await shop(t,375);
 await click('Danh sách');
 const box=page.locator('[data-lot="box"]');
 lots[0].specs={boxes:1,packs:10,cards:6,notes:'Có thể gặp thẻ đánh số. <img onerror=bad>'};
 lots[0].photos=['/img','/img?second'];
 await page.locator('#sl-refresh').click();
 await page.locator('#sl-refresh:not([aria-busy])').waitFor();
 assert.equal(await box.locator('.sl-description,details').count(),0);
 const detail='https://shop.test/dau-gia?page=45670101';
 const check=async()=>{
  await page.waitForURL(detail);await box.locator('.sl-facts').waitFor();
  assert.deepEqual(await box.locator('.sl-facts strong').allTextContents(),['1 box','10 pack','6 thẻ','60 thẻ']);
  assert.equal(await box.locator('.sl-description img').count(),0);
  assert.ok(await box.getByText(/Có thể gặp thẻ/).isVisible());
  assert.match(await box.getByRole('link',{name:'Đấu giá',exact:true}).getAttribute('href'),/^\/account\/login/);
 };
 await box.locator('a.sl-photo').click();await check();
 for(const width of [320,360,430,560,768,980,1280]){
  await page.setViewportSize({width,height:830});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
 }
 await box.locator('.sl-thumb').nth(1).click();
 assert.equal(await box.locator('.sl-photo img').getAttribute('src'),'/img?second');
 lots[0].price=12000;lots[0].bids=1;
 await page.locator('#sl-refresh').click();await box.getByText('12.000₫',{exact:true}).waitFor();
 assert.equal(await box.locator('.sl-photo img').getAttribute('src'),'/img?second');
 await box.locator('.sl-photo').click();await page.getByText('2 / 2').waitFor();await click('Đóng');
 for(const target of ['h2 a','.sl-price']){
  await page.getByRole('link',{name:/Tất cả phiên đấu giá/}).click();await page.waitForSelector('.sl-grid .sl-lot');
  await box.locator(target).click();await check()
 }
});
test('partial product details show only actual specifications, including notes for supplies',async t=>{
 const {page,lots}=await shop(t);
 lots[0].specs={boxes:2,packs:10,cards:6};
 lots[3].specs={notes:'25 cái/gói'};
 for(const [code,value] of [[45670101,'120 thẻ'],[45670104,'25 cái/gói']]){
  await page.goto('https://shop.test/dau-gia?page='+code);
  await page.locator('.sl-description').getByText(value,{exact:true}).waitFor()
 }
 assert.equal(await page.locator('.sl-facts').count(),0);
 assert.ok(await page.locator('[data-lot="supplies"] .sl-stats').getByText('Supplies').isVisible())
});

test('wide grid fits more auctions, retains controls, and leaves the list and details bounded',async t=>{
 const {page,click,lots}=await shop(t,1920);
 for(let k=0;k<7;k++)lots.push({...lots[0],id:'extra'+k,shareCode:45670106+k});
 await click('Cập nhật phiên');
 await page.locator('[data-lot="extra6"]').waitFor();
 for(const [width,cols] of [[320,2],[390,2],[768,3],[980,4],[1024,3],[1280,4],[1366,4],[1536,5],[1600,5],[1900,6],[1920,6],[2560,9],[2848,9]]){
  await page.setViewportSize({width,height:940});
  const layout=await page.evaluate(()=>{
   const rect=s=>document.querySelector(s).getBoundingClientRect();
   const top=rect('.sl-lot').top;
   const columns=[...document.querySelectorAll('.sl-lot')].filter(el=>el.getBoundingClientRect().top===top).length;
   const cards=[...document.querySelectorAll('.sl-lot,.sl-search,.sl-side')];
   return {columns,fit:document.documentElement.scrollWidth<=innerWidth&&cards.every(el=>el.scrollWidth<=el.clientWidth+1),
    margin:rect('.sl-lot').x,side:rect('.sl-side').width,aligned:Math.abs(rect('.sl-tools').top-rect('.sl-result input').top)<2}
  });
  assert.equal(layout.columns,cols,'columns at '+width);
  assert.ok(layout.fit,'overflow at '+width);
  if(width>=1280)assert.ok(layout.aligned&&layout.side<=320&&layout.margin<width*.06,'spacing at '+width)
 }
 await click('Danh sách');
 assert.ok(await page.locator('.sl-wrap').evaluate(el=>el.offsetWidth<=1272));
 await click('Lưới');
 await page.locator('[data-lot="box"] h2 a').click();
 await page.waitForSelector('.sl-product .sl-lot');
 assert.ok(await page.locator('.sl-wrap').evaluate(el=>el.offsetWidth<=1272));
});
