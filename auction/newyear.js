// SCM New Year 2027. Only the server can issue a gift. Its receipt opens the foil pack.
// Nothing from the account, winner list or voucher history enters local storage.
const prizes=[
 {key:'box',tier:'Giải nhất',n:1,label:'BOX BARÇA',name:'DAKA Barça Top Audience',amount:350,detail:'1 box DAKA Barça Top Audience'},
 {key:'packs',tier:'Giải nhì',n:2,label:'1 PACK SLAB',name:'1 pack SLABAY bóng đá',amount:80,detail:'1 pack SLABAY bóng đá'},
 {key:'top',tier:'Giải ba',n:10,label:'TOPLOADER',name:'1 bịch Toploader SCM 35PT',detail:'1 bịch Toploader SCM 35PT (25 chiếc)'},
 {key:'v10',tier:'Giải khuyến khích',label:'VOUCHER',name:'Voucher 10.000đ',amount:10,detail:'Voucher 10.000đ cho đơn từ 0đ trên website'}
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
 if(at%86400===61200)return 'Voucher dùng đến hết ngày '+new Date((at-1)*1000).toLocaleDateString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',day:'2-digit',month:'2-digit',year:'numeric'})+' (giờ Việt Nam).';
 return 'Hạn dùng voucher đến '+new Date(at*1000).toLocaleString('vi-VN',{
  timeZone:'Asia/Ho_Chi_Minh',hour12:false,hour:'2-digit',minute:'2-digit',day:'2-digit',month:'2-digit',year:'numeric'
 })+' (giờ Việt Nam).'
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
 '<path d="M-19-13h38v8a5 5 0 0 0 0 10v8h-38V5a5 5 0 0 0 0-10zM-7 7 7-7"/><circle cy="-5" cx="-6" r="2.1"/><circle cy="5" cx="6" r="2.1"/>';
 return '<g stroke="currentColor" fill="none" stroke-width="2.35" stroke-linecap="round" stroke-linejoin="round">'+inner+'</g>'
}
function packet(){
 const serration=Array.from({length:30},()=> 'l5 4 5-4').join('');
 const seam='<path d="M120 62'+serration+'V99H120Z" fill="url(#ny-foil)" stroke="#970b1c"/><path d="M122 70h296v24H122Z" fill="url(#ny-crimp)"/><path d="M120 72h300M120 92h300" stroke="url(#ny-metal)" stroke-width="1.5"/>';
 const leaves=radial(5,i=>'<path d="M0 2Q-18-5-11-17Q-5-25 0-20Q5-25 11-17Q18-5 0 2" fill="url(#ny-metal)" stroke="#fff1bc" stroke-width=".65"/><path d="M0-3V-13" stroke="#9e421b" stroke-width="1"/>');
 const points=[[73,105,1],[455,75,.6],[477,182,1.42],[58,344,.64],[86,419,1],[469,444,.78],[51,211,.49],[446,320,.5],[97,334,.35],[405,46,.58]];
 const flowers=[[174,173,1.07],[154,213,.47],[371,381,.98],[348,407,.48],[390,350,.46]];
 return `<svg viewBox="0 0 540 556" aria-hidden="true" focusable="false" text-anchor="middle">
  <defs>
   <linearGradient id="ny-metal" x1="0" y1="0" x2=".88" y2="1"><stop stop-color="#fff9bd"/><stop offset=".18" stop-color="#ef9f38"/><stop offset=".44" stop-color="#fff7bb"/><stop offset=".56" stop-color="#ffc448"/><stop offset=".83" stop-color="#cf7423"/><stop offset="1" stop-color="#ffec98"/></linearGradient>
   <linearGradient id="ny-foil"><stop stop-color="#890319"/><stop offset=".035" stop-color="#ff5945"/><stop offset=".075" stop-color="#b6001d"/><stop offset=".26" stop-color="#ec142a"/><stop offset=".42" stop-color="#ff4241"/><stop offset=".68" stop-color="#cd0224"/><stop offset=".91" stop-color="#93001c"/><stop offset=".96" stop-color="#f7353e"/><stop offset="1" stop-color="#800215"/></linearGradient>
   <linearGradient id="ny-flash" x1="0" y1="0" x2=".85" y2="1"><stop stop-color="#fff2db" stop-opacity="0"/><stop offset=".22" stop-color="#ffeba4" stop-opacity=".12"/><stop offset=".36" stop-color="#ffefde" stop-opacity="0"/><stop offset=".72" stop-color="#420018" stop-opacity=".28"/><stop offset="1" stop-color="#760017" stop-opacity=".82"/></linearGradient>
   <linearGradient id="ny-gleam"><stop stop-color="#ffeba6" stop-opacity="0"/><stop offset=".35" stop-color="#ffe88c" stop-opacity=".24"/><stop offset=".54" stop-color="#fffde0" stop-opacity=".7"/><stop offset=".67" stop-color="#fff5de" stop-opacity=".38"/><stop offset="1" stop-color="#fffeda" stop-opacity="0"/></linearGradient>
   <clipPath id="ny-wrap"><rect x="120" y="65" width="300" height="430"/></clipPath>
   <pattern id="ny-crimp" width="5" height="26" patternUnits="userSpaceOnUse"><path d="M1 0v26" stroke="#670611" stroke-width="1.5"/><path d="M3 0v26" stroke="#ffb450" stroke-opacity=".63"/></pattern>
   <pattern id="ny-wave" width="40" height="20" patternUnits="userSpaceOnUse">
    <path fill="none" stroke="#ffd985" stroke-width=".9" d="M0 21a20 20 0 0 1 40 0m-35 0a15 15 0 0 1 30 0m-25 0a10 10 0 0 1 20 0m-15 0a5 5 0 0 1 10 0"/>
   </pattern>
   <radialGradient id="ny-halo"><stop stop-color="#ffec81" stop-opacity=".9"/><stop offset=".7" stop-color="#ff991c" stop-opacity=".36"/><stop offset="1" stop-color="#ff8112" stop-opacity="0"/></radialGradient>
   <path id="ny-star" d="M0-22Q1-1 15 0Q1 1 0 22Q-1 1-15 0Q-1-1 0-22" fill="#fff8be"/>
   <g id="ny-bloom">${leaves}<circle r="4" fill="#9e1421"/><circle r="2.1" fill="#fff0b0"/></g>
  </defs>
  <ellipse cx="270" cy="281" rx="268" ry="270" fill="url(#ny-halo)"/>
  ${points.map(([x,y,k])=>'<use href="#ny-star" transform="translate('+x+' '+y+') scale('+k+')"/>').join('')}
  <g class="packet">
   <rect x="120" y="98" width="300" height="364" fill="#74031a"/>
   <g class="surprise">
    <rect x="136" y="104" width="268" height="320" rx="13" fill="#fffbdf" stroke="url(#ny-metal)" stroke-width="5"/>
    <rect x="144" y="112" width="252" height="304" rx="10" fill="#111b3d" stroke="#a26217" stroke-width="2"/>
    <g transform="translate(270 151)" class="gift-icon" color="#ffdc76"></g>
    <text class="gift-label" x="270" y="207" fill="#fff9da" font-size="25" font-weight="850"></text>
    <text class="gift-value" x="270" y="269" fill="url(#ny-metal)" font-size="65" font-weight="950"></text>
   </g>
   <rect x="120" y="98" width="300" height="364" fill="url(#ny-foil)"/>
   <rect x="120" y="98" width="300" height="364" fill="url(#ny-flash)"/>
   <path d="M130 108H410V452H130Z" stroke="url(#ny-metal)" stroke-width="2" fill="none"/>
   <path d="M136 114H404V446H136Z" stroke="#ffdfa3" stroke-width="1" fill="none"/>
   <path d="M137 313Q216 362 270 331T403 316V445H137Z" fill="url(#ny-wave)" opacity=".32"/>
   <path d="M121 98h298" stroke="#ffda75" stroke-width="2" stroke-dasharray="6 5"/>
   <path d="M138 253q6-35 44-90q-13-21-35-27M402 318q-18 58-61 89q19 4 54 29" stroke="url(#ny-metal)" fill="none" stroke-width="4"/>
   <g transform="translate(270 274)">
    <circle r="109" fill="none" stroke="url(#ny-metal)" stroke-width="2"/>
    <circle r="102" fill="#960a21" stroke="url(#ny-metal)" stroke-width="6"/>
    <circle r="93" fill="#b40020" stroke="#ffdf84" stroke-width="2" stroke-dasharray="2 5"/>
    <path d="M-86 9Q-33 42 86-8A86 86 0 0 1-86 9" fill="#8c0019" opacity=".6"/>
    <use href="#ny-star" transform="translate(0 -66) scale(.51)"/>
    <text y="9" fill="#6a0a18" font-size="62" font-weight="950" font-style="italic" letter-spacing="-4">LÌ XÌ</text>
    <text y="6" fill="url(#ny-metal)" stroke="#ffdf80" stroke-width="1" font-size="62" font-weight="950" font-style="italic" letter-spacing="-4">LÌ XÌ</text>
    <text y="51" fill="#ffe092" font-size="30" font-weight="850" letter-spacing="4">2027</text>
   </g>
   ${flowers.map(([x,y,k])=>'<use href="#ny-bloom" transform="translate('+x+' '+y+') scale('+k+')"/>').join('')}
   <rect x="231" y="122" width="78" height="47" rx="7" fill="#fff8dc" stroke="url(#ny-metal)" stroke-width="2"/>
   <text class="brand-fallback" x="270" y="153" fill="#af001b" font-size="22" font-weight="950">SCM</text>
   <image class="pack-logo" x="236" y="126" width="68" height="39" preserveAspectRatio="xMidYMid meet"/>
   <path d="M197 410h146" stroke="url(#ny-metal)" stroke-width="1.4"/>
   <use href="#ny-bloom" transform="translate(270 410) scale(.72)"/>
   <g transform="translate(0 560) scale(1 -1)">${seam}</g>
   <g class="tear">${seam}</g>
   <g clip-path="url(#ny-wrap)"><path class="gleam" d="M80 60h84l-164 444h-84z" fill="url(#ny-gleam)"/></g>
   <g class="edge-light">
    <ellipse cx="270" cy="98" rx="207" ry="61" fill="url(#ny-halo)"/>
    <path d="M120 98h300" stroke="#ffffe4" stroke-width="4"/>
    <use href="#ny-star" transform="translate(158 98) scale(1.3)"/>
    <use href="#ny-star" transform="translate(377 98) scale(.81)"/>
   </g>
  </g>
  <g class="confetti">${points.map(([x,y,k],i)=>'<use href="#ny-star" transform="translate('+(65+x*.76)+' '+(32+y*.44)+') rotate('+(i%3*20)+') scale('+k+')"/>').join('')}</g>
 </svg>`
}
const styles=`
:host{display:block;isolation:isolate;font:15px/1.5 system-ui,-apple-system,"Segoe UI",Arial,sans-serif;font-variant-numeric:tabular-nums;color:#151f32;--red:#ae1023;--gold:#ffc658;--ink:#111e36;--line:#e7dfd6;text-align:left;color-scheme:light}
*{box-sizing:border-box} [hidden]{display:none!important} h1,h2,h3,p,figure{margin:0}button,a{font:inherit;-webkit-tap-highlight-color:transparent}button{background:none;border:none;cursor:pointer;color:inherit;padding:0}button:disabled{cursor:default}button:focus-visible,a:focus-visible,summary:focus-visible{outline:3px solid #0e9ce0;outline-offset:4px}a{color:inherit}img{display:block;max-width:100%}
.wrap{max-width:1160px;margin:0 auto;padding:14px clamp(8px,2vw,26px) 36px;background:#fcfaf7;border-radius:26px;container-type:inline-size}
.preview{background:#ffefba;color:#682000;font-weight:800;text-align:center;padding:12px;border:1px solid #e2ba4b;border-radius:14px;margin-bottom:12px}
.hero{display:grid;position:relative;isolation:isolate;grid-template-columns:1fr 1.12fr;grid-template-areas:"title packet" "action packet";align-items:center;border-radius:24px;overflow:hidden;padding:clamp(20px,4cqw,48px) clamp(22px,5.5cqw,60px);gap:20px;color:#fffae3;background:radial-gradient(ellipse at 74% 48%,#d7312c 2%,#a41023a8 35%,transparent 65%),radial-gradient(ellipse at 0 0,#a71022 4%,transparent 75%),linear-gradient(140deg,#5b0621,#42091e 55%,#1e061b)}
.hero:before{content:'';position:absolute;z-index:-1;inset:7px;border:1px solid #ffc25b77;border-radius:18px;pointer-events:none}
.hero:after{content:'';position:absolute;z-index:-2;inset:0;opacity:.19;background:repeating-conic-gradient(from 10deg at 72% 50%,#ee785c55 0deg,transparent 7deg,transparent 14deg)}
.burst{position:absolute;z-index:-1;pointer-events:none;color:#ffdd86;opacity:.34;width:23%}.burst svg,.pack svg{display:block;width:100%}.b1{top:-13%;left:30%}.b2{right:-8%;bottom:-15%;width:36%}.b3{bottom:-5%;left:-10%;opacity:.19}
.trim{display:flex;align-items:center;gap:12px;font-size:12px;line-height:1.25;font-weight:800;letter-spacing:1.8px;text-transform:uppercase;color:#ffecb9}
.trim img{width:50px;height:50px;border-radius:50%;object-fit:contain;background:#fff}
.title{grid-area:title;align-self:end;position:relative}
h1{margin:20px 0 13px;font-size:clamp(42px,6.5cqw,76px);font-weight:950;line-height:1.1;letter-spacing:-.052em;text-transform:uppercase;text-shadow:0 4px 0 #680415}
h1 span{display:block;color:#ffd366;font-style:italic}
.date{display:flex;align-items:center;gap:10px;flex-wrap:wrap;font-size:clamp(13px,1.6cqw,17px);font-weight:750}
.date strong{font-size:.82em;letter-spacing:1.2px;background:#ffdd88;color:#651025;border-radius:5px;padding:5px 9px}
.pack-place{grid-area:packet;display:grid;place-items:center;min-width:0;width:100%;position:relative}
.pack{display:block;position:relative;align-self:center;width:100%;max-width:500px;justify-self:center;filter:drop-shadow(2px 16px 11px #2e031a65);border-radius:18px}
.pack svg{overflow:visible}.packet{transform-origin:270px 278px;transform:rotate(-5deg)}.tear{transform-origin:120px 99px}.confetti{opacity:0;transform-origin:270px 162px}
.pack:enabled:hover .packet{transform:rotate(-3deg) translateY(-5px)}.pack:enabled:hover,.cta:enabled:hover{filter:brightness(1.08)}
.gleam,.edge-light{opacity:0}.edge-light{transform-origin:270px 98px}
.pack[data-wait="yes"] .gleam{animation:foil-sheen 1.35s ease-in-out infinite}
.pack[data-wait="yes"] .packet{animation:ready 1.35s ease-in-out infinite}
.pack[data-open="yes"] .edge-light{animation:seam-light .65s .13s ease-out both}
@keyframes ready{0%,100%{transform:rotate(-5deg)}50%{transform:translateY(-5px) rotate(-3deg) scale(1.015)}}
@keyframes foil-sheen{from{transform:translateX(-60px);opacity:0}15%,77%{opacity:.7}to{transform:translateX(530px);opacity:0}}
@keyframes seam-light{0%{opacity:0;transform:scale(.08,.34)}37%{opacity:1;transform:scale(1,.8)}100%{opacity:0;transform:scale(1.14,1.55)}}
.pack[data-open="yes"] .packet{transform:translateY(73px) scale(.82);animation:lift .58s ease-out}
.pack[data-open="yes"] .tear{opacity:0;animation:unseal .53s ease-in both}
.pack[data-open="yes"] .surprise{transform:translateY(-201px);animation:reveal .76s .34s cubic-bezier(.17,.78,.29,1) both}
.pack[data-open="yes"] .confetti{animation:twinkle 1s .34s ease-out both}
@keyframes unseal{from{opacity:1;transform:none}45%{opacity:1;transform:rotate(-12deg) translate(9px,-12px)}to{opacity:0;transform:rotate(-20deg) translate(94px,-94px)}}
@keyframes lift{from{transform:rotate(-5deg)}25%{transform:rotate(-8deg) scale(1.03)}to{transform:translateY(73px) scale(.82)}}
@keyframes reveal{from{transform:none}68%{transform:translateY(-211px) rotate(-.85deg)}to{transform:translateY(-201px)}}
@keyframes twinkle{from{opacity:0;transform:scale(.38)}30%{opacity:1}to{opacity:0;transform:scale(1.25)}}
.action{grid-area:action;align-self:start;position:relative;max-width:410px;width:100%}
.stats{display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;margin-bottom:12px;font-size:14px;color:#fff0d2;font-weight:650}.stats b{font-size:20px;color:#ffe189}
.cta{display:flex;width:100%;min-height:55px;align-items:center;justify-content:center;font-size:18px;text-decoration:none;text-align:center;border-radius:13px;padding:11px 16px;line-height:1.25;color:#591124;font-weight:900;background:linear-gradient(#ffe797,#ffb139);box-shadow:inset 0 2px #fff3c5,0 4px #b8551a,0 8px 18px #2a031c77}
.cta:disabled{background:#f8ded0bb;box-shadow:none;color:#642239}.info{font-size:14px;color:#ffefdc;margin-top:17px;line-height:1.55;min-height:1.55em}
.refresh{color:#ffebbf;font-size:13px;text-decoration:underline;text-underline-offset:3px;margin-top:8px}
.group{margin-top:26px;padding:0 clamp(1px,1cqw,14px)}
.heading{display:flex;align-items:baseline;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:0 0 13px}
h2{font-size:clamp(21px,2.5cqw,30px);font-weight:900;line-height:1.25;letter-spacing:-.035em;color:var(--ink)}
.sub{font-size:13px;color:#655c5a}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:13px}
.prize{display:flex;flex-direction:column;border-radius:18px;overflow:hidden;border:1px solid var(--line);background:white;min-width:0}
.visual{position:relative;height:clamp(165px,19cqw,220px);overflow:hidden;display:grid;place-items:center;isolation:isolate;background:radial-gradient(at 49% 80%,#eb4f2d,#a10721 70%,#710b23)}
.packs .visual{background:radial-gradient(at 50% 85%,#27639b,#122a4e 72%,#0c1931)}
.visual:before{content:'';position:absolute;z-index:-1;inset:0;opacity:.32;background:repeating-conic-gradient(from 10deg at center bottom,#ffe49c50 0,transparent 4deg,transparent 8deg)}
.visual .burst{left:-10%;top:-25%;width:68%}
.visual .photo{height:81%;width:80%;position:absolute;top:10%;left:10%;object-fit:contain;transform:rotate(-6deg);filter:drop-shadow(5px 11px 7px #1b071955);z-index:2}
.fan{position:absolute;bottom:7%;left:50%;width:23%;height:72%;transform-origin:50% 100%;filter:drop-shadow(-4px 6px 6px #09081788);border-radius:4px;object-fit:contain}
.placeholder{position:absolute;width:70px;height:70px;color:#fff2bf;opacity:.48;z-index:-1}
.descr{padding:16px;display:grid;gap:6px}
.tag{font-size:12px;text-transform:uppercase;letter-spacing:1px;font-weight:850;color:var(--red);display:flex;gap:8px;align-items:center}.tag strong{border-radius:6px;background:#ffefe5;padding:2px 6px;letter-spacing:0}
h3{font-size:clamp(17px,1.9cqw,22px);font-weight:850;line-height:1.24;letter-spacing:-.025em}.descr p,.body{color:#504b4a;font-size:14px}
.prize.ticket{align-items:center;display:grid;grid-template-columns:auto 1fr;position:relative}
.value{position:relative;display:grid;place-items:center;font-size:clamp(26px,4.3cqw,52px);font-weight:950;color:#ffde8f;height:100%;padding:0 clamp(13px,2.5cqw,32px);background:linear-gradient(140deg,#c51b2d,#720820);letter-spacing:-.06em}
.top .value{width:clamp(110px,15cqw,175px);font-size:clamp(20px,3cqw,38px);padding:8px 13px}
.top .value img{max-height:115px;max-width:100%;object-fit:contain;transform:rotate(-5deg);filter:drop-shadow(0 3px 5px #47081766)}
.v10 .value{background:linear-gradient(140deg,#1f4168,#101b35)}
.value:after{content:'';position:absolute;top:0;right:-3px;height:100%;width:7px;background:radial-gradient(circle,#fff 3px,transparent 3.4px) 0 1px/7px 14px}
`;
const moreStyles=`
details.owner{background:white;border:1px solid var(--line);border-radius:16px;padding:18px;margin-top:18px}
.link{color:#881122;font-weight:700;text-decoration:underline;text-underline-offset:3px}
summary{cursor:pointer;color:#75202a;font-size:16px;font-weight:750}
.history{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:10px}
.receipt{padding:16px 18px;border:1px solid #ebdbc4;background:#fff;border-radius:13px;display:grid;gap:8px;overflow-wrap:anywhere}
.receipt h3{font-size:18px}.code{display:flex;align-items:center;flex-wrap:wrap;gap:6px 14px;padding:9px 11px;border-radius:9px;background:#f3f5f8;color:#13243d}
.code code{font:600 13px/1.6 ui-monospace,monospace;overflow-wrap:anywhere;user-select:all}.code.coupon{background:#ffefc2}.coupon code{font-size:16px}.code.coupon .coupon-copy{background:#87122a;color:#fff;border-radius:9px;padding:10px 15px;min-height:42px;text-decoration:none}
.coupon-sync{margin-top:6px;font-size:14px;color:#6b4407}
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
 .hero{grid-template-areas:"title" "packet" "action";grid-template-columns:1fr;justify-items:center;padding:23px clamp(16px,5cqw,35px) 22px;gap:15px;text-align:center}
 .title{width:100%}.trim,.date{justify-content:center;gap:8px}.trim{font-size:10px}.trim img{height:32px;width:32px}
 h1{font-size:clamp(32px,9.7cqw,48px);line-height:1.06;margin:10px 0 9px;letter-spacing:-.046em}.date{font-size:13px}.date strong{font-size:11px;padding:4px 8px}
 .pack{max-width:390px;width:min(87cqw,46svh);margin:-6px 0 -8px}
 .hero:after{background:repeating-conic-gradient(from 10deg at 50% 46%,#ee785c55 0deg,transparent 7deg,transparent 14deg)}
 .action{max-width:470px}.info{font-size:13px;margin-top:12px}.stats{font-size:13px}.stats b{font-size:18px}.cta{font-size:16px;min-height:49px}.burst{width:38%}.b1{left:-10%;top:-5%}.b2{right:-12%;bottom:12%}.b3{bottom:20%;left:-18%}
 .grid{grid-template-columns:minmax(0,1fr);gap:9px}.prize{border-radius:13px}.prize.ticket{grid-template-columns:86px minmax(0,1fr)}
 .top .value{width:86px}.visual{height:clamp(155px,46cqw,210px)}.packs .visual{height:clamp(185px,58cqw,260px)}.descr{padding:12px;gap:4px}.tag{font-size:10px;letter-spacing:.5px;gap:5px}h3{font-size:16px}.descr p{font-size:13px}.tag strong{padding:2px 5px}
 details.owner{padding:14px}.group{margin-top:20px}.heading{gap:5px}
}
/* A small foil glint also cues visitors and the manager before any draw. */
.pack:not([data-wait="yes"]):not([data-open="yes"]) .gleam{animation:foil-sheen 2.1s .18s ease-in-out 2}
.pack:not([data-wait="yes"]):not([data-open="yes"]) .packet{animation:float-in 2.1s ease-in-out 2}
@keyframes float-in{0%,100%{transform:rotate(-5deg)}50%{transform:translateY(-8px) rotate(-2deg)}}
@media(hover:hover){.pack:enabled:hover:not([data-open="yes"]) .gleam{animation:foil-sheen 1.3s ease-out}}
.refresh-alt{margin-top:12px;font-size:14px;text-decoration:underline;color:#ffebbf;text-underline-offset:3px}
dialog.reveal-stage{padding:0;width:100vw;max-width:none;height:100vh;height:100dvh;max-height:none;overflow:hidden;background:transparent;box-shadow:none;border-radius:0;color:#ffeaad;isolation:isolate}
.reveal-stage[open]{display:flex;flex-direction:column;gap:8px;justify-content:center;align-items:center}
.reveal-stage::backdrop{background:radial-gradient(ellipse at center,#c22b1cf7 0%,#78091ef5 40%,#210618fa 85%);backdrop-filter:blur(7px)}
.reveal-stage .pack{display:block;width:min(90vw,71vh,560px);width:min(90vw,71dvh,560px);margin:0;max-width:none;flex:none;filter:drop-shadow(0 14px 18px #2803218c)}
.stage-halo{position:absolute;inset:-90vmax;pointer-events:none;z-index:-1;opacity:.18;background:repeating-conic-gradient(#ffc45f66 0deg,transparent 6deg,transparent 14deg);animation:lantern 2.3s ease-out both}
.stage-label{font-size:clamp(14px,2vw,19px);text-align:center;font-weight:800;letter-spacing:.05em}
@keyframes lantern{from{opacity:0;transform:rotate(-7deg)}35%{opacity:.32}to{opacity:.12;transform:rotate(9deg)}}
.reveal-stage .pack[data-open="yes"] .packet{animation-duration:.76s}
.reveal-stage .pack[data-open="yes"] .tear{animation-duration:.72s}
.reveal-stage .pack[data-open="yes"] .surprise{animation-duration:.92s;animation-delay:.43s}
.reveal-stage .pack[data-open="yes"] .confetti{animation-duration:1.42s;animation-delay:.5s}
.reveal-stage .pack[data-open="yes"] .edge-light{animation-duration:.88s}
.overview{margin-top:18px;padding:clamp(14px,2cqw,24px);border:1px solid #e1d9ca;background:white;border-radius:18px}
.overview .heading{align-items:center;margin-bottom:12px}
.overview h2{font-size:clamp(19px,2.3cqw,25px)}
.totals,.balance{display:grid;gap:10px;grid-template-columns:repeat(3,minmax(0,1fr))}
.totals div{display:flex;flex-direction:column;padding:clamp(9px,1.5cqw,17px);border-radius:12px;color:#ffe4ad;background:linear-gradient(130deg,#7f1028,#a81423);font-size:clamp(12px,1.55cqw,16px);font-weight:650}
.totals strong{color:#fff;font-size:clamp(25px,3.4cqw,36px);line-height:1.2;font-weight:850}
.balance{margin:12px 0;grid-template-columns:repeat(4,minmax(0,1fr))}
.balance div{padding:12px 14px;border:1px solid #ebe1d1;border-radius:11px;font-size:14px;font-weight:650;background:#fffbf4}
.balance strong{display:block;color:#8e1428;font-size:17px;margin-top:3px}
.balance .empty{color:#746759}
.balance progress{display:block;width:100%;height:6px;margin-top:8px;accent-color:#aa1529;border:none;border-radius:5px;overflow:hidden}
.balance progress::-webkit-progress-bar{background:#eee3d6}
.balance progress::-webkit-progress-value{background:#b01229;border-radius:5px}
.stock-note{margin-top:8px}
@container(max-width:760px){.balance{grid-template-columns:repeat(2,minmax(0,1fr))}.balance div{font-size:13px;padding:10px}.totals,.balance{gap:6px}.totals div{justify-content:space-between}.overview .heading{gap:4px 10px}}
@media(prefers-reduced-motion:reduce){.wrap:not([data-motion="yes"]) *{transition:none!important;animation:none!important}}
`;
const template=`
 <section class="wrap">
 <p class="preview" hidden>BẢN XEM THỬ · Pack lì xì mô phỏng, không phát quà thật.</p>
 <div class="hero">
  <div class="burst b1">${fireworks()}</div><div class="burst b2">${fireworks()}</div><div class="burst b3">${fireworks()}</div>
  <div class="title">
   <div class="trim">SCM Hobby Store</div>
   <h1>Mở pack <span>lì xì SCM</span></h1>
   <div class="date"><strong>01.01.2027</strong>100% có giải</div>
  </div>
  <div class="pack-place"><button type="button" class="pack" disabled aria-label="Mở pack lì xì SCM">${packet()}</button></div>
  <div class="action">
   <div class="stats"><span>Bạn còn <b class="mine">—</b> lượt mở</span><span>Số lượng có hạn</span></div>
   <button type="button" class="cta open-pack" disabled>Đang kiểm tra lượt…</button>
   <button type="button" class="cta owner-demo" hidden>Xem thử hiệu ứng</button>
   <a class="cta login" hidden>Đăng nhập để mở lì xì</a>
   <button type="button" class="motion-choice refresh-alt" hidden>Bật hiệu ứng mở pack</button>
   <p class="info" role="status" aria-live="polite"></p>
   <button class="refresh" type="button" hidden>Cập nhật lượt</button>
  </div>
 </div>
 <section class="overview" hidden aria-label="Thống kê lì xì dành cho quản trị viên">
  <div class="heading"><h2>Thống kê lì xì</h2><button type="button" class="minor refresh-stock">Cập nhật số liệu</button></div>
  <div class="totals"></div><div class="balance"></div><p class="stock-note sub" role="status"></p>
 </section>
 <section class="group winning" hidden><div class="heading"><h2>Quà của bạn</h2><button type="button" class="minor reload">Cập nhật quà</button></div><div class="history"></div></section>
 <section class="group">
  <div class="heading"><h2>Cơ cấu giải thưởng</h2><p class="sub">Mỗi pack đều có quà</p></div>
  <div class="grid"></div>
  <details class="owner" hidden><summary>Quản lý trao quà</summary><div class="bar"><p class="body owner-note" role="status"></p><button type="button" class="minor fetch">Làm mới danh sách</button><button type="button" class="minor filter-vouchers">Xem voucher</button><input class="search" aria-label="Tìm người nhận hoặc mã quà" type="search" placeholder="Mã tài khoản, mã nhận quà hoặc tên giải"></div><div class="history"></div></details>
 </section>
 <dialog aria-labelledby="ny-result"><div class="celebrate"><div class="burst b1">${fireworks()}</div><div class="burst b2">${fireworks()}</div><strong>Chúc mừng năm mới</strong><h2 id="ny-result">Lì xì của bạn</h2></div><div class="award"></div><button type="button" class="cta close">Đóng</button></dialog>
 <dialog class="reveal-stage" aria-label="Đang mở pack lì xì"><div class="stage-halo"></div><p class="stage-label"></p></dialog>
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
    const photos=slabs.slice(0,11);
    photos.forEach((url,i)=>{
     const f=image(url,'');f.className='fan';
     const offset=i-(photos.length-1)/2;
     f.style.transform='translateX(calc(-50% + '+(offset*24)+'%)) rotate('+(offset*3.6)+'deg)';
     f.style.zIndex=String(10-Math.floor(Math.abs(offset)));f.style.bottom=12-Math.abs(offset)*1.4+'%';art.append(f)
    })
   }else{
    const url=pictureURL(options.box);
    if(url){const img=image(url,p.name);img.className='photo';art.append(img)}
   }
   card.append(art)
  }
  const d=element('div','descr'),tag=element('div','tag',p.tier);
  if(!voucher(p))tag.append(element('strong','', '× '+p.n));
  d.append(tag,element('h3','',p.name));
  if(p.key==='packs')d.append(element('p','','Bóng đá · 1 pack'));
  d.append(element('p','',voucher(p)?'Cho đơn từ 0đ trên website':p.key==='top'?'25 chiếc/bịch':p.amount+'.000đ/giải'));
  card.append(d);grid.append(card)
 }
}
function copyCode(value,coupon=false,masked=coupon){
 const div=element('div','code'+(coupon?' coupon':''));
 const mask=masked?'•••• '+String(value).slice(-3):value;
 const field=element('code','',mask);
 let shown=!masked;
 let reveal;
 if(masked){
  reveal=button('','Hiện mã',()=>{
   shown=!shown;field.textContent=shown?value:mask;
   reveal.textContent=shown?'Ẩn mã':'Hiện mã'
  })
 }
 const b=button(coupon?'coupon-copy':'',coupon?'Sao chép mã':'Sao chép',async()=>{
  try{await navigator.clipboard.writeText(value);b.textContent='Đã sao chép'}
  catch{if(reveal&&!shown)reveal.click();const range=document.createRange();range.selectNodeContents(field);
   const s=window.getSelection();s?.removeAllRanges();s?.addRange(range);b.textContent='Chọn và sao chép'}
 });
 div.append(field);if(reveal)div.append(reveal);div.append(b);return div
}
function receipt(row,options,admin=false){
 const p=byKey.get(row.prize),card=element('article','receipt');
 const when=stamp(row.at)+' · 01/01/2027';
 card.append(element('p','tag',p.tier+' · '+(options.preview?'Mở thử':when)),element('h3','',p.detail));
 if(options.preview){
  card.append(element('p','body','Kết quả mô phỏng. Lượt thử này không phát quà.'));return card
 }
 if(admin)card.append(element('b','','Tài khoản #'+row.cid));
 if(row.claimed)card.append(element('p','ok','Đã trao quà'));
 if(p.key==='top'||p.key==='packs'){
  if(!row.claimed){
   card.append(element('p',row.stacked?'ok':'body',row.stacked?'Đã thêm vào Stack':'Đang kiểm tra Stack'));
   if(row.stacked&&!admin){
    const stack=element('a','link','Xem Stack của tôi');
    stack.href='/dau-gia?kho=1';
    card.append(stack)
   }
  }
  return card
 }
 if(voucher(p)&&row.code){
  card.append(element('p','body','Mã giảm giá'),copyCode(row.code,true,admin));
  if(!admin){
   const note=element('p','body','Đã lưu vào ');
   const wallet=element('a','link','Mã giảm giá của tôi');
   wallet.href='/account#ma-giam-gia';
   note.append(wallet,'. Dán mã vào ô Mã giảm giá khi thanh toán.');
   card.append(note)
  }
 }
 const validUntil=expiry(row.expires||options.couponEnd);
 if(voucher(p)&&validUntil)card.append(element('p','body',validUntil));
 if(voucher(p)&&!admin){
  if(!row.code){
   const wallet=element('a','link','Mã giảm giá của tôi');
   wallet.href='/account#ma-giam-gia';
   const note=element('p','body','SCM đang đồng bộ mã. Bạn có thể kiểm tra tại ');
   note.append(wallet,'.');card.append(note)
  }
  return card
 }
 card.append(element('p','sub','Mã nhận quà'),copyCode(row.id));
 if(!admin&&!row.claimed){
  const note=element('p','body','Gửi mã nhận quà cho SCM để nhận quà. ');
  const phone=element('a','link','0924 225 621');phone.href='tel:0924225621';note.append(phone);card.append(note);
 }
 return card
}
const errors={
 invalid:'Yêu cầu chưa hợp lệ. Vui lòng tải lại trang.',
 session:'Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.',
 forbidden:'Tài khoản chưa được phép thực hiện thao tác này.',
 stack_only:'Quà này được giao qua Stack. Hãy mở mục quản lý Stack.',
 account:'Chưa xác minh được tài khoản. Hãy kiểm tra thông tin đăng nhập.',
 orders_unavailable:'Chưa kiểm tra được lịch sử mua hàng. Hãy thử lại sau ít phút.',
 disabled:'Chương trình lì xì hiện chưa mở.',upcoming:'Nhận lì xì trong ngày 01/01/2027.',
 ended:'Chương trình đã kết thúc.',soldout:'SCM đã tặng hết các pack lì xì.',
 ineligible:'Tài khoản chưa thuộc nhóm được nhận lượt mở.',
 spent:'Bạn đã dùng hết lượt mở. Xem lại quà của bạn bên dưới.',
 offline:'Chưa kết nối được với SCM. Vui lòng thử lại.',
 slow:'Hệ thống đang bận. Hãy thử lại sau ít phút.'
};
const errorText=err=>Object.hasOwn(errors,err?.message)?errors[err.message]:errors.offline;
const validRow=r=>r&&typeof r.id==='string'&&byKey.has(r.prize)&&Number.isFinite(r.at);
const validStatus=s=>s&&['open','disabled','upcoming','ended','soldout'].includes(s.phase)&&
 [0,1,2].includes(s.limit)&&
 [0,1,2].includes(s.remaining)&&s.remaining<=s.limit&&(s.phase==='open'||s.remaining===0)&&
 Array.isArray(s.history)&&s.history.every(validRow);
function manager(root,options,onSnapshot){
 const panel=root.querySelector('.owner'),find=s=>panel.querySelector(s);
 const field=find('.search'),refresh=find('.fetch'),message=find('.owner-note'),rows=find('.history');
 const toggle=find('.filter-vouchers');
 let data=[],busy=false,coupons=false;

 function paint(){
  const query=field.value.toLowerCase().trim();
  const filtered=data.filter(row=>[row.cid,row.id,byKey.get(row.prize).tier,byKey.get(row.prize).detail]
    .join(' ').toLowerCase().includes(query));
  message.textContent=filtered.length+(coupons?' voucher':' quà hiện vật')+' · '+data.filter(row=>row.claimed).length+'/'+data.length+' đã trao';
  const held=data.filter(row=>!row.claimed&&(row.prize==='top'||row.prize==='packs'));
  const count=key=>held.filter(row=>row.stacked&&row.prize===key).length;
  const missing=held.filter(row=>!row.stacked).length;
  if(!coupons)message.textContent+=' · Trong Stack: '+count('top')+' bịch Toploader, '+count('packs')+' pack SLABAY bóng đá'+
    (missing?' · Cần kiểm tra '+missing+' quà':'');
  rows.replaceChildren();
  for(const row of filtered){
   const card=receipt(row,options,true);
   if(!row.claimed&&row.prize!=='top'&&row.prize!=='packs'){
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
  busy=true;refresh.disabled=true;toggle.disabled=true;field.disabled=true;rows.inert=true;
  message.textContent=id?'Đang ghi nhận…':'Đang lấy danh sách…';
  try{
   let list=[],inventory;
   for(let i=0;i<10;i++){
    const group=coupons?i:'gifts';
    const value=await options.api(id&&i===0?'claim':'winners',id&&i===0?{id,group}:{group});
    if(value?.owner!==true||!Array.isArray(value.winners)||!value.winners.every(validRow))throw Error('forbidden');
    if(!panel.open||panel.hidden)return;
    inventory=value.inventory;
    list.push(...value.winners);
    if(!coupons||!value.more)break;
   }
   data=coupons?list.reverse():list;
   paint();
   onSnapshot(inventory)
  }catch(e){
   message.textContent=errorText(e)+(id?' Hãy làm mới danh sách để kiểm tra.':'');
   if(e.message==='forbidden'||e.message==='session'){data=[];rows.replaceChildren()}
  }finally{busy=false;refresh.disabled=false;toggle.disabled=false;field.disabled=false;rows.inert=false}
 }
 toggle.onclick=()=>{
  if(busy)return;
  coupons=!coupons;
  toggle.textContent=coupons?'Xem quà hiện vật':'Xem voucher';
  data=[];rows.replaceChildren();field.value='';load()
 };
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
  return {...s,history:history.slice(),remaining:2-history.length}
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
 if(logo){
  $('.trim').prepend(image(logo));
  const brand=$('.pack-logo'),fallback=$('.brand-fallback');
  brand.onload=()=>fallback.setAttribute('visibility','hidden');
  brand.setAttribute('href',logo)
 }
 $('.preview').hidden=!preview;
 prizeGrid($('.grid'),options);
 const cta=$('.open-pack'),pack=$('.pack'),info=$('.info'),refresh=$('.refresh'),again=$('.reload'),login=$('.login');
 const popup=$('dialog'),showManager=manager(root,options,updateStock);
 const stage=$('.reveal-stage'),place=$('.pack-place'),demoButton=$('.owner-demo'),motionButton=$('.motion-choice');
 const overview=$('.overview'),stockButton=$('.refresh-stock'),stockNote=$('.stock-note');
 let stockClock,testing=false,allowMotion=false;
 function updateStock(inv){
  clearTimeout(stockClock);
  const parts=inv?.prizes;
  const valid=Number.isSafeInteger(inv?.capacity)&&inv.capacity>0&&Number.isSafeInteger(inv.opened)&&
   Number.isSafeInteger(inv.available)&&inv.opened+inv.available===inv.capacity&&
   prizes.every(({key})=>{const item=parts?.[key];return Number.isSafeInteger(item?.left)&&
    Number.isSafeInteger(item.total)&&item.left>=0&&item.left<=item.total})&&
   prizes.reduce((n,p)=>n+parts[p.key].left,0)===inv.available&&
   prizes.reduce((n,p)=>n+parts[p.key].total,0)===inv.capacity;
  const visible=!closed&&!preview&&data?.owner===true&&valid;
  overview.hidden=!visible;
  $('.totals').replaceChildren();$('.balance').replaceChildren();stockNote.textContent='';
  if(!visible)return;
  for(const [title,n] of [['Lượt đã mở',inv.opened],['Lượt còn lại',inv.available],['Quà còn lại',inv.available]]){
   const tile=element('div');tile.append(element('span','',title),element('strong','',String(n)));$('.totals').append(tile)
  }
  const labels={box:'DAKA Barça',packs:'Pack slab',top:'Toploader 35PT',v10:'Voucher 10.000đ'};
  for(const {key} of prizes){
   const {left,total}=parts[key],item=element('div'),meter=element('progress');
   meter.max=total;meter.value=left;meter.setAttribute('aria-label',labels[key]+' còn lại');
   item.append(element('span','',labels[key]),element('strong',left?'':'empty','Còn '+left+' / '+total),meter);
   $('.balance').append(item)
  }
  stockNote.textContent='Chỉ quản trị viên xem được · Tổng '+inv.capacity+' pack · '+(data.phase==='open'?'Tự cập nhật sau mỗi 30 giây':data.phase==='soldout'?'Đã hết pack':'Đã dừng phát quà');
  if(Number.isInteger(inv.coupons?.ready)&&Number.isInteger(inv.coupons.total)){
   const {ready,total,check}=inv.coupons;
   const issue={identity:'mã',target:'phạm vi',amount:'mệnh giá',limit:'giới hạn dùng',stack:'kết hợp',customers:'nhóm khách',start:'giờ bắt đầu',expiry:'hạn dùng',scope:'sản phẩm',minimum:'điều kiện',automatic:'loại khuyến mại',count:'danh sách mã',discount:'nội dung mã',format:'kiểu bản ghi',missing:'trường mã',parent:'liên kết khuyến mại',uses:'số lần dùng',listing:'danh sách khuyến mại',readback:'đọc mã',provider:'kết nối Sapo'};
   stockNote.append(element('span','coupon-sync',' · Mã đã đồng bộ '+ready+'/'+total+
    (ready===total?'':issue[check]?' · Cần kiểm tra '+issue[check]:' · Đang đối soát')))
  }
  const custody=inv.custody;
  if(custody){
   const note='Stack của '+custody.accounts+' tài khoản đang giữ '+custody.top+' bịch Toploader và '+custody.packs+' pack SLABAY bóng đá.';
   stockNote.append(element('p','',note+(custody.review?' Cần đối soát '+custody.review+' quà.':'')))
  }
  if(data.phase==='open')scheduleStock()
 }
 function scheduleStock(){
  clearTimeout(stockClock);
  stockClock=setTimeout(()=>{
   if(closed||data?.owner!==true||!host.isConnected)return;
   if(document.hidden||busy||popup.open)scheduleStock();else reload()
  },30000)
 }
 const win=$('.winning'),account=win.querySelector('.history');
 login.href=safeURL(options.login)||'/account/login';
 let data=null,pending='',busy=false,closed=false,clock,afterReveal,finishReveal,broken='';
 const reduced=()=>!allowMotion&&!!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
 function render(){
  const s=data,phase=s?.phase,open=phase==='open';
  const retry=!!pending;
  const admin=!preview&&s?.owner===true;
  const usable=logged&&!admin&&!busy&&(retry||open&&s.remaining>0&&!broken);
  const signin=!busy&&(broken==='session'||open&&!logged);
  login.hidden=!signin;cta.hidden=signin||admin;
  $('.stats').hidden=admin;demoButton.hidden=!admin;demoButton.disabled=busy;stockButton.disabled=busy;
  motionButton.hidden=!reduced()||busy||!logged||(!admin&&!usable);
  demoButton.textContent=testing?'Đang mở thử…':'Xem thử hiệu ứng';
  if(admin&&busy&&!testing)stockNote.textContent='Đang cập nhật số liệu…';
  cta.disabled=pack.disabled=!usable;refresh.disabled=busy;again.disabled=busy||retry;
  $('.mine').textContent=logged&&s&&!admin?s.remaining:'—';
  refresh.hidden=preview||busy||retry||signin||admin;
  pack.setAttribute('aria-busy',busy&&retry?'true':'false');
  refresh.textContent=broken?'Thử lại':'Cập nhật lượt';
  pack.setAttribute('aria-label',retry?'Kiểm tra kết quả pack vừa mở':preview?'Mở thử pack lì xì SCM':'Mở pack lì xì SCM');
  cta.textContent=busy?(pending?'Đang mở pack…':'Đang kiểm tra lượt…'):retry?'Kiểm tra lại pack vừa mở':
   broken?'Chưa xác minh được lượt':!open?({soldout:'Đã hết pack lì xì',ended:'Đã kết thúc',upcoming:'Sắp diễn ra'}[phase]||'Chưa đến giờ mở lì xì'):
   admin?'Tài khoản quản trị':s.remaining?(preview?'Mở thử':'MỞ LÌ XÌ'):s.limit?'Bạn đã hết lượt':'Chưa có lượt mở';
  info.textContent=busy?(retry?'Đang xác nhận kết quả cùng SCM…':''):retry?'Chưa nhận được kết quả. Bấm kiểm tra lại để lấy đúng pack vừa mở.':
   broken?errorText(Error(broken)):!open?errors[phase]||errors.offline:
   admin?'Chế độ quản trị · Mở thử không trừ lượt, không phát quà.':
   !logged?'':s.paymentPending===true?(s.remaining?'Bạn vẫn có thể mở pack. Nhấn “Cập nhật lượt” để kiểm tra lượt thứ hai.':'Nhấn “Cập nhật lượt” để kiểm tra lại thanh toán cho lượt thứ hai.'):
   !s.limit?errors.ineligible:!s.remaining?errors.spent:preview?'Bản thử dành cho bạn. Kết quả không được ghi nhận.':
   'Nhấn vào pack lì xì để nhận quà của bạn.';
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
  showManager(!preview&&s.owner===true);updateStock(s.inventory)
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
   if(broken==='session'||broken==='forbidden'){data=null;account.replaceChildren();win.hidden=true;showManager(false);updateStock()}
   else if(data?.owner===true){
    stockNote.textContent='Chưa làm mới được. Đây là số liệu lần trước.';
    const custody=inv.custody;
  if(custody){
   const note='Stack của '+custody.accounts+' tài khoản đang giữ '+custody.top+' bịch Toploader và '+custody.packs+' pack SLABAY bóng đá.';
   stockNote.append(element('p','',note+(custody.review?' Cần đối soát '+custody.review+' quà.':'')))
  }
  if(data.phase==='open')scheduleStock()
   }
  }finally{busy=false;if(!closed)render()}
 }
 function restoreStage(){
  if(stage.open)stage.close();
  if(pack.parentNode===stage){place.append(pack);place.style.minHeight=''}
 }
 async function reveal(row,trial=false){
  const p=byKey.get(row.prize);
  $('.gift-icon').innerHTML=icon(p.key);
  $('.gift-label').textContent=p.label;
  $('.gift-value').textContent=p.key==='top'?'35PT':p.amount+'K';
  pack.setAttribute('data-wait','no');
  // Keep the original SVG and logo, avoiding duplicate IDs. The native dialog
  // also escapes the storefront's clipping and narrow container on laptops.
  try{
   if(stage.showModal&&pack.parentNode===place&&host.isConnected){
    place.style.minHeight=place.getBoundingClientRect().height+'px';
    $('.stage-label').textContent=trial||preview?'MỞ THỬ · KHÔNG PHÁT QUÀ':'LÌ XÌ NĂM MỚI · SCM';
    stage.prepend(pack);stage.showModal()
   }
  }catch{restoreStage()}
  pack.setAttribute('data-open','yes');
  try{
   if(!reduced()||stage.open){
    await new Promise(resolve=>{finishReveal=resolve;afterReveal=setTimeout(resolve,reduced()?1150:2270)})
   }
  }finally{clearTimeout(afterReveal);finishReveal=null;restoreStage()}
 }
 stage.oncancel=e=>{e.preventDefault();finishReveal?.()};
 motionButton.onclick=()=>{
  allowMotion=true;$('.wrap').setAttribute('data-motion','yes');motionButton.hidden=true;
  (data?.owner===true?demoButton:cta).focus()
 };
 stockButton.onclick=()=>{if(!preview&&data?.owner===true&&!busy&&!popup.open)return reload()};
 demoButton.onclick=async()=>{
  if(closed||busy||popup.open||preview||data?.owner!==true)return;
  // Dedicated local demonstration. No API call or change to the live account.
  const row={prize:'packs',at:0,claimed:false,id:'demo'};
  testing=busy=true;render();
  try{
   await reveal(row,true);
   if(closed)return;
   $('.celebrate h2').textContent='Kết quả mở thử';
   $('.award').replaceChildren(receipt(row,{preview:true}));
   $('.close').textContent='Đóng';
   if(host.isConnected&&popup.showModal)popup.showModal()
  }finally{
   testing=busy=false;if(!popup.open)pack.setAttribute('data-open','no');
   if(!closed)render()
  }
 }
 async function openPack(){
  if(closed||busy||popup.open||!logged||(!preview&&data?.owner)||(!pending&&(!data?.remaining||data.phase!=='open'||broken)))return;
  busy=true;
  try{
   if(!pending)pending=preview?'demo':requestId();
   render();
   pack.setAttribute('data-wait','yes');
   const s=await api('spin',{requestId:pending});
   if(closed)return;
   if(!validStatus(s)||!validRow(s.result)||!s.history.some(row=>row.id===s.result.id&&row.prize===s.result.prize))throw Error('offline');
   await reveal(s.result);
   if(closed)return;
   pending='';accept(s);
   $('.celebrate h2').textContent=preview?'Kết quả mở thử':byKey.get(s.result.prize).tier;
   $('.award').replaceChildren(receipt(s.result,options));
   $('.close').textContent=s.remaining?'Còn '+s.remaining+' lượt · Đóng':'Đóng';
   if(popup.showModal&&host.isConnected){try{popup.showModal()}catch{/* Inline history remains available. */}}
   if(!popup.open){pack.setAttribute('data-open','no');win.scrollIntoView?.({block:'center'})}
  }catch(e){
   const code=e?.message||'offline';
   if(['ended','disabled','upcoming','soldout','ineligible','spent','forbidden','session','invalid','account','orders_unavailable'].includes(code)){
    pending='';broken=code;
    if(['session','forbidden'].includes(code)){data=null;account.replaceChildren();win.hidden=true;showManager(false)}
    else if(['ended','disabled','upcoming','soldout','ineligible','spent'].includes(code)){
     busy=false;await reload()
    }
   }
  }finally{pack.setAttribute('data-wait','no');busy=false;if(!closed)render()}
 }
 cta.onclick=pack.onclick=openPack;
 refresh.onclick=again.onclick=reload;
 $('.close').onclick=()=>popup.close();
 popup.onclose=()=>{pack.setAttribute('data-open','no');$('.award').replaceChildren();
  if(!closed){if(data?.owner===true)demoButton.focus();else if(!cta.disabled)cta.focus()}
 };
 await reload();
 return ()=>{closed=true;clearTimeout(stockClock);restoreStage();clearTimeout(clock);clearTimeout(afterReveal);finishReveal?.();if(popup.open)popup.close();root.replaceChildren()}
}
