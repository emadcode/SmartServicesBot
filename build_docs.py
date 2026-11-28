import json
import os

with open('default_products.json', 'r', encoding='utf-8') as f:
    products = json.load(f)

# Enhance products with realistic features and original strike-through prices for the offer display
for p in products:
    base_p = float(p.get('price_egp') or 50)
    p['old_price_egp'] = int(round(base_p * 1.35))
    p['discount_pct'] = 25
    # generate realistic features
    cat = p.get('cat_label') or ''
    features = ["⚡ تسليم فوري وتلقائي", "🛡️ ضمان كامل طوال فترة الاشتراك", "💎 حساب رسمي أصلي 100%"]
    if 'ذكاء' in cat:
        features.append("🚀 وصول كامل لأحدث النماذج والمميزات")
    elif 'تصميم' in cat:
        features.append("🎨 قوالب احترافية وجودة فائقة")
    elif 'VPN' in cat:
        features.append("🔒 حماية وتشفير عالي وسرعة اتصال")
    else:
        features.append("🔄 تجديد مرن ودعم فني متواصل")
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
<link rel="icon" href="./bot_logo.png" type="image/png">
<script src="https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.min.js"></script>
<style>
  :root {{
    --bg-page: #f8fafc;
    --card: #ffffff;
    --border: #e2e8f0;
    --border-hover: #7dd3fc;
    --accent: #0284c7;
    --accent-light: #e0f2fe;
    --accent-hover: #0369a1;
    --sky: #38bdf8;
    --text-main: #1e293b;
    --text-muted: #64748b;
    --success: #10b981;
    --success-bg: #ecfdf5;
    --offer-badge: #ea580c;
    --offer-bg: #fff7ed;
    --radius-lg: 18px;
    --radius-md: 12px;
    --shadow-sm: 0 2px 8px rgba(15, 23, 42, 0.04);
    --shadow-md: 0 8px 24px rgba(14, 165, 233, 0.08);
    --shadow-lg: 0 16px 36px rgba(14, 165, 233, 0.12);
  }}

  * {{ box-sizing: border-box; scroll-behavior: smooth; margin: 0; padding: 0; }}
  body {{
    font-family: system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
    background: linear-gradient(180deg, #f0f9ff 0%, #f8fafc 400px, #f1f5f9 100%);
    color: var(--text-main);
    min-height: 100vh;
    overflow-x: hidden;
    position: relative;
  }}

  #bg3d {{
    position: fixed;
    top: 0; left: 0;
    width: 100vw; height: 100vh;
    z-index: 0;
    pointer-events: none;
    opacity: 0.65;
  }}

  @keyframes fadeInUp {{
    from {{ opacity: 0; transform: translateY(18px); }}
    to {{ opacity: 1; transform: translateY(0); }}
  }}

  .nav {{
    position: sticky;
    top: 0;
    z-index: 50;
    background: rgba(255, 255, 255, 0.88);
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
    border-bottom: 1px solid var(--border);
    padding: 12px 24px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    box-shadow: var(--shadow-sm);
  }}

  .brand {{
    display: flex;
    align-items: center;
    gap: 12px;
    text-decoration: none;
    color: var(--text-main);
  }}
  .brand-logo {{
    width: 44px;
    height: 44px;
    border-radius: 12px;
    object-fit: cover;
    box-shadow: 0 4px 12px rgba(2, 132, 199, 0.2);
    border: 2px solid #bae6fd;
    background: #fff;
  }}
  .brand-text h1 {{
    font-size: 19px;
    font-weight: 800;
    color: #0c4a6e;
    line-height: 1.2;
  }}
  .brand-text span {{
    font-size: 12px;
    color: var(--accent);
    font-weight: 600;
    display: flex;
    align-items: center;
    gap: 5px;
  }}
  .status-dot {{
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--success);
    display: inline-block;
    box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.2);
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
    font-weight: 600;
    text-decoration: none;
    border: 1px solid transparent;
    cursor: pointer;
    transition: all 0.2s ease;
  }}
  .btn:hover {{
    background: var(--accent-hover);
    transform: translateY(-2px);
    box-shadow: 0 4px 12px rgba(2, 132, 199, 0.25);
  }}
  .btn-outline {{
    background: #fff;
    color: #0369a1;
    border: 1px solid #bae6fd;
  }}
  .btn-outline:hover {{
    background: var(--accent-light);
    border-color: var(--sky);
  }}
  .btn-admin {{
    background: #f1f5f9;
    color: #334155;
    border: 1px solid var(--border);
  }}
  .btn-admin:hover {{
    background: #e2e8f0;
    color: #0f172a;
  }}
  .btn-support {{
    background: #ecfdf5;
    color: #065f46;
    border: 1px solid #a7f3d0;
  }}
  .btn-support:hover {{
    background: #d1fae5;
  }}

  .badge {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
    background: var(--accent-light);
    color: #0369a1;
    border: 1px solid #bae6fd;
  }}
  .badge-offer {{
    background: var(--offer-bg);
    color: var(--offer-badge);
    border: 1px solid #fed7aa;
    font-weight: 700;
  }}

  .container {{
    max-width: 1200px;
    margin: 0 auto;
    padding: 24px 16px;
    position: relative;
    z-index: 1;
  }}

  .hero {{
    background: rgba(255, 255, 255, 0.92);
    backdrop-filter: blur(12px);
    border: 1px solid var(--border);
    border-radius: 24px;
    padding: 32px 28px;
    display: grid;
    grid-template-columns: 1.25fr 1fr;
    gap: 28px;
    align-items: center;
    box-shadow: var(--shadow-md);
    margin-bottom: 24px;
    animation: fadeInUp 0.5s ease both;
  }}
  @media (max-width: 840px) {{
    .hero {{ grid-template-columns: 1fr; text-align: center; padding: 24px 18px; }}
  }}

  .hero-tag {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 12px;
    border-radius: 999px;
    background: #e0f2fe;
    color: #0369a1;
    font-size: 12.5px;
    font-weight: 700;
    margin-bottom: 12px;
  }}
  .hero h2 {{
    font-size: 28px;
    font-weight: 800;
    color: #0f172a;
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
  @media (max-width: 840px) {{
    .hero-btns {{ justify-content: center; }}
  }}
  .hero-img-wrap {{
    position: relative;
    text-align: center;
  }}
  .hero-img {{
    width: 100%;
    max-width: 480px;
    border-radius: 18px;
    box-shadow: var(--shadow-lg);
    border: 1px solid var(--border);
    transition: transform 0.3s ease;
  }}
  .hero-img:hover {{ transform: scale(1.02); }}

  .card-bar {{
    background: rgba(255, 255, 255, 0.9);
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
    padding: 10px 16px;
    border-radius: var(--radius-md);
    border: 1px solid #cbd5e1;
    background: #fff;
    color: var(--text-main);
    font-size: 14px;
    outline: none;
    transition: border-color 0.2s;
  }}
  .search-input:focus {{
    border-color: var(--accent);
    box-shadow: 0 0 0 3px rgba(2, 132, 199, 0.12);
  }}

  .cats-row {{
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 20px;
  }}
  .cat-pill {{
    padding: 8px 16px;
    border-radius: 999px;
    background: #fff;
    border: 1px solid var(--border);
    color: var(--text-muted);
    font-size: 13.5px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.2s;
  }}
  .cat-pill:hover, .cat-pill.active {{
    background: var(--accent);
    color: #fff;
    border-color: var(--accent);
    box-shadow: 0 4px 10px rgba(2, 132, 199, 0.2);
  }}

  /* Enhanced Service Cards */
  .grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(285px, 1fr));
    gap: 20px;
    margin-bottom: 30px;
  }}
  .srv-card {{
    background: #ffffff;
    border: 1px solid var(--border);
    border-radius: 18px;
    padding: 20px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: var(--shadow-sm);
    transition: all 0.25s ease;
    animation: fadeInUp 0.4s ease both;
    position: relative;
    cursor: pointer;
  }}
  .srv-card:hover {{
    transform: translateY(-5px);
    border-color: var(--sky);
    box-shadow: var(--shadow-md);
  }}
  .srv-head {{
    display: flex;
    align-items: flex-start;
    gap: 12px;
    margin-bottom: 12px;
  }}
  .srv-logo {{
    width: 48px;
    height: 48px;
    border-radius: 14px;
    background: #f0f9ff;
    border: 1px solid #bae6fd;
    padding: 5px;
    object-fit: contain;
    flex-shrink: 0;
  }}
  .srv-title {{
    font-size: 16px;
    font-weight: 800;
    color: #0f172a;
    line-height: 1.4;
  }}
  .srv-tags {{
    display: flex;
    gap: 6px;
    margin-top: 5px;
    flex-wrap: wrap;
  }}
  .srv-cat {{
    font-size: 11.5px;
    color: var(--accent);
    background: #f0f9ff;
    padding: 2px 8px;
    border-radius: 6px;
    display: inline-block;
    font-weight: 700;
  }}
  .srv-desc {{
    font-size: 13px;
    color: var(--text-muted);
    line-height: 1.6;
    margin: 12px 0 10px;
  }}
  .srv-features-list {{
    list-style: none;
    margin: 10px 0 16px;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }}
  .srv-features-list li {{
    font-size: 12px;
    color: #475569;
    display: flex;
    align-items: center;
    gap: 6px;
  }}

  .srv-footer {{
    border-top: 1px solid #f1f5f9;
    padding-top: 14px;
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
    font-size: 21px;
    font-weight: 800;
    color: #0284c7;
    line-height: 1;
  }}
  .price-old {{
    font-size: 13px;
    color: #94a3b8;
    text-decoration: line-through;
    margin-bottom: 4px;
  }}
  .srv-action-btns {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
  }}

  .news-section {{
    background: #ffffff;
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    padding: 22px;
    box-shadow: var(--shadow-sm);
    margin-bottom: 24px;
  }}
  .news-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
    gap: 14px;
    margin-top: 14px;
  }}
  .news-item {{
    display: flex;
    gap: 12px;
    align-items: center;
    background: #f8fafc;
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
    background: #fff;
    box-shadow: var(--shadow-sm);
  }}
  .news-thumb {{
    width: 60px;
    height: 60px;
    border-radius: 10px;
    object-fit: cover;
    background: #e2e8f0;
    flex-shrink: 0;
  }}
  .news-info h4 {{
    font-size: 13.5px;
    font-weight: 700;
    line-height: 1.45;
    color: #1e293b;
    margin-bottom: 4px;
  }}
  .news-src {{
    font-size: 11px;
    color: var(--accent);
    font-weight: 600;
  }}

  /* Modals */
  .modal-overlay {{
    position: fixed;
    inset: 0;
    background: rgba(15, 23, 42, 0.45);
    backdrop-filter: blur(6px);
    -webkit-backdrop-filter: blur(6px);
    display: none;
    align-items: center;
    justify-content: center;
    z-index: 1000;
    padding: 16px;
  }}
  .modal-overlay.open {{ display: flex; }}
  .modal-card {{
    background: #ffffff;
    border: 1px solid var(--border);
    border-radius: 20px;
    max-width: 520px;
    width: 100%;
    padding: 26px;
    box-shadow: 0 25px 60px rgba(15, 23, 42, 0.18);
    position: relative;
    max-height: 90vh;
    overflow-y: auto;
    animation: fadeInUp 0.3s ease both;
  }}

  /* Admin Drawer / Modal */
  .admin-panel {{
    background: #f8fafc;
    border-radius: 14px;
    padding: 16px;
    margin-top: 14px;
    border: 1px solid var(--border);
  }}
  .admin-input {{
    width: 100%;
    padding: 9px 12px;
    border-radius: 8px;
    border: 1px solid #cbd5e1;
    font-size: 13.5px;
    margin-bottom: 10px;
    background: #fff;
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
    <img src="./bot_logo.png" class="brand-logo" onerror="this.src='./banner.jpg'" alt="Logo">
    <div class="brand-text">
      <h1 id="storeName">SmartServices</h1>
      <span><span class="status-dot"></span> متصل مباشرة بالبوت</span>
    </div>
  </a>

  <div class="nav-actions">
    <span class="badge" id="fxBadge">💱 1 USD = 50.8 EGP</span>
    <button class="btn btn-outline" id="currToggleBtn" onclick="toggleCurrency()">💵 عرض بالدولار ($)</button>
    <a class="btn btn-support" href="https://t.me/emadabdelhailm" target="_blank">🎧 الدعم الفني</a>
    <a class="btn" id="mainBotLink" href="https://t.me/TheSmartServices_bot" target="_blank">🤖 فتح البوت</a>
    <button class="btn btn-admin" onclick="openAdminModal()">👑 تحكم البوت</button>
  </div>
</nav>

<div class="container">
  <!-- Hero Section -->
  <div class="hero">
    <div>
      <span class="hero-tag">⚡ تسليم فوري وتفعيل آلي عبر البوت 24/7</span>
      <h2>أفضل عروض الاشتراكات والخدمات الرقمية</h2>
      <p>اشترك بضغطة زر واحدة في شات جي بي تي، كانفا، فيجما، كاب كات، وغيرها بأقل الأسعار الرسمية. المتجر متصل لحظياً ببوت التيليجرام بتسليم فوري وضمان كامل طوال مدة اشتراكك.</p>
      <div class="hero-btns">
        <a class="btn" href="https://t.me/TheSmartServices_bot" target="_blank">🛍️ تصفح وشراء من البوت</a>
        <a class="btn btn-support" href="https://t.me/emadabdelhailm" target="_blank">💬 تواصل مع الدعم (عماد)</a>
        <a class="btn btn-outline" href="https://t.me/gaminipro" target="_blank">📢 قناة التحديثات</a>
        <span class="badge" id="servicesCountBadge">📦 28 خدمة متاحة</span>
      </div>
    </div>
    <div class="hero-img-wrap">
      <img src="./banner.jpg" class="hero-img" alt="SmartServices Banner" onerror="this.style.display='none'">
    </div>
  </div>

  <!-- Wallet Query Bar -->
  <div class="card-bar">
    <div>
      <b style="color:#0284c7;">💠 محفظتك على البوت:</b>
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

  <!-- Category Pills -->
  <div class="cats-row" id="categoryContainer"></div>

  <!-- Services Grid -->
  <div class="grid" id="servicesGrid"></div>

  <!-- News Section -->
  <div class="news-section">
    <div style="display:flex; justify-content:space-between; align-items:center;">
      <h3 style="font-size:18px; color:#0f172a;">📰 أحدث أخبار الخدمات والذكاء الاصطناعي</h3>
      <span class="badge">تحديث مستمر</span>
    </div>
    <div class="news-grid" id="newsGrid"></div>
  </div>
</div>

<!-- Service Details Modal -->
<div class="modal-overlay" id="srvModalOverlay" onclick="if(event.target===this) closeSrvModal()">
  <div class="modal-card" id="srvModalContent"></div>
</div>

<!-- Admin Control Modal (Directly Connected to Bot) -->
<div class="modal-overlay" id="adminModalOverlay" onclick="if(event.target===this) closeAdminModal()">
  <div class="modal-card">
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
      <h3 style="margin:0; font-size:18px;">👑 لوحة التحكم بالبوت والرسائل الجماعية</h3>
      <button class="btn btn-outline" style="padding:4px 10px;" onclick="closeAdminModal()">✕</button>
    </div>
    <p style="font-size:13px; color:var(--text-muted); margin-bottom:14px;">أي تعديل هنا يتصل فوراً بالبوت وينفذ الأمر مباشرة على قاعدة البيانات.</p>
    
    <label style="font-size:12px; color:var(--text-muted); font-weight:600;">🔑 رمز الأدمن السري (Admin Web Token):</label>
    <input id="adminSecretKey" class="admin-input" type="password" value="f7e082ccf80557347b0180ac">
    
    <div class="admin-panel">
      <h4 style="font-size:14px; margin-bottom:8px; color:#0c4a6e;">📢 إرسال رسالة جماعية (Broadcast) لجميع المشتركين</h4>
      <textarea id="bcastMsg" class="admin-input" style="min-height:75px;" placeholder="اكتب نص الرسالة التي ستصل لكل مستخدمي البوت فوراً..."></textarea>
      <button class="btn" style="width:100%;" onclick="sendBroadcastFromSite()">🚀 إرسال الرسالة الجماعية الآن</button>
    </div>

    <div class="admin-panel" style="margin-top:12px;">
      <h4 style="font-size:14px; margin-bottom:8px; color:#0c4a6e;">💳 شحن أو تعديل رصيد مستخدم</h4>
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
        <input id="targetUserId" class="admin-input" placeholder="Telegram ID">
        <input id="targetUserAmount" class="admin-input" type="number" placeholder="المبلغ بالجنيه (+ أو -)">
      </div>
      <button class="btn btn-outline" style="width:100%;" onclick="adjustUserBalance()">💰 حفظ وتحديث الرصيد في البوت</button>
    </div>

    <div class="admin-panel" style="margin-top:12px;">
      <h4 style="font-size:14px; margin-bottom:8px; color:#0c4a6e;">🏷️ تعديل سعر خدمة في البوت والموقع</h4>
      <div style="display:grid; grid-template-columns:1.2fr 1fr; gap:8px;">
        <select id="priceServiceSelect" class="admin-input"></select>
        <input id="newServicePrice" class="admin-input" type="number" placeholder="السعر الجديد">
      </div>
      <button class="btn btn-outline" style="width:100%;" onclick="updateServicePrice()">💾 حفظ السعر الجديد</button>
    </div>

    <div style="margin-top:16px; display:flex; justify-content:space-between; gap:10px;">
      <a class="btn btn-outline" href="./admin.html" target="_blank">🌐 اللوحة الشاملة</a>
      <button class="btn btn-admin" onclick="closeAdminModal()">إغلاق</button>
    </div>
  </div>
</div>

<script>
// Embedded Default Catalog (Guarantees zero downtime / no 0 services shown)
const DEFAULT_CATALOG = {products_js};
const DEFAULT_NEWS = {news_js};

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
let API_BASE = (new URLSearchParams(location.search).get('api') || localStorage.getItem('ss_api_url') || 'https://smartservicesbot.onrender.com').replace(/\\/+$/, '');

// 3D Background with Three.js
(function initThreeJS() {{
  try {{
    const canvas = document.getElementById('bg3d');
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(55, window.innerWidth / window.innerHeight, 0.1, 1000);
    camera.position.z = 24;
    const renderer = new THREE.WebGLRenderer({{ canvas, alpha: true, antialias: true }});
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

    // Floating 3D Torus & Icosahedron Wireframe
    const geo = new THREE.IcosahedronGeometry(7.5, 1);
    const mat = new THREE.MeshBasicMaterial({{ color: 0x38bdf8, wireframe: true, transparent: true, opacity: 0.22 }});
    const mesh = new THREE.Mesh(geo, mat);
    scene.add(mesh);

    // Starfield Particle Dust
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
    const logoSrc = s.logo_url || './bot_logo.png';
    const featuresList = (s.features || ["⚡ تسليم فوري وتلقائي", "🛡️ ضمان كامل طوال المدة", "💎 حساب رسمي أصلي"]).slice(0, 3);
    
    return `
      <div class="srv-card" style="animation-delay:${{Math.min(idx * 25, 300)}}ms" onclick="openSrvModal('${{s.id}}')">
        <div>
          <div class="srv-head">
            <img class="srv-logo" src="${{logoSrc}}" onerror="this.src='./bot_logo.png'" alt="">
            <div style="flex:1;">
              <div class="srv-title">${{s.name}}</div>
              <div class="srv-tags">
                <span class="srv-cat">${{s.cat_label || 'خدمة رقمية'}}</span>
                <span class="badge badge-offer">🔥 وفر 25%</span>
              </div>
            </div>
          </div>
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

  // Update Service Select options in Admin Modal
  const sel = document.getElementById('priceServiceSelect');
  if (sel) {{
    sel.innerHTML = STORE.services.map(s => `<option value="${{s.id}}">${{s.name}} (${{s.price_egp}} EGP)</option>`).join('');
  }}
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
        <img class="srv-logo" src="${{s.logo_url || './bot_logo.png'}}" onerror="this.src='./bot_logo.png'" style="width:56px; height:56px;">
        <div>
          <h3 style="margin:0; font-size:19px;">${{s.name}}</h3>
          <div style="display:flex; gap:6px; margin-top:4px;">
            <span class="badge">${{s.cat_label || 'خدمة مميزة'}}</span>
            <span class="badge badge-offer">🔥 عرض خاص</span>
          </div>
        </div>
      </div>
      <button class="btn btn-outline" style="padding:4px 10px;" onclick="closeSrvModal()">✕</button>
    </div>
    
    <p style="color:var(--text-muted); font-size:14px; line-height:1.7; margin-bottom:14px;">${{s.description || 'اشتراك رسمي مضمون ومفعل بتسليم فوري مع دعم كامل.'}}</p>
    
    <div style="background:#f8fafc; border:1px solid var(--border); border-radius:14px; padding:16px; margin-bottom:16px;">
      <h4 style="font-size:13.5px; color:#0c4a6e; margin-bottom:8px;">💎 مميزات الاشتراك والشروط:</h4>
      <ul style="list-style:none; padding:0; display:flex; flex-direction:column; gap:6px;">
        ${{features.map(f => `<li style="font-size:13px; color:#334155; display:flex; align-items:center; gap:6px;">${{f}}</li>`).join('')}}
      </ul>
    </div>

    <div style="background:#f0f9ff; border:1px solid #bae6fd; border-radius:14px; padding:16px; margin-bottom:18px; display:flex; justify-content:space-between; align-items:center;">
      <div>
        <div style="font-size:12px; color:#0369a1;">السعر بعد الخصم:</div>
        <div style="font-size:24px; font-weight:800; color:#0284c7;">${{priceText}} <span style="font-size:14px; color:#94a3b8; text-decoration:line-through; font-weight:normal;">${{oldPriceText}}</span></div>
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

function openAdminModal() {{
  const savedKey = localStorage.getItem('ss_admin_token') || 'f7e082ccf80557347b0180ac';
  document.getElementById('adminSecretKey').value = savedKey;
  document.getElementById('adminModalOverlay').classList.add('open');
}}
function closeAdminModal() {{ document.getElementById('adminModalOverlay').classList.remove('open'); }}

async function checkWallet() {{
  const uid = (document.getElementById('userTelegramId').value || '').trim();
  if (!uid) return;
  localStorage.setItem('ss_uid', uid);
  const statusEl = document.getElementById('walletStatusTxt');
  statusEl.textContent = '⏳ جاري جلب تفاصيل المحفظة...';
  try {{
    const res = await fetch(`${{API_BASE}}/api/public/user/${{encodeURIComponent(uid)}}`);
    const data = await res.json();
    if (!data.found) {{
      statusEl.innerHTML = '⚠️ لم يتم العثور على هذا الآيدي في قاعدة بيانات البوت بعد.';
      return;
    }}
    const refLink = `https://t.me/${{STORE.bot_username || 'TheSmartServices_bot'}}?start=ref_${{uid}}`;
    statusEl.innerHTML = `💠 <b>الرصيد:</b> <span style="color:#0284c7; font-weight:700;">${{data.balance_egp}} EGP</span> ($${{data.balance_usd}}) • 📦 الطلبات: <b>${{data.orders_count}}</b> • 🎁 الدعوات: <b>${{data.referrals_count}}</b> • <a href="${{refLink}}" target="_blank" style="color:#0284c7; font-weight:600;">🔗 رابط دعوتك</a>`;
  }} catch(e) {{
    statusEl.innerHTML = '⚠️ تعذر الاتصال بالسيرفر حالياً (يمكنك فحص رصيدك مباشرة عبر أمر /start في البوت).';
  }}
}}

async function sendBroadcastFromSite() {{
  const key = (document.getElementById('adminSecretKey').value || 'f7e082ccf80557347b0180ac').trim();
  const msg = (document.getElementById('bcastMsg').value || '').trim();
  if (!msg) {{ alert('الرجاء كتابة نص الرسالة أولاً'); return; }}
  localStorage.setItem('ss_admin_token', key);
  try {{
    const res = await fetch(`${{API_BASE}}/admin/api/broadcast`, {{
      method: 'POST',
      headers: {{
        'Content-Type': 'application/json',
        'X-Admin-Key': key
      }},
      body: JSON.stringify({{ key: key, token: key, message: msg }})
    }});
    const d = await res.json();
    if (d.ok || d.status === 'ok') {{
      alert(d.message || '✅ تم إرسال الرسالة الجماعية بنجاح لكل المشتركين!');
      document.getElementById('bcastMsg').value = '';
    }} else {{
      alert('خطأ من السيرفر: ' + (d.error || d.message || 'فشل الإرسال'));
    }}
  }} catch(e) {{
    alert('تعذر الاتصال بسيرفر البوت: ' + e.message);
  }}
}}

async function adjustUserBalance() {{
  const key = (document.getElementById('adminSecretKey').value || 'f7e082ccf80557347b0180ac').trim();
  const uid = (document.getElementById('targetUserId').value || '').trim();
  const amt = parseFloat(document.getElementById('targetUserAmount').value);
  if (!uid || isNaN(amt)) {{ alert('الرجاء كتابة Telegram ID والمبلغ بشكل صحيح'); return; }}
  localStorage.setItem('ss_admin_token', key);
  try {{
    const res = await fetch(`${{API_BASE}}/admin/api/user-balance`, {{
      method: 'POST',
      headers: {{
        'Content-Type': 'application/json',
        'X-Admin-Key': key
      }},
      body: JSON.stringify({{ key: key, token: key, user_id: uid, amount: amt, delta: amt }})
    }});
    const d = await res.json();
    if (d.ok || d.status === 'ok') {{
      alert(d.message || `✅ تم تحديث الرصيد بنجاح! الرصيد الجديد: ${{d.new_balance}} EGP`);
      document.getElementById('targetUserAmount').value = '';
    }} else {{
      alert('خطأ: ' + (d.error || d.message || 'فشلت العملية'));
    }}
  }} catch(e) {{
    alert('تعذر الاتصال بالسيرفر: ' + e.message);
  }}
}}

async function updateServicePrice() {{
  const key = (document.getElementById('adminSecretKey').value || 'f7e082ccf80557347b0180ac').trim();
  const sid = document.getElementById('priceServiceSelect').value;
  const price = parseFloat(document.getElementById('newServicePrice').value);
  if (!sid || isNaN(price) || price <= 0) {{ alert('الرجاء اختيار الخدمة وتحديد سعر صحيح'); return; }}
  localStorage.setItem('ss_admin_token', key);
  try {{
    const res = await fetch(`${{API_BASE}}/admin/api/service-price`, {{
      method: 'POST',
      headers: {{
        'Content-Type': 'application/json',
        'X-Admin-Key': key
      }},
      body: JSON.stringify({{ key: key, token: key, service_id: sid, price: price }})
    }});
    const d = await res.json();
    if (d.ok || d.status === 'ok') {{
      alert(d.message || '✅ تم تحديث سعر الخدمة في البوت والموقع فوراً!');
      fetchStoreData();
    }} else {{
      alert('خطأ: ' + (d.error || d.message));
    }}
  }} catch(e) {{
    alert('تعذر الاتصال بالسيرفر: ' + e.message);
  }}
}}

async function fetchStoreData() {{
  try {{
    const res = await fetch(`${{API_BASE}}/api/public/store`);
    if (!res.ok) throw new Error('API offline');
    const live = await res.json();
    if (live.services && live.services.length) STORE.services = live.services;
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
    console.log('Using offline catalog cache');
  }}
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

print("Generated enhanced docs/index.html successfully with", len(products), "products.")
