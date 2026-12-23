// Lightweight DOM and same-origin cart stubs. All requests handled in memory.
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import {setImmediate as turn} from 'node:timers/promises';
class El{
 classList={toggle(){}};
 setAttribute(key,value){this[key]=value}
 querySelectorAll(s){return this.all().filter(e=>s==='[data-closes]'&&e.dataset.closes)}
 constructor(tag){this.tag=tag;this.children=[];this.style={};this.dataset={};this.isConnected=true}
 append(...els){this.children.push(...els)}
 replaceChildren(...els){this.children=els}
 get firstElementChild(){return this.children[0]}
 get lastElementChild(){return this.children.at(-1)}
 cloneNode(){return new El(this.tag)}
 replaceWith(newElement){this.textContent=newElement.textContent}
 addEventListener(k,f){this['on'+k]=f}
 click(){return this.onclick()}
 remove(){}
 showModal(){this.open=true}
 close(){this.open=false}
 all(){return [this,...this.children.flatMap(e=>e.all())]}
 querySelector(s){return this.all().find(e=>e.tag===s||'.'+e.className===s||s==='[data-until]'&&e.dataset.until||s==='[data-payment]'&&e.dataset.payment)}
}
async function view(options={}){
 const el=Object.fromEntries(['scm-live','sl-wallet','sl-lots','sl-modal','sl-demo','sl-body','sl-dialog-title','sl-error','sl-notice','sl-proof','sl-fund','sl-count','sl-settle'].map(s=>[s,new El(s)]));
 el['sl-proof'].content={textContent:options.guest?'':'11.unused'};
 if(options.panel||options.preview)el['sl-contact']={content:{textContent:'buyer@example.test'},remove(){}};
 const root=el['scm-live'],lots=el['sl-lots'],wallet=el['sl-wallet'],body=el['sl-body'];
 root.append(lots,wallet,new El('.sl-rules'),new El('[data-sl="refresh"]'),new El('[data-sl="close"]'));
 lots.append(new El('empty'));
 const doc={getElementById:k=>el[k],createElement:tag=>new El(tag),addEventListener(){}};
 const now=Math.floor(Date.now()/1000);
 const item={id:'LOT',title:'DAKA',status:'open',practice:true,deposit:20000,end:now+1800,step:10000,next:10000,price:0,bids:0,proxy:true,qrReady:true,...options.item};
 const w={free:0,held:0,wait:0,pending:[],history:[],topup:null,...options.wallet};
 const state={now,verified:!options.guest,opened:true,live:true,lots:[item],wallet:w,...options.state};
 const ticket={code:'SCMA'+'F'.repeat(24),amount:20000,expires:now+300,variant:'244307329',status:'created',kind:'topup',...options.ticket};
 if(options.resume)w.topup=ticket;
 const cart={item_count:0,items:[],note:'',...options.cart};
 const actions=[],calls=[],noteWrites=[];
 const json=d=>({ok:true,json:()=>structuredClone(d)});
 const fetch=async(url,params)=>{
  if(url.includes('?page='))return {ok:true,text:()=>'<template id="sl-proof">11.'+url.split('?page=')[1]+'.'+'a'.repeat(64)+'</template>'};
  if(url==='/cart.js'){
   actions.push('read');
   if(options.failPreview&&actions.length===1)return {ok:false};
   return json(cart)
  }
  if(url==='/cart/add.js'){
   actions.push('add');
   if(options.lost)throw Error('lost response');
   Object.assign(cart,{item_count:1,items:[{variant_id:Number(params.body.get('variantId')),quantity:Number(params.body.get('quantity'))}],total_price:20000,...options.added});
   return json(cart)
  }
  if(url==='/cart/update.js'){
   actions.push('note');
   noteWrites.push({before:structuredClone(cart),fields:Object.fromEntries(params.body)});
   cart.note=params.body.get('note');return json(cart)
  }
  const o=JSON.parse(params.body);
  if(o.op==='challenge')return json({challenge:'a'.repeat(48),pages:[100000001,600000001]});
  if(o.op==='view')return json(state);
  calls.push(o);actions.push(o.op);
  if(o.op==='open'){state.opened=true;state.wallet=w;return json(state)}
  if(o.op==='topup'){
   w.topup=ticket;
   Object.assign(cart,options.afterTopup);
   return json({...state,ticket:{...ticket,...options.returned}})
  }
  if(o.op==='checkout'){
   Object.assign(cart,options.afterLease);
   return json({verified:true,ready:true,now,...options.lease})
  }
  if(o.op==='join'){item.held=true;w.free-=20000;w.held+=20000;return json(state)}
  throw Error('unexpected operation')
 };
 const window=new El('window'),location={search:options.search||'',assign:s=>actions.push(s)};
 if(options.panel)window.scmWalletPanel=options.panel;
 runInNewContext(readFileSync(new URL('../member.js',import.meta.url),'utf8'),
  {window,location,crypto:webcrypto,document:doc,AbortController,URLSearchParams,fetch,setTimeout,clearTimeout,setInterval(){}});
 const find=(e,text)=>e.all().find(b=>b.textContent===text);
 const click=async(e,text)=>{const b=find(e,text);assert.ok(b,text);await b.click();await turn()};
 await turn();
 return {lot:lots,wallet,body,w,item,cart,ticket,window,calls,actions,noteWrites,find,click,el}
}
const start='Nạp ví 20.000₫ qua QR',confirm='Xác nhận nạp qua Sapo',join='Cọc 20.000₫ bằng ví SCM';
const resume='Tiếp tục nạp ví',again='Tôi chưa đặt đơn · Mở lại Sapo';
const old={kind:'deposit',status:'review',expires:1,legacySwitch:true,code:'SCMA'+'B'.repeat(24)};
const exact={item_count:1,items:[{variant_id:244307329,quantity:1}],total_price:20000,total_discount:0,note:'SCMA'+'F'.repeat(24)};
const stale={kind:'topup',status:'expired',expires:1,variant:'244307329',amount:20000,code:'SCMA'+'C'.repeat(24)};
const staleLine={...exact,note:stale.code,items:[{...exact.items[0],sku:'SCM-AUCTION-HOLD-20000',requires_shipping:false}]};

