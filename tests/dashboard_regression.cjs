// Offline dashboard regression tests. Run with node tests/dashboard_regression.cjs
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const html = fs.readFileSync('docs/admin.html','utf8');
const js = fs.readFileSync('docs/assets/smart-saas.js','utf8');
new vm.Script(js);
for(const [,body] of html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)){
  if(body.trim())new vm.Script(body);
}
function part(start,end,src=html){
  const i=src.indexOf(start),j=src.indexOf(end,i+1);
  assert(i>=0 && j>i,start);
  return src.slice(i,j);
}
class Element {
  constructor(){this.children=[];this.value='';this.textContent='';this.dataset={};this.style={};}
  append(...a){this.children.push(...a)}
  replaceChildren(...a){this.children=a}
  addEventListener(evt,f){this[evt]=f}
  querySelector(){return null}
  querySelectorAll(){return []}
  setAttribute(k,v){this[k]=v}
}
const nodes={};
for(const id of ['ccOrderRows','ccOrderCount','ccOrderPrev','ccOrderNext','ccOrderQuery','ccOrderGov','ccOrderStatus',
 'ccMetrics','ccChart','neonOrderLegend','neonOrderDonut','neonCatalogQuery','neonCatalogCategory','neonCatalogGrid',
 'catalogNext','catalogPrev','catalogPageInfo'])nodes[id]=new Element();
const ctx=vm.createContext({
  document:{createElement:()=>new Element(),createTextNode:s=>s},
  ccEl:id=>nodes[id],ccNumber:String,ccShortOrderId:String,ssV3Navigate:r=>ctx.route=r,
  ssV3Range:'week',window:{},Option:Element,neonWorld(){},neonPopularRender(){}
});
vm.runInContext([
  part('const orderLabels =','let ssV3Range'),
  part('let ssV3OrderPage','function ssV3Period'),
  part('const neonColors=', 'function neonWorld'),
  part('function neonRender(state','function neonCatalogMount'),
  part('function choroScale()', '/* ---------------- Honest', js)
].join('\n'),ctx);
const orders=Array.from({length:87},(_,i)=>({order_id:i,status:i<8?'awaiting_payment':'completed',
  total:12,date:new Date().toISOString(),governorate_code:i===0?'CAI':''}));
const services=Array.from({length:25},(_,i)=>({name:'Item '+i,category:i<5?'A':'B'}));
const state={stats:{orders_pending:8},orders,services};
ctx.ssV3Data=state;
for(const period of ['week','month','year']){
  ctx.ssV3Range=period;
  ctx.neonRender(state,true);
  const cards=nodes.ccMetrics.children;
  assert.deepEqual(cards.slice(0,2).map(e=>e.children[1].textContent),['8','0']);
  assert(!nodes.ccChart.innerHTML.includes('NaN'));
  assert.deepEqual(nodes.neonOrderLegend.children.map(e=>e.children[1].textContent),['79','0','8']);
  cards[0].click();
  assert.equal(ctx.route,'orders');
  assert.equal(nodes.ccOrderRows.children.length,8);
  const stateBadge=nodes.ccOrderRows.children[0].children[4].children[0];
  assert.equal(stateBadge.textContent,'بانتظار الدفع');
  assert.equal(stateBadge.dataset.studioOrderState,'awaiting_payment');
  cards[1].click();
  assert.equal(nodes.ccOrderCount.textContent,'0 طلب');
}
ctx.showOrderSubset('','CAI');
assert.equal(nodes.ccOrderRows.children.length,1);
ctx.showOrderSubset('','__unknown__');
assert.equal(nodes.ccOrderCount.textContent,'86 طلب');
assert.equal(nodes.ccOrderRows.children.length,12);
ctx.showOrderSubset();
assert.equal(nodes.ccOrderCount.textContent,'87 طلب');
assert.equal(nodes.neonCatalogGrid.children.length,12);
vm.runInContext('catalogPage=2;neonCatalogRender(ssV3Data)',ctx);
assert.equal(nodes.neonCatalogGrid.children.length,1);
assert(nodes.catalogNext.disabled);
nodes.neonCatalogCategory.value='A';
ctx.neonCatalogRender(state);
assert.equal(nodes.neonCatalogGrid.children.length,5);
nodes.neonCatalogQuery.value='Item 2';
ctx.neonCatalogRender(state);
assert.equal(nodes.neonCatalogGrid.children.length,1);
assert.equal(ctx.colorForValue(0,0,ctx.choroScale()),'var(--ss-choro-0)');
assert.equal(ctx.colorForValue(8,8,ctx.choroScale()),'var(--ss-choro-4)');
console.log('PASS: scripts, counters, status chart, order filters, date ranges, catalogue pagination, map scale');

