import { normalizeBackendOrigin } from '../../edge_security.mjs';
/**
 * Cloudflare Pages Function: /p/<id>
 * Serves SEO-ready product shell (title, meta, Open Graph, Twitter Card, hreflang, Product JSON-LD)
 * strictly from live catalog data, or returns HTTP 404 if product ID does not exist.
 */

const SITE_ORIGIN = 'https://smartservicesbot.pages.dev';
const BOT_DATA_RAW = 'https://raw.githubusercontent.com/emadcode/SmartServicesBot/bot-data/bot_data';
const GH_API_CFG = 'https://api.github.com/repos/emadcode/SmartServicesBot/contents/bot_data/api_config.json?ref=bot-data';
const JSD_CFG = 'https://cdn.jsdelivr.net/gh/emadcode/SmartServicesBot@bot-data/bot_data/api_config.json';

function escHtml(str) {
  return String(str == null ? '' : str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function cleanText(raw) {
  return String(raw || '')
    .replace(/<\s*br\s*\/?>/gi, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function toAbsoluteUrl(u, fallback = '/banner.jpg') {
  const s = String(u || '').trim() || fallback;
  if (/^https?:\/\//i.test(s)) return s;
  if (s.startsWith('./')) return SITE_ORIGIN + '/' + s.slice(2);
  if (s.startsWith('/')) return SITE_ORIGIN + s;
  return SITE_ORIGIN + '/' + s;
}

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
    const r = await fetch(url, { headers, signal: ctrl.signal, redirect:'manual', cf: { cacheTtl: 0, cacheEverything: false } });
    if (!r.ok) return null;
    return await r.json();
  } catch (e) {
    return null;
  } finally {
    clearTimeout(t);
  }
}

async function loadLiveStoreCatalog(env) {
  const ts = Date.now();
  const entries = [];
  const stable = normalizeBackendOrigin(env && env.PRODUCTION_API_URL, true);
  if (stable) entries.push({api_url: stable, updated_at: Date.now(), configured: true});
  await Promise.all([
    (async () => {
      const d = await fetchJsonTimed(`${GH_API_CFG}&_=${ts}`, {
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'SmartServicesBot-Pages-Fn/1.0',
      }, 3500);
      if (d && d.content) {
        try {
          const cfg = JSON.parse(atob(String(d.content).replace(/\s+/g, '')));
          if (cfg && cfg.api_url) entries.push(cfg);
        } catch (e) {}
      }
    })(),
    (async () => {
      const cfg = await fetchJsonTimed(`${BOT_DATA_RAW}/api_config.json?v=${ts}`, { 'User-Agent': 'SmartServicesBot-Pages-Fn/1.0' }, 3500);
      if (cfg && cfg.api_url) entries.push(cfg);
    })(),
    (async () => {
      const jcfg = await fetchJsonTimed(`${JSD_CFG}?v=${ts}`, { 'User-Agent': 'SmartServicesBot-Pages-Fn/1.0' }, 3500);
      if (jcfg && jcfg.api_url) entries.push(jcfg);
    })(),
  ]);
  entries.sort((a, b) => Number(b.updated_at || 0) - Number(a.updated_at || 0));
  for (const e of entries) {
    const base = normalizeBackendOrigin(e.api_url, e.configured === true && e.api_url === stable);
    if (!base) continue;
    const live = await fetchJsonTimed(`${base}/api/public/store?t=${ts}`, {}, 4500);
    if (live && Array.isArray(live.services)) return live;
  }
  const snap = (await fetchJsonTimed(`${BOT_DATA_RAW}/public_store.json?v=${ts}`, {}, 4500))
    || (await fetchJsonTimed(`https://cdn.jsdelivr.net/gh/emadcode/SmartServicesBot@bot-data/bot_data/public_store.json?v=${ts}`, {}, 4500));
  return snap;
}

export async function onRequestGet(context) {
  const rawId = Array.isArray(context.params.id) ? context.params.id[0] : context.params.id;
  let pid = '';
  try { pid = decodeURIComponent(String(rawId || '').trim()); } catch (_) {}
  if (!pid) {
    return new Response(render404Html(), {
      status: 404,
      headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' },
    });
  }

  const store = await loadLiveStoreCatalog(context.env);
  const services = (store && Array.isArray(store.services)) ? store.services : [];
  const product = services.find((s) => String(s && s.id) === pid);
  if (!product) {
    return new Response(render404Html(), {
      status: 404,
      headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' },
    });
  }

  const reqUrl = new URL(context.request.url);
  const shellRes = await context.env.ASSETS.fetch(new Request(`${reqUrl.origin}/`, { method: 'GET' }));
  if (!shellRes.ok) {
    return new Response(render404Html(), {
      status: 404,
      headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' },
    });
  }

  let html = await shellRes.text();
  const titleName = String(product.name || 'Service').trim();
  const pageTitle = `${titleName} | SMART SERVICE`;
  const rawDesc = cleanText(product.description || titleName);
  const metaDesc = rawDesc.length > 160 ? `${rawDesc.slice(0, 157)}...` : rawDesc;
  const prodUrl = `${SITE_ORIGIN}/p/${encodeURIComponent(pid)}`;
  const prodUrlEn = `${prodUrl}?lang=en`;
  const imgCandidate = product.banner_img || `/posters/${encodeURIComponent(pid)}.jpg`;
  const absImg = toAbsoluteUrl(imgCandidate, toAbsoluteUrl(product.logo_url, '/banner.jpg'));
  const priceEgp = Number(product.price_egp || 0).toFixed(2).replace(/\.00$/, '').replace(/(\.\d)0$/, '$1');
  const outOfStock = product.stock !== undefined && product.stock !== null && Number(product.stock) <= 0;

  const productJsonLd = {
    '@context': 'https://schema.org',
    '@type': 'Product',
    name: titleName,
    image: absImg,
    description: metaDesc,
    sku: String(product.id),
    brand: { '@type': 'Brand', name: 'SMART SERVICE' },
    offers: {
      '@type': 'Offer',
      url: prodUrl,
      priceCurrency: 'EGP',
      price: priceEgp,
      availability: outOfStock ? 'https://schema.org/OutOfStock' : 'https://schema.org/InStock',
    },
  };
  if (Number(product.reviews_count || 0) > 0 && Number(product.rating_avg || 0) > 0) {
    productJsonLd.aggregateRating = {
      '@type': 'AggregateRating',
      ratingValue: Number(product.rating_avg),
      reviewCount: Number(product.reviews_count),
    };
  }
  const jsonLdScript = `<script type="application/ld+json">\n${JSON.stringify(productJsonLd, null, 2).replace(/<\//g, '<\\/')}\n</script>`;

  html = html.replace(/<title>[\s\S]*?<\/title>/i, () => `<title>${escHtml(pageTitle)}</title>`);
  html = html.replace(/<meta\s+name="description"\s+content="[^"]*"\s*\/?>/i, () => `<meta name="description" content="${escHtml(metaDesc)}">`);
  html = html.replace(/<link\s+rel="canonical"\s+href="[^"]*"\s*\/?>/i, () => `<link rel="canonical" href="${escHtml(prodUrl)}">`);
  html = html.replace(/<link\s+rel="alternate"\s+hreflang="ar"\s+href="[^"]*"\s*\/?>/i, () => `<link rel="alternate" hreflang="ar" href="${escHtml(prodUrl)}">`);
  html = html.replace(/<link\s+rel="alternate"\s+hreflang="en"\s+href="[^"]*"\s*\/?>/i, () => `<link rel="alternate" hreflang="en" href="${escHtml(prodUrlEn)}">`);
  html = html.replace(/<link\s+rel="alternate"\s+hreflang="x-default"\s+href="[^"]*"\s*\/?>/i, () => `<link rel="alternate" hreflang="x-default" href="${escHtml(prodUrl)}">`);
  html = html.replace(/<meta\s+property="og:type"\s+content="[^"]*"\s*\/?>/i, () => `<meta property="og:type" content="product">`);
  html = html.replace(/<meta\s+property="og:title"\s+content="[^"]*"\s*\/?>/i, () => `<meta property="og:title" content="${escHtml(pageTitle)}">`);
  html = html.replace(/<meta\s+property="og:description"\s+content="[^"]*"\s*\/?>/i, () => `<meta property="og:description" content="${escHtml(metaDesc)}">`);
  html = html.replace(/<meta\s+property="og:url"\s+content="[^"]*"\s*\/?>/i, () => `<meta property="og:url" content="${escHtml(prodUrl)}">`);
  html = html.replace(/<meta\s+property="og:image"\s+content="[^"]*"\s*\/?>/i, () => `<meta property="og:image" content="${escHtml(absImg)}">`);
  html = html.replace(/<meta\s+property="og:image:alt"\s+content="[^"]*"\s*\/?>/i, () => `<meta property="og:image:alt" content="${escHtml(titleName)}">`);
  html = html.replace(/<meta\s+name="twitter:card"\s+content="[^"]*"\s*\/?>/i, () => `<meta name="twitter:card" content="summary_large_image">`);
  html = html.replace(/<meta\s+name="twitter:title"\s+content="[^"]*"\s*\/?>/i, () => `<meta name="twitter:title" content="${escHtml(pageTitle)}">`);
  html = html.replace(/<meta\s+name="twitter:description"\s+content="[^"]*"\s*\/?>/i, () => `<meta name="twitter:description" content="${escHtml(metaDesc)}">`);
  html = html.replace(/<meta\s+name="twitter:image"\s+content="[^"]*"\s*\/?>/i, () => `<meta name="twitter:image" content="${escHtml(absImg)}">`);
  html = html.replace(/<script\s+type="application\/ld\+json">[\s\S]*?<\/script>/i, () => jsonLdScript);

  return new Response(html, {
    status: 200,
    headers: {
      'Content-Type': 'text/html; charset=utf-8',
      'Cache-Control': 'no-store',
    },
  });
}

export async function onRequestHead(context) {
  const res = await onRequestGet(context);
  return new Response(null, { status: res.status, headers: res.headers });
}
