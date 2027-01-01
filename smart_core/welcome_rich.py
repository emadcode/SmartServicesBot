"""Telegram native welcome message, with a compatibility fallback.
No customer data is embedded in banner assets; only the existing chat receives values.
"""
import json
import logging
from pathlib import Path
import re

import requests

LOG = logging.getLogger("SmartServicesBot")
TOKEN_RE = re.compile(r"^[0-9]+:[A-Za-z0-9_-]+$")


def build_welcome_message(*, lang, first_name, username, user_id, membership, balance, total_spent,
                          photo_media=None, count=None):
    """Structured Telegram Bot API 10.1+ table; strings are plain, never HTML."""
    ar = lang != "en"
    labels = (["اسم المستخدم", "رقم المعرف", "العضوية", "الرصيد", "إجمالي المشتريات"] if ar else
              ["Username", "User ID", "Membership", "Balance", "Total spent"])
    values = [str(username), str(user_id), str(membership), str(balance), str(total_spent)]
    # User-controlled values are literal rich text fields, not markup or links.
    cells = []
    for i, (label, value) in enumerate(zip(labels, values)):
        value_text = {"type": "code", "text": value} if i != 2 else value
        cells.append([
            {"text": label, "is_header": True, "align": "center"},
            {"text": value_text, "align": "left" if not ar or i != 2 else "right"},
        ])
    blocks = []
    if photo_media:
        blocks.append({"type": "photo", "photo": {"type": "photo", "media": photo_media}})
    greeting = ("أهلاً بك، " if ar else "Welcome, ") + str(first_name)
    blocks.extend([
        {"type": "heading", "size": 2, "text": greeting},
        {"type": "table", "is_bordered": True, "cells": cells},
        {"type": "paragraph", "text": {"type": "italic", "text":
            "اضغط على القيمة لنسخها." if ar else "Tap a value to copy it."}},
    ])
    if count is not None:
        blocks.append({"type": "paragraph", "text": (
            f"عدد العملاء: {count:,}" if ar else f"Customers: {count:,}"
        )})
    return {"blocks": blocks, "is_rtl": ar, "skip_entity_detection": True}


def send_native_welcome(token, chat_id, profile, markup, *, banner_path=None, photo_source=None,
                        edit_message_id=None, message_effect_id=None, post=None):
    """Send exactly once; return True for accepted/ambiguous, False for definite unsupported API.
    False permits the existing send_photo/send_message fallback; connection failures or
    timeouts are ambiguous so do not blindly send a duplicate.
    """
    if not TOKEN_RE.fullmatch(str(token or "")):
        return False
    try:
        cid = int(chat_id)
    except (TypeError, ValueError):
        return False
    if cid <= 0:
        return False  # Account information is private-chat only on the native path.
    method = "editMessageText" if edit_message_id else "sendRichMessage"
    path = Path(banner_path) if banner_path else None
    local = path is not None and path.is_file()
    media = "attach://welcome_banner" if local else str(photo_source or "") or None
    payload = {"chat_id": str(cid), "rich_message": json.dumps(
        build_welcome_message(photo_media=media, **profile), ensure_ascii=False),
        "reply_markup": markup.to_json()}
    if edit_message_id:
        payload["message_id"] = str(int(edit_message_id))
    elif message_effect_id:
        payload["message_effect_id"] = str(message_effect_id)
    send = post or requests.post
    url = "https://api.telegram.org/bot" + token + "/" + method
    try:
        if local:
            with path.open("rb") as f:
                response = send(url, data=payload, files={"welcome_banner": ("welcome.jpg", f, "image/jpeg")},
                                timeout=(5, 18), allow_redirects=False)
        else:
            response = send(url, data=payload, timeout=(5, 18), allow_redirects=False)
    except requests.ConnectTimeout:
        # No HTTP response, avoid retrying a potentially delivered request.
        LOG.warning("Native welcome connection timeout")
        return True
    except (requests.RequestException, OSError):
        LOG.warning("Native welcome delivery uncertain")
        return True
    try:
        body = response.json()
    except (ValueError, TypeError):
        LOG.warning("Native welcome API returned an unrecognized response")
        return True
    if isinstance(body, dict) and body.get("ok") is True:
        return True
    if isinstance(body, dict) and body.get("ok") is False:
        code = body.get("error_code", response.status_code)
        if code == 400 and "message is not modified" in str(body.get("description", "")).lower():
            return True
        # An explicit rejection of rich content/method allows a classic single message.
        if code in (400, 404):
            LOG.info("Native welcome unavailable; using classic presentation (HTTP %s)", code)
            return False
    LOG.warning("Native welcome not confirmed (HTTP %s)", response.status_code)
    return True
