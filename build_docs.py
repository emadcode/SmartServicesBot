import json
import os

with open('default_products.json', 'r', encoding='utf-8') as f:
    products = json.load(f)

# Ensure every product has old price, discount pct, and features
for p in products:
    base_p = float(p.get('price_egp') or 50)
    p['old_price_egp'] = int(round(base_p * 1.35))
    p['discount_pct'] = 25
    cat = p.get('cat_label') or 'برامج وتطبيقات'
    features = ["⚡ تسليم آلي فوري عبر البوت", "🛡️ ضمان استبدال كامل طوال المدة", "💎 حساب رسمي أصلي معتمد 100%"]
    if 'ذكاء' in cat:
        features.append("🚀 وصول كامل لكافة النماذج والخواص الاحترافية")
    elif 'تصميم' in cat:
        features.append("🎨 تصدير بأعلى جودة وقوالب حصرية غير محدودة")
    elif 'VPN' in cat:
        features.append("🔒 تشفير عالي وسرعة اتصال فائقة بدون قيود")
    else:
        features.append("🔄 تجديد مرن ودعم فني متواصل 24/7")
    p['features'] = features

products_js = json.dumps(products, ensure_ascii=False)

sample_news = [
    {
        'title': 'تحديثات نماذج الذكاء الاصطناعي 2026: سرعة فائقة وتكاليف منخفضة للاشتراكات',
        'url': 'https://news.google.com/search?q=Artificial+Intelligence',
        'source': 'أخبار الذكاء الاصطناعي',
        'image': 'https://images.unsplash.com/photo-1677442136019-21780ecad995?w=150&auto=format&fit=crop&q=80'
    },
    {
        'title': 'طرق الدفع الرقمية في مصر: فودافون كاش وإنستاباي تتصدران المعاملات الفورية',
        'url': 'https://news.google.com/search?q=Instapay+Vodafone+Cash',
        'source': 'المدفوعات الرقمية',
        'image': 'https://images.unsplash.com/photo-1559526324-4b87b5e36e44?w=150&auto=format&fit=crop&q=80'
    },
    {
        'title': 'مقارنة اشتراكات برامج التصميم والمونتاج Canva و Figma و CapCut لسنة 2026',
        'url': 'https://news.google.com/search?q=Figma+Canva+Design',
        'source': 'عالم التصميم',
        'image': 'https://images.unsplash.com/photo-1626785774573-4b799315345d?w=150&auto=format&fit=crop&q=80'
    },
    {
        'title': 'حماية الخصوصية الرقمية واشتراكات الـ VPN السريعة للأفراد والشركات',
        'url': 'https://news.google.com/search?q=VPN+Security',
        'source': 'أمن المعلومات',
        'image': 'https://images.unsplash.com/photo-1563986768609-322da13575f3?w=150&auto=format&fit=crop&q=80'
    }
]
news_js = json.dumps(sample_news, ensure_ascii=False)

html = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>SmartServices — متجر الخدمات الرقمية المربوط بالبوت</title>
<link rel="icon" href="./brand_logo.svg" type="image/svg+xml">
<script src="https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.min.js"></script>
<script src="./sync.js"></script>
<style>
  :root {{
    --bg-page: #f8fafc;
    --card: #ffffff;
    --card-inner: #f8fafc;
    --border: #e2e8f0;
    --border-hover: #38bdf8;
    --accent: #0284c7;
    --accent-light: #e0f2fe;
    --accent-hover: #0369a1;
    --sky: #38bdf8;
    --text-main: #0f172a;
    --text-muted: #64748b;
    --success: #10b981;
    --success-bg: #ecfdf5;
    --offer-badge: #ea580c;
    --offer-bg: #fff7ed;
    --radius-lg: 20px;
    --radius-md: 12px;
    --shadow-sm: 0 2px 8px rgba(15, 23, 42, 0.04);
    --shadow-md: 0 10px 28px rgba(14, 165, 233, 0.08);
    --shadow-lg: 0 20px 42px rgba(14, 165, 233, 0.12);
  }}

  body.dark-mode {{
    --bg-page: #0a0f1d;
    --card: #131c31;
    --card-inner: #0d1527;
    --border: #1e2c4a;
    --border-hover: #38bdf8;
    --accent: #38bdf8;
    --accent-light: #162544;
    --accent-hover: #7dd3fc;
    --sky: #38bdf8;
    --text-main: #f8fafc;
    --text-muted: #94a3b8;
    --success: #34d399;
    --success-bg: #064e3b;
    --offer-badge: #fb923c;
    --offer-bg: #431407;
    --shadow-sm: 0 2px 8px rgba(0, 0, 0, 0.35);
    --shadow-md: 0 10px 28px rgba(0, 0, 0, 0.45);
    --shadow-lg: 0 20px 42px rgba(0, 0, 0, 0.55);
  }}

  * {{ box-sizing: border-box; scroll-behavior: smooth; margin: 0; padding: 0; }}
  body {{
    font-family: system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
    background: var(--bg-page);
    color: var(--text-main);
    min-height: 100vh;
    overflow-x: hidden;
    position: relative;
    transition: background-color 0.25s ease, color 0.25s ease;
  }}

  #bg3d {{
    position: fixed;
    top: 0; left: 0;
    width: 100vw; height: 100vh;
    z-index: 0;
    pointer-events: none;
    opacity: 0.6;
  }}

  @keyframes fadeInUp {{
    from {{ opacity: 0; transform: translateY(18px); }}
    to {{ opacity: 1; transform: translateY(0); }}
  }}
  @keyframes pulseGlow {{
    0%, 100% {{ transform: scale(1); opacity: 0.9; }}
    50% {{ transform: scale(1.15); opacity: 1; box-shadow: 0 0 12px var(--sky); }}
  }}

  /* Top Modern Navigation */
  .nav {{
    position: sticky;
    top: 0;
    z-index: 50;
    background: rgba(255, 255, 255, 0.88);
    backdrop-filter: blur(16px);
    -webkit-backdrop-filter: blur(16px);
    border-bottom: 1px solid var(--border);
    padding: 12px 24px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    box-shadow: var(--shadow-sm);
    transition: background-color 0.25s, border-color 0.25s;
  }}
  body.dark-mode .nav {{
    background: rgba(10, 15, 29, 0.88);
  }}

  .brand {{
    display: flex;
    align-items: center;
    gap: 12px;
    text-decoration: none;
    color: var(--text-main);
  }}
  .brand-logo-wrap {{
    position: relative;
    width: 44px;
    height: 44px;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .brand-logo {{
    width: 100%;
    height: 100%;
    object-fit: contain;
    filter: drop-shadow(0 4px 10px rgba(2, 132, 199, 0.3));
    transition: transform 0.3s;
  }}
  .brand:hover .brand-logo {{
    transform: rotate(5deg) scale(1.05);
  }}
  .brand-text h1 {{
    font-size: 20px;
    font-weight: 900;
    letter-spacing: -0.3px;
    color: var(--text-main);
    line-height: 1.2;
    display: flex;
    align-items: center;
    gap: 6px;
  }}
  .badge-pro {{
    font-size: 10px;
    font-weight: 800;
    background: linear-gradient(135deg, var(--accent), var(--sky));
    color: #fff;
    padding: 2px 7px;
    border-radius: 6px;
    letter-spacing: 0.5px;
  }}
  .status-line {{
    font-size: 12px;
    color: var(--accent);
    font-weight: 600;
    display: flex;
    align-items: center;
    gap: 6px;
  }}
  .status-dot {{
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--success);
    display: inline-block;
    box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.25);
  }}

  .nav-actions {{
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }}

  .btn {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 7px;
    padding: 9px 16px;
    border-radius: var(--radius-md);
    background: var(--accent);
    color: #fff;
    font-size: 13.5px;
    font-weight: 700;
    text-decoration: none;
    border: 1px solid transparent;
    cursor: pointer;
    transition: all 0.2s ease;
  }}
  .btn:hover {{
    background: var(--accent-hover);
    transform: translateY(-2px);
    box-shadow: 0 6px 16px rgba(2, 132, 199, 0.28);
  }}
  .btn-outline {{
    background: var(--card);
    color: var(--accent);
    border: 1px solid var(--border);
  }}
  .btn-outline:hover {{
    background: var(--accent-light);
    border-color: var(--sky);
  }}
  .btn-admin {{
    background: var(--card-inner);
    color: var(--text-main);
    border: 1px solid var(--border);
  }}
  .btn-admin:hover {{
    background: var(--border);
  }}
  .btn-support {{
    background: var(--success-bg);
    color: var(--success);
    border: 1px solid var(--success);
  }}
  .btn-theme {{
    background: var(--card-inner);
    color: var(--text-main);
    border: 1px solid var(--border);
    padding: 9px 13px;
    font-size: 14px;
  }}

  .badge {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 700;
    background: var(--accent-light);
    color: var(--accent);
    border: 1px solid var(--border);
  }}
  .badge-offer {{
    background: var(--offer-bg);
    color: var(--offer-badge);
    border: 1px solid var(--offer-badge);
  }}

  .container {{
    max-width: 1240px;
    margin: 0 auto;
    padding: 24px 16px;
    position: relative;
    z-index: 1;
  }}

  /* Hero Section */
  .hero {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 26px;
    padding: 34px 30px;
    display: grid;
    grid-template-columns: 1.25fr 1fr;
    gap: 30px;
    align-items: center;
    box-shadow: var(--shadow-md);
    margin-bottom: 24px;
    animation: fadeInUp 0.5s ease both;
  }}
  @media (max-width: 860px) {{
    .hero {{ grid-template-columns: 1fr; text-align: center; padding: 24px 18px; }}
  }}

  .hero-tag {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 14px;
    border-radius: 999px;
    background: var(--accent-light);
    color: var(--accent);
    font-size: 12.5px;
    font-weight: 800;
    margin-bottom: 12px;
  }}
  .hero h2 {{
    font-size: 30px;
    font-weight: 900;
    letter-spacing: -0.5px;
    color: var(--text-main);
    line-height: 1.35;
    margin-bottom: 12px;
  }}
  .hero p {{
    color: var(--text-muted);
    font-size: 15px;
    line-height: 1.7;
    margin-bottom: 22px;
  }}
  .hero-btns {{
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
    align-items: center;
  }}
  @media (max-width: 860px) {{
    .hero-btns {{ justify-content: center; }}
  }}
  .hero-img {{
    width: 100%;
    max-width: 480px;
    border-radius: 20px;
    box-shadow: var(--shadow-lg);
    border: 1px solid var(--border);
    transition: transform 0.3s ease;
  }}
  .hero-img:hover {{ transform: scale(1.02); }}

  /* Card Bar */
  .card-bar {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    padding: 16px 20px;
    box-shadow: var(--shadow-sm);
    margin-bottom: 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 14px;
    animation: fadeInUp 0.5s ease both;
  }}
  .search-input {{
    flex: 1;
    min-width: 260px;
    padding: 11px 16px;
    border-radius: var(--radius-md);
    border: 1px solid var(--border);
    background: var(--card-inner);
    color: var(--text-main);
    font-size: 14px;
    outline: none;
    transition: border-color 0.2s, box-shadow 0.2s;
  }}
  .search-input:focus {{
    border-color: var(--accent);
    box-shadow: 0 0 0 3px rgba(2, 132, 199, 0.16);
  }}

  /* Category Filter Pills */
  .cats-row {{
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 22px;
  }}
  .cat-pill {{
    padding: 9px 18px;
    border-radius: 999px;
    background: var(--card);
    border: 1px solid var(--border);
    color: var(--text-muted);
    font-size: 13.5px;
    font-weight: 700;
    cursor: pointer;
    transition: all 0.2s;
  }}
  .cat-pill:hover, .cat-pill.active {{
    background: var(--accent);
    color: #fff;
    border-color: var(--accent);
    box-shadow: 0 4px 12px rgba(2, 132, 199, 0.25);
  }}

  /* Product Cards Grid */
  .grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(295px, 1fr));
    gap: 22px;
    margin-bottom: 34px;
  }}
  .srv-card {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 20px;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: var(--shadow-sm);
    transition: all 0.28s cubic-bezier(0.4, 0, 0.2, 1);
    animation: fadeInUp 0.4s ease both;
    position: relative;
    cursor: pointer;
  }}
  .srv-card:hover {{
    transform: translateY(-6px);
    border-color: var(--border-hover);
    box-shadow: var(--shadow-md);
  }}
  .srv-banner-top {{
    width: 100%;
    height: 120px;
    object-fit: cover;
    background: var(--card-inner);
    border-bottom: 1px solid var(--border);
    transition: transform 0.3s ease;
  }}
  .srv-card:hover .srv-banner-top {{
    transform: scale(1.03);
  }}
  .srv-banner-wrap {{
    position: relative;
    overflow: hidden;
    height: 120px;
  }}
  .srv-feature-tag {{
    position: absolute;
    top: 10px;
    right: 10px;
    background: rgba(15, 23, 42, 0.78);
    backdrop-filter: blur(8px);
    color: #fff;
    font-size: 11px;
    font-weight: 800;
    padding: 3px 9px;
    border-radius: 7px;
    border: 1px solid rgba(255, 255, 255, 0.2);
  }}

  .srv-body {{
    padding: 16px 18px;
    display: flex;
    flex-direction: column;
    flex: 1;
  }}
  .srv-head {{
    display: flex;
    align-items: center;
    gap: 12px;
    margin-top: -36px;
    margin-bottom: 10px;
    position: relative;
    z-index: 2;
  }}
  .srv-logo {{
    width: 52px;
    height: 52px;
    border-radius: 14px;
    background: #ffffff;
    border: 2px solid var(--border);
    padding: 7px;
    object-fit: contain;
    box-shadow: 0 4px 14px rgba(0,0,0,0.12);
    flex-shrink: 0;
  }}
  .srv-title {{
    font-size: 16px;
    font-weight: 800;
    color: var(--text-main);
    line-height: 1.35;
    margin-top: 18px;
  }}
  .srv-tags {{
    display: flex;
    gap: 6px;
    margin: 6px 0;
    flex-wrap: wrap;
  }}
  .srv-cat {{
    font-size: 11px;
    color: var(--accent);
    background: var(--accent-light);
    padding: 2px 8px;
    border-radius: 6px;
    display: inline-block;
    font-weight: 800;
  }}
  .srv-desc {{
    font-size: 13px;
    color: var(--text-muted);
    line-height: 1.6;
    margin: 8px 0;
    min-height: 40px;
  }}
  .srv-features-list {{
    list-style: none;
    margin: 8px 0 14px;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }}
  .srv-features-list li {{
    font-size: 12px;
    color: var(--text-main);
    display: flex;
    align-items: center;
    gap: 6px;
  }}

  .srv-footer {{
    border-top: 1px solid var(--border);
    padding: 14px 18px;
    background: var(--card-inner);
    display: flex;
    flex-direction: column;
    gap: 12px;
  }}
  .srv-price-row {{
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
  }}
  .price-current {{
    font-size: 22px;
    font-weight: 900;
    color: var(--accent);
    line-height: 1;
  }}
  .price-old {{
    font-size: 13px;
    color: var(--text-muted);
    text-decoration: line-through;
    margin-bottom: 4px;
  }}
  .srv-action-btns {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
  }}

  /* News Section */
  .news-section {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    padding: 24px;
    box-shadow: var(--shadow-sm);
    margin-bottom: 24px;
  }}
  .news-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
    gap: 14px;
    margin-top: 16px;
  }}
  .news-item {{
    display: flex;
    gap: 12px;
    align-items: center;
    background: var(--card-inner);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 12px;
    text-decoration: none;
    color: var(--text-main);
    transition: all 0.2s ease;
  }}
  .news-item:hover {{
    transform: translateY(-2px);
    border-color: var(--sky);
    box-shadow: var(--shadow-sm);
  }}
  .news-thumb {{
    width: 60px;
    height: 60px;
    border-radius: 10px;
    object-fit: cover;
    background: var(--border);
    flex-shrink: 0;
  }}
  .news-info h4 {{
    font-size: 13.5px;
    font-weight: 700;
    line-height: 1.45;
    color: var(--text-main);
    margin-bottom: 4px;
  }}
  .news-src {{
    font-size: 11px;
    color: var(--accent);
    font-weight: 700;
  }}

  /* Modals */
  .modal-overlay {{
    position: fixed;
    inset: 0;
    background: rgba(10, 15, 29, 0.65);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    display: none;
    align-items: center;
    justify-content: center;
    z-index: 1000;
    padding: 16px;
  }}
  .modal-overlay.open {{ display: flex; }}
  .modal-card {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 24px;
    max-width: 540px;
    width: 100%;
    padding: 26px;
    box-shadow: 0 25px 60px rgba(0,0,0,0.3);
    position: relative;
    max-height: 90vh;
    overflow-y: auto;
    animation: fadeInUp 0.3s ease both;
  }}

  .admin-panel {{
    background: var(--card-inner);
    border-radius: 14px;
    padding: 16px;
    margin-top: 14px;
    border: 1px solid var(--border);
  }}
  .admin-input {{
    width: 100%;
    padding: 10px 12px;
    border-radius: 8px;
    border: 1px solid var(--border);
    font-size: 13.5px;
    margin-bottom: 10px;
    background: var(--card);
    color: var(--text-main);
    outline: none;
  }}
  .admin-input:focus {{
    border-color: var(--accent);
  }}
