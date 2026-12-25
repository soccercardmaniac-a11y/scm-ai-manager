(()=>{
 'use strict';
 const path=location.pathname.replace(/\/+$/,'');
 const en=new URLSearchParams(location.search).get('lang')==='en';
 const T=(vi,english)=>en?english:vi;
 const make=tag=>document.createElement(tag);
 function link(url,text){
  return Object.assign(make('a'),{href:url,target:'_blank',rel:'noopener noreferrer',textContent:text});
 }
 function copy(el,bid){
  el.append(bid?T('Khi xác nhận, bạn đồng ý với ','By confirming, you agree to the '):T('Tôi đồng ý với ','I agree to the '),
   link(bid?'/dieu-khoan#dau-gia':'/dieu-khoan',bid?T('điều khoản đấu giá','auction terms'):T('điều khoản sử dụng','terms of use')),
   T(' và đã đọc ',' and have read the '),link('/chinh-sach',T('chính sách bảo mật','privacy policy')),'.');
 }
 if(path==='/dau-gia'){
  const body=document.querySelector('#sl-modal #sl-body');
  if(!body)return;
  function notice(){
   if(body.querySelector('.sc81-agree'))return;
   const confirm=body.querySelector(':scope > button.sl-btn:not(.sl-alt)');
   if(!confirm||!(confirm.id==='sl-batch-confirm'||['Xác nhận đặt giá','Confirm bid'].includes(confirm.textContent.trim())))return;
   const note=make('p');note.className='sc81-agree';copy(note,true);confirm.before(note);
  }
  new MutationObserver(notice).observe(body,{childList:true});
  notice();return;
 }
 const register=path==='/account/register';
 if(!register&&path!=='/cart')return;
 const win='#scm-wins #sw-list :is(button.sw-pay,button.sw-submit)';
 const retail='.main-cart-page :is(button,input[type=submit],input[type=button],a[href])';
 const signup='form :is(button[type=submit],input[type=submit])';
 const controls=new Map();
 function checkout(el){
  if(el.closest('#scm-wins,.ajaxcart__product'))return false;
  if(el.tagName==='A')return el.origin===location.origin&&/^\/checkout\/?$/.test(el.pathname);
  return el.matches('.cart__btn-proceed-checkout,[name=checkout],[formaction="/checkout"]')||
   /^(sang thanh toán|tiến hành thanh toán|thanh toán|checkout)$/i.test((el.textContent||el.value||'').trim());
 }
 function signupButton(el){
  const f=el.form;
  return f&&f.querySelector('input[name="Phone" i]')&&f.querySelector('input[name="email" i]')&&
   el.matches('[data-scm-submit],[value="Đăng ký"],#customer_register [type=submit]');
 }
 function attach(anchor){
  const old=controls.get(anchor);
  if(old?.isConnected)return old;
  const label=make('label'),box=make('input'),span=make('span');
  label.className='sc81-accept';box.type='checkbox';box.autocomplete='off';
  // Only the signup form uses native constraint validation. Cart forms can also update quantities.
  if(register)box.required=true;
  else box.setAttribute('aria-required','true');
  copy(span,false);label.append(box,span);anchor.before(label);
  controls.set(anchor,box);return box;
 }
 function find(){
  const targets=new Set([...document.querySelectorAll(register?signup:retail)].filter(register?signupButton:checkout));
  if(!register){
   const pay=document.querySelector(win);
   if(pay)targets.add(pay.closest('.sw-batch,article')||pay);
  }
  for(const [anchor,box] of controls)if(!targets.has(anchor)){
   box.closest('label')?.remove();controls.delete(anchor);
  }
  for(const anchor of targets)attach(anchor);
 }
 function guard(event){
  const btn=event.type==='submit'?event.submitter:event.target.closest?.('button,input,a');
  if(!btn)return;
  let anchor=btn;
  if(!register&&btn.matches(win)){
   const first=document.querySelector(win);
   anchor=first.closest('.sw-batch,article')||first;
  }else if(register?!btn.matches(signup)||!signupButton(btn):!btn.matches(retail)||!checkout(btn))return;
  const box=attach(anchor);
  if(box.checked)return;
  event.preventDefault();event.stopImmediatePropagation();
  box.focus();
  box.setCustomValidity(T('Vui lòng đọc và đồng ý với điều khoản để tiếp tục.','Please agree to the terms to continue.'));
  box.reportValidity();box.setCustomValidity('');
 }
 find();
 // Ignore text-only countdown updates. A new cart or new checkout control starts unchecked.
 new MutationObserver(changes=>{
  if(changes.some(c=>[...c.addedNodes,...c.removedNodes].some(n=>n.nodeType===1)))find();
 }).observe(document.body,{childList:true,subtree:true});
 window.addEventListener('click',guard,true);
 window.addEventListener('submit',guard,true);
})();
