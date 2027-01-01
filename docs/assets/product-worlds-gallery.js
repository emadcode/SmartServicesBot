/* Motion Deck – one stage, persistent selectable chapters, actual catalogue prices. */
(function(g){
'use strict';const d=g.document;
const DEMOS=[
{key:'chatgpt',re:/chatgpt|شات/i,label:'ChatGPT',ar:'الكتابة والبرمجة',en:'Writing and coding',clip:'chatgpt',source:'https://openai.com/index/introducing-canvas/'},
{key:'claude',re:/claude|كلود/i,label:'Claude',ar:'من الفكرة إلى الكود',en:'From an idea to code',art:'code'},
{key:'canva',re:/canva|كانفا/i,label:'Canva',ar:'تصميم ومونتاج',en:'Design and editing',clip:'canva',source:'https://www.canva.com/newsroom/news/creative-operating-system/'},
{key:'gemini',re:/gemini|جيميني|جيميناي/i,label:'Gemini',ar:'بحث وتنظيم الأفكار',en:'Research and organise ideas',art:'research'},
{key:'zoom',re:/\bzoom\b|زووم/i,label:'Zoom',ar:'الاجتماعات والملاحظات',en:'Meetings and notes',clip:'zoom',source:'https://www.zoom.com/en/'}
];
const MS=10000,S={root:null,opts:null,items:[],index:0,sig:'',observer:null,visible:false,paused:false,video:null,timer:null,remaining:MS,started:0,bound:false,gen:0,panel:null,media:null,progress:null};
const make=(tag,cls,text)=>{const el=d.createElement(tag);if(cls)el.className=cls;if(text!=null)el.textContent=text;return el};
const reduce=()=>g.matchMedia?.('(prefers-reduced-motion: reduce)').matches===true;
const saver=()=>!!g.navigator?.connection?.saveData||/^(slow-2g|2g)$/.test(g.navigator?.connection?.effectiveType||'');
const eligible=s=>s&&s.id!=null&&Number.isFinite(Number(s.price_egp))&&Number(s.price_egp)>0&&(s.stock==null||Number(s.stock)>0);
function choose(services){return DEMOS.map(def=>{const item=services.filter(s=>eligible(s)&&def.re.test(String(s.name||''))).sort((a,b)=>Number(b.sold_count||0)-Number(a.sold_count||0))[0];return item?{...def,item}:null}).filter(Boolean);}
function logo(entry,cls){const img=make('img',cls);img.src=g.ProductWorlds.logoFor(entry.item,S.opts.asset);img.alt='';img.width=30;img.height=30;img.decoding='async';img.addEventListener('error',()=>{img.src='/bot_logo.png'},{once:true});return img}
function poster(entry){const img=make('img','gallery-poster');img.alt='';img.width=672;img.height=378;img.decoding='async';img.src=entry.clip?'/assets/service-demos/'+entry.clip+'.webp':entry.art==='code'?'/assets/service-reference/claude.webp':logo(entry,'').src;img.addEventListener('error',()=>{img.src=logo(entry,'').src},{once:true});return img}
function canRun(){return S.visible&&!d.hidden&&!S.paused&&!reduce()&&!saver()&&!S.root?.hidden&&S.root?.style.display!=='none'&&!S.panel?.querySelector('.gallery-info')?.contains(d.activeElement);}
function clock(reset=false){if(S.timer!==null){g.clearTimeout(S.timer);S.timer=null;S.remaining=Math.max(0,S.remaining-(g.performance.now()-S.started));}if(reset)S.remaining=MS;if(S.progress)S.progress.style.animationPlayState='paused';}
function stop(unload=false){clock(unload);S.panel?.classList.remove('gallery-playing');if(S.video){S.video.pause();if(unload){S.video.removeAttribute('src');try{S.video.load()}catch{}S.video=null}}}
function start(){
 if(!canRun())return;
 S.panel?.classList.add('gallery-playing');
 if(S.video&&!S.video.dataset.failed&&!S.video.ended){
  if(!S.video.hasAttribute('src')){const key=S.video.dataset.clip;const ext=S.video.canPlayType('video/webm; codecs="vp9"')?'webm':'mp4';S.video.src='/assets/service-demos/'+key+'.'+ext;S.video.load();}
  const p=S.video.play();if(p?.catch)p.catch(()=>{});
 }
 if(S.items.length>1&&S.timer===null){const gen=S.gen;S.started=g.performance.now();if(S.progress)S.progress.style.animationPlayState='running';S.timer=g.setTimeout(()=>{S.timer=null;S.remaining=MS;if(gen===S.gen&&canRun())select((S.index+1)%S.items.length);},S.remaining);}
}
function illustration(entry){
 const frame=make('div','gallery-illustration '+(entry.art==='code'?'gallery-code':'gallery-research'));
 frame.setAttribute('role','img');frame.setAttribute('aria-label',S.opts.en?'Illustrative motion graphic for '+entry.label:'موشن جرافيك توضيحي لخدمة '+entry.label);
 const top=make('div','gallery-illustration-head');top.append(logo(entry,'gallery-illustration-mark'),make('span','',entry.label),make('span','gallery-art-note',S.opts.en?'Illustration':'تصميم توضيحي'));frame.append(top);
 if(entry.art==='code'){
  const work=make('div','gallery-code-work');const editor=make('div','gallery-editor');editor.append(make('small','','main.py'));
  const code=make('pre','gallery-code-lines','def summarize(text):\n    words = text.split()\n    return " ".join(words[:30])\n\nprint(summarize(article))');editor.append(code);
  const result=make('div','gallery-output');result.append(make('small','','Result'),make('p','','A short, readable summary of your idea.'),make('span','gallery-output-status','✓'));
  work.append(editor,result);frame.append(work);
 }else{
  const query=make('div','gallery-research-query',S.opts.en?'Plan a learning project':'خطط لمشروع تعليمي');frame.append(query);
  const rows=make('div','gallery-research-rows');for(const [i,txt] of (S.opts.en?['Find sources','Organise notes','Outline next steps']:['ابحث عن المصادر','رتّب الملاحظات','حدد الخطوات']).entries()){const row=make('div','gallery-research-row');row.style.setProperty('--row',String(i));row.append(make('span','',String(i+1)),make('strong','',txt));rows.append(row);}frame.append(rows);
 }
 return frame;
}
function select(index){
 if(!S.items.length||!S.root)return;const active=S.items[index];if(!active)return;stop(true);S.index=index;S.gen++;
 const gen=S.gen,track=S.panel.querySelector('.gallery-track'),info=S.panel.querySelector('.gallery-info');
 track.replaceChildren();track.dataset.count='1';
 const cell=make('div','gallery-cell is-active'),visual=make('div','gallery-screen');S.media=visual;
 if(active.clip){const video=make('video','gallery-video');video.dataset.clip=active.clip;video.poster='/assets/service-demos/'+active.clip+'.webp';video.muted=true;video.defaultMuted=true;video.setAttribute('muted','');video.playsInline=true;video.setAttribute('playsinline','');video.autoplay=true;video.setAttribute('autoplay','');video.preload='none';video.width=672;video.height=378;video.setAttribute('aria-label',S.opts.en?'Silent publisher product demonstration':'عرض صامت من الناشر');video.addEventListener('error',()=>{if(gen!==S.gen)return;video.pause();video.removeAttribute('src');video.dataset.failed='true'});S.video=video;visual.append(video)}
 else visual.append(illustration(active));
 cell.append(visual);track.append(cell);
 const chapter=S.panel.querySelector('.gallery-chapter-count');
 chapter.textContent=(S.opts.en?'Chapter ':'العرض ')+(index+1)+' / '+S.items.length;
 S.panel.querySelectorAll('.gallery-tab').forEach(t=>{
  const selected=t.dataset.key===active.key;t.setAttribute('aria-current',String(selected));
  const line=t.querySelector('.deck-segment');line.replaceChildren();
  if(selected){const fill=make('span','gallery-progress');line.append(fill);S.progress=fill;
   const rail=t.parentElement;if(S.visible&&rail?.scrollBy){const a=t.getBoundingClientRect(),r=rail.getBoundingClientRect();const delta=a.left<r.left?a.left-r.left:a.right>r.right?a.right-r.right:0;if(Math.abs(delta)>2)rail.scrollBy({left:delta,behavior:reduce()?'instant':'smooth'});}
  }
 });
 const brand=make('div','gallery-selected-brand');brand.append(logo(active,'gallery-info-logo'),make('strong','',active.label));
 const copy=make('div','gallery-selected-copy');const plan=make('strong','gallery-plan',active.item.name);plan.dir='auto';copy.append(plan,make('small','',S.opts.en?active.en:active.ar));
 const price=make('bdi','gallery-price',S.opts.price(active.item.price_egp));
 const button=make('button','gallery-buy',S.opts.en?'View subscription':'عرض الاشتراك');button.type='button';button.addEventListener('click',()=>S.opts.open(active.item.id));
 const source=active.source?make('a','gallery-source',S.opts.en?'Publisher demo':'عرض من الناشر'):make('span','gallery-source',S.opts.en?'Illustrative motion':'موشن توضيحي');
 if(active.source){source.href=active.source;source.rel='noopener noreferrer';source.target='_blank';source.setAttribute('aria-label',S.opts.en?'Publisher demo; actual plan details may differ':'عرض الناشر؛ تفاصيل الباقة قد تختلف');}
 const actions=make('div','deck-purchase');actions.append(price,button);info.replaceChildren(brand,copy,actions,source);
 if(g.requestAnimationFrame&&!reduce())g.requestAnimationFrame(()=>{if(gen===S.gen)S.panel?.classList.add('gallery-scene-enter')});
 start();
}
function bind(){if(S.bound)return;S.bound=true;d.addEventListener('visibilitychange',()=>d.hidden?stop():start());g.addEventListener('pagehide',()=>stop());g.addEventListener('pageshow',()=>start());g.matchMedia?.('(prefers-reduced-motion: reduce)').addEventListener?.('change',()=>reduce()?stop():start());}
function updatePause(){const button=d.getElementById('worldMotionPause');if(!button)return;button.setAttribute('aria-pressed',String(S.paused));button.textContent=S.paused?(S.opts?.en?'Resume motion':'تشغيل الحركة'):(S.opts?.en?'Pause motion':'إيقاف الحركة');button.disabled=reduce()||saver();}
function render(root,services,opts){
 if(!root)return;bind();S.root=root;S.opts=opts;const items=opts.ready?choose(services||[]):[];
 const sig=JSON.stringify([opts.ready,opts.loading,opts.en,items.map(x=>[x.key,x.item.id,x.item.name,x.item.logo_url,opts.price(x.item.price_egp)])]);if(sig===S.sig){updatePause();return;}
 const prev=S.items[S.index]?.key;S.sig=sig;stop(true);S.observer?.disconnect();S.visible=false;S.items=items;
 const holder=root.querySelector('.world-list');if(!holder)return;
 if(!items.length){holder.replaceChildren(make('p','gallery-empty',opts.loading?(opts.en?'Loading subscriptions…':'جاري تحميل الاشتراكات…'):(opts.en?'Explore the catalogue below.':'تصفح الاشتراكات بالأسفل.')));updatePause();return;}
 const panel=make('div','gallery-panel motion-deck'),stage=make('div','deck-stage'),tabs=make('nav','gallery-tabs deck-chapters');
 tabs.setAttribute('aria-label',opts.en?'Product demonstrations':'عروض الخدمات');
 const chapterHeader=make('div','deck-chapter-header');
 chapterHeader.append(make('h2','deck-chapter-title',opts.en?'Explore the demos':'تصفح عروض الخدمات'),make('span','gallery-chapter-count'));
 for(const [i,entry] of items.entries()){
  const tab=make('button','gallery-tab');tab.type='button';tab.dataset.key=entry.key;tab.setAttribute('aria-current','false');
  tab.setAttribute('aria-label',(opts.en?'Preview ':'معاينة ')+entry.label);
  const preview=make('span','deck-thumb');const image=poster(entry);image.loading='lazy';preview.append(image);
  const caption=make('span','deck-caption');caption.append(logo(entry,'gallery-tab-mark'),make('span','deck-name',entry.label));
  tab.append(preview,caption,make('span','deck-segment'));tab.addEventListener('click',()=>select(i));tabs.append(tab);
 }
 stage.append(make('div','gallery-track'),make('div','gallery-info'));panel.append(stage,chapterHeader,tabs);S.panel=panel;holder.replaceChildren(panel);
 panel.querySelector('.gallery-info').addEventListener('focusin',()=>stop());panel.querySelector('.gallery-info').addEventListener('focusout',()=>g.queueMicrotask(()=>start()));
 if('IntersectionObserver' in g){S.observer=new g.IntersectionObserver(entries=>{for(const entry of entries)if(entry.target===panel){S.visible=entry.isIntersecting&&entry.intersectionRatio>=.2;if(S.visible)start();else stop();}},{threshold:[0,.2,.65]});S.observer.observe(panel)}else S.visible=true;
 const idx=items.findIndex(x=>x.key===prev);select(idx>=0?idx:0);updatePause();
}
function togglePause(){S.paused=!S.paused;if(S.paused)stop();else start();updatePause();}
g.MotionGallery={render,choose,togglePause,suspend:()=>{S.visible=false;stop()},state:()=>({key:S.items[S.index]?.key,visible:S.visible,timerActive:S.timer!==null,videoLoaded:!!S.video?.hasAttribute('src'),duration:MS})};
})(window);
