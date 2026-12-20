/* Studio navigation, live order charts and service emoji editor. */
const studioPrimary = ['master','orders','users','finance','tg_bot','bot_emojis','nora'];
const studioColors = ['#58dfbd','#ff997d','#e5c278','#809b91'];
function studioEl(tag, cls, text) {
  const el=document.createElement(tag);
  if(cls)el.className=cls;
  if(text!==undefined)el.textContent=text;
  return el;
}
function studioNavigation() {
  const nav=document.querySelector('#ssV3Sidebar nav');
  if(!nav)return;
  ssV3Titles.bot_emojis='استوديو الإيموجي';
  const brand=document.querySelector('#ssV3Sidebar .cc-brand');
  if(brand){brand.querySelector('strong').textContent='SmartServicesBot';brand.querySelector('small').textContent='مركز الإدارة';}
  const emoji=studioEl('button','cc-nav-item');
  emoji.type='button';emoji.dataset.ccKey='bot_emojis';
  const spark=nav.querySelector('[data-cc-key="nora"] svg');
  if(spark)emoji.append(spark.cloneNode(true));
  emoji.append(studioEl('span','','استوديو الإيموجي'));
  emoji.addEventListener('click',()=>ssV3Navigate('bot_emojis'));
  nav.append(emoji);
  const more=studioEl('details','cc-studio-more');
  more.append(studioEl('summary','','كل الأقسام ⌄'));
  const menu=studioEl('div','cc-studio-more-menu');
  Array.from(nav.querySelectorAll('[data-cc-key]')).forEach(original=>{
    const key=original.dataset.ccKey;
    if(!studioPrimary.includes(key))original.classList.add('cc-nav-extra');
    const button=studioEl('button','cc-nav-item');
    button.type='button';button.dataset.ccKey=key;
    Array.from(original.children).forEach(child=>button.append(child.cloneNode(true)));
    if(!button.textContent.trim())button.textContent=ssV3Titles[key]||key;
    button.addEventListener('click',()=>{more.open=false;ssV3Navigate(key);});
    menu.append(button);
  });
  more.append(menu);nav.append(more);
  document.addEventListener('click',e=>{if(!more.contains(e.target))more.open=false;});
}
function studioOverview() {
  const overview=ccEl('ssV3Overview'), insight=overview?.querySelector('.cc-insight');
  if(!overview||!insight)return;
  const chart=ccEl('ssV3Analytics');
  chart.querySelector('h2').textContent='نشاط الطلبات';
  chart.querySelector('.cc-panel-head p').textContent='الطلبات المكتملة وبقية الحالات خلال الفترة';
  chart.querySelector('.cc-chart-note').innerHTML='<i class="cc-legend"></i><span>مكتمل</span><i class="cc-legend" style="background:#ff997d"></i><span>بقية الحالات</span>';
  const follow=studioEl('section','cc-panel cc-studio-follow');
  follow.append(studioEl('strong','','متابعة نورا'));
  const list=ccEl('ccInsights');list.classList.add('cc-insight-list');follow.append(list);
  const ask=studioEl('button','cc-btn','اسأل نورا');ask.type='button';
  ask.addEventListener('click',()=>ssV3Navigate('nora'));follow.append(ask);
  overview.querySelector('.cc-grid').after(follow);
  insight.replaceChildren(studioEl('h2','','توزيع الحالات'),studioEl('p','','نسبة الطلبات خلال الفترة'));
  const donut=studioEl('div','cc-studio-donut');donut.id='ccStudioDonut';
  const center=studioEl('div');center.append(studioEl('b','','0'),studioEl('small','','طلب'));donut.append(center);
  const legend=studioEl('div','cc-studio-legend');legend.id='ccStudioLegend';
  insight.append(donut,legend);
}
function studioBuckets(orders,days) {
  const date=new Date(),end=Date.UTC(date.getUTCFullYear(),date.getUTCMonth(),date.getUTCDate());
  const start=end-(days-1)*86400000,count=days===7?7:days===30?10:12;
  const buckets=Array.from({length:count},(_,i)=>({date:new Date(start+Math.floor(i*days/count)*86400000),done:0,other:0,total:0}));
  const statuses=[0,0,0,0];
  orders.forEach(o=>{
    const day=Date.parse(String(o.date||'').slice(0,10)+'T00:00:00Z');
    const i=Math.floor((day-start)/86400000*count/days);
    if(!Number.isFinite(i)||i<0||i>=count)return;
    const status=String(o.status||'').toLowerCase();
    buckets[i][status==='completed'?'done':'other']++;
    buckets[i].total++;
    statuses[status==='completed'?0:status==='processing'?1:status==='pending'?2:3]++;
  });
  return {buckets,statuses};
}
function studioChart(buckets) {
  const w=550,h=204,l=32,r=10,t=12,b=29,plot=h-t-b;
  const max=Math.max(1,...buckets.map(x=>x.total)),step=(w-l-r)/buckets.length;
  let svg='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="أعمدة حالات الطلبات">';
  for(let i=0;i<=3;i++){
    const y=h-b-plot*i/3;
    svg+='<path d="M'+l+' '+y+' H'+(w-r)+'" stroke="#365044" stroke-dasharray="3 4"/><text x="'+(l-5)+'" y="'+(y+4)+'" text-anchor="end" fill="#a1b5aa" font-size="10">'+Math.round(max*i/3)+'</text>';
  }
  buckets.forEach((x,i)=>{
    const width=Math.min(28,step*.62),px=l+step*i+(step-width)/2;
    const done=x.done/max*plot,other=x.other/max*plot,base=h-b;
    svg+='<g><title>'+x.done+' مكتمل، '+x.other+' بقية الحالات</title><rect x="'+px+'" y="'+(base-done)+'" width="'+width+'" height="'+done+'" rx="3" fill="#58dfbd"/><rect x="'+px+'" y="'+(base-done-other)+'" width="'+width+'" height="'+other+'" rx="3" fill="#ff997d"/></g>';
    if(buckets.length<=7||i%2===0)svg+='<text x="'+(px+width/2)+'" y="'+(h-9)+'" text-anchor="middle" fill="#a1b5aa" font-size="10">'+new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',timeZone:'UTC'}).format(x.date)+'</text>';
  });
  return svg+'</svg>';
}
function studioRender(state) {
  if(!state||!ccEl('ccStudioDonut'))return;
  const days=ssV3Range==='week'?7:ssV3Range==='month'?30:365;
  const {buckets,statuses}=studioBuckets(Array.isArray(state.orders)?state.orders:[],days);
  ccEl('ccChart').innerHTML=studioChart(buckets);
  const total=statuses.reduce((a,b)=>a+b,0),donut=ccEl('ccStudioDonut');
  let pos=0;
  const stops=statuses.map((n,i)=>{const from=pos;pos+=total?n/total*100:0;return studioColors[i]+' '+from+'% '+pos+'%';});
  donut.style.background=total?'conic-gradient('+stops.join(',')+')':'#30463c';
  donut.querySelector('b').textContent=ccNumber(total);
  const legend=ccEl('ccStudioLegend');legend.replaceChildren();
  ['مكتمل','قيد التنفيذ','معلق','حالات أخرى'].forEach((label,i)=>{
    const row=studioEl('div'),dot=studioEl('i');dot.style.background=studioColors[i];
    row.append(dot,studioEl('span','',label),studioEl('b','',ccNumber(statuses[i])));legend.append(row);
  });
  document.querySelectorAll('#ccMetrics .cc-metric').forEach((metric,i)=>{
    const foot=metric.querySelector('.cc-metric-foot');if(!foot||i>1)return;
    const values=i===0?ssV3Series(state.orders||[],days).map(x=>x.value):buckets.map(x=>x.total);
    const max=Math.max(1,...values),points=values.map((v,j)=>j*64/Math.max(1,values.length-1)+','+(21-v/max*18)).join(' ');
    const spark=studioEl('span','cc-studio-spark');
    spark.innerHTML='<svg viewBox="0 0 64 23" width="68" height="23" aria-hidden="true"><polyline points="'+points+'" stroke="#58dfbd" fill="none" stroke-width="2" stroke-linejoin="round"/></svg>';
    foot.append(spark);
  });
}
let studioMappings={},studioSelected='',studioPack='';
const studioThumbUrls=new Set();
window.addEventListener('pagehide',()=>{studioThumbUrls.forEach(url=>URL.revokeObjectURL(url));studioThumbUrls.clear();});
function studioEmojiMount() {
  const page=ccEl('tab-bot_emojis');if(!page||ccEl('ccEmojiStudio'))return;
  const legacy=studioEl('details','cc-emoji-legacy');
  legacy.append(studioEl('summary','','أدوات الإيموجي المتقدمة'));
  while(page.firstChild)legacy.append(page.firstChild);
  const studio=studioEl('div');studio.id='ccEmojiStudio';
  studio.innerHTML='<div class="cc-emoji-intro"><section class="cc-panel cc-emoji-card"><h3>استيراد إيموجي</h3><p>الصق رابط حزمة تيليجرام أو رابط إيموجي مخصص لمعاينته.</p><label class="cc-emoji-field">رابط تيليجرام أو المعرّف<input id="ccEmojiLink" dir="ltr" placeholder="https://t.me/addemoji/PackName"></label><div class="cc-actions"><button type="button" class="cc-btn cc-primary" id="ccEmojiImport">معاينة</button><button type="button" class="cc-btn" id="ccEmojiAI" disabled>تحليل وربط تلقائي بالذكاء الاصطناعي</button></div><div id="ccEmojiFeedback" class="cc-emoji-feedback" role="status"></div></section><section class="cc-panel cc-emoji-card"><h3>ربط بخدمة</h3><p>اختر الخدمة والإيموجي ثم احفظ الربط.</p><label class="cc-emoji-field">الخدمة أو الزر<select id="ccEmojiService"></select></label><label class="cc-emoji-field">معرّف الإيموجي<input id="ccEmojiId" dir="ltr" inputmode="numeric" placeholder="custom_emoji_id"></label><div id="ccEmojiPreview" class="cc-emoji-preview">اختر إيموجي للمعاينة</div><div class="cc-actions"><button type="button" class="cc-btn cc-primary" id="ccEmojiSave">حفظ الربط</button><button type="button" class="cc-btn" id="ccEmojiRemove">إزالة الربط</button></div></section></div><section class="cc-panel cc-emoji-card" id="ccEmojiGalleryPanel" hidden><h3>معرض الحزمة</h3><p>اضغط على الإيموجي لاختياره للخدمة المحددة.</p><div id="ccEmojiGallery" class="cc-emoji-gallery"></div></section><section class="cc-panel cc-emoji-card"><div class="cc-panel-head"><div><h3>الإيموجيات المربوطة</h3><p>اختر خدمة لتعديل إيموجيها.</p></div><button type="button" class="cc-btn" id="ccEmojiReload">تحديث</button></div><div id="ccEmojiMap" class="cc-emoji-map"></div></section>';
  page.append(studio,legacy);
  const select=ccEl('ccEmojiService');
  Array.from(ccEl('botEmojiServiceKey')?.options||[]).forEach(o=>select.add(new Option(o.textContent,o.value)));
  ccEl('ccEmojiImport').addEventListener('click',studioImport);
  ccEl('ccEmojiAI').addEventListener('click',studioAnalyze);
  ccEl('ccEmojiSave').addEventListener('click',()=>studioSave(false));
  ccEl('ccEmojiRemove').addEventListener('click',()=>studioSave(true));
  ccEl('ccEmojiReload').addEventListener('click',studioLoad);
  select.addEventListener('change',()=>studioSelectId(studioMappings[select.value]||''));
  ccEl('ccEmojiId').addEventListener('input',()=>studioSelectId(ccEl('ccEmojiId').value,false));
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
  else if(studioSelected)preview.append(studioEl('span','','✨'));
  preview.append(studioEl('span','',studioSelected?'الإيموجي المحدد · '+studioSelected:'اختر إيموجي للمعاينة'));
  document.querySelectorAll('.cc-emoji-tile').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.id===studioSelected)));
}
function studioMap(map) {
  studioMappings=map||{};
  const select=ccEl('ccEmojiService'),grid=ccEl('ccEmojiMap');if(!select||!grid)return;
  Object.keys(studioMappings).filter(k=>!k.startsWith('pack_')).forEach(k=>{
    if(!Array.from(select.options).some(o=>o.value===k))select.add(new Option(k,k));
  });
  grid.replaceChildren();
  Object.entries(studioMappings).filter(([k])=>!k.startsWith('pack_')).sort(([a],[b])=>a.localeCompare(b)).forEach(([key,id])=>{
    const button=studioEl('button','cc-map-item');button.type='button';
    button.append(studioEl('span','',key),studioEl('small','','تعديل'));
    button.addEventListener('click',()=>{select.value=key;studioSelectId(id);ccEl('ccEmojiId').focus();});
    grid.append(button);
  });
  if(!grid.children.length)grid.append(studioEl('p','','لا توجد روابط محفوظة بعد.'));
}
async function studioLoad() {
  if(!ccEl('ccEmojiMap'))return;
  try {const r=await api('/admin/api/custom-emojis',null);studioMap(r.custom_emojis);}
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
    button.addEventListener('click',()=>studioSelectId(item.custom_emoji_id));gallery.append(button);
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
    studioMap(r.custom_emojis);studioSelectId(id);studioFeedback(remove?'تمت إزالة الربط.':'تم حفظ الإيموجي للخدمة.');
  }catch(e){studioFeedback('تعذر حفظ الربط: '+e.message);}
}
async function studioAnalyze() {
  if(!studioPack||!confirm('سيحاول التحليل ربط شعارات الحزمة بالخدمات تلقائيًا وقد يحدّث روابط موجودة. متابعة؟'))return;
  const btn=ccEl('ccEmojiAI');btn.disabled=true;studioFeedback('جاري تحليل صور الحزمة...');
  try{
    const r=await api('/admin/api/custom-emojis/vision-map',{pack:studioPack});
    if(r.status!=='ok')throw new Error(r.error||'تعذر التحليل');
    studioMap(r.custom_emojis);studioFeedback('تم ربط '+r.matched_count+' إيموجي بعد التحليل.');
  }catch(e){studioFeedback('تعذر التحليل: '+e.message);}
  finally{btn.disabled=false;}
}
function studioInit() {
  studioNavigation();studioOverview();studioEmojiMount();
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
  const render=ssV3Render;
  ssV3Render=function(state,live){render(state,live);studioRender(state);};
  if(ssV3Data)studioRender(ssV3Data);
}
studioInit();
