/* DOM-emulator smoke test: uses the exact generated static entrypoint, not Chrome. */
const {JSDOM,ResourceLoader,VirtualConsole}=require('jsdom');
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const site=process.argv[2], origin='https://premium-workspace-preview.smartservicesbot.pages.dev';
class Local extends ResourceLoader {
  fetch(url){const u=new URL(url);if(u.origin!==origin)return null;const p=path.join(site,u.pathname);return fs.existsSync(p)&&fs.statSync(p).isFile()?Promise.resolve(fs.readFileSync(p)):null;}
}
const vc=new VirtualConsole(), errors=[];
vc.on('jsdomError',e=>{if(!/Could not parse CSS|Not implemented: HTMLCanvasElement/.test(e.message))errors.push(e.message);});
const dom=new JSDOM(fs.readFileSync(path.join(site,'admin.html'),'utf8'),{url:origin+'/admin',resources:new Local(),runScripts:'dangerously',pretendToBeVisual:true,virtualConsole:vc,beforeParse(w){
  Object.assign(w,{fetch:async()=>new Response('{}',{status:404,headers:{'content-type':'application/json'}}),Headers,Response,Request,structuredClone,
    matchMedia:()=>({matches:false,addEventListener(){},removeEventListener(){},addListener(){},removeListener(){}}),
    ResizeObserver:class{observe(){} disconnect(){}},IntersectionObserver:class{observe(){} disconnect(){}},scrollTo(){},scrollBy(){}});
}});
const w=dom.window;
const wait=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
  await new Promise(r=>w.addEventListener('load',r,{once:true}));await wait(250);
  const el=id=>w.document.getElementById(id);
  assert.equal(el('gateKeyInput').value,'preview');
  assert.equal(el('gateKeyInput').readOnly,true);
  assert.equal(w.SmartSync.getApiUrl(),origin);
  // Use the actual entry button. No typing or real password.
  el('wsSignIn').click();
  for(let i=0;i<50&&w.sessionStorage.getItem('ss_admin_verified')!=='1';i++)await wait(100);
  assert.equal(w.sessionStorage.getItem('ss_admin_verified'),'1');
  assert.equal(el('adminAuthGate').style.display,'none');
  assert.equal(el('adminWrap').style.display,'grid');
  assert.equal(w.getAdminApiBase(),origin);
  // A different information architecture: three scoped workspaces, original controllers.
  assert.equal(el('wbViewOperations').contains(el('paReviewList')),true);
  assert.equal(el('wbViewOperations').contains(el('ccChart')),true);
  assert.equal(el('wbViewGeography').contains(el('ssEgyptSection')),true);
  assert.equal(el('wbViewFinancial').contains(el('faVerificationRefresh')),true);
  assert.equal(el('wbViewGeography').hidden,true);
  el('wbNavGeography').click();
  assert.equal(el('wbViewGeography').hidden,false);
  assert.equal(el('wbViewOperations').hidden,true);
  el('wbNavOperations').click();
  assert.equal(el('wbViewOperations').hidden,false);
  assert.equal(el('ssSyncStamp').hidden,true);
  assert.equal(el('ssNoraDialog').open,false);
  assert.equal(el('wbNoraLauncher').getAttribute('aria-controls'),'ssNoraDialog');
  w.ssV3Navigate('payments');
  assert.equal(el('tab-payments').classList.contains('active'),true);
  assert.equal(el('wbPaymentInbox').querySelectorAll('button').length,4);
  const deposits=el('tab-payments').querySelector('[data-wb-route="deposits"]');
  assert(deposits);
  deposits.click();
  assert.equal(el('tab-deposits').classList.contains('active'),true);
  assert.equal(el('tab-deposits').querySelector('[aria-current="page"]').dataset.wbRoute,'deposits');
  w.ssV3Navigate('master');
  assert.equal(el('wbViewOperations').hidden,false);
  assert.equal(el('wbPaymentInbox').querySelector('bdi').textContent,el('paReview').textContent);
  assert.equal((await w.fetch(origin+'/admin/api/state')).status,403);
  assert.equal((await w.fetch(origin+'/admin/api/state',{headers:{'X-Admin-Key':'preview'},method:'POST'})).status,403);
  await assert.rejects(w.fetch('https://smartservicesbot.pages.dev/admin/api/state',{headers:{'X-Admin-Key':'preview'}}));
  assert.deepEqual(errors,[]);
  console.log('PASS: one-tap preview entry, actual generated document, same-origin fixture, write and external network denial');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>w.close());
