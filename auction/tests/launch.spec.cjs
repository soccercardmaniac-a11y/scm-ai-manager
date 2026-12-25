/* Only a simulated storefront and simulated owner API. No real session. */
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright');
const read=ext=>fs.readFileSync(path.join(__dirname,'../desk.'+ext),'utf8');
const desk=read('js').replace('__SCM_CSS__',()=>JSON.stringify(read('css')));
const id='SCM-123ABC456EDF', now=Date.parse('2026-12-23T11:46:00+07:00')/1000;
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{if(browser)await browser.close()});
async function detail(t,props={},live=true,items=null){
 const page=await browser.newPage({viewport:{width:375,height:840}});
 const item={id,rev:5,title:'daka barca',description:'test',phase:'draft',status:'draft',opening:1000,
   participants:0,bids:0,step:1000,price:1000,photos:['a'.repeat(64)],proxy:true,start:now-60,stop:now+86340,...props};
 const errors=[],writes=[],reads=[];
 page.setDefaultTimeout(4500);
 page.on('pageerror',e=>errors.push(e.message));
 const headers={'access-control-allow-origin':'*','access-control-allow-methods':'POST, OPTIONS','access-control-allow-headers':'content-type'};
 await page.route('**/*',async r=>{
  const req=r.request(), u=new URL(req.url());
  if(req.method()==='OPTIONS')return r.fulfill({status:204,headers});
  if(u.host==='shop.test'&&u.pathname==='/dau-gia')return r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><div id="root"></div><script type="module">import {mount} from "/desk.js";mount(document.querySelector("#root"),async()=>({demo:true}));</script>'});
  if(u.host==='shop.test'&&u.pathname==='/desk.js')return r.fulfill({contentType:'application/javascript',body:desk});
  if(u.pathname!=='/scm/auction/desk'){errors.push(u.pathname);return r.abort()}
  const d=req.postDataJSON(),ok=json=>r.fulfill({headers,json});
  if(d.op==='overview')return ok({live,assignablePartners:props.assignablePartners||[],housekeeping:item.housekeeping,phoneMode:item.phoneMode,phones:item.phones,saleMode:true,minimum:1,maximum:1e10,items:items||[item],review:[],withdrawals:[],now});
  if(d.op==='detail')return ok({item,history:[],bids:[],holds:[],orders:[],now});
  if(d.op==='photo')return ok({image:'/9j/2Q=='});
  if(d.op==='reviewWinner'){
   reads.push(d);
   return ok(item.reviewResponse||{orderId:item.orderId||null,orderNumber:'1028',total:item.price,fulfillment:'stack',
    count:1,items:[{id,title:item.title,price:item.price}],decision:'pending',canApprove:false,canCancel:true,reviewToken:'snapshot'})
  }
  writes.push(d);
  if(item.errorOn===d.op)return ok({error:item.errorCode||'review_changed'});
  if(d.op==='approveWinner')Object.assign(item,{status:'paid',paid:true,checkoutStatus:'paid',waitReconciliation:false,fulfillment:'stack'});
  if(d.op==='approveWinner'&&d.manualReference)Object.assign(item,{manualPayment:true,manualMatch:'pending',paymentReferenceTail:d.manualReference.slice(-4)});
  if(d.op==='cancelWinner')Object.assign(item,{orderId:null,checkoutStatus:null,waitReconciliation:false,canRelist:item.status==='expired',canBanWinner:item.status==='expired'});
  if(d.op==='phoneIssue'){
   item.phones[0].stage='sent';
   return ok({code:'032105',phone:'0900000111',expires:now+300})
  }
  if(d.op==='banWinner')Object.assign(item,{canBanWinner:false,unpaidConfirmedAt:now,auctionBanned:true});
  if(d.op==='relist'){
   Object.assign(item,{id:'SCM-A11111111111',relistedFrom:id,status:'draft',phase:'draft',start:null,stop:null,rev:1,sale:false,leader:null,canRelist:false,unpaidConfirmedAt:null,participants:0,bids:0});
   return ok({id:item.id,saved:true})
  }
  if(d.op==='assignPartner')for(const row of d.items){
   const draft=(items||[item]).find(x=>x.id===row.id);
   draft.partnerName=props.assignablePartners.find(x=>x.id===d.partnerId).name;
   Object.assign(draft,{partnerId:d.partnerId,stockCode:row.stockCode,rev:row.rev+1})
  }
  if(d.op==='save')Object.assign(item,{categoryMode:d.category,category:d.category,stop:d.stop,specs:d.specs});
  if(d.op==='finishSale'){
   if(item.bump){
    Object.assign(item,{bids:2,price:2000,participants:2});
    return ok({error:'changed'})
   }
   Object.assign(item,{status:item.bids?'won':'empty',leader:item.bids?'22':null,winnerCart:!!item.bids,
    scheduledStop:item.stop,stop:now,paymentHours:12,deadline:item.bids?now+43200:null})
  }
  if(d.op==='publishNow')Object.assign(item,{phase:'listed',sale:true,status:'open',start:now});
  return ok({id,saved:true})
 });
 t.after(async()=>{await page.close();assert.deepEqual(errors,[])});
 await page.goto('https://shop.test/dau-gia?quan-tri=1'+(items?'':'&phien='+id));
 if(items)await page.locator(items.length?'#search':'#pane').waitFor();
 else await page.getByText('daka barca',{exact:true}).waitFor();
 const button=name=>page.getByRole('button',{name,exact:true});
 return {page,item,writes,button,reads}
}
test('missed start needs explicit live sale confirmation, never changes original close',async t=>{
 const {page,item,writes,button}=await detail(t);
 assert.ok(await button('Mở ngay').isEnabled());
 assert.equal(await button('Lên lịch đấu giá').count(),0);
 await button('Mở ngay').click();
 const dialog=page.getByRole('dialog');
 const message=await dialog.innerText();
 assert.match(message,/bán thật/);assert.match(message,/12 giờ/);assert.match(message,/11:45:00 24\/12\/26/);assert.match(message,/1\.000₫/);
 assert.ok(!message.includes('\\n'));
 await button('Quay lại').click();
 assert.equal(writes.length,0);
 await button('Mở ngay').click();await button('Xác nhận mở bán').click();
 await page.getByText('Đã mở phiên đấu giá.',{exact:true}).waitFor();
 assert.equal(writes.length,1);
 assert.equal(writes[0].op,'publishNow');assert.equal(writes[0].confirm,'publishNow');
 assert.equal(writes[0].rev,5);assert.equal(writes[0].id,id);
 assert.ok(!('start' in writes[0]||'stop' in writes[0]));
 assert.equal(item.stop,now+86340);assert.equal(item.start,now)
});
test('switches from schedule to open on reaching start without submitting',async t=>{
 const {button,writes}=await detail(t,{start:now+2});
 assert.ok(await button('Lên lịch đấu giá').isEnabled());
 await button('Mở ngay').waitFor();assert.ok(await button('Mở ngay').isEnabled());assert.deepEqual(writes,[])
});
test('no start allows immediate opening',async t=>{
 const {button}=await detail(t,{start:null,phase:'preview',status:'preview'});
 assert.ok(await button('Mở ngay').isEnabled())
});
for(const [reason,props,live,marker] of [
 ['expired',{stop:now},true,'Đã qua giờ kết thúc'],['missing end',{stop:null},true,'đặt giờ kết thúc'],
 ['offline',{},false,'Tạm ngừng mở phiên mới'],['missing image',{photos:[]},true,'thêm ít nhất một ảnh']
]){
 test('explains why opening is disabled — '+reason,async t=>{
  const {page,button,writes}=await detail(t,props,live);
  assert.ok(await button('Mở ngay').isDisabled());assert.ok(await page.getByText(marker).isVisible());assert.deepEqual(writes,[])
 })
}
const running={phase:'listed',status:'open',sale:true,bids:1,participants:1,leader:'22'};
test('early close is separate from cancelling and confirms the full price and deadline',async t=>{
 const {page,button,writes}=await detail(t,running);
 assert.ok(await button('Hủy phiên').isEnabled());
 await button('Kết thúc ngay').click();
 const message=await page.getByRole('dialog').innerText();
 assert.match(message,/Giá chốt 1\.000₫/);assert.match(message,/12 giờ/);
 await button('Quay lại').click();assert.deepEqual(writes,[]);
 await button('Kết thúc ngay').click();await button('Xác nhận kết thúc').click();
 await page.getByText('Đã đưa vào giỏ người thắng.',{exact:false}).waitFor();
 assert.equal(writes.length,1);const x=writes[0];
 assert.equal(x.op,'finishSale');assert.equal(x.confirm,'finishSale');
 assert.equal(x.price,1000);assert.equal(x.stop,now+86340);assert.equal(x.bids,1);assert.equal(x.participants,1);
 assert.equal(x.rev,5);assert.equal(x.id,id);
 assert.equal(await button('Kết thúc ngay').count(),0);
 assert.ok(await page.getByText('23:46:00 23/12/26',{exact:true}).isVisible())
});
test('rejects stale price and asks for a new explicit confirmation',async t=>{
 const {page,button,writes}=await detail(t,{...running,bump:true});
 await button('Kết thúc ngay').click();await button('Xác nhận kết thúc').click();
 await page.getByText(/Phiên vừa thay đổi/).waitFor();
 await button('Kết thúc ngay').click();
 assert.match(await page.getByRole('dialog').innerText(),/Giá chốt 2\.000₫/);assert.equal(writes.length,1)
});
test('does not offer early settlement on a scheduled auction',async t=>{
 const {button}=await detail(t,{...running,status:'upcoming',start:now+600,bids:0,leader:null});
 assert.equal(await button('Kết thúc ngay').count(),0)
});
test('empty auction clearly promises no winner or order',async t=>{
 const {button,page}=await detail(t,{...running,bids:0,leader:null,participants:0});
 await button('Kết thúc ngay').click();
 assert.match(await page.getByRole('dialog').innerText(),/không có người thắng/)
});

