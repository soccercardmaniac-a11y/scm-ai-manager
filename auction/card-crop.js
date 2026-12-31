// Work only on an orientation-correct thumbnail. Keep the full frame if the
// outer edges disagree. The original is never re-encoded by this detector.
export function cardBounds({width:w,height:h,data:pixels}){
 if(Math.min(w,h)<64||!(pixels?.length===w*h*4))return null;
 function side(depth,width,base,dx,dy){
  const hits=[],pad=Math.max(3,Math.round(depth*.015)),stride=Math.ceil(width/112);
  let samples=0;
  for(let y=Math.floor(width*.08);y<width*.92;y+=stride){
   samples++;
   const p=base+y*dy;
   let r=0,g=0,b=0,noise=0;
   for(let i=0;i<pad;i++){
    const k=p+i*dx;r+=pixels[k];g+=pixels[k+1];b+=pixels[k+2]
   }
   r/=pad;g/=pad;b/=pad;
   const distance=k=>Math.max(Math.abs(pixels[k]-r),Math.abs(pixels[k+1]-g),Math.abs(pixels[k+2]-b));
   for(let i=0;i<pad;i++)noise+=distance(p+i*dx);
   noise/=pad;
   if(noise>24)continue;
   const threshold=Math.max(10,noise*3+7);
   let run=0;
   for(let i=pad;i<depth*.42;i++){
    run=distance(p+i*dx)>threshold?run+1:0;
    if(run===4){hits.push(i-3);break}
   }
  }
  if(hits.length<samples*.48)return null;
  hits.sort((a,b)=>a-b);
  const q=f=>hits[Math.floor(f*(hits.length-1))];
  const spread=q(.91)-q(.09);
  if(spread>depth*.13)return null;
  // Compensate for tilt, soft shadows, transparent sleeves and rounding.
  return Math.max(0,(q(.05)-Math.max(3,depth*.025)-spread*.32)/depth)
 }
 const l=side(w,h,0,4,4*w),r=side(w,h,4*(w-1),-4,4*w);
 const t=side(h,w,0,4*w,4),b=side(h,w,4*w*(h-1),-4*w,4);
 if([l,r,t,b].some(v=>v==null))return null;
 const cw=1-l-r,ch=1-t-b,ratio=cw*w/(ch*h);
 if(cw<.34||ch<.34||cw*ch<.22||cw*ch>.965||Math.min(ratio,1/ratio)<.45)return null;
 // Strongly asymmetric edges can be the inner card, with a separate grading label.
 if(Math.abs(l-r)>.18||Math.abs(t-b)>.18)return null;
 return [l,t,1-r,1-b];
}

