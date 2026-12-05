/**
 * SmartServices Core Sync Engine & Real-Time Bridge
 * Interconnects Storefront (index.html), Dashboard (admin.html), and Telegram Bot
 * Works 100% seamlessly on GitHub Pages in Standalone Mode & Hybrid API Mode
 */
(function(window) {
  'use strict';

  const BOT_DATA_BASE = 'https://raw.githubusercontent.com/emadcode/SmartServicesBot/bot-data/bot_data';
  const qs = new URLSearchParams(window.location.search);
  let apiUrl = (qs.get('api') || localStorage.getItem('ss_api_url') || '').replace(/\/+$/, '');
  let adminToken = (qs.get('key') || localStorage.getItem('ss_admin_key') || '').trim();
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
      if (!url) {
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
      const doReq = () => {
        const url = `${apiUrl}${path.startsWith('/') ? path : '/' + path}`;
        return fetch(url, { ...options, headers: buildHeaders() });
      };
      try {
        const res = await doReq();
        if (!res.ok && !_retried && [502, 503, 521, 530].includes(res.status)) {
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
      try {
        const res = await fetch(`${BOT_DATA_BASE}/public_store.json?v=${Date.now()}`, { cache: 'no-store' });
        if (res.ok) return await res.json();
      } catch (e) {}
      try {
        const res2 = await fetch(`./products.json?v=${Date.now()}`, { cache: 'no-store' });
        if (res2.ok) return await res2.json();
      } catch (e2) {}
      return null;
    },

    async autoDiscoverApi(force = false) {
      if (_discoverPromise && !force) return _discoverPromise;
      _discoverPromise = (async () => {
        const probeHealth = async (base, timeoutMs = 5000) => {
          const clean = (base || '').trim().replace(/\/+$/, '');
          if (!clean || !clean.startsWith('http')) return '';
          try {
            const ctrl = new AbortController();
            const t = setTimeout(() => ctrl.abort(), timeoutMs);
            const r = await fetch(`${clean}/health`, { cache: 'no-store', signal: ctrl.signal });
            clearTimeout(t);
            return r.ok ? clean : '';
          } catch (e) {
            return '';
          }
        };

        // 1. Check current apiUrl first if configured (unless explicitly skipping current)
        if (apiUrl && force !== 'skip_current') {
          const okCur = await probeHealth(apiUrl, 4500);
          if (okCur) return okCur;
        }

        // 2. Discover live Bot API endpoint from bot-data (always check GitHub API + raw CDN in parallel, preferring newest updated_at)
        const cfgEntries = [];
        const tsNow = Date.now();
        await Promise.all([
          (async () => {
            try {
              const ghRes = await fetch(`https://api.github.com/repos/emadcode/SmartServicesBot/contents/bot_data/api_config.json?ref=bot-data&_=${tsNow}`, {
                cache: 'no-store',
                headers: { 'Accept': 'application/vnd.github+json' }
              });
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
              const cfgRes = await fetch(`${BOT_DATA_BASE}/api_config.json?v=${tsNow}`, { cache: 'no-store' });
              if (cfgRes.ok) {
                const cfg = await cfgRes.json();
                if (cfg && cfg.api_url) cfgEntries.push(cfg);
              }
            } catch (e) {}
          })()
        ]);

        cfgEntries.sort((a, b) => Number(b.updated_at || 0) - Number(a.updated_at || 0));
        const triedUrls = new Set();
        for (const entry of cfgEntries) {
          const cand = String(entry.api_url || '').trim().replace(/\/+$/, '');
          if (!cand || triedUrls.has(cand)) continue;
          triedUrls.add(cand);
          const live = await probeHealth(cand, 4500);
          if (live) {
            apiUrl = live;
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
