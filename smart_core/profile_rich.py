"""Private Telegram account profile presentation, with real copyable fields."""
import datetime
import json
import logging
import re
from pathlib import Path
from urllib.parse import quote, urlencode

import requests

LOG = logging.getLogger("SmartServicesBot")
TOKEN_RE = re.compile(r"^[0-9]+:[A-Za-z0-9_-]+$")


def private_profile_message(message):
    chat = getattr(message, "chat", None)
    actor = getattr(getattr(message, "from_user", None), "id", None)
    return bool(chat and getattr(chat, "type", None) == "private" and actor is not None
                and str(actor) == str(chat.id) and str(actor).isdigit() and int(actor) > 0)


def member_since(user, format_time=None):
    for field in ("joined_at", "created_at"):
        value = str(user.get(field) or "")[:10]
        try:
            return datetime.date.fromisoformat(value).isoformat()
        except ValueError:
            pass
    if format_time:
        try:
            ts = float(user.get("joined_ts") or 0)
            if ts > 0:
                return datetime.date.fromisoformat(str(format_time(ts))[:10]).isoformat()
        except (ValueError, TypeError, OverflowError, OSError):
            pass
    return ""


def referral_link(bot_name, user_id):
    name = str(bot_name or "").strip().lstrip("@")
    uid = str(user_id)
    if not re.fullmatch(r"[A-Za-z0-9_]{5,32}", name) or not uid.isdigit() or int(uid) <= 0:
        return ""
    return f"https://t.me/{name}?start=ref_{uid}"


def referral_share_url(link, lang):
    return "https://t.me/share/url?" + urlencode({
        "url": link,
        "text": "انضم إلى SmartServices" if lang != "en" else "Join SmartServices",
    })


def build_profile_message(*, lang, values, photo_media=None):
    ar = lang != "en"
    # Only values already computed from the current private user's record.
    fields = [
        ("username", "المستخدم", "Username"),
        ("user_id", "المعرّف", "User ID"),
        ("membership_level", "العضوية", "Membership"),
        ("balance", "الرصيد", "Balance"),
        ("total_spent", "المشتريات", "Total spent"),
        ("accepted_referrals", "دعوات ناجحة", "Referrals"),
        ("referral_earnings", "المكافآت", "Rewards"),
        ("registered_at", "عضو منذ", "Member since"),
        ("referral_link", "رابط الدعوة", "Invite link"),
    ]
    cells = []
    for key, ar_label, en_label in fields:
        raw = values.get(key)
        value = "—" if raw is None or raw == "" else str(raw)
        # Give the link a short display label so its URL cannot determine the
        # width of the entire table. The copy/share buttons still use the full link.
        if key == "referral_link":
            match = re.fullmatch(r"https://t\.me/([A-Za-z0-9_]{5,32})\?start=ref_([0-9]+)", value)
            if match and match.group(2) == str(values.get("user_id", "")):
                val = {"type": "url", "text": "عرض الرابط" if ar else "View link", "url": value}
            else:
                val = "—"
        else:
            # Keep all other real values copyable without truncation.
            val = value if key == "membership_level" else {"type": "code", "text": value}
        cells.append([
            {"text": ar_label if ar else en_label, "is_header": True, "align": "center"},
            {"text": val, "align": "right" if ar else "left"},
        ])
    blocks = []
    if photo_media:
        blocks.append({"type": "photo", "photo": {"type": "photo", "media": photo_media}})
    blocks.extend([
        {"type": "heading", "size": 3, "text": "حسابك الشخصي" if ar else "Your profile"},
        {"type": "table", "is_bordered": True, "is_compact": True, "cells": cells},
        {"type": "footer", "text": {"type": "italic", "text":
            "اضغط للنسخ • انسخ الدعوة من الزر." if ar else "Tap to copy • Copy invite below."}},
    ])
    return {"blocks": blocks, "is_rtl": ar, "skip_entity_detection": True}


def send_native_profile(token, cid, *, values, lang, markup, banner_path=None, post=None):
    """True for accepted or uncertain HTTP delivery, False for explicit unsupported type."""
    if not TOKEN_RE.fullmatch(str(token or "")):
        return False
    try:
        cid = int(cid)
    except (TypeError, ValueError):
        return False
    if cid <= 0:
        return False
    path = Path(banner_path) if banner_path else None
    local = bool(path and path.is_file())
    rich = build_profile_message(lang=lang, values=values, photo_media="attach://profile_banner" if local else None)
    payload = {"chat_id": str(cid), "rich_message": json.dumps(rich, ensure_ascii=False),
               "reply_markup": markup.to_json()}
    url = "https://api.telegram.org/bot" + token + "/sendRichMessage"
    send = post or requests.post
    try:
        kwargs = dict(data=payload, timeout=(5,18), allow_redirects=False)
        if local:
            with path.open("rb") as f:
                response = send(url, files={"profile_banner": ("profile.jpg", f, "image/jpeg")}, **kwargs)
        else:
            response = send(url, **kwargs)
        body = response.json()
    except (requests.RequestException, OSError, ValueError, TypeError):
        LOG.warning("Native profile delivery uncertain")
        return True
    if isinstance(body, dict) and body.get("ok") is True:
        return True
    if isinstance(body, dict) and body.get("ok") is False and body.get("error_code", response.status_code) in (400,404):
        return False
    return True
