// Sapo Web order form. Only the dedicated SCM tab accepts these commands.
// No site cookies, network calls, customer details or arbitrary buttons cross this boundary.
(()=>{
 'use strict';
 if(location.origin!=='https://scmgroup.mysapo.net'||window!==window.top||
    !/^#scm-spx-(desk|print)-[a-f0-9]{32}$/.test(location.hash)||!globalThis.chrome?.runtime?.onMessage)return;
 const initial=location.href;
 const {clean,vnd}=scmDiscount;
 const txt=n=>(n?.innerText||'').normalize('NFC').replace(/\s+/g,' ').trim();
 const visible=e=>e?.isConnected&&e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden'&&!e.closest('[hidden],[inert],[aria-hidden=true]');
 const all=(root,sel)=>[...(root?.querySelectorAll(sel)||[])].filter(visible);
 const one=nodes=>nodes.length===1?nodes[0]:null;
 const usable=e=>visible(e)&&!e.matches(':disabled')&&!e.closest('[aria-disabled=true],[aria-busy=true]');
 const match=(root,label,sel='span,div,b,p,h1,h2,h3,h4,h5,h6,label,strong')=>one(all(root,sel).filter(n=>
   clean(txt(n))===clean(label)&&![...n.children].some(child=>clean(txt(child))===clean(label))));
 const button=(root,label)=>match(root,label,'button[type=button]');
 const field=(root,label)=>one(all(root,'input').filter(e=>[...(e.labels||[])].some(l=>clean(txt(l))===clean(label))||
    clean(e.getAttribute('aria-label'))===clean(label)));
 const delay=ms=>new Promise(r=>setTimeout(r,ms));
 const fail=message=>{throw Object.assign(new Error(message),{safe:true})};
 const check=(ok,msg)=>{if(!ok||location.href!==initial)fail(msg||'Phiếu đã thay đổi. Kiểm tra lại đơn trên Sapo.')};
 const wait=async fn=>{
  for(let i=0;i<36;i++){
   if(location.href!==initial)return null;
   const result=fn();if(result)return result;
   await delay(180)
  }
  return null
 };
 function scope(){
  const h=match(document,'Đẩy qua đối tác vận chuyển');
  for(let el=h?.parentElement;el&&el!==document.body;el=el.parentElement){
   if(/yêu cầu đóng gói/.test(clean(txt(el))))return null;
   if(field(el,'Khối lượng')&&field(el,'Tiền thu hộ COD')&&/vận chuyển tích hợp/.test(clean(txt(el))))return el;
  }
  return null
 }
 function details(root,label){
  const h=match(root,label);const value=txt(h?.parentElement);
  return value.startsWith(label)?value.slice(label.length).replace(/^ *:? */,'').trim():''
 }
 function weightUnit(f){
  for(let el=f?.parentElement,n=0;el&&n<5;el=el.parentElement,n++){
   const value=clean(txt(el));
   if(/^(?:khối lượng )?g$/.test(value))return 1;
   if(/^(?:khối lượng )?kg$/.test(value))return 1000;
  }
 }
 function set(f,n){
  check(usable(f)&&!f.readOnly&&!f.validity.badInput&&['number','text','tel'].includes(f.type));
  if(String(n)===f.value)return;
  f.focus();
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(f,String(n));
  f.dispatchEvent(new Event('input',{bubbles:true}));
  f.dispatchEvent(new Event('change',{bubbles:true}));f.blur()
 }
 const zero=d=>/^0\s*(?:₫|đ)?$/.test(clean(field(d,'Tiền thu hộ COD')?.value));
 function spx(d){
  return d&&/spx express chỉ nhận|spx express\s*-\s*chuẩn/.test(clean(txt(d)))&&
   field(d,'Gói dịch vụ')?.value==='standard'&&field(d,'Mã giảm giá')?.getAttribute('role')==='combobox'
 }
 function choose(d){
  const quick=one(all(d,'span').filter(e=>clean(txt(e))==='spx express - chuẩn'&&
   !e.closest('a,button')&&/spx express - chuẩn\s*:\s*[\d,.]+[đ₫]/.test(clean(txt(e.parentElement)))));
  if(quick)return quick;
  // Confirm the service within the SPX-specific row. 'Chuẩn' alone is not a carrier.
  return one(all(d,'input[type=radio]').filter(f=>{
   if(!usable(f)||clean(txt(f.closest('label')))!=='chuẩn'||f.closest('button,a'))return false;
   for(let p=f.parentElement,n=0;p&&p!==d&&n<9;p=p.parentElement,n++){
    if(p.querySelectorAll('input[type=radio]').length!==1)break;
    if(/^spx express chuẩn (?:[\d.,]+[₫đ] ?){1,2}$/.test(clean(txt(p))))return true
   }
   return false
  }))
 }
 function price(d){
  const fee=vnd(details(d,'Phí vận chuyển'));
  return Number.isSafeInteger(fee)&&fee>=0&&fee<=50000000?fee:null
 }
 const ready=()=>{const d=scope();return spx(d)&&zero(d)&&usable(field(d,'Mã giảm giá'))&&
   usable(button(d,'Gửi yêu cầu vận chuyển'))&&price(d)!==null&&!all(d,'[role=status],[aria-busy=true]').length&&d};
 const digits=f=>/^\d+(?:[,.]\d{3})*$/.test(f?.value)?Number(f.value.replace(/\D/g,'')):null;
 function inspect(job){
  const d=ready(),g=field(d,'Khối lượng'),ins=field(d,'Bảo hiểm hàng hóa'),box=field(d,'Mã giảm giá');
  check(d&&g&&Number(g.value)*weightUnit(g)===job.grams&&g.validity.valid&&
   field(d,'Shop trả')?.checked&&!field(d,'Khách trả')?.checked&&
   !field(d,'Thu phí từ chối nhận đơn')?.checked&&!field(d,'Gửi hàng tại bưu cục')?.checked&&
   !box.matches('[aria-invalid=true]')&&!all(d,'[role=alert]').length,
   'Kiểm tra cân nặng, COD 0đ, Shop trả, phí từ chối nhận và lựa chọn lấy hàng trên Sapo.');
  const insured=ins?.checked?digits(field(d,'Giá trị bảo hiểm')):0;
  check(ins&&(!ins.checked||insured===job.goods),'Giá trị bảo hiểm khác giá trị cả kiện. Kiểm tra trên Sapo.');
  const sizes=['Dài','Rộng','Cao'].map(k=>Number(field(d,k)?.value));
  const dimensions=sizes.every(v=>Number.isFinite(v)&&v>0)?sizes.join(' × ')+' cm':'';
  const pickup=details(d,'Địa chỉ lấy hàng chi tiết').slice(0,140);
  const pickupTime=txt(field(d,'Thời gian lấy hàng')?.parentElement).slice(0,95);
  const email=!!field(d,'Gửi Email vận chuyển')?.checked;
  const total=price(d),voucher=box.value.trim();
  check(voucher.length<=90&&!/[<>]/.test(voucher));
  // Keep the draft fingerprint inside this content script, including destination,
  // pickup time, insurance, service and all enabled controls.
  const snapshot=JSON.stringify([txt(d),all(d,'input,select,textarea').map(f=>[f.value,f.checked])]);
  return {total,voucher,insured,dimensions,pickup:pickupTime?pickup+' · '+pickupTime:pickup,email,snapshot}
 }
 function estimate(item,base){
  if(!usable(item))return null;
  const [code,...rest]=txt(item).split(/\s+-\s+/);
  const label=clean(rest.join(' - '));
  if(!code||code.length>90||!label||scmDiscount.unavailable(label))return null;
  const min=label.match(/(?:cho đơn từ|đơn tối thiểu)\s+([\d.,]+\s*[đ₫])/);
  if(min&&vnd(min[1])>base)return null;
  const flat=label.match(/^đồng giá ([\d.,]+\s*[đ₫])(?: - |$)/);
  const amount=flat?vnd(flat[1]):null;
  const saving=flat&&amount>0?base-amount:scmDiscount.saving(label,base);
  return {code,saving,label}
 }
 async function discount(job,base){
  const box=field(scope(),'Mã giảm giá');
  check(usable(box)&&!box.value.trim(),'Sapo đã chọn mã. Kiểm tra lại trên Sapo.');
  box.focus();box.dispatchEvent(new MouseEvent('mousedown',{bubbles:true,button:0}));box.click();
  const options=await wait(()=>{
   const l=one(all(document,'[role=listbox]'));
   if(l&&!all(l,'[role=status],[aria-busy=true]').length&&all(l,'[role=option]').length)return l;
   if(/không (?:có|tìm thấy) (?:mã giảm giá|mã khả dụng)/.test(clean(txt(scope())))||
      (l&&/không (?:có|tìm thấy) (?:dữ liệu|kết quả)/.test(clean(txt(l)))))return 'empty';
  });
  check(options,'Chưa đọc được ưu đãi SPX. Vui lòng kiểm tra trên Sapo.');
  if(options==='empty'){box.blur();return}
  const offers=all(options,'[role=option]').map(el=>({el,offer:estimate(el,base)})).filter(r=>r.offer);
  check(offers.every(r=>Number.isSafeInteger(r.offer.saving)),'Có mã chưa rõ điều kiện. Kiểm tra trên Sapo trước khi đặt.');
  offers.sort((a,b)=>b.offer.saving-a.offer.saving);
  const best=offers[0];
  if(!best||best.offer.saving<=0){box.blur();return}
  check(usable(best.el)&&price(scope())===base);
  best.el.click();
  const apply=await wait(()=>{const d=scope(),a=button(d,'Áp dụng');return field(d,'Mã giảm giá')?.value===best.offer.code&&usable(a)&&a});
  check(apply);apply.click();
  const after=await wait(()=>{const d=ready();return d&&price(d)===base-best.offer.saving&&field(d,'Mã giảm giá').value===best.offer.code});
  check(after,'SPX chưa xác nhận đúng cước sau giảm. Vui lòng kiểm tra trên Sapo.')
 }
 let draft=null;
 async function quote(job){
  draft=null;
  const open=await wait(()=>scope()||button(document,'Đẩy vận chuyển'));
  check(open,'Mở Sapo bằng tài khoản SCM có quyền giao hàng.');
  if(!scope()){
   check(usable(open)&&match(document,'Yêu cầu đóng gói','button'));
   open.click()
  }
  let d=await wait(scope);check(d,'Không mở được mẫu vận chuyển. Kiểm tra đơn Sapo.');
  let cod=field(d,'Tiền thu hộ COD');
  if(cod?.value===''&&!/[1-9]/.test(cod.placeholder)&&!/[1-9]/.test(cod.defaultValue))set(cod,0);
  check(zero(d),'COD chưa bằng 0đ. Dừng để kiểm tra thanh toán.');
  const f=field(d,'Khối lượng'),unit=weightUnit(f);
  check(unit&&job.grams>0&&!(unit===1000&&job.grams%1000&&f.type!=='number'),'Không xác định được đơn vị cân nặng.');
  set(f,job.grams/unit);
  await delay(1050);
  d=await wait(()=>{const n=scope();return n&&zero(n)&&(spx(n)||choose(n)||button(n,'Chọn đối tác khác'))&&n});
  check(d,'Sapo chưa báo cước. Kiểm tra địa chỉ, cân nặng và kho lấy hàng.');
  if(!spx(d)){
   const other=button(d,'Chọn đối tác khác');
   if(usable(other))other.click();
   const option=await wait(()=>choose(scope()));
   check(option,'Không có dịch vụ SPX Chuẩn cho địa chỉ này.');
   option.click();
  }
  d=await wait(ready);
  check(d,'Sapo chưa xác nhận SPX Chuẩn. Kiểm tra lại hãng, địa chỉ và cước.');
  const value=field(d,'Giá trị bảo hiểm');
  if(field(d,'Bảo hiểm hàng hóa')?.checked&&digits(value)!==job.goods){
   set(value,job.goods);await delay(900);
  }
  d=await wait(ready);check(d);
  const base=inspect(job).total;
  check(base>0);
  await discount(job,base);await delay(350);
  const info=inspect(job);
  check(info.total<=base&&(!info.voucher||info.total<base),'Chưa xác minh được mã hoặc cước của SPX.');
  const {snapshot,...out}=info;
  draft={snapshot,base,total:info.total,id:job.quoteId,grams:job.grams,goods:job.goods,until:Date.now()+180000};
  return {ok:true,...out,base,discount:base-info.total}
 }
 function verify(job){
  check(draft&&draft.id===job.quoteId&&job.grams===draft.grams&&job.goods===draft.goods&&job.total===draft.total&&
    Date.now()<draft.until&&inspect(job).snapshot===draft.snapshot,'Báo giá đã thay đổi. Lấy lại cước trước khi gửi.');
  const submit=button(scope(),'Gửi yêu cầu vận chuyển');
  check(usable(submit)&&!submit.form&&!submit.closest('a[href]'));
  return submit
 }
 async function handle(job){
  const print=job.action==='print';
  check(location.pathname==='/admin/'+(print?'shipments/'+job.shipment:'orders/'+job.order)&&
   location.hash==='#scm-spx-'+(print?'print-':'desk-')+job.binding);
  if(job.action==='quote')return quote(job);
  if(job.action==='verify'){verify(job);return {ok:true}}
  if(job.action==='submit'){
   const button=verify(job);draft=null;button.click();
   return {ok:true}
  }
  if(job.action==='label'){
   const link=await wait(()=>one(all(document,'a[href]').filter(a=>a.origin===location.origin&&/^\/admin\/shipments\/[1-9]\d*$/.test(a.pathname))));
   check(link,'Không xác định được một phiếu giao hàng duy nhất. Chọn phiếu tại Sapo.');
   return {ok:true,shipment:link.pathname.split('/').pop()}
  }
  if(print){
   const b=await wait(()=>button(document,'In phiếu'));
   check(usable(b)&&clean(txt(document.body)).includes(clean(job.tracking)),
    'Đã mở phiếu. Đối chiếu đúng mã vận đơn, sau đó bấm In phiếu.');
   b.click();return {ok:true}
  }
  fail('Yêu cầu không hợp lệ.')
 }
 let busy=false;
 chrome.runtime.onMessage.addListener((job,sender,reply)=>{
  if(sender.id!==chrome.runtime.id||location.href!==initial)return;
  if(job.action==='ready'){reply({ok:true,printing:location.hash.startsWith('#scm-spx-print-')});return}
  if(busy){reply({ok:false,message:'Đang xử lý phiếu.'});return}
  busy=true;
  handle(job).then(reply,err=>reply({ok:false,message:err?.safe===true?err.message.slice(0,200):'Kiểm tra lại biểu mẫu trên Sapo.'})).finally(()=>{busy=false});
  return true
 })
})();
