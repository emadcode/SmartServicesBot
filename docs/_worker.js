/**
 * Permanent API Reverse Proxy on Cloudflare Pages (https://smartservicesbot.pages.dev)
 * Keeps /api/reseller/v1/*, /api/public/*, /admin/api/*, /webhook/*, /health, /activate/*
 * permanently online at one stable URL with zero-downtime deploy retry & JSON failover.
 */

const BOT_DATA_RAW = 'https://raw.githubusercontent.com/emadcode/SmartServicesBot/bot-data/bot_data';
const GH_API_CFG = 'https://api.github.com/repos/emadcode/SmartServicesBot/contents/bot_data/api_config.json?ref=bot-data';
const JSD_CFG = 'https://cdn.jsdelivr.net/gh/emadcode/SmartServicesBot@bot-data/bot_data/api_config.json';

let _cachedApiUrl = '';
let _cachedAt = 0;
const CACHE_TTL_MS = 20000;

const CORS_HEADERS = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': 'GET, POST, PUT, PATCH, DELETE, OPTIONS',
  'Access-Control-Allow-Headers': 'Content-Type, X-Admin-Key, X-API-Key, Authorization, X-Requested-With',
  'Access-Control-Max-Age': '86400',
};

function withCors(headersIn = {}, extra = {}) {
  const h = new Headers(headersIn);
  for (const [k, v] of Object.entries(CORS_HEADERS)) h.set(k, v);
  h.set('Cache-Control', 'no-store');
  for (const [k, v] of Object.entries(extra)) h.set(k, v);
  return h;
}

const waitMs = (ms) => new Promise((r) => setTimeout(r, ms));

async function fetchJsonTimed(url, headers = {}, timeoutMs = 4500) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const r = await fetch(url, { headers, signal: ctrl.signal, cf: { cacheTtl: 0, cacheEverything: false } });
    if (!r.ok) return null;
    return await r.json();
  } catch (e) {
    return null;
  } finally {
    clearTimeout(t);
  }
}

async function probeHealth(origin, timeoutMs = 4000) {
  const clean = String(origin || '').trim().replace(/\/+$/, '');
  if (!clean || !clean.startsWith('https://')) return '';
  if (/(pages\.dev|github\.io|netlify\.app|vercel\.app)/i.test(clean)) return '';
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const r = await fetch(`${clean}/health`, { signal: ctrl.signal, cf: { cacheTtl: 0, cacheEverything: false } });
    if (!r.ok) return '';
    const ct = (r.headers.get('content-type') || '').toLowerCase();
    if (!ct.includes('application/json')) return '';
    const d = await r.json().catch(() => null);
    return (d && d.bot === 'SmartServicesBot') ? clean : '';
  } catch (e) {
    return '';
  } finally {
    clearTimeout(t);
  }
}

async function resolveBackendOrigin(forceRefresh = false, skipUrl = '') {
  const now = Date.now();
  if (!forceRefresh && _cachedApiUrl && _cachedApiUrl !== skipUrl && (now - _cachedAt) < CACHE_TTL_MS) {
    return _cachedApiUrl;
  }

  const ts = now;
  const entries = [];
  await Promise.all([
    (async () => {
      const d = await fetchJsonTimed(`${GH_API_CFG}&_=${ts}`, {
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'SmartServicesBot-Pages-Proxy/1.0',
      });
      if (d && d.content) {
        try {
          const bin = atob(String(d.content).replace(/\s+/g, ''));
          const cfg = JSON.parse(bin);
          if (cfg && cfg.api_url) entries.push(cfg);
        } catch (e) {}
      }
    })(),
    (async () => {
      const cfg = await fetchJsonTimed(`${BOT_DATA_RAW}/api_config.json?v=${ts}`, { 'User-Agent': 'SmartServicesBot-Pages-Proxy/1.0' });
      if (cfg && cfg.api_url) entries.push(cfg);
    })(),
    (async () => {
      const ps = await fetchJsonTimed(`${BOT_DATA_RAW}/public_store.json?v=${ts}`, { 'User-Agent': 'SmartServicesBot-Pages-Proxy/1.0' });
      if (ps && ps.public_api_url) entries.push({ api_url: ps.public_api_url, updated_at: ps.updated_at || 0 });
    })(),
    (async () => {
      const jcfg = await fetchJsonTimed(`${JSD_CFG}?v=${ts}`, { 'User-Agent': 'SmartServicesBot-Pages-Proxy/1.0' });
      if (jcfg && jcfg.api_url) entries.push(jcfg);
    })(),
  ]);

  entries.sort((a, b) => Number(b.updated_at || 0) - Number(a.updated_at || 0));
  const candidates = [];
  const seen = new Set();
  for (const e of entries) {
    const u = String(e.api_url || '').trim().replace(/\/+$/, '');
    if (!u || seen.has(u) || u === skipUrl) continue;
    seen.add(u);
    candidates.push(u);
  }
  if (!candidates.length) return '';

  const checks = await Promise.all(candidates.slice(0, 4).map(c => probeHealth(c, 3800)));
  const live = checks.find(Boolean) || '';
  if (live) {
    _cachedApiUrl = live;
    _cachedAt = Date.now();
  }
  return live;
}

