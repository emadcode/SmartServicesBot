/* SmartService workspace shell. Presentation-only: delegates existing actions to
 * existing controllers, never performs network calls or financial writes. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const app = $('adminWrap');
  const root = document.documentElement;
  if (!app) return;
  const mobile = matchMedia('(max-width:1024px)');
  const en = () => root.lang === 'en';
  const tr = (ar,english) => en() ? english : ar;
  const nav = $('ssV3Sidebar');
  const routeButtons = [...nav.querySelectorAll('[data-cc-key]')];
  const routeLabels = Object.fromEntries(routeButtons.map(btn=>[
    btn.dataset.ccKey, [btn.querySelector('span').dataset.wsAr, btn.querySelector('span').dataset.wsEn]
  ]));
  const activeRoute = () => app.querySelector('.section.active[id^="tab-"]')?.id.slice(4) || 'master';
  const routeTitle = name => routeLabels[name]?.[en()?1:0] || name;
  const translate = (ar,english) => ({wsAr:ar,wsEn:english});
  function localized(tag,ar,english,className) {
    const item = document.createElement(tag);
    Object.assign(item.dataset,translate(ar,english));
    item.textContent = tr(ar,english);
    if(className)item.className=className;
    return item;
  }
  window.wsRouteTitle = routeTitle;
  window.wsSearchRoutes = () => Object.fromEntries(Object.keys(routeLabels).map(k=>[k,routeTitle(k)]));
  const labels = {
    ccSearch:['البحث الشامل','Search workspace'],
    wsSearchToggle:['البحث','Search'],
    ssNotifBtn:['الإشعارات','Notifications'],
    ssThemeToggle:['تغيير المظهر','Change theme'],
    wsLoginTheme:['تغيير المظهر','Change theme'],
    wsProfileTheme:['تغيير المظهر','Change theme'],
    wsDrawerClose:['إغلاق القائمة','Close navigation'],
    wsMobileDate:['الفترة الزمنية','Date range'],
    neonDate:['الفترة الزمنية','Date range'],
    wsTransferQuery:['بحث في التحويلات','Search transfers']
  };
  const phrases = {
    'تغيير الصورة الشخصية':'Change profile picture','إزالة الصورة':'Remove picture','الصورة محفوظة على المتصفح ده بس':'Your picture is saved in this browser only',
    'الإعدادات':'Settings','الأمان والصلاحيات':'Security & access','قفل اللوحة':'Lock dashboard','مساحة الإدارة':'Admin workspace','لوحة المتجر':'Store console','لوحة إدارة المتجر':'Store management',
    'عرض الطلبات':'View orders','مراجعة الشحن':'Review recharges','إدارة الخدمات':'Manage services','تحديث البيانات':'Refresh data','إجراء سريع':'Quick actions',
    'مركز الإشعارات':'Notifications','عرض الكل':'View all','لا توجد تنبيهات نشطة حالياً.':'No active notifications.',
    'آخر 7 أيام':'Last 7 days','آخر 30 يومًا':'Last 30 days','آخر سنة':'Last year',
    'المرجع / الجهاز':'Reference / device','المزوّد / المحفظة':'Provider / wallet','المحوّل':'Sender','المبلغ':'Amount','المصدر':'Source','الطلب المرتبط':'Matched request','الحالة والملاحظة':'Status / note',
    'الوقت':'Time','الطلب':'Order','العميل':'Customer','المصدر المعتمد':'Verified source','الحالة':'Status','الإجراء':'Action','المرجع':'Reference','التفاصيل':'Details',
    'الخدمة':'Service','الإجمالي':'Total','التاريخ':'Date','بيانات العميل':'Customer details','الرصيد':'Balance','المشتريات':'Purchases','تفاصيل':'Details','تعديل الرصيد':'Adjust balance','خصم الموزع %':'Reseller discount %'
  };
  const headingPairs = [
    ['إدارة خدمات وأسعار المتجر والبوت','Manage products and pricing'],
    ['التحقق الآلي وشحن فودافون كاش وإنستاباي','Recharge verification'],
    ['النظام الأول: التحليل الفوري بالذكاء الاصطناعي (Gemini AI)','Receipt analysis (Gemini AI)'],
    ['النظام الثاني: ربط NotifyHook (تلقائي عند الاتصال) داخل نفس البوت','Connect NotifyHook'],
    ['فاحص ومحلل رسائل الهاتف (هل فعلاً حوّل 10 جنيه أم لا؟)','Check incoming phone messages'],
    ['سجل إشعارات الاستلام المالي من الهاتف (24/7)','Incoming phone evidence'],
    ['تقرير مين دفع ومين لا (سجل التحقق التلقائي)','Payment request ledger'],
    ['أرشيف طلبات الشحن وسجل الحالات السابقة','Recharge archive and previous cases'],
    ['استوديو تصميم البوت (Bot Studio V2)','Bot design studio'],
    ['تصميم بطاقة «حسابي» في البوت','Account profile design'],
    ['تصميم شاشة «شحن الرصيد» في البوت','Recharge flow design'],
    ['مكتبة الوسائط والهوية البصرية (HTTPS فقط)','Media and brand library (HTTPS only)'],
    ['إدارة حسابات الاستلام المعروضة (محمية بتأكيد)','Receiving accounts (confirmation required)'],
    ['سجل الإصدارات والمقارنة والرجوع','Version history, compare and restore'],
    ['سجل التدقيق (Audit Log)','Audit log'],
    ['التحويلات الحقيقية والتحقق المالي المعتمد','Real transfers and financial verification'],
    ['إضافة / تعديل مصدر تحصيل وقواعد التحليل الآمن (ReDoS-Safe)','Collection source and safe parsing rules'],
    ['الاعتمادات المالية الموثّقة (AvenorPay / Paymob)','Verified financial credits'],
    ['سجل تدقيق التحقق المالي الحقيقي (Real Audit Log)','Financial verification audit log'],
    ['اختبار بوابة الدفع — للأدمن فقط (Sandbox)','Payment gateway sandbox'],
    ['بوابة الدفع المعزولة — SmartCashGateway (Sandbox)','Isolated SmartCashGateway sandbox'],
    ['إنشاء طلب شحن Sandbox جديد (POST /v1/orders)','Create sandbox recharge request'],
    ['سجل معاملات Gateway وحالاتها وأسباب الرفض','Gateway transaction and rejection log'],
    ['سجل التدقيق وأسباب الرفض (Audit Log)','Audit and rejection details'],
    ['إعدادات المتجر والدفع والقناة','Store, payment and channel settings'],
    ['هوية البائع، الواتساب وصفحات السياسات (مربوطة بالموقع تلقائياً)','Seller identity, contact and store policies'],
    ['قسم النسخ الاحتياطي اليومي التلقائي (كود + عملاء + طلبات)','Daily backups'],
    ['حالة النسخة الاحتياطية اليومية التلقائية (كل 24 ساعة)','Daily backup status'],
    ['مركز تصدير التقارير الشاملة (CSV / PDF)','Report exports (CSV / PDF)'],
    ['صورة البداية · /start','Welcome image · /start'],
    ['اختار شكل المتجر','Choose store appearance'],
    ['مركز إدارة ومراقبة بوت تيليجرام','Telegram bot management'],
    ['استوديو تغيير اللوجو الموحّد (البوت + الجروب + الموقع + الداشبورد)','Shared brand logo'],
    ['الأمان وصلاحيات المشرفين (RBAC)','Security and administrator permissions'],
    ['إضافة مشرف / موظف جديد','Add administrator or staff'],
    ['مركز مراقبة مزودي الـ API (MGStore • XProStore • Samsshop.net)','Provider API monitoring'],
    ['جدول مقارنة أداء وحالة المزودين','Provider performance and status'],
    ['إرسال إشعار نصي مباشر للمشتركين','Send a subscriber message'],
    ['نشر كارت عرض احترافي (صورة + تفاصيل + زر اشتري الآن)','Publish promotional offer'],
    ['حملات النشر والانتشار (برابط البوت + رابط الجروب)','Bot and channel campaigns'],
    ['أداء الحملات والنتائج الحية (زيارات + مبيعات)','Campaign visits and sales'],
    ['الجروبات والقنوات المقترحة للنشر والانضمام (أفضل الفئات لخدماتك)','Suggested channels and groups'],
    ['إضافة أو تعديل خدمة مخصصة (تظهر في البوت والموقع)','Add or edit custom service'],
    ['الخدمات المضافة يدوياً','Manually added services'],
    ['إدارة ومتابعة جميع الطلبات (الموقع + البوت)','Website and bot orders'],
    ['سجل وإدارة الخدمات المنفذة خارج البوت (بالتكلفة والتفاصيل)','External orders'],
    ['إضافة خدمة منجزة خارج البوت (كامل التفاصيل والتكلفة)','Record an external order'],
    ['إدارة المرتجعات والاستردادات','Returns and refunds'],
    ['تسجيل / معالجة مرتجع أو استرداد جديد','Record or process a refund'],
    ['تقرير طلبات الموزعين المستقل','Reseller orders report'],
    ['تقرير طلبات الموزعين والتجار (مستقل عن طلبات العملاء)','Reseller and merchant orders'],
    ['ملخص أداء كل موزع','Reseller performance'],
    ['سجل طلبات الموزعين التفصيلي','Reseller order records'],
    ['قسم الخصومات المستقل (كل المنتجات أو منتج واحد)','Discounts'],
    ['إدارة الخصومات (على كل المنتجات أو منتج واحد)','Manage product discounts'],
    ['قسم التجار والموزعين المستقل','Merchants and resellers'],
    ['سجل التجار والموزعين المنظّم ومشترياتهم بالتاريخ والوقت','Merchant and reseller purchase records'],
    ['قائمة أسعار التاجر وحاسبة ربحك الصافي لكل خدمة','Merchant pricing and margin'],
    ['مركز إشعارات الهاتف والـ SMS المستقل','Phone notification center'],
    ['إشعارات الاستلام المالي الواصلة على تليفونك (فودافون كاش / إنستاباي)','Incoming Vodafone Cash and InstaPay evidence'],
    ['إدارة أكواد الخصم والكوبونات','Coupon management'],
    ['تذاكر الدعم الفني','Support tickets'],
    ['سجل التدقيق الإداري (Audit Log)','Administrative audit log'],
    ['الاشتراكات، المعاملات المالية، السلات المتروكة والتقارير','Subscriptions, transactions and reports'],
    ['الاشتراكات وتنبيهات التجديد','Subscriptions and renewals'],
    ['السلات المتروكة (Abandoned Carts)','Abandoned carts'],
    ['سجل معاملات المحافظ المالي (Wallet Transactions Ledger)','Wallet transaction ledger'],
    ['سجل حركات وتعديلات الأرصدة الذري (Wallet Ledger)','Balance adjustment ledger'],
    ['تقييمات العملاء الموثقة (Verified Reviews)','Verified customer reviews'],
    ['إدارة إيموجي البوت والتوزيع التلقائي حسب نوع الخدمة','Bot emoji management'],
    ['استيراد حزمة تيليجرام بريميم + توزيع تلقائي','Import Telegram emoji pack'],
    ['ربط إيموجي مخصص لخدمة أو زر معين','Assign custom emoji'],
    ['الإيموجيات المربوطة حالياً بالخدمات والأزرار','Current emoji assignments'],
    ['استوديو تخصيص البوت والقوائم + المعاينة الحية (Live Bot Designer)','Bot menu designer and preview'],
    ['تعديل صور وتفاصيل البوت والجروب المربوط (Bot & Group Branding Studio)','Bot and group branding'],
    ['باقات تصميم واستايلات البوت المتكاملة (تطبيق بنقرة واحدة)','Bot design presets'],
    ['تعديل نصوص وعناوين القوائم والأزرار (عربي + إنجليزي)','Menu and button labels (Arabic and English)'],
    ['محرر ترتيب وألوان وإخفاء كل زر قسم (اضغط الأسهم لتغيير الأماكن)','Button order, supported styles and visibility'],
    ['محرر الإيموجيات المتحركة المخصصة (Telegram Custom Emojis + استيراد الحزم)','Custom Telegram emoji editor'],
    ['محرر الستيكرز التفاعلية للبوت (Stickers + استيراد حزم)','Telegram sticker editor'],
    ['معرض الاستايلات الجاهزة (اضغط على أي استايل للمعاينة الفورية)','Theme presets'],
    ['شاشة معاينة لايف للبوت','Bot preview'],
    ['تدريب قراءة الإيصالات والتحويلات (صفحة الأدمن فقط 🔒)','Receipt reading rules (admin only)'],
    ['رفع صورة نموذج إيصال واختبار القراءة الحية','Upload a sample receipt to test parsing'],
    ['حفظ قاعدة / نموذج تدريب جديد للبوت','Save a receipt parsing rule'],
    ['نماذج التدريب المحفوظة (تُستخدم تلقائياً مع كل إيصال)','Saved receipt rules'],
    ['مركز نمو قناة تيليجرام (Telegram Growth Center)','Telegram growth'],
    ['اقتراحات النشر الذكية بالـ AI (تتجدد تلقائياً للجروب والـ Bot)','AI-assisted publishing suggestions'],
    ['إعدادات وقواعد نظام الإحالة الموثق','Referral configuration'],
    ['إنشاء استطلاع رأي أو حملة أزرار تفاعلية للقناة','Channel poll or button campaign'],
    ['إنشاء سحب / مسابقة موثقة بالعضوية','Membership-verified giveaway'],
    ['التحكم الإداري بنقاط الولاء والمكافآت','Loyalty rewards administration'],
    ['محافظ نقاط العملاء الأعلى','Top loyalty balances'],
    ['سجل حركات النقاط','Points history'],
    ['مجدول منشورات وحملات قناة تيليجرام','Telegram campaign schedule'],
    ['سجل الخدمات المسحوبة من المزود (Provider Pulls)','Provider service imports'],
    ['سحب وإضافة خدمات من أي بوت عبر API','Import services through API'],
    ['ربط وسحب الخدمات من بوت خارجي','Connect external bot'],
    ['اختر الخدمات لإضافتها إلى بوتك','Choose services to import'],
    ['البوتات والمصادر المتصلة (مزامنة كل دقيقة)','Connected bots and sources'],
    ['الخدمات المستوردة والمضافة في بوتك (مستقلة عن الموزع الأساسي)','Imported bot services']
  ];
  const headMap=Object.fromEntries(headingPairs);
  // Static page headings only, not data rows or customer-provided names.
  for(const h of app.querySelectorAll('.section:not(#tab-master) > h2,.section:not(#tab-master) h3,.section:not(#tab-master) h4,.section:not(#tab-master) h2')){
    if(h.children.length||h.hasAttribute('data-ws-ar')||h.closest('table'))continue;
    const label=h.textContent.replace(/^[\p{Extended_Pictographic}\p{Emoji_Component}\uFE0F\u200D]+\s*/u,'').trim().replace(/\s+/g,' ');
    if(headMap[label]){h.dataset.wsAr=label;h.dataset.wsEn=headMap[label];h.textContent=tr(label,headMap[label]);}
  }
  const reverse = Object.fromEntries(Object.entries(phrases).map(([a,b])=>[b,a]));
  function translateText(el) {
    const walk=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);
    let node;
    while((node=walk.nextNode())){
      if(!node.parentElement || node.parentElement.closest('script,style,textarea,code,[data-ws-ar]'))continue;
      const old=node.textContent.trim();
      const next=(en()?phrases:reverse)[old];
      if(next)node.textContent=node.textContent.replace(old,next);
    }
  }
  function applyLocale(){
    document.querySelectorAll('[data-ws-ar][data-ws-en]').forEach(e=>{const content=en()?e.dataset.wsEn:e.dataset.wsAr;if(e.textContent!==content)e.textContent=content;});
    Object.entries(labels).forEach(([id,[ar,english]])=>{
      const e=$(id); if(!e)return;const title=tr(ar,english);e.setAttribute('aria-label',title);e.title=title;
    });
    routeButtons.forEach(button=>{const title=routeTitle(button.dataset.ccKey);button.title=title;button.setAttribute('aria-label',title);});
    for(const btn of document.querySelectorAll('#wsMobileNav button'))btn.setAttribute('aria-label',btn.querySelector('span').textContent);
    ['wsLoginLanguage','wsLanguage'].forEach(id=>{const el=$(id);if(el){el.textContent=tr('English','العربية');el.setAttribute('aria-label',el.textContent);}});
    const loginTheme=$('wsLoginTheme'),profileTheme=$('wsProfileTheme');
    const nextTheme=root.dataset.theme==='dark'?tr('الوضع النهاري','Light mode'):tr('الوضع الليلي','Dark mode');
    if(loginTheme)loginTheme.textContent=nextTheme;
    if(profileTheme)profileTheme.textContent=nextTheme;
    if($('gateKeyInput'))$('gateKeyInput').placeholder=tr('مفتاح الإدارة','Admin key');
    if($('gateApiInput'))$('gateApiInput').placeholder=tr('عنوان السيرفر (اختياري)','Server URL (optional)');
    if($('ccSearch'))$('ccSearch').placeholder=tr('ابحث في الأقسام والطلبات…','Search sections and orders…');
    if($('wsTransferQuery'))$('wsTransferQuery').placeholder=tr('المرجع، المرسل، المزوّد','Reference, sender, provider');
    if($('neonCollapse'))$('neonCollapse').setAttribute('aria-label',app.classList.contains('neon-collapsed')?tr('توسيع القائمة','Expand sidebar'):tr('طي القائمة','Collapse sidebar'));
    const eye=document.querySelector('#adminAuthGate .vx-auth-eye');
    if(eye){const toggle=eye.getAttribute('aria-pressed')==='true'?tr('إخفاء المفتاح','Hide key'):tr('إظهار المفتاح','Show key');eye.title=toggle;eye.setAttribute('aria-label',toggle);}
    translateText($('ssV3Top'));translateText(nav);
    document.querySelectorAll('#adminWrap table.ws-card-table thead').forEach(t=>translateText(t));
    document.querySelectorAll('#adminWrap .ss-workspace-page[dir]').forEach(e=>e.removeAttribute('dir'));
    updateRoute(activeRoute());
    updateSnapshot();
    decorateTables();
  }
  function updateRoute(name){
    if($('ccCrumb'))$('ccCrumb').textContent=routeTitle(name);
    const heading=$('tab-'+name)?.querySelector('.cc-page-head h2');
    if(heading){
      heading.textContent=routeTitle(name);
      const captions={
        deposits:['راجع الطلبات غير المحسومة وسجل الشحن قبل استخدام أدوات التحقق.','Review unresolved requests and the recharge ledger before using verification tools.'],
        real_transfers:['أدلة الاستلام والاعتماد المالي وسجل التدقيق في مساحة واحدة.','Incoming evidence, financial credits and audit records in one workspace.'],
        orders:['تتبّع الطلبات من المتجر وبوت تيليجرام.','Track orders from the website and Telegram bot.'],
        users:['ابحث عن العميل وراجع رصيده وطلباته قبل أي تعديل.','Find a customer and review their balance and orders before adjustments.'],
        gateway_test:['بيئة اختبار منفصلة. لا تُعد التحويلات هنا رصيدًا حقيقيًا.','Isolated test environment. Transfers here are not real customer credit.'],
        bot_studio:['راجع المسودة والمعاينة قبل النشر على البوت.','Review drafts and previews before publishing to the bot.'],
        security:['أدر وصول المشرفين وإعدادات الحماية الحالية.','Manage administrator access and existing security settings.']
      };
      const cap=captions[name];let p=heading.parentElement.querySelector('.ws-page-caption');
      if(cap){if(!p){p=localized('p',cap[0],cap[1],'ws-page-caption');heading.after(p);}else p.textContent=tr(...cap);}
    }
    document.querySelectorAll('#wsMobileNav button').forEach(b=>{
      const page=b.dataset.wsRoute;
      const primary=['master','orders','users','deposits'];
      const highlight=page===name||(page==='more'&&!primary.includes(name));
      if(highlight)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');
    });
  }
  ['wsLanguage','wsLoginLanguage'].forEach(id=>$(id)?.addEventListener('click',()=>window.toggleAdminLang?.()));
  ['wsLoginTheme','wsProfileTheme'].forEach(id=>$(id)?.addEventListener('click',()=>window.applyAdminTheme?.(root.dataset.theme==='dark'?'light':'dark')));
  new MutationObserver(applyLocale).observe(root,{attributes:true,attributeFilter:['lang','dir','data-theme']});
  $('wsServerToggle')?.addEventListener('click',()=>{
    const input=$('gateApiInput');if(!input)return;
    const open=input.style.display==='none';
    input.style.display=open?'block':'none';
    $('wsServerToggle').setAttribute('aria-expanded',String(open));if(open)input.focus();
  });
  document.querySelector('#adminAuthGate .vx-auth-eye')?.addEventListener('click',()=>requestAnimationFrame(applyLocale));
  let signingIn=false;
  window.wsSignIn=async function(){
    if(signingIn)return;
    signingIn=true;
    const btn=$('wsSignIn'),err=$('authGateErr'),input=$('gateKeyInput');
    if(btn){btn.disabled=true;btn.setAttribute('aria-busy','true');btn.textContent=tr('جاري التحقق…','Signing in…');}
    if(err){err.dataset.busy='true';err.setAttribute('role','status');}
    try {await window.unlockWithGateKey();}
    catch(_){if(err){err.textContent=tr('تعذر الاتصال. حاول مرة أخرى.','Unable to connect. Try again.');err.style.display='block';}}
    finally{
      signingIn=false;
      if(btn){btn.disabled=false;btn.removeAttribute('aria-busy');btn.textContent=tr(btn.dataset.wsAr,btn.dataset.wsEn);}
      if(err){delete err.dataset.busy;if($('adminAuthGate').style.display!=='none'&&err.style.display!=='none') {err.setAttribute('role','alert');input?.setAttribute('aria-invalid','true');}}
    }
  };
  $('gateKeyInput')?.addEventListener('input',()=> $('gateKeyInput')?.removeAttribute('aria-invalid'));

  /* Mobile: one toolbar, a dedicated drawer and bottom navigation. */
  const top=$('ssV3Top'),search=$('ccSearch'),trigger=$('wsSearchToggle');
  function searchOpen(open,focus=true){
    if(!mobile.matches)return;
    top.classList.toggle('ws-search-open',open);trigger.setAttribute('aria-expanded',String(open));
    if(open&&focus)search.focus();
    if(!open){$('ccSearchResults').hidden=true;search.value='';if(focus)trigger.focus();}
  }
  trigger?.addEventListener('click',()=>searchOpen(!top.classList.contains('ws-search-open')));
  document.addEventListener('keydown',e=>{
    if(mobile.matches&&(e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&app.style.display!=='none'){
      e.preventDefault();searchOpen(true);
    }
    if(e.key==='Escape'&&top.classList.contains('ws-search-open'))searchOpen(false);
  });
  $('wsMobileDate')?.addEventListener('change',e=>{const val=e.target.value;$('neonDate').value=val;window.ssV3Period?.(val);});
  $('neonDate')?.addEventListener('change',e=>{$('wsMobileDate').value=e.target.value;});
  let drawerTrigger=null;
  const previousMenu=window.ssV3Menu;
  function drawer(open){
    if(open && mobile.matches){
      drawerTrigger=document.activeElement;
      previousMenu?.(true);
      nav.setAttribute('role','dialog');nav.setAttribute('aria-modal','true');
      [$('wsMainContent'),$('ssV3Top'),$('wsMobileNav')].forEach(e=>{if(e)e.inert=true;});
      $('wsDrawerClose')?.focus();
    } else {
      const wasOpen=app.classList.contains('cc-menu-open');
      previousMenu?.(false);
      nav.removeAttribute('role');nav.removeAttribute('aria-modal');
      [$('wsMainContent'),$('ssV3Top'),$('wsMobileNav')].forEach(e=>{if(e)e.inert=false;});
      if(wasOpen&&drawerTrigger?.isConnected)drawerTrigger.focus({preventScroll:true});
      drawerTrigger=null;
    }
  }
  window.ssV3Menu=drawer;
  $('wsDrawerClose')?.addEventListener('click',()=>drawer(false));
  nav.addEventListener('keydown',e=>{
    if(e.key!=='Tab'||nav.getAttribute('aria-modal')!=='true')return;
    const focusable=[...nav.querySelectorAll('button,summary,a[href]')].filter(x=>!x.disabled&&x.getClientRects().length);
    if(!focusable.length)return;
    if(e.shiftKey&&document.activeElement===focusable[0]){e.preventDefault();focusable.at(-1).focus();}
    else if(!e.shiftKey&&document.activeElement===focusable.at(-1)){e.preventDefault();focusable[0].focus();}
  });
  mobile.addEventListener('change',()=>{drawer(false);top.classList.remove('ws-search-open');trigger.setAttribute('aria-expanded','false');});
  let groupSnapshot=null;
  const collapse=$('neonCollapse');
  function applyCollapse(){
    if(!collapse)return;
    const collapsed=app.classList.contains('neon-collapsed');
    collapse.setAttribute('aria-expanded',String(!collapsed));
    const groups=[...nav.querySelectorAll('.cc-nav-group')];
    if(collapsed&&!groupSnapshot){groupSnapshot=groups.map(d=>d.open);groups.forEach(d=>d.open=true);}
    if(!collapsed&&groupSnapshot){groups.forEach((d,i)=>d.open=groupSnapshot[i]);groupSnapshot=null;}
    collapse.title=collapsed?tr('توسيع القائمة','Expand sidebar'):tr('طي القائمة','Collapse sidebar');
    collapse.setAttribute('aria-label',collapse.title);
  }
  collapse?.addEventListener('click',applyCollapse);
  const originalNavigate=window.ssV3Navigate;
  window.ssV3Navigate=function(name){
    const result=originalNavigate?.(name);
    if(name!=='nora')searchOpen(false,false);
    const group=routeButtons.find(b=>b.dataset.ccKey===name)?.closest('details');
    if(group)group.open=true;
    updateRoute(activeRoute());
    return result;
  };
  const originalSelect=window.ssV3Select;
  window.ssV3Select=function(name){
    const result=originalSelect?.(name);
    updateRoute(name);updateSnapshot(name);
    return result;
  };

  /* Read-only provenance: successful fetch time is distinct from server sync.
     No synthetic "online" state and no new polling. */
  let available=Boolean(window._wsLastFetch);
  let stale=false;
  function updateSnapshot(name=activeRoute()){
    const badge=$('wsSnapshotStatus');if(!badge)return;
    const isSandbox=name==='gateway_test';
    const isPreview=location.hostname.endsWith('.pages.dev')&&location.hostname!=='smartservicesbot.pages.dev';
    badge.dataset.state=(isSandbox||window.__SMARTSERVICE_PREVIEW_FIXTURE__)?'sandbox':available?(stale?'stale':'live'):'loading';
    const wording=window.__SMARTSERVICE_PREVIEW_FIXTURE__?tr('معاينة ببيانات اختبارية فقط — لا اتصال مالي','Fixture preview only — no financial connection'):isSandbox?tr('بيئة الاختبار المعزولة','Isolated sandbox'):
      available?(stale?tr('غير متصل — آخر بيانات محمّلة','Disconnected — last loaded snapshot'):
        isPreview?tr('معاينة الواجهة · بيانات من السيرفر بعد تسجيل الدخول','Preview UI · authenticated server data'):tr('بيانات السيرفر بعد تسجيل الدخول','Authenticated server data')):
        tr('بانتظار الاتصال بالسيرفر','Waiting for server');
    $('wsSnapshotText').textContent=wording;
    const time=$('wsSnapshotTime');time.textContent='';
    if(!isSandbox&&!window.__SMARTSERVICE_PREVIEW_FIXTURE__&&available&&Number.isFinite(window._wsLastFetch)){
      const date=new Date(window._wsLastFetch);
      time.dateTime=date.toISOString();
      time.textContent=tr('آخر تحميل ناجح: ','Last successful fetch: ')+new Intl.DateTimeFormat(en()?'en-GB':'ar-EG',{dateStyle:'short',timeStyle:'short',timeZone:'Africa/Cairo'}).format(date);
    }else time.removeAttribute('datetime');
  }
  window.wsRecordFetch=function(){available=true;stale=false;updateSnapshot();};
  const previousOffline=window.ssLiveViewOffline;
  if(previousOffline)window.ssLiveViewOffline=function(lock){
    previousOffline(lock);stale=!lock;
    if(lock){available=false;window._wsLastFetch=null;}
    updateSnapshot();
  };
  // Derive the toolbar's accessible text from the existing health controller.
  const conn=$('neonLive');
  if(conn){
    const sync=()=>{const state=conn.dataset.state||'offline';const actual=state==='online'?tr('البوت متصل','Bot connection verified'):state==='degraded'?tr('السيرفر متصل، البوت غير متاح','Server reachable, bot unavailable'):tr('الاتصال غير مؤكد','Connection not verified');conn.setAttribute('aria-label',actual);conn.title=actual;};
    new MutationObserver(sync).observe(conn,{attributes:true,attributeFilter:['data-state']});sync();
  }

  /* Recompose finance tools around the actual review queue. Original elements,
     form IDs and payment actions are moved as nodes, never cloned or replaced. */
  function groupNodes(parent,before,ar,english,nodes,open=false){
    const valid=nodes.filter(node=>node&&node.parentElement===parent);
    if(!valid.length)return null;
    const details=document.createElement('details');details.className='ws-subsection';details.open=open;
    details.append(localized('summary',ar,english));
    parent.insertBefore(details,before||null);details.append(...valid);return details;
  }
  function organizeDeposits(){
    const page=$('tab-deposits'),body=$('depBody'),ledger=$('ledgerBody')?.parentElement;
    if(!page||!body||body.parentElement!==page)return;
    const heading=body.previousElementSibling;
    if(heading?.tagName!=='H3')return;
    const children=[...page.children],first=children[0],start=children.indexOf(heading);
    const secondary=children.slice(1,start);
    const queue=document.createElement('section');queue.className='ws-payment-queue';queue.setAttribute('aria-labelledby','wsPendingHeading');
    heading.id='wsPendingHeading';heading.dataset.wsAr='طلبات الشحن للمراجعة';heading.dataset.wsEn='Recharge requests for review';
    queue.append(heading,body);first.after(queue);
    if(ledger?.parentElement===page)queue.after(ledger);
    groupNodes(page,null,'مصادر الاستلام وأدوات التحقق','Receiving sources and verification tools',secondary,false);
  }
  function organizeTransfers(){
    const page=$('tab-real_transfers'),obs=$('rpObservedTbody')?.closest('.table-wrap'),credits=$('rpCreditsTbody')?.closest('.table-wrap');
    if(!obs||!credits||obs.parentElement!==page)return;
    const filter=$('wsTransferQuery').closest('.ws-payment-filter'),heading=filter.previousElementSibling;
    const creditHeading=credits.previousElementSibling;
    const metric=page.querySelector('.ss-kpi-grid'),audit=$('rpAuditTbody')?.closest('details');
    if(!metric||!heading||!creditHeading)return;
    const children=[...page.children],first=children.indexOf(metric)+1,stop=children.indexOf(heading);
    const settings=children.slice(first,stop);
    const operations=document.createElement('section');operations.className='ws-content-block';
    metric.after(operations);operations.append(heading,filter,obs,creditHeading,credits);
    if(audit?.parentElement===page)operations.after(audit);
    groupNodes(page,null,'إعدادات الربط والأمان وحالة المحرك','Gateway, security and engine configuration',settings,false);
  }
  organizeDeposits();organizeTransfers();
  // Each primary business section gets a coherent content rhythm; retain bespoke
  // editors and nested status/transaction elements rather than blanket recoloring.
  for(const section of app.querySelectorAll('.saas-main > .section:not(#tab-master)')){
    for(const child of section.children){
      if(child.tagName==='DIV'&&child.style.background&&child.style.border&&
        !child.matches('.row,.ss-kpi-grid,.grid,.table-wrap,.cc-table-wrap,.customer-table,.neon-metrics,.ws-payment-filter'))child.classList.add('ws-content-block');
    }
  }
  const studio=$('bsStickyPrev');
  if(studio)studio.prepend(localized('p','معاينة توضيحية ببيانات مثال، وليست رصيد عميل حقيقي.','Illustrative preview with sample data, not a real customer balance.','ws-demo-label'));
  function tableLabel(table,i){return table.querySelectorAll('thead th')[i]?.textContent.trim()||'';}
  const targets=[
    ['rpObservedTbody',[0,3,6],6,true],['rpCreditsTbody',[0,3,5],5,false],
    ['rpAuditTbody',[0,1,4],4,false],['usrBody',null,null,false],['ccOrderRows',[0,3,4],4,false]
  ];
  let renderingTables=false;
  function decorateTables(){
    if(renderingTables)return;
    renderingTables=true;
    try{
      for(const [id,primary,status,copy] of targets){
        const tbody=$(id);const table=tbody?.closest('table');if(!table)continue;
        table.classList.add('ws-card-table');table.setAttribute('role','table');
        table.querySelector('thead')?.setAttribute('role','rowgroup');tbody.setAttribute('role','rowgroup');
        table.querySelectorAll('thead th').forEach(th=>{th.setAttribute('role','columnheader');th.setAttribute('scope','col');});
        for(const row of tbody.querySelectorAll(":scope > tr")){
          row.setAttribute('role','row');
          const cells=[...row.children].filter(cell=>cell.matches("td,th"));cells.forEach((cell,index)=>{
            cell.setAttribute('role','cell');cell.dataset.wsLabel=tableLabel(table,index);
            cell.classList.toggle('ws-detail-cell',!!primary&&cells.length>1&&!primary.includes(index));
            if(index===status)cell.dataset.wsStatus='true';
          });
          if(cells.length<=1)continue;
          if(copy&&!cells[0].querySelector('.ws-copy-reference')){
            const ref=cells[0].querySelector('code')?.textContent?.trim();
            if(ref&&ref!=='—'){
              const button=localized('button','نسخ المرجع','Copy reference','ws-copy-reference');button.type='button';
              button.addEventListener('click',async()=>{
                try{await navigator.clipboard.writeText(ref);window.toast?.(tr('تم نسخ المرجع','Reference copied'));}
                catch{window.toast?.(tr('تعذر النسخ؛ حدد المرجع وانسخه.','Could not copy; select the reference and copy it.'),true);}
              });cells[0].append(button);
            }
          }
          if(primary&&status!==null&&cells[status]&&!cells[status].querySelector('.ws-row-toggle')){
            const btn=localized('button','عرض التفاصيل','Show details','ws-row-toggle');btn.type='button';btn.setAttribute('aria-expanded','false');
            btn.addEventListener('click',()=>{const expanded=row.dataset.wsExpanded!=='true';row.dataset.wsExpanded=String(expanded);btn.setAttribute('aria-expanded',String(expanded));Object.assign(btn.dataset,translate(expanded?'إخفاء التفاصيل':'عرض التفاصيل',expanded?'Hide details':'Show details'));btn.textContent=tr(btn.dataset.wsAr,btn.dataset.wsEn);});cells[status].append(btn);
          }
        }
      }
      filterTransfers();
    }finally{renderingTables=false;}
  }
  function filterTransfers(){
    const rows=[...($('rpObservedTbody')?.querySelectorAll(':scope > tr')||[])].filter(row=>row.hasAttribute('data-ws-recon'));
    const query=($('wsTransferQuery')?.value||'').toLowerCase().trim(),status=$('wsTransferState')?.value||'';
    let count=0;
    rows.forEach(row=>{const yes=(!status||row.dataset.wsRecon===status)&&(!query||row.textContent.toLowerCase().includes(query));row.hidden=!yes;if(yes)count++;});
    const out=$('wsTransferCount');
    if(out)out.textContent=rows.length?tr(`${count} من ${rows.length} في السجل المحمّل`,`${count} of ${rows.length} loaded`):tr('بانتظار السجل أو لا توجد نتائج','Awaiting records or no results');
  }
  $('wsTransferQuery')?.addEventListener('input',filterTransfers);
  $('wsTransferState')?.addEventListener('change',filterTransfers);
  // Observe incoming row replacement, not the entire dashboard, and not
  // visibility changes. No timers, no extra API calls.
  for(const [id] of targets){
    const node=$(id);if(node)new MutationObserver(records=>{if(records.some(r=>[...r.addedNodes].some(n=>n.nodeType===1&&n.tagName==='TR')))decorateTables();}).observe(node,{childList:true});
  }
  applyLocale();applyCollapse();
})();