</style>
</head>
<body>
<canvas id="bg3d"></canvas>

<!-- Top Navbar -->
<nav class="nav">
  <a href="#" class="brand">
    <div class="brand-logo-wrap">
      <img src="./brand_logo.svg" class="brand-logo" alt="SmartServices Logo">
    </div>
    <div class="brand-text">
      <h1>SmartServices <span class="badge-pro">PRO</span></h1>
      <span class="status-line">
        <span class="status-dot"></span>
        <span id="pingStatusText">متصل بالسيرفر</span>
      </span>
    </div>
  </a>

  <div class="nav-actions">
    <span class="badge" id="fxBadge">💱 1 USD = 50.8 EGP</span>
    <button class="btn btn-outline" id="currToggleBtn" onclick="toggleCurrency()">💵 عرض بالدولار ($)</button>
    <button class="btn btn-theme" id="themeToggleBtn" onclick="toggleDarkMode()">🌙 الوضع الليلي</button>
    <a class="btn btn-support" href="https://t.me/emadabdelhailm" target="_blank">🎧 الدعم الفني</a>
    <a class="btn" id="mainBotLink" href="https://t.me/TheSmartServices_bot" target="_blank">🤖 فتح البوت</a>
    <a class="btn btn-admin" href="./admin.html">👑 لوحة التحكم</a>
  </div>
