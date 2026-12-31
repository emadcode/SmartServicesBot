/* A restrained product-demo shelf. All clips are local, silent publisher samples. */
(function(g){
'use strict';
const d=g.document;
const CLIPS=[
 {key:'chatgpt',re:/chatgpt|شات/i,label:'ChatGPT',ar:'الكتابة والبرمجة',en:'Writing & coding',source:'https://openai.com/index/introducing-canvas/'},
 {key:'canva',re:/canva|كانفا/i,label:'Canva',ar:'التصميم والمونتاج',en:'Design & editing',source:'https://www.canva.com/newsroom/news/creative-operating-system/'},
 {key:'zoom',re:/\bzoom\b/i,label:'Zoom',ar:'الاجتماعات',en:'Meetings',source:'https://www.zoom.com/en/'}
];
const SCENE_MS=10000;
const state={root:null,options:null,items:[],key:null,signature:'',observer:null,visible:false,paused:false,manual:false,video:null,generation:0,bound:false,timer:null,remaining:SCENE_MS,startedAt:0};
const reduced=()=>g.matchMedia?.('(prefers-reduced-motion: reduce)').matches===true;
const dataSaver=()=>!!g.navigator?.connection?.saveData||/^(slow-2g|2g)$/.test(g.navigator?.connection?.effectiveType||'');
const make=(tag,className,text)=>{const el=d.createElement(tag);if(className)el.className=className;if(text!=null)el.textContent=text;return el};
const ok=s=>s&&s.id!=null&&String(s.name||'')&&Number.isFinite(Number(s.price_egp))&&Number(s.price_egp)>0&&(s.stock==null||Number(s.stock)>0);
function choose(services){
 return CLIPS.map(c=>{const item=services.filter(s=>ok(s)&&c.re.test(String(s.name))).sort((a,b)=>Number(b.sold_count||0)-Number(a.sold_count||0))[0];return item?{...c,item}:null}).filter(Boolean);
}
function allowed(){return state.visible&&!d.hidden&&!state.paused&&((!reduced()&&!dataSaver())||state.manual)}
function pauseClock(reset=false){
 if(state.timer!==null){g.clearTimeout(state.timer);state.timer=null;state.remaining=Math.max(0,state.remaining-(g.performance.now()-state.startedAt))}
 if(reset)state.remaining=SCENE_MS;
 const line=state.root?.querySelector('.demo-progress-fill');if(line)line.style.animationPlayState='paused';
}
function schedule(){
 if(!allowed()||state.items.length<2||state.timer!==null)return;
 const generation=state.generation;state.startedAt=g.performance.now();
 const line=state.root?.querySelector('.demo-progress-fill');if(line)line.style.animationPlayState='running';
 state.timer=g.setTimeout(()=>{state.timer=null;state.remaining=SCENE_MS;if(generation!==state.generation||!allowed())return;const i=state.items.findIndex(x=>x.key===state.key);select(state.items[(i+1)%state.items.length].key)},state.remaining);
}
function stop(unload=false){pauseClock(unload);const v=state.video;if(!v)return;v.pause();if(unload){v.removeAttribute('src');try{v.load()}catch{}state.video=null;}}
function play(){
 const v=state.video;if(!v||!allowed())return;
 schedule();if(v.dataset.failed||(v.ended&&state.items.length>1))return;
 if(!v.hasAttribute('src')){
  const key=v.dataset.clip;const ext=v.canPlayType('video/webm; codecs="vp9"')?'webm':'mp4';
  v.src='/assets/service-demos/'+key+'.'+ext;v.load();
 }
 const p=v.play();if(p&&typeof p.catch==='function')p.catch(()=>{if(state.video===v){v.dataset.autoplayBlocked='true';updateControl()}});
}
function updateControl(){const v=state.video;if(v)state.root?.classList.toggle('demo-playing',!v.paused&&!v.ended)}
function bind(){
 if(state.bound)return;state.bound=true;
 d.addEventListener('visibilitychange',()=>{if(d.hidden){stop();updateControl()}else play()});
 g.matchMedia?.('(prefers-reduced-motion: reduce)').addEventListener?.('change',()=>{state.manual=false;if(reduced())stop();else play();updateControl()});
 g.addEventListener('pagehide',()=>stop());g.addEventListener('pageshow',()=>play());
}
function select(key,manual=false){
 const entry=state.items.find(x=>x.key===key);if(!entry||!state.root)return;
 if(state.key===key&&state.video){if(manual&&!state.paused){state.manual=true;play()}return}
 stop(true);state.key=key;state.generation++;const generation=state.generation;
 if(manual){state.manual=false;}
 const en=state.options.en,media=state.root.querySelector('.demo-player'),info=state.root.querySelector('.demo-info');
 const video=make('video','demo-video');video.dataset.clip=key;video.poster='/assets/service-demos/'+key+'.webp';video.muted=true;video.defaultMuted=true;video.setAttribute('muted','');video.playsInline=true;video.setAttribute('playsinline','');video.autoplay=true;video.setAttribute('autoplay','');video.loop=state.items.length===1;video.preload='none';video.width=672;video.height=378;video.setAttribute('aria-label',en?'Silent publisher product demonstration':'عرض توضيحي صامت من الناشر');state.video=video;
 video.addEventListener('play',()=>{delete video.dataset.autoplayBlocked;updateControl()});video.addEventListener('pause',updateControl);
 video.addEventListener('ended',()=>{if(generation===state.generation)updateControl()});
 video.addEventListener('error',()=>{if(generation!==state.generation)return;video.pause();video.removeAttribute('src');video.dataset.failed='true';updateControl();});
 media.replaceChildren(video);media.classList.remove('demo-changing');info.classList.remove('demo-copy-changing');g.requestAnimationFrame?.(()=>{if(generation!==state.generation)return;media.classList.add('demo-changing');info.classList.add('demo-copy-changing')});
 const brand=make('div','demo-brand');const mark=make('img','cinema-brand-mark');mark.src=g.ProductWorlds.logoFor(entry.item,state.options.asset);mark.alt='';mark.width=42;mark.height=42;mark.addEventListener('error',()=>{mark.src='/bot_logo.png'},{once:true});brand.append(mark,make('span','',entry.label));
 const head=make('h2','demo-title',en?entry.en:entry.ar);
 const plan=make('p','demo-plan',entry.item.name);plan.dir='auto';
 const value=make('strong','demo-price',state.options.price(entry.item.price_egp));value.dir='ltr';
 const source=make('a','demo-source',en?'Publisher demo · plan may differ':'عرض الناشر • تفاصيل الباقة قد تختلف');source.setAttribute('aria-label',en?'Publisher demonstration source; plan details may differ':'مصدر العرض من الناشر؛ تفاصيل الباقة قد تختلف');source.href=entry.source;source.target='_blank';source.rel='noopener noreferrer';
 const cta=make('button','demo-cta',en?'View subscription':'عرض الاشتراك');cta.type='button';cta.addEventListener('click',()=>state.options.open(entry.item.id));
 const row=make('div','demo-action');row.append(cta);source.classList.add('demo-source-quiet');
 info.replaceChildren(brand,head,plan,value,row,source);
 const progress=state.root.querySelector('.demo-progress');if(progress){const fill=make('span','demo-progress-fill');progress.replaceChildren(fill)}
 state.root.querySelectorAll('.demo-tab').forEach(t=>t.setAttribute('aria-current',String(t.dataset.key===key)));
 updateControl();play();
}
function render(root,services,options){
 if(!root)return;bind();state.options=options;state.root=root;root.classList.add('compact-showcase');
 const items=options.ready?choose(services||[]):[];
 const sig=JSON.stringify([options.en,options.ready,options.loading,items.map(x=>[x.key,x.item.id,x.item.name,x.item.logo_url,options.price(x.item.price_egp)])]);
 if(sig===state.signature)return;state.signature=sig;
 const previous=state.key;state.items=items;state.key=null;stop(true);
 const holder=root.querySelector('.world-list');if(!holder)return;
 state.observer?.disconnect();state.visible=false;
 if(!items.length){holder.replaceChildren(make('p','demo-empty',options.loading?(options.en?'Loading subscriptions…':'جاري تحميل الاشتراكات…'):(options.en?'Browse the catalogue below.':'تصفح الخدمات المتاحة بالأسفل.')));return}
 const panel=make('div','demo-panel'),info=make('div','demo-info'),media=make('div','demo-player');
 panel.append(media,info);
 const tabs=make('nav','demo-tabs');tabs.setAttribute('aria-label',options.en?'Product demonstrations':'عروض الخدمات');
 items.forEach(x=>{const b=make('button','demo-tab');b.type='button';b.dataset.key=x.key;b.setAttribute('aria-current','false');const logo=make('img','cinema-tab-logo');logo.src=g.ProductWorlds.logoFor(x.item,options.asset);logo.alt='';logo.width=24;logo.height=24;logo.addEventListener('error',()=>{logo.src='/bot_logo.png'},{once:true});b.append(logo,make('span','',x.label));b.addEventListener('click',()=>select(x.key,true));tabs.append(b)});
 /* The named service tabs replace the redundant next button. */
 const progress=make('div','demo-progress');progress.setAttribute('aria-hidden','true');panel.append(tabs,progress);holder.replaceChildren(panel);
 // Only one visible clip is loaded; scrolling away or hiding the page pauses decoding.
 if('IntersectionObserver' in g){state.observer=new g.IntersectionObserver(entries=>{for(const e of entries)if(e.target===panel){state.visible=e.isIntersecting&&e.intersectionRatio>=.12;if(state.visible)play();else stop();updateControl()}},{threshold:[0,.12,.65]});state.observer.observe(panel);}
 else state.visible=true;
 select(items.some(x=>x.key===previous)?previous:items[0].key);
}
function setPaused(value){state.paused=!!value;state.manual=false;if(value)stop();else play();updateControl()}
g.CompactShowcase={render,setPaused,choose,_state:()=>({key:state.key,visible:state.visible,paused:state.paused,loaded:!!state.video?.hasAttribute('src'),sceneMs:SCENE_MS,timerActive:state.timer!==null})};
})(window);
