/* Local-only simulation of the Sapo registration template and SMS API. */
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright');
const read=ext=>fs.readFileSync(path.join(__dirname,'../signup.'+ext),'utf8');
const css=read('css'),js=read('js');
const host='https://shop.test',api='https://scm-ai-manager.onrender.com/scm/auction/v1';
const id='c'.repeat(32),now=1893400000;
const sent={id,now,expires:now+300},ok={confirmed:true,now,expires:now+900};
const pageHTML='<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'+
 '<style>body{margin:0}.form-group{min-width:0;border:0;padding:0;margin:0 10px 10px}.form-control{box-sizing:border-box;width:100%;height:45px}'+css+'</style>'+
 '<div class="page-login pagecustome clearfix"><div id="login" class="section"><form action="/account" method="post"><div class="form-signup clearfix">'+
 '<fieldset class="form-group"><input name="lastName" value="A" type="text" required></fieldset>'+
 '<fieldset class="form-group"><input name="firstName" value="B" type="text" required></fieldset>'+
 '<fieldset class="form-group"><input type="email" name="email" id="email" class="form-control form-control-lg" placeholder="Email" required></fieldset>'+
 '<fieldset class="form-group"><input id="scm-phone" placeholder="Số điện thoại" type="tel" inputmode="tel" class="form-control form-control-comment form-control-lg" name="Phone" required><div id="scm-signup"></div></fieldset>'+
 '<fieldset class="form-group"><input type="password" class="form-control form-control-lg" name="password" id="password" placeholder="Mật khẩu" required value="local-fixture"></fieldset>'+
 '<div class="section"><button disabled data-scm-submit type="submit" class="btn btn-style btn_50">Đăng ký</button></div></div></form></div></div>'+
 '<script>'+js+'</script>';
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{if(browser)await browser.close()});
async function fixture(t,reply=(data)=>data.op==='signupRequest'?sent:ok){
 const page=await browser.newPage({viewport:{width:320,height:820},serviceWorkers:'block'});
 page.setDefaultTimeout(3500);await page.clock.install();
 const calls=[],errors=[];let submissions=0;
 const headers={'access-control-allow-origin':host,'access-control-allow-methods':'POST,OPTIONS','access-control-allow-headers':'content-type'};
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',async route=>{
  const req=route.request();
  if(req.url()===host+'/account/register'&&req.method()==='GET')return route.fulfill({contentType:'text/html',body:pageHTML});
  if(req.url()===host+'/account'&&req.method()==='POST'){submissions++;return route.fulfill({contentType:'text/html',body:'<p>Registered</p>'})}
  if(req.url()===api){
   if(req.method()==='OPTIONS')return route.fulfill({headers,status:204});
   if(req.method()!=='POST'||req.headers().cookie||req.headers().referer)errors.push('Unexpected request metadata');
   const message=req.postDataJSON();calls.push(message);
   const result=await reply(message,calls.length);
   if(!result)return route.abort();
   return route.fulfill({headers,status:result.error?400:200,json:result}).catch(()=>{})
  }
  errors.push('Unexpected route');return route.abort()
 });
 t.after(async()=>{await page.close();assert.deepEqual(errors,[])});
 await page.goto(host+'/account/register');
 const set=async(phone='+84 912 345 678',email='a@example.test')=>{
  await page.fill('#email',email);await page.fill('#scm-phone',phone)
 };
 const send=()=>page.locator('.su-send').click();
 const confirm=async(code='001234')=>{await page.fill('#scm-signup-code',code);await page.locator('.su-check').click()};
 const verified=()=>page.getByText('Đã xác minh số điện thoại',{exact:true}).waitFor();
 const disabled=()=>page.locator('[data-scm-submit]').isDisabled();
 return {page,calls,set,send,confirm,verified,disabled,submissions:()=>submissions}
}
test('signup assets are safe to inline with no form serialization, private field access or persistent storage',()=>{
 assert.doesNotMatch(js+css,/\{\{|\{%|<\/script|<\/style|innerHTML|password|FormData|serialize|localStorage|sessionStorage|document\.cookie/i);
 assert.match(js,/50000/);assert.match(js,/eOTP/)
});
test('valid phone and email required, enter, implicit and direct native submissions blocked before verification',async t=>{
 const f=await fixture(t);
 assert.equal(await f.disabled(),true);
 await f.send();assert.match(await f.page.locator('.su-status').innerText(),/email hợp lệ/);
 await f.set('123');await f.send();assert.match(await f.page.locator('.su-status').innerText(),/Việt Nam/);
 await f.set();await f.page.locator('#scm-phone').press('Enter');
 await f.page.evaluate(()=>{const form=document.querySelector('form');form.requestSubmit();form.submit()});
 assert.equal(f.submissions(),0);assert.deepEqual(f.calls,[]);assert.equal(await f.disabled(),true)
});
test('only phone and email, then request ID and six digits go to verification. Sapo submits only on explicit action',async t=>{
 const f=await fixture(t);
 await f.set();await f.send();await f.page.locator('#scm-signup-code').waitFor();
 assert.equal(await f.page.locator('#scm-phone').inputValue(),'0912345678');
 assert.equal(await f.page.evaluate(()=>document.body.scrollWidth<=innerWidth),true);
 assert.equal(await f.page.locator('#scm-signup-code').getAttribute('name'),null);
 await f.confirm('202');assert.equal(f.calls.length,1);assert.equal(await f.disabled(),true);
 await f.page.fill('#scm-signup-code','001234');await f.page.locator('#scm-signup-code').press('Enter');
 await f.verified();assert.equal(await f.disabled(),false);
 assert.deepEqual(f.calls,[{op:'signupRequest',email:'a@example.test',phone:'0912345678'},{op:'signupConfirm',id,code:'001234'}]);
 assert.equal(f.submissions(),0);assert.equal(await f.page.locator('#scm-signup-code').inputValue(),'');
 await f.page.locator('[data-scm-submit]').click();await f.page.waitForURL(host+'/account');
 assert.equal(f.submissions(),1)
});
test('wrong code is retryable, new SMS waits a minute then supersedes old ID',async t=>{
 const replacement='a'.repeat(32);
 const f=await fixture(t,(r,n)=>r.op==='signupRequest'?{...sent,id:n===1?id:replacement}:r.id===id?{error:'phone_code'}:ok);
 await f.set('0912345678');await f.send();await f.confirm();
 await f.page.getByText(/Mã chưa đúng/).waitFor();assert.equal(await f.disabled(),true);
 await f.page.clock.fastForward(57000);assert.equal(await f.page.locator('.su-send').isDisabled(),true);
 await f.page.clock.fastForward(4000);await f.send();await f.confirm();await f.verified();
 assert.equal(f.calls[3].id,replacement)
});
for(const name of ['email','Phone'])test('changing '+name+' invalidates a confirmed account, including edits immediately before native submit',async t=>{
 const f=await fixture(t);
 await f.set();await f.send();await f.confirm();await f.verified();
 await f.page.evaluate(name=>{
  const form=document.querySelector('form');
  form.querySelector('[name="'+name+'"]').value=name==='Phone'?'0987654321':'b@example.test';
  form.requestSubmit();form.submit()
 },name);
 assert.equal(await f.disabled(),true);assert.equal(f.submissions(),0);
 assert.match(await f.page.locator('.su-status').innerText(),/thay đổi/)
});
test('late reply for another address cannot unlock the current form',async t=>{
 let release;
 const f=await fixture(t,r=>r.op==='signupRequest'?sent:new Promise(resolve=>release=resolve));
 await f.set();await f.send();await f.confirm();
 await f.page.getByText('Đang kiểm tra mã…').waitFor();
 await f.page.fill('#email','b@example.test');release(ok);
 await f.page.clock.fastForward(2000);
 assert.equal(await f.disabled(),true);assert.equal(f.submissions(),0);assert.equal(f.calls.length,2)
});
test('time window counts from server response and a late verification cannot unlock signup',async t=>{
 const f=await fixture(t,r=>r.op==='signupRequest'?{...sent,expires:now+4}:ok);
 await f.set();await f.send();await f.page.locator('#scm-signup-code').waitFor();await f.page.clock.fastForward(5000);
 assert.match(await f.page.locator('.su-status').innerText(),/hết hạn/);
 assert.equal(await f.disabled(),true);assert.equal(f.calls.length,1)
});
test('expired confirmation requires revalidation before registration',async t=>{
 const f=await fixture(t,r=>r.op==='signupRequest'?sent:{...ok,expires:now+3});
 await f.set();await f.send();await f.confirm();await f.verified();
 await f.page.clock.fastForward(4200);assert.equal(await f.disabled(),true);
 assert.match(await f.page.locator('.su-status').innerText(),/hết hạn/)
});
for(const [error,expect] of [
 ['phone_invalid',/Việt Nam/],['phone_wait',/chờ một phút/],['phone_in_use',/đã được sử dụng/],
 ['invalid',/Kiểm tra lại/],['slow',/nhiều yêu cầu/],['sms_unavailable',/Chưa gửi được SMS/],['service',/kết nối/]
])test('SMS failure '+error+' does not enable registration',async t=>{
 const f=await fixture(t,()=>({error}));await f.set();await f.send();
 await f.page.locator('.su-error').waitFor();assert.match(await f.page.locator('.su-status').innerText(),expect);
 assert.equal(await f.disabled(),true);assert.equal(await f.page.locator('#scm-signup-code').isVisible(),false)
});
for(const response of [{error:'phone_attempts'},{error:'phone_expired'},{...ok,confirmed:false},{...ok,expires:now-2}])test('rejects invalid confirmation '+JSON.stringify(response),async t=>{
 const f=await fixture(t,r=>r.op==='signupRequest'?sent:response);
 await f.set();await f.send();await f.confirm();await f.page.locator('.su-error').waitFor();
 assert.equal(await f.disabled(),true);assert.equal(f.submissions(),0)
});
