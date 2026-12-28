/* Actual importer rendering logic in a simulated DOM, no browser/network/production fixture. */
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const { JSDOM } = require('jsdom');
const html = fs.readFileSync('docs/admin.html','utf8');
const escapeFn = html.slice(html.indexOf('    function _escExtHtml('),html.indexOf('    function syncExtRowPrice('));
const source = html.slice(html.indexOf('    function extNumber('),html.indexOf("    let _RT_UPLOAD_B64"));
const dom = new JSDOM('<table><tbody id="extProvidersBody"></tbody></table><span id="extProviderCount"></span><input id="extImportedSearch"><select id="extImportedStatus"><option value=""></option><option value="soldout">soldout</option></select><span id="extImportedCount"></span><table><tbody id="extImportedBody"></tbody></table>');
const calls=[];
const ctx = vm.createContext({
  document:dom.window.document,
  STATE:{
    external_providers:[{id:'fixture',name:'Supplier <img onerror=x>',api_mode:'rest',api_url:'https://catalog.example/api',imported_count:2,last_sync_ok:true,auto_sync:false,wallet_balance:0,wallet_currency:'EGP'},{id:'file',name:'File',api_mode:'export',auto_sync:false,imported_count:1}],
    custom_services:[{id:'id-01',name:'Zero <img onerror=x>',category:'Test',is_external_api:true,ext_provider_name:'Supplier',ext_cost_egp:0,price_egp:125.50,stock:0,is_active:false,last_synced_at:'2026-12-28'},{id:'id-02',name:'Unknown',is_external_api:true,price_egp:null,stock:null,is_active:true},{id:'manual',name:'Manual',is_external_api:false}]
  },
  loadExternalProviderIntoForm:k=>calls.push(['pull',k]),
  syncExternalProvidersNow:k=>calls.push(['sync',k]),
  deleteExternalProvider:k=>calls.push(['delete-provider',k]),
  openOverrideModal:k=>calls.push(['image',k]),
  showTab:k=>calls.push(['tab',k]),
  editCustomService:s=>calls.push(['edit',s.id]),
  deleteExternalService:k=>calls.push(['delete',k]),
  confirm:()=>true
});
vm.runInContext(escapeFn+source+'\nrenderExternalApiTab();',ctx);
const doc=dom.window.document;
assert.equal(doc.querySelectorAll('#extImportedBody tr').length,2);
assert.equal(doc.querySelectorAll('#extProvidersBody tr').length,2);
assert.equal(doc.querySelectorAll('img').length,0,'untrusted markup never executed/rendered');
assert.match(doc.querySelector('#extImportedBody').textContent,/125\.5/);
assert.match(doc.querySelector('#extImportedBody').textContent,/نفد المخزون/);
assert.match(doc.querySelector('#extImportedBody').textContent,/غير محدد/);
assert(!doc.querySelector('#extImportedBody').textContent.includes('99'),'unknown stock is not invented');
assert.match(doc.querySelector('#extImportedCount').textContent,/2 من 2/);
assert(doc.querySelector('[data-prov-key="file"][data-prov-action="sync"]').disabled);
doc.querySelector('[data-service-key="id-01"][data-service-action="edit"]').click();
doc.querySelector('[data-service-key="id-01"][data-service-action="image"]').click();
doc.querySelector('[data-service-key="id-01"][data-service-action="delete"]').click();
doc.querySelector('[data-prov-key="fixture"][data-prov-action="pull"]').click();
assert.deepEqual(calls,[['tab','add_service'],['edit','id-01'],['image','id-01'],['delete','id-01'],['pull','fixture']]);
doc.getElementById('extImportedStatus').value='soldout';
vm.runInContext('renderExternalApiTab()',ctx);
assert.equal(doc.querySelectorAll('#extImportedBody tr').length,1);
assert.match(doc.getElementById('extImportedCount').textContent,/1 من 2/);
doc.getElementById('extImportedSearch').value='not present';
vm.runInContext('renderExternalApiTab()',ctx);
assert.match(doc.querySelector('#extImportedBody').textContent,/لا توجد خدمات مطابقة/);
const css=fs.readFileSync('docs/assets/external-catalog.css','utf8');
assert(css.includes('@media(max-width:1000px)')&&css.includes('grid-template-columns:minmax(0,1fr) minmax(0,1fr)')&&css.includes('min-height:44px'));
console.log('PASS: imported service/source rendering, English numbers, zero vs unknown stock, search/status filter, escaped external data, edit/image/delete/pull actions and mobile layout CSS contract.');
