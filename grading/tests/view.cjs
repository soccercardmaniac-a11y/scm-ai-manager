/* Offline public Grading checks. A local route intercepts every browser request. */
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs');
const {chromium}=require('playwright');
const source=ext=>fs.readFileSync(path.join(__dirname,'../view.'+ext),'utf8');
const js=source('js').replace('__GRADING_CSS__',()=>JSON.stringify(source('css')));
const api='https://scm-ai-manager.onrender.com/scm/grading/';
// Synthetic single pixel stands in for test images. No live photos or credentials.
const pixel=Buffer.from('R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw==','base64');
function samples(count=40){
 return Array.from({length:count},(_,i)=>({
  card:{code:(i===1?'SGCR':'SCGR')+(1500-i),player:'Example '+(1500-i),series:'2026 Chrome UEFA',
   insert:'Sample #'+i,grade:'9.5',rating:'MT',surface:'10',edges:'9.5',corners:'9',privateNote:'SECRET'},
  photos:(i+1).toString(16).padStart(32,'a'),customer:'PRIVATE'
 }))
}
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>browser?.close());
async function setup(t,width,query='',{items=[],feed,broken}={}){
 const calls=[],errors=[],feeds=[],images=[];
 const p=await browser.newPage({viewport:{width,height:width>700?930:810}});
 t.after(async()=>{await p.close();assert.deepEqual(errors,[])});
 p.setDefaultTimeout(3000);
 p.on('pageerror',e=>errors.push(e.message));
 await p.route('**/*',async r=>{
  const q=r.request(),url=new URL(q.url());
  const headers={'access-control-allow-origin':'https://shop.test','access-control-allow-headers':'content-type','access-control-allow-methods':'GET, POST, OPTIONS'};
  if(url.host==='shop.test'&&url.pathname==='/grading')return r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><body style="margin:0"><div id="host"></div><script type="module">'+js+';mount(document.querySelector("#host"))</script>'});
  if(q.url()===api+'recent'&&q.method()==='GET'){
   feeds.push(q.headers());
   const reply=feed?await feed(feeds.length):{json:{items}};
   return r.fulfill({headers,...reply})
  }
  if(q.url().startsWith(api+'images/')&&q.method()==='GET'){
   const img=q.url().slice((api+'images/').length);
   const allowed=items.some(({card,photos})=>/^(SCGR|SGCR)\d+$/.test(card.code)&&/^[a-f0-9]{32}$/.test(photos)&&
      ['front.jpg','back.jpg'].some(n=>img===card.code+'/'+photos+'/'+n));
   if(!allowed){errors.push(img);return r.abort()}
   images.push(img);
   if(broken===img)return r.fulfill({status:404,headers});
   return r.fulfill({headers,contentType:'image/gif',body:pixel})
  }
  if(q.url()!==api+'lookup'){errors.push(q.url());return r.abort()}
  if(q.method()==='OPTIONS')return r.fulfill({status:204,headers});
  assert.equal(q.method(),'POST');
  assert.equal(q.headers()['referer'],undefined);
  const {code}=q.postDataJSON();calls.push(q.postDataJSON());
  const item=items.find(i=>i.card.code===code);
  if(item)return r.fulfill({headers,json:{status:'found',...item}});
  const card={code,player:'Kevin De Bruyne',series:'2023/24 Topps Chrome Merlin UCL Mystic Nights',insert:'MN-15',grade:'8.5',rating:'NM-MT',surface:'9',edges:'8.5',corners:'8',privateNote:'SECRET'};
  if(code==='SCGR2')card.player='<img src="test">';
  if(code==='SCGR4')card.code='SCGR1';
  if(code==='SCGR5')await new Promise(done=>setTimeout(done,220));
  return r.fulfill({headers,status:code==='SCGR3'?429:200,json:code==='SCGR1'?{status:'not_found'}:{status:'found',card}});
 });
 await p.goto('https://shop.test/grading'+query);
 await p.locator('#cert').waitFor();
 return {p,calls,feeds,images}
}
for(const width of [320,390,768,1370]){
 test('Single ID and service guide at width '+width,async t=>{
  const {p,calls}=await setup(t,width);
  const fits=async()=>assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  const snap=async name=>{if(process.env.SCM_TEST_SCREENSHOTS)await p.screenshot({path:path.join(process.env.SCM_TEST_SCREENSHOTS,'grading-'+width+name+'.jpg'),fullPage:true})};
  await fits();await snap('');
  assert.deepEqual(calls,[]);
  assert.equal(await p.locator('aside a').getAttribute('href'),'https://m.me/scmhobbystore');
  await p.locator('#cert').fill(' #scgr 1131 ');
  await p.locator('.go').click();
  await p.locator('#result').waitFor();
  assert.equal(await p.locator('#grade').innerText(),'8.5');
  assert.equal(await p.locator('#rating').innerText(),'NM-MT');
  assert.equal(await p.locator('#edges').innerText(),'8.5');
  assert.ok(!(await p.locator('main').innerText()).includes('SECRET'));
  assert.deepEqual(calls,[{code:'SCGR1131'}]);
  await fits();await snap('found');
  await p.locator('#share').click();
  await p.locator('#manual').waitFor();
  assert.equal(await p.locator('#permalink').inputValue(),'https://shop.test/grading?cert=SCGR1131');
  await p.locator('#clear').click();
  assert.equal(await p.locator('#result').isVisible(),false);
  assert.equal(p.url(),'https://shop.test/grading');
  await p.locator('summary').first().click();
  await fits()
 })
}
test('Serial on shared link preserves exact prefix, language and query. No injected markup.',async t=>{
 const {p,calls}=await setup(t,375,'?lang=en&cert=sgcr901&grading=1');
 await p.locator('#result').waitFor();
 assert.match(await p.locator('h1').textContent(),/Card grade/);
 assert.equal(await p.locator('#id').textContent(),'#SGCR901');
 assert.deepEqual(Object.fromEntries(new URL(await p.locator('#language').getAttribute('href')).searchParams),{lang:'vi',cert:'SGCR901',grading:'1'});
 await p.locator('#cert').fill('2');
 await p.locator('#cert').press('Enter');
 await p.locator('#result').waitFor();
 assert.equal(await p.locator('#player').textContent(),'<img src="test">');
 assert.deepEqual(calls,[{code:'SGCR901'},{code:'SCGR2'}])
});
test('Invalid, missing, mismatched, throttled and cancelled responses',async t=>{
 const {p,calls}=await setup(t,390);
 for(const [id,pattern] of [['x','Nhập mã SCGR'],['1','Chưa tìm thấy'],['3','nhiều lần'],['4','Chưa tải']]){
  await p.locator('#cert').fill(id);await p.locator('.go').click();
  await p.getByText(new RegExp(pattern)).waitFor();
  assert.equal(await p.locator('#result').isVisible(),false)
 }
 assert.equal(calls.length,3);
 await p.locator('#cert').fill('5');await p.locator('.go').click();
 await p.locator('#clear').click();
 await new Promise(resolve=>setTimeout(resolve,290));
 assert.equal(await p.locator('#result').isVisible(),false)
});

