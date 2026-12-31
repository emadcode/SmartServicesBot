/* Detail page media: existing publisher clips only, silent and visibility-gated. */
(function(g){
'use strict';const d=g.document;
const CLIPS=[
['chatgpt',/chatgpt|شات/i,'https://openai.com/index/introducing-canvas/'],
['canva',/canva|كانفا/i,'https://www.canva.com/newsroom/news/creative-operating-system/'],
['zoom',/\bzoom\b|زووم/i,'https://www.zoom.com/en/']
];
let video=null,observer=null,visible=false,paused=false,suspended=false,manual=false,button=null,source=null,bound=false,english=false,generation=0;
function clipFor(item){if(!item||item.video_show_details===false)return null;return CLIPS.find(x=>x[1].test(String(item.name||'')))?.[0]||null}
const reduced=()=>g.matchMedia?.('(prefers-reduced-motion: reduce)').matches===true;
const saver=()=>!!g.navigator?.connection?.saveData||/^(slow-2g|2g)$/.test(g.navigator?.connection?.effectiveType||'');
function overlayOpen(){return d.body.classList.contains('cart-open')||d.getElementById('videoPlayerModalOverlay')?.classList.contains('open')}
function eligible(){return video&&video.isConnected&&visible&&!d.hidden&&!suspended&&!overlayOpen()&&!paused&&((!reduced()&&!saver())||manual)}
function update(){if(button){const running=video&&!video.paused&&!video.ended;button.textContent=running?(english?'Pause video':'إيقاف الفيديو'):(english?'Play video':'تشغيل الفيديو');button.setAttribute('aria-pressed',String(!!running));}}
function play(){if(!eligible())return;const v=video;if(v.dataset.failed)return;if(!v.hasAttribute('src')){v.src='/assets/service-demos/'+v.dataset.clip+(v.canPlayType('video/webm; codecs="vp9"')?'.webm':'.mp4');v.load();}const result=v.play();result?.catch?.(()=>update());}
function pause(){video?.pause();update();}
function setSuspended(value){suspended=!!value;if(suspended)pause();else play();}
function stop(){generation++;observer?.disconnect();observer=null;visible=false;paused=false;manual=false;if(video){video.pause();video.removeAttribute('src');try{video.load()}catch{}video=null;}button?.remove();button=null;source=null;}
function bind(){if(bound)return;bound=true;d.addEventListener('visibilitychange',()=>d.hidden?pause():play());g.addEventListener('pagehide',pause);g.addEventListener('pageshow',play);g.matchMedia?.('(prefers-reduced-motion: reduce)').addEventListener?.('change',()=>{manual=false;if(reduced())pause();else play()});}
function mount(stage,key,opts){
 const clip=CLIPS.find(x=>x[0]===key);if(!stage||!clip)return false;stop();bind();english=!!opts.en;source=opts.source;const gen=generation;
 const v=d.createElement('video');v.className='pdp-motion-video';v.dataset.clip=key;v.poster='/assets/service-demos/'+key+'.webp';v.width=672;v.height=378;v.preload='none';v.autoplay=true;v.muted=true;v.defaultMuted=true;v.setAttribute('muted','');v.setAttribute('playsinline','');v.playsInline=true;v.loop=true;v.setAttribute('aria-label',english?'Silent publisher product demonstration':'عرض توضيحي صامت من الناشر');video=v;stage.replaceChildren(v);
 if(source){source.replaceChildren();const link=d.createElement('a');link.href=clip[2];link.target='_blank';link.rel='noopener noreferrer';link.textContent=english?'Publisher demo — plan details may differ':'عرض من الناشر • تفاصيل الباقة قد تختلف';source.append(link);button=d.createElement('button');button.type='button';button.className='pdp-media-toggle';button.addEventListener('click',()=>{if(!video)return;if(!video.paused){paused=true;pause()}else{paused=false;manual=true;play();update()}});source.append(button)}
 v.addEventListener('play',update);v.addEventListener('pause',update);v.addEventListener('ended',update);v.addEventListener('error',()=>{if(gen!==generation)return;v.pause();v.removeAttribute('src');v.dataset.failed='true';if(button){button.disabled=true;button.textContent=english?'Video unavailable':'الفيديو غير متاح';}});
 suspended=overlayOpen();update();
 if('IntersectionObserver' in g){observer=new g.IntersectionObserver(entries=>{for(const e of entries)if(e.target===stage){visible=e.isIntersecting&&e.intersectionRatio>=.25;if(visible)play();else pause()}},{threshold:[0,.25,.65]});observer.observe(stage)}else{visible=true;play()}
 return true;
}
g.ProductDetailMedia={clipFor,mount,stop,setSuspended,state:()=>({key:video?.dataset.clip,loaded:!!video?.hasAttribute('src'),visible,suspended})};
})(window);