test('manager still sees the original deadline for a winner before the change',async t=>{
 const {page}=await detail(t,{...running,status:'won',start:now-3600,stop:now-60,deadline:now-60+86400});
 await page.getByText('24 giờ sau khi chốt',{exact:true}).waitFor();
 assert.ok(await page.getByText('11:45:00 24/12/26',{exact:true}).isVisible())
});
test('phone queue masks phone until deliberate issuance, drops plaintext on close',async t=>{
 const token='c'.repeat(32);
 const {page,button,writes}=await detail(t,{phones:[{id:token,cid:'222',stage:'queued',created:now,expires:now+86400,masked:'09••• ••111'}]});
 await button('Danh sách phiên').click();
 await page.getByRole('button',{name:/Xác thực SĐT/}).click();
 await button('Cấp mã').click();
 await button('Quay lại').click();
 assert.equal(writes.length,0);
 assert.equal(await page.getByText('0900000111').count(),0);
 await button('Cấp mã').click();
 await button('Cấp mã ngay').click();
 const modal=page.getByRole('dialog');
 await modal.getByText('032105').waitFor();
 assert.equal(writes.length,1);
 assert.equal(writes[0].id,token);
 assert.equal(writes[0].confirm,'phoneIssue');
 assert.equal(await modal.locator('a').nth(0).getAttribute('href'),'tel:0900000111');
 assert.equal(await modal.locator('a').nth(1).getAttribute('href'),'sms:0900000111');
 await button('Đóng').click();
 await page.getByText('Chờ khách nhập mã').waitFor();
 assert.equal(await page.getByText('032105').count(),0);
 assert.equal(await button('Cấp mã').count(),0);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
});

