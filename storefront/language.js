// Existing auction, menu and shelf code use ?lang=en. Keep the same single source of truth.
(()=>{
 'use strict';
 const en=new URLSearchParams(location.search).get('lang')==='en';
 const current=en?'en':'vi';
 const remember=lang=>{
  try{localStorage.setItem('scm.store.language',lang)}catch{}
 };
 const privatePath=/^\/(?:account|checkout|checkouts|cart|admin|orders|payments|apps)(?:\/|$)/;
 function mount(){
  let head=document.querySelector('.sc-deals67');
  if(!head){
   const bar=document.querySelector('.s-bar');
   if(!bar)return;
   head=document.createElement('div');
   head.className='sc-deals67 s-ui';
   bar.before(head);
  }
  const nav=document.createElement('nav');
  nav.id='sc-locale';
  nav.setAttribute('aria-label',en?'Language':'Ngôn ngữ');
  for(const [code,label] of [['vi','Tiếng Việt'],['en','English']]){
   const a=document.createElement('a');
   const setLink=()=>{
    const u=new URL(location.href);
    u.searchParams.set('lang',code);
    a.href=u.href;
   };
   setLink();
   a.lang=a.hreflang=code;
   a.setAttribute('aria-label',label);
   a.title=label;
   if(code===current)a.setAttribute('aria-current','true');
   for(const [suffix,text] of [['long',label],['short',code.toUpperCase()]]){
    const span=document.createElement('span');
    span.className='sc-language-'+suffix;
    span.textContent=text;
    a.append(span);
   }
   a.addEventListener('click',e=>{
    setLink(); // The shelf, pagination or hashes may have changed while browsing.
    if(e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;
    remember(code);
    if(code===current)e.preventDefault();
   });
   nav.append(a);
  }
  head.classList.add('sc-language-head');
  head.append(nav);
  document.querySelectorAll('.sc-catalog .sc-switch').forEach(a=>a.hidden=true);
 }
 const labels=new Map(Object.entries({
  'Danh mục':'Browse','Danh mục sản phẩm':'Browse products','Danh mục SCM':'SCM categories',
  'Đóng danh mục':'Close menu','Khám phá':'Discover','Tất cả sản phẩm':'All products',
  'Mua sắm':'Shop','Đấu giá':'Auctions','Thẻ lẻ':'Trading Cards','Phụ kiện':'Supplies',
  'Tài khoản':'Account','Giỏ hàng':'Cart','Trang chủ':'Home','Tìm thẻ…':'Search…','Tìm thẻ...':'Search…',
  'Tìm kiếm':'Search','Từ khóa':'Search cards','Từ khóa tìm kiếm':'Search query',
  'Tên thẻ, cầu thủ, bộ sưu tập…':'Card, player or collection…','Tìm kiếm sản phẩm':'Product search',
  'Đang đấu giá':'Live auctions','Mua ngay':'Buy now','Xem thêm':'Show more',
  'Hết hàng':'Sold out','Còn hàng':'In stock','Liên hệ':'Contact us','Tồn kho:':'In stock:',
  'Chưa có sản phẩm trong danh mục này':'No products in this category yet',
  'Xem tất cả sản phẩm →':'View all products →','Xem tất cả sản phẩm':'View all products',
  'Sắp xếp':'Sort by','Sắp xếp:':'Sort by:','Sắp xếp theo':'Sort by','Sắp xếp theo:':'Sort by:',
  'Mặc định':'Default','Tên A-Z':'Name A–Z','Tên Z-A':'Name Z–A','Giá tăng dần':'Price low to high',
  'Giá giảm dần':'Price high to low','Giá thấp đến cao':'Price low to high','Giá cao đến thấp':'Price high to low',
  'Mới nhất':'Newest','Cũ nhất':'Oldest','Hàng mới nhất':'Newest','Hàng cũ nhất':'Oldest','Bán chạy nhất':'Best sellers',
  'Trang trước':'Previous page','Trang sau':'Next page','Trang tiếp':'Next page','Trước':'Previous','Sau':'Next',
  'Cửa hàng':'Store','Hỗ trợ':'Support','Kết nối':'Connect','Lên đầu trang ↑':'Back to top ↑',
  'Hà Nội, Việt Nam':'Hanoi, Vietnam','Chủ quản website':'Website operator',
  'Tra cứu tại Bộ Công Thương ↗':'Verify with the Ministry of Industry and Trade ↗',
  'Thông tin và chính sách':'Information and policies','Giới thiệu SCM':'About SCM',
  'Điều kiện giao dịch':'Terms of sale','Quy định đấu giá':'Auction rules','Thanh toán':'Payment',
  'Giao hàng và kiểm hàng':'Shipping and inspection','Đổi trả và hoàn tiền':'Returns and refunds',
  'Bảo vệ dữ liệu cá nhân':'Privacy policy','Khiếu nại và giải quyết tranh chấp':'Complaints and disputes'
 }));
 function translate(value){
  const str=value.trim();
  if(!str)return value;
  const replacement=labels.get(str)??str.replace(/^Tồn kho:\s*/,'In stock: ').replace(/^Từ (?=\d)/,'From ')
    .replace(/^Trang (\d+)$/,'Page $1').replace(/^(\d+) kết quả cho “/,'$1 results for “')
    .replace(/^Không tìm thấy “/,'No results for “');
  return value.replace(str,()=>replacement);
 }
 function english(){
  const scope='.s-bar,.s-foot,.sc81-info,.sc-deals67>a,.sc-crumb,.breadcrumb,.s-heading,.s-find,.s-section>.s-title,.s-section>.s-find+p,.s-empty,.s-picture>span,.s-cost,.scm-stock-tile,.scm-stock-detail,.sc-live>.sc-more,.pagination,.nav_pagi,#sort-by';
  for(const root of document.querySelectorAll(scope)){
   const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
   for(let text=walker.nextNode();text;text=walker.nextNode()){
    const el=text.parentElement;
    if(el.closest('script,style,textarea,[contenteditable],form.sc-quick'))continue;
    const next=translate(text.data);
    if(text.data===next)continue;
    if(el.tagName==='OPTION'&&!el.hasAttribute('value'))el.value=el.value;
    text.data=next;
   }
   for(const el of [root,...root.querySelectorAll('[aria-label],[title],[placeholder]')]){
    for(const key of ['aria-label','placeholder','title']){
     const value=el.getAttribute(key);
     if(value&&labels.has(value.trim()))el.setAttribute(key,translate(value));
    }
   }
  }
  for(const el of document.querySelectorAll('.sc-deals67 [data-sc-en],.sc-catalog [data-sc-en],.sc-quick-options[data-sc-en]')){
   if(!el.children.length&&!el.closest('form.sc-quick'))el.textContent=el.dataset.scEn;
  }
  for(const a of document.querySelectorAll('.s-bar a,.s-foot a,.sc-deals67>a,.s-cats a,.s-heading a,.s-tile>a,.sc-crumb a,.breadcrumb a,.s-empty a,.pagination a,.nav_pagi a,.sc-shop a,.sc-quick-options,a[data-sc-route]')){
   if(!a.getAttribute('href')||a.getAttribute('href').startsWith('#')||a.hasAttribute('download'))continue;
   let u;
   try{u=new URL(a.href)}catch{continue}
   if(u.origin!==location.origin||privatePath.test(u.pathname)||u.searchParams.has('lang'))continue;
   u.searchParams.set('lang','en');
   a.href=u.pathname+u.search+u.hash;
  }
  for(const form of document.querySelectorAll('form.s-find[action="/search"]')){
   if(form.method!=='get'||form.querySelector('[name=lang]'))continue;
   const input=document.createElement('input');
   input.type='hidden';input.name='lang';input.value='en';
   form.append(input);
  }
 }
 function start(){
  if(document.getElementById('sc-locale')||privatePath.test(location.pathname))return;
  const params=new URLSearchParams(location.search);
  if(['quan-tri','doi-tac','ship'].some(k=>params.has(k)))return;
  if(/^\/dau-gia\/?$/.test(location.pathname)){
   // Let the auction's own selector navigate as usual, including its default URL without ?lang.
   document.addEventListener('change',e=>{
    if(e.target.id==='sl-lang'&&['vi','en'].includes(e.target.value))remember(e.target.value);
   },true);
  }
  mount();
  const sort=document.querySelector('.sc-catalog #sort-by select#sortBy');
  if(sort)sort.setAttribute('aria-label',en?'Sort by':'Sắp xếp');
  if(en){
   if(document.querySelector('.sc-catalog'))document.documentElement.lang='en';
   english();
  }
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});
 else start();
})();
