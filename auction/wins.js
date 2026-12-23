(()=>{
'use strict';
const root=document.getElementById('scm-wins'),list=root?.querySelector('#sw-list');
if(!list||root.dataset.mounted)return;
root.dataset.mounted='1';
const account=root.dataset.account,base='https://scm-ai-manager.onrender.com/scm/auction';
const text=(tag,s,cls)=>{
 const e=document.createElement(tag);
 if(s!=null)e.textContent=s;
 if(cls)e.className=cls;
 return e
};
function button(label,fn,cls='sw-link'){
 const b=text('button',label,cls);
 b.type='button';b.addEventListener('click',fn);return b
}
function link(label,path){
 const a=text('a',label,'sw-link');a.href=path;return a
}
const vnd=n=>n.toLocaleString('vi-VN')+'₫';
const when=t=>new Date(t*1000).toLocaleString('vi-VN',{dateStyle:'short',timeStyle:'medium',timeZone:'Asia/Ho_Chi_Minh'});
const valid=n=>Number.isSafeInteger(n)&&n>0;
const owned=i=>i?.sale===true&&i.winner===true;
const amount=i=>i.due??i.price;
const messages={
 session:'Phiên đăng nhập đã thay đổi. Hãy tải lại trang để xác minh tài khoản.',
 service:'Giỏ thắng đấu giá đang cập nhật.',
 changed:'Giỏ hàng đã thay đổi. Hãy kiểm tra lại từng món trước khi thanh toán.',
 discount:'Hãy gỡ mã giảm giá hoặc ưu đãi trong giỏ trước khi thanh toán món đấu giá.',
 separate:'Trong giỏ có món thắng khác hoặc khoản cọc cũ. Hãy kiểm tra giỏ và thanh toán từng phiên riêng.',
 pending:'SCM đang kiểm tra giao dịch. Nếu đã chuyển khoản, đừng chuyển lại.',
 review:'SCM đang đối soát giao dịch. Nếu đã chuyển khoản, đừng chuyển lại.',
 retry:'Chưa xác nhận được lần thêm trước. Hãy tải lại trang và kiểm tra giỏ trước khi tiếp tục.',
 expired:'Đã hết hạn thanh toán. Nếu đã chuyển tiền, hãy liên hệ SCM để đối soát.',
 checkout:'Chưa xác nhận được món thắng. Hãy kiểm tra lại giỏ. Nếu đã chuyển tiền, đừng chuyển lại.',
 offline:'Tạm thời chưa thể thanh toán. Hãy thử cập nhật sau.'
};
let offset=0,version='',controller=null,paying=false,moving=false;
const attempted=new Set(),clock=()=>Math.floor((Date.now()+offset)/1000);
const note=text('p','','sw-notice');
note.setAttribute('role','status');list.after(note);
function fail(reason){throw Error(reason)}
async function request(url,signal,options={}){
 const r=await fetch(url,{cache:'no-store',credentials:'same-origin',referrerPolicy:'no-referrer',redirect:'error',signal,...options});
 if(signal.aborted)fail('session');
 return r
}
async function post(body,signal){
 const r=await request(base+'/v1',signal,{method:'POST',credentials:'omit',headers:{'content-type':'application/json'},body:JSON.stringify(body)});
 const result=await r.json();
 if(!r.ok||result.error)fail(result.error||'service');
 if(body.op!=='challenge'&&result.verified!==true)fail('session');
 return result
}
async function proofForAccount(signal){
 if(!/^[1-9]\d{0,18}$/.test(account))fail('session');
 const {challenge,pages}=await post({op:'challenge'},signal);
 if(!/^[a-f0-9]{48}$/.test(challenge)||!Array.isArray(pages)||pages.length!==2||pages[0]===pages[1]||
    !pages.every(n=>Number.isInteger(n)&&n>=100000000&&n<900000000))fail('service');
 const responses=await Promise.all(pages.map(async n=>{
  const r=await request('/dau-gia?page='+n,signal);
  if(!r.ok)fail('session');
  const signed=(await r.text()).match(/<template id="sl-proof">([0-9]+\.[0-9]+\.[a-f0-9]{64})<\/template>/i)?.[1];
  if(!signed||signed.split('.')[0]!==account||signed.split('.')[1]!==String(n))fail('session');
  return signed
 }));
 return {challenge,responses}
}
function tick(){
 let changed=false;
 for(const timer of list.querySelectorAll('time[data-end]')){
  const remaining=Math.max(0,Number(timer.dataset.end)-clock());
  const digits=[Math.floor(remaining/3600),Math.floor(remaining/60)%60,remaining%60].map(n=>String(n).padStart(2,'0')).join(':');
  timer.textContent=remaining?'Còn '+digits:'Đã hết giờ';
  timer.classList.toggle('sw-soon',remaining<=300);
  if(!remaining&&timer.dataset.done!=='1'){
   timer.dataset.done='1';changed=true;
   const b=timer.closest('article').querySelector('.sw-pay');
   if(b)b.disabled=true
  }
 }
 if(changed)refresh()
}
function paymentHours(i){
 const seconds=i.deadline-i.end;
 if(seconds===86400)return 24;
 if(seconds===43200)return 12;
 return i.paymentHours===24?24:12
}
function card(i){
 const row=text('article',null,'sw-row'),info=text('div',null,'sw-info'),status=text('div',null,'sw-status');
 const prefix=base+'/media/'+i.id+'/';
 if(typeof i.image==='string'&&i.image.startsWith(prefix)&&/^[a-f0-9]{64}\.jpg$/.test(i.image.slice(prefix.length))){
  const img=text('img');img.alt='';img.loading='lazy';img.width=74;img.height=74;img.src=i.image;row.append(img)
 }
 row.append(info,status);
 info.append(text('h3',i.title),text('strong',vnd(amount(i)),'sw-price'));
 const state=i.checkoutStatus;
 if(i.partnerSingle||i.partnerSupply)info.append(text('p',(i.partnerSingle?'Thẻ lẻ':'Kho Supplies')+' · Hàng từ các kho khác nhau sẽ được giao riêng.'));
 if(state==='review'||state==='pending'){
  status.append(text('strong',state==='review'?'SCM đang đối soát':'Chờ xác nhận thanh toán','sw-check'));
  info.append(text('p','Nếu đã chuyển khoản, đừng chuyển lại.'))
 }else if(i.status==='paid'||state==='paid'||i.paid){
  status.append(text('strong','Đã thanh toán','sw-paid'));
  if(i.collectedAt)info.append(text('p',(i.fulfillment==='ship'?'Đã bàn giao vận chuyển lúc ':'Đã nhận hàng lúc ')+when(i.collectedAt)));
  else if(i.fulfillment==='stack')info.append(text('p','Keep Stack · SCM giữ miễn phí tại cửa hàng, không giới hạn thời gian. Bạn có thể nhận sau hoặc gom thêm hàng.'));
  else if(i.fulfillment==='ship')info.append(text('p','Giao đến địa chỉ đã chọn.'))
 }else if(i.status==='expired'||i.deadline<=clock()){
  status.append(text('strong','Đã hết hạn thanh toán','sw-end'))
 }else if(i.status==='won'){
  if(state==null||state==='ready')status.append(button('Thanh toán '+vnd(amount(i)),()=>pay(i),'sw-pay'));
  else status.append(text('strong','Đang chuẩn bị thanh toán','sw-check'))
 }
 if(i.status==='won'&&!i.paid&&state!=='paid'&&valid(i.deadline)&&i.deadline>clock()){
  info.append(text('p','Thanh toán trong '+paymentHours(i)+' giờ từ lúc thắng, trước '+when(i.deadline)+' (giờ Việt Nam)'));
  const timer=text('time');timer.setAttribute('aria-live','off');timer.dataset.end=i.deadline;
  timer.dateTime=new Date(i.deadline*1000).toISOString();status.prepend(timer)
 }
 return row
}
function render(view){
 if(!valid(view.now)||!Array.isArray(view.lots))fail('service');
 offset=view.now*1000-Date.now();
 const wins=view.lots.filter(owned);
 if(wins.some(i=>!valid(amount(i))||!valid(i.deadline)||typeof i.title!=='string'||!/^SCM-[0-9A-F]{12}$/.test(i.id)))fail('service');
 const key=JSON.stringify(wins);
 if(version===key){tick();return}
 version=key;
 const nav=text('div',null,'sw-nav');
 nav.append(link('Xem phiên đấu giá →','/dau-gia'),button('Cập nhật',()=>refresh(true)));
 if(!wins.length){
  list.replaceChildren(text('p','Bạn chưa có món thắng đấu giá.'),nav);return
 }
 const active=wins.filter(i=>i.status==='won').sort((a,b)=>a.deadline-b.deadline);
 const past=wins.filter(i=>i.status!=='won').sort((a,b)=>b.end-a.end);
 const rows=active.map(card);
 if(active.length)rows.push(text('p','Hạn thanh toán tính riêng cho từng món. Không áp dụng mã giảm giá. Khi thanh toán, chọn giao hàng hoặc Keep Stack miễn phí để nhận sau. Sau khi thanh toán, Keep Stack không giới hạn thời gian.','sw-help'));
 if(past.length){
  const history=text('details');history.open=!active.length;
  history.append(text('summary','Lịch sử và Keep Stack ('+past.length+')'),...past.map(card));rows.push(history)
 }
 list.replaceChildren(...rows,nav);tick()
}
function errorMessage(reason,fallback){
 return Object.prototype.hasOwnProperty.call(messages,reason)?messages[reason]:messages[fallback]
}
function failed(reason){
 version='';note.textContent='';
 list.replaceChildren(text('p',errorMessage(reason,'service')),reason==='session'?button('Tải lại trang',()=>location.reload()):button('Kiểm tra lại',()=>refresh(true)))
}
async function refresh(manual=false){
 if(controller||paying||moving||document.hidden||!root.isConnected)return;
 const current=controller=new AbortController(),timer=setTimeout(()=>current.abort(),30000);
 if(manual)note.textContent='';
 try{
  const proof=await proofForAccount(current.signal);
  const view=await post({op:'view',proof},current.signal);
  if(controller===current)render(view)
 }catch(e){if(controller===current)failed(e.message)}
 finally{clearTimeout(timer);if(controller===current)controller=null}
}
function money(raw){
 if(!['number','string'].includes(typeof raw)||!/^\d+(?:\.0+)?$/.test(String(raw))||!Number.isSafeInteger(Number(raw)))fail('changed');
 return Number(raw)
}
function noDiscount(row){
 if(money(row.total_discount??0)||money(row.total_discounts??0)||row.discounts?.length||row.discount_codes?.length||
    row.discount_allocations?.length||row.cart_level_discount_applications?.length)fail('discount')
}
async function readCart(ticket,signal){
 const response=await request('/cart.js',signal);
 if(!response.ok)fail('changed');
 const cart=await response.json();
 const count=money(cart.item_count),total=money(cart.total_price);
 const lines=cart.items??(count?null:[]);
 if((cart.currency&&cart.currency!=='VND')||!Array.isArray(lines))fail('changed');
 noDiscount(cart);
 let units=0,found=false;
 const retail=[];
 for(const line of lines){
  const variant=String(line.variant_id),quantity=money(line.quantity),sku=String(line.sku||'').trim();
  if(!quantity||!/^[1-9]\d*$/.test(variant))fail('changed');
  noDiscount(line);units+=quantity;
  if(variant==='244307329'||/^SCM-(?:AUCTION-HOLD|HOLD|DEPOSIT|TOPUP)/i.test(sku))fail('separate');
  if(variant===ticket.variant){
   if(found||quantity!==1||(sku&&sku!==ticket.sku)||line.requires_shipping===false||Object.keys(line.properties||{}).length)fail('changed');
   if([line.price,line.line_price,line.final_price,line.final_line_price].some(p=>p!=null&&money(p)!==ticket.amount))fail('changed');
   found=true
  }else{
   if(/^SCMA?-WIN-/i.test(sku)||/SCMA?-WIN-|thanh toán phiên SCM-|đặt cọc tham gia đấu giá|nạp ví SCM/i.test(line.title||line.product_title||''))fail('separate');
   retail.push(JSON.stringify([variant,sku,quantity,line.price,line.line_price,line.properties]))
  }
 }
 const subtotal=total-(found?ticket.amount:0);
 if(count!==units||subtotal<0||(!retail.length&&subtotal!==0))fail('changed');
 const retailLines=lines.filter(l=>String(l.variant_id)!==ticket.variant);
 if(retailLines.every(l=>l.line_price!=null||l.price!=null)&&
    retailLines.reduce((sum,l)=>sum+(l.line_price!=null?money(l.line_price):money(l.price)*money(l.quantity)),0)!==subtotal)fail('changed');
 return {found,count:count-Number(found),subtotal,retailLines,snapshot:JSON.stringify([retail.sort(),subtotal,cart.note??'',cart.attributes])}
}
async function checkout(i,signal){
 const proof=await proofForAccount(signal);
 const ticket=await post({op:'winCheckout',lot:i.id,proof},signal);
 if(!valid(ticket.expires)||ticket.expires>i.deadline||ticket.amount!==amount(i)||typeof ticket.variant!=='string'||
    !/^[1-9]\d{0,18}$/.test(ticket.variant)||ticket.variant==='244307329'||!/^SCM-WIN-[0-9A-F]{24}$/.test(ticket.sku))fail('checkout');
 function active(){
  if(signal.aborted||controller?.signal!==signal||document.hidden||!root.isConnected)fail('retry');
  if(clock()>=ticket.expires)fail('expired')
 }
 const before=await readCart(ticket,signal);active();
 // A singles SKU does not identify its seller to the public. Do not infer a parcel count.
 const singles=i.partnerSingle||before.retailLines.some(l=>/^SCM-SI-/.test(l.sku));
 const mixed=singles||before.retailLines.some(l=>/^SCM-SP-/.test(l.sku)!==!!i.partnerSupply);
 if(before.count&&!window.confirm('Thanh toán chung với '+before.count+' sản phẩm trong giỏ ('+vnd(before.subtotal)+') và món thắng '+vnd(ticket.amount)+'?\nTổng tiền hàng '+vnd(before.subtotal+ticket.amount)+', chưa gồm phí giao hàng. Không dùng mã giảm giá.'+(mixed?'\nNếu có hàng từ nhiều kho, mỗi kho sẽ giao riêng. Thanh toán một lần, phí giao hàng không đổi. Keep Stack miễn phí.':''))){
  note.textContent='Đã dừng. Giỏ hàng của bạn vẫn giữ nguyên.';return
 }
 const check=async required=>{
  const c=await readCart(ticket,signal);active();
  if(c.snapshot!==before.snapshot||c.found!==required)fail('changed')
 };
 if(!before.found){
  if(attempted.has(ticket.variant))fail('retry');
  await check(false);
  attempted.add(ticket.variant);
  const r=await request('/cart/add.js',signal,{method:'POST',body:new URLSearchParams({variantId:ticket.variant,quantity:'1'})});
  if(!r.ok)fail('retry')
 }
 await check(true);
 moving=true;location.assign('/checkout')
}
async function pay(i){
 if(paying||moving||document.hidden||clock()>=i.deadline)return;
 controller?.abort();
 const current=controller=new AbortController(),timer=setTimeout(()=>current.abort(),45000);
 paying=true;list.querySelectorAll('button').forEach(b=>b.disabled=true);
 note.textContent='Đang kiểm tra giỏ hàng…';
 try{
  if(navigator.locks)await navigator.locks.request('scm-win-checkout',{ifAvailable:true},lock=>{
   if(!lock)fail('pending');
   return checkout(i,current.signal)
  });
  else await checkout(i,current.signal)
 }catch(e){
  if(controller!==current)return;
  if(['session','pending','review'].includes(e.message))failed(e.message);
  else note.textContent=errorMessage(e.message,'checkout')
 }finally{
  clearTimeout(timer);
  if(controller===current){
   controller=null;paying=false;
   if(!moving){
    list.querySelectorAll('button').forEach(b=>b.disabled=false);
    for(const t of list.querySelectorAll('time[data-done]'))delete t.dataset.done;
    tick()
   }
  }
 }
}
function suspend(){
 controller?.abort();controller=null;version='';paying=false;moving=false;
 list.textContent='Đang kiểm tra phiên thắng…';note.textContent=''
}
window.addEventListener('pagehide',suspend);
window.addEventListener('pageshow',e=>{if(e.persisted){suspend();refresh()}});
document.addEventListener('visibilitychange',()=>{if(document.hidden)suspend();else refresh()});
setInterval(()=>{if(!document.hidden)tick()},1000);
setInterval(()=>refresh(),30000);
refresh()
})();
