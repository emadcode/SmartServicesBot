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


def _order_units(order):
    """Count units from item lines, or the legacy single-service record.

    A missing quantity means one legacy item. Explicit invalid quantities
    are ignored rather than inventing a sale.
    """
    result = defaultdict(int)

    def units(item, default=1):
        value = item.get("quantity")
        if value is None:
            value = item.get("qty")
        if value is None:
            value = default
        if isinstance(value, bool):
            return 0
        if isinstance(value, int):
            return max(0, value)
        if isinstance(value, float):
            return int(value) if value.is_integer() and value > 0 else 0
        if isinstance(value, str) and re.fullmatch(r"[0-9]+", value.strip()):
            try:
                return int(value.strip())
            except ValueError:
                return 0
        return 0

    def add(item, default=1, legacy=False):
        sid = item.get("service_id") or item.get("product_id")
        if not legacy:
            sid = item.get("id") or sid
        sid = str(sid).strip() if sid is not None else ""
        if sid:
            count = units(item, default)
            if count:
                result[sid] += count

    items = order.get("items")
    if isinstance(items, list) and items:
        for item in items:
            if isinstance(item, dict):
                add(item, units(order) if len(items) == 1 else 1)
    else:
        add(order, legacy=True)
    return result


def completed_sales_counts(user_orders, web_orders):
    """Derive completed units from recorded orders, never catalog statistics.

    A website checkout can also appear in a Telegram customer's order list.
    Use one record per order ID (prefer the website's full item list), and
    exclude explicitly reversed orders even if a stale mirror is completed.
    """
    counts = defaultdict(int)
    records = defaultdict(list)
    completed = {"completed", "delivered", "success"}
    reversed_statuses = {"refunded", "refund", "failed", "cancelled",
                         "canceled", "rejected", "chargeback", "voided"}

    def collect(key, order):
        if isinstance(order, dict):
            oid = str(order.get("order_id") or key).strip()
            records[oid].append(order)

    def status(order):
        return str(order.get("status") or "").strip().lower()

    for oid, order in (web_orders or {}).items():
        collect(oid, order)
    for uid, orders in (user_orders or {}).items():
        if isinstance(orders, list):
            for i, order in enumerate(orders):
                collect(f"bot:{uid}:{i}", order)

    for copies in records.values():
        if any(status(order) in reversed_statuses for order in copies):
            continue
        for order in copies:
            if status(order) not in completed:
                continue
            quantities = _order_units(order)
            if not quantities:
                continue
            for sid, count in quantities.items():
                counts[sid] += count
            break
    return dict(counts)
