(()=>{
'use strict';
const root=document.getElementById('scm-live');
const pick=id=>document.getElementById('sl-'+id);
const wallet=pick('legacy'),lots=pick('lots'),modal=pick('modal'),body=pick('body'),notice=pick('notice');
const api='https://scm-ai-manager.onrender.com/scm/auction/v1';
const vnd=n=>Number(n).toLocaleString('vi-VN')+'₫';
const when=t=>new Date(t*1000).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',dateStyle:'short',timeStyle:'medium'});

const msg={
 email_required:'Bổ sung email liên hệ trước khi đặt giá.',
 email_invalid:'Nhập địa chỉ email hợp lệ, ví dụ ban@example.com.',
 email_unavailable:'SCM chưa kiểm tra được email của bạn. Vui lòng thử lại.',
 phone_required:'Hãy xác minh số điện thoại trước khi đặt giá.',
 sms_unavailable:'Chưa kết nối được dịch vụ xác minh SMS. Hãy thử lại sau.',
 phone_invalid:'Nhập số di động Việt Nam bắt đầu bằng 0 hoặc +84.',
 phone_expired:'Yêu cầu đã hết hạn. Hãy gửi yêu cầu xác minh mới.',
 phone_attempts:'Bạn đã nhập sai quá nhiều lần. Hãy yêu cầu mã mới.',
 phone_in_use:'Số điện thoại này đã được sử dụng. Hãy kiểm tra lại hoặc liên hệ SCM.',
 phone_code:'Mã chưa đúng. Hãy nhập lại 6 số bạn đã nhận.',
 phone_wait:'Chưa thể gửi mã mới. Hãy đợi một chút rồi kiểm tra trạng thái.',
 session:'Phiên đăng nhập đã hết. Vui lòng tải lại trang.',
 account:'Chưa xác minh được tài khoản Sapo.',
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
 service:'Chưa kết nối được với SCM. Bấm Cập nhật để thử lại.'
};
let state=null,busy=false,proof=null,last=0,reading=false,operation=null,refreshing=null;
const account=pick('proof')?.content.textContent.trim().split('.')[0];
const logged=!!account;

let offset=0;
const clock=()=>Math.floor((Date.now()+offset)/1000);
pick('proof')?.remove();
const deskPath='/dau-gia?quan-tri=1';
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
function galleryFor(item){
 const pics=item.photos?.length?item.photos:[item.image];
 const gallery=make('div',undefined,'sl-gallery');
 const enlarge=button('',()=>zoom(0),'sl-photo');
 const image=make('img');image.alt=labelOf(item);image.loading='lazy';image.src=pics[0];image.decoding='async';
 enlarge.setAttribute('aria-label','Xem ảnh lớn của '+labelOf(item));
 enlarge.append(image,make('span',pics.length>1?'Xem '+pics.length+' ảnh':'Phóng to'));
 const zoom=index=>{
  const large=make('img');large.src=pics[index];large.alt=labelOf(item);large.style.cssText='width:100%;max-height:64vh;object-fit:contain';
  const nav=make('div',undefined,'sl-head');
  if(pics.length>1)nav.append(button('‹ Trước',()=>zoom((index+pics.length-1)%pics.length),'sl-link'),p((index+1)+' / '+pics.length),button('Sau ›',()=>zoom((index+1)%pics.length),'sl-link'));
  show(labelOf(item),large,nav)
 };
 gallery.append(enlarge);
 if(pics.length>1){
  const thumbs=make('div',undefined,'sl-thumbs');
  pics.forEach((src,k)=>{const b=button('',()=>zoom(k),'sl-thumb'),img=make('img');img.src=src;img.alt='Ảnh '+(k+1);b.append(img);thumbs.append(b)});
  gallery.append(thumbs)
 }
 return gallery
}
function recent(item){
 const rows=(item.recentBids||[]).map(b=>pair((b.mine?'Bạn':'Người tham gia')+' · '+when(b.at),vnd(b.price)));
 show('Lịch sử trả giá',p(labelOf(item)),...(rows.length?rows:[p('Chưa có lượt trả giá nào.')]),p('Giá công khai sau mỗi lượt gần đây. Mức tối đa của mỗi người được giữ kín.'))
}
async function management(){
 document.title='Quản lý đấu giá | SCM Hobby Store';
 const shell=make('div');shell.style.cssText='max-width:1280px;margin:auto;padding:16px 0';
 const back=make('a','← Đấu giá thẻ','sl-link');back.href='/dau-gia';
 const area=make('div');area.append(p('Đang xác minh quyền quản lý…'));shell.append(back,make('h1','Quản lý đấu giá'),area);
 root.querySelector('.sl-wrap').replaceChildren(shell);
 if(!logged){
  const login=make('a','Đăng nhập SCM','sl-btn');login.href='/account/login?returnUrl='+encodeURIComponent(deskPath);
  area.replaceChildren(p('Đăng nhập bằng tài khoản quản lý của cửa hàng.'),login);return
 }
 try{
  const data=await ask('view',{desk:true});
  if(!data.manager){
   area.replaceChildren(p('Tài khoản này chưa được cấp quyền quản lý đấu giá.'));

   return
  }
  const mod=await import('https://scm-ai-manager.onrender.com/scm/auction/desk.js?v=9');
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
const verifyPath='/dau-gia?xac-minh=1';
const verifyVisit=new URLSearchParams(location.search).get('xac-minh')==='1';
const loginPath='/account/login?returnUrl='+(verifyVisit?encodeURIComponent(verifyPath):'/dau-gia');
const login=label=>link(label,loginPath);
const needsPhone=()=>phoneBlocked||state?.phone?.verified!==true;
const needsEmail=()=>state?.email?.present!==true;
const needsProfile=()=>needsPhone()||needsEmail();
const sale=i=>i.sale===true&&!i.practice;
const active=i=>sale(i)&&i.status==='open'&&i.end>clock();
const payable=i=>sale(i)&&i.winner&&i.status==='won'&&i.deadline>clock();
const owned=i=>sale(i)&&i.winner;
const watch=i=>sale(i)&&(i.myMax||i.winner);
const opened=i=>active(i)&&i.proxy&&i.deposit===0&&!i.readOnly&&i.next>=1&&i.next<=cap;
const allowed=i=>logged&&state?.verified&&state.live&&!state.manager&&!needsProfile()&&opened(i);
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
let filter='all',renderKey='',readSequence=0,lastReload=0,editing=null;
function tick(){
 let expired=false;
 for(const el of root.querySelectorAll('time[data-until]')){
  const until=Number(el.dataset.until);
  el.classList.toggle('sl-soon',until-clock()<300);
  if(until<=clock()){
   if(el.textContent!=='Đã hết giờ')expired=true;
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
 state=null;proof=null;last=0;renderKey='';readSequence++;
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
 if(needsPhone()&&pending?.stage==='sent'&&pending.expires>clock())return 'sent';
 if(needsEmail())return state.email?.source==='missing'?'email':'unavailable';
 if(!state.phone)return 'unavailable';
 if(!needsPhone())return 'verified';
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
  if(verifyVisit){
   panel.hidden=false;
   panel.append(make('h2','Xác minh số điện thoại của khách'),link('Xem yêu cầu xác minh',deskPath+'&muc=xac-minh'))
  }
  return
 }
 if(!logged){
  if(!verifyVisit)return;
  panel.hidden=false;panel.append(make('h2','Thông tin liên hệ đấu giá'),p('Bạn cần có email và xác minh số điện thoại trước khi đặt giá.'),login('Đăng nhập để xác minh'));return
 }
 if(!stage)return;
 panel.hidden=false;panel.classList.toggle('sl-verified',stage==='verified');
 const copy=make('div'),mask=maskedPhone();
 if(stage==='unavailable'){
  copy.append(make('h2','Kiểm tra thông tin liên hệ'),p(needsEmail()?msg.email_unavailable:msg.service));
  panel.append(copy,button('Kiểm tra lại',()=>reload(true)));return
 }
 if(stage==='email'){
  copy.append(make('h2','Bổ sung email liên hệ'),p(needsPhone()?'Bạn cần thêm email và xác minh số điện thoại trước khi đặt giá.':'Số điện thoại '+mask+' đã xác minh. Thêm email để đặt giá.'));
  panel.append(copy,button('Thêm email',()=>openPhone()));return
 }
 if(stage==='verified'){
  copy.append(make('h2','Đã đủ thông tin để đặt giá'),p(emailLabel()+' · Số điện thoại '+mask+' đã xác minh.'));
  panel.append(copy);return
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
 if(phoneStage()==='verified'||(phonePolling()&&phoneSignature!==phoneKey()))openPhone()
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
 show('Bổ sung email',p(needsPhone()?'Thêm email, sau đó xác minh số điện thoại để đặt giá.':'Bạn đã xác minh số điện thoại. Thêm email để hoàn tất thông tin đấu giá.'),form);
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
 if(phoneScreen==='verified'){
  show('Thông tin đấu giá',p(emailLabel()),p('Số điện thoại '+mask+' đã xác minh. Bạn có thể đặt giá ngay. Nếu cần thay đổi thông tin, hãy liên hệ SCM.'),button('Quay lại đấu giá',()=>modal.close()));return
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
 const sent=phoneScreen==='sent',form=make('form',undefined,'sl-phone-form');
 const input=make('input'),label=make('label',sent?'Mã xác minh 6 chữ số':'Số điện thoại di động');
 input.id=sent?'sl-code':'sl-number';label.htmlFor=input.id;
 input.type=sent?'text':'tel';input.inputMode=sent?'numeric':'tel';
 input.autocomplete=sent?'one-time-code':'tel';input.required=true;
 input.maxLength=sent?6:22;input.placeholder=sent?'000000':'0… hoặc +84…';
 input.setAttribute('aria-describedby','sl-phone-help sl-error');
 input.addEventListener('input',()=>{pick('error').textContent=''});
 const help=sent?p('Chỉ nhập mã tại đây. Không chia sẻ mã với bất kỳ ai.'):
  make('p','Khi gửi yêu cầu, bạn đồng ý cho SCM sử dụng số điện thoại này để xác minh tài khoản đấu giá.','sl-consent');
 help.id='sl-phone-help';
 const send=make('button',sent?'Xác nhận mã':'Gửi yêu cầu xác minh','sl-btn');send.type='submit';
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
   profileAction('phoneRequest',{phone})
  }
 };
 if(sent){
  show('Nhập mã xác minh',p((sms?'Nhập mã trong SMS gửi tới ':'Nhập mã SCM gửi qua SMS hoặc cuộc gọi tới ')+mask+'. Mã có hiệu lực 5 phút kể từ lúc cấp.'),
   countdown('Mã hết hạn sau',q.expires),form,change(),refresh())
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
 pick('error').textContent=email?'Đang lưu email…':confirm?'Đang kiểm tra mã…':'Đang gửi yêu cầu…';
 try{
  const reply=await ask(op,data,true);
  if(!state||!Number.isFinite(reply.now)||(email?reply.email?.present!==true:!reply.phone))throw Error('service');
  paint({...state,now:reply.now,...(email?{email:reply.email}:{phone:reply.phone})});
  busy=false;
  if(modal.open){
   openPhone();
   if(confirm&&phoneScreen==='verified')pick('dialog-title').textContent='Xác minh thành công'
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
 const wins=all.filter(owned).sort((a,b)=>Number(payable(b))-Number(payable(a))||b.end-a.end);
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
 for(const i of wins.slice(0,4)){
  const r=make('div',undefined,'sl-win');
  r.append(make('strong',labelOf(i)),p(paymentLabel(i)+' · '+vnd(i.due??i.price)));
  if(payable(i))r.append(countdown('Còn',i.deadline));
  section.append(r)
 }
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
 if(i.winner){winnerInfo(i,box);return}
 if(i.status==='upcoming'){box.append(p('Bắt đầu lúc '+when(i.start)));return}
 if(!active(i)){
  if(i.myMax&&i.status==='won')box.append(p('Bạn chưa thắng phiên này.'));
  return
 }
 if(i.myMax){
  box.append(make('div',i.leading?'Bạn đang dẫn đầu':'Bạn đã bị vượt giá','sl-state'+(i.leading?'':' sl-out')),pair('Mức tối đa của bạn',vnd(i.myMax)))
 }
 if(state.manager){box.append(p('Tài khoản cửa hàng chỉ xem và quản lý phiên.'));return}
 if(!state.live||!opened(i)){box.append(p(i.next>cap?'Đã đạt mức giới hạn.':'Tạm dừng nhận giá.'));return}
 box.append(pair(i.leading?'Có thể nâng từ':'Đặt từ',vnd(i.next)));
 if(!logged){box.append(login('Đăng nhập để đặt giá'));return}
 if(needsProfile()){
  const stage=phoneStage();
  box.append(button(stage==='email'?'Bổ sung email để đặt giá':stage==='unavailable'?'Kiểm tra thông tin':'Xác minh để đặt giá',()=>openPhone()));return
 }
 if(allowed(i))box.append(button(i.leading?'Nâng giá tối đa':'Đặt giá tối đa',()=>bid(i)))
}
function lot(i){
 const article=make('article',undefined,'sl-panel sl-lot');
 article.dataset.lot=i.id;
 if(i.image||i.photos?.length)article.append(galleryFor(i));else article.classList.add('sl-no-pic');
 const info=make('div',undefined,'sl-details'),head=make('div',undefined,'sl-head sl-status');
 const status=i.practice?'Phiên thử • Không bán':!sale(i)?'Xem trước':active(i)?'Đang mở':i.status==='upcoming'?(i.start>clock()?'Sắp mở':'Đang cập nhật'):i.status==='empty'?'Không có lượt đặt':i.status==='open'?'Đang chốt':'Đã kết thúc';
 head.append(make('span',status,active(i)?'sl-live':'sl-muted'));
 if(i.status==='upcoming'&&i.start>clock())head.append(countdown('Mở sau',i.start));
 else if(i.status==='open'&&i.end>clock())head.append(countdown('Còn',i.end));
 info.append(head,make('h2',labelOf(i)));
 if(i.description){
  const desc=make('div',undefined,'sl-description');
  for(const paragraph of i.description.trim().split(/\r?\n(?:[ \t]*\r?\n)+/))desc.append(p(paragraph));
  info.append(desc)
 }
 const price=make('div',undefined,'sl-price');
 price.append(p(!i.bids?'Giá khởi điểm':i.status==='open'?'Giá hiện tại':'Giá chốt'),make('strong',vnd(i.price??i.opening)));
 const stats=make('div',undefined,'sl-stats');
 if(i.bids)stats.append(button(i.bids+' lượt đặt',()=>recent(i),'sl-link'));
 else stats.append(make('span','Chưa có lượt đặt'));
 if(i.participants)stats.append(make('span',i.participants+' người'));
 info.append(price,stats);
 if(i.end)info.append(pair('Kết thúc',when(i.end)));
 if(active(i))info.append(pair('Bước giá hiện tại',vnd(i.step||stepFor(i.price))));
 actions(i,info);article.append(info);return article
}
const filters=[['all','Tất cả'],['open','Đang mở'],['mine','Của tôi'],['wins','Đã thắng']];
for(const [id,title] of filters){
 const b=button(title,()=>choose(id),'sl-tab');
 b.dataset.filter=id;b.setAttribute('aria-pressed',String(id===filter));pick('filters').append(b)
}
function choose(id,scroll=false){
 filter=id;
 for(const b of pick('filters').children)b.setAttribute('aria-pressed',String(b.dataset.filter===filter));
 if(state)render();
 if(scroll)pick('filters').scrollIntoView({block:'start'})
}
function blank(){
 const el=make('div',undefined,'sl-panel sl-empty');
 const mine=['mine','wins'].includes(filter);
 if(mine&&!logged){el.append(make('h2','Đăng nhập để xem phiên của bạn'),p('Theo dõi mức giá tối đa, kết quả và thời hạn thanh toán.'),login('Đăng nhập SCM'));return el}
 el.append(make('h2',filter==='mine'?'Bạn chưa tham gia phiên nào':filter==='wins'?'Bạn chưa thắng phiên nào':'Hiện chưa có phiên đang mở'),
  p(mine?'Bạn có thể xem các phiên đang nhận giá và chọn món mình thích.':'Khi SCM mở phiên mới, sản phẩm sẽ tự hiện ở đây. Bạn có thể xem trước cách đặt giá tự động.'));
 if(filter!=='all')el.append(button('Xem tất cả phiên',()=>choose('all'),'sl-link'));
 else if(state.manager)el.append(link('Đăng sản phẩm đấu giá',deskPath));
 else el.append(button('Tìm hiểu bước giá',priceGuide,'sl-link'));
 return el
}
function render(){
 const all=state.lots||[];
 const key=JSON.stringify([all,state.manager,state.live,state.wallet,phoneKey(),filter,all.map(i=>[active(i),!!payable(i),i.start>clock(),i.end>clock()])]);
 if(key===renderKey)return;
 renderKey=key;
 pick('manager').hidden=!state.manager;
 renderWins(all);legacy();phonePanel();
 const rank=i=>payable(i)?0:active(i)?1:sale(i)&&i.status==='upcoming'?2:sale(i)?3:4;
 const list=all.filter(i=>filter==='all'||(filter==='open'?active(i):filter==='mine'?watch(i):owned(i))).sort((a,b)=>rank(a)-rank(b)||(rank(a)===1?a.end-b.end:b.end-a.end));
 const previous=document.activeElement;
 const row=previous?.closest('[data-lot]')?.dataset.lot;
 const nodes=list.map(lot);
 if(!nodes.length||(filter==='all'&&list.every(i=>i.practice)))nodes.unshift(blank());
 lots.replaceChildren(...nodes);
 if(row){
  const current=nodes.find(n=>n.dataset.lot===row);
  Array.from(current?.querySelectorAll('button')||[]).find(b=>b.textContent===previous.textContent)?.focus({preventScroll:true})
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
   submit('offer',{lot:i.id,price:n,version:i.bids})
  });
  show('Xác nhận giá tối đa',make('h3',labelOf(i)),countdown('Kết thúc sau',i.end),pair('Giá hiện tại',vnd(i.price)),pair('Mức tối đa của bạn',vnd(n)),
   p('Khi thắng, bạn cam kết thanh toán giá chốt trong '+paymentHours(i)+' giờ từ lúc thắng. Phí giao hàng tính riêng nếu có. Bạn có thể chọn Keep Stack miễn phí.'),
   confirm,button('Sửa giá',()=>bid(i,n),'sl-btn sl-alt'))
 };
 show(i.leading?'Nâng giá tối đa':'Đặt giá tối đa',make('h3',labelOf(i)),countdown('Kết thúc sau',i.end),pair(i.bids?'Giá hiện tại':'Giá khởi điểm',vnd(i.price)),...(i.myMax?[pair('Giới hạn đã đặt',vnd(i.myMax))]:[]),form);
 field.input.focus()
}
function paint(data){
 if(!Array.isArray(data.lots)||!Number.isFinite(data.now))throw Error('service');
 offset=data.now*1000-Date.now();
 state=data;
 if(state.phone?.verified===true)phoneBlocked=false;
 render();tick();syncPhone();
 if(verifyStart&&phoneStage()&&!modal.open){
  verifyStart=false;openPhone()
 }
}
function message(text,good=false){
 notice.textContent=text;notice.classList.toggle('sl-positive',good)
}
function problem(e){
 const text=Object.hasOwn(msg,e.message)?msg[e.message]:msg.service;
 if(e.message==='session'){clearPersonal();message('')}
 if(modal.open)pick('error').textContent=text;
 else message(text);
 if(!state){
  const retry=make('div',undefined,'sl-panel sl-empty');
  retry.append(make('h2','Chưa tải được phiên đấu giá'),p(text),button('Thử lại',()=>e.message==='session'?location.reload():reload(true),'sl-link'));lots.replaceChildren(retry)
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
   message(result,!!i?.leading)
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
  if(!was||force||notice.textContent===msg.service)message('');
  if(was&&logged){
   const byId=new Map(data.lots.map(i=>[i.id,i]));
   const out=was.lots.find(i=>sale(i)&&i.leading&&i.status==='open'&&byId.get(i.id)?.status==='open'&&!byId.get(i.id).leading);
   if(out)message('Bạn đã bị vượt giá ở phiên '+labelOf(out)+'.');
   else if(notice.classList.contains('sl-positive')&&!data.lots.some(i=>active(i)&&i.leading))message('')
  }
 }catch(e){if(seq===readSequence)problem(e)}
 finally{reading=false;pick('refresh').removeAttribute('aria-busy')}
}
root.querySelector('[data-sl="close"]').onclick=()=>{if(!busy)modal.close()};
modal.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
modal.addEventListener('close',()=>{phoneScreen='';phoneSignature='';editing=null;body.replaceChildren();pick('error').textContent='';if(!busy&&Date.now()-lastReload>3000)reload()});
if(new URLSearchParams(location.search).get('quan-tri')==='1'){management();return}
if(!logged&&verifyVisit)root.querySelector('[data-scm-account="guest"]').href=loginPath;
pick('refresh').onclick=()=>reload(true);
pick('steps').onclick=priceGuide;
window.addEventListener('pageshow',e=>{if(e.persisted){clearPersonal();reload(true)}});
document.addEventListener('visibilitychange',()=>{if(!document.hidden){tick();reload(true)}});
setInterval(()=>{
 if(document.hidden)return;
 tick();
 const period=phonePolling()?5000:state?.lots.some(i=>i.status==='open')?3000:12000;
 if(Date.now()-lastReload>=period)reload()
},1000);
reload()
})();