const entries='#recent-grid a.recent-card:visible';
test('Gallery preserves public order, loads only lazy front images and expands from 10 to 40 at all widths',async t=>{
 const items=samples(42);
 items[0].card.player='Example'+'x'.repeat(128);
 items[1].card.series='Set'+'g'.repeat(130);
 const {p,calls,feeds,images}=await setup(t,320,'',{items});
 const links=p.locator(entries),more=p.locator('#recent-more');
 await links.first().waitFor();
 assert.equal(await links.count(),10);
 assert.deepEqual(calls,[]);assert.equal(feeds.length,1);
 assert.equal(feeds[0].referer,undefined);
 assert.equal(feeds[0].cookie,undefined);
 assert.equal(await p.locator('#recent-grid img').first().getAttribute('loading'),'lazy');
 assert.equal(await links.first().locator('img').getAttribute('src'),api+'images/SCGR1500/'+items[0].photos+'/front.jpg');
 assert.match(await links.first().innerText(),/9\.5/);
 assert.match(await links.first().innerText(),/SCGR1500/);
 assert.deepEqual(await links.first().locator('.recent-number').allTextContents(),['10','9.5','9']);
 assert.match(await links.nth(1).innerText(),/Example 1499/);
 assert.doesNotMatch(await p.locator('#recent').innerText(),/SECRET|PRIVATE/);
 await more.click();
 assert.equal(await links.count(),40);
 assert.deepEqual(await links.evaluateAll(nodes=>nodes.map(n=>n.dataset.cert)),items.slice(0,40).map(i=>i.card.code));
 assert.ok(await links.evaluateAll(nodes=>nodes.every(n=>new URL(n.href).origin===location.origin&&
      new URL(n.href).pathname===location.pathname&&new URL(n.href).searchParams.get('cert')===n.dataset.cert)));
 for(const width of [320,390,768,1370]){
  await p.setViewportSize({width,height:810});
  assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'No overflow at '+width);
  const columns=await links.evaluateAll(nodes=>nodes.filter(n=>n.offsetTop===nodes[0].offsetTop).length);
  if(width<400)assert.equal(columns,2);else if(width>1200)assert.ok(columns>=4);
 }
 await more.click();
 assert.equal(await links.count(),10);
 assert.deepEqual(calls,[]);assert.equal(feeds.length,1);
 assert.ok(images.length>0&&images.every(img=>img.endsWith('/front.jpg')));
});
test('Selecting a recent slab opens a fresh, shareable two-sided result and Back restores the list',async t=>{
 const items=samples();
 const {p,calls,images}=await setup(t,390,'?lang=en',{items});
 const links=p.locator(entries);
 await links.first().waitFor();
 assert.match(await p.locator('#recent-title').textContent(),/Latest grading results/);
 await p.locator('#recent-more').click();
 const selected=items[28],id=selected.card.code;
 const href=new URL(await links.nth(28).getAttribute('href'),p.url());
 assert.equal(href.searchParams.get('lang'),'en');
 assert.equal(href.searchParams.get('cert'),id);
 await links.nth(28).click();
 await p.locator('#photos').waitFor();
 assert.deepEqual(calls,[{code:id}]);
 assert.equal(new URL(p.url()).searchParams.get('cert'),id);
 assert.equal(await p.locator('#cert').inputValue(),id);
 assert.equal(await p.locator('#id').textContent(),'#'+id);
 assert.equal(await p.locator('#grade').textContent(),selected.card.grade);
 assert.equal(await p.locator('#edges').textContent(),selected.card.edges);
 for(const side of ['front','back'])assert.ok(images.includes(id+'/'+selected.photos+'/'+side+'.jpg'));
 await p.locator('#photos button').first().click();
 await p.locator('#turn-photo').click();
 assert.equal(await p.locator('#enlarged img').getAttribute('src'),api+'images/'+id+'/'+selected.photos+'/back.jpg');
 await p.locator('#close-photo').click();
 await p.goBack();
 await p.locator('#result').waitFor({state:'hidden'});
 assert.equal(new URL(p.url()).searchParams.has('cert'),false);
 assert.equal(await links.count(),40);
});
test('Private fields, bogus links and invalid photo versions stay out of the gallery',async t=>{
 const items=samples(9);
 items[0].card.player='<img src="bad">';
 delete items[0].photos;
 items[1].photos='../../example';
 items[2].card.code='SCGR42/../../wrong';
 items[3].card.code=items[0].card.code;
 items[4].card.grade='12';
 items[5].card.code='SCGR000';
 items[6].card.series='';
 items[7].card.player='';
 const {p,images}=await setup(t,390,'',{items});
 const links=p.locator(entries);
 await links.first().waitFor();
 assert.deepEqual(await links.evaluateAll(nodes=>nodes.map(n=>n.dataset.cert)),['SCGR1500','SGCR1499','SCGR1492']);
 assert.equal(await links.first().locator('img').count(),0);
 assert.equal(await links.nth(1).locator('img').count(),0);
 assert.doesNotMatch(await p.locator('#recent').innerText(),/PRIVATE|SECRET|\.\.\//);
 assert.equal(await p.locator('#recent-more').isVisible(),false);
 assert.ok(images.every(path=>path.startsWith('SCGR1492/')));
 await links.first().click();
 await p.locator('#result').waitFor();
 assert.equal(await p.locator('#photos').isVisible(),false);
 assert.equal(await p.locator('#player').textContent(),items[0].card.player);
});
test('A slow or failed gallery cannot block manual lookup. Retry leaves the existing result intact',async t=>{
 const items=samples(3);
 let resolve;
 const waiting=new Promise(done=>{resolve=done});
 const feed=n=>n===1?waiting:{json:{items}};
 const {p,calls,feeds}=await setup(t,390,'',{items,feed});
 try{
  await p.locator('#cert').fill('1131');
  await p.locator('.go').click();
  await p.locator('#result').waitFor();
  assert.equal(await p.locator('#id').innerText(),'#SCGR1131');
  assert.equal(await p.locator(entries).count(),0);
 }finally{resolve({status:503,json:{error:'PRIVATE'}})}
 await p.locator('#recent-retry').click();
 await p.locator(entries).first().waitFor();
 assert.equal(await p.locator(entries).count(),3);
 assert.equal(feeds.length,2);
 assert.deepEqual(calls,[{code:'SCGR1131'}]);
 assert.equal(await p.locator('#id').innerText(),'#SCGR1131');
 assert.doesNotMatch(await p.locator('main').innerText(),/PRIVATE|SECRET/);
});
test('An unavailable front photo does not prevent a valid grade from being opened',async t=>{
 const items=samples(1),[{card,photos}]=items;
 const {p}=await setup(t,320,'',{items,broken:card.code+'/'+photos+'/front.jpg'});
 const link=p.locator(entries).first();await link.waitFor();
 await link.scrollIntoViewIfNeeded();
 await link.locator('img').waitFor({state:'hidden'});
 assert.ok((await link.innerText()).includes(card.code));
 assert.ok((await link.innerText()).includes(card.grade));
 await link.click();
 await p.locator('#result').waitFor();
 assert.equal(await p.locator('#grade').innerText(),card.grade);
});
