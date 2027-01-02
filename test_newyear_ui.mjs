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
globalThis.location={href:'https://scmhobbystore.com/dau-gia?li-xi=2027'};
globalThis.window={matchMedia:()=>({matches:true}),confirm:()=>false};
const fixture=async opt=>{
 const el=new Stub();
 const cleanup=await mount({shadowRoot:el,isConnected:true},opt);
 return Object.assign(k=>el.querySelector(k),{el,cleanup})
};
const initial={phase:'open',limit:2,remaining:2,history:[]};
const prize=(name,fields={})=>({id:'c'.repeat(32),prize:name,at:1798877000,claimed:false,...fields});
test('Only the explicit demo can render simulated gifts. The UI shows current prizes.',async()=>{
 let calls=0;
 const $=await fixture({preview:true,api:()=>{calls++}});
 assert.equal($('.preview').hidden,false);
 assert.match($.el.innerHTML,/Mở pack <span>lì xì SCM/);
 assert.equal($('.open-pack').textContent,'Mở thử');
 assert.equal($('.pack')['aria-label'],'Mở thử pack lì xì SCM');
 assert.match($.el.innerHTML,/12H · 02.01.2027/);
 assert.match($.el.innerHTML,/Không áp dụng cùng các chương trình khuyến mãi khác/);
 assert.doesNotMatch(source.toString(),/10K|10[.]000đ|Toploader|35PT|01[.]01[.]2027|v10/i);
 assert.equal($('.grid').nodes.length,4);
 await $('.pack').onclick();
 assert.equal($('.mine').textContent,1);assert.equal($('dialog').open,true);
 await $('.pack').onclick();assert.equal($('.mine').textContent,1);
 $('dialog').close();assert.equal($('.pack')['data-open'],'no');
 await $('.open-pack').onclick();assert.equal($('.open-pack').disabled,true);
 assert.equal(calls,0);$.cleanup()
});
test('Four-tier display keeps the slab collage and never prints voucher stock',async()=>{
 const slabs=Array.from({length:12},(_,i)=>'https://example.com/'+i+'.jpg');
 const $=await fixture({preview:true,slabs});
 const cards=$('.grid').nodes;
 assert.match($.el.innerHTML,/100% có giải/);
 assert.doesNotMatch($.el.innerHTML,/40K|1 SLAB|Thẻ lẻ|Quà may mắn/);
 assert.doesNotMatch($.el.innerHTML,/quay|wheel|rotor|200 lượt|200 phần|số lượng voucher|[0-9]+ voucher/i);
 assert.match($.el.innerHTML,/class="pack-logo"/);
 assert.deepEqual(cards.map(c=>c.nodes[1].nodes[0].textContent),
  ['Giải nhất','Giải nhì','Giải ba','Giải tư']);
 assert.deepEqual(cards.map(c=>c.nodes[1].nodes[0].nodes.map(item=>item.textContent)),
  [['× 1'],['× 2'],['× 10'],[]]);
 assert.ok(cards[1].nodes[0].nodes.filter(el=>el.className==='fan').length>=9);
 assert.equal(cards[1].nodes[1].nodes[1].textContent,'1 pack SLABAY');
 assert.equal(cards[1].nodes[1].nodes[2].textContent,'Bóng đá hoặc bóng rổ');
 assert.doesNotMatch(source.toString(),/2 pack slab|2 packs slab|vòng quay/i);
 assert.equal(cards[2].nodes[1].nodes[1].textContent,'Voucher 50.000đ');
 assert.equal(cards[2].nodes[1].nodes[2].textContent,'Cho đơn từ 200.000đ');
 assert.equal(cards[3].nodes[1].nodes[1].textContent,'Voucher 30.000đ');
 assert.equal(cards[3].nodes[1].nodes[2].textContent,'Cho đơn từ 150.000đ');
 $.cleanup()
});
test('Network uncertainty retries a single token, including double clicks',async()=>{
 const calls=[];const result=prize('packs');
 const $=await fixture({logged:true,api:async(op,args)=>{
  if(op==='status')return initial;
  assert.equal(args.round,2);calls.push(args.requestId);
  if(calls.length===1)throw Error('offline');
  return {...initial,remaining:1,history:[result],result}
 }});
 await Promise.all([$('.open-pack').onclick(),$('.pack').onclick()]);
 assert.equal(calls.length,1);assert.match($('.open-pack').textContent,/Kiểm tra lại/);
 await $('.open-pack').onclick();assert.match(calls[0],/^[0-9a-f]{32}$/);
 assert.deepEqual(calls,[calls[0],calls[0]]);assert.equal($('.winning').hidden,false);$.cleanup()
});
test('All four lucky pack reveals use the server receipt, including the final pack',async()=>{
 let i=0;
 for(const name of ['box','packs','v50','v30']){
  const result=prize(name);
  const $=await fixture({logged:true,api:async op=>op==='status'?initial:
   {...initial,remaining:0,phase:'soldout',history:[result],result}});
  assert.equal($('.preview').hidden,true);assert.equal($('.open-pack').textContent,'MỞ LÌ XÌ');await $('.open-pack').onclick();
  assert.equal($('.celebrate h2').textContent,['Giải nhất','Giải nhì','Giải ba','Giải tư'][i]);
  assert.equal($('.pack')['data-open'],'yes');
  assert.equal($('.gift-label').textContent,['BOX BARÇA','1 PACK SLABAY','VOUCHER','VOUCHER'][i]);
  assert.equal($('.gift-value').textContent,['350K','80K','50K','30K'][i++]);
  assert.equal($('.open-pack').disabled,true);assert.equal($('dialog').open,true);$.cleanup()
 }
});
test('Unsealing blocks double opening until the result is dismissed, also on cleanup',async()=>{
 const original=window.matchMedia;
 window.matchMedia=()=>({matches:false});
 let issued=0;
 const result=prize('box');
 const $=await fixture({logged:true,api:async op=>{
  if(op==='status')return initial;
  issued++;return {...initial,remaining:1,history:[result],result}
 }});
 try{
  const opening=$('.pack').onclick();
  await new Promise(done=>setImmediate(done));
  assert.equal($('.pack')['data-open'],'yes');
  assert.equal($('.open-pack').disabled,true);
  await $('.open-pack').onclick();
  assert.equal(issued,1);
  $.cleanup();await opening;
  assert.notEqual($('dialog').open,true);
 }finally{window.matchMedia=original}
});
test('Guests, ineligible and closed states cannot open packs',async()=>{
 for(const s of [{logged:false},{phase:'upcoming'},{phase:'disabled'},{phase:'ended'},{phase:'soldout'},{limit:0},{limit:1}]){
  const calls=[];
  const $=await fixture({logged:s.logged!==false,api:async op=>{calls.push(op);return {...initial,...s,remaining:0}}});
  assert.equal($('.open-pack').disabled,true);await $('.pack').onclick();assert.deepEqual(calls,['status']);$.cleanup()
 }
});
test('Manager can track deliveries and coupons but there are no manual award controls',async()=>{
 const calls=[];
 const $=await fixture({logged:true,api:async(op,p)=>{
  calls.push([op,p]);
  if(op==='status')return {...initial,owner:true};
  assert.equal(op,'winners');
  const awards=p.group==='gifts'?[prize('box',{cid:'504',stacked:true}),prize('packs',{cid:'505',stacked:true}),prize('packs',{cid:'506',claimed:true})]:[prize('v50',{cid:'506',voucherState:'active'}),prize('v30',{cid:'507',voucherState:'active'})];
  return {owner:true,winners:awards}
 }});
 try{
  assert.equal(calls.length,1);assert.equal($(".open-pack").disabled,true);
  const panel=$(".owner");panel.open=true;panel.ontoggle();
  await new Promise(r=>setImmediate(r));
  assert.deepEqual(calls[1],['winners',{group:'gifts'}]);
  const report=panel.querySelector('.owner-note'),list=panel.querySelector('.history');
  assert.match(report.textContent,/1 box DAKA Barça/);
  assert.match(report.textContent,/1 pack SLABAY bóng đá/);
  assert.equal(list.nodes.length,3);
  assert.ok(list.nodes.every(item=>item.nodes.every(n=>!n.onclick&&!n.href)));
  panel.querySelector('.filter-vouchers').onclick();
  await new Promise(r=>setImmediate(r));
  assert.deepEqual(calls[2],['winners',{group:0}]);
  assert.match(report.textContent,/2\/2 mã đã lưu/);
  assert.ok(list.nodes[0].nodes.every(n=>!n.onclick&&!n.href));
  assert.doesNotMatch(source.toString(),/mã nhận quà|xác nhận đã trao|redeem|tel:|['"]claim['"]/i)
 }finally{$.cleanup()}
});
test('No public rules panel, eligibility copy or coupon expiry outside of receipts',async()=>{
 const $=await fixture({logged:false,couponEnd:1798909200,api:async()=>({...initial,limit:0,remaining:0})});
 assert.doesNotMatch(source.toString(),/rulebox|Cách tham gia|Tài khoản mới có|Tài khoản mới tạo/i);
 assert.doesNotMatch($.el.innerHTML,/Voucher dùng đến|Đã thanh toán đơn|tối đa 2 lượt/i);
 assert.equal($('.login').hidden,false);assert.equal($('.info').textContent,'');
 assert.equal($('.refresh').hidden,true);$.cleanup()
});
test('One free turn is usable during verification, then only the remaining upgrade is shown',async()=>{
 const row=prize('v30',{expires:1798909200});
 let used=false,paid=false;
 const $=await fixture({logged:true,api:async op=>{
  const s={phase:'open',limit:paid?2:1,paymentPending:!paid};
  if(op==='spin'){used=true;s.result=row}
  return {...s,remaining:s.limit-Number(used),history:used?[row]:[]}
 }});
 assert.equal($('.mine').textContent,1);assert.equal($('.pack').disabled,false);
 await $('.pack').onclick();$('dialog').close();
 assert.equal($('.pack').disabled,true);assert.equal($('.refresh').hidden,false);
 assert.match($('.info').textContent,/Cập nhật lượt/);
 assert.ok($('.winning').querySelector('.history').nodes[0].nodes.some(n=>n.textContent?.includes('Voucher dùng đến')));
 paid=true;await $('.refresh').onclick();
 assert.equal($('.mine').textContent,1);assert.equal($('.pack').disabled,false);
 assert.doesNotMatch($('.info').textContent,/Cập nhật lượt/);$.cleanup()
});
test('Foil feedback never unseals a pack without a verified result',async()=>{
 let reject;
 const $=await fixture({logged:true,api:op=>op==='status'?initial:new Promise((_,fail)=>{reject=fail})});
 const opening=$('.pack').onclick();
 assert.equal($('.pack')['data-wait'],'yes');assert.equal($('.pack')['aria-busy'],'true');
 assert.notEqual($('.pack')['data-open'],'yes');
 reject(Error('offline'));await opening;
 assert.equal($('.pack')['data-wait'],'no');assert.equal($('.pack')['aria-busy'],'false');
 assert.notEqual($('.pack')['data-open'],'yes');assert.equal($('.mine').textContent,2);
 assert.match($('style').textContent,/prefers-reduced-motion:reduce/);$.cleanup()
});
test('Voucher receipts link to the account without putting the code in the URL',async()=>{
 const result=prize('v30',{voucherState:'active',expires:1798909200});
 const $=await fixture({logged:true,api:async()=>({...initial,remaining:1,history:[result]})});
 const receipt=$('.winning').querySelector('.history').nodes[0];
 const links=receipt.nodes.filter(a=>a.href);
 assert.equal(links.length,1);
 assert.equal(links[0].href,'/account#ma-giam-gia');
 assert.equal(links[0].textContent,'Mã giảm giá của tôi');
 $.cleanup()
});
test('Owner inventory and isolated demonstration do not issue packs or touch the live stock',async()=>{
 const calls=[];
 const inv={capacity:200,opened:4,available:196,prizes:{
  box:{left:1,total:1},packs:{left:1,total:2},v50:{left:9,total:10},v30:{left:185,total:187}}};
 const $=await fixture({logged:true,api:async op=>{
  calls.push(op);
  return {...initial,owner:true,available:196,inventory:inv,limit:0,remaining:0}
 }});
 try{
  assert.equal($('.overview').hidden,false);
  assert.deepEqual($('.totals').nodes.map(n=>n.nodes[1].textContent),['4','196','196']);
  assert.equal($('.balance').nodes[1].nodes[1].textContent,'Còn 1 / 2');
  assert.equal($('.owner-demo').hidden,false);
  await $('.owner-demo').onclick();
  assert.equal($('dialog').open,true);
  assert.equal($('.celebrate h2').textContent,'Kết quả mở thử');
  assert.equal($('.winning').hidden,true);assert.equal($('.open-pack').disabled,true);
  assert.deepEqual(calls,['status']);
  $('dialog').close();
  await $('.refresh-stock').onclick();
  assert.deepEqual(calls,['status','status']);
 }finally{$.cleanup()}
});
test('No admin figures or simulated button for a regular account',async()=>{
 const calls=[];
 const $=await fixture({logged:true,api:async op=>{calls.push(op);return {...initial,owner:false}}});
 assert.equal($('.overview').hidden,true);assert.equal($('.owner-demo').hidden,true);
 await $('.owner-demo').onclick();await $('.refresh-stock').onclick();
 assert.deepEqual(calls,['status']);$.cleanup()
});
test('The centre stage moves the same pack, then restores it before showing the result',async()=>{
 const $=await fixture({preview:true});
 const stage=$('.reveal-stage'),place=$('.pack-place'),pack=$('.pack');
 place.getBoundingClientRect=()=>({height:320});
 place.append=n=>{n.parentNode=place};stage.prepend=n=>{n.parentNode=stage};
 pack.parentNode=place;
 const opening=$('.open-pack').onclick();
 await new Promise(done=>setImmediate(done));
 assert.equal(stage.open,true);assert.equal(pack.parentNode,stage);
 assert.equal(place.style.minHeight,'320px');assert.equal(pack['data-open'],'yes');
 assert.notEqual($('dialog').open,true);
 stage.oncancel({preventDefault(){}});await opening;
 assert.equal(stage.open,false);assert.equal(pack.parentNode,place);
 assert.equal($('dialog').open,true);$.cleanup()
});
test('A single destination for each gift both at reveal and in account history',async()=>{
 for(const key of ['v50','packs','box','v30']){
  const row=prize(key,key.startsWith('v')?{voucherState:'active'}:{stacked:true});
  const $=await fixture({logged:true,api:async op=>op==='status'?initial:
    {...initial,remaining:1,history:[row],result:row}});
  try{
   await $('.open-pack').onclick();
   for(const receipt of [$('.award').nodes[0],$('.winning').querySelector('.history').nodes[0]]){
    const links=receipt.nodes.filter(n=>n.href);
    assert.equal(links.length,1);
    assert.equal(links[0].href,key.startsWith('v')?'/account#ma-giam-gia':'/dau-gia?kho=1');
    const displayed=receipt.nodes.map(n=>n.textContent).join(' ');
    assert.match(displayed,key.startsWith('v')?/Đã lưu vào kho mã giảm giá/:/Đã thêm vào Stack/);
    assert.ok(!displayed.includes(row.id));
    assert.match(displayed,/02\/01\/2027/);
    if(key==='packs')assert.match(displayed,/Mặc định là bóng đá. Muốn chọn bóng rổ, bạn nhắn SCM trước khi yêu cầu giao hàng/);
    if(key.startsWith('v')){
     assert.match(displayed,/Không áp dụng cùng các chương trình khuyến mãi khác/);
     assert.match(displayed,key==='v50'?/50[.]000đ cho đơn từ 200[.]000đ/:/30[.]000đ cho đơn từ 150[.]000đ/)
    }
    assert.ok(!receipt.nodes.some(n=>n.onclick))
   }
  }finally{$.cleanup()}
 }
});
test('Processing, expired and delivered awards never prompt for an activation code',async()=>{
 for(const row of [prize('v30',{voucherState:'review'}),prize('v30',{voucherState:'expired'}),prize('box',{claimed:true}),prize('packs',{stacked:false})]){
  const $=await fixture({logged:true,api:async()=>({...initial,history:[row]})});
  try{
   const receipt=$('.winning').querySelector('.history').nodes[0];
   assert.ok(receipt.nodes.every(n=>!n.onclick&&n.textContent!==row.id));
   assert.equal(receipt.nodes.filter(n=>n.href).length,row.prize==='v30'?1:0);
   const text=receipt.nodes.map(n=>n.textContent).join(' ');
   assert.doesNotMatch(text,/Đã thêm vào Stack|Đã lưu vào kho/);
   if(row.voucherState==='expired')assert.match(text,/hết hạn/)
  }finally{$.cleanup()}
 }
});
test('The prelaunch page rechecks eligibility at 12:00 Vietnam time without opening a pack',async()=>{
 const start=1798866000,end=1798909200;
 const calls=[];
 const old=globalThis.setTimeout,clear=globalThis.clearTimeout;
 const timers=new Map();
 globalThis.setTimeout=(cb,ms)=>{timers.set(ms,cb);return ms};
 globalThis.clearTimeout=ms=>timers.delete(ms);
 try{
  const $=await fixture({logged:true,api:async op=>{
   calls.push(op);
   if(calls.length===1)return {...initial,phase:'upcoming',remaining:0,start,end,now:start-5};
   if(calls.length===2)return {...initial,start,end,now:start};
   return {...initial,phase:'ended',remaining:0,start,end,now:end}
  }});
  assert.match($('.info').textContent,/12h ngày 02\/01\/2027/);
  assert.equal($('.stats').hidden,true);
  assert.equal($('.pack').disabled,true);
  await $('.pack').onclick();
  await timers.get(5150)();
  assert.equal($('.pack').disabled,false);
  assert.equal($('.stats').hidden,false);
  await timers.get(12*3600000+150)();
  assert.equal($('.pack').disabled,true);
  assert.deepEqual(calls,['status','status','status']);$.cleanup()
 }finally{globalThis.setTimeout=old;globalThis.clearTimeout=clear}
});
