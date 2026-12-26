// SCM shipping workspace. No credentials, customer details or drafts in browser storage.
const css=__SHIPPING_CSS__;
const endpoint='https://scm-ai-manager.onrender.com/scm/auction/shipping';
const icons={
 back:'M20 12H4m7-7-7 7 7 7',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Zm-2 5 6 6',
 refresh:'M20 11A8 8 0 1 0 18 17M20 5v6h-6',
 truck:'M2 17V5h12v12m0-9h4l4 5v4h-2m-12 0h8m-14 0h2M8 17a2 2 0 1 0-4 0 2 2 0 0 0 4 0Zm12 0a2 2 0 1 0-4 0 2 2 0 0 0 4 0ZM14 13h7',
 box:'m3 7 9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5',
 camera:'M3 7h4l2-3h6l2 3h4v13H3ZM16 13a4 4 0 1 0-8 0 4 4 0 0 0 8 0Z',
 picture:'M3 4h18v16H3ZM3 16l5-5 5 5 3-3 5 5M16 8h.01',
 down:'m6 9 6 6 6-6',
 close:'M6 6l12 12M18 6 6 18',
 ok:'m4 12 5 5L20 6',
 print:'M6 9V3h12v6M6 18H3V9h18v9h-3M6 14h12v7H6zM17 11h1',
 copy:'M8 8h12v13H8zM4 16H3V3h12v1'
};
const icon=id=>'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+icons[id]+'"/></svg>';
const esc=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const vn=t=>t?new Date(t*1000).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',day:'2-digit',month:'2-digit',year:'2-digit',hour:'2-digit',minute:'2-digit'}):'';
const searchKey=s=>String(s).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/đ/g,'d').trim();
const stateNames={ready:'Sẵn sàng',waiting:'Chờ hàng',review:'Cần kiểm tra',sent:'Đã gửi',held:'Đang giữ',unpaid:'Chờ thanh toán',pickup:'Nhận tại kho',collected:'Đã nhận'};
const filters={all:'Tất cả',ready:'Sẵn sàng',stack:'Keep Stack',waiting:'Chờ hàng',review:'Cần kiểm tra',sent:'Đã gửi'};
const errors={
 forbidden:'Tài khoản này chưa được cấp quyền giao hàng.',session:'Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.',
 ship_waiting:'Kiện này còn hàng chưa về kho. Hãy kiểm tra lại trước khi gửi.',
 ship_phone:'Số điện thoại người nhận chưa hợp lệ. Vui lòng báo quản lý kiểm tra.',
 ship_address:'Kiểm tra lại địa chỉ. Chỉ gộp đơn khi trùng người nhận, số điện thoại và nơi giao.',
 incomplete_stack:'Chưa thể gộp đủ Keep Stack. Hãy kiểm tra các món đang chờ hoặc đã có yêu cầu gửi riêng.',
 wrong_tracking:'Mã vận đơn không khớp. Hãy kiểm tra đúng kiện đã tạo trên Sapo.',
 different_customer:'Chỉ gộp đơn của cùng một khách hàng.',ship_busy:'Đơn đang được xử lý. Hãy cập nhật lại.',
 expired:'Phiếu soạn đã hết hạn. Hãy cập nhật và kiểm tra lại đơn. Nếu đã có mã vận đơn, không tạo mã mới.',
 different_address:'Khác thông tin nhận hàng. Hãy chọn những đơn cùng tên, số điện thoại và địa chỉ.',
 ship_tracking:'Kiểm tra lại tên hãng và mã vận đơn.',
 duplicate:'Mã vận đơn hoặc đơn hàng đã được xử lý. Hãy cập nhật danh sách.',
 changed:'Đơn đã thay đổi. Hãy cập nhật danh sách và kiểm tra lại.',
 review:'Cần đối chiếu đơn hàng và thanh toán trước khi xuất kho.',
 orders_unavailable:'Chưa đọc được đơn từ Sapo. Hãy thử lại sau.',
 photo:'Chưa đọc được ảnh. Hãy chụp lại hoặc chọn ảnh JPEG rõ nét.',
 photo_bytes:'Ảnh quá lớn. Hãy chọn ảnh khác.',
 photo_dimensions:'Kích thước ảnh chưa phù hợp. Hãy chụp lại toàn bộ kiện hàng.',
 photo_conflict:'Ảnh kiện đã thay đổi. Mở lại phiếu để kiểm tra trước khi thay ảnh.',
 disk:'Kho lưu ảnh tạm thời chưa sẵn sàng. Hãy báo quản lý.',
 slow:'Bạn thao tác quá nhanh. Vui lòng đợi một phút.',
 invalid:'Vui lòng kiểm tra các đơn và thông tin vừa chọn.',
 service:'Chưa thể tải dữ liệu giao hàng. Hãy thử lại.'
};
const reason=e=>Object.hasOwn(errors,e.message)?errors[e.message]:errors.service;
const qty=lines=>lines.reduce((n,l)=>n+Number(l.quantity),0);
const orderNumbers=r=>r.orders?.length?r.orders:[r.number];
const uniqueOrders=rows=>new Set(rows.flatMap(orderNumbers)).size;
// Only accept public product photos on our own media route or our Sapo store's path.
const allowedImage=/^https:\/\/(?:scm-ai-manager\.onrender\.com\/scm\/auction\/media\/SCM-[A-F0-9]{12}\/[a-f0-9]{64}\.jpg|bizweb\.dktcdn\.net\/100\/731\/089\/products\/[a-zA-Z0-9_-][a-zA-Z0-9._-]{0,238}\.(?:jpg|jpeg|webp|png|gif|avif)(?:\?v=[0-9]{1,20})?)$/i;
const imageOK=src=>typeof src==='string'&&src.length<=650&&allowedImage.test(src);
const tokenOK=value=>typeof value==='string'&&/^[a-f0-9]{32}$/.test(value);
const photoOK=value=>typeof value==='string'&&value.length<=226668&&/^\/9j\/[A-Za-z0-9+/]+={0,2}$/.test(value);
const blank='<span class="no-picture" title="Chưa có ảnh" aria-hidden="true">'+icon('box')+'</span>';
const thumb=line=>imageOK(line.image)?
 '<button type="button" class="product-picture" aria-label="Phóng to ảnh '+esc(line.name)+'"><img loading="lazy" decoding="async" referrerpolicy="no-referrer" src="'+esc(line.image)+'" alt="'+esc(line.name)+'"></button>':blank;
