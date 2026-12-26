// Grading photo workspace. Every operation has its own signed SCM challenge.
const style=`
:host{display:block;background:#f3f7fb;color:#0b233c;font:15px/1.5 system-ui,sans-serif;overflow-wrap:anywhere}
*{box-sizing:border-box}[hidden],:is(nav,.note):empty{display:none!important}
main{max-width:760px;margin:auto;padding:12px clamp(10px,3vw,24px) 42px}
header,.row,nav{display:flex;align-items:center;gap:8px;flex-wrap:wrap;justify-content:space-between}
header{margin:0 3px 12px}a{color:#095ab7;font-weight:650;text-decoration:none;font-size:14px;padding:9px 0;display:inline-block}
nav{background:#e3ebf4;border-radius:13px;padding:4px;margin-bottom:12px;gap:3px}
button,input,select{border:1px solid transparent;border-radius:10px;font:inherit;color:inherit;min-width:0;min-height:44px;max-width:100%;padding:10px 14px}
button{background:#075fc4;color:white;font-size:14px;font-weight:650;cursor:pointer}
button:disabled{opacity:.48;cursor:default}button.alt{background:#ebf3ff;color:#1156a4}button.danger{background:#fff0ef;color:#aa2231}
nav button{flex:1;padding:7px 2px;font-size:clamp(12px,3.45vw,14px);color:#3b536f;background:transparent}
nav button[aria-pressed=true]{background:white;box-shadow:0 1px 4px #0019361a;color:#065abd}
:focus-visible{outline:3px solid #1cb8cc;outline-offset:2px}
section{display:grid;grid-template-columns:minmax(0,1fr);gap:13px;padding:clamp(13px,4vw,26px);background:white;border:1px solid #dce5ee;border-radius:16px;scroll-margin-top:100px}
h1,h2,p{margin:0}h1{font-size:21px;line-height:1.3;letter-spacing:-.4px}h2{font-size:17px;margin:6px 0 0}
p,.record span{font-size:14px;color:#496078}.id{font-size:18px;color:#095ab7}
.note,.box,.empty{border-radius:11px;padding:13px 15px;background:#edf6ff;font-size:14px}
.note{background:#e3f7f4;color:#05625a;margin-bottom:10px;scroll-margin-top:98px}.warn{background:#fff2dd;color:#883602}
.box{display:grid;gap:9px;grid-template-columns:minmax(0,1fr)}
input,select{border-color:#b6c8da;font-size:16px;background:white;width:100%}
.item{border-top:1px solid #deebf5;padding-top:12px;justify-content:flex-start}.item strong{margin-right:auto}
.filters,.pair{display:grid;gap:10px;grid-template-columns:repeat(2,minmax(0,1fr))}
.record{display:grid;gap:2px;text-align:left;margin-bottom:8px;background:#f3f7fb;color:#075abe;width:100%}.record span{font-weight:400;font-size:13px}
.image{color:#174266;background:#eff4f9;padding:6px;cursor:zoom-in}.image img{display:block;width:100%;height:auto;margin-bottom:8px;object-fit:contain}
.image.zoom{grid-column:1/-1;cursor:zoom-out}
label{display:flex;font-size:14px;align-items:center;gap:10px;font-weight:550;cursor:pointer}input[type=checkbox]{width:22px;min-height:22px;height:22px;flex:none;accent-color:#075fc4}
@media(max-width:540px){.filters{grid-template-columns:1fr}.row button{font-size:13px;padding:9px}}
`;
function el(tag,text='',cls=''){
 const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;return e
}
function btn(text,onclick,cls=''){
 const b=el('button',text,cls);b.type='button';b.onclick=onclick;return b
}
function link(text,href){
 const a=el('a',text);a.href=href;return a
}

