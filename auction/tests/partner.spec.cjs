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
const paidAt=Date.parse('2030-01-03T16:32:21Z')/1000;
const direct={route:'direct',paidAt,dueAt:paidAt+86400};
const central={route:'scm',paidAt,dueAt:paidAt+172800};
async function setup(t,role,settings={}){
 const page=await browser.newPage({viewport:{width:320,height:810}});
 page.setDefaultTimeout(4000);
 const calls=[],errors=[],view={role,partners:[],assignments:[],lots:[],products:[],...settings};
 const order={id:'101',number:'#101',payment:'paid',state:'new',actionable:true,...central,created:paidAt-999,lines:[{name:'Sleeves',variant:'<script>unsafe</script>',price:85000,quantity:1}]};
 const code='ABCD012345EF';
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',async r=>{
  const req=r.request(),url=new URL(req.url());
  const headers={'access-control-allow-origin':'*','access-control-allow-methods':'POST, OPTIONS','access-control-allow-headers':'content-type'};
  if(req.method()==='OPTIONS')return r.fulfill({status:204,headers});
  if(url.host==='shop.test'&&url.pathname==='/dau-gia')return r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><div id="host"></div><script type="module">import {mount} from "/partner.js";mount(document.querySelector("#host"),async()=>({proof:true}));</script>'});
  if(url.host==='shop.test'&&url.pathname==='/partner.js')return r.fulfill({contentType:'application/javascript',body:js});
  if(url.pathname==='/scm/auction/partner/rating/s-'+'f'.repeat(20))return r.fulfill({headers,json:{score:4.75,count:4,url:'https://scmhobbystore.com/scm-single-'+'f'.repeat(20)}});
  if(settings.shop){
   const shop=settings.shop;
   if(url.host==='shop.test'&&url.pathname==='/cart.js'){
    shop.reads=(shop.reads||0)+1;
    return r.fulfill({json:shop.cart})
   }
   if(url.host==='shop.test'&&url.pathname==='/cart/add.js'){
    shop.adds.push(Object.fromEntries(new URLSearchParams(req.postData())));
    shop.cart=shop.after||feeCart();
    return r.fulfill({json:{}})
   }
   if(url.href==='https://shop.test/checkout'||url.href==='https://scmhobbystore.com/checkout/thankyou/receipt-ship-1'){
    shop.opened=url.href;return r.fulfill({contentType:'text/html',body:'Checkout opened'})
   }
  }
  if(url.pathname!=='/scm/auction/partner'){errors.push(url.pathname);return r.abort()}
  const d=req.postDataJSON(),ok=json=>r.fulfill({headers,json});
  calls.push(d);
  switch(d.op){
   case 'view':return ok(view);
   case 'catalogFor':return ok({id:d.id,name:'Kho A',categories:['accessories'],kind:'supplies'});
   case 'intake':return ok(view.intake);
   case 'inspectIntake':return ok(view.inspect);
   case 'receiveStock': case 'recordDispatch':return ok({saved:true});
   case 'finance':return ok(view.finance);
   case 'myStack':case 'stack':return ok(view.stack);
   case 'startShip':case 'payShip':return ok(settings.shop.ticket);
   case 'cancelShip':view.stack.rows.forEach(r=>r.ship=null);return ok({saved:true});
   case 'acceptShip':view.stack.rows.forEach(r=>r.ship.state='accepted');return ok({saved:true});
   case 'shipAddress':return ok({name:'Nguyen',phone:'0900000222',address:'Test recipient address <script>x</script>',lines:view.stack.rows.flatMap(r=>r.lines)});
   case 'sendShip':view.stack.rows.forEach(r=>Object.assign(r.ship,{state:'sent',carrier:d.carrier,tracking:d.tracking}));return ok({saved:true});
   case 'requestPickup':view.stack.rows[0].state='requested';return ok({saved:true});
   case 'rateSeller':view.stack.rows[0].stars=d.stars;view.stack.rows[0].canRate=false;return ok({saved:true});
   case 'releaseStack':view.stack.rows[0].state='collected';return ok({saved:true});
   case 'setCommission':view.finance.rate=d.rate;view.finance.version++;return ok({saved:true});
   case 'recordPayout':view.finance.rows[0].state='paid';return ok({saved:true});
   case 'pair':return ok({code,expires:Date.now()/1000+600});
   case 'inspect':return ok({code,id:'81',label:'ab**@test',kind:view.partners.find(p=>p.id==='81')?.kind||null});
   case 'grant':view.partners=[...view.partners.filter(p=>p.id!==d.id),{id:d.id,name:d.name,kind:d.kind,active:true}];return ok({saved:true});
   case 'revoke':view.partners.find(p=>p.id===d.id).active=false;return ok({saved:true});
   case 'orders':return ok({orders:d.page===1?[order,...(settings.extra||[])]:[],page:d.page,more:d.page===1,newCount:1,now:settings.serverNow??paidAt});
   case 'directAddress':return ok({name:'Test',phone:'0900000123',address:'Private address <script>x</script>',binding:'e'.repeat(64)});
   case 'sendDirect':Object.assign(order,{state:'sent',actionable:false,carrier:d.carrier,tracking:d.tracking});return ok({saved:true});
   case 'verifyDirect':Object.assign(view.intake.rows[0],{task:'received',verified:99900});return ok({saved:true});
   case 'orderState':order.state=d.state;order.recipient={name:'Test',phone:'0123',address:'Address'};return ok({saved:true});
   case 'createLot':return ok({id:'S1',shareCode:10015});
   case 'createProduct':return calls.filter(x=>x.op==='createProduct').length===1?ok({error:'service'}):ok({id:'91',published:true,url:'https://scmhobbystore.com/supplies-9'});
   default:errors.push(d.op);return ok({error:'service'})
  }
 });
 t.after(async()=>{await page.close();assert.deepEqual(errors,[])});
 await page.goto('https://shop.test/dau-gia?doi-tac=1'+(role==='buyer'?'&kho=1':role==='public'?'&uy-tin=s-'+'f'.repeat(20):settings.warehouse?'&ship='+encodeURIComponent(settings.warehouse):''));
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
 await page.getByLabel('Tên sản phẩm').fill('Yamal 2025 #8');await page.getByLabel('Mã thẻ trong kho').fill('YML-8');
 await page.locator('[name=category]').selectOption('football-cards');
 await page.getByLabel('Giá bán').fill('5000');await page.getByLabel('Khối lượng').fill('20');
 await photo();await size();
 for(let i=0;i<2;i++){await click('Xem lại trước khi đăng');await show('Thẻ bóng đá · 20 g');await click('Đăng lên website')}
 await show('Đã đăng sản phẩm');
 const a=calls.find(v=>v.op==='createProduct');
 assert.equal(a.stockCode,'YML-8');assert.equal(a.category,'football-cards');assert.equal(a.price,5000);
 assert.deepEqual(a.variants,[{label:'',stock:1}]);assert.equal(a.kind,undefined)
});
test('missing retail categories never show supplies to a singles partner, whose auction can still open',async t=>{
 const {page,click,show,photo,calls,size}=await setup(t,'partner',{kind:'single',categories:[]});
 await click('Sản phẩm');await page.getByText(/Chưa có danh mục phù hợp/).waitFor();
 assert.equal(await page.getByRole('button',{name:'Đăng sản phẩm'}).count(),0);
 await click('Đấu giá');await click('Tạo phiên đấu giá');await page.getByLabel('Tên sản phẩm').fill('Áo đấu #123');await page.getByLabel('Mã thẻ trong kho').fill('JSY-123');
 await page.getByLabel('Giá khởi điểm').fill('0');await page.getByLabel('Giá tham khảo').fill('120000');
 await page.getByLabel('Giờ chốt').fill('2032-01-01T18:00');
 await photo();await size();await click('Xem lại trước khi đăng');await show('Thẻ lẻ · 1 ảnh');
 assert.equal(calls.some(v=>v.op==='createLot'),false);
 await click('Mở phiên ngay');await show('Đã đăng phiên đấu giá');
 const a=calls.find(v=>v.op==='createLot');
 assert.equal(a.stockCode,'JSY-123');assert.equal(a.category,'single');assert.deepEqual(a.specs,{referencePrice:120000});assert.equal(a.opening,0)
});
test('mixed order, pagination, escaped fields and local receipt',async t=>{
 const {page,click,show,size}=await setup(t,'partner');
 await show('Đơn #101');await size();
 assert.equal(await page.locator('table script').count(),0);
 await click('Xem đơn cũ hơn');await show('Trang 2');await click('Đơn mới hơn');
 await click('Đã đóng gói');await click('Xác nhận');await show('Đã gửi về SCM');assert.equal(await page.getByText('Address').count(),0);assert.equal(await page.getByText('0123').count(),0)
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
 await show('Đơn #101');await click('Đã đóng gói');await click('Xác nhận');await show('Đã gửi về SCM');assert.equal(await page.getByText('Address').count(),0);
 view.error='session';await click('Làm mới');await show('Kiểm tra lại quyền');
 assert.equal(await page.getByText('Address').count(),0);assert.equal(await page.getByText('Đơn #101').count(),0)
});
test('keep stack has no address, no shipping control, and unpaid orders cannot progress',async t=>{
 const {page,click,show,order}=await setup(t,'partner');
 order.delivery='stack';order.payment='pending';order.actionable=false;
 await click('Làm mới');await show('Chờ thanh toán');assert.equal(await page.getByText('Nhận đơn',{exact:true}).count(),0);
 order.payment='paid';order.actionable=true;order.state='packed';order.recipient={name:'Test',address:'Wrong address'};
 await click('Làm mới');await show('Đã gửi về SCM');
 assert.equal(await page.getByText('Wrong address').count(),0);assert.equal(await page.getByText('Đã gửi hàng').count(),0)
});
function statement(){
 return {name:'Kho A',rate:null,version:0,page:1,more:false,totals:{gross:100000,commission:4500,net:95500,paid:0,waiting:0,due:95500,outstanding:95500,count:1,unset:0,review:0},
 rows:[{id:'101',number:'#101',rate:450,commission:4500,gross:100000,net:95500,state:'due',stage:'sent',route:'scm'}]}
}
function held(state='kept'){
 return {rows:[{id:'a'.repeat(32),customer:'12',warehouse:'Kho A',number:'#101',lines:[{name:'Messi <s>1',variant:'',quantity:1}],canRate:state==='kept',state}],page:1,more:false}
}
test('only owner sets a seller rate with two decimals, then records an external payout explicitly',async t=>{
 const {page,click,calls,size,show}=await setup(t,'owner',{partners:[{id:'15',name:'Kho A',active:true}],finance:statement()});
 await click('Doanh thu & hoa hồng');await size();
 const field=page.locator('input[name=rate]');
 assert.equal(await field.inputValue(),'');
 await field.fill('101');await click('Lưu tỷ lệ');assert.ok(!calls.some(x=>x.op==='setCommission'));
 await field.fill('4,25');await click('Lưu tỷ lệ');await click('Xác nhận tỷ lệ');await show('Đã lưu tỷ lệ hoa hồng.');
 const change=calls.find(x=>x.op==='setCommission');assert.equal(change.id,'15');assert.equal(change.rate,425);assert.equal(change.applyUnset,false);
 await page.locator('[name=reference]').fill('DH101-KA');await click('Ghi nhận đã trả');await click('Xác nhận đã chuyển');await show('Đã quyết toán');
 const pay=calls.find(x=>x.op==='recordPayout');assert.equal(pay.amount,95500);assert.equal(pay.rate,450);assert.equal(pay.id,'15');assert.equal(pay.orderId,'101');await size();
 await click('Quay lại quản lý');await show('Tài khoản liên kết')
});
test('partner sees their statement but cannot release customer stacks',async t=>{
 const {page,calls,click,show,size}=await setup(t,'partner',{name:'Kho A',finance:statement(),stack:held('requested')});
 await click('Doanh thu');await show('Đối soát từng đơn');await size();
 assert.doesNotMatch(await page.locator('main').innerText(),/Keep Stack|nhiều kho|nhận đơn|chưa nhận|khách chọn/i);
 assert.equal(await page.locator('[name=rate],[name=reference]').count(),0);
 assert.equal(calls.find(x=>x.op==='finance').id,undefined);
 await click('Quay lại quản lý');await show('Đơn #101');
 assert.equal(await page.locator('[data-action=stack]').count(),0);
 assert.equal(calls.filter(x=>x.op==='stack').length,0);await size()
});
test('customer account opens personal stacks directly and can request pickup without seller details',async t=>{
 const {page,calls,click,show,size}=await setup(t,'buyer',{stack:held()});
 await show('Keep Stack của tôi');await size();assert.equal(calls[0].op,'myStack');
 assert.equal(await page.locator('s').count(),0);
 await click('Yêu cầu nhận hàng');await click('Xác nhận');await show('Chờ bàn giao');
 assert.equal(await page.locator('[name=stars]').count(),0);
 assert.equal(await page.getByText(/Kho A|Kho B/).count(),0);
 assert.ok(!calls.some(x=>['finance','view','orders','stack'].includes(x.op)));await size()
});
test('retired rating URLs never expose a seller',async t=>{
 const {calls,page,show,size}=await setup(t,'public');
 await show('SCM Hobby Store');await size();assert.equal(await page.getByText(/4,75|đánh giá/).count(),0);
 assert.deepEqual(calls,[])
});
test('owner sees warehouse counts and storage separately from partners',async t=>{
 const {show,page,size}=await setup(t,'owner',{capacity:{live:3,visible:8,upcoming:2,offers:7,bidders:4,totalMiB:1024,freeMiB:901,dbKiB:790}});
 await show('3 phiên đang mở');await page.getByText(/901 \/ 1024 MiB/).waitFor();await size()
});
const shipId='f'.repeat(32),shipSku='SCM-WIN-SHIP-'+'A'.repeat(24);
const shopForShip=()=>({ticket:{id:shipId,state:'ready',amount:20000,expires:Math.floor(Date.now()/1000)+800,variant:'123456',sku:shipSku},
 cart:{items:[],item_count:0,total_price:0,note:'',currency:'VND'},adds:[]});
