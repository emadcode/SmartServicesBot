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
 await new Promise(r=>w.addEventListener('load',r,{once:true}));await wait(200);
 const calls={};const watched=['renderServices','renderCustomServices','renderExternalApiTab','renderOrders','renderUsers','renderTicketsAndAudit'];
 for(const name of watched){calls[name]=0;const original=w[name];assert.equal(typeof original,'function',name);w[name]=function(...args){calls[name]++;return original.apply(this,args);};}
 const el=id=>w.document.getElementById(id);
 el('wsSignIn').click();
 for(let i=0;i<60&&w.sessionStorage.getItem('ss_admin_verified')!=='1';i++)await wait(100);
 await wait(100);
 assert.equal(w.sessionStorage.getItem('ss_admin_verified'),'1');
 for(const name of watched)assert.equal(calls[name],0,name+' should be deferred initially');
 assert.equal(el('nxMetric-revenue').querySelector('bdi').textContent,'12,840 ج.م');
 for(const [route,name] of [['users','renderUsers'],['prices','renderServices'],['extapi','renderExternalApiTab'],['orders','renderOrders'],['tickets','renderTicketsAndAudit'],['add_service','renderCustomServices']]){
   w.ssV3Navigate(route);await wait(20);
   assert(el('tab-'+route).classList.contains('active'),route+' activated');
   assert(calls[name]>0,name+' should render on first entry');
 }
 w.ssV3Navigate('master');await wait(20);const before={...calls};
 await w.loadState(false,true);await wait(20);
 for(const name of watched)assert.equal(calls[name],before[name],name+' must not rebuild on hidden refresh');
 w.ssV3Navigate('users');await wait(20);assert(calls.renderUsers>before.renderUsers,'render latest deferred state on navigation');
 assert.deepEqual(errors,[]);
 console.log('PASS: authenticated overview without six hidden table builds; each route renders on entry; hidden polling skips tables and keeps fresh data.');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>w.close());
