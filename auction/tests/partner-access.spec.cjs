/* Synthetic accounts and signed requests only. No live Sapo calls. */
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),{chromium}=require('playwright');
const read=name=>fs.readFileSync(__dirname+'/../'+name,'utf8');
const headers={'access-control-allow-origin':'https://shop.test','access-control-allow-methods':'POST,OPTIONS','access-control-allow-headers':'content-type'};
const proof={fresh:true},email='mai+scm@example.com',id='9007199254740993',token='signed-lookup';
const identity={email,id,name:'Đỗ Mai <img src=x>'};
const home=()=>({role:'owner',partners:[],staff:[],gradingReady:true,lookupReady:true,capacity:{live:1,upcoming:1,visible:2,bidders:3,offers:4}});
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{await browser?.close()});
async function portal(t,state=home(),width=1366){
 const page=await browser.newPage({viewport:{width,height:760},isMobile:width<500});
 page.setDefaultTimeout(5000);
 const calls=[],errors=[];
 page.on('pageerror',error=>errors.push(error.message));
 t.after(async()=>{await page.close();assert.deepEqual(errors,[])});
 await page.route('**/*',route=>{
  const req=route.request(),url=new URL(req.url());
  const json=body=>route.fulfill({headers,json:body});
  if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/dau-gia')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><style>body{margin:0}'+read('bid.css')+'</style><section id="scm-live"><div class="sl-wrap"><div id="host"></div></div></section><script type="module">import {mount} from "/partner.js"; mount(document.querySelector("#host"),async force=>({fresh:force}))</script>'});
  if(url.pathname==='/partner.js')return route.fulfill({contentType:'text/javascript',body:'const compress=async()=>"ZmFrZQ==";\n'+read('partner.js').replace('__PARTNER_CSS__',()=>JSON.stringify(read('partner.css')))});
  if(url.pathname==='/scm/auction/partner'){
   const body=req.postDataJSON();calls.push(body);
   const {op,role}=body;
   if(op==='view')return json(state);
   if(op==='orders')return json({orders:[],now:1798550700,page:1});
   if(op==='setOfferReviewer'){
    const p=state.partners.find(x=>x.id===body.id);
    if(p.reviewVersion!==body.version)return json({error:'changed'});
    p.partnerReviews=body.enabled;
    return json({id:p.id,partnerReviews:body.enabled,reviewVersion:++p.reviewVersion})
   }
   if(op==='setWarehouseOffers'){
    state.warehouseOffers=body.enabled;
    return json({warehouseOffers:body.enabled,warehouseOfferVersion:++state.warehouseOfferVersion})
   }
   if(op==='setProductOffers'){
    const p=state.products.find(x=>x.id===body.id);
    p.allowOffers=body.enabled;
    return json({id:p.id,allowOffers:p.allowOffers,offerVersion:++p.offerVersion})
   }
   if(op==='catalogFor')return json({...state.partners[0],warehouseOffers:false,warehouseOfferVersion:1,categories:['accessories']});
   if(op==='createProduct')return json({published:true});
   if(op==='lookupEmail'){
    if(state.lookup)return json(state.lookup);
    const partner=state.partners.find(p=>p.id===id),roles=state.staff.filter(s=>s.id===id).map(s=>s.role);
    if(partner?.active)roles.push('partner');
    return json({...identity,token,roles,kind:partner?.kind,partnerName:partner?.name})
   }
   if(op==='grantEmail'){
    if(state.grantError)return json({error:state.grantError});
    if(role==='partner')state.partners=[{...identity,kind:body.kind,name:body.name,active:true}];
    else state.staff.push({...identity,role});
    return json({saved:true})
   }
   if(op==='revokeStaff'){state.staff=state.staff.filter(s=>s.id!==body.id||s.role!==role);return json({saved:true})}
   if(op==='revoke'){state.partners.find(p=>p.id===body.id).active=false;return json({saved:true})}
  }
  errors.push(req.method()+' '+url.pathname);return route.abort()
 });
 await page.goto('https://shop.test/dau-gia?doi-tac=1#phan-quyen');
 await page.locator(state.role==='partner'?'main:not([inert]) nav':'main:not([inert]) section').first().waitFor();
 const button=name=>page.getByRole('button',{name,exact:true});
 const input=page.getByLabel('Email tài khoản SCM');
 const lookup=async()=>{
  await input.fill('  '+email.toUpperCase()+'  ');
  await input.press('Enter');
  await page.locator('#grant fieldset').waitFor()
 };
 const right=value=>page.locator('#grant [value="'+value+'"]');
 const review=button('Xem lại trước khi cấp quyền'),confirm=button('Xác nhận cấp quyền');
 const fits=async()=>assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 const snap=async name=>{if(process.env.SCM_ACCESS_SHOTS)await page.screenshot({path:process.env.SCM_ACCESS_SHOTS+'/'+name+'.png',fullPage:true})};
 return {page,calls,input,button,lookup,right,review,confirm,fits,snap}
}
test('Owner checks exact SCM account, grants and revokes a warehouse, retains kind and finance history',async t=>{
 const {page,calls,input,button,lookup,right,review,confirm,fits,snap}=await portal(t,home(),320);
 assert.doesNotMatch(await page.locator('main').innerText(),/ghép nối|sao chép đường dẫn/i);
 await page.locator('#phan-quyen:focus').waitFor();
 assert.ok(await page.locator('#phan-quyen').evaluate(el=>el.getBoundingClientRect().top<=101));
 await input.fill('not-an-email');await input.press('Enter');assert.equal(calls.length,1);
 await lookup();
 assert.deepEqual(calls.at(-1),{email,proof,op:'lookupEmail'});
 assert.equal(await page.locator('img').count(),0);
 assert.ok((await page.locator('#grant').textContent()).includes(identity.name));
 assert.ok(await review.isDisabled());
 assert.ok(await page.getByLabel('Tên kho đối tác').isHidden());
 await right('single').check();
 const name=page.getByLabel('Tên kho đối tác');
 await name.fill('Kho A & B');
 await fits();await snap('mobile-grant');
 await review.click();
 const dialog=page.getByRole('dialog');
 await dialog.waitFor();
 for(const s of [id,email,identity.name,'Kho A & B','Đối tác Thẻ lẻ'])assert.ok((await dialog.innerText()).includes(s));
 assert.ok(await dialog.evaluate(el=>el.scrollWidth<=el.clientWidth));
 await button('Quay lại').click();
 assert.equal(calls.length,2);
 await review.click();await confirm.click();
 await page.getByText('Đã cấp quyền “Đối tác Thẻ lẻ”.').waitFor();
 assert.deepEqual(calls.at(-2),{op:'grantEmail',proof,id,email,token,role:'partner',kind:'single',name:'Kho A & B',confirm:'grant'});
 await button('Đăng sản phẩm hộ').waitFor();
 await lookup();assert.ok(await right('single').isDisabled());assert.ok(await right('supplies').isDisabled());
 await button('Thu hồi quyền').click();await dialog.waitFor();
 assert.ok((await dialog.innerText()).includes(email));
 await button('Xác nhận thu hồi').click();await page.getByText('Đã thu hồi',{exact:true}).waitFor();
 assert.deepEqual(calls.at(-2),{op:'revoke',proof,id,confirm:'revoke'});
 assert.ok(await button('Doanh thu & hoa hồng').isVisible());assert.equal(await button('Đăng sản phẩm hộ').count(),0);
 await lookup();assert.ok(await right('supplies').isDisabled());
 await right('single').check();assert.equal(await name.inputValue(),'Kho A & B');
 await input.fill('other@example.com');assert.equal(await page.locator('#grant form').count(),0)
});
test('Only a revoked, unused Supplies warehouse may be explicitly converted to single cards',async t=>{
 const state=home();
 state.partners=[{id,kind:'supplies',name:'Kho A',active:false}];
 const {page,calls,lookup,right,review,confirm,button,fits}=await portal(t,state,320);
 await lookup();assert.ok(await right('single').isDisabled());
 state.lookup={...identity,token,roles:[],kind:'supplies',partnerName:'Kho A',suppliesHistory:'auction'};
 await lookup();await page.getByText(/Kho Supplies đã có phiên đấu giá/).waitFor();
 assert.ok(await right('single').isDisabled());
 delete state.lookup.suppliesHistory;state.lookup.canConvertUnusedSupplies=true;
 await lookup();await page.getByText(/Chuyển kho Supplies đã thu hồi/).waitFor();
 await right('single').check();await page.getByLabel('Tên kho đối tác').fill('Kho thẻ');
 await fits();await review.click();await page.getByText(/không thể đổi về Supplies/).waitFor();
 await button('Quay lại').click();assert.ok(!calls.some(c=>c.op==='grantEmail'));
 await review.click();await confirm.click();await page.getByText('Đã cấp quyền “Đối tác Thẻ lẻ”.').waitFor();
 assert.deepEqual(calls.at(-2),{op:'grantEmail',proof,id,email,token,role:'partner',kind:'single',
  name:'Kho thẻ',confirm:'grant',convertUnusedSupplies:true})
});
test('Independent shipping and Grading grants and revocations on an existing partner',async t=>{
 const state=home();
 state.partners.push({id,kind:'single',name:'Kho đối tác A',active:true,finance:{rate:300,totals:{due:70000}}});
 const {page,calls,button,lookup,right,review,confirm,fits,snap}=await portal(t,state);
 for(const role of ['shipping','grading']){
  await lookup();assert.ok(await right('single').isDisabled());assert.ok(await right('supplies').isDisabled());
  if(role==='grading')assert.ok(await right('shipping').isDisabled());
  await right(role).check();await review.click();
  await page.getByRole('dialog').waitFor();assert.ok((await page.getByRole('dialog').innerText()).includes(email));
  await confirm.click();await page.locator('[data-action="revokeStaff"][data-role="'+role+'"]').waitFor();
  assert.deepEqual(calls.at(-2),{op:'grantEmail',proof,id,email,token,role,confirm:'grant'})
 }
 await snap('desktop-roles');
 for(const width of [1366,960,761,760,375,320]){
  await page.setViewportSize({width,height:760});await fits()
 }
 await snap('mobile-roles');
 const remove=page.getByRole('button',{name:/Thu hồi quyền nhân viên giao hàng/});
 await remove.click();await page.getByRole('dialog').waitFor();
 await page.keyboard.press('Escape');await page.getByRole('dialog').waitFor({state:'hidden'});
 assert.ok(!calls.some(c=>c.op==='revokeStaff'));
 await remove.click();await button('Xác nhận thu hồi').click();
 await page.getByText('Đã thu hồi quyền “Nhân viên giao hàng”.').waitFor();
 assert.deepEqual(calls.at(-2),{op:'revokeStaff',proof,id,role:'shipping',confirm:'revoke'});
 assert.equal(await remove.count(),0);
 assert.equal(await page.locator('[data-action="revokeStaff"][data-role="grading"]').count(),1);
 assert.ok(await button('Đăng sản phẩm hộ').isVisible());
 await page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pagehide')));
 assert.ok(!(await page.locator('main').textContent()).includes(email));
 assert.equal(await page.locator('main article').count(),0)
});
test('Supplies capacity, grading outage and unavailable account lookup are independent',async t=>{
 const state=home();state.gradingReady=false;
 state.partners.push({id:'37',kind:'supplies',name:'Kho Supplies',active:true});
 const {page,calls,lookup,right,button,input,review,confirm}=await portal(t,state);
 await lookup();assert.ok(await right('supplies').isDisabled());assert.ok(await right('grading').isDisabled());
 assert.ok(await right('single').isEnabled());assert.ok(await right('shipping').isEnabled());
 state.partners[0].active=false;await button('Cập nhật').click();await page.getByText('Đã thu hồi',{exact:true}).waitFor();
 await lookup();await right('supplies').check();await page.getByLabel('Tên kho đối tác').fill('Phụ kiện');
 await review.click();await confirm.click();await page.getByText('Đã cấp quyền “Đối tác Supplies”.').waitFor();
 assert.deepEqual(calls.at(-2),{op:'grantEmail',proof,id,email,token,role:'partner',name:'Phụ kiện',kind:'supplies',confirm:'grant'});
 state.lookupReady=false;await button('Cập nhật').click();await page.locator('#lookup button:disabled').waitFor();
 assert.ok(await input.isDisabled());assert.ok(await button('Thu hồi quyền').isEnabled())
});
test('Invalid, unknown, expired, or changed identity cannot be reused',async t=>{
 const state=home();const {page,calls,input,right,lookup,review,confirm}=await portal(t,state);
 for(const [reply,message] of [
  [{error:'email_not_found'},/Không tìm thấy tài khoản/],
  [{...identity,roles:[],token,email:'someone-else@example.com'},/Thông tin tài khoản đã thay đổi/],
  [{error:'email_ambiguous'},/Có nhiều tài khoản/]
 ]){
  state.lookup=reply;
  await input.fill(email);await input.press('Enter');await page.getByText(message).waitFor();
  assert.equal(await page.locator('#grant form').count(),0)
 }
 assert.ok(!calls.some(c=>c.op==='grantEmail'));
 state.lookup=null;state.grantError='lookup_expired';
 await lookup();await right('shipping').check();await review.click();await confirm.click();
 await page.getByText(/Kết quả đã hết hạn/).waitFor();
 assert.equal(await page.locator('#grant form').count(),0);assert.equal(await page.locator('[data-action=revokeStaff]').count(),0);
 state.lookup={error:'forbidden'};await input.fill(email);await input.press('Enter');await page.getByText(/chưa có quyền thực hiện/).waitFor();
 assert.equal(await input.count(),0)
});
test('A regular member gets contact guidance and personal Keep Stack only',async t=>{
 const {page,calls}=await portal(t,{role:'member'});
 assert.match(await page.locator('main').innerText(),/liên hệ chủ cửa hàng SCM/);
 assert.doesNotMatch(await page.locator('main').innerText(),/ghép nối|tạo mã|đường dẫn/i);
 assert.equal(await page.locator('form,input,[data-action=revokeStaff],[data-action=revoke]').count(),0);
 assert.equal(await page.getByRole('link',{name:'Keep Stack của tôi'}).getAttribute('href'),'/dau-gia?kho=1');
 assert.deepEqual(calls,[{op:'view',proof:{fresh:false}}])
});
test('Previously approved photo staff without profile details can be identified and revoked while email lookup is offline',async t=>{
 const state=home();state.lookupReady=false;
 state.staff.push({id,role:'grading',name:'',email:''},{id,role:'shipping',name:'',email});
 const {page,calls,button}=await portal(t,state);
 await page.locator('[data-action=revokeStaff][data-role=grading]').click();
 const dialog=page.getByRole('dialog');await dialog.waitFor();
 assert.ok((await dialog.innerText()).includes(id));assert.match(await dialog.innerText(),/Grading/);
 await button('Xác nhận thu hồi').click();
 await page.getByText('Đã thu hồi quyền “Nhân viên chụp ảnh Grading”.').waitFor();
 assert.deepEqual(calls.at(-2),{op:'revokeStaff',proof,id,role:'grading',confirm:'revoke'});
 assert.equal(await page.locator('[data-action=revokeStaff]').count(),1);
 assert.equal(await page.locator('[data-action=revokeStaff]').getAttribute('data-role'),'shipping');
 assert.ok(await button('Tra cứu tài khoản').isDisabled())
});

