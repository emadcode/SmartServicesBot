/* This file is included ONLY in the isolated static review build.
   It never talks to production, never modifies a balance, and is not authentication. */
(() => {
  'use strict';
  window.__SMARTSERVICE_PREVIEW_FIXTURE__=true;
  const originalFetch=window.fetch.bind(window);
  const fake=(data,status=200)=>Promise.resolve(new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json','Cache-Control':'no-store'}}));
  localStorage.setItem('ss_api_url',location.origin);
  // Never reuse a real admin token on this preview origin.
  if(sessionStorage.getItem('ss_admin_key')!=='preview') {
    sessionStorage.removeItem('ss_admin_key');sessionStorage.removeItem('ss_admin_verified');
  }
  const fixture=__SMARTSERVICE_FIXTURE__;
  const verification=__SMARTSERVICE_VERIFICATION__;
  const safeFetch=(input,options={})=>{
    const url=new URL(typeof input==='string'?input:input.url,location.href);
    const method=(options.method||(typeof input==='object'&&input.method)||'GET').toUpperCase();
    if(url.origin!==location.origin)return Promise.reject(new Error('Isolated preview: external network blocked'));
    const path=url.pathname;
    if(path==='/health')return fake({ok:true,status:'fixture',preview:true});
    if(path.startsWith('/admin/api/')||path.startsWith('/api/')||path.startsWith('/webhook/')||path.startsWith('/activate/')){
      if(method!=='GET'&&method!=='HEAD')return fake({ok:false,error:'preview_read_only',message:'معاينة فقط: لا يمكن تنفيذ إجراءات حقيقية.'},403);
      const headers=new Headers(options.headers||(typeof input==='object'?input.headers:undefined));
      if(path.startsWith('/admin/api/')&&headers.get('X-Admin-Key')!=='preview')return fake({error:'unauthorized'},403);
      if(path==='/admin/api/state')return fake(structuredClone(fixture));
      if(path==='/admin/api/real-payments/overview')return fake(structuredClone(verification));
      if(path==='/admin/api/noor-health')return fake({ok:false,telegram:false,preview:true});
      return fake({ok:false,error:'preview_unavailable',preview:true});
    }
    return originalFetch(input,options);
  };
  window.fetch=safeFetch;
  // No alternate transport may talk to a payment API in this isolated build.
  const origOpen=XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open=function(method,url,...args){
    const u=new URL(url,location.href);
    if(u.origin!==location.origin||!['GET','HEAD'].includes(String(method).toUpperCase())||/^\/(admin\/api|api|webhook|activate)\//.test(u.pathname))throw new Error('Isolated preview: XHR blocked');
    return origOpen.call(this,method,url,...args);
  };
  document.addEventListener('DOMContentLoaded',()=>{
    const gate=document.getElementById('gateKeyInput');
    if(gate){gate.placeholder='preview';gate.setAttribute('autocomplete','off');}
    const desc=document.getElementById('authGateDesc');
    if(desc){
      desc.dataset.wsAr='معاينة تصميم معزولة. اكتب preview فقط. لا تستخدم مفتاح الإدارة الحقيقي.';
      desc.dataset.wsEn='Isolated design preview. Enter preview only. Never enter your real admin key.';
      desc.textContent=document.documentElement.lang==='en'?desc.dataset.wsEn:desc.dataset.wsAr;
    }
    const banner=document.createElement('div');banner.id='wsFixtureNotice';banner.textContent='DESIGN PREVIEW • بيانات اختبارية فقط • لا عمليات مالية حقيقية';
    banner.setAttribute('role','note');banner.style='position:fixed;top:0;inset-inline:0;z-index:9998;background:#f8e9bb;color:#4d3811;padding:5px 8px;text-align:center;font:600 12px/1.4 system-ui;pointer-events:none';
    document.body.append(banner);
    document.documentElement.style.scrollPaddingTop='26px';
    document.body.style.paddingTop='26px';
  },{once:true});
})();
