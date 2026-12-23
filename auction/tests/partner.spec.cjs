// Synthetic shop with all traffic intercepted. No real products, grants or orders.
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright');
const read=file=>fs.readFileSync(path.join(__dirname,'../'+file),'utf8');
const desk=read('desk.js');
const js="const jpeg='data:image/jpeg;base64,';"+desk.slice(desk.indexOf('function readBlob('),desk.indexOf('export async function mount'))+read('partner.js').replace('__PARTNER_CSS__',()=>JSON.stringify(read('partner.css')));
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{if(browser)await browser.close()});
async function setup(t,role,settings={}){
 const page=await browser.newPage({viewport:{width:320,height:810}});
 page.setDefaultTimeout(4000);
 const calls=[],errors=[],view={role,partners:[],assignments:[],lots:[],products:[],...settings};
 const order={id:'101',number:'#101',payment:'paid',state:'new',actionable:true,delivery:'ship',mixed:true,created:1888800000,lines:[{name:'Sleeves',variant:'<script>unsafe</script>',price:85000,quantity:1}]};
 const code='ABCD012345EF';
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',async r=>{
  const req=r.request(),url=new URL(req.url());
  const headers={'access-control-allow-origin':'*','access-control-allow-methods':'POST, OPTIONS','access-control-allow-headers':'content-type'};
  if(req.method()==='OPTIONS')return r.fulfill({status:204,headers});
  if(url.host==='shop.test'&&url.pathname==='/dau-gia')return r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><div id="host"></div><script type="module">import {mount} from "/partner.js";mount(document.querySelector("#host"),async()=>({proof:true}));</script>'});
  if(url.host==='shop.test'&&url.pathname==='/partner.js')return r.fulfill({contentType:'application/javascript',body:js});
  if(url.pathname!=='/scm/auction/partner'){errors.push(url.pathname);return r.abort()}
  const d=req.postDataJSON(),ok=json=>r.fulfill({headers,json});
  calls.push(d);
  switch(d.op){
   case 'view':return ok(view);
   case 'pair':return ok({code,expires:Date.now()/1000+600});
   case 'inspect':return ok({code,id:'81',label:'ab**@test',kind:view.partners.find(p=>p.id==='81')?.kind||null});
   case 'grant':view.partners=[...view.partners.filter(p=>p.id!==d.id),{id:d.id,name:d.name,kind:d.kind,active:true}];return ok({saved:true});
   case 'revoke':view.partners.find(p=>p.id===d.id).active=false;return ok({saved:true});
   case 'orders':return ok({orders:d.page===1?[order]:[],page:d.page,more:d.page===1,newCount:1});
   case 'orderState':order.state=d.state;order.recipient={name:'Test',phone:'0123',address:'Address'};return ok({saved:true});
   case 'createLot':return ok({id:'S1',shareCode:10015});
   case 'createProduct':return calls.filter(x=>x.op==='createProduct').length===1?ok({error:'service'}):ok({id:'91',published:true,url:'https://scmhobbystore.com/supplies-9'});
   default:errors.push(d.op);return ok({error:'service'})
  }
 });
 t.after(async()=>{await page.close();assert.deepEqual(errors,[])});
 await page.goto('https://shop.test/dau-gia?doi-tac=1');
 const click=name=>page.getByRole('button',{name,exact:true}).click();
 const show=text=>page.getByText(text,{exact:true}).waitFor();
 const size=async()=>assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 const photo=async()=>{await page.locator('input[type=file]').setInputFiles(path.join(__dirname,'../share.jpg'));await show('Ảnh bìa')};
 return {page,click,show,calls,size,photo,view,order,code}
}
test('member only requests a pairing code',async t=>{
 const {page,click,show,calls,size,code}=await setup(t,'member');
 await click('Tạo mã ghép nối');await show(code);await size();
 assert.deepEqual(calls.map(v=>v.op),['view','pair']);
 assert.equal(await page.getByText('Thu hồi quyền').count(),0)
});
test('owner inspects, confirms, and revokes a linked account explicitly',async t=>{
 const {page,click,show,calls,size,code}=await setup(t,'owner');
 await page.getByLabel('Mã ghép nối',{exact:true}).fill(code);
 await click('Kiểm tra mã');await show('Tài khoản #81 · ab**@test');await size();
 await page.getByLabel('Tên kho đối tác').fill('Kho Supplies');
 await click('Duyệt tài khoản');assert.equal(await page.getByRole('dialog').count(),0);
 await page.getByRole('radio',{name:/Supplies/}).check();
 await click('Duyệt tài khoản');await click('Quay lại');
 assert.equal(calls.some(v=>v.op==='grant'),false);
 await click('Duyệt tài khoản');await click('Xác nhận cấp quyền');await show('Đang hoạt động');
 assert.deepEqual(calls.find(v=>v.op==='grant'),{op:'grant',proof:{proof:true},name:'Kho Supplies',kind:'supplies',id:'81',code,confirm:'grant',wide:false});
 await click('Thu hồi quyền');await click('Xác nhận thu hồi');await show('Đã thu hồi')
});
test('owner approves an additional singles partner in the presence of other sellers, with revocation scoped by ID',async t=>{
 const partners=[{id:'15',name:'Kho A',active:true,kind:'supplies'},{id:'22',name:'Kho B',active:true,kind:'single'}];
 const {page,click,show,calls,size,code,view}=await setup(t,'owner',{partners});
 await page.getByLabel('Mã ghép nối').fill(code);await click('Kiểm tra mã');
 const singles=page.getByRole('radio',{name:/Thẻ lẻ/}),supplies=page.getByRole('radio',{name:/Supplies/});
 assert.ok(await supplies.isDisabled());await singles.check();
 await page.getByLabel('Tên kho đối tác').fill('Kho C');
 await click('Duyệt tài khoản');await show('Kho C · Thẻ lẻ');await size();
 assert.equal(calls.some(v=>v.op==='grant'),false);
 await click('Xác nhận cấp quyền');await show('Kho C');
 assert.equal(calls.find(v=>v.op==='grant').kind,'single');
 assert.deepEqual(view.partners.map(p=>p.kind),['supplies','single','single']);
 await page.getByRole('article').filter({hasText:'Kho C'}).getByRole('button',{name:'Thu hồi quyền'}).click();
 await click('Xác nhận thu hồi');await show('Đã thu hồi');
 assert.deepEqual(view.partners.map(p=>p.active),[true,true,false]);
 view.partners[0].active=false;
 await page.getByLabel('Mã ghép nối').fill(code);await click('Kiểm tra mã');
 assert.ok(await singles.isChecked());assert.ok(await supplies.isDisabled());await size();
 await page.setViewportSize({width:1220,height:820});await size()
});
test('singles retail uses one card by default, only offered card categories and a scoped preview',async t=>{
 const {page,click,show,photo,calls,size}=await setup(t,'partner',{kind:'single',name:'Kho thẻ C',categories:['football-cards','graded-cards','toploaders']});
 await click('Sản phẩm');await click('Đăng sản phẩm');await size();
 const actual=await page.locator('select[name=category] option').evaluateAll(opts=>opts.map(o=>o.value));
 assert.deepEqual(actual,['','football-cards','graded-cards']);
 assert.equal(await page.locator('[name=stock]').inputValue(),'1');
 await page.getByLabel('Tên sản phẩm').fill('Yamal 2025 #8');
 await page.locator('[name=category]').selectOption('football-cards');
 await page.getByLabel('Giá bán').fill('5000');await page.getByLabel('Khối lượng').fill('20');
 await photo();await size();
 for(let i=0;i<2;i++){await click('Xem lại trước khi đăng');await show('Thẻ bóng đá · 20 g');await click('Đăng lên website')}
 await show('Đã đăng sản phẩm');
 const a=calls.find(v=>v.op==='createProduct');
 assert.equal(a.category,'football-cards');assert.equal(a.price,5000);
 assert.deepEqual(a.variants,[{label:'',stock:1}]);assert.equal(a.kind,undefined)
});
test('missing retail categories never show supplies to a singles partner, whose auction can still open',async t=>{
 const {page,click,show,photo,calls,size}=await setup(t,'partner',{kind:'single',categories:[]});
 await click('Sản phẩm');await page.getByText(/Chưa có danh mục phù hợp/).waitFor();
 assert.equal(await page.getByRole('button',{name:'Đăng sản phẩm'}).count(),0);
 await click('Đấu giá');await click('Tạo phiên đấu giá');await page.getByLabel('Tên sản phẩm').fill('Áo đấu #123');
 await page.getByLabel('Giá khởi điểm').fill('0');await page.getByLabel('Giá tham khảo').fill('120000');
 await page.getByLabel('Giờ chốt').fill('2032-01-01T18:00');
 await photo();await size();await click('Xem lại trước khi đăng');await show('Thẻ lẻ · 1 ảnh');
 assert.equal(calls.some(v=>v.op==='createLot'),false);
 await click('Mở phiên ngay');await show('Đã đăng phiên đấu giá');
 const a=calls.find(v=>v.op==='createLot');
 assert.equal(a.category,'single');assert.deepEqual(a.specs,{referencePrice:120000});assert.equal(a.opening,0)
});
test('mixed order, pagination, escaped fields and local receipt',async t=>{
 const {page,click,show,size}=await setup(t,'partner');
 await show('Đơn #101');await size();
 assert.equal(await page.locator('table script').count(),0);
 await click('Xem đơn cũ hơn');await show('Trang 2');await click('Đơn mới hơn');
 await click('Nhận đơn');await click('Xác nhận');await show('Address');await show('Đã nhận')
});
test('retail variants, actual compressed photo, idempotent retry and confirmation',async t=>{
 const {page,click,show,photo,calls,size}=await setup(t,'partner');
 await click('Sản phẩm');await click('Đăng sản phẩm');
 await page.getByLabel('Tên sản phẩm').fill('Sleeves');
 await page.getByLabel('Giá bán').fill('25000');await page.getByLabel('Khối lượng').fill('80');
 await click('Thêm phân loại');
 for(const i of [0,1]){
  await page.locator('[name=label]').nth(i).fill('Mẫu '+i);await page.locator('[name=stock]').nth(i).fill('10')
 }
 await photo();await size();
 await click('Xem lại trước khi đăng');await click('Quay lại');assert.equal(calls.some(v=>v.op==='createProduct'),false);
 for(let i=0;i<2;i++){await click('Xem lại trước khi đăng');await click('Đăng lên website')}
 await show('Đã đăng sản phẩm');
 const [a,b]=calls.filter(v=>v.op==='createProduct');
 assert.equal(a.key,b.key);assert.equal(a.variants.length,2);
 assert.ok(a.photos[0].startsWith('/9j/'))
});
test('supplies auction requires live opening confirmation and preserves VN time',async t=>{
 const {page,click,show,photo,calls,size}=await setup(t,'partner');
 await click('Đấu giá');await click('Tạo phiên đấu giá');await page.getByLabel('Tên sản phẩm').fill('Toploaders');
 await page.getByLabel('Giá khởi điểm').fill('0');await page.getByLabel('Giờ chốt').fill('2032-01-01T18:00');
 await photo();await size();await click('Xem lại trước khi đăng');
 assert.equal(calls.some(v=>v.op==='createLot'),false);
 await click('Mở phiên ngay');await show('Đã đăng phiên đấu giá');
 const a=calls.find(v=>v.op==='createLot');
 assert.equal(a.category,'supplies');assert.equal(a.opening,0);assert.equal(a.start,null);assert.equal(a.stop,Date.parse('2032-01-01T11:00:00Z')/1000)
});
test('stale session fully clears assigned rows and prior recipient fields',async t=>{
 const {page,view,show,click}=await setup(t,'partner');
 await show('Đơn #101');await click('Nhận đơn');await click('Xác nhận');await show('Address');
 view.error='session';await click('Làm mới');await show('Kiểm tra lại quyền');
 assert.equal(await page.getByText('Address').count(),0);assert.equal(await page.getByText('Đơn #101').count(),0)
});
test('keep stack has no address, no shipping control, and unpaid orders cannot progress',async t=>{
 const {page,click,show,order}=await setup(t,'partner');
 order.delivery='stack';order.payment='pending';order.actionable=false;
 await click('Làm mới');await show('Chờ thanh toán');assert.equal(await page.getByText('Nhận đơn',{exact:true}).count(),0);
 order.payment='paid';order.actionable=true;order.state='packed';order.recipient={name:'Test',address:'Wrong address'};
 await click('Làm mới');await show('Đã đưa vào Keep Stack');
 assert.equal(await page.getByText('Wrong address').count(),0);assert.equal(await page.getByText('Đã gửi hàng').count(),0)
});
