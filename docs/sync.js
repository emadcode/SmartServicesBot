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

    async fetchApi(path, options = {}) {
      if (!apiUrl) throw new Error('No API configured');
      const url = `${apiUrl}${path.startsWith('/') ? path : '/' + path}`;
      const headers = {
        'Content-Type': 'application/json',
        'X-Admin-Key': adminToken,
        ...(options.headers || {})
      };
      return fetch(url, { ...options, headers });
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
        // 1. Check current apiUrl if configured (unless forced refresh)
        if (apiUrl && !force) {
          try {
            const ctrl = new AbortController();
            const t = setTimeout(() => ctrl.abort(), 3500);
            const r = await fetch(`${apiUrl}/health`, { cache: 'no-store', signal: ctrl.signal });
            clearTimeout(t);
            if (r.ok) return apiUrl;
          } catch (e) {}
        }
        // 2. Discover live Bot API endpoint published by bot_data branch (Cloudflare Tunnel / Render / Custom)
        try {
          const cfgRes = await fetch(`${BOT_DATA_BASE}/api_config.json?v=${Date.now()}`, { cache: 'no-store' });
          if (cfgRes.ok) {
            const cfg = await cfgRes.json();
            const candidate = (cfg.api_url || '').trim().replace(/\/+$/, '');
            if (candidate && candidate.startsWith('http')) {
              try {
                const ctrl2 = new AbortController();
                const t2 = setTimeout(() => ctrl2.abort(), 4000);
                const r2 = await fetch(`${candidate}/health`, { cache: 'no-store', signal: ctrl2.signal });
                clearTimeout(t2);
                if (r2.ok) {
                  apiUrl = candidate;
                  localStorage.setItem('ss_api_url', apiUrl);
                  this.broadcast('API_URL_CHANGED', { url: apiUrl });
                  return apiUrl;
                }
              } catch (e2) {}
            }
          }
        } catch (e) {}
        return apiUrl;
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
