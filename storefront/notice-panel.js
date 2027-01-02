// Only the bell controller talks to the account API. Viewing this list is read-only.
export function createPanel({onRefresh,onRead,onAll,onClose}){
 const en=new URLSearchParams(location.search).get('lang')==='en';
 const t=(vi,eng)=>en?eng:vi;
 const kinds={discovery:t('Hàng mới','New arrivals'),bid:t('Đấu giá','Auctions'),offer:t('Trả giá','Offers'),order:t('Đơn hàng','Orders'),shipping:t('Giao hàng','Shipping')};
 const paths={
  bid:'M14 13l-8 8a2 2 0 0 1-3-3l8-8M7 6l5-5 10 10-5 5zM12 21h10',
  offer:'M3 4a1 1 0 0 1 1-1h8l9 9a1 1 0 0 1 0 1.5L13.5 21A1 1 0 0 1 12 21l-9-9zM9.5 8a1.5 1.5 0 1 0-3 0 1.5 1.5 0 1 0 3 0',
  order:'M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5v4',
  shipping:'M2 17V5h12v12H8M2 17h2m10-9h4l4 5v4h-2m-6 0h2M8 18a2 2 0 1 0-4 0 2 2 0 1 0 4 0m12 0a2 2 0 1 0-4 0 2 2 0 1 0 4 0M14 13h8',
  refresh:'M20 11a8 8 0 1 0-1 5M20 5v6h-6',
  close:'M6 6l12 12M6 18L18 6',next:'M9 6l6 6-6 6',check:'M2 12l5 5L17 7M11 15l2 2L23 7',
  bell:'M5 10a7 7 0 0 1 14 0c0 4 2 5 2 7H3c0-2 2-3 2-7M10 20q2 3 4 0',
  alert:'M12 8v4m0 4h.01M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0'
 };
 function icon(name){
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  const path=document.createElementNS(svg.namespaceURI,'path');
  svg.setAttribute('aria-hidden','true');svg.setAttribute('viewBox','0 0 24 24');
  path.setAttribute('d',paths[name]);svg.append(path);return svg
 }
 function node(tag,text,cls){
  const el=document.createElement(tag);
  if(text)el.textContent=text;
  if(cls)el.className=cls;
  return el
 }
 function btn(text,action,cls){
  const b=node('button',text,cls);b.type='button';b.onclick=action;return b
 }
 function tool(name,label,action){
  const b=btn('',action,'tool');b.title=label;b.setAttribute('aria-label',label);b.append(icon(name));return b
 }
 const host=node('div');host.id='scm-notice-panel';
 const root=host.attachShadow({mode:'open'});
 root.append(node('style',`
  :host{all:initial;display:block;height:0}
  *,*::before,*::after{box-sizing:border-box}[hidden]{display:none!important}
  dialog{--ink:#0b2342;--blue:#065dc9;--sub:#536880;--line:#e0e9f2;--pad:22px;
   font:400 14px/1.45 var(--font,Arial,sans-serif);text-align:left;color:var(--ink);background:white;
   border:0;border-radius:20px;box-shadow:0 20px 80px #07172f42;margin:auto;padding:0;
   width:min(560px,calc(100% - 32px));height:min(700px,86vh);height:min(700px,86dvh);
   max-width:none;max-height:none;overflow:hidden;overflow-wrap:anywhere;overscroll-behavior:contain}
  dialog[open]{display:flex;flex-direction:column}dialog::backdrop{background:#07173191}
  button,select{cursor:pointer;touch-action:manipulation;color:inherit;background:none;border:none;font:inherit;padding:0}
  button{display:inline-flex;justify-content:center;align-items:center;gap:6px;font-weight:650;min-height:42px}
  button:disabled{opacity:.52;cursor:default}
  :focus-visible{outline:3px solid #1586ec;outline-offset:-3px}
  svg{display:block;flex:none;width:21px;height:21px;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round;fill:none}
  h2,h3,p,ul{margin:0;padding:0}
  header,nav,footer,.meta{display:flex;align-items:center;gap:6px;flex:none}
  header{padding:14px calc(var(--pad) - 5px) 7px var(--pad)}
  h2{font-size:23px;letter-spacing:-.03em;line-height:1.25;margin-right:auto}
  .tool{flex:none;width:42px;border-radius:50%}.tool:last-child{background:#eff4fa}
  nav{padding:0 var(--pad);gap:20px;border-bottom:1px solid var(--line);font-size:14px}
  nav button{min-height:49px;color:var(--sub);border-bottom:3px solid transparent;padding-top:3px}
  [aria-pressed=true]{color:var(--blue);border-color:currentColor}
  .count{padding:2px 6px;background:#075cce;color:white;border-radius:14px;font:700 12px/1.25 var(--font,Arial,sans-serif)}
  select{margin-left:auto;padding:5px 6px;min-height:35px;border:1px solid #cfdaea;border-radius:9px;font-size:13px;font-weight:550;min-width:0}
  section{flex:1;overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;min-height:0}
  ul{list-style:none}li+li{border-top:1px solid var(--line)}
  .row{display:flex;align-items:center;gap:14px;width:100%;padding:16px var(--pad);text-align:left;font-weight:400}
  .unread{background:#f1f7ff}.badge{align-self:flex-start;display:grid;place-items:center;flex:none;width:40px;height:40px;border-radius:50%}
  .bid{color:#085acc;background:#dfeeff}.offer{color:#763cc3;background:#f0e8ff}
  .order{color:#ab5103;background:#fff0d8}.shipping{color:#00785e;background:#d8f6ef}
  .copy{min-width:0;flex:1}.meta{gap:9px;color:var(--sub);font-size:12px;flex-wrap:wrap}
  .meta b{font-weight:650}time{font-variant-numeric:tabular-nums}
  .dot{background:#0a6ee5;border-radius:50%;width:8px;height:8px;flex:none;margin-left:auto}
  .title,.body{display:block}.title{margin-top:3px;font-weight:600;font-size:15px;line-height:1.35}
  .unread .title{font-weight:750}.body{color:#435872;margin-top:3px}
  .row>svg{width:16px;color:#677d96}
  .empty{height:100%;min-height:min-content;display:flex;flex-direction:column;align-items:center;justify-content:center;
   text-align:center;gap:9px;padding:26px var(--pad);color:var(--sub)}
  .empty svg{height:54px;width:54px;padding:13px;background:#edf5ff;color:var(--blue);border-radius:50%}
  .empty h3{font-size:17px;font-weight:700;color:var(--ink)}.empty p{max-width:300px}
  .empty button{background:var(--blue);color:white;padding:0 18px;border-radius:10px}
  footer{border-top:1px solid var(--line);justify-content:center;padding:5px var(--pad)}
  footer button{color:var(--blue)}footer svg{width:19px}
  [role=alert]:not(:empty){padding:10px var(--pad);background:#fff2e2;color:#884004}
  @media(hover:hover){.row:hover,.tool:hover{background:#e5f1ff}footer button:hover{text-decoration:underline}}
  @media(max-width:575px){
   dialog{--pad:16px;width:100%;margin:auto 0 0;border-radius:20px 20px 0 0;height:91vh;height:91dvh;padding-bottom:env(safe-area-inset-bottom)}
   header{padding-top:11px;padding-bottom:3px}h2{font-size:21px}
   nav{gap:14px}.row{gap:10px;padding-block:14px}.badge{width:35px;height:35px}.body{font-size:13px}
   .meta{gap:7px}.row>svg{width:14px}
  }
  @media(max-width:370px){dialog{--pad:12px}nav{font-size:13px;gap:10px}.row>svg{display:none}select{padding-inline:3px}}
  @media(max-height:430px){dialog{height:100vh;height:100dvh;border-radius:0}header,footer{padding-block:0}nav button{min-height:40px}}
 `));
 const box=node('dialog'),header=node('header'),title=node('h2',t('Thông báo','Notifications'));
 title.id='notices-title';box.setAttribute('aria-labelledby',title.id);
 const reload=tool('refresh',t('Làm mới','Refresh'),refresh),dismiss=tool('close',t('Đóng','Close'),close);
 dismiss.autofocus=true;header.append(title,reload,dismiss);
 const filters=node('nav'),all=btn(t('Tất cả','All'),()=>filter(false)),unread=btn(t('Chưa đọc','Unread'),()=>filter(true));
 const counter=node('span','','count'),select=node('select');
 filters.setAttribute('aria-label',t('Lọc thông báo','Filter notifications'));
 unread.append(counter);select.setAttribute('aria-label',t('Loại thông báo','Notification type'));
 select.append(new Option(t('Mọi loại','All types'),''));
 for(const [key,label] of Object.entries(kinds))select.append(new Option(label,key));
 select.onchange=()=>filter(onlyUnread);
 filters.append(all,unread,select);
 const area=node('section'),footer=node('footer'),warning=node('div'),mark=btn(t('Đánh dấu tất cả đã đọc','Mark all as read'),()=>read());
 area.setAttribute('aria-label',title.textContent);warning.setAttribute('role','alert');
 mark.prepend(icon('check'));footer.append(mark);
 box.append(header,filters,area,warning,footer);root.append(box);document.body.append(host);
 let items=[],total=0,onlyUnread=false,pending=false,revision=0,version=0;
 const clock=new Intl.DateTimeFormat(en?'en-GB':'vi-VN',{day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23',timeZone:'Asia/Ho_Chi_Minh'});
 function destination(value){
  if(typeof value!=='string'||!/^\/(?:account(?:\/orders|#scm-offers(?:-inbox)?|#scm-vault|#scm-saved(?:-[0-9]{1,13})?)?|cart(?:#scm-wins)?|dau-gia(?:\?(?:page=\d{1,12}|kho=1))?)$/.test(value))return '';
  const url=new URL(value,location.origin);
  if(en)url.searchParams.set('lang','en');
  return url.href
 }
 function row(item){
  const li=node('li'),target=destination(item.target);
  const action=btn('',()=>read(item,target),'row'+(item.read?'':' unread'));
  action.dataset.id=String(item.id);
  const badge=node('span','','badge '+item.kind),copy=node('span','','copy'),meta=node('span','','meta');
  badge.append(icon(item.kind==='discovery'?'bell':item.kind));
  const date=new Date(item.at*1000),time=node('time',clock.format(date));time.dateTime=date.toISOString();
  meta.append(node('b',kinds[item.kind]),time);
  if(!item.read){
   const dot=node('span','','dot');dot.setAttribute('role','img');dot.setAttribute('aria-label',t('Chưa đọc','Unread'));meta.append(dot)
  }
  copy.append(meta,node('span',item.title,'title'));
  if(item.body)copy.append(node('span',item.body,'body'));
  action.append(badge,copy);if(target)action.append(icon('next'));
  li.append(action);return li
 }
 function empty(symbol,message,description){
  const content=node('div','','empty');content.setAttribute('role','status');
  content.append(icon(symbol),node('h3',message));
  if(description)content.append(node('p',description));
  area.replaceChildren(content);return content
 }
 function draw(){
  const focused=root.activeElement?.dataset.id;
  const top=area.scrollTop;
  filters.hidden=false;footer.hidden=!total;
  counter.textContent=String(total);counter.hidden=!total;
  all.setAttribute('aria-pressed',String(!onlyUnread));unread.setAttribute('aria-pressed',String(onlyUnread));
  const visible=items.filter(i=>(!onlyUnread||!i.read)&&(!select.value||select.value===i.kind));
  if(visible.length){
   const list=node('ul');
   for(const item of visible)list.append(row(item));
   area.replaceChildren(list)
  }else if(select.value){
   empty('bell',t('Không có thông báo phù hợp','No matching notifications')).append(
    btn(t('Xem tất cả','View all'),()=>{select.value='';filter(false);all.focus()}))
  }else if(onlyUnread){
   empty('check',t('Bạn đã đọc hết thông báo','You’re all caught up'))
  }else{
   empty('bell',t('Chưa có thông báo','No notifications yet'),
    t('Cập nhật về đấu giá, trả giá, đơn hàng và giao hàng sẽ xuất hiện tại đây.','Auction, offer, order and shipping updates will appear here.'))
  }
  area.scrollTop=top;
  if(focused)([...area.querySelectorAll('.row')].find(b=>b.dataset.id===focused)||unread).focus({preventScroll:true})
 }
 function filter(value){onlyUnread=value;area.scrollTop=0;draw()}
 function setPending(value){
  pending=reload.disabled=mark.disabled=value;area.setAttribute('aria-busy',String(value))
 }
 function reset(){
  revision++;items=[];total=0;setPending(false);area.replaceChildren();warning.textContent='';
  filters.hidden=footer.hidden=true;counter.textContent=''
 }
 function loading(){reset();setPending(true);empty('refresh',t('Đang tải thông báo…','Loading notifications…'))}
 function error(message){
  reset();
  empty('alert',message||t('Chưa tải được thông báo','Unable to load notifications')).append(btn(t('Thử lại','Retry'),refresh))
 }
 function render(data){
  version++;items=data.items;total=data.unread;warning.textContent='';setPending(false);draw()
 }
 async function refresh(){
  if(pending)return;
  try{await onRefresh()}catch{if(box.open)error()}
 }
 async function read(item,target){
  if(pending)return;
  const token=revision,before=version;
  if(!item?.read){
   setPending(true);warning.textContent='';
   let ok=false;
   try{ok=item?await onRead(item.id):await onAll()}catch{}
   if(token!==revision||!box.open)return;
   setPending(false);
   if(!ok){
    warning.textContent=t('Chưa lưu được trạng thái đã đọc. Vui lòng thử lại.','Could not mark as read. Please try again.');return
   }
   // A fresh response can include unread events that arrived after "mark all".
   if(version===before){
    items=items.map(i=>!item||i.id===item.id?{...i,read:true}:i);
    total=item?Math.max(0,total-1):0;draw()
   }
  }
  if(target){
   close();
   if(target===location.href)location.reload();else location.assign(target)
  }
 }
 function close(){if(box.open)box.close()}
 box.onclose=()=>{if(!box.open){reset();onlyUnread=false;select.value='';onClose()}};
 box.onclick=e=>{
  if(e.target!==box)return;
  const r=box.getBoundingClientRect();
  if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)close()
 };
 reset();
 return {open(){if(!box.open)box.showModal()},close,render,error,loading,isOpen:()=>box.open}
}
