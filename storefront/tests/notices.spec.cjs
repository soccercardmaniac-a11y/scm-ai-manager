const fs=require('node:fs'),assert=require('node:assert/strict'),test=require('node:test'),{chromium}=require('playwright');
const read=name=>fs.readFileSync(__dirname+'/../'+name,'utf8');
const site='https://scmhobbystore.com',service='https://scm-ai-manager.onrender.com';
const moduleBody=read('notice-panel.js')+'\n;\n'+read('notices.js');
const header=read('notice-bell.bwt').replace(/\{% if customer %\}([\s\S]*?)(?:\{% else %\}[\s\S]*?)?\{% endif %\}/g,'$1').replace('{{ customer.id }}','123');
const html='<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width">'+
 '<style>body{margin:0;background:#fafafa;font-family:Arial}.s-bar{padding:14px;background:#071426}'+read('notice-bell.css')+
 '</style><div class="s-bar">'+header+'</div><div id="sc89"><nav class="ca-nav"><ul class="ca-list"></ul></nav></div>'+
 '<script type="module" src="'+service+'/scm/notices.js?v=1"></script>';
const fake=[
 ['bid','Bạn đã bị vượt giá','Thẻ số 01 · Giá mới 130.000₫','/dau-gia?page=10001'],
 ['offer','Shop đã chấp nhận đề nghị','SCM Toploader · 30.000₫','/account#scm-offers'],
 ['shipping','Đang vận chuyển','Mã vận đơn SPX000111','/account/orders'],
 ['order','Đặt hàng thành công','Đơn #1107','/account/orders']
].map(([kind,title,body,target],index)=>({kind,title,body,target,id:index+1,at:1798613712-index*1800,read:false}));
async function start(t,{hash='',width=390,language='vi',different=false,empty=false}={}){
 const browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width,height:820}});
 page.setDefaultTimeout(5000);
 let items=empty?[]:structuredClone(fake),errors=[],calls=[],extra=true;
 page.on('pageerror',e=>errors.push(e.message));
 const headers={'Access-Control-Allow-Origin':site,'Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST, OPTIONS'};
 await page.route('**/*',async route=>{
  const request=route.request(),u=new URL(request.url());
  if(request.resourceType()==='document')return route.fulfill({contentType:'text/html',body:html});
  if(request.method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(u.pathname==='/scm/notices.js')return route.fulfill({headers,contentType:'text/javascript',body:moduleBody});
  if(u.pathname==='/scm/auction/v1')return route.fulfill({headers,json:{challenge:'c'.repeat(48),pages:[122222222,622222222]}});
  if(u.pathname==='/dau-gia')return route.fulfill({contentType:'text/html',body:'<template id="sl-proof">'+(different?'124':'123')+'.'+u.searchParams.get('page')+'.'+'a'.repeat(64)+'</template>'});
  if(u.pathname==='/scm/notices'){
   assert.equal(request.method(),'POST');assert.ok(!request.headers().referer&&!request.headers().cookie);
   const d=request.postDataJSON();assert.equal(d.proof.responses.length,2);assert.ok(!('cid' in d));calls.push(d);
   if(d.op==='read'){
    for(const i of items)if(d.ids.includes(i.id))i.read=true;
    if(extra&&d.ids.length>1){items.unshift({...fake[0],id:11,title:'Có thông báo mới'});extra=false}
   }
   const result={unread:items.filter(i=>!i.read).length};
   if(d.op!=='count')result.items=items;
   return route.fulfill({headers,json:result})
  }
  return route.abort()
 });
 await page.goto(site+'/account?lang='+language+hash);
 return {page,errors,calls}
}
test('Badge, filters, handling a concurrent update, deep link and read persistence',async t=>{
 const {page,errors,calls}=await start(t);
 await page.locator('#sc-notice-bell span').getByText('4',{exact:true}).or(page.locator('#sc-notice-bell span:text-is("4")')).first().waitFor();
 assert.equal(calls[0].op,'count');
 await page.locator('#sc-notice-bell').click();
 await page.getByText('Đặt hàng thành công').waitFor();
 assert.equal(await page.locator('.row.unread').count(),4);
 if(process.env.SCM_UI_CAPTURE)await page.screenshot({path:process.env.SCM_UI_CAPTURE});
 await page.getByRole('combobox').selectOption('shipping');
 assert.equal(await page.locator('.row').count(),1);
 await page.getByRole('combobox').selectOption('');
 assert.ok(!calls.some(c=>c.op==='read'));
 await page.getByRole('button',{name:'Đánh dấu tất cả đã đọc'}).click();
 await page.getByText('Có thông báo mới').waitFor();
 assert.equal(await page.locator('.row.unread').count(),1);
 assert.deepEqual(calls.find(c=>c.op==='read').ids,[1,2,3,4]);
 await page.keyboard.press('Escape');
 await page.locator('#sc89 a[href="#scm-notices"]').click();
 await page.getByText('Có thông báo mới').click();
 await page.waitForURL('**/dau-gia?page=10001');
 assert.deepEqual(calls.filter(c=>c.op==='read').at(-1).ids,[11]);
 assert.deepEqual(errors,[])
});
test('Full account link opens correct list. Signed account mismatch hides private items',async t=>{
 const {page,calls,errors}=await start(t,{hash:'#scm-notices',width:320,different:true});
 await page.getByText(/Phiên đăng nhập đã thay đổi/).waitFor();
 assert.deepEqual(calls,[]);assert.equal(await page.locator('.row').count(),0);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),320);
 assert.deepEqual(errors,[])
});
test('Desktop empty state with English controls and retry',async t=>{
 const {page,calls,errors}=await start(t,{hash:'#scm-notices',width:1280,language:'en',empty:true});
 await page.getByText('No notifications yet').waitFor();
 await page.getByRole('button',{name:'Refresh'}).click();
 await page.getByText('No notifications yet').waitFor();
 assert.deepEqual(calls.map(c=>c.op),['list','list']);
 assert.deepEqual(errors,[])
});