// Voice selection and profile-photo persistence without microphone or network.
const voices={};
vm.runInNewContext(part('function noraClean','function noraNote'),voices);
assert.equal(voices.noraVoiceFor('Salma','صباح الخير'),'Salma');
assert.equal(voices.noraVoiceFor('Salma','Good morning'),'Jenny');
assert.equal(voices.noraVoiceFor('Aoede','تمام'),'Aoede');
assert.equal(voices.noraClean('**طلبات**\n8 EGP https://test.invalid'),'طلبات. 8 EGP');
assert.match(voices.noraEngineLabel('en-US-JennyNeural'),/Jenny/);
(async()=>{
  const fields={}, storage=new Map(), slots=[{},{}];
  slots.forEach(slot=>slot.replaceChildren=img=>slot.photo=img.src);
  const profile={
    localStorage:{setItem:(k,v)=>storage.set(k,v),getItem:k=>storage.get(k),removeItem:k=>storage.delete(k)},
    document:{getElementById:id=>fields[id]??={},querySelectorAll:()=>slots,
      createElement:()=>({getContext:()=>({drawImage:(_,x,y,w,h)=>assert.deepEqual([x,y,w,h],[50,0,100,100])}),
        toDataURL:()=> 'data:image/png;base64,TEST'})},
    Image:class {},createImageBitmap:async()=>({width:200,height:100,close(){}})
  };
  const init=()=>vm.runInNewContext(part('<script id="profilePhotoScript">','</script>').replace(/^[\s\S]*?>\r?\n/,''),profile);
  init();
  fields.profileFile.files=[{type:'image/svg+xml',size:2}];
  await fields.profileFile.onchange();
  assert.equal(storage.size,0);
  fields.profileFile.files=[{type:'image/jpeg',size:500}];
  await fields.profileFile.onchange();
  assert.equal(storage.size,1);
  slots[0].photo=null;
  init();
  assert(slots.every(s=>s.photo==='data:image/png;base64,TEST'));
  fields.profileClear.onclick();
  assert.equal(storage.size,0);
  assert(fields.profileClear.hidden);
  console.log('PASS: voice selection, cleanup, photo validation, crop, persistence and removal');
})().catch(e=>{console.error(e);process.exitCode=1});
assert(!voices.noraMatch('OpenAI_Coral','ar-EG-SalmaNeural'));
assert(!voices.noraMatch('Kore','ar-EG-SalmaNeural'));
assert(voices.noraMatch('Salma','ar-EG-SalmaNeural'));
assert(voices.noraMatch('OpenAI_Coral','gpt-4o-mini-tts'));

// Exercise the real presence renderer in the existing controller (no network).
{
  const pnodes=Object.fromEntries(['ssPresence','ssActiveCount','ssActiveCustomers','ssActiveTime','adminAuthGate'].map(k=>[k,new Element()]));
  let locked=false;
  pnodes.adminAuthGate.getClientRects=()=>locked?[{}]:[];
  pnodes.ssPresence.getClientRects=()=>[{}];
  const pctx=vm.createContext({
    document:{getElementById:k=>pnodes[k],createElement:()=>new Element(),hidden:false},
    geoEnglish:()=>false,geoT:(ar)=>ar,
    window:{STATE:{users:[{id:'101',username:'fixture_user'}],bot_recent_visits:[{user_id:'102',username:'<script>'}]}}
  });
  vm.runInContext(part("    const presence = document.getElementById('ssPresence');","    setTimeout(pollPresence",js),pctx);
  vm.runInContext("showPresence(2,'تحديث',{customers:[{user_id:'101',last_interaction_ts:1000},{user_id:'102',last_interaction_ts:999}]})",pctx);
  assert.equal(pnodes.ssActiveCount.textContent,'2');
  assert.equal(pnodes.ssActiveCustomers.children[0].children[0].textContent,'@fixture_user');
  assert.equal(pnodes.ssActiveCustomers.children[1].children[0].textContent,'عميل #102');
  assert(pnodes.ssActiveCustomers.children[0].children[1].textContent.match(/\d/));
  vm.runInContext("showPresence(0,'تحديث',{customers:[]})",pctx);
  assert.equal(pnodes.ssActiveCount.textContent,'0');
  assert(pnodes.ssActiveCustomers.children[0].textContent.includes('لا يوجد'));
  vm.runInContext("window.ssPresenceClear()",pctx);
  assert.equal(pnodes.ssActiveCustomers.children.length,0);
  assert.equal(pnodes.ssActiveCount.textContent,'—');
  locked=true;
  vm.runInContext("showPresence(1,'تحديث',{customers:[{user_id:'101',last_interaction_ts:1000}]})",pctx);
  assert.equal(pnodes.ssActiveCustomers.children.length,0);
  console.log('PASS: active customer count, username masking, timestamp, empty state, logout/locked rendering');
}
