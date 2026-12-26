// Browser tests use generated shapes, no photographs or network requests.
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {chromium}=require('playwright');
let browser,page;
before(async()=>{
 if(process.env.SCM_CANVAS_ONLY){
  const {createCanvas}=require("@napi-rs/canvas");
  global.document={createElement:()=>createCanvas(1,1)};
  global.crop=await import("../crop.js");
  global.window=global; page={evaluate:(func,arg)=>func(arg)};return;
 }
 browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined});
 page=await browser.newPage();
 const js=fs.readFileSync(path.join(__dirname,'../crop.js'),'utf8');
 await page.evaluate(async src=>{
  const url=URL.createObjectURL(new Blob([src],{type:'text/javascript'}));
  window.crop=await import(url);URL.revokeObjectURL(url);
 },js);
});
after(async()=>browser?.close());

async function scene({rotate=0,skew=0,dark=false,blank=false,cardOnly=false,flat=false,reverse=false,glare=false,
                      shadow=false,zoom=1,shift=0,noise=0,landscape=false,texture=false,partial=false}){
 const canvas=document.createElement('canvas');
 const w=canvas.width=landscape?1500:1152,h=canvas.height=landscape?1152:1500;
 const ctx=canvas.getContext('2d',{willReadFrequently:true});
 ctx.fillStyle=dark?'#112230':'#f5f1df';ctx.fillRect(0,0,w,h);
 let seed=12345;
 const rand=()=>((seed=Math.imul(seed,1664525)+1013904223)>>>0)/4294967296;
 if(texture){
  ctx.strokeStyle=dark?'#23333e':'#e0d9cc';
  for(let n=0;n<80;n++){
   ctx.beginPath();const y=rand()*h;ctx.moveTo(0,y);ctx.lineTo(w,y+rand()*140);ctx.stroke();
  }
 }
 const angle=(rotate+(landscape?90:0))*Math.PI/180, co=Math.cos(angle),si=Math.sin(angle);
 function map(x,y) {
   const k=1+skew*(y-.5);
   const u=zoom*(800*(x-.5)*k+80*skew*y),v=zoom*(1350*(y-.5)-100*skew*x);
   return [w/2+co*u-si*v+shift,h/2+si*u+co*v];
 }
 function rect(x,y,dx,dy,fill,stroke,lineWidth=4,r=0){
  const corners=[[x,y],[x+dx,y],[x+dx,y+dy],[x,y+dy]].map(([u,v])=>map(u,v));
  ctx.beginPath();
  ctx.moveTo(...corners[0].map((a,i)=>(a+corners[3][i])*.5));
  for(let k=0;k<4;k++)ctx.arcTo(...corners[k],...corners[(k+1)%4],r);
  ctx.closePath();
  if(fill){ctx.fillStyle=fill;ctx.fill()}
  if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=lineWidth;ctx.stroke()}
 }
 const truth=[[0,0],[1,0],[1,1],[0,1]].map(([x,y])=>map(x,y));
 if(!blank){
  if(!cardOnly){
   if(shadow){ctx.shadowColor='#334472bf';ctx.shadowBlur=21;ctx.shadowOffsetX=-25;ctx.shadowOffsetY=14}
   rect(0,0,1,1,dark?'#324358':'#d9d6cd',dark?'#bbc7e0':'#a4aaa9',4,26);
   ctx.shadowColor='transparent';
   if(!flat){
    rect(.012,.01,.976,.98,null,'#fff9',4,19);
    rect(.024,.016,.952,.966,null,'#646c7b99',7,14);
    rect(.04,.022,.92,.95,null,'#ffffff99',5,10);
    rect(.07,.042,.86,.14,reverse?'#353441':'#d5c8d5','#292932');
    rect(.68,.045,.248,.13,'#dddddc','#0c1668',3);
    rect(.72,.075,.17,.065,'#186aaf');
    rect(.05,.21,.9,.003,'#b2afaf');
    rect(.05,.224,.9,.003,'#fafafa');
    for(let n=0;n<4;n++)rect(.09,.06+.023*n,.19+rand()*.29,.009,reverse?'#ddd':'#243252');
   }
  }
  if(!flat){
   rect(.103,.26,.794,.66,reverse?'#cdcac9':'#0b1530','#29355f',2);
   rect(.12,.28,.76,.62,null,'#c6b062',3);
   if(!reverse){
    rect(.17,.34,.66,.55,'#08599a','#a2cac7',2);
    rect(.29,.39,.43,.46,'#abd1ff');
   }
   for(let n=0;n<20;n++)rect(.17,.3+.028*n,.19+rand()*.47,.006,reverse?'#303642':'#ffd062');
   if(!cardOnly){
    rect(.073,.055,.03,.035,'#f02723');
    rect(.879,.055,.03,.035,'#12e232');
    rect(.879,.94,.03,.035,'#1234ef');
    rect(.073,.94,.03,.035,'#fff512');
   }
  }
  if(glare){
   const gradient=ctx.createLinearGradient(.2*w,.55*h,.77*w,.37*h);
   gradient.addColorStop(0,'#ffffff00');gradient.addColorStop(.4,'#ffffff20');
   gradient.addColorStop(.56,'#ffffffcc');gradient.addColorStop(.64,'#ffffff57');
   gradient.addColorStop(1,'#ffffff00');
   ctx.fillStyle=gradient;ctx.fillRect(0,0,w,h);
  }
  if(partial){ctx.fillStyle=dark?'#112230':'#f5f1df';ctx.fillRect(0,0,w,h*.24)}
 }
 if(noise){
  const frame=ctx.getImageData(0,0,w,h);
  for(let i=0;i<frame.data.length;i+=4){
   const d=noise*(rand()-.5);
   for(let j=0;j<3;j++)frame.data[i+j]+=d;
  }
  ctx.putImageData(frame,0,0);
 }
 const start=performance.now(), points=crop.detect(canvas),ms=Math.round(performance.now()-start);
 const result={found:!!points,ms};
 if(!points)return result;
 const xy=points.map(([x,y])=>[x*w,y*h]);
 if(landscape)truth.unshift(truth.pop());
 const cross=(a,b,p)=>((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]))/Math.hypot(a[0]-b[0],a[1]-b[1]);
 result.margin=Math.round(Math.min(...truth.map(p=>Math.min(...xy.map((a,i)=>cross(a,xy[(i+1)%4],p))))));
 result.error=Math.round(Math.max(...xy.map((a,i)=>Math.hypot(a[0]-truth[i][0],a[1]-truth[i][1]))));
 const output=crop.rectify(canvas,points,720);
 result.wh=[output.width,output.height];
 result.corners=xy.map(p=>p.map(Math.round));
 if(window.preview)result.preview=output.toDataURL('image/jpeg',.9);
 return result;
}
const good={
 front:{shadow:true,noise:12},
 reverse:{shift:18,reverse:true,skew:.045,shadow:true,noise:20},
 tilted:{dark:true,skew:.085,rotate:10,zoom:.87,noise:24,texture:true},
 rotated:{dark:true,rotate:-21,zoom:.73,reverse:true,noise:24},
 horizontal:{landscape:true,rotate:8,zoom:.83,dark:true,noise:16},
 pale:{flat:true,noise:12,skew:-.08,rotate:-4,zoom:.9},
 reflective:{rotate:8,glare:true,shadow:true,skew:.08,shift:19,zoom:.77,noise:12},
 fineRim:{rotate:11.9,skew:-.118,reverse:true,zoom:.65},
};
for(const [name,config] of Object.entries(good)){
 test('keeps all four outside corners of '+name,async()=>{
  if(process.env.SCM_CROP_PREVIEW)await page.evaluate(()=>window.preview=true);
  const result=await page.evaluate(scene,config);
  if(result.preview){
   fs.writeFileSync(path.join(process.env.SCM_CROP_PREVIEW,name+'.jpg'),Buffer.from(result.preview.split(',')[1],'base64'));
   delete result.preview;
  }
  if(process.env.SCM_CROP_PREVIEW)console.log(name,result);
  assert(result.found);
  assert(result.margin>=0,'caught an inner edge');
  assert(result.error<90,'too much background');
  assert(Math.max(...result.wh)===720);
 });
}
for(const [name,config] of Object.entries({
 blank:{blank:true},noise:{blank:true,noise:82},cardOnly:{cardOnly:true},
 clipped:{partial:true},outside:{shift:250},
 partialLabel:{partial:true,dark:true,rotate:8.96,zoom:.69,skew:.038,shift:19,shadow:true,noise:18},
 tiltedCard:{cardOnly:true,dark:true,rotate:11,skew:.054,noise:22,zoom:.77,shift:20},
})){
 test('fall back on '+name,async()=>{
  const result=await page.evaluate(scene,config);
  delete result.preview;
  assert.equal(result.found,false,JSON.stringify(result));
 });
}
test('manual corners, invalid shapes, unit-square copy and perspective',async()=>{
 const result=await page.evaluate(()=>{
  const {rectify,valid}=crop;
  const src=document.createElement('canvas');src.width=400;src.height=700;
  const ctx=src.getContext('2d');ctx.fillStyle='#f4efee';ctx.fillRect(0,0,400,700);
  const points=[[.16,.1],[.82,.13],[.9,.88],[.09,.92]];
  const colors=['#ff0000','#00ff00','#0000ff','#ff00ff'];
  points.forEach(([x,y],i)=>{ctx.fillStyle=colors[i];ctx.fillRect(400*x-20,700*y-20,40,40)});
  const out=rectify(src,points),c=out.getContext('2d');
  const unit=[[0,0],[1,0],[1,1],[0,1]];
  const col=unit.map(([x,y])=>Array.from(c.getImageData(x*(out.width-1),y*(out.height-1),1,1).data).slice(0,3));
  const bad=[null,[],[[0,0],[1,0],[1,1]],[points[1],...points.slice(1)],[points[0],points[3],points[1],points[2]],[[0,0],[1,0],[1,1],[0,NaN]],[[0,0],[1,0],[1,1],[-.2,.8]]];
  const copy=rectify(src,unit);
  return {bad:bad.map(p=>{if(valid(p))return false;try{rectify(src,p)}catch{return true}return false}),col,wh:[copy.width,copy.height]};
 });
 assert(result.bad.every(Boolean));
 assert.deepEqual(result.col,[[255,0,0],[0,255,0],[0,0,255],[255,0,255]]);
 assert.deepEqual(result.wh,[400,700]);
});
