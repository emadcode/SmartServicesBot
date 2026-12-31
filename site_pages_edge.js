import { normalizeBackendOrigin } from './edge_security.mjs';
/**
 * Server-rendered policy & seller-identity pages for Cloudflare Pages Functions:
 * /about, /terms, /privacy, /refund, /warranty
 * Fetches live seller_profile & site_pages from /api/public/pages (or public_store.json mirror)
 * so Dashboard updates in admin.html reflect immediately on every page.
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

const DEFAULT_SELLER_PROFILE = {
  business_name: 'SMART SERVICE',
  whatsapp_number: '',
  support_hours_cairo: '[مسودة — حدد ساعات العمل بتوقيت القاهرة من لوحة التحكم]',
  refund_response_time: '[مسودة — حدد مدة الرد من لوحة التحكم]',
  seller_since: '[مسودة — سنة التأسيس من لوحة التحكم]',
  seller_location: '[مسودة — مقر البائع من لوحة التحكم]',
  what_we_sell: 'اشتراكات رقمية وأدوات ذكاء اصطناعي وبرمجة وتصميم بتسليم عبر بوت تيليجرام.',
};

const DEFAULT_SITE_PAGES = {
  about: '[مسودة — أضف نبذة من نحن وبيانات البائع من لوحة التحكم]',
  terms: '[مسودة — أضف نص الشروط والأحكام الكامل من لوحة التحكم]',
  privacy: '[مسودة — أضف نص سياسة الخصوصية الكامل من لوحة التحكم]',
  refund: '[مسودة — الأكواد الرقمية ومنتجات التفعيل لمرة واحدة غير قابلة للاسترجاع بعد التسليم، وما عداها يُرد للمحفظة عند تعذر التنفيذ — أضف التفاصيل الكاملة من لوحة التحكم]',
  warranty: '[مسودة — أضف تفاصيل سياسة الضمان الكاملة من لوحة التحكم]',
};

const PAGE_META = {
  about: {
    slug: 'about',
    titleAr: 'من نحن وهوية البائع',
    descPrefix: 'معلومات البائع والنشاط التجاري وطرق التواصل الرسمية وساعات العمل بتوقيت القاهرة لمتجر',
  },
  terms: {
    slug: 'terms',
    titleAr: 'الشروط والأحكام',
    descPrefix: 'الشروط والأحكام الرسمية لاستخدام وشراء الخدمات الرقمية من متجر',
  },
  privacy: {
    slug: 'privacy',
    titleAr: 'سياسة الخصوصية',
    descPrefix: 'كيف نتعامل مع بيانات حساب تيليجرام وطلبات الشراء والدفع في متجر',
  },
  refund: {
    slug: 'refund',
    titleAr: 'سياسة الاسترجاع والاستبدال',
    descPrefix: 'قواعد الاسترجاع الفعلية للأكواد الرقمية والتفعيل الفوري ورد الرصيد للمحفظة في متجر',
  },
  warranty: {
    slug: 'warranty',
    titleAr: 'سياسة الضمان',
    descPrefix: 'شروط ومدد الضمان الخاصة بالخدمات والاشتراكات الرقمية في متجر',
  },
};

async function fetchJsonTimed(url, headers = {}, timeoutMs = 4000) {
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

async function loadLivePagesConfig(env) {
  const ts = Date.now();
  const entries = [];
  const stable = normalizeBackendOrigin(env && env.PRODUCTION_API_URL, true);
  if (stable) entries.push({api_url: stable, updated_at: Date.now(), configured: true});
  await Promise.all([
    (async () => {
      const d = await fetchJsonTimed(`${GH_API_CFG}&_=${ts}`, { 'Accept': 'application/vnd.github+json', 'User-Agent': 'SmartServicesBot-Pages/1.0' }, 3000);
      if (d && d.content) {
        try {
          const cfg = JSON.parse(atob(String(d.content).replace(/\s+/g, '')));
          if (cfg && cfg.api_url) entries.push(cfg);
        } catch (e) {}
      }
    })(),
    (async () => {
      const cfg = await fetchJsonTimed(`${BOT_DATA_RAW}/api_config.json?v=${ts}`, {}, 3000);
      if (cfg && cfg.api_url) entries.push(cfg);
    })(),
    (async () => {
      const jcfg = await fetchJsonTimed(`${JSD_CFG}?v=${ts}`, {}, 3000);
      if (jcfg && jcfg.api_url) entries.push(jcfg);
    })(),
  ]);
  entries.sort((a, b) => Number(b.updated_at || 0) - Number(a.updated_at || 0));
  for (const e of entries) {
    const base = normalizeBackendOrigin(e.api_url, e.configured === true && e.api_url === stable);
    if (!base) continue;
    const live = await fetchJsonTimed(`${base}/api/public/pages?t=${ts}`, {}, 4000);
    if (live && live.seller_profile && live.site_pages) return live;
  }
  const snap = (await fetchJsonTimed(`${BOT_DATA_RAW}/public_store.json?v=${ts}`, {}, 3500))
    || (await fetchJsonTimed(`https://cdn.jsdelivr.net/gh/emadcode/SmartServicesBot@bot-data/bot_data/public_store.json?v=${ts}`, {}, 3500));
  if (snap && (snap.seller_profile || snap.site_pages)) {
    return { seller_profile: snap.seller_profile || {}, site_pages: snap.site_pages || {} };
  }
  return { seller_profile: {}, site_pages: {} };
}

function buildWhatsappHref(num, bizName) {
  const digits = String(num || '').replace(/[^\d]/g, '');
  if (!digits) return '';
  const msg = `مرحباً، أحتاج مساعدة بخصوص طلب في متجر ${bizName || 'SMART SERVICE'}`;
  return `https://wa.me/${digits}?text=${encodeURIComponent(msg)}`;
}

function formatParagraphs(rawText) {
  const lines = String(rawText || '').split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
  if (!lines.length) return '';
  return lines.map((line) => `<p>${escHtml(line)}</p>`).join('\n      ');
}

export async function renderPolicyPage(context, pageKey) {
  const meta = PAGE_META[pageKey] || PAGE_META.about;
  const live = await loadLivePagesConfig(context.env);
  const sp = { ...DEFAULT_SELLER_PROFILE, ...(live.seller_profile || {}) };
  const pg = { ...DEFAULT_SITE_PAGES, ...(live.site_pages || {}) };
  const bizName = String(sp.business_name || 'SMART SERVICE').trim();
  const waHref = buildWhatsappHref(sp.whatsapp_number, bizName);
  const bodyContent = String(pg[pageKey] || DEFAULT_SITE_PAGES[pageKey] || '').trim();
  const canonicalUrl = `${SITE_ORIGIN}/${meta.slug}`;
  const pageTitle = `${meta.titleAr} | ${bizName}`;
  const metaDesc = `${meta.descPrefix} ${bizName}.`;

  let extraSectionHtml = '';
  if (pageKey === 'about') {
    extraSectionHtml = `
      <div class="facts-grid">
        <div class="fact-box"><span>اسم البائع / النشاط</span><b>${escHtml(bizName)}</b></div>
        <div class="fact-box"><span>ماذا نبيع</span><b>${escHtml(sp.what_we_sell)}</b></div>
        <div class="fact-box"><span>تاريخ التأسيس</span><b>${escHtml(sp.seller_since)}</b></div>
        <div class="fact-box"><span>مقر النشاط</span><b>${escHtml(sp.seller_location)}</b></div>
        <div class="fact-box"><span>ساعات الدعم (بتوقيت القاهرة)</span><b>${escHtml(sp.support_hours_cairo)}</b></div>
      </div>`;
  } else if (pageKey === 'refund') {
    extraSectionHtml = `
      <div class="notice-box">
        <b>القاعدة الفعلية للاسترجاع في المتجر:</b>
        <p>الأكواد الرقمية ومنتجات التفعيل لمرة واحدة غير قابلة للاسترجاع بعد التسليم.</p>
        <p>أي طلب آخر يتعذر تنفيذه أو تسليمه يتم رد قيمته كاملة إلى رصيد المحفظة في المتجر.</p>
        <p>مدة الرد على طلبات الاسترجاع والدعم: <b>${escHtml(sp.refund_response_time)}</b></p>
      </div>`;
  }

  const waBtnHtml = waHref
    ? `<a class="btn wa" href="${escHtml(waHref)}" target="_blank" rel="noopener">تواصل واتساب (+${escHtml(sp.whatsapp_number)})</a>`
    : `<span class="wa-unset">[مسودة — لم يُضف رقم الواتساب بعد من لوحة التحكم]</span>`;

  const html = `<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>${escHtml(pageTitle)}</title>
  <meta name="description" content="${escHtml(metaDesc)}">
  <meta name="robots" content="index, follow">
  <link rel="canonical" href="${escHtml(canonicalUrl)}">
  <link rel="icon" href="/bs_icon.png" type="image/png">
  <meta property="og:type" content="website">
  <meta property="og:title" content="${escHtml(pageTitle)}">
  <meta property="og:description" content="${escHtml(metaDesc)}">
  <meta property="og:url" content="${escHtml(canonicalUrl)}">
  <style>
    :root { color-scheme: dark; --bg:#05070e; --surface:#10182b; --surface2:#17223b; --border:rgba(148,163,184,0.22); --accent:#06b6d4; --accent2:#38bdf8; --text:#f8fafc; --muted:#c3d0e3; }
    * { box-sizing: border-box; }
    body { margin:0; font-family: 'IBM Plex Sans Arabic', system-ui, -apple-system, sans-serif; background:var(--bg); color:var(--text); line-height:1.85; }
    .topbar { background:rgba(11,17,32,0.92); border-bottom:1px solid var(--border); padding:14px 20px; }
    .topbar-inner { max-width:920px; margin:0 auto; display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:12px; }
    .brand { display:flex; align-items:center; gap:10px; color:var(--text); text-decoration:none; font-weight:800; font-size:17px; }
    .brand img { width:34px; height:34px; border-radius:9px; }
    .nav-links { display:flex; gap:10px; flex-wrap:wrap; }
    .nav-links a { color:var(--muted); text-decoration:none; font-size:13.5px; padding:6px 11px; border-radius:9px; border:1px solid transparent; }
    .nav-links a.active, .nav-links a:hover { color:var(--text); background:var(--surface2); border-color:var(--border); }
    .wrap { max-width:920px; margin:28px auto 48px; padding:0 18px; }
    .card { background:var(--surface); border:1px solid var(--border); border-radius:20px; padding:28px 24px; }
    h1 { margin:0 0 12px; font-size:26px; color:var(--accent2); }
    .meta-sub { font-size:13px; color:var(--muted); margin-bottom:20px; padding-bottom:14px; border-bottom:1px solid var(--border); }
    .policy-body p { margin:0 0 12px; font-size:15px; color:var(--text); }
    .facts-grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(220px, 1fr)); gap:12px; margin:18px 0; }
    .fact-box { background:var(--surface2); border:1px solid var(--border); border-radius:14px; padding:12px 14px; }
    .fact-box span { display:block; font-size:12px; color:var(--muted); margin-bottom:4px; }
    .fact-box b { font-size:14.5px; color:var(--text); }
    .notice-box { background:rgba(6,182,212,0.08); border:1px solid rgba(56,189,248,0.35); border-radius:14px; padding:16px; margin:16px 0 20px; }
    .notice-box b { color:var(--accent2); display:block; margin-bottom:8px; }
    .notice-box p { margin:0 0 6px; font-size:14.5px; }
    .support-card { margin-top:24px; padding:18px; background:var(--surface2); border:1px solid var(--border); border-radius:16px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:14px; }
    .btn { display:inline-flex; align-items:center; gap:8px; padding:10px 18px; border-radius:11px; background:linear-gradient(135deg,#06b6d4,#8b5cf6); color:#fff; text-decoration:none; font-weight:700; font-size:14px; }
    .btn.wa { background:linear-gradient(135deg,#10b981,#059669); }
    .btn.ghost { background:transparent; border:1px solid var(--border); color:var(--text); }
    .wa-unset { font-size:13px; color:#fbbf24; }
    footer { max-width:920px; margin:0 auto 36px; padding:18px 18px 0; border-top:1px solid var(--border); font-size:13px; color:var(--muted); display:flex; justify-content:space-between; flex-wrap:wrap; gap:12px; }
    footer a { color:var(--accent2); text-decoration:none; margin-inline-end:12px; }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="/"><img src="/bs_icon.png" alt="${escHtml(bizName)}"><span>${escHtml(bizName)}</span></a>
      <nav class="nav-links" aria-label="روابط السياسات">
        <a href="/">الرئيسية</a>
        <a href="/about" class="${pageKey === 'about' ? 'active' : ''}">من نحن</a>
        <a href="/terms" class="${pageKey === 'terms' ? 'active' : ''}">الشروط والأحكام</a>
        <a href="/privacy" class="${pageKey === 'privacy' ? 'active' : ''}">الخصوصية</a>
        <a href="/refund" class="${pageKey === 'refund' ? 'active' : ''}">الاسترجاع</a>
        <a href="/warranty" class="${pageKey === 'warranty' ? 'active' : ''}">الضمان</a>
      </nav>
    </div>
  </header>
  <main class="wrap">
    <article class="card">
      <h1>${escHtml(meta.titleAr)}</h1>
      <div class="meta-sub">الجهة المسؤولة: <strong>${escHtml(bizName)}</strong> • ساعات الدعم بتوقيت القاهرة: <strong>${escHtml(sp.support_hours_cairo)}</strong></div>
      ${extraSectionHtml}
      <div class="policy-body">
        ${formatParagraphs(bodyContent)}
      </div>
      <div class="support-card">
        <div>
          <strong style="display:block; margin-bottom:4px;">هل لديك استفسار أو طلب مساعدة؟</strong>
          <div style="font-size:13px; color:var(--muted);">ساعات العمل (توقيت القاهرة): ${escHtml(sp.support_hours_cairo)}</div>
        </div>
        <div style="display:flex; gap:10px; flex-wrap:wrap; align-items:center;">
          ${waBtnHtml}
          <a class="btn ghost" href="https://t.me/TheSmartServices_bot" target="_blank" rel="noopener">فتح بوت تيليجرام</a>
          <a class="btn ghost" href="/">العودة للمتجر</a>
        </div>
      </div>
    </article>
  </main>
  <footer>
    <div>© ${new Date().getUTCFullYear()} ${escHtml(bizName)} • ساعات الدعم: ${escHtml(sp.support_hours_cairo)}</div>
    <div>
      <a href="/about">من نحن</a>
      <a href="/terms">الشروط والأحكام</a>
      <a href="/privacy">سياسة الخصوصية</a>
      <a href="/refund">سياسة الاسترجاع</a>
      <a href="/warranty">سياسة الضمان</a>
    </div>
  </footer>
</body>
</html>`;

  return new Response(html, {
    status: 200,
    headers: {
      'Content-Type': 'text/html; charset=utf-8',
      'Cache-Control': 'no-store',
    },
  });
}