const unit=[0,0,1,1];
const changed=p=>p.turn!==0||p.box.some((v,i)=>v!==unit[i]);
const node=(tag,text,cls)=>{
 const el=document.createElement(tag);
 if(text!=null)el.textContent=text;
 if(cls)el.className=cls;
 return el
};
function button(label,action){
 const b=node('button',label);
 b.type='button';b.onclick=action;return b
}
function load(src){
 return new Promise((resolve,reject)=>{
  const img=new Image();
  img.referrerPolicy='no-referrer';img.crossOrigin='anonymous';img.decoding='async';
  const timer=setTimeout(()=>{img.removeAttribute('src');reject(Error('photo'))},16000);
  img.onerror=()=>{clearTimeout(timer);reject(Error('photo'))};
  img.onload=()=>{clearTimeout(timer);resolve(img)};
  img.src=src
 })
}
// Draw from the EXIF-oriented original each time. Never resample a previous edit.
function paint(canvas,{img,turn,box:[l,t,r,b]},size){
 const w=img.naturalWidth,h=img.naturalHeight,x=Math.floor(l*w),y=Math.floor(t*h);
 const sw=Math.ceil(r*w)-x,sh=Math.ceil(b*h)-y,ratio=Math.min(1,size/Math.max(sw,sh));
 const dw=Math.round(sw*ratio),dh=Math.round(sh*ratio);
 canvas.width=turn%2?dh:dw;canvas.height=turn%2?dw:dh;
 const ctx=canvas.getContext('2d',{alpha:false});
 ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);
 ctx.imageSmoothingQuality='high';
 ctx.translate(canvas.width/2,canvas.height/2);ctx.rotate(turn*Math.PI/2);
 ctx.drawImage(img,x,y,sw,sh,-dw/2,-dh/2,dw,dh);
 return ctx
}
async function jpeg(p,limit){
 const c=node('canvas');
 try{
  let size=1600;
  for(let n=0;n<6;n++){
   paint(c,p,size);
   if(Math.min(c.width,c.height)<32)break;
   const blob=await new Promise(resolve=>c.toBlob(resolve,'image/jpeg',n===0 ? .91 : n===1 ? .88 : .84));
   if(!blob||blob.type!=='image/jpeg')break;
   if(blob.size<=limit)return await new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onload=()=>resolve(reader.result.split(',')[1]);
    reader.onerror=()=>reject(Error('photo'));
    reader.readAsDataURL(blob)
   });
   size=Math.floor(Math.max(c.width,c.height)*Math.min(.95,Math.sqrt(limit/blob.size)*1.03))
  }
  throw Error('photo_bytes')
 }finally{c.width=c.height=0}
}
const styles=`
.m-single .mc-pair{align-items:start}
.mc-card{display:grid;gap:7px;overflow-wrap:anywhere}
.mc-frame{height:300px;display:grid;grid-template:minmax(0,1fr)/minmax(0,1fr);place-items:center;border-radius:10px;overflow:hidden;background:#eef3f9}
.mc-frame canvas,.mc-frame img{display:block;width:100%;height:100%;max-width:100%;max-height:300px;object-fit:contain}
.mc-card button{padding:5px 10px;font-size:13px;min-height:34px}
.mc-card .bar{gap:5px}
.mc-card summary{cursor:pointer;color:var(--blue);font-size:14px}
.mc-card label{display:grid;grid-template-columns:44px 1fr 43px;align-items:center;gap:6px;font-size:13px}
.mc-card input[type=range]{margin:0;padding:0;height:34px;accent-color:var(--blue)}
.mc-card output{text-align:right}
.mc-card small{color:var(--teal)}.mc-card .mc-warn{color:#835109}
@media(max-width:570px){.m-single .mc-pair{grid-template-columns:1fr}.mc-frame{height:260px}.mc-frame canvas,.mc-frame img{max-height:260px}}
`;

