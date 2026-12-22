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
test('Public deposit, same manager identity, existing cart preserved, receipt and return',async()=>{
 const el=Object.fromEntries(['scm-live','sl-wallet','sl-lots','sl-modal','sl-demo','sl-body','sl-dialog-title','sl-error','sl-notice','sl-proof','sl-count','sl-settle'].map(s=>[s,new El(s)]));
 el['sl-proof'].content={textContent:'11.unused'};
 const root=el['scm-live'],lots=el['sl-lots'],wallet=el['sl-wallet'],body=el['sl-body'];
 root.append(lots,wallet,new El('.sl-rules'),new El('[data-sl="refresh"]'),new El('[data-sl="close"]'));
 lots.append(new El('empty'));
 const doc={getElementById:k=>el[k],createElement:tag=>new El(tag),addEventListener(){}};
 const now=Math.floor(Date.now()/1000);
 const pilot={id:'SCM-THU-COC-01',end:now+1800,held:false,status:'open'};
 const state={now,pilot,manager:true,verified:true,opened:false,live:true,lots:[]};
 const order={code:'SCMA'+'B'.repeat(24),variant:'244307329',kind:'deposit',status:'created',amount:20000,expires:now+300};
 const cart={item_count:1,note:'',items:[]},actions=[];
 const json=d=>({ok:true,json:()=>structuredClone(d)});
 const fetch=async(url,params)=>{
  if(url.includes('?page='))return {ok:true,text:()=>'<template id="sl-proof">11.'+url.split('?page=')[1]+'.'+'a'.repeat(64)+'</template>'};
  if(url==='/cart.js'){actions.push('read');return json(cart)}
  if(url==='/cart/add.js'){
   actions.push('add');assert.equal(params.body.get('variantId'),order.variant);
   Object.assign(cart,{item_count:1,items:[{variant_id:244307329,quantity:1}],total_price:20000});return json(cart)
  }
  if(url==='/cart/update.js'){actions.push('note');cart.note=params.body.get('note');return json(cart)}
  const o=JSON.parse(params.body);
  if(o.op==='challenge')return json({challenge:'a'.repeat(48),pages:[100000001,600000001]});
  if(o.op==='view')return json(state);
  if(o.op==='open'){state.opened=true;state.wallet={free:0,held:0,wait:0,pending:[],history:[]};return json(state)}
  if(o.op==='holdTest'){assert.equal(o.amount,20000);assert.equal(o.method,'qr');pilot.intent=order;return json({...state,ticket:order})}
  if(o.op==='directQR'){assert.equal(o.code,order.code);actions.push('qr');return json({...order,verified:true,image:'data:image/png;base64,TEST'})}
  if(o.op==='checkout'){assert.equal(o.code,order.code);actions.push('reserve');return json({verified:true,ready:true})}
  throw Error('Unexpected operation')
 };
 const window=new El('window'),location={search:'',assign:s=>actions.push(s)};
 runInNewContext(readFileSync(new URL('../member.js',import.meta.url),'utf8'),
  {window,location,crypto:webcrypto,document:doc,AbortController,URLSearchParams,fetch,setTimeout,clearTimeout,setInterval(){}});
 const find=(e,text)=>e.all().find(b=>b.textContent===text);
 const click=async(e,text)=>{const b=find(e,text);assert.ok(b,text);await b.click();await turn()};
 await turn();
 assert.match(lots.querySelector('.sl-until').textContent,/^Còn/);
 await click(lots,'Kích hoạt ví để thử cọc');
 await click(body,'Xác nhận kích hoạt');
 assert.ok(find(wallet,'Quản lý đấu giá'));
 await click(lots,'Thử cọc 20.000₫');
 await click(body,'Cọc bằng QR Sapo');
 assert.deepEqual(actions,['qr']);
 assert.equal(cart.item_count,1);assert.equal(cart.note,'');
 assert.equal(body.querySelector('img').src,'data:image/png;base64,TEST');
 assert.equal(find(body,'Đến trang thanh toán Sapo'),undefined);
 pilot.intent=null;pilot.held=true;state.wallet.held=20000;
 await click(body,'Kiểm tra thanh toán');
 assert.ok(find(lots,'✓ Đã giữ cọc 20.000₫'));
 assert.ok(!find(lots,'Thử cọc 20.000₫'));
 delete state.pilot;state.wallet.held=0;state.wallet.free=20000;
 await root.querySelector('[data-sl="refresh"]').click();
 assert.ok(find(wallet,'Yêu cầu rút tiền'));assert.ok(!lots.querySelector('.sl-until'))
});
