// The owner may paste a full GRADE RESULT sheet. Parse it locally. Never send
// the file, notes, customer identifiers, design status or private photo links.
const api='https://scm-ai-manager.onrender.com/scm/';
const headings=['ID SLAB','NOTE','MÃ KHÁCH','QUY ĐỔI','ĐIỂM','CENTER&SURFACE','EDGES','CORNERS','DES','SLABED','LOẠI INSERT','TÊN CẦU THỦ','TÊN DÒNG + NĂM'];
const publicFields=[0,3,4,5,6,7,9,10,11,12];
const errors={
 headers:'Cần đúng hai dòng tiêu đề của GRADE RESULT và đủ cột A đến M. Hãy xuất lại toàn bộ trang tính này.',
 format:'Không đọc được định dạng. Dùng CSV UTF-8 do Google Sheets xuất hoặc dán ô trực tiếp từ trang tính.',
 size:'Bảng quá lớn. Hãy kiểm tra xem bạn đã chọn đúng trang GRADE RESULT chưa.',
 empty:'Không có mã hợp lệ để cập nhật. Dữ liệu hiện tại được giữ nguyên.',
 session:'Hãy đăng nhập bằng tài khoản chủ cửa hàng để tiếp tục.',
 forbidden:'Tài khoản này không được cấp quyền quản lý kết quả.',
 paired:'Google Sheets đã được kết nối. Tải lại trang để xem trạng thái đồng bộ.',
 conflict:'Đã có bản cập nhật mới. Tải lại trang rồi kiểm tra lại bảng trước khi công bố.',
 service:'Chưa thể kết nối. Hãy tải lại trang và kiểm tra lại dữ liệu.',
 uncertain:'Chưa xác nhận được kết quả công bố. Hãy tải lại trang để kiểm tra trước khi thao tác tiếp.'
};
const issueLabels={
 invalid_text:'Kiểm tra thông tin thẻ',draft:'Chưa có điểm',
 duplicate:'Mã trùng',invalid_code:'Mã không hợp lệ',invalid_score:'Điểm không hợp lệ',
 incomplete:'Thiếu thông tin',missing:'Thiếu dữ liệu',slab:'Chưa đánh dấu SLABED',
 not_slabbed:'Chưa đánh dấu SLABED',invalid_grade:'Điểm không hợp lệ',
 grade:'Kiểm tra điểm',code:'Kiểm tra mã',metadata:'Thiếu thông tin thẻ',
 missing_card:'Thiếu thông tin thẻ',ungraded:'Chưa có điểm',score:'Kiểm tra điểm'
};
const reviewFields=[
 ['player','Cầu thủ'],['series','Dòng thẻ và năm'],['insert','Loại insert'],
 ['grade','Điểm tổng'],['rating','Xếp loại'],['surface','Bề mặt & căn chỉnh'],['edges','Cạnh'],['corners','Góc']
];
const localTime=seconds=>new Date(seconds*1000).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'});
function element(tag,text){
 const node=document.createElement(tag);
 node.textContent=text;
 return node
}
function fail(code){throw Error(code)}
function clean(s){return (s||'').normalize('NFC').trim().replace(/\s+/g,' ')}
function parse(raw,sep){
 if(raw.length>6000000)fail('size');
 const s=raw.replace(/^\uFEFF/,'').replace(/\r\n?/g,'\n');
 const rows=[];
 let record=[],field='',quoted=false,closed=false,number=0;
 function cell(){
  if(record.length<13)record.push(field.trim());
  field='';closed=false
 }
 function end(){
  cell();number++;
  if(number===2){
   if(!headings.every((name,i)=>clean(record[i]).toUpperCase()===name))fail('headers')
  }else if(number>2&&record[0]){
   const out=publicFields.map(i=>record[i]||'');
   if(out.some(v=>v.length>500))fail('format');
   rows.push([number,...out])
  }
  record=[]
 }
 for(let i=0;i<s.length;i++){
  const c=s[i];
  if(quoted){
   if(c!=='"')field+=c;
   else if(s[i+1]==='"'){field+='"';i++}
   else{quoted=false;closed=true}
  }else if(c===sep)cell();
  else if(c==='\n')end();
  else if(closed)fail('format');
  else if(c==='"'){if(field)fail('format');quoted=true}
  else field+=c
 }
 if(quoted)fail('format');
 if(record.length||field||closed)end();
 if(number<2)fail('headers');
 if(!rows.length)fail('empty');
 return rows
}
const style=`
:host{display:block;color:#0d253b;background:#f4f7fa;font:15px/1.55 system-ui,sans-serif;overflow-wrap:anywhere}
*{box-sizing:border-box}main{width:min(950px,100%);margin:auto;padding:28px 16px 52px}a{color:#056489;text-decoration:none;font-weight:650}
h1{font-size:clamp(24px,4vw,36px);letter-spacing:-.03em;margin:10px 0}h2{font-size:20px;margin:0 0 10px}
section{background:#fff;border:1px solid #dce5ee;border-radius:15px;margin:18px 0;padding:clamp(16px,4vw,26px)}
#summary{background:#0b263e;color:white;padding:15px 20px;border-radius:12px;border-left:5px solid #38cadf}
p{margin:8px 0}small{color:#425e74;font-size:13px}textarea,input,button{font:inherit;max-width:100%}
textarea{display:block;width:100%;resize:vertical;background:#f5fafe;border:1px dashed #8da8bf;border-radius:10px;min-height:70px;padding:12px}
input[type=file]{width:100%;font-size:14px}button,::file-selector-button{background:#045c94;border:0;border-radius:9px;font-weight:650;padding:11px 16px;cursor:pointer;color:white}
button:disabled{opacity:.45;cursor:default}button.alt{background:#edf4f9;color:#123e60}label{display:block;margin:15px 0 7px}input[type=checkbox]{width:18px;height:18px;vertical-align:middle;accent-color:#045c94}
#metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(116px,1fr));gap:8px}
#metrics div{background:#f1f7fa;border-radius:8px;padding:10px;font-size:14px}strong{display:block;font-size:24px}
#remove,[role=alert]:not(:empty){background:#fff3e4;color:#8a3400;padding:12px;border-radius:10px;margin:14px 0}
details{max-height:210px;overflow:auto;padding:12px 0}summary{cursor:pointer;color:#056489;font-weight:650}
.actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:18px}#progress{color:#005f63;font-weight:650}
.line{display:flex;align-items:center;flex-wrap:wrap;justify-content:space-between;gap:8px}
.line h2{margin:0}.line button{padding:9px 12px;font-size:14px}
#sync-state{color:#066452;font-weight:650}#sync-state.caution{color:#964400}
#sync-meta{font-variant-numeric:tabular-nums}#sync h3{font-size:17px;margin:18px 0 8px}
#saved{color:#005f63;font-weight:650}#saved:empty{display:none}
#queue details{max-height:none;overflow:visible;border-top:1px solid #dce5ee}
#queue summary{padding:4px 0}#queue label{margin:10px 0}
#queue table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:14px}
#queue th,#queue td{text-align:left;vertical-align:top;padding:8px;border-bottom:1px solid #e4edf3}
#queue th{color:#37566d;font-weight:600}#queue td:last-child{background:#e7f8f5;color:#00554a;font-weight:650}
#paging{margin-top:12px}#paging:empty{display:none}
#manual{padding:0;max-height:none;overflow:visible}#manual summary{font-size:17px}#manual b{color:#744000}
#queue{margin-top:10px}
#pairing{background:#f2f7fb;padding:14px;border-radius:10px;margin-top:12px}
#pairing p{margin:0 0 10px}#pair-info{display:block;margin-top:10px;font-weight:650}
@media(max-width:480px){#queue th,#queue td{padding:6px 3px;font-size:13px}}
:focus-visible{outline:3px solid #05a1bc;outline-offset:3px}`;
export async function mount(host){
 if(window.self!==window.top)return;
 const root=host.attachShadow({mode:'open'}), get=id=>root.getElementById(id);
 root.innerHTML='<style>'+style+'</style><main><a href="/grading">← Tra cứu SCM Grading</a><h1>Quản lý kết quả chấm thẻ</h1>'+
 '<div id="summary" hidden></div><div id="stage"></div><div id="progress" role="status"></div><div id="alert" role="alert"></div><div id="again"></div></main>';
 let account='',pending=false,disposed=false,controller,version,page=0;
 let pairToken='',pairUntil=0,pairTimer,pairEpoch=0;
 const stage=get('stage');
 function forgetPair(){
  clearTimeout(pairTimer);pairToken='';pairUntil=0;pairEpoch++
 }
 function reset(){
  forgetPair();
  stage.replaceChildren();get('alert').textContent='';get('again').replaceChildren();get('progress').textContent=''
 }
 window.addEventListener('pagehide',()=>{disposed=true;forgetPair();controller?.abort();root.replaceChildren()},{once:true});
 window.addEventListener('pageshow',ev=>{if(ev.persisted&&disposed)location.reload()});
 async function request(op,body){
  controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),45000);
  const options={signal:controller.signal,cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'};
  async function post(endpoint,data){
   const r=await fetch(api+endpoint,{...options,method:'POST',credentials:'omit',headers:{'content-type':'application/json'},body:JSON.stringify(data)});
   const result=await r.json();
   if(!r.ok||result.error)fail(result.error||'service');
   return result
  }
  try{
   const {challenge,pages}=await post('auction/v1',{op:'challenge'});
   if(!/^[a-f0-9]{48}$/.test(challenge)||!Array.isArray(pages)||pages.length!==2||pages[0]===pages[1]||
      !pages.every(n=>Number.isInteger(n)&&n>=100000000&&n<900000000))fail('service');
   const responses=await Promise.all(pages.map(async n=>{
    const r=await fetch('/dau-gia?page='+n,{...options,credentials:'same-origin'});
    if(!r.ok)fail('session');
    const token=(await r.text()).match(/<template id="sl-proof">([0-9]+\.[0-9]+\.[a-f0-9]{64})<\/template>/i)?.[1];
    if(!token)fail('session');
    if(!account)account=token.split('.')[0];
    if(!token.startsWith(account+'.'+n+'.'))fail('session');
    return token
   }));
   if(disposed)fail('session');
   return await post('grading/manage',{op,...body,proof:{challenge,responses}})
  }finally{clearTimeout(timeout)}
 }
 function warn(error,op){
  if(disposed)return;
  const reason=error.message;
  const locked=['session','forbidden','conflict','paired'].includes(reason);
  const write=op==='publish'||op==='sync_approve';
  if(locked||write||op==='sync_status'||op==='sync_setup'){
   reset();get('summary').hidden=true;
   get('again').innerHTML=['session','forbidden'].includes(reason)?
    '<a href="/account/login?returnUrl=%2Fgrading%3Fmanage%3D1">Đăng nhập SCM</a>':'<a href="/grading?manage=1">Tải lại trang</a>'
  }
  get('alert').textContent=write&&!locked?errors.uncertain:
    Object.hasOwn(errors,reason)?errors[reason]:errors.service
 }
 async function run(op,source){
  if(disposed||pending)return;
  pending=true;
  stage.inert=true;get('alert').textContent='';
  get('progress').textContent=op==='sync_status'?'Đang tải kết quả đồng bộ…':op==='sync_setup'?'Đang tạo mã kết nối…':op==='preview'?'Đang kiểm tra bảng kết quả…':'Đang công bố…';
  try{
   const body=source?await source():{};
   if(disposed)return;
   let result=await request(op,body);
   if(op==='publish'&&!disposed)result=await request('sync_status',{});
   if(disposed)return;
   if(op==='sync_setup'){
    get('progress').textContent='';
    if(typeof result.token!=='string'||!/^[a-f0-9]{64}$/.test(result.token))fail('service');
    forgetPair();pairToken=result.token;pairUntil=Date.now()+60000;
    pairTimer=setTimeout(expirePair,60000);
    await copyPair();return
   }
   reset();
   if(op==='preview')report(result,body.rows);
   else form(result,op==='publish'?'Đã công bố toàn bộ bảng kết quả.':op==='sync_approve'?'Đã công bố thay đổi cho '+body.code+'.':'')
  }catch(error){
   if(!disposed){get('progress').textContent='';warn(error,op)}
  }finally{pending=false;stage.inert=false}
 }
 function expirePair(){
  forgetPair();
  if(disposed||!get('pair-copy'))return;
  get('pair-copy').hidden=true;
  get('pair-create').hidden=false;
  get('pair-info').textContent='Đã hết 60 giây để sao chép. Hãy tạo mã mới.'
 }
 async function copyPair(){
  if(disposed||!pairToken||Date.now()>=pairUntil){expirePair();return}
  const epoch=pairEpoch,create=get('pair-create'),copy=get('pair-copy'),info=get('pair-info');
  create.hidden=true;copy.disabled=true;
  try{
   await navigator.clipboard.writeText(pairToken);
   if(disposed||epoch!==pairEpoch)return;
   forgetPair();
   info.textContent='Đã sao chép mã. Dán ngay vào thuộc tính SCM_PAIR của dự án riêng rồi chạy caiDat.';
   copy.hidden=true;create.hidden=false;create.textContent='Tạo mã khác'
  }catch{
   if(disposed||epoch!==pairEpoch)return;
   copy.hidden=false;copy.disabled=false;
   info.textContent='Hãy cho phép trình duyệt ghi vào bộ nhớ tạm và bấm sao chép trong 60 giây từ lúc tạo mã.'
  }
 }
 function syncPanel(data,saved){
  const {enabled,lastSync,added,skipped,pending:items,revision}=data;
  if(typeof enabled!=='boolean'||!Array.isArray(items)||![lastSync,added,skipped].every(n=>Number.isSafeInteger(n)&&n>=0))fail('service');
  const stale=lastSync&&Date.now()/1000-lastSync>1200;
  const state=get('sync-state');
  state.classList.toggle('caution',!enabled||!lastSync||!!stale);
  state.textContent=!enabled?'Chưa bật đồng bộ tự động':!lastSync?'Chưa nhận dữ liệu lần đầu':
   stale?'Hơn 20 phút chưa nhận dữ liệu mới':'Đồng bộ tự động mỗi 5 phút';
  if(lastSync)get('sync-meta').textContent='Lần gần nhất '+localTime(lastSync)+' (giờ Việt Nam) · Thêm '+added+' mã · Bỏ qua '+skipped+' dòng';
  get('refresh').onclick=()=>run('sync_status');
  if(!enabled){
   get('pairing').hidden=false;
   get('pair-create').onclick=e=>{
    if(e.isTrusted&&!pending){
     get('pair-info').textContent='Đang tạo mã kết nối…';
     run('sync_setup')
    }
   };
   get('pair-copy').onclick=e=>{if(e.isTrusted&&!pending)copyPair()}
  }else get('pairing').remove();
  get('saved').textContent=saved;
  get('waiting').textContent=items.length?items.length+' mã chờ duyệt':'Không có thay đổi chờ duyệt';
  get('manual').open=!enabled;
  get('review-help').hidden=!items.length;
  if(!items.length)return;
  if(!revision)fail('service');
  const queue=get('queue'),paging=get('paging'),limit=10,pages=Math.ceil(items.length/limit);
  function draw(index){
   page=Math.max(0,Math.min(index,pages-1));
   queue.replaceChildren();paging.replaceChildren();
   for(const entry of items.slice(page*limit,(page+1)*limit)){
    const {code,old,new:next}=entry;
    if(!/^(SCGR|SGCR)[0-9]{1,10}$/.test(code)||old?.code!==code||next?.code!==code)fail('service');
    const detail=document.createElement('details');
    detail.append(element('summary',code+' · '+old.player),element('small',old.series+(old.insert?' · '+old.insert:'')));
    const table=document.createElement('table');
    table.setAttribute('aria-label','Thay đổi của '+code);
    const head=table.createTHead().insertRow();
    for(const name of ['Thông tin','Trên web','Trong bảng']){
     const th=element('th',name);th.scope='col';head.append(th)
    }
    const body=table.createTBody();
    for(const [field,name] of reviewFields){
     if(old[field]===next[field])continue;
     const row=body.insertRow(),th=element('th',name);th.scope='row';
     row.append(th,element('td',old[field]||'—'),element('td',next[field]||'—'))
    }
    if(!body.rows.length)fail('service');
    const check=document.createElement('input'),label=document.createElement('label');
    check.type='checkbox';check.autocomplete='off';
    label.append(check,' Tôi đã kiểm tra và đồng ý cập nhật '+code+'.');
    const approve=element('button','Duyệt '+code);
    approve.disabled=true;
    check.onchange=()=>{approve.disabled=!check.checked};
    approve.onclick=()=>{if(check.checked)run('sync_approve',()=>({code,revision}))};
    detail.append(table,label,approve);queue.append(detail)
   }
   if(pages>1){
    const back=element('button','Trước'),more=element('button','Sau');
    back.className=more.className='alt';
    back.disabled=page===0;more.disabled=page===pages-1;
    function turn(i){draw(i);get('waiting').scrollIntoView({block:'center'})}
    back.onclick=()=>turn(page-1);more.onclick=()=>turn(page+1);
    paging.append(back,element('small','Trang '+(page+1)+' / '+pages),more)
   }
  }
  draw(page)
 }
 function form(data,saved){
  version=data.version;
  if(!Number.isSafeInteger(data.count)||version==null)fail('service');
  const stamp=data.updated?' · Cập nhật '+localTime(data.updated)+' (giờ Việt Nam)':'';
  get('summary').textContent=data.count.toLocaleString('vi-VN')+' mã đang tra cứu được'+stamp+(data.slabOnly?' · Chỉ đăng thẻ đã đánh dấu SLABED':'');
  get('summary').hidden=false;
  stage.innerHTML='<section><div class="line"><h2>Ảnh Grading</h2><a href="/grading?manage=1&amp;photos=1">Chụp và duyệt ảnh →</a></div><p>Chụp hai mặt slab, tự cắt nền và cấp quyền cho nhân viên.</p></section>'+
   '<section id="sync"><div class="line"><h2>Đồng bộ Google Sheets</h2><button id="refresh" class="alt">Làm mới</button></div>'+
   '<p id="sync-state"></p><small id="sync-meta"></small>'+
   '<div id="pairing" hidden><p><b>Kết nối Google Sheets</b></p>'+
   '<p>Trong dự án Google Apps Script riêng tư, mở phần Cài đặt dự án, thêm thuộc tính tập lệnh <b>SCM_PAIR</b>, dán mã vào ô giá trị và lưu. Chạy hàm <b>caiDat</b>, sau đó quay lại đây và bấm Làm mới.</p>'+
   '<p><small>Mã dùng một lần trong 1 giờ. Tạo mã mới sẽ vô hiệu hóa mã trước. Giữ kín mã này, không dán vào bảng tính hoặc gửi qua tin nhắn.</small></p>'+
   '<button id="pair-create">Tạo và sao chép mã kết nối</button><button id="pair-copy" hidden>Sao chép mã vừa tạo</button>'+
   '<small id="pair-info" role="status"></small></div>'+
   '<p>SCM tự đăng mã mới đủ thông tin và điểm hợp lệ. Hệ thống bỏ qua dòng trùng mã, thiếu điểm hoặc sai điểm. Nếu xóa dòng trong bảng, kết quả đã công bố vẫn hiển thị trên web.</p>'+
   '<h3 id="waiting"></h3><p id="saved" role="status"></p>'+
   '<small id="review-help">Chọn mã để so sánh. Thông tin thẻ trên web chỉ thay đổi khi bạn duyệt. Nếu dữ liệu chưa đúng, hãy sửa trong Google Sheets và chờ lần đồng bộ tiếp theo.</small>'+
   '<div id="queue"></div><div class="line" id="paging"></div></section>'+
   '<section><details id="manual"><summary>Nhập thủ công toàn bộ bảng GRADE RESULT</summary>'+
   '<p>Trong Google Sheets, chọn trang GRADE RESULT rồi tải xuống dưới dạng CSV. Bạn cũng có thể sao chép từ ô A1 đến hết cột M của dòng cuối, bao gồm cả hai dòng tiêu đề.</p>'+
   '<p><b>Nhập thủ công sẽ thay toàn bộ danh sách tra cứu, kể cả điểm đang chờ duyệt.</b> Mã thiếu trong bảng mới hoặc không hợp lệ sẽ bị gỡ. Để khôi phục các mã này, bạn cần nhập lại thủ công. Bảng Google Sheets gốc vẫn giữ nguyên.</p>'+
   '<label for="csv"><b>Chọn tệp CSV UTF-8 để kiểm tra</b></label><input id="csv" type="file" accept=".csv,text/csv">'+
   '<label for="paste"><b>Hoặc dán bảng từ Google Sheets</b></label><textarea id="paste" autocomplete="off" spellcheck="false" placeholder="Dán để xem trước. Dữ liệu chưa được công bố."></textarea>'+
   '<p><small>Trình duyệt loại bỏ ghi chú, mã khách, cột thiết kế và liên kết ảnh trước khi gửi. Kiểm tra để các cột thông tin thẻ không chứa thông tin khách hàng.</small></p></details></section>';
  syncPanel(data,saved);
  if(saved)get('saved').scrollIntoView({block:'nearest'});
  get('csv').onchange=e=>{
   const file=e.target.files[0];e.target.value='';
   if(!file)return;
   run('preview',async()=>{
    if(file.size>6000000)fail('size');
    if(!/\.csv$/i.test(file.name))fail('format');
    let raw;
    try{raw=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())}catch{fail('format')}
    return {version,rows:parse(raw,',')}
   })
  };
  const paste=get('paste');
  paste.onbeforeinput=e=>e.preventDefault();
  paste.ondrop=e=>e.preventDefault();
  paste.onpaste=e=>{
   e.preventDefault();e.stopPropagation();
   const raw=e.clipboardData?.getData('text/plain')||'';
   run('preview',()=>({version,rows:parse(raw,'\t')}))
  }
 }
 function report(data,rows){
  const metrics=[['total','Sẽ hiển thị'],['created','Thêm mới'],['updated','Sửa đổi'],['unchanged','Giữ nguyên'],['removed','Gỡ khỏi web'],['skipped','Bỏ qua']];
  if(!data.digest||!metrics.every(([key])=>Number.isSafeInteger(data[key])&&data[key]>=0))fail('service');
  stage.innerHTML='<section><h2>Kiểm tra trước khi công bố</h2><div id="metrics"></div>'+
   '<div id="remove" hidden></div><div id="notes"></div>'+
   '<label><input id="approve" type="checkbox"> Tôi đã kiểm tra kết quả và đồng ý thay toàn bộ danh sách tra cứu.</label>'+
   '<label id="accept" hidden><input id="drops" type="checkbox"> <span id="acceptText"></span></label>'+
   '<div class="actions"><button id="commit" disabled>Công bố kết quả</button><button id="back" class="alt">Chọn bảng khác</button></div></section>';
  for(const [key,title] of metrics){
   const tile=document.createElement('div'),value=document.createElement('strong');
   value.textContent=data[key].toLocaleString('vi-VN');tile.append(value,title);get('metrics').append(tile)
  }
  if(data.removed){
   get('remove').hidden=get('accept').hidden=false;
   get('remove').textContent='Có '+data.removed+' mã đang hiển thị sẽ bị gỡ. Nếu bạn chỉ dán một phần bảng, hãy chọn lại toàn bộ dữ liệu.';
   get('acceptText').textContent='Tôi đồng ý gỡ '+data.removed+' mã khỏi trang tra cứu.'
  }
  if(data.issues?.length){
   const detail=document.createElement('details'),summary=document.createElement('summary'),list=document.createElement('ul');
   summary.textContent='Xem các dòng cần kiểm tra ('+data.issues.length+')';
   for(const entry of data.issues){
    const li=document.createElement('li');
    li.textContent='Dòng '+entry.row+' · '+(Object.hasOwn(issueLabels,entry.reason)?issueLabels[entry.reason]:'Kiểm tra lại dữ liệu thẻ');
    list.append(li)
   }
   detail.append(summary,list);get('notes').append(detail)
  }
  const enabled=()=>data.total>0&&get('approve').checked&&(!data.removed||get('drops').checked);
  get('approve').onchange=get('drops').onchange=()=>{get('commit').disabled=!enabled()};
  get('back').onclick=()=>run('sync_status');
  get('commit').onclick=()=>{if(enabled())run('publish',()=>({version,rows,digest:data.digest,confirm:'publish'}))}
 }
 const params=new URLSearchParams(location.search);
 if(params.get('photos')==='1'){
  try{
   const {mountPhotos}=await import('./photos.js');
   if(disposed)return;
   const container=document.createElement('div');
   root.replaceChildren(container);
   const cleanup=await mountPhotos(container,{request,en:params.get('lang')==='en'});
   if(disposed)cleanup();else window.addEventListener('pagehide',cleanup,{once:true})
  }catch{
   if(!disposed)root.innerHTML='<style>'+style+'</style><main>Chưa tải được công cụ chụp ảnh. <a href="/grading?manage=1&amp;photos=1">Tải lại</a></main>'
  }
  return
 }
 await run('sync_status')
}
