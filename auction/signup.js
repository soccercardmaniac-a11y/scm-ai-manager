(()=>{
'use strict';
const panel=document.getElementById('scm-signup'),phone=document.getElementById('scm-phone');
const form=phone?.form,submit=form?.querySelector('[data-scm-submit]'),email=form?.querySelector('input[name="email"]');
if(!panel||!form||!email||!submit||!form.contains(panel)||panel.dataset.ready)return;
submit.disabled=true;panel.dataset.ready='1';
phone.removeAttribute('pattern');phone.autocomplete='tel';
const api='https://scm-ai-manager.onrender.com/scm/auction/v1';
const messages={
 phone_invalid:'Nhập số di động Việt Nam bắt đầu bằng 0 hoặc +84.',
 phone_expired:'Mã đã hết hạn. Hãy yêu cầu mã mới.',
 phone_wait:'Vui lòng chờ một phút trước khi yêu cầu mã mới.',
 phone_attempts:'Bạn đã nhập sai quá nhiều lần. Hãy yêu cầu mã mới.',
 phone_code:'Mã chưa đúng. Kiểm tra tin nhắn và nhập lại 6 chữ số.',
 phone_in_use:'Số này đã được sử dụng. Hãy đăng nhập hoặc liên hệ SCM.',
 invalid:'Kiểm tra lại email và số điện thoại.',
 slow:'Bạn đã gửi nhiều yêu cầu. Vui lòng thử lại sau.',
 sms_unavailable:'Chưa gửi được SMS. Vui lòng thử lại sau.',
 service:'Chưa kết nối được với SCM. Kiểm tra mạng rồi thử lại.'
};
function el(tag,text,cls){
 const node=document.createElement(tag);
 if(text)node.textContent=text;
 if(cls)node.className=cls;
 return node
}
const heading=el('strong','Xác minh số điện thoại');
const consent=el('p','Khi yêu cầu mã, bạn đồng ý để SCM chuyển số điện thoại cho eOTP để gửi SMS xác minh tài khoản.');
const send=el('button','Gửi mã qua SMS','su-send'),check=el('button','Xác nhận mã','su-check');
send.type=check.type='button';
const entry=el('div'),label=el('label','Mã xác minh 6 chữ số'),code=el('input'),timer=el('span',null,'su-clock');
label.htmlFor=code.id='scm-signup-code';
code.type='text';code.inputMode='numeric';code.autocomplete='one-time-code';code.maxLength=6;code.placeholder='000000';
const row=el('div',null,'su-row'),status=el('p',null,'su-status');
status.id='scm-signup-status';status.setAttribute('role','status');status.setAttribute('aria-live','polite');
code.setAttribute('aria-describedby',status.id);
submit.setAttribute('aria-describedby',status.id);
row.append(code,check);entry.append(label,row,timer);
panel.replaceChildren(heading,consent,send,entry,status);
let ticket=null,task=null,resendAt=0;
function tell(text,error=false){
 status.textContent=text;
 status.classList.toggle('su-error',error)
}
function fields(){
 const number=phone.value.trim().replace(/[\s().-]/g,'').replace(/^\+84/,'0');
 return {phone:number,email:email.value.trim().toLowerCase()}
}
function valid(input){
 return /^0[35789]\d{8}$/.test(input.phone)&&/^[^@\s]+@[^@\s]+\.[a-z]{2,63}$/.test(input.email)&&email.validity.valid
}
function matches(record){
 const current=fields();
 return record.phone===current.phone&&record.email===current.email&&valid(current)
}
function reset(text){
 const running=task;
 task=null;ticket=null;code.value='';submit.disabled=true;
 if(running)running.control.abort();
 tell(text,!!text)
}
function remaining(until){return Math.max(0,Math.ceil((until-Date.now())/1000))}
function update(){
 if((ticket&&!matches(ticket))||(task&&!matches(task)))reset('Email hoặc số điện thoại đã thay đổi. Hãy xác minh lại.');
 if(ticket&&!task&&!remaining(ticket.until))reset(ticket.confirmed?'Lượt xác minh đã hết hạn. Hãy xác minh lại trước khi đăng ký.':messages.phone_expired);
 const verified=!!ticket?.confirmed;
 const wait=remaining(resendAt);
 submit.disabled=!verified||!!task;
 panel.classList.toggle('su-done',verified);
 heading.textContent=verified?'Đã xác minh số điện thoại':'Xác minh số điện thoại';
 consent.hidden=send.hidden=verified;
 entry.hidden=verified||!ticket;
 code.disabled=check.disabled=entry.hidden||!!task;
 check.textContent=task?.op==='signupConfirm'?'Đang kiểm tra…':'Xác nhận mã';
 send.disabled=!!task||!!wait||verified;
 send.textContent=task?.op==='signupRequest'?'Đang gửi…':wait?'Gửi lại sau '+wait+' giây':ticket?'Gửi lại mã':'Gửi mã qua SMS';
 const seconds=ticket?remaining(ticket.until):0;
 timer.textContent=entry.hidden?'':'Mã hết hạn sau '+Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0')
}
function deadline(reply){
 if(!Number.isSafeInteger(reply.now)||reply.now<=0||!Number.isSafeInteger(reply.expires)||reply.expires<=reply.now)throw Error('phone_expired');
 return Date.now()+1000*(reply.expires-reply.now)
}
async function request(confirm){
 update();
 if(task||ticket?.confirmed)return;
 if(!confirm&&remaining(resendAt))return;
 if(confirm&&!ticket)return;
 const input=fields();
 if(!valid(input)){
  const badMail=!email.validity.valid||!/^[^@\s]+@[^@\s]+\.[a-z]{2,63}$/.test(input.email);
  tell(badMail?'Nhập email hợp lệ trước khi yêu cầu mã.':messages.phone_invalid,true);
  (badMail?email:phone).focus();return
 }
 if(confirm&&!/^\d{6}$/.test(code.value)){tell('Nhập đủ 6 chữ số trong SMS.',true);code.focus();return}
 phone.value=input.phone;email.value=input.email;
 const op=confirm?'signupConfirm':'signupRequest';
 const payload=confirm?{op,id:ticket.id,code:code.value}:{op,...input};
 const current={...input,op,control:new AbortController()};
 task=current;update();tell(confirm?'Đang kiểm tra mã…':'Đang yêu cầu mã xác minh…');
 const timeout=setTimeout(()=>current.control.abort(),50000);
 let focusCode=false;
 try{
  const response=await fetch(api,{method:'POST',credentials:'omit',cache:'no-store',referrerPolicy:'no-referrer',redirect:'error',
   headers:{'content-type':'application/json'},body:JSON.stringify(payload),signal:current.control.signal});
  const reply=await response.json();
  if(current!==task)return;
  if(!matches(current)){reset('Email hoặc số điện thoại đã thay đổi. Hãy xác minh lại.');return}
  if(!response.ok||reply?.error)throw Error(reply?.error||'service');
  const until=deadline(reply);
  if(confirm){
   if(reply.confirmed!==true)throw Error('service');
   ticket={...input,until,confirmed:true};
   tell('Hoàn tất các trường còn lại rồi nhấn Đăng ký.')
  }else{
   if(typeof reply.id!=='string'||!/^[a-f0-9]{32}$/i.test(reply.id))throw Error('service');
   ticket={...input,until,confirmed:false,id:reply.id};
   resendAt=Date.now()+60000;focusCode=true;
   tell('Đã gửi mã tới số kết thúc bằng '+input.phone.slice(-3)+'. Không chia sẻ mã với người khác.')
  }
  code.value=''
 }catch(e){
  if(current!==task)return;
  const reason=Object.prototype.hasOwnProperty.call(messages,e.message)?e.message:'service';
  if(reason==='phone_wait')resendAt=Date.now()+60000;
  if(['phone_expired','phone_attempts','phone_in_use'].includes(reason))ticket=null;
  if(confirm||!ticket)code.value='';
  focusCode=confirm&&!!ticket;
  tell(messages[reason],true)
 }finally{
  clearTimeout(timeout);
  if(task===current){task=null;update();if(focusCode&&!entry.hidden)code.focus()}
 }
}
function ready(){
 update();
 if(ticket?.confirmed&&!task&&matches(ticket)&&remaining(ticket.until)){
  phone.value=ticket.phone;email.value=ticket.email;return true
 }
 if(!task&&!status.classList.contains('su-error'))tell('Xác minh số điện thoại trước khi đăng ký.',true);
 return false
}
send.addEventListener('click',()=>request(false));
check.addEventListener('click',()=>request(true));
for(const field of [phone,email])for(const event of ['input','change'])field.addEventListener(event,update);
form.addEventListener('keydown',event=>{
 if(event.key!=='Enter'||event.isComposing||event.target===send||event.target===check)return;
 if(event.target===code){event.preventDefault();event.stopImmediatePropagation();request(true);return}
 if(!ready()){event.preventDefault();event.stopImmediatePropagation()}
},true);
window.addEventListener('submit',event=>{
 if(event.target===form&&!ready()){event.preventDefault();event.stopImmediatePropagation()}
},true);
const nativeSubmit=HTMLFormElement.prototype.submit;
form.submit=()=>{if(ready())nativeSubmit.call(form)};
form.addEventListener('reset',()=>{reset('');update()});
window.addEventListener('pagehide',()=>{reset('');update()});
window.addEventListener('pageshow',update);
document.addEventListener('visibilitychange',update);
setInterval(update,1000);update()
})();
