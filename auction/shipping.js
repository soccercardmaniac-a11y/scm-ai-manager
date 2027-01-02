// SCM shipping workspace. No credentials, customer details or drafts in browser storage.
const css=__SHIPPING_CSS__;
const endpoint='https://scm-ai-manager.onrender.com/scm/auction/shipping';
const icons={
 list:'M8 5h13M8 12h13M8 19h13M3 5h.5M3 12h.5M3 19h.5',
 sheet:'M6 3h8l5 5v13H5V3h1ZM14 3v6h5M9 13h6M9 17h4',
 done:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM8 12l3 3 5-6',
 back:'M20 12H4m7-7-7 7 7 7',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Zm-2 5 6 6',
 refresh:'M20 11A8 8 0 1 0 18 17M20 5v6h-6',
 truck:'M2 17V5h12v12m0-9h4l4 5v4h-2m-12 0h8m-14 0h2M8 17a2 2 0 1 0-4 0 2 2 0 0 0 4 0Zm12 0a2 2 0 1 0-4 0 2 2 0 0 0 4 0ZM14 13h7',
 box:'m3 7 9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5',
 camera:'M3 7h4l2-3h6l2 3h4v13H3ZM16 13a4 4 0 1 0-8 0 4 4 0 0 0 8 0Z',
 picture:'M3 4h18v16H3ZM3 16l5-5 5 5 3-3 5 5M16 8h.01',
 down:'m6 9 6 6 6-6',
 close:'M6 6l12 12M18 6 6 18',
 ok:'m4 12 5 5L20 6',
 print:'M6 9V3h12v6M6 18H3V9h18v9h-3M6 14h12v7H6zM17 11h1',
 external:'M5 19 19 5M7 5h12v12',
 copy:'M8 8h12v13H8zM4 16H3V3h12v1'
};
const icon=id=>'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+icons[id]+'"/></svg>';
const esc=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const vn=t=>t?new Date(t*1000).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',day:'2-digit',month:'2-digit',year:'2-digit',hour:'2-digit',minute:'2-digit'}):'';
const searchKey=s=>String(s).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/đ/g,'d').trim();
const deliveryNames={transit:'Đang vận chuyển',delivered:'Đã giao cho khách',returning:'Đang chuyển hoàn',returned:'Đã hoàn hàng',cancelled:'Đã hủy vận đơn'};
const stateNames={ready:'Sẵn sàng',draft:'Phiếu nháp',bookingPending:'Chờ cấp mã',booked:'Đang soạn',...deliveryNames,orderCancelled:'Đã hủy · Đã hoàn tiền',orderRefunded:'Đã hoàn tiền',
 held:'Đang giữ',unpaid:'Chờ thanh toán',waiting:'Chờ hàng',pickup:'Nhận tại kho',collected:'Đã nhận tại kho',missing:'Thiếu mã vận đơn',review:'Cần kiểm tra'};
// Payment and warehouse eligibility are independent. Only the server may clear a hold.
const reviewReasons={
 discount:'Đối chiếu khoản giảm giá và tổng tiền trên Sapo.',
 receipt:'Đối chiếu giao dịch thanh toán với biên nhận trên Sapo.',
 winner:'Đối chiếu đơn Sapo với người thắng, sản phẩm và giá chốt phiên.',
 warehouse:'Kiểm tra số lượng và tình trạng nhập kho của từng món.',
 order:'Đối chiếu sản phẩm, tổng tiền và cách nhận hàng trên Sapo.',
 fulfillment:'Kiểm tra trạng thái giao hàng và vận đơn trên Sapo để tránh gửi trùng.',
 address:'Kiểm tra địa chỉ và số điện thoại nhận hàng trên Sapo.',
 stack_fee:'Đối chiếu phí gửi hàng với phiếu giao Keep Stack.'
};
const paidBadge='<span class="pill paid">Đã thanh toán</span>';
function orderNote(r){
 let note='';
 if(r.paid===true&&r.state!=='unpaid'){
  if(r.paymentApproval==='owner_confirmed')note='<p><small>Chủ shop xác nhận đã nhận đủ tiền. Không có mã tham chiếu ngân hàng.</small></p>';
  if(r.paymentApproval==='owner_discount'){
   const discount=Number.isSafeInteger(r.paymentDiscount)&&r.paymentDiscount>0?' '+money(r.paymentDiscount):'';
   note='<p><small>Chủ shop đã duyệt giảm riêng'+discount+' cho cả đơn.</small></p>'
  }
 }
 if(phase(r)==='review'){
  const why=r.shipmentPhase==='review'?'fulfillment':typeof r.reviewReason==='string'&&Object.hasOwn(reviewReasons,r.reviewReason)?r.reviewReason:'order';
  return note+'<p class="review-reason">'+reviewReasons[why]+'</p>'
 }
 if(r.state==='unpaid'&&r.paid!==true&&Number.isSafeInteger(r.paymentDue)&&r.paymentDue>0&&r.paymentDue<1e10)
  return '<p class="payment-due">Hạn thanh toán (15 phút) · '+esc(vn(r.paymentDue))+' (giờ VN)</p>';
 return note
}
const steps={all:['Tất cả','list'],ready:['Sẵn sàng','ok'],draft:['Phiếu chưa có mã','sheet'],packing:['Đang soạn','box'],sent:['Đang vận chuyển','truck'],delivered:['Đã giao','done']};
const filters={stackRequest:'Keep Stack · Khách yêu cầu giao',stack:'Keep Stack',held:'Đang giữ tại kho',waiting:'Chờ hàng',unpaid:'Chờ thanh toán',pickup:'Nhận tại kho',returns:'Hoàn / hủy',review:'Cần kiểm tra',missing:'Thiếu mã',sync:'Chưa đồng bộ'};
const hints={
 all:'Đang soạn · Có mã, chờ bàn giao. Đang vận chuyển · Đã bàn giao cho hãng.',
 ready:'Chọn các đơn cùng khách để gộp vào một kiện và tạo phiếu giao hàng.',
 draft:'Phiếu nháp hoặc đang chờ cấp mã. Mở lại phiếu cũ để tiếp tục xử lý.',
 packing:'Đã có mã vận đơn, chưa ghi nhận bàn giao. Chỉ xác nhận đã gửi sau khi giao kiện cho hãng.',
 sent:'SCM đã xác nhận gửi hoặc hãng đã nhận kiện. Bấm mã SPX để xem hành trình.',
 delivered:'Hãng vận chuyển đã xác nhận giao thành công cho khách.',
 held:'Các đơn Keep Stack còn giữ tại kho, chưa lập phiếu giao hàng.',
 stackRequest:'Chỉ hiện các đơn khách đã yêu cầu giao và chưa bàn giao cho hãng. Kiểm tra trạng thái thanh toán và hàng trước khi soạn.',
 stack:'Đơn Keep Stack được nhóm theo khách và tách riêng các kiện đã gửi.',
 waiting:'Kiểm tra hàng chưa về kho trước khi soạn.',
 review:'Mở đơn để xem thông tin cần đối chiếu.',
 missing:'Đơn đã xử lý nhưng chưa có mã vận đơn. Đối chiếu phiếu gốc, không tạo lại vận đơn.',
 sync:'Kiểm tra tiến độ đồng bộ vận đơn về Sapo. Không tạo thêm vận đơn.',
 returns:'Đơn đã hoàn tiền, kiện chuyển hoàn hoặc vận đơn đã hủy.',
 unpaid:'Các đơn đang chờ xác nhận thanh toán.',
 pickup:'Đơn chờ nhận hoặc đã nhận tại kho.'
};
const reserved=r=>r.state!=='sent'&&r.state!=='collected'&&(r.booked===true||r.bookingPending===true||r.draft===true);
const hasCode=r=>!!String(r.tracking||'').trim();
// Display a single milestone. Workflow flags still own locks and dispatch permissions.
function phase(r){
 if(r.state==='collected')return 'collected';
 if(hasCode(r)){
  const stage=r.shipmentPhase||r.deliveryStage;
  if(stage==='packing')return 'booked';
  if(stage==='review'||Object.hasOwn(deliveryNames,stage))return stage;
  if(r.state==='sent')return 'transit';
  return r.state==='review'?'review':'booked'
 }
 if(r.state==='sent')return 'missing';
 return reserved(r)?r.bookingPending?'bookingPending':'draft':r.state
}
const reportOf=r=>r.direct?.sync||r.sync;
// A completed legacy record without carrier evidence is not a failed
// sync task. Never pair it by buyer, address or timestamp.
const missingCode=r=>phase(r)==='missing';
const incomplete=r=>{const sync=reportOf(r);return !!sync&&(sync.pending>0||sync.review>0)};
// Only a customer shipping ticket has an s-prefixed ID. Held lots, manual
// parcels, Sapo fee receipts and warehouse pickups are not requests to ship.
const stackTicket=r=>r.kind==='stack'&&/^s[a-f0-9]{32}$/.test(r.id);
const stackRequest=r=>stackTicket(r)&&['ready','unpaid','waiting','review'].includes(r.state)&&
 ['ready','draft','bookingPending','booked','waiting','unpaid','review'].includes(phase(r));
function bucket(r){
 if(stackRequest(r))return 'stackRequest';
 if(r.state==='orderRefunded')return 'refundedReceipt';
 if(r.state==='orderCancelled')return 'cancelledReceipt';
 if(r.state==='collected')return 'pickup';
 return (r.kind==='stack'?'stack':'ship')+(['transit','delivered','returning','returned','missing'].includes(phase(r))?'Sent':'Open')
}
const buckets={stackRequest:filters.stackRequest,shipOpen:'Giao ngay',stackOpen:'Keep Stack · Chưa gửi',stackSent:'Keep Stack · Đã gửi',shipSent:'Giao ngay · Đã gửi',pickup:'Đã nhận tại kho',cancelledReceipt:'Đơn đã hủy',refundedReceipt:'Đơn đã hoàn tiền'};
const activePack=r=>reserved(r)&&!['cancelled','returned','returning','review'].includes(phase(r));
const canResume=r=>activePack(r)&&tokenOK(r.binding)&&Array.isArray(r.resumeIds)&&r.resumeIds.length>0&&r.resumeIds.length<=40&&r.resumeIds.every(id=>typeof id==='string'&&/^(?:[oh][1-9][0-9]{0,18}|hny27-(?:[1-9]|1[0-3]|d2-[1-3])|s[a-f0-9]{32})$/.test(id));
const affected=r=>r.kind==='stack'?'Keep Stack':'Giao ngay';
const errors={
 forbidden:'Tài khoản này chưa được cấp quyền giao hàng.',session:'Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.',
 ship_waiting:'Kiện này còn hàng chưa về kho. Hãy kiểm tra lại trước khi gửi.',
 ship_phone:'Số điện thoại người nhận chưa hợp lệ. Vui lòng báo quản lý kiểm tra.',
 ship_address:'Kiểm tra lại địa chỉ. Chỉ gộp đơn khi trùng người nhận, số điện thoại và nơi giao.',
 reselect_stack:'Phiếu cũ có đơn tự gộp. Hãy chọn lại sau khi hết thời gian giữ kiện (15 phút từ lúc tạo phiếu).',
 manual_stack_required:'SCM đang cập nhật cách chọn Keep Stack. Bấm Cập nhật trước khi soạn kiện mới.',
 incomplete_stack:'Chưa thể gộp đủ Keep Stack. Hãy kiểm tra các món đang chờ hoặc đã có yêu cầu gửi riêng.',
 confirm_stack:'Hãy xác nhận với khách việc gửi Keep Stack và địa chỉ nhận hàng.',
 wrong_tracking:'Mã vận đơn không khớp. Hãy kiểm tra đúng kiện đã tạo trên Sapo.',
 different_customer:'Chỉ gộp đơn của cùng một khách hàng.',ship_busy:'Đơn đang được xử lý. Hãy cập nhật lại.',
 expired:'Phiếu soạn đã hết hạn. Hãy cập nhật và kiểm tra lại đơn. Nếu đã có mã vận đơn, không tạo mã mới.',
 different_address:'Khác thông tin nhận hàng. Hãy chọn những đơn cùng tên, số điện thoại và địa chỉ.',
 ship_tracking:'Kiểm tra lại tên hãng và mã vận đơn.',
 duplicate:'Mã vận đơn hoặc đơn hàng đã được xử lý. Hãy cập nhật danh sách.',
 changed:'Đơn đã thay đổi. Hãy cập nhật danh sách và kiểm tra lại.',
 review:'Cần đối chiếu đơn hàng và thanh toán trước khi xuất kho.',
 orders_unavailable:'Chưa đọc được đơn từ Sapo. Hãy thử lại sau.',
 photo:'Chưa đọc được ảnh. Hãy chụp lại hoặc chọn ảnh JPEG rõ nét.',
 photo_bytes:'Ảnh quá lớn. Hãy chọn ảnh khác.',
 photo_dimensions:'Kích thước ảnh chưa phù hợp. Hãy chụp lại toàn bộ kiện hàng.',
 photo_conflict:'Ảnh kiện đã thay đổi. Mở lại phiếu để kiểm tra trước khi thay ảnh.',
 disk:'Kho lưu ảnh tạm thời chưa sẵn sàng. Hãy báo quản lý.',
 slow:'Bạn thao tác quá nhanh. Vui lòng đợi một phút.',
 invalid:'Vui lòng kiểm tra các đơn và thông tin vừa chọn.',
 gift_order_review:'Thông tin đơn quà chưa khớp. Kiểm tra lại đúng đơn trên Sapo trước khi lấy cước.',
 gift_order_pending:'Đang đối chiếu đơn quà trên Sapo. Chỉ kiểm tra lại đơn này, không tạo thêm đơn.',
 gift_order_refused:'Sapo từ chối tạo đơn quà. Kiểm tra địa chỉ và quyền tạo đơn trên Sapo.',
 spx_disconnected:'Tài khoản SPX của SCM chưa kết nối với API.',
 spx_voucher_unavailable:'Mã không còn áp dụng. Vui lòng lấy lại cước SPX.',
 spx_quote_expired:'Báo giá hết hiệu lực. Hãy xem lại cước trước khi tạo vận đơn.',
 spx_pickup:'Lịch lấy hàng không còn khả dụng. Vui lòng lấy lại báo giá và chọn khung giờ khác.',
 spx_rejected:'SPX đã từ chối yêu cầu. Kiểm tra thông tin kiện và địa chỉ nhận hàng.',
 spx_auth:'SPX chưa xác thực được tài khoản kết nối. Báo chủ shop kiểm tra cấu hình.',
 spx_config:'Chưa đủ thông tin cấu hình giao hàng SPX.',
 spx_invalid:'Kiểm tra địa chỉ nhận hàng, cân nặng và kích thước kiện trên SPX.',
 spx_uncertain:'Chưa xác định SPX đã tạo vận đơn hay chưa. Chỉ kiểm tra lại kết quả. Không tạo thêm vận đơn.',
 spx_label:'Chưa lấy được phiếu. Có thể in tại SPX bằng mã vận đơn đã nhận.',
 spx_not_found:'SPX chưa trả về mã vận đơn. Hãy kiểm tra lại sau. Không đặt vận chuyển lần nữa.',
 spx_unknown:'Chưa xác minh được mã. Kiểm tra trong SPX và cập nhật kết quả. Không tạo thêm vận đơn.',
 sync_unknown:'Chưa xác minh được kết quả đồng bộ. Cập nhật để kiểm tra. Không tạo thêm vận đơn.',
 spx_unavailable:'Chưa kết nối được SPX. Kiểm tra kết nối và trạng thái đơn.',
 spx_quote:'Không xác minh được báo giá SPX. Hãy lấy lại báo giá.',
 spx_pending:'Chưa xác minh được kết quả tạo vận đơn. Hãy kiểm tra trên Sapo và lấy lại mã. Không tạo đơn mới.',
 service:'Chưa thể tải dữ liệu giao hàng. Hãy thử lại.'
};
const reason=e=>Object.hasOwn(errors,e.message)?errors[e.message]:errors.service;
const qty=lines=>lines.reduce((n,l)=>n+Number(l.quantity),0);
const orderNumbers=r=>r.orders?.length?r.orders:[r.number];
const uniqueOrders=rows=>new Set(rows.flatMap(orderNumbers)).size;
const heldStack=r=>!!r&&!hasCode(r)&&!reserved(r)&&r.kind==='stack'&&r.state==='held'&&r.canPack===true&&/^h(?:[1-9][0-9]{0,18}|ny27-(?:[1-9]|1[0-3]|d2-[1-3]))$/.test(r.stackId);
// A single receipt can span several auction lots. Submit its ID only once.
const shipKey=r=>heldStack(r)?r.stackId:r.id;
const selectable=r=>!hasCode(r)&&!reserved(r)&&(r.state==='ready'||heldStack(r));
// Build the public carrier URL from the code. Never follow an arbitrary URL on a receipt.
function trackingHTML(row){
 const code=String(row.tracking||'').trim(),carrier=String(row.carrier||'').trim();
 const spx=/\b(?:SPX|Shopee\s*(?:Express|Xpress))\b/i.test(carrier)||
  ((!carrier||/^Sapo(?:\s*Express)?$/i.test(carrier))&&/^SPX/i.test(code));
 if(!spx||!/^[A-Za-z0-9][A-Za-z0-9./_-]{2,63}$/.test(code))return '<b>'+esc(code)+'</b>';
 const url='https://spx.vn/track?'+encodeURIComponent(code);
 return '<a class="track" href="'+esc(url)+'" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" aria-label="Theo dõi vận đơn '+esc(code)+' trên SPX">'+esc(code)+icon('external')+'</a>'
}
function sentSummary(rows){
 const packages=new Map();
 for(const r of rows)if(hasCode(r)&&!packages.has(r.tracking))packages.set(r.tracking,r);
 if(!packages.size)return '';
 const mixed=new Set(rows.map(phase)).size>1;
 return '<div class="sent-summary"><small>Vận đơn</small>'+[...packages.values()].slice(0,2).map(r=>'<span class="waybill">'+trackingHTML(r)+(mixed?'<small>'+esc(stateNames[phase(r)])+'</small>':'')+'</span>').join('')+
  (packages.size>2?'<small>+ '+(packages.size-2)+' mã khác</small>':'')+'</div>'
}
// Only accept public product photos on our own media route or our Sapo store's path.
const allowedImage=/^https:\/\/(?:scm-ai-manager\.onrender\.com\/scm\/auction\/media\/SCM-[A-F0-9]{12}\/[a-f0-9]{64}\.jpg|bizweb\.dktcdn\.net\/100\/731\/089\/products\/[a-zA-Z0-9_-][a-zA-Z0-9._-]{0,238}\.(?:jpg|jpeg|webp|png|gif|avif)(?:\?v=[0-9]{1,20})?)$/i;
const imageOK=src=>typeof src==='string'&&src.length<=650&&allowedImage.test(src);
const tokenOK=value=>typeof value==='string'&&/^[a-f0-9]{32}$/.test(value);
const amountOK=n=>Number.isSafeInteger(n)&&n>=0;
const money=n=>amountOK(n)?n.toLocaleString('vi-VN')+'₫':'Chưa xác định';
const gramsOK=n=>Number.isInteger(n)&&n>=1&&n<=50000;
// A single approval authorizes one carrier booking for the whole parcel.
// Sync actions can only reference an existing booking, never the quote endpoint.
const directCode=value=>typeof value==='string'&&/^SPX[A-Z0-9][A-Z0-9-]{4,45}$/.test(value);
function labelLink(value){
 if(typeof value!=='string'||!value||value.length>2048)return '';
 try{
  const u=new URL(value);
  return u.protocol==='https:'&&!u.port&&!u.username&&!u.password&&/^(?:[a-z0-9-]+\.)*spx\.vn$/.test(u.hostname)?u.href:''
 }catch{return ''}
}
const syncReasons={changed:'Đơn đã thay đổi',partial:'Chỉ gồm một phần đơn',wrong_tracking:'Mã không khớp',sapo_access:'Kiểm tra quyền Sapo',sapo_refused:'Sapo từ chối',sapo_unknown:'Chưa rõ kết quả từ Sapo',sapo_unavailable:'Sapo chưa phản hồi'};
function labelControl(row=null){
 return '<div class="label-controls"><button type="button" class="spx-label"'+(row===null?'':' data-row="'+row+'"')+'>'+icon('print')+' In phiếu giao hàng</button><p role="status" class="print-message"></p></div>'
}
const syncNames={synced:'Đã đồng bộ',pending:'Đang đồng bộ',review:'Cần kiểm tra'};
const syncBadge=sync=>sync&&Number.isInteger(sync.total)&&sync.total>0&&Number.isInteger(sync.synced)&&sync.synced>=0&&sync.synced<=sync.total?
 '<span class="pill '+(sync.review>0?'review':sync.synced===sync.total?'ready':'waiting')+'">Sapo · '+sync.synced+'/'+sync.total+'</span>':'';