</nav>

<div class="container">
  <!-- Hero Section -->
  <div class="hero">
    <div>
      <span class="hero-tag">⚡ تسليم فوري وتفعيل آلي عبر البوت 24/7</span>
      <h2>منصة الاشتراكات والخدمات الرقمية الذكية</h2>
      <p>اشترك بضغطة زر واحدة في شات جي بي تي، كانفا، فيجما، كاب كات، وغيرها بأقل الأسعار الرسمية. المتجر متصل لحظياً ببوت التيليجرام بتسليم فوري وضمان كامل طوال مدة اشتراكك.</p>
      <div class="hero-btns">
        <a class="btn" href="https://t.me/TheSmartServices_bot" target="_blank">🛍️ تصفح وشراء من البوت</a>
        <a class="btn btn-support" href="https://t.me/emadabdelhailm" target="_blank">💬 تواصل مع الدعم (عماد)</a>
        <a class="btn btn-outline" href="https://t.me/gaminipro" target="_blank">📢 قناة التحديثات</a>
        <span class="badge" id="servicesCountBadge">📦 28 خدمة متاحة</span>
      </div>
    </div>
    <div>
      <img src="./banner.jpg" class="hero-img" alt="SmartServices Banner" onerror="this.style.display='none'">
    </div>
  </div>

  <!-- Wallet Query Bar -->
  <div class="card-bar">
    <div>
      <b style="color:var(--accent);">💠 محفظتك على البوت:</b>
      <span id="walletStatusTxt" style="color:var(--text-muted); font-size:13.5px; margin-right:6px;">أدخل الآيدي (Telegram ID) لمعرفة رصيدك ورابط دعوتك</span>
    </div>
    <div style="display:flex; gap:8px; flex-wrap:wrap;">
      <input id="userTelegramId" class="search-input" style="min-width:180px; max-width:240px;" placeholder="مثال: 1941469722">
      <button class="btn btn-outline" onclick="checkWallet()">🔍 استعلام</button>
    </div>
  </div>

  <!-- Search & Action Bar -->
  <div class="card-bar" style="background:transparent; border:none; box-shadow:none; padding:0;">
    <input id="srvSearchInput" class="search-input" placeholder="🔍 ابحث عن خدمة (ChatGPT, Canva, Capcut, VPN, Cursor...)" oninput="renderServices()">
    <button class="btn btn-outline" onclick="fetchStoreData()">🔄 مزامنة الأسعار الحية</button>
  </div>

  <!-- Category Filter Pills -->
  <div class="cats-row" id="categoryContainer"></div>

  <!-- Services Grid -->
  <div class="grid" id="servicesGrid"></div>

  <!-- News Section -->
  <div class="news-section">
    <div style="display:flex; justify-content:space-between; align-items:center;">
      <h3 style="font-size:18px; color:var(--text-main);">📰 أحدث أخبار الخدمات والذكاء الاصطناعي</h3>
      <span class="badge">تحديث مستمر</span>
    </div>
    <div class="news-grid" id="newsGrid"></div>
  </div>
