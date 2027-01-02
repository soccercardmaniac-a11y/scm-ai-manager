// Isolated storefront. All catalogue, account and auction calls stay in this fixture.
const fs=require('node:fs'),assert=require('node:assert/strict'),test=require('node:test'),{chromium}=require('playwright');
const js=fs.readFileSync(__dirname+'/../collector.js','utf8');
const now=Date.UTC(2027,0,3,10)/1000;
const lot=(shareCode,seconds)=>({shareCode,end:now+seconds,price:85001,title:'SCM Premier League · '+shareCode});
async function home(t,width,{en=false,member=false}={}){
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width,height:900}});
 page.setDefaultTimeout(5000);
 const changes=[],errors=[],items=[];
 page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
 const html='<!doctype html><meta charset="utf-8"><body>'+
  (member?'<div id="sc-notice-bell" data-customer="123"></div>':'')+
  '<section class="sc-retail"></section><section class="sc-live" data-sc-kind="home"></section>';
 await page.route('**/*',r=>{
  const req=r.request(),u=new URL(req.url());
  const json=data=>r.fulfill({headers:{'access-control-allow-origin':'*'},json:data});
  if(req.isNavigationRequest())return r.fulfill({contentType:'text/html',body:html});
  if(u.pathname==='/scm/auction/featured.json')return json({now,lots:[lot('10002',7200),lot('10003',-5),lot('10001',3600)]});
  if(u.pathname==='/scm/collect'&&req.method()==='GET')return json([{url:'/abc',available:true,price:5000,categories:[],types:[]}]);
  if(member&&u.pathname==='/scm/auction/v1')return json({challenge:'a'.repeat(48),pages:[100000001,100000002]});
  if(member&&u.pathname==='/dau-gia')return r.fulfill({body:'<template id="sl-proof">123.'+u.searchParams.get('page')+'.'+'a'.repeat(64)+'</template>'});
  if(member&&u.pathname==='/scm/collect'&&req.method()==='POST'){
   const {proof,...cmd}=req.postDataJSON(),{kind,ref,email,lang}=cmd;
   if(cmd.op!=='mine')changes.push(cmd);
   if(cmd.op==='follow')items.push({kind,ref,filters:email?{email,lang}:{}});
   if(cmd.op==='unfollow')items.splice(items.findIndex(x=>x.kind===kind&&x.ref===ref),1);
   return json({items})
  }
  return r.abort()
 });
 await page.goto('https://example.test/'+(en?'?lang=en':''));
 await page.addScriptTag({content:js});
 const cards=page.locator('.sx-card').filter({has:page.locator('.sx-countdown')});
 await cards.first().waitFor();
 return {cards,page,changes}
}
for(const [width,en] of [[1440,false],[375,false],[320,false],[375,true]])test('Ending soon actions '+width+(en?' EN':' VI'),async t=>{
 const {cards,page}=await home(t,width,{en});
 assert.equal(await cards.count(),2);
 for(const [i,id] of ['10001','10002'].entries()){
  const card=cards.nth(i),actions=card.locator('.sx-bid-actions');
  const bid=actions.locator('a.sx-go'),remind=actions.locator('button[data-sx-kind="sale"]');
  assert.equal((await bid.textContent()).trim(),en?'Bid':'Đấu giá');
  assert.equal(await bid.getAttribute('href'),'/dau-gia?page='+id+(en?'&lang=en':''));
  assert.equal(await remind.getAttribute('data-sx-ref'),id);
  assert.match(await remind.getAttribute('aria-label'),en?/(?=.*email)(?=.*10 min)/i:/(?=.*Nhắc qua email)(?=.*10 phút)/i);
  const [box,a,b]=await Promise.all([card,bid,remind].map(n=>n.boundingBox()));
  assert.ok(a.x+a.width<=b.x+1&&Math.abs(a.y-b.y)<4,'side-by-side actions');
  for(const ctrl of [bid,remind]){
   assert.ok(await ctrl.isVisible());
   assert.ok(await ctrl.evaluate(n=>n.scrollWidth<=n.clientWidth+1&&n.scrollHeight<=n.clientHeight+1),'button text fits');
   const p=await ctrl.boundingBox();
   assert.ok(p.x>=box.x&&p.x+p.width<=box.x+box.width+1&&p.y+p.height<=box.y+box.height+1,'actions fit inside card')
  }
 }
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 if(width===320){
  await cards.first().locator('[data-sx-kind="sale"]').click();
  await page.waitForURL('https://example.test/account/login?**');
  assert.equal(new URL(page.url()).searchParams.get('returnUrl'),'/')
 }
});
test('Email reminders can be enabled and removed without changing the favourite',async t=>{
 const {cards,changes}=await home(t,375,{member:true});
 const first=cards.first(),heart=first.locator('[data-sx-kind="lot"]'),remind=first.locator('[data-sx-kind="sale"]');
 await heart.click();await first.locator('[data-sx-kind="lot"][aria-pressed="true"]').waitFor();
 await remind.click();await first.locator('[data-sx-kind="sale"][aria-pressed="true"]').waitFor();
 assert.equal(await cards.nth(1).locator('[data-sx-kind="sale"]').getAttribute('aria-pressed'),'false');
 await remind.click();await first.locator('[data-sx-kind="sale"][aria-pressed="false"]').waitFor();
 assert.equal(await heart.getAttribute('aria-pressed'),'true');
 assert.deepEqual(changes,[{op:'follow',kind:'lot',ref:'10001'},
  {op:'follow',kind:'sale',ref:'10001',email:true,lang:'vi'},
  {op:'unfollow',kind:'sale',ref:'10001'}])
});
