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
 path.setAttribute('d',d[tag]);svg.append(path);return svg
}
function photo(src){
 try{
  const url=new URL(src,location.href);
  if(url.protocol!=='https:'||url.username||url.password||!(url.origin===location.origin||/^(?:[a-z0-9-]+\.)*(?:dktcdn\.net|bizweb\.vn|mysapo\.net)$/.test(url.hostname)))return;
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
  if(op==='create'&&['disabled','duplicate'].includes(e.message)){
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
  details.prepend(node('b',t('Giỏ hàng đã chốt','Agreed-price basket'),'brand'));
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
 const note=op==='accept'?(inbox?t('Khách có 12 giờ để thanh toán sau khi bạn chốt giá.','The buyer will have 12 hours to pay.'):t('Bạn có 12 giờ để thanh toán. Sau khi xác minh mã, SCM sẽ thêm 1 sản phẩm vào giỏ trống. Bạn tự xác nhận đặt hàng.','You have 12 hours to pay. Once your code is verified, we’ll add one item to an empty cart. You place the order yourself.')):t('Đề nghị này sẽ kết thúc ngay khi bạn xác nhận.','Declining ends this negotiation.');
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
  el.append(node('small',i.manual?t('SCM đang chuẩn bị mã riêng. Vui lòng chờ mã trước khi đặt hàng.','SCM is preparing your code. Wait for it before ordering.'):
   t('Bấm Thanh toán để thêm 1 sản phẩm vào giỏ trống. Giá chốt chỉ áp dụng khi bạn nhập mã riêng ở bước thanh toán Sapo.','Tap Checkout to add one item to an empty cart. Enter your personal code at Sapo checkout to get the agreed price.')))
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
const cartError=t('Hãy để giỏ trống hoặc chỉ giữ 1 món đúng phân loại. Gỡ ưu đãi khác rồi quay lại Trả giá của tôi.','Use an empty cart or keep one of this exact item. Remove other discounts, then return to My offers.');
const verifyCart=t('Chưa xác nhận được giỏ hàng. Kiểm tra giỏ trước khi tiếp tục.','Could not verify the cart. Check your cart before continuing.');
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
async function cart(i,signal,canAdd){
 const config={credentials:'same-origin',signal,cache:'no-store',referrerPolicy:'no-referrer',redirect:'error'};
 const check=async()=>{
  const res=await fetch('/cart.js',config);
  if(!res.ok)fail('verify');
  const c=await res.json();
  const discounted=x=>['total_discount','total_discounts','discount_amount'].some(k=>x[k]!=null&&![0,'0'].includes(x[k]))||
   ['discounts','discount_codes','discount_allocations','cart_level_discount_applications','gift_cards','applied_gift_cards','gifts','gift_items'].some(k=>x[k]!=null&&(!Array.isArray(x[k])||x[k].length))||
   x.discount_code||x.gift_card||x.is_gift;
  if(!c||discounted(c)||c.currency&&c.currency!=='VND')fail('cart');
  if((c.items==null||Array.isArray(c.items)&&!c.items.length)&&[0,'0'].includes(c.item_count)&&[0,'0'].includes(c.total_price))return false;
  if(!Array.isArray(c.items)||c.items.length!==1||![1,'1'].includes(c.item_count)||!c.items[0])fail('cart');
  const l=c.items[0];
  if(String(l.variant_id)!==String(i.variant)||l.product_id!=null&&String(l.product_id)!==String(i.product)||Number(l.quantity)!==1||l.requires_shipping===false||
     discounted(l)||Object.keys(l.properties||{}).length||Number(c.total_price)!==i.listed||
     [c.original_total_price,l.original_price,l.original_line_price,l.line_price,l.price,l.final_price,l.final_line_price].some(x=>x!=null&&Number(x)!==i.listed))fail('cart');
  return true
 };
 if(expired(i))fail('expired');
 await proofForAccount(signal);
 const existing=await check();
 if(!existing){
  if(!canAdd)fail('verify');
  if(expired(i)||signal.aborted)fail('expired');
  const res=await fetch('/cart/add.js',{...config,method:'POST',body:new URLSearchParams({quantity:'1',variantId:i.variant})});
  if(!res.ok||!await check())fail('verify')
 }
 if(expired(i)||signal.aborted)fail('expired');
 return !existing
}
function verifiedCart(i,signal,canAdd){
 if(navigator.locks)return navigator.locks.request('scm-win-checkout',{ifAvailable:true},lock=>lock?cart(i,signal,canAdd):fail('cart'));
 return cart(i,signal,canAdd)
}
function pay(i,previousCode=null){
 if(inbox||owner||i.state!=='accepted'||busy)return;
 if(expired(i))return load(false);
 if(!dialog.open)show(t('Thanh toán giá đã chốt','Checkout at agreed price'));
 // Continue rechecks server state with the latest revision. It never adds again.
 const prepare=previousCode===null;
 run('pay',{id:i.id,rev:i.rev},async(d,signal)=>{
  const row=d.offer;
  checkAgreed(i,row);
  show(t('Thanh toán giá đã chốt','Checkout at agreed price'));
  const back=btn(t('Quay lại','Back'),()=>load(false));
  content.append(summary(row));
  if(d.manual||row.manual){
   const a=node('a',t('Nhắn SCM','Message SCM'),'action main');
   a.href='https://m.me/scmhobbystore';a.target='_blank';a.rel='noopener noreferrer';
   content.append(node('p',t('SCM sẽ chuẩn bị mã ưu đãi. Bạn có thể nhắn shop hoặc trở lại đây để kiểm tra. Chưa đặt hàng theo giá niêm yết.','SCM will prepare your code. Message us or check back here. Do not order at the listed price.'),'note'),buttons(back,a));
   const update=count(row,content,()=>{});timer=setInterval(update,1000);return
  }
  if(!validCode(d.coupon)||!prepare&&(d.coupon!==previousCode||i.rev!==row.rev))fail('changed');
  notice.textContent=t('Đang kiểm tra giỏ hàng…','Checking cart…');
  let added;
  try{
   added=await verifiedCart(row,signal,prepare)
  }catch(e){
   if(!dialog.open||signal.aborted)return fail('service');
   if(e.message==='session'||e.message==='expired')throw e;
   const a=node('a',t('Xem giỏ hàng','View cart'),'action main');a.href='/cart';
   notice.textContent='';
   content.append(node('p',e.message==='cart'?cartError:verifyCart,'note'),buttons(back,a));
   return
  }
  if(signal.aborted||!dialog.open||expired(row))fail('expired');
  if(!prepare){location.assign('/checkout');return}
  notice.textContent='';
  content.append(node('p',added?t('Đã thêm 1 sản phẩm vào giỏ.','Added one item to your cart.'):t('Đã có đúng 1 sản phẩm trong giỏ.','One matching item is already in your cart.'),'save'));
  const {coupon,copy,code}=codeRow(d.coupon);
  const go=btn(t('Tiếp tục thanh toán','Continue to checkout'),()=>pay(row,d.coupon),'main');
  content.append(node('b',t('1. Sao chép mã riêng của bạn','1. Copy your personal code')),coupon,
   node('small',t('Mã dùng một lần. Không chia sẻ hoặc cộng dồn với ưu đãi khác.','One use only. Do not share or combine with other discounts.')),
   node('b',t('2. Tại Sapo, dán mã vào ô Mã giảm giá rồi bấm Áp dụng','2. Paste the code at Sapo checkout and tap Apply')),
   node('p',t('Kiểm tra tiền hàng sau giảm đúng ','Check that the item subtotal after discount is ')+vnd(row.price)+t(' trước khi đặt hàng. Phí giao hàng tính riêng. Chuyển khoản QR trong 15 phút từ khi đặt đơn và trước khi giá hết hạn.',' before ordering. Shipping is extra. Pay via QR within 15 minutes of placing your order and before the price expires.'),'note'));
  const update=count(row,content,()=>{go.disabled=copy.disabled=true;code.textContent='—'});timer=setInterval(update,1000);
  content.append(buttons(back,go))
 })
}
function launch(){
 if(!logged)return;
 if(location.hash==='#scm-offers-settings')load(true,false,'settings');
 // Mail and account notices can also refer to a declined or expired offer.
 else if(location.hash==='#scm-offers-inbox'||location.hash==='#scm-offers')
  load(location.hash==='#scm-offers-inbox',false,'all')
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
  // Only add this shortcut alongside the server-authorized owner link.
  const ownerItem=node('li'),link=node('a');
  link.href='#scm-offers-inbox';link.onclick=e=>{e.preventDefault();load(true)};
  link.append(icon('tag'),node('span',incoming),icon('next'));ownerItem.append(link);
  const refresh=()=>{
   if(staff.querySelector('a[href="/grading?manage=1"]')){if(!ownerItem.isConnected)staff.prepend(ownerItem)}
   else ownerItem.remove()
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
 let allowed=false,request,checked=0;
 cta.hidden=hint.hidden=true;
 wrapper.append(cta,hint);
 if(logged)wrapper.append(btn(mine,()=>load(false,false,used.size?'all':'open'),'link'));
 root.prepend(wrapper);
 function adjust(){
  const v=currentVariant();
  const taken=hasOffered(v);
  hint.hidden=!allowed||!!v&&!v.ok;
  cta.hidden=hint.hidden||taken;
  hint.textContent=taken?error.duplicate:limitNote;
  wrapper.hidden=cta.hidden&&!logged;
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
  request?.abort();allowed=false;adjust();
  if(!check)return;
  const pending=request=new AbortController(),timeout=setTimeout(()=>pending.abort(),10000);
  try{
   const r=await fetch(uri+'offers/availability?product='+product,{cache:'no-store',credentials:'omit',
    redirect:'error',referrerPolicy:'no-referrer',signal:pending.signal});
   if(!r.ok)return;
   const result=await r.json();
   if(request!==pending||pending.signal.aborted||result?.enabled!==true)return;
   allowed=true;adjust()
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
function mountBasket(){
 // An account-bound view of commitments, including offers accepted by the
 // shop while this shopper was offline. Viewing it never mutates /cart.js.
 const area=node('section');area.hidden=true;
 area.style.cssText='max-width:1080px;margin:12px auto;overflow-wrap:anywhere';
 root.prepend(area);
 let request,interval;
 const reset=()=>{
  request?.abort();clearInterval(interval);area.hidden=true;area.replaceChildren()
 };
 async function refresh(){
  reset();
  if(document.hidden||dialog.open)return;
  request=new AbortController();
  const {signal}=request,timeout=setTimeout(()=>request?.signal===signal&&request.abort(),15000);
  try{
   const result=await post('offers',{op:'basket',proof:await proofForAccount(signal)},signal);
   if(signal.aborted||document.hidden||dialog.open||!Array.isArray(result.items)||!Number.isSafeInteger(result.now))return;
   epoch=result.now;at=performance.now();
   const ticks=[],grid=node('div',null,'grid');
   for(const row of result.items){
    if(row?.state!=='accepted'||expired(row))continue;
    checkAgreed(row,row);
    grid.append(card(row,ticks))
   }
   if(!grid.children.length)return;
   area.append(node('h2',t('Thẻ đã chốt giá','Accepted offers')),
    node('p',t('Mỗi thẻ thanh toán riêng. Giỏ Sapo hiển thị giá niêm yết cho đến khi bạn áp dụng mã riêng.','Check out each card separately. Sapo shows the list price until you apply your code.'),'note'),grid);
   if(result.more){
    const link=node('a',mine,'action');link.href='/account#scm-offers';area.append(link)
   }
   area.hidden=false;
   interval=setInterval(()=>{if(ticks.some(tick=>!tick()))refresh()},1000)
  }catch{if(!signal.aborted)reset()}finally{clearTimeout(timeout)}
 }
 dialog.addEventListener('close',refresh);
 addEventListener('pagehide',reset);
 addEventListener('pageshow',e=>{if(e.persisted)refresh()});
 document.addEventListener('visibilitychange',()=>document.hidden?reset():refresh());
 refresh()
}
if(account&&logged&&host.dataset.basket==='1')mountBasket();
else if(account&&logged)accountButton();
else if(!account)productButton()
})();
