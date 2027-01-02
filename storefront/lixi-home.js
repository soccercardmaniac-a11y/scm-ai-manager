// The front page reads only public availability. It never opens a pack.
(()=>{
 'use strict';
 const query=new URLSearchParams(location.search);
 const cutoff=Date.UTC(2027,0,2,17); // Midnight in Vietnam, Jan 3.
 const id='scm-lixi-home';
 if(self!==top||location.pathname!=='/'||
    Date.now()>=cutoff||!document.body||document.getElementById(id))return;
 const en=query.get('lang')==='en';
 const host=document.createElement('div');
 host.id=id;
 host.lang=en?'en':'vi';
 const root=host.attachShadow({mode:'open'});
 root.innerHTML=`<style>
 :host{all:initial;position:fixed;inset:auto auto calc(22px + env(safe-area-inset-bottom,0px)) calc(20px + env(safe-area-inset-left,0px));z-index:18;pointer-events:none;display:none}
 :host([data-open]){display:block}
 a,button{box-sizing:border-box;pointer-events:auto;touch-action:manipulation;cursor:pointer;-webkit-tap-highlight-color:transparent}
 a{display:flex;flex-direction:column;align-items:center;text-decoration:none;font:800 14px/1.25 system-ui,sans-serif;color:#fff7dd;filter:drop-shadow(0 5px 6px #32100a3d)}
 svg{width:82px;height:80px;overflow:visible;transition:transform .2s ease}
 span{position:relative;white-space:nowrap;background:linear-gradient(#c82227,#8f0414);border:1.5px solid #ffe6a2;border-radius:18px;padding:5px 14px;box-shadow:0 1px 0 #831509;margin-top:-8px}
 button{position:absolute;top:-7px;right:-9px;width:30px;height:30px;background:none;border:0;padding:4px;display:grid;place-items:center}
 button:after{content:'×';border:1px solid #fff4ce;border-radius:50%;background:#461323;color:white;font:600 16px/18px Arial,sans-serif;width:19px;height:19px;box-shadow:0 1px 4px #25061133}
 a:focus-visible,button:focus-visible{outline:3px solid #185bdd;outline-offset:2px;border-radius:16px}
 @media(hover:hover){a:hover svg{transform:translateY(-4px) rotate(4deg)}button:hover:after{background:#9e101b}}
 @media(max-width:767px){:host{left:calc(10px + env(safe-area-inset-left,0px));bottom:calc(74px + env(safe-area-inset-bottom,0px))}svg{width:64px;height:63px}span{padding:5px 10px;font-size:12px}button{top:-10px;right:-11px}}
 @media(max-height:430px){svg{width:54px;height:52px}}
 @media(prefers-reduced-motion:no-preference){
 :host([data-open]) a{animation:welcome 1.55s ease-in-out 3}
 :host([data-open]) a:hover,:host([data-open]) a:focus-visible{animation:none}
 @keyframes welcome{0%,100%{transform:translateY(0)}50%{transform:translateY(-7px)}}
 .star{transform-box:fill-box;transform-origin:center;animation:glint 1.9s ease-in-out 3}.late{animation-delay:.5s}@keyframes glint{50%{opacity:.6;transform:scale(.69)}}}
 </style>
 <a>
 <svg viewBox="0 0 88 86" aria-hidden="true" focusable="false">
  <defs>
   <linearGradient id="foil"><stop stop-color="#930314"/><stop offset=".13" stop-color="#fb4a32"/><stop offset=".34" stop-color="#d50920"/><stop offset=".7" stop-color="#b70018"/><stop offset=".9" stop-color="#e02a22"/><stop offset="1" stop-color="#850716"/></linearGradient>
   <linearGradient id="gold" x2=".6" y2="1"><stop stop-color="#ffe88a"/><stop offset=".42" stop-color="#fff6bd"/><stop offset=".68" stop-color="#ffb234"/><stop offset="1" stop-color="#f7da6c"/></linearGradient>
   <pattern id="crimp" width="3" height="5" patternUnits="userSpaceOnUse"><path d="M1 0v5" stroke="#ffe698" stroke-width=".8"/></pattern>
  </defs>
  <g transform="rotate(-9 44 45)">
   <rect x="17" y="5" width="54" height="76" rx="2" fill="url(#foil)" stroke="url(#gold)" stroke-width="1.7"/>
   <path d="M17 6h54v5H17zM17 75h54v5H17z" fill="url(#crimp)"/>
   <rect x="21" y="13" width="46" height="60" rx="2" fill="none" stroke="url(#gold)"/>
   <path d="M21 21l23 17 23-17M21 62l13-12m20 0 13 12" fill="none" stroke="url(#gold)" stroke-width="1.4"/>
   <circle cx="44" cy="40" r="18" fill="#90000c" stroke="#fbc344" stroke-width="1.6"/>
   <circle cx="44" cy="40" r="15.6" fill="url(#gold)"/>
   <text x="44" y="44" font-family="Arial,sans-serif" font-weight="900" font-size="11.6" fill="#930419" text-anchor="middle">SCM</text>
   <path d="M37 64h14m-18 3h22" stroke="url(#gold)" stroke-linecap="round" stroke-width="1.5"/>
  </g>
  <path class="star" d="M8 19Q9 29 16 30Q9 31 8 41Q7 31 0 30Q7 29 8 19" fill="url(#gold)" stroke="#b9670a" stroke-width=".6"/>
  <path class="star late" d="M79 33Q80 42 87 43Q80 44 79 53Q78 44 71 43Q78 42 79 33" fill="url(#gold)" stroke="#b9670a" stroke-width=".6"/>
 </svg>
 <span></span></a>
 <button type="button"></button>`;
 const link=root.querySelector('a');
 link.href='/dau-gia?li-xi=2027'+(en?'&lang=en':'');
 const label=root.querySelector('span');
 const close=root.querySelector('button');
 close.setAttribute('aria-label',en?'Dismiss gift shortcut':'Ẩn nút mở lì xì');
 let request, poll, alarm, stopped=false;
 function suspend(){
  clearTimeout(poll); clearTimeout(alarm);
  if(request){request.abort(); request=null}
  host.removeAttribute('data-open');
 }
 function dispose(){
  stopped=true;
  suspend();
  document.removeEventListener('visibilitychange',visibility);
  window.removeEventListener('pagehide',suspend);
  window.removeEventListener('pageshow',restore);
  host.remove()
 }
 async function refresh(){
  if(stopped||request||document.hidden)return;
  if(Date.now()>=cutoff){dispose();return}
  clearTimeout(poll);
  const c=new AbortController();
  request=c;
  const started=Date.now(), timeout=setTimeout(()=>c.abort(),10000);
  let next=45000;
  try{
   const r=await fetch('https://scm-ai-manager.onrender.com/scm/auction/v1',{
    method:'POST',credentials:'omit',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer',
    headers:{'Content-Type':'application/json'},signal:c.signal,
    body:JSON.stringify({op:'newYear',action:'status',proof:''})
   });
   if(!r.ok)throw Error('status');
   const s=await r.json();
   if(stopped||c.signal.aborted||request!==c||document.hidden)return;
   if(!s||!Number.isSafeInteger(s.now)||!Number.isSafeInteger(s.end))throw Error('unavailable');
   const ms=Math.min(cutoff-Date.now(),(s.end-s.now)*1000-(Date.now()-started));
   if(ms<=0||s.phase==='soldout'||s.phase==='ended'||s.enabled===false){dispose();return}
   if(s.enabled!==true)throw Error('closed');
   if(s.phase==='upcoming'&&Number.isSafeInteger(s.start)&&s.now<s.start&&s.start<s.end){
    label.textContent=en?'Gifts at 3 pm':'Lì xì lúc 15h';
    next=(s.start-s.now)*1000+150
   }else if(s.phase==='open'){
    label.textContent=en?'Open gift':'Mở lì xì'
   }else throw Error('closed');
   host.setAttribute('data-open','');
   clearTimeout(alarm);
   alarm=setTimeout(dispose,ms)
  }catch{
   if(request===c)host.removeAttribute('data-open')
  }finally{
   clearTimeout(timeout);
   if(request===c){
    request=null;
    if(!stopped&&!document.hidden)poll=setTimeout(refresh,next)
   }
  }
 }
 function visibility(){if(document.hidden)suspend();else refresh()}
 function restore(e){if(e.persisted)refresh()}
 close.onclick=dispose;
 document.body.append(host);
 document.addEventListener('visibilitychange',visibility);
 window.addEventListener('pagehide',suspend);
 window.addEventListener('pageshow',restore);
 refresh()
})();