async function forwardOnce(backendOrigin, request, bodyBuf) {
  const inUrl = new URL(request.url);
  const targetUrl = backendOrigin + inUrl.pathname + inUrl.search;
  const fwdHeaders = new Headers(request.headers);
  const cfIp = request.headers.get('CF-Connecting-IP');
  if (cfIp && !fwdHeaders.get('X-Forwarded-For')) {
    fwdHeaders.set('X-Forwarded-For', cfIp);
  }
  fwdHeaders.delete('host');

  const init = {
    method: request.method,
    headers: fwdHeaders,
    redirect: 'manual',
    cf: { cacheTtl: 0, cacheEverything: false },
  };
  if (bodyBuf && request.method !== 'GET' && request.method !== 'HEAD') {
    init.body = bodyBuf;
  }
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 30000);
  try {
    init.signal = ctrl.signal;
    return await fetch(targetUrl, init);
  } finally {
    clearTimeout(timer);
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const isApiRoute =
      url.pathname === '/health' ||
      url.pathname.startsWith('/api/') ||
      url.pathname.startsWith('/admin/api/') ||
      url.pathname.startsWith('/webhook/') ||
      url.pathname.startsWith('/activate/');

    if (!isApiRoute) {
      return env.ASSETS.fetch(request);
    }

    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: withCors() });
    }

    const bodyBuf = (request.method !== 'GET' && request.method !== 'HEAD')
      ? await request.arrayBuffer()
      : null;

    let origin = await resolveBackendOrigin(false);
    let resp = null;
    for (let attempt = 0; attempt < 3; attempt++) {
      if (!origin) {
        if (attempt > 0) await waitMs(1200);
        origin = await resolveBackendOrigin(true);
      }
      if (!origin) continue;
      try {
        const candidateResp = await forwardOnce(origin, request, bodyBuf);
        if ([502, 503, 521, 530].includes(candidateResp.status)) {
          _cachedApiUrl = '';
          await waitMs(1000);
          origin = await resolveBackendOrigin(true, origin);
          continue;
        }
        resp = candidateResp;
        break;
      } catch (err) {
        _cachedApiUrl = '';
        await waitMs(1000);
        origin = await resolveBackendOrigin(true, origin);
      }
    }

    // Zero-downtime fallback for public store catalog if backend is restarting mid-deploy
    if (!resp && url.pathname === '/api/public/store' && request.method === 'GET') {
      const snap = (await fetchJsonTimed(`${BOT_DATA_RAW}/public_store.json?v=${Date.now()}`)) ||
        (await fetchJsonTimed(`https://cdn.jsdelivr.net/gh/emadcode/SmartServicesBot@bot-data/bot_data/public_store.json?v=${Date.now()}`));
      if (snap && Array.isArray(snap.services)) {
        return new Response(JSON.stringify({ ...snap, fallback_cache: true }), {
          status: 200,
          headers: withCors({ 'Content-Type': 'application/json; charset=utf-8' }),
        });
      }
    }

    if (!resp) {
      return new Response(
        JSON.stringify({
          error: { message: 'Bot backend is finishing an update/reconnect. Retry in a few seconds.' },
          proxy: 'cloudflare_pages',
          status: 'upstream_reconnecting',
        }),
        {
          status: 503,
          headers: withCors({ 'Content-Type': 'application/json; charset=utf-8' }, { 'Retry-After': '5' }),
        }
      );
    }

    return new Response(resp.body, {
      status: resp.status,
      statusText: resp.statusText,
      headers: withCors(resp.headers),
    });
  },
};
