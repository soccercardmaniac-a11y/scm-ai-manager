// Browser fixtures only. No requests leave the test process.
const {before,after,test}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),{chromium}=require('playwright');
const read=name=>fs.readFileSync(__dirname+'/../'+name,'utf8');
const styles=require('../../scm_v2.json');
const base='https://scmhobbystore.com';
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>browser.close());
const fixture=`<!doctype html><html lang="vi"><meta charset=utf-8>
<style>${styles['store.css']}${styles['small.css']}${read('shelf.css')}${read('language.css')}
#sort-by{position:absolute;right:15px;top:-8px}#sortBy{width:180px;height:36px}</style>
<body class="scm26"><script>${read('language-init.js')}</script>
${read('announcement.bwt')}
<header class="s-bar s-ui"><a class="s-logo" href="/">SCM</a><a class="s-acct" href="/account/login" aria-label="Tài khoản"><svg></svg>Tài khoản</a>
<form class="s-find" action="/search"><input name="query" type="search" placeholder="Tìm thẻ…"></form>
<a class="s-bag" href="/cart" aria-label="Giỏ hàng"></a></header>
<section class="sc-catalog"><div class="s-heading"><h1 data-sc-en="Trading Cards">Thẻ lẻ</h1><a class="sc-switch" href="?lang=en">English</a></div>
<div class="sc-live" data-sc-kind="single"><div class="s-heading"><h2>Đang đấu giá</h2></div></div>
<div class="sc-shop"><div class="s-heading"><h2>Mua ngay</h2>
<div id="sort-by"><label class="left">Sắp xếp: </label><select id="sortBy" name="sortBy" class="selectBox">
<option>Mặc định</option><option value="asc">A → Z</option><option value="desc">Z → A</option><option value="price">Giá tăng dần</option>
<option value="reverse-price">Giá giảm dần</option><option value="newest">Hàng mới nhất</option><option value="oldest">Hàng cũ nhất</option></select></div></div>
<article class="s-tile"><a href="/card?ref=boot#special"><div class="s-picture"><span>Hết hàng</span></div>
<h3>Hết hàng</h3><div class="s-cost">Từ 40.000₫<del>85.000₫</del><svg></svg></div>
<div class="scm-stock-tile">Tồn kho: <strong>5</strong></div></a>
<a class="sc-quick-options" href="/multi" data-sc-en="Choose options">Chọn phân loại</a>
<form class="sc-quick" action="/cart/add" method="post"><input name="variant" value="111"><button>Thêm vào giỏ hàng</button></form></article>
<nav class="pagination"><a href="?sort=custom&page=4#products" title="Trang sau">Sau</a></nav></div></section>
<footer class="s-foot"><b>Hỗ trợ</b><a href="#top">Lên đầu trang ↑</a><a href="https://example.com/">Instagram</a></footer>
<select id="sl-lang"><option value="vi">Tiếng Việt</option><option value="en">English</option></select>
<script>${read('nav.js')}</script><script defer src="/language.js"></script></body></html>`;
async function open(t,path,{blocked=false,markup=fixture}={}){
 const page=await browser.newPage();
 page.setDefaultTimeout(4000);
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 t.after(async()=>{await page.close();assert.deepEqual(errors,[])});
 if(blocked)await page.addInitScript(()=>Object.defineProperty(window,'localStorage',{get(){throw Error('disabled')}}));
 await page.route('**/*',r=>{
  const req=r.request();
  if(req.resourceType()==='document')return r.fulfill({contentType:'text/html',body:markup});
  if(req.url()===base+'/language.js')return r.fulfill({contentType:'application/javascript',body:read('language.js')});
  return r.abort()
 });
 await page.goto(base+path);
 return page;
}
test('VI/EN links retain query, pagination and hash, and remember a deliberate choice on catalog pages',async t=>{
 const p=await open(t,'/football-cards?sort=alpha&page=2#products');
 const link=code=>p.locator('#sc-locale a[lang='+code+']');
 assert.equal(await link('vi').getAttribute('aria-current'),'true');
 assert.equal(await p.locator('.sc-switch').isVisible(),false);
 assert.equal(await p.locator('.sc-shop h2').innerText(),'Mua ngay');
 await Promise.all([p.waitForURL(/lang=en#products$/),link('en').click()]);
 assert.equal(p.url(),base+'/football-cards?sort=alpha&page=2&lang=en#products');
 assert.equal(await link('en').getAttribute('aria-current'),'true');
 assert.equal(await p.locator('.sc-shop h2').textContent(),'Buy now');
 assert.equal(await p.locator('.pagination a').getAttribute('href'),'/football-cards?sort=custom&page=4&lang=en#products');
 await p.goto(base+'/box-pack?page=5#shop');
 assert.equal(p.url(),base+'/box-pack?page=5&lang=en#shop');
 await Promise.all([p.waitForURL(/lang=vi#shop$/),link('vi').click()]);
 await p.goto(base+'/collections/single-cards');
 assert.equal(p.url(),base+'/collections/single-cards');
 assert.equal(await p.locator('h1').textContent(),'Thẻ lẻ');
});
test('English UI preserves product names, form data, icons, links and option values',async t=>{
 const p=await open(t,'/single-cards?lang=en');
 const text=q=>p.locator(q).textContent(),attr=(q,k)=>p.locator(q).getAttribute(k);
 assert.equal(await text('.s-acct'),'Account');
 assert.equal(await p.locator('.s-acct svg').count(),1);
 assert.equal(await attr('.s-acct','href'),'/account/login');
 assert.equal(await attr('.s-bag','href'),'/cart');
 assert.equal(await attr('.s-find input[type=search]','placeholder'),'Search…');
 assert.equal(await attr('.s-find input[name=lang]','value'),'en');
 assert.equal(await text('h1'),'Trading Cards');
 assert.equal(await text('#sort-by label'),'Sort by: ');
 assert.deepEqual(await p.locator('#sortBy option').allTextContents(),['Default','A → Z','Z → A','Price low to high','Price high to low','Newest','Oldest']);
 assert.equal(await text('#sort-by option:first-child'),'Default');
 assert.equal(await p.locator('#sort-by select').inputValue(),'Mặc định');
 assert.equal(await text('.scm-stock-tile'),'In stock: 5');
 assert.equal(await text('.s-picture span'),'Sold out');
 assert.equal(await text('.s-tile h3'),'Hết hàng');
 assert.equal(await text('.sc-quick-options'),'Choose options');
 assert.equal(await attr('.sc-quick-options','href'),'/multi?lang=en');
 assert.equal(await text('.sc-quick button'),'Thêm vào giỏ hàng');
 assert.equal(await attr('.sc-quick input','value'),'111');
 assert.equal(await text('.s-cost'),'From 40.000₫85.000₫');
 assert.equal(await attr('.s-tile>a:first-child','href'),'/card?ref=boot&lang=en#special');
 assert.equal(await attr('.s-foot a:first-of-type','href'),'#top');
 assert.equal(await attr('.s-foot a:last-of-type','href'),'https://example.com/');
 assert.equal(await attr('.sc-deals67>a','href'),'/dau-gia?lang=en');
});
test('both languages fit the existing announcement without covering the CTA at mobile and desktop widths',async t=>{
 const p=await open(t,'/football-cards');
 for(const lang of ['vi','en']){
  await p.goto(base+'/football-cards?lang='+lang);
  for(const width of [320,360,390,768,900,1100,1101,1440,1920]){
   await p.setViewportSize({width,height:780});
   const nav=await p.locator('#sc-locale').boundingBox();
   const sort=await p.locator('#sortBy').boundingBox();
   const row=await p.locator('.sc-shop .s-heading').boundingBox();
   assert.ok(sort.y>=row.y&&sort.y+sort.height<=row.y+row.height+1&&sort.x+sort.width<=width+1);
   assert.equal(await p.locator('#sortBy').getAttribute('aria-label'),lang==='en'?'Sort by':'Sắp xếp');
   assert.ok(await p.locator('#sc-locale a').evaluateAll(nodes=>nodes.every(a=>{
    const r=a.getBoundingClientRect();return a.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
   })), 'Both language links remain clickable at '+width);
   const cta=await p.locator('.sc-deals67>a').boundingBox();
   assert.ok(nav.x>=cta.x+cta.width-1&&nav.x+nav.width<=width+1,`overlap at ${width}`);
   assert.ok(cta.height<=58,'compact banner');
   for(const a of await p.locator('#sc-locale a').all()){
    const r=await a.boundingBox();
    assert.ok(r.width>=32&&r.height>=24);
    assert.ok(await a.isVisible());
   }
  }
 }
});
test('private routes stay untouched and auction can switch back to Vietnamese',async t=>{
 const p=await open(t,'/football-cards');
 await p.evaluate(()=>localStorage.setItem('scm.store.language','en'));
 for(const path of ['/cart','/account/login?returnUrl=/dau-gia','/checkout','/dau-gia?quan-tri=1']){
  await p.goto(base+path);
  assert.equal(p.url(),base+path);
  assert.equal(await p.locator('#sc-locale').count(),0);
 }
 await p.goto(base+'/dau-gia?lang=en');
 await p.selectOption('#sl-lang','en');
 await p.selectOption('#sl-lang','vi');
 await p.goto(base+'/dau-gia');
 assert.equal(p.url(),base+'/dau-gia');
 await p.goto(base+'/football-cards');
 assert.equal(p.url(),base+'/football-cards');
});
test('the switch works with storage disabled and without the original announcement',async t=>{
 const p=await open(t,'/football-cards',{blocked:true,markup:fixture.replace(read('announcement.bwt'),'')});
 await Promise.all([p.waitForURL(/lang=en$/),p.locator('#sc-locale a[lang=en]').click()]);
 assert.equal(await p.locator('.sc-shop h2').textContent(),'Buy now');
});
