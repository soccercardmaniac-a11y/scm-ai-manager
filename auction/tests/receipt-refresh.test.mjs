// Run the actual dialog logic against a deterministic clock, detached DOM
// nodes and a local payment stub. No network, Sapo order or wallet mutation.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';

const src=readFileSync(new URL('../member.js',import.meta.url),'utf8');
const begin=src.indexOf('async function depositQR(');
const end=src.indexOf('function instructions(',begin);
assert.ok(begin>=0&&end>begin);
const receipt={verified:true,amount:20000,code:'TEST',orderNumber:'1234',expires:500,
 receiptPage:'https://shop.test/checkout/thankyou/example'};
const qr={...receipt,image:'data:image/png;base64,EXAMPLE'};
function stub(reply){
 let now=200,views=0;
 const queue=[],calls=[],modal={open:true},document={hidden:false};
 const row={status:'open',intent:{...receipt,status:'waiting'}};
 const make=(tag,text,cls)=>({
  tag,text,cls,style:{},dataset:{},children:[],isConnected:true,
  naturalHeight:200,naturalWidth:200,async decode(){},
  setAttribute(){},
  append(...items){this.children.push(...items)},
  replaceChildren(...items){this.children.forEach(el=>{el.isConnected=false});this.children=items}
 });
 const body=make('body');
 const env={
  document,state:{lots:[row]},modal,location:{origin:'https://shop.test'},URL,
  make,p:t=>make('p',t),pair:()=>make('pair'),vnd:String,clock:()=>now,
  button:(label,click)=>Object.assign(make('button',label),{click}),
  show:(title,...children)=>{views++;body.replaceChildren(...children)},
  refreshReceipt(){},tickPayment(){},msg:{review:'REVIEW'},
  setTimeout:(fn,delay)=>queue.push({fn,delay}),
  ask:async(op,params)=>{
   calls.push([op,params.code]);
   if(calls.length===1)return receipt;
   assert.equal(params.refreshOnly,true);
   return reply(calls.length)
  }
 };
 const launch=runInNewContext(src.slice(begin,end)+'\ndepositQR',env);
 return {launch:()=>launch(row.intent),queue,calls,modal,row,document,
  el:tag=>body.children.find(el=>el.cls==='sl-qr').children.find(el=>el.tag===tag),
  views:()=>views,expire:()=>{now=500},
  advance:async()=>{const {fn,delay}=queue.shift();now+=delay/1000;await fn()}
 };
}

test('Lấy ảnh QR đến chậm trên cùng đơn, giữ nguyên biên nhận và chỉ mở hộp thoại một lần',async()=>{
 const s=stub(n=>n===2?receipt:qr);
 await s.launch();
 const frame=s.el('iframe');
 assert.equal(s.el('a').href,receipt.receiptPage);
 await s.advance();
 assert.equal(s.el('iframe'),frame);
 await s.advance();
 assert.equal(s.el('img').src,qr.image);
 assert.equal(s.el('a').href,receipt.receiptPage);
 assert.deepEqual(s.calls,Array(3).fill(['directQR','TEST']));
 assert.equal(s.views(),1);
 assert.equal(s.queue.length,0);
});
test('Dừng tự tải khi đóng, hết hạn, đã giữ cọc hoặc chuyển đối soát',async()=>{
 for(const stop of [s=>s.modal.open=false,s=>s.expire(),s=>s.row.held=true,s=>s.row.intent.status='review']){
  const s=stub(()=>qr);await s.launch();stop(s);await s.advance();
  assert.equal(s.calls.length,1);assert.equal(s.queue.length,0);assert.ok(!s.el('img'))
 }
});
test('Dừng sau bốn lần đọc lại, cho phép tải thủ công đúng biên nhận',async()=>{
 const s=stub(n=>n>5?qr:receipt);
 await s.launch();
 for(let k=0;k<4;k++)await s.advance();
 assert.equal(s.queue.length,0);assert.equal(s.el('button').hidden,false);
 await s.el('button').click();
 assert.equal(s.el('img').src,qr.image);
 assert.deepEqual(s.calls,Array(6).fill(['directQR','TEST']));
});
test('Không nhận ảnh sai đơn hoặc ảnh về sau khi khách đã cọc',async()=>{
 const a=stub(()=>({...qr,orderNumber:'999'}));await a.launch();await a.advance();
 assert.ok(!a.el('img'));assert.equal(a.queue.length,0);
 const b=stub(()=>{b.row.held=true;return qr});await b.launch();await b.advance();
 assert.ok(!b.el('img'));assert.equal(b.queue.length,0);
});
