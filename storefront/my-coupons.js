// Only attach on signed-in account pages. Never put bearer codes in URLs or storage.
function installMyCoupons({links,account,auth,post,t,en}){
 const anchor='#ma-giam-gia', title=t('Mã giảm giá của tôi','My discount codes');
 if(!links||!/^\d+$/.test(account)||document.getElementById('scm-my-coupons'))return;
 function node(tag,text,cls){
  const el=document.createElement(tag);
  if(text)el.textContent=text;
  if(cls)el.className=cls;
  return el
 }
 function icon(d,n){
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');
  for(const [k,v] of Object.entries({width:n,height:n,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':1.8,'stroke-linejoin':'round','stroke-linecap':'round','aria-hidden':true}))svg.setAttribute(k,v);
  path.setAttribute('d',d);svg.append(path);return svg
 }
 function button(text,action,cls){
  const b=node('button',text,cls);b.type='button';b.onclick=action;return b
 }
 const ticket='M4 5h16a1 1 0 0 1 1 1v4a2 2 0 0 0 0 4v4a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-4a2 2 0 0 0 0-4V6a1 1 0 0 1 1-1ZM9 15l6-6m-6 0h.2m5.6 6h.2';
 const link=node('a'),row=node('li'),host=node('div');
 link.href=anchor;link.setAttribute('aria-haspopup','dialog');
 link.append(icon(ticket,20),node('span',title),icon('m9 6 6 6-6 6',16));
 row.append(link);links.prepend(row);
 host.id='scm-my-coupons';
 const root=host.attachShadow({mode:'open'});
 const dlg=node('dialog'),head=node('header'),heading=node('h2',title),list=node('section'),foot=node('footer');
 const close=button('',dismiss,'close'),reload=button(t('Cập nhật','Refresh'),()=>{checks=0;return load()},'reload');
 close.setAttribute('aria-label',t('Đóng','Close'));close.append(icon('M6 6l12 12M6 18L18 6',20));
 heading.id='coupon-title';dlg.setAttribute('aria-labelledby',heading.id);
 list.setAttribute('aria-live','polite');
 head.append(icon(ticket,25),heading,close);
 reload.prepend(icon('M20 11a8 8 0 1 0-1 5M20 5v6h-6',18));
 foot.append(reload);dlg.append(head,list,foot);
 root.append(node('style',`
 :host{all:initial;display:block;height:0}
 *{box-sizing:border-box}
 dialog{--ink:#0b2342;--blue:#075dc5;--line:#e1eaf4;--pad:22px;font:400 14px/1.45 var(--font,Arial,sans-serif);text-align:left;color:var(--ink);background:white;border:0;border-radius:20px;box-shadow:0 20px 80px #07172f42;margin:auto;padding:0;width:min(515px,calc(100% - 24px));max-height:88vh;max-height:88dvh;max-width:none;overflow:hidden;overflow-wrap:anywhere}
 dialog[open]{display:flex;flex-direction:column}
 dialog::backdrop{background:#0518338c}
 header,footer,button,.row{display:flex;align-items:center;gap:10px}
 header{padding:14px var(--pad);border-bottom:1px solid var(--line);color:var(--blue)}
 h2,p{margin:0}h2{font-size:clamp(16px,4vw,20px);line-height:1.2;color:var(--ink)}
 button{border:none;border-radius:10px;flex:none;justify-content:center;min-height:42px;font:inherit;font-weight:700;cursor:pointer;padding:8px 14px;background:var(--blue);color:white}
 button:focus-visible{outline:3px solid #0b95f9;outline-offset:2px}
 button:disabled{opacity:.6;cursor:wait}
 button:hover{filter:brightness(.94)}
 .close,.reload{color:var(--blue);background:#eef5ff}.close{margin-left:auto;min-width:42px;padding:0;border-radius:50%;color:var(--ink)}
 section{padding:var(--pad);background:#f3f7fb;overflow:auto;overscroll-behavior:contain}
 section>p{padding:20px 0;text-align:center}
 footer{justify-content:center;padding:10px var(--pad);border-top:1px solid var(--line)}
 article{background:#fff;border:1px solid #d7e3f1;border-radius:14px;padding:16px;box-shadow:0 2px 5px #07204707}
 article+article{margin-top:12px}
 .row{justify-content:space-between;flex-wrap:wrap}
 strong{font-size:20px;line-height:1.2}
 small{display:block;margin-top:5px;font-size:13px;color:#51637c}
 .status{padding:4px 9px;border-radius:15px;font-size:12px;font-weight:700;color:#4d627f;background:#edf2f8}
 .active{color:#00634a;background:#d9f8ec}
 .unknown,.pending{color:#834200;background:#fff2cc}
 .code{margin-top:14px;border-top:1px dashed #aec4df;padding-top:12px}
 .code :is(code,input){flex:1 1 235px;width:100%;min-width:0;text-align:center;padding:10px 6px;border:1px dashed #85aee3;border-radius:9px;background:#edf5ff;color:#073e84;font:700 clamp(14px,4vw,16px)/1.5 ui-monospace,monospace;user-select:all;-webkit-user-select:all;overflow-wrap:anywhere}
 .code input{font-size:16px}
 .code button{flex:1 0 auto;min-height:46px;background:#075dc5;color:#fff}
 .code button:focus-visible,.code input:focus-visible{outline:3px solid #0b95f9;outline-offset:2px}
 .manual{color:#82440a;margin-top:9px}
 .note{font-size:13px;margin-top:8px;color:#455c74}
 @media(max-width:470px){dialog{--pad:14px}article{padding:12px}.code button{width:100%}header{gap:7px}}
 `),dlg);
 document.body.append(host);
 const labels={active:t('Còn hiệu lực','Available'),expired:t('Hết hạn','Expired'),used:t('Đã dùng','Used'),
  pending:t('Đang xử lý','Processing'),unknown:t('Chưa xác minh','Unconfirmed')};
 const pendingDelays=[5,10,15,20,25,...Array(8).fill(30)];
 let active,timer,checks=0;
 function clear(){
  active?.abort();active=null;clearTimeout(timer);
  list.replaceChildren();reload.disabled=false
 }
 function dismiss(){
  clear();if(dlg.open)dlg.close();
  if(location.hash===anchor)history.replaceState(history.state,'',location.pathname+location.search)
 }
 function card(item,now){
  const {amount,expires,code,source}=item;
  const legacy=amount===10000;
  const day2=(amount===50000&&item.minimum===200000||amount===30000&&item.minimum===150000)&&item.combinable===false;
  if(!Object.hasOwn(labels,item.state)||source!=='ny2027'||!Number.isSafeInteger(expires)||(!legacy&&!day2))throw Error('invalid');
  const state=expires<=now&&item.state!=='used'?'expired':item.state;
  const card=node('article'),top=node('div','','row');
  const money=value=>value.toLocaleString(en?'en-US':'vi-VN')+t('đ','₫');
  top.append(node('strong',t('Giảm '+money(amount),money(amount)+' off')),node('span',labels[state],'status '+state));
  const until=new Date(expires*1000-1).toLocaleString(en?'en-GB':'vi-VN',{timeZone:'Asia/Ho_Chi_Minh',hour:'2-digit',minute:'2-digit',day:'2-digit',month:'2-digit',year:'numeric',hourCycle:'h23'});
  const terms=legacy?t('Lì xì SCM 2027 · Đơn từ 0đ','SCM New Year 2027 · No minimum spend'):
   t('Lì xì SCM mùng 2 · Đơn từ '+money(item.minimum)+' trước phí vận chuyển',
     'SCM New Year · 2 Jan · Orders from '+money(item.minimum)+' before shipping');
  card.append(top,node('small',terms),
    node('small',t('Hạn dùng ','Expires ')+until+t(' (giờ Việt Nam)',' (Vietnam time)')));
  if(day2)card.append(node('small',t('Không áp dụng cùng các chương trình khuyến mãi khác.','Cannot be combined with other promotions.')));
  if(state==='pending')card.append(node('p',checks<pendingDelays.length?
   t('SCM đang đồng bộ mã. Mục này sẽ tự cập nhật.','SCM is syncing your code. This list will refresh automatically.'):
   t('SCM vẫn đang đồng bộ mã. Bạn có thể bấm Cập nhật sau ít phút.','Your code is still syncing. Tap Refresh in a few minutes.'),'note'));
  if(state==='unknown')card.append(node('p',t('Chưa kiểm tra được mã đã dùng hay chưa.','We could not verify if this code has been used.'),'note'));
  if(state==='active'||state==='unknown'){
   if(typeof code!=='string'||!/^SCM27[A-F0-9]{18}$/.test(code))throw Error('invalid');
   const strip=node('div','','row code'),key=node('code',code);
   const hint=node('p',t('Dán mã vào ô Mã giảm giá ở bước thanh toán.','Paste the code into the discount code field at checkout.'),'note');
   const copy=button(t('Sao chép mã','Copy code'),async()=>{
    try{
     await navigator.clipboard.writeText(code);
     copy.textContent=t('Đã sao chép','Copied')
    }catch{
     if(!strip.isConnected)return;
     const field=node('input');
     field.readOnly=true;field.value=code;field.autocomplete='off';field.spellcheck=false;
     field.setAttribute('aria-label',t('Mã giảm giá, chọn để sao chép','Discount code, select to copy'));
     field.onclick=()=>field.select();
     const prompt=node('p',t('Nhấn giữ mã rồi chọn Sao chép, hoặc dùng Ctrl+C hay ⌘+C.','Press and hold the code to copy it manually or use Ctrl+C or ⌘+C.'),'manual');
     prompt.setAttribute('role','status');strip.replaceChildren(field);card.append(prompt);
     field.focus();field.select()
    }
   });
   copy.prepend(icon('M8 8h12v13H8zM4 15V3h11v2',18));
   strip.append(key,copy);card.append(strip,hint)
  }
  return card
 }
 async function load(){
  clear();if(!dlg.open||document.hidden)return;
  const req=active=new AbortController(),flags={signal:req.signal,cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'};
  const timeout=setTimeout(()=>req.abort(),18000);
  list.append(node('p',t('Đang tải mã giảm giá…','Loading discount codes…')));reload.disabled=true;
  try{
   const proof=await auth(flags);
   if(req!==active)return;
   const {items,now}=await post('notices',{op:'coupons',proof},flags);
   if(req!==active||document.hidden||!dlg.open)return;
   if(req.signal.aborted||!Number.isSafeInteger(now)||!Array.isArray(items))throw Error('service');
   list.replaceChildren(...items.map(i=>card(i,now)));
   if(!items.length)list.append(node('p',t('Bạn chưa có mã giảm giá. Mã từ pack lì xì sẽ tự lưu tại đây.','No discount codes yet. Codes from gift packs will appear here automatically.')));
   const next=Math.min(...items.filter(i=>i.expires>now&&i.state!=='used'&&i.state!=='expired').map(i=>i.expires));
   const wait=pendingDelays[checks];
   if(wait&&next-now>wait&&items.some(i=>i.state==='pending'&&i.expires>now)){
    timer=setTimeout(()=>{checks++;return load()},wait*1000)
   }else if(Number.isFinite(next))timer=setTimeout(load,Math.min(2147483647,(next-now)*1000+100))
  }catch(e){
   if(req!==active)return;
   list.replaceChildren(node('p',e.message==='session'?t('Phiên đăng nhập đã thay đổi. Hãy tải lại trang.','Your session changed. Reload this page.'):
    e.message==='slow'?t('Vui lòng thử lại sau một phút.','Try again in a minute.'):t('Chưa tải được mã giảm giá. Hãy thử lại.','Could not load discount codes. Please try again.')))
  }finally{clearTimeout(timeout);if(active===req){active=null;reload.disabled=false}}
 }
 function open(){if(!dlg.open){checks=0;dlg.showModal();load()}}
 link.onclick=e=>{
  if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
  e.preventDefault();open()
 };
 dlg.onclose=()=>{if(!dlg.open)dismiss()};
 dlg.onclick=e=>{
  if(e.target!==dlg)return;
  const box=dlg.getBoundingClientRect();
  if(e.clientX<box.left||e.clientX>box.right||e.clientY<box.top||e.clientY>box.bottom)dismiss()
 };
 addEventListener('pagehide',()=>{clear();if(dlg.open)dlg.close()});
 addEventListener('hashchange',()=>{if(location.hash===anchor)open();else if(dlg.open)dismiss()});
 document.addEventListener('visibilitychange',()=>{if(document.hidden)clear();else if(dlg.open)load()});
 if(location.hash===anchor)queueMicrotask(open)
}
