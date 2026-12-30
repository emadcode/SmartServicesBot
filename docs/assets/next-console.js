/* SmartService NEXT — independent presentation layer.
   Adapters consume the existing authenticated projection and delegate existing
   admin actions. No financial API, storage, or authorization changes. */
(() => {
  'use strict';
  const $=id=>document.getElementById(id), root=document.documentElement, app=$('adminWrap');
  const legacy=$('ssV3Overview'), board=$('paOpsBoard'), ordersPage=$('tab-orders');
  const M=window.SSFinanceModel, D=window.SSLiveViewData;
  if(!app||!legacy||!board||!M||$('nextWorkspace'))return;
  const en=()=>root.lang==='en', t=(ar,eng)=>en()?eng:ar;
  const node=(tag,cls='',txt)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(txt!==undefined)e.textContent=txt;return e;};
  const lbl=(tag,cls,ar,eng)=>{const e=node(tag,cls,t(ar,eng));e.dataset.nxAr=ar;e.dataset.nxEn=eng;return e;};
  const assign=(e,props)=>{for(const [k,v] of Object.entries(props))e.setAttribute(k,v);return e;};
  const safe=v=>v===undefined||v===null||v===''?'—':String(v).slice(0,180);
  const displayDigits=value=>String(value??'').replace(/[٠-٩۰-۹]/g,c=>String(c.charCodeAt(0)%16)).replace(/٬/g,',').replace(/٫/g,'.');
  const stat=v=>displayDigits(M.formatNumber(v,en(),0));
  const money=v=>displayDigits(M.formatMoney(v,en()));
  const svg=(name)=>{
    const ns='http://www.w3.org/2000/svg',e=document.createElementNS(ns,'svg');
    assign(e,{viewBox:'0 0 24 24','aria-hidden':'true',fill:'none',stroke:'currentColor','stroke-width':'1.7','stroke-linecap':'round','stroke-linejoin':'round'});
    const paths={
      home:'M3 10 12 3l9 7v10H3zM9 20v-7h6v7',orders:'M5 4h14v16H5zM8 8h8M8 12h8M8 16h5',
      money:'M3 6h18v12H3zM3 10h18m-5 5h2',users:'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4 21v-2a8 8 0 0 1 16 0v2',
      store:'M3 9 5 4h14l2 5M4 9v11h16V9M8 20v-7h8v7',chart:'M4 20V4m0 16h16M8 15l4-4 3 2 5-7',
      settings:'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M19 5l-2 2M7 17l-2 2',
      menu:'M4 6h16M4 12h16M4 18h16',arrow:'M7 17 17 7M7 7h10v10',refresh:'M20 10a8 8 0 1 0-2 8M20 4v6h-6',
      nora:'M5 14v-4m5 8V6m5 13V5m4 10V9',check:'M5 12l4 4L19 6',clock:'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20ZM12 6v6l4 2',
      globe:'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20ZM2 12h20M12 2c5 5 5 15 0 20M12 2c-5 5-5 15 0 20',
      download:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',close:'M6 6l12 12M18 6 6 18'
    };
    const p=document.createElementNS(ns,'path');p.setAttribute('d',paths[name]||paths.menu);e.append(p);return e;
  };
  const action=(ar,eng,icon,cb,cls='nx-btn')=>{const b=node('button',cls);b.type='button';if(icon)b.append(svg(icon));b.append(lbl('span','',ar,eng));b.addEventListener('click',cb);return b;};
  const nav=route=>{
    window.ssV3Navigate?.(route);
    // Reports already lives inside the overview's financial view. Make that
    // view visible when selecting the labelled navigation item.
    if(route==='reports')$('wbNavFinancial')?.click();
    else if(route==='master')$('wbNavOperations')?.click();
  };
  const sidebar=$('ssV3Sidebar'),desktop=matchMedia('(min-width:1025px)');
  const mobileMenu=$('wsMobileNav')?.querySelector('[data-ws-route="more"]');
  if(mobileMenu){
    const label=mobileMenu.querySelector('span');
    if(label){label.dataset.wsAr='القائمة';label.dataset.wsEn='Menu';label.textContent=t('القائمة','Menu');}
    mobileMenu.setAttribute('aria-controls',sidebar.id);mobileMenu.setAttribute('aria-expanded','false');
    mobileMenu.setAttribute('aria-label',t('القائمة','Menu'));
    // The original mobile drawer also closes through its backdrop, Escape or
    // route selection. Reflect its existing modal state rather than guessing.
    new MutationObserver(()=>mobileMenu.setAttribute('aria-expanded',String(!desktop.matches&&sidebar.getAttribute('aria-modal')==='true')))
      .observe(sidebar,{attributes:true,attributeFilter:['aria-modal']});
  }
  const rail=node('nav','nx-rail');rail.id='nextRail';
  rail.setAttribute('aria-label',t('قائمة الإدارة','Admin menu'));
  const railHeader=node('header','nx-rail-header');
  const logo=node('button','nx-brand');logo.type='button';logo.setAttribute('aria-label','SmartService');logo.onclick=()=>nav('master');
  const img=assign(node('img'),{src:'./brand_logo.svg',alt:'',width:'32',height:'32'});
  logo.append(img,node('span','nx-brand-copy','SmartService'));railHeader.append(logo);
  const collapse=action('طي شريط القوائم','Collapse menu','menu',()=>setCompact(!app.classList.contains('nx-menu-compact')),'nx-rail-collapse');
  collapse.id='nextMenuToggle';collapse.setAttribute('aria-controls','nextMenuGroups');railHeader.append(collapse);rail.append(railHeader);
  const filter=node('input','nx-route-search');
  assign(filter,{type:'search',autocomplete:'off',id:'nxRouteSearch'});
  rail.append(filter);
  const railScroll=node('div','nx-rail-scroll');railScroll.id='nextMenuGroups';rail.append(railScroll);
  const quick=node('section','nx-nav-quick');quick.setAttribute('aria-labelledby','nextQuickLabel');
  const quickHeading=lbl('h2','nx-nav-heading','الوصول السريع','Quick access');quickHeading.id='nextQuickLabel';quick.append(quickHeading);
  const pinned=[
    ['master','نظرة عامة','Overview'],['orders','الطلبات','Orders'],['users','العملاء','Customers'],
    ['deposits','طلبات الشحن','Top ups'],['prices','المنتجات والخدمات','Products & services'],
    ['extapi','استيراد الخدمات','Service imports']
  ];
  const pinnedKeys=new Set(pinned.map(x=>x[0]));
  const sourceButtons=[...sidebar.querySelectorAll('[data-cc-key]')];
  const sourceFor=key=>sourceButtons.find(b=>b.dataset.ccKey===key);
  const railButtons=[],railGroups=[];
  function addRoute(parent,source,ar,eng){
    if(!source)return;
    const key=source.dataset.ccKey,label=source.querySelector('[data-ws-ar][data-ws-en]');
    ar=ar||label?.dataset.wsAr||source.title||key;eng=eng||label?.dataset.wsEn||key;
    const b=action(ar,eng,null,()=>nav(key),'nx-rail-btn');b.dataset.nxRoute=key;
    const sourceIcon=source.querySelector('svg');
    const icon=sourceIcon?sourceIcon.cloneNode(true):svg('menu');
    icon.removeAttribute('id');icon.querySelectorAll('[id]').forEach(e=>e.removeAttribute('id'));icon.setAttribute('aria-hidden','true');
    b.prepend(icon);const heading=source.closest('.cc-nav-group')?.querySelector('summary');
    const keywords=[ar,eng,heading?.dataset.wsAr,heading?.dataset.wsEn].join(' ');
    railButtons.push({b,key,ar,eng,keywords});parent.append(b);
  }
  pinned.forEach(([key,ar,eng])=>addRoute(quick,sourceFor(key),ar,eng));railScroll.append(quick);
  const sections=node('section','nx-nav-sections');const sectionsHeading=lbl('h2','nx-nav-heading','أقسام الإدارة','Workspace sections');
  sectionsHeading.id='nextSectionsLabel';sections.setAttribute('aria-labelledby',sectionsHeading.id);sections.append(sectionsHeading);
  for(const sourceGroup of sidebar.querySelectorAll('.cc-nav-group')){
    const heading=sourceGroup.querySelector('summary');
    const routes=[...sourceGroup.querySelectorAll('[data-cc-key]')].filter(b=>!pinnedKeys.has(b.dataset.ccKey));
    if(!routes.length)continue;
    const details=node('details','nx-nav-group'),summary=node('summary','nx-nav-summary');
    summary.append(lbl('span','',heading?.dataset.wsAr||heading?.textContent||'قسم',heading?.dataset.wsEn||'Section'));
    const chevron=svg('menu');chevron.setAttribute('viewBox','0 0 24 24');chevron.querySelector('path').setAttribute('d','m6 9 6 6 6-6');
    summary.append(chevron);details.append(summary);
    const groupBody=node('div','nx-nav-links');routes.forEach(b=>addRoute(groupBody,b));
    details.append(groupBody);sections.append(details);
    railGroups.push({details,keys:routes.map(b=>b.dataset.ccKey)});
  }
  const emptyRoutes=lbl('p','nx-empty','لا توجد أقسام مطابقة','No matching sections');
  emptyRoutes.setAttribute('role','status');
  emptyRoutes.hidden=true;
  railScroll.append(sections,emptyRoutes);
  const normalizeRoute=s=>s.trim().toLowerCase().replace(/[أإآ]/g,'ا').replace(/[\u064b-\u065fـ]/g,'');
  let expandedBeforeSearch=null;
  function filterRail(){
    const query=normalizeRoute(filter.value);
    if(query&&!expandedBeforeSearch)expandedBeforeSearch=new Set(railGroups.filter(g=>g.details.open));
    for(const {b,keywords} of railButtons)b.hidden=!!query&&!normalizeRoute(keywords).includes(query);
    for(const group of railGroups){
      group.details.hidden=!group.details.querySelector('button:not([hidden])');
      if(query)group.details.open=!group.details.hidden;
      else if(expandedBeforeSearch)group.details.open=expandedBeforeSearch.has(group)||group.keys.includes(lastRailRoute);
    }
    if(!query)expandedBeforeSearch=null;
    quick.hidden=!quick.querySelector('button:not([hidden])');
    sections.hidden=!railGroups.some(g=>!g.details.hidden);
    emptyRoutes.hidden=!quick.hidden||!sections.hidden;
    railScroll.scrollTop=0;
  }
  function resetFilter(){if(filter.value){filter.value='';filterRail();}}
  filter.addEventListener('input',filterRail);
  filter.addEventListener('keydown',event=>{
    if(event.key==='Escape'){event.preventDefault();resetFilter();}
    if(event.key==='Enter'){event.preventDefault();[...railScroll.querySelectorAll('button:not([hidden])')].find(b=>b.getClientRects().length)?.focus();}
  });
  railScroll.addEventListener('click',event=>{if(event.target.closest('[data-nx-route]'))resetFilter();},true);
  const more=action('كل الأقسام','All sections','menu',()=>openNav(),'nx-rail-btn nx-rail-more');
  more.id='nextAllRoutes';more.setAttribute('aria-controls',sidebar.id);more.setAttribute('aria-expanded','false');
  const railFooter=node('footer','nx-rail-footer');railFooter.append(more);rail.append(railFooter);
  app.insertBefore(rail,sidebar);app.classList.add('next-shell');
  function setCompact(compact){
    if(compact)resetFilter();
    app.classList.toggle('nx-menu-compact',compact);
    collapse.setAttribute('aria-expanded',String(!compact));
    const ar=compact?'توسيع شريط القوائم':'طي شريط القوائم',eng=compact?'Expand menu':'Collapse menu';
    const label=collapse.querySelector('span');label.dataset.nxAr=ar;label.dataset.nxEn=eng;label.textContent=t(ar,eng);
    collapse.title=t(ar,eng);collapse.setAttribute('aria-label',collapse.title);
  }
  setCompact(false);
  let drawer=false,focusFrom=null;
  const inertTargets=[$('ssV3Top'),$('wsMainContent'),rail];
  function openNav(){
    if(!desktop.matches){window.ssV3Menu?.(true);return;}
    if(drawer)return;
    focusFrom=document.activeElement;drawer=true;app.classList.remove('neon-collapsed');app.classList.add('nx-nav-open','cc-menu-open');
    sidebar.setAttribute('role','dialog');sidebar.setAttribute('aria-modal','true');more.setAttribute('aria-expanded','true');
    inertTargets.forEach(e=>{if(e)e.inert=true;});$('wsDrawerClose')?.focus();
  }
  function closeNav(){
    if(!drawer)return;drawer=false;app.classList.remove('nx-nav-open','cc-menu-open');
    sidebar.removeAttribute('role');sidebar.removeAttribute('aria-modal');more.setAttribute('aria-expanded','false');
    inertTargets.forEach(e=>{if(e)e.inert=false;});if(focusFrom?.isConnected)focusFrom.focus({preventScroll:true});focusFrom=null;
  }
  $('wsDrawerClose')?.addEventListener('click',closeNav);$('ccBackdrop')?.addEventListener('click',closeNav);
  desktop.addEventListener('change',closeNav);
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&drawer)closeNav();});
  const oldMenu=window.ssV3Menu;window.ssV3Menu=function(open){if(desktop.matches){if(open)openNav();else closeNav();return;}return oldMenu?.(open);};
  function activeRoute(){return app.querySelector('.section.active[id^="tab-"]')?.id.slice(4)||'master';}
  let lastRailRoute=null;
  function updateRail(name=activeRoute()){
    filter.placeholder=t('ابحث في القوائم','Search menus');filter.setAttribute('aria-label',filter.placeholder);
    const active=name==='master'&&board.dataset.wbView==='Financial'?'reports':name;
    const changed=lastRailRoute!==active;lastRailRoute=active;
    for(const {b,key,ar,eng} of railButtons){
      b.title=t(ar,eng);b.setAttribute('aria-label',b.title);
      if(key===active)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');
    }
    for(const group of railGroups){
      const selected=group.keys.includes(active);group.details.classList.toggle('nx-group-active',selected);
      if(selected&&changed)group.details.open=true;
    }
    rail.setAttribute('aria-label',t('قائمة الإدارة','Admin menu'));
    more.title=t('كل الأقسام','All sections');more.setAttribute('aria-label',more.title);
    setCompact(app.classList.contains('nx-menu-compact'));
  }
  const previousSelect=window.ssV3Select;
  window.ssV3Select=function(name){const result=previousSelect?.(name);updateRail(name);return result;};

  // Fresh overview, a sibling of the old visualization. The legacy analytics
  // and verified geography remain accessible via their original view controls.
  const workspace=node('section','nx-workspace');workspace.id='nextWorkspace';
  const head=node('header','nx-welcome'),headline=node('div','nx-headline');
  headline.append(lbl('h1','','لوحة المتجر','Store dashboard'),lbl('p','','تابع المبيعات والشحن والطلبات في مكان واحد.','Sales, top ups and orders in one workspace.'));
  const headActions=node('div','nx-head-actions');
  headActions.append(action('تحديث','Refresh','refresh',()=>window.ssV3Refresh?.(),'nx-icon-button'),action('المتجر','Store','arrow',()=>window.openLiveWebsite?.(),'nx-btn nx-store-action'),action('نورا','Nora','nora',()=>window.toggleAiAssistantDrawer?.(!$('ssNoraDialog')?.open),'nx-btn nx-nora-action'));
  head.append(headline,headActions);workspace.append(head);
  const tabs=node('nav','nx-view-tabs');tabs.setAttribute('aria-label',t('عرض لوحة المتجر','Dashboard views'));
  const tabButtons=[];
  for(const [key,ar,eng] of [['Operations','الرئيسية','Overview'],['Financial','التحليلات المالية','Financial details'],['Geography','الخريطة','Geography']]){
    const b=action(ar,eng,null,()=>$('wbNav'+key)?.click(),'nx-view-button');b.dataset.nxView=key;tabButtons.push(b);tabs.append(b);
  }
  workspace.append(tabs);
  const home=node('div','nx-home');home.id='nextHome';workspace.append(home);
  legacy.before(workspace);
  function mode(){return board.dataset.wbView||'Operations';}
  function updateView(){const key=mode();home.hidden=key!=='Operations';legacy.hidden=key==='Operations';for(const b of tabButtons)b.setAttribute('aria-pressed',String(b.dataset.nxView===key));if(key!=='Operations')legacy.classList.add('nx-legacy-detail');else legacy.classList.remove('nx-legacy-detail');updateRail();}
  new MutationObserver(updateView).observe(board,{attributes:true,attributeFilter:['data-wb-view']});updateView();

  const stats=node('div','nx-metrics');stats.id='nxMetricGrid';
  const defs=[
    ['revenue','قيمة الطلبات','Order value','إجمالي القيمة المسجلة','Total recorded value','finance',true],
    ['orders','الطلبات','Orders','كل الطلبات المسجلة','Total recorded orders','orders',false],
    ['active','العملاء النشطون','Active customers','آخر 30 يومًا','Last 30 days','users',false],
    ['profit','أرباح اليوم','Today’s profit','حسب التكاليف المسجلة','From recorded costs','finance',false]
  ];
  const metricEls={};
  for(const [key,ar,eng,arHint,enHint,route,feature] of defs){
    const b=node('button','nx-metric'+(feature?' nx-feature':''));b.type='button';b.id='nxMetric-'+key;
    const top=node('div','nx-metric-top');top.append(lbl('span','',ar,eng),node('span','nx-arrow'));top.lastElementChild.append(svg('arrow'));
    const val=node('bdi','nx-metric-value','—'), hint=lbl('small','nx-metric-hint',arHint,enHint);metricEls[key]={val,hint};
    b.append(top,val,hint);b.addEventListener('click',()=>nav(route));stats.append(b);
  }
  const plot=node('section','nx-chart nx-panel');plot.id='nxRevenueChart';const ph=node('header','nx-panel-head');
  const chartTitle=node('div');chartTitle.append(lbl('h2','','قيمة الطلبات عبر الوقت','Order value over time'),lbl('p','','المعاملات المسجلة حسب الفترة','Recorded activity by period'));
  const period=node('div','nx-period');period.setAttribute('role','group');
  let range='month',series='revenue';
  for(const [key,ar,eng] of [['week','7 أيام','7d'],['month','30 يوم','30d'],['year','سنة','1y']]){
    const b=action(ar,eng,null,()=>{range=key;window.ssV3Period?.(key);drawChart();},'nx-period-button');b.dataset.nxPeriod=key;period.append(b);
  }
  ph.append(chartTitle,period);plot.append(ph);
  const plotNumbers=node('div','nx-chart-numbers');
  const rangeValue=node('bdi','nx-chart-value','—'), chartSwitch=node('div','nx-chart-switch');
  for(const [key,ar,eng] of [['revenue','القيمة','Value'],['orders','العدد','Count']]){
    const b=action(ar,eng,null,()=>{series=key;drawChart();},'nx-period-button');b.dataset.nxSeries=key;chartSwitch.append(b);
  }
  plotNumbers.append(rangeValue,chartSwitch);plot.append(plotNumbers);
  const chartBody=node('div','nx-plot');chartBody.id='nxChartPlot';
  const chartNote=node('p','nx-note'),chartReading=node('div','nx-chart-reading','—');chartReading.setAttribute('aria-live','polite');
  plot.append(chartBody,chartReading,chartNote);

  const tasks=node('div','nx-task-grid');
  const taskDefs=[['review','طلبات شحن معلّقة','Pending top-ups','مراجعة الطلبات','Review top-ups','deposits','clock'],
    ['verified','شحن تلقائي موثّق','Verified auto credit','أحدث سجل المحفظة','Recent wallet ledger','real_transfers','check']];
  const taskEls={};
  for(const [key,ar,eng,arHint,enHint,route,icon] of taskDefs){
    const b=node('button','nx-task nx-task-'+key);b.type='button';const iconBox=node('span','nx-task-icon');iconBox.append(svg(icon));
    const arrow=node('span','nx-task-arrow');arrow.append(svg('arrow'));b.append(iconBox,arrow);
    const val=node('bdi','nx-task-value','—');taskEls[key]=val;
    b.append(val,lbl('strong','',ar,eng),lbl('small','',arHint,enHint));b.addEventListener('click',()=>nav(route));tasks.append(b);
  }
  const methods=node('section','nx-methods nx-panel');methods.id='nxMethods';const mh=node('header','nx-panel-head');
  const methodText=node('div');methodText.append(lbl('h2','','توزيع طرق الدفع','Payment method mix'),lbl('p','','قيمة الطلبات المسجلة حسب الطريقة','Recorded order value by method'));
  mh.append(methodText,action('السجل','Ledger','arrow',()=>nav('payments'),'nx-icon-button'));methods.append(mh);
  const methodBody=node('div','nx-method-body');methods.append(methodBody);
  const overviewGrid=node('div','nx-main-grid');overviewGrid.append(stats,plot,tasks,methods);home.append(overviewGrid);
  const activity=node('section','nx-panel nx-activity');activity.id='nxRecentActivity';
  const activityHead=node('header','nx-panel-head');const activityText=node('div');activityText.append(lbl('h2','','الطلبات الأخيرة','Recent orders'),lbl('p','','من سجل المتجر المحمّل','From the loaded store records'));
  activityHead.append(activityText,action('كل الطلبات','All orders','arrow',()=>nav('orders'),'nx-btn'));activity.append(activityHead);
  const recentList=node('div','nx-recent-list');activity.append(recentList);
  const reviewPanel=node('section','nx-panel nx-review-panel');reviewPanel.id='nxReviewQueue';
  const rqHead=node('header','nx-panel-head');const rqText=node('div');rqText.append(lbl('h2','','طلبات تحتاج مراجعة','Requests to review'),lbl('p','','طلبات شحن لم يُحسم رصيدها','Top-ups awaiting resolution'));
  rqHead.append(rqText,action('مراجعة','Review','arrow',()=>nav('deposits'),'nx-btn'));reviewPanel.append(rqHead);
  const reviewList=node('div','nx-recent-list');reviewList.id='nxReviewRows';reviewPanel.append(reviewList);
  const reviewDialog=node('dialog','nx-review-dialog');reviewDialog.id='nxReviewDialog';
  const dialogHeader=node('header','nx-panel-head');const dialogTitle=lbl('h2','','تفاصيل طلب الشحن','Recharge request details');dialogTitle.id='nxReviewDialogTitle';
  dialogHeader.append(dialogTitle,action('إغلاق','Close','close',()=>reviewDialog.close(),'nx-icon-button'));
  reviewDialog.setAttribute('aria-labelledby',dialogTitle.id);
  const reviewContent=node('div','nx-review-content');reviewDialog.append(dialogHeader,reviewContent);app.append(reviewDialog);
  let selectedReview=null,reviewFocus=null,reviewSig=null;
  reviewDialog.addEventListener('close',()=>{selectedReview=null;if(reviewFocus?.isConnected)reviewFocus.focus({preventScroll:true});reviewFocus=null;});
  reviewDialog.addEventListener('click',e=>{if(e.target===reviewDialog)reviewDialog.close();});
  const system=node('section','nx-panel nx-health');const systemHead=node('header','nx-panel-head');systemHead.append(lbl('h2','','حالة التشغيل','System health'),action('التفاصيل','Details','arrow',()=>nav('monitoring'),'nx-icon-button'));system.append(systemHead);
  const systemRows=node('div','nx-health-rows');const healthBindings=[];
  for(const [ar,eng,id] of [['بيانات الإدارة','Admin data','paHealthState'],['بوت تيليجرام','Telegram bot','faBotHealth'],['بوابة الدفع','Payment gateway','faGatewayHealth'],['آخر مزامنة','Last sync','paLastSync']]){
    const row=node('div','nx-health-row');const value=node('bdi','','—');row.append(lbl('span','',ar,eng),value);systemRows.append(row);healthBindings.push([value,$(id)]);
  }
  system.append(systemRows);const lower=node('div','nx-lower-grid');lower.append(activity,reviewPanel,system);home.append(lower);
  const status=node('p','nx-live-note');status.id='nxDataStatus';status.setAttribute('role','status');home.prepend(status);

  let state=null,live=false,locked=false,chartSignature=null,methodSignature=null,recentSignature=null;
  function updateLegacyValues(){
    const source=$('wbTodayProfitValue'),detail=$('wbTodayProfitDetail');
    metricEls.profit.val.textContent=locked?'—':displayDigits(source?.textContent)||'—';
    metricEls.profit.hint.textContent=locked?t('بانتظار البيانات','Waiting for data'):displayDigits(detail?.textContent)||t('غير متاح','Unavailable');
    for(const [node,source] of healthBindings)node.textContent=locked?'—':displayDigits(source?.textContent)||'—';
  }
  for(const source of [$('wbTodayProfitValue'),$('wbTodayProfitDetail'),...healthBindings.map(x=>x[1])].filter(Boolean)){
    new MutationObserver(updateLegacyValues).observe(source,{childList:true,subtree:true,characterData:true});
  }
  const chartText=(r,key)=>series==='revenue'?money(r[key]):stat(r[key]);
  function drawChart(){
    for(const b of period.children)b.setAttribute('aria-pressed',String(b.dataset.nxPeriod===range));
    for(const b of chartSwitch.children)b.setAttribute('aria-pressed',String(b.dataset.nxSeries===series));
    const model=state&&!locked?M.chartSeries(state,range):null;
    const signature=JSON.stringify([en(),range,series,model]);if(signature===chartSignature)return;chartSignature=signature;
    chartBody.replaceChildren();chartReading.textContent='—';rangeValue.textContent=model?(series==='revenue'?money(model.revenue):stat(model.orders)):'—';
    if(!model||!model.points.length){chartBody.append(node('p','nx-empty',t('لا توجد بيانات كافية للفترة','No data for this period')));chartNote.textContent='';return;}
    const maxVal=Math.max(0,...model.points.map(x=>x[series])),step=maxVal>0?Math.pow(10,Math.floor(Math.log10(maxVal))):1,max=maxVal>0?Math.ceil(maxVal/step)*step:1;
    const axis=node('div','nx-chart-axis');for(let i=4;i>=0;i--)axis.append(node('bdi','',new Intl.NumberFormat(en()?'en-GB':'ar-EG-u-nu-latn',{notation:'compact',maximumFractionDigits:1}).format(max*i/4)));
    const visual=node('div','nx-chart-visual'),bars=node('div','nx-bars'),labels=node('div','nx-x-labels');
    bars.style.setProperty('--nx-bars',model.points.length);labels.style.setProperty('--nx-bars',model.points.length);
    const dateLabel=k=>{const dt=new Date(k+(k.length===7?'-01':'')+'T00:00:00Z');return isNaN(dt.valueOf())?safe(k):new Intl.DateTimeFormat(en()?'en-GB':'ar-EG-u-nu-latn',{month:'short',...(k.length===7?{}:{day:'numeric'}),timeZone:'UTC'}).format(dt);};
    const periodLabel=r=>r.end&&r.end!==r.key?dateLabel(r.key)+' – '+dateLabel(r.end):dateLabel(r.key);
    const pick=(b,r)=>{for(const e of bars.children)e.setAttribute('aria-pressed',String(e===b));chartReading.textContent=periodLabel(r)+' | '+money(r.revenue)+' | '+stat(r.orders)+' '+t('طلب','orders');};
    for(const r of model.points){const b=node('button','nx-bar');b.type='button';b.setAttribute('aria-label',periodLabel(r)+' '+chartText(r,series));const fill=node('span','nx-bar-fill');fill.style.height=(r[series]/max*100)+'%';b.append(fill);b.onfocus=b.onpointerenter=b.onclick=()=>pick(b,r);bars.append(b);labels.append(node('span','',r.end&&r.end!==r.key?r.key.slice(-2)+'–'+r.end.slice(-2):range==='week'?r.key.slice(-2):dateLabel(r.key)));}
    labels.setAttribute('aria-hidden','true');
    const ticks=[...labels.children];
    if(ticks.length>7){
      labels.classList.add('nx-dense-axis');
      const count=Math.min(6,Math.ceil(ticks.length/2));
      labels.replaceChildren();
      for(let i=0;i<count;i++){
        const index=Math.round(i*(ticks.length-1)/(count-1));
        const tick=ticks[index];
        tick.title=tick.textContent;
        const key=model.points[index].key;
        tick.textContent=range==='year'?key.slice(5,7)+'/'+key.slice(2,4):key.slice(8,10)+'/'+key.slice(5,7);
        labels.append(tick);
      }
    }
    visual.append(bars,labels);chartBody.append(axis,visual);pick(bars.lastElementChild,model.points.at(-1));chartNote.textContent=model.coverage===model.expected?t('تغطية كاملة للفترة','Full period coverage'):t('المجموع من السجلات المتوفرة فقط','Total from available records only');
  }
  function drawMethods(){
    const items=state&&!locked?M.paymentMethods(state):null;
    const signature=JSON.stringify([en(),items]);if(signature===methodSignature)return;methodSignature=signature;methodBody.replaceChildren();
    if(!items||!items.length||items.every(x=>x[1]===0)){methodBody.append(node('p','nx-empty',t('لا توجد بيانات مسجلة','No recorded data')));return;}
    const total=items.reduce((n,x)=>n+x[1],0),visible=items.slice(0,5);
    if(items.length>5)visible.push([t('طرق أخرى','Other methods'),items.slice(5).reduce((a,x)=>a+x[1],0)]);
    const donut=node('div','nx-donut'),inner=node('div','nx-donut-inner');inner.append(node('bdi','',money(total)),node('small','',t('إجمالي القيمة','Total value')));donut.append(inner);donut.setAttribute('aria-hidden','true');
    let at=0;donut.style.background='conic-gradient('+visible.map((x,i)=>{const from=at;at+=x[1]/total*100;return 'var(--nx-chart-'+i+') '+from+'% '+at+'%';}).join(',')+')';
    const legend=node('ul','nx-method-legend');visible.forEach(([name,num],i)=>{const row=node('li'),dot=node('i','nx-legend-dot');dot.style.background='var(--nx-chart-'+i+')';const nameNode=node('span','',safe(name)),val=node('bdi','',money(num));row.append(dot,nameNode,val);legend.append(row);});methodBody.append(donut,legend);
  }
  function orderKey(v){return String(v||'').toLowerCase().trim().replace(/^canceled$/,'cancelled');}
  const statuses={pending:['معلّق','Pending'],awaiting_payment:['بانتظار الدفع','Awaiting payment'],payment_review:['مراجعة الدفع','Payment review'],processing:['قيد التنفيذ','Processing'],paid:['مدفوع','Paid'],completed:['مكتمل','Completed'],delivered:['تم التسليم','Delivered'],refunded:['مسترد','Refunded'],cancelled:['ملغي','Cancelled'],failed:['فشل','Failed'],rejected:['مرفوض','Rejected']};
  const statusLabel=v=>{const key=orderKey(v);return statuses[key]?t(...statuses[key]):t('أخرى','Other');};
  const statusNode=v=>{const e=node('span','nx-status',statusLabel(v));e.dataset.status=orderKey(v);return e;};
  function drawRecent(){
    const data=state&&!locked&&Array.isArray(state.orders)?state.orders.slice(0,5):null;
    const signature=JSON.stringify([en(),data]);if(signature===recentSignature)return;recentSignature=signature;recentList.replaceChildren();
    if(!data?.length){recentList.append(node('p','nx-empty',t('لا توجد طلبات محمّلة','No loaded orders')));return;}
    for(const r of data){const b=node('button','nx-recent-row');b.type='button';const a=node('div','nx-recent-info');a.append(node('strong','',safe(r.items_summary||r.order_id)),node('small','',safe(r.username||r.user_id)));b.append(a,statusNode(r.status),node('bdi','',money(r.total)),svg('arrow'));b.onclick=()=>{if(r.order_id!=null)window.openOrderDetail?.(r.order_id);};b.disabled=r.order_id==null;recentList.append(b);}
  }
  function requestId(r){return String(r?.id??r?.req_id??'');}
  function paintReviewDialog(){
    if(!selectedReview)return;
    const p=M.projection(state,!locked&&!!state);
    const record=Array.isArray(p?.queue)?p.queue.find(r=>requestId(r)===selectedReview):null;
    if(!record){reviewDialog.close();return;}
    reviewContent.replaceChildren();
    reviewContent.append(node('span','nx-status nx-review-badge',live?t('بانتظار المراجعة','Awaiting review'):t('بيانات محفوظة','Saved data')),node('bdi','nx-review-amount',money(record.amount_egp??record.amount)));
    const dl=node('dl','nx-review-fields');
    for(const [ar,eng,v] of [['مرجع الطلب','Request reference',requestId(record)],['العميل','Customer',record.username??record.user_id],['طريقة الشحن المطلوبة','Requested method',record.method??record.gateway]]){
      const row=node('div');row.append(node('dt','',t(ar,eng)),node('dd','',safe(v)));dl.append(row);
    }
    reviewContent.append(dl,node('p','nx-note',t('هذا السجل لا يثبت إيداع الأموال أو إضافة الرصيد.','This request record does not establish receipt or credit.')));
    const go=action('فتح المراجعة','Open review','arrow',()=>{const id=selectedReview;if(!live)return;reviewDialog.close();nav('deposits');$('depAmt_'+id)?.focus();},'nx-btn nx-nora-action');go.disabled=!live;reviewContent.append(go);
  }
  function drawReview(queue){
    const rows=Array.isArray(queue)?queue.filter(x=>x&&requestId(x)).slice(0,3):null;
    const signature=JSON.stringify([en(),rows,live]);if(signature===reviewSig)return;reviewSig=signature;reviewList.replaceChildren();
    if(!rows?.length){reviewList.append(node('p','nx-empty',queue===null?t('بيانات المراجعة غير متاحة','Review data unavailable'):t('لا توجد طلبات معلّقة','No pending requests')));}
    else for(const r of rows){const b=node('button','nx-recent-row nx-review-row');b.type='button';const info=node('div','nx-recent-info');info.append(node('strong','',safe(r.username||r.user_id||requestId(r))),node('small','',safe(r.method||r.gateway)));b.append(info,node('span','nx-status nx-review-badge',t('مراجعة','Review')),node('bdi','',money(r.amount_egp??r.amount)),svg('arrow'));b.onclick=()=>{selectedReview=requestId(r);reviewFocus=b;paintReviewDialog();if(!reviewDialog.open)reviewDialog.showModal();};reviewList.append(b);}
    if(reviewDialog.open)paintReviewDialog();
  }
  function renderHome(next,connection){
    if(connection&&next){state=next;locked=false;live=true;}else live=false;
    if(typeof ssV3Range==='string'&&['week','month','year'].includes(ssV3Range))range=ssV3Range;
    const p=M.projection(state,!locked&&!!state);
    for(const key of ['revenue','orders','active'])metricEls[key].val.textContent=p?(key==='revenue'?money(p.revenue):stat(p[key])):'—';
    for(const key of ['review','verified'])taskEls[key].textContent=p?stat(p[key]):'—';
    status.textContent=window.__SMARTSERVICE_PREVIEW_FIXTURE__?'':locked||!state?t('بانتظار بيانات السيرفر','Waiting for server data'):live?t('آخر مزامنة: ','Last sync: ')+displayDigits(safe(p?.sync)):t('آخر بيانات محفوظة – غير متصل','Last saved data – disconnected');
    status.hidden=Boolean(window.__SMARTSERVICE_PREVIEW_FIXTURE__);
    updateLegacyValues();drawChart();drawMethods();drawRecent();drawReview(p?.queue??null);
  }
  const oldRender=window.ssPremiumUpdate,oldOffline=window.ssPremiumOffline;
  window.ssPremiumUpdate=function(next,connected){oldRender?.(next,connected);renderHome(next,connected);};
  window.ssPremiumOffline=function(lock){oldOffline?.(lock);locked=!!lock;if(lock){state=null;if(reviewDialog.open)reviewDialog.close();}renderHome(null,false);if(lock)window.ssNextOrders?.([],null,0,12,'',false);};

  // New order list, independent markup; existing filters/pager remain the
  // canonical controller and advanced tools remain available below it.
  const oldOrderWorkspace=$('ccOrderWorkspace'), nextOrders=node('section','nx-orders');nextOrders.id='nextOrders';
  let orderSnapshot={filtered:[],all:null,page:0,size:12,status:'',live:false};
  if(oldOrderWorkspace&&ordersPage){
    const oh=node('header','nx-welcome');const ohText=node('div','nx-headline');ohText.append(lbl('h1','','قائمة الطلبات','Order list'),lbl('p','','فرز وتصفية الطلبات حسب الحالة والمصدر المتاح.','Browse and filter orders by their recorded state.'));oh.append(ohText,action('تصدير CSV','Export CSV','download',()=>window.exportOrdersCsv?.(),'nx-btn'));
    const orderCards=node('div','nx-order-cards');const defs=[['pending','معلقة','Pending','blue'],['awaiting_payment','بانتظار الدفع','Awaiting payment','orange'],['processing','قيد التنفيذ','Processing','amber'],['completed','مكتملة','Completed','green']];const cards=[];
    for(const [key,ar,eng,tone] of defs){const b=node('button','nx-order-card');b.type='button';b.dataset.state=key;b.dataset.tone=tone;const v=node('bdi','', '—');b.append(lbl('span','',ar,eng),v,lbl('small','','من السجل المحمّل','Loaded records'));b.addEventListener('click',()=>window.showOrderSubset?.(key));orderCards.append(b);cards.push([b,v]);}
    const listPanel=node('section','nx-panel nx-order-panel');const filters=node('div','nx-order-filters');
    const query=assign(node('input','nx-search-field'),{type:'search',id:'nxOrderQuery',autocomplete:'off',placeholder:t('ابحث في الطلبات','Search orders'),'aria-label':t('البحث في الطلبات','Search orders')});
    const cloneSelect=(id,newId)=>{const source=$(id),select=source?.cloneNode(true);if(!select)return null;select.id=newId;select.removeAttribute('onchange');select.addEventListener('change',()=>{source.value=select.value;source.dispatchEvent(new Event('change',{bubbles:true}));});return select;};
    const stSelect=cloneSelect('ccOrderStatus','nxOrderStatus'),govSelect=cloneSelect('ccOrderGov','nxOrderGov');
    query.addEventListener('input',()=>{const old=$('ccOrderQuery');old.value=query.value;old.dispatchEvent(new Event('input',{bubbles:true}));});
    filters.append(query);if(stSelect)filters.append(stSelect);if(govSelect)filters.append(govSelect);
    filters.append(action('إزالة الفلاتر','Clear filters',null,()=>window.showOrderSubset?.(''),'nx-btn nx-clear-filter'));
    const advanced=action('إدارة متقدمة','Advanced tools','menu',()=>{const tools=ordersPage.querySelector('.cc-order-tools');if(tools){tools.open=true;tools.scrollIntoView({block:'start'});}},'nx-btn');filters.append(advanced);
    const tableWrap=node('div','nx-table-wrap'),table=node('table','nx-table');table.id='nxOrderTable';table.setAttribute('aria-label',t('سجل الطلبات','Order ledger'));
    const rowHead=table.createTHead().insertRow();
    const columns=[['الطلب','Order'],['العميل','Customer'],['الخدمة','Service'],['الإجمالي','Amount'],['التاريخ','Date'],['الحالة','Status']];
    for(const [ar,eng] of columns)rowHead.append(assign(lbl('th','',ar,eng),{scope:'col'}));
    const tbody=table.createTBody();tableWrap.append(table);
    const pager=node('footer','nx-pager'),prev=action('السابق','Previous',null,()=>$('ccOrderPrev')?.click(),'nx-btn'),next=action('التالي','Next',null,()=>$('ccOrderNext')?.click(),'nx-btn'),counter=node('span','nx-muted');counter.setAttribute('aria-live','polite');pager.append(prev,counter,next);
    listPanel.append(filters,tableWrap,pager);nextOrders.append(oh,orderCards,listPanel);oldOrderWorkspace.before(nextOrders);
    function paintOrders(){
      const {filtered,all,page,size,status,live}=orderSnapshot;
      for(const [b,v] of cards){v.textContent=all?stat(all.filter(o=>orderKey(o.status)===b.dataset.state).length):'—';b.setAttribute('aria-pressed',String(b.dataset.state===status));}
      if(query.value!==$('ccOrderQuery')?.value)query.value=$('ccOrderQuery')?.value||'';
      if(stSelect){for(const opt of stSelect.options)opt.textContent=opt.value==='open'?t('طلبات مفتوحة','Open orders'):opt.value?statusLabel(opt.value):t('كل الحالات','All statuses');stSelect.value=$('ccOrderStatus')?.value||'';stSelect.setAttribute('aria-label',t('حالة الطلب','Order status'));}if(govSelect){govSelect.value=$('ccOrderGov')?.value||'';govSelect.setAttribute('aria-label',t('محافظة الطلب','Governorate'));}
      tbody.replaceChildren();
      const rows=filtered.slice(page*size,(page+1)*size);
      for(const o of rows){const r=tbody.insertRow();const vals=[safe(o.order_id),safe(o.username||o.user_id),safe(o.items_summary),money(o.total),safe(String(o.date||'').slice(0,10)),statusNode(o.status)];
        vals.forEach((v,i)=>{const td=r.insertCell();td.dataset.nxLabel=t(...columns[i]);if(i===0&&o.order_id!=null){const b=node('button','nx-table-link',v);b.type='button';b.onclick=()=>window.openOrderDetail?.(o.order_id);td.append(b);}else if(i===5)td.append(v);else td.textContent=v;});}
      if(!rows.length){const tr=tbody.insertRow(),td=tr.insertCell();td.colSpan=6;td.textContent=t('لا توجد طلبات مطابقة','No matching orders');td.className='nx-empty';}
      counter.textContent=(live?'':t('آخر بيانات محفوظة · ','Last loaded data · '))+stat(filtered.length)+' '+t('طلب','orders');prev.disabled=page===0;next.disabled=(page+1)*size>=filtered.length;
    }
    window.ssNextOrders=(filtered,all,page,size,status,live)=>{orderSnapshot={filtered:Array.isArray(filtered)?filtered:[],all:Array.isArray(all)?all:null,page:Number(page)||0,size:Number(size)||12,status:String(status||''),live:live===true};paintOrders();};
    new MutationObserver(()=>{query.placeholder=t('ابحث في الطلبات','Search orders');query.setAttribute('aria-label',query.placeholder);table.setAttribute('aria-label',t('سجل الطلبات','Order ledger'));paintOrders();}).observe(root,{attributes:true,attributeFilter:['lang']});
    paintOrders();
  }
  new MutationObserver(()=>{
    for(const e of app.querySelectorAll('[data-nx-ar][data-nx-en]'))e.textContent=t(e.dataset.nxAr,e.dataset.nxEn);
    updateRail();chartSignature=null;methodSignature=null;recentSignature=null;renderHome(state,live);
  }).observe(root,{attributes:true,attributeFilter:['lang','dir']});
  updateRail();renderHome(null,false);if(typeof ssV3Data!=='undefined'&&ssV3Data&&typeof ssV3Live!=='undefined'&&ssV3Live)renderHome(ssV3Data,true);
  // Existing order controller may already have populated state before mount.
  window.ssV3OrderRender?.();
})();
