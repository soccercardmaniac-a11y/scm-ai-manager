'use strict';
const base='https://scmgroup.mysapo.net/admin/';
const endpoint='https://scm-ai-manager.onrender.com/scm/auction/spx/redeem';
const failure=message=>({ok:false,message});
const wait=n=>new Promise(resolve=>setTimeout(resolve,n));
async function exchange(action,ticket){
 const res=await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({action,ticket}),credentials:'omit',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer'});
 if(!res.ok)throw Error('stale');
 return res.json()
}
async function ready(id){
 for(let n=0;n<32;n++){
  try{if((await chrome.tabs.sendMessage(id,{action:'ready'},{frameId:0}))?.ok)return}catch{}
  await wait(300)
 }
 throw Error('tab')
}
const send=(tab,msg)=>chrome.tabs.sendMessage(tab,msg,{frameId:0});
async function clearPreview(k){
 const prev=(await chrome.storage.session.get(k))[k];
 if(!prev)return;
 await chrome.storage.session.remove(k);
 if(!prev.order||!prev.tab||prev.until<Date.now()-600000)return;
 try{
  const result=await send(prev.tab,{...prev,action:'discard'});
  if(result?.ok&&(await chrome.tabs.get(prev.tab)).active===false)await chrome.tabs.remove(prev.tab)
 }catch{} // Keep any preview we cannot positively identify.
}
async function run(req,source){
 const {action,ticket}=req;
 const info=await exchange(action,ticket);
 if(!/^[1-9][0-9]{0,18}$/.test(info.order)||!/^[a-f0-9]{32}$/.test(info.binding))throw Error();
 const url=base+'orders/'+info.order+'#scm-spx-desk-'+info.binding;
 const k='spx.'+source;
 if(action==='book'){
  const state=(await chrome.storage.session.get(k))[k];
  if(!state||state.until<=Date.now()||state.quoteId!==info.quoteId||state.total!==info.total||
     state.grams!==info.grams||state.binding!==info.binding||state.order!==info.order||state.goods!==info.goods||
     JSON.stringify(state.dimensions)!==JSON.stringify(info.dimensions??null))
      return {...failure('Báo giá đã thay đổi. Lấy lại cước trước khi tạo vận đơn.'),cancelled:true};
  const tab=state.tab;
  const answer=await send(source,{action:'confirmSPX',order:info.order,total:info.total,grams:info.grams,
    syncSapo:info.syncSapo===true,orderCount:info.orderCount});
  if(answer?.ok!==true)return {...failure('Đã dừng trước khi gửi. Lấy lại báo giá để tiếp tục.'),cancelled:true};
  const {arm,...details}=info;
  const verified=await send(tab,{action:'verify',...details});
  if(!verified?.ok)return {...failure('Thông tin trên Sapo đã thay đổi. Vui lòng lấy lại cước.'),cancelled:true};
  await chrome.storage.session.remove(k);
  // Consume once, rechecking the paid order set and acquiring the server lock before a single click.
  if((await exchange('arm',arm)).armed!==true)throw Error();
  return send(tab,{action:'submit',...details})
 }
 if(action==='quote')await clearPreview(k);
 const tab=(await chrome.tabs.create({url,active:action==='print'})).id;
 await ready(tab);
 if(action==='quote'){
  const out=await send(tab,{action,...info});
  if(!out?.ok)return out;
  await chrome.storage.session.set({[k]:{tab,binding:info.binding,quoteId:info.quoteId,total:out.total,
   order:info.order,goods:info.goods,dimensions:info.dimensions??null,grams:info.grams,until:Date.now()+180000}});
  return {...out,quoteId:info.quoteId}
 }
 const result=await send(tab,{action:'label',...info});
 if(!result?.ok)return result;
 if(!/^[1-9][0-9]{0,18}$/.test(result.shipment))throw Error();
 await chrome.tabs.update(tab,{url:base+'shipments/'+result.shipment+'#scm-spx-print-'+info.binding,active:true});
 for(let i=0;i<32;i++){
  await wait(300);
  const status=await send(tab,{action:'ready'}).catch(()=>null);
  if(status?.printing)return send(tab,{action:'print',shipment:result.shipment,...info})
 }
 return failure('Đã mở phiếu giao hàng. Đối chiếu mã rồi chọn In phiếu tại Sapo.')
}
const inFlight=new Set();
chrome.runtime.onMessage.addListener((req,sender,reply)=>{
 if(sender.id!==chrome.runtime.id||sender.frameId!==0||!sender.tab?.id||!sender.url)return;
 const u=new URL(sender.url);
 if(u.origin!=='https://scmhobbystore.com'||!/^\/dau-gia\/?$/.test(u.pathname)||
    u.searchParams.get('giao-hang')!=='1'||!['quote','book','print'].includes(req?.action)||
    !/^[a-f0-9]{64}$/.test(req?.ticket))return;
 const id=sender.tab.id;
 if(inFlight.has(id)){reply(failure('Đang xử lý, vui lòng đợi.'));return}
 inFlight.add(id);
 run(req,id).then(reply,err=>reply(failure(err.message==='tab'?'Kiểm tra đăng nhập Sapo của SCM trên cùng trình duyệt.':
  'Chưa nhận được kết quả. Kiểm tra Sapo và cập nhật mã vận đơn trước khi thử lại.'))).finally(()=>inFlight.delete(id));
 return true
});
