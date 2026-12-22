/**
 * Cloudflare Pages Catch-All Function:
 * 1. Reverse-proxies API routes (/api/*, /admin/api/*, /webhook/*, /health, /activate/*) to the live bot backend.
 * 2. Serves known static pages and assets (/, /admin, /sync.js, /robots.txt, /sitemap.xml, /posters/*, etc.).
 * 3. Returns an explicit HTTP 404 Arabic page for unknown paths (instead of falling back to homepage with 200).
 */

const BOT_DATA_RAW = 'https://raw.githubusercontent.com/emadcode/SmartServicesBot/bot-data/bot_data';
const GH_API_CFG = 'https://api.github.com/repos/emadcode/SmartServicesBot/contents/bot_data/api_config.json?ref=bot-data';
const JSD_CFG = 'https://cdn.jsdelivr.net/gh/emadcode/SmartServicesBot@bot-data/bot_data/api_config.json';

let _cachedApiUrl = '';
let _cachedMode = 'disconnected';
let _cachedAt = 0;
const CACHE_TTL_MS = 20000;

const ALLOWED_ADMIN_ORIGINS = new Set([
  'https://smartservicesbot.pages.dev',
]);

function isAllowedAdminOrigin(origin) {
  if (!origin) return false;
  try {
    const u = new URL(origin);
    if (ALLOWED_ADMIN_ORIGINS.has(u.origin.toLowerCase())) return true;
    return u.hostname === 'localhost' || u.hostname === '127.0.0.1';
  } catch (e) {
    return false;
  }
}

const KNOWN_EXACT_PATHS = new Set([
  '/',
  '/index.html',
  '/admin',
  '/admin.html',
  '/sync.js',
  '/robots.txt',
  '/sitemap.xml',
  '/products.json',
  '/bs_icon.png',
  '/bot_logo.png',
  '/brand_logo.svg',
  '/hero_ai.jpg',
  '/banner.jpg',
  '/favicon.ico',
]);

const KNOWN_PREFIXES = ['/posters/', '/logos/', '/fonts/', '/assets/'];

function withSecurityHeaders(headersIn, isAdminPage = false) {
  const h = new Headers(headersIn);
  h.set('X-Content-Type-Options', 'nosniff');
  h.set('Referrer-Policy', 'strict-origin-when-cross-origin');
  h.set('Strict-Transport-Security', 'max-age=31536000; includeSubDomains');
  if (isAdminPage) {
    h.set('X-Robots-Tag', 'noindex, nofollow');
    h.set('X-Frame-Options', 'DENY');
    h.set('Permissions-Policy', 'geolocation=(), microphone=(self), camera=()');
    h.set('Content-Security-Policy', "frame-ancestors 'none'; base-uri 'self'; object-src 'none'");
    h.set('Cache-Control', 'no-store');
  } else {
    h.set('X-Frame-Options', 'SAMEORIGIN');
    h.set('Permissions-Policy', 'geolocation=(), microphone=(), camera=()');
    h.set('Content-Security-Policy', "frame-ancestors 'self'; base-uri 'self'; object-src 'none'");
  }
  return h;
}

function withCors(headersIn = {}, extra = {}, request = null, isAdminRoute = false) {
  const h = new Headers(headersIn);
  const reqOrigin = request ? (request.headers.get('Origin') || '') : '';
  if (isAdminRoute) {
    if (reqOrigin && isAllowedAdminOrigin(reqOrigin)) {
      h.set('Access-Control-Allow-Origin', reqOrigin);
      h.set('Access-Control-Allow-Credentials', 'true');
    } else if (!reqOrigin) {
      h.set('Access-Control-Allow-Origin', 'https://smartservicesbot.pages.dev');
    }
    h.set('Vary', 'Origin');
  } else {
    h.set('Access-Control-Allow-Origin', '*');
  }
  h.set('Access-Control-Allow-Methods', 'GET, POST, PUT, PATCH, DELETE, OPTIONS');
  h.set('Access-Control-Allow-Headers', 'Content-Type, X-Admin-Key, X-API-Key, Authorization, X-Requested-With, Idempotency-Key, X-Session-Token');
  h.set('Access-Control-Max-Age', '86400');
  h.set('X-Content-Type-Options', 'nosniff');
  h.set('Referrer-Policy', 'strict-origin-when-cross-origin');
  h.set('Cache-Control', 'no-store');
  for (const [k, v] of Object.entries(extra)) h.set(k, v);
  return h;
}