test('Per-item and whole-warehouse offer choices survive refresh, stay away from auctions and drafts',async t=>{
 const state={role:'partner',name:'Kho thẻ',kind:'single',categories:['single-cards'],warehouseOffers:true,warehouseOfferVersion:0,
  lots:[{id:'SCM-1',title:'Thẻ đấu giá',opening:0,end:1798550800}],
  products:[{id:'88',name:'Thẻ A',stage:'published',price:35000,allowOffers:true,offerVersion:0},
   {id:'89',name:'Thẻ B',stage:'publishing',price:40000}]};
 const {page,button,calls,fits}=await portal(t,state,320);
 await button('Sản phẩm').click();
 const warehouse=page.getByLabel('Cho khách trả giá tại kho này'),item=page.getByLabel('Cho phép trả giá · Thẻ A');
 await item.waitFor();await fits();
 assert.equal(await page.locator('input[data-offer]').count(),2);
 assert.ok(await warehouse.isChecked());assert.ok(await item.isChecked());
 await item.click();await page.getByText('Đã lưu lựa chọn trả giá.').waitFor();
 assert.deepEqual(calls.at(-1),{op:'setProductOffers',confirm:'setProductOffers',enabled:false,id:'88',version:0,proof});
 await warehouse.click();await page.getByText('Đã tạm dừng nhận trả giá cho kho.').waitFor();
 assert.deepEqual(calls.at(-1),{op:'setWarehouseOffers',confirm:'setWarehouseOffers',version:0,enabled:false,proof});
 await button('Làm mới').click();
 await page.locator('main:not([inert]) input[data-offer="warehouse"]').waitFor();
 assert.equal(await item.isChecked(),false);assert.equal(await warehouse.isChecked(),false);
 await warehouse.click();await page.getByText('Đã bật lại theo lựa chọn của từng sản phẩm.').waitFor();
 assert.ok(await warehouse.isChecked());assert.equal(await item.isChecked(),false);
 await button('Đấu giá').click();await button('Tạo phiên đấu giá').click();
 await page.getByLabel('Tên sản phẩm').waitFor();
 assert.equal(await page.locator('input[data-offer],input[name=allowOffers]').count(),0);
 await button('Quay lại kho').click();await button('Sản phẩm').click();await button('Đăng sản phẩm').click();
 assert.ok(await page.getByLabel('Cho phép trả giá',{exact:true}).isChecked());
 await fits()
});

