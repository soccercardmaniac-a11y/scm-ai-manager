// SCM. Everything on this page is fetched again from the verified owner endpoint.
// Customer proofs are transient, never sent in URLs or written to storage.
const endpoint='https://scm-ai-manager.onrender.com/scm/auction/desk';
const css=__SCM_CSS__;
const esc=s=>String(s??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const cash=n=>Number(n).toLocaleString('vi-VN')+'₫';
const categories={auto:'Tự nhận diện theo tên',box:'Box',pack:'Pack',single:'Thẻ lẻ',supplies:'Phụ kiện (Supplies)',other:'Khác'};
const date=t=>t?new Date(t*1000).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',dateStyle:'short',timeStyle:'medium'}):'Chưa đặt';
const closing=i=>date(i.throughDay?i.stop-1:i.stop);
const vn=t=>t?new Date((t+25200)*1000).toISOString().slice(0,16):'';
const stamp=s=>s?Date.parse(s+':00+07:00')/1000:null;
const jpeg='data:image/jpeg;base64,';
const states={oldtest:'Thử cũ · Chờ hoàn',testing:'Đang thử cọc',finished:'Đã kết thúc',draft:'Bản nháp',archived:'Lưu trữ',preview:'Đang giới thiệu',expired:'Hết hạn',open:'Đang đấu',upcoming:'Sắp mở',won:'Có người thắng',empty:'Không có giá',cancelled:'Đã hủy',pending:'Chờ duyệt',approved:'Chờ chuyển tiền',rejected:'Đã từ chối',sent:'Đã chuyển',revoked:'Khách đã hủy',held:'Đang giữ',applied:'Đã khấu trừ',returned:'Đã hoàn ví',created:'Đã tạo',waiting:'Đang chờ',review:'Cần đối soát',paid:'Đã thanh toán',unpaid:'Chờ thanh toán'};
const errors={session:'Phiên đăng nhập đã hết. Hãy đăng nhập lại bằng tài khoản quản lý.',forbidden:'Tài khoản này không có quyền quản lý.',storage:'Chưa kết nối được ổ lưu trữ.',invalid:'Kiểm tra lại thông tin vừa nhập.',offline:'Chưa mở được phiên. Hãy kiểm tra kết nối dịch vụ đấu giá và tải lại trang.',missing:'Không tìm thấy dữ liệu. Hãy tải lại trang.',changed:'Dữ liệu đã thay đổi. Hãy cập nhật lại trước khi tiếp tục.',locked:'Hãy ẩn bản giới thiệu trước khi sửa. Phiên đã lên lịch được khóa nội dung.',photo:'Ảnh không hợp lệ. Hãy chọn ảnh JPG, PNG hoặc WebP khác.',duplicate_photo:'Đã có ảnh này. Mỗi ảnh chỉ cần tải một lần.',photo_required:'Thêm ít nhất một ảnh trước khi đăng.',disk:'Ổ lưu ảnh sắp đầy. Hãy kiểm tra dung lượng trên máy chủ.',time:'Kiểm tra giờ mở và giờ chốt. Giờ chốt phải sau giờ mở và chưa trôi qua.',minimum:'Giá khởi điểm phải từ 0₫ và nằm trong giới hạn cho phép.',duplicate:'Thao tác hoặc mã giao dịch đã được ghi nhận. Hãy cập nhật lại.',slow:'Thao tác quá nhanh. Hãy đợi một phút rồi thử lại.',variant:'Kiểm tra mã SKU, tồn kho và giá bán trên Sapo.',invalid_product:'Nhập mã sản phẩm Sapo bằng số.',not_published:'Sản phẩm thanh toán chưa hiển thị trên Sapo.',already_used:'Sản phẩm này đã dùng để thanh toán phiên khác.',payment_started:'Khách đã bắt đầu thanh toán.',service:'Chưa xác nhận được kết quả. Hãy kiểm tra lại danh sách trước khi thực hiện lại.'};
const paths={add:'M5 12h14M12 5v14',back:'m10 5-7 7 7 7M3 12h18',search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM15 15l6 6',refresh:'M21 5v6h-6M3 19v-6h6M20 10a8 8 0 0 0-15-2M4 14a8 8 0 0 0 15 2',upload:'M4 15v5h16v-5M12 16V3m-5 5 5-5 5 5',card:'M5 3h14v18H5zM8 15h8M8 18h4M8 6h8v6H8z',lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3',eye:'M2 12Q12 -3 22 12Q12 27 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',next:'m9 5 7 7-7 7',check:'m4 12 5 5L20 6',close:'M6 6l12 12M6 18 18 6'};
const icon=k=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[k]}"/></svg>`;
const btn=(op,text,cls='',id='',ico='',disabled=false)=>`<button type="button" data-act="${esc(op)}" data-id="${esc(id)}" class="${cls}" ${disabled?'disabled':''}>${ico?icon(ico):''}${esc(text)}</button>`;
const badge=s=>`<span class="badge ${esc(s)}">${esc(states[s]||s)}</span>`;
const paymentBadge=s=>s==='expired'?'<span class="badge expired">Hết hạn</span>':badge(s);
const who=cid=>btn('customer','Khách #'+cid,'link',cid);
const stat=(name,val)=>`<div><small>${esc(name)}</small><b>${esc(val)}</b></div>`;
const grid=(titles,rows)=>rows.length?`<div class="scroll"><table><thead><tr>${titles.map(t=>'<th>'+esc(t)+'</th>').join('')}</tr></thead><tbody>${rows.map(cols=>'<tr>'+cols.map(val=>'<td>'+val+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`:'<p class="muted pad">Chưa có dữ liệu.</p>';
const illustration=`<svg viewBox="0 0 160 112" class="cards" aria-hidden="true">
<ellipse cx="80" cy="99" rx="62" ry="5" fill="#eaf0f8"/><g stroke-width="2" stroke-linejoin="round">
<g transform="rotate(-17 67 59)"><rect x="34" y="18" width="52" height="74" rx="6" fill="#bfe9e6" stroke="#148980"/><rect x="40" y="24" width="40" height="62" rx="3" fill="none" stroke="#fff"/></g>
<g transform="rotate(15 99 60)"><rect x="75" y="17" width="54" height="76" rx="6" fill="#b9d5ff" stroke="#1460d2"/><rect x="81" y="23" width="42" height="64" rx="3" fill="#e1efff" stroke="#fff"/></g>
<rect x="52" y="9" width="56" height="82" rx="6" fill="white" stroke="#173459"/><rect x="58" y="15" width="44" height="57" rx="3" fill="#145ad7"/>
<path d="M58 54 96 15h6v13L58 71z" fill="#3178ed"/><path d="m80 27 5 10 11 2-8 8 2 11-10-5-10 5 2-11-8-8 11-2z" fill="white"/><path d="M60 81h26m6 0h7" stroke="#173459" stroke-linecap="round"/><path d="M17 35h10m-5-5v10M131 11h12m-6-6v12" stroke="#148980" stroke-linecap="round"/></g></svg>`;

// File.type may be blank or a generic value in mobile share sheets. Inspect
// the file first and use the browser's decoder to orient and flatten it.
function readBlob(blob,mode){
 return new Promise((resolve,reject)=>{
  const reader=new FileReader();
  reader.onload=()=>resolve(reader.result);
  reader.onerror=reader.onabort=()=>reject(Error('photo_read'));
  reader[mode](blob)
 })
}
async function photoType(file){
 if(!file.size)throw Error('photo_read');
 if(file.size>20*1024*1024)throw Error('photo_size');
 const head=String.fromCharCode(...new Uint8Array(await readBlob(file.slice(0,32),'readAsArrayBuffer')));
 if(head.startsWith('\xff\xd8\xff'))return 'image/jpeg';
 if(head.startsWith('\x89PNG\r\n\x1a\n'))return 'image/png';
 if(head.startsWith('RIFF')&&head.slice(8,12)==='WEBP')return 'image/webp';
 if(head.slice(4,8)==='ftyp'){
  const brand=head.slice(8,12);
  if(['avif','avis'].includes(brand))return 'image/avif';
  if(['heic','heix','hevc','hevx','mif1','msf1'].includes(brand))return 'image/heic'
 }
 throw Error('photo_format')
}
function openImage(src){
 return new Promise((resolve,reject)=>{
  const im=new Image();
  im.onload=()=>resolve(im);im.onerror=()=>reject(Error('photo_decode'));
  im.src=src
 })
}
async function compress(file){
 const type=await photoType(file);
 const blob=file.type===type?file:file.slice(0,file.size,type);
 let url,image,canvas;
 try{
  try{url=URL.createObjectURL(blob);image=await openImage(url)}
  catch{
   try{image=await openImage(await readBlob(blob,'readAsDataURL'))}
   catch{throw Error(type==='image/heic'?'photo_heic':'photo_decode')}
  }
  const w=image.naturalWidth,h=image.naturalHeight;
  if(Math.min(w,h)<32)throw Error('photo_dimensions');
  canvas=document.createElement('canvas');
  for(const [edge,q] of [[1600,.84],[1440,.80],[1280,.78],[1120,.76],[1024,.72],[900,.69],[800,.66]]){
   const k=Math.min(1,edge/Math.max(w,h));
   canvas.width=Math.round(w*k);canvas.height=Math.round(h*k);
   if(Math.min(canvas.width,canvas.height)<32)throw Error('photo_dimensions');
   const ctx=canvas.getContext('2d');
   if(!ctx)continue;
   ctx.fillStyle='white';ctx.fillRect(0,0,canvas.width,canvas.height);
   ctx.drawImage(image,0,0,canvas.width,canvas.height);
   const encoded=canvas.toDataURL('image/jpeg',q);
   if(!encoded.startsWith(jpeg))continue;
   const result=encoded.slice(jpeg.length);
   if(result&&result.length*3/4<=(edge<=800?220:124)*1024)return result
  }
  throw Error('photo_bytes')
 }finally{
  if(canvas){canvas.width=0;canvas.height=0}
  if(image)image.removeAttribute('src');
  if(url)URL.revokeObjectURL(url)
 }
}