// Owner-only review. Jobs are limited to two concurrent image reads, and
// each input URL and side stays bound to its original position through export.
export function preparePhotos(header,targets,fallback,onChange,local=false){
 const progress=node('p','Đang kiểm tra viền ảnh…','note');
 progress.setAttribute('role','status');
 header.append(node('style',styles),progress,node('small','Kiểm tra đủ bốn góc, viền trong suốt của hộp slab, nhãn chấm điểm và mã QR. Với thẻ ngang, giữ cả nhãn bên cạnh.'));
 let next=0;
 const update=()=>{
  const left=targets.filter(p=>!p.ready).length;
  progress.textContent=left?'Còn '+left+' ảnh cần xử lý.':'Đã chỉnh '+targets.filter(changed).length+'/'+targets.length+' ảnh. Các ảnh còn lại giữ nguyên.';
  onChange(!left)
 };
 for(const p of targets){
  p.turn=0;p.box=unit;p.ready=false;
  p.frame=node('div',null,'mc-frame');
  p.state=node('small','Đang chờ…');
  p.host.className='mc-card';p.host.append(node('b',p.caption||(p.side?'Mặt sau':'Mặt trước')),p.frame,p.state)
 }
 function controls(p){
  const canvas=node('canvas'),bars=node('details'),actions=node('div',null,'bar'),sliders=[];
  canvas.setAttribute('role','img');canvas.setAttribute('aria-label',p.alt);
  const probe=paint(canvas,p,384);
  const box=cardBounds(probe.getImageData(0,0,canvas.width,canvas.height));
  p.frame.replaceChildren(canvas);
  const compare=button('So sánh',()=>{
   if(compare.textContent!=='So sánh'){render();return}
   compare.textContent='Xem bản đã chỉnh';
   p.state.textContent='Đang xem ảnh gốc. Quay lại bản đã chỉnh để duyệt.';
   p.ready=false;paint(canvas,{img:p.img,turn:0,box:unit},680);update()
  });
  const render=()=>{
   compare.textContent='So sánh';compare.disabled=!changed(p);
   paint(canvas,p,680);
   const fits=Math.min(canvas.width,canvas.height)>=32;
   p.ready=p.kept||fits&&(!!box||changed(p));
   p.state.className=p.ready&&changed(p)?'':'mc-warn';
   p.state.textContent=p.kept?'Giữ ảnh gốc.':!fits?'Khung quá nhỏ. Hãy nới viền.':changed(p)?
    (p.box===box?'Đã cắt tự động':'Đã chỉnh'):(box?'Giữ ảnh gốc':'Chưa rõ viền. Chỉnh tay hoặc chọn giữ ảnh gốc.');
   sliders.forEach(([input,out],i)=>{
    const j=(i-p.turn+4)%4;
    input.value=Math.round(Math.abs(p.box[j]-unit[j])*1000);
    out.value=(Number(input.value)/10)+'%'
   });
   update()
  };
  if(box)actions.append(button('Tự cắt',()=>{p.kept=false;p.box=box;render()}));
  actions.append(compare,button('Xoay 90°',()=>{p.kept=false;p.turn=(p.turn+1)%4;render()}),
   button('Giữ ảnh gốc',()=>{p.kept=true;p.box=unit;p.turn=0;render()}));
  bars.append(node('summary','Chỉnh viền'));
  ['Trái','Trên','Phải','Dưới'].forEach((text,i)=>{
   const label=node('label',text),input=node('input'),out=node('output');
   input.type='range';input.min=0;input.max=450;input.step=1;
   input.setAttribute('aria-label',p.alt+' · '+text);
   input.oninput=()=>{
    const j=(i-p.turn+4)%4;
    p.kept=false;p.box=[...p.box];p.box[j]=j<2?input.value/1000:1-input.value/1000;
    render()
   };
   sliders.push([input,out]);label.append(input,out);bars.append(label)
  });
  p.host.append(actions,bars);
  p.box=box||unit;
  render()
 }
 async function run(){
  while(next<targets.length&&header.isConnected){
   const p=targets[next++];
   p.state.textContent='Đang đọc ảnh…';
   try{
    try{p.img=await load(p.src)}
    catch{
     if(!header.isConnected)return;
     const src=await fallback(p.index,p.side);
     if(typeof src!=='string'||!/^data:image\/(jpeg|webp|png);base64,/.test(src))throw Error('photo');
     p.img=await load(src)
    }
    if(!header.isConnected)return;
    controls(p)
   }catch{
    if(!header.isConnected)return;
    const img=node('img');img.referrerPolicy='no-referrer';img.alt=p.alt;img.src=p.src;
    p.frame.replaceChildren(img);
    p.state.textContent='Không thể cắt. Kiểm tra ảnh trước khi chọn giữ nguyên.';
    p.state.className='mc-warn';
    const keep=button('Giữ ảnh gốc',()=>{p.ready=true;keep.disabled=true;p.state.textContent='Đã chọn giữ ảnh gốc.';update()});
    p.host.append(keep)
   }
  }
 }
 queueMicrotask(()=>{run();run()});
 return async()=>{
  if(targets.some(p=>!p.ready))throw Error('photo');
  const count=targets.filter(changed).length;
  const limit=local?540000:Math.min(540000,Math.floor(2220000/Math.max(1,count)));
  const pairs=Array.from({length:Math.ceil(targets.length/2)},()=>[null,null]);
  for(const p of targets)if(changed(p))pairs[p.index][p.side]=await jpeg(p,limit);
  return pairs
 }
}

// Store JPEG/PNG/WebP files verbatim. No deflate pass over compressed data.
export async function photoZip(files){
 const tables=new Uint32Array(256);
 for(let i=0;i<256;i++){
  let v=i;
  for(let k=0;k<8;k++)v=(v>>>1)^((v&1)?0xedb88320:0);
  tables[i]=v
 }
 const body=[],index=[];
 let offset=0,dir=0;
 for(const {name,blob} of files){
  const bytes=new Uint8Array(await blob.arrayBuffer()),label=new TextEncoder().encode(name);
  let crc=-1;
  for(const v of bytes)crc=(crc>>>8)^tables[(crc^v)&255];
  const header=new DataView(new ArrayBuffer(30));
  header.setUint32(0,0x04034b50,true);header.setUint16(4,20,true);
  header.setUint16(6,0x800,true);header.setUint16(12,33,true);
  header.setUint32(14,~crc,true);header.setUint32(18,blob.size,true);header.setUint32(22,blob.size,true);
  header.setUint16(26,label.length,true);
  const central=new DataView(new ArrayBuffer(46));
  central.setUint32(0,0x02014b50,true);central.setUint16(4,20,true);
  new Uint8Array(central.buffer).set(new Uint8Array(header.buffer,4),6);
  central.setUint32(42,offset,true);
  body.push(header,label,blob);index.push(central,label);
  offset+=30+label.length+blob.size;dir+=46+label.length
 }
 const end=new DataView(new ArrayBuffer(22));
 end.setUint32(0,0x06054b50,true);end.setUint16(8,files.length,true);end.setUint16(10,files.length,true);
 end.setUint32(12,dir,true);end.setUint32(16,offset,true);
 return new Blob([...body,...index,end],{type:'application/zip'})
}

