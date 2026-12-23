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
const states={draft:'Bản nháp',archived:'Đã lưu trữ',upcoming:'Sắp mở',open:'Đang mở',won:'Đã chốt',paid:'Đã thanh toán',empty:'Không có lượt đặt',cancelled:'Đã hủy',expired:'Quá hạn',closed:'Đã kết thúc',published:'Đang bán',publishing:'Đang đăng',reserved:'Chờ đăng',creating:'Đang tạo',uploading:'Đang tải ảnh',pending:'Chờ thanh toán',review:'Chờ đối soát',new:'Chưa nhận',accepted:'Đã nhận',packed:'Đã đóng gói',kept:'Đang giữ hàng',sent:'Đã bàn giao'};
const err={
 unset_confirm:'Hãy cập nhật danh sách và xác nhận các đơn chưa có tỷ lệ.',stock_code:'Mã thẻ cần 1–48 ký tự, gồm chữ không dấu hoặc số. Có thể dùng thêm khoảng trắng, dấu chấm, gạch ngang và gạch dưới.',
 stock_conflict:'Thẻ đã có trong kho hoặc đang gắn với một phiên khác. Kiểm tra mã, tiêu đề và ảnh trước khi đăng.',
 partner_exists:'Đã có tài khoản quản lý Kho Supplies. Hãy kiểm tra tài khoản đang hoạt động.',
 kind_locked:'Tài khoản này chỉ có thể liên kết lại với nhóm hàng đã cấp trước đây.',
 session:'Phiên đăng nhập đã thay đổi. Hãy đăng nhập lại.',forbidden:'Tài khoản chưa có quyền thực hiện thao tác này.',
 service:'Chưa kết nối được với SCM. Vui lòng thử lại.',offline:'SCM đang tạm dừng thao tác này. Hãy thử lại sau.',
 invalid:'Kiểm tra lại các trường vừa nhập.',rate:'Bạn thao tác quá nhanh. Hãy chờ một chút rồi thử lại.',
 duplicate:'Dữ liệu đã thay đổi. Kiểm tra danh sách trước khi đăng lại.',review:'Cần SCM kiểm tra trước khi tiếp tục. Hãy liên hệ chủ cửa hàng.',
 orders_unavailable:'Chưa thể cập nhật đơn hàng từ Sapo. Hãy thử lại sau.',changed:'Trạng thái vừa thay đổi. Hãy cập nhật lại.',
 time:'Hãy chọn thời gian hợp lệ theo giờ Việt Nam.',invalid_code:'Mã không hợp lệ hoặc đã hết hạn. Hãy lấy mã mới.',
 expired:'Mã không còn hiệu lực. Hãy lấy mã mới.',photo:'Ảnh chưa hợp lệ. Vui lòng chọn ảnh khác.',
 photo_count:'Hãy chọn từ 1 đến 4 ảnh.',duplicate_photo:'Ảnh này đã có trong danh sách.',
 photo_size:'Mỗi ảnh cần nhỏ hơn 20 MB.',photo_dimensions:'Kích thước ảnh không hợp lệ.',
 photo_heic:'Hãy lưu ảnh HEIC sang JPG rồi tải lại.',photo_bytes:'Ảnh quá lớn. Vui lòng chọn ảnh nhỏ hơn.',
 photo_format:'Hãy chọn ảnh JPG, PNG hoặc WebP.',photo_decode:'Không thể đọc ảnh này. Hãy chọn ảnh khác.',photo_read:'Hãy lưu ảnh về máy rồi chọn lại.'
};
const paths={
 back:'M20 12H4m7-7-7 7 7 7',plus:'M12 4v16M4 12h16',refresh:'M20 11A8 8 0 1 0 18 17M20 5v6h-6',
 box:'m3 7 9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5',
 shop:'M4 11v10h16V11M2 10l3-7h14l3 7c0 4-5 4-5 0 0 4-5 4-5 0 0 4-5 4-5 0 0 4-5 4-5 0ZM9 21v-6h6v6',
 bid:'M3 21h12M9 7l3-3 7 7-3 3ZM3 13l3-3 7 7-3 3ZM8 12l3-3M14 12l-3 3M14 13l7 7',
 photo:'M3 5h18v14H3ZM3 16l5-5 5 5 3-3 5 5M16 9h.1',close:'M6 6l12 12M18 6 6 18'
};

 const icon=key=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[key]}"/></svg>`;
 const btn=(action,label,cls='',id='',symbol='')=>`<button type="button" data-action="${action}" data-id="${esc(id)}" class="${cls}">${symbol?icon(symbol):''}${esc(label)}</button>`;
 const pill=(label,cls='')=>`<span class="pill ${cls}">${esc(label)}</span>`;
 const state=s=>pill(Object.hasOwn(states,s)?states[s]:'Cần kiểm tra',['open','paid','published','sent','kept'].includes(s)?'green':['new','pending','review','expired'].includes(s)?'amber':'');
 const empty=(symbol,title,body,act='')=>`<div class="empty"><span class="symbol">${icon(symbol)}</span><h3>${esc(title)}</h3><p>${esc(body)}</p>${act}</div>`;
 const header=(title,desc,actions='')=>`<header><div class="detail"><h1>${esc(title)}</h1><p>${esc(desc)}</p></div><div class="actions">${actions}</div></header>`;
 const back='<a class="back" href="/dau-gia">'+icon('back')+'Trang đấu giá</a>';
 const scope='Đối tác được đăng bán và mở đấu giá trong nhóm hàng được duyệt, chỉ xử lý phần hàng của kho mình. Sau khi nhận xử lý đơn giao hàng đã thanh toán, họ có thể xem tên, số điện thoại và địa chỉ người nhận.';
 function publicLink(url){
  try{
   const u=new URL(url,'https://scmhobbystore.com');
   if(u.origin==='https://scmhobbystore.com'&&!u.username&&!u.password&&/^\/[a-z0-9-]+\/?$/.test(u.pathname))return `<a rel="noopener noreferrer" target="_blank" href="${esc(u.origin+u.pathname)}">Xem sản phẩm ↗</a>`
  }catch{}
  return ''
 }
 function lotLink(n){return Number.isInteger(n)&&n>10000&&n<100000000?`<a href="/dau-gia?page=${n}" rel="noopener noreferrer" target="_blank">Xem phiên ↗</a>`:''}
 export async function mount(host,ticket){
  if(window.self!==window.top)throw Error('session');
  const root=host.attachShadow({mode:'open'}),$=s=>root.querySelector(s);
  root.innerHTML='<style></style><main tabindex="-1"><p>Đang kiểm tra quyền truy cập…</p></main><dialog aria-labelledby="prompt"></dialog><div role="status" id="notice" hidden></div>';
  $('style').textContent=css;
  const main=$('main'),dialog=$('dialog'),notice=$('#notice');
  let data,tab='orders',page=1,photos=[],pending,dirty=false,ended=false,busy=false,polling=false,rows=[],noticeTimer,pairTimer,refreshTimer,serial=0;
  let known=null,waiting=0;
  function tell(message,cls='bad',duration=10000){
   clearTimeout(noticeTimer);notice.className=cls;notice.textContent=message;notice.hidden=false;
   noticeTimer=setTimeout(()=>notice.hidden=true,duration)
  }
  function paint(html){
   clearTimeout(pairTimer);main.innerHTML=html;
   if(host.getBoundingClientRect().top<0)host.scrollIntoView({block:'start'})
  }
  function clear(){
   serial++;tool=null;data=pending=null;known=null;photos=[];rows=[];dirty=false;ended=true;
   clearInterval(refreshTimer);clearTimeout(pairTimer);dialog.close();dialog.replaceChildren();
   notice.textContent='';notice.hidden=true;main.replaceChildren()
  }
  function fail(e){
   if(ended)return;
   const msg=Object.hasOwn(err,e.message)?err[e.message]:err.service;
   if(e.message==='session'||e.message==='forbidden'){
    clear();paint(`<section class="panel stack"><h2>${esc(msg)}</h2><a href="/dau-gia?doi-tac=1">Kiểm tra lại quyền</a></section>`)
   }else{
    if(!data)paint(`<div class="panel stack"><p>${esc(msg)}</p>${btn('refresh','Thử lại')}</div>`);
    else tell(msg)
   }
  }
  async function api(op,args={},write=false){
   const proof=await ticket(write||op==='orders');
   if(!proof||ended)throw Error('session');
   const stop=new AbortController(),timer=setTimeout(()=>stop.abort(),op==='createProduct'?120000:45000);
   try{
    const res=await fetch(endpoint,{method:'POST',body:JSON.stringify({...args,op,proof}),credentials:'omit',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer',headers:{'content-type':'application/json'},signal:stop.signal});
    const response=await res.json();
    if(!res.ok||response.error)throw Error(response.error||'service');
    if(ended)throw Error('session');
    return response
   }finally{clearTimeout(timer)}
  }
  async function run(fn){
   if(ended||busy)return;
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
   paint(`<section class="center stack">${back}${personal}<div class="panel stack"><div class="title"><span class="symbol">${icon('shop')}</span><div><h2>Liên kết kho đối tác</h2><p class="muted">Dành cho đối tác Thẻ lẻ và Supplies của SCM</p></div></div><p>Đăng nhập đúng tài khoản dùng để quản lý kho. Tạo mã rồi gửi riêng cho chủ cửa hàng SCM để được cấp quyền.</p><div id="pair" role="status" class="tight"></div>${btn('pair','Tạo mã ghép nối','primary')}<p class="muted">Mã chỉ dùng một lần và hết hạn sau 10 phút. SCM không yêu cầu mật khẩu hay mã OTP.</p><div class="rule">${btn('refresh','Kiểm tra quyền đã cấp','back','','refresh')}</div></div></section>`)
  }
  async function pair(){
   const value=await api('pair',{},true);
   clearTimeout(pairTimer);
   $('#pair').innerHTML=`<strong class="code">${esc(value.code)}</strong><p>Hết hạn lúc ${vn(value.expires)} (giờ Việt Nam).</p>`;
   $('[data-action=pair]').textContent='Tạo mã mới';
   pairTimer=setTimeout(()=>{if($('#pair'))$('#pair').textContent='Mã đã hết hạn. Bạn có thể tạo mã mới.'},Math.min(600000,Math.max(0,value.expires*1000-Date.now())))
  }
  function owner(){
   const list=data.partners||[],names=new Map(list.map(i=>[String(i.id),i.name]));
   const c=data.capacity;
   paint(`<a class="back" href="/dau-gia?quan-tri=1">${icon('back')}Quản lý đấu giá</a>
    ${header('Quản lý đối tác','Mỗi đối tác dùng một tài khoản SCM và quản lý kho riêng.',btn('stack','Keep Stack SCM','','scm','box')+btn('refresh','Cập nhật','','','refresh'))}
    ${c?`<section class="panel tight overview"><h2>Tổng quan vận hành</h2><div class="row">
    <b>${list.filter(i=>i.active).length} kho đối tác</b><span>${c.live} phiên đang mở</span><span>${c.upcoming} phiên sắp mở</span><span>${c.visible} phiên hiển thị</span></div>
    <p>Trong 24 giờ qua có ${c.bidders} tài khoản gửi ${c.offers} mức giá hợp lệ.${c.totalMiB?' Ổ lưu trữ còn '+c.freeMiB+' / '+c.totalMiB+' MiB. Dữ liệu SQLite chiếm '+c.dbKiB+' KiB.':''}</p></section>`:''}
    <div class="columns"><div class="stack">
    <section class="panel stack"><h2>Tài khoản liên kết</h2>${list.length?list.map(i=>`<article class="spread rule"><div class="detail tight"><h3>${esc(i.name)}</h3><div class="row"><small>Tài khoản #${esc(i.id)}</small>${pill(kindLabel[roleOf(i)],roleOf(i)==='single'?'blue':'')}${pill(i.active?'Đang hoạt động':'Đã thu hồi',i.active?'green':'')}</div>
     <small>${rating(i.rating)} · Hoa hồng SCM · ${percent(i.finance?.rate)} · Cần trả ${money(i.finance?.totals.due)}</small>
     <div class="row">${btn('finance','Doanh thu & hoa hồng','',i.id)}${btn('stack','Keep Stack','',i.id)}</div></div>${i.active?btn('revoke','Thu hồi quyền','danger',i.id):''}</article>`).join(''):empty('shop','Chưa có đối tác','Sử dụng mã từ tài khoản của đối tác để bắt đầu.')}</section>
    <section class="panel stack"><h2>Đơn của đối tác</h2><p>Chỉ giao phần hàng của SCM khi có nhiều kho cùng xử lý đơn.</p>
    ${(data.assignments||[]).map(a=>`<div class="rule spread"><div class="tight detail"><b>${esc(a.number||a.id)} · ${esc(names.get(String(a.cid))||'Kho đối tác')}</b><small>Tài khoản #${esc(a.cid)} · ${vn(a.at)}${a.mixed?' · Đơn nhiều kho':''}</small></div>${state(a.state)}</div>`).join('')||'<small>Chưa có lượt nhận đơn.</small>'}</section></div>
    <section class="panel stack invite"><div class="title"><span class="symbol">${icon('plus')}</span><h2>Thêm đối tác</h2></div>
    <p>Gửi riêng đường dẫn này để đối tác đăng nhập và chọn “Tạo mã ghép nối”. Bạn có thể duyệt nhiều kho Thẻ lẻ và một kho Supplies.</p>
    <label>Trang ghép nối<input id="invite" readonly value="https://scmhobbystore.com/dau-gia?doi-tac=1"></label>
    ${btn('copy','Sao chép đường dẫn')}
    <form id="inspect" class="stack rule"><label>Mã ghép nối<input name="code" autocomplete="off" maxlength="16" required placeholder="12 ký tự"></label>${btn('inspect','Kiểm tra mã','primary')}</form>
    <div id="grant"></div><p class="info">${scope} SCM quản lý thanh toán QR và tài khoản khách hàng.</p></section></div>`);
   $('#inspect [name=code]').oninput=()=>$('#grant').replaceChildren()
  }
  async function inspect(){
   const form=$('#inspect');
   if(!form.reportValidity())return;
   const code=form.elements.code.value.replace(/\s/g,'').toUpperCase();
   if(!/^[A-F0-9]{12}$/.test(code))throw Error('invalid_code');
   $('#grant').replaceChildren();
   const result=await api('inspect',{code},true);
   if(!result.id)throw Error('invalid_code');
   const identity=`Tài khoản #${esc(result.id)}${result.label?' · '+esc(result.label):''}`;
   const list=data.partners||[],former=list.find(i=>String(i.id)===String(result.id));
   const locked=result.kind||former&&roleOf(former);
   if(locked&&!Object.hasOwn(kindLabel,locked))throw Error('invalid_code');
   const occupied=list.some(i=>i.active&&roleOf(i)==='supplies');
   const choice=(kind,description)=>`<label class="choice"><input type="radio" name="kind" value="${kind}" required ${locked===kind?'checked':''} ${(locked&&locked!==kind)||(occupied&&kind==='supplies')?'disabled':''}><span>${kindLabel[kind]}<small>${description}</small></span></label>`;
   $('#grant').innerHTML=`<form class="stack rule"><div class="tight"><h3>${identity}</h3><p>Hãy đối chiếu với người bạn muốn cấp quyền.</p></div>
    <fieldset class="tight"><legend>Nhóm hàng được phép đăng</legend>
     ${choice('single','Thẻ sưu tầm bán lẻ và đấu giá')}
     ${choice('supplies',occupied?'Đã có đối tác quản lý':'Phụ kiện bảo quản và trưng bày')}
    </fieldset>
    ${locked?'<small>Tài khoản đã liên kết chỉ có thể được cấp lại quyền cho nhóm hàng cũ.</small>':''}
    <label>Tên kho đối tác<input name="name" placeholder="Tên kho để nhận diện đơn hàng" value="${esc(former?.name||'')}" required maxlength="60"></label>
    <button class="primary" type="submit" ${locked==='supplies'&&occupied?'disabled':''}>Duyệt tài khoản</button></form>`;
   $('#grant form').onsubmit=e=>{
    e.preventDefault();
    const name=e.target.elements.name.value.trim(),kind=e.target.elements.kind.value;
    run(async()=>{
     if(!name||!Object.hasOwn(kindLabel,kind)||(locked&&locked!==kind))throw Error('invalid');
     if(!await ask('Cấp quyền đối tác?',`<b>${identity}</b><p>${esc(name)} · ${kindLabel[kind]}</p><p>${scope}</p>`,'Xác nhận cấp quyền'))return;
     await api('grant',{code,id:result.id,name,kind,wide:false,confirm:'grant'},true);
     await reload();tell('Đã cấp quyền đối tác.','good')
    })
   }
  }
  async function revoke(id){
   const person=data.partners.find(p=>String(p.id)===id&&p.active);
   if(!person||!await ask('Thu hồi quyền đối tác?',`<b>${esc(person.name)} · #${esc(id)}</b><p>Tài khoản sẽ mất quyền vào kho và nhận đơn. Hãy bàn giao các đơn đang xử lý cho SCM.</p>`,'Xác nhận thu hồi',true))return;
   await api('revoke',{id,confirm:'revoke'},true);await reload();tell('Đã thu hồi quyền truy cập.','good')
  }
  function orderCard(o){
   const next={new:'accepted',accepted:'packed',packed:o.delivery==='stack'?'kept':'sent'}[o.state];
   const labels={accepted:'Nhận đơn',packed:'Đã đóng gói',sent:'Đã gửi hàng',kept:'Đã đưa vào Keep Stack'};
   const r=o.recipient;
   const act=o.payment==='paid'&&o.actionable&&next&&['ship','stack'].includes(o.delivery);
   const receive=act&&o.delivery==='ship'&&['accepted','packed'].includes(o.state)&&r;
   return `<article class="stack panel">
    <div class="spread"><div class="tight detail"><h2>Đơn ${esc(o.number)}</h2><small>${vn(o.created)} · ${o.delivery==='stack'?'Keep Stack':o.delivery==='ship'?'Giao hàng':'Cần kiểm tra cách nhận hàng'}</small></div><div class="row">${state(o.payment)}${state(o.state)}</div></div>
    ${o.mixed?'<p class="info">Đơn nhiều kho. Chỉ xử lý các mặt hàng bên dưới. Nếu khách chọn giao hàng, hãy gửi kiện riêng và không thu thêm phí.</p>':''}
    <table><thead><tr><th>Mặt hàng</th><th>SL</th><th>Đơn giá</th></tr></thead><tbody>${o.lines.map(l=>`<tr><td><b>${esc(l.name)}</b>${l.variant?`<br><small>${esc(l.variant)}</small>`:''}</td><td>${esc(l.quantity)}</td><td>${vnd(l.price)}</td></tr>`).join('')}</tbody></table>
    ${receive?`<div class="address"><b>${esc(r.name)} · ${esc(r.phone)}</b><p>${esc(r.address)}</p></div>`:''}
    <div class="spread"><p class="detail muted">${o.payment!=='paid'?'Chưa giao hàng. Chỉ xử lý đơn khi đã xác nhận thanh toán.':o.delivery==='stack'?'Giữ hàng tại kho. Không gửi cho khách.':next==='accepted'&&act?'Nhận đơn để xem thông tin giao hàng.':next&&act?'Gửi hàng của kho mình. Không thu thêm tiền.':'Cập nhật nội bộ của kho.'}</p>
    ${act?btn('advance',labels[next],'primary',o.id):''}</div></article>`
  }
  function orderList(s){
   rows=s.orders||[];page=s.page||1;
   $('#pane').innerHTML=`<div class="stack"><div class="spread"><div class="detail"><h2>Đơn của kho</h2><p class="muted">Cập nhật ${vn(Date.now()/1000)} · Trạng thái đóng gói và gửi hàng chỉ dùng trong SCM.</p></div>${btn('refresh','Cập nhật','','','refresh')}</div>
    ${rows.map(orderCard).join('')||`<div class="panel">${empty('box','Chưa có đơn trên trang này',s.more?'Bạn có thể kiểm tra đơn ở các trang trước.':'Đơn chứa sản phẩm của kho sẽ xuất hiện tại đây.')}</div>`}
    <div class="pager">${page>1?btn('page','Đơn mới hơn','',page-1):''}<small>Trang ${page}</small>${s.more?btn('page','Xem đơn cũ hơn','',page+1):''}</div></div>`
  }
  async function orders(n,background=false){
   if(background&&(document.hidden||polling||busy||ended||data?.role!=='partner'))return;
   const req=serial;
   if(background)polling=true;
   try{
    const result=await api('orders',{page:n});
    if(ended||req!==serial)return;
    if(n===1){
     const fresh=result.orders.filter(o=>o.state==='new'&&o.actionable);
     const added=known&&fresh.some(i=>!known.has(i.id));
     known=new Set(fresh.map(i=>i.id));
     const badge=$('#new');
     waiting=result.newCount||fresh.length;
     if(badge){badge.textContent=waiting;badge.hidden=!waiting}
     if(added)tell('Có đơn mới cần xử lý trong mục Đơn hàng.','good')
    }
    if(tab==='orders'&&(!background||page===n)){
     if(background&&$('#pane .pager')&&JSON.stringify(rows)===JSON.stringify(result.orders)&&!!$('[data-action=page][data-id="2"]')===!!result.more){
      const updated=$('#pane .detail .muted');
      if(updated)updated.textContent='Cập nhật '+vn(Date.now()/1000)+' · Trạng thái đóng gói và gửi hàng chỉ dùng trong SCM.'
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
   if(!o||!o.actionable||o.payment!=='paid')return;
   const next={new:'accepted',accepted:'packed',packed:o.delivery==='stack'?'kept':'sent'}[o.state];
   const verb={accepted:'nhận xử lý',packed:'đóng gói xong',kept:'đưa vào Keep Stack',sent:'gửi hàng'}[next];
   if(!next||!await ask('Cập nhật đơn '+o.number+'?',`<p>Bạn xác nhận đã ${verb} phần hàng của kho mình. Thao tác này chỉ ghi nhận trong SCM, không tạo vận đơn hoặc thay đổi thanh toán trên Sapo.</p>`,'Xác nhận'))return;
   await api('orderState',{id:o.id,state:next},true);
   await orders(page);tell('Đã cập nhật đơn hàng.','good')
  }
  function catalogue(){
   const lot=tab==='lots',list=(lot?data.lots:data.products)||[],single=data.kind==='single';
   const label=lot?'Tạo phiên đấu giá':'Đăng sản phẩm';
   const add=lot||available().length?btn('add',label,'primary','','plus'):'<p class="info">Chưa có danh mục phù hợp để đăng bán. Vui lòng liên hệ SCM.</p>';
   $('#pane').innerHTML=`<section class="panel stack"><div class="spread"><h2>${lot?'Phiên đấu giá':'Sản phẩm'} (${list.length})</h2>${list.length?add:''}</div>
    ${list.map(i=>`<article class="spread rule"><div class="tight detail"><h3>${esc(lot?i.title:i.name)}</h3>${i.stockCode?'<small>Mã thẻ · '+esc(i.stockCode)+'</small>':''}<p>${vnd(i.price??i.opening)}${lot?' · '+esc(i.bids||0)+' lượt đặt · Chốt '+vn(i.end):''}</p></div>
    <div class="row">${state(lot?i.status:i.stage)}${lot?lotLink(i.shareCode):i.stage==='published'&&i.url?publicLink(i.url):''}</div></article>`).join('')||empty(lot?'bid':'shop',lot?'Chưa có phiên đấu giá':'Chưa có sản phẩm',lot?'Tạo phiên đấu giá cho '+(single?'thẻ lẻ':'phụ kiện')+' trong kho của bạn.':'Bắt đầu với ảnh, giá bán và số lượng ở kho của bạn.',add)}</section>`
  }
  function available(){
   return Object.entries(categories[roleOf(data)]).filter(([k])=>Array.isArray(data.categories)?data.categories.includes(k):roleOf(data)==='supplies')
  }
  function dashboard(){
   photos=[];dirty=false;pending=null;
   const kind=roleOf(data);
   if(!Object.hasOwn(kindLabel,kind))throw Error('forbidden');
   paint(`${back}${header(data.name||'Kho đối tác','Đối tác '+kindLabel[kind]+' · '+rating(data.rating),btn('finance','Doanh thu')+btn('stack','Keep Stack')+btn('refresh','Làm mới','','','refresh'))}
   <nav aria-label="Quản lý kho">${[['orders','Đơn hàng'],['products','Sản phẩm'],['lots','Đấu giá']].map(([k,v])=>`<button type="button" data-action="tab" aria-label="${v}" data-id="${k}" aria-pressed="${k===tab}">${v}${k==='orders'?'<span id="new" aria-live="polite" hidden></span>':''}</button>`).join('')}</nav>
   <div id="pane"><p>Đang tải đơn hàng…</p></div>`);
   if(tab!=='orders')catalogue();
   if(waiting){$('#new').hidden=false;$('#new').textContent=waiting}
  }
  async function reload(){
   tool=null;
   if(isBuyer())return showTool('myStack');
   data=await api('view');
   clearInterval(refreshTimer);
   if(data.role==='owner')owner();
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
   ${header(lot?'Tạo phiên đấu giá':'Đăng sản phẩm',single?'Chỉ đăng thẻ lẻ thuộc kho của bạn.':'Chỉ đăng phụ kiện thuộc kho của bạn.')}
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
    ${number('grams','Khối lượng mỗi sản phẩm (g)',1,50000)}
    <div class="stack rule" id="variants"></div><button type="button" data-action="add-variant" id="add-variant">${icon('plus')}Thêm phân loại</button>
    <small>${single?'Nếu chỉ có một thẻ, giữ tồn kho là 1 và bỏ trống tên phân loại. Các phân loại dùng chung giá bán.':'Các phân loại dùng chung giá bán. Nếu chỉ có một loại, bạn có thể bỏ trống tên phân loại.'}</small>`}
   </div></div>
   <div class="stack">
   <div class="panel stack"><h2>Ảnh sản phẩm</h2><div id="photos"></div>
   <label class="drop">${icon('photo')}Chọn ảnh sản phẩm<small>Từ 1 đến 4 ảnh JPG, PNG hoặc WebP</small><input type="file" accept="image/*" multiple></label>
   <small>${single?'Nên chụp rõ hai mặt thẻ và các khuyết điểm. ':''}Ảnh đầu tiên là ảnh bìa. Bạn có thể đổi vị trí trước khi đăng.</small></div>
   <div class="panel stack">
   <p class="info">${lot?'Phiên sẽ nhận giá thật. Hãy dành riêng hàng cho phiên này và không tự đặt giá.':'Khách thanh toán một lần qua QR. Nếu đơn có hàng từ nhiều kho, mỗi kho gửi riêng phần hàng của mình.'}</p>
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
   return {...inventory,name,description,price,...(compare?{compare}:{}),grams:Number(d.get('grams')),category:d.get('category'),variants,photos:photos.slice()}
  }
  async function preview(form,lot){
   const args=collect(form,lot);
   if(!args)return;
   const details=lot?`<p><b>${args.start?'Mở lúc '+vn(args.start):'Mở ngay'}</b> · Chốt lúc ${vn(args.stop)} (giờ Việt Nam).</p>
    <p>Đây là phiên bán thật. Người thắng có 12 giờ để thanh toán.</p>`:
    `<p>${esc(categories[roleOf(data)][args.category])} · ${args.grams} g${args.compare?' · Giá gốc '+vnd(args.compare):''}</p>
    <div class="tight">${args.variants.map(i=>`<div class="spread"><span>${esc(i.label||'Tồn kho')}</span><b>${i.stock}</b></div>`).join('')}</div>`;
   if(!await ask(lot?'Xác nhận phiên đấu giá':'Xác nhận sản phẩm',
    `<div class="preview"><img src="data:image/jpeg;base64,${esc(photos[0])}" alt="Ảnh bìa"><div><h3>${esc(args.title||args.name)}</h3>${args.stockCode?'<small>Mã thẻ · '+esc(args.stockCode)+'</small>':''}<p>${kindLabel[roleOf(data)]} · ${photos.length} ảnh</p>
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
  const personal='<a class="button" href="/dau-gia?doi-tac=1&amp;kho=1">Keep Stack &amp; Đánh giá của tôi</a>';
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
  const financeStates={pending:'Chờ khách trả tiền',cancelled:'Đơn đã hủy',review:'Cần kiểm tra',unset:'Chưa đặt tỷ lệ',waiting:'Chờ xử lý hàng',due:'Cần trả đối tác',paid:'Đã quyết toán'};
  function financePage(s){
   const owner=data.role==='owner',t=s.totals;
   const cells=[['Tiền hàng đã thu',t.gross],['Hoa hồng SCM',t.commission],['Đối tác được nhận',t.net],['Chờ xử lý hàng',t.waiting],['Cần trả đối tác',t.due],['Đã trả đối tác',t.paid]];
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
    <section class="panel stack"><h2>Đối soát từng đơn</h2><p>Chỉ quyết toán khi đã xác nhận thu tiền và kho đã gửi hàng hoặc đưa vào Keep Stack. Các khoản chuyển cho đối tác được thực hiện ngoài website.</p>
    ${s.rows.map(r=>`<article class="rule tight"><div class="spread"><h3>${esc(r.number)} · ${vn(r.created)}</h3><div class="row">${state(r.stage)}${pill(financeStates[r.state],r.state==='paid'?'green':r.state==='due'?'blue':'amber')}</div></div>
     <div class="three"><div>Tiền hàng <b>${money(r.gross)}</b></div><div>SCM (${percent(r.rate)}) <b>${money(r.commission)}</b></div><div>Đối tác <b>${money(r.net)}</b></div></div>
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
  const stages={requested:'Chờ bàn giao',kept:'Đang giữ tại kho',collected:'Đã nhận hàng',sent:'Đã gửi hàng'};
  function stackPage(s){
   const {id,customer,op}=tool,mine=op==='myStack',scm=!mine&&id==='scm';
   const name=mine?'':scm?'SCM Hobby Store':data.partners?.find(x=>x.id===id)?.name||data.name;
   const filter=`<form class="spread" id="filter"><label class="detail">Mã tài khoản khách hàng<input name="customer" inputmode="numeric" maxlength="19" pattern="[0-9]*" value="${esc(customer)}" placeholder="Tất cả khách hàng"></label><button>Lọc theo khách</button>${customer?btn('stack','Bỏ lọc','back',id):''}</form>`;
   const sync=`<details><summary>Thêm đơn Keep Stack bán sẵn của SCM</summary><form id="sync" class="spread"><label class="detail">ID đơn trong đường dẫn quản trị Sapo<input required inputmode="numeric" maxlength="19" name="orderId" pattern="[0-9]+" placeholder="ID nội bộ, khác số đơn #"></label><button>Đồng bộ đơn</button></form><small>Chỉ nhận đơn Keep Stack đã thanh toán, có tài khoản khách và có hàng của SCM.</small></details>`;
   const actions=r=>`<div class="row">${mine&&r.state==='kept'?btn('requestPickup','Yêu cầu nhận hàng','primary',r.id):''}
    ${r.state==='requested'?mine?btn('cancelPickup','Hủy yêu cầu nhận','',r.id):btn('releaseStack','Xác nhận đã giao','primary',r.id):''}
    ${r.canRate?`<form class="row" data-review="${esc(r.id)}"><label>Đánh giá người bán<select name="stars" required><option value="">Chọn số sao</option>${[5,4,3,2,1].map(n=>`<option value="${n}">${n} sao</option>`).join('')}</select></label><button>Gửi đánh giá</button></form>`:r.stars?pill('Bạn đã đánh giá '+Number(r.stars)+'/5','green'):''}</div>`;
   paint(`${toMain()}${header(mine?'Keep Stack & Đánh giá':'Keep Stack · '+name,mine?'Hàng đã thanh toán được sắp theo từng kho. Bạn có thể yêu cầu nhận hàng đang giữ và đánh giá đơn đối tác.':'Đối chiếu đúng khách và số đơn khi giao. Yêu cầu nhận hàng được xếp trước.',refreshControl())}
    <div class="stack">${mine?'':`<section class="panel stack">${filter}${scm?sync:''}</section>`}
    ${s.rows.map(r=>`<article class="panel stack"><div class="spread"><div class="tight"><h3>${esc(r.warehouse)} · ${esc(r.number)}</h3><small>${mine?'':'Khách #'+esc(r.customer)+' · '}${vn(r.created)}</small></div>${pill(stages[r.state],r.state==='requested'?'amber':'green')}</div>
    <div class="tight rule">${r.lines.map(l=>`<div class="spread"><b class="detail">${esc(l.name)}${l.variant?' · '+esc(l.variant):''}</b><span>× ${Number(l.quantity)}</span></div>`).join('')}</div>${actions(r)}</article>`).join('')||empty('box','Chưa có đơn phù hợp',mine?'Đơn sẽ xuất hiện khi kho xác nhận giữ hoặc gửi hàng cho tài khoản của bạn.':'Đơn Keep Stack của kho sẽ xuất hiện sau khi xác nhận giữ hàng.')}
    ${pager(s)}</div>`);
   if(!mine)$('#filter').onsubmit=e=>{e.preventDefault();run(()=>showTool('stack',id,1,e.target.elements.customer.value.trim()))};
   if(scm)$('#sync').onsubmit=e=>{e.preventDefault();run(()=>stackAction('syncStack',e.target.elements.orderId.value.trim()))};
   for(const f of main.querySelectorAll('[data-review]'))f.onsubmit=e=>{e.preventDefault();run(()=>stackAction('rateSeller',f.dataset.review,Number(f.elements.stars.value)))}
  }
  async function stackAction(op,id,stars){
   const r=tool.s.rows.find(x=>x.id===id),labels={requestPickup:'Yêu cầu nhận hàng',cancelPickup:'Hủy yêu cầu nhận',releaseStack:'Xác nhận đã giao',rateSeller:'Gửi đánh giá '+stars+' sao',syncStack:'Đồng bộ đơn'};
   const hint={requestPickup:'Kho sẽ nhận yêu cầu. Vui lòng liên hệ để thống nhất thời gian lấy hàng.',cancelPickup:'Hàng vẫn được giữ tại kho.',releaseStack:'Chỉ xác nhận khi khách đã nhận đủ phần hàng của kho này.',rateSeller:'Bạn chỉ được đánh giá một lần. Khách khác chỉ thấy điểm trung bình và tổng lượt.',syncStack:'SCM sẽ kiểm tra thanh toán và thông tin đơn trên Sapo.'};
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
    switch(action){
     case 'finance':case 'stack':return showTool(action,id);
     case 'toolPage':return refreshTool(Number(id));
     case 'requestPickup':case 'cancelPickup':case 'releaseStack':return stackAction(action,id);
     case 'reconcile':
      await api('reconcile',{...(tool.id?{id:tool.id}:{}),orderId:id},true);
      await refreshTool();tell('Đã đối chiếu lại đơn với Sapo.','good');return;
     case 'pair':return pair();
     case 'inspect':return inspect();
     case 'revoke':return revoke(id);
     case 'copy':
      try{await navigator.clipboard.writeText($('#invite').value);tell('Đã sao chép đường dẫn.','good')}
      catch{setTimeout(()=>{$('#invite')?.select()},0);tell('Bạn có thể sao chép đường dẫn đã chọn.','good')}
      break;
     case 'refresh':return reload();
     case 'tab':tab=id;page=1;return reload();
     case 'page':return orders(Number(id));
     case 'advance':return advance(id);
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
  main.addEventListener('submit',e=>{if(e.target.id==='inspect'){e.preventDefault();run(inspect)}});
  window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}});
  window.addEventListener('pagehide',clear);
  window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
  document.addEventListener('visibilitychange',()=>{
   if(document.hidden||ended||busy)return;
   if(tab==='tools')api('view',{},true).catch(fail);
   else if(data?.role==='partner')orders(1,true).catch(fail);
   else if(data?.role==='owner')api('view',{},true).catch(fail)
  });
  const publicKey=new URLSearchParams(location.search).get('uy-tin');
  if(publicKey!==null){
   try{
    if(!/^(?:s-)?[0-9a-f]{20}$/.test(publicKey))throw Error();
    const res=await fetch(endpoint+'/rating/'+publicKey,{credentials:'omit',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(12000)});
    if(!res.ok)throw Error();
    const summary=await res.json();
    if(!ended)paint(`<section class="center stack">${back}<div class="panel stack"><h1>Đánh giá người bán</h1><h2>${esc(rating(summary))}</h2><p>Điểm trung bình của kho này dựa trên đơn đã thanh toán và được xác nhận gửi hoặc giữ tại kho. Mỗi khách chỉ được đánh giá một lần cho mỗi đơn tại kho.</p>${publicLink(summary.url)}</div></section>`)
   }catch{if(!ended)paint(`<section class="center stack">${back}<p>Chưa xem được đánh giá cho sản phẩm này.</p></section>`)}
   return
  }
  await run(reload)
}
