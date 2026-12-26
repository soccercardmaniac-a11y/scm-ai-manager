/* Offline public Grading checks. A local route intercepts every browser request. */
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs');
const {chromium}=require('playwright');
const source=ext=>fs.readFileSync(path.join(__dirname,'../view.'+ext),'utf8');
const js=source('js').replace('__GRADING_CSS__',()=>JSON.stringify(source('css')));
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>browser?.close());
async function setup(t,width,query=''){
 const calls=[],errors=[];
 const p=await browser.newPage({viewport:{width,height:width>700?930:810}});
 t.after(async()=>{await p.close();assert.deepEqual(errors,[])});
 p.setDefaultTimeout(3000);
 p.on('pageerror',e=>errors.push(e.message));
 await p.route('**/*',async r=>{
  const q=r.request(),url=new URL(q.url());
  const headers={'access-control-allow-origin':'https://shop.test','access-control-allow-headers':'content-type','access-control-allow-methods':'POST, OPTIONS'};
  if(url.host==='shop.test'&&url.pathname==='/grading')return r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><body style="margin:0"><div id="host"></div><script type="module">'+js+';mount(document.querySelector("#host"))</script>'});
  if(q.url()!=='https://scm-ai-manager.onrender.com/scm/grading/lookup'){errors.push(q.url());return r.abort()}
  if(q.method()==='OPTIONS')return r.fulfill({status:204,headers});
  assert.equal(q.method(),'POST');
  assert.equal(q.headers()['referer'],undefined);
  const {code}=q.postDataJSON();calls.push(q.postDataJSON());
  const card={code,player:'Kevin De Bruyne',series:'2023/24 Topps Chrome Merlin UCL Mystic Nights',insert:'MN-15',grade:'8.5',rating:'NM-MT',surface:'9',edges:'8.5',corners:'8',privateNote:'SECRET'};
  if(code==='SCGR2')card.player='<img src="test">';
  if(code==='SCGR4')card.code='SCGR1';
  if(code==='SCGR5')await new Promise(done=>setTimeout(done,220));
  return r.fulfill({headers,status:code==='SCGR3'?429:200,json:code==='SCGR1'?{status:'not_found'}:{status:'found',card}});
 });
 await p.goto('https://shop.test/grading'+query);
 await p.locator('#cert').waitFor();
 return {p,calls}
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
