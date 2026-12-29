// Before the existing storefront scripts read ?lang, restore a shopper's choice on public catalog pages.
(()=>{
 try{
  const u=new URL(location.href);
  if(!/^\/(?:collections(?:\/[\w-]+)?|football-cards|single-cards|box-pack|accessories|search|pre-order|new-arrivals|sale|basketball-cards|other-sports|non-sports-cards|autograph|numbered|patch-relic|base-insert|graded-cards|scm-exclusive|slabay|bowys|scm-original-products|sleeves|toploaders|magnetic-holders|slab-accessories|storage-display)?\/?$/.test(u.pathname))return;
  if(!u.searchParams.has('lang')&&localStorage.getItem('scm.store.language')==='en'){
   u.searchParams.set('lang','en');
   history.replaceState(history.state,'',u.href);
  }
 }catch{}
})();
