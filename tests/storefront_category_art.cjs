const assert=require('node:assert/strict');
const fs=require('node:fs');const path=require('node:path');const vm=require('node:vm');
const html=fs.readFileSync(path.join(__dirname,'../docs/index.html'),'utf8');
const take=(a,b)=>html.slice(html.indexOf(a),html.indexOf(b,html.indexOf(a)));
const ctx=vm.createContext({});vm.runInContext(take('function _catLucideIcon','function _stripRawHtml'),ctx);
function art(c,list){return ctx.categoryArtwork(c,list)}
const courses='🎓 الكورسات والتعليم',vpn='🛡️ خدمات VPN وحماية';
assert.match(art(courses,[{cat_label:courses,name:'edX course'}]),/data-art="education"/);
assert.doesNotMatch(art(courses,[{cat_label:courses,name:'edX course'}]),/cat-brand-mark|<img|\/logos\//);
assert.doesNotMatch(art(courses,[{cat_label:vpn,name:'edX course'}]),/cat-brand-mark/);
assert.match(art('Entertainment',[]),/data-art="entertainment"/);
assert.match(art('AI tools',[]),/data-art="ai"/);
assert.match(art('البرمجة وأدوات المطورين',[]),/data-art="coding"/);
assert.match(art('التصميم والمونتاج',[]),/data-art="design"/);
assert.match(art(vpn,[]),/data-art="security"/);
assert.match(art('الإنتاجية والحسابات',[]),/data-art="productivity"/);
assert.match(art('ALL',[]),/data-art="all"/);
assert.match(art('unmapped <script>alert(1)</script>',[]),/data-art="other"/);
assert.doesNotMatch(art('unmapped <img src=x onerror=alert(1)>',[{cat_label:'unmapped <img src=x onerror=alert(1)>',name:'<script>alert(1)</script>'}]),/<script|onerror=alert/);
for(const cat of ['ALL',courses,vpn,'AI tools','البرمجة','التصميم','الإنتاجية والحسابات','Entertainment','other']){
 const x=art(cat,[{cat_label:cat,name:'Zoom Canva ChatGPT Netflix'}]);
 assert.match(x,/<svg class="cat-art-svg"/);
 assert.doesNotMatch(x,/cat-brand-mark|<img|\/logos\//);
}
assert.match(html,/\.cat-cards-grid \{display:flex;[^}]*overflow-x:auto/);
assert.match(html,/vGrid\.innerHTML = cats\.map/);
assert.match(html,/vGrid\.scrollLeft=previousScroll/);
assert.match(html,/body\.user-light-mode \.cat-card-art/);
assert.match(html,/role="group" aria-label="فئات الخدمات"/);
assert.match(html,/aria-pressed="\$\{c === CURRENT_CAT\}" class="cat-card/);
assert.match(html,/categoryArtwork\(c\)/);
assert.match(html,/aria-controls="visualCatsGrid" aria-expanded="false"/);
assert.match(html,/toggleMarketCategories\(this\)/);
console.log('Semantic category illustrations, vendor independence, expanded navigation and light-mode assertions passed.');