</div>

<!-- Service Details Modal -->
<div class="modal-overlay" id="srvModalOverlay" onclick="if(event.target===this) closeSrvModal()">
  <div class="modal-card" id="srvModalContent"></div>
</div>

<script>
// Embedded Catalog with bespoke artwork and official logos
const DEFAULT_CATALOG = {products_js};
const DEFAULT_NEWS = {news_js};

// Apply custom prices from localStorage cache
const localPrices = JSON.parse(localStorage.getItem('ss_custom_prices') || '{{}}');
DEFAULT_CATALOG.forEach(p => {{
  if (localPrices[p.id]) {{
    p.price_egp = parseFloat(localPrices[p.id]);
    p.price_usd = parseFloat((p.price_egp / 50.8).toFixed(2));
  }}
}});

let STORE = {{
  store_name: 'SmartServices',
  bot_username: 'TheSmartServices_bot',
  group_url: 'https://t.me/gaminipro',
  usd_egp: 50.8,
  services: DEFAULT_CATALOG,
  news: DEFAULT_NEWS
}};

let CURRENCY = 'EGP';
let CURRENT_CAT = 'ALL';

// Dark Mode Handling
function toggleDarkMode() {{
  const isDark = document.body.classList.toggle('dark-mode');
  localStorage.setItem('ss_dark_mode', isDark ? '1' : '0');
  document.getElementById('themeToggleBtn').textContent = isDark ? '☀️ الوضع النهاري' : '🌙 الوضع الليلي';
}}
if (localStorage.getItem('ss_dark_mode') === '1') {{
  document.body.classList.add('dark-mode');
  const btn = document.getElementById('themeToggleBtn');
  if (btn) btn.textContent = '☀️ الوضع النهاري';
}}

// Three.js 3D Interactive Background
(function initThreeJS() {{
  try {{
    const canvas = document.getElementById('bg3d');
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(55, window.innerWidth / window.innerHeight, 0.1, 1000);
    camera.position.z = 24;
    const renderer = new THREE.WebGLRenderer({{ canvas, alpha: true, antialias: true }});
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

    const geo = new THREE.IcosahedronGeometry(7.5, 1);
    const mat = new THREE.MeshBasicMaterial({{ color: 0x38bdf8, wireframe: true, transparent: true, opacity: 0.22 }});
    const mesh = new THREE.Mesh(geo, mat);
    scene.add(mesh);

    const pCount = 200;
    const pPos = new Float32Array(pCount * 3);
    for (let i = 0; i < pCount * 3; i++) {{
      pPos[i] = (Math.random() - 0.5) * 55;
    }}
    const pGeo = new THREE.BufferGeometry();
    pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
    const pMat = new THREE.PointsMaterial({{ color: 0x0284c7, size: 0.22, transparent: true, opacity: 0.45 }});
    const particles = new THREE.Points(pGeo, pMat);
    scene.add(particles);

    let mouseX = 0, mouseY = 0;
    window.addEventListener('mousemove', (e) => {{
      mouseX = (e.clientX / window.innerWidth - 0.5) * 0.5;
      mouseY = (e.clientY / window.innerHeight - 0.5) * 0.5;
    }});

    window.addEventListener('resize', () => {{
      camera.aspect = window.innerWidth / window.innerHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(window.innerWidth, window.innerHeight);
    }});

    function animate() {{
      requestAnimationFrame(animate);
      mesh.rotation.x += 0.002;
      mesh.rotation.y += 0.0035 + mouseX * 0.02;
      particles.rotation.y += 0.0006;
      particles.rotation.x = mouseY * 0.1;
      renderer.render(scene, camera);
    }}
    animate();
  }} catch(e) {{
    console.warn('ThreeJS background not supported', e);
  }}
}})();

