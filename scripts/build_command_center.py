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
           '</span><div class="neon-brand-name"><strong>SmartServicesBot</strong><small>AI WORKSPACE</small></div>' +
           '<button type="button" id="neonCollapse" aria-label="طي القائمة" title="طي القائمة">‹</button></div><nav>']
    for index, (title, links) in enumerate(GROUPS):
        opened = ' open' if index < 2 else ''
        out.append(f'<details class="cc-nav-group"{opened}><summary class="cc-nav-label">{escape(title)}</summary>')
        for key, label, symbol in links:
            current = ' aria-current="page"' if key == "master" else ""
            out.append(f'<button type="button" class="cc-nav-item" data-cc-key="{key}"{current} onclick="ssV3Navigate(&quot;{key}&quot;)">{icon(symbol)}<span>{escape(label)}</span></button>')
        if title == "التشغيل":
            out.append(f'<button type="button" class="cc-nav-item" data-cc-key="broadcast" onclick="ssV3Navigate(&quot;broadcast&quot;)">{icon("megaphone")}<span>نشر العروض</span></button>')
            out.append(f'<button type="button" class="cc-nav-item" data-cc-key="bot_emojis" onclick="ssV3Navigate(&quot;bot_emojis&quot;)">{icon("spark")}<span>استوديو الإيموجي</span></button>')
        out.append('</details>')
    out.append('</nav><div class="cc-side-foot"><span class="cc-avatar">S</span><div><strong>مساحة الإدارة</strong><small id="ccRole">لوحة المتجر</small></div></div></aside><div id="ccBackdrop" onclick="ssV3Menu(false)"></div>')
    return "\n".join(out)


def top():
    return f"""<header id="ssV3Top">
      <button type="button" class="cc-icon-btn cc-mobile-only" aria-label="القائمة" onclick="ssV3Menu(true)">{icon('layers')}</button>
      <div class="cc-crumb"><span>مساحة العمل</span><span> / </span><b id="ccCrumb">نظرة عامة</b></div>
      <div class="cc-search cc-icon">{icon('chart')}<input id="ccSearch" type="search" placeholder="ابحث في الأقسام..." autocomplete="off" aria-label="البحث في الأقسام" oninput="ssV3Search(this.value)"><kbd>Ctrl K</kbd><div id="ccSearchResults" class="cc-pop" hidden></div></div>
      <select id="neonDate" aria-label="الفترة الزمنية" onchange="ssV3Period(this.value)"><option value="week">آخر 7 أيام</option><option value="month">آخر 30 يومًا</option><option value="year">آخر سنة</option></select>
      <span id="neonLive" class="neon-live"><i></i><span>بانتظار البيانات</span></span>
      <button type="button" class="cc-icon-btn" title="الإشعارات" aria-label="الإشعارات" onclick="ssV3Navigate('notifications')">{icon('bell')}</button>
      <div style="position:relative"><button type="button" class="cc-btn" onclick="ssV3Pop('ccQuick')" aria-expanded="false">＋ <span>إجراء سريع</span></button>
      <div id="ccQuick" class="cc-pop" hidden><button type="button" onclick="ssV3Navigate('orders')">عرض الطلبات</button><button type="button" onclick="ssV3Navigate('deposits')">مراجعة الشحن</button><button type="button" onclick="ssV3Navigate('nora')">اسأل نورا</button><button type="button" onclick="ssV3Refresh()">تحديث البيانات</button></div></div>
      <details class="neon-profile"><summary aria-label="حساب الإدارة"><span class="cc-avatar">S</span></summary><div class="cc-pop"><button type="button" onclick="ssV3Navigate('settings');this.closest('details').open=false">إعدادات الحساب</button></div></details>
    </header>"""


def overview():
    html = (ROOT / "ui/neon-overview.html").read_text(encoding="utf-8")
    assets = (("experienceMapAsset", "docs/world-map.svg"), ("experienceNoraAsset", "docs/nora-avatar.svg"))
    templates = "\n".join('<template id="' + key + '">' + (ROOT / path).read_text(encoding="utf-8") + '</template>'
                          for key, path in assets)
    return html.replace("</main>", templates + "\n</main>")

