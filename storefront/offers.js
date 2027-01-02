// Buy Now offers. The server rechecks identity, inventory, listing and revision on every decision.
(()=>{
'use strict';
const host=document.getElementById('scm-offers');
if(!host||host.shadowRoot||window.self!==window.top)return;
const {product,member,customer,title,image}=host.dataset;
const account=host.dataset.account==='1',logged=member==='1',en=new URLSearchParams(location.search).get('lang')==='en';
const t=(vi,eng)=>en?eng:vi;
const idText=s=>/^[1-9]\d{0,18}$/.test(s||'');
const signIn=t('Đăng nhập để trả giá','Sign in to make an offer'),mine=t('Trả giá của tôi','My offers'),incoming=t('Quản lý trả giá','Incoming offers');
const settingsTitle=t('Cài đặt trả giá','Offer settings');
const variantData=host.querySelector('template')?.content;
const variants=new Map(Array.from(variantData?.querySelectorAll('[data-variant]')||[],el=>{
 const v=el.dataset;
 return [v.variant,{id:v.variant,option:v.name,listed:Number(v.price),ok:idText(v.variant)&&v.available==='1'&&Number(v.stock)>0&&Number.isSafeInteger(Number(v.price))&&Number(v.price)>1}]
}));
if(!account&&(!idText(product)||product==='100742234'||
 /đấu giá|thanh toán phiên|phí (?:giao hàng|ship) keep stack|nạp ví|đặt cọc|scm[-_](?:win|auction|hold|deposit|topup|pay|offer|stack)[-_]/i.test(title+' '+location.pathname)||
 ![...variants.values()].some(v=>v.ok)))return;
const vnd=n=>n.toLocaleString('vi-VN')+'₫';
const vnDate=n=>new Date(n*1000).toLocaleString(en?'en-GB':'vi-VN',{timeZone:'Asia/Ho_Chi_Minh',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
const uri='https://scm-ai-manager.onrender.com/scm/';
const fail=message=>{throw Error(message)};
const limitNote=t('Mỗi tài khoản chỉ được trả giá một lần cho mỗi thẻ.','Each account can make one offer per card.');
const error={
 session:t('Tài khoản đã thay đổi. Hãy tải lại trang và đăng nhập lại.','Your session changed. Reload and sign in again.'),
 forbidden:t('Tài khoản này không có quyền thực hiện thao tác này.','You cannot perform this action.'),
 slow:t('Bạn thao tác quá nhanh. Vui lòng đợi một phút.','Please wait a minute and try again.'),
 invalid:t('Hãy kiểm tra lại mức giá.','Check the offer amount.'),
 duplicate:t('Bạn đã trả giá cho thẻ này. ','You have already made an offer on this card. ')+limitNote,
 owner:t('Shop không thể tự trả giá sản phẩm của mình.','You cannot make an offer on your own item.'),
 unavailable:t('Sản phẩm này hiện chưa nhận trả giá.','This item is not open to offers.'),
 disabled:t('Sản phẩm này đã ngừng nhận đề nghị mới. Bạn vẫn có thể mua ngay theo giá niêm yết.','This item is no longer open to new offers. You can still buy it at the listed price.'),
 stock:t('Phân loại này vừa hết hàng.','This option is out of stock.'),
 changed:t('Giá hoặc trạng thái vừa thay đổi. Hãy cập nhật để kiểm tra.','The price or status changed. Refresh to check.'),
 expired:t('Thời gian phản hồi đã hết. Hãy cập nhật.','This offer has expired. Refresh to check.'),
 service:t('Chưa xác nhận được kết quả. Kiểm tra danh sách trước khi thử lại.','Could not confirm the result. Check the list before trying again.'),
 review:t('SCM đang kiểm tra. Nếu đã chuyển khoản, bạn đừng chuyển lại.','SCM is checking this. Please do not pay again.')
};
const labels={ordered:t('Chờ thanh toán','Awaiting payment'),cancelled:t('Đã hủy','Cancelled'),
 pending:t('Chờ SCM phản hồi','Waiting for SCM'),counter:t('SCM đề xuất giá khác','Countered by SCM'),
 accepted:t('Đã chốt giá','Accepted'),declined:t('Đã từ chối','Declined'),withdrawn:t('Đã rút','Withdrawn'),
 expired:t('Đã hết hạn','Expired'),paid:t('Đã thanh toán','Paid'),review:t('Đang kiểm tra','Under review')
};
const actions={accept:t('Chấp nhận','Accept'),decline:t('Từ chối','Decline'),
 counter:t('Đề xuất giá khác','Counteroffer'),create:t('Trả giá','Make an offer'),pay:t('Thanh toán','Checkout')};
function node(tag,txt,css){
 const n=document.createElement(tag);
 if(txt!=null)n.textContent=txt;
 if(css)n.className=css;
 return n
}
function btn(label,on,css=''){
 const b=node('button',label,css);b.type='button';b.onclick=on;return b
}
function icon(tag){
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),path=document.createElementNS(svg.namespaceURI,'path');
 const d={tag:'M3 4h9l9 9-8 8-10-10Z M8.8 8a.8.8 0 1 1-1.6 0 .8.8 0 1 1 1.6 0',next:'m9 6 6 6-6 6',close:'M5 5l14 14M19 5 5 19',refresh:'M20 12a8 8 0 1 1-2.3-5.6L20 9m0-6v6h-6',settings:'M3 7h3m6 0h9M3 17h9m6 0h3M12 7a3 3 0 1 0-6 0 3 3 0 0 0 6 0m6 10a3 3 0 1 0-6 0 3 3 0 0 0 6 0'};
 for(const [k,v] of Object.entries({width:20,height:20,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':1.8,'stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':true}))svg.setAttribute(k,v);
 d.cards='M6 3h12a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM4 8h16M8 14l3 3 5-5';
 path.setAttribute('d',d[tag]);svg.append(path);return svg
}
function photo(src){
 try{
  const url=new URL(src,location.href);
  if(url.protocol!=='https:'||url.username||url.password||!(url.origin===location.origin||/^(?:[a-z0-9-]+\.)*(?:dktcdn\.net|bizweb\.vn|mysapo\.net|sapocdn\.net|scm-ai-manager\.onrender\.com)$/.test(url.hostname)))return;
  const img=node('img');img.alt='';img.loading='lazy';img.referrerPolicy='no-referrer';img.src=url.href;img.onerror=()=>img.remove();return img
 }catch{}
}
const root=host.attachShadow({mode:'open'});
root.append(node('style',`
 :host{display:block;color:#0c2340;clear:both;width:100%;min-width:0;text-transform:none;letter-spacing:0;font:400 14px/1.48 var(--font,Arial,sans-serif);--primary:#095ecc;--sub:#52667e;--line:#dae4ef}
 *,*::before,*::after{box-sizing:border-box} [hidden]{display:none!important} div,article,section,form{min-width:0}
 a,button,input,select{font:inherit;color:inherit} a,button{touch-action:manipulation;text-decoration:none;cursor:pointer}
 button,.action{display:inline-flex;align-items:center;justify-content:center;gap:7px;background:white;color:var(--primary);border:1px solid #bdcee1;border-radius:10px;padding:10px 15px;min-height:43px;font-weight:650;text-align:center;line-height:1.3}
 button:hover,.action:hover{background:#eff7ff;border-color:var(--primary)}button:disabled{opacity:.54;cursor:default}
 .main,.main:hover{color:white;background:var(--primary);border-color:var(--primary)}.main:hover{background:#084dba}
 .link{padding:5px;border:0;font-size:13px;min-height:36px;background:transparent}.link:hover{text-decoration:underline}
 .cta{width:100%;border:1.5px solid var(--primary);font-size:16px;min-height:48px}
 .launch{display:grid;justify-items:center;gap:2px;margin:12px 0}.inline{margin:auto}
 .price-note{display:flex;align-items:center;justify-content:center;gap:9px;width:100%;padding:10px 12px;border-radius:10px;background:#eff7ff;color:#163e68;font-weight:600}
 .price-note strong{display:block;font-weight:700}
 .price-note span{display:block;font-weight:400;text-wrap:pretty}
 .price-note a{color:var(--primary);font-weight:600;text-decoration:underline;text-underline-offset:2px}
 .price-note svg{flex:none;color:var(--primary)}
 .danger{color:#a32535}.danger.main{color:white;background:#a32535;border-color:#a32535}
 :focus-visible{outline:3px solid #07a1cb;outline-offset:2px}
 dialog{border:0;padding:0;width:min(488px,calc(100% - 24px));max-width:none;max-height:90vh;max-height:90dvh;color:inherit;background:#fff;border-radius:20px;box-shadow:0 12px 68px #04152e4a;overflow:auto;overscroll-behavior:contain;overflow-wrap:anywhere;margin:auto}
 dialog::backdrop{background:#09182d99}dialog.wide{width:min(638px,calc(100% - 24px))}
 header,footer,.row,.summary,.actions,.tabs,nav{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
 header,footer,.row,.tabs{justify-content:space-between}header{position:sticky;top:0;z-index:2;background:white;flex-wrap:nowrap;gap:4px;border-bottom:1px solid var(--line);padding:12px 16px 12px 21px}
 header .link{padding:10px;flex:none}header .link:last-child{color:#1d2d45;background:#eff4fa;border-radius:50%}
 h2,h3,p{margin:0}h2{font-size:21px;line-height:1.2;letter-spacing:-.025em}h3{font-size:15px;line-height:1.35}
 .brand{display:block;font-size:10px;font-weight:800;letter-spacing:.11em;color:#087681;margin-bottom:4px}
 section{padding:19px 21px calc(20px + env(safe-area-inset-bottom));display:grid;gap:15px}
 .summary{flex-wrap:nowrap;align-items:center;gap:13px}.summary>div{flex:1}
 .summary img{width:59px;height:67px;object-fit:contain;background:#f4f7fa;border:1px solid #e7edf4;border-radius:9px;flex:none}
 small,.note{font-size:13px;line-height:1.45;color:var(--sub)}
 small{display:block;margin-top:4px}.note{padding:11px 13px;border-radius:10px;background:#f0f6fc;color:#39516b}
 .number{font-size:23px;line-height:1.25;letter-spacing:-.03em;font-variant-numeric:tabular-nums}
 .agreed{padding:13px;border:1px solid #bce5d7;border-radius:12px;background:linear-gradient(120deg,#f0fbf7,#f8fcff)}
 .agreed .number{color:#046044}.agreed del{color:var(--sub);font-size:14px;text-decoration-thickness:1.5px}
 .agreed .prices{display:flex;gap:4px 10px;align-items:baseline;flex-wrap:wrap;margin-top:5px}
 .sheet{display:grid;gap:13px}.money{display:flex;align-items:center;gap:8px;border:1.5px solid #9eb3c9;border-radius:12px;padding:0 14px}
 .money b{font-size:14px;color:var(--sub)}.money:focus-within{border-color:var(--primary);box-shadow:0 0 0 3px #ddecff}
 input{width:100%;border:none;background:transparent;font-size:23px;font-weight:700;min-width:0;padding:11px 0;outline:none!important}
 label{display:block;font-size:14px;font-weight:650;margin-bottom:6px}
 .money:has(input[aria-invalid=true]){border-color:#b02036} .warn{color:#a52335}
 .actions{gap:8px}.actions>button,.actions>.action{flex:1;padding:10px 11px}.actions .main{flex-grow:2}
 .basket{padding:15px;display:grid;gap:13px;border-radius:14px;background:#fff;border:1px solid var(--line);box-shadow:0 2px 8px #08224506}
 .wide section{background:#f6f9fd}.grid{display:grid;gap:12px}.pill{font-size:12px;line-height:1.3;border-radius:9px;background:#edf2f7;color:#485c74;font-weight:650;padding:6px 9px}
 .pending,.counter{background:#fff3df;color:#815007}.accepted,.paid{background:#ddf8ee;color:#046044}
 .stamp{color:#506782;font-size:12px;line-height:1.45}.timer{color:#935000;font-weight:700;font-size:13px;font-variant-numeric:tabular-nums}
 nav{gap:6px}nav button{min-height:39px;font-size:13px;border-radius:24px;padding:8px 13px}
 nav button[aria-pressed=true]{background:#0f3361;color:white;border-color:#0f3361}
 footer{padding:0 20px}footer:not(:empty){position:sticky;bottom:0;padding:14px 20px;font-size:14px;background:#fff6e7;border-top:1px solid #f7deba;color:#743c0c}
 [aria-busy=true] section{opacity:.66}.empty{padding:25px 0;text-align:center;color:#52667e}
 .empty svg{display:block;color:var(--primary);margin:0 auto 10px}
 .switch{display:flex;align-items:center;gap:10px}.switch>div{flex:1}
 .switch img{height:50px;width:44px;object-fit:contain;background:#f7f9fc;border-radius:6px}
 .switch button{border:0;padding:0;min-height:44px;min-width:46px;background:none}
 .switch button:before{content:'';display:block;width:46px;height:26px;border-radius:20px;background:#718298;box-shadow:inset 0 0 0 1px #0001}
 .switch button:after{content:'';position:absolute;width:20px;height:20px;background:white;border-radius:50%;transform:translateX(-10px);box-shadow:0 1px 3px #0003}
 .switch button[aria-checked=true]:before{background:var(--primary)}
 .switch button[aria-checked=true]:after{transform:translateX(10px)}
 .switches{gap:0;padding-block:2px}.switches article{padding:12px 0}.switches article+article{border-top:1px solid var(--line)}
 .search{display:flex;gap:8px}.search input{padding:9px 11px;border:1px solid #bdcee1;border-radius:10px;background:white;font-weight:400;font-size:16px}
 .search input:focus{border-color:var(--primary);box-shadow:0 0 0 2px #ddecff}
 .search button{flex:none}
 .save{font-size:13px;color:#046044;font-weight:600}
 @media(max-width:470px){section{padding:15px 13px 20px;gap:12px}header{padding:12px 12px 12px 15px}h2{font-size:19px}.basket{padding:12px;gap:11px}.summary img{width:50px;height:60px}.actions button{font-size:13px}.number{font-size:21px}}
`));
const dialog=node('dialog'),topbar=node('header'),head=node('h2'),brand=node('span','SCM HOBBY STORE','brand'),heading=node('div'),content=node('section'),notice=node('footer'),reload=btn('',()=>load(inbox),'link'),close=btn('',()=>dialog.close(),'link');
head.id='offers-heading';dialog.setAttribute('aria-labelledby',head.id);
close.setAttribute('aria-label',t('Đóng','Close'));close.append(icon('close'));
reload.setAttribute('aria-label',t('Cập nhật','Refresh'));reload.append(icon('refresh'));
heading.append(brand,head);heading.style.marginRight='auto';topbar.append(heading,reload,close);
notice.setAttribute('role','status');dialog.append(topbar,content,notice);root.append(dialog);
let more=false,cursor=0,busy=false,controller,owner=false,partnerReviews=false,inbox=false,timer,epoch,at,items=[],filter='open',revision=0;
let refreshProduct,offerMail,markOffered;
const now=()=>Math.floor(epoch+(performance.now()-at)/1000);
const active=i=>['pending','counter','accepted'].includes(i.state);
const expired=i=>active(i)&&i.expires<=now();
const myTurn=i=>i.state===(inbox?'pending':'counter');
const canAct=i=>!expired(i)&&active(i)&&(myTurn(i)||!inbox&&i.state==='accepted');
function show(title,wide=false){
 clearInterval(timer);
 reload.onclick=()=>load(inbox);
 head.textContent=title;notice.replaceChildren();content.replaceChildren();reload.hidden=!wide;dialog.classList.toggle('wide',wide);
 if(!dialog.open)dialog.showModal();
 dialog.scrollTop=0
}
function clear(){
 revision++;controller?.abort();clearInterval(timer);items=[];offerMail=null;owner=partnerReviews=inbox=more=false;cursor=0;busy=false;content.replaceChildren();notice.replaceChildren();
 content.inert=reload.disabled=close.disabled=false;dialog.removeAttribute('aria-busy')
}
dialog.onclose=clear;
dialog.oncancel=e=>{if(busy)e.preventDefault()};
window.addEventListener('pagehide',()=>{if(dialog.open)dialog.close();clear()});
async function post(url,body,signal){
 const r=await fetch(uri+url,{method:'POST',credentials:'omit',redirect:'error',referrerPolicy:'no-referrer',cache:'no-store',headers:{'content-type':'application/json'},body:JSON.stringify(body),signal});
 const result=await r.json();
 if(!r.ok||result.error)fail(result.error||'service');
 return result
}
async function proofForAccount(signal){
 if(!idText(customer)||!logged)fail('session');
 const {challenge,pages}=await post('auction/v1',{op:'challenge'},signal);
 if(!/^[0-9a-f]{48}$/.test(challenge)||!Array.isArray(pages)||pages.length!==2||pages[0]===pages[1]||
   !pages.every(n=>Number.isInteger(n)&&n>=100000000&&n<900000000))fail('session');
 const responses=await Promise.all(pages.map(async n=>{
  const r=await fetch('/dau-gia?page='+n,{cache:'no-store',credentials:'same-origin',redirect:'error',referrerPolicy:'no-referrer',signal});
  if(!r.ok)fail('session');
  const signed=(await r.text()).match(/<template id="sl-proof">([0-9]+\.[0-9]+\.[a-f0-9]{64})<\/template>/i)?.[1];
  if(!signed||signed.split('.')[0]!==customer||signed.split('.')[1]!==String(n))fail('session');
  return signed
 }));
 return {challenge,responses}
}
async function run(op,data,done){
 if(busy)return;
 busy=content.inert=reload.disabled=close.disabled=true;
 dialog.setAttribute('aria-busy','true');notice.textContent=t('Đang kiểm tra…','Checking…');
 const token=++revision;
 controller=new AbortController();
 const {signal}=controller,timeout=setTimeout(()=>controller.abort(),40000);
 try{
  const proof=await proofForAccount(signal);
  const result=await post('offers',{op,...data,proof},signal);
  if(token!==revision||!dialog.open)return;
  if(!Number.isSafeInteger(result.now))fail('service');
  epoch=result.now;at=performance.now();notice.textContent='';
  await done(result,signal);
  return true
 }catch(e){
  if(token!==revision||!dialog.open)return;
  if((op==='create'&&['disabled','duplicate'].includes(e.message))||(op==='eligibility'&&e.message==='disabled')){
   if(e.message==='duplicate')markOffered?.([data.variant]);
   else refreshProduct?.(false);
   show(actions.create);
   blocked(error[e.message]);
   return
  }
  if(inbox&&(e.message==='forbidden'||(e.message==='changed'&&['accept','decline','counter'].includes(op)))){
   // A second reviewer may have responded, or the owner may have revoked
   // this warehouse's access. Drop every stale control before a fresh read.
   items=[];more=false;cursor=0;
   show(incoming);
   if(e.message==='forbidden'){
    owner=partnerReviews=false;
    content.append(node('p',error.forbidden,'note'),buttons(btn(mine,()=>load(false),'main')))
   }else{
    content.append(node('p',t('Đề nghị vừa thay đổi. Hãy cập nhật để xem phản hồi mới nhất.',
     'This offer has changed. Refresh to see the latest response.'),'note'),
     buttons(btn(t('Cập nhật','Refresh'),()=>load(true),'main')))
   }
   return
  }
  // Never leave stale payment controls or a previously revealed code on screen.
  if(op==='pay'||op==='accept'&&!inbox)show(mine);
  notice.replaceChildren(node('span',op==='pay'&&e.message==='pending'?t('SCM đang xác minh mã. Hãy mở lại Trả giá của tôi sau ít phút.','SCM is verifying your code. Check My offers again in a few minutes.'):Object.hasOwn(error,e.message)?error[e.message]:error.service));
  if(op==='create'&&['forbidden','owner'].includes(e.message))notice.textContent=error.owner;
  if(!['forbidden','session','owner'].includes(e.message)){
   const refresh=['settings','configure'].includes(op)?btn(t('Cập nhật','Refresh'),()=>reload.onclick(),'link'):btn(inbox?incoming:mine,()=>load(inbox),'link');notice.append(refresh)
  }
 }finally{
  clearTimeout(timeout);
  if(token===revision){
   busy=content.inert=reload.disabled=close.disabled=false;
   dialog.removeAttribute('aria-busy')
  }
 }
}
function blocked(message){
 content.append(node('p',message,'note'),buttons(btn(mine,()=>load(false,false,'all')),btn(t('Đóng','Close'),()=>dialog.close(),'main')))
}
const stockNote=t('Trả giá cho 1 sản phẩm. Hàng chưa được giữ chỗ. SCM kiểm tra lại tồn kho khi bạn thanh toán.','Offer for one item. Stock is not reserved and is checked again at checkout.');
Object.assign(error,{price:t('Mức giá không còn hợp lệ. Hãy tải lại trang để xem giá mới.','This price is no longer valid. Reload to see the latest price.'),offline:t('Tạm ngừng nhận trả giá. Vui lòng thử lại sau.','Offers are temporarily unavailable.'),pending:error.duplicate,owner_bid:error.owner});
function summary(i,amount=true){
 const el=node('div',null,'summary'),details=node('div'),img=i.image&&photo(i.image);
 if(img)el.append(img);
 const name=node('h3',i.title);
 details.append(name);
 const option=i.option&&!/^(default title|default|mặc định)$/i.test(i.option)?i.option+' · ':'';
 if(amount&&!inbox&&!owner&&i.state==='accepted'&&!expired(i)){
  el.classList.add('agreed');
  const prices=node('div',null,'prices');
  const original=node('del',vnd(i.listed));
  original.setAttribute('aria-label',t('Giá niêm yết ','Listed at ')+vnd(i.listed));
  prices.append(original,node('b',vnd(i.price),'number'));
  details.prepend(node('b',t('Giá đã chốt','Agreed price'),'brand'));
  details.append(node('small',option+t('Số lượng 1','Qty 1')),prices,node('small',t('Tiết kiệm ','Save ')+vnd(i.listed-i.price),'save'))
 }else{
  details.append(node('small',option+t('Giá niêm yết ','Listed at ')+vnd(i.listed)));
  if(amount)details.append(node('b',vnd(i.price),'number'))
 }
 el.append(details);
 return el
}
function buttons(...children){
 const row=node('div',null,'actions');row.append(...children);return row
}
function count(i,region,onExpire){
 if(!active(i))return;
 const line=node('div',null,'row'),time=node('time',null,'timer');
 time.dateTime=new Date(i.expires*1000).toISOString();time.setAttribute('aria-live','off');
 const prefix=i.state==='accepted'?t('Thanh toán trước ','Pay by '):t('Phản hồi trước ','Reply by ');
 const label=node('span',prefix+vnDate(i.expires)+t(' (giờ VN)',' (VN time)'),'stamp');
 line.append(label,time);region.append(line);
 const update=()=>{
  const diff=Math.max(0,i.expires-now());
  time.textContent=diff?t('Còn ','Left ')+[Math.floor(diff/3600),Math.floor(diff/60)%60,diff%60].map(n=>String(n).padStart(2,'0')).join(':'):labels.expired;
  if(!diff){onExpire();return false}
  return true
 };
 update();return update
}
function form(i,op,back){
 const create=op==='create';
 if(!create&&expired(i))return load(inbox);
 show(actions[op]);
 const min=create?1:i.price+1;
 const max=i.listed-1;
 const box=node('form',null,'sheet'),field=node('div'),label=node('label',create?t('Giá bạn đề nghị','Your offer'):t('Mức giá mới','Your counteroffer'));
 const money=node('div',null,'money'),amount=node('input'),hint=node('small'),go=node('button',create?t('Gửi trả giá','Send offer'):t('Gửi đề nghị','Send counteroffer'),'main');
 label.htmlFor=amount.id='scm-offer-price';amount.inputMode='numeric';amount.type='text';amount.autocomplete='off';amount.maxLength=16;amount.placeholder=t('Nhập số tiền','Enter amount');
 hint.id='scm-offer-range';amount.setAttribute('aria-describedby',hint.id);
 const range=vnd(min)+' – '+vnd(max);
 let price;
 function validate(){
  const raw=amount.value.trim();
  const valid=/^(?:\d+|\d{1,3}(?:[., ]\d{3})+)$/.test(raw);
  price=valid?Number(raw.replace(/[., ]/g,'')):0;
  const ok=price>=min&&price<=max&&Number.isSafeInteger(price);
  if(ok&&amount.selectionStart===amount.value.length)amount.value=price.toLocaleString('vi-VN');
  const invalid=!!raw&&!ok;
  amount.setAttribute('aria-invalid',String(invalid));hint.classList.toggle('warn',invalid);
  hint.textContent=invalid?t('Vui lòng nhập số tiền trong khoảng ','Enter a whole amount within ')+range:range;
  go.disabled=!ok||!create&&expired(i);
  return !go.disabled
 }
 amount.addEventListener('input',e=>{
  // Reformat single key edits of a previously grouped number. Pasted strings
  // still have to pass the whole-amount parser, including their separators.
  if(price>=1000&&(e.inputType==='deleteContentBackward'||e.inputType==='insertText'&&/^\d$/.test(e.data))&&
     /^[\d.]+$/.test(amount.value)&&amount.selectionStart===amount.value.length)amount.value=amount.value.replace(/\./g,'');
  validate()
 });
 validate();money.append(amount,node('b','VND'));field.append(label,money,hint);
 go.type='submit';
 const cancel=btn(t('Quay lại','Back'),back);
 box.append(summary(i,!create),field);
 const terms=t('Bạn không thể rút lại đề nghị sau khi gửi. Mỗi đề nghị có hiệu lực 24 giờ. Giá đã chốt có hiệu lực 12 giờ. Khi đặt đơn, thanh toán QR trong 15 phút và trước khi giá hết hạn.','You cannot withdraw an offer once sent. Each offer lasts 24 hours. The agreed price lasts 12 hours. Pay by QR within 15 minutes of ordering and before the price expires.');
 box.append(node('p',inbox?t('Khách có 24 giờ để phản hồi.','The buyer has 24 hours to respond.'):limitNote+' '+terms,'note'));
 if(!inbox)box.append(node('small',stockNote));
 if(!create){
  const update=count(i,box,()=>{go.disabled=true});
  timer=setInterval(update,1000)
 }
 box.append(buttons(cancel,go));content.append(box);
 box.onsubmit=e=>{
  e.preventDefault();
  if(!validate()||busy)return;
  const args=create?{product,variant:i.id,price,lang:en?'en':'vi'}:{id:i.id,rev:i.rev,price};
  run(op,args,applied)
 };
 amount.focus({preventScroll:true})
}
function checkAgreed(i,row,accept=false){
 if(!row||inbox||owner||row.state!=='accepted'||row.id!==i.id||row.variant!==i.variant||row.product!==i.product||
    !idText(row.product)||!idText(row.variant)||row.listed!==i.listed||row.price!==i.price||
    !Number.isSafeInteger(row.listed)||!Number.isSafeInteger(row.price)||row.price<1||row.listed<=row.price||
    !Number.isSafeInteger(row.rev)||!(row.rev===i.rev+1||!accept&&row.rev===i.rev)||
    !Number.isSafeInteger(row.expires)||!accept&&row.expires!==i.expires)fail('changed');
 if(expired(row))fail('expired')
}
async function decide(i,op){
 if(busy||expired(i))return;
 const buyerAccept=op==='accept'&&!inbox&&!owner&&i.state==='counter';
 let agreed;
 const ok=await run(op,{id:i.id,rev:i.rev},data=>{
  if(buyerAccept){
   checkAgreed(i,data.offer,true);
   if(!data.offer.manual)agreed=data.offer
  }
  applied(data)
 });
 if(ok&&agreed&&dialog.open)pay(agreed)
}
function confirm(i,op){
 if(expired(i))return load(inbox);
 show(actions[op]);
 content.append(summary(i));
 const note=op==='accept'?(inbox?t('Khách có 12 giờ để thanh toán sau khi bạn chốt giá.','The buyer will have 12 hours to pay.'):t('Thẻ sẽ xuất hiện trong Giỏ hàng theo giá đã chốt. Bạn có 12 giờ để thanh toán.','Your card will appear in the cart at the agreed price. You have 12 hours to pay.')):t('Đề nghị này sẽ kết thúc ngay khi bạn xác nhận.','Declining ends this negotiation.');
 content.append(node('p',note,'note'));if(op==='accept')content.append(node('small',stockNote));
 const ok=btn(t('Xác nhận','Confirm'),()=>decide(i,op),op==='accept'?'main':'main danger');
 const update=count(i,content,()=>{ok.disabled=true});timer=setInterval(update,1000);
 content.append(buttons(btn(t('Quay lại','Back'),()=>list()),ok))
}
function card(i,ticks){
 const el=node('article',null,'basket'),meta=node('div',null,'row');
 const pill=node('span',inbox&&i.state==='pending'?t('Cần phản hồi','Needs reply'):inbox&&i.state==='counter'?t('Chờ khách','Waiting for buyer'):labels[i.state]||labels.review,'pill '+i.state);
 const who=owner&&inbox&&i.customer?t('Khách #','Buyer #')+i.customer+' · ':'';
 meta.append(pill,node('span',who+vnDate(i.updated),'stamp'));el.append(meta,summary(i));
 if(!inbox&&i.state==='ordered')el.append(node('p',t('Đã tạo đơn. Hãy thanh toán theo QR của đơn hàng. Nếu đã chuyển khoản, đừng chuyển lại.','Order created. Use the QR on your order. Do not pay twice.'),'note'));
 if(!inbox&&i.state==='review')el.append(node('p',error.review,'note'));
 if(owner&&inbox&&i.state==='review')el.append(node('p',i.order?
  t('Đã có đơn Sapo. Kiểm tra đơn và thanh toán trước khi xử lý tiếp.','A Sapo order exists. Check the order and payment before proceeding.'):
  t('Chưa có đơn liên kết. Kiểm tra mã giảm giá của offer trước khi cho khách thanh toán.','No linked order. Check the offer code before inviting payment.'),'note'));
 if(i.state==='accepted'&&!inbox&&!owner&&!expired(i)){
  el.append(node('small',i.manual?t('SCM đang xác minh giá. Vui lòng chờ trước khi đặt hàng.','SCM is verifying the price. Please wait before ordering.'):
   t('Thẻ đã có trong Giỏ hàng. Giá chốt sẽ được áp dụng tự động khi bạn thanh toán.','Your card is in your cart. The agreed price is applied automatically at checkout.')))
 }
 const controls=buttons();
 if(myTurn(i)){
  controls.append(btn(actions.accept,()=>confirm(i,'accept'),'main'));
  if(inbox&&i.price+1<i.listed)controls.append(btn(actions.counter,()=>form(i,'counter',()=>list())));
  controls.append(btn(actions.decline,()=>confirm(i,'decline'),'danger'))
 }else if(i.state==='accepted'&&owner&&inbox&&i.manual&&validCode(i.suggested))controls.append(btn(t('Nhập mã ưu đãi Sapo','Enter Sapo coupon'),()=>attach(i),'main'));
 else if(i.state==='accepted'&&!inbox&&!owner)controls.append(btn(actions.pay,()=>pay(i),'main'));
 const update=count(i,el,()=>{pill.textContent=labels.expired;pill.className='pill';controls.remove()});
 if(update)ticks.push(update);
 if(controls.children.length&&!expired(i))el.append(controls);
 return el
}
function settings(q='',page=1,previous=[],saved='',scroll=0){
 if(busy||!owner)return;
 show(settingsTitle,true);
 reload.onclick=()=>settings(q,page,previous);
 const back=btn('← '+(inbox?incoming:mine),()=>load(inbox),'link');
 const toolbar=node('div',null,'row');toolbar.append(back);content.append(toolbar);
 run('settings',{q,page},data=>{
  if(data.owner!==true||!Number.isSafeInteger(data.rev)||typeof data.enabled!=='boolean'||
     !Array.isArray(data.products)||data.page!==page)fail('service');
  const master=t('Nhận trả giá toàn shop','Accept offers storewide');
  const note=t('Khi tắt, shop ngừng nhận đề nghị mới ở tất cả các kho. Các đề nghị cũ và giá đã chốt vẫn giữ nguyên.',
   'Pausing affects new offers across all warehouses. Existing offers and accepted prices stay valid.');
  const save=async (pid,enabled)=>{
   const position=dialog.scrollTop;
   const ok=await run('configure',{product:pid,enabled,rev:data.rev},result=>{
    if(result.enabled!==enabled||!Number.isSafeInteger(result.rev))fail('changed')
   });
   if(!account&&(pid==='all'||pid===product))refreshProduct?.();
   if(ok&&dialog.open)settings(q,page,previous,pid,position)
  };
  function change(pid,enabled){
   if(pid!=='all')return save(pid,enabled);
   const action=enabled?t('Bật lại cho toàn shop','Resume storewide'):t('Tạm dừng toàn shop','Pause storewide');
   const explanation=enabled?t('Chỉ những sản phẩm và kho đã bật trả giá mới nhận lại đề nghị.',
    'Offers will resume only for products and warehouses that allow them.'):note;
   show(action);
   reload.onclick=()=>settings(q,page,previous);
   const yes=btn(action,()=>save(pid,enabled),enabled?'main':'main danger');
   content.append(node('p',explanation),buttons(btn(t('Quay lại','Back'),()=>settings(q,page,previous)),yes))
  }
  function control(pid,name,on,caption,src){
   const row=node('article',null,'switch'),text=node('div'),img=src&&photo(src);
   if(img)row.append(img);
   text.append(node('h3',name),node('small',caption));
   if(saved===pid){
    const status=node('small',t('Đã lưu','Saved'),'save');status.setAttribute('role','status');text.append(status)
   }
   const toggle=btn('',()=>change(pid,!on));
   toggle.setAttribute('role','switch');toggle.setAttribute('aria-checked',String(on));
   toggle.setAttribute('aria-label',name);
   row.append(text,toggle);return row
  }
  const top=node('div',null,'basket');
  top.append(control('all',master,data.enabled,data.enabled?t('Đang bật','On'):t('Đang tạm dừng','Paused')),
   node('p',data.enabled?note:t('Toàn shop đang tạm dừng. Bạn vẫn có thể chọn sản phẩm cho phép trả giá khi bật lại.',
    'Offers are paused storewide. Product preferences will take effect when you resume.'),
    data.enabled?'stamp':'note'));
  const search=node('form',null,'search'),input=node('input'),submit=node('button',t('Tìm','Search'),'main');
  input.type='search';input.value=q;input.maxLength=80;input.autocomplete='off';
  input.placeholder=t('Tên hoặc mã sản phẩm','Product name or ID');input.setAttribute('aria-label',input.placeholder);
  submit.type='submit';search.append(input,submit);
  search.onsubmit=e=>{e.preventDefault();settings(input.value.trim())};
  const title=node('div',null,'row');
  title.append(node('h3',t('Cho phép trả giá theo sản phẩm','Allow offers by product')));
  if(q)title.append(btn(t('Xem tất cả','Show all'),()=>settings(),'link'));
  const products=node('div',null,'basket switches');
  for(const item of data.products){
   if(!idText(item.product)||typeof item.enabled!=='boolean'||typeof item.title!=='string')fail('service');
   const caption='#'+item.product+(Number.isInteger(item.stock)?t(' · Tồn kho ',' · In stock ')+item.stock:'');
   const row=control(String(item.product),item.title,item.enabled,caption,item.image);
   if(item.intakeLocked===true){
    row.querySelector('[role="switch"]').disabled=true;
    row.querySelector('div').append(node('small',t('SCM không nhận trả giá mới cho sản phẩm này.',
     'SCM is not accepting new offers for this product.'),'warn'))
   }
   if(item.sellerPaused===true)row.querySelector('div').append(node('small',t('Đối tác đang tắt trả giá cho cả kho.',
    'The partner has paused offers for this warehouse.'),'warn'));
   products.append(row)
  }
  if(!products.children.length)products.append(node('p',t('Không có sản phẩm phù hợp trên trang này.','No matching products on this page.'),'empty'));
  content.append(top,title,search,products);
  const pages=node('div',null,'row');
  if(previous.length)pages.append(btn(t('Trang trước','Previous'),()=>settings(q,previous.at(-1),previous.slice(0,-1))));
  if(data.more){
   const next=Number.isSafeInteger(data.nextPage)&&data.nextPage>page?data.nextPage:page+1;
   pages.append(btn(t('Trang sau','Next'),()=>settings(q,next,[...previous,page])))
  }
  if(pages.children.length)content.append(pages);
  dialog.scrollTop=scroll
 })
}
const validMail=p=>typeof p?.enabled==='boolean'&&typeof p.available==='boolean';
function mailControl(){
 const name=t('Email thông báo trả giá','Offer emails');
 const row=node('div',null,'switch'),label=node('div'),status=node('small');
 const toggle=btn('',async()=>{
  const enabled=!offerMail.enabled;
  await run('offerMail',{enabled,lang:en?'en':'vi'},result=>{
   if(!validMail(result.offerMail)||result.offerMail.enabled!==enabled)fail('service');
   offerMail=result.offerMail;
   paint(true)
  });
  if(toggle.isConnected)toggle.focus({preventScroll:true})
 });
 function paint(saved=false){
  toggle.setAttribute('aria-checked',String(offerMail.enabled));
  toggle.disabled=!offerMail.available&&!offerMail.enabled;
  status.textContent=!offerMail.available&&!saved?t('SCM đang tạm dừng gửi email.','Email delivery is paused.'):
   saved?(offerMail.enabled?t('Đã bật email trả giá.','Offer emails turned on.'):t('Đã tắt email trả giá.','Offer emails turned off.')):
   t('Nhận tin về đề nghị và phản hồi của hai bên.','Get updates on offers and replies.');
 }
 status.id='scm-offer-mail-status';status.setAttribute('role','status');
 toggle.setAttribute('role','switch');toggle.setAttribute('aria-label',name);toggle.setAttribute('aria-describedby',status.id);
 paint();label.append(node('h3',name),status);row.append(label,toggle);return row
}
function list(message=''){
 show(inbox?incoming:mine,true);
 if(message)content.append(node('p',message,'note'));
 if(owner||partnerReviews){
  const tabs=node('nav');tabs.setAttribute('aria-label',t('Xem trả giá','Offer inbox'));
  for(const [asShop,label] of [[false,mine],[true,incoming]]){
   const b=btn(label,()=>{if(asShop!==inbox)load(asShop)});
   b.setAttribute('aria-pressed',String(inbox===asShop));tabs.append(b)
  }
  if(owner){
   const prefs=btn(settingsTitle,()=>settings(account?'':product));
   prefs.prepend(icon('settings'));tabs.append(prefs)
  }
  content.append(tabs);
  if(inbox&&partnerReviews)content.append(node('p',
   t('Bạn và SCM đều có thể duyệt trả giá cho hàng của kho này. Hệ thống chỉ ghi nhận phản hồi đầu tiên.',
    'You and SCM can both respond to offers on your items. Only the first response counts.'),'note'))
 }
 if(validMail(offerMail))content.append(mailControl());
 const open=items.filter(i=>active(i)&&!expired(i)||['review','ordered'].includes(i.state));
 const tabs=node('div',null,'tabs'),nav=node('nav'),grid=node('div',null,'grid');
 nav.setAttribute('aria-label',t('Lọc trả giá','Filter offers'));
 for(const [key,label] of [['open',t('Đang xử lý','Active')+' ('+open.length+(more?'+':'')+')'],['all',t('Tất cả','All')+' ('+items.length+(more?'+':'')+')']]){
  const b=btn(label,()=>{filter=key;list()});
  b.setAttribute('aria-pressed',String(filter===key));nav.append(b)
 }
 tabs.append(nav);content.append(tabs,grid);
 const shown=(filter==='open'?open:items).slice().sort((a,b)=>Number(canAct(b))-Number(canAct(a))||b.updated-a.updated);
 if(!shown.length){
  const empty=node('div',t('Chưa có đề nghị nào ở mục này.','No offers here yet.'),'empty');
  empty.prepend(icon('tag'));grid.append(empty)
 }
 const ticks=[];
 for(const i of shown)grid.append(card(i,ticks));
 if(more)content.append(btn(t('Xem thêm','Show more'),()=>load(inbox,true)));
 if(ticks.length)timer=setInterval(()=>{for(const tick of ticks)tick()},1000)
}
function applied({offer}){
 if(!offer)fail('service');
 if(!inbox&&offer.product===product)markOffered?.([offer.variant]);
 items=[offer,...items.filter(i=>i.id!==offer.id)];
 filter=active(offer)?'open':'all';
 const message=offer.state==='pending'||offer.state==='counter'?t('Đã gửi đề nghị. Theo dõi phản hồi tại đây.','Offer sent. Check back here for a response.'):labels[offer.state];
 if(!account){
  show(message);
  const ticks=[];content.append(card(offer,ticks));
  if(ticks.length)timer=setInterval(()=>ticks.forEach(tick=>tick()),1000);
  const a=node('a',mine,'action');a.href='/account'+(en?'?lang=en':'')+'#scm-offers';content.append(a)
 }else list(message)
}
async function load(asShop=false,append=false,view='open'){
 if(busy)return;
 const prevScroll=dialog.scrollTop;
 if(!append){
  inbox=asShop;filter=view==='all'?'all':'open';more=false;cursor=0;
  show(inbox?incoming:mine,true)
 }
 const ok=await run(inbox?'inbox':'mine',append?{offset:cursor}:{},data=>{
  if(!Array.isArray(data.items))fail('service');
  if(!inbox)markOffered?.(data.items.filter(i=>i.product===product).map(i=>i.variant));
  owner=data.owner===true;
  partnerReviews=!owner&&data.partnerReviews===true;
  if(inbox&&!owner&&!partnerReviews)fail('forbidden');
  offerMail=data.offerMail;
  items=append?[...new Map([...items,...data.items].map(i=>[i.id,i])).values()]:data.items;
  cursor+=data.items.length;more=!!data.more&&data.items.length>0;
  if(!items.some(i=>active(i)&&!expired(i)||['review','ordered'].includes(i.state)))filter='all';
  list();if(append)dialog.scrollTop=prevScroll
 });
 if(ok&&owner&&view==='settings'&&dialog.open)settings()
}
const validCode=code=>typeof code==='string'&&/^SCMO[A-Z0-9]{12,28}$/.test(code);
function codeRow(value){
 const coupon=node('div',null,'row'),code=node('b',value),copy=btn(t('Sao chép mã','Copy code'),async()=>{
  try{await navigator.clipboard.writeText(value);copy.textContent=t('Đã sao chép','Copied')}
  catch{copy.textContent=t('Nhấn giữ mã để sao chép','Press and hold the code to copy')}
 });
 code.style.userSelect='all';code.style.webkitUserSelect='all';coupon.append(code,copy);
 return {coupon,copy,code}
}
function attach(i){
 show(t('Nhập mã ưu đãi Sapo','Enter Sapo coupon'));
 const box=node('form',null,'sheet'),label=node('label',t('Mã dùng một lần','Single-use code')),field=node('div',null,'money'),input=node('input');
 label.htmlFor=input.id='scm-attach';input.autocomplete='off';input.spellcheck=false;input.maxLength=64;input.required=true;
 field.append(input);
 const send=node('button',t('Xác nhận mã','Confirm code'),'main');send.type='submit';send.disabled=true;
 const {coupon,copy,code}=codeRow(i.suggested);
 input.oninput=()=>{send.disabled=input.value.trim()!==i.suggested||expired(i)};
 box.append(summary(i),node('p',t('Tạo mã Sapo dùng 1 lần cho đúng khách và phân loại. Không cho cộng dồn.','Create a single-use Sapo code for this customer and option. Do not combine discounts.'),'note'),
   node('b',t('Giảm ','Discount ')+vnd(i.listed-i.price)),node('span',t('Mã phân loại ','Variant ID ')+i.variant),coupon,node('small',t('Sau khi tạo mã trên Sapo, nhập lại đúng mã để giao cho khách.','After creating the code in Sapo, enter it below to release it to the buyer.')),label,field,buttons(btn(t('Quay lại','Back'),()=>list()),send));
 const update=count(i,box,()=>{send.disabled=copy.disabled=true;code.textContent='—'});timer=setInterval(update,1000);
 box.onsubmit=e=>{
  e.preventDefault();
  const coupon=input.value.trim();
  if(coupon!==i.suggested||expired(i))return;
  run('attach',{id:i.id,rev:i.rev,coupon},applied)
 };
 content.append(box)
}
function pay(i){
 if(inbox||owner||i.state!=='accepted'||busy)return;
 if(expired(i))return load(false);
 if(i.manual){
  show(t('Giá đã chốt','Agreed price'));
  const a=node('a',t('Nhắn SCM','Message SCM'),'action main');
  a.href='https://m.me/scmhobbystore';a.target='_blank';a.rel='noopener noreferrer';
  content.append(summary(i),node('p',t('SCM đang xác minh giá. Bạn chưa cần đặt hàng.','SCM is verifying the price. Please wait before placing your order.'),'note'),buttons(btn(t('Quay lại','Back'),()=>load(false)),a));
  return
 }
 // The agreed item already belongs to the signed basket. The fragment only
 // selects a row, never grants permission, sets a price or passes a coupon.
 location.assign('/cart'+(en?'?lang=en':'')+'#offer-'+encodeURIComponent(i.id))
}
const uncertainOfferAdds=new Set();
const checkoutLock=work=>navigator.locks?navigator.locks.request('scm-win-checkout',{ifAvailable:true},lock=>lock?work():fail('locked')):work();
const waitForUi=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function readCart(signal){
 const response=await fetch('/cart.js',{signal,credentials:'same-origin',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'});
 if(!response.ok)fail('verify');
 const c=await response.json();
 if(!c||c.currency&&c.currency!=='VND'||!validInt(c.item_count)||!validInt(c.total_price))fail('verify');
 const lines=c.items??[];
 if(!Array.isArray(lines)||lines.some(l=>!l||!idText(l.variant_id)||!validInt(l.quantity)||!Number(l.quantity)||!validInt(lineAmount(l)))
    ||lines.reduce((n,l)=>n+Number(l.quantity),0)!==Number(c.item_count)
    ||lines.reduce((n,l)=>n+lineAmount(l),0)!==Number(c.total_price))fail('verify');
 return {...c,items:lines}
}
const validInt=n=>(typeof n==='number'||typeof n==='string'&&/^\d+(\.0+)?$/.test(n))&&Number.isSafeInteger(+n)&&+n>=0;
const lineAmount=l=>Number(l.line_price_final??l.final_line_price??l.line_price??(l.price_final??l.final_price??l.price)*l.quantity);
const cartStamp=c=>comboFingerprint([c.items,c.item_count,c.total_price,c.total_discount,c.discount_codes,c.note,c.attributes]);
const nativePrice=el=>{
 const s=(el?.textContent||'').trim().replace(/[\s\u00a0₫đ]|VND/gi,'');
 return /^(?:\d+|\d{1,3}(?:[.,]\d{3})+)$/.test(s)?Number(s.replace(/[.,]/g,'')):NaN
};
// Keep the very same checkout document after verification. Loading a second
// checkout can lose a native discount. Never submit a form on the buyer's behalf.
async function discountedCheckout({coupon,deal,expected,recheck,signal,closed,deadline,lineCount}){
 const panel=node('dialog',null,'uc-checkout'),frame=node('iframe'),bar=node('div',null,'row'),heading=node('b',t('Thanh toán','Checkout')),hint=node('span');
 const exit=btn(t('Đóng','Close'),()=>panel.close(),'link');
 const bad=t('Giá đã thay đổi. Hãy quay lại giỏ và kiểm tra trước khi đặt hàng.','The price changed. Check your cart before ordering.');
 let visible=false,clicked=false,before=false,timeout,stop;
 bar.append(heading,hint,exit);panel.append(bar,frame);
 panel.setAttribute('aria-label',heading.textContent);
 frame.title=t('Thanh toán trên Sapo','Sapo checkout');frame.referrerPolicy='no-referrer';
 const pauseOnClose=()=>{clearInterval(timeout);panel.remove();if(visible)closed()};
 panel.addEventListener('close',pauseOnClose,{once:true});
 panel.style.cssText='display:block;position:fixed;left:-12000px;top:0;width:1080px;height:810px;visibility:hidden;pointer-events:none';
 frame.src='/checkout';root.append(panel);
 try{
  const started=performance.now();
  const check=()=>{
   if(signal.aborted||!host.isConnected||!panel.isConnected||document.hidden||now()>=deadline)fail('expired');
   if(performance.now()-started>16000)fail('discount')
  };
  for(;;){
   check();
   const doc=frame.contentDocument;
   if(!doc||doc.URL==='about:blank'||doc.readyState!=='complete'){await waitForUi(90);continue}
   if(doc.location.origin!==location.origin||!/^\/checkout(?:\/|$)/.test(doc.location.pathname))fail('discount');
   const form=doc.querySelector('form#checkoutForm');
   if(!form)fail('discount');
   const trusted=()=>{
    const action=new URL(form.action,doc.location.href);
    return form.method==='post'&&action.origin===location.origin&&/^\/checkout(?:\/|$)/.test(action.pathname)&&
     form.querySelectorAll('tr.product').length===lineCount
   };
   if(!trusted())fail('changed');
   const fee=()=>nativePrice(form.querySelector('.total-line--shipping-fee .total-line__price'));
   const matches=()=>{
    if(!form.isConnected||doc!==frame.contentDocument||now()>=deadline||!trusted())return false;
    const sum=nativePrice(form.querySelector('.payment-due__price')),shipping=fee();
    const section=form.querySelector('.total-line--shipping-fee .total-line__price');
    if(!Number.isFinite(shipping)&&/\d/.test(section?.textContent||''))return false;
    if(![0,20000].includes(shipping||0)||sum!==(shipping||0)+expected)return false;
    const reductions=[...form.querySelectorAll('.total-line--discount,.reduction-code,.reduction-code__text,.order-summary__section--discount-code,.tag__text,.total-line--reduction,.total-line--applied-reduction,.total-line--discount-code,.total-line-table__tbody')];
    const applied=reductions.map(n=>n.textContent).join(' ').toUpperCase();
    const codes=applied.match(/\bSCMO[A-Z0-9]{12,28}\b/g)||[];
    if(codes.length)return codes.every(code=>code===coupon);
    // Some templates mask the coupon. Accept only the exact saving after
    // our own native Apply action and a matching before/after subtotal.
    const amounts=[...form.querySelectorAll('.total-line:not(.total-line--subtotal):not(.total-line--shipping-fee) .total-line__price,.total-line--discount .total-line__price,.total-line--reduction .total-line__price')];
    return clicked&&before&&amounts.some(amount=>/[-−]/.test(amount.textContent)&&nativePrice({textContent:amount.textContent.replace(/[-−]/g,'')})===deal.listed-deal.price)
   };
   const guard=e=>{
    if(e.type==='click'&&!e.target.closest?.('button[type=submit],input[type=submit],.btn-checkout,[name=checkout]'))return;
    if(!visible||!matches()){
     e.preventDefault();e.stopImmediatePropagation();hint.textContent=bad;hint.className='warn'
    }
   };
   if(stop!==doc){
    stop=doc;
    for(const name of ['click','submit'])doc.defaultView.addEventListener(name,guard,true)
   }
   if(matches()){
    await recheck();check();
    if(!matches())fail('discount');
    break
   }
   if(!clicked){
    const field=form.querySelector('input#reductionCode[name=reductionCode],input#reductionCode');
    const group=field?.closest('.order-summary__section--discount-code');
    const apply=group?.querySelectorAll('button.field__input-btn[type=button]');
    if(field&&apply?.length===1&&!field.disabled){
     const Win=doc.defaultView;
     if(field.value&&field.value.trim().toUpperCase()!==coupon)fail('discount');
     if(field.value!==coupon){
      field.value=coupon;
      for(const name of ['input','change','keyup'])field.dispatchEvent(new Win.Event(name,{bubbles:true}));
      await waitForUi(125);continue
     }
     if(!apply[0].disabled&&apply[0].getAttribute('aria-disabled')!=='true'){
      const initial=nativePrice(form.querySelector('.payment-due__price'));
      before=initial===expected+(fee()||0)+deal.listed-deal.price;
      clicked=true;apply[0].click()
     }
    }
   }else if(form.querySelector('.order-summary__section--discount-code .field--error'))fail('discount');
   await waitForUi(120)
  }
  check();panel.removeAttribute('style');panel.showModal();visible=true;
  hint.textContent=t('Tiền hàng ','Items ')+vnd(expected);
  timeout=setInterval(()=>{
   if(!panel.open)return;
   if(now()>=deadline&&frame.contentDocument?.querySelector('form#checkoutForm')){
    hint.className='warn';hint.textContent=error.expired;frame.inert=true
   }
  },1000);
  // A receipt or a bank page belongs to Sapo. Never reapply after navigation.
  frame.addEventListener('load',()=>{
   const doc=frame.contentDocument;
   if(!doc||!doc.querySelector('form#checkoutForm')){hint.textContent='';return}
   if(doc!==stop){
    frame.inert=true;hint.className='warn';hint.textContent=bad
   }
  })
 }catch(e){panel.remove();throw e}
}
// Compare the whole line, including customization and Sapo's price aliases.
// Row order can change after an add. Never persist the fingerprint or send
// the other products or cart note to the auction service.
function comboFingerprint(value){
 return JSON.stringify(value,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?
  Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v)
}
function retailFingerprint(retail){
 if(!Array.isArray(retail))fail('cart');
 return JSON.stringify(retail.map(comboFingerprint).sort())
}
// The caller owns the shared checkout lock until recheck and navigation.
async function prepareCombined({wins,deal,retail,signal}){
 const positive=n=>Number.isSafeInteger(n)&&n>0;
 const number=x=>{
  if(typeof x==='string'&&/^(0|[1-9]\d*)(?:\.0{1,2})?$/.test(x))x=Number(x);
  if(!Number.isSafeInteger(x)||x<0)fail('cart');
  return x
 };
 const id=x=>{
  if(!(typeof x==='string'||positive(x))||!idText(x))fail('cart');
  return String(x)
 };
 const own=x=>[x.customer,x.customer_id,x.cid].every(v=>v==null||id(v)===customer);
 const winSku=s=>typeof s==='string'&&/^SCM-WIN-[A-F0-9]{24}$/.test(s);
 const config={signal,credentials:'same-origin',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'};
 const preview=retailFingerprint(retail);
 const ordinary=new Set(retail.map(l=>id(l?.variant_id)));
 const selected=new Map(),lots=new Map(),codes=new Set();
 let until=Infinity;
 const active=()=>{
  if(signal.aborted||!positive(now()))fail('verify');
  if(now()>=until||deal&&expired(deal))fail('expired')
 };
 const select=(variant,record)=>{
  if(typeof variant!=='string'||!idText(variant)||['244307329','246378251'].includes(variant)||
     ordinary.has(variant)||selected.has(variant)||record.sku&&codes.has(record.sku))fail('changed');
  selected.set(variant,record);
  if(record.sku)codes.add(record.sku)
 };
 if(!Array.isArray(wins)||wins.length>20||!wins.length&&!deal||ordinary.size!==retail.length)fail('cart');
 if(deal){
  if(deal.state!=='accepted'||!own(deal)||!idText(deal.product)||!positive(deal.price)||
     !positive(deal.listed)||deal.listed<=deal.price||!positive(deal.expires)||deal.manual)fail('changed');
  until=deal.expires;
  select(deal.variant,{amount:deal.listed,product:id(deal.product),sku:deal.sku})
 }
 for(const w of wins){
  if(!w||typeof w.id!=='string'||!/^[a-zA-Z0-9_-]{3,48}$/.test(w.id)||lots.has(w.id)||
     !own(w)||w.sale!==true||w.winner!==true||w.status!=='won'||w.paid||w.paused||w.checkoutGroup||
     w.checkoutStatus!=null&&w.checkoutStatus!=='ready'||!positive(w.deadline)||!positive(w.due??w.price)||
     (w.checkoutVariant!=null)!==(w.checkoutSku!=null)||w.checkoutSku!=null&&!winSku(w.checkoutSku))fail('changed');
  lots.set(w.id,w);until=Math.min(until,w.deadline);
  if(w.checkoutVariant!=null)select(w.checkoutVariant,{win:true,amount:w.due??w.price,sku:w.checkoutSku,product:w.checkoutProduct})
 }
 const stopDiscount=x=>{
  if(['total_discount','total_discounts','discount_amount','total_discount_amount'].some(k=>x[k]!=null&&number(x[k])!==0)||
     ['discounts','discount_codes','discount_allocations','cart_level_discount_applications','gift_cards','applied_gift_cards','gifts','gift_items'].some(k=>x[k]!=null&&(!Array.isArray(x[k])||x[k].length))||
     x.discount_code||x.coupon_code||x.gift_card||x.is_gift||x.is_gift_card)fail('cart')
 };
 const special=/\bscma?[-_ ]+(?:win|auction|deposit|hold|wallet|top[-_ ]?up|dat-coc|thu-coc|qr-rieng|pay|offer|stack|fee|ship|gift|service|hidden)(?:\b|[-_])|\bscm[ato][a-f0-9]{24}\b|\bscm-[a-f0-9]{12}\b|\bphien \d{1,2}\/\d{1,2}\/\d{2,4} \d{1,2}:\d{2}|\b(?:thanh toan phien|dau gia|nap vi|dat coc|phi (?:giao hang|ship|van chuyen)|dich vu|qua tang|the qua tang|gift card|shipping fee|auction payment)\b/;
 const privateText=x=>special.test(String(x??'').normalize('NFKD').toLowerCase().replace(/đ/g,'d').replace(/[\u0300-\u036f]/g,'').replace(/\s+/g,' '));
 async function read(){
  active();
  const response=await fetch('/cart.js',config);
  if(!response.ok)fail('verify');
  const cart=await response.json(),lines=cart?.items??[];
  if(!cart||!Array.isArray(lines)||cart.currency!=null&&cart.currency!=='VND'||
     cart.note!=null&&(typeof cart.note!=='string'||/\bscm[ato][a-f0-9]{24}\b/i.test(cart.note)))fail('cart');
  stopDiscount(cart);
  let units=0,total=0;
  const byVariant=new Map(),rest=[];
  for(const line of lines){
   if(!line||line.requires_shipping!=null&&line.requires_shipping!==true||line.hidden||line.is_hidden||
      line.is_service||line.available===false||line.published===false||
      line.properties!=null&&(typeof line.properties!=='object'||Object.keys(line.properties).length))fail('cart');
   stopDiscount(line);
   const variant=id(line.variant_id),product=line.product_id==null?'':id(line.product_id);
   const target=selected.get(variant),qty=number(line.quantity);
   if(!qty||byVariant.has(variant)||['244307329','246378251'].includes(variant)||
      ['100742234','100249666','101907332'].includes(product))fail('cart');
   const prices=[line.price,line.original_price,line.final_price,line.price_original,line.price_final].filter(x=>x!=null).map(number);
   const totals=[line.line_price,line.original_line_price,line.final_line_price,line.line_price_original,
     line.line_price_orginal,line.line_price_final].filter(x=>x!=null).map(number);
   const price=prices[0]??totals[0]/qty,amount=price*qty;
   if(!positive(price)||!positive(amount)||prices.some(x=>x!==price)||totals.some(x=>x!==amount))fail('cart');
   if(!target?.win&&['sku','title','name','product_title','product_name','variant_title','product_type','alias','handle','tags','url'].some(k=>privateText(line[k])))fail('cart');
   if(target){
    if(qty!==1||price!==target.amount||target.product!=null&&product!==id(target.product)||
       target.sku&&line.sku!==target.sku)fail('changed')
   }else{
    if(!ordinary.has(variant)||!product||line.requires_shipping!==true||
       ![line.sku,line.product_name,line.title,line.name,line.product_title].some(v=>typeof v==='string'&&v.trim()))fail('cart');
    rest.push(line)
   }
   byVariant.set(variant,comboFingerprint(line));
   units+=qty;total+=amount
  }
  if(number(cart.item_count)!==units||number(cart.total_price)!==total||
     [cart.original_total_price,cart.items_subtotal_price,cart.total_price_original,cart.total_price_final].some(x=>x!=null&&number(x)!==total))fail('cart');
  if(retailFingerprint(rest)!==preview)fail('changed');
  active();
  return {byVariant,meta:comboFingerprint([cart.note??'',cart.attributes??{}])}
 }
 // Reject unexpected goods and discounts before requesting any new leases.
 const before=await read();
 const check=async added=>{
  const current=await read();
  if(current.meta!==before.meta||current.byVariant.size!==before.byVariant.size+(added?1:0))fail('changed');
  for(const [v,stamp] of before.byVariant)if(current.byVariant.get(v)!==stamp)fail('changed');
  if(added){
   if(!current.byVariant.has(added)||before.byVariant.has(added))fail('verify');
   before.byVariant.set(added,current.byVariant.get(added))
  }
 };
 if(lots.size){
  const ids=[...lots.keys()],batch=ids.length>1,proof=await proofForAccount(signal);
  active();
  const receipt=await post('auction/v1',batch?{op:'winBatch',lots:ids,proof}:{op:'winCheckout',lot:ids[0],proof},signal);
  const tickets=batch?receipt?.tickets:[receipt];
  if(receipt?.verified!==true||!own(receipt)||!positive(receipt.expires)||!Array.isArray(tickets)||tickets.length!==ids.length)fail('verify');
  for(const ticket of tickets){
   const lot=batch?ticket?.lot:ids[0],w=lots.get(lot);
   if(!w||ticket?.verified!==true||!own(ticket)||ticket.lot!=null&&ticket.lot!==lot||
      (batch||ticket.deadline!=null)&&ticket.deadline!==w.deadline||
      !positive(ticket.expires)||ticket.expires>w.deadline||ticket.amount!==(w.due??w.price)||!winSku(ticket.sku))fail('changed');
   if(w.checkoutVariant!=null){
    if(ticket.variant!==w.checkoutVariant||ticket.sku!==w.checkoutSku)fail('changed')
   }else select(ticket.variant,{win:true,sku:ticket.sku,amount:ticket.amount,product:w.checkoutProduct});
   lots.delete(lot)
  }
  if(lots.size||receipt.expires!==Math.min(...tickets.map(t=>t.expires)))fail('changed');
  until=Math.min(until,receipt.expires);active()
 }
 // Multi-win leases can take time. Rebind the shopper before any cart writes.
 const proof=await proofForAccount(signal);
 if(ordinary.size){
  const result=await post('offers',{op:'basket',proof},signal);
  if(!Array.isArray(result.items)||result.more!==false||!positive(result.now)||
     result.items.some(row=>!row||row.state!=='accepted'||!own(row)||!idText(row.variant)||ordinary.has(String(row.variant))))fail('cart');
  if(deal){
   const matched=result.items.filter(r=>r.id===deal.id);
   if(matched.length!==1||['rev','product','variant','listed','price','expires'].some(k=>matched[0][k]!==deal[k])||
      result.now>=deal.expires)fail('changed')
  }
 }
 const missing=[...selected.keys()].filter(v=>!before.byVariant.has(v));
 if(missing.some(v=>uncertainOfferAdds.has(v)))fail('verify');
 await check();
 for(const v of selected.keys())if(before.byVariant.has(v))uncertainOfferAdds.delete(v);
 for(const v of missing){
  active();
  uncertainOfferAdds.add(v);
  const res=await fetch('/cart/add.js',{...config,method:'POST',body:new URLSearchParams({quantity:'1',variantId:v})});
  if(!res.ok)fail('verify');
  await check(v);
  uncertainOfferAdds.delete(v)
 }
 active();
 async function recheck(){
  active();
  await proofForAccount(signal);
  await check()
 }
 return Object.assign(recheck,{expires:until})
}

function launch(){
 if(!logged)return;
 if(location.hash==='#scm-offers-settings')load(true,false,'settings');
 // Mail and account notices can also refer to a declined or expired offer.
 else if(location.hash==='#scm-offers-inbox'||location.hash==='#scm-offers')
  load(location.hash==='#scm-offers-inbox',false,'all')
}
// The account template adds/removes the store management links after its signed
// role check. Each checklist request also verifies a new proof on the server.
async function renderCardOrders(panel){
 const retry=node('a',t('Tải lại','Reload'));
 retry.href=location.pathname+location.search;
 const back=node('a',t('Tài khoản','Account'));back.href='/account'+(en?'?lang=en':'');
 const mount=node('div');
 panel.replaceChildren(mount);
 mount.textContent=t('Đang tải thẻ order…','Loading card orders…');
 try{
  const desk=await import(uri+'auction/desk.js?v=12');
  if(!panel.isConnected)return;
  await desk.mount(mount,async()=>{
   if(!panel.isConnected)fail('session');
   const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),26000);
   try{
    const proof=await proofForAccount(controller.signal);
    if(!panel.isConnected)fail('session');
    return proof
   }finally{clearTimeout(timeout)}
  })
 }catch{
  panel.replaceChildren(node('p',t('Chưa tải được danh sách thẻ.','Could not load card orders.')),retry,' · ',back)
 }
}
function accountButton(){
 const list=document.querySelector('#sc89 .ca-nav .ca-list,.col-left-ac .block-account ul');
 const a=node('a');a.href='#scm-offers';a.onclick=e=>{e.preventDefault();load(false)};
 a.append(icon('tag'),node('span',mine),icon('next'));
 if(list){
  const row=node('li');row.append(a);list.prepend(row)
 }else{
  a.className='action cta';root.prepend(a)
 }
 const staff=document.querySelector('#sc89 .ca-staff ul');
 if(staff){
  // Never use a partner or a shipping/photography shortcut as an owner marker.
  const ownerItem=node('li'),link=node('a');
  link.href='#scm-offers-inbox';link.onclick=e=>{e.preventDefault();load(true)};
  link.append(icon('tag'),node('span',incoming),icon('next'));ownerItem.append(link);
  const cardItem=node('li'),cards=node('a'),grid=staff.closest('#sc89');
  const title=t('Quản lý thẻ order','Card orders');
  cards.href='/account?muc=the-order'+(en?'&lang=en':'');
  cards.append(icon('cards'),node('span',title),icon('next'));cardItem.append(cards);
  const requested=/^\/account\/?$/.test(location.pathname)&&new URLSearchParams(location.search).get('muc')==='the-order';
  let panel;
  const prevDisplay=grid.style.display,prevTitle=document.title;
  const refresh=()=>{
   if(!staff.querySelector('a[href="/grading?manage=1"]')){
    ownerItem.remove();cardItem.remove();
    if(panel){panel.remove();panel=null;grid.style.display=prevDisplay;document.title=prevTitle}
    return
   }
   if(!ownerItem.isConnected)staff.prepend(ownerItem);
   if(!cardItem.isConnected)ownerItem.after(cardItem);
   if(!requested||panel)return;
   panel=node('div');panel.id='scm-card-orders';
   panel.style.cssText='width:min(1060px,calc(100% - 28px));margin:0 auto';
   grid.before(panel);grid.style.display='none';document.title=title+' | SCM Hobby Store';
   renderCardOrders(panel)
  };
  new MutationObserver(refresh).observe(staff,{childList:true});refresh()
 }
 window.addEventListener('hashchange',()=>{if(!busy)launch()});launch()
}
function productButton(){
 const forms=[...document.querySelectorAll("form[action*='/cart/add'],#add-to-cart-form,form.s-order")];
 const formEl=forms.find(f=>[...f.querySelectorAll('[name="variantId"]')].some(el=>variants.has(el.value)))||forms[0];
 const picker=()=>formEl?.querySelector('select[name="variantId"],input[name="variantId"]:checked,input[type="hidden"][name="variantId"],[name="variantId"]:not(input)');
 if(formEl&&!formEl.contains(host)&&!host.contains(formEl))formEl.after(host);
 const wrapper=node('div',null,'launch');
 const currentVariant=()=>{
  if(variants.size===1)return [...variants.values()][0];
  const v=picker();
  if(v)return variants.get(v.value);
  const params=new URLSearchParams(location.search);
  return variants.get(params.get('variantId')||params.get('variant'))
 };
 const cta=logged?btn(actions.create,open,'cta'):node('a',actions.create,'action cta');
 cta.prepend(icon('tag'));
 if(!logged){
  cta.title=signIn;
  cta.href='/account/login?returnUrl='+encodeURIComponent(location.pathname+location.search+'#scm-make-offer')
 }
 const used=new Set(),hint=node('small',limitNote);
 const hasOffered=v=>v?used.has(v.id):![...variants.values()].some(o=>o.ok&&!used.has(o.id));
 markOffered=ids=>{
  for(const id of ids)if(variants.has(id))used.add(id);
  adjust()
 };
 const priceNote=node('p',null,'price-note');
 const priceText=node('span'),contact=node('span');
 const fanpage=node('a',t('fanpage SCM Hobby Store','SCM Hobby Store on Facebook'));
 fanpage.href='https://m.me/scmhobbystore';
 fanpage.target='_blank';fanpage.rel='noopener noreferrer';
 contact.append(t('Liên hệ ','Contact '),fanpage,t(' để nhận thêm thông tin.',' for more information.'));
 priceText.append(node('strong',t('Thẻ hiện chưa nhận trả giá.','This card is not currently open to offers.')),contact);
 priceNote.append(icon('tag'),priceText);
 let allowed=false,fixedCard=false,request,checked=0;
 cta.hidden=hint.hidden=priceNote.hidden=true;
 wrapper.append(cta,hint,priceNote);
 if(logged)wrapper.append(btn(mine,()=>load(false,false,used.size?'all':'open'),'link'));
 root.prepend(wrapper);
 function adjust(){
  const v=currentVariant();
  const taken=hasOffered(v);
  hint.hidden=!allowed||!!v&&!v.ok;
  cta.hidden=hint.hidden||taken;
  hint.textContent=taken?error.duplicate:limitNote;
  priceNote.hidden=!fixedCard||!v?.ok;
  wrapper.hidden=cta.hidden&&priceNote.hidden&&!logged;
  if(!logged&&v){
   const p=new URL(location.href);if(variants.size>1)p.searchParams.set('variantId',v.id);
   cta.href='/account/login?returnUrl='+encodeURIComponent(p.pathname+p.search+'#scm-make-offer')
  }
 }
 async function open(){
  if(!allowed||!logged||busy||dialog.open)return;
  // Check the signed account on intent only. Never page through history or
  // send a customer ID with a public availability query.
  show(actions.create);
  const ok=await run('eligibility',{product},result=>{
   if(!Array.isArray(result.offered)||!result.offered.every(id=>typeof id==='string'&&idText(id)))fail('service');
   markOffered(result.offered)
  });
  if(!ok||!dialog.open)return;
  const v=currentVariant();
  if(hasOffered(v))return blocked(error.duplicate);
  if(!v?.ok){
   show(actions.create);
   content.append(node('p',v?error.stock:t('Chọn phân loại trước khi trả giá.','Choose an option before making an offer.'),'note'));
   for(const option of variants.values())if(option.ok&&!used.has(option.id))content.append(btn((option.option||option.id)+' · '+vnd(option.listed),()=>make(option)));
   return
  }
  make(v)
 }
 function make(v){form({...v,title,image},'create',()=>dialog.close())}
 for(const event of ['change','click','input'])formEl?.addEventListener(event,()=>requestAnimationFrame(adjust));
 if(formEl)new MutationObserver(adjust).observe(formEl,{subtree:true,attributes:true,attributeFilter:['selected','checked','value','disabled']});
 refreshProduct=async (check=true)=>{
  request?.abort();allowed=fixedCard=false;adjust();
  if(!check)return;
  const pending=request=new AbortController(),timeout=setTimeout(()=>pending.abort(),10000);
  try{
   const r=await fetch(uri+'offers/availability?product='+product,{cache:'no-store',credentials:'omit',
    redirect:'error',referrerPolicy:'no-referrer',signal:pending.signal});
   if(!r.ok)return;
   const result=await r.json();
   if(request!==pending||pending.signal.aborted)return;
   allowed=result?.enabled===true;
   fixedCard=result?.enabled===false&&result.fixedCard===true;
   adjust()
  }catch{
   // A failed check never blocks Buy Now or access to earlier offers.
  }finally{clearTimeout(timeout);if(request===pending)checked=Date.now()}
 };
 window.addEventListener('pagehide',()=>refreshProduct(false));
 window.addEventListener('pageshow',e=>{if(e.persisted)refreshProduct()});
 document.addEventListener('visibilitychange',()=>{
  if(!document.hidden&&checked&&Date.now()-checked>30000)refreshProduct()
 });
 refreshProduct().then(()=>{if(location.hash==='#scm-make-offer')open()})
}
function cartLink(label,url,external=false){
 const a=node('a',label);a.href=url;
 if(external){a.target='_blank';a.rel='noopener noreferrer'}
 return a
}
function mountBasket(){
 root.append(node('style',`
.uc{width:min(1120px,100%);padding:16px 15px 32px;display:block;margin:auto;font-size:15px;overflow-wrap:anywhere;text-align:left}
.uc-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:17px}
.uc h1{margin:0;letter-spacing:-.035em;font-size:clamp(24px,3vw,30px);font-weight:760;line-height:1.13;color:#0b2340}
.uc-head{flex-wrap:wrap}.uc-head h1{margin-right:auto}.uc-select-all{font-size:14px}
.uc-unpicked .uc-price{color:#64758a}.uc-later,.uc-saved{color:#496480}
.uc-row input[type=checkbox]{margin:0;outline-offset:3px}.uc-row input:disabled{cursor:default}
.uc-head span{color:var(--sub);font-size:14px;letter-spacing:0;margin-left:8px;font-weight:500}
.uc-main{display:grid;grid-template-columns:minmax(0,1fr) minmax(280px,32%);gap:22px;align-items:start}
.uc-items,.uc-box{background:#fff;border:1px solid var(--line);border-radius:17px;box-shadow:0 3px 9px #11344a06}
.uc-items{padding:0 20px}.uc-box{position:sticky;top:90px;padding:22px;display:grid;gap:14px}
.uc-row{display:grid;grid-template-columns:20px 76px minmax(0,1fr) auto;align-items:center;gap:14px;padding:20px 0}
.uc-row+.uc-row{border-top:1px solid #e4ebf1}
.uc-row .uc-thumb{display:grid;place-items:center;background:#f4f7fa;border-radius:8px;width:76px;aspect-ratio:4/5;overflow:hidden;color:#93a8ba;font:bold 13px Arial}
.uc-thumb img{width:100%;height:100%;min-height:0;object-fit:contain}
.uc input[type=checkbox]{width:18px;height:18px;margin:0;accent-color:#095ecc;cursor:pointer;padding:0;flex:none}
.uc input:focus-visible{outline:2px solid #095ecc!important;outline-offset:3px}
.uc-detail h3{font-size:15px;margin:7px 0 5px;line-height:1.45;letter-spacing:-.01em}
.uc-price{text-align:right;white-space:nowrap;font-size:18px;line-height:1.45;font-weight:750;letter-spacing:-.025em;font-variant-numeric:tabular-nums}
.uc-price del{display:block;color:var(--sub);font-size:13px;font-weight:400;letter-spacing:0}
.uc-kind{display:inline-block;font-size:12px;font-weight:680;border-radius:6px;letter-spacing:0;background:#eef3fa;color:#34526e;padding:3px 8px}
[data-kind=offer] .uc-kind{background:#ddf6ef}[data-kind=offer] :is(.uc-price,.uc-kind){color:#056346}
[data-kind=win] .uc-kind{background:#ecedff;color:#4434a0}
.uc-controls{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:6px}
.uc-qty{display:flex;border:1px solid var(--line);align-items:center;border-radius:9px;font-size:14px}
.uc-qty button{min-height:32px;width:32px;padding:4px;border:0;font-size:18px;border-radius:9px}.uc-qty span{min-width:24px;text-align:center}
.uc-box h2{font-size:18px}.uc-box .row{align-items:baseline;gap:6px}
.uc-total{font-variant-numeric:tabular-nums;font-size:26px;letter-spacing:-.03em}
.uc-tally{border-top:1px solid var(--line);padding-top:12px;font-weight:650}
.uc-terms{display:flex;gap:9px;align-items:flex-start;font-size:13px;font-weight:400;margin:0}
.uc a{color:var(--primary);font-weight:640}.uc a:hover{text-decoration:underline}
.uc-pay{width:100%;min-height:50px;font-size:16px;border-radius:12px}
.uc-status,.uc-warning{font-size:14px;color:#8d3d06;background:#fff6e6;border-radius:10px;padding:10px 13px}
.uc-status:empty,.uc-warning:empty{display:none}.uc-status:focus{outline:none}
.uc-foot{display:flex;gap:10px 20px;flex-wrap:wrap;font-size:13px;margin-top:18px;align-items:center}
.uc-group{display:grid;gap:6px}.uc small{margin:0}.uc-checkout{padding:0;width:min(1180px,100%);max-width:100%;height:96vh;height:96dvh;max-height:100dvh;background:#fff;overflow:hidden}
.uc-checkout[open]{display:flex;flex-direction:column}.uc-checkout .row{padding:6px 18px;gap:4px 12px;border-bottom:1px solid var(--line)}
.uc-checkout .row span{font-size:13px}.uc-checkout iframe{width:100%;height:100%;flex:1;border:none;display:block;min-height:0}
@media(min-width:821px){.uc-fast{grid-template-rows:min-content 1fr}.uc-fast .uc-box{grid-column:2;grid-row:1/3}}
@media(max-width:820px){.uc-main{grid-template-columns:1fr;gap:14px}.uc-box{position:static;padding:17px;gap:12px}.uc{padding:14px 10px 22px}}
@media(max-width:570px){.uc-items{padding:0 13px}.uc-row{grid-template-columns:18px 61px minmax(0,1fr);gap:6px 10px;padding:16px 0;align-items:start}
.uc-row .uc-thumb{width:61px;grid-row:1/3;grid-column:2}.uc-detail,.uc-price{grid-column:3}.uc-detail h3{font-size:14px}
.uc-price{text-align:left;font-size:17px;display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}
.uc-row input{margin-top:6px!important}.uc-qty button{width:30px}.uc-controls{gap:5px}.uc-head .link{font-size:12px}
.uc-checkout{height:100dvh;border-radius:0}.uc-checkout .row b{display:none}.uc h1 span{font-size:13px}.uc-total{font-size:23px}}
`));
 const area=node('section',null,'uc'),old=document.getElementById('scm-wins');
 const css=node('style');
 const terms=()=>{const el=node('label',null,'uc-terms'),box=node('input'),txt=node('span');
  box.type='checkbox';box.autocomplete='off';box.required=true;
  txt.append(t('Tôi đồng ý với ','I agree to the '),cartLink(t('điều khoản sử dụng','terms of use'),'/dieu-khoan',true),
   t(' và đã đọc ',' and have read the '),cartLink(t('chính sách bảo mật','privacy policy'),'/chinh-sach',true),'.');
  el.append(box,txt);return [el,box]
 };
 const cartName=t('Giỏ hàng','Cart');
 const refreshText=t('Cập nhật','Refresh'),checking=t('Đang kiểm tra giỏ hàng…','Checking your cart…');
 const messages={
  saved_limit:t('Bạn có thể lưu tối đa 100 phân loại. Hãy xóa bớt món đã lưu trước khi tiếp tục.','You can save up to 100 variants. Remove a saved item before continuing.'),
  locked:t('Giỏ đang được cập nhật ở cửa sổ khác. Vui lòng thử lại.','Your cart is active in another window. Please retry.'),
  verify:t('Chưa xác nhận được giỏ. Bấm Cập nhật để kiểm tra trước khi thử lại.','Refresh to verify your cart before trying again.'),
  cart:t('Có món hoặc ưu đãi không thể gộp. Hãy thanh toán hàng mua ngay trước hoặc tách món đó.','An item or discount cannot be combined. Check out regular items first or separate the item.'),
  discount:t('Chưa xác nhận được giá chốt trên Sapo. Chưa đặt hàng. Hãy cập nhật giỏ và thử lại.','The agreed price could not be verified. No order was placed. Refresh and try again.'),
  pending:t('Đang xác minh thanh toán. Vui lòng cập nhật sau ít phút.','Payment is being checked. Try refreshing in a few minutes.'),
  manual:t('SCM đang xác minh giá của thẻ này. Vui lòng chờ trước khi đặt hàng.','SCM is verifying this price. Please wait before ordering.')
 };
 let loading,acting=false,opened=false,next,version='',current,hasChoices=false,selectedOffer='',pickedWins=new Set();
 const history=()=>{const d=old?.querySelector('#sw-list>details');if(d&&!d.dataset.uc){d.open=false;d.dataset.uc='1'}};
 if(old)new MutationObserver(history).observe(old,{childList:true,subtree:true});
 const prefer=location.hash.startsWith('#offer-')?location.hash.slice(7):'';
 let buyNow=/^#buy-now-([1-9]\d{0,18})-([1-9]\d{0,3})$/.exec(location.hash);
 const priceOf=w=>w.due??w.price;
 const end=w=>Math.min(w.deadline,w.checkoutGroupDeadline??w.deadline);
 const eligible=w=>w.status==='won'&&!w.paid&&!w.paused&&!w.checkoutGroup&&
  (w.checkoutStatus==null||w.checkoutStatus==='ready')&&end(w)>now();
 const heads=()=>{const header=node('div',null,'uc-head'),h=node('h1',cartName),n=node('span'),b=btn(refreshText,()=>refresh(true),'link');
  b.prepend(icon('refresh'));h.append(n);header.append(h,b);return [header,n]
 };
 const foot=()=>{const f=node('div',null,'uc-foot');
  f.append(cartLink(t('Tiếp tục mua sắm','Continue shopping'),'/'),cartLink(mine,'/account#scm-offers'),cartLink(t('Kho Keep Stack','Keep Stack'),'/dau-gia?kho=1'));
  return f
 };
 function mounted(loadingOnly=false){
  if(!css.isConnected){
   css.textContent='.main-cart-page:not(:has(#scm-offers)),.main-cart-page:has(#scm-offers) :is(.cartpcstyle,.cart-mobile,.cart-empty,.title-cart,.cart-page):not(:has(#scm-offers)),#scm-wins>:not(#sw-list),#scm-wins #sw-list>:not(details),#scm-wins:not(:has(#sw-list>details)){display:none!important}#scm-wins:has(#sw-list>details){max-width:1090px;margin:0 auto 18px;padding:0 12px}';
   document.head.append(css)
  }
  history();
  if(!loadingOnly&&(location.hash==='#scm-wins'||prefer&&location.hash.startsWith('#offer-')||buyNow?.[0]===location.hash)){
   const u=new URL(location.href);u.hash='';window.history.replaceState(window.history.state,'',u);
  }
 }
 function reset(){
  loading?.abort();clearTimeout(next);area.replaceChildren();current=null;version='';hasChoices=false;buyNow=null;
  root.querySelector('dialog.uc-checkout')?.close()
 }
 async function refresh(forced=false){
  if(acting||opened||document.hidden||!host.isConnected)return;
  if(loading&&!forced)return;
  loading?.abort();clearTimeout(next);
  const ctrl=loading=new AbortController(),{signal}=ctrl;
  const timer=setTimeout(()=>ctrl.abort(),20000);
  if(!current){
   mounted(true);
   const heading=node('h1',cartName),text=node('p',checking,'note');
   text.setAttribute('role','status');
   area.replaceChildren(heading,text)
  }
  try{
   const [basket,view,cart]=await Promise.all([
    proofForAccount(signal).then(proof=>post('offers',{op:'basket',proof},signal)),
    proofForAccount(signal).then(proof=>post('auction/v1',{op:'view',proof},signal)),
    readCart(signal)
   ]);
   if(loading!==ctrl||signal.aborted||document.hidden||acting||opened)return;
   if(!view?.verified||!Array.isArray(view.lots)||!Number.isSafeInteger(view.now)||!Number.isSafeInteger(basket.now)||
      !Array.isArray(basket.items)||!idText(customer)||old&&old.dataset.account!==customer)fail('session');
   epoch=Math.max(basket.now,view.now);at=performance.now();
   const deals=basket.items.filter(i=>i?.state==='accepted'&&!expired(i));
   for(const i of deals)checkAgreed(i,i);
   const wins=view.lots.filter(i=>i?.sale===true&&i.winner===true);
   const active=wins.filter(w=>w.status==='won'&&!w.paid&&w.checkoutStatus!=='paid').sort((a,b)=>end(a)-end(b));
   if(active.some(w=>!Number.isSafeInteger(end(w))||!Number.isSafeInteger(priceOf(w))||priceOf(w)<=0))fail('verify');
   const saved=savedList(basket.saved===undefined?{saved:[]}:basket);
   const stamp=comboFingerprint([deals,basket.more,active,cartStamp(cart),active.map(eligible),saved]);
   if(!hasChoices&&prefer&&!deals.some(d=>encodeURIComponent(d.id)===prefer))fail('changed');
   if(forced||version!==stamp||!current){
    current={cart,deals,wins,active,saved,more:basket.more};
    paint(current);version=stamp;
    mounted()
   }
   const times=[...active.map(end),...deals.map(d=>d.expires),...view.lots.filter(w=>w.status==='open'&&(w.leading||w.myMax)).map(i=>i.end+1)];
   const delay=Math.max(1,Math.min(55,...times.filter(n=>n>now()).map(n=>n-now()+1)));
   next=setTimeout(()=>refresh(),delay*1000)
  }catch(e){
   if(ctrl!==loading||acting||opened)return;
   current=null;version='';
   const [head]=heads();
   const retry=btn(refreshText,()=>refresh(true),'link');
   area.replaceChildren(e.message==='changed'?head:retry,node('p',['session','changed'].includes(e.message)?error[e.message]:messages.verify,'uc-status'),foot());
   if(e.message==='changed'){hasChoices=true;mounted()}
   if(e.message!=='changed')css.remove()
  }finally{clearTimeout(timer);if(loading===ctrl)loading=null}
 }
 async function act(work,status){
  if(acting||opened||!current||document.hidden)return;
  acting=true;loading?.abort();loading=null;clearTimeout(next);
  const task=new AbortController(),timer=setTimeout(()=>task.abort(),95000);
  area.inert=true;area.setAttribute('aria-busy','true');
  status.textContent=checking;
  try{
   await checkoutLock(()=>work(task.signal));
   status.textContent=''
  }catch(e){
   status.textContent=Object.hasOwn(messages,e.message)?messages[e.message]:Object.hasOwn(error,e.message)?error[e.message]:messages.verify;
   status.tabIndex=-1;status.focus()
  }finally{
   area.inert=acting=false;area.removeAttribute('aria-busy');clearTimeout(timer);
   if(!opened)next=setTimeout(()=>refresh(),45000)
  }
 }
 async function confirmCart(cart,signal){
  await proofForAccount(signal);
  if(signal.aborted||document.hidden||!host.isConnected||cartStamp(await readCart(signal))!==cartStamp(cart))fail('changed')
 }
 async function editCart(state,line,quantity,status,saved=null){
  if(acting||opened||state!==current||!Number.isSafeInteger(quantity)||quantity<0||quantity>9999)return;
  const cart=state.cart,l=cart.items[line-1];
  if(!l)return;
  let changed=false;
  await act(async signal=>{
   await confirmCart(cart,signal);
   const res=await fetch('/cart/change.js',{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer',signal,
    body:new URLSearchParams({line:String(line),quantity:String(quantity)})});
   if(!res.ok)fail('verify');
   const after=await readCart(signal);
   if(after.item_count!=Number(cart.item_count)-Number(l.quantity)+quantity||
      after.items.filter(r=>String(r.variant_id)===String(l.variant_id)).reduce((n,r)=>n+Number(r.quantity),0)!==
      cart.items.filter(r=>String(r.variant_id)===String(l.variant_id)).reduce((n,r)=>n+Number(r.quantity),0)-Number(l.quantity)+quantity)fail('verify');
   if(saved&&quantity===0)await writeSaved('dropLater',[dropSpec(saved)],signal);
   changed=true
  },status);
  if(changed)refresh(true)
 }
 function resume(w,status){
  act(async signal=>{
   const r=await post('auction/v1',{op:'winReceipt',lot:w.id,proof:await proofForAccount(signal)},signal);
   if(!r.verified||!/^https:\/\/scmhobbystore\.com\/checkout\/thankyou\/[A-Za-z0-9_-]{8,128}$/.test(r.receiptPage)||
      typeof r.orderNumber!=='string'||!/^\d+$/.test(r.orderNumber)||r.expires!==end(w)||now()>=end(w)||signal.aborted||document.hidden)fail('changed');
   location.assign(r.receiptPage)
  },status)
 }
 // A checkbox is a local selection, not a Sapo quantity change. Account
 // bookmarks survive a completed checkout, browser restart or lost reply.
 const pickedRetail=new Map(),uncertainRestore=new Set();
 const vid=l=>String(l.variant_id);
 function savedList(data){
  if(!Array.isArray(data.saved)||data.saved.length>100)fail('verify');
  const seen=new Set();
  for(const r of data.saved){
   if(!r||!idText(r.product)||!idText(r.variant)||typeof r.product!=='string'||typeof r.variant!=='string'||
      seen.has(r.variant)||!Number.isSafeInteger(r.quantity)||r.quantity<1||r.quantity>9999||
      !Number.isSafeInteger(r.price)||r.price<=0||!Number.isSafeInteger(r.quantity*r.price)||
      typeof r.title!=='string'||!/^[a-f0-9]{24}$/.test(r.rev))fail('verify');
   seen.add(r.variant)
  }
  return data.saved
 }
 function ordinaryLine(l){
  return idText(l.product_id)&&idText(l.variant_id)&&l.requires_shipping===true&&!l.gift_card&&!l.is_gift_card&&
   !l.is_gift&&!l.is_service&&!l.has_components&&!l.hidden&&!l.is_hidden&&!Object.keys(l.properties||{}).length&&
   !['244307329','246378251'].includes(vid(l))&&!['100742234','100249666','101907332'].includes(String(l.product_id))&&
   !/^SCMA?[-_](WIN|AUCTION|HOLD|DEPOSIT|STACK|SHIP|FEE|PAY|GIFT|WALLET|TOPUP|SERVICE|OFFER)(?:[-_]|$)/i.test(l.sku||'')
 }
 const savedLine=s=>({product_id:s.product,variant_id:s.variant,quantity:s.quantity,price:s.price,
  title:s.title,variant_title:s.option,image:s.image,url:s.url,requires_shipping:true});
 const saveSpec=(r,quantity=Number(r.l.quantity))=>({product:String(r.l.product_id),variant:vid(r.l),quantity,rev:r.saved?.rev||''});
 const dropSpec=r=>({variant:r.variant,rev:r.rev});
 async function writeSaved(op,rows,signal){
  for(let j=0;j<rows.length;j+=10){
   const lines=rows.slice(j,j+10),proof=await proofForAccount(signal);
   if(signal.aborted||document.hidden||!host.isConnected)fail('verify');
   const values=savedList(await post('offers',{op,lines,proof},signal));
   for(const r of lines){
    const entry=values.find(s=>s.variant===r.variant);
    if(op==='saveLater'?(!entry||entry.product!==r.product||entry.quantity!==r.quantity):!!entry)fail('verify')
   }
  }
 }
 async function editSaved(state,r,qty,status){
  if(state!==current||acting||opened||!r.saved||!Number.isSafeInteger(qty)||qty<0||qty>9999)return;
  let done=false;
  await act(async signal=>{
   await confirmCart(state.cart,signal);
   await writeSaved(qty?'saveLater':'dropLater',[qty?saveSpec(r,qty):dropSpec(r.saved)],signal);
   done=true
  },status);
  if(done){if(!qty)pickedRetail.delete(vid(r.l));refresh(true)}
 }
 // Never clear the cart. Save and verify every unpicked line *before* the
 // first removal. Add a saved variant only when absent from a fresh cart.
 async function prepareRetail(state,rows,buy,signal){
  const skip=rows.filter(r=>r.line&&!buy.includes(r));
  const restore=buy.filter(r=>!r.line);
  const release=buy.filter(r=>r.saved).map(r=>r.saved);
  let cart=state.cart;
  if(!skip.length&&!release.length)return cart;
  if(skip.some(r=>!ordinaryLine(r.l))||new Set(rows.map(r=>vid(r.l))).size!==rows.length)fail('cart');
  if(release.length){
   const latest=savedList(await post('offers',{op:'basket',proof:await proofForAccount(signal)},signal));
   if(release.some(r=>!latest.some(i=>i.variant===r.variant&&i.rev===r.rev&&i.quantity===r.quantity&&i.product===r.product)))fail('changed')
  }
  if(restore.some(r=>uncertainRestore.has(vid(r.l))))fail('verify');
  state.touched=true;
  await writeSaved('saveLater',skip.map(r=>saveSpec(r)),signal);
  await confirmCart(cart,signal);
  const meta=c=>comboFingerprint([c.note??'',c.attributes??{}]);
  async function change(path,fields,previous){
   if(document.hidden||!host.isConnected||signal.aborted)fail('verify');
   const response=await fetch(path,{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',
    referrerPolicy:'no-referrer',body:new URLSearchParams(fields),signal});
   if(!response.ok)fail('verify');
   const next=await readCart(signal);
   if(meta(next)!==meta(previous))fail('changed');
   return next
  }
  for(const r of skip.sort((a,b)=>b.line-a.line)){
   const index=cart.items.findIndex(l=>vid(l)===vid(r.l));
   if(index<0||comboFingerprint(cart.items[index])!==comboFingerprint(r.l))fail('changed');
   const rest=cart.items.filter((_,j)=>j!==index);
   const after=await change('/cart/change.js',{line:String(index+1),quantity:'0'},cart);
   if(retailFingerprint(rest)!==retailFingerprint(after.items))fail('changed');
   cart=after
  }
  for(const r of restore){
   const variant=vid(r.l),quantity=String(r.l.quantity);
   if(cart.items.some(l=>vid(l)===variant))fail('changed');
   uncertainRestore.add(variant);
   const after=await change('/cart/add.js',{variantId:variant,quantity},cart);
   const added=after.items.filter(l=>vid(l)===variant);
   if(added.length!==1||String(added[0].product_id)!==r.saved.product||!ordinaryLine(added[0])||
      Number(added[0].quantity)!==r.saved.quantity||
      retailFingerprint(after.items.filter(l=>vid(l)!==variant))!==retailFingerprint(cart.items))fail('changed');
   uncertainRestore.delete(variant);
   cart=after
  }
  for(const r of buy){
   const actual=cart.items.filter(l=>vid(l)===vid(r.l));
   if(actual.length!==1||String(actual[0].product_id)!==String(r.l.product_id)||
      Number(actual[0].quantity)!==Number(r.l.quantity)||lineAmount(actual[0])!==lineAmount(r.l))fail('changed')
  }
  if(skip.some(r=>cart.items.some(l=>vid(r.l)===vid(l))))fail('changed');
  if(release.length){
   await confirmCart(cart,signal);
   await writeSaved('dropLater',release.map(dropSpec),signal);
   await confirmCart(cart,signal)
  }
  return cart
 }
 function paint(state){
  const {cart,deals,active,wins}=state,[head,counter]=heads();
  const body=node('div',null,'uc-main'),list=node('div',null,'uc-items'),box=node('aside',null,'uc-box');
  const tally=node('div',null,'row uc-tally'),total=node('strong',null,'uc-total'),save=node('span',null,'save');
  const status=node('div',null,'uc-status'),warning=node('div',null,'uc-warning');
  const summary=node('div',null,'uc-group'),[termsLine,consent]=terms(),go=btn(actions.pay,submit,'main uc-pay');
  const lineMap=new Map(),registered=new Map(),checks=new Map(),retail=[],nativeDeals=[],nativeWins=[];
  const choices=deals.filter(d=>!d.manual);
  const addKey=(k,v)=>{if(registered.has(k))fail('verify');registered.set(k,v)};
  for(const d of deals)addKey(String(d.variant),d);
  for(const w of wins)if(w.checkoutVariant&&w.checkoutSku)addKey(String(w.checkoutVariant),w);
  const pending=new Set();
  for(const [j,l] of cart.items.entries()){
   const match=registered.get(String(l.variant_id));
   const item={line:j+1,l};
   if(match){
    if(lineMap.has(match)||+l.quantity!==1||
       (match.sale?match.checkoutSku!==l.sku||lineAmount(l)!==priceOf(match):
        String(l.product_id)!==String(match.product)||lineAmount(l)!==match.listed))pending.add(item);
    else if(match.sale){
     if(!eligible(match))pending.add(item);else nativeWins.push(match)
    }else nativeDeals.push(match);
    if(!pending.has(item))lineMap.set(match,item)
   }else if(/^SCMA?-WIN-/i.test(l.sku||'')||/^Phiên \d{2}\/\d{2}\/\d{4} \d{2}:\d{2}/.test(l.title||''))pending.add(item);
   else retail.push(item)
  }
  const known=new Map(retail.map(r=>[vid(r.l),r]));
  for(const saved of state.saved){
   if(registered.has(saved.variant)||[...pending].some(r=>vid(r.l)===saved.variant))continue;
   const existing=known.get(saved.variant);
   if(existing){
    if(String(existing.l.product_id)!==saved.product)fail('changed');
    existing.saved=saved
   }else retail.push({saved,l:savedLine(saved)})
  }
  const retailKeys=new Set(retail.map(r=>vid(r.l)));
  for(const key of pickedRetail.keys())if(!retailKeys.has(key))pickedRetail.delete(key);
  for(const r of retail){
   const key=vid(r.l);
   if(r.line)uncertainRestore.delete(key);
   r.canSave=ordinaryLine(r.l)&&retail.filter(i=>vid(i.l)===key).length===1;
   if(!r.canSave||!pickedRetail.has(key))pickedRetail.set(key,!r.canSave||!buyNow&&!r.saved)
  }
  // This fragment only selects an exact cart line or an agreed price. Never
  // restore a saved-only row, change quantities, or override the buyer's edits.
  const target=buyNow&&retail.find(r=>r.line&&r.canSave&&vid(r.l)===buyNow[1]&&+r.l.quantity===+buyNow[2]);
  const agreed=buyNow&&buyNow[2]==='1'&&choices.find(d=>String(d.variant)===buyNow[1]);
  const direct=(target||agreed)&&!state.more&&!pending.size&&!nativeWins.length&&
   nativeDeals.every(d=>d===agreed)&&retail.every(r=>r.canSave);
  const picked=r=>pickedRetail.get(vid(r.l))===true;
  const hasDiscount=r=>Number(r.l.total_discount)>0||Number(r.l.line_level_total_discount)>0||r.l.discounts?.length>0;
  const promoOn=buy=>buy.some(hasDiscount)||!!(buy.some(r=>r.line)&&(cart.discount_codes?.length||
   +cart.total_discount>0&&!retail.some(hasDiscount)));
  const promo=promoOn(retail.filter(picked));
  if(!hasChoices){
   if(buyNow){
    for(const r of retail)if(r.canSave)pickedRetail.set(vid(r.l),r===target);
    selectedOffer=agreed?.id||'';
    pickedWins.clear()
   }else{
    selectedOffer=choices.find(d=>encodeURIComponent(d.id)===prefer)?.id||(!promo&&choices[0]?.id)||'';
    pickedWins=new Set(promo?[]:active.filter(eligible).slice(0,20).map(w=>w.id))
   }
   hasChoices=true
  }
  if(!choices.some(d=>d.id===selectedOffer))selectedOffer='';
  if(nativeDeals.length)selectedOffer=nativeDeals[0].id;
  for(const w of nativeWins)pickedWins.add(w.id);
  function pick(i,kind){
   const el=node('input');el.type='checkbox';
   el.setAttribute('aria-label',t('Chọn ','Select ')+i.title);
   el.disabled=!!(lineMap.has(i)||(kind==='offer'?i.manual:!eligible(i)));
   el.onchange=()=>{
    if(kind==='offer')selectedOffer=el.checked?i.id:'';
    else if(el.checked)pickedWins.add(i.id);else pickedWins.delete(i.id);
    consent.checked=false;status.textContent='';update()
   };
   checks.set(i,el);return el
  }
  function separate(item){
   const b=btn(t('Tách khỏi lần thanh toán này','Separate for later'),()=>{
    if(window.confirm(t('Chỉ tách bản sao trong giỏ. Món đã chốt hoặc đã thắng vẫn được giữ đến hạn.','Only remove the cart copy. The agreed item or win remains until its deadline.')))editCart(state,item.line,0,status)
   },'link');
   return b
  }
  function row(kind,i,amount,tag,choice=null){
   const title=String(i.title||i.product_name||i.product_title||i.name||i.sku||t('Sản phẩm','Item'));
   const r=node('article',null,'uc-row'),content=node('div',null,'uc-detail'),price=node('div',null,'uc-price');
   r.dataset.kind=kind;
   const holder=node('div',null,'uc-thumb'),src=i.image?.src||i.image||i.featured_image?.url||i.photos?.[0];
   const img=src&&photo(src);holder.append(img||'SCM');
   const h=node('h3',title);
   if(kind==='retail'&&/^\/[a-z0-9][\w/-]*(?:\?variant=\d+)?$/i.test(i.url||''))h.replaceChildren(cartLink(title,i.url));
   content.append(node('span',tag,'uc-kind'),h);
   const label=i.option||i.variant_title;
   if(label&&!/^(default title|default|mặc định)$/i.test(label)&&!title.includes(label))content.append(node('small',label));
   if(kind==='offer')price.append(node('del',vnd(i.listed)));
   if(kind==='retail'&&+i.total_discount>0&&+i.line_price_original>amount)price.append(node('del',vnd(+i.line_price_original)));
   if(kind==='win'&&i.price>amount)content.append(node('small',t('Đã trừ cọc ','Deposit deducted ')+vnd(i.price-amount),'save'));
   price.append(node('span',vnd(amount)));
   r.append(choice||node('span'),holder,content,price);list.append(r);
   return content
  }
  function deadlineLine(n){
   const small=node('small',t('Hạn thanh toán ','Pay by ')+vnDate(n)+t(' (giờ VN)',' (VN time)'));
   if(n-now()<1800)small.className='warn';return small
  }
  for(const i of deals){
   const content=row('offer',i,i.price,labels.accepted,pick(i,'offer'));
   content.append(i.manual?node('small',messages.manual):deadlineLine(i.expires));
   if(lineMap.has(i))content.append(separate(lineMap.get(i)))
  }
  for(const w of active){
   const content=row('win',w,priceOf(w),t('Thắng đấu giá','Auction win'),pick(w,'win'));
   if(eligible(w)){
    content.append(deadlineLine(end(w)));
    if(lineMap.has(w))content.append(separate(lineMap.get(w)))
   }else if(w.checkoutStatus==='pending'&&end(w)>now()&&!w.paused){
    content.append(node('small',t('Đã có đơn · Chờ thanh toán','Order created · Payment pending')),deadlineLine(end(w)));
    if(!w.checkoutGroup||w.checkoutGroup===w.id)content.append(btn(t('Mở lại đơn thanh toán','Resume payment'),()=>resume(w,status),'link'))
   }else content.append(node('small',end(w)<=now()?labels.expired:error.review))
  }
  const retailBoxes=new Map();
  const pickAll=btn('',()=>{
   const pick=!retail.every(picked);
   for(const r of retail)if(r.canSave)pickedRetail.set(vid(r.l),pick);
   consent.checked=false;status.textContent='';update()
  },'link uc-select-all');
  if(retail.filter(r=>r.canSave).length>1)head.append(pickAll);
  for(const r of retail){
   const l=r.l,qty=Number(l.quantity),choose=node('input');
   choose.type='checkbox';choose.checked=picked(r);choose.disabled=!r.canSave;
   choose.setAttribute('aria-label',t('Chọn ','Select ')+[l.title||l.product_name||l.sku,l.variant_title&&l.variant_title!=='Default Title'?l.variant_title:''].filter(Boolean).join(' · '));
   choose.onchange=()=>{
    pickedRetail.set(vid(l),choose.checked);consent.checked=false;status.textContent='';update()
   };
   retailBoxes.set(r,choose);
   const content=row('retail',l,lineAmount(l),t('Mua ngay','Buy now'),choose);
   const controls=node('div',null,'uc-controls'),qtyBox=node('div',null,'uc-qty');
   const edit=q=>r.line?editCart(state,r.line,q,status,r.saved):editSaved(state,r,q,status);
   const less=btn('−',()=>edit(qty-1)),more=btn('+',()=>edit(qty+1));
   less.disabled=qty===1;more.disabled=qty>=9999;
   less.setAttribute('aria-label',t('Giảm số lượng','Decrease quantity'));more.setAttribute('aria-label',t('Tăng số lượng','Increase quantity'));
   qtyBox.append(less,node('span',String(qty)),more);
   controls.append(qtyBox,btn(t('Xóa','Remove'),()=>edit(0),'link danger'));
   content.append(controls);
   if(!r.line)content.append(node('small',t('Đã lưu trong giỏ · Giá sẽ được kiểm tra lại','Saved in cart · Price will be checked again'),'uc-saved'))
  }
  for(const r of pending){
   const content=row('blocked',{title:t('Món cần kiểm tra','Item needs review')},lineAmount(r.l),t('Chưa tính vào tổng','Excluded'));
   content.append(node('small',t('Dòng này không khớp với lượt thanh toán hiện tại.','This line does not match the current checkout.')),separate(r))
  }
  const units=retail.reduce((n,r)=>n+Number(r.l.quantity),0);
  const available=units+deals.length+active.length;
  for(const badge of document.querySelectorAll('.s-bag .count_item_pr'))badge.textContent=String(available);
  counter.textContent=available?' '+t(available+' món',available+(available===1?' item':' items')):'';
  area.replaceChildren(head);
  if(buyNow&&!direct){
   const review=node('p',t('Không thể chọn riêng sản phẩm Mua ngay. Hãy kiểm tra các món đã chọn và số lượng trước khi thanh toán.',
    'Could not select the Buy now item on its own. Review the selected items and quantities before checkout.'),'uc-warning');
   review.setAttribute('role','alert');area.append(review)
  }
  if(!list.childElementCount&&!state.more){
   area.append(node('p',t('Giỏ hàng của bạn đang trống.','Your cart is empty.'),'empty'),foot());return
  }
  if(choices.length>1)list.prepend(node('p',t('Mỗi lần thanh toán áp dụng một giá chốt. Các thẻ còn lại vẫn ở đây đến hạn.','One agreed price per checkout. Other offers stay here until their deadlines.'),'note'));
  status.setAttribute('role','status');total.setAttribute('aria-live','polite');
  tally.append(node('span',t('Tiền hàng','Subtotal')),total);
  const count=node('span'),laterNote=node('small',null,'uc-later');
  summary.append(count,save,laterNote);
  box.append(node('h2',t('Đơn của bạn','Your order')),summary,tally,
   node('small',t('Chọn Keep Stack miễn phí hoặc xem phí giao hàng ở bước tiếp theo.','Choose free Keep Stack or check shipping at checkout.')),warning,termsLine,go,status);
  if(direct){
   // Keep the summary immediately after the requested row on narrow screens.
   const first=node('div',null,'uc-items');
   first.append((target?retailBoxes.get(target):checks.get(agreed)).closest('article'));
   body.classList.add('uc-fast');body.append(first,box);
   if(list.childElementCount)body.append(list)
  }else body.append(list,box);
  area.append(body,foot());
  function selection(){
   const offer=choices.find(d=>d.id===selectedOffer);
   const selected=active.filter(w=>eligible(w)&&pickedWins.has(w.id));
   const buy=retail.filter(picked),buyUnits=buy.reduce((n,r)=>n+Number(r.l.quantity),0);
   const sum=buy.reduce((n,r)=>n+lineAmount(r.l),0)+selected.reduce((n,w)=>n+priceOf(w),0)+(offer?.price||0);
   return {offer,selected,sum,buy,later:units-buyUnits,quantity:buyUnits+selected.length+(offer?1:0)}
  }
  function update(){
   const {offer,selected,sum,quantity,buy,later}=selection();
   const promo=promoOn(buy);
   for(const [r,el] of retailBoxes){
    el.checked=picked(r);el.closest('article').classList.toggle('uc-unpicked',!el.checked)
   }
   pickAll.textContent=retail.every(picked)?t('Bỏ chọn tất cả','Deselect all'):t('Chọn tất cả','Select all');
   pickAll.setAttribute('aria-label',pickAll.textContent+t(' món Mua ngay',' Buy now items'));
   laterNote.textContent=later?t(later+' món chưa chọn vẫn ở trong giỏ.','Unselected items stay in your cart ('+later+').'):'';
   laterNote.hidden=!later;
   for(const [i,el] of checks){
    el.checked=i===offer||selected.includes(i);
    if(i.state==='accepted')el.disabled=!!(i.manual||nativeDeals.length)
   }
   let reason='';
   if(state.more)reason=t('Còn thẻ chưa hiển thị. Mở Trả giá của tôi để kiểm tra.','There are more agreed items. Check My offers.');
   else if(pending.size||nativeDeals.some(d=>d!==offer)||nativeWins.some(w=>!selected.includes(w)))reason=t('Tách dòng chưa khớp trước khi thanh toán.','Separate the unmatched line before checking out.');
   else if(selected.length>20)reason=t('Chọn tối đa 20 món thắng mỗi lần.','Select up to 20 wins at a time.');
   else if(promo&&(offer||selected.length))reason=t('Ưu đãi Mua ngay không cộng dồn. Bỏ tích món đang giảm giá hoặc thanh toán riêng món đó.','Discounts cannot be combined. Deselect sale items or check them out separately.');
   warning.textContent=reason;
   if(!reason&&promo&&(choices.length||active.some(eligible)))warning.textContent=t('Các món đang giảm giá cần thanh toán riêng. Thẻ chưa chọn vẫn nằm trong giỏ.','Sale items need a separate checkout. Unselected cards will stay in your cart.');
   count.textContent=t('Đã chọn '+quantity+' món',quantity+' selected');
   total.textContent=vnd(sum);save.textContent=offer?t('Tiết kiệm ','You save ')+vnd(offer.listed-offer.price):'';
   go.disabled=!!reason||!quantity||!Number.isSafeInteger(sum)||sum<=0;
   termsLine.hidden=!quantity;go.hidden=!quantity&&!reason&&!retail.length;
   return !go.disabled
  }
  async function submit(){
   if(current!==state||acting||opened||!update())return;
   if(!consent.checked){consent.reportValidity();consent.focus();return}
   const {offer,selected,sum,buy}=selection();
   state.touched=false;
   await act(async signal=>{
    await confirmCart(state.cart,signal);
    const cart=await prepareRetail(state,retail,buy,signal);
    const products=buy.map(r=>r.line?r.l:cart.items.find(l=>vid(l)===vid(r.l)));
    if(products.some(l=>!l))fail('changed');
    if(!offer&&!selected.length){
     if(cart.items.length!==products.length||+cart.total_price!==sum)fail('changed');
     const basket=await post('offers',{op:'basket',proof:await proofForAccount(signal)},signal);
     if(!Array.isArray(basket.items)||basket.more!==false||basket.items.some(i=>products.some(p=>String(p.variant_id)===String(i.variant))))fail('changed');
     await confirmCart(cart,signal);
     location.assign('/checkout');return
    }
    let deal=null,coupon=null;
    if(offer){
     if(expired(offer))fail('expired');
     const d=await post('offers',{op:'pay',id:offer.id,rev:offer.rev,proof:await proofForAccount(signal)},signal);
     if(!Number.isSafeInteger(d.now))fail('verify');
     epoch=d.now;at=performance.now();checkAgreed(offer,d.offer);
     if(d.manual||d.offer.manual)fail('manual');
     if(!validCode(d.coupon))fail('changed');
     if(d.mixed!==true&&(products.length||selected.length))fail('cart');
     deal=d.offer;coupon=d.coupon
    }
    const recheck=await prepareCombined({wins:selected,deal,retail:products,signal});
    if(signal.aborted||document.hidden||!host.isConnected)fail('verify');
    if(!deal){
     await recheck();if(signal.aborted||document.hidden)fail('verify');
     location.assign('/checkout');return
    }
    status.textContent=t('Đang áp giá đã chốt…','Applying the agreed price…');
    const deadline=Math.min(deal.expires,recheck.expires,...selected.map(end));
    await discountedCheckout({coupon,deal,expected:sum,recheck,signal,deadline,lineCount:1+selected.length+products.length,closed:()=>{
     opened=false;
     if(!document.hidden)refresh(true)
    }});
    opened=true
   },status);
   if(state.touched&&status.textContent&&!opened&&state===current){
    const message=status.textContent;
    await refresh(true);
    const fresh=area.querySelector('.uc-status');
    if(fresh)fresh.textContent=message
   }
  }
  update()
 }
 root.prepend(area);
 addEventListener('pagehide',reset);
 addEventListener('pageshow',e=>{if(e.persisted)refresh(true)});
 document.addEventListener('visibilitychange',()=>{
  if(opened||acting)return;
  if(document.hidden){clearTimeout(next);loading?.abort();loading=null}
  else refresh(true)
 });
 refresh()
}
if(account&&logged&&host.dataset.basket==='1')mountBasket();
else if(account&&logged)accountButton();
else if(!account)productButton()
})();
