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
