// All coordinates describe the outside of the slab, including its label.
// Never resize the camera input in-place. The user can always restore it.
const rad = Math.PI / 180;
const dist = (a,b) => Math.hypot(a[0]-b[0], a[1]-b[1]);
const clip = (n,max=1) => Math.min(max, Math.max(0,n));

export function valid(points) {
  if (!Array.isArray(points) || points.length !== 4) return false;
  let area = 0;
  for (const p of points) {
    if (!Array.isArray(p) || p.length !== 2 ||
        !p.every(v => Number.isFinite(v) && v>=0 && v<=1)) return false;
  }
  for (let i=0;i<4;i++) {
    const a=points[i], b=points[(i+1)%4], c=points[(i+2)%4];
    const turn=(b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]);
    if (dist(a,b)<.035 || turn<.008) return false;
    area+=a[0]*b[1]-a[1]*b[0];
  }
  return area>=.04;
}

function surface(source,w,h) {
  const el=(source.ownerDocument || document).createElement('canvas');
  el.width=w; el.height=h;
  return el;
}

// Small, orientation-constrained Hough transform. A long, faint edge of
// transparent plastic can be more useful than a high-contrast printed border.
function edges(pix,w,h) {
  const co=[],si=[];
  for(let k=0;k<180;k++) {co[k]=Math.cos(k*rad); si[k]=Math.sin(k*rad)}
  const R=Math.ceil(Math.hypot(w,h)/2)+3, stride=2*R+1;
  const vote=new Float32Array(180*stride);
  const gx=new Float32Array(w*h), gy=new Float32Array(w*h);
  for (let y=1;y<h-1;y++) {
    const yy=y-h/2;
    for (let x=1;x<w-1;x++) {
      const i=y*w+x, k=i*4, s=w*4;
      let dx=0,dy=0,norm=0;
      // Pick the channel with the most contrast, including on coloured mats.
      for(let j=k;j<k+3;j++){
        const a=(2*(pix[j+4]-pix[j-4])+pix[j+4-s]-pix[j-4-s]+pix[j+4+s]-pix[j-4+s])*.25;
        const b=(2*(pix[j+s]-pix[j-s])+pix[j+s-4]-pix[j-s-4]+pix[j+s+4]-pix[j-s+4])*.25;
        const m=a*a+b*b;
        if(m>norm){norm=m;dx=a;dy=b}
      }
      if(norm<36)continue;
      const strength=Math.sqrt(norm),scale=Math.min(1/22,1/strength);
      gx[i]=dx*scale; gy[i]=dy*scale;
      const angle=Math.round(Math.atan2(dy,dx)/rad)+180;
      const weight=Math.min(1,strength/22);
      const xx=x-w/2;
      for(let d=-7;d<=7;d++) {
        const a=(angle+d+180)%180;
        vote[a*stride+Math.round(xx*co[a]+yy*si[a])+R]+=weight;
      }
    }
  }
  const lines=[[],[],[],[]]; // top, right, bottom, left
  for(let k=0;k<180;k++) {
    const vertical=k<45 || k>=135;
    const half=vertical?w:h, length=vertical?h:w;
    const axis=vertical?co[k]:si[k];
    for(let r=-R+2;r<R-1;r++) {
      if(Math.abs(r)<half*.085 || Math.abs(r)>half*.51) continue;
      const idx=k*stride+r+R;
      if(vote[idx]<vote[idx-1]||vote[idx]<=vote[idx+1])continue;
      const score=vote[idx]+.82*(vote[idx-1]+vote[idx+1])+.25*(vote[idx-2]+vote[idx+2]);
      if(score<length*.14) continue;
      const sign=Math.sign(r);
      const edge=vertical?(r*axis>0?1:3):(r*axis>0?2:0);
      const nx=co[k]*sign,ny=si[k]*sign;
      lines[edge].push({nx,ny,r:Math.abs(r),score});
    }
  }
  const candidates=lines.map(group=>{
    const keep=[];
    group.sort((a,b)=>b.score-a.score);
    for(const line of group){
      if(keep.some(p=>Math.abs(line.r-p.r)<5 && p.nx*line.nx+p.ny*line.ny>.995))continue;
      keep.push(line);
      if(keep.length===14)break;
    }
    // Integrate support along the candidate line once, so all candidate
    // corner combinations can be scored without repeatedly sampling pixels.
    for(const line of keep){
      const {nx,ny,r}=line;
      const support=new Float32Array(stride+1);
      for(let t=-R;t<=R;t++){
        const x=w/2+nx*r-ny*t, y=h/2+ny*r+nx*t;
        let best=0;
        for(let d=-2;d<=2;d++) {
          const u=Math.round(x+d*nx),v=Math.round(y+d*ny);
          if(u<1||v<1||u>=w-1||v>=h-1)continue;
          const idx=v*w+u;
          const grad=Math.abs(nx*gx[idx]+ny*gy[idx])-Math.abs(ny*gx[idx]-nx*gy[idx])*1.5;
          best=Math.max(best,Math.min(1,grad*2.1)*(1-.08*Math.abs(d)));
        }
        support[t+R+1]=support[t+R]+best;
      }
      line.scoreAt=(a,b)=>{
        const t1=Math.round(R-ny*a[0]+nx*a[1]), t2=Math.round(R-ny*b[0]+nx*b[1]);
        const span=t2-t1;
        if(span<24 || t1<0 || t2>stride)return 0;
        const rim=Math.round(span*.22);
        const overall=(support[t2]-support[t1])/span;
        const ends=Math.min(support[t1+rim]-support[t1],support[t2]-support[t2-rim])/rim;
        if(overall<.64 || ends<.32)return 0;
        return overall*.72+ends*.28;
      };
    }
    return keep;
  });
  return {candidates,gx,gy};
}

