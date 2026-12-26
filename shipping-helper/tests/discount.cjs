const test = require('node:test'), assert = require('node:assert/strict');
const {vnd,saving,best}=require('../discount');
test('Vietnamese currency, fixed and capped percent',()=>{
  for(const value of ['20 000 đ','20,000 VND','20.000 VNĐ','20000₫']) assert.equal(vnd(value),20000);
  assert.equal(saving('Giảm 7.000đ cho đơn tối thiểu 30.000đ'),7000);
  assert.equal(saving('Giảm 25% tối đa 10.000đ',20000),5000);
  assert.equal(saving('Giảm 25% tối đa 10.000đ',60000),10000);
  assert.equal(saving('Giảm ngay 45.000đ',30000),30000);
});
test('Ambiguity and threshold wording must not count as savings',()=>{
  for (const s of ['Giảm 20%','Giảm tối đa 20.000đ','Giảm đến 90.000đ','Đơn tối thiểu 70.000đ','Giảm 2.2đ','Giảm 10.000đ hoặc giảm 20.000đ','Giảm 15.000đ Không đủ điều kiện','Giảm 25% tối đa 10.000đ','Giảm 30K']) assert.equal(saving(s),null,s);
  assert.equal(saving('Giảm 10% tối đa 10K',100000),null);
});
test('A valid best code requires every available offer to be comparable',()=>{
  const rows=[{text:'Giảm 30.000đ',disabled:true},{text:'Giảm 50% tối đa 12.000đ',eligible:true},{text:'Giảm 11.000đ',eligible:true}];
  assert.equal(best(rows,30000).value,12000);
  assert.equal(best(rows,20000).value,11000);
  assert.equal(best(rows,null),null);
  assert.equal(best([...rows,{text:'Giảm 99.000đ'}],30000),null);
});
const {pickupOffers}=require('../discount');
const rank=(...texts)=>pickupOffers(texts.map(text=>({text})),22000);
test('SPX pickup ranks by final fee, stable ties, caps, local currency and minimum spend',()=>{
 assert.deepEqual(rank(
  'SMALL - Giảm 15% cho đơn từ 18.000Đ',
  'FLAT - Đồng giá 16.000Đ - Gói NSS',
  'CAP - Giảm 50% tối đa ₫6.000 cho đơn từ ₫22.000',
  'HIGH - Giảm 90% từ 22.001đ',
  'EQUAL - Đồng giá 22.000đ',
  'CODE_20% - Giảm 20% cho đơn từ 22.000Đ',
  'DROP - Giảm 9.000Đ đơn Gửi Tại Điểm Dịch Vụ',
  'FIX – Giảm 5.000₫ cho đơn tối thiểu 18,000 VND',
  'OVER - Giảm 13.000đ - Không đủ điều kiện',
  'BAD - Giảm 90% khi gửi tại bưu cục'
 ),[
  {index:1,code:'FLAT',discount:6000,total:16000},
  {index:2,code:'CAP',discount:6000,total:16000},
  {index:7,code:'FIX',discount:5000,total:17000},
  {index:5,code:'CODE_20%',discount:4400,total:17600},
  {index:0,code:'SMALL',discount:3300,total:18700}
 ]);
 assert.deepEqual(rank('F - Giảm 30% cho đơn từ 35.000đ'),[]);
 assert.deepEqual(rank('V - Giảm 100%'),[{index:0,code:'V',discount:22000,total:0}]);
 assert.deepEqual(rank('A - Giảm 20% cho đơn từ ₫22.000 (tối đa 3.000Đ)'),[{index:0,code:'A',discount:3000,total:19000}]);
});
test('Unknown eligibility, ambiguous codes and malformed currency fail closed',()=>{
 for(const row of ['X - Giảm 20% tối đa 10K','???','X - Giảm 10.000đ nếu mua 3 món','X - Giảm 2.5Đ',
  'X - Giảm 3000đ hoặc 50%','X - Giảm 30% cho đơn từ 18k','<test> - giảm 80%','LOW - Giảm 10%',
  'X - Giảm 10% tối đa 5.000đ tối đa 7.000đ','X - Giảm 20% cho đơn từ 20.000₫ cho đơn từ 22.000₫']){
  assert.equal(rank('LOW - Giảm 5%',row),null,row);
 }
});
