/* Local, procedural spherical lighting. No external models, new media permissions, or audio routing changes. */
(() => {
 'use strict';
 const dialog=document.getElementById('ssNoraDialog'),button=document.getElementById('ssNoraOrbControl'),canvas=document.getElementById('ssNoraOrbCanvas'),talk=document.getElementById('ssNoraTalk');
 if(!dialog||!button||!canvas||!talk)return;
 const reduce=matchMedia('(prefers-reduced-motion: reduce)');
 let gl=null,program=null,uniforms=null,frame=0,last=0,start=performance.now(),voiceLevel=0,pulse=0,px=0,py=0,tx=0,ty=0;
 let input=null;
 const states={idle:0,listening:1,thinking:2,speaking:3,happy:4,concerned:5,error:5};
 // The sphere is analytically ray-intersected; the normal, rim and refracted bands are calculated in the fragment program.
 const vert='attribute vec2 p;void main(){gl_Position=vec4(p,0.0,1.0);}';
 const frag=`
 precision mediump float;
 uniform vec2 resolution;
 uniform vec2 tilt;
 uniform float time;
 uniform float state;
 uniform float level;
 uniform float pulse;
 float band(float x,float width){return exp(-pow(x/width,2.0));}
 vec3 rotY(vec3 v,float a){return vec3(v.x*cos(a)+v.z*sin(a),v.y,-v.x*sin(a)+v.z*cos(a));}
 vec3 rotX(vec3 v,float a){return vec3(v.x,v.y*cos(a)-v.z*sin(a),v.y*sin(a)+v.z*cos(a));}
 void main(){
   vec2 p=(2.0*gl_FragCoord.xy-resolution)/min(resolution.x,resolution.y);
   float active=step(0.5,state),speaking=step(2.5,state)*(1.0-step(3.5,state)),listening=step(.5,state)*(1.0-step(1.5,state));
   float breathe=sin(time*(.8+active*1.6))*.012;
   float radius=.70+breathe+level*.045+pulse*.04;
   float angle=atan(p.y,p.x);
   radius+=.010*sin(angle*3.0+time*(.30+active*.25))+.006*sin(angle*5.0-time*.38);
   float r=length(p),q=r/radius;
   vec3 sky=vec3(.018,.14,.34);
   float halo=exp(-pow(max(0.0,r-radius)*5.8,2.0))*.13*step(radius,r);
   float bloom=exp(-length(p-vec2(.31,.21))*3.6)*.19;
   if(q>1.0){
     float outside=halo+bloom*(1.0+level*.7);
     gl_FragColor=vec4(sky*1.35,outside*.85);return;
   }
   float z=sqrt(max(0.0,1.0-q*q));
   vec3 n=vec3(p/radius,z);
   vec3 v=rotX(rotY(n,tilt.x+.16*sin(time*.36)),tilt.y+.12*cos(time*.31));
   float roll=.23*sin(time*.33)+.10*state;
   v.xy=mat2(cos(roll),-sin(roll),sin(roll),cos(roll))*v.xy;
   float shade=max(0.0,dot(v,normalize(vec3(-.35,.65,.60))));
   vec3 color=mix(vec3(.002,.008,.027),vec3(.022,.083,.24),pow(shade,2.5));
   float flow=v.y+.38*sin(v.x*2.7+v.z*1.8+time*(.33+active*.28))-.045;
   float veil=band(flow,.16),edge=band(flow-.09,.018);
   float flow2=v.x+.31*sin(v.y*3.5-v.z*1.6-time*.25)+.22;
   float arc=band(flow2,.027)*smoothstep(-.46,.42,v.y);
   float ribbonMask=smoothstep(-.64,.55,v.x+.23*v.z);
   color+=vec3(.016,.13,.39)*veil*.8+vec3(.16,.52,.98)*edge*ribbonMask*.90;
   color+=vec3(.08,.31,.72)*arc*.42;
   float rim=pow(1.0-z,4.5);
   float rimLight=.28+.72*max(0.0,dot(n.xy,normalize(vec2(.8,.6))));
   color+=vec3(.15,.4,.9)*rim*(.6+rimLight*.9);
   float gleam=pow(max(0.0,dot(reflect(-normalize(vec3(.62,.65,.42)),n),vec3(0,0,1))),24.0);
   color+=vec3(.47,.75,1.0)*gleam*.52;
   float shining=band(1.0-q,.027)*smoothstep(.06,.80,p.x)*(.65+level*.4);
   color+=vec3(.72,.88,1.)*shining*1.28;
   color*=1.0+speaking*level*.64+listening*.18+pulse*.3;
   gl_FragColor=vec4(clamp(color,0.,1.),1.);
 }`;
 function shader(type,source){const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error('orb shader');return s;}
 function init(){
  try{gl=canvas.getContext('webgl',{alpha:true,premultipliedAlpha:false,antialias:true,preserveDrawingBuffer:false});if(!gl)return false;
   program=gl.createProgram();const vs=shader(gl.VERTEX_SHADER,vert),fs=shader(gl.FRAGMENT_SHADER,frag);gl.attachShader(program,vs);gl.attachShader(program,fs);gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error('orb program');gl.useProgram(program);gl.deleteShader(vs);gl.deleteShader(fs);
   const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,-1,1,1,-1,1,1]),gl.STATIC_DRAW);const a=gl.getAttribLocation(program,'p');gl.enableVertexAttribArray(a);gl.vertexAttribPointer(a,2,gl.FLOAT,false,0,0);
   uniforms=Object.fromEntries(['resolution','tilt','time','state','level','pulse'].map(k=>[k,gl.getUniformLocation(program,k)]));button.dataset.engine='webgl';return true;
  }catch(_){gl=null;program=null;button.dataset.engine='svg';return false;}
 }
 function releaseInput(){if(input){try{input.source.disconnect();input.analyser.disconnect()}catch(_){}input=null;}}
 function inputLevel(){
  // Read the EXISTING recorder stream only; never request microphone access or create/resume an audio context.
  if(dialog.dataset.state!=='listening'){releaseInput();return 0;}
  try{const rec=typeof _AI_MEDIA_REC==='undefined'?null:_AI_MEDIA_REC;const ctx=typeof _AI_AUDIO_CTX==='undefined'?null:_AI_AUDIO_CTX;
    if(!rec||rec.state!=='recording'||!rec.stream||!ctx||ctx.state!=='running'){releaseInput();return 0;}
    if(input?.stream!==rec.stream){releaseInput();const source=ctx.createMediaStreamSource(rec.stream),analyser=ctx.createAnalyser();analyser.fftSize=256;source.connect(analyser);input={stream:rec.stream,source,analyser,samples:new Float32Array(256)};}
    input.analyser.getFloatTimeDomainData(input.samples);let s=0;for(const x of input.samples)s+=x*x;return Math.min(1,Math.sqrt(s/input.samples.length)*5);
  }catch(_){releaseInput();return 0;}
 }
 window.ssNoraOrbLevel=value=>{voiceLevel=Math.max(0,Math.min(1,Number(value)||0));};
 function draw(ts){if(!gl||!program)return;
   if(!dialog.open||dialog.classList.contains('ss-nora-minimized')||document.hidden||!button.getClientRects().length){releaseInput();return;}
   const box=button.getBoundingClientRect();const size=Math.max(96,Math.min(360,Math.round(box.width*Math.min(1.6,devicePixelRatio||1))));
   if(canvas.width!==size||canvas.height!==size){canvas.width=size;canvas.height=size;}
   gl.viewport(0,0,canvas.width,canvas.height);px+=(tx-px)*.12;py+=(ty-py)*.12;pulse*=.91;
   const state=states[dialog.dataset.state]||0;if(state!==1)releaseInput();const level=state===1?inputLevel():state===3?voiceLevel:0;
   gl.uniform2f(uniforms.resolution,canvas.width,canvas.height);gl.uniform2f(uniforms.tilt,reduce.matches?0:px,reduce.matches?0:py);gl.uniform1f(uniforms.time,reduce.matches?0:(ts-start)/1000);
   gl.uniform1f(uniforms.state,state);gl.uniform1f(uniforms.level,reduce.matches?0:level);gl.uniform1f(uniforms.pulse,reduce.matches?0:pulse);gl.drawArrays(gl.TRIANGLES,0,6);
 }
 function stop(){if(frame)cancelAnimationFrame(frame);frame=0;releaseInput();}
 function tick(ts){frame=0;if(!dialog.open||dialog.classList.contains('ss-nora-minimized')||document.hidden){releaseInput();return;}if(ts-last>=32){draw(ts);last=ts;}if(!reduce.matches)frame=requestAnimationFrame(tick);}
 function refresh(){button.setAttribute('aria-pressed',talk.getAttribute('aria-pressed')||'false');if(!dialog.open||dialog.classList.contains('ss-nora-minimized')||document.hidden){stop();return;}
  if(!gl&&button.dataset.engine!=='svg')init();if(!gl)return;
  draw(performance.now());if(!reduce.matches&&!frame)frame=requestAnimationFrame(tick);else if(reduce.matches&&frame){cancelAnimationFrame(frame);frame=0;}
 }
 button.addEventListener('pointermove',e=>{const r=button.getBoundingClientRect();tx=(e.clientX-r.left-r.width/2)/r.width*.9;ty=-(e.clientY-r.top-r.height/2)/r.height*.9;if(reduce.matches)refresh();});
 button.addEventListener('pointerleave',()=>{tx=ty=0;});
 button.addEventListener('pointerdown',()=>{pulse=1;});
 button.addEventListener('webglcontextlost',e=>{e.preventDefault();stop();gl=null;button.dataset.engine='svg';});
 canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();stop();gl=null;button.dataset.engine='svg';});
 canvas.addEventListener('webglcontextrestored',()=>{delete button.dataset.engine;refresh();});
 new MutationObserver(refresh).observe(dialog,{attributes:true,attributeFilter:['open','class','data-state']});
 new MutationObserver(refresh).observe(talk,{attributes:true,attributeFilter:['aria-pressed']});
 const messages=document.getElementById('aiDrwMsgs');
 function transcript(){const has=Boolean(messages?.querySelector('.ai-msg'));if(dialog.hasAttribute('data-has-messages')===has)return;dialog.toggleAttribute('data-has-messages',has);refresh();}
 if(messages)new MutationObserver(transcript).observe(messages,{childList:true,subtree:true});
 document.addEventListener('visibilitychange',refresh);reduce.addEventListener?.('change',refresh);dialog.addEventListener('close',stop);transcript();
})();