function toggleCurrency() {{
  CURRENCY = CURRENCY === 'EGP' ? 'USD' : 'EGP';
  document.getElementById('currToggleBtn').textContent = CURRENCY === 'USD' ? '🇪🇬 عرض بالجنيه (EGP)' : '💵 عرض بالدولار ($)';
  renderServices();
}}

function renderCategories() {{
  const cats = ['ALL', ...new Set(STORE.services.map(s => s.cat_label).filter(Boolean))];
  const container = document.getElementById('categoryContainer');
  container.innerHTML = cats.map(c => `
    <button class="cat-pill ${{c === CURRENT_CAT ? 'active' : ''}}" onclick="selectCategory('${{c}}')">
      ${{c === 'ALL' ? '🌟 كل الخدمات (' + STORE.services.length + ')' : c}}
    </button>
  `).join('');
}}

function selectCategory(c) {{
  CURRENT_CAT = c;
  renderCategories();
  renderServices();
}}

function renderServices() {{
  const query = (document.getElementById('srvSearchInput').value || '').trim().toLowerCase();
  const list = STORE.services.filter(s => {{
    const matchesCat = (CURRENT_CAT === 'ALL' || s.cat_label === CURRENT_CAT);
    const matchesQuery = !query || s.name.toLowerCase().includes(query) || (s.category || '').toLowerCase().includes(query) || (s.description || '').toLowerCase().includes(query);
    return matchesCat && matchesQuery;
  }});

  const botBase = `https://t.me/${{STORE.bot_username || 'TheSmartServices_bot'}}`;
  const grid = document.getElementById('servicesGrid');

  if (!list.length) {{
    grid.innerHTML = '<div style="grid-column:1/-1; text-align:center; padding:30px; color:var(--text-muted);">لا توجد خدمات مطابقة لبحثك.</div>';
    return;
  }}

  grid.innerHTML = list.map((s, idx) => {{
    const priceText = CURRENCY === 'USD' ? `$${{(s.price_usd || s.price_egp / STORE.usd_egp).toFixed(2)}} USD` : `${{s.price_egp}} EGP`;
    const oldPriceText = CURRENCY === 'USD' ? `$${{((s.old_price_egp || s.price_egp * 1.3) / STORE.usd_egp).toFixed(2)}}` : `${{s.old_price_egp || Math.round(s.price_egp * 1.3)}} EGP`;
    const buyUrl = `${{botBase}}?start=buy_${{s.id}}`;
    const logoSrc = s.logo_url || './brand_logo.svg';
    const bannerImg = s.banner_img || 'https://images.unsplash.com/photo-1550751827-4bd374c3f58b?w=600&auto=format&fit=crop&q=80';
    const featureBadge = s.feature_badge || '🔥 وفر 25%';
    const featuresList = (s.features || ["⚡ تسليم آلي فوري", "🛡️ ضمان استبدال كامل", "💎 حساب رسمي أصلي"]).slice(0, 3);
    
    return `
      <div class="srv-card" style="animation-delay:${{Math.min(idx * 25, 300)}}ms" onclick="openSrvModal('${{s.id}}')">
        <div class="srv-banner-wrap">
          <img class="srv-banner-top" src="${{bannerImg}}" alt="" loading="lazy">
          <span class="srv-feature-tag">${{featureBadge}}</span>
        </div>
        <div class="srv-body">
          <div class="srv-head">
            <img class="srv-logo" src="${{logoSrc}}" onerror="this.src='./brand_logo.svg'" alt="${{s.name}}">
            <div style="flex:1;">
              <div class="srv-tags">
                <span class="srv-cat">${{s.cat_label || 'خدمة رقمية'}}</span>
                <span class="badge badge-offer">🔥 خصم محدود</span>
              </div>
            </div>
          </div>
          <div class="srv-title">${{s.name}}</div>
          <div class="srv-desc">${{s.description || 'اشتراك رسمي فوري ومضمون مع دعم فني متواصل.'}}</div>
          <ul class="srv-features-list">
            ${{featuresList.map(f => `<li>${{f}}</li>`).join('')}}
          </ul>
        </div>
        <div class="srv-footer">
          <div class="srv-price-row">
            <div>
              <div class="price-old">${{oldPriceText}}</div>
              <div class="price-current">${{priceText}}</div>
            </div>
            <span class="badge" style="background:#ecfdf5; color:#059669; border-color:#a7f3d0;">🟢 متاح للتفعيل</span>
          </div>
          <div class="srv-action-btns">
            <button class="btn btn-outline" onclick="event.stopPropagation(); openSrvModal('${{s.id}}')">👁️ تفاصيل العرض</button>
            <a class="btn" href="${{buyUrl}}" target="_blank" onclick="event.stopPropagation()">⚡ شراء بالبوت</a>
          </div>
        </div>
      </div>
    `;
  }}).join('');
}}

