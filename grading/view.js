// Public results and certificate lookup. Never interpolate record fields into HTML.
const css=__GRADING_CSS__;
const base='https://scm-ai-manager.onrender.com/scm/grading/';
const api=base+'lookup';
const photoVersion=value=>typeof value==='string'&&/^[a-f0-9]{32}$/.test(value);
const contact='https://m.me/scmhobbystore';
const glyph={
 search:'M19 10.5a8.5 8.5 0 1 1-17 0 8.5 8.5 0 0 1 17 0ZM17 17l5 5',
 copy:'M10 9h10a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H10a1 1 0 0 1-1-1V10a1 1 0 0 1 1-1ZM5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1',
 arrow:'M4 12h16m-6-6 6 6-6 6',
 chat:'M21 11c0 5-4 9-9 9a11 11 0 0 1-4-.8L3 21l1.4-5A9 9 0 1 1 21 11ZM8 11h.1M12 11h.1M16 11h.1',
 cross:'M6 6l12 12M6 18 18 6',
 plus:'M5 12h14M12 5v14',
 done:'M4 12l5 5L20 6',
};
const icon=(id,size=20)=>`<svg aria-hidden="true" viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${glyph[id]}"/></svg>`;
// Diagram, not a certification image. The only text shown is an illustrative ID.
function diagram(){
 return `<svg aria-hidden="true" class="slab" viewBox="0 0 390 320" fill="none">
 <defs>
  <linearGradient id="shell" x2="1" y2=".55">
   <stop stop-color="#f0ffff"/><stop offset=".065" stop-color="#6694ac"/>
   <stop offset=".2" stop-color="#c9e3f0"/><stop offset=".46" stop-color="#6592ac"/>
   <stop offset=".78" stop-color="#bedce7"/><stop offset=".95" stop-color="#eaffff"/><stop offset="1" stop-color="#53779c"/>
  </linearGradient>
  <linearGradient id="foil" x2="1" y2=".4"><stop stop-color="#e2e5ee"/><stop offset=".27" stop-color="#faf0e8"/><stop offset=".55" stop-color="#c3d4f2"/><stop offset=".79" stop-color="#c2f6ee"/><stop offset="1" stop-color="#f7eaff"/></linearGradient>
  <linearGradient id="pitch" x2=".9" y2=".9"><stop stop-color="#040d26"/><stop offset=".51" stop-color="#114482"/><stop offset="1" stop-color="#081a39"/></linearGradient>
  <linearGradient id="ink" x2=".9" y2=".4"><stop stop-color="#bfc3ff"/><stop offset=".3" stop-color="#79f4fa"/><stop offset=".61" stop-color="#e8fffc"/><stop offset="1" stop-color="#8dd8fa"/></linearGradient>
  <pattern id="stripe" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(35)"><path d="M.5 0v7" stroke="#98fafb" stroke-opacity=".42"/></pattern>
 </defs>
 <g transform="translate(51 13) rotate(7 120 178)">
  <rect x="-3" y="4" width="253" height="388" rx="14" fill="#365776" stroke="#95b5cf" stroke-width="2"/>
  <rect width="247" height="386" rx="13" fill="url(#shell)" stroke="#efffff" stroke-width="2"/>
  <rect x="5" y="5" width="237" height="375" rx="9" stroke="#324860" stroke-width="1.6" fill="#80a8c2" fill-opacity=".5"/>
  <rect x="8" y="8" width="231" height="80" rx="5" fill="#566f8a" stroke="white"/>
  <rect x="13" y="12" width="221" height="70" rx="2" fill="url(#foil)" stroke="#111e38" stroke-width="1.5"/>
  <path d="M171 12v70M22 22h109m-109 7h87" stroke="#41566e" stroke-width="2.5"/>
  <path d="M22 42h30v28H22zM60 43h61M60 52h51M60 61h55" stroke="#4d6885" stroke-width="3"/>
  <path fill="#0b5290" d="M181 31h43v30h-43z"/><path fill="url(#stripe)" d="M181 31h43v30h-43z"/>
  <text x="202" y="51" font-size="13" font-family="Arial,sans-serif" letter-spacing="1" font-weight="900" text-anchor="middle" fill="white">SCM</text>
  <rect x="9" y="95" width="229" height="282" rx="7" stroke="#e4ffff" stroke-width="2" fill="#527c9d"/>
  <rect x="13" y="101" width="221" height="271" rx="6" stroke="#293f62" stroke-width="2" fill="#a7c6de"/>
  <path d="M22 110h203v260H22z" fill="url(#pitch)" stroke="#021324"/>
  <path d="m22 238 117-128h46L22 294zm0-45 73-83h20l-93 102zm101 151 102-112v53l-48 59z" fill="url(#stripe)"/>
  <path d="M27 115h193v238H27zM35 123h177v222H35z" stroke="url(#ink)"/>
  <g transform="translate(123 218)" stroke="url(#ink)">
   <circle r="73" stroke-dasharray="1 5" stroke-width="8"/><circle r="63" stroke-width="1"/>
   <circle r="54" fill="#07244d" stroke-width="3"/>
   <g stroke="none" fill="url(#ink)">
    <path d="m0-19 18 14-7 21h-22l-7-21Z"/>
    <path id="pent" d="m-17-49 34 0 3 7L0-32l-20-10z"/>
    <use href="#pent" transform="rotate(72)"/><use href="#pent" transform="rotate(144)"/>
    <use href="#pent" transform="rotate(216)"/><use href="#pent" transform="rotate(288)"/>
   </g>
   <path d="M0-19v-16m18 30 16-6m-23 26 10 13m-32-13-10 13m3-33-16-6M-20-42-33-29l-1 18-15 14m99 0-16-14-1-18-13-13M-38 32l17-4L0 41l21-13 17 4M0 41v11" stroke-width="2.5"/>
  </g>
  <path d="M0 14 138 0 0 276zM89 352 245 60v41L123 352z" fill="white" opacity=".09"/>
  <rect x="123" y="49" width="42" height="19" rx="4" fill="#083a57" stroke="#27ebef" stroke-width="2"/>
  <text x="144" y="61" fill="white" font-family="monospace" font-size="7.3" text-anchor="middle">#SCGR1131</text>
 </g>
 <path d="M229 75h7l22 25" stroke="#55effa" stroke-width="2"/>
 <rect x="242" y="93" width="141" height="58" rx="8" fill="#071f37" stroke="#62edf4" stroke-width="2"/>
 <text x="256" y="114" font-weight="700" letter-spacing="1.5" font-family="Arial,sans-serif" font-size="11" fill="#63eefc">ID SLAB</text>
 <text x="255" y="138" font-weight="700" font-family="monospace" font-size="19" fill="#fff">#SCGR1131</text>
 </svg>`
}
function normal(raw){
 const m=/^#?\s*(SCGR|SGCR)?\s*([0-9]{1,10})$/.exec(String(raw).trim().toUpperCase());
 return m?(m[1]||'SCGR')+m[2]:''
}
export function mount(host){
 const root=host.shadowRoot||host.attachShadow({mode:'open'});
 const url=new URL(location.href);
 const en=url.searchParams.get('lang')==='en',tr=(vi,english)=>en?english:vi;
 const alt=new URL(url);
 alt.searchParams.set('lang',en?'vi':'en');
 const $=s=>root.querySelector(s);
 const link=(label,cls='contact')=>`<a href="${contact}" target="_blank" rel="noopener noreferrer" class="${cls}">${label}${icon('arrow',17)}</a>`;
 const title=tr('Tra cứu điểm thẻ','Card grade lookup');
 const labels=[
  ['surface','Surface &amp; Centering',tr('Bề mặt và độ cân đối của hình in so với viền thẻ.','Surface condition and the alignment of the printed design.')],
  ['edges','Edges',tr('Độ nguyên vẹn của các cạnh thẻ.','The condition of the card’s edges.')],
  ['corners','Corners',tr('Độ sắc và độ nguyên vẹn của bốn góc thẻ.','The sharpness and condition of all four corners.')]
 ];
 const guides=[
  [tr('Mã slab nằm ở đâu?','Where is the slab ID?'),tr('Tìm dãy ký tự bắt đầu bằng SCGR hoặc SGCR trên tem ở đầu hộp bảo vệ thẻ (slab). Bạn có thể bỏ dấu # khi nhập mã.','Look for the code starting with SCGR or SGCR on the label at the top of the card holder (slab). The # is optional.')],
  [tr('Đọc các điểm thành phần thế nào?','How do I read the subgrades?'),labels.map(([,name,definition])=>`<b>${name}</b><br>${definition}`).join('<br>')],
  [tr('Nếu thông tin trên tem khác kết quả thì sao?','What if the details don’t match?'),tr('Đối chiếu lại mã, tên cầu thủ, bộ thẻ và điểm trên tem. Nếu có sai lệch, hãy gửi SCM mã slab cùng ảnh rõ hai mặt thẻ. Kết quả trực tuyến chỉ phản ánh hồ sơ của mã đã nhập.','Compare the ID, player, set and grades with the label. If anything differs, send SCM the slab ID and clear photos of both sides. The lookup only shows the record for the entered ID.')+'<br>'+link(tr('Báo sai lệch','Report a mismatch'))]
 ];
 document.title=title+' | SCM Grading';
 root.innerHTML=`<style>${css}
 #photos button:only-child{grid-column:1/-1;justify-self:center;width:min(100%,380px)}</style><main lang="${en?'en':'vi'}">
 <section class="hero">
  <div class="wrap head">
   <div class="copy">
    <header><span class="brand"><i></i>SCM GRADING</span><a id="language" lang="${en?'vi':'en'}">${tr('English','Tiếng Việt')}</a></header>
    <h1>${title}</h1>
    <p>${tr('Nhập mã trên tem slab để xem điểm tổng và điểm thành phần.','Enter the ID on your slab label to see the overall grade and subgrades.')}</p>
    <form novalidate>
     <label for="cert">${tr('Mã slab','Slab ID')}</label>
     <div class="find">
      <div class="field"><input id="cert" type="text" maxlength="26" spellcheck="false" autocomplete="off" autocapitalize="characters" placeholder="SCGR1131" aria-describedby="hint error" enterkeyhint="search"><button id="clear" type="button" hidden aria-label="${tr('Xóa mã','Clear ID')}">${icon('cross',17)}</button></div>
      <button class="go" type="submit">${icon('search')}<span>${tr('Tra cứu','Look up')}</span></button>
     </div>
     <small id="hint">${tr('Ví dụ trên tem','Label example')} <b>#SCGR1131</b> <span>→</span> ${tr('nhập','enter')} <b>SCGR1131</b></small>
     <p id="error" role="alert"></p>
    </form>
   </div>
   <figure>${diagram()}<figcaption>${tr('Tem minh họa','Illustration')}</figcaption></figure>
  </div>
 </section>
 <div class="wrap body">
  <div id="live" role="status" aria-atomic="true"></div>
  <section id="result" hidden tabindex="-1" aria-labelledby="record">
   <header><div class="status">${icon('done',16)}<span id="record">${tr('Kết quả chấm thẻ','Grading record')}</span><b id="id"></b></div><button id="share">${icon('copy',16)}${tr('Sao chép liên kết','Copy link')}</button></header>
   <div id="manual" hidden><label for="permalink">${tr('Chọn và sao chép liên kết này','Select and copy this link')}</label><input id="permalink" readonly></div>
   <div class="summary">
    <div class="grade"><span>${tr('Điểm tổng','Overall')}</span><b id="grade"></b><strong id="rating"></strong></div>
    <div class="profile"><h2 id="player"></h2><p id="series"></p><p id="insert"></p></div>
   </div>
   <dl>${labels.map(([key,name])=>`<div><dt>${name}</dt><dd id="${key}"></dd></div>`).join('')}</dl>
   <div id="photos" hidden></div>
   <dialog id="enlarged" aria-labelledby="side-title">
    <div class="photo-bar"><strong id="side-title"></strong><button id="close-photo" type="button" autofocus>${tr('Đóng','Close')} ×</button></div>
    <img alt=""><button id="turn-photo" type="button"></button>
   </dialog>
   <footer><span>${tr('Hãy đối chiếu kết quả với tem trên thẻ.','Compare these details with the slab label.')}</span>${link(tr('Cần kiểm tra lại','Ask for a review'))}</footer>
  </section>
  <section id="recent" aria-labelledby="recent-title">
   <header>
    <h2 id="recent-title">${tr('Kết quả grading mới nhất','Latest grading results')}</h2>
    <span id="recent-count" hidden></span>
   </header>
   <p id="recent-note" role="status"></p>
   <button id="recent-retry" type="button" hidden>${tr('Thử lại','Try again')}</button>
   <div id="recent-grid"></div>
   <button id="recent-more" type="button" aria-expanded="false" aria-controls="recent-grid" hidden></button>
  </section>
  <div class="below">
   <section class="guide"><h2>${tr('Hướng dẫn tra cứu','Lookup guide')}</h2>
    ${guides.map(([q,a])=>`<details><summary>${q}${icon('plus',16)}</summary><p>${a}</p></details>`).join('')}
   </section>
   <aside><div class="message">${icon('chat',20)} SCM GRADING</div>
    <h2>${tr('Chấm điểm &amp; đóng slab','Grading &amp; custom slabs')}</h2>
    <p><b>Grading</b>${tr(' · Chấm điểm và đóng slab với tem tiêu chuẩn (Regular) hoặc tem thiết kế riêng (Advance).',' · Get a card grade and a slab with a standard label (Regular) or a custom label (Advance).')}</p>
    <p><b>${tr('Thẻ có chữ ký','Autographed cards')}</b>${tr(' · Chọn chấm riêng thẻ hoặc gói Combo để nhận hai điểm riêng cho thẻ và chữ ký.',' · Choose a card grade only, or Combo for separate card and autograph grades.')}</p>
    <p><b>Custom Slab</b>${tr(' · Đóng slab theo yêu cầu với ba lựa chọn Regular, Advance và Premium. Dịch vụ này không có mã tra cứu.',' · Choose Regular, Advance or Premium encapsulation. Custom Slabs do not have a lookup ID.')}</p>
    ${link(tr('Nhắn tin cho SCM','Message SCM'),'action')}
   </aside>
  </div>
 </div></main>`;
 const input=$('#cert'),result=$('#result'),live=$('#live'),clear=$('#clear');
 let current,request;
 function setUrl(code){
  for(const u of [url,alt]){
   if(code)u.searchParams.set('cert',code);
   else u.searchParams.delete('cert')
  }
  $('#language').href=alt.href;
  if(location.href!==url.href)history.replaceState(history.state,'',url.href)
 }
 function reset(clearUrl=true){
  request?.abort();request=null;
  result.hidden=true;current=null;
  if($('#enlarged').open)$('#enlarged').close();
  $('#photos').hidden=true;$('#photos').replaceChildren();
  $('#enlarged img').removeAttribute('src');$('#turn-photo').onclick=null;
  live.className='';live.replaceChildren();
  $('#error').textContent='';input.removeAttribute('aria-invalid');
  $('#manual').hidden=true;
  $('.go').disabled=false;
  clear.hidden=!input.value;
  if(clearUrl&&url.searchParams.has('cert'))setUrl('')
 }
 function notice(title,body){
  live.className='notice';
  live.innerHTML='<h2></h2><p></p>'+link(tr('Nhờ SCM kiểm tra','Contact SCM'));
  live.querySelector('h2').textContent=title;
  live.querySelector('p').textContent=body
 }
 const lightbox=$('#enlarged');
 $('#close-photo').onclick=()=>lightbox.close();
 lightbox.onclick=e=>{if(e.target===lightbox)lightbox.close()};
 function photos(code,version,frontOnly){
  if(!photoVersion(version)||!/^(SCGR|SGCR)[0-9]{1,10}$/.test(code))return;
  const gallery=$('#photos'),labels=[tr('Mặt trước','Front')],turn=$('#turn-photo');
  if(!frontOnly)labels.push(tr('Mặt sau','Back'));
  turn.hidden=turn.disabled=frontOnly;
  const src=i=>base+'images/'+code+'/'+version+'/'+(i?'back':'front')+'.jpg';
  function zoom(i){
   if(!lightbox.showModal){window.open(src(i),'_blank','noopener,noreferrer');return}
   $('#side-title').textContent=code+' · '+labels[i];
   const image=lightbox.querySelector('img');
   image.alt=code+' · '+labels[i];image.src=src(i);
   turn.textContent=frontOnly?'':tr('Xem ','View ')+labels[1-i].toLowerCase()+' ↻';
   turn.onclick=frontOnly?null:()=>zoom(1-i);
   if(!lightbox.open)lightbox.showModal()
  }
  const buttons=labels.map((label,i)=>{
   const btn=document.createElement('button'),img=document.createElement('img');
   btn.type='button';img.alt=code+' · '+label;img.referrerPolicy='no-referrer';
   btn.append(img,label+' ⤢');btn.onclick=()=>zoom(i);return btn
  });
  gallery.replaceChildren(...buttons);
  let loaded=0;
  buttons.forEach((btn,i)=>{
   const img=btn.firstChild;
   img.onload=()=>{if(++loaded===labels.length&&gallery.contains(btn))gallery.hidden=false};
   img.onerror=()=>{if(gallery.contains(btn)){gallery.hidden=true;gallery.replaceChildren()}};
   img.src=src(i)
  })
 }
 function show(card,version,frontOnly){
  photos(card.code,version,frontOnly);
  const text=(key,val)=>{$('#'+key).textContent=typeof val==='string'?val.trim():''};
  text('player',card.player);text('series',card.series);text('insert',card.insert);
  text('id','#'+card.code);text('grade',card.grade);text('rating',card.rating);
  for(const [key] of labels)text(key,card[key]||'—');
  $('#share').innerHTML=icon('copy',16)+tr('Sao chép liên kết','Copy link');
  result.hidden=false;
  current=url.href;
  live.className='visuallyHidden';
  live.textContent=tr('Đã tìm thấy kết quả.','Grading record found.')+' '+result.querySelector('.summary').textContent;
  if(result.getBoundingClientRect().bottom>innerHeight)result.scrollIntoView({block:'start'})
 }
 async function lookup(fromGrid=false){
  const code=normal(input.value);
  reset(!code);
  if(!code){
   $('#error').textContent=tr('Nhập mã SCGR hoặc SGCR kèm dãy số trên tem, ví dụ SCGR1131.','Enter SCGR or SGCR followed by the digits on your label, for example SCGR1131.');
   input.setAttribute('aria-invalid','true');input.focus();return
  }
  input.value=code;setUrl(code);$('.go').disabled=true;
  live.className='loading';live.textContent=tr('Đang tra cứu…','Looking up your card…');
  if(fromGrid)live.scrollIntoView({block:'start'});
  const ctl=request=new AbortController();
  const timer=setTimeout(()=>ctl.abort(),16000);
  try{
   const response=await fetch(api,{method:'POST',mode:'cors',credentials:'omit',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer',headers:{'Content-Type':'application/json'},body:JSON.stringify({code}),signal:ctl.signal});
   const data=response.ok?await response.json():{};
   if(request!==ctl)return;
   if(response.status===429)return notice(tr('Bạn vừa tra cứu nhiều lần','Too many requests'),tr('Vui lòng đợi một chút rồi thử lại.','Please wait a moment and try again.'));
   if(response.status===400||data.status==='not_found')return notice(tr('Chưa tìm thấy kết quả cho ','No record found for ')+code,tr('Kiểm tra từng chữ số trên tem. Nếu mã đúng, hãy gửi ảnh tem cho SCM để được hỗ trợ.','Check the digits on the label. If the ID is correct, send a photo of the label to SCM for assistance.'));
   const card=data.card;
   if(data.status!=='found'||card?.code!==code||typeof card.grade!=='string'||!card.grade.trim())throw Error();
   show(card,data.photos,data.frontOnly===true)
   if(fromGrid){
    result.focus({preventScroll:true});
    result.scrollIntoView({block:'start'})
   }
  }catch{
   if(request===ctl)notice(tr('Chưa tải được kết quả','Unable to load your result'),tr('Vui lòng thử lại sau hoặc nhắn SCM kèm mã trên tem.','Try again later or message SCM with your slab ID.'))
  }finally{
   clearTimeout(timer);
   if(request===ctl){request=null;$('.go').disabled=false}
  }
 }
 input.addEventListener('input',()=>reset());
 $('form').onsubmit=e=>{e.preventDefault();lookup()};
 clear.onclick=()=>{input.value='';reset();input.focus()};
 $('#share').onclick=async()=>{
  const page=current;
  if(!page)return;
  try{
   await navigator.clipboard.writeText(page);
   if(current===page)$('#share').innerHTML=icon('done',16)+tr('Đã sao chép','Link copied')
  }catch{
   if(current!==page)return;
   $('#manual').hidden=false;
   $('#permalink').value=page;$('#permalink').select()
  }
 };
 const initial=url.searchParams.get('cert');
 $('#language').href=alt.href;
 if(initial!==null){input.value=initial.slice(0,26);lookup()}

 // One bounded list request. Fetch a fresh public record on selection so a
 // withdrawn photo or amended grade is never promoted from an old preview.
 const recent=$('#recent'),grid=$('#recent-grid'),more=$('#recent-more');
 const note=$('#recent-note'),retry=$('#recent-retry'),counter=$('#recent-count');
 const grades=[['surface',tr('Mặt & tâm','Surface & centering')],['edges',tr('Cạnh','Edges')],['corners',tr('Góc','Corners')]];
 const score=v=>typeof v==='string'&&/^(?:[1-9](?:\.[05])?|10(?:\.0)?|0\.5)$/.test(v);
 function part(parent,cls,text=''){
  const el=document.createElement('span');
  el.className=cls;el.textContent=text;parent.append(el);return el
 }
 function tile({card,photos}){
  const a=document.createElement('a'),dest=new URL(location.pathname,location.origin);
  if(en)dest.searchParams.set('lang','en');
  dest.searchParams.set('cert',card.code);
  a.href=dest.href;a.className='recent-card';a.dataset.cert=card.code;
  const id=part(a,'recent-id','#'+card.code);
  id.insertAdjacentHTML('beforeend',icon('arrow',16));
  const panel=part(a,'recent-panel'),mark=part(panel,'recent-mark');
  part(mark,'visuallyHidden',tr('Điểm tổng','Overall grade'));
  part(mark,'recent-grade',card.grade);
  if(typeof card.rating==='string')part(mark,'recent-rating',card.rating);
  const state=part(mark,'recent-photo-note',tr('Chưa có ảnh','No photo yet'));
  if(photoVersion(photos)){
   state.hidden=true;
   const img=document.createElement('img');
   img.alt=tr('Mặt trước','Front');img.loading='lazy';img.decoding='async';img.referrerPolicy='no-referrer';
   img.onerror=()=>{img.remove();state.hidden=false;state.textContent=tr('Chưa tải được ảnh','Photo unavailable')};
   img.src=base+'images/'+card.code+'/'+photos+'/front.jpg';
   panel.prepend(img)
  }
  part(a,'recent-player',card.player);
  part(a,'recent-series',card.series);
  const subs=part(a,'recent-subs');
  for(const [key,label] of grades){
   const row=part(subs,'recent-sub',label);
   part(row,'recent-number',score(card[key])?card[key]:'—')
  }
  return a
 }
 function render(rows){
  const seen=new Set(),items=[];
  for(const row of rows){
   const c=row?.card;
   if(typeof c?.code!=='string'||!/^(SCGR|SGCR)(?!0+$)[0-9]{1,10}$/.test(c.code)||seen.has(c.code)
     ||!score(c.grade)||![c.player,c.series].every(v=>typeof v==='string'&&v.trim()))continue;
   seen.add(c.code);items.push(row);
   if(items.length===40)break
  }
  if(!items.length){recent.hidden=true;return}
  const limit=10,n=items.length;
  const expandLabel=tr('Xem tất cả '+n+' kết quả','Show all '+n+' results');
  function update(expand){
   if(expand){
    grid.append(...items.slice(limit).map(tile));
    grid.children[limit].focus({preventScroll:true});
    grid.children[limit].scrollIntoView({block:'nearest'})
   }else{
    while(grid.children.length>limit)grid.lastElementChild.remove();
    recent.scrollIntoView({block:'start'})
   }
   more.setAttribute('aria-expanded',String(expand));
   more.textContent=expand?tr('Thu gọn','Show fewer'):expandLabel
  }
  counter.textContent=n+' slab'+(en&&n>1?'s':'');counter.hidden=false;
  note.textContent=tr('Chọn thẻ để xem điểm chi tiết và ảnh nếu có.','Select a card to see its subgrades and available photos.');
  grid.replaceChildren(...items.slice(0,limit).map(tile));
  if(n>limit){
   more.hidden=false;
   more.textContent=expandLabel;
   more.onclick=()=>update(more.getAttribute('aria-expanded')!=='true')
  }
 }
 async function loadRecent(){
  retry.hidden=true;
  note.textContent=tr('Đang tải kết quả…','Loading results…');
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),14000);
  try{
   const res=await fetch(base+'recent',{credentials:'omit',mode:'cors',cache:'no-store',referrerPolicy:'no-referrer',redirect:'error',signal:controller.signal});
   if(!res.ok)throw Error();
   const data=await res.json();
   if(!Array.isArray(data?.items))throw Error();
   render(data.items)
  }catch{
   note.textContent=tr('Chưa tải được danh sách mới nhất. Bạn vẫn có thể tra cứu theo mã.','Latest results are unavailable. You can still look up a slab ID.');
   retry.hidden=false
  }finally{clearTimeout(timer)}
 }
 retry.onclick=loadRecent;
 function syncLocation(){
  url.href=location.href;
  alt.href=url.href;alt.searchParams.set('lang',en?'vi':'en');
  $('#language').href=alt.href
 }
 grid.onclick=e=>{
  const a=e.target.closest('a.recent-card');
  if(!a||e.button!==0||e.metaKey||e.ctrlKey||e.altKey||e.shiftKey)return;
  e.preventDefault();
  if(location.href!==a.href)history.pushState(history.state,'',a.href);
  syncLocation();
  input.value=a.dataset.cert;
  lookup(true)
 };
 window.addEventListener('popstate',()=>{
  if(!host.isConnected||location.pathname!==url.pathname||location.search===url.search)return;
  syncLocation();
  input.value=(url.searchParams.get('cert')||'').slice(0,26);
  if(input.value)lookup();
  else reset()
 });
 loadRecent()
}
