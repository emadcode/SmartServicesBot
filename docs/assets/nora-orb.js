/* Nora's presentation layer. No network access or new capture is introduced here.
 * The small matte orb draws actual voice analyser levels and assistant states only.
 */
(() => {
 'use strict';
 const dialog=document.getElementById('ssNoraDialog'),button=document.getElementById('ssNoraOrbControl'),canvas=document.getElementById('ssNoraOrbCanvas'),talk=document.getElementById('ssNoraTalk');
 if(!dialog||!button||!canvas||!talk)return;
 const orbGradient=document.getElementById('noraOrbCore');
 if(orbGradient?.querySelectorAll){const colors=['#b4c9e7','#456fa8','#203d66'];orbGradient.querySelectorAll('stop').forEach((stop,i)=>stop.setAttribute('stop-color',colors[i]||colors[2]));}
 const root=document.documentElement,reduce=matchMedia('(prefers-reduced-motion: reduce)');
 const states={idle:0,listening:1,thinking:2,speaking:3,happy:0,concerned:0,error:4};
 const languages={
  ar:{title:'نورا',dialog:'مساحة محادثة نورا',idle:'جاهزة للمحادثة',listening:'بسمعك دلوقتي',thinking:'براجع المعلومات',speaking:'نورا بتتكلم',happy:'جاهزة للمحادثة',concerned:'جاهزة للمحادثة',error:'تعذر إكمال الطلب',muted:'الصوت مكتوم',offline:'الجهاز غير متصل',message:'اكتب رسالتك لنورا…',listeningPrompt:'بسمعك… اتكلم',start:'ابدأ محادثة صوتية',stop:'أوقف المحادثة الصوتية',mic:'التحدث بالميكروفون',micStop:'إيقاف الميكروفون',send:'إرسال',log:'رسائل نورا',suggestions:'اقتراحات للمحادثة',tools:'أدوات المتجر',voice:'الصوت',options:'المزيد',utility:'أدوات نورا والإعدادات',activity:'نشاط البوت',drag:'تغيير حجم المحادثة',dragTitle:'اسحب أو اضغط لتغيير حجم المحادثة',interrupt:'قاطع الرد وتحدث',loop:'محادثة صوتية مستمرة',greet:'ترحيب تلقائي',wake:'استيقاظ صوتي',mute:'كتم الصوت',unmute:'إلغاء كتم الصوت',lang:'لغة المحادثة',voices:'صوت نورا',speed:'سرعة الصوت',volume:'مستوى الصوت',preview:'جرّب الصوت',check:'فحص أصوات السيرفر',memory:'ذاكرة نورا',repeat:'إعادة آخر رد',stopAudio:'إيقاف الرد الصوتي',providers:'إعدادات مزوّدي الخدمة',clear:'مسح المحادثة',listen:'استماع',copy:'نسخ',copied:'تم النسخ',copyFailed:'تعذر النسخ',toolNames:['الإحصائيات','الطلبات','المدفوعات','العملاء','تخصيص البوت','التحويلات الحقيقية','حالة البوت','الأكثر مبيعًا','تقرير المتجر','حالة النظام','المزودون','الموقع','طلبات الشحن','النسخ الاحتياطي']},
  en:{title:'Nora',dialog:'Nora conversation',idle:'Ready for a question',listening:'Listening',thinking:'Reviewing your request',speaking:'Speaking',happy:'Ready for a question',concerned:'Ready for a question',error:'Unable to complete request',muted:'Voice muted',offline:'Device offline',message:'Message Nora…',listeningPrompt:'Listening… speak now',start:'Start voice conversation',stop:'Stop voice conversation',mic:'Speak with microphone',micStop:'Stop microphone',send:'Send',log:'Nora messages',suggestions:'Suggested questions',tools:'Store tools',voice:'Voice',options:'More',utility:'Nora tools and settings',activity:'Bot activity',drag:'Resize conversation',dragTitle:'Drag or tap to resize',interrupt:'Interrupt and speak',loop:'Continuous voice conversation',greet:'Automatic greeting',wake:'Voice wake-up',mute:'Mute voice',unmute:'Unmute voice',lang:'Conversation language',voices:'Nora voice',speed:'Speech speed',volume:'Voice volume',preview:'Try voice',check:'Check server voices',memory:'Nora memory',repeat:'Repeat last reply',stopAudio:'Stop speaking',providers:'Provider settings',clear:'Clear conversation',listen:'Listen',copy:'Copy',copied:'Copied',copyFailed:'Copy failed',toolNames:['Statistics','Orders','Payments','Customers','Bot customization','Real transfers','Bot health','Top services','Store report','System health','Providers','Website','Top-ups','Backups']}
 };
 const language=()=>root.lang.toLowerCase().startsWith('en')?'en':'ar';
 const words=()=>languages[language()];
 const setText=(el,value)=>{if(el&&el.textContent!==value)el.textContent=value;};
 const attribute=(el,key,value)=>{if(el&&el.getAttribute(key)!==value)el.setAttribute(key,value);};
 function label(el,value){attribute(el,'aria-label',value);attribute(el,'title',value);}
 const byId=id=>document.getElementById(id);
 let prevLang='';
 function localize(force=false){
   const lang=language(),t=words();
   if(!force&&prevLang===lang)return;
   prevLang=lang;attribute(dialog,'dir',lang==='en'?'ltr':'rtl');attribute(dialog,'lang',lang);attribute(dialog,'aria-label',t.dialog);
   setText(dialog.querySelector('.ss-nora-hdr-info h2')||dialog.querySelector('h2'),t.title);
   const fab=byId('ssNoraFab');setText(fab?.querySelector('span'),t.title);label(fab,lang==='en'?'Open Nora':'فتح نورا');
   const drag=byId('ssNoraDragHandle');if(!drag?.hasAttribute('aria-expanded')){label(drag,t.drag);attribute(drag,'title',t.dragTitle);}
   label(byId('ssNoraUtilities'),t.utility);attribute(byId('ssNoraPrompts'),'aria-label',t.suggestions);
   attribute(byId('aiDrwMsgs'),'aria-label',t.log);attribute(byId('aiChatInput'),'aria-label',t.message);
   label(document.querySelector('#aiAssistantDrawer .ai-drw-foot .send'),t.send);label(byId('aiVoiceLang'),t.lang);label(byId('aiGoogleVoice'),t.voices);
   label(byId('aiVoiceSpeed'),t.speed);label(byId('aiVoiceVol'),t.volume);
   setText(byId('ssNoraInterruptBtn'),t.interrupt);setText(byId('noraPreview'),t.preview);setText(byId('noraCheck'),t.check);
   for(const key of ['tools','voice','options'])setText(dialog.querySelector('.ss-nora-quick [data-menu="'+key+'"]'),t[key]);
   for(const el of document.querySelectorAll('[data-nora-copy]'))setText(el,t[el.dataset.noraCopy]);
   document.querySelectorAll('#aiAssistantDrawer .nora-tools-bar button').forEach((el,i)=>setText(el,t.toolNames[i]));
   for(const [selector,key] of [['toggleAiMemoryPanel','memory'],['repeatLastNoorReply','repeat'],['_aiStopAllAudio','stopAudio'],['toggleAiApiConfigPanel','providers'],['clearAiChatHistory','clear']])
      label(document.querySelector('#aiAssistantDrawer .ai-drw-head button[onclick^="'+selector+'"]'),t[key]);
   if(typeof ssUpdateNoraSuggestions==='function')ssUpdateNoraSuggestions();
 }
 function updateConversationPresentation(){
   const t=words(),raw=dialog.dataset.state||'idle',muted=typeof _AI_MUTED!=='undefined'&&_AI_MUTED;
   // Navigator status is only used to say "device offline"; online is NOT a claim that a provider is healthy.
   const actual=navigator.onLine===false?'offline':muted&&['idle','happy','concerned'].includes(raw)?'muted':raw;
   if(dialog.dataset.presentation!==actual)dialog.dataset.presentation=actual;
   setText(byId('ssNoraStateText'),window.__SMARTSERVICE_PREVIEW_FIXTURE__&&actual==='idle'?(language()==='en'?'Voice unavailable':'الصوت غير متاح'):(t[actual]||t.idle));
   const pressed=talk.getAttribute('aria-pressed')==='true';attribute(button,'aria-pressed',String(pressed));label(button,window.__SMARTSERVICE_PREVIEW_FIXTURE__?(language()==='en'?'Voice unavailable':'الصوت غير متاح'):pressed?t.stop:t.start);
   const mic=byId('aiMicBtn');const listening=raw==='listening';attribute(mic,'aria-pressed',String(listening));label(mic,listening?t.micStop:t.mic);
   const inp=byId('aiChatInput');if(inp)inp.placeholder=listening?t.listeningPrompt:t.message;
   const mute=byId('aiMuteBtn');label(mute,muted?t.unmute:t.mute);attribute(mute,'aria-pressed',String(Boolean(muted)));
 }
 window.ssNoraRefreshPresentation=updateConversationPresentation;
 // Resize the non-modal sheet to the visible viewport when a mobile keyboard reduces it.
 function viewport(){
   const v=window.visualViewport;
   if(!v)return;
   const gap=Math.max(0,window.innerHeight-v.height-v.offsetTop);
   dialog.style.setProperty('--nora-keyboard-offset',gap+'px');
   dialog.style.setProperty('--nora-viewport-height',Math.round(v.height)+'px');
   dialog.toggleAttribute('data-keyboard',gap>100&&(dialog.contains(document.activeElement)));
   if(dialog.hasAttribute('data-keyboard'))dialog.dataset.keyboard='open';
 }
 window.visualViewport?.addEventListener('resize',viewport,{passive:true});
 window.visualViewport?.addEventListener('scroll',viewport,{passive:true});
 window.addEventListener('resize',viewport,{passive:true});
 dialog.addEventListener('focusin',viewport);dialog.addEventListener('focusout',()=>requestAnimationFrame(viewport));

 let gl=null,program=null,uniforms=null,frame=0,last=0,start=performance.now(),voiceLevel=0,px=0,py=0,tx=0,ty=0,input=null;
 const vert='attribute vec2 p;void main(){gl_Position=vec4(p,0.0,1.0);}';
 // Low-contrast teal relief, transparent exterior. No halo or additive bloom.
 const frag=`
 precision mediump float;
 uniform vec2 resolution;uniform vec2 tilt;uniform float time;uniform float state;uniform float level;
 float band(float x,float width){return exp(-pow(x/width,2.0));}
 void main(){
   vec2 p=(2.0*gl_FragCoord.xy-resolution)/min(resolution.x,resolution.y);
   float radius=.82+level*.075;float q=length(p)/radius;
   if(q>1.0){gl_FragColor=vec4(0.);return;}
   float z=sqrt(max(0.0,1.0-q*q));vec3 n=vec3(p/radius,z);
   float angle=atan(n.y,n.x)+(state==2.0?time*.9:0.);
   vec2 xy=vec2(cos(angle),sin(angle))*length(n.xy)+tilt*.13;
   float shade=max(0.0,dot(n,normalize(vec3(-.45,.55,.65))));
   vec3 color=mix(vec3(.08,.18,.33),vec3(.48,.64,.85),pow(shade,1.4));
   float flow=xy.y+.28*sin(xy.x*3.4+z*1.0+level*.65);
   color=mix(color,vec3(.80,.88,.97),band(flow-.07,.038)*.76);
   color=mix(color,vec3(.65,.77,.92),band(flow+.16,.028)*.5);
   float edge=1.0-smoothstep(.965,1.0,q);
   gl_FragColor=vec4(clamp(color,0.,1.),edge);
 }`;
 function shader(type,source){const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error('orb shader');return s;}
 function init(){
  try{gl=canvas.getContext('webgl',{alpha:true,premultipliedAlpha:false,antialias:true,preserveDrawingBuffer:false});if(!gl)return false;
   program=gl.createProgram();const vs=shader(gl.VERTEX_SHADER,vert),fs=shader(gl.FRAGMENT_SHADER,frag);gl.attachShader(program,vs);gl.attachShader(program,fs);gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error('orb program');gl.useProgram(program);gl.deleteShader(vs);gl.deleteShader(fs);
   const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,-1,1,1,-1,1,1]),gl.STATIC_DRAW);const a=gl.getAttribLocation(program,'p');gl.enableVertexAttribArray(a);gl.vertexAttribPointer(a,2,gl.FLOAT,false,0,0);
   uniforms=Object.fromEntries(['resolution','tilt','time','state','level'].map(k=>[k,gl.getUniformLocation(program,k)]));button.dataset.engine='webgl';return true;
  }catch(_){gl=null;program=null;button.dataset.engine='svg';return false;}
 }
 function releaseInput(){if(input){try{input.source.disconnect();input.analyser.disconnect()}catch(_){}input=null;}}
 function inputLevel(){
  // Existing recorder and context only. Browser speech recognition may not expose a signal.
  if(dialog.dataset.state!=='listening'){releaseInput();return 0;}
  try{const rec=typeof _AI_MEDIA_REC==='undefined'?null:_AI_MEDIA_REC;const ctx=typeof _AI_AUDIO_CTX==='undefined'?null:_AI_AUDIO_CTX;
    if(!rec||rec.state!=='recording'||!rec.stream||!ctx||ctx.state!=='running'){releaseInput();return 0;}
    if(input?.stream!==rec.stream){releaseInput();const source=ctx.createMediaStreamSource(rec.stream),analyser=ctx.createAnalyser();analyser.fftSize=256;source.connect(analyser);input={stream:rec.stream,source,analyser,samples:new Float32Array(256)};}
    input.analyser.getFloatTimeDomainData(input.samples);let s=0;for(const x of input.samples)s+=x*x;return Math.min(1,Math.sqrt(s/input.samples.length)*5);
  }catch(_){releaseInput();return 0;}
 }
 window.ssNoraOrbLevel=value=>{voiceLevel=Math.max(0,Math.min(1,Number(value)||0));};
 function draw(ts){
   if(!dialog.open||dialog.classList.contains('ss-nora-minimized')||document.hidden||!button.getClientRects().length){releaseInput();return;}
   const state=states[dialog.dataset.state]||0;if(state!==1)releaseInput();
   const measured=state===1?inputLevel():state===3?voiceLevel:0;
   const level=reduce.matches?0:measured;
   button.style.setProperty('--nora-level',level.toFixed(3));
   if(!gl||!program)return;
   const box=button.getBoundingClientRect(),size=Math.max(48,Math.min(96,Math.round(box.width*Math.min(2,devicePixelRatio||1))));
   if(canvas.width!==size||canvas.height!==size){canvas.width=size;canvas.height=size;}
   gl.viewport(0,0,canvas.width,canvas.height);px+=(tx-px)*.18;py+=(ty-py)*.18;
   gl.uniform2f(uniforms.resolution,canvas.width,canvas.height);gl.uniform2f(uniforms.tilt,reduce.matches?0:px,reduce.matches?0:py);
   gl.uniform1f(uniforms.time,reduce.matches?0:(ts-start)/1000);gl.uniform1f(uniforms.state,state);gl.uniform1f(uniforms.level,level);gl.drawArrays(gl.TRIANGLES,0,6);
 }
 function stop(){if(frame)cancelAnimationFrame(frame);frame=0;releaseInput();}
 function needsFrames(){return !reduce.matches&&dialog.open&&!dialog.classList.contains('ss-nora-minimized')&&!document.hidden&&( ['listening','thinking','speaking'].includes(dialog.dataset.state)||Math.abs(tx-px)+Math.abs(ty-py)>.005);}
 function tick(ts){frame=0;if(!dialog.open||dialog.classList.contains('ss-nora-minimized')||document.hidden){releaseInput();return;}if(ts-last>=32){draw(ts);last=ts;}if(needsFrames())frame=requestAnimationFrame(tick);}
 function refresh(){
   updateConversationPresentation();
   if(!dialog.open||dialog.classList.contains('ss-nora-minimized')||document.hidden){stop();return;}
   if(!gl&&button.dataset.engine!=='svg')init();
   draw(performance.now());
   if(needsFrames()&&!frame)frame=requestAnimationFrame(tick);
   else if(!needsFrames()&&frame){cancelAnimationFrame(frame);frame=0;}
 }
 button.addEventListener('pointermove',e=>{const r=button.getBoundingClientRect();tx=(e.clientX-r.left-r.width/2)/Math.max(1,r.width);ty=-(e.clientY-r.top-r.height/2)/Math.max(1,r.height);refresh();});
 button.addEventListener('pointerleave',()=>{tx=ty=0;refresh();});
 canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();stop();gl=null;button.dataset.engine='svg';refresh();});
 canvas.addEventListener('webglcontextrestored',()=>{delete button.dataset.engine;refresh();});
 new MutationObserver(()=>{localize();refresh();viewport();}).observe(dialog,{attributes:true,attributeFilter:['open','class','data-state']});
 new MutationObserver(refresh).observe(talk,{attributes:true,attributeFilter:['aria-pressed']});
 new MutationObserver(()=>{localize();refresh();}).observe(root,{attributes:true,attributeFilter:['lang','dir','data-theme']});
 const messages=byId('aiDrwMsgs');
 function transcript(){const has=Boolean(messages?.querySelector('.ai-msg'));dialog.toggleAttribute('data-has-messages',has);}
 if(messages)new MutationObserver(transcript).observe(messages,{childList:true,subtree:true});
 document.addEventListener('visibilitychange',refresh);window.addEventListener('online',refresh);window.addEventListener('offline',refresh);
 reduce.addEventListener?.('change',refresh);dialog.addEventListener('close',stop);
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',()=>{localize(true);refresh();viewport();},{once:true});else{localize(true);refresh();viewport();}
 transcript();
})();
