/* Studio navigation, live order charts and service emoji editor. */
function studioEl(tag, cls, text) {
  const el=document.createElement(tag);
  if(cls)el.className=cls;
  if(text!==undefined)el.textContent=text;
  return el;
}
let studioMappings={},studioSelected='',studioPack='';
const studioThumbUrls=new Set();
window.addEventListener('pagehide',()=>{studioThumbUrls.forEach(url=>URL.revokeObjectURL(url));studioThumbUrls.clear();});
const STUDIO_REPLY_MENU=[
  {key:'menu_services',label:'🛍️ المنتجات',full:true},
  {key:'menu_account',label:'👤 حسابي'},
  {key:'menu_referrals',label:'🎁 الدعوات'},
  {key:'menu_support',label:'💬 الدعم الفني'},
  {key:'menu_orders',label:'📦 طلباتي'},
  {key:'menu_reseller',label:'🌐 واجهة الموزعين API',full:true}
];
const STUDIO_INLINE_MENU=[
  {key:'menu_website',label:'🌐 زر الموقع'},
  {key:'menu_topup',label:'💲 المحفظة / الشحن'},
  {key:'menu_more',label:'🎁 الهدايا'},
  {key:'menu_guide',label:'🔑 API الموزعين (الترحيب)'},
  {key:'menu_clear',label:'🧹 مسح المحادثة'},
  {key:'menu_vendor',label:'🤝 كن موزعاً / شريكاً'},
  {key:'menu_lang',label:'🌐 زر اللغة'}
];
function studioEmojiMount() {
  const page=ccEl('tab-bot_emojis');if(!page||ccEl('ccEmojiStudio'))return;
  const legacy=studioEl('details','cc-emoji-legacy');
  legacy.append(studioEl('summary','','أدوات الإيموجي المتقدمة'));
  while(page.firstChild)legacy.append(page.firstChild);
  const studio=studioEl('div');studio.id='ccEmojiStudio';
  studio.innerHTML='<div class="cc-emoji-intro"><section class="cc-panel cc-emoji-card"><h3>استيراد إيموجي</h3><p>الصق رابط حزمة تيليجرام أو رابط إيموجي مخصص لمعاينته.</p><label class="cc-emoji-field">رابط تيليجرام أو المعرّف<input id="ccEmojiLink" dir="ltr" placeholder="https://t.me/addemoji/PackName"></label><div class="cc-actions"><button type="button" class="cc-btn cc-primary" id="ccEmojiImport">معاينة</button><button type="button" class="cc-btn" id="ccEmojiAI" disabled>تحليل وربط تلقائي بالذكاء الاصطناعي</button></div><div id="ccEmojiFeedback" class="cc-emoji-feedback" role="status"></div></section><section class="cc-panel cc-emoji-card"><h3>ربط بخدمة</h3><p>اختر الخدمة والإيموجي ثم احفظ الربط. <small id="ccEmojiSvcCount" style="opacity:.78;"></small></p><label class="cc-emoji-field">بحث في الخدمات والأقسام<input id="ccEmojiServiceSearch" type="search" placeholder="🔎 ابحث باسم أي خدمة أو قسم (متوفر أو غير متوفر)..."></label><label class="cc-emoji-field">الخدمة أو الزر<select id="ccEmojiService"></select></label><label class="cc-emoji-field">معرّف الإيموجي<input id="ccEmojiId" dir="ltr" inputmode="numeric" placeholder="custom_emoji_id"></label><div id="ccEmojiPreview" class="cc-emoji-preview">اختر إيموجي للمعاينة</div><div class="cc-actions"><button type="button" class="cc-btn cc-primary" id="ccEmojiSave">حفظ الربط</button><button type="button" class="cc-btn" id="ccEmojiRemove">إزالة الربط</button></div></section></div><section class="cc-panel cc-emoji-card" id="ccBotReplyMenuPanel"><div class="cc-panel-head"><div><h3>⌨️ أزرار القائمة السفلية للبوت (اختر من القائمة...)</h3><p>تستخدم إيموجيات تيليجرام الرسمية افتراضياً، ويمكنك تعديل أي زر بالضغط عليه ثم حفظ الربط.</p></div><div class="cc-actions"><button type="button" class="cc-btn" id="ccEmojiResetMenuBtn">✨ إرجاع لإيموجي تيليجرام الرسمي</button><button type="button" class="cc-btn" id="ccEmojiPreviewMenuBtn">📲 تحديث القائمة في تيليجرام</button></div></div><div id="ccEmojiReplyKbd" class="cc-tg-kbd" role="group" aria-label="أزرار القائمة السفلية للبوت"></div><p style="margin:12px 0 4px;">أزرار رسالة الترحيب والإضافية:</p><div id="ccEmojiInlineRow" class="cc-tg-subrow"></div></section><section class="cc-panel cc-emoji-card" id="ccEmojiGalleryPanel" hidden><h3>معرض الحزمة</h3><p>اضغط على الإيموجي لاختياره للخدمة المحددة.</p><div id="ccEmojiGallery" class="cc-emoji-gallery"></div></section><section class="cc-panel cc-emoji-card"><div class="cc-panel-head"><div><h3>الإيموجيات المربوطة</h3><p>اختر خدمة لتعديل إيموجيها.</p></div><button type="button" class="cc-btn" id="ccEmojiReload">تحديث</button></div><div class="studio-filter"><input type="search" id="studioMapSearch" placeholder="ابحث بالاسم أو رقم الخدمة" aria-label="بحث في الروابط"><select id="studioMapType" aria-label="نوع الربط"><option value="">كل الروابط</option><option value="service">الخدمات</option><option value="brand">الأقسام</option><option value="menu">الأزرار</option></select><small id="studioMapTotal" role="status"></small></div><div id="ccEmojiMap" class="cc-emoji-map"></div></section>';
  page.append(studio,legacy);
  const select=ccEl('ccEmojiService');
  Array.from(ccEl('botEmojiServiceKey')?.options||[]).forEach(o=>select.add(new Option(o.textContent,o.value)));
  ccEl('ccEmojiImport').addEventListener('click',studioImport);
  ccEl('ccEmojiAI').addEventListener('click',studioAnalyze);
  ccEl('ccEmojiSave').addEventListener('click',()=>studioSave(false));
  ccEl('ccEmojiRemove').addEventListener('click',()=>studioSave(true));
  ccEl('studioMapSearch').oninput=studioFilterMap;
  ccEl('studioMapType').onchange=studioFilterMap;
  ccEl('ccEmojiReload').addEventListener('click',studioLoad);
  ccEl('ccEmojiResetMenuBtn')?.addEventListener('click',studioResetMenuEmojis);
  ccEl('ccEmojiPreviewMenuBtn')?.addEventListener('click',studioPreviewReplyMenu);
  select.addEventListener('change',()=>{studioSelectId(studioMappings[select.value]||'');studioSyncMenuPressed();});
  ccEl('ccEmojiId').addEventListener('input',()=>studioSelectId(ccEl('ccEmojiId').value,false));
  ccEl('ccEmojiServiceSearch')?.addEventListener('input',()=>{
    const previous=select.value;
    studioRenderServiceOptions(ccEl('ccEmojiServiceSearch').value);
    if(previous!==select.value)select.dispatchEvent(new Event('change'));
  });
  studioRenderBotMenus();
}
function studioSyncMenuPressed() {
  const cur=ccEl('ccEmojiService')?.value||'';
  document.querySelectorAll('.cc-tg-btn,.cc-tg-subbtn').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.key===cur)));
}
function studioSelectKey(key) {
  const select=ccEl('ccEmojiService');if(!select)return;
  const srch=ccEl('ccEmojiServiceSearch');if(srch&&srch.value){srch.value='';studioRenderServiceOptions('');}
  if(!Array.from(select.options).some(o=>o.value===key))select.add(new Option(key,key));
  select.value=key;
  studioSelectId(studioMappings[key]||'');
  studioSyncMenuPressed();
  ccEl('ccEmojiId')?.focus();
}
function studioRenderBotMenus() {
  const kbd=ccEl('ccEmojiReplyKbd'),row=ccEl('ccEmojiInlineRow');if(!kbd||!row)return;
  const cur=ccEl('ccEmojiService')?.value||'';
  kbd.replaceChildren();
  STUDIO_REPLY_MENU.forEach(item=>{
    const hasCustom=!!studioMappings[item.key];
    const b=studioEl('button','cc-tg-btn'+(item.full?' cc-tg-btn-full':''));
    b.type='button';b.dataset.key=item.key;b.setAttribute('aria-pressed',String(item.key===cur));
    b.append(studioEl('span','',item.label),studioEl('small','',hasCustom?'مخصص ✓':'تيليجرام رسمي'));
    b.addEventListener('click',()=>studioSelectKey(item.key));
    kbd.append(b);
  });
  row.replaceChildren();
  STUDIO_INLINE_MENU.forEach(item=>{
    const hasCustom=!!studioMappings[item.key];
    const b=studioEl('button','cc-tg-subbtn');
    b.type='button';b.dataset.key=item.key;b.setAttribute('aria-pressed',String(item.key===cur));
    b.textContent=item.label+(hasCustom?' ✓':'');
    b.addEventListener('click',()=>studioSelectKey(item.key));
    row.append(b);
  });
}
async function studioResetMenuEmojis() {
  if(!confirm('هل تريد إرجاع جميع أزرار القوائم السفلية والترحيب لإيموجيات تيليجرام الرسمية؟'))return;
  const btn=ccEl('ccEmojiResetMenuBtn');
  if(btn)btn.disabled=true;
  studioFeedback('جاري إرجاع أزرار القوائم لإيموجي تيليجرام الرسمي...');
  try{
    const r=await api('/admin/api/custom-emojis/reset-menu',{});
    if(!r||r.status!=='ok')throw new Error((r&&r.error)||'تعذر الإرجاع');
    studioMap(r.custom_emojis);
    const cur=ccEl('ccEmojiService')?.value||'';
    if(cur&&!studioMappings[cur])studioSelectId('');
    studioFeedback('تم إرجاع جميع أزرار القوائم لإيموجي تيليجرام الرسمي بنجاح.');
  }catch(e){studioFeedback('تعذر الإرجاع: '+e.message);}
  finally{if(btn)btn.disabled=false;}
}
async function studioPreviewReplyMenu() {
  const btn=ccEl('ccEmojiPreviewMenuBtn');
  if(btn)btn.disabled=true;
  studioFeedback('جاري إرسال القائمة السفلية المحدّثة إلى حسابك على تيليجرام...');
  try{
    const r=await api('/admin/api/custom-emojis/preview-menu',{lang:'ar'});
    if(!r||r.status!=='ok')throw new Error((r&&r.error)||'تعذر إرسال القائمة');
    studioFeedback('تم إرسال القائمة السفلية المحدّثة إلى تيليجرام بنجاح.');
  }catch(e){studioFeedback('تعذر تحديث القائمة في تيليجرام: '+e.message);}
  finally{if(btn)btn.disabled=false;}
}
function studioFeedback(text){const el=ccEl('ccEmojiFeedback');if(el)el.textContent=text;}
function studioSelectId(id,write=true) {
  studioSelected=String(id||'').trim();
  if(write)ccEl('ccEmojiId').value=studioSelected;
  const preview=ccEl('ccEmojiPreview');
  preview.replaceChildren();
  const tile=Array.from(document.querySelectorAll('.cc-emoji-tile')).find(b=>b.dataset.id===studioSelected);
  const image=tile?.querySelector('img');
  if(image?.src){const copy=studioEl('img');copy.src=image.src;copy.alt='الإيموجي المحدد';preview.append(copy);}
  else if(studioSelected)preview.append(studioIcon(studioSelected));
  preview.append(studioEl('span','',studioSelected?'الإيموجي المحدد · '+studioSelected:'اختر إيموجي للمعاينة'));
  document.querySelectorAll('.cc-emoji-tile').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.id===studioSelected)));
  studioSyncMenuPressed();
}
let studioCatalog={brands:[],services:[]};
function studioRenderServiceOptions(query='') {
  const select=ccEl('ccEmojiService');if(!select)return;
  const prevVal=select.value;
  const q=String(query||'').trim().toLowerCase();
  const baseOpts=Array.from(ccEl('botEmojiServiceKey')?.options||[]).map(o=>({value:o.value,text:o.textContent}));
  const brands=Array.isArray(studioCatalog.brands)?studioCatalog.brands:[];
  const svcs=Array.isArray(studioCatalog.services)?studioCatalog.services:[];
  const cntEl=ccEl('ccEmojiSvcCount');
  if(cntEl&&(brands.length||svcs.length))cntEl.textContent=`(${brands.length} قسم · ${svcs.length} خدمة مسحوبة)`;
  select.replaceChildren();
  const addGroup=(label,arr)=>{
    if(!arr.length)return;
    const og=document.createElement('optgroup');og.label=label;
    arr.forEach(it=>og.append(new Option(it.text,it.value)));
    select.append(og);
  };
  const brandItems=brands.filter(b=>!q||String(b.label||'').toLowerCase().includes(q)||String(b.key||'').toLowerCase().includes(q)).map(b=>({
    value:b.key,
    text:`${b.available?'🟢':'🔴'} ${b.label} (${b.count}) — ${b.available?'متوفر':'غير متوفر'}${studioMappings[b.key]?' ✓':''}`
  }));
  const svcItems=svcs.filter(s=>!q||String(s.name||'').toLowerCase().includes(q)||String(s.category||'').toLowerCase().includes(q)||String(s.key||'').toLowerCase().includes(q)).map(s=>{
    const dot=s.availability==='available'?'🟢':(s.availability==='out_of_stock'?'🟡':'🔴');
    const stLbl=s.availability==='available'?'متوفرة':(s.availability==='out_of_stock'?'نفذت':'غير متوفرة');
    return {value:s.key,text:`${dot} ${s.name} [${stLbl}]${studioMappings[s.key]?' ✓':''}`};
  });
  const menuKeys=new Set(['menu_website','menu_services','menu_topup','menu_more','menu_account','menu_support','menu_guide','menu_clear','menu_vendor','menu_referrals','menu_orders','menu_reseller','menu_lang','search','refresh','home','back','prev','next']);
  const menuItems=baseOpts.filter(o=>menuKeys.has(o.value)||(!brands.length&&!svcs.length)).filter(o=>!q||o.text.toLowerCase().includes(q)||o.value.toLowerCase().includes(q));
  addGroup('📁 الأقسام والعلامات (الكل — متوفر وغير متوفر)',brandItems);
  addGroup('📦 جميع الخدمات المسحوبة (متوفرة وغير متوفرة)',svcItems);
  addGroup('🎛️ أزرار القائمة الرئيسية والتنقل',menuItems);
  const mappedExtra=Object.keys(studioMappings).filter(k=>!k.startsWith('pack_')&&!Array.from(select.options).some(o=>o.value===k)&&(!q||k.toLowerCase().includes(q))).map(k=>({value:k,text:`${k} ✓`}));
  addGroup('🔗 روابط مخصصة أخرى',mappedExtra);
  if(prevVal&&Array.from(select.options).some(o=>o.value===prevVal))select.value=prevVal;
}
ssV3Titles.bot_emojis='استوديو الإيموجي';
const studioImages=new Map();
function studioIcon(id){
  const img=studioEl('img','studio-icon');
  img.alt='إيموجي الخدمة';
  if(!id){img.hidden=true;return img;}
  const tile=[...document.querySelectorAll('#ccEmojiGallery button')].find(b=>b.dataset.id===id);
  const url=tile?.querySelector('img')?.src;
  if(url)img.src=url;
  else{
    if(!studioImages.has(id)){
      const pending=fetch((API_BASE||'')+'/admin/api/custom-emojis/thumb/'+encodeURIComponent(id),{headers:{'X-Admin-Key':ADMIN_KEY||''}})
        .then(r=>r.ok?r.blob():null).then(blob=>{
          if(!blob)return '';
          const src=URL.createObjectURL(blob);studioThumbUrls.add(src);return src;
        }).catch(()=> '');
      studioImages.set(id,pending);
    }
    studioImages.get(id).then(src=>{if(src)img.src=src;else{img.hidden=true;studioImages.delete(id);}});
  }
  return img;
}
function syncOfferIcon(){
  const input=ccEl('offerEmojiId');if(!input)return;
  const sid=String(ccEl('pcServiceSelect')?.value||'').toLowerCase();
  const service=studioCatalog.services.find(s=>String(s.id).toLowerCase()===sid);
  const id=sid?(service?.icon_id||studioMappings['srv_'+sid]||studioMappings[service?.category]||''):'';
  if(!input.readOnly)input.dataset.unlinked=input.value;
  input.readOnly=!!id;
  input.value=id||input.dataset.unlinked||'';
  const badge=document.querySelector('.offer-emoji-badge');
  if(badge)badge.replaceChildren(studioIcon(id),id?'مرتبط بالخدمة تلقائيًا':'اختر إيموجي للعرض');
  const preview=ccEl('offerPreviewName');
  const shown=preview?.querySelector('.studio-icon');
  if(shown?.dataset.icon!==id){
    shown?.remove();
    if(preview&&id){const img=studioIcon(id);img.dataset.icon=id;preview.prepend(img);}
  }
  for(const key of ['offerDefault','offerImport','offerEmojiLink'])if(ccEl(key))ccEl(key).disabled=!!id;
  if(ccEl('offerGallery'))ccEl('offerGallery').hidden=!!id;
}
function studioFilterMap(){
  const q=ccEl('studioMapSearch').value.trim().toLowerCase();
  const mode=ccEl('studioMapType').value;
  let total=0;
  ccEl('ccEmojiMap').querySelectorAll('button').forEach(b=>{
    b.hidden=!!((mode&&b.dataset.kind!==mode)||!b.dataset.search.includes(q));
    if(!b.hidden)total++;
  });
  ccEl('studioMapTotal').textContent=total?'عدد النتائج '+total:'لا توجد نتائج مطابقة';
}
function studioMap(map) {
  studioMappings=map||{};
  const select=ccEl('ccEmojiService'),grid=ccEl('ccEmojiMap');if(!select||!grid)return;
  studioRenderServiceOptions(ccEl('ccEmojiServiceSearch')?.value||'');
  const labelByKey={};
  STUDIO_REPLY_MENU.forEach(m=>labelByKey[m.key]=m.label);
  STUDIO_INLINE_MENU.forEach(m=>labelByKey[m.key]=m.label);
  (studioCatalog.brands||[]).forEach(b=>labelByKey[b.key]=b.label);
  (studioCatalog.services||[]).forEach(s=>labelByKey[s.key]=s.name);
  studioRenderBotMenus();
  grid.replaceChildren();
  Object.entries(studioMappings).filter(([k])=>!k.startsWith('pack_')).sort(([a],[b])=>a.localeCompare(b)).forEach(([key,id])=>{
    const button=studioEl('button','cc-map-item');button.type='button';
    const kind=key.startsWith('srv_')?'service':key.startsWith('menu_')||[...STUDIO_REPLY_MENU,...STUDIO_INLINE_MENU].some(m=>m.key===key)?'menu':'brand';
    button.dataset.kind=kind;
    button.dataset.search=((labelByKey[key]||'')+' '+key).toLowerCase();
    button.dataset.id=id;
    const title=studioEl('strong','',labelByKey[key]||key);
    title.dir='auto';title.title=title.textContent;
    const meta=studioEl('small','',kind==='service'?'خدمة · '+key.slice(4):kind==='menu'?'زر القائمة':'قسم');
    button.append(title,meta,studioEl('span','studio-edit','تعديل'));
    button.addEventListener('click',()=>{
      const srch=ccEl('ccEmojiServiceSearch');if(srch&&srch.value){srch.value='';studioRenderServiceOptions('');}
      if(!Array.from(select.options).some(o=>o.value===key))select.add(new Option(key,key));
      select.value=key;studioSelectId(id);
      grid.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
      ccEl('ccEmojiId').focus();ccEl('ccEmojiService').scrollIntoView({block:'center'});
    });
    grid.append(button);
  });
  studioFilterMap();
  syncOfferIcon();
}
async function studioLoad() {
  if(!ccEl('ccEmojiMap'))return;
  try {
    const r=await api('/admin/api/custom-emojis',null);
    studioCatalog={brands:Array.isArray(r.brands)?r.brands:[],services:Array.isArray(r.services)?r.services:[]};
    studioMap(r.custom_emojis);
    const current=ccEl('ccEmojiService').value;
    if(ccEl('ccEmojiId').value===''&&current)studioSelectId(studioMappings[current]||'');
  }
  catch(e){studioFeedback('تعذر تحميل الروابط: '+e.message);}
}
function studioThumb(img,thumb) {
  if(!thumb)return;
  fetch((API_BASE||'')+'/admin/api/custom-emojis/thumb/'+encodeURIComponent(thumb),{headers:{'X-Admin-Key':ADMIN_KEY||''}})
    .then(r=>r.ok?r.blob():null).then(blob=>{
      if(!blob)return;
      const url=URL.createObjectURL(blob);studioThumbUrls.add(url);img.src=url;
    }).catch(()=>{});
}
function studioGallery(items) {
  const gallery=ccEl('ccEmojiGallery');gallery.replaceChildren();
  ccEl('ccEmojiGalleryPanel').hidden=false;
  const observer='IntersectionObserver' in window?new IntersectionObserver(entries=>{
    entries.forEach(entry=>{if(entry.isIntersecting){studioThumb(entry.target,entry.target.dataset.thumb);observer.unobserve(entry.target);}});
  }):null;
  items.forEach(item=>{
    const button=studioEl('button','cc-emoji-tile');button.type='button';button.dataset.id=item.custom_emoji_id;
    button.setAttribute('aria-pressed',String(item.custom_emoji_id===studioSelected));
    const img=studioEl('img');img.alt=item.emoji||'إيموجي';img.dataset.thumb=item.thumb_id||'';
    if(item.thumb_id){button.append(img);if(observer)observer.observe(img);else studioThumb(img,item.thumb_id);}
    else button.append(studioEl('span','',item.emoji||'✨'));
    button.append(studioEl('small','','#'+(item.index??1)));
    button.addEventListener('click',()=>{
      studioSelectId(item.custom_emoji_id);
      ccEl('ccEmojiSave').scrollIntoView({block:'center'});
      ccEl('ccEmojiSave').focus({preventScroll:true});
    });gallery.append(button);
  });
}
function studioParseLink(raw) {
  raw=String(raw||'').trim();
  const single=raw.match(/^\d{10,}$/)||raw.match(/^tg:\/\/emoji\?id=(\d{10,})$/i)||raw.match(/<tg-emoji\s+emoji-id=["'](\d{10,})["']/i);
  if(single)return {id:single[1]||single[0]};
  const pack=raw.match(/^(?:https?:\/\/)?(?:t\.me|telegram\.me)\/addemoji\/([a-z0-9_]+)(?:\?.*)?$/i)||
    raw.match(/^tg:\/\/addemoji\?set=([a-z0-9_]+)$/i);
  return pack?{pack:pack[1]}:null;
}
async function studioImport() {
  const parsed=studioParseLink(ccEl('ccEmojiLink').value);
  if(parsed?.id){
    const id=parsed.id;studioPack='';ccEl('ccEmojiAI').disabled=true;
    studioGallery([{custom_emoji_id:id,emoji:'✨',index:1}]);studioSelectId(id);studioFeedback('تم اختيار الإيموجي. اختر الخدمة واحفظ الربط.');return;
  }
  if(!parsed?.pack){studioFeedback('استخدم رابط حزمة تيليجرام أو رابط إيموجي أو معرّفًا رقميًا.');return;}
  const btn=ccEl('ccEmojiImport');btn.disabled=true;studioFeedback('جاري تحميل الحزمة...');
  try{
    const r=await api('/admin/api/custom-emojis/import-pack',{pack:parsed.pack,auto_apply:false});
    if(r.status!=='ok'||!Array.isArray(r.stickers))throw new Error(r.error||'تعذر تحميل الحزمة');
    studioPack=parsed.pack;studioGallery(r.stickers);ccEl('ccEmojiAI').disabled=!r.stickers.length;
    studioFeedback('تم تحميل '+r.stickers.length+' من '+r.count+' إيموجي للمعاينة.');
  }catch(e){studioFeedback('تعذر تحميل الحزمة: '+e.message);}
  finally{btn.disabled=false;}
}
async function studioSave(remove) {
  const key=ccEl('ccEmojiService').value,id=remove?'':ccEl('ccEmojiId').value.trim();
  if(!key||(!remove&&!/^\d{10,}$/.test(id))){studioFeedback('اختر الخدمة وأدخل معرّفًا رقميًا صحيحًا.');return;}
  try{
    const r=await api('/admin/api/custom-emojis/set-service',{key,custom_emoji_id:id});
    if(r.status!=='ok')throw new Error(r.error||'تعذر الحفظ');
    const service=studioCatalog.services.find(x=>x.key.toLowerCase()===key.toLowerCase());
    if(service)service.icon_id=id;
    studioMap(r.custom_emojis);studioSelectId(id);
    studioFeedback(remove?'تمت إزالة الربط.':'تم الحفظ. هتظهر الأيقونة مع الخدمة وعروضها الجديدة.');
    await studioLoad();
  }catch(e){studioFeedback('تعذر حفظ الربط: '+e.message);}
}
async function studioAnalyze() {
  if(!studioPack||!confirm('سيحاول التحليل ربط شعارات الحزمة بالخدمات تلقائيًا وقد يحدّث روابط موجودة. متابعة؟'))return;
  const btn=ccEl('ccEmojiAI');btn.disabled=true;studioFeedback('جاري تحليل صور الحزمة...');
  try{
    let r=await api('/admin/api/custom-emojis/vision-map',{pack:studioPack});
    if(r&&r.status==='running'){
      studioFeedback('جاري تحليل صور الحزمة في الخلفية بالذكاء الاصطناعي...');
      for(let i=1;i<=45;i++){
        await new Promise(res=>setTimeout(res,3000));
        r=await api('/admin/api/custom-emojis/vision-map/status');
        if(!r||r.status!=='running')break;
        studioFeedback('جاري تحليل صور الحزمة بالذكاء الاصطناعي... ('+(r.elapsed_sec||(i*3))+'ث)');
      }
    }
    if(!r||r.status!=='ok')throw new Error((r&&r.error)||'تعذر التحليل');
    studioMap(r.custom_emojis);
    studioFeedback('تم ربط '+r.matched_count+' قسم'+(r.services_matched?(' و '+r.services_matched+' خدمة'):'')+' بنجاح.');
  }catch(e){studioFeedback('تعذر التحليل: '+e.message);}
  finally{btn.disabled=false;}
}
function studioInit() {
  studioEmojiMount();
  const suggestions=ssNoraSuggestionsFor;
  ssNoraSuggestionsFor=function(tab){
    const contextual={
      bot_emojis:['اشرحيلي إزاي أربط إيموجي بخدمة معينة','إيه الفرق بين المعاينة والربط التلقائي؟','اقترحي توزيعًا واضحًا لإيموجيات الخدمات'],
      users:['لخصي نشاط العملاء المتاح','مين العملاء اللي محتاجين متابعة حسب البيانات؟','قارني نمو العملاء بالفترة السابقة'],
      prices:['حللي أداء الخدمات المتاحة','إيه الخدمات الأكثر طلبًا؟','اقترحي خطوة لتحسين عرض الخدمات'],
      master:['لخصي أهم اللي حصل في المتجر النهارده','قارني نشاط الطلبات بالفترة السابقة','إيه أول حاجة محتاجة متابعة دلوقتي؟']
    };
    return contextual[tab]||suggestions(tab);
  };
  const select=ssV3Select;
  ssV3Select=function(name){select(name);if(name==='bot_emojis')studioLoad();};
}
studioInit();