const wholePack=plan=>amountOK(plan.goodsValue)&&plan.goodsValue>0&&/^[1-9][0-9]{0,18}$/.test(plan.anchorId);
const sendToSapo=(plan,code,carrier)=>wholePack(plan)&&directCode(code)&&
 (/\b(?:SPX|Shopee\s*(?:Express|Xpress))\b/i.test(carrier)||/^Sapo(?:\s*Express)?$/i.test(carrier));
function syncPanel(sync,row=null){
 if(!sync||!Array.isArray(sync.items)||!sync.items.length)return '';
 const complete=sync.total===sync.synced,columns=sync.items.map(item=>{
  const k=Object.hasOwn(syncNames,item.state)?item.state:'review';
  const why=Object.hasOwn(syncReasons,item.reason)?' · '+syncReasons[item.reason]:'';
  return '<li><span><b>'+esc(item.order)+'</b>'+why+'</span><span class="pill '+(k==='synced'?'ready':k==='pending'?'waiting':'review')+'">'+syncNames[k]+'</span></li>'
 }).join('');
 const title='<strong>Sapo · '+esc(sync.synced)+'/'+esc(sync.total)+' đơn đã đồng bộ</strong>';
 const retry=sync.pending>0||sync.review>0?'<p>'+(sync.pending>0?'SCM tự kiểm tra các đơn đang chờ. ':'')+'Chỉ đồng bộ lại khi cần. Thao tác này có thể cập nhật trạng thái giao hàng trên Sapo.</p>'+
  '<button type="button" class="retry-sync"'+(row!==null?' data-row="'+row+'"':'')+'>'+icon('refresh')+' Đồng bộ lại mã với Sapo</button>':'';
 const body='<progress aria-label="Tiến độ đồng bộ Sapo" max="'+esc(sync.total)+'" value="'+esc(sync.synced)+'"></progress><ul>'+columns+'</ul>'+(sync.review>0?'<p class="sync-help">Kiểm tra đơn có cảnh báo trên Sapo trước khi xử lý. Đừng tạo thêm vận đơn.</p>':'')+retry+'<p class="sync-status" role="status"></p>';
 return row!==null?'<details class="sync-panel"'+(!complete?' open':'')+'><summary>'+title+'</summary>'+body+'</details>':
  '<section class="sync-panel">'+title+body+'</section>'
}
function directOffer(q){
 const ids=new Set();
 if(!tokenOK(q.quoteId)||!Number.isSafeInteger(q.expires)||!Array.isArray(q.offers)||q.offers.length<1||q.offers.length>250)throw Error('spx_quote');
 for(const o of q.offers){
  if(!o||typeof o.id!=='string'||o.id.length>250||ids.has(o.id)||typeof o.name!=='string'||o.name.length>250||
   ![o.base,o.discount,o.total].every(x=>amountOK(x)&&x<=50000000)||o.base-o.discount!==o.total)throw Error('spx_quote');
  ids.add(o.id)
 }
 return q.offers.slice().sort((a,b)=>a.total-b.total||b.discount-a.discount)
}
function receiverText(r){
 return '<b>'+esc(r.name)+' · '+esc(r.phone)+'</b><p>'+esc(r.address)+'</p>'
}
const areaKeys=['street','ward','district','province'];
function areaFor(d){
 const a=d.location||{};
 return d.enabled||a.street?.trim()&&[a.province,a.district,a.ward].some(x=>x?.trim())?a:null
}
// Keep the Stack request immutable. A street can itself contain commas.
function giftArea(r){
 const parts=r.address.split(', '),ward=parts.findLastIndex(s=>/^(phường|xã|thị trấn|đặc khu) [^,]+$/i.test(s));
 if(ward<1||parts.length-ward>3)return null;
 return {street:parts.slice(0,ward).join(', '),ward:parts[ward],district:parts.length-ward===3?parts[ward+1]:'',
  province:parts.length-ward===1?'':parts.at(-1)}
}
const joinArea=loc=>areaKeys.map(k=>loc[k]).filter(Boolean).join(', ');
function giftAddressFields(fixed){
 if(fixed?.province)return '';
 const input=(key,label)=>'<label>'+label+'<input name="'+key+'" maxlength="'+(key==='street'?256:64)+'" autocomplete="off" spellcheck="false"'+(key==='district'?'':' required')+'></label>';
 return '<div id="giftFields">'+(fixed?input('province','Tỉnh, thành phố đã xác minh'):
   '<small>Tách địa chỉ theo đúng nội dung khách đã nhập.</small>'+input('street','Số nhà, đường')+
   input('ward','Phường, xã')+input('district','Quận, huyện (nếu có)')+input('province','Tỉnh, thành phố'))+
   '<small id="giftAddressIssue" hidden>Kiểm tra lại địa chỉ nhận hàng trước khi tạo đơn quà.</small></div>'
}
function sapoOrderLink(url,id,allowLegacy=false){
 if(allowLegacy&&id===undefined&&typeof url==='string'&&/^https:\/\/scmgroup\.mysapo\.net\/admin\/orders\/[0-9]+(?:#scm-ship-spx)?$/.test(url))return url.split('#')[0];
 if(typeof url!=='string'||!/^[1-9][0-9]{0,18}$/.test(id))return '';
 const expected='https://scmgroup.mysapo.net/admin/orders/'+id;
 return url===expected||url===expected+'#scm-ship-spx'?expected:''
}
function parcelReceiver(r,loc){
 return loc?.province&&loc.ward&&loc.street&&joinArea(loc)===r.address+', '+loc.province?{...r,address:joinArea(loc)}:r
}
function directHTML(plan){
 const {direct:d,recipient:r,weightGrams:g,orders}=plan;
 const sapoCount=plan.sapoOrderCount??orders.length;
 const gift=plan.giftOnlyPaid===true&&sapoCount===0;
 if(d.state==='pending')return '<section class="direct-box"><h3>Chờ SPX xác nhận</h3><p>'+errors.spx_unknown+'</p><button id="checkDirect">'+icon('refresh')+' Cập nhật kết quả</button><p class="direct-note" role="status"></p></section>';
 if(d.state==='booked'){
  const details=[gramsOK(g)?g+' g':'',amountOK(d.rate)?'Cước SPX '+money(d.rate):'',Array.isArray(d.dimensions)?d.dimensions.join(' × ')+' cm':''].filter(Boolean).join(' · ');
  const changed=amountOK(d.quotedRate)&&amountOK(d.rate)&&d.rate!==d.quotedRate?
   '<div class="lease">Cước SPX '+money(d.rate)+' khác báo giá '+money(d.quotedRate)+'. Hãy đối chiếu trên SPX. Không tạo lại vận đơn.</div>':'';
  return '<section class="booked bundled"><strong>Vận đơn SPX '+trackingHTML(plan)+'</strong>'+
   (d.manual?'<p>In phiếu trên SPX bằng mã đã nhập.</p>':'<p>'+esc(details)+'</p>'+changed+labelControl())+'</section>'+(gift?'':syncPanel(d.sync))
 }
 const area=areaFor(d);
 const input=(id,label,value,len,attrs='')=>'<label>'+label+'<input id="'+id+'" maxlength="'+len+'" value="'+esc(value)+'"'+(id==='recvdistrict'?'':' required')+' autocomplete="off" spellcheck="false" '+attrs+'></label>';
 const dims=['Dài','Rộng','Cao'].map((item,i)=>'<label>'+item+' (cm)<input type="number" min="1" max="60" inputmode="numeric" step="1" id="size'+i+'" autocomplete="off"></label>').join('');
 const fixed=gift&&giftArea(r);
 const service=gift?(d.enabled?'SPX trực tiếp':'SPX thủ công'):d.enabled?'Đã cấu hình':'Chưa kết nối API';
 const primary=d.enabled?'<button id="directQuote" type="button">'+icon('search')+(d.vouchers?' Xem cước và mã giảm giá SPX':' Xem cước SPX')+'</button>'+
  (!d.vouchers?'<small>Tài khoản SPX chưa hỗ trợ tra cứu mã giảm giá.</small>':'')+
  '<div id="offers" hidden><p id="directOrigin"></p><label>Lịch lấy hàng<select id="directPickup"></select></label>'+
   '<fieldset><legend>Cước và ưu đãi</legend><div id="offersList"></div></fieldset><small id="missed"></small>'+
   '<div class="prices"><div>Cước gốc<b id="directBase"></b></div><div>Giảm giá<b id="directDiscount"></b></div><div>SCM trả SPX<b id="directTotal"></b></div></div>'+
   '<small id="directUntil"></small><p id="quoteDelivery"></p><label class="check"><input type="checkbox" id="directConfirm">Tôi xác nhận tạo một vận đơn, thu hộ 0₫. '+(gift?'Mã chỉ gắn với kiện quà này.':'Sapo có thể ghi nhận '+sapoCount+' đơn đã giao cho hãng ngay khi đồng bộ mã.')+'</label>'+
   '<button class="primary" id="directBook" disabled>'+icon('truck')+' Tạo vận đơn SPX</button></div>':
  (gift?'<small>Chưa kết nối API SPX. Chép thông tin kiện, tạo vận đơn trên SPX rồi nhập mã bên dưới.</small><a class="action" href="https://spx.vn/" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">Mở SPX Express '+icon('external')+'</a>':
  '<p class="direct-disabled">Chưa kết nối API SPX. Bạn có thể chép thông tin để tạo kiện trên SPX, sau đó nhập mã bên dưới.</p>');
 const receiver=gift&&fixed?(fixed.province?'':input('recvprovince','Tỉnh, thành phố còn thiếu','',64,'placeholder="Nhập sau khi xác minh"')):gift&&!area?'':
   (gift?'<small>Tách địa chỉ khách đã nhập thành các ô dưới đây. Giữ nguyên nội dung và thứ tự.</small>':'<div class="recipient-fields">'+input('recvName','Người nhận',r.name,64)+input('recvPhone','Số điện thoại',r.phone,24,'type="tel"')+'</div>')+
   (area?input('recvstreet','Số nhà, đường',area.street||r.address,256)+'<div class="location-fields">'+input('recvprovince','Tỉnh, thành phố',area.province,64)+input('recvdistrict','Quận, huyện',area.district,64,'placeholder="Có thể bỏ trống"')+input('recvward','Phường, xã',area.ward,64)+'</div>':
    '<label>Địa chỉ nhận hàng<textarea id="recvAddress" rows="2" maxlength="600" autocomplete="off" required spellcheck="false">'+esc(r.address)+'</textarea></label>');
 return '<section class="direct-box"><div class="spread"><h3>'+icon('truck')+(gift?' Tạo vận đơn':' SPX Express')+'</h3><span class="pill '+(d.enabled?'ready':'waiting')+'">'+service+'</span></div>'+
   '<div id="directEditor">'+receiver+
   '<div class="'+(gift?'rate-inputs':'weight-field')+'">'+(gift?'<div><b>SPX Express · Kiện quà</b><small>Shop trả cước · Thu hộ 0₫</small></div>':'')+
   '<label>Cân cả bì (g)<input type="number" id="directGrams" min="1" max="15000" autocomplete="off" inputmode="numeric" step="1" placeholder="Số gam" value="'+(gramsOK(g)?g:'')+'" required></label>'+(gift?'</div>':'')+
    '<small>'+(gramsOK(g)?(d.gramsSource==='catalog'?'Theo trọng lượng sản phẩm.':'Theo trọng lượng trên đơn.')+' Cân lại sau khi đóng gói.':'Nhập cân nặng thực tế sau khi đóng gói.')+'</small>'+(gift?'':'</div>')+
   '<details id="dimensions"><summary>Kích thước kiện (nếu cần)</summary><div class="location-fields">'+dims+'</div></details>'+
   (gift?'<label class="check"><input type="checkbox" id="giftChecked">Tôi đã xác minh người nhận, địa chỉ'+(fixed&&!fixed.province?' gồm cả tỉnh, thành phố vừa bổ sung':'')+', cân nặng và thu hộ 0₫.</label>':'')+
   '<div class="spread direct-tools"><button id="directCopy">'+icon('copy')+' Chép thông tin kiện</button><button id="directReset" hidden>Khôi phục</button></div>'+
   (gift?'':'<small id="directChanged" hidden>Thay đổi chỉ áp dụng cho kiện SPX này. Đơn gốc giữ nguyên địa chỉ.</small>')+'</div>'+
   '<div id="directControls">'+primary+'</div>'+
   '<details id="manualSPX"'+(!d.enabled&&!gift?' open':'')+'><summary>'+(gift?'Đã tạo vận đơn? Nhập mã SPX':'Đã có mã từ SPX')+'</summary><div>'+
    '<label>Mã vận đơn SPX<input id="manualTracking" type="text" placeholder="SPX…" autocomplete="off" maxlength="50" spellcheck="false" autocapitalize="characters"></label>'+
    '<small id="badCode" hidden>Kiểm tra lại mã SPX. Mã phải bắt đầu bằng SPX và dài từ 8 đến 49 ký tự.</small>'+
   '<label class="check"><input id="registerCheck" type="checkbox">'+(gift?'Tôi đã đối chiếu mã SPX, người nhận và thu hộ 0₫ của kiện quà này.':'Tôi đã đối chiếu mã cho '+sapoCount+' đơn. Sapo có thể ghi nhận đã giao cho hãng ngay khi đồng bộ mã.')+'</label>'+
    '<button id="registerCode" class="primary" disabled>'+icon('ok')+(gift?' Lưu mã cho kiện quà':' Lưu mã và đồng bộ Sapo')+'</button><small>Chỉ ghi nhận vận đơn đã có. Không đặt thêm chuyến.</small></div></details>'+
   '<p class="direct-note" role="status"></p></section>'
}
// The Sapo form verifies the selected price. Other offers are estimates from
// the account list. Never display a winner that contradicts a cheaper offer.
function sapoOffers(q){
 if(q.offers===undefined)return []; // Installed helper 2.0
 if(!Array.isArray(q.offers)||q.offers.length>250)throw Error('spx_quote');
 const ids=new Set();
 for(const o of q.offers){
  if(!o||typeof o.code!=='string'||!o.code.trim()||o.code.length>90||ids.has(o.code)||
    ![o.discount,o.total].every(amountOK)||q.base-o.discount!==o.total||o.total<q.total)throw Error('spx_quote');
  ids.add(o.code)
 }
 if(q.voucher&&!q.offers.some(o=>o.code===q.voucher&&o.total===q.total))throw Error('spx_quote');
 return q.offers.filter(o=>o.code!==q.voucher).sort((a,b)=>a.total-b.total)
}
function validQuote(q){
 return tokenOK(q.quoteId)&&[q.base,q.discount,q.total].every(n=>amountOK(n)&&n<=50000000)&&
  q.base-q.discount===q.total&&typeof q.voucher==='string'&&q.voucher.length<=90&&
  (q.discount>0?!!q.voucher.trim():!q.voucher.trim())
}
// SCM signs one action at a time. No account proof, customer details or order lines on this bridge.
function spxRequest(action,ticket){
 return new Promise((resolve,reject)=>{
  const requestId=crypto.randomUUID();
  function finish(){
   clearTimeout(timer);window.removeEventListener('message',receive)
  }
  function receive(e){
   const result=e.data;
   if(e.source!==window||e.origin!==location.origin||result?.type!=='scm-spx-result'||result.requestId!==requestId)return;
   finish();
   if(result.ok===true)resolve(result);
   else{
    const error=Error('spx_unavailable');
    if(typeof result.message==='string')error.detail=result.message.trim().slice(0,220);
    error.cancelled=result.cancelled===true;
    reject(error)
   }
  }
  const timer=setTimeout(()=>{finish();reject(Error('spx_unavailable'))},action==='ping'?1000:45000);
  window.addEventListener('message',receive);
  window.postMessage({type:'scm-spx-request',requestId,action,...(ticket?{ticket}:{})},location.origin)
 })
}
const photoOK=value=>typeof value==='string'&&value.length<=226668&&/^\/9j\/[A-Za-z0-9+/]+={0,2}$/.test(value);
const blank='<span class="no-picture" title="Chưa có ảnh" aria-hidden="true">'+icon('box')+'</span>';
const thumb=line=>imageOK(line.image)?
 '<button type="button" class="product-picture" aria-label="Phóng to ảnh '+esc(line.name)+'"><img loading="lazy" decoding="async" referrerpolicy="no-referrer" src="'+esc(line.image)+'" alt="'+esc(line.name)+'"></button>':blank;
function samples(rows){
 const seen=new Set(),out=[];
 for(const row of rows)for(const line of row.lines){
  if(!imageOK(line.image)||seen.has(line.image))continue;
  seen.add(line.image);out.push(thumb(line));
  if(out.length===3)return out.join('')
 }
 return out.join('')
}
const products=(lines,pictures=true,lineOrders=null)=>lines.map((l,i)=>'<li>'+(pictures?thumb(l):'')+'<span>'+
 (lineOrders?.[i]?'<strong class="line-order">'+esc(lineOrders[i])+'</strong> ':'')+
 esc(l.name)+(l.variant?' · '+esc(l.variant):'')+'</span> <b>× '+esc(l.quantity)+'</b></li>').join('');
// A private parcel photo is always decoded and re-encoded, never sent as the original.
async function jpeg(file){
 if(!file||!file.size||file.size>32*1024*1024)throw Error('photo_bytes');
 if(!/^image\/(?:jpe?g|pjpeg|png|webp|heic|heif|avif)$/i.test(file.type)&&
    (file.type||!/[.](?:jpe?g|png|webp|heic|heif|avif)$/i.test(file.name)))throw Error('photo');
 const url=URL.createObjectURL(file),img=new Image(),canvas=document.createElement('canvas');
 try{
  img.src=url;
  try{await img.decode()}catch{throw Error('photo')}
  const w=img.naturalWidth,h=img.naturalHeight;
  if(w*h>65000000||Math.min(w,h)<120||Math.max(w,h)>6*Math.min(w,h))throw Error('photo_dimensions');
  for(let edge=1500;edge>=480;edge=Math.floor(edge*.8)){
   const scale=Math.min(1,edge/Math.max(w,h));
   canvas.width=Math.round(w*scale);canvas.height=Math.round(h*scale);
   const ctx=canvas.getContext('2d',{alpha:false});
   ctx.fillStyle='white';ctx.fillRect(0,0,canvas.width,canvas.height);
   ctx.imageSmoothingQuality='high';ctx.drawImage(img,0,0,canvas.width,canvas.height);
   for(const quality of [.9,.81,.72,.63]){
    const url=canvas.toDataURL('image/jpeg',quality);
    if(!url.startsWith('data:image/jpeg;base64,'))throw Error('photo');
    const body=url.slice(23);
    if(body.length<=226664&&photoOK(body))return body
   }
  }
  throw Error('photo_bytes')
 }finally{canvas.width=canvas.height=0;URL.revokeObjectURL(url)}
}
const pill=(s,n='')=>'<span class="pill '+esc(s)+'">'+(n?n+' ':'')+esc(stateNames[s]||stateNames.review)+'</span>';
function matches(r,tab){
 const stage=phase(r);
 switch(tab){
  case 'all':return true;
  case 'draft':return stage==='draft'||stage==='bookingPending';
  case 'packing':return stage==='booked';
  case 'sent':return stage==='transit';
  case 'stackRequest':return stackRequest(r);
  case 'stack':return r.kind==='stack';
  case 'sync':return incomplete(r);
  case 'pickup':return stage==='pickup'||stage==='collected';
  case 'returns':return ['returning','returned','cancelled','orderCancelled','orderRefunded'].includes(stage);
  default:return stage===tab
 }
}
function groups(rows){
 const byId=new Map();
 for(const row of rows){
  const id=String(row.customer);
  if(!byId.has(id))byId.set(id,{id,rows:[],ready:[],label:'',counts:{},n:0,keys:[]});
  const g=byId.get(id);
  if(!g.label&&row.label)g.label=row.label;
  g.rows.push(row);
  if(selectable(row))g.ready.push(row);
  g.n+=qty(row.lines);
  const state=phase(row);
  if(!g.counts[state])g.counts[state]=new Set();
  for(const number of orderNumbers(row))g.counts[state].add(number);
  g.keys.push(row.number,...orderNumbers(row),row.tracking,row.carrier,row.label,...row.lines.flatMap(l=>[l.name,l.variant]));
 }
 const rank=row=>heldStack(row)?4:['booked','bookingPending','draft','ready','packable','waiting','review','held','pickup','unpaid','missing','transit','delivered','returning','returned','cancelled','collected','orderCancelled','orderRefunded'].indexOf(phase(row));
 for(const g of byId.values()){
  g.rows.sort((a,b)=>rank(a)-rank(b)||b.created-a.created);
  g.search=searchKey([g.id,...g.keys].join(' '));
  const sections=new Map();
  for(const row of g.rows){
   const key=bucket(row);
   if(!sections.has(key))sections.set(key,[]);
   sections.get(key).push(row)
  }
  g.sections=Object.entries(buckets).filter(([key])=>sections.has(key)).map(([key,label])=>({
   key,label:key==='stackOpen'&&sections.has('stackRequest')?'Keep Stack · Đơn chưa gửi khác':label,rows:sections.get(key)
  }));
  g.resumable=[...new Map(g.rows.filter(canResume).map(r=>[r.binding,r])).values()];
 }
 return [...byId.values()].sort((a,b)=>rank(a.rows[0])-rank(b.rows[0])||a.rows[0].created-b.rows[0].created)
  .map((g,index)=>({...g,index}));
}

export async function mount(host,ticket){
 const root=host.attachShadow({mode:'open'});
 const find=s=>root.querySelector(s);
 let all=[],shown=[],page=0,more=false,limited=false,tab='all',open=null,pending=false,disposed=false,controller,prepared=null,expire,quoteExpiry,cleanupPrint;
 const data=new Map(),selected=new Set(),pages=new Map(),priorRows=new Map();
 let watch=null,watchTimer=null,liveQueue=false,manualStack=false,history=null,noticeFor=null;
 let inProgress=null;

 root.innerHTML='<style>'+css+'</style><main>'+
 '<header><div><a href="/account">'+icon('back')+' Tài khoản</a><h1>Giao hàng</h1></div>'+
 '<div class="sync"><small id="time"></small><button id="refresh">'+icon('refresh')+' Cập nhật</button></div></header>'+
 '<div id="status" role="status"></div><section id="work" hidden><div id="spxSettings"></div>'+
 '<details class="helper"><summary>Tạo vận đơn trên SCM · Cài Trợ lý SPX 2.1 cho Chrome / Edge</summary>'+
 '<ol><li><a href="https://scm-ai-manager.onrender.com/scm/auction/shipping-helper.zip" target="_blank" rel="noopener noreferrer">Tải Trợ lý SPX ↓</a> và giải nén. Nếu đã cài bản cũ, thay nội dung thư mục tiện ích rồi chọn Tải lại.</li>'+
 '<li>Mở <b>chrome://extensions</b> hoặc <b>edge://extensions</b>, bật <b>Chế độ dành cho nhà phát triển</b>.</li>'+
 '<li>Chọn <b>Tải tiện ích đã giải nén</b> rồi mở thư mục chứa <b>manifest.json</b>.</li>'+
 '<li>Đăng nhập SCM và Sapo trong cùng hồ sơ trình duyệt, tải lại trang này rồi bấm <b>Giao hàng</b>.</li></ol>'+
 '<p>Giữ tab Sapo chạy nền. Kiểm tra kiện, cước sau giảm, tạo vận đơn và in phiếu tại đây.</p></details>'+
 '<div class="tools"><label class="search">'+icon('search')+'<input type="search" id="query" aria-label="Tìm khách, đơn, sản phẩm hoặc vận đơn" placeholder="Tìm khách, mã đơn, sản phẩm, vận đơn…" autocomplete="off"></label>'+
 '<div id="total"></div></div><nav aria-label="Lọc theo trạng thái"></nav>'+
 '<p id="scope"></p><div id="list"></div><footer><button id="more" hidden>Tải thêm đơn</button></footer></section>'+
 '</main><dialog aria-labelledby="title"></dialog>';
 const dlg=find('dialog'),status=find('#status'),work=find('#work');
 // Set-up is secondary to finding the next parcel.
 const setup=document.createElement('div');
 setup.className='support';setup.append(find('.helper'),find('#spxSettings'));work.append(setup);
 function closePhoto(){
  const view=find('.large-photo');
  if(view){view.close();view.replaceChildren();view.remove()}
 }
 function enlarge(src,title){
  closePhoto();
  const view=document.createElement('dialog');
  view.className='large-photo';view.setAttribute('aria-label',title);
  view.innerHTML='<header><b></b><button type="button" autofocus>'+icon('close')+' Đóng ảnh</button></header><img referrerpolicy="no-referrer" alt="">';
  view.querySelector('b').textContent=title;
  const img=view.querySelector('img');img.alt=title;img.src=src;
  view.querySelector('button').onclick=closePhoto;
  view.oncancel=e=>{e.preventDefault();closePhoto()};
  view.onclick=e=>{if(e.target===view)closePhoto()};
  root.append(view);view.showModal()
 }
 function productClick(e){
  const btn=e.target.closest('button.product-picture');
  if(!btn)return false;
  e.preventDefault();e.stopPropagation();
  const img=btn.querySelector('img');
  if(!pending&&img&&imageOK(img.src))enlarge(img.src,img.alt);
  return true
 }
 dlg.addEventListener('click',productClick);
 root.addEventListener('error',e=>{
  const btn=e.target.closest?.('button.product-picture');
  if(!btn)return;
  if(btn.closest('.samples'))btn.remove();else btn.outerHTML=blank
 },true);
 function show(text='',tone=''){
  status.className=tone;
  status.textContent=text;
 }
 async function call(op,payload,quiet){
  const request=quiet||new AbortController();
  if(!quiet)controller=request;
  const proof=await ticket(true);
  if(disposed||!proof)throw Error('session');
  if(request.signal.aborted)throw Error('service');
  const timer=setTimeout(()=>request.abort(),quiet?24000:90000);
  try{
   const res=await fetch(endpoint,{method:'POST',credentials:'omit',cache:'no-store',referrerPolicy:'no-referrer',redirect:'error',
      headers:{'content-type':'application/json'},body:JSON.stringify({...payload,op,proof}),signal:request.signal});
   const body=await res.json();
   if(disposed||!res.ok||body.error)throw Error(body.error||'service');
   return body
  }finally{clearTimeout(timer)}
 }
 function busy(b){
  if(b)stopWatch();
  pending=b;
  if(!b)schedule();
  find('main').inert=b;
  find('main').setAttribute('aria-busy',String(b));
  if(dlg.open)dlg.inert=b
 }
 function clear(){
  stopWatch();inProgress=null;
  closePhoto();
  clearTimeout(expire);clearTimeout(quoteExpiry);cleanupPrint?.();cleanupPrint=null;prepared=null;
  dlg.inert=false;
  if(dlg.open)dlg.close();
  dlg.replaceChildren();schedule(500)
 }
 function revoke(){
  liveQueue=false;stopWatch();history=noticeFor=null;pages.clear();priorRows.clear();clear();open=null;data.clear();selected.clear();all=[];shown=[];work.hidden=true;
  find('#spxSettings').replaceChildren();
  find('#list').replaceChildren();find('#query').value='';find('#time').textContent='';show()
 }
 window.addEventListener('pagehide',()=>{disposed=true;controller?.abort();revoke()},{once:true});
 window.addEventListener('pageshow',ev=>{if(ev.persisted&&disposed)location.reload()});
 dlg.oncancel=e=>{e.preventDefault();if(!pending)clear()};
 function error(e,where=status){
  if(disposed)return;
  if(['session','forbidden'].includes(e.message)){
   revoke();where=status
  }
  if(where===status)show(reason(e),'warn');
  else where.textContent=reason(e)
 }
 // This endpoint returns configuration status and names only. No secrets belong in the store UI.
 function settings(setup){
  const panel=find('#spxSettings');
  panel.replaceChildren();
  if(!setup||!Array.isArray(setup.missing))return;
  const configured=setup.configured===true&&['live','test'].includes(setup.mode);
  const sample={name:'SCM Hobby Store',phone:'…',street:'…',ward:'…',district:'',province:'…'};
  const validKeys=['SCM_SPX_APP_ID','SCM_SPX_APP_SECRET','SCM_SPX_USER_ID','SCM_SPX_USER_SECRET','SCM_SPX_MODE','SCM_SPX_SENDER'];
  const missing=validKeys.filter(key=>setup.missing.includes(key));
  const state=configured?(setup.mode==='live'?'Đã cấu hình · Chính thức':'Đã cấu hình · Thử nghiệm'):'Tùy chọn';
  panel.innerHTML='<details class="helper"><summary>SPX trực tiếp · Dành cho chủ shop <span class="pill '+(configured?'ready':'waiting')+'">'+state+'</span></summary>'+
   '<div class="setup-body"><p>Đơn hàng thông thường có thể tạo vận đơn qua Sapo. Với kiện chỉ có quà Keep Stack, dùng SPX trực tiếp hoặc nhập mã đã tạo trên SPX. Chỉ nhập khóa trong biến môi trường của Render.</p>'+
   (missing.length?'<div><strong>Còn thiếu</strong><div class="missing">'+missing.map(k=>'<code>'+k+'</code>').join('')+'</div></div>':
    !configured?'<p class="direct-disabled">Kiểm tra lại định dạng các biến.</p>':'')+
   '<ol><li>Dùng App ID và App Secret do SPX cấp cho ứng dụng trực tiếp. Thêm User ID và User Secret của tài khoản gửi hàng tương ứng.</li>'+
   '<li>Đặt <code>SCM_SPX_MODE</code> thành <code>test</code> để thử kết nối hoặc <code>live</code> để tạo đơn thật.</li>'+
   '<li>Điền địa chỉ lấy hàng vào <code>SCM_SPX_SENDER</code> theo mẫu. Với địa chỉ hai cấp, để trống <code>district</code>.</li></ol>'+
   '<code class="sample">'+esc(JSON.stringify(sample))+'</code>'+
   '<div class="spread"><a href="https://dashboard.render.com/web/srv-dchkec2jnfac73b6uoqg/env" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">Cấu hình trên Render '+icon('external')+'</a>'+
   (configured?'<button id="verifySPX">'+icon('refresh')+' Kiểm tra kết nối SPX</button>':'')+'</div><p role="status" id="verifyStatus"></p></div></details>';
  if(configured)find('#verifySPX').onclick=async e=>{
   if(pending||disposed||!e.isTrusted)return;
   const note=find('#verifyStatus');
   note.textContent='Đang kiểm tra tài khoản, mã giảm giá và lịch lấy hàng…';note.className='';busy(true);
   try{
    const res=await call('directSPX',{action:'verify',confirm:'verify'});
    if(disposed)return;
    if(res.ok!==true||!amountOK(res.voucherCount)||!amountOK(res.pickupCount))throw Error('spx_invalid');
    note.className='sync-ok';
    note.textContent='Kết nối thành công · '+res.voucherCount+' mã giảm giá · '+res.pickupCount+' khung giờ lấy hàng. Chưa tạo vận đơn.'
   }catch(err){note.className='direct-disabled';error(err,note)}
   finally{busy(false)}
  }
 }
 // Background reads have their own cancellation token. An explicit operator
 // action always wins over an earlier response, including a late history read.
 function stopWatch(){
  clearTimeout(watchTimer);watch?.abort();watch=null
 }
 function stamp(now){
  const el=find('#time');el.classList.toggle('running',liveQueue);
  el.textContent=liveQueue?'Tự cập nhật · '+new Date(now*1000).toLocaleTimeString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'}):vn(now)
 }
 function buyerRows(buyer,res){
  // The buyer endpoint includes older orders absent from the global pages.
  // Drop superseded rows while preserving history on collapse, search or scan.
  const received=new Set(res.rows.map(row=>row.id));
  for(const [index,rows] of pages)pages.set(index,rows.filter(r=>String(r.customer)!==buyer||(res.limited&&!received.has(r.id))));
  if(!res.limited)for(const [id,r] of priorRows)if(String(r.customer)===buyer)priorRows.delete(id);
  for(const r of res.rows)if(r.id)priorRows.set(r.id,r);
  history={customer:buyer,limited:!!res.limited}
 }
 function setPage(index,res){
  // A complete first page includes all local tickets and lots. Drop old
  // buyer snapshots when a request replaces held lots or is cancelled.
  if(index===1&&res.live&&!res.limited){
   for(const [id,r] of priorRows)if(stackTicket(r)||(r.kind==='stack'&&/^k[a-f0-9]{32}$/.test(id)))priorRows.delete(id)
  }
  pages.set(index,res.rows)
 }
 function applyRows(){
  const prior=new Map([...selected].map(id=>[id,data.get(id)]));
  data.clear();
  for(const rows of pages.values())for(const row of rows)if(row.id&&row.customer&&!data.has(row.id))data.set(row.id,row);
  for(const [id,row] of priorRows)if(!data.has(id))data.set(id,row);
  all=groups(data.values());
  // Refresh must never extend a selection to newly arrived lots or requests.
  const changed=new Set();
  for(const [id,old] of prior){
   const row=data.get(id);
   if(!row||String(row.customer)!==open||!selectable(row)||!matches(row,tab)||shipKey(row)!==shipKey(old)||
      JSON.stringify(orderNumbers(row))!==JSON.stringify(orderNumbers(old))||qty(row.lines)!==qty(old.lines))changed.add(shipKey(old))
  }
  for(const row of all.find(g=>g.id===open)?.ready||[])if(!selected.has(row.id))changed.add(shipKey(row));
  for(const [id,old] of prior)if(changed.has(shipKey(old)))selected.delete(id);
  if(open&&!all.some(g=>g.id===open)){open=null;selected.clear();history=null}
 }
 function refreshRows(){
  const before=JSON.stringify([...data.values()]),count=selected.size;
  const prior=find('.expanded'),top=prior?.getBoundingClientRect().top;
  const opened=new Map([...root.querySelectorAll('.bucket')].map(el=>[el.dataset.bucket,el.open]));
  const panelStates=new Map([...root.querySelectorAll('.item .sync-panel')].map(el=>[el.closest('.item').dataset.key,el.open]));
  const active=root.activeElement;
  applyRows();
  if(before!==JSON.stringify([...data.values()])){
   render();
   const next=find('.expanded');
   if(next&&prior){
    for(const el of next.querySelectorAll('.bucket'))if(opened.has(el.dataset.bucket))el.open=opened.get(el.dataset.bucket);
    for(const el of next.querySelectorAll('.item .sync-panel')){
     const key=el.closest('.item').dataset.key;
     if(panelStates.has(key)&&!el.querySelector('.review'))el.open=panelStates.get(key)
    }
    if(active?.matches('.item>input,#everything')){
     const fresh=[...next.querySelectorAll('.item>input,#everything')].find(i=>i.id===active.id&&i.value===active.value);
     fresh?.focus({preventScroll:true})
    }
    if(count!==selected.size)find('.details .error').textContent='Một số đơn đã đổi trạng thái và được bỏ chọn. Kiểm tra lại trước khi soạn.';
    if(top<innerHeight)window.scrollBy(0,next.getBoundingClientRect().top-top)
   }
  }
  historyStatus();
  if(noticeFor){
   const row=[...data.values()].find(r=>r.tracking===noticeFor.tracking&&reportOf(r)?.total);
   if(row)displayNotice({...noticeFor,sync:reportOf(row)})
  }
 }
 function historyStatus(){
  const el=find('.history-status');
  if(el)el.textContent=history?.customer!==open?'Đang tải các đơn của khách…':history.limited?'Chưa tải đủ lịch sử. SCM sẽ thử lại.':'Đã tải lịch sử của khách'
 }
 function schedule(delay){
  clearTimeout(watchTimer);
  if(!liveQueue||disposed||pending||document.hidden||watch||!host.isConnected)return;
  const quick=[...data.values()].some(r=>r.bookingPending||reportOf(r)?.pending);
  if(prepared&&!inProgress?.needed())return;
  const firstOpen=open&&history?.customer!==open;
  watchTimer=setTimeout(poll,delay??(prepared?5000:firstOpen?0:quick?10000:30000))
 }
 async function poll(){
  if(!liveQueue||disposed||pending||document.hidden||watch||!host.isConnected)return;
  if(find('.large-photo')||find('.recovery[open]')||find('#photo-draft:not([hidden])')){schedule(5000);return}
  const quiet=watch=new AbortController(),buyer=open,plan=prepared;
  const current=()=>watch===quiet&&!disposed&&!pending&&open===buyer&&prepared===plan;
  let retry;
  try{
   if(plan){
    if(inProgress)await inProgress(quiet,current);
    return
   }
   const res=await call('queue',buyer?{customer:buyer}:{page:1},quiet);
   if(!current()||document.hidden)return;
   if(!Array.isArray(res.rows)||(!buyer&&res.page!==1)||res.live!==true)throw Error('service');
   manualStack=res.manualStack===true;
   if(buyer){
    if(res.rows.some(r=>String(r.customer)!==buyer))throw Error('service');
    buyerRows(buyer,res)
   }else{
    if(!res.limited){setPage(1,res);if(page===1)more=res.more}
    limited=!!res.limited
   }
   stamp(res.now);refreshRows()
  }catch(e){
   if(!current())return;
   if(['session','forbidden'].includes(e.message)){error(e);return}
   if(plan){
    const note=find('.progress-note');if(note)note.textContent='Đang chờ kết nối lại. Không tạo thêm vận đơn.'
   }else{
    find('#time').textContent='Đang kết nối lại…';
    const note=find('.history-status');if(note)note.textContent='Chưa tải đủ lịch sử. SCM sẽ thử lại.'
   }
   retry=e.message==='slow'?60000:15000
  }finally{
   if(watch===quiet){watch=null;schedule(retry)}
  }
 }
 document.addEventListener('visibilitychange',()=>{
  if(disposed)return;
  if(document.hidden)stopWatch();else schedule(300)
 });
 async function queue(next=1,notice=''){
  if(pending||disposed)return;
  busy(true);
  show(next===1?'Đang cập nhật đơn hàng…':'Đang tải thêm đơn…');
  try{
   const result=await call('queue',{page:next});
   if(!Array.isArray(result.rows)||result.page!==next)throw Error('service');
   liveQueue=result.live===true;
   manualStack=result.manualStack===true;
   if(next===1){
    settings(result.spxSetup);
    if(!liveQueue||notice){pages.clear();priorRows.clear();open=null;selected.clear();page=0}
    history=null;
    if(!notice)noticeFor=null
   }
   setPage(next,result);
   if(next>=page){page=next;more=result.more}
   limited=result.limited;
   applyRows();stamp(result.now);
   work.hidden=false;
   show(notice,notice?'good':'');
   render()
  }catch(e){
   if(next===1&&!liveQueue)revoke();
   error(e);
   if(notice&&!disposed&&!['session','forbidden'].includes(e.message))show(notice+' '+reason(e),'warn')
  }finally{busy(false)}
 }
 const shipBinding=r=>r?.direct?.binding||r?.binding;

 const resumeButton=(r,index)=>'<button class="resume primary" data-row="'+index+'">'+icon('box')+' '+(phase(r)==='draft'?'Soạn tiếp':'Mở phiếu')+'</button>';
 function rowHTML(r,index,firstSync,linkedLots){
  const sku=orderNumbers(r).join(', ');
  const pending=r.spxRecovery;
  const recovery=!hasCode(r)&&pending&&tokenOK(pending.binding)&&Array.isArray(pending.ids)&&pending.ids.length&&/^[1-9][0-9]{0,18}$/.test(pending.anchorId)?
   '<details class="recovery"><summary>Kiểm tra vận đơn SPX đang chờ</summary>'+
    '<a target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" href="https://scmgroup.mysapo.net/admin/orders/'+esc(pending.anchorId)+'">Mở đơn trên Sapo '+icon('external')+'</a>'+
    '<label class="check"><input type="checkbox">Tôi đã kiểm tra Sapo và SPX, chưa có vận đơn.</label>'+
    '<button type="button" class="recover" data-row="'+index+'" disabled>Cho phép tạo lại vận đơn</button></details>':'';
  const progress=reportOf(r);
  const source=missingCode(r)&&/^o[1-9][0-9]{0,18}$/.test(r.id)?
   ' · <a target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" href="https://scmgroup.mysapo.net/admin/orders/'+esc(r.id.slice(1))+'">Xem đơn trên Sapo '+icon('external')+'</a>':'';
  const active=activePack(r)&&(firstSync||!shipBinding(r))?(canResume(r)?resumeButton(r,index):'<small>Nhân viên khác đang xử lý kiện này.</small>'):'';
  const main='<span class="meta"><b>'+esc(sku)+'</b>'+(r.paid===true&&r.state!=='unpaid'?paidBadge:'')+pill(phase(r))+
   '<small>'+(stackRequest(r)?'Khách yêu cầu giao':affected(r))+(linkedLots?' · Tích một lần cho cả đơn':heldStack(r)?' · Có thể gộp':'')+' · '+esc(vn(r.created))+'</small></span>'+orderNote(r)+
   '<ul>'+products(r.lines)+'</ul>'+
   '<div class="row-tools">'+(hasCode(r)?'<small>Vận đơn '+esc(r.carrier)+' '+trackingHTML(r)+(r.lastMile&&phase(r)==='transit'?' · Đang giao hàng':'')+'</small>':missingCode(r)?'<small class="sync-help">Chưa có mã vận đơn'+source+'</small>':'')+
   (r.state==='sent'&&tokenOK(r.parcelBinding)?'<button type="button" class="sent-picture" data-row="'+index+'">'+icon('picture')+' Xem ảnh kiện</button>':'')+
   active+'</div>'+recovery+
   (firstSync&&r.state==='sent'&&tokenOK(shipBinding(r))?(r.direct&&!r.direct.manual?labelControl(index):'')+syncPanel(progress,index):
    firstSync&&reserved(r)?syncBadge(progress):'');
  const key=' data-key="'+esc(r.id)+'"';
  return selectable(r)?'<div class="item selectable"'+key+'><input type="checkbox" value="'+esc(r.id)+'" aria-label="Chọn '+esc(sku)+(heldStack(r)?' · Keep Stack':'')+'"><div>'+main+'</div></div>':'<div class="item locked"'+key+'><div>'+main+'</div></div>'
 }
 function sectionsHTML(g){
  const rendered=new Set(),hasStack=g.sections.some(s=>s.key.startsWith('stack'));
  const lotCounts=new Map();
  for(const r of g.ready)if(heldStack(r))lotCounts.set(r.stackId,(lotCounts.get(r.stackId)||0)+1);
  return g.sections.map(({rows,key,label})=>{
   const content=rows.map(r=>{
    const binding=shipBinding(r),first=!!binding&&!rendered.has(binding);
    if(binding)rendered.add(binding);
    return rowHTML(r,g.rows.indexOf(r),first,heldStack(r)&&lotCounts.get(r.stackId)>1)
   }).join('');
   return hasStack||g.sections.length>1?'<details class="bucket" data-bucket="'+key+'" open><summary><b>'+label+'</b><small>'+
    uniqueOrders(rows)+' đơn · '+rows.reduce((n,r)=>n+qty(r.lines),0)+' món</small></summary>'+content+'</details>':content
  }).join('')
 }
 function groupHTML(g,index){
  const count=g.ready.length,readyOrders=uniqueOrders(g.ready),expanded=g.id===open;
  const numbers=[...new Set(g.rows.flatMap(orderNumbers))];
  const other=expanded&&tab!=='all'&&all.find(c=>c.id===g.id);
  const seeAll=other&&other.rows.length>g.rows.length?'<button type="button" class="all-orders">Xem tất cả '+uniqueOrders(other.rows)+' đơn của khách</button>':'';
  const paidReview=g.counts.review&&!g.counts.unpaid&&g.rows.every(r=>r.paid===true);
  const trouble=g.rows.find(incomplete);
  const requests=g.sections.find(s=>s.key==='stackRequest')?.rows||[];
  const alert=requests.length?'<span class="pill request-flag">'+icon('truck')+'Khách yêu cầu giao · '+uniqueOrders(requests)+' đơn</span>':'';
  const summary=alert+(paidReview?paidBadge:'')+Object.keys(stateNames).filter(s=>g.counts[s]).map(s=>pill(s,g.counts[s].size)).join('')+
   (trouble?syncBadge(reportOf(trouble)):'');
  const label=g.label?esc(g.label)+'<small>Khách #'+esc(g.id)+'</small>':'Khách #'+esc(g.id);
  const previews=!expanded?samples(g.rows):'';
  const unsent=g.sections.find(s=>s.key==='stackOpen'),sent=g.sections.find(s=>s.key==='stackSent');
  const breakdown=tab!=='missing'&&(unsent||sent)?'<span class="stack-count">Keep Stack · <b>'+uniqueOrders(requests.concat(unsent?.rows||[]))+' chưa gửi</b> · '+uniqueOrders(sent?.rows||[])+' đã gửi</span>':'';
  const actionable=g.resumable.filter(r=>['booked','draft','bookingPending'].includes(phase(r)));
  const only=actionable.length===1?actionable[0]:null;
  const quick=tab==='missing'?'':only?resumeButton(only,g.rows.indexOf(only)):actionable.length>1?'<button class="see-packs primary">Xem '+actionable.length+' kiện</button>':
   count?'<button class="pack primary">'+icon('truck')+' '+(g.ready.every(r=>r.kind==='stack')?'Soạn Keep Stack':g.ready.some(r=>r.kind==='stack')?'Chọn đơn':readyOrders===1?'Giao hàng':'Gộp '+readyOrders+' đơn')+'</button>':'';
  return '<article data-index="'+index+'"'+(expanded?' class="expanded"':'')+'>'+
   '<div class="summary"><button class="toggle" aria-expanded="'+expanded+'">'+icon('down')+
    '<span class="customer"><strong>'+label+'</strong><small>'+numbers.length+' đơn · '+g.n+' món</small></span>'+
    '<span class="orders">'+esc(numbers.slice(0,4).join(', '))+(numbers.length>4?' +'+(numbers.length-4):'')+breakdown+'</span>'+
    '<span class="states">'+summary+'</span></button>'+
    (previews?'<div class="samples">'+previews+'</div>':'')+(!expanded?quick:'')+
   '</div>'+(expanded?'<section class="details">'+(liveQueue?'<div class="history-status" role="status"></div>':'')+
    (count?'<div class="selection"><label><input type="checkbox" id="everything">Chọn tất cả ('+readyOrders+' đơn có thể soạn)</label><button class="primary preview"></button><p id="stackHint" role="status" hidden></p></div>':'')+
   '<p class="error" role="alert"></p>'+sectionsHTML(g)+seeAll+'</section>':sentSummary(g.rows))+'</article>'
 }
 function selection(){
  const checkbox=find('#everything');
  if(!checkbox)return;
  const ready=shown.find(g=>g.id===open).ready;
  const picked=ready.filter(r=>selected.has(r.id));
  for(const input of root.querySelectorAll('.item.selectable>input'))input.checked=selected.has(input.value);
  checkbox.checked=picked.length===ready.length;
  checkbox.indeterminate=!!picked.length&&!checkbox.checked;
  const b=find('.preview'),hint=find('#stackHint');
  b.disabled=!picked.length;
  const stack=uniqueOrders(ready.filter(r=>r.kind==='stack'));
  const count=uniqueOrders(picked.filter(r=>r.kind==='stack'));
  hint.hidden=!stack;
  hint.textContent=count?'Đã chọn '+count+'/'+stack+' đơn Keep Stack. Đơn chưa chọn vẫn giữ tại kho.':
   'Tích từng đơn Keep Stack muốn gửi. Đơn chưa chọn vẫn giữ tại kho.';
  b.textContent='Giao hàng'+(picked.length?' · '+uniqueOrders(picked)+' đơn · '+picked.reduce((n,r)=>n+qty(r.lines),0)+' món · 1 kiện':'')
 }
 function render(){
  const keys=searchKey(find('#query').value).split(/\s+/);
  const found=all.filter(g=>keys.every(key=>g.search.includes(key)));
  // Project before grouping. Everything from badges to the bulk action
  // uses the same displayed rows, even after a customer history refresh.
  const count=k=>found.reduce((n,g)=>n+uniqueOrders(g.rows.filter(r=>matches(r,k))),0);
  shown=found.flatMap(g=>{
   if(tab==='all')return [g];
   const [filtered]=groups(g.rows.filter(r=>matches(r,tab)));
   return filtered?[{...filtered,label:g.label}]:[]
  }).map((g,index)=>({...g,index}));
  if(open&&!shown.some(g=>g.id===open)){open=history=null;selected.clear()}
  const button=k=>'<button type="button" data-tab="'+k+'" aria-pressed="'+(tab===k)+'">';
  const stages=Object.entries(steps).map(([k,[label,symbol]])=>button(k)+
   '<span>'+icon(symbol)+'<b>'+count(k)+'</b> đơn</span>'+label+'</button>').join('');
  const details=Object.entries(filters).map(([k,label])=>{
   const n=count(k);
   if(!n&&tab!==k&&['held','unpaid','pickup','returns'].includes(k))return '';
   if(k==='stackRequest')return button(k)+icon('truck')+label+' <b>'+n+' đơn</b></button>';
   return button(k)+label+' <b>'+n+'</b></button>'
  }).join('');
  find('nav').innerHTML='<div class="stages">'+stages+'</div><div class="extras">'+details+'</div>';
  find('#total').textContent=shown.length+' khách · '+shown.reduce((n,g)=>n+uniqueOrders(g.rows),0)+(tab==='missing'?' đơn thiếu mã':' đơn');
  find('#scope').textContent=(limited?'Danh sách Sapo chưa đầy đủ. ':'')+(more?'Tải thêm để tìm khách cũ. ':'')+hints[tab];
  find('#more').hidden=!more;
  find('#list').innerHTML=shown.map(g=>groupHTML(g,g.index)).join('')||
   '<div class="empty">'+icon('box')+'<b>'+(tab==='stackRequest'&&!find('#query').value.trim()?'Chưa có yêu cầu giao Keep Stack trong danh sách':all.length?'Không có khách phù hợp':'Chưa có đơn hàng')+'</b>'+(all.length?'<button class="reset">Bỏ bộ lọc</button>':'')+'</div>';
  selection();historyStatus()
 }
 function reset(){stopWatch();open=history=null;selected.clear();applyRows();render();schedule()}
 find('#refresh').onclick=()=>queue();
 find('#query').oninput=e=>{
  const field=e.currentTarget;
  const match=field.value.trim().match(/^https:\/\/(?:www\.)?spx\.vn\/track\?(?:tracking_no=)?(SPX[A-Z0-9-]{5,46})(?:&.*)?$/i);
  if(match)field.value=match[1];
  reset()
 };
 find('#more').onclick=()=>queue(page+1);
 find('nav').onclick=e=>{
  const b=e.target.closest('[data-tab]');
  if(!b)return;
  tab=b.dataset.tab;reset();find('[aria-pressed="true"]').focus({preventScroll:true})
 };
 const list=find('#list');
 list.onchange=e=>{
  const b=e.target;
  find('.details .error').textContent='';
  if(b.closest('.recovery')){
   b.closest('.recovery').querySelector('.recover').disabled=!b.checked;
   return
  }
  if(b.id==='everything'){
   for(const el of root.querySelectorAll('.item.selectable>input')){
    el.checked=b.checked;
    if(b.checked)selected.add(el.value);else selected.delete(el.value)
   }
  }else if(heldStack(data.get(b.value))){
   const key=shipKey(data.get(b.value));
   for(const r of shown.find(g=>g.id===open).ready.filter(r=>shipKey(r)===key)){
    if(b.checked)selected.add(r.id);else selected.delete(r.id)
   }
  }else if(b.checked)selected.add(b.value);else selected.delete(b.value);
  selection()
 };
 list.onclick=e=>{
  if(productClick(e)||pending||e.target.closest('a'))return;
  const b=e.target.closest('button');
  if(!b){
   const item=e.target.closest('.item.selectable');
   if(item&&!e.target.closest('input,.recovery'))item.querySelector('input').click();
   return
  }
  if(b.classList.contains('reset')){find('#query').value='';tab='all';reset();return}
  const index=b.closest('article').dataset.index,g=shown[index];
  if(b.classList.contains('all-orders')){
   tab='all';selected.clear();render();
   const toggle=find('.expanded .toggle');
   toggle.focus({preventScroll:true});toggle.scrollIntoView({block:'nearest'});
   return
  }
  if(b.classList.contains('spx-label')){
   const row=g.rows[Number(b.dataset.row)];
   if(e.isTrusted&&row?.state==='sent'&&tokenOK(row.direct?.binding))printLabel(row.direct.binding,b);
   return
  }
  if(b.classList.contains('retry-sync')){
   const row=g.rows[Number(b.dataset.row)];
   if(e.isTrusted&&!b.disabled&&row?.state==='sent'&&tokenOK(shipBinding(row)))retrySent(row,b.closest('.sync-panel'));
   return
  }
  if(b.classList.contains('recover')){
   if(e.isTrusted&&!b.disabled&&b.closest('.recovery').querySelector('input').checked)recover(g.rows[Number(b.dataset.row)].spxRecovery);
   return
  }
  if(b.classList.contains('sent-picture'))return sentPhoto(g.rows[Number(b.dataset.row)]);
  if(b.classList.contains('reselect')){selected.clear();selection();return queue()}
  if(b.classList.contains('preview'))return preview(g);
  if(b.classList.contains('resume')){
   const row=g.rows[Number(b.dataset.row)];
   if(!e.isTrusted||!canResume(row))return;
   if(!b.closest('.details')){history=null;selected.clear();open=g.id;render()}
   return preview(g,row)
  }
  stopWatch();selected.clear();
  open=open===g.id?null:g.id;history=null;
  if(b.classList.contains('pack'))for(const r of g.ready)if(r.kind==='ship')selected.add(r.id);
  render();schedule();
  const toggle=find('article[data-index="'+index+'"] .toggle');
  toggle.focus({preventScroll:true});toggle.scrollIntoView({block:'nearest'});
  if(selected.size&&g.ready.every(r=>r.kind==='ship'))preview(g)
 };
 async function printLabel(binding,b){
  if(pending||disposed||b.disabled||!tokenOK(binding))return;
  const status=b.nextElementSibling;
  status.textContent='Đang lấy phiếu từ SPX…';busy(true);
  try{
   const result=await call('directSPX',{action:'label',confirm:'label',binding});
   if(disposed||!status.isConnected)return;
   const href=labelLink(result.labelUrl);
   if(!href)throw Error('spx_label');
   const link=document.createElement('a');
   link.href=href;link.target='_blank';link.rel='noreferrer noopener';link.referrerPolicy='no-referrer';
   link.textContent='Mở phiếu SPX để in';status.replaceChildren(link);
   link.click()
  }catch(e){if(!disposed&&status.isConnected)error(e,status)}
  finally{busy(false)}
 }
 async function retrySent(row,panel){
  const progress=row.direct?.sync||row.sync;
  if(!(progress?.pending||progress?.review)||pending)return;
  const note=panel.querySelector('.sync-status'),binding=shipBinding(row);
  busy(true);note.textContent='Đang gửi lại mã cho Sapo…';
  try{
   const res=row.direct?await call('directSPX',{action:'sync',confirm:'sync',binding}):
    await call('syncSapo',{confirm:'syncSapo',binding,tracking:row.tracking});
   if(disposed)return;
   if(res.saved!==true||res.tracking!==row.tracking||!res.sync)throw Error('sync_unknown');
   for(const current of data.values())if(shipBinding(current)===binding)(current.direct||current).sync=res.sync;
   render();show('Sapo đã đồng bộ '+res.sync.synced+'/'+res.sync.total+' đơn cho mã '+res.tracking+'.',res.sync.total===res.sync.synced?'good':'warn')
  }catch(e){error(e,note)}
  finally{busy(false)}
 }
 async function recover({ids,binding}){
  const note=find('.details .error');
  busy(true);note.textContent='Đang kiểm tra lại đơn…';
  try{
   const result=await call('spxTicket',{action:'reset',confirm:'reset',ids,binding});
   if(result.saved!==true)throw Error('service')
  }catch(e){error(e,note);note.scrollIntoView({block:'nearest'});return}
  finally{busy(false)}
  if(!disposed)await queue(1,'Đã mở lại quyền tạo vận đơn cho kiện này.')
 }
 async function sentPhoto(row){
  if(pending||row?.state!=='sent'||!tokenOK(row.parcelBinding))return;
  const note=find('.details .error');
  busy(true);note.textContent='Đang tải ảnh kiện…';
  try{
   const result=await call('parcelPhoto',{binding:row.parcelBinding});
   if(!photoOK(result.photo)||!tokenOK(result.revision))throw Error('photo');
   note.textContent='';enlarge('data:image/jpeg;base64,'+result.photo,'Ảnh kiện · '+(row.tracking||orderNumbers(row).join(', ')))
  }catch(e){error(e,note);note.scrollIntoView({block:'nearest'})}
  finally{busy(false)}
 }
 async function preview(g,resume=null){
  const picked=g.ready.filter(r=>selected.has(r.id));
  if(pending||(!resume&&(!picked.length||picked.length!==selected.size)))return;
  const ids=resume?[...resume.resumeIds]:[...new Set(picked.map(shipKey))];
  const note=find('.details .error');
  if(!resume&&liveQueue&&!manualStack){error(Error('manual_stack_required'),note);note.scrollIntoView({block:'nearest'});return}
  if(ids.length>40){note.textContent='Mỗi kiện chọn tối đa 40 đơn. Hãy bỏ bớt đơn để tiếp tục.';note.scrollIntoView({block:'nearest'});return}
  busy(true);note.textContent='Đang kiểm tra hàng, thanh toán và địa chỉ…';
  note.scrollIntoView({block:'nearest'});
  try{
   const result=await call('preview',{ids,...(resume?{binding:resume.binding}:{manualStack:true})});
   if((!result.recipient&&result.stackOnly!==true)||!result.binding||!Array.isArray(result.lines)||!Array.isArray(result.orders))throw Error('service');
   if(!resume){
    const expected=new Set(picked.flatMap(orderNumbers));
    if(result.orders.length!==expected.size||result.orders.some(n=>!expected.delete(n))||
       qty(result.lines)!==picked.reduce((n,r)=>n+qty(r.lines),0))throw Error('changed')
   }
   if(resume&&((result.binding!==resume.binding&&result.resumeToken!==resume.binding)||(resume.tracking&&resume.tracking!==result.tracking)))throw Error('changed');
   if((!resume&&picked.every(heldStack)&&result.stackOnly!==true)||(result.cod!==undefined&&result.cod!==0))throw Error('changed');
   note.textContent='';
   prepared={...result,ids,customer:g.id};
   showPackage()
  }catch(e){
   error(e,note);
   if(e.message==='reselect_stack')note.insertAdjacentHTML('beforeend',' <button type="button" class="reselect">Chọn lại</button>');
   note.scrollIntoView({block:'nearest'})
  }finally{busy(false)}
 }
 function parcelCamera(validate){
  const panel=find('#parcel-camera');
  let draft='',saved='',revision=tokenOK(prepared.parcelPhoto)?prepared.parcelPhoto:'';
  const plan=prepared;
  const alive=()=>!disposed&&prepared===plan&&panel.isConnected;
  panel.innerHTML='<div class="spread"><h3>Ảnh kiện hàng</h3><small id="photo-state"></small></div>'+
   '<p>Ảnh nội bộ, lưu 30 ngày sau bàn giao. Chụp kiện trước khi dán phiếu để tránh lộ địa chỉ.</p>'+
   '<div class="photo-bar"><button type="button" id="view-parcel" hidden>'+icon('picture')+' Xem ảnh kiện</button>'+
   '<button type="button" id="shoot-parcel">'+icon('camera')+' Chụp kiện</button>'+
   '<button type="button" id="pick-parcel">'+icon('picture')+' Chọn ảnh</button></div>'+
   '<input type="file" hidden id="parcel-capture" capture="environment" accept="image/*" aria-label="Camera chụp kiện">'+
   '<input type="file" hidden id="parcel-file" accept="image/jpeg,image/png,image/webp,image/heic,image/heif,image/avif" aria-label="Chọn ảnh kiện">'+
   '<button type="button" id="parcel-thumb" hidden aria-label="Phóng to ảnh kiện"><img alt="Ảnh kiện"><span>Phóng to</span></button>'+
   '<div id="photo-draft" hidden><label class="check" id="replace-photo" hidden><input type="checkbox">Tôi đồng ý thay ảnh đã lưu bằng ảnh mới.</label>'+
   '<div class="photo-bar"><button type="button" id="save-parcel" class="primary"></button><button type="button" id="discard-photo">Bỏ ảnh vừa chọn</button></div></div>'+
   '<p role="status" id="photo-status"></p>';
  const state=find('#photo-state'),notice=find('#photo-status'),thumb=find('#parcel-thumb'),img=thumb.querySelector('img'),
   save=find('#save-parcel'),replace=find('#replace-photo input'),view=find('#view-parcel');
  function renderPhoto(){
   const image=draft||saved;
   if(image)img.src='data:image/jpeg;base64,'+image;else img.removeAttribute('src');
   thumb.hidden=!image;view.hidden=!revision||!!image;
   state.textContent=draft?'Chưa lưu':revision?'Đã lưu':'Không bắt buộc';
   state.className=draft?'draft':revision?'saved':'';
   find('#photo-draft').hidden=!draft;
   find('#replace-photo').hidden=!revision;
   replace.checked=false;save.disabled=!!revision;
   save.textContent=revision?'Thay ảnh đã lưu':'Lưu ảnh kiện';
   validate()
  }
  function message(text='',bad=false){
   notice.className=bad?'warn':'';notice.textContent=text
  }
  async function task(description,fn){
   if(pending||!alive())return;
   busy(true);message(description);
   try{await fn()}
   catch(e){
    if(!alive())return;
    if(['forbidden','session'].includes(e.message)){error(e);return}
    if(e.message==='expired'){clear();error(e);return}
    message(reason(e),true);notice.scrollIntoView({block:'nearest'})
   }finally{busy(false)}
  }
  for(const [button,source] of [['#shoot-parcel','#parcel-capture'],['#pick-parcel','#parcel-file']]){
   const input=find(source);
   find(button).onclick=()=>input.click();
   input.onchange=()=>{
    const file=input.files[0];input.value='';
    if(file)task('Đang xử lý ảnh…',async()=>{
     const encoded=await jpeg(file);if(!alive())return;
     draft=encoded;renderPhoto();message('Kiểm tra đúng kiện và không lộ thông tin riêng trước khi lưu.');
     find('#photo-draft').scrollIntoView({block:'nearest'})
    })
   }
  }
  thumb.onclick=()=>{if(!pending&&alive()&&(draft||saved))enlarge(img.src,'Ảnh kiện · '+plan.orders.join(', '))};
  view.onclick=()=>task('Đang tải ảnh…',async()=>{
   const result=await call('parcelPhoto',{binding:plan.binding});if(!alive())return;
   if(!photoOK(result.photo)||!tokenOK(result.revision))throw Error('photo');
   saved=result.photo;revision=plan.parcelPhoto=result.revision;renderPhoto();message('');
   enlarge(img.src,'Ảnh kiện · '+plan.orders.join(', '))
  });
  replace.onchange=()=>{save.disabled=!!revision&&!replace.checked};
  find('#discard-photo').onclick=()=>{draft='';renderPhoto();message('')};
  save.onclick=()=>{
   if(!draft||save.disabled||(revision&&!replace.checked))return;
   task('Đang lưu ảnh…',async()=>{
    const result=await call('saveParcelPhoto',{binding:plan.binding,revision,photo:draft,confirm:'saveParcelPhoto'});
    if(!alive())return;
    if(result.saved!==true||!tokenOK(result.revision))throw Error('service');
    saved=draft;draft='';revision=plan.parcelPhoto=result.revision;renderPhoto();
    message('Ảnh đã gắn với phiếu soạn này.')
   })
  };
  renderPhoto()
 }
 // All rate lookups and bookings use the SCM API. Never send customer fields to the extension.
 function directForm(plan,{live,allowed,validate,setLock,disableLegacy}){
  const d=plan.direct,area=areaFor(d),panel=find('#directPane'),note=panel.querySelector('.direct-note');
  const base={ids:plan.ids,binding:plan.binding,...(plan.stackOnly?{confirmStack:true}:{})};
  const post=(action,values={})=>call('directSPX',{action,confirm:action,...base,...values});
  function replace(fresh){
   if(!live())return;
   if(fresh.binding!==plan.binding||!fresh.recipient||!!plan.stackOnly!==!!fresh.stackOnly||
       fresh.cod!==0||!(fresh.direct?.state==='pending'||(fresh.direct?.state==='booked'&&directCode(fresh.tracking))))throw Error('spx_unknown');
   clear();prepared={...fresh,ids:plan.ids};showPackage()
  }
  async function checkResult(){
   if(!live()||pending||find('#photo-draft:not([hidden])'))return;
   busy(true);note.textContent='Đang kiểm tra mã vận đơn…';
   try{
    const latest=await call('preview',{ids:plan.ids,...(liveQueue?{binding:plan.binding}:{})});
    if(!live())return;
    if(latest.binding!==plan.binding)throw Error('changed');
    if(latest.direct?.state!=='pending'){replace(latest);return}
    const result=await call('directSPX',{action:'lookup',confirm:'lookup',ids:plan.ids,binding:plan.binding});
    if(result.saved!==true||!directCode(result.tracking))throw Error('spx_unknown');
    const fresh=await call('preview',{ids:plan.ids,...(liveQueue?{binding:plan.binding}:{})});
    if(fresh.tracking!==result.tracking)throw Error('spx_unknown');
    replace(fresh)
   }catch(e){if(live())error(e,note)}
   finally{busy(false)}
  }
  if(d.state==='pending'){
   find('#checkDirect').onclick=checkResult;
   return {update:draft=>{find('#checkDirect').disabled=draft}}
  }
  if(d.state==='booked'){
   const print=panel.querySelector('.spx-label');
   if(print)print.onclick=e=>{if(e.isTrusted)printLabel(plan.binding,print)};
   const b=panel.querySelector('.retry-sync');
   if(b)b.onclick=async e=>{
    if(!e.isTrusted||e.currentTarget.disabled||pending||!live())return;
    const status=panel.querySelector('.sync-status');
    busy(true);status.textContent='Đang gửi lại mã cho Sapo…';
    try{
     const result=await call('directSPX',{action:'sync',confirm:'sync',binding:plan.binding});
     if(result.saved!==true||result.tracking!==plan.tracking||!result.sync)throw Error('sync_unknown');
     replace({...plan,direct:{...d,sync:result.sync}})
    }catch(e){if(live())error(e,status)}
    finally{busy(false)}
   };
   return {update:draft=>{const retry=panel.querySelector('.retry-sync');if(retry)retry.disabled=draft}}
  }
  const editor=find('#directEditor'),grams=find('#directGrams'),original=[...editor.querySelectorAll('input,textarea')].map(input=>[input,input.value]);
  const giftCheck=find('#giftChecked'),fixed=giftCheck&&giftArea(plan.recipient);
  const copy=find('#directCopy'),reset=find('#directReset'),manual=find('#manualSPX'),code=find('#manualTracking'),
   register=find('#registerCode'),checked=find('#registerCheck'),rate=find('#directQuote'),offers=find('#offers'),
   confirm=find('#directConfirm'),book=find('#directBook'),controls=find('#directControls');
  let quote=null,locked=false;
  const tracking=()=>code.value.trim().toUpperCase();
  const edited=()=>original.some(([input,v])=>input.value!==v);
  const text=id=>find('#'+id).value.trim().replace(/\s+/g,' ');
  function read(){
   const location=fixed?{...fixed,province:fixed.province||text('recvprovince')}:area?Object.fromEntries(areaKeys.map(k=>[k,text('recv'+k)])):null;
   const recipient=giftCheck?plan.recipient:{name:text('recvName'),phone:text('recvPhone'),address:location?joinArea(location):text('recvAddress')};
   const sizes=[0,1,2].map(i=>find('#size'+i));
   return {recipient,grams:grams.valueAsNumber,...(location?{location}:{}),...(fixed&&!fixed.province&&giftCheck.checked?{confirmProvince:true}:{}),
    ...(sizes.some(x=>x.value||x.validity.badInput)?{dimensions:sizes.map(x=>x.valueAsNumber)}:{})}
  }
  function issue(data){
   const {recipient:r,location,dimensions}=data;
   if(giftCheck&&location){
    if(fixed&&!fixed.province&&(!location.province||location.province.includes(',')))return 'Nhập đúng tỉnh hoặc thành phố đã xác minh với khách.';
    if(!fixed&&joinArea(location)!==r.address)return 'Các phần địa chỉ phải khớp với yêu cầu giao hàng của khách.'
   }
   if(!r.name||r.name.length>64||r.address.length<5||r.address.length>600||(location&&(!location.street||location.street.length>256||!location.ward||!location.province||[location.ward,location.district,location.province].some(t=>t.length>64))))return 'Kiểm tra họ tên và địa chỉ nhận hàng.';
   if(!/^(?:0|\+?84)(?:[35789]\d{8}|2\d{9})$/.test(r.phone.replace(/[. ()-]/g,'')))return 'Kiểm tra số điện thoại nhận hàng.';
   if(!gramsOK(data.grams)||data.grams>15000)return 'Nhập cân nặng từ 1 đến 15.000 g.';
   if(dimensions&&!dimensions.every(n=>Number.isInteger(n)&&n>0&&n<=60))return 'Điền đủ dài, rộng, cao bằng số nguyên từ 1 đến 60 cm hoặc để trống cả ba ô.';
   return ''
  }
  function offer(){
   const radio=find('#offersList input:checked');
   return quote&&radio&&quote.values[Number(radio.value)]
  }
  function invalidate(){
   if(!rate)return;
   clearTimeout(quoteExpiry);quote=null;confirm.checked=false;book.disabled=true;
   offers.hidden=true;find('#offersList').replaceChildren()
  }
  function update(draft){
   const blocked=locked||!allowed()||draft;
   const entering=!!tracking();
   reset.hidden=!edited();
   if(giftCheck)copy.disabled=blocked||!giftCheck.checked;
   else find('#directChanged').hidden=!original.slice(0,area?6:3).some(([el,x])=>el.value!==x);
   if(rate){
    rate.disabled=blocked||entering||!!giftCheck&&!giftCheck.checked;
    book.disabled=rate.disabled||!confirm.checked||!offer()
   }
   find('#badCode').hidden=!entering||directCode(tracking());
   register.disabled=blocked||!checked.checked||!directCode(tracking());
   controls.hidden=locked||!!rate&&entering;
   disableLegacy(blocked||entering||edited()||!!quote)
  }
  function choose(){
   confirm.checked=false;
   const o=offer();
   if(!o)return;
   find('#directBase').textContent=money(o.base);
   find('#directDiscount').textContent=money(o.discount);
   find('#directTotal').textContent=money(o.total);
   book.innerHTML=icon('truck')+' Tạo vận đơn SPX · '+money(o.total);
   validate()
  }
  function change(){
   if(locked)return;
   invalidate();note.textContent='';copy.innerHTML=icon('copy')+' Chép thông tin kiện';
   checked.checked=false;validate()
  }
  editor.oninput=e=>{if(giftCheck&&e.target!==giftCheck)giftCheck.checked=false;change()};
  reset.onclick=()=>{for(const [input,value] of original)input.value=value;if(giftCheck)giftCheck.checked=false;change()};
  copy.onclick=async e=>{
   if(!e.isTrusted||!live()||copy.disabled)return;
   const data=read(),r=parcelReceiver(data.recipient,data.location);
   if(issue(data)){note.textContent=issue(data);return}
   const lines=[r.name,r.phone,r.address,data.grams+' g',...(data.dimensions?[data.dimensions.join(' × ')+' cm']:[]),
    'Giá trị hàng '+money(plan.goodsValue),'Thu hộ 0₫'];
   try{await navigator.clipboard.writeText(lines.join('\n'));copy.textContent='Đã chép thông tin kiện'}
   catch{copy.textContent='Chọn và chép thủ công'}
  };
  code.oninput=change;
  checked.onchange=validate;
  manual.ontoggle=()=>{if(!manual.open&&tracking()){manual.open=true;code.focus()}};
  function expireQuote(){
   if(!live()||locked||!quote)return;
   invalidate();note.textContent=errors.spx_quote_expired;validate()
  }
  if(rate){
   confirm.onchange=validate;
   find('#offersList').onchange=choose;
   find('#directPickup').onchange=choose;
   rate.onclick=async e=>{
    if(!e.isTrusted||!live()||pending||rate.disabled||tracking()||!allowed()||locked||panel.hidden)return;
    const data=read();
    invalidate();validate();
    if(issue(data)){note.textContent=issue(data);note.scrollIntoView({block:'nearest'});return}
    note.textContent='Đang hỏi cước SPX…';busy(true);
    try{
     const q=await post('quote',data);
     if(!live()||JSON.stringify(data)!==JSON.stringify(read())||tracking())return;
     const values=directOffer(q),until=q.expires*1000;
     if(until<=Date.now())throw Error('spx_quote_expired');
     if(!Array.isArray(q.pickup)||!q.pickup.length||q.pickup.some(x=>!x||typeof x.id!=='string'||!x.id||typeof x.name!=='string'||!x.name))throw Error('spx_pickup');
     find('#directPickup').replaceChildren(...q.pickup.map(x=>new Option(x.name,x.id)));
     find('#directOrigin').textContent=typeof q.origin==='string'&&q.origin?'Nơi lấy hàng · '+q.origin:'';
     find('#missed').textContent=Number.isInteger(q.unavailable)&&q.unavailable>0?q.unavailable+' mã chưa áp dụng được.':'';
     quote={data,values,until,id:q.quoteId,pickup:q.pickup};
     quoteExpiry=setTimeout(expireQuote,Math.min(1800000,until-Date.now()));
     find('#offersList').innerHTML=values.map((o,i)=>'<label><input type="radio" name="spxOffer" value="'+i+'"'+(i===0?' checked':'')+'><span>'+
      '<b>'+esc(o.id?o.name||o.id:'Không dùng mã')+'</b>'+(i===0&&values.length>1?'<small>Rẻ nhất</small>':'')+'</span><b>'+money(o.total)+'</b></label>').join('');
     find('#quoteDelivery').textContent=[data.recipient.name,data.recipient.phone,parcelReceiver(data.recipient,data.location).address,data.grams+' g'].join(' · ');
     find('#directUntil').textContent='Cước có hiệu lực đến '+new Date(until).toLocaleTimeString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'})+' (giờ Việt Nam).';
     note.textContent='';offers.hidden=false;choose();
     offers.scrollIntoView({block:'nearest'})
    }catch(e){if(live()){error(e,note);note.scrollIntoView({block:'nearest'})}}
    finally{busy(false)}
   };
   book.onclick=e=>{
    if(!e.isTrusted||book.disabled||!confirm.checked||!quote||!offer()||tracking())return;
    if(quote.until<=Date.now()||JSON.stringify(read())!==JSON.stringify(quote.data)){expireQuote();return}
    const o=offer(),pickupId=find('#directPickup').value;
    if(!quote.pickup.some(x=>x.id===pickupId))return;
    commit('book',{...quote.data,quoteId:quote.id,offerId:o.id,total:o.total,pickupId})
   }
  }
  register.onclick=e=>{
   if(!e.isTrusted||register.disabled||!checked.checked||!directCode(tracking()))return;
   // An existing SPX label is already addressed. Never attach unsent draft fields to it.
   const data=!giftCheck&&edited()?read():null;
   if(data&&issue(data)){
    note.textContent=issue(data);note.scrollIntoView({block:'nearest'});return
   }
   commit('register',{tracking:tracking(),...data})
  };
  async function commit(action,data){
   if(!live()||pending||locked||!allowed()||panel.hidden)return;
   locked=true;setLock(true);busy(true);
   note.textContent=action==='book'?'Đang tạo vận đơn SPX…':giftCheck?'Đang lưu mã cho kiện quà…':'Đang ghi mã và đồng bộ với Sapo…';
   note.scrollIntoView({block:'nearest'});
   let saved=null;
   try{
    saved=await post(action,data);
    if(!live())return;
    if(saved.saved!==true||!directCode(saved.tracking)||(action==='register'&&saved.tracking!==data.tracking))throw Error('spx_unknown');
    const latest=await call('preview',{ids:plan.ids,...(liveQueue?{binding:plan.binding}:{})});
    if(latest.tracking!==saved.tracking)throw Error('spx_unknown');
    replace(latest)
   }catch(e){
    if(!live())return;
    if(['forbidden','session'].includes(e.message)){error(e);return}
    if(!saved&&['spx_pickup','spx_rejected','spx_auth','spx_config','spx_invalid','spx_quote_expired','spx_disconnected','spx_voucher_unavailable','ship_address','ship_phone','ship_tracking','confirm_stack','invalid','slow'].includes(e.message)){
     locked=false;setLock(false);change();error(e,note);note.scrollIntoView({block:'nearest'});return
    }
    // An interrupted create is never repeated here, even if sync or refresh also failed.
    invalidate();editor.hidden=manual.hidden=controls.hidden=true;
    // A lost response can hide a successful carrier create. Read the existing pack
    // once. A pending result requires an explicit lookup by merchant reference.
    try{
     const fresh=await call('preview',{ids:plan.ids,...(liveQueue?{binding:plan.binding}:{})});
     if(!live())return;
     if(fresh.direct?.state==='booked'||fresh.direct?.state==='pending'){replace(fresh);return}
    }catch(readError){
     if(!live())return;
     if(['forbidden','session'].includes(readError.message)){error(readError);return}
    }
    const savedCode=saved?.saved===true&&directCode(saved.tracking)?saved.tracking:'';
    note.textContent=savedCode?'Mã đã ghi nhận · '+savedCode+'. Cập nhật để kiểm tra trạng thái đồng bộ. Không tạo thêm vận đơn.':
     (e.message==='duplicate'?errors.duplicate:errors.spx_unknown);
    const check=document.createElement('button');check.innerHTML=icon('refresh')+' Cập nhật kết quả';check.onclick=checkResult;
    note.after(check);check.scrollIntoView({block:'nearest'})
   }finally{busy(false)}
  }
  return {update,change,entering:()=>!!tracking(),recipient:()=>{
   const data=read();
   return data.confirmProvince?parcelReceiver(data.recipient,data.location):data.recipient
  }}
 }
 function showPackage(stayOnSapo=false){
  const plan=prepared;
  const {recipient:r,orders,lines,sapoUrl,anchor,anchorId,extraCount,includedStack,tracking:existing,carrier:company,
   stackOnly,spxPending,goodsValue,shippingPaid,weightGrams}=plan;
  const live=()=>!disposed&&prepared===plan;
  const sapoCount=plan.sapoOrderCount??orders.length;
  const giftOnly=plan.giftCount>0&&sapoCount===0;
  const paidGift=giftOnly&&plan.giftOnlyPaid===true;
  const giftSapo=paidGift&&plan.giftSapo===true&&!!r&&goodsValue===0&&plan.cod===0;
  const parcelSummary=(sapoCount?sapoCount+' đơn':'')+(plan.giftCount?(sapoCount?' · ':'')+plan.giftCount+' quà':'');
  const lineOrders=orders.length>1&&Array.isArray(plan.lineOrders)&&plan.lineOrders.length===lines.length&&
   plan.lineOrders.every(n=>typeof n==='string'&&orders.includes(n))?plan.lineOrders:null;
  const d=plan.direct;
  const direct=!!r&&plan.cod===0&&d&&(!giftOnly||paidGift)&&(
   (d.state==='draft'&&d.reason!=='unsupported'&&!existing&&!spxPending&&amountOK(goodsValue))||
   (d.state==='pending'&&!existing)||(d.state==='booked'&&directCode(existing)));
  const isDraft=direct&&d.state==='draft',isPending=direct&&d.state==='pending';
  const fallback=(!direct||isDraft)&&!isPending;
  const newGift=giftSapo&&fallback&&!existing&&!spxPending&&!anchorId;
  const fixed=newGift?giftArea(r):null;
  let link=(!giftOnly||giftSapo)&&fallback&&!existing&&!spxPending&&r?sapoOrderLink(sapoUrl,anchorId,!giftOnly):'';
  const printUrl=!direct&&existing&&/^[1-9][0-9]{0,18}$/.test(anchorId)?'https://scmgroup.mysapo.net/admin/orders/'+anchorId:'';
  const canQuote=giftSapo?newGift||!!link&&plan.sapoEligible===true:
   !!link&&link.endsWith('/'+anchorId)&&(plan.sapoEligible===true||(plan.sapoEligible===undefined&&plan.ids.includes('o'+anchorId)))&&plan.cod===0&&amountOK(goodsValue)&&goodsValue>0;
  const preferSapo=canQuote&&isDraft&&(giftSapo||stayOnSapo||!d.enabled);
  const split=!!(direct||canQuote||printUrl||spxPending||paidGift&&r);
  const problem=giftOnly?'Chờ khách yêu cầu giao hàng hoặc gộp quà với đơn của khách.':plan.addressIssue==='different_address'?'Các đơn có thông tin giao hàng khác nhau.':plan.addressIssue==='ship_phone'?'Số điện thoại chưa hợp lệ.':'Thiếu địa chỉ nhận hàng hợp lệ.';
  const delivery=paidGift&&r?parcelReceiver(r,d?.location):r;
  const destination=delivery?receiverText(delivery):
   '<b>Chỉ soạn hàng</b><p>'+problem+(giftOnly?'':' Xác nhận lại với khách và cập nhật thông tin trước khi giao.')+'</p>';
  const trackingCheck='<button id="checkTracking">'+icon('refresh')+' Lấy mã vận đơn từ Sapo</button><p id="lookup" role="status"></p>';
  const addressCheck=stackOnly&&r?'<label class="check"><input type="checkbox" id="confirmStack">Khách đã đồng ý gửi các món Keep Stack đến địa chỉ trên.</label>':'';
  const prices='<div class="prices"><div>Giá trị hàng<b>'+money(goodsValue)+'</b></div><div>Phí ship khách đã trả<b>'+money(shippingPaid)+'</b></div><div>Thu hộ (COD)<b>0₫</b></div></div>';
  const optIn=!direct&&plan.canSyncSapo===true&&directCode(existing)&&!plan.sync&&tokenOK(plan.binding);
  const syncMarkup=!direct&&existing?'<div id="sapoSync">'+(optIn?
    '<section class="sync-panel"><strong>Đồng bộ mã cho '+sapoCount+' đơn</strong>'+
    '<label class="check"><input id="syncCheck" type="checkbox">Tôi đã đối chiếu toàn bộ kiện. Sapo có thể chuyển các đơn kèm theo sang trạng thái đã giao hàng khi nhận mã.</label>'+
    '<button type="button" class="retry-sync" disabled>'+icon('refresh')+' Đồng bộ mã có sẵn với Sapo</button><p class="sync-status" role="status"></p></section>':
    syncPanel(plan.sync))+'</div>':'';
  const sizes=['Dài','Rộng','Cao'].map((label,i)=>'<label>'+label+' (cm)<input type="number" id="sapoSize'+i+'" min="1" max="60" step="1" inputmode="numeric" autocomplete="off"></label>').join('');
  const confirmSync=giftSapo?(newGift?'Tôi đồng ý tạo một đơn quà 0₫ trên Sapo để lấy cước.':'Dùng đúng đơn quà 0₫ trên Sapo.'):
   'Nếu tạo vận đơn, đồng bộ cùng mã cho '+sapoCount+' đơn trên Sapo.';
  const booking=existing?
   '<section class="booked bundled"><b>Vận đơn '+trackingHTML(plan)+'</b><p>Đối chiếu mã trên kiện trước khi bàn giao cho hãng.</p>'+
   (printUrl?'<button id="printLabel" class="primary" hidden>'+icon('print')+' In phiếu giao hàng</button><a class="order-link" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" href="'+esc(printUrl)+'">Mở đơn trên Sapo để in '+icon('external')+'</a><p id="printStatus" role="status"></p>':'')+'</section>'+syncMarkup:
   spxPending?'<p class="lease">'+errors.spx_pending+'</p>'+trackingCheck+
    (plan.canResetSPX===true?'<section id="resetSPX"><label class="check"><input id="resetCheck" type="checkbox">Tôi đã kiểm tra Sapo và SPX, chưa có vận đơn.</label><button id="resetBooking" disabled>Cho phép tạo lại vận đơn</button></section>':''):
   giftOnly&&!giftSapo?'<p>Đối chiếu vận đơn của hãng khác với đúng kiện quà này trước khi bàn giao.</p>':
   giftSapo&&!canQuote?'<p>'+errors.gift_order_review+'</p>'+(link?'<a class="action" href="'+esc(link)+'" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">Kiểm tra địa chỉ trên Sapo '+icon('external')+'</a>':'')+trackingCheck:
   !link&&!newGift?'<p>Kiện chỉ lấy một phần đơn gốc. Hãy dùng vận đơn riêng cho đúng các món trên phiếu.</p>':
   '<section id="spxRates"><div class="spread"><h3>'+icon('truck')+' Tạo vận đơn</h3><span id="helperBadge" class="pill held" hidden></span></div>'+
   '<div class="rate-inputs"><div id="spx-channel"><b>SPX trực tiếp qua Sapo'+(anchor?' · '+esc(anchor):'')+'</b><small>Shop trả cước · Thu hộ 0₫</small></div>'+
   '<label>Cân cả bì (g)<input type="number" id="grams" inputmode="numeric" min="1" max="'+(giftSapo?15000:50000)+'" step="1" placeholder="Nhập gam" autocomplete="off" value="'+(gramsOK(weightGrams)?weightGrams:'')+'"></label></div>'+
   (canQuote?'<div id="integrated"'+(giftSapo?'':' hidden')+'><small id="spx-advice">'+(gramsOK(weightGrams)||giftSapo?'Cân lại cả kiện sau khi đóng gói.':'Thiếu cân nặng. Hãy cân cả kiện sau khi đóng gói.')+'</small>'+
    '<details id="sapoDimensions"'+(giftSapo?'':' hidden')+'><summary>Kích thước kiện (nếu cần)</summary><div class="location-fields">'+sizes+'</div></details>'+
    '<small id="sizeWarning" hidden>Điền đủ ba kích thước bằng số nguyên từ 1 đến 60 cm hoặc để trống cả ba ô.</small>'+
    '<label class="check"><input type="checkbox" id="verified">Tôi đã kiểm tra người nhận, địa chỉ, cân nặng cả bì và thu hộ 0₫. '+confirmSync+'</label>'+
    '<button id="quote" disabled>'+icon('search')+' Xem cước và tự áp mã tốt nhất</button>'+
    '<div id="quoteReview" hidden><div class="prices"><div>Cước gốc<b id="base"></b></div><div>Giảm giá<b id="discount"></b></div><div>SCM trả SPX<b id="totalRate"></b></div></div>'+
    '<p id="voucher"></p><details id="otherOffers" hidden><summary></summary><ul></ul></details><div id="serviceInfo"></div>'+
    '<small>Báo giá tối đa 3 phút. '+(giftSapo?'':'Sapo có thể gửi email và ghi nhận các đơn đã giao hàng ngay khi đồng bộ mã. ')+'Chỉ xác nhận bàn giao tại SCM sau khi giao đủ hàng cho hãng.</small><button class="primary" id="book" disabled></button></div>'+
    '<button id="manualSwitch">Thao tác thủ công trên Sapo</button></div>'+
    '<div id="installSPX"><strong>Cài Trợ lý SPX 2.1 để làm việc tại đây</strong><p>Mở bằng Chrome hoặc Edge trên máy tính. Đăng nhập Sapo cùng hồ sơ trình duyệt, rồi tải lại SCM.</p>'+
    '<a href="https://scm-ai-manager.onrender.com/scm/auction/shipping-helper.zip" target="_blank" rel="noopener noreferrer">Tải tiện ích ↓</a> <button type="button" id="helpSPX">Cách cài đặt</button></div>':'')+
   '<p role="status" id="quoteStatus"></p><div id="manual"><small>Trên Sapo, kiểm tra địa chỉ, nhập cân nặng cả kiện, đặt thu hộ 0₫ và kiểm tra cước sau giảm. Nếu đã có vận đơn, chỉ lấy lại mã.</small>'+
   '<a class="action" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">'+icon('truck')+' Tạo vận đơn trên Sapo '+icon('external')+'</a></div></section>'+trackingCheck;
  const canFallback=isDraft&&(!!link||paidGift);
  const oldAction=canFallback?'<button id="useSapo" type="button">'+icon('back')+(paidGift&&!giftSapo?' Bàn giao bằng hãng khác':' Tạo qua Sapo')+'</button>':'';
  const backAction=canFallback?'<button id="useDirect" type="button">'+(paidGift&&!giftSapo?'Quay lại SPX Express':d.enabled?'Dùng SPX trực tiếp':'Đã tạo vận đơn ngoài Sapo? Nhập mã SPX')+'</button>':'';
  const addressLabel=canQuote?'Giao theo địa chỉ trên đơn Sapo '+esc(anchor):'Địa chỉ yêu cầu cho kiện này. Kiểm tra lại địa chỉ trên Sapo trước khi tạo vận đơn.';
  const originalAddress=canFallback?'<div class="address" id="sapoRecipient"><small>'+addressLabel+'</small>'+destination+'</div>':'';
  const directMarkup=direct?'<section id="directPane">'+directHTML(plan)+oldAction+'</section>':'';
  const legacyMarkup=r&&fallback?'<div class="dispatch" id="booking"'+(direct&&!preferSapo?' hidden':'')+'>'+booking+backAction+'</div>':'';
  const destinationMarkup='<div class="address">'+(paidGift?'<small>Địa chỉ nhận quà từ Keep Stack</small>':'')+destination+
   (newGift?giftAddressFields(fixed):'')+(r&&!giftSapo?'<button id="copy">'+icon('copy')+' Chép thông tin nhận hàng</button>':'')+'</div>';
  const step=existing?3:spxPending||isPending?2:1;
  const guide='<ol class="route" aria-label="Quy trình giao hàng">'+['Kiểm hàng','Tạo vận đơn','Bàn giao'].map((text,i)=>
   '<li '+(step===i+1?'aria-current="step"':i+1<step?'class="done"':'')+'><span>'+(i+1<step?icon('ok'):i+1)+'</span>'+text+'</li>').join('')+'</ol>';
  dlg.classList.toggle('direct-mode',split);
  dlg.classList.toggle('label-ready',!!existing);
  dlg.innerHTML='<header><h2 id="title">'+(existing?'Bàn giao · '+parcelSummary+' · '+qty(lines)+' món':'Giao hàng · 1 kiện')+'</h2><button id="close" aria-label="Đóng" autofocus>'+icon('close')+'</button></header>'+
   guide+'<div class="pad"><div class="contents-pane"><div class="spread"><h3>'+parcelSummary+' · '+qty(lines)+' món · 1 kiện</h3><button id="print">'+icon('print')+' In phiếu soạn</button></div>'+
   (plan.giftCount&&sapoCount?'<div class="bundled">Cân cả kiện gồm quà. SCM lưu mã vận đơn cho quà và chỉ đồng bộ các đơn bán hàng với Sapo.</div>':'')+
   (extraCount?'<div class="bundled">Đã chọn <b>'+esc(extraCount)+' món Keep Stack</b> · '+esc((includedStack||[]).join(', '))+'</div>':'')+
   '<div class="packing"><b>'+esc(orders.join(', '))+'</b><ul>'+products(lines,true,lineOrders)+'</ul></div>'+
   prices+(isDraft&&!paidGift?originalAddress:destinationMarkup)+(split?'<section id="parcel-camera"></section>':'')+'</div>'+
   '<div class="booking-pane">'+
   (stackOnly&&!existing?'<p class="lease">Soạn Keep Stack khi khách chưa tạo phiếu sẽ không thu phí, tạo vận đơn hay ghi nhận đã gửi.</p>':'')+
   addressCheck+directMarkup+legacyMarkup+
   (liveQueue?'<p class="progress-note" role="status">'+(spxPending||isPending?'Tự kiểm tra mã vận đơn…':reportOf(plan)?.pending?'Đang đối chiếu với Sapo…':'')+'</p>':'')+
   (split?'':'<section id="parcel-camera"></section>')+
   (r&&!isPending&&(!spxPending||existing)?'<section class="dispatch" id="handoff"><h3>Ghi nhận bàn giao tại SCM</h3><p>Chỉ xác nhận khi đã bàn giao cho hãng. Mã vận đơn sẽ áp dụng cho cả kiện.</p>'+
    '<div class="fields"><label>Đơn vị vận chuyển<input id="carrier" '+(existing&&(direct||giftSapo||plan.canSyncSapo||plan.sync)?'readonly ':'')+'value="'+esc(company||(!existing||/^SPX/i.test(existing)?'SPX Express':''))+'" maxlength="60" autocomplete="off"></label>'+
    '<label>Mã vận đơn<input id="tracking" value="'+esc(existing||'')+'" '+(existing?'readonly ':'')+'placeholder="Quét hoặc nhập mã" maxlength="50" autocomplete="off" autocapitalize="characters" spellcheck="false"></label></div>'+
    '<label class="check"><input id="handed" type="checkbox">Tôi đã giao đủ '+qty(lines)+' món trong một kiện cho hãng vận chuyển.</label>'+
    (liveQueue?'<p id="handoffSync"></p>':'')+
    '<button class="primary" id="send" disabled>'+icon('ok')+' Xác nhận đã gửi</button></section>':'')+
   '<p class="error" role="alert"></p></div>'+
   '<div class="release-pane"><p class="lease">'+(existing?'Đã giữ kiện có vận đơn trong 48 giờ.':spxPending||isPending?'Kiện đang chờ xác minh vận đơn.':'Giữ kiện '+Math.max(1,Math.ceil((plan.remaining||900)/60))+' phút. Đóng phiếu vẫn giữ kiện.')+(liveQueue?' Vào '+(existing?'Đang soạn':'Phiếu chưa có mã')+' để mở lại phiếu.':' Chọn lại đúng các đơn để mở phiếu.')+' Nếu đã có mã, không tạo thêm vận đơn.</p>'+
   (existing||spxPending||isPending?'':'<button id="release">Bỏ giữ kiện</button><div id="checkRelease" hidden><p>Chỉ bỏ giữ nếu chưa tạo vận đơn. Các đơn sẽ được mở cho nhân viên khác soạn hàng. Ảnh gắn với phiếu soạn, bỏ giữ kiện sẽ gỡ ảnh.</p><div class="spread"><button id="cancelRelease">Quay lại</button><button id="doRelease">Chưa tạo vận đơn, bỏ giữ</button></div></div>')+
   '</div></div>';
  const carrier=find('#carrier'),tracking=find('#tracking'),handed=find('#handed'),consent=find('#confirmStack');
  const grams=find('#grams'),verified=find('#verified'),action=find('#manual a.action');
  const releaseCheck=find('#checkRelease'),resetCheck=find('#resetCheck'),lookup=find('#lookup');
  let quote=null,submitted=false,manual=false,directUI=null,useNative=!!direct&&!preferSapo,locked=false;
  const useSapo=find('#useSapo'),useDirect=find('#useDirect');
  const giftFields=find('#giftFields'),parts=[...dlg.querySelectorAll('#giftFields input')];
  let helperReady=false,giftStarted=giftSapo&&!!anchorId,giftUncertain=false;
  function giftLocation(){
   const loc={...fixed};
   for(const input of parts)loc[input.name]=input.value.trim().replace(/\s+/g,' ');
   if(!loc.street||!loc.ward||!loc.province||[loc.province,loc.ward,loc.district].some(x=>x.includes(',')))return null;
   if(!fixed&&joinArea(loc)!==r.address)return null;
   return loc
  }
  const nativeActive=()=>isDraft&&useNative;
  const legacyActive=()=>!useNative&&!locked;
  const activeHandoff=()=>!nativeActive()&&!locked&&allowed()&&!submitted&&(!giftSapo||!!existing)&&
    !(canQuote&&!find('#integrated').hidden&&!tracking?.value.trim()&&!handed?.checked);
  const disableLegacy=blocked=>{if(useSapo)useSapo.disabled=blocked};
  const setLock=next=>{locked=next;validate()};
  const allowed=()=>!!r&&(!consent||consent.checked);
  const sizeFields=Array.from(dlg.querySelectorAll('#sapoDimensions input'));
  function dimensions(){
   if(!sizeFields.some(f=>f.value||f.validity.badInput))return null;
   const values=sizeFields.map(f=>f.valueAsNumber);
   return values.length===3&&values.every(n=>Number.isInteger(n)&&n>=1&&n<=60)?values:false
  }
  const inputsReady=()=>legacyActive()&&canQuote&&allowed()&&!manual&&!submitted&&!giftUncertain&&verified.checked&&
    gramsOK(grams.valueAsNumber)&&grams.validity.valid&&dimensions()!==false&&!tracking.value.trim()&&!handed.checked&&
    (!newGift||!!link||!!giftLocation());
  const canRate=()=>inputsReady()&&(!giftSapo||helperReady);
  const hasQuote=()=>quote&&quote.grams===grams.valueAsNumber&&JSON.stringify(quote.dimensions)===JSON.stringify(dimensions());
  function validate(){
   const draft=!!find('#photo-draft:not([hidden])');
   const started=!!tracking?.value.trim()||handed?.checked||submitted||locked||directUI?.entering?.();
   if(r&&fallback)find('#booking').hidden=!allowed()||!legacyActive();
   if(direct){
    find('#directPane').hidden=!useNative;
    if(useDirect){useDirect.hidden=giftStarted;useDirect.disabled=giftStarted||!!started||manual||draft;if(!paidGift)find('#sapoRecipient').hidden=useNative}
    directUI?.update?.(draft)
   }
   if(giftFields){
    giftFields.hidden=useNative;
    find('#giftAddressIssue').hidden=!verified.checked||!!giftLocation()
   }
   if(handed){
    find('#handoff').hidden=!activeHandoff();
    if(liveQueue)find('#handoffSync').textContent=giftOnly?'SCM lưu mã vận đơn trong Stack của khách.':!wholePack(plan)?
     'Kiện chưa đủ điều kiện đồng bộ cả đơn. SCM chỉ lưu bàn giao các món trên phiếu. Kiểm tra thủ công trên Sapo.':
     sendToSapo(plan,tracking.value.trim().toUpperCase(),carrier.value.trim())?
     'Khi xác nhận, SCM lưu mã SPX cho cả kiện và đồng bộ '+sapoCount+' đơn với Sapo.':
     'Chỉ tự đồng bộ Sapo với mã SPX hợp lệ.';
    find('#send').disabled=draft||!activeHandoff()||!handed.checked||carrier.value.trim().length<2||!/^[A-Za-z0-9][A-Za-z0-9-]{3,49}$/.test(tracking.value.trim())
   }
   if(releaseCheck){
    if(started||draft)releaseCheck.hidden=true;
    find('#release').hidden=started||!releaseCheck.hidden;
    find('#release').disabled=find('#doRelease').disabled=draft
   }
   if(lookup)find('#checkTracking').disabled=draft||!allowed();
   const retry=find('#sapoSync .retry-sync');
   if(retry)retry.disabled=draft||!allowed()||!!(find('#syncCheck')&&!find('#syncCheck').checked);
   if(resetCheck)find('#resetBooking').disabled=draft||!resetCheck.checked;
   if(action){
    find('#spxRates').hidden=started||manual;
    if(link&&legacyActive()&&allowed()&&!started&&!draft)action.href=link+'#scm-ship-spx-direct';
    else action.removeAttribute('href');
    if(canQuote){
     find('#sizeWarning').hidden=dimensions()!==false;
     if(giftSapo){
      find('#manualSwitch').disabled=draft||(!link&&!inputsReady());
      find('#spx-advice').textContent=grams.validity.rangeOverflow?'Nhập cân nặng từ 1 đến 15.000 g.':'Cân lại cả kiện sau khi đóng gói.'
     }
     find('#quote').disabled=draft||!canRate();
     find('#book').disabled=draft||!canRate()||!hasQuote()
    }
   }
  }
  find('#close').onclick=clear;
  if(find('#copy'))find('#copy').onclick=async e=>{
   const b=e.currentTarget;
   try{await navigator.clipboard.writeText([delivery.name,delivery.phone,delivery.address].join('\n'));b.textContent='Đã chép'}
   catch{b.textContent='Hãy chọn và chép thủ công'}
  };
  find('#print').onclick=()=>printSlip(nativeActive()?receiverText(directUI.recipient()):
   newGift&&giftStarted&&link?receiverText(parcelReceiver(r,giftLocation())):destination,'<b>'+esc(orders.join(', '))+'</b><ul>'+products(lines,false,lineOrders)+'</ul>');
  if(consent)consent.onchange=()=>{
   if(handed)handed.checked=false;
   if(verified)grams.oninput();
   if(find('#syncCheck'))find('#syncCheck').checked=false;
   directUI?.change?.();validate()
  };
  if(handed){
   for(const input of [carrier,tracking,handed])input.oninput=()=>{
    if(input!==handed)handed.checked=false;
    if(releaseCheck)releaseCheck.hidden=true;
    validate()
   };
   find('#send').onclick=send
  }
  if(releaseCheck){
   find('#release').onclick=()=>{
    if(pending)return;
    releaseCheck.hidden=false;validate();find('#cancelRelease').focus();releaseCheck.scrollIntoView({block:'nearest'})
   };
   find('#cancelRelease').onclick=()=>{releaseCheck.hidden=true;validate();find('#release').focus()};
   find('#doRelease').onclick=release
  }
  if(action){
   grams.oninput=()=>{
    if(verified){
     quote=null;verified.checked=false;find('#quoteReview').hidden=true;find('#quoteStatus').textContent=''
    }
    validate()
   };
   for(const input of [...sizeFields,...parts])input.oninput=grams.oninput;
   action.onclick=e=>{
    if(!allowed()||!action.hasAttribute('href')){e.preventDefault();return}
    manual=true;releaseCheck.hidden=true;
    lookup.textContent='Dùng mã do Sapo cấp. Nếu gặp lỗi sau khi đặt vận chuyển, báo quản lý. Không tạo thêm vận đơn.';
    validate()
   }
  }
  async function refresh(reset=false,retries=0){
   const fresh=await call('preview',{ids:plan.ids,...(liveQueue?{binding:plan.binding}:{})});
   if(!live())return;
   if(fresh.binding!==plan.binding||!fresh.recipient||!!plan.stackOnly!==!!fresh.stackOnly||(fresh.cod!==undefined&&fresh.cod!==0))throw Error('changed');
   // Sapo may still be assigning the code after submission. Retry reads only.
   if((fresh.spxPending||submitted)&&!fresh.tracking&&retries>0){
    lookup.textContent='Đang chờ Sapo cấp mã vận đơn, hệ thống sẽ tự kiểm tra lại…';
    await new Promise(resolve=>setTimeout(resolve,retries>=4?1200:2500));
    if(live())await refresh(false,retries-1);
    return
   }
   if(!fresh.tracking&&!fresh.spxPending&&!reset&&!(giftSapo&&fresh.anchorId&&(!link||!canQuote&&fresh.sapoEligible))){
    lookup.textContent=submitted||spxPending?errors.spx_pending:giftSapo?
     (link?'Chưa có mã trên đơn quà. Nếu đã đặt vận chuyển, hãy kiểm tra lại sau.':'Chưa có đơn quà trên Sapo. Kiểm tra địa chỉ và cân nặng để xem cước.'):
     'Sapo chưa trả về mã. Nếu đã đặt vận chuyển, kiểm tra lại sau hoặc nhập mã bên dưới.';
    return
   }
   clear();prepared={...fresh,ids:plan.ids};showPackage(true);
   if(fresh.tracking)find('dialog .booked')?.scrollIntoView({block:'nearest'})
  }
  async function task(note,message,fn){
   if(pending||!live()||!allowed())return;
   busy(true);note.textContent=message;
   try{await fn()}
   catch(e){
    if(!live())return;
    if(['expired','changed'].includes(e.message)){clear();error(e);return}
    if(e.detail)note.textContent=e.detail;
    else error(e,note);
    if(submitted&&live())lookup.textContent=(e.detail?e.detail+' ':'')+errors.spx_pending
   }finally{busy(false)}
  }
  if(find('#sapoSync')){
   const panel=find('#sapoSync');
   if(find('#syncCheck'))find('#syncCheck').onchange=validate;
   panel.onclick=e=>{
    const retry=e.target.closest('.retry-sync');
    if(!retry||!e.isTrusted||retry.disabled||!tokenOK(plan.binding)||!directCode(existing))return;
    const consent=find('#syncCheck');
    if((consent&&!consent.checked)||(!consent&&!plan.sync))return;
    const note=panel.querySelector('.sync-status');
    task(note,'Đang đối chiếu mã vận đơn với Sapo…',async()=>{
     const res=await call('syncSapo',{confirm:'syncSapo',binding:plan.binding,tracking:existing});
     if(!live())return;
     if(res.saved!==true||res.tracking!==existing||!res.sync?.items?.length)throw Error('sync_unknown');
     plan.sync=res.sync;
     panel.innerHTML=syncPanel(res.sync);validate()
    })
   }
  }
  if(lookup)find('#checkTracking').onclick=()=>task(lookup,'Đang lấy mã từ Sapo…',()=>refresh());
  if(resetCheck){
   resetCheck.onchange=validate;
   find('#resetBooking').onclick=e=>{
    if(!e.isTrusted||!resetCheck.checked||e.currentTarget.disabled)return;
    task(lookup,'Đang kiểm tra lại đơn…',async()=>{
     const res=await call('spxTicket',{action:'reset',confirm:'reset',ids:plan.ids,binding:plan.binding});
     if(res.saved!==true)throw Error('service');
     await refresh(true)
    })
   }
  }
  async function request(action,prepareOnly=false){
   const params={action,confirm:action,ids:plan.ids,binding:plan.binding,
    channel:'direct',grams:grams?.valueAsNumber??null,quoteId:''};
   if(action!=='print'){
    if(dimensions())params.dimensions=dimensions();
    if(stackOnly)params.confirmStack=true
   }
   if(action==='book'){params.quoteId=quote.quoteId;params.total=quote.total;params.syncSapo=!giftSapo}
   const creating=action==='quote'&&newGift&&!link;
   if(giftSapo&&action==='quote'){
    params.confirmGift=true;
    if(creating){
     if(!inputsReady())throw Error('ship_address');
     params.location=giftLocation();
     if(fixed&&!fixed.province)params.confirmProvince=true;
     // After a lost response the server may already have linked a Sapo order.
     // Never open the outside-label route until a fresh preview verifies it.
     giftStarted=true;validate()
    }
   }
   let result;
   try{result=await call('spxTicket',params)}
   catch(err){
    if(creating&&live()&&!['expired','changed','forbidden','session'].includes(err.message)){
     try{
      await refresh(true);
      const note=find('#quoteStatus')||find('#lookup');
      if(note)note.textContent=reason(err)
     }catch(recheck){
      if(live()){
       giftUncertain=true;validate();
       lookup.textContent=errors.gift_order_pending;
       throw recheck
      }
     }
    }
    throw err
   }
   const {ticket}=result;
   if(!live()||typeof ticket!=='string'||!/^[0-9a-f]{64}$/.test(ticket))throw Error('service');
   if(creating){
    link=sapoOrderLink(result.sapoUrl,result.anchorId);
    if(!link)throw Error('gift_order_review');
    for(const input of parts)input.readOnly=true;
    find('#spx-channel b').textContent='SPX trực tiếp qua Sapo · '+(result.anchor||'#'+result.anchorId);
    find('#verified').parentElement.lastChild.textContent='Tôi đã kiểm tra người nhận, địa chỉ, cân nặng cả bì và thu hộ 0₫ trên đơn quà.';
    validate()
   }
   if(prepareOnly)return;
   if(action==='book'){submitted=true;validate();lookup.scrollIntoView({block:'nearest'})}
   return spxRequest(action,ticket)
  }
  function connectLegacy(){
   if(!legacyActive()||(!canQuote&&!printUrl))return;
   const manualOption=find('#manual');
   if(manualOption)manualOption.hidden=true;
   spxRequest('ping').then(helper=>{
    if(!live()||!legacyActive())return;
    if(printUrl)find('#printLabel').hidden=false;
    if(canQuote&&!manual&&!tracking.value.trim()&&!handed.checked){
     helperReady=true;
     find('#integrated').hidden=false;find('#installSPX').hidden=true;
     const badge=find('#helperBadge');
     badge.hidden=false;badge.textContent=helper.dimensions===true?'Trợ lý SPX 2.1':'Trợ lý SPX 2.0 · Có bản 2.1';
     find('#sapoDimensions').hidden=helper.dimensions!==true;
     validate()
    }
   }).catch(()=>{}).finally(()=>{if(manualOption)manualOption.hidden=false})
  }
  if(direct)directUI=directForm(plan,{live,allowed,validate,setLock,disableLegacy});
  if(canFallback){
   useSapo.onclick=()=>{
    if(useSapo.disabled||pending||locked||!allowed())return;
    if(paidGift&&!giftSapo)carrier.value='';
    useNative=false;directUI.change();connectLegacy();useDirect.focus()
   };
   useDirect.onclick=()=>{
    if(useDirect.disabled||pending||submitted||manual)return;
    useNative=true;quote=null;
    if(verified){verified.checked=false;find('#quoteReview').hidden=true}
    validate();useSapo.focus()
   }
  }
  if(!useNative)connectLegacy();
  if(find('#helpSPX'))find('#helpSPX').onclick=()=>{
   const panel=find('#installSPX');
   if(panel.querySelector('ol'))return;
   panel.append(find('#work>.helper ol').cloneNode(true));
   panel.querySelector('button').hidden=true
  };
  if(printUrl)find('#printLabel').onclick=e=>{
   if(e.isTrusted)task(find('#printStatus'),'Đang mở phiếu giao hàng…',async()=>{
    await request('print');
    if(live())find('#printStatus').textContent='Kiểm tra phiếu giao hàng và mã trên cửa sổ in.'
   })
  };
  if(canQuote){
   const review=find('#quoteReview'),note=find('#quoteStatus');
   function expireQuote(){
    if(!live()||!quote||submitted)return;
    quote=null;review.hidden=true;note.textContent='Báo giá đã hết hạn. Hãy lấy lại cước SPX.';validate()
   }
   find('#manualSwitch').onclick=e=>{
    if(!e.isTrusted||e.currentTarget.disabled)return;
    const openManual=()=>{
     find('#integrated').hidden=true;
     find('#installSPX').hidden=true;
     quote=null;review.hidden=true;verified.checked=false;note.textContent='';validate()
    };
    if(newGift&&!link){
     task(note,'Đang chuẩn bị đơn quà trên Sapo…',async()=>{
      await request('quote',true);
      if(live())openManual()
     })
    }else openManual()
   };
   verified.onchange=()=>{quote=null;review.hidden=true;validate()};
   find('#quote').onclick=e=>{
    if(!e.isTrusted||e.currentTarget.disabled||!canRate())return;
    quote=null;review.hidden=true;validate();
    const weight=grams.valueAsNumber,measurements=dimensions();
    task(note,'Đang lấy cước và so sánh mã giảm giá SPX…',async()=>{
     const result=await request('quote');
     if(!live())return;
     if(!validQuote(result)||!canRate()||weight!==grams.valueAsNumber||
        JSON.stringify(measurements)!==JSON.stringify(dimensions())||
        (measurements&&result.dimensions!==measurements.join(' × ')+' cm'))throw Error('spx_quote');
     const alternatives=sapoOffers(result);
     quote={grams:weight,dimensions:measurements,quoteId:result.quoteId,total:result.total,until:Date.now()+180000};
     clearTimeout(quoteExpiry);quoteExpiry=setTimeout(expireQuote,180000);
     find('#base').textContent=money(result.base);
     find('#discount').textContent=money(result.discount);
     find('#totalRate').textContent=money(result.total);
     find('#voucher').textContent=result.voucher?(result.offers?'Đã áp mã tốt nhất · ':'Mã giảm giá · ')+result.voucher:'Không áp dụng mã giảm giá';
     const other=find('#otherOffers');
     other.hidden=!alternatives.length;other.open=false;
     other.querySelector('summary').textContent=alternatives.length+' mã khác · Cước dự kiến';
     other.querySelector('ul').innerHTML=alternatives.map(o=>'<li><span>'+esc(o.code)+'</span><b>'+money(o.total)+'</b></li>').join('');
     const info=find('#serviceInfo');
     info.replaceChildren();
     for(const [label,value] of [['Nơi lấy hàng',result.pickup],['Kích thước kiện',result.dimensions],
      ['Giá trị khai báo',amountOK(result.insured)?money(result.insured):''],
      ['Email trên Sapo',typeof result.email==='boolean'?(result.email?'Bật':'Tắt'):'']]){
      if(typeof value!=='string'||!value.trim())continue;
      const line=document.createElement('p');
      line.textContent=label+' · '+value.trim().slice(0,350);info.append(line)
     }
     find('#book').textContent='Xác nhận tạo vận đơn · '+money(result.total);
     note.textContent='';review.hidden=false;validate();review.scrollIntoView({block:'nearest'})
    })
   };
   find('#book').onclick=e=>{
    if(!e.isTrusted||e.currentTarget.disabled||!canRate()||!hasQuote())return;
    if(Date.now()>=quote.until){expireQuote();return}
    task(lookup,'Đang tạo vận đơn SPX. Vui lòng giữ nguyên cửa sổ…',async()=>{
     try{await request('book')}
     catch(e){
      if(!live())return;
      if(!e.cancelled){
       // Lost browser response: ask the server for this package only, never submit twice.
       if(submitted){await refresh(false,4);return}
       throw e
      }
      // Only permit a new quote after the operator cancelled before submission
      // and a fresh server read shows neither a booking nor an attempt lock.
      const weight=grams.value,measurements=dimensions();
      await refresh(true);
      if(find('#quoteStatus')){
       find('#grams').value=weight;
       if(measurements){
        measurements.forEach((v,i)=>find('#sapoSize'+i).value=v);
        find('#sapoDimensions').open=true
       }
       find('#quoteStatus').textContent=e.detail||'Đã dừng trước khi tạo vận đơn. Kiểm tra lại và lấy báo giá mới.';
       find('#quoteStatus').scrollIntoView({block:'nearest'})
      }
      return
     }
     if(live())await refresh(false,4)
    })
   }
  }
  if(split){
   const side=document.createElement('div'),contents=find('.contents-pane');
   side.className='packing-pane';contents.before(side);side.append(contents,find('.release-pane'))
  }
  // The signed status request cannot create a booking or acknowledge handoff.
  // Update only the sync panel. In particular, retain unsaved photo, tracking,
  // handoff and address inputs while delayed Sapo responses are arriving.
  if(liveQueue&&tokenOK(plan.binding)){
   const waiting=()=>spxPending||isPending||submitted;
   const currentSync=()=>d?.sync||plan.sync;
   const follow=async(quiet,current)=>{
    if(!live()||!current()||(!waiting()&&!currentSync()?.pending))return;
    const stage=await call('progress',{binding:plan.binding},quiet);
    if(!current()||!live()||stage.binding!==plan.binding||find('.large-photo')||find('#photo-draft:not([hidden])'))return;
    if(stage.sent){
     clear();show('Kiện này đã được bàn giao. Đang cập nhật danh sách…');schedule(80);return
    }
    const msg=find('.progress-note');
    if(stage.tracking&&existing&&stage.tracking!==existing){
     inProgress=null;if(msg)msg.textContent='Mã vận đơn đã thay đổi. Đóng phiếu và kiểm tra lại.';return
    }
    if(stage.tracking&&!existing&&waiting()){
     if(tracking?.value.trim()||handed?.checked||resetCheck?.checked)return;
     const fresh=await call('preview',{ids:plan.ids,...(liveQueue?{binding:plan.binding}:{})},quiet);
     if(!current()||!live()||fresh.binding!==plan.binding||fresh.tracking!==stage.tracking||
        !fresh.recipient||!!plan.stackOnly!==!!fresh.stackOnly||fresh.cod!==0||tracking?.value.trim()||
        handed?.checked||resetCheck?.checked||find('.large-photo')||find('#photo-draft:not([hidden])'))return;
     clear();prepared={...fresh,ids:plan.ids};showPackage(true);schedule();return
    }
    if(!existing||stage.tracking!==existing||!stage.sync?.items?.length)return;
    const sync=stage.sync,old=currentSync();
    if(!old||sync.total!==old.total||sync.synced<old.synced)return;
    if(JSON.stringify(old)!==JSON.stringify(sync)){
     const panel=dlg.querySelector('.sync-panel');
     if(!panel)return;
     const click=panel.querySelector('.retry-sync')?.onclick;
     if(d?.sync)d.sync=sync;else plan.sync=sync;
     panel.outerHTML=syncPanel(sync);
     const retry=dlg.querySelector('.retry-sync');if(click&&retry)retry.onclick=click;
     validate()
    }
    if(msg)msg.textContent=sync.pending?'Đang đối chiếu với Sapo…':sync.review?'Có đơn cần kiểm tra trên Sapo.':'Đã đồng bộ đủ '+sync.total+' đơn.';
   };
   inProgress=follow;
   inProgress.needed=()=>waiting()||currentSync()?.pending;
  }
  parcelCamera(validate);
  dlg.showModal();dlg.scrollTop=0;
  function hideStale(){
   if(pending){expire=setTimeout(hideStale,3000);return}
   clear();show(reason(Error('expired')),'warn');status.scrollIntoView({block:'center'})
  }
  expire=setTimeout(hideStale,Math.min(900,plan.remaining||900)*1000)
 }
 function printSlip(destination,packing){
  // Print the selected parcel only, never nearby customers or the rest of the shop.
  cleanupPrint?.();
  const frame=document.createElement('iframe');
  frame.setAttribute('title','Phiếu soạn hàng');
  frame.style.cssText='position:fixed;left:-9999px;top:0;height:1px;width:1px;border:none';
  root.append(frame);
  const w=frame.contentWindow,d=w.document;
  const style=d.createElement('style');
  style.textContent='body{font:14px/1.45 Arial,sans-serif;overflow-wrap:anywhere}li{break-inside:avoid;margin:10px 0}ul{list-style:"□  ";padding-left:18px}h1{font-size:19px}';
  d.head.append(style);d.title='SCM • Phiếu soạn hàng';
  d.body.innerHTML='<h1>SCM Hobby Store · Phiếu soạn hàng nội bộ</h1>'+destination+'<hr>'+packing+'<hr><b>1 kiện · '+qty(prepared.lines)+' món · Thu hộ 0đ</b>';
  const remove=()=>frame.remove();
  cleanupPrint=remove;w.onafterprint=remove;
  try{w.print()}catch{remove();find('dialog .error').textContent='Trình duyệt không hỗ trợ in phiếu.'}
 }
 async function release(){
  if(!prepared||pending||prepared.tracking||prepared.spxPending||find('#doRelease')?.disabled||find('#manualTracking')?.value.trim()||find('#tracking')?.value.trim()||find('#handed')?.checked)return;
  const {binding,ids}=prepared;
  busy(true);
  let released=false;
  try{
   const result=await call('release',{confirm:'release',binding,ids});
   if(result.saved!==true)throw Error('service');
   released=true;clear()
  }catch(e){
   if(!disposed){clear();error(e);status.scrollIntoView({block:'center'})}
  }finally{busy(false)}
  if(released&&!disposed){await queue(1,'Đã bỏ giữ kiện.');status.scrollIntoView({block:'center'})}
 }
 async function send(){
  if(!prepared||pending||find('#send').disabled||!find('#handed').checked||(prepared.stackOnly&&!find('#confirmStack')?.checked))return;
  const {binding,ids}=prepared;
  const carrier=find('#carrier').value.trim(),tracking=find('#tracking').value.trim();
  const note=find('dialog .error');
  busy(true);note.textContent='Đang ghi nhận vận đơn…';
  let notice='';
  try{
   const result=await call('send',{confirm:'send',binding,ids,carrier,tracking,...(prepared.stackOnly?{confirmStack:true}:{}),
    ...(liveQueue&&sendToSapo(prepared,tracking.toUpperCase(),carrier)?{syncSapo:true}:{})});
   if(result.saved!==true)throw Error('service');
   notice={tracking:result.tracking||tracking,carrier,count:prepared.orders.length,sync:result.sync||prepared.direct?.sync||prepared.sync};
   clear()
  }catch(e){
   if(!disposed){
    if(['ship_tracking','wrong_tracking','invalid','confirm_stack'].includes(e.message)){
     error(e,note);find('#handed').checked=false;find('#send').disabled=true
    }else{
     clear();error(e);
     if(!Object.hasOwn(errors,e.message)||e.message==='service')
      show('Chưa rõ kết quả ghi nhận. Hãy cập nhật và tìm mã '+tracking+' trước khi thử lại. Không tạo thêm vận đơn.','warn');
     status.scrollIntoView({block:'center'})
    }
   }
  }finally{busy(false)}
  if(notice&&!disposed){
   await queue(1,'Đã ghi nhận vận đơn '+notice.tracking+' cho '+notice.count+' đơn tại SCM.');
   if(!disposed&&status.className==='good')displayNotice(notice);
   status.scrollIntoView({block:'center'})
  }
 }
 function displayNotice(notice){
  noticeFor=notice;
  const sync=notice.sync,suffix=sync&&amountOK(sync.total)&&amountOK(sync.synced)&&sync.total>0?
   ' Sapo đã đồng bộ '+sync.synced+'/'+sync.total+' đơn.'+(sync.synced<sync.total?' Xem các đơn còn lại ở mục Chưa đồng bộ.':''):'';
  status.innerHTML='Đã ghi nhận vận đơn '+trackingHTML(notice)+' cho '+esc(notice.count)+' đơn tại SCM.'+esc(suffix);
  status.className=sync?.review?'warn':'good'
 }
 await queue()
}
