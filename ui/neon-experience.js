/* Interactive purchase map, personal appearance and Nora controls. */
const experienceCountries={
  EG:[30,27],SA:[45,24],AE:[54,24],KW:[47,29],QA:[51,25],BH:[50,26],OM:[57,21],
  JO:[36,31],IQ:[44,33],MA:[-7,32],DZ:[3,28],TN:[10,34],LY:[17,27],SD:[30,15],
  US:[-98,39],GB:[-2,54],DE:[10,51],FR:[2,46],TR:[35,39],IN:[79,22],CA:[-106,57],
  AU:[134,-25],ES:[-4,40],IT:[12,42],PK:[69,30],ID:[118,-2],BR:[-52,-14],
  ZA:[25,-29],NG:[8,9],PS:[35,32],LB:[36,34],YE:[48,15],JP:[138,37],CN:[104,35],
  NL:[5,52],SE:[18,62],RU:[90,60],MX:[-102,23],PH:[122,12],KE:[38,0],ET:[40,9]
};
const experienceCountryNames=new Map();
for(const code of Object.keys(experienceCountries)){
  experienceCountryNames.set(code,code);
  for(const locale of ['ar','en']){
    try{experienceCountryNames.set(new Intl.DisplayNames([locale],{type:'region'}).of(code).toUpperCase(),code);}catch(_){}
  }
}
function experienceCountry(value){return experienceCountryNames.get(String(value||'').trim().toUpperCase())||null;}
function experienceLocations(){try{return JSON.parse(localStorage.getItem('ss_experience_locations')||'{}')||{};}catch(_){return {};}}
let experienceSeen=null,experienceEvents=[],experienceSelected=null,experienceFresh=new Map();
function experiencePurchases(state){
  const users=new Map((Array.isArray(state?.users)?state.users:[]).map(u=>[String(u.user_id??u.id),u]));
  const locations=experienceLocations();
  return (Array.isArray(state?.orders)?state.orders:[]).filter(o=>String(o.status||'').toLowerCase()==='completed').map(o=>{
    const u=users.get(String(o.user_id))||{};
    return {id:String(o.order_id??o.id??''),date:String(o.date||''),total:Number(o.total)||0,
      country:experienceCountry(o.country_code||o.country||u.country_code||u.country)||experienceCountry(locations[String(o.order_id??o.id??'')])};
  }).filter(o=>o.id);
}
function experienceWorld(users){
  const host=ccEl('neonWorld');if(!host)return;
  const purchases=experiencePurchases(ssV3Data);
  if(!experienceSeen){experienceSeen=new Set(purchases.map(o=>o.id));experienceEvents=purchases.slice(0,30);}
  else{
    const fresh=purchases.filter(o=>!experienceSeen.has(o.id));
    fresh.forEach(o=>{experienceSeen.add(o.id);if(o.country)experienceFresh.set(o.country,Date.now()+15000);});
    experienceEvents=[...fresh,...experienceEvents].slice(0,30);
  }
  const counts={};purchases.forEach(o=>{if(o.country)counts[o.country]=(counts[o.country]||0)+1;});
  const dots=Object.entries(counts).map(([code,n])=>{
    const [lon,lat]=experienceCountries[code],x=(lon+180)*2,y=(85-lat)*2;
    return '<g class="experience-marker '+(experienceFresh.get(code)>Date.now()?'experience-new':'')+'" tabindex="0" role="button" data-country="'+code+'" aria-label="'+code+'، '+n+' طلب"><circle class="experience-ring" cx="'+x+'" cy="'+y+'" r="10"/><circle cx="'+x+'" cy="'+y+'" r="5" fill="#20d9e8" stroke="#e6ffff" stroke-width="1.5"/></g>';
  }).join('');
  host.innerHTML='<div class="experience-map"><div class="experience-map-land" role="img" aria-label="خريطة البلدان المسجلة"></div><svg viewBox="0 0 720 300" aria-label="مشتريات حسب البلد">'+dots+'</svg></div><div class="experience-map-info"><span class="experience-indicator"></span><span id="experienceMapInfo"></span></div><div class="experience-events" id="experienceEvents"></div>';
  const mapAsset=ccEl('experienceMapAsset');
  if(mapAsset)host.querySelector('.experience-map-land').append(mapAsset.content.cloneNode(true));
  const info=ccEl('experienceMapInfo'),list=ccEl('experienceEvents');
  const countryName=code=>{try{return new Intl.DisplayNames(['ar'],{type:'region'}).of(code);}catch(_){return code;}};
  const draw=()=>{
    const selected=experienceSelected;
    info.textContent=selected?countryName(selected)+' · '+neonNumber(counts[selected]||0)+' طلب مكتمل':'المشتريات المكتملة · '+neonNumber(purchases.length)+' طلب';
    list.replaceChildren();
    const filtered=experienceEvents.filter(o=>!selected||o.country===selected);
    filtered.slice(0,8).forEach(o=>{
      const item=document.createElement('div'),row=document.createElement('button');item.className='experience-event-item';row.type='button';row.className='experience-event';
      row.textContent='#'+o.id.slice(-8)+' · '+(o.country?countryName(o.country):'بلد غير مسجل')+' · '+neonNumber(o.total)+' EGP';
      row.addEventListener('click',()=>{ssV3Navigate('orders');const q=ccEl('ccOrderQuery');if(q){q.value=o.id;q.dispatchEvent(new Event('input'));}});
      item.append(row);
      if(!o.country){
        const select=document.createElement('select');select.className='experience-country-select';select.setAttribute('aria-label','تحديد بلد الطلب محليًا');
        select.add(new Option('تحديد البلد محليًا',''));
        Object.keys(experienceCountries).sort().forEach(code=>select.add(new Option(countryName(code),code)));
        select.addEventListener('change',()=>{if(!select.value)return;const locations=experienceLocations();locations[o.id]=select.value;
          try{localStorage.setItem('ss_experience_locations',JSON.stringify(locations));experienceWorld(users);}catch(_){toast('تعذر حفظ البلد محليًا',true);}});
        item.append(select);
      }
      list.append(item);
    });
    if(!filtered.length)list.textContent='لا توجد مشتريات مطابقة في السجل المتاح.';
  };
  host.querySelectorAll('[data-country]').forEach(g=>{
    const select=()=>{experienceSelected=experienceSelected===g.dataset.country?null:g.dataset.country;draw();};
    g.addEventListener('click',select);g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();select();}});
  });
  info.parentElement.addEventListener('click',()=>{experienceSelected=null;draw();});
  draw();
}
neonWorld=experienceWorld;

