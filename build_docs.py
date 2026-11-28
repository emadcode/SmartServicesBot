import json
import os

with open('default_products.json', 'r', encoding='utf-8') as f:
    products = json.load(f)

# Ensure every product has old price, discount pct, duration, and features
for p in products:
    base_p = float(p.get('price_egp') or 50)
    p['old_price_egp'] = int(round(base_p * 1.35))
    p['discount_pct'] = 25
    cat = p.get('cat_label') or 'برامج وتطبيقات'
    
    # Extract duration from name if present
    name_lower = p['name'].lower()
    if '1 year' in name_lower or '12m' in name_lower or 'سنة' in name_lower:
        p['duration'] = 'سنة كاملة (12 شهر)'
    elif '2year' in name_lower or 'سنتين' in name_lower:
        p['duration'] = 'سنتين كاملتين (24 شهر)'
    elif '6m' in name_lower or '6 أشهر' in name_lower or '6 شهور' in name_lower:
        p['duration'] = '6 أشهر'
    elif '3m' in name_lower or '3 أشهر' in name_lower:
        p['duration'] = '3 أشهر'
    elif '2m' in name_lower:
        p['duration'] = 'شهرين'
    elif '1 month' in name_lower or '1m' in name_lower or 'شهر' in name_lower or '30day' in name_lower:
        p['duration'] = 'شهر كامل (30 يوم)'
    else:
        p['duration'] = 'اشتراك كامل'
        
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

