// Loaded by the owner desk. No customer, session or purchasing data in browser storage.
const styles=`
 .purchases header{margin-bottom:14px}
 .purchases .privacy{display:flex;align-items:center;gap:6px;font-weight:600;color:var(--teal)}
 .purchases .privacy svg{width:16px}
 .purchases nav{flex-wrap:wrap;gap:4px 20px;margin:12px 0 16px}
 .purchases nav button{padding-block:8px}
 .purchases .purchase{display:grid;grid-template-columns:76px minmax(0,1fr) minmax(146px,auto);gap:16px;align-items:center;padding:18px 20px}
 .purchase+.purchase{border-top:1px solid var(--border)}
 .purchase .thumb,.purchase .thumb img{width:76px;height:98px}
 .purchase .bar{gap:6px 12px}
 .purchase h3{line-height:1.45;margin:6px 0}
 .purchase .link{min-height:24px;overflow-wrap:anywhere}
 .purchase .sku{font:600 13px/1.4 ui-monospace,monospace;user-select:all;overflow-wrap:anywhere}
 .purchase .copy{font-size:13px;font-weight:500}
 .purchase .flag{justify-self:end;display:grid;gap:6px;justify-items:center}
 .purchase .flag label{min-height:46px;display:flex;align-items:center;gap:10px;border-radius:10px;padding:10px 15px;border:1px solid #b7d1f1;background:#f3f8ff;color:#074eaf;font-size:14px;font-weight:700;cursor:pointer}
 .purchase .flag label:has(:checked){background:#e5f8ef;color:#066253;border-color:#bae8d9}
 .purchase .flag label:has(:disabled){cursor:default;background:#f4f6fa;color:var(--muted);border-color:var(--border)}
 .purchase .flag input{width:21px;height:21px;margin:0;accent-color:var(--teal);cursor:inherit}
 .purchases .foot{margin-top:16px;justify-content:center}
 .purchases .warning{color:#943b0a;font-size:14px;margin-top:6px}
 @media(max-width:660px){
  .purchases nav{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:2px 10px}
  .purchases nav button{justify-content:flex-start;white-space:normal;text-align:left;font-size:13px;gap:4px}
  .purchases .purchase{grid-template-columns:60px minmax(0,1fr);gap:10px 12px;padding:15px;align-items:start}
  .purchase .thumb,.purchase .thumb img{width:60px;height:82px}
  .purchase h3{font-size:15px}
  .purchase .flag{grid-column:1/-1;justify-self:stretch;display:flex;align-items:center;flex-wrap:wrap;justify-content:space-between}
  .purchase .flag label{justify-content:center;flex:1}
  .purchase .flag small{flex:1;text-align:right}
  .purchases .search input{font-size:16px}
 }
`;
const fold=s=>s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/đ/g,'d').trim();
const states={paid:'Đã thanh toán',pending:'Chờ thanh toán',review:'Cần kiểm tra',closed:'Đã giao hàng / đóng đơn',cancelled:'Đã hủy / hoàn tiền'};
const tabs=[
 ['todo','Cần order',r=>r.state==='paid'&&!r.ordered],
 ['done','Đã order',r=>r.ordered],
 ['pending','Chờ thanh toán',r=>r.state==='pending'],
 ['review','Cần kiểm tra',r=>r.state==='review'||(r.ordered&&['cancelled','pending'].includes(r.state))],
 ['all','Tất cả',()=>true]
];
export async function mountCardOrders({main,api,run,tell,esc,date,icon,active,accountLink='/account'}){
 const find=sel=>main.querySelector(sel);
 let rows=[],tab='todo',page=0,updated=0,more=false,stale=false,lastRead=0;
 main.classList.add('purchases');
 main.innerHTML=`<style>${styles}</style>
 <header><div><a class="back" href="${esc(accountLink)}">${icon('back')}Tài khoản</a>
 <h1>Quản lý thẻ order</h1></div>
 <div class="bar"><small class="privacy">${icon('lock')}Chỉ chủ shop</small>
 <button class="primary" id="latest">${icon('refresh')}Cập nhật</button></div></header>
 <p>Đánh dấu <strong>Đã order</strong> sau khi bạn đặt thẻ trên Xianyu. Khách không thấy dấu này.</p>
 <nav aria-label="Trạng thái thẻ"></nav>
 <div class="panel"><div class="tools">
 <label class="search">${icon('search')}<input type="search" autocomplete="off" aria-label="Tìm thẻ trong các đơn đã tải" placeholder="Tên thẻ, SKU hoặc mã đơn"></label>
 <small id="updated" role="status"></small></div>
 <div id="results"></div></div><div class="bar foot"><button id="older" hidden>Tải đơn cũ hơn ${icon('next')}</button></div>`;
 const search=find('input[type=search]'),nav=find('nav'),list=find('#results'),older=find('#older'),status=find('#updated');
 function card(r,i){
  const tick=r.state==='paid'||r.ordered;
  const warning=r.changed?'Dòng hàng đã thay đổi sau khi đánh dấu. Hãy đối chiếu đơn gốc.':
   r.ordered&&['cancelled','pending','review'].includes(r.state)?'Thẻ đã được đặt. Hãy kiểm tra lại đơn gốc.':'';
  const photo=r.image?`<img src="${esc(r.image)}" alt="" loading="lazy" referrerpolicy="no-referrer">`:icon('card');
  return `<article class="purchase" data-index="${i}">
    <div class="thumb">${photo}</div>
    <div><div class="bar"><a class="link" target="_blank" rel="noopener noreferrer" title="Xem đơn Sapo" href="https://scmgroup.mysapo.net/admin/orders/${encodeURIComponent(r.oid)}">${esc(r.number)}</a>
    <small>${esc(date(r.created))}</small><span class="badge ${esc(r.state)}">${esc(states[r.state])}</span></div>
    <h3>${esc(r.title)}</h3>
    <div class="bar"><strong>SL × ${esc(r.quantity||'—')}</strong><span class="sku">${esc(r.sku)}</span>
    <button class="copy link" aria-label="Sao chép ${esc(r.sku)}">Sao chép SKU</button></div>
    ${warning?`<p class="warning">${warning}</p>`:''}</div>
    ${tick?`<div class="flag"><label><input type="checkbox" aria-label="Đã order ${esc(r.sku)} đơn ${esc(r.number)}" ${r.ordered?'checked':''} ${r.state!=='paid'||stale?'disabled':''}>Đã order</label>
    ${r.orderedAt?`<small>${esc(date(r.orderedAt))}</small>`:''}</div>`:''}</article>`
 }
 function paint(){
  const q=fold(search.value),matches=rows.map((r,i)=>[r,i]).filter(([r])=>!q||fold([r.title,r.sku,r.number].join(' ')).includes(q));
  const groups=tabs.map(([key,label,accept])=>[key,label,matches.filter(([r])=>accept(r))]);
  nav.innerHTML=groups.filter(([key,,items])=>key!=='review'||key===tab||items.length).map(([key,label,items])=>
   `<button data-tab="${key}" aria-pressed="${tab===key}">${label} <span>${items.length}</span></button>`).join('');
  const items=groups.find(([key])=>key===tab)[2];
  status.textContent=stale?'Chưa xác minh được dữ liệu. Hãy bấm Cập nhật.':updated?
    (more?'Còn đơn cũ hơn · ':'')+'Cập nhật '+date(updated):'Đang đọc đơn Sapo…';
  status.classList.toggle('warning',stale);
  older.hidden=!more||stale;
  const empty=stale?'Chưa tải được danh sách':!page?'Đang tải thẻ order…':q?'Không tìm thấy thẻ':tab==='todo'?'Không có thẻ cần order trong các đơn đã tải':'Chưa có thẻ trong mục này';
  list.innerHTML=items.map(([r,i])=>card(r,i)).join('')||`<div class="empty"><h2>${empty}</h2>
    ${!stale&&page&&tab==='todo'&&!q?'<p>Thẻ mới sẽ xuất hiện ở đây khi khách thanh toán đủ.</p>':''}</div>`;
 }
 async function load(next=1){
  try{
   const result=await api('cardOrders',{page:next},true);
   // Adjacent Sapo pages may overlap after another checkout. Keep each order together.
   const seen=new Set(rows.map(r=>r.oid));
   rows=next===1?result.items:rows.concat(result.items.filter(r=>!seen.has(r.oid)));
   rows.sort((a,b)=>b.created-a.created);
   page=next;more=result.more;updated=result.updated;stale=false;lastRead=Date.now()
  }catch(e){stale=true;throw e}
  finally{paint()}
 }
 async function save(r,ordered){
  try{
   const saved=await api('setCardOrdered',{oid:r.oid,token:r.token,rev:r.rev,ordered},true);
   if(saved.ordered!==ordered||!Number.isInteger(saved.rev))throw Error('card_refresh');
   Object.assign(r,{ordered,rev:saved.rev,orderedAt:saved.orderedAt});
   paint();
   tell((ordered?'Đã order ': 'Đã bỏ dấu order ')+r.sku+' · '+r.number)
  }catch(e){
   if(['session','forbidden'].includes(e.message))throw e;
   // Re-read after a lost response. Never replay a write or guess its outcome.
   stale=true;paint();
   await load();
   tell('Đã tải lại đơn. Hãy kiểm tra dấu tick của '+r.sku+' · '+r.number+'.',true)
  }
 }
 nav.onclick=e=>{
  const key=e.target.closest('[data-tab]')?.dataset.tab;
  if(key){tab=key;paint();nav.querySelector('[aria-pressed=true]').focus({preventScroll:true})}
 };
 search.oninput=paint;
 list.addEventListener('error',e=>{if(e.target.tagName==='IMG')e.target.parentElement.innerHTML=icon('card')},true);
 list.onclick=async e=>{
  const button=e.target.closest('.copy');
  if(!button)return;
  const r=rows[button.closest('article').dataset.index];
  try{await navigator.clipboard.writeText(r.sku);tell('Đã sao chép '+r.sku)}
  catch{tell('Hãy chọn và sao chép mã '+r.sku,true)}
 };
 list.onchange=e=>{
  const box=e.target;
  if(!box.matches('input[type=checkbox]'))return;
  const row=rows[box.closest('article').dataset.index],ordered=box.checked;
  box.checked=row.ordered;
  if(!stale&&row.state==='paid'&&active())run(()=>save(row,ordered))
 };
 find('#latest').onclick=()=>run(()=>load());
 older.onclick=()=>run(()=>load(page+1));
 function refresh(){
  if(!main.isConnected||!main.contains(list)){clearInterval(timer);document.removeEventListener('visibilitychange',refresh);return}
  if(active()&&!document.hidden&&page===1&&!stale&&Date.now()-lastRead>15000&&main.getRootNode().activeElement!==search)run(()=>load())
 }
 const timer=setInterval(refresh,60000);
 document.addEventListener('visibilitychange',refresh);
 paint();await run(()=>load())
}
