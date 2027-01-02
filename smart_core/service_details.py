"""Native Telegram product detail view; no order or inventory mutation."""
import hashlib
import json
import logging
import re
from html import escape
import requests

LOG = logging.getLogger("SmartServicesBot")
TOKEN_RE = re.compile(r"^[0-9]+:[A-Za-z0-9_-]+$")
MAX_QTY = 10


def service_token(service_id):
    return hashlib.sha256(str(service_id).encode()).hexdigest()[:24]


def stock_limit(stock):
    """Unknown inventory permits only the existing single-unit checkout."""
    try:
        if isinstance(stock, bool):
            return 1
        value = int(stock)
        if float(stock) != value:
            return 1
        return max(0, min(value, MAX_QTY))
    except (ValueError, TypeError, OverflowError):
        return 1


def parse_quantity_callback(data):
    match = re.fullmatch(r"sdq:([a-f0-9]{24}):(pick|[1-9]|10)", str(data or ""))
    if not match:
        return None
    return match[1], match[2] if match[2] == "pick" else int(match[2])


def custom_emoji(emoji_id, fallback):
    if re.fullmatch(r"[0-9]{10,22}", str(emoji_id or "")):
        return {"type": "custom_emoji", "custom_emoji_id": str(emoji_id), "alternative_text": str(fallback)}
    return str(fallback)


def build_details(*, lang, title, icon, alternative, rows, description, footer, use_custom=True, row_icons=None, about_icon=None, footer_icon=None):
    ar = lang != "en"
    heading = [custom_emoji(icon if use_custom else None, alternative), " ", str(title)]
    row_icons = row_icons or {}
    def label_text(label):
        em = row_icons.get(label)
        return [custom_emoji(em[0] if use_custom else None, em[1]), " ", label] if em else label
    cells = [[{"text": label_text(label), "is_header": True, "align": "right" if ar else "left"},
              {"text": str(value), "align": "right" if ar else "left"}] for label, value in rows]
    # Plain text values are never reparsed as HTML entities.
    blocks = [
        {"type": "heading", "size": 2, "text": heading},
        {"type": "table", "is_bordered": True, "cells": cells},
        {"type": "details", "summary": [custom_emoji(about_icon if use_custom else None, "📦"), " ",
                       {"type": "bold", "text": "عن هذا المنتج" if ar else "About this product"}],
         "blocks": [{"type": "paragraph", "text": str(description or ("لا يوجد وصف" if ar else "No description available"))}]},
        {"type": "paragraph", "text": [custom_emoji(footer_icon if use_custom else None, "🚀"), " ", str(footer)]},
    ]
    return {"is_rtl": ar, "skip_entity_detection": True, "blocks": blocks}


def classic_details(*, lang, title, alternative, rows, description, footer, **_ignored):
    header = f"{escape(str(alternative))} <b>{escape(str(title))}</b>"
    facts = "\n".join(f"<b>{escape(str(k))}:</b> {escape(str(v))}" for k, v in rows)
    about = "📦 عن هذا المنتج" if lang != "en" else "📦 About this product"
    return f"{header}\n\n{facts}\n\n<b>{about}</b>\n<blockquote expandable>{escape(str(description or '—'))}</blockquote>\n{escape(str(footer))}"


def send_native_details(token, chat_id, rich, markup, *, edit_message_id=None, post=None):
    """accepted / rejected / uncertain. Never replay a network-ambiguous send."""
    if not TOKEN_RE.fullmatch(str(token or "")):
        return "rejected"
    try:
        cid = int(chat_id)
    except (TypeError, ValueError):
        return "rejected"
    if cid <= 0:
        return "rejected"
    payload = {"chat_id": str(cid), "rich_message": json.dumps(rich, ensure_ascii=False),
               "reply_markup": markup.to_json()}
    if edit_message_id:
        payload["message_id"] = str(int(edit_message_id))
    method = "editMessageText" if edit_message_id else "sendRichMessage"
    try:
        response = (post or requests.post)("https://api.telegram.org/bot" + token + "/" + method,
                    data=payload, timeout=(5, 18), allow_redirects=False)
        body = response.json()
    except (requests.RequestException, ValueError, TypeError, OSError):
        LOG.warning("Native service detail delivery uncertain")
        return "uncertain"
    if isinstance(body, dict) and body.get("ok") is True:
        return "accepted"
    if isinstance(body, dict) and body.get("ok") is False:
        code = body.get("error_code", response.status_code)
        if edit_message_id and code == 400 and "not modified" in str(body.get("description", "")).lower():
            return "accepted"
        if code in (400, 404):
            return "rejected"
    return "uncertain"


def stock_notice(title, icon_html, stock, price, *, lang="ar", heading_icon="➕", stock_icon="📊", price_icon="💰"):
    """Only trusted service emoji markup is inserted; all catalog values are escaped."""
    if lang == "en":
        return (f"{heading_icon} <b>New stock added!</b>\n\n{icon_html} <b>{escape(str(title))}</b>\n"
                f"<blockquote>{stock_icon} Available: {escape(str(stock))}\n{price_icon} Price: {escape(str(price))}</blockquote>")
    return (f"{heading_icon} <b>تمت إضافة مخزون جديد!</b>\n\n{icon_html} <b>{escape(str(title))}</b>\n"
            f"<blockquote>{stock_icon} المتوفر: {escape(str(stock))}\n{price_icon} السعر: {escape(str(price))}</blockquote>")