const past={status:'expired',phase:'listed',sale:true,stop:now-44000,start:now-45000,leader:'22',deadline:now-800,price:75000,
 bids:4,participants:2,categoryMode:'pack',category:'pack',phones:[],phoneMode:'contact'};
const unpaid={...past,canBanWinner:true,canRelist:true,unpaidEvidence:'no_checkout',banApplies:true};
const review={...past,waitReconciliation:true,checkoutStatus:'review',orderId:'7676',banApplies:true};
const group={orderId:'7676',orderNumber:'1028',total:145000,fulfillment:'ship',count:2,decision:'paid',
 items:[{id,title:'daka barca',price:past.price},{id:'SCM-ABC',title:'Thẻ <b>khác</b>',price:50000}],
 canApprove:true,canCancel:false,reviewToken:'signed-order'};
test('owner can ban an eligible nonpayer then create a separate editable relist',async t=>{
 const {page,button,writes}=await detail(t,unpaid);
 assert.equal(await button('Đăng lại').count(),1);
 await button('Cấm người chơi').click();
 await page.getByRole('dialog').getByText(/vĩnh viễn/).waitFor();
 await button('Xác nhận cấm đấu giá').click();
 assert.equal(writes.length,0);
 await button('Quay lại').click();
 await button('Cấm người chơi').click();
 await page.getByRole('checkbox').check();
 await button('Xác nhận cấm đấu giá').click();
 await page.getByText('Đã cấm người chơi tham gia đấu giá.').waitFor();
 assert.equal(await button('Cấm người chơi').count(),0);
 await button('Đăng lại').click();
 assert.equal(writes.length,1);
 assert.equal(writes[0].customer,past.leader);
 assert.equal(writes[0].banApplies,true);
 assert.equal(writes[0].checkedPayment,true);
 assert.equal(writes[0].deadline,past.deadline);
 await page.getByRole('checkbox').check();
 await button('Tạo bản nháp').click();
 await page.locator('#editor').waitFor();
 assert.equal(await page.locator('[name=category]').inputValue(),'pack');
 assert.equal(await page.locator('[name=start]').inputValue(),'');
 assert.equal(await page.locator('[name=stop]').inputValue(),'');
 await page.locator('[name=category]').selectOption('single');
 await page.locator('[name=stop]').fill('2026-12-23T22:00');
 await button('Lưu nháp').click();
 await button('Chỉnh sửa').waitFor();
 assert.equal(writes[2].category,'single');
 assert.deepEqual(writes.map(r=>r.op),['banWinner','relist','save']);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await button('Danh sách phiên').click();
 await button('Thanh toán').waitFor();
 assert.equal(await button('Xác thực SĐT').count(),0)
});
test('relisting a nonpayer needs its own attestation and does not ban',async t=>{
 const {page,button,writes}=await detail(t,unpaid);
 await button('Đăng lại').click();
 await button('Tạo bản nháp').click();
 assert.equal(writes.length,0);
 await page.getByRole('checkbox').check();
 await button('Tạo bản nháp').click();
 await page.locator('#editor').waitFor();
 assert.deepEqual(writes.map(r=>r.op),['relist']);
 assert.equal(writes[0].checkedPayment,true);
 assert.equal(writes[0].banApplies,true)
});
test('old terms protect the account and an existing draft does not block the independent ban',async t=>{
 const a=await detail(t,{...unpaid,canBanWinner:false,banApplies:false});
 assert.equal(await a.button('Cấm người chơi').count(),0);
 assert.equal(await a.button('Đăng lại').count(),1);
 const b=await detail(t,{...unpaid,canRelist:false,relistedAs:'SCM-A',unpaidConfirmedAt:now});
 assert.equal(await b.button('Cấm người chơi').count(),1);
 assert.equal(await b.button('Đăng lại').count(),0);
 assert.equal(await b.button('Mở phiên đăng lại · SCM-A').count(),1)
});
test('review pending shows both actions, never approves unchecked and cancels separately from ban or relist',async t=>{
 const {button,writes,page,reads}=await detail(t,review);
 for(const name of ['Kiểm tra lại thanh toán','Cấm người chơi','Đăng lại'])assert.equal(await button(name).count(),0);
 await button('Duyệt đơn').click();
 await page.getByText('Chưa thể duyệt đơn',{exact:true}).waitFor();
 assert.equal(await button('Xác nhận duyệt đơn').count(),0);
 await button('Đóng').click();
 await button('Hủy đơn').click();
 await page.getByRole('dialog').getByText(/không tự cấm/).waitFor();
 await button('Xác nhận hủy đơn').click();
 assert.equal(writes.length,0);
 await page.getByRole('checkbox').check();
 await button('Xác nhận hủy đơn').click();
 await button('Cấm người chơi').waitFor();
 assert.equal(await button('Đăng lại').count(),1);
 assert.equal(reads.length,2);
 assert.ok(reads.every(r=>r.orderId===review.orderId&&r.op==='reviewWinner'&&!r.confirm&&!r.key&&!r.checkedPayment));
 assert.deepEqual(writes.map(w=>w.op),['cancelWinner']);
 assert.equal(writes[0].confirm,'cancelWinner');
 assert.equal(writes[0].reviewToken,'snapshot');
 assert.equal(writes[0].orderId,'7676');
 assert.equal(writes[0].checkedPayment,true)
});
const manualGroup={...group,decision:'pending',canApprove:false,canManual:true,canCancel:true};
test('mobile manual approval requires a valid transaction code, correct customer and full-order attestation',async t=>{
 const {button,writes,page}=await detail(t,{...review,checkoutGroupSize:2,reviewResponse:manualGroup});
 await page.setViewportSize({width:320,height:684});
 await button('Duyệt đơn').click();
 const dlg=page.getByRole('dialog'),code=dlg.getByLabel('Mã giao dịch ngân hàng');
 await code.waitFor();
 assert.equal(await code.getAttribute('autocomplete'),'off');
 assert.equal(await dlg.evaluate(d=>d.scrollWidth<=d.clientWidth),true);
 const text=await dlg.innerText();
 for(const s of ['tại SCM','Sapo vẫn chờ','đúng khách #22','nhận đủ 145.000₫','OTP'])assert.ok(text.includes(s),s);
 const submit=button('Xác nhận duyệt đơn'),ref='NX-7/48.2_XZ35';
 await code.fill(ref);
 await submit.click();
 assert.equal(writes.length,0);
 await dlg.getByRole('checkbox').check();
 for(const bad of ['','ABC12','A'.repeat(81),'éà???','12 34 56','ABC<123>']){
  await code.fill(bad);
  assert.ok(await code.evaluate(el=>!el.checkValidity()),bad)
 }
 await submit.click();
 assert.equal(writes.length,0);
 await code.fill('  '+ref+'  ');
 assert.ok(await code.evaluate(el=>el.checkValidity()));
 await submit.click();
 await page.getByText(/SCM duyệt thủ công/).waitFor();
 assert.deepEqual(writes.map(w=>w.op),['approveWinner']);
 assert.equal(writes[0].manualReference,ref);
 assert.equal(writes[0].reviewToken,manualGroup.reviewToken);
 assert.equal(writes[0].checkedPayment,true);
 assert.match(await page.locator('#sale-outcome').innerText(),/••••XZ35 · Chờ Sapo/);
 assert.equal(await page.getByText(ref).count(),0);
 await button('Danh sách phiên').click();
 await page.locator('[data-act=tab][data-id=dues]').click();
 await page.getByText(/••••XZ35 · Chờ Sapo/).waitFor();
 assert.equal(await page.getByText(ref).count(),0)
});
test('desktop manual approval never reveals a rejected reference and does not affect cancellation',async t=>{
 for(const [errorCode,warning] of [['review_duplicate',/Mã giao dịch đã được dùng/],['review_reference',/Mã giao dịch phải có/]]){
  const {button,writes,page}=await detail(t,{...review,reviewResponse:manualGroup,errorOn:'approveWinner',errorCode});
  await page.setViewportSize({width:1280,height:900});
  await button('Duyệt đơn').click();
  await page.getByLabel('Mã giao dịch ngân hàng').fill('TEST-XZ123');
  await page.getByRole('checkbox').check();
  await button('Xác nhận duyệt đơn').click();
  await page.getByText(warning).waitFor();
  assert.equal(await page.getByText('TEST-XZ123').count(),0);
  await button('Hủy đơn').click();
  await page.getByRole('dialog').waitFor();
  assert.equal(await page.getByLabel('Mã giao dịch ngân hàng').count(),0);
  await page.getByRole('checkbox').check();
  await button('Xác nhận hủy đơn').click();
  await button('Đăng lại').waitFor();
  assert.deepEqual(writes.map(w=>w.op),['approveWinner','cancelWinner']);
  assert.ok(!Object.hasOwn(writes[1],'manualReference'))
 }
});
test('manual provenance is masked after payment match and when Sapo needs review',async t=>{
 for(const [manualMatch,label] of [['matched','Đã khớp Sapo'],['review','Cần đối chiếu Sapo']]){
  const {page}=await detail(t,{...review,status:'paid',paid:true,checkoutStatus:manualMatch==='review'?'review':'paid',
   waitReconciliation:false,manualPayment:true,manualMatch,paymentReferenceTail:'hide-part-1234'});
  const text=await page.locator('#sale-outcome').innerText();
  assert.ok(text.includes('••••1234 · '+label));
  assert.ok(!text.includes('hide-part'))
 }
});
test('owner verifies the complete grouped order including fees before accepting paid wins',async t=>{
 const {button,writes,page}=await detail(t,{...review,checkoutGroupSize:2,reviewResponse:group});
 await button('Hủy đơn').click();
 await page.getByText('Chưa thể hủy đơn').waitFor();
 assert.equal(await button('Xác nhận hủy đơn').count(),0);
 await button('Đóng').click();
 await button('Duyệt đơn').click();
 const dlg=page.getByRole('dialog');
 await dlg.waitFor();
 const txt=await dlg.innerText();
 for(const phrase of ['Duyệt cả đơn gộp 2 món?','145.000₫','Thẻ <b>khác</b>','SCM-ABC','#1028','7676','Giao hàng'])assert.ok(txt.includes(phrase),phrase);
 assert.equal(await dlg.locator('li b').count(),0);
 await button('Quay lại').click();
 assert.equal(writes.length,0);
 await button('Duyệt đơn').click();await page.getByRole('checkbox').check();
 await button('Xác nhận duyệt đơn').click();
 await page.getByText('Đã duyệt đơn.',{exact:true}).waitFor();
 assert.equal(writes.length,1);
 assert.equal(writes[0].op,'approveWinner');
 assert.ok(!Object.hasOwn(writes[0],'manualReference'));
 assert.equal(writes[0].confirm,'approveWinner');
 assert.equal(writes[0].reviewToken,'signed-order');
 assert.equal(writes[0].price,past.price);
 assert.equal(writes[0].customer,past.leader);
 assert.equal(writes[0].deadline,past.deadline);
 assert.equal(writes[0].rev,5);
 assert.ok(writes[0].key&&writes[0].checkedPayment);
 assert.equal(await button('Cấm người chơi').count(),0);
 assert.equal(await button('Hủy đơn').count(),0);
 assert.match(await page.locator('#sale-outcome').innerText(),/Đã thanh toán/);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
});
test('stale approval never shows success, and undiscovered orders keep the original orderId null',async t=>{
 const {button,writes,page}=await detail(t,{...review,status:'won',waitReconciliation:false,orderId:null,
  reviewResponse:group,errorOn:'approveWinner'});
 await button('Duyệt đơn').click();
 await page.getByRole('checkbox').check();
 await button('Xác nhận duyệt đơn').click();
 await page.getByText(/Thông tin đã thay đổi/).waitFor();
 assert.equal(writes[0].orderId,null);
 assert.equal(await button('Hủy đơn').count(),1)
});
test('an ambiguous order awaiting reconciliation cannot be approved or cancelled',async t=>{
 const {button,writes,page}=await detail(t,{...review,checkoutStatus:'pending',
  reviewResponse:{...group,decision:'unsettled',canApprove:false,canCancel:false,canManual:true}});
 for(const op of ['Duyệt đơn','Hủy đơn']){
  await button(op).click();
  const dlg=page.getByRole('dialog');
  await dlg.waitFor();
  assert.match(await dlg.innerText(),/Chưa rõ trạng thái/);
  assert.equal(await dlg.getByRole('button').count(),1);
  await button('Đóng').click()
 }
 assert.deepEqual(writes,[]);
 assert.equal(await button('Đăng lại').count(),0)
});
test('review and late actions also appear in the payments tab, never grouped by customer alone',async t=>{
 const saved=(k,props)=>({...props,id:'SCM-'+k,title:'Thẻ '+k,rev:4,photos:[]});
 const {page,button,writes}=await detail(t,{},true,[saved('A',review),saved('B',unpaid)]);
 await page.locator('[data-act=tab][data-id=dues]').click();
 for(const name of ['Duyệt đơn','Hủy đơn','Cấm người chơi','Đăng lại'])await button(name).waitFor();
 await button('Đăng lại').click();
 assert.match(await page.getByRole('dialog').innerText(),/SCM-B/);
 await button('Quay lại').click();
 assert.equal(writes.length,0);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
});