function intersect(a,b,margin=0){
  const det=a.nx*b.ny-b.nx*a.ny;
  if(det<.94) return null;
  return [((a.r+margin)*b.ny-(b.r+margin)*a.ny)/det,
    (a.nx*(b.r+margin)-b.nx*(a.r+margin))/det];
}

// The strongest Hough peak is often just inside the case. Search nearby
// offsets at both ends independently for the outer continuous plastic rim.
function refine(box,shorter,gx,gy,w,h) {
  const radius=Math.max(5,Math.round(shorter*.057)), step=radius*2+1;
  const data=new Float32Array(41*step);
  return box.map((edge,k)=>{
    const {nx,ny}=edge, a=intersect(box[(k+3)%4],edge), b=intersect(edge,box[(k+1)%4]);
    const len=dist(a,b);
    data.fill(0);
    for(let i=2;i<39;i++)for(let d=-radius;d<=radius;d++){
      const x=Math.round(w/2+a[0]+(b[0]-a[0])*i/40+d*nx);
      const y=Math.round(h/2+a[1]+(b[1]-a[1])*i/40+d*ny);
      if(x<1||y<1||x>=w-1||y>=h-1)continue;
      const j=y*w+x;
      data[i*step+radius+d]=clip(1.7*(Math.abs(nx*gx[j]+ny*gy[j])-.8*Math.abs(ny*gx[j]-nx*gy[j])));
    }
    let best=0,answer=edge;
    for(let u=-radius;u<=radius;u++)for(let v=-radius;v<=radius;v++){
      if(Math.abs(v-u)>len*.095)continue;
      let run=0,left=0,right=0;
      for(let i=2;i<39;i++){
        const j=i*step+radius+Math.round(u+(v-u)*i/40);
        const val=Math.max(data[j],j%step ? .9*data[j-1] : 0,(j+1)%step ? .9*data[j+1] : 0);
        run+=val;
        if(i<10)left+=val;
        if(i>30)right+=val;
      }
      if(run<26||Math.min(left,right)<4.2)continue;
      const score=run/37*.8+Math.min(left,right)/8*.2+.14*(u+v)/radius;
      if(score<=best)continue;
      const delta=(v-u)/len, norm=Math.sqrt(1+delta*delta);
      const x=(nx+delta*ny)/norm,y=(ny-delta*nx)/norm;
      answer={nx:x,ny:y,r:x*(a[0]+u*nx)+y*(a[1]+u*ny)};
      best=score;
    }
    return answer;
  });
}

