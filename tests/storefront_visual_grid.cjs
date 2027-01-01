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
   const page=await context.newPage();
   await page.addInitScript(({lang,mode})=>{
    localStorage.setItem('ss_lang',lang);localStorage.setItem('ss_user_mode',mode);
    // An old saved list from the replaced design must not override the new default.
    localStorage.setItem('ss_library_view','list');
   },{lang,mode});
   await page.goto(origin+'/?mode='+mode,{waitUntil:'domcontentloaded'});
   await page.waitForFunction(n=>document.querySelectorAll('#servicesGrid .p-card[data-service-id]').length===n,fixture.services.length,{timeout:45000});
   await page.evaluate(()=>document.fonts.ready);
   // Motion Deck geometry: actual 16:9 active stage, below-stage persistent
   // chapters, independent product details and no extra autoplay videos.
   const deck=await page.evaluate(()=>{
     const panel=document.querySelector('.motion-deck'),stage=panel?.querySelector('.deck-stage'),
       screen=stage?.querySelector('.gallery-screen'),info=panel?.querySelector('.gallery-info'),
       rail=panel?.querySelector('.deck-chapters'),tabs=[...(rail?.querySelectorAll('.gallery-tab')||[])];
     if(!screen||!info||!rail)return null;
     const rect=e=>e.getBoundingClientRect(),a=rect(screen),b=rect(info),c=rect(rail),heading=rect(stage.querySelector('.world-top'));
     return {count:panel.querySelectorAll('.gallery-cell').length,ratio:a.width/a.height,
       videos:panel.querySelectorAll('video').length,selected:tabs.filter(t=>t.getAttribute('aria-current')==='true').length,
       targets:tabs.every(t=>rect(t).width>=44&&rect(t).height>=44),overlap:Math.min(a.right,b.right)-Math.max(a.left,b.left)>2&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>2,
       railBelow:c.top>=rect(stage).bottom-2&&b.top>=rect(panel.querySelector('.deck-navigation')).bottom-2,clip:panel.scrollWidth-panel.clientWidth,heroCopy:innerWidth<=760?heading.bottom<=a.top+2:Math.min(heading.right,a.right)-Math.max(heading.left,a.left)<=2,
       chapters:tabs.length};
   });
   assert(deck&&deck.count===1&&deck.videos<=1&&Math.abs(deck.ratio-16/9)<.05&&deck.selected===1&&deck.targets&&!deck.overlap&&deck.railBelow&&deck.heroCopy&&deck.clip<=2&&deck.chapters>1, 'Motion Deck geometry '+width+' '+lang+' '+mode+' '+JSON.stringify(deck));
   if(width===390&&lang==='ar'&&mode==='dark'){
     const chapter=page.locator('.motion-deck .gallery-tab').nth(1);
     await chapter.click();
     assert.equal(await chapter.getAttribute('aria-current'),'true');
     assert.equal(await page.locator('.motion-deck .gallery-cell').count(),1);
     assert.equal(await page.locator('.motion-deck video[src]').count(),0);
   }
   // Every current catalogue card must display a real, locally stored publisher reference.
   const imageAudit=await page.evaluate(async()=>{
    const cards=[...document.querySelectorAll('#servicesGrid .p-card[data-service-id]')];
    const results=await Promise.all(cards.map(async card=>{
     const photo=card.querySelector('.service-photo');if(!photo)return {id:card.dataset.serviceId,error:'no publisher image'};
     photo.loading='eager';try{await photo.decode()}catch{return {id:card.dataset.serviceId,error:'image failed'};}
     return {id:card.dataset.serviceId,loaded:photo.naturalWidth===768&&photo.naturalHeight===432,policy:getComputedStyle(photo).objectFit,src:photo.getAttribute('src')};
    }));
    return results.filter(x=>!x.loaded||x.policy!=='contain'||!x.src?.startsWith('/assets/service-reference/frames/'));
   });
   assert.deepEqual(imageAudit,[],width+' '+lang+' '+mode+' service image audit '+JSON.stringify(imageAudit.slice(0,5)));
   await page.waitForFunction(n=>document.querySelectorAll('#servicesGrid .p-card .service-motion-art.reference-ready').length===n,fixture.services.length);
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
     const art=card.querySelector('.service-motion-art.reference-ready'),brand=art?.querySelector('.service-brand-mark');
     if(art&&brand){
      const a=rect(art),b=rect(brand),title=rect(card.querySelector('.p-title'));
      // Both directions use the same physical corner: the baked brand label
      // sits in the middle of the frame (not in its upper-left corner).
      if(!within(b,a)||b.width<11||b.height<11||b.width>24.5||b.height>24.5||
        Math.abs(b.left-a.left-3)>2||Math.abs(b.top-a.top-3)>2||
        b.bottom>a.top+a.height*.4||overlap(b,title))bad.push(id+': misplaced brand corner');
     }else bad.push(id+': missing publisher brand mark');
     const btns=[...card.querySelectorAll('.p-btns button,.p-more summary')].map(rect);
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
   await card.locator('.p-more summary').click();
   assert(await card.locator('.p-tools').isVisible(),label+' actions');
   const menu=await card.locator('.p-tools').boundingBox(),cb=await card.boundingBox();
   assert(menu.x>=cb.x-2&&menu.x+menu.width<=cb.x+cb.width+2,label+' menu overflow');
   await card.locator('.p-more summary').click();
   // Test list toggle on mobile/desktop once per layout, using the visible controls.
   if((width===360||width===1366)&&lang==='ar'&&mode==='dark'){
    await page.locator('.catalog-filter-disclosure summary').click();
    await page.locator('#viewListBtn').click();
    const list=await inspect();assert.equal(list.gridMode,false);assert.deepEqual(list.bad,[],label+' list '+list.bad.join(','));
    await page.locator('#viewGridBtn').click();assert.equal((await inspect()).gridMode,true);
   }
   await context.close();checks++;
   console.log('Visual Grid geometry:',label,'PASS',standard.count+' cards');
  }
 } finally {await browser.close();}
 console.log('Visual Grid isolated fixture:',checks+' responsive RTL/LTR theme cases; all catalogue products, card sizing, media framing, corner logo placement, price/control placement, 44px targets and product menus.');
})().catch(e=>{console.error(e);process.exitCode=1});