const feeCart=()=>({items:[{variant_id:123456,sku:shipSku,price:20000,quantity:1,requires_shipping:false}],item_count:1,total_price:20000});
function shipHeld(state){
 const rows=['a','b','c','d'].map((c,i)=>({...held(i===3?'requested':'kept').rows[0],id:c.repeat(32),warehouseKey:i===2?'wh2':'wh1',
  warehouse:i===2?'Kho B':'Kho A',number:'#10'+i,lines:[{name:'Box '+i,quantity:1}],
  ship:state&&i<2?{id:shipId,state,count:2,fee:20000,expires:Math.floor(Date.now()/1000)+800}:null}));
 return {rows,page:1,more:false}
}
async function enterRecipient(f){
 await f.click('Ship hàng Keep Stack');
 await f.click('Chọn tất cả');
 await f.page.getByLabel('Họ và tên người nhận').fill('Nguyen');
 await f.page.getByLabel('Số điện thoại').fill('+84 900 000 222');
 await f.page.getByLabel('Địa chỉ giao hàng').fill('Test street, Ward 1, Hà Nội');
 await f.click('Xem lại yêu cầu')
}
test('buyer groups kept purchases from different sources under one fixed fee on mobile',async t=>{
 const shop=shopForShip(),f=await setup(t,'buyer',{shop,stack:shipHeld()});
 await f.show('Ship hàng Keep Stack');await f.size();
 await f.click('Ship hàng Keep Stack');
 assert.equal(await f.page.getByRole('checkbox').count(),3);
 assert.equal(await f.page.getByLabel('Kho gửi').count(),0);
 assert.equal(await f.page.getByText(/Kho A|Kho B/).count(),0);
 await f.page.getByRole('checkbox',{name:/Box 2/}).waitFor();
 await f.click('Về Keep Stack');
 await enterRecipient(f);
 assert.equal(f.calls.filter(c=>c.op==='startShip').length,0);
 await f.click('Quay lại');await f.size();await f.click('Xem lại yêu cầu');await f.click('Thanh toán 20.000₫');
 await f.show('Checkout opened');
 assert.deepEqual(f.calls.filter(c=>c.op==='startShip'),[{op:'startShip',proof:{proof:true},confirm:'startShip',
  ids:['a'.repeat(32),'b'.repeat(32),'c'.repeat(32)],name:'Nguyen',phone:'0900000222',address:'Test street, Ward 1, Hà Nội'}]);
 assert.deepEqual(shop.adds,[{variantId:'123456',quantity:'1'}]);assert.equal(shop.opened,'https://shop.test/checkout')
});
test('buyer keeps existing cart and does not start payment with retail or a discount',async t=>{
 const shop=shopForShip();shop.cart={item_count:1,items:[{price:220000,quantity:1}],total_price:220000};
 const f=await setup(t,'buyer',{shop,stack:shipHeld()});
 await enterRecipient(f);
 for(const i of [0,1]){
  if(i){shop.cart={...shopForShip().cart,total_discount:1};await f.click('Xem lại yêu cầu')}
  await f.click('Thanh toán 20.000₫');await f.show('Thanh toán phí ship riêng');await f.click('Quay lại');
  assert.equal(f.calls.filter(c=>c.op==='startShip').length,0);
  assert.equal(shop.opened,undefined);assert.deepEqual(shop.adds,[])
 }
});
test('one action for a shipment, fee checkout resumed with exact cart line, no duplicates',async t=>{
 const shop=shopForShip();shop.cart=feeCart();
 const f=await setup(t,'buyer',{shop,stack:shipHeld('ready')});
 await f.click('Thanh toán phí ship');await f.show('Checkout opened');
 assert.equal(f.calls.find(c=>c.op==='payShip').id,shipId);
 assert.deepEqual(shop.adds,[]);assert.equal(shop.opened,'https://shop.test/checkout')
});
test('blocked tampered fee readback never goes to checkout',async t=>{
 const shop=shopForShip();shop.after=feeCart();shop.after.items[0].requires_shipping=true;
 const f=await setup(t,'buyer',{shop,stack:shipHeld('ready')});
 await f.click('Thanh toán phí ship');await f.show('Thanh toán phí ship riêng');await f.click('Quay lại');
 assert.equal(shop.opened,undefined);assert.equal(shop.adds.length,1)
});
test('payment tickets reject wrong fee and wrong shipment ID',async t=>{
 const shop=shopForShip();shop.ticket.amount=40000;
 const f=await setup(t,'buyer',{shop,stack:shipHeld('ready')});
 for(const i of [0,1]){
  if(i){shop.ticket.amount=20000;shop.ticket.id='c'.repeat(32)}
  await f.click('Thanh toán phí ship');await f.page.getByText(/Chưa thể mở thanh toán/).waitFor();
  assert.equal(shop.opened,undefined);assert.deepEqual(shop.adds,[])
 }
});
test('pending payment only reopens exact Sapo receipt and never enters purchase path',async t=>{
 const shop=shopForShip(),f=await setup(t,'buyer',{shop,stack:shipHeld('pending')});
 await f.click('Mở lại đơn phí ship');await f.page.getByText(/Chưa thể mở thanh toán/).waitFor();
 shop.ticket={id:shipId,state:'pending',amount:20000,receiptPage:'https://wrong.example/checkout/thankyou/receipt-ship-1'};
 await f.click('Mở lại đơn phí ship');await f.page.getByText(/Chưa mở được đơn phí ship/).waitFor();
 shop.ticket.receiptPage='https://scmhobbystore.com/checkout/thankyou/receipt-ship-1';
 await f.click('Mở lại đơn phí ship');await f.show('Checkout opened');
 assert.equal(shop.opened,shop.ticket.receiptPage);assert.equal(shop.reads,undefined);assert.deepEqual(shop.adds,[])
});
test('only the buyer can cancel unpaid request and pickup returns after cancellation',async t=>{
 const shop=shopForShip(),stack=shipHeld('ready');stack.rows.length=2;
 const f=await setup(t,'buyer',{shop,stack});
 await f.show('Hủy yêu cầu gửi');
 assert.equal(await f.page.getByRole('button',{name:'Yêu cầu nhận hàng'}).count(),0);
 await f.click('Hủy yêu cầu gửi');await f.click('Xác nhận hủy');
 await f.page.getByRole('button',{name:'Yêu cầu nhận hàng'}).first().waitFor();
 assert.equal(f.calls.at(-2).op,'cancelShip');assert.deepEqual(shop.adds,[])
});
test('warehouse waits for payment, then explicitly accepts, reveals and confirms tracking',async t=>{
 const shop=shopForShip(),stack=shipHeld('pending');stack.rows.length=2;
 const f=await setup(t,'owner',{shop,stack});
 await f.click('Keep Stack SCM');await f.show('2 mục · Phí gửi 20.000₫/kiện');await f.size();
 assert.equal(await f.page.getByText('Nhận yêu cầu gửi').count(),0);
 stack.rows.forEach(x=>x.ship.state='paid');
 await f.click('Cập nhật');await f.click('Nhận yêu cầu gửi');await f.click('Nhận xử lý');
 await f.show('Xem địa chỉ và gửi hàng');
 assert.equal(f.calls.filter(c=>c.op==='shipAddress').length,0);
 await f.click('Xem địa chỉ và gửi hàng');await f.show('Test recipient address <script>x</script>');await f.size();
 await f.page.getByLabel('Đơn vị vận chuyển').fill('Viettel Post');
 await f.page.getByLabel('Mã vận đơn').fill('VT-9001');
 await f.click('Xác nhận đã gửi hàng');await f.click('Đã bàn giao');
 await f.show('VT-9001');await f.size();
 assert.equal(await f.page.getByText(/Test recipient/).count(),0);
 assert.deepEqual(f.calls.find(c=>c.op==='sendShip'),{op:'sendShip',id:shipId,confirm:'sendShip',proof:{proof:true},carrier:'Viettel Post',tracking:'VT-9001'})
});
test('owner warehouse deep link opens a verified warehouse once and then returns to dashboard',async t=>{
 const f=await setup(t,'owner',{warehouse:'scm',stack:shipHeld('paid')});
 await f.show('Keep Stack · SCM Hobby Store');
 assert.equal(f.calls.at(-1).id,'scm');
 await f.click('Quay lại quản lý');await f.show('Tài khoản liên kết');
 assert.equal(f.calls.filter(c=>c.op==='stack').length,1)
});
test('owner link to unknown warehouse never requests stack or reveals details',async t=>{
 const f=await setup(t,'owner',{warehouse:'90',stack:shipHeld('paid')});
 await f.show('Tài khoản liên kết');
 assert.equal(f.calls.filter(c=>c.op==='stack').length,0)
});
test('owner cannot open a seller dispatch surface by direct link, partner cannot follow link to SCM',async t=>{
 const f=await setup(t,'owner',{warehouse:'81',partners:[{id:'81',name:'Kho B'}],stack:shipHeld('accepted')});
 await f.show('Tài khoản liên kết');assert.equal(f.calls.filter(c=>c.op==='stack').length,0);
 const g=await setup(t,'partner',{warehouse:'scm',stack:shipHeld('accepted')});
 await g.show('Đơn #101');assert.equal(g.calls.filter(c=>c.op==='stack').length,0)
});

