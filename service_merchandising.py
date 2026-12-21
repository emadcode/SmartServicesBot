"""Service names, completed purchases and Telegram presentation helpers."""
from collections import defaultdict
import re


BRAND_ALIASES = {
    "chatgpt": ("chatgpt", "chat gpt", "openai", "gpt", "شات جي بي تي", "شات gpt", "شات جيبت"),
    "codex api": ("codex", "كودكس"),
    "gemini": ("gemini", "جيميني", "جيميناي"),
    "claude api": ("claude", "كلود"),
    "grok": ("grok", "جروك"),
    "canva": ("canva", "كانفا"),
    "adobe": ("adobe", "أدوبي", "ادوبي", "photoshop", "فوتوشوب", "illustrator"),
    "figma": ("figma", "فيجما"),
    "capcut": ("capcut", "كاب كات", "كابكات"),
    "notion": ("notion", "نوشن"),
    "grammarly": ("grammarly", "جرامرلي"),
    "autodesk": ("autodesk", "اوتوديسك", "autocad"),
    "udemy": ("udemy", "يوديمي", "يودمي"),
    "cursor": ("cursor", "كيرسر"),
    "replit": ("replit", "ريبلت"),
    "lovable": ("lovable", "لوفابل"),
    "railway": ("railway",),
    "render": ("render",),
    "warp": ("warp",),
    "n8n": ("n8n",),
    "telegram": ("telegram", "تيليجرام", "تليجرام"),
    "proton vpn": ("proton vpn", "protonvpn"),
    "surfshark vpn": ("surfshark", "سيرف شارك"),
    "vpn": ("vpn",),
    "netflix": ("netflix", "نتفليكس", "نتفلكس"),
    "prime video": ("prime video", "amazon prime", "برايم فيديو"),
    "youtube": ("youtube", "يوتيوب"),
    "spotify": ("spotify", "سبوتيفاي"),
    "coursera": ("coursera", "كورسيرا"),
    "edx": ("edx",),
    "duolingo": ("duolingo", "دولينجو"),
    "linkedin": ("linkedin", "لينكدإن", "لينكد ان"),
    "zoom": ("zoom", "زوم"),
    "windows": ("windows", "microsoft 365", "ms365", "office 365", "مايكروسوفت"),
    "outlook": ("outlook", "اوتلوك", "أوتلوك"),
    "mails": ("gmail", "mail", "ايميل", "إيميل"),
    "eleven labs": ("elevenlabs", "eleven labs", "إليفن لابس"),
    "heygen": ("heygen",),
    "leonardo ai": ("leonardo ai", "leonardo", "ليوناردو"),
    "kling": ("kling",),
    "higgsfield": ("higgsfield",),
    "gamma": ("gamma",),
    "muse ai": ("muse ai", "muse"),
    "manus": ("manus",),
    "wispr flow": ("wispr flow", "wispr"),
}


def _contains_name(text, alias):
    if alias.isascii():
        return re.search(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])", text) is not None
    return alias in text


def service_brand_key(service, default="other"):
    """Prefer the product name to a broad or misleading provider category."""
    name = str(service.get("name") or service.get("title") or "").lower()
    category = str(service.get("category") or "").lower()
    for text in (name, category):
        matches = [(len(alias), key) for key, aliases in BRAND_ALIASES.items()
                   for alias in aliases if _contains_name(text, alias)]
        if not matches:
            continue
        key = max(matches)[1]
        if key == "chatgpt" and re.search(r"\b(api|tokens?|credits?)\b", name, re.I):
            return "chatgpt api"
        return key
    return category.strip() or default


def completed_sales_counts(user_orders, web_orders):
    """Count each completed order once per service across bot and web."""
    counts = defaultdict(int)
    seen = set()
    completed = {"completed", "delivered", "success"}

    def add(order_id, order, service_ids):
        if not isinstance(order, dict) or str(order.get("status") or "").lower() not in completed:
            return
        oid = str(order.get("order_id") or order_id or "")
        if oid and oid in seen:
            return
        if oid:
            seen.add(oid)
        for sid in set(str(s).strip() for s in service_ids if s is not None and str(s).strip()):
            counts[sid] += 1

    for oid, order in (web_orders or {}).items():
        if not isinstance(order, dict):
            continue
        items = order.get("items") or []
        ids = [item.get("id") or item.get("service_id") or item.get("product_id")
               for item in items if isinstance(item, dict)]
        add(oid, order, [sid for sid in ids if sid] or [order.get("service_id")])
    for uid, orders in (user_orders or {}).items():
        if not isinstance(orders, list):
            continue
        for i, order in enumerate(orders):
            if isinstance(order, dict):
                add(order.get("order_id") or f"bot:{uid}:{i}", order, [order.get("service_id") or order.get("product_id")])
    return dict(counts)
