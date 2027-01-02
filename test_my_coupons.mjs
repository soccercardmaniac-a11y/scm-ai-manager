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
 focus(){this.focused=true}
 select(){this.selected=true}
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
 assert.match(ui.list.text,/Dán mã vào ô Mã giảm giá ở bước thanh toán/);
 assert.match(ui.list.text,/23:59/);assert.match(ui.list.text,/01\/01\/2027/);
 for(const s of ['Còn hiệu lực','Đang xử lý','Hết hạn','Chưa xác minh','Đã dùng'])assert.ok(ui.list.text.includes(s));
 await ui.button('Sao chép mã').onclick();assert.deepEqual(ui.copies,[code]);assert.ok(ui.button('Đã sao chép'));
 ui.dlg.close();assert.equal(ui.list.text,'');assert.equal(ui.location.hash,'');assert.equal(ui.times.size,0)
});
test('English and manual copy fallback',async()=>{
 const ui=await mount({states:['unknown'],en:true,failCopy:true});
 assert.equal(ui.link.text,'My discount codes');await ui.button('Copy code').onclick();
 const field=ui.list.all('input')[0];assert.equal(field.value,code);assert.ok(field.focused&&field.readOnly&&field.selected&&field['aria-label']);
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
test('Pending stays private through recovery, backs off and resets manually',async()=>{
 const ui=await mount({states:['pending']});assert.match(ui.list.text,/tự cập nhật/);
 assert.ok(!ui.list.text.includes(code));assert.equal(ui.button('Sao chép mã'),undefined);
 for(const n of [5,10,15,20,25,...Array(8).fill(30)])await ui.times.get(n*1000)();
 assert.equal(ui.calls.length,14);assert.equal(ui.times.has(30000),false);assert.match(ui.list.text,/bấm Cập nhật/);
 await ui.button('Cập nhật').onclick();assert.equal(ui.times.has(5000),true);
 ui.dlg.close();assert.equal(ui.times.size,0)
});
test('Sync publishes a verified code only after backend activation and stops polling',async()=>{
 let n=0;const ui=await mount({post:()=>({now,items:[make(n++?'active':'pending')]})});
 assert.equal(ui.list.all('code').length,0);await ui.times.get(5000)();
 assert.equal(ui.list.all('code')[0].text,code);assert.equal(ui.times.has(10000),false);
 await ui.button('Sao chép mã').onclick();assert.deepEqual(ui.copies,[code])
});
test('Both Day 2 tiers show their own conditions and copyable code alongside expired Day 1 history',async()=>{
 const start=1798866000,end=1798909200;
 const rows=[{amount:50000,minimum:200000},{amount:30000,minimum:150000}].map((discount,i)=>
  ({...make('active'),...discount,issued:start+i,expires:end,combinable:false,code:'SCM27'+String(i).repeat(18)}));
 const ui=await mount({post:()=>({now:start+2,items:[...rows,make('expired')]})});
 const [third,other,old]=ui.list.all('article');
 for(const [item,value,min] of [[third,'50.000đ','200.000đ'],[other,'30.000đ','150.000đ']]){
  assert.ok(item.text.includes('Giảm '+value));
  assert.ok(item.text.includes('Đơn từ '+min+' trước phí vận chuyển'));
  assert.match(item.text,/Không áp dụng cùng các chương trình khuyến mãi khác/);
  assert.match(item.text,/23:59/);assert.match(item.text,/02\/01\/2027/);
  await item.all('button')[0].onclick()
 }
 assert.deepEqual(ui.copies,rows.map(r=>r.code));
 assert.match(old.text,/Giảm 10[.]000đ/);assert.match(old.text,/01\/01\/2027/);
 assert.equal(old.all('button').length,0);assert.equal(old.all('code').length,0);
 ui.dlg.close()
});
test('An unexpected minimum or a stackable voucher never advertises a false promotion',async()=>{
 for(const altered of [{minimum:0},{minimum:200000},{combinable:true}]){
  const ui=await mount({post:()=>({now:1798876900,items:[{...make('active'),amount:30000,
   minimum:150000,combinable:false,expires:1798909200,...altered}]})});
  assert.equal(ui.list.all('code').length,0);assert.match(ui.list.text,/Chưa tải được mã/)
 }
});
