const {parseHTML} = require('linkedom');
const fs=require('fs'),vm=require('vm'), assert=require('assert/strict');
const html=fs.readFileSync('docs/admin.html','utf8');
const {window,document}=parseHTML(html);
const root=document.documentElement,app=document.getElementById('adminWrap');
const get=id=>document.getElementById(id);
const routes=[...document.querySelectorAll('.section[id^="tab-"]')].map(e=>e.id.slice(4));
for(const e of document.querySelectorAll("body > [id^=tab-]"))get("wsMainContent").append(e);
let lastRoute=null, authCalls=0;
const context={
 document,window:null,Event:window.Event,NodeFilter:{SHOW_TEXT:4},MutationObserver:class{observe(){}},
 matchMedia:()=>({matches:false,addEventListener(){}}),requestAnimationFrame:fn=>fn(),location:{hostname:'localhost'},
 Intl,Date,console,
 ssV3Menu:open=>app.classList.toggle('cc-menu-open',open),
 ssV3Select:name=>{lastRoute=name;},
 ssV3Navigate:name=>{for(const e of document.querySelectorAll('.section.active'))e.classList.remove('active');get('tab-'+name)?.classList.add('active');lastRoute=name;},
 unlockWithGateKey:async()=>{authCalls++;}, toggleAdminLang:()=>{root.lang=root.lang==='en'?'ar':'en';root.dir=root.lang==='en'?'ltr':'rtl';},
 applyAdminTheme:mode=>root.dataset.theme=mode, ssV3Period:val=>{lastRoute=val;},
 ssLiveViewOffline:()=>{},setTimeout,clearTimeout
};
context.window=context;
const ctx=vm.createContext(context);
vm.runInContext(fs.readFileSync('docs/assets/workspace-system.js','utf8'),ctx);
const links=[...document.querySelectorAll('#ssV3Sidebar [data-cc-key]')].map(e=>e.dataset.ccKey);
assert.deepEqual(routes.filter(x=>!links.includes(x)),[]);
assert.equal(get('depBody').parentElement.className,'ws-payment-queue');
assert.equal(get('rpObservedTbody').closest('.ws-content-block')!=null,true);
assert.equal(get('rpCreditsTbody').closest('.ws-content-block')!=null,true);
assert.equal(get('wsMobileNav').children.length,5);
for(const route of routes){ctx.ssV3Navigate(route);assert.equal(lastRoute,route);assert.equal(get('ccCrumb').textContent,ctx.wsRouteTitle(route));}
ctx.ssV3Navigate('gateway_test');ctx.ssV3Select('gateway_test');assert.equal(get('wsSnapshotStatus').dataset.state,'sandbox');
ctx.ssV3Navigate('master');
ctx._wsLastFetch=Date.now();ctx.wsRecordFetch();assert.equal(get('wsSnapshotStatus').dataset.state,'live');ctx.ssLiveViewOffline(false);assert.equal(get('wsSnapshotStatus').dataset.state,'stale');
ctx.ssLiveViewOffline(true);assert.equal(get('wsSnapshotStatus').dataset.state,'loading');
const row=document.createElement('tr');row.dataset.wsRecon='review_required';row.innerHTML='<td><code>fixture123</code></td><td>Vodafone Cash</td><td>Sample</td><td>25 EGP</td><td>SMS</td><td>fake</td><td>Review</td>';
get('rpObservedTbody').replaceChildren(row);get('wsTransferQuery').value='missing';get('wsTransferQuery').dispatchEvent(new window.Event('input'));assert.equal(row.hidden,true);
get('wsTransferQuery').value='fixture123';get('wsTransferQuery').dispatchEvent(new window.Event('input'));assert.equal(row.hidden,false);
ctx.wsSignIn().then(()=>{assert.equal(authCalls,1);assert.equal(get('wsSignIn').disabled,false);console.log('PASS workspace DOM: '+routes.length+' routes; queue and evidence hierarchy; status provenance; real transfer search; auth delegation');});