test('SCM can opt out of offers before publishing for a partner even with a paused warehouse',async t=>{
 const state=home();state.partners=[{id,kind:'supplies',name:'Kho B',active:true}];
 const {page,button,calls,fits}=await portal(t,state,360);
 await button('Đăng sản phẩm hộ').click();
 const allow=page.getByLabel('Cho phép trả giá',{exact:true});
 await allow.waitFor();await fits();
 assert.ok(await allow.isChecked());
 await allow.uncheck();
 await page.locator('[name=name]').fill('Toploader');
 for(const [key,value] of [['price','35000'],['stock','2'],['grams','10']])await page.locator('[name='+key+']').fill(value);
 await page.locator('input[type=file]').setInputFiles({name:'cart.jpg',mimeType:'image/jpeg',buffer:Buffer.from('synthetic')});
 await page.locator('#photos figure').waitFor();
 await button('Xem lại trước khi đăng').click();await page.getByText('Chỉ mua ngay',{exact:true}).waitFor();
 await button('Đăng lên website').click();await page.getByText('Đã đăng sản phẩm',{exact:true}).waitFor();
 assert.equal(calls.at(-1).op,'createProduct');assert.equal(calls.at(-1).partnerId,id);assert.equal(calls.at(-1).allowOffers,false)
});

