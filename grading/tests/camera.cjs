// Isolated mobile browser tests. Generated canvas placeholders only.
const {before,after,test}=require('node:test');
const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>browser?.close());
async function setup(t,width=360,en=false){
 const p=await browser.newPage({viewport:{width,height:780},hasTouch:true,isMobile:true}),errors=[];
 p.setDefaultTimeout(4500);p.on('pageerror',e=>errors.push(e.message));
 t.after(async()=>{await p.close();assert.deepEqual(errors,[])});
 await p.route('**/*',route=>{
  let file=new URL(route.request().url()).pathname.slice(1);
  if(!file)return route.fulfill({contentType:'text/html',body:'<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><body style="background:#edf4fb;padding:8px"><div id="app"></div>'});
  if(['camera.js','crop.js'].includes(file))return route.fulfill({contentType:'text/javascript',body:fs.readFileSync(path.join(__dirname,'..',file),'utf8')});
  if(file==='qr-reader.js')return route.fulfill({contentType:'text/javascript',body:'export default () => ({data:window.qrData})'});
  route.abort()
 });
 await p.goto('https://test.invalid/');
 await p.evaluate(async en=>{
  window.calls=[];window.holder=document.createElement('div');
  Object.defineProperty(window,'BarcodeDetector',{value:undefined,configurable:true});
  document.querySelector('#app').attachShadow({mode:'open'}).append(holder);
  const {mountCamera}=await import('/camera.js');
  window.cleanup=mountCamera(holder,{owner:false,en,request:async(op,body)=>{
   calls.push([op,body]);
   if(window.fail)throw Error(window.fail);
   if(op==='photo_card')return {card:{code:body.code,grade:'8.5',rating:'NM-MT',series:'2024/25 Topps Chrome',player:'Test Player',insert:'Test set'},pending:!!window.pending,revision:'version-a'};
   if(op==='photo_submit')return {ok:true};
   throw Error('unsupported')
  }})
 },en);
 return p
}
async function file(p,kind){
 const b64=await p.evaluate(kind=>{
  const c=document.createElement('canvas');c.width=1152;c.height=1500;
  const ctx=c.getContext('2d');
  ctx.fillStyle=kind?'#123952':'#f5f1df';ctx.fillRect(0,0,c.width,c.height);
  if(kind!==2){
   ctx.fillStyle='#bbb';ctx.fillRect(176,75,800,1350);
   ctx.fillStyle='#eef';ctx.fillRect(187,86,778,1327);
   ctx.fillStyle='#172034';ctx.fillRect(208,109,736,160);
   ctx.fillStyle='#5dd';ctx.fillRect(805,135,114,104);
   ctx.fillStyle=kind?'#4b1b3b':'#16384a';ctx.fillRect(236,358,680,970);
   if(kind===3){
    const bits=ctx.getImageData(236,358,680,970);
    for(let i=0;i<bits.data.length;i+=4)bits.data[i]=bits.data[i+2]=i*i%211;
    ctx.putImageData(bits,236,358)
   }
  }
  return c.toDataURL().split(',')[1]
 },kind);
 return {name:'fixture.png',mimeType:'image/png',buffer:Buffer.from(b64,'base64')}
}
async function view(p,name){
 const info=await p.evaluate(()=>[document.documentElement.clientWidth,document.documentElement.scrollWidth]);
 assert.equal(info[0],info[1]);
 if(process.env.SCM_CAMERA_SHOTS)await p.screenshot({path:path.join(process.env.SCM_CAMERA_SHOTS,name+'.png'),fullPage:true})
}
async function loadCard(p,code='1131'){
 await p.fill('#code',code);await p.click('#find');await p.click('#confirm')
}
async function capture(p){
 await loadCard(p);
 for(const i of [0,1]){
  await p.setInputFiles('#file'+i,await file(p,i));
  await p.click('#save');
 }
 await p.click('#review');await p.check('#check')
}
test('Enter, confirm, capture, retouch, review and send a single pair',async t=>{
 const p=await setup(t,393);
 await view(p,'lookup');
 await p.fill('#code','#scgr1131');await p.click('#find');
 await p.waitForSelector('#confirm');await view(p,'confirm');
 await p.click('#confirm');await view(p,'capture');
 assert.equal(await p.getAttribute('#camera0','capture'),'environment');
 assert(await p.isDisabled('#review'));
 await p.setInputFiles('#camera0',await file(p,0));
 await p.waitForSelector('#save');await view(p,'crop');
 assert(await p.isVisible('#corner0'));
 const pos=await p.locator('#corner0').boundingBox();
 await p.mouse.move(pos.x+22,pos.y+22);await p.mouse.down();
 await p.mouse.move(pos.x+30,pos.y+31);await p.mouse.up();
 assert.notEqual((await p.locator('#corner0').boundingBox()).x,pos.x);
 await p.click('#preview');assert(await p.isHidden('#corner0'));
 await view(p,'preview');
 await p.click('#save');await p.click('#edit0');await p.click('#rotate');await p.click('#cancel');
 await p.setInputFiles('#file1',await file(p,3));
 await p.click('#save');await p.click('#review');
 await view(p,'review');
 await p.click('#zoom0');assert(await p.isHidden('#zoom1'));
 await view(p,'expanded');await p.click('#zoom0');assert(await p.isVisible('#zoom1'));
 assert(await p.isDisabled('#send'));
 assert.deepEqual(await p.evaluate(()=>calls.map(a=>a[0])),['photo_card']);
 await p.check('#check');await p.click('#send');await p.waitForSelector('#next');
 assert.deepEqual(await p.evaluate(()=>calls.map(a=>a[0])),['photo_card','photo_submit']);
 const payload=await p.evaluate(()=>calls[1][1]);
 assert.equal(payload.revision,'version-a');assert.equal(payload.code,'SCGR1131');
 assert.notEqual(payload.front,payload.back);
 for(let b of [payload.front,payload.back]){
  const data=Buffer.from(b,'base64');
  assert.equal(data.readUInt16BE(),0xffd8);
  assert(data.length<=180000);assert.equal(b,data.toString('base64'))
 }
 await p.click('#next');assert.equal(await p.inputValue('#code'),'')
});
test('Manual crop, rotate, full frame and duplicate protection at 320px',async t=>{
 const p=await setup(t,320,true);
 await loadCard(p);
 const blank=await file(p,2);
 await p.setInputFiles('#file0',blank);await p.waitForSelector('#crop');
 assert(await p.isHidden('#overlay'));await view(p,'fallback');
 await p.click('#crop');await p.click('#rotate');assert(await p.isVisible('#overlay'));
 await p.click('#cancel');
 await p.setInputFiles('#file0',blank);await p.click('#save');
 await p.setInputFiles('#file1',blank);await p.click('#save');
 assert.match(await p.innerText('[role=alert]'),/same image/);
 await p.click('#cancel');await p.click('#new');await p.click('#discard');assert(await p.isVisible('#find'))
});
test('No navigation on foreign or ambiguous QR. File fallback works without native detection',async t=>{
 const p=await setup(t);
 const input=await file(p,0);
 for(let raw of ['https://example.org/grading?cert=SCGR1','https://scmhobbystore.com/grading?cert=SCGR1&cert=SCGR2','123456789','https://scmhobbystore.com/other?cert=SCGR1','https://user@scmhobbystore.com/grading?cert=SCGR1']){
  await p.evaluate(v=>window.qrData=v,raw);await p.setInputFiles('#qrfile',input);
  await p.waitForSelector('[role=alert]:not(:empty)');assert.equal(await p.evaluate(()=>calls.length),0)
 }
 await p.evaluate(()=>window.qrData='https://scmhobbystore.com/grading?cert=SCGR7&lang=en');
 await p.setInputFiles('#qrfile',input);await p.waitForSelector('#confirm');
 assert.equal(await p.innerText('#cid'),'SCGR7');assert.equal(p.url(),'https://test.invalid/')
});
test('Stop live stream on close and component disposal',async t=>{
 const p=await setup(t);
 await p.evaluate(()=>{
  window.devices=[];
  navigator.mediaDevices.getUserMedia=async()=>{
   const media=document.createElement('canvas').captureStream();window.devices.push(media);return media
  }
 });
 await p.click('#scan');await p.waitForFunction(()=>devices.length===1);await p.click('#close');
 assert.equal(await p.evaluate(()=>devices[0].getTracks()[0].readyState),'ended');
 await p.click('#scan');await p.waitForFunction(()=>devices.length===2);await p.evaluate(()=>cleanup());
 assert.equal(await p.evaluate(()=>devices[1].getTracks()[0].readyState),'ended')
});
test('Roles, pending and malformed IDs are respected',async t=>{
 const p=await setup(t);
 await p.fill('#code','javascript:foo');await p.click('#find');assert.equal(await p.evaluate(()=>calls.length),0);
 await p.evaluate(()=>window.fail='forbidden');await p.fill('#code','7');await p.click('#find');assert.match(await p.innerText('[role=alert]'),/quyền/);
 await p.evaluate(()=>{window.fail=null;window.pending=true});await p.click('#find');assert(await p.isHidden('#confirm'));
 assert.match(await p.innerText('.warn'),/chờ duyệt/)
});
test('Submission failure requires card recheck before retry',async t=>{
 const p=await setup(t);await capture(p);
 await p.evaluate(()=>window.fail='conflict');await p.click('#send');
 assert.match(await p.innerText('[role=alert]'),/thay đổi/);
 await p.evaluate(()=>window.fail=null);await p.click('#send');await p.click('#confirm');
 assert(await p.isEnabled('#review'));
 assert.deepEqual(await p.evaluate(()=>calls.map(a=>a[0])),['photo_card','photo_submit','photo_card'])
});
