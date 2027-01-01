import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
const source=readFileSync(new URL('./storefront/my-coupons.js',import.meta.url),'utf8');
const flush=()=>new Promise(done=>setImmediate(done));
const now=1798800000,expires=1798822800,code='SCM27'+'ABCDEF'.repeat(3);
const make=state=>({state,source:'ny2027',amount:10000,expires,issued:now,code});
class Node{
 constructor(tag){this.tag=tag;this.children=[];this.isConnected=true}
 setAttribute(key,value){this[key]=value}
 append(...v){this.children.push(...v)}
 prepend(...v){this.children.unshift(...v)}
 replaceChildren(...v){this.children=v}
 attachShadow(){return this.shadow=new Node('shadow')}
 showModal(){this.open=true}
 close(){this.open=false;this.onclose?.()}
 remove(){this.isConnected=false}
 all(tag){return [...(this.tag===tag?[this]:[]),...this.children.flatMap(c=>c.all(tag))]}
 get text(){return (this.textContent||'')+this.children.map(c=>c.text).join('')}
}
async function mount({states=[],hash='#ma-giam-gia',en=false,post,auth,failCopy=false}={}){
 const listeners={},calls=[],times=new Map(),copies=[],links=new Node('ul'),location={hash,pathname:'/account',search:''};
 const addEventListener=(k,fn)=>{listeners[k]=fn};
 const document={createElement:t=>new Node(t),createElementNS:(_,t)=>new Node(t),getElementById:()=>null,
  addEventListener,body:new Node('body'),createRange:()=>({selectNodeContents(){}})};
 let proofs=0;
 const install=runInNewContext(source+'\ninstallMyCoupons',{addEventListener,location,document,
  navigator:{clipboard:{writeText:async s=>{if(failCopy)throw Error();copies.push(s)}}},
  history:{replaceState(){location.hash=''}},window:{getSelection(){}},AbortController,queueMicrotask,
  setTimeout:(fn,ms)=>{times.set(ms,fn);return ms},clearTimeout:key=>times.delete(key)});
 install({account:'12',links,en,t:(a,b)=>en?b:a,auth:auth||(()=>({proofno:++proofs})),
  post:(...args)=>{calls.push(args);return post?post(...args):{now,items:states.map(make)}}});
 await flush();
 const dlg=document.body.children[0].shadow.all('dialog')[0];
 return {links,dlg,calls,copies,times,listeners,document,location,list:dlg.all('section')[0],
  link:links.all('a')[0],button:label=>dlg.all('button').find(b=>b.text===label)}
}
test('No request until clicked. Signed lookup never includes account ID. Refresh reauthenticates.',async()=>{
 const ui=await mount({hash:''});assert.equal(ui.calls.length,0);
 assert.equal(ui.link.text,'Mã giảm giá của tôi');assert.equal(ui.link.href,'#ma-giam-gia');
 ui.link.onclick({preventDefault(){}});await flush();
 assert.equal(ui.dlg.open,true);assert.match(ui.list.text,/Bạn chưa có/);
 await ui.button('Cập nhật').onclick();
 assert.equal(ui.calls.length,2);
 for(const [n,[path,body,flags]] of ui.calls.entries()){
  assert.equal(path,'notices');assert.deepEqual(JSON.parse(JSON.stringify(body)),{op:'coupons',proof:{proofno:n+1}});
  assert.equal(flags.cache,'no-store');assert.equal(flags.referrerPolicy,'no-referrer')
 }
});
test('Deep link shows correct Vietnam end time, statuses and only redeemable codes',async()=>{
 const ui=await mount({states:['active','pending','expired','unknown','used']});
 assert.equal(ui.dlg.open,true);assert.equal(ui.list.all('code').length,2);
 assert.match(ui.list.text,/23:59/);assert.match(ui.list.text,/01\/01\/2027/);
 for(const s of ['Còn hiệu lực','Đang xử lý','Hết hạn','Chưa xác minh','Đã dùng'])assert.ok(ui.list.text.includes(s));
 await ui.button('Sao chép').onclick();assert.deepEqual(ui.copies,[code]);assert.ok(ui.button('Đã sao chép'));
 ui.dlg.close();assert.equal(ui.list.text,'');assert.equal(ui.location.hash,'');assert.equal(ui.times.size,0)
});
test('English and manual copy fallback',async()=>{
 const ui=await mount({states:['unknown'],en:true,failCopy:true});
 assert.equal(ui.link.text,'My discount codes');await ui.button('Copy').onclick();
 assert.match(ui.list.text,/copy it manually/);assert.match(ui.list.text,/could not verify/)
});
test('Hidden page drops discounts and session changes cannot reveal them',async()=>{
 let n=0;const ui=await mount({states:['active'],auth:()=>{if(n++)throw Error('session');return {}}});
 assert.ok(ui.list.text.includes(code));ui.document.hidden=true;ui.listeners.visibilitychange();
 assert.equal(ui.list.text,'');ui.document.hidden=false;ui.listeners.visibilitychange();await flush();
 assert.match(ui.list.text,/Phiên đăng nhập/);assert.equal(ui.calls.length,1)
});
test('Late responses after dismiss do not expose codes',async()=>{
 let resolve;const ui=await mount({post:()=>new Promise(r=>resolve=r)});
 ui.dlg.close();resolve({now,items:[make('active')]});await flush();
 assert.equal(ui.list.text,'');assert.ok(ui.calls[0][2].signal.aborted)
});
test('Expiry rechecks server and old codes are hidden even if labelled active',async()=>{
 let n=0;const ui=await mount({post:()=>({now:n++?expires:now,items:[make('active')]})});
 await ui.times.get((expires-now)*1000+100)();
 assert.equal(ui.list.all('code').length,0);assert.match(ui.list.text,/Hết hạn/)
});