test('Owner confirms review permission for exactly one active warehouse, independently of intake',async t=>{
 const state=home();
 state.partners=[{id,kind:'single',active:true,partnerReviews:false,reviewVersion:1,name:'Kho 1'},
  {id:'32',kind:'supplies',active:true,partnerReviews:false,reviewVersion:2,name:'Kho 2'},
  {id:'33',kind:'single',active:false,partnerReviews:false,reviewVersion:4,name:'Kho đã thu hồi'}];
 const {page,calls,button,fits,snap}=await portal(t,state,320);
 const box=page.getByLabel('Cho đối tác cùng duyệt trả giá · Kho 1');
 assert.equal(await page.locator('[data-reviewer]').count(),2);
 assert.equal(await page.locator('input[data-offer]').count(),0);
 await fits();await box.click();
 const dialog=page.getByRole('dialog');
 assert.ok((await dialog.innerText()).includes('#'+id));assert.match(await dialog.innerText(),/phản hồi đầu tiên/);
 assert.ok(await dialog.evaluate(el=>el.scrollWidth<=el.clientWidth));
 await button('Quay lại').click();assert.equal(calls.length,1);
 assert.equal(await box.isChecked(),false);
 await box.click();await button('Cho phép cùng duyệt').click();
 await page.getByText('SCM và đối tác cùng duyệt trả giá cho kho này.').waitFor();
 assert.deepEqual(calls.at(-1),{op:'setOfferReviewer',confirm:'setOfferReviewer',enabled:true,id,version:1,proof});
 assert.equal(await box.isChecked(),true);
 assert.equal(await page.getByLabel('Cho đối tác cùng duyệt trả giá · Kho 2').isChecked(),false);
 await fits();await snap('review-owner');
 await box.click();await button('Chỉ SCM duyệt').click();
 await page.getByText('Chỉ SCM duyệt trả giá cho kho này.').waitFor();
 assert.deepEqual(calls.at(-1),{op:'setOfferReviewer',confirm:'setOfferReviewer',enabled:false,id,version:2,proof});
 assert.equal(await box.isChecked(),false);
 state.partners[0].reviewVersion=8;
 await box.click();await button('Cho phép cùng duyệt').click();
 await page.getByText('Trạng thái vừa thay đổi. Hãy cập nhật lại.').waitFor();
 assert.equal(calls.at(-1).op,'view');
 assert.equal(await box.isChecked(),false)
});

