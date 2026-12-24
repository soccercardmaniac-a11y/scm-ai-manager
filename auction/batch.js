// Loaded on demand. Selections, maxima and results never leave the member's tab
// except for the authenticated, explicitly confirmed offer request.
export function mount({root,lots,modal,body,pick,make,p,pair,button,show,labelOf,vnd,when,allowed,cap,en,ask,paint,problem,positionOf,paymentHours,choose,link,validCode,sharePath,toggle,get,redraw,lock}){
 const T=(vi,english)=>en?english:vi;
 const max=20, selected=new Map();
 let selecting=false, sending=false, generation=0;
 const style=make('style',__BATCH_CSS__);
 const dock=make('section',undefined,'sb-dock'),count=make('strong'),hint=make('span');
 root.append(style);
 const resetLabel=toggle.textContent;
 const cancel=button(T('Hủy','Cancel'),()=>{reset();redraw()},'sl-link');
 const next=button(T('Nhập giá','Set max bid'),()=>edit(),'sl-btn');next.id='sl-batch-open';
 const lead=make('div');lead.append(count,hint);
 count.setAttribute('role','status');
 dock.hidden=true;dock.append(lead,cancel,next);lots.after(dock);
 function display(){
  const n=selected.size;
  next.disabled=!n;
  count.textContent=T('Đã chọn '+n+'/'+max+' phiên',n+'/'+max+' selected');
  hint.textContent=n===max?T('Đã đủ 20 phiên','Selection full'):T('Một mức tối đa cho mỗi phiên','One maximum per auction');
  for(const input of lots.querySelectorAll('.sl-batch-pick')){
   const card=input.closest('[data-lot]');
   input.checked=selected.has(card.dataset.lot);
   input.disabled=!input.checked&&n>=max;
   card.classList.toggle('sb-selected',input.checked)
  }
 }
 function mode(value){
  selecting=value;dock.hidden=!value;
  toggle.textContent=value?T('Hủy chọn','Cancel selection'):resetLabel;
  toggle.setAttribute('aria-pressed',String(value));
  lots.classList.toggle('sb-selecting',value);
  if(!value){
   selected.clear();
   for(const check of lots.querySelectorAll('.sb-check'))check.remove();
   for(const card of lots.querySelectorAll('.sb-selected'))card.classList.remove('sb-selected')
  }
  display()
 }
 function reset(){generation++;mode(false)}
 function sync(list){
  if(!selecting)return;
  if(toggle.hidden||get()?.manager){reset();return}
  const byId=new Map(list.map(i=>[i.id,i]));
  for(const card of lots.querySelectorAll('article[data-lot]')){
   const i=byId.get(card.dataset.lot);
   if(!i||!allowed(i))continue;
   const label=make('label',undefined,'sb-check');
   const input=make('input',undefined,'sl-batch-pick');input.type='checkbox';
   label.onclick=e=>e.stopPropagation();
   input.setAttribute('aria-label',T('Chọn ','Select ')+labelOf(i));
   input.onchange=()=>{
    if(!input.checked)selected.delete(i.id);
    else if(selected.size<max&&allowed(i))selected.set(i.id,i);
    display()
   };
   label.append(input);card.append(label)
  }
  display()
 }
 function toggleMode(){mode(!selecting);redraw()}
 function titleCell(i){
  const name=make('th');name.scope='row';name.dataset.slRaw='';
  name.textContent=labelOf(i);
  if(validCode(i.shareCode)){
   const a=link('#'+i.shareCode+' ↗',sharePath(i.shareCode),'sb-item-link');
   a.target='_blank';a.rel='noopener noreferrer';
   a.setAttribute('aria-label',T('Xem chi tiết ','View details for ')+labelOf(i));
   name.append(a)
  }
  return name
 }
 function table(labels){
  const el=make('table',undefined,'sb-table'),head=el.createTHead().insertRow();
  for(const text of labels){
   const th=make('th',text);th.scope='col';head.append(th)
  }
  el.createTBody();return el
 }
 function rowsNow(picks){
  const byId=new Map(get().lots.map(i=>[i.id,i]));
  return Array.from(picks,([lot,old])=>{
   const current=byId.get(lot);
   return {item:current||old,ready:!!current&&allowed(current)&&(picks===selected||positionOf(current)==='outbid')}
  })
 }
 const unavailable=T('Không còn nhận giá','Unavailable');
 function edit(seed='',picks=selected){
  const again=picks!==selected;
  if(!picks.size||sending||(again?!modal.open:!selecting))return;
  const rows=rowsNow(picks);
  const form=make('form',undefined,'sb-form'),input=make('input'),label=make('label',T('Giá tối đa cho mỗi phiên (đồng)','Maximum per auction (VND)'));
  label.htmlFor=input.id='sl-batch-max';input.type='text';input.inputMode='numeric';input.maxLength=14;
  input.autocomplete='off';input.placeholder='100.000';input.value=seed;
  input.setAttribute('aria-describedby','sl-error sb-explain');
  const help=p(T('Mức này áp dụng riêng cho từng phiên. SCM tự tăng giá vừa đủ để dẫn đầu.','Each auction uses this limit independently. SCM bids just enough to keep you ahead.'));
  if(again){
   label.textContent=T('Giá tối đa mới cho mỗi phiên (đồng)','New maximum per auction (VND)');
   help.textContent=T('Đã chọn '+rows.length+' phiên bạn đang thua trong bảng kết quả. Các phiên đang thắng được giữ nguyên.',
    'Selected '+rows.length+' outbid '+(rows.length===1?'auction':'auctions')+' from these results. Your winning bids are unchanged.')
  }
  help.id='sb-explain';
  const review=make('button',T('Xem lại giá','Review bids'),'sl-btn');review.type='submit';
  const preview=table([T('Phiên đã chọn','Selected auctions'),T('Đặt từ','Minimum'),T('Bỏ','Remove')]);
  for(const {item:i,ready} of rows){
   const row=preview.tBodies[0].insertRow(),cell=make('td');
   const remove=button('×',()=>{
    picks.delete(i.id);
    if(!again)display();
    if(!picks.size)modal.close();else edit(input.value,picks)
   },'sb-remove');
   remove.setAttribute('aria-label',T('Bỏ chọn ','Deselect ')+labelOf(i));
   cell.append(remove);row.append(titleCell(i),make('td',ready?vnd(i.next):unavailable),cell)
  }
  const total=make('div',undefined,'sb-estimate');
  total.setAttribute('role','status');
  const read=()=>{
   const raw=input.value.trim();
   if(!/^(?:\d+|\d{1,3}(?:\.\d{3})+)$/.test(raw))return;
   const n=Number(raw.replaceAll('.',''));
   if(Number.isSafeInteger(n)&&n>0&&n<=cap)return n
  };
  input.oninput=()=>{
   pick('error').textContent='';
   const n=read(),k=n?rows.filter(r=>!skip(r,n)).length:0;
   total.textContent=n?k+' × '+vnd(n)+' = '+vnd(k*n):'';
  };
  input.onblur=()=>{const n=read();if(n)input.value=n.toLocaleString('vi-VN')};
  form.append(label,input,help,total,review,preview);
  form.onsubmit=event=>{
   event.preventDefault();
   const n=read();
   if(!n){
    pick('error').textContent=T('Nhập số tiền nguyên từ 1₫ đến ','Enter a whole amount from 1₫ to ')+vnd(cap)+'.';
    input.focus();return
   }
   reviewBids(rows,n,picks)
  };
  show(again?T('Đặt giá lại','Bid again'):resetLabel,form);input.oninput();input.focus({preventScroll:true})
 }
 function skip({item:i,ready},n){
  if(!ready||!allowed(i))return unavailable;
  if(i.myMax>=n)return T('Giữ mức tối đa cũ','Existing max retained');
  if(i.next>n)return T('Cần ít nhất ','Minimum ')+vnd(i.next);
  return ''
 }
 function reviewBids(rows,n,picks){
  const check=rows.map(r=>({...r,reason:skip(r,n)}));
  const items=check.filter(r=>!r.reason).map(({item:i})=>({lot:i.id,version:i.bids}));
  const k=items.length;
  const summary=pair(T('Tối đa nếu thắng cả '+k+' phiên','Maximum if you win all '+k),vnd(n*k));
  summary.classList.add('sb-total');
  const preview=table([T('Sản phẩm','Auction'),T('Giá hiện tại','Price'),T('Mức tối đa','Max bid')]);
  for(const {item:i,reason} of check){
   const cell=make('td',reason?T('Bỏ qua','Skipped'):vnd(n),reason?'sb-warn':'sb-blue');
   if(reason)cell.append(make('small',reason));
   const current=make('td',vnd(i.price));
   if(i.myMax)current.append(make('small',T('Đã đặt ','Your max ')+vnd(i.myMax)));
   preview.tBodies[0].insertRow().append(titleCell(i),current,cell)
  }
  const modify=button(T('Sửa giá và danh sách','Edit amount or selection'),()=>edit(n.toLocaleString('vi-VN'),picks),'sl-btn sl-alt');
  if(!k){
   show(T('Chưa có phiên đủ điều kiện','No eligible auctions'),p(T('Chưa gửi lượt đặt nào. Hãy xem lại mức tối thiểu.','No bids sent. Review the minimum amounts.')),preview,modify);
   return
  }
  const confirm=button(T('Xác nhận đặt giá · '+k+' phiên','Confirm bids · '+k),()=>{
   if(sending||!confirm.isConnected||!modal.open||(picks===selected&&!selecting))return;
   const request={key:crypto.randomUUID(),terms:'responsibility-v1',items,price:n};
   send(request,check)
  });confirm.id='sl-batch-confirm';
  const hours=[...new Set(check.filter(r=>!r.reason).map(r=>paymentHours(r.item)))];
  const due=hours.map(h=>h+T(' giờ',' hours')).join(' / ');
  const terms=make('div',undefined,'sb-terms');
  terms.append(p(T('Bạn cam kết thanh toán giá chốt của từng phiên thắng trong '+due+' kể từ khi chốt. Phí giao hàng tính riêng.','You agree to pay the final price of each win within '+due+' of closing. Shipping is separate.')),
   make('strong',T('Nếu bạn không thanh toán đúng hạn, SCM sẽ khóa quyền đấu giá vĩnh viễn sau khi đối soát.','SCM will permanently revoke bidding privileges after verifying a missed payment.')));
  const notes=p(T('Phiên đổi giá hoặc hết giờ sẽ được bỏ qua. Các lượt đã đặt trước vẫn có hiệu lực.','Changed or closed auctions will be skipped. Previous bids remain in effect.'));
  show(T('Xác nhận giá hàng loạt','Review bulk bids'),pair(T('Tối đa mỗi phiên','Maximum per auction'),vnd(n)),summary,notes,preview,terms,confirm,modify);
  modify.focus({preventScroll:true})
 }
 function reasonFor(code){
  switch(code){
   case 'price':return T('Giá vừa thay đổi','Bid changed');
   case 'closed':return T('Đã đóng','Closed');
   case 'owner_bid':return T('Phiên của bạn','Your listing');
   case 'review':return T('Tạm dừng nhận giá','Bidding paused');
   default:return unavailable
  }
 }
 function status(i){
  if(i?.winner)return ['won',T('Đã thắng','Won')];
  if(!i||i.paused)return ['unknown',T('Đang cập nhật','Updating')];
  if(['won','paid','expired'].includes(i.status))return ['lost',T('Không thắng','Didn’t win')];
  const current=positionOf(i);
  if(current==='winning')return [current,T('Đang thắng','Winning')];
  if(current==='outbid')return [current,T('Đang thua','Outbid')];
  return ['unknown',T('Đang cập nhật','Updating')]
 }
 // A price skip can still have an earlier bid. Never infer a successful
 // submission from an unconfirmed result or include unrelated auctions.
 function outbidRows(check,receipts,live){
  const picks=new Map();
  for(const {item,reason} of check){
   const row=live.get(item.id),receipt=receipts.get(item.id);
   const known=receipt?.accepted===true||(receipt?.accepted===false&&receipt.error==='price')||
    (reason&&reason!==unavailable);
   if(known&&row&&!row.winner&&allowed(row)&&positionOf(row)==='outbid')picks.set(row.id,row)
  }
  return picks
 }
 function results(check,receipts,price,emptyRetry=false){
  const live=new Map(get().lots.map(i=>[i.id,i]));
  const el=table([T('Sản phẩm','Auction'),T('Giá hiện tại','Price'),T('Kết quả','Result')]);
  el.id='sl-batch-results';
  const counts=new Map();
  for(const {item,reason} of check){
   const i=live.get(item.id),receipt=receipts.get(item.id);
   const [tag,text]=reason||receipt?.accepted===false?['skipped',T('Bỏ qua','Skipped')]:receipt?.accepted?status(i):['unknown',T('Chưa xác nhận','Unconfirmed')];
   const cell=make('td',undefined,'sb-'+tag);
   cell.append(make('span',text));
   if(tag==='skipped'){
    cell.append(make('small',reason||reasonFor(receipt?.error)));
    if(i&&positionOf(i))cell.append(make('small',status(i)[1]))
   }
   if(tag==='unknown'&&!receipt)cell.append(make('small',T('Kiểm tra Của tôi','Check My bids')));
   const row=el.tBodies[0].insertRow();row.dataset.resultLot=item.id;
   row.append(titleCell(item),make('td',i?vnd(i.price):'—'),cell);
   counts.set(text,(counts.get(text)||0)+1)
  }
  const summary=make('div',undefined,'sb-summary');
  for(const [text,n] of counts)summary.append(make('strong',text+' · '+n));
  const n=outbidRows(check,receipts,live).size;
  const retry=button(T('Bid lại tất cả phiên đang thua','Bid again on all outbid items')+' ('+n+')',()=>update(true));
  retry.id='sl-batch-rebid';
  const refresh=button(T('Cập nhật kết quả','Refresh results'),()=>update(false),'sl-btn sl-alt');
  const close=button(T('Xong','Done'),()=>modal.close(),n?'sl-btn sl-alt':'sl-btn');
  async function update(rebid){
   if(sending||!el.isConnected||!modal.open)return;
   const stamp=generation;
   sending=true;lock(true);retry.disabled=refresh.disabled=close.disabled=true;
   const action=rebid?retry:refresh,original=action.textContent;
   action.textContent=T('Đang kiểm tra các phiên…','Checking auctions…');
   pick('error').textContent='';
   try{
    const s=await ask('view',{},true);
    if(generation!==stamp||!modal.open)return;
    paint(s)
   }catch(e){if(stamp===generation)problem(e);return}
   finally{
    sending=false;lock(false);action.textContent=original;
    retry.disabled=refresh.disabled=close.disabled=false
   }
   if(rebid){
    const picks=outbidRows(check,receipts,new Map(get().lots.map(i=>[i.id,i])));
    if(picks.size)return edit('',picks)
   }
   results(check,receipts,price,rebid)
  }
  show(T('Kết quả đặt giá','Bid results'),summary,
   p(T('Giá tối đa mỗi phiên ','Maximum per auction ')+vnd(price)+' · '+when(get().now)),
   ...(n?[retry]:emptyRetry?[p(T('Không còn phiên đang thua đủ điều kiện đặt lại.','No outbid auctions are still eligible.'))]:[]),
   el,p(T('Thứ hạng có thể thay đổi đến khi chốt. Cập nhật kết quả chỉ kiểm tra lại, không đặt giá thêm.','Positions can change until closing. Refreshing never sends another bid.')),refresh,close);
  close.focus({preventScroll:true})
 }
 async function send(request,check){
  const stamp=generation;
  sending=true;lock(true);
  show(T('Đang ghi nhận giá…','Submitting bids…'),p(T('Vui lòng giữ trang này mở.','Please keep this page open.')));
  try{
   // Renew the store proof even inside the normal 45s cache window, binding
   // the confirmation to the same signed-in customer as the selection.
   const next=await ask('offerBatch',request,true);
   if(stamp!==generation||!modal.open)return;
   const receipts=new Map((next.offerResults||[]).map(r=>[r.lot,r]));
   mode(false);paint(next);results(check,receipts,request.price)
  }catch(e){
   if(stamp!==generation)return;
   if(e.message==='session'){problem(e);return}
   const rejected=['email_required','phone_required','email_unavailable','auction_banned','owner_bid','offline','terms','invalid','slow','price'].includes(e.message);
   // A timeout can occur after commit. Do not infer acceptance from the
   // current maximum (an earlier bid could match) or issue another POST.
   if(rejected){
    show(T('Chưa gửi được lượt đặt','Bids not submitted'),button(T('Đóng và cập nhật','Close and refresh'),()=>modal.close()));
    problem(e);return
   }
   mode(false);redraw();
   show(T('Chưa xác nhận được kết quả','Unable to confirm results'),
    p(T('Một số giá có thể đã được ghi nhận. Hãy kiểm tra mức tối đa ở Của tôi trước khi đặt lại.','Some bids may have been recorded. Check your maximum bids in My bids before bidding again.')),
    button(T('Kiểm tra Của tôi','Check My bids'),()=>{modal.close();choose('mine',true)}))
  }finally{sending=false;lock(false)}
 }
 return {sync,toggle:toggleMode,reset}
}
