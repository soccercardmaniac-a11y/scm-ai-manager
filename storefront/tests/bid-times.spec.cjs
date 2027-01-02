const fs=require('node:fs'),assert=require('node:assert/strict'),test=require('node:test'),{chromium}=require('playwright');
const js=fs.readFileSync(__dirname+'/../collector.js','utf8');
const end=Date.UTC(2027,0,3,13)/1000,now=end-32*3600-34*60-27;
const lot={end,shareCode:'10001',price:2000,title:'Test SCM'};
async function setup(t,width,path,html){
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width,height:830},timezoneId:'America/Los_Angeles'});
 page.setDefaultTimeout(3600);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
 await page.route('**/*',r=>{
  const u=new URL(r.request().url());
  if(r.request().isNavigationRequest())return r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><body>'+html});
  if(u.pathname==='/scm/collect')return r.fulfill({headers:{'access-control-allow-origin':'*'},json:[{url:'/abc',available:true,price:5000,categories:[],types:[]}]});
  if(u.pathname==='/scm/auction/featured.json')return r.fulfill({headers:{'access-control-allow-origin':'*'},json:{now,lots:[lot,{...lot,end:end+4*3600,shareCode:'10002'},{...lot,end:now-1,shareCode:'10003'}]}});
  return r.abort()
 });
 await page.goto('https://example.test'+path);
 await page.clock.install({time:new Date(now*1000)});
 await page.addScriptTag({content:js});
 return page
}
for(const width of [1440,375,320])test('Home deadlines in Vietnam time, width '+width,async t=>{
 const page=await setup(t,width,'/','<section class="sc-retail"></section><section class="sc-live" data-sc-kind="home"></section>');
 const rows=page.locator('.sx-meta .sx-bid-times');
 await rows.first().waitFor();assert.equal(await rows.count(),2);
 assert.deepEqual(await rows.locator('.sx-bid-end').allTextContents(),['End 20:00 · 03/01','End 00:00 · 04/01']);
 assert.equal(await page.locator('.sx-bid-end').count(),2);
 const clock=rows.first().locator('.sx-countdown');
 assert.match(await clock.innerText(),/^Còn 32:34:2[67]$/);
 const before=await clock.innerText();await page.clock.fastForward(3000);
 assert.notEqual(await clock.innerText(),before);
 assert.equal(await rows.first().locator('.sx-bid-end').textContent(),'End 20:00 · 03/01');
 const a=await clock.boundingBox(),b=await rows.first().locator('.sx-bid-end').boundingBox(),box=await rows.first().boundingBox();
 assert.ok(b.x+b.width<=box.x+box.width+1);
 if(width>1000)assert.ok(b.x>=a.x+a.width&&Math.abs(b.y-a.y)<6);
 else assert.ok(b.y>=a.y+a.height-1);
});
test('Active auction, upcoming lot and shelf keep distinct clocks after refresh',async t=>{
 const markup='<article class="sl-lot"><div class="sl-status"><span class="sl-live">Đang mở</span><div class="sl-count">Còn <time data-until="'+end+'">10:15:20</time></div></div><div class="sl-price"></div><h2><a class="sl-open" href="/dau-gia?page=10001">SCM</a></h2></article>';
 const page=await setup(t,390,'/dau-gia?lang=en','<section id="scm-auction">'+markup+markup.replace('sl-live','sl-muted')+'</section><section class="sc-live"><div class="sc-tiles"><a class="sc-tile" href="/dau-gia?page=10001"><span class="sc-meta"><time data-end="'+end+'"></time></span></a></div></section>');
 const rows=page.locator('.sx-bid-times');
 await rows.first().waitFor();assert.equal(await rows.count(),2);
 await page.locator('#scm-auction').evaluate((node,m)=>node.innerHTML=m,markup.replace(String(end),String(end+120)));
 await page.locator('#scm-auction .sx-bid-end').waitFor();
 assert.deepEqual(await rows.locator('.sx-bid-end').allTextContents(),['End 20:02 · 03/01','End 20:00 · 03/01']);
 assert.equal(await page.locator('time[data-until]').innerText(),'10:15:20');
});