test('optional public box and pack quantities round-trip on a narrow screen',async t=>{
 const {page,button,writes}=await detail(t,{specs:{boxes:2,packs:6,cards:4,notes:'Ảnh <i>minh họa</i>'}});
 await page.setViewportSize({width:320,height:820});
 await button('Chỉnh sửa').click();
 const field=name=>page.locator('[name='+name+']');
 assert.equal(await field('cards').inputValue(),'4');
 assert.equal(await field('notes').inputValue(),'Ảnh <i>minh họa</i>');
 assert.match(await page.locator('#specs-summary').textContent(),/48 thẻ/);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
 await field('boxes').fill('');
 assert.equal(await page.locator('#label-packs').innerText(),'Số pack');
 await field('packs').fill('0');
 await button('Lưu nháp').click();
 assert.deepEqual(writes,[]);
 await field('packs').fill('3');
 await field('referencePrice').fill('0');
 await button('Lưu nháp').click();
 assert.deepEqual(writes,[]);
 await field('referencePrice').fill('1450000');
 await field('notes').fill('  <b>Ảnh minh họa</b>  ');
 await field('category').selectOption('pack');
 await button('Lưu nháp').click();
 await button('Chỉnh sửa').waitFor();
 await page.getByText('Giá tham khảo',{exact:true}).waitFor();
 assert.deepEqual(writes[0].specs,{cards:4,packs:3,referencePrice:1450000,notes:'<b>Ảnh minh họa</b>'});
 assert.equal(await page.locator('.specs .lines').innerText(),'<b>Ảnh minh họa</b>');
 assert.equal(await page.locator('.specs .lines b').count(),0);
});
test('owner can open a published listing at its own public link',async t=>{
 const {page}=await detail(t,{...running,shareCode:10555});
 assert.equal(await page.getByRole('link',{name:'Xem trang khách'}).getAttribute('href'),'/dau-gia?page=10555')
});

