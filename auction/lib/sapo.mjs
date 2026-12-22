// Server-only. The order binding MUST come from authenticated checkout creation,
// never from a visitor, web form, screenshot, or an unverified webhook body.
// https://support.sapo.vn/transaction — successful sale or capture, never a plain authorization.
const id=v=>((typeof v==="string"&&/^[1-9][0-9]{0,19}$/.test(v))||(Number.isSafeInteger(v)&&v>0))?String(v):null;
function vnd(input){
  if(typeof input==="string"&&!/^(0|[1-9][0-9]{0,14})([.]0{1,2})?$/.test(input))return null;
  if(!["number","string"].includes(typeof input))return null;
  const n=Number(input);
  return Number.isSafeInteger(n)&&n>=0?n:null;
}
const review=reason=>({status:"review",reason});
function validBinding(b){
 return !!(b && id(b.orderId) && typeof b.gateway==="string" && b.gateway.trim() &&
  Number.isSafeInteger(b.amount)&&b.amount>0&&Number.isSafeInteger(b.start)&&Number.isSafeInteger(b.end)&&b.end>b.start);
}
export function checkSapo(b,order,rows,now){
 if(!validBinding(b)||!order||id(order.id)!==id(b.orderId))return review("order");
 if(order.cancelled_on!==null||order.closed_on!==null)return review("closed");
 if(order.currency!=="VND"||vnd(order.total_price)!==b.amount)return review("total");
 if(!Array.isArray(rows)||rows.some(r=>!r||!id(r.id)||id(r.order_id)!==id(b.orderId)))return review("order");
 if(rows.some(r=>["refund","void"].includes(r.kind)))return review("refund");
 if(rows.some(r=>!["capture","sale","authorization"].includes(r.kind)||!["success","pending","error","failure"].includes(r.status)))return review("unknown");
 const ok=rows.filter(r=>["capture","sale"].includes(r.kind)&&r.status==="success");
 if(!ok.length&&order.financial_status==="pending")return {status:"waiting",reason:"pending"};
 if(ok.length!==1||rows.some(r=>["capture","sale"].includes(r.kind)&&r.status==="pending"))return review("multiple");
 if(order.financial_status!=="paid")return review("unpaid");
 const r=ok[0];
 if(r.gateway!==b.gateway)return review("gateway");
 if(vnd(r.amount)!==b.amount||r.currency!=="VND")return review("amount");
 const time=typeof r.created_on==="string"&&/(Z|[+-]\d\d:\d\d)$/.test(r.created_on)?Date.parse(r.created_on):NaN;
 if(!Number.isSafeInteger(now)||!Number.isFinite(time)||time<b.start||time>=b.end||time>now||now>=b.end)return review("time");
 return {status:"matched",orderId:id(b.orderId),transactionId:id(r.id),amount:b.amount,at:time};
}
// Read-only adapter for a future trusted server binding. No credentials in this Site.
// A match alone never allocates money. It requires an existing server-side payment
// intent, verified account ownership, a unique receipt and an atomic ledger commit.
export async function readSapoPayment(getAdmin,b,clock=Date.now){
 if(!validBinding(b))return review("order");
 const base="orders/"+id(b.orderId);
 try{
   const first=await getAdmin(base+".json",{fields:"id,financial_status,total_price,currency,cancelled_on,closed_on"});
   if(id(first?.order?.id)!==id(b.orderId))return review("order");
   const second=await getAdmin(base+"/transactions.json",{fields:"id,order_id,amount,kind,gateway,status,created_on,currency"});
   return checkSapo(b,first.order,second?.transactions,clock());
 }catch{return review("connection");}
}

// Sandbox only. Test records are built on the server, never sent to Sapo.
export function simulateSapo(q,t,scenario="ok"){
 const b={orderId:q.testOrder,amount:q.amount,start:q.created,end:q.expires,gateway:"SCM-QR-DEMO"};
 const order={id:b.orderId,total_price:q.amount,financial_status:"paid",cancelled_on:null,closed_on:null,currency:"VND"};
 const tx={id:q.testOrder,order_id:b.orderId,kind:"sale",gateway:b.gateway,amount:q.amount,status:"success",currency:"VND",created_on:new Date(t).toISOString()};
 const rows=[tx];
 switch(scenario){
   case "ok":break;
   case "short":tx.amount-=1000;break;
   case "late":tx.created_on=new Date(q.expires).toISOString();break;
   case "other":tx.order_id="1";break;
   case "refund":rows.push({...tx,id:"2",kind:"refund"});break;
   case "pending":tx.status="pending";order.financial_status="pending";break;
   case "repeat":rows.push({...tx,id:"3"});break;
   default:return review("unknown");
 }
 return checkSapo(b,order,rows,t);
}
export function testOrder(){
 const pair=crypto.getRandomValues(new Uint32Array(2));
 return String((BigInt(pair[0])<<32n)+BigInt(pair[1]) + 100n);
}
