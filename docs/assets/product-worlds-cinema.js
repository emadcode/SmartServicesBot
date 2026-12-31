/* Cinema collection shortcuts: real catalogue categories, never synthetic prices or statistics. */
(function(g){
'use strict';
const d=g.document;
let signature='';
const create=(tag,cls,txt)=>{const element=d.createElement(tag);if(cls)element.className=cls;if(txt!=null)element.textContent=txt;return element};
function render(services,opts){
 const section=d.getElementById('cinemaCollections'),grid=d.getElementById('cinemaCollectionGrid');
 if(!section||!grid||!g.ProductWorlds)return;
 const groups=opts.ready?g.ProductWorlds.group(services):[];
 const seen=new Set(),items=[];
 for(const group of groups){
  if(group.key==='other')continue;
  const candidate=group.items.find(s=>s.cat_label&&!seen.has(s.cat_label));
  if(!candidate)continue;
  const category=candidate.cat_label;seen.add(category);
  const matching=group.items.filter(s=>s.cat_label===category);
  const sample=matching.find(s=>g.ProductWorlds.publisherReferenceFor(s))||candidate;
  const key=g.ProductWorlds.publisherReferenceFor(sample)?g.ProductWorlds.photoFor(sample):null;
  items.push({category,label:String(opts.label(category)).replace(/^[\u2600-\u27BF\u{1F300}-\u{1FAFF}\s]+/u,''),key,world:group.key,count:services.filter(s=>s.cat_label===category).length});
 }
 const nextSig=JSON.stringify([opts.en,items]);if(nextSig===signature)return;signature=nextSig;
 grid.replaceChildren();section.hidden=!items.length;
 for(const item of items){
  const button=create('button','cinema-collection');button.type='button';button.dataset.category=item.category;
  const image=create('img','cinema-collection-image');image.alt='';image.width=320;image.height=180;image.loading='lazy';image.decoding='async';image.src=item.key?'/assets/service-reference/'+item.key+'.webp':'/assets/product-worlds/'+item.world+'.webp';
  image.addEventListener('error',()=>{image.src='/assets/product-worlds/'+item.world+'.webp'},{once:true});
  const copy=create('span','cinema-collection-copy');copy.append(create('strong','',item.label),create('small','',item.count+' '+(opts.en?'subscriptions':'اشتراك')));
  button.append(image,copy);button.addEventListener('click',()=>opts.select(item.category));grid.append(button);
 }
}
g.CinemaCollections={render};
})(window);
