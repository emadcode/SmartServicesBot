// Offline presentation-unit regression. No browser, microphone, credentials or requests.
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
class Element{
 constructor(id){this.id=id;this.dataset={};this.attrs={};this.textContent='';this.children=[];this.listeners={};this.style={setProperty:(n,v)=>{this[n]=v}};this.classList={contains:()=>false};}
 setAttribute(k,v){this.attrs[k]=String(v);}
 getAttribute(k){return this.attrs[k]??null;}
 hasAttribute(k){return k in this.attrs;}
 toggleAttribute(k,on){if(on)this.attrs[k]='';else delete this.attrs[k];}
 contains(){return true;}
 querySelector(){return null;}
 querySelectorAll(){return [];}
 addEventListener(k,f){this.listeners[k]=f;}
 getClientRects(){return [];}
}
const elements={};
const el=id=>elements[id]??(elements[id]=new Element(id));
const root=el('root');root.lang='ar';
let dialog=el('ssNoraDialog');dialog.open=false;dialog.dataset.state='idle';
const callbacks=[];const win={innerHeight:844,visualViewport:{height:844,offsetTop:0,addEventListener(){}},addEventListener(){}};
const context=vm.createContext({
 window:win,document:{documentElement:root,getElementById:el,querySelector(){return null;},querySelectorAll(){return[];},addEventListener(){},readyState:'complete',hidden:false,activeElement:el('aiChatInput')},
 navigator:{onLine:true},_AI_MUTED:false,matchMedia:()=>({matches:false,addEventListener(){}}),performance:{now:()=>100},
 MutationObserver:class{constructor(f){callbacks.push(f);}observe(){}},requestAnimationFrame:()=>1,cancelAnimationFrame(){},ssUpdateNoraSuggestions(){},
 console
});
vm.runInContext(fs.readFileSync('docs/assets/nora-orb.js','utf8'),context);
assert.equal(el('ssNoraStateText').textContent,'جاهزة للمحادثة');
dialog.dataset.state='listening';win.ssNoraRefreshPresentation();
assert.equal(el('ssNoraStateText').textContent,'بسمعك دلوقتي');
assert.equal(el('aiMicBtn').getAttribute('aria-pressed'),'true');
dialog.dataset.state='speaking';win.ssNoraRefreshPresentation();
assert.equal(el('ssNoraStateText').textContent,'نورا بتتكلم');
dialog.dataset.state='idle';context._AI_MUTED=true;win.ssNoraRefreshPresentation();
assert.equal(el('ssNoraStateText').textContent,'الصوت مكتوم');
assert.equal(el('aiMuteBtn').getAttribute('aria-pressed'),'true');
context.navigator.onLine=false;win.ssNoraRefreshPresentation();
assert.equal(el('ssNoraStateText').textContent,'الجهاز غير متصل');
context.navigator.onLine=true;context._AI_MUTED=false;dialog.dataset.state='error';win.ssNoraRefreshPresentation();
assert.equal(el('ssNoraStateText').textContent,'تعذر إكمال الطلب');
root.lang='en';callbacks.forEach(f=>f());
assert.equal(dialog.getAttribute('dir'),'ltr');
assert.equal(el('ssNoraStateText').textContent,'Unable to complete request');
el('ssNoraTalk').setAttribute('aria-pressed','true');win.ssNoraRefreshPresentation();
assert.equal(el('ssNoraOrbControl').getAttribute('aria-pressed'),'true');
assert.equal(el('ssNoraOrbControl').getAttribute('aria-label'),'Stop voice conversation');
win.visualViewport.height=460;dialog.listeners.focusin();
assert.equal(dialog['--nora-keyboard-offset'],'384px');
assert.equal(dialog['--nora-viewport-height'],'460px');
assert.equal(dialog.dataset.keyboard,'open');
win.visualViewport.height=844;dialog.listeners.focusin();
assert.equal(dialog['--nora-keyboard-offset'],'0px');
assert.equal(dialog.hasAttribute('data-keyboard'),false);
console.log('PASS: Nora static state, muted/offline distinction, Arabic/English direction, real voice-control state, keyboard viewport sizing');
