// Only offline fixtures; no Google or Sapo traffic and no production identifiers.
const {before,after,test}=require('node:test'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path');
const js=fs.readFileSync(path.join(__dirname,'../admin.js'),'utf8');
const headers={'access-control-allow-origin':'https://shop.test','access-control-allow-methods':'POST,OPTIONS','access-control-allow-headers':'content-type'};
const fields=['ID SLAB','NOTE','MÃ KHÁCH','QUY ĐỔI','ĐIỂM','CENTER&SURFACE','EDGES','CORNERS','DES','SLABED','LOẠI INSERT','TÊN CẦU THỦ','TÊN DÒNG + NĂM','drive ảnh'];
const record=['SCGR101','SECRET\nNOTE','SECRET ACCOUNT','MT','9','9,5','9','8,5','SECRET STATUS','x','Retro','Test "A", B','2024 Chrome','SECRET LINK'];
const fixture=(sep=',')=>'\uFEFF'+[['','SCM GRADE'],fields,record,[],['SCGR102','SECRET']].map(row=>row.map(x=>x.includes(sep)||/["\n]/.test(x)?'"'+x.replaceAll('"','""')+'"':x).join(sep)).join('\r\n');
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{await browser?.close()});
async function setup(t,opts={}){
 const p=await browser.newPage({viewport:{width:320,height:780}}),calls=[],errs=[];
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
   if(req.headers()['referer']||req.headers()['cookie']||JSON.stringify(b).includes('SECRET'))errs.push('privacy');
   calls.push(b);
   if(opts.forbidden)return route.fulfill({headers,status:403,json:{error:'forbidden'}});
   if(b.op==='preview')return route.fulfill({headers,json:{created:1,updated:0,unchanged:0,removed:1,skipped:1,total:1,digest:'fixture',issues:[{row:5,reason:'draft'}]}});
   if(b.op==='publish'&&opts.conflict)return route.fulfill({headers,status:409,json:{error:'conflict'}});
   if(['status','publish'].includes(b.op))return route.fulfill({headers,json:{count:1,version:b.op==='status'?'old':'new',updated:1750000000,slabOnly:true}})
  }
  errs.push(url.pathname);return route.abort()
 });
 await p.goto('https://shop.test/grading?manage=1');
 const upload=(value=fixture())=>p.locator('#csv').setInputFiles({name:'result.csv',mimeType:'text/csv',buffer:Buffer.from(value)});
 return {p,calls,upload}
}
test('CSV with UTF-8 BOM, multiline cells, empty rows, quotes and commas. Preview is private and removal requires separate confirmation',async t=>{
 const {p,calls,upload}=await setup(t);
 await upload();await p.locator('#commit').waitFor();
 assert.deepEqual(calls.map(c=>c.op),['status','preview']);
 assert.deepEqual(calls[1].rows,[[3,'SCGR101','MT','9','9,5','9','8,5','x','Retro','Test "A", B','2024 Chrome'],[5,'SCGR102','','','','','','','','','']]);
 assert.equal(calls[1].version,'old');
 await p.locator('summary').click();await p.getByText('Dòng 5 · Chưa có điểm').waitFor();
 assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await p.locator('#approve').check();assert.equal(await p.locator('#commit').isEnabled(),false);
 await p.locator('#drops').check();await p.locator('#commit').click();await p.getByText(/Đã công bố/).waitFor();
 assert.equal(calls.length,3);
 assert.deepEqual(calls[2],{...calls[1],op:'publish',digest:'fixture',confirm:'publish'});
 await p.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pagehide')));
 assert.equal(await p.locator('#csv').count(),0)
});
test('Reject shifted headers and malformed CSV locally. Paste private TSV. Changing account blocks publishing.',async t=>{
 const opts={}, {p,calls,upload}=await setup(t,opts);
 await upload(fixture().replace('ĐIỂM','OTHER'));await p.getByText(/Cần đúng hai/).waitFor();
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