const waitMs = (ms) => new Promise((r) => setTimeout(r, ms));

function render404Html() {
  return `<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>404 — الصفحة غير موجودة | SMART SERVICE</title>
  <meta name="robots" content="noindex, nofollow">
  <style>
    body { margin:0; font-family: system-ui, -apple-system, sans-serif; background:#05070e; color:#f8fafc; min-height:100vh; display:flex; align-items:center; justify-content:center; padding:24px; }
    .box { max-width:460px; width:100%; background:#10182b; border:1px solid rgba(148,163,184,0.22); border-radius:20px; padding:32px 24px; text-align:center; }
    h1 { margin:0 0 10px; font-size:24px; color:#38bdf8; }
    p { margin:0 0 22px; color:#c3d0e3; font-size:15px; line-height:1.7; }
    a.btn { display:inline-block; background:linear-gradient(135deg,#06b6d4,#8b5cf6); color:#fff; text-decoration:none; font-weight:700; padding:11px 22px; border-radius:12px; }
  </style>
</head>
<body>
  <div class="box">
    <h1>عذراً، الصفحة غير موجودة</h1>
    <p>الرابط الذي طلبته غير متاح أو ربما تم نقله أو حذف المنتج.</p>
    <a class="btn" href="/">العودة إلى الرئيسية</a>
  </div>
</body>
</html>`;
}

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

