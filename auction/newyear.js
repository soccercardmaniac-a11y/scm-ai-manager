// New Year 2027. The server draws first. The wheel displays that receipt.
// Nothing from the account, winner list or voucher history enters local storage.
const prizes=[
 {key:'box',tier:'Giải nhất',n:1,label:'BOX BARÇA',name:'DAKA Barça Top Audience',amount:350,detail:'1 box DAKA Barça Top Audience'},
 {key:'packs',tier:'Giải nhì',n:2,label:'2 PACK SLAB',name:'2 pack slab ngẫu nhiên',amount:80,detail:'2 pack slab ngẫu nhiên, chọn bóng đá hoặc bóng rổ'},
 {key:'slab',tier:'Giải ba',n:5,label:'1 SLAB',name:'Chọn 1 slab',amount:40,detail:'Chọn 1 slab trị giá 40.000đ trong mục Thẻ lẻ'},
 {key:'top',tier:'Giải khuyến khích',n:10,label:'TOPLOADER',name:'1 bịch toploader SCM 35PT',detail:'1 bịch toploader SCM 35PT'},
 {key:'v10',tier:'Quà may mắn',n:182,label:'VOUCHER',name:'Voucher 10.000đ',amount:10,detail:'Voucher 10.000đ cho đơn từ 0đ trên website'}
];
const byKey=new Map(prizes.map((p,i)=>[p.key,{...p,i}]));
const voucher=p=>p.key==='v10';
const element=(tag,cls='',txt='')=>{
 const el=document.createElement(tag);
 if(cls)el.className=cls;
 if(txt)el.textContent=txt;
 return el
};
function button(cls,txt,click){
 const b=element('button',cls,txt);b.type='button';b.onclick=click;return b
}
function safeURL(value){
 if(typeof value!=='string'||!value.trim())return '';
 try{const url=new URL(value,location.href);return url.protocol==='https:'?url.href:''}catch{return ''}
}
function pictureURL(value){
 if(typeof value==='string'&&/^data:image\/(?:jpeg|png|webp);base64,/.test(value))return value;
 return safeURL(value)
}
function expiry(at){
 if(!Number.isFinite(at)||at<=0||at>=100000000000)return '';
 return 'Hạn dùng voucher đến '+new Date(at*1000).toLocaleString('vi-VN',{
  timeZone:'Asia/Ho_Chi_Minh',hour12:false,hour:'2-digit',minute:'2-digit',day:'2-digit',month:'2-digit',year:'numeric'
 })+' (giờ Việt Nam).'
}
function link(txt,url,cls='link'){
 const a=element('a',cls,txt);a.href=safeURL(url)||'/';return a
}
function image(url,alt=''){
 const img=element('img');img.alt=alt;img.decoding='async';img.referrerPolicy='no-referrer';
 img.onerror=()=>img.remove();img.src=url;return img
}
function stamp(at){
 return new Date(at*1000).toLocaleTimeString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',hour12:false})
}
function requestId(){
 return Array.from(crypto.getRandomValues(new Uint8Array(16)),i=>i.toString(16).padStart(2,'0')).join('')
}
function radial(n,fn){return Array.from({length:n},(_,i)=>'<g transform="rotate('+i*360/n+')">'+fn(i)+'</g>').join('')}
function fireworks(){
 return '<svg aria-hidden="true" viewBox="-112 -112 224 224" fill="none" stroke="currentColor">'+radial(24,i=>'<path d="M0 -18v-'+(i%2?38:65)+'" stroke-width="1.3"/><circle cy="'+(i%2?-65:-94)+'" r="2" fill="currentColor"/><path d="M0 -100v-7"/>')+'</svg>'
}
function icon(key){
 const inner=key==='box'?'<path d="m-20 -9 20-9 20 9v19L0 20l-20-10zM-20-9 0 1l20-10M0 1v19M-10-13l20 9v9"/>':
 key==='top'?'<rect x="-16" y="-17" width="25" height="30" rx="2"/><path d="M-11-11H4V8h-15zM15-11v29H-9"/>':
 key==='packs'?'<path d="m-19-11 13-5m-13 5 6 27 9-2M-5-13l20-3 5 29-20 3zm1 5 20-3M0 11l19-3"/><path d="m7-6 3 4 5 1-4 3v5L7 5 3 8 4 3 0 0l5-1z" fill="currentColor" stroke="none"/>':
 key==='slab'?'<rect x="-13" y="-18" width="26" height="36" rx="3"/><path d="M-13-8h26M-8-13H1M6-13h1M-7 11c0-7 14-7 14 0"/><circle cy="0" r="3"/>':
 '<path d="M-19-13h38v8a5 5 0 0 0 0 10v8h-38V5a5 5 0 0 0 0-10zM-7 7 7-7"/><circle cy="-5" cx="-6" r="2.1"/><circle cy="5" cx="6" r="2.1"/>';
 return '<g stroke="currentColor" fill="none" stroke-width="2.35" stroke-linecap="round" stroke-linejoin="round">'+inner+'</g>'
}
function wheel(){
 const sectors=prizes.map((p,i)=>'<g transform="rotate('+72*i+')" style="color:#fff0bc"><path d="M0 0 -137 -188.58A233 233 0 0 1 137 -188.58Z" fill="url(#ny-'+['red','navy','red','navy','wine'][i]+')" stroke="#ffcf78" stroke-width="2"/><g transform="translate(0 -190)">'+icon(p.key)+'</g><text y="-147" font-size="16" font-weight="800" letter-spacing="1.1" fill="#fff6da">'+p.label+'</text><text y="-104" font-size="46" font-weight="950" letter-spacing="-2" fill="url(#ny-gold)">'+(p.key==='top'?'35PT':p.amount+'K')+'</text></g>').join('');
 return '<svg viewBox="-280 -280 560 560" aria-hidden="true" focusable="false" text-anchor="middle">'+
 '<defs><linearGradient id="ny-gold" x1="0" x2="0.18" y1="0" y2="1"><stop stop-color="#fff9d8"/><stop offset=".37" stop-color="#ffdc84"/><stop offset=".65" stop-color="#e89436"/><stop offset=".87" stop-color="#ffdb81"/><stop offset="1" stop-color="#bb6a27"/></linearGradient>'+
 ['red','navy','wine'].map((col,i)=>'<linearGradient id="ny-'+col+'" x1="0" x2="0.25" y1="0" y2="1"><stop stop-color="'+['#e9223d','#193658','#9a1633'][i]+'"/><stop offset=".75" stop-color="'+['#9a0d1b','#06162f','#520822'][i]+'"/></linearGradient>').join('')+'</defs>'+
 '<circle r="273" fill="url(#ny-gold)" stroke="#fff2be" stroke-width="2"/><circle r="262" fill="#672029" stroke="#97270f" stroke-width="3"/>'+
 radial(40,i=>'<circle cy="-250" r="6.4" stroke="#cd792d" stroke-width="2" fill="'+(i%2?'#ffcb61':'#fffcd2')+'"/>')+
 '<circle r="239" fill="url(#ny-gold)"/>'+sectors+
 '<circle r="224" fill="none" stroke="#ffdb8d" stroke-width="1.5" stroke-dasharray="1 8" opacity=".8"/><circle r="82" fill="#200518" opacity=".28"/></svg>'
}
const styles=`
:host{display:block;isolation:isolate;font:15px/1.5 system-ui,-apple-system,"Segoe UI",Arial,sans-serif;font-variant-numeric:tabular-nums;color:#151f32;--red:#ae1023;--gold:#ffc658;--ink:#111e36;--line:#e7dfd6;text-align:left;color-scheme:light}
*{box-sizing:border-box} [hidden]{display:none!important} h1,h2,h3,p,figure{margin:0}button,a{font:inherit;-webkit-tap-highlight-color:transparent}button{background:none;border:none;cursor:pointer;color:inherit;padding:0}button:disabled{cursor:default}button:focus-visible,a:focus-visible,summary:focus-visible{outline:3px solid #0e9ce0;outline-offset:4px}a{color:inherit}img{display:block;max-width:100%}
.wrap{max-width:1160px;margin:0 auto;padding:14px clamp(8px,2vw,26px) 36px;background:#fcfaf7;border-radius:26px;container-type:inline-size}
.preview{background:#ffefba;color:#682000;font-weight:800;text-align:center;padding:12px;border:1px solid #e2ba4b;border-radius:14px;margin-bottom:12px}
.hero{display:grid;position:relative;isolation:isolate;grid-template-columns:1fr 1.12fr;grid-template-areas:"title game" "action game";align-items:center;border-radius:24px;overflow:hidden;padding:clamp(20px,4cqw,48px) clamp(22px,5.5cqw,60px);gap:20px;color:#fffae3;background:radial-gradient(ellipse at 74% 48%,#d7312c 2%,#a41023a8 35%,transparent 65%),radial-gradient(ellipse at 0 0,#a71022 4%,transparent 75%),linear-gradient(140deg,#5b0621,#42091e 55%,#1e061b)}
.hero:before{content:'';position:absolute;z-index:-1;inset:7px;border:1px solid #ffc25b77;border-radius:18px;pointer-events:none}
.hero:after{content:'';position:absolute;z-index:-2;inset:0;opacity:.19;background:repeating-conic-gradient(from 10deg at 72% 50%,#ee785c55 0deg,transparent 7deg,transparent 14deg)}
.burst{position:absolute;z-index:-1;pointer-events:none;color:#ffdd86;opacity:.34;width:23%}.burst svg,.wheel svg,.pointer svg{display:block;width:100%}.b1{top:-13%;left:30%}.b2{right:-8%;bottom:-15%;width:36%}.b3{bottom:-5%;left:-10%;opacity:.19}
.trim{display:flex;align-items:center;gap:12px;font-size:12px;line-height:1.25;font-weight:800;letter-spacing:1.8px;text-transform:uppercase;color:#ffecb9}
.trim img{width:50px;height:50px;border-radius:50%;object-fit:contain;background:#fff}
.title{grid-area:title;align-self:end;position:relative}
h1{margin:20px 0 13px;font-size:clamp(42px,6.5cqw,76px);font-weight:950;line-height:1.1;letter-spacing:-.052em;text-transform:uppercase;text-shadow:0 4px 0 #680415}
h1 span{display:block;color:#ffd366;font-style:italic}
.date{display:flex;align-items:center;gap:10px;flex-wrap:wrap;font-size:clamp(13px,1.6cqw,17px);font-weight:750}
.date strong{font-size:.82em;letter-spacing:1.2px;background:#ffdd88;color:#651025;border-radius:5px;padding:5px 9px}
.play{grid-area:game;position:relative;align-self:center;width:100%;max-width:500px;justify-self:center}
.wheel{filter:drop-shadow(0 14px 0 #4b0921) drop-shadow(0 18px 13px #25031980);position:relative}
.rotor{transform-origin:50% 50%;aspect-ratio:1;display:block}
.pointer{position:absolute;top:-3.2%;left:44.3%;width:11.4%;filter:drop-shadow(0 3px 3px #23031088)}
.hub{position:absolute;inset:36.8%;width:26.4%;height:26.4%;border-radius:50%;display:grid;place-items:center;background:linear-gradient(145deg,#fff8c9,#ffd172 23%,#ca6428 54%,#fff5ac 85%);box-shadow:inset 0 0 0 2px #ffeea9,0 6px 8px #34101b88;border:2px solid #812605}
.hub b{display:grid;place-items:center;position:absolute;inset:8%;border-radius:50%;font-weight:950;letter-spacing:-.03em;font-size:clamp(14px,2.1cqw,24px);background:radial-gradient(circle at 50% 20%,#e52c3b,#a20b1d 65%);box-shadow:0 3px 1px #5d0411,inset 0 0 0 1px #fff1b4a0;color:#fff1b2}
.hub:enabled:hover b,.cta:enabled:hover{filter:brightness(1.1)}
.action{grid-area:action;align-self:start;position:relative;max-width:410px;width:100%}
.stats{display:flex;align-items:center;justify-content:space-between;gap:6px;font-size:14px;color:#fff0d2;font-weight:650}.stats b{font-size:20px;color:#ffe189}
.track{height:5px;border-radius:6px;background:#3c061d;margin:8px 0 15px}.track i{display:block;height:100%;background:#ffce62;border-radius:6px;transition:width .35s}
.cta{display:flex;width:100%;min-height:55px;align-items:center;justify-content:center;font-size:18px;text-decoration:none;text-align:center;border-radius:13px;padding:11px 16px;line-height:1.25;color:#591124;font-weight:900;background:linear-gradient(#ffe797,#ffb139);box-shadow:inset 0 2px #fff3c5,0 4px #b8551a,0 8px 18px #2a031c77}
.cta:disabled{background:#f8ded0bb;box-shadow:none;color:#642239}.info{font-size:14px;color:#ffefdc;margin-top:17px;line-height:1.55;min-height:1.55em}
.refresh{color:#ffebbf;font-size:13px;text-decoration:underline;text-underline-offset:3px;margin-top:8px}
.group{margin-top:26px;padding:0 clamp(1px,1cqw,14px)}
.heading{display:flex;align-items:baseline;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:0 0 13px}
h2{font-size:clamp(21px,2.5cqw,30px);font-weight:900;line-height:1.25;letter-spacing:-.035em;color:var(--ink)}
.sub{font-size:13px;color:#655c5a}
.grid{display:grid;grid-template-columns:repeat(10,minmax(0,1fr));gap:13px}
.prize{display:flex;flex-direction:column;grid-column:span 3;border-radius:18px;overflow:hidden;border:1px solid var(--line);background:white;min-width:0}
.prize.packs{grid-column:span 4}
.visual{position:relative;height:clamp(165px,19cqw,220px);overflow:hidden;display:grid;place-items:center;isolation:isolate;background:radial-gradient(at 49% 80%,#eb4f2d,#a10721 70%,#710b23)}
.packs .visual{background:radial-gradient(at 50% 85%,#27639b,#122a4e 72%,#0c1931)}
.slab .visual{background:radial-gradient(at 50% 80%,#f6bc56,#c55a23 80%,#9d301b)}
.visual:before{content:'';position:absolute;z-index:-1;inset:0;opacity:.32;background:repeating-conic-gradient(from 10deg at center bottom,#ffe49c50 0,transparent 4deg,transparent 8deg)}
.visual .burst{left:-10%;top:-25%;width:68%}
.visual .photo{height:81%;width:80%;position:absolute;top:10%;left:10%;object-fit:contain;transform:rotate(-6deg);filter:drop-shadow(5px 11px 7px #1b071955);z-index:2}
.slab .photo{transform:rotate(8deg)}
.fan{position:absolute;bottom:7%;left:50%;width:23%;height:72%;transform-origin:50% 100%;filter:drop-shadow(-4px 6px 6px #09081788);border-radius:4px;object-fit:contain}
.placeholder{position:absolute;width:70px;height:70px;color:#fff2bf;opacity:.48;z-index:-1}
.descr{padding:16px;display:grid;gap:6px}
.tag{font-size:12px;text-transform:uppercase;letter-spacing:1px;font-weight:850;color:var(--red);display:flex;gap:8px;align-items:center}.tag strong{border-radius:6px;background:#ffefe5;padding:2px 6px;letter-spacing:0}
h3{font-size:clamp(17px,1.9cqw,22px);font-weight:850;line-height:1.24;letter-spacing:-.025em}.descr p,.body{color:#504b4a;font-size:14px}
.prize.ticket{grid-column:span 5;align-items:center;display:grid;grid-template-columns:auto 1fr;position:relative}
.value{position:relative;display:grid;place-items:center;font-size:clamp(26px,4.3cqw,52px);font-weight:950;color:#ffde8f;height:100%;padding:0 clamp(13px,2.5cqw,32px);background:linear-gradient(140deg,#c51b2d,#720820);letter-spacing:-.06em}
.top .value{width:clamp(110px,15cqw,175px);font-size:clamp(20px,3cqw,38px);padding:8px 13px}
.top .value img{max-height:115px;max-width:100%;object-fit:contain;transform:rotate(-5deg);filter:drop-shadow(0 3px 5px #47081766)}
.v10 .value{background:linear-gradient(140deg,#1f4168,#101b35)}
.value:after{content:'';position:absolute;top:0;right:-3px;height:100%;width:7px;background:radial-gradient(circle,#fff 3px,transparent 3.4px) 0 1px/7px 14px}
`;
const moreStyles=`
.rulebox,details.owner{background:white;border:1px solid var(--line);border-radius:16px;padding:18px;margin-top:18px}
.rules{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:14px 0}
.rules p{font-size:15px;padding:12px 16px;border-radius:12px;background:#fff2de;color:#5d2819}
.rules b{display:block;font-size:19px;color:var(--red)}.rulebox>.body+.body{margin-top:7px}.link{color:#881122;font-weight:700;text-decoration:underline;text-underline-offset:3px}
summary{cursor:pointer;color:#75202a;font-size:16px;font-weight:750}
.history{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:10px}
.receipt{padding:16px 18px;border:1px solid #ebdbc4;background:#fff;border-radius:13px;display:grid;gap:8px;overflow-wrap:anywhere}
.receipt h3{font-size:18px}.code{display:flex;align-items:center;flex-wrap:wrap;gap:6px 14px;padding:9px 11px;border-radius:9px;background:#f3f5f8;color:#13243d}
.code code{font:600 13px/1.6 ui-monospace,monospace;overflow-wrap:anywhere;user-select:all}.code.coupon{background:#ffefc2}.coupon code{font-size:17px}
.minor,.code button{font-size:13px;font-weight:750;color:#80202c;line-height:1.3;text-decoration:underline;text-underline-offset:3px;min-height:30px}.code button{margin-left:auto}
.receipt .ok{font-weight:800;font-size:13px;color:#10613b}.owner .search{width:100%;padding:11px 14px;border-radius:9px;color:#222;background:white;border:1px solid #bdafa3;font:inherit}
.owner .bar{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;margin:14px 0}
.owner .history{max-height:570px;overflow:auto}.owner .receipt{padding:13px;align-content:start}
.manager-action{font-weight:750;padding:10px;border-radius:8px;background:#12253a;color:white}.manager-action:disabled,.minor:disabled{opacity:.54}
dialog{width:min(440px,94vw);max-height:90dvh;margin:auto;padding:0;background:#fffcf6;border:none;border-radius:20px;color:#142138;box-shadow:0 24px 80px #21051c80;overflow:auto}
dialog::backdrop{background:#090f21a8;backdrop-filter:blur(4px)}
dialog .celebrate{position:relative;overflow:hidden;isolation:isolate;background:radial-gradient(ellipse at 50% 100%,#cf252c,#750921);text-align:center;padding:27px 15px;color:#ffe499}
.celebrate h2{font-size:30px;font-weight:950;color:#fff6d5}.celebrate strong{letter-spacing:2px;text-transform:uppercase}.celebrate .burst{z-index:-1;width:44%}
dialog .receipt{border:0;background:none;border-radius:0;padding:20px}
dialog .close{margin:0 20px 21px;width:calc(100% - 40px);box-shadow:0 3px #c36a1d}
@container(max-width:760px){
 .hero{grid-template-areas:"title" "game" "action";grid-template-columns:1fr;justify-items:center;padding:23px clamp(16px,5cqw,35px) 22px;gap:15px;text-align:center}
 .title{width:100%}.trim,.date{justify-content:center;gap:8px}.trim{font-size:10px}.trim img{height:32px;width:32px}
 h1{font-size:clamp(32px,9.7cqw,48px);line-height:1.06;margin:10px 0 9px;letter-spacing:-.046em}.date{font-size:13px}.date strong{font-size:11px;padding:4px 8px}
 .play{max-width:390px;width:min(87cqw,46svh);margin:3px 0 9px}
 .hub b{font-size:clamp(13px,4.5cqw,20px)}.hero:after{background:repeating-conic-gradient(from 10deg at 50% 46%,#ee785c55 0deg,transparent 7deg,transparent 14deg)}
 .action{max-width:470px}.info{font-size:13px;margin-top:12px}.stats{font-size:13px}.stats b{font-size:18px}.track{margin:5px 0 10px}.cta{font-size:16px;min-height:49px}.burst{width:38%}.b1{left:-10%;top:-5%}.b2{right:-12%;bottom:12%}.b3{bottom:20%;left:-18%}
 .grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}.prize{grid-column:span 1;border-radius:13px}.prize.packs{grid-column:span 2;grid-row:2}.prize.ticket{grid-column:span 2;grid-template-columns:86px 1fr}
 .top .value{width:86px}.visual{height:clamp(120px,40cqw,195px)}.packs .visual{height:clamp(185px,58cqw,260px)}.descr{padding:12px;gap:4px}.tag{font-size:10px;letter-spacing:.5px;gap:5px}h3{font-size:16px}.descr p{font-size:13px}.tag strong{padding:2px 5px}
 .rules{grid-template-columns:1fr;gap:8px}.rules p{font-size:14px}.rulebox,details.owner{padding:14px}.group{margin-top:20px}.heading{gap:5px}
}
@media(prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
`;
const template=`
 <section class="wrap">
 <p class="preview" hidden>BẢN XEM THỬ · Lượt quay mô phỏng, không phát quà thật.</p>
 <div class="hero">
  <div class="burst b1">${fireworks()}</div><div class="burst b2">${fireworks()}</div><div class="burst b3">${fireworks()}</div>
  <div class="title">
   <div class="trim">SCM Hobby Store</div>
   <h1>Vòng quay <span>năm mới</span></h1>
   <div class="date"><strong>01.01.2027</strong>Quay là có quà</div>
  </div>
  <div class="play">
   <div class="wheel">
    <div class="rotor">${wheel()}</div>
    <div class="pointer" aria-hidden="true"><svg viewBox="0 0 60 85"><path d="M30 81 4 35a27 27 0 1 1 52 0Z" fill="#ffda72" stroke="#fff1bb" stroke-width="3"/><path d="m30 71-18-37a19 19 0 1 1 36 0Z" fill="#990624"/><circle cx="30" cy="25" r="9" fill="#ffe290"/></svg></div>
    <button type="button" class="hub" disabled aria-label="Quay nhận quà"><b>SCM</b></button>
   </div>
  </div>
  <div class="action">
   <div class="stats"><span>Còn <b class="global">—</b>/200 lượt</span><span>Bạn còn <b class="mine">—</b> lượt</span></div>
   <div class="track" aria-hidden="true"><i style="width:0"></i></div>
   <button type="button" class="cta spin" disabled>Đang kiểm tra lượt…</button>
   <a class="cta login" hidden>Đăng nhập để quay</a>
   <p class="info" role="status" aria-live="polite"></p>
   <button class="refresh" type="button" hidden>Cập nhật lượt</button>
  </div>
 </div>
 <section class="group winning" hidden><div class="heading"><h2>Quà của bạn</h2><button type="button" class="minor reload">Cập nhật quà</button></div><div class="history"></div></section>
 <section class="group">
  <div class="heading"><h2>200 phần quà</h2><p class="sub">Số lượng ban đầu của từng giải</p></div>
  <div class="grid"></div>
  <div class="rulebox">
   <h2>Cách tham gia</h2>
   <div class="rules"><p><b>2 lượt quay</b>Đã thanh toán đơn mua hàng hợp lệ trên website SCM.</p>
   <p><b>1 lượt quay</b>Tài khoản mới tạo trên web trong ngày 01/01/2027.</p></div>
   <p class="body">Đăng nhập bằng tài khoản SCM. Mỗi tài khoản có tối đa 2 lượt. Nếu tài khoản mới đã dùng một lượt rồi mới mua hàng, bạn còn một lượt sau khi thanh toán. Đơn đã hủy hoặc hoàn tiền không được tính.</p>
   <p class="body">Chương trình chỉ diễn ra ngày 01/01/2027 theo giờ Việt Nam và kết thúc sớm khi hết 200 lượt trên toàn website.</p>
   <p class="body">Mỗi lượt nhận một phần quà ngẫu nhiên trong số quà còn lại. Các ô trên vòng quay minh họa loại quà. Xác suất trúng phụ thuộc vào số lượng từng giải còn lại.</p>
   <p class="body">Xem lại kết quả tại mục Quà của bạn. Liên hệ SCM qua <a class="link" href="tel:0924225621">0924 225 621</a> kèm mã nhận quà để chọn và nhận quà hiện vật. Ảnh slab chỉ mang tính minh họa.</p>
  </div>
  <details class="owner" hidden><summary>Quản lý trao quà</summary><div class="bar"><p class="body owner-note" role="status"></p><button type="button" class="minor fetch">Làm mới danh sách</button><input class="search" aria-label="Tìm người nhận hoặc mã quà" type="search" placeholder="Mã tài khoản, mã nhận quà hoặc tên giải"></div><div class="history"></div></details>
 </section>
 <dialog aria-labelledby="ny-result"><div class="celebrate"><div class="burst b1">${fireworks()}</div><div class="burst b2">${fireworks()}</div><strong>Chúc mừng năm mới</strong><h2 id="ny-result">Bạn đã trúng quà!</h2></div><div class="award"></div><button type="button" class="cta close">Đóng</button></dialog>
 </section>`;