html_template = """<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
<meta http-equiv="Pragma" content="no-cache">
<meta http-equiv="Expires" content="0">
<title>SmartServices — متجر الاشتراكات الرقمية الاحترافي</title>
<link rel="icon" href="./brand_logo.svg" type="image/svg+xml">
<script src="https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.min.js"></script>
<script src="./sync.js?v=3.0.0"></script>
<style>
  :root {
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
  }

  body.dark-mode {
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
  }

  * { box-sizing: border-box; scroll-behavior: smooth; margin: 0; padding: 0; }
  body {
    font-family: system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
    background: var(--bg-page);
    color: var(--text-main);
    min-height: 100vh;
    overflow-x: hidden;
    position: relative;
    transition: background-color 0.25s ease, color 0.25s ease;
  }

  #bg3d {
    position: fixed;
    top: 0; left: 0;
    width: 100vw; height: 100vh;
    z-index: 0;
    pointer-events: none;
    opacity: 0.6;
  }

  @keyframes fadeInUp {
    from { opacity: 0; transform: translateY(18px); }
    to { opacity: 1; transform: translateY(0); }
  }
  @keyframes slideInRight {
    from { transform: translateX(100%); }
    to { transform: translateX(0); }
  }
  @keyframes pulseGlow {
    0%, 100% { transform: scale(1); opacity: 0.9; }
    50% { transform: scale(1.15); opacity: 1; box-shadow: 0 0 12px var(--sky); }
  }

  /* Top Modern Navigation */
  .nav {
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
  }
  body.dark-mode .nav {
    background: rgba(10, 15, 29, 0.88);
  }

  .brand {
    display: flex;
    align-items: center;
    gap: 12px;
    text-decoration: none;
    color: var(--text-main);
  }
  .brand-logo-wrap {
    position: relative;
    width: 44px;
    height: 44px;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .brand-logo {
    width: 100%;
    height: 100%;
    object-fit: contain;
    filter: drop-shadow(0 4px 10px rgba(2, 132, 199, 0.3));
    transition: transform 0.3s;
  }
  .brand:hover .brand-logo {
    transform: rotate(5deg) scale(1.05);
  }
  .brand-text h1 {
    font-size: 20px;
    font-weight: 900;
    letter-spacing: -0.3px;
    color: var(--text-main);
    line-height: 1.2;
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .badge-pro {
    font-size: 10px;
    font-weight: 800;
    background: linear-gradient(135deg, var(--accent), var(--sky));
    color: #fff;
    padding: 2px 7px;
    border-radius: 6px;
    letter-spacing: 0.5px;
  }
  .status-line {
    font-size: 12px;
    color: var(--accent);
    font-weight: 600;
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .status-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--success);
    display: inline-block;
    box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.25);
  }

  .nav-actions {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }

  .btn {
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
  }
  .btn:hover {
    background: var(--accent-hover);
    transform: translateY(-2px);
    box-shadow: 0 6px 16px rgba(2, 132, 199, 0.28);
  }
  .btn-outline {
    background: var(--card);
    color: var(--accent);
    border: 1px solid var(--border);
  }
  .btn-outline:hover {
    background: var(--accent-light);
    border-color: var(--sky);
  }
  .btn-admin {
    background: var(--card-inner);
    color: var(--text-main);
    border: 1px solid var(--border);
  }
  .btn-admin:hover {
    background: var(--border);
  }
  .btn-support {
    background: var(--success-bg);
    color: var(--success);
    border: 1px solid var(--success);
  }
  .btn-cart {
    background: linear-gradient(135deg, #0284c7, #0ea5e9);
    color: #fff;
    position: relative;
    border: none;
    box-shadow: 0 4px 14px rgba(2, 132, 199, 0.35);
  }
  .btn-cart:hover {
    transform: translateY(-2px);
    box-shadow: 0 8px 22px rgba(2, 132, 199, 0.45);
  }
  .cart-badge {
    background: #ef4444;
    color: #fff;
    font-size: 11px;
    font-weight: 800;
    padding: 1px 6px;
    border-radius: 999px;
    margin-right: 2px;
  }
  .btn-theme {
    background: var(--card-inner);
    color: var(--text-main);
    border: 1px solid var(--border);
    padding: 9px 13px;
    font-size: 14px;
  }

  .badge {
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
  }
  .badge-offer {
    background: var(--offer-bg);
    color: var(--offer-badge);
    border: 1px solid var(--offer-badge);
  }

  .container {
    max-width: 1240px;
    margin: 0 auto;
    padding: 24px 16px;
    position: relative;
    z-index: 1;
  }

  /* Hero Section */
  .hero {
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
  }
  @media (max-width: 860px) {
    .hero { grid-template-columns: 1fr; text-align: center; padding: 24px 18px; }
  }

  .hero-tag {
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
  }
  .hero h2 {
    font-size: 30px;
    font-weight: 900;
    letter-spacing: -0.5px;
    color: var(--text-main);
    line-height: 1.35;
    margin-bottom: 12px;
  }
  .hero p {
    color: var(--text-muted);
    font-size: 15px;
    line-height: 1.7;
    margin-bottom: 22px;
  }
  .hero-btns {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
    align-items: center;
  }
  @media (max-width: 860px) {
    .hero-btns { justify-content: center; }
  }
  .hero-img {
    width: 100%;
    max-width: 480px;
    border-radius: 20px;
    box-shadow: var(--shadow-lg);
    border: 1px solid var(--border);
    transition: transform 0.3s ease;
  }
  .hero-img:hover { transform: scale(1.02); }

  /* Metrics Bar */
  .metrics-bar {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 14px;
    margin-bottom: 24px;
  }
  .metric-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 16px 20px;
    display: flex;
    align-items: center;
    gap: 14px;
    box-shadow: var(--shadow-sm);
  }
  .metric-icon {
    font-size: 28px;
    width: 48px;
    height: 48px;
    border-radius: 12px;
    background: var(--accent-light);
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .metric-info h4 {
    font-size: 15px;
    font-weight: 800;
    color: var(--text-main);
  }
  .metric-info p {
    font-size: 12px;
    color: var(--text-muted);
    margin-top: 2px;
  }

  /* Card Bar */
  .card-bar {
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
  }
  .search-input {
    flex: 1;
    min-width: 260px;
    padding: 12px 16px;
    border-radius: var(--radius-md);
    border: 1px solid var(--border);
    background: var(--card-inner);
    color: var(--text-main);
    font-size: 14px;
    outline: none;
    transition: border-color 0.2s, box-shadow 0.2s;
  }
  .search-input:focus {
    border-color: var(--accent);
    box-shadow: 0 0 0 3px rgba(2, 132, 199, 0.16);
  }

  /* Category Filter Pills */
  .cats-row {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 22px;
  }
  .cat-pill {
    padding: 9px 18px;
    border-radius: 999px;
    background: var(--card);
    border: 1px solid var(--border);
    color: var(--text-muted);
    font-size: 13.5px;
    font-weight: 700;
    cursor: pointer;
    transition: all 0.2s;
  }
  .cat-pill:hover, .cat-pill.active {
    background: var(--accent);
    color: #fff;
    border-color: var(--accent);
    box-shadow: 0 4px 12px rgba(2, 132, 199, 0.25);
  }

  /* Product Cards Grid */
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(295px, 1fr));
    gap: 22px;
    margin-bottom: 34px;
  }
  .srv-card {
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
  }
  .srv-card:hover {
    transform: translateY(-6px);
    border-color: var(--border-hover);
    box-shadow: var(--shadow-md);
  }
  
  .srv-banner-wrap {
    position: relative;
    overflow: hidden;
    height: 140px;
    background: #0f172a;
  }
  .srv-banner-top {
    width: 100%;
    height: 100%;
    object-fit: cover;
    transition: transform 0.35s ease;
  }
  .srv-card:hover .srv-banner-top {
    transform: scale(1.06);
  }
  .srv-feature-tag {
    position: absolute;
    top: 10px;
    right: 10px;
    background: rgba(15, 23, 42, 0.82);
    backdrop-filter: blur(8px);
    color: #fff;
    font-size: 11px;
    font-weight: 800;
    padding: 3px 9px;
    border-radius: 7px;
    border: 1px solid rgba(255, 255, 255, 0.2);
  }
  .srv-duration-tag {
    position: absolute;
    bottom: 10px;
    left: 10px;
    background: rgba(2, 132, 199, 0.85);
    backdrop-filter: blur(8px);
    color: #fff;
    font-size: 11px;
    font-weight: 800;
    padding: 3px 9px;
    border-radius: 7px;
    border: 1px solid rgba(255, 255, 255, 0.2);
  }

  .srv-body {
    padding: 16px 18px;
    display: flex;
    flex-direction: column;
    flex: 1;
  }
  .srv-head {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-top: -38px;
    margin-bottom: 10px;
    position: relative;
    z-index: 2;
  }
  .srv-logo {
    width: 54px;
    height: 54px;
    border-radius: 14px;
    background: #ffffff;
    border: 2px solid var(--border);
    padding: 7px;
    object-fit: contain;
    box-shadow: 0 4px 14px rgba(0,0,0,0.14);
    flex-shrink: 0;
  }
  .srv-title {
    font-size: 16px;
    font-weight: 800;
    color: var(--text-main);
    line-height: 1.35;
    margin-top: 16px;
  }
  .srv-tags {
    display: flex;
    gap: 6px;
    margin: 6px 0;
    flex-wrap: wrap;
  }
  .srv-cat {
    font-size: 11px;
    color: var(--accent);
    background: var(--accent-light);
    padding: 2px 8px;
    border-radius: 6px;
    display: inline-block;
    font-weight: 800;
  }
  .srv-desc {
    font-size: 13px;
    color: var(--text-muted);
    line-height: 1.6;
    margin: 8px 0;
    min-height: 38px;
  }
  .srv-features-list {
    list-style: none;
    margin: 8px 0 14px;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .srv-features-list li {
    font-size: 12px;
    color: var(--text-main);
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .srv-footer {
    border-top: 1px solid var(--border);
    padding: 14px 18px;
    background: var(--card-inner);
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .srv-price-row {
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
  }
  .price-current {
    font-size: 22px;
    font-weight: 900;
    color: var(--accent);
    line-height: 1;
  }
  .price-old {
    font-size: 13px;
    color: var(--text-muted);
    text-decoration: line-through;
    margin-bottom: 4px;
  }
  .srv-action-btns {
    display: grid;
    grid-template-columns: 1.1fr 1fr;
    gap: 8px;
  }

  /* News Section */
  .news-section {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    padding: 24px;
    box-shadow: var(--shadow-sm);
    margin-bottom: 24px;
  }
  .news-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
    gap: 14px;
    margin-top: 16px;
  }
  .news-item {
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
  }
  .news-item:hover {
    transform: translateY(-2px);
    border-color: var(--sky);
    box-shadow: var(--shadow-sm);
  }
  .news-thumb {
    width: 60px;
    height: 60px;
    border-radius: 10px;
    object-fit: cover;
    background: var(--border);
    flex-shrink: 0;
  }
  .news-info h4 {
    font-size: 13.5px;
    font-weight: 700;
    line-height: 1.45;
    color: var(--text-main);
    margin-bottom: 4px;
  }
  .news-src {
    font-size: 11px;
    color: var(--accent);
    font-weight: 700;
  }

  /* Why Choose Us Section */
  .why-section {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    padding: 30px;
    box-shadow: var(--shadow-sm);
    margin-bottom: 24px;
  }
  .why-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
    gap: 18px;
    margin-top: 20px;
  }
  .why-card {
    background: var(--card-inner);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 20px;
    text-align: right;
    transition: transform 0.2s;
  }
  .why-card:hover {
    transform: translateY(-3px);
    border-color: var(--accent);
  }
  .why-icon {
    font-size: 32px;
    margin-bottom: 12px;
  }
  .why-card h4 {
    font-size: 16px;
    font-weight: 800;
    color: var(--text-main);
    margin-bottom: 6px;
  }
  .why-card p {
    font-size: 13px;
    color: var(--text-muted);
    line-height: 1.6;
  }

  /* Reviews Section */
  .reviews-section {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    padding: 30px;
    box-shadow: var(--shadow-sm);
    margin-bottom: 24px;
  }
  .reviews-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 16px;
    margin-top: 20px;
  }
  .rev-card {
    background: var(--card-inner);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 18px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }
  .rev-stars {
    color: #f59e0b;
    font-size: 14px;
    margin-bottom: 8px;
  }
  .rev-text {
    font-size: 13px;
    line-height: 1.6;
    color: var(--text-main);
    margin-bottom: 12px;
  }
  .rev-author {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .rev-avatar {
    width: 36px;
    height: 36px;
    border-radius: 50%;
    background: var(--accent);
    color: #fff;
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 800;
    font-size: 13px;
  }
  .rev-info h5 {
    font-size: 13.5px;
    font-weight: 700;
    color: var(--text-main);
  }
  .rev-info span {
    font-size: 11px;
    color: var(--success);
    font-weight: 600;
  }

  /* FAQ Accordion */
  .faq-section {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    padding: 30px;
    box-shadow: var(--shadow-sm);
    margin-bottom: 24px;
  }
  .faq-list {
    display: flex;
    flex-direction: column;
    gap: 10px;
    margin-top: 18px;
  }
  .faq-item {
    background: var(--card-inner);
    border: 1px solid var(--border);
    border-radius: 12px;
    overflow: hidden;
  }
  .faq-question {
    padding: 16px 20px;
    font-size: 14.5px;
    font-weight: 800;
    color: var(--text-main);
    cursor: pointer;
    display: flex;
    justify-content: space-between;
    align-items: center;
    transition: background-color 0.2s;
  }
  .faq-question:hover {
    background: var(--border);
  }
  .faq-answer {
    padding: 0 20px 16px;
    font-size: 13.5px;
    line-height: 1.7;
    color: var(--text-muted);
    display: none;
  }
  .faq-item.open .faq-answer {
    display: block;
  }
  .faq-item.open .faq-arrow {
    transform: rotate(180deg);
  }
  .faq-arrow {
    transition: transform 0.2s;
  }

  /* Footer */
  .footer {
    background: var(--card);
    border-top: 1px solid var(--border);
    padding: 40px 24px 24px;
    margin-top: 40px;
  }
  .footer-inner {
    max-width: 1240px;
    margin: 0 auto;
    display: grid;
    grid-template-columns: 2fr 1fr 1fr;
    gap: 30px;
    margin-bottom: 30px;
  }
  @media (max-width: 768px) {
    .footer-inner { grid-template-columns: 1fr; }
  }
  .footer-brand p {
    font-size: 13.5px;
    color: var(--text-muted);
    line-height: 1.7;
    margin-top: 12px;
    max-width: 440px;
  }
  .footer-col h4 {
    font-size: 15px;
    font-weight: 800;
    color: var(--text-main);
    margin-bottom: 14px;
  }
  .footer-col ul {
    list-style: none;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .footer-col ul li a {
    font-size: 13.5px;
    color: var(--text-muted);
    text-decoration: none;
    transition: color 0.2s;
  }
  .footer-col ul li a:hover {
    color: var(--accent);
  }
  .pay-badges {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-top: 12px;
  }
  .pay-badge {
    background: var(--card-inner);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 700;
    color: var(--text-main);
  }
  .footer-bottom {
    max-width: 1240px;
    margin: 0 auto;
    border-top: 1px solid var(--border);
    padding-top: 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 12px;
    font-size: 12.5px;
    color: var(--text-muted);
  }

  /* Cart Drawer */
  .cart-drawer-overlay {
    position: fixed;
    inset: 0;
    background: rgba(10, 15, 29, 0.65);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    display: none;
    z-index: 1000;
    justify-content: flex-end;
  }
  .cart-drawer-overlay.open { display: flex; }
  .cart-drawer {
    background: var(--card);
    width: 100%;
    max-width: 440px;
    height: 100%;
    padding: 24px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: -10px 0 40px rgba(0,0,0,0.25);
    animation: slideInRight 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  }
  .cart-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 1px solid var(--border);
    padding-bottom: 14px;
    margin-bottom: 16px;
  }
  .cart-items-wrap {
    flex: 1;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding-right: 4px;
  }
  .cart-item {
    background: var(--card-inner);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 12px;
    display: flex;
    gap: 12px;
    align-items: center;
  }
  .cart-item-img {
    width: 48px;
    height: 48px;
    border-radius: 10px;
    object-fit: contain;
    background: #fff;
    padding: 4px;
    border: 1px solid var(--border);
  }
  .cart-item-details {
    flex: 1;
  }
  .cart-item-title {
    font-size: 13.5px;
    font-weight: 800;
    color: var(--text-main);
    line-height: 1.3;
  }
  .cart-item-price {
    font-size: 13px;
    font-weight: 800;
    color: var(--accent);
    margin-top: 4px;
  }
  .cart-qty-ctrl {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .cart-qty-btn {
    width: 26px;
    height: 26px;
    border-radius: 6px;
    background: var(--card);
    border: 1px solid var(--border);
    color: var(--text-main);
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    font-size: 13px;
    font-weight: 800;
  }
  .cart-footer {
    border-top: 1px solid var(--border);
    padding-top: 16px;
    margin-top: 16px;
  }
  .coupon-box {
    display: flex;
    gap: 8px;
    margin-bottom: 14px;
  }
  .coupon-input {
    flex: 1;
    padding: 9px 12px;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: var(--card-inner);
    color: var(--text-main);
    font-size: 13px;
    text-transform: uppercase;
  }
  .cart-total-row {
    display: flex;
    justify-content: space-between;
    font-size: 14px;
    margin-bottom: 8px;
    color: var(--text-muted);
  }
  .cart-grand-total {
    font-size: 18px;
    font-weight: 900;
    color: var(--text-main);
    display: flex;
    justify-content: space-between;
    margin-top: 10px;
    padding-top: 10px;
    border-top: 1px dashed var(--border);
  }

  /* Modals */
  .modal-overlay {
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
  }
  .modal-overlay.open { display: flex; }
  .modal-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 24px;
    max-width: 560px;
    width: 100%;
    padding: 26px;
    box-shadow: 0 25px 60px rgba(0,0,0,0.3);
    position: relative;
    max-height: 90vh;
    overflow-y: auto;
    animation: fadeInUp 0.3s ease both;
  }

  /* Floating Cart Button */
  .float-cart-btn {
    position: fixed;
    bottom: 24px;
    left: 24px;
    z-index: 40;
    background: linear-gradient(135deg, var(--accent), var(--sky));
    color: #fff;
    width: 58px;
    height: 58px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 10px 28px rgba(2, 132, 199, 0.45);
    cursor: pointer;
    border: none;
    font-size: 24px;
    transition: transform 0.2s;
  }
  .float-cart-btn:hover { transform: scale(1.08); }
  .float-badge {
    position: absolute;
    top: -4px;
    right: -4px;
    background: #ef4444;
    color: #fff;
    font-size: 11px;
    font-weight: 800;
    padding: 2px 7px;
    border-radius: 999px;
    box-shadow: 0 2px 6px rgba(0,0,0,0.3);
  }

  /* Toast Notification */
  .toast {
    position: fixed;
    bottom: 30px;
    right: 30px;
    background: rgba(15, 23, 42, 0.92);
    backdrop-filter: blur(8px);
    color: #fff;
    padding: 12px 20px;
    border-radius: 12px;
    font-size: 13.5px;
    font-weight: 700;
    box-shadow: 0 10px 30px rgba(0,0,0,0.3);
    z-index: 2000;
    display: flex;
    align-items: center;
    gap: 10px;
    border: 1px solid rgba(255, 255, 255, 0.15);
    transform: translateY(100px);
    opacity: 0;
    transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  }
  .toast.show {
    transform: translateY(0);
    opacity: 1;
  }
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
    <button class="btn btn-outline" onclick="openWalletModal()">💳 محفظتي</button>
    <button class="btn btn-cart" onclick="openCartDrawer()">
      🛒 السلة <span class="cart-badge" id="cartCountBadge">0</span>
    </button>
    <a class="btn btn-support" href="https://t.me/emadabdelhailm" target="_blank">🎧 الدعم الفني</a>
    <a class="btn" id="mainBotLink" href="https://t.me/TheSmartServices_bot" target="_blank">🤖 فتح البوت</a>
    <a class="btn btn-admin" href="./admin.html">👑 لوحة التحكم</a>
  </div>
</nav>

<div class="container">
  <!-- Hero Section -->
  <div class="hero">
    <div>
      <span class="hero-tag">⚡ المنصة الرقمية الأولى للاشتراكات والخدمات الأصلية 100%</span>
      <h2>منصة SmartServices الرقمية الذكية</h2>
      <p>اشترك بضغطة زر واحدة في شات جي بي تي، كانفا، فيجما، كاب كات، كورسيراد، في بي إن وأدوات المطورين بأقل الأسعار الرسمية. متصل لحظياً ببوت التيليجرام بتسليم فوري وضمان كامل طوال مدة اشتراكك.</p>
      <div class="hero-btns">
        <button class="btn" onclick="scrollToCatalog()">🛒 تصفح العروض الحصرية</button>
        <button class="btn btn-cart" onclick="openCartDrawer()">🛍️ سلة المشتريات</button>
        <button class="btn btn-outline" onclick="openWalletModal()">💳 فحص رصيد المحفظة</button>
        <a class="btn btn-support" href="https://t.me/emadabdelhailm" target="_blank">💬 تواصل مع الدعم (عماد)</a>
      </div>
    </div>
    <div>
      <img src="./banner.jpg" class="hero-img" alt="SmartServices Banner" onerror="this.src='https://images.unsplash.com/photo-1550751827-4bd374c3f58b?w=600&auto=format&fit=crop&q=80'">
    </div>
  </div>

  <!-- Trust Metrics Bar -->
  <div class="metrics-bar">
    <div class="metric-card">
      <div class="metric-icon">⚡</div>
      <div class="metric-info">
        <h4>تسليم آلي فوري</h4>
        <p>استلم بيانات حسابك فور إتمام الطلب</p>
      </div>
    </div>
    <div class="metric-card">
      <div class="metric-icon">🛡️</div>
      <div class="metric-info">
        <h4>ضمان استبدال حقيقي</h4>
        <p>ضمان كامل طوال فترة الاشتراك المحددة</p>
      </div>
    </div>
    <div class="metric-card">
      <div class="metric-icon">💳</div>
      <div class="metric-info">
        <h4>وسائل دفع محلية وعالمية</h4>
        <p>فودافون كاش، إنستاباي، بايننس، باي بال</p>
      </div>
    </div>
    <div class="metric-card">
      <div class="metric-icon">🎧</div>
      <div class="metric-info">
        <h4>دعم فني واستشارات</h4>
        <p>متابعة واستجابة سريعة عبر تيليجرام</p>
      </div>
    </div>
  </div>

  <!-- Search & Action Bar -->
  <div id="catalogSection" class="card-bar" style="background:transparent; border:none; box-shadow:none; padding:0;">
    <input id="srvSearchInput" class="search-input" placeholder="🔍 ابحث عن خدمة (ChatGPT, Canva, Capcut, VPN, Cursor, Figma...)" oninput="renderServices()">
    <button class="btn btn-outline" onclick="fetchStoreData()">🔄 مزامنة الأسعار الحية</button>
  </div>

  <!-- Category Filter Pills -->
  <div class="cats-row" id="categoryContainer"></div>

  <!-- Product Cards Grid -->
  <div class="grid" id="servicesGrid"></div>

  <!-- Why Choose Us Section -->
  <div class="why-section">
    <h3 style="font-size:22px; font-weight:900; color:var(--text-main); margin-bottom:6px;">🌟 لماذا تختار SmartServices؟</h3>
    <p style="font-size:14px; color:var(--text-muted);">نقدم أعلى معايير الجودة والأمان للاشتراكات الرقمية في الشرق الأوسط.</p>
    <div class="why-grid">
      <div class="why-card">
        <div class="why-icon">⚡</div>
        <h4>تسليم فوري عبر البوت</h4>
        <p>جميع طلبات الشراء من الموقع مربوطة مباشرة بالسيرفر، ليتم تسليمك تفاصيل الحساب والتفعيل فوراً دون انتظار.</p>
      </div>
      <div class="why-card">
        <div class="why-icon">🛡️</div>
        <h4>حسابات رسمية 100%</h4>
        <p>حسابات أصلية مفعلة بريدياً وباشتراكات قانونية غير معرضة للإغلاق العشوائي مع ضمان استبدال فوري.</p>
      </div>
      <div class="why-card">
        <div class="why-icon">💰</div>
        <h4>أفضل الأسعار التنافسية</h4>
        <p>نوفر باقات الاشتراك بأسعار الجملة المباشرة لتوفير أكثر من 70% مقارنة بالشراء الفردي من المواقع الرسمية.</p>
      </div>
      <div class="why-card">
        <div class="why-icon">🤝</div>
        <h4>دعم فني متواصل 24/7</h4>
        <p>فريقنا التقني جاهز دائماً لمساعدتك في التفعيل وحل أي استفسار على تيليجرام مباشرة.</p>
      </div>
    </div>
  </div>

  <!-- News Section -->
  <div class="news-section">
    <h3 style="font-size:20px; font-weight:900; color:var(--text-main); margin-bottom:4px;">📰 أحدث أخبار ومستجدات التقنية والذكاء الاصطناعي</h3>
    <p style="font-size:13.5px; color:var(--text-muted);">متابعة حية لأسعار الاشتراكات العالمية وأحدث إطلاقات البرمجيات.</p>
    <div class="news-grid" id="newsGrid"></div>
  </div>

  <!-- Customer Reviews Section -->
  <div class="reviews-section">
    <h3 style="font-size:22px; font-weight:900; color:var(--text-main); margin-bottom:6px;">💬 آراء وتجارب عملائنا</h3>
    <p style="font-size:14px; color:var(--text-muted);">أكثر من 1,500 عميل يثقون في خدماتنا الرقمية يومياً.</p>
    <div class="reviews-grid">
      <div class="rev-card">
        <div class="rev-stars">★★★★★</div>
        <div class="rev-text">"اشتراك ChatGPT Plus شغال بأعلى سرعة من أول دقيقة، وتسليم فوري عبر البوت بدون أي تعقيد. شكراً لعماد على الدعم الممتاز."</div>
        <div class="rev-author">
          <div class="rev-avatar">أ.م</div>
          <div class="rev-info">
            <h5>أحمد محمود</h5>
            <span>✓ مشتري موثق</span>
          </div>
        </div>
      </div>
      <div class="rev-card">
        <div class="rev-stars">★★★★★</div>
        <div class="rev-text">"أفضل سعر لاشتراك CapCut Pro مع ضمان 6 شهور حقيقي. كل المميزات مفتوحة والريندر 4K سريع جداً."</div>
        <div class="rev-author">
          <div class="rev-avatar">ك.س</div>
          <div class="rev-info">
            <h5>كريم سمير</h5>
            <span>✓ مشتري موثق</span>
          </div>
        </div>
      </div>
      <div class="rev-card">
        <div class="rev-stars">★★★★★</div>
        <div class="rev-text">"خدمة سريعة في تفعيل حسابات Figma Edu و Coursera. الدفع بفودافون كاش سهل ومباشر."</div>
        <div class="rev-author">
          <div class="rev-avatar">س.ع</div>
          <div class="rev-info">
            <h5>سارة عبد الله</h5>
            <span>✓ مشتري موثق</span>
          </div>
        </div>
      </div>
      <div class="rev-card">
        <div class="rev-stars">★★★★★</div>
        <div class="rev-text">"شراء ExpressVPN و Surfshark بأفضل سعر، والسيرفرات كلها شغالة بدون تقطيع. منصة محترفة جداً."</div>
        <div class="rev-author">
          <div class="rev-avatar">م.ط</div>
          <div class="rev-info">
            <h5>محمود طارق</h5>
            <span>✓ مشتري موثق</span>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- FAQ Accordion Section -->
  <div class="faq-section">
    <h3 style="font-size:22px; font-weight:900; color:var(--text-main); margin-bottom:6px;">❓ الأسئلة الشائعة (FAQ)</h3>
    <p style="font-size:14px; color:var(--text-muted);">كل ما تود معرفته حول كيفية الشراء والتسليم والضمان.</p>
    <div class="faq-list">
      <div class="faq-item">
        <div class="faq-question" onclick="toggleFaq(this)">
          <span>كيف استلم الحساب بعد إتمام عملية الشراء؟</span>
          <span class="faq-arrow">▼</span>
        </div>
        <div class="faq-answer">
          بمجرد إتمام الدفع سواء عبر رصيد محفظتك أو بوابات الدفع، يتم إرسال بيانات الدخول (البريد الإلكتروني وكلمة المرور أو رابط الدعوة المباشر) إلى حسابك في تيليجرام فوراً.
        </div>
      </div>
      <div class="faq-item">
        <div class="faq-question" onclick="toggleFaq(this)">
          <span>ما هي شروط وسياسة الضمان في SmartServices؟</span>
          <span class="faq-arrow">▼</span>
        </div>
        <div class="faq-answer">
          نقدم ضمان استبدال كامل طوال مدة الاشتراك المذكورة على بطاقة الخدمة. في حال واجهت أي توقف، يتم فحص الحساب واستبداله فوراً عبر التواصل مع الدعم الفني @emadabdelhailm.
        </div>
      </div>
      <div class="faq-item">
        <div class="faq-question" onclick="toggleFaq(this)">
          <span>كيف يمكنني شحن رصيد محفظتي في البوت؟</span>
          <span class="faq-arrow">▼</span>
        </div>
        <div class="faq-answer">
          يمكنك شحن رصيد المحفظة عبر فتح البوت واختيار "شحن الرصيد"، أو إتمام الشراء مباشرة من الموقع عبر فودافون كاش، إنستاباي، بايننس باي، أو باي بال.
        </div>
      </div>
      <div class="faq-item">
        <div class="faq-question" onclick="toggleFaq(this)">
          <span>ما هي طرق الدفع المتاحة داخل مصر وخارجها؟</span>
          <span class="faq-arrow">▼</span>
        </div>
        <div class="faq-answer">
          داخل مصر: فودافون كاش وإنستاباي (01028835231).<br>
          خارج مصر ودولياً: بايننس باي Binance Pay (477822899) وباي بال PayPal (ea798794@gmail.com).
        </div>
      </div>
      <div class="faq-item">
        <div class="faq-question" onclick="toggleFaq(this)">
          <span>هل يمكنني إضافة أكثر من خدمة إلى سلة واحدة والدفع مرة واحدة؟</span>
          <span class="faq-arrow">▼</span>
        </div>
        <div class="faq-answer">
          نعم! تتيح لك سلة المشتريات إضافة أي عدد من الخدمات وتعديل الكميات واستخدام كوبونات الخصم ثم الدفع بضغطة زر واحدة.
        </div>
      </div>
      <div class="faq-item">
        <div class="faq-question" onclick="toggleFaq(this)">
          <span>كيف أتواصل مع الدعم الفني إذا واجهت مشكلة؟</span>
          <span class="faq-arrow">▼</span>
        </div>
        <div class="faq-answer">
          يمكنك التواصل مباشرة مع المهندس عماد عبر تيليجرام: <a href="https://t.me/emadabdelhailm" target="_blank" style="color:var(--accent); font-weight:700;">@emadabdelhailm</a> على مدار الساعة.
        </div>
      </div>
    </div>
  </div>
</div>

<!-- Floating Cart Button -->
<button class="float-cart-btn" onclick="openCartDrawer()" title="سلة المشتريات">
  🛒
  <span class="float-badge" id="floatCartBadge">0</span>
</button>

<!-- Shopping Cart Drawer -->
<div class="cart-drawer-overlay" id="cartDrawerOverlay" onclick="closeCartDrawer(event)">
  <div class="cart-drawer" onclick="event.stopPropagation()">
    <div>
      <div class="cart-header">
        <h3 style="font-size:18px; font-weight:900; color:var(--text-main); display:flex; align-items:center; gap:8px;">
          🛒 سلة المشتريات (<span id="cartDrawerCount">0</span>)
        </h3>
        <button class="btn btn-outline" style="padding:4px 10px;" onclick="closeCartDrawer()">✕</button>
      </div>

      <div class="cart-items-wrap" id="cartItemsContainer">
        <!-- Rendered by JS -->
      </div>
    </div>

    <div class="cart-footer">
      <div class="coupon-box">
        <input class="coupon-input" id="couponCodeInput" placeholder="كود الخصم (مثال: SMART10)">
        <button class="btn btn-outline" onclick="applyCoupon()">تطبيق</button>
      </div>
      <div id="couponStatusTxt" style="font-size:12px; margin-bottom:8px;"></div>

      <div class="cart-total-row">
        <span>مجموع الخدمات:</span>
        <span id="cartSubtotalTxt">0 EGP</span>
      </div>
      <div class="cart-total-row" id="cartDiscountRow" style="display:none; color:var(--success);">
        <span>الخصم المطبق:</span>
        <span id="cartDiscountTxt">-0 EGP</span>
      </div>
      <div class="cart-grand-total">
        <span>الإجمالي النهائي:</span>
        <span id="cartGrandTotalTxt" style="color:var(--accent);">0 EGP</span>
      </div>

      <div style="display:flex; flex-direction:column; gap:8px; margin-top:14px;">
        <button class="btn btn-cart" style="padding:12px; font-size:15px;" onclick="openCheckoutModal()">
          💳 متابعة الدفع وإتمام الطلب
        </button>
        <button class="btn btn-outline" style="padding:8px;" onclick="clearCart()">
          🗑️ تفريغ السلة
        </button>
      </div>
    </div>
  </div>
</div>

<!-- Checkout Modal -->
<div class="modal-overlay" id="checkoutModalOverlay">
  <div class="modal-card">
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:16px;">
      <h3 style="margin:0; font-size:19px; color:var(--text-main);">💳 إتمام الطلب والدفع</h3>
      <button class="btn btn-outline" style="padding:4px 10px;" onclick="closeCheckoutModal()">✕</button>
    </div>

    <div style="background:var(--card-inner); border:1px solid var(--border); border-radius:14px; padding:14px; margin-bottom:16px;">
      <div style="font-size:13px; color:var(--text-muted); margin-bottom:4px;">ملخص الطلب:</div>
      <div id="checkoutSummaryItems" style="font-size:13.5px; font-weight:700; color:var(--text-main); margin-bottom:6px;"></div>
      <div style="font-size:16px; font-weight:900; color:var(--accent);" id="checkoutTotalTxt">الإجمالي: 0 EGP</div>
    </div>

    <div style="margin-bottom:16px;">
      <label style="font-size:13.5px; font-weight:800; color:var(--text-main); display:block; margin-bottom:8px;">اختر طريقة الدفع المناسبة:</label>
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
        <button class="btn btn-outline pay-opt-btn active" id="payOptWallet" onclick="selectPayMethod('wallet')">⚡ محفظة التيليجرام</button>
        <button class="btn btn-outline pay-opt-btn" id="payOptVodafone" onclick="selectPayMethod('vodafone')">📱 فودافون كاش</button>
        <button class="btn btn-outline pay-opt-btn" id="payOptInstapay" onclick="selectPayMethod('instapay')">🏦 إنستاباي</button>
        <button class="btn btn-outline pay-opt-btn" id="payOptBinance" onclick="selectPayMethod('binance')">🟡 بايننس باي</button>
      </div>
    </div>

    <!-- Wallet Method Form -->
    <div id="methodWalletForm" style="display:block;">
      <p style="font-size:13px; color:var(--text-muted); line-height:1.6; margin-bottom:10px;">
        يتم خصم المبلغ مباشرة وبشكل آمن من رصيد محفظتك المربوطة بحساب التيليجرام، وتصلك بيانات الخدمة فوراً على البوت.
      </p>
      <input id="checkoutTelegramId" class="search-input" style="width:100%; margin-bottom:10px;" placeholder="أدخل الآيدي الرقمي (Telegram ID)">
    </div>

    <!-- External Gateway Form -->
    <div id="methodGatewayForm" style="display:none;">
      <div id="gatewayInstructions" style="background:var(--card-inner); border:1px solid var(--border); border-radius:12px; padding:12px; margin-bottom:12px; font-size:13px; line-height:1.6;">
        <!-- Filled by JS -->
      </div>
      <input id="checkoutCustomerName" class="search-input" style="width:100%; margin-bottom:8px;" placeholder="اسمك الكريم">
      <input id="checkoutCustomerContact" class="search-input" style="width:100%; margin-bottom:8px;" placeholder="معرف تيليجرام أو رقم هاتفك للتواصل">
      <input id="checkoutTxNotes" class="search-input" style="width:100%; margin-bottom:10px;" placeholder="رقم العملية / المحفظة المحول منها">
    </div>

    <div id="checkoutStatusTxt" style="font-size:13px; margin-bottom:12px;"></div>

    <button class="btn" style="width:100%; padding:12px; font-size:15px;" id="submitOrderBtn" onclick="submitCheckoutOrder()">
      🚀 تأكيد الطلب والدفع الآن
    </button>
  </div>
</div>

<!-- Wallet Lookup Modal -->
<div class="modal-overlay" id="walletModalOverlay">
  <div class="modal-card">
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:16px;">
      <h3 style="margin:0; font-size:19px; color:var(--text-main);">💳 محفظتي وحسابي في البوت</h3>
      <button class="btn btn-outline" style="padding:4px 10px;" onclick="closeWalletModal()">✕</button>
    </div>
    <p style="font-size:13.5px; color:var(--text-muted); line-height:1.6; margin-bottom:14px;">
      أدخل معرف حسابك الرقمي في تيليجرام (Telegram ID) للاستعلام عن رصيدك الحالي، وسجل طلباتك، ورابط دعوتك.
    </p>
    <div style="display:flex; gap:8px; margin-bottom:14px;">
      <input id="modalUserTelegramId" class="search-input" placeholder="مثال: 1941469722">
      <button class="btn" onclick="checkModalWallet()">استعلام</button>
    </div>
    <div id="modalWalletResult" style="background:var(--card-inner); border:1px solid var(--border); border-radius:14px; padding:16px; font-size:13.5px; min-height:80px; display:flex; align-items:center; justify-content:center; color:var(--text-muted);">
      أدخل الآيدي واضغط استعلام لعرض التفاصيل
    </div>
  </div>
</div>

<!-- Product Details Modal -->
<div class="modal-overlay" id="srvModalOverlay">
  <div class="modal-card" id="srvModalContent">
    <!-- Populated by JS -->
  </div>
</div>

<!-- Modern Footer -->
<footer class="footer">
  <div class="footer-inner">
    <div class="footer-brand">
      <div style="display:flex; align-items:center; gap:10px;">
        <img src="./brand_logo.svg" style="width:38px; height:38px;" alt="Logo">
        <h3 style="font-size:19px; font-weight:900; color:var(--text-main);">SmartServices PRO</h3>
      </div>
      <p>
        المنصة الرقمية المتكاملة للاشتراكات والخدمات الأصلية 100%. نظام تسليم آلي فوري مربوط ببوت التيليجرام الرسمي مع ضمان شامل ودعم فني مخصص.
      </p>
      <div class="pay-badges">
        <span class="pay-badge">📱 فودافون كاش</span>
        <span class="pay-badge">🏦 إنستاباي</span>
        <span class="pay-badge">🟡 بايننس باي</span>
        <span class="pay-badge">🅿️ باي بال</span>
      </div>
    </div>
    <div class="footer-col">
      <h4>روابط سريعة</h4>
      <ul>
        <li><a href="#" onclick="scrollToCatalog()">🛍️ تصفح كافة الخدمات</a></li>
        <li><a href="#" onclick="openCartDrawer()">🛒 سلة المشتريات</a></li>
        <li><a href="#" onclick="openWalletModal()">💳 فحص رصيد المحفظة</a></li>
        <li><a href="https://t.me/TheSmartServices_bot" target="_blank">🤖 فتح بوت التيليجرام</a></li>
        <li><a href="./admin.html">👑 لوحة تحكم الإدارة</a></li>
      </ul>
    </div>
    <div class="footer-col">
      <h4>الدعم والمساعدة</h4>
      <ul>
        <li><a href="https://t.me/emadabdelhailm" target="_blank">💬 المطور والدعم (عماد)</a></li>
        <li><a href="https://t.me/TheSmartServices_bot" target="_blank">⚡ تفعيل الاشتراكات</a></li>
        <li><a href="https://t.me/gaminipro" target="_blank">📢 قناة التحديثات الحصرية</a></li>
        <li><a href="https://shorturl.at/Yu2ZX" target="_blank">🌐 بوابة التسجيل والمؤسسات</a></li>
      </ul>
    </div>
  </div>
  <div class="footer-bottom">
    <div>© 2026 SmartServices PRO. جميع الحقوق محفوظة. تم التطوير بأعلى معايير الأمان والسرعة.</div>
    <div style="display:flex; gap:12px;">
      <a href="https://t.me/TheSmartServices_bot" target="_blank" style="color:var(--accent); text-decoration:none;">@TheSmartServices_bot</a>
      <span>•</span>
      <a href="https://t.me/emadabdelhailm" target="_blank" style="color:var(--success); text-decoration:none;">@emadabdelhailm</a>
    </div>
  </div>
</footer>

<!-- Toast Container -->
<div class="toast" id="toastBox">
  <span id="toastIcon">✨</span>
  <span id="toastMessage">تم تنفيذ العملية بنجاح</span>
</div>

<script>
const DEFAULT_CATALOG = __PRODUCTS_JS__;
const DEFAULT_NEWS = __NEWS_JS__;

// Apply custom prices from localStorage cache
const localPrices = JSON.parse(localStorage.getItem('ss_custom_prices') || '{}');
DEFAULT_CATALOG.forEach(p => {
  if (localPrices[p.id]) {
    p.price_egp = parseFloat(localPrices[p.id]);
    p.price_usd = parseFloat((p.price_egp / 50.8).toFixed(2));
  }
});

let STORE = {
  store_name: "SmartServices",
  bot_username: "TheSmartServices_bot",
  usd_egp: 50.8,
  services: DEFAULT_CATALOG,
  news: DEFAULT_NEWS
};

let CURRENT_CAT = 'ALL';
let CURRENCY = 'EGP';
let APPLIED_COUPON = null;
let SELECTED_PAY_METHOD = 'wallet';

// Shopping Cart state
let CART = JSON.parse(localStorage.getItem('ss_cart') || '[]');

function showToast(msg, icon = '🛒') {
  const t = document.getElementById('toastBox');
  document.getElementById('toastIcon').textContent = icon;
  document.getElementById('toastMessage').textContent = msg;
  t.classList.add('show');
  setTimeout(() => t.classList.remove('show'), 3000);
}

function updateCartBadges() {
  const count = CART.reduce((sum, item) => sum + (item.quantity || 1), 0);
  document.getElementById('cartCountBadge').textContent = count;
  document.getElementById('floatCartBadge').textContent = count;
  document.getElementById('cartDrawerCount').textContent = count;
}

function saveCart() {
  localStorage.setItem('ss_cart', JSON.stringify(CART));
  updateCartBadges();
  SmartSync.broadcast('CART_UPDATED', { count: CART.length });
}

function addToCart(id, e) {
  if (e) e.stopPropagation();
  const s = STORE.services.find(x => String(x.id) === String(id));
  if (!s) return;
  const existing = CART.find(x => String(x.id) === String(id));
  if (existing) {
    existing.quantity = (existing.quantity || 1) + 1;
  } else {
    CART.push({
      id: String(s.id),
      name: s.name,
      price: s.price_egp,
      price_usd: s.price_usd,
      banner_img: s.banner_img,
      logo_url: s.logo_url,
      quantity: 1
    });
  }
  saveCart();
  showToast(`تمت إضافة "${s.name}" إلى السلة بنجاح!`, '🛒');
}

function removeFromCart(id) {
  CART = CART.filter(x => String(x.id) !== String(id));
  saveCart();
  renderCartDrawer();
}

function updateCartQty(id, delta) {
  const it = CART.find(x => String(x.id) === String(id));
  if (!it) return;
  it.quantity = (it.quantity || 1) + delta;
  if (it.quantity <= 0) {
    removeFromCart(id);
    return;
  }
  saveCart();
  renderCartDrawer();
}

function clearCart() {
  CART = [];
  APPLIED_COUPON = null;
  saveCart();
  renderCartDrawer();
}

function openCartDrawer() {
  renderCartDrawer();
  document.getElementById('cartDrawerOverlay').classList.add('open');
}

function closeCartDrawer(e) {
  if (e && e.target !== document.getElementById('cartDrawerOverlay')) return;
  document.getElementById('cartDrawerOverlay').classList.remove('open');
}

function renderCartDrawer() {
  const container = document.getElementById('cartItemsContainer');
  if (!CART.length) {
    container.innerHTML = `
      <div style="text-align:center; padding:40px 20px; color:var(--text-muted);">
        <div style="font-size:48px; margin-bottom:12px;">🛒</div>
        <h4>سلة المشتريات فارغة</h4>
        <p style="font-size:13px; margin-top:4px;">تصفح الخدمات واختر ما يناسبك بضغطة زر واحدة.</p>
      </div>
    `;
    document.getElementById('cartSubtotalTxt').textContent = '0 EGP';
    document.getElementById('cartGrandTotalTxt').textContent = '0 EGP';
    document.getElementById('cartDiscountRow').style.display = 'none';
    return;
  }

  container.innerHTML = CART.map(item => `
    <div class="cart-item">
      <img class="cart-item-img" src="${item.logo_url || './brand_logo.svg'}" onerror="this.src='./brand_logo.svg'" alt="">
      <div class="cart-item-details">
        <div class="cart-item-title">${item.name}</div>
        <div class="cart-item-price">${item.price} EGP (x${item.quantity})</div>
      </div>
      <div class="cart-qty-ctrl">
        <button class="cart-qty-btn" onclick="updateCartQty('${item.id}', -1)">-</button>
        <span style="font-size:13px; font-weight:800; min-width:16px; text-align:center;">${item.quantity}</span>
        <button class="cart-qty-btn" onclick="updateCartQty('${item.id}', 1)">+</button>
        <button class="cart-qty-btn" style="color:#ef4444; margin-right:4px;" onclick="removeFromCart('${item.id}')">🗑️</button>
      </div>
    </div>
  `).join('');

  const subtotal = CART.reduce((sum, it) => sum + (it.price * (it.quantity || 1)), 0);
  let discount = 0;
  if (APPLIED_COUPON) {
    discount = APPLIED_COUPON.discount || 0;
  }
  const total = Math.max(0, subtotal - discount);

  document.getElementById('cartSubtotalTxt').textContent = `${subtotal.toFixed(2)} EGP`;
  if (discount > 0) {
    document.getElementById('cartDiscountRow').style.display = 'flex';
    document.getElementById('cartDiscountTxt').textContent = `-${discount.toFixed(2)} EGP (${APPLIED_COUPON.code})`;
  } else {
    document.getElementById('cartDiscountRow').style.display = 'none';
  }
  
  const totalUsd = (total / STORE.usd_egp).toFixed(2);
  document.getElementById('cartGrandTotalTxt').textContent = `${total.toFixed(2)} EGP ($${totalUsd})`;
}

async function applyCoupon() {
  const code = (document.getElementById('couponCodeInput').value || '').trim().toUpperCase();
  const statusEl = document.getElementById('couponStatusTxt');
  if (!code) {
    statusEl.innerHTML = '<span style="color:#ef4444;">يرجى كتابة كود الخصم</span>';
    return;
  }
  const subtotal = CART.reduce((sum, it) => sum + (it.price * (it.quantity || 1)), 0);
  statusEl.innerHTML = '<span style="color:var(--accent);">⏳ جاري التحقق...</span>';
  try {
    const res = await SmartSync.fetchApi('/api/public/coupon', {
      method: 'POST',
      body: JSON.stringify({ code, amount: subtotal })
    });
    const data = await res.json();
    if (res.ok && data.valid) {
      APPLIED_COUPON = data;
      statusEl.innerHTML = `<span style="color:var(--success);">✓ ${data.message}</span>`;
      renderCartDrawer();
    } else {
      APPLIED_COUPON = null;
      statusEl.innerHTML = `<span style="color:#ef4444;">✕ ${data.message || 'كود غير صحيح'}</span>`;
      renderCartDrawer();
    }
  } catch(e) {
    // Local fallback
    if (code === 'SMART10' || code === 'SMART') {
      APPLIED_COUPON = { code, discount: subtotal * 0.10 };
      statusEl.innerHTML = '<span style="color:var(--success);">✓ تم تطبيق خصم 10% بنجاح!</span>';
    } else {
      statusEl.innerHTML = '<span style="color:#ef4444;">✕ كود غير صحيح أو منتهي</span>';
    }
    renderCartDrawer();
  }
}

function openCheckoutModal() {
  if (!CART.length) {
    alert('سلة المشتريات فارغة! يرجى إضافة خدمات أولاً.');
    return;
  }
  document.getElementById('cartDrawerOverlay').classList.remove('open');
  
  const subtotal = CART.reduce((sum, it) => sum + (it.price * (it.quantity || 1)), 0);
  const discount = APPLIED_COUPON ? (APPLIED_COUPON.discount || 0) : 0;
  const total = Math.max(0, subtotal - discount);
  const totalUsd = (total / STORE.usd_egp).toFixed(2);

  document.getElementById('checkoutSummaryItems').textContent = CART.map(x => `${x.name} (x${x.quantity})`).join(' • ');
  document.getElementById('checkoutTotalTxt').textContent = `الإجمالي المطلوب: ${total.toFixed(2)} EGP ($${totalUsd})`;
  
  // Pre-fill telegram ID if saved
  const savedUid = localStorage.getItem('ss_uid') || '';
  if (savedUid) {
    document.getElementById('checkoutTelegramId').value = savedUid;
  }

  selectPayMethod('wallet');
  document.getElementById('checkoutModalOverlay').classList.add('open');
}

function closeCheckoutModal() {
  document.getElementById('checkoutModalOverlay').classList.remove('open');
}

function selectPayMethod(method) {
  SELECTED_PAY_METHOD = method;
  document.querySelectorAll('.pay-opt-btn').forEach(b => b.classList.remove('active'));
  
  const btn = document.getElementById(`payOpt${method.charAt(0).toUpperCase() + method.slice(1)}`);
  if (btn) btn.classList.add('active');

  const walletForm = document.getElementById('methodWalletForm');
  const gwForm = document.getElementById('methodGatewayForm');
  const gwInstr = document.getElementById('gatewayInstructions');

  if (method === 'wallet') {
    walletForm.style.display = 'block';
    gwForm.style.display = 'none';
  } else {
    walletForm.style.display = 'none';
    gwForm.style.display = 'block';

    const subtotal = CART.reduce((sum, it) => sum + (it.price * (it.quantity || 1)), 0);
    const discount = APPLIED_COUPON ? (APPLIED_COUPON.discount || 0) : 0;
    const total = Math.max(0, subtotal - discount);

    if (method === 'vodafone') {
      gwInstr.innerHTML = `
        📱 <b>الدفع عبر فودافون كاش:</b><br>
        حول مبلغ <b>${total.toFixed(2)} EGP</b> إلى الرقم: <code style="background:var(--card); padding:2px 6px; border-radius:4px; font-weight:800; color:var(--accent);">01028835231</code>
        <button class="btn btn-outline" style="padding:2px 8px; font-size:11px; margin-right:6px;" onclick="navigator.clipboard.writeText('01028835231'); alert('تم نسخ الرقم!')">نسخ الرقم</button><br>
        ثم أدخل رقم هاتفك المحول منه ورقم العملية أدناه.
      `;
    } else if (method === 'instapay') {
      gwInstr.innerHTML = `
        🏦 <b>الدفع عبر إنستاباي (InstaPay):</b><br>
        حول مبلغ <b>${total.toFixed(2)} EGP</b> إلى رقم الهاتف: <code style="background:var(--card); padding:2px 6px; border-radius:4px; font-weight:800; color:var(--accent);">01028835231</code>
        <button class="btn btn-outline" style="padding:2px 8px; font-size:11px; margin-right:6px;" onclick="navigator.clipboard.writeText('01028835231'); alert('تم نسخ الرقم!')">نسخ الرقم</button><br>
        ثم أدخل اسم الحساب المحول منه ورقم العملية أدناه.
      `;
    } else if (method === 'binance') {
      const totalUsd = (total / STORE.usd_egp).toFixed(2);
      gwInstr.innerHTML = `
        🟡 <b>الدفع عبر بايننس باي (Binance Pay ID):</b><br>
        حول مبلغ <b>$${totalUsd} USDT</b> إلى Binance Pay ID: <code style="background:var(--card); padding:2px 6px; border-radius:4px; font-weight:800; color:var(--accent);">477822899</code>
        <button class="btn btn-outline" style="padding:2px 8px; font-size:11px; margin-right:6px;" onclick="navigator.clipboard.writeText('477822899'); alert('تم نسخ Binance Pay ID!')">نسخ الآيدي</button><br>
        ثم أدخل اسم حسابك في بايننس أدناه.
      `;
    }
  }
}

async function submitCheckoutOrder() {
  const statusEl = document.getElementById('checkoutStatusTxt');
  const btn = document.getElementById('submitOrderBtn');
  btn.disabled = true;
  statusEl.innerHTML = '<span style="color:var(--accent);">⏳ جاري معالجة وتأكيد الطلب...</span>';

  const subtotal = CART.reduce((sum, it) => sum + (it.price * (it.quantity || 1)), 0);
  const discount = APPLIED_COUPON ? (APPLIED_COUPON.discount || 0) : 0;
  const total = Math.max(0, subtotal - discount);
  const orderId = 'ORD-' + Math.floor(100000 + Math.random() * 900000);

  const payload = {
    order_id: orderId,
    payment_method: SELECTED_PAY_METHOD,
    items: CART,
    total_amount: total,
    coupon_code: APPLIED_COUPON ? APPLIED_COUPON.code : '',
    telegram_id: (document.getElementById('checkoutTelegramId').value || '').trim(),
    customer_name: (document.getElementById('checkoutCustomerName')?.value || '').trim(),
    customer_contact: (document.getElementById('checkoutCustomerContact')?.value || '').trim(),
    notes: (document.getElementById('checkoutTxNotes')?.value || '').trim()
  };

  // Save order locally in customer history
  const orderHistory = JSON.parse(localStorage.getItem('ss_orders') || '[]');
  orderHistory.unshift({
    id: orderId,
    date: new Date().toISOString(),
    items: CART,
    total: total,
    payment_method: SELECTED_PAY_METHOD,
    status: 'بانتظار التأكيد'
  });
  localStorage.setItem('ss_orders', JSON.stringify(orderHistory));

  // Prepare direct Telegram submission link
  const itemsSummary = CART.map(it => `• ${it.name} (×${it.quantity || 1}) — ${it.price} EGP`).join('%0A');
  const tgMsg = `🛍️ طلب شراء جديد من متجر SmartServices%0A%0A` +
    `📌 رقم الطلب: %23${orderId}%0A` +
    `💳 طريقة الدفع: ${SELECTED_PAY_METHOD}%0A` +
    `💵 الإجمالي المطلوب: ${total} EGP%0A` +
    `👤 حساب العميل: ${payload.telegram_id || payload.customer_contact || 'طلب عبر المتجر'}%0A%0A` +
    `📦 تفاصيل المنتجات:%0A${itemsSummary}%0A%0A` +
    `⚡ يرجى مراجعة الطلب وتأكيد الاستلام والتفعيل.`;
  const tgDirectUrl = `https://t.me/emadabdelhailm?text=${tgMsg}`;

  // Try API if online
  if (SmartSync.getApiUrl()) {
    try {
      await SmartSync.fetchApi('/api/public/checkout', {
        method: 'POST',
        body: JSON.stringify(payload)
      });
    } catch(e) {}
  }

  statusEl.innerHTML = `
    <div style="background:var(--card-inner); border:1px solid #a7f3d0; border-radius:12px; padding:14px; text-align:center; margin-top:8px;">
      <div style="color:var(--success); font-weight:800; font-size:16px; margin-bottom:4px;">🎉 تم إنشاء طلبك بنجاح!</div>
      <div style="font-size:13px; color:var(--text-muted); margin-bottom:12px;">رقم الطلب: <b style="color:var(--accent);">${orderId}</b></div>
      <a class="btn" href="${tgDirectUrl}" target="_blank" style="display:block; text-decoration:none; padding:11px; font-size:14px; background:#0284c7; color:#fff; border-radius:10px; margin-bottom:8px; font-weight:bold;">
        📲 إرسال الطلب للأدمن عبر تيليجرام بنقرة واحدة
      </a>
      <p style="font-size:12px; color:var(--text-muted); margin:0;">سيتم تسليم الحساب والتفعيل فور تأكيد التحويل مع الدعم الفني.</p>
    </div>
  `;
  clearCart();
}

// Wallet modal handlers
function openWalletModal() {
  const saved = localStorage.getItem('ss_uid') || '';
  if (saved) document.getElementById('modalUserTelegramId').value = saved;
  document.getElementById('walletModalOverlay').classList.add('open');
}
function closeWalletModal() {
  document.getElementById('walletModalOverlay').classList.remove('open');
}
async function checkModalWallet() {
  const uid = (document.getElementById('modalUserTelegramId').value || '').trim();
  const resEl = document.getElementById('modalWalletResult');
  if (!uid) return;
  localStorage.setItem('ss_uid', uid);
  resEl.innerHTML = '⏳ جاري جلب التفاصيل من السيرفر...';
  try {
    const res = await SmartSync.fetchApi(`/api/public/user/${encodeURIComponent(uid)}`);
    const data = await res.json();
    if (!data.found) {
      resEl.innerHTML = '⚠️ لم يتم العثور على هذا الآيدي في قاعدة بيانات البوت. يرجى فتح البوت والضغط على /start لتفعيل حسابك.';
      return;
    }
    resEl.innerHTML = `
      <div style="width:100%;">
        <div style="display:flex; justify-content:space-between; margin-bottom:8px;">
          <span>رصيد المحفظة:</span>
          <span style="font-weight:900; color:var(--accent); font-size:18px;">${data.balance_egp} EGP ($${data.balance_usd})</span>
        </div>
        <div style="display:flex; justify-content:space-between; margin-bottom:8px; font-size:13px;">
          <span>عدد الطلبات المكتملة:</span>
          <b>${data.orders_count} طلب</b>
        </div>
        <div style="display:flex; justify-content:space-between; font-size:13px;">
          <span>عدد الإحالات:</span>
          <b>${data.referrals_count} صديق</b>
        </div>
      </div>
    `;
  } catch(e) {
    resEl.innerHTML = '⚠️ تعذر الاتصال بالسيرفر حالياً. يمكنك الاستعلام مباشرة عبر أمر /start في البوت.';
  }
}

// FAQ accordion
function toggleFaq(el) {
  const item = el.parentElement;
  item.classList.toggle('open');
}

// Theme
function toggleDarkMode() {
  const isDark = document.body.classList.toggle('dark-mode');
  localStorage.setItem('ss_dark_mode', isDark ? '1' : '0');
  document.getElementById('themeToggleBtn').textContent = isDark ? '☀️ الوضع النهاري' : '🌙 الوضع الليلي';
}
if (localStorage.getItem('ss_dark_mode') === '1') {
  document.body.classList.add('dark-mode');
  const btn = document.getElementById('themeToggleBtn');
  if (btn) btn.textContent = '☀️ الوضع النهاري';
}

// Three.js 3D Background
(function initThreeJS() {
  try {
    const canvas = document.getElementById('bg3d');
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(55, window.innerWidth / window.innerHeight, 0.1, 1000);
    camera.position.z = 24;
    const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

    const geo = new THREE.IcosahedronGeometry(7.5, 1);
    const mat = new THREE.MeshBasicMaterial({ color: 0x38bdf8, wireframe: true, transparent: true, opacity: 0.22 });
    const mesh = new THREE.Mesh(geo, mat);
    scene.add(mesh);

    const pCount = 200;
    const pPos = new Float32Array(pCount * 3);
    for (let i = 0; i < pCount * 3; i++) {
      pPos[i] = (Math.random() - 0.5) * 55;
    }
    const pGeo = new THREE.BufferGeometry();
    pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
    const pMat = new THREE.PointsMaterial({ color: 0x0284c7, size: 0.22, transparent: true, opacity: 0.45 });
    const particles = new THREE.Points(pGeo, pMat);
    scene.add(particles);

    let mouseX = 0, mouseY = 0;
    window.addEventListener('mousemove', (e) => {
      mouseX = (e.clientX / window.innerWidth - 0.5) * 0.5;
      mouseY = (e.clientY / window.innerHeight - 0.5) * 0.5;
    });

    window.addEventListener('resize', () => {
      camera.aspect = window.innerWidth / window.innerHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(window.innerWidth, window.innerHeight);
    });

    function animate() {
      requestAnimationFrame(animate);
      mesh.rotation.x += 0.002;
      mesh.rotation.y += 0.0035 + mouseX * 0.02;
      particles.rotation.y += 0.0006;
      particles.rotation.x = mouseY * 0.1;
      renderer.render(scene, camera);
    }
    animate();
  } catch(e) {
    console.warn('ThreeJS background not supported', e);
  }
})();

function toggleCurrency() {
  CURRENCY = CURRENCY === 'EGP' ? 'USD' : 'EGP';
  document.getElementById('currToggleBtn').textContent = CURRENCY === 'USD' ? '🇪🇬 عرض بالجنيه (EGP)' : '💵 عرض بالدولار ($)';
  renderServices();
  renderCartDrawer();
}

function scrollToCatalog() {
  document.getElementById('catalogSection').scrollIntoView({ behavior: 'smooth' });
}

function renderCategories() {
  const cats = ['ALL', ...new Set(STORE.services.map(s => s.cat_label).filter(Boolean))];
  const container = document.getElementById('categoryContainer');
  container.innerHTML = cats.map(c => `
    <button class="cat-pill ${c === CURRENT_CAT ? 'active' : ''}" onclick="selectCategory('${c}')">
      ${c === 'ALL' ? '🌟 كل الخدمات (' + STORE.services.length + ')' : c}
    </button>
  `).join('');
}

function selectCategory(c) {
  CURRENT_CAT = c;
  renderCategories();
  renderServices();
}

function renderServices() {
  const query = (document.getElementById('srvSearchInput').value || '').trim().toLowerCase();
  const list = STORE.services.filter(s => {
    const matchesCat = (CURRENT_CAT === 'ALL' || s.cat_label === CURRENT_CAT);
    const matchesQuery = !query || s.name.toLowerCase().includes(query) || (s.category || '').toLowerCase().includes(query) || (s.description || '').toLowerCase().includes(query);
    return matchesCat && matchesQuery;
  });

  const botBase = `https://t.me/${STORE.bot_username || 'TheSmartServices_bot'}`;
  const grid = document.getElementById('servicesGrid');

  if (!list.length) {
    grid.innerHTML = '<div style="grid-column:1/-1; text-align:center; padding:30px; color:var(--text-muted);">لا توجد خدمات مطابقة لبحثك.</div>';
    return;
  }

  grid.innerHTML = list.map((s, idx) => {
    const priceText = CURRENCY === 'USD' ? `$${(s.price_usd || s.price_egp / STORE.usd_egp).toFixed(2)} USD` : `${s.price_egp} EGP`;
    const oldPriceText = CURRENCY === 'USD' ? `$${((s.old_price_egp || s.price_egp * 1.3) / STORE.usd_egp).toFixed(2)}` : `${s.old_price_egp || Math.round(s.price_egp * 1.3)} EGP`;
    const buyUrl = `${botBase}?start=buy_${s.id}`;
    const logoSrc = s.logo_url || './brand_logo.svg';
    const bannerImg = s.banner_img || 'https://images.unsplash.com/photo-1550751827-4bd374c3f58b?w=600&auto=format&fit=crop&q=80';
    const featureBadge = s.feature_badge || '🔥 وفر 25%';
    const duration = s.duration || 'اشتراك كامل';
    const featuresList = (s.features || ["⚡ تسليم آلي فوري", "🛡️ ضمان استبدال كامل", "💎 حساب رسمي أصلي"]).slice(0, 3);
    
    return `
      <div class="srv-card" style="animation-delay:${Math.min(idx * 25, 300)}ms" onclick="openSrvModal('${s.id}')">
        <div class="srv-banner-wrap">
          <img class="srv-banner-top" src="${bannerImg}" alt="" loading="lazy">
          <span class="srv-feature-tag">${featureBadge}</span>
          <span class="srv-duration-tag">⏱️ ${duration}</span>
        </div>
        <div class="srv-body">
          <div class="srv-head">
            <img class="srv-logo" src="${logoSrc}" onerror="this.src='./brand_logo.svg'" alt="${s.name}">
            <div style="flex:1;">
              <div class="srv-tags">
                <span class="srv-cat">${s.cat_label || 'خدمة رقمية'}</span>
                <span class="badge badge-offer">🔥 خصم محدود</span>
              </div>
            </div>
          </div>
          <div class="srv-title">${s.name}</div>
        </div>
        <div class="srv-footer">
          <div class="srv-price-row">
            <div>
              <div class="price-old">${oldPriceText}</div>
              <div class="price-current">${priceText}</div>
            </div>
            <span class="badge" style="background:#ecfdf5; color:#059669; border-color:#a7f3d0;">🟢 متاح للتفعيل</span>
          </div>
          <div class="srv-action-btns">
            <button class="btn btn-cart" onclick="addToCart('${s.id}', event)">🛒 أضف للسلة</button>
            <button class="btn btn-outline" onclick="event.stopPropagation(); openSrvModal('${s.id}')">👁️ تفاصيل العرض</button>
          </div>
        </div>
      </div>
    `;
  }).join('');
}

function renderNews() {
  const list = STORE.news || DEFAULT_NEWS;
  const grid = document.getElementById('newsGrid');
  grid.innerHTML = list.map(n => `
    <a class="news-item" href="${n.url}" target="_blank">
      <img class="news-thumb" src="${n.image}" onerror="this.style.display='none'" alt="">
      <div class="news-info">
        <h4>${n.title}</h4>
        <span class="news-src">🔗 ${n.source || 'أخبار التقنية'}</span>
      </div>
    </a>
  `).join('');
}

function openSrvModal(id) {
  const s = STORE.services.find(x => String(x.id) === String(id));
  if (!s) return;
  const priceText = CURRENCY === 'USD' ? `$${(s.price_usd || s.price_egp / STORE.usd_egp).toFixed(2)} USD` : `${s.price_egp} EGP`;
  const oldPriceText = CURRENCY === 'USD' ? `$${((s.old_price_egp || s.price_egp * 1.3) / STORE.usd_egp).toFixed(2)}` : `${s.old_price_egp || Math.round(s.price_egp * 1.3)} EGP`;
  const buyUrl = `https://t.me/${STORE.bot_username || 'TheSmartServices_bot'}?start=buy_${s.id}`;
  const features = s.features || ["⚡ تسليم آلي فوري عبر البوت", "🛡️ ضمان استبدال كامل طوال المدة", "💎 حساب رسمي أصلي معتمد", "🎧 دعم فني واستشارات متواصلة 24/7"];
  const bannerImg = s.banner_img || 'https://images.unsplash.com/photo-1550751827-4bd374c3f58b?w=600&auto=format&fit=crop&q=80';
  
  document.getElementById('srvModalContent').innerHTML = `
    <div style="position:relative; border-radius:16px; overflow:hidden; height:180px; margin-bottom:16px; background:#0f172a;">
      <img src="${bannerImg}" style="width:100%; height:100%; object-fit:cover;" alt="">
      <button class="btn btn-outline" style="position:absolute; top:12px; left:12px; padding:4px 10px; background:rgba(15,23,42,0.8); color:#fff; border-color:rgba(255,255,255,0.2);" onclick="closeSrvModal()">✕</button>
      <span style="position:absolute; bottom:12px; right:12px; background:rgba(2,132,199,0.9); color:#fff; font-size:12px; font-weight:800; padding:4px 10px; border-radius:8px;">⏱️ ${s.duration || 'اشتراك كامل'}</span>
    </div>

    <div style="display:flex; gap:12px; align-items:center; margin-bottom:14px;">
      <img class="srv-logo" src="${s.logo_url || './brand_logo.svg'}" onerror="this.src='./brand_logo.svg'" style="width:58px; height:58px;">
      <div>
        <h3 style="margin:0; font-size:19px; color:var(--text-main);">${s.name}</h3>
        <div style="display:flex; gap:6px; margin-top:4px;">
          <span class="badge">${s.cat_label || 'خدمة مميزة'}</span>
          <span class="badge badge-offer">🔥 خصم محدود</span>
        </div>
      </div>
    </div>
    
    <p style="color:var(--text-muted); font-size:14px; line-height:1.7; margin-bottom:14px;">${s.description || 'اشتراك رسمي مضمون ومفعل بتسليم فوري مع دعم كامل.'}</p>
    
    <div style="background:var(--card-inner); border:1px solid var(--border); border-radius:14px; padding:16px; margin-bottom:16px;">
      <h4 style="font-size:13.5px; color:var(--accent); margin-bottom:8px;">💎 مميزات الاشتراك والشروط:</h4>
      <ul style="list-style:none; padding:0; display:flex; flex-direction:column; gap:6px;">
        ${features.map(f => `<li style="font-size:13px; color:var(--text-main); display:flex; align-items:center; gap:6px;">${f}</li>`).join('')}
      </ul>
    </div>

    <div style="background:var(--card-inner); border:1px solid var(--border); border-radius:14px; padding:16px; margin-bottom:18px; display:flex; justify-content:space-between; align-items:center;">
      <div>
        <div style="font-size:12px; color:var(--accent);">السعر بعد الخصم:</div>
        <div style="font-size:24px; font-weight:800; color:var(--accent);">${priceText} <span style="font-size:14px; color:var(--text-muted); text-decoration:line-through; font-weight:normal;">${oldPriceText}</span></div>
      </div>
      <span class="badge" style="background:#ecfdf5; color:#059669; border-color:#a7f3d0; font-size:12.5px;">🟢 تسليم آلي فوري</span>
    </div>

    <div style="display:flex; flex-direction:column; gap:8px;">
      <button class="btn btn-cart" style="padding:12px; font-size:15px;" onclick="addToCart('${s.id}'); closeSrvModal(); openCartDrawer();">🛒 أضف للسلة ومتابعة الشراء</button>
      <a class="btn" style="padding:10px; font-size:14px;" href="${buyUrl}" target="_blank">⚡ شراء فوري عبر البوت مباشرة</a>
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
        <a class="btn btn-support" href="https://t.me/emadabdelhailm" target="_blank">🎧 استفسار من الدعم</a>
        <button class="btn btn-outline" onclick="navigator.clipboard.writeText('${buyUrl}'); alert('تم نسخ رابط الخدمة!')">📋 نسخ الرابط</button>
      </div>
    </div>
  `;
  document.getElementById('srvModalOverlay').classList.add('open');
}
function closeSrvModal() { document.getElementById('srvModalOverlay').classList.remove('open'); }

async function fetchStoreData() {
  // 1. Immediately apply custom prices from localStorage cache
  const localPrices = JSON.parse(localStorage.getItem('ss_custom_prices') || '{}');
  STORE.services.forEach(s => {
    if (localPrices[s.id] !== undefined && localPrices[s.id] !== null) {
      s.price_egp = parseFloat(localPrices[s.id]);
      s.price_usd = parseFloat((s.price_egp / STORE.usd_egp).toFixed(2));
      s.old_price_egp = Math.round(s.price_egp * 1.35);
    }
  });
  renderServices();
  renderCartDrawer();

  // 2. If API endpoint configured, attempt background sync
  if (SmartSync.getApiUrl()) {
    try {
      const res = await SmartSync.fetchApi('/api/public/store');
      if (res.ok) {
        const live = await res.json();
        if (live.services && live.services.length) {
          live.services.forEach(ls => {
            const matched = DEFAULT_CATALOG.find(d => String(d.id) === String(ls.id));
            if (matched) {
              ls.logo_url = ls.logo_url || matched.logo_url;
              ls.banner_img = ls.banner_img || matched.banner_img;
              ls.features = ls.features || matched.features;
              ls.old_price_egp = ls.old_price_egp || matched.old_price_egp;
              ls.feature_badge = ls.feature_badge || matched.feature_badge;
              ls.duration = ls.duration || matched.duration;
            }
            if (localPrices[ls.id]) {
              ls.price_egp = parseFloat(localPrices[ls.id]);
              ls.price_usd = parseFloat((ls.price_egp / STORE.usd_egp).toFixed(2));
            }
          });
          STORE.services = live.services;
        }
        if (live.news && live.news.length) STORE.news = live.news;
        if (live.bot_username) STORE.bot_username = live.bot_username;
        if (live.usd_egp) {
          STORE.usd_egp = live.usd_egp;
          document.getElementById('fxBadge').textContent = `💱 1 USD = ${STORE.usd_egp} EGP`;
        }
        renderServices();
        renderNews();
      }
    } catch(e) {
      // Quiet standalone fallback
    }
  }
}

// Initialize
renderCategories();
renderServices();
renderNews();
updateCartBadges();
fetchStoreData();

// Live Latency Ping & Seamless Status
SmartSync.pingServer((res) => {
  const dot = document.querySelector('.status-dot');
  const txt = document.getElementById('pingStatusText');
  if (res.online) {
    if (dot) dot.style.background = '#10b981';
    if (txt) txt.textContent = `متصل بالسيرفر (${res.latency}ms)`;
    fetchStoreData();
  } else {
    if (dot) dot.style.background = '#10b981';
    if (txt) txt.textContent = '🟢 متصل بـ GitHub Pages (مباشر)';
  }
});

// Listen for cross-tab sync events
SmartSync.onMessage((msg) => {
  if (msg.type === 'PRICES_UPDATED' || msg.type === 'PRICE_UPDATE' || msg.type === 'OFFER_UPDATED' || msg.type === 'SERVER_ONLINE') {
    fetchStoreData();
    showToast('✨ تم تحديث أسعار المتجر فورياً من لوحة التحكم');
  } else if (msg.type === 'CART_UPDATED') {
    CART = JSON.parse(localStorage.getItem('ss_cart') || '[]');
    updateCartBadges();
  }
});
</script>
</body>
</html>
"""

html = html_template.replace('__PRODUCTS_JS__', products_js).replace('__NEWS_JS__', news_js)

os.makedirs('docs', exist_ok=True)
with open('docs/index.html', 'w', encoding='utf-8') as f:
    f.write(html)
print(f"Generated docs/index.html successfully! Size: {len(html)} bytes")
