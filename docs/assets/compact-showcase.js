/* A restrained product-demo shelf. All clips are local, silent publisher samples. */
(function(g){
'use strict';
const d=g.document;
const CLIPS=[
 {key:'chatgpt',re:/chatgpt|شات/i,label:'ChatGPT',ar:'الكتابة والبرمجة',en:'Writing & coding',source:'https://openai.com/index/introducing-canvas/'},
 {key:'canva',re:/canva|كانفا/i,label:'Canva',ar:'التصميم والمونتاج',en:'Design & editing',source:'https://www.canva.com/newsroom/news/creative-operating-system/'},
 {key:'zoom',re:/\bzoom\b/i,label:'Zoom',ar:'الاجتماعات',en:'Meetings',source:'https://www.zoom.com/en/'}
];
const state={root:null,options:null,items:[],key:null,signature:'',observer:null,visible:false,paused:false,manual:false,video:null,generation:0,bound:false};
const reduced=()=>g.matchMedia?.('(prefers-reduced-motion: reduce)').matches===true;
const dataSaver=()=>!!g.navigator?.connection?.saveData||/^(slow-2g|2g)$/.test(g.navigator?.connection?.effectiveType||'');
const make=(tag,className,text)=>{const el=d.createElement(tag);if(className)el.className=className;if(text!=null)el.textContent=text;return el};
const ok=s=>s&&s.id!=null&&String(s.name||'')&&Number.isFinite(Number(s.price_egp))&&Number(s.price_egp)>0&&(s.stock==null||Number(s.stock)>0);
function choose(services){
 return CLIPS.map(c=>{const item=services.filter(s=>ok(s)&&c.re.test(String(s.name))).sort((a,b)=>Number(b.sold_count||0)-Number(a.sold_count||0))[0];return item?{...c,item}:null}).filter(Boolean);
}
function allowed(){return state.visible&&!d.hidden&&!state.paused&&((!reduced()&&!dataSaver())||state.manual)}
function stop(unload=false){const v=state.video;if(!v)return;v.pause();if(unload){v.removeAttribute('src');try{v.load()}catch{}state.video=null;}}
function play(){
 const v=state.video;if(!v||!allowed())return;
 if(!v.hasAttribute('src')){
  const key=v.dataset.clip;const ext=v.canPlayType('video/webm; codecs="vp9"')?'webm':'mp4';
  v.src='/assets/service-demos/'+key+'.'+ext;v.load();
 }
 const p=v.play();if(p&&typeof p.catch==='function')p.catch(()=>{if(state.video===v)updateControl()});
}
function updateControl(){
 const button=state.root?.querySelector('.demo-play');if(!button)return;
 const running=!!state.video&&!state.video.paused&&!state.video.ended;
 button.setAttribute('aria-label',running?(state.options.en?'Pause video':'إيقاف الفيديو'):(state.options.en?'Play video':'تشغيل الفيديو'));
 button.textContent=running?'Ⅱ':'▶';button.setAttribute('aria-pressed',String(!running));
}
function logo(item){const img=make('img','demo-logo');img.alt='';img.width=32;img.height=32;img.loading='lazy';img.decoding='async';img.src=g.ProductWorlds.logoFor(item,state.options.asset);img.addEventListener('error',()=>{img.src='/bot_logo.png'},{once:true});return img}
function bind(){
 if(state.bound)return;state.bound=true;
 d.addEventListener('visibilitychange',()=>{if(d.hidden){stop();updateControl()}else play()});
 g.matchMedia?.('(prefers-reduced-motion: reduce)').addEventListener?.('change',()=>{state.manual=false;if(reduced())stop();else play();updateControl()});
 g.addEventListener('pagehide',()=>stop(true));
}
function select(key,manual=false){
 const entry=state.items.find(x=>x.key===key);if(!entry||!state.root)return;
 if(state.key===key&&state.video){if(manual){state.manual=true;state.paused=false;play()}return}
 stop(true);state.key=key;state.generation++;const generation=state.generation;
 if(manual)state.manual=false;
 const en=state.options.en,media=state.root.querySelector('.demo-player'),info=state.root.querySelector('.demo-info');
 const video=make('video','demo-video');video.dataset.clip=key;video.poster='/assets/service-demos/'+key+'.webp';video.muted=true;video.defaultMuted=true;video.playsInline=true;video.preload='none';video.width=672;video.height=378;video.setAttribute('aria-label',en?'Silent publisher product demonstration':'عرض توضيحي صامت من الناشر');state.video=video;
 video.addEventListener('play',updateControl);video.addEventListener('pause',updateControl);
 video.addEventListener('ended',()=>{if(generation!==state.generation||!allowed())return;const i=state.items.findIndex(x=>x.key===state.key);select(state.items[(i+1)%state.items.length].key);});
 video.addEventListener('error',()=>{if(generation!==state.generation)return;stop();video.removeAttribute('src');updateControl();});
 const toggle=make('button','demo-play','▶');toggle.type='button';toggle.setAttribute('aria-label',en?'Play video':'تشغيل الفيديو');toggle.addEventListener('click',()=>{if(!state.video)return;if(!state.video.paused){state.paused=true;stop();updateControl()}else{state.manual=true;state.paused=false;play()}});
 const expand=make('button','demo-expand','⤢');expand.type='button';expand.setAttribute('aria-label',en?'Enlarge video':'تكبير الفيديو');expand.addEventListener('click',()=>{state.manual=true;state.paused=false;play();const v=state.video;if(v?.requestFullscreen)v.requestFullscreen().catch(()=>{});else if(v?.webkitEnterFullscreen)v.webkitEnterFullscreen();});
 media.replaceChildren(video,toggle,expand);media.classList.remove('demo-changing');g.requestAnimationFrame?.(()=>media.classList.add('demo-changing'));
 const brand=make('div','demo-brand');brand.append(logo(entry.item),make('span','',entry.label));
 const head=make('h2','demo-title',en?entry.en:entry.ar);
 const source=make('a','demo-source',en?'Source':'المصدر');source.setAttribute('aria-label',en?'Publisher demonstration source; plan details may differ':'مصدر العرض من الناشر؛ تفاصيل الباقة قد تختلف');source.href=entry.source;source.target='_blank';source.rel='noopener noreferrer';
 const cta=make('button','demo-cta',en?'View subscription':'عرض الاشتراك');cta.type='button';cta.addEventListener('click',()=>state.options.open(entry.item.id));
 const row=make('div','demo-action');row.append(cta,source);
 info.replaceChildren(brand,head,row);
 state.root.querySelectorAll('.demo-tab').forEach(t=>t.setAttribute('aria-current',String(t.dataset.key===key)));
 updateControl();play();
}
function render(root,services,options){
 if(!root)return;bind();state.options=options;state.root=root;root.classList.add('compact-showcase');
 const items=options.ready?choose(services||[]):[];
 const sig=JSON.stringify([options.en,options.ready,options.loading,items.map(x=>[x.key,x.item.id,x.item.name,x.item.logo_url])]);
 if(sig===state.signature)return;state.signature=sig;
 const previous=state.key;state.items=items;state.key=null;stop(true);
 const holder=root.querySelector('.world-list');if(!holder)return;
 state.observer?.disconnect();state.visible=false;
 if(!items.length){holder.replaceChildren(make('p','demo-empty',options.loading?(options.en?'Loading subscriptions…':'جاري تحميل الاشتراكات…'):(options.en?'Browse the catalogue below.':'تصفح الخدمات المتاحة بالأسفل.')));return}
 const panel=make('div','demo-panel'),info=make('div','demo-info'),media=make('div','demo-player');
 panel.append(info,media);
 const tabs=make('nav','demo-tabs');tabs.setAttribute('aria-label',options.en?'Product demonstrations':'عروض الخدمات');
 items.forEach(x=>{const b=make('button','demo-tab');b.type='button';b.dataset.key=x.key;b.setAttribute('aria-current','false');b.append(logo(x.item),make('span','',x.label));b.addEventListener('click',()=>select(x.key,true));tabs.append(b)});
 const next=make('button','demo-next',options.en?'Next ›':'التالي ‹');next.type='button';next.addEventListener('click',()=>{const i=items.findIndex(x=>x.key===state.key);select(items[(i+1)%items.length].key,true)});tabs.append(next);
 panel.append(tabs);holder.replaceChildren(panel);
 // Only one visible clip is loaded; scrolling away or hiding the page pauses decoding.
 if('IntersectionObserver' in g){state.observer=new g.IntersectionObserver(entries=>{for(const e of entries)if(e.target===panel){state.visible=e.isIntersecting&&e.intersectionRatio>=.35;if(state.visible)play();else stop();updateControl()}},{threshold:[0,.35,.7]});state.observer.observe(panel);}
 else state.visible=true;
 select(items.some(x=>x.key===previous)?previous:items[0].key);
}
function setPaused(value){state.paused=!!value;state.manual=false;if(value)stop();else play();updateControl()}
g.CompactShowcase={render,setPaused,choose,_state:()=>({key:state.key,visible:state.visible,paused:state.paused,loaded:!!state.video?.hasAttribute('src')})};
})(window);
