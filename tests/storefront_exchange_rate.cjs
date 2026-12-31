const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const html=fs.readFileSync(path.join(__dirname,'../docs/index.html'),'utf8');
const src=html.slice(html.indexOf('function fmtPrice(egp)'),html.indexOf('function updateCartBadges()'));
const ctx={STORE:{usd_egp:56.5},CURRENCY:'USD'};vm.createContext(ctx);vm.runInContext(src,ctx);
const price=value=>vm.runInContext('fmtPrice('+value+')',ctx);
assert.equal(price(480),'$8.50 USD');
assert.equal(price(56.5),'$1.00 USD');
assert.equal(price(565),'$10.00 USD');
assert.equal(price(29),'$0.51 USD');
assert.equal(price(163.85),'$2.90 USD');
assert.equal(price(960),'$16.99 USD');
ctx.CURRENCY='EGP';assert.equal(price(480),'480 EGP');assert.equal(price(163.85),'163.85 EGP');
ctx.CURRENCY='USD';ctx.STORE.usd_egp=60;assert.equal(price(480),'$8.00 USD');
for(const bad of [0,Infinity,-1,null,'bad',NaN]){ctx.STORE.usd_egp=bad;assert.equal(price(480),'$8.50 USD');}
assert.match(html,/fxv=\$\{encodeURIComponent\(storefrontUsdRate\(\)\)\}-2/);
assert.match(html,/Store conversion rate/);
assert.match(html,/Number\.isFinite\(rate\) && rate > 10/);
assert.match(html,/if \(!\['USD','EGP'\]\.includes\(localStorage\.getItem\('ss_currency'\)\)\) CURRENCY=urlLang/);
console.log('19 storefront FX assertions passed.');