function prizeGrid(grid,options){
 const slabs=(options.slabs||[]).map(pictureURL).filter(Boolean).slice(0,12);
 for(const p of prizes){
  const card=element('article','prize '+p.key);
  if(voucher(p)||p.key==='top'){
   card.classList.add('ticket');const value=element('div','value',voucher(p)?'10K':'');
   if(p.key==='top'){
    const url=pictureURL(options.toploader||options.top?.[0]);
    if(url){const pic=image(url,'Toploader SCM 35PT');pic.onerror=()=>{value.textContent='35PT'};value.append(pic)}
    else value.textContent='35PT'
   }
   card.append(value)
  }else{
   const art=element('div','visual');
   art.innerHTML='<div class="burst">'+fireworks()+'</div><svg class="placeholder" viewBox="-24 -24 48 48" aria-hidden="true">'+icon(p.key)+'</svg>';
   if(p.key==='packs'){
    const photos=slabs.slice(0,9);
    photos.forEach((url,i)=>{
     const f=image(url,'');f.className='fan';
     const offset=i-(photos.length-1)/2;
     f.style.transform='translateX(calc(-50% + '+(offset*29)+'%)) rotate('+(offset*4.8)+'deg)';
     f.style.zIndex=String(10-Math.floor(Math.abs(offset)));f.style.bottom=12-Math.abs(offset)*1.4+'%';art.append(f)
    })
   }else{
    const url=p.key==='box'?pictureURL(options.box):slabs.at(-1);
    if(url){const img=image(url,p.name);img.className='photo';art.append(img)}
   }
   card.append(art)
  }
  const d=element('div','descr'),tag=element('div','tag',p.tier);
  tag.append(element('strong','', '× '+p.n));
  d.append(tag,element('h3','',p.name));
  if(p.key==='packs')d.append(element('p','','Chọn bóng đá hoặc bóng rổ'));
  if(p.key==='slab')d.append(link('Tại mục Thẻ lẻ',options.cards||options.shop||'/trading-cards'));
  d.append(element('p','',voucher(p)?'Cho đơn từ 0đ trên website':p.key==='top'?'25 chiếc/bịch':p.amount+'.000đ/giải'));
  card.append(d);grid.append(card)
 }
}
function copyCode(value,coupon=false){
 const div=element('div','code'+(coupon?' coupon':''));
 const mask=coupon?'•••• '+String(value).slice(-3):value;
 const field=element('code','',mask);
 let shown=!coupon;
 let reveal;
 if(coupon){
  reveal=button('','Hiện mã',()=>{
   shown=!shown;field.textContent=shown?value:mask;
   reveal.textContent=shown?'Ẩn mã':'Hiện mã'
  })
 }
 const b=button('','Sao chép',async()=>{
  try{await navigator.clipboard.writeText(value);b.textContent='Đã sao chép'}
  catch{if(reveal&&!shown)reveal.click();const range=document.createRange();range.selectNodeContents(field);
   const s=window.getSelection();s?.removeAllRanges();s?.addRange(range);b.textContent='Chọn và sao chép'}
 });
 div.append(field);if(reveal)div.append(reveal);div.append(b);return div
}
function receipt(row,options,admin=false){
 const p=byKey.get(row.prize),card=element('article','receipt');
 const when=stamp(row.at)+' · 01/01/2027';
 card.append(element('p','tag',p.tier+' · '+(options.preview?'Quay thử':when)),element('h3','',p.detail));
 if(options.preview){
  card.append(element('p','body','Kết quả mô phỏng. Lượt thử này không phát quà.'));return card
 }
 if(admin)card.append(element('b','','Tài khoản #'+row.cid));
 if(row.claimed)card.append(element('p','ok','Đã trao quà'));
 if(voucher(p)&&row.code){
  card.append(element('p','body','Mã giảm giá'),copyCode(row.code,true));
  if(!admin)card.append(element('p','body','Nhập mã tại bước thanh toán trên website SCM.'))
 }
 const validUntil=expiry(row.expires||options.couponEnd);
 if(voucher(p)&&validUntil)card.append(element('p','body',validUntil));
 card.append(element('p','sub','Mã nhận quà'),copyCode(row.id));
 if(!admin&&!row.claimed&&(!voucher(p)||!row.code)){
  const note=element('p','body',voucher(p)?'Liên hệ SCM để nhận mã giảm giá. ':'Gửi mã nhận quà cho SCM để '+(p.key==='packs'?'chọn môn thể thao và ':'')+'nhận quà. ');
  const phone=element('a','link','0924 225 621');phone.href='tel:0924225621';note.append(phone);card.append(note);
  if(p.key==='slab')card.append(link('Xem mục Thẻ lẻ',options.cards||options.shop||'/trading-cards'))
 }
 return card
}
const errors={
 invalid:'Yêu cầu chưa hợp lệ. Vui lòng tải lại trang.',
 session:'Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.',
 forbidden:'Tài khoản chưa được phép thực hiện thao tác này.',
 account:'Chưa xác minh được tài khoản. Hãy kiểm tra thông tin đăng nhập.',
 orders_unavailable:'Chưa kiểm tra được lịch sử mua hàng. Hãy thử lại sau ít phút.',
 disabled:'Vòng quay hiện chưa mở.',upcoming:'Vòng quay mở trong ngày 01/01/2027.',
 ended:'Chương trình đã kết thúc.',soldout:'Đã hết 200 lượt quay trên website.',
 ineligible:'Tài khoản chưa thuộc nhóm được nhận lượt quay.',
 spent:'Bạn đã dùng hết lượt quay. Xem lại quà của bạn bên dưới.',
 offline:'Chưa kết nối được với SCM. Vui lòng thử lại.',
 slow:'Hệ thống đang bận. Hãy thử lại sau ít phút.'
};
const errorText=err=>Object.hasOwn(errors,err?.message)?errors[err.message]:errors.offline;
const validRow=r=>r&&typeof r.id==='string'&&byKey.has(r.prize)&&Number.isFinite(r.at);
const validStatus=s=>s&&['open','disabled','upcoming','ended','soldout'].includes(s.phase)&&
 Number.isInteger(s.available)&&s.available>=0&&s.available<=200&&[0,1,2].includes(s.limit)&&
 [0,1,2].includes(s.remaining)&&s.remaining<=Math.min(s.limit,s.available)&&
 Array.isArray(s.history)&&s.history.every(validRow);