export function localPhotos(){
 const tray=node('details',null,'panel'),inner=node('div',null,'m-panel'),pick=node('input');
 const box=node('div'),msg=node('small'),output=node('div',null,'bar');
 pick.type='file';pick.multiple=true;pick.accept='image/jpeg,image/png,image/webp';
 pick.setAttribute('aria-label','Chọn tối đa 16 ảnh trên máy');
 tray.append(node('summary','Cắt ảnh trên máy · Tải về ZIP'),inner);
 inner.append(node('small','Chọn 1–16 ảnh JPEG, PNG hoặc WebP. Ảnh chỉ được xử lý trên thiết bị này. Ảnh giữ nguyên vẫn có thể chứa dữ liệu vị trí.'),pick,msg,box,output);
 const inputs=[],downloads=[];
 const url=(file,urls)=>{const link=URL.createObjectURL(file);urls.push(link);return link};
 const clear=urls=>urls.splice(0).forEach(u=>URL.revokeObjectURL(u));
 const reset=()=>{clear(inputs);clear(downloads);box.replaceChildren();output.replaceChildren();msg.textContent=''};
 tray.cleanup=()=>{reset();pick.value=''};
 pick.onchange=()=>{
  reset();
  const files=Array.from(pick.files);
  if(!files.length)return;
  if(files.length>16||files.reduce((n,f)=>n+f.size,0)>64000000||
   files.some(f=>!['image/jpeg','image/png','image/webp'].includes(f.type)||!f.size)){
   msg.textContent='Chọn tối đa 16 ảnh JPEG, PNG hoặc WebP với tổng dung lượng tối đa 64 MB.';return
  }
  const head=node('div',null,'m-record'),grid=node('div',null,'m-single'),pairs=node('div',null,'mc-pair');
  grid.append(pairs);box.append(head,grid);
  const targets=files.map((file,i)=>{
   const host=node('section');pairs.append(host);
   return {host,index:i>>1,side:i%2,src:url(file,inputs),alt:file.name,caption:(i+1)+'. '+file.name}
  });
  const save=button('Chuẩn bị tệp tải về',async()=>{
   if(save.disabled)return;
   tray.inert=true;msg.textContent='Đang tạo ZIP…';
   try{
    const pairs=await encode();
    const parts=files.map((f,i)=>{
     const data=pairs[i>>1][i%2];
     const blob=data?new Blob([Uint8Array.from(atob(data),ch=>ch.charCodeAt(0))],{type:'image/jpeg'}):f;
     const ext={'image/jpeg':'jpg','image/png':'png','image/webp':'webp'}[blob.type];
     const base=f.name.replace(/\.[^.]*$/,'').replace(/[^\p{L}\p{N} _-]/gu,'_').slice(0,75);
     return {name:String(i+1).padStart(2,'0')+'-'+base+'.'+ext,blob}
    });
    const zip=await photoZip(parts);
    if(!head.isConnected)return;
    const link=({name,blob},text,cls)=>{
     const a=node('a',text,cls);a.href=url(blob,downloads);a.download=name;return a
    };
    output.append(link({name:'SCM-photos.zip',blob:zip},'Tải ZIP · '+parts.length+' ảnh','button'),
     ...parts.map(p=>link(p,p.name,'link')));
    msg.textContent='Ảnh đã sẵn sàng.';save.disabled=true
   }catch{msg.textContent='Không tạo được ZIP. Hãy kiểm tra ảnh và thử lại với lô nhỏ hơn.'}
   finally{tray.inert=false}
  });
  save.disabled=true;box.append(save);
  const encode=preparePhotos(head,targets,()=>null,ok=>{
   clear(downloads);output.replaceChildren();save.disabled=!ok;msg.textContent=''
  },true)
 };
 return tray
}
