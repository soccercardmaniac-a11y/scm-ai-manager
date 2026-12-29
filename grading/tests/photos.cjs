// Runs the real admin entry, camera, role boundaries and public view offline.
const {test,before,after}=require('node:test'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path');
const file=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8');
const headers={'access-control-allow-origin':'https://shop.test','access-control-allow-methods':'POST,OPTIONS','access-control-allow-headers':'content-type'};
const source='https://scm-ai-manager.onrender.com/scm/grading/';
const pages=[111111111,555555555],challenge='a'.repeat(48);
const card={code:'SCGR1131',player:'Example player',grade:'8.5',series:'Example series',insert:'Test',rating:'NM-MT',surface:'9',edges:'8.5',corners:'8'};
const revision='a'.repeat(64),token='f'.repeat(32);
const item={...card,revision,by:'44',time:1771149559,stale:false};
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>browser?.close());
async function setup(t,who='owner',width=360){
 const errors=[],calls=[],gallery=[],p=await browser.newPage({viewport:{width,height:790},hasTouch:true,isMobile:true});
 p.setDefaultTimeout(5000);
 p.on('pageerror',e=>errors.push(e.message));p.on('dialog',d=>d.accept());
 t.after(async()=>{await p.close();assert.deepEqual(errors,[])});
 const png=await p.evaluate(()=>{
  const c=document.createElement('canvas');c.width=360;c.height=630;
  const ctx=c.getContext('2d');ctx.fillStyle='#19869b';ctx.fillRect(0,0,c.width,c.height);
  return c.toDataURL('image/jpeg').split(',')[1]
 });
 const status={queue:[item],count:0,published:[],obsolete:[]};
 await p.addInitScript(()=>Object.defineProperty(window,'BarcodeDetector',{value:undefined,configurable:true}));
 await p.route('**/*',r=>{
  const q=r.request(),url=new URL(q.url()),json=data=>r.fulfill({headers,json:data});
  if(q.method()==='OPTIONS')return r.fulfill({status:204,headers});
  if(url.pathname==='/grading'){
   const module=who==='public'?'view':'admin';
   return r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><body style="margin:0"><div id="host"></div><script type=module>import {mount} from "'+source+module+'.js";mount(document.querySelector("#host"))</script>'})
  }
  if(url.pathname==='/dau-gia'){
   const n=Number(url.searchParams.get('page'));
   if(pages.includes(n))return r.fulfill({contentType:'text/html',body:who==='guest'?'':'<template id="sl-proof">77.'+n+'.'+'a'.repeat(64)+'</template>'})
  }
  if(url.pathname==='/scm/auction/v1'&&q.postDataJSON().op==='challenge')return json({pages,challenge});
  if(who==='public'&&q.url()===source+'recent'&&q.method()==='GET')return json({items:[]});
  if(q.url()===source+'lookup')return json({status:'found',card,photos:token});
  if(q.url().startsWith(source+'images/'+card.code+'/'+token+'/')){
   gallery.push(url.pathname.split('/').pop());
   return r.fulfill({headers,contentType:'image/jpeg',body:Buffer.from(png,'base64')})
  }
  if(q.url()===source+'manage'){
   const body=q.postDataJSON(),op=body.op;
   if(body.proof?.challenge!==challenge||body.proof?.responses?.length!==2)errors.push('Missing proof');
   calls.push(op);
   if(op==='photo_access')return json({owner:who==='owner',allowed:['owner','staff'].includes(who),cid:'77'});
   if(op==='photo_status')return json(status);
   if(op==='photo_card'&&body.code===card.code)return json({card,revision});
   if(op==='photo_review'&&body.code===card.code)return json({card,revision,pending:true,stale:false,published:false,front:png,back:png});
   if(op==='photo_approve'&&body.revision===revision&&body.code===card.code){status.queue=[];return json({ok:true})}
   errors.push(op);return r.abort()
  }
  const name=url.pathname.split('/').pop();
  if(q.url()===source+name&&['admin.js','photos.js','camera.js','crop.js','qr-reader.js','view.js'].includes(name)){
   const body=name==='qr-reader.js'?'const module={exports:{}},exports=module.exports;\n'+file('vendor/jsQR.js')+'\nexport default module.exports;':file(name).replace('__GRADING_CSS__',()=>JSON.stringify(file('view.css')));
   return r.fulfill({headers,contentType:'text/javascript',body})
  }
  errors.push(url.pathname);return r.abort()
 });
 await p.goto('https://shop.test/grading?'+(who==='public'?'cert=SCGR1131':'manage=1&photos=1'));
 return {p,calls,gallery}
}
test('Owner reviews a complete pair, then opens the shared access panel on mobile',async t=>{
 const {p,calls}=await setup(t,'owner',320);
 await p.locator('#code').waitFor();
 const fits=async()=>assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await fits();
 await p.locator('[data-id=review]').click();await p.locator('.record').click();
 await p.locator('.image').first().click();await fits();
 const approve=p.getByText('Duyệt và đăng',{exact:true});assert.ok(await approve.isDisabled());
 await p.locator('input[type=checkbox]').check();await approve.click();
 await p.getByText('Đã đăng ảnh SCGR1131').waitFor();assert.ok(calls.includes('photo_approve'));
 const before=calls.slice();
 await p.locator('[data-id=staff]').click();
 const link=p.getByRole('link',{name:'Đối tác và nhân viên'});
 assert.equal(await link.getAttribute('href'),'/dau-gia?doi-tac=1#phan-quyen');
 await p.getByText(/Tra cứu email tài khoản SCM/).waitFor();
 assert.equal(await p.locator('input[readonly]').count(),0);
 assert.deepEqual(calls,before);await fits();
 await p.locator('[data-id=camera]').click();await p.locator('#code').waitFor();
 assert.equal(await p.locator('#code').count(),1);
});
test('Guests sign in and non-staff members get contact guidance without an application flow',async t=>{
 let {p,calls}=await setup(t,'guest');
 await p.getByText('Đăng nhập',{exact:true}).waitFor();assert.deepEqual(calls,[]);
 ({p,calls}=await setup(t,'member'));
 await p.getByText(/liên hệ chủ cửa hàng.*email/).waitFor();
 assert.deepEqual(calls,['photo_access']);
 assert.equal(await p.locator('button,#code,[href*="phan-quyen"]').count(),0);
 assert.doesNotMatch(await p.locator('main').innerText(),/#77|gửi yêu cầu/i)
});
test('Staff sees camera only, real local QR decoder reads SCGR1131 without native detection',async t=>{
 const {p,calls}=await setup(t,'staff');
 await p.locator('#code').waitFor();assert.equal(await p.locator('[data-id=review]').count(),0);
 assert.equal(await p.locator('[data-id=staff],[href*="phan-quyen"]').count(),0);
 const base64=await p.evaluate(()=>{
  // Fixed QR v1 L for synthetic lookup fixture. One bit per cell, MSB first.
  const matrix=[2082175,1065281,1528925,1524061,1526621,1068609,2086271,5120,1963460,8858,1595099,1250193,1632853,5200,2088219,1070146,1529180,1524378,1529553,1072010,2086619];
  const c=document.createElement('canvas');c.width=c.height=348;
  const ctx=c.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,348,348);ctx.fillStyle='#000';
  matrix.forEach((line,y)=>{for(let x=0;x<21;x++)if((line>>(20-x))&1)ctx.fillRect(48+12*x,48+12*y,12,12)});
  return c.toDataURL().split(',')[1]
 });
 await p.locator('#qrfile').setInputFiles({name:'QR.png',mimeType:'image/png',buffer:Buffer.from(base64,'base64')});
 await p.locator('#confirm').waitFor();assert.deepEqual(calls,['photo_access','photo_card'])
});
test('Public view shows the approved pair, allows zoom, resets when ID changes',async t=>{
 const {p,calls,gallery}=await setup(t,'public');
 const front=p.locator('#photos button').first();await front.waitFor();
 assert.deepEqual(gallery.sort(),['back.jpg','front.jpg']);assert.deepEqual(calls,[]);
 await front.click();await p.locator('#turn-photo').click();assert.match(await p.locator('#side-title').innerText(),/Mặt sau/);
 await p.locator('#close-photo').click();await p.locator('#cert').fill('113');
 assert.equal(await p.locator('#photos img').count(),0);assert.equal(await p.locator('#enlarged img').getAttribute('src'),null)
});
