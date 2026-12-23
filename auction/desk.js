// SCM. Everything on this page is fetched again from the verified owner endpoint.
// Customer proofs are transient, never sent in URLs or written to storage.
const endpoint='https://scm-ai-manager.onrender.com/scm/auction/desk';
const css=__SCM_CSS__;
const esc=s=>String(s??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const cash=n=>Number(n).toLocaleString('vi-VN')+'₫';
const date=t=>t?new Date(t*1000).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',dateStyle:'short',timeStyle:'medium'}):'Chưa đặt';
const closing=i=>date(i.throughDay?i.stop-1:i.stop);
const vn=t=>t?new Date((t+25200)*1000).toISOString().slice(0,16):'';
const stamp=s=>s?Date.parse(s+':00+07:00')/1000:null;
const jpeg='data:image/jpeg;base64,';
const states={testing:'Đang thử cọc',finished:'Đã kết thúc',draft:'Bản nháp',archived:'Lưu trữ',preview:'Đang giới thiệu',expired:'Hết giới thiệu',open:'Đang đấu',upcoming:'Sắp mở',won:'Có người thắng',empty:'Không có giá',cancelled:'Đã hủy',pending:'Chờ duyệt',approved:'Chờ chuyển tiền',rejected:'Đã từ chối',sent:'Đã chuyển',revoked:'Khách đã hủy',held:'Đang giữ',applied:'Đã khấu trừ',returned:'Đã hoàn ví',created:'Đã tạo',waiting:'Đang chờ',review:'Cần đối soát',paid:'Đã thanh toán',unpaid:'Chờ thanh toán'};
const errors={session:'Phiên đăng nhập đã hết. Hãy đăng nhập lại bằng tài khoản quản lý.',forbidden:'Tài khoản này không có quyền quản lý.',storage:'Chưa kết nối được ổ lưu trữ.',invalid:'Kiểm tra lại thông tin vừa nhập.',offline:'Chưa thể nhận giá. Cần xác minh thanh toán QR và bật thu cọc trước.',missing:'Không tìm thấy dữ liệu. Hãy tải lại trang.',changed:'Dữ liệu đã thay đổi. Hãy cập nhật lại trước khi tiếp tục.',locked:'Hãy ẩn bản giới thiệu trước khi sửa. Phiên đã lên lịch được khóa nội dung.',photo:'Ảnh không hợp lệ. Hãy chọn ảnh JPG, PNG hoặc WebP khác.',duplicate_photo:'Đã có ảnh này. Mỗi ảnh chỉ cần tải một lần.',photo_required:'Thêm ít nhất một ảnh trước khi đăng.',disk:'Ổ lưu ảnh sắp đầy. Hãy kiểm tra dung lượng trên máy chủ.',time:'Kiểm tra giờ mở và giờ chốt. Giờ chốt phải sau giờ mở và chưa trôi qua.',minimum:'Phiên thu cọc hiện cần giá khởi điểm từ 1.000.000₫.',duplicate:'Thao tác hoặc mã giao dịch đã được ghi nhận. Hãy cập nhật lại.',slow:'Thao tác quá nhanh. Hãy đợi một phút rồi thử lại.',variant:'Kiểm tra mã SKU, tồn kho và giá bán trên Sapo.',invalid_product:'Nhập mã sản phẩm Sapo bằng số.',not_published:'Sản phẩm thanh toán chưa hiển thị trên Sapo.',already_used:'Sản phẩm này đã dùng để thanh toán phiên khác.',payment_started:'Khách đã bắt đầu thanh toán.',hold_setup:'Sản phẩm cọc trên Sapo chưa sẵn sàng.',shipping:'Kiểm tra cấu hình sản phẩm cọc trên Sapo.',service:'Chưa xác nhận được kết quả. Hãy kiểm tra lại danh sách trước khi thực hiện lại.'};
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
  for(const [edge,q] of [[1600,.88],[1440,.81],[1280,.75],[1024,.72],[800,.65]]){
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
   if(result&&result.length*3/4<=560*1024)return result
  }
  throw Error('photo_bytes')
 }finally{
  if(canvas){canvas.width=0;canvas.height=0}
  if(image)image.removeAttribute('src');
  if(url)URL.revokeObjectURL(url)
 }
}

