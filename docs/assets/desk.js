/* Live dashboard enhancements. All financial records stay in existing handlers. */
(()=>{
'use strict';
const $=id=>document.getElementById(id), root=$('adminWrap'), hero=root.querySelector('.neon-hero');
const node=(name,text)=>{const n=document.createElement(name);n.textContent=text;return n};
const svgNode=(name,attrs)=>{const e=document.createElementNS('http://www.w3.org/2000/svg',name);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);return e};
const reduce=matchMedia('(prefers-reduced-motion: reduce)');
const voiceNames={idle:'نور · جاهزة',listening:'نور · بسمعك',thinking:'نور · بفكّر',speaking:'نور · بتتكلم',alert:'نور · راجع التنبيه'};
let activity=0,lastRevenue,amp=0,voice='idle';
hero.querySelector('div').insertAdjacentHTML('beforeend','<output id="deskVoice" aria-live="polite">نور · جاهزة</output>');
hero.insertAdjacentHTML('beforeend','<div id="deskArt" aria-hidden="true"><svg viewBox="0 0 180 150" fill="none" stroke="currentColor" stroke-width="1.2"><path d="M90 8 151 43 151 109 90 143 29 109 29 43Z M90 8 53 88 151 109 90 8 127 88 29 109 90 8 M29 43 127 88 90 143 53 88 151 43 29 43 M29 43 90 143 151 43 M53 88 127 88"/></svg></div>');
window.deskVoiceState=(s,a=0)=>{
 amp=a;
 window.deskPlaying=s==='speaking';
 if(s==='speaking'&&_GOGO_WAKE_ON)window.deskUntil=Date.now()+25000;
 if(!voiceNames[s]||voice===s)return;
 voice=s;$('deskVoice').textContent=voiceNames[s];$('deskArt').dataset.state=s;
};
const art=$('deskArt');
async function sculpture(){
 if(reduce.matches||innerWidth<640||navigator.connection?.saveData||(navigator.deviceMemory && navigator.deviceMemory<4))return;
 let renderer,frame,visible=false,dead=false;
 try{
 const canvas=document.createElement('canvas'),ctx=canvas.getContext('webgl2',{alpha:true,antialias:true,powerPreference:'low-power'});
 if(!ctx)return;
 const T=await import('./three.module.min.js');
 renderer=new T.WebGLRenderer({canvas,context:ctx,alpha:true,antialias:true});
 renderer.setPixelRatio(Math.min(devicePixelRatio,1.6));
 const scene=new T.Scene(),cam=new T.PerspectiveCamera(36,1,.1,20);cam.position.z=4.1;
 const object=new T.Group(),geo=new T.IcosahedronGeometry(1,0);
 const solid=new T.Mesh(geo,new T.MeshStandardMaterial({color:0x0F1E56,flatShading:true,metalness:.52,roughness:.30}));
 const lines=new T.LineSegments(new T.EdgesGeometry(geo),new T.LineBasicMaterial({color:0x6990F2,transparent:true,opacity:.92}));
 const lattice=new T.LineSegments(new T.EdgesGeometry(new T.OctahedronGeometry(1.21)),new T.LineBasicMaterial({color:0x37509D,transparent:true,opacity:.58}));
 const ring=new T.Mesh(new T.TorusGeometry(1.52,.015,10,64),new T.MeshBasicMaterial({color:0x6990F2,transparent:true,opacity:.72}));
 ring.rotation.x=Math.PI*.36;ring.rotation.y=Math.PI*.14;
 const pCount=64,pPos=new Float32Array(pCount*3);
 for(let i=0;i<pCount;i++){const th=Math.random()*Math.PI*2,ph=Math.acos(2*Math.random()-1),r=1.35+Math.random()*.55;pPos[i*3]=r*Math.sin(ph)*Math.cos(th);pPos[i*3+1]=r*Math.sin(ph)*Math.sin(th);pPos[i*3+2]=r*Math.cos(ph)}
 const pGeo=new T.BufferGeometry();pGeo.setAttribute('position',new T.BufferAttribute(pPos,3));
 const stars=new T.Points(pGeo,new T.PointsMaterial({color:0xA0ADBC,size:.040,transparent:true,opacity:.68}));
 object.add(solid,lines,lattice,ring,stars);
 const hemi=new T.HemisphereLight(0xF4F3F7,0x0F1E56,1.65);scene.add(object,hemi);
 const light=new T.DirectionalLight(0xF4F3F7,2.8);light.position.set(-2,4,2);scene.add(light);
 const rim=new T.DirectionalLight(0x6990F2,2.2);rim.position.set(2,-1,-1);scene.add(rim);
 const syncTheme=()=>{
  const lt=document.body.classList.contains('theme-light');
  solid.material.color.setHex(lt?0x37509D:0x0F1E56);
  solid.material.metalness=lt?.28:.52;
  solid.material.roughness=lt?.38:.30;
  hemi.intensity=lt?2.1:1.65;
  lattice.material.color.setHex(lt?0x6990F2:0x37509D);
  stars.material.color.setHex(lt?0x37509D:0xA0ADBC);
  ring.material.color.setHex(lt?0x37509D:0x6990F2);
 };
 syncTheme();
 const themeObs=new MutationObserver(syncTheme);
 themeObs.observe(document.body,{attributes:true,attributeFilter:['class']});
 const tones={idle:0x6990F2,listening:0x34D399,thinking:0x93B4FF,speaking:0x52C4F5,alert:0xF87171};
 let x=0,y=0,prev=0,angle=0,slow=0;
 hero.addEventListener('pointermove',e=>{const b=hero.getBoundingClientRect();x=(e.clientX-b.x)/b.width-.5;y=(e.clientY-b.y)/b.height-.5});
 hero.addEventListener('pointerleave',()=>{x=y=0});
 const resize=new ResizeObserver(()=>{if(!art.clientHeight||!art.clientWidth)return;cam.aspect=art.clientWidth/art.clientHeight;cam.updateProjectionMatrix();renderer.setSize(art.clientWidth,art.clientHeight,false)});
 resize.observe(art);
 function paint(now){
  frame=0;if(dead||!visible||document.hidden||reduce.matches)return;
  slow=prev && now-prev>65 ? slow+1 : 0;
  if(slow>=18){dead=true;io.disconnect();resize.disconnect();canvas.remove();renderer.dispose();return}
  const dt=Math.min(.05,(now-prev)/1000);prev=now;
  activity*=Math.exp(-dt*1.5);angle+=dt*(.22+activity*.6+(voice==='thinking'?.55:0));
  object.rotation.y=angle+x*.6;object.rotation.x+=(.35+y*.6-object.rotation.x)*.07;
  lattice.rotation.z=-angle*.8;lattice.rotation.x=angle*.31;
  ring.rotation.z=angle*.55;stars.rotation.y=-angle*.32;
  object.scale.setScalar(.95+amp*.16+activity*.06);
  lines.material.color.setHex(tones[voice]);rim.color.setHex(tones[voice]);rim.intensity=2.2+amp*4+activity*2;
  renderer.render(scene,cam);frame=requestAnimationFrame(paint);
 }
 const resume=()=>{if(!frame&&!dead)frame=requestAnimationFrame(paint)};
 const io=new IntersectionObserver(([event])=>{visible=event.isIntersecting;resume()});io.observe(art);
 document.addEventListener('visibilitychange',resume);reduce.addEventListener('change',resume);
 const themeObsCleanup=()=>{try{themeObs.disconnect()}catch{}};
 canvas.addEventListener('webglcontextlost',()=>{dead=true;themeObsCleanup();cancelAnimationFrame(frame);io.disconnect();resize.disconnect();canvas.remove();renderer.dispose()});
 art.prepend(canvas);
 }catch{renderer?.dispose();art.querySelector('canvas')?.remove()}
}
const startArt=new IntersectionObserver(([e])=>{if(e.isIntersecting){startArt.disconnect();sculpture()}});startArt.observe(art);

const home=$('ssV3Overview');
const hrNow=new Date().getHours();
const greetText=hrNow<12?'صباح الخير يا عماد · يوم المتجر':hrNow<18?'أهلاً بيك يا عماد · يوم المتجر':'مساء الخير يا عماد · يوم المتجر';
hero.insertAdjacentHTML('beforebegin','<div id="daily"><div><small>SMART / AI OPERATIONS</small><h1>'+greetText+'</h1></div><time></time></div>');
$('daily').querySelector('time').textContent=new Intl.DateTimeFormat('ar-EG',{timeZone:'Africa/Cairo',weekday:'long',day:'numeric',month:'long'}).format(new Date());
const summary=hero.firstElementChild,actions=hero.querySelector('.cc-actions');
summary.replaceChildren(node('span','إيراد النهارده'));
summary.insertAdjacentHTML('beforeend','<div id="deskMoney"><b dir="ltr">—</b> جنيه</div><button id="seeReport">تفاصيل الإيرادات ←</button>');
$('seeReport').onclick=()=>ssV3Navigate('finance');
actions.querySelector('.cc-primary').textContent='فتح الشات';
actions.prepend(node('strong','الصوت'));
actions.firstChild.replaceWith(Object.assign(node('output','نور · جاهزة'),{id:'deskVoice'}));
const controls=node('div','');controls.id='deskControls';
actions.prepend(controls);
controls.append(actions.querySelector('output'));
for(const [title,fn] of [['اختبر الصوت',()=> $('deskTry').click()],['وقف الصوت',()=>{_aiStopAllAudio();turn++;ssNoraVoiceEpoch++}]]){
 const b=node('button',title);b.type='button';b.onclick=fn;controls.append(b)
}
window.deskAudioError=()=>{const msg='تعذّر تشغيل الرد. راجع صوت الجهاز ومزوّد الصوت في الإعدادات.';toast(msg,true);$('deskInfo').textContent=msg};
const cmdWrap=node('div','');cmdWrap.id='deskCmdWrap';
cmdWrap.innerHTML=`<form id="deskCmdBar" autocomplete="off"><span id="deskCmdSpark" aria-hidden="true">✦</span><input id="deskCmdInput" type="text" placeholder="اسأل نورا أو نفّذ أمر فوري (مثل: تقرير اليوم، افتح الطلبات، خريطة النشاط، الوضع النهاري)..." aria-label="أمر سريع لنورا"><button type="button" id="deskCmdMic" title="تحدث مع نورا" aria-label="تحدث بالصوت">🎙</button><button type="submit" id="deskCmdSend">إرسال ↵</button></form><div id="deskChips" aria-label="أوامر ذكية سريعة"><button type="button" data-prompt="تقرير اليوم">📊 تقرير اليوم</button><button type="button" data-prompt="طلبات اليوم">⏳ الطلبات المعلقة</button><button type="button" data-nav="deposits">💳 طلبات الشحن</button><button type="button" data-scroll="neonWorld">🌍 خريطة النشاط</button><button type="button" data-nav="bot_emojis">✨ استوديو الإيموجي</button></div>`;
const rail=node('div','');rail.id='workQueue';hero.after(cmdWrap,rail);
cmdWrap.querySelector('#deskCmdBar').addEventListener('submit',e=>{
 e.preventDefault();
 const inp=$('deskCmdInput'),q=inp.value.trim();
 if(!q){ssV3Navigate('nora');return}
 if(typeof window.deskCommand==='function'&&window.deskCommand(q,false)){inp.value='';return}
 if(typeof _tryRunInstantCommand==='function'&&_tryRunInstantCommand(q)){inp.value='';return}
 ssV3Navigate('nora');inp.value='';
 setTimeout(()=>{const ci=$('aiChatInput');if(ci){ci.value=q;if(typeof sendAiChatMessage==='function')sendAiChatMessage()}},140);
});
cmdWrap.querySelector('#deskCmdMic').addEventListener('click',()=>{
 const wake=$('neonWake');
 if(_GOGO_WAKE_ON&&typeof window.deskInterrupt==='function'){window.deskInterrupt();return}
 if(wake){wake.click();return}
 ssV3Navigate('nora');setTimeout(()=>{if(typeof toggleAiMicInput==='function')toggleAiMicInput()},160);
});
cmdWrap.querySelectorAll('#deskChips button').forEach(b=>b.addEventListener('click',()=>{
 if(b.dataset.nav){ssV3Navigate(b.dataset.nav);return}
 if(b.dataset.scroll){$(b.dataset.scroll)?.scrollIntoView({behavior:'smooth',block:'center'});return}
 if(b.dataset.prompt){const inp=$('deskCmdInput');inp.value=b.dataset.prompt;cmdWrap.querySelector('#deskCmdBar').requestSubmit();}
}));
for(const [label,key,field] of [['طلبات قيد التنفيذ','orders','orders_pending'],['شحن في انتظار المراجعة','deposits','pending_deposits'],['إجمالي العملاء','users','users_count']]){
 const b=node('button','');b.type='button';b.onclick=()=>ssV3Navigate(key);
 const n=node('b','—');n.dataset.metric=field;b.append(n,node('span',label),node('i','←'));rail.append(b)
}
function ledger(state){
 const stats=state?.stats||{};
 const fmt=v=>v!=null&&Number.isFinite(+v)?Number(v).toLocaleString('en-US',{maximumFractionDigits:2}):'—';
 $('deskMoney').firstChild.textContent=fmt(stats.revenue_today);
 for(const b of rail.querySelectorAll('b'))b.textContent=fmt(stats[b.dataset.metric]);
}
home.querySelector('.neon-primary-grid').after($('ccMetrics'));
const host=$('neonWorld'),panel=host.closest('section');
panel.querySelector('h2').textContent='المشتريات وزيارات المتجر';
panel.querySelector('p')?.remove();
host.insertAdjacentHTML('beforebegin',`<div class="deskLine"><select id="deskPeriod" aria-label="فترة الخريطة"><option value="1">النهارده</option><option selected value="7">٧ أيام</option><option value="30">٣٠ يوم</option><option value="0">كل السجل</option></select><select id="deskType" aria-label="نوع النشاط"><option value="orders">مشتريات مكتملة</option><option value="visits">زيارات المتجر</option></select><button type="button" id="deskReload" class="cc-btn">تحديث</button><span class="deskNote" id="deskCount"></span></div>`);
host.innerHTML='<div id="deskAtlas"><div id="deskTip" hidden></div></div><div id="deskCountries"></div>';
const land=$('experienceMapAsset').content.querySelector('svg').cloneNode(true);
land.querySelector('g').classList.add('land');land.setAttribute('aria-label','خريطة النشاط حسب الموقع التقريبي');
const marks=svgNode('g',{});land.append(marks);$('deskAtlas').prepend(land);
host.insertAdjacentHTML('afterend','<div id="deskEvents"></div><p class="deskNote" id="deskGeoInfo"></p>');
let geo={visits:[],hub:{}},loading=false,failed=false,selected='',ready=false;
const names=typeof Intl.DisplayNames==='function'?new Intl.DisplayNames(['ar'],{type:'region'}):null;
const day=new Intl.DateTimeFormat('sv-SE',{timeZone:'Africa/Cairo',year:'numeric',month:'2-digit',day:'2-digit'});
const timeFmt=new Intl.DateTimeFormat('ar-EG',{timeZone:'Africa/Cairo',dateStyle:'short',timeStyle:'short'});
const project=g=>Number.isFinite(g?.lat)&&Number.isFinite(g.lng)&&Math.abs(g.lng)<=180&&Math.abs(g.lat)<=90?[(180+g.lng)*2,(85-g.lat)*2]:null;
function draw(){
 const visit=$('deskType').value==='visits',days=+$('deskPeriod').value,tip=$('deskTip');
 tip.hidden=true;
 const end=day.format(new Date()),start=new Date(Date.parse(end+'T00:00:00Z')-(days-1)*86400000).toISOString().slice(0,10);
 const orders=ssV3Data?.geo_purchases||ssV3Data?.orders?.filter(o=>o.status==='completed')||[];
 const events=visit?geo.visits:orders,counts=new Map(),cities=new Map(),rows=[];
 let total=0,unknown=0;
 for(const e of events){
  const g=visit?e:e.geo||{},date=visit?day.format(e.ts*1000):String(e.date||'').slice(0,10);
  if(days&&(!date||date<start||date>end))continue;
  const code=g.country||'?',pos=project(g);
  counts.set(code,(counts.get(code)||0)+1);total++;if(!pos)unknown++;
  if(selected&&code!==selected)continue;
  const text=[g.city||'غير محدد',visit?'زيارة':e.service||e.items_summary||'طلب',visit?'':(e.amount??e.total??'—')+' EGP',visit?timeFmt.format(e.ts*1000):e.date||'غير محدد'].filter(Boolean).join(' · ');
  rows.push({text,stamp:visit?e.ts*1000:Date.parse(String(e.date).replace(' ','T'))||0});
  if(!pos)continue;
  const k=pos.join(),prev=cities.get(k),stamp=rows.at(-1).stamp;
  if(!prev||prev.stamp<stamp)cities.set(k,{pos,text,stamp,count:(prev?.count||0)+1});else prev.count++;
 }
 const hub=project(geo.hub);
 marks.replaceChildren();
 if(hub&&!visit)marks.append(svgNode('rect',{x:hub[0]-3,y:hub[1]-3,width:6,height:6,fill:'var(--ink)'}));
 for(const {pos:[x,y],text,count} of cities.values()){
  if(hub&&!visit)marks.append(svgNode('path',{d:'M'+x+' '+y+' Q'+(hub[0]+x)/2+' '+Math.max(0,Math.min(y,hub[1])-32)+' '+hub.join(' '),class:'route'}));
  const n=svgNode('g',{class:'pin',transform:'translate('+x+' '+y+')',tabindex:0,'aria-label':text,fill:visit?'var(--ink)':'var(--signal)'});
  if(cities.size<90)n.append(svgNode('circle',{class:'halo',r:6}));
  n.append(svgNode('circle',{r:4,stroke:'var(--bg)','stroke-width':1.3}));
  const show=()=>{tip.textContent=text+(count>1?' · '+count+' عمليات':'');tip.hidden=false};
  n.onfocus=n.onpointerenter=n.onclick=show;n.onblur=n.onpointerleave=()=>tip.hidden=true;marks.append(n)
 }
 const countries=$('deskCountries');countries.replaceChildren();
 for(const [key,num] of [...counts].sort((a,b)=>b[1]-a[1])){
  const name=/^[A-Z]{2}$/.test(key)?names?.of(key)||key:'غير محدد';
  const btn=node('button',name);btn.type='button';btn.setAttribute('aria-pressed',selected===key);btn.append(node('b',num));btn.onclick=()=>{selected=selected===key?'':key;draw()};countries.append(btn)
 }
 $('deskCount').textContent=total+' '+(visit?'زيارة':'طلب')+' · '+unknown+' من غير إحداثيات';
 $('deskEvents').replaceChildren(...rows.sort((a,b)=>b.stamp-a.stamp).slice(0,40).map(r=>node('div',r.text)));
 $('deskGeoInfo').textContent=(failed?'تعذر تحديث الزيارات. ':'')+(rows.length?'أحدث ٤٠ نتيجة بحد أقصى. ':'مفيش نشاط مسجّل للفترة دي. ')+(visit?'الموقع تقريبي. بنحتفظ بآخر ٥٠٠٠ زيارة فقط.':hub?'المربع بيوضح موقع الخادم المُحدد.':'موقع الخادم غير محدد، فالمسارات مخفية.');
}
async function refreshGeo(){
 if(!ready||loading||document.hidden||!root.getClientRects().length)return;
 loading=true;
 try{const r=await api('/admin/api/geo');if(!Array.isArray(r.visits))throw Error();geo=r;failed=false}
 catch{failed=true}finally{loading=false;draw()}
}
$('deskType').onchange=$('deskPeriod').onchange=()=>{selected='';draw()};
$('deskReload').onclick=()=>{ssV3Refresh();refreshGeo()};
neonWorld=draw;
const originalRender=ssV3Render;
ssV3Render=(state,live)=>{
 if(state&&live){const revenue=state.stats?.revenue_total;if(lastRevenue!=null&&revenue>lastRevenue)activity=1;lastRevenue=revenue}
 originalRender(state,live);
 ledger(state);
 if(!ready&&live){ready=true;refreshGeo()}
};
if(ssV3Data){ready=!!ssV3Live;draw();refreshGeo()}
setInterval(refreshGeo,45000);
document.addEventListener('visibilitychange',refreshGeo);

const config=node('section','');config.className='orbit-sheet';config.id='deskPrefs';
config.innerHTML=`<h2>نور · المحادثة والصوت</h2><p class="deskNote">اختار الخدمة المفضلة. عند التعذّر، نور بتجرّب مزوّد تاني من المتاح على الخادم. المفاتيح محفوظة على الخادم فقط.</p>
<div class="deskLine"><label>المحادثة<select dir="ltr" id="brain"></select></label><label>تحويل الكلام لنص<select dir="ltr" id="listen"></select></label><label>الرد الصوتي<select dir="ltr" id="speech"></select></label></div>
<div class="deskLine"><button type="button" class="cc-btn" id="deskSave" disabled>حفظ اختيارات نور</button><button type="button" class="cc-btn" id="deskLoad">إعادة الفحص</button><button type="button" class="cc-btn" id="deskTry">تجربة الصوت</button><output class="deskNote" id="deskInfo"></output></div>
<p class="deskNote">وضع «يا نور» بيستخدم الميكروفون طول فترة تشغيله. مقاطع الكلام بتتبعت للتفريغ حتى قبل التعرّف على النداء. الردود هنا بصوت مولّد. لإيقاف الاستماع اضغط زر الميكروفون المفعّل.</p>`;
$('tab-settings').prepend(config);
config.insertAdjacentHTML('beforeend',`<details><summary>ربط API للمحادثة والصوت</summary><p>المفتاح بيتحفظ على الخادم. ترك الخانة فاضية بيحافظ على المفتاح الحالي.</p><label>الخدمة<select id="deskVendor"><option>OpenAI</option><option>Gemini</option><option>Anthropic</option><option>OpenRouter</option><option>Groq</option><option>Deepgram</option><option>ElevenLabs</option></select></label><label>مفتاح API<input id="deskSecret" type="password" autocomplete="new-password" dir="ltr"></label><button type="button" id="deskConnect">حفظ الربط</button><output id="deskConnectStatus"></output></details>`);
$('deskConnect').onclick=async()=>{
 const key=$('deskSecret').value.trim();if(!key)return;
 $('deskConnect').disabled=true;
 try{await api('/admin/api/ai-assistant/credentials',{[$('deskVendor').value.toLowerCase()+'_api_key']:key});$('deskSecret').value='';$('deskConnectStatus').textContent='اتحفظ المفتاح. اختار المزوّد فوق واضغط اختبر الصوت.';settings()}
 catch{$('deskConnectStatus').textContent='تعذّر الحفظ. راجع الاتصال.'}
 finally{$('deskConnect').disabled=false}
};

async function settings(save=false){
 const fields=['brain','speech','listen'];
 $('deskSave').disabled=true;$('deskInfo').textContent='جاري الاتصال…';
 try{
 const body=save?Object.fromEntries(fields.map(k=>[k,$(k).value])):null;
 const data=await api('/admin/api/ai-assistant/providers',body);
 for(const k of fields){
  $(k).replaceChildren(...data.choices[k].map(m=>{
   const option=new Option(m==='auto'?'تلقائي':m+(data.available[m]?'':' · غير مهيأ'),m);
   option.disabled=m!=='auto'&&!data.available[m];return option
  }));$(k).value=data.prefs[k]
 }
 $('deskInfo').textContent=(save?'اتحفظت الاختيارات. ':'')+Object.values(data.checks||{}).map(c=>c.model+(c.ok?' ✓':' ×')).join(' · ');
 $('deskSave').disabled=false;
 if(save){_AI_TTS_CACHE.clear();if($('aiGoogleVoice'))$('aiGoogleVoice').value='Salma'}
 }catch{$('deskInfo').textContent='تعذّر تحميل اختيارات نور. راجع الاتصال وحاول تاني.'}
}
$('deskLoad').onclick=()=>settings();$('deskSave').onclick=()=>settings(true);
$('deskTry').onclick=()=>{_unlockAiAudioOnce();window.deskTest=true;aiSpeakText('أيوة يا عماد، أنا معاك أهو. نبدأ بإيه؟',true).finally(()=>window.deskTest=false)};
const observeSettings=new MutationObserver(()=>{if($('tab-settings').classList.contains('active')&&!$('brain').options.length)settings()});
observeSettings.observe($('tab-settings'),{attributes:true,attributeFilter:['class']});
if($('tab-settings').classList.contains('active'))settings();
root.insertAdjacentHTML('beforeend',`<dialog class="orbit-sheet" id="deskReview" aria-labelledby="reviewName"><h3 id="reviewName">مراجعة طلب حساس</h3><p id="reviewText"></p><p class="deskNote">مفيش أي تغيير حصل. راجع التفاصيل في القسم المختص وأكّد العملية بنفسك من هناك.</p><div class="deskLine"><button type="button" class="cc-btn" id="reviewGo">فتح القسم للمراجعة</button><button type="button" class="cc-btn" id="reviewNo">إلغاء</button></div></dialog>`);
$('reviewNo').onclick=()=>$('deskReview').close();
const clean=t=>t.toLowerCase().replace(/[أإآ]/g,'ا').replace(/ة/g,'ه').replace(/[ً-ٟـ]/g,'').replace(/[،.!؟?]/g,' ').replace(/\s+/g,' ').trim();
const tabs=[...root.querySelectorAll('#ssV3Sidebar button[data-cc-key]')];
for(const b of tabs){b.title=b.textContent.trim();b.setAttribute('aria-label',b.title)}
const aliases={'استوديو الايموجي':'bot_emojis',الطلبات:'orders',العملاء:'users',الرئيسيه:'master',الشات:'nora',المحادثه:'nora',المدفوعات:'payments',الشحن:'deposits',البوت:'tg_bot',الماليه:'finance',الخدمات:'prices',المنتجات:'prices',المستخدمين:'users',التقارير:'reports',الاحصائيات:'reports',الايموجيات:'bot_emojis',الايموجي:'bot_emojis',الاعدادات:'settings',الموقع:'website',المراقبه:'monitoring',الخريطه:'users',الاشعارات:'notifications'};
const nav=key=>{if(key!=='nora'&&$('ssNoraDialog')?.open)toggleAiAssistantDrawer(false);ssV3Navigate(key)};
let turn=0;
function answer(text,spoken){
 _NOOR_LAST_REPLY=text;_appendAiMsg(text,'bot');toast(text);
 if(spoken)aiSpeakText(text,true,null,true);else _setNourVisualState('idle');
}
window.deskCommand=(raw,spoken)=>{
 const text=clean(raw),id=++turn;
 const reply=t=>{if(id===turn)answer(t,spoken)};
 const dangerous=/(حذف|امسح|مسح |الغاء|احذف|حظر|احظر|بان |استرج|رد فلوس|ارجاع|رد المبلغ|حول |ابعت |ارسل |اذاع|بث جماعي|اعتماد|وافق|خصم|اخصم|اشحن|زود|عدل|عدلي|غير رصيد|اضف رصيد|صرف|refund|delete|\bban\b|transfer|broadcast|credit wallet|debit)/i;
 if(dangerous.test(text)){
  const key=/بث|ارسل|ابعت|broadcast/.test(text)?'broadcast':/حظر|بان|ban|رصيد|محفظ/.test(text)?'users':/شحن|اشحن/.test(text)?'deposits':'orders';
  $('reviewText').textContent=raw;$('reviewGo').onclick=()=>{$('deskReview').close();nav(key)};
  if(!$('deskReview').open)$('deskReview').showModal();reply('راجع الطلب بنفسك قبل التنفيذ. مفيش تغيير حصل.');return true;
 }
 const match=text.match(/^(?:افتحي?|اعرضي?|روحي?|وريني|وديني)(?: لي)? (?:قسم |صفحه |علي |الي )?(.+)$/);
 if(match){
  const label=match[1],target=aliases[label]||tabs.find(b=>clean(b.textContent)===label)?.dataset.ccKey;
  if(target){nav(target);if(label==='الخريطه')panel.scrollIntoView({block:'center'});reply('فتحت لك '+label);return true}
 }
 if(/^(ابحث|دور|هات|ابحثي) (?:في )?(?:العملاء|عميل|العميل|الخدمات|الطلبات|عن )/.test(text)){
  const search=raw.trim().replace(/^\S+\s+(في\s+)?/,'').replace(/^(العملاء|عميل|العميل|الخدمات|الطلبات|عن)\s*/,'').replace(/^عن\s+/,'').trim();
  if(search){
   const [key,field]=/عميل|العملاء/.test(text)?['users','usrSearch']:/الطلبات/.test(text)?['orders','ordSearch']:['prices','neonCatalogQuery'];
   nav(key);const el=$(field);if(!el)return false;
   for(let a=el.parentElement;a;a=a.parentElement)if(a.tagName==='DETAILS')a.open=true;
   el.value=search;el.dispatchEvent(new Event('input',{bubbles:true}));el.scrollIntoView({block:'center'});reply('عرضت لك نتايج البحث');return true
  }
 }
 if(/نهاري|فاتح|ليلي|داكن|light mode|dark mode/.test(text)){applyAdminTheme(/نهاري|فاتح|light/.test(text)?'light':'holo_emerald',false);experienceThemeToggle();reply('غيّرت المظهر');return true}
 if(/كبر الخط|صغر الخط|اضغط الجدول|وسع الجدول/.test(text)){root.classList.toggle(/الخط/.test(text)?'deskLarge':'deskTight',/كبر|اضغط/.test(text));reply('عدلت طريقة العرض');return true}
 if(/^(تحديث|حدث|حدثي|مزامنه|refresh)/.test(text)){ssV3Refresh();refreshGeo();reply('بحدّث البيانات');return true}
 if(/حاله (البوت|الموقع|المزود|الخادم|النظام)|فحص الاتصال|ntfy|نتفاي|افحص/.test(text)){
  _setNourVisualState('thinking');
  Promise.allSettled([api('/admin/api/noor-health'),fetch('https://smartservicesbot.pages.dev/health',{cache:'no-store',signal:AbortSignal.timeout(9000)}).then(r=>r.json())]).then(([bot,site])=>{
   const st=bot.value,providers=(ssV3Data?.api_monitoring||[]).map(p=>p.name+(p.connected?' متصل':' مش متصل')).join('، ');
   reply('الموقع '+(site.value?.status==='ok'?'متصل':'تعذّر فحصه')+'، البوت '+(st?.telegram?'متصل':'تعذّر تأكيده')+'، إشعارات الدفع '+(st?.ntfy?'متصلة':'غير مؤكدة')+'. آخر متابعة للمزودين: '+(providers||'غير متاحة'));
  });return true
 }
 if(/تقرير|ملخص|ايراد|طلبات (اليوم|النهارده)|شحن معلق|الشحن المعلق/.test(text)){
  if(/تقرير/.test(text))nav('reports');
  _setNourVisualState('thinking');
  api('/admin/api/ai-assistant/brief').then(({brief:b})=>reply('النهارده عندك '+b.today_orders+' طلب، بإيراد '+b.today_revenue+' جنيه. وفيه '+b.pending_payments+' عملية دفع مستنية المراجعة.')).catch(()=>reply('مش قادرة أجيب الأرقام دلوقتي، راجع الاتصال.'));return true
 }
 return false
};
window.deskInterrupt=()=>{turn++;ssNoraVoiceEpoch++;_aiStopAllAudio();_GOGO_AWAITING_CMD=true;window.deskUntil=Date.now()+15000;window.deskVoiceState('listening')};
window.deskHeard=(spoken,manual=false)=>{
 if(!_GOGO_WAKE_ON&&!manual)return;
 spoken=spoken.replace(/[ً-ٟـ]/g,'').replace(/[،,]/g,' ').trim();
 const m=spoken.match(/(?:[اإ]نت[يى]?\s+فين\s+)?(?:يا\s*نور[اهة]?|ها[يى]\s*نور[اهة]?|(?:hey|hi)\s+no(?:o|u)r\b)/i);
 if(!manual&&!m&&(!_GOGO_AWAITING_CMD||Date.now()>window.deskUntil))return;
 const text=(m?(spoken.slice(m.index+m[0].length).trim()||spoken.slice(0,m.index)):spoken).replace(/^[\s،,.؟!?-]+|[\s،,.؟!?-]+$/g,'').trim();
 _GOGO_AWAITING_CMD=_GOGO_WAKE_ON;window.deskUntil=Date.now()+22000;
 if(!text){_NOOR_LAST_REPLY='أيوة يا عماد، أنا معاك أهو! عايز نعمل إيه؟';aiSpeakText(_NOOR_LAST_REPLY,true,null,true);return}
 $('aiChatInput').value=text;sendAiChatMessage(true)
};
window.addEventListener('pagehide',()=>{if(_GOGO_WAKE_ON)toggleGogoWakeWord(false)});
})();
(()=>{
const mq=matchMedia('(min-width:1121px)'),home=document.getElementById('ssV3Overview');
function layout(){
 const items=[...home.children],hero=home.querySelector('.neon-hero'),metrics=document.getElementById('ccMetrics'),queue=document.getElementById('workQueue');
 for(const el of [home,...items])for(const k of ['display','grid-template-columns','grid-column','grid-row'])el.style.removeProperty(k);
 if(!mq.matches)return;
 home.style.setProperty('display','grid','important');home.style.setProperty('grid-template-columns','minmax(240px,.8fr) minmax(0,1.8fr)','important');
 for(const el of items)el.style.setProperty('grid-column','1 / -1','important');
 for(const [el,col,row] of [[hero,'1','2 / 4'],[metrics,'2','2'],[queue,'2','3']]){
 el.style.setProperty('grid-column',col,'important');el.style.setProperty('grid-row',row,'important');
 }
 metrics.style.setProperty('display','grid','important');
 hero.style.setProperty('display','flex','important');
 hero.style.setProperty('flex-direction','column','important');
 hero.style.setProperty('min-height','360px','important');
 hero.style.setProperty('padding','150px 18px 18px','important');
 const art=document.getElementById('deskArt');
 art.style.setProperty('inset','0 10% auto','important');art.style.setProperty('height','145px','important');
 const controls=hero.querySelector('.cc-actions');
 controls.style.setProperty('max-width','100%','important');controls.style.setProperty('width','100%','important');
 metrics.style.setProperty('grid-template-columns','repeat(2,minmax(0,1fr))','important');
}
layout();mq.addEventListener('change',layout);
})();
