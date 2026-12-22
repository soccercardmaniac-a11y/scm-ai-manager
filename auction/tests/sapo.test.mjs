import test from "node:test";
import assert from "node:assert/strict";
import {apply,seed} from "../lib/engine.mjs";
import {checkSapo, readSapoPayment} from "../lib/sapo.mjs";

const t=Date.now();
const b={orderId:"206812",gateway:"TEST",amount:20000,start:t-2000,end:t+300000};
const order={id:206812,total_price:"20000.00",currency:"VND",cancelled_on:null,closed_on:null,financial_status:"paid"};
const tx={order_id:206812,id:19000000003,created_on:new Date(t-1000).toISOString(),kind:"sale",status:"success",currency:"VND",amount:"20000.00",gateway:"TEST"};

test("Chỉ nhận đúng một sale hoặc capture đã thành công, đúng mã, cổng, tiền, giờ, VND",()=>{
 for(const kind of ["sale","capture"])assert.equal(checkSapo(b,order,[{...tx,kind}],t).status,"matched");
 for(const bad of [{kind:"authorization"},{kind:"refund"},{kind:"void"},{status:"pending"},{order_id:206813},{amount:"020000"},{amount:"20000.01"},{amount:0},{amount:20001},{amount:"2e4"},{gateway:"cash"},{currency:"USD"},{created_on:""},{created_on:new Date(t+10).toISOString()},{id:null}])
    assert.equal(checkSapo(b,order,[{...tx,...bad}],t).status,"review");
});
test("Đơn hủy, chưa hoàn tất, đảo giao dịch và trùng khoản phải đối chiếu",()=>{
 for(const bad of [{id:0},{total_price:"20001"},{currency:"USD"},{financial_status:"pending"},{closed_on:"closed"},{cancelled_on:"cancel"}])
   assert.equal(checkSapo(b,{...order,...bad},[tx],t).status,"review");
 for(const kind of ["refund","void","sale","capture"])assert.equal(checkSapo(b,order,[tx,{...tx,id:7,kind}],t).status,"review");
 assert.equal(checkSapo(b,order,[tx],b.end).status,"review");
});
test("Trình tra cứu dùng đúng hai đường dẫn đơn và giao dịch, bỏ qua dữ liệu cá nhân",async()=>{
 const paths=[];
 const testGet=async(path,params)=>{paths.push(path);assert.doesNotMatch(params.fields,/email|address|customer|phone/);return path.endsWith("transactions.json")?{transactions:[tx]}:{order};};
 assert.equal((await readSapoPayment(testGet,b,()=>t)).status,"matched");
 assert.deepEqual(paths,["orders/206812.json","orders/206812/transactions.json"]);
 assert.equal((await readSapoPayment(testGet,{...b,orderId:"invalid"})).status,"review");assert.equal(paths.length,2);
 assert.equal((await readSapoPayment(()=>{throw Error("timeout")},b)).status,"review");
});
for(const scenario of ["short","other","pending","refund","late","repeat"]){
 test("Không ghi cọc hoặc trả giá khi mô phỏng "+scenario,()=>{
  const s=seed(t),l=s.lots[0],c={actor:0,epoch:s.epoch,lot:l.id,price:260000,prev:l.bids[0].id};
  apply(s,{...c,type:"qr"},t);
  const ticket=l.qr[0].id;
  const before=JSON.stringify(s);
  assert.throws(()=>apply(s,{...c,type:"confirmQR",ticket,scenario},t+1000));
  assert.equal(JSON.stringify(s),before);
  apply(s,{...c,type:"confirmQR",ticket,scenario:"ok"},t+2000);
  assert.equal(Object.keys(s.demoReceipts).length,1);
  assert.equal(l.bids.length,7);
 });
}
test("Chốt sớm phải khớp giá đã nhìn thấy trước khi xác nhận",()=>{
 const s=seed(t),l=s.lots[0],c={actor:0,epoch:s.epoch,lot:l.id,price:260000,prev:l.bids[0].id};
 apply(s,{...c,type:"bid",wallet:true},t);assert.throws(()=>apply(s,{...c,type:"close",expected:c.prev},t));
 assert.equal(l.status,"open");
});