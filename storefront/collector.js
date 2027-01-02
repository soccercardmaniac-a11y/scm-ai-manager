// SCM store. Only public catalogue data and the member's own opt-in lists.
const api='https://scm-ai-manager.onrender.com/scm/', params=new URLSearchParams(location.search);
const en=params.get('lang')==='en', t=(vi,eng)=>en?eng:vi;
const account=document.getElementById('sc-notice-bell')?.dataset.customer;
const member=self===top && /^[1-9]\d{0,18}$/.test(account||'');
const route=location.pathname.replace(/\/+$/,'')||'/';
const el=(tag,text='',cls='')=>{const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;return e};
const url=(path,args={})=>{
 const u=new URL(path,location.origin);
 if(u.origin!==location.origin)return '/';
 if(en)u.searchParams.set('lang','en');
 for(const [k,v] of Object.entries(args))if(v)u.searchParams.set(k,v);
 return u.pathname+u.search+u.hash
};
const a=(path,text,cls='')=>{const n=el('a',text,cls);n.href=url(path);return n};
const button=(text,fn,cls='sx-btn')=>{const n=el('button',text,cls);n.type='button';n.onclick=fn;return n};
const login=dest=>'/account/login?returnUrl='+encodeURIComponent(dest);
const money=n=>Number(n).toLocaleString('vi-VN')+'₫';
let catalogPromise,proofPromise,expires=0;
async function request(path,body){
 const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),16000);
 try{
  const r=await fetch(api+path,{signal:ctrl.signal,referrerPolicy:'no-referrer',credentials:'omit',
   ...(body?{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)}:{})});
  const data=await r.json();
  if(!r.ok)throw Error(data.error||'service');
  return data
 }finally{clearTimeout(timer)}
}
async function loadCatalog(){
 // The public catalogue is rebuilt on each service restart. Retry only reads.
 for(const delay of [0,1800,4000]){
  if(delay)await new Promise(resolve=>setTimeout(resolve,delay));
  try{return await request('collect')}
  catch(e){if(!['starting','TypeError','SyntaxError'].includes(e.message)&&!['TypeError','SyntaxError'].includes(e.name))throw e}
 }
 throw Error('starting')
}
function catalog(){
 if(!catalogPromise)catalogPromise=loadCatalog().then(rows=>{
  if(!Array.isArray(rows)||!rows.length)throw Error('starting');
  return rows
 }).catch(e=>{catalogPromise=null;throw e});
 return catalogPromise
}
async function freshProof(){
 const {challenge,pages}=await request('auction/v1',{op:'challenge'});
 if(!/^[a-f0-9]{48}$/.test(challenge)||!Array.isArray(pages)||pages.length!==2||pages[0]===pages[1]||
    !pages.every(n=>Number.isInteger(n)&&n>=100000000&&n<900000000))throw Error('service');
 const responses=await Promise.all(pages.map(async n=>{
  const r=await fetch('/dau-gia?page='+n,{credentials:'same-origin',cache:'no-store',redirect:'error',signal:AbortSignal.timeout(14000)});
  if(!r.ok)throw Error('session');
  const signed=(await r.text()).match(/<template id="sl-proof">([0-9]+\.[0-9]+\.[a-f0-9]{64})<\/template>/i)?.[1];
  if(!signed?.startsWith(account+'.'+n+'.'))throw Error('session');
  return signed
 }));
 return {challenge,responses}
}
async function privateCall(op,fields={}){
 if(!member)throw Error('session');
 if(!proofPromise||Date.now()>expires){
  expires=Date.now()+55000;
  proofPromise=freshProof().catch(e=>{proofPromise=null;throw e})
 }
 try{return await request('collect',{op,...fields,proof:await proofPromise})}
 catch(e){if(e.message==='session')proofPromise=null;throw e}
}
const styles=el('style');
styles.textContent=[
'.sx,.sx *,.sx-heart,.sx-stock,.sx-btn{box-sizing:border-box}.sx{font:400 15px/1.5 system-ui,sans-serif;color:#102942;min-width:0;text-align:left}',
'.sx a,.sx-nav a{color:#075bb3;text-decoration:none}.sx a:hover{text-decoration:underline}.sx h2,.sx h3,.sx p{margin:0;color:inherit}.sx h2{font-size:clamp(19px,2vw,25px);font-weight:760;line-height:1.26}',
'.sx-top,.sx-nav,.sx-tools,.sx-tags{display:flex;gap:9px;align-items:center;flex-wrap:wrap}.sx-top{justify-content:space-between;margin:20px 0 13px}.sx-nav{margin:16px 0;gap:10px 20px;font-size:14px;font-weight:650}',
'.sx .sx-btn,.sx-btn,.sx button.sx-btn,.sx a.sx-btn{border-radius:10px;border:1px solid #c9d9e9;background:white;color:#125ba0;font:650 14px/1.2 system-ui,sans-serif;cursor:pointer;padding:10px 14px;min-height:39px;height:auto;text-decoration:none;display:inline-flex;align-items:center;justify-content:center;gap:6px;white-space:normal}',
'.sx .sx-btn:hover,.sx-btn:hover{border-color:#357fcb;background:#eaf5ff}.sx button.sx-go,.sx a.sx-go,.sx .sx-go:hover{background:#065eb7;color:#fff;border-color:#065eb7}.sx button:disabled{opacity:.62;cursor:wait}',
'.sx form.sx-form{border:1px solid #dbe6f2;border-radius:16px;padding:18px!important;background:#f5f9fd;display:grid;gap:14px;margin:0 0 18px!important}.sx-row,.sx-adv{display:grid;grid-template-columns:2fr 1fr 1fr 1.3fr;gap:10px;align-items:end}.sx-adv{grid-template-columns:repeat(4,minmax(0,1fr));margin:14px 0}',
'.sx-form label{min-width:0;display:grid;gap:5px;font-weight:600;font-size:13px;margin:0}.sx-form :is(input,select):not([type=checkbox]){width:100%;outline-offset:2px;margin:0;padding:9px 11px;height:43px;color:#142d46;font:400 15px system-ui;background:#fff;border:1px solid #c5d6e7;border-radius:9px;min-width:0;box-shadow:none}.sx-form summary{cursor:pointer;color:#0054a5;font-size:14px;font-weight:650;display:list-item}',
'.sx-tags label{border-radius:8px;display:flex;align-items:center;padding:7px 10px;gap:6px;background:#fff;border:1px solid #c5d6e7;cursor:pointer}.sx-tags label:has(input:checked){border-color:#075eb7;color:#075eb7;background:#e3f1ff}.sx-tags input[type=checkbox]{display:block;position:static;appearance:auto;-webkit-appearance:checkbox;opacity:1;width:16px;height:16px;margin:0;accent-color:#075eb7}',
'.sx-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;margin-bottom:16px}.sx-rail{grid-auto-flow:column;grid-template-columns:none;grid-auto-columns:calc((100% - 64px)/5);scroll-snap-type:x proximity;overflow-x:auto;overscroll-behavior-inline:contain;scrollbar-width:thin;padding-bottom:10px}',
'.sx-card{position:relative;scroll-snap-align:start;border-radius:14px;border:1px solid #d9e5ef;overflow:hidden;display:flex;flex-direction:column;background:#fff;min-width:0}.sx-card>a{flex:1;display:flex;flex-direction:column;color:#0e263e}.sx-card>a:hover{text-decoration:none}.sx-card>a:hover h3{color:#065eb7}.sx-card img,.sx-pic{display:block;width:100%;aspect-ratio:1/1;height:auto;object-fit:contain;background:#f2f6fa;border:0;padding:8px}',
'.sx-bid-times{display:flex;flex-wrap:wrap;align-items:center;gap:3px 7px;max-width:100%;font-variant-numeric:tabular-nums}.sx-bid-times .sx-countdown{white-space:nowrap;align-self:center;padding:4px 6px}.sx-bid-end{color:#294665;font:650 12px/1.4 system-ui;font-variant-numeric:tabular-nums;white-space:nowrap}@media(max-width:640px){.sx-bid-end{font-size:11px}}',
'.sx-meta{padding:12px;display:flex;flex-direction:column;gap:8px;flex:1}.sx-meta h3{font:650 15px/1.4 system-ui;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}.sx-cost{display:flex;gap:6px;align-items:baseline;flex-wrap:wrap;margin-top:auto;color:#062545;font-size:17px}.sx-cost del{font-size:12px;color:#536579}.sx-meta small,.sx-note{color:#52677a;font-size:13px}.sx-meta small{font-weight:550}',
'.sx-stock{display:inline-flex;align-self:start;color:#096246;background:#e1f7ed;font:650 12px/1.3 system-ui;padding:5px 8px;border-radius:7px;max-width:100%;height:auto;white-space:normal}.sx-stock.sx-countdown{background:#fff0d9;color:#854400}.sx-stock.sx-out{background:#edf1f7;color:#445973}.s-tile.sx-native{position:relative}.s-tile .s-info>.sx-stock{margin:0 0 7px}',
'body button.sx-heart,.sx button.sx-heart{display:flex;position:absolute;top:8px;right:8px;z-index:3;width:37px;min-width:37px;height:37px;padding:0;align-items:center;justify-content:center;background:white;border:1px solid #c0d3e5;border-radius:50%;color:#075bb3;cursor:pointer;font:500 25px/1 system-ui;box-shadow:0 2px 8px #0c315818}.sx-heart[aria-pressed=true],button.sx-btn[aria-pressed=true]{color:#b21a40!important;background:#fff1f5!important;border-color:#efafc2!important}button.sx-heart:not(.sx-native>.sx-heart,.sx-card>.sx-heart){position:relative;top:auto;right:auto}',
'.sx-lot-actions{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:8px 0}.sc-tiles>.sx-lot-tile{min-width:0;display:grid;position:relative}.sc-tiles>.sx-lot-tile>button.sx-heart{position:absolute;top:8px;right:8px}',
'.sx .sx-bid-actions{display:grid;grid-template-columns:minmax(0, 38fr) minmax(0, 62fr);gap:7px;margin:0 11px 12px}.sx .sx-bid-actions .sx-btn{padding:6px 3px;min-height:46px;font-size:13px;line-height:1.25;text-align:center;min-width:0;text-wrap:balance;overflow-wrap:anywhere}.sx .sx-bid-actions a.sx-go:hover{background:#034889}.sx .sx-bid-actions .sx-btn:focus-visible{outline:2px solid #083d74;outline-offset:2px}.sx .sx-bid-actions button{font-size:12px;flex-direction:column;gap:1px}.sx-bid-actions .sx-remind-time{font-weight:500;font-size:11px}',
'.sx .sx-bid-rail{grid-auto-columns:max(202px,calc((100% - 64px)/5))}@media(max-width:980px){.sx .sx-bid-rail{grid-auto-columns:max(202px,calc((100% - 32px)/3))}}@media(max-width:640px){.sx .sx-bid-rail{grid-auto-columns:max(204px,46%)}.sx-bid-rail .sx-bid-times{flex-direction:column;align-items:flex-start}.sx-bid-rail .sx-bid-times .sx-countdown{align-self:flex-start}.sx .sx-bid-actions{gap:6px;margin:0 8px 9px}.sx .sx-bid-actions button{padding-inline:1px;letter-spacing:-.18px}}',
'.sx .sx-quick{margin:0 11px 12px!important;display:grid;gap:4px}.sx-quick .sc-quick-state,.sx-quick a{font-size:13px}.sx [hidden],.sx-quiet{display:none!important}.sx-center{display:flex;justify-content:center;gap:10px;margin:18px 0}.sx.sx-alert{position:fixed;z-index:2147483646;bottom:25px;left:50%;transform:translateX(-50%);width:max-content;max-width:90vw;background:#102942;color:white;border-radius:12px;padding:12px 18px;box-shadow:0 4px 20px #071d343d}',
'dialog.sx{position:fixed;inset:0;margin:auto;padding:0 22px 24px;border:0;background:#fff;width:min(92vw,1020px);max-height:88dvh;overflow:auto;border-radius:16px;box-shadow:0 10px 70px #0d243733}dialog.sx::backdrop{background:#071e3c99}dialog.sx>.sx-top:first-child{position:sticky;z-index:6;background:#fff;top:0;padding:15px 0;border-bottom:1px solid #d8e3ef;margin:0 0 12px}.sx-line{padding:10px 0;border-bottom:1px solid #e8eef3;display:flex;align-items:center;justify-content:space-between;gap:12px;overflow-wrap:anywhere}',
'.sx-hero{display:flex;justify-content:space-between;align-items:center;gap:18px;background:linear-gradient(110deg,#082641,#084781 68%,#056986);padding:24px 26px;border-radius:17px;margin:20px 0 24px;color:#fff;flex-wrap:wrap}.sx-hero h2{color:white}.sx-hero p{margin-top:6px;color:#d3e7fc;font-size:14px}.sx-hero .sx-btn{color:#075aa9}',
'@media(max-width:980px){.sx-grid:not(.sx-rail){grid-template-columns:repeat(3,minmax(0,1fr))}.sx-rail{grid-auto-columns:calc((100% - 32px)/3)}.sx-row,.sx-adv{grid-template-columns:repeat(2,minmax(0,1fr))}}',
'@media(max-width:640px){.sx-grid{gap:10px}.sx-grid:not(.sx-rail){grid-template-columns:repeat(2,minmax(0,1fr))}.sx-rail{grid-auto-columns:46%}.sx-meta{padding:10px;gap:6px}.sx-meta h3{font-size:13px}.sx-meta .sx-cost{font-size:15px}.sx form.sx-form{padding:12px!important;gap:10px}.sx-form :is(input,select):not([type=checkbox]){font-size:16px}.sx-row label:first-child,.sx-row label:last-child{grid-column:1/-1}.sx-tools{gap:7px}.sx .sx-btn{font-size:13px;padding:9px 10px}.sx .sx-hero{padding:18px;gap:12px}.sx-nav{gap:8px 14px;font-size:13px}.sx-top{gap:6px}.sx .sx-stock{font-size:11px}dialog.sx{padding:0 12px 16px}.sx .sx-quick{margin:0 8px 8px!important}}'
].join('\n');
styles.textContent+=`
form.product-action .product-thumbnail>.action.sx-quiet{display:none!important}
article.s-tile.sx-native{display:flex;flex-direction:column;min-width:0}
article.s-tile.sx-native>a:first-child{flex:1 1 auto}
article.s-tile.sx-native>form.sx-quick,.item_product_main>form.sx-quick{margin:10px 9px 12px!important;padding:0;min-width:0}
form.sx-pair [hidden],form.sx-pair .sc-quick-state:empty{display:none!important}
form.sx-pair.sx-sold button:disabled{opacity:.59;cursor:not-allowed;filter:grayscale(.85)}
form.sx-pair .sc-quick-state,form.sx-pair a{font:600 13px/1.4 system-ui,sans-serif;text-align:center;white-space:normal}
form.sx-pair a{color:#075db8;text-decoration:underline}
form.sx-pair .sc-quick-state{color:#98213c}
form.sx-pair.sc-ok .sc-quick-state{color:#086542}
.sx-choice form{margin:0!important;padding:0!important}
.sx-choice .sx-reserve{color:#733e05;background:#fff3d6;border-radius:10px;padding:10px 12px;font-size:14px}
.sx-choice select{display:block;appearance:auto;box-sizing:border-box;width:100%;min-width:0;height:48px;margin:15px 0 10px;padding:0 10px;border-radius:9px;border:1px solid #9cbad7;background:#fff;color:#102942;font:500 16px/1.3 system-ui}
.sx-choice .sx-purchase-actions button{min-width:0;padding:8px 5px;cursor:pointer}
.sx-choice .sx-purchase-actions .sx-go:disabled{background:#52697e;cursor:not-allowed}
.sx-choice b:empty{display:none}
.sx-choice select:focus-visible,.sx-pair button:focus-visible{outline:3px solid #0086a0;outline-offset:2px}
@media(max-width:640px){article.s-tile.sx-native>form.sx-quick,.item_product_main>form.sx-quick{margin:7px 4px 9px!important;gap:4px}}
form.sx-pair,.sx form.sx-pair{display:grid;grid-template-columns:minmax(0,58fr) minmax(0,42fr);gap:6px;container-type:inline-size}
form.sx-pair>:is(a,span){grid-column:1/-1;min-width:0}
.sx-pair .sc-quick-state:empty{display:none}
.sx-pair button.sx-add-btn,.sx-pair button.sx-buy-now,#add-to-cart-form .sx-detail-pair .btn-mua button:is(.sx-add-btn,.sx-buy-now){
 display:flex;justify-content:center;align-items:center;box-sizing:border-box;min-width:0!important;width:100%!important;min-height:46px;height:auto;margin:0!important;
 padding:6px 3px!important;white-space:normal;text-transform:none;letter-spacing:normal;border-radius:10px;cursor:pointer;
 font:700 13px/1.28 system-ui,sans-serif;text-align:center;border:1px solid #99bfe3!important;background:#fff!important;color:#075bac!important
}
body .sx-pair button.sx-buy-now,#add-to-cart-form .sx-detail-pair .btn-mua button.sx-buy-now{background:#075db8!important;color:white!important;border-color:#075db8!important}
.sx-pair button:hover,#add-to-cart-form .sx-detail-pair .btn-mua button:hover{filter:brightness(.94)}
body .sx-pair button[hidden],body .sx-pair .sx-unavailable,#add-to-cart-form .sx-detail-pair>.sx-unavailable{display:none!important}
.sx-pair button.sx-buy-now[aria-busy=true],.sx-detail-pair .sx-buy-now[aria-busy=true]{opacity:.65;cursor:wait}
.sx-pair button.sx-add-btn:has(+.sx-unavailable){grid-column:1/-1}
@container (max-width:220px){
 body form.sx-pair button.sx-add-btn,body form.sx-pair button.sx-buy-now{font-size:12px;line-height:1.22;min-height:48px;padding:4px 2px!important}
 body form.sx-pair:not([aria-busy]) button.sx-add-btn{font-size:0}
 body form.sx-pair:not([aria-busy]) button.sx-add-btn::after{content:attr(data-short);font:700 12px/1.24 system-ui,sans-serif}
}
#add-to-cart-form .sx-detail-pair{display:grid!important;width:100%;grid-template-columns:minmax(0,45fr) minmax(0,55fr);gap:10px}
#add-to-cart-form .sx-detail-pair>:not(.btn-mua){grid-column:1/-1}
#add-to-cart-form .sx-detail-pair>.btn-mua{width:100%!important;min-width:0;padding:0!important;margin:0!important;float:none!important}
#add-to-cart-form .sx-detail-pair .btn-mua button:is(.sx-add-btn,.sx-buy-now){height:100%!important;min-height:52px;font-size:clamp(13px,3.4vw,15px);line-height:1.3}
#add-to-cart-form .sx-detail-pair:has(.sx-unavailable)>.button_actions{grid-column:1/-1}
form.product-action .product-thumbnail .action.sx-pair{gap:6px;align-items:stretch}
form.product-action .product-thumbnail .action.sx-pair>button.sx-add-btn{flex:1 1 58%}
form.product-action .product-thumbnail .action.sx-pair>button.sx-buy-now{flex:1 1 42%}
dialog.sx.sx-purchase{width:min(420px,94vw);max-height:90dvh;border:none;border-radius:16px;padding:22px;margin:auto;box-shadow:0 18px 80px #00133042}
dialog.sx-purchase::backdrop{background:#06182c9c}
.sx.sx-purchase :is(h2,strong,p,b){display:block;margin:0 0 10px}
.sx.sx-purchase b{font-size:20px;color:#075db8}
.sx.sx-purchase label{display:flex;gap:10px;margin:16px 0;align-items:flex-start;font:400 14px/1.45 system-ui,sans-serif;cursor:pointer}
.sx.sx-purchase input[type=checkbox]{appearance:auto;width:20px;height:20px;min-width:20px;margin:0;position:static;opacity:1;accent-color:#075db8}
.sx-purchase a:not(.sx-btn){text-decoration:underline;color:#075db8}
.sx-purchase-actions{display:flex;gap:10px;margin-top:18px}
.sx-purchase .sx-purchase-actions .sx-btn{min-height:46px;flex:1}
.sx-purchase .sx-purchase-actions .sx-go{flex:2}
`;
document.head.append(styles);
let toast;
function message(s){
 toast?.remove();const n=toast=el('div',s,'sx sx-alert');n.role='status';
 (document.querySelector('dialog.sx[open]')||document.body).append(n);
 setTimeout(()=>n.remove(),3800)
}
function failure(e){
 message(({session:t('Vui lòng đăng nhập lại.','Please sign in again.'),limit:t('Danh sách đã đầy. Hãy bỏ bớt mục đã lưu.','List full. Remove some entries.'),
 closed:t('Phiên này đã kết thúc.','This auction has closed.'),range:t('Giá tối đa phải từ giá tối thiểu trở lên.','Check price range.'),
 invalid:t('Vui lòng kiểm tra tiêu chí.','Please check the search criteria.')})[e.message]||t('Chưa thể cập nhật. Vui lòng thử lại.','Could not update. Please try again.'))
}
let mine=null,pending=null,changing=false;
const savedPath='/account#scm-saved';
const savedTitle=t('Đã lưu & theo dõi','Saved & following');
function reminderLabel(n,watch){
 const compact=n.closest('.sx-bid-actions');
 const main=watch?(watch.filters?.email?t('Hủy nhắc qua email','Cancel email reminder'):t('Bỏ nhắc trên web','Stop web alert')):t('Nhắc qua email','Email me');
 const time=watch?'':t('trước 10 phút','10 min before');
 const title=[main,time].filter(Boolean).join(' ');
 n.setAttribute('aria-label',title);n.title=title;
 if(compact&&time)n.replaceChildren(el('span',main),el('span',time,'sx-remind-time'));
 else n.textContent=title
}
function sync(){
 document.querySelectorAll('[data-sx-ref]').forEach(n=>{
  const picked=mine?.find(x=>x.ref===n.dataset.sxRef&&x.kind===n.dataset.sxKind);
  n.setAttribute('aria-pressed',String(!!picked));
  if(n.dataset.sxKind==='sale')return reminderLabel(n,picked);
  const title=picked?t('Bỏ yêu thích','Remove favourite'):t('Lưu yêu thích','Save favourite');
  n.setAttribute('aria-label',title);n.title=title;n.textContent=picked?'♥':'♡'
 })
}
async function loadMine(){
 if(!member)return [];
 if(!mine){
  if(!pending)pending=privateCall('mine').then(r=>mine=r.items).finally(()=>pending=null);
  await pending
 }
 return mine
}
async function change(kind,ref,filters,remove=false){
 if(!member){location.assign(login(location.pathname+location.search+location.hash));return}
 if(changing)return;
 changing=true;
 try{
  await loadMine();
  const drop=remove||(!filters&&mine.some(x=>x.kind===kind&&x.ref===ref));
  const email=kind==='sale'&&!drop?{email:true,lang:en?'en':'vi'}:{};
  const r=await privateCall(drop?'unfollow':'follow',{kind,...(filters?{filters}:{ref}),...email});
  mine=r.items;sync();
  if(kind==='sale'){
   if(drop)message(t('Đã hủy nhắc phiên.','Auction reminder cancelled.'));
   else if(mine.some(x=>x.kind==='sale'&&x.ref===ref&&x.filters?.email))
    message(t('Đã bật nhắc qua email và chuông trong 10 phút cuối phiên.','Email and bell reminders are on for the last 10 minutes.'));
   else message(t('Đã bật chuông. Chưa thể gửi email, bạn kiểm tra địa chỉ và cài đặt email trong tài khoản nhé.','Bell reminder set. Check your email address and notification settings.'));
  }else message(drop?(kind==='lot'||kind==='card'?t('Đã bỏ yêu thích.','Removed from favourites.'):t('Đã bỏ theo dõi.','Removed.')):kind==='search'?t('Đã lưu. Chuông sẽ báo khi có hàng mới phù hợp.','Saved. Check the bell for new matches.'):t('Đã lưu vào yêu thích.','Added to favourites.'));
  if(savedDialog?.open)showSaved()
 }catch(e){failure(e)}finally{changing=false}
}
function scmHeart(kind,ref){
 const sale=kind==='sale';
 const n=button(sale?'':'♡',e=>{e.preventDefault();e.stopPropagation();change(kind,String(ref))},sale?'sx-btn':'sx-heart');
 n.dataset.sxRef=String(ref);n.dataset.sxKind=kind;
 if(sale)reminderLabel(n);else n.setAttribute('aria-label',t('Lưu yêu thích','Save favourite'));
 if(mine)queueMicrotask(()=>{if(n.isConnected&&mine.some(x=>x.kind===kind&&x.ref===String(ref))&&n.getAttribute('aria-pressed')!=='true')sync()});
 n.setAttribute('aria-pressed','false');
 return n
}
function scmStock(p){
 if(p.available&&p.order)return null;
 return el('span',p.available?t('Có sẵn','In stock'):t('Hết hàng','Sold out'),'sx-stock'+(p.available?'':' sx-out'))
}
// Keep the fixed deadline separate from the once-a-second clock text.
const bidZone=new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Ho_Chi_Minh',hourCycle:'h23',
 year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'});