function experienceStored(key){try{return localStorage.getItem('ss_experience_'+key)||'';}catch(_){return '';}}
function experienceStore(key,value){try{if(value)localStorage.setItem('ss_experience_'+key,value);else localStorage.removeItem('ss_experience_'+key);return true;}catch(_){return false;}}
function experienceAvatar(key,url){
  const target=key==='nora'?document.querySelector('#ssNoraDialog .ss-nora-portrait'):ccEl('neonProfileImage');
  if(!target)return;
  if(key==='nora'){
    const head=ccEl('nourHeadAvatar'),asset=ccEl('experienceNoraAsset');
    if(head&&(url||asset)){
      const img=document.createElement('img');img.alt='';
      img.src=url||'data:image/svg+xml;charset=utf-8,'+encodeURIComponent(asset.content.querySelector('svg').outerHTML);
      head.replaceChildren(img);
    }
  }
  target.replaceChildren();
  if(key==='profile'&&!url){target.textContent='S';return;}
  if(key==='nora'&&!url){
    const asset=ccEl('experienceNoraAsset');
    if(asset){
      const fragment=asset.content.cloneNode(true),avatar=fragment.querySelector('svg');
      avatar.setAttribute('aria-label','شخصية نورا');
      if(window.matchMedia('(prefers-reduced-motion: reduce)').matches)avatar.querySelectorAll('animateTransform').forEach(n=>n.remove());
      target.append(fragment);return;
    }
  }
  const img=document.createElement('img');img.src=url||'';img.alt=key==='nora'?'صورة نورا':'صورة الحساب';target.append(img);
}
function experienceImageInput(key,label){
  const wrap=document.createElement('div');wrap.className='experience-image-control';
  const button=document.createElement('button');button.type='button';button.className='cc-btn';button.textContent=label;
  const input=document.createElement('input');input.type='file';input.accept='image/png,image/jpeg,image/webp';input.hidden=true;
  const reset=document.createElement('button');reset.type='button';reset.className='cc-btn';reset.textContent='استعادة الصورة';
  button.addEventListener('click',()=>input.click());
  reset.addEventListener('click',()=>{experienceStore(key,'');experienceAvatar(key,'');});
  input.addEventListener('change',()=>{
    const file=input.files?.[0];if(!file)return;
    if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>8*1024*1024){toast('اختر صورة JPG أو PNG أو WebP أقل من 8MB',true);input.value='';return;}
    const reader=new FileReader();
    reader.onload=()=>{const image=new Image();image.onload=()=>{
      const canvas=document.createElement('canvas');canvas.width=240;canvas.height=260;
      const ctx=canvas.getContext('2d'),scale=Math.max(240/image.width,260/image.height);
      ctx.drawImage(image,(240-image.width*scale)/2,(260-image.height*scale)/2,image.width*scale,image.height*scale);
      const data=canvas.toDataURL('image/jpeg',.85);
      if(experienceStore(key,data)){experienceAvatar(key,data);toast('تم حفظ الصورة على هذا المتصفح');}
      else toast('تعذر حفظ الصورة على هذا المتصفح',true);
    };image.onerror=()=>toast('تعذر قراءة الصورة',true);image.src=String(reader.result);};
    reader.readAsDataURL(file);input.value='';
  });
  wrap.append(button,reset,input);return wrap;
}
function experienceThemeToggle(){
  const b=ccEl('neonThemeToggle');if(!b)return;
  const light=document.body.classList.contains('theme-light');
  b.textContent=light?'☾ الوضع الليلي':'☀ الوضع النهاري';b.setAttribute('aria-pressed',String(light));
}
function experienceWakeSync(){
  const b=ccEl('neonWake');if(!b)return;
  b.textContent=_GOGO_WAKE_ON?'🎙 الاستماع إلى «يا نور» مفعّل':'🎙 تفعيل «يا نور»';
  b.setAttribute('aria-pressed',String(_GOGO_WAKE_ON));
}
function experienceInit(){
  const profile=document.querySelector('.neon-profile');if(profile){
    const avatar=profile.querySelector('.cc-avatar');if(avatar)avatar.id='neonProfileImage';
    const pop=profile.querySelector('.cc-pop');
    if(pop)pop.append(experienceImageInput('profile','تغيير صورة الحساب'));
  }
  const nora=document.querySelector('#ssNoraDialog .ss-nora-profile');
  if(nora){
    nora.append(experienceImageInput('nora','تغيير صورة نورا'));
    const note=document.createElement('p');note.className='experience-voice-note';
    note.textContent='لتفعيل «يا نور»، استخدم زر الاستماع في مركز العمليات. يحتاج الميكروفون إلى إذن المتصفح وقد تُرسل مقاطع الصوت لخدمة التفريغ.';nora.append(note);}
  experienceAvatar('profile',experienceStored('profile'));experienceAvatar('nora',experienceStored('nora'));
  const actions=document.querySelector('.neon-hero .cc-actions');
  if(actions){
    const wake=document.createElement('button');wake.type='button';wake.className='cc-btn';wake.id='neonWake';
    wake.title='يفعّل الميكروفون للاستماع إلى اسم نورا. قد تُرسل مقاطع الصوت إلى خدمة التفريغ.';
    wake.addEventListener('click',async()=>{await toggleGogoWakeWord();experienceWakeSync();});actions.append(wake);
  }
  const top=ccEl('ssV3Top');
  if(top){const theme=document.createElement('button');theme.type='button';theme.id='neonThemeToggle';theme.className='cc-icon-btn';
    theme.addEventListener('click',()=>{applyAdminTheme(document.body.classList.contains('theme-light')?'holo_emerald':'light',false);experienceThemeToggle();});
    top.append(theme);}
  experienceThemeToggle();experienceWakeSync();
  const observer=new MutationObserver(experienceThemeToggle);
  observer.observe(document.body,{attributes:true,attributeFilter:['class']});
}
const experienceInstantPrevious=_tryRunInstantCommand;
_tryRunInstantCommand=function(raw){
  const text=String(raw||'').trim().toLowerCase().replace(/[أإآ]/g,'ا');
  if(/^(افتح|اعرض|وريني|open|show)/.test(text)&&/(الخريطة|الخريطه|purchase map)/.test(text)){
    ssV3Navigate('master');setTimeout(()=>ccEl('neonWorld')?.scrollIntoView({behavior:'smooth',block:'center'}),100);return true;
  }
  const nav={master:['الرئيسية','نظرة عامة'],orders:['الطلبات'],users:['العملاء','المستخدمين'],
    prices:['الخدمات','المنتجات','الاسعار'],finance:['المالية','المركز المالي','المحافظ'],
    deposits:['الشحن'],payments:['المدفوعات'],website:['الموقع','المتجر'],tg_bot:['البوت','تيليجرام'],
    campaigns:['الحملات','التسويق'],automation:['الاتمتة','الذكية'],monitoring:['المراقبة'],
    notifications:['الاشعارات'],settings:['الاعدادات'],extapi:['التكاملات'],backups:['النسخ الاحتياطي'],
    bot_emojis:['المنصة للايموجي','استوديو الايموجي']};
  if(/^(افتح|وديني|اعرض|وريني|open|show)\s*/i.test(text)){
    const entries=Object.entries(nav).sort((a,b)=>Math.max(...b[1].map(x=>x.length))-Math.max(...a[1].map(x=>x.length)));
    for(const [key,words] of entries)if(words.some(w=>text.includes(w))){ssV3Navigate(key);return true;}
  }
  if(/^(الفتره|اعرض|غير الفترة|آخر|اخر)/.test(text)){
    const range=text.includes('اسبوع')?'week':text.includes('شهر')?'month':text.includes('سنة')?'year':null;
    if(range){ssV3Navigate('master');ssV3Period(range);return true;}
  }
  if(/^(اقفل|اغلق|وضع ليلي|الوضع الليلي|وضع نهاري|الوضع النهاري|حدث|حدّث|مزامنة|اطلع فوق|انزل تحت|dark mode|light mode|refresh|scroll)/i.test(text))
    return experienceInstantPrevious(raw);
  return false;
};
experienceInit();
const experienceWakePrevious=_syncGogoWakeUi;
_syncGogoWakeUi=function(){experienceWakePrevious();experienceWakeSync();};
