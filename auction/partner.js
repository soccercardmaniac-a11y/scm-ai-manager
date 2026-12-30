// Signed partner portal. Only the server decides the role and assigns stock.
const css=__PARTNER_CSS__;
const endpoint='https://scm-ai-manager.onrender.com/scm/auction/partner';
const esc=s=>String(s??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const vnd=n=>Number(n).toLocaleString('vi-VN')+'₫';
const vn=t=>t?new Date(t*1000).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',dateStyle:'short',timeStyle:'short'}):'—';
const utc=s=>s?Date.parse(s+':00+07:00')/1000:null;
const categories={
 supplies:{accessories:'Phụ kiện',sleeves:'Sleeves',toploaders:'Toploaders','magnetic-holders':'Magnetic Holders','slab-accessories':'Phụ kiện Slab','storage-display':'Lưu trữ và trưng bày'},
 single:{'single-cards':'Thẻ lẻ','football-cards':'Thẻ bóng đá','basketball-cards':'Thẻ bóng rổ','other-sports':'Môn thể thao khác','non-sports-cards':'Thẻ ngoài thể thao',autograph:'Chữ ký (Autograph)',numbered:'Thẻ đánh số (Numbered)','patch-relic':'Mảnh áo (Patch / Relic)','base-insert':'Base & Insert','graded-cards':'Thẻ đã chấm điểm (Graded)'}
};
const kindLabel={single:'Thẻ lẻ',supplies:'Supplies'};
const roleOf=p=>p.kind===undefined?'supplies':p.kind;
const stockRule='Dùng một mã cố định cho mỗi thẻ hoặc lô. SCM chặn mã đang bán, đang đấu giá hoặc đã bán ở kho này. Nếu có thẻ giống nhau, dùng ảnh và mã riêng.';
const states={draft:'Bản nháp',archived:'Đã lưu trữ',upcoming:'Sắp mở',open:'Đang mở',won:'Đã chốt',paid:'Đã thanh toán',empty:'Không có lượt đặt',cancelled:'Đã hủy',expired:'Quá hạn',closed:'Đã kết thúc',published:'Đang bán',publishing:'Đang đăng',reserved:'Chờ đăng',creating:'Đang tạo',uploading:'Đang tải ảnh',pending:'Chờ thanh toán',review:'Chờ đối soát',new:'Chờ đóng gói',accepted:'Chờ đóng gói',packed:'Đã đóng gói',kept:'Đã gửi về SCM',sent:'Đã gửi về SCM'};
const err={
 catalog_image:'Sapo chưa nhận được ảnh thẻ này. Hệ thống đã giữ bản nháp và giá đã nhập.',
 image_pending:'Đang chờ Sapo xác nhận ảnh. Hãy cập nhật trước khi thử lại để tránh trùng ảnh.',
 active_offer:'Sản phẩm đang có đề nghị trả giá. Xử lý đề nghị trước khi ẩn.',
 stock:'Tồn kho đã thay đổi. Kiểm tra hàng trước khi đăng bán.',
 direct_missing:'Chưa đủ thông tin giao hàng. Tạm dừng gửi và báo SCM kèm mã đơn.',
 ship_address:'Hãy điền đầy đủ tên người nhận và địa chỉ giao hàng.',ship_phone:'Kiểm tra lại số di động Việt Nam.',
 ship_waiting:'SCM đang gom đủ hàng cho kiện này.',ship_warehouse:'Hãy cập nhật danh sách Keep Stack.',ship_busy:'Một yêu cầu khác đang xử lý. Vui lòng cập nhật Keep Stack.',
 ship_tracking:'Kiểm tra tên hãng và mã vận đơn.',pending:'Đang kiểm tra thanh toán. Nếu đã chuyển tiền, đừng chuyển lại.',
 receipt_unavailable:'Chưa mở được đơn phí ship. Hãy kiểm tra đơn trong tài khoản. Nếu đã chuyển tiền, đừng chuyển lại.',
 ship_retry:'Chưa thể mở thanh toán. Hãy cập nhật Keep Stack và kiểm tra yêu cầu đã tạo. Nếu đã chuyển tiền, đừng chuyển lại.',
 unset_confirm:'Hãy cập nhật danh sách và xác nhận các đơn chưa có tỷ lệ.',stock_code:'Mã thẻ cần 1–48 ký tự, gồm chữ không dấu hoặc số. Có thể dùng thêm khoảng trắng, dấu chấm, gạch ngang và gạch dưới.',
 stock_conflict:'Thẻ đã có trong kho hoặc đang gắn với một phiên khác. Kiểm tra mã, tiêu đề và ảnh trước khi đăng.',
 partner_exists:'Tài khoản đã có kho hoặc kho Supplies đã có người quản lý. Hãy cập nhật danh sách.',
 kind_locked:'Tài khoản chỉ có thể được cấp lại quyền cho nhóm hàng cũ.',
 email_invalid:'Hãy nhập đúng địa chỉ email của tài khoản SCM.',
 email_not_found:'Không tìm thấy tài khoản SCM. Hãy kiểm tra email hoặc đề nghị người nhận đăng ký tài khoản.',
 email_inactive:'Tài khoản SCM chưa hoạt động. Hãy đề nghị người nhận kích hoạt tài khoản.',
 email_ambiguous:'Có nhiều tài khoản dùng email này. Hãy kiểm tra lại trên Sapo trước khi cấp quyền.',
 email_changed:'Thông tin tài khoản đã thay đổi. Hãy tra cứu lại email.',
 lookup_expired:'Kết quả đã hết hạn. Hãy tra cứu lại email.',
 lookup_failed:'Chưa tra cứu được tài khoản trên Sapo. Vui lòng thử lại sau.',
 role_exists:'Tài khoản đã có quyền này. Hãy cập nhật danh sách.',
 self:'Bạn đang dùng tài khoản chủ cửa hàng và đã có quyền quản lý.',
 blocked:'Tài khoản đang bị hạn chế. Hãy kiểm tra trước khi cấp quyền.',
 grading_offline:'Chưa thể quản lý quyền chụp ảnh Grading. Vui lòng thử lại sau.',
 session:'Phiên đăng nhập đã thay đổi. Hãy đăng nhập lại.',forbidden:'Tài khoản chưa có quyền thực hiện thao tác này. Hãy liên hệ chủ cửa hàng SCM nếu cần hỗ trợ.',
 service:'Chưa kết nối được với SCM. Vui lòng thử lại.',offline:'SCM đang tạm dừng thao tác này. Hãy thử lại sau.',
 invalid:'Kiểm tra lại các trường vừa nhập.',rate:'Bạn thao tác quá nhanh. Hãy chờ một chút rồi thử lại.',
 duplicate:'Dữ liệu đã thay đổi. Kiểm tra danh sách trước khi đăng lại.',review:'Cần SCM kiểm tra trước khi tiếp tục. Hãy liên hệ chủ cửa hàng.',
 orders_unavailable:'Chưa thể cập nhật đơn hàng từ Sapo. Hãy thử lại sau.',changed:'Trạng thái vừa thay đổi. Hãy cập nhật lại.',
 time:'Hãy chọn thời gian hợp lệ theo giờ Việt Nam.',
 expired:'Phiên thanh toán đã hết hạn. Hãy cập nhật Keep Stack.',photo:'Ảnh chưa hợp lệ. Vui lòng chọn ảnh khác.',
 photo_count:'Hãy chọn từ 1 đến 4 ảnh.',duplicate_photo:'Ảnh này đã có trong danh sách.',
 photo_size:'Mỗi ảnh cần nhỏ hơn 20 MB.',photo_dimensions:'Kích thước ảnh không hợp lệ.',
 photo_heic:'Hãy lưu ảnh HEIC sang JPG rồi tải lại.',photo_bytes:'Ảnh quá lớn. Vui lòng chọn ảnh nhỏ hơn.',
 photo_format:'Hãy chọn ảnh JPG, PNG hoặc WebP.',photo_decode:'Không thể đọc ảnh này. Hãy chọn ảnh khác.',photo_read:'Hãy lưu ảnh về máy rồi chọn lại.'
};
const paths={
 open:'M5 19 19 5M6 5h13v13',
 back:'M20 12H4m7-7-7 7 7 7',plus:'M12 4v16M4 12h16',refresh:'M20 11A8 8 0 1 0 18 17M20 5v6h-6',
 box:'m3 7 9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5',
 shop:'M4 11v10h16V11M2 10l3-7h14l3 7c0 4-5 4-5 0 0 4-5 4-5 0 0 4-5 4-5 0 0 4-5 4-5 0ZM9 21v-6h6v6',
 bid:'M3 21h12M9 7l3-3 7 7-3 3ZM3 13l3-3 7 7-3 3ZM8 12l3-3M14 12l-3 3M14 13l7 7',
 ship:'M2 17V5h12v12m0-9h4l4 5v4h-2m-12 0h8m-14 0h2M8.5 17a2.25 2.25 0 1 1-4.5 0 2.25 2.25 0 0 1 4.5 0ZM20 17a2.25 2.25 0 1 1-4.5 0 2.25 2.25 0 0 1 4.5 0Z',
 photo:'M3 5h18v14H3ZM3 16l5-5 5 5 3-3 5 5M16 9h.1',close:'M6 6l12 12M18 6 6 18'
};

 const icon=key=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[key]}"/></svg>`;
 const btn=(action,label,cls='',id='',symbol='')=>`<button type="button" data-action="${action}" data-id="${esc(id)}" class="${cls}">${symbol?icon(symbol):''}${esc(label)}</button>`;
 const pill=(label,cls='')=>`<span class="pill ${cls}">${esc(label)}</span>`;
 const state=s=>pill(Object.hasOwn(states,s)?states[s]:'Cần kiểm tra',['open','paid','published','sent','kept'].includes(s)?'green':['new','pending','review','expired'].includes(s)?'amber':'');
 const empty=(symbol,title,body,act='')=>`<div class="empty"><span class="symbol">${icon(symbol)}</span><h3>${esc(title)}</h3><p>${esc(body)}</p>${act}</div>`;
 const header=(title,desc,actions='')=>`<header><div class="detail"><h1>${esc(title)}</h1><p>${esc(desc)}</p></div><div class="actions">${actions}</div></header>`;
 const back='<a class="back" href="/dau-gia">'+icon('back')+'Trang đấu giá</a>';
 const scope='Đối tác được đăng bán và mở đấu giá trong nhóm hàng được duyệt, chỉ xử lý phần hàng của kho mình. Chỉ đơn giao thẳng đủ điều kiện mới cho phép xem thông tin người nhận sau khi đóng gói. Hệ thống tự giao việc cho đối tác ngay sau khi xác nhận thanh toán.';
 function productURL(url){
  if(typeof url!=='string'||!url.trim())return '';
  try{
   const u=new URL(url,'https://scmhobbystore.com');
   if(u.origin==='https://scmhobbystore.com'&&!u.username&&!u.password&&/^\/[a-z0-9-]+\/?$/.test(u.pathname))return u.origin+u.pathname
  }catch{}
  return ''
 }
 function publicLink(url){
  const href=productURL(url);
  return href?`<a rel="noopener noreferrer" target="_blank" href="${esc(href)}">Xem sản phẩm ↗</a>`:''
 }
 function productPhoto(raw){
  if(typeof raw!=='string'||raw.length>1024)return '';
  if(/^https:\/\/bizweb\.dktcdn\.net\/100\/731\/089\/products\/[a-z0-9_-][a-z0-9_.-]{0,238}\.(?:jpe?g|webp|png|gif|avif)(?:\?v=[0-9]{1,20})?$/i.test(raw))return raw;
  const media=endpoint.slice(0,endpoint.lastIndexOf('/'))+'/media/';
  return raw.startsWith(media)&&/^SCM-[A-F0-9]{12}\/[0-9a-f]{64}\.jpg$/.test(raw.slice(media.length))?raw:''
 }
 // Private previews are returned only in the authenticated catalogue.
 // Never substitute a remote URL when an inline thumbnail is invalid.
 function privateThumb(raw){
  if(typeof raw!=='string'||raw.length>131072||raw.length%4||!raw.startsWith('/9j/'))return '';
  try{
   const bytes=atob(raw);
   if(bytes.endsWith('\xff\xd9')&&btoa(bytes)===raw)return 'data:image/jpeg;base64,'+raw
  }catch{}
  return ''
 }
 function productSummary(i,badge=''){
  const href=i.stage==='published'&&i.visible!==false&&!i.visibilityPending&&productURL(i.url);
  const photo=Object.hasOwn(i,'thumb')?privateThumb(i.thumb):href&&productPhoto(i.photo);
  const cover='<span class="product-cover" aria-hidden="true">'+icon('photo')+
   (photo?'<img src="'+esc(photo)+'" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer">':'')+'</span>';
  const title=cover+esc(i.name);
  const display=href?`<a class="product-title" href="${esc(href)}" target="_blank" rel="noopener noreferrer" title="Xem sản phẩm trong thẻ mới">${title}${icon('open')}</a>`:title;
  return `<div class="product-summary"><h3>${display}</h3>${i.stockCode?'<small>Mã thẻ · '+esc(i.stockCode)+'</small>':''}<div class="product-price"><strong>${vnd(i.price)}</strong>${badge}</div></div>`
 }
 function lotLink(n){return Number.isInteger(n)&&n>10000&&n<100000000?`<a href="/dau-gia?page=${n}" rel="noopener noreferrer" target="_blank">Xem phiên ↗</a>`:''}
 export async function mount(host,ticket){
  if(window.self!==window.top)throw Error('session');
  if(new URLSearchParams(location.search).get('giao-hang')==='1'){
   const mod=await import('./shipping.js?v=1');
   return mod.mount(host,ticket)
  }
  const root=host.attachShadow({mode:'open'}),$=s=>root.querySelector(s);
  root.innerHTML='<style></style><main tabindex="-1"><p>Đang kiểm tra quyền truy cập…</p></main><dialog aria-labelledby="prompt"></dialog><div role="status" id="notice" hidden></div>';
  $('style').textContent=css;
  root.addEventListener('error',e=>{
   if(e.target.matches?.('.product-cover img,.draft-card img'))e.target.remove()
  },true);
  const main=$('main'),dialog=$('dialog'),notice=$('#notice');
  let data,tab='orders',page=1,photos=[],pending,dirty=false,ended=false,busy=false,polling=false,rows=[],noticeTimer,refreshTimer,serial=0;
  let known=null,waiting=0,moreOrders=false;
  function tell(message,cls='bad',duration=10000){
   clearTimeout(noticeTimer);notice.className=cls;notice.textContent=message;notice.hidden=false;
   noticeTimer=setTimeout(()=>notice.hidden=true,duration)
  }
  function paint(html){
   main.innerHTML=html;
   if(host.getBoundingClientRect().top<0)host.scrollIntoView({block:'start'})
  }
  function clear(){
   serial++;tool=null;data=pending=null;known=null;photos=[];rows=[];dirty=false;ended=true;
   clearInterval(refreshTimer);clearInterval(deadlineTimer);dialog.close();dialog.replaceChildren();
   notice.textContent='';notice.hidden=true;main.replaceChildren()
  }
  function fail(e){
   if(ended)return;
   const msg=Object.hasOwn(err,e.message)?err[e.message]:err.service;
   if(e.message==='session'||e.message==='forbidden'){
    clear();paint(`<section class="panel stack"><h2>${esc(msg)}</h2><a href="/dau-gia?doi-tac=1">Kiểm tra lại quyền</a></section>`)
   }else{
    if(!data&&!tool)paint(`<div class="panel stack"><p>${esc(msg)}</p>${btn('refresh','Thử lại')}</div>`);
    else tell(msg)
   }
  }
  async function api(op,args={},write=false){
   const proof=await ticket(write||op==='orders');
   if(!proof||ended)throw Error('session');
   const stop=new AbortController(),timer=setTimeout(()=>stop.abort(),['createProduct','showDraft','showDraftFor','setVisibility','startShip','payShip','acceptShip','sendShip','shipAddress'].includes(op)?120000:45000);
   try{
    const res=await fetch(endpoint,{method:'POST',body:JSON.stringify({...args,op,proof}),credentials:'omit',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer',headers:{'content-type':'application/json'},signal:stop.signal});
    const response=await res.json();
    if(!res.ok||response.error)throw Error(response.error||'service');
    if(ended)throw Error('session');
    return response
   }finally{clearTimeout(timer)}
  }
  async function run(fn){
   if(ended||busy||navigating)return;
   serial++;busy=true;main.inert=true;main.setAttribute('aria-busy','true');notice.hidden=true;
   try{await fn()}catch(e){fail(e)}
   finally{busy=false;main.inert=false;main.removeAttribute('aria-busy')}
  }
  function ask(title,content,action,danger=false){
   dialog.innerHTML=`<form method="dialog" class="stack"><h2 id="prompt">${esc(title)}</h2>${content}<div class="actions"><button value="no" type="button" autofocus>Quay lại</button><button class="${danger?'danger':'primary'}" type="submit" value="yes">${esc(action)}</button></div></form>`;
   dialog.querySelector('[value=no]').onclick=()=>dialog.close('no');dialog.returnValue='no';
   return new Promise(resolve=>{
    dialog.onclose=()=>{dialog.replaceChildren();resolve(!ended&&dialog.returnValue==='yes')};dialog.showModal()
   })
  }
  function member(){
   paint(`<section class="center stack">${back}${personal}<div class="panel stack"><div class="title"><span class="symbol">${icon('shop')}</span><h2>Tài khoản chưa có quyền đối tác</h2></div>
    <p>Để quản lý kho, hãy liên hệ chủ cửa hàng SCM và cung cấp email bạn dùng để đăng nhập SCM.</p>
    ${btn('refresh','Kiểm tra lại quyền','primary','','refresh')}</div></section>`)
  }
  // Count from the server clock. An incorrect device time must not move the cutoff.
  let clockOffset=0;
  const clock=()=>Math.floor(Date.now()/1000+clockOffset);
  function syncClock(now){
   if(Number.isSafeInteger(now)&&now>0)clockOffset=now-Date.now()/1000;
  }
  function remaining(due,now){
   const seconds=due-now,late=seconds<=0;
   const minutes=Math.floor(Math.abs(seconds)/60),hours=Math.floor(minutes/60);
   const span=minutes?(hours?hours+' giờ ':'')+(minutes%60?minutes%60+' phút':''):'dưới 1 phút';
   return {label:(late?'Quá hạn ':'Còn ')+span.trim(),tone:late?'late':seconds<=14400?'soon':''}
  }
  const exactVN=new Intl.DateTimeFormat('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',hour:'2-digit',minute:'2-digit',second:'2-digit',day:'2-digit',month:'2-digit',year:'numeric',hourCycle:'h23'});
  function deadline(r){
   if(!Number.isSafeInteger(r.dueAt)||r.dueAt<=0)return '';
   const d=remaining(r.dueAt,clock());
   return `<div class="deadline"><span>Hạn gửi · ${r.route==='direct'?'24':'48'} giờ từ lúc thanh toán</span><b>${exactVN.format(r.dueAt*1000)} (giờ VN)</b><strong data-due="${r.dueAt}" class="${d.tone}">${d.label}</strong></div>`
  }
  function tickDeadlines(){
   if(document.hidden||ended)return;
   const now=clock();
   for(const el of main.querySelectorAll('[data-due]')){
    const mark=remaining(Number(el.dataset.due),now);
    if(mark.label!==el.textContent)el.textContent=mark.label;
    if(mark.tone!==el.className)el.className=mark.tone
   }
  }
  const deadlineTimer=setInterval(tickDeadlines,15000);
  const buckets={all:'Cần xử lý',direct:'Chờ đối tác giao thẳng',verify:'Xác minh giao thẳng',transfer:'Chờ chuyển',receive:'Kiểm nhận',send:'Giao ngay',review:'Kiểm tra',received:'Đã xử lý'};
  function trackingHTML(tracking,company){
   const code=String(tracking||'').trim(),carrier=String(company||'').trim();
   const spx=/\b(?:SPX|Shopee\s*(?:Express|Xpress))\b/i.test(carrier)||
    ((!carrier||/^Sapo(?:\s*Express)?$/i.test(carrier))&&/^SPX/i.test(code));
   if(!spx||!/^[A-Za-z0-9][A-Za-z0-9./_-]{2,63}$/.test(code))return esc(code);
   return `<a href="https://spx.vn/track?${encodeURIComponent(code)}" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" aria-label="Theo dõi vận đơn ${esc(code)} trên SPX">${esc(code)}</a>`
  }
  const trackingLine=r=>r.route==='direct'&&r.tracking?`<small class="ship-tracking">${esc(r.carrier)} · ${trackingHTML(r.tracking,r.carrier)}</small>`:'';
  const dispatchState=(r,s)=>r.route==='review'?pill('Cần kiểm tra','amber'):r.route==='direct'&&s==='sent'?pill(r.verified?'Đã xác minh giao hàng':'Đã gửi khách',r.verified?'green':'blue')
   :r.received===true||r.arrived||r.intakeAt?pill('SCM đã nhận','green'):state(s);
  async function intake(view='all',n=1){
   const s=await api('intake',{view,page:n},true);
   syncClock(s.now);
   tab='tools';tool={op:'intake',n,view,s};
   const total=['send','receive','review','transfer','direct','verify'].reduce((a,k)=>a+(s.counts[k]||0),0);
   const list=s.rows.map((r,i)=>{
    const awaiting=['direct','transfer'].includes(r.task);
    const status=r.task==='review'?buckets.review:r.route==='direct'?(r.verified?'Đã xác minh giao hàng':buckets[r.task]):r.shipped?'Đã gửi khách':buckets[r.task];
    const action=r.task==='verify'?'Kiểm tra vận đơn':r.task==='send'?'Kiểm tra để giao':r.task==='receive'?'Kiểm hàng nhập kho':r.task==='review'?'Mở đối soát':'Xem mặt hàng';
    return `<article class="panel stack"><div class="spread"><div class="detail tight"><h3>${esc(r.number)} · ${r.task==='send'?'Gửi chung từ SCM':esc(r.name)}</h3><small>${r.route==='direct'?'Giao thẳng cho khách':r.delivery==='stack'?'Keep Stack':'Giao hàng'} · ${vn(r.since)}${r.arrived?' · Nhập kho '+vn(r.arrived):''}</small>${trackingLine(r)}</div>${pill(status,r.task==='review'?'amber':'blue')}</div>
     ${awaiting?deadline(r):''}
     <div class="spread"><div class="row">${awaiting?state(r.state):''}</div>
     ${btn('checkIntake',action,['send','receive','verify'].includes(r.task)?'primary':'',i)}</div></article>`
   }).join('');
   paint(`${toMain()}${header('Nhập kho & giao hàng','Đối tác có 24 giờ để gửi thẳng cho khách hoặc 48 giờ để gửi về SCM, tính từ khi thanh toán.',btn('intake','Cập nhật','',view,'refresh'))}
   <div class="stack"><section class="panel stack"><div class="spread"><h2>Việc cần làm · ${total}</h2>${pill(s.overdue+' đơn quá hạn gửi',s.overdue?'amber':'green')}</div>
    <div class="row">${Object.entries(buckets).map(([k,v])=>btn('intake',v+' · '+(k==='all'?total:s.counts[k]||0),view===k?'primary':'',k)).join('')}</div>
    <div class="spread rule"><span class="detail">Keep Stack · ${s.ships} kiện chờ gửi · ${s.pickups} lượt hẹn lấy</span>${btn('stack','Mở Keep Stack','','scm','box')}</div>
    <small>Xác nhận nhập kho hoặc xác minh giao thẳng trước khi đối soát. Chỉ ghi nhận đã trả sau khi chuyển tiền.</small></section>
   ${list||empty('box','Chưa có việc ở mục này','Cập nhật khi có đơn mới.')}
   <div class="pager">${n>1?btn('intakePage','Trang trước','',n-1):''}<small>Trang ${n}</small>${s.more?btn('intakePage','Trang sau','',n+1):''}</div></div>`)
  }
  async function inspectStock(index){
   if(tool?.op!=='intake')return;
   const r=tool.s.rows[index],{view,n}=tool;
   if(!r)return;
   if(r.task==='review')return showTool('finance',r.cid);
   const ids={orderId:r.oid,id:r.cid},info=await api('inspectIntake',ids,true);
   const direct=info.route==='direct';
   if((r.route==='direct')!==direct||info.route==='review')throw Error('changed');
   if(direct&&r.task==='verify'&&(!info.tracking||!info.carrier||!info.shipped||!info.binding))throw Error('changed');
   const verify=direct&&r.task==='verify'&&!info.verified;
   const send=!direct&&r.task==='send'&&info.stage==='ready'&&info.allLines?.length;
   const receive=!direct&&r.task==='receive'&&!info.arrived;
   const lines=send?info.allLines:info.lines;
   const label=verify?'Xác nhận giao thành công':send?'Ghi nhận đã gửi khách':'Xác nhận nhập kho';
   paint(`${btn('intakePage','Quay lại danh sách','back',n,'back')}
    <section class="center panel stack"><h2>${esc(info.number)} · ${send?'SCM giao hàng':esc(r.name)}</h2>
    ${direct?`<div class="route-note direct"><div><b>Giao thẳng cho khách</b>${trackingLine(info)}${info.shipped?`<small>Đã gửi ${vn(info.shipped)}</small>`:''}</div></div>`:''}
    ${['direct','transfer'].includes(r.task)?deadline(r):''}
    ${linesHtml(lines)}
    ${send||receive||verify?`<form id="receive-stock" class="stack rule">
    ${verify?'<p>Tra cứu mã vận đơn trên hệ thống của hãng. Chỉ xác nhận khi đơn đã giao thành công. Nếu hàng đang đi, hoàn về hoặc có khiếu nại, tạm dừng đối soát. Đối tác trả toàn bộ phí giao thẳng. SCM không hoàn phí.</p>':send?'<p>Kiểm tra cả hàng SCM trong đơn gốc trên Sapo, tạo vận đơn tại Sapo và chỉ ghi nhận sau khi bàn giao. Thao tác này không tạo thêm vận đơn.</p><label>Mã vận đơn<input name="tracking" required maxlength="64" minlength="3" autocomplete="off"></label>':'<p>Đối chiếu từng mặt hàng, số lượng và tình trạng. Nếu thiếu hoặc hỏng, quay lại và giữ nguyên trạng thái chờ.</p>'}
    <label class="row"><input type="checkbox" style="width:20px" name="checked" required>${verify?'Đã tra cứu vận đơn và xác minh giao hàng thành công':send?'Đã bàn giao đủ hàng cho đơn vị vận chuyển':'Đã nhận đủ và kiểm tra hàng tại SCM'}</label><button class="primary">${label}</button></form>`:
    `<p class="info">${direct?(info.verified?'Đã xác minh giao hàng lúc '+vn(info.verified):'Chờ đối tác cập nhật vận đơn giao thẳng.'):info.arrived?'SCM đã xác nhận nhập kho.':'Chờ đối tác xác nhận đã chuyển hàng về SCM.'}</p>`}</section>`);
   const form=$('#receive-stock');
   if(form)form.onsubmit=e=>{
    e.preventDefault();
    if(!form.reportValidity()||!form.elements.namedItem('checked').checked)return;
    const tracking=send?form.elements.tracking.value.trim():null;
    run(async()=>{
     const op=verify?'verifyDirect':send?'recordDispatch':'receiveStock';
     if(!await ask(label+'?',`<b>${esc(info.number)} · ${verify?esc(info.tracking):send?esc(tracking):esc(r.name)}</b><p>${send?'Đã gửi đầy đủ các món trong đơn.':'Thao tác này mở bước đối soát khi đủ điều kiện. Chưa chuyển tiền cho đối tác.'}</p>`,label))return;
     await api(op,{...ids,confirm:op,binding:info.binding,checked:true,...(send?{tracking}:{})},true);
     await intake(view,n);tell(verify?'Đã xác minh giao hàng.':send?'Đã ghi nhận mã vận đơn.':'Đã nhận hàng tại SCM.','good')
    })
   }
  }
  async function delegate(id){
   if(data.role!=='owner'||!data.partners.some(i=>i.active&&i.id===id))throw Error('changed');
   const partner=await api('catalogFor',{id},true);
   if(partner.id!==id||!Object.hasOwn(kindLabel,partner.kind))throw Error('changed');
   data={...data,kind:partner.kind,categories:partner.categories,delegate:partner};
   tab='products';compose()
  }
  const rights={
   single:{label:'Đối tác Thẻ lẻ',hint:'Đăng bán và đấu giá thẻ trong kho riêng.'},
   supplies:{label:'Đối tác Supplies',hint:'Quản lý kho phụ kiện duy nhất của cửa hàng.'},
   shipping:{label:'Nhân viên giao hàng',hint:'Soạn đơn, xem thông tin người nhận và cập nhật vận đơn.'},
   grading:{label:'Nhân viên chụp ảnh Grading',hint:'Tra cứu slab và gửi ảnh. Chủ cửa hàng duyệt ảnh và quản lý điểm.'}
  };
  const accountCard=person=>`<div class="account-card">${person.name?`<b><bdi>${esc(person.name)}</bdi></b>`:''}
   ${person.email?`<bdi dir="ltr">${esc(person.email)}</bdi>`:''}<small>Tài khoản SCM #${esc(person.id)}</small></div>`;
  const staffRole=role=>role==='shipping'||role==='grading';
  let jumpToAccess=location.hash==='#phan-quyen';
  function accessPanel(){
   const staff=(data.staff||[]).filter(p=>staffRole(p.role)),disabled=data.lookupReady===false;
   return `<div class="stack">
    <section class="panel stack" id="phan-quyen" aria-labelledby="access-title" tabindex="-1">
     <div class="title"><span class="symbol">${icon('plus')}</span><h2 id="access-title">Cấp quyền theo email</h2></div>
     <form id="lookup" class="tight">
      <label>Email tài khoản SCM<input name="email" type="email" maxlength="254" required autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="ten@example.com" aria-describedby="lookup-status" ${disabled?'disabled':''}></label>
      <button type="submit" class="primary" ${disabled?'disabled':''}>Tra cứu tài khoản</button>
      ${disabled?`<p class="muted">${err.lookup_failed}</p>`:''}
      <p role="status" id="lookup-status" tabindex="-1"></p>
     </form>
     <div id="grant"></div>
    </section>
    <section class="panel stack" aria-labelledby="staff-heading"><h2 id="staff-heading">Quyền nhân viên</h2>
    ${!data.gradingReady?`<p class="info">${err.grading_offline}</p>`:''}
    ${staff.map(person=>`<article class="spread rule">
     <div class="detail tight"><h3>${rights[person.role].label}</h3>${accountCard(person)}</div>
     <button type="button" class="danger" data-action="revokeStaff" data-id="${esc(person.id)}" data-role="${person.role}" aria-label="Thu hồi quyền ${rights[person.role].label.toLowerCase()} của tài khoản #${esc(person.id)}" ${person.role==='grading'&&!data.gradingReady?'disabled':''}>Thu hồi quyền</button>
    </article>`).join('')||`<p>${data.gradingReady?'Chưa cấp quyền cho nhân viên.':'Chưa cấp quyền giao hàng.'}</p>`}</section>
   </div>`
  }
  function reviewControl(p){
   if(!p.active||typeof p.partnerReviews!=='boolean'||!Number.isSafeInteger(p.reviewVersion))return '';
   const label='Cho đối tác cùng duyệt trả giá';
   return `<label class="choice"><input type="checkbox" data-reviewer="${esc(p.id)}" aria-label="${label} · ${esc(p.name)}" ${p.partnerReviews?'checked':''}>
    <span>${label}<small>${p.partnerReviews?'SCM và đối tác đều có thể phản hồi. Hệ thống ghi nhận phản hồi đầu tiên.':'Chỉ SCM duyệt. Bật để đối tác được trả lời đề nghị của khách tại kho này.'}</small></span></label>`
  }
  async function changeReviewer(input){
   const p=data.role==='owner'&&data.partners.find(r=>r.active&&r.id===input.dataset.reviewer);
   const enabled=input.checked;
   input.checked=p?.partnerReviews===true;
   if(!p||typeof p.partnerReviews!=='boolean'||!Number.isSafeInteger(p.reviewVersion)||enabled===p.partnerReviews)throw Error('changed');
   const action=enabled?'Cho phép cùng duyệt':'Chỉ SCM duyệt';
   const what=enabled?'SCM và đối tác đều có thể chấp nhận, từ chối hoặc đề xuất giá khác cho sản phẩm của kho này. Mỗi lượt chỉ ghi nhận phản hồi đầu tiên.':'Đối tác sẽ không còn xem hoặc duyệt được các đề nghị của kho này. SCM tiếp tục xử lý các đề nghị đang chờ.';
   if(!await ask(action+'?',`<b>${esc(p.name)} · #${esc(p.id)}</b><p>${what}</p><p>Thay đổi quyền duyệt không ảnh hưởng đến việc nhận trả giá hay các giá đã chốt.</p>`,action,!enabled))return;
   const op='setOfferReviewer',version=p.reviewVersion;
   try{
    const updated=await api(op,{confirm:op,id:p.id,enabled,version},true);
    if(updated.id!==p.id||updated.partnerReviews!==enabled||!Number.isSafeInteger(updated.reviewVersion)||updated.reviewVersion<=version)throw Error('changed');
    p.partnerReviews=enabled;p.reviewVersion=updated.reviewVersion;
    input.closest('label').outerHTML=reviewControl(p);
    tell(enabled?'SCM và đối tác cùng duyệt trả giá cho kho này.':'Chỉ SCM duyệt trả giá cho kho này.','good',3500)
   }catch(e){
    if(!['session','forbidden'].includes(e.message)){
     input.disabled=true;
     await reload()
    }
    throw e
   }
  }
  function owner(){
   const list=data.partners||[],names=new Map(list.map(i=>[String(i.id),i.name]));
   const c=data.capacity;
   paint(`<a class="back" href="/dau-gia?quan-tri=1">${icon('back')}Quản lý đấu giá</a>
    ${header('Đối tác và nhân viên','Quản lý kho đối tác và phân quyền cho nhân viên SCM.',btn('intake','Nhập kho & giao hàng','primary','all','box')+btn('stack','Keep Stack SCM','','scm','box')+btn('refresh','Cập nhật','','','refresh'))}
    ${c?`<section class="panel tight overview"><h2>Tổng quan vận hành</h2><div class="row">
    <b>${list.filter(i=>i.active).length} kho đối tác</b><span>${c.live} phiên đang mở</span><span>${c.upcoming} phiên sắp mở</span><span>${c.visible} phiên hiển thị</span></div>
    <p>Trong 24 giờ qua có ${c.bidders} tài khoản gửi ${c.offers} mức giá hợp lệ.${c.totalMiB?' Ổ lưu trữ còn '+c.freeMiB+' / '+c.totalMiB+' MiB. Dữ liệu SQLite chiếm '+c.dbKiB+' KiB.':''}</p></section>`:''}
    <div class="columns access-columns">${accessPanel()}<div class="stack">
    <section class="panel stack"><h2>Kho đối tác</h2>${list.length?list.map(i=>`<article class="spread rule"><div class="detail tight"><h3>${esc(i.name)}</h3><div class="row"><small>Tài khoản #${esc(i.id)}</small>${pill(kindLabel[roleOf(i)],roleOf(i)==='single'?'blue':'')}${pill(i.active?'Đang hoạt động':'Đã thu hồi',i.active?'green':'')}</div>
     ${i.email?`<small><bdi dir="ltr">${esc(i.email)}</bdi></small>`:''}
     <small>${rating(i.rating)} · Hoa hồng SCM · ${percent(i.finance?.rate)} · Cần trả ${money(i.finance?.totals.due)}</small>
     ${reviewControl(i)}
     <div class="row">${btn('finance','Doanh thu & hoa hồng','',i.id)}${i.active?btn('delegate','Đăng sản phẩm hộ','',i.id):''}${i.active&&i.kind==='single'?btn('inspectDrafts','Xem thẻ ẩn','',i.id)+btn('gradeStock','Ghép ảnh Grading','',i.id):''}</div></div>${i.active?btn('revoke','Thu hồi quyền','danger',i.id):''}</article>`).join(''):empty('shop','Chưa có đối tác','Tra cứu email tài khoản SCM để cấp quyền quản lý kho.')}</section>
    <section class="panel stack"><h2>Đơn của đối tác</h2><p>Mở Nhập kho & giao hàng để kiểm nhận và theo dõi các đơn cần xử lý.</p>
    ${(data.assignments||[]).map(a=>`<div class="rule spread"><div class="tight detail"><b>${esc(a.number||a.id)} · ${esc(names.get(String(a.cid))||'Kho đối tác')}</b><small>Tài khoản #${esc(a.cid)} · ${vn(a.at)}${a.route==='direct'?' · Giao thẳng cho khách':a.route==='review'?' · Cần kiểm tra':a.mixed?' · Đơn nhiều kho':' · Chuyển về kho SCM'}</small>${trackingLine(a)}</div>${dispatchState(a,a.state)}</div>`).join('')||'<small>Chưa có đơn được phân công.</small>'}</section></div>
    </div>`);
   const lookup=$('#lookup');
   lookup.onsubmit=e=>{e.preventDefault();run(()=>lookupEmail().catch(accessError))};
   lookup.elements.email.oninput=()=>{$('#grant').replaceChildren();$('#lookup-status').textContent=''};
   if(jumpToAccess){
    jumpToAccess=false;
    const section=$('#phan-quyen');
    requestAnimationFrame(()=>{section.focus({preventScroll:true});section.scrollIntoView({block:'start'})})
   }
  }
  function accessMessage(text,cls=''){
   const status=$('#lookup-status');
   if(!status)return;
   status.className=cls;status.textContent=text;
   if(cls)requestAnimationFrame(()=>status.focus())
  }
  function accessError(e){
   if(ended||e.message==='session'||e.message==='forbidden')throw e;
   accessMessage(Object.hasOwn(err,e.message)?err[e.message]:err.service,'bad')
  }
  async function saveAccess(op,args,success){
   $('#grant').replaceChildren();
   accessMessage(op==='grantEmail'?'Đang xác minh lại tài khoản và cấp quyền…':'Đang thu hồi quyền…');
   $('#lookup-status').scrollIntoView({block:'nearest'});
   try{await api(op,args,true)}
   catch(e){return accessError(e)}
   // Do not leave the previous permissions on screen if the next read fails.
   data=null;
   await reload();accessMessage(success,'good')
  }
  async function lookupEmail(){
   const form=$('#lookup'),result=$('#grant'),status=$('#lookup-status');
   if(data.lookupReady===false||!form.reportValidity())return;
   const email=form.elements.email.value.trim().toLowerCase();
   result.replaceChildren();accessMessage('Đang tra cứu…');
   let account;
   try{account=await api('lookupEmail',{email},true)}
   finally{status.textContent=''}
   if(!form.isConnected||email!==form.elements.email.value.trim().toLowerCase())return;
   if(!account.id||!account.token||!Array.isArray(account.roles)||account.email?.toLowerCase()!==email)throw Error('email_changed');
   const list=data.partners||[],former=list.find(i=>String(i.id)===String(account.id));
   const locked=account.kind||former&&roleOf(former);
   if(locked&&!Object.hasOwn(kindLabel,locked))throw Error('email_changed');
   const occupied=list.some(i=>i.active&&roleOf(i)==='supplies');
   const converting=key=>key==='single'&&locked==='supplies'&&account.canConvertUnusedSupplies===true;
   const history={product:'sản phẩm',auction:'phiên đấu giá',stock:'hàng trong kho',order:'đơn hàng',
    commission:'cấu hình hoa hồng',stack:'lịch sử Keep Stack',shipment:'vận đơn',
    offers:'cài đặt trả giá',delegate:'yêu cầu đăng sản phẩm hộ'};
   function unavailable(key){
    if(staffRole(key)){
     if(account.roles.includes(key))return 'Đã có quyền này';
     if(key==='grading'&&!data.gradingReady)return 'Tạm thời chưa thể cấp quyền';
    }else{
     if(locked&&locked!==key&&!converting(key)){
      if(Object.hasOwn(history,account.suppliesHistory))return 'Kho Supplies đã có '+history[account.suppliesHistory]+'. Hãy dùng tài khoản khác cho Thẻ lẻ.';
      return 'Tài khoản chỉ được quản lý kho '+kindLabel[locked]
     }
     if(account.roles.includes('partner')||former?.active)return 'Đã có quyền này';
     if(key==='supplies'&&occupied)return 'Kho Supplies đã có người quản lý';
    }
    return ''
   }
   const choices=Object.entries(rights).map(([key,right])=>{
    const reason=unavailable(key);
    const hint=converting(key)?'Chuyển kho Supplies đã thu hồi và chưa sử dụng sang Thẻ lẻ.':right.hint;
    return `<label class="choice"><input type="radio" name="right" value="${key}" required ${reason?'disabled':''}>
     <span>${right.label}<small>${reason||hint}</small></span></label>`
   });
   result.innerHTML=`<form class="stack rule">
    <div class="account-preview tight" tabindex="-1"><h3>Kiểm tra tài khoản</h3>${accountCard(account)}</div>
    <fieldset class="tight"><legend>Chọn quyền cần cấp</legend>${choices.join('')}</fieldset>
    <label hidden>Tên kho đối tác<input name="name" placeholder="Tên kho để nhận diện đơn hàng" value="${esc(account.partnerName||former?.name||'')}" required maxlength="60" disabled></label>
    <button type="submit" class="primary" disabled>Xem lại trước khi cấp quyền</button></form>`;
   const grant=result.querySelector('form'),name=grant.elements.name,submit=grant.querySelector('button');
   requestAnimationFrame(()=>grant.querySelector('.account-preview').focus());
   grant.onchange=()=>{
    const key=grant.elements.right.value;
    name.disabled=name.parentElement.hidden=!Object.hasOwn(kindLabel,key);
    submit.disabled=!Object.hasOwn(rights,key)||!!unavailable(key);
   };
   grant.onsubmit=e=>{
    e.preventDefault();
    run(async()=>{
     const key=grant.elements.right.value,partner=Object.hasOwn(kindLabel,key);
     if(!Object.hasOwn(rights,key)||unavailable(key)||partner&&!name.value.trim())throw Error('invalid');
     const role=partner?'partner':key;
     const args={id:account.id,email:account.email,token:account.token,role,confirm:'grant'};
     if(partner)Object.assign(args,{kind:key,name:name.value.trim()});
     if(converting(key))args.convertUnusedSupplies=true;
     const change=converting(key)?'<p>Kho Supplies chưa sử dụng sẽ chuyển sang Thẻ lẻ. Sau khi xác nhận, tài khoản này chỉ quản lý nhóm Thẻ lẻ và không thể đổi về Supplies.</p>':'';
     const details=partner?`<b>Kho · ${esc(args.name)}</b>${change}<p>${scope}</p>`:`<p>${rights[key].hint}</p>`;
     const label=rights[key].label;
     if(!await ask('Cấp quyền “'+label+'”?',accountCard(account)+details,'Xác nhận cấp quyền'))return;
     if(!grant.isConnected||form.elements.email.value.trim().toLowerCase()!==email)throw Error('email_changed');
     await saveAccess('grantEmail',args,'Đã cấp quyền “'+label+'”.')
    })
   }
  }
  async function revokeStaff(id,role){
   if(!staffRole(role))throw Error('invalid');
   const person=data.staff.find(p=>String(p.id)===id&&p.role===role);
   if(!person)throw Error('changed');
   const label=rights[role].label;
   if(!await ask('Thu hồi quyền “'+label+'”?',accountCard(person)+'<p>Các quyền khác của tài khoản này vẫn được giữ nguyên.</p>','Xác nhận thu hồi',true))return;
   await saveAccess('revokeStaff',{id,role,confirm:'revoke'},'Đã thu hồi quyền “'+label+'”.')
  }
  async function revoke(id){
   const person=data.partners.find(p=>String(p.id)===id&&p.active);
   if(!person||!await ask('Thu hồi quyền đối tác?',accountCard(person)+'<p>Tài khoản sẽ mất quyền vào kho và xử lý đơn hàng. Hãy bàn giao các đơn đang xử lý cho SCM.</p>','Xác nhận thu hồi',true))return;
   await saveAccess('revoke',{id,confirm:'revoke'},'Đã thu hồi quyền đối tác.')
  }
  // The partner contract contains a route only. Never infer a destination from item names.
  const isDirect=o=>o.route==='direct';
  const hasRoute=o=>isDirect(o)||o.route==='scm';
  const timely=o=>Number.isSafeInteger(o.paidAt)&&o.paidAt>0&&o.dueAt===o.paidAt+(isDirect(o)?86400:172800);
  const canAdvance=o=>hasRoute(o)&&timely(o)&&o.actionable===true&&o.payment==='paid'&&!o.received&&!o.verified&&['new','packed'].includes(o.state);
  function orderStep(o){
   if(!canAdvance(o))return;
   if(o.state==='new')return 'packed';
   if(o.state==='packed')return isDirect(o)?'address':'sent'
  }
  function routeNote(o){
   if(o.payment==='cancelled')return ['Đơn đã hủy','Dừng xử lý. Nếu hàng đã đi, báo SCM kèm mã đơn.','hold'];
   if(o.payment==='pending')return ['Chưa gửi hàng','Chờ hệ thống xác nhận thanh toán.','hold'];
   if(o.payment==='paid'&&hasRoute(o)){
    if(isDirect(o)){
     if(o.state==='sent')return ['Đã gửi thẳng cho khách',o.verified?'SCM đã xác nhận giao thành công. Xem đối soát trong Doanh thu.':'Chờ SCM xác minh giao hàng qua vận đơn. Không gửi lại.','direct'];
     if(canAdvance(o))return ['1 · Giao thẳng cho khách','Gửi dưới tên SCM Hobby Store. Bạn trả phí giao hàng. Không thu hộ hoặc yêu cầu khách chuyển thêm tiền.','direct']
    }else{
     if(o.received)return ['SCM đã kiểm nhận','Xem khoản đối soát trong Doanh thu.',''];
     if(o.state==='sent')return ['Chờ SCM nhập kho','Đã gửi hàng về SCM. Không gửi lại.',''];
     if(canAdvance(o))return ['2 · Giao về SCM','Có thể gộp nhiều đơn về SCM. Ghi mã đơn trên từng túi, gửi trước hạn sớm nhất và xác nhận riêng từng đơn. Bạn trả phí gửi hàng.','']
    }
   }
   return ['Chờ SCM kiểm tra','Tạm dừng gửi hàng. Liên hệ SCM kèm mã đơn.','hold']
  }
  function orderCard(o){
   const next=orderStep(o),[title,body,tone]=routeNote(o);
   const labels={packed:'Đã đóng gói',sent:'Đã gửi về SCM'};
   const action=next==='address'?btn('directAddress','Xem địa chỉ giao hàng','primary',o.id,'ship'):next?btn('advance',labels[next],'primary',o.id):'';
   const hint={packed:'Soạn đủ hàng và ghi mã đơn lên kiện trước khi xác nhận.',address:'Tạo vận đơn và ghi mã sau khi bàn giao cho hãng.',sent:'Chỉ xác nhận khi đã bàn giao kiện gửi về SCM.'};
   return `<article class="stack panel">
    <div class="spread"><div class="tight detail"><h2>Đơn ${esc(o.number)}</h2><small>${o.payment==='paid'&&o.paidAt?'Thanh toán lúc '+vn(o.paidAt):'Tạo lúc '+vn(o.created)}</small></div><div class="row">${state(o.payment)}${tone==='hold'?'':dispatchState(o,o.state)}</div></div>
    <div class="route-note ${tone}">${icon(tone==='direct'?'ship':'box')}<div><b>${title}</b><p>${body}</p>${trackingLine(o)}</div></div>
    ${action?deadline(o):''}
    <table><thead><tr><th>Mặt hàng</th><th>SL</th><th>Đơn giá</th></tr></thead><tbody>${o.lines.map(l=>`<tr><td><b>${esc(l.name)}</b>${l.variant?`<br><small>${esc(l.variant)}</small>`:''}</td><td>${esc(l.quantity)}</td><td>${vnd(l.price)}</td></tr>`).join('')}</tbody></table>
    ${action?`<div class="spread"><p class="detail muted">${hint[next]}</p>${action}</div>`:''}</article>`
  }
  let addressEpoch=0;
  function closeDirect(){
   addressEpoch++;
   if(tab!=='direct')return;
   dialog.close('no');tab='orders';dashboard();
   orderList({orders:rows,page,more:moreOrders})
  }
  async function directAddress(id){
   const o=rows.find(x=>String(x.id)===id),epoch=addressEpoch;
   if(data?.role!=='partner'||tab!=='orders'||!o||orderStep(o)!=='address'||document.hidden)throw Error('changed');
   let details;
   try{details=await api('directAddress',{id,confirm:'directAddress'},true)}
   catch(e){throw ['ship_address','ship_phone'].includes(e.message)?Error('direct_missing'):e}
   if(ended||document.hidden||epoch!==addressEpoch||!host.isConnected||!details.name||!details.phone||!details.address||!details.binding)throw Error('changed');
   tab='direct';
   paint(`<div class="center stack">${btn('directClose','Về đơn hàng','back','','back')}
    <section class="panel stack"><h2>Giao thẳng cho khách · ${esc(o.number)}</h2>
    ${deadline(o)}
    <p class="info">Người gửi là SCM Hobby Store. Bạn trả toàn bộ phí giao hàng, SCM không hoàn phí. Khách đã thanh toán, không thu hộ. Chỉ dùng thông tin này để tạo vận đơn.</p>
    <div class="address"><b>${esc(details.name)} · ${esc(details.phone)}</b><p class="ship-address">${esc(details.address)}</p></div>
    <div class="tight rule">${linesHtml(o.lines)}</div>
    <form class="stack rule" id="send-direct" autocomplete="off">
     <label>Đơn vị vận chuyển<input required name="carrier" minlength="2" maxlength="60" autocomplete="off"></label>
     <label>Mã vận đơn<input required name="tracking" minlength="3" maxlength="64" autocomplete="off"></label>
     <p class="muted">Tạo vận đơn với hãng vận chuyển. Chỉ xác nhận sau khi bàn giao đủ hàng cho hãng.</p>
     <button type="submit" class="primary">Xác nhận đã gửi khách</button>
    </form></section></div>`);
   directForm(id,o.number,details.binding)
  }
  function directForm(id,number,binding){
   const form=$('#send-direct');
   form.onsubmit=e=>{
    e.preventDefault();
    const carrier=form.elements.carrier.value.trim(),tracking=form.elements.tracking.value.trim();
    if(carrier.length<2||/[<>]/.test(carrier)||!/^[A-Za-z0-9][A-Za-z0-9._/-]{2,63}$/.test(tracking))return tell(err.ship_tracking);
    run(async()=>{
     if(!await ask('Đã bàn giao cho hãng vận chuyển?',`<b>Đơn ${esc(number)}</b><p>${esc(carrier)} · ${esc(tracking)}</p><p>Kiểm tra mã vận đơn trước khi gửi SCM xác minh.</p>`,'Đã bàn giao'))return;
     if(form!==$('#send-direct')||document.hidden)throw Error('changed');
     closeDirect();
     try{
      const result=await api('sendDirect',{id,binding,carrier,tracking,confirm:'sendDirect'},true);
      if(!result.saved)throw Error('changed')
     }catch(e){
      if(!['forbidden','session'].includes(e.message))await orders(page);
      throw e
     }
     await orders(page);tell('Đã ghi nhận vận đơn giao thẳng.','good')
    })
   }
  }
  function orderList(s){
   rows=s.orders||[];page=s.page||1;moreOrders=!!s.more;
   $('#pane').innerHTML=`<div class="stack"><div class="spread"><div class="detail"><h2>Đơn của kho</h2><p class="muted">Cập nhật ${vn(clock())} · Xếp theo hạn bàn giao cho hãng vận chuyển.</p></div>${btn('refresh','Cập nhật','','','refresh')}</div>
    ${[...rows].sort((a,b)=>(canAdvance(a)?a.dueAt:Infinity)-(canAdvance(b)?b.dueAt:Infinity)).map(orderCard).join('')||`<div class="panel">${empty('box','Chưa có đơn trên trang này',s.more?'Bạn có thể kiểm tra đơn ở các trang trước.':'Đơn chứa sản phẩm của kho sẽ xuất hiện tại đây.')}</div>`}
    <div class="pager">${page>1?btn('page','Đơn mới hơn','',page-1):''}<small>Trang ${page}</small>${s.more?btn('page','Xem đơn cũ hơn','',page+1):''}</div></div>`
  }
  async function orders(n,background=false){
   if(background&&(document.hidden||polling||busy||ended||tab==='direct'||data?.role!=='partner'))return;
   const req=serial;
   if(background)polling=true;
   try{
    const result=await api('orders',{page:n});
    if(ended||req!==serial)return;
    syncClock(result.now);tickDeadlines();
    if(n===1){
     const fresh=result.orders.filter(o=>o.state==='new'&&canAdvance(o));
     const added=known?fresh.filter(i=>!known.has(i.id)):[];
     known=new Set(fresh.map(i=>i.id));
     const badge=$('#new');
     waiting=result.newCount||fresh.length;
     if(badge){badge.textContent=waiting;badge.hidden=!waiting}
     if(added.length){
      const direct=added.filter(isDirect).length,central=added.filter(o=>o.route==='scm').length;
      const notice=[direct&&direct+' đơn giao thẳng cho khách',central&&central+' đơn giao về SCM'].filter(Boolean).join(' · ');
      if(notice)tell('Đơn hàng mới · '+notice,'good')
     }
    }
    if(tab==='orders'&&(!background||page===n)){
     if(background&&$('#pane .pager')&&JSON.stringify(rows)===JSON.stringify(result.orders)&&!!$('[data-action=page][data-id="2"]')===!!result.more){
      const updated=$('#pane .detail .muted');
      if(updated)updated.textContent='Cập nhật '+vn(clock())+' · Xếp theo hạn bàn giao cho hãng vận chuyển.'
     }else orderList(result)
    }
   }catch(e){
    if(!ended&&req===serial&&tab==='orders'){
     rows=[];$('#pane').innerHTML=`<div class="panel tight"><p>Chưa thể cập nhật danh sách đơn.</p>${btn('page','Thử lại','',n)}</div>`
    }
    if(!background||['session','forbidden'].includes(e.message))throw e;
   }finally{if(background)polling=false}
  }
  async function advance(id){
   const o=rows.find(x=>String(x.id)===id);
   const next=o&&orderStep(o);
   if(!next||next==='address')return;
   const verb={packed:'đóng gói xong',sent:'gửi về SCM'}[next];
   if(!next||!await ask('Cập nhật đơn '+o.number+'?',`<p>Bạn xác nhận đã ${verb} phần hàng của kho mình. Thao tác này chỉ ghi nhận trong SCM, không tạo vận đơn hoặc thay đổi thanh toán trên Sapo.</p>`,'Xác nhận'))return;
   await api('orderState',{id:o.id,state:next},true);
   await orders(page);tell('Đã cập nhật đơn hàng.','good')
  }
  function offerControl(item){
   if(item){
    if(item.stage!=='published'||typeof item.allowOffers!=='boolean'||!Number.isSafeInteger(item.offerVersion))return '';
    return `<label class="choice"><input type="checkbox" data-offer="product" data-id="${esc(item.id)}" aria-label="Cho phép trả giá · ${esc(item.name)}" ${item.allowOffers?'checked':''}><span>Cho phép trả giá</span></label>`
   }
   if(typeof data.warehouseOffers!=='boolean'||!Number.isSafeInteger(data.warehouseOfferVersion))return '';
   const paused=data.shopOffers===false;
   const hint=!data.warehouseOffers?'Kho đang ngừng nhận trả giá mới. Bật lại để áp dụng lựa chọn của từng sản phẩm.':
    paused?'SCM đang tạm dừng nhận trả giá toàn shop. Lựa chọn của bạn sẽ áp dụng khi SCM bật lại.':
    'Chỉ áp dụng cho sản phẩm đã bật “Cho phép trả giá”. Bỏ chọn để ngừng nhận đề nghị mới cho cả kho.';
   const shared=data.partnerReviews===true;
   const who=shared?'Bạn và SCM đều có thể duyệt. Mỗi lượt chỉ ghi nhận phản hồi đầu tiên.':'Chỉ SCM duyệt. Nếu muốn cùng duyệt, hãy nhờ chủ shop SCM cấp quyền cho kho này.';
   return `<div class="tight" data-intake><label class="choice"><input type="checkbox" data-offer="warehouse" aria-label="Cho khách trả giá tại kho này" ${data.warehouseOffers?'checked':''}><span>Cho khách trả giá tại kho này<small>${hint}</small></span></label>
    <div class="spread"><small class="detail"><strong>Ai duyệt?</strong> ${who}</small>${shared?'<a class="button" href="/account#scm-offers-inbox" target="_blank" rel="noopener">Xem và duyệt trả giá</a>':''}</div></div>`
  }
  async function changeOffers(input){
   if(tab!=='products'||data.role!=='partner')throw Error('changed');
   const product=input.dataset.offer==='product';
   const item=product&&data.products.find(p=>p.id===input.dataset.id&&p.stage==='published');
   const before=product?item?.allowOffers:data.warehouseOffers,version=product?item?.offerVersion:data.warehouseOfferVersion;
   const enabled=input.checked;
   input.checked=before===true;
   if(typeof before!=='boolean'||!Number.isSafeInteger(version)||enabled===before)throw Error('changed');
   const op=product?'setProductOffers':'setWarehouseOffers';
   let updated;
   try{
    updated=await api(op,{confirm:op,enabled,version,...(product?{id:item.id}:{})},true);
   }catch(e){
    if(e.message==='changed')await reload();
    throw e
   }
   if(product){
    if(updated.id!==item.id||updated.allowOffers!==enabled||!(updated.offerVersion>version))throw Error('changed');
    item.allowOffers=enabled;item.offerVersion=updated.offerVersion;
    input.checked=enabled
   }else{
    if(updated.warehouseOffers!==enabled||!(updated.warehouseOfferVersion>version))throw Error('changed');
    data.warehouseOffers=enabled;data.warehouseOfferVersion=updated.warehouseOfferVersion;
    input.closest('[data-intake]').outerHTML=offerControl()
   }
   const message=product?(data.warehouseOffers?'Đã lưu lựa chọn trả giá.':'Đã lưu lựa chọn. Kho vẫn tạm dừng nhận trả giá.'):
    (enabled?'Đã bật lại theo lựa chọn của từng sản phẩm.':'Đã tạm dừng nhận trả giá cho kho.');
   tell(data.shopOffers===false?'Đã lưu. SCM vẫn tạm dừng nhận trả giá toàn shop.':message,'good',3500)
  }
  main.addEventListener('change',e=>{
   if(e.target.matches('input[data-reviewer]'))run(()=>changeReviewer(e.target));
   else if(e.target.matches('input[data-offer]'))run(()=>changeOffers(e.target))
  });
  function draftCard(d){
   const src=Object.hasOwn(d,'thumb')?privateThumb(d.thumb):d.photo&&slabURL(d.photo);
   const image=src?'<img alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" src="'+esc(src)+'">':'';
   return image+'<span class="tight detail"><b>'+esc(d.name)+'</b><small>'+esc(d.stockCode)+(d.locked?' · Đang xử lý, có thể thử đăng lại':'')+'</small></span>'
  }
  async function inspectDrafts(id,result=''){
   if(data.role!=='owner'||!data.partners.some(p=>p.id===id&&p.active&&p.kind==='single'))throw Error('changed');
   const p=await api('catalogFor',{id},true);
   if(p.id!==id||p.kind!=='single'||!Array.isArray(p.drafts))throw Error('changed');
   const priced=p.drafts.filter(d=>Number.isSafeInteger(d.price)&&d.price>0).slice(0,100);
   const live=p.publishedDrafts||[];
   const stage=d=>!d.locked?'':d.awaitingImage?'Sapo chưa xác nhận đủ ảnh':d.hasProduct?'Đã có sản phẩm trên Sapo, chờ xác nhận':states[d.stage]||'Đang kiểm tra';
   const explain='Giá do đối tác nhập. SCM có thể tiếp tục đăng các thẻ đã có giá. Hệ thống kiểm tra từng thẻ để tránh đăng trùng.';
   paint(btn('refresh','Quay lại danh sách đối tác','back','','back')+
    header('Thẻ chờ đăng ('+p.drafts.length+')',p.name+' · #'+p.id)+result+
    '<section class="panel stack"><p class="info">'+explain+'</p><p id="publish-progress" role="status"></p>'+
    (priced.length?'<div class="row"><button id="post-one" type="button">Đăng thẻ đầu tiên</button><button id="post-priced" class="primary" type="button">Đăng '+priced.length+' thẻ đã có giá</button></div>':'')+
    (p.drafts.map(d=>'<article class="draft-card row rule">'+draftCard(d)+'<div class="tight"><strong>'+(d.price?vnd(d.price):'Chưa đặt giá')+'</strong><small>'+esc(stage(d))+'</small></div></article>').join('')||'<p>Kho này không có thẻ chờ đăng.</p>')+'</section>'+
    (live.length?'<section class="panel stack"><h2>Thẻ đã đăng bán ('+live.length+')</h2>'+live.map(v=>'<article class="rule">'+productSummary({...v,stage:'published'})+'</article>').join('')+'</section>':''));
   if(!priced.length)return;
   const publish=async pick=>{
    const detail=pick.map(d=>'<li>'+esc(d.name)+'<br>'+esc(d.stockCode)+' · <b>'+vnd(d.price)+'</b> · '+(d.allowOffers&&p.warehouseOffers!==false?'Cho phép trả giá':'Chỉ mua ngay')+'</li>').join('');
    if(!await ask('Đăng bán '+pick.length+' thẻ?', '<p>'+esc(p.name)+' · #'+esc(id)+'</p><p>Giữ giá và lựa chọn trả giá đã lưu. Khách có thể mua ngay khi đăng thành công. Giữ trang mở đến khi hoàn tất.</p><ol class="draft-review">'+detail+'</ol>','Xác nhận đăng bán'))return;
    const errors=[];
    let count=0;
    for(const [n,d] of pick.entries()){
     $('#publish-progress').textContent='Đang đăng '+(n+1)+'/'+pick.length+' · '+d.stockCode;
     try{
      const response=await api('showDraftFor',{partnerId:id,id:d.id,price:d.price,allowOffers:d.allowOffers,version:d.version,confirm:'showDraftFor'},true);
      if(!response.saved||!response.published)throw Error('service');
      count++
     }catch(e){
      if(ended||['session','forbidden'].includes(e.message))throw e;
      errors.push('<li>'+esc(d.stockCode)+' · '+esc(Object.hasOwn(err,e.message)?err[e.message]:err.service)+'</li>');
      if(!['catalog_image','image_pending','stock','changed'].includes(e.message)||errors.length>=3)break
     }
    }
    await inspectDrafts(id,'<div class="panel stack" role="status"><strong>Đã xác nhận '+count+'/'+pick.length+' thẻ</strong>'+(errors.length?'<ul>'+errors.join('')+'</ul>':'')+'</div>')
   };
   $('#post-one').onclick=()=>run(()=>publish(priced.slice(0,1)));
   $('#post-priced').onclick=()=>run(()=>publish(priced))
  }
  const visibilityControl=i=>i.stage==='published'&&typeof i.visible==='boolean'?
   btn('visibility',i.visible?'Ẩn sản phẩm':'Hiện sản phẩm','',i.id):'';
  function productStatus(i){
   return i.visibilityPending?pill('Cần xác minh · thử lại','amber'):
    i.visible===false&&i.stage==='published'?pill('Đang ẩn','amber'):state(i.stage);
  }
  async function visibility(id){
   if(data.role!=='partner'||tab!=='products')throw Error('changed');
   const p=data.products.find(i=>i.id===id);
   if(!p||!visibilityControl(p))throw Error('changed');
   const visible=!p.visible,label=visible?'Hiện sản phẩm':'Ẩn sản phẩm';
   const retry=p.visibilityPending?'<p class="info">Sapo chưa xác nhận lần trước. Thử lại cùng thao tác để xác minh trạng thái.</p>':'';
   if(!await ask(label+'?',retry+'<p><b>'+esc(p.name)+'</b> · '+vnd(p.price)+'</p><p>'+(visible?'Khách có thể xem và mua nếu sản phẩm còn hàng.':'Sản phẩm sẽ ẩn khỏi cửa hàng. Đơn đã đặt vẫn được giữ nguyên.')+'</p>',label))return;
   try{
    const result=await api('setVisibility',{id,visible,confirm:'setVisibility'},true);
    if(!result.saved||result.visible!==visible)throw Error('changed')
   }catch(e){
    if(!ended&&!['session','forbidden','active_offer'].includes(e.message))await reload();
    throw e
   }
   await reload();
   if(data.role!=='partner'||!data.products.some(i=>i.id===id&&!i.visibilityPending&&i.visible===visible))throw Error('changed');
   tell(visible?'Đã hiện sản phẩm.':'Đã ẩn sản phẩm.','good')
  }
  function parsePrice(s){
   const text=s.trim().replace(/\s*(₫|đ|VND)$/i,'').trim();
   if(!/^(?:\d+|[1-9]\d{0,2}([., ])\d{3}(?:\1\d{3})*)$/.test(text))return null;
   const price=Number(text.replace(/[., ]/g,''));
   return Number.isSafeInteger(price)&&price>=1&&price<=1e9?price:null
  }
  function certCode(text){
   const m=/^#?[ \t]*(SCGR|SGCR)?[ \t]*([0-9]{1,10})$/.exec(String(text||'').trim().toUpperCase());
   return m&&Number(m[2])?(m[1]||'SCGR')+m[2]:''
  }
  function slabURL(raw){
   try{
    const u=new URL(raw,endpoint);
    if(u.origin===new URL(endpoint).origin&&u.pathname.startsWith('/scm/auction/media/')&&!u.username&&!u.password)return u.href
   }catch{}
   return ''
  }
  function zoomSlab(image){
   dialog.classList.add('grade-zoom');
   dialog.innerHTML='<div class="stack"><div class="spread"><h2 id="prompt">'+esc(image.alt)+'</h2>'+
    '<div class="row"><button data-size="fit">Vừa khung</button><button data-size="1">100%</button><button data-size="2">200%</button><button autofocus id="end-zoom">Đóng</button></div></div>'+
    '<div class="grade-view" tabindex="0"><img referrerpolicy="no-referrer" src="'+esc(image.src)+'" alt="'+esc(image.alt)+'"></div></div>';
   const viewer=$('.grade-view'),photo=viewer.querySelector('img');
   for(const b of dialog.querySelectorAll('[data-size]'))b.onclick=()=>{
    photo.style.width=b.dataset.size==='fit'?'100%':Math.max(1,image.naturalWidth)*Number(b.dataset.size)+'px';
    viewer.scrollTo(0,0)
   };
   $('#end-zoom').onclick=()=>dialog.close('no');
   dialog.onclose=()=>{dialog.classList.remove('grade-zoom');dialog.replaceChildren()};
   dialog.showModal()
  }
  async function gradeStock(id){
   const partner=data.role==='owner'&&data.partners.find(p=>p.id===id&&p.active&&p.kind==='single');
   if(!partner)throw Error('forbidden');
   const p=await api('previewGradeStock',{id},true);
   if(p.id!==id||!Array.isArray(p.rows)||!p.token)throw Error('changed');
   const labels={ready:'Đã khớp mã',manual:'Nhập mã trên tem',existing:'Đã có ảnh',pending:'Đang chờ duyệt',conflict:'Dữ liệu không khớp hoặc bị trùng',missing:'Thiếu ảnh hợp lệ'};
   const backToOwner=btn('refresh','Quay lại danh sách đối tác','back','','back');
   const reloadStock=btn('gradeStock','Cập nhật','',id,'refresh');
   const records=p.rows.map(row=>{
    const photos=Array.isArray(row.photos)?row.photos.map(slabURL):[];
    const valid=photos.length===2&&photos.every(Boolean)&&photos[0]!==photos[1];
    const state=valid?row.state:'missing',ready=state==='ready'&&!!row.code&&certCode(row.code)===row.code;
    return {row,photos:valid?photos:[],state,ready,manual:state==='manual'&&!row.code}
   });
   const manual=records.filter(r=>r.manual);
   const bulk=manual.length?'<details><summary>Nhập hàng loạt · '+manual.length+' thẻ cần mã</summary><div class="tight">'+
    '<label>Mỗi dòng một mã, theo thứ tự các thẻ cần nhập<textarea id="grade-list" rows="4" placeholder="SCGR1234&#10;-&#10;SCGR5678"></textarea></label>'+
    '<small>Gõ dấu – hoặc - để bỏ qua một thẻ. Danh sách này thay thế các mã nhập tay.</small>'+
    '<button id="grade-apply">Điền mã để kiểm tra</button></div></details>':'';
   const pair=(r,i)=>{
    const {row,photos,state,ready,manual}=r,sku=esc(row.stockCode),card=row.card;
    const photo=(side,label,cls='')=>'<button class="grade-photo '+cls+'" aria-label="Phóng to '+label+' · '+sku+'"><img alt="'+label+' · '+sku+'" referrerpolicy="no-referrer" src="'+esc(photos[side])+'"></button>';
    return '<article class="grade-row rule" data-grade-row="'+i+'">'+
     (photos.length?'<div class="grade-images">'+photo(0,'mặt trước')+photo(1,'mặt sau')+'</div>'+photo(0,'tem','grade-label'):'')+
     '<div class="tight"><div class="row"><b>'+(i+1)+'. '+sku+'</b>'+pill(labels[state]||'Cần kiểm tra',ready?'green':manual?'amber':'')+'</div>'+
     '<h3>'+esc(row.title)+'</h3>'+
     (card?'<small>'+esc([card.player,card.series,card.insert,'SCM '+card.grade].filter(Boolean).join(' · '))+'</small>':'')+
     (manual?'<label>Mã Grading · '+sku+'<input data-cert maxlength="40" autocomplete="off" spellcheck="false" placeholder="SCGR…"></label>':'<b>'+esc(row.code)+'</b>')+
     (ready||manual?'<label class="check"><input type="checkbox" data-pick aria-label="Ghép ảnh · '+sku+'" '+(ready?'checked':'')+'>Ghép cặp ảnh này</label><small class="bad" data-issue></small>':'')+
     '</div></article>'
   };
   paint(backToOwner+header('Ghép ảnh Grading',partner.name+' · #'+id,reloadStock)+
    '<section class="panel stack" id="grade-stock">'+(records.length?
    '<p class="info">Bấm vào tem hoặc ảnh để phóng to. Kiểm tra mã, điểm, mặt trước và mặt sau. Khi bạn xác nhận, hai ảnh sẽ hiển thị ngay trên trang tra cứu Grading. Ảnh đã có hoặc đang chờ duyệt sẽ được giữ nguyên.</p>'+
    bulk+records.map(pair).join('')+
    '<div class="spread rule"><b aria-live="polite" id="grade-count"></b><button class="primary" id="grade-review" disabled>Xem lại và ghép ảnh</button></div>':
    '<p>Kho này chưa có slab.</p>')+'</section>');
   if(!records.length)return;
   const review=$('#grade-review'),count=$('#grade-count'),reserved=new Set(records.map(r=>r.row.code).filter(Boolean));
   for(const b of main.querySelectorAll('.grade-photo'))b.onclick=()=>zoomSlab(b.querySelector('img'));
   const choices=records.filter(r=>r.ready||r.manual);
   for(const [i,r] of records.entries()){
    if(!r.ready&&!r.manual)continue;
    const el=$('[data-grade-row="'+i+'"]');
    r.pick=el.querySelector('[data-pick]');r.field=el.querySelector('[data-cert]');r.issue=el.querySelector('[data-issue]');
    r.images=[...el.querySelectorAll('.grade-images img')];
    r.pick.onchange=update;
    if(r.field)r.field.oninput=()=>{r.pick.checked=!!r.field.value.trim();update()}
   }
   let stale=false;
   function update(){
    const selected=choices.filter(r=>r.pick.checked),seen=new Set();
    let invalid=false;
    for(const r of choices){
     const code=r.ready?r.row.code:certCode(r.field.value);
     const msg=!r.pick.checked?'':!code?'Nhập đúng mã trên tem.':
      seen.has(code)||r.manual&&reserved.has(code)?'Mã này đã dùng cho thẻ khác.':
      r.images.some(img=>!img.complete)?'Đang tải ảnh…':
      r.images.some(img=>!img.naturalWidth)?'Chưa tải được ảnh. Hãy cập nhật hoặc bỏ chọn thẻ.':'';
     if(r.pick.checked)seen.add(code);
     r.issue.textContent=msg;r.code=code;
     if(msg)invalid=true
    }
    count.textContent=stale?'Hãy cập nhật trước khi tiếp tục.':selected.length>100?'Chỉ ghép tối đa 100 thẻ mỗi lần.':
     'Đã chọn '+selected.length+' / '+records.length+' thẻ'+(invalid?' · Kiểm tra các dòng được đánh dấu.':'');
    review.disabled=stale||!selected.length||selected.length>100||invalid;
    return selected
   }
   for(const r of choices)for(const img of r.images)img.onload=img.onerror=update;
   if(manual.length)$('#grade-apply').onclick=()=>{
    const lines=$('#grade-list').value.trim().split(/\r?\n/).map(s=>s.trim());
    if(lines.length!==manual.length||lines.some(s=>!/^[-–]$/.test(s)&&!certCode(s)))return tell('Nhập đủ '+manual.length+' dòng. Mỗi dòng cần một mã Grading hoặc dấu - để bỏ qua.');
    manual.forEach((r,i)=>{r.field.value=certCode(lines[i]);r.pick.checked=!!r.field.value});
    notice.hidden=true;update()
   };
   review.onclick=()=>run(async()=>{
    const selected=update();
    if(review.disabled)return;
    const items=selected.map(r=>({draft:r.row.draft,code:r.code}));
    const summary=selected.map(r=>'<li><b>'+esc(r.code)+'</b> · '+esc(r.row.stockCode)+'<br>'+esc(r.row.title)+'</li>').join('');
    if(!await ask('Công khai ảnh của '+items.length+' thẻ?','<p>Kiểm tra lại từng mã trên tem. Cả hai mặt sẽ xuất hiện ngay khi khách tra cứu Grading. Thao tác này không đăng bán thẻ.</p><ol class="draft-review">'+summary+'</ol>','Xác nhận công khai ảnh'))return;
    try{
     const result=await api('syncGradeStock',{id,confirm:'syncGradeStock',token:p.token,items},true);
     if(!result.saved||result.count!==items.length||!Array.isArray(result.codes)||result.codes.length!==items.length||items.some(x=>!result.codes.includes(x.code)))throw Error('changed');
     paint(backToOwner+header('Đã ghép ảnh cho '+items.length+' thẻ',partner.name+' · #'+id,reloadStock)+
      '<section class="panel stack"><p>Khách đã có thể xem ảnh khi tra cứu các mã sau.</p><ol class="draft-review">'+summary+'</ol></section>')
    }catch(e){
     stale=true;update();
     if(e.message==='disk')return tell('Kho ảnh Grading không đủ dung lượng. Hãy kiểm tra bộ nhớ trước khi thử lại.');
     if(e.message==='changed')return tell('Dữ liệu đã thay đổi hoặc mã chưa khớp thẻ. Hãy cập nhật và kiểm tra lại trước khi ghép.');
     throw e
    }
   });
   update()
  }
  function draftPanel(drafts){
   if(!drafts?.length)return '';
   return '<section class="panel stack" id="drafts"><div class="spread"><h2>Thẻ chờ đăng ('+drafts.length+')</h2>'+pill('Đang ẩn','amber')+'</div>'+
    '<p>Đặt giá từng thẻ hoặc chọn nhiều thẻ để nhập cùng lúc. Lưu giá xong, chọn “Hiện đã chọn” để khách có thể mua.</p>'+
    '<div class="draft-tools tight"><div class="spread"><label class="check"><input type="checkbox" id="select-drafts"> Chọn '+(drafts.length>100?'100 thẻ đầu':'tất cả')+'</label><b id="draft-count" aria-live="polite"></b></div>'+
    '<label>Giá chung hoặc danh sách giá (₫)<textarea id="price-list" rows="2" placeholder="Nhập một giá chung hoặc dán mỗi dòng một giá theo thứ tự thẻ đã chọn"></textarea></label>'+
    '<div class="spread"><small>Lần lượt từ trên xuống, tối đa 100 thẻ.</small><button id="apply-prices" type="button">Áp giá cho thẻ đã chọn</button></div></div>'+
    '<div class="tight draft-scroll">'+drafts.map(d=>
     '<article class="draft-card rule"><label class="row"><input type="checkbox" data-select aria-label="Chọn '+esc(d.stockCode)+'">'+draftCard(d)+'</label>'+
     '<div class="row"><label class="detail">Giá bán (₫)<input inputmode="numeric" autocomplete="off" maxlength="20" aria-label="Giá bán · '+esc(d.stockCode)+'" value="'+esc(d.price??'')+'" placeholder="Chưa đặt giá" data-price '+(d.locked?'disabled':'')+'></label>'+
     '<label class="check"><input type="checkbox" data-allow aria-label="Cho phép trả giá · '+esc(d.stockCode)+'" '+(d.allowOffers?'checked ':'')+(d.locked?'disabled':'')+'> Cho phép trả giá</label></div></article>').join('')+'</div>'+
    '<div class="spread"><small role="status" id="draft-status"></small><div class="actions"><button type="button" id="save-prices">Lưu giá</button><button type="button" class="primary" id="show-drafts">Hiện đã chọn</button></div></div></section>'
  }
  function bindDrafts(drafts){
   const panel=$('#drafts');
   if(!panel)return;
   const controls=Array.from(panel.querySelectorAll('article'),(el,k)=>({d:drafts[k],check:el.querySelector('[data-select]'),price:el.querySelector('[data-price]'),allow:el.querySelector('[data-allow]')}));
   const select=$('#select-drafts'),apply=$('#apply-prices'),save=$('#save-prices'),show=$('#show-drafts'),status=$('#draft-status');
   const selected=()=>controls.filter(c=>c.check.checked);
   const dirtyRow=c=>!c.d.locked&&((c.price.value.trim()!==''&&!parsePrice(c.price.value))||parsePrice(c.price.value)!==c.d.price||c.allow.checked!==c.d.allowOffers);
   function update(){
    const pick=selected(),count=pick.length,locked=pick.some(c=>c.d.locked);
    dirty=controls.some(dirtyRow);
    const left=controls.some(c=>!c.check.checked&&dirtyRow(c));
    select.checked=count===Math.min(controls.length,100);
    select.indeterminate=!!count&&!select.checked;
    for(const c of controls){
     c.check.disabled=count>=100&&!c.check.checked;
     c.price.disabled=c.allow.disabled=c.d.locked||c.check.disabled
    }
    $('#draft-count').textContent='Đã chọn '+count+' thẻ';
    apply.disabled=!count||locked;
    save.disabled=!count||locked||left||!dirty;
    show.disabled=!count||dirty||pick.some(c=>!c.d.price);
    status.textContent=left?'Chọn lại thẻ vừa sửa để lưu đủ thay đổi.':locked&&dirty?'Bỏ chọn thẻ đang xử lý để lưu giá.':dirty?'Thay đổi chưa lưu. Thẻ vẫn ẩn.':
     locked?'Giá đang khóa. Chọn “Hiện đã chọn” để thử lại.':pick.some(c=>!c.d.price)?'Cần lưu giá trước khi đăng.':''
   }
   select.onchange=()=>{controls.forEach((c,k)=>c.check.checked=select.checked&&k<100);update()};
   for(const c of controls){
    c.check.onchange=update;
    c.price.oninput=c.allow.onchange=()=>{
     if(!c.check.disabled)c.check.checked=true;
     update()
    }
   }
   apply.onclick=()=>{
    const pick=selected(),values=$('#price-list').value.trim().split(/\r?\n/).map(parsePrice);
    if(values.length!==1&&values.length!==pick.length)return tell('Cần một giá chung hoặc đúng '+pick.length+' dòng giá.');
    if(values.includes(null))return tell('Dòng '+(values.indexOf(null)+1)+' cần số tiền từ 1 đến 1.000.000.000₫.');
    pick.forEach((c,k)=>c.price.value=values.length===1?values[0]:values[k]);
    update()
   };
   save.onclick=()=>run(async()=>{
    const pick=selected();
    const bad=pick.find(c=>!parsePrice(c.price.value));
    if(bad)return tell('Kiểm tra giá của thẻ '+bad.d.stockCode+'. Nhập từ 1 đến 1.000.000.000₫.');
    const rows=pick.map(c=>({id:c.d.id,version:c.d.version,price:parsePrice(c.price.value),allowOffers:c.allow.checked}));
    const result=await api('saveDraftPrices',{confirm:'saveDraftPrices',rows},true);
    if(!result.saved)throw Error('service');
    dirty=false;await reload();
    restoreSelection(rows);
    tell('Đã lưu giá cho '+rows.length+' thẻ. Các thẻ vẫn ẩn.','good')
   });
   show.onclick=()=>run(()=>showDrafts(selected().map(c=>c.d)));
   update()
  }
  function restoreSelection(rows){
   const wanted=new Set(rows.map(r=>r.id));
   if(data.role==='partner'&&$('#drafts')){
    const boxes=main.querySelectorAll('#drafts [data-select]');
    data.drafts.forEach((d,k)=>{if(wanted.has(d.id))boxes[k].checked=true});
    boxes[0].onchange()
   }
  }
  async function showDrafts(pick){
   if(data.role!=='partner'||tab!=='products'||!pick.length||pick.length>100||dirty||pick.some(d=>!d.price))throw Error('changed');
   const review=pick.map(d=>'<li><b>'+esc(d.name)+'</b><br>'+esc(d.stockCode)+' · '+vnd(d.price)+' · '+(d.allowOffers&&data.warehouseOffers!==false&&data.shopOffers!==false?'Cho phép trả giá':'Chỉ mua ngay')+'</li>').join('');
   if(!await ask('Hiện '+pick.length+' sản phẩm?', '<p>Khách có thể xem và mua ngay khi từng thẻ được đăng. Giữ trang mở cho đến khi hoàn tất.</p><p>Khối lượng ước tính 100 g mỗi thẻ. Nhân viên có thể chỉnh khối lượng thực tế khi gửi hàng.</p><ol class="draft-review">'+review+'</ol>','Xác nhận đăng bán'))return;
   const failed=[],confirmed=new Set();
   for(const [k,d] of pick.entries()){
    const message='Đang đăng thẻ '+(k+1)+'/'+pick.length+' · '+d.stockCode;
    $('#draft-status').textContent=message;
    tell(message,'',125000);
    try{
     const response=await api('showDraft',{confirm:'showDraft',id:d.id,version:d.version},true);
     if(!response.saved||!response.published)throw Error('service');
     confirmed.add(d.id)
    }catch(e){
     if(['session','forbidden'].includes(e.message)||ended)throw e;
     failed.push({d,message:Object.hasOwn(err,e.message)?err[e.message]:err.service});
     if(['rate','offline','service'].includes(e.message)||!Object.hasOwn(err,e.message))break
    }
   }
   await reload();
   if(data.role!=='partner'||!Array.isArray(data.drafts))throw Error('changed');
   // An interrupted reply can arrive after Sapo has created the product.
   // Accept this only when the draft is gone and the matching item is visible.
   const pending=pick.filter(d=>data.drafts.some(row=>row.id===d.id)||!confirmed.has(d.id)&&
    !data.products.some(p=>p.stage==='published'&&p.visible&&!p.visibilityPending&&p.stockCode===d.stockCode&&p.price===d.price));
   if(!pending.length)return tell('Đã đăng bán '+pick.length+' thẻ.','good');
   restoreSelection(pending);
   const summary='Đã xác nhận '+(pick.length-pending.length)+'/'+pick.length+' thẻ. Kiểm tra các thẻ còn lại trước khi thử lại.';
   const reasons=pending.map(d=>'<li>'+esc(d.stockCode)+' · '+esc(failed.find(f=>f.d.id===d.id)?.message||(confirmed.has(d.id)?err.changed:'Chưa đăng.'))+'</li>').join('');
   $('#pane').insertAdjacentHTML('afterbegin','<section class="panel tight" role="status"><b>'+summary+'</b><ul class="draft-review">'+reasons+'</ul></section>');
   tell(summary)
  }
  function catalogue(){
   const lot=tab==='lots',list=(lot?data.lots:data.products)||[],single=data.kind==='single';
   const label=lot?'Tạo phiên đấu giá':'Đăng sản phẩm';
   const add=lot||available().length?btn('add',label,'primary','','plus'):'<p class="info">Chưa có danh mục phù hợp để đăng bán. Vui lòng liên hệ SCM.</p>';
   const drafts=!lot&&single&&data.role==='partner'?data.drafts:null;
   $('#pane').innerHTML=draftPanel(drafts)+`<section class="panel stack"><div class="spread"><h2>${lot?'Phiên đấu giá':drafts?.length?'Sản phẩm đã đăng':'Sản phẩm'} (${list.length})</h2>${list.length||drafts?.length?add:''}</div>
    ${lot?'':offerControl()}
    ${list.map(i=>lot?`<article class="spread rule"><div class="tight detail"><h3>${esc(i.title)}</h3>${i.stockCode?'<small>Mã thẻ · '+esc(i.stockCode)+'</small>':''}<p>${vnd(i.price??i.opening)} · ${esc(i.bids||0)} lượt đặt · Chốt ${vn(i.end)}</p></div>
    <div class="row">${state(i.status)+lotLink(i.shareCode)}</div></article>`:
    `<article class="spread rule product-row">${productSummary(i,productStatus(i))}<div class="row product-actions">${offerControl(i)+visibilityControl(i)}</div></article>`).join('')||(drafts?.length?'<p>Thẻ đã đăng bán sẽ xuất hiện ở đây.</p>':empty(lot?'bid':'shop',lot?'Chưa có phiên đấu giá':'Chưa có sản phẩm',lot?'Tạo phiên đấu giá cho '+(single?'thẻ lẻ':'phụ kiện')+' trong kho của bạn.':'Bắt đầu với ảnh, giá bán và số lượng ở kho của bạn.',add))}</section>`
   if(drafts?.length)bindDrafts(drafts)
  }
  function available(){
   return Object.entries(categories[roleOf(data)]).filter(([k])=>Array.isArray(data.categories)?data.categories.includes(k):roleOf(data)==='supplies')
  }
  function dashboard(){
   photos=[];dirty=false;pending=null;
   const kind=roleOf(data);
   if(!Object.hasOwn(kindLabel,kind))throw Error('forbidden');
   paint(`${back}${header(data.name||'Kho đối tác','Đối tác '+kindLabel[kind]+' · '+rating(data.rating),btn('finance','Doanh thu')+btn('refresh','Làm mới','','','refresh'))}
   <nav aria-label="Quản lý kho">${[['orders','Đơn hàng'],['products','Sản phẩm'],['lots','Đấu giá']].map(([k,v])=>`<button type="button" data-action="tab" aria-label="${v}" data-id="${k}" aria-pressed="${k===tab}">${v}${k==='orders'?'<span id="new" aria-live="polite" hidden></span>':''}</button>`).join('')}</nav>
   <div id="pane"><p>Đang tải đơn hàng…</p></div>`);
   if(tab!=='orders')catalogue();
   if(waiting){$('#new').hidden=false;$('#new').textContent=waiting}
  }
  let initialWarehouse=new URLSearchParams(location.search).get('stack')||new URLSearchParams(location.search).get('ship');
  async function reload(){
   const target=initialWarehouse;
   initialWarehouse=null;
   tool=null;
   if(isBuyer())return showTool('myStack');
   data=await api('view');
   clearInterval(refreshTimer);
   if(data.role==='owner'){
    if(target==='scm')return showTool('stack','scm');
    if(target==='intake')return intake();
    owner()
   }
   else if(data.role==='member')member();
   else if(data.role==='partner'){
    dashboard();refreshTimer=setInterval(()=>orders(1,true).catch(fail),60000);
    if(tab==='orders')await orders(page)
   }else throw Error('forbidden')
  }
  const number=(key,title,min,max,required=true)=>`<label>${title}<input name="${key}" type="number" inputmode="numeric" min="${min}" max="${max}" step="1" ${required?'required':''}></label>`;
  function variant(){
   const node=document.createElement('div');node.className='variants';
   node.innerHTML=`<label>Phân loại<input name="label" placeholder="${data.kind==='single'?'Ví dụ – Silver':'Ví dụ – Trắng trong'}" maxlength="80"></label>${number('stock','Tồn kho',0,100000)}<button type="button" data-action="remove-variant" aria-label="Bỏ phân loại">${icon('close')}</button>`;
   if(data.kind==='single')node.querySelector('[name=stock]').value='1';
   $('#variants').append(node);variantTools()
  }
  function variantTools(){
   const list=$('#variants').children;
   for(const el of list){
    el.querySelector('button').disabled=list.length===1;
    el.querySelector('[name=label]').required=list.length>1
   }
   $('#add-variant').disabled=list.length>=10
  }
  function drawPhotos(){
   $('#photos').innerHTML=photos.map((s,k)=>`<figure><img src="data:image/jpeg;base64,${esc(s)}" alt="Ảnh ${k+1}"><figcaption>${k?btn('cover','Làm bìa','back',k):'<b>Ảnh bìa</b>'}${btn('remove','Bỏ ảnh','danger',k)}</figcaption></figure>`).join('');
   $('.drop').hidden=photos.length>=4
  }
  async function upload(files){
   const warnings=[];
   for(const file of files){
    if(photos.length>=4){warnings.push(err.photo_count);break}
    try{
     const value=await compress(file);
     if(ended)return;
     if(photos.includes(value))throw Error('duplicate_photo');
     photos.push(value);dirty=true;drawPhotos()
    }catch(e){warnings.push(Object.hasOwn(err,e.message)?err[e.message]:err.photo)}
   }
   if(warnings.length)tell(warnings[0])
  }
  function compose(){
   photos=[];dirty=false;pending=null;
   const lot=tab==='lots',single=data.kind==='single';
   if(!lot&&!available().length)throw Error('review');
   paint(`${btn('back','Quay lại kho','back','','back')}
   ${header(lot?'Tạo phiên đấu giá':'Đăng sản phẩm',data.delegate?'Đăng hộ '+data.delegate.name+' · #'+data.delegate.id:single?'Chỉ đăng thẻ lẻ thuộc kho của bạn.':'Chỉ đăng phụ kiện thuộc kho của bạn.')}
   <form id="editor" class="stack"><div class="columns"><div class="stack">
   <div class="panel stack"><h2>Thông tin sản phẩm</h2>
   <label>Tên sản phẩm<input name="name" maxlength="155" required placeholder="${single?'Cầu thủ · Mùa giải · Bộ thẻ · Mã thẻ':'SCM Toploader 35PT (25 cái/gói)'}"></label>
   ${lot?'':`<label>Danh mục<select name="category" required>${single?'<option value="" disabled selected>Chọn danh mục thẻ</option>':''}${available().map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select></label>`}
   <label>Mô tả<textarea name="description" maxlength="2400" rows="5" placeholder="${single?'Tình trạng mặt thẻ, góc, cạnh và các khuyết điểm. Ghi số seri, phiên bản hoặc điểm chấm nếu có.':'Chất liệu, kích cỡ, quy cách đóng gói và tình trạng sản phẩm'}"></textarea></label>
   ${single?'<label>Mã thẻ trong kho<input name="stockCode" required maxlength="48" placeholder="Ví dụ – FCB-008"></label><p class="info">'+stockRule+'</p>':''}
   </div>
   <div class="panel stack">
   ${lot?`<h2>Thời gian và giá khởi điểm</h2>${number('opening','Giá khởi điểm (₫)',0,1e10)}
    ${number('referencePrice','Giá tham khảo (₫, tùy chọn)',1,1e10,false)}
    <div class="two"><label>Giờ mở<input type="datetime-local" name="start"></label><label>Giờ chốt<input type="datetime-local" name="stop" required></label></div>
    <small>Dùng giờ Việt Nam. Để trống giờ mở nếu muốn bắt đầu ngay khi xác nhận. SCM tự tính bước giá.</small>`:
    `<h2>Giá và tồn kho</h2><div class="two">${number('price','Giá bán (₫)',1,1e9)}${number('compare','Giá gốc nếu giảm (₫)',1,1e9,false)}</div>
    <label class="choice"><input type="checkbox" name="allowOffers" aria-label="Cho phép trả giá" checked><span>Cho phép trả giá<small>${(data.delegate||data).warehouseOffers===false?'Kho đang tạm dừng nhận trả giá. Lựa chọn này áp dụng khi kho bật lại.':'Áp dụng cho mọi phân loại còn hàng. Chỉ chủ shop SCM duyệt đề nghị.'}</small></span></label>
    ${number('grams','Khối lượng mỗi sản phẩm (g)',1,50000)}
    <div class="stack rule" id="variants"></div><button type="button" data-action="add-variant" id="add-variant">${icon('plus')}Thêm phân loại</button>
    <small>${single?'Nếu chỉ có một thẻ, giữ tồn kho là 1 và bỏ trống tên phân loại. Các phân loại dùng chung giá bán.':'Các phân loại dùng chung giá bán. Nếu chỉ có một loại, bạn có thể bỏ trống tên phân loại.'}</small>`}
   </div></div>
   <div class="stack">
   <div class="panel stack"><h2>Ảnh sản phẩm</h2><div id="photos"></div>
   <label class="drop">${icon('photo')}Chọn ảnh sản phẩm<small>Từ 1 đến 4 ảnh JPG, PNG hoặc WebP</small><input type="file" accept="image/*" multiple></label>
   <small>${single?'Nên chụp rõ hai mặt thẻ và các khuyết điểm. ':''}Ảnh đầu tiên là ảnh bìa. Bạn có thể đổi vị trí trước khi đăng.</small></div>
   <div class="panel stack">
   <p class="info">${lot?'Phiên sẽ nhận giá thật. Hãy dành riêng hàng cho phiên này và không tự đặt giá.':'SCM thu tiền và chỉ định cách gửi cho từng đơn. Xem hướng dẫn trong mục Đơn hàng trước khi gửi.'}</p>
   <button type="submit" class="primary">Xem lại trước khi đăng</button><p id="progress" role="status"></p>
   </div></div></div></form>`);
   if(!lot)variant();
   $('#editor').oninput=()=>dirty=true;
   $('[type=file]').onchange=e=>{
    const files=[...e.target.files];e.target.value='';
    if(files.length)run(()=>upload(files))
   };
   $('#editor').onsubmit=e=>{e.preventDefault();run(()=>preview(e.target,lot))}
  }
  function collect(form,lot){
   const d=new FormData(form),name=d.get('name').trim(),description=d.get('description').trim();
   if(!photos.length)throw Error('photo_count');
   if(!name)throw Error('invalid');
   const stockCode=d.get('stockCode')?.trim();
   if(data.kind==='single'&&(!/^[a-zA-Z0-9 ._-]{1,48}$/.test(stockCode||'')||!/[a-zA-Z0-9]/.test(stockCode)))throw Error('stock_code');
   const inventory=stockCode?{stockCode}:{};
   if(/https?\s*:|www\.|:\/\/|javascript:|\{[%{]/i.test(name+' '+description)){
    tell('Vui lòng bỏ liên kết trong tên và phần mô tả sản phẩm.');return
   }
   if(lot){
    const start=utc(d.get('start')),stop=utc(d.get('stop'));
    if(!stop||stop<=Date.now()/1000||start&&(start<=Date.now()/1000||stop<=start))throw Error('time');
    const referencePrice=Number(d.get('referencePrice'));
    return {...inventory,title:name,description,opening:Number(d.get('opening')),start,stop,category:roleOf(data),
      ...(referencePrice?{specs:{referencePrice}}:{}),photos:photos.slice()}
   }
   const stock=d.getAll('stock'),variants=d.getAll('label').map((s,k)=>({label:s.trim(),stock:Number(stock[k])}));
   if(!variants.some(i=>i.stock>0)){tell('Nhập số lượng tồn kho lớn hơn 0 cho ít nhất một phân loại.');return}
   if(variants.length>1&&(variants.some(i=>!i.label)||new Set(variants.map(i=>i.label.toLowerCase())).size!==variants.length)){
    tell('Nhập tên khác nhau cho từng phân loại.');return
   }
   const price=Number(d.get('price')),compare=Number(d.get('compare'));
   if(!available().some(([k])=>k===d.get('category')))throw Error('invalid');
   if(compare&&compare<=price){tell('Giá gốc phải cao hơn giá bán.');return}
   return {...inventory,name,description,price,allowOffers:d.has('allowOffers'),...(compare?{compare}:{}),grams:Number(d.get('grams')),category:d.get('category'),variants,photos:photos.slice()}
  }
  async function preview(form,lot){
   const args=collect(form,lot);
   if(!args)return;
   if(data.delegate&&!lot)args.partnerId=data.delegate.id;
   const details=lot?`<p><b>${args.start?'Mở lúc '+vn(args.start):'Mở ngay'}</b> · Chốt lúc ${vn(args.stop)} (giờ Việt Nam).</p>
    <p>Đây là phiên bán thật. Người thắng có 12 giờ để thanh toán.</p>`:
    `<p>${esc(categories[roleOf(data)][args.category])} · ${args.grams} g${args.compare?' · Giá gốc '+vnd(args.compare):''}</p>
    <p>${args.allowOffers?((data.delegate||data).warehouseOffers===false?'Cho phép trả giá khi kho bật lại':'Cho phép trả giá'):'Chỉ mua ngay'}</p>
    <div class="tight">${args.variants.map(i=>`<div class="spread"><span>${esc(i.label||'Tồn kho')}</span><b>${i.stock}</b></div>`).join('')}</div>`;
   if(!await ask(lot?'Xác nhận phiên đấu giá':'Xác nhận sản phẩm',
    `${data.delegate?'<p class="info">Đăng hộ <b>'+esc(data.delegate.name)+'</b> · #'+esc(data.delegate.id)+'</p>':''}<div class="preview"><img src="data:image/jpeg;base64,${esc(photos[0])}" alt="Ảnh bìa"><div><h3>${esc(args.title||args.name)}</h3>${args.stockCode?'<small>Mã thẻ · '+esc(args.stockCode)+'</small>':''}<p>${kindLabel[roleOf(data)]} · ${photos.length} ảnh</p>
    <b>${lot?'Khởi điểm ':'Giá bán '}${vnd(lot?args.opening:args.price)}</b>${args.specs?.referencePrice?'<small>Giá tham khảo '+vnd(args.specs.referencePrice)+'</small>':''}</div></div>${details}<p class="lines">${esc(args.description)}</p>`,
    lot?(args.start?'Lên lịch đấu giá':'Mở phiên ngay'):'Đăng lên website'))return;
   const op=lot?'createLot':'createProduct',value=JSON.stringify(args);
   if(!pending||pending.value!==value)pending={key:crypto.randomUUID(),value};
   $('#progress').textContent='Đang đăng lên SCM. Vui lòng giữ trang mở…';
   let result;
   try{
    result=await api(op,{...args,key:pending.key,confirm:op},true)
   }catch(e){
    if(!ended)$('#progress').textContent=['duplicate','invalid','time','photo','photo_count','duplicate_photo','stock_code','stock_conflict'].includes(e.message)?'':'Chưa xác nhận kết quả. Nếu kết nối gián đoạn, hãy giữ nguyên nội dung và thử lại ngay tại đây để tránh đăng trùng.';
    throw e
   }
   pending=null;dirty=false;photos=[];
   const success=lot||result.published;
   paint(`<div class="center panel stack"><h2>${success?(lot?'Đã đăng phiên đấu giá':'Đã đăng sản phẩm'):'SCM đang kiểm tra sản phẩm'}</h2>
   <p>${esc(args.name||args.title)}</p>${lot?lotLink(result.shareCode):result.published&&result.url?publicLink(result.url):''}${btn('refresh','Về danh sách','primary')}</div>`)
  }
  const personal='<a class="button" href="/dau-gia?kho=1">Keep Stack của tôi</a>';
  const money=n=>n==null?'—':vnd(n);
  const percent=n=>n==null?'Chưa đặt':(n/100).toLocaleString('vi-VN')+'%';
  const rating=r=>r?.count?'★ '+Number(r.score).toLocaleString('vi-VN')+'/5 · '+Number(r.count)+' đánh giá':'Chưa có đánh giá';
  const isBuyer=()=>new URLSearchParams(location.search).get('kho')==='1';
  let tool=null;
  const pager=s=>`<div class="pager">${s.page>1?btn('toolPage','Trang trước','',s.page-1):''}<small>Trang ${s.page}</small>${s.more?btn('toolPage','Trang sau','',s.page+1):''}</div>`;
  const toMain=()=>isBuyer()?'<a class="back" href="/account">'+icon('back')+'Tài khoản của tôi</a>':btn('tab','Quay lại quản lý','back','orders','back');
  async function showTool(op,id='',n=1,customer=''){
   const args={page:n,...(id?{id}:{}),...(customer?{customer}:{})};
   const s=await api(op,args,true);
   tab='tools';clearInterval(refreshTimer);rows=[];
   tool={op,id,n,customer,s};
   if(op==='finance')financePage(s);else stackPage(s)
  }
  function refreshTool(n=tool.n){return showTool(tool.op,tool.id,n,tool.customer)}
  const refreshControl=()=>btn('toolPage','Cập nhật','',tool.n,'refresh');
  const financeStates={pending:'Chờ khách trả tiền',cancelled:'Đơn đã hủy',review:'Cần kiểm tra',unset:'Chưa đặt tỷ lệ',waiting:'Chờ SCM nhập kho',due:'Cần trả đối tác',paid:'Đã quyết toán'};
  function financePage(s){
   const owner=data.role==='owner',t=s.totals;
   const cells=[['Tiền hàng đã thu',t.gross],['Hoa hồng SCM',t.commission],['Đối tác được nhận',t.net],['Chờ xác nhận',t.waiting],['Cần trả đối tác',t.due],['Đã trả đối tác',t.paid]];
   const setRate=`<form id="commission" class="panel stack"><h2>Hoa hồng của SCM</h2>
    <div class="spread"><label class="detail">Tỷ lệ riêng cho ${esc(s.name)} (%)<input name="rate" required inputmode="decimal" autocomplete="off" maxlength="6" placeholder="Nhập từ 0 đến 100" value="${s.rate==null?'':String(s.rate/100).replace('.',',')}"></label><button class="primary">Lưu tỷ lệ</button></div>
    ${t.unset?`<label class="choice"><input type="checkbox" name="applyUnset" ${!s.version?'required':''}><span>Áp dụng cho cả ${t.unset} đơn đã thu tiền chưa có tỷ lệ (${vnd(t.unsetGross)})</span></label>`:''}
    <small>Tính trên tiền hàng sau giảm giá, không tính phí giao hàng. Đơn đã có tỷ lệ sẽ giữ nguyên.</small></form>`;
   paint(`${toMain()}${header(s.name,'Doanh thu & đối soát · Hoa hồng SCM hiện tại · '+percent(s.rate),refreshControl())}
    <div class="stack"><section class="three totals">${cells.map(([k,v])=>`<div class="panel tight"><small>${k}</small><strong>${vnd(v)}</strong></div>`).join('')}</section>
    <p>Đã thu tiền cho ${t.count} đơn. Tổng còn phải trả gồm cả đơn chờ xử lý hàng là <b>${vnd(t.outstanding)}</b>.</p>
    ${t.unset?`<p class="info">${t.unset} đơn (${vnd(t.unsetGross)}) chưa có tỷ lệ. Tiền hàng đã tính vào doanh thu, chưa tính hoa hồng và công nợ.</p>`:''}
    ${t.review?`<p class="info">${t.review} đơn cần kiểm tra lại trên Sapo. Các đơn này tạm tách khỏi doanh thu và công nợ. Lịch sử chi tiền vẫn được giữ.</p>`:''}
    ${owner?setRate:''}
    <section class="panel stack"><h2>Đối soát từng đơn</h2><p>Chỉ quyết toán sau khi đã thu tiền và SCM xác nhận nhập kho hoặc xác minh giao thẳng thành công. Đối tác trả toàn bộ phí giao thẳng hoặc chuyển về SCM. Các khoản chuyển cho đối tác được thực hiện ngoài website.</p>
    ${s.rows.map(r=>`<article class="rule tight"><div class="spread"><h3>${esc(r.number)} · ${vn(r.created)}</h3><div class="row">${dispatchState(r,r.stage)}${pill(r.route==='direct'&&r.state==='waiting'?(r.stage==='sent'?'Chờ xác minh giao hàng':'Chờ giao thẳng'):financeStates[r.state],r.state==='paid'?'green':r.state==='due'?'blue':'amber')}</div></div>
     ${trackingLine(r)}<div class="three"><div>Tiền hàng <b>${money(r.gross)}</b></div><div>SCM (${percent(r.rate)}) <b>${money(r.commission)}</b></div><div>Đối tác <b>${money(r.net)}</b></div></div>
     <div class="spread"><small>Đã kiểm tra lúc ${vn(r.checked)}</small>${btn('reconcile','Đối chiếu Sapo','back',r.id)}</div>
     ${r.reference?`<p>Đã ghi nhận trả ${money(r.transferred)} · ${vn(r.paidAt)} · Mã ${esc(r.reference)}</p>`:''}
     ${owner&&r.state==='due'?`<form class="spread" data-payout="${esc(r.id)}"><label class="detail">Mã đối soát riêng cho đơn<input required minlength="3" maxlength="80" name="reference" autocomplete="off" placeholder="Không nhập thông tin tài khoản"></label><button>Ghi nhận đã trả</button></form>`:''}</article>`).join('')||empty('shop','Chưa có giao dịch','Đơn của kho sẽ hiển thị sau khi đồng bộ từ Sapo.')}
    ${pager(s)}</section></div>`);
   if(owner)$('#commission').onsubmit=e=>{e.preventDefault();run(()=>configure(e.target))};
   for(const f of main.querySelectorAll('[data-payout]'))f.onsubmit=e=>{e.preventDefault();run(()=>payout(f))}
  }
  async function configure(f){
   const {s,id}=tool,raw=f.elements.rate.value.trim().replace(',','.');
   if(!/^\d{1,3}(\.\d{1,2})?$/.test(raw)||Number(raw)>100)return tell('Nhập từ 0 đến 100%, tối đa hai chữ số sau dấu phẩy.');
   const rate=Math.round(Number(raw)*100),applyUnset=!!f.elements.applyUnset?.checked;
   if(!await ask('Đặt hoa hồng '+percent(rate)+'?',`<p>${esc(s.name)} · Tài khoản #${esc(id)}</p><p>Áp dụng từ bây giờ${applyUnset?' và cho các đơn đã thanh toán chưa có tỷ lệ':''}. Các đơn đã tính hoa hồng giữ nguyên tỷ lệ cũ.</p>`,'Xác nhận tỷ lệ'))return;
   await api('setCommission',{id,version:s.version,rate,applyUnset,confirm:'setCommission'},true);
   await refreshTool();tell('Đã lưu tỷ lệ hoa hồng.','good')
  }
  async function payout(f){
   const {s,id}=tool,r=s.rows.find(x=>x.id===f.dataset.payout),reference=f.elements.reference.value.trim();
   if(!r||r.state!=='due'||data.role!=='owner')throw Error('changed');
   if(!/^[a-zA-Z0-9][a-zA-Z0-9 ._/-]{2,79}$/.test(reference))return tell('Mã cần 3–80 ký tự, bắt đầu bằng chữ hoặc số. Dùng chữ không dấu, số, khoảng trắng hoặc . _ / -');
   if(!await ask('Bạn đã chuyển '+money(r.net)+'?',`<p>${esc(s.name)} · #${esc(id)} · Đơn ${esc(r.number)}</p><b>${esc(reference)}</b><p>Chỉ xác nhận sau khi đã chuyển tiền. SCM ghi sổ và không chuyển tiền qua ngân hàng.</p>`,'Xác nhận đã chuyển'))return;
   await api('recordPayout',{id,orderId:r.id,reference,rate:r.rate,commission:r.commission,amount:r.net,confirm:'recordPayout'},true);
   await refreshTool();tell('Đã ghi sổ khoản thanh toán cho đối tác.','good')
  }
  const feeText='20.000₫',shipFee=20000;
  const shipStates={booked:'Đã tạo vận đơn · Chờ bàn giao',preparing:'Đang tạo yêu cầu',ready:'Chờ thanh toán phí ship',pending:'Chờ xác nhận phí ship',paid:'Đã trả phí · Chờ SCM đóng gói',accepted:'SCM đang đóng gói',sent:'Đã gửi hàng',review:'SCM đang đối soát'};
  const shipToken=value=>typeof value==='string'&&/^[0-9a-f]{32}$/.test(value);
  const canShip=r=>r.state==='kept'&&!r.ship&&shipToken(r.id)&&typeof r.warehouseKey==='string'&&r.warehouseKey;
  const linesHtml=lines=>lines.map(l=>`<div class="spread"><b class="detail">${esc(l.name)}${l.variant?' · '+esc(l.variant):''}</b><span>× ${Number(l.quantity)}</span></div>`).join('');
  const shipRows=s=>s.rows.filter(canShip);
  function shipIntro(s){
   const ready=shipRows(s).length>0;
   return `<section class="panel spread ship-offer"><div class="title detail"><span class="symbol">${icon('ship')}</span><div class="tight"><h2>Gom hàng tại SCM</h2><p><strong>${feeText} mỗi lượt gửi</strong>, kể cả khi gom nhiều đơn. Bạn có thể yêu cầu ngay. SCM gửi khi đã gom đủ hàng.</p>${ready?'':'<small>Chưa có hàng sẵn sàng gửi trên trang này.</small>'}</div></div>
    <button type="button" data-action="composeShip" class="primary" ${ready?'':'disabled'}>Ship hàng Keep Stack</button></section>`
  }
  function showShipForm(){
   if(tool?.op!=='myStack')return;
   const items=shipRows(tool.s);
   if(!items.length)throw Error('changed');
   paint(`${btn('stackHome','Về Keep Stack','back','','back')}${header('Ship hàng Keep Stack','SCM gửi chung một kiện khi đã đủ hàng. Mỗi lượt gửi có phí cố định '+feeText+'.')}
   <form id="ship-form" class="columns"><section class="panel stack ship-selection">
    <div class="spread"><h2>Hàng cần gửi</h2><button type="button" class="back" id="all-ship">Chọn tất cả</button></div>
    <div id="ship-items" class="tight"></div>${tool.s.more||tool.n>1?'<small>Danh sách chỉ gồm đơn trên trang Keep Stack đang xem.</small>':''}
   </section><section class="panel stack">
    <h2>Thông tin nhận hàng</h2>
    <label>Họ và tên người nhận<input required autocomplete="shipping name" name="name" minlength="2" maxlength="100" placeholder="Họ và tên"></label>
    <label>Số điện thoại<input required type="tel" name="phone" autocomplete="shipping tel" maxlength="18" placeholder="09xx xxx xxx" inputmode="tel"></label>
    <label>Địa chỉ giao hàng<input required name="address" minlength="12" maxlength="350" autocomplete="shipping street-address" placeholder="Số nhà, tên đường, phường/xã, tỉnh/thành phố"></label>
    <div class="ship-summary tight"><div class="spread"><span id="ship-count" aria-live="polite"></span><strong>${feeText}</strong></div>
    <p class="muted">Bạn đã thanh toán tiền hàng. Để trả riêng phí ship qua QR Sapo, vui lòng để giỏ mua ngay trống và không dùng mã giảm giá.</p>
    <button type="submit" class="primary">Xem lại yêu cầu</button></div>
   </section></form>`);
   const form=$('#ship-form'),all=$('#all-ship'),list=$('#ship-items'),submit=form.querySelector('[type=submit]');
   const visible=()=>items;
   const selected=()=>{
    const ids=new Set([...list.querySelectorAll(':checked')].map(c=>c.value));
    return visible().filter(r=>ids.has(r.id))
   };
   function summary(){
    const chosen=selected();
    const qty=chosen.flatMap(r=>r.lines).reduce((n,l)=>n+Number(l.quantity),0);
    $('#ship-count').textContent=qty+' sản phẩm · 1 kiện';
    all.textContent=chosen.length===visible().length?'Bỏ chọn tất cả':'Chọn tất cả';
    submit.disabled=!chosen.length||chosen.length>40
   }
   function choices(){
    const rows=visible();
    list.innerHTML=rows.map(r=>`<label class="choice"><input type="checkbox" name="ids" value="${esc(r.id)}" ${rows.length===1?'checked':''}><span>${esc(r.number)}${r.lines.map(l=>`<small>${esc(l.name)}${l.variant?' · '+esc(l.variant):''} × ${Number(l.quantity)}</small>`).join('')}</span></label>`).join('');
    summary()
   }
   all.onclick=()=>{const on=selected().length!==visible().length;list.querySelectorAll('input').forEach(c=>c.checked=on);summary()};
   list.onchange=summary;choices();
   form.oninput=e=>e.target.setCustomValidity('');
   form.onsubmit=e=>{
    e.preventDefault();
    const chosen=selected(),elements=form.elements;
    if(chosen.length<1||chosen.length>40)return;
    const name=elements.name.value.trim(),phone=elements.phone.value.replace(/[\s.()-]/g,'').replace(/^\+?84/,'0'),address=elements.address.value.trim().replace(/\s+/g,' ');
    if(name.length<2||/[<>]/.test(name))elements.name.setCustomValidity('Vui lòng nhập họ và tên.');
    if(!/^0[35789]\d{8}$/.test(phone))elements.phone.setCustomValidity('Nhập số di động Việt Nam gồm 10 chữ số.');
    if(address.length<12||/[<>]/.test(address))elements.address.setCustomValidity('Nhập địa chỉ nhận hàng đầy đủ.');
    if(!form.reportValidity())return;
    run(async()=>{
     const body=`<b>SCM Hobby Store · 1 kiện</b><div class="ship-lines">${linesHtml(chosen.flatMap(r=>r.lines))}</div>
      <div class="address"><b>${esc(name)} · ${esc(phone)}</b><p>${esc(address)}</p></div>
      <p>SCM sẽ giao đến địa chỉ này khi đủ hàng. Chỉ thanh toán phí ship ${feeText} qua QR Sapo. Vui lòng kiểm tra tổng tiền trước khi chuyển khoản.</p>`;
     if(await ask('Kiểm tra yêu cầu gửi hàng',body,'Thanh toán '+feeText)){
      await shipPay(null,{ids:chosen.map(r=>r.id),name,phone,address})
     }
    })
   }
  }
  function shipActions(ship,mine){
   const {id,state:s,fee,count,carrier,tracking}=ship;
   if(mine&&s==='booked'&&tracking)return `<section class="rule tight">SPX Express · <b class="ship-tracking">${trackingHTML(tracking,'SPX Express')}</b></section>`;
   if(ship.bundled===true&&s==='sent'&&tracking){
    return `<section class="rule tight"><b>Gửi cùng đơn giao ngay · Không thu thêm phí</b>
     <p>Đơn vị vận chuyển · ${esc(carrier)}</p><p>Mã vận đơn · <b class="ship-tracking">${trackingHTML(tracking,carrier)}</b></p></section>`
   }
   if(!shipToken(id)||fee!==shipFee||!Number.isInteger(count)||count<1||count>40)return '<p>Vui lòng cập nhật danh sách.</p>';
   let action='',note='';
   if(mine&&s==='ready'){
    if(Number.isSafeInteger(ship.expires)&&ship.expires*1000>Date.now()){
     action=btn('payShip','Thanh toán phí ship','primary',id);
     note='Hoàn tất trước '+vn(ship.expires)+' (giờ Việt Nam).'
    }else note='Yêu cầu đã hết giờ. Bấm Cập nhật để kiểm tra trạng thái.';
    action+=btn('cancelShip','Hủy yêu cầu gửi','',id)
   }else if(mine&&s==='pending'){
    action=btn('payShip','Mở lại đơn phí ship','primary',id);
    note='Nếu đã chuyển tiền, vui lòng đợi xác nhận và không chuyển lại.'
   }else if(['paid','accepted'].includes(s)&&ship.ready===false){
    note='Đã nhận yêu cầu. SCM sẽ gửi chung một kiện khi đủ hàng.'
   }else if(!mine&&s==='paid'){
    action=btn('acceptShip','Nhận yêu cầu gửi','primary',id);
    note='Nhận yêu cầu để xem địa chỉ giao hàng.'
   }else if(!mine&&s==='accepted')action=btn('shipAddress','Xem địa chỉ và gửi hàng','primary',id);
   else if(s==='review')note='Vui lòng liên hệ SCM để đối soát. Không thanh toán lại.';
   return `<section class="rule tight"><b>${count} mục · Phí gửi ${feeText}/kiện</b>${note?`<p>${esc(note)}</p>`:''}
    ${s==='sent'&&tracking?`<p>Đơn vị vận chuyển · ${esc(carrier)}</p><p>Mã vận đơn · <b class="ship-tracking">${trackingHTML(tracking,carrier)}</b></p>`:''}
    ${action?`<div class="row">${action}</div>`:''}</section>`
  }
  function getShip(id){
   const ship=tool?.s.rows.find(r=>r.ship?.id===id)?.ship;
   if(!shipToken(id)||!ship||ship.fee!==shipFee)throw Error('changed');
   return ship
  }
  async function shipAction(op,id){
   const ship=getShip(id),mine=tool.op==='myStack';
   if(op==='payShip'&&mine&&['ready','pending'].includes(ship.state))return shipPay(ship);
   if(op==='shipAddress'&&!mine&&ship.state==='accepted')return shipmentAddress(id);
   const cancel=op==='cancelShip'&&mine&&ship.state==='ready';
   if(!cancel&&!(op==='acceptShip'&&!mine&&ship.state==='paid'))throw Error('changed');
   if(!await ask(cancel?'Hủy yêu cầu gửi hàng?':'Nhận yêu cầu gửi hàng?',
      cancel?'<p>Hàng sẽ được giữ lại trong Keep Stack. Nếu bạn đã chuyển tiền, hãy quay lại và liên hệ SCM.</p>':
      '<p>Khách đã trả phí vận chuyển. Chỉ dùng thông tin người nhận để gửi đúng kiện này.</p>',
      cancel?'Xác nhận hủy':'Nhận xử lý',cancel))return;
   const res=await shipUpdate(op,{id,confirm:op});
   if(!res.saved)throw Error('changed');
   await refreshTool();
   tell(cancel?'Đã hủy yêu cầu. Nếu phí ship còn trong giỏ, hãy xóa dòng phí trước khi mua hàng.':'Đã nhận yêu cầu gửi hàng.','good')
  }
  async function shipUpdate(op,args){
   try{return await api(op,args,true)}
   catch(e){
    if(['changed','pending','review','ship_busy'].includes(e.message)){
     stackPage(tool.s);
     await refreshTool()
    }
    throw e
   }
  }
  async function shipmentAddress(id){
   const details=await shipUpdate('shipAddress',{id,confirm:'shipAddress'});
   if(document.hidden||!details.name||!details.phone||!details.address||!details.lines?.length)throw Error('changed');
   paint(`<div class="center stack">${btn('stackHome','Về Keep Stack','back','','back')}
    <section class="panel stack"><h2>Giao hàng Keep Stack</h2>
    <p class="info">Khách đã trả phí ship ${feeText}. Không thu thêm khi giao.</p>
    <div class="address"><b>${esc(details.name)} · ${esc(details.phone)}</b><p class="ship-address">${esc(details.address)}</p></div>
    <div class="tight rule">${linesHtml(details.lines)}</div>
    <form class="stack rule" id="send-ship">
     <label>Đơn vị vận chuyển<input required name="carrier" minlength="2" maxlength="60" autocomplete="off"></label>
     <label>Mã vận đơn<input required name="tracking" pattern="[a-zA-Z0-9\\-]{4,50}" minlength="4" maxlength="50" autocomplete="off"></label>
     <p class="muted">Tạo vận đơn với hãng vận chuyển trước. Chỉ xác nhận sau khi bàn giao đủ hàng.</p>
     <button type="submit" class="primary">Xác nhận đã gửi hàng</button>
    </form></section></div>`);
   $('#send-ship').onsubmit=e=>{
    e.preventDefault();
    const f=e.target.elements,carrier=f.carrier.value.trim(),tracking=f.tracking.value.trim();
    if(carrier.length<2||/[<>]/.test(carrier)||!/^[A-Za-z0-9][A-Za-z0-9-]{3,49}$/.test(tracking))return tell(err.invalid);
    run(async()=>{
     if(!await ask('Đã bàn giao cho hãng vận chuyển?',`<p>${esc(carrier)} · ${esc(tracking)}</p><p>Khách sẽ thấy mã vận đơn này trong Keep Stack.</p>`,'Đã bàn giao'))return;
     if(!$('#send-ship')||document.hidden)throw Error('changed');
     const res=await shipUpdate('sendShip',{id,carrier,tracking,confirm:'sendShip'});
     if(!res.saved)throw Error('changed');
     stackPage(tool.s);await refreshTool();tell('Đã cập nhật mã vận đơn.','good')
    })
   }
  }
  const shipAttempts=new Set();
  let navigating=false;
  const shipNow=()=>{if(ended||!host.isConnected||document.hidden||navigating)throw Error('ship_retry')};
  async function shopRequest(path,body){
   shipNow();
   const response=await fetch(path,{cache:'no-store',redirect:'error',credentials:'same-origin',referrerPolicy:'no-referrer',
     signal:AbortSignal.timeout(12000),...(body?{method:'POST',body:new URLSearchParams(body)}:{})});
   shipNow();
   if(!response.ok)throw Error('ship_retry');
   return response
  }
  const priceIs=(value,amount)=>['string','number'].includes(typeof value)&&/^\d+(?:\.0+)?$/.test(String(value))&&Number(value)===amount;
  const fullPrice=x=>priceIs(x.total_discount??0,0)&&priceIs(x.total_discounts??0,0)&&
   !x.discount_codes?.length&&!x.discounts?.length&&!x.cart_level_discount_applications?.length&&!x.discount_allocations?.length;
  async function shipCart(q){
   const cart=await (await shopRequest('/cart.js')).json();
   shipNow();
   const lines=cart.items??[];
   if(!Array.isArray(lines)||cart.note||cart.currency&&cart.currency!=='VND'||!fullPrice(cart))throw Error('ship_cart');
   if(priceIs(cart.item_count,0)&&!lines.length&&priceIs(cart.total_price,0))return false;
   if(!q||!priceIs(cart.item_count,1)||lines.length!==1||!priceIs(cart.total_price,shipFee))throw Error('ship_cart');
   const line=lines[0];
   if(String(line.variant_id)!==q.variant||line.quantity!==1||(line.sku&&line.sku!==q.sku)||line.requires_shipping===true||
      !fullPrice(line)||Object.keys(line.properties||{}).length||!priceIs(line.price??line.line_price,shipFee)||
      [line.price,line.line_price,line.final_price,line.final_line_price].some(v=>v!=null&&!priceIs(v,shipFee)))throw Error('ship_cart');
   return true
  }
  async function shipPay(ship,args={}){
   if(navigating)return;
   let started=false;
   async function checkout(){
    shipNow();
    if(!ship)await shipCart();
    started=true;
    tell('Đang kiểm tra yêu cầu gửi hàng…','',120000);
    const q=ship?await api('payShip',{id:ship.id,confirm:'payShip'},true):await api('startShip',{...args,confirm:'startShip'},true);
    shipNow();
    if(!shipToken(q.id)||(ship&&q.id!==ship.id)||q.amount!==shipFee)throw Error('ship_retry');
    if(ship&&q.state==='pending'){
     const url=q.receiptPage;
     if(typeof url!=='string'||!/^https:\/\/scmhobbystore\.com\/checkout\/thankyou\/[A-Za-z0-9_-]{8,128}$/.test(url))throw Error('receipt_unavailable');
     navigating=true;location.assign(url);return
    }
    if(q.state!=='ready'||ship?.state==='pending'||typeof q.variant!=='string'||!/^[1-9]\d{0,18}$/.test(q.variant)||
       q.variant==='244307329'||!/^SCM-WIN-SHIP-[A-F0-9]{24}$/.test(q.sku)||!Number.isSafeInteger(q.expires))throw Error('ship_retry');
    const validTime=()=>{shipNow();if(q.expires*1000<=Date.now())throw Error('expired')};
    validTime();
    if(!await shipCart(q)){
     validTime();
     if(shipAttempts.has(q.variant))throw Error('ship_retry');
     shipAttempts.add(q.variant);
     await shopRequest('/cart/add.js',{variantId:q.variant,quantity:'1'})
    }
    if(!await shipCart(q))throw Error('ship_retry');
    validTime();
    navigating=true;location.assign('/checkout')
   }
   try{
    if(navigator.locks)await navigator.locks.request('scm-win-checkout',{ifAvailable:true},lock=>{
     if(!lock)throw Error('ship_busy');
     return checkout()
    });
    else await checkout()
   }catch(e){
    navigating=false;
    if(ended||e.message==='session'||e.message==='forbidden')throw e;
    if(started&&!document.hidden&&!['ship_phone','ship_address','invalid'].includes(e.message)){
     try{await refreshTool()}catch(error){if(['session','forbidden'].includes(error.message))throw error}
    }
    if(e.message==='ship_cart'){
     if(await ask('Thanh toán phí ship riêng','<p>Hãy hoàn tất đơn trong giỏ và xóa ghi chú hoặc mã giảm giá nếu có. SCM giữ nguyên giỏ hàng của bạn.</p>','Mở giỏ hàng'))location.assign('/cart');
     notice.hidden=true;
     return
    }
    throw Object.hasOwn(err,e.message)?e:Error('ship_retry')
   }
  }
  const stages={requested:'Chờ bàn giao',kept:'Đang giữ tại SCM',collected:'Đã nhận hàng',sent:'Đã gửi hàng'};
  function stackPage(s){
   const {id,customer,op}=tool,mine=op==='myStack',scm=!mine&&id==='scm';
   const name=mine?'':scm?'SCM Hobby Store':data.partners?.find(x=>x.id===id)?.name||data.name;
   const filter=`<form class="spread" id="filter"><label class="detail">Mã tài khoản khách hàng<input name="customer" inputmode="numeric" maxlength="19" pattern="[0-9]*" value="${esc(customer)}" placeholder="Tất cả khách hàng"></label><button>Lọc theo khách</button>${customer?btn('stack','Bỏ lọc','back',id):''}</form>`;
   const sync=`<details><summary>Thêm đơn Keep Stack bán sẵn của SCM</summary><form id="sync" class="spread"><label class="detail">ID đơn trong đường dẫn quản trị Sapo<input required inputmode="numeric" maxlength="19" name="orderId" pattern="[0-9]+" placeholder="ID nội bộ, khác số đơn #"></label><button>Đồng bộ đơn</button></form><small>Chỉ nhận đơn Keep Stack đã thanh toán, có tài khoản khách và có hàng của SCM.</small></details>`;
   const tracking=mine&&s.parcels?.length?`<section class="panel stack"><h2>Vận đơn SPX gần đây</h2>
     ${s.parcels.map(p=>`<div class="spread rule"><div class="detail tight"><strong>${esc(p.orders.join(' · '))}</strong>
      <small>${p.sent?'Đã bàn giao cho hãng':'Đã tạo vận đơn · Chờ bàn giao'}</small></div>
      <b class="ship-tracking">${trackingHTML(p.tracking,'SPX Express')}</b></div>`).join('')}</section>`:'';
   const seen=new Set();
   const shipment=r=>{
    if(!r.ship||seen.has(r.ship.id))return '';
    seen.add(r.ship.id);
    return shipActions(r.ship,mine)
   };
   const actions=r=>`<div class="row">${mine&&!r.ship&&r.ready!==false&&r.state==='kept'?btn('requestPickup','Yêu cầu nhận hàng','',r.id):''}
    ${!r.ship&&r.state==='requested'?mine?btn('cancelPickup','Hủy yêu cầu nhận','',r.id):r.ready===false?'':btn('releaseStack','Xác nhận đã giao','primary',r.id):''}
    </div>`;
   const progress=r=>r.ship?(['accepted','paid'].includes(r.ship.state)&&r.ship.ready===false?'Đã nhận yêu cầu · Đang gom hàng':shipStates[r.ship.state]||'Cần kiểm tra'):r.ready===false&&r.state==='kept'?'SCM đang gom hàng':stages[r.state];
   paint(`${toMain()}${header(mine?'Keep Stack của tôi':'Keep Stack · '+name,mine?'Yêu cầu ship ngay hoặc hẹn lấy tại SCM khi hàng đã sẵn sàng.':'Đối chiếu khách và từng đơn trước khi giao. Chỉ gửi hàng sau khi đã thu phí ship.',refreshControl())}
    <div class="stack">${tracking}${mine?shipIntro(s):`<section class="panel stack">${filter}${scm?sync:''}</section>`}
    ${s.rows.map(r=>`<article class="panel stack"><div class="spread"><div class="tight"><h3>${mine?'SCM Hobby Store':esc(r.warehouse)} · ${esc(r.number)}</h3><small>${mine?'':'Khách #'+esc(r.customer)+' · '}${vn(r.created)}</small></div>${pill(progress(r),r.ready===false||r.ship?.ready===false||r.state==='requested'?'amber':'green')}</div>
    ${shipToken(r.ship?.id)?`<small>Kiện #${r.ship.id.slice(0,8).toUpperCase()}</small>`:''}
    <div class="tight rule">${linesHtml(r.lines)}</div>${shipment(r)}${actions(r)}</article>`).join('')||empty('box','Chưa có đơn phù hợp',mine?'Đơn Keep Stack sẽ xuất hiện sau khi SCM xác nhận thanh toán.':'Đơn Keep Stack của kho sẽ xuất hiện sau khi xác nhận giữ hàng.')}
    ${pager(s)}</div>`);
   if(!mine)$('#filter').onsubmit=e=>{e.preventDefault();run(()=>showTool('stack',id,1,e.target.elements.customer.value.trim()))};
   if(scm)$('#sync').onsubmit=e=>{e.preventDefault();run(()=>stackAction('syncStack',e.target.elements.orderId.value.trim()))};
   for(const f of main.querySelectorAll('[data-review]'))f.onsubmit=e=>{e.preventDefault();run(()=>stackAction('rateSeller',f.dataset.review,Number(f.elements.stars.value)))}
  }
  async function stackAction(op,id,stars){
   const r=tool.s.rows.find(x=>x.id===id),labels={requestPickup:'Yêu cầu nhận hàng',cancelPickup:'Hủy yêu cầu nhận',releaseStack:'Xác nhận đã giao',rateSeller:'Gửi đánh giá '+stars+' sao',syncStack:'Đồng bộ đơn'};
   const hint={requestPickup:'Nhận trực tiếp tại SCM miễn phí. Liên hệ SCM để hẹn giờ nhận.',cancelPickup:'Hàng vẫn được giữ tại kho.',releaseStack:'Chỉ xác nhận khi khách đã nhận đủ phần hàng của kho này.',rateSeller:'Bạn chỉ được đánh giá một lần. Khách khác chỉ thấy điểm trung bình và tổng lượt.',syncStack:'SCM sẽ kiểm tra thanh toán và thông tin đơn trên Sapo.'};
   if(!r&&op!=='syncStack')throw Error('changed');
   if(!await ask(labels[op]+'?',`<b>${r?esc(r.warehouse)+' · '+esc(r.number):'ID '+esc(id)}</b><p>${hint[op]}</p>`,'Xác nhận'))return;
   await api(op,{id,confirm:op,...(stars?{stars}:{})},true);
   await refreshTool();tell('Đã cập nhật.','good')
  }
  main.addEventListener('click',e=>{
   const b=e.target.closest('[data-action]');
   if(!b)return;
   const {action,id}=b.dataset;
   run(async()=>{
    if(dirty&&$('#drafts')&&!await ask('Rời bảng giá?','<p>Thay đổi giá và tùy chọn trả giá chưa lưu sẽ bị bỏ.</p>','Bỏ thay đổi',true))return;
    switch(action){
     case 'gradeStock':return gradeStock(id);
     case 'inspectDrafts':return inspectDrafts(id);
     case 'visibility':return visibility(id);
     case 'delegate':return delegate(id);
     case 'intake':return intake(id);
     case 'intakePage':return intake(tool.view,Number(id));
     case 'checkIntake':return inspectStock(Number(id));
     case 'finance':case 'stack':return showTool(action,id);
     case 'composeShip':return showShipForm();
     case 'stackHome':stackPage(tool.s);return refreshTool();
     case 'payShip':case 'cancelShip':case 'acceptShip':case 'shipAddress':return shipAction(action,id);
     case 'toolPage':return refreshTool(Number(id));
     case 'requestPickup':case 'cancelPickup':case 'releaseStack':return stackAction(action,id);
     case 'reconcile':
      await api('reconcile',{...(tool.id?{id:tool.id}:{}),orderId:id},true);
      await refreshTool();tell('Đã đối chiếu lại đơn với Sapo.','good');return;
     case 'revokeStaff':return revokeStaff(id,b.dataset.role);
     case 'revoke':return revoke(id);
     case 'refresh':return reload();
     case 'tab':tab=id;page=1;return reload();
     case 'page':return orders(Number(id));
     case 'advance':return advance(id);
     case 'directAddress':return directAddress(id);
     case 'directClose':closeDirect();return orders(page);
     case 'add':compose();break;
     case 'back':
      if(dirty&&!await ask('Rời trang đăng sản phẩm?','<p>Ảnh và thông tin chưa đăng sẽ không được lưu.</p>','Rời trang',true))return;
      await reload();break;
     case 'add-variant':if($('#variants').children.length<10)variant();dirty=true;break;
     case 'remove-variant':b.closest('.variants').remove();variantTools();dirty=true;break;
     case 'remove':photos.splice(+id,1);drawPhotos();dirty=true;break;
     case 'cover':photos.unshift(...photos.splice(+id,1));drawPhotos();dirty=true;break;
    }
   })
  });
  window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}});
  window.addEventListener('pagehide',clear);
  window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
  document.addEventListener('visibilitychange',()=>{
   if(document.hidden)closeDirect();
   if(document.hidden&&$('#send-ship')){
    dialog.close('no');stackPage(tool.s)
   }
   if(document.hidden||ended||busy)return;
   tickDeadlines();
   if(tab==='tools')api('view',{},true).catch(fail);
   else if(data?.role==='partner')orders(tab==='orders'?page:1,true).catch(fail);
   else if(data?.role==='owner')api('view',{},true).catch(fail)
  });
  const publicKey=new URLSearchParams(location.search).get('uy-tin');
  if(publicKey!==null){
   paint(`<section class="center stack">${back}<h1>SCM Hobby Store</h1><p>SCM tiếp nhận, kiểm tra và giao hàng. Vui lòng liên hệ SCM nếu cần hỗ trợ.</p></section>`);
   return
  }
  await run(reload)
}
