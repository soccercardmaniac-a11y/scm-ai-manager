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
const zone='Asia/Ho_Chi_Minh';
const closeFormat=new Intl.DateTimeFormat('en-GB',{timeZone:zone,day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
const whenFormat=new Intl.DateTimeFormat('vi-VN',{dateStyle:'short',timeStyle:'medium',timeZone:zone});
const when=t=>whenFormat.format(t*1000);
const phase=i=>'Phiên '+closeFormat.format(i.end*1000).replace(',','');
const valid=n=>Number.isSafeInteger(n)&&n>0;
const owned=i=>i?.sale===true&&i.winner===true;
const amount=i=>i.due??i.price;
const messages={
 session:'Phiên đăng nhập đã thay đổi. Hãy tải lại trang để xác minh tài khoản.',
 service:'Giỏ thắng đấu giá đang cập nhật.',
 changed:'Giỏ hàng đã thay đổi. Hãy kiểm tra lại từng món trước khi thanh toán.',
 discount:'Hãy gỡ mã giảm giá hoặc ưu đãi trong giỏ trước khi thanh toán món đấu giá.',
 separate:'Giỏ hiện có món thắng khác hoặc khoản cọc cũ. Hãy tách lượt thanh toán đang có trước khi thanh toán phiên này.',
 pending:'SCM đang kiểm tra giao dịch. Nếu đã chuyển khoản, đừng chuyển lại.',
 review:'SCM đang đối soát giao dịch. Nếu đã chuyển khoản, đừng chuyển lại.',
 retry:'Chưa xác nhận được lần thêm trước. Hãy tải lại trang và kiểm tra giỏ trước khi tiếp tục.',
 expired:'Đã hết hạn thanh toán. Nếu đã chuyển tiền, hãy liên hệ SCM để đối soát.',
 checkout:'Chưa xác nhận được món thắng. Hãy kiểm tra lại giỏ. Nếu đã chuyển tiền, đừng chuyển lại.',
 offline:'Tạm thời chưa thể thanh toán. Hãy thử cập nhật sau.'
};
let offset=0,version='',controller=null,paying=false,moving=false,nextClose=0;
const linked=text('div',null,'sw-linked');list.after(linked);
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
  const stamp=remaining?'Còn '+digits:'Đã hết giờ';
  if(timer.textContent!==stamp)timer.textContent=stamp;
  timer.classList.toggle('sw-soon',remaining<=300);
  if(!remaining&&timer.dataset.done!=='1'){
   timer.dataset.done='1';changed=true;
   const b=timer.closest('article').querySelector('.sw-pay,.sw-resume');
   if(b)b.disabled=true
  }
 }
 if(nextClose&&clock()>=nextClose){nextClose=0;changed=true}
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
 const cover=i.image||i.photos?.[0];
 if(typeof cover==='string'&&cover.startsWith(prefix)&&/^[a-f0-9]{64}\.jpg$/.test(cover.slice(prefix.length))){
  const img=text('img');img.alt=i.title;img.loading='lazy';img.width=90;img.height=108;
  img.referrerPolicy='no-referrer';img.addEventListener('error',()=>img.remove(),{once:true});img.src=cover;row.append(img)
 }
 row.append(info,status);
 const title=text('h3');
 title.append(text('span',phase(i),'sw-date'),text('span',' · ','sw-spacer'),text('span',i.title,'sw-title'));
 info.append(title,text('strong',vnd(amount(i)),'sw-price'));
 const state=i.checkoutStatus;
 if(i.partnerSingle||i.partnerSupply)info.append(text('p',(i.partnerSingle?'Thẻ lẻ':'Kho Supplies')+' · Hàng từ các kho khác nhau sẽ được giao riêng.'));
 if(state==='review'||state==='pending'||i.paused){
  status.append(text('strong',state==='pending'?'Chờ xác nhận thanh toán':'SCM đang đối soát','sw-check'));
  info.append(text('p','Nếu đã chuyển khoản, đừng chuyển lại.'));
  if(state==='pending'&&i.status==='won'&&!i.paused&&!i.paid&&i.deadline>clock()){
   info.append(text('p','Nếu chưa chuyển khoản, hãy mở lại đơn đã tạo để xem mã QR. Nếu không thấy mã, liên hệ SCM.'));
   status.append(button('Mở lại đơn thanh toán',()=>pay(i,true),'sw-resume'))
  }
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
  info.append(text('p',paymentHours(i)+' giờ từ lúc thắng · Hạn '+when(i.deadline)+' (giờ Việt Nam)','sw-deadline'));
  const timer=text('time');timer.setAttribute('aria-live','off');timer.dataset.end=i.deadline;
  timer.dateTime=new Date(i.deadline*1000).toISOString();status.prepend(timer)
 }
 return row
}
function render(view){
 if(!valid(view.now)||!Array.isArray(view.lots))fail('service');
 offset=view.now*1000-Date.now();
 // Recheck just after a bid we placed closes, even when the cart started empty.
 nextClose=0;
 for(const i of view.lots){
  if(i.sale&&i.status==='open'&&(i.myMax||i.leading)&&valid(i.end)&&i.end>=view.now&&(!nextClose||i.end+1<nextClose))nextClose=i.end+1
 }
 const wins=view.lots.filter(owned);
 if(wins.some(i=>!valid(amount(i))||!valid(i.end)||!valid(i.deadline)||typeof i.title!=='string'||!/^SCM-[0-9A-F]{12}$/.test(i.id)))fail('service');
 watchCopies(wins);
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
 const rows=[];
 if(active.length){
  rows.push(text('p',active.length+' món tự thêm khi thắng · Không thể xóa hoặc đổi số lượng.','sw-locked'));
  const help=text('aside',null,'sw-help');
  help.append(text('strong','Keep Stack miễn phí · Gom thẻ, gửi một lần'),
   text('p','Thanh toán đúng hạn từng phiên và chọn Keep Stack tại bước giao hàng. SCM giữ thẻ miễn phí, không giới hạn thời gian. Bạn có thể gom các món cùng kho để gửi chung, không cần trả phí vận chuyển cho từng thẻ.'));
  rows.push(help,...active.map(card),text('p','Mỗi phiên có hạn thanh toán riêng. Không áp dụng mã giảm giá.','sw-policy'))
 }
 if(past.length){
  const history=text('details'),previous=list.querySelector('details');
  history.open=!active.length||!!previous?.open;
  let cursor=0;
  const more=button('Xem thêm lịch sử',addPage);
  function addPage(){
   const items=past.slice(cursor,cursor+12);
   cursor+=items.length;
   more.before(...items.map(card));
   if(cursor>=past.length)more.remove()
  }
  history.append(text('summary','Lịch sử và Keep Stack ('+past.length+')'),more);
  history.addEventListener('toggle',()=>{if(history.open&&!cursor)addPage()});
  if(history.open)addPage();
  rows.push(history)
 }
 list.replaceChildren(...rows,nav);tick()
}
function errorMessage(reason,fallback){
 return Object.prototype.hasOwnProperty.call(messages,reason)?messages[reason]:messages[fallback]
}
function failed(reason){
 version='';nextClose=0;watchCopies([]);note.textContent='';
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
// A return from native checkout may leave a *copy* in the browser cart.
// Never infer ownership from a title or DOM position. Match the private win,
// Sapo cart line and product alias before replacing the duplicate controls.
const selector='.main-cart-page .cartpcstyle .ajaxcart__product[data-line]';
let aliases=new Map(),checkCopies,scheduled=0,hasWins=false;
const shadowed=new Set();
function matchRow(row){
 const number=row.dataset.line;
 if(!/^[1-9]\d*$/.test(number))return;
 for(const anchor of row.querySelectorAll('a[href]')){
  let url;
  try{url=new URL(anchor.href)}catch{continue}
  if(url.origin!==location.origin)continue;
  const sku=url.pathname.split('/').filter(Boolean).pop()?.toUpperCase();
  const item=aliases.get(sku);
  if(item)return {row,number,item}
 }
}
function sameCopy(copy,cart){
 const line=cart?.items?.[Number(copy.number)-1];
 return !!line&&String(line.variant_id)===copy.item.checkoutVariant&&line.sku===copy.item.checkoutSku&&
        Number(line.quantity)===1&&Number(line.price??line.line_price)===amount(copy.item)
}
function detachButton(copy){
 const {row,number}=copy;
 if(!row.isConnected||matchRow(row)?.item!==copy.item||row.dataset.line!==number)return;
 const buttons=row.querySelectorAll('a.cart__btn-remove.remove-item-cart[data-line]');
 if(buttons.length===1&&buttons[0].dataset.line===number)return buttons[0]
}
async function currentCart(signal){
 const r=await request('/cart.js',signal);
 if(!r.ok)fail('changed');
 return r.json()
}
function resetCopies(){
 for(const row of shadowed)row.classList.remove('sw-copy');
 shadowed.clear();linked.replaceChildren()
}
const collapsed=new Set();
function collapse(element){
 collapsed.add(element);element.classList.add('sw-empty-retail')
}
function restoreRetail(){
 for(const element of collapsed)element.classList.remove('sw-empty-retail');
 collapsed.clear()
}
function labelRetail(){
 // Native Buy Now lines are separate from wins. Collapse only a proven empty
 // template, never product rows, a cart with controls or a different message.
 restoreRetail();
 if(!hasWins)return;
 const empty=/^(?:giỏ (?:mua ngay|hàng(?: của bạn)?) (?:đang )?trống|(?:bạn )?(?:không|chưa) có sản phẩm(?: nào)?(?: trong giỏ hàng(?: của bạn)?)?)[!.…]*$/i;
 const controls='button,input:not([type=hidden]),select,textarea,[role=button],[contenteditable],[data-line],.ajaxcart__product,#scm-wins';
 const clean=s=>s.trim().replace(/\s+/g,' ');
 for(const section of document.querySelectorAll('.main-cart-page')){
  if(section.querySelector(controls))continue;
  const nodes=document.createTreeWalker(section,NodeFilter.SHOW_TEXT);
  const labels=[];
  let other=false;
  while(nodes.nextNode()){
   const n=nodes.currentNode;
   const value=clean(n.data);
   if(!value||n.parentElement.closest('script,style,template'))continue;
   if(empty.test(value)&&!n.parentElement.closest('a,label'))labels.push(n.parentElement);
   else if(!/^giỏ hàng(?: của bạn)?$/i.test(value))other=true
  }
  if(!labels.length)continue;
  if(other||section.querySelector('a')){
   for(const e of labels)if(!e.children.length&&empty.test(clean(e.textContent)))collapse(e);
   continue
  }
  collapse(section);
  const crumb=section.previousElementSibling;
  if(crumb?.matches('.bread-crumb,.breadcrumb')&&!crumb.querySelector(controls+',a:not([href="/"])')&&
     /^trang chủ\s*[/›>»]?\s*giỏ hàng$/i.test(clean(crumb.textContent)))collapse(crumb)
 }
}
async function reconcile(){
 labelRetail();
 clearTimeout(scheduled);checkCopies?.abort();
 const copies=aliases.size?[...document.querySelectorAll(selector)].map(matchRow).filter(Boolean):[];
 if(!copies.length){resetCopies();return}
 const current=checkCopies=new AbortController(),timer=setTimeout(()=>current.abort(),12000);
 try{
  const cart=await currentCart(current.signal);
  if(current.signal.aborted)return;
  resetCopies();
  for(const copy of copies){
   if(!sameCopy(copy,cart)||!detachButton(copy))continue;
   shadowed.add(copy.row);copy.row.classList.add('sw-copy');
   const box=text('div',null,'sw-summary');
   box.append(text('p',phase(copy.item)+' · '+copy.item.title+' đang được tính trong tổng giỏ bên dưới.'),
    button('Tách lượt thanh toán',()=>separate(copy)));
   linked.append(box)
  }
 }catch{if(checkCopies===current)resetCopies()}
 finally{clearTimeout(timer)}
}
const observer=new MutationObserver(changes=>{
 const area='.main-cart-page,.bread-crumb,.breadcrumb';
 if(!changes.some(c=>(c.target.parentElement?.closest(area)||c.target.closest?.(area))||
     [...c.addedNodes,...c.removedNodes].some(e=>e.matches?.(area)||e.querySelector?.(area))))return;
 clearTimeout(scheduled);scheduled=setTimeout(reconcile,75)
});
function watchCopies(wins){
 observer.disconnect();checkCopies?.abort();clearTimeout(scheduled);
 aliases=new Map(wins.filter(i=>/^SCM-WIN-[0-9A-F]{24}$/.test(i.checkoutSku)&&typeof i.checkoutVariant==='string'&&
  /^[1-9]\d{0,18}$/.test(i.checkoutVariant)&&i.checkoutVariant!=='244307329').map(i=>[i.checkoutSku,i]));
 hasWins=wins.some(i=>i.status==='won'&&!i.paid&&i.checkoutStatus!=='paid'&&i.deadline>clock());
 if(!aliases.size&&!hasWins){restoreRetail();resetCopies();return}
 observer.observe(document.body,{childList:true,characterData:true,subtree:true});
 reconcile()
}
async function separate(copy){
 if(paying||moving||document.hidden||!shadowed.has(copy.row)||!detachButton(copy))return;
 if(!window.confirm('Tách '+phase(copy.item)+' · '+copy.item.title+' khỏi lượt thanh toán chung? Món thắng vẫn ở Giỏ thắng đấu giá và giữ nguyên hạn thanh toán. Các sản phẩm mua ngay vẫn được giữ lại.'))return;
 controller?.abort();
 const current=controller=new AbortController(),timer=setTimeout(()=>current.abort(),18000);
 paying=true;note.textContent='Đang kiểm tra giỏ hàng…';
 async function change(){
  const signal=current.signal;
  const proof=await proofForAccount(signal),view=await post({op:'view',proof},signal);
  if(!view.lots.some(i=>owned(i)&&i.id===copy.item.id&&i.checkoutSku===copy.item.checkoutSku&&i.checkoutVariant===copy.item.checkoutVariant))fail('session');
  const cart=await currentCart(signal),control=detachButton(copy);
  if(signal.aborted||controller!==current||document.hidden||!control||!shadowed.has(copy.row)||!sameCopy(copy,cart))fail('changed');
  // Use Sapo's native action for the one confirmed copy, never a cart reset.
  control.click();
  for(const delay of [250,600,1200,2500]){
   await new Promise(done=>setTimeout(done,delay));
   if(signal.aborted||controller!==current)return;
   const after=await currentCart(signal);
   if(!after.items?.some(i=>String(i.variant_id)===copy.item.checkoutVariant)){
    if(controller!==current)return;
    attempted.delete(copy.item.checkoutVariant);note.textContent='Đã tách lượt thanh toán. Món thắng và hạn thanh toán vẫn được giữ nguyên.';
    await reconcile();return
   }
  }
  fail('changed')
 }
 try{
  if(navigator.locks)await navigator.locks.request('scm-win-checkout',{ifAvailable:true},lock=>{
   if(!lock)fail('pending');
   return change()
  });
  else await change()
 }catch(e){
  if(controller!==current)return;
  if(e.message==='session')failed('session');
  else note.textContent=errorMessage(e.message,'changed')
 }finally{
  clearTimeout(timer);
  if(controller===current){controller=null;paying=false;tick()}
 }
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
   if(/^SCMA?-WIN-/i.test(sku)||/SCMA?-WIN-|thanh toán phiên SCM-|giỏ thắng đấu giá|đặt cọc tham gia đấu giá|nạp ví SCM|^Phiên \d{2}\/\d{2}\/\d{4} \d{2}:\d{2} ·/i.test(line.title||line.product_title||''))fail('separate');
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
// An existing order must never enter the add-to-cart or new checkout path.
async function resumeOrder(i,signal){
 const proof=await proofForAccount(signal);
 const result=await post({op:'winReceipt',lot:i.id,proof},signal);
 if(signal.aborted||controller?.signal!==signal||document.hidden||!root.isConnected)fail('retry');
 const prefix='https://scmhobbystore.com/checkout/thankyou/';
 const url=result.receiptPage;
 if(typeof url!=='string'||!url.startsWith(prefix)||!/^[A-Za-z0-9_-]{8,128}$/.test(url.slice(prefix.length))||
    typeof result.orderNumber!=='string'||!/^\d+$/.test(result.orderNumber)||result.expires!==i.deadline||
    clock()>=result.expires)fail('checkout');
 moving=true;location.assign(url)
}
async function pay(i,resume=false){
 if(paying||moving||document.hidden||clock()>=i.deadline)return;
 controller?.abort();
 const current=controller=new AbortController(),timer=setTimeout(()=>current.abort(),45000);
 paying=true;list.querySelectorAll('button').forEach(b=>b.disabled=true);
 note.textContent=resume?'Đang kiểm tra đơn thanh toán…':'Đang kiểm tra giỏ hàng…';
 const open=resume?resumeOrder:checkout;
 try{
  if(navigator.locks)await navigator.locks.request('scm-win-checkout',{ifAvailable:true},lock=>{
   if(!lock)fail('pending');
   return open(i,current.signal)
  });
  else await open(i,current.signal)
 }catch(e){
  if(controller!==current)return;
  if(resume&&e.message!=='session'){
   note.replaceChildren('Chưa mở được đơn. Hãy bấm Cập nhật hoặc kiểm tra đơn trong ',link('Tài khoản','/account'),'. Nếu đã chuyển khoản, đừng chuyển lại. Nếu cần mã QR, hãy liên hệ SCM.')
  }else if(['session','pending','review'].includes(e.message))failed(e.message);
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
 controller?.abort();controller=null;version='';nextClose=0;paying=false;moving=false;watchCopies([]);
 list.textContent='Đang kiểm tra phiên thắng…';note.textContent=''
}
window.addEventListener('pagehide',suspend);
window.addEventListener('pageshow',e=>{if(e.persisted){suspend();refresh()}});
document.addEventListener('visibilitychange',()=>{if(document.hidden)suspend();else refresh()});
setInterval(()=>{if(!document.hidden)tick()},1000);
// Keep requests sparse on inactive pages. A visible tab also refreshes right
// after the next participated auction closes (tick), or on return from checkout.
setInterval(()=>refresh(),30000);
refresh()
})();
