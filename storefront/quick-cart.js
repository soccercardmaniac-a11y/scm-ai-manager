// Adds only explicit, single-option retail forms. A fresh Sapo read confirms every write.
(()=>{
 'use strict';
 if(!/^\/(?:collections\/)?(?:football-cards|single-cards)\/?$/.test(location.pathname))return;
 const en=new URLSearchParams(location.search).get('lang')==='en';
 const t=(vi,eng)=>en?eng:vi;
 const add=t('Thêm vào giỏ hàng','Add to cart'),view=t('Xem giỏ hàng','View cart');
 const retry=t('Chưa thể kiểm tra giỏ hàng. Vui lòng thử lại.','Could not check your cart. Please try again.');
 const verify=t('Chưa xác nhận được. Hãy kiểm tra giỏ hàng.','Could not confirm. Please check your cart.');
 const limited=t('Không đủ hàng để thêm.','Not enough stock.');
 const lockName='scm-win-checkout';
 let queue=Promise.resolve();
 async function request(path,opts={}){
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),10000);
  try{
   const r=await fetch(path,{cache:'no-store',credentials:'same-origin',redirect:'error',referrerPolicy:'no-referrer',signal:controller.signal,...opts});
   if(opts.method==='POST')return r.status;
   if(!r.ok)throw Error();
   return await r.json()
  }finally{clearTimeout(timer)}
 }
 async function read(variant,product){
  const cart=await request('/cart.js');
  const count=Number(cart.item_count),lines=cart.items??(count===0?[]:null);
  if(!/^\d+$/.test(cart.item_count)||!Number.isSafeInteger(count)||!Array.isArray(lines))throw Error();
  let total=0,qty=0;
  for(const line of lines){
   const units=Number(line.quantity);
   if(!Number.isSafeInteger(units)||units<1||!/^\d+$/.test(line.variant_id))throw Error();
   total+=units;
   if(String(line.variant_id)===variant){
    if(line.product_id!=null&&String(line.product_id)!==product)throw Error();
    qty+=units
   }
  }
  if(total!==count)throw Error();
  for(const el of document.querySelectorAll('.s-bag .count_item_pr'))el.textContent=String(count);
  return qty
 }
 function mount(form){
  if(form.dataset.scBound)return;
  const button=form.querySelector('button[type="submit"]');
  if(!button||button.disabled)return;
  form.dataset.scBound='1';
  const link=document.createElement('a'),status=document.createElement('span');
  status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  status.className='sc-quick-state';
  link.href='/cart'+(en?'?lang=en':'');link.hidden=true;link.textContent=view;
  button.textContent=add;form.append(status,link);
  let busy=false;
  function render(message,done=false,showCart=false){
   button.disabled=false;button.textContent=add;
   button.hidden=done;
   link.hidden=!showCart;
   form.removeAttribute('aria-busy');
   form.classList.toggle('sc-full',done);
   form.classList.toggle('sc-ok',done||showCart&&!message);
   status.textContent=message
  }
  async function submit(){
   if(!form.isConnected||document.hidden)return render('');
   const variant=form.elements.variantId?.value,product=form.dataset.product;
   const stock=form.dataset.stock?Number(form.dataset.stock):Infinity;
   if(!/^[1-9]\d{0,18}$/.test(variant)||!/^[1-9]\d{0,18}$/.test(product)||
      product==='100742234'||variant==='244307329'||form.elements.quantity?.value!=='1'||
      stock!==Infinity&&(!Number.isSafeInteger(stock)||stock<1))return render(limited);
   const before=await read(variant,product);
   if(before>=stock)return render(t('Đã có trong giỏ hàng.','Already in your cart.'),true,true);
   if(!form.isConnected||document.hidden||variant!==form.elements.variantId?.value)return render('');
   // Even if a POST reply is lost, never retry the write blindly.
   const code=await request('/cart/add.js',{method:'POST',body:new URLSearchParams({variantId:variant,quantity:'1'})}).catch(()=>0);
   const after=await read(variant,product).catch(()=>null);
   if(after===before+1)return render(after>=stock?t('Đã thêm vào giỏ hàng.','Added to cart.'):'',after>=stock,true);
   if((code===422||code===409)&&after===before)return render(limited);
   render(verify,false,true)
  }
  form.addEventListener('submit',e=>{
   e.preventDefault();e.stopPropagation();
   if(busy||button.hidden)return;
   busy=true;button.disabled=true;form.setAttribute('aria-busy','true');
   status.textContent='';link.hidden=true;button.textContent=t('Đang thêm…','Adding…');
   const run=()=>navigator.locks?navigator.locks.request(lockName,{ifAvailable:true},lock=>lock?submit():render(retry)):submit();
   queue=queue.then(run).catch(()=>render(retry)).finally(()=>{busy=false})
  });
  window.addEventListener('pageshow',e=>{if(e.persisted&&!busy)render('')})
 }
 function init(){document.querySelectorAll('article.s-tile > form.sc-quick').forEach(mount)}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});else init()
})();
