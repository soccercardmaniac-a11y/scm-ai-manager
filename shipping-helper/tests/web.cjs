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
 assert.deepEqual(result,{ok:true,base:22000,discount:6000,total:16000,insured:450000,email:true,pickup:'Kho SCM',dimensions:'20 × 10 × 12 cm',voucher:'FLAT_A',
  offers:[{code:'FLAT_A',discount:6000,total:16000},{code:'SALE_20%',discount:4400,total:17600}]});
 assert.equal(await p.evaluate(()=>sent),0);
 assert.equal((await cmd('verify',{total:15999})).ok,false);
 assert.ok((await cmd('verify',{total:16000})).ok);
 assert.equal(await p.evaluate(()=>sent),0);
 assert.ok((await cmd('submit',{total:16000})).ok);
 assert.equal((await cmd('submit',{total:16000})).ok,false);
 assert.equal(await p.evaluate(()=>sent),1)
});
test('Wrapped Sapo button labels work, duplicate submit controls block booking',async t=>{
 const wrapped=html.replace(/>([^<>]+)<\/button>/g,'><span>$1</span></button>');
 const [p,cmd]=await fixture(t,wrapped);
 assert.equal((await cmd('quote')).total,16000);
 assert.equal((await cmd('verify',{total:16000})).ok,true);
 await p.evaluate(()=>{const b=document.querySelector('section button');b.after(b.cloneNode(true))});
 assert.equal((await cmd('submit',{total:16000})).ok,false);
 assert.equal(await p.evaluate(()=>sent),0)
});
test('A changed size, a missing axis, invalid unit or edit cannot reach submission',async t=>{
 const dims={dimensions:[24,13,16]};
 const [page,cmd]=await fixture(t,html);
 const result=await cmd('quote',dims);
 assert.equal(result.dimensions,'24 × 13 × 16 cm');
 assert.ok((await cmd('verify',{...dims,total:16000})).ok);
 assert.equal((await cmd('verify',{total:16000})).ok,false);
 assert.equal((await cmd('submit',{dimensions:[24,13,14],total:16000})).ok,false);
 await page.getByLabel('Dài').fill('23');
 assert.equal((await cmd('submit',{...dims,total:16000})).ok,false);
 assert.equal(await page.evaluate(()=>sent),0);
 for(const [form,args] of [
  [html.replace('Dài<input','Dài (mm)<input'),dims],
  [html.replace('Dài<input','Dài<input disabled'),dims],
  [html.replace('Cao<input','Sâu<input'),dims],
  [html,{dimensions:[1,2]}],[html,{dimensions:[12,1,61]}]
 ]){
  const [p,send]=await fixture(t,form);
  assert.equal((await send('quote',args)).ok,false);
  assert.equal(await p.evaluate(()=>sent),0)
 }
});
test('Pickup skips drop-off, disabled and over-threshold rows, confirms actual price against ranked list',async t=>{
 const [p,cmd]=await fixture(t,html.replace('Đồng giá 16.000Đ - Gói NSS','Giảm 18.000Đ đơn Gửi Tại Điểm Dịch Vụ'));
 const result=await cmd('quote');
 assert.deepEqual(result.offers,[{code:'SALE_20%',discount:4400,total:17600}]);
 assert.equal(result.voucher,'SALE_20%');
 assert.equal(await p.evaluate(()=>sent),0);
 const [p2,cmd2]=await fixture(t,html.replace('Đồng giá 16.000Đ - Gói NSS','Giảm 70% tối đa 4K'));
 assert.equal((await cmd2('quote')).ok,false);
 assert.equal(await p2.locator('#voucher').inputValue(),'');
 const [p3,cmd3]=await fixture(t,html.replace('role="option"','role="option" aria-setsize="12"'));
 assert.equal((await cmd3('quote')).ok,false);
 assert.equal(await p3.locator('#voucher').inputValue(),'');
});
test('No code when all are ineligible. Refuse unconfirmed totals without clicking submit',async t=>{
 const [p,cmd]=await fixture(t,html.replaceAll('role="option"','role="option" disabled'));
 const result=await cmd('quote');
 assert.deepEqual(result.offers,[]);
 assert.equal(result.total,22000);
 assert.equal(await p.evaluate(()=>sent),0);
 const [p2,cmd2]=await fixture(t,html.replace('"16,000₫"','"17,000₫"'));
 assert.equal((await cmd2('quote')).ok,false);
 assert.equal((await cmd2('submit',{total:17000})).ok,false);
 assert.equal(await p2.evaluate(()=>sent),0)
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
test('Six 500 g SPX offers, spaced codes, equal NSS fees, MUI toggles and late hydration',async t=>{
 const codes=[20,15,10,5].map((v,i)=>'SAMPLE000_ABC_WEEKDAY '+i+'_'+v+'%');
 const labels=codes.map((s,i)=>s+' - Giảm '+[20,15,10,5][i]+'% cho đơn từ '+(i%2?'18.000Đ':'22.000Đ'));
 const nss=['FLAT_A','FLAT_B'].map(k=>k+' - Đồng giá 16.000Đ - Gói NSS');
 const variants=[['mousedown',labels.concat(nss)],['focus',labels]];
 for(const [event,rows] of variants){
  const [p,cmd]=await fixture(t,html.replace(/<li role="option">.*?<\/ul>/,rows.map(s=>'<li role="option">'+s+'</li>').join('')+'</ul>'));
  await p.evaluate(type=>{
   const v=document.querySelector('#voucher'),list=document.querySelector('ul');
   v.removeAttribute('onclick');
   v.setAttribute('aria-controls','box');list.id='box';
   function toggle(){
    list.hidden=!list.hidden;
    v.setAttribute('aria-expanded',String(!list.hidden))
   }
   v.addEventListener(type,toggle);
   v.addEventListener('click',toggle);
   const w=document.querySelector('#weight');
   w.value='';
   document.querySelector('section').insertAdjacentHTML('afterbegin','<aside>Bổ sung thông tin thông tin địa chỉ giao hàng</aside>');
   document.querySelectorAll('button')[1].addEventListener('click',()=>setTimeout(()=>{
    w.value='500';document.querySelector('aside').remove()
   },570))
  },event);
  const result=await cmd('quote',{grams:500});
  assert.equal(result.ok,true,result.message);
  assert.equal(result.offers.length,rows.length);
  const ranked=rows.length===6?['FLAT_A','FLAT_B',...codes]:codes;
  assert.deepEqual(result.offers.map(o=>o.code),ranked);
  assert.equal(result.voucher,ranked[0]);
  assert.equal(result.total,rows.length===6?16000:17600);
  assert.equal(await p.evaluate(()=>sent),0)
 }
});
test('Missing address or address and phone are distinguished before any quote edits',async t=>{
 await Promise.all(['địa chỉ','địa chỉ, điện thoại'].map(async what=>{
  const [p,cmd]=await fixture(t,html.replace('Địa chỉ mẫu','Bổ sung thông tin thông tin '+what+' giao hàng'));
  const result=await cmd('quote');
  assert.equal(result.ok,false);
  assert.match(result.message,what.includes(',')?/thiếu địa chỉ và số điện thoại giao hàng/:/thiếu địa chỉ giao hàng/);
  assert.equal(await p.locator('#weight').inputValue(),'0');
  assert.equal(await p.evaluate(()=>sent),0)
 }))
});
