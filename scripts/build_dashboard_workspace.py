"""Embed the workspace sources in the admin page for both hosting modes."""
from pathlib import Path
from html import escape
import re
import base64

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs/admin.html"

GROUPS = [
    ("مساحة العمل", [("master", "نظرة عامة", "grid"), ("nora", "مساعدة نورا", "spark"),
                      ("reports", "التحليلات والتقارير", "chart"), ("notifications", "الإشعارات", "bell")]),
    ("التجارة", [("website", "إدارة الموقع", "globe"), ("orders", "الطلبات", "box"),
                 ("users", "العملاء", "users"), ("prices", "المنتجات والخدمات", "layers"),
                 ("finance", "المركز المالي", "wallet"), ("deposits", "طلبات الشحن", "inbox"),
                 ("payments", "إدارة المدفوعات", "card")]),
    ("التشغيل", [("tg_bot", "بوت تيليجرام", "send"), ("campaigns", "التسويق والحملات", "megaphone"),
                 ("automation", "الأتمتة الذكية", "spark"), ("extapi", "تكاملات API", "plug"),
                 ("monitoring", "مراقبة النظام", "pulse"), ("backups", "النسخ الاحتياطي", "layers")]),
    ("الإدارة", [("settings", "الإعدادات", "sliders"), ("security", "الأمان والصلاحيات", "lock")]),
]
ICONS = {
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    "spark": '<path d="m12 2 2.4 7.6L22 12l-7.6 2.4L12 22l-2.4-7.6L2 12l7.6-2.4z"/>',
    "chart": '<path d="M3 3v18h18M7 15l5-5 4 3 5-8"/>',
    "bell": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 8 3 9H3c0-1 3-2 3-9M10 21h4"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c5 5 5 13 0 18-5-5-5-13 0-18z"/>',
    "box": '<path d="m12 3 9 5v8l-9 5-9-5V8zM3 8l9 5 9-5M12 13v8"/>',
    "users": '<circle cx="9" cy="8" r="3"/><path d="M3 21v-3a6 6 0 0 1 12 0v3M16 5a3 3 0 0 1 0 6M18 15a5 5 0 0 1 3 5"/>',
    "layers": '<path d="m12 3 9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5"/>',
    "wallet": '<path d="M20 8V5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h15v-5M20 8H5a2 2 0 0 1 0-4M20 11h-5a2 2 0 0 0 0 5h5z"/>',
    "inbox": '<path d="M4 4h16l2 11v5H2v-5zM2 15h6l2 3h4l2-3h6"/>',
    "card": '<rect x="2" y="5" width="20" height="14" rx="3"/><path d="M2 10h20M6 15h4"/>',
    "send": '<path d="m22 2-9 20-3-9-8-3zM10 13 22 2"/>',
    "megaphone": '<path d="M3 9h5l12-5v16L8 15H3zM8 15l2 6H6l-2-6"/>',
    "plug": '<path d="M8 3v5M16 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4"/>',
    "pulse": '<path d="M2 12h5l3-8 4 16 3-8h5"/>',
    "sliders": '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="8" cy="6" r="2"/><circle cx="16" cy="12" r="2"/><circle cx="10" cy="18" r="2"/>',
    "lock": '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
}


def icon(name):
    return ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + ICONS[name] + '</svg>')


def navigation():
    parts = ['<nav class="vx-nav ss-workspace-nav" id="vxSideNav" aria-label="التنقل الرئيسي">']
    for index, (title, links) in enumerate(GROUPS):
        opened = " open" if index < 2 else ""
        parts.append(f'<details class="ss-nav-group"{opened}><summary>{escape(title)}</summary>')
        for key, label, symbol in links:
            tab = "master" if key == "reports" else key
            current = ' aria-current="page"' if key == "master" else ""
            active = " on" if key == "master" else ""
            parts.append(f'<button type="button" class="vx-nav-item ss-nav-item{active}"{current} data-vx-key="{key}" '
                         f'data-vx-tab="{tab}" title="{escape(label)}" onclick="ssNavigate(\'{key}\')">'
                         f'{icon(symbol)}<span class="vx-nl">{escape(label)}</span></button>')
        parts.append('</details>')
    parts.append('<button type="button" class="vx-nav-item ss-nav-item" onclick="vxToggleLegacyNav()" '
                 'title="كل الأقسام"><span class="vx-nl">كل الأقسام</span></button></nav>')
    return "\n".join(parts)


