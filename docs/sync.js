/**
 * SmartServices Core Sync Engine & Real-Time Bridge
 * Interconnects Storefront (index.html), Dashboard (admin.html), and Telegram Bot
 * Works 100% seamlessly on GitHub Pages in Standalone Mode & Hybrid API Mode
 */
(function(window) {
  'use strict';

  const BOT_DATA_BASE = 'https://raw.githubusercontent.com/emadcode/SmartServicesBot/bot-data/bot_data';
  const qs = new URLSearchParams(window.location.search);
  const _isStaticHostUrl = (u) => {
    const s = String(u || '').trim();
    if (/smartservicesbot\.pages\.dev/i.test(s)) return false;
    return /(pages\.dev|github\.io|netlify\.app|vercel\.app)/i.test(s);
  };
  const _normalizeUrlCandidate = (u) => {
    const s = String(u || '').trim().replace(/\/+$/, '');
    if (!s) return '';
    if (!/^https?:\/\//i.test(s)) {
      return !s.includes('.') ? `https://${s}.onrender.com` : `https://${s}`;
    }
    return s;
  };
  const _extractOrigin = (u) => {
    const norm = _normalizeUrlCandidate(u);
    if (!norm) return '';
    try {
      const parsed = new URL(norm);
      if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return '';
      return parsed.origin.toLowerCase();
    } catch (e) {
      return '';
    }
  };
  const _isLocalDevOrigin = (originStr) => {
    try {
      const parsed = new URL(originStr);
      return parsed.hostname === 'localhost' || parsed.hostname === '127.0.0.1';
    } catch (e) {
      return false;
    }
  };
  const _allowedApiOrigins = new Set(['https://smartservicesbot.pages.dev']);
  try {
    if (window.location && window.location.origin && /^https?:\/\//i.test(window.location.origin)) {
      _allowedApiOrigins.add(window.location.origin.toLowerCase());
    }
  } catch (e) {}
  const _allowApiOrigin = (u) => {
    const norm = _normalizeUrlCandidate(u);
    if (!norm || _isStaticHostUrl(norm)) return;
    const origin = _extractOrigin(norm);
    if (origin) _allowedApiOrigins.add(origin);
  };
  const _isAllowedApiUrl = (u) => {
    const norm = _normalizeUrlCandidate(u);
    if (!norm || _isStaticHostUrl(norm)) return false;
    const origin = _extractOrigin(norm);
    if (!origin) return false;
    if (_isLocalDevOrigin(origin)) return true;
    return _allowedApiOrigins.has(origin);
  };

  const _isAdminContext = () => {
    try {
      return /(?:^|\/)admin(?:$|\/|\.html$)/i.test(window.location.pathname || '');
    } catch (e) { return false; }
  };
  const _adminOrigin = _isAdminContext() ? window.location.origin : '';

  let _lastGhApiCheckAt = 0;
  let apiUrl = '';
  const rawQsApi = (qs.get('api') || '').trim();
  if (_adminOrigin) {
    apiUrl = _adminOrigin;
  } else if (rawQsApi) {
    if (_isAllowedApiUrl(rawQsApi)) {
      apiUrl = _normalizeUrlCandidate(rawQsApi);
      localStorage.setItem('ss_api_url', apiUrl);
    } else {
      apiUrl = '';
      localStorage.removeItem('ss_api_url');
    }
  } else {
    const storedApi = (localStorage.getItem('ss_api_url') || '').trim();
    if (storedApi && _isAllowedApiUrl(storedApi)) {
      apiUrl = _normalizeUrlCandidate(storedApi);
    } else if (storedApi) {
      apiUrl = '';
      localStorage.removeItem('ss_api_url');
    }
  }
  let adminToken = _isAdminContext()
    ? (sessionStorage.getItem('ss_admin_key') || '').trim()
    : '';
  if (_isAdminContext()) localStorage.removeItem('ss_admin_key');
  let _discoverPromise = null;

  // BroadcastChannel for instant cross-tab & cross-page synchronization
  let channel = null;
  try {
    if (typeof BroadcastChannel !== 'undefined') {
      channel = new BroadcastChannel('smartservices_sync_hub');
    }
  } catch (e) {
    console.warn('BroadcastChannel not supported', e);
  }

  // In-memory Telegram Mini App session state (never stored in localStorage)
  let _tgInitData = '';
  let _sessionToken = '';
  let _verifiedTelegramId = '';
  let _verifiedUser = null;
  let _sessionPromise = null;

  const _readTelegramWebApp = () => {
    try {
      const wa = window.Telegram && window.Telegram.WebApp;
      if (wa) {
        if (typeof wa.ready === 'function') wa.ready();
        if (typeof wa.expand === 'function') wa.expand();
        if (wa.initData && typeof wa.initData === 'string' && wa.initData.trim()) {
          _tgInitData = wa.initData.trim();
        }
      }
    } catch (e) {}
    return _tgInitData;
  };
  _readTelegramWebApp();

  const SmartSync = {
    getApiUrl() { return apiUrl; },
    getAdminToken() { return adminToken; },
    getInitData() { return _tgInitData || _readTelegramWebApp(); },
    hasTelegramInitData() { return !!this.getInitData(); },
    getSessionToken() { return _sessionToken; },
    getVerifiedTelegramId() { return _verifiedTelegramId; },
    getVerifiedUser() { return _verifiedUser; },
    isTelegramSignedIn() { return !!(_sessionToken && _verifiedTelegramId); },

    async initTelegramSession(force = false) {
      if (_sessionToken && _verifiedTelegramId && !force) {
        return { ok: true, token: _sessionToken, telegram_id: _verifiedTelegramId, user: _verifiedUser };
      }
      if (_sessionPromise && !force) return _sessionPromise;
      const initData = this.getInitData();
      if (!initData) {
        _sessionToken = '';
        _verifiedTelegramId = '';
        _verifiedUser = null;
        return { ok: false, error: 'no_init_data' };
      }
      _sessionPromise = (async () => {
        try {
          const res = await this.fetchApi('/api/public/session', {
            method: 'POST',
            body: JSON.stringify({ initData })
          });
          const data = await res.json().catch(() => ({}));
          if (res.ok && data && data.ok && data.token && data.telegram_id) {
            _sessionToken = String(data.token);
            _verifiedTelegramId = String(data.telegram_id);
            _verifiedUser = {
              telegram_id: _verifiedTelegramId,
              username: data.username || '',
              first_name: data.first_name || ''
            };
            return { ok: true, token: _sessionToken, telegram_id: _verifiedTelegramId, user: _verifiedUser };
          }
          _sessionToken = '';
          _verifiedTelegramId = '';
          _verifiedUser = null;
          return { ok: false, error: (data && data.error) || 'unauthorized' };
        } catch (e) {
          _sessionToken = '';
          _verifiedTelegramId = '';
          _verifiedUser = null;
          return { ok: false, error: 'network_error' };
        }
      })();
      try { return await _sessionPromise; } finally { _sessionPromise = null; }
    },
    
    setApiUrl(url) {
      if (_adminOrigin) {
        apiUrl = _adminOrigin;
        return String(url || '').replace(/\/+$/, '') === _adminOrigin;
      }
      if (!url || !_isAllowedApiUrl(url)) {
        apiUrl = '';
        localStorage.removeItem('ss_api_url');
        this.broadcast('API_URL_CHANGED', { url: '' });
        return false;
      }
      apiUrl = _normalizeUrlCandidate(url);
      localStorage.setItem('ss_api_url', apiUrl);
      this.broadcast('API_URL_CHANGED', { url: apiUrl });
      this.pingServer();
      return true;
    },

    setAdminToken(token) {
      adminToken = (token || '').trim();
      if (_isAdminContext()) {
        if (adminToken) {
          localStorage.removeItem('ss_admin_key');
          sessionStorage.setItem('ss_admin_key', adminToken);
        } else {
          localStorage.removeItem('ss_admin_key');
          sessionStorage.removeItem('ss_admin_key');
        }
      }
      this.broadcast('TOKEN_CHANGED', { hasToken: !!adminToken });
    },

    broadcast(type, payload = {}) {
      if (channel) {
        channel.postMessage({ type, payload, timestamp: Date.now() });
      }
    },

    onMessage(callback) {
      if (channel) {
        channel.onmessage = (event) => {
          if (event && event.data && typeof callback === 'function') {
            callback(event.data);
          }
        };
      }
    },

    getLocalPrices() {
      try {
        return JSON.parse(localStorage.getItem('ss_custom_prices') || '{}');
      } catch(e) {
        return {};
      }
    },

    setLocalPrice(id, price) {
      const prices = this.getLocalPrices();
      if (price !== null && price !== undefined) {
        prices[id] = parseFloat(price);
      } else {
        delete prices[id];
      }
      localStorage.setItem('ss_custom_prices', JSON.stringify(prices));
      this.broadcast('PRICES_UPDATED', { service_id: id, price, prices });
      return prices;
    },

    async fetchApi(path, options = {}, _retried = false) {

      const isAdminReq = String(path || '').startsWith('/admin') || _isAdminContext();
      const method = String(options.method || 'GET').toUpperCase();
      const route = String(path || '');
      const mayRetry = !_retried && ['GET', 'HEAD'].includes(method) &&
        !route.startsWith('/webhook/') && !route.startsWith('/api/v1/webhook/');
      // Session/initData and authorization headers never follow public tunnel discovery.
      const requestHeaders = options.headers || {};
      const hasCustomerCredential = route === '/api/public/session' || !!_sessionToken ||
        !!(requestHeaders.Authorization || requestHeaders.authorization || requestHeaders['X-Session-Token']);
      const customerOrigin = hasCustomerCredential && !isAdminReq
        ? (_isLocalDevOrigin(window.location.origin) ? window.location.origin : 'https://smartservicesbot.pages.dev') : '';
      if (!apiUrl && !customerOrigin) {
        await this.autoDiscoverApi();
      }
      if (!apiUrl && !customerOrigin) throw new Error('No API configured');
      if (isAdminReq && (!_adminOrigin || apiUrl !== _adminOrigin)) throw new Error('Unsafe admin API origin');
      const buildHeaders = () => {
        const hdrs = {
          'Content-Type': 'application/json',
          ...(options.headers || {})
        };
        if (isAdminReq && adminToken && !hdrs['X-Admin-Key']) {
          hdrs['X-Admin-Key'] = adminToken;
        }
        if (_sessionToken && !hdrs.Authorization && !hdrs.authorization) {
          hdrs.Authorization = `Bearer ${_sessionToken}`;
        }
        return hdrs;
      };
      const timeoutMs = Number(options.timeoutMs) || ((options.method && String(options.method).toUpperCase() === 'POST') ? 22000 : 10000);
      const doReq = async () => {
        const url = `${customerOrigin || apiUrl}${path.startsWith('/') ? path : '/' + path}`;
        const ctrl = (!options.signal && typeof AbortController !== 'undefined') ? new AbortController() : null;
        const timer = ctrl ? setTimeout(() => ctrl.abort(), timeoutMs) : null;
        try {
          const reqOpts = { ...options, headers: buildHeaders() };
          delete reqOpts.timeoutMs;
          if (ctrl) reqOpts.signal = ctrl.signal;
          if (isAdminReq || customerOrigin) {
            if (new URL(url).origin !== (customerOrigin || _adminOrigin)) throw new Error('Unsafe authenticated request');
            reqOpts.redirect = 'error';
          }
          return await fetch(url, reqOpts);
        } finally {
          if (timer) clearTimeout(timer);
        }
      };
      try {
        const res = await doReq();
        if (!res.ok && mayRetry && !customerOrigin && [404, 502, 503, 521, 530].includes(res.status)) {
          const fresh = await this.autoDiscoverApi('skip_current');
          if (fresh) return this.fetchApi(path, options, true);
        }
        return res;
      } catch (err) {
        if (mayRetry && !customerOrigin) {
          const fresh = await this.autoDiscoverApi('skip_current');
          if (fresh) return this.fetchApi(path, options, true);
        }
        throw err;
      }
    },

    async fetchPublicStoreFallback() {
      const ts = Date.now();
      const urls = [
        `${BOT_DATA_BASE}/public_store.json?v=${ts}`,
        `https://cdn.jsdelivr.net/gh/emadcode/SmartServicesBot@bot-data/bot_data/public_store.json?v=${ts}`,
        `./products.json?v=${ts}`
      ];
      for (const u of urls) {
        try {
          const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
          const timer = ctrl ? setTimeout(() => ctrl.abort(), 5000) : null;
          const res = await fetch(u, { cache: 'no-store', signal: ctrl ? ctrl.signal : undefined });
          if (timer) clearTimeout(timer);
          if (res.ok) {
            const data = await res.json();
            if (data && data.public_api_url) _allowApiOrigin(data.public_api_url);
            return data;
          }
        } catch (e) {}
      }
      return null;
    },

    async autoDiscoverApi(force = false) {
      if (_adminOrigin) {
        apiUrl = _adminOrigin;
        return apiUrl;
      }
      if (_discoverPromise && !force) return _discoverPromise;
      _discoverPromise = (async () => {
        const probeHealth = async (base, timeoutMs = 4000) => {
          const clean = (base || '').trim().replace(/\/+$/, '');
          if (!clean || !clean.startsWith('http') || !_isAllowedApiUrl(clean)) return '';
          try {
            const ctrl = new AbortController();
            const t = setTimeout(() => ctrl.abort(), timeoutMs);
            const r = await fetch(`${clean}/health`, { cache: 'no-store', signal: ctrl.signal });
            clearTimeout(t);
            if (!r.ok) return '';
            const ct = (r.headers.get('content-type') || '').toLowerCase();
            if (!ct.includes('application/json')) return '';
            const data = await r.json().catch(() => null);
            return (data && data.bot === 'SmartServicesBot') ? clean : '';
          } catch (e) {
            return '';
          }
        };

        // 1. Check current apiUrl quickly unless explicitly skipping it
        if (apiUrl && force !== 'skip_current') {
          const okCur = await probeHealth(apiUrl, 3200);
          if (okCur) return okCur;
        }

        // 1b. Prefer permanent stable same-origin Cloudflare Pages proxy first (avoids chasing ephemeral trycloudflare URLs)
        const permProxy = 'https://smartservicesbot.pages.dev';
        if (force !== 'skip_current' || apiUrl !== permProxy) {
          const proxyOk = await probeHealth(permProxy, 4500);
          if (proxyOk) {
            apiUrl = proxyOk;
            localStorage.setItem('ss_api_url', apiUrl);
            this.broadcast('API_URL_CHANGED', { url: apiUrl });
            return apiUrl;
          }
        }

        // 2. Fallback: Discover live Bot API endpoints in parallel from resilient mirrors
        const cfgEntries = [];
        const tsNow = Date.now();
        const fetchWithTimeout = async (u, opts = {}, ms = 4500) => {
          const ctrl = new AbortController();
          const t = setTimeout(() => ctrl.abort(), ms);
          try {
            return await fetch(u, { ...opts, cache: 'no-store', signal: ctrl.signal });
          } finally {
            clearTimeout(t);
          }
        };

        await Promise.all([
          (async () => {
            try {
              // Respect GitHub unauthenticated API rate-limit (60 req/hr): probe API at most once every 45s
              if (Date.now() - _lastGhApiCheckAt < 45000) return;
              _lastGhApiCheckAt = Date.now();
              const ghRes = await fetchWithTimeout(
                `https://api.github.com/repos/emadcode/SmartServicesBot/contents/bot_data/api_config.json?ref=bot-data&_=${tsNow}`,
                { headers: { 'Accept': 'application/vnd.github+json' } }
              );
              if (ghRes.ok) {
                const ghData = await ghRes.json();
                if (ghData && ghData.content) {
                  const decoded = JSON.parse(atob(String(ghData.content).replace(/\s+/g, '')));
                  if (decoded && decoded.api_url) cfgEntries.push(decoded);
                }
              }
            } catch (e2) {}
          })(),
          (async () => {
            try {
              const cfgRes = await fetchWithTimeout(`${BOT_DATA_BASE}/api_config.json?v=${tsNow}`);
              if (cfgRes.ok) {
                const cfg = await cfgRes.json();
                if (cfg && cfg.api_url) cfgEntries.push(cfg);
              }
            } catch (e) {}
          })(),
          (async () => {
            try {
              const psRes = await fetchWithTimeout(`${BOT_DATA_BASE}/public_store.json?v=${tsNow}`);
              if (psRes.ok) {
                const ps = await psRes.json();
                if (ps && ps.public_api_url) cfgEntries.push({ api_url: ps.public_api_url, updated_at: ps.updated_at || 0 });
              }
            } catch (e) {}
          })(),
          (async () => {
            try {
              const jsdRes = await fetchWithTimeout(`https://cdn.jsdelivr.net/gh/emadcode/SmartServicesBot@bot-data/bot_data/api_config.json?v=${tsNow}`);
              if (jsdRes.ok) {
                const jcfg = await jsdRes.json();
                if (jcfg && jcfg.api_url) cfgEntries.push(jcfg);
              }
            } catch (e) {}
          })()
        ]);

        cfgEntries.sort((a, b) => Number(b.updated_at || 0) - Number(a.updated_at || 0));
        const uniqueCands = [];
        const seen = new Set();
        for (const entry of cfgEntries) {
          const cand = String(entry.api_url || '').trim().replace(/\/+$/, '');
          if (!cand) continue;
          _allowApiOrigin(cand);
          if (!_isAllowedApiUrl(cand) || seen.has(cand) || (force === 'skip_current' && cand === apiUrl)) continue;
          seen.add(cand);
          uniqueCands.push(cand);
        }

        if (uniqueCands.length > 0) {
          const probed = await Promise.all(uniqueCands.slice(0, 4).map(c => probeHealth(c, 4000)));
          const live = probed.find(Boolean) || '';
          if (live) {
            const changed = (live !== apiUrl);
            apiUrl = live;
            localStorage.setItem('ss_api_url', apiUrl);
            if (changed) this.broadcast('API_URL_CHANGED', { url: apiUrl });
            return apiUrl;
          }
        }

        // Old cached apiUrl failed health check; clear stale URL so callers don't retry dead tunnels
        apiUrl = '';
        localStorage.removeItem('ss_api_url');
        return '';
      })();
      try { return await _discoverPromise; } finally { _discoverPromise = null; }
    },

    async pingServer(statusCallback) {
      await this.autoDiscoverApi();
      if (!apiUrl) {
        if (statusCallback) statusCallback({ online: false, standalone: true, latency: null });
        return { online: false, standalone: true, latency: null };
      }

      const probe = async () => {
        const startTime = performance.now();
        try {
          const res = await fetch(`${apiUrl}/health`, { method: 'GET', cache: 'no-store' });
          const latency = Math.round(performance.now() - startTime);
          if (res.ok) {
            if (statusCallback) statusCallback({ online: true, wakingUp: false, latency });
            this.broadcast('SERVER_ONLINE', { latency });
            return { online: true, latency };
          }
        } catch (err) {
          try {
            const res2 = await fetch(`${apiUrl}/api/public/store`, { method: 'GET', cache: 'no-store' });
            const latency2 = Math.round(performance.now() - startTime);
            if (res2.ok) {
              if (statusCallback) statusCallback({ online: true, wakingUp: false, latency: latency2 });
              this.broadcast('SERVER_ONLINE', { latency: latency2 });
              return { online: true, latency: latency2 };
            }
          } catch (e2) {}
        }
        if (statusCallback) statusCallback({ online: false, standalone: true, latency: null });
        return { online: false, standalone: true, latency: null };
      };

      return await probe();
    }
  };

  window.SmartSync = SmartSync;
})(window);
