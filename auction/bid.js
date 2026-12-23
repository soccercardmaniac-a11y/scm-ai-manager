(()=>{
'use strict';
const root=document.getElementById('scm-live');
const pick=id=>document.getElementById('sl-'+id);
const wallet=pick('legacy'),lots=pick('lots'),modal=pick('modal'),body=pick('body'),notice=pick('notice');
const api='https://scm-ai-manager.onrender.com/scm/auction/v1';
const vnd=n=>Number(n).toLocaleString('vi-VN')+'₫';
const when=t=>new Date(t*1000).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',dateStyle:'short',timeStyle:'medium'});

const bannedText='Quyền đấu giá của tài khoản đã bị khóa vĩnh viễn do không thanh toán đúng hạn. Liên hệ SCM nếu cần đối soát.';
const msg={
 auction_banned:bannedText,
 terms:'Điều kiện tham gia đã cập nhật. Hãy tải lại trang trước khi đặt giá.',
 review:'SCM đang đối soát phiên này. Vui lòng thử lại sau.',
 email_required:'Bổ sung email liên hệ trước khi đặt giá.',
 email_invalid:'Nhập địa chỉ email hợp lệ, ví dụ ban@example.com.',
 email_unavailable:'SCM chưa kiểm tra được email của bạn. Vui lòng thử lại.',
 phone_required:'Hãy bổ sung số điện thoại trước khi đặt giá.',
 sms_unavailable:'Chưa gửi được mã. Vui lòng thử lại sau.',
 phone_invalid:'Nhập số di động Việt Nam bắt đầu bằng 0 hoặc +84.',
 phone_expired:'Yêu cầu đã hết hạn. Hãy gửi yêu cầu xác minh mới.',
 phone_attempts:'Bạn đã nhập sai quá nhiều lần. Hãy yêu cầu mã mới.',
 phone_in_use:'Số điện thoại này đã được sử dụng. Hãy kiểm tra lại hoặc liên hệ SCM.',
 phone_code:'Mã chưa đúng. Hãy nhập lại 6 số bạn đã nhận.',
 phone_wait:'Chưa thể gửi mã mới. Hãy đợi một chút rồi kiểm tra trạng thái.',
 session:'Phiên đăng nhập đã hết. Vui lòng tải lại trang.',
 account:'Vui lòng đăng nhập lại để tiếp tục.',
 offline:'SCM đang tạm dừng nhận giá.',
 slow:'Bạn thao tác quá nhanh. Hãy đợi một phút.',
 funds:'Số dư khả dụng không đủ.',
 price:'Giá vừa thay đổi. Hãy xem lại giá mới trước khi xác nhận.',
 closed:'Phiên đã kết thúc hoặc chưa mở.',
 owner_bid:'Cửa hàng không được đặt giá.',
 invalid:'Kiểm tra lại thông tin vừa nhập.',
 pending:'Bạn đã có một yêu cầu chờ xử lý.',
 duplicate:'Yêu cầu đã được xử lý. Hãy cập nhật để xem kết quả.',
 retry:'Hãy kiểm tra kết quả trước khi thử lại.',
 service:'Vui lòng thử lại sau ít phút.'
};
let state=null,busy=false,proof=null,last=0,reading=false,operation=null,refreshing=null;
const account=pick('proof')?.content.textContent.trim().split('.')[0];
const logged=!!account;

let offset=0;
const clock=()=>Math.floor((Date.now()+offset)/1000);
pick('proof')?.remove();
const deskPath='/dau-gia?quan-tri=1',partnerPath='/dau-gia?doi-tac=1'+(new URLSearchParams(location.search).get('kho')==='1'?'&kho=1':'');
function make(tag,text,cls){const el=document.createElement(tag);if(text!==undefined)el.textContent=text;if(cls)el.className=cls;return el}
const p=t=>make('p',t);
function button(label,action,cls='sl-btn'){let b=make('button',label,cls);b.type='button';b.addEventListener('click',action);return b}
function pair(a,b){const el=make('div',undefined,'sl-pair');el.append(make('span',a),make('strong',b));return el}
function show(title,...children){pick('dialog-title').textContent=title;pick('error').textContent='';body.replaceChildren(...children);if(!modal.open)modal.showModal();modal.scrollTop=0}
async function ticket(force=false){
 if(!logged)return '';
 if(!force&&proof&&Date.now()-last<45000)return proof;
 if(refreshing)return refreshing;
 refreshing=freshTicket();
 try{return await refreshing}finally{refreshing=null}
}
async function freshTicket(){
 const started=Date.now(),control=new AbortController(),timer=setTimeout(()=>control.abort(),26000);
 const flags={cache:'no-store',redirect:'error',referrerPolicy:'no-referrer',signal:control.signal};
 try{
  const response=await fetch(api,{...flags,method:'POST',credentials:'omit',headers:{'content-type':'application/json'},body:JSON.stringify({op:'challenge'})});
  if(!response.ok)throw Error('service');
  const {challenge,pages}=await response.json();
  if(!/^[a-f0-9]{48}$/.test(challenge)||!Array.isArray(pages)||pages.length!==2||!pages.every(n=>Number.isInteger(n)&&n>=100000000&&n<900000000))throw Error('service');
  const responses=await Promise.all(pages.map(async n=>{
   const r=await fetch('/dau-gia?page='+n,{...flags,credentials:'same-origin'});
   if(!r.ok)throw Error('service');
   const signed=(await r.text()).match(/<template id="sl-proof">([0-9]+\.[0-9]+\.[a-f0-9]{64})<\/template>/i)?.[1];
   if(!signed||signed.split('.')[0]!==account||signed.split('.')[1]!==String(n)){
    proof=null;throw Error('session')
   }
   return signed
  }));
  proof={challenge,responses};last=started;return proof
 }finally{clearTimeout(timer)}
}
async function ask(op='view',data={},renew=false){
 const payload={...data,op,proof:await ticket(renew)};
 const control=new AbortController();const timer=setTimeout(()=>control.abort(),op==='phoneRequest'?50000:27000);
 try{
  const result=await fetch(api,{method:'POST',credentials:'omit',cache:'no-store',referrerPolicy:'no-referrer',redirect:'error',headers:{'content-type':'application/json'},body:JSON.stringify(payload),signal:control.signal});
  const next=await result.json();
  if(next.error==='session'&&logged&&!renew)return await ask(op,data,true);
  if(!result.ok||next.error)throw Error(next.error||'service');
  if(logged&&!next.verified)throw Error('session');
  return next
 }finally{clearTimeout(timer)}
}
function history(){
 const rows=state.wallet.history||[];
 const list=rows.map(r=>pair(r.name+(r.lot?' · '+r.lot:'')+' · '+when(r.at),r.amount?(r.amount>0?'+':'')+vnd(r.amount):r.held<0?vnd(-r.held)+' từ cọc':r.pending<0?vnd(-r.pending):'Đã ghi nhận'));
 for(const w of state.wallet.pending||[])list.unshift(button('Hủy yêu cầu rút '+vnd(w.amount),()=>submit('revoke',{reference:w.id}),'sl-link'));
 show('Lịch sử số dư cũ',...(list.length?list:[p('Bạn chưa có giao dịch nào.')]))
}
function withdraw(){
 const input=make('input');input.type='number';input.inputMode='numeric';input.required=true;input.min=1;input.max=state.wallet.free;input.value=Math.min(20000,state.wallet.free);input.setAttribute('aria-label','Số tiền rút');
 show('Yêu cầu rút tiền',pair('Khả dụng',vnd(state.wallet.free)),p('Số tiền muốn rút (đồng)'),input,p('Khoản này sẽ được giữ lại đến khi SCM đối soát. SCM sẽ liên hệ trực tiếp để xác nhận thông tin nhận tiền.'),button('Gửi yêu cầu rút',()=>{if(input.reportValidity())submit('withdraw',{amount:Number(input.value)})}))
}
const labelOf=i=>i.practice?i.title.replace(/^\[Thử (?:2 phút|đến hết ngày)\] /,''):(i.title||'Sản phẩm đấu giá');
let selectedPhoto=0;
function galleryFor(item,path){
 const pics=item.photos?.length?item.photos:[item.image];
 const gallery=make('div',undefined,'sl-gallery');
 let index=direct&&pics[selectedPhoto]?selectedPhoto:0;
 const enlarge=path?link('',path,'sl-photo'):button('',()=>zoom(index),'sl-photo');
 const image=make('img');image.alt=labelOf(item);image.loading=direct?'eager':'lazy';image.src=pics[index];image.decoding='async';
 enlarge.setAttribute('aria-label',(path?'Xem chi tiết ':'Xem ảnh lớn của ')+labelOf(item));
 enlarge.append(image,make('span',path?'Xem chi tiết →':pics.length>1?'Xem '+pics.length+' ảnh':'Phóng to'));
 const zoom=index=>{
  const large=make('img');large.src=pics[index];large.alt=labelOf(item);large.style.cssText='width:100%;max-height:64vh;object-fit:contain';
  const nav=make('div',undefined,'sl-head');
  if(pics.length>1)nav.append(button('‹ Trước',()=>zoom((index+pics.length-1)%pics.length),'sl-link'),p((index+1)+' / '+pics.length),button('Sau ›',()=>zoom((index+1)%pics.length),'sl-link'));
  show(labelOf(item),large,nav)
 };
 gallery.append(enlarge);
 if(pics.length>1){
  const thumbs=make('div',undefined,'sl-thumbs');
  pics.forEach((src,k)=>{
   const b=button('',()=>{
    if(!direct)return zoom(k);
    selectedPhoto=index=k;image.src=src;
    for(const child of thumbs.children)child.setAttribute('aria-pressed',String(child===b))
   },'sl-thumb'),img=make('img');
   if(direct)b.setAttribute('aria-pressed',String(k===index));
   img.loading='lazy';img.src=src;img.alt='Ảnh '+(k+1);b.append(img);thumbs.append(b)
  });
  gallery.append(thumbs)
 }
 return gallery
}
function recent(item){
 const rows=(item.recentBids||[]).map(b=>pair((b.mine?'Bạn':'Người tham gia')+' · '+when(b.at),vnd(b.price)));
 show('Lịch sử trả giá',p(labelOf(item)),...(rows.length?rows:[p('Chưa có lượt trả giá nào.')]),p('Giá công khai sau mỗi lượt gần đây. Mức tối đa của mỗi người được giữ kín.'))
}
async function management(partner=false){
 const seller=partner&&new URLSearchParams(location.search).has('uy-tin');
 const heading=seller?'Đánh giá người bán':partner?partnerPath.includes('&kho=1')?'Keep Stack':'Đối tác SCM':'Quản lý đấu giá';
 document.title=heading+' | SCM Hobby Store';
 const shell=make('div');shell.style.cssText='max-width:1280px;margin:auto;padding:16px 0';
 const back=make('a','← Đấu giá thẻ','sl-link');back.href='/dau-gia';
 const area=make('div');area.append(p('Đang tải…'));shell.append(back,make('h1',heading),area);
 root.querySelector('.sl-wrap').replaceChildren(shell);
 if(!logged&&!seller){
  const login=make('a','Đăng nhập SCM','sl-btn');login.href='/account/login?returnUrl='+encodeURIComponent(partner?partnerPath:deskPath);
  area.replaceChildren(p(partner?partnerPath.includes('&kho=1')?'Đăng nhập để xem Keep Stack và đánh giá đơn của bạn.':'Đăng nhập bằng tài khoản SCM để liên kết hoặc quản lý kho.':'Đăng nhập bằng tài khoản quản lý của cửa hàng.'),login);return
 }
 try{
  if(partner){
   const mod=await import('https://scm-ai-manager.onrender.com/scm/auction/partner.js?v=3');
   const host=make('div');
   root.querySelector('.sl-wrap').replaceChildren(host);
   return await mod.mount(host,force=>ticket(force))
  }
  const data=await ask('view',{desk:true});
  if(!data.manager){
   area.replaceChildren(p('Tài khoản này chưa được cấp quyền quản lý đấu giá.'));

   return
  }
  const mod=await import('https://scm-ai-manager.onrender.com/scm/auction/desk.js?v=11');
  const host=make('div');
  root.querySelector('.sl-wrap').replaceChildren(host);
  offset=data.now*1000-Date.now();
  await mod.mount(host,force=>ticket(force))
 }catch(e){
  const more=make('div');more.append(p(msg[e.message]||'Chưa tải được trang quản lý. Hãy kiểm tra kết nối rồi thử lại.'),button('Tải lại',()=>location.reload()));
  root.querySelector('.sl-wrap').replaceChildren(back,more)
 }
}
const cap=10000000000;
const steps=[
 [20000,1000],[100000,5000],[500000,10000],[2000000,20000],[5000000,50000],
 [10000000,100000],[20000000,200000],[50000000,500000],[100000000,1000000],[Infinity,2000000]
];
const stepFor=price=>steps.find(([limit])=>price<limit)[1];
function priceGuide(){
 const table=make('table'),head=table.createTHead().insertRow();
 head.append(make('th','Giá hiện tại'),make('th','Bước giá'));
 const rows=table.createTBody();
 steps.forEach(([limit,amount],i)=>{
  const label=(i?'Từ '+vnd(steps[i-1][0]):'')+(limit===Infinity?'':(i?' đến dưới ':'Dưới ')+vnd(limit));
  const row=rows.insertRow();row.append(make('td',label),make('td',vnd(amount)))
 });
 show('Bảng bước giá',p('Lượt đầu tối thiểu bằng giá khởi điểm. Với phiên khởi điểm 0₫, lượt đầu từ 1.000₫. Các lượt cạnh tranh tiếp theo cần đạt giá hiện tại cộng một bước.'),table,p('Bạn có thể nhập mức tối đa cao hơn bất kỳ, tính theo đồng. Nếu đang dẫn đầu, bạn có thể nâng mức tối đa mà giá công khai vẫn giữ nguyên.'))
}
function link(text,href,cls='sl-btn'){const a=make('a',text,cls);a.href=href;return a}
const en=new URLSearchParams(location.search).get('lang')==='en',home='/dau-gia'+(en?'?lang=en':'');
let tr=x=>x;
const verifyPath='/dau-gia?xac-minh=1'+(en?'&lang=en':'');
const verifyVisit=new URLSearchParams(location.search).get('xac-minh')==='1';
const sharePath=n=>'/dau-gia?page='+n+(en?'&lang=en':'');
const validCode=n=>Number.isInteger(n)&&n>10000&&n<100000000;
const pageNumber=new URLSearchParams(location.search).get('page');
const target=/^[1-9]\d{4,7}$/.test(pageNumber)?Number(pageNumber):0;
const direct=validCode(target);
const loginPath='/account/login?returnUrl='+(direct?encodeURIComponent(sharePath(target)):verifyVisit?encodeURIComponent(verifyPath):en?encodeURIComponent(home):home);
const login=label=>link(label,loginPath);
const contactOnly=()=>state?.phone?.mode==='contact';
const phoneOK=()=>state?.phone?.verified===true||contactOnly()&&state.phone.present===true;
const needsPhone=()=>phoneBlocked||!phoneOK();
const needsEmail=()=>state?.email?.present!==true;
const needsProfile=()=>needsPhone()||needsEmail();
const sale=i=>i.sale===true&&!i.practice;
const active=i=>sale(i)&&!i.paused&&i.status==='open'&&i.end>clock();
const payable=i=>sale(i)&&!i.paused&&i.winner&&i.status==='won'&&i.deadline>clock();
const owned=i=>sale(i)&&i.winner;
const watch=i=>sale(i)&&(i.myMax||i.winner);
const opened=i=>active(i)&&i.proxy&&i.deposit===0&&!i.readOnly&&i.next>=1&&i.next<=cap;
const allowed=i=>!stale()&&logged&&state?.verified&&state.live&&!state.manager&&!i.ownListing&&!state.auctionBanned&&!needsProfile()&&opened(i);
const timeValue=n=>String(n).padStart(2,'0');
function timeLeft(t){
 const s=Math.max(0,t-clock()),d=Math.floor(s/86400);
 return (d?d+' ngày ':'')+[Math.floor(s/3600)%24,Math.floor(s/60)%60,s%60].map(timeValue).join(':')
}
function timer(t){
 const el=make('time',timeLeft(t),'sl-time');el.dataset.until=t;
 el.dateTime=new Date(t*1000).toISOString();el.title=when(t);return el
}
function countdown(text,t){
 const el=make('div',text+' ','sl-count');el.append(timer(t));return el
}
let filter='all',renderKey='',readSequence=0,lastReload=0,editing=null,misses=0;
const stale=()=>misses>1;
function tick(){
 let expired=false;
 for(const el of root.querySelectorAll('time[data-until]')){
  const until=Number(el.dataset.until);
  el.classList.toggle('sl-soon',until-clock()<300);
  if(until<=clock()){
   if(el.textContent!==tr('Đã hết giờ'))expired=true;
   el.textContent='Đã hết giờ';
  }else el.textContent=timeLeft(until)
 }
 if(modal.open&&editing&&editing.end<=clock()){
  for(const b of body.querySelectorAll('button'))b.disabled=true;
  pick('error').textContent='Đã hết giờ đặt giá.'
 }
 if(expired&&state){render();syncPhone();if(!busy&&!reading)reload()}
}
function clearPersonal(){
 state=null;proof=null;last=0;misses=0;message('');renderKey='';readSequence++;
 phoneScreen='';phoneSignature='';phoneBlocked=false;
 for(const id of ['manager','badge','legacy','wins','phone'])pick(id).hidden=true;
 for(const id of ['badge','legacy','wins','lots','alerts','body','phone'])pick(id).replaceChildren();
 modal.close()
}

let verifyStart=verifyVisit,phoneScreen='',phoneSignature='',phoneBlocked=false;
const phonePolling=()=>modal.open&&['queued','sent'].includes(phoneScreen);
function phoneStage(){
 if(!logged||!state||state.manager)return '';
 const pending=state.phone?.pending;
 // A short-lived code already issued to this member takes priority.
 if(!contactOnly()&&needsPhone()&&pending?.stage==='sent'&&pending.expires>clock())return 'sent';
 if(needsEmail())return state.email?.source==='missing'?'email':'unavailable';
 if(!state.phone)return 'unavailable';
 if(!needsPhone())return 'complete';
 if(contactOnly())return 'contact';
 if(!pending)return 'request';
 if(!Number.isFinite(pending.expires)||pending.expires<=clock())return 'expired';
 return pending.stage==='sent'?'sent':'queued'
}
function phoneKey(){
 const phone=state?.phone,q=phone?.pending;
 return [phoneStage(),phone?.mode,phone?.masked,phone?.verified,q?.id,q?.expires,q?.masked,state?.email?.present,state?.email?.masked].join('|')
}
function maskedPhone(){
 const phone=state.phone;
 const raw=!needsPhone()?phone?.masked:phone?.pending?.masked;
 const tail=String(raw||'').match(/\d{3}$/);
 return tail?'•••'+tail[0]:''
}
function emailLabel(){
 const mask=state.email?.masked;
 return /^.\u2022{3}@.\u2022{3}\.[a-z0-9-]{2,63}$/i.test(mask)?'Email '+mask:'Email đã cập nhật'
}
function phonePanel(){
 const panel=pick('phone'),stage=phoneStage();
 panel.replaceChildren();
 panel.hidden=true;
 if(state.manager){
  if(verifyVisit&&state.phoneMode!=='contact'){
   panel.hidden=false;
   panel.append(make('h2','Xác minh số điện thoại của khách'),link('Xem yêu cầu xác minh',deskPath+'&muc=xac-minh'))
  }
  return
 }
 if(!logged){
  if(!verifyVisit)return;
  panel.hidden=false;panel.append(make('h2','Thông tin liên hệ đấu giá'),p('Cần có email và số điện thoại trước khi đặt giá.'),login('Đăng nhập để cập nhật'));return
 }
 if(state.auctionBanned){panel.classList.remove('sl-verified');panel.hidden=false;panel.append(p(bannedText));return}
 if(!stage||stage==='complete')return;
 panel.hidden=false;
 const copy=make('div'),mask=maskedPhone();
 if(stage==='unavailable'){
  copy.append(make('h2','Kiểm tra thông tin liên hệ'),p(needsEmail()?msg.email_unavailable:msg.service));
  panel.append(copy,button('Kiểm tra lại',()=>reload(true)));return
 }
 if(stage==='email'){
  copy.append(make('h2','Bổ sung email liên hệ'),p(needsPhone()?'Cập nhật email và số điện thoại trước khi đặt giá.':'Đã có số điện thoại '+mask+'. Thêm email để đặt giá.'));
  panel.append(copy,button('Thêm email',()=>openPhone()));return
 }
 if(stage==='contact'){
  copy.append(make('h2','Bổ sung số điện thoại'),p(emailLabel()+'. Thêm số di động để SCM liên hệ khi bạn thắng.'));
  panel.append(copy,button('Thêm số điện thoại',()=>openPhone()));return
 }
 const sms=state.phone?.mode==='sms';
 const title=stage==='sent'?'Nhập mã xác minh '+mask:stage==='queued'?'Đang chờ mã xác minh '+mask:'Xác minh số điện thoại';
 const text=stage==='queued'?(sms?'SCM đang gửi mã qua SMS.':'SCM đã nhận yêu cầu. Nhân viên sẽ nhắn tin hoặc gọi cho bạn.'):
  stage==='sent'?'Mã có hiệu lực 5 phút từ lúc cấp.':stage==='expired'?msg.phone_expired:emailLabel()+'. Xác minh số điện thoại để đặt giá.';
 copy.append(make('h2',title),p(text));
 const action=stage==='sent'?'Nhập mã':stage==='queued'?'Xem yêu cầu':stage==='expired'?'Yêu cầu mã mới':'Xác minh ngay';
 panel.append(copy,button(action,()=>openPhone()))
}
function syncPhone(){
 if(!phoneScreen||!modal.open||busy)return;
 if(phoneStage()==='complete'||(phonePolling()&&phoneSignature!==phoneKey()))openPhone()
}
function emailForm(){
 const form=make('form',undefined,'sl-phone-form'),input=make('input');
 const label=make('label','Email liên hệ đấu giá'),save=make('button',needsPhone()?'Lưu và tiếp tục':'Lưu email','sl-btn');
 input.id='sl-email';label.htmlFor=input.id;
 input.type='email';input.inputMode='email';input.autocomplete='email';input.spellcheck=false;
 input.required=true;input.maxLength=254;input.placeholder='ban@example.com';
 input.setAttribute('aria-describedby','sl-email-help sl-error');
 input.addEventListener('input',()=>{pick('error').textContent=''});
 const help=make('p','SCM chỉ lưu địa chỉ này để liên hệ về các phiên đấu giá. Email đăng nhập của bạn vẫn giữ nguyên.','sl-consent');
 help.id='sl-email-help';save.type='submit';form.noValidate=true;
 form.append(label,input,help,save);
 form.onsubmit=e=>{
  e.preventDefault();
  const email=input.value.trim();
  if(!input.validity.valid||!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)){
   pick('error').textContent=msg.email_invalid;input.focus();return
  }
  profileAction('emailSave',{email})
 };
 show('Bổ sung email',p(needsPhone()?'Sau khi lưu email, bạn cần hoàn tất thông tin số điện thoại.':'Thêm email để hoàn tất thông tin đấu giá.'),form);
 input.focus({preventScroll:true})
}
function openPhone(edit=false){
 if(!logged||!state||state.manager||busy)return;
 const stage=phoneStage();
 if(!stage){modal.close();return}
 editing=null;
 phoneScreen=edit&&['queued','sent','expired'].includes(stage)?'edit':stage;
 phoneSignature=phoneKey();
 const q=state.phone?.pending,sms=state.phone?.mode==='sms',mask=maskedPhone();
 const secondary=(label,fn)=>button(label,fn,'sl-link sl-phone-action');
 const refresh=()=>secondary('Kiểm tra trạng thái',()=>reload(true));
 const change=()=>secondary('Sửa số điện thoại',()=>openPhone(true));
 const focus=el=>{el.focus({preventScroll:true});modal.scrollTop=0};
 if(phoneScreen==='email'){emailForm();return}
 if(phoneScreen==='unavailable'){
  show('Kiểm tra thông tin liên hệ',p(needsEmail()?msg.email_unavailable:msg.service),button('Kiểm tra lại',()=>{modal.close();reload(true)}));return
 }
 if(phoneScreen==='complete'){
  show('Thông tin đấu giá',p(emailLabel()),p('Số điện thoại '+mask+(state.phone.verified?' đã xác minh.':'.')+' Bạn đã đủ thông tin liên hệ. Nếu cần thay đổi, hãy liên hệ SCM.'),button('Quay lại đấu giá',()=>modal.close()));return
 }
 if(phoneScreen==='queued'){
  show('Đang chờ mã xác minh',make('h3','Số nhận mã '+mask),
   p(sms?'Mã sẽ được gửi qua SMS. Trang này tự cập nhật khi mã được cấp.':'SCM đã nhận yêu cầu. Nhân viên cửa hàng sẽ gửi mã bằng SMS hoặc gọi điện cho bạn. Trang này tự chuyển sang bước nhập mã khi nhân viên cấp mã.'),
   countdown('Yêu cầu còn hiệu lực',q.expires),
   make('p','Mã dùng trong 5 phút kể từ lúc cấp. Chỉ nhập mã tại đây và không đọc mã cho người khác.','sl-phone-note'),
   refresh(),change());return
 }
 if(phoneScreen==='expired'){
  show('Yêu cầu đã hết hạn',p('Mã cũ không còn hiệu lực. Bạn có thể gửi yêu cầu mới.'),button('Yêu cầu mã mới',()=>openPhone(true)));return
 }
 const sent=phoneScreen==='sent',saveOnly=phoneScreen==='contact',form=make('form',undefined,'sl-phone-form');
 const input=make('input'),label=make('label',sent?'Mã xác minh 6 chữ số':'Số điện thoại di động');
 input.id=sent?'sl-code':'sl-number';label.htmlFor=input.id;
 input.type=sent?'text':'tel';input.inputMode=sent?'numeric':'tel';
 input.autocomplete=sent?'one-time-code':'tel';input.required=true;
 input.maxLength=sent?6:22;input.placeholder=sent?'000000':'0… hoặc +84…';
 input.setAttribute('aria-describedby','sl-phone-help sl-error');
 input.addEventListener('input',()=>{pick('error').textContent=''});
 const help=sent?p('Chỉ nhập mã tại đây. Không chia sẻ mã với bất kỳ ai.'):
  make('p',saveOnly?'Vui lòng kiểm tra kỹ số điện thoại trước khi lưu.':'Khi gửi yêu cầu, bạn đồng ý cho SCM sử dụng số điện thoại này để xác minh tài khoản đấu giá.','sl-consent');
 help.id='sl-phone-help';
 const send=make('button',sent?'Xác nhận mã':saveOnly?'Lưu số điện thoại':'Gửi yêu cầu xác minh','sl-btn');send.type='submit';
 form.append(label,input,help,send);
 form.onsubmit=e=>{
  e.preventDefault();
  if(busy)return;
  if(sent){
   if(phoneStage()!=='sent'||phoneSignature!==phoneKey()){openPhone();return}
   const code=input.value.trim();
   if(!/^\d{6}$/.test(code)){pick('error').textContent='Nhập đủ 6 chữ số.';focus(input);return}
   profileAction('phoneConfirm',{id:q.id,code})
  }else{
   const phone=input.value.trim().replace(/[\s().-]/g,'');
   if(!/^(?:0|\+84)[35789]\d{8}$/.test(phone)){pick('error').textContent=msg.phone_invalid;focus(input);return}
   profileAction(saveOnly?'phoneSave':'phoneRequest',{phone})
  }
 };
 if(sent){
  show('Nhập mã xác minh',p((sms?'Nhập mã trong SMS gửi tới ':'Nhập mã SCM gửi qua SMS hoặc cuộc gọi tới ')+mask+'. Mã có hiệu lực 5 phút kể từ lúc cấp.'),
   countdown('Mã hết hạn sau',q.expires),form,change(),refresh())
 }else if(saveOnly){
  show('Bổ sung số điện thoại',p('SCM dùng số này để liên hệ về phiên đấu giá. Bạn có thể đặt giá ngay sau khi lưu.'),form)
 }else{
  const explanation=sms?'SCM chuyển số điện thoại cho eOTP để gửi mã xác minh gồm 6 chữ số qua SMS.':'Sau khi nhận yêu cầu, nhân viên SCM sẽ gửi mã gồm 6 chữ số qua SMS hoặc gọi điện cho bạn. Yêu cầu có hiệu lực trong 24 giờ.';
  show('Xác minh số điện thoại',p(explanation),form);
  if(edit&&q&&q.expires>clock())body.append(secondary('Quay lại yêu cầu trước',()=>openPhone()))
 }
 focus(input)
}
async function profileAction(op,data){
 const email=op==='emailSave',confirm=op==='phoneConfirm';
 if(!modal.open||!phoneScreen||busy||!state||state.manager||(email?!needsEmail():!needsPhone()))return;
 busy=true;readSequence++;lastReload=Date.now();
 const controls=Array.from(modal.querySelectorAll('input,button'));
 controls.forEach(el=>el.disabled=true);
 pick('error').textContent=email?'Đang lưu email…':confirm?'Đang kiểm tra mã…':op==='phoneSave'?'Đang lưu số điện thoại…':'Đang gửi yêu cầu…';
 try{
  const reply=await ask(op,data,true);
  if(!state||!Number.isFinite(reply.now)||(email?reply.email?.present!==true:!reply.phone))throw Error('service');
  paint({...state,now:reply.now,email:reply.email||state.email,phone:reply.phone||state.phone});
  busy=false;
  if(modal.open){
   openPhone();
   if(confirm&&phoneScreen==='complete')pick('dialog-title').textContent='Xác minh thành công'
  }
 }catch(e){
  if(e.message==='session'){problem(e);return}
  const code=pick('code');
  if(code)code.value='';
  if(e.message==='changed'){
   try{
    const fresh=await ask('view',{},true);
    paint(fresh);busy=false;if(modal.open)openPhone()
   }catch(failure){problem(failure)}
   return
  }
  if(['phone_expired','phone_attempts','phone_in_use'].includes(e.message)&&state?.phone){
   state.phone={...state.phone,pending:null};render();
   busy=false;if(modal.open)openPhone()
  }
  problem(e)
 }finally{
  busy=false;
  controls.forEach(el=>el.disabled=false);
  if(modal.open&&pick('code'))pick('code').focus({preventScroll:true})
 }
}

function legacy(){
 const w=state.wallet;
 wallet.hidden=!logged||!(w&&(w.free>0||w.held>0||w.wait>0||w.pending?.length));
 wallet.replaceChildren();
 if(wallet.hidden)return;
 wallet.append(make('h2','Số dư cũ'),p('Số tiền còn lại từ các phiên trước. Các phiên mới không dùng số dư này.'),pair('Có thể rút',vnd(w.free)));
 if(w.held)wallet.append(pair('Đang giữ',vnd(w.held)));
 if(w.wait)wallet.append(pair('Chờ rút',vnd(w.wait)));
 wallet.append(button('Lịch sử và yêu cầu rút',history,'sl-link'));
 if(w.free&&!w.wait&&!w.pending?.length)wallet.append(button('Yêu cầu rút tiền',withdraw,'sl-btn sl-alt'))
}
function paymentHours(i){
 const seconds=i.deadline-i.end;
 if(seconds===86400)return 24;
 if(seconds===43200)return 12;
 return i.paymentHours===24?24:12
}
function paymentLabel(i){
 if(i.status==='expired')return 'Đã hết hạn thanh toán';
 if(i.status==='paid'){
  if(i.collectedAt)return i.fulfillment==='ship'?'Đã bàn giao vận chuyển':'Đã nhận hàng';
  if(i.fulfillment==='stack')return 'Đã thanh toán · Keep Stack';
  if(i.fulfillment==='ship')return 'Đã thanh toán · Giao hàng';
  return 'Đã thanh toán'
 }
 if(i.checkoutStatus==='review')return 'SCM đang đối soát';
 if(i.checkoutStatus==='pending')return 'Chờ xác nhận thanh toán';
 return payable(i)?'Bạn đã thắng':'Đang cập nhật kết quả'
}
function renderWins(all){
 const wins=logged&&state.verified?all.filter(owned):[];
 const unpaid=wins.filter(payable).sort((a,b)=>a.deadline-b.deadline);
 const alerts=pick('alerts'),section=pick('wins'),badge=pick('badge');
 alerts.replaceChildren();section.replaceChildren();section.hidden=!wins.length;
 badge.hidden=!unpaid.length;badge.textContent=unpaid.length||'';
 if(!wins.length)return;
 if(unpaid.length){
  const first=unpaid[0],banner=link('','/cart','sl-alert');
  const text=make('div');text.append(make('strong',unpaid.length+' món thắng đang chờ thanh toán'),countdown('Hạn gần nhất còn',first.deadline));
  banner.append(text,make('span','Mở giỏ →'));alerts.append(banner)
 }
 section.append(make('h2','Món bạn thắng'));
 if(unpaid.length)section.append(link('Mở giỏ thắng đấu giá','/cart'));
 section.append(button('Xem tất cả món thắng',()=>choose('wins',true),'sl-link'))
}
function winnerInfo(i,box){
 const review=i.checkoutStatus==='review',pending=i.checkoutStatus==='pending';
 box.append(make('div',paymentLabel(i),'sl-state'));
 if(i.status==='paid'){
  if(i.collectedAt)box.append(p('Bàn giao lúc '+when(i.collectedAt)));
  else if(i.fulfillment==='stack')box.append(p('SCM giữ món này miễn phí tại cửa hàng. Bạn có thể nhận sau hoặc gom thêm hàng.'));
  return
 }
 if(i.status==='expired')return;
 if(review||pending)box.append(p('Nếu đã chuyển khoản, đừng chuyển lại. Kiểm tra trạng thái trong giỏ hàng.'));
 if(!payable(i))return;
 box.append(countdown('Thời gian thanh toán còn',i.deadline),p('Thanh toán trong '+paymentHours(i)+' giờ từ lúc thắng, trước '+when(i.deadline)+' (giờ Việt Nam)'),link(review||pending?'Xem giao dịch trong giỏ':'Thanh toán '+vnd(i.due??i.price)+' trong giỏ','/cart'))
}
function actions(i,box){
 if(i.practice){
  box.append(p(i.deposit?'Chỉ xem lại. Khoản cọc cũ được hoàn khi phiên kết thúc.':'Phiên thử chỉ để xem lại.'));return
 }
 if(!sale(i)){box.append(p('Xem trước sản phẩm. Phiên chưa nhận giá.'));return}
 if(i.paused){if(filter==='wins')box.append(p(msg.review));return}
 if(i.winner){if(filter==='wins'&&logged&&state.verified)winnerInfo(i,box);return}
 if(i.status==='upcoming'){box.append(p('Bắt đầu lúc '+when(i.start)));return}
 if(i.ownListing){box.append(p(i.partnerSingle?'Phiên của bạn · Thẻ lẻ':'Phiên của bạn · Kho Supplies'));return}
 if(!active(i)||state.manager||state.auctionBanned||stale())return;
 if(!state.live||!opened(i)){box.append(p(i.next>cap?'Đã đạt mức giới hạn.':'Tạm dừng nhận giá.'));return}
 
 if(!i.leading)box.append(pair('Đặt từ',vnd(i.next)));
 if(!logged){box.append(login('Đăng nhập để đặt giá'));return}
 if(needsProfile()){
  const stage=phoneStage();
  box.append(button(stage==='email'?'Bổ sung email để đặt giá':stage==='contact'?'Bổ sung số để đặt giá':stage==='unavailable'?'Kiểm tra thông tin':'Xác minh để đặt giá',()=>openPhone()));return
 }
 if(allowed(i))box.append(button('Đặt giá tối đa',()=>bid(i)))
}
// Live catalogue
const kinds={box:'Box',pack:'Pack',single:'Thẻ lẻ',supplies:'Supplies',other:'Khác'};
const kindsOf=i=>Object.hasOwn(kinds,i.category)?i.category:'other';
const amountOf=i=>i.price??i.opening??0;
const fold=s=>s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replaceAll('đ','d');
const tools=make('div',undefined,'sl-tools'),views=make('div',undefined,'sl-views'),line=make('div',undefined,'sl-result');
const count=make('span'),clear=button('Xóa bộ lọc',resetSearch,'sl-link');
let grid=new URLSearchParams(location.search).get('hien-thi')!=='danh-sach',low=null,high=null;
if(grid&&!direct)lots.classList.add('sl-grid');
function refreshList(){if(state)render()}
function menu(name,values){
 const s=make('select');s.setAttribute('aria-label',name);
 for(const [k,v] of Object.entries(values))s.add(new Option(v,k));
 s.onchange=refreshList;return s
}
const order=menu('Sắp xếp',{default:'Sắp xếp mặc định',end:'Kết thúc sớm nhất',start:'Mới mở nhất',up:'Giá thấp đến cao',down:'Giá cao đến thấp',popular:'Nhiều lượt đặt nhất'});
const kind=menu('Loại sản phẩm',{'':'Loại sản phẩm',...kinds});
const query=make('input');query.type='search';query.placeholder='Tìm theo tên phiên';query.setAttribute('aria-label',query.placeholder);query.oninput=refreshList;
const priceButton=button('Khoảng giá',()=>{
 const form=make('form'),error=p('');
 function field(name,value){
  const label=make('label',name),input=make('input');
  input.inputMode='numeric';input.placeholder='Không giới hạn';input.value=value===null?'':value.toLocaleString('vi-VN');
  label.append(input);form.append(label);return input
 }
 const from=field('Từ (₫)',low),to=field('Đến (₫)',high);
 const apply=make('button','Áp dụng','sl-btn');
 form.append(error,apply,button('Bỏ khoảng giá',()=>setPrice(null,null),'sl-btn sl-alt'));
 function setPrice(a,b){low=a;high=b;modal.close();refreshList()}
 const read=input=>{
  const s=input.value.trim();
  return !s?null:/^(?:\d+|\d{1,3}(?:\.\d{3})+)$/.test(s)?Number(s.replaceAll('.','')):NaN
 };
 form.onsubmit=e=>{
  e.preventDefault();
  const a=read(from),b=read(to);
  if([a,b].some(x=>x!==null&&!Number.isSafeInteger(x)))error.textContent='Nhập số tiền bằng đồng, ví dụ 100.000.';
  else if(a!==null&&b!==null&&a>b)error.textContent='Giá thấp nhất không được cao hơn giá cao nhất.';
  else setPrice(a,b)
 };
 error.setAttribute('role','alert');error.className='sl-range-error';form.className='sl-range';
 show('Khoảng giá',p('Lọc theo giá đang hiển thị, bao gồm cả hai mốc.'),form)
},'sl-price-filter');
for(const [mode,label,path] of [[false,'Danh sách','M3 5h18M3 12h18M3 19h18'],[true,'Lưới','M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z']]){
 const b=button('',()=>{
  grid=mode;refreshList();
  const url=new URL(location.href);
  if(grid)url.searchParams.delete('hien-thi');else url.searchParams.set('hien-thi','danh-sach');
  try{window.history.replaceState(window.history.state,'',url)}catch{/* Layout still works in embedders. */}
 },'sl-tab');
 b.title=label;b.setAttribute('aria-label',label);
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),icon=document.createElementNS(svg.namespaceURI,'path');
 icon.setAttribute('d',path);svg.setAttribute('viewBox','0 0 24 24');svg.append(icon);b.append(svg);views.append(b)
}
count.setAttribute('role','status');clear.hidden=true;
const bar=make('div',undefined,'sl-search');
tools.append(order,kind,priceButton,views);line.append(count,clear,query);
bar.append(tools,line);notice.before(bar);
function resetSearch(){
 low=high=null;kind.value=query.value='';order.value='default';refreshList()
}
function shareButton(i){
 const url='https://scmhobbystore.com'+sharePath(i.shareCode);
 const title=labelOf(i)+' | SCM Hobby Store';
 const b=button('Chia sẻ',()=>{
  const field=make('input'),result=p('');
  field.readOnly=true;field.value=url;field.setAttribute('aria-label','Liên kết phiên đấu giá');
  field.onclick=()=>field.select();
  result.setAttribute('role','status');
  const copy=button('Sao chép liên kết',async()=>{
   try{
    await navigator.clipboard.writeText(url);
    result.textContent='Đã sao chép liên kết.'
   }catch{
    field.focus();field.select();result.textContent='Hãy sao chép đường dẫn đã chọn.'
   }
  });
  show('Chia sẻ phiên đấu giá',make('h3',labelOf(i)),field,copy,result);
  if(navigator.share)copy.after(button('Chia sẻ qua ứng dụng',async()=>{
   try{await navigator.share({title,text:labelOf(i),url})}
   catch(e){if(e.name!=='AbortError')result.textContent='Bạn có thể sao chép liên kết ở trên.'}
  },'sl-btn sl-alt'))
 },'sl-share');
 b.title=tr('Chia sẻ');
 b.insertAdjacentHTML('afterbegin','<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2" fill="none"><circle cx="6" cy="12" r="3"/><circle cx="18" cy="5" r="3"/><circle cx="18" cy="19" r="3"/><path d="M8.6 10.5l6.8-4m-6.8 7 6.8 4"/></svg>');
 return b
}
function productInfo(i){
 const block=make('section',undefined,'sl-description');
 const {boxes,packs,cards,notes,referencePrice}=i.specs||{};
 const facts=make('div',undefined,'sl-facts');
 function fact(n,unit,caption){
  if(!n)return;
  const el=make('div');
  el.append(make('strong',n.toLocaleString('vi-VN')+' '+unit),make('span',caption));facts.append(el)
 }
 fact(boxes,'box','Số lượng');
 fact(i.specs?.graded,'thẻ','Đã chấm điểm');
 fact(packs,'pack',boxes?'Mỗi box':'Số lượng');
 fact(cards,'thẻ','Mỗi pack');
 if(packs&&cards)fact((boxes||1)*packs*cards,'thẻ','Tổng cộng');
 if(direct)block.append(make('h3',facts.childElementCount||notes||referencePrice?'Cấu hình sản phẩm':'Chi tiết sản phẩm'));
 if(i.partnerSingle||i.partnerSupply)block.append(p('Đơn có hàng từ nhiều kho được thanh toán một lần và giao riêng theo từng kho.'));
 if(facts.childElementCount)block.append(facts);
 if(referencePrice)block.append(pair('Giá tham khảo',vnd(referencePrice)));
 for(const text of [notes,i.description]){
  if(text)for(const line of text.trim().split(/\r?\n(?:[ \t]*\r?\n)+/)){const el=p(line);el.dataset.slRaw='';block.append(el)}
 }
 return block
}
function bidPosition(i){
 if(!logged||!state.verified||state.manager||!sale(i)||i.paused||stale()&&active(i))return;
 const live=active(i);
 if(!live&&!['won','paid','expired'].includes(i.status))return;
 const win=live?i.leading:i.winner;
 if(!win&&!(i.myMax>0))return;
 return make('span',live?(win?'Bạn đang thắng':'Bạn đang thua'):(win?'Bạn đã thắng':'Bạn không thắng'),win?'sl-ahead':'sl-behind')
}
function lot(i){
 const article=make('article',undefined,'sl-panel sl-lot');
 article.dataset.lot=i.id;
 const path=!direct&&validCode(i.shareCode)?sharePath(i.shareCode):'';
 if(i.image||i.photos?.length)article.append(galleryFor(i,path));else article.classList.add('sl-no-pic');
 const info=make('div',undefined,'sl-details'),head=make('div',undefined,'sl-head sl-status');
 const status=stale()&&active(i)?'Đang cập nhật':i.paused?'Tạm dừng':i.practice?'Phiên thử • Không bán':!sale(i)?'Xem trước':active(i)?'Đang mở':i.status==='upcoming'?(i.start>clock()?'Sắp mở':'Đang cập nhật'):i.status==='empty'?'Không có lượt đặt':i.status==='open'?'Đang chốt':'Đã kết thúc';
 const flags=make('div',undefined,'sl-flags'),position=bidPosition(i);
 flags.append(make('span',status,active(i)&&!stale()?'sl-live':'sl-muted'));
 if(position)flags.append(position);
 head.append(flags);
 if(i.status==='upcoming'&&i.start>clock())head.append(countdown('Mở sau',i.start));
 else if(!i.paused&&i.status==='open'&&i.end>clock())head.append(countdown('Còn',i.end));
 const title=make('h2');title.dataset.slRaw='';
 if(path){
  title.append(link(labelOf(i),path,'sl-open'));
  article.classList.add('sl-clickable');
  article.onclick=e=>{
   if(e.target.closest('button,a,details,input')||window.getSelection()?.toString())return;
   location.assign(path)
  }
 }else title.textContent=labelOf(i);
 info.append(head,title);
 if(i.sellerRating?.count)info.append(p('★ '+i.sellerRating.score+'/5 · '+i.sellerRating.count+(en?' seller ratings':' đánh giá người bán')));
 const more=grid?make('details'):info;
 if(grid)more.append(make('summary','Xem nhanh'));
 const desc=i.description||i.specs||i.partnerSupply||i.partnerSingle?productInfo(i):null;
 if(!direct&&desc){
  if(path&&!grid){
   const {packs,cards,boxes}=i.specs||{};
   if(packs&&cards)info.append(p(packs+' pack'+(boxes?'/box':'')+' · '+cards+' thẻ/pack'));
   else if(i.specs?.graded)info.append(p(i.specs.graded+' thẻ đã chấm điểm'));
   info.append(link('Chi tiết sản phẩm →',path,'sl-link'))
  }else more.append(desc)
 }
 const price=make('div',undefined,'sl-price');
 price.append(p(stale()&&active(i)?'Giá gần nhất':!i.bids?'Giá khởi điểm':i.status==='open'?'Giá hiện tại':'Giá chốt'),make('strong',vnd(i.price??i.opening)));
 const stats=make('div',undefined,'sl-stats');
 if(i.category&&kindsOf(i)!=='other')stats.append(make('span',kinds[i.category]));
 if(i.bids)stats.append(button(i.bids+' lượt đặt',()=>recent(i),'sl-link'));
 else stats.append(make('span','Chưa có lượt đặt'));
 if(i.participants)stats.append(make('span',i.participants+' người'));
 if(validCode(i.shareCode))stats.append(shareButton(i));
 info.append(price);
 if(position&&active(i)&&Number.isSafeInteger(i.myMax)&&i.myMax>0){
  const own=pair('Giá tối đa của bạn',vnd(i.myMax));
  own.classList.add('sl-cap');info.append(own)
 }
 info.append(stats);
 if(i.end)more.append(pair('Kết thúc',when(i.end)));
 if(active(i)&&!stale())more.append(pair('Bước giá hiện tại',vnd(i.step||stepFor(i.price))));
 if(grid&&more.children.length>1)info.append(more);
 actions(i,info);
 if(direct&&desc)info.append(desc);
 article.append(info);return article
}
const filters=[['all','Tất cả'],['open','Đang mở'],['mine','Của tôi'],['wins','Đã thắng']];
for(const [id,title] of filters){
 const b=button(title,()=>choose(id),'sl-tab');
 b.dataset.filter=id;b.setAttribute('aria-pressed',String(id===filter));pick('filters').append(b)
}
if(direct){
 root.classList.add('sl-product');
 grid=false;bar.hidden=pick('filters').hidden=true;
 pick('filters').before(link('← Tất cả phiên đấu giá',home,'sl-link'))
}
function choose(id,scroll=false){
 filter=id;
 for(const b of pick('filters').children)b.setAttribute('aria-pressed',String(b.dataset.filter===filter));
 if(scroll)resetSearch();else refreshList();
 if(scroll)pick('filters').scrollIntoView({block:'start'})
}
function blank(filtered){
 const el=make('div',undefined,'sl-panel sl-empty');
 const mine=['mine','wins'].includes(filter);
 if(mine&&!logged){el.append(make('h2','Đăng nhập để xem phiên của bạn'),p('Theo dõi mức giá tối đa, kết quả và thời hạn thanh toán.'),login('Đăng nhập SCM'));return el}
 if(filtered){el.append(make('h2','Không có phiên phù hợp'),button('Xem mọi mức giá và loại sản phẩm',resetSearch,'sl-link'));return el}
 el.append(make('h2',filter==='mine'?'Bạn chưa tham gia phiên nào':filter==='wins'?'Bạn chưa thắng phiên nào':'Hiện chưa có phiên đang mở'),
  p(mine?'Bạn có thể xem các phiên đang nhận giá và chọn món mình thích.':'Khi SCM mở phiên mới, sản phẩm sẽ tự hiện ở đây. Bạn có thể xem trước cách đặt giá tự động.'));
 if(filter!=='all')el.append(button('Xem tất cả phiên',()=>choose('all'),'sl-link'));
 else if(state.manager)el.append(link('Đăng sản phẩm đấu giá',deskPath));
 else el.append(button('Tìm hiểu bước giá',priceGuide,'sl-link'));
 return el
}
function catalogue(all,q){
 const price=low!==null||high!==null;
 const match=i=>(!kind.value||kind.value===kindsOf(i))&&(!q||fold(labelOf(i)).includes(q))&&
  (low===null||amountOf(i)>=low)&&(high===null||amountOf(i)<=high);
 const rank=i=>payable(i)?0:active(i)?1:sale(i)&&i.status==='upcoming'?2:sale(i)?3:4;
 const now=clock(),closing=i=>i.end>now?i.end:Infinity;
 const sort=(a,b)=>{
  switch(order.value){
   case 'up':return amountOf(a)-amountOf(b);
   case 'down':return amountOf(b)-amountOf(a);
   case 'popular':return (b.bids||0)-(a.bids||0);
   case 'end':return closing(a)-closing(b)||b.end-a.end;
   case 'start':return Number(active(b))-Number(active(a))||b.start-a.start;
   default:return rank(a)-rank(b)||(rank(a)===1?a.end-b.end:b.end-a.end)
  }
 };
 const list=all.filter(i=>match(i)&&(filter==='all'||(filter==='open'?active(i):filter==='mine'?watch(i):owned(i)))).sort(sort);
 const range=low===null?'Đến '+vnd(high):high===null?'Từ '+vnd(low):vnd(low)+' – '+vnd(high);
 priceButton.setAttribute('aria-pressed',String(price));
 const label=list.length+' phiên'+(price?' · '+range:'');
 if(count.textContent!==tr(label))count.textContent=label;
 clear.hidden=!(kind.value||price||q);
 lots.classList.toggle('sl-grid',grid);
 Array.from(views.children).forEach((b,k)=>b.setAttribute('aria-pressed',String(grid===!!k)));
 return list
}
function render(){
 const all=state.lots||[];
 const q=fold(query.value.trim());
 const key=JSON.stringify([stale(),all,state.manager,state.partner,state.partnerKind,state.live,state.auctionBanned,state.wallet,phoneKey(),filter,grid,order.value,kind.value,q,low,high,all.map(i=>[active(i),!!payable(i),i.start>clock(),i.end>clock()])]);
 if(key===renderKey)return;
 renderKey=key;
 const staff=pick('manager');
 staff.hidden=!(state.manager||state.partner);
 if(!staff.hidden){
  staff.href=state.partner?partnerPath:deskPath;
  staff.textContent=state.partner?(state.partnerKind==='single'?'Kho thẻ lẻ':'Kho Supplies'):'Quản lý phiên'
 }
 if(!direct){renderWins(all);legacy()}
 phonePanel();
 const list=direct?all.filter(i=>i.shareCode===target):catalogue(all,q);
 if(direct)document.title=(list.length?labelOf(list[0]):'Đấu giá')+' | SCM Hobby Store';
 const previous=document.activeElement;
 const row=previous?.closest('[data-lot]')?.dataset.lot;
 const open=new Set(Array.from(lots.querySelectorAll('details[open]'),d=>d.closest('[data-lot]').dataset.lot));
 const nodes=list.map(lot);
 for(const node of nodes)if(open.has(node.dataset.lot))node.querySelector('details')?.setAttribute('open','');
 if(direct&&!nodes.length){
  const empty=make('div',undefined,'sl-panel sl-empty');
  empty.append(make('h2','Phiên này không còn hiển thị'),link('Xem các phiên khác',home));
  nodes.push(empty)
 }else if(!nodes.length||(!direct&&clear.hidden&&filter==='all'&&list.every(i=>i.practice)))nodes.unshift(blank(!clear.hidden));
 lots.replaceChildren(...nodes);
 if(row){
  const current=nodes.find(n=>n.dataset.lot===row);
  Array.from(current?.querySelectorAll('button,summary,a')||[]).find(b=>tr(b.textContent)===previous.textContent)?.focus({preventScroll:true})
 }
}
function amountField(i,seed){
 const wrap=make('div',undefined,'sl-amount'),input=make('input');
 input.type='text';input.inputMode='numeric';input.autocomplete='off';
 input.id='sl-max';input.maxLength=14;input.required=true;
 input.setAttribute('aria-describedby','sl-bound');
 const read=()=>/^(?:\d+|\d{1,3}(?:\.\d{3})+)$/.test(input.value.trim())?Number(input.value.replaceAll('.','')):NaN;
 const set=n=>{input.value=n.toLocaleString('vi-VN');pick('error').textContent=''};
 set(seed);
 const adjust=dir=>{
  const value=read();
  if(!Number.isSafeInteger(value))return set(i.next);
  set(Math.max(i.next,Math.min(cap,value+dir*stepFor(i.price))))
 };
 const minus=button('−',()=>adjust(-1)),plus=button('+',()=>adjust(1));
 minus.setAttribute('aria-label','Giảm một bước');plus.setAttribute('aria-label','Tăng một bước');
 input.addEventListener('focus',()=>input.select());
 input.addEventListener('input',()=>{pick('error').textContent=''});
 input.addEventListener('blur',()=>{const n=read();if(Number.isSafeInteger(n)&&n>=i.next&&n<=cap)set(n)});
 wrap.append(minus,input,plus);return {wrap,read,input}
}
function bid(i,seed=i.next){
 if(busy||!allowed(i)){notice.textContent=msg.closed;reload();return}
 editing=i;
 const form=make('form'),label=make('label','Giá tối đa của bạn (đồng)'),field=amountField(i,seed);
 label.htmlFor='sl-max';
 const bound=p('Từ '+vnd(i.next)+' · Bước giá hiện tại '+vnd(i.step||stepFor(i.price)));bound.id='sl-bound';
 const submitButton=make('button','Xem lại giá','sl-btn');submitButton.type='submit';
 form.append(label,field.wrap,bound,p(i.leading?'Nâng giới hạn khi đang dẫn đầu sẽ không tự tăng giá hiện tại.':'SCM đặt thay bạn ở mức thấp nhất cần thiết. Người khác không thấy giới hạn của bạn.'),submitButton);
 form.onsubmit=e=>{
  e.preventDefault();
  const n=field.read();
  if(!Number.isSafeInteger(n)||n<i.next||n>cap){
   pick('error').textContent='Nhập số tiền nguyên từ '+vnd(i.next)+' đến '+vnd(cap)+'.';
   field.input.focus();return
  }
  if(!allowed(i)){pick('error').textContent=msg.closed;return}
  const confirm=button('Xác nhận đặt giá',()=>{
   if(!allowed(i)){pick('error').textContent=msg.closed;return}
   submit('offer',{lot:i.id,price:n,version:i.bids,terms:'responsibility-v1'})
  });
  show('Xác nhận giá tối đa',make('h3',labelOf(i)),countdown('Kết thúc sau',i.end),pair('Giá hiện tại',vnd(i.price)),pair('Mức tối đa của bạn',vnd(n)),
   p('Khi thắng, bạn cam kết thanh toán giá chốt trong '+paymentHours(i)+' giờ từ lúc thắng. Phí giao hàng tính riêng nếu có. Bạn có thể chọn Keep Stack miễn phí.'),
   make('strong','Nếu không thanh toán đúng hạn, tài khoản sẽ bị khóa quyền đấu giá vĩnh viễn sau khi SCM đối soát.'),
   confirm,button('Sửa giá',()=>bid(i,n),'sl-btn sl-alt'))
 };
 show(i.leading?'Nâng giá tối đa':'Đặt giá tối đa',make('h3',labelOf(i)),countdown('Kết thúc sau',i.end),pair(i.bids?'Giá hiện tại':'Giá khởi điểm',vnd(i.price)),...(i.myMax?[pair('Giới hạn đã đặt',vnd(i.myMax))]:[]),form);
 field.input.focus()
}
function paint(data){
 if(!Array.isArray(data.lots)||!Number.isFinite(data.now))throw Error('service');
 offset=data.now*1000-Date.now();
 state=data;misses=0;
 if(phoneOK())phoneBlocked=false;
 render();tick();syncPhone();
 if(verifyStart&&!state.auctionBanned&&phoneStage()&&!modal.open){
  verifyStart=false;openPhone()
 }
}
let bidToast=false;
function message(text,good=false){
 bidToast=false;
 notice.textContent=text;notice.classList.toggle('sl-positive',good)
}
function problem(e){
 const text=Object.hasOwn(msg,e.message)?msg[e.message]:msg.service;
 if(e.message==='session')clearPersonal();
 if(modal.open)pick('error').textContent=text;
 else if(state)message(text);
 else{
  const retry=make('div',undefined,'sl-panel sl-empty');
  retry.append(p(e.message==='session'?text:'Đang cập nhật các phiên đấu giá…'),button('Thử lại',()=>e.message==='session'?location.reload():reload(true),'sl-link'));lots.replaceChildren(retry)
 }
}
async function submit(op,data){
 if(busy)return;
 if(op==='offer'&&needsProfile()){openPhone();return}
 busy=true;readSequence++;
 const intent=JSON.stringify({op,...data});
 const lock=()=>{for(const b of modal.querySelectorAll('button,input'))b.disabled=busy};
 lock();pick('error').textContent='Đang gửi yêu cầu…';
 try{
  if(!operation||operation.intent!==intent)operation={intent,key:crypto.randomUUID()};
  const next=await ask(op,{...data,key:operation.key});
  operation=null;modal.close();paint(next);
  if(op==='offer'){
   const i=next.lots.find(l=>l.id===data.lot);
   const result=i?.winner?'Bạn đã thắng phiên. Xem giỏ hàng để thanh toán.':i?.leading?'Bạn đang dẫn đầu.':'Mức giá đã được ghi nhận. Hiện bạn chưa dẫn đầu.';
   message(result,!!i?.leading);bidToast=true
  }else message(op==='revoke'?'Đã hủy yêu cầu rút.':'Đã gửi yêu cầu rút.',true)
 }catch(e){
  if(op==='offer'&&['phone_required','email_required','email_unavailable'].includes(e.message)){
   if(e.message==='phone_required')phoneBlocked=true;
   else state.email={present:false,source:e.message==='email_required'?'missing':'unavailable'};
   editing=null;operation=null;
   render();
   try{paint(await ask('view',{},true))}
   catch(failure){if(failure.message==='session'){problem(failure);return}}
   if(state&&!state.manager&&modal.open){busy=false;lock();openPhone()}
   return
  }
  if(op==='offer'&&e.message==='auction_banned'){state.auctionBanned=true;modal.close();render();message(bannedText);return}
  if(op==='offer'&&['price','closed','duplicate'].includes(e.message)){
   try{
    const fresh=await ask();paint(fresh);
    const current=state.lots.find(i=>i.id===data.lot);
    if(e.message==='price'&&current&&allowed(current)&&modal.open){
     busy=false;lock();bid(current,data.price);problem(e);return
    }
    modal.close()
   }catch(failure){modal.close();problem(failure);return}
  }
  if(!Object.hasOwn(msg,e.message)||e.message==='service'){
   modal.close();message('Chưa xác nhận được thao tác. Hãy cập nhật để kiểm tra trước khi thử lại.')
  }else problem(e)
 }finally{busy=false;lock()}
}
async function reload(force=false){
 if(busy||reading||(modal.open&&!phonePolling()))return;
 reading=true;lastReload=Date.now();const seq=++readSequence;
 pick('refresh').setAttribute('aria-busy','true');
 try{
  const data=await ask('view',{},force&&logged);
  if(seq!==readSequence||busy)return;
  const was=state;
  paint(data);
  if(force&&phonePolling()&&modal.open&&was?.phone?.pending?.stage===state?.phone?.pending?.stage){
   pick('error').textContent=phoneScreen==='queued'?'Đã kiểm tra. Yêu cầu vẫn đang chờ xử lý.':'Đã cập nhật trạng thái.'
  }
  if(!was||force||bidToast||notice.textContent===tr(msg.service))message('');
  if(was&&logged){
   const byId=new Map(data.lots.map(i=>[i.id,i]));
   const out=was.lots.find(i=>(!direct||i.shareCode===target)&&sale(i)&&i.leading&&i.status==='open'&&byId.get(i.id)?.status==='open'&&!byId.get(i.id).leading);
   if(out){message('Bạn đã bị vượt giá ở phiên '+labelOf(out)+'.');bidToast=true}
   else if(notice.classList.contains('sl-positive')&&!data.lots.some(i=>active(i)&&i.leading))message('')
  }
 }catch(e){
  if(seq!==readSequence)return;
  if(e.message==='session'){problem(e);return}
  misses++;
  if(misses===2){
   if(bidToast)message('');
   if(state)render();else problem(e)
  }
 }
 finally{reading=false;pick('refresh').removeAttribute('aria-busy')}
}
root.querySelector('[data-sl="close"]').onclick=()=>{if(!busy)modal.close()};
modal.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
modal.addEventListener('close',()=>{phoneScreen='';phoneSignature='';editing=null;body.replaceChildren();pick('error').textContent='';if(!busy&&Date.now()-lastReload>3000)reload()});
if(new URLSearchParams(location.search).get('doi-tac')==='1'){management(true);return}
if(new URLSearchParams(location.search).get('quan-tri')==='1'){management();return}
const lang=pick('lang');
lang.value=en?'en':'vi';
lang.onchange=()=>{
 const u=new URL(location.href);
 if(lang.value==='en')u.searchParams.set('lang','en');else u.searchParams.delete('lang');
 location.assign(u)
};
if(en)import('https://scm-ai-manager.onrender.com/scm/auction/english.js?v=3').then(m=>{
 tr=m.translate;m.start(root)
}).catch(()=>{lang.value='vi';message('English is unavailable. Please refresh to try again.')});
if(!logged&&(verifyVisit||direct||en))root.querySelector('[data-scm-account="guest"]').href=loginPath;
pick('refresh').onclick=()=>reload(true);
pick('steps').onclick=priceGuide;
window.addEventListener('pageshow',e=>{if(e.persisted){clearPersonal();reload(true)}});
document.addEventListener('visibilitychange',()=>{if(!document.hidden){tick();reload(true)}});
setInterval(()=>{
 if(document.hidden)return;
 tick();
 const period=misses?(misses<4?2000:5000):phonePolling()?5000:state?.lots.some(i=>i.status==='open')?3000:12000;
 if(Date.now()-lastReload>=period)reload()
},1000);
reload()
})();
