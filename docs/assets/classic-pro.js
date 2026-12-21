/* SmartService Executive SaaS Runtime (classic-pro.js v2)
 * - Clean Bento layout order (no duplicated revenue hero)
 * - Compact floating Nora AI mini-window + bottom-left FAB launcher
 * - Live Egypt Governorates Purchase Map + World Map toggle
 * - Independent Dark/Light theme persistence + live Bot health badge
 */
(() => {
  const THEME_KEY = 'ss_theme_mode';
  const EGYPT_GOVS = [
    ['CAI', 'القاهرة', 30.0444, 31.2357],
    ['GIZ', 'الجيزة', 30.0131, 31.2089],
    ['ALX', 'الإسكندرية', 31.2001, 29.9187],
    ['QAL', 'القليوبية', 30.4660, 31.1848],
    ['SHR', 'الشرقية', 30.5877, 31.5020],
    ['DKH', 'الدقهلية', 31.0409, 31.3785],
    ['BHR', 'البحيرة', 31.0379, 30.4726],
    ['GHR', 'الغربية', 30.7865, 31.0004],
    ['MNF', 'المنوفية', 30.5503, 31.0106],
    ['KFS', 'كفر الشيخ', 31.1107, 30.9388],
    ['DMT', 'دمياط', 31.4175, 31.8144],
    ['PTS', 'بورسعيد', 31.2653, 32.3019],
    ['ISM', 'الإسماعيلية', 30.5965, 32.2715],
    ['SUZ', 'السويس', 29.9668, 32.5498],
    ['FYM', 'الفيوم', 29.3084, 30.8428],
    ['BNS', 'بني سويف', 29.0661, 31.0994],
    ['MNY', 'المنيا', 28.0871, 30.7618],
    ['ASY', 'أسيوط', 27.1809, 31.1837],
    ['SHG', 'سوهاج', 26.5569, 31.6948],
    ['QNA', 'قنا', 26.1551, 32.7160],
    ['LXR', 'الأقصر', 25.6872, 32.6396],
    ['ASW', 'أسوان', 24.0889, 32.8998],
    ['RDS', 'البحر الأحمر', 27.2579, 33.8116],
    ['MTR', 'مطروح', 31.3543, 27.2373],
    ['NSN', 'شمال سيناء', 31.1316, 33.7984],
    ['SSN', 'جنوب سيناء', 28.2364, 33.6254],
    ['NVL', 'الوادي الجديد', 25.4390, 30.5586],
  ];

  let activeMapMode = 'egypt';
  let selectedGovCode = '';
  let lastGovRows = [];

  function isLight() {
    return document.body.classList.contains('theme-light');
  }

  function esc(s) {
    return String(s ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[c]));
  }

  function projEgypt(lat, lng) {
    const x = ((lng - 24.5) / 12.5) * 380 + 20;
    const y = ((31.8 - lat) / 10.2) * 360 + 20;
    return [Math.round(x * 10) / 10, Math.round(y * 10) / 10];
  }

  function applyTheme(mode, persist = true) {
    const light = mode === 'light';
    document.body.classList.toggle('theme-light', light);
    document.documentElement.style.colorScheme = light ? 'light' : 'dark';
    if (persist) {
      try { localStorage.setItem(THEME_KEY, light ? 'light' : 'dark'); } catch (_) {}
    }
    syncThemeButtons();
  }

  function syncThemeButtons() {
    const light = isLight();
    const label = light ? '🌙 الوضع الليلي' : '☀️ الوضع النهاري';
    const shortLabel = light ? '🌙' : '☀️';
    const tip = light ? 'التبديل إلى الوضع الليلي' : 'التبديل إلى الوضع النهاري';
    const topBtn = document.getElementById('neonThemeToggle');
    if (topBtn) {
      topBtn.textContent = window.innerWidth <= 680 ? shortLabel : label;
      topBtn.setAttribute('aria-label', tip);
      topBtn.setAttribute('title', tip);
      topBtn.setAttribute('aria-pressed', String(light));
    }
    const authBtn = document.getElementById('cpAuthThemeToggle');
    if (authBtn) {
      authBtn.textContent = label;
      authBtn.setAttribute('aria-label', tip);
      authBtn.setAttribute('aria-pressed', String(light));
    }
  }

  function restoreClassicLayout() {
    const wrap = document.getElementById('adminWrap');
    if (!wrap) return;
    wrap.classList.remove('cyber-city');
    wrap.classList.add('classic-pro');

    const home = document.getElementById('ssV3Overview');
    if (!home) return;
    const daily = document.getElementById('daily');
    const metrics = document.getElementById('ccMetrics');
    const queue = document.getElementById('workQueue');
    const chart = home.querySelector('.neon-primary-grid');
    const mapPanel = document.getElementById('neonWorld')?.closest('section');
    const hero = home.querySelector('.neon-hero');
    const cmdWrap = document.getElementById('deskCmdWrap') || document.getElementById('deskCommandBar');

    if (hero) hero.classList.remove('cyber-voice');
    for (const el of [home, hero, metrics, queue, chart, mapPanel, document.getElementById('deskArt')]) {
      if (!el) continue;
      for (const prop of ['grid-column', 'grid-row', 'inset', 'height', 'min-height']) {
        el.style.removeProperty(prop);
      }
    }

    // International SaaS Bento flow: Greeting -> KPIs -> Queue -> Charts -> Egypt Map -> AI Voice/Command Bar
    const seq = [daily, metrics, queue, chart, mapPanel, hero, cmdWrap].filter(Boolean);
    let anchor = null;
    for (const node of seq) {
      if (!anchor) {
        home.prepend(node);
      } else if (anchor.nextElementSibling !== node) {
        anchor.after(node);
      }
      anchor = node;
    }

    // Add live Telegram Bot pill inside #daily
    if (daily && !document.getElementById('cpBotStatusBadge')) {
      const meta = document.createElement('div');
      meta.className = 'cp-daily-meta';
      const timeEl = daily.querySelector('time');
      if (timeEl) meta.appendChild(timeEl);
      const pill = document.createElement('span');
      pill.id = 'cpBotStatusBadge';
      pill.className = 'cp-bot-pill';
      pill.dataset.online = 'false';
      pill.innerHTML = '<i></i><span>فحص البوت…</span>';
      meta.prepend(pill);
      daily.appendChild(meta);
    }
  }

  function buildEgyptMapSvg() {
    const svgNS = 'http://www.w3.org/2000/svg';
    const el = (tag, attrs = {}) => {
      const n = document.createElementNS(svgNS, tag);
      for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
      return n;
    };
    const svg = el('svg', {
      viewBox: '0 0 420 400',
      role: 'img',
      'aria-label': 'خريطة محافظات مصر لرصد المشتريات والزيارات',
    });
    // Simplified accurate outline of Egypt + Sinai Peninsula in calibrated [lng 24.5..37, lat 21.6..31.8]
    const outline = el('path', {
      class: 'cp-egypt-outline',
      d: [
        'M35 32',       // Sallum / Libya NW
        'L104 35',      // Marsa Matruh
        'L185 41',      // Alexandria
        'L216 28',      // Rosetta / Baltim Delta
        'L240 31',      // Damietta
        'L257 39',      // Port Said
        'L280 45',      // North Sinai
        'L318 44',      // Arish / Rafah
        'L337 104',     // Taba / Aqaba
        'L300 148',     // Sharm El Sheikh tip
        'L268 92',      // Gulf of Suez east
        'L262 88',      // Suez
        'L274 134',     // Gulf of Suez west
        'L304 182',     // Hurghada
        'L324 236',     // Marsa Alam
        'L356 302',     // Shalateen
        'L388 366',     // Halayeb / SE corner
        'L35 366',      // Sudan border / SW corner
        'Z',
      ].join(' '),
    });
    // Nile River + Delta branches
    const nileMain = el('path', {
      class: 'cp-egypt-nile',
      d: 'M275 365 Q277 325 275 292 Q265 256 268 232 Q252 212 232 190 Q218 164 216 146 Q216 118 225 82',
    });
    const nileW = el('path', { class: 'cp-egypt-nile', d: 'M225 82 Q210 56 196 36' });
    const nileE = el('path', { class: 'cp-egypt-nile', d: 'M225 82 Q234 56 240 33' });
    svg.append(outline, nileMain, nileW, nileE);

    const pinLayer = el('g', { id: 'cpEgyptPins' });
    svg.appendChild(pinLayer);
    return svg;
  }

  function mountEgyptMapPanel() {
    const world = document.getElementById('neonWorld');
    if (!world || document.getElementById('cpEgyptWrap')) return;
    const panel = world.closest('section');
    const head = panel?.querySelector('.neon-panel-head');

    if (head && !document.getElementById('cpMapModeTabs')) {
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
          const egWrap = document.getElementById('cpEgyptWrap');
          if (egWrap) egWrap.hidden = activeMapMode !== 'egypt';
          world.style.display = activeMapMode === 'world' ? '' : 'none';
        });
      });
      head.appendChild(tabs);
      const h2 = head.querySelector('h2');
      if (h2) h2.textContent = 'رصد المشتريات والزيارات حسب المحافظة';
    }

    const egWrap = document.createElement('div');
    egWrap.id = 'cpEgyptWrap';
    egWrap.className = 'cp-egypt-grid';

    const canvas = document.createElement('div');
    canvas.id = 'cpEgyptMap';
    canvas.className = 'cp-egypt-canvas';
    canvas.appendChild(buildEgyptMapSvg());

    const tip = document.createElement('div');
    tip.id = 'cpGovTip';
    tip.className = 'cp-gov-tip';
    tip.hidden = true;
    canvas.appendChild(tip);

    const list = document.createElement('div');
    list.id = 'cpGovList';
    list.className = 'cp-gov-list';

    egWrap.append(canvas, list);
    world.before(egWrap);
    world.style.display = 'none';
    renderEgyptMap([], []);
  }

  function resolveGovFromClient(geo, fallbackText) {
    if (!geo && !fallbackText) return null;
    const city = String(geo?.city || '').toLowerCase();
    const country = String(geo?.country || '').toUpperCase();
    const lat = Number(geo?.lat), lng = Number(geo?.lng);
    if (country && country !== 'EG') return null;
    for (const [code, ar, glat, glng] of EGYPT_GOVS) {
      if (city && (city.includes(ar.toLowerCase()) || city.includes(code.toLowerCase()))) {
        return { code, ar, lat: glat, lng: glng };
      }
    }
    if (Number.isFinite(lat) && Number.isFinite(lng) && lat >= 21.5 && lat <= 32.0 && lng >= 24.5 && lng <= 37.0) {
      let best = EGYPT_GOVS[0], bestD = Infinity;
      for (const row of EGYPT_GOVS) {
        const d = (row[2] - lat) ** 2 + ((row[3] - lng) * Math.cos((lat * Math.PI) / 180)) ** 2;
        if (d < bestD) { bestD = d; best = row; }
      }
      return { code: best[0], ar: best[1], lat: best[2], lng: best[3] };
    }
    return null;
  }

  function renderEgyptMap(govRows, fallbackOrders) {
    const pinLayer = document.getElementById('cpEgyptPins');
    const list = document.getElementById('cpGovList');
    const tip = document.getElementById('cpGovTip');
    if (!pinLayer || !list || !tip) return;

    let rows = Array.isArray(govRows) ? govRows.filter((r) => r && r.code) : [];
    if (!rows.length && Array.isArray(fallbackOrders) && fallbackOrders.length) {
      const map = new Map();
      for (const o of fallbackOrders) {
        const g = o.governorate_code
          ? EGYPT_GOVS.find((x) => x[0] === o.governorate_code)
          : null;
        const resolved = g
          ? { code: g[0], ar: g[1], lat: g[2], lng: g[3] }
          : resolveGovFromClient(o.geo, o.service);
        if (!resolved) continue;
        if (!map.has(resolved.code)) {
          map.set(resolved.code, {
            ...resolved, orders: 0, revenue: 0, visits: 0, last_service: '', last_order_at: '', sources: {}
          });
        }
        const b = map.get(resolved.code);
        b.orders += 1;
        b.revenue = Math.round((b.revenue + (Number(o.amount || o.total || 0) || 0)) * 100) / 100;
        if (o.service) b.last_service = String(o.service).slice(0, 60);
        if (o.date) b.last_order_at = String(o.date);
      }
      rows = Array.from(map.values()).sort((a, b) => (b.orders - a.orders) || (b.visits - a.visits));
    }
    lastGovRows = rows;

    const svgNS = 'http://www.w3.org/2000/svg';
    pinLayer.replaceChildren();
    const byCode = new Map(rows.map((r) => [r.code, r]));
    const maxOrders = Math.max(1, ...rows.map((r) => r.orders || 0), ...rows.map((r) => r.visits || 0));

    // Track placed SVG labels so nearby Delta governorates never overlap
    const placedLabels = [];
    const labelOrder = [
      ...rows.filter((r) => r.code === selectedGovCode),
      ...rows.filter((r) => r.code !== selectedGovCode),
    ];
    const showLabelFor = new Set();
    for (const r of labelOrder) {
      const [lx, ly] = projEgypt(r.lat, r.lng);
      const collides = placedLabels.some(([px, py]) => Math.hypot(lx - px, ly - py) < 46);
      if (!collides || r.code === selectedGovCode) {
        showLabelFor.add(r.code);
        placedLabels.push([lx, ly]);
      }
    }

    // Faint reference dots for major governorates
    for (const [code, ar, lat, lng] of EGYPT_GOVS) {
      const [x, y] = projEgypt(lat, lng);
      const data = byCode.get(code);
      if (!data) {
        const dot = document.createElementNS(svgNS, 'circle');
        dot.setAttribute('cx', x);
        dot.setAttribute('cy', y);
        dot.setAttribute('r', '2.5');
        dot.setAttribute('fill', 'var(--cp-map-stroke)');
        dot.setAttribute('opacity', '0.42');
        const title = document.createElementNS(svgNS, 'title');
        title.textContent = ar;
        dot.appendChild(title);
        pinLayer.appendChild(dot);
        continue;
      }
      const g = document.createElementNS(svgNS, 'g');
      g.setAttribute('class', 'cp-gov-pin');
      g.dataset.code = code;
      g.dataset.active = String(selectedGovCode === code);
      const weight = data.orders > 0 ? data.orders : data.visits;
      const r = 5 + Math.min(8, Math.round((weight / maxOrders) * 7));

      const tNode = document.createElementNS(svgNS, 'title');
      tNode.textContent = `${ar}: ${data.orders} طلب · ${data.visits} زيارة`;
      g.appendChild(tNode);

      if (data === rows[0] || selectedGovCode === code) {
        const halo = document.createElementNS(svgNS, 'circle');
        halo.setAttribute('cx', x);
        halo.setAttribute('cy', y);
        halo.setAttribute('r', String(r + 3));
        halo.setAttribute('class', 'cp-gov-halo');
        g.appendChild(halo);
      }

      const c = document.createElementNS(svgNS, 'circle');
      c.setAttribute('cx', x);
      c.setAttribute('cy', y);
      c.setAttribute('r', String(r));
      c.setAttribute('fill', data.orders > 0 ? '#2563EB' : '#06B6D4');
      c.setAttribute('stroke', '#FFFFFF');
      c.setAttribute('stroke-width', '1.8');
      g.appendChild(c);

      if (showLabelFor.has(code)) {
        const lbl = document.createElementNS(svgNS, 'text');
        lbl.setAttribute('x', x);
        lbl.setAttribute('y', y - r - 5);
        lbl.setAttribute('text-anchor', 'middle');
        lbl.setAttribute('font-size', '10.5');
        lbl.setAttribute('font-weight', '700');
        lbl.setAttribute('fill', 'var(--cp-ink)');
        lbl.textContent = ar;
        g.appendChild(lbl);
      }

      g.addEventListener('click', () => selectGov(code));
      g.addEventListener('mouseenter', () => showGovTip(data));
      pinLayer.appendChild(g);
    }

    list.replaceChildren();
    if (!rows.length) {
      const empty = document.createElement('div');
      empty.className = 'cp-gov-empty';
      empty.innerHTML =
        '<strong>لا توجد بيانات محافظات مسجّلة بعد</strong><br>' +
        'بمجرد إتمام طلبات جديدة من الموقع أو البوت، سيُرصَد موقع المحافظة تلقائياً وتظهر هنا بالعدد والمبيعات (بدون أي أرقام وهمية).';
      list.appendChild(empty);
      tip.hidden = true;
      return;
    }

    for (const row of rows) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'cp-gov-row';
      btn.setAttribute('aria-pressed', String(selectedGovCode === row.code));
      const pct = Math.max(8, Math.round(((row.orders > 0 ? row.orders : row.visits) / maxOrders) * 100));
      btn.innerHTML =
        `<div class="cp-gov-row-top"><span>📍 ${esc(row.ar)}</span><span>${row.orders} طلب</span></div>` +
        `<div class="cp-gov-meta"><span>${row.visits} زيارة</span><span>${Number(row.revenue || 0).toLocaleString('en-US')} EGP</span></div>` +
        `<div class="cp-gov-bar"><i style="width:${pct}%"></i></div>`;
      btn.addEventListener('click', () => selectGov(row.code));
      list.appendChild(btn);
    }

    if (selectedGovCode && byCode.has(selectedGovCode)) {
      showGovTip(byCode.get(selectedGovCode));
    } else if (rows.length) {
      showGovTip(rows[0]);
    }
  }

  function showGovTip(row) {
    const tip = document.getElementById('cpGovTip');
    if (!tip || !row) return;
    const srcMap = row.sources || {};
    const srcParts = [];
    if (srcMap.telegram_bot) srcParts.push(`بوت: ${srcMap.telegram_bot}`);
    if (srcMap.website) srcParts.push(`موقع: ${srcMap.website}`);
    tip.hidden = false;
    tip.innerHTML =
      `<strong>📍 محافظة ${esc(row.ar)}</strong><br>` +
      `🛒 المشتريات: <b>${row.orders}</b> · 💰 <b>${Number(row.revenue || 0).toLocaleString('en-US')} EGP</b><br>` +
      `👁️ الزيارات: <b>${row.visits}</b>` +
      (srcParts.length ? ` · ${esc(srcParts.join(' / '))}` : '') +
      (row.last_service ? `<br>📦 آخر خدمة: ${esc(row.last_service)}` : '');
  }

  function selectGov(code) {
    selectedGovCode = selectedGovCode === code ? '' : code;
    renderEgyptMap(lastGovRows, []);
  }

  async function refreshEgyptGeo() {
    try {
      const apiFn = window.api;
      if (typeof apiFn !== 'function') return;
      const r = await apiFn('/admin/api/geo');
      if (r && Array.isArray(r.governorates)) {
        renderEgyptMap(r.governorates, r.orders_geo || []);
      }
    } catch (_) {}
  }

  async function refreshBotStatus() {
    const pill = document.getElementById('cpBotStatusBadge');
    if (!pill || typeof window.api !== 'function') return;
    try {
      const r = await window.api('/admin/api/noor-health');
      const ok = !!(r && r.telegram);
      pill.dataset.online = String(ok);
      pill.querySelector('span').textContent = ok ? 'بوت تيليجرام متصل' : 'البوت يعيد الاتصال';
    } catch (_) {
      pill.dataset.online = 'false';
      pill.querySelector('span').textContent = 'تحقق من اتصال البوت';
    }
  }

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
        talkBtn.title = 'بدء / إيقاف المحادثة الصوتية مع نورا';
      }

      const expBtn = document.createElement('button');
      expBtn.type = 'button';
      expBtn.className = 'cp-nora-hdr-btn';
      expBtn.title = 'توسيع / تصغير';
      expBtn.setAttribute('aria-label', 'توسيع أو تصغير نافذة نورا');
      expBtn.textContent = '⤢';
      expBtn.addEventListener('click', () => {
        dlg.classList.toggle('cp-nora-expanded');
        expBtn.textContent = dlg.classList.contains('cp-nora-expanded') ? '⤡' : '⤢';
      });

      const closeBtn = document.createElement('button');
      closeBtn.type = 'button';
      closeBtn.className = 'cp-nora-hdr-btn';
      closeBtn.title = 'إغلاق';
      closeBtn.setAttribute('aria-label', 'إغلاق نافذة نورا');
      closeBtn.textContent = '×';
      closeBtn.addEventListener('click', () => {
        if (typeof dlg.close === 'function' && dlg.open) dlg.close();
        else dlg.removeAttribute('open');
      });

      profile.append(expBtn, closeBtn);
    }

    if (!document.getElementById('cpNoraFab')) {
      const fab = document.createElement('button');
      fab.type = 'button';
      fab.id = 'cpNoraFab';
      fab.setAttribute('aria-label', 'فتح المساعدة نورا');
      fab.innerHTML = '<span>✦</span><span>اسأل نور</span>';
      fab.addEventListener('click', () => {
        const mount = document.getElementById('ssNoraMount');
        const drw = document.getElementById('aiAssistantDrawer');
        if (mount && drw && !mount.contains(drw)) mount.appendChild(drw);
        if (typeof window.ssV3Navigate === 'function') window.ssV3Navigate('nora');
        else if (typeof window.toggleAiAssistantDrawer === 'function') window.toggleAiAssistantDrawer(true);
        else if (dlg && !dlg.open) dlg.showModal();
      });
      document.body.appendChild(fab);
    }
  }

  function wireThemeControls() {
    let saved = '';
    try { saved = localStorage.getItem(THEME_KEY) || ''; } catch (_) {}
    if (saved === 'light' || saved === 'dark') {
      applyTheme(saved, false);
    } else {
      syncThemeButtons();
    }

    const topBtn = document.getElementById('neonThemeToggle');
    if (topBtn && !topBtn.dataset.cpWired) {
      topBtn.dataset.cpWired = '1';
      topBtn.addEventListener('click', (ev) => {
        ev.preventDefault();
        ev.stopImmediatePropagation();
        applyTheme(isLight() ? 'dark' : 'light', true);
      }, true);
    }

    const gate = document.getElementById('adminAuthGate');
    if (gate && !document.getElementById('cpAuthThemeToggle')) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.id = 'cpAuthThemeToggle';
      btn.className = 'cp-auth-theme-btn';
      btn.addEventListener('click', () => applyTheme(isLight() ? 'dark' : 'light', true));
      gate.appendChild(btn);
      syncThemeButtons();
    }

    const mo = new MutationObserver(() => syncThemeButtons());
    mo.observe(document.body, { attributes: true, attributeFilter: ['class'] });
    window.addEventListener('resize', syncThemeButtons, { passive: true });
  }

  function ensureBrandLogo() {
    const mark = document.querySelector('#ssV3Sidebar .cc-mark');
    if (mark && !mark.querySelector('img')) {
      const img = document.createElement('img');
      img.src = './brand_logo.svg';
      img.alt = 'SmartService';
      img.width = 36;
      img.height = 36;
      mark.replaceChildren(img);
    }
    const gateImg = document.querySelector('#adminAuthGate .vx-auth-logo-wrap img');
    if (gateImg && !gateImg.getAttribute('src')?.includes('brand_logo.svg')) {
      gateImg.src = './brand_logo.svg';
      gateImg.alt = 'SmartService Admin';
    }
  }

  function hookRender() {
    const orig = window.ssV3Render;
    if (typeof orig === 'function' && !orig._cpHooked) {
      const wrapped = function (state, live) {
        const res = orig.call(this, state, live);
        if (state && (Array.isArray(state.geo_governorates) || Array.isArray(state.geo_purchases))) {
          renderEgyptMap(state.geo_governorates || [], state.geo_purchases || []);
        }
        if (live) {
          refreshBotStatus();
          refreshEgyptGeo();
        }
        return res;
      };
      wrapped._cpHooked = true;
      window.ssV3Render = wrapped;
    }
  }

  // Expose helper for QA/external refreshes
  window.cpRenderEgyptMap = renderEgyptMap;

  function init() {
    restoreClassicLayout();
    mountEgyptMapPanel();
    setupCompactNoraWindow();
    ensureBrandLogo();
    wireThemeControls();
    hookRender();
    setTimeout(() => {
      refreshBotStatus();
      refreshEgyptGeo();
    }, 1800);
    setInterval(refreshBotStatus, 60000);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
