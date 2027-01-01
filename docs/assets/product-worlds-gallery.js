/* Motion Deck – one stage, persistent selectable chapters, actual catalogue prices. */
(function(g){
'use strict';const d=g.document;
const DEMOS=[
{key:'chatgpt',re:/chatgpt|شات/i,label:'ChatGPT',ar:'الكتابة والبرمجة',en:'Writing and coding',art:'chat',clips:['chatgpt-writing','chatgpt-coding']},
{key:'claude',re:/claude|كلود/i,label:'Claude',ar:'من الفكرة إلى الكود',en:'From an idea to code',art:'code'},
{key:'canva',re:/canva|كانفا/i,label:'Canva',ar:'تصميم ومونتاج',en:'Design and editing',art:'design'},
{key:'gemini',re:/gemini|جيميني|جيميناي/i,label:'Gemini',ar:'بحث وتنظيم الأفكار',en:'Research and organise ideas',art:'research'},
{key:'zoom',re:/\bzoom\b|زووم/i,label:'Zoom',ar:'الاجتماعات والملاحظات',en:'Meetings and notes',art:'meeting'}
];
const MS=10000,S={root:null,opts:null,items:[],index:0,sig:'',observer:null,visible:false,paused:false,video:null,timer:null,remaining:MS,started:0,bound:false,gen:0,panel:null,media:null,progress:null,chatRotation:0};
const make=(tag,cls,text)=>{const el=d.createElement(tag);if(cls)el.className=cls;if(text!=null)el.textContent=text;return el};
const reduce=()=>g.matchMedia?.('(prefers-reduced-motion: reduce)').matches===true;
const saver=()=>!!g.navigator?.connection?.saveData||/^(slow-2g|2g)$/.test(g.navigator?.connection?.effectiveType||'');
const eligible=s=>s&&s.id!=null&&Number.isFinite(Number(s.price_egp))&&Number(s.price_egp)>0&&(s.stock==null||Number(s.stock)>0);
function choose(services){return DEMOS.map(def=>{const item=services.filter(s=>eligible(s)&&def.re.test(String(s.name||''))).sort((a,b)=>Number(b.sold_count||0)-Number(a.sold_count||0))[0];return item?{...def,item}:null}).filter(Boolean);}
function logo(entry,cls){const img=make('img',cls);img.src=g.ProductWorlds.logoFor(entry.item,S.opts.asset);img.alt='';img.width=30;img.height=30;img.decoding='async';img.addEventListener('error',()=>{img.src='/bot_logo.png'},{once:true});return img}
function poster(entry){const img=make('img','gallery-poster');img.alt='';img.width=672;img.height=378;img.decoding='async';img.src=S.opts.asset(entry.item.banner_img||'/api/poster/'+encodeURIComponent(entry.item.id)+'.jpg');img.addEventListener('error',()=>{img.src=logo(entry,'').src},{once:true});return img}
function canRun(){return S.visible&&!d.hidden&&!S.paused&&!reduce()&&!saver()&&!S.root?.hidden&&S.root?.style.display!=='none'&&!S.panel?.querySelector('.gallery-info')?.contains(d.activeElement);}
function clock(reset=false){if(S.timer!==null){g.clearTimeout(S.timer);S.timer=null;S.remaining=Math.max(0,S.remaining-(g.performance.now()-S.started));}if(reset)S.remaining=MS;if(S.progress)S.progress.style.animationPlayState='paused';}
function stop(unload=false){clock(unload);S.panel?.classList.remove('gallery-playing');if(S.video){S.video.pause();if(unload){S.video.removeAttribute('src');try{S.video.load()}catch{}S.video=null;}}}
function start(){
 if(!canRun())return;
 S.panel?.classList.add('gallery-playing');
 if(S.video&&!S.video.dataset.failed&&!S.video.ended){if(!S.video.hasAttribute('src')){const ext=S.video.canPlayType('video/webm; codecs="vp9"')?'webm':'mp4';S.video.src='/assets/original-demos/'+S.video.dataset.clip+'.'+ext;S.video.load();}const p=S.video.play();if(p?.catch)p.catch(()=>{});}
 if(S.items.length>1&&S.timer===null){const gen=S.gen;S.started=g.performance.now();if(S.progress)S.progress.style.animationPlayState='running';S.timer=g.setTimeout(()=>{S.timer=null;S.remaining=MS;if(gen===S.gen&&canRun())select((S.index+1)%S.items.length);},S.remaining);}
}
function illustration(entry){
 const frame=make('div','gallery-illustration '+(entry.art==='code'?'gallery-code':entry.art==='research'?'gallery-research':'gallery-functional'));
 frame.setAttribute('role','img');frame.setAttribute('aria-label',S.opts.en?'Illustrative motion graphic for '+entry.label:'موشن جرافيك توضيحي لخدمة '+entry.label);
 const top=make('div','gallery-illustration-head');top.append(logo(entry,'gallery-illustration-mark'),make('span','',entry.label),make('span','gallery-art-note',S.opts.en?'Illustration':'تصميم توضيحي'));frame.append(top);
 if(entry.art==='code'){
  const work=make('div','gallery-code-work');const editor=make('div','gallery-editor');editor.append(make('small','','main.py'));
  const code=make('pre','gallery-code-lines','def summarize(text):\n    words = text.split()\n    return " ".join(words[:30])\n\nprint(summarize(article))');editor.append(code);
  const result=make('div','gallery-output');result.append(make('small','','Result'),make('p','','A short, readable summary of your idea.'),make('span','gallery-output-status','✓'));
  work.append(editor,result);frame.append(work);
 }else if(entry.art==='research'){
  const query=make('div','gallery-research-query',S.opts.en?'Plan a learning project':'خطط لمشروع تعليمي');frame.append(query);
  const rows=make('div','gallery-research-rows');for(const [i,txt] of (S.opts.en?['Find sources','Organise notes','Outline next steps']:['ابحث عن المصادر','رتّب الملاحظات','حدد الخطوات']).entries()){const row=make('div','gallery-research-row');row.style.setProperty('--row',String(i));row.append(make('span','',String(i+1)),make('strong','',txt));rows.append(row);}frame.append(rows);
 }else{
  const art=make('div','gallery-original-motion');art.append(g.ProductWorlds.makeServiceArt(entry.item,S.opts.asset,S.opts.en));frame.append(art);
 }
 return frame;
}
function select(index){
 if(!S.items.length||!S.root)return;const active=S.items[index];if(!active)return;stop(true);S.index=index;S.gen++;
 const gen=S.gen,track=S.panel.querySelector('.gallery-track'),info=S.panel.querySelector('.gallery-info');
 track.replaceChildren();track.dataset.count='1';
 const cell=make('div','gallery-cell is-active'),visual=make('div','gallery-screen');S.media=visual;
 if(active.clips?.length){
  const key=active.clips[S.chatRotation++%active.clips.length],video=make('video','gallery-video');
  video.dataset.clip=key;video.poster='/assets/original-demos/'+key+'.webp';video.muted=true;video.defaultMuted=true;video.setAttribute('muted','');video.playsInline=true;video.setAttribute('playsinline','');video.autoplay=true;video.setAttribute('autoplay','');video.preload='none';video.width=960;video.height=540;video.setAttribute('aria-label',S.opts.en?'Original illustrative ChatGPT example, not a live session':'فيديو توضيحي أصلي لـChatGPT، وليس محادثة حية');
  video.addEventListener('error',()=>{if(gen!==S.gen)return;video.pause();video.removeAttribute('src');video.dataset.failed='true';video.replaceWith(illustration(active));S.video=null;});S.video=video;visual.append(video);
 }else visual.append(illustration(active));
 const controls=make('div','deck-player-controls'),toggle=make('button','deck-player-toggle');toggle.id='worldMotionPause';toggle.type='button';toggle.addEventListener('click',togglePause);const progress=make('div','deck-player-progress');progress.setAttribute('aria-hidden','true');const fill=make('span','gallery-progress');progress.append(fill);S.progress=fill;controls.append(toggle,make('span','deck-player-count',(index+1)+' / '+S.items.length),progress,make('span','deck-player-duration','10s'));cell.append(visual,controls);track.append(cell);updatePause();
 const chapter=S.panel.querySelector('.gallery-chapter-count');
 chapter.textContent=(S.opts.en?'Chapter ':'العرض ')+(index+1)+' / '+S.items.length;
 S.panel.querySelectorAll('.gallery-tab').forEach(t=>{
  const selected=t.dataset.key===active.key;t.setAttribute('aria-current',String(selected));
  const line=t.querySelector('.deck-segment');line.replaceChildren();
  if(selected){
   const rail=t.parentElement;if(S.visible&&rail?.scrollBy){const a=t.getBoundingClientRect(),r=rail.getBoundingClientRect();const delta=a.left<r.left?a.left-r.left:a.right>r.right?a.right-r.right:0;if(Math.abs(delta)>2)rail.scrollBy({left:delta,behavior:reduce()?'instant':'smooth'});}
  }
 });
 S.panel.querySelectorAll('.deck-timeline-button').forEach(t=>t.setAttribute('aria-current',String(t.dataset.key===active.key)));
 const brand=make('div','gallery-selected-brand');brand.append(logo(active,'gallery-info-logo'),make('strong','',active.label));
 const copy=make('div','gallery-selected-copy');const plan=make('strong','gallery-plan',active.item.name);plan.dir='auto';copy.append(plan,make('small','',S.opts.en?active.en:active.ar));
 const price=make('bdi','gallery-price',S.opts.price(active.item.price_egp));
 const button=make('button','gallery-buy',S.opts.en?'View subscription':'عرض الاشتراك');button.type='button';button.addEventListener('click',()=>S.opts.open(active.item.id));
 const source=active.source?make('a','gallery-source',S.opts.en?'Publisher demo':'عرض من الناشر'):make('span','gallery-source',S.opts.en?'Illustrative motion':'موشن توضيحي');
 if(active.source){source.href=active.source;source.rel='noopener noreferrer';source.target='_blank';source.setAttribute('aria-label',S.opts.en?'Publisher demo; actual plan details may differ':'عرض الناشر؛ تفاصيل الباقة قد تختلف');}
 const about=make('div','deck-about');about.append(make('h3','', (S.opts.en?'About ':'عن ')+active.label),make('p','',S.opts.en?active.en:active.ar),source);
 const capability=make('div','deck-capabilities');capability.append(make('h3','',S.opts.en?'Subscription details':'تفاصيل الاشتراك'));
 const facts=[active.item.duration,active.item.warranty].filter(x=>typeof x==='string'&&x.trim()).slice(0,2);if(facts.length){for(const fact of facts)capability.append(make('p','deck-fact',fact));}else capability.append(make('p','',S.opts.en?'See the plan for full details':'راجع الباقة للاطلاع على كل التفاصيل'));
 const planBox=make('div','deck-plan-box');planBox.append(make('h3','',S.opts.en?'Available plan':'الباقة المتاحة'),copy);const actions=make('div','deck-purchase');actions.append(price,button);planBox.append(actions);info.replaceChildren(about,capability,planBox);
 if(g.requestAnimationFrame&&!reduce())g.requestAnimationFrame(()=>{if(gen===S.gen)S.panel?.classList.add('gallery-scene-enter')});
 start();
}
function bind(){if(S.bound)return;S.bound=true;d.addEventListener('visibilitychange',()=>d.hidden?stop():start());g.addEventListener('pagehide',()=>stop());g.addEventListener('pageshow',()=>start());g.matchMedia?.('(prefers-reduced-motion: reduce)').addEventListener?.('change',()=>reduce()?stop():start());}
function updatePause(){const button=d.getElementById('worldMotionPause');if(!button)return;button.setAttribute('aria-pressed',String(S.paused));const label=S.paused?(S.opts?.en?'Resume motion':'تشغيل الحركة'):(S.opts?.en?'Pause motion':'إيقاف الحركة');button.textContent=S.paused?'▶':'Ⅱ';button.setAttribute('aria-label',label);button.title=label;button.disabled=reduce()||saver();}
function render(root,services,opts){
 if(!root)return;bind();S.root=root;S.opts=opts;const items=opts.ready?choose(services||[]):[];
 const sig=JSON.stringify([opts.ready,opts.loading,opts.en,items.map(x=>[x.key,x.item.id,x.item.name,x.item.logo_url,opts.price(x.item.price_egp)])]);if(sig===S.sig){updatePause();return;}
 const prev=S.items[S.index]?.key;S.sig=sig;stop(true);S.observer?.disconnect();S.visible=false;S.items=items;
 const holder=root.querySelector('.world-list');if(!holder)return;const legacy=root.querySelector('.deck-legacy-pause');if(legacy&&items.length)legacy.remove();const heading=root.querySelector('.world-top');
 if(!items.length){if(heading)root.insertBefore(heading,root.querySelector('.world-layout'));holder.replaceChildren(make('p','gallery-empty',opts.loading?(opts.en?'Loading subscriptions…':'جاري تحميل الاشتراكات…'):(opts.en?'Explore the catalogue below.':'تصفح الاشتراكات بالأسفل.')));updatePause();return;}
 const panel=make('div','gallery-panel motion-deck'),stage=make('div','deck-stage'),tabs=make('nav','gallery-tabs deck-chapters');
 tabs.setAttribute('aria-label',opts.en?'Product demonstrations':'عروض الخدمات');
 const chapterHeader=make('div','deck-chapter-header'),timeline=make('nav','deck-timeline');timeline.setAttribute('aria-label',opts.en?'Chapters':'فصول العرض');chapterHeader.append(make('h2','deck-chapter-title',opts.en?'Chapters':'فصول العرض'),make('span','gallery-chapter-count'));
 for(const [i,entry] of items.entries()){
  const tick=make('button','deck-timeline-button');tick.type='button';tick.dataset.key=entry.key;tick.setAttribute('aria-current','false');tick.append(make('span','deck-tick'),make('span','deck-tick-time','0:'+String(i*10).padStart(2,'0')),make('span','deck-tick-name',entry.label));tick.addEventListener('click',()=>select(i));timeline.append(tick);
  const tab=make('button','gallery-tab');tab.type='button';tab.dataset.key=entry.key;tab.setAttribute('aria-current','false');
  tab.setAttribute('aria-label',(opts.en?'Preview ':'معاينة ')+entry.label);
  const preview=make('span','deck-thumb');const image=poster(entry);image.loading='lazy';preview.append(image);
  const caption=make('span','deck-caption');caption.append(logo(entry,'gallery-tab-mark'),make('span','deck-name',entry.label));
  tab.append(preview,caption,make('span','deck-segment'));tab.addEventListener('click',()=>select(i));tabs.append(tab);
 }
 const track=make('div','gallery-track');if(heading)stage.append(heading);stage.append(track);const chapterBox=make('div','deck-chapter-box');chapterBox.append(chapterHeader,timeline);const selector=make('div','deck-selector');selector.append(make('h2','deck-selector-title',opts.en?'Select Demo':'اختار العرض'),tabs);const navigation=make('div','deck-navigation');navigation.append(chapterBox,selector);panel.append(stage,navigation,make('div','gallery-info'));S.panel=panel;holder.replaceChildren(panel);
 panel.querySelector('.gallery-info').addEventListener('focusin',()=>stop());panel.querySelector('.gallery-info').addEventListener('focusout',()=>g.queueMicrotask(()=>start()));
 if('IntersectionObserver' in g){S.observer=new g.IntersectionObserver(entries=>{for(const entry of entries)if(entry.target===track){S.visible=entry.isIntersecting&&entry.intersectionRatio>=.2;if(S.visible)start();else stop();}},{threshold:[0,.2,.65]});S.observer.observe(track)}else S.visible=true;
 const idx=items.findIndex(x=>x.key===prev);select(idx>=0?idx:0);updatePause();
}
function togglePause(){S.paused=!S.paused;if(S.paused)stop();else start();updatePause();}
g.MotionGallery={render,choose,togglePause,suspend:()=>{S.visible=false;stop()},state:()=>({key:S.items[S.index]?.key,visible:S.visible,timerActive:S.timer!==null,videoLoaded:!!S.video?.hasAttribute('src'),duration:MS})};
})(window);
