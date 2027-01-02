import { test } from 'node:test';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import assert from 'node:assert/strict';
const js=readFileSync(new URL('storefront/lixi-home.js', import.meta.url),'utf8');
const cutoff=Date.UTC(2027,0,2,17);
const valid={enabled:true,phase:'open',end:cutoff/1000,now:cutoff/1000-500};
const flush=()=>new Promise(resolve=>setImmediate(resolve));
function load({pathname='/',search='',clock=cutoff-1e6,frame=false,responses=[valid]}={}){
 const times=new Map(), events=new Map(), requests=[];
 const element=()=>({setAttribute(k,v){this[k]=v},removeAttribute(k){delete this[k]}});
 const nodes={a:element(),span:element(),button:element()};
 const root={querySelector:q=>nodes[q]};
 const host={...element(),attachShadow:()=>root,remove(){this.attached=false}};
 const listener={addEventListener(k,f){events.set(k,f)},removeEventListener(k){events.delete(k)}};
 const document={...listener,createElement:()=>host,body:{append(){host.attached=true}},getElementById:()=>host.attached&&host};
 let id=0;
 const env={...listener,Date:class extends Date {static now(){return clock}},document,URLSearchParams,AbortController,
 location:{pathname,search},setTimeout(fn,ms){times.set(++id,{fn,ms});return id},clearTimeout(k){times.delete(k)},
 async fetch(url,options){requests.push({url,...options});const data=responses.shift();if(data instanceof Error)throw data;return{ok:true,json:async()=>data}}};
 env.self=env.window=env;env.top=frame?{}:env;
 const run=()=>runInNewContext(js,env);run();
 return {nodes,document,host,requests,run,events,times,open:()=>host.attached===true&&'data-open' in host,async tick(delay){const found=[...times.entries()].find(([,job])=>job.ms===delay);assert.ok(found,'scheduled '+delay);times.delete(found[0]);await found[1].fn();await flush()}};
}
test('public status only, no tracking parameters, Vietnamese by default',async()=>{
 const l=load({search:'?utm_source=page&fbclid=test'});await flush();assert.equal(l.open(),true);
 assert.equal(l.nodes.span.textContent,'Mở lì xì');assert.equal(l.nodes.a.href,'/dau-gia?li-xi=2027');
 const options=l.requests[0];assert.equal(options.url,'https://scm-ai-manager.onrender.com/scm/auction/v1');
 assert.equal(options.method,'POST');assert.equal(options.credentials,'omit');assert.equal(options.cache,'no-store');assert.equal(options.referrerPolicy,'no-referrer');
 assert.deepEqual(JSON.parse(options.body),{op:'newYear',action:'status',proof:''});
 l.run();assert.equal(l.requests.length,1);
});
test('English link, on-page dismissal cancels timers',async()=>{
 const l=load({search:'?lang=en&utm_source=fb'});await flush();assert.equal(l.nodes.a.href,'/dau-gia?li-xi=2027&lang=en');assert.equal(l.nodes.span.textContent,'Open gift');
 l.nodes.button.onclick();assert.equal(l.open(),false);assert.equal(l.events.size,0);assert.equal(l.times.size,0)
});
test('gift shortcut on all storefront pages, including the auction room',async()=>{
 for(const pathname of ['/','/football-cards','/dau-gia','/grading','/cart','/account','/search','/product-scm']){
  const l=load({pathname});await flush();l.run();
  assert.equal(l.open(),true,pathname);assert.equal(l.requests.length,1);
  assert.equal(l.nodes.a.href,'/dau-gia?li-xi=2027')
 }
});
test('skip iframes and cutoff',()=>{for(const p of [{frame:true},{clock:cutoff}])assert.equal(load(p).requests.length,0)});
test('sold out, disabled, unavailable and stale statuses hide CTA',async()=>{
 for(const state of [{...valid,enabled:false},{...valid,phase:'soldout'},{...valid,end:valid.now},{...valid,now:null},new Error()]){
  const l=load({responses:[valid,state]});await flush();assert.equal(l.open(),true);await l.tick(45000);assert.equal(l.open(),false);
 }
});
test('hard stop with server clock',async()=>{
 const l=load({responses:[{...valid,now:valid.end-2}]});await flush();assert.equal(l.open(),true);await l.tick(2000);assert.equal(l.open(),false);assert.equal(l.times.size,0)
});
test('suspends and checks on BFCache + tab visibility',async()=>{
 const l=load({responses:[valid,valid,{...valid,phase:'soldout'}]});await flush();
 l.events.get('pagehide')();assert.equal(l.open(),false);
 l.events.get('pageshow')({persisted:true});await flush();assert.equal(l.open(),true);
 l.document.hidden=true;l.events.get('visibilitychange')();assert.equal(l.open(),false);
 l.document.hidden=false;l.events.get('visibilitychange')();await flush();assert.equal(l.open(),false);
 assert.equal(l.requests.length,3)
});
test('late success from a previous page lifecycle never revives the widget',async()=>{
 let resolve;const l=load({responses:[new Promise(r=>{resolve=r}),{...valid,enabled:false}]});await flush();
 l.events.get('pagehide')();l.events.get('pageshow')({persisted:true});await flush();resolve(valid);await flush();
 assert.equal(l.open(),false);assert.equal(l.times.size,0)
});
test('Day 2 badge changes at the server opening, then disappears at midnight',async()=>{
 const start=Date.UTC(2027,0,2,5)/1000;
 const l=load({clock:start*1000-5000,responses:[{...valid,phase:'upcoming',now:start-5,start},{...valid,start,now:start}]});
 await flush();assert.equal(l.open(),true);
 assert.equal(l.nodes.span.textContent,'Lì xì lúc 12h');
 assert.equal(l.nodes.a.href,'/dau-gia?li-xi=2027');
 await l.tick(5150);assert.equal(l.nodes.span.textContent,'Mở lì xì');
 assert.equal(l.requests.length,2);
 assert.ok(l.requests.every(r=>JSON.parse(r.body).action==='status'));
 await l.tick(12*3600*1000);assert.equal(l.open(),false)
});
