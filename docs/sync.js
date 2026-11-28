/**
 * SmartServices Core Sync Engine & Real-Time Bridge
 * Interconnects Storefront (index.html), Dashboard (admin.html), and Bot Backend (Render)
 */
(function(window) {
  'use strict';

  const DEFAULT_RENDER_URL = 'https://smartservicesbot.onrender.com';
  const DEFAULT_ADMIN_TOKEN = 'f7e082ccf80557347b0180ac';

  const qs = new URLSearchParams(window.location.search);
  let apiUrl = (qs.get('api') || localStorage.getItem('ss_api_url') || DEFAULT_RENDER_URL).replace(/\/+$/, '');
  let adminToken = (qs.get('key') || localStorage.getItem('ss_admin_key') || DEFAULT_ADMIN_TOKEN).trim();

  // Normalize URLs (e.g. if user entered "smartservicesbot" without https)
  if (apiUrl && !apiUrl.startsWith('http://') && !apiUrl.startsWith('https://')) {
    apiUrl = !apiUrl.includes('.') ? `https://${apiUrl}.onrender.com` : `https://${apiUrl}`;
  }

  // Persist normalized settings
  localStorage.setItem('ss_api_url', apiUrl);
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
      if (!url) return;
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

    async fetchApi(path, options = {}) {
      const url = `${apiUrl}${path.startsWith('/') ? path : '/' + path}`;
      const headers = {
        'Content-Type': 'application/json',
        'X-Admin-Key': adminToken,
        ...(options.headers || {})
      };
      return fetch(url, { ...options, headers });
    },

    async pingServer(statusCallback) {
      const startTime = performance.now();
      try {
        const res = await fetch(`${apiUrl}/health`, { method: 'GET', cache: 'no-store' });
        const latency = Math.round(performance.now() - startTime);
        if (res.ok) {
          if (statusCallback) statusCallback({ online: true, latency });
          return { online: true, latency };
        }
      } catch (err) {
        // Fallback probe to store endpoint
        try {
          const res2 = await fetch(`${apiUrl}/api/public/store`, { method: 'GET', cache: 'no-store' });
          const latency2 = Math.round(performance.now() - startTime);
          if (res2.ok) {
            if (statusCallback) statusCallback({ online: true, latency: latency2 });
            return { online: true, latency: latency2 };
          }
        } catch (e2) {}
      }
      if (statusCallback) statusCallback({ online: false, latency: null });
      return { online: false, latency: null };
    }
  };

  window.SmartSync = SmartSync;
})(window);
