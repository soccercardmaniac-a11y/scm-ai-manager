// Private account view. Images are only fetched from the two approved card CDNs.
// No customer, card, enquiry or proof is written to browser storage.
;(()=>{
 'use strict';
 if(!member || self!==top)return;
 const onStack=/^\/dau-gia\/?$/.test(location.pathname)&&new URLSearchParams(location.search).get('kho')==='1';
 if(!onStack&&!/^\/account\/?$/.test(location.pathname))return;
 const t=(vi,eng)=>en?eng:vi, hash='#scm-vault';
 const el=(tag,txt='',cls='')=>{const e=document.createElement(tag);e.textContent=txt;if(cls)e.className=cls;return e};
 const link=(href,txt,cls='')=>{const a=el('a',txt,cls);a.href=href;return a};
 const entry=link('/account'+(en?'?lang=en':'')+hash,t('Kho thẻ & bộ sưu tập','Vault & collection'));
 const nav=document.querySelector('#sc89 .ca-nav .ca-list,.col-left-ac .block-account ul');
 if(onStack){
  entry.style.cssText='display:block;width:fit-content;margin:14px auto 0;padding:9px 15px;border:1px solid #cadced;color:#095db8;background:white;border-radius:10px;font-size:14px;font-weight:600';
  const anchor=document.querySelector('#sl-root,#scm-auction-root,main,header');
  if(anchor&&anchor.tagName!=='HEADER')anchor.before(entry);else if(anchor)anchor.after(entry);else document.body.prepend(entry);
  return
 }
 if(nav){
  const row=el('li');
  const icon=d=>{const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),p=document.createElementNS(svg.namespaceURI,'path');
   for(const [k,v] of Object.entries({viewBox:'0 0 24 24',width:20,height:20,fill:'none',stroke:'currentColor','stroke-width':1.8,'stroke-linejoin':'round','stroke-linecap':'round','aria-hidden':'true'}))svg.setAttribute(k,v);
   p.setAttribute('d',d);svg.append(p);return svg};
  entry.prepend(icon('M7 3h13v16H7zM3 7v15h13M10 7h7M10 11h4'));entry.append(icon('m9 6 6 6-6 6'));
  row.append(entry);nav.prepend(row)
 }else{
  entry.style.cssText='display:block;width:fit-content;margin:14px auto;color:#095db8;font-weight:600';
  (document.querySelector('main')||document.body).prepend(entry)
 }
 const host=el('div'),root=host.attachShadow({mode:'closed'}),dlg=el('dialog'),style=el('style');
 style.textContent=`
 *{box-sizing:border-box}dialog{background:#f2f6fa;border:none;padding:0;color:#0b203e;width:min(980px,96vw);max-width:96vw;max-height:94vh;max-height:94dvh;overflow:auto;overscroll-behavior:contain;border-radius:18px;font:14px/1.45 system-ui,sans-serif;box-shadow:0 24px 76px #081c3f44}dialog::backdrop{background:#051a36a8}
 button,input,select,a{font:inherit;min-width:0;color:inherit}button,select,input,.action{border-radius:9px;background:white;border:1px solid #cfdeed;padding:9px 12px;min-height:40px}
 button,.action,a{cursor:pointer;font-weight:600;text-decoration:none;color:#0a55ad}button:hover,.action:hover{background:#ebf4ff}button:disabled{opacity:.65;cursor:wait}
 button[aria-pressed=true],.main,.main:hover{background:#075ac3;color:white;border-color:#075ac3}
 :focus-visible{outline:3px solid #2b99e9;outline-offset:2px}h2,h3,p{margin:0}h2{font-size:21px;letter-spacing:-.5px}h3{font-size:15px;line-height:1.4;overflow-wrap:anywhere}p,small{color:#516884;font-size:13px;overflow-wrap:anywhere}
 .head,.bar{display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap}.head{background:white;position:sticky;top:0;z-index:1;border-bottom:1px solid #dce7f1;padding:14px 20px}
 .head small{font-size:11px;letter-spacing:1.4px;color:#0653ad;font-weight:750}.head button{font-size:20px;line-height:1;padding:6px 12px}
 .body{padding:18px;display:grid;gap:14px;grid-template-columns:minmax(0,1fr)}.bar{justify-content:flex-start}.tools input{flex:1 1 220px}.tools select{flex:1 0 145px;max-width:100%}
 .info{background:#e3efff;color:#154981;padding:12px 14px;border-radius:10px}.list{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,370px),1fr));gap:12px}
 article,form,.empty{border:1px solid #dce7ef;background:white;padding:15px;border-radius:14px;display:grid;gap:12px;align-content:start;grid-template-columns:minmax(0,1fr)}
 .line{display:grid;grid-template-columns:85px minmax(0,1fr);gap:14px;align-items:center}.desc{display:grid;gap:5px}
 .pic{background:linear-gradient(145deg,#e9eff7,#f5f9fc);border-radius:8px;display:grid;place-items:center;min-height:110px;font-weight:800;color:#647f9b;letter-spacing:1px}.pic img{width:100%;height:118px;object-fit:contain}
 .badge{display:block;align-self:start;width:fit-content;padding:4px 9px;font-size:12px;font-weight:650;color:#055e59;background:#dff7ef;border-radius:6px}article button{font-size:13px;padding:7px 10px}
 label{display:grid;gap:4px;font-weight:600}input{font-weight:400}form{max-width:550px;margin:auto;width:100%}.warn{color:#a23629}
 @media(max-width:600px){.head{padding:11px 12px}.body{padding:12px;gap:10px}.bar{gap:6px}.bar>*{font-size:13px}.tools input{width:100%;flex-basis:100%}.tools select{flex-basis:110px;width:40%}article{padding:12px}.line{grid-template-columns:70px minmax(0,1fr);gap:10px}input,select,.tools input{font-size:16px}h2{font-size:18px}}
 `;
 const btn=(txt,cb,cls='')=>{const b=el('button',txt,cls);b.type='button';b.onclick=cb;return b};
 const head=el('div','','head'),brand=el('div'),body=el('div','','body'),close=btn('×',()=>dlg.close());
 brand.append(el('small','SCM VAULT'),el('h2',entry.textContent));close.setAttribute('aria-label',t('Đóng','Close'));
 head.append(brand,close);dlg.append(head,body);dlg.setAttribute('aria-label',entry.textContent);
 root.append(style,dlg);document.body.append(host);
 const statuses={
  asked:t('Đã gửi yêu cầu grading','Grading requested'),seen:t('SCM đã tiếp nhận','Received by SCM'),closed:t('Đã tư vấn','Consultation complete'),
  declined:t('Chưa thể tiếp nhận','Unable to assist'),cancelled:t('Đã hủy yêu cầu','Request cancelled')
 };
 const stage=x=>x.delivery==='sent'||x.state==='collected'?'done':x.delivery||x.state==='requested'?'shipping':x.preorder||!x.ready?'waiting':'kept';
 const captions={kept:t('Đang giữ tại SCM','In Keep Stack'),shipping:t('Đang xử lý giao nhận','Fulfillment in progress'),done:t('Đã gửi hoặc đã nhận','Sent or collected'),waiting:t('Chờ xác nhận hàng về','Awaiting arrival confirmation')};
 const date=n=>new Date(n*1000).toLocaleDateString(en?'en-GB':'vi-VN',{timeZone:'Asia/Ho_Chi_Minh'});
 const money=n=>n.toLocaleString('vi-VN')+'₫';
 const normalize=v=>v.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/đ/g,'d');
 const select=(name,options,val)=>{const s=el('select');s.setAttribute('aria-label',name);for(const [value,txt] of options)s.add(new Option(txt,value));s.value=val;return s};
 let active='stack',items=[],cards=[],inbox=[],owner=false,sort='new',query='',filter='',more=false,page=1,busy=false,generation=0;
 function clear(){items=[];cards=[];inbox=[];owner=false;query='';filter='';more=false;page=1;active='stack'}
 function finish(){generation++;busy=false;clear();body.replaceChildren();if(location.hash===hash)history.replaceState(history.state,'',location.pathname+location.search)}
 dlg.addEventListener('close',finish);
 window.addEventListener('pagehide',()=>{if(dlg.open){dlg.close();finish()}});
 function open(){if(!dlg.open){clear();dlg.showModal();reload()}}
 window.addEventListener('hashchange',()=>{if(location.hash===hash)open();else if(dlg.open)dlg.close()});
 entry.addEventListener('click',e=>{if(!e.metaKey&&!e.ctrlKey&&!e.shiftKey&&!e.altKey){e.preventDefault();if(location.hash!==hash)history.pushState(history.state,'',hash);open()}});
 const alertBox=txt=>{const n=el('div',txt,'info');n.setAttribute('role','status');return n};
 async function work(job){
  if(busy||!dlg.open)return;
  busy=true;const id=++generation;
  body.replaceChildren(alertBox(t('Đang cập nhật…','Updating…')));
  try{
   const commit=await job(()=>id===generation&&dlg.open);
   if(id===generation&&dlg.open&&commit)commit()
  }catch(e){
   if(id===generation&&dlg.open){
    clear();
    body.replaceChildren(alertBox(t('Chưa xác nhận được dữ liệu. Hãy tải lại kho trước khi thao tác tiếp.','Could not verify your data. Reload before trying again.')),btn(t('Tải lại kho','Reload'),()=>reload()))
   }
  }finally{if(id===generation)busy=false}
 }
 async function load(ok,notice='',next=false){
  const p=next?page+1:1,r=await privateCall('vaultLoad',{page:p});
  if(!ok())return;
  const requests=r.owner&&active==='inbox'?(await privateCall('vaultInbox')).requests:[];
  return ()=>{
   inbox=requests;page=p;owner=!!r.owner;more=r.more;
   if(!next){cards=r.cards;items=[]}
   const known=new Set(items.map(key));
   for(const x of r.items)if(!known.has(key(x)))items.push({...x,page:p});
   render(notice)
  }
 }
 const reload=()=>work(ok=>load(ok));
 const mutate=(op,fields,msg)=>work(async ok=>{await privateCall(op,fields);if(ok())return load(ok,msg)});
 const key=x=>x.token+':'+x.pos;
 const action=(x,s)=>mutate('vaultStage',{id:x.id,stage:s},statuses[s]);
 function picture(x){
  const p=el('div','SCM','pic');
  if(/^https:\/\/(?:bizweb\.dktcdn\.net\/100\/731\/089\/products\/|scm-ai-manager\.onrender\.com\/scm\/auction\/media\/)/.test(x.image||'')){
   const img=el('img');img.loading='lazy';img.alt=x.name;img.referrerPolicy='no-referrer';img.onerror=()=>{p.textContent='SCM'};img.src=x.image;p.replaceChildren(img)
  }
  return p
 }
 function tile(x){
  const card=el('article'),line=el('div','','line'),d=el('div','','desc'),bar=el('div','','bar');
  if(active==='stack')d.append(el('span',captions[stage(x)],'badge'));
  if(active==='inbox')d.append(el('span',statuses[x.stage],'badge'));
  d.append(el('h3',x.name));
  if(x.variant||x.detail)d.append(el('p',x.variant||x.detail));
  d.append(el('p',[x.number,date(x.created),x.quantity?'× '+x.quantity:''].filter(Boolean).join(' · ')));
  if(x.price!=null)d.append(el('strong',x.gift?t('Quà tặng','Gift'):money(x.price)+(x.quantity>1?t(' / món',' each'):'')));
  if(active==='inbox')card.append(d);else{line.append(picture(x),d);card.append(line)}
  if(active==='stack'){
   const ref={token:x.token,pos:x.pos};
   if(x.copied)d.append(el('small',t('Đã lưu vào bộ sưu tập','In collection')));
   else bar.append(btn(t('+ Bộ sưu tập','+ Collection'),()=>mutate('vaultCopy',{...ref,page:x.page},t('Đã lưu thẻ. Vị trí hàng trong Stack giữ nguyên.','Added to collection. Stack unchanged.'))));
   if(x.mayAsk)bar.append(btn(t('Gửi SCM Grading','SCM Grading'),()=>{
    if(confirm(t('Gửi yêu cầu tư vấn chấm điểm cho thẻ này? SCM sẽ xác minh hàng và báo phí trước. Chưa phát sinh phí, không tự gửi thẻ hoặc giữ chỗ.','Request grading advice? SCM will check the card and quote fees first. No charge, shipment or hold.')))mutate('vaultAsk',ref,statuses.asked)
   }));
   if(x.enquiry){
    d.append(el('small',statuses[x.enquiry.stage]));
    if(x.enquiry.stage==='asked')bar.append(btn(t('Hủy yêu cầu grading','Cancel grading request'),()=>action(x.enquiry,'cancelled')))
   }
  }else if(active==='cards'){
   bar.append(btn(t('Sửa','Edit'),()=>edit(x)),btn(t('Bỏ khỏi bộ sưu tập','Remove from collection'),()=>{
    if(confirm(t('Bỏ bản ghi cá nhân này? Hàng trong Stack và đơn gốc được giữ nguyên.','Remove this personal record? Stack and orders are unaffected.')))mutate('vaultRemove',{id:x.id,rev:x.rev},t('Đã bỏ khỏi bộ sưu tập.','Removed from collection.'))
   },'warn'))
  }else{
   if(x.stale)d.append(el('small',t('Kiểm tra lại trạng thái đơn','Review order status'),'warn'));
   else if(x.stage==='asked')bar.append(btn(t('Tiếp nhận','Acknowledge'),()=>action(x,'seen')));
   else bar.append(btn(t('Đã tư vấn','Consulted'),()=>action(x,'closed')));
   bar.append(btn(t('Từ chối','Decline'),()=>action(x,'declined'),'warn'))
  }
  if(bar.childElementCount)card.append(bar);
  return card
 }
 function render(notice=''){
  const tabs=el('div','','bar'),tools=el('div','','bar tools'),list=el('div','','list'),count=el('p');
  body.replaceChildren(tabs);
  if(notice)body.append(alertBox(notice));
  for(const [id,name] of [['stack','Keep Stack'],['cards',t('Bộ sưu tập','Collection')],...(owner?[['inbox',t('Yêu cầu grading','Grading requests')]]:[])]){
   const b=btn(name,()=>{
    if(id===active)return;
    active=id;filter=query='';
    if(active==='inbox')work(async()=>{const r=await privateCall('vaultInbox');return ()=>{inbox=r.requests;render()}});else render()
   });b.setAttribute('aria-pressed',String(id===active));tabs.append(b)
  }
  tabs.append(btn(t('Làm mới','Refresh'),()=>reload()));
  if(active==='stack'){
   tabs.append(link('/dau-gia?kho=1'+(en?'&lang=en':''),t('Yêu cầu giao hàng','Request delivery'),'action'));
   body.append(el('p',t('Lưu bản sao vào bộ sưu tập để xem lại sau khi nhận hàng. Giá mua chỉ hiện khi xác minh được.','Save a copy to keep after delivery. Only verified prices are displayed.')))
  }else if(active==='cards'){
   tabs.append(btn(t('+ Thêm thẻ','+ Add card'),()=>edit(), 'main'));
   body.append(el('p',t('Bộ sưu tập riêng tư. Thao tác tại đây chỉ thay đổi danh sách cá nhân.','Private collection. Changes here apply only to your personal list.')))
  }else body.append(el('p',t('Xác minh đúng thẻ, tình trạng hàng và sự đồng ý của khách trước khi nhận chấm. Các nút chỉ cập nhật trạng thái tư vấn.','Verify the card, custody and consent before grading. These actions only update consultations.')));
  const search=el('input');search.type='search';search.placeholder=t('Tìm tên thẻ, phiên bản, mã đơn','Card, edition, order');search.setAttribute('aria-label',search.placeholder);search.value=query;
  const by=select(t('Sắp xếp','Sort'),[['new',t('Mới nhất','Newest')],['old',t('Cũ nhất','Oldest')],['name','A – Z'],...(active!=='inbox'?[['high',t('Giá giảm dần','Price high to low')],['low',t('Giá tăng dần','Price low to high')]]:[])],active==='inbox'&&['low','high'].includes(sort)?'new':sort);
  tools.append(search);
  if(active==='stack'){
   const state=select(t('Trạng thái','State'),[['',t('Mọi trạng thái','All statuses')],...Object.entries(captions)],filter);
   state.onchange=()=>{filter=state.value;show()};tools.append(state)
  }
  tools.append(by);body.append(tools,count,list);
  function show(){
   const pool=active==='stack'?items:active==='cards'?cards:inbox;
   const result=pool.filter(x=>(!filter||filter===stage(x))&&normalize([x.name,x.detail,x.variant,x.number].filter(Boolean).join(' ')).includes(normalize(query.trim())));
   const cmp=(a,b)=>by.value==='name'?a.name.localeCompare(b.name,'vi'):by.value==='new'?b.created-a.created:by.value==='old'?a.created-b.created:
    a.price==null?Number(b.price!=null):b.price==null?-1:(a.price-b.price)*(by.value==='high'?-1:1);
   result.sort(cmp);list.replaceChildren();
   let n=0;
   const append=()=>{const chunk=result.slice(n,n+36);list.append(...chunk.map(tile));n+=chunk.length;
    if(n<result.length){const moreBtn=btn(t('Xem thêm','Show more'),()=>{moreBtn.remove();append()});list.append(moreBtn)}
   };append();
   count.textContent=result.length+' / '+pool.length+t(' mục',' entries')+(active==='stack'&&more?t(' đã tải',' loaded'):'');
   if(!result.length)list.append(el('p',pool.length?t('Không có kết quả phù hợp.','No matching entries.'):active==='stack'?t('Chưa có hàng trong Keep Stack.','No Keep Stack purchases yet.'):active==='cards'?t('Thêm thẻ đầu tiên hoặc lưu từ Keep Stack.','Add your first card or save from Keep Stack.'):t('Không còn yêu cầu đang chờ.','No open requests.'),'empty'))
  }
  search.oninput=()=>{query=search.value;show()};by.onchange=()=>{sort=by.value;show()};show();
  if(active==='stack'&&more)body.append(btn(t('Tải thêm đơn trong Stack','Load more orders'),()=>work(ok=>load(ok,'',true))))
 }
 function edit(card){
  const form=el('form');form.append(el('h3',card?t('Sửa thẻ','Edit card'):t('Thêm thẻ cá nhân','Add a card')));
  const field=(label,initial,max,numeric=false)=>{const l=el('label',label),input=el('input');input.value=initial??'';
   if(numeric){input.type='number';input.min='0';input.max=String(max);input.step='1'}else{input.maxLength=max;input.pattern='[^<>]+'}
   l.append(input);form.append(l);return input};
  const name=field(t('Tên thẻ','Card title'),card?.name,240),detail=field(t('Phiên bản, serial hoặc điểm','Edition, serial or grade'),card?.detail,180),qty=field(t('Số lượng','Quantity'),card?.quantity??1,999,true),price=field(t('Giá mua mỗi thẻ (đồng, tùy chọn)','Price per card (VND, optional)'),card?.price,1e12,true);
  name.required=qty.required=true;qty.min='1';
  const buttons=el('div','','bar'),save=el('button',t('Lưu thẻ','Save'),'main');save.type='submit';buttons.append(save,btn(t('Quay lại','Back'),()=>render()));form.append(buttons);
  const id=card?.id||Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
  form.onsubmit=e=>{e.preventDefault();if(!name.value.trim())return name.focus();query=filter='';
   mutate(card?'vaultEdit':'vaultCreate',{id,...(card?{rev:card.rev}:{}),name:name.value.trim(),detail:detail.value.trim(),quantity:Number(qty.value),price:price.value===''?null:Number(price.value)},t('Đã lưu thẻ.','Saved.'))};
  body.replaceChildren(form);name.focus()
 }
 if(location.hash===hash)open()
})();