export async function mount(host,ticket){
 if(window.self!==window.top)throw Error('session');
 const params=new URLSearchParams(location.search),section=params.get('muc');
 const en=params.get('lang')==='en',cardsPath='/account?muc=the-order'+(en?'&lang=en':'');
 if(section==='the-order'&&!['/account','/account/'].includes(location.pathname))return location.replace(cardsPath);
 const root=host.attachShadow({mode:'open'});
 const $=selector=>root.querySelector(selector);
 root.innerHTML=`<style></style><section aria-label="Quản lý đấu giá"><main tabindex="-1"><p>Đang tải danh sách phiên…</p></main><div id="notice" role="status" hidden></div><dialog aria-labelledby="question"></dialog></section>`;
 $('style').textContent=css;
 const main=$('main'),dialog=$('dialog'),notice=$('#notice');
 if(section==='mcp'){
  const mod=await import('./mcp.js?v=1');
  return mod.mount(main,ticket,endpoint)
 }
 let data,tab=section==='xac-minh'?'phones':section==='thanh-toan'?'dues':section==='keep-stack'?'kept':section==='doi-soat-cu'?'older':'lots',filter='',search='',current=null,photos=[],busy=false,dirty=false,expired=false;
 Object.assign(errors,{
  orders_unavailable:'Chưa đọc được đơn Sapo. Hãy cập nhật lại trước khi đánh dấu thẻ.',
  card_refresh:'Chưa xác nhận được dấu tick. Hãy cập nhật lại để kiểm tra trước khi thử tiếp.',
  stock_code:'Nhập mã kho riêng cho từng thẻ. Dùng chữ không dấu, số, khoảng trắng, dấu chấm, gạch ngang hoặc gạch dưới.',
  stock_conflict:'Mã kho hoặc thẻ đã được giữ cho một tin khác. Kiểm tra lại mã và ảnh trước khi gán.',
  partner_inactive:'Đối tác không còn hoạt động. Hãy cập nhật lại danh sách.',
  partner_category:'Loại sản phẩm phải trùng với nhóm hàng của đối tác.',
  review:'Chưa thể xác nhận do giao dịch cần đối soát. Hãy kiểm tra lại đơn Sapo và thanh toán ngân hàng.',
  review_changed:'Thông tin đã thay đổi. Hãy tải lại trước khi xử lý.',
  review_sapo:'Chưa kết nối được Sapo. Hãy đối chiếu lại đơn trước khi tiếp tục.',
  review_order:'Thông tin đơn không khớp hoặc có giao dịch khác. Hãy đối chiếu với Sapo.',
  review_paid:'Đơn đã có giao dịch, không thể hủy.',
  review_unpaid:'Chưa có xác nhận đã thanh toán trên Sapo.',
  review_cancel:'Sapo chưa xác nhận hủy. Đối chiếu lại đơn trước khi tiếp tục.',
  review_wait:'Đang đối soát, hãy tải lại sau.',
  review_reference:'Mã giao dịch phải có 6–80 ký tự, chỉ gồm chữ không dấu, số, dấu chấm, gạch dưới, gạch chéo hoặc gạch ngang.',
  review_duplicate:'Mã giao dịch đã được dùng. Hãy đối chiếu lại sao kê và đơn Sapo trước khi duyệt.',
  confirm:'Hãy kiểm tra thông tin và xác nhận lại thao tác.',
  pending:'Giao dịch đang xử lý. Vui lòng đối soát lại trước khi tiếp tục.',
  photo_format:'Định dạng ảnh chưa được hỗ trợ. Hãy chọn JPG, PNG hoặc WebP.',
  photo_read:'Không đọc được dữ liệu ảnh. Hãy tải ảnh gốc về thiết bị rồi chọn lại.',
  sheet_box:'Danh sách box gần nhất đã thay đổi. Chưa đăng phiên.',
  time_conflict:'Đã có phiên khác chốt vào giờ này. Chưa đăng phiên mới.',
  sheet_slab:'Danh sách slab quá hạn đã thay đổi. Hãy xem lại danh sách.',
  photo_size:'Ảnh vượt quá 20 MB. Hãy chọn bản nhỏ hơn.',
  photo_heic:'Trình duyệt chưa đọc được ảnh HEIC này. Hãy xuất ảnh sang JPEG rồi chọn lại.',
  photo_decode:'Trình duyệt không mở được ảnh này. Hãy thử bản gốc hoặc xuất lại dưới dạng JPEG.',
  photo_dimensions:'Ảnh quá nhỏ hoặc quá dài. Sau khi thu gọn, mỗi cạnh cần ít nhất 32 px.',
  photo_bytes:'Không nén được ảnh trong giới hạn lưu. Hãy chọn bản có độ phân giải thấp hơn.',
  photo_total:'Tổng dung lượng quá lớn. Hãy lưu từng nhóm ảnh nhỏ hơn.',
  photo_count:'Mỗi phiên chỉ nhận tối đa 4 ảnh.',
 });
 let pending=null,timer,boundary,seq=0;
 function tell(message,bad=false){
  clearTimeout(timer);notice.hidden=false;notice.className=bad?'bad':'';
  notice.textContent=message;timer=setTimeout(()=>notice.hidden=true,bad?9500:4500)
 }
 function fail(e){
  const key=e.message,text=errors[key]||errors.service;
  if(['session','forbidden'].includes(key)){
   expired=true;seq++;data=current=pending=null;photos=[];dirty=false;
   dialog.close();dialog.replaceChildren();
   main.innerHTML=`<div class="panel empty"><h2>${esc(text)}</h2><a class="button" href="${section==='the-order'?esc(cardsPath):'/dau-gia?quan-tri=1'}">Tải lại</a></div>`
  }else tell(text,true)
 }
 async function api(op,args={},write=false){
  const proof=await ticket(write);
  if(expired||!proof)throw Error('session');
  const stop=new AbortController(),timeout=setTimeout(()=>stop.abort(),op==='publishSlabs'?240000:['publishDec25','previewSlabs'].includes(op)?160000:35000);
  try{
   const response=await fetch(endpoint,{method:'POST',body:JSON.stringify({...args,op,proof}),headers:{'content-type':'application/json'},credentials:'omit',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer',signal:stop.signal});
   const json=await response.json();
   if(!response.ok||json.error)throw Error(json.error||'service');
   if(expired)throw Error('session');
   return json
  }finally{clearTimeout(timeout)}
 }
 async function change(op,args){
  const value=JSON.stringify([op,args]);
  if(pending?.value!==value)pending={key:crypto.randomUUID(),value};
  const result=await api(op,{...args,key:pending.key,confirm:op},true);
  pending=null;return result
 }
 async function run(fn){
  if(busy||expired)return;
  busy=true;notice.hidden=true;main.inert=true;main.setAttribute('aria-busy','true');
  try{await fn()}catch(e){fail(e)}
  finally{busy=false;main.inert=false;main.removeAttribute('aria-busy')}
 }
 function ask(title,text,button,kind='',field=''){
  dialog.innerHTML=`<h2 id="question">${esc(title)}</h2><p class="lines">${esc(text)}</p><form method="dialog">${field}<div class="bar right"><button value="no" formnovalidate type="button" id="no">${button?'Quay lại':'Đóng'}</button>${button?`<button class="${kind||'primary'}" value="yes" type="submit">${esc(button)}</button>`:''}</div></form>`;
  $('#no').onclick=()=>dialog.close('no');dialog.returnValue='no';
  // Let the owner read the amount and scope before opening the phone keyboard.
  if(dialog.querySelector('[name="manualReference"]')){
   $('#question').tabIndex=-1;$('#question').autofocus=true
  }
  return new Promise(resolve=>{
   dialog.onclose=()=>{const result=dialog.returnValue==='yes'?{value:$('#reference')?.value.trim()}:null;dialog.replaceChildren();resolve(result)};
   dialog.showModal()
  })
 }
 const back=`<a class="back" href="/dau-gia">${icon('back')}Trang đấu giá</a>`;
 const add=()=>btn('add','Tạo phiên','primary','','add');
 function head(title,actions='',home=false){
  return `<header><div>${home?back:btn('list','Danh sách phiên','link','','back')}<h1>${esc(title)}</h1></div><div class="bar">${actions}</div></header>`
 }
 function page(html){
  clearTimeout(boundary);seq++;main.innerHTML=html;
  if(host.getBoundingClientRect().top<0)host.scrollIntoView({block:'start'})
 }
 function noItems(title,text='',action=''){
  return `<div class="empty">${illustration}<h2>${esc(title)}</h2>${text?'<p>'+esc(text)+'</p>':''}${action}</div>`
 }
 function showTabs(){
  const n=data.withdrawals.filter(w=>['pending','approved'].includes(w.status)).length;
  const d=data.items.filter(i=>i.status==='won'&&!i.paid||i.checkoutStatus==='review'||i.canBanWinner||i.waitReconciliation||i.canRelist).length;
  const k=data.items.filter(i=>kept(i)&&!i.collectedAt).length;
  const links=[['lots','Phiên đấu giá',0],['dues','Thanh toán',d],['kept','Keep Stack',k]];
  if(data.phones&&data.phoneMode!=='contact')links.splice(2,0,['phones','Xác thực SĐT',data.phones.filter(r=>r.stage==='queued').length]);
  if(data.review.length)links.push(['older','Đối soát cũ',data.review.length]);
  if(data.withdrawals.length)links.push(['withdraw','Rút tiền cũ',n]);
  return '<nav aria-label="Mục quản lý">'+links.map(([key,t,n])=>`<button type="button" data-act="tab" data-id="${key}" aria-pressed="${key===tab}">${t}${n?' <span>'+n+'</span>':''}</button>`).join('')+'</nav>'
 }
 function storageInfo(){
  const h=data.housekeeping;
  if(!h||!h.totalMiB||tab!=='lots')return '';
  const free=Number(h.freeMiB),used=Math.round(100*(1-free/h.totalMiB));
  const warning=h.state!=='ready'?'Cần kiểm tra tác vụ dọn ảnh.':h.level==='critical'?'Sắp đầy. Tạm hạn chế tải ảnh để bảo vệ dữ liệu phiên và đơn hàng.':h.level==='warning'?'Dung lượng còn thấp. Hệ thống đã tăng tần suất dọn ảnh.':'';
  const when=h.lastRun?'Lần gần nhất '+date(h.lastRun)+' · Đã dọn '+Number(h.removedFiles)+' ảnh.':'';
  return `<details class="capacity" ${warning?'open':''}><summary>Ổ lưu trữ · Còn ${free} / ${Number(h.totalMiB)} MiB <progress max="100" value="${used}" aria-label="Dung lượng đã dùng"></progress></summary>
   ${warning?'<b>'+warning+'</b>':''}
   <p>${when} ${h.nextRun?'Lần tiếp theo '+date(h.nextRun)+'.':''}</p>
   <p>Ảnh phiên cũ đủ điều kiện được dọn tự động. Đơn hàng, lịch sử trả giá và dữ liệu đối soát được giữ lại.</p>
  </details>`
 }
 function list(){
  current=null;photos=[];dirty=false;
  if(tab==='phones'&&data.phoneMode==='contact')tab='lots';
  const notice=data.live&&data.saleMode?'':`<div class="info">${icon('lock')}<div><b>Tạm ngừng mở phiên mới.</b> Bạn vẫn có thể lưu nháp và đăng giới thiệu.</div></div>`;
  const boxes=data.live&&data.repeatBoxes?btn('boxSet','Xem lịch 6 box ngày 30/12'):'';
  const partners=data.saleMode?btn('assignPartner','Gán đối tác')+btn('slabs','Chuyển slab sang Mua ngay')+boxes:'';
  page(head('Quản lý đấu giá','<a class="button" href="/dau-gia?quan-tri=1&muc=mcp">Trợ lý SCM</a><a class="button" href="/dau-gia?doi-tac=1">Quản lý đối tác</a>'+partners+btn('refresh','Cập nhật','','','refresh')+add(),true)+showTabs()+notice+(data.live&&data.dec25?'<div class="bar">'+btn('dec25','Xem lịch 34 phiên ngày 25/12')+'</div>':'')+storageInfo()+'<div id="pane"></div>');
  if(tab==='phones'&&data.phones)return phoneList();
  if(tab==='older')return previousPayments();
  if(tab==='dues')return paymentList();
  if(tab==='kept')return keptList();
  if(tab==='withdraw'&&data.withdrawals.length)return withdrawals();
  $('#pane').innerHTML=`<section class="panel">${data.items.length?`<div class="tools"><label class="search">${icon('search')}<input type="search" aria-label="Tìm phiên" placeholder="Tên sản phẩm, mã phiên hoặc đối tác" value="${esc(search)}" id="search"></label><select id="status" aria-label="Trạng thái phiên">${['','all','draft','preview','upcoming','open','won','paid','empty','cancelled','expired','archived'].map(s=>`<option value="${s}" ${s===filter?'selected':''}>${s==='all'?'Tất cả trạng thái':s?states[s]:'Phiên cần theo dõi'}</option>`).join('')}</select></div>`:''}<div id="results"></div></section>`;
  if($('#search')){
   $('#search').oninput=e=>{search=e.target.value;rows()};
   $('#status').onchange=e=>{filter=e.target.value;rows()}
  }
  rows()
 }
 async function getPhoto(item,key){
  const result=await api('photo',{id:item.id,photo:key});
  return jpeg+result.image
 }
 function rows(start=0){
  const norm=v=>String(v).toLowerCase().normalize('NFD').replace(/\p{Diacritic}/gu,'').replaceAll('đ','d');
  const query=norm(search.trim());
  const review=i=>i.checkoutStatus==='review'||i.waitReconciliation||i.canBanWinner||i.canRelist||i.relistConflict;
  const pending=i=>i.status==='won'&&!i.paid||review(i);
  const track=i=>i.phase!=='archived'&&(pending(i)||['draft','preview','open','upcoming'].includes(i.status)||
    i.status!=='cancelled'&&i.photos.length&&i.stop>data.now-86400);
  const priority=i=>i.status==='open'?0:i.status==='upcoming'?1:pending(i)?2:i.phase==='draft'||i.phase==='preview'?3:4;
  const matches=data.items.filter(i=>{
   if(filter&&filter!=='all'&&i.status!==filter)return false;
   if(query)return norm(i.title+' '+i.id+' '+(i.partnerName||'')+' '+(i.stockCode||'')).includes(query);
   return filter||track(i)
  });
  if(!filter&&!query)matches.sort((a,b)=>priority(a)-priority(b)||(priority(a)===0?a.stop-b.stop:priority(a)===1?a.start-b.start:0));
  const perPage=100,results=matches.slice(start,start+perPage);
  const here=++seq;
  if(!results.length){
   if(data.items.length&&!filter&&!query){
    $('#results').innerHTML=noItems('Không có phiên cần theo dõi','Tìm theo tên, mã phiên hoặc xem lại lịch sử.','<button type="button" id="history">Xem tất cả phiên</button>');
    $('#history').onclick=()=>{filter='all';list()};return
   }
   $('#results').innerHTML=filter||search?noItems('Không có phiên phù hợp','',btn('reset','Bỏ bộ lọc')):noItems('Tạo phiên đấu giá đầu tiên','Thêm ảnh, giá khởi điểm và thời gian đấu. SCM tự tính bước giá.',btn('add','Thêm sản phẩm đấu giá','primary','','add'));
   return
  }
  $('#results').innerHTML=results.map((i,k)=>`<button type="button" class="row" data-act="detail" data-id="${esc(i.id)}"><span class="thumb" id="thumb${k}">${icon('card')}</span><span class="name"><b>${esc(i.title)}</b><small>${esc(i.id)}${i.partnerName?" · "+esc(i.partnerName):""}</small></span>${badge(i.practice&&i.status==='open'?'oldtest':i.pilot?(i.status==='open'?'testing':i.status==='empty'?'finished':i.status):i.status)}<span><small>${i.pilot?'Cọc mỗi người':i.bids?'Giá công khai':'Khởi điểm'}</small><b>${cash(i.pilot?i.deposit:i.price)}</b></span><span><small>${i.status==='upcoming'?'Giờ mở':'Giờ chốt'}</small>${i.status==='upcoming'?date(i.start):closing(i)}</span>${icon('next')}</button>`).join('');
  if(matches.length>perPage){
   const end=start+results.length;
   $('#results').insertAdjacentHTML('beforeend',`<div class="pad bar between"><button type="button" id="prev" ${start?'':'disabled'}>Trang trước</button><span>${start+1}–${end} / ${matches.length}</span><button type="button" id="next" ${end<matches.length?'':'disabled'}>Trang sau</button></div>`);
   const move=offset=>{rows(offset);$('#search').scrollIntoView({block:'center'})};
   $('#prev').onclick=()=>move(start-perPage);
   $('#next').onclick=()=>move(start+perPage)
  }
  (async()=>{
   for(const [k,item] of results.slice(0,12).entries()){
    if(here!==seq||expired)return;
    if(!item.photos.length)continue;
    try{
     const img=new Image();img.alt='';img.src=await getPhoto(item,item.photos[0]);
     if(here===seq)$('#thumb'+k)?.replaceChildren(img)
    }catch(e){if(['session','forbidden'].includes(e.message))fail(e)}
   }
  })()
 }
 async function refresh(){data=await api('overview');list()}


 const canAssign=i=>i.phase==='draft'&&!i.partnerId&&!i.partnerName&&!i.relistedFrom&&['supplies','single'].includes(i.category);
 async function assignPartner(id){
  data=await api('overview',{},true);
  const drafts=data.items.filter(i=>canAssign(i)&&(!id||i.id===id));
  if(id&&!drafts.length)throw Error('changed');
  const sellers=(data.assignablePartners||[]).filter(p=>!id||p.kind===drafts[0].category);
  const title=head('Gán đối tác');
  if(!sellers.length){
   page(title+'<section class="panel pad stack"><h2>Chưa có đối tác phù hợp</h2><p>Duyệt tài khoản đối tác đúng nhóm hàng trước khi gán bản nháp.</p><div><a href="/dau-gia?doi-tac=1" class="button">Quản lý đối tác</a></div></section>');
   return
  }
  if(!drafts.length){
   page(title+noItems('Chưa có bản nháp để gán','Lưu bản nháp Phụ kiện hoặc Thẻ lẻ trước. Bản đăng lại giữ nguyên chủ hàng.',add()));
   return
  }
  page(title+'<form id="assign" class="panel pad stack"><div><h2>Chọn chủ hàng</h2><p class="muted">Chỉ gán được bản nháp chưa có đối tác. Mỗi lần chọn tối đa 50 phiên cùng loại.</p></div>'+
   '<label>Đối tác nhận đơn<select id="seller" required><option value="">Chọn đối tác</option>'+
   sellers.map(p=>'<option value="'+esc(p.id)+'">'+esc(p.name)+' · #'+esc(p.id)+' · '+esc(categories[p.kind])+'</option>').join('')+
   '</select></label><div id="assignRows" class="stack"></div></form>');
  const select=$('#seller'),list=$('#assignRows');
  let seller,options=[],selected=[];
  function render(){
   seller=sellers.find(p=>p.id===select.value);
   if(!seller){list.replaceChildren();return}
   options=drafts.filter(i=>i.category===seller.kind);
   if(!options.length){list.innerHTML='<p>Không có bản nháp '+esc(categories[seller.kind])+' chưa gán.</p>';return}
   const single=seller.kind==='single';
   list.innerHTML='<div class="bar between"><b>'+esc(categories[seller.kind])+' · '+options.length+' bản nháp</b>'+
     (!id?'<button type="button" id="multi">Chọn tất cả</button>':'')+'</div>'+
     '<div class="assignment-list">'+options.map((i,k)=>
      '<div class="assignment"><label><input type="checkbox" value="'+k+'" '+(id?'checked':'')+'><span>'+esc(i.title)+'<small>'+esc(i.id)+' · '+cash(i.opening)+'</small></span></label>'+
      (single?'<input type="text" aria-label="Mã kho '+esc(i.id)+'" placeholder="Mã thẻ trong kho" autocomplete="off" required maxlength="48" pattern="[a-zA-Z0-9 ._\\-]{1,48}">':'')+
      '</div>').join('')+'</div><div class="bar between"><b role="status" id="assignCount"></b><button type="submit" class="primary">Xem lại danh sách</button></div>';
   const checks=Array.from(list.querySelectorAll('input[type=checkbox]')),multi=$('#multi');
   function update(){
    selected=checks.filter(el=>el.checked);
    for(const el of checks){
     el.disabled=selected.length>=50&&!el.checked;
     const code=el.closest('.assignment').querySelector('input[type=text]');
     if(code)code.disabled=code.hidden=!el.checked
    }
    if(multi)multi.textContent=selected.length?'Bỏ chọn tất cả':checks.length>50?'Chọn 50 phiên đầu':'Chọn tất cả';
    $('#assignCount').textContent='Đã chọn '+selected.length+' phiên';
    list.querySelector('[type=submit]').disabled=!selected.length
   }
   if(multi)multi.onclick=()=>{checks.forEach((el,k)=>el.checked=!selected.length&&k<50);update()};
   checks.forEach(el=>el.onchange=update);update()
  }
  select.onchange=render;
  if(sellers.length===1){select.value=sellers[0].id;render()}
  $('#assign').onsubmit=e=>{
   e.preventDefault();if(!seller||!selected.length||!select.value)return;
   run(async()=>{
    const names=[];
    const items=selected.map(el=>{
     const i=options[Number(el.value)],stockCode=el.closest('.assignment').querySelector('input[type=text]')?.value.trim();
     names.push(i.title+' · '+i.id+(stockCode?' · '+stockCode:''));
     return {id:i.id,rev:i.rev,stockCode}
    });
    const name=seller.name+' (#'+seller.id+')';
    const approved=await ask('Gán '+items.length+' phiên cho '+name+'?',
      'Đối tác sẽ thấy các phiên này, theo dõi đơn và được đối soát doanh thu. Sau khi gán không thể đổi chủ hàng. Các phiên vẫn là bản nháp.',
      'Xác nhận gán','primary','<ol class="assignment-review">'+names.map(n=>'<li>'+esc(n)+'</li>').join('')+'</ol>');
    if(!approved)return;
    await change('assignPartner',{partnerId:seller.id,items});
    if(id)await details(id);else{filter='draft';search='';tab='lots';await refresh()}
    tell('Đã gán '+items.length+' phiên cho '+name+'.')
   })
  }
 }

 function specsBlock(specs){
  if(!specs)return '';
  const {boxes,packs,cards,graded,notes,referencePrice}=specs;
  const values=(boxes?stat('Số box',boxes):'')+(packs?stat(boxes?'Pack / box':'Số pack',packs):'')+(cards?stat('Thẻ / pack',cards):'')+(graded?stat('Thẻ đã chấm điểm',graded):'')+(referencePrice?stat('Giá tham khảo',cash(referencePrice)):'');
  return `<section class="specs"><h3>Quy cách sản phẩm</h3>${values?'<div class="stats">'+values+'</div>':''}${notes?'<p class="lines">'+esc(notes)+'</p>':''}</section>`
 }
 function editor(i={}){
  if(!i.id){current=null;photos=[]}
  dirty=false;
  const money=(name,title,n,max)=>`<label>${title} (₫)<input name="${name}" type="number" inputmode="numeric" required min="${data.minimum??1}" step="1" max="${max}" placeholder="Nhập số tiền" value="${n??''}"><small id="hint-${name}"></small></label>`;
  const datetime=(name,label)=>`<label>${label}<input name="${name}" type="datetime-local" value="${vn(i[name])}"></label>`;
  const quantity=(name,label)=>`<label><span id="label-${name}">${label}</span><input name="${name}" type="number" min="1" max="10000" step="1" inputmode="numeric" value="${esc(i.specs?.[name])}"></label>`;
  page(head(i.id?'Sửa bản nháp':'Tạo phiên đấu giá')+`<form id="editor" autocomplete="off">
   <div class="columns"><div class="stack">
    <section class="panel pad stack"><h2>Thông tin sản phẩm</h2>
     <label>Tên sản phẩm<input name="title" maxlength="155" required placeholder="Tên cầu thủ, bộ thẻ, năm phát hành…" value="${esc(i.title)}"></label>
     <label>Loại sản phẩm<select name="category">${Object.entries(categories).filter(([v])=>!i.partnerName||v===i.category).map(([v,label])=>`<option value="${v}" ${v===i.categoryMode?'selected':''}>${label}</option>`).join('')}</select><small>Dùng để lọc phiên trên trang đấu giá.</small></label>
     <label>Mô tả <small>(tùy chọn)</small><textarea name="description" maxlength="2400" rows="4" placeholder="Tình trạng, số seri, điểm grading và lưu ý cho người mua">${esc(i.description)}</textarea></label>
     <section class="specs" aria-labelledby="specs-title">
      <h3 id="specs-title">Quy cách sản phẩm <small>(tùy chọn)</small></h3>
      <p class="muted">Bán theo pack thì để trống số box. Nếu chưa rõ số lượng, hãy để trống ô tương ứng.</p>
      <div class="quantities">${quantity('boxes','Số box')}${quantity('packs','Số pack')}${quantity('cards','Thẻ / pack')}${quantity('graded','Tổng thẻ đã chấm điểm')}</div>
      <output id="specs-summary" class="muted" aria-live="polite"></output>
      <label>Giá tham khảo (₫)<input name="referencePrice" type="number" min="1" max="10000000000" step="1" inputmode="numeric" placeholder="VD 1450000" value="${esc(i.specs?.referencePrice)}"></label>
      <small>Nhập giá cho toàn bộ sản phẩm trong phiên. Để trống để ẩn. Giá này không ảnh hưởng đến lượt đặt hay số tiền thanh toán.</small>
      <label>Thông tin bổ sung<textarea name="notes" maxlength="800" rows="3" placeholder="Dòng thẻ, loại thẻ đặc biệt, tỉ lệ theo hãng hoặc quy cách phụ kiện…">${esc(i.specs?.notes)}</textarea></label>
      <small>Khách sẽ thấy nội dung này trên trang chi tiết phiên.</small>
     </section>
     <div><h3>Ảnh sản phẩm</h3><p class="muted">Tối đa 4 ảnh JPG, PNG hoặc WebP, mỗi ảnh tối đa 20 MB. Ảnh đầu tiên là ảnh bìa.</p></div>
     <div id="photos"></div><label id="drop">${icon('upload')}<b>Chọn ảnh hoặc kéo thả vào đây</b><input aria-label="Tải ảnh sản phẩm" type="file" accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.jfif,.png,.webp,.heic,.heif,.avif" multiple id="files"></label>
     <div id="check-pictures" hidden>${btn('checkPhotos','Kiểm tra ảnh','','','check')}</div>
     <div id="photo-status" class="note lines" role="status" hidden></div>
    </section>
   </div>
   <aside class="stack"><section class="panel pad stack"><h2>Giá và thời gian</h2>
    <div class="pair">${money('opening','Giá khởi điểm',i.opening,data.maximum||1000000000)}
     <div class="autostep"><b>Bước giá ban đầu</b><output id="hint-step" aria-live="polite">Tự động</output></div></div>
    <p class="muted">Bước giá tự thay đổi theo giá công khai. SCM giữ kín mức tối đa của từng người và tự trả giá hộ.</p>
    <div><h3>Lịch dự kiến</h3><p class="muted">Giờ Việt Nam (GMT+7). Để trống giờ bắt đầu nếu muốn mở ngay sau khi lưu nháp. Chọn giờ kết thúc ở tương lai.</p></div>
    ${datetime('start','Bắt đầu')}${datetime('stop','Kết thúc')}
    <div class="note"><b>Thanh toán trong 12 giờ</b><p>Khi chốt, món hàng tự vào giỏ của người thắng. Khách trả đủ giá thắng và chọn giao hàng hoặc Keep Stack miễn phí tại cửa hàng.</p></div>
    <button class="primary" type="submit">${icon('check')}Lưu nháp</button>
    <small>${i.partnerName?'Chủ hàng · '+esc(i.partnerName):'Bạn có thể gán đối tác sau khi lưu nháp.'} Bạn sẽ xác nhận lần nữa trước khi mở bán.</small>
   </section></aside></div></form>`);
  const f=$('#editor');
  f.onsubmit=e=>{e.preventDefault();run(()=>save(f,i))};
  const hint=()=>{
   const {boxes,packs,cards}=f.elements;
   $('#label-packs').textContent=boxes.value?'Pack / box':'Số pack';
   const complete=packs.value&&cards.value&&[boxes,packs,cards].every(x=>x.validity.valid);
   const total=(boxes.valueAsNumber||1)*packs.valueAsNumber*cards.valueAsNumber;
   $('#specs-summary').textContent=complete?'Tổng số thẻ trong phiên dự kiến là '+total.toLocaleString('vi-VN')+' thẻ.':'';
   const graded=f.elements.graded;
   graded.setCustomValidity(complete&&graded.valueAsNumber>total?'Số thẻ đã chấm điểm vượt tổng số thẻ trong phiên.':'');
   const n=f.elements.opening.valueAsNumber;
   const step=data.bands?.find(([upper])=>n<upper)?.[1];
   $('#hint-opening').textContent=n===0?'0₫ · Lượt đầu từ '+cash(step):n>0?cash(n):'';
   $('#hint-step').textContent=n>=0&&step?cash(step):'Tự động'
  };
  hint();f.oninput=()=>{dirty=true;hint()};
  $('#files').onchange=e=>{
   const input=e.currentTarget,files=Array.from(input.files);
   run(async()=>{try{await upload(files)}finally{input.value=''}})
  };
  const drop=$('#drop');drop.ondragover=e=>{e.preventDefault();drop.classList.add('drag')};drop.ondragleave=()=>drop.classList.remove('drag');
  drop.ondrop=e=>{e.preventDefault();drop.classList.remove('drag');const files=Array.from(e.dataTransfer.files);run(()=>upload(files))};
  drawPhotos()
 }
 function drawPhotos(){
  $('#photos').innerHTML=photos.map(({src},k)=>`<div class="photo"><img alt="Ảnh ${k+1}" src="${esc(src)}">${k?btn('cover','Làm bìa','link',k):'<b>Ảnh bìa</b>'}${btn('remove','Bỏ ảnh','link danger',k)}</div>`).join('');
  $('#drop').hidden=photos.length>=4;
  $('#check-pictures').hidden=!photos.some(p=>p.fresh);
  photoStatus('')
 }
 function photoStatus(message){
  const box=$('#photo-status');
  box.textContent=message;box.hidden=!message
 }
 async function checkPhotos(){
  const pics=photos.filter(p=>p.fresh).map(p=>p.value);
  if(!pics.length)return;
  photoStatus('Đang thử lưu và đọc lại ảnh trên máy chủ…');
  try{
   const result=await api('checkPhotos',{photos:pics},true);
   if(result.checked!==pics.length)throw Error('service');
   photoStatus(`Đã kiểm tra thành công ${pics.length} ảnh mới trên máy chủ. Bấm Lưu nháp để giữ ảnh cùng phiên.`)
  }catch(e){
   if($('#photo-status'))photoStatus(errors[e.message]||'Chưa kiểm tra được ảnh trên máy chủ. Hãy thử lại.');
   throw e
  }
 }
 async function upload(files){
  if(!files.length)return;
  const failed=[];
  for(const [idx,file] of files.entries()){
   if(photos.length>=4){failed.push(errors.photo_count);break}
   photoStatus(`Đang xử lý ảnh ${idx+1}/${files.length}…`);
   try{
    const value=await compress(file),src=jpeg+value;
    if(photos.some(p=>p.src===src))throw Error('duplicate_photo');
    photos.push({src,value,fresh:true});dirty=true;drawPhotos()
   }catch(e){failed.push(`${file.name||'Ảnh '+(idx+1)} — ${errors[e.message]||errors.photo_read}`)}
  }
  photoStatus(failed.join('\n'))
 }
 async function save(f,i){
  const d=new FormData(f);
  const start=stamp(d.get('start')),stop=stamp(d.get('stop'));
  if(start&&stop&&start>=stop)throw Error('time');
  if(!d.get('title').trim())throw Error('invalid');
  const specs={};
  for(const key of ['boxes','packs','cards','graded','referencePrice'])if(d.get(key))specs[key]=Number(d.get(key));
  if(d.get('notes').trim())specs.notes=d.get('notes').trim();
  const res=await change('save',{specs,id:i.id,rev:i.rev,title:d.get('title').trim(),description:d.get('description').trim(),start,stop,
    opening:Number(d.get('opening')),category:d.get('category'),photos:photos.map(p=>p.value)});
  dirty=false;
  page('<div class="panel pad">Đã lưu nháp. Đang mở bản xem trước… '+btn('list','Danh sách phiên','link')+'</div>');
  await details(res.id);
  tell('Đã lưu nháp. Sản phẩm chưa hiển thị cho khách.')
 }
 const opLabel={collected:'Xác nhận đã giao',preview:'Đăng giới thiệu',publishSale:'Lên lịch đấu giá',publishNow:'Mở ngay',finishSale:'Kết thúc ngay',publish:'Đăng phiên cũ',hide:'Ẩn để chỉnh sửa',restore:'Khôi phục',archive:'Lưu trữ',cancel:'Hủy phiên',invoice:'Gắn sản phẩm thanh toán',save:'Lưu nháp',approved:'Duyệt yêu cầu',rejected:'Từ chối',sent:'Xác nhận đã chuyển'};
 Object.assign(opLabel,{assignPartner:'Gán đối tác',approveWinner:'Duyệt đơn',cancelWinner:'Hủy đơn',banWinner:'Cấm người chơi',relist:'Đăng lại',
  confirmUnpaid:'Xác nhận chưa thanh toán',recheckWinner:'Đối soát thanh toán cũ'});
 function launch(i,now){
  const op=i.start>now?'publishSale':'publishNow';
  const fix=i.phase==='preview'?'Chọn Ẩn để chỉnh sửa':'Chọn Chỉnh sửa';
  let reason='';
  if(i.relistConflict)reason='Phiên gốc cần đối soát. Tạm dừng đăng lại để tránh bán trùng.';
  else if(!data.saleMode||!data.live)reason='Tạm ngừng mở phiên mới. Hãy tải lại trang để kiểm tra.';
  else if(!i.photos.length)reason=fix+' và thêm ít nhất một ảnh.';
  else if(!i.stop)reason=fix+' và đặt giờ kết thúc.';
  else if(i.stop<=now)reason='Đã qua giờ kết thúc. '+fix+' và đặt lại giờ chốt.';
  else if(i.opening<data.minimum||i.opening>data.maximum)reason=fix+' và kiểm tra giá khởi điểm.';
  return {op,reason,help:reason||(op==='publishNow'?
   (i.start?'Đã đến giờ bắt đầu. ':'')+'Bạn có thể mở ngay và giữ nguyên giờ chốt lúc '+date(i.stop)+'.':
   'Sau khi xác nhận, phiên sẽ tự mở lúc '+date(i.start)+'.')}
 }
 function actions(i,now){
  const action=(op,cls='',disabled=false)=>btn(op,opLabel[op],cls,i.id,'',disabled);
  const plan=launch(i,now);
  switch(i.phase){
   case 'archived':return action('restore','primary');
   case 'draft':return btn('edit','Chỉnh sửa')+(canAssign(i)&&data.saleMode?action('assignPartner'):'')+action(plan.op,'primary',!!plan.reason)+action('preview','',!!i.relistConflict||!i.photos.length||i.stop&&i.stop<=now)+action('archive','link');
   case 'preview':return action('hide')+action(plan.op,'primary',!!plan.reason);
   case 'listed':{
    if(!['upcoming','open'].includes(i.status)||now>=i.stop)return '';
    const finish=i.sale&&i.status==='open'&&now>i.start?action('finishSale','primary',!data.live):'';
    return finish+action('cancel','danger')
   }
  }
  return ''
 }
 function paymentHours(i){
  const seconds=i.deadline-i.stop;
  if(seconds===86400)return 24;
  if(seconds===43200)return 12;
  return i.paymentHours===24?24:12
 }
 const centralStack='<a class="link" href="/dau-gia?doi-tac=1&amp;stack=scm">Keep Stack SCM</a>';
 const kept=i=>i.sale&&i.paid&&i.fulfillment==='stack';
 const order=i=>i.orderNumber?'#'+i.orderNumber+' · ID '+i.orderId:i.orderId?'ID '+i.orderId:'Chưa có đơn';
 function paymentNote(i){
  if(i.paymentApproval==='owner_confirmed')return i.paid===true?
   '<small>Chủ shop xác nhận đã nhận đủ tiền. Không có mã tham chiếu ngân hàng.</small>':'';
  if(i.paid===true&&i.paymentApproval==='owner_discount'){
   const discount=Number.isSafeInteger(i.paymentDiscount)&&i.paymentDiscount>0?' '+cash(i.paymentDiscount):'';
   return '<small>Chủ shop đã duyệt giảm riêng'+discount+' cho cả đơn.</small>'
  }
  if(i.manualPayment!==true)return '';
  const tail=String(i.paymentReferenceTail||'').slice(-4);
  const match={pending:'Chờ Sapo',matched:'Đã khớp Sapo',review:'Cần đối chiếu Sapo'}[i.manualMatch];
  return '<small>SCM duyệt thủ công'+(tail?' · Mã giao dịch ••••'+esc(tail):'')+(match?' · '+esc(match):'')+'</small>'
 }
 const paymentLine=i=>{const note=paymentNote(i);return note?'<br>'+note:''};
 const orderInfo=i=>esc(order(i))+paymentLine(i);
 const receiptHelp=i=>i.receiptCheck==='ready'?'Khách có thể chọn “Mở lại đơn thanh toán” trong Giỏ thắng đấu giá.':
  i.receiptCheck==='unavailable'?'Sapo chưa cung cấp đủ thông tin để mở lại đơn từ giỏ. Hãy kiểm tra đơn trong Sapo.':
  'Cần kiểm tra lại trạng thái đơn trong Sapo.';
 const parcel=i=>({ready:'Chờ trả phí gửi',pending:'Chờ xác nhận phí gửi',paid:'Đã thu phí gửi',accepted:'Kho đang đóng gói',review:'Cần đối soát phí gửi',sent:'Đã gửi hàng'}[i.stackShipment?.state]||'Yêu cầu gửi hàng');
 const shipLink=(i,label)=>'<a class="link" href="/dau-gia?doi-tac=1&amp;ship=scm">'+esc(label)+'</a>';
 const method=i=>i.stackShipment?parcel(i):i.fulfillment==='stack'?(i.collectedAt?'Đã giao tại cửa hàng':'Keep Stack'):i.fulfillment==='ship'?'Giao hàng':'Chưa chọn';
 const payState=i=>i.checkoutStatus==='review'||i.waitReconciliation?'review':i.paid?'paid':i.status==='expired'?'expired':'unpaid';
 function paymentOps(i){
  if(!i.sale||i.paid||!i.leader||!['won','expired'].includes(i.status)||i.relistConflict)return [];
  if(payState(i)==='review')return ['approveWinner','cancelWinner'];
  if(i.status!=='expired')return [];
  const ops=[];
  if(i.canBanWinner&&i.banApplies&&!i.auctionBanned)ops.push('banWinner');
  if(i.canRelist&&!i.relistedAs)ops.push('relist');
  return ops
 }
 function paymentButtons(i){
  const ops=paymentOps(i);
  if(!ops.length)return '';
  return '<div class="bar decision">'+ops.map(op=>btn(op,opLabel[op],
   ['cancelWinner','banWinner'].includes(op)?'danger':'primary',i.id,'',!data.live)).join('')+'</div>'
 }
 const groupScope=i=>i.checkoutGroupSize>1?'Đơn gộp '+i.checkoutGroupSize+' món. Duyệt hoặc hủy sẽ áp dụng cho cả đơn.':'';
 function outcomeNote(i){
  if(i.relistConflict)return 'Phiên gốc cần đối soát. Tạm dừng xử lý để tránh bán trùng.';
  if(payState(i)==='review'){
   return [groupScope(i),i.paid||i.status==='paid'?'Đã ghi nhận thanh toán. Hãy đối chiếu giao dịch với Sapo trước khi giao hàng.':
    'Chỉ duyệt khi đã nhận đủ tiền. Chỉ hủy khi đã xác nhận khách chưa thanh toán.'].filter(Boolean).join(' ')
  }
  const notes=[i.unpaidConfirmedAt?'Đã xác nhận chưa thanh toán lúc '+date(i.unpaidConfirmedAt)+'.':'Đã quá hạn thanh toán.'];
  if(i.auctionBanned)notes.push('Tài khoản đã bị cấm đấu giá.');
  else if(i.banApplies===false)notes.push('Phiên này có trước quy định cấm đấu giá.');
  if(i.canRelist)notes.push('Đăng lại tạo bản nháp riêng, không tự cấm người chơi.');
  return notes.join(' ')
 }
 function trackingHTML(tracking,company){
  const code=String(tracking||'').trim(),carrier=String(company||'').trim();
  const spx=/\b(?:SPX|Shopee\s*(?:Express|Xpress))\b/i.test(carrier)||
   ((!carrier||/^Sapo(?:\s*Express)?$/i.test(carrier))&&/^SPX/i.test(code));
  if(!spx||!/^[A-Za-z0-9][A-Za-z0-9./_-]{2,63}$/.test(code))return esc(code);
  return `<a href="https://spx.vn/track?${encodeURIComponent(code)}" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" aria-label="Theo dõi vận đơn ${esc(code)} trên SPX">${esc(code)}</a>`
 }
 function saleSummary(i){
  const state=payState(i);
  const sent=state==='paid'&&!(i.manualPayment===true&&i.manualMatch!=='matched')&&
   (i.stackShipment?.state==='sent'?i.stackShipment:i.fulfillment==='ship'&&i.deliveryStatus==='sent'?{tracking:i.deliveryTracking,carrier:i.deliveryCarrier}:null);
  const payment=state==='review'||state==='expired'?outcomeNote(i):
   state==='unpaid'?(
    i.checkoutStatus==='pending'?'Đã có đơn Sapo, đang chờ xác nhận thanh toán. '+receiptHelp(i)+' Nếu khách đã chuyển tiền, không yêu cầu chuyển lại.':
    i.checkoutStatus==='ready'?'Đã chuẩn bị thanh toán trên Sapo. Chờ khách đặt đơn và thanh toán.':
    i.checkoutStatus==='preparing'?'Đang chuẩn bị thanh toán trên Sapo.':
    i.winnerCart?'Đã đưa vào giỏ người thắng. Khách vào Giỏ thắng đấu giá, bấm Thanh toán, chọn giao hàng hoặc Keep Stack miễn phí rồi thanh toán qua QR Sapo.':
    'Chờ cập nhật trạng thái giỏ hàng.'):

   i.manualPayment===true&&i.manualMatch!=='matched'?'SCM đã ghi nhận thanh toán. Hãy đối chiếu trên Sapo trước khi giao hàng hoặc đối soát với đối tác.':
   sent?(sent.carrier?'Đã gửi qua '+sent.carrier:'Đã gửi hàng.'):
   i.stackShipment?'Khách đã yêu cầu giao tận nơi. Chỉ gửi sau khi hệ thống xác nhận phí 20.000₫ cho cả kiện.':
   i.collectedAt?'Đã giao cho khách lúc '+date(i.collectedAt)+'.':
   kept(i)&&i.partnerName?'Kiểm tra tình trạng nhập kho và bàn giao trong Keep Stack SCM.':
   kept(i)?'Khách đã thanh toán. Giữ hàng tại cửa hàng đến khi khách nhận.':'Khách đã thanh toán. Xử lý giao hàng theo đơn Sapo.';
  return `<section id="sale-outcome" class="panel pad stack"><div class="bar between"><h2>Người thắng</h2>${paymentBadge(state)}</div>
   <div class="bar">${who(i.leader)}</div>
   <div class="stats">${stat('Giá thắng',cash(i.price))}${stat('Hạn thanh toán · giờ VN',date(i.deadline))}${stat('Đơn Sapo',order(i))}${stat('Cách nhận hàng',method(i))}</div>
   <p class="note">${esc(payment)}${sent?.tracking?' · Mã vận đơn '+trackingHTML(sent.tracking,sent.carrier):''}${paymentLine(i)}</p>
   ${paymentButtons(i)}
   ${i.relistedAs?'<div>'+btn('detail','Mở phiên đăng lại · '+i.relistedAs,'link',i.relistedAs)+'</div>':''}
   ${i.stackShipment?shipLink(i,'Quản lý giao hàng Keep Stack'):state==='paid'&&kept(i)&&!i.collectedAt&&i.orderId?i.partnerName?centralStack:'<div>'+btn('collected',opLabel.collected,'',i.id,'check')+'</div>':''}
  </section>`
 }
 function paySummary(i){
  return `<div class="panel pad stack"><div class="bar between"><h2>Người thắng</h2>${badge(i.paid?'paid':'unpaid')}</div>
   <div class="bar">${who(i.leader)}</div><div class="stats">${stat('Giá thắng',cash(i.price))}${stat('Đã trừ cọc',cash(i.deposit??data.hold))}${stat('Còn phải trả',cash(i.paid?0:i.due))}</div>
   ${i.paid?'':i.variant?'<p>Đã liên kết Sapo. Hệ thống đang chờ xác minh giao dịch.</p>':`<p>Trên Sapo, tạo sản phẩm một phiên bản giá ${cash(i.due)} với SKU <b>SCMA-WIN-${esc(i.id.toUpperCase())}</b>. Gắn mã sản phẩm để người thắng thanh toán phần còn lại.</p><div>${btn('invoice',opLabel.invoice,'primary',i.id,'',!data.live)}</div>`}
  </div>`
 }
 async function details(id){
  const d=await api('detail',{id});
  const since=Date.now();
  const i=d.item;
  const pics=[];
  for(const value of i.photos)pics.push({value,src:await getPhoto(i,value)});
  current=d;photos=pics;dirty=false;
  const publicNow=!i.practice&&['preview','open','upcoming'].includes(i.status);
  const editable=['draft','preview'].includes(i.phase);
  const note=i.scheduledStop?'Đã chốt sớm. Giờ chốt dự kiến trước đó là '+date(i.scheduledStop)+'.':i.phase==='draft'?'Bản nháp riêng tư. Chỉ khi bạn xác nhận mở bán, khách mới có thể trả giá.':i.phase==='preview'?'Phiên giới thiệu chưa nhận giá.':'';
  const box=(title,content)=>`<section class="panel"><h2 class="pad">${title}</h2>${content}</section>`;
  page(head('Chi tiết phiên',btn('refresh','Cập nhật','','','refresh'))+`<div class="stack">
  <article class="panel pad detail">
  <div class="gallery">${pics.length?`<img class="mainphoto" alt="${esc(i.title)}" src="${pics[0].src}"><div class="bar">${pics.length<2?'':pics.map((p,k)=>`<button type="button" data-act="zoom" data-id="${k}"><img src="${p.src}" alt="Xem ảnh ${k+1}"></button>`).join('')}</div>`:i.image?`<img class="mainphoto" alt="${esc(i.title)}" src="${esc(i.image)}">`:illustration}</div>
  <div class="stack summary"><div class="bar">${badge(i.practice&&i.status==='open'?'oldtest':i.pilot?(i.status==='open'?'testing':i.status==='empty'?'finished':i.status):i.status)}<small>${esc(i.id)}</small></div>
  <h2>${esc(i.title)}</h2>
  ${i.partnerName?'<p class="note">Chủ hàng · '+esc(i.partnerName)+' (#'+esc(i.partnerId)+')'+(i.stockCode?' · Mã kho '+esc(i.stockCode):'')+'</p>':''}
  ${i.category?`<small>Loại sản phẩm · ${esc(categories[i.category])}</small>`:''}
  ${i.relistedFrom?'<div>'+btn('detail','Phiên gốc · '+i.relistedFrom,'link',i.relistedFrom)+'</div>':''}
  ${i.relistConflict?'<p class="note">Cần đối soát lại phiên gốc. Tạm dừng nhận giá và mở thanh toán mới.</p>':''}
  ${i.description?`<p class="lines">${esc(i.description)}</p>`:''}
  ${specsBlock(i.specs)}
  <div class="stats">${i.pilot?'':stat('Giá khởi điểm',cash(i.opening))+stat(i.proxy?'Bước giá tự động':'Bước giá',cash(i.step))}${i.phase==='listed'&&!i.sale?stat('Cọc mỗi người',cash(i.deposit??data.hold)):stat('Hạn trả tiền',paymentHours(i)+' giờ sau khi chốt')}</div>
  <div class="stats">${stat('Bắt đầu · giờ VN',date(i.start))}${stat('Kết thúc · giờ VN',closing(i))}</div>
  ${i.phase==='listed'?`<div class="stats">${i.pilot?'':stat('Giá công khai',i.bids?cash(i.price):'Chưa có')+stat('Lượt trả giá',i.bids)}${stat('Người tham gia',i.participants)}</div>`:''}
  ${note?`<p class="note">${esc(note)}</p>`:''}
  <div class="bar" id="sale-actions"></div>
  ${editable?'<small id="launch-hint" aria-live="polite"></small>':''}
  </div></article>
  ${i.sale?(i.leader&&['won','paid','expired'].includes(i.status)?saleSummary(i):''):i.status==='won'?paySummary(i):''}
  ${i.phase==='listed'?box('Lịch sử trả giá',grid(['Lượt',i.sale?'Người dẫn đầu':'Khách hàng',i.sale?'Giá công khai':'Giá trả','Thời gian'],d.bids.map(b=>[b.n,who(b.cid),cash(b.price),date(b.at)])))+
   (i.sale?'':box('Cọc theo người tham gia',grid(['Khách hàng','Nguồn','Tiền cọc','Trạng thái'],d.holds.map(h=>[who(h.cid),h.source==='wallet'?'Ví SCM':'QR Sapo',cash(i.deposit??data.hold),badge(h.status)])))+
   box('Giao dịch Sapo',grid(['Đơn','Khách hàng','Nội dung','Số tiền','Trạng thái'],d.orders.map(o=>[esc(o.oid||'Chưa liên kết'),who(o.cid),o.kind==='deposit'?'Cọc':'Giá còn lại',cash(o.amount),paymentBadge(o.status)])))):''}
  ${d.history.length?`<details class="panel"><summary>Nhật ký quản lý</summary>${grid(['Thao tác','Thời gian'],d.history.map(h=>[esc(opLabel[h.action]||h.action),date(h.at)]))}</details>`:''}
  </div>`)
  // Anchor to the server clock, even if the shop's phone clock is off.
  function updateActions(){
   const area=$('#sale-actions');
   if(!area||current!==d||expired)return;
   const now=d.now+Math.floor((Date.now()-since)/1000);
   const next=[i.start,i.stop].filter(t=>t>now).sort((a,b)=>a-b)[0];
   const visible=publicNow&&(!i.stop||now<i.stop);
   const path=Number.isInteger(i.shareCode)?'/dau-gia?page='+i.shareCode:'/dau-gia';
   area.innerHTML=actions(i,now)+(visible?'<a href="'+path+'" target="_blank" rel="noopener" class="back">'+icon('eye')+'Xem trang khách</a>':'');
   if(!editable){
    if(i.sale&&i.status==='open'&&now<i.stop){
     const edge=now<=i.start?i.start+1:i.stop;
     boundary=setTimeout(updateActions,Math.min(2147483000,Math.max(100,(edge-d.now)*1000-(Date.now()-since)+50)))
    }
    return
   }
   $('#launch-hint').textContent=launch(i,now).help;
   if(next)boundary=setTimeout(updateActions,Math.min(2147483000,Math.max(100,(next-d.now)*1000-(Date.now()-since)+50)))
  }
  updateActions()
 }

 const lotLink=i=>btn('detail',i.title,'link',i.id);
 function phoneList(){
  if(data.smsActive){
   const active=data.signupState==='active';
   $('#pane').innerHTML='<section class="panel pad"><h2>OTP tự động qua SMS</h2><p>'+(active?'Xác minh trước khi đăng ký trên website.':'Đang chờ xác nhận biểu mẫu đăng ký Sapo.')+'</p><p>Tài khoản cũ chưa xác minh phải nhập mã trước khi trả giá. Giới hạn gửi trong 24 giờ là '+esc(data.smsLimit)+' yêu cầu.</p></section>';
   return
  }
  const setup='<section class="panel pad"><h2>Đăng ký tài khoản · Chờ kết nối eOTP</h2><p>SMS tự động chưa bật. Cần dự án eOTP đã duyệt, khóa kết nối và hạn mức gửi trên máy chủ.</p><p><a class="link" href="https://eotp.com.vn/app/register" rel="noreferrer" target="_blank">Đăng ký eOTP ↗</a></p></section>';
  const rows=data.phones||[],waiting=rows.filter(r=>r.stage==='queued').length;
  $('#pane').innerHTML=setup+`<section class="panel"><div class="pad"><h2>Xác thực số điện thoại · ${waiting} chờ cấp mã</h2>
   <p class="muted">Khách cần xác thực một lần trước khi trả giá. Chỉ cấp mã khi bạn có thể gọi hoặc nhắn SMS ngay đến số khách đã nhập. Mã có hiệu lực 5 phút và chỉ hiện một lần.</p></div>
   ${rows.length?rows.map(r=>`<div class="bar between pad phone-row"><div><b>Khách #${esc(r.cid)} · ${esc(r.masked)}</b><p class="muted">${r.stage==='sent'?'Đã cấp mã · Hết hạn '+date(r.expires):'Yêu cầu lúc '+date(r.created)}</p></div>${r.stage==='sent'?'<span class="badge pending">Chờ khách nhập mã</span>':btn('phoneIssue','Cấp mã','primary',r.id,'lock')}</div>`).join(''):'<p class="pad">Chưa có yêu cầu xác thực. Danh sách tự cập nhật khi bạn mở mục này.</p>'}</section>`
 }
 let checkingPhones=false;
 setInterval(async()=>{
  const visible=()=>!expired&&!data?.smsActive&&!document.hidden&&!busy&&!current&&tab==='phones'&&!!$('#pane')&&!!data?.phones;
  if(checkingPhones||!visible())return;
  checkingPhones=true;
  try{
   const fresh=await api('overview');
   if(visible()&&fresh.phones&&JSON.stringify(fresh.phones)!==JSON.stringify(data.phones)){
    data=fresh;phoneList();
    const tabButton=$('nav [data-id="phones"]'),n=data.phones.filter(r=>r.stage==='queued').length;
    if(tabButton)tabButton.innerHTML='Xác thực SĐT'+(n?' <span>'+n+'</span>':'')
   }
  }catch(e){if(visible())fail(e)}
  finally{checkingPhones=false}
 },20000);
 async function issuePhone(id){
  const row=data.phones.find(r=>r.id===id&&r.stage==='queued');
  if(!row)throw Error('changed');
  if(!await ask('Cấp mã cho khách #'+row.cid+'?', 'Bạn sẽ thấy số '+row.masked+' đầy đủ và mã dùng một lần. SCM không tự gửi SMS. Chỉ gửi mã đến đúng số hiện trong cửa sổ tiếp theo.','Cấp mã ngay'))return;
  const item=await change('phoneIssue',{id});
  if(!/^0[35789][0-9]{8}$/.test(item.phone)||!/^\d{6}$/.test(item.code))throw Error('service');
  dialog.innerHTML=`<h2 id="question">Xác thực khách #${esc(row.cid)}</h2><p>Gọi hoặc nhắn SMS đến đúng số <strong>${esc(item.phone)}</strong>. Không gửi mã qua kênh khác.</p>
   <div class="phone-code"><b>${esc(item.code)}</b><div>Hết hạn lúc ${date(item.expires)}</div></div>
   <p>Khách tự nhập mã trên website để hoàn tất. Mã sẽ ẩn khi đóng cửa sổ.</p>
   <div class="bar"><a class="button" href="tel:${item.phone}">Gọi điện</a><a class="button" href="sms:${item.phone}">Mở SMS</a><button id="close-code" type="button">Đóng</button></div>`;
  await new Promise(resolve=>{
   const timer=setTimeout(()=>dialog.close(),300000);
   $('#close-code').onclick=()=>dialog.close();
   dialog.onclose=()=>{clearTimeout(timer);dialog.replaceChildren();resolve()};
   dialog.showModal()
  });
  await refresh()
 }
 function keptList(){
  const keptItems=data.items.filter(kept);
  const waiting=keptItems.filter(i=>!i.collectedAt);
  const handed=keptItems.filter(i=>i.collectedAt).sort((a,b)=>b.collectedAt-a.collectedAt);
  const rows=(items,done)=>grid(['Sản phẩm','Khách hàng','Đơn Sapo','Giá thắng',done?'Đã giao lúc':'Xử lý'],
   items.map(i=>[lotLink(i),who(i.leader),orderInfo(i),cash(i.price),i.stackShipment?shipLink(i,parcel(i)):done?date(i.collectedAt):i.checkoutStatus==='review'?badge('review'):i.partnerName?centralStack:btn('detail','Xem để giao','link',i.id)]));
  $('#pane').innerHTML=`<div class="stack"><section class="panel"><div class="pad"><h2>Đang xử lý Keep Stack · ${waiting.length}</h2><p class="muted">Chỉ giao khi đã nhận đủ hàng tại SCM. Phí gửi 20.000₫ mỗi kiện. Nhận tại SCM miễn phí.</p>${shipLink(null,'Quản lý giao hàng Keep Stack SCM →')}</div>
   ${waiting.length?rows(waiting,false):'<p class="pad muted">Không có món nào đang chờ khách nhận.</p>'}</section>
   ${handed.length?'<details class="panel"><summary>Đã bàn giao hoặc gửi đi · '+handed.length+'</summary>'+rows(handed,true)+'</details>':''}</div>`
 }
 function paymentList(){
  const wins=data.items.filter(i=>i.sale?['won','paid','expired'].includes(i.status):i.status==='won');
  const pending=wins.filter(i=>payState(i)==='unpaid');
  const due=pending.reduce((total,i)=>total+i.due,0);
  const review=wins.filter(i=>payState(i)==='review');
  const overdue=wins.filter(i=>payState(i)==='expired'&&paymentOps(i).length);
  const history=wins.filter(i=>['paid','expired'].includes(payState(i))&&!overdue.includes(i));
  const table=items=>grid(['Phiên','Người thắng','Giá thắng','Hạn thanh toán','Trạng thái','Đơn Sapo','Nhận hàng'],
   items.map(i=>[lotLink(i),who(i.leader),cash(i.price),i.sale?date(i.deadline):'Phiên cũ',paymentBadge(payState(i)),orderInfo(i),esc(method(i))]));
  const actionable=(rows,title)=>!rows.length?'':`<section class="panel pad stack"><h2>${title} · ${rows.length}</h2>
   ${rows.map(i=>`<div class="bar between overdue"><div>${lotLink(i)}
    <small>${who(i.leader)} · ${cash(i.price)} · Hạn ${esc(date(i.deadline))}</small>
    ${i.orderId?'<small>Đơn Sapo '+esc(order(i))+' · '+esc(method(i))+'</small>':''}
    ${paymentNote(i)}
    ${payState(i)==='review'&&i.checkoutGroupSize>1?'<small>'+esc(groupScope(i))+'</small>':''}
    ${i.relistedAs?'<small>'+btn('detail','Mở phiên đăng lại · '+i.relistedAs,'link',i.relistedAs)+'</small>':''}
   </div>${paymentButtons(i)}</div>`).join('')}</section>`;
  $('#pane').innerHTML=`<div class="stack">
   ${actionable(review,'Đơn thắng cần đối soát')}
   ${actionable(overdue,'Quá hạn thanh toán')}
   <section class="panel">${wins.length?`<div class="bar between pad"><h2>Chờ thanh toán · ${pending.length}</h2><b>Chờ thu ${cash(due)}</b></div>${pending.length?table(pending.sort((a,b)=>(a.deadline||0)-(b.deadline||0))):''}`:noItems('Chưa có phiên thắng','Khi chốt phiên, món hàng tự vào giỏ của người thắng. Khách có 12 giờ để thanh toán.')}</section>
   ${history.length?'<section class="panel"><h2 class="pad">Đã thanh toán và hết hạn</h2>'+table(history)+'</section>':''}
   </div>`
 }
 function previousPayments(){
  $('#pane').innerHTML=`<div class="stack">
   ${data.review.length?`<section class="panel"><h2 class="pad">Nạp tiền và cọc từ phiên cũ</h2>${grid(['Phiên','Khách hàng','Đơn Sapo','Mã đối soát','Số tiền'],data.review.map(o=>[o.kind==='topup'?'Nạp ví':btn('detail',o.lot,'link',o.lot),who(o.cid),esc(o.oid||'—'),esc(o.code),cash(o.amount)]))}<p class="pad">Đây là giao dịch từ các phiên trước khi bỏ cọc. Cần đối chiếu đơn và chứng từ Sapo trước khi xử lý.</p></section>`:''}</div>`
 }
 function withdrawals(){
  function options(w){
   const action=(op,cls)=>btn(op,opLabel[op],cls,w.id);
   if(!['approved','pending'].includes(w.status))return esc(w.payout||'—');
   return '<div class="bar">'+action(w.status==='approved'?'sent':'approved','primary')+action('rejected','danger')+'</div>'
  }
  $('#pane').innerHTML=`<section class="panel">${data.withdrawals.length?`<div class="pad"><h2>Yêu cầu rút tiền</h2><p class="muted">Duyệt yêu cầu chỉ giữ số tiền chờ chi. Liên hệ khách, kiểm tra thông tin nhận tiền và tự chuyển khoản trước khi nhập mã giao dịch.</p></div>${grid(['Khách hàng','Thời gian','Số tiền','Trạng thái','Xử lý / mã chuyển khoản'],data.withdrawals.map(w=>[who(w.cid),date(w.at),cash(w.amount),badge(w.status),options(w)]))}`:noItems('Chưa có yêu cầu rút tiền','Các yêu cầu rút từ ví SCM sẽ xuất hiện tại đây. Bạn cần tự chuyển khoản cho khách.')}</section>`
 }
 async function withdraw(op,id){
  const w=data.withdrawals.find(v=>v.id===id);
  const msg={approved:'Duyệt để chờ chi. Trang quản lý không tự chuyển khoản.',rejected:'Tiền chờ rút sẽ được trả về ví SCM của khách. Chỉ từ chối khi chưa chuyển khoản.',sent:'Chỉ xác nhận khi bạn đã chuyển tiền thành công. Số tiền này sẽ được ghi nhận là đã chi.'};
  const field=op==='sent'?'<label>Mã giao dịch ngân hàng<input id="reference" required maxlength="80" pattern="[A-Za-z0-9_\\-]{6,80}" placeholder="6–80 ký tự, chữ, số, - hoặc _"></label>':'';
  const ok=await ask(opLabel[op]+'?',`Khách #${w.cid} · ${cash(w.amount)}\n${msg[op]}`,opLabel[op],op==='rejected'?'danger':'',field);
  if(!ok)return;
  await change(op,{id,amount:w.amount,customer:w.cid,status:w.status,receipt:ok.value});
  await refresh();tell('Đã cập nhật yêu cầu rút tiền.')
 }
 const attest=text=>'<label class="attest"><input type="checkbox" required> '+esc(text)+'</label>';
 async function reviewDecision(op,params){
  const r=await api('reviewWinner',params,true);
  const approving=op==='approveWinner';
  const manual=approving&&r.decision==='pending'&&r.canManual===true&&!!r.orderId;
  const allowed=approving?(manual||r.decision==='paid'&&r.canApprove===true):
   r.canCancel===true&&['pending','empty','void'].includes(r.decision);
  const orderState={pending:'Chờ thanh toán',paid:'Đã thanh toán',void:'Đã hủy trên Sapo',empty:'Chưa có đơn Sapo',unsettled:'Chưa rõ trạng thái'};
  if(!Array.isArray(r.items)||r.items.length!==r.count||!r.items.some(i=>i.id===params.id&&i.price===params.price)||
     (params.orderId&&r.orderId!==params.orderId)||!Number.isSafeInteger(r.total)||r.total<0)throw Error('review_changed');
  const info=['Khách #'+params.customer+' · '+(orderState[r.decision]||'Cần đối soát')];
  if(r.orderId)info.push('Đơn Sapo · '+order(r)+(r.fulfillment?' · '+method(r):''));
  info.push((r.orderId?'Tổng đơn':'Giá thắng')+' · '+cash(r.total)+' · '+r.count+' món đấu giá');
  const lines='<ul class="decision-lines">'+r.items.map(item=>'<li>'+esc(item.title)+' · '+cash(item.price)+'<small>'+esc(item.id)+'</small></li>').join('')+'</ul>';
  if(!allowed){
   const message=approving?
    (r.decision==='void'?'Đơn Sapo đã bị hủy. Nếu tiền đã về, hãy đối soát với Sapo.':
     r.decision==='pending'?'Hãy đối chiếu khoản tiền thực nhận với ngân hàng. Chỉ duyệt khi Sapo có giao dịch hợp lệ cho toàn bộ đơn.':
     r.decision==='empty'?'Chưa tìm thấy đơn Sapo. Nếu tiền đã về, hãy đối chiếu mã giao dịch với ngân hàng và Sapo trước khi xử lý.':
     'Chưa xác minh được giao dịch. Hãy đối chiếu đơn và khoản tiền trên Sapo.'):
    r.decision==='paid'?errors.review_paid:'Chưa thể hủy an toàn. Hãy kiểm tra trạng thái đơn, khoản thu và khoản hoàn trên Sapo.';
   await ask(approving?'Chưa thể duyệt đơn':'Chưa thể hủy đơn',[...info,'',message].join('\n'),'','',lines);
   return false
  }
  if(!r.reviewToken)throw Error('review_changed');
  params.reviewToken=r.reviewToken;
  const action=approving?'Duyệt':'Hủy';
  info.push('',manual?'Duyệt thủ công chỉ ghi nhận thanh toán tại SCM. Sapo vẫn chờ thanh toán. Hãy đối chiếu trên Sapo trước khi giao hàng hoặc đối soát với đối tác.':
   approving?'Ghi nhận đã thanh toán và chuyển sang xử lý hàng.':
   (r.decision==='pending'?'Hủy đơn chưa thanh toán trên Sapo. ':'Đóng đối soát đơn chưa thanh toán. ')+
   'Không hoàn tiền, không tự cấm người chơi hay đăng lại sản phẩm. Các món còn hạn có thể thanh toán riêng.');
  const reference=manual?'<label for="reference">Mã giao dịch ngân hàng<input id="reference" name="manualReference" required autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" pattern="\\s*[A-Za-z0-9._\\/\\-]{6,80}\\s*" aria-describedby="ref-help" title="'+esc(errors.review_reference)+'"></label>'+
   '<small id="ref-help">Dùng 6–80 ký tự (A–Z, a–z, 0–9, . _ / -). Không nhập số tài khoản, mật khẩu hay OTP.</small>':'';
  const check=manual?'Tôi đã đối chiếu sao kê, xác nhận đúng khách #'+params.customer+', đúng đơn và nhận đủ '+cash(r.total)+', kể cả khi khách trả muộn.':
   approving?'Tôi đã nhận đủ '+cash(r.total)+' và đồng ý ghi nhận cả trường hợp thanh toán muộn.':
   'Tôi đã đối chiếu Sapo và tài khoản nhận tiền, xác nhận khách chưa thanh toán.';
  const ok=await ask(action+(r.count>1?' cả đơn gộp '+r.count+' món?':' đơn?'),info.join('\n'),
   approving?'Xác nhận duyệt đơn':'Xác nhận hủy đơn',approving?'primary':'danger',lines+reference+attest(check));
  if(manual&&ok)params.manualReference=ok.value;
  return ok
 }
 async function paymentDecision(op,id){
  const inList=!current&&tab==='dues';
  const i=inList?data.items.find(row=>row.id===id):current?.item;
  if(!i||i.id!==id||!data.live||!paymentOps(i).includes(op))throw Error('changed');
  const params={id,rev:i.rev,customer:i.leader,price:i.price,deadline:i.deadline};
  const reload=()=>inList?refresh():details(id);
  if(payState(i)==='review'){
   params.orderId=i.orderId||null;
   try{if(!await reviewDecision(op,params))return}
   catch(e){if(e.message==='review_changed'||e.message==='changed')await reload();throw e}
  }else{
   const summary=i.title+' · '+id+'\nKhách #'+i.leader+' · Giá thắng '+cash(i.price)+'\nHạn thanh toán '+date(i.deadline);
   const unpaid=attest('Tôi đã đối chiếu đơn Sapo và tài khoản nhận tiền, xác nhận khách chưa thanh toán.');
   params.banApplies=!!i.banApplies;
   if(op==='banWinner'){
    if(!await ask('Cấm người chơi?',summary+'\n\nKhách #'+i.leader+' sẽ bị khóa quyền đấu giá vĩnh viễn. Đơn khác và hàng Keep Stack vẫn được giữ nguyên. Sản phẩm không tự đăng lại.',
      'Xác nhận cấm đấu giá','danger',unpaid))return
   }else if(!await ask('Đăng lại sản phẩm?',summary+'\n\nTạo bản nháp với ảnh, mô tả và giá khởi điểm '+cash(i.opening)+'. Chọn giờ chốt trước khi mở phiên mới. Thao tác này không thay đổi quyền đấu giá của khách.',
     'Tạo bản nháp','primary',unpaid))return
  }
  params.checkedPayment=true;
  let result;
  try{result=await change(op,params)}
  catch(e){
   if(['changed','review','pending','review_changed','review_paid','review_wait','review_unpaid'].includes(e.message))await reload();
   throw e
  }
  if(op==='relist'){
   await details(result.id);
   if(current.item.phase==='draft')editor(current.item);
   tell('Đã tạo bản nháp đăng lại. Hãy chọn giờ kết thúc rồi lưu nháp.');
   return
  }
  await reload();
  $('#sale-outcome')?.scrollIntoView({block:'nearest'});
  tell(params.manualReference?'SCM đã ghi nhận thanh toán. Hãy đối chiếu trên Sapo trước khi giao hàng hoặc đối soát với đối tác.':
   {banWinner:'Đã cấm người chơi tham gia đấu giá.',approveWinner:'Đã duyệt đơn.',cancelWinner:'Đã hủy đơn.'}[op])
 }
 async function move(op,id){
  const i=current.item;
  if(!Object.hasOwn(opLabel,op)||op==='publish')throw Error('invalid');
  if(id!==i.id)throw Error('changed');
  const text={
   preview:'Ảnh, mô tả và giá dự kiến sẽ hiển thị cho khách. Chưa nhận giá.',
   hide:'Sản phẩm sẽ được ẩn khỏi trang khách và chuyển về bản nháp để bạn chỉnh sửa.',
   archive:'Bản nháp sẽ chuyển vào Lưu trữ. Bạn có thể khôi phục bằng bộ lọc trạng thái.',
   restore:'Đưa sản phẩm về danh sách bản nháp riêng tư.',
   publishNow:`Đây là phiên bán thật, công khai ngay khi bạn xác nhận.\nKhởi điểm ${cash(i.opening)}. Bước giá đầu tiên ${cash(i.step)}.\nGiữ nguyên giờ chốt ${date(i.stop)} (giờ Việt Nam). Người thắng có 12 giờ để thanh toán. Sau khi mở, thông tin phiên được khóa.`,
   publishSale:`Mở lúc ${date(i.start)}, chốt lúc ${date(i.stop)} (giờ Việt Nam).\nKhởi điểm ${cash(i.opening)}. Bước giá tự điều chỉnh, ban đầu ${cash(i.step)}.\nĐây là phiên bán thật. Sau khi lên lịch, thông tin được khóa. Người thắng có 12 giờ để thanh toán.`,
   collected:`Khách #${i.leader} · Đơn Sapo ${order(i)} · ${cash(i.price)}.\nChỉ xác nhận sau khi đã kiểm tra người nhận và giao đúng món hàng. Thao tác này kết thúc giữ hàng tại cửa hàng.`,
   finishSale:i.bids?
    `${i.bids} lượt trả giá · ${i.participants} người tham gia.\nGiá chốt ${cash(i.price)}. Món hàng sẽ vào giỏ người đang dẫn đầu. Khách có 12 giờ từ khi chốt để thanh toán.\nPhiên sẽ kết thúc ngay thay vì ${date(i.stop)}. Không thể mở lại.`:
    `Chưa có lượt trả giá. Phiên sẽ kết thúc ngay và không có người thắng. Không tạo đơn hàng. Không thể mở lại.`,
   cancel:`Phiên có ${i.bids} lượt trả giá của ${i.participants} người tham gia. ${i.sale?'Sẽ không có người thắng.':'Tiền cọc đang giữ sẽ được hoàn vào ví của khách.'} Không thể mở lại phiên này.`,
   invoice:`Kiểm tra sản phẩm Sapo giá ${cash(i.due)}, SKU SCMA-WIN-${i.id.toUpperCase()}. Người thắng sẽ dùng sản phẩm này để thanh toán.`
  };
  const field=op==='invoice'?'<label>Mã sản phẩm Sapo<input id="reference" required inputmode="numeric" pattern="[1-9][0-9]{0,18}"></label>':'';
  const ok=await ask(opLabel[op]+'?',i.title+(i.partnerName?' · '+i.partnerName+' (#'+i.partnerId+')':'')+'\n\n'+text[op],op==='publishNow'?'Xác nhận mở bán':op==='finishSale'?'Xác nhận kết thúc':opLabel[op],op==='cancel'?'danger':'',field);
  if(!ok)return;
  try{
   await change(op,{id,rev:i.rev,bids:i.bids,participants:i.participants,due:i.due,product:ok.value,...(op==='finishSale'?{price:i.price,stop:i.stop}:{}),...(op==='collected'?{customer:i.leader,orderId:i.orderId}:{})});
  }catch(err){
   if(op==='finishSale'&&err.message==='changed'){
    await details(id);
    tell('Phiên vừa thay đổi. Hãy kiểm tra lại giá và trạng thái phiên.',true);
    return
   }
   if(err.message==='time'&&['publishNow','publishSale'].includes(op)){
    await details(id);
    tell('Thời gian đã thay đổi. Phiên chưa mở. Vui lòng kiểm tra lại giờ bắt đầu và giờ chốt.',true);
    return
   }
   throw err
  }
  await details(id);
  if(op==='finishSale'){
   tell(current.item.winnerCart?'Đã chốt phiên và đưa món thắng vào giỏ.':'Đã kết thúc phiên.');
   const result=$('#sale-outcome');
   if(result)result.scrollIntoView({block:'nearest'})
  }else tell(op==='publishNow'?'Đã mở phiên đấu giá.':'Đã cập nhật phiên.')
 }
 async function convertSlabs(){
  data=await api('overview',{},true);
  if(!data.saleMode)throw Error('changed');
  const title=head('Chuyển slab sang Mua ngay'),sellers=(data.assignablePartners||[]).filter(p=>p.kind==='single');
  if(!sellers.length){
   page(title+noItems('Chưa có đối tác Thẻ lẻ','Cấp quyền đối tác Thẻ lẻ trước khi chuyển slab.','<a class="button" href="/dau-gia?doi-tac=1">Quản lý đối tác</a>'));
   return
  }
  const rule='Chỉ chuyển slab có người thắng đã quá hạn và chưa thanh toán. Bỏ qua thẻ đã thanh toán, đang giữ hoặc cần đối soát. Không cấm người chơi.';
  const summary='Tạo bản nháp Mua ngay trong kho đối tác. Thẻ chưa có giá và vẫn ẩn cho đến khi đăng bán. Không mở phiên đấu giá mới.';
  page(title+'<form id="slabs" class="panel pad stack"><p class="note">'+rule+'</p>'+
   '<label>Đối tác Thẻ lẻ<select id="seller" required><option value="">Chọn đối tác</option>'+
   sellers.map(p=>'<option value="'+esc(p.id)+'">'+esc(p.name)+' · #'+esc(p.id)+'</option>').join('')+'</select></label>'+
   '<p>'+summary+'</p><div class="bar right"><button class="primary" type="submit">Xem trước danh sách</button></div></form>');
  $('#slabs').onsubmit=e=>{
   e.preventDefault();
   run(async()=>{
    const partnerId=$('#seller').value;
    const sheet=await api('previewSlabs',{partnerId},true);
    const {rows,skipped,token,partnerName}=sheet;
    if(sheet.partnerId!==partnerId||!sellers.some(p=>p.id===partnerId&&p.name===partnerName)||
     !Array.isArray(rows)||!Array.isArray(skipped)||(rows.length&&!token)||!rows.every(r=>r.stockCode))throw Error('sheet_slab');
    const name=partnerName+' (#'+partnerId+')',count=rows.length;
    const lines=items=>'<ol class="decision-lines">'+items.map(r=>
     '<li><b>'+esc(r.title)+'</b><small>'+esc(r.id)+' · '+esc(r.reason||('Mã kho '+r.stockCode))+'</small></li>').join('')+'</ol>';
    const list=(count?lines(rows):'')+(skipped.length?'<h3>Bỏ qua '+skipped.length+' slab</h3>'+lines(skipped):'');
    const action='Tạo '+count+' bản nháp';
    const ok=await ask(count?action+' cho '+name+'?':'Không có slab đủ điều kiện',count?summary+' '+rule:name+'\n'+rule,
     count?action:'','primary',list+(count?attest('Tôi xác nhận chuyển '+count+' slab quá hạn chưa thanh toán cho '+name+'. Không cấm người chơi.'):''));
    if(!count||!ok)return;
    const result=await change('publishSlabs',{partnerId,token,checkedPayment:true,noBan:true});
    if(!result.saved||result.ids?.length!==count)throw Error('service');
    page(title+'<section class="panel pad stack"><h2>Đã tạo '+count+' bản nháp Mua ngay</h2>'+
     '<p>'+esc(name)+' có thể đặt giá và đăng bán trong kho đối tác. Các thẻ vẫn ẩn với khách.</p>'+
     '<div class="bar"><a class="button" href="/dau-gia?doi-tac=1">Quản lý đối tác</a>'+btn('list','Danh sách phiên')+'</div></section>')
   })
  }
 }
 async function boxSet(){
  const sheet=await api('previewBoxSet',{},true);
  if(!sheet.token||sheet.rows?.length!==6||!sheet.rows.every((r,n)=>r.opening===0&&r.stop===1798606800+n*60&&r.photos>0))throw Error('changed');
  const lines='<ol class="decision-lines">'+sheet.rows.map(r=>{
   const s=r.specs;
   const details=[r.photos+' ảnh',s?.packs&&s.packs+' pack/box',s?.cards&&s.cards+' thẻ/pack'].filter(Boolean);
   return '<li><b>'+vn(r.stop).slice(-5)+'</b> · '+esc(r.title)+'<small>'+esc(details.join(' · '))+'</small></li>'
  }).join('')+'</ol>';
  if(!await ask('Mở 6 phiên box mới?', 'Mỗi phiên 1 box, khởi điểm 0₫. Chốt ngày 30/12/2026 theo giờ Việt Nam. SCM giữ nguyên đơn cũ và không tự trừ tồn kho Mua ngay.', 'Mở 6 phiên','primary',lines))return;
  const result=await change('publishBoxSet',{token:sheet.token});
  if(!result.saved)throw Error('service');
  tab='lots';filter='open';search='';await refresh();tell('Đã mở 6 phiên box chốt trưa 30/12.')
 }
 async function dec25(){
  const sheet=await api('previewDec25',{},true);
  if(!sheet.token||sheet.rows?.length!==34||!sheet.rows.every((r,n)=>r.stop===1798214400+n*60&&r.kind===(n<9?'box':'single')))throw Error('changed');
  const lines='<ol class="decision-lines">'+sheet.rows.map(r=>'<li><b>'+esc(date(r.stop).slice(0,5))+'</b> · '+esc(r.title)+'</li>').join('')+'</ol>';
  if(!await ask('Mở 34 phiên đấu giá tối 25/12?', 'Mở ngay, khởi điểm 0₫. Chốt 9 box từ 23:00 đến 23:08 và 25 slab từ 23:09 đến 23:33, giờ Việt Nam. Không cấm người chơi và không thay đổi đơn cũ.', 'Mở 34 phiên','primary',lines+attest('Đăng lại đúng 25 thẻ chưa thanh toán và mở 9 box, mỗi loại 1 box. Không cấm người chơi.')))return;
  await change('publishDec25',{token:sheet.token,checkedPayment:true,noBan:true});
  tab='lots';filter='open';search='';await refresh();tell('Đã mở 34 phiên ngày 25/12.')
 }
 async function doAction(action,id){
  if(action==='list'&&dirty&&!await ask('Rời bản nháp?','Thay đổi chưa lưu sẽ bị bỏ.','Bỏ thay đổi','danger'))return;
  switch(action){
   case 'slabs':return convertSlabs();
   case 'boxSet':return boxSet();
   case 'dec25':return dec25();
   case 'approveWinner':case 'cancelWinner':case 'banWinner':case 'relist':return paymentDecision(action,id);
   case 'phoneIssue':return issuePhone(id);
   case 'assignPartner':return assignPartner(id);
   case 'checkPhotos':return checkPhotos();
   case 'add':return editor();
   case 'edit':return editor(current.item);
   case 'list':case 'refresh':
    if(action==='refresh'&&current)return details(current.item.id);
    if(action==='list'){
     tab='lots';filter='';search='';
     const url=new URL(location.href);
     if(url.searchParams.has('phien')){url.searchParams.delete('phien');history.replaceState(null,'',url.href)}
    }
    return refresh();
   case 'tab':tab=id;return refresh();
   case 'reset':search=filter='';return list();
   case 'detail':return details(id);
   case 'cover':photos.unshift(...photos.splice(+id,1));dirty=true;return drawPhotos();
   case 'remove':photos.splice(+id,1);dirty=true;return drawPhotos();
   case 'zoom':$('.mainphoto').src=photos[+id].src;return;
   case 'customer':{
    const c=await api('customer',{customer:id},true);
    return ask('Khách #'+id,[c.last_name+' '+c.first_name,c.verifiedPhone?'SĐT đấu giá đã xác thực · '+c.verifiedPhone:c.phone?(c.phoneSource==='auction'?'SĐT đấu giá':'SĐT Sapo')+' · '+c.phone+' (chưa xác minh)': 'Chưa có số điện thoại',c.emailSource==='auction'?'Email đấu giá · '+c.email:(c.email||'Chưa có email')].join('\n'),'Đóng')
   }
   case 'approved':case 'sent':case 'rejected':return withdraw(action,id);
   default:return move(action,id)
  }
 }
 main.addEventListener('click',e=>{
  const el=e.target.closest('[data-act]');
  if(!el||el.disabled)return;
  e.preventDefault();run(()=>doAction(el.dataset.act,el.dataset.id))
 });
 window.addEventListener('beforeunload',event=>{if(dirty){event.preventDefault();event.returnValue=true}});
 window.addEventListener('pageshow',event=>{if(event.persisted)location.reload()});
 let idleTimer;
 function renew(){
  clearTimeout(idleTimer);
  if(!expired)idleTimer=setTimeout(()=>{if(!dirty&&!busy)fail(Error('session'));else renew()},15*60000)
 }
 for(const event of ['pointerdown','keydown'])root.addEventListener(event,renew);
 renew();
 if(section==='the-order'){
  $('section').setAttribute('aria-label','Quản lý thẻ order');
  main.textContent='Đang tải thẻ order…';
  const mod=await import('./card-orders.js?v=1');
  return mod.mountCardOrders({main,api,run,tell,esc,date,icon,active:()=>!expired&&!busy,accountLink:en?'/account?lang=en':'/account'})
 }
 document.addEventListener('visibilitychange',()=>{
  if(!document.hidden&&!expired&&!busy)api('overview',{},true).catch(e=>{
   if(['session','forbidden'].includes(e.message))fail(e)
  })
 });
 try{
  const requested=new URLSearchParams(location.search).get('phien');
  if(/^SCM-[A-F0-9]{12}$/.test(requested||'')){
   data=await api('overview');
   if(data.items.some(i=>i.id===requested))await details(requested);
   else{list();tell('Không tìm thấy phiên trong danh sách.',true)}
  }else await refresh()
 }catch(e){fail(e);if(!expired)main.innerHTML='<div class="panel pad">'+btn('refresh','Thử tải lại')+'</div>'}
}
