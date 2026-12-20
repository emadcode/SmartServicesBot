"""Build the command center shell into the static admin document."""
from pathlib import Path
import re
from html import escape
from build_dashboard_workspace import GROUPS, icon

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs/admin.html"


def block(name, content):
    return f"<!-- cc-{name}:start -->\n{content}\n<!-- cc-{name}:end -->"


def replace(text, name, content, anchor, before=False):
    pattern = rf"<!-- cc-{name}:start -->.*?<!-- cc-{name}:end -->"
    if re.search(pattern, text, re.S):
        return re.sub(pattern, lambda _: block(name, content), text, count=1, flags=re.S)
    if anchor not in text:
        raise ValueError(f"Missing {name} anchor")
    return text.replace(anchor, (block(name, content) + "\n" + anchor) if before else
                        (anchor + "\n" + block(name, content)), 1)


def sidebar():
    mark = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 17V7l8 8 8-8v10M4 7l8 8 8-8"/></svg>'
    out = ['<aside id="ssV3Sidebar" aria-label="التنقل الرئيسي"><div class="cc-brand"><span class="cc-mark">' + mark +
           '</span><div><strong>SMART SERVICES</strong><small>WORKSPACE</small></div></div><nav>']
    for title, links in GROUPS:
        out.append(f'<div class="cc-nav-group"><div class="cc-nav-label">{escape(title)}</div>')
        for key, label, symbol in links:
            current = ' aria-current="page"' if key == "master" else ""
            out.append(f'<button type="button" class="cc-nav-item" data-cc-key="{key}"{current} onclick="ssV3Navigate(&quot;{key}&quot;)">{icon(symbol)}<span>{escape(label)}</span></button>')
        out.append('</div>')
    out.append('</nav><div class="cc-side-foot"><span class="cc-avatar">S</span><div><strong>مساحة الإدارة</strong><small id="ccRole">لوحة المتجر</small></div></div></aside><div id="ccBackdrop" onclick="ssV3Menu(false)"></div>')
    return "\n".join(out)


def top():
    return f"""<header id="ssV3Top">
      <button type="button" class="cc-icon-btn cc-mobile-only" aria-label="القائمة" onclick="ssV3Menu(true)">{icon('layers')}</button>
      <div class="cc-crumb"><span>مساحة العمل</span><span> / </span><b id="ccCrumb">نظرة عامة</b></div>
      <div class="cc-search cc-icon">{icon('chart')}<input id="ccSearch" type="search" placeholder="ابحث في الأقسام..." autocomplete="off" aria-label="البحث في الأقسام" oninput="ssV3Search(this.value)"><kbd>Ctrl K</kbd><div id="ccSearchResults" class="cc-pop" hidden></div></div>
      <button type="button" class="cc-icon-btn" title="الإشعارات" aria-label="الإشعارات" onclick="ssV3Navigate('notifications')">{icon('bell')}</button>
      <div style="position:relative"><button type="button" class="cc-btn" onclick="ssV3Pop('ccQuick')" aria-expanded="false">＋ <span>إجراء سريع</span></button>
      <div id="ccQuick" class="cc-pop" hidden><button type="button" onclick="ssV3Navigate('orders')">عرض الطلبات</button><button type="button" onclick="ssV3Navigate('deposits')">مراجعة الشحن</button><button type="button" onclick="ssV3Navigate('nora')">اسأل نورا</button><button type="button" onclick="ssV3Refresh()">تحديث البيانات</button></div></div>
    </header>"""


