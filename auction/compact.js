// Only present a wallet checkout created on /dau-gia. Sapo owns all inputs,
// validation, totals, the final submit button and the bank receipt.
(()=>{
'use strict';
const variant='244307329',sku='SCM-AUCTION-HOLD-20000';
const text=node=>(node?.textContent||'').trim().replace(/\s+/g,' ');
function cartFits(c,t){
 const line=c?.items?.[0];
 return c?.item_count===1&&c.items.length===1&&c.note===t.code&&
  String(line?.variant_id)===variant&&line.quantity===1&&(!line.sku||line.sku===sku)&&
  line.requires_shipping!==true&&(!c.currency||c.currency==='VND')&&Number(c.total_price)===20000&&
  Number(c.total_discount??0)===0&&Number(c.total_discounts??0)===0&&!c.discounts?.length&&!line.discounts?.length
}
function matches(form,t,buyer){
 const find=s=>form.querySelector(s),url=new URL(form.action,location.href);
 const total=text(find('.payment-due__price')).replace(/\s/g,'');
 const email=find('#email')?.value?.trim().toLowerCase();
 return form.method==='post'&&url.origin===location.origin&&/^\/checkout(?:\/|$)/.test(url.pathname)&&
   form.querySelectorAll('tr.product').length===1&&/đặt cọc tham gia đấu giá/i.test(text(find('.product__description__name')))&&
   /^20[.,]?000(?:₫|đ|vnd)?$/i.test(total)&&!!buyer&&email===buyer.trim().toLowerCase()&&
   find('#note')?.value===t.code&&!find('[name="shippingMethod"],[name="shippingAddress"]')&&
   !!find('[name="paymentMethod"][value="7665769"]')&&!!find('#billingName')
}
function compact(form,more,status){
 const d=form.ownerDocument;
 const field=id=>form.querySelector('#'+id);
 const heading=field('billingName').closest('section')?.querySelector('h2');
 const oldTitle=text(heading);
 const province=field('billingProvince');
 const selected=()=>!!province&&/^[1-9]\d*$/.test(province.value)&&!!province.selectedOptions[0]&&!province.selectedOptions[0].disabled;
 const savedProvince=selected()?province.value:null;
 const hidden=[];
 const invalid=()=>form.querySelector('.field--error, .field--invalid, [aria-invalid="true"], .is-invalid')||
    Array.from(form.querySelectorAll('.field__message--error,.invalid-feedback,.error-message,.field-validation-error,.alert--danger'))
     .some(x=>text(x)&&(x.getClientRects().length||(x.closest('.field')&&d.defaultView.getComputedStyle(x).display!=='none')));
 if(invalid()){status.textContent='Vui lòng kiểm tra thông tin Sapo yêu cầu.';return}
 function hide(id,optional){
  const input=field(id),row=input?.closest('.field');
  if(!row||!form.contains(row)||row.querySelector('button[type=submit],input[type=submit],input[type=radio],input[type=checkbox],a[href]'))return;
  if(optional&&input.matches('[required],[aria-required=true],[data-val-required],[data-required=true]'))return;
  if(input.validity?.valid===false)return;
  if([...row.querySelectorAll('input:not([type=hidden]),select,textarea')].some(x=>x!==input&&x.name&&x.name!=='billingPhoneRegion'))return;
  hidden.push([row,row.style.getPropertyValue('display'),row.style.getPropertyPriority('display')]);
  row.style.setProperty('display','none','important')
 }
 for(const id of ['customer-address','billingPhone','billingAddress','billingDistrict','billingWard'])hide(id,true);
 for(const id of ['email','billingName'])if(field(id)?.value.trim())hide(id,false);
 hide('note',false);
 if(savedProvince)hide('billingProvince',false);
 if(!hidden.length)return;
 if(heading&&oldTitle==='Thông tin nhận hàng'&&!heading.children.length)heading.textContent='Thông tin nạp ví';
 status.textContent=province&&!savedProvince?'Chỉ cần chọn tỉnh/thành để Sapo xử lý thanh toán. Không giao hàng.':
   'Nạp vào ví đấu giá. Không giao hàng.';
 more.hidden=false;
 let restored=false;
 function restore(){
  if(restored)return;
  restored=true;
  observer.disconnect();
  for(const [row,value,priority] of hidden)row.style.setProperty('display',value,priority);
  if(heading&&text(heading)==='Thông tin nạp ví')heading.textContent=oldTitle;
  more.hidden=true;
  status.textContent='Đang hiển thị đầy đủ biểu mẫu Sapo. Giữ nguyên mã ghi chú.'
 }
 const observer=new MutationObserver(()=>{
  if(invalid()||!field('billingName')?.value.trim()||!field('email')?.value.trim()||
    (savedProvince&&province.value!==savedProvince))restore()
 });
 observer.observe(form,{childList:true,subtree:true,attributes:true,attributeFilter:['class','aria-invalid','required']});
 more.onclick=restore;
 form.addEventListener('invalid',restore,true);
 return ()=>{observer.disconnect();form.removeEventListener('invalid',restore,true);more.onclick=null}
}
window.scmWalletPanel=function({modal,show,clock,reload,readCart,ticket:t,buyer,view}){
 if(!modal?.open||t?.kind!=='topup'||t.amount!==20000||t.variant!==variant||!buyer||
  !/^SCMA[0-9A-F]{24}$/.test(t.code)||t.status!=='created'||!(clock()<t.expires-1))return false;
 const frame=document.createElement('iframe'),status=document.createElement('p'),bar=document.createElement('div');
 const action=(label,run)=>{
  const b=document.createElement('button');b.type='button';b.textContent=label;
  b.className='sl-link';b.onclick=run;bar.append(b);return b
 };
 frame.title='Thanh toán nạp ví trên Sapo';
 frame.style.cssText='width:100%;height:clamp(260px,calc(90dvh - 166px),760px);border:1px solid #dbe4f0;background:white;border-radius:10px;display:block;visibility:hidden';
 bar.style.cssText='display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap';
 status.setAttribute('role','status');
 status.textContent='Đang mở trang thanh toán của Sapo…';
 const more=action('Xem đầy đủ',null);more.hidden=true;
 const back=action('Đóng và cập nhật ví',()=>modal.close());
 const before=modal.style.cssText;
 let cleanup,stage='initial',ended=false,checking=false;
 const active=()=>!ended&&modal.open&&frame.isConnected;
 function detach(){
  if(ended)return;
  ended=true;clearInterval(timer);clearTimeout(timeout);clearInterval(poll);
  modal.removeEventListener('close',onclose);
  cleanup?.();frame.remove();modal.style.cssText=before
 }
 function onclose(){detach();reload()}
 function finish(message){
  if(!active())return;
  detach();show('Ví đấu giá',Object.assign(document.createElement('p'),{textContent:message}),
    Object.assign(document.createElement('button'),{type:'button',className:'sl-btn',textContent:'Cập nhật ví',onclick:()=>{modal.close();reload()}}));
  reload()
 }
 const expired=()=>clock()>=t.expires;
 const warn='Nếu đã chuyển tiền, không chuyển lại. Hãy kiểm tra lịch sử ví.';
 async function check(){
  if(!active()||checking||document.hidden)return;
  checking=true;
  try{
   const s=await view(),q=s?.wallet?.topup;
   if(!active())return;
   if(!s?.verified||q?.code!==t.code||q.amount!==20000||q.kind!=='topup')return finish('Yêu cầu nạp đã thay đổi. '+warn);
   if(q.status==='paid')return finish('Đã nạp 20.000₫ vào ví SCM. Bạn có thể cọc từ ví cho phiên đã chọn.');
   if(q.status==='waiting'){
    if(stage!=='receipt'&&stage!=='submitted'&&stage!=='ordered')
     return finish('Sapo đã nhận đơn. Vui lòng kiểm tra đơn đã tạo. '+warn);
    stage='ordered';status.textContent='Sapo đã nhận đơn. Chỉ thanh toán một lần.'
   }
   else if(q.status!=='created')finish('Yêu cầu nạp đã đóng hoặc cần đối soát. '+warn)
  }catch{ /* A network error never confirms payment or reopens checkout. */ }
  finally{checking=false}
 }
 function unavailable(){
  if(!active())return;
  if(stage!=='initial')return finish('Chưa thể hiển thị biên nhận. '+warn);
  stage='fallback';frame.style.display='none';frame.removeAttribute('src');more.hidden=true;
  status.textContent='Trình duyệt chưa mở được mẫu rút gọn. Nếu chưa đặt đơn, bạn có thể dùng trang Sapo đầy đủ.';
  const direct=action('Mở trang Sapo',async()=>{
   direct.disabled=true;
   try{
    const s=await view(),q=s?.wallet?.topup;
    if(!s?.verified||q?.code!==t.code||q.status!=='created'||!cartFits(await readCart(),t)||expired())throw Error();
    if(active()&&stage==='fallback')location.assign('/checkout')
   }catch{finish('Hãy kiểm tra lại giỏ và ví SCM. '+warn)}
  })
 }
 frame.addEventListener('load',async()=>{
  if(!active()||stage==='fallback')return;
  let doc;
  try{doc=frame.contentDocument;if(doc?.URL==='about:blank')return}catch{}
  clearTimeout(timeout);
  cleanup?.();cleanup=null;more.hidden=true;
  if(!doc||doc.location.origin!==location.origin){
   if(stage==='initial')return unavailable();
   // Once a customer has submitted, leave the provider's own payment page intact.
   status.textContent=warn;frame.style.visibility='visible';return
  }
  if(stage!=='initial'){
   // Never show a second checkout after an order has been identified.
   if(doc.querySelector('form#checkoutForm')){
    if(stage==='ordered'||stage==='receipt')return finish('Sapo đã nhận đơn. '+warn);
    stage='initial';
    frame.style.visibility='hidden'
   }else{
    stage='receipt';frame.style.visibility='visible';status.textContent=warn;return
   }
  }
  if(!/^\/checkout(?:\/|$)/.test(doc.location.pathname))return finish('Trang thanh toán đã thay đổi. Hãy kiểm tra giỏ và ví SCM.');
  const form=doc.querySelector('form#checkoutForm');
  if(!form)return finish('Không tìm thấy biểu mẫu của yêu cầu nạp này. '+warn);
  stage='checking';
  try{
   if(!cartFits(await readCart(),t)||expired())return finish('Giỏ hàng hoặc thời hạn nạp đã thay đổi. '+warn);
   if(!active()||frame.contentDocument!==doc)return;
   if(!matches(form,t,buyer))return finish('Đơn này không khớp yêu cầu nạp ví SCM. '+warn);
   cleanup=compact(form,more,status);
   if(stage==='checking')stage='form';
   form.addEventListener('submit',()=>{stage='submitted';status.textContent='Đang chờ Sapo xử lý. Chỉ thanh toán một lần.'},{capture:true,once:true});
   frame.style.visibility='visible'
  }catch{finish('Chưa kiểm tra được đơn nạp. '+warn)}
 });
 show('Nạp ví SCM · 20.000₫',status,bar,frame);
 modal.style.cssText+=';width:min(700px,98vw);max-width:98vw;max-height:98dvh;padding:12px';
 modal.addEventListener('close',onclose);
 const timeout=setTimeout(()=>{if(stage==='initial')unavailable()},18000);
 const timer=setInterval(()=>{
  if(!active()){detach();return}
  const sec=t.expires-clock();
  if(sec<=0){finish('Đã hết hạn nạp. '+warn);return}
  back.textContent='Về ví · '+Math.floor(sec/60)+':'+String(sec%60).padStart(2,'0')
 },1000);
 const poll=setInterval(check,7500);
 frame.src='/checkout';
 return true
};
})();
