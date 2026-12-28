'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync('docs/sync.js','utf8');
const html = fs.readFileSync('docs/admin.html','utf8');
assert.match(html,/const ADMIN_API_ORIGIN = location\.origin/);
assert.match(html,/let API_BASE = ADMIN_API_ORIGIN/);
assert.match(html,/if \(nextUrl !== ADMIN_API_ORIGIN/);
assert.match(html,/if \(apiInp && apiInp !== ADMIN_API_ORIGIN\)/);
assert.match(html,/if \(requested && requested !== ADMIN_API_ORIGIN\)/);
assert.match(html,/if \(API_BASE !== ADMIN_API_ORIGIN\) throw/);

function storage(initial={}) {
 const dict = new Map(Object.entries(initial));
 return {getItem:k=>dict.get(k)||null,setItem:(k,v)=>dict.set(k,String(v)),removeItem:k=>dict.delete(k)};
}
async function check(origin, path) {
 const requests=[];
 const location={origin,pathname:path,search:'?api=https://evil.invalid',href:origin+path+'?api=https://evil.invalid'};
 const localStorage=storage({ss_api_url:'https://evil.invalid'});
 const sessionStorage=storage({ss_admin_key:'fixture-only'});
 const window={location,localStorage,sessionStorage,addEventListener(){},dispatchEvent(){}};
 const scope={window,location,localStorage,sessionStorage,URL,URLSearchParams,console,AbortController,setTimeout,clearTimeout,setInterval:()=>0,clearInterval(){},fetch:async (url,opts)=>{requests.push({url,opts});return {ok:true,headers:{get:()=> 'application/json'},json:async()=>({bot:'SmartServicesBot'})}}};
 vm.createContext(scope); vm.runInContext(source,scope);
 const sync=window.SmartSync;
 assert.equal(sync.getApiUrl(),origin);
 assert.equal(sync.setApiUrl('https://evil.invalid'),false);
 assert.equal(await sync.autoDiscoverApi('skip_current'),origin);
 await sync.fetchApi('/admin/api/state');
 assert.equal(requests.at(-1).url,origin+'/admin/api/state');
 assert.equal(requests.at(-1).opts.headers['X-Admin-Key'],'fixture-only');
 assert.equal(requests.at(-1).opts.redirect,'error');
 assert(!requests.some(x=>x.url.includes('evil.invalid')));
}
(async()=>{
 await check('https://smartservicesbot.pages.dev','/admin');
 await check('https://isolated-preview.smartservicesbot.pages.dev','/admin.html');
 await check('http://localhost:8080','/docs/admin.html');
 console.log('Admin API credentials stay on the serving origin');
})().catch(e=>{console.error(e);process.exitCode=1;});
