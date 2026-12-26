// Simulate extension messages and signed-ticket responses. No real data or network.
const assert=require('node:assert/strict'),test=require('node:test');
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const worker=fs.readFileSync(path.join(__dirname,'..','worker.js'),'utf8');
const scm='https://scmhobbystore.com/dau-gia?doi-tac=1&giao-hang=1';
function fixture(opts={}){
 const events=[],storage={},id='extension';
 const sender={id,frameId:0,tab:{id:37},url:scm};
 let receive,next=66;
 const binding='f'.repeat(32),quoteId='1'.repeat(32),dimensions=[23,15,7];
 const job={binding,order:'7878',quoteId,grams:430,goods:890000,dimensions};
 const chrome={runtime:{id,onMessage:{addListener(fn){receive=fn}}},
  storage:{session:{async get(k){return {[k]:storage[k]}},async set(v){Object.assign(storage,v)},async remove(k){delete storage[k]}}},
  tabs:{async create({url,active}){
   assert.equal(url,'https://scmgroup.mysapo.net/admin/orders/7878#scm-spx-desk-'+binding);
   assert.equal(active,false);events.push('background');return {id:next++}
  },async update(){events.push('unexpected-tab-switch')},
  async get(){return {active:!!opts.active}},async remove(){events.push('remove')},
  async sendMessage(tab,msg,{frameId}){
   assert.equal(frameId,0);events.push(msg.action);
   if(msg.action==='confirmSPX'){
    assert.equal(tab,37);assert.equal(msg.orderCount,3);assert.equal(msg.syncSapo,true);
    return {ok:!opts.cancel}
   }
   assert.ok(tab>=66);assert.equal(msg.arm,undefined);
   if(msg.action==='quote')return {ok:!opts.noQuote,total:16000,voucher:'DEMO 1_50%',offers:[{code:'DEMO 1_50%',total:16000,discount:16000}]};
   if(msg.action==='submit')return {ok:!opts.lost};
   if(msg.action==='discard')return {ok:!opts.touched};
   return {ok:true}
  }}};
 async function fetch(url,init){
  assert.equal(init.credentials,'omit');assert.equal(init.redirect,'error');
  const {action,ticket}=JSON.parse(init.body);
  assert.equal(ticket,action==='arm'?'a'.repeat(64):'b'.repeat(64));
  events.push('ticket-'+action);
  return {ok:true,json:()=>action==='arm'?{armed:true}:action==='quote'?job:
   {...job,syncSapo:true,orderCount:3,total:16000,arm:'a'.repeat(64),...opts.override}}
 }
 vm.runInNewContext(worker,{chrome,fetch,setTimeout,URL});
 return {events,run:action=>new Promise(resolve=>receive({action,ticket:'b'.repeat(64)},sender,value=>setImmediate(resolve,value))),
   accepts:source=>receive({action:'quote',ticket:'b'.repeat(64)},source,()=>{}),sender}
}
test('Stay on SCM, confirm sync, verify and arm once even when result from Sapo is uncertain',async()=>{
 const {run,events}=fixture({lost:true});
 const quote=await run('quote');
 assert.equal(quote.ok,true);assert.equal(quote.voucher,'DEMO 1_50%');assert.equal(quote.offers[0].code,'DEMO 1_50%');
 assert.equal((await run('book')).ok,false);
 assert.equal((await run('book')).cancelled,true);
 assert.deepEqual(events,['ticket-quote','background','ready','quote','ticket-book','confirmSPX','verify','ticket-arm','submit','ticket-book']);
});
test('An edited quote, failure or cancelled confirmation never activates Sapo or sends an order',async()=>{
 for(const opts of [{override:{dimensions:[23,15,8]}},{override:{dimensions:null}},{override:{goods:60000}},
   {override:{order:'7880'}},{cancel:true},{noQuote:true}]){
  const {run,events}=fixture(opts);
  await run('quote');assert.equal((await run('book')).cancelled,true);
  assert.ok(!events.some(v=>['ticket-arm','submit','unexpected-tab-switch'].includes(v)));
 }
});
test('Only clean up an untouched inactive preview and never a submitted tab',async()=>{
 for(const opts of [{},{active:true},{touched:true},{lost:true}]){
  const {run,events}=fixture(opts);
  await run('quote');if(opts.lost)await run('book');
  await run('quote');assert.equal(events.includes('remove'),!Object.keys(opts).length)
 }
});
test('Keep original origin, frame, and page restrictions',()=>{
 const {events,accepts,sender}=fixture();
 for(const change of [{frameId:1},{url:'https://scmhobbystore.com/dau-gia'},{url:scm.replace('scmhobbystore','other')},{id:'another'}]){
  assert.equal(accepts({...sender,...change}),undefined)
 }
 assert.deepEqual(events,[]);
});
test('The SCM bridge reports 2.1 and shows sync impact only on a confirmed sync request',async()=>{
 const bridge=fs.readFileSync(path.join(__dirname,'..','bridge.js'),'utf8');
 const location=new URL(scm),replies=[],prompts=[];
 let receive,listen,sync=true;
 const window={addEventListener(type,fn){listen=fn},postMessage(msg,target){
  assert.equal(target,location.origin);replies.push(msg)
 },confirm(text){prompts.push(text);return true}};
 window.top=window;
 const chrome={runtime:{id:'extension',onMessage:{addListener(fn){receive=fn}},async sendMessage({action}){
  if(action==='quote')return {ok:true,voucher:'DEMO 1_50%',offers:[{code:'DEMO 1_50%'}]};
  return new Promise(resolve=>receive({action:'confirmSPX',syncSapo:sync,orderCount:4,order:'42',grams:350,total:17600},{id:'extension'},resolve))
 }}};
 vm.runInNewContext(bridge,{window,location,chrome,URLSearchParams,document:{visibilityState:'visible'}});
 const run=action=>listen({source:window,origin:location.origin,data:{type:'scm-spx-request',requestId:'a'.repeat(36),action,ticket:'b'.repeat(64)}});
 await run('ping');assert.equal(replies[0].version,'2.1.0');assert.equal(replies[0].dimensions,true);
 await run('book');assert.ok(replies[1].ok);
 assert.match(prompts[0],/đồng bộ mã cho 4 đơn/);assert.match(prompts[0],/COD 0đ/);
 sync=false;await run('book');assert.doesNotMatch(prompts[1],/đồng bộ mã/);
 await run('quote');assert.equal(replies[3].voucher,'DEMO 1_50%');assert.equal(replies[3].offers[0].code,'DEMO 1_50%');
});