function samples(rows){
 const seen=new Set(),out=[];
 for(const row of rows)for(const line of row.lines){
  if(!imageOK(line.image)||seen.has(line.image))continue;
  seen.add(line.image);out.push(thumb(line));
  if(out.length===3)return out.join('')
 }
 return out.join('')
}
const products=(lines,pictures=true)=>lines.map(l=>'<li>'+(pictures?thumb(l):'')+'<span>'+esc(l.name)+(l.variant?' · '+esc(l.variant):'')+'</span> <b>× '+esc(l.quantity)+'</b></li>').join('');
// A private parcel photo is always decoded and re-encoded, never sent as the original.
async function jpeg(file){
 if(!file||!file.size||file.size>32*1024*1024)throw Error('photo_bytes');
 if(!/^image\/(?:jpe?g|pjpeg|png|webp|heic|heif|avif)$/i.test(file.type)&&
    (file.type||!/[.](?:jpe?g|png|webp|heic|heif|avif)$/i.test(file.name)))throw Error('photo');
 const url=URL.createObjectURL(file),img=new Image(),canvas=document.createElement('canvas');
 try{
  img.src=url;
  try{await img.decode()}catch{throw Error('photo')}
  const w=img.naturalWidth,h=img.naturalHeight;
  if(w*h>65000000||Math.min(w,h)<120||Math.max(w,h)>6*Math.min(w,h))throw Error('photo_dimensions');
  for(let edge=1500;edge>=480;edge=Math.floor(edge*.8)){
   const scale=Math.min(1,edge/Math.max(w,h));
   canvas.width=Math.round(w*scale);canvas.height=Math.round(h*scale);
   const ctx=canvas.getContext('2d',{alpha:false});
   ctx.fillStyle='white';ctx.fillRect(0,0,canvas.width,canvas.height);
   ctx.imageSmoothingQuality='high';ctx.drawImage(img,0,0,canvas.width,canvas.height);
   for(const quality of [.9,.81,.72,.63]){
    const url=canvas.toDataURL('image/jpeg',quality);
    if(!url.startsWith('data:image/jpeg;base64,'))throw Error('photo');
    const body=url.slice(23);
    if(body.length<=226664&&photoOK(body))return body
   }
  }
  throw Error('photo_bytes')
 }finally{canvas.width=canvas.height=0;URL.revokeObjectURL(url)}
}
const pill=(s,n='')=>'<span class="pill '+esc(s)+'">'+(n?n+' ':'')+esc(stateNames[s]||stateNames.review)+'</span>';
const matches=(r,tab)=>tab==='all'||r.state===tab||tab==='stack'&&r.kind==='stack';
function groups(rows){
 const byId=new Map();
 for(const row of rows){
  const id=String(row.customer);
  if(!byId.has(id))byId.set(id,{id,rows:[],ready:[],label:'',counts:{},n:0,keys:[]});
  const g=byId.get(id);
  if(!g.label&&row.label)g.label=row.label;
  g.rows.push(row);
  if(row.state==='ready')g.ready.push(row);
  g.n+=qty(row.lines);
  if(!g.counts[row.state])g.counts[row.state]=new Set();
  for(const number of orderNumbers(row))g.counts[row.state].add(number);
  g.keys.push(row.number,...orderNumbers(row),row.tracking,row.label,...row.lines.flatMap(l=>[l.name,l.variant]));
 }
 const rank=row=>['ready','waiting','review','held','pickup','unpaid','sent','collected'].indexOf(row.state);
 for(const g of byId.values()){
  g.rows.sort((a,b)=>rank(a)-rank(b)||b.created-a.created);
  g.search=searchKey([g.id,...g.keys].join(' '));
 }
 return [...byId.values()].sort((a,b)=>rank(a.rows[0])-rank(b.rows[0])||a.rows[0].created-b.rows[0].created)
  .map((g,index)=>({...g,index}));
}