// An insert, or a cropped-off slab, can look like a plausible quadrilateral.
// Reject outside strips that are busy or have another sustained parallel rim.
function clearOutside(box,shorter,gx,gy,w,h) {
  for(let k=0;k<4;k++){
    const edge=box[k], {nx,ny}=edge;
    const a=intersect(box[(k+3)%4],edge), b=intersect(edge,box[(k+1)%4]);
    let total=0,strong=0,blank=0;
    for(let d=Math.max(5,Math.round(shorter*.032));d<shorter*.19;d++){
      let rim=0,count=0;
      for(let j=2;j<=38;j++){
        const x=Math.round(w/2+a[0]+(b[0]-a[0])*j/40+d*nx);
        const y=Math.round(h/2+a[1]+(b[1]-a[1])*j/40+d*ny);
        if(x<1||y<1||x>=w-1||y>=h-1)continue;
        const i=y*w+x;
        if(gx[i]*gx[i]+gy[i]*gy[i]>.47)strong++;
        if(Math.abs(nx*gx[i]+ny*gy[i])-.75*Math.abs(ny*gx[i]-nx*gy[i])>.55)rim++;
        count++;
      }
      if(count>=24 && rim>.58*count)return false;
      total+=count;
      if(count>=12 && rim<.16*count)blank++;
    }
    if(total<42 || strong>.36*total || blank<2)return false;
  }
  return true;
}

function choose({candidates,gx,gy},w,h){
  const [tops,rights,bottoms,lefts]=candidates;
  const inside=p=>p && Math.abs(p[0])<w/2-1 && Math.abs(p[1])<h/2-1;
  const opposite=(a,b)=>a.nx*b.nx+a.ny*b.ny<-.963;
  let answer=null,best=0;
  for(const t of tops) for(const b of bottoms) {
    if(!opposite(t,b))continue;
    for(const l of lefts) {
      const tl=intersect(l,t), bl=intersect(b,l);
      if(!inside(tl)||!inside(bl))continue;
      const ql=l.scoreAt(bl,tl);
      if(!ql)continue;
      const ll=dist(tl,bl);
      for(const r of rights) {
        if(!opposite(l,r))continue;
        const tr=intersect(t,r), br=intersect(r,b);
        if(!inside(tr)||!inside(br))continue;
        const lr=dist(tr,br), lt=dist(tl,tr), lb=dist(br,bl);
        const ww=(lt+lb)/2,hh=(lr+ll)/2;
        const shorter=Math.min(ww,hh), ratio=shorter/Math.max(ww,hh);
        const area=ww*hh/(w*h);
        if(area<.15||ratio<.465||ratio>.673||
           Math.abs(lt-lb)>ww*.24||Math.abs(ll-lr)>hh*.24)continue;
        const qt=t.scoreAt(tl,tr), qr=r.scoreAt(tr,br), qb=b.scoreAt(br,bl);
        if(!qt || !qr || !qb)continue;
        const support=(qt+qr+qb+ql)/4;
        if(support<.73)continue;
        // The printable card is inside the slab. Prefer a supported outside
        // frame over any strong rectangle around the insert or QR label.
        const score=area*(.52+.48*support)-.09*Math.abs(ratio-.58);
        if(score<=best)continue;
        best=score;
        answer={box:[t,r,b,l],shorter};
      }
    }
  }
  if(!answer)return null;
  const {shorter}=answer;
  const box=refine(answer.box,shorter,gx,gy,w,h);
  const corners=box.map((line,i)=>intersect(box[(i+3)%4],line));
  if(!corners.every(inside))return null;
  const spans=corners.map((p,i)=>dist(p,corners[(i+1)%4]));
  const width=spans[0]+spans[2],height=spans[1]+spans[3];
  const ratio=Math.min(width,height)/Math.max(width,height);
  if(ratio<.49 || ratio>.64)return null;
  const i=width<height?0:1;
  if(box[i].nx*box[i+2].nx+box[i].ny*box[i+2].ny>-.992)return null;
  if(!clearOutside(box,shorter,gx,gy,w,h))return null;
  const margin=Math.max(3,.017*shorter);
  const points=box.map((p,j)=>{
    const [x,y]=intersect(box[(j+3)%4],p,margin);
    return [clip(.5+(x+.5)/w),clip(.5+(y+.5)/h)];
  });
  return valid(points)?points:null;
}

