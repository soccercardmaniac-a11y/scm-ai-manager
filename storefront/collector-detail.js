// Public single-card details. The native price, variant picker and order form stay untouched.
;(()=>{
 'use strict';
 if(self!==top||document.getElementById('scm-card-detail'))return;
 const mount=document.querySelector('.s-detailcopy .s-price,.details-pro .price-box,.details-product .price-box')||
  document.querySelector('.scm-stock-detail')||document.querySelector('#scm-offers[data-product],h1.title-product');
 if(!mount)return;
 const id=document.querySelector('#scm-offers[data-product]')?.dataset.product;
 const path=location.pathname.replace(/\/$/,'');
 const t=(vi,eng)=>en?eng:vi;
 const el=(tag,text='',cls='')=>{const n=document.createElement(tag);n.textContent=text;if(cls)n.className=cls;return n};
 const btn=(label,fn)=>{const b=el('button',label);b.type='button';b.onclick=fn;return b};
 function filter(name,key,value){
  const link=el('a',name),qs=new URLSearchParams({page:'1',[key]:String(value)});
  if(en)qs.set('lang','en');link.href='/trading-cards?'+qs;return link
 }
 const css=`
 :host{display:block;font:400 14px/1.45 system-ui,sans-serif;color:#102e4b;min-width:0;max-width:100%;text-align:left}
 *{box-sizing:border-box}.tools,.buttons,dd{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
 .tools{margin-bottom:12px}.tools button{margin-left:auto}::slotted(button){position:static!important;flex:none;transform:none!important}
 dl{margin:0;padding:13px 0;border-block:1px solid #dbe5ef;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(145px,100%),1fr));gap:10px 14px}
 dl:empty{display:none}dt{font-size:12px;color:#526a83}dd{font-weight:600;margin:1px 0 0;overflow-wrap:anywhere;gap:3px 9px}
 a{color:#075aac;text-decoration:underline;text-decoration-color:#bad5ee;text-underline-offset:3px}a:hover{color:#003d80;text-decoration-color:currentColor}
 button{color:#0a4d92;border-radius:9px;border:1px solid #cbddeb;background:#f7fbff;cursor:pointer;min-height:39px;padding:7px 11px;font:600 13px/1.35 system-ui,sans-serif}
 button:hover,button[aria-pressed=true]{background:#095dab;color:#fff;border-color:#095dab}
 button:disabled{opacity:.5;cursor:default}button:focus-visible,a:focus-visible{outline:3px solid #dc8c0b;outline-offset:2px}
 dialog{width:min(940px,96vw);max-width:96vw;max-height:96vh;max-height:96dvh;border:none;border-radius:16px;padding:0;margin:auto;color:#102e4b;background:#fff}
 dialog::backdrop{background:rgba(5,18,33,.82)}.shell{display:flex;flex-direction:column;height:92vh;height:92dvh;max-height:990px}
 .buttons{padding:10px 14px;gap:6px}.buttons strong{flex:1;min-width:80px;font-size:13px}.buttons:last-child{justify-content:center}
 .viewport{flex:1;min-height:0;background:#112238;overflow:auto;overscroll-behavior:contain;position:relative;display:grid;align-items:safe center;justify-content:safe center}
 img{display:block;max-width:none;max-height:none;flex:none}.viewport p{color:#fff;padding:16px}.viewport img[hidden],.viewport p[hidden]{display:none}
 .corner{border-radius:50%;font-size:19px;width:40px;height:40px;padding:0}.corner:first-of-type{margin-inline-start:6px}
 @media(max-width:560px){.buttons{padding:8px;gap:5px}.buttons button{padding:6px 9px}.buttons strong{font-size:12px}.tools{gap:7px}.tools button{margin-left:0}}
 `;
 function viewer(root,sources,p){
  const dialog=el('dialog'),shell=el('div','','shell'),topbar=el('div','','buttons'),bottom=el('div','','buttons');
  const viewport=el('div','','viewport'),photo=el('img'),message=el('p'),level=el('span');
  const name=t('Soi ảnh thẻ','Card inspection');
  dialog.setAttribute('aria-label',name);viewport.tabIndex=0;viewport.setAttribute('aria-label',name);
  photo.referrerPolicy='no-referrer';photo.draggable=false;photo.hidden=true;level.setAttribute('aria-live','polite');
  let scale=1,active=0,focusX=.5,focusY=.5;
  const draw=()=>{
   if(!dialog.open||photo.hidden||!photo.naturalWidth)return;
   const w=viewport.clientWidth,h=viewport.clientHeight;
   const unit=Math.min(w/photo.naturalWidth,h/photo.naturalHeight)*scale;
   photo.style.width=Math.round(photo.naturalWidth*unit)+'px';
   photo.style.height=Math.round(photo.naturalHeight*unit)+'px';
   viewport.scrollLeft=Math.max(0,viewport.scrollWidth*focusX-w/2);
   viewport.scrollTop=Math.max(0,viewport.scrollHeight*focusY-h/2);
   level.textContent=scale+'×';minus.disabled=scale<=1;plus.disabled=scale>=5
  };
  function change(value,x,y){
   focusX=x??(viewport.scrollLeft+viewport.clientWidth/2)/Math.max(1,viewport.scrollWidth);
   focusY=y??(viewport.scrollTop+viewport.clientHeight/2)/Math.max(1,viewport.scrollHeight);
   scale=Math.max(1,Math.min(5,value));draw()
  }
  const minus=btn('−',()=>change(scale-1)),plus=btn('+',()=>change(scale+1));
  minus.setAttribute('aria-label',t('Thu nhỏ','Zoom out'));plus.setAttribute('aria-label',t('Phóng to','Zoom in'));
  function choose(i){
   active=i;tabs.forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)));
   message.textContent=t('Đang tải ảnh…','Loading image…');message.hidden=false;photo.hidden=true;
   photo.alt=p.title+' · '+tabs[i].textContent;photo.src=sources[i];
   minus.disabled=plus.disabled=true
  }
  const tabs=sources.map((src,i)=>{
   const file=new URL(src).pathname.split('/').pop();
   const front=/(?:^|[-_])(front|mat[-_]?truoc)(?:[-_.]|$)/i.test(file);
   const back=/(?:^|[-_])(back|mat[-_]?sau)(?:[-_.]|$)/i.test(file);
   return btn(front!==back?(front?t('Mặt trước','Front'):t('Mặt sau','Back')):t('Ảnh ','Image ')+(i+1),()=>choose(i))
  });
  photo.onload=()=>{if(photo.src!==sources[active])return;message.hidden=true;photo.hidden=false;draw()};
  photo.onerror=()=>{photo.hidden=true;message.hidden=false;message.textContent=t('Chưa tải được ảnh. Chọn lại để thử.','Image unavailable. Select it to retry.')};
  topbar.append(el('strong',name),...tabs,btn(t('Đóng','Close'),()=>dialog.close()));
  bottom.append(minus,level,plus,btn(t('Toàn ảnh','Fit'),()=>change(1,.5,.5)));
  for(const [arrow,x,y,vi,eng] of [['↖',0,0,'trên trái','top left'],['↗',1,0,'trên phải','top right'],
      ['↙',0,1,'dưới trái','bottom left'],['↘',1,1,'dưới phải','bottom right']]){
   const corner=btn(arrow,()=>change(Math.max(3,scale),x,y));corner.className='corner';
   corner.title=t('Góc '+vi,eng+' corner');corner.setAttribute('aria-label',corner.title);bottom.append(corner)
  }
  viewport.append(photo,message);shell.append(topbar,viewport,bottom);dialog.append(shell);root.append(dialog);
  if(typeof ResizeObserver!=='undefined')new ResizeObserver(draw).observe(viewport);
  dialog.onclick=e=>{if(e.target===dialog)dialog.close()};
  return btn(t('Soi ảnh & 4 góc','Zoom & corners'),()=>{
   if(!dialog.showModal){window.open(sources[0],'_blank','noopener,noreferrer');return}
   scale=1;focusX=focusY=.5;dialog.showModal();choose(0)
  })
 }
 function render(p){
  if(!p||!mount.isConnected||document.getElementById('scm-card-detail'))return;
  const host=el('div');host.id='scm-card-detail';host.style.cssText='display:block;margin:13px 0 17px;max-width:100%';
  const root=host.attachShadow({mode:'open'}),tools=el('div','','tools'),facts=el('dl');
  root.append(el('style',css),tools,facts);
  const heart=scmHeart('card',p.id),stock=scmStock(p);
  for(const node of [heart,stock]){
   if(!node)continue;
   if(node.tagName==='BUTTON')node.type='button';
   host.append(node)
  }
  tools.append(el('slot'));
  const images=[...new Set([p.image,p.back].filter(src=>typeof src==='string'&&
   /^https:\/\/bizweb\.dktcdn\.net\/100\/731\/089\/products\/[\w.-]+\.(?:jpe?g|gif|webp|png|avif)(?:\?v=\d+)?$/i.test(src)))];
  if(images.length)tools.append(viewer(root,images,p));
  function add(label,values){
   if(!values.length)return;
   const group=el('div'),dd=el('dd');dd.append(...values);group.append(el('dt',label),dd);facts.append(group)
  }
  for(const [key,label] of [['player',t('Cầu thủ','Player')],['team',t('Câu lạc bộ','Club')],['nation',t('Quốc gia','Country')],
   ['season',t('Mùa thẻ','Season')],['brand',t('Hãng','Brand')],['set',t('Bộ thẻ','Set')],['number',t('Mã thẻ','Card number')],
   ['serial',t('Số serial','Serial')],['grade',t('Phân loại','Grade')]]){
   const value=p[key];if(!value||key==='grade'&&value==='Raw'&&!/\braw\b/i.test(p.title))continue;
   if(key==='number')add(label,[value]);
   else if(key==='serial')add(label,[p.run?filter(value,'run',p.run):value]);
   else add(label,[filter(value,key,value)])
  }
  if(Array.isArray(p.types))add(t('Đặc điểm','Features'),p.types.map(s=>filter(s,'type',s)));
  const note=p.title.match(/(?:^|[|·(\[])\s*(?:tình trạng|lỗi|khuyết điểm|condition|flaws?)\s*:\s*([^|)\]]{1,110})(?=[|)\]]|$)/i);
  if(note)add(t('Tình trạng đã ghi','Listed condition'),[note[1].trim()]);
  mount.after(host)
 }
 catalog().then(rows=>render(rows.find(p=>p.single&&(id?String(p.id)===id:p.url===path)))).catch(()=>{})
})();