test('Sign-in and explicit activation before funding. No public inline QR',async()=>{
 const guest=await view({guest:true,state:{opened:false,wallet:null}});
 assert.equal(guest.find(guest.lot,'Đăng nhập để tham gia').href,'/account/login?returnUrl=/dau-gia');
 assert.ok(!guest.find(guest.lot,start));
 const s=await view({state:{opened:false,wallet:null}});
 await s.click(s.lot,'Kích hoạt ví để tham gia');
 await s.click(s.body,'Xác nhận kích hoạt');
 assert.deepEqual(s.actions,['open']);
 assert.ok(s.find(s.wallet,start)&&s.find(s.lot,start));
 assert.ok(!s.find(s.lot,'Cọc 20.000₫ bằng QR Sapo'));
 for(const options of [{state:{live:false}},{item:{topupReady:false}},{item:{readOnly:true}},{item:{held:true}},{item:{status:'upcoming'}},{item:{practice:false},state:{manager:true}},{item:{intent:old,practice:false}},{item:{intent:{...old,legacySwitch:false}}},{wallet:{free:20000}},{resume:true,ticket:{status:'review'}},{resume:true,ticket:{status:'waiting'}}]){
  const t=await view(options);assert.ok(!t.find(t.wallet,start)&&!t.find(t.lot,start)&&!t.find(t.lot,resume));assert.deepEqual(t.calls,[])
 }
});
test('One explicit 20k load, native checkout, back navigation and a separate hold without bidding',async()=>{
 const s=await view();
 await s.click(s.wallet,start);
 assert.deepEqual(s.actions,[]);
 const words=s.body.all().map(el=>el.textContent).join(' ');
 assert.match(words,/5 phút.*Chuyển khoản QR tự động.*Đặt hàng.*Quét QR một lần.*quay lại Đấu giá/);
 const go=s.find(s.body,confirm);
 await Promise.all([go.click(),go.click()]);
 assert.deepEqual(s.actions,['read','topup','read','checkout','read','add','read','note','read','/checkout']);
 const [req,lease]=s.calls;
 assert.equal(req.amount,20000);assert.equal(req.lot,'LOT');assert.equal(req.confirm,'topup');assert.match(req.key,/^[a-f0-9-]{36}$/);
 assert.equal(lease.code,s.ticket.code);assert.equal(s.cart.note,lease.code);
 s.ticket.status='waiting';s.window.onpageshow({persisted:true});await turn();
 assert.ok(s.find(s.lot,'Kiểm tra giao dịch'));assert.ok(!s.find(s.lot,join));
 s.ticket.status='paid';s.w.free=20000;
 await s.click(s.lot,'Kiểm tra giao dịch');
 assert.ok(s.find(s.wallet,'Đã nạp 20.000₫ vào ví.'));
 await s.click(s.lot,join);assert.equal(s.calls.length,2);
 await s.click(s.body,'Xác nhận cọc 20.000₫');
 assert.deepEqual(s.calls.map(c=>c.op),['topup','checkout','join']);
 assert.equal(s.calls[2].method,'wallet');assert.equal(s.calls[2].amount,20000);
 assert.ok(s.find(s.lot,'Đặt giá tối đa'));assert.ok(!s.find(s.lot,start)&&!s.find(s.wallet,start))
});
test('Hand only an exact wallet cart to the compact Sapo panel after confirmation',async()=>{
 const shown=[];
 const panel=data=>{shown.push(data);return true};
 const bad=await view({panel,added:{total_price:35000}});
 await bad.click(bad.wallet,start);
 await bad.click(bad.body,confirm);
 assert.equal(shown.length,0);
 const s=await view({panel});
 await s.click(s.wallet,start);
 assert.equal(shown.length,0);
 assert.deepEqual(s.actions,['read']);
 await s.click(s.body,confirm);
 assert.deepEqual(s.actions,['read','read','topup','read','checkout','read','add','read','note','read']);
 assert.equal(shown.length,1);
 const [checkout]=shown;
 assert.equal(checkout.buyer,'buyer@example.test');
 assert.equal(checkout.ticket.code,s.cart.note);
 assert.equal(checkout.modal.open,true);
 assert.equal((await checkout.readCart()).item_count,1);
 assert.equal((await checkout.view()).wallet.topup.code,s.cart.note)
});
test('A previous rehearsal transaction requires a specific disclaimer and reference',async()=>{
 for(const free of [0,20000]){
  const s=await view({item:{intent:old},wallet:{free}});
  await s.click(s.lot,free?join:start);
  assert.ok(s.body.all().some(el=>el.textContent?.includes('Không thanh toán đơn cọc cũ')));
  assert.equal(s.actions.length,0);
  await s.click(s.body,'Tôi chưa chuyển đơn cũ · '+(free?'Cọc từ ví':'Mở Sapo'));
  assert.equal(s.calls[0].op,free?'join':'topup');assert.equal(s.calls[0].previous,old.code)
 }
});
test('Refuse unrelated cart or note before mint, before lease and after lease',async()=>{
 for(const [options,actions] of [
  [{cart:exact},['read']],[{cart:{note:'keep'}},['read']],[{cart:{items:[{}]}},['read']],
  [{afterTopup:{note:'keep'}},['read','topup','read']],
  [{afterLease:{note:'keep'}},['read','topup','read','checkout','read']]
 ]){
  const s=await view(options);await s.click(s.lot,start);await s.click(s.body,confirm);
  assert.deepEqual(s.actions,actions)
 }
});
test('Signed-in funding preview checks the empty cart without starting a payment',async()=>{
 const s=await view({preview:true,search:'?nap-vi=1'});
 assert.deepEqual(s.actions,['read']);
 assert.match(s.body.all().map(e=>e.textContent).join(' '),/Giỏ trống/i);
 assert.deepEqual(s.calls,[]);
 assert.notEqual(s.find(s.body,confirm).disabled,true)
});
test('Activating a wallet from the funding link still previews the cart before confirmation',async()=>{
 const s=await view({preview:true,search:'?nap-vi=1',state:{opened:false,wallet:null}});
 await s.click(s.body,'Xác nhận kích hoạt');
 assert.deepEqual(s.actions,['open','read']);
 assert.match(s.body.all().map(e=>e.textContent).join(' '),/Giỏ trống/i);
 assert.notEqual(s.find(s.body,confirm).disabled,true)
});
test('A failed cart read shows a connection problem and permits a safe retry',async()=>{
 const s=await view({preview:true,failPreview:true});
 await s.click(s.wallet,start);
 assert.equal(s.find(s.body,confirm).disabled,true);
 assert.match(s.body.all().map(e=>e.textContent).join(' '),/Chưa đọc được giỏ Sapo/);
 await s.click(s.body,'Kiểm tra lại giỏ');
 assert.notEqual(s.find(s.body,confirm).disabled,true);
 assert.deepEqual(s.actions,['read','read']);
 assert.deepEqual(s.calls,[])
});
test('Replacing a personal note requires consent to the exact value seen in the preview',async()=>{
 for(const mode of ['denied','changed','approved']){
  const s=await view({preview:true,cart:{note:'keep',total_price:0}});
  await s.click(s.wallet,start);
  assert.deepEqual(s.actions,['read']);
  const choice=s.body.all().find(e=>e.tag==='input'&&e.type==='checkbox');
  assert.ok(choice);
  assert.ok(!choice.checked);
  if(mode!=='denied'){choice.checked=true;choice.onchange?.()}
  if(mode==='changed')s.cart.note='new note';
  const go=s.find(s.body,confirm);
  if(!go.disabled)await s.click(s.body,confirm);
  if(mode==='approved'){
   assert.equal(s.actions.at(-1),'/checkout');
   assert.equal(s.noteWrites.length,1);
   assert.equal(s.noteWrites[0].before.note,'keep');
   assert.equal(s.cart.note,s.ticket.code)
  }else{
   assert.deepEqual(s.actions.filter(x=>x!=='read'),[]);
   assert.equal(s.cart.note,mode==='changed'?'new note':'keep')
  }
 }
});
test('A closed wallet reference in an empty cart is replaced only after verifying the dedicated item',async()=>{
 for(const status of ['expired','voided']){
  const s=await view({wallet:{topup:{...stale,status}},cart:{total_price:0,note:stale.code}});
  await s.click(s.wallet,start);
  assert.deepEqual(s.actions,[]);
  await s.click(s.body,confirm);
  assert.deepEqual(s.actions.filter(x=>x!=='read'),['topup','checkout','add','note','/checkout']);
  assert.equal(s.noteWrites.length,1);
  const [{before,fields}]=s.noteWrites;
  assert.equal(before.note,stale.code);
  assert.equal(before.total_price,20000);
  assert.deepEqual(before.items,exact.items);
  assert.deepEqual(fields,{note:s.ticket.code});
  assert.equal(s.cart.note,s.ticket.code)
 }
});
test('Reusing the exact expired wallet line does not add a second item',async()=>{
 const s=await view({wallet:{topup:stale},cart:staleLine});
 await s.click(s.wallet,start);await s.click(s.body,confirm);
 assert.deepEqual(s.actions.filter(x=>x!=='read'),['topup','checkout','note','/checkout']);
 assert.deepEqual(s.noteWrites,[{before:staleLine,fields:{note:s.ticket.code}}]);
 assert.equal(s.cart.item_count,1)
});
test('Remove a wallet reference only on explicit request in the same verified empty cart',async()=>{
 const label='Gỡ mã nạp khỏi giỏ trống';
 for(const change of [{},{note:'Do not remove'},{item_count:1,items:[{variant_id:1234,quantity:1}],total_price:35000}]){
  const s=await view({preview:true,resume:true,cart:{note:exact.note,total_price:0}});
  await s.click(s.lot,resume);
  assert.ok(s.find(s.body,label));
  assert.deepEqual(s.noteWrites,[]);
  Object.assign(s.cart,change);
  await s.click(s.body,label);
  assert.deepEqual(s.calls,[]);
  if(!Object.keys(change).length){
   assert.equal(s.cart.note,'');
   assert.deepEqual(s.noteWrites.map(w=>w.fields),[{note:''}]);
   assert.ok(!s.find(s.body,label))
  }else assert.deepEqual(s.noteWrites,[])
 }
});
test('The previous hidden line becomes visible again when Sapo restores the wallet item',async()=>{
 const s=await view({wallet:{topup:stale},cart:{note:stale.code},afterLease:staleLine});
 await s.click(s.lot,start);await s.click(s.body,confirm);
 assert.deepEqual(s.actions.filter(x=>x!=='read'),['topup','checkout','note','/checkout']);
 assert.equal(s.cart.item_count,1);
 assert.equal(s.cart.note,s.ticket.code)
});
test('Cart add resets the stale note without changing quantity or price',async()=>{
 const s=await view({wallet:{topup:stale},cart:{note:stale.code},added:{note:null}});
 await s.click(s.lot,start);await s.click(s.body,confirm);
 assert.deepEqual(s.actions.filter(x=>x!=='read'),['topup','checkout','add','note','/checkout']);
 assert.equal(s.cart.note,s.ticket.code)
});
test('A normal purchase keeps its own items and delivery notes on funding preview and retry',async()=>{
 const goods={note:'Leave at the counter',item_count:1,items:[{variant_id:1234,quantity:1}],total_price:35000};
 const s=await view({preview:true,cart:goods});
 await s.click(s.lot,start);
 assert.equal(s.find(s.body,confirm).disabled,true);
 assert.equal(s.find(s.body,'Xem giỏ hàng').href,'/cart');
 assert.deepEqual(s.cart,goods);
 assert.deepEqual(s.actions,['read']);
 Object.assign(s.cart,{items:[],item_count:0,total_price:0,note:null});
 await s.click(s.body,'Kiểm tra lại giỏ');
 assert.equal(s.find(s.body,confirm).disabled,false);
 assert.deepEqual(s.actions,['read','read'])
});
test('Empty cart can resume its own current note without minting another ticket',async()=>{
 const s=await view({resume:true,cart:{note:exact.note,total_price:0}});
 await s.click(s.lot,resume);await s.click(s.body,again);
 assert.deepEqual(s.calls.map(c=>c.op),['checkout']);
 assert.equal(s.actions.filter(x=>x==='add').length,1);
 assert.equal(s.actions.at(-1),'/checkout');
 assert.equal(s.cart.note,s.ticket.code)
});
test('Whitespace and zero-valued Sapo cart representations are accepted',async()=>{
 for(const cart of [{note:' \t\n '},{item_count:'0',total_price:0},{items:null,total_price:0},{item_count:'0',items:null,total_price:0,note:null}]){
  const s=await view({cart});await s.click(s.wallet,start);await s.click(s.body,confirm);
  assert.deepEqual(s.actions.filter(x=>x!=='read'),['topup','checkout','add','note','/checkout']);
  assert.equal(s.cart.note,s.ticket.code)
 }
});
test('Stale references never authorize retail items, inconsistent totals or unrelated notes',async()=>{
 for(const changes of [
  {note:'keep'},{note:old.code},{note:stale.code+' plus gift wrap'},
  {note:stale.code,total_price:35000},{note:stale.code,total_discount:1},
  {...staleLine,total_price:35000},{...staleLine,note:old.code},{...staleLine,items:[...staleLine.items,{variant_id:5,quantity:1}]},
  ...[{variant_id:5},{quantity:2},{requires_shipping:true},{sku:'RETAIL'}].map(x=>({...staleLine,items:[{...staleLine.items[0],...x}]}))
 ]){
  const s=await view({wallet:{topup:stale},cart:changes});
  await s.click(s.wallet,start);await s.click(s.body,confirm);
  assert.deepEqual(s.actions,['read'],JSON.stringify(changes));
  assert.equal(s.cart.note,changes.note)
 }
});
test('Only a valid old wallet ticket can be replaced automatically',async()=>{
 for(const changes of [{amount:1},{variant:'123'},{kind:'deposit'},{code:'ordinary note'}]){
  const topup={...stale,...changes};
  const s=await view({wallet:{topup},cart:{note:topup.code}});
  await s.click(s.wallet,start);await s.click(s.body,confirm);
  assert.deepEqual(s.actions,['read'],JSON.stringify(changes));
  assert.equal(s.cart.note,topup.code)
 }
});
test('A note changed in another tab is never overwritten during recovery',async()=>{
 for(const stage of ['afterTopup','afterLease','added']){
  const s=await view({wallet:{topup:stale},cart:{note:stale.code},[stage]:{note:'keep'}});
  await s.click(s.wallet,start);await s.click(s.body,confirm);
  assert.equal(s.cart.note,'keep');
  assert.deepEqual(s.noteWrites,[]);
  assert.ok(!s.actions.includes('/checkout'))
 }
});
test('An exact resume never touches the existing item. Any mismatch blocks even the lease',async()=>{
 for(const diff of [null,{note:''},{note:'retail'},{total_price:20001},{total_discount:1},{total_discounts:1},{items:[{variant_id:244307329,quantity:2}]},{items:[{variant_id:244307328,quantity:1}]}]){
  const s=await view({resume:true,cart:{...exact,...diff}});await s.click(s.lot,resume);await s.click(s.body,again);
  assert.deepEqual(s.actions,diff?['read']:['read','checkout','read','read','/checkout'])
 }
});
test('No checkout after wrong ticket, expiry, denial, discount or unconfirmed add',async()=>{
 for(const options of [{ticket:{code:'bad'}},{ticket:{status:'waiting'}},{ticket:{amount:1}},{ticket:{variant:'1'}},{ticket:{expires:1}},{returned:{code:'wrong'}},{returned:{amount:1}},{lease:{verified:false}},{lease:{ready:false}},{lease:{now:Date.now()/1000+310}},{added:{total_discount:1}},{added:{note:'keep'}},{lost:true}]){
  const s=await view(options);await s.click(s.lot,start);await s.click(s.body,confirm);
  assert.ok(!s.actions.includes('/checkout')&&!s.actions.includes('note'));
  if(options.lost){
   await s.click(s.body,'Đóng và cập nhật ví');
   await s.click(s.lot,resume);await s.click(s.body,again);
   assert.equal(s.actions.filter(a=>a==='add').length,1)
  }else if(!options.added)assert.ok(!s.actions.includes('add'))
 }
});