function renderNews() {{
  const list = STORE.news || DEFAULT_NEWS;
  const grid = document.getElementById('newsGrid');
  grid.innerHTML = list.map(n => `
    <a class="news-item" href="${{n.url}}" target="_blank">
      <img class="news-thumb" src="${{n.image}}" onerror="this.style.display='none'" alt="">
      <div class="news-info">
        <h4>${{n.title}}</h4>
        <span class="news-src">🔗 ${{n.source || 'أخبار التقنية'}}</span>
      </div>
    </a>
  `).join('');
}}

function openSrvModal(id) {{
  const s = STORE.services.find(x => String(x.id) === String(id));
  if (!s) return;
  const priceText = CURRENCY === 'USD' ? `$${{(s.price_usd || s.price_egp / STORE.usd_egp).toFixed(2)}} USD` : `${{s.price_egp}} EGP`;
  const oldPriceText = CURRENCY === 'USD' ? `$${{((s.old_price_egp || s.price_egp * 1.3) / STORE.usd_egp).toFixed(2)}}` : `${{s.old_price_egp || Math.round(s.price_egp * 1.3)}} EGP`;
  const buyUrl = `https://t.me/${{STORE.bot_username || 'TheSmartServices_bot'}}?start=buy_${{s.id}}`;
  const features = s.features || ["⚡ تسليم آلي فوري عبر البوت", "🛡️ ضمان استبدال كامل طوال المدة", "💎 حساب رسمي أصلي معتمد", "🎧 دعم فني واستشارات متواصلة 24/7"];
  
  document.getElementById('srvModalContent').innerHTML = `
    <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:14px;">
      <div style="display:flex; gap:12px; align-items:center;">
        <img class="srv-logo" src="${{s.logo_url || './brand_logo.svg'}}" onerror="this.src='./brand_logo.svg'" style="width:58px; height:58px;">
        <div>
          <h3 style="margin:0; font-size:19px; color:var(--text-main);">${{s.name}}</h3>
          <div style="display:flex; gap:6px; margin-top:4px;">
            <span class="badge">${{s.cat_label || 'خدمة مميزة'}}</span>
            <span class="badge badge-offer">🔥 عرض خاص</span>
          </div>
        </div>
      </div>
      <button class="btn btn-outline" style="padding:4px 10px;" onclick="closeSrvModal()">✕</button>
    </div>
    
    <p style="color:var(--text-muted); font-size:14px; line-height:1.7; margin-bottom:14px;">${{s.description || 'اشتراك رسمي مضمون ومفعل بتسليم فوري مع دعم كامل.'}}</p>
    
    <div style="background:var(--card-inner); border:1px solid var(--border); border-radius:14px; padding:16px; margin-bottom:16px;">
      <h4 style="font-size:13.5px; color:var(--accent); margin-bottom:8px;">💎 مميزات الاشتراك والشروط:</h4>
      <ul style="list-style:none; padding:0; display:flex; flex-direction:column; gap:6px;">
        ${{features.map(f => `<li style="font-size:13px; color:var(--text-main); display:flex; align-items:center; gap:6px;">${{f}}</li>`).join('')}}
      </ul>
    </div>

    <div style="background:var(--card-inner); border:1px solid var(--border); border-radius:14px; padding:16px; margin-bottom:18px; display:flex; justify-content:space-between; align-items:center;">
      <div>
        <div style="font-size:12px; color:var(--accent);">السعر بعد الخصم:</div>
        <div style="font-size:24px; font-weight:800; color:var(--accent);">${{priceText}} <span style="font-size:14px; color:var(--text-muted); text-decoration:line-through; font-weight:normal;">${{oldPriceText}}</span></div>
      </div>
      <span class="badge" style="background:#ecfdf5; color:#059669; border-color:#a7f3d0; font-size:12.5px;">🟢 تسليم آلي فوري</span>
    </div>

    <div style="display:flex; flex-direction:column; gap:8px;">
      <a class="btn" style="padding:12px; font-size:15px;" href="${{buyUrl}}" target="_blank">⚡ شراء الخدمة وتفعيلها فوراً عبر البوت</a>
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
        <a class="btn btn-support" href="https://t.me/emadabdelhailm" target="_blank">🎧 تواصل مع الدعم (عماد)</a>
        <button class="btn btn-outline" onclick="navigator.clipboard.writeText('${{buyUrl}}'); alert('تم نسخ رابط الخدمة!')">📋 نسخ رابط الخدمة</button>
      </div>
    </div>
  `;
  document.getElementById('srvModalOverlay').classList.add('open');
}}
function closeSrvModal() {{ document.getElementById('srvModalOverlay').classList.remove('open'); }}

