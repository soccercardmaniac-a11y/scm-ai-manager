// Owner dashboard. Nothing in the URL authorizes a request or retrieves a result.
import {preparePhotos,localPhotos} from './card-crop.js?v=1';
const titles={
 single_priced:'Tạo thẻ lẻ SCM kèm giá bán',
 single_drafts:'Nhập thẻ lẻ vào kho ẩn',
 health:'Tình trạng hệ thống',sales:'Doanh thu bán hàng',orders:'Đơn hàng',payments:'Đối soát thanh toán',shipping:'Giao hàng',stack:'Keep Stack',
 auctions:'Phiên đấu giá',products:'Sản phẩm và tồn kho',team:'Nhân viên và đối tác',partner_tasks:'Việc cần xử lý',partner_balance:'Đối soát đối tác',
 draft_batch:'Tạo bản nháp',auction_batch:'Đăng phiên đấu giá',product_update:'Cập nhật giá hoặc tồn kho',sync_parcel:'Đồng bộ lại vận đơn',
 team_role:'Thay đổi quyền truy cập',partner_commission:'Cập nhật hoa hồng'
};
const notice={
 single_priced:'Mỗi thẻ có một suất đặt trước. Kiểm tra giá, hai mặt thẻ và lựa chọn hiển thị trên website trước khi duyệt. Nếu cần đối soát, hãy kiểm tra mã trên Sapo trước khi tạo lô khác.',
 single_drafts:'Mỗi thẻ có một bản, chưa đặt giá và chỉ lưu trong kho đối tác. Không mở bán hay tạo phiên đấu giá. Đối tác cần lưu giá rồi bấm “Hiện đã chọn”.',
 draft_batch:'Tạo bản nháp riêng tư. Hàng chưa được trừ tồn. Kiểm tra ảnh và giữ đủ hàng trước khi mở phiên.',
 auction_batch:'Phiên sẽ công khai theo lịch bên dưới. Kiểm tra ảnh, giá khởi điểm và giờ chốt theo giờ Việt Nam. Hãy giữ đủ hàng riêng vì việc mở phiên không trừ tồn trên Sapo.',
 product_update:'Thay đổi trực tiếp một phân loại trên Sapo. Hãy kiểm tra đúng mã hàng và giá trị mới.',
 sync_parcel:'Chỉ đồng bộ mã có sẵn cho các đơn trong kiện đã bàn giao. Sapo có thể ghi nhận các đơn còn thiếu là đã xử lý.',
 team_role:'Kiểm tra đúng tài khoản và quyền. Cấp quyền có thể cho phép nhân viên xem dữ liệu khách hoặc quản lý hàng.',
 partner_commission:'Mức mới áp dụng cho các giao dịch sau khi cập nhật.'
};
const labels={
 archived_draft:'Phiếu nháp đã ngừng xử lý',method:'Cách nhận hàng',
 brand:'Nhãn hiệu',alias:'Đường dẫn',tags:'Nhãn',grams:'Khối lượng (g)',collections:'Danh mục',check_sku:'Mã cần đối soát',retry:'Cho phép thử lại',remaining:'Số thẻ chưa xử lý',url:'Trang sản phẩm',
 op:'Tác vụ',warehouse:'Kho',code:'Mã kho',codes:'Mã thẻ',hidden:'Đang ẩn',priced:'Đã có giá',
 id:'Mã',title:'Tên',q:'Tìm',count:'Số lượng',ids:'Danh sách mã',category:'Nhóm hàng',action:'Thao tác',batch:'Mã lô',items:'Mặt hàng',lots:'Phiên',drafts:'Bản nháp',stock_reserved:'Đã giữ hàng',product:'Sản phẩm',variant:'Phân loại',option:'Lựa chọn',sku:'SKU',description:'Mô tả',opening:'Giá khởi điểm',start:'Mở',end:'Chốt',first:'Chốt đầu',last:'Chốt cuối',gap:'Khoảng cách (giây)',limit:'Số dòng',offset:'Bỏ qua',stock:'Tồn kho',expect_price:'Giá cần khớp',expect_stock:'Tồn cần khớp',price:'Giá',delta:'Điều chỉnh tồn',estimated_stock:'Tồn dự kiến',before:'Hiện tại',change:'Thay đổi',partner:'Chủ hàng',role:'Quyền',email:'Email',version:'Phiên bản',rate_bps:'Hoa hồng mới',previous_bps:'Mức cũ',retroactive:'Hồi tố',checked_payment:'Đã đối soát tiền',kind:'Loại',name:'Tên',scope:'Phạm vi',from:'Từ ngày',to:'Đến ngày',rows:'Chi tiết',more:'Còn trang sau',page:'Trang',pages:'Số trang',matched:'Khớp',partial:'Số liệu chưa đầy đủ',paid_goods:'Đơn hàng đã thu',fee_only:'Đơn chỉ thu phí',gross_vnd:'Giá trị hàng trước giảm',discounts_vnd:'Đã giảm',goods_net_vnd:'Tiền hàng sau giảm',shipping_vnd:'Phí giao hàng',paid_vnd:'Tổng đã thu',excluded:'Loại khỏi tổng',source:'Nguồn',payment:'Thanh toán',state:'Trạng thái',states:'Trạng thái đồng bộ',synced:'Đã đồng bộ',tracking:'Có mã vận đơn',missing_tracking:'Thiếu mã',ready:'Sẵn sàng',held:'Đang giữ',sent:'Đã gửi',waiting:'Đang chờ',review:'Cần kiểm tra',paid:'Đã thanh toán',unpaid:'Chưa thanh toán',pending:'Chờ xác nhận',members:'Tài khoản',counts:'Số lượng',overdue:'Quá hạn',freeMiB:'Trống (MiB)',totalMiB:'Tổng (MiB)',storage:'Dung lượng',error:'Lỗi',reason:'Lý do',saved:'Đã lưu',published:'Đã mở hoặc lên lịch',created:'Đã tạo',verified:'Đã kiểm tra',needs_photo:'Thiếu ảnh',...titles
};
const err={
 stock_conflict:'Có thẻ trùng mã, tên hoặc ảnh trong kho. Hãy kiểm tra thẻ chờ đăng và sản phẩm đã có.',
 wrong_warehouse:'Tên kho và tài khoản đối tác thẻ lẻ không khớp. Hãy kiểm tra lại trước khi nhập.',
 photo:'Ảnh JPEG không hợp lệ.',duplicate_photo:'Có ảnh bị lặp trong lô.',photo_bytes:'Ảnh vượt giới hạn dung lượng.',
 photo_count:'Mỗi thẻ cần đủ ảnh mặt trước và mặt sau.',disk:'Không đủ dung lượng để lưu an toàn cả lô.',
 email_not_found:'Không tìm thấy tài khoản đối tác.',email_inactive:'Tài khoản đối tác chưa hoạt động.',
 email_invalid:'Email đối tác không hợp lệ.',stock_code:'Kiểm tra lại mã kho.',
 active_offer:'Đang có giá đã chốt cho phân loại này. Vui lòng chờ hết hạn trước khi đổi giá.',
 expired:'Yêu cầu đã hết hạn hoặc đã được xử lý. Kiểm tra kết quả trước khi tạo yêu cầu khác.',
 forbidden:'Chỉ chủ shop mới có thể duyệt yêu cầu.',session:'Phiên đăng nhập đã hết. Vui lòng tải lại trang.',
 invalid:'Thông số chưa hợp lệ.',changed:'Dữ liệu đã thay đổi. Vui lòng đối chiếu lại.',review:'Cần đối chiếu trên SCM hoặc Sapo.',
 narrow_query:'Báo cáo quá dài. Hãy thu hẹp bộ lọc hoặc giảm số dòng.',offline:'Hệ thống chưa sẵn sàng.',duplicate:'Đã có yêu cầu trùng. Hãy kiểm tra lịch sử xử lý.',
 slow:'Có nhiều yêu cầu đang chạy. Vui lòng thử lại sau.',photo_required:'Có phiên thiếu ảnh.',time_conflict:'Giờ chốt trùng phiên khác.',
 one_change:'Mỗi lần duyệt chỉ được gửi một loại thay đổi.',service:'Chưa lấy được kết quả. Hãy kiểm tra lại trước khi tiếp tục.'
};
const formats={now:'Mở ngay',publish:'Đăng',copy_unsold:'Đăng lại phiên chưa bán',relist:'Đăng lại',grant:'Cấp quyền',revoke:'Thu hồi',single:'Thẻ lẻ',supplies:'Phụ kiện',grading:'Chụp ảnh Grading',shipping:'Giao hàng',sapo_web_created_vn:'Đơn web Sapo theo ngày tạo (giờ Việt Nam)'};
Object.assign(labels,{
 ledger:'Sổ giao dịch',audit:'Đối soát sổ',backup:'Sao lưu',scheduler:'Lịch tự động',shipping_desk:'Kho vận',shipment_sync:'Đồng bộ vận đơn',shipment_recovery:'Khôi phục vận đơn',stack_shipping:'Gửi Keep Stack',winner_cart:'Giỏ thắng đấu giá',payment_hours:'Hạn thanh toán (giờ)',outbid_mail:'Email khi bị vượt giá',restore_test:'Kiểm tra khôi phục',sqlite_test:'Kiểm tra cơ sở dữ liệu',qr_checkout:'Thanh toán QR',partner_dispatch:'Giao hàng đối tác',retail:'Đơn mua ngay',auto_cancel:'Tự hủy',needs_review:'Cần kiểm tra',last_check:'Lần kiểm tra cuối',checkedAt:'Lần kiểm tra cuối',winners:'Món đã thắng',remaining:'Còn lại',eligible:'Đủ điều kiện',
 active:'Hoạt động',partner_active:'Đối tác đang hoạt động',inactive_partners:'Đối tác tạm dừng',roles:'Các quyền',supplies:'Phụ kiện',single:'Thẻ lẻ',grading:'Grading',task:'Công việc',oid:'Mã đơn',cid:'Mã tài khoản',stack_ship:'Yêu cầu gửi Keep Stack',pickups:'Chờ khách nhận',direct:'Giao thẳng',send:'Chờ gửi',verify:'Chờ xác minh',received:'Đã nhận',receive:'Chờ nhập kho',transfer:'Chờ trung chuyển',
 basis:'Cách tính',matched_receipts_vnd:'Tổng tiền đã khớp',auction:'Đơn đấu giá',retail_expiry:'Hạn đơn mua ngay',excluded_invoice_vnd:'Giá trị đơn đã loại',known_refunds_vnd:'Đã hoàn',unknown_refund_count:'Chưa rõ số tiền hoàn',wins_vnd:'Giá thắng',discount_vnd:'Đã giảm',cancelled:'Đã hủy',expired:'Quá hạn',partially_paid:'Thanh toán một phần',refunded:'Đã hoàn',partially_refunded:'Hoàn một phần',refund_review:'Kiểm tra hoàn tiền',lot:'Phiên',sync:'Đồng bộ',number:'Số đơn',vnd:'Số tiền',next_page:'Trang tiếp theo',next_offset:'Vị trí tiếp theo',draft:'Nháp',booked:'Đã tạo vận đơn',pickup:'Chờ lấy hàng',collected:'Đã lấy hàng',split:'Tách kiện',requested:'Đã yêu cầu',shipping_paid:'Đã trả phí giao',other:'Khác',bids:'Lượt đặt',photos:'Ảnh',share:'Mã chia sẻ'
});
Object.assign(formats,{ledger_vn:'Sổ giao dịch SCM',sapo_web:'Đơn web Sapo','paid_at_or_first_end;retail_created':'Đấu giá theo ngày thanh toán hoặc lần chốt đầu. Mua ngay theo ngày tạo đơn.',open:'Đang mở',scheduled:'Đã lên lịch',empty:'Không có lượt đặt',won:'Đã chốt',preview:'Giới thiệu',archived:'Đã lưu',live_verified:'Đang hoạt động',attached:'Đã kết nối',balanced:'Cân bằng',verified:'Đã xác minh',ready:'Sẵn sàng',active:'Đang hoạt động',passed:'Đạt',isolated_passed:'Đạt trong môi trường riêng',idle:'Đang nghỉ',box:'Box',pack:'Pack'});
const statusKeys=new Set(['state','action','start','kind','role','category','source','payment','shipping','task','basis','ledger','audit','backup','scheduler','shipping_desk','shipment_sync','shipment_recovery','stack_shipping','winner_cart','outbid_mail','restore_test','sqlite_test','qr_checkout','partner_dispatch']);
function lotLink(id,title){
 const a=el('a',title,'link');
 a.href='/dau-gia?quan-tri=1&phien='+encodeURIComponent(id);return a
}
function itemsList(obj){
 const goods=obj.columns==='id variant name option sku price stock';
 const list=el('div',null,'m-lines');
 if(!obj.rows.length){
  list.append(el('p',obj.next_page?'Chưa thấy sản phẩm phù hợp trong các trang vừa kiểm tra. Còn dữ liệu ở trang sau.':goods?'Không có sản phẩm bán sẵn phù hợp.':'Không có phiên phù hợp.','note'));
 }
 for(const row of obj.rows){
  const d=Object.fromEntries(obj.columns.split(' ').map((k,i)=>[k,row[i]]));
  const entry=el('div',null,'m-entry'),left=el('div'),right=el('div');
  const title=goods?d.name:d.title;
  left.append(!goods&&/^SCM-[A-F0-9]{12}$/.test(d.id)?lotLink(d.id,title):el('b',title));
  const line=goods?[d.option!=='Default Title'?d.option:'',d.sku]:[value('state',d.state),d.bids+' lượt đặt',d.end?'Chốt '+value('end',d.end):''];
  left.append(el('small',line.filter(Boolean).join(' · ')));
  const ids=el('details');
  ids.append(el('summary',goods?'Mã sản phẩm và phân loại':'Mã phiên và ảnh'),el('small',goods?d.id+' · '+d.variant:d.id+' · '+d.photos+' ảnh'+(d.share?' · Mã chia sẻ '+d.share:'')));
  left.append(ids);
  right.append(el('b',value('price',goods?d.price:d.vnd)));
  if(goods)right.append(el('small',d.stock===null?'Chưa theo dõi tồn':'Tồn '+d.stock));
  entry.append(left,right);list.append(entry)
 }
 return list
}
function value(k,v){
 if(v===null)return '—';
 if(typeof v==='boolean')return v?'Có':'Không';
 if(typeof v==='number'){
  if(['end','start','first','last','checkedAt','dueAt'].includes(k))return new Date(v*1000).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'});
  if(k.endsWith('_bps'))return (v/100).toLocaleString('vi-VN')+'%';
  if(k==='vnd'||k.endsWith('_vnd')||['opening','price','expect_price','referencePrice'].includes(k))return v.toLocaleString('vi-VN')+'₫'
 }
 if(k==='error'&&Object.hasOwn(err,v))return err[v];
 if(statusKeys.has(k)&&Object.hasOwn(formats,v))return formats[v];
 if(['payment','shipping','task','state'].includes(k)&&Object.hasOwn(labels,v))return labels[v];
 return String(v)
}
function el(tag,text,cls){
 const node=document.createElement(tag);
 if(text!=null)node.textContent=text;
 if(cls)node.className=cls;
 return node
}
function render(obj,depth=0){
 const wrap=el('div',null,'m-record');
 const lists=Array.isArray(obj.rows)&&['id variant name option sku price stock','id title category state vnd bids end photos share'].includes(obj.columns);
 if(lists)wrap.append(itemsList(obj));
 if(!Object.keys(obj).length)wrap.append(el('span','Không có dữ liệu','muted'));
 for(const [k,v] of Object.entries(obj)){
  if(lists&&['columns','rows'].includes(k))continue;
  const sub=el('div',null,'m-pair');
  const name=Array.isArray(obj)?'#'+(Number(k)+1):Object.hasOwn(labels,k)?labels[k]:k;
  if(v!==null&&typeof v==='object'){
   if(Array.isArray(v)&&!v.some(x=>x!==null&&typeof x==='object')){
    sub.append(el('small',name),el('span',v.join(' · ')||'—'));wrap.append(sub);continue
   }
   const box=el('section',null,'m-group');
   box.append(el(depth?'b':'h3',name),render(v,depth+1));wrap.append(box)
  }else{
   sub.append(el('small',name),k==='lot'&&/^SCM-[A-F0-9]{12}$/.test(v)?lotLink(v,v+' ↗'):el('span',value(k,v)));
   if(k==='partial'&&v||k==='error'||k==='review'&&v)sub.classList.add('m-alert');
   wrap.append(sub)
  }
 }
 return wrap
}
function reviewCards(plan,pairs){
 const wrap=el('section',null,'m-record');
 const {items,batch,...info}=plan;
 if(!Array.isArray(items)||!Array.isArray(pairs)||pairs.length!==items.length||!items.length||items.length>8)throw Error('invalid');
 wrap.append(render(info));
 items.forEach((card,n)=>{
  const row=el('article',null,'m-single');
  row.append(el('b',(n+1)+'. '+card.name),el('small',card.code));
  const pictures=el('div');
  if(!Array.isArray(pairs[n])||pairs[n].length!==2)throw Error('invalid');
  pairs[n].forEach((data,i)=>{
   if(typeof data!=='string'||data.length>765000||!data.startsWith('/9j/')||/[^A-Za-z0-9+/=]/.test(data))throw Error('invalid');
   const img=el('img');
   img.alt=(i?'Mặt sau':'Mặt trước')+' · '+card.code;
   img.src='data:image/jpeg;base64,'+data;pictures.append(img)
  });
  row.append(pictures,el('span',card.description));wrap.append(row)
 });
 return wrap
}
function reviewPriced(plan,targets){
 const wrap=el('section',null,'m-record');
 const {items,collections,published,count}=plan;
 if(!Array.isArray(items)||!items.length||items.length>8||items.length!==count||typeof published!=='boolean')throw Error('invalid');
 wrap.append(el('h3',count+' thẻ · '+(published?'Mở bán trên website sau khi kiểm tra':'Lưu ẩn trên Sapo'),published?'m-alert':''));
 items.forEach((card,n)=>{
  const {sku,name,price,photos,description,...other}=card;
  if(!Array.isArray(photos)||photos.length!==2||!Number.isSafeInteger(price))throw Error('invalid');
  const row=el('article',null,'m-single');
  row.append(el('b',(n+1)+'. '+name),el('strong',sku+' · '+value('price',price)));
  const pictures=el('div',null,'mc-pair');
  photos.forEach((src,i)=>{
   const u=new URL(src);
   if(u.protocol!=='https:'||!['img.alicdn.com','bizweb.dktcdn.net'].includes(u.host)||u.username||u.password)throw Error('photo');
   const host=el('section');
   targets.push({host,src,index:n,side:i,alt:(i?'Mặt sau':'Mặt trước')+' · '+sku});
   pictures.append(host)
  });
  const extra=el('details');
  extra.append(el('summary','Thông tin trên Sapo'),render(other));
  row.append(pictures,el('span',description),extra);wrap.append(row)
 });
 const groups=el('details');
 groups.append(el('summary','Mã danh mục'),render(collections));wrap.append(groups);
 return wrap
}
const quick=[
 ['Hôm nay','Tiền hàng và đối soát',['sales','payments']],
 ['Kho vận','Đơn giao ngay và Keep Stack',['shipping','stack']],
 ['Đối tác','Quyền và việc cần xử lý',['team','partner_tasks']],
 ['Đấu giá','Các phiên đang mở',[{op:'auctions',state:'open',limit:8}]],
 ['Sản phẩm','Giá và tồn kho',[{op:'products',limit:8}]],
 ['Hệ thống','Dịch vụ và dung lượng',['health']]
];
export async function mount(main,ticket,endpoint){
 const ref=location.hash.slice(1);
 const base='/dau-gia?quan-tri=1&muc=mcp';
 main.innerHTML=`<style>
 .m-single{display:grid;gap:6px;padding:14px 0;border-top:1px solid var(--border);min-width:0}
 .m-single>div{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
 .m-single img{width:100%;max-height:320px;object-fit:contain;background:#fff}
 .m-single span{white-space:pre-line;font-size:14px}
 .m-work{max-width:900px;margin:auto;display:grid;gap:16px}.m-work header{margin-bottom:0}
 .m-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(236px,100%),1fr));gap:12px}
 .m-grid button{align-items:flex-start;flex-direction:column;padding:16px;background:#fff;gap:5px;white-space:normal;text-align:left}
 .m-grid button:hover{border-color:var(--blue);background:#f5faff}.m-grid button b{color:var(--blue);font-size:16px}
 .m-record,.m-group{display:grid;min-width:0;overflow-wrap:anywhere}.m-record{gap:6px}.m-group{padding:8px 0;gap:6px}
 .m-group .m-group{border-left:2px solid #d4e9f9;padding-left:12px}.m-pair{padding:6px 0;border-bottom:1px solid #edf1f6;display:grid;grid-template-columns:minmax(92px,36%) 1fr;gap:10px}
 .m-pair span{min-width:0;white-space:pre-wrap;unicode-bidi:plaintext}.m-group>h3{color:var(--blue)}
 .m-entry{display:flex;justify-content:space-between;gap:12px;align-items:baseline;padding:14px 0;border-top:1px solid var(--border)}
 .m-entry>div:last-child{text-align:right;min-width:fit-content}.m-entry .link{display:block;font-size:15px}.m-entry small{display:block;margin-top:3px}.m-entry summary{padding:5px 0;color:var(--muted);font-size:12px;cursor:pointer}
 .m-work .m-alert{background:#fff6e7;color:#804407;padding:12px;border-radius:10px}.m-work .m-alert b{color:inherit}
 .m-confirm{display:flex;gap:10px;align-items:flex-start;cursor:pointer;font-size:15px}.m-confirm input{width:20px;min-height:0;height:20px;flex:none}
 .m-work input[type=text]{width:100%}.m-work code{overflow-wrap:anywhere;font-size:14px}
 .m-work textarea{min-height:106px;width:100%;font:14px/1.55 monospace}.m-work [role=alert]{color:#a72b26}.m-work .m-panel{display:grid;gap:12px;padding:18px}
 </style><div class="m-work"><header><div><a class="back" href="/dau-gia?quan-tri=1">← Quản lý đấu giá</a><h1>Trợ lý SCM</h1></div><a class="button" href="${base}">Báo cáo nhanh</a></header><div id="m-pick"></div><div id="m-msg" role="status"></div><div id="m-pane"></div></div>`;
 const $=s=>main.querySelector(s),pick=$('#m-pick'),msg=$('#m-msg'),pane=$('#m-pane');
 let disposed=false,busy=false,idle,localTray;
 const lock=()=>{disposed=true;localTray?.cleanup();pick.replaceChildren();pane.replaceChildren();msg.textContent=err.session};
 const touch=()=>{clearTimeout(idle);idle=setTimeout(lock,10*60*1000)};
 main.addEventListener('pointerdown',touch);main.addEventListener('keydown',touch);touch();
 window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
 window.addEventListener('pagehide',lock,{once:true});
 window.addEventListener('hashchange',()=>location.reload());
 function button(title,fn,cls=''){
  const b=el('button',title,cls);b.type='button';b.onclick=fn;return b
 }
 async function photo(ref,index,side){
  if(disposed)throw Error('session');
  const proof=await ticket(true);
  if(disposed||!proof)throw Error('session');
  const res=await fetch(endpoint,{method:'POST',headers:{'content-type':'application/json'},credentials:'omit',
   cache:'no-store',redirect:'error',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(20000),
   body:JSON.stringify({op:'mcp',mode:'photo',ref,proof,index,side})});
  if(!res.ok)throw Error('photo');
  return (await res.json()).src
 }
 async function request(mode,args,exportPhotos){
  if(disposed||busy)return;
  busy=true;main.inert=true;main.setAttribute('aria-busy','true');
  msg.setAttribute('role','status');msg.textContent=mode==='approve'?'Đang xử lý. Vui lòng giữ trang này mở…':'Đang kiểm tra…';
  if(exportPhotos){
   msg.textContent='Đang tối ưu ảnh cho Sapo…';
   try{args.photoEdits=await exportPhotos()}
   catch{
    busy=false;main.inert=false;main.removeAttribute('aria-busy');
    msg.setAttribute('role','alert');
    msg.textContent='Chưa gửi yêu cầu. Kiểm tra lại khung cắt hoặc chọn giữ ảnh gốc rồi xác nhận lại.';
    return
   }
  }
  const ac=new AbortController(),timer=setTimeout(()=>ac.abort(),180000);
  try{
   const proof=await ticket(true);
   if(disposed||!proof)throw Error('session');
   const res=await fetch(endpoint,{method:'POST',headers:{'content-type':'application/json'},credentials:'omit',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer',signal:ac.signal,body:JSON.stringify({op:'mcp',mode,...args,proof})});
   const data=await res.json();
   if(!res.ok||data.error)throw Error(data.error||'service');
   if(disposed)return;
   msg.textContent='';draw(data,mode==='local'?args.calls:null);
   pane.scrollIntoView({block:'nearest'})
  }catch(e){
   if(disposed)return;
   if(['session','forbidden'].includes(e.message))lock();
   msg.setAttribute('role','alert');
   if(mode==='approve'){
    pane.replaceChildren();
    msg.textContent='Chưa xác nhận được kết quả. Kiểm tra lại trên SCM và Sapo trước khi làm tiếp. Không gửi lại yêu cầu.'
   }else msg.textContent=Object.hasOwn(err,e.message)?err[e.message]:err.service
  }finally{clearTimeout(timer);main.inert=false;main.removeAttribute('aria-busy');busy=false}
 }
 function draw(d,calls){
  const panel=el('div',null,'panel m-panel');pane.replaceChildren(panel);
  if(d.denied||d.phase==='denied'){panel.append(el('h2','Đã từ chối yêu cầu'));return}
  if(d.phase==='done'){
   if(d.result?.status==='review')panel.append(el('h2','Cần kiểm tra lại'),el('p','Đối chiếu với SCM và Sapo trước khi tiếp tục. Không gửi lại lệnh.','m-alert'));
   else panel.append(el('h2',d.write?'Đã xử lý yêu cầu':d.external?'Đã duyệt chia sẻ báo cáo':'Kết quả tra cứu'));
   if(d.external)panel.append(el('p','Bên gửi có thể nhận kết quả một lần trong 5 phút.','muted'));
   panel.append(render(d.result));
   if(!d.write&&!d.external&&calls?.length===1){
    const q=calls[0],report=d.result[q.op];
    if(['products','auctions'].includes(q.op)&&Number.isInteger(report?.next_offset)){
     const next={...q,offset:report.next_offset};
     if(q.op==='products')next.page=report.next_page;
     panel.append(button('Xem trang tiếp theo',()=>request('local',{calls:[next]})))
    }
   }
   return
  }
  if(!['waiting','review'].includes(d.phase)){panel.append(el('p','Yêu cầu đang được xử lý. Không gửi lại.'));return}
  const name=d.calls.map(c=>titles[c.op]||c.op).join(' · ');
  panel.append(el('h2',name));
  if(d.external){
   panel.append(el('code','Mã yêu cầu '+d.ref),el('p','Chỉ duyệt đường dẫn do chính bạn yêu cầu trong cuộc trò chuyện của mình. Người tạo liên kết có thể nhận kết quả. Nếu người khác gửi liên kết này, hãy từ chối.','m-alert'));
  }
  const op=d.calls[0].op;
  if(d.write)panel.append(el('p',notice[op],'m-alert'));
  if(d.phase==='waiting'||d.write){
   const box=el('details');box.open=d.phase==='waiting'||op==='team_role';
   const summary=op==='single_drafts'?d.calls.map(({pairs,...info})=>info):d.calls;
   box.append(el('summary','Nội dung yêu cầu'),render(summary));panel.append(box)
  }
  const buttons=el('div',null,'bar');
  const reject=button('Từ chối',()=>request('deny',{ref:d.ref}),'danger');
  if(d.phase==='waiting'){
   panel.append(el('p','Xem trước chưa thay đổi dữ liệu và chưa gửi kết quả cho bên yêu cầu.','muted'));
   buttons.append(reject,button('Xem trước',()=>request('preview',{ref:d.ref}),'primary'))
  }else{
   const targets=[];
   const preview=op==='single_drafts'?reviewCards(d.preview.single_drafts,d.calls[0].pairs)
     :op==='single_priced'?reviewPriced(d.preview.single_priced,targets):render(d.preview);
   panel.append(el('b',d.write?'Kiểm tra trước khi áp dụng':'Báo cáo chưa chia sẻ'),preview);
   const label=el('label',null,'m-confirm'),check=el('input');check.type='checkbox';
   label.append(check,el('span',d.external?'Tôi đã kiểm tra yêu cầu của mình và đồng ý gửi kết quả về bên tạo liên kết.':'Tôi đã kiểm tra nội dung và đồng ý áp dụng thay đổi.'));
   panel.append(label);
   let exportPhotos,ready=!targets.length;
   const approve=button(d.write?'Áp dụng thay đổi':'Cho phép nhận báo cáo',()=>{
    if(!ready||!check.checked||approve.disabled)return;
    check.checked=false;approve.disabled=true;
    request('approve',{ref:d.ref,approval:d.approval,confirm:d.write?'apply':'share'},exportPhotos)
   },'primary');
   approve.disabled=true;check.disabled=!ready;
   check.onchange=()=>{approve.disabled=!ready||!check.checked};
   if(targets.length){
    const header=el('section',null,'m-record');
    preview.firstElementChild.after(header);
    exportPhotos=preparePhotos(header,targets,(index,side)=>photo(d.ref,index,side),ok=>{
     ready=ok;check.disabled=!ok;check.checked=false;approve.disabled=true
    })
   }
   buttons.append(reject,approve)
  }
  panel.append(buttons,el('small','Còn khoảng '+Math.ceil(d.seconds/60)+' phút để duyệt.'))
 }
 if(ref){
  if(!/^[a-f0-9]{24}$/.test(ref)){msg.textContent=err.expired;return}
  return request('inspect',{ref})
 }
 pick.innerHTML=`<section class="stack"><p>Chọn báo cáo để xem riêng trên trang này. Kết quả không tự gửi về cuộc trò chuyện.</p><div class="m-grid"></div>
 <details class="panel"><summary>Mở yêu cầu từ cuộc trò chuyện</summary><div class="m-panel"><label>Mã yêu cầu gồm 24 ký tự<input type="text" maxlength="24" autocomplete="off" placeholder="Phần sau dấu # trong liên kết duyệt"></label><button type="button">Mở yêu cầu</button></div></details>
 <details class="panel"><summary>Nhập thẻ lẻ có giá hoặc nhập vào kho ẩn</summary><div class="m-panel">
 <label>Chọn tệp nhập của SCM (.json)<input type="file" accept=".json,application/json" id="m-cards"></label>
 <small>Tối đa 8 thẻ, mỗi thẻ có ảnh hai mặt. Lô SCM có giá cho phép mở bán hoặc lưu ẩn. Lô đối tác luôn lưu vào kho ẩn.</small>
 <button id="m-upload" type="button">Xem trước lô thẻ</button></div></details>
 <details class="panel"><summary>Lệnh nâng cao</summary><div class="m-panel"><p class="muted">Dùng tối đa 6 báo cáo cùng lúc hoặc một loại thay đổi. Tất cả thay đổi cần xem trước và xác nhận. Không nhập mật khẩu hay khóa API.</p><textarea spellcheck="false" aria-label="Lệnh SCM" maxlength="49000">[{"op":"orders"},{"op":"stack"}]</textarea><button type="button">Xem trước trên SCM</button></div></details></section>`;
 for(const [title,detail,commands] of quick){
  const calls=commands.map(v=>typeof v==='string'?{op:v}:v);
  const b=button('',()=>{pane.replaceChildren();request('local',{calls})});
  b.append(el('b',title),el('small',detail));$('.m-grid').append(b)
 }
 $('details:first-of-type button').onclick=()=>{
  const code=$('input').value.trim();
  if(/^[a-f0-9]{24}$/.test(code))location.href=base+'#'+code;
  else msg.textContent=err.expired
 };
 localTray=localPhotos();
 $('#m-upload').closest('details').after(localTray);
 $('#m-upload').onclick=async()=>{
  const file=$('#m-cards').files[0];
  pane.replaceChildren();
  if(!file||file.size>3100000){msg.textContent='Chọn tệp JSON tối đa 3,1 MB.';return}
  try{
   const calls=JSON.parse(await file.text());
   if(!Array.isArray(calls)||calls.length!==1||!['single_drafts','single_priced'].includes(calls[0]?.op))throw Error('invalid');
   await request('local',{calls})
  }catch{msg.textContent='Tệp nhập thẻ không hợp lệ.'}
 };
 $('details:last-of-type button').onclick=()=>{
  try{const calls=JSON.parse($('textarea').value);pane.replaceChildren();request('local',{calls})}
  catch{msg.textContent=err.invalid}
 }
}
