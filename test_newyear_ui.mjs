import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const source=readFileSync(new URL('./auction/newyear.js',import.meta.url));
const {mount}=await import('data:text/javascript;base64,'+source.toString('base64'));
class Stub{
 constructor(){this.value="";this.classList={add(){}};this.style={};this.nodes=[];this.lookup={};this.isConnected=true}
 querySelector(k){return this.lookup[k]??=new Stub()}
 append(...v){this.nodes.push(...v)}
 prepend(...v){this.nodes.unshift(...v)}
 replaceChildren(...v){this.nodes=v}
 setAttribute(k,v){this[k]=v}
 showModal(){this.open=true}
 close(){this.open=false;this.onclose?.()}
 focus(){}
}
globalThis.document={createElement:()=>new Stub()};
globalThis.location={href:'https://scmhobbystore.com/dau-gia?vong-quay=2027'};
globalThis.window={matchMedia:()=>({matches:true}),confirm:()=>false};
const fixture=async opt=>{
 const el=new Stub();
 const cleanup=await mount({shadowRoot:el,isConnected:true},opt);
 return Object.assign(k=>el.querySelector(k),{el,cleanup})
};
const initial={available:200,phase:'open',limit:2,remaining:2,history:[]};
const prize=(name,fields={})=>({id:'c'.repeat(32),prize:name,at:1798780000,claimed:false,...fields});
test('Only the explicit demo can render simulated spins. The UI shows current prizes.',async()=>{
 let calls=0;
 const $=await fixture({preview:true,api:()=>{calls++}});
 assert.equal($('.preview').hidden,false);
 assert.match($.el.innerHTML,/35PT/);
 assert.doesNotMatch($.el.innerHTML,/30K|30.000đ/);
 assert.equal($('.grid').nodes.length,5);
 await $('.hub').onclick();
 assert.equal($('.mine').textContent,1);assert.equal($('dialog').open,true);
 $('dialog').close();
 await $('.spin').onclick();assert.equal($('.spin').disabled,true);
 assert.equal(calls,0);$.cleanup()
});
test('Network uncertainty retries a single token, including double clicks',async()=>{
 const calls=[];const result=prize('packs');
 const $=await fixture({logged:true,api:async(op,args)=>{
  if(op==='status')return initial;
  calls.push(args.requestId);
  if(calls.length===1)throw Error('offline');
  return {...initial,remaining:1,available:199,history:[result],result}
 }});
 await Promise.all([$('.spin').onclick(),$('.hub').onclick()]);
 assert.equal(calls.length,1);assert.match($('.spin').textContent,/Kiểm tra lại/);
 await $('.spin').onclick();assert.match(calls[0],/^[0-9a-f]{32}$/);
 assert.deepEqual(calls,[calls[0],calls[0]]);assert.equal($('.winning').hidden,false);$.cleanup()
});
test('All five prize pointers use the server receipt, including an exhausted final draw',async()=>{
 let i=0;
 for(const name of ['box','packs','slab','top','v10']){
  const result=prize(name);
  const $=await fixture({logged:true,api:async op=>op==='status'?initial:
   {...initial,remaining:0,available:0,phase:'soldout',history:[result],result}});
  assert.equal($('.preview').hidden,true);await $('.spin').onclick();
  assert.equal($('.rotor').style.transform,'rotate('+(360-72*i++)%360+'deg)');
  assert.equal($('.spin').disabled,true);assert.equal($('dialog').open,true);$.cleanup()
 }
});
test('Guests, ineligible and closed states cannot call spin',async()=>{
 for(const s of [{logged:false},{phase:'upcoming'},{phase:'disabled'},{phase:'ended'},{phase:'soldout'},{limit:0},{limit:1}]){
  const calls=[];
  const $=await fixture({logged:s.logged!==false,api:async op=>{calls.push(op);return {...initial,...s,remaining:0}}});
  assert.equal($('.spin').disabled,true);await $('.hub').onclick();assert.deepEqual(calls,['status']);$.cleanup()
 }
});
test('Owner list is only fetched on demand. Recipient confirmation precedes marking.',async()=>{
 const calls=[];const row=prize('top',{cid:'504'});const $=await fixture({logged:true,api:async(op,p)=>{
  calls.push([op,p]);
  return op==='status'?{...initial,owner:true}:{owner:true,winners:[{...row,claimed:op==='claim'}]}
 }});
 assert.equal(calls.length,1);
 assert.equal($(".spin").disabled,true);await $(".hub").onclick();assert.equal(calls.length,1);
 const panel=$(".owner");panel.open=true;panel.ontoggle();
 await new Promise(r=>setImmediate(r));
 const mark=panel.querySelector('.history').nodes[0].nodes.at(-1);
 mark.onclick();assert.equal(calls.length,2);
 window.confirm=()=>true;mark.onclick();await new Promise(r=>setImmediate(r));
 assert.deepEqual(calls.at(-1),['claim',{id:row.id}]);$.cleanup()
});