test('Warehouse intake and shop pause never grant reviewer rights or remove the authorized inbox',async t=>{
 const state={role:'partner',name:'Kho A',kind:'single',categories:['single-cards'],partnerReviews:false,shopOffers:true,
  warehouseOffers:true,warehouseOfferVersion:0,lots:[],products:[]};
 const {page,button,calls,fits,snap}=await portal(t,state,320);
 await button('Sản phẩm').click();
 const intake=page.getByLabel('Cho khách trả giá tại kho này');
 const inbox=page.locator('a[href="/account#scm-offers-inbox"]');
 await intake.waitFor();await fits();
 assert.equal(await page.locator('input[data-reviewer]').count(),0);
 assert.equal(await inbox.count(),0);
 assert.match(await page.locator('[data-intake]').innerText(),/Chỉ SCM duyệt/);
 state.shopOffers=false;state.partnerReviews=true;
 await button('Làm mới').click();
 await inbox.waitFor();await fits();
 assert.match(await page.locator('[data-intake]').innerText(),/SCM đang tạm dừng/);
 assert.match(await page.locator('[data-intake]').innerText(),/Bạn và SCM đều có thể duyệt/);
 assert.equal(await intake.isChecked(),true);
 await intake.click();
 await page.getByText('Đã lưu. SCM vẫn tạm dừng nhận trả giá toàn shop.').waitFor();
 assert.equal(await intake.isChecked(),false);
 assert.equal(await inbox.count(),1);
 await snap('review-partner');
 assert.deepEqual(calls.at(-1),{op:'setWarehouseOffers',confirm:'setWarehouseOffers',version:0,enabled:false,proof});
 state.partnerReviews=false;
 await button('Làm mới').click();
 await page.getByText(/Chỉ SCM duyệt/).waitFor();
 assert.equal(await inbox.count(),0);
 assert.equal(await intake.isChecked(),false);
 assert.equal(calls.some(r=>r.op==='setOfferReviewer'),false)
});