function manager(root,options){
 const panel=root.querySelector('.owner'),find=s=>panel.querySelector(s);
 const field=find('.search'),refresh=find('.fetch'),message=find('.owner-note'),rows=find('.history');
 let data=[],busy=false;
 function paint(){
  const query=field.value.toLowerCase().trim();
  const filtered=data.filter(row=>[row.cid,row.id,byKey.get(row.prize).tier,byKey.get(row.prize).detail]
    .join(' ').toLowerCase().includes(query));
  message.textContent=filtered.length+' kết quả · '+data.filter(row=>row.claimed).length+'/'+data.length+' quà đã trao';
  rows.replaceChildren();
  for(const row of filtered){
   const card=receipt(row,options,true);
   if(!row.claimed){
    const send=button('manager-action','Xác nhận đã trao',()=>{
     if(busy)return;
     if(window.confirm('Bạn đã trao '+byKey.get(row.prize).detail+' cho tài khoản #'+row.cid+'?\nMã nhận quà '+row.id+'\nThao tác này sẽ ghi nhận đã trao quà.'))load(row.id)
    });
    card.append(send)
   }
   rows.append(card)
  }
 }
 async function load(id){
  if(busy||panel.hidden||options.preview)return;
  busy=true;refresh.disabled=true;field.disabled=true;rows.inert=true;
  message.textContent=id?'Đang ghi nhận…':'Đang lấy danh sách…';
  try{
   const value=await options.api(id?'claim':'winners',id?{id}:{});
   if(value?.owner!==true||!Array.isArray(value.winners)||!value.winners.every(validRow))throw Error('forbidden');
   if(panel.open&&!panel.hidden){data=value.winners;paint()}
  }catch(e){
   message.textContent=errorText(e)+(id?' Hãy làm mới danh sách để kiểm tra.':'');
   if(e.message==='forbidden'||e.message==='session'){data=[];rows.replaceChildren()}
  }finally{busy=false;rows.inert=false;refresh.disabled=false;field.disabled=false}
 }
 refresh.onclick=()=>load();
 field.oninput=paint;
 panel.ontoggle=()=>{
  if(panel.open)load();
  else{field.value='';data=[];rows.replaceChildren();message.textContent=''}
 };
 return yes=>{
  panel.hidden=!yes;
  if(!yes){panel.open=false;data=[];rows.replaceChildren()}
 }
}
function demo(){
 // Only used on an explicitly labelled, isolated preview. No voucher codes or calls.
 const history=[];
 return async op=>{
  if(op==='spin'&&history.length>=2)throw Error('spent');
  const s={phase:'open',owner:false,enabled:true,limit:2};
  if(op==='spin'){
   s.result={id:'demo'+history.length,prize:['packs','v10'][history.length],at:0,claimed:false};
   history.push(s.result)
  }
  return {...s,history:history.slice(),available:200-history.length,remaining:2-history.length}
 }
}
export async function mount(host,options){
 const preview=options.preview===true;
 const api=preview?demo():(op,args={})=>options.api(op,args);
 const logged=preview||options.logged===true;
 const root=host.shadowRoot||host.attachShadow({mode:'open'});
 root.innerHTML='<style></style>'+template;
 const $=key=>root.querySelector(key);
 $('style').textContent=styles+moreStyles;
 const logo=pictureURL(options.logo);
 if(logo)$('.trim').prepend(image(logo));
 $('.preview').hidden=!preview;
 prizeGrid($('.grid'),options);
 const ends=expiry(options.couponEnd);
 if(ends) $('.rulebox').append(element('p','body',ends));
 const spin=$('.spin'),hub=$('.hub'),info=$('.info'),refresh=$('.refresh'),again=$('.reload'),login=$('.login');
 const rotor=$('.rotor'),popup=$('dialog'),showManager=manager(root,options);
 const win=$('.winning'),account=win.querySelector('.history');
 login.href=safeURL(options.login)||'/account/login';
 let data=null,pending='',busy=false,rotation=0,closed=false,clock,sequence=null,broken='';
 const reduced=()=>!!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
 function render(){
  const s=data,phase=s?.phase,open=phase==='open';
  const missing=!s;
  const retry=!!pending;
  const admin=!preview&&s?.owner===true;
  const usable=logged&&!admin&&!busy&&(retry||open&&s.remaining>0&&!broken);
  const signin=!busy&&(broken==='session'||open&&!logged);
  login.hidden=!signin;spin.hidden=signin;
  spin.disabled=hub.disabled=!usable;refresh.disabled=busy;again.disabled=busy||retry;
  $('.global').textContent=missing?'—':s.available;
  $('.mine').textContent=logged&&s&&!admin?s.remaining:'—';
  $('.track i').style.width=(s?s.available/2:0)+'%';
  refresh.hidden=preview||busy||retry;
  refresh.textContent=broken?'Thử lại':'Cập nhật lượt';
  hub.querySelector('b').textContent=busy&&retry?'•••':usable?(retry?'XEM':'QUAY'):'SCM';
  hub.setAttribute('aria-label',retry?'Kiểm tra kết quả lượt vừa quay':'Quay nhận quà');
  spin.textContent=busy?(pending?'Đang quay…':'Đang kiểm tra lượt…'):retry?'Kiểm tra lại lượt vừa quay':
   broken?'Chưa xác minh được lượt':!open?({soldout:'Đã hết 200 lượt',ended:'Đã kết thúc',upcoming:'Sắp diễn ra'}[phase]||'Chưa mở vòng quay'):
   admin?'Tài khoản quản trị':s.remaining?(preview?'Quay thử':'Quay nhận quà'):s.limit?'Bạn đã hết lượt':'Chưa có lượt quay';
  info.textContent=busy?(retry?'Đang xác nhận kết quả cùng SCM…':''):retry?'Chưa nhận được kết quả. Bấm kiểm tra lại để lấy đúng lượt vừa quay.':
   broken?errorText(Error(broken)):!open?errors[phase]||errors.offline:
   admin?'Bạn có thể quản lý trao quà ở cuối trang. Tài khoản quản trị không được quay.':
   !logged?'Khách đã mua hàng có 2 lượt. Tài khoản mới có 1 lượt.':
   !s.limit?errors.ineligible:!s.remaining?errors.spent:preview?'Bản thử dành cho bạn. Kết quả không được ghi nhận.':
   'Bạn có '+s.limit+' lượt. Mỗi lượt nhận một phần quà.';
 }
 function accept(s){
  data=s;broken='';
  clearTimeout(clock);
  if(!preview&&s.phase==='open'&&Number.isFinite(s.end)&&Number.isFinite(s.now)){
   const ms=(s.end-s.now)*1000+150;
   if(ms>0&&ms<90000000)clock=setTimeout(()=>{if(!closed&&!busy&&!pending&&host.isConnected)reload()},ms)
  }
  account.replaceChildren(...s.history.map(row=>receipt(row,options)));
  win.hidden=!s.history.length;again.hidden=preview;
  showManager(!preview&&s.owner===true)
 }
 async function reload(){
  if(busy||closed||pending)return;
  busy=true;render();
  try{
   const s=await api('status');
   if(!validStatus(s))throw Error('offline');
   if(!closed)accept(s)
  }catch(e){
   broken=e?.message||'offline';
   if(broken==='session'||broken==='forbidden'){data=null;account.replaceChildren();win.hidden=true;showManager(false)}
  }finally{busy=false;if(!closed)render()}
 }
 async function land(row){
  const end=(360-72*byKey.get(row.prize).i)%360;
  const from=rotation,to=rotation+1800+((end-rotation+360)%360);
  rotation=end;
  rotor.style.transform='rotate('+end+'deg)';
  if(!reduced()&&typeof rotor.animate==='function'){
   try{
    sequence=rotor.animate([{transform:'rotate('+from+'deg)'},{transform:'rotate('+to+'deg)'}],
     {duration:3900,easing:'cubic-bezier(.13,.67,.14,1)'});
    await sequence.finished
   }catch{}finally{sequence=null}
  }
 }
 async function draw(){
  if(closed||busy||!logged||(!preview&&data?.owner)||(!pending&&(!data?.remaining||data.phase!=='open'||broken)))return;
  busy=true;
  try{
   if(!pending)pending=preview?'demo':requestId();
   render();
   const s=await api('spin',{requestId:pending});
   if(closed)return;
   if(!validStatus(s)||!validRow(s.result)||!s.history.some(row=>row.id===s.result.id&&row.prize===s.result.prize))throw Error('offline');
   await land(s.result);
   if(closed)return;
   pending='';accept(s);
   $('.celebrate h2').textContent=preview?'Kết quả quay thử':byKey.get(s.result.prize).tier;
   $('.award').replaceChildren(receipt(s.result,options));
   $('.close').textContent=s.remaining?'Còn '+s.remaining+' lượt · Đóng':'Đóng';
   if(popup.showModal&&host.isConnected){try{popup.showModal()}catch{win.scrollIntoView?.({block:'center'})}}
   else win.scrollIntoView?.({block:'center'})
  }catch(e){
   const code=e?.message||'offline';
   if(['ended','disabled','upcoming','soldout','ineligible','spent','forbidden','session','invalid','account','orders_unavailable'].includes(code)){
    pending='';broken=code;
    if(['session','forbidden'].includes(code)){data=null;account.replaceChildren();win.hidden=true;showManager(false)}
    else if(['ended','disabled','upcoming','soldout','ineligible','spent'].includes(code)){
     busy=false;await reload()
    }
   }
  }finally{busy=false;if(!closed)render()}
 }
 spin.onclick=hub.onclick=draw;
 refresh.onclick=again.onclick=reload;
 $('.close').onclick=()=>popup.close();
 popup.onclose=()=>{$('.award').replaceChildren();if(!spin.disabled)spin.focus()};
 await reload();
 return ()=>{closed=true;clearTimeout(clock);sequence?.cancel();if(popup.open)popup.close();root.replaceChildren()}
}