test('Account link and persistent header open a read-only choice, never initiate checkout on arrival',async()=>{
 const search='?nap-vi=1';
 const markup=readFileSync(new URL('../member.bwt',import.meta.url),'utf8');
 assert.ok(markup.includes('id="sl-fund">Nạp tiền vào ví SCM'));
 assert.ok(markup.indexOf('id="sl-fund"')<markup.indexOf('class="sl-layout"'));
 assert.match(markup,/account\/login\?returnUrl=%2Fdau-gia%3Fnap-vi%3D1/);
 const guest=await view({guest:true,search,state:{opened:false,wallet:null}});
 assert.ok(!guest.el['sl-modal'].open);
 const u=await view({search,state:{opened:false,wallet:null}});
 assert.ok(u.find(u.body,'Xác nhận kích hoạt'));
 assert.deepEqual(u.calls,[]);
 await u.click(u.body,'Xác nhận kích hoạt');
 assert.ok(u.find(u.body,confirm));assert.deepEqual(u.actions,['open']);
 const s=await view({search});
 assert.ok(s.find(s.body,confirm));assert.deepEqual(s.actions,[]);
 await s.click(s.body,confirm);
 assert.deepEqual(s.actions,['read','topup','read','checkout','read','add','read','note','read','/checkout']);
 const t=await view();assert.ok(!t.el['sl-modal'].open);
 await t.el['sl-fund'].click();
 assert.ok(t.find(t.body,confirm));assert.deepEqual(t.calls,[])
});
test('Top-up button gives a reason for blocks, resumes safely and respects existing receipts',async()=>{
 for(const [opt,pat] of [
  [{state:{lots:[]}},/mở khi có phiên/],
  [{wallet:{free:20000}},/đủ tiền cọc/],
  [{item:{held:true}},/đã cọc/],
  [{item:{readOnly:true}},/không thể tham gia/],
  [{item:{intent:{...old,legacySwitch:false}}},/Đơn cọc cũ/],
  [{state:{live:false}},/Tạm dừng/],
  [{resume:true,ticket:{status:'review'}},/đối soát/],
  [{resume:true,ticket:{status:'waiting'}},/chờ Sapo/]
 ]){
  const s=await view(opt);await s.el['sl-fund'].click();
  assert.ok(s.el['sl-modal'].open);
  assert.match(s.body.all().map(n=>n.textContent).join(' '),pat);
  assert.ok(!s.find(s.body,confirm));assert.deepEqual(s.actions,[])
 }
 const t=await view({resume:true});await t.el['sl-fund'].click();assert.ok(t.find(t.body,again));assert.deepEqual(t.actions,[]);
 const u=await view({item:{intent:old},search:'?nap-vi=1'});
 assert.ok(u.find(u.body,'Tôi chưa chuyển đơn cũ · Mở Sapo'));assert.deepEqual(u.actions,[])
});