test('fee checkout tolerates omitted checkout SKU only with the matching variant and price',async t=>{
 const shop=shopForShip();shop.cart=feeCart();delete shop.cart.items[0].sku;
 const f=await setup(t,'buyer',{shop,stack:shipHeld('ready')});
 await f.click('Thanh toán phí ship');await f.show('Checkout opened');
 assert.deepEqual(shop.adds,[])
});

test('manager verifies incoming goods before the separate payout step',async t=>{
 const r={number:'#1022',name:'Kho A',cid:'21',oid:'91',task:'receive',since:51,delivery:'ship'};
 const intake={rows:[r],now:99900,counts:{receive:1},overdue:1,page:1,ships:0,pickups:1};
 const inspect={number:r.number,arrived:false,binding:'v01',lines:[{name:'Album A',quantity:2}]};
 const f=await setup(t,'owner',{intake,inspect});
 await f.click('Nhập kho & giao hàng');await f.show('1 đơn quá hạn gửi');await f.size();
 await f.click('Kiểm hàng nhập kho');await f.show('Album A');await f.size();
 await f.click('Xác nhận nhập kho');assert.ok(!f.calls.some(d=>d.op==='receiveStock'));
 await f.page.locator('[name=checked]').check();await f.click('Xác nhận nhập kho');
 await f.page.locator('dialog [value=yes]').click();await f.show('Đã nhận hàng tại SCM.');
 assert.deepEqual(f.calls.filter(d=>d.op==='receiveStock'),[{id:'21',orderId:'91',checked:true,op:'receiveStock',confirm:'receiveStock',binding:'v01',proof:{proof:true}}]);
 assert.ok(!f.calls.some(d=>d.op==='recordPayout'));
 r.task='send';Object.assign(inspect,{arrived:true,allLines:inspect.lines,stage:'ready'});
 await f.click('Cập nhật');await f.click('Kiểm tra để giao');await f.page.locator('[name=tracking]').fill('SCM-911');
 await f.page.locator('[name=checked]').check();await f.click('Ghi nhận đã gửi khách');
 await f.page.locator('dialog [value=yes]').click();await f.show('Đã ghi nhận mã vận đơn.');
 assert.equal(f.calls.find(d=>d.op==='recordDispatch').tracking,'SCM-911')
});
test('manager lists a retail product on behalf of the selected partner, bound to a single retry key',async t=>{
 const f=await setup(t,'owner',{partners:[{id:'15',name:'Kho A',active:true}]});
 await f.click('Đăng sản phẩm hộ');await f.show('Đăng hộ Kho A · #15');await f.size();
 await f.page.getByLabel('Tên sản phẩm').fill('Sleeves');await f.page.locator('[name=stock]').fill('20');
 await f.page.getByLabel('Giá bán').fill('15000');await f.page.getByLabel('Khối lượng').fill('20');await f.photo();
 for(let i=0;i<2;i++){await f.click('Xem lại trước khi đăng');await f.click('Đăng lên website')}
 await f.show('Đã đăng sản phẩm');
 const [a,b]=f.calls.filter(d=>d.op==='createProduct');
 assert.equal(a.partnerId,'15');assert.equal(b.key,a.key);assert.equal(b.partnerId,'15')
});
test('shipping can be requested during intake but staff cannot send prematurely',async t=>{
 const stack=shipHeld();stack.rows.length=1;stack.rows[0].ready=false;
 const f=await setup(t,'buyer',{stack});await f.show('SCM đang gom hàng');
 assert.equal(await f.page.locator('[data-action=requestPickup]').count(),0);
 await f.click('Ship hàng Keep Stack');await f.show('Hàng cần gửi');
 const paid=shipHeld('paid');paid.rows.length=2;paid.rows.forEach(r=>r.ship.ready=false);
 const m=await setup(t,'owner',{stack:paid,warehouse:'scm'});
 await m.show('Đã nhận yêu cầu. SCM sẽ gửi chung một kiện khi đủ hàng.');
 assert.equal(await m.page.locator('[data-action=acceptShip],[data-action=shipAddress]').count(),0)
});
test('paid direct orders expose a private packed-only address and confirm carrier handoff separately',async t=>{
 const {page,show,click,calls,size,order}=await setup(t,'partner');
 await show('Đơn #101');await show('2 · Giao về SCM');
 Object.assign(order,direct);
 await click('Làm mới');await show('1 · Giao thẳng cho khách');await size();
 assert.equal(await page.locator('[data-action=directAddress]').count(),0);
 assert.equal(await page.getByText('Nhận đơn').count(),0);
 await click('Đã đóng gói');await click('Xác nhận');await show('Xem địa chỉ giao hàng');
 assert.equal(calls.filter(x=>x.op==='directAddress').length,0);
 const recipient=page.getByText('0900000123');
 await click('Xem địa chỉ giao hàng');await recipient.waitFor();await size();
 assert.equal(await page.locator('.address script').count(),0);
 await click('Về đơn hàng');await show('Đơn #101');assert.equal(await recipient.count(),0);
 await click('Xem địa chỉ giao hàng');await recipient.waitFor();
 await page.evaluate(()=>{Object.defineProperty(document,'hidden',{value:true,configurable:true});document.dispatchEvent(new Event('visibilitychange'));delete document.hidden});
 await show('Đơn #101');assert.equal(await recipient.count(),0);
 await click('Xem địa chỉ giao hàng');await recipient.waitFor();
 await page.locator('[name=carrier]').fill('Express');
 await page.locator('[name=tracking]').fill('ABC 12');
 await click('Xác nhận đã gửi khách');await show('Kiểm tra tên hãng và mã vận đơn.');
 await page.locator('[name=tracking]').fill('ABC-12');
 await click('Xác nhận đã gửi khách');await click('Quay lại');
 assert.ok(!calls.some(x=>x.op==='sendDirect'));assert.equal(calls.filter(x=>x.op==='orderState').length,1);
 await click('Xác nhận đã gửi khách');await click('Đã bàn giao');
 await show('Đã ghi nhận vận đơn giao thẳng.');await show('Express · ABC-12');await size();
 assert.equal(await recipient.count(),0);assert.equal(await page.getByText('Đã gửi về SCM').count(),0);
 assert.deepEqual(calls.find(x=>x.op==='directAddress'),{op:'directAddress',id:'101',confirm:'directAddress',proof:{proof:true}});
 assert.deepEqual(calls.find(x=>x.op==='sendDirect'),{op:'sendDirect',id:'101',confirm:'sendDirect',binding:'e'.repeat(64),carrier:'Express',tracking:'ABC-12',proof:{proof:true}});
 assert.doesNotMatch(JSON.stringify(calls),/Private address|0900000123/);
 order.verified=99900;
 await click('Làm mới');await show('Đã xác minh giao hàng')
});
test('mixed, Keep Stack, pending, review and cancelled orders do not expose direct shipping controls',async t=>{
 const {page,show,click,order,calls}=await setup(t,'partner');
 await show('Đơn #101');order.state='packed';
 await click('Làm mới');await show('2 · Giao về SCM');
 await click('Đã gửi về SCM');await click('Xác nhận');await show('Chờ SCM nhập kho');
 assert.equal(calls.find(x=>x.op==='orderState').state,'sent');
 Object.assign(order,{state:'packed',...direct});
 for(const [route,payment,dueAt,label] of [['review','paid',null,'Chờ SCM kiểm tra'],['direct','paid',central.dueAt,'Chờ SCM kiểm tra'],['direct','pending',direct.dueAt,'Chưa gửi hàng'],['direct','review',direct.dueAt,'Chờ SCM kiểm tra'],['direct','cancelled',direct.dueAt,'Đơn đã hủy']]){
  Object.assign(order,{route,payment,dueAt});await click('Làm mới');await show(label);
  assert.equal(await page.locator('[data-action=directAddress],[data-action=advance]').count(),0)
 }
 assert.ok(!calls.some(d=>['directAddress','sendDirect'].includes(d.op)))
});
test('owner verifies successful direct delivery against a fresh binding without intake or payout',async t=>{
 const row={route:'direct',number:'#201',name:'Kho A',cid:'21',oid:'201',task:'direct',since:51,delivery:'ship',state:'packed'};
 const intake={rows:[row],now:99900,counts:{direct:1},overdue:0,page:1,ships:0,pickups:0};
 const inspect={number:row.number,route:'direct',binding:'v02',lines:[{name:'Album A',quantity:2}]};
 const f=await setup(t,'owner',{intake,inspect});
 await f.click('Nhập kho & giao hàng');await f.show('Chờ đối tác giao thẳng');await f.size();
 await f.click('Xem mặt hàng');await f.show('Chờ đối tác cập nhật vận đơn giao thẳng.');
 assert.equal(await f.page.locator('#receive-stock').count(),0);
 Object.assign(row,{task:'verify',state:'sent',shipped:99800,tracking:'TRACK-42',carrier:'Express'});
 Object.assign(inspect,{shipped:row.shipped,tracking:row.tracking,carrier:row.carrier});
 intake.counts={verify:1};
 await f.click('Quay lại danh sách');await f.click('Kiểm tra vận đơn');
 await f.show('Express · TRACK-42');await f.size();
 await f.click('Xác nhận giao thành công');assert.ok(!f.calls.some(d=>d.op==='verifyDirect'));
 await f.page.locator('[name=checked]').check();await f.click('Xác nhận giao thành công');
 await f.page.locator('dialog [value=yes]').click();await f.show('Đã xác minh giao hàng.');
 assert.deepEqual(f.calls.filter(d=>d.op==='verifyDirect'),[{id:'21',orderId:'201',checked:true,op:'verifyDirect',confirm:'verifyDirect',binding:'v02',proof:{proof:true}}]);
 assert.ok(!f.calls.some(d=>['recordDispatch','receiveStock','recordPayout'].includes(d.op)))
});
test('direct finance shows tracking instead of warehouse receipt while awaiting SCM verification',async t=>{
 const finance=statement();
 Object.assign(finance.rows[0],{state:'waiting',stage:'sent',route:'direct',carrier:'Express',tracking:'SCM-01'});
 const f=await setup(t,'partner',{name:'Kho A',finance});
 await f.click('Doanh thu');await f.show('Chờ xác minh giao hàng');await f.show('Express · SCM-01');await f.size();
 assert.equal(await f.page.getByText('Đã gửi về SCM').count(),0);
 assert.equal(await f.page.locator('[name=reference]').count(),0)
});
test('background updates show the new paid order route without recipient lookups',async t=>{
 const f=await setup(t,'partner');
 await f.show('Đơn #101');
 const poll=()=>f.page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
 Object.assign(f.order,{...direct,id:'102',number:'#102'});
 await poll();await f.show('Đơn hàng mới · 1 đơn giao thẳng cho khách');await f.show('1 · Giao thẳng cho khách');
 Object.assign(f.order,{...central,id:'103',number:'#103'});
 await poll();await f.show('Đơn hàng mới · 1 đơn giao về SCM');await f.show('2 · Giao về SCM');
 assert.ok(!f.calls.some(d=>['directAddress','sendDirect'].includes(d.op)))
});

