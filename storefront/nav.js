(()=>{
 const en=new URLSearchParams(location.search).get('lang')==='en';
 function labels(){
  if(document.querySelector('.sc-catalog [data-sc-kind="single"]'))document.title=(en?'Trading Cards':'Thẻ lẻ')+' | SCM Hobby Store';
  if(!en)return;
  document.querySelectorAll('[data-sc-en]').forEach(n=>n.textContent=n.dataset.scEn);
  document.querySelectorAll('a[data-sc-route],a.scm-au-nav,a.scm-au-mini').forEach(a=>{
   const u=new URL(a.href);
   u.searchParams.set('lang','en');a.href=u.pathname+u.search;
   if(a.classList.contains('scm-au-nav')){
    for(const node of a.childNodes)if(node.nodeType===3)node.textContent='Auctions';
   }
   if(a.classList.contains('scm-au-mini')){a.title='Auctions';a.setAttribute('aria-label','Auctions')}
  })
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',labels,{once:true});else labels();
})();
