import {test} from 'node:test';
import assert from 'node:assert/strict';
import {cardBounds} from './auction/card-crop.js';

function sample(w,h,rect,paper=230,noise=0,tilt=0){
 const data=new Uint8ClampedArray(w*h*4);
 let seed=37;
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){
  const off=4*(w*y+x);
  const rx=x-tilt*(y-h/2),ry=y+tilt*(x-w/2);
  const inside=rect&&rx>=rect[0]&&ry>=rect[1]&&rx<rect[2]&&ry<rect[3];
  seed=(seed*16807)%2147483647;
  const v=inside?128:paper+(seed%251-125)*noise/125;
  data[off]=inside?200:v;data[off+1]=inside?60:v;data[off+2]=v;data[off+3]=255
 }
 return {data,width:w,height:h}
}
test('keeps every outer corner on light, dark, noisy and slightly tilted backgrounds',()=>{
 for(const [w,h,rect,paper,noise,tilt] of [
  [360,360,[76,33,282,326],252,0,0],
  [320,380,[54,45,259,340],30,9,0],
  [380,300,[28,48,329,260],192,5,.07],
  [380,240,[30,11,339,232],235,13,-.04],
  [316,340,[70,33,266,314],185,5,-.09]]){
  const thumb=sample(w,h,rect,paper,noise,tilt);
  const bound=cardBounds(thumb);
  assert.ok(bound,'Expected an outer frame for '+rect);
  const [l,t,r,b]=bound;
  assert.ok((r-l)*(b-t)<.91);
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){
   if(thumb.data[4*(w*y+x)+1]!==60)continue;
   assert.ok(x>=l*w&&x<r*w&&y>=t*h&&y<b*h,'Clipped a card corner at '+[x,y,tilt,bound])
  }
 }
});
test('does not guess on flat, tiny, already cropped, excessively narrow or noisy images',()=>{
 for(const image of [sample(356,300,null),sample(36,36,[4,4,25,34]),
  sample(360,360,[1,1,359,359]),sample(350,350,[121,22,226,325]),
  sample(360,300,null,130,93)])assert.equal(cardBounds(image),null)
});
test('retains the translucent slab and the side label on a horizontal card',()=>{
 const img=sample(380,275,null,250);
 function rect(x,y,w,h,rgb){
  for(let j=y;j<y+h;j++)for(let i=x;i<x+w;i++)img.data.set(rgb,4*(j*img.width+i))
 }
 rect(32,43,318,187,[235,235,235]);
 rect(46,55,50,159,[91,95,100]);
 rect(49,57,42,42,[12,12,12]);
 rect(109,55,227,159,[0,112,189]);
 const [l,t,r,b]=cardBounds(img);
 assert.ok(l*380<32&&r*380>350&&t*275<43&&b*275>230)
});
test('asks for manual review on an off-centre inner frame',()=>{
 assert.equal(cardBounds(sample(350,300,[105,25,324,278])),null)
});
test('builds one UTF-8 ZIP without changing retained image data',async()=>{
 const {photoZip}=await import('./auction/card-crop.js');
 const files=['a.jpg','mặt sau.png','card.webp'].map(name=>({name,blob:new Blob(['123456789'])}));
 const z=Buffer.from(await (await photoZip(files)).arrayBuffer());
 assert.equal(z.readUInt32LE(0),0x04034b50);
 assert.equal(z.readUInt32LE(14),0xcbf43926);
 assert.equal(z.readUInt32LE(z.length-22),0x06054b50);
 assert.equal(z.readUInt16LE(z.length-12),3);
 let i=z.readUInt32LE(z.length-6);
 for(const {name} of files){
  assert.equal(z.readUInt32LE(i),0x02014b50);
  const n=z.readUInt16LE(i+28),j=z.readUInt32LE(i+42)+30+n;
  assert.equal(z.subarray(i+46,i+46+n).toString(),name);
  assert.equal(z.subarray(j,j+9).toString(),'123456789');
  i+=46+n
 }
 assert.equal(i,z.length-22)
});
