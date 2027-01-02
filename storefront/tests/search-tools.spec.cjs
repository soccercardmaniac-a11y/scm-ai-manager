// Run with Node and Playwright. No network or customer data required.
const {chromium}=require('playwright');
const fs=require('fs');
const path=require('path');
const assert=require('node:assert/strict');
const folder=path.resolve(__dirname,'..');
const base=JSON.parse(fs.readFileSync(path.join(folder,'..','scm_v2.json'),'utf8'));
const form=base['search.bwt'].match(/<form .+?<\/form>/s)[0].replace('value="{{ search.terms | escape }}"','id="sc-product-query"');
const controls=fs.readFileSync(path.join(folder,'search-tools.bwt'),'utf8').replace('<!--SCM_SEARCH_FORM-->',form);
const html='<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>'+base['store.css']+base['small.css']+'</style></head><body class="scm26"><section class="s-ui s-section s-wrap"><h1 class="s-title">Tìm kiếm sản phẩm</h1>'+controls+'<p>16 kết quả trên trang này</p></section></body></html>';
(async()=>{
 const browser=await chromium.launch({headless:true,...(process.env.SCM_CHROMIUM?{executablePath:process.env.SCM_CHROMIUM}:{})});
 try{
  const page=await browser.newPage();
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',r=>r.request().resourceType()==='document'?r.fulfill({contentType:'text/html; charset=utf-8',body:html}):r.abort());
  const filters=page.locator('#sc-search-filters'),input=page.locator('#sc-product-query');
  const min=filters.locator('#sc-price-from'),max=filters.locator('#sc-price-to'),sort=filters.locator('select');
  const reset=page.locator('#sc-search-clear'),apply=filters.locator('button');
  const go=q=>page.goto('https://shop.test/search?'+q);
  const nav=async action=>{
    await Promise.all([page.waitForEvent('framenavigated',{timeout:4000}),action()]);
    await input.waitFor();
    return new URL(page.url()).searchParams;
  };
  await go('query=arsenal&page=2');
  for(const width of [320,375,414,660,720,970,971,1024,1440]){
   await page.setViewportSize({width,height:800});
   assert(await filters.isVisible());
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'overflow '+width);
   for(const el of [input,min,max,apply,sort]){
    const box=await el.boundingBox();
    assert(box.width>=58 && box.height>=42 && box.x>=0 && box.x+box.width<=width,'control bounds '+width);
   }
   if(process.env.SCM_SEARCH_SCREENSHOTS && [375,1440].includes(width))await page.screenshot({path:'sample-'+width+'.png',clip:{x:0,y:0,width,height:380}});
  }
  await min.fill('160.000');await max.fill('190000');
  const bounded='arsenal AND price_min:(>159999 AND <190001)';
  let p=await nav(()=>apply.click());
  assert.equal(p.get('query'),bounded);
  assert.equal(p.has('page'),false);
  assert.equal(await input.inputValue(),'arsenal');
  assert.equal(await min.inputValue(),'160.000');
  assert.equal(await max.inputValue(),'190.000');
  for(const value of ['created_on:desc','price_min:desc','price_min:asc','']){
   p=await nav(()=>sort.selectOption(value));
   assert.equal(p.get('query'),bounded);
   assert.equal(p.get('sortby')||'',value);
   assert.equal(await sort.inputValue(),value);
  }
  p=await nav(()=>reset.click());
  assert.equal(p.toString(),'query=arsenal');
  assert(!(await reset.isVisible()));
  await go('q=H%C3%A9ctor%20%26%20Soccer%2B&lang=en&page=7');
  assert.equal(await input.inputValue(),'Héctor & Soccer+');
  assert.equal(await apply.innerText(),'Apply');
  await min.fill('200000');await max.fill('100000');
  await apply.click();
  assert(await max.evaluate(e=>!e.validity.valid));
  await max.fill('a1');await apply.click();
  assert(await max.evaluate(e=>!e.validity.valid));
  await max.fill('200,000');
  p=await nav(()=>max.press('Enter'));
  assert.equal(p.get('query'),'Héctor & Soccer+ AND price_min:(>199999 AND <200001)');
  assert.equal(p.get('lang'),'en');
  assert(!p.has('q')&&!p.has('page'));
  await max.fill('');
  p=await nav(()=>apply.click());
  assert(p.get('query').endsWith('price_min:(>199999)'));
  await min.fill('');await max.fill('150000');
  await input.fill('Barça 25/26');
  p=await nav(()=>input.press('Enter'));
  assert.equal(p.get('query'),'Barça 25/26 AND price_min:(<150001)');
  assert.equal(await input.inputValue(),'Barça 25/26');
  assert.deepEqual(errors,[]);
  console.log('Search tools OK: 9 viewport sizes, bounds, all sort modes, validation, reset, page changes, q/query, accents, language');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