export function detect(canvas){
  try{
    const ratio=Math.min(1,480/Math.max(canvas.width,canvas.height));
    const w=Math.round(canvas.width*ratio), h=Math.round(canvas.height*ratio);
    if(Math.min(w,h)<96)return null;
    const mini=surface(canvas,w,h),ctx=mini.getContext('2d',{willReadFrequently:true});
    ctx.imageSmoothingQuality='high';
    ctx.drawImage(canvas,0,0,w,h);
    const pix=ctx.getImageData(0,0,w,h).data;
    mini.width=mini.height=1;
    return choose(edges(pix,w,h),w,h);
  }catch{return null}
}

// Inverse unit-square homography, with pixel-centre sampling and bilinear
// interpolation. Prefilter large originals before allocating the output.
export function rectify(canvas,points,maxEdge=1600) {
  if(!valid(points)||!Number.isFinite(maxEdge)||maxEdge<16)throw Error('crop');
  const W=canvas.width,H=canvas.height;
  if(!W||!H)throw Error('crop');
  const pp=points.map(([x,y])=>[x*W,y*H]);
  const width=(dist(pp[0],pp[1])+dist(pp[2],pp[3]))/2;
  const height=(dist(pp[0],pp[3])+dist(pp[1],pp[2]))/2;
  const scale=Math.min(1,Math.min(2400,Math.floor(maxEdge))/Math.max(width,height));
  const ow=Math.round(width*scale),oh=Math.round(height*scale);
  if(ow<2 || oh<2)throw Error('crop');
  const out=surface(canvas,ow,oh),ctx=out.getContext('2d');
  const xx=pp.map(p=>p[0]),yy=pp.map(p=>p[1]);
  const x0=Math.floor(Math.min(...xx)),y0=Math.floor(Math.min(...yy));
  const sw=Math.ceil(Math.max(...xx))-x0,sh=Math.ceil(Math.max(...yy))-y0;
  const w=Math.max(2,Math.round(sw*scale)),h=Math.max(2,Math.round(sh*scale));
  const tmp=surface(canvas,w,h),tmpCtx=tmp.getContext('2d',{willReadFrequently:true});
  tmpCtx.fillStyle='#fff';tmpCtx.fillRect(0,0,w,h);
  tmpCtx.imageSmoothingQuality='high';
  tmpCtx.drawImage(canvas,x0,y0,sw,sh,0,0,w,h);
  const pixels=tmpCtx.getImageData(0,0,w,h).data;
  tmp.width=tmp.height=1;
  const [a,b,c,d]=pp.map(([x,y])=>[(x-x0)*w/sw,(y-y0)*h/sh]);
  const q=b[0]-c[0],r=d[0]-c[0],s=a[0]-b[0]+c[0]-d[0];
  const l=b[1]-c[1],m=d[1]-c[1],n=a[1]-b[1]+c[1]-d[1];
  const det=q*m-r*l;
  if(!Number.isFinite(det)||Math.abs(det)<1e-7)throw Error('crop');
  const g=(s*m-r*n)/det, j=(q*n-s*l)/det;
  const ax=b[0]*(1+g)-a[0], bx=d[0]*(1+j)-a[0];
  const ay=b[1]*(1+g)-a[1], by=d[1]*(1+j)-a[1];
  const img=ctx.createImageData(ow,oh),data=img.data;
  for(let y=0,i=0;y<oh;y++) {
    const v=(y+.5)/oh, xRow=bx*v+a[0], yRow=by*v+a[1], zRow=1+j*v;
    for(let x=0;x<ow;x++,i+=4) {
      const u=(x+.5)/ow, z=1/(zRow+g*u);
      const sx=clip((xRow+ax*u)*z-.5,w-1),sy=clip((yRow+ay*u)*z-.5,h-1);
      const ix=Math.min(w-2,sx|0),iy=Math.min(h-2,sy|0),dx=sx-ix,dy=sy-iy;
      const base=(iy*w+ix)*4, down=base+w*4;
      for(let k=0;k<3;k++)data[i+k]=
        ((1-dx)*pixels[base+k]+dx*pixels[base+4+k])*(1-dy)+
        ((1-dx)*pixels[down+k]+dx*pixels[down+4+k])*dy;
      data[i+3]=255;
    }
  }
  ctx.putImageData(img,0,0);
  return out;
}
