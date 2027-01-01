/* Original ChatGPT example clips only, silent and visibility-gated. */
(function(g){
'use strict';const d=g.document;
const CLIPS=[['chatgpt-writing',/chatgpt|شات/i,'الكتابة والتخطيط','Writing & planning'],['chatgpt-coding',/chatgpt|شات/i,'البرمجة والتحليل','Coding & analysis']];
let video=null,observer=null,visible=false,paused=false,suspended=false,manual=false,button=null,source=null,bound=false,english=false,generation=0;
function clipsFor(item){if(!item||item.video_show_details===false)return [];return CLIPS.filter(x=>x[1].test(String(item.name||''))).map(x=>x[0])}
function clipFor(item){return clipsFor(item)[0]||null}
function titleFor(key,en){const c=CLIPS.find(x=>x[0]===key);return c?(en?c[3]:c[2]):''}
const reduced=()=>g.matchMedia?.('(prefers-reduced-motion: reduce)').matches===true;
const saver=()=>!!g.navigator?.connection?.saveData||/^(slow-2g|2g)$/.test(g.navigator?.connection?.effectiveType||'');
function overlayOpen(){return d.body.classList.contains('cart-open')||d.getElementById('videoPlayerModalOverlay')?.classList.contains('open')}
function eligible(){return video&&video.isConnected&&visible&&!d.hidden&&!suspended&&!overlayOpen()&&!paused&&((!reduced()&&!saver())||manual)}
function update(){if(button){const running=video&&!video.paused&&!video.ended;button.textContent=running?(english?'Pause video':'إيقاف الفيديو'):(english?'Play video':'تشغيل الفيديو');button.setAttribute('aria-pressed',String(!!running));}}
function play(){if(!eligible())return;const v=video;if(v.dataset.failed)return;if(!v.hasAttribute('src')){v.src='/assets/original-demos/'+v.dataset.clip+(v.canPlayType('video/webm; codecs="vp9"')?'.webm':'.mp4');v.load();}const result=v.play();result?.catch?.(()=>update());}
function pause(){video?.pause();update();}
function setSuspended(value){suspended=!!value;if(suspended)pause();else play();}
function stop(){generation++;observer?.disconnect();observer=null;visible=false;paused=false;manual=false;if(video){video.pause();video.removeAttribute('src');try{video.load()}catch{}video=null;}button?.remove();button=null;source=null;}
function bind(){if(bound)return;bound=true;d.addEventListener('visibilitychange',()=>d.hidden?pause():play());g.addEventListener('pagehide',pause);g.addEventListener('pageshow',play);g.matchMedia?.('(prefers-reduced-motion: reduce)').addEventListener?.('change',()=>{manual=false;if(reduced())pause();else play()});}
function mount(stage,key,opts){
 const clip=CLIPS.find(x=>x[0]===key);if(!stage||!clip)return false;stop();bind();english=!!opts.en;source=opts.source;const gen=generation;
 const v=d.createElement('video');v.className='pdp-motion-video';v.dataset.clip=key;v.poster='/assets/original-demos/'+key+'.webp';v.width=960;v.height=540;v.preload='none';v.autoplay=true;v.muted=true;v.defaultMuted=true;v.setAttribute('muted','');v.setAttribute('playsinline','');v.playsInline=true;v.loop=true;v.setAttribute('aria-label',english?'Original illustrative ChatGPT example, not a live session':'عرض توضيحي أصلي لـChatGPT، وليس محادثة حية');video=v;stage.replaceChildren(v);
 if(source){source.replaceChildren();const label=d.createElement('span');label.textContent=(english?'Original illustrative video · ':'فيديو توضيحي أصلي • ')+titleFor(key,english);source.append(label);button=d.createElement('button');button.type='button';button.className='pdp-media-toggle';button.addEventListener('click',()=>{if(!video)return;if(!video.paused){paused=true;pause()}else{paused=false;manual=true;play();update()}});source.append(button)}
 v.addEventListener('play',update);v.addEventListener('pause',update);v.addEventListener('ended',update);v.addEventListener('error',()=>{if(gen!==generation)return;v.pause();v.removeAttribute('src');v.dataset.failed='true';if(button){button.disabled=true;button.textContent=english?'Video unavailable':'الفيديو غير متاح';}});
 suspended=overlayOpen();update();
 if('IntersectionObserver' in g){observer=new g.IntersectionObserver(entries=>{for(const e of entries)if(e.target===stage){visible=e.isIntersecting&&e.intersectionRatio>=.25;if(visible)play();else pause()}},{threshold:[0,.25,.65]});observer.observe(stage)}else{visible=true;play()}
 return true;
}
g.ProductDetailMedia={clipFor,clipsFor,titleFor,mount,stop,setSuspended,state:()=>({key:video?.dataset.clip,loaded:!!video?.hasAttribute('src'),visible,suspended})};
})(window);