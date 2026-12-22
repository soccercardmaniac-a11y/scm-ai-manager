// This entry point never calls an endpoint, reads buyer IDs or creates a sale.
// All DOM values come from fixed card metadata and in-memory practice data.
const el=document.getElementById('scm-auction');
const stage=el.querySelector('[data-stage]'),dialog=el.querySelector('dialog'),body=el.querySelector('.au-modal'),msg=el.querySelector('.au-msg');
const images={
 messi:'07.webp?v=1797836233440',yamal:'06.webp?v=1797836226827',lillard:'03.webp?v=1797836214477',
 ronaldo:'04.webp?v=1797836217950',haaland:'05.webp?v=1797836221773',saka:'02.webp?v=1797836210533'
};
const labels=['Bạn','Mẫu A','Mẫu B'];
const fmtVnd=n=>n.toLocaleString('vi-VN')+'₫', short=t=>new Date(t).toLocaleTimeString('vi-VN',{hour12:false,timeZone:'Asia/Ho_Chi_Minh'});
const timer=n=>[Math.floor(n/3600),Math.floor(n%3600/60),n%60].map(x=>String(x).padStart(2,'0')).join(':');
const icon=(d,size=18)=>'<svg aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24" style="height:'+size+'px;width:'+size+'px"><path d="'+d+'"/></svg>';
const clock=icon('M12 7v5l3 2M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0',16);
const gavel=icon('m14 13-8 8a2 2 0 0 1-3-3l8-8m-4-5 3-3 12 12-3 3zM5 6l6-6M17 18l6-6M13 22h9',21);
const lockIcon=icon('M6 10h12v11H6zM8 10V7a4 4 0 0 1 8 0v3M12 14v3',15);
const button=(action,label,klass='',attrs='')=>'<button type="button" class="'+klass+'" data-do="'+action+'" '+attrs+'>'+label+'</button>';
const line=(a,b,cls='')=>'<div class="au-line '+cls+'"><span>'+a+'</span><strong>'+b+'</strong></div>';
const countdown=l=>'<time data-end="'+l.end+'"></time>';
let state=seed(Date.now()),index=0,price=0,filter='all',lot,noticeTimer,delivery='keep';
const label=a=>labels[a];
const avatar=a=>'<span class="au-face af'+a+'">'+['Bạn','A','B'][a]+'</span>';
function notify(message){
  msg.hidden=false;msg.textContent=message;clearTimeout(noticeTimer);
  noticeTimer=setTimeout(()=>{msg.hidden=true},3600);
}
function openBox(title,html){
  body.innerHTML='<div class="au-row"><h2 id="au-modal-heading">'+title+'</h2>'+button('dismiss',icon('M6 6l12 12M18 6 6 18',20),'au-round','aria-label="Đóng"')+'</div>'+html;
  if(!dialog.open)dialog.showModal();
  dialog.scrollTop=0;tick();
}
function cardImage(item){
  const k=item.image.slice(1,-5), [x,y,w,h]=item.crop;
  return '<span class="au-slab" style="aspect-ratio:'+w+'/'+h+'"><img alt="Thẻ '+item.name+'" src="https://bizweb.dktcdn.net/thumb/1024x1024/100/731/089/products/scm-slabay-2025-26-'+images[k]+'" style="width:'+102400/w+'%;height:'+102400/h+'%;left:'+(-x*100/w)+'%;top:'+(-y*100/h)+'%"></span>';
}
function history(maxRows){
  if(!lot.bids.length)return '<p>Hãy là người đầu tiên đặt giá thử.</p>';
  return lot.bids.slice(0,maxRows).map(b=>'<div class="au-bid">'+avatar(b.actor)+'<div>'+label(b.actor)+'<small>'+short(b.time)+'</small></div><b>'+fmtVnd(b.price)+'</b></div>').join('');
}
function header(){
  const b=totals(state,0);el.querySelector('[data-wallet]').textContent=fmtVnd(b.free);
}
function controls(){
  const leader=lot.bids[0]?.actor===0,held=!!lot.entries[0];
  if(lot.status!=='open'){
    if(lot.bill?.actor===0){
      const b=lot.bill;
      return '<h3>Bạn thắng phiên thử</h3>'+line('Cọc đã trừ','−'+fmtVnd(b.applied))+
        (b.status==='paid'?line('Đã thanh toán thử',fmtVnd(b.amount),'au-key')+'<p>'+(b.method==='keep'?'Keep Stack tại SCM':'Giao hàng')+' · Không tạo đơn thật.</p>':
        line('Còn phải trả',fmtVnd(b.due),'au-key')+button('pay','Thanh toán thử','au-main'));
    }
    return '<h3>Phiên thử đã kết thúc</h3><p>'+(held?'Đã hoàn 20.000₫ về ví thử của bạn.':'Bạn chưa tham gia phiên này.')+'</p>'+button('wallet','Xem ví thử','au-outline');
  }
  if(leader)return '<div class="au-good">Bạn đang dẫn đầu với '+fmtVnd(current(lot))+'</div><p class="au-caption">'+lockIcon+'Đã cọc 20.000₫, trả giá lại không mất thêm cọc.</p><div class="au-btnrow">'+button('rival','Thử bị vượt giá','au-outline')+button('close','Chốt phiên thử','au-main')+'</div>';
  return '<div class="au-row au-hint"><b>Giá của bạn</b><span>Bước giá '+fmtVnd(lot.step)+'</span></div>'+
   '<div class="au-step">'+button('less',icon('M5 12h14'),'','aria-label="Giảm một bước giá"')+'<output data-price></output>'+button('more',icon('M5 12h14M12 5v14'),'','aria-label="Tăng một bước giá"')+'</div>'+
   button('bid',gavel+'<span data-bid></span>','au-main')+
   '<div class="au-caption">'+lockIcon+(held?'Đã cọc 20.000₫, không thu thêm':'Cọc thử 20.000₫ một lần mỗi phiên')+'</div>'+
   (held?button('close','Chốt thử và nhận lại cọc','au-link au-center'):'');
}
function drawPrice(){
  const p=stage.querySelector('[data-price]');if(!p)return;
  p.textContent=fmtVnd(price);stage.querySelector('[data-bid]').textContent='Trả giá thử '+fmtVnd(price);
  stage.querySelector('[data-do=less]').disabled=price<=minimum(lot);
  stage.querySelector('[data-do=more]').disabled=price+lot.step>1000000000;
}
function list(){
  const options=[['all','Tất cả'],['Bóng đá','Bóng đá'],['Bóng rổ','Bóng rổ'],['my','Đã tham gia']];
  const subset=state.lots.map((l,i)=>({l,i})).filter(({l,i})=>i!==index&&(filter==='all'||l.item.sport===filter||(filter==='my'&&l.entries[0])));
  const tiles=subset.map(({l,i})=>button('tile','<span class="au-art ac'+i+'">'+cardImage(l.item)+'<span class="au-time">'+(l.status==='open'?clock+countdown(l):'Đã chốt')+'</span></span><span class="au-txt"><b>'+l.item.name+'</b><small>'+l.item.sport+' · '+l.bids.length+' lượt thử</small><strong>'+fmtVnd(current(l))+'</strong></span>','au-card','data-idx="'+i+'"')).join('');
  return '<div class="au-row au-sub"><h2>Các thẻ khác</h2><div class="au-filter">'+options.map(([k,t])=>button('filter',t,k===filter?'on':'','data-filter="'+k+'" aria-pressed="'+(k===filter)+'"')).join('')+'</div></div>'+
    (tiles?'<div class="au-grid">'+tiles+'</div>':'<p class="au-empty">Chưa có thẻ khác trong mục này.</p>');
}
function draw(){
  advance(state,Date.now());lot=state.lots[index];price=minimum(lot);
  const open=lot.status==='open',best=lot.bids[0],item=lot.item;
  stage.innerHTML='<div class="au-panel au-hero">'+
    '<div class="au-art ac'+index+'"><span class="au-tag">'+(open?'Phiên mẫu':'Đã kết thúc')+'</span>'+
    button('zoom',cardImage(item),'au-pic','aria-label="Xem ảnh lớn '+item.name+'"')+
    button('zoom',icon('M4 10V4h6m4 0h6v6m0 4v6h-6m-4 0H4v-6',16),'au-round au-zoom','aria-label="Phóng to"')+
    button('back',icon('m15 5-7 7 7 7'),'au-round au-prev','aria-label="Thẻ trước"')+button('next',icon('m9 5 7 7-7 7'),'au-round au-next','aria-label="Thẻ tiếp theo"')+
    '<span class="au-stamp">'+item.sport+' &nbsp; / &nbsp; GRADED CARDS</span></div>'+
    '<div class="au-detail"><h2>'+item.name+'</h2><p>'+item.info+'</p>'+
    '<div class="au-stats"><div><span>'+(best?(open?'Giá hiện tại':'Giá chốt'):'Giá khởi điểm')+'</span><strong>'+fmtVnd(current(lot))+'</strong></div>'+
    '<div><span>'+clock+(open?'Còn lại':'Trạng thái')+'</span><strong>'+(open?countdown(lot):'Đã chốt')+'</strong></div></div>'+
    '<div class="au-lead">'+(best?avatar(best.actor)+(open?'Dẫn đầu':'Thắng phiên')+' <b>'+label(best.actor)+'</b>':'Chưa có người trả giá')+'</div>'+
    '<div class="au-ctrl">'+controls()+'</div>'+button('history','Lịch sử trả giá ('+lot.bids.length+')','au-mobile au-link au-center')+'</div>'+
    '<aside><h3>'+icon('M3 5v6h6M4 10a9 9 0 1 1 1 8M12 7v6l3 2',20)+' Lịch sử trả giá</h3>'+history(5)+(best?button('history','Xem tất cả '+lot.bids.length+' lượt','au-center au-link'):'')+'</aside></div><div data-list>'+list()+'</div>';
  header();drawPrice();tick();
}
function tick(){
  const now=Date.now();
  el.querySelectorAll('[data-end]').forEach(t=>{t.textContent=timer(Math.max(0,Math.ceil((Number(t.dataset.end)-now)/1000)))});
}
function wallet(){
  const w=totals(state,0);
  openBox('Ví thử',line('Số dư khả dụng',fmtVnd(w.free),'au-key')+line('Đang giữ cọc',fmtVnd(w.held))+line('Chờ rút thử',fmtVnd(w.waiting))+
  '<p>Số dư mô phỏng, không có giá trị quy đổi.</p>'+
  (w.free?button('withdraw','Tạo yêu cầu rút thử','au-main'):'')+
  state.requests.map((r,i)=>line('Rút thử '+fmtVnd(r.amount),r.status==='pending'?button('cancelRequest','Hủy yêu cầu','au-link','data-idx="'+i+'"'):'Đã hủy')).join('')+
  '<h3>Biến động số dư</h3>'+state.ledger.filter(r=>r.actor===0).map(m=>line(m.kind+'<small>'+(m.name||'Ví thử')+' · '+short(m.now)+'</small>',m.change?(m.change>0?'+':'')+fmtVnd(m.change):'Đã ghi nhận')).join(''));
}
function pay(){
  const b=lot.bill,fee=shipping(lot,delivery);
  openBox('Thanh toán thử',line(lot.item.name,fmtVnd(current(lot)))+line('Trừ tiền cọc','−'+fmtVnd(b.applied))+
    button('keep','Keep Stack tại SCM · 0₫','au-outline '+(delivery==='keep'?'au-chosen':''))+
    button('ship','Giao hàng · '+fmtVnd(shipping(lot,'ship')),'au-outline '+(delivery==='ship'?'au-chosen':''))+
    line('Tổng còn lại',fmtVnd(b.due+fee),'au-key')+'<p>Minh họa giao dịch QR. Không chuyển tiền, không phát sinh đơn hàng.</p>'+button('paid','Mô phỏng thanh toán thành công','au-main'));
}
function dispatch(type,data={},actor=0){
  const next=structuredClone(state);
  apply(next,{epoch:state.epoch,lot:lot.id,actor,type,price,prev:lot.bids[0]?.id??null,...data},Date.now());
  state=next;lot=state.lots[index];
}
function done(t){if(dialog.open)dialog.close();draw();if(t)notify(t);}
function execute(key,b){
  const now=Date.now();
  if(advance(state,now)){done('Đã cập nhật các phiên hết giờ.');return;}
  switch(key){
    case 'back':case 'next':case 'tile':
      index=key==='tile'?Number(b.dataset.idx):(index+(key==='back'?-1:1)+state.lots.length)%state.lots.length;
      filter='all';draw();if(key==='tile')el.scrollIntoView({block:'start'});return;
    case 'filter':filter=b.dataset.filter;stage.querySelector('[data-list]').innerHTML=list();tick();return;
    case 'less':case 'more':price=Math.max(minimum(lot),Math.min(1000000000,price+(key==='less'?-1:1)*lot.step));drawPrice();return;
    case 'dismiss':dialog.close();return;
    case 'zoom':openBox(lot.item.name,'<div class="au-art au-large ac'+index+'">'+cardImage(lot.item)+'</div>');return;
    case 'rules':openBox('Cách đấu giá thử','<p>Giá và lịch sử trong phiên đều là dữ liệu mẫu. Bạn có thể thử ngay, không cần thanh toán.</p><h3>Tham gia</h3><p>Cọc thử 20.000₫ một lần cho mỗi thẻ bằng ví thử hoặc mô phỏng QR. Nếu bị vượt giá, bạn được trả giá lại mà không cọc thêm.</p><h3>Thời gian</h3><p>Mỗi lượt hợp lệ trong 30 giây cuối cộng thêm 30 giây. Bạn cũng có thể chốt thử ngay sau khi tham gia.</p><h3>Chốt phiên</h3><p>Người không thắng được hoàn cọc vào ví và có thể yêu cầu rút thử. Người thắng trả phần còn lại sau khi trừ cọc. Keep Stack miễn phí, giao hàng 20.000₫ hoặc miễn phí từ 500.000₫.</p>'+button('dismiss','Đã hiểu','au-main'));return;
    case 'history':openBox('Lịch sử trả giá','<p>'+lot.item.name+' · '+lot.bids.length+' lượt mô phỏng</p>'+history());return;
    case 'bid':
      if(lot.entries[0]){dispatch('bid');done('Bạn đang dẫn đầu. Không thu thêm cọc.');return;}
      openBox('Chọn cách cọc thử',line(lot.item.name,fmtVnd(price))+line('Cọc một lần trong phiên',fmtVnd(HOLD),'au-key')+'<p>Chỉ dùng tiền mô phỏng. Không cần chuyển tiền thật.</p>'+
        button('useWallet','Dùng ví thử · '+fmtVnd(state.users[0]),'au-main',state.users[0]<HOLD?'disabled':'')+
        button('qr','Mô phỏng QR tự động Sapo','au-outline'));return;
    case 'useWallet':dispatch('bid',{wallet:true});done('Đã giữ cọc thử và ghi nhận giá của bạn.');return;
    case 'qr':dispatch('qr');openBox('QR Sapo mô phỏng',line('Tiền cọc',fmtVnd(HOLD))+line('Hết hạn sau','<time data-end="'+lot.qr[0].expires+'"></time>')+line('Mức giá sẽ đặt',fmtVnd(price),'au-key')+'<p>Đây là bước minh họa báo có. Không có mã chuyển tiền thật.</p>'+button('qrDone','Mô phỏng nhận đủ tiền','au-main')+button('qrCancel','Hủy yêu cầu thử','au-outline'));return;
    case 'qrCancel':dispatch('discardQR',{ticket:lot.qr[0].id});done('Đã hủy yêu cầu QR thử.');return;
    case 'qrDone':dispatch('confirmQR',{ticket:lot.qr[0].id});done('Đã nhận cọc thử qua QR và ghi nhận giá.');return;
    case 'rival':dispatch('bid',{wallet:true,price:minimum(lot)},1);done('Đã có giá cao hơn. Bạn vẫn còn cọc để trả giá lại.');return;
    case 'close':dispatch('close');done(lot.bill?.actor===0?'Bạn đã thắng phiên thử.':'Đã hoàn cọc thử 20.000₫.');return;
    case 'pay':delivery='keep';pay();return;
    case 'ship':case 'keep':delivery=key;pay();return;
    case 'paid':dispatch('pay',{method:delivery,amount:lot.bill.due+shipping(lot,delivery)});done('Đã hoàn thành thanh toán mô phỏng.');return;
    case 'wallet':wallet();return;
    case 'withdraw':openBox('Yêu cầu rút thử','<p>Khả dụng '+fmtVnd(state.users[0])+'. Không cần thông tin ngân hàng.</p><label>Số tiền thử (đồng)<input type="number" data-amount inputmode="numeric" min="1" max="'+state.users[0]+'" value="'+Math.min(20000,state.users[0])+'" required></label>'+button('request','Gửi yêu cầu thử','au-main'));return;
    case 'request':{const input=body.querySelector('[data-amount]');if(!input.reportValidity())return;dispatch('withdraw',{amount:Number(input.value)});draw();wallet();return;}
    case 'cancelRequest':dispatch('revoke',{request:state.requests[Number(b.dataset.idx)].id});draw();wallet();return;
    case 'reset':openBox('Đặt lại bản thử','<p>Tạo lại 6 phiên và ví mô phỏng ban đầu?</p>'+button('start','Tạo lại phiên mẫu','au-main'));return;
    case 'start':state=seed(Date.now());index=0;filter='all';done('Đã tạo lại các phiên thử.');return;
  }
}
el.addEventListener('click',event=>{
 const b=event.target.closest('button[data-do]');
 if(!b||!el.contains(b))return;
 try{execute(b.dataset.do,b);}
 catch(error){done(error instanceof RuleError?error.message:'Vui lòng tải lại bản thử.');}
});
dialog.addEventListener('click',e=>{if(e.target===dialog)dialog.close()});
draw();
setInterval(()=>{if(!el.isConnected)return;if(advance(state,Date.now()))done('Đã cập nhật phiên hết giờ.');else tick()},1000);
