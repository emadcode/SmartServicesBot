/* SmartService Classic Executive SaaS Theme Runtime (classic-pro.js) */
(() => {
  const THEME_KEY = 'ss_theme_mode';

  function isLight() {
    return document.body.classList.contains('theme-light');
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
    const hero = home.querySelector('.neon-hero');
    const cmd = document.getElementById('deskCommandBar');

    if (hero) {
      hero.classList.remove('cyber-voice');
      if (hero.firstElementChild) hero.firstElementChild.hidden = false;
    }

    // Remove inline layout overrides left by older theme scripts
    for (const el of [home, hero, metrics, queue, chart, document.getElementById('deskArt')]) {
      if (!el) continue;
      for (const prop of ['grid-column', 'grid-row', 'inset', 'height', 'min-height']) {
        el.style.removeProperty(prop);
      }
    }

    // Order: greeting -> KPIs -> work queue -> charts -> voice/summary hero -> command bar
    const seq = [daily, metrics, queue, chart, hero, cmd].filter(Boolean);
    let anchor = null;
    for (const node of seq) {
      if (!anchor) {
        home.prepend(node);
      } else if (anchor.nextElementSibling !== node) {
        anchor.after(node);
      }
      anchor = node;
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

  function init() {
    restoreClassicLayout();
    ensureBrandLogo();
    wireThemeControls();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
