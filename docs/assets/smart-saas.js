/* ============================================================================
 * SmartService — Single Unified SaaS Controller (smart-saas.js v1)
 * - Dashboard theme controls
 * - Honest live connection & proxy status monitor (ZERO fake Online/100% states)
 * - Notification Center popover with live unread count
 * - Real 27-Governorate Egypt Choropleth Map (confirmed addresses only, zero IP guessing)
 * - Filterable Live Activity Center + Executive KPIs
 * - ONE compact floating Nora AI widget (hidden on Auth Gate)
 * ============================================================================ */
(() => {

  let mapDataset = null;
  let mapDatasetPromise = null;
  let lastAnalytics = null;
  let selectedGovCode = '';
  let geoZoom = 1;
  let geoAuthenticated = false;
  const geoEnglish = () => document.documentElement.lang.toLowerCase().startsWith('en');
  const geoT = (ar,en) => geoEnglish() ? en : ar;
  const geoName = row => geoEnglish() ? (row.en || row.ar) : (row.ar || row.en);
  const geoN = n => window.SSFinanceModel?.formatNumber(n,geoEnglish()) ?? (n === null || n === undefined || n === '' || typeof n === 'boolean' || !Number.isFinite(Number(n)) ? '—' : Number(n).toLocaleString(geoEnglish()?'en-GB':'ar-EG-u-nu-latn',{maximumFractionDigits:2}));
  const geoMoney = n => window.SSFinanceModel?.formatMoney(n,geoEnglish()) ?? (geoN(n)==='—'?'—':geoN(n)+geoT(' ج.م',' EGP'));
  let requestId = 0;
  let activityFilter = 'all';
  let lastActivityItems = [];

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ));
  const fmtNum = (n) => {
    const v = Number(n);
    return Number.isFinite(v) ? v.toLocaleString(geoEnglish()?'en-GB':'ar-EG-u-nu-latn', { maximumFractionDigits: 2 }) : '—';
  };

  function applyTheme(mode, remember = true) {
    window.applyAdminTheme(mode, remember);
  }

  function choroScale() {
    // SVG and legend follow theme changes without refetching data or losing focus.
    return [0, 1, 2, 3, 4].map(i => `var(--ss-choro-${i})`);
  }

  function colorForValue(val, maxVal, scale) {
    if (!val || val <= 0 || maxVal <= 0) return scale[0];
    const r = val / maxVal;
    if (r >= 0.75) return scale[4];
    if (r >= 0.45) return scale[3];
    if (r >= 0.2) return scale[2];
    return scale[1];
  }

  /* ---------------- Honest Connection Indicators ---------------- */
  function setConnBadge(el, state, text) {
    if (!el) return;
    el.dataset.state = state;
    const sp = el.querySelector('span');
    if (sp) sp.textContent = text;
    else el.textContent = text;
  }

  let _healthInFlight = false;
  let _lastHealthAt = 0;

  async function checkLiveConnections(force = false) {
    const livePill = document.getElementById('neonLive');
    const syncPill = document.getElementById('ssSyncStamp');
    const botBadge = document.getElementById('tgBotLiveBadge');
    const priceBadge = document.getElementById('liveSyncPriceBadge');
    const noraSt = document.getElementById('aiDrwStatus');

    const gate = document.getElementById('adminAuthGate');
    const gateOpen = gate && getComputedStyle(gate).display !== 'none';
    if (gateOpen) {
      setConnBadge(livePill, 'offline', 'غير متصل');
      setConnBadge(syncPill, 'offline', 'آخر مزامنة: غير متصل');
      if (botBadge) { botBadge.className = 'badge badge-muted'; botBadge.textContent = 'غير مفحوص'; }
      if (priceBadge) { priceBadge.className = 'badge badge-muted'; priceBadge.textContent = 'بانتظار الاتصال'; }
      if (noraSt) noraSt.textContent = '● حالة الاتصال: غير مفحوص';
      return;
    }

    if (typeof window.api !== 'function') {
      setConnBadge(livePill, 'offline', 'غير متصل');
      setConnBadge(syncPill, 'offline', 'آخر مزامنة: غير متصل');
      if (botBadge) { botBadge.className = 'badge badge-muted'; botBadge.textContent = 'غير مفحوص'; }
      if (priceBadge) { priceBadge.className = 'badge badge-muted'; priceBadge.textContent = 'بانتظار الاتصال'; }
      if (noraSt) noraSt.textContent = '● غير متصل';
      return;
    }

    const now = Date.now();
    if (_healthInFlight || (!force && _lastHealthAt && (now - _lastHealthAt) < 4000)) return;
    _healthInFlight = true;
    try {
      const r = await window.api('/admin/api/noor-health');
      _lastHealthAt = Date.now();
      window.ssPremiumBotHealth?.(typeof r?.telegram==='boolean'?r.telegram:null);
      if (r && r.telegram === true) {
        setConnBadge(livePill, 'online', 'متصل (حي)');
        if (syncPill) {
          const stTxt = (window.STATE && window.STATE.last_sync_at) || '';
          setConnBadge(syncPill, 'online', stTxt ? `آخر مزامنة: ${stTxt}` : 'آخر مزامنة: متصل (حي)');
        }
        if (botBadge) { botBadge.className = 'badge badge-success'; botBadge.textContent = 'متصل بالبوت'; }
        if (priceBadge) { priceBadge.className = 'badge badge-success'; priceBadge.textContent = 'متزامن مع البوت والموقع'; }
        if (noraSt) noraSt.textContent = '● متصل بالسيرفر';
      } else if (r && r.telegram === false) {
        setConnBadge(livePill, 'degraded', 'السيرفر متصل · البوت غير متاح');
        if (botBadge) { botBadge.className = 'badge badge-warn'; botBadge.textContent = 'البوت غير متصل'; }
        if (priceBadge) { priceBadge.className = 'badge badge-warn'; priceBadge.textContent = 'السيرفر متصل · البوت غير متاح'; }
        if (noraSt) noraSt.textContent = '● السيرفر متصل · البوت غير متاح';
      } else {
        setConnBadge(livePill, 'offline', 'غير متصل');
        if (botBadge) { botBadge.className = 'badge badge-muted'; botBadge.textContent = 'غير مفحوص'; }
        if (noraSt) noraSt.textContent = '● غير متصل';
      }
    } catch (_) {
      _lastHealthAt = Date.now();
      window.ssPremiumBotHealth?.(null);
      setConnBadge(livePill, 'offline', 'السيرفر غير متصل');
      if (botBadge) { botBadge.className = 'badge badge-danger'; botBadge.textContent = 'تعذر الاتصال'; }
      if (priceBadge) { priceBadge.className = 'badge badge-danger'; priceBadge.textContent = 'تعذر الاتصال بالسيرفر'; }
      if (noraSt) noraSt.textContent = '● تعذر الاتصال';
    } finally {
      _healthInFlight = false;
    }
  }

  /* ---------------- Notification Center ---------------- */
  function renderNotifications(state) {
    const badge = document.getElementById('ssNotifBadge');
    const list = document.getElementById('ssNotifList');
    if (!badge || !list) return;
    const items = [];
    const alerts = Array.isArray(state?.smart_alerts) ? state.smart_alerts : [];
    for (const a of alerts.slice(0, 8)) {
      items.push({ title: a.title || a.message || 'تنبيه نظام', nav: a.tab || 'monitoring' });
    }
    const st = state?.stats || {};
    if (Number(st.pending_deposits || 0) > 0) {
      items.push({ title: `${st.pending_deposits} طلب شحن بانتظار المراجعة`, nav: 'deposits' });
    }
    if (Number(st.orders_pending || 0) > 0) {
      items.push({ title: `${st.orders_pending} طلب مفتوح`, nav: 'orders' });
    }
    badge.textContent = String(items.length);
    badge.hidden = items.length === 0;
    if (!items.length) {
      list.innerHTML = '<div class="ss-empty-mini">لا توجد تنبيهات نشطة حالياً.</div>';
      return;
    }
    list.innerHTML = items.map((it) =>
      `<button type="button" class="ss-notif-item" data-nav="${esc(it.nav)}">${esc(it.title)}</button>`
    ).join('');
    list.querySelectorAll('[data-nav]').forEach((b) => {
      b.addEventListener('click', () => {
        document.getElementById('ssNotifPop').hidden = true;
        if (typeof window.ssV3Navigate === 'function') window.ssV3Navigate(b.dataset.nav);
      });
    });
  }

  /* ---------------- Executive KPIs & Live Activity ---------------- */
  function updateExecKpis(state) {
    if (!state) return;
    const st = state.stats || {};
    const an = state.geo_analytics || lastAnalytics;
    const totals = an?.totals || {};

    const aovEl = document.getElementById('ssKpiAov');
    if (aovEl) aovEl.textContent = st.aov !== undefined && st.aov !== null ? `${fmtNum(st.aov)} EGP` : '—';

    const convEl = document.getElementById('ssKpiConv');
    const convSub = document.getElementById('ssKpiConvSub');
    if (convEl) {
      if (st.conversion_rate !== null && st.conversion_rate !== undefined && Number.isFinite(Number(st.conversion_rate))) {
        convEl.textContent = `${fmtNum(st.conversion_rate)}%`;
        if (convSub) convSub.textContent = `من ${fmtNum(st.visits_total || 0)} زيارة مسجّلة`;
      } else {
        convEl.textContent = 'غير متاح';
        if (convSub) convSub.textContent = 'لا توجد بيانات زيارات كافية';
      }
    }

    const srcEl = document.getElementById('ssKpiSources');
    const srcSub = document.getElementById('ssKpiSourcesSub');
    if (srcEl) {
      const webO = Number(st.website_orders ?? totals.website_orders ?? 0);
      const botO = Number(st.bot_orders ?? totals.bot_orders ?? 0);
      srcEl.textContent = `${fmtNum(webO)} / ${fmtNum(botO)}`;
      if (srcSub) srcSub.textContent = `موقع: ${webO} • بوت: ${botO}`;
    }

    const covEl = document.getElementById('ssKpiGovCov');
    const covSub = document.getElementById('ssKpiGovCovSub');
    if (covEl) {
      const loc = Number(totals.located_orders || 0);
      const tot = Number(totals.orders || 0);
      covEl.textContent = tot > 0 ? `${Math.round((loc / tot) * 100)}%` : '—';
      if (covSub) covSub.textContent = tot > 0 ? `${loc} مؤكد • ${Number(totals.unknown_orders || 0)} غير محدد` : 'لا توجد طلبات مسجّلة';
    }

    const syncPill = document.getElementById('ssSyncStamp');
    if (syncPill && (state.last_sync_at || st.last_sync_at)) {
      setConnBadge(syncPill, 'online', `آخر مزامنة: ${state.last_sync_at || st.last_sync_at}`);
    }
    const priceBadge = document.getElementById('liveSyncPriceBadge');
    if (priceBadge && state.last_sync_at) {
      priceBadge.className = 'badge badge-success';
      priceBadge.textContent = `متزامن (${state.last_sync_at.slice(11, 16)})`;
    }

    renderLiveActivity(state.live_activity || []);
    renderNotifications(state);
  }

  function classifyActivity(item) {
    const txt = String(item?.text || item?.message || item?.type || '').toLowerCase();
    if (/order|طلب|شراء|تسليم/.test(txt)) return 'order';
    if (/pay|دفع|شحن|رصيد|فودافون|إنستاباي|محفظ|transfer|wallet/.test(txt)) return 'payment';
    return 'bot';
  }

  function renderLiveActivity(items) {
    lastActivityItems = Array.isArray(items) ? items : [];
    const el = document.getElementById('ssActList');
    if (!el) return;
    const filtered = lastActivityItems.filter((it) => activityFilter === 'all' || classifyActivity(it) === activityFilter);
    if (!filtered.length) {
      el.innerHTML = '<div class="ss-empty-mini">لا توجد أحداث مباشرة مطابقة حالياً.</div>';
      return;
    }
    el.innerHTML = filtered.slice(0, 18).map((it) => {
      const msg = typeof it === 'string' ? it : (it.text || it.message || '');
      const ts = typeof it === 'object' ? (it.time || it.date || '') : '';
      return `<div class="ss-act-row"><span>${esc(msg)}</span><small class="ss-muted ss-num">${esc(ts)}</small></div>`;
    }).join('');
  }

  /* ---------------- 27-Governorate Egypt Choropleth Map ---------------- */
  async function loadDataset() {
    if (mapDataset) return mapDataset;
    if (!mapDatasetPromise) {
      mapDatasetPromise = fetch('./assets/egypt-governorates.json', { cache: 'force-cache' })
        .then(res => res.ok ? res.json() : null)
        .then(data => (mapDataset = data))
        .catch(() => null)
        .finally(() => { mapDatasetPromise = null; });
    }
    return mapDatasetPromise;
  }

  function navigateToOrdersForGov(code) {
    window.showOrderSubset('',code);
  }

  function renderDetailPanel(row) {
    const box = document.getElementById('ssGovDetailPanel');
    if (!box) return;
    if (!row) {
      box.textContent=geoT('اختر محافظة من الخريطة لعرض الإحصائيات المؤكدة داخل الطلب.','Select a governorate to view confirmed order statistics.');
      return;
    }
    const src = row.sources || {};
    const names=[['website',geoT('الموقع','Website')],['telegram_bot',geoT('البوت','Bot')],['reseller_api',geoT('الموزعين','Resellers')],['external_manual',geoT('خارجي','External')]];
    const details=[ [geoT('قيمة الطلبات','Order value'),geoMoney(row.revenue)], [geoT('متوسط الطلب','Avg. order value'),geoMoney(row.aov)], [geoT('العملاء','Customers'),geoN(row.customers)], [geoT('الطلبات المكتملة','Completed orders'),geoN(row.completed_orders)] ];
    box.innerHTML =
      `<div class="ss-gdp-head"><div><h4>${esc(geoName(row))}</h4><small>${geoN(row.sales_pct)}% ${geoT('من إجمالي قيمة الطلبات','of total order value')}</small></div><span>${geoN(row.orders)} ${geoT('طلب','orders')}</span></div>
      <div class="ss-gdp-grid">${details.map(([name,value])=>`<div class="ss-gdp-stat"><small>${esc(name)}</small><strong>${esc(value)}</strong></div>`).join('')}</div>
      <div class="ss-src-legend">${names.filter(([key])=>Object.hasOwn(src,key)).map(([key,name])=>`<span>${esc(name)}: ${geoN(src[key])}</span>`).join('')}</div>
      <button type="button" class="ss-gdp-cta" id="ssGovViewOrdersBtn">${geoT('عرض طلبات','View orders in')} ${esc(geoName(row))}</button>`;
    document.getElementById('ssGovViewOrdersBtn')?.addEventListener('click', () => navigateToOrdersForGov(row.code));
  }

  function applyGeoZoom() {
    const svg=document.querySelector('#ssEgyptSvgHost svg');
    if(!svg || !mapDataset) return;
    const [x,y,w,h]=(mapDataset.viewBox||'0 0 1000 888').split(/\s+/).map(Number);
    const loc = mapDataset.governorates.find(g=>g.code===selectedGovCode);
    const cx=loc ? loc.cx : x+w/2, cy=loc ? loc.cy : y+h/2;
    const zw=w/geoZoom,zh=h/geoZoom;
    const zx=Math.max(x,Math.min(x+w-zw,cx-zw/2)),zy=Math.max(y,Math.min(y+h-zh,cy-zh/2));
    svg.setAttribute('viewBox', [zx,zy,zw,zh].join(' '));
    const zin=document.getElementById('faGeoZoomIn'),zout=document.getElementById('faGeoZoomOut');
    if(zin)zin.disabled=geoZoom>=3;
    if(zout)zout.disabled=geoZoom<=1;
  }

  async function renderChoropleth(analytics) {
    if (!analytics || !geoAuthenticated) return;
    lastAnalytics = analytics;
    const host = document.getElementById('ssEgyptSvgHost');
    const list = document.getElementById('ssGovList');
    const unkBox = document.getElementById('ssUnknownCard');
    const tip = document.getElementById('ssGovTip');
    const swatchEl = document.getElementById('ssChoroSwatches');
    const coverage = document.getElementById('faGeoCoverage');
    if (!host || !list) return;
    const govRows = Array.isArray(analytics.governorates) ? analytics.governorates : null;
    if(!govRows){
      host.textContent=geoT('بيانات المحافظات غير متاحة لهذا الحساب.','Governorate data is unavailable for this account.');
      list.replaceChildren();renderDetailPanel(null);if(unkBox)unkBox.hidden=true;if(coverage)coverage.textContent='—';return;
    }
    const totals=analytics.totals||{};
    if(coverage)coverage.textContent=geoN(totals.located_orders)+' '+geoT('من','of')+' '+geoN(totals.orders)+' '+geoT('طلب بمحافظة مؤكدة','orders with a confirmed governorate');
    const scale = choroScale();
    if (swatchEl) swatchEl.innerHTML = geoT('صفر','Zero')+' ' + scale.map((c) => `<i style="background:${c}" aria-hidden="true"></i>`).join('') + ' '+geoT('أعلى','Highest');
    const ds = await loadDataset();
    if (analytics !== lastAnalytics || !geoAuthenticated) return;
    if (!ds) host.textContent = geoT('تعذّر تحميل حدود المحافظات. استخدم القائمة لاختيار محافظة.','Unable to load governorate boundaries. Use the list to select a governorate.');
    const byCode = new Map(govRows.map((g) => [g.code, g]));
    const maxVal = Math.max(0, ...govRows.map((g) => Number(g.orders || 0)));
    const prodSel = document.getElementById('ssMapProductFilter');
    if (prodSel && Array.isArray(analytics.products)) {
      const prev = prodSel.value;
      prodSel.replaceChildren(new Option(geoT('كل المنتجات','All products'),''));
      for(const p of analytics.products.slice(0,50))prodSel.add(new Option(String(p),String(p)));
      if (prev && analytics.products.includes(prev)) prodSel.value = prev;
    }
    if (ds && Array.isArray(ds.governorates)) {
      const ns = 'http://www.w3.org/2000/svg';
      const svg = document.createElementNS(ns, 'svg');
      svg.setAttribute('viewBox', ds.viewBox || '0 0 1000 888');
      svg.setAttribute('role', 'group');
      svg.setAttribute('aria-label', geoT('خريطة محافظات مصر الـ 27','Map of Egypt’s 27 governorates'));
      const activeBefore=document.activeElement?.dataset?.code;
      for (const poly of ds.governorates) {
        const row = byCode.get(poly.code);
        const val = row && Number.isFinite(Number(row.orders))?Number(row.orders):null;
        const path = document.createElementNS(ns, 'path');
        path.setAttribute('d', poly.d);
        path.setAttribute('class', 'ss-gov-poly');
        path.setAttribute('data-code', poly.code);
        path.setAttribute('data-active', String(selectedGovCode === poly.code));
        path.setAttribute('fill', colorForValue(val, maxVal, scale));
        path.setAttribute('tabindex', '0');
        path.setAttribute('role', 'button');
        path.setAttribute('aria-label', `${geoName(poly)}: ${geoN(val)} ${geoT('طلب','orders')}`);
        const title=document.createElementNS(ns,'title');title.textContent=`${geoName(poly)}: ${geoN(val)} ${geoT('طلب','orders')}`;path.append(title);
        const showTip=()=>{
          if(!tip)return;
          tip.hidden=false;
          tip.innerHTML=`<strong>${esc(geoName(poly))}</strong><br>${geoT('الطلبات','Orders')}: <b>${geoN(val)}</b> / ${geoT('القيمة','Value')}: <b>${geoMoney(row?.revenue)}</b>`;
        };
        path.addEventListener('pointerenter',showTip);
        path.addEventListener('focus',showTip);
        path.addEventListener('pointerleave',()=>{if(tip)tip.hidden=true;});
        path.addEventListener('blur',()=>{if(tip)tip.hidden=true;});
        path.addEventListener('click',async()=>{selectedGovCode=poly.code;await renderChoropleth(lastAnalytics);});
        path.setAttribute('aria-pressed', String(selectedGovCode === poly.code));
        path.addEventListener('keydown', async event => {
          if (event.key !== 'Enter' && event.key !== ' ') return;
          event.preventDefault();
          selectedGovCode = poly.code;
          await renderChoropleth(lastAnalytics);
          host.querySelector('[data-active="true"]')?.focus({preventScroll:true});
        });
        svg.appendChild(path);
      }
      host.replaceChildren(svg);applyGeoZoom();
      if(activeBefore && host.contains(svg))host.querySelector(`[data-code="${CSS.escape(activeBefore)}"]`)?.focus({preventScroll:true});
    }

    const activeRow = selectedGovCode ? byCode.get(selectedGovCode) : (govRows.find((r) => (r.orders || 0) > 0) || null);
    renderDetailPanel(activeRow);
    const unk = analytics.unknown || {};
    if (unkBox) {
      if (Number(unk.orders)>0) {
        unkBox.hidden=false;
        unkBox.innerHTML=`<span>${geoT('غير محدد الموقع','Unknown location')}: <b>${geoN(unk.orders)}</b> ${geoT('طلب','orders')} / ${geoMoney(unk.revenue)}</span><button type="button" id="ssUnkBtn">${geoT('عرض الطلبات غير المحددة','View unlocated orders')}</button>`;
        document.getElementById('ssUnkBtn')?.addEventListener('click', () => navigateToOrdersForGov('__unknown__'));
      } else unkBox.hidden=true;
    }
    // Always list the 27 regions as an accessible equivalent to tiny map
    // boundaries. Regions not in the API response are unknown, not zero.
    const active=govRows.filter(g=>Number(g.orders)>0).sort((a,b)=>b.orders-a.orders);
    const ordered=ds?.governorates?.map(poly=>byCode.get(poly.code)||poly).sort((a,b)=>(Number(b.orders)||0)-(Number(a.orders)||0))||govRows;
    list.replaceChildren();
    if(!active.length){
      const p=document.createElement('p');p.className='ss-empty-mini';p.textContent=geoT('لا توجد طلبات بمحافظات مؤكدة ضمن الفلتر الحالي.','No orders with confirmed governorates in the current filter.');list.append(p);
    }
    for(const g of ordered) {
      const button=document.createElement('button');button.type='button';button.className='ss-gov-row';button.dataset.code=g.code;button.setAttribute('aria-pressed',String(selectedGovCode===g.code));
      button.innerHTML=`<div class="ss-gov-row-top"><b>${esc(geoName(g))}</b><span>${geoN(g.orders)} ${geoT('طلب','orders')}</span></div><div class="ss-gov-meta"><span>${geoMoney(g.revenue)}</span><span>${geoN(g.sales_pct)}%</span></div>`;
      button.addEventListener('click',async()=>{selectedGovCode=g.code;await renderChoropleth(lastAnalytics);list.querySelector(`[data-code="${CSS.escape(g.code)}"]`)?.focus({preventScroll:true});});list.append(button);
    }
  }

  function mapOffline(lock) {
    geoAuthenticated=false;requestId++;
    const feedback=document.getElementById('geoFeedback');
    if(feedback){feedback.hidden=false;feedback.textContent=lock||!lastAnalytics?geoT('بانتظار بيانات المحافظات','Waiting for governorate data'):geoT('آخر بيانات محفوظة، تعذر تحديث الخريطة.','Last available data; unable to refresh the map.');}
    if(lock){
      lastAnalytics=null;selectedGovCode='';geoZoom=1;
      for(const id of ['ssEgyptSvgHost','ssGovList','ssChoroSwatches','faGeoCoverage','ssGovDetailPanel'])document.getElementById(id)?.replaceChildren();
      const unknown=document.getElementById('ssUnknownCard');if(unknown)unknown.hidden=true;
    }
  }

  function hasGeoFilters() {
    return [...document.querySelectorAll('#ssMapFilters select')].some(s => s.value && s.value !== 'all');
  }
  async function refreshGeo() {
    if(!geoAuthenticated)return;
    const current = ++requestId;
    const feedback = document.getElementById('geoFeedback');
    feedback.hidden = false;
    feedback.textContent = geoT('جارٍ تحديث الخريطة…','Updating the map…');
    const p = new URLSearchParams();
    const preset = document.getElementById('ssMapDatePreset')?.value || 'all';
    if (preset !== 'all') {
      const cairoDate = new Intl.DateTimeFormat('en-CA',{timeZone:'Africa/Cairo',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
      const part=type=>cairoDate.find(x=>x.type===type)?.value;
      const end=Date.UTC(Number(part('year')),Number(part('month'))-1,Number(part('day')));
      p.set('date_from',new Date(end-(Number(preset)-1)*86400000).toISOString().slice(0,10));
      p.set('date_to',new Date(end).toISOString().slice(0,10));
    }
    const prod = document.getElementById('ssMapProductFilter')?.value || '';
    const st = document.getElementById('ssMapStatusFilter')?.value || '';
    const src = document.getElementById('ssMapSourceFilter')?.value || '';
    if (prod) p.set('product', prod);
    if (st) p.set('status', st);
    if (src) p.set('source', src);
    try {
      const r = await window.api(`/admin/api/geo${p.toString() ? '?' + p.toString() : ''}`);
      if (current !== requestId || !geoAuthenticated) return;
      if (!r?.analytics) throw new Error('Missing governorate analytics');
      await renderChoropleth(r.analytics);
      if (current === requestId) feedback.hidden = true;
    } catch (_) {
      if (current === requestId) feedback.textContent = geoT('تعذّر تحديث الخريطة؛ تعرض آخر بيانات متاحة. حاول إعادة الضبط.','Map update failed; showing last available data. Try resetting filters.');
    }
  }

  /* ---------------- ONE Compact Floating Nora Widget ---------------- */
  function setupFloatingNora() {
    const dlg = document.getElementById('ssNoraDialog');
    if (!dlg) return;
    const prof = dlg.querySelector('.ss-nora-profile');
    if (prof && !prof.querySelector('.ss-nora-hdr-info')) {
      const info = document.createElement('div');
      info.className = 'ss-nora-hdr-info';
      const h2 = prof.querySelector('h2');
      const st = prof.querySelector('.ss-nora-state');
      if (h2) info.appendChild(h2);
      if (st) info.appendChild(st);
      prof.querySelector('.ss-nora-portrait')?.after(info);

      const talk = prof.querySelector('#ssNoraTalk');
      if (talk) talk.textContent = 'صوت';

      const icons = {
        minimize:'<path d="M5 12h14"/>', restore:'<path d="M12 5v14M5 12h14"/>',
        expand:'<path d="M9 4H4v5m11-5h5v5M4 15v5h5m11-5v5h-5"/>',
        collapse:'<path d="M4 9h5V4m11 5h-5V4M4 15h5v5m11-5h-5v5"/>',
        close:'<path d="m6 6 12 12M18 6 6 18"/>'
      };
      const svg = name => '<svg class="ss-ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+icons[name]+'</svg>';
      const makeControl = (id, label, icon) => {
        const b=document.createElement('button');b.type='button';b.id=id;b.className='ss-nora-hdr-btn';
        b.setAttribute('aria-label',label);b.title=label;b.innerHTML=svg(icon);return b;
      };
      const minBtn=makeControl('ssNoraMinimize','تصغير','minimize');
      const expBtn=makeControl('ssNoraExpand','توسيع','expand');
      const clsBtn=makeControl('ssNoraClose','إغلاق','close');
      const mobile=matchMedia('(max-width:760px)');
      const sizePref='ss_nora_window_size';
      const preferredSize=()=>{try{return localStorage.getItem(sizePref)==='expanded'?'expanded':'partial'}catch(_){return 'partial'}};
      const setSize=(mode,save=true)=>{
        dlg.classList.toggle('ss-nora-expanded',mode==='expanded');
        dlg.classList.toggle('ss-nora-full',mode==='full');
        dlg.classList.remove('ss-nora-minimized');
        if(save&&!mobile.matches){try{localStorage.setItem(sizePref,mode==='expanded'?'expanded':'partial')}catch(_){}}
        syncControls();
      };
      const handle=document.getElementById('ssNoraDragHandle');
      const syncControls=()=>{
        const en=document.documentElement.lang.toLowerCase().startsWith('en');
        const small=dlg.classList.contains('ss-nora-minimized'),full=dlg.classList.contains('ss-nora-full'),expanded=dlg.classList.contains('ss-nora-expanded');
        const minLabel=small?(en?'Restore conversation':'استعادة المحادثة'):(en?'Minimize':'تصغير');
        const expLabel=full?(en?'Return to compact view':'العودة للحجم المختصر'):expanded?(en?'Full conversation view':'ملء الشاشة'):(en?'Expand':'توسيع');
        minBtn.innerHTML=svg(small?'restore':'minimize');minBtn.setAttribute('aria-label',minLabel);minBtn.title=minLabel;
        expBtn.innerHTML=svg(full?'collapse':'expand');expBtn.setAttribute('aria-label',expLabel);expBtn.title=expLabel;expBtn.setAttribute('aria-pressed',String(full||expanded));
        clsBtn.setAttribute('aria-label',en?'Close':'إغلاق');clsBtn.title=clsBtn.getAttribute('aria-label');
        minBtn.setAttribute('aria-pressed',String(small));
        const handleLabel=expanded||full?(en?'Collapse Nora':'طي محادثة نورا'):(en?'Expand Nora':'توسيع محادثة نورا');
        handle?.setAttribute('aria-label',handleLabel);handle?.setAttribute('aria-expanded',String(expanded||full));
        handle?.setAttribute('aria-controls','ssNoraMount');
        if(handle)handle.title=handleLabel;
      };
      minBtn.addEventListener('click',()=>{dlg.classList.toggle('ss-nora-minimized');syncControls();});
      const nextSize=()=>{
        if(dlg.classList.contains('ss-nora-minimized')){dlg.classList.remove('ss-nora-minimized');syncControls();return;}
        if(mobile.matches){setSize(dlg.classList.contains('ss-nora-expanded')||dlg.classList.contains('ss-nora-full')?'partial':'expanded',false);return;}
        setSize(dlg.classList.contains('ss-nora-full')?'partial':dlg.classList.contains('ss-nora-expanded')?'full':'expanded');
      };
      expBtn.addEventListener('click',nextSize);
      clsBtn.addEventListener('click',()=>window.toggleAiAssistantDrawer(false));
      prof.append(minBtn,expBtn,clsBtn);
      let drag=null,suppressHandleClickUntil=0;
      handle?.addEventListener('pointerdown',e=>{if(!mobile.matches||e.button!==0)return;drag={id:e.pointerId,y:e.clientY};handle.setPointerCapture(e.pointerId);});
      handle?.addEventListener('pointerup',e=>{
        if(!drag||drag.id!==e.pointerId)return;
        const delta=e.clientY-drag.y;drag=null;
        if(Math.abs(delta)<32)return;
        suppressHandleClickUntil=performance.now()+350;
        setSize(delta<0?'expanded':'partial',false);
      });
      handle?.addEventListener('pointercancel',()=>{drag=null;});
      // Keyboard and single-tap alternative to dragging.
      handle?.addEventListener('click',()=>{if(performance.now()>suppressHandleClickUntil)nextSize();});
      handle?.addEventListener('keydown',e=>{
        if(e.key==='ArrowUp'||e.key==='ArrowDown'){e.preventDefault();if(e.key==='ArrowUp')setSize('expanded',false);else setSize('partial',false);}
      });
      new MutationObserver(records=>{
        if(records.some(r=>r.attributeName==='open')&&dlg.open)setSize(mobile.matches?'partial':preferredSize(),false);
        else syncControls();
      }).observe(dlg,{attributes:true,attributeFilter:['open','class']});
      new MutationObserver(syncControls).observe(document.documentElement,{attributes:true,attributeFilter:['lang','dir']});
      mobile.addEventListener?.('change',()=>{if(dlg.open)setSize(mobile.matches?'partial':preferredSize(),false)});
      syncControls();

      const quick = document.createElement('div');
      quick.className = 'ss-nora-quick';
      quick.id = 'ssNoraUtilitiesPanel';
      const utility = document.createElement('button');
      utility.type = 'button';utility.id='ssNoraUtilities';utility.className='ss-nora-hdr-btn';
      utility.setAttribute('aria-label','أدوات نورا والإعدادات');utility.setAttribute('aria-expanded','false');utility.setAttribute('aria-controls',quick.id);
      utility.title='أدوات نورا والإعدادات';utility.innerHTML='<svg class="ss-ic" viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="1.5"/><circle cx="12" cy="12" r="1.5"/><circle cx="19" cy="12" r="1.5"/></svg>';
      utility.onclick=()=>{const open=dlg.dataset.utilities!=='open';dlg.toggleAttribute('data-utilities',open);if(open)dlg.dataset.utilities='open';else{dlg.removeAttribute('data-menu');quick.querySelectorAll('[aria-expanded]').forEach(b=>b.setAttribute('aria-expanded','false'));}utility.setAttribute('aria-expanded',String(open));};
      prof.insertBefore(utility,minBtn);
      const input = document.getElementById('aiChatInput');
      input.addEventListener('keydown', event => {
        if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
          event.preventDefault();
          if (!event.repeat) window.sendAiChatMessage();
        }
      });
      input.addEventListener('input', () => {
        input.style.height = 'auto';
        input.style.height = Math.min(110, input.scrollHeight + 2) + 'px';
      });
      const drawer = document.getElementById('aiAssistantDrawer');
      const names = ['الإحصائيات','الطلبات','المدفوعات','العملاء','تخصيص البوت','التحويلات الحقيقية','حالة البوت','الأكثر مبيعًا','تقرير المتجر','حالة النظام','المزودون','الموقع','طلبات الشحن','النسخ الاحتياطي'];
      drawer.querySelectorAll('.nora-tools-bar button').forEach((b,i) => {
        if (names[i]) b.textContent = names[i];
      });
      const menus = [['tools','أدوات المتجر'],['voice','الصوت'],['options','المزيد']];
      for (const [id,label] of menus) {
        const button = document.createElement('button');
        button.type = 'button';
        button.textContent = label;
        button.dataset.menu = id;
        button.setAttribute('aria-expanded','false');
        button.onclick = () => {
          dlg.dataset.menu = dlg.dataset.menu === id ? '' : id;
          quick.querySelectorAll('button').forEach(b => b.setAttribute('aria-expanded',String(b.dataset.menu === dlg.dataset.menu)));
        };
        quick.append(button);
      }
      const prompts = document.getElementById('ssNoraPrompts');
      drawer.querySelector('.ai-drw-foot').before(prompts);
      const active = document.createElement('button');
      active.type = 'button';
      active.textContent = 'نشاط البوت';active.dataset.noraCopy='activity';
      active.onclick = () => window.sendAiQuick('نشاط البوت');
      quick.prepend(active);
      dlg.addEventListener('close', () => {
        dlg.classList.remove('ss-nora-minimized','ss-nora-expanded','ss-nora-full');
        syncControls();
        if (!dlg.open && dlg._drawerAnchor) window.toggleAiAssistantDrawer(false);
        quick.querySelectorAll('[aria-expanded]').forEach(b => b.setAttribute('aria-expanded','false'));
        dlg.removeAttribute('data-utilities');utility.setAttribute('aria-expanded','false');
      });
      drawer.querySelectorAll('.nora-tools-bar button').forEach(button => button.addEventListener('click', () => {
        dlg.removeAttribute('data-menu');
        quick.querySelector('[data-menu="tools"]').setAttribute('aria-expanded','false');
      }));
      talk?.setAttribute('title','بدء أو إيقاف المحادثة الصوتية');
      for (const b of [minBtn,expBtn,clsBtn]) b.setAttribute('aria-label', b.title);
      prof.after(quick);
    }

    let wakeBtn = document.getElementById('ssNoraWakeBtn');
    if (!wakeBtn) {
      wakeBtn = document.createElement('button');
      wakeBtn.type = 'button';
      wakeBtn.id = 'ssNoraWakeBtn';
      wakeBtn.dataset.state = 'off';
      wakeBtn.setAttribute('aria-pressed', 'false');
      wakeBtn.setAttribute('aria-label', 'تفعيل يا نور بالصوت بدون فتح الشات');
      wakeBtn.title = 'تفعيل «يا نور» بالصوت بدون فتح الشات';
      wakeBtn.innerHTML = '<svg class="ss-ic" aria-hidden="true" viewBox="0 0 24 24"><path d="M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zm7 9a7 7 0 0 1-14 0m7 7v2m-4 0h8"/></svg><span>يا نور</span>';
      wakeBtn.addEventListener('click', () => {
        if (wakeBtn.dataset.state === 'speaking' && typeof window._aiStopAllAudio === 'function') {
          window._aiStopAllAudio();
          wakeBtn.dataset.state = 'listening';
          return;
        }
        window.toggleGogoWakeWord?.();
      });
      document.body.appendChild(wakeBtn);
    }

    let fab = document.getElementById('ssNoraFab');
    if (!fab) {
      fab = document.createElement('button');
      fab.type = 'button';
      fab.id = 'ssNoraFab';
      fab.setAttribute('aria-label', 'فتح المساعدة نورا');
      fab.title = 'اسأل نورا';
      fab.setAttribute('aria-controls', 'ssNoraDialog');
      fab.setAttribute('aria-haspopup', 'dialog');
      fab.innerHTML = '<svg class="ss-ic" aria-hidden="true" viewBox="0 0 24 24"><path d="M4 4h16v13H9l-5 4zM8 9h8m-8 4h5"/></svg><span>نورا</span>';
      fab.addEventListener('click', () => {
        if(dlg.classList.contains('ss-nora-minimized')){dlg.classList.remove('ss-nora-minimized');return;}
        window.toggleAiAssistantDrawer(!dlg.open);
      });
      document.body.appendChild(fab);
    }

    const syncFabVisibility = () => {
      const gate = document.getElementById('adminAuthGate');
      const gateOpen = gate && getComputedStyle(gate).display !== 'none';
      const wasHidden = fab.hidden;
      fab.hidden = Boolean(gateOpen);
      wakeBtn.hidden = Boolean(gateOpen);
      if (gateOpen && dlg.open) window.toggleAiAssistantDrawer(false);
      if (!gateOpen && wasHidden) {
        setTimeout(checkLiveConnections, 250);
      }
    };
    syncFabVisibility();
    const gateEl = document.getElementById('adminAuthGate');
    if (gateEl) new MutationObserver(syncFabVisibility).observe(gateEl, { attributes: true, attributeFilter: ['style', 'class'] });
  }

  /* ---------------- Init ---------------- */
  function init() {
    applyTheme(document.documentElement.dataset.theme, false);
    document.getElementById('ssThemeToggle')?.addEventListener('click', () => {
      applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
    });

    document.getElementById('ssNotifBtn')?.addEventListener('click', (e) => {
      e.stopPropagation();
      const pop = document.getElementById('ssNotifPop');
      if (pop) pop.hidden = !pop.hidden;
    });

    document.addEventListener('click', (e) => {
      const pop = document.getElementById('ssNotifPop');
      if (pop && !pop.hidden && !e.target.closest('.ss-pop-wrap')) pop.hidden = true;
    });

    document.addEventListener('keydown', (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        document.getElementById('ccSearch')?.focus();
      }
      if (e.key === 'Escape') {
        const pop = document.getElementById('ssNotifPop');
        if (pop) pop.hidden = true;
        const dlg = document.getElementById('ssNoraDialog');
        if(dlg && dlg.open) window.toggleAiAssistantDrawer(false);
      }
    });

    document.querySelectorAll('#ssMapFilters select').forEach((s) => s.addEventListener('change', refreshGeo));
    document.getElementById('faGeoZoomIn')?.addEventListener('click',()=>{geoZoom=Math.min(3,geoZoom+.5);applyGeoZoom();});
    document.getElementById('faGeoZoomOut')?.addEventListener('click',()=>{geoZoom=Math.max(1,geoZoom-.5);applyGeoZoom();});
    document.getElementById('faGeoReset')?.addEventListener('click',()=>{geoZoom=1;applyGeoZoom();});
    new MutationObserver(()=>{if(geoAuthenticated&&lastAnalytics)renderChoropleth(lastAnalytics);}).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
    window.ssFinanceMapOffline=mapOffline;

    document.getElementById('ssMapResetBtn')?.addEventListener('click', () => {
      document.getElementById('ssMapDatePreset').value = 'all';
      document.getElementById('ssMapProductFilter').value = '';
      document.getElementById('ssMapStatusFilter').value = '';
      document.getElementById('ssMapSourceFilter').value = '';
      selectedGovCode = '';geoZoom=1;applyGeoZoom();
      refreshGeo();
    });

    document.querySelectorAll('#ssActFilters .ss-pill').forEach((b) => {
      b.addEventListener('click', () => {
        activityFilter = b.dataset.cat;
        document.querySelectorAll('#ssActFilters .ss-pill').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
        renderLiveActivity(lastActivityItems);
      });
    });

    const presence = document.getElementById('ssPresence');
    const customerList = document.getElementById('ssActiveCustomers');
    let checking = false, lastPresence = "", presenceEpoch = 0, hasPresenceSnapshot = false;
    const presenceLocked = () => document.getElementById('adminAuthGate')?.getClientRects().length;
    const formatPresenceTime = ts => new Date(ts * 1000).toLocaleTimeString(
      geoEnglish() ? 'en-GB' : 'ar-EG-u-nu-latn', {timeZone:'Africa/Cairo', hour:'2-digit', minute:'2-digit', second:'2-digit'});
    function showPresence(count, label, snapshot) {
      if (!presence || presenceLocked()) return;
      const valid = Number.isInteger(count) && count >= 0;
      if (valid) lastPresence = formatPresenceTime(Date.now()/1000);
      presence.dataset.live = String(valid);
      document.getElementById('ssActiveCount').textContent = valid ? String(count) : '—';
      const rows = valid && Array.isArray(snapshot?.customers) ? snapshot.customers : [];
      if (customerList) {
        customerList.replaceChildren();
        if (rows.length) {
          const names = new Map();
          for (const u of (window.STATE?.users || [])) names.set(String(u.id), u.username);
          for (const u of (window.STATE?.bot_recent_visits || [])) {
            if (!names.get(String(u.user_id))) names.set(String(u.user_id),u.username);
          }
          for (const row of rows.slice(0,12)) {
            if (!/^\d+$/.test(String(row.user_id)) || !Number.isFinite(row.last_interaction_ts)) continue;
            const li=document.createElement('li'), identity=document.createElement('bdi'), time=document.createElement('bdi');
            const user=String(names.get(String(row.user_id)) || '').replace(/^@/,'');
            identity.textContent=/^[A-Za-z0-9_]{1,32}$/.test(user) ? '@'+user : geoT('عميل #','Customer #')+String(row.user_id).slice(-4);
            time.textContent=formatPresenceTime(row.last_interaction_ts);
            time.title=geoT('آخر تفاعل بتوقيت القاهرة','Last interaction, Cairo time');
            li.append(identity,time);customerList.append(li);
          }
        } else {
          const li=document.createElement('li');li.className='ss-active-empty';
          li.textContent=valid && count===0 ? geoT('لا يوجد تفاعل خلال آخر 5 دقائق','No interactions in the last 5 minutes') : geoT('بانتظار قائمة النشاط','Waiting for activity list');
          customerList.append(li);
        }
      }
      document.getElementById('ssActiveTime').textContent = valid
        ? label + ' · ' + lastPresence + (rows.length && count>rows.length ? ' · '+geoT('أحدث ','Latest ')+rows.length+'/'+count : '')
        : geoT('تعذر تحديث النشاط','Activity unavailable') + (lastPresence ? ' · '+geoT('آخر قراءة ','Last reading ')+lastPresence : '');
    }
    window.ssPresenceClear = () => {
      presenceEpoch++;hasPresenceSnapshot=false;lastPresence="";
      if (customerList) customerList.replaceChildren();
      if (presence) presence.dataset.live='false';
      const count=document.getElementById('ssActiveCount'); if(count) count.textContent='—';
      const status=document.getElementById('ssActiveTime'); if(status) status.textContent=geoT('بانتظار الاتصال','Waiting for connection');
    };
    async function pollPresence() {
      if (checking || document.hidden || !presence?.getClientRects().length || presenceLocked()) return;
      checking = true;
      const epoch=presenceEpoch;
      try {
        const result = await window.api('/admin/api/bot-presence');
        if(epoch!==presenceEpoch || presenceLocked()) return;
        hasPresenceSnapshot = Number.isInteger(result.active) && Array.isArray(result.customers);
        showPresence(result.active, geoT('آخر تحديث','Last updated'), result);
      } catch {
        if(epoch===presenceEpoch) {hasPresenceSnapshot=false;showPresence(null);}
      } finally {
        checking = false;
      }
    }
    setTimeout(pollPresence, 1000);
    setInterval(pollPresence, 15000);
    document.addEventListener('visibilitychange', pollPresence);
    window.addEventListener('offline', () => { window.ssPresenceClear(); showPresence(null); });
    window.addEventListener('online', pollPresence);

    setupFloatingNora();
    mapOffline(true);

    // Wrap ssV3Render so real backend data feeds KPIs, Choropleth, Live Activity & Notifications
    if (typeof window.ssV3Render === 'function' && !window.ssV3Render._ssHooked) {
      const orig = window.ssV3Render;
      const wrapped = function (state, live) {
        const res = orig.call(this, state, live);
        if (typeof window.ssLiveViewUpdate === "function") window.ssLiveViewUpdate(state, live);
        updateExecKpis(state);
        if (!live) { window.ssPresenceClear(); showPresence(null); }
        else if (!hasPresenceSnapshot) showPresence(state?.stats?.bot_visits_online, geoT('آخر مزامنة','Last sync'));
        geoAuthenticated=!!live && !!state?.geo_analytics;
        if(geoAuthenticated && !hasGeoFilters()){renderChoropleth(state.geo_analytics);const f=document.getElementById('geoFeedback');if(f)f.hidden=true;}
        else if(!geoAuthenticated)mapOffline(!live && !lastAnalytics);

        if (live) checkLiveConnections();
        return res;
      };
      wrapped._ssHooked = true;
      window.ssV3Render = wrapped;
    }

    // Export clean hooks
    window.ssLoadMapDataset = loadDataset;
    window.ssApplyTheme = applyTheme;
    window.ssRenderChoropleth = renderChoropleth;
    window.ssUpdateExecKpis = updateExecKpis;
    window.ssRenderNotifications = renderNotifications;
    window.ssCheckLiveConnections = checkLiveConnections;

    setTimeout(checkLiveConnections, 800);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, { once: true });
  else init();
})();
