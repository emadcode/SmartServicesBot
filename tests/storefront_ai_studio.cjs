/* Product Worlds replaces the former carousel. Exercise actual DOM and catalogue hooks. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {JSDOM}=require('jsdom');
const root=path.join(__dirname,'../docs'),html=fs.readFileSync(path.join(root,'index.html'),'utf8');
const section=html.slice(html.indexOf('<section class="product-worlds"'),html.indexOf('<!-- Visual Category Navigation -->'));
const d=new JSDOM(section,{runScripts:'outside-only'}),w=d.window,doc=w.document;
w.matchMedia=()=>({matches:true,addEventListener(){}});w.HTMLElement.prototype.scrollIntoView=function(){};
const services=[
{id:'bad',name:'Claude unavailable',stock:0,price_egp:300,cat_label:'AI Tools'},
{id:'c',name:'Claude API',stock:16,price_egp:200.72,cat_label:'AI Tools'},
{id:'g',name:'ChatGPT Plus',stock:22,price_egp:480,cat_label:'AI Tools'},
{id:'cv',name:'Canva Business',stock:5,price_egp:349.81,cat_label:'Design & Editing'},
{id:'e',name:'edX Premium',stock:1,price_egp:185.96,cat_label:'Courses & Learning'},
{id:'vpn',name:'ExpressVPN',stock:2,price_egp:108.75,cat_label:'VPN & Privacy'},
{id:'bad2',name:'Canva bogus',stock:5,price_egp:'NaN'},
{id:'unsafe',name:'<img onerror=alert(1)>',stock:1,price_egp:9,cat_label:'Design & Editing'}];
w.eval(fs.readFileSync(path.join(root,'assets/product-worlds.js'),'utf8'));
const groups=w.ProductWorlds.group(services);
assert.deepEqual(Array.from(groups,g=>g.key),['ai','design','learning','privacy']);
assert.equal(groups.flatMap(g=>g.picked).find(s=>s.id==='bad'),undefined);
let opened=[],catalog=[],price=v=>String(v)+' EGP';
const opts={ready:true,loading:false,en:true,asset:()=>'/bot_logo.png',price:v=>price(v),open:id=>opened.push(id),catalog:c=>catalog.push(c)};
const el=doc.getElementById('aiStudioHero');w.ProductWorlds.render(el,services,opts);
assert.equal(doc.querySelectorAll('.world-chapter').length,4);
assert.equal(doc.querySelectorAll('.world-chapter:not([hidden])').length,1);
assert.equal(doc.querySelectorAll('.world-nav button').length,4);
assert(doc.getElementById('worldMotionPause').disabled);
doc.querySelector('[data-service-id="g"]').click();assert.deepEqual(opened,['g']);
doc.querySelector('#world-learning .world-cta').click();assert.deepEqual(catalog,['Courses & Learning']);
doc.querySelector('.world-nav button[data-world="privacy"]').click();assert.equal(doc.querySelector('.world-nav button[data-world="privacy"]').getAttribute('aria-current'),'true');assert.equal(doc.querySelectorAll('.world-chapter:not([hidden])').length,1);assert.equal(doc.querySelector('.world-chapter:not([hidden])').id,'world-privacy');
const first=doc.querySelector('.world-product');price=v=>'$'+(v/56.5).toFixed(2)+' USD';w.ProductWorlds.render(el,services,opts);assert.equal(first,doc.querySelector('.world-product'));assert.match(doc.querySelector('[data-world-price="g"]').textContent,/\$8\.50 USD/);
assert.equal(doc.querySelector('[data-service-id="unsafe"] img[onerror]'),null);assert.match(doc.querySelector('[data-service-id="unsafe"] strong').textContent,/<img onerror/);
w.ProductWorlds.render(el,[],{...opts,ready:false,loading:false});assert.equal(doc.querySelectorAll('.world-chapter').length,0);assert.match(doc.querySelector('.world-empty').textContent,/No featured/);
w.ProductWorlds.render(el,[{id:'only',name:'Another service',stock:1,price_egp:20}],opts);assert.equal(doc.querySelectorAll('.world-chapter').length,1);assert.equal(doc.querySelector('.world-stage').dataset.world,'other');
const css=fs.readFileSync(path.join(root,'assets/product-worlds.css'),'utf8'),js=fs.readFileSync(path.join(root,'assets/product-worlds.js'),'utf8');
assert.match(css,/prefers-reduced-motion:reduce/);assert.match(js,/IntersectionObserver/);assert.match(js,/context\.revert/);assert.match(js,/data-prop="note"/);assert.match(js,/data-prop="tablet"/);assert.match(js,/data-prop="book"/);assert.match(js,/data-prop="shield"/);
for(const k of ['ai','design','learning','privacy'])assert(fs.existsSync(path.join(root,'assets/product-worlds',k+'.webp')));
assert.match(html,/product-worlds\.js/);assert.match(html,/product-worlds\.css/);assert.doesNotMatch(html,/<script src="\/assets\/vendor\/gsap/);assert.match(html,/lucide-0\.468\.0\.min\.js[^>]*integrity=/);assert.match(html,/compact-showcase\.js/);
console.log('Product Worlds: 4 real sections, stock filtering, category and product routing, price sync, reduced motion, safe text, fallback and local assets passed.');
const allTypes=[['ChatGPT Plus','chat'],['Claude API','code'],['Codex API','terminal'],['Muse AI','ideas'],['Grok Plus','spark'],['Canva Business','design'],['Autodesk Admin','model'],['edX Premium','book'],['Grammarly Pro','writing'],['Surfshark VPN','shield'],['eSIM 1GB','sim'],['Outlook','mail'],['Microsoft Office','office'],['Telegram','send'],['Spotify','music'],['YouTube Premium','video'],['Zoom Pro','meeting'],['Wispr Flow','voice'],['Render credit','server'],['Unknown','pass']];
const grid=doc.createElement('div');
for(const [i,[name,type]] of allTypes.entries()){
 const card=doc.createElement('div');card.className='p-card';card.dataset.serviceId=String(i);const media=doc.createElement('div');media.className='p-media';media.innerHTML='<img src="/original.jpg" alt="original">';card.append(media);grid.append(card);
 assert.equal(w.ProductWorlds.graphicType({name})[1],type);
}
const variants=allTypes.map(([name],i)=>({id:String(i),name,price_egp:10,stock:1}));
w.ProductWorlds.enhanceCatalogue(grid,variants,{en:true,asset:()=>'/bot_logo.png'});
assert.equal(grid.querySelectorAll('.service-motion-art svg').length,20);
assert.equal(new Set([...grid.querySelectorAll('.service-motion-art')].map(n=>n.dataset.artType)).size,20);
assert(grid.querySelector('.service-original-poster').hidden);
const toggle=grid.querySelector('.service-image-toggle');toggle.click();assert.equal(grid.querySelector('.service-original-poster').hidden,false);assert.equal(grid.querySelector('.service-motion-art').hidden,true);toggle.click();assert(grid.querySelector('.service-original-poster').hidden);
const stage=doc.createElement('div');w.ProductWorlds.renderProductMotion(stage,{id:'x',name:'<svg onload=evil()>',price_egp:10,stock:1},{en:true,asset:()=>'/bot_logo.png',price:String,translate:String});
assert.equal(stage.querySelector('h3').textContent,'<svg onload=evil()>');assert.equal(stage.querySelector('svg[onload]'),null);
assert(stage.querySelector('.service-shape'));
console.log('20 service graphic families, safe brand/product text, original poster toggle, product-detail art tested.');
const photography=[['ChatGPT','chatgpt'],['Claude API','claude'],['Codex','codex'],['Muse AI','muse'],['Grok','grok'],['Canva','canva'],['Picsart','picsart'],['Autodesk','autodesk'],['edX','edx'],['Udemy','udemy'],['Grammarly','grammarly'],['Express VPN','express'],['Surfshark VPN','surfshark'],['Proton VPN','proton'],['eSIM','esim'],['Outlook','outlook'],['Office 365','office'],['Windows','windows'],['Telegram','telegram'],['Spotify','spotify'],['Amazon Prime Video','prime'],['YouTube','youtube'],['Veo3','veo'],['Zoom','zoom'],['Wispr Flow','wispr'],['Render','render'],['Hostinger','hostinger']];
for(const [name,key] of photography){
  assert.equal(w.ProductWorlds.photoFor({name}),key);
  assert(fs.existsSync(path.join(root,'assets/service-art',key+'.webp')));
}
assert.equal(w.ProductWorlds.photoFor({name:'Unknown service'}),null);
assert.equal(grid.querySelector('.service-photo').getAttribute('src'),'/assets/service-reference/frames/chatgpt.webp');
console.log('27 locally hosted editorial image families; exact brand matching and unknown-service SVG fallback tested.');
const refs=JSON.parse(fs.readFileSync(path.join(root,'assets/service-reference/frames/SOURCES.json'),'utf8'));
assert.equal(Object.keys(refs).length,30);
for(const [name,key] of photography){
  assert.equal(w.ProductWorlds.publisherReferenceFor({name}),key in refs);
  if(key in refs){assert(fs.existsSync(path.join(root,'assets/service-reference/frames',key+'.webp')));assert(refs[key].source_page.startsWith('https://'));}
}
for(const [name,key] of [['Figma Edu 2Year','figma'],['Windows 10/11 Pro','windows'],['Muse AI','muse'],['Express Vpn Pc 1 year','express-pc'],['Express Vpn Mobile 1 year','express-mobile']]){assert.equal(w.ProductWorlds.photoFor({name}),key);assert(w.ProductWorlds.publisherReferenceFor({name}));assert(fs.existsSync(path.join(root,'assets/service-reference/frames',key+'.webp')));assert.equal(refs[key].width,768);assert.equal(refs[key].height,432);}
assert.match(w.ProductWorlds.logoFor({name:'Windows 11 Pro'},()=>'/bot_logo.png'),/windows_mark\.svg$/);
console.log('30 publisher visual frames, 768x432 source records, separate Windows/mobile ExpressVPN images, Figma, Windows and Muse verified.');
// Compact hero uses only available services and never starts video transfer off-screen.
w.HTMLMediaElement.prototype.pause=function(){};w.HTMLMediaElement.prototype.load=function(){};
w.IntersectionObserver=class{constructor(cb){this.cb=cb}observe(){}disconnect(){}};
w.eval(fs.readFileSync(path.join(root,'assets/compact-showcase.js'),'utf8'));
const sampleDemos=[
 {id:'g',name:'ChatGPT Plus',stock:3,price_egp:480},
 {id:'cv',name:'Canva',stock:5,price_egp:25},
 {id:'z',name:'Zoom Pro',stock:2,price_egp:89},
 {id:'bad',name:'ChatGPT unavailable',stock:0,price_egp:1}
];
assert.equal(w.CompactShowcase.choose(sampleDemos).length,3);
w.ProductWorlds.renderCompact(el,sampleDemos,opts);
assert.equal(el.querySelectorAll('.demo-video').length,1);
assert.equal(el.querySelector('.demo-video').hasAttribute('src'),false);
assert(el.querySelector('.demo-video').hasAttribute('autoplay'));
assert(el.querySelector('.demo-video').muted);
assert(el.querySelector('.demo-video').playsInline);
assert.equal(el.querySelectorAll('.demo-play,.demo-expand,.demo-next,.demo-logo').length,0);
el.querySelector('.demo-tab[data-key="canva"]').click();
assert.equal(el.querySelectorAll('.demo-video').length,1);
assert.equal(el.querySelector('.demo-video').dataset.clip,'canva');
assert.equal(el.querySelector('.demo-video').hasAttribute('src'),false);
assert.equal(el.querySelector('.demo-tab[data-key="canva"]').getAttribute('aria-current'),'true');
assert.match(html,/data-poster-src=/);assert.match(html,/_smartCatalogMarkup===markup/);
console.log('Compact media rail: availability, single selected video, deferred transfer, real product selection and catalog caching passed.');

assert.match(html,/else document\.body\.dataset\.ssPalette='graphite'/);assert.doesNotMatch(html.slice(html.indexOf('<header class="navbar">'),html.indexOf('</header>',html.indexOf('<header class="navbar">'))),/class="brand-mark"/);assert.match(css,/minmax\(0,64%\)/);assert.match(html,/checkout-product-summary/);

// Simulated visible delivery: exactly one active media source, automatic advance, pause away from viewport.
Object.defineProperty(doc,'hidden',{configurable:true,value:false});
w.matchMedia=()=>({matches:false,addEventListener(){}});
let observerCallback,observedPanel,started=0,stopped=0,sceneCallback,sceneDelay,cleared=0;
w.setTimeout=(cb,delay)=>{sceneCallback=cb;sceneDelay=delay;return 11};w.clearTimeout=()=>{cleared++};
w.IntersectionObserver=class{constructor(cb){observerCallback=cb}observe(el){observedPanel=el}disconnect(){}};
w.HTMLMediaElement.prototype.play=function(){started++;return Promise.resolve()};
w.HTMLMediaElement.prototype.pause=function(){stopped++};
w.HTMLMediaElement.prototype.canPlayType=function(){return 'probably'};
w.CompactShowcase.render(el,sampleDemos,{...opts,en:false});
let video=el.querySelector('.demo-video');assert(!video.hasAttribute('src'));
observerCallback([{target:observedPanel,isIntersecting:true,intersectionRatio:.5}]);
assert(video.hasAttribute('src'));assert(started>0);
const key=video.dataset.clip;
assert.equal(sceneDelay,10000);assert.equal(w.CompactShowcase._state().sceneMs,10000);
video.dispatchEvent(new w.Event('ended'));assert.equal(el.querySelector('.demo-video').dataset.clip,key);
sceneCallback();
video=el.querySelector('.demo-video');
assert.notEqual(video.dataset.clip,key);assert.equal(el.querySelectorAll('video').length,1);
assert(video.hasAttribute('src'));const previousStops=stopped;
observerCallback([{target:observedPanel,isIntersecting:false,intersectionRatio:0}]);
assert(stopped>previousStops);assert(cleared>0);assert.equal(w.CompactShowcase._state().timerActive,false);
const selected=w.CompactShowcase._state().key;
el.querySelector('.demo-cta').click();assert.equal(opened[opened.length-1],sampleDemos.find(x=>x.name.toLowerCase().includes(selected)).id);
console.log('Purchase-first refinement: autoplay attributes, one media source, automatic 10-second next demo, off-screen pause, no overlays, and real product CTA passed.');