def build():
    text = PAGE.read_text(encoding="utf-8")
    # Open Nora as soon as the existing wake listener recognizes her name.
    wake = "const m = spoken.match(_GOGO_WAKE_RE);"
    wake_hook = "if (m) toggleAiAssistantDrawer(true); // Nora wake"
    if wake_hook not in text:
        text = text.replace(wake, wake + "\n              " + wake_hook)
    command_hook = "// Neon local command response"
    if command_hook not in text:
        text = text.replace("      _tryRunInstantCommand(txt);", """      // Neon local command response
      if (_tryRunInstantCommand(txt)) {
        const ack = 'تم تنفيذ طلبك في اللوحة.';
        _appendAiMsg(ack, 'bot');
        const loop = !!document.getElementById('aiContVoiceChk')?.checked;
        if (fromVoice || loop) aiSpeakText(ack, true, () => {
          if (loop && document.getElementById('aiAssistantDrawer')?.classList.contains('open'))
            setTimeout(() => toggleAiMicInput(true), 250);
        });
        return;
      }""", 1)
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
    studio_js = (ROOT / "ui/studio.js").read_text(encoding="utf-8")
    neon_css = (ROOT / "ui/neon.css").read_text(encoding="utf-8")
    neon_js = (ROOT / "ui/neon.js").read_text(encoding="utf-8")
    experience_css = (ROOT / "ui/neon-experience.css").read_text(encoding="utf-8")
    experience_js = (ROOT / "ui/neon-experience.js").read_text(encoding="utf-8")
    layout_css = ((ROOT / "ui/layout-refresh.css").read_text(encoding="utf-8") + "\n" +
                  (ROOT / "ui/light-contrast.css").read_text(encoding="utf-8"))
    offer_js = (ROOT / "ui/offer-studio.js").read_text(encoding="utf-8")
    text = replace(text, "styles", '<style id="ccStyles">\n' + css + '\n</style>', '</head>', True)
    text = re.sub(r'<!-- cc-studio-styles:start -->.*?<!-- cc-studio-styles:end -->\n?', '', text, count=1, flags=re.S)
    text = replace(text, "neon-styles", '<style id="neonStyles">\n' + neon_css + '\n</style>', '</head>', True)
    text = replace(text, "experience-styles", '<style id="experienceStyles">\n' + experience_css + '\n</style>', '</head>', True)
    text = replace(text, "layout-styles", '<style id="layoutStyles">\n' + layout_css + '\n</style>', '</head>', True)
    if "offer_emoji_id: document.getElementById('offerEmojiId')" not in text:
        start = text.index('    async function sendPromoCard() {')
        end = text.index('\n    }', start)
        part = text[start:end]
        part = part.replace('          service_id,\n          card_type,', "          service_id,\n          card_type,\n          offer_emoji_id: document.getElementById('offerEmojiId')?.value || '',", 1)
        if 'offer_emoji_id:' not in part:
            raise ValueError('Missing offer payload')
        part = part.replace("        toast(r.message || '🔥 تم نشر كارت العرض بنجاح!');",
                            "        if (r.error || r.ok === false) throw new Error(r.error || 'تعذر النشر');\n        toast(r.message || 'تم إرسال كارت العرض');")
        text = text[:start] + part + text[end:]
    pattern = r'<!-- cc-script:start -->.*?<!-- cc-script:end -->\n?'
    text = re.sub(pattern, '', text, count=1, flags=re.S)
    text = re.sub(r'<!-- cc-studio-script:start -->.*?<!-- cc-studio-script:end -->\n?', '', text, count=1, flags=re.S)
    text = re.sub(r'<!-- cc-neon-script:start -->.*?<!-- cc-neon-script:end -->\n?', '', text, count=1, flags=re.S)
    text = re.sub(r'<!-- cc-experience-script:start -->.*?<!-- cc-experience-script:end -->\n?', '', text, count=1, flags=re.S)
    text = re.sub(r'<!-- cc-offer-script:start -->.*?<!-- cc-offer-script:end -->\n?', '', text, count=1, flags=re.S)
    before, closing, after = text.rpartition('</body>')
    if not closing:
        raise ValueError("Missing body")
    text = (before + block("script", '<script id="ccScript">\n' + js + '\n</script>') + '\n' +
            block("studio-script", '<script id="studioScript">\n' + studio_js + '\n</script>') + '\n' +
            block("neon-script", '<script id="neonScript">\n' + neon_js + '\n</script>') + '\n' +
            block("experience-script", '<script id="experienceScript">\n' + experience_js + '\n</script>') + '\n' +
            block("offer-script", '<script id="offerStudioScript">\n' + offer_js + '\n</script>') + '\n' + closing + after)
    PAGE.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))


if __name__ == "__main__":
    build()
