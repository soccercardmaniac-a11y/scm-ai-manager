(()=>{
 'use strict';
 const en=new URLSearchParams(location.search).get('lang')==='en';
 const root=document.querySelector('[data-sc-kind]');
 if(!root)return;
 const type=root.dataset.scKind, home=type==='home', shop=!!document.querySelector('.sc-shop .s-tile');
 const switcher=document.querySelector('.sc-switch');
 if(switcher){
  const path=new URL(location.href);
  if(en){path.searchParams.delete('lang');switcher.textContent='Tiếng Việt';switcher.lang='vi'}
  else path.searchParams.set('lang','en');
  switcher.href=path.pathname+path.search;
 }
 const label={home:en?'All':'Tất cả',single:en?'Trading Cards':'Thẻ lẻ',box:'Box & Pack',supplies:'Supplies'};
 if(type==='single')document.title=label.single+' | SCM Hobby Store';
 const grid=root.querySelector('.sc-tiles'),tabs=root.querySelector('.sc-tabs'),more=root.querySelector('.sc-more'),placeholder=root.querySelector('.sc-placeholder');
 const count=document.getElementById('sc-count');
 const site='https://scm-ai-manager.onrender.com/scm/auction/';
 const family=lot=>lot.category==='pack'?'box':lot.category;
 const say=(vi,eng)=>en?eng:vi;
 const now=()=>Math.floor((performance.now()-stamp)/1000)+epoch;
 const columns=()=>matchMedia('(max-width:720px)').matches?2:matchMedia('(max-width:900px)').matches?3:matchMedia('(max-width:1150px)').matches?4:5;
 const families=['single','box','supplies'];
 let lots=[],selection='home',epoch=0,stamp=0,limit=0,key='',lastCols=columns(),busy=false;
 function el(tag,name,text){
  const node=document.createElement(tag);
  if(name)node.className=name;
  if(text!==undefined)node.textContent=text;
  return node
 }
 function card(lot){
  const a=el('a','sc-tile'),pic=el('span','sc-pic'),img=el('img'),meta=el('span','sc-meta'),clock=el('time');
  a.href='/dau-gia?page='+lot.shareCode+(en?'&lang=en':'');
  a.title=lot.title;
  img.loading='lazy';img.alt='';img.decoding='async';img.src=lot.image;
  pic.append(img);clock.dataset.end=lot.end;
  clock.dateTime=new Date(lot.end*1000).toISOString();
  meta.append(el('span','',lot.category==='single'?label.single:lot.category==='supplies'?'Supplies':lot.category==='box'?'Box':'Pack'),clock);
  const bottom=el('span','sc-bottom'),quote=el('span','sc-quote');
  quote.append(el('small','',lot.bids?say('Giá hiện tại','Current bid'):say('Giá khởi điểm','Starting bid')),
   el('span','sc-bids',lot.bids+say(' lượt đặt',lot.bids===1?' bid':' bids')));
  bottom.append(quote,el('strong','',lot.price.toLocaleString('vi-VN')+'₫'),el('span','sc-bid',say('Đấu giá','Place bid')));
  a.append(pic,meta,el('h3','sc-name',lot.title),bottom);
  return a
 }
 function timers(){
  const t=now(),pad=n=>String(n).padStart(2,'0');
  for(const clock of grid.querySelectorAll('time')){
   const sec=Math.max(0,Number(clock.dataset.end)-t),days=Math.floor(sec/86400);
   clock.textContent=(days?days+say(' ngày ','d '):say('Còn ','Ends in '))+[Math.floor(sec/3600)%24,Math.floor(sec/60)%60,sec%60].map(pad).join(':');
   clock.classList.toggle('sc-urgent',sec<3600)
  }
 }
 // Feature the best-supported lot in each category before filling remaining places.
 function highlights(rows,n){
  const priority=[10022,10044,10030,10014,10018];
  const rank=i=>{const index=priority.indexOf(i.shareCode);return index<0?priority.length:index};
  const ordered=rows.slice().sort((a,b)=>b.bids-a.bids||rank(a)-rank(b)||a.end-b.end);
  const first=families.map(k=>ordered.find(i=>family(i)===k)).filter(Boolean);
  return [...new Set(first.concat(ordered))].slice(0,n)
 }
 function draw(){
  const all=lots.filter(l=>l.end>now()),available=families.filter(k=>all.some(l=>family(l)===k));
  if(!available.includes(selection))selection='home';
  const group=home?selection:type;
  const matches=all.filter(l=>group==='home'||family(l)===group);
  root.hidden=!home&&shop&&!matches.length;
  placeholder.hidden=matches.length>0;
  if(!matches.length)placeholder.textContent=say('Hiện chưa có phiên nào đang mở.','No auctions are live right now.');
  if(count)count.textContent=all.length?all.length+say(' phiên đang mở',' live auctions'):'';
  if(tabs){
   tabs.hidden=available.length<2;
   const names=['home',...available];
   if(names.join()!==tabs.dataset.keys){
    tabs.dataset.keys=names.join();
    tabs.replaceChildren(...names.map(k=>{
     const b=el('button','',label[k]);b.type='button';b.dataset.tab=k;
     b.onclick=()=>{selection=k;draw()};return b
    }))
   }
   for(const b of tabs.children)b.setAttribute('aria-pressed',String(b.dataset.tab===selection))
  }
  const n=columns(),take=limit||(shop?2*n:Math.max(20,4*n));
  const visible=home?highlights(matches,n===2?4:n):matches.slice(0,take);
  if(more){more.hidden=matches.length<=take;more.textContent=say('Xem thêm phiên','Show more auctions')+' ('+Math.max(0,matches.length-take)+')'}
  const next=JSON.stringify(visible);
  if(next!==key){
   const links=new Map(Array.from(grid.children,a=>[a.href,a]));
   const fresh=visible.map(lot=>{
    const a=card(lot),old=links.get(a.href);
    if(!old)return a;
    old.replaceChildren(...a.childNodes);old.title=a.title;
    return old
   });
   const focused=document.activeElement;
   fresh.forEach((a,k)=>{if(grid.children[k]!==a)grid.insertBefore(a,grid.children[k]||null)});
   while(grid.children.length>fresh.length)grid.lastElementChild.remove();
   if(fresh.includes(focused)&&document.activeElement!==focused)focused.focus({preventScroll:true});
   key=next
  }
  timers()
 }
 if(more)more.onclick=()=>{limit=Infinity;draw()};
 const fallback=placeholder.cloneNode(true);
 async function update(){
  if(busy||document.hidden)return;
  busy=true;
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),7000);
  try{
   const response=await fetch(site+'featured.json',{credentials:'omit',signal:controller.signal});
   if(!response.ok)throw Error();
   const data=await response.json();
   if(!Number.isSafeInteger(data.now)||!Array.isArray(data.lots))throw Error();
   epoch=data.now;stamp=performance.now();
   lots=data.lots.filter(l=>l&&Number.isSafeInteger(l.end)&&l.end>epoch&&l.end<1e11&&typeof l.title==='string'&&
     Number.isSafeInteger(l.bids)&&l.bids>=0&&Number.isSafeInteger(l.price)&&l.price>=0&&Number.isInteger(l.shareCode)&&l.shareCode>10000&&l.shareCode<1e8&&
     l.image===site+'share/'+l.shareCode+'.jpg'&&families.includes(family(l)));
   draw()
  }catch{
   if(!epoch||performance.now()-stamp>30000){
    lots=[];draw();root.hidden=false;placeholder.hidden=false;
    placeholder.replaceChildren(...fallback.cloneNode(true).childNodes);
    if(en){const a=placeholder.querySelector('a');if(a){a.textContent=a.dataset.scEn;a.href='/dau-gia?lang=en'}}
   }
  }finally{clearTimeout(timeout);busy=false}
 }
 setInterval(()=>{
  if(!epoch||document.hidden)return;
  const t=now(),next=columns();
  if(next!==lastCols||lots.some(l=>l.end<=t)){
   lots=lots.filter(l=>l.end>t);lastCols=next;draw()
  }else timers()
 },1000);
 setInterval(update,15000);
 document.addEventListener('visibilitychange',()=>{if(!document.hidden){if(epoch)draw();update()}});
 update()
})();
