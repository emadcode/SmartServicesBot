/* Subscription Library: arrange existing real product cards by their catalogue category.
  Presentation only: existing product, cart, wishlist, compare and payment handlers remain authoritative. */
(function(g){
'use strict';
const d=g.document;
const el=(tag,cls,txt)=>{const node=d.createElement(tag);if(cls)node.className=cls;if(txt!=null)node.textContent=txt;return node};
const label=(x,translate)=>String(translate(x)).replace(/^[\u2600-\u27BF\u{1F300}-\u{1FAFF}\s]+/u,'');
function setHeading(category,en,translate){
 const heading=d.getElementById('shelfPageHeading');if(!heading)return;
 heading.textContent=category==='ALL'?(en?'Popular Services on SmartServices':'الخدمات الشائعة على SmartServices'):label(category,translate);
}
function syncDemoState(){const demo=d.getElementById('shelfDemo'),button=d.getElementById('shelfDemoButton');if(demo&&button)button.setAttribute('aria-expanded',String(demo.open));}
function setReady(ready){const demo=d.getElementById('shelfDemo'),button=d.getElementById('shelfDemoButton'),hero=d.getElementById('aiStudioHero');const available=ready&&hero?.style.display!=='none';if(demo){demo.hidden=!available;if(!available)demo.open=false;}if(button)button.hidden=!available;syncDemoState();}
function toggleDemo(){const demo=d.getElementById('shelfDemo');if(!demo||demo.hidden)return;demo.open=!demo.open;syncDemoState();if(demo.open)demo.scrollIntoView({block:'nearest',behavior:g.matchMedia?.('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});}
function arrange(grid,services,opts){
 if(!grid)return;
 const cards=Array.from(grid.querySelectorAll('.p-card[data-service-id]'));
 const byId=new Map(services.map(s=>[String(s.id),s]));
 // Reuse the DOM nodes, including their event handlers and accessible controls.
 for(const card of cards){
  const body=card.querySelector('.p-body'),meta=card.querySelector('.p-meta'),title=card.querySelector('.p-title');
  if(body&&meta&&title&&meta.parentNode!==body)title.after(meta);
 }
 grid.classList.toggle('shelf-grouped',!!opts.grouped);
 if(!opts.grouped)return;
 const groups=new Map();
 for(const card of cards){
  const item=byId.get(card.dataset.serviceId);if(!item)continue;
  const category=String(item.cat_label||'خدمات رقمية');
  if(!groups.has(category))groups.set(category,[]);
  groups.get(category).push(card);
 }
 if(!groups.size)return;
 const fragment=d.createDocumentFragment();let n=0;
 for(const [category,entries] of groups){
  const section=el('section','shelf-group'),head=el('header','shelf-group-header'),copy=el('div','shelf-group-copy');
  const title=el('h2','',label(category,opts.label));title.id='shelfGroupTitle'+(++n);title.dir='auto';
  section.setAttribute('aria-labelledby',title.id);
  const count=el('span','shelf-count',entries.length+' '+(opts.en?'subscriptions':'اشتراك'));copy.append(title,count);
  const button=el('button','shelf-category-link',opts.en?'Browse category':'عرض القسم');button.type='button';button.addEventListener('click',()=>opts.select(category));head.append(copy,button);
  const tray=el('div','shelf-items');for(const card of entries)tray.append(card);section.append(head,tray);fragment.append(section);
 }
 grid.replaceChildren(fragment);
}
g.SubscriptionLibrary={arrange,setHeading,setReady,toggleDemo,syncDemoState};
})(window);