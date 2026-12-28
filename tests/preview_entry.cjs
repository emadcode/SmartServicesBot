/* Integration test of exact generated fixture; no actual browser or real data. */
const {JSDOM,ResourceLoader,VirtualConsole}=require('jsdom');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const desktop=process.env.STUDIO_TEST_DESKTOP==='1',dark=process.env.STUDIO_TEST_DARK==='1';
const site=process.argv[2],origin='https://operations-studio-preview.smartservicesbot.pages.dev';
class Local extends ResourceLoader{
 fetch(url){const u=new URL(url);if(u.origin!==origin)return null;const p=path.join(site,u.pathname);return fs.existsSync(p)&&fs.statSync(p).isFile()?Promise.resolve(fs.readFileSync(p)):null;}
}
const vc=new VirtualConsole(),errors=[];vc.on('jsdomError',e=>{if(!/Could not parse CSS|Not implemented: HTMLCanvasElement/.test(e.message))errors.push(e.message);});
const dom=new JSDOM(fs.readFileSync(path.join(site,'admin.html'),'utf8'),{url:origin+'/admin?theme='+(dark?'dark':'light'),resources:new Local(),runScripts:'dangerously',pretendToBeVisual:true,virtualConsole:vc,beforeParse(w){
 Object.assign(w,{fetch:async()=>new Response('{}',{status:404,headers:{'content-type':'application/json'}}),Headers,Response,Request,structuredClone,
 matchMedia:q=>({matches:desktop?q.includes('min-width'):q.includes('max-width'),addEventListener(){},removeEventListener(){},addListener(){},removeListener(){}}),
 ResizeObserver:class{observe(){} disconnect(){}},IntersectionObserver:class{observe(){} disconnect(){}},scrollTo(){},scrollBy(){}});
 const dp=w.HTMLDialogElement.prototype;dp.show=function(){this.open=true;this.dataset.testModal='false';};dp.showModal=function(){this.open=true;this.dataset.testModal='true';};dp.close=function(){this.open=false;this.dispatchEvent(new w.Event('close'));};
 w.HTMLElement.prototype.scrollIntoView=function(){this.dataset.testScrolled='true';};
}});
const w=dom.window,wait=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 await new Promise(r=>w.addEventListener('load',r,{once:true}));await wait(250);
 const el=id=>w.document.getElementById(id);
 assert.equal(w.document.documentElement.dataset.theme,dark?'dark':'light');
 assert.equal(el('gateKeyInput').value,'preview');assert(el('gateKeyInput').readOnly);assert.equal(w.SmartSync.getApiUrl(),origin);
 el('wsSignIn').click();for(let i=0;i<50&&w.sessionStorage.getItem('ss_admin_verified')!=='1';i++)await wait(100);
 assert.equal(w.sessionStorage.getItem('ss_admin_verified'),'1');assert.equal(el('adminAuthGate').style.display,'none');assert.equal(el('adminWrap').style.display,'grid');assert.equal(w.getAdminApiBase(),origin);
 assert.equal(el('nextHome').hidden,false);assert.equal(el('ssV3Overview').hidden,true);
 const originalRoutes=[...el('ssV3Sidebar').querySelectorAll('[data-cc-key]')].map(b=>b.dataset.ccKey).sort();
 const renderedRoutes=[...el('nextRail').querySelectorAll('[data-nx-route]')].map(b=>b.dataset.nxRoute).sort();
 assert.deepEqual(renderedRoutes,originalRoutes,'Every existing navigation route appears exactly once in labelled menu');
 assert.equal(el('nextMenuGroups').querySelectorAll('.nx-nav-group').length,6);
 assert.match(el('nextRail').querySelector('[data-nx-route=extapi]').textContent,/استيراد الخدمات/);
 assert.equal(el('nextMenuToggle').getAttribute('aria-expanded'),'true');
 assert.equal(el('nextRail').querySelector('[data-nx-route=master]').getAttribute('aria-current'),'page');
 assert.match(el('wsMobileNav').querySelector('[data-ws-route=more]').textContent,/القائمة/);
 assert.equal(el('nxMetricGrid').children.length,4);
 assert.equal(el('nxMetric-revenue').querySelector('bdi').textContent,'12,840 ج.م');
 assert.equal(w.document.querySelectorAll('#nxMetric-revenue').length,1);
 assert.equal(w.SSFinanceModel.formatMoney(12840.5,false),'12,840.5 ج.م');
 assert.equal(w.SSFinanceModel.formatMoney(12840,true),'12,840 EGP');
 assert.equal(el('neonDate').querySelector('[value=month]').textContent,'آخر 30 يومًا');
 assert(el('nxChartPlot').querySelectorAll('.nx-bar').length>0);
 assert(!/[\u0660-\u0669\u06f0-\u06f9]/.test(el('nextWorkspace').textContent),'Western digits in Arabic overview');
 el('nxRevenueChart').querySelector('[data-nx-period=week]').click();await wait(30);
 assert.equal(el('nxRevenueChart').querySelector('[data-nx-period=week]').getAttribute('aria-pressed'),'true');
 assert.equal(el('nxChartPlot').querySelectorAll('.nx-bar').length,7);
 el('nxChartPlot').querySelector('.nx-bar').click();assert.equal(el('nxChartPlot').querySelectorAll('.nx-bar[aria-pressed=true]').length,1);
 assert(el('nxMethods').querySelector('.nx-donut'));assert.equal(el('nxMethods').querySelectorAll('.nx-method-legend li').length,2);
 assert.equal(el('nxDataStatus').hidden,true);assert.equal(el('wsSnapshotStatus').hidden,true);assert.match(el('wsFixtureNotice').textContent,/لا عمليات مالية حقيقية/);
 const review=el('nxReviewRows').querySelector('button');assert(review);review.click();assert.equal(el('nxReviewDialog').open,true);assert.match(el('nxReviewDialog').textContent,/PREVIEW-REQ-01/);
 el('nxReviewDialog').querySelector('header button').click();assert.equal(el('nxReviewDialog').open,false);
 el('nextWorkspace').querySelector('[data-nx-view=Financial]').click();await wait(10);assert.equal(el('nextHome').hidden,true);assert.equal(el('ssV3Overview').hidden,false);assert.equal(el('wbViewFinancial').hidden,false);assert(el('wbViewFinancial').contains(el('faVerificationRefresh')));
 el('nextWorkspace').querySelector('[data-nx-view=Geography]').click();await wait(10);assert.equal(el('wbViewGeography').hidden,false);assert(el('wbViewGeography').contains(el('ssEgyptSection')));
 el('nextWorkspace').querySelector('[data-nx-view=Operations]').click();await wait(10);assert.equal(el('nextHome').hidden,false);assert.equal(el('ssV3Overview').hidden,true);
 if(desktop){
   el('nextMenuToggle').click();assert(el('adminWrap').classList.contains('nx-menu-compact'));assert.equal(el('nextMenuToggle').getAttribute('aria-expanded'),'false');
   el('nextMenuToggle').click();assert(!el('adminWrap').classList.contains('nx-menu-compact'));assert.equal(el('nextMenuToggle').getAttribute('aria-expanded'),'true');
   el('nextRail').querySelector('[data-nx-route=extapi]').click();await wait(20);
   assert(el('tab-extapi').classList.contains('active'));assert.equal(el('nextRail').querySelector('[data-nx-route=extapi]').getAttribute('aria-current'),'page');
   const payment=el('nextRail').querySelector('[data-nx-route=payments]');payment.closest('details').open=true;payment.click();await wait(20);
   assert(el('tab-payments').classList.contains('active'));assert.equal(payment.getAttribute('aria-current'),'page');
   assert.equal(el('nextRail').querySelectorAll('[aria-current=page]').length,1);
   el('nextRail').querySelector('[data-nx-route=reports]').click();await wait(20);
   assert.equal(el('wbViewFinancial').hidden,false);assert.equal(el('nextHome').hidden,true);
   el('nextRail').querySelector('[data-nx-route=master]').click();await wait(20);assert.equal(el('nextHome').hidden,false);
   el('nextAllRoutes').click();assert.equal(el('ssV3Sidebar').getAttribute('aria-modal'),'true');assert.equal(el('wsMainContent').inert,true);el('wsDrawerClose').click();assert.equal(el('wsMainContent').inert,false);
 }else{
   const menu=el('wsMobileNav').querySelector('[data-ws-route=more]');
   menu.click();await wait(10);assert.equal(el('ssV3Sidebar').getAttribute('aria-modal'),'true');assert.equal(menu.getAttribute('aria-expanded'),'true');
   el('wsDrawerClose').click();await wait(10);assert.equal(menu.getAttribute('aria-expanded'),'false');
 }
 assert.equal(el('aiMicBtn').disabled,true);assert.equal(el('ssNoraOrbControl').disabled,true);
 const send=w.document.querySelector('#aiAssistantDrawer .ai-drw-foot .send');assert.equal(send.disabled,true);
 el('aiChatInput').value='اختبار';el('aiChatInput').dispatchEvent(new w.Event('input'));assert.equal(send.disabled,false);
 el('aiChatInput').value='';el('aiChatInput').dispatchEvent(new w.Event('input'));assert.equal(send.disabled,true);
 el('nextWorkspace').querySelector('.nx-nora-action').click();await wait(30);assert(el('ssNoraDialog').open);
 assert.equal(el('ssNoraDialog').dataset.testModal,String(!desktop));
 assert.equal(el('ssNoraStateText').textContent,'الصوت غير متاح');
 if(!desktop){const handle=el('ssNoraDragHandle');handle.click();assert.equal(handle.getAttribute('aria-expanded'),'true');handle.click();assert.equal(handle.getAttribute('aria-expanded'),'false');}
 el('ssNoraClose').click();await wait(20);assert.equal(el('ssNoraDialog').open,false);
 w.ssV3Navigate('orders');await wait(30);assert(el('tab-orders').classList.contains('active'));
 assert.equal(el('nextOrders').querySelectorAll('.nx-order-card').length,4);
 const loaded=(await (await w.fetch(origin+'/admin/api/state',{headers:{'X-Admin-Key':'preview'}})).json()).orders;
 for(const btn of el('nextOrders').querySelectorAll('.nx-order-card')){const count=loaded.filter(o=>String(o.status||'').toLowerCase().trim()===btn.dataset.state).length;assert.equal(btn.querySelector('bdi').textContent,w.SSFinanceModel.formatNumber(count,false,0));}
 el('nextOrders').querySelector('[data-state=processing]').click();assert.equal(el('ccOrderStatus').value,'processing');assert.equal(el('nxOrderStatus').value,'processing');
 const search=el('nxOrderQuery');search.value='does-not-match-fixture';search.dispatchEvent(new w.Event('input'));assert.equal(el('ccOrderQuery').value,'does-not-match-fixture');assert.match(el('nxOrderTable').textContent,/لا توجد طلبات مطابقة/);w.showOrderSubset();
 assert.equal(el('ccOrderQuery').value,'');assert.equal(el('nxOrderQuery').value,'');
 w.ssV3Navigate('payments');assert(el('tab-payments').classList.contains('active'));assert(el('wbPaymentInbox'));
 w.ssV3Navigate('deposits');assert(el('tab-deposits').classList.contains('active'));assert(el('depBody'));
 w.ssV3Navigate('real_transfers');assert(el('tab-real_transfers').classList.contains('active'));assert(el('rpObservedTbody'));
 w.ssV3Navigate('master');await wait(20);
 w.applyAdminTheme('light');assert.equal(w.document.documentElement.dataset.theme,'light');
 w.applyAdminTheme('dark');assert.equal(w.document.documentElement.dataset.theme,'dark');
 w.toggleAdminLang();await wait(20);assert.equal(w.document.documentElement.dir,'ltr');assert.match(el('nextWorkspace').querySelector('h1').textContent,/Store dashboard/);assert.match(el('nextRail').querySelector('[data-nx-route=extapi]').textContent,/Service imports/);assert.equal(el('wsMobileNav').querySelector('[data-ws-route=more]').getAttribute('aria-label'),'Menu');
 w.toggleAdminLang();await wait(20);assert.equal(w.document.documentElement.dir,'rtl');
 assert.equal((await w.fetch(origin+'/admin/api/state')).status,403);
 assert.equal((await w.fetch(origin+'/admin/api/state',{headers:{'X-Admin-Key':'preview'},method:'POST'})).status,403);
 await assert.rejects(w.fetch('https://smartservicesbot.pages.dev/admin/api/state',{headers:{'X-Admin-Key':'preview'}}));
 w.ssPremiumOffline(true);assert.equal(el('nxMetric-revenue').querySelector('bdi').textContent,'—');assert(!el('nxReviewRows').textContent.includes('PREVIEW-REQ-01'));assert(!el('nxRecentActivity').textContent.includes('PREVIEW-REQ'));
 assert.deepEqual(errors,[]);console.log('PASS NEXT: separate overview and orders, actual user controls, chart data, review dialog, all original detail routes, voice-disabled preview, light/dark, RTL/LTR, no writes');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>w.close());