async function checkWallet() {{
  const uid = (document.getElementById('userTelegramId').value || '').trim();
  if (!uid) return;
  localStorage.setItem('ss_uid', uid);
  const statusEl = document.getElementById('walletStatusTxt');
  statusEl.textContent = '⏳ جاري جلب تفاصيل المحفظة...';
  try {{
    const res = await SmartSync.fetchApi(`/api/public/user/${{encodeURIComponent(uid)}}`);
    const data = await res.json();
    if (!data.found) {{
      statusEl.innerHTML = '⚠️ لم يتم العثور على هذا الآيدي في قاعدة بيانات البوت بعد.';
      return;
    }}
    const refLink = `https://t.me/${{STORE.bot_username || 'TheSmartServices_bot'}}?start=ref_${{uid}}`;
    statusEl.innerHTML = `💠 <b>الرصيد:</b> <span style="color:var(--accent); font-weight:700;">${{data.balance_egp}} EGP</span> ($${{data.balance_usd}}) • 📦 الطلبات: <b>${{data.orders_count}}</b> • 🎁 الدعوات: <b>${{data.referrals_count}}</b> • <a href="${{refLink}}" target="_blank" style="color:var(--accent); font-weight:600;">🔗 رابط دعوتك</a>`;
  }} catch(e) {{
    statusEl.innerHTML = '⚠️ تعذر الاتصال بالسيرفر حالياً (يمكنك فحص رصيدك مباشرة عبر أمر /start في البوت).';
  }}
}}

async function fetchStoreData() {{
  try {{
    const res = await SmartSync.fetchApi('/api/public/store');
    if (!res.ok) throw new Error('API offline');
    const live = await res.json();
    if (live.services && live.services.length) {{
      live.services.forEach(ls => {{
        const matched = DEFAULT_CATALOG.find(d => String(d.id) === String(ls.id));
        if (matched) {{
          ls.logo_url = matched.logo_url;
          ls.banner_img = matched.banner_img;
          ls.features = matched.features;
          ls.old_price_egp = matched.old_price_egp;
          ls.feature_badge = matched.feature_badge;
        }}
      }});
      STORE.services = live.services;
    }}
    if (live.news && live.news.length) STORE.news = live.news;
    if (live.bot_username) STORE.bot_username = live.bot_username;
    if (live.usd_egp) STORE.usd_egp = live.usd_egp;
    if (live.store_name) STORE.store_name = live.store_name;

    document.getElementById('storeName').textContent = STORE.store_name;
    document.getElementById('fxBadge').textContent = `💱 1 USD = ${{STORE.usd_egp}} EGP`;
    document.getElementById('servicesCountBadge').textContent = `📦 ${{STORE.services.length}} خدمة متاحة`;
    document.getElementById('mainBotLink').href = `https://t.me/${{STORE.bot_username || 'TheSmartServices_bot'}}`;

    renderCategories();
    renderServices();
    renderNews();
  }} catch(e) {{
    console.log('Using offline catalog cache with bespoke artwork');
  }}
}}

// Listen to Live Real-Time Events from Dashboard (BroadcastChannel)
if (window.SmartSync) {{
  SmartSync.onMessage((msg) => {{
    if (!msg || !msg.type) return;
    if (msg.type === 'PRICE_UPDATE') {{
      const sid = String(msg.payload.id);
      const newPrice = parseFloat(msg.payload.price);
      const target = STORE.services.find(s => String(s.id) === sid);
      if (target && !isNaN(newPrice)) {{
        target.price_egp = newPrice;
        target.price_usd = parseFloat((newPrice / STORE.usd_egp).toFixed(2));
        target.old_price_egp = Math.round(newPrice * 1.35);
        renderServices();
      }}
    }} else if (msg.type === 'OFFER_TOGGLE') {{
      const sid = String(msg.payload.id);
      const target = STORE.services.find(s => String(s.id) === sid);
      if (target) {{
        target.is_offer = !target.is_offer;
        renderServices();
      }}
    }}
  }});

  // Live Ping & Health Check
  SmartSync.pingServer((res) => {{
    const el = document.getElementById('pingStatusText');
    if (!el) return;
    if (res.online) {{
      el.textContent = `متصل بالسيرفر (${{res.latency}}ms)`;
      el.style.color = 'var(--success)';
    }} else {{
      el.textContent = 'وضع التصفح السريع';
      el.style.color = 'var(--accent)';
    }}
  }});
}}

// Initialize
renderCategories();
renderServices();
renderNews();
fetchStoreData();
setInterval(fetchStoreData, 60000);

const savedUid = new URLSearchParams(location.search).get('uid') || localStorage.getItem('ss_uid') || '';
if (savedUid) {{
  document.getElementById('userTelegramId').value = savedUid;
  checkWallet();
}}
</script>
</body>
</html>"""

with open('docs/index.html', 'w', encoding='utf-8') as f:
    f.write(html)

print("Generated senior-architect docs/index.html successfully with bespoke artwork and full real-time bridge.")
