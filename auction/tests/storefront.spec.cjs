/* Offline storefront only. SCM_CHROMIUM=/path/to/chromium node --test auction/tests/storefront.spec.cjs */
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright');
const read=name=>fs.readFileSync(path.join(__dirname,'../../storefront',name),'utf8');
const theme=require('../../scm_v2.json');
const styles=[theme['fonts.css'],theme['store.css'],theme['small.css'],read('shelf.css')].join('\n');
const origin='https://shop.test',service='https://scm-ai-manager.onrender.com/scm/auction/',feed=service+'featured.json';
const routes={home:'/',single:'/football-cards',box:'/box-pack',supplies:'/accessories'};
const now=1893400000;
const lot=(category,shareCode,bids=0,options={})=>({
 category,shareCode,bids,price:bids?125000:0,end:now+3660,title:category+' '+shareCode,
 image:service+'share/'+shareCode+'.jpg',...options
});
const sample=[lot('single',70101,2),lot('box',70102,30),lot('pack',70103,21),lot('supplies',70104),
 lot('single',70105,8),lot('box',70106,19),lot('box',70107,20)];
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{if(browser)await browser.close()});

// Use the actual shelf markup. Substitute only the Liquid collection branches and retail product loop.
function template(kind,shop){
 if(kind==='home')return read('home.bwt').split('{% assign scm_count')[0]+'</div></section></main>';
 const src=read('collection.bwt');
 const heading={single:'<span data-sc-en="Trading Cards">Thẻ lẻ</span>',box:'Box &amp; Pack',supplies:'<span data-sc-en="Supplies">Phụ kiện</span>'}[kind];
 const shell=src.slice(src.indexOf('<section class="s-ui s-wrap'),src.indexOf('{% paginate'))
  .replace(/{% if sc_kind == 'box' or sc_kind == 'single' %}([\s\S]*?){% endif %}/g,kind==='supplies'?'':'$1')
  .replace(/{% if sc_kind == 'single' %}\s*(<img [^>]+>)\s*{% elsif sc_kind == 'box' %}\s*(<img [^>]+>)\s*{% endif %}/,kind==='single'?'$1':kind==='box'?'$2':'')
  .replace(/<h1 class="s-title">.*?<\/h1>/,'<h1 class="s-title">'+heading+'</h1>')
  .replace(/{% if sc_kind == '' %}.*?{% else %}/s,'').replace(/{%.*?%}/g,'').replaceAll('{{ sc_kind }}',kind);
 return shell+(shop?'<div class="sc-shop"><article class="s-tile">Retail item</article></div>':'')+'</section>'
}
async function open(t,{kind='home',width=1366,en=false,shop=false,lots=sample,status=200,clock=false}={}){
 const page=await browser.newPage({viewport:{width,height:900},serviceWorkers:'block'});
 const errors=[],requests=[],response={now,lots,status};
 page.setDefaultTimeout(5000);
 page.on('pageerror',e=>errors.push(e.message));
 t.after(async()=>{await page.close();assert.deepEqual(errors,[]);assert.ok(requests.length>0)});
 const url=origin+routes[kind]+(en?'?lang=en':'');
 const html='<!doctype html><meta charset="utf-8"><style>'+styles+'</style><script>'+read('nav.js')+
  '</script><body class="scm26">'+template(kind,shop)+'<script>'+read('shelf.js')+'</script></body>';
 await page.route('**/*',route=>{
  const r=route.request();
  if(r.url()===url&&r.isNavigationRequest())return route.fulfill({contentType:'text/html',body:html});
  if(r.url()===feed&&r.method()==='GET'){
   requests.push(r.url());
   return route.fulfill({headers:{'access-control-allow-origin':origin},status:response.status,json:{now:response.now,lots:response.lots}})
  }
  if(r.url().startsWith(service+'show/')){
   const name=r.url().slice((service+'show/').length);
   assert.match(name,/^cardshow73-(?:single-(?:360|720)|box-(?:360|472))\.webp$/);
   return route.fulfill({contentType:'image/webp',body:fs.readFileSync(path.join(__dirname,'../../storefront',name))})
  }
  if(r.resourceType()==='image')return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="120" height="160"/>'});
  errors.push(r.method()+' '+r.url());return route.abort()
 });
 if(clock){
  await page.clock.install({time:new Date('2030-01-01T00:00:00Z')});
  await page.clock.pauseAt(new Date('2030-01-01T00:00:10Z'))
 }
 await page.goto(url);
 await page.evaluate(()=>document.fonts.ready);
 const tiles=page.locator('.sc-tiles .sc-tile');
 const codes=()=>tiles.evaluateAll(nodes=>nodes.map(a=>Number(new URL(a.href).searchParams.get('page'))));
 return {page,tiles,codes,response,requests}
}
async function fit(page,width){
 const result=await page.evaluate(()=>{
  const rects=[...document.querySelectorAll('.sc-tile')].map(el=>el.getBoundingClientRect());
  return {overflow:document.documentElement.scrollWidth-innerWidth,
   columns:rects.filter(rect=>rect.top===rects[0].top).length,
   clipped:[...document.querySelectorAll('.sc-tile,.sc-tabs,.sc-bottom,.sc-quote,.sc-bids,.sc-meta,.sc-live .s-heading')].some(el=>el.scrollWidth>el.clientWidth+1)}
 });
 assert.ok(result.overflow<=0&& !result.clipped,JSON.stringify({width,...result}));
 assert.equal(result.columns,width<=720?2:5)
}
test('home balances categories before sorting by bids, groups packs with boxes and keeps the live price visible',async t=>{
 const {page,codes,tiles}=await open(t);
 await tiles.first().waitFor();
 assert.deepEqual(await codes(),[70105,70102,70104,70103,70107]);
 assert.equal(await page.locator('#sc-count').innerText(),'7 phiên đang mở');
 const supply=tiles.nth(2);
 assert.equal(await supply.getAttribute('href'),'/dau-gia?page=70104');
 assert.equal(await supply.locator('small').innerText(),'Giá khởi điểm');
 assert.equal(await supply.locator('.sc-bids').innerText(),'0 lượt đặt');
 assert.equal(await supply.locator('strong').innerText(),'0₫');
 assert.equal(await supply.locator('.sc-bid').innerText(),'Đấu giá');
 assert.equal(await tiles.first().locator('small').innerText(),'Giá hiện tại');
 assert.equal(await tiles.first().locator('.sc-bids').innerText(),'8 lượt đặt');
 assert.equal(await tiles.first().locator('strong').innerText(),'125.000₫');
 for(const [label,expected] of [['Thẻ lẻ',[70105,70101]],['Box & Pack',[70102,70103,70107,70106]],['Supplies',[70104]],['Tất cả',[70105,70102,70104,70103,70107]]]){
  const button=page.getByRole('button',{name:label,exact:true});
  await button.click();
  assert.equal(await button.getAttribute('aria-pressed'),'true');
  assert.deepEqual(await codes(),expected)
 }
});
test('English navigation, countdown links and prices stay local to the selected language at all breakpoints',async t=>{
 const {page,tiles}=await open(t,{en:true,clock:true});
 await tiles.first().waitFor();
 assert.equal(await page.locator('#sc-title').innerText(),'AUCTIONS');
 assert.equal(await page.locator('.sc-enter').getAttribute('href'),'/dau-gia?lang=en');
 assert.equal(await page.locator('.sc-single').getAttribute('href'),'/football-cards?lang=en');
 assert.equal(await tiles.first().getAttribute('href'),'/dau-gia?page=70105&lang=en');
 assert.equal(await tiles.first().locator('.sc-bid').innerText(),'Place bid');
 assert.equal(await tiles.first().locator('small').innerText(),'Current bid');
 assert.equal(await tiles.nth(2).locator('small').innerText(),'Starting bid');
 assert.equal(await tiles.first().locator('.sc-bids').innerText(),'8 bids');
 assert.equal(await tiles.nth(2).locator('.sc-bids').innerText(),'0 bids');
 for(const width of [320,390,1366]){
  await page.setViewportSize({width,height:900});
  await page.clock.runFor(1000);
  assert.equal(await tiles.count(),width===1366?5:4);
  await fit(page,width)
 }
});
test('collection counts update from the existing feed without exposing bidder totals or changing the link',async t=>{
 for(const en of [false,true]){
  const item=lot('single',70810,1,{participants:1});
  const {page,tiles,response,requests}=await open(t,{kind:'single',lots:[item],en,clock:true,width:320});
  const n=tiles.locator('.sc-bids');
  await n.waitFor();
  assert.equal(await n.innerText(),en?'1 bid':'1 lượt đặt');
  const url=await tiles.getAttribute('href');
  response.lots=[{...item,bids:32,participants:7}];
  await page.clock.runFor(15000);
  await n.getByText(en?'32 bids':'32 lượt đặt',{exact:true}).waitFor();
  assert.equal(await tiles.getAttribute('href'),url);
  assert.doesNotMatch(await tiles.innerText(),/người|bidder/i);
  assert.equal(requests.length,2);
 }
});
for(const [kind,expected] of [['single',[70101,70105]],['box',[70102,70103,70106,70107]],['supplies',[70104]]]){
 test(kind+' shelf shows only matching products and keeps the direct auction link',async t=>{
  const {page,tiles,codes}=await open(t,{kind,en:true,shop:true,width:390});
  await tiles.first().waitFor();
  assert.deepEqual(await codes(),expected);
  assert.equal(await page.locator('.sc-live h2').innerText(),'Live auctions');
  assert.equal(await page.locator('.sc-live .s-heading a').getAttribute('href'),'/dau-gia?lang=en');
  assert.equal(await page.locator('.sc-switch').getAttribute('href'),routes[kind]);
  assert.equal(await tiles.first().getAttribute('href'),'/dau-gia?page='+expected[0]+'&lang=en');
  assert.ok(await page.locator('.sc-shop .s-tile').isVisible());
  assert.ok(await page.locator('.sc-more').isHidden());
  if(kind==='single')assert.equal(await page.title(),'Trading Cards | SCM Hobby Store')
 })
}
test('the retail shelf starts with two rows, the auction-only shelf with twenty, and Show more exposes the remainder',async t=>{
 const lots=Array.from({length:23},(_,i)=>lot('single',70200+i,i,{title:'LongTitle'.repeat(20),price:i?10000000000:0}));
 for(const shop of [true,false]){
  const {page,tiles,codes}=await open(t,{kind:'single',lots,width:320,shop});
  await tiles.first().waitFor();
  assert.equal(await tiles.count(),shop?4:20);
  const more=page.locator('.sc-more');
  assert.equal(await more.innerText(),'Xem thêm phiên ('+(shop?19:3)+')');
  await more.click();
  assert.deepEqual(await codes(),lots.map(l=>l.shareCode));
  assert.ok(await more.isHidden());
  for(const width of [320,390,1366]){
   await page.setViewportSize({width,height:900});
   await fit(page,width)
  }
 }
});
test('server-relative clock removes expired lots, clears empty filters and updates totals without another request',async t=>{
 const lots=[lot('single',70301,0,{end:now+3}),lot('box',70302)];
 const {page,tiles,codes,requests}=await open(t,{lots,clock:true});
 await tiles.first().waitFor();
 await page.locator('[data-tab="single"]').click();
 assert.equal(await tiles.locator('time').innerText(),'Còn 00:00:03');
 await page.clock.runFor(1000);
 assert.equal(await tiles.locator('time').innerText(),'Còn 00:00:02');
 await page.clock.runFor(2000);
 assert.deepEqual(await codes(),[70302]);
 assert.equal(await page.locator('#sc-count').innerText(),'1 phiên đang mở');
 assert.ok(await page.locator('.sc-tabs').isHidden());
 assert.equal(requests.length,1)
});
test('invalid, stale or unsupported feed rows cannot invent auctions or inject HTML',async t=>{
 const title='<img src=x onerror="window.bad=1"> & SCM';
 const lots=[lot('single',70401,1,{title}),null,lot('single',70402,0,{end:now}),lot('other',70403),
  lot('box',70404,0,{price:-1}),lot('pack',70405,0,{image:'https://invalid.test/fake.jpg'}),lot('supplies','70406&lang=en'),
  lot('box',70407,-1),lot('pack',70408,'4 bidders')];
 const {page,tiles,codes}=await open(t,{lots});
 await tiles.first().waitFor();
 assert.deepEqual(await codes(),[70401]);
 assert.equal(await tiles.locator('.sc-name').textContent(),title);
 assert.equal(await tiles.locator('img').count(),1);
 assert.equal(await tiles.locator('img').getAttribute('src'),lots[0].image);
 assert.equal(await page.locator('#sc-count').innerText(),'1 phiên đang mở')
});
test('empty collections never show invented lots and keep retail items available',async t=>{
 for(const shop of [true,false]){
  const {page,tiles}=await open(t,{kind:'supplies',lots:[lot('box',70501)],shop});
  await page.locator('.sc-placeholder').getByText('Hiện chưa có phiên nào đang mở.').waitFor({state:'attached'});
  assert.equal(await tiles.count(),0);
  assert.equal(await page.locator('.sc-live').isHidden(),shop);
  assert.equal(await page.locator('.sc-shop .s-tile').isVisible(),shop)
 }
});
test('failed feed retains a localized fallback link and never displays the error payload as live stock',async t=>{
 const {page,tiles}=await open(t,{status:503,en:true});
 await page.locator('.sc-tabs[data-keys="home"]').waitFor({state:'attached'});
 const link=page.locator('.sc-placeholder a');
 assert.ok(await link.isVisible());
 assert.equal(await link.innerText(),'See auctions at SCM →');
 assert.equal(await link.getAttribute('href'),'/dau-gia?lang=en');
 assert.equal(await tiles.count(),0);
 assert.equal(await page.locator('#sc-count').innerText(),'')
});
test('real SCM Cardshow shelves use compact responsive covers and keep retail and live auctions accessible',async t=>{
 for(const kind of ['home','single','box','supplies']){
  const {page,tiles}=await open(t,{kind,shop:true,width:320,en:true});
  await tiles.first().waitFor();
  const photos=page.locator('.sc-cover img,.sc-box img,.sc-single img');
  assert.equal(await photos.count(),kind==='home'?2:kind==='supplies'?0:1);
  if(kind==='supplies')continue;
  if(kind!=='home'){
   const full=kind==='single'?720:472;
   assert.equal(await photos.getAttribute('srcset'),service+'show/cardshow73-'+kind+'-360.webp 360w, '+service+'show/cardshow73-'+kind+'-'+full+'.webp '+full+'w');
  }
  assert.ok(await photos.evaluateAll(imgs=>imgs.every(img=>img.complete&&img.naturalWidth>0&&img.currentSrc.endsWith('-360.webp'))));
  for(const width of [320,390,560,620,768,1366,1920]){
   await page.setViewportSize({width,height:900});
   const m=await page.evaluate(()=>{
    const banner=document.querySelector('.sc-cover,.sc-showcase');
    return {height:banner.offsetHeight,overflow:document.documentElement.scrollWidth-innerWidth,
     clipped:[...banner.querySelectorAll('h1,.sc-switch')].some(n=>n.clientWidth<n.scrollWidth-1),
     top:document.querySelector('.sc-tile').getBoundingClientRect().top}
   });
   assert.ok(m.overflow<=0&&!m.clipped,JSON.stringify({kind,width,m}));
   if(kind!=='home'){
    assert.ok(m.height<=146&&m.top<=275,JSON.stringify({kind,width,m}));
    assert.ok(await page.locator('.sc-shop .s-tile').isVisible())
   }
  }
 }
});