export async function mountPhotos(host,{request,en=false}){
 const t=(vi,english)=>en?english:vi;
 const root=host.attachShadow({mode:'open'}),wrap=el('main'),bar=el('header'),nav=el('nav'),
       notice=el('div','','note'),camera=el('div'),panel=el('section');
 const path='/grading?manage=1&photos=1'+(en?'&lang=en':''),entry=location.origin+path;
 wrap.lang=en?'en':'vi';notice.setAttribute('role','status');nav.setAttribute('aria-label',t('Quản lý ảnh','Photo tools'));
 bar.append(link(t('← Tra cứu Grading','← Grading lookup'),en?'/grading?lang=en':'/grading'),link(en?'Tiếng Việt':'English',en?'/grading?manage=1&photos=1':path+'&lang=en'));
 wrap.append(bar,nav,notice,camera,panel);root.append(el('style',style),wrap);panel.hidden=camera.hidden=true;
 let role,stop,dead=false,busy=false,state,tab='',queueBtn,staffBtn;
 const cleanup=()=>{dead=true;stop?.();root.replaceChildren()};
 function msg(text,err=false){
  notice.className='note'+(err?' warn':'');notice.textContent=text;
  if(err)notice.scrollIntoView({block:'nearest'})
 }
 function handle(e){
  const why=e?.message;
  if(why==='session'||why==='forbidden'){
   stop?.();camera.hidden=panel.hidden=true;nav.replaceChildren();panel.replaceChildren();state=role=null;
   msg(why==='session'?t('Đăng nhập tài khoản SCM để tiếp tục.','Sign in to SCM to continue.'):t('Quyền truy cập đã thay đổi.','Your access has changed.'),true);
   notice.append(' ',link(why==='session'?t('Đăng nhập','Sign in'):t('Tải lại','Reload'),why==='session'?'/account/login?returnUrl='+encodeURIComponent(path):path));
   return
  }
  const reason={
   conflict:t('Ảnh hoặc thông tin thẻ đã thay đổi. Vui lòng kiểm tra lại.','The card or photos have changed. Review again.'),
   slow:t('Thao tác quá nhanh. Vui lòng thử lại sau một phút.','Please try again in one minute.'),
   disk:t('Kho ảnh tạm thời chưa sẵn sàng.','Photo storage is temporarily unavailable.'),
   photo_request:t('Yêu cầu cấp quyền này không còn hiệu lực.','This access request is no longer active.')
  };
  msg(reason[why]||t('Chưa xác nhận được trạng thái. Vui lòng tải lại để kiểm tra.','Status unavailable. Reload to check.'),true);
  notice.append(' ',link(t('Tải lại','Reload'),path))
 }
 async function run(fn){
  if(dead||busy)return;
  busy=true;nav.inert=panel.inert=true;wrap.setAttribute('aria-busy','true');
  msg(t('Đang tải…','Loading…'));
  try{await fn();if(!dead&&notice.textContent===t('Đang tải…','Loading…'))msg('')}
  catch(e){if(!dead)handle(e)}
  finally{busy=false;nav.inert=panel.inert=false;wrap.removeAttribute('aria-busy')}
 }
 function applicant(){
  panel.hidden=false;
  const send=btn(t('Yêu cầu quyền chụp ảnh','Request photo access'),()=>run(async()=>{
   const data=await request('photo_request',{});
   if(data.ok!==true||data.cid!==role.cid)throw Error();
   send.disabled=true;send.textContent=t('Đã gửi yêu cầu','Request sent');
   msg(t('Chờ chủ shop xác nhận, sau đó mở lại liên kết này.','Reopen this link once the owner approves.'))
  }));
  panel.append(el('h1',t('Quyền chụp ảnh Grading','Grading photo access')),
   el('strong',t('Mã tài khoản SCM #','SCM account #')+role.cid,'id'),
   el('p',t('Dành cho nhân viên SCM. Gửi yêu cầu và báo mã tài khoản ở trên cho chủ shop để đối chiếu.','For SCM staff. Request access and give the account ID above to the store owner for verification.')),send)
 }
 function counts(){
  queueBtn.textContent=t('Duyệt','Review')+' ('+state.queue.length+')';
  staffBtn.textContent=t('Nhân viên','Staff')+(state.applicants.length?' · '+state.applicants.length:'')
 }
 async function refresh(){
  state=await request('photo_status',{});counts()
 }
 function switchTo(id){
  tab=id;panel.replaceChildren();panel.hidden=id==='camera';camera.hidden=id!=='camera';
  for(const b of nav.children)b.setAttribute('aria-pressed',String(b.dataset.id===id));
  if(id==='staff')staff();else if(id==='review')review()
 }
 function change(id){
  if(id===tab||busy||camera.shadowRoot?.querySelector('main[inert]'))return;
  run(async()=>{if(id!=='camera')await refresh();switchTo(id)})
 }
 function action(op,body,question,success){
  if(busy||!window.confirm(question))return;
  run(async()=>{
   if((await request(op,body)).ok!==true)throw Error();
   await refresh();switchTo(tab);msg(success);notice.scrollIntoView({block:'nearest'})
  })
 }
 function heading(title){
  const h=el('div','','row');
  h.append(el('h1',title),btn(t('Làm mới','Refresh'),()=>run(async()=>{await refresh();switchTo(tab)}),'alt'));panel.append(h)
 }
 function staff(){
  heading(t('Quyền chụp ảnh','Photo access'));
  const box=el('div','','box'),url=el('input');url.readOnly=true;url.value=entry;url.setAttribute('aria-label',t('Liên kết nhân viên','Staff link'));
  const copy=btn(t('Sao chép liên kết','Copy link'),async()=>{
   try{await navigator.clipboard.writeText(entry);copy.textContent=t('Đã sao chép','Copied')}
   catch{url.focus();url.select()}
  },'alt');
  box.append(el('b',t('Gửi liên kết cho nhân viên','Share with staff')),el('p',t('Nhân viên đăng nhập, gửi yêu cầu và báo mã tài khoản cho bạn. Chỉ cấp quyền sau khi đối chiếu đúng mã.','Staff sign in and request access. Check their account ID directly before granting access.')),url,copy);
  panel.append(box,el('p',t('Nhân viên chỉ được tra mã và gửi ảnh. Quyền duyệt ảnh và sửa điểm vẫn thuộc chủ shop.','Staff can look up IDs and submit photos. Only the owner can publish photos or change grades.')));
  for(const [key,label] of [['applicants',t('Đang chờ','Requests')],['staff',t('Đã cấp quyền','Authorized')]]){
   const ids=state[key];panel.append(el('h2',label+' · '+ids.length));
   if(!ids.length)panel.append(el('p',t('Chưa có tài khoản.','No accounts.')));
   for(const cid of ids){
    const row=el('div','','row item');row.append(el('strong','#'+cid));
    const add=(op,text,cls)=>row.append(btn(text,()=>action('photo_'+op,{cid},text+t(' cho tài khoản #',' for account #')+cid+'?',t('Đã cập nhật quyền của #','Updated access for #')+cid),cls));
    if(key==='applicants'){add('grant',t('Cấp quyền','Grant'));add('decline',t('Từ chối','Decline'),'danger')}
    else add('revoke',t('Thu hồi','Revoke'),'danger');
    panel.append(row)
   }
  }
 }
 const date=value=>new Date(value*1000).toLocaleString(en?'en-GB':'vi-VN',{timeZone:'Asia/Ho_Chi_Minh',dateStyle:'short',timeStyle:'short'});
 function review(){
  heading(t('Duyệt ảnh','Review photos'));
  const filter=el('input'),list=el('div'),select=el('select');
  filter.type='search';filter.placeholder=t('Tìm theo mã slab','Search slab IDs');filter.setAttribute('aria-label',filter.placeholder);
  select.setAttribute('aria-label',t('Trạng thái ảnh','Photo status'));
  for(const [k,title] of [['queue',t('Chờ duyệt','Pending')],['published',t('Đã đăng','Published')],['obsolete',t('Tự ẩn do thay đổi kết quả','Hidden after result changes')]]){
   const option=el('option',title+' ('+state[k].length+')');option.value=k;select.append(option)
  }
  const controls=el('div','','filters');controls.append(select,filter);panel.append(controls,list);
  let page=0;
  function render(){
   list.replaceChildren();
   const needle=filter.value.trim().replace(/^#/,'').toUpperCase();
   const matches=state[select.value].filter(r=>r.code.includes(needle));
   if(!matches.length)list.append(el('p',needle?t('Không có mã phù hợp.','No matching IDs.'):t('Chưa có ảnh ở mục này.','No photos here yet.'),'empty'));
   for(const row of matches.slice(page*20,page*20+20)){
    const b=btn('',()=>run(async()=>{
     const data=await request('photo_review',{code:row.code});
     if(data.card?.code!==row.code||data.revision!==row.revision)throw Error('conflict');
     detail(data,renderBack)
    }),'record');
    b.append(el('b',row.code+(row.stale?t(' · Cần chụp lại',' · Retake'):'')+'  ›'));
    if(row.by)b.append(el('span',[row.player,row.grade,'#'+row.by,date(row.time)].filter(Boolean).join(' · ')));
    list.append(b)
   }
   if(matches.length>20){
    const foot=el('div','','row'),prev=btn('←',()=>{page--;render()},'alt'),next=btn('→',()=>{page++;render()},'alt');
    prev.disabled=!page;next.disabled=20*(page+1)>=matches.length;
    foot.append(prev,el('b',(page+1)+' / '+Math.ceil(matches.length/20)),next);list.append(foot)
   }
  }
  const original=[...panel.children];
  function renderBack(){panel.replaceChildren(...original);msg('');filter.focus()}
  filter.oninput=select.onchange=()=>{page=0;render()};render()
 }
 function detail(data,back){
  const {card,revision,pending,published,stale}=data,code=card.code;
  panel.replaceChildren(btn(t('← Danh sách','← All photos'),back,'alt'),el('h1',code+' · '+(pending?t('Chờ duyệt','Pending'):stale?t('Đã ẩn','Hidden'):t('Đã đăng','Published'))),
   el('strong',[card.player,card.grade,card.rating].filter(Boolean).join(' · ')),el('p',[card.series,card.insert].filter(Boolean).join(' · ')),
   el('p','#'+data.by+' · '+date(data.time)+' (VN)'));
  const pair=el('div','','pair');
  for(const [side,title] of [['front',t('Mặt trước','Front')],['back',t('Mặt sau','Back')]]){
   const image=el('img'),b=btn('',()=>{b.classList.toggle('zoom');b.setAttribute('aria-pressed',String(b.classList.contains('zoom')))},'image');
   image.alt=code+' · '+title;image.src='data:image/jpeg;base64,'+data[side];b.append(image,title+' ⤢');pair.append(b)
  }
  panel.append(pair);
  if(stale)panel.append(el('p',t('Thông tin thẻ đã thay đổi. Cần kiểm tra lại và gửi ảnh mới.','The card details changed. Check the slab and submit new photos.'),'note warn'));
  const buttons=el('div','','row');
  if(pending){
   if(published)panel.append(el('p',t('Đây là cặp ảnh mới. Duyệt để thay cả hai ảnh cũ.','Approving this pair replaces both previous images.')));
   if(!stale){
    const verify=el('label'),check=el('input');check.type='checkbox';
    verify.append(check,t('Đúng mã, đúng điểm, đủ mép slab và không lộ thông tin riêng tư.','ID and grade match, full slab visible, no private information.'));
    panel.append(verify);
    const allow=btn(t('Duyệt và đăng','Publish pair'),()=>action('photo_approve',{code,revision},t('Công khai hai ảnh cho ','Publish both photos for ')+code+'?',t('Đã đăng ảnh ','Published ')+code));
    allow.disabled=true;check.onchange=()=>{allow.disabled=!check.checked};buttons.append(allow)
   }
   buttons.append(btn(t('Từ chối ảnh','Reject pair'),()=>action('photo_reject',{code,revision},t('Xóa hai ảnh chờ duyệt của ','Delete pending photos for ')+code+'?',t('Đã từ chối ảnh ','Rejected photos for ')+code),'danger'))
  }
  if(published){
   if(pending)panel.append(link(t('Kiểm tra trang hiện tại ↗','Check public page ↗'),'/grading?cert='+code));
   buttons.append(btn(t('Gỡ ảnh đã đăng','Remove published pair'),()=>action('photo_remove',{code,revision},t('Xóa hai ảnh đã duyệt của ','Delete approved photos for ')+code+'?',t('Đã gỡ ảnh ','Removed photos for ')+code),'danger'))
  }
  panel.append(buttons);panel.scrollIntoView({block:'start'})
 }
 await run(async()=>{
  role=await request('photo_access',{});
  if(dead)return;
  if(role.allowed!==true){applicant();return}
  if(role.owner===true){
   bar.firstChild.replaceWith(link(t('← Quản lý Grading','← Manage grading'),'/grading?manage=1'));
   const add=(id,label)=>{const b=btn(label,()=>change(id));b.dataset.id=id;nav.append(b);return b};
   add('camera',t('Chụp ảnh','Capture'));queueBtn=add('review',t('Duyệt','Review'));staffBtn=add('staff',t('Nhân viên','Staff'));
   await refresh();
   camera.addEventListener('photo-submitted',({detail})=>{
    if(!state.queue.some(item=>item.code===detail.code))state.queue.push({code:detail.code});
    counts()
   })
  }
  const {mountCamera}=await import('./camera.js');
  if(dead)return;
  switchTo('camera');stop=mountCamera(camera,{request,owner:role.owner,en})
 });
 return cleanup
}
