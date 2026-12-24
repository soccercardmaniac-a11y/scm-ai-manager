// Optional dialogs. Keep the Sapo template small and regular bidding independent of these actions.
export function open(name,item,{make,button,p,pair,show,submit,labelOf,vnd,when,steps,state,sharePath}){
function history(){
 const rows=state.wallet.history||[];
 const list=rows.map(r=>pair(r.name+(r.lot?' · '+r.lot:'')+' · '+when(r.at),r.amount?(r.amount>0?'+':'')+vnd(r.amount):r.held<0?vnd(-r.held)+' từ cọc':r.pending<0?vnd(-r.pending):'Đã ghi nhận'));
 for(const w of state.wallet.pending||[])list.unshift(button('Hủy yêu cầu rút '+vnd(w.amount),()=>submit('revoke',{reference:w.id}),'sl-link'));
 show('Lịch sử số dư cũ',...(list.length?list:[p('Bạn chưa có giao dịch nào.')]))
}
function withdraw(){
 const input=make('input');input.type='number';input.inputMode='numeric';input.required=true;input.min=1;input.max=state.wallet.free;input.value=Math.min(20000,state.wallet.free);input.setAttribute('aria-label','Số tiền rút');
 show('Yêu cầu rút tiền',pair('Khả dụng',vnd(state.wallet.free)),p('Số tiền muốn rút (đồng)'),input,p('Khoản này sẽ được giữ lại đến khi SCM đối soát. SCM sẽ liên hệ trực tiếp để xác nhận thông tin nhận tiền.'),button('Gửi yêu cầu rút',()=>{if(input.reportValidity())submit('withdraw',{amount:Number(input.value)})}))
}
function recent(item){
 const rows=(item.recentBids||[]).map(b=>pair((b.mine?'Bạn':'Người tham gia')+' · '+when(b.at),vnd(b.price)));
 show('Lịch sử trả giá',p(labelOf(item)),...(rows.length?rows:[p('Chưa có lượt trả giá nào.')]),p('Giá công khai sau mỗi lượt gần đây. Mức tối đa của mỗi người được giữ kín.'))
}
function priceGuide(){
 const table=make('table'),head=table.createTHead().insertRow();
 head.append(make('th','Giá hiện tại'),make('th','Bước giá'));
 const rows=table.createTBody();
 steps.forEach(([limit,amount],i)=>{
  const label=(i?'Từ '+vnd(steps[i-1][0]):'')+(limit===Infinity?'':(i?' đến dưới ':'Dưới ')+vnd(limit));
  const row=rows.insertRow();row.append(make('td',label),make('td',vnd(amount)))
 });
 show('Bảng bước giá',p('Lượt đầu tối thiểu bằng giá khởi điểm. Với phiên khởi điểm 0₫, lượt đầu từ 1.000₫. Các lượt cạnh tranh tiếp theo cần đạt giá hiện tại cộng một bước.'),table,p('Bạn có thể nhập mức tối đa cao hơn bất kỳ, tính theo đồng. Nếu đang dẫn đầu, bạn có thể nâng mức tối đa mà giá công khai vẫn giữ nguyên.'))
}
function share(i){
 const url='https://scmhobbystore.com'+sharePath(i.shareCode);
 const title=labelOf(i)+' | SCM Hobby Store';
  const field=make('input'),result=p('');
  field.readOnly=true;field.value=url;field.setAttribute('aria-label','Liên kết phiên đấu giá');
  field.onclick=()=>field.select();
  result.setAttribute('role','status');
  const copy=button('Sao chép liên kết',async()=>{
   try{
    await navigator.clipboard.writeText(url);
    result.textContent='Đã sao chép liên kết.'
   }catch{
    field.focus();field.select();result.textContent='Hãy sao chép đường dẫn đã chọn.'
   }
  });
  show('Chia sẻ phiên đấu giá',make('h3',labelOf(i)),field,copy,result);
  if(navigator.share)copy.after(button('Chia sẻ qua ứng dụng',async()=>{
   try{await navigator.share({title,text:labelOf(i),url})}
   catch(e){if(e.name!=='AbortError')result.textContent='Bạn có thể sao chép liên kết ở trên.'}
  },'sl-btn sl-alt'))
}
 return {history,withdraw,recent,priceGuide,share}[name](item)
}
