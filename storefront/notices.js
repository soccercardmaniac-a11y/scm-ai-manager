// Appended to notice-panel.js as one ES module. No inbox data or proofs in web storage.
(()=>{
 'use strict';
 const bell=document.getElementById('sc-notice-bell');
 if(!bell||self!==top)return;
 const account=bell.dataset.customer, badge=bell.querySelector('span');
 const en=new URLSearchParams(location.search).get('lang')==='en';
 const t=(vi,eng)=>en?eng:vi, label=t('Thông báo','Notifications');
 const api='https://scm-ai-manager.onrender.com/scm/';
 const anchor='#scm-notices';
 const shortcut=document.createElement('a'), count=document.createElement('span');
 let panel,proof,validUntil=0,active,items=[],timer,writing=false;
 function update(n){
  for(const node of [badge,count]){
   node.hidden=!n;node.textContent=n>99?'99+':n?String(n):''
  }
  bell.title=label+(n?' · '+n+t(' chưa đọc',' unread'):'');
  bell.setAttribute('aria-label',bell.title)
 }
 update(0);
 if(!/^[1-9]\d{0,18}$/.test(account||''))return;
 // Keep the legacy anchor valid for old messages. Every shortcut now
 // opens the same cart, even on pages with an older embedded theme.
 for(const link of document.querySelectorAll('a[href$="/cart#scm-wins"],a.scm-wins[href$="#scm-wins"]')){
  if(link.origin!==location.origin||link.pathname!=='/cart')continue;
  link.href='/cart'+(en?'?lang=en':'');
  const name=t('Giỏ hàng','Cart');
  const target=link.querySelector('span:not(.ca-badge)')||link;
  for(const n of target.childNodes)if(n.nodeType===3&&/giỏ thắng|auction wins|winning cart/i.test(n.nodeValue))n.nodeValue=name;
  link.setAttribute('aria-label',name)
 }
 // Only the authenticated theme and notification bell can mount a basket.
 const wins=document.getElementById('scm-wins');
 if(/^\/cart\/?$/.test(location.pathname)&&wins?.dataset.account===account&&!document.getElementById('scm-offers')){
  const slot=document.createElement('div');
  slot.id='scm-offers';
  Object.assign(slot.dataset,{account:'1',member:'1',basket:'1',customer:account});
  // Prevent a second set of prices/buttons flashing while the signed
  // bundle arrives. A failed import restores the original storefront.
  const pending=document.createElement('style'),hint=document.createElement('p');
  hint.setAttribute('role','status');hint.textContent=t('Đang tải giỏ hàng…','Loading cart…');
  hint.style.cssText='max-width:1090px;margin:24px auto;padding:16px;color:#39516b';
  pending.textContent='#scm-wins,.main-cart-page:not(:has(#scm-offers)){display:none!important}';
  slot.append(hint);wins.before(slot);document.head.append(pending);
  const fallback=setTimeout(()=>{pending.remove();hint.remove()},12000);
  import(api+'offers.js?v=2').then(()=>{if(!slot.shadowRoot)slot.remove()}).catch(()=>slot.remove())
   .finally(()=>{clearTimeout(fallback);pending.remove();hint.remove()})
 }
 for(const a of [bell,shortcut]){
  a.setAttribute('aria-haspopup','dialog');
  a.addEventListener('click',event=>{
   if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
   event.preventDefault();open()
  })
 }
 const links=document.querySelector('#sc89 .ca-nav .ca-list,.col-left-ac .block-account ul');
 if(links){
  const row=document.createElement('li'),icon=bell.querySelector('svg').cloneNode(true);
  icon.setAttribute('width','20');icon.setAttribute('height','20');
  const next=icon.cloneNode(true);next.querySelector('path').setAttribute('d','m9 6 6 6-6 6');
  next.setAttribute('width','16');next.setAttribute('height','16');
  shortcut.href=anchor;count.className='ca-badge';
  shortcut.append(icon,document.createTextNode(label),count,next);row.append(shortcut);links.prepend(row)
  if(typeof installMyCoupons==='function')installMyCoupons({links,account,auth:freshProof,post,t,en})
 }
 async function post(path,body,flags){
  const res=await fetch(api+path,{...flags,method:'POST',credentials:'omit',
   headers:{'content-type':'application/json'},body:JSON.stringify(body)});
  if(!res.ok)throw Error(res.status===401?'session':res.status===429?'slow':'service');
  return res.json()
 }
 async function authenticate(flags){
  if(proof&&Date.now()<validUntil)return proof;
  const start=Date.now();
  const verified=await freshProof(flags);
  validUntil=start+55000;
  return proof=verified
 }
 async function freshProof(flags){
  const {challenge,pages}=await post('auction/v1',{op:'challenge'},flags);
  if(!/^[a-f0-9]{48}$/.test(challenge)||!Array.isArray(pages)||pages.length!==2||pages[0]===pages[1]||
     !pages.every(n=>Number.isInteger(n)&&n>=100000000&&n<900000000))throw Error('service');
  const responses=await Promise.all(pages.map(async n=>{
   const r=await fetch('/dau-gia?page='+n,{...flags,credentials:'same-origin'});
   if(!r.ok)throw Error('service');
   const signed=(await r.text()).match(/<template id="sl-proof">([0-9]+\.[0-9]+\.[a-f0-9]{64})<\/template>/i)?.[1];
   if(!signed?.startsWith(account+'.'+n+'.'))throw Error('session');
   return signed
  }));
  if(flags.signal.aborted)throw Error('cancelled');
  return {challenge,responses}
 }
 function schedule(delay=30000){
  clearTimeout(timer);
  if(!document.hidden)timer=setTimeout(()=>{if(!writing)load(panel?.isOpen()?'list':'count')},delay)
 }
 async function load(op,ids){
  clearTimeout(timer);
  active?.abort();
  const ctrl=active=new AbortController();
  const flags={signal:ctrl.signal,cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'};
  const timeout=setTimeout(()=>ctrl.abort(),15000);
  try{
   const data=await post('notices',{op,ids,proof:await authenticate(flags)},flags);
   if(active!==ctrl||ctrl.signal.aborted)return false;
   if(!Number.isInteger(data.unread)||data.unread<0||
       (op!=='count'&&!Array.isArray(data.items)))throw Error('service');
   update(data.unread);
   if(panel?.isOpen()&&op!=='count'){
    items=data.items;panel.render(data)
   }
   return true
  }catch(e){
   if(active!==ctrl)return false;
   proof=null;
   if(e.message==='session'){items=[];update(0)}
   if(panel?.isOpen()&&(op!=='read'||e.message==='session')){
    panel.error(e.message==='session'?t('Phiên đăng nhập đã thay đổi. Hãy tải lại trang.','Your sign-in changed. Reload this page.'):
     e.message==='slow'?t('Vui lòng thử lại sau một phút.','Try again in a minute.'):
     t('Chưa tải được thông báo. Vui lòng thử lại.','Could not load notifications. Please try again.'))
   }
   return false
  }finally{
   clearTimeout(timeout);
   if(active===ctrl){active=null;schedule()}
  }
 }
 async function save(ids){
  if(writing||!ids.length)return false;
  writing=true;
  try{return await load('read',ids)}finally{writing=false}
 }
 function refresh(){
  panel.loading();
  return load('list')
 }
 function open(){
  if(!panel)panel=createPanel({onRead:id=>save([id]),onAll:()=>save(items.filter(i=>!i.read).map(i=>i.id)),
   onRefresh:refresh,onClose:()=>{
    items=[];
    if(location.hash===anchor)history.replaceState(history.state,'',location.pathname+location.search)
   }});
  if(panel.isOpen())return;
  // Reconfirm the current storefront session before any message is shown.
  proof=null;panel.open();refresh()
 }
 function clear(){
  clearTimeout(timer);active?.abort();active=null;proof=null;items=[];update(0);
  if(panel?.isOpen())panel.loading()
 }
 addEventListener('pagehide',()=>{clear();panel?.close()});
 addEventListener('pageshow',e=>{if(e.persisted)schedule(50)});
 addEventListener('hashchange',()=>{if(location.hash===anchor)open();else panel?.close()});
 document.addEventListener('visibilitychange',()=>{
  if(document.hidden){clear()}
  else if(panel?.isOpen())refresh();else schedule(100)
 });
 if(location.hash===anchor)open();else schedule(700)
})();