test('owner list: prioritize live, upcoming and actionable results, still search or filter all history',async t=>{
 const saved=(k,status,props={})=>({id:'SCM-'+k,title:'Thẻ '+k,status,phase:'listed',sale:true,
  price:1000,step:1000,bids:0,participants:0,stop:now-86401,photos:[],...props});
 const items=[
  saved('A','archived',{phase:'archived'}),saved('B','empty',{photos:['older']}),
  saved('C','paid',{paid:true,collectedAt:now-50}),saved('D','expired',{canRelist:true}),
  saved('E','expired',{waitReconciliation:true}),saved('F','paid',{checkoutStatus:'review'}),
  saved('G','draft',{phase:'draft'}),saved('H','won',{paid:false}),
  saved('I','upcoming',{start:now+50,stop:now+150}),saved('J','open',{start:now-60,stop:now+30}),
  saved('K','open',{start:now-60,stop:now+20}),saved('L','empty',{stop:now-86399,photos:['recent']})
 ];
 const {page,button,writes}=await detail(t,{},true,items);
 const ids=()=>page.locator('#results .row').evaluateAll(nodes=>nodes.map(n=>n.dataset.id.slice(4)));
 await page.locator('#results .row').first().waitFor();
 assert.deepEqual(await ids(),['K','J','I','D','E','F','H','G','L']);
 await page.locator('#search').fill('the c');
 assert.deepEqual(await ids(),['C']);
 await page.locator('#search').fill('SCM-A');
 assert.deepEqual(await ids(),['A']);
 await page.locator('#search').fill('');
 await page.locator('#status').selectOption('all');
 assert.equal((await ids()).length,items.length);
 await page.locator('#status').selectOption('empty');
 assert.deepEqual(await ids(),['B','L']);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
 assert.deepEqual(writes,[])
});
test('owner can browse and search old lots without loading every row at once',async t=>{
 const items=Array.from({length:215},(_,k)=>({id:'SCM-'+k,title:'Thẻ '+k,status:'paid',phase:'listed',sale:true,
  price:1000,step:1000,bids:1,participants:1,stop:now-500000,photos:[],paid:true}));
 const {page,button,writes}=await detail(t,{},true,items);
 await button('Xem tất cả phiên').click();
 const rows=page.locator('#results .row');
 assert.equal(await rows.count(),100);
 await button('Trang sau').click();await button('Trang sau').click();
 assert.equal(await rows.count(),15);
 assert.equal(await rows.last().getAttribute('data-id'),'SCM-214');
 await button('Trang trước').click();
 assert.equal(await rows.first().getAttribute('data-id'),'SCM-100');
 await page.locator('#search').fill('SCM-214');
 assert.equal(await rows.count(),1);
 assert.equal(await button('Trang sau').count(),0);
 assert.deepEqual(writes,[])
});

