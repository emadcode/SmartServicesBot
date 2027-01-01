const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {JSDOM}=require('jsdom');
const root=path.join(__dirname,'../docs'),html=fs.readFileSync(path.join(root,'index.html'),'utf8');
const css=fs.readFileSync(path.join(root,'assets/product-worlds-cinema.css'),'utf8');
const start=html.indexOf('<section class="product-worlds"'),end=html.indexOf('</section>',start)+10;
const dom=new JSDOM(html.slice(start,end)+'<section id="cinemaCollections" hidden><div id="cinemaCollectionGrid"></div></section>',{runScripts:'outside-only'}),w=dom.window;
w.matchMedia=()=>({matches:true,addEventListener(){}});w.HTMLMediaElement.prototype.pause=function(){};w.HTMLMediaElement.prototype.load=function(){};
for(const file of ['product-worlds','compact-showcase','product-worlds-cinema'])w.eval(fs.readFileSync(path.join(root,'assets',file+'.js'),'utf8'));
const services=[
{id:'1',name:'ChatGPT Plus',cat_label:'AI Tools',stock:2,price_egp:480},
{id:'2',name:'Canva Pro',cat_label:'Design',stock:9,price_egp:25},
{id:'3',name:'edX',cat_label:'Courses',stock:9,price_egp:33},
{id:'4',name:'Surfshark VPN',cat_label:'VPN & Privacy',stock:1,price_egp:30},
{id:'5',name:'Zoom Pro',cat_label:'Productivity',stock:1,price_egp:30},
{id:'6',name:'Claude',cat_label:'AI Tools',stock:0,price_egp:200}];
let selected=[],opened=[];
const options={ready:true,en:true,label:String,select:x=>selected.push(x)};
w.CinemaCollections.render(services,options);
const section=w.document.getElementById('cinemaCollections'),items=[...section.querySelectorAll('.cinema-collection')];
assert.equal(items.length,4);assert(!section.hidden);assert.deepEqual(items.map(el=>el.dataset.category),['AI Tools','Design','Courses','VPN & Privacy']);
items[1].click();assert.deepEqual(selected,['Design']);
assert.equal(items[0].querySelector('small').textContent,'2 subscriptions');
for(const item of items)assert(item.querySelector('img').getAttribute('src').startsWith('/assets/'));
w.CinemaCollections.render(services,options);assert.equal(section.querySelector('.cinema-collection'),items[0]);
w.CinemaCollections.render(services,{...options,en:false,label:x=>'عربي '+x});assert.match(section.textContent,/عربي AI Tools/);
w.CinemaCollections.render(services,{...options,ready:false});assert(section.hidden);assert(!section.querySelector('.cinema-collection'));
w.ProductWorlds.renderCompact(w.document.getElementById('aiStudioHero'),services,{ready:true,en:true,asset:()=>'/bot_logo.png',open:x=>opened.push(x),price:n=>n+' EGP'});
assert.equal(w.document.querySelectorAll('.demo-illustration').length,1);assert.equal(w.document.querySelectorAll('video').length,0);assert(w.document.querySelector('.demo-illustration svg'));
assert.equal(w.document.querySelectorAll('.cinema-tab-logo').length,3);
w.document.querySelector('.demo-tab[data-key="canva"]').click();
assert.match(w.document.querySelector('.demo-price').textContent,/25 EGP/);
w.document.querySelector('.demo-cta').click();assert.deepEqual(opened,['2']);
assert.equal(w.document.querySelector('.demo-illustration').dataset.clip,'canva');
assert.match(html,/products-grid" id="servicesGrid"/);assert.match(html,/ss_visual_grid_view_v1/);assert.match(css,/grid-template-areas:"media" "tabs" "progress" "info"/);assert.match(css,/prefers-reduced-motion/);
assert.match(html,/addToCart\(\$\{inlineJsArg\(s.id\)\}/);assert.match(html,/openSrvModal\(\$\{inlineJsArg\(s.id\)\}/);
console.log('Subscription Cinema: real category collections, semantic actions, language reset, no-media-on-load, genuine price, catalogue default, and responsive CSS contracts passed.');
dom.window.close();
