const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path');
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>browser.close());
const binding='b'.repeat(32);
const job={order:'888',binding,grams:300,goods:450000,quoteId:'c'.repeat(32)};
const url='https://scmgroup.mysapo.net/admin/orders/888#scm-spx-desk-'+binding;
const source=['discount.js','assistant.js','sapo.js'].map(name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8')).join('\n');
async function fixture(t,content,href=url){
 const p=await browser.newPage();t.after(()=>p.close());
 await p.route('**/*',r=>r.request().isNavigationRequest()?r.fulfill({body:'<!doctype html><meta charset="utf-8">'+content,contentType:'text/html'}):r.abort());
 await p.goto(href);
 await p.evaluate(()=>{window.chrome??={};window.chrome.runtime={id:'mock',onMessage:{addListener(fn){window.receive=fn}}};window.sent=0});
 await p.addScriptTag({content:source});
 return [p,(action,more={})=>p.evaluate(m=>new Promise(r=>{window.receive(m,{id:'mock'},r)}),{...job,...more,action})]
}
const html='<button type="button">Yêu cầu đóng gói</button><button type="button" onclick="document.querySelector(&quot;section&quot;).hidden=false">Đẩy vận chuyển</button>'+
 '<section hidden><div><span>Đẩy qua đối tác vận chuyển</span><button type="button" onclick="sent++">Gửi yêu cầu vận chuyển</button></div>'+
 '<p>Địa chỉ giao hàng</p><p id="address">Địa chỉ mẫu</p><div><label>Tiền thu hộ COD<input value="0"></label></div>'+
 '<div><label for="weight">Khối lượng</label><div><input id="weight" value="0"><input role="combobox" value="g"><span>g</span></div></div>'+
 '<label>Dài<input value="20"></label><label>Rộng<input value="10"></label><label>Cao<input value="12"></label>'+
 '<label><input type="checkbox" checked>Gửi Email vận chuyển</label><b>Vận chuyển tích hợp</b>'+
 '<div id="providers"><span><span onclick="document.querySelector(&quot;article&quot;).hidden=false;document.querySelector(&quot;#providers&quot;).hidden=true"><span>SPX Express</span> - Chuẩn</span> : 22,000₫</span></div>'+
 '<article hidden><div><span>Địa chỉ lấy hàng chi tiết</span><br>Kho SCM</div>'+
 '<label>Gói dịch vụ<input role="combobox" value="standard"></label><label>Shop trả<input type="radio" checked></label><label>Khách trả<input type="radio"></label>'+
 '<label>Bảo hiểm hàng hóa<input type="checkbox" checked></label><label>Giá trị bảo hiểm<input value="210,000"></label>'+
 '<label>Mã giảm giá<input id="voucher" role="combobox" onclick="document.querySelector(&quot;ul&quot;).hidden=false"></label>'+
 '<ul hidden role="listbox"><li role="option">SALE_20% - Giảm 20% cho đơn từ 22.000Đ</li><li role="option">SMALL - Giảm 50% cho đơn từ 28.000Đ</li>'+
 '<li role="option" aria-disabled="true">DISABLED - Giảm 90%</li><li role="option">FLAT_A - Đồng giá 16.000Đ - Gói NSS</li></ul>'+
 '<button type="button" id="apply">Áp dụng</button>'+
 '<p>Lưu ý: SPX Express chỉ nhận tối đa 256 ký tự tên các sản phẩm.</p><div><span>Phí vận chuyển</span><br><span id="fee">22,000₫</span></div></article></section>'+
 '<script>document.querySelectorAll("li").forEach(e=>e.onclick=()=>{voucher.value=e.innerText.split(" - ")[0];e.parentElement.hidden=true});document.querySelector("#apply").onclick=()=>fee.textContent=voucher.value==="FLAT_A"?"16,000₫":"17,600₫"</script>';
test('Direct SPX: compare flat, percentage, threshold and disabled vouchers. No submit until verified. One click only.', async t=>{
 const [p,cmd]=await fixture(t,html);
 const result=await cmd('quote');
 assert.deepEqual(result,{ok:true,base:22000,discount:6000,total:16000,insured:450000,email:true,pickup:'Kho SCM',dimensions:'20 × 10 × 12 cm',voucher:'FLAT_A'});
 assert.equal(await p.evaluate(()=>sent),0);
 assert.equal((await cmd('verify',{total:15999})).ok,false);
 assert.ok((await cmd('verify',{total:16000})).ok);
 assert.equal(await p.evaluate(()=>sent),0);
 assert.ok((await cmd('submit',{total:16000})).ok);
 assert.equal((await cmd('submit',{total:16000})).ok,false);
 assert.equal(await p.evaluate(()=>sent),1)
});
test('Changing recipient or fee after quote, mismatched parcel, nonzero COD, wrong payer all block',async t=>{
 const [p,cmd]=await fixture(t,html);
 assert.ok((await cmd('quote')).ok);
 assert.equal((await cmd('submit',{binding:'x',total:16000})).ok,false);
 await p.evaluate(()=>document.querySelector('#fee').textContent='18,000₫');
 assert.equal((await cmd('submit',{total:16000})).ok,false);
 await p.evaluate(()=>{document.querySelector('#fee').textContent='16,000₫';document.querySelector('#address').textContent='Khác'});
 assert.equal((await cmd('submit',{total:16000})).ok,false);
 for(const content of [html.replace('COD<input value="0"','COD<input value="15000"'),html.replace('type="radio" checked','type="radio"')]){
  const [page,send]=await fixture(t,content);
  assert.equal((await send('quote')).ok,false);
  assert.equal(await page.evaluate(()=>sent),0)
 }
 assert.equal(await p.evaluate(()=>sent),0)
});
test('Open unique shipment, verify code and use carrier slip, never order invoice',async t=>{
 const [,cmd]=await fixture(t,'<a href="/admin/shipments/462">462</a>');
 assert.equal((await cmd('label')).shipment,'462');
 const [p,printer]=await fixture(t,'<span>SPXVN111</span><button type="button" onclick="sent++">In phiếu</button>',
  'https://scmgroup.mysapo.net/admin/shipments/462#scm-spx-print-'+binding);
 assert.equal((await printer('print',{tracking:'SPXVN112',shipment:'462'})).ok,false);
 assert.ok((await printer('print',{tracking:'SPXVN111',shipment:'462'})).ok);
 assert.equal(await p.evaluate(()=>sent),1)
});
