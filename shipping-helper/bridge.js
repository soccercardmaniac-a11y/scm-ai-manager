// Isolated SCM content script. Do not pass Sapo state or page-supplied URLs to the worker.
(()=>{
 'use strict';
 const path=()=>location.origin==='https://scmhobbystore.com'&&/^\/dau-gia\/?$/.test(location.pathname)&&
  new URLSearchParams(location.search).get('giao-hang')==='1'&&window.top===window;
 if(!path())return;
 let busy=false;
 window.addEventListener('message',async event=>{
  if(event.source!==window||event.origin!==location.origin||!path()||
     event.data?.type!=='scm-spx-request')return;
  const {action,ticket,requestId}=event.data;
  if(typeof requestId!=='string'||!/^[-0-9a-f]{36}$/.test(requestId))return;
  const reply=data=>window.postMessage({...data,type:'scm-spx-result',requestId},location.origin);
  if(action==='ping')return reply({ok:true,version:'2.1.0',dimensions:true});
  if(!['quote','book','print'].includes(action)||typeof ticket!=='string'||!/^[0-9a-f]{64}$/.test(ticket))return;
  if(busy)return reply({ok:false,message:'Đang xử lý kiện trước.'});
  busy=true;
  try{
   const result=await chrome.runtime.sendMessage({action,ticket});
   if(path())reply(result||{ok:false})
  }catch{reply({ok:false,message:'Kiểm tra lại tiện ích và đơn trên Sapo trước khi thử lại.'})}
  finally{busy=false}
 });
 chrome.runtime.onMessage.addListener((msg,sender,respond)=>{
  if(sender.id!==chrome.runtime.id||msg?.action!=='confirmSPX'||!path()||!busy)return;
  const sync=msg.syncSapo===true?'\nSCM sẽ đồng bộ mã cho '+(Number.isInteger(msg.orderCount)&&msg.orderCount>0?
   msg.orderCount+' đơn':'các đơn trong kiện')+'. Sapo có thể cập nhật trạng thái giao hàng.':'';
  const ok=document.visibilityState==='visible'&&window.confirm(
   'Tạo 1 vận đơn SPX cho kiện đã kiểm tra?\nĐơn chính '+msg.order+' · '+msg.grams.toLocaleString('vi-VN')+
   ' g\nShop trả '+msg.total.toLocaleString('vi-VN')+'đ · COD 0đ'+sync+'\nSapo có thể gửi email cho khách.');
  respond({ok})
 })
})();