test('owner capacity warning expands automatically without changing a sale',async t=>{
 const housekeeping={state:'ready',level:'warning',totalMiB:1024,freeMiB:214,lastRun:now-5,nextRun:now+21600,removedFiles:3};
 const {page,writes}=await detail(t,{housekeeping},true,[]);
 const panel=page.locator('details.capacity[open]');
 assert.match(await panel.innerText(),/214 \/ 1024 MiB/);
 assert.match(await panel.innerText(),/Đã dọn 3 ảnh/);
 assert.match(await panel.innerText(),/tăng tần suất/);
 assert.equal(writes.length,0);
});

test('owner can match the Sapo order number and guide payment without seeing its private URL',async t=>{
 const {page,writes}=await detail(t,{phase:'listed',sale:true,status:'won',bids:3,participants:2,leader:'222',
  stop:now-4,deadline:now+43196,orderId:'501',orderNumber:'1028',price:170000,checkoutStatus:'pending',receiptCheck:'ready'});
 const summary=await page.locator('#sale-outcome').innerText();
 assert.match(summary,/#1028 · ID 501/);
 assert.match(summary,/Mở lại đơn thanh toán/);
 assert.doesNotMatch(summary,/\/checkout\/thankyou/);
 assert.equal(writes.length,0)
});

const assignablePartners=[{id:'25',name:'Kho thẻ',kind:'single'},{id:'20',name:'Kho <A>',kind:'supplies'}];
test('owner assigns supplies in bulk only after confirming the exact account and items',async t=>{
 const saved=(k,props={})=>({id:'SCM-'+k,title:'Phụ kiện '+k,status:'draft',phase:'draft',
  category:'supplies',opening:0,stop:now+7200,rev:4,bids:0,photos:[],...props});
 const items=[saved('A'),saved('B'),saved('X',{phase:'listed',status:'open'}),saved('Y',{category:'single'}),
  saved('Z',{partnerName:'Đã gán'}),saved('M',{relistedFrom:'old'})];
 const {page,button,writes}=await detail(t,{assignablePartners},true,items);
 await button('Gán đối tác').click();
 await page.locator('#seller').selectOption('20');
 await button('Chọn tất cả').click();
 assert.equal(await page.getByRole('checkbox',{checked:true}).count(),2);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
 await button('Xem lại danh sách').click();
 const dialog=page.getByRole('dialog');
 const text=await dialog.innerText();
 assert.match(text,/Kho <A> \(#20\)/);assert.match(text,/SCM-A/);assert.match(text,/SCM-B/);
 await button('Quay lại').click();
 assert.equal(writes.length,0);
 await button('Xem lại danh sách').click();
 await button('Xác nhận gán').click();
 await page.getByText('Đã gán 2 phiên',{exact:false}).waitFor();
 assert.equal(writes.length,1);
 assert.equal(writes[0].op,'assignPartner');assert.equal(writes[0].confirm,'assignPartner');
 assert.equal(writes[0].partnerId,'20');assert.ok(writes[0].key);
 assert.deepEqual(writes[0].items,[{id:'SCM-A',rev:4},{id:'SCM-B',rev:4}]);
 assert.match(await page.locator('#results').innerText(),/Kho <A>/)
});
test('owner assigns one single from its draft with a private stock code',async t=>{
 const {page,button,writes}=await detail(t,{category:'single',categoryMode:'single',assignablePartners});
 await button('Gán đối tác').click();
 assert.equal(await page.locator('#seller').inputValue(),'25');
 await button('Xem lại danh sách').click();
 assert.equal(await page.getByRole('dialog').count(),0);
 await page.getByPlaceholder('Mã thẻ trong kho').fill('M-100');
 await button('Xem lại danh sách').click();
 await button('Xác nhận gán').click();
 await page.getByText(/Chủ hàng · Kho thẻ/).waitFor();
 assert.equal(writes.length,1);
 assert.deepEqual(writes[0].items,[{id,rev:5,stockCode:'M-100'}]);
 assert.equal(writes[0].partnerId,'25');
 assert.equal(await button('Gán đối tác').count(),0)
});
test('manager uses central pickup for partner items instead of closing only one line',async t=>{
 const {page,button}=await detail(t,{...running,status:'paid',paid:true,fulfillment:'stack',partnerName:'Kho thẻ',
   partnerId:'25',orderId:'987',paymentHours:12,checkoutStatus:'paid'});
 assert.equal(await button('Xác nhận đã giao').count(),0);
 await page.locator('a[href="/dau-gia?doi-tac=1&stack=scm"]').waitFor();
 assert.equal(await button('Gán đối tác').count(),0)
});
