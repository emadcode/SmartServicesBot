/* Operations Studio: presentation-only navigation and read-only request inspector.
 * All routes and financial operations remain owned by the existing dashboard. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id), root = document.documentElement;
  const shell = $('adminWrap'), overview = $('wbViewOperations'), sidebar = $('ssV3Sidebar');
  if (!shell || !overview || !sidebar || $('studioRail')) return;
  const desktop = matchMedia('(min-width:1025px)'), small = matchMedia('(max-width:1024px)');
  const english = () => root.lang === 'en';
  const tr = (ar,en) => english() ? en : ar;
  const element = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text!==undefined) node.textContent = text;
    return node;
  };
  const label = (node,ar,en) => {
    Object.assign(node.dataset,{wsAr:ar,wsEn:en});
    node.textContent = tr(ar,en);
    return node;
  };
  const items = [
    {key:'master',ar:'نظرة عامة',en:'Overview',members:['master','reports','notifications']},
    {key:'deposits',ar:'العمليات',en:'Operations',members:['deposits','real_transfers','phone_feed','receipt_ai','gateway_test']},
    {key:'payments',ar:'المدفوعات',en:'Payments',members:['payments','finance']},
    {key:'orders',ar:'الطلبات',en:'Orders',members:['orders','offbot','returns','reseller_orders','tickets']},
    {key:'prices',ar:'المنتجات',en:'Products',members:['prices','add_service','website','tg_bot','bot_studio','botlooks','botstyle','bot_emojis','extapi']},
    {key:'users',ar:'العملاء',en:'Customers',members:['users','merchants','merchant_prices','coupons','discounts','growth','campaigns','broadcast','reviews','loyalty']},
    {key:'reports',ar:'التقارير',en:'Reports',members:[]},
    {key:'settings',ar:'الإعدادات',en:'Settings',members:['settings','security','monitoring','provider','api_monitor','backups','automation','nora']}
  ];
  const rail=element('nav','studio-rail'), tabs=element('nav','studio-tabs');
  rail.id='studioRail';tabs.id='studioTabs';
  const all=element('button','studio-all'), allText=label(element('span'),'كل الأقسام','All sections');
  all.type='button';all.id='studioAllRoutes';all.setAttribute('aria-controls',sidebar.id);all.setAttribute('aria-expanded','false');
  const svgNS='http://www.w3.org/2000/svg';
  function menuIcon(){const svg=document.createElementNS(svgNS,'svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');svg.setAttribute('class','ss-ic');const path=document.createElementNS(svgNS,'path');path.setAttribute('d','M4 6h16M4 12h16M4 18h16');svg.append(path);return svg;}
  all.append(menuIcon(),allText);
  const buttons=[];
  function groupControl(item) {
    const b=element('button','studio-route');b.type='button';b.dataset.studioRoute=item.key;
    const icon=sidebar.querySelector('[data-cc-key="'+item.key+'"] svg')?.cloneNode(true);
    if(icon){icon.setAttribute('aria-hidden','true');b.append(icon);}
    b.append(label(element('span'),item.ar,item.en));
    b.title=tr(item.ar,item.en);b.setAttribute('aria-label',b.title);
    b.addEventListener('click',()=>window.ssV3Navigate(item.key));
    buttons.push([b,item]);return b;
  }
  for(const item of items){rail.append(groupControl(item));tabs.append(groupControl(item));}
  rail.append(all);
  shell.insertBefore(rail,sidebar);
  $('wsMainContent').prepend(tabs);
  shell.classList.add('studio-shell');

  let origin=null, desktopMenu=false;
  const inertTargets=[$('wsMainContent'),$('ssV3Top'),rail];
  function closeDesktopMenu(restore=true){
    if(!desktopMenu)return;
    desktopMenu=false;shell.classList.remove('studio-menu-open','cc-menu-open');
    sidebar.removeAttribute('role');sidebar.removeAttribute('aria-modal');
    inertTargets.forEach(n=>{if(n)n.inert=false;});
    all.setAttribute('aria-expanded','false');
    if(restore && origin?.isConnected)origin.focus({preventScroll:true});
    origin=null;
  }
  function openDesktopMenu(){
    if(!desktop.matches){window.ssV3Menu?.(true);return;}
    if(desktopMenu){closeDesktopMenu();return;}
    origin=document.activeElement;desktopMenu=true;
    shell.classList.remove('neon-collapsed');
    shell.classList.add('studio-menu-open','cc-menu-open');
    sidebar.setAttribute('role','dialog');sidebar.setAttribute('aria-modal','true');
    inertTargets.forEach(n=>{if(n)n.inert=true;});
    all.setAttribute('aria-expanded','true');$('wsDrawerClose')?.focus();
  }
  all.addEventListener('click',openDesktopMenu);
  $('wsDrawerClose')?.addEventListener('click',()=>closeDesktopMenu());
  $('ccBackdrop')?.addEventListener('click',()=>closeDesktopMenu());
  desktop.addEventListener('change',()=>closeDesktopMenu(false));
  document.addEventListener('keydown',e=>{if(desktopMenu&&e.key==='Escape')closeDesktopMenu();});
  // Existing route buttons invoke ssV3Menu(false). Close our drawer as well.
  const menu=window.ssV3Menu;
  window.ssV3Menu=function(open){if(desktop.matches){if(open)openDesktopMenu();else closeDesktopMenu();return;}return menu?.(open);};
  function activeKey(){return shell.querySelector('.section.active[id^="tab-"]')?.id.slice(4)||'master';}
  function updateNav(){
    const current=activeKey();
    const active=items.find(i=>i.key===current)||items.find(i=>i.members.includes(current));
    for(const [b,item] of buttons){
      b.title=tr(item.ar,item.en);b.setAttribute('aria-label',b.title);
      if(active===item)b.setAttribute('aria-current','page'); else b.removeAttribute('aria-current');
    }
    rail.setAttribute('aria-label',tr('التنقل السريع','Quick navigation'));
    tabs.setAttribute('aria-label',tr('أقسام الإدارة','Administration sections'));
  }
  const routeObserver=new MutationObserver(updateNav);
  for(const section of shell.querySelectorAll('.section[id^="tab-"]'))routeObserver.observe(section,{attributes:true,attributeFilter:['class']});
  updateNav();

  // Keep the existing financial widgets and their controllers intact. Recompose
  // their real DOM nodes into a unified operations list and analytics strip.
  const attention=overview.querySelector('.wb-attention'), ledger=overview.querySelector('.fa-ledger');
  const methods=$('wbViewFinancial')?.querySelector('.fa-methods');
  const health=overview.querySelector('.pa-health');
  if(attention&&ledger){
    attention.append(ledger);attention.classList.add('studio-operations-list');
    // Prior quick actions remain available, after both authoritative lists.
    const quick=attention.querySelector('.wb-quick-actions');if(quick)attention.append(quick);
  }
  if(methods)overview.insertBefore(methods,health);
  // The narrow layout is not a squeezed desktop. Rehome the two primary
  // live metric nodes in the phone's lead and put the rest after the queue.
  const summary=overview.querySelector('.fa-summary');
  const summaryGrid=summary?.querySelector('.fa-summary-grid');
  const primary=[summaryGrid?.querySelector('.fa-total'),summaryGrid?.querySelector('.fa-kpi-review')].filter(Boolean);
  const markers=primary.map(node=>{const marker=document.createComment('studio-primary');node.before(marker);return marker;});
  const lead=element('section','studio-mobile-lead');lead.id='studioMobileLead';
  lead.setAttribute('aria-labelledby','studioMobileTitle');
  const leadHeading=label(element('h2'),'مراجعة عمليات المتجر','Store operations');leadHeading.id='studioMobileTitle';
  const leadGrid=element('div','studio-mobile-metrics');leadGrid.id='studioMobileMetrics';
  lead.append(leadHeading,leadGrid);
  overview.prepend(lead);
  const secondaryMetrics=element('details','studio-mobile-summary');
  secondaryMetrics.id='studioMobileSummary';
  secondaryMetrics.append(label(element('summary'),'باقي مؤشرات المتجر','More store metrics'));
  if(summary)summary.before(secondaryMetrics);
  // Night layout follows the approved reference: four compact KPIs beside
  // the chart, two action cards beside payment distribution, then the ledger.
  // One original set of financial nodes is rehomed; no fabricated data.
  const darkFocus=element('section','studio-dark-focus');darkFocus.id='studioDarkFocus';
  darkFocus.setAttribute('aria-label',tr('متابعة الشحن','Recharge follow-up'));
  const verifiedCard=element('button','studio-dark-followup');verifiedCard.type='button';
  const verifiedLabel=label(element('span'),'شحن تلقائي موثّق','Verified automatic credits');
  const verifiedValue=element('bdi','', '—');verifiedValue.id='studioDarkVerified';
  const verifiedHint=label(element('small'),'من أحدث سجل المحفظة','From the recent wallet ledger');
  verifiedCard.append(verifiedLabel,verifiedValue,verifiedHint);
  verifiedCard.addEventListener('click',()=>window.ssV3Navigate('real_transfers'));
  darkFocus.append(verifiedCard);overview.insertBefore(darkFocus,attention);
  const sourceVerified=$('faVerifiedCredits');
  function updateVerified(){verifiedValue.textContent=sourceVerified?.textContent||'—';}
  if(sourceVerified)new MutationObserver(updateVerified).observe(sourceVerified,{childList:true,characterData:true,subtree:true});
  updateVerified();
  const narrow=matchMedia('(max-width:700px)');
  function layoutPhone(){
    const isPhone=narrow.matches, dark=root.dataset.theme==='dark';
    shell.classList.toggle('studio-phone',isPhone);
    shell.classList.toggle('studio-night-layout',dark);
    primary.forEach((node,i)=>markers[i].after(node));
    if(summary)secondaryMetrics.after(summary);
    if(dark){
      if(primary[1])darkFocus.prepend(primary[1]);
      darkFocus.hidden=false;lead.hidden=true;secondaryMetrics.hidden=true;
    }else if(isPhone){
      for(const node of primary)leadGrid.append(node);
      if(summary)secondaryMetrics.append(summary);
      lead.hidden=false;secondaryMetrics.hidden=false;darkFocus.hidden=true;
    }else{
      lead.hidden=true;secondaryMetrics.hidden=true;darkFocus.hidden=true;
    }
  }
  narrow.addEventListener('change',layoutPhone);
  new MutationObserver(layoutPhone).observe(root,{attributes:true,attributeFilter:['data-theme']});
  layoutPhone();

  // Actual order states from the already authenticated order list. The card
  // totals describe only records loaded into that list, not all-time totals.
  const orderWorkspace=$('ccOrderWorkspace');
  const orderPanel=element('section','studio-order-summary');orderPanel.id='studioOrderSummary';
  const orderTitle=label(element('h3'),'حالة الطلبات المسجلة','Order status');
  const orderScope=element('p','studio-order-scope');orderScope.id='studioOrderScope';
  const ordersGrid=element('div','studio-order-cards');orderPanel.append(orderTitle,orderScope,ordersGrid);
  const orderDefs=[
    ['pending','معلقة','Pending','neutral'],
    ['awaiting_payment','بانتظار الدفع','Awaiting payment','orange'],
    ['processing','قيد التنفيذ','Processing','amber'],
    ['completed','مكتملة','Completed','green']
  ];
  const orderButtons=[];
  for(const [key,ar,en,tone] of orderDefs){
    const b=element('button','studio-order-card');b.type='button';b.dataset.studioOrderFilter=key;b.dataset.tone=tone;
    b.append(label(element('span','studio-order-caption'),ar,en),element('bdi','studio-order-count','—'));
    b.setAttribute('aria-controls','ccOrderRows');b.setAttribute('aria-pressed','false');
    b.addEventListener('click',()=>{window.showOrderSubset?.(key);});
    orderButtons.push(b);ordersGrid.append(b);
  }
  if(orderWorkspace)orderWorkspace.before(orderPanel);
  let orderCounts=null,orderLive=false,orderFilter='';
  function paintOrderCards(){
    orderScope.textContent=orderCounts===null?tr('بانتظار قائمة الطلبات من السيرفر','Waiting for the server order list'):
      orderLive?tr('عدد الطلبات في السجل المحمّل فقط','Counts in the loaded order records only'):tr('آخر قائمة محفوظة؛ غير متصل','Last saved order list; disconnected');
    for(const b of orderButtons){
      const key=b.dataset.studioOrderFilter;
      b.querySelector('bdi').textContent=orderCounts===null?'—':(window.SSFinanceModel?.formatNumber(orderCounts[key]||0,english(),0)??String(orderCounts[key]||0));
      b.setAttribute('aria-pressed',String(orderFilter===key));
    }
  }
  window.ssStudioOrders=(rows,isLive,filter)=>{
    orderLive=isLive===true;orderFilter=String(filter||'');
    orderCounts=Array.isArray(rows)?Object.fromEntries(orderDefs.map(([key])=>[key,0])):null;
    if(orderCounts)for(const record of rows){const key=String(record?.status||'').trim().toLowerCase();if(Object.hasOwn(orderCounts,key))orderCounts[key]++;}
    paintOrderCards();
  };
  paintOrderCards();

  const inspector=element('aside','studio-inspector');
  inspector.id='studioInspector';inspector.setAttribute('aria-labelledby','studioInspectorHeading');
  const body=element('div','studio-inspector-body');body.id='studioInspectorBody';
  const head=element('header','studio-inspector-head');
  const heading=label(element('h2'),'تفاصيل الطلب','Request details');heading.id='studioInspectorHeading';
  const close=element('button','studio-inspector-close','×');close.type='button';close.id='studioInspectorClose';
  close.addEventListener('click',()=>{if(dialog.open)dialog.close();else{selected=null;paint();}});
  head.append(heading,close);body.append(head);
  const details=element('div','studio-inspector-details');details.id='studioInspectorDetails';body.append(details);
  inspector.append(body);overview.append(inspector);
  const dialog=element('dialog','studio-inspector-dialog');dialog.id='studioInspectorDialog';
  dialog.setAttribute('aria-labelledby',heading.id);shell.append(dialog);
  let records=[],selected=null,live=false,returnFocus=null,lastPaint=null;
  function returnBody(){
    if(body.parentElement!==inspector)inspector.append(body);
    if(returnFocus?.isConnected)returnFocus.focus({preventScroll:true});
    returnFocus=null;
  }
  dialog.addEventListener('close',returnBody);
  dialog.addEventListener('click',e=>{if(e.target===dialog)dialog.close();});
  small.addEventListener('change',()=>{if(dialog.open)dialog.close();});
  const requestId=r=>String(r?.id??r?.req_id??'');
  const value=(v)=>v===null||v===undefined||v===''?'—':String(v).slice(0,180);
  function selectRow(id){
    const keys=Array.from($('paReviewList')?.querySelectorAll('[data-studio-ref]')||[]);
    for(const row of keys){const active=row.dataset.studioRef===id;row.classList.toggle('studio-selected-row',active);row.querySelector('.studio-inspect-button')?.setAttribute('aria-pressed',String(active));}
  }
  function paint(){
    close.setAttribute('aria-label',tr('إغلاق التفاصيل','Close details'));
    const record=records.find(x=>requestId(x)===selected);
    selectRow(record?selected:null);
    const signature=JSON.stringify([english(),live,selected,record&&[requestId(record),record.amount_egp,record.amount,record.username,record.user_id,record.method,record.gateway,record.created_at]]);
    if(signature===lastPaint)return;lastPaint=signature;
    details.replaceChildren();
    if(!record){
      const empty=element('div','studio-inspector-empty');
      empty.append(menuIcon(),element('h3','',tr('اختر طلبًا من القائمة','Select a request')),
        element('p','',tr('تظهر بيانات الطلب هنا دون تغيير حالته المالية.','Review request information without changing its financial state.')));
      details.append(empty);return;
    }
    const status=element('span','studio-request-badge',live?tr('بانتظار المراجعة','Awaiting review'):tr('آخر بيانات محفوظة','Last saved data'));
    const amt=window.SSFinanceModel?.formatMoney(record.amount_egp??record.amount,english())||'—';
    const amount=element('bdi','studio-amount',amt);
    details.append(status,element('small','studio-muted',tr('المبلغ المطلوب','Requested amount')),amount);
    const dl=element('dl','studio-request-fields');
    const date=record.created_at;
    let formatted='—',dateTerm=tr('وقت الطلب','Requested at');
    if(date!==null&&date!==undefined&&date!==''){
      if(typeof date==='number'||/(Z|[+-]\d{2}:?\d{2})$/.test(String(date))){
        const parsed=typeof date==='number'?new Date(date*(date<1e12?1000:1)):new Date(date);
        if(!Number.isNaN(parsed.valueOf())){formatted=new Intl.DateTimeFormat(english()?'en-GB':'ar-EG',{dateStyle:'medium',timeStyle:'short',timeZone:'Africa/Cairo'}).format(parsed);dateTerm=tr('وقت الطلب (القاهرة)','Requested at (Cairo)');}
      }else if(/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}/.test(String(date))){formatted=String(date).slice(0,19);dateTerm=tr('وقت الطلب المسجل','Recorded request time');}
    }
    const fields=[
      [tr('العميل','Customer'),record.username??record.user_id],
      [tr('طريقة الشحن المطلوبة','Requested method'),record.method??record.gateway],
      [tr('مرجع الطلب','Request reference'),requestId(record)],
      [dateTerm,formatted]
    ];
    for(const [term,val] of fields){const row=element('div','studio-field');row.append(element('dt','',term),element('dd','',value(val)));dl.append(row);}
    details.append(dl);
    const timeline=element('section','studio-review-timeline');
    timeline.append(element('h3','',tr('حالة الطلب','Request status')));
    const step=element('p','studio-step',tr('طلب شحن مسجل','Recharge request recorded'));
    const pending=element('p','studio-step studio-step-pending',tr('لم يثبت الشحن من هذا السجل','Credit not established by this record'));
    timeline.append(step,pending);details.append(timeline);
    const go=element('button','studio-review-action',tr('فتح قائمة المراجعة','Open review queue'));go.type='button';go.disabled=!live;
    go.addEventListener('click',()=>{
      if(!live||!records.some(x=>requestId(x)===selected))return;
      const id=selected;if(dialog.open)dialog.close();
      window.ssV3Navigate('deposits');
      $('depAmt_'+id)?.focus({preventScroll:false});
    });
    details.append(go);
  }
  window.ssStudioSetRequests=(rows,connected=true)=>{
    records=Array.isArray(rows)?rows.filter(r=>r&&typeof r==='object'&&requestId(r)):[];live=connected===true;
    if(!records.some(r=>requestId(r)===selected))selected=desktop.matches&&live?requestId(records[0])||null:null;
    if(!records.length&&dialog.open)dialog.close();
    paint();
  };
  window.ssStudioInspect=(id,button)=>{
    if(!records.some(r=>requestId(r)===id))return false;
    selected=id;paint();
    if(small.matches){
      returnFocus=button;dialog.append(body);
      if(!dialog.open)dialog.showModal();
      close.focus();
    }else{heading.tabIndex=-1;heading.focus({preventScroll:true});}
    return true;
  };
  window.ssStudioOffline=lock=>{
    live=false;orderLive=false;
    if(lock){records=[];selected=null;orderCounts=null;if(dialog.open)dialog.close();}
    paintOrderCards();
    paint();
  };
  new MutationObserver(()=>{updateNav();paint();paintOrderCards();darkFocus.setAttribute('aria-label',tr('متابعة الشحن','Recharge follow-up'));}).observe(root,{attributes:true,attributeFilter:['lang','dir']});
  paint();
})();
