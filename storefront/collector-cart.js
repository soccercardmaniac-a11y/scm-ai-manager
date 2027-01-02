// Adds only explicit, single-option retail forms. A fresh Sapo read confirms every write.
const mountCollectorCart=(()=>{
 'use strict';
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
 async function inspect(variant,product){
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
  return {qty,total,lines,amount:cart.total_price}
 }
 const read=async(variant,product)=>(await inspect(variant,product)).qty;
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
 }
 // "Buy now" targets a quantity, unlike Add to cart, which increments it.
 // A signed-in shopper uses the same verified checkout as offers and wins.
 const cartPath='/cart'+(en?'?lang=en':''),numberId=x=>/^[1-9]\d{0,18}$/.test(x);
 const ready=p=>p?.available===true&&p.order===false&&!p.lead&&!p.shareCode&&
  !p.categories?.includes('pre-order')&&numberId(p.id)&&!['100742234','100249666','101907332'].includes(String(p.id));
 let working=false;
 async function locked(action){
  if(working)return;
  working=true;
  try{
   if(navigator.locks)await navigator.locks.request(lockName,{ifAvailable:true},lock=>lock?action():message(retry));
   else await action()
  }catch{message(retry)}finally{working=false}
 }
 function review(p,v,qty,cart){
  const solo=cart.qty===qty&&cart.total===qty&&cart.lines.length===1;
  const dialog=el('dialog','','sx sx-purchase'),heading=el('h2',t('Mua ngay','Buy now'));
  dialog.setAttribute('aria-label',heading.textContent);
  const close=button(t('Đóng','Close'),()=>dialog.close());
  const actions=el('div','','sx-purchase-actions');
  dialog.append(heading,el('strong',[p.title,v.label].filter(Boolean).join(' · ')),el('p',t('Số lượng trong giỏ','Quantity in cart')+' × '+cart.qty));
  actions.append(close);
  if(solo){
   const line=el('label'),check=el('input'),terms=el('span');
   check.type='checkbox';check.required=true;check.autocomplete='off';
   const link=(path,title)=>Object.assign(a(path,title),{target:'_blank',rel:'noopener noreferrer'});
   terms.append(t('Tôi đồng ý với ','I agree to the '),link('/dieu-khoan',t('điều khoản sử dụng','terms of use')),
    t(' và đã đọc ',' and have read the '),link('/chinh-sach',t('chính sách bảo mật','privacy policy')),'.');
   line.append(check,terms);
   if(cart.amount>0)dialog.append(el('b',money(cart.amount)));
   dialog.append(line);
   const pay=button(t('Thanh toán','Checkout'),async()=>{
    if(!check.reportValidity()||working)return;
    pay.disabled=true;
    await locked(async()=>{
     const latest=await inspect(String(v.id),String(p.id));
     if(!dialog.open||!check.checked||document.hidden)return;
     if(latest.qty!==qty||latest.total!==qty||latest.lines.length!==1||cart.amount!==latest.amount){
      location.assign(cartPath);return
     }
     location.assign('/checkout')
    });
    pay.disabled=false
   },'sx-btn sx-go');
   actions.append(pay)
  }else{
   dialog.append(el('p',cart.qty!==qty?
    t('Số lượng trong giỏ khác với số lượng bạn chọn. Hãy kiểm tra trước khi thanh toán.','Please review the different quantity in your cart.'):
    t('Giỏ còn món khác. Đăng nhập để chọn riêng món này hoặc xem lại giỏ trước khi thanh toán.','Your cart contains other items. Sign in to select this item separately or review your cart.')));
   if(!member&&cart.qty===qty)dialog.append(a(login(cartPath+'#buy-now-'+v.id+'-'+qty),t('Đăng nhập','Sign in')));
   actions.append(a(cartPath,view,'sx-btn sx-go'))
  }
  dialog.append(actions);document.body.append(dialog);
  dialog.onclose=()=>dialog.remove();dialog.showModal()
 }
 function mountBuy(form,p){
  if(!form||!ready(p)||form.dataset.sxPurchase||form.dataset.product&&form.dataset.product!==String(p.id))return;
  const detail=form.id==='add-to-cart-form';
  const submit=form.querySelector(detail?'.btn-cart':'button[type="submit"],button.btn-cart');
  if(!submit||(!detail&&submit.disabled))return;
  const wrapper=detail?submit.closest('.flex-quantity'):submit.parentElement;
  if(!wrapper)return;
  const host=detail&&document.querySelector('#scm-offers[data-product]');
  if(host&&host.dataset.product!==String(p.id))return;
  const stock=new Map();
  if(host)for(const item of host.querySelector('template')?.content.querySelectorAll('[data-variant]')||[]){
   const d=item.dataset;
   stock.set(d.variant,d.available==='0'?0:d.tracked==='1'?Number(d.stock):Infinity)
  }
  function selected(){
   const id=form.elements.variantId?.value;
   const v=p.variants?.find(x=>String(x.id)===id);
   const max=stock.get(id)??(form.dataset.stock?Number(form.dataset.stock):Infinity);
   if(!numberId(id)||['244307329','246378251'].includes(id)||!v?.available||!(v.price>1)||!(max>0))return;
   return {v,id,max,qty:Number(form.elements.quantity?.value??'1')}
  }
  if(!detail&&(!selected()||p.variants.length!==1))return;
  let buy=detail&&wrapper.querySelector('button.btn-buy-now');
  if(!buy){
   buy=el('button',t('Mua ngay','Buy now'));buy.type='button';
   if(detail){
    const div=el('div','','btn-mua');div.append(buy);
    submit.parentElement.after(div)
   }else submit.after(buy)
  }
  form.dataset.sxPurchase='1';
  wrapper.classList.add(detail?'sx-detail-pair':'sx-pair');
  buy.classList.add('sx-buy-now');submit.classList.add('sx-add-btn');
  if(en)buy.textContent='Buy now';
  if(!detail){submit.dataset.short=t('Thêm vào giỏ','Add to cart');submit.setAttribute('aria-label',add)}
  const refresh=()=>{
   const hide=submit.hidden||!selected()||detail&&submit.disabled;
   const target=detail?buy.parentElement:buy;
   target.classList.toggle('sx-unavailable',hide);
   if(!detail)buy.disabled=submit.disabled
  };
  refresh();
  new MutationObserver(refresh).observe(submit,{attributes:true,attributeFilter:['hidden','disabled']});
  if(detail){
   form.addEventListener('input',refresh);
   form.addEventListener('change',()=>{refresh();requestAnimationFrame(refresh)});
   form.addEventListener('click',()=>requestAnimationFrame(refresh));
   const field=form.elements.variantId;
   if(field?.nodeType)new MutationObserver(refresh).observe(field,{attributes:true,subtree:true,attributeFilter:['selected','value']})
  }
  // Capture the theme's existing Buy now before its default whole-cart redirect.
  form.addEventListener('click',async e=>{
   if(!buy.contains(e.target))return;
   e.preventDefault();e.stopImmediatePropagation();
   if(working||submit.disabled||submit.hidden||buy.disabled||!form.reportValidity())return;
   const choice=selected();
   if(!choice)return message(limited);
   const {id,v,qty,max}=choice,product=String(p.id);
   if(!Number.isSafeInteger(qty)||qty<1||qty>9999||qty>max)return message(limited);
   const stable=()=>form.isConnected&&!document.hidden&&selected()?.id===id&&selected()?.qty===qty;
   buy.setAttribute('aria-busy','true');
   try{
    await locked(async()=>{
     let cart=await inspect(id,product);
     if(!stable())return;
     if(cart.qty<qty){
      const code=await request('/cart/add.js',{method:'POST',body:new URLSearchParams({variantId:id,quantity:String(qty-cart.qty)})}).catch(()=>0);
      cart=await inspect(id,product).catch(()=>null);
      if(!cart||cart.qty!==qty)return message([409,422].includes(code)?limited:verify)
     }
     if(!stable())return message(verify);
     if(member&&cart.qty===qty)location.assign(cartPath+'#buy-now-'+id+'-'+qty);
     else review(p,v,qty,cart)
    })
   }finally{buy.removeAttribute('aria-busy')}
  },true)
 }
 mount.ready=ready;
 mount.buyNow=mountBuy;
 return mount;
})();
