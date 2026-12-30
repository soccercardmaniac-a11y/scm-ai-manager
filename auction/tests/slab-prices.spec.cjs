/* Synthetic catalogues only. No real Sapo or SCM requests. */
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),{chromium}=require('playwright');
const read=name=>fs.readFileSync(__dirname+'/../'+name,'utf8');
const headers={'access-control-allow-origin':'https://shop.test','access-control-allow-methods':'POST,OPTIONS','access-control-allow-headers':'content-type'};
const proof={fresh:true};
const draft=k=>({id:'d'+k,stockCode:'S'+k,name:'Slab '+k+' <b id="hack">',price:null,allowOffers:true,version:1,locked:false,photo:''});
const partner=()=>({role:'partner',name:'Kho thẻ',kind:'single',categories:['single-cards'],lots:[],products:[],drafts:[draft(1),draft(2)]});
let browser;
before(async()=>{browser=await chromium.launch({executablePath:process.env.SCM_CHROMIUM||undefined})});
after(async()=>{await browser?.close()});
async function portal(t,state=partner(),opts={}){
 const page=await browser.newPage({viewport:{width:opts.width||340,height:760},isMobile:!opts.width});
 page.setDefaultTimeout(4000);
 const calls=[],errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 t.after(async()=>{await page.close();assert.deepEqual(errors,[])});
 await page.route('**/*',route=>{
  const req=route.request(),url=new URL(req.url()),json=body=>route.fulfill({headers,json:body});
  if(opts.photos?.includes(req.url()))return opts.broken?route.abort():route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="66" height="110"><rect x="3" y="1" width="60" height="108" fill="#bbb"/><rect x="7" y="4" width="52" height="22" fill="#cef"/><rect x="7" y="30" width="52" height="75" fill="#258"/></svg>'});
  if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/dau-gia')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><div id="host"></div><script type="module">import {mount} from "/partner.js"; mount(document.querySelector("#host"),async force=>({fresh:force}))</script>'});
  if(url.pathname==='/partner.js')return route.fulfill({contentType:'text/javascript',body:read('partner.js').replace('__PARTNER_CSS__',()=>JSON.stringify(read('partner.css')))});
  if(url.pathname==='/scm/auction/partner'){
   const body=req.postDataJSON(),{op,id,visible}=body;calls.push(body);
   if(op==='view')return json(state);
   if(op==='catalogFor')return json({...state.partners[0],drafts:opts.drafts,publishedDrafts:opts.live||[]});
   if(op==='showDraftFor'&&opts.live){
    const d=opts.drafts.find(x=>x.id===id);
    opts.live.push({...d,url:'https://scmhobbystore.com/the-le'});
    opts.drafts=opts.drafts.filter(x=>x.id!==id);
    return json({saved:true,published:true})
   }
   if(op==='orders')return json({orders:[],page:1});
   if(op==='saveDraftPrices'){
    if(opts.stale)return json({error:'changed'});
    for(const row of body.rows)Object.assign(state.drafts.find(d=>d.id===row.id),row,{version:row.version+1});
    return json({saved:true})
   }
   if(op==='showDraft'){
    const d=state.drafts.find(d=>d.id===id);
    if(opts.fail===id){d.locked=true;return json({error:'review'})}
    state.drafts=state.drafts.filter(d=>d.id!==id);
    state.products.push({...d,id:'99'+id.slice(1),stage:'published',url:'/the-le',visible:true});
    return json(opts.lost===id?{error:'service'}:{saved:true,published:true})
   }
   if(op==='setVisibility'){
    if(opts.active)return json({error:'active_offer'});
    const item=state.products.find(p=>p.id===id);
    if(opts.uncertain){item.visibilityPending=true;return json({error:'review'})}
    item.visible=visible;item.visibilityPending=false;return json({saved:true,visible})
   }
  }
  errors.push(req.method()+' '+url.pathname);return route.abort()
 });
 await page.goto('https://shop.test/dau-gia?doi-tac=1');
 const button=name=>page.getByRole('button',{name,exact:true});
 if(state.role==='partner'){
  await button('Sản phẩm').click();
  await page.locator('main:not([inert]) #pane section').first().waitFor()
 }
 const publish=async()=>{
  await button('Hiện đã chọn').click();
  await button('Xác nhận đăng bán').click()
 };
 return {calls,page,button,publish,all:page.locator('#select-drafts'),list:page.locator('#price-list'),apply:button('Áp giá cho thẻ đã chọn'),save:button('Lưu giá'),show:button('Hiện đã chọn')}
}
test('Partner enters one price, pastes prices in order, overrides one, saves privately and confirms publishing',async t=>{
 const {page,calls,all,list,apply,save,show,button,publish}=await portal(t);
 const first=page.getByLabel('Giá bán · S1'),second=page.getByLabel('Giá bán · S2');
 assert.equal(await page.locator('#hack').count(),0);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await all.check();assert.ok(await show.isDisabled());
 await list.fill('75.000 ₫');await apply.click();
 assert.equal(await first.inputValue(),'75000');assert.equal(await second.inputValue(),'75000');
 await list.fill('100.000\n250,000');await apply.click();
 assert.equal(await first.inputValue(),'100000');assert.equal(await second.inputValue(),'250000');
 await first.fill('80000');await page.getByLabel('Cho phép trả giá · S2').uncheck();
 await save.click();await page.getByText(/Đã lưu giá cho 2 thẻ/).waitFor();
 assert.deepEqual(calls.at(-2),{op:'saveDraftPrices',confirm:'saveDraftPrices',proof,rows:[
  {id:'d1',version:1,price:80000,allowOffers:true},{id:'d2',version:1,price:250000,allowOffers:false}]});
 assert.ok(await all.isChecked());assert.ok(await show.isEnabled());
 await show.click();await page.getByText(/Chỉ mua ngay/).waitFor();await page.getByText(/100 g mỗi thẻ/).waitFor();await button('Quay lại').click();
 assert.ok(!calls.some(r=>r.op==='showDraft'));
 await publish();await page.getByText('Đã đăng bán 2 thẻ.').waitFor();
 assert.deepEqual(calls.filter(r=>r.op==='showDraft'),['d1','d2'].map(id=>({id,version:2,op:'showDraft',confirm:'showDraft',proof})));
 assert.equal(await page.locator('#drafts').count(),0)
});
test('Failed show keeps locked draft selected and retries only that draft at the same version',async t=>{
 const state=partner(),opts={fail:'d2',width:1100};state.drafts.forEach(d=>d.price=10000);
 const {page,calls,publish,all,apply}=await portal(t,state,opts);
 await all.check();await publish();await page.locator('#pane').getByText(/Đã xác nhận 1\/2/).waitFor();
 assert.ok(await page.getByLabel('Chọn S2').isChecked());
 assert.ok(await page.getByLabel('Giá bán · S2').isDisabled());assert.ok(await apply.isDisabled());
 opts.fail=null;await publish();await page.getByText('Đã đăng bán 1 thẻ.').waitFor();
 assert.deepEqual(calls.filter(r=>r.op==='showDraft').map(r=>[r.id,r.version]),[['d1',1],['d2',1],['d2',1]])
});
test('A missed reply is reconciled once against a visible product with the same stock code and price',async t=>{
 const state=partner();state.drafts=[{...draft(1),price:50000}];
 const {page,all,publish,calls}=await portal(t,state,{lost:'d1'});
 await all.check();await publish();await page.getByText('Đã đăng bán 1 thẻ.').waitFor();
 assert.equal(calls.filter(c=>c.op==='showDraft').length,1);
 assert.equal(calls.at(-1).op,'view')
});
test('Malformed prices, bad paste count and stale versions never publish',async t=>{
 const {page,calls,all,list,apply,save,show}=await portal(t,partner(),{stale:true});
 await all.check();
 await list.fill('5\n6\n7');await apply.click();await page.getByText(/đúng 2 dòng/).waitFor();
 for(const v of ['0','1.5','99999999999','60k','2e6']){
  await list.fill(v);await apply.click();await page.getByText(/Dòng 1 cần/).waitFor();assert.ok(await save.isDisabled())
 }
 await list.fill('1000');await apply.click();await save.click();await page.getByText(/Trạng thái vừa thay đổi/).waitFor();
 assert.ok(await show.isDisabled());assert.ok(!calls.some(r=>r.op==='showDraft'))
});
test('Published visibility requires a fresh confirmation, obeys active offers and updates storefront link',async t=>{
 const state=partner(),opts={active:true};state.drafts=[];state.products=[{id:'761',stage:'published',price:20000,name:'Slab',url:'/the-le',visible:true}];
 const {page,calls,button}=await portal(t,state,opts);
 const toggle=async name=>{await button(name).click();await page.getByRole('dialog').getByRole('button',{name,exact:true}).click()};
 await toggle('Ẩn sản phẩm');await page.getByText(/đang có đề nghị trả giá/).waitFor();
 assert.equal(await page.locator('a[href*="/the-le"]').count(),1);
 opts.active=false;await toggle('Ẩn sản phẩm');await page.getByText('Đã ẩn sản phẩm.').waitFor();
 assert.equal(await page.locator('a[href*="/the-le"]').count(),0);
 await toggle('Hiện sản phẩm');await page.getByText('Đã hiện sản phẩm.').waitFor();
 assert.equal(await page.locator('a[href*="/the-le"]').count(),1);
 assert.deepEqual(calls.filter(r=>r.op==='setVisibility'),[false,false,true].map(visible=>({id:'761',visible,op:'setVisibility',confirm:'setVisibility',proof})))
});
test('Pending visibility offers only the previous action again and suppresses the product link',async t=>{
 const state=partner(),opts={uncertain:true};
 state.drafts=[];state.products=[{id:'763',stage:'published',price:20000,name:'Slab',url:'/the-le',visible:true}];
 const {page,calls,button}=await portal(t,state,opts);
 const hide=async()=>{await button('Ẩn sản phẩm').click();await page.getByRole('dialog').getByRole('button',{name:'Ẩn sản phẩm',exact:true}).click()};
 await hide();await page.getByText('Cần xác minh · thử lại').waitFor();
 assert.equal(await page.locator('a[href*="/the-le"]').count(),0);
 opts.uncertain=false;await hide();await page.getByText('Đã ẩn sản phẩm.').waitFor();
 assert.deepEqual(calls.filter(r=>r.op==='setVisibility').map(r=>r.visible),[false,false])
});
test('Owner can inspect unpriced drafts but cannot price or publish them',async t=>{
 const state={role:'owner',partners:[{id:'25',active:true,name:'Kho',kind:'single'}],staff:[],gradingReady:true,lookupReady:true};
 const {page,calls,button}=await portal(t,state,{drafts:[draft(1),{...draft(2),photo:'https://untrusted.test/x'}]});
 await button('Xem thẻ ẩn').click();await page.getByText('Thẻ chờ đăng (2)').waitFor();
 assert.deepEqual(calls.at(-1),{op:'catalogFor',id:'25',proof});
 assert.match(await page.locator('main').innerText(),/S2/);
 assert.equal(await page.locator('input,textarea,img,#hack').count(),0);
 assert.equal(await button('Hiện đã chọn').count(),0)
});
test('Owner recovery shows stage and keeps exact partner prices, offer flag and revision',async t=>{
 const state={role:'owner',partners:[{id:'25',active:true,name:'Kho',kind:'single'}],staff:[],gradingReady:true,lookupReady:true};
 const {page,calls,button}=await portal(t,state,{live:[],drafts:[draft(1),{...draft(2),price:94000,version:5,allowOffers:false,locked:true,awaitingImage:true}]});
 await button('Xem thẻ ẩn').click();
 await page.getByText('Sapo chưa xác nhận đủ ảnh').waitFor();
 await button('Đăng 1 thẻ đã có giá').click();
 assert.equal(calls.filter(r=>r.op==='showDraftFor').length,0);
 await page.getByText(/Chỉ mua ngay/).waitFor();
 await button('Xác nhận đăng bán').click();
 await page.getByText('Thẻ đã đăng bán (1)').waitFor();
 assert.deepEqual(calls.filter(r=>r.op==='showDraftFor'),[{op:'showDraftFor',partnerId:'25',id:'d2',price:94000,version:5,allowOffers:false,confirm:'showDraftFor',proof}]);
 assert.equal(await button('Đăng thẻ đầu tiên').count(),0);
});
test('The maximum selection is 100 and auction view never exposes retail actions',async t=>{
 const state=partner();state.drafts=Array.from({length:101},(_,k)=>draft(k+1));
 const {page,all,button}=await portal(t,state);
 await all.check();
 assert.equal(await page.locator('[data-select]:checked').count(),100);
 assert.ok(await page.getByLabel('Chọn S101',{exact:true}).isDisabled());
 await button('Đấu giá').click();await page.locator('[data-id="lots"][aria-pressed=true]').waitFor();
 assert.equal(await page.locator('#drafts,[data-action=visibility]').count(),0)
});

