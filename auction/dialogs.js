// Optional dialogs. Keep the Sapo template small and regular bidding independent of these actions.
export function open(name,item,{make,button,p,pair,show,submit,labelOf,vnd,when,steps,state,sharePath,en,logged,login,ask,lock,problem,body,emailLabel}){
function range({low,high,setPrice}){
 const form=make('form'),error=p('');
 function field(name,value){
  const label=make('label',name),input=make('input');
  input.inputMode='numeric';input.placeholder='Không giới hạn';input.value=value===null?'':value.toLocaleString('vi-VN');
  label.append(input);form.append(label);return input
 }
 const from=field('Từ (₫)',low),to=field('Đến (₫)',high);
 const apply=make('button','Áp dụng','sl-btn');
 form.append(error,apply,button('Bỏ khoảng giá',()=>setPrice(null,null),'sl-btn sl-alt'));

 const read=input=>{
  const s=input.value.trim();
  return !s?null:/^(?:\d+|\d{1,3}(?:\.\d{3})+)$/.test(s)?Number(s.replaceAll('.','')):NaN
 };
 form.onsubmit=e=>{
  e.preventDefault();
  const a=read(from),b=read(to);
  if([a,b].some(x=>x!==null&&!Number.isSafeInteger(x)))error.textContent='Nhập số tiền bằng đồng, ví dụ 100.000.';
  else if(a!==null&&b!==null&&a>b)error.textContent='Giá thấp nhất không được cao hơn giá cao nhất.';
  else setPrice(a,b)
 };
 error.setAttribute('role','alert');error.className='sl-range-error';form.className='sl-range';
 show('Khoảng giá',p('Lọc theo giá đang hiển thị, bao gồm cả hai mốc.'),form)
}

function mail(saved=false){
 const t=(vi,english)=>en?english:vi;
 const title=t('Email khi bị vượt giá','Outbid emails');
 if(!logged)return show(title,p(t('Đăng nhập để thay đổi thông báo đấu giá.','Sign in to manage your auction alerts.')),login(t('Đăng nhập SCM','Sign in to SCM')));
 if(state.manager)return show(title,p(t('Thông báo này dành cho người đặt giá.','These alerts are for bidders.')));
 const prefs=state.outbidMail;
 if(typeof prefs?.enabled!=='boolean'||typeof prefs.available!=='boolean')
  return show(title,p(t('Chưa tải được cài đặt. Hãy đóng và cập nhật lại trang.','Settings could not be loaded. Close this window and refresh the page.')));
 const {enabled,available}=prefs;
 const status=make('div',undefined,'sl-state');
 status.setAttribute('role','status');
 if(saved)status.textContent=enabled?t('Đã bật email khi bị vượt giá.','Outbid emails turned on.'):t('Đã tắt email khi bị vượt giá.','Outbid emails turned off.');
 const copy=available?t('Khi có người vượt giá của bạn, email sẽ cho biết giá hiện tại, giờ chốt và đường dẫn đặt giá lại.','When you lose the lead, the email shows the current price, closing time and a link to bid again.')
  :t('SCM đang tạm dừng gửi email khi bị vượt giá.','Outbid emails are temporarily paused.');
 const rows=[p(copy),pair(t('Nhận thông báo','Email notifications'),enabled?t('Đang bật','On'):t('Đã tắt','Off'))];
 if(available&&state.email?.present)rows.push(p(emailLabel()));
 if(saved)rows.push(status);
 if(available||enabled){
  const save=button(enabled?t('Tắt thông báo','Turn off alerts'):t('Bật thông báo','Turn on alerts'),async()=>{
   if(save.disabled||!body.contains(save))return;
   const error=document.getElementById('sl-error');
   save.disabled=true;lock(true);status.hidden=true;error.textContent='';
   save.textContent=t('Đang lưu…','Saving…');
   try{
    const reply=await ask('outbidMail',{enabled:!enabled,lang:en?'en':'vi'},true);
    if(!body.contains(save))return;
    const next=reply.outbidMail;
    if(next?.enabled!==!enabled||typeof next.available!=='boolean')throw Error('service');
    state.outbidMail=next;
    mail(true);
   }catch(e){
    if(!body.contains(save))return;
    save.disabled=false;save.textContent=label;
    if(e.message==='session')problem(e);
    else error.textContent=t('Chưa xác nhận được thay đổi. Hãy thử lại.','The change could not be confirmed. Please try again.');
   }finally{lock(false)}
  },enabled?'sl-btn sl-alt':'sl-btn');
  const label=save.textContent;
  rows.push(save);
 }
 show(title,...rows)
}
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
 return {history,withdraw,recent,priceGuide,share,mail,range}[name](item)
}
