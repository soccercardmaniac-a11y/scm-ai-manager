(()=>{
'use strict';
const root=document.getElementById('scm-live');
const pick=id=>document.getElementById('sl-'+id);
const buyer=pick('contact')?.content.textContent.trim()||'';
pick('contact')?.remove();
const wallet=pick('wallet'),lots=pick('lots'),modal=pick('modal'),body=pick('body'),notice=pick('notice');
const api='https://scm-ai-manager.onrender.com/scm/auction/v1';
const vnd=n=>Number(n).toLocaleString('vi-VN')+'₫';
const when=t=>new Date(t*1000).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',dateStyle:'short',timeStyle:'medium'});
const msg={session:'Phiên đăng nhập đã hết. Vui lòng tải lại trang.',account:'Chưa xác minh được tài khoản Sapo.',member_store:'Tài khoản đã được xác thực. Dịch vụ lưu ví đang được kết nối.',registration:'Chưa thể lưu đăng ký ví. Bạn có thể thử lại sau.',offline:'SCM chưa mở giao dịch. Không có khoản tiền nào được thu.',slow:'Bạn thao tác quá nhanh. Hãy đợi một phút.',funds:'Số dư khả dụng không đủ.',price:'Giá vừa thay đổi. Cập nhật phiên để xem giá mới.',closed:'Phiên đã kết thúc hoặc chưa mở.',duplicate:'Thao tác đã được xử lý. Hãy cập nhật ví.',retry:'Vui lòng kiểm tra lịch sử ví trước khi thao tác lại.',cashier:'Không tạo được giỏ riêng đúng số tiền. Vui lòng kiểm tra giỏ hàng trước khi tiếp tục.',invalid:'Kiểm tra lại thông tin vừa nhập.',pending:'Bạn đã có một yêu cầu chờ xử lý.',expired:'Yêu cầu đã hết hạn. Nếu đã chuyển tiền, hãy liên hệ SCM để đối soát.',review:'Giao dịch cần SCM đối soát. Vui lòng không chuyển khoản lại.',service:'Chưa kết nối được ví. Hãy bấm Cập nhật để thử lại.'};
msg.entry='Bạn cần cọc một lần trước khi đặt giá.';
let state=null,busy=false,proof=null,last=0,reading=false,operation=null,refreshing=null;
const account=pick('proof')?.content.textContent.trim().split('.')[0];
const logged=!!account;
const empty=lots.firstElementChild.cloneNode(true);
let offset=0;
const clock=()=>Math.floor((Date.now()+offset)/1000);
pick('proof')?.remove();
const deskPath='/dau-gia?quan-tri=1';
function make(tag,text,cls){const el=document.createElement(tag);if(text!==undefined)el.textContent=text;if(cls)el.className=cls;return el}
const p=t=>make('p',t);
function button(label,action,cls='sl-btn'){let b=make('button',label,cls);b.type='button';b.addEventListener('click',action);return b}
function pair(a,b){const el=make('div',undefined,'sl-pair');el.append(make('span',a),make('strong',b));return el}
function show(title,...children){pick('dialog-title').textContent=title;pick('error').textContent='';body.replaceChildren(...children);if(!modal.open)modal.showModal();modal.scrollTop=0}
async function ticket(force=false){
 if(!logged)return '';
 if(!force&&proof&&Date.now()-last<45000)return proof;
 if(refreshing)return refreshing;
 refreshing=freshTicket();
 try{return await refreshing}finally{refreshing=null}
}
async function freshTicket(){
 const started=Date.now(),control=new AbortController(),timer=setTimeout(()=>control.abort(),26000);
 const flags={cache:'no-store',redirect:'error',referrerPolicy:'no-referrer',signal:control.signal};
 try{
  const response=await fetch(api,{...flags,method:'POST',credentials:'omit',headers:{'content-type':'application/json'},body:JSON.stringify({op:'challenge'})});
  if(!response.ok)throw Error('service');
  const {challenge,pages}=await response.json();
  if(!/^[a-f0-9]{48}$/.test(challenge)||!Array.isArray(pages)||pages.length!==2||!pages.every(n=>Number.isInteger(n)&&n>=100000000&&n<900000000))throw Error('service');
  const responses=await Promise.all(pages.map(async n=>{
   const r=await fetch('/dau-gia?page='+n,{...flags,credentials:'same-origin'});
   if(!r.ok)throw Error('service');
   const signed=(await r.text()).match(/<template id="sl-proof">([0-9]+\.[0-9]+\.[a-f0-9]{64})<\/template>/i)?.[1];
   if(!signed||signed.split('.')[0]!==account||signed.split('.')[1]!==String(n)){
    proof=null;wallet.replaceChildren(p(msg.session));lots.replaceChildren();state=null;modal.close();throw Error('session')
   }
   return signed
  }));
  proof={challenge,responses};last=started;return proof
 }finally{clearTimeout(timer)}
}
async function ask(op='view',data={},renew=false){
 const payload={...data,op,proof:await ticket(renew)};
 const control=new AbortController();const timer=setTimeout(()=>control.abort(),27000);
 try{
  const result=await fetch(api,{method:'POST',credentials:'omit',cache:'no-store',referrerPolicy:'no-referrer',redirect:'error',headers:{'content-type':'application/json'},body:JSON.stringify(payload),signal:control.signal});
  const next=await result.json();
  if(next.error==='session'&&logged&&!renew)return await ask(op,data,true);
  if(!result.ok||next.error)throw Error(next.error||'service');
  if(logged&&!next.verified)throw Error('session');
  return next
 }finally{clearTimeout(timer)}
}
function error(e){
 const text=msg[e.message]||msg.service;
 if(modal.open)pick('error').textContent=text;
 else notice.textContent=text;
 if(!state&&logged){wallet.replaceChildren(p(text),button('Thử kết nối lại',()=>reload()))}
}
function history(){
 const rows=state.wallet.history;
 const list=rows.map(r=>pair(r.name+(r.lot?' · '+r.lot:'')+' · '+when(r.at),r.amount?(r.amount>0?'+':'')+vnd(r.amount):r.held<0?vnd(-r.held)+' từ cọc':r.pending<0?vnd(-r.pending):'Đã ghi nhận'));
 for(const w of state.wallet.pending)list.unshift(button('Hủy yêu cầu rút '+vnd(w.amount),()=>submit('revoke',{reference:w.id}),'sl-link'));
 show('Lịch sử ví',...(list.length?list:[p('Bạn chưa có giao dịch nào.')]))
}
function withdraw(){
 const input=make('input');input.type='number';input.inputMode='numeric';input.required=true;input.min=1;input.max=state.wallet.free;input.value=Math.min(20000,state.wallet.free);input.setAttribute('aria-label','Số tiền rút');
 show('Yêu cầu rút tiền',pair('Khả dụng',vnd(state.wallet.free)),p('Số tiền muốn rút (đồng)'),input,p('Khoản này sẽ được giữ lại đến khi SCM đối soát. SCM sẽ liên hệ trực tiếp để xác nhận thông tin nhận tiền.'),button('Gửi yêu cầu rút',()=>{if(input.reportValidity())submit('withdraw',{amount:Number(input.value)})}))
}
const activate=()=>show('Kích hoạt ví đấu giá',p('SCM lưu trạng thái đăng ký theo tài khoản cửa hàng. Kích hoạt miễn phí, chưa thu cọc hay mở lệnh rút.'),button('Xác nhận kích hoạt',()=>submit('open')));
function renderWallet(){
 if(!logged)return;
 wallet.replaceChildren(make('span','✓ Đã xác thực tài khoản SCM','sl-ok'));
 if(state.manager){
  const manage=make('a','Quản lý đấu giá','sl-btn');manage.href=deskPath;
  manage.style.cssText='display:block;margin:12px 0;background:#8df1de;color:#092253;text-align:center;text-decoration:none';
  wallet.append(manage,p('Bạn đang sử dụng tài khoản quản trị.'));
  if(!state.opened&&!state.pilot&&!state.lots.some(l=>l.practice&&l.deposit&&l.status==='open'))return
 }
 if(!state.opened){
  wallet.append(p('Kích hoạt ví để theo dõi cọc và tiền hoàn theo tài khoản. Không mất phí.'),button('Kích hoạt ví đấu giá',activate));return
 }
 if(!state.wallet){wallet.append(p('Đã đăng ký ví'+(state.since?' · '+when(state.since):'')),p('Sổ giao dịch chưa mở. Hiện chưa thu cọc, trả giá hoặc rút tiền.'));return}
 const w=state.wallet;
 wallet.append(p('Số dư khả dụng'),make('strong',vnd(w.free),'sl-sum'),pair('Đang giữ cọc',vnd(w.held)),pair('Chờ rút',vnd(w.wait)),button('Lịch sử ví',history,'sl-link'));
 const item=state.lots.find(eligible);
 if(w.topup?.status==='paid'&&w.free>=20000)wallet.append(p('Đã nạp 20.000₫ vào ví.'));
 if(item||w.topup)funding(item,wallet);
 if(w.free>0)wallet.append(button('Yêu cầu rút tiền',withdraw));
 if(!state.live)wallet.append(p('Chưa mở nhận cọc mới.'))
 else if(w.history.some(r=>r.lot==='SCM-THU-COC-01'&&r.name==='Hoàn cọc'))wallet.append(p('Đã hoàn cọc thử 20.000₫ vào ví SCM.'))
}
Object.assign(msg,{
 cart:'Giỏ hàng vừa thay đổi. Hãy kiểm tra lại trước khi nạp.',
 cartRetry:'Chưa xác nhận được lần thêm trước. Nếu chưa đặt đơn, hãy tải lại trang và chọn Tiếp tục nạp ví.',
 cartRead:'Chưa đọc được giỏ Sapo. Hãy kiểm tra kết nối và thử lại.',
 cartGoods:'Giỏ còn sản phẩm. Hãy để riêng đơn mua hàng trước khi nạp ví.',
 cartNote:'Giỏ trống nhưng vẫn còn ghi chú. Bạn có thể giữ lại hoặc đồng ý thay ghi chú khi nạp.',
 cartDiscount:'Giỏ đang áp dụng ưu đãi. Vui lòng gỡ ưu đãi trước khi nạp ví.',
 cartOther:'Giỏ có khoản nạp chưa khớp với yêu cầu này. Kiểm tra giỏ và lịch sử ví. Nếu đã chuyển tiền, đừng chuyển lại.'
});
async function readCart(){
 const control=new AbortController(),timer=setTimeout(()=>control.abort(),9000);
 try{
  const r=await fetch('/cart.js',{cache:'no-store',credentials:'same-origin',redirect:'error',signal:control.signal});
  if(!r.ok)throw Error();
  const c=await r.json();
  if(c.item_count==='0')c.item_count=0;
  if(c.item_count===0&&c.items==null&&/^(0|0\.0+)$/.test(String(c.total_price)))c.items=[];
  if(!Number.isSafeInteger(c.item_count)||c.item_count<0||!Array.isArray(c.items)||
     (c.note!=null&&typeof c.note!=='string')||(c.currency&&c.currency!=='VND'))throw Error();
  if((c.item_count===0&&(c.items.length||Number(c.total_price??0)!==0))||
     (c.item_count>0&&!c.items.length))throw Error();
  return c
 }catch{throw Error('cartRead')}finally{clearTimeout(timer)}
}
const cleanCart=c=>Number(c.total_discount??0)===0&&Number(c.total_discounts??0)===0&&!c.discounts?.length;
const singleLine=(c,variant,amount)=>c.item_count===1&&c.items.length===1&&
 String(c.items[0]?.variant_id)===String(variant)&&c.items[0].quantity===1&&Number(c.total_price)===amount&&
 cleanCart(c)&&!c.items[0].discounts?.length;
function walletLine(c){
 const line=c.items[0];
 return singleLine(c,'244307329',20000)&&line.requires_shipping!==true&&
  (!line.sku||line.sku==='SCM-AUCTION-HOLD-20000')&&!Object.keys(line.properties||{}).length
}
function walletCart(c,q,consent){
 const note=c.note||'',empty=c.item_count===0;
 const known=q?.kind==='topup'&&q.amount===20000&&q.variant==='244307329'&&
  ['expired','voided','created'].includes(q.status)&&/^SCMA[0-9A-F]{24}$/.test(q.code)&&note===q.code;
 if(!empty&&!walletLine(c)){
  if(c.items.length===1&&String(c.items[0]?.variant_id)==='244307329')throw Error('cartOther');
  throw Error('cartGoods')
 }
 if(!cleanCart(c))throw Error('cartDiscount');
 if(!empty&&!known)throw Error('cartOther');
 if(empty&&note.trim()&&!known&&note!==consent)throw Error('cartNote');
 return {empty,note,known}
}
function cartLink(){
 const a=make('a','Xem giỏ hàng','sl-link');a.href='/cart';return a
}
function previewCart(box,go,q,permission){
 let version=0;
 async function preview(){
  if(version&&busy)return;
  const n=++version;
  permission.note=undefined;go.disabled=true;
  box.replaceChildren(p('Đang kiểm tra giỏ hàng…'));
  let cart;
  const active=()=>modal.open&&go.isConnected&&n===version;
  try{
   cart=await readCart();if(!active())return;
   const s=walletCart(cart,q);
   box.replaceChildren(p(!s.empty?'Giỏ chỉ có khoản nạp 20.000₫. Sẽ dùng lại mục này.':
    s.known?'Giỏ trống. Mã nạp cũ sẽ được cập nhật khi bạn xác nhận.':'Giỏ trống. Bạn có thể nạp ví.'));
   if(s.empty&&s.known){
    const clear=button('Gỡ mã nạp khỏi giỏ trống',async()=>{
     if(!active()||busy)return;
     go.disabled=true;clear.disabled=true;busy=true;
     try{
      const next=await ask(),prior=next?.wallet?.topup;
      const latest=walletCart(await readCart(),prior);
      if(!active()||!next.verified||!latest.empty||!latest.known||latest.note!==s.note)throw Error();
      const r=await fetch('/cart/update.js',{method:'POST',credentials:'same-origin',redirect:'error',body:new URLSearchParams({note:''})});
      if(!r.ok)throw Error()
     }catch{if(active())pick('error').textContent='Chưa gỡ được mã. Hãy kiểm tra lại giỏ.'}
     finally{busy=false;if(active())await preview()}
    },'sl-link');
    box.append(clear)
   }
   go.disabled=false
  }catch(e){
   if(!active())return;
   box.replaceChildren(p(msg[e.message]||msg.cartRead));
   if(e.message==='cartNote'){
    const label=make('label'),agree=make('input');
    agree.type='checkbox';agree.style.cssText='width:auto;margin:0 8px 0 0';
    label.style.cssText='display:block;padding:8px 0;cursor:pointer';
    label.append(agree,make('span','Tôi đồng ý thay ghi chú này bằng mã nạp ví.'));
    const note=cart.note;
    const summary=/^SCMA[0-9A-F]{24}$/.test(note)?'Mã giao dịch trước':note;
    const quote=make('div',summary);
    quote.style.cssText='padding:8px;background:white;border-radius:8px;max-height:96px;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere';
    agree.addEventListener('change',()=>{
     if(!active()||busy)return;
     permission.note=agree.checked?note:undefined;go.disabled=!agree.checked
    });
    box.append(quote,label)
   }else if(e.message!=='cartRead')box.append(cartLink());
   box.append(button('Kiểm tra lại giỏ',preview,'sl-link'))
  }
 }
 preview()
}
function tryHold(i){
 const start=method=>submit('holdTest',{lot:i.id,amount:20000,method});
 const rows=[pair('Cọc một lần','20.000₫'),pair('Hoàn về ví SCM',when(i.end)),p('Giao dịch tiền thật. Phiên này không bán thẻ. Muốn rút về ngân hàng, bạn cần gửi yêu cầu rút tiền sau khi được hoàn cọc.'),p('QR Sapo có hiệu lực tối đa 5 phút và kết thúc cùng phiên.')];
 if(state.wallet.free>=20000)rows.push(button('Cọc 20.000₫ từ ví',()=>start('wallet')));
 rows.push(button('Cọc bằng QR Sapo',()=>start('qr')));
 show('Thử cọc công khai',...rows)
}
function testPanel(i){
 const box=make('article',undefined,'sl-test'),label=make('span','', 'sl-until');
 const line=make('div',undefined,'sl-head');
 line.append(make('b','THỬ CỌC CÔNG KHAI'),label);
 box.append(line,make('strong','20.000₫','sl-price'),p('Cọc tiền thật một lần. Không trả giá, không bán thẻ.'),pair('Hoàn về ví SCM lúc',when(i.end)),p('SCM hoàn đủ cọc đã xác nhận khi phiên kết thúc. Bạn có thể gửi yêu cầu rút tiền từ ví.'));
 if(!logged){
  const a=make('a','Đăng nhập để thử cọc','sl-btn');a.href='/account/login?returnUrl=/dau-gia';box.append(a)
 }else if(i.held)box.append(make('b','✓ Đã giữ cọc 20.000₫'));
 else if(i.intent)box.append(button('Xem yêu cầu cọc',()=>instructions(i.intent)));
 else if(!state.live||clock()>=i.end-15)box.append(p('Đã ngừng nhận cọc mới.'));
 else if(!state.opened)box.append(button('Kích hoạt ví để thử cọc',activate));
 else box.append(button('Thử cọc 20.000₫',()=>tryHold(i)));
 lots.append(box);tickTest()
}
function tickTest(){
 for(const label of lots.querySelectorAll('[data-closes]')){
  const rest=Math.max(0,+label.dataset.closes-clock());
  const mins=Math.floor(rest/60)%60;
  const duration=(rest>=3600?Math.floor(rest/3600)+':'+String(mins).padStart(2,'0'):mins)+':'+String(rest%60).padStart(2,'0');
  label.textContent=rest?'Còn '+duration:'Đã hết giờ';
  if(!rest&&label.dataset.active==='yes'){
   label.dataset.active='no';
   for(const b of label.closest('article').querySelectorAll('.sl-btn'))b.disabled=true;
   reload()
  }
 }
 const el=lots.querySelector('.sl-until');if(!el||!state?.pilot)return;
 const n=Math.max(0,state.pilot.end-clock());
 el.textContent=n?'Còn '+Math.floor(n/60)+':'+String(n%60).padStart(2,'0'):'Đã kết thúc'
}
setInterval(tickTest,1000);
const labelOf=i=>i.practice?i.title.replace(/^\[Thử (?:2 phút|đến hết ngày)\] /,''):i.title;
const paid=i=>i.proxy&&i.deposit>0;
const cap=10000000000;
const saleRule=pick('settle').cloneNode(true);
function galleryFor(item){
 const pics=item.photos?.length?item.photos:[item.image];
 const gallery=make('div',undefined,'sl-gallery');
 const enlarge=button('',()=>zoom(0),'sl-photo');
 const image=make('img');image.alt=labelOf(item);image.src=pics[0];image.decoding='async';
 enlarge.setAttribute('aria-label','Xem ảnh lớn của '+labelOf(item));
 enlarge.append(image,make('span',pics.length>1?'Xem '+pics.length+' ảnh':'Phóng to'));
 const zoom=index=>{
  const large=make('img');large.src=pics[index];large.alt=labelOf(item);large.style.cssText='width:100%;max-height:64vh;object-fit:contain';
  const nav=make('div',undefined,'sl-head');
  if(pics.length>1)nav.append(button('‹ Trước',()=>zoom((index+pics.length-1)%pics.length),'sl-link'),p((index+1)+' / '+pics.length),button('Sau ›',()=>zoom((index+1)%pics.length),'sl-link'));
  show(labelOf(item),large,nav)
 };
 gallery.append(enlarge);
 if(pics.length>1){
  const thumbs=make('div',undefined,'sl-thumbs');
  pics.forEach((src,k)=>{const b=button('',()=>zoom(k),'sl-thumb'),img=make('img');img.src=src;img.alt='Ảnh '+(k+1);b.append(img);thumbs.append(b)});
  gallery.append(thumbs)
 }
 return gallery
}
function recent(item){
 const rows=(item.recentBids||[]).map(b=>pair((b.mine?'Bạn':'Người tham gia')+' · '+when(b.at),vnd(b.price)));
 show('Lịch sử trả giá',p(labelOf(item)),...(rows.length?rows:[p('Chưa có lượt trả giá nào.')]),p('Hiển thị tối đa 8 lượt gần nhất. Mức tối đa của mỗi người được giữ kín.'))
}
const previous=i=>i.practice&&i.intent?.legacySwitch===true?i.intent.code:undefined;
const warning=()=>make('div','Không thanh toán đơn cọc cũ. Nếu đã chuyển, hãy dừng tại đây và liên hệ SCM để đối soát.','sl-state sl-out');
const eligible=i=>logged&&state.opened&&state.wallet?.free<20000&&state.live&&i.topupReady!==false&&i.status==='open'&&i.proxy&&i.deposit===20000&&!i.held&&!i.readOnly&&(!state.manager||i.practice)&&(!i.intent||previous(i))&&i.next<=cap&&clock()<i.end-15;
function funding(item,box){
 const q=state.wallet.topup;
 if(q?.status==='review'||q?.status==='waiting'){
  box.append(p(q.status==='review'?msg.review:'Đang chờ Sapo xác nhận nạp ví. Không chuyển lại.'),button('Kiểm tra giao dịch',reload,'sl-link'));return
 }
 if(!item)return;
 if(!eligible(item)){box.append(p('Tạm dừng nạp ví cho phiên này.'));return}
 const resume=q?.status==='created';
 if(resume&&clock()>=q.expires){box.append(p(msg.expired));return}
 if(q?.status==='expired'||q?.status==='voided')box.append(p('Lần nạp trước đã đóng. Nếu đã chuyển tiền, đừng nạp lại. Hãy liên hệ SCM.'));
 box.append(button(resume?'Tiếp tục nạp ví':'Nạp ví 20.000₫ qua QR',()=>offer(item)))
}
function offer(item){
  const q=state.wallet.topup,resume=q?.status==='created';
  const permission={},box=make('div');
  box.setAttribute('role','status');
  box.style.cssText='padding:12px 14px;border-radius:10px;background:#f1f6fd;color:#17385c';
  const go=button(previous(item)?'Tôi chưa chuyển đơn cũ · Mở Sapo':resume?'Tôi chưa đặt đơn · Mở lại Sapo':'Xác nhận nạp qua Sapo',
    ()=>!go.disabled&&checkout(resume?q:null,item,go,permission.note));
  show('Nạp ví SCM · 20.000₫',p(labelOf(item)),...(['expired','voided'].includes(q?.status)?[p('Nếu đã chuyển cho lần nạp trước, không nạp lại.')]:[]),...(previous(item)?[warning()]:[]),
   p(resume?'Hạn nạp '+when(q.expires)+'. Nếu đã đặt đơn, đừng đặt lại.':'Có 5 phút từ khi xác nhận.'),
   p('Nạp ví không giao hàng. Tỉnh/thành mặc định là Hà Nội nếu chưa có địa chỉ.'),
   p('SCM chọn sẵn “Chuyển khoản QR tự động”. Kiểm tra tổng 20.000₫ rồi bấm “Đặt hàng” để lấy mã.'),
   p('Quét QR một lần rồi quay lại Đấu giá để cọc từ ví. Nếu đã chuyển, đừng nạp lại.'),...(buyer?[box]:[]),go);
  if(buyer)previewCart(box,go,q,permission)
}
let openFunds=logged&&new URLSearchParams(location.search).get('nap-vi')==='1';
function topupPanel(){
 if(!state){
  openFunds=true;
  show('Nạp tiền vào ví SCM',p('Đang kiểm tra tài khoản…'),button('Cập nhật',reload));reload();return
 }
 if(!state.opened)return activate();
 const w=state.wallet,a=w?.topup,i=state.lots.find(eligible);
 const explain=text=>show('Nạp tiền vào ví SCM',p(text),button('Đóng và cập nhật ví',()=>{modal.close();reload()}));
 if(!w||!state.live)return explain('Tạm dừng nạp tiền. Hãy cập nhật ví sau ít phút.');
 if(a?.status==='review')return explain(msg.review);
 if(a?.status==='waiting')return explain('Đang chờ Sapo xác nhận nạp ví. Không chuyển lại.');
 if(a?.status==='created'&&clock()>=a.expires)return explain(msg.expired);
 if(i)return offer(i);
 const open=state.lots.filter(l=>l.status==='open'&&l.deposit);
 if(open.some(l=>l.intent&&!l.held&&!previous(l)&&!l.intent.canUseWallet))return explain('Đơn cọc cũ đang được kiểm tra. Vui lòng không chuyển thêm tiền.');
 if(open.length&&open.every(l=>l.readOnly||state.manager&&!l.practice))return explain('Tài khoản này không thể tham gia các phiên đang mở.');
 if(open.length&&open.every(l=>l.held))return explain('Bạn đã cọc cho các phiên đang mở. Không cần nạp thêm.');
 if(w.free>=20000)return explain('Ví còn '+vnd(w.free)+'. Bạn đã đủ tiền cọc. Hãy chọn cọc bằng ví tại phiên muốn tham gia.');
 explain(open.length?'Phiên này tạm ngừng nhận cọc mới.':'Nạp tiền sẽ mở khi có phiên đấu giá cần cọc.')
}
function entry(item,box){
 const amount=item.deposit;
 const held=item.held;
 const canWallet=state.wallet?.free>=amount;
 const old=previous(item);
 const useWallet=()=>show('Cọc bằng ví SCM',p(labelOf(item)),...(old?[warning()]:[]),pair('Số dư khả dụng',vnd(state.wallet.free)),pair('Cọc một lần',vnd(amount)),pair('Còn lại trong ví',vnd(state.wallet.free-amount)),p('Sau khi cọc, bạn có thể đặt giá tối đa.'),p(item.practice?'Phiên thử không bán sản phẩm. Hết giờ, SCM hoàn toàn bộ cọc về ví.':'Nếu thắng, bạn được trừ cọc vào giá chốt. Nếu không thắng, bạn được hoàn cọc vào ví.'),button(old?'Tôi chưa chuyển đơn cũ · Cọc từ ví':'Xác nhận cọc '+vnd(amount),()=>submit('join',{lot:item.id,method:'wallet',amount,previous:old})));
 if(item.readOnly){box.append(p('Phiên thử dành riêng cho quản trị viên.'));return}
 if(!logged){
  const a=make('a','Đăng nhập để tham gia','sl-btn');a.href='/account/login?returnUrl=/dau-gia';box.append(a);return
 }
 if(state.manager&&!item.practice){box.append(p('Tài khoản quản trị không tham gia trả giá.'));return}
 if(item.intent&&!held&&!old){
  const review=item.intent.status==='review';
  if(review&&item.practice&&state.manager&&item.intent.expires<=clock()){
   box.append(p('Yêu cầu cọc đã hết hạn. Không chuyển tiền theo mã cũ.'),button('Kiểm tra hiển thị QR đã hết hạn',()=>depositQR(item.intent,true,undefined,0,true),'sl-link'));return
  }
  if(!review&&item.intent.canUseWallet&&canWallet&&state.live&&clock()<item.end-15)box.append(button('Cọc '+vnd(amount)+' bằng ví SCM',useWallet));
  box.append(p(review?msg.review:'Đang kiểm tra đơn cọc. Không chuyển tiền lần nữa.'),button('Kiểm tra giao dịch',reload,'sl-link'));return
 }
 if(!state.live){box.append(p('Tạm dừng nhận giá.'));return}
 if(item.practice&&!amount){
  if(item.leading)box.append(p('Bạn đang dẫn đầu.'));
  else box.append(button('Trả giá thử '+vnd(item.next),()=>submit('practiceBid',{lot:item.id,price:item.next,version:item.bids,method:'free'})));
  return
 }
 if(!paid(item)){box.append(p('Phiên đang cập nhật. Hãy tải lại trang.'));return}
 if(held){
  const label=item.leading?'Bạn đang dẫn đầu':item.myMax?'Bạn đã bị vượt giá':'Đã cọc '+vnd(amount)+' · Có thể trả giá';
  const lead=make('div',label,'sl-state'+(!item.leading&&item.myMax?' sl-out':''));
  lead.setAttribute('role','status');box.append(lead);
  if(!item.leading&&item.myMax)box.append(p('Đã có người đặt mức tối đa cao hơn hoặc đặt cùng mức trước bạn.'));
  if(item.myMax)box.append(pair('Giá tối đa của bạn',vnd(item.myMax)));
  if(item.next<=cap)box.append(button(item.leading?'Nâng giá tối đa':'Đặt giá tối đa',()=>bid(item)),p('Từ '+vnd(item.next)+' · Không thu thêm cọc'));
  else box.append(p('Đã đạt mức giá tối đa của hệ thống.'));
  return
 }
 if(clock()>=item.end-15||item.next>cap){box.append(p('Đã dừng nhận cọc mới.'));return}
 if(old)box.append(warning());
 if(!state.opened)box.append(button('Kích hoạt ví để tham gia',activate));
 else if(canWallet)box.append(button('Cọc '+vnd(amount)+' bằng ví SCM',useWallet));
 else if(state.wallet)funding(item,box)
}
function renderLots(){
 const demo=state.lots.some(l=>l.practice),allPractice=demo&&state.lots.every(i=>i.practice||i===state.pilot);
 const count=state.lots.filter(l=>l.status==='open').length;
 pick('count').textContent=count?count+' phiên đang mở':'Phiên đấu giá';
 root.classList.toggle('sl-running',!!count);
 root.querySelector('.sl-rules').hidden=allPractice&&state.lots.every(i=>!i.deposit);
 if(allPractice)pick('settle').textContent='Phiên thử không bán sản phẩm. SCM hoàn đủ cọc cho mọi người khi hết giờ, kể cả người dẫn đầu.';
 else pick('settle').replaceWith(saleRule.cloneNode(true));
 pick('demo').hidden=!!state.lots.length;
 if(state.lots.length)pick('demo').open=false;
 if(!state.lots.length){lots.replaceChildren(empty.cloneNode(true));return}
 lots.replaceChildren();
 for(const item of state.lots){
  if(item===state.pilot){testPanel(item);continue}
  const open=item.status==='open',closed=item.status==='won'||item.status==='finished';
  const section=make('article',undefined,'sl-lot'),details=make('div',undefined,'sl-details');
  section.dataset.lot=item.id;
  const bar=make('div',undefined,'sl-timing'),timer=make('strong',closed?'Đã chốt':'');
  if(open){timer.dataset.closes=item.end;timer.dataset.active='yes'}
  const mode=item.practice?'Phiên thử · Không bán':open?'Đang đấu giá':closed?'Đã kết thúc':item.status==='preview'?'Giới thiệu':'Sắp mở';
  bar.append(make('span',mode,open?'sl-active':''),timer);
  section.append(galleryFor(item),details);details.append(bar,make('h3',labelOf(item)));lots.append(section);
  if(item.status==='preview'){
   details.append(p('Chưa nhận giá hoặc cọc'),pair('Giá khởi điểm dự kiến',vnd(item.price)),pair('Bước giá',vnd(item.step)));
   if(item.start)details.append(p('Dự kiến mở lúc '+when(item.start)))
  }else{
   const stats=make('div',undefined,'sl-stats'),primary=make('div'),secondary=make('div');
   primary.append(make('span',item.bids?(closed?'Giá chốt':'Giá hiện tại'):'Giá khởi điểm'),make('strong',vnd(item.price),'sl-price'));
   const n=item.bids+' lượt trả giá';
   secondary.append(item.recentBids?.length?button(n+' ›',()=>recent(item),'sl-link'):make('span',n));
   if(Number.isInteger(item.participants))secondary.append(make('span',item.participants+' người tham gia'));
   stats.append(primary,secondary);details.append(stats);
   details.append(pair('Bước giá',vnd(item.step)));
   const upcoming=item.status==='upcoming';
   details.append(pair(upcoming?'Mở lúc':closed?'Đã chốt':'Chốt lúc',when(upcoming?item.start:item.end-(item.throughDay?1:0))));
   if(item.practice)details.append(make('div',item.deposit?'Cọc thật '+vnd(item.deposit)+'. Hết giờ hoàn đủ về ví SCM cho tất cả người tham gia.':'Thử miễn phí, không phát sinh đơn hàng.','sl-policy'));
   else if(!closed)details.append(pair('Cọc mỗi phiên',vnd(item.deposit)));
   const controls=make('div',undefined,'sl-actions');details.append(controls);
   if(item.status==='finished'){
    controls.append(p((item.highest?'Bạn dẫn đầu lượt thử. ':'')+'Phiên thử đã kết thúc. Không phát sinh nghĩa vụ mua hàng.'))
   }else if(item.status==='won'){
    controls.append(p(item.winner?'Bạn thắng phiên. Cọc đã được khấu trừ.':'Phiên đã kết thúc.'));
    if(item.winner)controls.append(p(item.paid?'Đã thanh toán':'Còn phải trả '+vnd(item.due)));
    if(item.intent)controls.append(button('Xem yêu cầu thanh toán',()=>instructions(item.intent)));
    else if(item.winner&&!item.paid&&item.paymentReady)controls.append(button('Thanh toán phần còn lại',()=>pay(item)))
   }else if(open)entry(item,controls)
  }
  if(!item.practice&&item.description)details.append(make('p',item.description,'sl-description'))
 }
 tickTest()
}
function pay(lot){
 show('Thanh toán giá thắng',pair('Giá chốt',vnd(lot.price)),pair('Cọc đã trừ','−'+vnd(lot.deposit)),pair('Còn lại',vnd(lot.due)),button('Mở thanh toán Sapo',()=>submit('pay',{lot:lot.id})))
}
function bid(lot,previous=0){
 const input=make('input'),stepper=make('div',undefined,'sl-step'),hint=p(''),form=make('form');
 input.type='text';input.inputMode='numeric';input.autocomplete='off';input.maxLength=25;
 input.id='sl-maximum';input.setAttribute('aria-describedby','sl-bid-hint');
 const label=make('label','Giá tối đa của bạn (₫)');label.htmlFor=input.id;
 hint.id='sl-bid-hint';
 const valid=n=>Number.isSafeInteger(n)&&n>=lot.next&&n<=cap&&(n-lot.next)%lot.step===0;
 const read=()=>/^(?:\d+|\d{1,3}(?:\.\d{3})+)$/.test(input.value.trim())?Number(input.value.replace(/\./g,'')):NaN;
 const less=button('−',()=>set(read()-lot.step),'sl-move'),more=button('+',()=>set(read()+lot.step),'sl-move');
 less.setAttribute('aria-label','Giảm một bước giá');more.setAttribute('aria-label','Tăng một bước giá');
 const confirm=button('Xem lại giá',()=>{});confirm.type='submit';
 const update=()=>{
  const n=read(),ok=valid(n);
  less.disabled=!ok||n<=lot.next;
  more.disabled=!ok||n+lot.step>cap;
  confirm.disabled=!ok;
  input.setAttribute('aria-invalid',String(!ok));
  hint.textContent=(n>cap?'Mức tối đa được phép là '+vnd(cap):'Từ '+vnd(lot.next)+' · Bước giá '+vnd(lot.step));
  confirm.textContent=ok?'Xem lại mức '+vnd(n):'Kiểm tra lại giá'
 };
 const set=n=>{input.value=n.toLocaleString('vi-VN');update()};
 set(valid(previous)?previous:lot.next);
 input.onfocus=()=>input.select();input.oninput=update;
 stepper.append(less,input,more);
 form.append(label,stepper,hint,confirm);
 form.onsubmit=e=>{
  e.preventDefault();
  const n=read();
  if(!valid(n))return;
  const rows=[p(labelOf(lot)),pair('Giá hiện tại',vnd(lot.price)),pair('Giá tối đa của bạn',vnd(n)),p(lot.practice?'Bạn đang trả giá thử. SCM hoàn cọc vào ví khi hết giờ.':'Nếu thắng, bạn thanh toán giá chốt trừ '+vnd(lot.deposit)+' đã cọc.'),button('Xác nhận đặt tối đa '+vnd(n),()=>submit('maxBid',{lot:lot.id,price:n,version:lot.bids})),button('Sửa giá',()=>bid(lot,n),'sl-link')];
  show('Xác nhận trả giá',...rows)
 };
 const rows=[p(labelOf(lot)),pair('Giá hiện tại',vnd(lot.price))];
 if(lot.myMax)rows.push(pair('Mức tối đa đã đặt',vnd(lot.myMax)));
 rows.push(p('SCM giữ kín mức tối đa và tự trả vừa đủ để dẫn đầu. Khi hai mức bằng nhau, người đặt trước được ưu tiên. Bạn chỉ có thể tăng mức đã đặt.'),form);
 show(lot.leading?'Nâng giá tối đa':'Đặt giá tối đa',...rows)
}
async function depositQR(i,owner=false,province,attempt=0,preview=false){
 const timer=pair('Thời gian còn lại',''),display=make('div',undefined,'sl-qr');
 timer.dataset.until=String(i.expires);timer.dataset.payment=i.code;
 display.setAttribute('role','status');display.append(p('Đang lấy mã QR từ Sapo…'));
 const check=owner?button('Cập nhật kết quả',()=>location.reload(),'sl-link'):button('Kiểm tra thanh toán',refreshReceipt,'sl-link');
 if(preview){
  delete timer.dataset.until;delete timer.dataset.payment;timer.hidden=true;
  show('Kiểm tra QR đã hết hạn',pair('Tiền cọc',vnd(i.amount)),timer,display,p('Chỉ xem lại hiển thị. Không chuyển tiền. Thao tác này không tạo đơn mới.'))
 }else show('Cọc qua QR Sapo',pair('Tiền cọc',vnd(i.amount)),timer,display,p(owner?'Kiểm tra riêng của quản trị viên. Không cần chuyển tiền để kiểm tra hiển thị QR.':'Mỗi phiên chỉ chuyển một lần. SCM tự cập nhật khi ngân hàng xác nhận.'),check);
 tickPayment();
 const active=()=>{
  if(!modal.open||!timer.isConnected)return false;
  if(preview)return true;
  if(clock()>=i.expires)return false;
  if(owner)return true;
  const row=state?.lots?.find(l=>l.intent?.code===i.code);
  return !!row&&!row.held&&row.status==='open'&&['created','waiting'].includes(row.intent.status)
 };
 if(!active())return;
 try{
  const r=await ask('directQR',{code:i.code,province,preview});
  if(!active())return;
  if(!r.verified||!!r.preview!==preview)throw Error('review');
  if(r.code!==i.code||r.amount!==20000||r.expires!==i.expires)throw Error('review');
  if(r.provinces){
   const select=make('select'),label=make('label','Tỉnh/thành thanh toán');
   select.id='sl-area';label.htmlFor=select.id;
   select.add(new Option('Chọn tỉnh/thành',''));
   for(const [id,name] of Object.entries(r.provinces))select.add(new Option(name,id));
   const go=button('Lấy mã QR 20.000₫',()=>{
    if(!select.value||go.disabled)return;
    go.disabled=true;depositQR(i,owner,select.value)
   });
   go.disabled=true;select.onchange=()=>{go.disabled=!select.value};
   display.replaceChildren(label,select,p('Sapo cần tỉnh/thành để cấp mã. Không cần địa chỉ giao hàng.'),go);
   check.hidden=true;return
  }
  let rendered=false,link;
  const paint=img=>{
   if(rendered||!active())return;
   rendered=true;
   if(!preview){display.replaceChildren(img);if(link)display.append(link);return}
   img.alt='Bản xem lại QR đã hết hạn';img.style.filter='blur(8px)';img.draggable=false;
   const cover=make('strong','Đã hết hạn · Không quét mã');
   cover.style.cssText='position:absolute;left:0;right:0;top:33%;padding:24px 4px;color:white;background:#8c1531';
   display.replaceChildren(img,cover)
  };
  if(r.image?.startsWith('data:image/png;base64,')){
   const img=make('img');img.src=r.image;img.alt='Mã QR Sapo cọc 20.000₫';paint(img)
  }else if(r.receiptPage?.startsWith(location.origin+'/checkout/')&&/^\/checkout\/(?:[^/]+\/)?thankyou(?:\/[^/]*)?\/?$/i.test(new URL(r.receiptPage).pathname)){
   const frame=make('iframe');
   link=make('a','Xem biên nhận Sapo','sl-link');
   link.href=r.receiptPage;link.target='_blank';link.rel='noreferrer noopener';
   frame.title='Mã thanh toán Sapo';frame.referrerPolicy='no-referrer';
   frame.style.position='absolute';frame.style.visibility='hidden';frame.style.pointerEvents='none';
   frame.setAttribute('sandbox','allow-scripts allow-same-origin allow-forms');
   let confirmed=false,why='';
   frame.src=r.receiptPage;
   frame.onload=()=>{
    if(!frame.isConnected||!active())return;
    try{
     const doc=frame.contentDocument;
     const form=doc?.querySelector('form[action*="authenticate/"]');
     if(!confirmed&&form){
      const target=new URL(form.getAttribute('action'),doc.location.href);
      const fields=[...form.elements].filter(el=>el.name);
      if(!buyer.includes('@')||!(/^[0-9]{1,18}$/.test(r.orderNumber||'')))why='Thiếu email hoặc số đơn.';
      else if(target.origin!==location.origin||!/^\/checkout\/authenticate\/[a-zA-Z0-9_-]{8,128}$/.test(target.pathname)||form.method.toLowerCase()!=='post')why='Địa chỉ xác minh đã thay đổi.';
      else if(doc.querySelector('input[type=password],[name=paymentMethod],[autocomplete=one-time-code],[class*=captcha]'))why='Cần xác minh bổ sung.';
      else if(!fields.every(el=>['FormType','orderNumber','email'].includes(el.name)||el.type==='submit'||el.type==='hidden'))why='Có trường xác nhận mới.';
      else if(!fields.some(el=>el.name==='email')||!fields.some(el=>el.name==='orderNumber'))why='Thiếu trường xác nhận trên biên nhận.';
      else{
       confirmed=true;
       fields.filter(el=>el.name==='orderNumber').forEach(el=>el.value=(el.placeholder?.includes('#')?'#':'')+r.orderNumber);
       fields.filter(el=>el.name==='email').forEach(el=>el.value=buyer);
       form.target='_self';
       if(frame.isConnected&&(preview||clock()<i.expires))HTMLFormElement.prototype.submit.call(form);
       return
      }
     }
     const scan=()=>{
      if(!frame.isConnected||!doc||!active())return;
      const matches=[...doc.querySelectorAll('img[alt*="qr" i],img[id*="qr" i],img[class*="qr" i],img[src*="vietqr" i],[class*="qr" i] img,[id*="qr" i] img,[id*="qr" i] canvas,[class*="qr" i] canvas,canvas[id*="qr" i],canvas[class*="qr" i]')].filter(el=>{
       const w=el.naturalWidth||el.width,h=el.naturalHeight||el.height;
       const label=[el.id,el.className,el.alt].join(' ');
       return w>=100&&w===h&&!/logo|icon|badge/i.test(label)
      });
      if(!matches.length||new Set(matches.map(x=>x.currentSrc||x.src||x)).size>1)return;
      const code=matches[0];
      const img=make('img');img.alt='Mã QR Sapo cọc 20.000₫';
      img.onload=()=>{if(img.naturalWidth>=100&&img.naturalHeight===img.naturalWidth&&frame.isConnected)paint(img)};
      img.src=code.tagName==='CANVAS'?code.toDataURL():code.currentSrc||code.src
     };
     for(const delay of [0,350,950,1800,3300,6200,9500])setTimeout(()=>{try{scan()}catch{}},delay)
    }catch(e){why='Chưa đọc được biểu mẫu xác nhận.'}
   };
   const label=r.orderNumber?'Đơn #'+r.orderNumber:'Đơn cọc';
   const progress=p(preview?'Đang kiểm tra biên nhận Sapo…':label+' · Đang tải mã QR…');
   display.replaceChildren(progress,frame);
   if(preview){
    setTimeout(()=>{
     if(!frame.isConnected||!active())return;
     let reason='Chưa tìm thấy hình QR trên biên nhận này.';
     try{
      const doc=frame.contentDocument,txt=doc?.body?.innerText||'';
      if(!doc)reason='Trình duyệt chưa đọc được biên nhận Sapo.';
      else if(doc.querySelector('input[type="email"],input[name="email"]'))reason='Sapo cần xác nhận thông tin để xem biên nhận. '+(why||(confirmed?'Đã gửi thông tin xác nhận.':'Biểu mẫu đã thay đổi.'));
      else if(/hết hạn|quá hạn/i.test(txt))reason='Sapo đã đóng mã QR của đơn.';
      else if(/QR|chuyển khoản/i.test(txt))reason='Biên nhận đã mở được. Đơn cũ không hiển thị ảnh QR.';
     }catch{}
     display.replaceChildren(p(reason))
    },12000);
    return
   }
   // Poll only this verified order. Keep Sapo's single receipt frame alive
   // while the backend waits for its QR. Never repeat the join or cart flow.
   const delays=[3000,6000,12000,20000];
   let tries=0,running=false;
   const waiting=()=>!rendered&&active()&&frame.isConnected;
   const retry=button('Tải lại QR của đơn này',()=>poll(true),'sl-link');
   retry.hidden=true;
   display.append(link,retry);
   const schedule=()=>{
    if(!waiting())return;
    if(tries<delays.length&&clock()+delays[tries]/1000<i.expires){
     setTimeout(()=>poll(false),delays[tries]);return
    }
    progress.textContent=label+' · Chưa nhận được ảnh QR. Nếu đã chuyển tiền, hãy kiểm tra thanh toán và không chuyển lại.';
    retry.hidden=false
   };
   async function poll(manual){
    if(!waiting()||running)return;
    if(document.hidden){setTimeout(()=>poll(manual),3000);return}
    running=true;retry.disabled=true;
    if(!manual)tries++;
    try{
     const next=await ask('directQR',{code:i.code,preview:false,refreshOnly:true});
     if(!waiting())return;
     if(!next.verified||next.preview||next.code!==i.code||next.amount!==i.amount||next.expires!==i.expires||
        (r.orderNumber&&next.orderNumber&&r.orderNumber!==next.orderNumber))throw Error('review');
     if(next.image?.startsWith('data:image/png;base64,')){
      const img=make('img');img.alt='Mã QR Sapo cọc 20.000₫';img.src=next.image;
      if(img.decode)await img.decode();
      if(waiting()&&img.naturalWidth>=100&&img.naturalHeight===img.naturalWidth){paint(img);return}
     }
    }catch(e){
     if(!waiting())return;
     if(['closed','expired','review','forbidden','session'].includes(e.message)){
      display.replaceChildren(p(msg[e.message]||msg.review));
      if(!owner)refreshReceipt();
      return
     }
    }finally{running=false;retry.disabled=false}
    schedule()
   }
   schedule()
  }else throw Error('qr_image')
 }catch(e){
  if(!active())return;
  const why={profile:'Hãy kiểm tra họ tên và email trong tài khoản SCM.',provider_form:'Sapo không nhận được đủ thông tin đơn cọc. Bạn có thể dùng số dư ví nếu có.',qr_image:'Đang kiểm tra mã trên đơn vừa tạo.',pending:'SCM đang đối chiếu đơn cọc với Sapo.'};
  if(preview){display.replaceChildren(p('Không có biên nhận cọc chờ thanh toán phù hợp.'));return}
  const retry=['pending','service','qr_image'].includes(e.message)||e.name==='AbortError';
  display.replaceChildren(p(why[e.message]||msg[e.message]||'Chưa tải được mã từ Sapo.'),p('Nếu đã chuyển khoản, đừng chuyển lại.'));
  if(retry){
   const resume=()=>{if(active())depositQR(i,owner,undefined,attempt+1)};
   if(attempt<2&&['pending','qr_image'].includes(e.message))setTimeout(resume,3000);
   else display.append(button('Tải lại mã của đơn này',resume,'sl-link'))
  }
 }
}
function instructions(i){
 if(i.status==='review'||i.status==='expired'){show('Kiểm tra giao dịch',p(i.status==='review'?msg.review:msg.expired),p('Không chuyển tiền lần nữa.'));return}
 if(i.expires<=clock()){show('Yêu cầu đã hết hạn',p(msg.expired));return}
 if(i.kind==='deposit')return depositQR(i);
 const rows=[pair('Thanh toán',vnd(i.amount)),pair('Hạn xác nhận',when(i.expires)),p(i.status==='waiting'?'Sapo đã nhận đơn. SCM đang chờ ngân hàng xác nhận.':'Chọn Chuyển khoản QR tự động. Không dùng mã giảm giá. Chỉ tiếp tục khi tổng đơn đúng số tiền và ghi chú đơn có mã dưới đây.'),make('strong',i.code),p('SCM tự kiểm tra giao dịch khi bạn quay lại trang đấu giá. Nếu đã chuyển tiền, đừng quét lại.')];
 const timer=pair('Thời gian còn lại','');
 timer.dataset.until=String(i.expires);timer.dataset.payment=i.code;rows.splice(2,0,timer);
 if(i.expires>clock()&&i.status==='created')rows.push(button('Đến trang thanh toán Sapo',()=>checkout(i)));
 rows.push(button('Kiểm tra ngay',()=>refreshReceipt(),'sl-link'));
 show('Giao dịch qua Sapo',...rows);tickPayment()
}
function tickPayment(){
 const pair=body.querySelector('[data-until]');
 if(!modal.open||!pair)return;
 const remaining=Math.max(0,Number(pair.dataset.until)-clock());
 pair.lastElementChild.textContent=Math.floor(remaining/60)+':'+String(remaining%60).padStart(2,'0');
 if(!remaining)show('Yêu cầu đã hết hạn',p(msg.expired),button('Đóng',()=>{modal.close();if(state)reload()}))
}
setInterval(tickPayment,1000);
async function refreshReceipt(){
 const timer=body.querySelector('[data-payment]');
 if(!modal.open||!timer||!state||busy||reading||document.hidden)return;
 const old=state.lots.find(l=>l.intent?.code===timer.dataset.payment);
 if(!old)return;
 reading=true;
 try{
  const next=await ask('view');
  if(!modal.open||!timer.isConnected)return;
  paint(next);
  const row=next.lots.find(l=>l.id===old.id);
  if(row?.intent?.code===timer.dataset.payment){
   if(row.intent.status!==old.intent.status&&(!body.querySelector('.sl-qr')||row.intent.status!=='waiting'))instructions(row.intent);
   else pick('error').textContent='';
   return
  }
  if(old.intent.kind==='deposit'&&row?.held){
   show('Đã nhận cọc 20.000₫',p(row===next.pilot?'SCM sẽ hoàn đủ cọc vào ví khi kết thúc phiên thử.':'Bạn có thể trả giá cho phiên này. Không cần cọc thêm.'),row.proxy&&row.status==='open'?button('Đặt giá tối đa',()=>bid(row)):button('Xem phiên',()=>{modal.close();reload()}))
  }else if(old.intent.kind==='balance'&&row?.winner&&row.paid){
   show('Đã thanh toán',p('SCM đã nhận đủ số tiền còn lại của phiên.'),button('Đóng',()=>modal.close()))
  }else show('Kiểm tra giao dịch',p('Phiên hoặc yêu cầu thanh toán đã thay đổi. Nếu đã chuyển tiền, hãy liên hệ SCM để kiểm tra. Đừng thanh toán lại.'))
 }catch(e){error(e)}finally{reading=false}
}
setInterval(refreshReceipt,8000);
let moving=false;
const attempted=new Set();
async function checkout(i,item,go,consent){
 if(busy||moving||(!item&&i.kind!=='balance'))return;
 busy=true;
 if(go){go.disabled=true;pick('error').textContent='Đang kiểm tra ví và giỏ hàng…'}
 try{
  await ticket(true);
  const current=await ask('view');
  paint(current);
  const active=()=>{
   if(!modal.open||go&&!go.isConnected)throw Error('closed');
   if(i&&!(clock()<i.expires-1))throw Error('expired')
  };
  const prior=current.wallet?.topup;
  const matches=c=>item?walletLine(c):i&&singleLine(c,i.variant,i.amount);
  let before;
  const check=async(stage='before')=>{
   const c=await readCart();active();
   if(item&&stage!=='final'){
    const s=walletCart(c,prior,consent);
    if(!before)before=s;
    // Republishing the dedicated item can make an expired hidden line visible.
    // Only reuse it with the same verified reference. Never add a second line.
    const restored=stage==='leased'&&before.empty&&!s.empty&&s.known;
    if(before.note!==s.note||(!restored&&before.empty!==s.empty))throw Error('cart');
    return s.empty
   }
   if(stage!=='final'&&c.item_count===0&&!c.note&&cleanCart(c))return true;
   if(!matches(c)||c.note!==i.code)throw Error('cart');
   return false
  };
  if(item){
   const lot=current.lots.find(l=>l.id===item.id),q=current.wallet?.topup;
   if(!lot||!eligible(lot)||previous(lot)!==previous(item))throw Error('closed');
   if(i?i.code!==q?.code:q&&!['paid','expired','voided'].includes(q.status))throw Error('pending');
   if(!i){
    await check();
    const next=await ask('topup',{amount:20000,key:crypto.randomUUID(),confirm:'topup',lot:item.id,previous:previous(item)});
    paint(next);
    i=next.wallet?.topup;
    if(!i||!next.ticket||!['code','kind','amount','variant','status','expires'].every(k=>next.ticket[k]===i[k]))throw Error('review');
    const row=next.lots.find(l=>l.id===item.id);
    if(!row||!eligible(row))throw Error('closed')
   }else i=q;
   if(i.kind!=='topup'||i.amount!==20000||i.variant!=='244307329'||!/^SCMA[0-9A-F]{24}$/.test(i.code)||i.status!=='created')throw Error('review');
   if(await check()&&attempted.has(i.code))throw Error('cartRetry');
   const lease=await ask('checkout',{code:i.code});
   if(lease.ready!==true||!Number.isFinite(lease.now))throw Error('cashier');
   offset=lease.now*1000-Date.now()
  }else if(!current.live||!current.lots.some(l=>l.intent?.code===i.code&&l.intent.status==='created'&&l.intent.variant===i.variant&&l.intent.amount===i.amount))throw Error('expired');
  const write=async(path,props)=>{
   active();
   const r=await fetch(path,{method:'POST',credentials:'same-origin',redirect:'error',body:new URLSearchParams(props)});
   if(!r.ok)throw Error('cashier')
  };
  const add=await check('leased');
  if(add){
   if(attempted.has(i.code))throw Error('cashier');
   attempted.add(i.code);
   await write('/cart/add.js',{variantId:i.variant,quantity:'1'});
   const added=await readCart();active();
   const retained=(added.note||'')===(before?.note||'');
   if(!matches(added)||(!retained&&(!item||added.note)))throw Error('cashier')
  }
  if(add||(item&&before.note!==i.code))await write('/cart/update.js',{note:i.code});
  await check('final');
  if(item&&window.scmWalletPanel?.({modal,show,clock,reload,readCart,ticket:i,buyer,view:()=>ask()}))return;
  location.assign('/checkout');moving=true
 }catch(e){
  if(go&&modal.open)body.replaceChildren(button('Đóng và cập nhật ví',()=>{modal.close();reload()}));
  error(e)
 }finally{busy=false}
}
let displayed='';
function paint(next){
 offset=next.now*1000-Date.now();
 if(next.pilot)next.lots.push(next.pilot);
 const key=JSON.stringify({...next,now:0,ticket:null});
 notice.textContent='';
 if(state&&displayed===key){state=next;return}
 state=next;renderWallet();renderLots();displayed=key;
 if(openFunds){openFunds=false;topupPanel()}
}
async function submit(op,data={}){
 if(busy)return;
 busy=true;
 const intent=JSON.stringify({op,...data});
 if(!operation||operation.intent!==intent)operation={intent,key:crypto.randomUUID()};
 try{
  if(data.method==='qr')show('Cọc qua QR Sapo',p('Đang tạo yêu cầu cọc 20.000₫…'));
  const next=await ask(op,{...data,key:operation.key});operation=null;
  const dismissed=!modal.open;
  if(op==='open'&&!dismissed&&next.opened)openFunds=true;
  modal.close();paint(next);
  const item=next.lots.find(i=>i.id===data.lot);
  if(next.ticket&&!dismissed)await instructions(next.ticket);
  else if(op==='join'&&data.method==='wallet'&&item?.held&&!dismissed){
   show('Đã cọc '+vnd(item.deposit),p(labelOf(item)),p('Bạn có thể trả giá nhiều lần trong phiên này.'),button('Đặt giá tối đa',()=>bid(item)))
  }else if(op==='maxBid'&&item&&!dismissed){
   const section=Array.from(lots.querySelectorAll('[data-lot]')).find(row=>row.dataset.lot===item.id);
   const status=section?.querySelector('.sl-state');
   if(status){
    status.tabIndex=-1;status.focus({preventScroll:true});
    section.querySelector('.sl-details').scrollIntoView({block:'nearest'})
   }
  }
 }
 catch(e){
  if(data.method==='qr'&&modal.open)body.replaceChildren(p('Mã QR chưa được cấp.'));
  if(op==='maxBid'&&['price','closed','entry'].includes(e.message)){
   try{
    const updated=await ask();paint(updated);
    const item=updated.lots.find(i=>i.id===data.lot);
    if(modal.open&&item?.status==='open'&&item.held&&item.next<=cap)bid(item,data.price);
    else modal.close()
   }catch{modal.close()}
  }
  error(e)
 }finally{busy=false}
}
async function reload(){
 if(reading||busy)return;
 reading=true;
 const previous=state;
 try{const result=await ask();if(!busy&&state===previous)paint(result)}catch(e){if(!busy)error(e)}finally{reading=false}
}
async function management(){
 document.title='Quản lý đấu giá | SCM Hobby Store';
 const shell=make('div');shell.style.cssText='max-width:1280px;margin:auto;padding:16px 0';
 const back=make('a','← Đấu giá thẻ','sl-link');back.href='/dau-gia';
 const area=make('div');area.append(p('Đang xác minh quyền quản lý…'));shell.append(back,make('h1','Quản lý đấu giá'),area);
 root.querySelector('.sl-wrap').replaceChildren(shell);
 if(!logged){
  const login=make('a','Đăng nhập SCM','sl-btn');login.href='/account/login?returnUrl='+encodeURIComponent(deskPath);
  area.replaceChildren(p('Đăng nhập bằng tài khoản quản lý của cửa hàng.'),login);return
 }
 try{
  const data=await ask('view',{desk:true});
  if(!data.manager){
   area.replaceChildren(p('Tài khoản này chưa được cấp quyền quản lý đấu giá.'));
   if(data.accountRef)area.append(p('Mã tài khoản SCM · '+data.accountRef));
   return
  }
  const mod=await import('https://scm-ai-manager.onrender.com/scm/auction/desk.js?v=6');
  const host=make('div');
  root.querySelector('.sl-wrap').replaceChildren(host);
  offset=data.now*1000-Date.now();
  await mod.mount(host,force=>ticket(force),i=>depositQR(i,true))
 }catch(e){
  const more=make('div');more.append(p(msg[e.message]||'Chưa tải được trang quản lý. Hãy kiểm tra kết nối rồi thử lại.'),button('Tải lại',()=>location.reload()));
  root.querySelector('.sl-wrap').replaceChildren(back,more)
 }
}
root.querySelector('[data-sl="close"]').onclick=()=>{openFunds=false;modal.close()};
modal.addEventListener('cancel',()=>{openFunds=false});
if(new URLSearchParams(location.search).get('quan-tri')==='1'){management();return}
pick('fund')?.addEventListener('click',topupPanel);
root.querySelector('[data-sl="refresh"]').onclick=reload;
pick('demo').addEventListener('toggle',()=>{
 const demo=document.getElementById('scm-auction');
 if(pick('demo').open&&!pick('demo').dataset.loaded){
  const s=document.createElement('script');s.crossOrigin='anonymous';s.integrity='__PRACTICE_HASH__';s.src='https://scm-ai-manager.onrender.com/scm/auction/practice.js';
  pick('demo').dataset.loaded='yes';s.onerror=()=>{delete pick('demo').dataset.loaded;notice.textContent='Chưa tải được hướng dẫn. Hãy đóng và mở lại.'};document.head.append(s)
 }
 if(demo){demo.hidden=!pick('demo').open;if(!demo.hidden)demo.scrollIntoView({block:'start',behavior:'smooth'})}
});
window.addEventListener('pageshow',e=>{if(e.persisted){moving=false;modal.close();reload()}});
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&logged){if(moving){moving=false;modal.close()}if(modal.open)refreshReceipt();else reload()}});
setInterval(()=>{if(!document.hidden&&!modal.open&&state?.lots?.some(l=>l.status==='open'))reload()},3000);
setInterval(()=>{if(!document.hidden&&!modal.open&&state&&!state.lots.some(l=>l.status==='open'))reload()},12000);
reload()
})();
