/* SmartService Light-Mode-Only SaaS Runtime (classic-pro.js v3)
 * - Strictly enforces pure Light Mode (no dark mode leaks or theme toggle)
 * - Real 27-Governorate Egypt Choropleth SVG Map (confirmed addresses only)
 * - Filters (Date, Product, Status, Source) + Unknown Location bucket + Orders Drill-down
 * - Executive KPI strip + Filterable Live Activity Center + Live Bot Health & Last Sync
 * - Compact Floating Nora AI Widget (minimize / expand / close / ESC / quick replies)
 */
(() => {
  const CHORO_SCALE = ['#eef2f7', '#bfdbfe', '#60a5fa', '#2563eb', '#1e3a8a'];
  let mapDataset = null;
  let lastAnalytics = null;
  let selectedGovCode = '';
  let activeMapMode = 'egypt';
  let activityFilter = 'all';
  let lastActivityItems = [];
  let unreadNoraCount = 0;

  const EGYPT_FALLBACK_NAMES = {
    CAI: ['القاهرة', 'Cairo'], GIZ: ['الجيزة', 'Giza'], ALX: ['الإسكندرية', 'Alexandria'],
    QAL: ['القليوبية', 'Qalyubia'], SHR: ['الشرقية', 'Sharqia'], DKH: ['الدقهلية', 'Dakahlia'],
    BHR: ['البحيرة', 'Beheira'], GHR: ['الغربية', 'Gharbia'], MNF: ['المنوفية', 'Monufia'],
    KFS: ['كفر الشيخ', 'Kafr El Sheikh'], DMT: ['دمياط', 'Damietta'], PTS: ['بورسعيد', 'Port Said'],
    ISM: ['الإسماعيلية', 'Ismailia'], SUZ: ['السويس', 'Suez'], FYM: ['الفيوم', 'Faiyum'],
    BNS: ['بني سويف', 'Beni Suef'], MNY: ['المنيا', 'Minya'], ASY: ['أسيوط', 'Asyut'],
    SHG: ['سوهاج', 'Sohag'], QNA: ['قنا', 'Qena'], LXR: ['الأقصر', 'Luxor'],
    ASW: ['أسوان', 'Aswan'], RDS: ['البحر الأحمر', 'Red Sea'], MTR: ['مطروح', 'Matrouh'],
    NSN: ['شمال سيناء', 'North Sinai'], SSN: ['جنوب سيناء', 'South Sinai'], NVL: ['الوادي الجديد', 'New Valley'],
  };

  function esc(s) {
    return String(s ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[c]));
  }

  function fmtNum(n) {
    const v = Number(n || 0);
    return Number.isFinite(v) ? v.toLocaleString('en-US', { maximumFractionDigits: 2 }) : '0';
  }

  function enforceLightMode() {
    if (!document.body.classList.contains('theme-light')) {
      document.body.classList.add('theme-light');
    }
    for (const cls of Array.from(document.body.classList)) {
      if (cls.startsWith('theme-') && cls !== 'theme-light') {
        document.body.classList.remove(cls);
      }
    }
    document.documentElement.style.colorScheme = 'light';
    try { localStorage.setItem('ss_theme_mode', 'light'); } catch (_) {}
  }

  function ensureBrandLogo() {
    const mark = document.querySelector('#ssV3Sidebar .cc-mark');
    if (mark && !mark.querySelector('img')) {
      const img = document.createElement('img');
      img.src = './brand_logo.svg';
      img.alt = 'SmartService';
      img.width = 34;
      img.height = 34;
      mark.replaceChildren(img);
    }
    const gateImg = document.querySelector('#adminAuthGate .vx-auth-logo-wrap img');
    if (gateImg && !String(gateImg.getAttribute('src') || '').includes('brand_logo.svg')) {
      gateImg.src = './brand_logo.svg';
      gateImg.alt = 'SmartService Admin';
    }
  }

  function restoreExecutiveLayout() {
    const wrap = document.getElementById('adminWrap');
    if (wrap) {
      wrap.classList.add('classic-pro');
    }
    const home = document.getElementById('ssV3Overview');
    if (!home) return;

    const daily = document.getElementById('daily');
    const metrics = document.getElementById('ccMetrics');
    const queue = document.getElementById('workQueue');
    const chart = home.querySelector('.neon-primary-grid');
    const mapPanel = document.getElementById('neonWorld')?.closest('section');
    const hero = home.querySelector('.neon-hero');
    const cmdWrap = document.getElementById('deskCmdWrap') || document.getElementById('deskCommandBar');

    if (daily && !document.getElementById('cpBotStatusBadge')) {
      const meta = document.createElement('div');
      meta.className = 'cp-daily-meta';
      const timeEl = daily.querySelector('time');
      if (timeEl) meta.appendChild(timeEl);
      const syncEl = document.createElement('span');
      syncEl.id = 'cpLastSyncStamp';
      syncEl.className = 'cp-sync-stamp';
      syncEl.textContent = '';
      const pill = document.createElement('span');
      pill.id = 'cpBotStatusBadge';
      pill.className = 'cp-bot-pill';
      pill.dataset.online = 'false';
      pill.innerHTML = '<i></i><span>فحص الاتصال…</span>';
      const actions = document.createElement('div');
      actions.className = 'cp-daily-actions';
      actions.innerHTML =
        '<button type="button" class="cp-quick-btn" id="cpQuickRefresh">🔄 تحديث حي</button>' +
        '<button type="button" class="cp-quick-btn" id="cpQuickStore">🌐 المتجر</button>' +
        '<button type="button" class="cp-quick-btn is-primary" id="cpQuickOrders">📦 الطلبات</button>';
      meta.prepend(pill, syncEl, actions);
      daily.appendChild(meta);
      actions.querySelector('#cpQuickRefresh')?.addEventListener('click', () => {
        if (typeof window.refreshDashboardLive === 'function') window.refreshDashboardLive();
        refreshBotStatus();
        refreshEgyptGeo();
      });
      actions.querySelector('#cpQuickStore')?.addEventListener('click', () => {
        if (typeof window.openLiveWebsite === 'function') window.openLiveWebsite();
        else window.open('./index.html', '_blank', 'noopener');
      });
      actions.querySelector('#cpQuickOrders')?.addEventListener('click', () => {
        navigateToOrdersForGov('');
      });
    }

    let execKpis = document.getElementById('cpExecKpis');
    if (!execKpis) {
      execKpis = document.createElement('div');
      execKpis.id = 'cpExecKpis';
      execKpis.setAttribute('aria-label', 'مؤشرات الأداء التنفيذية');
      execKpis.innerHTML =
        '<div class="cp-exec-kpi"><span class="cp-exec-kpi-lbl">متوسط قيمة الطلب (AOV)</span><strong class="cp-exec-kpi-val" id="cpKpiAov">—</strong><span class="cp-exec-kpi-sub">من الطلبات الفعالة</span></div>' +
        '<div class="cp-exec-kpi"><span class="cp-exec-kpi-lbl">معدل التحويل</span><strong class="cp-exec-kpi-val" id="cpKpiConv">غير متاح</strong><span class="cp-exec-kpi-sub" id="cpKpiConvSub">بانتظار بيانات الزيارات</span></div>' +
        '<div class="cp-exec-kpi"><span class="cp-exec-kpi-lbl">مصادر المشتريات</span><strong class="cp-exec-kpi-val" id="cpKpiSources">—</strong><span class="cp-exec-kpi-sub" id="cpKpiSourcesSub">الموقع مقابل البوت</span></div>' +
        '<div class="cp-exec-kpi"><span class="cp-exec-kpi-lbl">تغطية المحافظات</span><strong class="cp-exec-kpi-val" id="cpKpiGovCov">—</strong><span class="cp-exec-kpi-sub" id="cpKpiGovCovSub">مواقع مؤكدة من الطلبات</span></div>';
    }

    let actCard = document.getElementById('cpLiveActivityCard');
    if (!actCard) {
      actCard = document.createElement('section');
      actCard.id = 'cpLiveActivityCard';
      actCard.innerHTML =
        '<div class="cp-act-head">' +
          '<h3>النشاط المباشر</h3>' +
          '<div class="cp-act-filters" id="cpActFilters">' +
            '<button type="button" class="cp-act-pill" data-cat="all" aria-pressed="true">الكل</button>' +
            '<button type="button" class="cp-act-pill" data-cat="order" aria-pressed="false">طلبات</button>' +
            '<button type="button" class="cp-act-pill" data-cat="payment" aria-pressed="false">مدفوعات</button>' +
            '<button type="button" class="cp-act-pill" data-cat="bot" aria-pressed="false">البوت</button>' +
            '<button type="button" class="cp-act-pill" data-cat="system" aria-pressed="false">النظام</button>' +
          '</div>' +
        '</div>' +
        '<div class="cp-act-list" id="cpActList"><div class="cp-act-empty">لا توجد أحداث مباشرة مسجّلة حتى الآن.</div></div>';
      actCard.querySelectorAll('.cp-act-pill').forEach((btn) => {
        btn.addEventListener('click', () => {
          activityFilter = btn.dataset.cat;
          actCard.querySelectorAll('.cp-act-pill').forEach((b) =>
            b.setAttribute('aria-pressed', String(b.dataset.cat === activityFilter))
          );
          renderLiveActivity(lastActivityItems);
        });
      });
    }

    let bento = document.getElementById('cpBottomBento');
    if (!bento) {
      bento = document.createElement('div');
      bento.id = 'cpBottomBento';
    }
    if (queue && queue.parentElement !== bento) bento.appendChild(queue);
    if (actCard && actCard.parentElement !== bento) bento.appendChild(actCard);

    if (wrap) wrap.classList.add('cp-egypt-mode');
    const seq = [daily, metrics, execKpis, chart, mapPanel, bento, hero, cmdWrap].filter(Boolean);
    let anchor = null;
    for (const node of seq) {
      if (!anchor) home.prepend(node);
      else if (anchor.nextElementSibling !== node) anchor.after(node);
      anchor = node;
    }
  }

  function classifyActivity(item) {
    const txt = String(item?.text || item?.message || item?.type || '').toLowerCase();
    if (/order|طلب|شراء|تسليم/.test(txt)) return 'order';
    if (/pay|دفع|شحن|رصيد|فودافون|إنستاباي|محفظ|transfer|wallet/.test(txt)) return 'payment';
    if (/bot|تيليجرام|مستخدم|ايموجي|بوت|telegram/.test(txt)) return 'bot';
    return 'system';
  }

  function renderLiveActivity(items) {
    lastActivityItems = Array.isArray(items) ? items : [];
    const listEl = document.getElementById('cpActList');
    if (!listEl) return;
    const filtered = lastActivityItems.filter((it) => {
      if (activityFilter === 'all') return true;
      return classifyActivity(it) === activityFilter;
    });
    if (!filtered.length) {
      listEl.innerHTML = '<div class="cp-act-empty">لا توجد أحداث مطابقة لهذا الفلتر حالياً.</div>';
      return;
    }
    listEl.innerHTML = filtered.slice(0, 20).map((it) => {
      const msg = typeof it === 'string' ? it : (it.text || it.message || it.title || JSON.stringify(it));
      const ts = typeof it === 'object' ? (it.time || it.ts || it.date || '') : '';
      return `<div class="cp-act-row"><span class="cp-act-msg">${esc(msg)}</span><span class="cp-act-time">${esc(ts)}</span></div>`;
    }).join('');
  }

  function updateExecKpis(state) {
    if (!state) return;
    const st = state.stats || {};
    const an = state.geo_analytics || lastAnalytics;
    const totals = an?.totals || {};

    const aovEl = document.getElementById('cpKpiAov');
    if (aovEl) {
      const aovVal = st.aov !== undefined ? st.aov : totals.aov;
      aovEl.textContent = aovVal !== undefined && aovVal !== null ? `${fmtNum(aovVal)} EGP` : '—';
    }
    const convEl = document.getElementById('cpKpiConv');
    const convSub = document.getElementById('cpKpiConvSub');
    if (convEl) {
      if (st.conversion_rate !== null && st.conversion_rate !== undefined && Number.isFinite(Number(st.conversion_rate))) {
        convEl.textContent = `${fmtNum(st.conversion_rate)}%`;
        if (convSub) convSub.textContent = `من ${fmtNum(st.visits_total || 0)} زيارة مسجّلة`;
      } else {
        convEl.textContent = 'غير متاح';
        if (convSub) convSub.textContent = 'لا توجد بيانات زيارات كافية';
      }
    }
    const srcEl = document.getElementById('cpKpiSources');
    const srcSub = document.getElementById('cpKpiSourcesSub');
    if (srcEl) {
      const webO = Number(st.website_orders ?? totals.website_orders ?? 0);
      const botO = Number(st.bot_orders ?? totals.bot_orders ?? 0);
      const rslO = Number(st.reseller_orders ?? totals.reseller_orders ?? 0);
      srcEl.textContent = `${fmtNum(webO)} / ${fmtNum(botO)}`;
      if (srcSub) srcSub.textContent = `موقع: ${webO} • بوت: ${botO}${rslO ? ` • موزع: ${rslO}` : ''}`;
    }
    const covEl = document.getElementById('cpKpiGovCov');
    const covSub = document.getElementById('cpKpiGovCovSub');
    if (covEl) {
      const loc = Number(totals.located_orders || 0);
      const tot = Number(totals.orders || 0);
      const pct = tot > 0 ? Math.round((loc / tot) * 100) : 0;
      covEl.textContent = tot > 0 ? `${pct}%` : '—';
      if (covSub) covSub.textContent = tot > 0 ? `${loc} مؤكد • ${Number(totals.unknown_orders || 0)} غير محدد` : 'لا توجد طلبات مسجّلة';
    }
    const stamp = document.getElementById('cpLastSyncStamp');
    if (stamp && (state.last_sync_at || st.last_sync_at)) {
      stamp.textContent = `آخر مزامنة: ${state.last_sync_at || st.last_sync_at}`;
    }
    if (Array.isArray(state.live_activity)) {
      renderLiveActivity(state.live_activity);
    }
  }

  /* ===================== 27-Governorate Choropleth Map ===================== */
  async function loadEgyptDataset() {
    if (mapDataset) return mapDataset;
    try {
      const res = await fetch('./assets/egypt-governorates.json', { cache: 'force-cache' });
      if (!res.ok) return null;
      mapDataset = await res.json();
      return mapDataset;
    } catch (_) {
      return null;
    }
  }

  function colorForValue(val, maxVal) {
    if (!val || val <= 0 || maxVal <= 0) return CHORO_SCALE[0];
    const ratio = val / maxVal;
    if (ratio >= 0.75) return CHORO_SCALE[4];
    if (ratio >= 0.45) return CHORO_SCALE[3];
    if (ratio >= 0.2) return CHORO_SCALE[2];
    return CHORO_SCALE[1];
  }

  function mountEgyptMapPanel() {
    const world = document.getElementById('neonWorld');
    if (!world || document.getElementById('cpEgyptWrap')) return;
    const panel = world.closest('section');
    const head = panel?.querySelector('.neon-panel-head');
    if (head && !document.getElementById('cpMapModeTabs')) {
      const h2 = head.querySelector('h2');
      if (h2) h2.textContent = 'خريطة مبيعات محافظات مصر (27 محافظة)';
      const tabs = document.createElement('div');
      tabs.id = 'cpMapModeTabs';
      tabs.className = 'cp-map-tabs';
      tabs.innerHTML =
        '<button type="button" data-mode="egypt" aria-pressed="true">🇪🇬 محافظات مصر</button>' +
        '<button type="button" data-mode="world" aria-pressed="false">🌍 العالم</button>';
      tabs.querySelectorAll('button').forEach((btn) => {
        btn.addEventListener('click', () => {
          activeMapMode = btn.dataset.mode;
          tabs.querySelectorAll('button').forEach((b) =>
            b.setAttribute('aria-pressed', String(b.dataset.mode === activeMapMode))
          );
          const fBar = document.getElementById('cpMapFilters');
          const egWrap = document.getElementById('cpEgyptWrap');
          const wrap = document.getElementById('adminWrap');
          if (wrap) wrap.classList.toggle('cp-egypt-mode', activeMapMode === 'egypt');
          if (fBar) fBar.hidden = activeMapMode !== 'egypt';
          if (egWrap) egWrap.hidden = activeMapMode !== 'egypt';
          world.style.display = activeMapMode === 'world' ? '' : 'none';
          const panelEl = world.closest('section');
          if (panelEl) {
            panelEl.querySelectorAll('.deskLine, #deskEvents, #deskGeoInfo').forEach((el) => {
              el.style.display = activeMapMode === 'world' ? '' : 'none';
            });
          }
        });
      });
      head.appendChild(tabs);
    }

    const filterBar = document.createElement('div');
    filterBar.id = 'cpMapFilters';
    filterBar.innerHTML =
      '<select id="cpMapDatePreset" aria-label="الفترة الزمنية">' +
        '<option value="all">كل الفترات</option>' +
        '<option value="7">آخر 7 أيام</option>' +
        '<option value="30">آخر 30 يوم</option>' +
        '<option value="90">آخر 90 يوم</option>' +
      '</select>' +
      '<select id="cpMapProductFilter" aria-label="تصفية بالمنتج">' +
        '<option value="">كل المنتجات</option>' +
      '</select>' +
      '<select id="cpMapStatusFilter" aria-label="تصفية بالحالة">' +
        '<option value="">كل الحالات</option>' +
        '<option value="completed">مكتملة فقط</option>' +
        '<option value="pending">قيد التنفيذ / معلقة</option>' +
        '<option value="cancelled">ملغاة / مستردة</option>' +
      '</select>' +
      '<select id="cpMapSourceFilter" aria-label="تصفية بالمصدر">' +
        '<option value="">كل المصادر</option>' +
        '<option value="website">الموقع فقط</option>' +
        '<option value="telegram_bot">بوت تيليجرام فقط</option>' +
        '<option value="reseller_api">الموزعين API</option>' +
      '</select>' +
      '<button type="button" class="cp-map-reset-btn" id="cpMapResetBtn">إعادة ضبط</button>';

    const egWrap = document.createElement('div');
    egWrap.id = 'cpEgyptWrap';
    egWrap.className = 'cp-egypt-grid';

    const canvas = document.createElement('div');
    canvas.id = 'cpEgyptMap';
    canvas.className = 'cp-egypt-canvas';
    canvas.innerHTML =
      '<div id="cpGovTip" class="cp-gov-tip" hidden></div>' +
      '<div id="cpEgyptSvgHost" style="width:100%;display:flex;justify-content:center;"></div>' +
      '<div class="cp-choropleth-legend">' +
        '<span>كثافة المبيعات المؤكدة (بدون تخمين IP)</span>' +
        '<span class="cp-legend-swatches">أقل ' +
          CHORO_SCALE.map((c) => `<i style="background:${c}"></i>`).join('') +
        ' أعلى</span>' +
      '</div>';

    const side = document.createElement('div');
    side.className = 'cp-egypt-side';
    side.innerHTML =
      '<div id="cpGovDetailPanel"></div>' +
      '<div id="cpUnknownCard" class="cp-unknown-card" hidden></div>' +
      '<div id="cpGovList" class="cp-gov-list"></div>';

    egWrap.append(canvas, side);
    world.before(filterBar, egWrap);
    world.style.display = 'none';
    const panelEl = world.closest('section');
    if (panelEl) {
      panelEl.querySelectorAll('.deskLine, #deskEvents, #deskGeoInfo').forEach((el) => {
        el.style.display = 'none';
      });
    }

    filterBar.querySelectorAll('select').forEach((sel) => {
      sel.addEventListener('change', () => refreshEgyptGeo());
    });
    document.getElementById('cpMapResetBtn')?.addEventListener('click', () => {
      document.getElementById('cpMapDatePreset').value = 'all';
      document.getElementById('cpMapProductFilter').value = '';
      document.getElementById('cpMapStatusFilter').value = '';
      document.getElementById('cpMapSourceFilter').value = '';
      selectedGovCode = '';
      refreshEgyptGeo();
    });

    renderChoropleth({ governorates: [], unknown: { orders: 0, revenue: 0, sales_pct: 0 }, totals: { orders: 0 }, products: [] });
  }

  function populateProductFilter(products) {
    const sel = document.getElementById('cpMapProductFilter');
    if (!sel || !Array.isArray(products)) return;
    const prev = sel.value;
    const opts = ['<option value="">كل المنتجات</option>']
      .concat(products.slice(0, 50).map((p) => `<option value="${esc(p)}">${esc(p)}</option>`));
    sel.innerHTML = opts.join('');
    if (prev && products.includes(prev)) sel.value = prev;
  }

  function navigateToOrdersForGov(code) {
    if (typeof window.showTab === 'function') window.showTab('orders');
    else if (typeof window.ssV3Navigate === 'function') window.ssV3Navigate('orders');
    setTimeout(() => {
      const legacyTab = document.getElementById('tab-orders');
      if (legacyTab) {
        legacyTab.style.display = '';
        legacyTab.classList.add('active');
      }
      const sel = document.getElementById('ordGovFilter');
      if (sel) {
        sel.value = code;
        if (typeof window.renderOrders === 'function') window.renderOrders();
        sel.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }, 120);
  }

  function renderDetailPanel(row, totalOrders) {
    const box = document.getElementById('cpGovDetailPanel');
    if (!box) return;
    if (!row) {
      box.innerHTML =
        '<div class="cp-gov-empty">' +
        '<strong>اختر محافظة من الخريطة لعرض تفاصيلها</strong><br>' +
        'تُحتسب المشتريات هنا من عنوان/محافظة الطلب المؤكدة فقط، دون تخمين الموقع من الـ IP.' +
        '</div>';
      return;
    }
    const src = row.sources || {};
    const webC = Number(src.website || 0);
    const botC = Number(src.telegram_bot || 0);
    const apiC = Number(src.reseller_api || 0);
    const manC = Number(src.external_manual || 0);
    const srcSum = Math.max(1, webC + botC + apiC + manC);

    const prodsHtml = Array.isArray(row.top_products) && row.top_products.length
      ? '<div class="cp-gdp-products"><strong>الأكثر مبيعاً:</strong>' +
        row.top_products.map((p) => `<div>• ${esc(p.name)} (${p.count}) — ${fmtNum(p.revenue)} EGP</div>`).join('') +
        '</div>'
      : '';

    box.innerHTML =
      `<div class="cp-gdp-head">
        <div>
          <h4 class="cp-gdp-title">📍 ${esc(row.ar)}</h4>
          <span class="cp-gdp-sub">${esc(row.en || '')} • ${fmtNum(row.sales_pct || 0)}% من إجمالي المبيعات</span>
        </div>
        <span class="badge badge-blue">${fmtNum(row.orders || 0)} طلب</span>
      </div>
      <div class="cp-gdp-grid">
        <div class="cp-gdp-stat"><small>الإيرادات</small><strong>${fmtNum(row.revenue || 0)} EGP</strong></div>
        <div class="cp-gdp-stat"><small>متوسط الطلب (AOV)</small><strong>${fmtNum(row.aov || 0)} EGP</strong></div>
        <div class="cp-gdp-stat"><small>العملاء</small><strong>${fmtNum(row.customers || 0)}</strong></div>
        <div class="cp-gdp-stat"><small>مكتمل / ملغي</small><strong><span style="color:#059669">${row.completed_orders || 0}</span> مكتمل · <span style="color:#e11d48">${row.cancelled_orders || 0}</span> ملغي</strong></div>
      </div>
      <div class="cp-source-bar" aria-label="توزيع مصادر الطلبات">
        <span class="s-web" style="width:${(webC / srcSum) * 100}%"></span>
        <span class="s-bot" style="width:${(botC / srcSum) * 100}%"></span>
        <span class="s-api" style="width:${(apiC / srcSum) * 100}%"></span>
        <span class="s-man" style="width:${(manC / srcSum) * 100}%"></span>
      </div>
      <div class="cp-source-legend">
        <span>🔵 موقع: ${webC}</span>
        <span>🟢 بوت: ${botC}</span>
        ${apiC ? `<span>🟣 موزع: ${apiC}</span>` : ''}
        ${manC ? `<span>🟠 يدوي: ${manC}</span>` : ''}
      </div>
      ${prodsHtml}
      <button type="button" class="cp-gdp-cta" id="cpGovViewOrdersBtn">عرض طلبات محافظة ${esc(row.ar)}</button>`;

    document.getElementById('cpGovViewOrdersBtn')?.addEventListener('click', () => {
      navigateToOrdersForGov(row.code);
    });
  }

  function showTip(row) {
    const tip = document.getElementById('cpGovTip');
    if (!tip || !row) return;
    tip.hidden = false;
    tip.innerHTML =
      `<strong>📍 ${esc(row.ar)} (${esc(row.en || '')})</strong><br>` +
      `الطلبات: <b>${fmtNum(row.orders || 0)}</b> • الإيراد: <b>${fmtNum(row.revenue || 0)} EGP</b><br>` +
      `النسبة: <b>${fmtNum(row.sales_pct || 0)}%</b> • العملاء: <b>${fmtNum(row.customers || 0)}</b>`;
  }

  async function renderChoropleth(analytics) {
    if (!analytics) return;
    lastAnalytics = analytics;
    const host = document.getElementById('cpEgyptSvgHost');
    const list = document.getElementById('cpGovList');
    const unkBox = document.getElementById('cpUnknownCard');
    const tip = document.getElementById('cpGovTip');
    if (!host || !list) return;

    const ds = await loadEgyptDataset();
    const govRows = Array.isArray(analytics.governorates) ? analytics.governorates : [];
    const byCode = new Map(govRows.map((g) => [g.code, g]));
    const maxVal = Math.max(0, ...govRows.map((g) => Number(g.revenue || 0) || Number(g.orders || 0)));

    if (Array.isArray(analytics.products) && analytics.products.length) {
      populateProductFilter(analytics.products);
    }

    if (ds && Array.isArray(ds.governorates)) {
      const svgNS = 'http://www.w3.org/2000/svg';
      const svg = document.createElementNS(svgNS, 'svg');
      svg.setAttribute('viewBox', ds.viewBox || '0 0 1000 888');
      svg.setAttribute('role', 'img');
      svg.setAttribute('aria-label', 'خريطة تفاعلية لمحافظات مصر الـ 27');

      for (const poly of ds.governorates) {
        const row = byCode.get(poly.code) || {
          code: poly.code, ar: poly.ar, en: poly.en,
          orders: 0, completed_orders: 0, pending_orders: 0, cancelled_orders: 0,
          revenue: 0, customers: 0, aov: 0, sales_pct: 0, sources: {}, top_products: [],
        };
        const val = Number(row.revenue || 0) || Number(row.orders || 0);
        const path = document.createElementNS(svgNS, 'path');
        path.setAttribute('d', poly.d);
        path.setAttribute('class', 'cp-gov-poly');
        path.setAttribute('data-code', poly.code);
        path.setAttribute('data-name-ar', poly.ar);
        path.setAttribute('data-active', String(selectedGovCode === poly.code));
        path.setAttribute('fill', colorForValue(val, maxVal));
        path.setAttribute('tabindex', '0');
        path.setAttribute('role', 'button');
        path.setAttribute('aria-label', `${poly.ar}: ${row.orders || 0} طلب`);

        const title = document.createElementNS(svgNS, 'title');
        title.textContent = `${poly.ar} (${poly.en}): ${row.orders || 0} طلب · ${fmtNum(row.revenue || 0)} EGP`;
        path.appendChild(title);

        path.addEventListener('mouseenter', () => showTip(row));
        path.addEventListener('mouseleave', () => { if (tip) tip.hidden = true; });
        path.addEventListener('click', () => {
          selectedGovCode = poly.code;
          renderChoropleth(lastAnalytics);
        });
        path.addEventListener('keydown', (e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            selectedGovCode = poly.code;
            renderChoropleth(lastAnalytics);
          }
        });
        svg.appendChild(path);
      }
      host.replaceChildren(svg);
    }

    // Active governorate detail panel
    const activeRow = selectedGovCode
      ? (byCode.get(selectedGovCode) || (EGYPT_FALLBACK_NAMES[selectedGovCode]
          ? { code: selectedGovCode, ar: EGYPT_FALLBACK_NAMES[selectedGovCode][0], en: EGYPT_FALLBACK_NAMES[selectedGovCode][1], orders: 0, revenue: 0, customers: 0, aov: 0, sales_pct: 0, completed_orders: 0, cancelled_orders: 0, sources: {}, top_products: [] }
          : null))
      : (govRows.find((r) => (r.orders || 0) > 0) || null);
    renderDetailPanel(activeRow, analytics.totals?.orders || 0);

    // Separate Unknown Location bucket (zero IP guessing)
    const unk = analytics.unknown || {};
    if (unkBox) {
      if ((unk.orders || 0) > 0) {
        unkBox.hidden = false;
        unkBox.innerHTML =
          `<span>⚠️ <b>غير محدد الموقع:</b> ${fmtNum(unk.orders)} طلب · ${fmtNum(unk.revenue || 0)} EGP (${fmtNum(unk.sales_pct || 0)}%)</span>` +
          '<button type="button" id="cpUnknownViewBtn">عرضها</button>';
        document.getElementById('cpUnknownViewBtn')?.addEventListener('click', () => {
          navigateToOrdersForGov('__unknown__');
        });
      } else {
        unkBox.hidden = true;
      }
    }

    // Top active governorates leaderboard
    const activeGovs = govRows.filter((g) => (g.orders || 0) > 0).slice(0, 12);
    list.replaceChildren();
    if (!activeGovs.length) {
      list.innerHTML =
        '<div class="cp-gov-empty">لا توجد طلبات بمحافظات مؤكدة ضمن الفلتر الحالي.<br>سيتم تحديث الخريطة تلقائياً فور تسجيل طلبات تتضمن المحافظة.</div>';
      return;
    }
    const maxList = Math.max(1, ...activeGovs.map((g) => Number(g.revenue || 0) || Number(g.orders || 0)));
    for (const row of activeGovs) {
      const pct = Math.max(6, Math.round(((Number(row.revenue || 0) || Number(row.orders || 0)) / maxList) * 100));
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'cp-gov-row';
      btn.setAttribute('aria-pressed', String(selectedGovCode === row.code));
      btn.innerHTML =
        `<div class="cp-gov-row-top"><span>📍 ${esc(row.ar)}</span><span>${fmtNum(row.orders)} طلب</span></div>` +
        `<div class="cp-gov-meta"><span>${fmtNum(row.revenue || 0)} EGP</span><span>${fmtNum(row.sales_pct || 0)}%</span></div>` +
        `<div class="cp-gov-bar"><i style="width:${pct}%"></i></div>`;
      btn.addEventListener('click', () => {
        selectedGovCode = row.code;
        renderChoropleth(lastAnalytics);
      });
      list.appendChild(btn);
    }
  }

  function currentMapQueryString() {
    const params = new URLSearchParams();
    const preset = document.getElementById('cpMapDatePreset')?.value || 'all';
    if (preset !== 'all') {
      const days = Number(preset);
      const fromD = new Date(Date.now() - days * 86400000);
      params.set('date_from', fromD.toISOString().slice(0, 10));
    }
    const prod = document.getElementById('cpMapProductFilter')?.value || '';
    const status = document.getElementById('cpMapStatusFilter')?.value || '';
    const src = document.getElementById('cpMapSourceFilter')?.value || '';
    if (prod) params.set('product', prod);
    if (status) params.set('status', status);
    if (src) params.set('source', src);
    const qs = params.toString();
    return qs ? `?${qs}` : '';
  }

  async function refreshEgyptGeo() {
    if (typeof window.api !== 'function') return;
    try {
      const r = await window.api(`/admin/api/geo${currentMapQueryString()}`);
      if (r && r.analytics) {
        renderChoropleth(r.analytics);
        if (r.last_sync_at) {
          const stamp = document.getElementById('cpLastSyncStamp');
          if (stamp) stamp.textContent = `آخر مزامنة: ${r.last_sync_at}`;
        }
      }
    } catch (_) {}
  }

  /* ===================== Live Bot Health ===================== */
  async function refreshBotStatus() {
    const pill = document.getElementById('cpBotStatusBadge');
    if (!pill || typeof window.api !== 'function') return;
    try {
      const r = await window.api('/admin/api/noor-health');
      const ok = !!(r && r.telegram);
      pill.dataset.online = String(ok);
      pill.querySelector('span').textContent = ok ? 'البوت والموقع متصلان' : 'البوت يعيد الاتصال';
    } catch (_) {
      pill.dataset.online = 'false';
      pill.querySelector('span').textContent = 'تعذر فحص الاتصال';
    }
  }

  /* ===================== Compact Floating Nora AI Widget ===================== */
  function setupCompactNoraWindow() {
    const dlg = document.getElementById('ssNoraDialog');
    if (!dlg) return;

    const profile = dlg.querySelector('.ss-nora-profile');
    if (profile && !profile.querySelector('.cp-nora-hdr-info')) {
      const h2 = profile.querySelector('h2');
      const st = profile.querySelector('.ss-nora-state');
      const info = document.createElement('div');
      info.className = 'cp-nora-hdr-info';
      if (h2) info.appendChild(h2);
      if (st) info.appendChild(st);
      const portrait = profile.querySelector('.ss-nora-portrait');
      if (portrait) portrait.after(info);

      const talkBtn = profile.querySelector('#ssNoraTalk');
      if (talkBtn) {
        talkBtn.textContent = '🎙 صوت';
        talkBtn.title = 'بدء أو إيقاف الصوت';
      }

      const minBtn = document.createElement('button');
      minBtn.type = 'button';
      minBtn.className = 'cp-nora-hdr-btn';
      minBtn.title = 'تصغير';
      minBtn.setAttribute('aria-label', 'تصغير نافذة المساعد');
      minBtn.textContent = '−';
      minBtn.addEventListener('click', () => {
        dlg.classList.toggle('cp-nora-minimized');
        minBtn.textContent = dlg.classList.contains('cp-nora-minimized') ? '▢' : '−';
      });

      const expBtn = document.createElement('button');
      expBtn.type = 'button';
      expBtn.className = 'cp-nora-hdr-btn';
      expBtn.title = 'توسيع بسيط';
      expBtn.setAttribute('aria-label', 'توسيع أو تصغير العرض');
      expBtn.textContent = '⤢';
      expBtn.addEventListener('click', () => {
        dlg.classList.remove('cp-nora-minimized');
        dlg.classList.toggle('cp-nora-expanded');
        expBtn.textContent = dlg.classList.contains('cp-nora-expanded') ? '⤡' : '⤢';
      });

      const closeBtn = document.createElement('button');
      closeBtn.type = 'button';
      closeBtn.className = 'cp-nora-hdr-btn';
      closeBtn.title = 'إغلاق';
      closeBtn.setAttribute('aria-label', 'إغلاق نافذة المساعد');
      closeBtn.textContent = '×';
      closeBtn.addEventListener('click', () => {
        dlg.classList.remove('cp-nora-minimized');
        if (typeof dlg.close === 'function' && dlg.open) dlg.close();
        else dlg.removeAttribute('open');
      });

      profile.append(minBtn, expBtn, closeBtn);

      if (!dlg.querySelector('.cp-nora-quick')) {
        const quick = document.createElement('div');
        quick.className = 'cp-nora-quick';
        for (const label of ['ملخص اليوم', 'الطلبات المعلقة', 'حالة البوت', 'أفضل محافظة']) {
          const qb = document.createElement('button');
          qb.type = 'button';
          qb.textContent = label;
          qb.addEventListener('click', () => {
            const inp = dlg.querySelector('input[type="text"], textarea');
            if (inp) {
              inp.value = label;
              inp.dispatchEvent(new Event('input', { bubbles: true }));
              inp.focus();
            }
          });
          quick.appendChild(qb);
        }
        profile.after(quick);
      }
    }

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && dlg.open) {
        if (typeof dlg.close === 'function') dlg.close();
        else dlg.removeAttribute('open');
      }
    });

    if (!document.getElementById('cpNoraFab')) {
      const fab = document.createElement('button');
      fab.type = 'button';
      fab.id = 'cpNoraFab';
      fab.setAttribute('aria-label', 'فتح المساعدة نور');
      fab.innerHTML = '<i class="cp-nora-dot"></i><span>اسأل نور</span><span id="cpNoraUnread" class="cp-nora-unread" hidden>0</span>';
      fab.addEventListener('click', () => {
        unreadNoraCount = 0;
        const badge = document.getElementById('cpNoraUnread');
        if (badge) { badge.textContent = '0'; badge.hidden = true; }
        dlg.classList.remove('cp-nora-minimized');
        const mount = document.getElementById('ssNoraMount');
        const drw = document.getElementById('aiAssistantDrawer');
        if (mount && drw && !mount.contains(drw)) mount.appendChild(drw);
        if (typeof dlg.show === 'function' && !dlg.open) dlg.show();
        else if (!dlg.open) dlg.setAttribute('open', '');
      });
      document.body.appendChild(fab);
    }
  }

  function hookRender() {
    const orig = window.ssV3Render;
    if (typeof orig === 'function' && !orig._cpHooked) {
      const wrapped = function (state, live) {
        const res = orig.call(this, state, live);
        updateExecKpis(state);
        if (state && state.geo_analytics) {
          renderChoropleth(state.geo_analytics);
        }
        if (live) {
          refreshBotStatus();
        }
        return res;
      };
      wrapped._cpHooked = true;
      window.ssV3Render = wrapped;
    }
  }

  // Export clean hooks for QA & testing
  window.cpRenderChoropleth = renderChoropleth;
  window.cpUpdateExecKpis = updateExecKpis;
  window.cpRenderLiveActivity = renderLiveActivity;

  function init() {
    enforceLightMode();
    const mo = new MutationObserver(() => {
      const hasOtherTheme = Array.from(document.body.classList).some((c) => c.startsWith('theme-') && c !== 'theme-light');
      if (!document.body.classList.contains('theme-light') || hasOtherTheme) {
        enforceLightMode();
      }
    });
    mo.observe(document.body, { attributes: true, attributeFilter: ['class'] });

    restoreExecutiveLayout();
    mountEgyptMapPanel();
    setupCompactNoraWindow();
    ensureBrandLogo();
    hookRender();

    setTimeout(() => {
      refreshBotStatus();
      refreshEgyptGeo();
    }, 1500);
    setInterval(refreshBotStatus, 60000);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
