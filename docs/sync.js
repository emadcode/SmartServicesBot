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
  let _lastGhApiCheckAt = 0;
  let apiUrl = (qs.get('api') || localStorage.getItem('ss_api_url') || '').replace(/\/+$/, '');
  if (_isStaticHostUrl(apiUrl)) {
    apiUrl = '';
    localStorage.removeItem('ss_api_url');
  }
  let adminToken = (qs.get('key') || qs.get('token') || localStorage.getItem('ss_admin_key') || sessionStorage.getItem('ss_admin_key') || '').trim();
  let _discoverPromise = null;

  // Normalize URLs (e.g. if user entered "smartservicesbot" without https)
  if (apiUrl && !apiUrl.startsWith('http://') && !apiUrl.startsWith('https://')) {
    apiUrl = !apiUrl.includes('.') ? `https://${apiUrl}.onrender.com` : `https://${apiUrl}`;
  }

  if (apiUrl) localStorage.setItem('ss_api_url', apiUrl);
  if (adminToken) localStorage.setItem('ss_admin_key', adminToken);

  // BroadcastChannel for instant cross-tab & cross-page synchronization
  let channel = null;
  try {
    if (typeof BroadcastChannel !== 'undefined') {
      channel = new BroadcastChannel('smartservices_sync_hub');
    }
  } catch (e) {
    console.warn('BroadcastChannel not supported', e);
  }

  const SmartSync = {
    getApiUrl() { return apiUrl; },
    getAdminToken() { return adminToken; },
    
    setApiUrl(url) {
      if (!url || _isStaticHostUrl(url)) {
        apiUrl = '';
        localStorage.removeItem('ss_api_url');
        this.broadcast('API_URL_CHANGED', { url: '' });
        return;
      }
      if (!url.startsWith('http://') && !url.startsWith('https://')) {
        url = !url.includes('.') ? `https://${url}.onrender.com` : `https://${url}`;
      }
      apiUrl = url.replace(/\/+$/, '');
      localStorage.setItem('ss_api_url', apiUrl);
      this.broadcast('API_URL_CHANGED', { url: apiUrl });
      this.pingServer();
    },

    setAdminToken(token) {
      adminToken = (token || '').trim();
      localStorage.setItem('ss_admin_key', adminToken);
      this.broadcast('TOKEN_CHANGED', { token: adminToken });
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
      if (!apiUrl) {
        await this.autoDiscoverApi();
      }
      if (!apiUrl) throw new Error('No API configured');
      const buildHeaders = () => ({
        'Content-Type': 'application/json',
        'X-Admin-Key': adminToken,
        ...(options.headers || {})
      });
      const timeoutMs = Number(options.timeoutMs) || ((options.method && String(options.method).toUpperCase() === 'POST') ? 22000 : 10000);
      const doReq = async () => {
        const url = `${apiUrl}${path.startsWith('/') ? path : '/' + path}`;
        const ctrl = (!options.signal && typeof AbortController !== 'undefined') ? new AbortController() : null;
        const timer = ctrl ? setTimeout(() => ctrl.abort(), timeoutMs) : null;
        try {
          const reqOpts = { ...options, headers: buildHeaders() };
          delete reqOpts.timeoutMs;
          if (ctrl) reqOpts.signal = ctrl.signal;
          return await fetch(url, reqOpts);
        } finally {
          if (timer) clearTimeout(timer);
        }
      };
      try {
        const res = await doReq();
        if (!res.ok && !_retried && [404, 502, 503, 521, 530].includes(res.status)) {
          const fresh = await this.autoDiscoverApi('skip_current');
          if (fresh) return this.fetchApi(path, options, true);
        }
        return res;
      } catch (err) {
        if (!_retried) {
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
          if (res.ok) return await res.json();
        } catch (e) {}
      }
      return null;
    },

    async autoDiscoverApi(force = false) {
      if (_discoverPromise && !force) return _discoverPromise;
      _discoverPromise = (async () => {
        const probeHealth = async (base, timeoutMs = 4000) => {
          const clean = (base || '').trim().replace(/\/+$/, '');
          if (!clean || !clean.startsWith('http')) return '';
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

        // 2. Discover live Bot API endpoints in parallel from all resilient mirrors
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
          if (!cand || seen.has(cand) || (force === 'skip_current' && cand === apiUrl)) continue;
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

        // Permanent Cloudflare Pages Reverse Proxy fallback (always valid, handles rotating tunnels server-side)
        const permProxy = 'https://smartservicesbot.pages.dev';
        if (force !== 'skip_current' || apiUrl !== permProxy) {
          const proxyOk = await probeHealth(permProxy, 5000);
          if (proxyOk) {
            apiUrl = proxyOk;
            localStorage.setItem('ss_api_url', apiUrl);
            this.broadcast('API_URL_CHANGED', { url: apiUrl });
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