test('paid assignments move straight to packing and one hub action regardless of any legacy fulfillment metadata',async t=>{
 const {page,calls,show,order,click,size}=await setup(t,'partner');
 await show('Đơn #101');
 for(const legacy of [{delivery:'stack',mixed:false},{delivery:'ship',mixed:true}]){
  Object.assign(order,legacy,{state:'new',actionable:true});
  await click('Làm mới');await show('2 · Giao về SCM');
  await show('Hạn gửi · 48 giờ từ lúc thanh toán');await size();
  const card=page.locator('article');
  assert.match(await card.innerText(),/23:32:21.*05\/01\/2030/);
  assert.match(await card.innerText(),/Ghi mã đơn trên từng túi, gửi trước hạn sớm nhất và xác nhận riêng từng đơn/);
  assert.doesNotMatch(await card.innerText(),/Keep Stack|nhiều kho|nhận đơn|chưa nhận|khách chọn|Giao hàng tận nơi/i);
  await click('Đã đóng gói');await click('Xác nhận');await show('Đã gửi về SCM');
  assert.equal(await page.locator('[data-action=directAddress]').count(),0);
  await click('Đã gửi về SCM');await click('Xác nhận');await show('Chờ SCM nhập kho');
  assert.equal(await card.locator('.deadline').count(),0)
 }
 assert.deepEqual(calls.filter(x=>x.op==='orderState').map(x=>x.state),['packed','sent','packed','sent'])
});
test('server time controls urgency, local packing remains available after cutoff and never extends payment deadlines',async t=>{
 const settings={serverNow:direct.dueAt-90,extra:[{...direct,id:'102',number:'#102',state:'new',actionable:true,payment:'paid',lines:[{name:'One',price:12000,quantity:1}]}]};
 const {page,calls,show,size,order,click}=await setup(t,'partner',settings);
 await show('1 · Giao thẳng cho khách');await show('2 · Giao về SCM');
 const cards=page.locator('article');
 assert.equal(await cards.first().locator('h2').innerText(),'Đơn #102');
 await show('Còn 1 phút');await show('Hạn gửi · 24 giờ từ lúc thanh toán');await size();
 assert.equal(await page.locator('.deadline strong.soon').count(),1);
 assert.match(await cards.first().innerText(),/23:32:21.*04\/01\/2030/);
 settings.extra=[];settings.serverNow=central.dueAt+300;order.overdue=true;
 await click('Làm mới');await show('Quá hạn 5 phút');
 assert.equal(await page.locator('.deadline strong.late').count(),1);
 await click('Đã đóng gói');await click('Xác nhận');await show('Đã gửi về SCM');
 await show('Quá hạn 5 phút');
 assert.deepEqual(calls.filter(x=>x.op==='orderState').map(x=>x.state),['packed']);
 await size()
});
test('owner sees both dispatch limits and no shipping countdown after the handoff',async t=>{
 const base={name:'Kho',cid:'21',since:paidAt,state:'new',delivery:'ship'};
 const rows=[{...base,...direct,task:'direct',number:'#100',oid:'100',overdue:true},
  {...base,...central,task:'transfer',number:'#101',oid:'101',overdue:false},
  {...base,...central,task:'receive',number:'#102',oid:'102',state:'kept',overdue:false}];
 const intake={rows,now:direct.dueAt+900,counts:{direct:1,transfer:1,receive:1},overdue:1,page:1,ships:0,pickups:0};
 const f=await setup(t,'owner',{intake});
 await f.click('Nhập kho & giao hàng');await f.show('1 đơn quá hạn gửi');
 await f.show('Hạn gửi · 24 giờ từ lúc thanh toán');await f.show('Hạn gửi · 48 giờ từ lúc thanh toán');
 await f.show('Quá hạn 15 phút');await f.show('Còn 23 giờ 45 phút');await f.size();
 assert.equal(await f.page.locator('.deadline').count(),2)
});
