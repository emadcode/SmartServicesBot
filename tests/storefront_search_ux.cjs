const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {JSDOM}=require('jsdom');
const html=fs.readFileSync(path.join(__dirname,'../docs/index.html'),'utf8');
const dom=new JSDOM('<input id="srvSearchInput"><div id="srvSearchSuggest"></div><select id="srvMaxPrice"><option value="0">All</option><option value="100">100</option><option value="600">600</option></select><select id="srvDurFilter"><option value="all">All</option><option value="month">Month</option><option value="2m">2m</option><option value="3m">3m</option></select><select id="srvSortSelect"><option value="popular">Popular</option></select>',{runScripts:'outside-only'});
const w=dom.window,d=w.document;
w.HTMLElement.prototype.scrollIntoView=function(){};
const from=html.indexOf('const storeAliases = ['),to=html.indexOf('async function checkModalWallet()',from);
const fn=html.slice(from,to);
let chosen=[];
const sample=[
 {id:'26',name:'ChatGPT Plus - 1 Month | ضمان',cat_label:'AI',price_egp:480,old_price_egp:648,stock:22,duration:'1 Month',sold_count:8},
 {id:'note',name:'ChatGPT <img src=x onerror=alert(1)> 2 months',cat_label:'AI',price_egp:90,stock:0,duration:'2 months',sold_count:4},
 {id:'other',name:'ChatGPT 3 months',cat_label:'Other',price_egp:250,stock:3,duration:'3 months',sold_count:3}
];
w.STORE={services:sample,usd_egp:56.5};w.CURRENT_CAT='ALL';w.CURRENT_QF='all';w.CURRENT_SORT='popular';w.WISHLIST=[];w._STORE_LOAD_STATE='ready';w._isEn=()=>true;w.fmtPrice=x=>String(x)+' EGP';w.escapeHtml=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');w.openSrvModal=sid=>chosen.push(sid);
w.eval(fn);
const inp=d.getElementById('srvSearchInput'),box=d.getElementById('srvSearchSuggest'),price=d.getElementById('srvMaxPrice'),duration=d.getElementById('srvDurFilter');
inp.focus();inp.value='شات جي بي تي';w.renderSearchSuggestions();
assert.equal(box.querySelectorAll('[role="option"]').length,3);
assert.equal(box.querySelectorAll('img').length,0);
assert.equal(inp.getAttribute('aria-expanded'),'true');
function key(k){let e=new w.KeyboardEvent('keydown',{key:k,cancelable:true,bubbles:true});w.handleSearchSuggestionKey(e);return e;}
assert(key('ArrowDown').defaultPrevented);
assert.equal(inp.getAttribute('aria-activedescendant'),'srvSuggestOption0');
assert.equal(box.querySelector('[aria-selected="true"]').id,'srvSuggestOption0');
assert(key('ArrowUp').defaultPrevented);
assert.equal(inp.getAttribute('aria-activedescendant'),'srvSuggestOption2');
assert(key('Enter').defaultPrevented);
assert.deepEqual(chosen,['other']);
assert.equal(inp.getAttribute('aria-expanded'),'false');
price.value='100';w.CURRENT_QF='avail';w.renderSearchSuggestions();
assert.equal(box.children.length,0);
w.CURRENT_QF='all';w.renderSearchSuggestions();
assert.equal(box.children.length,1);
assert.match(box.textContent,/2 months/);
duration.value='month';w.renderSearchSuggestions();
assert.equal(box.children.length,0);
duration.value='2m';w.renderSearchSuggestions();
assert.equal(box.children.length,1);
w.CURRENT_CAT='Other';w.renderSearchSuggestions();
assert.equal(box.children.length,0);
w.CURRENT_CAT='ALL';w.CURRENT_QF='wishlist';w.WISHLIST=['26'];price.value='600';duration.value='all';w.renderSearchSuggestions();
assert.equal(box.children.length,1);assert.match(box.textContent,/480 EGP/);
assert(key('Escape').defaultPrevented);assert.equal(inp.getAttribute('aria-expanded'),'false');
assert.equal(d.activeElement,inp);
w.syncCatalogFilterLabels();assert.equal(duration.options[2].textContent,'2 months');
assert.equal(price.options[1].textContent,'Up to 100 EGP');
w._isEn=()=>false;w.syncCatalogFilterLabels();assert.equal(duration.options[2].textContent,'شهران');assert.equal(price.options[1].textContent,'حتى 100 EGP');
assert.match(html,/role="combobox" aria-autocomplete="list"/);
assert.match(html,/s.stock!=null&&!\(Number\(s.stock\)>0\)\?'disabled'/);
assert.match(html,/id="compareModalOverlay"[^>]*role="dialog"/);
assert.match(html,/class="p-base-price"/);
assert.match(html,/const returnPoint=_catalogReturn/);
console.log('Storefront search and purchase UI regression assertions passed.');
