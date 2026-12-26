// Local synthetic fixture only. No network. Expose the closed shadow root for test assertions.
const {test,before,after}=require('node:test'), assert=require('node:assert/strict');
const {chromium}=require('playwright');
const fs=require('node:fs'), path=require('node:path');
const source=['discount.js','assistant.js'].map(name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8')).join('\n')
  .replace("mode:'closed'","mode:'open'");
const root='https://scmgroup.mysapo.net/admin/orders/12#scm-ship-spx';
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});});
after(async()=>{await browser?.close();});
async function fixture(t,opts={}){
  const page=await browser.newPage();t.after(()=>page.close());page.setDefaultTimeout(7000);
  const markup=`<!doctype html><meta charset="UTF-8">
    <button type="button" onclick="document.querySelector('dialog').showModal()">Đẩy vận chuyển</button>
    <button type="button" onclick="unsafe()">Yêu cầu đóng gói</button>
    <button type="button" onclick="unsafe()">Áp dụng</button>
    <dialog><h3>Đẩy qua đối tác vận chuyển</h3><form>
      <h4>Vận chuyển tích hợp</h4>
      <label>Tiền thu hộ COD <input id="cod" value="${opts.cod??'0đ'}"></label>
      <label>Khối lượng <input type="number" value="1" id="g">g</label>
      <label><input type="radio" name="ship" onclick="unsafe()">SPX Express</label>
      <label><input type="radio" name="ship" id="spx">SPX Express · Sapo Express</label>
      <p>Phí vận chuyển gốc 30.000đ</p>
      <button type="button" aria-controls="offers" onclick="document.querySelector('#offers').hidden=false">Chọn mã giảm giá</button>
      <div role="dialog" id="offers" hidden><h4>Mã giảm giá</h4>
        <label><input type="radio" name="offer" disabled>Giảm 25.000đ · Không đủ điều kiện</label>
        <label><input type="radio" name="offer">Giảm 5.000đ · Khả dụng</label>
        <label><input type="radio" name="offer" id="best">Giảm 50% tối đa 12.000đ · ${opts.unknown?'HSD chưa rõ':'Đủ điều kiện'}</label>
        <button type="${opts.apply||'button'}" onclick="window.applied++">Áp dụng</button>
      </div>
      <button type="submit" onclick="unsafe()">Đẩy vận chuyển</button>
      <button type="button" onclick="unsafe()">Tạo đơn giao hàng</button>
    </form></dialog>
    <script>window.applied=window.bad=0;function unsafe(){window.bad++};document.addEventListener('submit',e=>{unsafe();e.preventDefault()})</script>`;
  await page.route('**/*',route=>route.request().isNavigationRequest()?route.fulfill({contentType:'text/html',body:markup}):route.abort());
  await page.goto(opts.url||root);
  await page.addScriptTag({content:source});return page;
}
async function prepare(page){
  await page.locator('#grams').fill('370');await page.locator('#checked').check();await page.locator('#prepare').click();
  await page.locator('#prepare:enabled').waitFor();
  return page.evaluate(()=>[document.querySelector('#g').value,document.querySelector('#spx').checked,document.querySelector('#best').checked,window.applied,window.bad]);
}
test('Requires exact host, positive numeric order ID, opt-in hash and active path',async t=>{
  for(const url of [root.split('#')[0],root.replace('scmgroup','other'),root.replace('12','abc'),root+'x',root.replace('12','12?x')]){
    const page=await fixture(t,{url});assert.equal(await page.locator('#scm-ship-helper').count(),0);
  }
});
test('Only fill draft, pick SPX under Sapo Express, apply highest eligible code and never submit',async t=>{
  const page=await fixture(t);assert.deepEqual(await prepare(page),['370',true,true,1,0]);
});
test('Stop on COD or ambiguous offers, never submit',async t=>{
  assert.deepEqual(await prepare(await fixture(t,{cod:'10.000đ'})),['1',false,false,0,0]);
  assert.deepEqual(await prepare(await fixture(t,{unknown:true})),['370',true,false,0,0]);
  assert.deepEqual(await prepare(await fixture(t,{apply:'submit'})),['370',true,true,0,0]);
});
test('No changes after a different order is loaded',async t=>{
  const page=await fixture(t);
  await page.evaluate(()=>history.pushState({},'','/admin/orders/13#scm-ship-spx'));
  await page.locator('#scm-ship-helper').waitFor({state:'detached'});
  assert.equal(await page.locator('dialog').isVisible(),false);
});
test('Fill only an editable, unambiguous blank COD after a trusted prepaid confirmation',async t=>{
  const page=await fixture(t,{cod:''});
  await page.locator('#grams').fill('370');
  await page.locator('#prepare').click();
  assert.equal(await page.locator('dialog').isVisible(),false);
  await page.locator('#checked').check();
  await page.locator('#prepare').evaluate(el=>el.click());
  assert.equal(await page.locator('dialog').isVisible(),false);
  assert.deepEqual(await prepare(page),['370',true,true,1,0]);
  assert.equal(await page.locator('#cod').inputValue(),'0');
});
test('Never change nonzero, disabled, readonly, placeholder amount or duplicate COD',async t=>{
  for (const flag of ['nonzero','disabled','readOnly','placeholder','duplicate']) {
    const page=await fixture(t,{cod:flag==='nonzero'?'10.000đ':''});
    await page.locator('#cod').evaluate((el,f)=>{
      if (f==='duplicate') el.parentNode.after(el.parentNode.cloneNode(true));
      else if (f==='placeholder') el.placeholder='10.000đ';
      else if(f!=='nonzero') el[f]=true;
    },flag);
    assert.deepEqual(await prepare(page),['1',false,false,0,0]);
    assert.equal(await page.locator('#cod').first().inputValue(),flag==='nonzero'?'10.000đ':'');
  }
});
test('Explicit SPX direct hash selects only direct, even with a Sapo and unqualified SPX alternative',async t=>{
 const p=await fixture(t,{url:root+'-direct'});
 await p.locator('#spx').evaluate(el=>el.parentNode.insertAdjacentHTML('afterend','<label><input type="radio" name="ship" id="direct">SPX Express (kết nối trực tiếp)</label>'));
 assert.equal(await p.locator('#channel').inputValue(),'direct');
 assert.deepEqual(await prepare(p),['370',false,true,1,0]);
 assert.ok(await p.locator('#direct').isChecked());
 assert.match(await p.locator('#hint').innerText(),/sau giảm 18\.000đ/);
});
test('Explicit staff channel change resets confirmation, no silent carrier crossover',async t=>{
 const p=await fixture(t);
 assert.equal(await p.locator('#channel').inputValue(),'sapo');
 await p.locator('#checked').check();
 await p.locator('#channel').selectOption('direct');
 assert.equal(await p.locator('#checked').isChecked(),false);
 await p.locator('#spx').evaluate(el=>el.parentNode.insertAdjacentHTML('afterend','<fieldset><legend>Kết nối trực tiếp</legend><label><input type="radio" name="ship" id="direct">SPX Express</label></fieldset>'));
 assert.deepEqual(await prepare(p),['370',false,true,1,0]);
 assert.ok(await p.locator('#direct').isChecked());
});
test('Direct never inferred from a generic SPX label or a conflicting provider',async t=>{
 const p=await fixture(t,{url:root+'-direct'});
 await p.locator('#spx').evaluate(el=>el.parentNode.insertAdjacentHTML('afterend','<label><input type="radio" name="ship" onclick="unsafe()">SPX Express · Trực tiếp · Sapo Express</label>'));
 assert.deepEqual(await prepare(p),['370',false,false,0,0]);
 assert.match(await p.locator('#hint').innerText(),/Chưa áp mã/);
});
test('Competing direct accounts, active wrong provider and conflicting quotes block voucher application',async t=>{
 const p=await fixture(t,{url:root+'-direct'}),q=await fixture(t,{url:root+'-direct'}),r=await fixture(t);
 const extra='<label><input type="radio" name="ship" onclick="unsafe()">SPX Express · Trực tiếp</label>';
 await p.locator('#spx').evaluate((el,s)=>el.parentNode.insertAdjacentHTML('afterend',s+s),extra);
 await q.locator('#spx').evaluate((el,s)=>{el.checked=true;el.parentNode.insertAdjacentHTML('afterend',s)},extra);
 await r.locator('#spx').evaluate(el=>el.parentNode.insertAdjacentHTML('afterend','<p>Phí vận chuyển gốc 20.000đ</p>'));
 assert.deepEqual(await Promise.all([prepare(p),prepare(q),prepare(r)]),[['370',false,false,0,0],['370',true,false,0,0],['370',true,false,0,0]]);
});
