const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {JSDOM}=require('jsdom');
const html=fs.readFileSync(path.join(__dirname,'../docs/index.html'),'utf8');
const section=html.slice(html.indexOf('<section class="hero-split studio-hero"'),html.indexOf('<!-- Visual Category Navigation -->'));
const d=new JSDOM(section,{runScripts:'outside-only'}),w=d.window,doc=w.document;
let reduce=true;
w.matchMedia=()=>({matches:reduce,addEventListener(){}});
w.setTimeout=(f)=>{w.nextTick=f;return 1;};w.clearTimeout=()=>{w.nextTick=null;};
const services=[
{id:'bad',name:'Claude unavailable',stock:0,price_egp:300,duration:'1 month',sold_count:99},
{id:'c',name:'Claude 100$ Api 30Day (FW)',stock:16,price_egp:200.72,duration:'30 days',sold_count:1},
{id:'c2',name:'Claude API 50M Token 1D',stock:5,price_egp:311.31,duration:'1 day',sold_count:8},
{id:'g',name:'ChatGPT Plus',stock:22,price_egp:480,duration:'1 month',sold_count:20},
{id:'gem',name:'Gemini Plus',stock:36,price_egp:142.75,duration:'12 months',sold_count:7},
{id:'invalid',name:'Canva',stock:4,price_egp:'NaN'},
{id:'unsafe',name:'<img onerror=alert(1)>',stock:3,price_egp:99}
];
w.STORE={services};w._STORE_LOAD_STATE='ready';w._isEn=()=>true;w._tFrag=s=>s;w._tCat=s=>s;w.fmtPrice=x=>x+' EGP';let selected=[];w.openSrvModal=id=>selected.push(id);
w.eval(html.slice(html.indexOf('const STUDIO_BRANDS=['),html.indexOf('function renderCategories()',html.indexOf('const STUDIO_BRANDS=['))));
w.renderHeroBento();
const active=()=>doc.querySelector('.studio-card[data-position="active"]');
assert.equal(doc.querySelectorAll('.studio-card').length,3);
assert.equal(active().dataset.serviceId,'c');
assert.match(active().textContent,/200\.72 EGP/);
assert(doc.getElementById('studioPause').disabled);
assert.equal(doc.querySelectorAll('.studio-dots button').length,3);
assert.equal(doc.getElementById('studioCounter').textContent,'01 / 03');
assert.equal(w.selectStudioProducts(services).map(x=>x.s.id).join(','),'c,g,gem');
assert.equal(w.selectStudioProducts([{id:1,name:'Claude',price_egp:0,stock:1}]).length,0);
w.stepStudio(1);assert.equal(active().dataset.serviceId,'g');assert.match(active().textContent,/480 EGP/);
w.stepStudio(1);assert.equal(active().dataset.serviceId,'gem');
w.stepStudio(1);assert.equal(active().dataset.serviceId,'c');
w.activateStudioCard('g');assert.equal(active().dataset.serviceId,'g');assert.equal(selected.length,0);
w.activateStudioCard('g');assert.deepEqual(selected,['g']);
const node=active();w.fmtPrice=x=>'$'+(x/56.5).toFixed(2)+' USD';w.renderHeroBento();assert.equal(active(),node);assert.match(active().textContent,/\$8\.50 USD/);
w.STORE.services=services.filter(x=>x.id!=='g');w.renderHeroBento();assert.equal(active().dataset.serviceId,'c');
w.STORE.services=[{id:'only',name:'<img onerror=alert(1)>',stock:1,price_egp:50}];w.renderHeroBento();assert.equal(doc.querySelectorAll('.studio-card').length,1);assert.equal(doc.querySelectorAll('.studio-card img').length,1);assert.match(active().textContent,/<img onerror=alert\(1\)>/);assert(doc.getElementById('studioPrev').disabled);
w.STORE.services=[];w.renderHeroBento();assert.equal(doc.querySelectorAll('.studio-card').length,0);
w._STORE_LOAD_STATE='error';w.renderHeroBento();assert.match(doc.getElementById('heroFeaturedBento').textContent,/No subscriptions/);
assert.match(html,/prefers-reduced-motion:reduce/);
assert.match(html,/fxv=/);
assert.match(html,/pointercancel/);
assert.match(html,/IntersectionObserver/);
assert.match(html,/studio-card:not\(\[data-position="active"\]\)/);
assert.match(html,/class="studio-pass-art"/);
assert.match(html,/class="studio-pass-info"/);
assert.match(html,/studio-scene-svg/);
assert.match(html,/studio-scene-cut/);
assert.match(html,/STUDIO_SCENES/);
assert.match(html,/strokeDashoffset:0/);
assert.match(html,/studio-card:not\(\[data-position="active"\]\)\{display:none/);
assert.match(html,/c\.tabIndex=delta===0\?0:-1/);
const more=services.concat([{id:'m',name:'Muse AI',price_egp:29,stock:8},{id:'cv',name:'Canva Business',price_egp:349,stock:5},{id:'e',name:'edX Premium',price_egp:180,stock:1},{id:'v',name:'Express VPN',price_egp:100,stock:2}]);
assert.equal(w.selectStudioProducts(more).length,6);
assert.equal(w.selectStudioProducts(more).at(-1).brand.key,'education');
assert.match(html,/studioMarkSettle 680ms/);
assert.match(html,/gsap-3\.13\.0\.min\.js[^>]*integrity=/);
assert.match(html,/window\.gsap\.timeline/);
assert.match(html,/studioMotionContext\.revert/);
assert.match(html,/if\(!card\|\|studioReducedMotion\(\)/);
assert.match(html,/hero\.dataset\.studioMotion=canRotate\?'on':'off'/);
console.log('AI Studio pass structure, motion, selection, navigation, reduced motion, refresh and safe text assertions passed.');