PAGES = {
    "website": ("إدارة الموقع", "عرض المتجر وتخصيص مظهره من أدوات المشروع الحالية.", [
        ("فتح المتجر", "معاينة واجهة العملاء الحالية.", "openLiveWebsite()", "فتح المتجر"),
        ("مظهر المتجر", "تعديل ألوان وتخطيط واجهة الموقع.", "openDashStudioModal()", "فتح استوديو المظهر"),
        ("الخدمات", "إدارة الخدمات المعروضة للعملاء.", "ssNavigate('prices')", "إدارة الخدمات")]),
    "payments": ("إدارة المدفوعات", "تابع طلبات الشحن وحركات المحفظة وإشعارات الدفع.", [
        ("طلبات الشحن", "مراجعة طلبات الشحن الواردة.", "ssNavigate('deposits')", "عرض الطلبات"),
        ("المالية والمحافظ", "متابعة السجلات والحركات المالية.", "ssNavigate('finance')", "فتح المركز المالي"),
        ("إشعارات الهاتف", "عرض إشعارات الدفع الواردة.", "ssNavigate('phone_feed')", "عرض الإشعارات")]),
    "automation": ("الأتمتة الذكية", "الوصول إلى أدوات التشغيل الذكي المتاحة في المشروع.", [
        ("الإيصالات", "متابعة أدوات معالجة الإيصالات.", "ssNavigate('receipt_ai')", "فتح الأداة"),
        ("نمو القناة", "متابعة أدوات نمو قناة تيليجرام.", "ssNavigate('growth')", "فتح المركز"),
        ("مساعدة نور", "اسأل نور عن بيانات المتجر المتاحة.", "ssNavigate('nora')", "فتح نور")]),
    "notifications": ("الإشعارات", "بنود المتابعة المتاحة من بيانات اللوحة الحالية.", [
        ("الطلبات", "راجع الطلبات قيد التنفيذ.", "ssNavigate('orders')", "عرض الطلبات"),
        ("الشحن", "راجع طلبات الشحن المعلقة.", "ssNavigate('deposits')", "عرض الشحن"),
        ("الدعم", "راجع تذاكر الدعم المفتوحة.", "ssNavigate('tickets')", "عرض التذاكر")]),
    "monitoring": ("مراقبة النظام", "تابع حالة الاتصال وأدوات متابعة البوت والمزودين.", [
        ("حالة البوت", "عرض إدارة بوت تيليجرام.", "ssNavigate('tg_bot')", "فتح إدارة البوت"),
        ("المزودون", "عرض بيانات متابعة التكاملات.", "ssNavigate('api_monitor')", "عرض المتابعة"),
        ("تحديث البيانات", "إعادة تحميل بيانات اللوحة الحالية.", "loadState(true)", "تحديث الآن")]),
}


def pages():
    result = []
    for key, (title, subtitle, cards) in PAGES.items():
        result.append(f'<section id="tab-{key}" class="section card ss-workspace-page" dir="rtl">'
                      f'<header class="ss-module-heading"><div class="ss-page-kicker">مساحة العمل</div>'
                      f'<h2>{escape(title)}</h2><p>{escape(subtitle)}</p></header><div class="ss-module-grid">')
        for heading, description, action, label in cards:
            result.append(f'<article class="ss-module-card"><h3>{escape(heading)}</h3>'
                          f'<p>{escape(description)}</p><button type="button" onclick="{escape(action, quote=True)}">'
                          f'{escape(label)}</button></article>')
        result.append('</div></section>')
    return "\n".join(result)


