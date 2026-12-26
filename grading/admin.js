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
:focus-visible{outline:3px solid #05a1bc;outline-offset:3px}`;
export async function mount(host){
 if(window.self!==window.top)return;
 const root=host.attachShadow({mode:'open'}), get=id=>root.getElementById(id);
 root.innerHTML='<style>'+style+'</style><main><a href="/grading">← Tra cứu SCM Grading</a><h1>Quản lý kết quả chấm thẻ</h1>'+
 '<div id="summary" hidden></div><div id="stage"></div><div id="progress" role="status"></div><div id="alert" role="alert"></div><div id="again"></div></main>';
 let account='',pending=false,disposed=false,controller,version;
 const stage=get('stage');
 function reset(){
  stage.replaceChildren();get('alert').textContent='';get('again').replaceChildren();get('progress').textContent=''
 }
 window.addEventListener('pagehide',()=>{disposed=true;controller?.abort();root.replaceChildren()},{once:true});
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
  const locked=['session','forbidden','conflict'].includes(reason);
  if(locked||op==='publish'||op==='status'){
   reset();get('summary').hidden=true;
   get('again').innerHTML=locked&&reason!=='conflict'?
    '<a href="/account/login?returnUrl=%2Fgrading%3Fmanage%3D1">Đăng nhập SCM</a>':'<a href="/grading?manage=1">Tải lại trang</a>'
  }
  get('alert').textContent=op==='publish'&&!locked?errors.uncertain:
    Object.hasOwn(errors,reason)?errors[reason]:errors.service
 }
 async function run(op,source){
  if(disposed||pending)return;
  pending=true;
  stage.inert=true;get('alert').textContent='';
  get('progress').textContent=op==='status'?'Đang kiểm tra quyền quản lý…':op==='preview'?'Đang kiểm tra bảng kết quả…':'Đang công bố…';
  try{
   const body=source?await source():{};
   if(disposed)return;
   const result=await request(op,body);
   if(disposed)return;
   reset();
   if(op==='preview')report(result,body.rows);
   else form(result,op==='publish')
  }catch(error){
   if(!disposed){get('progress').textContent='';warn(error,op)}
  }finally{pending=false;stage.inert=false}
 }
 function form(data,saved){
  version=data.version;
  if(!Number.isSafeInteger(data.count)||version==null)fail('service');
  const when=data.updated&&new Date(Number(data.updated)*1000);
  const stamp=when&&Number.isFinite(when.getTime())? ' · Cập nhật '+when.toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'})+' (giờ Việt Nam)':'';
  get('summary').textContent=data.count.toLocaleString('vi-VN')+' mã đang tra cứu được'+stamp+(data.slabOnly?' · Chỉ đăng thẻ đã đánh dấu SLABED':'');
  get('summary').hidden=false;
  stage.innerHTML='<section><h2>Nhập toàn bộ bảng GRADE RESULT</h2>'+
   '<p>Trong Google Sheets, chọn trang GRADE RESULT rồi tải xuống dưới dạng CSV. Bạn cũng có thể sao chép từ ô A1 đến hết cột M của dòng cuối, bao gồm cả hai dòng tiêu đề.</p>'+
   '<p><b>Mỗi lần công bố sẽ thay toàn bộ danh sách tra cứu.</b> Các mã không có trong bảng mới hoặc không hợp lệ sẽ bị gỡ. File Google Sheets gốc vẫn giữ nguyên.</p>'+
   '<label for="csv"><b>Chọn tệp CSV UTF-8 để kiểm tra</b></label><input id="csv" type="file" accept=".csv,text/csv">'+
   '<label for="paste"><b>Hoặc dán bảng từ Google Sheets</b></label><textarea id="paste" autocomplete="off" spellcheck="false" placeholder="Dán để xem trước. Dữ liệu chưa được công bố."></textarea>'+
   '<p><small>Trình duyệt loại bỏ ghi chú, mã khách, cột thiết kế và liên kết ảnh trước khi gửi. Kiểm tra để các cột thông tin thẻ không chứa thông tin khách hàng.</small></p></section>';
  if(saved)get('progress').textContent='Đã công bố bản cập nhật. Bạn có thể tra cứu ngay.';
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
  get('back').onclick=()=>run('status');
  get('commit').onclick=()=>{if(enabled())run('publish',()=>({version,rows,digest:data.digest,confirm:'publish'}))}
 }
 await run('status')
}