export async function mount(host,ticket,showPrivateQR){
 if(window.self!==window.top)throw Error('session');
 const root=host.attachShadow({mode:'open'});
 const $=selector=>root.querySelector(selector);
 root.innerHTML=`<style></style><section aria-label="Quản lý đấu giá"><main tabindex="-1"><p>Đang tải danh sách phiên…</p></main><div id="notice" role="status" hidden></div><dialog aria-labelledby="question"></dialog></section>`;
 $('style').textContent=css;
 const main=$('main'),dialog=$('dialog'),notice=$('#notice');
 let data,tab=new URLSearchParams(location.search).get('muc')==='thanh-toan'?'dues':'lots',filter='',search='',current=null,photos=[],busy=false,dirty=false,expired=false;
 Object.assign(errors,{
  photo_format:'Định dạng ảnh chưa được hỗ trợ. Hãy chọn JPG, PNG hoặc WebP.',
  photo_read:'Không đọc được dữ liệu ảnh. Hãy tải ảnh gốc về thiết bị rồi chọn lại.',
  photo_size:'Ảnh vượt quá 20 MB. Hãy chọn bản nhỏ hơn.',
  photo_heic:'Trình duyệt chưa đọc được ảnh HEIC này. Hãy xuất ảnh sang JPEG rồi chọn lại.',
  photo_decode:'Trình duyệt không mở được ảnh này. Hãy thử bản gốc hoặc xuất lại dưới dạng JPEG.',
  photo_dimensions:'Ảnh quá nhỏ hoặc quá dài. Sau khi thu gọn, mỗi cạnh cần ít nhất 32 px.',
  photo_bytes:'Không nén được ảnh trong giới hạn lưu. Hãy chọn bản có độ phân giải thấp hơn.',
  photo_total:'Tổng dung lượng quá lớn. Hãy lưu từng nhóm ảnh nhỏ hơn.',
  photo_count:'Mỗi phiên chỉ nhận tối đa 4 ảnh.',
  cart:'Giỏ đang có sản phẩm hoặc ghi chú. SCM giữ nguyên giỏ. Hãy dùng giỏ trống của đúng tài khoản quản lý.',
  cashier:'Giỏ chưa khớp mã thử hoặc số tiền 20.000₫. Dừng trước khi chuyển tiền và kiểm tra giỏ hàng.',
  pending:'Đã có giao dịch cần kiểm tra. Bấm Cập nhật để xem trạng thái trước khi tiếp tục.',
  deadline:'Hết thời gian thử QR. Nếu đã chuyển khoản, hãy đối chiếu trong Sapo và đừng chuyển lại.'
 });
 let pending=null,timer,seq=0;
 function tell(message,bad=false){
  clearTimeout(timer);notice.hidden=false;notice.className=bad?'bad':'';
  notice.textContent=message;timer=setTimeout(()=>notice.hidden=true,bad?9500:4500)
 }
 function fail(e){
  const key=e.message,text=errors[key]||errors.service;
  if(['session','forbidden'].includes(key)){
   expired=true;seq++;data=current=pending=null;photos=[];dirty=false;
   dialog.close();dialog.replaceChildren();
   main.innerHTML=`<div class="panel empty"><h2>${esc(text)}</h2><a class="button" href="/dau-gia?quan-tri=1">Tải lại</a></div>`
  }else tell(text,true)
 }
 async function api(op,args={},write=false){
  const proof=await ticket(write);
  if(expired||!proof)throw Error('session');
  const stop=new AbortController(),timeout=setTimeout(()=>stop.abort(),35000);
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
  dialog.innerHTML=`<h2 id="question">${esc(title)}</h2><p class="lines">${esc(text)}</p><form method="dialog">${field}<div class="bar right"><button value="no" formnovalidate type="button" id="no">Quay lại</button><button class="${kind||'primary'}" value="yes" type="submit">${esc(button)}</button></div></form>`;
  $('#no').onclick=()=>dialog.close('no');dialog.returnValue='no';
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
  seq++;main.innerHTML=html;
  if(host.getBoundingClientRect().top<0)host.scrollIntoView({block:'start'})
 }
 function noItems(title,text='',action=''){
  return `<div class="empty">${illustration}<h2>${esc(title)}</h2>${text?'<p>'+esc(text)+'</p>':''}${action}</div>`
 }
 function showTabs(){
  const n=data.withdrawals.filter(w=>['pending','approved'].includes(w.status)).length;
  const d=data.items.filter(i=>i.status==='won'&&!i.paid).length+data.review.length;
  return '<nav aria-label="Mục quản lý">'+[['lots','Phiên đấu giá',0],['dues','Thanh toán',d],['withdraw','Rút tiền',n]].map(([key,t,n])=>`<button type="button" data-act="tab" data-id="${key}" aria-pressed="${key===tab}">${t}${n?' <span>'+n+'</span>':''}</button>`).join('')+'</nav>'
 }
 function list(){
  current=null;photos=[];dirty=false;
  const notice=data.live?'':`<div class="info">${icon('lock')}<div><b>Chưa bật thu cọc.</b> Bạn có thể lưu nháp và đăng giới thiệu. Khách chưa thể trả giá.</div></div>`;
  page(head('Quản lý đấu giá',btn('refresh','Cập nhật','','','refresh')+add(),true)+showTabs()+notice+'<div id="pane"></div>');
  if(tab==='dues')return paymentList();
  if(tab==='withdraw')return withdrawals();
  $('#pane').innerHTML=`<section class="panel">${data.items.length?`<div class="tools"><label class="search">${icon('search')}<input type="search" aria-label="Tìm phiên" placeholder="Tìm theo tên thẻ hoặc mã phiên" value="${esc(search)}" id="search"></label><select id="status" aria-label="Trạng thái phiên">${['','draft','preview','upcoming','open','won','empty','cancelled','expired','archived'].map(s=>`<option value="${s}" ${s===filter?'selected':''}>${s?states[s]:'Tất cả trạng thái'}</option>`).join('')}</select></div>`:''}<div id="results"></div></section>`;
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
 function rows(){
  const norm=v=>String(v).toLowerCase().normalize('NFD').replace(/\p{Diacritic}/gu,'').replaceAll('đ','d');
  const results=data.items.filter(i=>(filter?i.status===filter:i.phase!=='archived')&&norm(i.title+' '+i.id).includes(norm(search.trim())));
  const here=++seq;
  if(!results.length){
   $('#results').innerHTML=filter||search?noItems('Không có phiên phù hợp','',btn('reset','Bỏ bộ lọc')):noItems('Tạo phiên đấu giá đầu tiên','Thêm ảnh thẻ, đặt giá khởi điểm và bước giá. Bạn có thể chọn giờ mở sau.',btn('add','Thêm thẻ đấu giá','primary','','add'));
   return
  }
  $('#results').innerHTML=results.map((i,k)=>`<button type="button" class="row" data-act="detail" data-id="${esc(i.id)}"><span class="thumb" id="thumb${k}">${icon('card')}</span><span class="name"><b>${esc(i.title)}</b><small>${esc(i.id)}</small></span>${badge(i.pilot?(i.status==='open'?'testing':i.status==='empty'?'finished':i.status):i.status)}<span><small>${i.pilot?'Cọc mỗi người':i.bids?'Giá cao nhất':'Khởi điểm'}</small><b>${cash(i.pilot?data.hold:i.price)}</b></span><span><small>${i.status==='upcoming'?'Giờ mở':'Giờ chốt'}</small>${i.status==='upcoming'?date(i.start):closing(i)}</span>${icon('next')}</button>`).join('');
  (async()=>{
   for(const [k,item] of results.slice(0,24).entries()){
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

 function editor(i={}){
  if(!i.id){current=null;photos=[]}
  dirty=false;
  const money=(name,title,n,max)=>`<label>${title} (₫)<input name="${name}" type="number" inputmode="numeric" required min="1" step="1" max="${max}" placeholder="Nhập số tiền" value="${n||''}"><small id="hint-${name}"></small></label>`;
  const datetime=(name,label)=>`<label>${label}<input name="${name}" type="datetime-local" value="${vn(i[name])}"></label>`;
  page(head(i.id?'Sửa bản nháp':'Tạo phiên đấu giá')+`<form id="editor" autocomplete="off">
   <div class="columns"><div class="stack">
    <section class="panel pad stack"><h2>Thông tin thẻ</h2>
     <label>Tên sản phẩm<input name="title" maxlength="155" required placeholder="Tên cầu thủ, bộ thẻ, năm phát hành…" value="${esc(i.title)}"></label>
     <label>Mô tả <small>(tùy chọn)</small><textarea name="description" maxlength="2400" rows="4" placeholder="Tình trạng, số seri, điểm grading và lưu ý cho người mua">${esc(i.description)}</textarea></label>
     <div><h3>Ảnh sản phẩm</h3><p class="muted">Tối đa 4 ảnh JPG, PNG hoặc WebP, mỗi ảnh tối đa 20 MB. Ảnh đầu tiên là ảnh bìa.</p></div>
     <div id="photos"></div><label id="drop">${icon('upload')}<b>Chọn ảnh hoặc kéo thả vào đây</b><input aria-label="Tải ảnh sản phẩm" type="file" accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.jfif,.png,.webp,.heic,.heif,.avif" multiple id="files"></label>
     <div id="check-pictures" hidden>${btn('checkPhotos','Kiểm tra ảnh','','','check')}</div>
     <div id="photo-status" class="note lines" role="status" hidden></div>
    </section>
   </div>
   <aside class="stack"><section class="panel pad stack"><h2>Giá và thời gian</h2>
    <div class="pair">${money('opening','Giá khởi điểm',i.opening,1000000000)}${money('step','Bước giá',i.step,100000000)}</div>
    <div><h3>Lịch dự kiến</h3><p class="muted">Giờ Việt Nam (GMT+7). Có thể để trống và bổ sung sau.</p></div>
    ${datetime('start','Bắt đầu')}${datetime('stop','Kết thúc')}
    <div class="note"><b>Tiền cọc · ${cash(data.hold)}/người/phiên</b><p>Chỉ áp dụng khi mở nhận giá. Lưu nháp và đăng giới thiệu đều không thu cọc.</p></div>
    <button class="primary" type="submit">${icon('check')}Lưu nháp</button>
    <small>Chỉ bạn thấy bản nháp. Sau khi lưu, bạn có thể kiểm tra và đăng giới thiệu cho khách.</small>
   </section></aside></div></form>`);
  const f=$('#editor');
  f.onsubmit=e=>{e.preventDefault();run(()=>save(f,i))};
  const hint=()=>{for(const name of ['opening','step']){
   const n=f.elements[name].valueAsNumber;$('#hint-'+name).textContent=n>0?cash(n):''
  }};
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
  const res=await change('save',{id:i.id,rev:i.rev,title:d.get('title').trim(),description:d.get('description').trim(),start,stop,
    opening:Number(d.get('opening')),step:Number(d.get('step')),photos:photos.map(p=>p.value)});
  dirty=false;
  page('<div class="panel pad">Đã lưu nháp. Đang mở bản xem trước… '+btn('list','Danh sách phiên','link')+'</div>');
  await details(res.id);
  tell('Đã lưu nháp. Thẻ chưa hiển thị cho khách.')
 }
 const opLabel={openPilot:'Mở phiên thử công khai',preview:'Đăng giới thiệu',publish:'Mở nhận giá',hide:'Ẩn để chỉnh sửa',restore:'Khôi phục',archive:'Lưu trữ',cancel:'Hủy phiên',invoice:'Gắn sản phẩm thanh toán',save:'Lưu nháp',approved:'Duyệt yêu cầu',rejected:'Từ chối',sent:'Xác nhận đã chuyển'};
 function actions(i){
  const action=(op,cls='',disabled=false)=>btn(op,opLabel[op],cls,i.id,'',disabled);
  const can=!!(data.live&&i.photos.length&&i.start&&i.stop&&i.opening>=data.minimum&&i.start>current.now);
  switch(i.phase){
   case 'archived':return action('restore','primary');
   case 'draft':return btn('edit','Chỉnh sửa')+action('preview','primary',!i.photos.length||i.stop&&i.stop<=current.now)+action('publish','',!can)+action('archive','link')+(i.photos.length&&data.live?
     btn('rehearse','Thử 2 phút · Không thu tiền','',i.id)+btn('practiceQR','Thử 2 phút · Cọc thật 20.000₫','',i.id)+
     btn('dayOwner','Thử đến hết hôm nay · Chỉ quản trị','',i.id)+btn('dayPublic','Thử đến hết hôm nay · Công khai','',i.id):'');
   case 'preview':return action('hide')+action('publish','primary',!can);
   case 'listed':return ['upcoming','open'].includes(i.status)?action('cancel','danger'):''
  }
  return ''
 }
 function paySummary(i){
  return `<div class="panel pad stack"><div class="bar between"><h2>Người thắng</h2>${badge(i.paid?'paid':'unpaid')}</div>
   <div class="bar">${who(i.leader)}</div><div class="stats">${stat('Giá thắng',cash(i.price))}${stat('Đã trừ cọc',cash(data.hold))}${stat('Còn phải trả',cash(i.paid?0:i.due))}</div>
   ${i.paid?'':i.variant?'<p>Đã liên kết Sapo. Hệ thống đang chờ xác minh giao dịch.</p>':`<p>Trên Sapo, tạo sản phẩm một phiên bản giá ${cash(i.due)} với SKU <b>SCMA-WIN-${esc(i.id.toUpperCase())}</b>. Gắn mã sản phẩm để người thắng thanh toán phần còn lại.</p><div>${btn('invoice',opLabel.invoice,'primary',i.id,'',!data.live)}</div>`}
  </div>`
 }
 async function details(id){
  const d=await api('detail',{id});
  const i=d.item;
  const pics=[];
  for(const value of i.photos)pics.push({value,src:await getPhoto(i,value)});
  current=d;photos=pics;dirty=false;
  const publicNow=['preview','open','upcoming'].includes(i.status);
  const note=i.phase==='draft'?(!i.photos.length?'Thêm ảnh để đăng giới thiệu.':i.stop&&i.stop<=d.now?'Cập nhật giờ chốt trước khi đăng.':'Bản nháp riêng tư. Đăng giới thiệu để khách xem thẻ trước.') : i.status==='preview'?'Khách đã xem được thẻ. Phiên giới thiệu không tự mở nhận giá theo giờ dự kiến.':i.status==='expired'?'Đã ẩn khỏi trang khách. Chọn Ẩn để chỉnh sửa nếu muốn đổi lịch.':'';
  const box=(title,content)=>`<section class="panel"><h2 class="pad">${title}</h2>${content}</section>`;
  page(head('Chi tiết phiên',btn('refresh','Cập nhật','','','refresh'))+`<div class="stack">
  <article class="panel pad detail">
  <div class="gallery">${pics.length?`<img class="mainphoto" alt="${esc(i.title)}" src="${pics[0].src}"><div class="bar">${pics.length<2?'':pics.map((p,k)=>`<button type="button" data-act="zoom" data-id="${k}"><img src="${p.src}" alt="Xem ảnh ${k+1}"></button>`).join('')}</div>`:i.image?`<img class="mainphoto" alt="${esc(i.title)}" src="${esc(i.image)}">`:illustration}</div>
  <div class="stack summary"><div class="bar">${badge(i.pilot?(i.status==='open'?'testing':i.status==='empty'?'finished':i.status):i.status)}<small>${esc(i.id)}</small></div>
  <h2>${esc(i.title)}</h2>${i.description?`<p class="lines">${esc(i.description)}</p>`:''}
  <div class="stats">${i.pilot?'':stat('Giá khởi điểm',cash(i.opening))+stat('Bước giá',cash(i.step))}${stat('Cọc mỗi người',cash(i.deposit??data.hold))}</div>
  <div class="stats">${stat('Bắt đầu · giờ VN',date(i.start))}${stat('Kết thúc · giờ VN',closing(i))}</div>
  ${i.phase==='listed'?`<div class="stats">${i.pilot?'':stat('Giá cao nhất',i.bids?cash(i.price):'Chưa có')+stat('Lượt trả giá',i.bids)}${stat('Người tham gia',i.participants)}</div>`:''}
  ${note?`<p class="note">${esc(note)}</p>`:''}
  <div class="bar">${actions(i)}${publicNow?'<a href="/dau-gia" target="_blank" rel="noopener" class="back">'+icon('eye')+'Xem trang khách</a>':''}</div>
  ${['draft','preview'].includes(i.phase)?`<small>${data.live?'':'Chưa bật thu cọc. '}Để mở nhận giá cần có ảnh, giờ bắt đầu trong tương lai, giờ kết thúc và giá khởi điểm từ ${cash(data.minimum)} theo cấu hình hiện tại.</small>`:''}
  </div></article>
  ${i.status==='won'?paySummary(i):''}
  ${i.phase==='listed'?box('Lịch sử trả giá',grid(['Lượt','Khách hàng','Giá trả','Thời gian'],d.bids.map(b=>[b.n,who(b.cid),cash(b.price),date(b.at)])))+
   box('Cọc theo người tham gia',grid(['Khách hàng','Nguồn','Tiền cọc','Trạng thái'],d.holds.map(h=>[who(h.cid),h.source==='wallet'?'Ví SCM':'QR Sapo',cash(data.hold),badge(h.status)])))+
   box('Giao dịch Sapo',grid(['Đơn','Khách hàng','Nội dung','Số tiền','Trạng thái'],d.orders.map(o=>[esc(o.oid||'Chưa liên kết'),who(o.cid),o.kind==='deposit'?'Cọc':'Giá còn lại',cash(o.amount),paymentBadge(o.status)]))):''}
  ${d.history.length?`<details class="panel"><summary>Nhật ký quản lý</summary>${grid(['Thao tác','Thời gian'],d.history.map(h=>[esc(opLabel[h.action]||h.action),date(h.at)]))}</details>`:''}
  </div>`)
 }

 function qrPanel(){
  return `<div class="panel pad stack">
    <div class="bar between"><h2>Đối chiếu QR Sapo</h2>${badge(data.live?'open':'draft').replace('Bản nháp','Chưa thu cọc').replace('Đang đấu','Đã bật thu cọc')}</div>
    <p class="muted">Kiểm tra biên nhận của một đơn web đã thanh toán. Để trống để tìm giao dịch QR gần đây. Việc kiểm tra không tạo đơn hoặc cộng tiền vào ví.</p>
    <div class="bar"><input id="order-number" placeholder="Mã đơn hoặc ID Sapo" aria-label="Mã đơn hoặc ID Sapo" maxlength="25" style="max-width:320px">${btn('qrCheck','Kiểm tra QR','primary','','search')}</div>
    <div id="qr-result" class="note" role="status" hidden></div></div>
    <section class="panel pad stack" id="trial-panel" aria-live="polite">${trialPanel()}</section>`
 }
 function trialPanel(){
  const q=data.qrTest, s=q?.status;
  if(data.live){
   const test=data.items.find(i=>i.pilot);
   const privateStatus=data.privateQR;
   const active=privateStatus&&privateStatus.expires>data.now&&['created','waiting'].includes(privateStatus.status);
   const check=!showPrivateQR?'':!privateStatus||active?
    '<div class="bar">'+btn('privateQR',active?'Xem lại QR riêng':'Kiểm tra QR riêng 20.000₫')+'</div>':
    '<p>Đơn kiểm tra riêng · '+paymentBadge(privateStatus.status)+'</p>';
   return '<h2>Ví SCM và cọc đấu giá</h2><p>Khách đăng nhập và nạp ví qua trang thanh toán QR của Sapo khi thiếu số dư. Mỗi người tự cọc 20.000₫ từ ví một lần cho mỗi phiên. Nạp ví chưa phải là đặt cọc.</p>'+
    check+
    (test?`<p>${test.status==='open'?'Phiên thử kết thúc lúc '+date(test.stop)+' (giờ Việt Nam).':'Phiên thử đã kết thúc.'} Toàn bộ cọc được hoàn về ví SCM khi chốt phiên.</p><div class="bar">${btn('detail','Chi tiết phiên thử','',test.id)}${back}</div>`:
     data.items.some(i=>['open','upcoming'].includes(i.status))?'':
     '<p>Thử công khai một lần trong 30 phút. Không bán thẻ. Mọi người có thể cọc thật và nhận lại vào ví khi hết giờ.</p><div>'+btn('openPilot','Mở phiên thử công khai','primary')+'</div>')
  }
  const title='<h2>Thử cọc qua QR Sapo</h2>';
  const label={
   ready:'Đã chuẩn bị sản phẩm. Chỉ tiếp tục khi chưa đặt đơn. Giữ nguyên ghi chú và chọn Chuyển khoản QR tự động.',
   waiting:'Đã thấy đơn Sapo. Đang chờ biên nhận ngân hàng. Không tạo thêm đơn.',
   starting:'Đang chuẩn bị sản phẩm cọc trên Sapo…',
   verified:'Đã xác nhận giao dịch thử 20.000₫ từ Sapo. Không ghi tiền vào ví. Thu cọc cho khách vẫn đang tắt.',
   review:'Cần đối chiếu đơn thử trong Sapo. Không chuyển khoản lần nữa.',
   expired:q?.rechecking?'Đã hết 5 phút. Hệ thống vẫn kiểm tra các giao dịch đã thanh toán đúng hạn trong 30 phút tiếp theo. Không chuyển tiền lần nữa.':'Đã hết hạn. Nếu đã đặt đơn hoặc chuyển tiền, hãy kiểm tra trong Sapo. Không chuyển tiền lần nữa.',
   failed:'Chưa chuẩn bị được sản phẩm. Kiểm tra trạng thái sản phẩm cọc trong Sapo.'
  }[s];
  let html=title+(label?`<p><b>${esc(label)}</b></p>`:'');
  if(['ready','starting','waiting'].includes(s)){
   const until=new Date(q.expires*1000).toLocaleTimeString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'});
   return html+`<p>Hạn thử ${esc(until)} (giờ Việt Nam). Quay lại mục Thanh toán để xem kết quả.</p><div class="bar">${s==='ready'?btn('qrResume','Tiếp tục đến Sapo','primary'):''}${btn('refresh','Cập nhật kết quả')}</div>`
  }
  if(q?.cleanup)return html+'<p>Đang đưa sản phẩm về trạng thái ẩn. Nếu thông báo kéo dài, hãy kiểm tra trên Sapo.</p>';
  if(s==='review'||s==='verified'||q?.rechecking)return html;
  if(!data.retailVerified)return html+'<p>Hãy kiểm tra một đơn đã thanh toán qua QR ở trên trước khi thử.</p>';
  return html+`<p>Đã đối chiếu được đơn web. Bạn có thể thử đúng luồng cọc bằng một giao dịch thật với giỏ trống. Chỉ tài khoản quản lý được bắt đầu.</p>
   <div class="bar">${btn('testQr','Thử QR 20.000₫','primary','','card')}<span class="muted">Không mở phiên hoặc cộng ví.</span></div>`
 }
 async function trialCart(){
  const r=await fetch('/cart.js',{cache:'no-store',credentials:'same-origin',redirect:'error'});
  if(!r.ok)throw Error('cashier');
  return r.json()
 }
 const emptyCart=c=>c.item_count===0&&!c.items?.length&&!c.note;
 async function trialCheckout(start){
  if(start){
   if(!emptyCart(await trialCart()))throw Error('cart');
   if(!await ask('Thử QR 20.000₫?','Sản phẩm cọc có thể xuất hiện trên website với tồn kho 1 trong 5 phút. SCM sẽ thêm sản phẩm vào giỏ và mở trang thanh toán Sapo.\n\nBạn tự đặt đơn và quét QR để chuyển 20.000₫ thật vào tài khoản nhận của cửa hàng. Đơn có thể tính vào doanh thu. Khoản thử không cộng ví và không tự hoàn về ngân hàng.','Bắt đầu thử'))return;
   if(!emptyCart(await trialCart()))throw Error('cart');
   await change('testQr',{amount:20000})
  }
  const began=performance.now();
  await refresh();
  const q=data.qrTest;
  if(!q||q.status!=='ready'||data.live)return;
  if(q.amount!==20000||q.variant!=='244307329'||!/^SCMT[A-F0-9]{24}$/.test(q.code))throw Error('cashier');
  const fresh=()=>{if(!(q.expires>data.now+(performance.now()-began)/1000+1))throw Error('deadline')};
  const valid=c=>c.item_count===1&&c.items?.length===1&&String(c.items[0].variant_id)===q.variant&&c.items[0].quantity===1&&Number(c.total_price)===q.amount&&Number(c.total_discount??0)===0;
  const write=async(path,props)=>{
   fresh();
   const r=await fetch(path,{method:'POST',credentials:'same-origin',redirect:'error',body:new URLSearchParams(props)});
   if(!r.ok)throw Error('cashier')
  };
  const c=await trialCart();
  if(emptyCart(c)){
   await write('/cart/add.js',{variantId:q.variant,quantity:'1'});
   const added=await trialCart();
   if(!valid(added)||added.note)throw Error('cashier');
   await write('/cart/update.js',{note:q.code})
  }else if(!valid(c)||c.note!==q.code)throw Error('cart');
  const actual=await trialCart();
  if(!valid(actual)||actual.note!==q.code)throw Error('cashier');
  fresh();
  location.assign('/checkout')
 }
 async function checkQR(){
  const out=$('#qr-result');out.hidden=false;out.textContent='Đang đọc giao dịch từ Sapo…';
  try{
   const d=await api('qrCheck',{number:$('#order-number').value.trim()},true);
   if(d.result!=='observed'){
    out.textContent=({not_found:'Chưa tìm thấy đơn này. Thử nhập ID số trên đường dẫn quản trị đơn Sapo.',not_paid_web:'Đơn chưa thanh toán, đã hủy hoặc không thuộc kênh website.',no_paid_web:'Chưa thấy đơn web đã thanh toán gần đây.',no_orders:'Chưa thấy đơn hàng để đối chiếu.'})[d.result]||'Chưa tìm thấy giao dịch QR thu tiền thành công, không bị hoàn hoặc hủy. Kiểm tra lại mã đơn trên Sapo.';
    return
   }
   const r=d.signals[0];
   if(d.status==='matched'&&!data.retailVerified){data.retailVerified=true;$('#trial-panel').innerHTML=trialPanel()}
   const fields=[['Biên nhận',r.receipt_id?'Có mã giao dịch':'Cần kiểm tra'],['Tổng tiền',r.matches_total&&r.vnd?'Khớp VND':'Cần kiểm tra'],['Thời điểm',r.matches_time?'Khớp đơn':'Cần kiểm tra'],['Liên kết khách',r.has_customer?'Có mã khách':'Thiếu mã khách']];
   fields.push(['Loại thanh toán',d.paymentType||'Chưa xác định'],['Biên nhận ngân hàng',r.reference_verified?'Đã đối chiếu':'Cần kiểm tra']);
   out.innerHTML=`<b>Đơn ${esc(d.order)} · ${d.status==='matched'?'Khớp giao dịch QR':'Cần kiểm tra thêm'}</b><div class="stats">${fields.map(row=>stat(...row)).join('')}</div><p>Đây là đối chiếu đơn bán hàng. Cọc đấu giá chỉ được ghi nhận cho đúng mã phiên và người tham gia.</p>`
  }catch(e){out.textContent='Chưa đọc được biên nhận từ Sapo. Hãy thử lại sau.';throw e}
 }
 function paymentList(){
  const wins=data.items.filter(i=>i.status==='won');
  const due=wins.filter(i=>!i.paid).reduce((total,i)=>total+i.due,0);
  const lot=i=>btn('detail',i.title,'link',i.id);
  $('#pane').innerHTML=`<div class="stack"><section class="panel">${wins.length?`<div class="bar between pad"><h2>Thanh toán sau đấu giá</h2><b>Chờ thu ${cash(due)}</b></div>${grid(['Phiên','Người thắng','Giá thắng','Sau trừ cọc','Trạng thái'],wins.map(i=>[lot(i),who(i.leader),cash(i.price),cash(i.due),badge(i.paid?'paid':'unpaid')]))}`:noItems('Chưa có phiên thắng','Khi chốt phiên, hệ thống sẽ trừ 20.000₫ tiền cọc vào giá thắng.')}</section>
   ${data.review.length?`<section class="panel"><h2 class="pad">Giao dịch cần đối soát</h2>${grid(['Phiên','Khách hàng','Đơn Sapo','Mã đối soát','Số tiền'],data.review.map(o=>[o.kind==='topup'?'Nạp ví':btn('detail',o.lot,'link',o.lot),who(o.cid),esc(o.oid||'—'),esc(o.code),cash(o.amount)]))}<p class="pad">Kiểm tra đơn và chứng từ trong Sapo. Hệ thống chưa tự ghi nhận các khoản này.</p></section>`:''}</div>`
  $('#pane .stack').insertAdjacentHTML('afterbegin',qrPanel())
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
 async function move(op,id){
  const i=current.item;
  if(id!==i.id)throw Error('changed');
  const text={
   preview:'Ảnh, mô tả và giá dự kiến sẽ hiển thị cho khách. Chưa nhận giá và chưa thu cọc.',
   hide:'Thẻ sẽ được ẩn khỏi trang khách và chuyển về bản nháp để bạn chỉnh sửa.',
   archive:'Bản nháp sẽ chuyển vào Lưu trữ. Bạn có thể khôi phục bằng bộ lọc trạng thái.',
   restore:'Đưa thẻ về danh sách bản nháp riêng tư.',
   publish:`Mở lúc ${date(i.start)}, chốt lúc ${date(i.stop)} (giờ Việt Nam).\nKhởi điểm ${cash(i.opening)}, bước ${cash(i.step)}.\nCọc ${cash(data.hold)} mỗi người. Nội dung và giá sẽ bị khóa.`,
   cancel:`Phiên có ${i.bids} lượt trả giá của ${i.participants} người tham gia. Tiền cọc đang giữ sẽ được hoàn vào ví SCM của từng người. Giao dịch đang chờ sẽ được đưa vào danh sách đối soát. Không thể mở lại phiên này.`,
   invoice:`Kiểm tra sản phẩm Sapo giá ${cash(i.due)}, SKU SCMA-WIN-${i.id.toUpperCase()}. Người thắng sẽ dùng sản phẩm này để thanh toán.`
  };
  const field=op==='invoice'?'<label>Mã sản phẩm Sapo<input id="reference" required inputmode="numeric" pattern="[1-9][0-9]{0,18}"></label>':'';
  const ok=await ask(opLabel[op]+'?',i.title+'\n\n'+text[op],opLabel[op],op==='cancel'?'danger':'',field);
  if(!ok)return;
  await change(op,{id,rev:i.rev,bids:i.bids,participants:i.participants,due:i.due,product:ok.value});
  await details(id);tell('Đã cập nhật phiên.')
 }
 async function doAction(action,id){
  if(action==='list'&&dirty&&!await ask('Rời bản nháp?','Thay đổi chưa lưu sẽ bị bỏ.','Bỏ thay đổi','danger'))return;
  switch(action){
   case 'privateQR':{
    if(!data.privateQR&&!await ask('Tạo một đơn cọc riêng 20.000₫?','Sapo sẽ nhận họ tên, email và số điện thoại từ hồ sơ SCM để tạo một đơn chờ thanh toán. Ví SCM được kích hoạt miễn phí nếu cần. Sapo có thể gửi email đơn hàng. Sản phẩm cọc có thể hiện trên web trong lúc tạo mã. Không mở phiên công khai, không thay đổi giỏ và không tự chuyển tiền. Nếu bạn quét và chuyển, tiền được hoàn về ví SCM khi hết 5 phút.','Tạo QR riêng'))return;
    const q=await change('privateQR',{amount:20000});
    data.privateQR=q;
    return showPrivateQR(q)
   }
   case 'dayOwner':case 'dayPublic':{
    const i=current.item,owner=action==='dayOwner';
    if(i.id!==id||i.phase!=='draft')throw Error('changed');
    const stop=(Math.floor((current.now+25200)/86400)+1)*86400-25200;
    const who=owner?'Mọi người đều xem được. Chỉ tài khoản quản trị này được thử cọc và trả giá.':'Mọi tài khoản đăng nhập đều được thử cọc và trả giá.';
    if(!await ask('Mở phiên thử đến hết hôm nay?',i.title+'\nMở ngay đến '+date(stop-1)+' (giờ Việt Nam). Khởi điểm 0₫, bước 10.000₫. Không bán sản phẩm.\n'+who+'\nCọc thật 20.000₫ một lần từ ví SCM. Có thể nạp ví qua QR Sapo. Khi chốt, hoàn toàn bộ cọc đã xác nhận vào ví SCM, kể cả người dẫn đầu.',owner?'Mở thử cho quản trị đến hết ngày':'Mở thử công khai đến hết ngày'))return;
    const saved=await change('exercise',{id,rev:i.rev,opening:0,step:10000,duration:'today',stop,audience:owner?'owner':'public',amount:20000});
    await refresh();return details(saved.id)
   }
   case 'rehearse':case 'practiceQR':{
    const i=current.item,amount=action==='practiceQR'?20000:0;
    if(i.id!==id||i.phase!=='draft')throw Error('changed');
    if(!await ask('Mở phiên thử công khai 2 phút?',i.title+'\nMở ngay từ 0₫, bước 10.000₫. Không chốt bán. Bản nháp gốc được giữ nguyên.\n'+(amount?'Mỗi người cọc thật 20.000₫ từ ví SCM. Có thể nạp ví qua QR Sapo. Hết giờ hoàn toàn bộ về ví SCM.':'Không thu tiền và không tạo đơn hàng.'),amount?'Mở thử có cọc thật':'Mở thử miễn phí'))return;
    const saved=await change('exercise',{id,rev:i.rev,opening:0,step:10000,duration:120,amount});
    await refresh();return details(saved.id)
   }
   case 'openPilot':{
    if(!await ask('Mở phiên thử công khai trong 30 phút?','Mọi tài khoản đã kích hoạt ví có thể cọc thật 20.000₫ bằng ví hoặc QR Sapo. Không bán thẻ và không nhận trả giá. Hoàn mọi khoản cọc đã xác nhận vào ví SCM khi hết giờ. Rút về ngân hàng cần gửi yêu cầu.','Mở phiên thử 30 phút'))return;
    const saved=await change('openPilot',{amount:20000,duration:1800});
    await refresh();return details(saved.id)
   }
   case 'qrCheck':return checkQR();
   case 'checkPhotos':return checkPhotos();
   case 'testQr':return trialCheckout(true);
   case 'qrResume':return trialCheckout(false);
   case 'add':return editor();
   case 'edit':return editor(current.item);
   case 'list':case 'refresh':
    if(action==='refresh'&&current)return details(current.item.id);
    if(action==='list'){tab='lots';filter='';search=''}
    return refresh();
   case 'tab':tab=id;return refresh();
   case 'reset':search=filter='';return list();
   case 'detail':return details(id);
   case 'cover':photos.unshift(...photos.splice(+id,1));dirty=true;return drawPhotos();
   case 'remove':photos.splice(+id,1);dirty=true;return drawPhotos();
   case 'zoom':$('.mainphoto').src=photos[+id].src;return;
   case 'customer':{
    const c=await api('customer',{customer:id},true);
    return ask('Khách #'+id,[c.last_name+' '+c.first_name,c.phone||'Chưa có số điện thoại',c.email||'Chưa có email'].join('\n'),'Đóng')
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
 const polling=setInterval(()=>{
  if(expired||!host.isConnected){clearInterval(polling);return}
  const panel=$('#trial-panel');
  if(!panel||document.hidden||busy||!(data?.qrTest?.cleanup||data?.qrTest?.rechecking))return;
  run(async()=>{
   const next=await api('overview');
   if(panel.isConnected&&JSON.stringify(next.qrTest)!==JSON.stringify(data.qrTest)){
    data=next;panel.innerHTML=trialPanel()
   }
  })
 },10000);
 document.addEventListener('visibilitychange',()=>{
  if(!document.hidden&&!expired&&!busy)api('overview',{},true).catch(e=>{
   if(['session','forbidden'].includes(e.message))fail(e)
  })
 });
 try{await refresh()}catch(e){fail(e);if(!expired)main.innerHTML='<div class="panel pad">'+btn('refresh','Thử tải lại')+'</div>'}
}