DIALOG = """<dialog id="ssNoraDialog" aria-label="مساحة محادثة نورا" data-state="idle">
  <aside class="ss-nora-profile">
    <div class="ss-nora-portrait"><img src="./nour_avatar.jpg" alt="صورة نورا"></div>
    <h2>نورا</h2>
    <p>مساعدتك في متابعة المتجر والطلبات والتقارير.</p>
    <div class="ss-nora-state" role="status"><i></i><span id="ssNoraStateText">جاهزة للمحادثة</span></div>
    <div class="ss-nora-wave" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>
    <button type="button" id="ssNoraTalk" aria-pressed="false" onclick="ssNoraToggleConversation()">ابدأ محادثة صوتية</button>
    <button type="button" onclick="ssNoraInterrupt()">قاطع الرد وتحدث</button>
    <div class="ss-nora-extra">
      <button type="button" id="ssNoraVoice" aria-pressed="false" onclick="ssToggleNoraPanel('voice')">خيارات الصوت</button>
      <button type="button" id="ssNoraTools" aria-pressed="false" onclick="ssToggleNoraPanel('tools')">أدوات نور</button>
    </div>
    <hr>
    <div class="ss-nora-prompts" id="ssNoraPrompts" aria-label="اقتراحات للمحادثة"></div>
  </aside>
  <div id="ssNoraMount"></div>
</dialog>"""


def marked(name, content):
    return f'<!-- ss-{name}:start -->\n{content}\n<!-- ss-{name}:end -->'


def replace_marked(text, name, content, initial):
    pattern = rf'<!-- ss-{name}:start -->.*?<!-- ss-{name}:end -->'
    block = marked(name, content)
    if re.search(pattern, text, re.S):
        return re.sub(pattern, lambda _: block, text, count=1, flags=re.S)
    return initial(text, block)


