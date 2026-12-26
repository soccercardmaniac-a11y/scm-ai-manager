// Only offline fixtures; no Google or Sapo traffic and no production identifiers.
const {before,after,test}=require('node:test'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path');
const js=fs.readFileSync(path.join(__dirname,'../admin.js'),'utf8');
const headers={'access-control-allow-origin':'https://shop.test','access-control-allow-methods':'POST,OPTIONS','access-control-allow-headers':'content-type'};
const fields=['ID SLAB','NOTE','MÃ KHÁCH','QUY ĐỔI','ĐIỂM','CENTER&SURFACE','EDGES','CORNERS','DES','SLABED','LOẠI INSERT','TÊN CẦU THỦ','TÊN DÒNG + NĂM','drive ảnh'];
const record=['SCGR101','SECRET\nNOTE','SECRET ACCOUNT','MT','9','9,5','9','8,5','SECRET STATUS','x','Retro','Test "A", B','2024 Chrome','SECRET LINK'];
function change(i=0){
 const code='SCGR'+(100+i),old={code,rating:'MT',grade:'9',surface:'9',edges:'9',corners:'9',insert:'',player:'Test player',series:'2025 Test'};
 return {code,old,new:{...old,rating:'NM-MT',grade:'8.5',edges:'8',insert:'<b>Example</b>'}}
}
const status=(changes=[],overrides={})=>({
 count:1,version:'old',updated:1750000000,slabOnly:false,enabled:true,lastSync:Math.floor(Date.now()/1000),
 added:2,skipped:3,pending:changes,revision:'fixture-v1',...overrides
});
const fixture=(sep=',')=>'\uFEFF'+[['','SCM GRADE'],fields,record,[],['SCGR102','SECRET']].map(row=>row.map(x=>x.includes(sep)||/["\n]/.test(x)?'"'+x.replaceAll('"','""')+'"':x).join(sep)).join('\r\n');
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{await browser?.close()});
async function setup(t,opts={}){
 const p=await browser.newPage({viewport:{width:320,height:780}}),calls=[],errs=[];
 const fake=require('node:crypto').randomBytes(32).toString('hex');
 if(opts.clipboard){
  await p.addInitScript(({mode,fake})=>{
   window.copies=0;window.correct=true;
   Object.defineProperty(navigator,'clipboard',{value:{writeText:async value=>{
    window.copies++;window.correct=window.correct&&value===fake;
    if(mode==='deny'||(mode==='retry'&&window.copies===1))throw Error('clipboard unavailable')
   }}})
  },{mode:opts.clipboard,fake})
 }
 p.setDefaultTimeout(4000);
 p.on('pageerror',e=>errs.push(e.message));
 t.after(async()=>{await p.close();assert.deepEqual(errs,[])});
 const pages=[111111111,555555555],challenge='a'.repeat(48);
 await p.route('**/*',route=>{
  const req=route.request(),url=new URL(req.url());
  if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/grading')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><div id="root"></div><script type="module">import {mount} from "/admin.js";mount(document.querySelector("#root"))</script>'});
  if(url.pathname==='/admin.js')return route.fulfill({contentType:'text/javascript',body:js});
  if(url.pathname==='/dau-gia'){
   const n=Number(url.searchParams.get('page'));
   if(pages.includes(n))return route.fulfill({contentType:'text/html',body:opts.guest?'':('<template id="sl-proof">'+(opts.id||'77')+'.'+n+'.'+'a'.repeat(64)+'</template>')})
  }
  if(url.pathname==='/scm/auction/v1'&&req.postDataJSON().op==='challenge')return route.fulfill({headers,json:{challenge,pages}});
  if(url.pathname==='/scm/grading/manage'){
   const b=req.postDataJSON();
   if(req.headers()['referer']||req.headers()['cookie']||JSON.stringify(b).includes('SECRET')||JSON.stringify(b).includes(fake))errs.push('privacy');
   calls.push(b);
   if(opts.forbidden)return route.fulfill({headers,status:403,json:{error:'forbidden'}});
   if(b.op==='preview')return route.fulfill({headers,json:{created:1,updated:0,unchanged:0,removed:1,skipped:1,total:1,digest:'fixture',issues:[{row:5,reason:'draft'}]}});
   if(b.op==='publish'&&opts.conflict)return route.fulfill({headers,status:409,json:{error:'conflict'}});
   if(b.op==='publish')return route.fulfill({headers,json:{count:1,version:'new',updated:1750000000,slabOnly:false}});
   if(b.op==='sync_status')return route.fulfill({headers,json:opts.status||status()});
   if(b.op==='sync_setup'){
    if(opts.paired)return route.fulfill({headers,status:409,json:{error:'paired'}});
    return route.fulfill({headers,json:{token:fake}})
   }
   if(b.op==='sync_approve'){
    if(opts.conflict)return route.fulfill({headers,status:409,json:{error:'conflict'}});
    if(opts.error)return route.fulfill({headers,status:503,json:{error:'service'}});
    opts.status=status(opts.status.pending.filter(c=>c.code!==b.code),{version:'new',revision:'fixture-v2'});
    return route.fulfill({headers,json:opts.status})
   }
  }
  errs.push(url.pathname);return route.abort()
 });
 await p.goto('https://shop.test/grading?manage=1');
 const upload=async(value=fixture())=>{
  if(!await p.locator('#manual').evaluate(el=>el.open))await p.locator('#manual summary').click();
  await p.locator('#csv').setInputFiles({name:'result.csv',mimeType:'text/csv',buffer:Buffer.from(value)})
 };
 const invisible=()=>p.evaluate(value=>{
  const root=document.querySelector('#root').shadowRoot;
  return [document.documentElement.outerHTML,root.innerHTML,JSON.stringify(localStorage),JSON.stringify(sessionStorage),document.cookie,
   ...Array.from(root.querySelectorAll('input,textarea'),el=>el.value)].every(s=>!s.includes(value))
 },fake);
 return {p,calls,upload,invisible}
}
test('CSV with UTF-8 BOM, multiline cells, empty rows, quotes and commas. Preview is private and removal requires separate confirmation',async t=>{
 const {p,calls,upload}=await setup(t);
 await upload();await p.locator('#commit').waitFor();
 assert.deepEqual(calls.map(c=>c.op),['sync_status','preview']);
 assert.deepEqual(calls[1].rows,[[3,'SCGR101','MT','9','9,5','9','8,5','x','Retro','Test "A", B','2024 Chrome'],[5,'SCGR102','','','','','','','','','']]);
 assert.equal(calls[1].version,'old');
 await p.locator('summary').click();await p.getByText('Dòng 5 · Chưa có điểm').waitFor();
 assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await p.locator('#approve').check();assert.equal(await p.locator('#commit').isEnabled(),false);
 await p.locator('#drops').check();await p.locator('#commit').click();await p.getByText(/Đã công bố/).waitFor();
 assert.equal(calls.length,4);
 assert.equal(calls[3].op,'sync_status');
 assert.deepEqual(calls[2],{...calls[1],op:'publish',digest:'fixture',confirm:'publish'});
 await p.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pagehide')));
 assert.equal(await p.locator('#csv').count(),0)
});
test('Reject shifted headers and malformed CSV locally. Paste private TSV. Changing account blocks publishing.',async t=>{
 const opts={}, {p,calls,upload}=await setup(t,opts);
 await upload(fixture().replace('ĐIỂM','OTHER'));await p.getByText(/Cần đúng hai/).waitFor();
 await p.getByText(/Nhập thủ công sẽ thay toàn bộ/).waitFor();
 await upload(fixture()+'"');await p.getByText(/Không đọc được/).waitFor();
 assert.equal(calls.length,1);
 await p.locator('#paste').evaluate((el,data)=>{
   const clipboardData=new DataTransfer();clipboardData.setData('text/plain',data);
   el.dispatchEvent(new ClipboardEvent('paste',{clipboardData,bubbles:true,cancelable:true}))
 },fixture('\t'));
 await p.locator('#commit').waitFor();
 assert.equal(calls[1].rows[0][4],'9,5');
 opts.id='99';
 await p.locator('#approve').check();await p.locator('#drops').check();await p.locator('#commit').click();
 await p.getByText(/Hãy đăng nhập/).waitFor();assert.equal(await p.locator('#commit').count(),0);
 assert.equal(calls.length,2)
});
test('No import control until owner authorization. Reject stale publish without retry.',async t=>{
 for(const opts of [{guest:true},{forbidden:true}]){
  const {p,calls}=await setup(t,opts);
  await p.getByText('Đăng nhập SCM').waitFor();assert.equal(await p.locator('#csv').count(),0);
  assert.equal(calls.length,opts.guest?0:1)
 }
 const {p,calls,upload}=await setup(t,{conflict:true});
 await upload();await p.locator('#approve').check();await p.locator('#drops').check();await p.locator('#commit').click();
 await p.getByText(/Đã có bản cập nhật/).waitFor();
 assert.equal(await p.locator('#commit').count(),0);assert.equal(calls.length,3)
});
test('Sync status, private diff and single confirmed update. Uses fresh revision and version after approval.',async t=>{
 const {p,calls,upload}=await setup(t,{status:status([change(),change(1)])});
 await p.getByText('Đồng bộ tự động mỗi 5 phút').waitFor();
 await p.getByText(/Thêm 2 mã · Bỏ qua 3 dòng/).waitFor();
 await p.getByText('2 mã chờ duyệt').waitFor();
 assert.ok(!await p.locator('#csv').isVisible());
 await p.getByText('SCGR100 · Test player').click();
 const rows=p.locator('#queue details[open] tbody tr');
 assert.deepEqual(await rows.allTextContents(),['Loại insert—<b>Example</b>','Điểm tổng98.5','Xếp loạiMTNM-MT','Cạnh98']);
 assert.equal(await p.locator('td b').count(),0);
 const approve=p.getByRole('button',{name:'Duyệt SCGR100'});
 assert.ok(await approve.isDisabled());
 await p.getByRole('checkbox',{name:/SCGR100/}).check();
 assert.equal(calls.length,1);
 assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await approve.click();
 await p.getByText('Đã công bố thay đổi cho SCGR100.').waitFor();
 await p.getByText('1 mã chờ duyệt').waitFor();
 assert.deepEqual(calls[1],{...calls[0],op:'sync_approve',code:'SCGR100',revision:'fixture-v1'});
 await p.getByText('SCGR101 · Test player').click();
 await p.getByRole('checkbox',{name:/SCGR101/}).check();
 await p.getByRole('button',{name:'Duyệt SCGR101'}).click();
 await p.getByText('Đã công bố thay đổi cho SCGR101.').waitFor();
 await p.getByText('Không có thay đổi chờ duyệt').waitFor();
 assert.equal(calls[2].revision,'fixture-v2');
 await upload();await p.locator('#commit').waitFor();
 assert.equal(calls[3].version,'new')
});
test('Reload reflects initial, stale and disabled states, queue pagination and current data.',async t=>{
 const opts={status:status([],{lastSync:0})};
 const {p,calls}=await setup(t,opts);
 await p.getByText('Chưa nhận dữ liệu lần đầu').waitFor();
 opts.status=status([],{enabled:false,lastSync:0});
 await p.getByRole('button',{name:'Làm mới'}).click();
 await p.getByText('Chưa bật đồng bộ tự động').waitFor();
 opts.status=status(Array.from({length:11},(_,i)=>change(i)),{lastSync:1750000000});
 await p.getByRole('button',{name:'Làm mới'}).click();
 await p.getByText('Hơn 20 phút chưa nhận dữ liệu mới').waitFor();
 await p.getByText('Trang 1 / 2').waitFor();
 assert.equal(await p.locator('#queue details').count(),10);
 await p.getByRole('button',{name:'Sau'}).click();
 await p.getByText('SCGR110 · Test player').waitFor();
 assert.equal(await p.locator('#queue details').count(),1);
 opts.status=status();
 await p.getByRole('button',{name:'Làm mới'}).click();
 await p.getByText('Không có thay đổi chờ duyệt').waitFor();
 assert.equal(await p.locator('#queue details').count(),0);
 assert.ok(calls.every(c=>c.op==='sync_status'))
});
test('Approval rejected on conflict, account change or server failure. No retries or retained diffs.',async t=>{
 for(const [kind,warning] of [['conflict',/Đã có bản cập nhật/],['id',/Hãy đăng nhập/],['error',/Chưa xác nhận được/]]){
  const opts={status:status([change()])},{p,calls}=await setup(t,opts);
  await p.getByText('SCGR100 · Test player').click();
  await p.getByRole('checkbox').check();
  opts[kind]=kind==='id'?'99':true;
  await p.getByRole('button',{name:'Duyệt SCGR100'}).click();
  await p.getByText(warning).waitFor();
  assert.equal(calls.length,kind==='id'?1:2);
  assert.equal(await p.locator('#queue').count(),0);
  assert.equal(await p.locator('#csv').count(),0)
 }
});
test('Owner pairing copies once without displaying or persisting credentials. Reload after pairing removes setup.',async t=>{
 const opts={status:status([],{enabled:false,lastSync:0}),clipboard:'allow'};
 const {p,calls,invisible}=await setup(t,opts);
 await p.getByRole('button',{name:'Tạo và sao chép mã kết nối'}).click();
 await p.getByText(/Đã sao chép mã/).waitFor();
 assert.ok(await invisible());
 assert.deepEqual(await p.evaluate(()=>[window.copies,window.correct]),[1,true]);
 assert.deepEqual(calls.map(c=>c.op),['sync_status','sync_setup']);
 opts.status=status();
 await p.getByRole('button',{name:'Làm mới'}).click();
 await p.getByText('Đồng bộ tự động mỗi 5 phút').waitFor();
 assert.equal(await p.locator('#pairing').count(),0);
 assert.ok(await invisible())
});
test('Clipboard fallback uses explicit user click only and expires in 60 seconds.',async t=>{
 for(const mode of ['retry','deny']){
  const {p,calls,invisible}=await setup(t,{status:status([],{enabled:false,lastSync:0}),clipboard:mode});
  await p.clock.install();
  const create=p.getByRole('button',{name:'Tạo và sao chép mã kết nối'});
  await create.click();
  const copy=p.getByRole('button',{name:'Sao chép mã vừa tạo'});
  await copy.waitFor();
  assert.ok(await invisible());
  await copy.evaluate(el=>el.click());
  assert.equal(await p.evaluate(()=>window.copies),1);
  if(mode==='retry'){
   await copy.click();
   await p.getByText(/Đã sao chép mã/).waitFor();
   assert.deepEqual(await p.evaluate(()=>[window.copies,window.correct]),[2,true])
  }else{
   await p.clock.fastForward(61000);
   await p.getByText(/Đã hết 60 giây/).waitFor();
   assert.ok(!await copy.isVisible());assert.ok(await create.isVisible());
   assert.equal(await p.evaluate(()=>window.copies),1)
  }
  assert.equal(calls.length,2);assert.ok(await invisible())
 }
});
test('Pairing race with another session locks setup and only offers reload.',async t=>{
 const {p,calls}=await setup(t,{status:status([],{enabled:false,lastSync:0}),paired:true,clipboard:'allow'});
 await p.getByRole('button',{name:'Tạo và sao chép mã kết nối'}).click();
 await p.getByText(/Google Sheets đã được kết nối/).waitFor();
 await p.getByRole('link',{name:'Tải lại trang'}).waitFor();
 assert.equal(await p.locator('#pairing').count(),0);
 assert.equal(await p.evaluate(()=>window.copies),0);
 assert.equal(calls.length,2)
});