export async function mount(host,ticket){
 const root=host.attachShadow({mode:'open'});
 const find=s=>root.querySelector(s);
 let all=[],page=0,more=false,limited=false,tab='all',open=null,pending=false,disposed=false,controller,prepared=null,expire,cleanupPrint;
 const data=new Map(),selected=new Set();
 root.innerHTML='<style>'+css+'</style><main>'+
 '<header><div><a href="/account">'+icon('back')+' Tài khoản</a><h1>Giao hàng</h1></div>'+
 '<div class="sync"><small id="time"></small><button id="refresh">'+icon('refresh')+' Cập nhật</button></div></header>'+
 '<div id="status" role="status"></div><section id="work" hidden><div id="spxSettings"></div>'+
 '<details class="helper"><summary>Cài hoặc cập nhật Trợ lý SPX 1.1 trên Chrome / Edge</summary>'+
 '<ol><li><a href="https://scm-ai-manager.onrender.com/scm/auction/shipping-helper.zip" target="_blank" rel="noopener noreferrer">Tải Trợ lý SPX ↓</a> và giải nén. Nếu đã cài bản cũ, thay nội dung thư mục tiện ích rồi chọn Tải lại.</li>'+
 '<li>Mở <b>chrome://extensions</b> hoặc <b>edge://extensions</b>, bật <b>Chế độ dành cho nhà phát triển</b>.</li>'+
 '<li>Chọn <b>Tải tiện ích đã giải nén</b> rồi mở thư mục chứa <b>manifest.json</b>.</li>'+
 '<li>Trong phiếu soạn, chọn kênh SPX rồi bấm <b>Tạo vận đơn trên Sapo</b>. Trên Sapo, nhập cân nặng cả bì, kiểm tra người nhận và bấm <b>Chuẩn bị phiếu và tìm mã</b> ở góc trái.</li></ol>'+
 '<p>Khi bạn mở Sapo từ phiếu soạn, tiện ích hỗ trợ mở biểu mẫu và chọn mã giảm cước tốt nhất nếu Sapo hiển thị rõ điều kiện và số tiền. Kiểm tra lại giá cước trước khi xác nhận trên Sapo.</p></details>'+
 '<div class="tools"><label class="search">'+icon('search')+'<input type="search" id="query" aria-label="Tìm khách, đơn, sản phẩm hoặc vận đơn" placeholder="Tìm khách, mã đơn, sản phẩm, vận đơn…" autocomplete="off"></label>'+
 '<div id="total"></div></div><nav aria-label="Lọc theo trạng thái"></nav>'+
 '<p id="scope"></p><div id="list"></div><footer><button id="more" hidden>Tải thêm đơn</button></footer></section>'+
 '</main><dialog aria-labelledby="title"></dialog>';
 const dlg=find('dialog'),status=find('#status'),work=find('#work');
 function closePhoto(){
  const view=find('.large-photo');
  if(view){view.close();view.replaceChildren();view.remove()}
 }
 function enlarge(src,title){
  closePhoto();
  const view=document.createElement('dialog');
  view.className='large-photo';view.setAttribute('aria-label',title);
  view.innerHTML='<header><b></b><button type="button" autofocus>'+icon('close')+' Đóng ảnh</button></header><img referrerpolicy="no-referrer" alt="">';
  view.querySelector('b').textContent=title;
  const img=view.querySelector('img');img.alt=title;img.src=src;
  view.querySelector('button').onclick=closePhoto;
  view.oncancel=e=>{e.preventDefault();closePhoto()};
  view.onclick=e=>{if(e.target===view)closePhoto()};
  root.append(view);view.showModal()
 }
 function productClick(e){
  const btn=e.target.closest('button.product-picture');
  if(!btn)return false;
  e.preventDefault();e.stopPropagation();
  const img=btn.querySelector('img');
  if(!pending&&img&&imageOK(img.src))enlarge(img.src,img.alt);
  return true
 }
 dlg.addEventListener('click',productClick);
 root.addEventListener('error',e=>{
  const btn=e.target.closest?.('button.product-picture');
  if(!btn)return;
  if(btn.closest('.samples'))btn.remove();else btn.outerHTML=blank
 },true);
 function show(text='',tone=''){
  status.className=tone;
  status.textContent=text;
 }
 async function call(op,payload){
  const proof=await ticket(true);
  if(disposed||!proof)throw Error('session');
  controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),90000);
  try{
   const res=await fetch(endpoint,{method:'POST',credentials:'omit',cache:'no-store',referrerPolicy:'no-referrer',redirect:'error',
      headers:{'content-type':'application/json'},body:JSON.stringify({...payload,op,proof}),signal:controller.signal});
   const body=await res.json();
   if(disposed||!res.ok||body.error)throw Error(body.error||'service');
   return body
  }finally{clearTimeout(timer)}
 }
 function busy(b){
  pending=b;
  find('main').inert=b;
  find('main').setAttribute('aria-busy',String(b));
  if(dlg.open)dlg.inert=b
 }
 function clear(){
  closePhoto();
  clearTimeout(expire);cleanupPrint?.();cleanupPrint=null;prepared=null;
  dlg.inert=false;
  if(dlg.open)dlg.close();
  dlg.replaceChildren()
 }
 function revoke(){
  clear();open=null;data.clear();selected.clear();all=[];work.hidden=true;
  find('#spxSettings').replaceChildren();
  find('#list').replaceChildren();find('#query').value='';find('#time').textContent='';show()
 }
 window.addEventListener('pagehide',()=>{disposed=true;controller?.abort();revoke()},{once:true});
 window.addEventListener('pageshow',ev=>{if(ev.persisted&&disposed)location.reload()});
 dlg.oncancel=e=>{e.preventDefault();if(!pending)clear()};
 function error(e,where=status){
  if(disposed)return;
  if(['session','forbidden'].includes(e.message)){
   revoke();where=status
  }
  if(where===status)show(reason(e),'warn');
  else where.textContent=reason(e)
 }
 async function queue(next=1,notice=''){
  if(pending||disposed)return;
  busy(true);
  show(next===1?'Đang cập nhật đơn hàng…':'Đang tải thêm đơn…');
  try{
   const result=await call('queue',{page:next});
   if(!Array.isArray(result.rows)||result.page!==next)throw Error('service');
   if(next===1)data.clear();
   for(const row of result.rows)if(row.id&&row.customer)data.set(row.id,row);
   all=groups(data.values());open=null;selected.clear();
   page=next;more=result.more;limited=result.limited;
   find('#time').textContent=vn(result.now);
   work.hidden=false;
   show(notice,notice?'good':'');
   render()
  }catch(e){
   if(next===1)revoke();
   error(e);
   if(notice&&!disposed&&!['session','forbidden'].includes(e.message))show(notice+' '+reason(e),'warn')
  }finally{busy(false)}
 }
 function rowHTML(r,index){
  const sku=orderNumbers(r).join(', ');
  const main='<span class="meta"><b>'+esc(sku)+'</b>'+pill(r.state)+'<small>'+(r.kind==='stack'?'Keep Stack':'Giao ngay')+' · '+esc(vn(r.created))+'</small></span>'+
   '<ul>'+products(r.lines)+'</ul>'+(r.tracking?'<small>Vận đơn <b>'+esc(r.tracking)+'</b></small>':'')+
   (r.state==='sent'&&tokenOK(r.parcelBinding)?'<button type="button" class="sent-picture" data-row="'+index+'">'+icon('picture')+' Xem ảnh kiện</button>':'');
  return r.state==='ready'?'<div class="item selectable"><input type="checkbox" value="'+esc(r.id)+'" aria-label="Chọn '+esc(sku)+'" '+(selected.has(r.id)?'checked':'')+'><div>'+main+'</div></div>':'<div class="item locked"><div>'+main+'</div></div>'
 }
 function groupHTML(g,index){
  const count=g.ready.length,readyOrders=uniqueOrders(g.ready),expanded=g.id===open;
  const numbers=[...new Set(g.rows.flatMap(orderNumbers))];
  const summary=Object.keys(stateNames).filter(s=>g.counts[s]).map(s=>pill(s,g.counts[s].size)).join('');
  const label=g.label?esc(g.label)+'<small>Khách #'+esc(g.id)+'</small>':'Khách #'+esc(g.id);
  const previews=!expanded?samples(g.rows.filter(r=>matches(r,tab))):'';
  return '<article data-index="'+index+'"'+(expanded?' class="expanded"':'')+'>'+
   '<div class="summary"><button class="toggle" aria-expanded="'+expanded+'">'+icon('down')+
    '<span class="customer"><strong>'+label+'</strong><small>'+numbers.length+' đơn · '+g.n+' món</small></span>'+
    '<span class="orders">'+esc(numbers.slice(0,4).join(', '))+(numbers.length>4?' +'+(numbers.length-4):'')+'</span>'+
    '<span class="states">'+summary+'</span></button>'+
    (previews?'<div class="samples">'+previews+'</div>':'')+
    (count&&!expanded?'<button class="pack primary">'+icon('truck')+' '+(readyOrders===1?'Soạn kiện':'Gộp '+readyOrders+' đơn')+'</button>':'')+
   '</div>'+(expanded?'<section class="details">'+(count?'<div class="selection"><label><input type="checkbox" id="everything">Chọn tất cả ('+readyOrders+' đơn sẵn sàng)</label><button class="primary preview"></button><p id="autoStack" hidden>Đơn giao ngay sẽ tự gộp các món Keep Stack đã thanh toán và đủ điều kiện tại kho. Kiểm tra đủ món ở bước soạn kiện.</p></div>':'')+
   '<p class="error" role="alert"></p>'+g.rows.map(rowHTML).join('')+'</section>':'')+'</article>'
 }
 function selection(){
  const checkbox=find('#everything');
  if(!checkbox)return;
  const ready=all.find(g=>g.id===open).ready;
  checkbox.checked=selected.size===ready.length;
  checkbox.indeterminate=selected.size>0&&!checkbox.checked;
  const b=find('.preview');
  b.disabled=!selected.size;
  find('#autoStack').hidden=!ready.some(r=>r.kind==='ship'&&selected.has(r.id));
  b.textContent=selected.size?'Soạn 1 kiện · '+uniqueOrders(ready.filter(r=>selected.has(r.id)))+' đơn':'Soạn kiện'
 }
 function render(){
  const keys=searchKey(find('#query').value).split(/\s+/);
  const found=all.filter(g=>keys.every(key=>g.search.includes(key)));
  const filtered=k=>found.filter(g=>g.rows.some(r=>matches(r,k)));
  const visible=filtered(tab);
  find('nav').innerHTML=Object.entries(filters).map(([k,label])=>'<button data-tab="'+k+'" aria-pressed="'+(tab===k)+'">'+label+' <b>'+filtered(k).length+'</b></button>').join('');
  find('#total').textContent=visible.length+' khách · '+visible.reduce((n,g)=>n+uniqueOrders(g.rows),0)+' đơn';
  find('#scope').textContent=(limited?'Danh sách Sapo chưa đầy đủ. ':'')+(more?'Tải thêm để xem các đơn cũ. ':'')+'Bộ lọc chọn khách. Mở từng dòng để xem tất cả đơn đã tải của khách đó.';
  find('#more').hidden=!more;
  find('#list').innerHTML=visible.map(g=>groupHTML(g,g.index)).join('')||
   '<div class="empty">'+icon('box')+'<b>'+(all.length?'Không có khách phù hợp':'Chưa có đơn hàng')+'</b>'+(all.length?'<button class="reset">Bỏ bộ lọc</button>':'')+'</div>';
  selection()
 }
 function reset(){open=null;selected.clear();render()}
 find('#refresh').onclick=()=>queue();
 find('#query').oninput=reset;
 find('#more').onclick=()=>queue(page+1);
 find('nav').onclick=e=>{
  const b=e.target.closest('[data-tab]');
  if(!b)return;
  tab=b.dataset.tab;reset();find('[aria-pressed="true"]').focus({preventScroll:true})
 };
 const list=find('#list');
 list.onchange=e=>{
  const b=e.target;
  find('.details .error').textContent='';
  if(b.id==='everything'){
   for(const el of root.querySelectorAll('.item input')){
    el.checked=b.checked;
    if(b.checked)selected.add(el.value);else selected.delete(el.value)
   }
  }else if(b.checked)selected.add(b.value);else selected.delete(b.value);
  selection()
 };
 list.onclick=e=>{
  if(productClick(e)||pending)return;
  const b=e.target.closest('button');
  if(!b){
   const item=e.target.closest('.item.selectable');
   if(item&&!e.target.closest('input'))item.querySelector('input').click();
   return
  }
  if(b.classList.contains('reset')){find('#query').value='';tab='all';reset();return}
  const index=b.closest('article').dataset.index,g=all[index];
  if(b.classList.contains('sent-picture'))return sentPhoto(g.rows[Number(b.dataset.row)]);
  if(b.classList.contains('preview'))return preview(g);
  selected.clear();
  open=open===g.id?null:g.id;
  if(b.classList.contains('pack'))for(const r of g.ready)selected.add(r.id);
  render();
  const toggle=find('article[data-index="'+index+'"] .toggle');
  toggle.focus({preventScroll:true});toggle.scrollIntoView({block:'nearest'});
  if(selected.size)preview(g)
 };
 async function sentPhoto(row){
  if(pending||row?.state!=='sent'||!tokenOK(row.parcelBinding))return;
  const note=find('.details .error');
  busy(true);note.textContent='Đang tải ảnh kiện…';
  try{
   const result=await call('parcelPhoto',{binding:row.parcelBinding});
   if(!photoOK(result.photo)||!tokenOK(result.revision))throw Error('photo');
   note.textContent='';enlarge('data:image/jpeg;base64,'+result.photo,'Ảnh kiện · '+(row.tracking||orderNumbers(row).join(', ')))
  }catch(e){error(e,note);note.scrollIntoView({block:'nearest'})}
  finally{busy(false)}
 }
 async function preview(g){
  const ids=g.ready.filter(r=>selected.has(r.id)).map(r=>r.id);
  if(!ids.length||ids.length!==selected.size||pending)return;
  const note=find('.details .error');
  if(ids.length>40){note.textContent='Mỗi kiện chọn tối đa 40 dòng. Hãy bỏ bớt đơn để tiếp tục.';note.scrollIntoView({block:'nearest'});return}
  busy(true);note.textContent='Đang kiểm tra hàng, thanh toán và địa chỉ…';
  note.scrollIntoView({block:'nearest'});
  try{
   const result=await call('preview',{ids});
   if(!result.recipient||!result.binding||!Array.isArray(result.lines)||!Array.isArray(result.orders))throw Error('service');
   note.textContent='';
   prepared={...result,ids};
   showPackage()
  }catch(e){
   error(e,note);
   note.scrollIntoView({block:'nearest'})
  }finally{busy(false)}
 }
 function parcelCamera(validate){
  const panel=find('#parcel-camera');
  let draft='',saved='',revision=tokenOK(prepared.parcelPhoto)?prepared.parcelPhoto:'';
  const plan=prepared;
  const alive=()=>!disposed&&prepared===plan&&panel.isConnected;
  panel.innerHTML='<div class="spread"><h3>Ảnh kiện hàng</h3><small id="photo-state"></small></div>'+
   '<p>Ảnh nội bộ, lưu 30 ngày sau bàn giao. Chụp kiện trước khi dán phiếu để tránh lộ địa chỉ.</p>'+
   '<div class="photo-bar"><button type="button" id="view-parcel" hidden>'+icon('picture')+' Xem ảnh kiện</button>'+
   '<button type="button" id="shoot-parcel">'+icon('camera')+' Chụp kiện</button>'+
   '<button type="button" id="pick-parcel">'+icon('picture')+' Chọn ảnh</button></div>'+
   '<input type="file" hidden id="parcel-capture" capture="environment" accept="image/*" aria-label="Camera chụp kiện">'+
   '<input type="file" hidden id="parcel-file" accept="image/jpeg,image/png,image/webp,image/heic,image/heif,image/avif" aria-label="Chọn ảnh kiện">'+
   '<button type="button" id="parcel-thumb" hidden aria-label="Phóng to ảnh kiện"><img alt="Ảnh kiện"><span>Phóng to</span></button>'+
   '<div id="photo-draft" hidden><label class="check" id="replace-photo" hidden><input type="checkbox">Tôi đồng ý thay ảnh đã lưu bằng ảnh mới.</label>'+
   '<div class="photo-bar"><button type="button" id="save-parcel" class="primary"></button><button type="button" id="discard-photo">Bỏ ảnh vừa chọn</button></div></div>'+
   '<p role="status" id="photo-status"></p>';
  const state=find('#photo-state'),notice=find('#photo-status'),thumb=find('#parcel-thumb'),img=thumb.querySelector('img'),
   save=find('#save-parcel'),replace=find('#replace-photo input'),view=find('#view-parcel');
  function renderPhoto(){
   const image=draft||saved;
   if(image)img.src='data:image/jpeg;base64,'+image;else img.removeAttribute('src');
   thumb.hidden=!image;view.hidden=!revision||!!image;
   state.textContent=draft?'Chưa lưu':revision?'Đã lưu':'Không bắt buộc';
   state.className=draft?'draft':revision?'saved':'';
   find('#photo-draft').hidden=!draft;
   find('#replace-photo').hidden=!revision;
   replace.checked=false;save.disabled=!!revision;
   save.textContent=revision?'Thay ảnh đã lưu':'Lưu ảnh kiện';
   for(const key of ['#checkTracking','#release','#doRelease']){
    const button=find(key);if(button)button.disabled=!!draft
   }
   if(draft&&find('#checkRelease')){
    find('#checkRelease').hidden=true;
    find('#release').hidden=!!find('#tracking').value.trim()||find('#handed').checked
   }
   validate()
  }
  function message(text='',bad=false){
   notice.className=bad?'warn':'';notice.textContent=text
  }
  async function task(description,fn){
   if(pending||!alive())return;
   busy(true);message(description);
   try{await fn()}
   catch(e){
    if(!alive())return;
    if(['forbidden','session'].includes(e.message)){error(e);return}
    if(e.message==='expired'){clear();error(e);return}
    message(reason(e),true);notice.scrollIntoView({block:'nearest'})
   }finally{busy(false)}
  }
  for(const [button,source] of [['#shoot-parcel','#parcel-capture'],['#pick-parcel','#parcel-file']]){
   const input=find(source);
   find(button).onclick=()=>input.click();
   input.onchange=()=>{
    const file=input.files[0];input.value='';
    if(file)task('Đang xử lý ảnh…',async()=>{
     const encoded=await jpeg(file);if(!alive())return;
     draft=encoded;renderPhoto();message('Kiểm tra đúng kiện và không lộ thông tin riêng trước khi lưu.');
     find('#photo-draft').scrollIntoView({block:'nearest'})
    })
   }
  }
  thumb.onclick=()=>{if(!pending&&alive()&&(draft||saved))enlarge(img.src,'Ảnh kiện · '+plan.orders.join(', '))};
  view.onclick=()=>task('Đang tải ảnh…',async()=>{
   const result=await call('parcelPhoto',{binding:plan.binding});if(!alive())return;
   if(!photoOK(result.photo)||!tokenOK(result.revision))throw Error('photo');
   saved=result.photo;revision=plan.parcelPhoto=result.revision;renderPhoto();message('');
   enlarge(img.src,'Ảnh kiện · '+plan.orders.join(', '))
  });
  replace.onchange=()=>{save.disabled=!!revision&&!replace.checked};
  find('#discard-photo').onclick=()=>{draft='';renderPhoto();message('')};
  save.onclick=()=>{
   if(!draft||save.disabled||(revision&&!replace.checked))return;
   task('Đang lưu ảnh…',async()=>{
    const result=await call('saveParcelPhoto',{binding:plan.binding,revision,photo:draft,confirm:'saveParcelPhoto'});
    if(!alive())return;
    if(result.saved!==true||!tokenOK(result.revision))throw Error('service');
    saved=draft;draft='';revision=plan.parcelPhoto=result.revision;renderPhoto();
    message('Ảnh đã gắn với phiếu soạn này.')
   })
  };
  renderPhoto()
 }
 function showPackage(){
  const {recipient:r,orders,lines,sapoUrl,anchor,extraCount,includedStack,tracking:existing,carrier:company}=prepared;
  const hasShip=prepared.ids.some(id=>data.get(id)?.kind==='ship');
  const link=typeof sapoUrl==='string'&&/^https:\/\/scmgroup\.mysapo\.net\/admin\/orders\/[0-9]+(?:#scm-ship-spx)?$/.test(sapoUrl)?sapoUrl:'';
  const packing='<b>'+esc(orders.join(', '))+'</b><ul>'+products(lines)+'</ul>';
  const destination='<b>'+esc(r.name)+' · '+esc(r.phone)+'</b><p>'+esc(r.address)+'</p>';
  dlg.innerHTML='<header><h2 id="title">Soạn 1 kiện</h2><button id="close" aria-label="Đóng" autofocus>'+icon('close')+'</button></header>'+
   '<div class="pad"><div class="spread"><h3>'+orders.length+' đơn · '+qty(lines)+' món</h3><button id="print">'+icon('print')+' In phiếu soạn</button></div>'+
   (hasShip&&extraCount?'<div class="bundled">Đã tự gộp <b>'+esc(extraCount)+' món Keep Stack</b> · '+esc((includedStack||[]).join(', '))+'</div>':'')+
   '<div class="packing">'+packing+'</div>'+
   '<div class="address">'+destination+'<button id="copy">'+icon('copy')+' Chép thông tin nhận hàng</button></div>'+
   '<p class="lease">'+(existing?'Đã giữ kiện có vận đơn trong 48 giờ.':'Giữ kiện '+Math.max(1,Math.ceil((prepared.remaining||900)/60))+' phút. Đóng phiếu vẫn giữ kiện.')+' Chọn lại đúng các đơn để mở phiếu. Nếu đã có mã, không tạo thêm vận đơn.</p>'+
   (existing?'<div class="bundled"><b>Sapo đã có vận đơn '+esc(existing)+'</b>. Kiểm tra mã này trên kiện trước khi bàn giao.</div>':
   '<h3>1. Tạo một vận đơn cho cả kiện</h3>'+
   '<p>'+(anchor?'Dùng đơn '+esc(anchor)+'. ':'')+'Đối chiếu người nhận trên Sapo với phiếu này. Nếu sai, dừng và kiểm tra lại. Nhập cân nặng cả kiện, đặt thu hộ 0đ. Kiểm tra mã giảm và cước cuối trước khi xác nhận. Nếu đã có vận đơn, chuyển sang bước 2.</p>'+
   (link?'<div id="spxRates"><label for="spx-channel">Kênh vận chuyển</label><select id="spx-channel"><option value="sapo">SPX qua Sapo Express</option><option value="direct">SPX trực tiếp · Tài khoản shop</option></select>'+
   '<small id="spx-advice" role="status"></small></div><a class="action" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" href="'+esc(link)+'">'+icon('truck')+' Tạo vận đơn trên Sapo ↗</a><p><button id="checkTracking">'+icon('refresh')+' Lấy mã vận đơn từ Sapo</button></p><p id="lookup" role="status">Sau khi Sapo cấp mã, bấm lấy mã để giữ kiện đến khi bàn giao cho hãng.</p>':'<p>Kiện chỉ lấy một phần đơn gốc. Hãy dùng vận đơn riêng cho đúng các món trên phiếu.</p>'))+
   '<section id="parcel-camera"></section>'+
   '<h3>'+(existing?'':'2. ')+'Ghi nhận bàn giao tại SCM</h3><p>Chỉ ghi nhận khi đã bàn giao cho hãng. Mã này được lưu cho toàn bộ kiện trên SCM.</p>'+
   '<div class="fields"><label>Đơn vị vận chuyển<input id="carrier" value="'+esc(company||'SPX Express')+'" maxlength="60" autocomplete="off"></label>'+
   '<label>Mã vận đơn<input id="tracking" value="'+esc(existing||'')+'" '+(existing?'readonly ':'')+'placeholder="Quét hoặc nhập mã" maxlength="50" autocomplete="off" autocapitalize="characters" spellcheck="false"></label></div>'+
   '<label class="check"><input id="handed" type="checkbox">Tôi đã giao đủ '+qty(lines)+' món trong một kiện cho hãng vận chuyển.</label>'+
   '<p class="error" role="alert"></p><button class="primary" id="send" disabled>'+icon('ok')+' Xác nhận đã gửi</button>'+
   (existing?'':'<button id="release">Bỏ giữ kiện</button><div id="checkRelease" hidden><p>Chỉ bỏ giữ nếu chưa tạo vận đơn. Các đơn sẽ được mở cho nhân viên khác soạn hàng. Ảnh gắn với phiếu soạn, bỏ giữ kiện sẽ gỡ ảnh.</p><div class="spread"><button id="cancelRelease">Quay lại</button><button id="doRelease">Chưa tạo vận đơn, bỏ giữ</button></div></div>')+
   '</div>';
  find('#close').onclick=clear;
  if(!existing&&link){
   const channel=find('#spx-channel'),openLink=find('a.action');
   const update=()=>{
    const direct=channel.value==='direct';
    openLink.href=link.split('#')[0]+(direct?'#scm-ship-spx-direct':'#scm-ship-spx');
    find('#spx-advice').textContent=direct?'Dùng tài khoản SPX đã kết nối trong Sapo. Mã riêng trên app SPX có thể không áp dụng tại đây.':'Dùng bảng cước của Sapo Express. Trợ lý so sánh mã đủ điều kiện trên phiếu Sapo nếu có.'
   };
   channel.onchange=update;update()
  }
  if(!existing){
   const check=find('#checkRelease'),button=find('#release');
   button.onclick=()=>{
    if(pending)return;
    check.hidden=false;button.hidden=true;find('#cancelRelease').focus();check.scrollIntoView({block:'nearest'})
   };
   find('#cancelRelease').onclick=()=>{button.hidden=false;check.hidden=true;button.focus()};
   find('#doRelease').onclick=release;
   const action=find('a.action');
   if(action)find('#checkTracking').onclick=async()=>{
    if(pending||!prepared)return;
    busy(true);
    try{
     const fresh=await call('preview',{ids:prepared.ids});
     if(fresh.binding!==prepared.binding)throw Error('changed');
     if(!fresh.tracking){find('#lookup').textContent='Sapo chưa trả về mã. Nếu đã đặt vận chuyển, kiểm tra lại sau hoặc nhập mã bên dưới.';return}
     const ids=prepared.ids;clear();prepared={...fresh,ids};showPackage()
    }catch(e){if(!disposed)error(e,find('#lookup'))}
    finally{busy(false)}
   };
   if(action)action.onclick=()=>{
    action.hidden=true;check.hidden=true;button.hidden=!!tracking.value.trim()||handed.checked;
    const p=document.createElement('p');p.className='lease';p.textContent='Dùng mã do Sapo cấp ở bước 2. Nếu gặp lỗi sau khi đặt vận chuyển, báo quản lý. Không tạo thêm vận đơn.';
    action.after(p)
   }
  }
  find('#copy').onclick=async e=>{
   const b=e.currentTarget;
   try{await navigator.clipboard.writeText([r.name,r.phone,r.address].join('\n'));b.textContent='Đã chép'}
   catch{b.textContent='Hãy chọn và chép thủ công'}
  };
  find('#print').onclick=()=>printSlip(destination,'<b>'+esc(orders.join(', '))+'</b><ul>'+products(lines,false)+'</ul>');
  const carrier=find('#carrier'),tracking=find('#tracking'),handed=find('#handed');
  function validate(){
   find('#send').disabled=!!find('#photo-draft:not([hidden])')||!handed.checked||carrier.value.trim().length<2||!/^[A-Za-z0-9][A-Za-z0-9-]{3,49}$/.test(tracking.value.trim())
  }
  for(const input of [carrier,tracking,handed])input.oninput=()=>{
   if(input!==handed)handed.checked=false;
   if(!existing){
    find('#checkRelease').hidden=true;
    find('#release').hidden=!!tracking.value.trim()||handed.checked
   }
   validate()
  };
  find('#send').onclick=send;
  parcelCamera(validate);
  dlg.showModal();dlg.scrollTop=0;
  function hideStale(){
   if(pending){expire=setTimeout(hideStale,3000);return}
   clear();show(reason(Error('expired')),'warn');status.scrollIntoView({block:'center'})
  }
  expire=setTimeout(hideStale,Math.min(900,prepared.remaining||900)*1000)
 }
 function printSlip(destination,packing){
  // Print the selected parcel only, never nearby customers or the rest of the shop.
  cleanupPrint?.();
  const frame=document.createElement('iframe');
  frame.setAttribute('title','Phiếu soạn hàng');
  frame.style.cssText='position:fixed;left:-9999px;top:0;height:1px;width:1px;border:none';
  root.append(frame);
  const w=frame.contentWindow,d=w.document;
  const style=d.createElement('style');
  style.textContent='body{font:14px/1.45 Arial,sans-serif;overflow-wrap:anywhere}li{break-inside:avoid;margin:10px 0}ul{list-style:"□  ";padding-left:18px}h1{font-size:19px}';
  d.head.append(style);d.title='SCM • Phiếu soạn hàng';
  d.body.innerHTML='<h1>SCM Hobby Store · Phiếu soạn hàng</h1>'+destination+'<hr>'+packing+'<hr><b>1 kiện · '+qty(prepared.lines)+' món · Thu hộ 0đ</b>';
  const remove=()=>frame.remove();
  cleanupPrint=remove;w.onafterprint=remove;
  try{w.print()}catch{remove();find('dialog .error').textContent='Trình duyệt không hỗ trợ in phiếu.'}
 }
 async function release(){
  if(!prepared||pending||prepared.tracking||find('#tracking').value.trim()||find('#handed').checked)return;
  const {binding,ids}=prepared;
  busy(true);
  let released=false;
  try{
   const result=await call('release',{confirm:'release',binding,ids});
   if(result.saved!==true)throw Error('service');
   released=true;clear()
  }catch(e){
   if(!disposed){clear();error(e);status.scrollIntoView({block:'center'})}
  }finally{busy(false)}
  if(released&&!disposed){await queue(1,'Đã bỏ giữ kiện.');status.scrollIntoView({block:'center'})}
 }
 async function send(){
  if(!prepared||pending||find('#send').disabled||!find('#handed').checked)return;
  const {binding,ids}=prepared;
  const carrier=find('#carrier').value.trim(),tracking=find('#tracking').value.trim();
  const note=find('dialog .error');
  busy(true);note.textContent='Đang ghi nhận vận đơn…';
  let notice='';
  try{
   const result=await call('send',{confirm:'send',binding,ids,carrier,tracking});
   if(result.saved!==true)throw Error('service');
   notice='Đã ghi nhận vận đơn '+(result.tracking||tracking)+' cho '+prepared.orders.length+' đơn tại SCM.';
   clear()
  }catch(e){
   if(!disposed){
    if(['ship_tracking','wrong_tracking','invalid'].includes(e.message)){
     error(e,note);find('#handed').checked=false;find('#send').disabled=true
    }else{
     clear();error(e);
     if(!Object.hasOwn(errors,e.message)||e.message==='service')
      show('Chưa rõ kết quả ghi nhận. Hãy cập nhật và tìm mã '+tracking+' trước khi thử lại. Không tạo thêm vận đơn.','warn');
     status.scrollIntoView({block:'center'})
    }
   }
  }finally{busy(false)}
  if(notice&&!disposed){
   await queue(1,notice);
   status.scrollIntoView({block:'center'})
  }
 }
 await queue()
}