async function resolveBackendOrigin(env, forceRefresh = false, skipUrl = '') {
  const now = Date.now();
  if (!forceRefresh && _cachedApiUrl && _cachedApiUrl !== skipUrl && (now - _cachedAt) < CACHE_TTL_MS) {
    return _cachedApiUrl;
  }

  // 1. Prefer permanent stable origin from Cloudflare Pages environment variable (Named Tunnel / dedicated HTTPS API)
  const stableOrigin = String((env && env.PRODUCTION_API_URL) || '').trim().replace(/\/+$/, '');
  if (stableOrigin && stableOrigin.startsWith('https://') && stableOrigin !== skipUrl) {
    const okStable = await probeHealth(stableOrigin, 4000);
    if (okStable) {
      _cachedApiUrl = okStable;
      _cachedMode = 'stable_origin';
      _cachedAt = Date.now();
      return okStable;
    }
  }

  // 2. Fallback to dynamic tunnel discovery only when stable origin is unset or unreachable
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
  if (!candidates.length) {
    _cachedMode = 'disconnected';
    return '';
  }

  const checks = await Promise.all(candidates.slice(0, 4).map((c) => probeHealth(c, 3800)));
  const live = checks.find(Boolean) || '';
  if (live) {
    _cachedApiUrl = live;
    _cachedMode = 'tunnel_fallback';
    _cachedAt = Date.now();
  } else {
    _cachedMode = 'disconnected';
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
  // Forward only coarse visitor geography from the Pages edge, never browser overrides.
  const cf = request.cf || {};
  for (const [label, field] of Object.entries({Country:'country',City:'city',Lat:'latitude',Lng:'longitude'})) {
    const header = 'X-Store-' + label;
    fwdHeaders.delete(header);
    if (cf[field] != null) fwdHeaders.set(header, encodeURIComponent(String(cf[field])));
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

export async function onRequest(context) {
  const { request, env } = context;
  const url = new URL(request.url);
  const pathname = url.pathname;

  const isAdminRoute = pathname.startsWith('/admin/api/');
  const isApiRoute =
    pathname === '/health' ||
    pathname === '/api/proxy-status' ||
    pathname.startsWith('/api/') ||
    isAdminRoute ||
    pathname.startsWith('/webhook/') ||
    pathname.startsWith('/activate/');

  if (pathname === '/api/proxy-status' && request.method === 'GET') {
    const started = Date.now();
    const resolved = await resolveBackendOrigin(env, false);
    const healthy = Boolean(resolved);
    return new Response(
      JSON.stringify({
        ok: true,
        healthy,
        mode: healthy ? _cachedMode : 'disconnected',
        latency_ms: Date.now() - started,
        stable_configured: Boolean(env && env.PRODUCTION_API_URL),
      }),
      {
        status: healthy ? 200 : 503,
        headers: withCors({ 'Content-Type': 'application/json; charset=utf-8' }, {}, request, false),
      }
    );
  }

  if (!isApiRoute) {
    const isKnownAsset = KNOWN_EXACT_PATHS.has(pathname) || KNOWN_PREFIXES.some((p) => pathname.startsWith(p));
    if (!isKnownAsset) {
      return new Response(render404Html(), {
        status: 404,
        headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' },
      });
    }
    const assetResp = await env.ASSETS.fetch(request);
    if (pathname === '/admin' || pathname === '/admin.html') {
      return new Response(assetResp.body, {
        status: assetResp.status,
        statusText: assetResp.statusText,
        headers: withSecurityHeaders(assetResp.headers, true),
      });
    }
    if (pathname === '/' || pathname === '/index.html') {
      return new Response(assetResp.body, {
        status: assetResp.status,
        statusText: assetResp.statusText,
        headers: withSecurityHeaders(assetResp.headers, false),
      });
    }
    return assetResp;
  }

  if (request.method === 'OPTIONS') {
    return new Response(null, { status: 204, headers: withCors({}, {}, request, isAdminRoute) });
  }

  const bodyBuf = (request.method !== 'GET' && request.method !== 'HEAD')
    ? await request.arrayBuffer()
    : null;

  let origin = await resolveBackendOrigin(env, false);
  let resp = null;
  for (let attempt = 0; attempt < 3; attempt++) {
    if (!origin) {
      if (attempt > 0) await waitMs(1200);
      origin = await resolveBackendOrigin(env, true);
    }
    if (!origin) continue;
    try {
      const candidateResp = await forwardOnce(origin, request, bodyBuf);
      const ct = (candidateResp.headers.get('content-type') || '').toLowerCase();
      if ([502, 521, 530].includes(candidateResp.status) || (candidateResp.status === 503 && !ct.includes('application/json'))) {
        _cachedApiUrl = '';
        await waitMs(1000);
        origin = await resolveBackendOrigin(env, true, origin);
        continue;
      }
      resp = candidateResp;
      break;
    } catch (err) {
      _cachedApiUrl = '';
      await waitMs(1000);
      origin = await resolveBackendOrigin(env, true, origin);
    }
  }

  if (!resp && pathname === '/api/public/store' && request.method === 'GET') {
    const snap = (await fetchJsonTimed(`${BOT_DATA_RAW}/public_store.json?v=${Date.now()}`))
      || (await fetchJsonTimed(`https://cdn.jsdelivr.net/gh/emadcode/SmartServicesBot@bot-data/bot_data/public_store.json?v=${Date.now()}`));
    if (snap && Array.isArray(snap.services)) {
      return new Response(JSON.stringify({ ...snap, fallback_cache: true }), {
        status: 200,
        headers: withCors({ 'Content-Type': 'application/json; charset=utf-8' }, {}, request, false),
      });
    }
  }

  if (!resp) {
    return new Response(
      JSON.stringify({
        ok: false,
        message: 'السيرفر يعيد الاتصال حالياً، جرّب مرة أخرى بعد ثوانٍ.',
        error: { message: 'Bot backend is finishing an update/reconnect. Retry in a few seconds.' },
        proxy: 'cloudflare_pages',
        status: 'upstream_reconnecting',
      }),
      {
        status: 503,
        headers: withCors({ 'Content-Type': 'application/json; charset=utf-8' }, { 'Retry-After': '5' }, request, isAdminRoute),
      }
    );
  }

  return new Response(resp.body, {
    status: resp.status,
    statusText: resp.statusText,
    headers: withCors(resp.headers, {}, request, isAdminRoute),
  });
}
