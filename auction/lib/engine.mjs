import {cards, people, HOLD, current, minimum, shipping, due, store, products} from "./cards.mjs";

import {simulateSapo, testOrder} from "./sapo.mjs";
export class RuleError extends Error {}
function ensure(ok,reason) { if(!ok) throw new RuleError(reason); }
const uid=()=>crypto.randomUUID();
const money=(x,max=1000000000)=>Number.isSafeInteger(x)&&x>0&&x<=max;
const actorOK=a=>Number.isInteger(a)&&a>=0&&a<people.length;
function move(s,actor,change,kind,now,lot=null,ref=null) {
  const left=s.users[actor]+change;
  ensure(Number.isSafeInteger(left)&&left>=0,"Số dư khả dụng không đủ.");
  s.users[actor]=left;
  s.ledger.unshift({id:uid(),actor,change,kind,now,lot:lot?.id,name:lot?.item.name,ref,left});
}
function makeLot(item,start,step,end) {
  return {id:uid(),item,start,step,end,status:"open",entries:{},qr:{},bids:[]};
}
function simulateReceipt(s,q,t,scenario){
  const result=simulateSapo({...q,testOrder:q.testOrder??testOrder(),created:q.created??t},t,scenario);
  const messages={
    pending:"Chưa có giao dịch thành công. Chưa ghi nhận cọc.",
    amount:"Sai số tiền chuyển. Cần đối chiếu trước khi ghi nhận.",
    time:"Giao dịch ngoài hạn QR. Cần đối chiếu thủ công.",
    order:"Mã đơn không khớp. Chưa ghi nhận cọc.",
    refund:"Giao dịch có khoản hoàn. Cần kiểm tra thủ công.",
    multiple:"Có nhiều giao dịch cho một đơn. Cần kiểm tra thủ công."
  };
  ensure(result.status==="matched",messages[result.reason]??"Giao dịch thử chưa khớp.");
  s.demoReceipts??={};
  ensure(!s.demoReceipts[result.transactionId],"Giao dịch thử này đã được dùng.");
  s.demoReceipts[result.transactionId]={...result,ref:q.id};
  return result.transactionId;
}
function lock(s,l,a,source,t,ref) {
  ensure(!l.entries[a],"Bạn đã cọc cho phiên này.");
  if(source==="qr")move(s,a,HOLD,"Nhận cọc qua QR",t,l,ref);
  move(s,a,-HOLD,"Giữ cọc",t,l,ref);
  l.entries[a]={source,time:t,state:"held",ref};
  delete l.qr[a];
}
function canBid(l,a,p,prev) {
  ensure((l.bids[0]?.id??null)===prev,"Giá đã thay đổi. Bạn xem lại giá mới nhé.");
  ensure(l.bids[0]?.actor!==a,"Bạn đang dẫn đầu.");
  ensure(money(p)&&p>=minimum(l)&&(p-l.start)%l.step===0,"Giá chưa đúng bước hoặc thấp hơn giá tối thiểu.");
}
function place(l,a,p,t) {
  l.bids.unshift({id:uid(),actor:a,price:p,time:t});
  if(l.end-t<=30000) l.end+=30000;
}
function close(s,l,t,cancel=false) {
  ensure(l.status==="open","Phiên này đã đóng.");
  const first=cancel?null:l.bids[0];
  l.status=cancel?"cancelled":first?"won":"empty";
  l.closed=t;
  l.qr={};
  for(const [key,entry] of Object.entries(l.entries)){
    const a=Number(key);
    if(first?.actor===a){
      const used=Math.min(HOLD,first.price);
      entry.state="applied";
      move(s,a,0,"Trừ cọc vào giá thắng",t,l,entry.ref);
      if(used<HOLD)move(s,a,HOLD-used,"Hoàn cọc dư",t,l,entry.ref);
      l.bill={actor:a,applied:used,due:due(l),status:due(l)?"pending":"covered",created:t};
    }else{
      entry.state="returned";
      move(s,a,HOLD,cancel?"Hoàn cọc do hủy phiên":"Hoàn cọc cuối phiên",t,l,entry.ref);
    }
  }
}
export function advance(s,t) {
  let changed=false;
  for(const l of s.lots){
    if(l.status!=="open")continue;
    if(t>=l.end){close(s,l,l.end);changed=true;continue;}
    for (const [key,q] of Object.entries(l.qr)) if(t>=q.expires) {delete l.qr[key];changed=true;}
  }
  return changed;
}
export function seed(t) {
  const s={epoch:uid(),users:[0,0,0],ledger:[],requests:[],lots:[]};
  [500000,2000000,2000000].forEach((v,a)=>move(s,a,v,"Số dư đầu kỳ",t-7200000));
  const starts=[[200000,10000,24,6],[100000,5000,41,5],[80000,10000,66,4],[300000,10000,90,8],[150000,5000,128,3],[50000,5000,182,0]];
  for(const [i,[start,step,min,n]] of starts.entries()){
    s.lots.push(makeLot(cards[i],start,step,t+min*60000));
  }
  for(let i=0;i<8;i++)for(const [j,l] of s.lots.entries()){
    let n=starts[j][3];
    if(i<8-n)continue;
    const time=t-(8-i)*106000+j*7500,a=1+(i+j)%2;
    if(!l.entries[a])lock(s,l,a,"wallet",time,uid());
    place(l,a,minimum(l),time);
  }
  return s;
}
function itemFor(c) {
  if(Number.isInteger(c.card)&&cards[c.card])return cards[c.card];
  const p=c.product;
  ensure(p&&typeof p.name==="string"&&p.name.trim()&&p.name.length<=170&&typeof p.link==="string"&&p.link.startsWith(store+"/")&&/^[a-zA-Z0-9_-]+$/.test(p.link.slice(store.length+1)),"Sản phẩm SCM chưa hợp lệ.");
  const saved=products.find(d=>d.link===p.link&&d.image===p.image);
  if(saved)return saved;
  ensure(typeof p.image==="string"&&p.image.length<700&&/^https:\/\/(?:[a-z0-9-]+\.)*(?:dktcdn\.net|sapocdn\.net|sapofiles\.net|scmhobbystore\.com)\//i.test(p.image),"Ảnh phải thuộc cửa hàng hoặc CDN của Sapo.");
  return {name:p.name.trim(),image:p.image,link:p.link,info:"SCM Hobby Store · Sản phẩm trên Sapo",sport:/barcelona|bóng đá/i.test(p.name)?"Bóng đá":/bóng rổ/i.test(p.name)?"Bóng rổ":"Sản phẩm"};
}
// Executes only in the isolated sandbox. Never accept a browser confirmation as a bank payment.
export function apply(s,c,t) {
  ensure(c&&typeof c==="object"&&actorOK(c.actor),"Hồ sơ thử chưa hợp lệ.");
  ensure(c.epoch===s.epoch,"Phòng thử đã được tạo lại. Hãy tải lại trang.");
  const a=c.actor;
  if(c.type==="reset"){Object.assign(s,seed(t));return;}
  if(c.type==="create"){
    ensure(money(c.start)&&money(c.step)&&Number.isInteger(c.minutes)&&c.minutes>=1&&c.minutes<=10080,"Kiểm tra lại giá, bước giá và thời gian từ 1 đến 10.080 phút.");
    s.lots.unshift(makeLot(itemFor(c),c.start,c.step,t+c.minutes*60000));return;
  }
  if(c.type==="fund"){
    ensure(money(c.amount,10000000),"Mỗi lần nạp thử tối đa 10 triệu đồng.");
    move(s,a,c.amount,"Nạp tiền thử",t);return;
  }
  if(c.type==="withdraw"){
    ensure(money(c.amount),"Số tiền rút không hợp lệ.");
    const id=uid();
    move(s,a,-c.amount,"Giữ tiền chờ rút",t,null,id);
    s.requests.unshift({id,actor:a,amount:c.amount,status:"pending",now:t});return;
  }
  if(["approve","reject","sent","revoke"].includes(c.type)){
    const r=s.requests.find(x=>x.id===c.request);
    ensure(r&&((r.status==="pending"&&(c.type==="approve"||c.type==="reject"||(c.type==="revoke"&&r.actor===a)))||(r.status==="approved"&&["sent","reject"].includes(c.type))),"Yêu cầu không thể xử lý ở trạng thái này.");
    r.status={approve:"approved",reject:"rejected",sent:"sent",revoke:"revoked"}[c.type];
    r.changed=t;
    if(["reject","revoke"].includes(c.type))move(s,r.actor,r.amount,"Trả lại tiền chờ rút",t,null,r.id);
    if(c.type==="sent")move(s,r.actor,0,"Đã chi tiền thử",t,null,r.id);
    return;
  }
  const l=s.lots.find(x=>x.id===c.lot);
  ensure(l,"Không có phiên đấu giá này.");
  if(c.type==="pay"){
    ensure(l.status==="won"&&l.bill.actor===a&&["covered","pending"].includes(l.bill.status),"Bạn không có khoản nào cần thanh toán ở phiên này.");
    ensure(["keep","ship"].includes(c.method),"Chọn hình thức nhận hàng.");
    const fee=shipping(l,c.method);
    const total=fee+l.bill.due;
    ensure(c.amount===total,"Tổng tiền đã thay đổi.");
    if(total){
      const id=simulateReceipt(s,{amount:total,created:l.bill.created,expires:Number.MAX_SAFE_INTEGER,id:l.id},t,"ok");
      l.bill.testReceipt=id;
      move(s,a,total,"Nhận thanh toán QR thử",t,l,id);
    }
    move(s,a,-total,"Thanh toán giá còn lại và phí giao hàng",t,l);
    Object.assign(l.bill,{status:"paid",amount:total,method:c.method,fee,paidAt:t});return;
  }
  ensure(l.status==="open"&&t<l.end,"Phiên này đã kết thúc.");
  if(c.type==="close"||c.type==="cancel"){if("expected" in c)ensure(c.expected===(l.bids[0]?.id??null),"Giá đã thay đổi. Hãy xem lại phiên.");close(s,l,t,c.type==="cancel");return;}
  if(c.type==="confirmQR"){
    const q=l.qr[a];
    ensure(q&&q.id===c.ticket&&t<q.expires&&q.amount===HOLD&&!l.entries[a],"QR đã hết hạn hoặc đã sử dụng.");
    const receipt=simulateReceipt(s,q,t,c.scenario);
    lock(s,l,a,"qr",t,q.id);
    l.entries[a].testReceipt=receipt;
    if((l.bids[0]?.id??null)===q.prev)place(l,a,q.price,t);
    return;
  }
  if(c.type==="discardQR"){
    ensure(l.qr[a]&&l.qr[a].id===c.ticket,"Mã QR đã thay đổi.");
    delete l.qr[a];return;
  }
  ensure(["bid","qr"].includes(c.type),"Thao tác không được hỗ trợ.");
  canBid(l,a,c.price,c.prev);
  if(c.type==="qr"){
    ensure(!l.entries[a],"Đã giữ cọc. Bạn có thể trả giá trực tiếp.");
    const q=l.qr[a];
    if(!q||q.prev!==c.prev||q.price!==c.price||t>=q.expires)
      l.qr[a]={id:uid(),testOrder:testOrder(),created:t,price:c.price,prev:c.prev,expires:Math.min(t+300000,l.end),amount:HOLD};
    return;
  }
  if(!l.entries[a]){
    ensure(c.wallet===true,"Cần chọn nguồn cọc trước khi tham gia.");
    lock(s,l,a,"wallet",t,uid());
  }
  place(l,a,c.price,t);
}
