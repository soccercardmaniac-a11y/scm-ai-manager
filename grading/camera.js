// The source and crop editor stay in memory. Only reviewed, re-encoded JPEG pairs leave the device.
import {detect,rectify,valid} from './crop.js';

const style=`
:host{display:block;color:#0b253e;font:15px/1.5 system-ui,sans-serif;overflow-wrap:anywhere;container-type:inline-size}
*{box-sizing:border-box} [hidden]{display:none!important}
article{background:white;border-radius:16px;border:1px solid #dae4ed;overflow:hidden}
header{background:linear-gradient(115deg,#0a233b,#0d415f);color:white;padding:17px clamp(13px,4cqw,26px)}
.title,.row,.actions,button,.line,footer,.label{display:flex;align-items:center;gap:9px}
h2,h3,p{margin:0}h2{font-size:20px;line-height:1.25;letter-spacing:-.4px}h3{font-size:17px;line-height:1.3}p{font-size:14px;color:#465e74}
.title>svg{color:#86f6ff}svg{flex:none}ol{display:flex;padding:0;list-style:none;margin:14px 0 0;gap:5px}
li{flex:1;font-size:13px;font-weight:550;color:#b4c9db;border-top:3px solid #446581;padding-top:6px}
li.active{border-color:#6be6ed;color:#fff}
main{padding:clamp(13px,4cqw,26px);display:grid;gap:14px;grid-template-columns:minmax(0,1fr)}
button,input{font:inherit;max-width:100%;min-width:0;border-radius:10px}
button{cursor:pointer;justify-content:center;padding:10px 14px;font-size:14px;line-height:1.3;font-weight:650;border:1px solid transparent;min-height:44px;letter-spacing:0;text-align:center;background:#095dc3;color:#fff;touch-action:manipulation}
button:hover:not(:disabled){filter:brightness(.94)}button:disabled{opacity:.48;cursor:default}
button.alt{background:#f2f6fb;color:#164569;border-color:#dbe5ef}button.light{background:#fff;color:#0958b9;border-color:#c9ddf7}
button.link{background:transparent;color:#0755a5;padding:7px 6px}button.invert{background:#113755}
:focus-visible{outline:3px solid #1cb8cc;outline-offset:2px}
input[type=text]{padding:11px 12px;background:white;border:1px solid #9cb1c3;color:#0b253e;font-weight:600;font-size:16px;text-transform:uppercase;flex:1}
input::placeholder{text-transform:none;font-weight:400}label{font-weight:650}form{display:grid;gap:8px}.search>div.row{margin-top:8px}
.line{justify-content:space-between;flex-wrap:wrap}.row>*{flex:1}.actions{flex-wrap:wrap}.actions .primary{flex:1 1 auto}
.copy{display:grid;gap:4px}.soft,.good,.warn,[role=alert]:not(:empty),[role=status]:not(:empty){background:#eff6fa;padding:12px 14px;border-radius:10px;font-size:14px;color:#254d69}
.good{background:#e7f8f4;color:#075c50}.warn,[role=alert]:not(:empty){color:#8a3900;background:#fff3de}
[role=alert]:not(:empty),[role=status]:not(:empty){margin:10px 0 0;font-weight:600}
.identity{display:flex;align-items:center;gap:14px;background:#f1f6fc;border-radius:12px;padding:13px}
.identity b{font-size:13px;letter-spacing:.6px;color:#0755a5}.identity strong{font-size:17px;line-height:1.35}.identity p{font-size:13px}
.score{margin-left:auto;flex:none;display:grid;text-align:center;border-left:1px solid #cadbea;padding-left:12px;font:700 25px/1.3 system-ui;color:#10365a}
.score small{font-size:12px}.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:clamp(8px,3cqw,18px)}
figure{margin:0;display:grid;align-content:start;gap:8px}.pair button{width:100%;gap:6px;padding:8px 5px}
.pair button.photo{position:relative;padding:0;cursor:zoom-in}.zoom{position:absolute;bottom:5px;right:5px;background:#0a233be6;color:white;border-radius:6px;font-size:11px;font-weight:600;padding:4px 7px}
.pair.expanded figure:has([aria-expanded=false]){display:none}.pair.expanded figure{grid-column:1/-1}.pair.expanded button.photo{height:auto;cursor:zoom-out}.pair.expanded .photo img{height:auto}
.pair.expanded .zoom{position:static;margin:7px auto}
figcaption{font-size:14px;font-weight:650;text-align:center}.photo{width:100%;height:clamp(135px,45cqw,320px);background:#f2f6fb;border-radius:11px;display:grid;place-items:center;overflow:hidden;color:#7492b2;border:1px dashed #aec5dc}
.photo:has(img){border:0;background:#eef2f6}.photo img{display:block;object-fit:contain;width:100%;height:100%;min-height:0;grid-area:1 / 1}
.label{align-items:start;font-weight:500;font-size:14px;cursor:pointer;padding:6px 0}.label input{width:20px;height:20px;accent-color:#0862c7;flex:none;margin:1px 0}
video{width:min(100%,410px);margin:auto;background:#102a42;max-height:44svh;border-radius:12px}
.bed{display:grid;place-items:center;position:relative;overflow:hidden;background:#14293c;padding:21px;border-radius:12px}
.frame{width:fit-content;max-width:100%;min-width:0;position:relative;line-height:0}
canvas{display:block;height:auto;width:auto;max-width:100%;max-height:min(50vh,540px);max-height:min(50svh,540px)}
.overlay{position:absolute;inset:0;touch-action:none}
.overlay svg{width:100%;height:100%;pointer-events:none}.knob{position:absolute;transform:translate(-50%,-50%);width:44px;height:44px;border:0;background:transparent;padding:0;touch-action:none;border-radius:50%}
.knob:after{content:'';width:17px;height:17px;border:3px solid white;background:#01a5bc;box-shadow:0 0 0 1px #04313d,0 2px 6px #062139;border-radius:50%}
.knob:active:after{background:#fff}.controls{display:flex;gap:5px;flex-wrap:wrap}.controls>*{flex:1 1 auto;padding:8px}
[aria-pressed=true]{box-shadow:inset 0 0 0 2px #1479c4}
@container (max-width:345px){.actions>*{flex:1}.actions .primary{flex:1 1 50%}button{padding:9px 10px}.pair button{font-size:13px}.pair svg{display:none}li{font-size:12px}.identity{padding:10px;gap:8px}.score{padding-left:8px}h2{font-size:18px}}
@container (min-width:620px){.search{display:flex;gap:10px;align-items:flex-end}.search form{flex:1}.search .row{margin-top:8px}.search>div button{white-space:nowrap}.search button{min-height:48px}.pair{max-width:610px;margin:auto;width:100%}.photo{height:325px}.bed{min-height:280px}}
`;
const icons={
 camera:'M3 6h4l2-3h6l2 3h4a1 1 0 0 1 1 1v13H2V7a1 1 0 0 1 1-1ZM16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
 scan:'M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5m-1-4h20M7 7h3v2H7zM14 7h3v2h-3zM7 15h3v2H7zm8 0v2h2',
 rotate:'M3 4v6h6M3.5 10a9 9 0 1 1 1 7',
 upload:'M3 16v5h18v-5M12 16V3m-6 6 6-6 6 6',
 file:'M3 4h18v16H3zM4 18l5-6 4 4 3-3 5 5M15 8h1v1h-1z',
 slab:'M6 2h12v20H6zM6 7h12M9 4.5h3m-3 6h6v8H9z'
};
const icon=(id,n=18)=>`<svg aria-hidden="true" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="${icons[id]}"/></svg>`;
function cert(raw,qr=false){
 let s=String(raw||'').trim();
 if(s.length>280)return '';
 if(qr&&/^https:\/\//i.test(s)){
  try{
   const u=new URL(s);
   if(!['https://scmhobbystore.com','https://www.scmhobbystore.com'].includes(u.origin)||u.username||u.password||
      !/^\/grading\/?$/.test(u.pathname)||u.hash||u.searchParams.getAll('cert').length!==1||
      [...u.searchParams.keys()].some(k=>k!=='cert'&&k!=='lang'))return '';
   s=u.searchParams.get('cert')
  }catch{return ''}
 }
 const m=/^#?\s*(SCGR|SGCR)?\s*(\d{1,10})$/.exec(s.toUpperCase());
 return m&&Number(m[2])&&(!qr||m[1])?(m[1]||'SCGR')+m[2]:''
}
function scaled(image,w,h,limit,turn=false){
 const c=document.createElement('canvas'),ratio=Math.min(1,limit/Math.max(w,h));
 c.width=Math.round((turn?h:w)*ratio);c.height=Math.round((turn?w:h)*ratio);
 const ctx=c.getContext('2d',{alpha:false});
 ctx.fillStyle='white';ctx.fillRect(0,0,c.width,c.height);ctx.imageSmoothingQuality='high';
 if(turn){ctx.translate(c.width,0);ctx.rotate(Math.PI/2)}
 ctx.drawImage(image,0,0,turn?c.height:c.width,turn?c.width:c.height);
 return c
}
async function decode(file){
 if(!file||file.size>32*1024*1024||!file.size||!(/^(?:image\/(?:jpe?g|pjpeg|png|webp|heif|heic|avif))$/i.test(file.type)||(!file.type&&/\.(jpe?g|png|webp|heif|heic|avif)$/i.test(file.name))))throw Error('input');
 const url=URL.createObjectURL(file),img=new Image();
 try{
  img.src=url;await img.decode();
  const w=img.naturalWidth,h=img.naturalHeight;
  if(w*h>65000000||Math.min(w,h)<220||Math.max(w,h)>Math.min(w,h)*5)throw Error('input');
  return scaled(img,w,h,2304)
 }catch{throw Error('input')}finally{URL.revokeObjectURL(url)}
}
function compress(src){
 let c=scaled(src,src.width,src.height,1600);
 for(let n=0;n<7;n++){
  for(const q of [.92,.84,.75,.65]){
   const url=c.toDataURL('image/jpeg',q);
   if(!url.startsWith('data:image/jpeg;base64,'))throw Error('input');
   const base=url.slice(23);
   if(base&&base.length<=240000){c.width=0;return base}
  }
  const old=c;
  c=scaled(c,c.width,c.height,Math.round(Math.max(c.width,c.height)*.82));
  old.width=0
 }
 throw Error('input')
}
export function mountCamera(host,{request,owner,en=false}){
 const root=host.shadowRoot||host.attachShadow({mode:'open'}),t=(vi,eng)=>en?eng:vi;
 const $=id=>root.getElementById(id),side=i=>i?t('Mặt sau','Back'):t('Mặt trước','Front');
 const msg={
  input:t('Chọn ảnh rõ nét, tối đa 32 MB. Nếu ảnh HEIC không mở được, hãy chọn ảnh JPEG.','Use a clear image up to 32 MB. Try a JPEG if HEIC cannot open.'),
  missing:t('Không tìm thấy mã đã công bố. Hãy kiểm tra lại tem slab.','No published grade found. Check the slab label.'),
  invalid:t('Nhập mã trên tem, ví dụ SCGR1131 hoặc 1131.','Enter a valid slab ID, such as SCGR1131 or 1131.'),
  session:t('Phiên đăng nhập đã hết. Đăng nhập lại để tiếp tục.','Session expired. Please sign in again.'),
  forbidden:t('Tài khoản chưa có quyền gửi ảnh Grading.','This account cannot submit photos.'),
  conflict:t('Dữ liệu vừa thay đổi. Hãy kiểm tra lại mã trước khi gửi.','The record changed. Check the ID again before sending.'),
  disk:t('Kho ảnh chưa sẵn sàng. Hãy báo cho chủ shop trước khi gửi lại.','Photo storage unavailable. Notify the owner before retrying.'),
  rate:t('Thao tác quá nhanh. Vui lòng đợi một phút rồi thử lại.','Please wait a minute before retrying.'),
  duplicate:t('Hai mặt đang dùng cùng một ảnh. Vui lòng chụp lại.','Both sides have the same image. Retake one.'),
  crop:t('Hãy kéo bốn góc ra ngoài viền slab hoặc chọn giữ ảnh gốc.','Move all four handles to the outer slab edge or use the original.'),
  service:t('Chưa nhận được phản hồi từ SCM. Hãy kiểm tra lại.','SCM could not confirm this request. Check again.')
 };
 const errorText=e=>msg[({invalid_code:'invalid',not_found:'missing',throttled:'rate',slow:'rate',photo:'input',capacity:'disk',photo_dimensions:'input',photo_bytes:'input',pending:'conflict',duplicate_photo:'duplicate'})[e?.message]||e?.message]||msg.service;
 let stopped=false,busy=false,job=null,pics=[null,null],stream=null,scanEpoch=0,scannerTimer;
 root.innerHTML=`<style>${style}</style><article lang="${en?'en':'vi'}"><header><div class="title">${icon('camera',25)}<h2>${t('Ảnh Grading','Grading photos')}</h2></div><ol><li>1 · ${t('Mã slab','Slab ID')}</li><li>2 · ${t('Chụp ảnh','Capture')}</li><li>3 · ${t('Kiểm tra','Review')}</li></ol></header><main></main></article><div role="status"></div><div role="alert"></div>`;
 const main=root.querySelector('main'),status=root.querySelector('[role=status]'),alert=root.querySelector('[role=alert]');
 function stopScan(){
  scanEpoch++;clearTimeout(scannerTimer);
  stream?.getTracks().forEach(track=>track.stop());stream=null;
  if($('video'))$('video').srcObject=null;
  if($('scanbox'))$('scanbox').hidden=true;
  if($('scan'))$('scan').disabled=false
 }
 function cleanup(){
  if(stopped)return;
  stopped=true;stopScan();pics=[];job=null;observer.disconnect();
  document.removeEventListener('visibilitychange',hidden);window.removeEventListener('pagehide',cleanup);root.replaceChildren()
 }
 function hidden(){if(document.hidden)stopScan()}
 const observer=new MutationObserver(()=>{if(!host.isConnected)cleanup();else if(stream&&!host.getClientRects().length)stopScan()});
 observer.observe(host.getRootNode(),{childList:true,subtree:true,attributes:true,attributeFilter:['hidden']});
 window.addEventListener('pagehide',cleanup,{once:true});document.addEventListener('visibilitychange',hidden);
 function warn(text){if(!stopped){alert.textContent=text;alert.scrollIntoView({block:'nearest'})}}
 function paint(step,html){
  if(stopped)return;
  stopScan();status.textContent=alert.textContent='';
  root.querySelectorAll('li').forEach((li,i)=>{li.classList.toggle('active',i<=step);if(i===step)li.setAttribute('aria-current','step');else li.removeAttribute('aria-current')});
  main.innerHTML=html;
  if(initialized)requestAnimationFrame(()=>{if(!stopped&&host.getBoundingClientRect().top<78)host.scrollIntoView({block:'start'})})
 }
 async function run(label,fn){
  if(stopped||busy)return;
  busy=true;main.inert=true;alert.textContent='';status.textContent=label;
  try{await fn()}catch(e){warn(errorText(e))}finally{busy=false;if(!stopped){main.inert=false;status.textContent=''}}
 }
 async function find(code,keep=false){
  if(busy)return;
  stopScan();if(!code)return warn(msg.invalid);
  await run(t('Đang tra cứu…','Looking up…'),async()=>{
   const data=await request('photo_card',{code});
   if(stopped)return;
   if(!data?.card||data.card.code!==code||!data.revision)throw Error('missing');
   if(!keep)pics=[null,null];
   job=data;confirmCard()
  })
 }
 async function reader(){
  let detector;
  try{if(window.BarcodeDetector)detector=new BarcodeDetector({formats:['qr_code']})}catch{}
  let decoder;
  return async src=>{
   if(detector){
    try{
     const codes=await detector.detect(src);
     if(codes.length)return codes.map(c=>c.rawValue)
    }catch{detector=null}
   }
   decoder=decoder||(await import('./qr-reader.js')).default;
   const w=src.videoWidth||src.width,h=src.videoHeight||src.height;if(!w||!h)return [];
   const c=scaled(src,w,h,src.videoWidth?750:1350),ctx=c.getContext('2d');
   const data=ctx.getImageData(0,0,c.width,c.height);
   c.width=0;
   const code=decoder(data.data,data.width,data.height,{inversionAttempts:'dontInvert'})?.data;
   return code?[code]:[]
  }
 }
 const qrHint=t('Chỉ quét một mã slab SCM. Nếu QR không chứa mã, nhập số trên tem.','Scan one SCM slab. If the QR has no ID, enter the printed number.');
 const pickId=codes=>{
  const ids=[...new Set(codes.map(x=>cert(x,true)).filter(Boolean))];
  return ids.length===1?ids[0]:''
 };
 async function fromFile(file){
  stopScan();
  let id;
  await run(t('Đang đọc QR…','Reading QR…'),async()=>{
   const c=await decode(file);
   try{id=pickId(await (await reader())(c))}catch{}
   c.width=0;if(!id)warn(qrHint)
  });
  if(id&&!stopped){$('code').value=id;await find(id)}
 }
 async function scan(){
  if(stream||busy||!$('scanbox').hidden)return;
  const epoch=++scanEpoch;
  const current=()=>!stopped&&epoch===scanEpoch&&!document.hidden&&host.isConnected&&host.getClientRects().length>0;
  const video=$('video');$('scanbox').hidden=false;$('scan').disabled=true;alert.textContent='';
  try{
   const detector=await reader();if(!current())return;
   const media=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'},width:{ideal:960},height:{ideal:720}},audio:false});
   if(!current()){media.getTracks().forEach(track=>track.stop());if(epoch===scanEpoch)stopScan();return}
   stream=media;video.srcObject=media;await video.play();
   const read=async()=>{
    if(!current()){if(epoch===scanEpoch)stopScan();return}
    if(!host.getClientRects().length)return stopScan();
    try{
     const codes=await detector(video);if(!current())return;
     const id=pickId(codes);
     if(id){$('code').value=id;return find(id)}
     if(codes.length)$('hint').textContent=qrHint
    }catch{if(current())failed();return}
    scannerTimer=setTimeout(read,350)
   };
   function failed(){stopScan();warn(t('Không đọc được QR. Hãy nhập mã bằng tay.','QR not readable. Enter the ID manually.'))}
   if(current())read()
  }catch{if(current()){stopScan();warn(t('Không mở được camera. Hãy nhập mã trên tem.','Cannot open the camera. Enter the printed ID.'))}}
 }
 function search(){
  job=null;pics=[null,null];
  const qr=!!(navigator.mediaDevices?.getUserMedia);
  paint(0,`<div class="search"><form><label for="code">${t('Mã trên tem slab','Slab ID')}</label><div class="row"><input id="code" type="text" maxlength="28" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="SCGR1131" enterkeyhint="search"><button id="find" style="flex:none" type="submit">${t('Tra cứu','Look up')}</button></div></form>
    <div class="row">${qr?`<button class="alt" id="scan">${icon('scan')}${t('Quét QR','Scan QR')}</button>`:''}<button class="alt" id="scanfile">${icon('file')}${t('Ảnh QR','QR photo')}</button></div><input type="file" id="qrfile" accept="image/*" hidden></div>
    <p>${qr?t('Có thể nhập riêng số 1131. QR phải chứa mã slab SCM.','You can enter just 1131. The QR must contain an SCM ID.'):t('Nhập phần số, ví dụ 1131. Trình duyệt này chưa hỗ trợ quét QR trực tiếp.','Enter the digits, e.g. 1131. Live QR scanning is unavailable in this browser.')}</p>
    <div class="copy" id="scanbox" hidden><video id="video" muted autoplay playsinline></video><p id="hint">${t('Đưa mã QR vào giữa khung.','Center the QR code.')}</p><button id="close" class="alt">${t('Tắt camera','Close camera')}</button></div>`);
  main.querySelector('form').onsubmit=e=>{e.preventDefault();find(cert($('code').value))};
  if(qr)$('scan').onclick=scan;
  $('scanfile').onclick=()=>{stopScan();$('qrfile').click()};
  $('qrfile').onchange=()=>{const f=$('qrfile').files[0];$('qrfile').value='';if(f)fromFile(f)};
  $('close').onclick=stopScan
 }
 const identity='<div class="identity"><div class="copy"><b id="cid"></b><strong id="player"></strong><p id="series"></p></div><div class="score"><span id="grade"></span><small id="rating"></small></div></div>';
 function fill(){
  const c=job.card;
  for(const id of ['player','grade','rating'])$(id).textContent=c[id]||'';
  $('cid').textContent=c.code;$('series').textContent=[c.series,c.insert].filter(Boolean).join(' · ')
 }
 function confirmCard(){
  paint(0,identity+(job.pending?`<p class="warn">${t('Mã này đã có ảnh chờ duyệt. Không cần gửi lại.','Photos for this ID are awaiting review. No need to resubmit.')}</p>`:`
  <p>${t('Đối chiếu mã, tên và điểm với tem trước khi chụp.','Check the ID, name and grade against the label before photographing.')}</p>
  ${job.published?`<p class="soft">${t('Ảnh mới chỉ thay ảnh đang hiển thị sau khi được duyệt.','New photos replace the current ones only after approval.')}</p>`:''}
  <button id="confirm">${t('Đúng thẻ này','Confirm card')}</button>`)+`<button class="link" id="change">${t('Tra mã khác','Look up another ID')}</button>`);
  fill();$('change').onclick=search;if($('confirm'))$('confirm').onclick=capture
 }
 function photo(i,edit){
  const saved=pics[i];
  const caption=side(i);
  const thumbnail=saved?`<img alt="${caption}" src="data:image/jpeg;base64,${saved.jpeg}">`:icon('slab',55);
  return `<figure><figcaption>${caption}</figcaption>
  ${edit?`<div class="photo">${thumbnail}</div>`:`<button class="photo" id="zoom${i}" aria-expanded="false">${thumbnail}<span class="zoom">${t('Phóng to','Enlarge')}</span></button>`}
  ${edit?`${saved?`<button class="light" id="edit${i}">${t('Chỉnh viền','Adjust crop')}</button>`:''}
  <button id="take${i}" class="${saved?'alt':''}">${icon('camera')}${saved?t('Chụp lại','Retake'):t('Chụp ảnh','Capture')}</button>
  <button id="choose${i}" class="link">${t('Chọn ảnh','Gallery')}</button>
  <input type="file" hidden aria-label="${caption}" accept="image/*" capture="environment" id="camera${i}">
  <input type="file" hidden aria-label="${caption}" accept="image/jpeg,image/png,image/webp,image/heic,image/heif,image/avif" id="file${i}">`:''}</figure>`
 }
 function capture(){
  paint(1,identity+`<p>${t('Đặt slab trên nền tối, phẳng. Chụp vuông góc, đủ bốn góc và tem. Tránh lóa, không để lộ thông tin khách.','Use a flat, dark background. Shoot straight down, keeping the label and all corners in view. Avoid glare and personal details.')}</p>
  <div class="pair">${photo(0,true)}${photo(1,true)}</div>
  <button id="review" ${pics.every(Boolean)?'':'disabled'}>${t('Kiểm tra hai mặt','Review both sides')}</button>
  <button id="new" class="link">${t('Đổi mã slab','Change slab ID')}</button>`);fill();
  for(let i=0;i<2;i++){
   if($('edit'+i))$('edit'+i).onclick=()=>editor(i,{...pics[i],points:pics[i].points.map(p=>[...p])});
   for(const [button,id] of [['take','camera'],['choose','file']]){
    const input=$(id+i);$(button+i).onclick=()=>input.click();
    input.onchange=()=>{
     const file=input.files[0];input.value='';if(!file)return;
     run(t('Đang tìm viền slab…','Locating slab edges…'),async()=>{
      const canvas=await decode(file);
      if(!stopped)editor(i,bounds(canvas))
     })
    }
   }
  }
  $('review').onclick=review;
  $('new').onclick=()=>{
   if(!pics.some(Boolean))return search();
   paint(1,`<p class="warn">${t('Đổi mã sẽ bỏ ảnh chưa gửi.','Changing the slab ID will discard unsent photos.')}</p>
    <div class="row"><button id="keep">${t('Giữ ảnh','Keep photos')}</button><button id="discard" class="alt">${t('Bỏ ảnh','Discard')}</button></div>`);
   $('keep').onclick=capture;$('discard').onclick=search
  }
 }
 function bounds(canvas){
  let points;
  try{points=detect(canvas)}catch{}
  const found=valid(points);
  return {canvas,points:found?points:[[.045,.045],[.955,.045],[.955,.955],[.045,.955]],found,crop:found}
 }
 function editor(i,draft){
  const {canvas,points,found}=draft;
  let preview=false;
  paint(1,`<div class="line"><h3>${side(i)} · ${job.card.code}</h3><button class="link" id="cancel">${t('Hủy','Cancel')}</button></div>
   <p id="why"></p>
   <div class="bed"><div class="frame" id="frame">
    <div class="overlay" id="overlay">
     <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
      <path id="shade" fill="#001328" fill-opacity=".58" fill-rule="evenodd"/>
      <polygon id="quad" stroke="#11e4ec" fill="none" vector-effect="non-scaling-stroke" stroke-width="2"/>
     </svg>
     ${points.map((_,j)=>`<button class="knob" aria-label="${t('Góc','Corner')} ${j+1}" id="corner${j}"></button>`).join('')}
    </div>
   </div></div>
   <div class="controls">
    <button id="crop" class="alt"></button>
    <button class="alt" id="rotate">${icon('rotate')}${t('Xoay','Rotate')}</button>
    <button class="alt" id="preview"></button>
   </div>
   <button id="save">${t('Dùng ảnh này','Use photo')}</button>`);
  const frame=$('frame'),overlay=$('overlay');
  function draw(){
   const s=points.map(([x,y])=>(x*100)+','+(y*100)).join(' ');
   $('shade').setAttribute('d','M0 0H100V100H0ZM'+s+'Z');
   $('quad').setAttribute('points',s);
   points.forEach(([x,y],j)=>{
    const node=$('corner'+j);node.style.left=x*100+'%';node.style.top=y*100+'%'
   })
  }
  const output=()=>draft.crop?rectify(canvas,points,1600):canvas;
  function show(){
   alert.textContent='';overlay.hidden=!draft.crop||preview;
   frame.querySelector('canvas')?.remove();
   let c=canvas;
   if(preview)try{c=output()}catch{preview=false;overlay.hidden=false;warn(msg.crop)}
   frame.prepend(c);
   $('crop').textContent=draft.crop?t('Giữ ảnh gốc','Use original'):t('Cắt viền','Crop');
   $('preview').hidden=!draft.crop;
   $('preview').textContent=preview?t('Chỉnh viền','Adjust'):t('Xem trước','Preview');
   $('why').className=(!draft.crop&&!found)?'warn':'';
   $('why').textContent=preview?t('Kiểm tra đủ tem, mã và bốn góc vỏ slab.','Check the label, ID and all four slab corners.'):
    draft.crop&&found?t('Đã nhận diện viền slab. Nếu đủ tem và bốn góc, chọn “Dùng ảnh này”. Kéo các chấm để chỉnh nếu cần.','Slab edges detected. Check the label and corners, then tap Use photo. Drag the handles if needed.'):
    draft.crop?t('Kéo các chấm đến mép ngoài vỏ slab. Giữ trọn tem và bốn góc.','Drag the handles to the outer slab edges. Keep the entire label and corners.'):
    found?t('Giữ nguyên toàn bộ khung hình.','Keeping the original frame.'):
      t('Chưa nhận rõ viền slab. Đang giữ ảnh gốc. Chọn “Cắt viền” để chỉnh tay.','Slab edges unclear. The original is selected. Tap Crop to adjust manually.');
   draw()
  }
  function place(j,x,y){
   const clip=v=>Math.max(0,Math.min(1,v));
   const candidate=points.slice();candidate[j]=[clip(x),clip(y)];
   if(valid(candidate)){points[j]=candidate[j];draw()}
  }
  points.forEach((_,j)=>{
   const btn=$('corner'+j);
   let drag;
   btn.onpointerdown=e=>{
    e.preventDefault();
    const box=frame.getBoundingClientRect();
    btn.setPointerCapture(e.pointerId);
    drag={id:e.pointerId,x:e.clientX,y:e.clientY,w:box.width,h:box.height,old:points[j]}
   };
   btn.onpointermove=e=>{
    if(drag&&e.pointerId===drag.id)place(j,drag.old[0]+(e.clientX-drag.x)/drag.w,drag.old[1]+(e.clientY-drag.y)/drag.h)
   };
   btn.onlostpointercapture=btn.onpointercancel=btn.onpointerup=()=>{drag=null};
   btn.onkeydown=e=>{
    const d={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];if(!d)return;
    e.preventDefault();const step=e.shiftKey ? .02 : .003;
    place(j,points[j][0]+d[0]*step,points[j][1]+d[1]*step)
   }
  });
  $('cancel').onclick=capture;
  $('crop').onclick=()=>{draft.crop=!draft.crop;preview=false;show()};
  $('rotate').onclick=()=>{
   const rotated=scaled(canvas,canvas.width,canvas.height,2304,true);
   editor(i,{canvas:rotated,points:[3,0,1,2].map(j=>[1-points[j][1],points[j][0]]),found,crop:draft.crop})
  };
  $('preview').onclick=()=>{preview=!preview;show()};
  $('save').onclick=()=>run(t('Đang xử lý ảnh…','Preparing photo…'),async()=>{
   const jpeg=compress(output());if(pics[1-i]?.jpeg===jpeg)throw Error('duplicate');
   pics[i]={...draft,jpeg};capture()
  });
  show()
 }
 function review(){
  if(!pics.every(Boolean))return;
  paint(2,identity+`<div class="pair">${photo(0,false)}${photo(1,false)}</div>
    <p class="soft">${t('Ảnh chỉ hiển thị khi chủ shop duyệt. Hãy kiểm tra kỹ mã trên tem và thứ tự hai mặt.','Photos only appear once the owner approves them. Check the slab ID and the order of both sides.')}</p>
    <label class="label"><input id="check" type="checkbox" autocomplete="off">${t('Đúng mã, đủ viền slab và không có thông tin cá nhân.','Correct ID, full slab edges, no personal details.')}</label>
    <div class="actions"><button id="back" class="alt">${t('Chỉnh ảnh','Edit')}</button>
    <button class="primary" id="send" disabled>${icon('upload')}${t('Gửi duyệt','Submit for review')}</button></div>`);
  fill();
  for(const i of [0,1]){
   const button=$('zoom'+i);
   button.onclick=()=>{
    const open=button.closest('.pair').classList.toggle('expanded');
    button.setAttribute('aria-expanded',String(open));
    button.querySelector('.zoom').textContent=open?t('Thu nhỏ','Shrink'):t('Phóng to','Enlarge');
    button.scrollIntoView({block:'nearest'})
   }
  }
  $('check').onchange=()=>{$('send').disabled=!$('check').checked};
  $('back').onclick=capture;
  $('send').onclick=()=>{
   if(busy||!$('check').checked)return;
   const code=job.card.code;
   run(t('Đang gửi hai ảnh…','Sending photos…'),async()=>{
    try{
     const response=await request('photo_submit',{code,revision:job.revision,front:pics[0].jpeg,back:pics[1].jpeg});
     if(stopped)return;
     if(response?.ok!==true)throw Error('service');
     pics=[null,null];
     paint(2,`<p class="good">${t('Đã gửi hai ảnh của ','Both photos submitted for ')}<b>${code}</b>. ${t('Đang chờ chủ shop duyệt.','Awaiting owner approval.')}</p>
      <button id="next">${t('Chụp thẻ tiếp theo','Next slab')}</button>`);
     $('next').onclick=search;
     host.dispatchEvent(new CustomEvent('photo-submitted',{detail:{code}}))
    }catch(e){
     if(stopped)return;
     $('check').checked=false;$('check').disabled=true;
     $('send').disabled=false;$('send').textContent=t('Kiểm tra lại mã','Recheck ID');
     $('send').onclick=()=>find(code,true);
     $('back').hidden=true;
     warn(errorText(e))
    }
   })
  }
 }
 let initialized=false;
 search();initialized=true;
 return cleanup
}