def overview():
    return f"""<main id="ssV3Overview" dir="rtl">
      <div class="cc-heading"><div><div class="cc-eyebrow"><i></i> مركز العمليات</div><h1>لوحة القيادة</h1><p>نظرة مباشرة على أداء المتجر والطلبات ونشاط العملاء.</p></div>
      <div class="cc-actions"><button type="button" class="cc-btn" onclick="ssV3Refresh()">{icon('pulse')} تحديث</button><button type="button" class="cc-btn cc-primary" onclick="ssV3Navigate('nora')">{icon('spark')} اسأل نورا</button></div></div>
      <div id="ccMetrics" class="cc-metrics" aria-label="مؤشرات الأداء"></div>
      <div class="cc-grid">
        <section class="cc-panel" id="ssV3Analytics"><div class="cc-panel-head"><div><h2>أداء الإيرادات</h2><p>توزيع الإيرادات خلال الفترة المحددة</p></div>
        <div class="cc-period"><button type="button" data-cc-period="week" aria-pressed="true" onclick="ssV3Period('week')">أسبوع</button><button type="button" data-cc-period="month" aria-pressed="false" onclick="ssV3Period('month')">شهر</button><button type="button" data-cc-period="year" aria-pressed="false" onclick="ssV3Period('year')">سنة</button></div></div>
        <div id="ccChart" class="cc-chart"></div><div class="cc-chart-note"><i class="cc-legend"></i><span>الإيرادات بالجنيه المصري</span></div></section>
        <aside class="cc-panel cc-insight"><div class="cc-insight-icon">{icon('spark')}</div><h2>ملخص المتابعة</h2><p>بنود تستحق المراجعة وفق بيانات اللوحة الحالية.</p><div class="cc-insight-list" id="ccInsights"></div><button type="button" class="cc-btn" onclick="ssV3Navigate('nora')">{icon('spark')} افتح مساحة نورا</button></aside>
      </div>
      <section class="cc-panel"><div class="cc-panel-head"><div><h2>آخر الطلبات</h2><p>أحدث نشاط للطلبات في المتجر</p></div><button type="button" class="cc-btn" onclick="ssV3Navigate('orders')">كل الطلبات</button></div>
      <div class="cc-table-wrap"><table class="cc-table"><thead><tr><th>الطلب</th><th>العميل</th><th>الإجمالي</th><th>الحالة</th><th>التاريخ</th></tr></thead><tbody id="ccOrders"></tbody></table></div></section>
    </main>"""


def build():
    text = PAGE.read_text(encoding="utf-8")
    text = text.replace('class="wrap saas-shell" id="adminWrap"', 'class="wrap saas-shell ss-v3-app" id="adminWrap"', 1)
    for signature, hook in (
        ("    function showTab(name, btn) {", "      if (typeof ssV3Select === 'function') ssV3Select(name);"),
        ("    function renderHoloOverviewBento() {", "      if (typeof ssV3Render === 'function') ssV3Render(STATE, _LIVE_SERVER_OK);"),
    ):
        if signature + "\n" + hook not in text:
            if signature not in text:
                raise ValueError("Missing application hook")
            text = text.replace(signature, signature + "\n" + hook, 1)
    text = replace(text, "sidebar", sidebar(), '<div class="wrap saas-shell ss-v3-app" id="adminWrap" style="display:none;">')
    text = replace(text, "top", top(), '<div class="saas-main">')
    text = replace(text, "overview", overview(), '<div id="tab-master" class="section active card">')
    css = (ROOT / "ui/command-center.css").read_text(encoding="utf-8")
    js = (ROOT / "ui/command-center.js").read_text(encoding="utf-8")
    studio_css = (ROOT / "ui/studio.css").read_text(encoding="utf-8")
    studio_js = (ROOT / "ui/studio.js").read_text(encoding="utf-8")
    text = replace(text, "styles", '<style id="ccStyles">\n' + css + '\n</style>', '</head>', True)
    text = replace(text, "studio-styles", '<style id="studioStyles">\n' + studio_css + '\n</style>', '</head>', True)
    pattern = r'<!-- cc-script:start -->.*?<!-- cc-script:end -->\n?'
    text = re.sub(pattern, '', text, count=1, flags=re.S)
    text = re.sub(r'<!-- cc-studio-script:start -->.*?<!-- cc-studio-script:end -->\n?', '', text, count=1, flags=re.S)
    before, closing, after = text.rpartition('</body>')
    if not closing:
        raise ValueError("Missing body")
    text = (before + block("script", '<script id="ccScript">\n' + js + '\n</script>') + '\n' +
            block("studio-script", '<script id="studioScript">\n' + studio_js + '\n</script>') + '\n' + closing + after)
    PAGE.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))


if __name__ == "__main__":
    build()
