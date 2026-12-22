(()=>{
'use strict';
const root=document.getElementById('scm-live');
const pick=id=>document.getElementById('sl-'+id);
const wallet=pick('wallet'),lots=pick('lots'),modal=pick('modal'),body=pick('body'),notice=pick('notice');
const api='https://scm-ai-manager.onrender.com/scm/auction/v1';
const vnd=n=>Number(n).toLocaleString('vi-VN')+'₫';
const when=t=>new Date(t*1000).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',dateStyle:'short',timeStyle:'medium'});
const msg={session:'Phiên đăng nhập đã hết. Vui lòng tải lại trang.',account:'Chưa xác minh được tài khoản Sapo.',member_store:'Tài khoản đã được xác thực. Dịch vụ lưu ví đang được kết nối.',registration:'Chưa thể lưu đăng ký ví. Bạn có thể thử lại sau.',offline:'SCM chưa mở giao dịch. Không có khoản tiền nào được thu.',slow:'Bạn thao tác quá nhanh. Hãy đợi một phút.',funds:'Số dư khả dụng không đủ.',price:'Giá vừa thay đổi. Cập nhật phiên để xem giá mới.',closed:'Phiên đã kết thúc hoặc chưa mở.',duplicate:'Thao tác đã được xử lý. Hãy cập nhật ví.',retry:'Vui lòng kiểm tra lịch sử ví trước khi thao tác lại.',cart:'Giỏ đang có sản phẩm khác. Hãy hoàn tất đơn đó trước. Giỏ của bạn vẫn được giữ nguyên.',cashier:'Không tạo được giỏ riêng đúng số tiền. Vui lòng kiểm tra giỏ hàng trước khi tiếp tục.',invalid:'Kiểm tra lại thông tin vừa nhập.',pending:'Bạn đã có một yêu cầu chờ xử lý.',expired:'Yêu cầu đã hết hạn. Nếu đã chuyển tiền, hãy liên hệ SCM để đối soát.',review:'Giao dịch cần SCM đối soát. Vui lòng không chuyển khoản lại.',service:'Chưa kết nối được ví. Hãy bấm Cập nhật để thử lại.'};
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
function show(title,...children){pick('dialog-title').textContent=title;pick('error').textContent='';body.replaceChildren(...children);if(!modal.open)modal.showModal()}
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
 if(!state&&logged){notice.textContent='';wallet.replaceChildren(p(text),button('Thử kết nối lại',()=>reload()))}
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
  wallet.append(p('Kích hoạt ví để theo dõi cọc và tiền hoàn theo tài khoản. Không mất phí.'),button('Kích hoạt ví đấu giá',()=>show('Kích hoạt ví đấu giá',p('SCM lưu trạng thái đăng ký theo tài khoản cửa hàng. Kích hoạt miễn phí, chưa thu cọc hay mở lệnh rút.'),button('Xác nhận kích hoạt',()=>submit('open')))));return
 }
 if(!state.wallet){wallet.append(p('Đã đăng ký ví'+(state.since?' · '+when(state.since):'')),p('Sổ giao dịch chưa mở. Hiện chưa thu cọc, trả giá hoặc rút tiền.'));return}
 const w=state.wallet;
 wallet.append(p('Số dư khả dụng'),make('strong',vnd(w.free),'sl-sum'),pair('Đang giữ cọc',vnd(w.held)),pair('Chờ rút',vnd(w.wait)),button('Lịch sử ví',history,'sl-link'));
 if(w.free>0)wallet.append(button('Yêu cầu rút tiền',withdraw));
 if(!state.live)wallet.append(p('Chưa mở nhận cọc mới.'))
 else if(w.history.some(r=>r.lot==='SCM-THU-COC-01'&&r.name==='Hoàn cọc'))wallet.append(p('Đã hoàn cọc thử 20.000₫ vào ví SCM.'))
}
const readCart=async()=>{const r=await fetch('/cart.js',{cache:'no-store',credentials:'same-origin',redirect:'error'});if(!r.ok)throw Error('cart');return r.json()};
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
 else if(!state.opened)box.append(button('Kích hoạt ví để thử cọc',()=>wallet.querySelector('button').click()));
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
function renderLots(){
 const demo=state.lots.some(l=>l.practice);
 root.classList.toggle('sl-running',demo);
 root.querySelector('.sl-rules').hidden=!!state.lots.length&&state.lots.every(i=>i.practice||i===state.pilot);
 pick('demo').hidden=demo;
 if(demo)pick('demo').open=false;
 if(!state.lots.length){lots.replaceChildren(empty.cloneNode(true));return}
 lots.replaceChildren();
 for(const item of state.lots){
  if(item===state.pilot){testPanel(item);continue}
  const section=make('article',undefined,'sl-lot'),image=make('img');image.alt=item.title;image.src=item.image;
  const gallery=make('div'),details=make('div');gallery.append(image);section.append(gallery,details);
  const pics=item.photos?.length?item.photos:[item.image];
  const zoom=(index=0)=>{
   const large=make('img');large.src=pics[index];large.alt=item.title;large.style.cssText='width:100%;max-height:64vh;object-fit:contain';
   const nav=make('div');nav.style.cssText='display:flex;align-items:center;justify-content:space-between;gap:8px';
   if(pics.length>1)nav.append(button('‹ Trước',()=>zoom((index+pics.length-1)%pics.length),'sl-link'),p((index+1)+' / '+pics.length),button('Sau ›',()=>zoom((index+1)%pics.length),'sl-link'));
   show(item.title,large,nav)
  };
  image.style.cursor='zoom-in';image.onclick=()=>zoom(0);
  gallery.append(button('Xem ảnh ('+pics.length+')',()=>zoom(0),'sl-link'));
  if(item.practice){
   const bar=make('div',undefined,'sl-timing'),timer=make('strong',item.status==='finished'?'Đã kết thúc':'');
   if(item.status==='open'){timer.dataset.closes=item.end;timer.dataset.active='yes'}
   bar.append(make('span',item.throughDay?'THỬ ĐẾN HẾT NGÀY · KHÔNG BÁN':'THỬ 2 PHÚT · KHÔNG BÁN'),timer);
   details.append(bar)
  }
  details.append(make('h3',item.practice?item.title.replace(/^\[Thử (?:2 phút|đến hết ngày)\] /,''):item.title));
  if(item.description){const desc=p(item.description);desc.style.cssText='white-space:pre-line;overflow-wrap:anywhere';details.append(desc)}
  if(item.status==='preview'){
   details.append(p('Giới thiệu thẻ · Chưa nhận giá hoặc cọc'),pair('Giá khởi điểm dự kiến',vnd(item.price)),pair('Bước giá',vnd(item.step)));
   if(item.start)details.append(p('Dự kiến mở lúc '+when(item.start)));
   lots.append(section);continue
  }
  if(item.practice){
   details.append(pair(item.bids?'Giá cao nhất':'Khởi điểm',vnd(item.price)),p(item.bids+' lượt trả giá · '+(item.status==='finished'?'Đã chốt ':'Chốt lúc ')+when(item.end-(item.throughDay?1:0))));
   if(item.status==='finished'){
    details.append(p((item.highest?'Bạn dẫn đầu lượt thử. ':'')+'Không phát sinh nghĩa vụ mua hàng.'+(item.deposit?' Cọc đã xác nhận được hoàn vào ví SCM.':'')));lots.append(section);continue
   }
  }else details.append(p(item.status==='upcoming'?'Mở lúc '+when(item.start):'Chốt lúc '+when(item.end)),make('strong',vnd(item.price),'sl-price'),pair('Bước giá',vnd(item.step)),pair('Cọc mỗi phiên',vnd(item.deposit)),p(item.bids+' lượt trả giá'));
  if(item.status==='won'){
   details.append(p(item.winner?'Bạn thắng phiên. Cọc đã được khấu trừ.':'Phiên đã kết thúc.'));
   if(item.winner)details.append(p(item.paid?'Đã thanh toán':'Còn phải trả '+vnd(item.due)));
   if(item.winner&&!item.paid&&item.paymentReady)details.append(button('Thanh toán phần còn lại',()=>pay(item)))
  }else if(item.status==='open'){
   if(item.readOnly)details.append(p('Bạn đang xem phiên thử nội bộ.'));
   else if(!logged){const a=make('a','Đăng nhập để trả giá','sl-btn');a.href='/account/login?returnUrl=/dau-gia';details.append(a)}
   else if(state.manager&&!item.practice)details.append(p('Tài khoản quản trị không tham gia trả giá.'))
   else if(item.leading)details.append(p('Bạn đang dẫn đầu.'))
   else if(item.intent)details.append(button('Xem yêu cầu thanh toán',()=>instructions(item.intent)));
   else if(state.live&&item.practice&&!item.deposit)details.append(button('Trả giá thử '+vnd(item.next),()=>submit('practiceBid',{lot:item.id,price:item.next,version:item.bids,method:'free'})));
   else if(item.practice&&item.deposit&&!item.held&&clock()>=item.end-15)details.append(p('Đã dừng nhận cọc mới.'));
   else if(state.live&&item.deposit&&!item.held&&item.qrReady){
    const label=(state.opened?'Cọc ':'Kích hoạt ví và cọc ')+vnd(item.deposit)+' bằng QR Sapo';
    details.append(button(label,()=>submit(item.practice?'practiceBid':'bid',{lot:item.id,price:item.next,version:item.bids,method:'qr',activate:!state.opened})));
    if(state.wallet?.free>=item.deposit)details.append(button('Dùng số dư ví và trả giá '+vnd(item.next),()=>bid(item),'sl-link'));
    details.append(p('Tạo đơn cọc riêng theo tài khoản SCM. Quét xong, bạn chọn mức giá để trả.'))
   }
   else if(!state.opened)details.append(button('Kích hoạt ví để tham gia',()=>wallet.querySelector('button')?.click()));
   else if(state.live)details.append(button('Trả giá '+vnd(item.next),()=>bid(item)));
   else details.append(p('Tạm dừng nhận giá.'))
  }
  if(item.intent&&item.status==='won')details.append(button('Xem yêu cầu thanh toán',()=>instructions(item.intent),'sl-link'));
  if(item.held)details.append(p('Đã giữ cọc. Trả giá tiếp không mất thêm tiền.'));
  lots.append(section)
 }
 tickTest()
}
function pay(lot){
 show('Thanh toán giá thắng',pair('Giá chốt',vnd(lot.price)),pair('Cọc đã trừ','−'+vnd(lot.deposit)),pair('Còn lại',vnd(lot.due)),button('Mở thanh toán Sapo',()=>submit('pay',{lot:lot.id})))
}
function bid(lot){
 const data={lot:lot.id,price:lot.next,version:lot.bids};
 const op=lot.practice?'practiceBid':'bid';
 const rows=[p(lot.title),pair('Mức giá của bạn',vnd(lot.next))];
 if(lot.held)rows.push(p('Đã giữ cọc cho phiên này.'),button('Xác nhận trả giá',()=>submit(op,{...data,method:'held'})));
 else{
  rows.push(pair('Tiền cọc',vnd(lot.deposit)),p('Đặt cọc một lần cho phiên này. Sau khi QR được xác nhận, hãy kiểm tra giá mới và xác nhận trả giá.'));
  if(lot.practice)rows.push(p('Phiên thử không bán thẻ. Mọi khoản cọc tiền thật đã xác nhận được hoàn về ví SCM khi hết giờ.'));
  if(state.wallet.free>=lot.deposit)rows.push(button('Cọc bằng ví và trả giá',()=>submit(op,{...data,method:'wallet'})));
  if(!lot.qrReady&&state.wallet.free<lot.deposit)rows.push(p('Số dư chưa đủ và QR chưa sẵn sàng.'));
  if(lot.qrReady)rows.push(button('Cọc bằng QR Sapo',()=>submit(op,{...data,method:'qr'})));
 }
 show('Xác nhận tham gia',...rows)
}
async function depositQR(i,owner=false){
 const timer=pair('Thời gian còn lại',''),display=make('div',undefined,'sl-qr');
 timer.dataset.until=String(i.expires);timer.dataset.payment=i.code;
 display.setAttribute('role','status');display.append(p('Đang lấy mã QR từ Sapo…'));
 const check=owner?button('Cập nhật kết quả',()=>location.reload(),'sl-link'):button('Kiểm tra thanh toán',refreshReceipt,'sl-link');
 show('Cọc qua QR Sapo',pair('Tiền cọc',vnd(i.amount)),timer,display,p(owner?'Kiểm tra riêng của quản trị viên. Không cần chuyển tiền để kiểm tra hiển thị QR.':'Mỗi phiên chỉ chuyển một lần. SCM tự cập nhật khi ngân hàng xác nhận.'),check);
 tickPayment();
 try{
  const r=await ask('directQR',{code:i.code});
  if(!modal.open||!timer.isConnected||clock()>=i.expires)return;
  if(r.code!==i.code||r.amount!==20000||r.expires!==i.expires)throw Error('review');
  if(r.image?.startsWith('data:image/png;base64,')){
   const img=make('img');img.src=r.image;img.alt='Mã QR Sapo cọc 20.000₫';display.replaceChildren(img)
  }else if(r.receiptPage&&r.receiptPage.startsWith(location.origin+'/checkout/thankyou/')){
   const frame=make('iframe');frame.title='Mã thanh toán Sapo';frame.referrerPolicy='no-referrer';
   frame.setAttribute('sandbox','allow-scripts allow-same-origin');
   frame.src=r.receiptPage;
   frame.onload=()=>{
    if(!frame.isConnected)return;
    try{
     const doc=frame.contentDocument;
     const scan=()=>{
      if(!frame.isConnected||!doc)return;
      const code=doc.querySelector('img[alt*="qr" i],img[id*="qr" i],img[class*="qr" i],[class*="qr" i] img,[id*="qr" i] img,[id*="qr" i] canvas,[class*="qr" i] canvas');
      if(!code||code.getBoundingClientRect().width<100)return;
      const img=make('img');img.alt='Mã QR Sapo cọc 20.000₫';
      img.src=code.tagName==='CANVAS'?code.toDataURL():code.src;
      img.onload=()=>{if(img.naturalWidth>=100&&img.naturalHeight===img.naturalWidth&&frame.isConnected)display.replaceChildren(img)}
     };
     scan();setTimeout(scan,900);setTimeout(scan,2600)
    }catch(e){/* The official receipt remains available inside the dialog. */}
   };
   display.replaceChildren(frame)
  }else throw Error('qr_image')
 }catch(e){
  if(!timer.isConnected||!modal.open)return;
  const why={profile:'Tài khoản SCM thiếu họ tên hoặc email. Hãy cập nhật trong Tài khoản.',provider_form:'Sapo chưa cấp mã cho đơn cọc này.',qr_image:'Chưa lấy được ảnh QR của đơn cọc.',pending:'SCM đang đối chiếu với Sapo. Không tạo yêu cầu thứ hai.'};
  display.replaceChildren(p(why[e.message]||msg[e.message]||'Chưa nhận được mã từ Sapo.'),p('Nếu đã chuyển khoản, đừng chuyển lại.'))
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
   show('Đã nhận cọc 20.000₫',p(row===next.pilot?'SCM sẽ hoàn đủ cọc vào ví khi kết thúc phiên thử.':'Bạn có thể trả giá cho phiên này. Không cần cọc thêm.'),button('Xem phiên',()=>{modal.close();reload()}))
  }else if(old.intent.kind==='balance'&&row?.winner&&row.paid){
   show('Đã thanh toán',p('SCM đã nhận đủ số tiền còn lại của phiên.'),button('Đóng',()=>modal.close()))
  }else show('Kiểm tra giao dịch',p('Phiên hoặc yêu cầu thanh toán đã thay đổi. Nếu đã chuyển tiền, hãy liên hệ SCM để kiểm tra. Đừng thanh toán lại.'))
 }catch(e){error(e)}finally{reading=false}
}
setInterval(refreshReceipt,8000);
async function checkout(i){
 if(i.kind!=='balance')return;
 if(busy)return;busy=true;
 try{
  await ticket(true);
  const current=await ask('view');
  const active=[current.pilot,...current.lots].some(row=>row?.intent?.code===i.code&&row.intent.status==='created'&&row.intent.variant===i.variant&&row.intent.amount===i.amount);
  if(!current.live||!active)throw Error('expired');
  if(clock()>=i.expires)throw Error('expired');
  const cart=readCart;
  const matches=c=>c.item_count===1&&c.items?.length===1&&String(c.items[0].variant_id)===String(i.variant)&&c.items[0].quantity===1&&Number(c.total_price)===i.amount&&Number(c.total_discount??0)===0;
  const prev=await cart();
  if(prev.item_count!==0&&(!matches(prev)||prev.note!==i.code))throw Error('cart');
  if(!prev.item_count&&prev.note)throw Error('cart');
  const write=async(path,props)=>{const r=await fetch(path,{method:'POST',credentials:'same-origin',body:new URLSearchParams(props)});if(!r.ok)throw Error('cashier')};
  if(prev.item_count===0){
    if(prev.note)throw Error('cart');
    await write('/cart/add.js',{variantId:i.variant,quantity:'1'});
    const added=await cart();if(!matches(added)||added.note)throw Error('cashier');
    await write('/cart/update.js',{note:i.code})
  }
  const next=await cart();
  if(!matches(next)||next.note!==i.code)throw Error('cashier');
  if(clock()>=i.expires)throw Error('expired');
  location.assign('/checkout')
 }catch(e){error(e)}finally{busy=false}
}
let displayed='';
function paint(next){
 offset=next.now*1000-Date.now();
 if(next.pilot)next.lots.push(next.pilot);
 const key=JSON.stringify({...next,now:0,ticket:null});
 notice.textContent='';
 if(state&&displayed===key){state=next;return}
 state=next;renderWallet();renderLots();displayed=key
}
async function submit(op,data={}){
 if(busy)return;
 busy=true;
 const intent=JSON.stringify({op,...data});
 if(!operation||operation.intent!==intent)operation={intent,key:crypto.randomUUID()};
 try{
  if(data.method==='qr')show('Cọc qua QR Sapo',p('Đang tạo yêu cầu cọc 20.000₫…'));
  const next=await ask(op,{...data,key:operation.key});operation=null;
  const dismissed=data.method==='qr'&&!modal.open;
  modal.close();paint(next);if(next.ticket&&!dismissed)await instructions(next.ticket)
 }
 catch(e){if(data.method==='qr'&&modal.open)body.replaceChildren(p('Mã QR chưa được cấp.'));error(e)}finally{busy=false}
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
  const mod=await import('https://scm-ai-manager.onrender.com/scm/auction/desk.js?v=5');
  const host=make('div');
  root.querySelector('.sl-wrap').replaceChildren(host);
  offset=data.now*1000-Date.now();
  await mod.mount(host,force=>ticket(force),i=>depositQR(i,true))
 }catch(e){
  const more=make('div');more.append(p(msg[e.message]||'Chưa tải được trang quản lý. Hãy kiểm tra kết nối rồi thử lại.'),button('Tải lại',()=>location.reload()));
  root.querySelector('.sl-wrap').replaceChildren(back,more)
 }
}
root.querySelector('[data-sl="close"]').onclick=()=>modal.close();
if(new URLSearchParams(location.search).get('quan-tri')==='1'){management();return}
root.querySelector('[data-sl="refresh"]').onclick=reload;
pick('demo').addEventListener('toggle',()=>{
 const demo=document.getElementById('scm-auction');
 if(pick('demo').open&&!pick('demo').dataset.loaded){
  const s=document.createElement('script');s.crossOrigin='anonymous';s.integrity='__PRACTICE_HASH__';s.src='https://scm-ai-manager.onrender.com/scm/auction/practice.js';
  pick('demo').dataset.loaded='yes';s.onerror=()=>{delete pick('demo').dataset.loaded;notice.textContent='Chưa tải được hướng dẫn. Hãy đóng và mở lại.'};document.head.append(s)
 }
 if(demo){demo.hidden=!pick('demo').open;if(!demo.hidden)demo.scrollIntoView({block:'start',behavior:'smooth'})}
});
window.addEventListener('pageshow',e=>{if(e.persisted){modal.close();reload()}});
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&logged){if(modal.open)refreshReceipt();else reload()}});
setInterval(()=>{if(!document.hidden&&!modal.open&&state?.lots?.some(l=>l.practice&&l.status==='open'))reload()},3000);
setInterval(()=>{if(!document.hidden&&!modal.open&&state&&!state.lots.some(l=>l.practice&&l.status==='open'))reload()},12000);
reload()
})();
