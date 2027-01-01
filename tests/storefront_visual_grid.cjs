// Real layout regression in an isolated local fixture (no production browser or writes).
const fs=require('node:fs'),assert=require('node:assert/strict');
const {chromium}=require('playwright');
const origin='http://127.0.0.1:8877';
const fixture=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const sizes=[320,360,390,430,768,1024,1366];
(async()=>{
 const browser=await chromium.launch({headless:true});
 let checks=0;
 try{
  for(const width of sizes)for(const lang of ['ar','en'])for(const mode of ['dark','light']){
   const context=await browser.newContext({viewport:{width,height:844},reducedMotion:'reduce'});
   await context.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
   const page=await context.newPage();const forbidden=[];page.on('request',req=>{if(/\/assets\/(?:service-reference|service-demos|service-art)\//.test(req.url()))forbidden.push(req.url());});
   await page.addInitScript(({lang,mode})=>{
    localStorage.setItem('ss_lang',lang);localStorage.setItem('ss_user_mode',mode);
    // An old saved list from the replaced design must not override the new default.
    localStorage.setItem('ss_library_view','list');
   },{lang,mode});
   await page.goto(origin+'/?mode='+mode,{waitUntil:'domcontentloaded'});
   await page.waitForFunction(n=>document.querySelectorAll('#servicesGrid .p-card[data-service-id]').length===n,fixture.services.length,{timeout:45000});
   await page.evaluate(()=>document.fonts.ready);
   const palette=await page.evaluate(()=>{
     const style=e=>getComputedStyle(e),body=style(document.body),info=document.querySelector('.motion-deck .gallery-info'),header=document.querySelector('.navbar'),selected=document.querySelector('.story-step[aria-current=true]');
     const lum=s=>{const rgb=s.match(/[\d.]+/g).slice(0,3).map(n=>Number(n)/255).map(n=>n<=.04045?n/12.92:Math.pow((n+.055)/1.055,2.4));return .2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2]};
     const contrast=(a,b)=>(Math.max(lum(a),lum(b))+.05)/(Math.min(lum(a),lum(b))+.05);
     return {background:body.getPropertyValue('--bg').trim().toUpperCase(),surface:body.getPropertyValue('--surface').trim().toUpperCase(),accent:body.getPropertyValue('--accent-2').trim().toUpperCase(),bodyBg:body.backgroundColor,headerBg:style(header).backgroundColor,infoBg:style(info).backgroundColor,infoContrast:contrast(style(info.querySelector('h3')).color,style(info).backgroundColor),selectedContrast:contrast(style(selected).color,style(selected.closest('.story-timeline')).backgroundColor)};
   });
   const target=mode==='dark'?{bg:'#11151C',surface:'#1B222D',accent:'#87AEF7',body:'rgb(17, 21, 28)',header:'rgb(17, 21, 28)',info:'rgb(27, 34, 45)'}:{bg:'#F5F7FA',surface:'#FFFFFF',accent:'#285AAB',body:'rgb(245, 247, 250)',header:'rgb(255, 255, 255)',info:'rgb(255, 255, 255)'};
   assert(palette.background===target.bg&&palette.surface===target.surface&&palette.accent===target.accent&&palette.bodyBg===target.body&&palette.headerBg===target.header&&palette.infoBg===target.info&&palette.infoContrast>=4.5&&palette.selectedContrast>=4.5,'Graphite/Cobalt '+width+' '+lang+' '+mode+' '+JSON.stringify(palette));
   // Motion Deck geometry: actual 16:9 active stage, below-stage persistent
   // chapters, independent product details and no extra autoplay videos.
   const deck=await page.evaluate(()=>{
     const panel=document.querySelector('.motion-deck'),stage=panel?.querySelector('.deck-stage'),
       screen=stage?.querySelector('.gallery-screen'),info=panel?.querySelector('.gallery-info'),
       rail=panel?.querySelector('.story-track'),tabs=[...(rail?.querySelectorAll('.story-step')||[])];
     if(!screen||!info||!rail)return null;
     const rect=e=>e.getBoundingClientRect(),a=rect(screen),b=rect(info),c=rect(rail),heading=rect(stage.querySelector('.world-top'));
     return {count:panel.querySelectorAll('.gallery-cell').length,ratio:a.width/a.height,
       videos:panel.querySelectorAll('video').length,selected:tabs.filter(t=>t.getAttribute('aria-current')==='true').length,
       targets:tabs.every(t=>rect(t).width>=44&&rect(t).height>=44),overlap:Math.min(a.right,b.right)-Math.max(a.left,b.left)>2&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>2,
       railBelow:c.top>=rect(stage).bottom-2&&b.top>=rect(panel.querySelector('.story-timeline')).bottom-2,clip:panel.scrollWidth-panel.clientWidth,heroCopy:innerWidth<=760?heading.bottom<=a.top+2:Math.min(heading.right,a.right)-Math.max(heading.left,a.left)<=2,
       chapters:tabs.length,navHeight:rect(panel.querySelector('.story-timeline')).height,navOverflow:rail.scrollWidth-rail.clientWidth,segments:rail.querySelectorAll('.story-segment').length,activeProgress:rail.querySelectorAll('.gallery-progress').length,oldNav:panel.querySelectorAll('.deck-navigation,.deck-player-controls').length,toggle:rect(panel.querySelector('#worldMotionPause')) .height};
   });
   assert(deck&&deck.count===1&&deck.videos<=1&&Math.abs(deck.ratio-16/9)<.05&&deck.selected===1&&deck.targets&&!deck.overlap&&deck.railBelow&&deck.heroCopy&&deck.clip<=2&&deck.chapters>1&&deck.navHeight<=140&&deck.navOverflow<=2&&deck.segments===deck.chapters&&deck.activeProgress===1&&deck.oldNav===0&&deck.toggle>=44, 'Motion Deck geometry '+width+' '+lang+' '+mode+' '+JSON.stringify(deck));
   if(width===390&&lang==='ar'&&mode==='dark'){
     const chapter=page.locator('.motion-deck .story-step').nth(1);
     await chapter.click();
     assert.equal(await chapter.getAttribute('aria-current'),'true');assert.equal(await page.locator('.story-step.is-complete').count(),1);assert.equal(await page.locator('.story-current-name').textContent(),await chapter.locator('.story-name').textContent());
     assert.equal(await page.locator('.motion-deck .gallery-cell').count(),1);
     assert.equal(await page.locator('.motion-deck video[src]').count(),0);
   }
   // Every catalogue card displays its existing, owner-store product poster by default.
   const imageAudit=await page.evaluate(async()=>{
    const cards=[...document.querySelectorAll('#servicesGrid .p-card[data-service-id]')];
    const results=await Promise.all(cards.map(async card=>{
     const photo=card.querySelector('.service-original-poster:not([hidden])');if(!photo)return {id:card.dataset.serviceId,error:'no original store poster'};
     photo.loading='eager';try{await photo.decode()}catch{return {id:card.dataset.serviceId,error:'image failed'};}
     return {id:card.dataset.serviceId,loaded:photo.naturalWidth>0&&photo.naturalHeight>0,policy:getComputedStyle(photo).objectFit,src:photo.getAttribute('src')};
    }));
    return results.filter(x=>!x.loaded||x.policy!=='contain'||!x.src?.includes('/api/poster/'));
   });
   assert.deepEqual(imageAudit,[],width+' '+lang+' '+mode+' service image audit '+JSON.stringify(imageAudit.slice(0,5)));
   await page.waitForFunction(n=>document.querySelectorAll('#servicesGrid .p-card .service-motion-art.functional-illustration[hidden]').length===n,fixture.services.length);
   const inspect=()=>page.evaluate(()=>{
    const grid=document.getElementById('servicesGrid'),bad=[],tol=2;
    const rect=e=>e.getBoundingClientRect();
    const overlap=(a,b)=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>tol&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>tol;
    const within=(child,parent)=>child.left>=parent.left-tol&&child.right<=parent.right+tol&&child.top>=parent.top-tol&&child.bottom<=parent.bottom+tol;
    const cards=[...grid.querySelectorAll('.p-card[data-service-id]')];
    for(const card of cards){
     const id=card.dataset.serviceId,box=rect(card),parts=['.p-visual','.p-body','.p-foot'].map(sel=>rect(card.querySelector(sel)));
     if(!parts.every(p=>within(p,box)))bad.push(id+': section outside card');
     for(let a=0;a<parts.length;a++)for(let b=a+1;b<parts.length;b++)if(overlap(parts[a],parts[b]))bad.push(id+': overlapping sections');
     const media=rect(card.querySelector('.p-media'));if(Math.abs(media.width/media.height-16/9)>.07)bad.push(id+': media ratio');
     const art=card.querySelector('.service-motion-art.functional-illustration'),brand=art?.querySelector('.service-brand-mark');
     if(!art||!brand||!art.querySelector('svg')||!art.hidden||!card.querySelector('.service-original-poster:not([hidden])'))bad.push(id+': original poster or illustrative toggle missing');
     const btns=[...card.querySelectorAll('.p-btns button,.p-btns select,.p-more summary')].map(rect);
     if(!btns.every(p=>p.width>=43.5&&p.height>=43.5&&within(p,box)))bad.push(id+': touch target outside card');
     for(let a=0;a<btns.length;a++)for(let b=a+1;b<btns.length;b++)if(overlap(btns[a],btns[b]))bad.push(id+': overlapping controls');
     const price=rect(card.querySelector('.p-price-row'));if(!within(price,box)||btns.some(b=>overlap(price,b)))bad.push(id+': price overlap');
    }
    const groups=[...grid.querySelectorAll('.shelf-items')];
    const columns=groups.map(g=>getComputedStyle(g).gridTemplateColumns.split(' ').length);
    const sizes=groups.map(g=>{const cs=[...g.children].map(rect);return cs.length?Math.max(...cs.map(r=>r.height))-Math.min(...cs.map(r=>r.height)):0});
    return {bad,columns,sizes,count:cards.length,gridMode:!grid.classList.contains('list-view'),
     dir:document.documentElement.dir,overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth,grid.scrollWidth-grid.clientWidth)};
   });
   // Category navigation uses semantic local graphics rather than random vendor logos.
   const categoryAudit=await page.evaluate(()=>{
     const grid=document.getElementById('visualCatsGrid'),buttons=[...grid.querySelectorAll('button.cat-card')];
     return {count:buttons.length,all:buttons.every(b=>b.querySelector('.cat-art-svg')&&!b.querySelector('.cat-brand-mark')&&b.getBoundingClientRect().height>=44),pages:document.documentElement.scrollWidth-innerWidth,active:buttons.filter(b=>b.getAttribute('aria-pressed')==='true').length};
   });
   assert(categoryAudit.count>1&&categoryAudit.all&&categoryAudit.active===1&&categoryAudit.pages<=2,'semantic category rail');
   if(width<=760){
     const compact=await page.evaluate(()=>{
       const rail=document.getElementById('visualCatsGrid'),chips=[...rail.querySelectorAll('.cat-card')],r=e=>e.getBoundingClientRect();
       const cart=document.querySelector('.nav-actions .btn-cart'),dock=document.querySelector('.mobile-dock'),filter=document.querySelector('.catalog-filter-disclosure summary'),search=document.querySelector('#srvSearchInput');
       return {chips:chips.every(e=>r(e).height>=43.5&&r(e).height<=48&&getComputedStyle(e).flexDirection==='row'),
         selected:chips.filter(e=>e.getAttribute('aria-pressed')==='true').length,
         rail:r(rail).height,cart:r(cart).width,cartHeight:r(cart).height,dockWidth:r(dock).width,dockLeft:r(dock).left,
         filter:r(filter).height,search:r(search).width,filterWidth:r(filter).width};
     });
     assert(compact.chips&&compact.selected===1&&compact.rail<=56&&compact.cart>=43.5&&compact.cart<=48&&compact.cartHeight>=43.5&&Math.abs(compact.dockWidth-width)<=2&&Math.abs(compact.dockLeft)<=2&&compact.filter>=43.5&&compact.filter<=48&&compact.search>compact.filterWidth,'compact mobile controls '+width+' '+lang+' '+mode+' '+JSON.stringify(compact));
   }
   if(width===390&&lang==='ar'&&mode==='dark'){
     const expand=page.locator('.market-category-expand');
     await expand.click();assert.equal(await expand.getAttribute('aria-expanded'),'true');assert.equal(await page.locator('#visualCatsGrid').evaluate(e=>getComputedStyle(e).display),'grid');
     await expand.click();assert.equal(await expand.getAttribute('aria-expanded'),'false');assert.equal(await page.locator('#visualCatsGrid').evaluate(e=>getComputedStyle(e).display),'flex');
   }
   const standard=await inspect();
   const label=width+' '+lang+' '+mode;
   assert.equal(standard.count,fixture.services.length,label);
   assert.equal(standard.gridMode,true,label+' old list must migrate to default visual grid');
   assert.equal(standard.dir,lang==='ar'?'rtl':'ltr',label);
   assert.deepEqual(standard.bad,[],label+' '+JSON.stringify(standard.bad.slice(0,5)));
   assert(standard.overflow<=2,label+' overflow '+standard.overflow);
   const expected=width<=760?1:width<=900?2:width<=1199?3:4;
   assert(standard.columns.length>0&&standard.columns.every(n=>n===expected),label+' columns '+standard.columns);
   assert(standard.sizes.every(n=>n<=2),label+' unequal card heights '+standard.sizes);
   // Product artwork and controls are intact; test accessible menu on the actual first card.
   const card=page.locator('#servicesGrid .p-card').first();
   assert(await card.locator('.deck-card-qty').count()===1,label+' quantity selector');
   assert(await card.locator('.deck-product-logo').count()===1,label+' product logo');
   const actions=await page.evaluate(()=>{
     const controls=[...document.querySelectorAll('#servicesGrid .p-card .p-cart-add:not(:disabled)')];
     const luminance=(s)=>{const rgb=s.match(/[\d.]+/g).slice(0,3).map(n=>Number(n)/255).map(n=>n<=.04045?n/12.92:Math.pow((n+.055)/1.055,2.4));return .2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2];};
     const ratios=controls.map(b=>{const s=getComputedStyle(b),a=luminance(s.color),c=luminance(s.backgroundColor);return (Math.max(a,c)+.05)/(Math.min(a,c)+.05)});
     const wrappers=[...document.querySelectorAll('#servicesGrid .ss-buy-group')];
     return {min:Math.min(...ratios),enabled:ratios.length,groups:wrappers.length,valid:wrappers.every(w=>w.querySelector('.deck-card-qty')&&w.querySelector('.p-cart-add svg.ss-cart-icon')&&w.getBoundingClientRect().width>=88)};
   });
   assert(actions.enabled>0&&actions.min>=4.5&&actions.groups===fixture.services.length&&actions.valid,label+' button contrast & structure '+JSON.stringify(actions));
   await card.locator('.p-more summary').click();
   assert(await card.locator('.p-tools').isVisible(),label+' actions');
   const menu=await card.locator('.p-tools').boundingBox(),cb=await card.boundingBox();
   assert(menu.x>=cb.x-2&&menu.x+menu.width<=cb.x+cb.width+2,label+' menu overflow');
   if(width===390&&lang==='ar'&&mode==='dark'){
     await card.locator('.service-image-toggle').click();
     assert(await card.locator('.service-motion-art').isVisible());
     assert.equal(await card.locator('.service-original-poster').isVisible(),false);
     await card.locator('.service-image-toggle').click();
     assert(await card.locator('.service-original-poster').isVisible());
   }
   await card.locator('.p-more summary').click();
   // Exercise the actual quantity and cart controls in the isolated fixture.
   if(width===390&&lang==='ar'&&mode==='dark'){
     const sellable=page.locator('#servicesGrid .p-card').filter({has:page.locator('.deck-card-qty option[value="2"]')}).first();
     await sellable.locator('.deck-card-qty').selectOption('2');
     await sellable.locator('.p-cart-add').click();
     assert.equal(await page.locator('#cartCountBadge').textContent(),'2');
     await page.locator('.nav-actions .btn-cart').click();
     assert(await page.locator('#cartDrawerOverlay.open').isVisible());
     assert.equal(await page.locator('#cartDrawerCount').textContent(),'2');
     await page.locator('.cart-remove-btn').first().click();
     assert.equal(await page.locator('#cartCountBadge').textContent(),'0');
     await page.locator('#cartDrawerClose').click();
     assert.equal(await page.locator('#cartDrawerOverlay.open').count(),0);
   }
   if(width<=760){
     const compactActions=await page.evaluate(()=>{
       const cards=[...document.querySelectorAll('#servicesGrid .p-card')];const r=e=>e.getBoundingClientRect();
       return cards.every(c=>{
         const buy=c.querySelector('.ss-buy-group'),add=c.querySelector('.p-cart-add'),qty=c.querySelector('.deck-card-qty'),detail=c.querySelector('.ss-detail-action'),more=c.querySelector('.p-more summary'),a=r(add),b=r(buy),q=r(qty),dd=r(detail),mm=r(more);
         return b.width<=119&&b.height<=47&&a.width>=43.5&&a.width<=74&&a.height>=43.5&&a.height<=45&&q.width>=43.5&&q.height>=43.5&&q.height<=45&&dd.width>=43.5&&dd.width<=73&&dd.height>=43.5&&dd.height<=45&&mm.width>=43.5&&mm.height>=43.5&&getComputedStyle(add.querySelector('.ss-mobile-add')).display!=='none'&&getComputedStyle(add.querySelector('.p-cart-label')).display==='none';
       });
     });
     assert(compactActions,label+' compact mobile product actions');
   }
   // Test list toggle on mobile/desktop once per layout, using the visible controls.
   if((width===360||width===1366)&&lang==='ar'&&mode==='dark'){
    await page.locator('.catalog-filter-disclosure summary').click();
    await page.locator('#viewListBtn').click();
    const list=await inspect();assert.equal(list.gridMode,false);assert.deepEqual(list.bad,[],label+' list '+list.bad.join(','));
    await page.locator('#viewGridBtn').click();assert.equal((await inspect()).gridMode,true);
   }
   // Open an actual product from the scrolled catalogue, not just a static HTML mock.
   const detailLink=width===390&&lang==='ar'&&mode==='dark'?page.locator('#servicesGrid .p-card').filter({hasText:/ChatGPT|شات/i}).first().locator('.ss-detail-action'):page.locator('#servicesGrid .p-card .ss-detail-action').first();
   await detailLink.click();
   await page.waitForFunction(()=>document.body.classList.contains('pdp-open')&&document.getElementById('pdpTitle')?.getBoundingClientRect().top>=document.querySelector('.navbar').getBoundingClientRect().bottom-2,null,{timeout:10000});
   const detail=await page.evaluate(()=>{
     const r=e=>e.getBoundingClientRect(),p=document.getElementById('productDetailPage'),bar=p.querySelector('.media-switch-bar'),stage=r(p.querySelector('.media-stage')),pr=r(p.querySelector('.pdp-mobile-purchase')),title=r(p.querySelector('#pdpTitle')),nav=r(document.querySelector('.navbar')),spec=p.querySelector('.pdp-spec-tabs');
     const controls=[...bar.querySelectorAll('button')],bounds=r(bar);
     return {title: title.top>=nav.bottom-2,ratio:stage.width/stage.height,overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth,p.scrollWidth-p.clientWidth),buttons:controls.every(b=>{const a=r(b);return a.width>=43.5&&a.height>=43.5&&a.left>=bounds.left-2&&a.right<=bounds.right+2}),active:controls.filter(b=>b.getAttribute('aria-pressed')==='true').length,barOverflow:bar.scrollWidth-bar.clientWidth,specOverflow:spec.scrollWidth-spec.clientWidth,sticky:Math.abs(pr.bottom-innerHeight)<=2&&pr.width>=innerWidth-2};
   });
   assert(detail.title&&Math.abs(detail.ratio-16/9)<.06&&detail.overflow<=2&&detail.buttons&&detail.active===1&&detail.barOverflow<=2,label+' PDP geometry '+JSON.stringify(detail));
   if(width<=760)assert(detail.sticky&&detail.specOverflow<=2,label+' mobile PDP footer/tabs '+JSON.stringify(detail));
   if(width===390&&lang==='ar'&&mode==='dark'){const clips=page.locator('.pdp-thumb[data-media-kind="clip"]');assert.equal(await clips.count(),2);await page.locator('.pdp-thumb[data-clip-key="chatgpt-coding"]').click();assert.equal(await page.locator('#srvMediaStage video').getAttribute('data-clip'),'chatgpt-coding');assert.equal(await page.locator('#srvMediaStage video').getAttribute('src'),null);}
   await page.locator('#srvTabImgBtn').click();assert.equal(await page.locator('#srvTabImgBtn').getAttribute('aria-pressed'),'true');assert.equal(await page.locator('#srvMediaStage>img').count(),1);
   if(width===390&&lang==='ar'&&mode==='dark'){await page.locator('#pdpTab_warranty').click();assert.equal(await page.locator('#pdpTab_warranty').getAttribute('aria-selected'),'true');assert(await page.locator('#pdpSpecPane_warranty').isVisible());}
   assert.deepEqual(forbidden,[],label+' no downloaded publisher media');
   await context.close();checks++;
   console.log('Visual Grid geometry:',label,'PASS',standard.count+' cards');
  }
 } finally {await browser.close();}
 console.log('Visual Grid isolated fixture:',checks+' responsive RTL/LTR theme cases; all catalogue products, card sizing, original store media framing, original motion toggles, price/control placement, 44px targets, Graphite/Cobalt day/night contrast, compact category chips/header/dock, grouped checkout controls, product menus and actual PDP navigation/media geometry.');
})().catch(e=>{console.error(e);process.exitCode=1});
