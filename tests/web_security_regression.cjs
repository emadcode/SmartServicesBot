'use strict';
// Execute production rendering and API functions against an isolated DOM,
// synthetic fetch responses and no real endpoints.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const { JSDOM } = require('jsdom');
const admin = fs.readFileSync('docs/admin.html','utf8');
const store = fs.readFileSync('docs/index.html','utf8');
const syncSource = fs.readFileSync('docs/sync.js','utf8');
const edgePolicy=fs.readFileSync('edge_security.mjs','utf8');
const edge = fs.readFileSync('functions/[[path]].js','utf8').replace('../edge_security.mjs','data:text/javascript;base64,'+Buffer.from(edgePolicy).toString('base64'));

function part(src,start,end) {
  const a=src.indexOf(start),b=src.indexOf(end,a+start.length);
  assert(a>=0 && b>a);
  return src.slice(a,b);
}
const origin='https://smartservicesbot.pages.dev';
const hostile='<img src=x onerror=fixture()> & "\'';
const quoted="fixture'\\"+'\n'+'<svg>';


async function rendering() {
  const dom=new JSDOM('<div id="ticketsBody"></div><table><tbody id="auditBody"></tbody><tbody id="walletAuditLedgerBody"></tbody><tbody id="csBody"></tbody></table><div id="depBody"></div>',{url:origin+'/admin',runScripts:'outside-only'});
  const w=dom.window;
  let replied,edited,deleted;
  w.STATE={tickets:[{id:quoted,subject:hostile,user_id:hostile,status:hostile,messages:[{sender:hostile,text:hostile}]}],
           audit_logs:[{time:hostile,actor:hostile,action:hostile,target:hostile,details:hostile}],
           wallet_ledger:[{tx_id:hostile,customer_id:hostile,operation_type:hostile,amount:5,reason:hostile,admin_id:hostile,timestamp:hostile}],
           custom_services:[{id:quoted,name:hostile,category:hostile,price_egp:10,stock:5}]};
  w.replyTicket=id=>{replied=id};
  w.editCustomService=s=>{edited=s.id};
  w.deleteCustomService=id=>{deleted=id};
  w.eval(part(admin,'    function _escOrdHtml(v)','    function _copyOrderDeliv('));
  w.eval(part(admin,'    function renderTicketsAndAudit()','    function exportAuditLogsCsv()'));
  w.eval(part(admin,'    function renderCustomServices()','    let _csAiImageData'));
  w.renderTicketsAndAudit();w.renderCustomServices();
  assert.equal(w.document.querySelectorAll('img,svg').length,0);
  assert(w.document.getElementById('ticketsBody').textContent.includes(hostile));
  assert(w.document.getElementById('auditBody').textContent.includes(hostile));
  assert(w.document.getElementById('walletAuditLedgerBody').textContent.includes(hostile));
  w.document.querySelector('[data-ticket-reply]').click();assert.equal(replied,quoted);
  w.document.querySelector('[data-service-edit]').click();assert.equal(edited,quoted);
  w.document.querySelector('[data-service-delete]').click();assert.equal(deleted,quoted);
  const btn=w.document.createElement('div');btn.innerHTML='<button onclick="fixture('+w._inlineArg(quoted)+')">x</button>';
  const decoded=btn.firstChild.getAttribute('onclick');
  let received;w.fixture=v=>{received=v};w.eval(decoded);assert.equal(received,quoted);
  assert.match(w._csvCell(' =1+1'),/^"'/);
  assert.equal(w._csvCell(-12),'"-12"');
  dom.window.close();

  const publicDom=new JSDOM('<div></div>',{url:origin,runScripts:'outside-only'});
  const v=publicDom.window;
  v.eval(part(store,'function escapeHtml(s)','function _assetUrl('));
  const el=v.document.createElement('div');el.innerHTML='<button onclick="fixture('+v.inlineJsArg(quoted)+')">x</button>';
  let value;v.fixture=x=>value=x;v.eval(el.firstChild.getAttribute('onclick'));assert.equal(value,quoted);
  assert(!store.includes('&session=${encodeURIComponent(tok)}'));
  assert.match(store,/SmartSync\.fetchApi\('\/api\/public\/invoice\/'/);
  publicDom.window.close();
  console.log('PASS: ticket, audit, wallet, service and JS-literal escaping; CSV and invoice auth');
}


async function browserRetry() {
  const dom=new JSDOM('',{url:origin+'/admin',runScripts:'outside-only'});
  const w=dom.window;
  w.AbortController=AbortController;
  let writes=0,discovery=0;
  w.fetch=async (_url,opts)=>{if(opts.method==='POST'){writes++;throw Error('synthetic lost response')}return {ok:true,json:async()=>({ok:true})}};
  w.SmartSync={autoDiscoverApi:async()=>{discovery++;return origin}};
  w.API_BASE=origin;w.ADMIN_API_ORIGIN=origin;w.ADMIN_KEY='fixture';
  w.eval(part(admin,'    async function api(path, body = null, _retried = false)','    function lockAdminDashboard'));
  await assert.rejects(w.api('/admin/api/user-balance',{delta:5}));
  assert.equal(writes,1);assert.equal(discovery,0);
  w.eval(syncSource);
  w.SmartSync.autoDiscoverApi=async()=>{discovery++;return origin};
  await assert.rejects(w.SmartSync.fetchApi('/admin/api/user-balance',{method:'POST',body:'{}'}));
  assert.equal(writes,2);assert.equal(discovery,0);
  dom.window.close();

  const pub=new JSDOM('',{url:'https://emadcode.github.io/SmartServicesBot/?api=http://localhost:9999',runScripts:'outside-only'});
  const p=pub.window;let captured;
  p.AbortController=AbortController;
  p.Telegram={WebApp:{initData:'fixture-init-data'}};
  p.fetch=async(url,opts)=>{captured={url,opts};return {ok:true,json:async()=>({ok:true,token:'fixture-session',telegram_id:'11'})}};
  p.eval(syncSource);
  assert.equal((await p.SmartSync.initTelegramSession()).ok,true);
  assert.equal(captured.url,origin+'/api/public/session');
  await p.SmartSync.fetchApi('/api/public/user/me');
  assert.equal(captured.url,origin+'/api/public/user/me');
  assert.equal(captured.opts.headers.Authorization,'Bearer fixture-session');
  assert.equal(captured.opts.redirect,'error');
  pub.window.close();
  console.log('PASS: mutations attempted once; signed customer requests pinned to production origin');
}


async function proxyRetry() {
  const {normalizeBackendOrigin}=await import('data:text/javascript;base64,'+Buffer.from(edgePolicy).toString('base64'));
  assert.equal(normalizeBackendOrigin('https://test.trycloudflare.com'),'https://test.trycloudflare.com');
  assert.equal(normalizeBackendOrigin('https://fixture.example',true),'https://fixture.example');
  for(const origin of ['https://127.0.0.1','https://test.trycloudflare.com/path','https://test.trycloudflare.com@evil.invalid','https://evil.invalid','https://test.trycloudflare.com?x=1'])assert.equal(normalizeBackendOrigin(origin),'');
  // Cloudflare compatibility dates before 2026-12-22 reject redirect:error.
  // Manual mode plus the existing response.ok check rejects redirect hops.
  for (const file of ['functions/[[path]].js','functions/p/[id].js','site_pages_edge.js']) {
    const source=fs.readFileSync(file,'utf8');
    assert(!source.includes("redirect:'error'"),file);
    assert.match(source,/redirect:'manual'/);
  }
  const old=global.fetch;let actions=0;
  global.fetch=async(url,opts)=>{
    if(String(url).endsWith('/health')) {assert.equal(opts.redirect,'manual'); return Response.json({bot:'SmartServicesBot'});}
    actions++;
    throw Error('synthetic response loss');
  };
  try {
    const mod=await import('data:text/javascript;base64,'+Buffer.from(edge).toString('base64'));
    let response=await mod.onRequest({request:new Request(origin+'/admin/api/user-balance',{method:'POST',body:'{"delta":5}'}),env:{PRODUCTION_API_URL:'https://fixture.example'}});
    assert.equal(response.status,503);assert.equal(actions,1);
    assert.equal((await response.json()).status,'operation_outcome_unknown');
    response=await mod.onRequest({request:new Request(origin+'/api/v1/webhook/payment-receipt'),env:{PRODUCTION_API_URL:'https://fixture.example'}});
    assert.equal(response.status,503);assert.equal(actions,2);
    response=await mod.onRequest({request:new Request(origin+'/admin/api/user-balance',{method:'POST',body:'x',headers:{'Content-Length':String(11*1024*1024)}}),env:{PRODUCTION_API_URL:'https://fixture.example'}});
    assert.equal(response.status,413);assert.equal(actions,2);
    global.fetch=async(url,opts)=>{
      if(String(url).endsWith('/health')) return Response.json({bot:'SmartServicesBot'});
      return Response.json({ok:true},{headers:{'Access-Control-Allow-Origin':'https://evil.invalid','Access-Control-Allow-Credentials':'true'}});
    };
    response=await mod.onRequest({request:new Request(origin+'/admin/api/state',{headers:{Origin:'https://evil.invalid'}}),env:{PRODUCTION_API_URL:'https://fixture.example'}});
    assert.equal(response.headers.get('Access-Control-Allow-Origin'),null);
    assert.equal(response.headers.get('Access-Control-Allow-Credentials'),null);
    const isolated=await import('data:text/javascript;base64,'+Buffer.from(edge).toString('base64')+'#redirect-fixture');
    global.fetch=async(url,opts)=>{
      assert.equal(opts.redirect,'manual');
      if(String(url)==='https://fixture.example/health') return new Response(null,{status:302,headers:{Location:'https://evil.invalid/health'}});
      assert(!String(url).startsWith('https://evil.invalid'));
      return new Response(null,{status:404});
    };
    response=await isolated.onRequest({request:new Request(origin+'/api/proxy-status'),env:{PRODUCTION_API_URL:'https://fixture.example'}});
    assert.equal(response.status,503);
    assert.equal((await response.json()).healthy,false);
    console.log('PASS: proxy rejects redirects with older Workers compatibility; no redirect target contacted');
    console.log('PASS: proxy does not replay POST or legacy GET webhook, limits bodies, strips unsafe CORS');
  }finally {global.fetch=old}
}

(async()=>{await rendering();await browserRetry();await proxyRetry()})().catch(e=>{console.error(e);process.exitCode=1});