def build():
    text = PAGE.read_text(encoding="utf-8")
    def once(old, new):
        nonlocal text
        if new in text:
            return
        if old not in text:
            raise ValueError("Integration anchor missing: " + old[:70])
        text = text.replace(old, new, 1)

    once("      drw.classList.toggle('open', open);",
         """      drw.classList.toggle('open', open);
      if (open && typeof ssMountNoraWorkspace === 'function') ssMountNoraWorkspace();
      if (!open && typeof ssUnmountNoraWorkspace === 'function') ssUnmountNoraWorkspace();""")
    once("    function _setNourVisualState(state) {",
         """    function _setNourVisualState(state) {
      if (typeof ssNoraSetState === 'function') ssNoraSetState(state);""")
    once("""    function _getCurrentDashboardTab() {
      const active = document.querySelector('.tab-pane.active, .vx-nav-item.active, [data-tab].active');
      if (!active) return '';
      return String(active.getAttribute('data-tab') || active.id || active.textContent || '').trim().slice(0, 48);
    }""", """    function _getCurrentDashboardTab() {
      const active = document.querySelector('.saas-main .section.active');
      if (active?.id.startsWith('tab-')) return active.id.slice(4);
      const nav = document.querySelector('#vxSideNav .vx-nav-item.on');
      return nav?.getAttribute('data-vx-tab') || 'master';
    }""")
    once("      items.forEach(b => {\n        b.classList.toggle('on', b === matched);",
         """      if (matched) matched.closest('details')?.setAttribute('open', '');
      items.forEach(b => {
        b.classList.toggle('on', b === matched);""")
    # Limit microphone state hooks to the existing recognition function.
    mic_start = text.index("    async function toggleAiMicInput(")
    mic_end = text.index("    // ============ Hands-Free Wake-Word Listener", mic_start)
    mic = text[mic_start:mic_end]
    if "ssNoraSetState('listening')" not in mic:
        mic = mic.replace("          _AI_LISTENING = true;",
                          "          _AI_LISTENING = true;\n          if (typeof ssNoraSetState === 'function') ssNoraSetState('listening');", 1)
        mic = mic.replace("          _AI_RECOG = null;",
                          "          _AI_RECOG = null;\n          if (typeof ssNoraSetState === 'function') ssNoraSetState('idle');", 1)
        text = text[:mic_start] + mic + text[mic_end:]
    once("        rec.onstart = () => {\n          _AI_LISTENING = true;",
         """        rec.onstart = () => {
          _AI_LISTENING = true;
          if (typeof ssNoraSetState === 'function') ssNoraSetState('listening');""")
    once("        rec.onstop = async () => {\n          _AI_LISTENING = false;",
         """        rec.onstop = async () => {
          _AI_LISTENING = false;
          if (typeof ssNoraSetState === 'function') ssNoraSetState('thinking');""")
    once("        window.speechSynthesis.speak(u);",
         """        _setNourVisualState('speaking');
        window.speechSynthesis.speak(u);""")
    once("    async function sendAiChatMessage(fromVoice = false) {",
         """    async function sendAiChatMessage(fromVoice = false) {
      const ssVoiceEpoch = typeof ssNoraVoiceEpoch === 'number' ? ssNoraVoiceEpoch : 0;""")
    once("        if (fromVoice || wantsVoice || loop) {",
         """        if (typeof ssNoraVoiceEpoch === 'number' && ssVoiceEpoch !== ssNoraVoiceEpoch) return;
        if (fromVoice || wantsVoice || loop) {""")
    for event in ("onend", "onerror"):
        once(f"        u.{event} = () => {{ if (mySeq === _AI_SPEAK_SEQ) {{ _AI_SPEAKING = false; if (onEnd) onEnd(); }} }};",
             f"        u.{event} = () => {{ if (mySeq === _AI_SPEAK_SEQ) {{ _AI_SPEAKING = false; _setNourVisualState('idle'); if (onEnd) onEnd(); }} }};")
    once('onclick="toggleNoraFullscreen()" id="noraExpandBtn"',
         'onclick="ssToggleNoraFullscreen()" id="noraExpandBtn"')
    once('Nour • AI Assistant', 'Nora · المساعدة الذكية')
    once('<span>Nour AI</span>', '<span>Nora AI</span>')
    once('              مساعد نور\n', '              مساعدة نورا\n')
    # Preserve the existing search results and add the new workspace destinations.
    once("      const hits = [];\n      document.querySelectorAll('#dashTabsNav",
         """      const hits = [];
      document.querySelectorAll('#vxSideNav .ss-nav-item[data-vx-key]').forEach(btn => {
        const key = btn.dataset.vxKey;
        const label = btn.querySelector('.vx-nl')?.textContent.trim() || '';
        if (hits.length < 4 && ['website','payments','automation','notifications','monitoring','nora','reports'].includes(key) && label.toLowerCase().includes(q)) {
          hits.push({lbl:label, sub:'قسم', fn:"ssNavigate('" + key + "')"});
        }
      });
      document.querySelectorAll('#dashTabsNav""")
    def nav_initial(s, block):
        pattern = r'<nav class="vx-nav vx-only" id="vxSideNav".*?</nav>'
        s, count = re.subn(pattern, lambda _: block, s, count=1, flags=re.S)
        if count != 1:
            raise ValueError("Original navigation not found")
        return s
    text = replace_marked(text, "navigation", navigation(), nav_initial)
    portrait = base64.b64encode((ROOT / "docs/nour_avatar.jpg").read_bytes()).decode("ascii")
    dialog = DIALOG.replace("./nour_avatar.jpg", "data:image/jpeg;base64," + portrait)
    text = replace_marked(text, "pages", pages() + "\n" + dialog,
        lambda s, b: s.replace('<!-- Tab 0: Master Admin Enterprise SaaS Overview Hub -->',
                                b + '\n    <!-- Tab 0: Master Admin Enterprise SaaS Overview Hub -->', 1))
    css = (ROOT / "ui/dashboard-workspace.css").read_text(encoding="utf-8")
    js = (ROOT / "ui/dashboard-workspace.js").read_text(encoding="utf-8")
    text = replace_marked(text, "styles", '<style id="ssWorkspaceStyles">\n' + css + '\n</style>',
                          lambda s, b: s.replace('</head>', b + '\n</head>', 1))
    # Earlier scripts contain HTML export templates with literal body tags.
    # Insert at the final document body closing tag.
    text = re.sub(r'<!-- ss-script:start -->.*?<!-- ss-script:end -->\n?', '', text, count=1, flags=re.S)
    before, closing, after = text.rpartition('</body>')
    if not closing:
        raise ValueError("Document body closing tag missing")
    text = before + marked("script", '<script id="ssWorkspaceScript">\n' + js + '\n</script>') + '\n' + closing + after
    PAGE.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))


if __name__ == "__main__":
    build()
