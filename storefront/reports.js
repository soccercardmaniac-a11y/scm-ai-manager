// Public grade distributions and verified sales. No order, account or proof in the browser.
;(()=>{
 'use strict';
 if(self!==top)return;
 const t=(vi,eng)=>en?eng:vi;
 const el=(tag,text='',style='')=>{const n=document.createElement(tag);n.textContent=text;if(style)n.className=style;return n};
 const date=day=>day.split('-').reverse().join('/');
 const price=n=>Number(n).toLocaleString('vi-VN')+'₫';
 const retry=t('Thử lại','Retry'), loading=t('Đang tra cứu…','Loading…');
 const failed=t('Tạm thời chưa lấy được dữ liệu.','Data is temporarily unavailable.');
 const gradingNote=t('Chỉ tính chứng nhận SCM đã công bố, nhóm theo cầu thủ, bộ thẻ và phiên bản ghi trên hồ sơ. Những bản thiếu thông tin có thể được gộp chung.',
   'Published SCM certificates grouped by player, series and recorded variant. Incomplete descriptions may group different cards together.');
 const historyNote=t('Giá thẻ lẻ từ tối đa 200 đơn Web gần nhất, theo ngày đặt tại Việt Nam. Chỉ hiện giao dịch đã thanh toán, xác minh được và còn thông tin niêm yết công khai. Loại trừ trả giá riêng, mã giảm giá, phí giao hàng và đơn hủy hoặc hoàn.',
   'Singles from up to 200 recent Web orders, by order date in Vietnam. Verified paid sales with public listings only. Private offers, coupons, shipping, cancellations and refunds excluded.');
 const styles=`
 :host{display:block;margin:16px 0;min-width:0;text-align:left;font:400 14px/1.5 system-ui,sans-serif;color:#102e4b;scroll-margin-top:110px}
 :host([hidden]){display:none}*{box-sizing:border-box}details,.inline{border:1px solid #d4e1ed;background:#fff;border-radius:14px;overflow:hidden}
 summary{display:flex;align-items:center;gap:12px;padding:14px 17px;cursor:pointer;font-weight:700;color:#094f95}
 summary::-webkit-details-marker{display:none}summary:before{content:'';height:16px;width:19px;background:linear-gradient(to top,#1476ce 45%,transparent 45%) 0 0/5px 100%,linear-gradient(to top,#1476ce 73%,transparent 73%) 7px 0/5px 100%,linear-gradient(#1476ce 0 0) 14px 0/5px 100%;background-repeat:no-repeat;flex:none}
 summary:after{content:'+';margin-left:auto;font-size:19px;line-height:1}details[open]>summary:after{content:'−'}details[open]>summary,summary:hover{background:#eef6ff}
 .body,.inline{padding:16px}.inline>strong{font-size:15px}form,nav,.row,.labels{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
 form{margin:0 0 10px}input,button,select{font:inherit;border:1px solid #b8cadc;min-height:40px;padding:8px 11px;border-radius:8px;background:#fff;color:#0a4e94;max-width:100%}
 input{flex:1 1 220px;min-width:0;color:#0d2945;font-size:16px}button,select{cursor:pointer;font-weight:600}
 button:hover{background:#eaf3fe}button[type=submit]{background:#075eb3;border-color:#075eb3;color:white}
 :focus-visible{outline:3px solid #e99413;outline-offset:-3px}
 p{margin:6px 0;overflow-wrap:anywhere}.muted{font-size:12.5px;color:#526a82}.status{font-weight:600;margin:11px 0}
 .card,.row{border-top:1px solid #e1e9f1;padding:13px 0}.card:last-child,.row:last-child{padding-bottom:0}
 .row{justify-content:space-between;gap:10px}.row>div{flex:1 1 205px;min-width:0;overflow-wrap:anywhere}.row>b{color:#095aab;white-space:nowrap;font-size:16px}
 .labels{margin:9px 0}.labels span{padding:4px 9px;border-radius:7px;background:#e7f2fe;color:#074a8e;font-size:13px;font-weight:600}
 .bar{display:grid;grid-template-columns:54px 1fr 38px;align-items:center;gap:8px;font-size:13px;margin:5px 0}
 .bar div{background:#edf3f9;border-radius:8px;height:8px}.bar i{display:block;height:100%;border-radius:8px;background:#1876ca}.bar b{text-align:right}
 nav{margin-top:14px;justify-content:space-between}nav:empty{display:none}button:disabled{opacity:.5;cursor:default}
 `;
 const shadow=host=>{const s=host.attachShadow({mode:'open'});s.append(el('style',styles));return s};
 async function query(data){
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),12500);
  try{
   const res=await fetch(api+'reports',{method:'POST',mode:'cors',credentials:'omit',referrerPolicy:'no-referrer',
    headers:{'content-type':'application/json'},body:JSON.stringify(data),signal:controller.signal});
   if(!res.ok)throw Error();
   const json=await res.json();
   if(!Array.isArray(json.items))throw Error();
   return json;
  }finally{clearTimeout(timer)}
 }
 function population(row){
  const box=el('div','','card'),labels=el('div','','labels');
  box.append(el('strong',row.player),el('p',[row.series,row.insert].filter(Boolean).join(' · '),'muted'));
  labels.append(el('span',t('Tổng ','Total ')+row.total));
  if(row.grade)labels.append(el('span',t('Cùng điểm ','Same grade ')+row.same),el('span',t('Cao hơn ','Higher ')+row.higher));
  box.append(labels);
  for(const [g,n] of Object.entries(row.grades).sort((a,b)=>Number(b[0])-Number(a[0]))){
   const bar=el('div','','bar'),track=el('div'),fill=el('i');fill.style.width=(100*n/row.total)+'%';track.append(fill);
   bar.append(el('span',t('Điểm ','Grade ')+g),track,el('b',String(n)));box.append(bar)
  }
  return box;
 }
 function sale(row){
  const box=el('div','','row'),desc=el('div');
  desc.append(el('strong',row.title),el('div',[date(row.date),row.channel==='auction'?t('Đấu giá','Auction'):t('Mua ngay','Buy now')].join(' · '),'muted'));
  box.append(desc,el('b',price(row.price)));return box
 }
 function panel(host,isSale,initial=''){
  const root=shadow(host),details=el('details'),body=el('div','','body');
  const heading=isSale?t('Lịch sử giá bán thẻ lẻ','Singles sales history'):t('Thống kê điểm SCM Grading','SCM Grading population report');
  const form=el('form'),input=el('input'),channel=el('select'),submit=el('button',t('Tra cứu','Search'));
  input.type='search';input.placeholder=t('Cầu thủ, bộ thẻ, phiên bản…','Player, series, parallel…');
  input.setAttribute('aria-label',input.placeholder);input.maxLength=160;input.value=initial.slice(0,160);
  submit.type='submit';form.append(input);
  if(isSale){
   channel.setAttribute('aria-label',t('Hình thức mua','Sale type'));
   for(const [id,name] of [['',t('Tất cả','All sales')],['auction',t('Đấu giá','Auction')],['retail',t('Mua ngay','Buy now')]]){
    const option=el('option',name);option.value=id;channel.append(option)
   }
   form.append(channel)
  }
  form.append(submit);
  const status=el('p','','status'),list=el('div'),nav=el('nav'),note=el('p',isSale?historyNote:gradingNote,'muted');
  status.setAttribute('role','status');status.tabIndex=-1;nav.setAttribute('aria-label',heading);
  details.append(el('summary',heading),body);body.append(form,note,status,list,nav);root.append(details);
  let request=0,loaded=0;
  async function run(page=0,move=false,filter=null){
   const seq=++request,data=filter||{kind:isSale?'sales':'population',q:input.value.trim()};
   if(isSale&&!filter)data.channel=channel.value;
   status.textContent=loading;list.replaceChildren();nav.replaceChildren();
   if(move){status.focus({preventScroll:true});host.scrollIntoView({block:'start'})}
   try{
    const res=await query({...data,page});if(seq!==request)return;
    loaded=Date.now();
    status.textContent=res.total?(page*10+1)+'–'+(page*10+res.items.length)+' / '+res.total+(isSale?t(' giao dịch',' sales'):t(' nhóm thẻ',' card groups')):
     (isSale?t('Chưa có giao dịch đã xác minh phù hợp.','No matching verified sales yet.'):t('Chưa có nhóm thẻ phù hợp.','No matching card groups.'));
    if(res.updated)status.append(el('span',' · '+t('Cập nhật ','Updated ')+new Date(res.updated*1000).toLocaleDateString(en?'en-GB':'vi-VN',{timeZone:'Asia/Ho_Chi_Minh'}),'muted'));
    list.replaceChildren(...res.items.map(isSale?sale:population));
    if(res.total>10||page){
     const prev=el('button',t('← Trước','← Previous')),next=el('button',t('Tiếp →','Next →'));
     prev.disabled=page===0;next.disabled=(page+1)*10>=res.total;
     prev.onclick=()=>run(page-1,true,data);next.onclick=()=>run(page+1,true,data);nav.append(prev,next)
    }
   }catch{
    if(seq!==request)return;
    status.textContent=failed;const button=el('button',retry);button.onclick=()=>run(page,false,data);nav.append(button)
   }
  }
  form.onsubmit=e=>{e.preventDefault();run()};channel.onchange=()=>run();
  details.ontoggle=()=>{if(details.open&&Date.now()-loaded>60000)run()};
  const jump=()=>{if(location.hash==='#'+host.id){details.open=true;host.scrollIntoView({block:'start'})}};
  window.addEventListener('hashchange',jump);jump();
 }
 function grades(root){
  const result=root.getElementById('result'),id=root.getElementById('id'),recent=root.getElementById('recent');
  if(!result||!id||!recent)return false;
  if(root.getElementById('scm-population'))return true;
  const host=el('div');host.id='scm-population';recent.before(host);panel(host,false);
  const inline=el('div');(root.getElementById('photos')||result.lastElementChild).before(inline);
  const inner=shadow(inline),box=el('div','','inline');inner.append(box);box.setAttribute('aria-live','polite');
  let seq=0;
  async function show(){
   const current=++seq,code=id.textContent.trim();box.replaceChildren();inline.hidden=true;
   if(result.hidden||!code)return;
   const heading=el('strong',t('Thống kê điểm cùng phiên bản','Population for this variant'));
   try{
    const res=await query({kind:'population',code});if(current!==seq||result.hidden)return;
    if(!res.items.length)return;
    box.append(heading,population(res.items[0]),el('p',gradingNote,'muted'));
   }catch{
    if(current!==seq||result.hidden)return;
    const button=el('button',retry);button.onclick=show;box.append(heading,el('p',failed),button)
   }
   inline.hidden=false
  }
  const observer=new MutationObserver(show);observer.observe(result,{attributes:true,attributeFilter:['hidden']});
  observer.observe(id,{subtree:true,childList:true,characterData:true});show();return true;
 }
 const path=location.pathname.replace(/\/$/,'');
 if(path==='/grading'){
  let tries=0;
  (function probe(){
   const root=document.getElementById('scm-grading')?.shadowRoot;
   if(!(root&&grades(root))&&++tries<=100)setTimeout(probe,250)
  })();
 }else if(['/trading-cards','/single-cards','/football-cards'].includes(path)){
  const place=document.querySelector('.sc-catalog>.s-heading')||document.querySelector('main h1');
  if(place&&!document.getElementById('scm-sales')){
   const host=el('div');host.id='scm-sales';place.after(host);panel(host,true)
  }
 }else{
  const product=document.querySelector('#scm-offers[data-product]')||document.querySelector('.scm-stock-detail')||
   document.querySelector('.s-detailcopy .s-price,.details-pro .price-box,.details-product .price-box,h1.title-product');
  if(product&&!document.getElementById('scm-sales')){
   catalog().then(rows=>{
    const p=rows.find(r=>r.single&&(product.dataset.product?String(r.id)===product.dataset.product:
     new URL(r.url,location.origin).pathname.replace(/\/$/,'')===path));
    if(!p||!product.isConnected||document.getElementById('scm-sales'))return;
    const host=el('div');host.id='scm-sales';product.after(host);panel(host,true,p.player||p.title.split(/\s+[–—|]\s+/)[0]);
   }).catch(()=>{})
  }
 }
})();