function bidEnd(seconds){
 const parts=Object.fromEntries(bidZone.formatToParts(seconds*1000).map(p=>[p.type,p.value]));
 const stamp=parts.hour+':'+parts.minute+(parts.second==='00'?'':':'+parts.second)+' · '+parts.day+'/'+parts.month;
 const n=el('span','End '+stamp,'sx-bid-end');
 n.title=t('Kết thúc ','Ends ')+stamp+'/'+parts.year+' (UTC+7)';
 n.setAttribute('aria-label',n.title);n.dataset.slRaw='';
 return n
}
function besideClock(clock,seconds){
 if(!clock||!Number.isSafeInteger(seconds)||seconds<=0||seconds>=1e11||clock.closest('.sx-bid-times'))return;
 const group=el(clock.tagName==='DIV'?'div':'span','','sx-bid-times');
 clock.replaceWith(group);group.append(clock,bidEnd(seconds))
}
// Sapo can apply a storefront promotion after the catalogue was priced.
// A single, unqualified tile price may describe all colours. Never use a
// "from" price for a specific pack or size, or send display prices to Sapo.
const pricedTiles=new WeakSet();
let accessoryPrices;
function applyTilePrice(tile,p){
 if(!tile||!p.variants?.length||!p.variants.every(v=>v.price===p.variants[0].price))return;
 const cost=tile.querySelector('.s-cost');
 if(!cost)return;
 const amount=s=>/^\s*[\d., ]+\s*(?:₫|đ|VND)\s*$/i.test(s)?Number(s.replace(/\D/g,'')):0;
 const raw=[...cost.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join('');
 const value=amount(raw),was=amount(cost.querySelector('del')?.textContent||'');
 if(!Number.isSafeInteger(value)||value<=1||value>1e10)return;
 p.price=value;p.compare=was>value&&was<=1e10?was:0;
 for(const v of p.variants){v.price=value;v.compare=p.compare}
 pricedTiles.add(p)
}
function drawCost(cost,p){
 cost.replaceChildren(el('b',money(p.price)));
 if(p.compare>p.price)cost.append(el('del',money(p.compare)))
}
function syncAccessoryCost(p,cost){
 if(pricedTiles.has(p)||p.kind!=='accessories'||p.variants?.length<2||
    !p.variants?.every(v=>v.price===p.price))return;
 // Home and favourites don't have a native tile for every accessory.
 // Read the public category once, without blocking other product controls.
 if(!accessoryPrices)accessoryPrices=fetch('/accessories',{credentials:'same-origin',redirect:'error',
  referrerPolicy:'no-referrer',signal:AbortSignal.timeout(6000)}).then(async r=>{
   if(!r.ok)return;
   const tpl=el('template');tpl.innerHTML=await r.text();
   const prices=new Map();
   for(const tile of tpl.content.querySelectorAll('article.s-tile')){
    const href=tile.querySelector('a[href]')?.getAttribute('href');
    if(href)prices.set(new URL(href,location.origin).pathname.replace(/\/$/,''),tile)
   }
   return prices
  }).catch(()=>null);
 accessoryPrices.then(tiles=>{
  if(!tiles)return;
  applyTilePrice(tiles.get(new URL(p.url,location.origin).pathname.replace(/\/$/,'')),p);
  if(pricedTiles.has(p))drawCost(cost,p)
 })
}
function card(p,showBid=false){
 const tile=el('article','','sx-card'),sale=!!p.shareCode;
 const link=a(sale?'/dau-gia?page='+p.shareCode:p.url,''),meta=el('div','','sx-meta');
 if(p.image){
  const img=el('img');img.loading='lazy';img.decoding='async';img.width=360;img.height=360;img.alt=p.title;img.src=p.image;link.append(img)
 }else link.append(el('span','SCM','sx-pic'));
 if(sale){
  meta.append(el('small',t('Đấu giá','Auction')+' · #'+p.shareCode),bidEnd(p.end))
 }else{
  const stock=scmStock(p);if(stock)meta.append(stock);
  const tags=[...(p.types||[]).filter(x=>['RC','Auto','RPA','Patch','Relic','Graded'].includes(x)).slice(0,3),p.serial,p.offer?t('Trả giá','Offer'):''].filter(Boolean);
  if(tags.length)meta.append(el('small',tags.join(' · ')))
 }
 meta.append(el('h3',p.title));
 const cost=el('div','','sx-cost');drawCost(cost,p);
 if(!sale)syncAccessoryCost(p,cost);
 meta.append(cost);link.append(meta);tile.append(link);
 tile.append(scmHeart(sale?'lot':'card',sale?p.shareCode:p.id));
 if(sale){
  const w=el('div','',showBid?'sx-bid-actions':'sx-quick');
  if(showBid)w.append(a(link.href,t('Đấu giá','Bid'),'sx-btn sx-go'));
  w.append(scmHeart('sale',p.shareCode));tile.append(w)
 }
 if(!sale&&typeof mountCollectorCart!=='undefined')tile.append(mountCollectorCart.pair(p));
 return tile
}
function nav(){
 const bar=el('nav','','sx-nav');
 bar.append(a(member?savedPath:login(savedPath),'♡ '+savedTitle),
  a(member?'/account#scm-vault':login('/account#scm-vault'),t('Kho thẻ của tôi','My vault')),
  a('/trading-cards?page=1#scm-sales',t('Lịch sử giá','Sales history')),
  a('/grading#scm-population',t('Thống kê Grading','Population report')));
 return bar
}

const singles='/trading-cards?page=1';
const group=route.replace(/^\/(?:collections\/)?/,'');
const categories={
 'trading-cards':'single','single-cards':'single','football-cards':'single','new-arrivals':'new-arrivals',
 sale:'sale',slabay:'slabay','scm-exclusive':'scm-exclusive',bowys:'bowys',sleeves:'sleeves',
 'slab-accessories':'slab-accessories','scm-original-products':'scm-original-products',
 'autograph':'autograph','patch-relic':'patch-relic','insert':'insert','numbered':'numbered','parallel':'parallel',
 'case-hit':'case-hit','graded-cards':'graded-cards','base':'base','box-pack':'box-pack',accessories:'accessories',toploaders:'toploaders','magnetic-holders':'magnetic-holders',
 'storage-display':'storage-display','pre-order':'pre-order'
};
const targetCategory=Object.hasOwn(categories,group)?categories[group]:'';
const filterLink=f=>{
 const {category,...more}=f;
 const path=category==='single'?singles:category&&category!=='all'&&Object.values(categories).includes(category)?'/'+category:'/search';
 return url(path,{...more,query:more.q,q:'',mode:more.offer?'offer':''})
};
const categoryNames={'single':t('Thẻ lẻ','Trading Cards'),'new-arrivals':t('Hàng mới','New arrivals'),sale:'Sale','box-pack':'Box & Pack',accessories:t('Phụ kiện','Accessories')};
const keys={player:t('Cầu thủ','Player'),team:t('CLB','Club'),nation:t('Quốc gia','Country'),brand:t('Hãng','Brand'),set:t('Bộ thẻ','Set'),season:t('Mùa','Season')};
const stocks={available:t('Còn hàng','Available'),ready:t('Có sẵn','In stock'),order:t('Đặt trước','Pre-order'),sold:t('Hết hàng','Sold out')};
const modes={buy:t('Mua ngay','Buy now'),offer:t('Có trả giá','Accepts offers'),bid:t('Đấu giá','Auction')};
const sortNames={'created_on:desc':t('Mới nhất','Newest first'),'created_on:asc':t('Cũ nhất','Oldest first'),
 'price_min:asc':t('Giá tăng dần','Lowest price'),'price_min:desc':t('Giá giảm dần','Highest price'),'name:asc':'A → Z','name:desc':'Z → A'};
function criteria(f){
 return Object.entries(f).map(([k,v])=>({
  category:categoryNames[v]||v,stock:stocks[v]||v,min:t('Từ ','From ')+money(v),max:t('Đến ','Up to ')+money(v),
  offer:modes.offer,run:t('Số bản ','Print run ')+v
 })[k]||(keys[k]?keys[k]+' '+v:v)).join(' · ')
}
function filterForm(items,category){
 const form=el('form','','sx-form'),row=el('div','','sx-row'),adv=el('div','','sx-adv'),details=el('details'),tags=el('div','','sx-tags');
 form.setAttribute('aria-label',t('Lọc sản phẩm','Filter products'));
 const raw=params.get('query')||params.get('q')||'';
 const bounds=raw.match(/ AND price_min:\((?:>(\d{1,13})(?: AND )?)?(?:<(\d{1,13}))?\)$/);
 const initial=Object.fromEntries(params);
 initial.q=bounds?raw.slice(0,bounds.index):raw;
 if(bounds?.[1])initial.min=String(Number(bounds[1])+1);
 if(bounds?.[2])initial.max=String(Number(bounds[2])-1);
 initial.mode=params.get('mode')||(params.get('offer')==='1'?'offer':'buy');
 const selected=String(initial.type||'').split(',');
 function field(where,k,label,options,placeholder=''){
  const wrap=el('label'),node=el(options?'select':'input');node.name=k;
  if(options){
   for(const [value,text] of Object.entries(options))node.append(new Option(text,value));
   if(k==='grade'&&initial.grade&&/^(SCM|PSA|BGS|SGC|CGC|CSG|HGA|BVG|TAG|BAS)(?: (?:10|[1-9])(?:[.]5)?)?$/.test(initial.grade)&&!Object.hasOwn(options,initial.grade))
    node.append(new Option(initial.grade,initial.grade));
   if(Object.hasOwn(options,initial[k])||[...node.options].some(o=>o.value===initial[k]))node.value=initial[k]
  }else{
   node.type=k==='q'?'search':'text';node.maxLength=120;node.autocomplete='off';
   node.value=initial[k]||'';node.placeholder=placeholder;
   if(k==='min'||k==='max'){node.inputMode='numeric';node.maxLength=16}
   if(keys[k]||k==='run'){
    const choices=k==='run'?['/5','/10','/25','/50','/99','<=25','<=99']:
     [...new Set(items.map(p=>p[k]).filter(Boolean))].sort((x,y)=>x.localeCompare(y,'vi')).slice(0,2500);
    const list=el('datalist');list.id='sx-'+k;
    for(const v of choices){const opt=el('option');opt.value=v;list.append(opt)}
    node.setAttribute('list',list.id);wrap.append(list)
   }
  }
  wrap.append(el('span',label),node);where.append(wrap);return node
 }
 field(row,'q',t('Tìm kiếm','Search'),null,t('MU, CR7, Chelsea Auto…','Player, team, set…'));
 field(row,'min',t('Giá từ (₫)','Min (₫)'),null,'0');field(row,'max',t('Đến (₫)','Max (₫)'),null,t('Tối đa','No limit'));
 const sort=field(row,'sortby',t('Sắp xếp','Sort by'),{'':t('Mặc định','Default'),...sortNames});
 const extra=el('div','','sx-adv');extra.style.margin='0';extra.style.gridTemplateColumns='repeat(2,minmax(0,1fr))';
 const mode=field(extra,'mode',t('Hình thức','Purchase type'),modes);
 if(['sale','new-arrivals','pre-order'].includes(category))mode.querySelector('option[value=bid]')?.remove();
 const stock=field(extra,'stock',t('Tình trạng hàng','Availability'),{'':t('Tất cả','All'),...stocks});
 for(const [k,label] of Object.entries(keys))field(adv,k,label);
 field(adv,'grade',t('Chấm điểm','Grading'),{'':t('Tất cả','All'),Raw:'Raw',graded:t('Đã chấm','Graded'),SCM:'SCM',PSA:'PSA',BGS:'BGS',SGC:'SGC',CGC:'CGC'});
 field(adv,'run',t('Số bản','Print run'),null,'/25, <=99');
 for(const type of ['Auto','Patch','Relic','RPA','RC','Numbered','Insert','Parallel','Base','Case Hit']){
  const label=el('label'),check=el('input');check.type='checkbox';check.name='type';check.value=type;check.checked=selected.includes(type);
  label.append(check,type);tags.append(label)
 }
 details.open=Object.keys({...keys,run:1,type:1,grade:1}).some(k=>initial[k]);
 details.append(el('summary',t('Lọc theo cầu thủ, CLB, bộ thẻ, loại thẻ và số bản','Filter player, club, set, type and print run')),adv,tags);
 const actions=el('div','','sx-tools'),go=el('button',t('Tìm & lọc','Search'),'sx-btn sx-go');go.type='submit';
 const save=button(t('♡ Lưu tìm kiếm','♡ Save search'),()=>{
  const f=read();if(!f)return;
  if(!Object.keys(f).length)return message(t('Chọn ít nhất một tiêu chí.','Choose at least one filter.'));
  change('search',null,f)
 });
 const reset=a(route+(category==='single'?'?page=1':''),t('Xóa bộ lọc','Reset filters'),'sx-btn');
 const note=el('p','','sx-note');
 actions.append(go,save,reset);form.append(row,extra,details,actions,note);
 function adjust(){
  const bidding=mode.value==='bid';stock.disabled=bidding;
  save.hidden=bidding||stock.value==='sold';
  note.textContent=bidding?t('Lọc theo giá hiện tại. Bật nhắc qua email và chuông trước khi kết thúc 10 phút.','Filter current bids. Get email and bell reminders 10 minutes before closing.'):
   stock.value==='sold'?t('Đang lọc sản phẩm đã hết hàng.','Showing sold out products.'):
   t('Lưu tìm kiếm để nhận thông báo ở chuông khi có hàng mới phù hợp.','Save this search for new arrivals in your notification bell.');
  for(const option of sort.options)option.disabled=bidding&&option.value.startsWith('created_on');
  if(sort.selectedOptions[0]?.disabled)sort.value=''
 }
 function read(){
  const data=new FormData(form),f=category?{category}:{};
  for(const k of ['q','min','max',...Object.keys(keys),'grade','run','stock']){
   let val=String(data.get(k)||'').trim();if(!val)continue;
   if(k==='min'||k==='max'){
    if(!/^(?:\d+|\d{1,3}(?:[.,\s]\d{3})+)$/.test(val))return message(t('Nhập giá bằng số nguyên, ví dụ 150.000.','Enter whole đồng, e.g. 150,000.'));
    val=val.replace(/[.,\s]/g,'');
    if(val.length>12)return message(t('Giá không hợp lệ.','Invalid price.'))
   }
   if(k==='run'&&!/^(?:<=|\/)?[1-9]\d{0,5}$/.test(val))return message(t('Nhập dạng /25 hoặc <=99.','Use /25 or <=99.'));
   if(val.length>120)return message(t('Vui lòng rút gọn từ khóa.','Shorten the search.'));
   f[k]=val
  }
  if(f.min&&f.max&&Number(f.min)>Number(f.max))return failure(Error('range'));
  if(mode.value==='offer')f.offer='1';
  if(data.has('type'))f.type=data.getAll('type').join(',');
  return f
 }
 adjust();mode.onchange=adjust;stock.onchange=adjust;
 return {form,sort,mode,stock,read,go}
}
function resultGrid(rows,box,skip=0){
 const grid=el('div','','sx-grid'),count=el('h2',rows.length.toLocaleString('vi-VN')+' '+t('kết quả','results'));
 count.setAttribute('aria-live','polite');
 const heading=el('div','','sx-top');heading.append(count);
 if(!rows.length){
  const empty=el('p',t('Chưa có sản phẩm phù hợp. Thử bỏ bớt tiêu chí hoặc xem hàng mới.','No matching products. Try fewer filters or see new arrivals.'));
  box.replaceChildren(heading,empty,a('/new-arrivals',t('Xem hàng mới →','See new arrivals →'),'sx-btn'));return
 }
 const center=el('div','','sx-center'),more=button('',()=>draw());
 center.append(more);box.replaceChildren(heading,grid,center);
 let n=Math.min(skip,Math.floor((rows.length-1)/24)*24);
 if(n){const prev=button(t('Xem từ đầu','Back to first results'),()=>resultGrid(rows,box));heading.append(prev)}
 function draw(){
  for(const p of rows.slice(n,n+24))grid.append(card(p));
  n+=24;more.hidden=n>=rows.length;
  more.textContent=t('Xem thêm','Load more')+' · '+Math.max(0,rows.length-n);
  sync()
 }
 draw()
}
async function explorer(items){
 const search=route==='/search',category=search?'':targetCategory;
 const section=search?(document.querySelector('#sc-product-query,.sc-search-bar,form.s-large')?.closest('section')||
  document.querySelector('section.s-ui.s-section.s-wrap')):document.querySelector('.sc-catalog,section.s-ui.s-section.s-wrap');
 if(!section||!search&&!category)return;
 const native=search?[...section.children].filter(n=>!n.matches('h1,script,style,link,#scm-sales')):
  [...section.querySelectorAll(':scope>.sc-shop,:scope>.s-empty,:scope>.s-grid,:scope>.sc-live,:scope>.s-heading select,:scope>.s-heading .sortPagiBar')];
 const hasProducts=section.querySelector('.s-tile');
 const {form,read,sort,mode,stock,go}=filterForm(items,category);
 const wrapper=el('div','','sx'),box=el('div');wrapper.append(nav(),form,box);
 const anchor=search?section.querySelector('h1'):section.querySelector('.sc-shop,.s-empty,.s-grid');
 if(!search&&anchor)anchor.before(wrapper);else if(anchor)anchor.after(wrapper);else section.append(wrapper);
 let seq=0;
 async function apply(initial=false){
  const filters=read();if(!filters)return;
  const id=++seq,isBid=mode.value==='bid',sortBy=sort.value;
  const page=initial?Number(params.get('page')):1;
  go.disabled=true;box.setAttribute('aria-busy','true');
  try{
   let rows;
   if(isBid)rows=(await request('collect',{op:'lots',filters})).lots;
   else if(Object.keys(filters).every(k=>k==='category')){
    rows=items.filter(p=>!category||p.categories.includes(category))
   }else{
    const result=await request('collect',{op:'search',filters});
    const ids=new Set(result.ids);rows=items.filter(p=>ids.has(p.id))
   }
   if(seq!==id)return;
   const sorters={'created_on:asc':(x,y)=>x.created-y.created,'created_on:desc':(x,y)=>y.created-x.created,
    'price_min:asc':(x,y)=>x.price-y.price,'price_min:desc':(x,y)=>y.price-x.price,
    'name:asc':(x,y)=>x.title.localeCompare(y.title,'vi'),'name:desc':(x,y)=>y.title.localeCompare(x.title,'vi')};
   if(sortBy)rows.sort(sorters[sortBy]);else if(!isBid)rows.sort((x,y)=>Number(y.available)-Number(x.available));
   const plain=initial&&!search&&!sortBy&&mode.value==='buy'&&Object.keys(filters).length===1;
   if(plain&&hasProducts&&!rows.length){wrapper.remove();return}
   if(plain&&hasProducts&&category!=='single'&&!['new-arrivals','sale','slabay','scm-exclusive'].includes(category)){
    box.replaceChildren();return
   }
   resultGrid(rows,box,Number.isInteger(page)&&page>1?(page-1)*24:0);
   for(const n of native)n.classList.toggle('sx-quiet',!(plain&&n.matches('.sc-live')));
   if(!initial){
    const {category,offer,q,...f}=filters;
    history.replaceState(null,'',url(route,{query:q,...f,mode:mode.value==='buy'?'':mode.value,sortby:sortBy,page:category==='single'?'1':''}))
   }
  }catch(e){
   if(id===seq){
    if(!initial)failure(e);
    else if(!hasProducts)box.replaceChildren(el('p',t('Chưa tải được danh sách. Hãy bấm Tìm & lọc để thử lại.','Unable to load results. Try again.')))
   }
  }finally{if(id===seq){go.disabled=false;box.removeAttribute('aria-busy')}}
 }
 form.onsubmit=e=>{e.preventDefault();apply()};
 for(const e of [sort,mode,stock])e.addEventListener('change',()=>apply());
 await apply(true)
}
function showMissing(bar,x,txt){
 const line=el('div','','sx-line');line.append(txt,
  button(t('Bỏ lưu','Remove'),()=>change(x.kind,x.ref,null,true)));bar.append(line)
}
let savedDialog,renderNo=0;
async function showSaved(){
 if(!member)return;
 if(!savedDialog){
  savedDialog=el('dialog','','sx');document.body.append(savedDialog);
  savedDialog.setAttribute('aria-label',savedTitle);
  savedDialog.onclose=()=>{if(location.hash.startsWith('#scm-saved'))history.replaceState(null,'',location.pathname+location.search)}
 }
 const dialog=savedDialog,r=++renderNo,top=el('div','','sx-top'),body=el('div',t('Đang tải…','Loading…'));
 top.append(el('h2',savedTitle),button(t('Đóng','Close'),()=>dialog.close()));
 dialog.replaceChildren(top,body);if(!dialog.open)dialog.showModal();
 try{
  const [saved,rows,sales]=await Promise.all([loadMine(),catalog().catch(()=>null),request('auction/featured.json').catch(()=>null)]);
  if(renderNo!==r)return;
  body.replaceChildren();
  const highlight=location.hash.match(/^#scm-saved-(\d+)$/)?.[1];
  const section=(title)=>{const bar=el('div','','sx-top');bar.append(el('h2',title));body.append(bar)};
  if(highlight){
   const p=rows?.find(x=>x.id===highlight);section(t('Hàng mới khớp tìm kiếm','New match'));
   if(p){const grid=el('div','','sx-grid');grid.append(card(p));body.append(grid)}
   else body.append(el('p',t('Sản phẩm tạm thời không hiển thị.','Listing currently unavailable.')))
  }
  section(t('Tìm kiếm đã lưu','Saved searches'));
  for(const x of saved.filter(x=>x.kind==='search'))showMissing(body,x,a(filterLink(x.filters),criteria(x.filters)));
  if(!saved.some(x=>x.kind==='search'))body.append(a(singles,t('Chọn tiêu chí và lưu tìm kiếm →','Set up a saved search →')));
  section(t('Phiên đang theo dõi','Watched auctions'));
  for(const x of saved.filter(x=>x.kind==='sale')){
   const lot=sales?.lots?.find(i=>String(i.shareCode)===x.ref);
   showMissing(body,x,a('/dau-gia?page='+x.ref,'#'+x.ref+' · '+(lot?lot.title:sales?t('Đã đóng hoặc tạm dừng','Closed or paused'):t('Xem phiên','View auction'))))
  }
  if(!saved.some(x=>x.kind==='sale'))body.append(a('/dau-gia',t('Xem các phiên đang mở →','View live auctions →')));
  section(t('Thẻ và sản phẩm yêu thích','Favourite cards & products'));
  const grid=el('div','','sx-grid');body.append(grid);
  const favourites=saved.filter(x=>x.kind==='card'||x.kind==='lot');
  for(const x of favourites){
   if(x.kind==='lot'){
    const lot=sales?.lots?.find(i=>String(i.shareCode)===x.ref);
    if(lot)grid.append(card(lot,false));
    else showMissing(body,x,a('/dau-gia?page='+x.ref,'#'+x.ref+' · '+(sales?t('Đã đóng hoặc tạm dừng','Closed or paused'):t('Xem phiên','View auction'))));
    continue
   }
   const p=rows?.find(p=>p.id===x.ref);
   if(p)grid.append(card(p));else showMissing(body,x,t('Sản phẩm tạm ẩn','Unavailable')+' #'+x.ref)
  }
  if(!favourites.length)body.append(a(singles,t('Khám phá thẻ lẻ →','Discover cards →')));
  sync()
 }catch(e){body.replaceChildren(el('p',t('Chưa thể tải danh sách.','Unable to load your list.')),button(t('Thử lại','Retry'),showSaved))}
}
function accountNav(){
 if(!member||route!=='/account')return;
 const list=document.querySelector('#sc89 .ca-nav .ca-list,.col-left-ac .block-account ul'),link=a(savedPath,savedTitle);
 if(list){const row=el('li');
  link.style.cssText='display:flex;align-items:center;gap:12px';
  link.prepend(el('span','♡'));link.append(el('span','›'));link.lastChild.style.marginLeft='auto';
  row.append(link);list.append(row)}
 else{link.className='sx-btn';document.querySelector('main,.s-bar')?.insertAdjacentElement('afterend',link)}
 const update=()=>{if(/^#scm-saved(?:-\d+)?$/.test(location.hash))showSaved();else savedDialog?.close()};
 link.onclick=()=>{if(location.hash==='#scm-saved')showSaved()};
 addEventListener('hashchange',update);update()
}

function updateLinks(items){
 const shown=new Set(items?.filter(p=>p.available).flatMap(p=>p.categories)||[]);
 for(const link of document.querySelectorAll('a[href]')){
  if(link.origin!==location.origin)continue;
  const alias=link.pathname.replace(/^\/(?:collections\/)?/,'').replace(/\/$/,'');
  const label=link.textContent.trim().replace(/[↗→›▸▼]+$/,'').trim();
  if((/^(?:thẻ lẻ|trading cards|single cards|football cards)$/i.test(label)||link.matches('.sc-single'))&&
     /^(?:football-cards|trading-cards|autograph|single-cards)$/.test(alias))link.href=url(singles);
  if(items&&['slab-accessories','bowys','sleeves','slabay','scm-exclusive','new-arrivals','sale'].includes(alias)&&
     link.closest('nav,.s-bar,.s-cats,.s-foot')&&!shown.has(alias)&&!link.querySelector('img')){
   const li=link.closest('li');
   (li&&li.querySelectorAll('a').length===1?li:link).classList.add('sx-quiet')
  }
 }
}
function nativeTiles(items){
 const byUrl=new Map(items.map(p=>[new URL(p.url,location.origin).pathname.replace(/\/$/,''),p]));
 const find=node=>byUrl.get(node.querySelector('a[href]')?.pathname.replace(/\/$/,''));
 for(const tile of document.querySelectorAll('article.s-tile:not(.sx-native)')){
  const info=tile.querySelector('.s-info'),p=find(tile);
  if(!p)continue;
  applyTilePrice(tile,p);
  tile.classList.add('sx-native');tile.append(scmHeart('card',p.id));
  const stock=scmStock(p);if(stock&&info)info.prepend(stock);
  // Unfiltered Sapo categories use native tiles with just a product link.
  // Keep the original link, inventory and display price outside the new form.
  if(!tile.querySelector('form')&&typeof mountCollectorCart!=='undefined'){
   const pair=mountCollectorCart.pair(p);
   tile.querySelector('a.sc-quick-options')?.remove();
   tile.append(pair)
  }
 }
 if(typeof mountCollectorCart==='undefined')return;
 const products=new Map();
 for(const p of items)for(const v of p.variants||[])products.set(String(v.id),p);
 for(const form of document.querySelectorAll('form.sc-quick,form.product-action,#add-to-cart-form')){
  const p=products.get(form.elements.variantId?.value)||find(form);
  if(!p)continue;
  if(form.matches('.item_product_main>form.product-action')){
   // The original overlay is desktop-only. Give related items a persistent pair.
   if(form.parentElement.querySelector(':scope>form.sx-quick'))continue;
   const pair=mountCollectorCart.pair(p);
   form.after(pair);
   form.querySelector('.product-thumbnail>.action')?.classList.add('sx-quiet')
  }else{
   if(form.matches('form.sc-quick'))mountCollectorCart(form);
   mountCollectorCart.buyNow(form,p)
  }
 }
}
function shelfHearts(){
 for(const grid of document.querySelectorAll('.sc-live .sc-tiles')){
  // Keep the link and the heart as separate keyboard targets when the shelf refreshes.
  function draw(){
   for(const link of grid.querySelectorAll(':scope > a.sc-tile[href]')){
    const u=new URL(link.href),code=u.searchParams.get('page');
    if(u.origin!==location.origin||u.pathname!=='/dau-gia'||!(/^[1-9]\d{4,11}$/).test(code||''))continue;
    const clock=link.querySelector('.sc-meta time[data-end]');
    if(clock)besideClock(clock,Number(clock.dataset.end));
    const tile=el('div','','sx-lot-tile');
    link.replaceWith(tile);tile.append(link,scmHeart('lot',code))
   }
  }
  draw();new MutationObserver(draw).observe(grid,{childList:true})
 }
}
function liveWatch(){
 const root=document.querySelector('#scm-auction');
 if(!root||params.has('quan-tri')||params.has('doi-tac')||params.has('kho'))return;
 function draw(){
  let added=false;
  for(const lot of root.querySelectorAll('article.sl-lot')){
   const live=lot.querySelector('.sl-live'),price=lot.querySelector('.sl-price');
   const countdown=live&&lot.querySelector('.sl-status .sl-count');
   if(countdown)besideClock(countdown,Number(countdown.querySelector('time[data-until]')?.dataset.until));
   const code=new URL(lot.querySelector('h2 a.sl-open')?.href||location.href).searchParams.get('page');
   const old=lot.querySelector('.sx-lot-actions');
   if(!live||!price||!/^[1-9]\d{4,11}$/.test(code||'')){old?.remove();continue}
   if(old?.dataset.code===code)continue;
   old?.remove();
   const n=el('div','','sx-lot-actions');n.dataset.code=code;n.dataset.slRaw='';
   n.append(scmHeart('lot',code),scmHeart('sale',code));price.after(n);added=true
  }
  if(added)sync()
 }
 draw();
 const observer=new MutationObserver(changes=>{
  if(changes.some(x=>Array.from(x.addedNodes).some(n=>n.nodeType===1&&n.matches('.sl-lot,.sl-live,.sl-price,div,section,main,article'))))draw()
 });
 observer.observe(root,{subtree:true,childList:true})
}
async function home(items){
 const original=document.querySelector('section.sc-retail');if(!original)return;
 const active=items.filter(x=>x.available),rows=active.filter(x=>x.single);
 if(!active.length)return;
 const container=el('section','','sx s-wrap'),hero=el('div','','sx-hero'),copy=el('div');
 copy.append(el('h2',t('Tìm thẻ cho bộ sưu tập','Find cards for your collection')),
  el('p',t('Tìm theo cầu thủ, CLB hoặc bộ thẻ. Lưu tìm kiếm để nhận tin khi có thẻ mới.','Search by player, club or set. Save your search to hear about new cards.')));
 hero.append(copy,a(singles,t('Khám phá thẻ lẻ →','Explore trading cards →'),'sx-btn'));
 container.append(hero,nav());
 const personal=el('div');
 function shelf(title,href,products,to=container){
  if(!products.length)return;
  const heading=el('div','','sx-top'),grid=el('div','','sx-grid sx-rail');
  heading.append(el('h2',title),a(href,t('Xem tất cả →','View all →')));
  const showBid=href==='/dau-gia';
  if(showBid)grid.classList.add('sx-bid-rail');
  for(const p of products.slice(0,10))grid.append(card(p,showBid));
  to.append(heading,grid)
 }
 shelf(t('Hàng mới về','New arrivals'),'/new-arrivals',active.filter(p=>p.categories.includes('new-arrivals')));
 container.append(personal);
 shelf(t('Đang giảm giá','On sale'),'/sale',active.filter(p=>p.compare>p.price));
 shelf(t('Thẻ dưới 200.000₫','Cards under 200,000₫'),singles+'&max=199999&stock=available',rows.filter(p=>p.price<200000));
 shelf(t('Thẻ chữ ký','Autographs'),singles+'&type=Auto',rows.filter(p=>p.types.includes('Auto')));
 shelf(t('Thẻ mảnh áo','Patch cards'),singles+'&type=Patch',rows.filter(p=>p.types.includes('Patch')));
 shelf('Box & Pack','/box-pack',active.filter(p=>p.categories.includes('box-pack')));
 const grading=el('div','','sx-hero'),desc=el('div');
 desc.append(el('h2','SCM Grading'),el('p',t('Tra chứng nhận và xem có bao nhiêu thẻ cùng phiên bản đạt từng mức điểm.','Look up a certificate and explore grades by card version.')));
 grading.append(desc,a('/grading',t('Tra cứu Grading →','Explore grading →'),'sx-btn'));if(![...document.querySelectorAll('main h2')].some(n=>n.textContent.trim().toLowerCase()==='scm grading'))container.append(grading);
 original.before(container);if(container.querySelector('.sx-grid'))original.classList.add('sx-quiet');
 const live=document.querySelector('.sc-live[data-sc-kind="home"]');
 if(live){
  const soon=el('section','','sx s-wrap');
  live.before(soon);
  let last='',lots=[],offset=0;
  function nearest(){
   const now=Math.floor((Date.now()+offset)/1000);
   const next=lots.filter(x=>x.end>now).sort((x,y)=>x.end-y.end).slice(0,10);
   const key=next.map(x=>x.shareCode+'-'+x.price+'-'+x.end).join();
   if(key===last)return;
   last=key;soon.replaceChildren();
   live.classList.toggle('sx-quiet',!!next.length);
   if(next.length){
    shelf(t('Phiên kết thúc sớm nhất','Ending soonest'),'/dau-gia',next,soon);
    for(const [i,tile] of [...soon.querySelectorAll('.sx-card')].entries()){
     const clock=el('span','','sx-stock sx-countdown');clock.dataset.until=next[i].end;
     const meta=tile.querySelector('.sx-meta'),row=el('div','','sx-bid-times');
     row.append(clock,meta.querySelector('.sx-bid-end'));meta.prepend(row)
    }
    sync()
   }
  }
  function tick(){
   if(document.hidden)return;
   nearest();
   for(const clock of soon.querySelectorAll('[data-until]')){
    const sec=Math.max(0,Number(clock.dataset.until)-Math.floor((Date.now()+offset)/1000));
    clock.textContent=t('Còn ','Ends in ')+[Math.floor(sec/3600),Math.floor(sec/60)%60,sec%60].map(x=>String(x).padStart(2,'0')).join(':')
   }
  }
  let reading=false;
  async function update(){
   if(document.hidden||reading)return;
   reading=true;
   try{
    const r=await request('auction/featured.json');
    if(!Array.isArray(r.lots)||!r.now)throw Error('service');
    offset=r.now*1000-Date.now();lots=r.lots
   }catch{lots=[]}finally{reading=false;tick()}
  }
  update();setInterval(tick,1000);setInterval(update,25000);
  document.addEventListener('visibilitychange',update)
 }
 sync();
 if(!member)return;
 const saved=await loadMine();
 const cards=new Set(saved.filter(x=>x.kind==='card').map(x=>x.ref));
 const likes=items.filter(x=>cards.has(x.id)),queries=saved.filter(x=>x.kind==='search').slice(0,4);
 const ids=new Set();
 await Promise.allSettled(queries.map(async x=>{
  const result=await request('collect',{op:'search',filters:x.filters});
  for(const id of result.ids)ids.add(id)
 }));
 const selected=active.filter(x=>!cards.has(x.id)&&(ids.has(x.id)||likes.some(y=>
   (x.player&&y.player===x.player)||(x.team&&y.team===x.team)||(x.set&&x.set===y.set&&x.brand===y.brand))));
 shelf(t('Theo sở thích của bạn','Picked for you'),savedPath,selected,personal);
 if(!selected.length)shelf(savedTitle,savedPath,likes,personal);
 sync()
}
async function start(){
 if(self!==top||/^\/(?:checkout|checkouts|cart|admin|account\/(?:login|register|logout|orders))\b/.test(route))return;
 updateLinks();accountNav();liveWatch();shelfHearts();
 const browse=route==='/'||route==='/search'||targetCategory||document.querySelector('.s-tile');
 const detail=document.querySelector('.s-detailcopy,.scm-stock-detail,#scm-offers[data-product],h1.title-product,#add-to-cart-form');
 if(member&&(browse||detail||document.querySelector('#scm-auction')))loadMine().then(sync).catch(()=>{});
 if(!browse&&!detail)return;
 const rows=await catalog();
 updateLinks(rows);nativeTiles(rows);
 if(route==='/')await home(rows);
 if(route==='/search'||targetCategory)await explorer(rows);
 sync()
}
addEventListener('pagehide',()=>{
 proofPromise=null;pending=null;mine=null;
 if(savedDialog){savedDialog.replaceChildren();savedDialog.close()}
});
addEventListener('pageshow',event=>{
 if(event.persisted&&member){
  sync();loadMine().then(sync).catch(()=>{});
  if(route==='/account'&&location.hash.startsWith('#scm-saved'))showSaved()
 }
});
start().catch(()=>{});