const media='https://scm-ai-manager.onrender.com/scm/auction/media/SCM-123456ABCDEF/'+'c'.repeat(64)+'.jpg';
const sapoPhoto='https://bizweb.dktcdn.net/100/731/089/products/scm-supplies.png?v=100';
const makeItem=(props={})=>({id:'71',name:'Senny Mayulu – 2024/25 Topps Chrome UCL Wonderkids RC #WK-15 | SCM 9.5',stockCode:'SCM-A15DC8D3094C',stage:'published',visible:true,price:40000,offerVersion:1,allowOffers:true,photo:media,url:'/scm-single-1234567890abcdef',...props});
async function jpegThumb(){
 const page=await browser.newPage();
 try{
  return await page.evaluate(()=>{
   const canvas=document.createElement('canvas');
   canvas.width=36;canvas.height=52;
   return canvas.toDataURL('image/jpeg').split(',')[1]
  })
 }finally{await page.close()}
}
test('Partner sees a private JPEG thumbnail, saves a price without publishing or sending image bytes',async t=>{
 const thumb=await jpegThumb(),state=partner();
 state.drafts=[{...draft(1),thumb}];
 const {page,calls,save,show}=await portal(t,state);
 await page.getByText('Thẻ chờ đăng (1)').waitFor();
 const image=page.locator('.draft-card img');
 assert.equal(await image.getAttribute('src'),'data:image/jpeg;base64,'+thumb);
 assert.equal(await image.evaluate(async im=>{await im.decode();return im.naturalWidth}),36);
 assert.equal(await page.locator('.draft-card a').count(),0);
 await page.getByLabel('Chọn S1').check();assert.ok(await show.isDisabled());
 await page.getByLabel('Giá bán · S1').fill('34000');await save.click();
 await page.getByText(/Đã lưu giá cho 1 thẻ/).waitFor();
 assert.ok(await show.isEnabled());
 assert.equal(await image.getAttribute('src'),'data:image/jpeg;base64,'+thumb);
 assert.ok(!calls.some(c=>c.op==='showDraft'||JSON.stringify(c).includes(thumb)))
});
test('Invalid private previews never fetch a fallback photo or become markup',async t=>{
 const thumb=await jpegThumb(),state=partner();
 state.drafts=[media,'data:image/jpeg;base64,'+thumb,null,[thumb],thumb.slice(0,-4),
  thumb+'    ','/9j/'+'A'.repeat(131072)+'/9k=',thumb+'"><b id="hack">',btoa('<svg/>')].map(
   (value,k)=>({...draft(k+1),thumb:value,photo:media}));
 state.products=[makeItem({thumb:'bad',photo:media}),makeItem({id:'72',visible:false})];
 const {page}=await portal(t,state);
 assert.equal(await page.locator('.draft-card img,.product-cover img,#hack').count(),0)
});
test('Owner sees private draft and published card previews alongside existing slab covers',async t=>{
 const thumb=await jpegThumb();
 const state={role:'owner',partners:[{id:'25',active:true,name:'Kho',kind:'single'}],staff:[],gradingReady:true,lookupReady:true};
 const {page,button}=await portal(t,state,{drafts:[{...draft(1),thumb},{...draft(2),photo:media}],live:[makeItem({thumb,photo:''})],photos:[media]});
 await button('Xem thẻ ẩn').click();await page.getByText('Thẻ chờ đăng (2)').waitFor();
 assert.deepEqual(await page.locator('.draft-card img').evaluateAll(els=>els.map(im=>im.src)),['data:image/jpeg;base64,'+thumb,media]);
 assert.equal(await page.locator('.draft-card a').count(),0);
 assert.equal(await page.locator('.product-title img').getAttribute('src'),'data:image/jpeg;base64,'+thumb)
});
test('One clickable name and full slab thumbnail per product, separate from price and controls',async t=>{
 const p=makeItem(),q=makeItem({id:'72',name:'Phụ kiện & hộp <b id="hack">',stockCode:'',url:'/scm-supplies-22',photo:sapoPhoto});
 const {page}=await portal(t,{...partner(),drafts:[],products:[p,q]},{photos:[media,sapoPhoto]});
 for(const entry of [p,q]){
  const link=page.getByRole('link',{name:entry.name,exact:true});
  await link.waitFor();
  assert.equal(await link.getAttribute('href'),'https://scmhobbystore.com'+entry.url);
  assert.equal(await link.getAttribute('target'),'_blank');
  assert.match(await link.getAttribute('rel'),/noopener/);
  const img=link.locator('img');await img.waitFor();
  assert.equal(await img.getAttribute('src'),entry.photo);
  assert.equal(await img.evaluate(im=>getComputedStyle(im).objectFit),'contain');
 }
 assert.equal(await page.locator('#hack,.product-actions a,.product-title button,.product-title input').count(),0);
 assert.equal(await page.locator('.product-row a').count(),2);
 for(const width of [320,390,768,1260]){
  await page.setViewportSize({width,height:830});
  const checks=await page.locator('.product-row').evaluateAll(rows=>rows.map(row=>{
   const title=row.querySelector('a'),im=row.querySelector('img'),box=im.getBoundingClientRect(),head=title.getBoundingClientRect(),act=row.querySelector('.product-actions').getBoundingClientRect();
   return document.documentElement.scrollWidth<=innerWidth&&box.right<=head.left&&
     (act.left>=head.right||act.top>=box.bottom)&&im.naturalHeight>0&&
     im.getRootNode().elementFromPoint(box.x+8,box.y+12)?.closest('a')===title
  }));
  assert.deepEqual(checks,[true,true],'click target at '+width)
 }
});
test('Hidden, uncertain and unsafe URLs stay unlinked and lost covers fall back without broken images',async t=>{
 const items=[makeItem({visible:false}),makeItem({id:'72',visibilityPending:true}),
  makeItem({id:'73',url:'https://example.org/photos',photo:'https://bizweb.dktcdn.net/other/products/claim.png'}),
  makeItem({id:'74',stage:'uploading',photo:'https://other.invalid/'+media})];
 const {page}=await portal(t,{...partner(),drafts:[],products:items},{photos:[media],broken:true});
 await page.locator('.product-cover img').first().waitFor({state:'detached'});
 assert.equal(await page.locator('.product-cover svg').count(),4);
 assert.equal(await page.locator('.product-row a, .product-row img').count(),0);
 assert.equal(await page.getByRole('button',{name:'Hiện sản phẩm'}).count(),1)
});
test('Owner sees the same clickable cover and name for published slabs only',async t=>{
 const p=makeItem(),state={role:'owner',partners:[{id:'25',active:true,name:'Kho',kind:'single'}],staff:[],gradingReady:true,lookupReady:true};
 const {page,button}=await portal(t,state,{live:[p],drafts:[],photos:[media]});
 await button('Xem thẻ ẩn').click();
 const link=page.getByRole('link',{name:p.name,exact:true});
 assert.equal(await link.locator('img').getAttribute('src'),media);
 assert.equal(await link.getAttribute('href'),'https://scmhobbystore.com'+p.url);
});
