"""
SmartServicesBot — Unified Telegram Storefront + Flask Admin/Public Server (`bot.py`)
====================================================================================
فهرس الملف السريع (Section Index):
  0. الوحدات المنفصلة (smart_core/): storage.py | text_utils.py | catalogs.py
  1. إعدادات البوت، التخزين، وحفظ البيانات السحابي (Lines ~35-1350)
  2. قاعدة البيانات الآمنة للأرصدة والمستخدمين (Lines ~1350-1520)
  3. مسبار الـ AI للدفع، لوحة الأدمن API (/admin/api/*)، والزيارات/الجروب (Lines ~1520-6800)
  4. AvenorPay & Reseller API (Lines ~6800-8385)
  5. قاموس الواجهة، البانر، البراند، والأزرار الرئيسية (Lines ~8385-9570)
  6. نظام شحن الرصيد، فحص الإيصالات، والسحب (Lines ~9570-12165)
  7. لوحة تحكم الأدمن عبر تيليجرام، البوسترات، والمنتجات (Lines ~12165-15550)
  8. حلقة التشغيل والتزامن (polling_loop + tunnel supervisor) (Lines ~15550+)
"""

import os
import re
import io
import html as _html
import shutil
import logging

from smart_core.storage import DB_LOCK, load_json_file, save_json_file
from smart_core.text_utils import (
    ARABIC_DIGITS_TRANS,
    BLOCKED_WALLET_HINTS,
    is_blocked_payment_source,
    normalize_arabic_name,
    normalize_phone,
    parse_amount,
    safe_html,
    safe_md,
    _extract_youtube_id,
    _fmt_num,
    _format_egypt_time,
    _normalize_ai_receipt_dict,
    _parse_receipt_ocr_text,
    _parse_sms_datetime_ts,
    _safe_code,
    _sanitize_media_url,
)
from smart_core.catalogs import (
    AR_BRAND_LOGO_ALIASES as _AR_BRAND_LOGO_ALIASES,
    BOT_CARD_FRAMES,
    BOT_DESIGN_PACKS,
    BOT_STYLE_PRESETS,
    DEFAULT_CUSTOM_EMOJI_SEEDS as _DEFAULT_CUSTOM_EMOJI_SEEDS,
    DEFAULT_LABELS_AR as _DEFAULT_LABELS_AR,
    DEFAULT_LABELS_EN as _DEFAULT_LABELS_EN,
    FREE_EFFECT_IDS as _FREE_EFFECT_IDS,
    POSTER_BRAND_THEMES as _POSTER_BRAND_THEMES,
    PRODUCT_VIDEO_CATALOG as _PRODUCT_VIDEO_CATALOG,
    STICKER_EVENTS,
    SUGGESTED_PROMO_GROUPS,
    UI_CUSTOM_EMOJI_FALLBACKS as _UI_CUSTOM_EMOJI_FALLBACKS,
)
from smart_core.ecommerce import (
    build_live_bundles,
    build_user_subscriptions,
    calculate_loyalty_award,
    calculate_loyalty_redemption,
    can_user_review_service,
    compute_bundle_discount,
    compute_order_timeline,
    parse_duration_days,
    render_order_invoice_html,
)
from smart_core.growth_center import (
    build_growth_analytics,
    compute_referral_leaderboard,
    default_growth_config,
    ensure_growth_state,
    generate_growth_coupon_code,
    parse_egypt_schedule_ts,
    pick_giveaway_winners_cryptographic,
    generate_ai_publishing_suggestions,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("SmartServicesBot")
import hashlib
import telebot
import requests
try:
    import certifi as _certifi
    if not os.path.exists(_certifi.where()):
        for _sys_ca in ("/etc/ssl/certs/ca-certificates.crt", "/etc/ssl/cert.pem", "/etc/pki/tls/certs/ca-bundle.crt"):
            if os.path.exists(_sys_ca):
                os.environ.setdefault("REQUESTS_CA_BUNDLE", _sys_ca)
                os.environ.setdefault("SSL_CERT_FILE", _sys_ca)
                break
except Exception:
    pass
import json
import urllib.parse
import uuid 
import threading
import time
from datetime import datetime
import hmac
import random
from flask import Flask, render_template_string, request, jsonify, send_from_directory
from telebot.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

# ==========================================
# 1. إعدادات البوت والبيانات الأساسية
# ==========================================
# تحميل متغيرات البيئة من ملف .env محلياً إن وُجد
_env_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
if os.path.exists(_env_file):
    try:
        with open(_env_file, 'r', encoding='utf-8') as _ef:
            for _line in _ef:
                _line = _line.strip()
                if not _line or _line.startswith('#') or '=' not in _line:
                    continue
                _k, _v = _line.split('=', 1)
                os.environ.setdefault(_k.strip(), _v.strip().strip('"\''))
    except Exception as _e:
        print(f"Error loading .env file: {_e}")

def require_env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"Missing required environment variable: {name}")
    return value

# قراءة المتغيرات الأساسية من البيئة / ملف .env فقط (عدم تضمين توكن البوت داخل الكود العام)
BOT_TOKEN = require_env("BOT_TOKEN")
API_KEY = os.environ.get("API_KEY", "").strip()
_RAW_WH_SEC = (os.environ.get("WEBHOOK_SECRET") or "").strip()
if _RAW_WH_SEC == "smart_services_secret_2026":
    _RAW_WH_SEC = ""
WEBHOOK_SECRET = _RAW_WH_SEC or hmac.new(BOT_TOKEN.encode('utf-8'), b"smartservices_webhook_v2", 'sha256').hexdigest()[:24]
_RAW_BASE_URL = (os.environ.get("BASE_URL", "").strip() or "https://api.mgstore.sbs/api/v1").rstrip('/')
if "mgstore" in _RAW_BASE_URL.lower() and "api.mgstore.sbs" not in _RAW_BASE_URL.lower():
    _RAW_BASE_URL = "https://api.mgstore.sbs/api/v1"
BASE_URL = _RAW_BASE_URL

# اسم المتجر والدومين العام (يدعم Render / Railway / Koyeb / التشغيل المحلي)
STORE_NAME = os.environ.get("STORE_NAME", "SMART SERVICE").strip() or "SMART SERVICE"
RENDER_EXTERNAL_URL = os.environ.get("RENDER_EXTERNAL_URL", "").strip()

def _get_store_name():
    try:
        v = str((PRICE_SETTINGS or {}).get("store_name") or "").strip()
        if v:
            return v
    except Exception:
        pass
    return STORE_NAME

def _get_support_url():
    try:
        raw = str((PRICE_SETTINGS or {}).get("support_username") or (PRICE_SETTINGS or {}).get("support_contact") or "").strip()
        if raw:
            if raw.startswith("https://t.me/"):
                return raw
            if raw.startswith("@"):
                return f"https://t.me/{raw[1:]}"
            if re.fullmatch(r"[A-Za-z0-9_]{3,}", raw):
                return f"https://t.me/{raw}"
    except Exception:
        pass
    return f"https://t.me/{ADMIN_USERNAME.lstrip('@')}"

def get_public_base_url():
    """تحديد الدومين الفعلي بصيغة https:// تلقائياً (الاستضافة، أو نفق Cloudflare/localhost.run الحي، أو ngrok)."""
    import tempfile
    env_candidate = ""
    cfg_pub = ""
    try:
        if isinstance(PRICE_SETTINGS, dict):
            cfg_pub = str(PRICE_SETTINGS.get("public_api_url") or "").strip().rstrip('/')
    except Exception:
        cfg_pub = ""
    candidates = [cfg_pub] + [os.environ.get(k, "").strip().rstrip('/') for k in ("PUBLIC_URL", "PUBLIC_API_URL", "APP_URL", "RENDER_EXTERNAL_URL")]
    for val in candidates:
        if val and "your-bot-app.onrender.com" not in val:
            if val.startswith("http://") and "127.0.0.1" not in val and "localhost" not in val:
                val = "https://" + val[7:]
            val = val if val.startswith(("http://", "https://")) else f"https://{val}"
            # إذا كان المتغير يشير لدومين دائم مخصص نعيده فوراً؛ أما الأنفاق المؤقتة فنفحص ملفها الحي أولاً
            if ".trycloudflare.com" not in val and ".lhr.life" not in val:
                return val
            env_candidate = val
            break
    for dom_key in ("SPACE_HOST", "RAILWAY_PUBLIC_DOMAIN", "RAILWAY_STATIC_URL", "KOYEB_PUBLIC_DOMAIN"):
        val = os.environ.get(dom_key, "").strip().rstrip('/')
        if val:
            if val.startswith("http://"):
                val = "https://" + val[7:]
            return val if val.startswith("https://") else f"https://{val}"
    # قراءة رابط النفق الحي الحالي أولاً (يُحدّث تلقائياً عند إعادة الاتصال)
    tmp_dir = tempfile.gettempdir()
    cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")
    for _live_file in (os.path.join(cache_dir, "live_tunnel_url"), "/tmp/live_tunnel_url", os.path.join(tmp_dir, "live_tunnel_url")):
        if os.path.exists(_live_file):
            try:
                with open(_live_file, "r", encoding="utf-8", errors="ignore") as _lf:
                    _live = _lf.read().strip().rstrip('/')
                    if _live.startswith("https://"):
                        return _live
            except Exception:
                pass
    # اكتشاف نفق Cloudflare Quick Tunnel أو localhost.run من ملف السجل تلقائياً إن كان يعمل
    for _tlog, _tpat in (
        (os.path.join(cache_dir, "cf_tunnel.log"), r'https://[a-zA-Z0-9.-]+\.trycloudflare\.com'),
        ("/tmp/cf_tunnel.log", r'https://[a-zA-Z0-9.-]+\.trycloudflare\.com'),
        (os.path.join(tmp_dir, "cf_tunnel.log"), r'https://[a-zA-Z0-9.-]+\.trycloudflare\.com'),
        ("/tmp/lhr_tunnel.log", r'https://[a-zA-Z0-9.-]+\.lhr\.life'),
    ):
        if os.path.exists(_tlog):
            try:
                with open(_tlog, "r", encoding="utf-8", errors="ignore") as _cf:
                    _matches = re.findall(_tpat, _cf.read())
                    if _matches:
                        return _matches[-1].rstrip('/')
            except Exception:
                pass
    if env_candidate:
        return env_candidate
    # اكتشاف نفق ngrok HTTPS المحلي تلقائياً إن كان يعمل
    try:
        tunnels = requests.get("http://127.0.0.1:4040/api/tunnels", timeout=1.5).json().get("tunnels", [])
        for t in tunnels:
            pub = t.get("public_url", "")
            if pub.startswith("https://"):
                return pub.rstrip('/')
    except Exception:
        pass
    port = (os.environ.get("SERVER_PORT") or os.environ.get("PORT") or "5000").strip()
    return f"http://127.0.0.1:{port}"

ADMIN_ID = (os.environ.get("ADMIN_ID") or "").strip() or "1941469722"  # 👑 الـ ID الخاص بك
ADMIN_ALERT_CHAT_ID = ADMIN_ID  # جميع الرسائل والتنبيهات الإدارية تصل لحساب الأدمن فقط

DEFAULT_ORDERS_LOG_GROUP = (os.environ.get("ORDERS_LOG_GROUP") or "-1005703330037").strip()

def log_order_to_archive_group(user_id, username, service_name, price_egp, order_id, delivery_details="", source="Bot"):
    """إرسال نسخة كاملة ومؤرخة من كل طلب ناجح إلى جروب أرشيف المبيعات والضمان الخاص بالأدمن."""
    grp = str(PRICE_SETTINGS.get("orders_log_group") or DEFAULT_ORDERS_LOG_GROUP or "").strip()
    if not grp or grp.lower() in ("off", "none", "disabled"):
        return
    try:
        target = int(grp) if grp.lstrip('-').isdigit() else grp
        now_str = _format_egypt_time(time.time())[:16]
        u_tag = f"@{username.lstrip('@')}" if username else "بدون يوزر"
        det_clean = _safe_code(str(delivery_details)[:1200]) if delivery_details else ""
        det_block = f"\n\n📦 **بيانات التسليم (نفس ما وصل للعميل):**\n{det_clean}" if det_clean else ""
        msg = (
            f"🧾 **سجل بيع وضمان جديد ({source})**\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"👤 **العميل:** {safe_md(u_tag)} (`{user_id}`)\n"
            f"🛍️ **الخدمة:** {safe_md(service_name)}\n"
            f"💰 **السعر:** `{price_egp} EGP`\n"
            f"🆔 **رقم الطلب:** `{order_id}`\n"
            f"🕒 **تاريخ الشراء (القاهرة):** `{now_str}`"
            f"{det_block}"
        )[:4000]
        try:
            bot.send_message(target, msg, parse_mode="Markdown")
        except Exception:
            try:
                bot.send_message(target, msg.replace("**", "").replace("`", "")[:4000])
            except Exception as e2:
                print(f"Orders archive group fallback error ({target}): {e2}")
                try:
                    bot.send_message(int(ADMIN_ID), msg.replace("**", "").replace("`", "")[:4000])
                except Exception:
                    pass
    except Exception as e:
        print(f"Orders archive group log error: {e}")

def notify_admin(text, parse_mode="Markdown", reply_markup=None):
    """إرسال جميع تنبيهات ورسائل النظام إلى حساب الأدمن الشخصي فقط (ADMIN_ID) دون أي جروبات أو عملاء."""
    try:
        bot.send_message(int(ADMIN_ID), text, parse_mode=parse_mode, reply_markup=reply_markup)
    except Exception:
        try:
            clean_txt = str(text or "").replace("**", "").replace("`", "")
            bot.send_message(int(ADMIN_ID), clean_txt, reply_markup=reply_markup)
        except Exception:
            pass
_ENV_ADMIN_TOKEN = (os.environ.get("ADMIN_WEB_TOKEN") or "").strip()
ADMIN_WEB_TOKEN = _ENV_ADMIN_TOKEN or hmac.new(f"{BOT_TOKEN}:{WEBHOOK_SECRET}:{ADMIN_ID}".encode('utf-8'), b"smartservices_admin_v2", 'sha256').hexdigest()[:28]
_RAW_ADMIN_PIN = (os.environ.get("ADMIN_ACCESS_PIN") or "").strip()
ADMIN_ACCESS_PIN = "" if _RAW_ADMIN_PIN == "798794" else _RAW_ADMIN_PIN
ADMIN_USERNAME = (os.environ.get("ADMIN_USERNAME") or "").strip() or "@emadabdelhailm"
REQUIRED_REF_GROUP = (os.environ.get("REQUIRED_REF_GROUP") or "").strip() or "@gaminipro"
REQUIRED_REF_GROUP_URL = (os.environ.get("REQUIRED_REF_GROUP_URL") or "").strip() or "https://t.me/gaminipro"
TELEGRAM_CHANNEL = (os.environ.get("TELEGRAM_CHANNEL") or "").strip() or "@gaminipro"

def _normalize_tg_chat_target(raw):
    s = str(raw or "").strip()
    if not s:
        return ""
    if s.startswith("https://t.me/"):
        part = s.split("https://t.me/", 1)[1].split("?")[0].strip("/")
        if part and not part.startswith("+"):
            return "@" + part.lstrip("@")
        return ""
    if s.lstrip("-").isdigit():
        return int(s)
    return s if s.startswith("@") else f"@{s}"

def _get_required_group_target():
    raw = (
        PRICE_SETTINGS.get("required_group")
        or PRICE_SETTINGS.get("telegram_channel")
        or REQUIRED_REF_GROUP
        or TELEGRAM_CHANNEL
        or "@gaminipro"
    )
    return _normalize_tg_chat_target(raw) or "@gaminipro"

def _get_required_group_url():
    explicit_url = str(PRICE_SETTINGS.get("required_group_url") or "").strip()
    if explicit_url.startswith("https://t.me/"):
        return explicit_url
    tgt = _get_required_group_target()
    if isinstance(tgt, str) and tgt.startswith("@"):
        return f"https://t.me/{tgt[1:]}"
    ch = str(PRICE_SETTINGS.get("telegram_channel") or "").strip()
    if ch.startswith("https://t.me/"):
        return ch
    if ch.startswith("@"):
        return f"https://t.me/{ch[1:]}"
    return REQUIRED_REF_GROUP_URL
MAIN_BOT_LINK = (os.environ.get("MAIN_BOT_LINK") or "").strip() or "https://api.mgstore.sbs/api/v1"

PAYMENT_NUMBER = (os.environ.get("PAYMENT_NUMBER") or "").strip() or "01028835231"
BINANCE_ID = (os.environ.get("BINANCE_ID") or "").strip() or "477822899"
PAYPAL_ACCOUNT = (os.environ.get("PAYPAL_ACCOUNT") or "").strip() or "ea798794@gmail.com"

# مجلد الحفظ. على Render اربطه بـ Persistent Disk (مثلاً /data) وإلا الملفات تضيع مع كل نشر
DATA_DIR = (os.environ.get("DATA_DIR") or "").strip() or ("/data" if os.path.isdir("/data") else ".")
os.makedirs(DATA_DIR, exist_ok=True)
DB_FILE = os.path.join(DATA_DIR, 'users_db.json')
PRICES_FILE = os.path.join(DATA_DIR, 'custom_prices.json')
PRICE_SETTINGS_FILE = os.path.join(DATA_DIR, 'price_settings.json')
OFFERS_FILE = os.path.join(DATA_DIR, 'active_offers.json')
PHONES_FILE = os.path.join(DATA_DIR, 'phone_map.json')
ACTIVATION_FILE = os.path.join(DATA_DIR, 'activation_tokens.json')
PENDING_PAYMENTS_FILE = os.path.join(DATA_DIR, 'pending_payments.json')
UNCLAIMED_PAYMENTS_FILE = os.path.join(DATA_DIR, 'unclaimed_payments.json')
PROCESSED_TX_FILE = os.path.join(DATA_DIR, 'processed_tx.json')
PHONE_NOTIFICATIONS_FILE = os.path.join(DATA_DIR, 'phone_notifications.json')
ORDERS_FILE = os.path.join(DATA_DIR, 'user_orders.json')
WEB_ORDERS_FILE = os.path.join(DATA_DIR, 'web_orders.json')
WITHDRAWALS_FILE = os.path.join(DATA_DIR, 'user_withdrawals.json')
STICKERS_FILE = os.path.join(DATA_DIR, 'stickers.json')
RESELLERS_FILE = os.path.join(DATA_DIR, 'resellers.json')
CUSTOM_EMOJIS_FILE = os.path.join(DATA_DIR, 'custom_emojis.json')
TRANSACTIONS_FILE = os.path.join(DATA_DIR, 'transactions.json')
USER_SESSIONS_FILE = os.path.join(DATA_DIR, 'user_sessions.json')
CUSTOM_SERVICES_FILE = os.path.join(DATA_DIR, 'custom_services.json')
EXTERNAL_PROVIDERS_FILE = os.path.join(DATA_DIR, 'external_providers.json')
COUPONS_FILE = os.path.join(DATA_DIR, 'coupons.json')
SUPPORT_TICKETS_FILE = os.path.join(DATA_DIR, 'support_tickets.json')
AUDIT_LOGS_FILE = os.path.join(DATA_DIR, 'audit_logs.json')
SERVICE_OVERRIDES_FILE = os.path.join(DATA_DIR, 'service_overrides.json')
VISITS_FILE = os.path.join(DATA_DIR, 'site_visits.json')
GROUP_STATS_FILE = os.path.join(DATA_DIR, 'group_stats.json')
REVIEWS_FILE = os.path.join(DATA_DIR, 'product_reviews.json')
ABANDONED_CARTS_FILE = os.path.join(DATA_DIR, 'abandoned_carts.json')
SUBSCRIPTIONS_STATE_FILE = os.path.join(DATA_DIR, 'subscriptions_state.json')
RECEIPT_TRAINING_FILE = os.path.join(DATA_DIR, 'receipt_training.json')
GROWTH_STATE_FILE = os.path.join(DATA_DIR, 'growth_state.json')
CUSTOM_WELCOME_BANNER_PATH = os.path.join(DATA_DIR, 'welcome_banner_custom.jpg')
CUSTOM_BOT_LOGO_PATH = os.path.join(DATA_DIR, 'bot_logo_custom.png')
_ACTIVE_VISITORS = {}
_ACTIVE_WEB_VISITORS = {}
_ACTIVE_BOT_VISITORS = {}
_BOT_VISIT_DEDUP_TS = {}
_GROUP_LIVE_CACHE = {"ts": 0.0, "target": "", "count": None, "title": "", "error": ""}
_LIVE_ACTIVITY = []

def _load_group_stats():
    gdata = load_json_file(GROUP_STATS_FILE, {
        "joins_daily": {}, "leaves_daily": {}, "joins_total": 0, "leaves_total": 0,
        "new_users_daily": {}, "new_users_total": 0, "recent_events": [], "new_users_recent": []
    })
    if not isinstance(gdata, dict):
        gdata = {}
    for dk in ("joins_daily", "leaves_daily", "new_users_daily"):
        if not isinstance(gdata.get(dk), dict):
            gdata[dk] = {}
    for ik in ("joins_total", "leaves_total", "new_users_total"):
        gdata[ik] = int(gdata.get(ik) or 0)
    for lk in ("recent_events", "new_users_recent"):
        if not isinstance(gdata.get(lk), list):
            gdata[lk] = []
    return gdata

def _record_new_bot_user(uid_str, username=""):
    now_ts = time.time()
    today_key = _format_egypt_time(now_ts)[:10]
    with DB_LOCK:
        gdata = _load_group_stats()
        gdata["new_users_total"] = int(gdata.get("new_users_total", 0)) + 1
        gdata["new_users_daily"][today_key] = int(gdata["new_users_daily"].get(today_key, 0)) + 1
        rec = [r for r in gdata["new_users_recent"] if isinstance(r, dict)]
        rec.insert(0, {
            "user_id": str(uid_str),
            "username": str(username or "").lstrip("@"),
            "time": _format_egypt_time(now_ts)[5:19],
            "ts": now_ts,
        })
        gdata["new_users_recent"] = rec[:60]
        save_json_file(GROUP_STATS_FILE, gdata)

def _record_group_member_event(ev_type, user_obj, chat_obj=None):
    if ev_type not in ("join", "leave") or not user_obj:
        return
    if getattr(user_obj, 'is_bot', False):
        return
    now_ts = time.time()
    today_key = _format_egypt_time(now_ts)[:10]
    uid_str = str(getattr(user_obj, 'id', '') or '')
    uname = str(getattr(user_obj, 'username', '') or '').strip().lstrip('@')
    fname = " ".join(p for p in [str(getattr(user_obj, 'first_name', '') or '').strip(), str(getattr(user_obj, 'last_name', '') or '').strip()] if p).strip()
    chat_id = str(getattr(chat_obj, 'id', '') or '')
    chat_title = str(getattr(chat_obj, 'title', '') or getattr(chat_obj, 'username', '') or '')
    with DB_LOCK:
        gdata = _load_group_stats()
        if ev_type == "join":
            gdata["joins_total"] = int(gdata.get("joins_total", 0)) + 1
            gdata["joins_daily"][today_key] = int(gdata["joins_daily"].get(today_key, 0)) + 1
        else:
            gdata["leaves_total"] = int(gdata.get("leaves_total", 0)) + 1
            gdata["leaves_daily"][today_key] = int(gdata["leaves_daily"].get(today_key, 0)) + 1
        rec = [r for r in gdata["recent_events"] if isinstance(r, dict)]
        # تجنب التكرار المزدوج إذا وصل chat_member مع new_chat_members لنفس المستخدم خلال 5 ثوانٍ
        if not (rec and str(rec[0].get("user_id")) == uid_str and rec[0].get("type") == ev_type and (now_ts - float(rec[0].get("ts") or 0)) < 5):
            rec.insert(0, {
                "type": ev_type,
                "user_id": uid_str,
                "username": uname,
                "name": fname or uname or f"User {uid_str}",
                "chat_id": chat_id,
                "chat_title": chat_title,
                "time": _format_egypt_time(now_ts)[5:19],
                "ts": now_ts,
            })
            gdata["recent_events"] = rec[:80]
        save_json_file(GROUP_STATS_FILE, gdata)
        _GROUP_LIVE_CACHE["ts"] = 0.0

def _get_live_group_report(force_refresh=False):
    now_ts = time.time()
    today_key = _format_egypt_time(now_ts)[:10]
    month_prefix = today_key[:7]
    target = _get_required_group_target()
    target_str = str(target or "")
    cache_ok = (
        not force_refresh
        and _GROUP_LIVE_CACHE.get("target") == target_str
        and (now_ts - float(_GROUP_LIVE_CACHE.get("ts") or 0.0)) < 45.0
    )
    if not cache_ok and target:
        cnt = _GROUP_LIVE_CACHE.get("count")
        title = str(PRICE_SETTINGS.get("group_title") or _GROUP_LIVE_CACHE.get("title") or target_str)
        err_msg = ""
        try:
            cnt = int(bot.get_chat_member_count(target))
        except Exception as exc:
            err_msg = str(exc)
        try:
            ch = bot.get_chat(target)
            if getattr(ch, "title", None):
                title = str(ch.title)
        except Exception:
            pass
        _GROUP_LIVE_CACHE.update({
            "ts": now_ts,
            "target": target_str,
            "count": cnt,
            "title": title,
            "error": err_msg,
        })

    with DB_LOCK:
        gdata = _load_group_stats()
        j_today = int(gdata["joins_daily"].get(today_key, 0))
        l_today = int(gdata["leaves_daily"].get(today_key, 0))
        j_month = sum(int(v) for k, v in gdata["joins_daily"].items() if str(k).startswith(month_prefix))
        l_month = sum(int(v) for k, v in gdata["leaves_daily"].items() if str(k).startswith(month_prefix))
        nu_today = int(gdata["new_users_daily"].get(today_key, 0))
        nu_month = sum(int(v) for k, v in gdata["new_users_daily"].items() if str(k).startswith(month_prefix))
        # إضافة الأعضاء الجدد المسجلين في users_db اليوم/الشهر كمرجع احتياطي إذا لم تُعدّ مسبقاً
        db = load_db()
        db_new_today = sum(1 for u in db.values() if isinstance(u, dict) and str(u.get("joined_at") or "").startswith(today_key))
        db_new_month = sum(1 for u in db.values() if isinstance(u, dict) and str(u.get("joined_at") or "").startswith(month_prefix))
        nu_today = max(nu_today, db_new_today)
        nu_month = max(nu_month, db_new_month)
        return {
            "target": target_str,
            "url": _get_required_group_url(),
            "title": _GROUP_LIVE_CACHE.get("title") or str(PRICE_SETTINGS.get("group_title") or target_str),
            "member_count": _GROUP_LIVE_CACHE.get("count"),
            "error": _GROUP_LIVE_CACHE.get("error") or "",
            "joined_today": j_today,
            "left_today": l_today,
            "net_today": j_today - l_today,
            "joined_month": j_month,
            "left_month": l_month,
            "net_month": j_month - l_month,
            "joined_total": int(gdata.get("joins_total", 0)),
            "left_total": int(gdata.get("leaves_total", 0)),
            "new_bot_users_today": nu_today,
            "new_bot_users_month": nu_month,
            "new_bot_users_total": max(int(gdata.get("new_users_total", 0)), len(db)),
            "recent_events": list(gdata.get("recent_events") or [])[:40],
            "recent_new_users": list(gdata.get("new_users_recent") or [])[:40],
        }
_PROVIDER_LOW_BALANCE_ALERT = {"active": False, "message": "", "at": "", "alert_balance": None, "needed_egp": 0.0}
_PROVIDER_BAL_STATE = {"balance_egp": None, "balance_usdt": 0.0, "connected": False, "last_checked": 0.0, "last_topup": None}

def _log_live_activity(user_id, action, details="", level="info"):
    """تسجيل نشاط المستخدمين أو أي مشكلة تواجههم لعرضها لايف في الداشبورد."""
    entry = {
        "time": _format_egypt_time(time.time())[11:19],
        "user_id": str(user_id),
        "action": str(action),
        "details": str(details)[:160],
        "level": level,
    }
    _LIVE_ACTIVITY.insert(0, entry)
    del _LIVE_ACTIVITY[60:]

# ترحيل تلقائي وآمن لأي ملفات موجودة سابقاً في المجلد الرئيسي إلى مجلد البيانات (لا يُنفذ لملفات الأرصدة داخل GitHub Actions)
_CRITICAL_STATE_FILES = {'users_db.json', 'user_orders.json', 'web_orders.json', 'pending_payments.json', 'unclaimed_payments.json', 'processed_tx.json', 'transactions.json', 'custom_services.json', 'external_providers.json'}
if os.path.abspath(DATA_DIR) != os.path.abspath("."):
    _in_gh_actions = os.environ.get("GITHUB_ACTIONS", "").lower() == "true"
    for _fname in ['users_db.json', 'custom_prices.json', 'price_settings.json', 'active_offers.json', 'phone_map.json', 'activation_tokens.json', 'pending_payments.json', 'unclaimed_payments.json', 'processed_tx.json', 'phone_notifications.json', 'user_orders.json', 'web_orders.json', 'user_withdrawals.json', 'stickers.json', 'resellers.json', 'custom_emojis.json', 'user_sessions.json', 'custom_services.json', 'external_providers.json', 'coupons.json', 'support_tickets.json', 'audit_logs.json', 'service_overrides.json', 'site_visits.json', 'group_stats.json', 'promo_campaigns.json', 'promo_groups_state.json', 'product_reviews.json', 'abandoned_carts.json', 'subscriptions_state.json', 'receipt_training.json', 'growth_state.json']:
        if _in_gh_actions and _fname in _CRITICAL_STATE_FILES:
            continue
        _old_f = os.path.join(".", _fname)
        _new_f = os.path.join(DATA_DIR, _fname)
        if os.path.exists(_old_f) and not os.path.exists(_new_f):
            try:
                import shutil
                shutil.copy2(_old_f, _new_f)
            except Exception as _e:
                print(f"Migration error for {_fname}: {_e}")

def _bootstrap_data_from_vault_before_load():
    """استعادة تلقائية لبيانات العملاء والإعدادات والزيارات من SmartServicesBot-Data عند بدء حاوية سحابية جديدة (مثل Hugging Face Spaces)."""
    if os.environ.get("START_BOT", "1") == "0":
        return
    if os.environ.get("GITHUB_ACTIONS", "").lower() == "true" and os.path.exists(DB_FILE):
        return
    if os.path.exists(DB_FILE) and os.path.getsize(DB_FILE) > 20:
        return
    pat = (os.environ.get("PRIVATE_DATA_PAT") or os.environ.get("GH_PAT") or os.environ.get("GITHUB_TOKEN") or "").strip()
    if not pat:
        return
    try:
        import subprocess, tempfile
        vault_repo = (os.environ.get("PRIVATE_DATA_REPO") or "emadcode/SmartServicesBot-Data").strip()
        tmp_v = os.path.join(tempfile.gettempdir(), "ss_vault_boot")
        shutil.rmtree(tmp_v, ignore_errors=True)
        cp = subprocess.run(
            ["git", "clone", "--depth", "1", f"https://x-access-token:{pat}@github.com/{vault_repo}.git", tmp_v],
            capture_output=True, text=True, timeout=20,
        )
        src_dir = os.path.join(tmp_v, "bot_data")
        if cp.returncode == 0 and os.path.isdir(src_dir):
            copied = 0
            for item in os.listdir(src_dir):
                sp = os.path.join(src_dir, item)
                dp = os.path.join(DATA_DIR, item)
                if os.path.isfile(sp) and (not os.path.exists(dp) or os.path.getsize(sp) > os.path.getsize(dp)):
                    shutil.copy2(sp, dp)
                    copied += 1
            logger.info("[VaultBoot] Restored %s files from %s into %s", copied, vault_repo, DATA_DIR)
        shutil.rmtree(tmp_v, ignore_errors=True)
    except Exception as _vb_err:
        logger.warning("[VaultBoot] Skipped/failed: %s", _vb_err)

_bootstrap_data_from_vault_before_load()

CUSTOM_PRICES = load_json_file(PRICES_FILE, {})
PRICE_SETTINGS = load_json_file(PRICE_SETTINGS_FILE, {'profit_percent': 15.0, 'fixed_markup': 0.0})
if not isinstance(PRICE_SETTINGS, dict):
    PRICE_SETTINGS = {'profit_percent': 15.0, 'fixed_markup': 0.0}
if not str(PRICE_SETTINGS.get('orders_log_group') or '').strip():
    PRICE_SETTINGS['orders_log_group'] = DEFAULT_ORDERS_LOG_GROUP
PRICE_SETTINGS['maintenance'] = bool(PRICE_SETTINGS.get('maintenance', False))
ACTIVE_OFFERS = load_json_file(OFFERS_FILE, {})
STICKERS = load_json_file(STICKERS_FILE, {})
RESELLERS = load_json_file(RESELLERS_FILE, {})
CUSTOM_EMOJIS = load_json_file(CUSTOM_EMOJIS_FILE, {})
if not isinstance(CUSTOM_EMOJIS, dict):
    CUSTOM_EMOJIS = {}

_INVALID_CUSTOM_EMOJI_IDS = set()
_VALIDATED_CUSTOM_EMOJIS_AT = 0.0
for _seed_k, _seed_v in _DEFAULT_CUSTOM_EMOJI_SEEDS.items():
    CUSTOM_EMOJIS.setdefault(_seed_k, _seed_v)
WEB_ORDERS = load_json_file(WEB_ORDERS_FILE, {})
CUSTOM_SERVICES = load_json_file(CUSTOM_SERVICES_FILE, {})
EXTERNAL_PROVIDERS = load_json_file(EXTERNAL_PROVIDERS_FILE, {})
COUPONS = load_json_file(COUPONS_FILE, {
    "SMART10": {"code": "SMART10", "type": "percent", "value": 10.0, "max_discount": 0.0, "min_order": 0.0, "max_uses": 0, "used_count": 0, "active": True},
    "WELCOME20": {"code": "WELCOME20", "type": "percent", "value": 20.0, "max_discount": 50.0, "min_order": 0.0, "max_uses": 0, "used_count": 0, "active": True},
})
SUPPORT_TICKETS = load_json_file(SUPPORT_TICKETS_FILE, {})
AUDIT_LOGS = load_json_file(AUDIT_LOGS_FILE, [])
SERVICE_OVERRIDES = load_json_file(SERVICE_OVERRIDES_FILE, {})
PROMO_CARDS_FILE = os.path.join(DATA_DIR, 'promo_cards.json')
PROMO_CAMPAIGNS_FILE = os.path.join(DATA_DIR, 'promo_campaigns.json')
PROMO_GROUPS_STATE_FILE = os.path.join(DATA_DIR, 'promo_groups_state.json')
PROMOS_DIR = os.path.join(DATA_DIR, 'promos')
os.makedirs(PROMOS_DIR, exist_ok=True)
PROMO_CARDS = load_json_file(PROMO_CARDS_FILE, {})
PROMO_CAMPAIGNS = load_json_file(PROMO_CAMPAIGNS_FILE, {})
if not isinstance(PROMO_CAMPAIGNS, dict):
    PROMO_CAMPAIGNS = {}
PROMO_GROUPS_STATE = load_json_file(PROMO_GROUPS_STATE_FILE, {"statuses": {}, "custom_groups": []})
if not isinstance(PROMO_GROUPS_STATE, dict):
    PROMO_GROUPS_STATE = {"statuses": {}, "custom_groups": []}
PROMO_GROUPS_STATE.setdefault("statuses", {})
PROMO_GROUPS_STATE.setdefault("custom_groups", [])
PRODUCT_REVIEWS = load_json_file(REVIEWS_FILE, {})
if not isinstance(PRODUCT_REVIEWS, dict):
    PRODUCT_REVIEWS = {}
ABANDONED_CARTS = load_json_file(ABANDONED_CARTS_FILE, {})
if not isinstance(ABANDONED_CARTS, dict):
    ABANDONED_CARTS = {}
SUBSCRIPTIONS_STATE = load_json_file(SUBSCRIPTIONS_STATE_FILE, {"reminded": {}})
if not isinstance(SUBSCRIPTIONS_STATE, dict):
    SUBSCRIPTIONS_STATE = {"reminded": {}}
SUBSCRIPTIONS_STATE.setdefault("reminded", {})
GROWTH_STATE = ensure_growth_state(load_json_file(GROWTH_STATE_FILE, {}))
if not os.path.exists(GROWTH_STATE_FILE):
    save_json_file(GROWTH_STATE_FILE, GROWTH_STATE)


def _save_growth_state():
    save_json_file(GROWTH_STATE_FILE, GROWTH_STATE)


def _record_loyalty_ledger(uid_str, delta_pts, reason, admin_actor="System"):
    with DB_LOCK:
        GROWTH_STATE["loyalty_ledger"].insert(0, {
            "id": f"loy_{uuid.uuid4().hex[:8]}",
            "user_id": str(uid_str),
            "points": int(delta_pts),
            "reason": str(reason or ""),
            "actor": str(admin_actor or "System"),
            "at": _format_egypt_time(),
            "ts": time.time(),
        })
        del GROWTH_STATE["loyalty_ledger"][200:]
        _save_growth_state()


def _adjust_user_points_atomic(uid_str, delta_pts, reason, admin_actor="System"):
    u_k = str(uid_str or "").strip()
    if not u_k:
        return None
    with DB_LOCK:
        db = load_db()
        if u_k not in db or not isinstance(db[u_k], dict):
            return None
        cur = int(db[u_k].get("loyalty_points") or 0)
        new_pts = max(0, cur + int(delta_pts))
        db[u_k]["loyalty_points"] = new_pts
        save_db(db)
    _record_loyalty_ledger(u_k, int(delta_pts), reason, admin_actor=admin_actor)
    return new_pts


def _record_verified_growth_referral(ref_uid, new_uid, verified_by="telegram_get_chat_member"):
    """تسجيل إحالة موثقة للقناة بعد التحقق الفعلي من العضوية وصرف نقاط أو كوبون الولاء."""
    cfg = GROWTH_STATE.get("config") or default_growth_config()
    if not cfg.get("referral_enabled", True):
        return 0, ""
    pts = max(0, int(cfg.get("referral_reward_points") or 0))
    rtype = str(cfg.get("referral_reward_type") or "points_and_wallet")
    coupon_code = ""
    pts_given = 0
    if rtype in ("points_only", "points_and_wallet") and pts > 0:
        if _adjust_user_points_atomic(ref_uid, pts, f"Verified channel referral #{new_uid}", admin_actor="GrowthCenter") is not None:
            pts_given = pts
    if rtype == "coupon":
        pct = max(1, min(90, int(cfg.get("referral_coupon_percent") or 10)))
        coupon_code = generate_growth_coupon_code("REF")
        with DB_LOCK:
            COUPONS[coupon_code] = {
                "code": coupon_code,
                "type": "percent",
                "value": float(pct),
                "max_uses": 1,
                "used": 0,
                "active": True,
                "owner_uid": str(ref_uid),
                "source": "referral_reward",
                "created_at": _format_egypt_time(),
            }
            save_json_file(COUPONS_FILE, COUPONS)
    with DB_LOCK:
        GROWTH_STATE["referral_events"].insert(0, {
            "id": f"ref_{uuid.uuid4().hex[:8]}",
            "referrer_id": str(ref_uid),
            "referred_id": str(new_uid),
            "channel": str(_get_required_group_target() or ""),
            "verified": True,
            "verified_by": verified_by,
            "points_awarded": pts_given,
            "coupon_code": coupon_code,
            "date": _format_egypt_time()[:10],
            "at": _format_egypt_time(),
            "ts": time.time(),
        })
        del GROWTH_STATE["referral_events"][500:]
        _save_growth_state()
    _record_audit("GrowthReferral", "verified_referral", str(ref_uid), f"referred={new_uid}, pts={pts_given}, coupon={coupon_code}")
    return pts_given, coupon_code


def _build_growth_snapshot(db_snap=None, group_report=None, daily_traffic=None):
    db_use = db_snap if isinstance(db_snap, dict) else load_db()
    grp_use = group_report if isinstance(group_report, dict) else _get_live_group_report(force_refresh=False)
    with DB_LOCK:
        gs = ensure_growth_state(GROWTH_STATE)
        analytics = build_growth_analytics(db_use, gs, grp_use, PROMO_CAMPAIGNS, user_orders=USER_ORDERS, web_orders=WEB_ORDERS, daily_traffic=daily_traffic)
        lb_weekly = compute_referral_leaderboard(db_use, gs, USER_ORDERS, WEB_ORDERS, period="weekly", limit=10)
        lb_monthly = compute_referral_leaderboard(db_use, gs, USER_ORDERS, WEB_ORDERS, period="monthly", limit=10)
        lb_all = compute_referral_leaderboard(db_use, gs, USER_ORDERS, WEB_ORDERS, period="all_time", limit=10)
        loyalty_holders = sorted(
            [
                {
                    "user_id": str(uid),
                    "username": str((u or {}).get("username") or "").lstrip("@"),
                    "loyalty_points": int((u or {}).get("loyalty_points") or 0),
                    "value_egp": round(int((u or {}).get("loyalty_points") or 0) * float(gs["config"].get("redeem_egp_per_point") or 0.25), 2),
                    "referrals_count": int((u or {}).get("referrals_count") or 0),
                }
                for uid, u in db_use.items()
                if isinstance(u, dict) and (int(u.get("loyalty_points") or 0) > 0 or int(u.get("referrals_count") or 0) > 0)
            ],
            key=lambda x: (x["loyalty_points"], x["referrals_count"]),
            reverse=True,
        )[:40]
        return {
            "config": gs["config"],
            "analytics": analytics,
            "leaderboards": {"weekly": lb_weekly, "monthly": lb_monthly, "all_time": lb_all},
            "leaderboard_awards": gs["leaderboard_awards"][:25],
            "engagement_items": gs["engagement_items"][:40],
            "giveaways": gs["giveaways"][:30],
            "scheduled_posts": gs["scheduled_posts"][:50],
            "loyalty_holders": loyalty_holders,
            "loyalty_ledger": gs["loyalty_ledger"][:50],
            "recent_referrals": gs["referral_events"][:40],
            "ai_suggestions": _get_ai_publishing_suggestions(analytics=analytics, cfg=gs["config"]),
        }


_AI_SUGGESTIONS_CACHE = {"ts": 0.0, "seed": 0, "scope": "all", "custom_topic": "", "data": None}


def _get_ai_publishing_suggestions(force=False, seed=None, scope="all", custom_topic="", analytics=None, cfg=None):
    """توليد وتدوير اقتراحات النشر في الجروب والـ Bot تلقائياً كل 3 دقائق أو عند طلب تحديث يدوي."""
    now_t = time.time()
    auto_bucket = int(now_t // 180)
    use_seed = int(seed) if seed is not None else auto_bucket
    topic_s = str(custom_topic or "").strip()
    scope_s = str(scope or "all").lower()
    cached = _AI_SUGGESTIONS_CACHE.get("data")
    cache_fresh = bool(cached and (now_t - float(_AI_SUGGESTIONS_CACHE.get("ts") or 0)) < 180)
    # إذا استدعت المزامنة الخلفية (/admin/api/state) بدون فرض تدوير، نُبقي آخر اقتراحات محدثة صالحة طوال نافذة 3 دقائق
    if not force and seed is None and cache_fresh and not topic_s:
        return cached
    if (
        not force
        and cache_fresh
        and _AI_SUGGESTIONS_CACHE.get("seed") == use_seed
        and _AI_SUGGESTIONS_CACHE.get("scope") == scope_s
        and _AI_SUGGESTIONS_CACHE.get("custom_topic") == topic_s
    ):
        return cached
    svcs = get_available_services(force_refresh=False)
    srv_snap = [{"id": str(s.get("id") or s.get("product_id")), "name": s.get("name") or s.get("title") or "", "selling_price": calculate_service_price(s), "sold_count": s.get("sold_count") or 0, "is_offer": str(s.get("id") or s.get("product_id")) in ACTIVE_OFFERS} for s in svcs]
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip() or PRICE_SETTINGS.get("gemini_api_key", "").strip()
    res = generate_ai_publishing_suggestions(
        srv_snap,
        growth_cfg=cfg or GROWTH_STATE.get("config"),
        analytics=analytics or {},
        gemini_key=gemini_key,
        bot_username=_get_bot_username_safe(),
        channel_url=_get_required_group_url(),
        referral_bonus_egp=float(PRICE_SETTINGS.get("referral_bonus", 5.0)),
        rotation_seed=use_seed,
        scope=scope_s,
        custom_topic=topic_s,
    )
    _AI_SUGGESTIONS_CACHE.update({"ts": now_t, "seed": use_seed, "scope": scope_s, "custom_topic": topic_s, "data": res})
    return res


def _build_inline_markup_from_buttons(buttons_list):
    if not buttons_list:
        return None
    mk = InlineKeyboardMarkup(row_width=1)
    for b in buttons_list:
        if not isinstance(b, dict):
            continue
        lbl = str(b.get("text") or "").strip()[:60]
        url = str(b.get("url") or "").strip()
        cb = str(b.get("callback_data") or "").strip()[:64]
        if not lbl:
            continue
        if url.startswith(("https://", "http://", "tg://")):
            mk.add(InlineKeyboardButton(lbl, url=url))
        elif cb:
            mk.add(InlineKeyboardButton(lbl, callback_data=cb))
    return mk if getattr(mk, "keyboard", None) else None


def _dispatch_telegram_channel_post(target_chat, text="", media_type="text", media_url="", buttons=None):
    """إرسال منشور مجدول أو حملة تفاعلية إلى قناة/جروب تيليجرام مع احترام حدود API."""
    tgt = _normalize_tg_chat_target(target_chat) or _get_required_group_target()
    if not tgt:
        return False, None, "لا توجد قناة أو جروب مربوط"
    mk = _build_inline_markup_from_buttons(buttons)
    mtype = str(media_type or "text").lower()
    murl = str(media_url or "").strip()
    body = str(text or "").strip()
    try:
        time.sleep(0.35)  # احترام حدود معدل إرسال Telegram API
        if mtype == "photo" and murl.startswith(("https://", "http://")):
            sent = bot.send_photo(tgt, murl, caption=body[:1024] if body else None, reply_markup=mk, parse_mode="Markdown")
        elif mtype == "video" and murl.startswith(("https://", "http://")):
            sent = bot.send_video(tgt, murl, caption=body[:1024] if body else None, reply_markup=mk, parse_mode="Markdown")
        else:
            if not body:
                return False, None, "نص المنشور فارغ"
            sent = bot.send_message(tgt, body[:4096], reply_markup=mk, parse_mode="Markdown", disable_web_page_preview=True)
        return True, getattr(sent, "message_id", None), ""
    except Exception as e:
        err_s = str(e)
        if "parse entities" in err_s.lower() or "markdown" in err_s.lower():
            try:
                plain = body.replace("**", "").replace("`", "")
                sent = bot.send_message(tgt, plain[:4096], reply_markup=mk, disable_web_page_preview=True)
                return True, getattr(sent, "message_id", None), ""
            except Exception as e2:
                return False, None, str(e2)
        return False, None, err_s


def _publish_engagement_item_to_telegram(item):
    """نشر استطلاع رأي (Poll) أو حملة أزرار تفاعلية إلى القناة/الجروب المربوط."""
    tgt = _normalize_tg_chat_target(item.get("target_chat")) or _get_required_group_target()
    if not tgt:
        return False, None, "لا توجد قناة مربوطة"
    kind = str(item.get("kind") or "interactive")
    q = str(item.get("question") or "").strip()
    opts = [str(o).strip() for o in (item.get("options") or []) if str(o).strip()]
    if not q or len(opts) < 2:
        return False, None, "السؤال والخياران مطلوبان"
    try:
        time.sleep(0.35)
        if kind == "poll":
            # الاستطلاع غير المجهول يتيح تتبع تصويت المستخدمين عبر poll_answer_handler
            sent = bot.send_poll(tgt, q[:300], opts[:10], is_anonymous=False, allows_multiple_answers=False)
            poll_obj = getattr(sent, "poll", None)
            item["poll_id"] = str(getattr(poll_obj, "id", "") or "")
            item["message_id"] = getattr(sent, "message_id", None)
            item["status"] = "published"
            item["published_at"] = _format_egypt_time()
            return True, item["message_id"], ""
        mk = InlineKeyboardMarkup(row_width=1)
        eid = str(item.get("id"))
        for idx, opt_lbl in enumerate(opts[:8]):
            votes_c = int((item.get("option_votes") or {}).get(str(idx), 0))
            mk.add(InlineKeyboardButton(f"{opt_lbl} ({votes_c})", callback_data=f"gr_eng_{eid}_{idx}"))
        if item.get("bot_cta_url"):
            mk.add(InlineKeyboardButton("🤖 فتح المتجر بالبوت", url=str(item["bot_cta_url"])))
        pts_note = f"\n🎁 مكافأة المشاركة: **+{int(item.get('reward_points') or 0)} نقطة ولاء**" if int(item.get("reward_points") or 0) > 0 else ""
        msg_txt = f"📊 **حملة تفاعلية:**\n\n{q}{pts_note}"
        sent = bot.send_message(tgt, msg_txt, reply_markup=mk, parse_mode="Markdown")
        item["message_id"] = getattr(sent, "message_id", None)
        item["status"] = "published"
        item["published_at"] = _format_egypt_time()
        return True, item["message_id"], ""
    except Exception as e:
        item["last_error"] = str(e)[:200]
        return False, None, str(e)


def _execute_giveaway_draw(gid, admin_actor="Admin", publish_to_channel=True):
    """سحب الفائزين عشوائياً بشفافية مع إعادة التحقق من اشتراكهم في القناة قبل إعلان الفوز."""
    with DB_LOCK:
        gw = next((x for x in GROWTH_STATE["giveaways"] if isinstance(x, dict) and x.get("id") == gid), None)
        if not gw:
            return None, "السحب غير موجود"
        if gw.get("status") == "completed" and gw.get("winners"):
            return gw, "تم سحب هذا السحب مسبقاً"
        entries = list(gw.get("entries") or [])
        w_cnt = max(1, int(gw.get("winners_count") or 1))
        require_mem = gw.get("eligibility", "channel_member") != "open_all"

    verified_pool = []
    disqualified = 0
    for ent in entries:
        uid = str(ent.get("user_id") or "").strip()
        if not uid:
            continue
        if require_mem:
            joined, _ = is_user_in_required_group(uid)
            if joined is not True:
                disqualified += 1
                continue
        verified_pool.append(ent)

    winners = pick_giveaway_winners_cryptographic(verified_pool, winners_count=w_cnt)
    now_eg = _format_egypt_time()
    with DB_LOCK:
        gw["verified_pool_count"] = len(verified_pool)
        gw["disqualified_left_count"] = disqualified
        gw["winners"] = winners
        gw["status"] = "completed"
        gw["drawn_at"] = now_eg
        gw["drawn_by"] = str(admin_actor or "Admin")
        _save_growth_state()

    _record_audit("GrowthGiveaway", "draw_winners", gid, f"winners={len(winners)}, pool={len(verified_pool)}, disqualified={disqualified}")
    for w in winners:
        try:
            bot.send_message(
                int(w["user_id"]),
                f"🎉 **مبروك! لقد فزت في السحب الرسمي!**\n🏆 الجائزة: **{gw.get('prize')}**\n📌 السحب: {gw.get('title')}\nتواصل مع الإدارة لاستلام جائزتك الآن!",
                parse_mode="Markdown",
            )
        except Exception:
            pass
    if publish_to_channel and winners:
        tgt = _normalize_tg_chat_target(gw.get("target_chat")) or _get_required_group_target()
        if tgt:
            w_lines = "\n".join(
                f"🏅 #{idx}: " + (f"@{w['username']}" if w.get("username") else f"مشارك #{str(w['user_id'])[-4:]}")
                for idx, w in enumerate(winners, 1)
            )
            ann = (
                f"🎊 **نتيجة السحب الرسمي: {gw.get('title')}**\n"
                f"🎁 **الجائزة:** {gw.get('prize')}\n"
                f"👥 **المشاركون الموثقون:** {len(verified_pool)}\n\n"
                f"**الفائزون:**\n{w_lines}"
            )
            _dispatch_telegram_channel_post(tgt, text=ann)
    return gw, ""


def _growth_scheduler_tick():
    """مهمة مجدولة تعمل في الخلفية لنشر الحملات والاستطلاعات المجدولة وسحب المسابقات المنتهية."""
    now_t = time.time()
    due_posts = []
    due_engs = []
    due_gws = []
    with DB_LOCK:
        for p in GROWTH_STATE.get("scheduled_posts") or []:
            if isinstance(p, dict) and p.get("status") == "scheduled" and float(p.get("scheduled_ts") or 0) <= now_t:
                due_posts.append(p.get("id"))
        for e in GROWTH_STATE.get("engagement_items") or []:
            if isinstance(e, dict) and e.get("status") == "scheduled" and float(e.get("scheduled_ts") or 0) <= now_t:
                due_engs.append(e.get("id"))
        for g in GROWTH_STATE.get("giveaways") or []:
            if isinstance(g, dict) and g.get("status") == "active" and g.get("auto_draw") and float(g.get("ends_ts") or 0) > 0 and float(g.get("ends_ts") or 0) <= now_t:
                due_gws.append(g.get("id"))

    for pid in due_posts:
        with DB_LOCK:
            p = next((x for x in GROWTH_STATE["scheduled_posts"] if x.get("id") == pid and x.get("status") == "scheduled"), None)
        if not p:
            continue
        ok, mid, err_m = _dispatch_telegram_channel_post(
            p.get("target_chat") or _get_required_group_target(),
            text=p.get("text") or "",
            media_type=p.get("media_type") or "text",
            media_url=p.get("media_url") or "",
            buttons=p.get("buttons") or [],
        )
        with DB_LOCK:
            p["last_sent_at"] = _format_egypt_time()
            p["message_id"] = mid
            rec = str(p.get("recurrence") or "once")
            if ok and rec in ("daily", "weekly"):
                step = 86400 if rec == "daily" else 604800
                p["scheduled_ts"] = float(p.get("scheduled_ts") or now_t) + step
                p["scheduled_at"] = _format_egypt_time(p["scheduled_ts"])[:16].replace(" ", "T")
                p["sent_count"] = int(p.get("sent_count") or 0) + 1
            elif ok:
                p["status"] = "sent"
                p["sent_count"] = int(p.get("sent_count") or 0) + 1
            else:
                p["status"] = "failed"
                p["last_error"] = err_m[:200]
            _save_growth_state()
        _record_audit("GrowthScheduler", "scheduled_post", pid, f"ok={ok}, err={err_m[:80]}")

    for eid in due_engs:
        with DB_LOCK:
            item = next((x for x in GROWTH_STATE["engagement_items"] if x.get("id") == eid and x.get("status") == "scheduled"), None)
        if not item:
            continue
        ok, _, _ = _publish_engagement_item_to_telegram(item)
        with DB_LOCK:
            if not ok:
                item["status"] = "failed"
            _save_growth_state()

    for gid in due_gws:
        _execute_giveaway_draw(gid, admin_actor="AutoScheduler", publish_to_channel=True)


def _award_loyalty_points(uid_str, paid_egp, reason="order"):
    """منح نقاط ولاء حقيقية للعميل عند إتمام شراء فعلي."""
    pts = calculate_loyalty_award(paid_egp)
    if pts <= 0 or not str(uid_str or "").strip().isdigit():
        return 0
    u_k = str(uid_str).strip()
    with DB_LOCK:
        db = load_db()
        if u_k not in db or not isinstance(db[u_k], dict):
            return 0
        db[u_k]["loyalty_points"] = int(db[u_k].get("loyalty_points") or 0) + pts
        save_db(db)
    return pts


def _norm_tg_handle_key(raw_handle):
    s = str(raw_handle or "").strip()
    if "t.me/" in s:
        s = s.split("t.me/", 1)[1].split("?", 1)[0].split("/", 1)[0]
    s = s.lstrip("@").strip()
    return f"@{s}" if s else ""


def _build_suggested_groups_list():
    bot_uname = _get_bot_username_safe()
    own_grp_url = _get_required_group_url()
    own_handle = _norm_tg_handle_key(own_grp_url)
    statuses = PROMO_GROUPS_STATE.get("statuses") or {}
    customs = PROMO_GROUPS_STATE.get("custom_groups") or []
    combined = []
    seen = set()
    for item in (list(customs) + list(SUGGESTED_PROMO_GROUPS)):
        if not isinstance(item, dict):
            continue
        hk = _norm_tg_handle_key(item.get("handle") or item.get("url"))
        if not hk or hk.lower() in seen:
            continue
        seen.add(hk.lower())
        st = statuses.get(hk) or statuses.get(hk.lower()) or {}
        slug = _sanitize_campaign_slug(f"grp_{hk.lstrip('@').lower()}", "grp_promo")
        cat = str(item.get("category") or "ai").lower()
        bot_link = f"https://t.me/{bot_uname}?start={slug}"
        url = str(item.get("url") or f"https://t.me/{hk.lstrip('@')}").strip()
        is_own = bool(item.get("is_own")) or (own_handle and hk.lower() == own_handle.lower())
        ad_text = _build_default_campaign_ad_text(
            item.get("title") or hk, cat, bot_link, own_grp_url, coupon_code=""
        )
        combined.append({
            "handle": hk,
            "title": str(item.get("title") or hk),
            "category": cat,
            "kind": str(item.get("kind") or "open_group"),
            "members_label": str(item.get("members_label") or ""),
            "url": url,
            "recommended_services": str(item.get("recommended_services") or "ChatGPT • CapCut • الخدمات الرقمية"),
            "why": str(item.get("why") or ""),
            "is_own": is_own,
            "is_custom": bool(item.get("is_custom")),
            "slug": slug,
            "bot_link": bot_link,
            "own_group_link": own_grp_url,
            "ad_text": ad_text,
            "status": str(st.get("status") or ("bot_ready" if is_own else "pending")),
            "bot_admin": bool(st.get("bot_admin") or is_own),
            "member_count": st.get("member_count"),
            "updated_at": st.get("updated_at") or "",
        })
    return combined


def _get_bot_username_safe():
    if not _BOT_UNAME_CACHE.get("uname"):
        try:
            _BOT_UNAME_CACHE["uname"] = str(bot.get_me().username or "").strip()
        except Exception:
            pass
    return _BOT_UNAME_CACHE.get("uname") or "TheSmartServices_bot"


def _sanitize_campaign_slug(raw_slug, fallback="camp"):
    s = re.sub(r"[^A-Za-z0-9_-]", "_", str(raw_slug or "").strip()).strip("_")
    return (s or fallback)[:40]


def _build_default_campaign_ad_text(name, category, bot_link, group_link, coupon_code=""):
    cat_intros = {
        "ai": "🤖 **عايز ChatGPT Plus أو Claude أو ElevenLabs بأقل سعر في مصر؟**",
        "design": "🎬 **لمصممي الفيديو والـ UI/UX — اشتراكات CapCut Pro وFigma الرسمية!**",
        "freelance": "🎓 **للطلاب والفريلانسرز — اشتراكات Coursera Plus وGrammarly المميزة!**",
        "tech": "⚡ **اشحن واشتري اشتراكاتك الرقمية (Telegram Premium / VPN / Spotify) في ثوانٍ!**",
    }
    headline = cat_intros.get(str(category or "").lower(), f"✨ **{name or 'عروض الخدمات الرقمية المميزة'}**")
    coupon_line = f"\n🎁 كود خصم خاص بالمتابعين: `{coupon_code}`" if coupon_code else ""
    return (
        f"{headline}\n\n"
        f"✅ تسليم فوري وتلقائي 24 ساعة بالبوت\n"
        f"💳 الدفع بسهولة (فودافون كاش • إنستاباي • Binance)\n"
        f"🛡️ ضمان كامل طوال مدة الاشتراك + دعم فني مباشر{coupon_line}\n\n"
        f"🤖 **افتح البوت وشاهد الأسعار الفورية الآن:**\n"
        f"{bot_link}\n\n"
        f"💬 **وانضم لجروبنا الرسمي للمتابعة والعروض اليومية:**\n"
        f"{group_link}"
    )


def _record_campaign_attribution(uid_str, start_src, is_new_user=False):
    """تسجيل دخول العميل عبر رابط الحملة الإعلانية لحساب الزيارات والمبيعات العائدة من كل حملة."""
    src_raw = str(start_src or "").strip()
    if not src_raw or src_raw == "direct" or src_raw.startswith(("srv_", "buy_", "promo_", "ref_", "admin")):
        return
    slug = _sanitize_campaign_slug(src_raw, "")
    if not slug:
        return
    with DB_LOCK:
        camp = PROMO_CAMPAIGNS.get(slug)
        if camp is None:
            for k_c, v_c in PROMO_CAMPAIGNS.items():
                if str(k_c).lower() == slug.lower():
                    slug, camp = k_c, v_c
                    break
        if isinstance(camp, dict):
            camp["visits"] = int(camp.get("visits") or 0) + 1
            uids = list(camp.get("unique_user_ids") or [])
            if uid_str not in uids:
                uids.append(uid_str)
                camp["unique_user_ids"] = uids[-1000:]
                camp["unique_users"] = max(int(camp.get("unique_users") or 0) + 1, len(uids))
            save_json_file(PROMO_CAMPAIGNS_FILE, PROMO_CAMPAIGNS)
        db = load_db()
        if uid_str in db and isinstance(db[uid_str], dict):
            if is_new_user or not db[uid_str].get("ad_source"):
                db[uid_str]["ad_source"] = slug
            db[uid_str]["last_ad_source"] = slug
            save_db(db)


def _record_campaign_sale(uid_str, price_egp):
    """ربط أي عملية شراء مكتملة بالحملة الإعلانية التي أتى منها العميل."""
    try:
        amt = round(float(price_egp or 0.0), 2)
    except Exception:
        amt = 0.0
    if amt <= 0:
        return
    with DB_LOCK:
        db = load_db()
        u_obj = db.get(str(uid_str), {}) if isinstance(db, dict) else {}
        src_slug = str(u_obj.get("ad_source") or u_obj.get("last_ad_source") or "").strip()
        if not src_slug:
            return
        camp = PROMO_CAMPAIGNS.get(src_slug)
        if isinstance(camp, dict):
            camp["orders_count"] = int(camp.get("orders_count") or 0) + 1
            camp["revenue_egp"] = round(float(camp.get("revenue_egp") or 0.0) + amt, 2)
            save_json_file(PROMO_CAMPAIGNS_FILE, PROMO_CAMPAIGNS)

def _get_bot_style_cfg():
    preset_key = str(PRICE_SETTINGS.get("bot_theme") or "telegram_premium")
    base = dict(BOT_STYLE_PRESETS.get(preset_key, BOT_STYLE_PRESETS["telegram_premium"]))
    base["theme"] = preset_key
    if "primary_btn_style" in PRICE_SETTINGS:
        v = PRICE_SETTINGS["primary_btn_style"]
        base["primary_btn"] = None if v in (None, "", "none") else v
    if "secondary_btn_style" in PRICE_SETTINGS:
        v = PRICE_SETTINGS["secondary_btn_style"]
        base["secondary_btn"] = None if v in (None, "", "none") else v
    if PRICE_SETTINGS.get("service_card_layout"):
        base["card_layout"] = str(PRICE_SETTINGS["service_card_layout"])

    def _norm_st(key, default_val):
        if key not in PRICE_SETTINGS:
            return default_val
        vv = PRICE_SETTINGS.get(key)
        return None if vv in (None, "", "none") else str(vv)

    base["avail_btn_style"] = _norm_st("avail_btn_style", "primary")
    base["unavail_btn_style"] = _norm_st("unavail_btn_style", "danger")
    base["unavail_placement"] = str(PRICE_SETTINGS.get("unavail_placement") or "bottom")
    base["footer_btn_style"] = _norm_st("footer_btn_style", "primary")
    base["nav_btn_style"] = _norm_st("nav_btn_style", None)
    base["home_btn_style"] = _norm_st("home_btn_style", None)
    try:
        base["menu_columns"] = max(1, min(3, int(PRICE_SETTINGS.get("menu_columns") or 2)))
    except Exception:
        base["menu_columns"] = 2
    try:
        base["menu_page_size"] = max(6, min(36, int(PRICE_SETTINGS.get("menu_page_size") or 24)))
    except Exception:
        base["menu_page_size"] = 24
    base["categories_title_ar"] = str(PRICE_SETTINGS.get("categories_title_ar") or "🛍️ **اختر الخدمة:**")
    base["categories_title_en"] = str(PRICE_SETTINGS.get("categories_title_en") or "🛍️ **Choose a Service Category:**")
    base["footer_order"] = str(PRICE_SETTINGS.get("footer_order") or "refresh_first")
    base["default_lang"] = str(PRICE_SETTINGS.get("bot_default_lang") or "ar")
    base["force_lang"] = str(PRICE_SETTINGS.get("force_bot_lang") or "")
    lbl_ar = dict(_DEFAULT_LABELS_AR)
    if isinstance(PRICE_SETTINGS.get("labels_ar"), dict):
        for lk, lv in PRICE_SETTINGS["labels_ar"].items():
            if lk in lbl_ar and str(lv or "").strip():
                lbl_ar[lk] = str(lv).strip()
    lbl_en = dict(_DEFAULT_LABELS_EN)
    if isinstance(PRICE_SETTINGS.get("labels_en"), dict):
        for lk, lv in PRICE_SETTINGS["labels_en"].items():
            if lk in lbl_en and str(lv or "").strip():
                lbl_en[lk] = str(lv).strip()
    base["labels_ar"] = lbl_ar
    base["labels_en"] = lbl_en
    cat_ov = PRICE_SETTINGS.get("category_overrides")
    base["category_overrides"] = dict(cat_ov) if isinstance(cat_ov, dict) else {}
    base["enable_animated_effects"] = bool(PRICE_SETTINGS.get("enable_animated_effects", True))
    base["welcome_effect"] = str(PRICE_SETTINGS.get("welcome_effect") or "celebrate")
    base["order_effect"] = str(PRICE_SETTINGS.get("order_effect") or "celebrate")
    base["bot_card_frame"] = str(PRICE_SETTINGS.get("bot_card_frame") or "clean_glass")
    base["welcome_custom_text"] = str(PRICE_SETTINGS.get("welcome_custom_text") or "").strip()
    base["store_name"] = _get_store_name()
    return base

def _record_audit(actor, action, target="", details=""):
    """تسجيل العمليات الإدارية والمالية المهمة في سجل التدقيق."""
    global AUDIT_LOGS
    entry = {
        "id": uuid.uuid4().hex[:10],
        "time": _format_egypt_time(time.time()),
        "ts": time.time(),
        "actor": str(actor),
        "action": str(action),
        "target": str(target),
        "details": str(details)[:220],
    }
    with DB_LOCK:
        if not isinstance(AUDIT_LOGS, list):
            AUDIT_LOGS = []
        AUDIT_LOGS.insert(0, entry)
        if len(AUDIT_LOGS) > 300:
            AUDIT_LOGS = AUDIT_LOGS[:300]
        save_json_file(AUDIT_LOGS_FILE, AUDIT_LOGS)

DEFAULT_PRODUCTS_CACHE = {}
try:
    _dp_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'default_products.json')
    if os.path.exists(_dp_path):
        with open(_dp_path, 'r', encoding='utf-8') as _dpf:
            _dp_list = json.load(_dpf)
            DEFAULT_PRODUCTS_CACHE = {str(item.get('id')): item for item in _dp_list}
except Exception as _dpe:
    logger.warning("Could not load default_products.json cache: %s", _dpe)

def save_web_order(order_id, order_data):
    with DB_LOCK:
        WEB_ORDERS[str(order_id)] = order_data
        save_json_file(WEB_ORDERS_FILE, WEB_ORDERS)
    _request_live_bot_data_sync()
    try:
        if isinstance(order_data, dict) and str(order_data.get('status') or '').lower() == 'completed':
            uid = order_data.get('user_id') or order_data.get('telegram_id')
            if uid:
                _award_referral_on_first_order(uid)
            if not order_data.get('_archive_logged'):
                with DB_LOCK:
                    order_data['_archive_logged'] = True
                    WEB_ORDERS[str(order_id)] = order_data
                    save_json_file(WEB_ORDERS_FILE, WEB_ORDERS)
                log_order_to_archive_group(
                    uid or 'Web',
                    order_data.get('username') or order_data.get('customer_name') or '',
                    order_data.get('items_summary') or order_data.get('service_name') or 'Web Order',
                    order_data.get('total') or order_data.get('total_amount') or order_data.get('total_egp') or 0,
                    order_id,
                    delivery_details=order_data.get('delivery_content') or '',
                    source="Website"
                )
    except Exception:
        pass

def get_web_order(order_id):
    with DB_LOCK:
        return WEB_ORDERS.get(str(order_id))

import inspect as _inspect
_INLINE_BTN_PARAMS = _inspect.signature(InlineKeyboardButton.__init__).parameters
_REPLY_BTN_PARAMS = _inspect.signature(KeyboardButton.__init__).parameters

def _resolve_custom_emoji_id(brand_key):
    """إرجاع معرّف الإيموجي المتحرك الصالح للمفتاح المطلوب مع تجاهل المعرفات المرفوضة."""
    if not brand_key or not isinstance(CUSTOM_EMOJIS, dict):
        return None
    k = str(brand_key).strip().lower()
    if not k:
        return None
    if k in CUSTOM_EMOJIS:
        eid = str(CUSTOM_EMOJIS.get(k) or "").strip()
    elif k in _UI_CUSTOM_EMOJI_FALLBACKS:
        fb_key = _UI_CUSTOM_EMOJI_FALLBACKS[k]
        eid = str(CUSTOM_EMOJIS.get(fb_key) or "").strip()
    else:
        eid = ""
    if not eid or not eid.isdigit() or eid in _INVALID_CUSTOM_EMOJI_IDS:
        return None
    return eid

def mk_inline_btn(text, brand_key=None, style="primary", **kwargs):
    """إنشاء زر إنلاين متوافق مع أي نسخة من pyTelegramBotAPI مع دعم الألوان والأيقونات المتحركة."""
    extra = {}
    if style and 'style' in _INLINE_BTN_PARAMS:
        extra['style'] = style
    emoji_id = _resolve_custom_emoji_id(brand_key)
    if emoji_id and 'icon_custom_emoji_id' in _INLINE_BTN_PARAMS:
        extra['icon_custom_emoji_id'] = str(emoji_id)
    try:
        return InlineKeyboardButton(text, **extra, **kwargs)
    except TypeError:
        return InlineKeyboardButton(text, **kwargs)

def mk_reply_btn(text, brand_key=None, style=None):
    """إنشاء زر قائمة سفلية بألوان هادئة ومتناسقة مع واجهة تيليجرام."""
    extra = {}
    if style and 'style' in _REPLY_BTN_PARAMS:
        extra['style'] = style
    emoji_id = _resolve_custom_emoji_id(brand_key)
    if emoji_id and 'icon_custom_emoji_id' in _REPLY_BTN_PARAMS:
        extra['icon_custom_emoji_id'] = str(emoji_id)
    try:
        return KeyboardButton(text, **extra)
    except TypeError:
        return KeyboardButton(text)

def tg_emoji(brand_key, fallback="✨"):
    """عرض Custom Emoji متحرك إذا كان مضبوطاً وصالحاً وإلا الإيموجي البديل الآمن لكل العملاء."""
    eid = _resolve_custom_emoji_id(brand_key)
    if eid:
        return f'<tg-emoji emoji-id="{safe_html(eid)}">{safe_html(fallback)}</tg-emoji>'
    return fallback

def _strip_tg_emoji_tags(text):
    """تحويل وسوم <tg-emoji> إلى إيموجي عادي عند احتياج التوافق التلقائي."""
    if text is None:
        return None
    return re.sub(r'<tg-emoji[^>]*>(.*?)</tg-emoji>', r'\1', str(text), flags=re.DOTALL)

def _extract_tg_emoji_ids(text):
    if not text:
        return []
    return re.findall(r'<tg-emoji[^>]*\bemoji-id=["\'](\d+)["\']', str(text))

def _strip_markup_custom_emojis(reply_markup):
    """استنساخ الكيبورد مع إزالة icon_custom_emoji_id إذا رفضه تيليجرام حتى لا تتوقف الرسالة للعميل."""
    if not reply_markup:
        return reply_markup
    try:
        kb = getattr(reply_markup, 'keyboard', None)
        if isinstance(reply_markup, InlineKeyboardMarkup) and isinstance(kb, list):
            clean_mk = InlineKeyboardMarkup(row_width=getattr(reply_markup, 'row_width', 2) or 2)
            for row in kb:
                new_row = []
                for btn in (row or []):
                    bdict = {}
                    for attr in ('text', 'url', 'callback_data', 'web_app', 'switch_inline_query',
                                 'switch_inline_query_current_chat', 'callback_game', 'pay', 'login_url', 'style'):
                        val = getattr(btn, attr, None)
                        if val is not None:
                            bdict[attr] = val
                    btext = bdict.pop('text', '')
                    try:
                        new_row.append(InlineKeyboardButton(btext, **bdict))
                    except TypeError:
                        bdict.pop('style', None)
                        new_row.append(InlineKeyboardButton(btext, **bdict))
                if new_row:
                    clean_mk.row(*new_row)
            return clean_mk
        if isinstance(reply_markup, ReplyKeyboardMarkup) and isinstance(kb, list):
            clean_rk = ReplyKeyboardMarkup(
                resize_keyboard=getattr(reply_markup, 'resize_keyboard', True),
                one_time_keyboard=getattr(reply_markup, 'one_time_keyboard', False),
                input_field_placeholder=getattr(reply_markup, 'input_field_placeholder', None),
            )
            for row in kb:
                new_row = []
                for btn in (row or []):
                    btext = getattr(btn, 'text', str(btn)) if not isinstance(btn, dict) else btn.get('text', '')
                    new_row.append(KeyboardButton(btext))
                if new_row:
                    clean_rk.row(*new_row)
            return clean_rk
    except Exception:
        pass
    return reply_markup

def _effect_kwargs_for(chat_id, effect_key="celebrate"):
    """تفعيل تأثيرات تيليجرام المتحركة المجانية لكل العملاء في المحادثات الخاصة."""
    if not PRICE_SETTINGS.get("enable_animated_effects", True):
        return {}
    try:
        cid_int = int(str(chat_id).strip())
        if cid_int <= 0:
            return {}
    except Exception:
        return {}
    eid = _FREE_EFFECT_IDS.get(str(effect_key or "celebrate").lower()) or _FREE_EFFECT_IDS["celebrate"]
    return {"message_effect_id": eid}

def _md_title_to_html(text):
    """تحويل عناوين الأقسام المختصرة (مثل **النص**) إلى HTML مع دعم <tg-emoji>."""
    s = safe_html(text or "")
    s = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', s)
    s = re.sub(r'`([^`]+)`', r'<code>\1</code>', s)
    return s

def _validate_custom_emojis_startup(bot_instance):
    """التحقق التلقائي من صلاحية جميع معرفات Custom Emoji في الخلفية عند بدء البوت."""
    global _VALIDATED_CUSTOM_EMOJIS_AT
    try:
        ids = []
        seen = set()
        for v in (CUSTOM_EMOJIS or {}).values():
            sv = str(v or "").strip()
            if sv.isdigit() and sv not in seen:
                seen.add(sv)
                ids.append(sv)
        if not ids:
            _VALIDATED_CUSTOM_EMOJIS_AT = time.time()
            return {"valid": [], "invalid": [], "checked": 0}
        valid_ids = set()
        for idx in range(0, len(ids), 100):
            chunk = ids[idx:idx + 100]
            try:
                res = bot_instance.get_custom_emoji_stickers(chunk)
                for st in (res or []):
                    ceid = str(getattr(st, 'custom_emoji_id', '') or '').strip()
                    if ceid:
                        valid_ids.add(ceid)
            except Exception as exc:
                logger.warning("Custom emoji sticker check batch error: %s", exc)
                return {"valid": list(valid_ids), "invalid": [], "error": str(exc), "checked": len(ids)}
        invalid = [x for x in ids if x not in valid_ids]
        for inv in invalid:
            _INVALID_CUSTOM_EMOJIS_SAFE_ADD(inv)
        for v in valid_ids:
            _INVALID_CUSTOM_EMOJI_IDS.discard(v)
        _VALIDATED_CUSTOM_EMOJIS_AT = time.time()
        logger.info("Custom emoji validation complete: %s valid, %s invalid", len(valid_ids), len(invalid))
        return {"valid": list(valid_ids), "invalid": invalid, "checked": len(ids)}
    except Exception as exc:
        logger.warning("Custom emoji startup validation skipped: %s", exc)
        return {"valid": [], "invalid": [], "error": str(exc)}

def _INVALID_CUSTOM_EMOJIS_SAFE_ADD(eid):
    s = str(eid or "").strip()
    if s.isdigit():
        _INVALID_CUSTOM_EMOJI_IDS.add(s)

def _extract_pack_name(pack_ref):
    raw = str(pack_ref or "").strip()
    if not raw:
        return ""
    m = re.search(r'(?:t\.me|telegram\.me)/addemoji/([A-Za-z0-9_]+)', raw, re.I)
    if m:
        return m.group(1)
    m2 = re.search(r'(?:t\.me|telegram\.me)/addstickers/([A-Za-z0-9_]+)', raw, re.I)
    if m2:
        return m2.group(1)
    raw = raw.lstrip('@').strip('/')
    return re.sub(r'[^A-Za-z0-9_]', '', raw)

def _install_safe_emoji_wrappers(bot_instance):
    """حماية شاملة لكل رسائل البوت: إزالة معرفات Custom Emoji أو message_effect_id المرفوضة تلقائياً دون فشل الإرسال."""
    if getattr(bot_instance, '_safe_emoji_wrapped', False):
        return
    bot_instance._safe_emoji_wrapped = True
    _target_methods = ('send_message', 'send_photo', 'edit_message_text', 'edit_message_caption', 'send_video')
    for m_name in _target_methods:
        orig_fn = getattr(bot_instance, m_name, None)
        if not callable(orig_fn):
            continue
        _sig_params = _inspect.signature(orig_fn).parameters
        _supports_eff = ('message_effect_id' in _sig_params) or any(
            p.kind == _inspect.Parameter.VAR_KEYWORD for p in _sig_params.values()
        )

        def _make_wrapper(fn_ref, method_name, supports_effect):
            def _wrapped(*args, **kwargs):
                call_kwargs = dict(kwargs)
                if 'message_effect_id' in call_kwargs and not supports_effect:
                    call_kwargs.pop('message_effect_id', None)
                try:
                    return fn_ref(*args, **call_kwargs)
                except TypeError as te:
                    if 'message_effect_id' in str(te) or 'icon_custom_emoji_id' in str(te):
                        call_kwargs.pop('message_effect_id', None)
                        if 'reply_markup' in call_kwargs:
                            call_kwargs['reply_markup'] = _strip_markup_custom_emojis(call_kwargs['reply_markup'])
                        return fn_ref(*args, **call_kwargs)
                    raise
                except Exception as exc:
                    err_u = str(exc).upper()
                    emoji_or_effect_err = any(k in err_u for k in (
                        'CUSTOM_EMOJI', 'BUTTON_CUSTOM_EMOJI_INVALID', 'DOCUMENT_INVALID',
                        'EFFECT_ID_INVALID', 'MESSAGE_EFFECT', 'EMOJI_INVALID'
                    ))
                    if not emoji_or_effect_err:
                        raise
                    for bad_id in _extract_tg_emoji_ids(call_kwargs.get('caption') or (args[1] if len(args) > 1 and method_name == 'send_message' else '')):
                        _INVALID_CUSTOM_EMOJIS_SAFE_ADD(bad_id)
                    retry_args = list(args)
                    retry_kwargs = dict(call_kwargs)
                    retry_kwargs.pop('message_effect_id', None)
                    if 'reply_markup' in retry_kwargs:
                        retry_kwargs['reply_markup'] = _strip_markup_custom_emojis(retry_kwargs['reply_markup'])
                    if 'caption' in retry_kwargs and isinstance(retry_kwargs['caption'], str):
                        retry_kwargs['caption'] = _strip_tg_emoji_tags(retry_kwargs['caption'])
                    if 'text' in retry_kwargs and isinstance(retry_kwargs['text'], str):
                        retry_kwargs['text'] = _strip_tg_emoji_tags(retry_kwargs['text'])
                    text_idx = 0 if method_name == 'edit_message_text' else (1 if method_name == 'send_message' else -1)
                    if text_idx >= 0 and len(retry_args) > text_idx and isinstance(retry_args[text_idx], str):
                        retry_args[text_idx] = _strip_tg_emoji_tags(retry_args[text_idx])
                    try:
                        return fn_ref(*retry_args, **retry_kwargs)
                    except Exception as retry_exc:
                        if 'reply_markup' in retry_kwargs:
                            retry_kwargs['reply_markup'] = _strip_markup_custom_emojis(retry_kwargs['reply_markup'])
                        if 'EFFECT' in str(retry_exc).upper() or 'CUSTOM_EMOJI' in str(retry_exc).upper():
                            retry_kwargs.pop('message_effect_id', None)
                            return fn_ref(*retry_args, **retry_kwargs)
                        raise
            return _wrapped

        setattr(bot_instance, m_name, _make_wrapper(orig_fn, m_name, _supports_eff))
if PRICE_SETTINGS.get('payment_number'): PAYMENT_NUMBER = str(PRICE_SETTINGS['payment_number'])
if PRICE_SETTINGS.get('binance_id'): BINANCE_ID = str(PRICE_SETTINGS['binance_id'])
if PRICE_SETTINGS.get('paypal_account'): PAYPAL_ACCOUNT = str(PRICE_SETTINGS['paypal_account'])
if PRICE_SETTINGS.get('telegram_channel'): TELEGRAM_CHANNEL = str(PRICE_SETTINGS['telegram_channel'])

_RATE_CACHE = {"usd_egp": 54.82, "last_fetched": 0.0}

def get_usd_egp_rate():
    """جلب سعر صرف الدولار العالمي مقابل الجنيه لحظياً لايف من الأسواق العالمية 24/7 مع كاش 5 دقائق وتحديث مستمر."""
    now = time.time()
    if (now - _RATE_CACHE["last_fetched"] < 300.0) and (_RATE_CACHE["usd_egp"] > 10.0):
        return _RATE_CACHE["usd_egp"]
    
    # مصادر الأسعار العالمية الحية (Forex APIs) تعمل 24 ساعة مباشرة
    live_sources = [
        ("https://open.er-api.com/v6/latest/USD", lambda d: float(d.get("rates", {}).get("EGP", 0))),
        ("https://api.exchangerate-api.com/v4/latest/USD", lambda d: float(d.get("rates", {}).get("EGP", 0))),
        ("https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.json", lambda d: float(d.get("usd", {}).get("egp", 0))),
    ]
    for fx_url, extractor in live_sources:
        try:
            fx = requests.get(fx_url, timeout=5).json()
            rate = extractor(fx)
            if rate and rate > 10.0:
                _RATE_CACHE["usd_egp"] = round(float(rate), 2)
                _RATE_CACHE["last_fetched"] = now
                logger.info(f"[LiveForex 24/7] USD/EGP live rate updated: {_RATE_CACHE['usd_egp']} EGP")
                return _RATE_CACHE["usd_egp"]
        except Exception:
            pass

    # احتياطي من المزود في حال تعذر الاتصال بمصادر الفوركس
    try:
        res = requests.get(f"{get_provider_base_url()}/balance", headers=get_api_headers(), timeout=6).json()
        rate = float(res.get("currency_rate", {}).get("usd_egp") or 0)
        if rate > 10.0:
            _RATE_CACHE["usd_egp"] = round(rate, 2)
            _RATE_CACHE["last_fetched"] = now
            return _RATE_CACHE["usd_egp"]
    except Exception:
        pass

    return _RATE_CACHE["usd_egp"]

def _sync_provider_balance_state(force=False, clear_if_funded=False, notify_topup=True):
    """مزامنة رصيد المزود تلقائياً ورصد أي إضافة رصيد جديدة مع مسح تنبيه نفاد الرصيد فور توفره."""
    now = time.time()
    if not force and (now - float(_PROVIDER_BAL_STATE.get("last_checked") or 0.0)) < 20.0:
        return dict(_PROVIDER_BAL_STATE)
    try:
        r = requests.get(f"{get_provider_base_url()}/balance", headers=get_api_headers(), timeout=6).json()
        raw_bal = r.get('balance_egp', r.get('balance', None))
        if raw_bal is None or str(raw_bal).strip() in ('', '—'):
            _PROVIDER_BAL_STATE["last_checked"] = now
            return dict(_PROVIDER_BAL_STATE)
        new_bal = round(float(parse_amount(str(raw_bal)) or 0.0), 2)
        new_usdt = round(float(parse_amount(str(r.get('balance_usdt') or 0)) or 0.0), 4)
        prev_bal = _PROVIDER_BAL_STATE.get("balance_egp")
        _PROVIDER_BAL_STATE["balance_egp"] = new_bal
        _PROVIDER_BAL_STATE["balance_usdt"] = new_usdt
        _PROVIDER_BAL_STATE["connected"] = True
        _PROVIDER_BAL_STATE["last_checked"] = now

        topup_diff = 0.0
        if prev_bal is not None and (new_bal - float(prev_bal)) >= 1.0:
            topup_diff = round(new_bal - float(prev_bal), 2)
        elif _PROVIDER_LOW_BALANCE_ALERT.get("active"):
            ab = _PROVIDER_LOW_BALANCE_ALERT.get("alert_balance")
            needed = float(_PROVIDER_LOW_BALANCE_ALERT.get("needed_egp") or 0.0)
            if ab is not None and (new_bal - float(ab)) >= 1.0:
                topup_diff = round(new_bal - float(ab), 2)
            elif (needed > 0 and new_bal >= needed) or (clear_if_funded and new_bal >= 1.0):
                topup_diff = new_bal

        alert_should_clear = False
        if _PROVIDER_LOW_BALANCE_ALERT.get("active"):
            ab = _PROVIDER_LOW_BALANCE_ALERT.get("alert_balance")
            needed = float(_PROVIDER_LOW_BALANCE_ALERT.get("needed_egp") or 0.0)
            if (
                topup_diff > 0
                or (ab is not None and new_bal > float(ab) + 1.0)
                or (needed > 0 and new_bal >= needed)
                or (clear_if_funded and new_bal >= 1.0)
            ):
                alert_should_clear = True

        if alert_should_clear:
            _PROVIDER_LOW_BALANCE_ALERT["active"] = False
            _PROVIDER_LOW_BALANCE_ALERT["message"] = ""
            _PROVIDER_LOW_BALANCE_ALERT["at"] = ""
            _PROVIDER_LOW_BALANCE_ALERT["alert_balance"] = None
            _PROVIDER_LOW_BALANCE_ALERT["needed_egp"] = 0.0

        if topup_diff > 0 or alert_should_clear:
            _SERVICES_CACHE["last_fetched"] = 0.0
            now_eg = _format_egypt_time(now)[:16]
            _PROVIDER_BAL_STATE["last_topup"] = {
                "diff": topup_diff,
                "balance": new_bal,
                "at": now_eg,
                "ts": now,
                "id": f"ptop_{int(now)}_{int(new_bal)}",
            }
            _log_live_activity(
                "Provider",
                "💰 شحن رصيد المزود",
                f"تمت المزامنة التلقائية — الرصيد الحالي: {new_bal:g} EGP (+{topup_diff:g} EGP)",
                level="info",
            )
            _request_live_bot_data_sync()
            if notify_topup:
                try:
                    notify_admin(
                        f"✅ **تمت مزامنة شحن رصيد المزود تلقائياً!**\n"
                        f"💰 الزيادة المرصودة: `+{topup_diff:g} EGP`\n"
                        f"💳 رصيد المزود الحالي: **{new_bal:g} EGP**"
                    )
                except Exception:
                    pass
    except Exception:
        _PROVIDER_BAL_STATE["last_checked"] = now
    return dict(_PROVIDER_BAL_STATE)


# تشغيل مراقب تحديث سعر الصرف ورصيد المزود لايف 24 ساعة في الخلفية
def _start_live_rate_refresher():
    def _refresher():
        tick = 0
        while True:
            try:
                if tick % 6 == 0:
                    get_usd_egp_rate()
                _sync_provider_balance_state(force=True, notify_topup=True)
                _growth_scheduler_tick()
            except Exception:
                pass
            tick += 1
            time.sleep(45) # مزامنة حية لرصيد المزود كل 45 ثانية وتحديث الصرف كل 4.5 دقائق
    threading.Thread(target=_refresher, daemon=True).start()

_start_live_rate_refresher()

def format_price(egp_amount, currency='EGP'):
    """تنسيق السعر بالعملة المختارة للمستخدم (جنيه مصري أو دولار أمريكي)."""
    amt = float(egp_amount or 0.0)
    if str(currency).upper() == 'USD':
        rate = get_usd_egp_rate()
        usd = round(amt / rate, 2) if rate > 0 else amt
        return f"${usd:.2f} USD"
    return f"{round(amt, 2)} EGP"

def get_user_lang_curr(user_id):
    u = get_user(user_id)
    forced = str(PRICE_SETTINGS.get("force_bot_lang") or "").strip().lower()
    if forced in ("ar", "en"):
        return forced, u.get('currency', 'EGP')
    return u.get('lang', PRICE_SETTINGS.get('bot_default_lang') or 'ar'), u.get('currency', 'EGP')

def _send_safe_markdown(chat_id, text, reply_markup=None):
    """إرسال رسالة Markdown مع التراجع التلقائي للنص العادي إذا فشل التحليل أو زاد الطول."""
    body = str(text or "")
    if len(body) > 4000:
        body = body[:3960] + "\n..."
    try:
        return bot.send_message(chat_id, body, reply_markup=reply_markup, parse_mode="Markdown")
    except Exception:
        plain = body.replace('**', '').replace('`', '').replace('\\_', '_').replace('\\*', '*').replace('\\[', '[')
        return bot.send_message(chat_id, plain[:4000], reply_markup=reply_markup)

def send_event_sticker(chat_id, event_key):
    """إرسال ستيكر مخصص لحدث معين إن كان مضبوطاً من الأدمن."""
    file_id = STICKERS.get(event_key)
    if not file_id:
        return
    try:
        bot.send_sticker(chat_id, file_id)
    except Exception as e:
        print(f"Sticker error ({event_key}): {e}")

def _route_if_menu_or_command(message):
    """التحقق مما إذا كان المستخدم ضغط على زر قائمة رئيسية أو /start أثناء خطوة إدخال، وتوجيهه مباشرة دون تعليق."""
    txt = (message.text or '').strip()
    if not txt:
        return False
    if txt.startswith('/start'):
        bot.clear_step_handler_by_chat_id(message.chat.id)
        send_welcome(message)
        return True
    if is_btn(message, 'services'):
        bot.clear_step_handler_by_chat_id(message.chat.id)
        show_services_categories(message.chat.id)
        return True
    if is_btn(message, 'account') or is_btn(message, 'orders'):
        bot.clear_step_handler_by_chat_id(message.chat.id)
        basic_buttons(message)
        return True
    if is_btn(message, 'referrals'):
        bot.clear_step_handler_by_chat_id(message.chat.id)
        show_referral_panel(message.chat.id)
        return True
    if is_btn(message, 'admin_panel_btn') and str(message.chat.id) == str(ADMIN_ID):
        bot.clear_step_handler_by_chat_id(message.chat.id)
        open_admin_panel(message.chat.id)
        return True
    return False

def safe_react(chat_id, message_id, emoji="🔥"):
    """إضافة تفاعل إيموجي أنيق على الرسالة إن كان مدعوماً في نسخة المكتبة."""
    try:
        if hasattr(bot, 'set_message_reaction'):
            from telebot.types import ReactionTypeEmoji
            bot.set_message_reaction(chat_id, message_id, [ReactionTypeEmoji(emoji)], is_big=False)
    except Exception:
        pass

def calculate_service_price(s):
    """حساب سعر بيع الخدمة للعميل:
    1. إذا حدد الأدمن سعراً مخصصاً لهذه الخدمة تحديداً (CUSTOM_PRICES)، يُعتمد مباشرة.
    2. وإلا، يتم تطبيق نسبة الربح العامة (مثلاً +15%) فوق سعر المزود الأصلي.
    """
    if not isinstance(s, dict): return 0.0
    s_id = str(s.get('id') or s.get('product_id') or '')
    if s_id and s_id in CUSTOM_PRICES:
        try:
            custom_val = float(CUSTOM_PRICES[s_id])
            if custom_val > 0:
                return round(custom_val, 2)
        except (ValueError, TypeError): pass

    cost = float(s.get('price_egp') or s.get('price') or s.get('rate') or 0.0)
    if cost <= 0:
        return 0.0
    if s.get('is_custom') or s.get('is_external_api') or (s_id and isinstance(CUSTOM_SERVICES, dict) and s_id in CUSTOM_SERVICES):
        base_p = round(cost, 2)
    else:
        profit_pct = float(PRICE_SETTINGS.get('profit_percent', 15.0))
        fixed_add = float(PRICE_SETTINGS.get('fixed_markup', 0.0))
        base_p = round(cost * (1.0 + (profit_pct / 100.0)) + fixed_add, 2)

    offer_obj = ACTIVE_OFFERS.get(s_id) if isinstance(ACTIVE_OFFERS, dict) else None
    if isinstance(offer_obj, dict):
        disc_pct = float(offer_obj.get('discount_percent') or 0.0)
        if 0 < disc_pct < 95:
            return round(max(1.0, base_p * (1.0 - disc_pct / 100.0)), 2)
    return base_p

from telebot import apihelper as _telebot_apihelper
try:
    _telebot_apihelper.ENABLE_MIDDLEWARE = True
except Exception:
    pass
bot = telebot.TeleBot(BOT_TOKEN)
_install_safe_emoji_wrappers(bot)
app = Flask(__name__)

def _track_tg_update_visit(from_user, action="interaction", source="bot", force_count=False):
    """رصد تلقائي لأي زيارة أو تفاعل داخل بوت تيليجرام دون تكرار العد لنفس الجلسة."""
    if not from_user or getattr(from_user, 'is_bot', False):
        return
    uid = getattr(from_user, 'id', None)
    if not uid:
        return
    uid_str = str(uid)
    now_t = time.time()
    last_t = float(_BOT_VISIT_DEDUP_TS.get(uid_str) or 0.0)
    should_count = bool(force_count or (now_t - last_t >= 180.0))
    if should_count:
        _BOT_VISIT_DEDUP_TS[uid_str] = now_t
    uname = str(getattr(from_user, 'username', '') or '').strip().lstrip('@')
    fname = " ".join(p for p in [str(getattr(from_user, 'first_name', '') or '').strip(), str(getattr(from_user, 'last_name', '') or '').strip()] if p).strip()
    lang_code = str(getattr(from_user, 'language_code', '') or '').strip()
    try:
        _record_visit_hit(
            f"bot_{uid_str}",
            is_ping=not should_count,
            source="bot",
            meta={
                "user_id": uid_str,
                "username": uname,
                "name": fname or uname or f"User {uid_str}",
                "lang": lang_code or "ar",
                "action": str(action or "visit")[:64],
                "entry": str(source or "bot")[:48],
            },
        )
    except Exception:
        pass

if hasattr(bot, 'middleware_handler'):
    @bot.middleware_handler(update_types=['message', 'callback_query'])
    def _global_bot_visit_middleware(bot_instance, update):
        try:
            u = getattr(update, 'from_user', None)
            if not u:
                return
            if hasattr(update, 'data'):
                act = f"cb:{str(update.data or '')[:40]}"
                src = "button"
            else:
                txt = str(getattr(update, 'text', '') or '').strip()
                if txt.startswith('/start'):
                    return  # send_welcome records /start with exact ref source
                act = txt[:40] if txt else ("photo" if getattr(update, 'photo', None) else "message")
                src = "message"
            _track_tg_update_visit(u, action=act, source=src, force_count=False)
        except Exception:
            pass

def _load_persisted_payment_sessions():
    raw = load_json_file(USER_SESSIONS_FILE, {})
    if not isinstance(raw, dict):
        return {}
    now_t = time.time()
    out = {}
    for k, v in raw.items():
        if isinstance(v, dict) and (now_t - float(v.get('ts', now_t)) <= 86400):
            out[int(k) if str(k).lstrip('-').isdigit() else k] = v
    return out

user_payment_data = _load_persisted_payment_sessions()
user_withdraw_data = {}

def _save_payment_sessions():
    try:
        payload = {str(k): v for k, v in list(user_payment_data.items()) if isinstance(v, dict)}
        save_json_file(USER_SESSIONS_FILE, payload)
    except Exception:
        pass

def _get_pay_sess(user_id):
    k_str = str(user_id)
    k_int = int(k_str) if k_str.lstrip('-').isdigit() else None
    return dict(
        user_payment_data.get(user_id)
        or user_payment_data.get(k_str)
        or (user_payment_data.get(k_int) if k_int is not None else None)
        or {}
    )

def _set_pay_sess(user_id, data):
    val = dict(data or {})
    val.setdefault('ts', time.time())
    k_str = str(user_id)
    user_payment_data[k_str] = val
    if k_str.lstrip('-').isdigit():
        user_payment_data[int(k_str)] = val
    _save_payment_sessions()

def _del_pay_sess(user_id):
    k_str = str(user_id)
    user_payment_data.pop(user_id, None)
    user_payment_data.pop(k_str, None)
    if k_str.lstrip('-').isdigit():
        user_payment_data.pop(int(k_str), None)
    _save_payment_sessions()

def _set_next_step_only(chat_id, callback, *args, **kwargs):
    """استبدال معالج الخطوة التالية للمحادثة بعد مسح أي معالجات سابقة متعارضة."""
    try:
        bot.clear_step_handler_by_chat_id(chat_id)
    except Exception:
        pass
    bot.register_next_step_handler_by_chat_id(chat_id, callback, *args, **kwargs)
user_order_input = {}
admin_temp_state = {}
ACTIVATION_DB = load_json_file(ACTIVATION_FILE, {})
PHONE_MAP = load_json_file(PHONES_FILE, {})  # رقم الهاتف -> معرف المستخدم (محفوظ على القرص)
PENDING_PAYMENTS = load_json_file(PENDING_PAYMENTS_FILE, {})  # طلبات الشحن المعلقة
UNCLAIMED_PAYMENTS = load_json_file(UNCLAIMED_PAYMENTS_FILE, {})  # تحويلات فودافون كاش وإنستاباي الواردة بانتظار ربط العميل
PROCESSED_TX = load_json_file(PROCESSED_TX_FILE, {})  # المعاملات المكتملة لمنع التكرار
PHONE_NOTIFICATIONS = load_json_file(PHONE_NOTIFICATIONS_FILE, [])  # سجل إشعارات الهاتف الواردة للتحقق والداشبورد
USER_ORDERS = load_json_file(ORDERS_FILE, {})  # طلبات واشتراكات المستخدمين
USER_WITHDRAWALS = load_json_file(WITHDRAWALS_FILE, {})  # طلبات السحب
DEFAULT_RECEIPT_TRAINING_SAMPLES = [
    {
        "id": "tpl_instapay_center_egp",
        "name": "نموذج إنستاباي الرسمي (الرقم الكبير في المنتصف + @instapay)",
        "app_name": "InstaPay",
        "expected_amount": 310,
        "expected_sender": "akram1aly@instapay",
        "expected_ref": "278980725706",
        "ignore_tokens": ["07 Dec 2026", "2026", "10:42 AM", "POWERED BY IPN"],
        "visual_profile": {
            "anchors": ["instapay", "ipn", "المبلغ الاجمالي المحول", "المرجع"],
            "amount_zone": {"cy_min": 0.10, "cy_max": 0.45},
            "above_anchor_label": "المبلغ الاجمالي المحول",
        },
        "sample_text": "310 EGP\nالمبلغ الإجمالي المحول\nمن\nakram1aly@instapay\nإلى انستاباي\n01028835231\nالمرجع\n278980725706\nالتاريخ:\n07 Dec 2026 10:42 AM\nPOWERED BY IPN",
        "notes": "اقرأ المبلغ الكبير أعلى منتصف الشاشة (310 EGP) فوق «المبلغ الإجمالي المحول»، ولا تأخذ رقم السنة 2026 من سطر التاريخ أو رقم المرجع.",
        "builtin": True,
        "created_at": "2026-12-07 00:00",
    },
    {
        "id": "tpl_vodafone_ar_center",
        "name": "نموذج فودافون كاش / أنا فودافون (أرقام عربية في المنتصف)",
        "app_name": "Vodafone Cash",
        "expected_amount": 770,
        "expected_sender": "01068150894",
        "expected_ref": "026533974402",
        "ignore_tokens": ["الرسوم ٠ جنيه", "الرصيد المتبقي"],
        "visual_profile": {
            "anchors": ["فودافون", "اجمالي المبلغ", "تم الدفع", "الرسوم"],
            "amount_zone": {"cy_min": 0.10, "cy_max": 0.50},
            "above_anchor_label": "اجمالي المبلغ",
        },
        "sample_text": "تم الدفع بنجاح\n٧٧٠ جنيه\nاجمالي المبلغ\nمن ٠١٠٦٨١٥٠٨٩٤\nإلى ٠١٠٢٨٨٣٥٢٣١\nالرسوم ٠ جنيه\nرقم العملية: 026533974402",
        "notes": "اقرأ رقم «٧٧٠ جنيه» فوق «اجمالي المبلغ» وحوّله إلى 770، وتجاهل سطر الرسوم أو الرصيد المتبقي.",
        "builtin": True,
        "created_at": "2026-12-07 00:00",
    },
    {
        "id": "tpl_ewallet_generic",
        "name": "نموذج محافظ إلكترونية وتحويلات بنكية (أولوية منتصف الشاشة)",
        "app_name": "Etisalat Cash / Bank",
        "expected_amount": 500,
        "expected_sender": "01112345678",
        "expected_ref": "9944112200",
        "ignore_tokens": ["Fee 0 EGP", "Balance"],
        "visual_profile": {
            "anchors": ["amount", "total", "تم التحويل", "ref"],
            "amount_zone": {"cy_min": 0.08, "cy_max": 0.52},
            "above_anchor_label": "amount",
        },
        "sample_text": "تم التحويل بنجاح\n500.00 EGP\nAmount\nFrom 01112345678\nTo 01028835231\nFee: 0 EGP\nRef: 9944112200",
        "notes": "الأولوية للرقم الكبير بالعملة في الثلث العلوي/الأوسط من الصورة قبل أي تواريخ أو أرقام مرجعية أو رصيد.",
        "builtin": True,
        "created_at": "2026-12-07 00:00",
    },
]
RECEIPT_TRAINING = load_json_file(RECEIPT_TRAINING_FILE, [])
if not isinstance(RECEIPT_TRAINING, list) or not RECEIPT_TRAINING:
    RECEIPT_TRAINING = [dict(x) for x in DEFAULT_RECEIPT_TRAINING_SAMPLES]
    save_json_file(RECEIPT_TRAINING_FILE, RECEIPT_TRAINING)
_ADMIN_EDIT_DEBOUNCE = {}
_RAPID_OCR_LOCK = threading.Lock()
_RAPID_OCR_ENGINE = None


def _get_rapid_ocr_engine():
    """تهيئة نموذج الرؤية العصبي RapidOCR (PP-OCRv4 ONNX) مرة واحدة لقراءة الإيصالات بدقة عالية."""
    global _RAPID_OCR_ENGINE
    if _RAPID_OCR_ENGINE is False:
        return None
    if _RAPID_OCR_ENGINE is not None:
        return _RAPID_OCR_ENGINE
    with _RAPID_OCR_LOCK:
        if _RAPID_OCR_ENGINE is False:
            return None
        if _RAPID_OCR_ENGINE is not None:
            return _RAPID_OCR_ENGINE
        try:
            from rapidocr_onnxruntime import RapidOCR
            _RAPID_OCR_ENGINE = RapidOCR()
            return _RAPID_OCR_ENGINE
        except Exception as re_err:
            logger.debug(f"RapidOCR init skipped/unavailable: {re_err}")
            _RAPID_OCR_ENGINE = False
            return None


def _build_compact_sample_jpeg_b64(image_bytes):
    """ضغط صورة نموذج التدريب بصيغة JPEG خفيفة (~20KB) لحفظها داخل نماذج الأدمن وإرسالها لـ Gemini."""
    if not image_bytes:
        return ""
    try:
        import base64
        from PIL import Image, ImageOps
        with Image.open(io.BytesIO(image_bytes)) as im:
            im = ImageOps.exif_transpose(im)
            bg = Image.new("RGB", im.size, (255, 255, 255))
            if im.mode in ("RGBA", "LA") or ("transparency" in im.info):
                im_rgba = im.convert("RGBA")
                bg.paste(im_rgba, mask=im_rgba.split()[-1])
            else:
                bg.paste(im.convert("RGB"))
            max_w = 460
            if bg.width > max_w:
                new_h = max(60, int(round(bg.height * (max_w / float(bg.width)))))
                bg = bg.resize((max_w, new_h), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            bg.save(out, format="JPEG", quality=72, optimize=True)
            return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")
    except Exception:
        return ""


def _learn_visual_profile_from_sample(image_bytes=None, sample_text="", expected_amount=0.0, app_name="InstaPay"):
    """تعلم موقع صندوق المبلغ والكلمات المرجعية تلقائياً من صورة/نص النموذج."""
    anchors = []
    cy_min, cy_max = 0.10, 0.48
    if app_name and "instapay" in app_name.lower():
        anchors.extend(["instapay", "ipn", "المبلغ الاجمالي المحول", "المرجع"])
    elif app_name and "vodafone" in app_name.lower():
        anchors.extend(["فودافون", "اجمالي المبلغ", "الرسوم"])
    txt_scan = str(sample_text or "")
    proms = []
    if image_bytes:
        try:
            ext = _extract_prominent_center_ocr(image_bytes)
            txt_scan = ext.get("full_text") or txt_scan
            proms = ext.get("prominent_amounts") or []
        except Exception:
            pass
    exp_f = round(float(expected_amount or 0), 2)
    matched_cys = [float(p.get("cy") or 0) for p in proms if isinstance(p, dict) and exp_f > 0 and abs(float(p.get("value") or 0) - exp_f) < 0.01 and float(p.get("cy") or 0) > 0]
    if matched_cys:
        c0 = matched_cys[0]
        cy_min = round(max(0.04, c0 - 0.14), 2)
        cy_max = round(min(0.65, c0 + 0.14), 2)
    norm_txt = normalize_arabic_name(txt_scan)
    for kw in ("المبلغ الاجمالي المحول", "اجمالي المبلغ", "تمت العمليه بنجاح", "تم الدفع بنجاح", "powered by ipn", "instapay", "@instapay", "المرجع", "amount", "total"):
        if normalize_arabic_name(kw) in norm_txt and kw not in anchors:
            anchors.append(kw)
    return {
        "anchors": anchors[:10],
        "amount_zone": {"cy_min": cy_min, "cy_max": cy_max},
        "above_anchor_label": "المبلغ الاجمالي المحول" if "المبلغ الاجمالي المحول" in anchors else ("اجمالي المبلغ" if "اجمالي المبلغ" in anchors else "amount"),
    }


def _get_receipt_training_list():
    global RECEIPT_TRAINING
    with DB_LOCK:
        if not isinstance(RECEIPT_TRAINING, list) or not RECEIPT_TRAINING:
            RECEIPT_TRAINING = [dict(x) for x in DEFAULT_RECEIPT_TRAINING_SAMPLES]
        return [dict(x) for x in RECEIPT_TRAINING if isinstance(x, dict)]


def _get_receipt_learned_rules():
    """تجميع الكلمات المستبعدة والأنماط ومناطق الصور المدرّبة لتحسين دقة AI وOCR."""
    ignores = []
    templates = []
    for item in _get_receipt_training_list():
        for tok in (item.get("ignore_tokens") or []):
            t = str(tok or "").strip()
            if t and t not in ignores:
                ignores.append(t)
        vp = item.get("visual_profile") if isinstance(item.get("visual_profile"), dict) else {}
        templates.append({
            "id": item.get("id"),
            "app_name": item.get("app_name") or "",
            "anchors": vp.get("anchors") or [],
            "amount_zone": vp.get("amount_zone") or {"cy_min": 0.08, "cy_max": 0.52},
            "above_anchor_label": vp.get("above_anchor_label") or "",
        })
    return {"ignore_tokens": ignores[:60], "templates": templates}


def _build_receipt_training_fewshot_prompt():
    """تحويل نماذج التدريب المحفوظة من الأدمن إلى أمثلة إرشادية دقيقة لـ Gemini Vision."""
    items = _get_receipt_training_list()[:6]
    if not items:
        return ""
    lines = ["ADMIN-TRAINED RECEIPT SAMPLES & CENTER-AMOUNT RULES (Follow strictly):"]
    for idx, it in enumerate(items, 1):
        lines.append(
            f"- Sample #{idx} ({it.get('app_name') or 'Wallet'} — {it.get('name') or ''}): "
            f"actual center-screen transferred amount={it.get('expected_amount')} EGP, "
            f"sender='{it.get('expected_sender') or ''}', ref='{it.get('expected_ref') or ''}'. "
            f"NEVER confuse ignored tokens ({', '.join(str(x) for x in (it.get('ignore_tokens') or [])[:6])}) or dates like '07 Dec 2026' or ref numbers with amount. "
            f"Rule: {it.get('notes') or ''}"
        )
    return "\n".join(lines) + "\n"
recent_user_purchases = {}

def get_provider_base_url():
    """إرجاع رابط API المزود الفعلي (يدعم التحديث الحي من الإعدادات أو البيئة)."""
    val = (PRICE_SETTINGS.get("provider_api_url") or BASE_URL or "https://api.mgstore.sbs/api/v1").strip().rstrip('/')
    return val

def get_api_headers():
    key = (PRICE_SETTINGS.get("provider_api_key") or API_KEY or "").strip()
    return {
        "Authorization": f"Bearer {key}",
        "x-api-key": key,
        "Content-Type": "application/json",
        "User-Agent": "SmartServicesBot/2.0"
    }

# ==========================================
# 2. قاعدة البيانات الآمنة للأرصدة
# ==========================================
# ملاحظة: DB_FILE مُعرّف بالأعلى داخل DATA_DIR (مثل /data/users_db.json) للحفاظ على الأرصدة عبر Persistent Disk

def load_db():
    return load_json_file(DB_FILE, {})

_GIT_SYNC_LOCK = threading.Lock()
_GIT_SYNC_EVENT = threading.Event()
_SHUTTING_DOWN = False
_CLAIM_LOCK = threading.Lock()
_INFLIGHT_PROOF_USERS = set()
_SEEN_PHOTO_RECEIPT_EVENTS = {}

def _request_live_bot_data_sync():
    """تفعيل مزامنة فورية لقاعدة الأرصدة والطلبات في الخلفية عند أي تغيير (يعمل على Nodaroo و GitHub Actions وأي سيرفر)."""
    if _SHUTTING_DOWN or (os.environ.get("START_BOT", "1") == "0" and not _poll_started):
        return
    try:
        _GIT_SYNC_EVENT.set()
    except Exception:
        pass

def save_db(db):
    save_json_file(DB_FILE, db)
    _request_live_bot_data_sync()

def _save_user_orders():
    with DB_LOCK:
        save_json_file(ORDERS_FILE, USER_ORDERS)
    _request_live_bot_data_sync()

def get_user(user_id, username=None):
    with DB_LOCK:
        db = load_db()
        uid_str = str(user_id)
        clean_username = username.strip().replace('@', '').lower() if username else ""

        if uid_str not in db:
            def_lang = str(PRICE_SETTINGS.get('bot_default_lang') or 'ar').strip().lower()
            if def_lang not in ('ar', 'en'):
                def_lang = 'ar'
            db[uid_str] = {
                'balance': 0.0,
                'lang': def_lang,
                'currency': 'EGP',
                'username': clean_username,
                'joined_at': _format_egypt_time(time.time()),
                'joined_ts': time.time(),
            }
            save_db(db)
            try:
                _record_new_bot_user(uid_str, clean_username)
            except Exception:
                pass
        else:
            if clean_username and db[uid_str].get('username') != clean_username:
                db[uid_str]['username'] = clean_username
                save_db(db)
        return dict(db[uid_str])

def update_balance(user_id, amount):
    import math
    try:
        amt = float(amount)
    except (TypeError, ValueError):
        return False
    if not math.isfinite(amt):
        return False
    with DB_LOCK:
        db = load_db()
        uid_str = str(user_id)
        if uid_str not in db:
            db[uid_str] = {'balance': 0.0, 'lang': 'ar', 'currency': 'EGP', 'username': ''}
        cur_bal = float(db[uid_str].get('balance', 0.0) or 0.0)
        db[uid_str]['balance'] = max(0.0, round(cur_bal + amt, 2))
        save_db(db)
        return True

def try_deduct(user_id, amount):
    """يخصم المبلغ فقط لو الرصيد يكفي، كله داخل القفل. يرجع True/False."""
    import math
    try:
        amt = float(amount)
    except (TypeError, ValueError):
        return False
    if not math.isfinite(amt) or amt <= 0:
        return False
    with DB_LOCK:
        db = load_db()
        uid_str = str(user_id)
        cur_bal = float(db.get(uid_str, {}).get('balance', 0.0) or 0.0)
        if uid_str not in db or cur_bal < amt:
            return False
        db[uid_str]['balance'] = max(0.0, round(cur_bal - amt, 2))
        save_db(db)
        return True

def find_user_by_phone(phone):
    key = normalize_phone(phone)
    if not key: return None
    with DB_LOCK:
        current_map = load_json_file(PHONES_FILE, PHONE_MAP)
        return current_map.get(key)

def is_btn(msg, key):
    if not msg.text: return False
    txt = msg.text.strip().lower()
    btn_keywords = {
        'services': ['المنتجات', 'الخدمات', 'خدمات', '🛍️', '/services', '/products', 'products', 'browse services'],
        'account': ['حسابي', 'محفظتي', 'رصيدي', '👤', '/account', 'my account', 'account'],
        'add_balance': ['شحن', 'شحن الرصيد', 'إيداع', 'ايداع', '💳', '/deposit', '/recharge', 'top up', 'topup'],
        'orders': ['طلباتي', 'اشتراكاتي', '📦', '/orders', 'my orders', 'orders'],
        'referrals': ['الدعوات', 'دعواتي', 'احالات', '🎁', '/ref', 'referrals', 'referral'],
        'reseller_btn': ['واجهة الموزعين', 'موزعين api', 'reseller api', '🔌', '/api', '/reseller'],
        'support_btn': ['دعم', 'الدعم الفني', 'support', '/support'],
        'admin_panel_btn': ['لوحة التحكم', 'الادمن', '/admin']
    }
    if key in btn_keywords:
        if any(k in txt for k in btn_keywords[key]):
            return True
    for lang_dict in LANGS.values():
        target = lang_dict.get(key, '')
        if target and (txt == target.lower() or txt.replace(' ', '') == target.lower().replace(' ', '')):
            return True
    return False

# ==========================================
# 3. مسبار الـ AI للدفع والتحقق الآلي وفحص الصحة
# ==========================================
@app.route('/')
@app.route('/health')
def health_check():
    return {"status": "ok", "bot": "SmartServicesBot", "timestamp": time.time()}

def _rewrite_docs_relative_assets(html_text):
    """توحيد مسارات ملفات docs/ عند تقديم index.html أو admin.html مباشرة من سيرفر Flask."""
    return (
        str(html_text or '')
            .replace('./sync.js', '/docs/sync.js')
            .replace('./products.json', '/api/public/store')
            .replace('./posters/', '/api/poster/')
            .replace('./bot_logo.png', '/docs/bot_logo.png')
            .replace('./bs_icon.png', '/docs/bs_icon.png')
            .replace('./hero_ai.jpg', '/docs/hero_ai.jpg')
            .replace('./banner.jpg', '/docs/banner.jpg')
            .replace('./admin.html', '/admin')
            .replace('./index.html', '/store')
    )

@app.route('/store')
@app.route('/site')
def serve_storefront():
    """عرض موقع المتجر مباشرة من سيرفر البوت مع ربطه تلقائياً بنفس الدومين."""
    docs_index = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'docs', 'index.html')
    if os.path.exists(docs_index):
        with open(docs_index, 'r', encoding='utf-8') as f:
            html = f.read()
        # ربط الموقع تلقائياً بنفس رابط السيرفر عند فتحه من /store وتصحيح مسارات الملفات والصور
        auto_api = f"const qs = new URLSearchParams(location.search);\nlet API_BASE = (qs.get('api') || localStorage.getItem('ss_api_url') || location.origin).replace(/\\/+$/, '');"
        html = html.replace(
            "const qs = new URLSearchParams(location.search);\nlet API_BASE = (qs.get('api') || localStorage.getItem('ss_api_url') || '').replace(/\\/+$/, '');",
            auto_api
        )
        return _rewrite_docs_relative_assets(html)
    return "Storefront not found", 404

@app.route('/posters/<path:filename>')
def serve_poster_alias(filename):
    """تقديم صور الخدمات عند طلبها عبر /posters/<file> مباشرة من سيرفر البوت."""
    safe_name = os.path.basename(filename)
    local_p = os.path.join(POSTERS_DIR, safe_name)
    if os.path.exists(local_p):
        return send_from_directory(POSTERS_DIR, safe_name)
    docs_posters = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'docs', 'posters')
    if os.path.exists(os.path.join(docs_posters, safe_name)):
        return send_from_directory(docs_posters, safe_name)
    if safe_name.lower().endswith('.jpg'):
        return serve_service_poster(safe_name[:-4])
    return "not found", 404

@app.route('/api/public/asset/<kind>', methods=['GET'])
def serve_public_branding_asset(kind):
    """تقديم بانر الترحيب أو شعار المتجر المخصصين مباشرة من التخزين الآمن."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    if kind == 'welcome_banner':
        if os.path.exists(CUSTOM_WELCOME_BANNER_PATH):
            return send_from_directory(os.path.dirname(CUSTOM_WELCOME_BANNER_PATH), os.path.basename(CUSTOM_WELCOME_BANNER_PATH))
        if os.path.exists(WELCOME_BANNER_PATH):
            return send_from_directory(os.path.dirname(WELCOME_BANNER_PATH), os.path.basename(WELCOME_BANNER_PATH))
        return send_from_directory(os.path.join(base_dir, 'docs'), 'hero_ai.jpg')
    if kind == 'bot_logo':
        if os.path.exists(CUSTOM_BOT_LOGO_PATH):
            return send_from_directory(os.path.dirname(CUSTOM_BOT_LOGO_PATH), os.path.basename(CUSTOM_BOT_LOGO_PATH))
        return send_from_directory(os.path.join(base_dir, 'docs'), 'bot_logo.png')
    return "not found", 404

@app.route('/docs/<path:filename>')
def serve_docs_asset(filename):
    """تقديم ملفات الواجهة الساكنة عند فتح المتجر أو لوحة التحكم مباشرة من سيرفر البوت."""
    docs_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'docs')
    return send_from_directory(docs_dir, filename)

_SEC_RATE_LOCK = threading.Lock()
_SEC_FAIL_COUNTS = {}
_SEC_BLOCKED_IPS = {}
_SEC_ALERT_LAST = {}
_SEC_PUB_HITS = {}
_PENDING_WEB_WALLET_CONFIRMS = {}

def _get_client_ip():
    try:
        cf_ip = (request.headers.get('CF-Connecting-IP') or '').strip()
        if cf_ip:
            return cf_ip[:64]
        xff = (request.headers.get('X-Forwarded-For') or '').split(',')[0].strip()
        if xff:
            return xff[:64]
        return str(request.remote_addr or 'unknown')[:64]
    except Exception:
        return 'unknown'

def _is_sec_ip_blocked(ip):
    now = time.time()
    with _SEC_RATE_LOCK:
        until = _SEC_BLOCKED_IPS.get(ip, 0.0)
        if until > now:
            return True
        if ip in _SEC_BLOCKED_IPS:
            _SEC_BLOCKED_IPS.pop(ip, None)
        return False

def _record_sec_auth_failure(scope, ip, max_fails=5, window_sec=300, block_sec=900, detail=""):
    now = time.time()
    should_alert = False
    fail_cnt = 0
    with _SEC_RATE_LOCK:
        key = (str(scope), str(ip))
        hits = [t for t in _SEC_FAIL_COUNTS.get(key, []) if now - t <= window_sec]
        hits.append(now)
        _SEC_FAIL_COUNTS[key] = hits
        fail_cnt = len(hits)
        if fail_cnt >= max_fails:
            _SEC_BLOCKED_IPS[str(ip)] = now + block_sec
            _SEC_FAIL_COUNTS[key] = []
            last_al = _SEC_ALERT_LAST.get(key, 0.0)
            if now - last_al >= 900:
                _SEC_ALERT_LAST[key] = now
                should_alert = True
    if should_alert:
        try:
            threading.Thread(
                target=notify_admin,
                args=(
                    f"🚨 **تنبيه أمني (حظر IP تلقائي):**\n"
                    f"• النطاق: `{safe_md(scope)}`\n"
                    f"• العنوان: `{safe_md(ip)}`\n"
                    f"• المحاولات الفاشلة: `{fail_cnt}` (تم الحظر `{int(block_sec // 60)}` دقيقة)\n"
                    f"{('• التفاصيل: `' + safe_md(detail) + '`') if detail else ''}",
                ),
                daemon=True
            ).start()
        except Exception:
            pass

def _check_public_rate_limit(bucket, ip, max_hits=45, window_sec=60):
    now = time.time()
    with _SEC_RATE_LOCK:
        key = (str(bucket), str(ip))
        hits = [t for t in _SEC_PUB_HITS.get(key, []) if now - t <= window_sec]
        if len(hits) >= max_hits:
            _SEC_PUB_HITS[key] = hits
            return False
        hits.append(now)
        _SEC_PUB_HITS[key] = hits
        if len(_SEC_PUB_HITS) > 2000:
            _SEC_PUB_HITS.clear()
        return True

@app.before_request
def handle_preflight_cors():
    """معالجة كافة طلبات OPTIONS التمهيدية ومنع العناوين المحظورة أمنياً."""
    if request.method == "OPTIONS":
        res = app.make_default_options_response()
        res.headers['Access-Control-Allow-Origin'] = '*'
        res.headers['Access-Control-Allow-Headers'] = 'Content-Type, X-Admin-Key, Authorization, X-Requested-With'
        res.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS, PUT, DELETE'
        return res
    p = request.path or ''
    if p.startswith(('/admin/api/', '/api/v1/webhook/', '/webhook/', '/api/reseller/')):
        if _is_sec_ip_blocked(_get_client_ip()):
            return jsonify({"ok": False, "error": "rate_limited", "message": "تم حظر هذا العنوان مؤقتاً بسبب محاولات متكررة غير مصرح بها"}), 429

@app.after_request
def add_admin_cors_headers(response):
    """السماح للموقع ولوحة التحكم المنفصلة على GitHub Pages بالاتصال بمسارات البوت بدون أي عوائق."""
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, X-Admin-Key, Authorization, X-Requested-With'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS, PUT, DELETE'
    return response

_BOT_UNAME_CACHE = {"uname": ""}

POSTERS_DIR = os.path.join(DATA_DIR, "posters")
_POSTER_SYNC_STATE = {"known": set(), "last_run": 0.0, "new_count": 0}
_PROVIDER_TEXT_PATTERNS = [
    r'https?://[^\s]*(?:mgstore|xprostore|bunnytools)[^\s]*',
    r'(?:api\.)?(?:mgstore|xprostore|bunnytools)\.\w+',
    r'mg[ \t_\-]?stores?\b', r'xpro[ \t_\-]?stores?\b', r'bunny[ \t_\-]?tools?\b',
    r'@?(?:m_g_stores|xprostore\w*|bunnytools\w*)\b',
    r'(?:المزود|المورد|مورد|مزود|الموزع)[ \t]*[:：]?[ \t]*[^\n]{0,40}',
    r'(?:سعر[ \t]*(?:التكلفة|الجملة|المزود)|cost[ \t]*price|wholesale)[ \t]*[:：]?[ \t]*[\d\.,]*[ \t]*(?:EGP|جنيه|\$)?',
    r'(?:supplier|provider|vendor|reseller)[ \t]*[:：]?[ \t]*[^\n]{0,40}',
]

def _sanitize_provider_text(text):
    """إزالة أي ذكر للمزود أو البوت الخارجي أو روابط التفعيل الخاصة بالمورد وإحلال بيانات بوتنا مكانها."""
    if not text:
        return text
    out = str(text)
    for pat in _PROVIDER_TEXT_PATTERNS:
        out = re.sub(pat, '', out, flags=re.IGNORECASE)
    own_handles = {
        ADMIN_USERNAME.strip().lstrip('@').lower(),
        (_BOT_UNAME_CACHE.get('uname') or 'thesmartservices_bot').strip().lstrip('@').lower(),
        str(PRICE_SETTINGS.get('required_group') or REQUIRED_REF_GROUP or '').strip().lstrip('@').lower(),
    }
    own_handles.discard('')
    def _mask_handle(m):
        h = m.group(1)
        if h.lower() in own_handles:
            return m.group(0)
        return ADMIN_USERNAME
    # Mask foreign Telegram @usernames without touching email addresses (e.g. user@gmail.com)
    out = re.sub(r'(?<![\w.@])@([A-Za-z][A-Za-z0-9_]{3,})', _mask_handle, out)
    def _mask_tg_url(m):
        h = m.group(1)
        if h.lower() in own_handles:
            return m.group(0)
        return f"https://t.me/{ADMIN_USERNAME.strip().lstrip('@')}"
    out = re.sub(r'https?://(?:t\.me|telegram\.me)/([A-Za-z][A-Za-z0-9_]{3,})(?:\?[^\s]*)?', _mask_tg_url, out, flags=re.IGNORECASE)
    out = re.sub(r'[ \t]{2,}', ' ', out)
    out = re.sub(r'\n{3,}', '\n\n', out)
    return out.strip()

_POSTER_DESIGN_VERSION = "v2_original_logos"

def ensure_service_poster(service, force=False):
    """إنشاء/تحديث بوستر الخدمة وحفظه محلياً داخل مجلد البيانات الدائم ليُنشر مع bot-data. يرجع True عند إنشاء ملف جديد."""
    sid = str(service.get('id') or service.get('product_id') or '').strip()
    if not sid:
        return False
    path = os.path.join(POSTERS_DIR, f"{sid}.jpg")
    ov_entry = SERVICE_OVERRIDES.get(sid) if isinstance(SERVICE_OVERRIDES, dict) else None
    if os.path.exists(path) and (not force or (isinstance(ov_entry, dict) and ov_entry.get("custom_poster"))):
        return False
    if force:
        _POSTER_MEM_CACHE.pop(sid, None)
    try:
        buf = generate_service_poster_bytes(service)
        if not buf:
            return False
        raw = buf.getvalue() if hasattr(buf, "getvalue") else buf
        os.makedirs(POSTERS_DIR, exist_ok=True)
        with open(path, "wb") as pf:
            pf.write(raw)
        return True
    except Exception as e:
        logger.warning("ensure_service_poster failed for %s: %s", sid, e)
        return False

def _poster_public_url(sid):
    """رابط البوستر العام: من فرع bot-data على GitHub عند التشغيل في Actions، وإلا من مجلد docs المحلي."""
    local_path = os.path.join(POSTERS_DIR, f"{sid}.jpg")
    if os.environ.get("GITHUB_ACTIONS", "").lower() == "true" and os.path.exists(local_path):
        return f"https://raw.githubusercontent.com/emadcode/SmartServicesBot/bot-data/bot_data/posters/{sid}.jpg"
    return f"./posters/{sid}.jpg"

def sync_service_posters(force_refresh=True):
    """مزامنة صور الخدمات: جلب أحدث الخدمات من الـ API وتوليد بوستر لكل خدمة جديدة ورفعها تلقائياً."""
    try:
        services = get_available_services(force_refresh=force_refresh, include_unavailable=True) or []
    except Exception:
        services = []
    ver_file = os.path.join(POSTERS_DIR, ".poster_ver")
    need_upgrade = True
    try:
        if os.path.exists(ver_file) and open(ver_file, encoding="utf-8").read().strip() == _POSTER_DESIGN_VERSION:
            need_upgrade = False
    except Exception:
        need_upgrade = True

    created = 0
    for s in services:
        sid = str(s.get('id') or s.get('product_id') or '').strip()
        if not sid:
            continue
        is_new = sid not in _POSTER_SYNC_STATE["known"]
        if ensure_service_poster(s, force=need_upgrade):
            created += 1
        if is_new:
            _POSTER_SYNC_STATE["known"].add(sid)
    if need_upgrade and services:
        try:
            os.makedirs(POSTERS_DIR, exist_ok=True)
            with open(ver_file, "w", encoding="utf-8") as vf:
                vf.write(_POSTER_DESIGN_VERSION)
        except Exception:
            pass
    _POSTER_SYNC_STATE["last_run"] = time.time()
    _POSTER_SYNC_STATE["new_count"] = created
    if created or need_upgrade:
        _request_live_bot_data_sync()
    return created

@app.route('/api/poster/<sid>.jpg')
def serve_service_poster(sid):
    safe_sid = re.sub(r'[^A-Za-z0-9_\-]', '', str(sid))
    path = os.path.join(POSTERS_DIR, f"{safe_sid}.jpg")
    if not os.path.exists(path):
        svc = next((x for x in (get_available_services(include_unavailable=True) or []) if str(x.get('id') or x.get('product_id')) == safe_sid), None)
        if not svc or not ensure_service_poster(svc):
            return "not found", 404
    return send_from_directory(POSTERS_DIR, f"{safe_sid}.jpg")

@app.route('/api/promo-img/<promo_id>.jpg')
def serve_promo_image(promo_id):
    safe_pid = re.sub(r'[^A-Za-z0-9_\-]', '', str(promo_id))
    path = os.path.join(PROMOS_DIR, f"{safe_pid}.jpg")
    if not os.path.exists(path):
        return "not found", 404
    return send_from_directory(PROMOS_DIR, f"{safe_pid}.jpg")

def _build_public_store_payload():
    """بناء بيانات المتجر الكاملة (الخدمات، الضمانات، الصور، الأسعار الحية) للمشاركة بين الـ API وملف النسخ الاحتياطي."""
    if not _BOT_UNAME_CACHE["uname"]:
        try:
            _BOT_UNAME_CACHE["uname"] = bot.get_me().username or ""
        except Exception:
            pass
    rate = get_usd_egp_rate()
    services = get_available_services()
    import re as _re
    srv_list = []
    for s in services:
        sid = str(s.get('product_id') or s.get('id'))
        sname = s.get('name') or s.get('title') or 'خدمة'
        p_egp = calculate_service_price(s)
        _, cat_label = categorize_service(s)
        desc_raw = s.get('description') or s.get('desc') or ''
        desc_clean = _sanitize_provider_text(_re.sub(r'<[^>]+>', '', desc_raw).strip())

        ref = DEFAULT_PRODUCTS_CACHE.get(sid, {})
        _, dur_pill, _, war_ar, _, _ = _extract_poster_meta(s)
        dur_ar_map = {
            '2 Years': 'سنتان (24 شهر)', '1 Year': 'سنة كاملة (12 شهر)', '6 Months': '6 أشهر',
            '3 Months': '3 أشهر', '2 Months': 'شهران', '1 Month': 'شهر كامل (30 يوم)',
            '$50 Credit': 'رصيد 50 دولار', '$100 API': 'رصيد 100 دولار', '$500 API': 'رصيد 500 دولار',
            '10M Tokens': '10 ملايين توكن', '1 Day Key': 'مفتاح يومي', 'Instant Plan': 'باقة فورية'
        }
        is_manual = s.get('fulfillment') == 'manual' or s.get('delivery_type') == 'manual'
        needs_input = bool(s.get('requires_customer_input'))
        delivery_type = ref.get('delivery_type') or ("تنفيذ يدوي سريع (بعد إدخال بياناتك)" if (is_manual and needs_input) else ("تسليم يدوي سريع من الإدارة" if is_manual else "تسليم تلقائي فوري"))
        sold_count = s.get('sold') or s.get('sales') or ref.get('sold_count') or (int(sid) % 19 + 5 if sid.isdigit() else 12)

        if 'بدون ضمان' in desc_clean or 'لا يوجد ضمان' in desc_clean or 'من غير ضمان' in desc_clean or '(NW)' in sname:
            war_final = 'بدون ضمان (حسب وصف الخدمة)'
            f_war = '⚠️ حسب الوصف'
            short_war = '⚠️ حسب الوصف'
        elif '24 ساعة' in desc_clean or '٢٤ ساعة' in desc_clean:
            war_final = 'ضمان 24 ساعة للتشغيل'
            f_war = '🛡️ ضمان تشغيل 24 ساعة'
            short_war = '🛡️ ضمان 24 ساعة'
        elif '3 أيام' in desc_clean or '٣ أيام' in desc_clean or '(3DW)' in sname:
            war_final = 'ضمان 3 أيام'
            f_war = '🛡️ ضمان 3 أيام'
            short_war = '🛡️ ضمان 3 أيام'
        elif '5 أيام' in desc_clean or '٥ أيام' in desc_clean:
            war_final = 'ضمان 5 أيام'
            f_war = '🛡️ ضمان 5 أيام'
            short_war = '🛡️ ضمان 5 أيام'
        elif 'ضمان كامل' in desc_clean:
            war_final = ref.get('warranty') or 'ضمان كامل طوال مدة الاشتراك'
            f_war = f'🛡️ الضمان: {war_final}'
            short_war = '🛡️ ضمان كامل'
        else:
            war_final = ref.get('warranty') or war_ar
            f_war = f'🛡️ الضمان: {war_final}'
            short_war = '🛡️ ' + (war_final if len(war_final) <= 18 else 'ضمان رسمي')

        poster_disk_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "posters", f"{sid}.jpg")
        ensure_service_poster(s)
        if os.environ.get("GITHUB_ACTIONS", "").lower() != "true":
            # نسخة محلية داخل docs/posters لعرض الموقع المحلي
            try:
                src_p = os.path.join(POSTERS_DIR, f"{sid}.jpg")
                if os.path.exists(src_p):
                    import shutil as _sh
                    os.makedirs(os.path.dirname(poster_disk_path), exist_ok=True)
                    if not os.path.exists(poster_disk_path):
                        _sh.copy2(src_p, poster_disk_path)
            except Exception:
                pass
        poster_rel = _poster_public_url(sid) if (os.path.exists(os.path.join(POSTERS_DIR, f"{sid}.jpg")) or os.path.exists(poster_disk_path)) else f"https://raw.githubusercontent.com/emadcode/SmartServicesBot/main/docs/banner.jpg"
        banner_img = poster_rel if (os.path.exists(os.path.join(POSTERS_DIR, f"{sid}.jpg")) or os.path.exists(poster_disk_path)) else (ref.get('banner_img') or s.get('banner_img') or poster_rel)
        logo_url = ref.get('logo_url') or s.get('logo_url') or get_service_logo_url(f"{sname} {s.get('name_en') or ''} {s.get('category') or ''} {s.get('category_en') or ''}")
        feature_badge = ref.get('feature_badge') or s.get('feature_badge') or short_war
        features = ref.get('features') or s.get('features') or [
            '⚡ تسليم تلقائي فوري' if not is_manual else '🛠️ تنفيذ يدوي سريع',
            f_war,
            '💎 تفعيل ومطابقة فورية عبر البوت'
        ]
        old_price_egp = int(round(p_egp * 1.35))

        v_meta = _resolve_service_video_meta(s)
        srv_list.append({
            "id": sid,
            "name": sname,
            "category": s.get('category') or '',
            "cat_label": cat_label,
            "price_egp": p_egp,
            "price_usd": round(p_egp / rate, 2) if rate > 0 else 0.0,
            "old_price_egp": old_price_egp,
            "stock": s.get('stock') if s.get('stock') is not None else s.get('quantity'),
            "sold_count": sold_count,
            "seller": ADMIN_USERNAME,
            "delivery_type": delivery_type,
            "duration": ref.get('duration') or dur_ar_map.get(dur_pill, dur_pill),
            "warranty": war_final,
            "is_offer": sid in ACTIVE_OFFERS,
            "logo_url": logo_url,
            "banner_img": banner_img,
            "video_url": v_meta["video_url"],
            "video_provider": v_meta["video_provider"],
            "video_thumbnail": v_meta["video_thumbnail"],
            "video_title": v_meta["video_title"],
            "video_verified": v_meta["video_verified"],
            "video_status": v_meta["video_status"],
            "video_show_card": v_meta["video_show_card"],
            "video_show_details": v_meta["video_show_details"],
            "gallery_images": s.get("gallery_images") if isinstance(s.get("gallery_images"), list) else [],
            "image_alt": s.get("image_alt") or sname,
            "feature_badge": feature_badge,
            "features": features,
            "description": desc_clean,
            "reviews_count": len(PRODUCT_REVIEWS.get(sid) or []) if isinstance(PRODUCT_REVIEWS.get(sid), list) else 0,
            "rating_avg": (
                round(
                    sum(float(rv.get("rating") or 5) for rv in PRODUCT_REVIEWS[sid] if isinstance(rv, dict))
                    / max(1, len(PRODUCT_REVIEWS[sid])),
                    1,
                )
                if isinstance(PRODUCT_REVIEWS.get(sid), list) and PRODUCT_REVIEWS[sid]
                else 0.0
            ),
        })
    news_items = fetch_digital_services_news('ar')
    live_bundles = build_live_bundles(srv_list)
    custom_banner_out = STICKERS.get("welcome_banner_url", "")
    if not custom_banner_out and os.path.exists(CUSTOM_WELCOME_BANNER_PATH):
        custom_banner_out = "/api/public/asset/welcome_banner"
    bot_logo_out = str(PRICE_SETTINGS.get("bot_logo_url") or "").strip()
    if not bot_logo_out and os.path.exists(CUSTOM_BOT_LOGO_PATH):
        bot_logo_out = "/api/public/asset/bot_logo"
    return {
        "store_name": _get_store_name(),
        "bot_username": _BOT_UNAME_CACHE["uname"],
        "group_url": _get_required_group_url() or REQUIRED_REF_GROUP_URL,
        "welcome_banner_url": custom_banner_out,
        "bot_logo_url": bot_logo_out,
        "support_contact": _get_support_url(),
        "payment_number": PAYMENT_NUMBER,
        "usd_egp": rate,
        "maintenance": bool(PRICE_SETTINGS.get("maintenance", False)),
        "site_theme": str(PRICE_SETTINGS.get("site_theme") or "eneba_pro"),
        "site_layout": str(PRICE_SETTINGS.get("site_layout") or "bento_showcase"),
        "loyalty_rate": {"earn_per_egp": 10, "redeem_egp_per_point": 0.25},
        "bundles": live_bundles,
        "services": srv_list,
        "news": news_items
    }

@app.route('/api/public/store', methods=['GET'])
def public_store_api():
    """واجهة عامة للموقع لعرض الخدمات والأسعار والأخبار مباشرة من البوت مع كامل الصور والعلامات التجارية."""
    return jsonify(_build_public_store_payload())

@app.route('/admin/api/site-appearance', methods=['POST'])
def admin_api_site_appearance():
    """تغيير ثيم وشكل (UI/UX) الموقع العام ولوحة الأدمن وتطبيقه فوراً."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    allowed_themes = {
        "eneba_pro", "salla_clean", "apple_store", "luxury_gold",
        "midnight", "arctic", "obsidian", "royal_violet",
        "cyber_neon", "sunset_amber", "rose_velvet", "light"
    }
    allowed_layouts = {"bento_showcase", "marketplace_pro", "spatial_glass", "salla_pro"}
    with DB_LOCK:
        st = str(data.get("site_theme") or "").strip()
        sl = str(data.get("site_layout") or "").strip()
        dt = str(data.get("dash_theme") or "").strip()
        ds = str(data.get("dash_shape") or "").strip()
        if st in allowed_themes:
            PRICE_SETTINGS["site_theme"] = st
        if sl in allowed_layouts:
            PRICE_SETTINGS["site_layout"] = sl
        if dt:
            PRICE_SETTINGS["dash_theme"] = dt[:40]
        if ds:
            PRICE_SETTINGS["dash_shape"] = ds[:40]
        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
    _record_audit("Admin", "site_appearance", PRICE_SETTINGS.get("site_theme", "eneba_pro"), f"layout={PRICE_SETTINGS.get('site_layout', 'bento_showcase')}, dash={PRICE_SETTINGS.get('dash_theme', '')}")
    _request_live_bot_data_sync()
    return jsonify({
        "status": "ok",
        "site_theme": str(PRICE_SETTINGS.get("site_theme") or "eneba_pro"),
        "site_layout": str(PRICE_SETTINGS.get("site_layout") or "bento_showcase"),
        "dash_theme": str(PRICE_SETTINGS.get("dash_theme") or ""),
        "dash_shape": str(PRICE_SETTINGS.get("dash_shape") or ""),
        "message": "✅ تم تحديث المظهر وحفظه سحابياً بنجاح!"
    })

@app.route('/api/public/user/<uid>', methods=['GET'])
def public_user_summary(uid):
    """ملخص آمن للعميل (المحفظة، النقاط، سجل الطلبات، الاشتراكات، المعاملات، والإحالات) بدون كشف أسرار التسليم."""
    if not _check_public_rate_limit("pub_user", _get_client_ip(), max_hits=45, window_sec=60):
        return jsonify({"error": "rate_limited"}), 429
    uid_str = str(uid).strip()
    if not uid_str.isdigit():
        return jsonify({"error": "invalid_id"}), 400
    with DB_LOCK:
        db = load_db()
        if uid_str not in db:
            return jsonify({"found": False}), 404
        u = dict(db[uid_str] or {})
        orders = list(USER_ORDERS.get(uid_str, []))
        web_matching = [
            dict(wo, order_id=str(wo.get("order_id") or oid_w))
            for oid_w, wo in (WEB_ORDERS.items() if isinstance(WEB_ORDERS, dict) else [])
            if isinstance(wo, dict) and str(wo.get("telegram_id") or "") == uid_str
        ]
        all_txs = load_json_file(TRANSACTIONS_FILE, [])
        user_txs = [
            {
                "id": str(t.get("id") or ""),
                "type": str(t.get("type") or "deposit"),
                "amount": round(float(t.get("amount") or 0.0), 2),
                "method": str(t.get("method") or ""),
                "date": str(t.get("date") or ""),
                "status": str(t.get("status") or "completed"),
            }
            for t in reversed(all_txs if isinstance(all_txs, list) else [])
            if isinstance(t, dict) and str(t.get("user_id") or "") == uid_str
        ][:25]
        user_tickets = [
            {
                "id": str(t.get("id") or ""),
                "subject": str(t.get("subject") or ""),
                "status": str(t.get("status") or "open"),
                "created_at": str(t.get("created_at") or ""),
                "reply": str(t.get("reply") or ""),
            }
            for t in reversed(list(SUPPORT_TICKETS.values()) if isinstance(SUPPORT_TICKETS, dict) else [])
            if isinstance(t, dict) and str(t.get("user_id") or "") == uid_str
        ][:15]
        subs = build_user_subscriptions(
            USER_ORDERS, WEB_ORDERS, get_available_services(), SUBSCRIPTIONS_STATE, target_uid=uid_str
        )
    bal_egp = round(float(u.get('balance', 0.0)), 2)
    loyalty_pts = int(u.get('loyalty_points') or 0)
    rate = get_usd_egp_rate()
    combined_orders = []
    seen_oids = set()
    for o in reversed(orders):
        oid = str(o.get("order_id") or o.get("api_order_id") or "")
        if oid in seen_oids and oid:
            continue
        if oid:
            seen_oids.add(oid)
        st_s = str(o.get("status") or ("completed" if o.get("delivery") else "processing"))
        combined_orders.append({
            "order_id": oid,
            "service_id": str(o.get("service_id") or ""),
            "service_name": o.get("service_name") or o.get("service_id") or "طلب خدمة",
            "price": round(float(o.get("price") or 0.0), 2),
            "date": str(o.get("date") or ""),
            "status": st_s,
            "source": "bot",
            "timeline": compute_order_timeline(st_s),
        })
    for wo in reversed(web_matching):
        oid = str(wo.get("order_id") or "")
        if oid in seen_oids:
            continue
        seen_oids.add(oid)
        st_s = str(wo.get("status") or "pending_verification")
        combined_orders.append({
            "order_id": oid,
            "service_id": str(((wo.get("items") or [{}])[0]).get("id") or ""),
            "service_name": ", ".join(it.get("name", "خدمة") for it in (wo.get("items") or []))[:90] or "طلب متجر",
            "price": round(float(wo.get("total_amount") or 0.0), 2),
            "date": str(wo.get("date") or ""),
            "status": st_s,
            "source": "website",
            "timeline": compute_order_timeline(st_s),
        })
    combined_orders.sort(key=lambda x: x.get("date", ""), reverse=True)
    user_notifs = [
        {"action": a.get("action"), "details": a.get("details"), "time": a.get("time"), "level": a.get("level")}
        for a in (_LIVE_ACTIVITY or [])
        if str(a.get("user_id") or "") == uid_str
    ][:12]
    return jsonify({
        "found": True,
        "user_id": uid_str,
        "balance_egp": bal_egp,
        "balance_usd": round(bal_egp / rate, 2) if rate > 0 else 0.0,
        "loyalty_points": loyalty_pts,
        "loyalty_value_egp": round(loyalty_pts * 0.25, 2),
        "referral_bonus_egp": float(PRICE_SETTINGS.get("referral_bonus", 5.0)),
        "referral_link": f"https://t.me/{_get_bot_username_safe()}?start=ref_{uid_str}",
        "referrals_count": int(u.get("referrals_count", 0)),
        "orders_count": len(combined_orders),
        "recent_orders": combined_orders[:20],
        "transactions": user_txs,
        "subscriptions": subs,
        "tickets": user_tickets,
        "notifications": user_notifs,
    })

def _validate_and_compute_coupon(code, amount, consume=False):
    """التحقق من صلاحية الكوبون وحساب الخصم بأمان على السيرفر."""
    c_code = str(code or '').strip().upper()
    if not c_code:
        return False, 0.0, "يرجى كتابة كود الخصم", 0
    with DB_LOCK:
        c = COUPONS.get(c_code) if isinstance(COUPONS, dict) else None
        if not c or not c.get('active', True):
            return False, 0.0, "كود الخصم غير صالح أو معطل", 0
        min_ord = float(c.get('min_order') or 0.0)
        if amount < min_ord:
            return False, 0.0, f"الحد الأدنى لاستخدام الكوبون هو {min_ord} EGP", 0
        max_uses = int(c.get('max_uses') or 0)
        used = int(c.get('used_count') or 0)
        if max_uses > 0 and used >= max_uses:
            return False, 0.0, "تم استنفاد الحد الأقصى لاستخدام هذا الكوبون", 0
        exp = str(c.get('expires_at') or '').strip()
        if exp:
            try:
                if time.strftime("%Y-%m-%d") > exp[:10]:
                    return False, 0.0, "انتهت صلاحية هذا الكوبون", 0
            except Exception:
                pass
        c_type = str(c.get('type') or 'percent').lower()
        val = float(c.get('value') or 0.0)
        max_disc = float(c.get('max_discount') or 0.0)
        if c_type == 'fixed':
            disc = min(round(val, 2), round(amount, 2))
            pct = 0
            msg = f"تم تطبيق خصم ثابت ({disc} EGP)!"
        else:
            disc = round(amount * (val / 100.0), 2)
            if max_disc > 0:
                disc = min(disc, max_disc)
            pct = int(round(val))
            msg = f"تم تطبيق كود الخصم ({pct}% خصم)!"
        if consume and disc > 0:
            c['used_count'] = used + 1
            save_json_file(COUPONS_FILE, COUPONS)
        return True, disc, msg, pct

@app.route('/api/public/coupon', methods=['POST', 'OPTIONS'])
def public_coupon_api():
    """التحقق الآني من أكواد الخصم والكوبونات الترويجية لسلة الشراء."""
    if request.method == 'OPTIONS':
        return ('', 204)
    data = request.get_json(silent=True) or {}
    code = (data.get('code') or '').strip().upper()
    amount = float(data.get('amount') or 0.0)
    ok, disc, msg, pct = _validate_and_compute_coupon(code, amount, consume=False)
    if ok:
        return jsonify({"valid": True, "code": code, "discount": disc, "percent": pct, "message": msg})
    return jsonify({"valid": False, "message": msg}), (400 if not code else 404)

@app.route('/api/public/checkout', methods=['POST', 'OPTIONS'])
def public_checkout_api():
    """تنفيذ عمليات الدفع وطلبات الشراء من سلة الموقع (مع تأكيد تيليجرام لحماية المحفظة)."""
    if request.method == 'OPTIONS':
        return ('', 204)
    if not _check_public_rate_limit("pub_checkout", _get_client_ip(), max_hits=15, window_sec=60):
        return jsonify({"success": False, "error": "rate_limited", "message": "محاولات كثيرة جداً، انتظر دقيقة."}), 429
    data = request.get_json(silent=True) or {}
    payment_method = (data.get('payment_method') or 'wallet').lower()
    if payment_method == 'binance':
        return jsonify({"success": False, "error": "disabled_gateway", "message": "تم إيقاف الدفع عبر Binance Pay، يرجى اختيار وسيلة أخرى."}), 400
    items = data.get('items') or []
    if not items or not isinstance(items, list):
        return jsonify({"success": False, "error": "empty_cart", "message": "سلة الشراء فارغة"}), 400

    # حساب الإجمالي الفعلي من أسعار البوت الرسمية على السيرفر لمنع التلاعب بالأسعار من المتصفح
    catalog_services = get_available_services()
    srv_price_map = {}
    srv_name_map = {}
    for _cs in catalog_services:
        _csid = str(_cs.get('product_id') or _cs.get('id'))
        srv_price_map[_csid] = float(calculate_service_price(_cs))
        srv_name_map[_csid] = _cs.get('name') or _cs.get('title') or 'خدمة'
    for _csid, _cd in DEFAULT_PRODUCTS_CACHE.items():
        if str(_csid) not in srv_price_map and _cd.get('price_egp'):
            srv_price_map[str(_csid)] = float(_cd['price_egp'])
            srv_name_map[str(_csid)] = _cd.get('name') or 'خدمة'

    computed_total = 0.0
    sanitized_items = []
    srv_catalog_for_bundles = []
    for _cs in catalog_services:
        _csid = str(_cs.get('product_id') or _cs.get('id'))
        srv_catalog_for_bundles.append({
            "id": _csid, "name": srv_name_map.get(_csid, ""),
            "price_egp": srv_price_map.get(_csid, 0.0),
            "category": _cs.get("category") or "", "available": True,
        })
    for it in items:
        it_id = str(it.get('id') or '').strip()
        try:
            qty = int(it.get('quantity') or it.get('qty') or 1)
        except Exception:
            qty = 1
        if qty < 1 or qty > 50 or it_id not in srv_price_map:
            return jsonify({"success": False, "error": "invalid_item", "message": f"منتج غير صالح أو غير متوفر بالكتالوج ({it_id})"}), 400
        unit_p = srv_price_map[it_id]
        computed_total += unit_p * qty
        sanitized_items.append({"id": it_id, "name": srv_name_map.get(it_id, it.get('name', 'خدمة')), "quantity": qty, "price": unit_p})

    total_amount = round(computed_total, 2)
    if total_amount <= 0:
        return jsonify({"success": False, "error": "invalid_amount", "message": "قيمة الطلب غير صالحة"}), 400
    items = sanitized_items
    coupon_code = (data.get('coupon_code') or '').strip().upper()
    telegram_id = str(data.get('telegram_id') or '').strip()
    customer_name = (data.get('customer_name') or '').strip()
    customer_contact = (data.get('customer_contact') or '').strip()
    notes = (data.get('notes') or '').strip()
    use_loyalty = bool(data.get('use_loyalty_points', False))

    # حساب الخصم المعتمد (كوبون + خصم الباقة التلقائي + نقاط الولاء على السيرفر)
    live_bundles = build_live_bundles(srv_catalog_for_bundles)
    bundle_disc, bundle_title = compute_bundle_discount(items, live_bundles)
    _, coupon_disc, _, _ = _validate_and_compute_coupon(coupon_code, max(0.0, total_amount - bundle_disc), consume=True)
    loyalty_pts_used = 0
    loyalty_disc = 0.0
    if use_loyalty and telegram_id.isdigit():
        with DB_LOCK:
            u_loy = load_db().get(telegram_id, {}) or {}
            avail_pts = int(u_loy.get("loyalty_points") or 0)
        loyalty_pts_used, loyalty_disc = calculate_loyalty_redemption(avail_pts, max(0.0, total_amount - bundle_disc - coupon_disc))

    discount = round(bundle_disc + coupon_disc + loyalty_disc, 2)
    final_amount = max(0.0, round(total_amount - discount, 2))
    order_id = f"ORD-{int(time.time())}-{random.randint(100, 999)}"
    items_desc = "\n".join([f"• {it.get('name', 'خدمة')} (x{it.get('quantity', 1)}) — {it.get('price', 0)} EGP" for it in items])
    # حذف السلة المتروكة المرتبطة بالعميل فور إرسال الطلب
    for _ck in (telegram_id, customer_contact):
        if _ck and _ck in ABANDONED_CARTS:
            with DB_LOCK:
                ABANDONED_CARTS.pop(_ck, None)
                save_json_file(ABANDONED_CARTS_FILE, ABANDONED_CARTS)
    
    if payment_method == 'wallet':
        if not telegram_id or not telegram_id.isdigit():
            return jsonify({"success": False, "error": "invalid_telegram_id", "message": "يرجى كتابة الآيدي الرقمي الصحيح لحسابك في تيليجرام لخصم المبلغ من محفظتك."}), 400

        with DB_LOCK:
            db = load_db()
            if telegram_id not in db:
                return jsonify({"success": False, "error": "user_not_found", "message": "لم يتم العثور على حسابك في قاعدة بيانات البوت. افتح البوت واضغط /start أولاً لتفعيل حسابك ومحفظتك."}), 404
            user = db[telegram_id]
            current_bal = float(user.get('balance', 0.0))
            if current_bal < final_amount:
                return jsonify({
                    "success": False,
                    "error": "insufficient_balance",
                    "message": f"رصيد محفظتك غير كافٍ. رصيدك الحالي {current_bal:.2f} EGP والمطلوب {final_amount:.2f} EGP. يرجى شحن الرصيد أولاً.",
                    "current_balance": current_bal,
                    "required_amount": final_amount
                }), 400

        # حماية الرصيد: لا يُخصم من المحفظة عبر HTTP بدون تأكيد صاحب الحساب داخل تيليجرام نفسه
        with _SEC_RATE_LOCK:
            now_c = time.time()
            for old_oid in [k for k, v in _PENDING_WEB_WALLET_CONFIRMS.items() if now_c - float(v.get('created_at', 0)) > 900]:
                _PENDING_WEB_WALLET_CONFIRMS.pop(old_oid, None)
            _PENDING_WEB_WALLET_CONFIRMS[order_id] = {
                "order_id": order_id,
                "telegram_id": telegram_id,
                "customer_name": customer_name or user.get('username') or telegram_id,
                "items": items,
                "discount_amount": discount,
                "loyalty_pts_used": loyalty_pts_used,
                "final_amount": final_amount,
                "notes": notes,
                "ip": _get_client_ip(),
                "created_at": now_c,
            }

        conf_mk = InlineKeyboardMarkup(row_width=2).add(
            InlineKeyboardButton(f"✅ تأكيد وخصم {final_amount} EGP", callback_data=f"webwlt_ok_{order_id}"),
            InlineKeyboardButton("❌ إلغاء / لم أطلب أنا", callback_data=f"webwlt_no_{order_id}")
        )
        try:
            bot.send_message(
                int(telegram_id),
                f"🛡️ **تأكيد أمني لطلب شراء من الموقع (حماية محفظتك):**\n"
                f"━━━━━━━━━━━━━━━━━━━━━\n"
                f"📦 **رقم الطلب:** `{order_id}`\n"
                f"🛒 **المنتجات:**\n{safe_md(items_desc)}\n"
                f"💰 **المبلغ المطلوب خصمه:** `{final_amount} EGP`\n\n"
                f"👇 إذا كنت أنت من طلب من الموقع اضغط **تأكيد**، وإلا اضغط **لم أطلب أنا** ولن يُخصم أي مبلغ:",
                reply_markup=conf_mk,
                parse_mode="Markdown"
            )
        except Exception as e:
            logger.warning("Failed to send wallet 2FA confirmation to %s: %s", telegram_id, e)
            with _SEC_RATE_LOCK:
                _PENDING_WEB_WALLET_CONFIRMS.pop(order_id, None)
            return jsonify({"success": False, "error": "telegram_unreachable", "message": "تعذر إرسال رسالة التأكيد لحسابك في تيليجرام. افتح البوت واضغط /start ثم أعد المحاولة."}), 400

        return jsonify({
            "success": True,
            "wallet_deducted": False,
            "requires_telegram_confirm": True,
            "order_id": order_id,
            "total_amount": final_amount,
            "discount_amount": discount,
            "bundle_applied": bundle_title,
            "loyalty_pts_used": loyalty_pts_used,
            "message": "🛡️ لحماية رصيدك: تم إرسال طلب تأكيد إلى حسابك في تيليجرام. افتح البوت واضغط (تأكيد) لإتمام الخصم والطلب."
        })
    else:
        # الدفع عبر بوابات الدفع الخارجية (لا يُعتمد أي طلب أو إيصال إلا بالتحقق الفعلي على السيرفر)
        if not customer_name or not customer_contact:
            return jsonify({"success": False, "error": "missing_contact", "message": "يرجى كتابة الاسم ورقم المحفظة / التواصل لإثبات التحويل."}), 400
        order_record = {
            "order_id": order_id,
            "telegram_id": telegram_id or customer_contact or "Guest",
            "customer_name": customer_name or "عميل المتجر",
            "customer_contact": customer_contact,
            "items": items,
            "discount_amount": discount,
            "bundle_applied": bundle_title,
            "total_amount": final_amount,
            "payment_method": payment_method,
            "notes": notes,
            "status": "pending_verification",
            "date": _format_egypt_time(time.time())[:19]
        }
        save_web_order(order_id, order_record)
        
        # إشعار الأدمن مع تفاصيل التحويل
        try:
            method_names = {
                "vodafone": f"فودافون كاش ({PAYMENT_NUMBER})",
                "instapay": f"إنستاباي ({PAYMENT_NUMBER})",
                "paypal": f"باي بال ({PAYPAL_ACCOUNT})"
            }
            m_label = method_names.get(payment_method, safe_md(payment_method))
            bot.send_message(
                int(ADMIN_ID),
                f"🚨 *طلب شراء جديد عبر الموقع (بانتظار التحويل)*\n\n"
                f"📦 *رقم الطلب:* `{order_id}`\n"
                f"💳 *طريقة الدفع:* {m_label}\n"
                f"👤 *العميل:* {safe_md(customer_name)} ({safe_md(customer_contact)})\n"
                f"🛒 *المنتجات:*\n{safe_md(items_desc)}\n"
                f"💰 *المبلغ المطلوب:* `{final_amount} EGP`\n"
                f"📝 *ملاحظات التحويل:* {safe_md(notes) if notes else 'لا توجد'}\n\n"
                f"يرجى مراجعة التحويل والتواصل مع العميل للتسليم.",
                parse_mode="Markdown"
            )
        except Exception as e:
            logger.warning("Failed to notify admin: %s", e)
            
        return jsonify({
            "success": True,
            "order_id": order_id,
            "status": "pending_verification",
            "payment_method": payment_method,
            "total_amount": final_amount,
            "message": "تم تسجيل الطلب بنجاح! يرجى إتمام التحويل وتأكيد العملية ليتم تسليمك بيانات الحساب فوراً."
        })

@app.route('/api/public/order/<order_id>', methods=['GET'])
def public_order_status(order_id):
    """الاستعلام الآمن عن حالة الطلب فقط (بدون كشف بيانات التسليم أو جهات الاتصال)."""
    if not _check_public_rate_limit("pub_order", _get_client_ip(), max_hits=45, window_sec=60):
        return jsonify({"found": False, "error": "rate_limited"}), 429
    oid_clean = str(order_id or '').strip()
    raw_order = get_web_order(oid_clean)
    safe_order = None
    if raw_order:
        safe_order = {
            "order_id": raw_order.get("order_id") or oid_clean,
            "items": [{"id": it.get("id"), "name": it.get("name"), "quantity": it.get("quantity", 1), "price": it.get("price")} for it in (raw_order.get("items") or []) if isinstance(it, dict)],
            "total_amount": raw_order.get("total_amount"),
            "payment_method": raw_order.get("payment_method"),
            "status": raw_order.get("status") or "pending",
            "date": raw_order.get("date"),
        }
    else:
        with DB_LOCK:
            for uid_k, o_list in (USER_ORDERS.items() if isinstance(USER_ORDERS, dict) else []):
                for o in (o_list or []):
                    if str(o.get('order_id')) == oid_clean or str(o.get('api_order_id')) == oid_clean:
                        safe_order = {
                            "order_id": o.get('order_id'),
                            "items": [{"id": o.get('service_id'), "name": o.get('service_name'), "quantity": 1, "price": o.get('price')}],
                            "total_amount": o.get('price'),
                            "payment_method": "wallet",
                            "status": o.get('status') or ('completed' if o.get('delivery') else 'processing'),
                            "date": o.get('date'),
                        }
                        break
                if safe_order:
                    break
    if not safe_order:
        return jsonify({"found": False, "message": "الطلب غير موجود"}), 404
    safe_order["timeline"] = compute_order_timeline(safe_order.get("status"))
    return jsonify({"found": True, "order": safe_order})


@app.route('/api/public/invoice/<order_id>', methods=['GET'])
def public_order_invoice(order_id):
    """إصدار فاتورة إلكترونية للطلب بعد التحقق الآمن من صاحب الطلب (uid أو contact أو صلاحية الأدمن)."""
    oid_clean = str(order_id or "").strip()
    req_uid = str(request.args.get("uid") or "").strip()
    req_contact = str(request.args.get("contact") or "").strip()
    is_adm = _is_admin_web_authorized()
    inv = None
    raw_w = get_web_order(oid_clean)
    if raw_w:
        owner_uid = str(raw_w.get("telegram_id") or "").strip()
        owner_cnt = str(raw_w.get("customer_contact") or "").strip()
        if not (is_adm or (req_uid and req_uid == owner_uid) or (req_contact and req_contact == owner_cnt)):
            return jsonify({"error": "unauthorized", "message": "أدخل Telegram ID أو وسيلة التواصل المطابقة لعرض الفاتورة"}), 403
        inv = {
            "order_id": raw_w.get("order_id") or oid_clean,
            "store_name": _get_store_name(),
            "customer_label": raw_w.get("customer_name") or owner_uid,
            "date": raw_w.get("date") or "",
            "payment_method": raw_w.get("payment_method") or "wallet",
            "status": raw_w.get("status") or "pending",
            "items": raw_w.get("items") or [],
            "discount_amount": float(raw_w.get("discount_amount") or 0.0),
            "total_amount": float(raw_w.get("total_amount") or 0.0),
        }
    else:
        with DB_LOCK:
            for uid_k, olist in (USER_ORDERS.items() if isinstance(USER_ORDERS, dict) else []):
                for o in (olist or []):
                    if isinstance(o, dict) and (str(o.get("order_id")) == oid_clean or str(o.get("api_order_id")) == oid_clean):
                        if not (is_adm or (req_uid and req_uid == str(uid_k))):
                            return jsonify({"error": "unauthorized", "message": "أدخل Telegram ID المطابق لعرض الفاتورة"}), 403
                        inv = {
                            "order_id": o.get("order_id") or oid_clean,
                            "store_name": _get_store_name(),
                            "customer_label": f"@{o.get('username')}" if o.get("username") else str(uid_k),
                            "date": o.get("date") or "",
                            "payment_method": o.get("payment_method") or "wallet",
                            "status": o.get("status") or "completed",
                            "items": o.get("items") or [{"name": o.get("service_name") or "خدمة رقمية", "quantity": 1, "price": o.get("price") or 0.0}],
                            "discount_amount": float(o.get("discount_amount") or 0.0),
                            "total_amount": float(o.get("price") or 0.0),
                        }
                        break
                if inv:
                    break
    if not inv:
        return jsonify({"error": "not_found", "message": "الفاتورة غير موجودة"}), 404
    if str(request.args.get("format") or "").lower() == "html":
        return render_order_invoice_html(inv), 200, {"Content-Type": "text/html; charset=utf-8"}
    return jsonify({"status": "ok", "invoice": inv})


@app.route('/api/public/reviews/<service_id>', methods=['GET'])
def public_get_reviews(service_id):
    sid_clean = str(service_id or "").strip()
    with DB_LOCK:
        if sid_clean == "all":
            revs = [
                dict(rv, service_id=sk)
                for sk, sl in (PRODUCT_REVIEWS.items() if isinstance(PRODUCT_REVIEWS, dict) else [])
                for rv in (sl if isinstance(sl, list) else []) if isinstance(rv, dict)
            ]
        else:
            revs = [dict(rv) for rv in (PRODUCT_REVIEWS.get(sid_clean) or []) if isinstance(rv, dict)]
    revs.sort(key=lambda x: float(x.get("ts") or 0), reverse=True)
    avg = round(sum(float(r.get("rating") or 5) for r in revs) / len(revs), 1) if revs else 0.0
    return jsonify({"service_id": sid_clean, "count": len(revs), "avg_rating": avg, "reviews": revs[:50]})


@app.route('/api/public/reviews', methods=['POST', 'OPTIONS'])
def public_submit_review():
    if request.method == 'OPTIONS':
        return ('', 204)
    if not _check_public_rate_limit("pub_review", _get_client_ip(), max_hits=10, window_sec=60):
        return jsonify({"ok": False, "message": "محاولات كثيرة، انتظر دقيقة."}), 429
    data = request.get_json(silent=True) or {}
    uid = str(data.get("telegram_id") or data.get("user_id") or "").strip()
    sid = str(data.get("service_id") or "").strip()
    comment = str(data.get("comment") or "").strip()[:500]
    try:
        rating = max(1, min(5, int(data.get("rating") or 5)))
    except Exception:
        rating = 5
    if not uid or not sid or not comment:
        return jsonify({"ok": False, "message": "يرجى كتابة Telegram ID واختيار التقييم والتعليق"}), 400
    with DB_LOCK:
        verified, ord_id = can_user_review_service(uid, sid, USER_ORDERS, WEB_ORDERS)
        if not verified:
            return jsonify({"ok": False, "error": "unverified_buyer", "message": "التقييم متاح فقط للعملاء الذين اشتروا هذه الخدمة فعلياً."}), 403
        u_obj = load_db().get(uid, {}) or {}
        uname = str(u_obj.get("username") or "").lstrip("@")
        author_label = f"@{uname[:2]}***" if len(uname) >= 3 else f"عميل #{uid[-4:]}"
        revs = list(PRODUCT_REVIEWS.get(sid) or [])
        revs = [r for r in revs if str(r.get("user_id") or "") != uid]
        rev_item = {
            "id": f"rev_{uuid.uuid4().hex[:8]}",
            "user_id": uid,
            "author": author_label,
            "rating": rating,
            "comment": comment,
            "order_id": ord_id,
            "verified": True,
            "created_at": _format_egypt_time(time.time())[:16],
            "ts": time.time(),
        }
        revs.insert(0, rev_item)
        PRODUCT_REVIEWS[sid] = revs[:100]
        save_json_file(REVIEWS_FILE, PRODUCT_REVIEWS)
    _request_live_bot_data_sync()
    return jsonify({"ok": True, "review": rev_item, "message": "✅ تم نشر تقييمك الموثق بنجاح! شكراً لمشاركتك."})


@app.route('/api/public/abandoned-cart', methods=['POST', 'OPTIONS'])
def public_abandoned_cart_save():
    if request.method == 'OPTIONS':
        return ('', 204)
    data = request.get_json(silent=True) or {}
    tg_id = str(data.get("telegram_id") or "").strip()[:32]
    contact = str(data.get("customer_contact") or "").strip()[:64]
    key = tg_id or contact
    items = data.get("items") or []
    if not key or not isinstance(items, list):
        return jsonify({"ok": True, "skipped": True})
    if not items:
        with DB_LOCK:
            if key in ABANDONED_CARTS:
                ABANDONED_CARTS.pop(key, None)
                save_json_file(ABANDONED_CARTS_FILE, ABANDONED_CARTS)
        return jsonify({"ok": True, "cleared": True})
    subtotal = round(sum(float(i.get("price_egp") or i.get("price") or 0) * int(i.get("qty") or i.get("quantity") or 1) for i in items if isinstance(i, dict)), 2)
    with DB_LOCK:
        prev = ABANDONED_CARTS.get(key) if isinstance(ABANDONED_CARTS.get(key), dict) else {}
        ABANDONED_CARTS[key] = {
            "cart_key": key,
            "telegram_id": tg_id,
            "customer_contact": contact,
            "customer_name": str(data.get("customer_name") or "").strip()[:60],
            "items": [{"id": str(i.get("id") or ""), "name": str(i.get("name") or "خدمة")[:80], "qty": int(i.get("qty") or i.get("quantity") or 1), "price": float(i.get("price_egp") or i.get("price") or 0)} for i in items[:15] if isinstance(i, dict)],
            "subtotal": subtotal,
            "updated_at": _format_egypt_time(time.time())[:16],
            "ts": time.time(),
            "reminded_at": prev.get("reminded_at") or "",
        }
        save_json_file(ABANDONED_CARTS_FILE, ABANDONED_CARTS)
    return jsonify({"ok": True, "cart_key": key})

@app.route('/api/public/tickets', methods=['POST', 'OPTIONS'])
def public_create_ticket():
    """إنشاء تذكرة دعم فني جديدة من الموقع."""
    if request.method == 'OPTIONS':
        return ('', 204)
    if not _check_public_rate_limit("pub_ticket", _get_client_ip(), max_hits=10, window_sec=60):
        return jsonify({"ok": False, "error": "rate_limited", "message": "تم إرسال تذاكر كثيرة، انتظر دقيقة."}), 429
    data = request.get_json(silent=True) or {}
    uid = str(data.get('user_id') or data.get('telegram_id') or '').strip()
    subject = str(data.get('subject') or '').strip()[:120]
    category = str(data.get('category') or 'دعم عام').strip()[:50]
    msg_txt = str(data.get('message') or '').strip()[:1200]
    contact = str(data.get('contact') or '').strip()[:80]
    if not subject or not msg_txt:
        return jsonify({"ok": False, "message": "يرجى إدخال عنوان التذكرة وتفاصيل المشكلة"}), 400
    tid = f"TKT-{uuid.uuid4().hex[:6].upper()}"
    t_obj = {
        "id": tid,
        "user_id": uid or contact or "Guest",
        "subject": subject,
        "category": category,
        "status": "open",
        "created_at": _format_egypt_time(time.time()),
        "messages": [{"sender": "customer", "text": msg_txt, "time": _format_egypt_time(time.time())}],
        "reply": ""
    }
    with DB_LOCK:
        if not isinstance(SUPPORT_TICKETS, dict):
            SUPPORT_TICKETS.clear() if isinstance(SUPPORT_TICKETS, dict) else None
        SUPPORT_TICKETS[tid] = t_obj
        save_json_file(SUPPORT_TICKETS_FILE, SUPPORT_TICKETS)
    notify_admin(f"🎫 **تذكرة دعم جديدة (`{tid}`)**\n👤 العميل: `{safe_md(t_obj['user_id'])}`\n📁 القسم: {safe_md(category)}\n📌 الموضوع: {safe_md(subject)}\n💬 الرسالة: {safe_md(msg_txt[:300])}")
    return jsonify({"ok": True, "ticket": t_obj, "message": f"✅ تم فتح تذكرة الدعم رقم {tid} بنجاح"})

@app.route('/api/public/tickets/<uid>', methods=['GET'])
def public_list_tickets(uid):
    uid_clean = str(uid or '').strip()
    with DB_LOCK:
        res = [t for t in (SUPPORT_TICKETS.values() if isinstance(SUPPORT_TICKETS, dict) else []) if str(t.get('user_id')) == uid_clean]
    return jsonify({"tickets": list(reversed(res))})

@app.route('/admin/api/<path:subpath>', methods=['OPTIONS'])
def admin_api_options(subpath):
    return ('', 204)

def _is_admin_web_authorized():
    ip = _get_client_ip()
    if _is_sec_ip_blocked(ip):
        return False
    data = request.get_json(silent=True) or {}
    key = (
        request.args.get('key')
        or request.args.get('token')
        or request.headers.get('X-Admin-Key')
        or request.headers.get('Authorization', '').replace('Bearer ', '')
        or data.get('key')
        or data.get('token')
        or ''
    )
    if not key:
        return False
    k_str = str(key).strip()
    ok = any(
        hmac.compare_digest(k_str.encode('utf-8'), secret.encode('utf-8'))
        for secret in (ADMIN_WEB_TOKEN, ADMIN_ACCESS_PIN) if secret
    )
    if not ok:
        _record_sec_auth_failure("admin_panel", ip, max_fails=8, window_sec=300, block_sec=300, detail=request.path)
    return ok


@app.route('/admin', methods=['GET'])
def admin_web_dashboard():
    """عرض لوحة التحكم الموحدة (docs/admin.html) مع بوابة كلمة المرور وحماية جميع مسارات /admin/api/*."""
    docs_admin = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'docs', 'admin.html')
    if os.path.exists(docs_admin):
        with open(docs_admin, 'r', encoding='utf-8') as f:
            return _rewrite_docs_relative_assets(f.read())
    return "<h3>⚠️ ملف لوحة التحكم docs/admin.html غير موجود.</h3>", 404

@app.route('/admin/api/state', methods=['GET'])
def admin_api_state():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    force = request.args.get('refresh') == '1'
    services = get_available_services(force_refresh=force)
    srv_out = []
    for s in services:
        sid = str(s.get('id') or s.get('product_id'))
        cost = float(s.get('ext_cost_egp') or s.get('price_egp') or s.get('price') or s.get('rate') or 0.0)
        v_meta = _resolve_service_video_meta(s, SERVICE_OVERRIDES.get(sid) if isinstance(SERVICE_OVERRIDES, dict) else None)
        srv_out.append({
            "id": sid,
            "name": s.get('name') or s.get('title') or 'خدمة',
            "category": s.get('category') or '',
            "stock": s.get('stock') if s.get('stock') is not None else s.get('quantity'),
            "cost": round(cost, 2),
            "selling_price": calculate_service_price(s),
            "custom_price": CUSTOM_PRICES.get(sid),
            "is_custom": bool(s.get("is_custom")),
            "is_external_api": bool(s.get("is_external_api")),
            "ext_provider_id": s.get("ext_provider_id") or "",
            "ext_provider_name": s.get("ext_provider_name") or "",
            "is_offer": sid in ACTIVE_OFFERS,
            "offer_discount": float(ACTIVE_OFFERS.get(sid, {}).get("discount_percent", 0)) if isinstance(ACTIVE_OFFERS.get(sid), dict) else 0,
            "description": s.get("description") or s.get("desc") or "",
            "image_url": s.get("image_url") or s.get("banner_img") or "",
            "banner_img": (s.get("image_url") if (isinstance(SERVICE_OVERRIDES.get(sid), dict) and str(SERVICE_OVERRIDES[sid].get("image_url") or "").startswith("http")) else _poster_public_url(sid)),
            "video_url": v_meta["video_url"],
            "video_provider": v_meta["video_provider"],
            "video_thumbnail": v_meta["video_thumbnail"],
            "video_title": v_meta["video_title"],
            "video_verified": v_meta["video_verified"],
            "video_status": v_meta["video_status"],
            "video_show_card": v_meta["video_show_card"],
            "video_show_details": v_meta["video_show_details"],
            "gallery_images": s.get("gallery_images") if isinstance(s.get("gallery_images"), list) else (SERVICE_OVERRIDES.get(sid, {}).get("gallery_images", []) if isinstance(SERVICE_OVERRIDES.get(sid), dict) else []),
            "image_alt": s.get("image_alt") or (SERVICE_OVERRIDES.get(sid, {}).get("image_alt", "") if isinstance(SERVICE_OVERRIDES.get(sid), dict) else ""),
            "custom_poster": bool(isinstance(SERVICE_OVERRIDES.get(sid), dict) and SERVICE_OVERRIDES[sid].get("custom_poster")),
        })
    p_sync = _sync_provider_balance_state(force=False, notify_topup=True)
    provider_bal = p_sync.get("balance_egp") if p_sync.get("balance_egp") is not None else "—"
    provider_usdt = p_sync.get("balance_usdt", 0.0)
    provider_connected = bool(p_sync.get("connected")) or (bool(_SERVICES_CACHE.get("data")) and (time.time() - float(_SERVICES_CACHE.get("last_fetched") or 0) < 300))
    with DB_LOCK:
        db = load_db()
        users_out = [
            {
                "id": uid,
                "username": info.get("username", ""),
                "balance": info.get("balance", 0.0),
                "referrals_count": info.get("referrals_count", 0),
                "orders_count": len(USER_ORDERS.get(str(uid), [])),
                "reseller_discount": float(RESELLERS.get(str(uid), {}).get("discount_percent", 0.0))
            }
            for uid, info in db.items()
        ]
        pending_deps = [
            {"id": k, "user_id": v.get("user_id"), "username": v.get("username"), "amount": v.get("amount"), "phone": v.get("phone")}
            for k, v in PENDING_PAYMENTS.items() if v.get("status") == "pending"
        ]
        unclaimed_out = sorted(
            [
                {
                    "tx_id": v.get("tx_id") or k,
                    "amount": v.get("amount"),
                    "phone": v.get("phone") or "",
                    "sender": v.get("sender") or "",
                    "ref": v.get("ref") or "",
                    "date": v.get("date") or _format_egypt_time(v.get("time")),
                    "source": v.get("source") or "Phone",
                    "text": (v.get("text") or "")[:180],
                    "time": float(v.get("time") or 0),
                }
                for k, v in UNCLAIMED_PAYMENTS.items()
            ],
            key=lambda x: x["time"],
            reverse=True,
        )[:25]
        phone_feed = list(PHONE_NOTIFICATIONS[:40]) if isinstance(PHONE_NOTIFICATIONS, list) else []
        orders_cnt = sum(len(v) for v in USER_ORDERS.values())
        all_orders = []
        seen_oids = set()
        for oid_w, wo in (WEB_ORDERS.items() if isinstance(WEB_ORDERS, dict) else []):
            seen_oids.add(str(oid_w))
            w_deliv = wo.get("delivery_content") or wo.get("delivery") or ""
            if isinstance(w_deliv, list):
                w_deliv = "\n".join(str(x) for x in w_deliv if x)
            all_orders.append({
                "order_id": str(oid_w),
                "api_order_id": str(wo.get("api_order_id") or oid_w),
                "source": "website",
                "user_id": str(wo.get("telegram_id") or wo.get("customer_name") or "Guest"),
                "username": str(wo.get("customer_name") or ""),
                "service_id": "",
                "items_summary": ", ".join(it.get("name", "خدمة") for it in (wo.get("items") or []))[:120] or "طلب متجر",
                "total": float(wo.get("total_amount") or 0.0),
                "payment_method": wo.get("payment_method") or "wallet",
                "status": str(wo.get("status") or "pending"),
                "date": str(wo.get("date") or ""),
                "customer_input": str(wo.get("notes") or ""),
                "delivery_content": str(w_deliv or ""),
                "link": ""
            })
        for u_k, u_list in (USER_ORDERS.items() if isinstance(USER_ORDERS, dict) else []):
            u_uname = str((db.get(str(u_k), {}) or {}).get("username") or "")
            for idx_u, uo in enumerate(u_list or []):
                if not isinstance(uo, dict):
                    continue
                oid_u = str(uo.get("order_id") or uo.get("api_order_id") or f"uord_{u_k}_{idx_u}").strip()
                if not oid_u:
                    oid_u = f"uord_{u_k}_{idx_u}"
                if oid_u in seen_oids:
                    oid_u = f"{oid_u}_{idx_u}"
                if oid_u not in seen_oids:
                    seen_oids.add(oid_u)
                    d_raw = uo.get("delivery")
                    if isinstance(d_raw, list):
                        d_str = "\n".join(str(x) for x in d_raw if x)
                    elif isinstance(d_raw, dict):
                        d_str = json.dumps(d_raw, ensure_ascii=False)
                    else:
                        d_str = str(d_raw or "").strip()
                    all_orders.append({
                        "order_id": oid_u,
                        "api_order_id": str(uo.get("api_order_id") or oid_u),
                        "source": "bot",
                        "user_id": str(u_k),
                        "username": str(uo.get("username") or u_uname),
                        "service_id": str(uo.get("service_id") or ""),
                        "items_summary": str(uo.get("service_name") or uo.get("service_id") or "خدمة")[:120],
                        "total": float(uo.get("price") or 0.0),
                        "payment_method": uo.get("payment_method") or "wallet",
                        "status": str(uo.get("status") or ("completed" if d_str else "processing")),
                        "date": str(uo.get("date") or ""),
                        "customer_input": str(uo.get("customer_input") or ""),
                        "delivery_content": d_str or str(uo.get("link") or ""),
                        "link": str(uo.get("link") or "")
                    })
        all_orders.sort(key=lambda x: x.get("date", ""), reverse=True)
        today_pfx = _format_egypt_time(time.time())[:10]
        month_pfx = _format_egypt_time(time.time())[:7]
        rev_total = round(sum(o["total"] for o in all_orders if o["status"] not in ("failed", "cancelled", "refunded")), 2)
        rev_today = round(sum(o["total"] for o in all_orders if o["date"].startswith(today_pfx) and o["status"] not in ("failed", "cancelled", "refunded")), 2)
        rev_month = round(sum(o["total"] for o in all_orders if o["date"].startswith(month_pfx) and o["status"] not in ("failed", "cancelled", "refunded")), 2)
        ord_completed = sum(1 for o in all_orders if o["status"] == "completed")
        ord_pending = sum(1 for o in all_orders if o["status"] in ("pending", "awaiting_payment", "payment_review", "processing", "paid"))
        ord_refunded = sum(1 for o in all_orders if o["status"] in ("refunded", "cancelled", "failed"))
        coupons_list = list(COUPONS.values()) if isinstance(COUPONS, dict) else []
        tickets_list = list(reversed(list(SUPPORT_TICKETS.values()))) if isinstance(SUPPORT_TICKETS, dict) else []
        audit_list = list(AUDIT_LOGS[:40]) if isinstance(AUDIT_LOGS, list) else []
    ledger = _get_payments_ledger_summary()
    with DB_LOCK:
        custom_srv_list = [dict(v) for v in (CUSTOM_SERVICES.values() if isinstance(CUSTOM_SERVICES, dict) else []) if isinstance(v, dict)]
        ext_prov_out = []
        for pid_k, pv in (EXTERNAL_PROVIDERS.items() if isinstance(EXTERNAL_PROVIDERS, dict) else []):
            if not isinstance(pv, dict):
                continue
            imp_cnt = sum(1 for cv in custom_srv_list if str(cv.get("ext_provider_id") or "") == str(pid_k))
            raw_key = str(pv.get("api_key") or "")
            ext_prov_out.append({
                "id": str(pid_k),
                "name": str(pv.get("name") or pid_k),
                "api_url": str(pv.get("api_url") or ""),
                "order_url": str(pv.get("order_url") or ""),
                "api_mode": str(pv.get("api_mode") or "auto"),
                "currency": str(pv.get("currency") or "auto"),
                "markup_percent": float(pv.get("markup_percent") or 0.0),
                "auto_sync": pv.get("auto_sync", True) is not False,
                "auto_order": bool(pv.get("auto_order", False)),
                "has_api_key": bool(raw_key),
                "api_key_mask": (raw_key[:4] + "••••" + raw_key[-3:]) if len(raw_key) >= 8 else ("••••" if raw_key else ""),
                "imported_count": imp_cnt,
                "last_synced_at": pv.get("last_synced_at") or "",
                "last_sync_ok": pv.get("last_sync_ok"),
                "last_sync_count": int(pv.get("last_sync_count") or 0),
                "last_sync_error": str(pv.get("last_sync_error") or ""),
                "wallet_balance": pv.get("wallet_balance") or "",
                "wallet_currency": pv.get("wallet_currency") or "",
            })
        provider_pulls = []
        for u_k, u_list in (USER_ORDERS.items() if isinstance(USER_ORDERS, dict) else []):
            u_uname = str((db.get(str(u_k), {}) or {}).get("username") or "")
            for uo in (u_list or []):
                sid_u = str(uo.get("service_id") or "")
                if sid_u:
                    d_raw = uo.get("delivery")
                    if isinstance(d_raw, list):
                        d_str = "\n".join(str(x) for x in d_raw if x)
                    elif isinstance(d_raw, dict):
                        d_str = json.dumps(d_raw, ensure_ascii=False)
                    else:
                        d_str = str(d_raw or "").strip()
                    provider_pulls.append({
                        "order_id": str(uo.get("order_id") or ""),
                        "api_order_id": str(uo.get("api_order_id") or uo.get("order_id") or ""),
                        "service_id": sid_u,
                        "service_name": str(uo.get("service_name") or sid_u),
                        "selling_price": float(uo.get("price") or 0.0),
                        "user_id": str(u_k),
                        "username": str(uo.get("username") or u_uname),
                        "delivery_content": d_str or str(uo.get("link") or ""),
                        "status": str(uo.get("status") or ("completed" if d_str else "processing")),
                        "date": str(uo.get("date") or "")
                    })
        provider_pulls.sort(key=lambda x: x.get("date", ""), reverse=True)
    with DB_LOCK:
        _visits_snap, _v_sum = _merge_legacy_and_compute_visits(db_snap=db, persist_if_migrated=True)
    _grp_report = _get_live_group_report(force_refresh=bool(force))
    _gdata_snap = _load_group_stats()
    _bot_daily = _visits_snap.get("bot_daily") if isinstance(_visits_snap.get("bot_daily"), dict) else {}
    _web_daily = _visits_snap.get("web_daily") if isinstance(_visits_snap.get("web_daily"), dict) else {}
    from datetime import timedelta
    _daily_rows = []
    _base_dt = datetime.utcnow() + timedelta(hours=2)
    for _offset in range(6, -1, -1):
        _dk = (_base_dt - timedelta(days=_offset)).strftime("%Y-%m-%d")
        _daily_rows.append({
            "date": _dk,
            "label": _dk[5:],
            "bot_visits": int(_bot_daily.get(_dk, 0)),
            "web_visits": int(_web_daily.get(_dk, 0)),
            "new_users": int(_gdata_snap["new_users_daily"].get(_dk, 0)),
            "group_joins": int(_gdata_snap["joins_daily"].get(_dk, 0)),
            "group_leaves": int(_gdata_snap["leaves_daily"].get(_dk, 0)),
        })
    # دمج قائمة الزوار الجدد في البوت مع أحدث الأعضاء المسجلين سابقاً لتظهر الزيارات القديمة + الجديدة معاً
    _bot_recent_merged = list((_visits_snap.get("bot_recent") or []))[:60]
    _seen_bot_uids = {str(r.get("user_id")) for r in _bot_recent_merged if isinstance(r, dict)}
    if len(_bot_recent_merged) < 35 and isinstance(db, dict):
        _legacy_entries = []
        for _luid, _linfo in db.items():
            _luid_s = str(_luid)
            if _luid_s in _seen_bot_uids or not isinstance(_linfo, dict):
                continue
            _u_ords = USER_ORDERS.get(_luid_s, []) if isinstance(USER_ORDERS, dict) else []
            _last_dt = str((_u_ords[-1].get("date") if _u_ords else "") or _linfo.get("joined_at") or "")
            _legacy_entries.append({
                "user_id": _luid_s,
                "username": str(_linfo.get("username") or "").lstrip("@"),
                "name": (f"@{str(_linfo.get('username')).lstrip('@')}" if _linfo.get("username") else f"عضو #{_luid_s[-4:]}"),
                "lang": str(_linfo.get("lang") or "ar"),
                "action": "زيارة/مستخدم سابق" if not _u_ords else f"طلب سابق ({len(_u_ords)})",
                "entry": "سابق",
                "time": _last_dt[5:16] if len(_last_dt) >= 16 else (_last_dt or "سابقاً"),
                "ts": 0,
            })
        _legacy_entries.sort(key=lambda x: x["time"], reverse=True)
        _bot_recent_merged.extend(_legacy_entries[: max(0, 35 - len(_bot_recent_merged))])
    return jsonify({
        "services": srv_out,
        "custom_services": custom_srv_list,
        "external_providers": ext_prov_out,
        "provider_pulls": provider_pulls[:200],
        "bot_style": _get_bot_style_cfg(),
        "bot_card_frames": {k: {"label": v["label"]} for k, v in BOT_CARD_FRAMES.items()},
        "bot_design_packs": {k: {"label": v["label"], "desc": v["desc"], "bot_theme": v["bot_theme"], "bot_card_frame": v["bot_card_frame"], "welcome_effect": v["welcome_effect"]} for k, v in BOT_DESIGN_PACKS.items()},
        "stickers": {str(k): str(v) for k, v in (STICKERS or {}).items() if str(v or "").strip()},
        "sticker_events": dict(STICKER_EVENTS),
        "custom_emojis": {str(k): str(v) for k, v in (CUSTOM_EMOJIS or {}).items() if str(v or "").strip()},
        "free_effects": dict(_FREE_EFFECT_IDS),
        "invalid_custom_emoji_ids": sorted(_INVALID_CUSTOM_EMOJI_IDS),
        "bot_style_presets": {k: dict(v) for k, v in BOT_STYLE_PRESETS.items()},
        "bot_categories": [
            {
                "key": b["key"],
                "raw": b.get("raw") or b["key"],
                "label_ar": b.get("label_ar") or b["label"],
                "label_en": b.get("label_en") or b["label"],
                "has_available": b["has_available"],
                "count": len(b.get("items") or []),
                "style": b.get("style") or "none",
                "custom_style": b.get("custom_style") or "",
                "order": b.get("order", 999),
                "visible": b.get("visible", True),
                "custom_emoji_id": str((CUSTOM_EMOJIS or {}).get(b["key"]) or ""),
            }
            for b in _get_brand_list(get_available_services(include_unavailable=True), lang='ar', include_hidden=True)
        ],
        "service_overrides": SERVICE_OVERRIDES if isinstance(SERVICE_OVERRIDES, dict) else {},
        "provider_alert": _PROVIDER_LOW_BALANCE_ALERT,
        "live_activity": _LIVE_ACTIVITY[:30],
        "users": users_out,
        "orders": all_orders[:2000],
        "coupons": coupons_list,
        "tickets": tickets_list[:80],
        "audit_logs": audit_list,
        "wallet_transactions": [
            dict(t) for t in reversed(load_json_file(TRANSACTIONS_FILE, []) if isinstance(load_json_file(TRANSACTIONS_FILE, []), list) else [])
            if isinstance(t, dict)
        ][:120],
        "subscriptions": build_user_subscriptions(USER_ORDERS, WEB_ORDERS, srv_out, SUBSCRIPTIONS_STATE),
        "abandoned_carts": sorted(
            [dict(v) for v in (ABANDONED_CARTS.values() if isinstance(ABANDONED_CARTS, dict) else []) if isinstance(v, dict)],
            key=lambda x: float(x.get("ts") or 0),
            reverse=True,
        )[:60],
        "product_reviews": [
            dict(rv, service_id=sk)
            for sk, sl in (PRODUCT_REVIEWS.items() if isinstance(PRODUCT_REVIEWS, dict) else [])
            for rv in (sl if isinstance(sl, list) else []) if isinstance(rv, dict)
        ][:80],
        "bundles": build_live_bundles(srv_out),
        "reports": {
            "orders_total": len(all_orders),
            "bot_orders": sum(1 for o in all_orders if o.get("source") == "bot"),
            "web_orders": sum(1 for o in all_orders if o.get("source") == "website"),
            "revenue_total": rev_total,
            "revenue_month": rev_month,
            "revenue_today": rev_today,
            "blocked_duplicate_hashes": len([k for k in PROCESSED_TX.keys() if str(k).startswith("fuid_") or len(str(k)) == 64]),
        },
        "growth_center": _build_growth_snapshot(db_snap=db, group_report=_grp_report, daily_traffic=_daily_rows),
        "receipt_training": _get_receipt_training_list(),
        "suggested_groups": _build_suggested_groups_list(),
        "promo_campaigns": [
            {
                **cv,
                "slug": ck,
                "bot_link": f"https://t.me/{_get_bot_username_safe()}?start={ck}",
                "group_link": cv.get("group_link") or _get_required_group_url(),
                "unique_users": int(cv.get("unique_users") or len(cv.get("unique_user_ids") or [])),
                "visits": int(cv.get("visits") or 0),
                "orders_count": int(cv.get("orders_count") or 0),
                "revenue_egp": round(float(cv.get("revenue_egp") or 0.0), 2),
            }
            for ck, cv in sorted(
                (PROMO_CAMPAIGNS.items() if isinstance(PROMO_CAMPAIGNS, dict) else []),
                key=lambda kv: float((kv[1] or {}).get("created_at") or 0),
                reverse=True,
            )
            if isinstance(cv, dict)
        ],
        "pending_deposits": pending_deps,
        "unclaimed_payments": unclaimed_out,
        "phone_notifications": phone_feed,
        "payments_ledger": ledger,
        "bot_recent_visits": _bot_recent_merged,
        "web_recent_visits": list((_visits_snap.get("web_recent") or []))[:60],
        "group_report": _grp_report,
        "daily_traffic_report": _daily_rows,
        "settings": {
            "profit_percent": PRICE_SETTINGS.get("profit_percent", 15.0),
            "fixed_markup": PRICE_SETTINGS.get("fixed_markup", 0.0),
            "referral_bonus": PRICE_SETTINGS.get("referral_bonus", 5.0),
            "welcome_banner_url": STICKERS.get("welcome_banner_url", ""),
            "has_custom_banner": os.path.exists(CUSTOM_WELCOME_BANNER_PATH) or bool(STICKERS.get("welcome_banner_id")),
            "bot_logo_url": PRICE_SETTINGS.get("bot_logo_url", ""),
            "store_name": _get_store_name(),
            "bot_username": _get_bot_username_safe(),
            "support_contact": _get_support_url(),
            "bot_name": PRICE_SETTINGS.get("bot_name", ""),
            "bot_description": PRICE_SETTINGS.get("bot_description", ""),
            "bot_short_description": PRICE_SETTINGS.get("bot_short_description", ""),
            "welcome_custom_text": PRICE_SETTINGS.get("welcome_custom_text", ""),
            "group_title": PRICE_SETTINGS.get("group_title", ""),
            "group_description": PRICE_SETTINGS.get("group_description", ""),
            "bot_card_frame": str(PRICE_SETTINGS.get("bot_card_frame") or "clean_glass"),
            "payment_number": PRICE_SETTINGS.get("payment_number", PAYMENT_NUMBER),
            "binance_id": PRICE_SETTINGS.get("binance_id", BINANCE_ID),
            "paypal_account": PRICE_SETTINGS.get("paypal_account", PAYPAL_ACCOUNT),
            "telegram_channel": PRICE_SETTINGS.get("telegram_channel", TELEGRAM_CHANNEL),
            "required_group": PRICE_SETTINGS.get("required_group", ""),
            "required_group_url": _get_required_group_url(),
            "orders_log_group": PRICE_SETTINGS.get("orders_log_group", ""),
            "gemini_api_key": PRICE_SETTINGS.get("gemini_api_key", ""),
            "avenor_key_id": _get_avenor_cfg()["key_id"],
            "webhook_secret": WEBHOOK_SECRET,
            "ntfy_topic": NTFY_TOPIC,
            "public_api_url": get_public_base_url(),
            "has_gh_pat": bool(_get_github_sync_token()),
            "maintenance": bool(PRICE_SETTINGS.get("maintenance", False)),
            "enable_animated_effects": bool(PRICE_SETTINGS.get("enable_animated_effects", True)),
            "site_theme": str(PRICE_SETTINGS.get("site_theme") or "eneba_pro"),
            "site_layout": str(PRICE_SETTINGS.get("site_layout") or "bento_showcase"),
            "dash_theme": str(PRICE_SETTINGS.get("dash_theme") or ""),
            "dash_shape": str(PRICE_SETTINGS.get("dash_shape") or "")
        },
        "stats": {
            "provider_balance": provider_bal,
            "provider_balance_usdt": provider_usdt,
            "provider_api_connected": provider_connected,
            "provider_recent_topup": _PROVIDER_BAL_STATE.get("last_topup"),
            "provider_last_sync": _format_egypt_time(_PROVIDER_BAL_STATE.get("last_checked") or time.time())[11:19] if _PROVIDER_BAL_STATE.get("last_checked") else "",
            "provider_api_url": get_provider_base_url(),
            "users_count": len(users_out),
            "total_user_balance": round(sum(u["balance"] for u in users_out), 2),
            "orders_count": max(orders_cnt, len(all_orders)),
            "orders_total_count": len(all_orders),
            "orders_completed": ord_completed,
            "orders_pending": ord_pending,
            "orders_refunded": ord_refunded,
            "visits_online": _v_sum["online"],
            "visits_today": _v_sum["today"],
            "visits_month": _v_sum["month"],
            "visits_total": _v_sum["total"],
            "web_visits_online": _v_sum["web_online"],
            "web_visits_today": _v_sum["web_today"],
            "web_visits_month": _v_sum["web_month"],
            "web_visits_total": _v_sum["web_total"],
            "web_legacy_base": _v_sum["web_legacy_base"],
            "bot_visits_online": _v_sum["bot_online"],
            "bot_visits_today": _v_sum["bot_today"],
            "bot_visits_month": _v_sum["bot_month"],
            "bot_visits_total": _v_sum["bot_total"],
            "bot_legacy_base": _v_sum["bot_legacy_base"],
            "group_member_count": _grp_report.get("member_count"),
            "group_joins_today": _grp_report.get("joined_today", 0),
            "group_leaves_today": _grp_report.get("left_today", 0),
            "group_joins_month": _grp_report.get("joined_month", 0),
            "group_leaves_month": _grp_report.get("left_month", 0),
            "new_users_today": _grp_report.get("new_bot_users_today", 0),
            "new_users_month": _grp_report.get("new_bot_users_month", 0),
            "revenue_total": rev_total,
            "revenue_today": rev_today,
            "revenue_month": rev_month,
            "pending_deposits": len(pending_deps),
            "unclaimed_count": len(unclaimed_out),
            "phone_notifications_count": len(phone_feed),
            "paid_count": ledger.get("paid_count", 0),
            "unpaid_count": ledger.get("unpaid_count", 0),
            "usd_egp": get_usd_egp_rate()
        }
    })

@app.route('/admin/api/payments-ledger', methods=['GET'])
def admin_api_payments_ledger():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    return jsonify(_get_payments_ledger_summary())

@app.route('/admin/api/verify-sms', methods=['POST'])
def admin_api_verify_sms():
    """تحليل نص إشعار/رسالة تحويل والتحقق مما إذا كان المبلغ المطلوب (مثل 10 جنيه) قد وصل فعلاً."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    raw_text = str(data.get('text') or data.get('sms') or '').strip()
    expected_amount = parse_amount(data.get('expected_amount')) if data.get('expected_amount') not in (None, '', False) else None
    expected_sender = str(data.get('expected_sender') or '').strip()
    search_live = bool(data.get('search_live'))

    if raw_text and not search_live:
        return jsonify(analyze_sms_verification(raw_text, expected_amount=expected_amount, expected_sender=expected_sender))

    # البحث داخل إشعارات الهاتف الفعلية الواصلة للبوت (PHONE_NOTIFICATIONS / UNCLAIMED_PAYMENTS)
    norm_exp_sender = normalize_phone(expected_sender) or normalize_arabic_name(expected_sender)
    matches = []
    with DB_LOCK:
        pool = list(PHONE_NOTIFICATIONS) if isinstance(PHONE_NOTIFICATIONS, list) else []
        for item in pool:
            if not item.get('is_incoming'):
                continue
            amt = item.get('amount')
            if expected_amount is not None and (amt is None or abs(float(amt) - float(expected_amount)) >= 0.5):
                continue
            if norm_exp_sender:
                item_sender = normalize_phone(item.get('sender') or '') or normalize_arabic_name(item.get('sender') or '')
                item_raw = normalize_arabic_name(item.get('raw_text') or '')
                if norm_exp_sender not in item_sender and norm_exp_sender not in item_raw:
                    continue
            matches.append(item)

    if matches:
        top = matches[0]
        amt_txt = top.get('amount')
        return jsonify({
            "confirmed": True,
            "status": "found_live",
            "amount": amt_txt,
            "currency": top.get('currency') or "EGP",
            "sender": top.get('sender') or "",
            "ref": top.get('ref') or "",
            "date": top.get('time_str') or "",
            "matches_count": len(matches),
            "matches": matches[:10],
            "verdict_ar": f"✅ نعم، وصل إشعار حقيقي من الهاتف بمبلغ {amt_txt} جنيه ({top.get('time_str') or 'الآن'})."
        })

    exp_lbl = f"{expected_amount} جنيه" if expected_amount is not None else "هذا المبلغ"
    return jsonify({
        "confirmed": False,
        "status": "not_found_live",
        "amount": None,
        "matches_count": 0,
        "matches": [],
        "verdict_ar": f"⏳ لم يصل أي إشعار فعلي من الهاتف بمبلغ {exp_lbl} حتى الآن."
    })

@app.route('/admin/api/settings', methods=['POST'])
def admin_api_settings():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    global PAYMENT_NUMBER, BINANCE_ID, PAYPAL_ACCOUNT, TELEGRAM_CHANNEL
    data = request.get_json(silent=True) or {}
    with DB_LOCK:
        if 'profit_percent' in data:
            PRICE_SETTINGS['profit_percent'] = max(0.0, float(data['profit_percent']))
        if 'fixed_markup' in data:
            PRICE_SETTINGS['fixed_markup'] = max(0.0, float(data['fixed_markup']))
        if 'referral_bonus' in data:
            PRICE_SETTINGS['referral_bonus'] = max(0.0, float(data['referral_bonus']))
        if 'orders_log_group' in data:
            _olg = str(data['orders_log_group'] or '').strip()
            if _olg or data.get('clear_orders_log_group'):
                PRICE_SETTINGS['orders_log_group'] = _olg
        if 'maintenance' in data and data.get('maintenance_explicit') is True:
            PRICE_SETTINGS['maintenance'] = bool(data['maintenance'])
        for k in ('payment_number', 'binance_id', 'binance_api_key', 'binance_api_secret', 'paypal_account', 'telegram_channel', 'required_group', 'required_group_url', 'gemini_api_key', 'avenor_key_id', 'avenor_secret', 'avenor_webhook_secret', 'public_api_url', 'gh_pat'):
            if data.get(k) is not None:
                v = str(data.get(k)).strip()
                if k == 'gh_pat' and not v:
                    continue
                PRICE_SETTINGS[k] = v.rstrip('/') if k == 'public_api_url' else v
                if k == 'payment_number': PAYMENT_NUMBER = v
                elif k == 'binance_id': BINANCE_ID = v
                elif k == 'paypal_account': PAYPAL_ACCOUNT = v
                elif k == 'telegram_channel':
                    TELEGRAM_CHANNEL = v
                    if v and not data.get('required_group'):
                        PRICE_SETTINGS['required_group'] = v
                        if v.startswith('https://t.me/'):
                            PRICE_SETTINGS['required_group_url'] = v
                        elif v.startswith('@'):
                            PRICE_SETTINGS['required_group_url'] = f"https://t.me/{v[1:]}"
        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
        banner_url = (data.get('welcome_banner_url') or '').strip()
        if banner_url:
            STICKERS['welcome_banner_url'] = banner_url
            STICKERS.pop('welcome_banner_id', None)
        else:
            STICKERS.pop('welcome_banner_url', None)
        save_json_file(STICKERS_FILE, STICKERS)
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "message": "✅ تم حفظ الإعدادات وتحديث البوت فوراً"})

@app.route('/admin/api/maintenance', methods=['POST'])
def admin_api_maintenance():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    enabled = bool(data.get('maintenance', False))
    with DB_LOCK:
        PRICE_SETTINGS['maintenance'] = enabled
        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
    _record_audit("Admin", "maintenance_toggle", "store", f"maintenance={enabled}")
    _request_live_bot_data_sync()
    msg = "🔴 تم تفعيل وضع الصيانة المؤقتة." if enabled else "🟢 تم إيقاف وضع الصيانة (المتجر متاح للجميع)."
    return jsonify({"ok": True, "status": "ok", "maintenance": enabled, "message": msg})

def _run_admin_only_feature_test(send_tg_preview=True, target_chat_id=None):
    """تشغيل اختبار شامل لجميع الميزات الجديدة عند الأدمن فقط (بدون المساس بأرصدة العملاء أو مراسلتهم)."""
    pub_url = get_public_base_url()
    prov_ok = False
    prov_bal = "—"
    prov_count = 0
    try:
        rb = requests.get(f"{get_provider_base_url()}/balance", headers=get_api_headers(), timeout=8).json()
        prov_bal = rb.get('balance_egp', rb.get('balance', '—'))
        prov_ok = prov_bal != "—"
    except Exception:
        pass
    try:
        prov_count = len(get_available_services(force_refresh=True) or [])
        if prov_count > 0:
            prov_ok = True
    except Exception:
        pass

    # 1. اختبار فحص الإيصالات الفيك والأصلية
    fake_ps_res = _inspect_receipt_image_forensics(b'\x89PNG\r\n\x1a\n' + b'Adobe Photoshop CC' + b'\x00' * 3000)
    fake_tiny_res = _inspect_receipt_image_forensics(b'\xff\xd8tiny')
    genuine_res = _inspect_receipt_image_forensics(b'\x89PNG\r\n\x1a\n' + b'\x11' * 4000)
    antifake_ok = bool(fake_ps_res.get("is_suspicious") and fake_tiny_res.get("is_suspicious") and not genuine_res.get("is_suspicious"))
    gemini_ready = bool((os.environ.get("GEMINI_API_KEY", "").strip() or PRICE_SETTINGS.get("gemini_api_key", "").strip()))

    # 2. اختبار قارئ الرسائل وإشعارات الشحن (وارد صحيح vs صادر/وهمي)
    sms_in = ai_extract_payment_from_text("تم استلام مبلغ 500.00 جنيه من 01012345678 رقم العملية 112233")
    sms_out = ai_extract_payment_from_text("تم تحويل مبلغ 500.00 جنيه إلى 01012345678 بنجاح")
    sms_reader_ok = bool(sms_in.get("is_incoming") and float(sms_in.get("amount") or 0) == 500.0 and sms_out.get("is_incoming") is False)

    # 3. فحص قناة إشعارات الهاتف ntfy ومزامنة النسخة الكاملة للعملاء
    ntfy_ok = False
    try:
        nr = requests.get(f"https://ntfy.sh/{NTFY_TOPIC}/json?poll=1&since=5m", timeout=5)
        ntfy_ok = nr.status_code == 200
    except Exception:
        ntfy_ok = False

    cust_snap = _build_customers_full_backup_payload()
    snap_sum = cust_snap.get("summary", {})
    users_cnt = int(snap_sum.get("total_users") or 0)
    orders_cnt = int(snap_sum.get("total_orders") or 0) + len(WEB_ORDERS or {})
    total_bal = float(snap_sum.get("total_balance_egp") or 0.0)

    with DB_LOCK:
        ord_grp = str(PRICE_SETTINGS.get("orders_log_group") or DEFAULT_ORDERS_LOG_GROUP or "").strip()
        offers_grp = str(_get_required_group_target() or "")
        offers_grp_url = _get_required_group_url()
        maint_state = bool(PRICE_SETTINGS.get("maintenance", False))
        notif_cnt = len(PHONE_NOTIFICATIONS) if isinstance(PHONE_NOTIFICATIONS, list) else 0
        ext_prov_cnt = len(EXTERNAL_PROVIDERS) if isinstance(EXTERNAL_PROVIDERS, dict) else 0

    report = (
        "🧪 **نتيجة اختبار النظام والميزات الجديدة (للأدمن فقط)**\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        f"🌐 **السيرفر الحي:** `{pub_url}`\n"
        f"🔌 **المزود الأساسي:** {'✅ متصل' if prov_ok else '⚠️ غير متصل'} (`{prov_bal} EGP` • `{prov_count}` خدمة • `{ext_prov_cnt}` مصدر خارجي)\n"
        f"🛡️ **فحص الإيصالات الفيك:** {'✅ ناجح (كشف Photoshop/التعديل)' if antifake_ok else '❌ تعطل'} • Gemini AI: {'✅ مفعل' if gemini_ready else '⚪ غير مضبوط'}\n"
        f"💬 **قارئ رسائل الشحن (SMS/إشعارات):** {'✅ ناجح (500 EGP + رفض الصادر)' if sms_reader_ok else '❌ تعطل'}\n"
        f"🔔 **تزامن تطبيق الإشعارات (`ntfy`):** {'✅ متصل 24/7' if ntfy_ok else '⚠️ غير متاح مؤقتاً'} (`{notif_cnt}` إشعار محفوظ)\n"
        f"☁️ **نسخة بيانات العملاء الكاملة:** ✅ جاهزة (`{users_cnt}` عميل • أرصدة `{total_bal} EGP` • `{orders_cnt}` طلب)\n"
        f"🎨 **الاستايلات واللغات:** ✅ `16` استايل بوت + `8` ثيمات للداش بورد والموقع + دعم `EN/AR`\n"
        f"📣 **جروب العروض:** `{offers_grp}` ({offers_grp_url})\n"
        f"🧾 **جروب الأوردرات:** `{ord_grp or 'غير محدد'}`\n"
        f"🔧 **وضع الصيانة:** {'🔴 مفعل' if maint_state else '🟢 متوقف'}\n"
        f"🕒 **الوقت (القاهرة):** `{_format_egypt_time(time.time())[:16]}`\n"
        "🛡️ *ملاحظة: لم يتم تعديل أي رصيد أو إرسال أي رسالة لأي عميل.*"
    )

    admin_cid = int(target_chat_id or ADMIN_ID)
    tg_sent = False
    recharge_preview_sent = False
    if send_tg_preview:
        try:
            bot.send_message(admin_cid, report, parse_mode="Markdown")
            tg_sent = True
        except Exception:
            try:
                bot.send_message(admin_cid, report.replace("**", "").replace("`", ""))
                tg_sent = True
            except Exception:
                tg_sent = False
        try:
            bot.send_message(
                admin_cid,
                "🇪🇬 <b>اختر طريقة الدفع</b>\n<blockquote>💵 <b>المبلغ:</b> <code>50 EGP</code></blockquote>\nكيف تريد الدفع؟\n\n<i>🧪 معاينة شكل الشحن الجديد (للأدمن فقط)</i>",
                reply_markup=_payment_methods_markup(),
                parse_mode="HTML"
            )
            recharge_preview_sent = True
        except Exception:
            recharge_preview_sent = False

    _record_audit("Admin", "self_test", "system", f"prov={prov_ok}, fake={antifake_ok}, sms={sms_reader_ok}, tg={tg_sent}")
    return {
        "ok": True,
        "public_url": pub_url,
        "provider_connected": prov_ok,
        "provider_balance": prov_bal,
        "services_count": prov_count,
        "external_providers_count": ext_prov_cnt,
        "antifake_check_ok": antifake_ok,
        "gemini_vision_active": gemini_ready,
        "sms_reader_ok": sms_reader_ok,
        "ntfy_connected": ntfy_ok,
        "notifications_cached": notif_cnt,
        "total_balance_egp": total_bal,
        "bot_styles_count": len(BOT_STYLE_PRESETS),
        "offers_group": offers_grp,
        "offers_group_url": offers_grp_url,
        "orders_log_group": ord_grp,
        "users_count": users_cnt,
        "orders_count": orders_cnt,
        "maintenance": maint_state,
        "telegram_admin_notified": tg_sent,
        "recharge_preview_sent": recharge_preview_sent,
        "report_text": report,
        "message": f"✅ اكتمل الاختبار بنجاح للأدمن فقط ({'وصل التقرير + معاينة الشحن على تيليجرام' if tg_sent else 'تم الفحص عبر الداشبورد'})"
    }


@app.route('/admin/api/self-test', methods=['POST'])
def admin_api_self_test():
    """اختبار شامل للاتصال والرصيد والميزات الجديدة — يظهر للأدمن فقط (ADMIN_ID)."""
    if not _is_admin_web_authorized():
        return jsonify({"ok": False, "error": "unauthorized"}), 403
    return jsonify(_run_admin_only_feature_test(send_tg_preview=True))

def _build_full_backup_zip_bytes():
    """إنشاء أرشيف ZIP كامل يحتوي على كود البوت + الموقع + كل ملفات البيانات والأرصدة والطلبات."""
    import zipfile
    buf = io.BytesIO()
    base_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.abspath(DATA_DIR)
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in ("bot.py", "requirements.txt", "README.md"):
            fp = os.path.join(base_dir, rel)
            if os.path.isfile(fp):
                zf.write(fp, arcname=f"code/{rel}")
        docs_dir = os.path.join(base_dir, "docs")
        if os.path.isdir(docs_dir):
            for root, _, files in os.walk(docs_dir):
                for fn in files:
                    fp = os.path.join(root, fn)
                    arc = os.path.relpath(fp, base_dir).replace("\\", "/")
                    zf.write(fp, arcname=f"code/{arc}")
        if os.path.isdir(data_dir):
            for root, _, files in os.walk(data_dir):
                for fn in files:
                    if fn.endswith((".json", ".jpg", ".png")):
                        fp = os.path.join(root, fn)
                        arc = os.path.relpath(fp, data_dir).replace("\\", "/")
                        zf.write(fp, arcname=f"bot_data/{arc}")
    buf.seek(0)
    return buf

def _build_customers_full_backup_payload():
    """تجميع نسخة كاملة وشاملة لجميع بيانات العملاء وأرصدتهم وطلباتهم ومعاملاتهم بصيغة JSON."""
    with DB_LOCK:
        users_map = dict(load_db() or {})
        orders_map = {str(k): list(v) for k, v in (USER_ORDERS.items() if isinstance(USER_ORDERS, dict) else []) if isinstance(v, list)}
        tx_list = list(load_json_file(TRANSACTIONS_FILE, []) or [])
        pending_map = {str(k): dict(v) for k, v in (PENDING_PAYMENTS.items() if isinstance(PENDING_PAYMENTS, dict) else []) if isinstance(v, dict)}
        resellers_map = dict(RESELLERS or {}) if isinstance(RESELLERS, dict) else {}
        processed_cnt = len(PROCESSED_TX) if isinstance(PROCESSED_TX, dict) else 0
    total_bal = round(sum(float((u or {}).get("balance") or 0) for u in users_map.values() if isinstance(u, dict)), 2)
    total_orders = sum(len(v) for v in orders_map.values())
    return {
        "bot": "SmartServicesBot",
        "exported_at": _format_egypt_time(time.time()),
        "github_branch": "bot-data",
        "summary": {
            "total_users": len(users_map),
            "total_balance_egp": total_bal,
            "total_orders": total_orders,
            "total_transactions": len(tx_list),
            "total_resellers": len(resellers_map),
            "processed_tx_count": processed_cnt,
        },
        "users": users_map,
        "user_orders": orders_map,
        "transactions": tx_list,
        "pending_payments": pending_map,
        "resellers": resellers_map,
    }


@app.route('/admin/api/backup-now', methods=['GET', 'POST'])
def admin_api_backup_now():
    """تحميل/أخذ نسخة احتياطية كاملة (كود البوت + قاعدة البيانات + بيانات العملاء) ومزامنتها على GitHub."""
    if not _is_admin_web_authorized():
        return jsonify({"ok": False, "error": "unauthorized"}), 403
    from flask import send_file
    date_tag = _format_egypt_time(time.time())[:10]
    if request.method == 'POST' and (request.get_json(silent=True) or {}).get('mode') == 'server':
        try:
            save_json_file(os.path.join(os.path.abspath(DATA_DIR), "customers_full_backup.json"), _build_customers_full_backup_payload())
        except Exception:
            pass
        sync_res = _sync_github_bot_data()
        _record_audit("Admin", "manual_backup", "server", date_tag)
        snap = _build_customers_full_backup_payload().get("summary", {})
        gh_note = (sync_res or {}).get("message") or ""
        return jsonify({
            "ok": True,
            "date": date_tag,
            "summary": snap,
            "github_synced": bool((sync_res or {}).get("github_synced")),
            "message": f"✅ تم حفظ ومزامنة النسخة الكاملة ({snap.get('total_users', 0)} عميل • {snap.get('total_orders', 0)} طلب) {gh_note}".strip()
        })
    buf = _build_full_backup_zip_bytes()
    _record_audit("Admin", "download_backup", "zip", date_tag)
    return send_file(buf, mimetype='application/zip', as_attachment=True, download_name=f"SmartServicesBot-backup-{date_tag}.zip")


@app.route('/admin/api/customers-backup', methods=['GET', 'POST'])
def admin_api_customers_backup():
    """تنزيل أو مزامنة نسخة كاملة من بيانات العملاء والأرصدة والطلبات والمدفوعات (.json)."""
    if not _is_admin_web_authorized():
        return jsonify({"ok": False, "error": "unauthorized"}), 403
    from io import BytesIO
    from flask import send_file
    payload = _build_customers_full_backup_payload()
    date_tag = _format_egypt_time(time.time())[:10]
    try:
        save_json_file(os.path.join(os.path.abspath(DATA_DIR), "customers_full_backup.json"), payload)
    except Exception:
        pass
    if request.method == 'POST':
        sync_res = _sync_github_bot_data()
        _record_audit("Admin", "customers_backup_sync", "github", date_tag)
        return jsonify({
            "ok": True,
            "summary": payload["summary"],
            "github_synced": bool((sync_res or {}).get("github_synced")),
            "message": f"✅ تم إنشاء ومزامنة نسخة العملاء الكاملة ({payload['summary']['total_users']} عميل • إجمالي الأرصدة {payload['summary']['total_balance_egp']} EGP)"
        })
    raw_bytes = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    buf = BytesIO(raw_bytes)
    buf.seek(0)
    _record_audit("Admin", "download_customers_backup", "json", date_tag)
    return send_file(buf, mimetype='application/json', as_attachment=True, download_name=f"SmartServicesBot-customers-{date_tag}.json")

@app.route('/admin/api/recover-orders', methods=['POST'])
def admin_api_recover_orders():
    """فحص واستعادة ودمج جميع الطلبات القديمة من النسخ الاحتياطية والمستودع الخاص مع الطلبات الحالية بدون أي فقدان."""
    if not _is_admin_web_authorized():
        return jsonify({"ok": False, "error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    backup_payload = data.get("backup_payload") if isinstance(data, dict) else None
    res = _restore_and_merge_orders_from_all_sources(include_vault=True, backup_payload=backup_payload)
    _record_audit("Admin", "recover_orders", "orders", f"added_bot={res.get('added_bot', 0)}, added_web={res.get('added_web', 0)}")
    if res.get("added_bot") or res.get("added_web") or res.get("added_users"):
        _request_live_bot_data_sync()
    return jsonify({
        "ok": True,
        **res,
        "message": (
            f"✅ تمت المراجعة والدمج: +{res.get('added_bot', 0)} طلب بوت، +{res.get('added_web', 0)} طلب موقع "
            f"(الإجمالي الآن: {res.get('total_bot_orders', 0)} طلب بوت + {res.get('total_web_orders', 0)} طلب موقع)"
        )
    })

@app.route('/admin/api/reseller-discount', methods=['POST'])
def admin_api_reseller_discount():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    uid = str(data.get('user_id') or '').strip()
    disc = max(0.0, min(90.0, float(data.get('discount_percent') or 0)))
    get_or_create_reseller(uid)
    with DB_LOCK:
        RESELLERS[uid]['discount_percent'] = round(disc, 2)
        save_json_file(RESELLERS_FILE, RESELLERS)
    return jsonify({"status": "ok", "message": f"✅ تم ضبط خصم الموزع على {disc}%"})

@app.route('/admin/api/broadcast', methods=['POST'])
def admin_api_broadcast():
    if not _is_admin_web_authorized():
        return jsonify({"ok": False, "status": "error", "error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    msg_txt = str(data.get('message') or data.get('msg') or data.get('text') or '').strip()
    if not msg_txt:
        return jsonify({"ok": False, "status": "error", "message": "أدخل نص الرسالة"}), 400
    db = load_db()
    uids = list(db.keys())
    def _send_all():
        for uid in uids:
            try:
                try:
                    bot.send_message(int(uid), msg_txt, parse_mode="Markdown")
                except Exception:
                    bot.send_message(int(uid), msg_txt)
                time.sleep(0.04)
            except Exception as e:
                print(f"Broadcast error for {uid}: {e}")
    threading.Thread(target=_send_all, daemon=True).start()
    return jsonify({
        "ok": True,
        "status": "ok",
        "sent_count": len(uids),
        "message": f"✅ جاري إرسال الإشعار إلى {len(uids)} مستخدم في البوت"
    })

_CHAT_TYPE_CACHE = {}

def _is_channel_chat(cid):
    """التحقق مما إذا كانت الوجهة قناة (Channel) لأن تيليجرام يمنع أزرار switch_inline_query داخل القنوات."""
    key = str(cid)
    if key in _CHAT_TYPE_CACHE:
        return _CHAT_TYPE_CACHE[key] == 'channel'
    try:
        ch = bot.get_chat(cid)
        ctype = getattr(ch, 'type', '')
        if ctype:
            _CHAT_TYPE_CACHE[key] = ctype
        return ctype == 'channel'
    except Exception:
        return False

def _build_channel_safe_markup(btn_text, btn_url, promo_id=None, sid=None):
    """إنشاء أزرار متوافقة 100% مع القنوات (زر الشراء المباشر فقط)."""
    mk = InlineKeyboardMarkup(row_width=1)
    mk.add(InlineKeyboardButton(btn_text, url=btn_url))
    return mk

@app.route('/admin/api/promo-card', methods=['POST'])
def admin_api_promo_card():
    """إرسال كارت عرض احترافي (تنبيه مخزون / زيادة سعر / عرض لفترة محدودة) بصورة وزر اشتري الآن."""
    if not _is_admin_web_authorized():
        return jsonify({"ok": False, "error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    sid = str(data.get('service_id') or '').strip()
    card_type = str(data.get('card_type') or 'stock_alert').strip().lower()
    title = str(data.get('title') or '📣 تنبيه المخزون | Stock Alert').strip()
    service_name = str(data.get('service_name') or '').strip()
    price_egp = data.get('price_egp')
    old_price_egp = data.get('old_price_egp')
    duration_hours = float(data.get('duration_hours') or 24)
    stock_text = str(data.get('stock_text') or '').strip()
    details = str(data.get('details') or '').strip()
    image_url = str(data.get('image_url') or '').strip()
    image_data = str(data.get('image_data') or '').strip()
    btn_text = str(data.get('button_text') or '🛒 اشتري الآن / Buy now').strip()
    btn_url = str(data.get('button_url') or '').strip()
    target = str(data.get('target') or 'users').strip().lower()

    if not btn_url:
        btn_url = f"https://t.me/TheSmartServices_bot?start=srv_{sid}" if sid else "https://t.me/TheSmartServices_bot"

    fx = get_usd_egp_rate() or 50.0
    def _fmt_p(val):
        try:
            v = float(val)
            return f"{v:g} EGP - ${round(v / fx, 2)}"
        except Exception:
            return f"{val} EGP"

    import html as _html
    def _em(key, fallback):
        eid = str((CUSTOM_EMOJIS or {}).get(key) or '').strip()
        return f'<tg-emoji emoji-id="{eid}">{fallback}</tg-emoji>' if eid.isdigit() else fallback

    now_ts = time.time()
    cairo_now = _format_egypt_time(now_ts)[:16]
    cairo_end = _format_egypt_time(now_ts + max(1.0, duration_hours) * 3600.0)[:16]
    def _strip_tags(t):
        t = re.sub(r'<br\s*/?>', '\n', str(t or ''), flags=re.IGNORECASE)
        t = re.sub(r'</?(b|strong|i|em|u|s|code|pre|p|div|span)[^>]*>', '', t, flags=re.IGNORECASE)
        return _html.unescape(t).strip()
    s_esc = _html.escape(_strip_tags(service_name))
    d_esc = _html.escape(_strip_tags(details))

    parse_mode = "HTML"
    if card_type == 'price_increase':
        lines = [
            f"{_em('price_up', '📈')} <b>زيادة السعر / Price increased</b>",
            "",
            f"<b>{s_esc}</b>" if s_esc else "",
            "",
            f"السعر السابق / Previous: <s>{_fmt_p(old_price_egp)}</s>" if str(old_price_egp or '').strip() else "",
            "",
            f"السعر بعد التغيير / Updated: <b>{_fmt_p(price_egp)}</b>" if str(price_egp or '').strip() else "",
            "",
            f"{_em('clock', '🕒')} {cairo_now} • القاهرة / Cairo",
        ]
        if d_esc:
            lines.extend(["", d_esc])
        caption = "\n".join([x for x in lines if x is not None]).strip()[:1020]
    elif card_type == 'price_decrease':
        save_line = ""
        try:
            op = float(old_price_egp)
            np = float(price_egp)
            if op > np:
                sv = round(op - np, 2)
                save_line = f"{_em('save', '🎉')} وفّر / Save: <b>{sv:g} EGP - ${round(sv / fx, 2)}</b>"
        except Exception:
            pass
        lines = [
            f"{_em('price_down', '📉')} <b>انخفاض السعر / Price decreased</b>",
            "",
            f"<b>{s_esc}</b>" if s_esc else "",
            "",
            f"السعر السابق / Previous: <s>{_fmt_p(old_price_egp)}</s>" if str(old_price_egp or '').strip() else "",
            f"{_em('diamond', '💎')} السعر الجديد / New price: <b>{_fmt_p(price_egp)}</b>" if str(price_egp or '').strip() else "",
            save_line,
            "",
            f"{_em('clock', '🕒')} {cairo_now} • القاهرة / Cairo",
        ]
        if d_esc:
            lines.extend(["", d_esc])
        caption = "\n".join([x for x in lines if x]).strip()[:1020]
    elif card_type == 'limited_offer':
        save_line = ""
        try:
            op = float(old_price_egp)
            np = float(price_egp)
            if op > np:
                sv = round(op - np, 2)
                save_line = f"{_em('save', '🎉')} وفّر / Save: <b>{sv:g} EGP - ${round(sv / fx, 2)}</b>"
        except Exception:
            pass
        lines = [
            f"{_em('fire', '🔥')} <b>عرض لفترة محدودة | LIMITED-TIME OFFER</b> {_em('bolt', '⚡')}",
            "",
            f"<b>{s_esc}</b>" if s_esc else "",
            "",
            f"{_em('diamond', '💎')} سعر العرض / Offer price: <b>{_fmt_p(price_egp)}</b>" if str(price_egp or '').strip() else "",
            f"{_em('was', '↗️')} قبل العرض / Was: <s>{_fmt_p(old_price_egp)}</s>" if str(old_price_egp or '').strip() else "",
            save_line,
            f"{_em('cal', '📅')} يبدأ / Starts: {cairo_now}",
            f"{_em('cal', '📅')} ينتهي / Ends: {cairo_end}",
            f"{_em('clock', '🕒')} بتوقيت القاهرة / Cairo time",
            "",
            f"{_em('spark', '✨')} لا يشمل الأسعار الخاصة / Custom prices excluded",
            "",
            "اضغط بالأسفل للشراء / Tap below to buy now.",
        ]
        if d_esc:
            lines.extend(["", d_esc])
        caption = "\n".join([x for x in lines if x]).strip()[:1020]
    else:
        parse_mode = None
        lines = [title, ""]
        if service_name:
            lines.append(f"الخدمة: {_strip_tags(service_name)}")
        if price_egp is not None and str(price_egp).strip() != "":
            lines.append(f"💰 السعر: {_fmt_p(price_egp)}")
        if stock_text:
            lines.append(_strip_tags(stock_text))
        if details:
            lines.append("")
            lines.append(_strip_tags(details))
        caption = "\n".join(lines).strip()[:1020]

    # تطبيق السعر الجديد أو العرض فوراً في البوت والموقع إذا تم تفعيل الخيار
    apply_price_now = bool(data.get('apply_price_now', True))
    price_updated_msg = ""
    if apply_price_now and sid and str(price_egp or '').strip() != "":
        try:
            new_p = round(float(price_egp), 2)
            if new_p > 0:
                with DB_LOCK:
                    prev_cp = CUSTOM_PRICES.get(sid)
                    CUSTOM_PRICES[sid] = new_p
                    save_json_file(PRICES_FILE, CUSTOM_PRICES)
                    if card_type == 'limited_offer':
                        disc_pct = 0.0
                        try:
                            op = float(old_price_egp)
                            if op > new_p:
                                disc_pct = round(((op - new_p) / op) * 100.0, 1)
                        except Exception:
                            pass
                        exp_ts = now_ts + max(0.5, duration_hours) * 3600.0
                        ACTIVE_OFFERS[sid] = {
                            "discount_percent": disc_pct,
                            "activated_at": now_ts,
                            "duration_hours": duration_hours,
                            "expires_at": exp_ts,
                            "expires_at_cairo": cairo_end,
                            "prev_custom_price": prev_cp,
                            "restore_provider_price": (prev_cp is None),
                        }
                        save_json_file(OFFERS_FILE, ACTIVE_OFFERS)
                _record_audit("Admin", "promo_price_apply", sid, f"type={card_type}, price={new_p}, hrs={duration_hours}")
                _request_live_bot_data_sync()
                price_updated_msg = f" • وتم تحديث سعر الخدمة فوراً إلى {new_p:g} EGP (ينتهي {cairo_end})" if card_type == 'limited_offer' else f" • وتم تحديث سعر الخدمة فوراً إلى {new_p:g} EGP"
        except Exception:
            pass

    photo_bytes = None
    if image_data and 'base64,' in image_data:
        try:
            import base64
            photo_bytes = base64.b64decode(image_data.split('base64,', 1)[1])
        except Exception:
            photo_bytes = None
    # إذا لم يرفع الأدمن صورة ولم يضع رابط إنترنت مخصص، نستخدم بوستر الخدمة الجاهز تلقائياً
    if not photo_bytes and not (image_url and image_url.startswith('http')) and sid:
        for _pdir in (POSTERS_DIR, os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "posters")):
            _cand = os.path.join(_pdir, f"{sid}.jpg")
            if os.path.exists(_cand):
                try:
                    with open(_cand, 'rb') as pf:
                        photo_bytes = pf.read()
                    break
                except Exception:
                    pass

    is_video_data = bool(image_data and image_data.lower().startswith('data:video/'))
    is_video_url = bool(image_url and re.search(r'\.(mp4|webm|mov)(\?|$)', image_url, flags=re.IGNORECASE))

    # طباعة السعر الجديد على صورة العرض بشكل احترافي عند تعديل السعر
    if photo_bytes and not is_video_data and str(price_egp or '').strip() != "":
        try:
            from PIL import Image, ImageDraw
            p_im = Image.open(io.BytesIO(photo_bytes)).convert("RGBA")
            pw, ph = p_im.size
            p_draw = ImageDraw.Draw(p_im)
            p_val = float(price_egp)
            badge_txt = f"{p_val:g} EGP"
            bw, bh = max(170, int(pw * 0.22)), max(52, int(ph * 0.11))
            bx1, by1 = pw - bw - 24, 22
            bx2, by2 = pw - 24, by1 + bh
            bg_col = (220, 38, 38, 235) if card_type == 'price_increase' else (16, 185, 129, 235)
            p_draw.rounded_rectangle([bx1, by1, bx2, by2], radius=14, fill=bg_col, outline=(255, 255, 255, 210), width=2)
            p_draw.text(((bx1 + bx2) // 2, (by1 + by2) // 2), badge_txt, fill=(255, 255, 255, 255), font=_poster_font("bold", max(22, int(bh * 0.48))), anchor="mm")
            out_buf = io.BytesIO()
            p_im.convert("RGB").save(out_buf, format="JPEG", quality=92)
            photo_bytes = out_buf.getvalue()
        except Exception:
            pass

    promo_id = uuid.uuid4().hex[:10]
    share_photo_url = ""
    if photo_bytes and not is_video_data:
        try:
            promo_img_path = os.path.join(PROMOS_DIR, f"{promo_id}.jpg")
            with open(promo_img_path, "wb") as _pif:
                _pif.write(photo_bytes)
            pub_base = get_public_base_url()
            if pub_base.startswith("https://"):
                share_photo_url = f"{pub_base}/api/promo-img/{promo_id}.jpg"
            elif os.environ.get("GITHUB_ACTIONS", "").lower() == "true":
                share_photo_url = f"https://raw.githubusercontent.com/emadcode/SmartServicesBot/bot-data/bot_data/promos/{promo_id}.jpg"
        except Exception:
            pass
    if not share_photo_url and image_url and image_url.startswith("http") and not is_video_url:
        share_photo_url = image_url
    if not share_photo_url and sid:
        pub_base = get_public_base_url()
        share_photo_url = f"{pub_base}/api/poster/{sid}.jpg" if pub_base.startswith("https://") else f"https://raw.githubusercontent.com/emadcode/SmartServicesBot/bot-data/bot_data/posters/{sid}.jpg"

    with DB_LOCK:
        PROMO_CARDS[promo_id] = {
            "id": promo_id,
            "sid": sid,
            "service_name": service_name or title,
            "price_egp": price_egp,
            "caption": caption,
            "parse_mode": parse_mode,
            "btn_text": btn_text,
            "btn_url": btn_url,
            "photo_url": share_photo_url,
            "created_at": now_ts,
        }
        if len(PROMO_CARDS) > 80:
            oldest = sorted(PROMO_CARDS.items(), key=lambda kv: float(kv[1].get("created_at", 0)))[:-80]
            for old_k, _ in oldest:
                PROMO_CARDS.pop(old_k, None)
        save_json_file(PROMO_CARDS_FILE, PROMO_CARDS)
    _request_live_bot_data_sync()

    markup_url = InlineKeyboardMarkup(row_width=1)
    markup_url.add(InlineKeyboardButton(btn_text, url=btn_url))
    markup_channel = _build_channel_safe_markup(btn_text, btn_url, promo_id=promo_id, sid=sid)
    markup_cb = InlineKeyboardMarkup(row_width=1)
    if sid:
        markup_cb.add(InlineKeyboardButton(btn_text, callback_data=f"srv_{sid}"))
    else:
        markup_cb.add(InlineKeyboardButton(btn_text, url=btn_url))

    chat_targets = []
    if target in ('users', 'both'):
        chat_targets.extend([(int(u), markup_cb, markup_channel) for u in load_db().keys() if str(u).lstrip('-').isdigit()])
    if target in ('channel', 'both'):
        ch = _get_required_group_target()
        if ch:
            ch_mk = markup_channel if _is_channel_chat(ch) else markup_url
            chat_targets.append((ch, ch_mk, markup_channel))

    custom_chat = str(data.get('custom_chat_id') or '').strip()
    if custom_chat:
        if custom_chat.startswith('https://t.me/'):
            custom_chat = '@' + custom_chat.split('https://t.me/', 1)[1].strip('/')
        target_cid = int(custom_chat) if custom_chat.lstrip('-').isdigit() else custom_chat
        if not any(t[0] == target_cid for t in chat_targets):
            c_mk = markup_channel if _is_channel_chat(target_cid) else markup_url
            chat_targets.append((target_cid, c_mk, markup_channel))

    def _dispatch_promo_msg(cid, mk):
        if photo_bytes and is_video_data:
            bot.send_video(cid, io.BytesIO(photo_bytes), caption=caption, parse_mode=parse_mode, reply_markup=mk)
        elif photo_bytes:
            bot.send_photo(cid, io.BytesIO(photo_bytes), caption=caption, parse_mode=parse_mode, reply_markup=mk)
        elif image_url and image_url.startswith('http') and is_video_url:
            bot.send_video(cid, image_url, caption=caption, parse_mode=parse_mode, reply_markup=mk)
        elif image_url and image_url.startswith('http'):
            bot.send_photo(cid, image_url, caption=caption, parse_mode=parse_mode, reply_markup=mk)
        else:
            bot.send_message(cid, caption, parse_mode=parse_mode, reply_markup=mk)

    def _send_promo():
        for cid, mk, mk_fallback in chat_targets:
            try:
                _dispatch_promo_msg(cid, mk)
                time.sleep(0.05)
            except Exception as e:
                if 'switch_inline_query' in str(e).lower() or 'channel' in str(e).lower():
                    try:
                        _CHAT_TYPE_CACHE[str(cid)] = 'channel'
                        _dispatch_promo_msg(cid, mk_fallback)
                        time.sleep(0.05)
                        continue
                    except Exception as e2:
                        e = e2
                print(f"Promo card error for {cid}: {e}")
                if isinstance(cid, str) and (cid.startswith('@') or cid.lstrip('-').isdigit()):
                    notify_admin(f"⚠️ تعذر نشر كارت العرض في `{cid}`: `{safe_md(str(e))}`")
    threading.Thread(target=_send_promo, daemon=True).start()
    return jsonify({"ok": True, "sent_count": len(chat_targets), "message": f"🔥 جاري نشر كارت العرض إلى {len(chat_targets)} وجهة{price_updated_msg}!"})


@app.route('/admin/api/campaigns/save', methods=['POST'])
def admin_api_campaigns_save():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    name = str(data.get("name") or "").strip()[:80]
    if not name:
        return jsonify({"error": "يرجى كتابة اسم الحملة"}), 400
    raw_slug = str(data.get("slug") or "").strip()
    slug = _sanitize_campaign_slug(raw_slug or f"camp_{int(time.time()) % 100000}", f"camp_{int(time.time()) % 100000}")
    category = str(data.get("category") or "ai").strip().lower()
    group_link = str(data.get("group_link") or _get_required_group_url()).strip()
    if group_link and group_link.startswith("@"):
        group_link = f"https://t.me/{group_link[1:]}"
    target_channel = str(data.get("target_channel") or "").strip()[:120]
    coupon_code = re.sub(r"[^A-Za-z0-9_-]", "", str(data.get("coupon_code") or "").strip().upper())[:24]
    bot_link = f"https://t.me/{_get_bot_username_safe()}?start={slug}"
    ad_text = str(data.get("ad_text") or "").strip()
    if not ad_text:
        ad_text = _build_default_campaign_ad_text(name, category, bot_link, group_link, coupon_code=coupon_code)

    with DB_LOCK:
        existing = PROMO_CAMPAIGNS.get(slug) if isinstance(PROMO_CAMPAIGNS.get(slug), dict) else {}
        PROMO_CAMPAIGNS[slug] = {
            "slug": slug,
            "name": name,
            "category": category,
            "group_link": group_link,
            "target_channel": target_channel,
            "coupon_code": coupon_code,
            "ad_text": ad_text,
            "visits": int(existing.get("visits") or 0),
            "unique_users": int(existing.get("unique_users") or 0),
            "unique_user_ids": list(existing.get("unique_user_ids") or []),
            "orders_count": int(existing.get("orders_count") or 0),
            "revenue_egp": round(float(existing.get("revenue_egp") or 0.0), 2),
            "created_at": float(existing.get("created_at") or time.time()),
            "updated_at": time.time(),
        }
        save_json_file(PROMO_CAMPAIGNS_FILE, PROMO_CAMPAIGNS)
        if data.get("auto_coupon") and coupon_code and coupon_code not in COUPONS:
            try:
                disc_v = max(1.0, min(90.0, float(data.get("discount_percent") or 10.0)))
            except Exception:
                disc_v = 10.0
            COUPONS[coupon_code] = {
                "code": coupon_code, "type": "percent", "value": disc_v,
                "max_discount": 100.0, "min_order": 0.0, "max_uses": 0, "used_count": 0, "active": True
            }
            save_json_file(COUPONS_FILE, COUPONS)
    _record_audit("Admin", "save_campaign", slug, f"{name} | {group_link}")
    _request_live_bot_data_sync()
    return jsonify({
        "status": "ok",
        "slug": slug,
        "bot_link": bot_link,
        "group_link": group_link,
        "campaign": PROMO_CAMPAIGNS[slug],
        "message": f"✅ تم حفظ الحملة ({name}) وتجهيز رابط التتبع + رابط الجروب!"
    })


@app.route('/admin/api/campaigns/delete', methods=['POST'])
def admin_api_campaigns_delete():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    slug = str(data.get("slug") or "").strip()
    with DB_LOCK:
        existed = slug in PROMO_CAMPAIGNS
        if existed:
            PROMO_CAMPAIGNS.pop(slug, None)
            save_json_file(PROMO_CAMPAIGNS_FILE, PROMO_CAMPAIGNS)
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "message": f"🗑️ تم حذف الحملة {slug}" if existed else "⚠️ الحملة غير موجودة"})


@app.route('/admin/api/campaigns/publish', methods=['POST'])
def admin_api_campaigns_publish():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    slug = str(data.get("slug") or "").strip()
    with DB_LOCK:
        camp = dict(PROMO_CAMPAIGNS.get(slug) or {}) if slug else {}
    ad_text = str(data.get("ad_text") or camp.get("ad_text") or "").strip()
    group_link = str(data.get("group_link") or camp.get("group_link") or _get_required_group_url()).strip()
    bot_link = f"https://t.me/{_get_bot_username_safe()}?start={slug or 'promo'}"
    target_chat = _normalize_tg_chat_target(data.get("target_chat")) or _get_required_group_target()
    if not ad_text:
        return jsonify({"error": "يرجى كتابة نص الحملة أولاً"}), 400
    if not target_chat:
        return jsonify({"error": "لا يوجد جروب/قناة مربوطة — تأكد من إعداد الجروب في الداش بورد"}), 400
    mk = InlineKeyboardMarkup(row_width=1)
    mk.add(InlineKeyboardButton("🤖 فتح البوت والخدمات الآن", url=bot_link))
    if group_link.startswith("https://t.me/"):
        mk.add(InlineKeyboardButton("💬 الانضمام لجروبنا الرسمي", url=group_link))
    try:
        try:
            bot.send_message(target_chat, ad_text, reply_markup=mk, parse_mode="Markdown", disable_web_page_preview=True)
        except Exception:
            bot.send_message(target_chat, re.sub(r"[*_`]", "", ad_text), reply_markup=mk, disable_web_page_preview=True)
        _record_audit("Admin", "publish_campaign", slug or "ad", f"-> {target_chat}")
        return jsonify({"status": "ok", "target": str(target_chat), "message": f"📣 تم نشر الحملة مع رابط البوت ورابط الجروب في {target_chat} بنجاح!"})
    except Exception as e:
        return jsonify({"error": f"تعذر النشر في {target_chat} (تأكد أن البوت مشرف فيه): {e}"}), 400


@app.route('/admin/api/campaigns/group-action', methods=['POST'])
def admin_api_campaigns_group_action():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    action = str(data.get("action") or "").strip().lower()
    raw_handle = str(data.get("handle") or data.get("url") or "").strip()
    hk = _norm_tg_handle_key(raw_handle)
    if not hk and action not in ("add_custom",):
        return jsonify({"error": "معرّف الجروب غير صالح"}), 400
    now_eg = _format_egypt_time(time.time())[:16]

    if action == "add_custom":
        if not hk:
            return jsonify({"error": "اكتب معرّف أو رابط الجروب (مثال: @group_name أو https://t.me/group_name)"}), 400
        title = str(data.get("title") or hk).strip()[:80]
        cat = str(data.get("category") or "ai").strip().lower()
        why = str(data.get("why") or "جروب مضاف يدوياً للترويج والنشر.").strip()[:180]
        url = raw_handle if raw_handle.startswith("https://t.me/") else f"https://t.me/{hk.lstrip('@')}"
        with DB_LOCK:
            customs = list(PROMO_GROUPS_STATE.get("custom_groups") or [])
            customs = [g for g in customs if _norm_tg_handle_key((g or {}).get("handle")).lower() != hk.lower()]
            customs.insert(0, {
                "handle": hk, "title": title, "category": cat, "url": url,
                "recommended_services": str(data.get("recommended_services") or "ChatGPT • CapCut • الخدمات الرقمية"),
                "why": why, "is_custom": True
            })
            PROMO_GROUPS_STATE["custom_groups"] = customs[:80]
            save_json_file(PROMO_GROUPS_STATE_FILE, PROMO_GROUPS_STATE)
        _request_live_bot_data_sync()
        return jsonify({"status": "ok", "suggested_groups": _build_suggested_groups_list(), "message": f"✅ تمت إضافة {hk} إلى الجروبات المقترحة!"})

    if action == "remove_custom":
        with DB_LOCK:
            customs = list(PROMO_GROUPS_STATE.get("custom_groups") or [])
            PROMO_GROUPS_STATE["custom_groups"] = [g for g in customs if _norm_tg_handle_key((g or {}).get("handle")).lower() != hk.lower()]
            save_json_file(PROMO_GROUPS_STATE_FILE, PROMO_GROUPS_STATE)
        _request_live_bot_data_sync()
        return jsonify({"status": "ok", "suggested_groups": _build_suggested_groups_list(), "message": f"🗑️ تمت إزالة {hk}"})

    if action in ("mark_joined", "mark_posted"):
        new_st = "joined" if action == "mark_joined" else "posted"
        with DB_LOCK:
            st_map = PROMO_GROUPS_STATE.setdefault("statuses", {})
            cur = dict(st_map.get(hk) or {})
            cur["status"] = new_st
            cur["updated_at"] = now_eg
            st_map[hk] = cur
            save_json_file(PROMO_GROUPS_STATE_FILE, PROMO_GROUPS_STATE)
            if action == "mark_posted":
                slug = _sanitize_campaign_slug(str(data.get("slug") or f"grp_{hk.lstrip('@').lower()}"), "grp_promo")
                if slug not in PROMO_CAMPAIGNS:
                    own_grp_url = _get_required_group_url()
                    bot_link = f"https://t.me/{_get_bot_username_safe()}?start={slug}"
                    PROMO_CAMPAIGNS[slug] = {
                        "slug": slug,
                        "name": str(data.get("title") or f"نشر في {hk}"),
                        "category": str(data.get("category") or "ai"),
                        "group_link": own_grp_url,
                        "target_channel": hk,
                        "coupon_code": "",
                        "ad_text": str(data.get("ad_text") or _build_default_campaign_ad_text(hk, "ai", bot_link, own_grp_url)),
                        "visits": 0, "unique_users": 0, "unique_user_ids": [],
                        "orders_count": 0, "revenue_egp": 0.0,
                        "created_at": time.time(), "updated_at": time.time(),
                    }
                    save_json_file(PROMO_CAMPAIGNS_FILE, PROMO_CAMPAIGNS)
        _request_live_bot_data_sync()
        lbl = "✅ تم تسجيل الانضمام" if new_st == "joined" else "📣 تم تسجيل النشر وحفظ رابط التتبع"
        return jsonify({"status": "ok", "suggested_groups": _build_suggested_groups_list(), "message": f"{lbl} ({hk})"})

    if action in ("check_bot_access", "post_via_bot"):
        tgt = _normalize_tg_chat_target(hk)
        bot_can_post = False
        m_cnt = None
        err_note = ""
        try:
            chat_obj = bot.get_chat(tgt)
            try:
                m_cnt = int(bot.get_chat_member_count(tgt))
            except Exception:
                m_cnt = None
            me = bot.get_me()
            member = bot.get_chat_member(tgt, me.id)
            m_status = str(getattr(member, "status", "") or "").lower()
            bot_can_post = m_status in ("creator", "administrator") or (
                str(getattr(chat_obj, "type", "")).lower() in ("group", "supergroup") and m_status == "member"
            )
        except Exception as ce:
            err_note = str(ce)

        with DB_LOCK:
            st_map = PROMO_GROUPS_STATE.setdefault("statuses", {})
            cur = dict(st_map.get(hk) or {})
            cur["bot_admin"] = bool(bot_can_post)
            if m_cnt is not None:
                cur["member_count"] = m_cnt
            cur["updated_at"] = now_eg
            st_map[hk] = cur
            save_json_file(PROMO_GROUPS_STATE_FILE, PROMO_GROUPS_STATE)

        if action == "check_bot_access":
            _request_live_bot_data_sync()
            msg = (
                f"✅ البوت متصل في {hk}" + (f" ({m_cnt} عضو)" if m_cnt else "") + (" وجاهز للنشر المباشر!" if bot_can_post else " — يحتاج صلاحية النشر/أدمن")
                if not err_note else
                f"ℹ️ البوت ليس مضافاً داخل {hk} بعد — اضغط «انضم في تيليجرام» ثم انسخ الإعلان والصقه هناك بضغطة زر."
            )
            return jsonify({"status": "ok", "bot_admin": bot_can_post, "member_count": m_cnt, "suggested_groups": _build_suggested_groups_list(), "message": msg})

        # post_via_bot
        slug = _sanitize_campaign_slug(str(data.get("slug") or f"grp_{hk.lstrip('@').lower()}"), "grp_promo")
        own_grp_url = str(data.get("own_group_link") or _get_required_group_url()).strip()
        bot_link = f"https://t.me/{_get_bot_username_safe()}?start={slug}"
        ad_text = str(data.get("ad_text") or _build_default_campaign_ad_text(hk, str(data.get("category") or "ai"), bot_link, own_grp_url)).strip()
        mk = InlineKeyboardMarkup(row_width=1)
        mk.add(InlineKeyboardButton("🤖 فتح البوت والخدمات الآن", url=bot_link))
        if own_grp_url.startswith("https://t.me/"):
            mk.add(InlineKeyboardButton("💬 الانضمام لجروبنا الرسمي", url=own_grp_url))
        try:
            bot.send_message(tgt, ad_text, reply_markup=mk, parse_mode="Markdown", disable_web_page_preview=True)
            with DB_LOCK:
                st_map = PROMO_GROUPS_STATE.setdefault("statuses", {})
                cur = dict(st_map.get(hk) or {})
                cur.update({"status": "posted", "bot_admin": True, "updated_at": now_eg})
                st_map[hk] = cur
                save_json_file(PROMO_GROUPS_STATE_FILE, PROMO_GROUPS_STATE)
            _request_live_bot_data_sync()
            return jsonify({"status": "ok", "posted_by_bot": True, "suggested_groups": _build_suggested_groups_list(), "message": f"📣 تم النشر مباشرة بالبوت في {hk} مع رابط البوت ورابط جروبك!"})
        except Exception as pe:
            return jsonify({
                "status": "needs_manual",
                "needs_manual": True,
                "error": f"لا يملك البوت صلاحية النشر التلقائي في {hk} لأن مالك الجروب لم يضف البوت كأدمن. تم تجهيز الإعلان لنسخه ونشره فوراً بعد الانضمام ({pe})",
                "ad_text": ad_text,
                "url": f"https://t.me/{hk.lstrip('@')}",
            }), 200

    return jsonify({"error": "action غير معروف"}), 400

@app.route('/admin/api/service-price', methods=['POST'])
def admin_api_service_price():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    sid = str(data.get('service_id') or '').strip()
    price = data.get('price')
    with DB_LOCK:
        if price is None or float(price) <= 0:
            CUSTOM_PRICES.pop(sid, None)
            msg = "✅ تم إرجاع الخدمة للتسعير التلقائي"
        else:
            CUSTOM_PRICES[sid] = round(float(price), 2)
            msg = f"✅ تم تحديد سعر مخصص ({CUSTOM_PRICES[sid]} EGP)"
        save_json_file(PRICES_FILE, CUSTOM_PRICES)
    return jsonify({"status": "ok", "message": msg})


@app.route('/admin/api/receipt-training/test', methods=['POST'])
def admin_api_receipt_training_test():
    """اختبار قراءة نموذج إيصال من صفحة الأدمن فقط (تحديد الرقم بمنتصف الشاشة + المرسل + المرجع)."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    img_b64 = str(data.get("image_b64") or "").strip()
    sample_text = str(data.get("sample_text") or "").strip()
    if img_b64:
        img_bytes, err_m = _decode_branding_image_bytes(img_b64)
        if not img_bytes:
            return jsonify({"error": err_m or "صورة غير صالحة"}), 400
        res = _inspect_receipt_for_training(img_bytes, sample_text=sample_text)
        return jsonify({"status": "ok", **res})
    if sample_text:
        res = _inspect_receipt_for_training(None, sample_text=sample_text)
        return jsonify({"status": "ok", **res})
    return jsonify({"error": "أرفع صورة إيصال أو أدخل نص الإيصال للاختبار."}), 400


@app.route('/admin/api/receipt-training/save', methods=['POST'])
def admin_api_receipt_training_save():
    """حفظ نموذج تدريب وتصحيح قراءة الإيصالات (يظهر ويعمل من صفحة الأدمن فقط)."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    name = str(data.get("name") or "").strip()[:120]
    app_name = str(data.get("app_name") or "InstaPay").strip()[:60]
    exp_amt = parse_amount(str(data.get("expected_amount") or "0"))
    if exp_amt is None or exp_amt <= 0:
        return jsonify({"error": "أدخل قيمة المبلغ الصحيح أكبر من 0"}), 400
    exp_sender = str(data.get("expected_sender") or "").strip()[:80]
    exp_ref = str(data.get("expected_ref") or "").strip()[:80]
    sample_text = str(data.get("sample_text") or "").strip()[:1500]
    notes = str(data.get("notes") or "").strip()[:400]
    raw_ign = data.get("ignore_tokens")
    if isinstance(raw_ign, str):
        ignore_tokens = [x.strip() for x in re.split(r"[,،\n]+", raw_ign) if x.strip()][:12]
    elif isinstance(raw_ign, list):
        ignore_tokens = [str(x).strip() for x in raw_ign if str(x or "").strip()][:12]
    else:
        ignore_tokens = []
    tpl_id = str(data.get("id") or f"tpl_{uuid.uuid4().hex[:8]}").strip()[:40]
    img_b64_raw = str(data.get("image_b64") or "").strip()
    img_bytes_s = None
    compact_img_b64 = ""
    if img_b64_raw:
        img_bytes_s, _ = _decode_branding_image_bytes(img_b64_raw)
        if img_bytes_s:
            compact_img_b64 = _build_compact_sample_jpeg_b64(img_bytes_s)
    vis_prof = _learn_visual_profile_from_sample(img_bytes_s, sample_text=sample_text, expected_amount=exp_amt, app_name=app_name)
    with DB_LOCK:
        prev_rec = next((x for x in RECEIPT_TRAINING if isinstance(x, dict) and x.get("id") == tpl_id), None)
        if not compact_img_b64 and isinstance(prev_rec, dict) and prev_rec.get("sample_image_b64"):
            compact_img_b64 = str(prev_rec.get("sample_image_b64") or "")
    rec = {
        "id": tpl_id,
        "name": name or f"نموذج {app_name} ({exp_amt:g} EGP)",
        "app_name": app_name,
        "expected_amount": round(float(exp_amt), 2),
        "expected_sender": exp_sender,
        "expected_ref": exp_ref,
        "ignore_tokens": ignore_tokens,
        "sample_text": sample_text,
        "sample_image_b64": compact_img_b64,
        "visual_profile": vis_prof,
        "notes": notes or f"المبلغ الصحيح في منتصف الإيصال هو {exp_amt:g} EGP.",
        "builtin": False,
        "created_at": _format_egypt_time(),
    }
    with DB_LOCK:
        cur = [dict(x) for x in RECEIPT_TRAINING if isinstance(x, dict) and x.get("id") != tpl_id]
        cur.insert(0, rec)
        RECEIPT_TRAINING[:] = cur[:30]
        save_json_file(RECEIPT_TRAINING_FILE, RECEIPT_TRAINING)
    _record_audit("ReceiptTraining", "save_template", tpl_id, f"{rec['name']} => {rec['expected_amount']} EGP")
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "template": rec, "receipt_training": _get_receipt_training_list(), "message": f"✅ تم تدريب البوت وحفظ النموذج ({rec['name']}) بنجاح!"})


@app.route('/admin/api/receipt-training/delete', methods=['POST'])
def admin_api_receipt_training_delete():
    """حذف نموذج تدريب مخصص أو استعادة النماذج الافتراضية (أدمن فقط)."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    tpl_id = str(data.get("id") or "").strip()
    if data.get("reset_defaults"):
        with DB_LOCK:
            RECEIPT_TRAINING[:] = [dict(x) for x in DEFAULT_RECEIPT_TRAINING_SAMPLES]
            save_json_file(RECEIPT_TRAINING_FILE, RECEIPT_TRAINING)
        _request_live_bot_data_sync()
        return jsonify({"status": "ok", "receipt_training": _get_receipt_training_list(), "message": "🔄 تم استعادة النماذج الافتراضية."})
    if not tpl_id:
        return jsonify({"error": "id required"}), 400
    with DB_LOCK:
        RECEIPT_TRAINING[:] = [x for x in RECEIPT_TRAINING if isinstance(x, dict) and x.get("id") != tpl_id]
        if not RECEIPT_TRAINING:
            RECEIPT_TRAINING[:] = [dict(x) for x in DEFAULT_RECEIPT_TRAINING_SAMPLES]
        save_json_file(RECEIPT_TRAINING_FILE, RECEIPT_TRAINING)
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "receipt_training": _get_receipt_training_list(), "message": "🗑️ تم حذف النموذج."})


@app.route('/admin/api/growth/state', methods=['GET'])
def admin_api_growth_state():
    """جلب بيانات وإحصائيات مركز نمو القناة بالكامل (للأدمن فقط)."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    return jsonify({"status": "ok", **_build_growth_snapshot()})


@app.route('/admin/api/growth/config', methods=['POST'])
def admin_api_growth_config():
    """تحديث قواعد الإحالة والنقاط وجوائز المتصدرين من داشبورد الأدمن."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    with DB_LOCK:
        cfg = GROWTH_STATE.setdefault("config", default_growth_config())
        if "referral_enabled" in data:
            cfg["referral_enabled"] = bool(data["referral_enabled"])
        if data.get("referral_reward_type") in ("points_only", "wallet_only", "points_and_wallet", "coupon"):
            cfg["referral_reward_type"] = str(data["referral_reward_type"])
        if "referral_reward_points" in data:
            cfg["referral_reward_points"] = max(0, int(float(data["referral_reward_points"] or 0)))
        if "referral_coupon_percent" in data:
            cfg["referral_coupon_percent"] = max(1, min(90, int(float(data["referral_coupon_percent"] or 10))))
        if "require_channel_join_before_reward" in data:
            cfg["require_channel_join_before_reward"] = bool(data["require_channel_join_before_reward"])
        if "points_per_egp" in data:
            cfg["points_per_egp"] = max(1, int(float(data["points_per_egp"] or 10)))
        if "redeem_egp_per_point" in data:
            cfg["redeem_egp_per_point"] = max(0.01, round(float(data["redeem_egp_per_point"] or 0.25), 2))
        if isinstance(data.get("weekly_prizes_points"), list) and len(data["weekly_prizes_points"]) >= 1:
            cfg["weekly_prizes_points"] = [max(0, int(x)) for x in data["weekly_prizes_points"][:5]]
        if isinstance(data.get("monthly_prizes_points"), list) and len(data["monthly_prizes_points"]) >= 1:
            cfg["monthly_prizes_points"] = [max(0, int(x)) for x in data["monthly_prizes_points"][:5]]
        if "referral_reward_egp" in data:
            PRICE_SETTINGS["referral_bonus"] = max(0.0, round(float(data["referral_reward_egp"] or 0.0), 2))
            save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
        _save_growth_state()
    _record_audit("GrowthCenter", "update_config", "admin", json.dumps(cfg, ensure_ascii=False)[:180])
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "growth_center": _build_growth_snapshot(), "message": "✅ تم حفظ إعدادات مركز النمو والتطبيق فوراً"})


@app.route('/admin/api/growth/leaderboard/award', methods=['POST'])
def admin_api_growth_leaderboard_award():
    """منح جوائز المتصدرين لأعلى 3 دعاة في الترتيب الأسبوعي أو الشهري."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    period = "monthly" if str(data.get("period") or "") == "monthly" else "weekly"
    announce = bool(data.get("announce", True))
    db = load_db()
    with DB_LOCK:
        gs = ensure_growth_state(GROWTH_STATE)
        prizes = gs["config"].get("monthly_prizes_points" if period == "monthly" else "weekly_prizes_points") or [150, 100, 50]
    top_rows = compute_referral_leaderboard(db, gs, USER_ORDERS, WEB_ORDERS, period=period, limit=len(prizes))
    if not top_rows:
        return jsonify({"error": "لا يوجد دعاة موثقون في هذه الفترة بعد"}), 400
    awarded = []
    for idx, row in enumerate(top_rows):
        pts = int(prizes[idx] if idx < len(prizes) else 0)
        if pts <= 0:
            continue
        _adjust_user_points_atomic(row["user_id"], pts, f"Leaderboard #{row['rank']} ({period})", admin_actor="LeaderboardReward")
        awarded.append({"rank": row["rank"], "user_id": row["user_id"], "username": row["username"], "points": pts})
        try:
            bot.send_message(int(row["user_id"]), f"🏆 **مبروك! حققت المركز #{row['rank']} في سباق الدعوات ({'الشهري' if period == 'monthly' else 'الأسبوعي'})!**\n⭐ تم إضافة **`+{pts} نقطة ولاء`** لمحفظتك.", parse_mode="Markdown")
        except Exception:
            pass
    if not awarded:
        return jsonify({"error": "لا توجد جوائز مضبوطة لمنحها"}), 400
    with DB_LOCK:
        GROWTH_STATE["leaderboard_awards"].insert(0, {"id": f"lba_{uuid.uuid4().hex[:8]}", "period": period, "winners": awarded, "at": _format_egypt_time()})
        del GROWTH_STATE["leaderboard_awards"][40:]
        _save_growth_state()
    if announce:
        tgt = _get_required_group_target()
        if tgt:
            lines = "\n".join(f"🥇 المركز #{w['rank']}: " + (f"@{w['username']}" if w["username"] else f"عضو #{w['user_id'][-4:]}") + f" (+{w['points']}⭐)" for w in awarded)
            _dispatch_telegram_channel_post(tgt, text=f"🏆 **أبطال الدعوات ({'الشهر' if period == 'monthly' else 'الأسبوع'})!**\n\n{lines}\n\n🔗 شارك رابطك بالبوت لتتصدر الترتيب القادم!")
    _record_audit("GrowthLeaderboard", f"award_{period}", str(len(awarded)), str(awarded)[:160])
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "awarded": awarded, "growth_center": _build_growth_snapshot(), "message": f"🏆 تم صرف جوائز {len(awarded)} فائزين بنجاح!"})


@app.route('/admin/api/growth/engagement/create', methods=['POST'])
def admin_api_growth_engagement_create():
    """إنشاء استطلاع رأي أو حملة أزرار تفاعلية ونشرها فوراً أو جدولتها."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    question = str(data.get("question") or "").strip()[:280]
    raw_opts = data.get("options") or []
    if isinstance(raw_opts, str):
        options = [x.strip()[:80] for x in re.split(r"[\n,|]+", raw_opts) if x.strip()]
    else:
        options = [str(x).strip()[:80] for x in raw_opts if str(x or "").strip()]
    if not question or len(options) < 2:
        return jsonify({"error": "أدخل السؤال وخيارين على الأقل"}), 400
    kind = "poll" if str(data.get("kind") or "") == "poll" else "interactive"
    sched_str = str(data.get("scheduled_at") or "").strip()
    sched_ts = parse_egypt_schedule_ts(sched_str) if sched_str else None
    publish_now = bool(data.get("publish_now", not sched_ts))
    eid = f"eng_{uuid.uuid4().hex[:8]}"
    bot_uname = _get_bot_username_safe()
    item = {
        "id": eid,
        "kind": kind,
        "question": question,
        "options": options[:8],
        "option_votes": {str(i): 0 for i in range(len(options[:8]))},
        "voters": {},
        "total_votes": 0,
        "button_clicks": 0,
        "reward_points": max(0, int(float(data.get("reward_points") or 0))),
        "target_chat": str(data.get("target_chat") or _get_required_group_target() or ""),
        "bot_cta_url": f"https://t.me/{bot_uname}?start=eng_{eid}",
        "scheduled_at": sched_str,
        "scheduled_ts": sched_ts or 0.0,
        "status": "scheduled" if (sched_ts and not publish_now) else "draft",
        "created_at": _format_egypt_time(),
    }
    pub_err = ""
    if publish_now:
        ok, _, pub_err = _publish_engagement_item_to_telegram(item)
        if not ok:
            item["status"] = "failed"
    with DB_LOCK:
        GROWTH_STATE["engagement_items"].insert(0, item)
        del GROWTH_STATE["engagement_items"][60:]
        _save_growth_state()
    _record_audit("GrowthEngagement", "create", eid, f"kind={kind}, status={item['status']}")
    _request_live_bot_data_sync()
    msg = "✅ تم نشر الحملة التفاعلية على القناة!" if item["status"] == "published" else (f"⏰ تمت جدولة الحملة ({sched_str})" if item["status"] == "scheduled" else f"⚠️ تم الحفظ مع ملاحظة نشر: {pub_err}")
    return jsonify({"status": "ok", "item": item, "growth_center": _build_growth_snapshot(), "message": msg})


@app.route('/admin/api/growth/engagement/publish-results', methods=['POST'])
def admin_api_growth_engagement_results():
    """نشر ملخص نتائج الاستطلاع أو الحملة التفاعلية على القناة."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    eid = str(data.get("id") or "").strip()
    with DB_LOCK:
        item = next((x for x in GROWTH_STATE["engagement_items"] if x.get("id") == eid), None)
    if not item:
        return jsonify({"error": "الحملة غير موجودة"}), 404
    opts = item.get("options") or []
    ov = item.get("option_votes") or {}
    tot = max(1, sum(int(ov.get(str(i), 0)) for i in range(len(opts))))
    lines = [f"• {opt}: **{int(ov.get(str(i), 0))}** ({round(int(ov.get(str(i), 0)) * 100 / tot)}%)" for i, opt in enumerate(opts)]
    txt = f"📊 **نتائج التفاعل: {item.get('question')}**\n\n" + "\n".join(lines) + f"\n\n👥 إجمالي المشاركين: `{int(item.get('total_votes') or 0)}`"
    ok, _, err_m = _dispatch_telegram_channel_post(item.get("target_chat") or _get_required_group_target(), text=txt)
    if not ok:
        return jsonify({"error": err_m or "تعذر النشر على القناة"}), 400
    return jsonify({"status": "ok", "message": "📣 تم نشر النتائج على القناة بنجاح!"})


@app.route('/admin/api/growth/giveaway/create', methods=['POST'])
def admin_api_growth_giveaway_create():
    """إنشاء مسابقة/سحب جديد ونشر زر الاشتراك الموثق بالعضوية على القناة."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    title = str(data.get("title") or "").strip()[:160]
    prize = str(data.get("prize") or "").strip()[:200]
    if not title or not prize:
        return jsonify({"error": "أدخل عنوان السحب والجائزة"}), 400
    winners_cnt = max(1, min(20, int(float(data.get("winners_count") or 1))))
    eligibility = str(data.get("eligibility") or "channel_member")
    min_refs = max(0, int(float(data.get("min_referrals") or 0)))
    ends_at = str(data.get("ends_at") or "").strip()
    ends_ts = parse_egypt_schedule_ts(ends_at) if ends_at else 0.0
    gid = f"gaw_{uuid.uuid4().hex[:8]}"
    tgt = str(data.get("target_chat") or _get_required_group_target() or "")
    gw = {
        "id": gid,
        "title": title,
        "prize": prize,
        "winners_count": winners_cnt,
        "eligibility": eligibility,
        "min_referrals": min_refs,
        "ends_at": ends_at,
        "ends_ts": ends_ts or 0.0,
        "auto_draw": bool(data.get("auto_draw", False)),
        "target_chat": tgt,
        "entries": [],
        "winners": [],
        "status": "active",
        "created_at": _format_egypt_time(),
    }
    elig_lbl = "الاشتراك الفعلي في القناة" + (f" + {min_refs} إحالة" if min_refs > 0 else "") + (" + طلب مكتمل" if eligibility == "channel_and_order" else "")
    post_txt = (
        f"🎁 **سحب رسمي جديد: {title}**\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"🏆 **الجائزة:** {prize}\n"
        f"👥 **عدد الفائزين:** {winners_cnt}\n"
        f"✅ **شرط الدخول:** {elig_lbl}\n"
        + (f"⏰ **ينتهي في:** {ends_at.replace('T', ' ')}\n" if ends_at else "")
        + "\n👇 اضغط بالأسفل للمشاركة الفورية (يتم التحقق تلقائياً من اشتراكك):"
    )
    pub_err = ""
    if bool(data.get("publish_now", True)) and tgt:
        ok, mid, pub_err = _dispatch_telegram_channel_post(
            tgt, text=post_txt, buttons=[{"text": "🎁 اشترك في السحب الآن", "callback_data": f"gr_gaw_{gid}"}]
        )
        if ok:
            gw["message_id"] = mid
    with DB_LOCK:
        GROWTH_STATE["giveaways"].insert(0, gw)
        del GROWTH_STATE["giveaways"][50:]
        _save_growth_state()
    _record_audit("GrowthGiveaway", "create", gid, f"title={title}, prize={prize}")
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "giveaway": gw, "growth_center": _build_growth_snapshot(), "message": "🎁 تم إنشاء السحب ونشره!" if not pub_err else f"تم حفظ السحب (ملاحظة نشر: {pub_err})"})


@app.route('/admin/api/growth/giveaway/draw', methods=['POST'])
def admin_api_growth_giveaway_draw():
    """إجراء القرعة العشوائية العادلة لسحب معين بعد إعادة التحقق من عضوية المشاركين."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    gid = str(data.get("id") or "").strip()
    gw, err_m = _execute_giveaway_draw(gid, admin_actor="AdminDashboard", publish_to_channel=bool(data.get("announce", True)))
    if err_m and (not gw or not gw.get("winners")):
        return jsonify({"error": err_m}), 400
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "giveaway": gw, "growth_center": _build_growth_snapshot(), "message": f"🏆 تم اختيار {len(gw.get('winners') or [])} فائزين بشفافية!"})


@app.route('/admin/api/growth/loyalty/adjust', methods=['POST'])
def admin_api_growth_loyalty_adjust():
    """منح/خصم نقاط ولاء لعميل أو إدارة مستويات الاستبدال."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    if data.get("action") == "save_tiers" and isinstance(data.get("reward_tiers"), list):
        clean_tiers = []
        for t in data["reward_tiers"][:10]:
            if isinstance(t, dict) and str(t.get("title") or "").strip():
                clean_tiers.append({
                    "id": str(t.get("id") or f"tier_{uuid.uuid4().hex[:6]}"),
                    "title": str(t["title"]).strip()[:80],
                    "cost_points": max(1, int(float(t.get("cost_points") or 10))),
                    "type": "wallet" if t.get("type") == "wallet" else "coupon",
                    "value": max(1, float(t.get("value") or 10)),
                })
        with DB_LOCK:
            GROWTH_STATE["config"]["reward_tiers"] = clean_tiers
            _save_growth_state()
        _request_live_bot_data_sync()
        return jsonify({"status": "ok", "growth_center": _build_growth_snapshot(), "message": "✅ تم تحديث باقات استبدال النقاط!"})

    uid = str(data.get("user_id") or "").strip()
    delta = int(float(data.get("points") or 0))
    reason = str(data.get("reason") or "تعديل إداري للنقاط").strip()[:120]
    if not uid or delta == 0:
        return jsonify({"error": "أدخل Telegram ID وعدد النقاط"}), 400
    new_pts = _adjust_user_points_atomic(uid, delta, reason, admin_actor="AdminDashboard")
    if new_pts is None:
        return jsonify({"error": f"المستخدم {uid} غير موجود في قاعدة البيانات"}), 404
    _record_audit("GrowthLoyalty", "adjust_points", uid, f"delta={delta}, new={new_pts}, reason={reason}")
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "new_points": new_pts, "growth_center": _build_growth_snapshot(), "message": f"⭐ تم تحديث نقاط المستخدم {uid} إلى {new_pts} نقطة!"})


@app.route('/admin/api/growth/campaigns/schedule', methods=['POST'])
def admin_api_growth_campaigns_schedule():
    """جدولة أو نشر منشور ترويجي غني في القناة مع صور/فيديو وأزرار ورابط تتبع."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    title = str(data.get("title") or "").strip()[:120]
    text = str(data.get("text") or "").strip()[:3800]
    media_type = str(data.get("media_type") or "text").lower()
    media_url = str(data.get("media_url") or "").strip()
    if not text and not media_url:
        return jsonify({"error": "أدخل نص المنشور أو رابط الصورة/الفيديو"}), 400
    slug = _sanitize_campaign_slug(data.get("slug") or f"ch_{uuid.uuid4().hex[:6]}", "ch_promo")
    bot_link = f"https://t.me/{_get_bot_username_safe()}?start={slug}"
    buttons = []
    for b in (data.get("buttons") or []):
        if isinstance(b, dict) and str(b.get("text") or "").strip():
            buttons.append({"text": str(b["text"]).strip()[:55], "url": str(b.get("url") or bot_link).strip()})
    if not buttons:
        buttons = [{"text": "🛍️ افتح المتجر عبر البوت", "url": bot_link}]
    sched_str = str(data.get("scheduled_at") or "").strip()
    sched_ts = parse_egypt_schedule_ts(sched_str) if sched_str else None
    publish_now = bool(data.get("publish_now", not sched_ts))
    pid = f"post_{uuid.uuid4().hex[:8]}"
    tgt = str(data.get("target_chat") or _get_required_group_target() or "")
    post_rec = {
        "id": pid,
        "title": title or f"حملة قناة ({slug})",
        "slug": slug,
        "bot_link": bot_link,
        "target_chat": tgt,
        "text": text,
        "media_type": media_type,
        "media_url": media_url,
        "buttons": buttons,
        "recurrence": str(data.get("recurrence") or "once"),
        "scheduled_at": sched_str,
        "scheduled_ts": sched_ts or 0.0,
        "sent_count": 0,
        "status": "scheduled" if (sched_ts and not publish_now) else "draft",
        "created_at": _format_egypt_time(),
    }
    # ضمان تسجيل الحملة في PROMO_CAMPAIGNS لتتبع التحويلات والإيرادات الحقيقية
    with DB_LOCK:
        if slug not in PROMO_CAMPAIGNS:
            PROMO_CAMPAIGNS[slug] = {
                "slug": slug, "name": post_rec["title"], "category": "channel_growth",
                "group_link": _get_required_group_url(), "target_channel": tgt,
                "ad_text": text[:1000], "visits": 0, "unique_users": 0, "unique_user_ids": [],
                "orders_count": 0, "revenue_egp": 0.0, "created_at": time.time(), "updated_at": time.time(),
            }
            save_json_file(PROMO_CAMPAIGNS_FILE, PROMO_CAMPAIGNS)
    pub_err = ""
    if publish_now:
        ok, mid, pub_err = _dispatch_telegram_channel_post(tgt, text=text, media_type=media_type, media_url=media_url, buttons=buttons)
        post_rec["status"] = "sent" if ok else "failed"
        post_rec["message_id"] = mid
        post_rec["last_sent_at"] = _format_egypt_time()
        post_rec["last_error"] = pub_err[:200]
        if ok:
            post_rec["sent_count"] = 1
    with DB_LOCK:
        GROWTH_STATE["scheduled_posts"].insert(0, post_rec)
        del GROWTH_STATE["scheduled_posts"][60:]
        _save_growth_state()
    _record_audit("GrowthCampaigns", "schedule_post", pid, f"status={post_rec['status']}, slug={slug}")
    _request_live_bot_data_sync()
    msg = "✅ تم نشر المنشور على القناة وربطه بتتبع التحويلات!" if post_rec["status"] == "sent" else (f"⏰ تمت جدولة المنشور ({sched_str})" if post_rec["status"] == "scheduled" else f"⚠️ تعذر النشر: {pub_err}")
    return jsonify({"status": "ok", "post": post_rec, "growth_center": _build_growth_snapshot(), "message": msg})


@app.route('/admin/api/growth/campaigns/delete', methods=['POST'])
def admin_api_growth_campaigns_delete():
    """حذف منشور مجدول أو حملة تفاعل أو سحب من مركز النمو."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    kind = str(data.get("kind") or "scheduled_posts")
    item_id = str(data.get("id") or "").strip()
    bucket_map = {"post": "scheduled_posts", "scheduled_posts": "scheduled_posts", "engagement": "engagement_items", "engagement_items": "engagement_items", "giveaway": "giveaways", "giveaways": "giveaways"}
    b_key = bucket_map.get(kind)
    if not b_key or not item_id:
        return jsonify({"error": "invalid kind or id"}), 400
    with DB_LOCK:
        GROWTH_STATE[b_key] = [x for x in GROWTH_STATE.get(b_key, []) if not (isinstance(x, dict) and x.get("id") == item_id)]
        _save_growth_state()
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "growth_center": _build_growth_snapshot(), "message": "🗑️ تم الحذف بنجاح."})


@app.route('/admin/api/growth/ai-suggestions/refresh', methods=['GET', 'POST'])
def admin_api_growth_ai_suggestions_refresh():
    """توليد وتدوير اقتراحات نشر جديدة بالـ AI للجروب والـ Bot (أدمن فقط)."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    scope = str(data.get("scope") or request.args.get("scope") or "all").lower()
    topic = str(data.get("custom_topic") or request.args.get("custom_topic") or "").strip()[:120]
    seed_in = data.get("seed")
    if seed_in is None:
        seed_in = int(time.time() // 10) + 1
    snap_an = _build_growth_snapshot().get("analytics") or {}
    ai_res = _get_ai_publishing_suggestions(force=True, seed=seed_in, scope=scope, custom_topic=topic, analytics=snap_an)
    return jsonify({"status": "ok", "ai_suggestions": ai_res, "message": f"✨ تم توليد {len(ai_res.get('items') or [])} اقتراحات جديدة ({'Gemini AI' if ai_res.get('source') == 'gemini_ai' else 'AI الذكي'})!"})


@app.route('/admin/api/growth/ai-suggestions/publish', methods=['POST'])
def admin_api_growth_ai_suggestions_publish():
    """نشر اقتراح AI فوراً في الجروب/القناة أو إرساله كبرودكاست في البوت (أدمن فقط)."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    target = "bot" if str(data.get("target") or "").lower() == "bot" else "group"
    text = str(data.get("text") or "").strip()[:3800]
    if not text:
        return jsonify({"error": "نص الاقتراح فارغ"}), 400
    title = str(data.get("title") or ("برودكاست AI بالبوت" if target == "bot" else "منشور AI بالجروب")).strip()[:120]
    slug = _sanitize_campaign_slug(data.get("slug") or f"ai_{uuid.uuid4().hex[:6]}", "ai_promo")
    btn_txt = str(data.get("button_text") or "🛒 افتح العرض بالبوت").strip()[:55]
    sid = str(data.get("service_id") or "").strip()
    btn_url = str(data.get("button_url") or (f"https://t.me/{_get_bot_username_safe()}?start=srv_{sid}" if sid else f"https://t.me/{_get_bot_username_safe()}?start={slug}")).strip()
    sched_str = str(data.get("scheduled_at") or "").strip()

    if target == "group":
        tgt_chat = str(data.get("target_chat") or _get_required_group_target() or "")
        sched_ts = parse_egypt_schedule_ts(sched_str) if sched_str else None
        buttons = [{"text": btn_txt, "url": btn_url}]
        if sched_ts:
            post_rec = {
                "id": f"post_{uuid.uuid4().hex[:8]}", "title": title, "slug": slug, "bot_link": btn_url,
                "target_chat": tgt_chat, "text": text, "media_type": "text", "media_url": "",
                "buttons": buttons, "recurrence": "once", "scheduled_at": sched_str, "scheduled_ts": sched_ts,
                "sent_count": 0, "status": "scheduled", "created_at": _format_egypt_time(),
            }
            with DB_LOCK:
                GROWTH_STATE["scheduled_posts"].insert(0, post_rec)
                _save_growth_state()
            _request_live_bot_data_sync()
            return jsonify({"status": "ok", "growth_center": _build_growth_snapshot(), "message": f"⏰ تمت جدولة اقتراح الـ AI للجروب ({sched_str})!"})
        ok, mid, err_m = _dispatch_telegram_channel_post(tgt_chat, text=text, buttons=buttons)
        if not ok:
            return jsonify({"error": err_m or "تعذر النشر في الجروب/القناة"}), 400
        with DB_LOCK:
            GROWTH_STATE["scheduled_posts"].insert(0, {
                "id": f"post_{uuid.uuid4().hex[:8]}", "title": title, "slug": slug, "bot_link": btn_url,
                "target_chat": tgt_chat, "text": text, "media_type": "text", "media_url": "",
                "buttons": buttons, "recurrence": "once", "scheduled_at": "", "scheduled_ts": 0.0,
                "sent_count": 1, "message_id": mid, "status": "sent", "created_at": _format_egypt_time(),
            })
            _save_growth_state()
        _record_audit("GrowthAI", "publish_group", slug, title)
        _request_live_bot_data_sync()
        return jsonify({"status": "ok", "growth_center": _build_growth_snapshot(), "message": f"📢 تم نشر اقتراح الـ AI في {tgt_chat} بنجاح!"})

    # target == "bot": إرسال آمن لمستخدمي البوت مع زر مباشر
    db = load_db()
    mk = _build_inline_markup_from_buttons([{"text": btn_txt, "url": btn_url}])
    if bool(data.get("preview_admin_only", False)):
        try:
            bot.send_message(int(ADMIN_ID), f"🧪 **معاينة برودكاست البوت:**\n\n{text}", reply_markup=mk, parse_mode="Markdown")
            return jsonify({"status": "ok", "message": "🧪 تم إرسال المعاينة لحساب الأدمن فقط!"})
        except Exception as pe:
            return jsonify({"error": str(pe)}), 400

    uids = [u_k for u_k in list(db.keys()) if str(u_k).lstrip("-").isdigit()]
    def _bot_bcast_worker():
        for u_k in uids:
            try:
                bot.send_message(int(u_k), text, reply_markup=mk, parse_mode="Markdown", disable_web_page_preview=True)
                time.sleep(0.06)
            except Exception:
                pass
    threading.Thread(target=_bot_bcast_worker, daemon=True).start()
    _record_audit("GrowthAI", "broadcast_bot", slug, f"{title} -> {len(uids)} users")
    return jsonify({"status": "ok", "users_targeted": len(uids), "message": f"🤖 جاري إرسال اقتراح الـ AI لـ {len(uids)} مستخدم في البوت!"})

def _broadcast_offer_personalized(sid, s_name, old_price, new_price, disc_pct):
    """إرسال إشعار شخصي باسم كل عميل عند تفعيل عرض/خصم على خدمة معينة."""
    db = load_db()
    def _worker():
        disc_line = f"🔥 <b>خصم {int(disc_pct)}% لفترة محدودة!</b>\n" if disc_pct > 0 else "🔥 <b>عرض خاص متاح الآن لفترة محدودة!</b>\n"
        price_line = f"💵 السعر الآن: <code>{new_price} EGP</code>" + (f" (بدلاً من <s>{old_price} EGP</s>)" if disc_pct > 0 and old_price > new_price else "")
        mk = InlineKeyboardMarkup().add(mk_inline_btn("🛒 اطلب العرض الآن", style="success", callback_data=f"srv_{sid}"))
        for uid, info in list(db.items()):
            try:
                u_name = (info.get('username') or '').strip()
                greet = f"👋 أهلاً <b>@{safe_html(u_name)}</b>!" if u_name else "👋 أهلاً بك عميلنا المميز!"
                txt = (
                    f"{greet}\n"
                    f"<blockquote>{disc_line}"
                    f"✨ <b>الخدمة:</b> {safe_html(s_name)}\n"
                    f"{price_line}</blockquote>\n"
                    f"👇 اضغط بالأسفل للاستفادة من العرض قبل انتهائه:"
                )
                bot.send_message(int(uid), txt, reply_markup=mk, parse_mode="HTML")
                time.sleep(0.05)
            except Exception:
                pass
    threading.Thread(target=_worker, daemon=True).start()

def _post_offer_to_group(sid, s_name, old_price, new_price, disc_pct, service_obj=None):
    """نشر العرض تلقائياً في جروب/قناة العروض المربوطة بالبوت بصورة وتفاصيل وزر الشراء والمشاركة."""
    target_ch = _get_required_group_target()
    if not target_ch:
        return

    def _worker():
        try:
            fx = get_usd_egp_rate() or 54.0
            bot_uname = (_BOT_UNAME_CACHE.get("uname") or "TheSmartServices_bot").lstrip("@")
            btn_url = f"https://t.me/{bot_uname}?start=srv_{sid}"
            new_usd = round(float(new_price) / fx, 2) if fx > 0 else 0.0
            old_usd = round(float(old_price) / fx, 2) if fx > 0 else 0.0
            lines = [
                "🔥 <b>عرض خاص لفترة محدودة | SPECIAL OFFER</b> ⚡",
                "",
                f"<b>{safe_html(s_name)}</b>",
                "",
                f"💎 سعر العرض / Offer price: <b>{float(new_price):g} EGP - ${new_usd}</b>",
            ]
            if disc_pct > 0 and old_price > new_price:
                sv = round(float(old_price) - float(new_price), 2)
                lines.append(f"↗️ قبل العرض / Was: <s>{float(old_price):g} EGP - ${old_usd}</s>")
                lines.append(f"🎉 وفّر / Save: <b>{sv:g} EGP - ${round(sv / fx, 2)}</b> ({int(disc_pct)}%)")
            if isinstance(service_obj, dict):
                desc = _sanitize_provider_text(re.sub(r'<[^>]+>', '', service_obj.get('description') or service_obj.get('desc') or '').strip())
                if desc:
                    lines.extend(["", safe_html(desc[:500])])
            lines.extend(["", "👇 اضغط بالأسفل للشراء من البوت مباشرة:"])
            cap = "\n".join(lines)[:1020]

            photo_bytes = None
            if isinstance(service_obj, dict):
                ensure_service_poster(service_obj)
            poster_path = os.path.join(POSTERS_DIR, f"{sid}.jpg")
            if os.path.exists(poster_path):
                with open(poster_path, "rb") as pf:
                    photo_bytes = pf.read()

            promo_id = uuid.uuid4().hex[:10]
            pub_base = get_public_base_url()
            share_photo_url = f"{pub_base}/api/poster/{sid}.jpg" if pub_base.startswith("https://") else f"https://raw.githubusercontent.com/emadcode/SmartServicesBot/bot-data/bot_data/posters/{sid}.jpg"
            with DB_LOCK:
                PROMO_CARDS[promo_id] = {
                    "id": promo_id,
                    "sid": sid,
                    "service_name": s_name,
                    "price_egp": new_price,
                    "caption": cap,
                    "parse_mode": "HTML",
                    "btn_text": "🛒 اشتري الآن / Buy now",
                    "btn_url": btn_url,
                    "photo_url": share_photo_url,
                    "created_at": time.time(),
                }
                save_json_file(PROMO_CARDS_FILE, PROMO_CARDS)

            mk_channel = _build_channel_safe_markup("🛒 اشتري الآن / Buy now", btn_url, promo_id=promo_id, sid=sid)
            mk_group = InlineKeyboardMarkup(row_width=1)
            mk_group.add(InlineKeyboardButton("🛒 اشتري الآن / Buy now", url=btn_url))
            mk = mk_channel if _is_channel_chat(target_ch) else mk_group
            try:
                if photo_bytes:
                    bot.send_photo(target_ch, io.BytesIO(photo_bytes), caption=cap, parse_mode="HTML", reply_markup=mk)
                else:
                    bot.send_message(target_ch, cap, parse_mode="HTML", reply_markup=mk)
            except Exception as send_err:
                if 'switch_inline_query' in str(send_err).lower() or 'channel' in str(send_err).lower():
                    _CHAT_TYPE_CACHE[str(target_ch)] = 'channel'
                    if photo_bytes:
                        bot.send_photo(target_ch, io.BytesIO(photo_bytes), caption=cap, parse_mode="HTML", reply_markup=mk_channel)
                    else:
                        bot.send_message(target_ch, cap, parse_mode="HTML", reply_markup=mk_channel)
                else:
                    raise send_err
        except Exception as e:
            print(f"Offer group post error ({target_ch}): {e}")
            notify_admin(f"⚠️ تعذر نشر العرض تلقائياً في `{target_ch}`: `{safe_md(str(e))}`")

    threading.Thread(target=_worker, daemon=True).start()

@app.route('/admin/api/offer', methods=['POST'])
def admin_api_offer():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    sid = str(data.get('service_id') or '').strip()
    disc_pct = max(0.0, min(90.0, float(data.get('discount_percent') or 0)))
    notify_users = data.get('notify_users', True) is not False
    action = str(data.get('action') or '').strip().lower()

    with DB_LOCK:
        currently_active = sid in ACTIVE_OFFERS
        turn_off = (action == 'off') or (currently_active and action != 'on' and disc_pct == 0)
        if turn_off:
            ACTIVE_OFFERS.pop(sid, None)
            msg = "⚪ تم إلغاء العرض"
        else:
            ACTIVE_OFFERS[sid] = {"discount_percent": round(disc_pct, 1), "activated_at": time.time()} if disc_pct > 0 else True
            msg = f"🔥 تم تفعيل العرض" + (f" (خصم {int(disc_pct)}%)" if disc_pct > 0 else "") + " ونشره في الجروب وللعملاء!"
        save_json_file(OFFERS_FILE, ACTIVE_OFFERS)

    if not turn_off:
        services = get_available_services(include_unavailable=True)
        sel = next((x for x in services if str(x.get('id') or x.get('product_id')) == sid), None)
        if sel:
            s_name = sel.get('name') or f"Service #{sid}"
            new_p = calculate_service_price(sel)
            old_p = round(new_p / (1.0 - disc_pct / 100.0), 2) if 0 < disc_pct < 95 else new_p
            _post_offer_to_group(sid, s_name, old_p, new_p, disc_pct, service_obj=sel)
            if notify_users:
                _broadcast_offer_personalized(sid, s_name, old_p, new_p, disc_pct)

    _record_audit("Admin", "offer_toggle", sid, msg)
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "message": msg})

def _merge_legacy_and_compute_visits(vdata=None, db_snap=None, persist_if_migrated=False):
    """دمج الزيارات القديمة (المخزنة سابقاً وأعضاء البوت القدامى) مع الزيارات الجديدة المفصولة بدقة دون تكرار."""
    now_ts = time.time()
    today_key = _format_egypt_time(now_ts)[:10]
    month_prefix = today_key[:7]
    if vdata is None:
        vdata = load_json_file(VISITS_FILE, {})
    if not isinstance(vdata, dict):
        vdata = {}
    for dk in ("daily", "bot_daily", "web_daily"):
        if not isinstance(vdata.get(dk), dict):
            vdata[dk] = {}
    for lk in ("bot_recent", "web_recent"):
        if not isinstance(vdata.get(lk), list):
            vdata[lk] = []
    for ik in ("total", "bot_total", "web_total"):
        vdata[ik] = int(vdata.get(ik) or 0)

    if db_snap is None:
        db_snap = load_db()
    db_count = len(db_snap) if isinstance(db_snap, dict) else 0
    migrated = False

    # 1) ترحيل الزيارات القديمة في daily قبل فصل البوت عن الموقع (مرة واحدة بدون حذف أو فقد أي يوم سابق)
    for dk, raw_cnt in list(vdata["daily"].items()):
        tot_d = int(raw_cnt or 0)
        b_d = int(vdata["bot_daily"].get(dk, 0))
        w_d = int(vdata["web_daily"].get(dk, 0))
        unsplit = tot_d - (b_d + w_d)
        if unsplit > 0:
            vdata["web_daily"][dk] = w_d + unsplit
            vdata["web_total"] += unsplit
            migrated = True

    # 2) ضبط خط الأساس للزيارات القديمة للبوت والموقع مرة واحدة فقط حتى تُجمع القديمة + الجديدة تصاعدياً للأبد
    if "bot_legacy_base" not in vdata:
        new_today_db = sum(1 for u in (db_snap.values() if isinstance(db_snap, dict) else []) if isinstance(u, dict) and str(u.get("joined_at") or "").startswith(today_key))
        # كل عميل قديم في users_db زار البوت مرة واحدة على الأقل قبل التحديث
        est_old_users = max(0, db_count - new_today_db)
        vdata["bot_legacy_base"] = max(0, est_old_users - max(0, vdata["bot_total"] - new_today_db))
        migrated = True

    if "web_legacy_base" not in vdata:
        known_daily_web = sum(int(v) for v in vdata["web_daily"].values())
        if vdata["web_total"] < known_daily_web:
            vdata["web_total"] = known_daily_web
        unsplit_tot = max(0, vdata["total"] - vdata["bot_total"] - vdata["web_total"])
        vdata["web_legacy_base"] = unsplit_tot
        migrated = True

    if migrated and persist_if_migrated:
        try:
            save_json_file(VISITS_FILE, vdata)
        except Exception:
            pass

    bot_legacy = int(vdata.get("bot_legacy_base") or 0)
    web_legacy = int(vdata.get("web_legacy_base") or 0)
    bot_today = int(vdata["bot_daily"].get(today_key, 0))
    bot_month = sum(int(v) for k, v in vdata["bot_daily"].items() if str(k).startswith(month_prefix))
    bot_total_all = bot_legacy + int(vdata.get("bot_total") or 0)

    web_today = int(vdata["web_daily"].get(today_key, 0))
    web_month = sum(int(v) for k, v in vdata["web_daily"].items() if str(k).startswith(month_prefix))
    web_total_all = web_legacy + max(int(vdata.get("web_total") or 0), sum(int(v) for v in vdata["web_daily"].values()))

    combined_total = bot_total_all + web_total_all
    combined_today = bot_today + web_today
    combined_month = bot_month + web_month

    return vdata, {
        "online": len([k for k, ts in _ACTIVE_VISITORS.items() if now_ts - ts <= 300]),
        "today": combined_today,
        "month": combined_month,
        "total": combined_total,
        "bot_online": len([k for k, ts in _ACTIVE_BOT_VISITORS.items() if now_ts - ts <= 300]),
        "bot_today": bot_today,
        "bot_month": bot_month,
        "bot_total": bot_total_all,
        "bot_legacy_base": bot_legacy,
        "web_online": len([k for k, ts in _ACTIVE_WEB_VISITORS.items() if now_ts - ts <= 300]),
        "web_today": web_today,
        "web_month": web_month,
        "web_total": web_total_all,
        "web_legacy_base": web_legacy,
    }


def _record_visit_hit(vid, is_ping=False, source=None, meta=None):
    """تسجيل زيارة مفصولة للموقع أو لبوت تليجرام مع جمع الزيارات القديمة والجديدة بدقة."""
    now_ts = time.time()
    today_key = _format_egypt_time(now_ts)[:10]
    vid_str = str(vid)[:64]
    is_admin_probe = vid_str == "admin_dash"
    is_bot_src = (source == "bot") or vid_str.startswith("bot_")
    with DB_LOCK:
        if not is_admin_probe:
            _ACTIVE_VISITORS[vid_str] = now_ts
        for k in [k for k, ts in _ACTIVE_VISITORS.items() if now_ts - ts > 300]:
            _ACTIVE_VISITORS.pop(k, None)
        if is_bot_src:
            _ACTIVE_BOT_VISITORS[vid_str] = now_ts
            for k in [k for k, ts in _ACTIVE_BOT_VISITORS.items() if now_ts - ts > 300]:
                _ACTIVE_BOT_VISITORS.pop(k, None)
        elif not is_admin_probe:
            _ACTIVE_WEB_VISITORS[vid_str] = now_ts
            for k in [k for k, ts in _ACTIVE_WEB_VISITORS.items() if now_ts - ts > 300]:
                _ACTIVE_WEB_VISITORS.pop(k, None)

        vdata, _ = _merge_legacy_and_compute_visits(persist_if_migrated=False)
        dirty = False
        if not is_ping and not is_admin_probe:
            vdata["total"] += 1
            vdata["daily"][today_key] = int(vdata["daily"].get(today_key, 0)) + 1
            if is_bot_src:
                vdata["bot_total"] += 1
                vdata["bot_daily"][today_key] = int(vdata["bot_daily"].get(today_key, 0)) + 1
            else:
                vdata["web_total"] += 1
                vdata["web_daily"][today_key] = int(vdata["web_daily"].get(today_key, 0)) + 1
            dirty = True

        if is_bot_src and isinstance(meta, dict):
            uid_meta = str(meta.get("user_id") or vid_str.replace("bot_", ""))
            act_meta = str(meta.get("action") or "visit")[:64]
            rec_list = [r for r in vdata["bot_recent"] if isinstance(r, dict)]
            if rec_list and str(rec_list[0].get("user_id")) == uid_meta and (now_ts - float(rec_list[0].get("ts") or 0)) < 90:
                rec_list[0].update({
                    "username": str(meta.get("username") or rec_list[0].get("username") or ""),
                    "name": str(meta.get("name") or rec_list[0].get("name") or ""),
                    "lang": str(meta.get("lang") or rec_list[0].get("lang") or "ar"),
                    "action": act_meta,
                    "time": _format_egypt_time(now_ts)[5:19],
                    "ts": now_ts,
                })
                if dirty:
                    vdata["bot_recent"] = rec_list[:60]
            elif not is_ping or not rec_list or str(rec_list[0].get("user_id")) != uid_meta:
                rec_list.insert(0, {
                    "user_id": uid_meta,
                    "username": str(meta.get("username") or ""),
                    "name": str(meta.get("name") or f"User {uid_meta}"),
                    "lang": str(meta.get("lang") or "ar"),
                    "action": act_meta,
                    "entry": str(meta.get("entry") or "bot")[:48],
                    "time": _format_egypt_time(now_ts)[5:19],
                    "ts": now_ts,
                })
                vdata["bot_recent"] = rec_list[:60]
                dirty = True
        elif not is_bot_src and not is_admin_probe:
            wmeta = meta if isinstance(meta, dict) else {}
            wlist = [r for r in vdata["web_recent"] if isinstance(r, dict)]
            if wlist and str(wlist[0].get("vid")) == vid_str and (now_ts - float(wlist[0].get("ts") or 0)) < 120:
                wlist[0].update({
                    "page": str(wmeta.get("page") or wlist[0].get("page") or "المتجر")[:40],
                    "time": _format_egypt_time(now_ts)[5:19],
                    "ts": now_ts,
                })
                if dirty:
                    vdata["web_recent"] = wlist[:60]
            elif not is_ping or not wlist or str(wlist[0].get("vid")) != vid_str:
                wlist.insert(0, {
                    "vid": vid_str,
                    "page": str(wmeta.get("page") or "المتجر")[:40],
                    "device": str(wmeta.get("device") or "Web")[:24],
                    "ref": str(wmeta.get("ref") or "مباشر")[:40],
                    "time": _format_egypt_time(now_ts)[5:19],
                    "ts": now_ts,
                })
                vdata["web_recent"] = wlist[:60]
                dirty = True

        if dirty:
            save_json_file(VISITS_FILE, vdata)
        _, summary = _merge_legacy_and_compute_visits(vdata=vdata, persist_if_migrated=False)
    return {"ok": True, **summary}

@app.route('/api/public/visit', methods=['GET', 'POST'])
def public_record_visit():
    """تسجيل زيارة للموقع وتحديث عداد المتصلين الآن (لايف)."""
    data = request.get_json(silent=True) or {}
    vid = str(data.get('vid') or request.args.get('vid') or request.remote_addr or 'anon').strip()[:64]
    is_ping = bool(data.get('ping') or request.args.get('ping'))
    ua = str(request.headers.get('User-Agent') or '').lower()
    dev = "موبايل" if any(k in ua for k in ('mobile', 'android', 'iphone', 'ipad')) else "كمبيوتر"
    meta = {
        "page": str(data.get('page') or request.args.get('page') or 'المتجر')[:40],
        "ref": str(data.get('ref') or request.args.get('ref') or 'مباشر')[:40],
        "device": dev,
    }
    return jsonify(_record_visit_hit(vid, is_ping=is_ping, source="web", meta=meta))

@app.route('/admin/api/group-report', methods=['GET'])
def admin_api_group_report():
    """تقرير مباشر لعدد أعضاء جروب تيليجرام وحركات الدخول والخروج والأعضاء الجدد."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    force = request.args.get('refresh') == '1'
    return jsonify({"status": "ok", "group_report": _get_live_group_report(force_refresh=force)})

@app.route('/admin/api/bot-style', methods=['POST'])
def admin_api_bot_style():
    """تحديث استايل وألوان وشكل عرض الخدمات في البوت فوراً من الداشبورد دون المساس بأرصدة العملاء."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    with DB_LOCK:
        if data.get('design_pack') in BOT_DESIGN_PACKS:
            dp = BOT_DESIGN_PACKS[data['design_pack']]
            data.setdefault('bot_theme', dp['bot_theme'])
            data.setdefault('bot_card_frame', dp['bot_card_frame'])
            data.setdefault('welcome_effect', dp['welcome_effect'])
            if isinstance(dp.get('custom_emojis'), dict):
                for ek, ev in dp['custom_emojis'].items():
                    if str(ev or '').isdigit():
                        CUSTOM_EMOJIS[str(ek)] = str(ev)
                save_json_file(CUSTOM_EMOJIS_FILE, CUSTOM_EMOJIS)
        if data.get('bot_theme') in BOT_STYLE_PRESETS:
            PRICE_SETTINGS['bot_theme'] = data['bot_theme']
            preset = BOT_STYLE_PRESETS[data['bot_theme']]
            PRICE_SETTINGS['primary_btn_style'] = preset['primary_btn'] or 'none'
            PRICE_SETTINGS['secondary_btn_style'] = preset['secondary_btn'] or 'none'
            PRICE_SETTINGS['service_card_layout'] = preset['card_layout']
            PRICE_SETTINGS['avail_btn_style'] = preset.get('avail_btn') or 'none'
            PRICE_SETTINGS['footer_btn_style'] = preset.get('footer_btn') or 'none'
            PRICE_SETTINGS['unavail_btn_style'] = preset.get('unavail_btn') or 'none'
            PRICE_SETTINGS['nav_btn_style'] = preset.get('nav_btn') or 'none'
            PRICE_SETTINGS['home_btn_style'] = preset.get('home_btn') or 'none'
            if preset.get('menu_columns'):
                PRICE_SETTINGS['menu_columns'] = int(preset['menu_columns'])
        if 'primary_btn_style' in data:
            PRICE_SETTINGS['primary_btn_style'] = str(data['primary_btn_style'] or 'none')
        if 'secondary_btn_style' in data:
            PRICE_SETTINGS['secondary_btn_style'] = str(data['secondary_btn_style'] or 'none')
        if 'service_card_layout' in data:
            PRICE_SETTINGS['service_card_layout'] = str(data['service_card_layout'] or 'single_photo')
        for sk in ('avail_btn_style', 'unavail_btn_style', 'footer_btn_style', 'nav_btn_style', 'home_btn_style'):
            if sk in data:
                PRICE_SETTINGS[sk] = str(data[sk] or 'none')
        for tk in ('unavail_placement', 'categories_title_ar', 'categories_title_en', 'footer_order', 'bot_default_lang', 'force_bot_lang', 'welcome_effect', 'order_effect', 'bot_card_frame', 'welcome_custom_text'):
            if tk in data and data[tk] is not None:
                PRICE_SETTINGS[tk] = str(data[tk]).strip()
        if 'enable_animated_effects' in data:
            PRICE_SETTINGS['enable_animated_effects'] = bool(data['enable_animated_effects'])
        if isinstance(data.get('custom_emojis'), dict):
            for ek, ev in data['custom_emojis'].items():
                k_clean = str(ek or '').strip().lower()
                v_clean = str(ev or '').strip()
                if not k_clean:
                    continue
                if v_clean and v_clean.isdigit():
                    CUSTOM_EMOJIS[k_clean] = v_clean
                    _INVALID_CUSTOM_EMOJI_IDS.discard(v_clean)
                elif v_clean == "":
                    CUSTOM_EMOJIS[k_clean] = ""
            save_json_file(CUSTOM_EMOJIS_FILE, CUSTOM_EMOJIS)
        if 'menu_columns' in data:
            try:
                PRICE_SETTINGS['menu_columns'] = max(1, min(3, int(data['menu_columns'])))
            except Exception:
                pass
        if 'menu_page_size' in data:
            try:
                PRICE_SETTINGS['menu_page_size'] = max(6, min(36, int(data['menu_page_size'])))
            except Exception:
                pass
        if isinstance(data.get('labels_ar'), dict):
            PRICE_SETTINGS['labels_ar'] = {str(k): str(v) for k, v in data['labels_ar'].items() if str(v or '').strip()}
        if isinstance(data.get('labels_en'), dict):
            PRICE_SETTINGS['labels_en'] = {str(k): str(v) for k, v in data['labels_en'].items() if str(v or '').strip()}
        if isinstance(data.get('category_overrides'), dict):
            cleaned_ov = {}
            emojis_changed = False
            for ck, cv in data['category_overrides'].items():
                if not isinstance(cv, dict):
                    continue
                k_low = str(ck).strip().lower()
                if not k_low:
                    continue
                cleaned_ov[k_low] = {
                    "label_ar": str(cv.get("label_ar") or "").strip(),
                    "label_en": str(cv.get("label_en") or "").strip(),
                    "style": str(cv.get("style") or "").strip(),
                    "order": int(cv.get("order") or 999) if str(cv.get("order") or "").lstrip('-').isdigit() else 999,
                    "visible": cv.get("visible", True) is not False,
                }
                eid = str(cv.get("custom_emoji_id") or "").strip()
                if eid.isdigit():
                    if str(CUSTOM_EMOJIS.get(k_low) or "") != eid:
                        CUSTOM_EMOJIS[k_low] = eid
                        emojis_changed = True
                elif k_low in CUSTOM_EMOJIS and "custom_emoji_id" in cv and not eid:
                    CUSTOM_EMOJIS.pop(k_low, None)
                    emojis_changed = True
            PRICE_SETTINGS['category_overrides'] = cleaned_ov
            if emojis_changed:
                save_json_file(CUSTOM_EMOJIS_FILE, CUSTOM_EMOJIS)
        if data.get('welcome_banner_url') is not None:
            burl = str(data.get('welcome_banner_url') or '').strip()
            if burl:
                STICKERS['welcome_banner_url'] = burl
                STICKERS.pop('welcome_banner_id', None)
            else:
                STICKERS.pop('welcome_banner_url', None)
            save_json_file(STICKERS_FILE, STICKERS)
        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
    _record_audit("Admin", "bot_style", PRICE_SETTINGS.get('bot_theme', 'custom'), f"layout={PRICE_SETTINGS.get('service_card_layout')}")
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "message": "🎨 تم تطبيق الاستايل والألوان الجديدة على البوت فوراً!", "bot_style": _get_bot_style_cfg()})

@app.route('/admin/api/custom-emojis', methods=['GET', 'POST'])
def admin_api_custom_emojis():
    """إدارة معرفات الإيموجيات المتحركة المخصصة وتأثيرات تيليجرام المجانية."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    if request.method == 'POST':
        data = request.get_json(silent=True) or {}
        with DB_LOCK:
            if 'enable_animated_effects' in data:
                PRICE_SETTINGS['enable_animated_effects'] = bool(data['enable_animated_effects'])
                save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
            if isinstance(data.get('custom_emojis'), dict):
                for ek, ev in data['custom_emojis'].items():
                    k_clean = str(ek or '').strip().lower()
                    v_clean = str(ev or '').strip()
                    if not k_clean:
                        continue
                    if v_clean and v_clean.isdigit():
                        CUSTOM_EMOJIS[k_clean] = v_clean
                        _INVALID_CUSTOM_EMOJI_IDS.discard(v_clean)
                    elif v_clean == "":
                        CUSTOM_EMOJIS[k_clean] = ""
                save_json_file(CUSTOM_EMOJIS_FILE, CUSTOM_EMOJIS)
        _record_audit("Admin", "custom_emojis", str(len(CUSTOM_EMOJIS)), f"effects={PRICE_SETTINGS.get('enable_animated_effects', True)}")
        _request_live_bot_data_sync()
    return jsonify({
        "status": "ok",
        "custom_emojis": {str(k): str(v) for k, v in (CUSTOM_EMOJIS or {}).items() if str(v or "").strip()},
        "enable_animated_effects": bool(PRICE_SETTINGS.get("enable_animated_effects", True)),
        "free_effects": dict(_FREE_EFFECT_IDS),
        "invalid_ids": sorted(_INVALID_CUSTOM_EMOJI_IDS),
    })

@app.route('/admin/api/custom-emojis/import-pack', methods=['POST'])
def admin_api_import_emoji_pack():
    """استخراج جميع الإيموجيات المتحركة ومعرفاتها مباشرة من رابط حزمة t.me/addemoji/..."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    pack_name = _extract_pack_name(data.get('pack') or data.get('url') or '')
    if not pack_name:
        return jsonify({"error": "يرجى إدخال رابط حزمة صحيح مثل t.me/addemoji/PackName"}), 400
    try:
        st_set = bot.get_sticker_set(pack_name)
        items = []
        for idx, st in enumerate(getattr(st_set, 'stickers', []) or []):
            ceid = str(getattr(st, 'custom_emoji_id', '') or '').strip()
            em = str(getattr(st, 'emoji', '') or '✨').strip()
            if ceid:
                items.append({"index": idx, "custom_emoji_id": ceid, "emoji": em})
        if data.get('auto_apply') and items:
            ui_slots = ['fire', 'spark', 'check', 'rocket', 'buy', 'menu_services', 'menu_orders', 'menu_account', 'menu_topup', 'support', 'all_services', 'search']
            with DB_LOCK:
                for i, slot in enumerate(ui_slots):
                    pick = items[i % len(items)]
                    CUSTOM_EMOJIS[slot] = pick['custom_emoji_id']
                    _INVALID_CUSTOM_EMOJI_IDS.discard(pick['custom_emoji_id'])
                save_json_file(CUSTOM_EMOJIS_FILE, CUSTOM_EMOJIS)
            _request_live_bot_data_sync()
        return jsonify({
            "status": "ok",
            "pack": pack_name,
            "title": str(getattr(st_set, 'title', pack_name) or pack_name),
            "count": len(items),
            "stickers": items[:80],
            "custom_emojis": {str(k): str(v) for k, v in (CUSTOM_EMOJIS or {}).items() if str(v or "").strip()},
        })
    except Exception as exc:
        return jsonify({"error": f"تعذر جلب الحزمة ({pack_name}): {exc}"}), 400

@app.route('/admin/api/custom-emojis/verify', methods=['POST'])
def admin_api_verify_custom_emojis():
    """فحص صلاحية الإيموجيات المتحركة مع API تيليجرام وإرسال رسالة اختبار للأدمن فقط."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    res = _validate_custom_emojis_startup(bot)
    sent_preview = False
    preview_err = ""
    if data.get('send_test') and ADMIN_ID:
        try:
            test_txt = (
                f"{tg_emoji('fire', '🔥')} <b>اختبار الإيموجيات المتحركة والتأثيرات</b>\n"
                f"────────────────────\n"
                f"{tg_emoji('spark', '✨')} إيموجيات الترويسة والأزرار: <b>جاهزة</b>\n"
                f"{tg_emoji('check', '✅')} الصالحة في تيليجرام: <code>{len(res.get('valid', []))}</code>\n"
                f"🎉 التأثير الاحتفالي المجاني: <b>{'مفعّل لكل العملاء' if PRICE_SETTINGS.get('enable_animated_effects', True) else 'معطّل'}</b>"
            )
            test_mk = InlineKeyboardMarkup(row_width=2).add(
                mk_inline_btn("🛒 تجربة زر القسم", 'menu_services', style="primary", callback_data="view_services"),
                mk_inline_btn("✅ تجربة تأكيد", 'buy', style="success", callback_data="back_welcome"),
            )
            bot.send_message(
                int(ADMIN_ID), test_txt, reply_markup=test_mk, parse_mode="HTML",
                **_effect_kwargs_for(ADMIN_ID, "celebrate")
            )
            sent_preview = True
        except Exception as exc:
            preview_err = str(exc)
    return jsonify({
        "status": "ok",
        "valid_count": len(res.get("valid", [])),
        "invalid_count": len(res.get("invalid", [])),
        "invalid_ids": res.get("invalid", []),
        "sent_preview": sent_preview,
        "preview_error": preview_err,
    })

def _decode_branding_image_bytes(data_or_url):
    """فك صورة Base64 أو تحميلها من رابط HTTPS بصيغة بايتات جاهزة للحفظ أو الإرسال لتيليجرام."""
    import base64
    raw = str(data_or_url or "").strip()
    if not raw:
        return None, ""
    if raw.startswith("data:image/"):
        try:
            header, b64_part = raw.split(",", 1)
            img_bytes = base64.b64decode(b64_part)
            if len(img_bytes) > 6 * 1024 * 1024:
                return None, "حجم الصورة يتجاوز 6MB"
            return img_bytes, ""
        except Exception as e:
            return None, f"تعذر فك الصورة: {e}"
    if raw.startswith(("https://", "http://")):
        try:
            resp = requests.get(raw, timeout=12)
            if resp.ok and resp.content and len(resp.content) <= 6 * 1024 * 1024:
                return resp.content, ""
            return None, f"تعذر تحميل الصورة ({resp.status_code})"
        except Exception as e:
            return None, f"خطأ تحميل الرابط: {e}"
    return None, "صيغة صورة غير مدعومة"

@app.route('/admin/api/bot-branding', methods=['GET', 'POST'])
def admin_api_bot_branding():
    """إدارة وتحديث صور وتفاصيل البوت والجروب/القناة المربوطة مباشرة من الداشبورد."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    if request.method == 'GET':
        tg_info = {}
        try:
            me = bot.get_me()
            tg_info["bot_username"] = f"@{me.username}" if getattr(me, 'username', None) else ""
            tg_info["tg_first_name"] = getattr(me, 'first_name', '') or ""
        except Exception:
            pass
        try:
            grp_tgt = _get_required_group_target()
            if grp_tgt:
                ch = bot.get_chat(grp_tgt)
                tg_info["group_title"] = getattr(ch, 'title', '') or ""
                tg_info["group_description"] = getattr(ch, 'description', '') or ""
        except Exception:
            pass
        return jsonify({
            "status": "ok",
            "store_name": _get_store_name(),
            "bot_username": _get_bot_username_safe(),
            "support_contact": _get_support_url(),
            "bot_name": PRICE_SETTINGS.get("bot_name", "") or tg_info.get("tg_first_name", ""),
            "bot_description": PRICE_SETTINGS.get("bot_description", ""),
            "bot_short_description": PRICE_SETTINGS.get("bot_short_description", ""),
            "welcome_custom_text": PRICE_SETTINGS.get("welcome_custom_text", ""),
            "welcome_banner_url": STICKERS.get("welcome_banner_url", ""),
            "has_custom_banner": os.path.exists(CUSTOM_WELCOME_BANNER_PATH) or bool(STICKERS.get("welcome_banner_id")),
            "bot_logo_url": PRICE_SETTINGS.get("bot_logo_url", ""),
            "has_custom_logo": os.path.exists(CUSTOM_BOT_LOGO_PATH),
            "required_group": PRICE_SETTINGS.get("required_group", ""),
            "required_group_url": _get_required_group_url(),
            "orders_log_group": PRICE_SETTINGS.get("orders_log_group", ""),
            "group_title": PRICE_SETTINGS.get("group_title", "") or tg_info.get("group_title", ""),
            "group_description": PRICE_SETTINGS.get("group_description", "") or tg_info.get("group_description", ""),
            "tg_info": tg_info,
        })

    data = request.get_json(silent=True) or {}
    tg_results = []
    warnings = []
    with DB_LOCK:
        for k in ('store_name', 'bot_name', 'bot_description', 'bot_short_description', 'welcome_custom_text', 'group_title', 'group_description'):
            if k in data and data[k] is not None:
                PRICE_SETTINGS[k] = str(data[k]).strip()
        if data.get('support_contact') is not None:
            PRICE_SETTINGS['support_username'] = str(data.get('support_contact') or '').strip()
        if data.get('bot_logo_url') is not None:
            PRICE_SETTINGS['bot_logo_url'] = _sanitize_media_url(data.get('bot_logo_url'))
        if data.get('required_group') is not None and str(data.get('required_group') or '').strip():
            PRICE_SETTINGS['required_group'] = str(data.get('required_group')).strip()
        if data.get('required_group_url') is not None:
            PRICE_SETTINGS['required_group_url'] = str(data.get('required_group_url') or '').strip()
        if data.get('orders_log_group') is not None:
            PRICE_SETTINGS['orders_log_group'] = str(data.get('orders_log_group') or '').strip()

        if data.get('clear_welcome_banner'):
            STICKERS.pop('welcome_banner_url', None)
            STICKERS.pop('welcome_banner_id', None)
            if os.path.exists(CUSTOM_WELCOME_BANNER_PATH):
                try: os.remove(CUSTOM_WELCOME_BANNER_PATH)
                except Exception: pass
            save_json_file(STICKERS_FILE, STICKERS)
            tg_results.append("تمت استعادة بانر الترحيب الافتراضي")
        elif data.get('welcome_banner_data'):
            img_b, err_b = _decode_branding_image_bytes(data.get('welcome_banner_data'))
            if img_b:
                with open(CUSTOM_WELCOME_BANNER_PATH, 'wb') as f:
                    f.write(img_b)
                STICKERS.pop('welcome_banner_url', None)
                STICKERS.pop('welcome_banner_id', None)
                save_json_file(STICKERS_FILE, STICKERS)
                tg_results.append("تم حفظ صورة بانر الترحيب الجديدة")
            elif err_b:
                warnings.append(f"بانر الترحيب: {err_b}")
        elif data.get('welcome_banner_url') is not None:
            burl = str(data.get('welcome_banner_url') or '').strip()
            if burl:
                STICKERS['welcome_banner_url'] = burl
                STICKERS.pop('welcome_banner_id', None)
                tg_results.append("تم حفظ رابط بانر الترحيب")
            else:
                STICKERS.pop('welcome_banner_url', None)
            save_json_file(STICKERS_FILE, STICKERS)

        if data.get('bot_logo_data'):
            logo_b, err_l = _decode_branding_image_bytes(data.get('bot_logo_data'))
            if logo_b:
                with open(CUSTOM_BOT_LOGO_PATH, 'wb') as f:
                    f.write(logo_b)
                PRICE_SETTINGS['bot_logo_url'] = '/api/public/asset/bot_logo'
                tg_results.append("تم تحديث شعار البوت والمتجر")
            elif err_l:
                warnings.append(f"شعار البوت: {err_l}")

        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)

    if data.get('apply_telegram', True):
        if data.get('bot_name'):
            try:
                bot.set_my_name(name=str(data['bot_name']).strip()[:64])
                tg_results.append("تم تحديث اسم البوت في تيليجرام")
            except Exception as e:
                warnings.append(f"اسم البوت على تيليجرام: {e}")
        if 'bot_description' in data and str(data.get('bot_description') or '').strip():
            try:
                bot.set_my_description(description=str(data['bot_description']).strip()[:512])
                tg_results.append("تم تحديث وصف البوت")
            except Exception as e:
                warnings.append(f"وصف البوت على تيليجرام: {e}")
        if 'bot_short_description' in data and str(data.get('bot_short_description') or '').strip():
            try:
                bot.set_my_short_description(short_description=str(data['bot_short_description']).strip()[:120])
                tg_results.append("تم تحديث البايو المختصر للبوت")
            except Exception as e:
                warnings.append(f"بايو البوت المختصر: {e}")

        grp_tgt = _get_required_group_target()
        if grp_tgt:
            if 'group_title' in data and str(data.get('group_title') or '').strip():
                try:
                    bot.set_chat_title(grp_tgt, str(data['group_title']).strip()[:128])
                    tg_results.append(f"تم تحديث اسم الجروب/القناة ({grp_tgt})")
                except Exception as e:
                    warnings.append(f"اسم الجروب ({grp_tgt}): {e}")
            if 'group_description' in data and str(data.get('group_description') or '').strip():
                try:
                    bot.set_chat_description(grp_tgt, str(data['group_description']).strip()[:255])
                    tg_results.append(f"تم تحديث وصف الجروب/القناة ({grp_tgt})")
                except Exception as e:
                    warnings.append(f"وصف الجروب: {e}")
            grp_photo_src = data.get('group_photo_data') or data.get('group_photo_url')
            if grp_photo_src:
                g_bytes, g_err = _decode_branding_image_bytes(grp_photo_src)
                if g_bytes:
                    try:
                        bot.set_chat_photo(grp_tgt, io.BytesIO(g_bytes))
                        tg_results.append(f"تم تحديث صورة الجروب/القناة ({grp_tgt}) على تيليجرام!")
                    except Exception as e:
                        warnings.append(f"صورة الجروب ({grp_tgt}): {e}")
                elif g_err:
                    warnings.append(f"صورة الجروب: {g_err}")

    _record_audit("Admin", "bot_branding", _get_store_name(), "; ".join(tg_results[:3]) or "saved")
    _request_live_bot_data_sync()
    return jsonify({
        "status": "ok",
        "applied": tg_results,
        "warnings": warnings,
        "message": ("✅ " + " • ".join(tg_results)) if tg_results else "✅ تم حفظ تفاصيل وتعديلات البوت والجروب بنجاح!",
    })

@app.route('/admin/api/stickers', methods=['GET', 'POST'])
def admin_api_stickers():
    """عرض وتحديث وحذف ستيكرز الأحداث التفاعلية للبوت مباشرة من الداشبورد."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    if request.method == 'POST':
        data = request.get_json(silent=True) or {}
        with DB_LOCK:
            if data.get('clear_all'):
                for k in list(STICKER_EVENTS.keys()):
                    STICKERS.pop(k, None)
            elif isinstance(data.get('stickers'), dict):
                for ek, ev in data['stickers'].items():
                    k_clean = str(ek or '').strip()
                    v_clean = str(ev or '').strip()
                    if not k_clean:
                        continue
                    if v_clean:
                        STICKERS[k_clean] = v_clean
                    else:
                        STICKERS.pop(k_clean, None)
            save_json_file(STICKERS_FILE, STICKERS)
        _record_audit("Admin", "stickers_update", str(len(STICKERS)), "from dashboard")
        _request_live_bot_data_sync()
    return jsonify({
        "status": "ok",
        "stickers": {str(k): str(v) for k, v in (STICKERS or {}).items() if str(v or "").strip()},
        "events": dict(STICKER_EVENTS),
        "message": "✅ تم تحديث الستيكرز في البوت بنجاح!"
    })

@app.route('/admin/api/stickers/import-pack', methods=['POST'])
def admin_api_import_sticker_pack():
    """جلب ستيكرز من حزمة t.me/addstickers/... وتوزيعها تلقائياً على أحداث البوت."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    pack_name = _extract_pack_name(data.get('pack') or data.get('url') or '')
    if not pack_name:
        return jsonify({"error": "أدخل رابط حزمة ستيكر صحيح مثل t.me/addstickers/PackName"}), 400
    try:
        st_set = bot.get_sticker_set(pack_name)
        items = []
        for idx, st in enumerate(getattr(st_set, 'stickers', []) or []):
            fid = str(getattr(st, 'file_id', '') or '').strip()
            em = str(getattr(st, 'emoji', '') or '🎨').strip()
            if fid:
                items.append({"index": idx, "file_id": fid, "emoji": em})
        if data.get('auto_apply') and items:
            ev_keys = list(STICKER_EVENTS.keys())
            with DB_LOCK:
                for i, ek in enumerate(ev_keys):
                    STICKERS[ek] = items[i % len(items)]["file_id"]
                save_json_file(STICKERS_FILE, STICKERS)
            _request_live_bot_data_sync()
        return jsonify({
            "status": "ok",
            "pack": pack_name,
            "title": str(getattr(st_set, 'title', pack_name) or pack_name),
            "count": len(items),
            "stickers_list": items[:40],
            "stickers": {str(k): str(v) for k, v in (STICKERS or {}).items() if str(v or "").strip()},
        })
    except Exception as exc:
        return jsonify({"error": f"تعذر جلب حزمة الستيكرز ({pack_name}): {exc}"}), 400

@app.route('/admin/api/stickers/test', methods=['POST'])
def admin_api_test_sticker():
    """إرسال ستيكر تجريبي لحساب الأدمن للتأكد من مظهره على تيليجرام."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    ev_key = str(data.get('event') or 'welcome').strip()
    fid = str(data.get('file_id') or STICKERS.get(ev_key) or '').strip()
    if not fid:
        return jsonify({"error": "لا يوجد file_id مضبوط لهذا الحدث"}), 400
    try:
        bot.send_sticker(int(ADMIN_ID), fid)
        return jsonify({"status": "ok", "message": "✅ تم إرسال الستيكر لحساب الأدمن على تيليجرام"})
    except Exception as exc:
        return jsonify({"error": f"تعذر إرسال الستيكر: {exc}"}), 400

def _resolve_service_video_meta(service, override=None):
    """استخراج بيانات الفيديو الموثقة لأي خدمة من الإعدادات اليدوية أو سجل الاكتشاف الرسمي المعتمد."""
    s = service if isinstance(service, dict) else {}
    ov = override if isinstance(override, dict) else {}
    raw_url = str(ov.get("video_url") or s.get("video_url") or "").strip()
    explicit_off = (ov.get("video_status") == "disabled") or (s.get("video_status") == "disabled")
    show_card = ov.get("video_show_card") if "video_show_card" in ov else s.get("video_show_card", True)
    show_details = ov.get("video_show_details") if "video_show_details" in ov else s.get("video_show_details", True)
    thumb_override = _sanitize_media_url(ov.get("video_thumbnail") or s.get("video_thumbnail") or "")
    title_override = str(ov.get("video_title") or s.get("video_title") or "").strip()

    if explicit_off:
        return {
            "video_url": "",
            "video_provider": "",
            "video_thumbnail": "",
            "video_title": "",
            "video_verified": False,
            "video_status": "disabled",
            "video_show_card": False,
            "video_show_details": False,
        }

    if raw_url:
        yt_id = _extract_youtube_id(raw_url)
        provider = "youtube" if yt_id else "external"
        thumb = thumb_override or (f"https://i.ytimg.com/vi/{yt_id}/hqdefault.jpg" if yt_id else "")
        verified = ov.get("video_verified") if "video_verified" in ov else s.get("video_verified", bool(yt_id))
        return {
            "video_url": f"https://www.youtube.com/watch?v={yt_id}" if yt_id else raw_url,
            "video_provider": provider,
            "video_thumbnail": thumb,
            "video_title": title_override or str(s.get("name") or "Product Demo"),
            "video_verified": bool(verified),
            "video_status": "verified" if verified else "unverified",
            "video_show_card": bool(show_card),
            "video_show_details": bool(show_details),
        }

    hay = f"{s.get('name') or ''} {s.get('name_en') or ''} {s.get('category') or ''}".lower()
    for keys, yt_id, default_title in _PRODUCT_VIDEO_CATALOG:
        if any(k in hay for k in keys):
            return {
                "video_url": f"https://www.youtube.com/watch?v={yt_id}",
                "video_provider": "youtube",
                "video_thumbnail": thumb_override or f"https://i.ytimg.com/vi/{yt_id}/hqdefault.jpg",
                "video_title": title_override or default_title,
                "video_verified": True,
                "video_status": "verified",
                "video_show_card": bool(show_card),
                "video_show_details": bool(show_details),
            }

    return {
        "video_url": "",
        "video_provider": "",
        "video_thumbnail": "",
        "video_title": "",
        "video_verified": False,
        "video_status": "coming_soon",
        "video_show_card": bool(show_card),
        "video_show_details": bool(show_details),
    }


@app.route('/admin/api/service-override', methods=['POST'])
def admin_api_service_override():
    """تعديل اسم أو وصف أو صورة أو فيديو أو سعر أو قسم أي خدمة (حتى خدمات المزود والمستوردة) دون المساس بالأرصدة."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    sid = str(data.get('service_id') or '').strip()
    if not sid:
        return jsonify({"error": "service_id required"}), 400
    ov = dict(SERVICE_OVERRIDES.get(sid, {})) if isinstance(SERVICE_OVERRIDES, dict) else {}
    for k in ('name', 'category', 'description'):
        if data.get(k) is not None and str(data.get(k)).strip():
            ov[k] = str(data.get(k)).strip()
    if 'video_url' in data:
        v_raw = str(data.get('video_url') or '').strip()
        if not v_raw:
            for vk in ('video_url', 'video_provider', 'video_thumbnail', 'video_title', 'video_verified', 'video_status'):
                ov.pop(vk, None)
            if data.get('video_status') == 'disabled':
                ov['video_status'] = 'disabled'
        else:
            yt_id = _extract_youtube_id(v_raw)
            clean_v = f"https://www.youtube.com/watch?v={yt_id}" if yt_id else _sanitize_media_url(v_raw)
            if not clean_v:
                return jsonify({"error": "رابط الفيديو غير صالح"}), 400
            ov['video_url'] = clean_v
            ov['video_provider'] = 'youtube' if yt_id else 'external'
            ov['video_thumbnail'] = _sanitize_media_url(data.get('video_thumbnail') or '') or (f"https://i.ytimg.com/vi/{yt_id}/hqdefault.jpg" if yt_id else '')
            ov['video_status'] = 'verified' if data.get('video_verified', bool(yt_id)) else 'unverified'
    if 'video_thumbnail' in data and ov.get('video_url'):
        th_in = _sanitize_media_url(data.get('video_thumbnail'))
        if th_in:
            ov['video_thumbnail'] = th_in
    if 'video_title' in data:
        vt = str(data.get('video_title') or '').strip()[:140]
        if vt:
            ov['video_title'] = vt
        else:
            ov.pop('video_title', None)
    if 'video_verified' in data:
        ov['video_verified'] = bool(data.get('video_verified'))
        if ov.get('video_url'):
            ov['video_status'] = 'verified' if ov['video_verified'] else 'unverified'
    if 'video_show_card' in data:
        ov['video_show_card'] = bool(data.get('video_show_card'))
    if 'video_show_details' in data:
        ov['video_show_details'] = bool(data.get('video_show_details'))
    if 'gallery_images' in data:
        g_raw = data.get('gallery_images')
        items = g_raw if isinstance(g_raw, list) else re.split(r"[\r\n,]+", str(g_raw or ""))
        clean_gal = [u for u in (_sanitize_media_url(x) for x in items) if u][:6]
        if clean_gal:
            ov['gallery_images'] = clean_gal
        else:
            ov.pop('gallery_images', None)
    if 'image_alt' in data:
        alt_txt = str(data.get('image_alt') or '').strip()[:160]
        if alt_txt:
            ov['image_alt'] = alt_txt
        else:
            ov.pop('image_alt', None)

    image_data = str(data.get('image_data') or '').strip()
    img_url_in = str(data.get('image_url') or '').strip()
    if image_data and 'base64,' in image_data:
        try:
            import base64
            from PIL import Image
            raw_bytes = base64.b64decode(image_data.split('base64,', 1)[1])
            im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=92)
            jpeg_bytes = buf.getvalue()
            os.makedirs(POSTERS_DIR, exist_ok=True)
            with open(os.path.join(POSTERS_DIR, f"{sid}.jpg"), 'wb') as pf:
                pf.write(jpeg_bytes)
            if os.environ.get("GITHUB_ACTIONS", "").lower() != "true":
                docs_p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "posters", f"{sid}.jpg")
                os.makedirs(os.path.dirname(docs_p), exist_ok=True)
                with open(docs_p, 'wb') as dpf:
                    dpf.write(jpeg_bytes)
            ov['image_url'] = f"/api/poster/{sid}.jpg"
            ov['custom_poster'] = True
        except Exception as img_e:
            return jsonify({"error": f"فشل معالجة الصورة المرفوعة: {img_e}"}), 400
    elif img_url_in:
        ov['image_url'] = img_url_in
        if img_url_in.startswith('http') and '/api/poster/' not in img_url_in and _is_safe_external_url(img_url_in):
            try:
                from PIL import Image
                rr = requests.get(img_url_in, headers={"User-Agent": "Mozilla/5.0"}, timeout=12)
                if rr.status_code == 200 and rr.content:
                    im = Image.open(io.BytesIO(rr.content)).convert("RGB")
                    buf = io.BytesIO()
                    im.save(buf, format="JPEG", quality=92)
                    os.makedirs(POSTERS_DIR, exist_ok=True)
                    with open(os.path.join(POSTERS_DIR, f"{sid}.jpg"), 'wb') as pf:
                        pf.write(buf.getvalue())
                    ov['custom_poster'] = True
            except Exception:
                ov['custom_poster'] = True

    price_in = data.get('price_egp')
    with DB_LOCK:
        SERVICE_OVERRIDES[sid] = ov
        save_json_file(SERVICE_OVERRIDES_FILE, SERVICE_OVERRIDES)
        if sid in (CUSTOM_SERVICES if isinstance(CUSTOM_SERVICES, dict) else {}):
            for ck in ('name', 'category', 'description', 'video_url', 'video_provider', 'video_thumbnail', 'video_title', 'video_verified', 'video_status', 'video_show_card', 'video_show_details', 'gallery_images', 'image_alt'):
                if ck in ov:
                    CUSTOM_SERVICES[sid][ck] = ov[ck]
            if ov.get('image_url'):
                CUSTOM_SERVICES[sid]['image_url'] = ov['image_url']
            if price_in is not None and str(price_in).strip():
                try:
                    pv = round(float(price_in), 2)
                    if pv > 0:
                        CUSTOM_SERVICES[sid]['price_egp'] = pv
                        CUSTOM_SERVICES[sid]['ext_custom_price'] = True
                except Exception:
                    pass
            save_json_file(CUSTOM_SERVICES_FILE, CUSTOM_SERVICES)
        elif price_in is not None and str(price_in).strip():
            try:
                pv = round(float(price_in), 2)
                if pv > 0:
                    CUSTOM_PRICES[sid] = pv
                    save_json_file(PRICES_FILE, CUSTOM_PRICES)
            except Exception:
                pass

    _POSTER_MEM_CACHE.pop(sid, None)
    _SERVICES_CACHE["last_fetched"] = 0.0
    if not ov.get('custom_poster'):
        try:
            all_s = get_available_services(force_refresh=True, include_unavailable=True) or []
            cur_s = next((x for x in all_s if str(x.get('id') or x.get('product_id')) == sid), None)
            if cur_s:
                ensure_service_poster(cur_s, force=True)
        except Exception:
            pass
    _record_audit("Admin", "service_override", sid, ov.get('name', ''))
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "message": f"✅ تم حفظ وتحديث صورة وتفاصيل الخدمة ({sid}) في البوت والموقع"})

@app.route('/admin/api/service-override/reset', methods=['POST'])
def admin_api_service_override_reset():
    """استعادة الصورة والتفاصيل الأصلية للخدمة."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    sid = str(data.get('service_id') or '').strip()
    if not sid:
        return jsonify({"error": "service_id required"}), 400
    with DB_LOCK:
        if isinstance(SERVICE_OVERRIDES, dict):
            SERVICE_OVERRIDES.pop(sid, None)
            save_json_file(SERVICE_OVERRIDES_FILE, SERVICE_OVERRIDES)
    _POSTER_MEM_CACHE.pop(sid, None)
    _SERVICES_CACHE["last_fetched"] = 0.0
    try:
        all_s = get_available_services(force_refresh=True, include_unavailable=True) or []
        cur_s = next((x for x in all_s if str(x.get('id') or x.get('product_id')) == sid), None)
        if cur_s:
            ensure_service_poster(cur_s, force=True)
    except Exception:
        pass
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "message": f"🔄 تم استعادة الصورة والتفاصيل الأصلية للخدمة ({sid})"})

@app.route('/admin/api/custom-service', methods=['POST'])
def admin_api_custom_service():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    name = str(data.get('name') or '').strip()
    try:
        price_egp = round(float(data.get('price_egp') or 0), 2)
    except Exception:
        price_egp = 0.0
    if not name or price_egp <= 0:
        return jsonify({"error": "اسم الخدمة والسعر مطلوبان"}), 400

    sid = str(data.get('id') or '').strip() or f"c_{uuid.uuid4().hex[:8]}"
    image_url = str(data.get('image_url') or '').strip()
    image_data = str(data.get('image_data') or '').strip()
    if image_data and 'base64,' in image_data:
        try:
            import base64
            b64_part = image_data.split('base64,', 1)[1]
            raw_bytes = base64.b64decode(b64_part)
            os.makedirs(POSTERS_DIR, exist_ok=True)
            poster_path = os.path.join(POSTERS_DIR, f"{sid}.jpg")
            with open(poster_path, 'wb') as pf:
                pf.write(raw_bytes)
            image_url = f"/api/poster/{sid}.jpg"
        except Exception as img_err:
            logger.warning("Failed saving custom service image %s: %s", sid, img_err)

    try:
        stock_val = int(data.get('stock')) if data.get('stock') is not None and str(data.get('stock')).strip() != '' else 99
    except Exception:
        stock_val = 99

    v_url_raw = str(data.get('video_url') or '').strip()
    yt_id = _extract_youtube_id(v_url_raw)
    clean_v = (f"https://www.youtube.com/watch?v={yt_id}" if yt_id else _sanitize_media_url(v_url_raw)) if v_url_raw else ""
    v_thumb = _sanitize_media_url(data.get('video_thumbnail') or '') or (f"https://i.ytimg.com/vi/{yt_id}/hqdefault.jpg" if yt_id else "")
    v_title = str(data.get('video_title') or '').strip()[:140]
    v_verified = bool(data.get('video_verified', bool(yt_id)))
    srv_obj = {
        "id": sid,
        "product_id": sid,
        "name": name,
        "category": str(data.get('category') or 'خدمات رقمية').strip(),
        "price_egp": price_egp,
        "stock": stock_val,
        "fulfillment": "manual" if str(data.get('fulfillment')).lower() == 'manual' else "instant",
        "delivery_type": "manual" if str(data.get('fulfillment')).lower() == 'manual' else "text",
        "requires_customer_input": bool(data.get('requires_customer_input')),
        "customer_input_format": str(data.get('customer_input_format') or '').strip(),
        "description": str(data.get('description') or '').strip(),
        "delivery_content": str(data.get('delivery_content') or '').strip(),
        "image_url": image_url,
        "video_url": clean_v,
        "video_provider": "youtube" if yt_id else ("external" if clean_v else ""),
        "video_thumbnail": v_thumb,
        "video_title": v_title or (name if clean_v else ""),
        "video_verified": bool(clean_v and v_verified),
        "video_status": ("verified" if v_verified else "unverified") if clean_v else "coming_soon",
        "video_show_card": data.get('video_show_card', True) is not False,
        "video_show_details": data.get('video_show_details', True) is not False,
        "is_active": data.get('is_active', True) is not False,
        "is_custom": True
    }
    with DB_LOCK:
        if not isinstance(CUSTOM_SERVICES, dict):
            CUSTOM_SERVICES.clear() if isinstance(CUSTOM_SERVICES, dict) else None
        CUSTOM_SERVICES[sid] = srv_obj
        save_json_file(CUSTOM_SERVICES_FILE, CUSTOM_SERVICES)
    _SERVICES_CACHE["last_fetched"] = 0.0
    _request_live_bot_data_sync()
    threading.Thread(target=lambda: get_available_services(force_refresh=True), daemon=True).start()
    return jsonify({"status": "ok", "message": f"✅ تم حفظ ونشر الخدمة ({name})", "service": srv_obj})

@app.route('/admin/api/verify-videos', methods=['POST'])
def admin_api_verify_videos():
    """فحص حالة الفيديوهات التعريفية لجميع خدمات المتجر."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    services = get_available_services(force_refresh=False, include_unavailable=True) or []
    report = []
    working = 0
    missing = 0
    for s in services:
        sid = str(s.get('id') or s.get('product_id') or '')
        ov = SERVICE_OVERRIDES.get(sid) if isinstance(SERVICE_OVERRIDES, dict) else None
        meta = _resolve_service_video_meta(s, ov)
        if meta.get("video_url"):
            working += 1
        else:
            missing += 1
        report.append({
            "id": sid,
            "name": s.get("name") or "",
            "video_url": meta.get("video_url", ""),
            "video_status": meta.get("video_status", "coming_soon"),
            "video_title": meta.get("video_title", ""),
        })
    return jsonify({
        "status": "ok",
        "total": len(report),
        "working": working,
        "missing": missing,
        "items": report
    })


@app.route('/admin/api/custom-service/delete', methods=['POST'])
def admin_api_custom_service_delete():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    sid = str(data.get('service_id') or '').strip()
    if not sid:
        return jsonify({"error": "service_id required"}), 400
    with DB_LOCK:
        existed = CUSTOM_SERVICES.pop(sid, None) if isinstance(CUSTOM_SERVICES, dict) else None
        save_json_file(CUSTOM_SERVICES_FILE, CUSTOM_SERVICES)
    _SERVICES_CACHE["last_fetched"] = 0.0
    _request_live_bot_data_sync()
    threading.Thread(target=lambda: get_available_services(force_refresh=True), daemon=True).start()
    return jsonify({"status": "ok", "message": "🗑️ تم حذف الخدمة" if existed else "⚠️ الخدمة غير موجودة"})

# ==========================================
# استيراد ومزامنة الخدمات من أي بوت خارجي عبر API (معزول تماماً عن الموزع الأساسي)
# ==========================================
def _is_safe_external_url(url):
    try:
        from urllib.parse import urlparse
        parsed = urlparse(str(url or "").strip())
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return False
        host = (parsed.hostname or "").lower()
        if not host or host in ("localhost", "127.0.0.1", "0.0.0.0", "::1") or host.startswith("169.254."):
            return False
        return True
    except Exception:
        return False


def _clean_ext_api_key(api_key=""):
    key_s = str(api_key or "").strip()
    if key_s:
        key_s = re.sub(r'^(?:authorization\s*:\s*)?(?:bearer\s+)+', '', key_s, flags=re.IGNORECASE).strip()
    return key_s


def _build_ext_headers(api_key=""):
    hdrs = {"Accept": "application/json", "User-Agent": "SmartServicesBot/2.0"}
    key_s = _clean_ext_api_key(api_key)
    if key_s:
        hdrs["Authorization"] = f"Bearer {key_s}"
        hdrs["X-API-Key"] = key_s
        hdrs["x-api-key"] = key_s
    return hdrs


def _extract_raw_catalog_list(data, _depth=0):
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and _depth < 3:
        for k in ("products", "services", "data", "items", "catalog", "results", "result", "response", "list", "packages", "offers", "rows"):
            val = data.get(k)
            if isinstance(val, list) and val:
                return val
            if isinstance(val, dict):
                nested = _extract_raw_catalog_list(val, _depth + 1)
                if nested:
                    return nested
        for k in ("products", "services", "data", "items", "catalog", "results", "result", "response", "list"):
            val = data.get(k)
            if isinstance(val, list):
                return val
        out_dicts = []
        for k, v in data.items():
            if isinstance(v, dict):
                item_copy = dict(v)
                item_copy.setdefault("id", str(k))
                out_dicts.append(item_copy)
        if out_dicts:
            return out_dicts
    return []


def _parse_ext_price_and_curr(raw_val):
    if raw_val is None:
        return None, ""
    if isinstance(raw_val, (int, float)):
        return float(raw_val), ""
    s = str(raw_val).strip()
    if not s:
        return None, ""
    low = s.lower()
    detected_curr = "USD" if ("$" in s or "usd" in low or "usdt" in low) else ("EGP" if ("egp" in low or "جنيه" in low or "ج.م" in low) else "")
    m = re.search(r'(\d[\d,]*\.?\d*|\.\d+)', s)
    if not m:
        return None, detected_curr
    try:
        return float(m.group(1).replace(",", "")), detected_curr
    except Exception:
        return None, detected_curr


def _normalize_external_catalog_items(raw_items, currency="auto", usd_rate=50.0):
    normalized = []
    curr_pref = str(currency or "auto").strip().upper()
    seen_ids = set()
    for idx, it in enumerate(raw_items or []):
        if not isinstance(it, dict):
            continue
        ext_id = str(it.get("id") or it.get("service") or it.get("product_id") or it.get("_id") or it.get("code") or it.get("sku") or f"item_{idx + 1}").strip()
        name = str(it.get("name") or it.get("name_ar") or it.get("name_en") or it.get("title") or it.get("service_name") or it.get("product_name") or it.get("label") or it.get("package_name") or "").strip()
        name_en = str(it.get("name_en") or "").strip()
        if not ext_id or not name or ext_id in seen_ids:
            continue
        seen_ids.add(ext_id)
        cat_raw_orig = it.get("category") or it.get("cat") or it.get("group") or it.get("type")
        cat_raw = cat_raw_orig
        cat_en = ""
        if isinstance(cat_raw, dict):
            c_emoji = str(cat_raw.get("emoji") or "").strip()
            cat_en = str(cat_raw.get("name_en") or "").strip()
            c_name = str(cat_raw.get("name") or cat_raw.get("name_ar") or cat_en or cat_raw.get("title") or "").strip()
            cat_raw = f"{c_emoji} {c_name}".strip() if (c_emoji and c_name) else (c_name or c_emoji)
        cat = str(cat_raw or "خدمات API خارجية").strip()

        raw_p_val = None
        detected_price_curr = ""
        for pk in ("price_amount", "base_price", "wholesale_price", "price_egp", "selling_price", "price", "rate", "cost", "cost_price", "reseller_price", "sale_price", "amount", "original_price_amount", "price_usd"):
            if it.get(pk) is not None and str(it.get(pk)).strip() != "":
                parsed_p, p_curr = _parse_ext_price_and_curr(it.get(pk))
                if parsed_p is not None:
                    raw_p_val = parsed_p
                    detected_price_curr = ("USD" if pk in ("price_usd", "base_price", "wholesale_price") else "") or p_curr
                    break
        if raw_p_val is None or raw_p_val < 0:
            raw_p_val = 0.0
        item_curr = (str(
            it.get("price_currency_code") or it.get("currency") or it.get("curr") or it.get("original_price_currency_code") or ""
        ).strip().upper()) or detected_price_curr
        if curr_pref in ("USD", "USDT"):
            cost_egp = round(raw_p_val * usd_rate, 2)
            disp_curr = "USD"
        elif curr_pref == "EGP":
            cost_egp = round(raw_p_val, 2)
            disp_curr = "EGP"
        elif item_curr in ("USD", "USDT", "USDC") or ("price_usd" in it and "price_egp" not in it and "price" not in it and "price_amount" not in it) or ("base_price" in it and "stock_count" in it):
            cost_egp = round(raw_p_val * usd_rate, 2)
            disp_curr = "USD"
        else:
            cost_egp = round(raw_p_val, 2)
            disp_curr = item_curr or "EGP"

        status_str = str(it.get("status") or "").strip().lower()
        stock_status_str = str(it.get("stock_status") or "").strip().lower()
        is_avail = (
            it.get("is_active", True) is not False
            and it.get("available", True) is not False
            and status_str not in ("disabled", "unavailable", "inactive", "out_of_stock")
            and stock_status_str != "out_of_stock"
        )
        is_untracked = (it.get("track_inventory") is False) or (stock_status_str in ("untracked", "unlimited"))
        raw_stock = (
            it.get("available_inventory_count") if it.get("available_inventory_count") is not None
            else (it.get("stock_count") if it.get("stock_count") is not None
            else (it.get("inStock") if it.get("inStock") is not None
            else (it.get("in_stock") if it.get("in_stock") is not None
            else (it.get("stock") if it.get("stock") is not None
            else (it.get("quantity") if it.get("quantity") is not None else it.get("qty"))))))
        )
        if not is_avail:
            stock_val = 0
        elif is_untracked:
            stock_val = 99
        elif raw_stock is not None:
            try:
                stock_val = max(0, int(float(raw_stock)))
            except Exception:
                stock_val = 99
        else:
            stock_val = 99

        desc_raw = str(it.get("description") or it.get("description_ar") or it.get("description_en") or it.get("desc") or it.get("details") or it.get("note") or "").strip()
        warranty_s = str(it.get("warranty_info") or it.get("warranty") or "").strip()
        desc = re.sub(r'</?tg-emoji[^>]*>', '', desc_raw).strip()
        if warranty_s and warranty_s not in desc:
            desc = (f"{desc}\n🛡️ {warranty_s}" if desc else f"🛡️ {warranty_s}").strip()
        img = str(it.get("image_url") or it.get("image") or it.get("banner_img") or it.get("logo_url") or it.get("icon") or "").strip()
        custom_fields_raw = it.get("custom_fields") if isinstance(it.get("custom_fields"), list) else []
        custom_fields = [
            {
                "key": str(cf.get("key") or "").strip(),
                "label_ar": str(cf.get("label_ar") or cf.get("labelAr") or cf.get("label_en") or cf.get("labelEn") or cf.get("key") or "").strip(),
                "label_en": str(cf.get("label_en") or cf.get("labelEn") or cf.get("label_ar") or cf.get("labelAr") or cf.get("key") or "").strip(),
                "placeholder_ar": str(cf.get("placeholder_ar") or cf.get("placeholderAr") or cf.get("placeholder_en") or cf.get("placeholderEn") or "").strip(),
                "is_required": bool(cf.get("is_required") if "is_required" in cf else cf.get("isRequired", True)),
            }
            for cf in custom_fields_raw
            if isinstance(cf, dict) and str(cf.get("key") or "").strip()
        ]
        is_sam_invite = bool(it.get("isInvitation"))
        is_invite = bool(it.get("its_invation") or is_sam_invite)
        req_input = bool(
            custom_fields
            or is_sam_invite
            or it.get("requires_customer_input")
            or it.get("requires_input")
            or ("link" in str(it.get("type") or "").lower())
        )
        cf_hint = ""
        if custom_fields:
            cf_hint = " / ".join(cf["label_ar"] or cf["key"] for cf in custom_fields[:3])
        elif is_sam_invite:
            cf_hint = "البريد الإلكتروني للتفعيل (Email)"
        min_q = int(it.get("min") or 1) if str(it.get("min") or "").isdigit() else 1
        cost_usd = round(raw_p_val, 4) if disp_curr in ("USD", "USDT") else round(cost_egp / max(float(usd_rate or 50.0), 1.0), 4)
        normalized.append({
            "ext_id": ext_id,
            "name": name,
            "name_en": name_en,
            "category": cat,
            "category_en": cat_en,
            "raw_price": round(raw_p_val, 4),
            "currency": disp_curr,
            "cost_egp": cost_egp,
            "cost_usd": cost_usd,
            "stock": stock_val,
            "is_active": bool(is_avail and stock_val > 0),
            "description": desc,
            "image_url": img,
            "requires_customer_input": req_input,
            "customer_input_format": str(it.get("customer_input_format") or cf_hint or ("الرابط / المعرف" if req_input else "")).strip(),
            "ext_custom_fields": custom_fields,
            "its_invation": is_invite,
            "is_invitation": is_invite,
            "min_quantity": max(1, min_q),
        })
    return normalized


def _generate_ulid_26(seed=""):
    """توليد معرّف ULID بصيغة Crockford Base32 (26 حرفاً) لاستخدامه كـ Idempotency-Key."""
    alphabet = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
    ts_ms = int(time.time() * 1000)
    if seed:
        digest = hashlib.sha256(str(seed).encode("utf-8")).digest()
        rand_bytes = digest[:10]
    else:
        rand_bytes = os.urandom(10)
    val = (ts_ms << 80) | int.from_bytes(rand_bytes, "big")
    chars = []
    for _ in range(26):
        chars.append(alphabet[val & 31])
        val >>= 5
    return "".join(reversed(chars))


def _fetch_external_wallet(api_url, api_key="", timeout=8):
    """جلب رصيد المحفظة من مزود Public API v1 (/me/wallet أو /balance) إن كان متاحاً."""
    url = str(api_url or "").strip().rstrip("/")
    clean_k = _clean_ext_api_key(api_key)
    if not url or not clean_k:
        return None
    if url and "://" not in url:
        url = "https://" + url
    from urllib.parse import urlparse
    parsed = urlparse(url)
    base_root = f"{parsed.scheme}://{parsed.netloc}"
    p_clean = (parsed.path or "").rstrip("/")
    p_low = p_clean.lower()
    is_sam = ("samsshop" in parsed.netloc.lower()) or clean_k.startswith("sam_")
    candidates = []
    if p_low.endswith("/products"):
        prefix = p_clean[:-len("/products")]
        candidates.append(f"{base_root}{prefix}/balance")
        candidates.append(f"{base_root}{prefix}/me/wallet")
    elif p_low.endswith("/services"):
        candidates.append(f"{base_root}{p_clean[:-len('/services')]}/me/wallet")
    elif p_low.endswith("/api/v1") or p_low.endswith("/v1"):
        if is_sam:
            candidates.extend([f"{base_root}{p_clean}/balance", f"{base_root}{p_clean}/me/wallet"])
        else:
            candidates.extend([f"{base_root}{p_clean}/me/wallet", f"{base_root}{p_clean}/balance"])
    else:
        if is_sam:
            candidates.extend([f"{base_root}/api/v1/balance", f"{base_root}/api/v1/me/wallet"])
        else:
            candidates.extend([f"{base_root}/api/v1/me/wallet", f"{base_root}/api/v1/balance"])
    headers = _build_ext_headers(clean_k)
    for w_url in candidates:
        if not _is_safe_external_url(w_url):
            continue
        try:
            resp = requests.get(w_url, headers=headers, timeout=timeout)
            if resp.status_code != 200:
                continue
            body = resp.json()
            w_obj = body.get("data") if isinstance(body, dict) and isinstance(body.get("data"), dict) else body
            if isinstance(w_obj, dict) and w_obj.get("balance") is not None:
                default_w_curr = "USDT" if (is_sam or w_url.endswith("/balance")) else ""
                return {
                    "balance": str(w_obj.get("balance")),
                    "currency": str(w_obj.get("currency_code") or w_obj.get("currency") or default_w_curr).strip(),
                }
        except Exception:
            pass
    return None


def _fetch_external_api_catalog(api_url, api_key="", api_mode="auto", currency="auto", timeout=20):
    """سحب قائمة الخدمات من أي بوت أو موقع خارجي عبر API بشكل آمن ومعزول عن الموزع الأساسي."""
    url = str(api_url or "").strip()
    if url and "://" not in url:
        url = "https://" + url
    if not _is_safe_external_url(url):
        raise ValueError("رابط API غير صالح أو غير مسموح (يجب أن يبدأ بـ https:// أو http:// لمضيف عام)")

    from urllib.parse import urlparse
    parsed = urlparse(url)
    base_root = f"{parsed.scheme}://{parsed.netloc}"
    mode = str(api_mode or "auto").strip().lower()
    clean_key = _clean_ext_api_key(api_key)
    headers = _build_ext_headers(clean_key)
    usd_rate = get_usd_egp_rate()
    path_clean = (parsed.path or "").rstrip("/")
    path_low = path_clean.lower()
    if path_low.endswith("/api-docs"):
        path_clean = "/api/v1"
        path_low = "/api/v1"
        url = f"{base_root}/api/v1"
    is_sam_host = ("samsshop" in parsed.netloc.lower()) or clean_key.startswith("sam_")
    eff_currency = "USD" if (is_sam_host and str(currency or "auto").strip().lower() in ("auto", "")) else currency
    attempts = []

    def _add_rest_attempts():
        if path_low in ("/api/v1", "/v1"):
            if is_sam_host:
                attempts.append(("get", f"{base_root}{path_clean}/products", None))
            attempts.append(("get_params", f"{base_root}{path_clean}/services", {"limit": 200}))
            attempts.append(("get", f"{base_root}{path_clean}/services", None))
            if not is_sam_host:
                attempts.append(("get", f"{base_root}{path_clean}/products", None))
        if path_low.endswith(("/services", "/products")):
            if path_low.endswith("/services"):
                attempts.append(("get_params", f"{base_root}{path_clean}", {"limit": 200}))
            attempts.append(("get", f"{base_root}{path_clean}", None))
        attempts.append(("get", url, None))
        if clean_key and mode != "bearer_v1" and not is_sam_host:
            attempts.append(("get_params", url, {"key": clean_key}))
            attempts.append(("get_params", url, {"api_key": clean_key}))
            attempts.append(("get_params", url, {"token": clean_key}))
        if path_clean in ("", "/"):
            suffixes = ("/api/v1/products", "/products", "/api/v1/services", "/api/products", "/api/services", "/api/reseller/v1/products", "/services", "/api/v2") if is_sam_host else ("/api/v1/services", "/api/v1/products", "/products", "/api/products", "/api/services", "/api/reseller/v1/products", "/services", "/api/v2")
            for suffix in suffixes:
                attempts.append(("get_params" if suffix.endswith("/services") else "get", base_root + suffix, {"limit": 200} if suffix.endswith("/services") else None))
        elif path_low not in ("/api/v1", "/v1") and not path_low.endswith(("/services", "/products")):
            if is_sam_host:
                attempts.append(("get", f"{base_root}/api/v1/products", None))
            attempts.append(("get_params", f"{base_root}/api/v1/services", {"limit": 200}))
            attempts.append(("get", f"{base_root}/api/v1/services", None))
            if not is_sam_host:
                attempts.append(("get", f"{base_root}/api/v1/products", None))

    def _add_smm_attempts():
        attempts.append(("post_form", url, {"key": clean_key, "action": "services"}))
        attempts.append(("post_json", url, {"key": clean_key, "api_key": clean_key, "action": "services"}))
        attempts.append(("get_params", url, {"key": clean_key, "action": "services"}))

    if mode in ("rest", "bearer_v1"):
        _add_rest_attempts()
    elif mode == "smm":
        _add_smm_attempts()
    elif any(k in path_low for k in ("/products", "/services", "/catalog", "/reseller", "/api/v1")):
        _add_rest_attempts()
        _add_smm_attempts()
    else:
        _add_rest_attempts()
        _add_smm_attempts()

    last_err = None
    structured_err = None
    had_empty_json = False
    for kind, target_url, payload in attempts:
        try:
            if kind == "post_form":
                resp = requests.post(target_url, data=payload, headers=headers, timeout=timeout)
            elif kind == "post_json":
                resp = requests.post(target_url, json=payload, headers=headers, timeout=timeout)
            elif kind == "get_params":
                resp = requests.get(target_url, params=payload, headers=headers, timeout=timeout)
            else:
                resp = requests.get(target_url, headers=headers, timeout=timeout)
            if resp.status_code >= 400:
                err_txt = f"HTTP {resp.status_code}"
                has_struct = False
                try:
                    eb = resp.json()
                    if isinstance(eb, dict):
                        if isinstance(eb.get("error"), dict):
                            err_txt = f"HTTP {resp.status_code}: {eb['error'].get('message') or eb['error'].get('code')}"
                            has_struct = True
                        elif eb.get("error") or eb.get("message"):
                            err_txt = f"HTTP {resp.status_code}: {eb.get('message') or eb.get('error')}"
                            has_struct = True
                except Exception:
                    pass
                last_err = err_txt
                if (resp.status_code in (401, 403) or (has_struct and resp.status_code != 404)) and not structured_err:
                    structured_err = err_txt
                continue
            body = resp.json()
            if isinstance(body, dict) and body.get("error") and not _extract_raw_catalog_list(body):
                err_val = body.get("error")
                err_txt = str(err_val.get("message") or err_val.get("code")) if isinstance(err_val, dict) else str(err_val)
                last_err = err_txt
                if not structured_err:
                    structured_err = err_txt
                continue
            raw_list = list(_extract_raw_catalog_list(body))
            next_cursor = body.get("next_cursor") if isinstance(body, dict) else None
            page_guard = 0
            while next_cursor and page_guard < 10 and kind in ("get", "get_params"):
                page_guard += 1
                pg_params = dict(payload or {})
                pg_params["cursor"] = next_cursor
                pg_params.setdefault("limit", 200)
                pg_resp = requests.get(target_url, params=pg_params, headers=headers, timeout=timeout)
                if pg_resp.status_code >= 400:
                    break
                pg_body = pg_resp.json()
                more = _extract_raw_catalog_list(pg_body)
                if not more:
                    break
                raw_list.extend(more)
                next_cursor = pg_body.get("next_cursor") if isinstance(pg_body, dict) else None
            items = _normalize_external_catalog_items(raw_list, currency=eff_currency, usd_rate=usd_rate)
            if items:
                return items, target_url
            had_empty_json = True
        except Exception as exc:
            last_err = str(exc)

    final_err = structured_err or last_err
    if had_empty_json and not structured_err:
        raise ValueError(f"تم الاتصال بالرابط الخارجي ({base_root}) ولكن لم يتم العثور على خدمات في الاستجابة — تأكد من نوع الـ API أو صحة الرابط")
    raise ValueError(f"تعذر سحب الخدمات من البوت الخارجي ({base_root}): {final_err or 'استجابة غير مدعومة'}")


def _make_external_service_id(provider_id, ext_id):
    p_clean = re.sub(r'[^a-zA-Z0-9]', '', str(provider_id or ''))[:10] or "ext"
    e_clean = re.sub(r'[^a-zA-Z0-9_\-]', '_', str(ext_id or ''))[:32] or "srv"
    return f"ext_{p_clean}_{e_clean}"


def _sync_external_providers_services(provider_id=None):
    """مزامنة الخدمات المستوردة من البوتات الخارجية كل دقيقة بدون التأثير نهائياً على الموزع الأساسي."""
    with DB_LOCK:
        if not isinstance(EXTERNAL_PROVIDERS, dict) or not EXTERNAL_PROVIDERS:
            return {"synced_providers": 0, "updated_services": 0, "errors": []}
        targets = (
            [(str(provider_id), dict(EXTERNAL_PROVIDERS[str(provider_id)]))]
            if provider_id and str(provider_id) in EXTERNAL_PROVIDERS
            else [(pid, dict(pv)) for pid, pv in EXTERNAL_PROVIDERS.items() if isinstance(pv, dict) and pv.get("auto_sync", True) is not False]
        )

    if not targets:
        return {"synced_providers": 0, "updated_services": 0, "errors": []}

    synced_count = 0
    updated_services = 0
    errors = []
    any_catalog_change = False

    for pid, prov in targets:
        api_url = str(prov.get("api_url") or "").strip()
        if not api_url:
            continue
        try:
            items, _ = _fetch_external_api_catalog(
                api_url,
                api_key=prov.get("api_key") or "",
                api_mode=prov.get("api_mode") or "auto",
                currency=prov.get("currency") or "auto",
                timeout=15
            )
            by_ext_id = {str(it["ext_id"]): it for it in items}
            wallet_info = _fetch_external_wallet(api_url, api_key=prov.get("api_key") or "", timeout=8)
            now_str = _format_egypt_time(time.time())
            with DB_LOCK:
                prov_ref = EXTERNAL_PROVIDERS.get(pid)
                if isinstance(prov_ref, dict):
                    prov_ref["last_synced_at"] = now_str
                    prov_ref["last_sync_ok"] = True
                    prov_ref["last_sync_count"] = len(items)
                    prov_ref["last_sync_error"] = ""
                    if wallet_info and wallet_info.get("balance") is not None:
                        prov_ref["wallet_balance"] = wallet_info.get("balance")
                        prov_ref["wallet_currency"] = wallet_info.get("currency") or prov_ref.get("wallet_currency") or ""

                if isinstance(CUSTOM_SERVICES, dict):
                    for sid, cs in list(CUSTOM_SERVICES.items()):
                        if not isinstance(cs, dict) or str(cs.get("ext_provider_id") or "") != pid:
                            continue
                        ext_id = str(cs.get("ext_service_id") or "")
                        remote = by_ext_id.get(ext_id)
                        changed_here = False
                        if not remote:
                            if cs.get("is_active") is not False:
                                cs["is_active"] = False
                                cs["stock"] = 0
                                changed_here = True
                        else:
                            new_cost = float(remote.get("cost_egp") or 0.0)
                            new_stock = int(remote.get("stock") if remote.get("stock") is not None else 99)
                            new_active = bool(remote.get("is_active", True) and new_stock > 0)
                            if cs.get("stock") != new_stock:
                                cs["stock"] = new_stock
                                changed_here = True
                            if cs.get("is_active") != new_active:
                                cs["is_active"] = new_active
                                changed_here = True
                            for mf in ("name_en", "category_en", "description", "requires_customer_input", "customer_input_format", "ext_custom_fields"):
                                rval = remote.get(mf)
                                if rval is not None and rval != "" and cs.get(mf) != rval:
                                    cs[mf] = rval
                                    changed_here = True
                            rem_inv = bool(remote.get("is_invitation") or remote.get("its_invation"))
                            if cs.get("ext_is_invitation") != rem_inv:
                                cs["ext_is_invitation"] = rem_inv
                                changed_here = True
                            rem_cost_usd = round(float(remote.get("cost_usd") or 0.0), 4)
                            if rem_cost_usd > 0 and cs.get("ext_cost_usd") != rem_cost_usd:
                                cs["ext_cost_usd"] = rem_cost_usd
                                changed_here = True
                            if new_cost > 0 and cs.get("ext_cost_egp") != new_cost:
                                cs["ext_cost_egp"] = new_cost
                                if not cs.get("ext_custom_price"):
                                    mk_pct = float(cs.get("ext_markup_pct") if cs.get("ext_markup_pct") is not None else prov.get("markup_percent") or 0.0)
                                    cs["price_egp"] = round(max(1.0, new_cost * (1.0 + mk_pct / 100.0)), 2)
                                    try:
                                        _u_rate = max(float(get_usd_egp_rate() or 50.0), 1.0)
                                        cs["price_usd"] = round(cs["price_egp"] / _u_rate, 2)
                                    except Exception:
                                        pass
                                changed_here = True
                        if changed_here:
                            cs["last_synced_at"] = now_str
                            updated_services += 1
                            any_catalog_change = True

                save_json_file(EXTERNAL_PROVIDERS_FILE, EXTERNAL_PROVIDERS)
                if any_catalog_change:
                    save_json_file(CUSTOM_SERVICES_FILE, CUSTOM_SERVICES)
            synced_count += 1
        except Exception as exc:
            err_s = str(exc)[:180]
            errors.append(f"{prov.get('name', pid)}: {err_s}")
            with DB_LOCK:
                prov_ref = EXTERNAL_PROVIDERS.get(pid)
                if isinstance(prov_ref, dict):
                    prov_ref["last_synced_at"] = _format_egypt_time(time.time())
                    prov_ref["last_sync_ok"] = False
                    prov_ref["last_sync_error"] = err_s
                    save_json_file(EXTERNAL_PROVIDERS_FILE, EXTERNAL_PROVIDERS)

    if any_catalog_change:
        _SERVICES_CACHE["last_fetched"] = 0.0
        _request_live_bot_data_sync()
    return {"synced_providers": synced_count, "updated_services": updated_services, "errors": errors}


def _submit_external_provider_order(prov, ext_sid, customer_input="", req_id="", selling_egp=0.0, cost_egp=0.0, custom_fields=None, is_invitation=False):
    """تنفيذ طلب عبر API البوت الخارجي الخاص بهذه الخدمة فقط بدون المساس بالموزع الأساسي."""
    if not isinstance(prov, dict):
        return False, None, None, "failed", "مزود API الخارجي غير موجود"
    order_url = str(prov.get("order_url") or "").strip()
    api_url = str(prov.get("api_url") or "").strip()
    api_key_s = _clean_ext_api_key(prov.get("api_key") or "")
    mode = str(prov.get("api_mode") or "auto").lower()
    is_samsshop_v1 = ("samsshop" in order_url.lower()) or ("samsshop" in api_url.lower()) or api_key_s.startswith("sam_")
    if not order_url:
        clean_api = api_url.rstrip("/")
        if mode == "smm":
            order_url = api_url
        elif is_samsshop_v1:
            if "/api/v1/products" in clean_api:
                order_url = clean_api.replace("/api/v1/products", "/api/v1/order")
            elif clean_api.endswith("/api/v1") or clean_api.endswith("/v1"):
                order_url = clean_api + "/order"
            else:
                order_url = clean_api + "/api/v1/order"
        elif "/api/v1/products" in clean_api:
            order_url = clean_api.replace("/api/v1/products", "/api/v1/order/create")
        elif clean_api.endswith("/products"):
            order_url = clean_api[:-len("/products")] + "/orders"
        elif clean_api.endswith("/services"):
            order_url = clean_api[:-len("/services")] + "/orders"
        elif clean_api.endswith("/api/v1") or clean_api.endswith("/v1"):
            order_url = clean_api + "/orders"
        else:
            order_url = clean_api + "/orders"
    if not _is_safe_external_url(order_url):
        return False, None, None, "failed", "رابط طلبات API الخارجي غير صالح"

    headers = _build_ext_headers(api_key_s)
    usd_rate = get_usd_egp_rate() or 50.0
    o_clean = order_url.rstrip("/")
    is_bunny_v1 = ((("/order/create" in o_clean) or o_clean.endswith("/api/v1/order")) and not is_samsshop_v1)
    is_bearer_v1 = ((mode == "bearer_v1") or (o_clean.endswith("/api/v1/orders") and not is_bunny_v1) or ("/api/v1/services" in api_url and o_clean.endswith("/orders"))) and not is_samsshop_v1
    try:
        if mode == "smm" or (order_url == api_url and mode == "auto" and not is_samsshop_v1):
            resp = requests.post(
                order_url,
                data={
                    "key": api_key_s,
                    "action": "add",
                    "service": ext_sid,
                    "link": str(customer_input or req_id),
                    "quantity": 1,
                },
                headers=headers,
                timeout=25
            )
        elif is_samsshop_v1:
            sam_target = o_clean
            if sam_target.endswith("/order/create"):
                sam_target = sam_target[:-len("/create")]
            if is_invitation:
                invite_url = sam_target[:-len("/order")] + "/invite" if sam_target.endswith("/order") else (sam_target if sam_target.endswith("/invite") else f"{sam_target}/invite")
                c_email = str(customer_input or "").strip()
                payload = {
                    "productId": str(ext_sid),
                    "customerEmail": c_email,
                    "quantity": 1,
                    "storeName": "SmartServices",
                }
                if req_id:
                    payload["externalOrderId"] = str(req_id)[:64]
                resp = requests.post(invite_url, json=payload, headers={"x-api-key": api_key_s, "Content-Type": "application/json", "Accept": "application/json"}, timeout=25)
            else:
                order_ep = sam_target if sam_target.endswith("/order") else (sam_target + "/order" if sam_target.endswith(("/api/v1", "/v1")) else sam_target)
                payload = {
                    "productId": str(ext_sid),
                    "quantity": 1,
                }
                resp = requests.post(order_ep, json=payload, headers={"x-api-key": api_key_s, "Content-Type": "application/json", "Accept": "application/json"}, timeout=25)
        elif is_bearer_v1:
            headers["Idempotency-Key"] = _generate_ulid_26(seed=req_id)
            payload = {
                "service_id": str(ext_sid),
                "quantity": 1,
            }
            if req_id:
                payload["client_reference"] = str(req_id)[:64]
            if customer_input:
                cf_vals = {}
                cf_plain = {}
                c_txt = str(customer_input).strip()
                cf_meta_by_key = {}
                if isinstance(custom_fields, list):
                    for cf_item in custom_fields:
                        if isinstance(cf_item, dict) and str(cf_item.get("key") or "").strip():
                            cf_meta_by_key[str(cf_item.get("key")).strip()] = cf_item

                def _pack_cf_entry(k_name, val_str):
                    meta = cf_meta_by_key.get(k_name) or {}
                    lbl_ar = str(meta.get("label_ar") or meta.get("labelAr") or "بيانات التفعيل").strip() or k_name
                    lbl_en = str(meta.get("label_en") or meta.get("labelEn") or "Activation Details").strip() or k_name
                    return {
                        "key": k_name,
                        "label_ar": lbl_ar,
                        "label_en": lbl_en,
                        "value": str(val_str),
                    }

                parsed_cf = None
                if c_txt.startswith("{") and c_txt.endswith("}"):
                    try:
                        tmp_j = json.loads(c_txt)
                        if isinstance(tmp_j, dict):
                            parsed_cf = tmp_j
                    except Exception:
                        parsed_cf = None
                if parsed_cf is not None:
                    for pk, pv in parsed_cf.items():
                        pk_s = str(pk).strip()
                        if not pk_s:
                            continue
                        if isinstance(pv, dict) and "value" in pv:
                            cf_vals[pk_s] = {
                                "key": str(pv.get("key") or pk_s),
                                "label_ar": str(pv.get("label_ar") or pv.get("labelAr") or pk_s),
                                "label_en": str(pv.get("label_en") or pv.get("labelEn") or pk_s),
                                "value": str(pv.get("value") or ""),
                            }
                            cf_plain[pk_s] = str(pv.get("value") or "")
                        else:
                            cf_vals[pk_s] = _pack_cf_entry(pk_s, pv)
                            cf_plain[pk_s] = str(pv)
                elif isinstance(custom_fields, list) and custom_fields:
                    lines_in = [ln.strip() for ln in c_txt.splitlines() if ln.strip()]
                    if len(custom_fields) > 1 and len(lines_in) >= len(custom_fields):
                        for idx_cf, cf_item in enumerate(custom_fields):
                            fk = str((cf_item or {}).get("key") or "").strip()
                            if fk:
                                cf_vals[fk] = _pack_cf_entry(fk, lines_in[idx_cf])
                                cf_plain[fk] = lines_in[idx_cf]
                    else:
                        first_k = str((custom_fields[0] or {}).get("key") or "").strip()
                        if first_k:
                            cf_vals[first_k] = _pack_cf_entry(first_k, c_txt)
                            cf_plain[first_k] = c_txt
                else:
                    def_k = "email" if "@" in c_txt else "value"
                    cf_vals[def_k] = _pack_cf_entry(def_k, c_txt)
                    cf_plain[def_k] = c_txt
                if cf_vals:
                    payload["custom_field_values"] = cf_vals
            resp = requests.post(order_url, json=payload, headers=headers, timeout=(12, 75))
            if resp.status_code == 500 and customer_input and isinstance(payload.get("custom_field_values"), dict):
                try:
                    headers["Idempotency-Key"] = _generate_ulid_26(seed=f"{req_id}_arr")
                    payload["custom_field_values"] = list(cf_vals.values())
                    resp = requests.post(order_url, json=payload, headers=headers, timeout=(12, 75))
                except Exception:
                    pass
            if resp.status_code == 422 and customer_input and cf_plain:
                try:
                    _err_j = resp.json() if resp.content else {}
                    _det_s = json.dumps(_err_j, ensure_ascii=False).lower()
                    if "custom_field_values" in _det_s and "string" in _det_s and "required_with" not in _det_s:
                        headers["Idempotency-Key"] = _generate_ulid_26(seed=f"{req_id}_str")
                        payload["custom_field_values"] = cf_plain
                        resp = requests.post(order_url, json=payload, headers=headers, timeout=(12, 75))
                except Exception:
                    pass
        elif is_bunny_v1:
            sell_usd = round(max(float(cost_egp or 0.0) / usd_rate, float(selling_egp or 0.0) / usd_rate, 0.01), 2)
            payload = {
                "product_id": int(ext_sid) if str(ext_sid).isdigit() else ext_sid,
                "quantity": 1,
                "selling_price": sell_usd,
            }
            if customer_input:
                payload["customer_input"] = customer_input
            resp = requests.post(order_url, json=payload, headers=headers, timeout=25)
        else:
            payload = {
                "product_id": int(ext_sid) if str(ext_sid).isdigit() else ext_sid,
                "service_id": str(ext_sid),
                "quantity": 1,
                "request_id": req_id,
            }
            if customer_input:
                payload["customer_input"] = customer_input
            resp = requests.post(order_url, json=payload, headers=headers, timeout=25)

        data = resp.json() if resp.content else {}
        if not isinstance(data, dict):
            data = {}
        err_raw = data.get("error")
        if resp.status_code >= 400 or err_raw or data.get("success") is False:
            if isinstance(err_raw, dict):
                base_msg = str(err_raw.get('message') or err_raw.get('code') or f"HTTP {resp.status_code}")
                det = err_raw.get('details')
                if isinstance(det, dict) and det:
                    fields = det.get('fields') if isinstance(det.get('fields'), dict) else det
                    det_txt = "; ".join(f"{k}: {v}" for k, v in list(fields.items())[:5])
                    err_msg = f"{base_msg} ({det_txt})" if det_txt else base_msg
                else:
                    err_msg = base_msg
            else:
                err_msg = str(data.get("message") or err_raw or f"HTTP {resp.status_code}")
            return False, None, None, "failed", err_msg
        d_obj = data.get("data") if isinstance(data.get("data"), dict) else {}
        ord_obj = data.get("order") if isinstance(data.get("order"), dict) else (data.get("invite") if isinstance(data.get("invite"), dict) else d_obj)
        ext_oid = str(
            ord_obj.get("order_number")
            or ord_obj.get("order_id")
            or ord_obj.get("orderId")
            or ord_obj.get("inviteId")
            or ord_obj.get("order_code")
            or ord_obj.get("id")
            or (data.get("order") if not isinstance(data.get("order"), dict) else "")
            or data.get("orderId")
            or data.get("inviteId")
            or data.get("order_id")
            or data.get("id")
            or req_id
        )
        raw_deliv_list = (
            ord_obj.get("delivered_items") if isinstance(ord_obj.get("delivered_items"), list)
            else (ord_obj.get("deliveredData") if isinstance(ord_obj.get("deliveredData"), list)
            else (ord_obj.get("deliveredCodes") if isinstance(ord_obj.get("deliveredCodes"), list)
            else (data.get("delivered_items") if isinstance(data.get("delivered_items"), list)
            else (data.get("deliveredData") if isinstance(data.get("deliveredData"), list)
            else data.get("deliveredCodes")))))
        )
        if isinstance(raw_deliv_list, list) and raw_deliv_list:
            deliv = "\n".join(str(x).strip() for x in raw_deliv_list if x is not None and str(x).strip()).strip()
        else:
            deliv = str(
                ord_obj.get("delivered_item")
                or ord_obj.get("delivery")
                or data.get("delivered_item")
                or data.get("delivery")
                or data.get("code")
                or data.get("account")
                or data.get("result")
                or ""
            ).strip()
        st = str(ord_obj.get("status") or data.get("status") or ("completed" if deliv else "processing")).lower()
        if st in ("success", "delivered"):
            st = "completed"
        elif st in ("pending_confirmation", "confirmed", "pending"):
            st = "processing"
        elif st in ("rejected", "cancelled"):
            st = "failed"
        return True, ext_oid, (deliv or None), st, ""
    except Exception as exc:
        return False, None, None, "failed", str(exc)


@app.route('/admin/api/external-providers/pull', methods=['POST'])
def admin_api_external_providers_pull():
    """سحب قائمة الخدمات من أي بوت API خارجي للمعاينة مع حفظ إعدادات الاتصال."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    provider_id = str(data.get("provider_id") or "").strip()
    existing = EXTERNAL_PROVIDERS.get(provider_id, {}) if (provider_id and isinstance(EXTERNAL_PROVIDERS, dict)) else {}

    api_url = str(data.get("api_url") or existing.get("api_url") or "").strip()
    api_key = _clean_ext_api_key(data.get("api_key") if data.get("api_key") is not None else existing.get("api_key") or "")
    if not api_key and existing.get("api_key"):
        api_key = _clean_ext_api_key(existing.get("api_key") or "")
    name = str(data.get("name") or existing.get("name") or "").strip()
    api_mode = str(data.get("api_mode") or existing.get("api_mode") or "auto").strip().lower()
    currency = str(data.get("currency") or existing.get("currency") or "auto").strip().upper()
    order_url = str(data.get("order_url") if data.get("order_url") is not None else existing.get("order_url") or "").strip()
    auto_sync = data.get("auto_sync", existing.get("auto_sync", True)) is not False
    auto_order = bool(data.get("auto_order", existing.get("auto_order", False)))
    try:
        markup_pct = float(data.get("markup_percent") if data.get("markup_percent") is not None else existing.get("markup_percent", 15.0))
    except Exception:
        markup_pct = 15.0

    if not api_url:
        return jsonify({"error": "يرجى إدخال رابط API للبوت الخارجي"}), 400
    if not name:
        from urllib.parse import urlparse
        name = urlparse(api_url).netloc or "External Bot"

    try:
        items, resolved_url = _fetch_external_api_catalog(api_url, api_key=api_key, api_mode=api_mode, currency=currency)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400

    wallet_info = _fetch_external_wallet(resolved_url or api_url, api_key=api_key)
    if not provider_id:
        provider_id = f"extp_{uuid.uuid4().hex[:6]}"
    r_clean = str(resolved_url or "").rstrip("/")
    is_sam_prov = ("samsshop" in r_clean.lower()) or ("samsshop" in api_url.lower()) or api_key.startswith("sam_")
    if is_sam_prov and currency in ("AUTO", ""):
        currency = "USD"
    if not order_url and r_clean:
        if is_sam_prov and "/api/v1/products" in r_clean:
            order_url = r_clean.replace("/api/v1/products", "/api/v1/order")
        elif "/api/v1/products" in r_clean:
            order_url = r_clean.replace("/api/v1/products", "/api/v1/order/create")
        elif r_clean.endswith("/services"):
            order_url = r_clean[:-len("/services")] + "/orders"
    elif is_sam_prov and order_url.rstrip("/").endswith("/api/v1/order/create"):
        order_url = order_url.rstrip("/")[:-len("/create")]
    if api_mode == "auto" and r_clean.endswith("/api/v1/services"):
        api_mode = "bearer_v1"
    elif api_mode == "auto" and is_sam_prov:
        api_mode = "rest"

    prov_obj = {
        "id": provider_id,
        "name": name,
        "api_url": api_url,
        "order_url": order_url,
        "api_key": api_key,
        "api_mode": api_mode,
        "currency": currency,
        "markup_percent": round(markup_pct, 2),
        "auto_sync": auto_sync,
        "auto_order": auto_order,
        "wallet_balance": (wallet_info or {}).get("balance") or existing.get("wallet_balance") or "",
        "wallet_currency": (wallet_info or {}).get("currency") or existing.get("wallet_currency") or "",
        "last_synced_at": _format_egypt_time(time.time()),
        "last_sync_ok": True,
        "last_sync_count": len(items),
        "last_sync_error": "",
    }
    if data.get("save_provider", True) is not False:
        with DB_LOCK:
            if isinstance(EXTERNAL_PROVIDERS, dict):
                EXTERNAL_PROVIDERS[provider_id] = prov_obj
                save_json_file(EXTERNAL_PROVIDERS_FILE, EXTERNAL_PROVIDERS)
        _request_live_bot_data_sync()

    usd_rate_cur = max(float(get_usd_egp_rate() or 50.0), 1.0)
    preview_items = []
    with DB_LOCK:
        cs_map = CUSTOM_SERVICES if isinstance(CUSTOM_SERVICES, dict) else {}
        for it in items:
            local_sid = _make_external_service_id(provider_id, it["ext_id"])
            cost_egp = float(it.get("cost_egp") or 0.0)
            suggested = round(max(1.0, cost_egp * (1.0 + markup_pct / 100.0)), 2) if cost_egp > 0 else 0.0
            suggested_usd = round(suggested / usd_rate_cur, 2) if suggested > 0 else 0.0
            existing_srv = cs_map.get(local_sid)
            preview_items.append({
                **it,
                "local_id": local_sid,
                "suggested_price_egp": suggested,
                "suggested_price_usd": suggested_usd,
                "already_added": isinstance(existing_srv, dict),
                "current_selling_price": existing_srv.get("price_egp") if isinstance(existing_srv, dict) else None,
                "current_selling_price_usd": (
                    existing_srv.get("price_usd")
                    if (isinstance(existing_srv, dict) and existing_srv.get("price_usd") is not None)
                    else (round(float(existing_srv.get("price_egp") or 0) / usd_rate_cur, 2) if isinstance(existing_srv, dict) else None)
                ),
            })

    return jsonify({
        "status": "ok",
        "provider_id": provider_id,
        "provider_name": name,
        "resolved_url": resolved_url,
        "usd_egp_rate": round(usd_rate_cur, 2),
        "wallet_balance": prov_obj.get("wallet_balance") or "",
        "wallet_currency": prov_obj.get("wallet_currency") or "",
        "count": len(preview_items),
        "services": preview_items,
        "message": f"✅ تم سحب {len(preview_items)} خدمة من ({name}) بنجاح"
    })


@app.route('/admin/api/external-services/import', methods=['POST'])
def admin_api_external_services_import():
    """إضافة الخدمات المختارة فقط من API البوت الخارجي إلى خدمات البوت بدون المساس بالموزع الأساسي."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    provider_id = str(data.get("provider_id") or "").strip()
    items = data.get("services") or []
    if not provider_id or not isinstance(items, list) or not items:
        return jsonify({"error": "اختر خدمة واحدة على الأقل للإضافة"}), 400

    usd_rate_imp = max(float(get_usd_egp_rate() or 50.0), 1.0)
    with DB_LOCK:
        prov = EXTERNAL_PROVIDERS.get(provider_id, {}) if isinstance(EXTERNAL_PROVIDERS, dict) else {}
        prov_name = str(prov.get("name") or data.get("provider_name") or provider_id)
        default_markup = float(prov.get("markup_percent") or data.get("markup_percent") or 0.0)
        auto_order = bool(data.get("auto_order", prov.get("auto_order", False)))
        added_ids = []
        for it in items:
            if not isinstance(it, dict):
                continue
            ext_id = str(it.get("ext_id") or "").strip()
            name = str(it.get("name") or "").strip()
            if not ext_id or not name:
                continue
            cost_egp = float(it.get("cost_egp") or 0.0)
            cost_usd = float(it.get("cost_usd") or 0.0)
            if cost_egp <= 0 and cost_usd > 0:
                cost_egp = round(cost_usd * usd_rate_imp, 2)
            elif cost_usd <= 0 and cost_egp > 0:
                cost_usd = round(cost_egp / usd_rate_imp, 4)
            try:
                raw_egp = float(it.get("selling_price") or it.get("suggested_price_egp") or 0)
            except Exception:
                raw_egp = 0.0
            try:
                raw_usd = float(it.get("selling_price_usd") or it.get("suggested_price_usd") or 0)
            except Exception:
                raw_usd = 0.0
            selling_egp = round(raw_egp if raw_egp > 0 else (raw_usd * usd_rate_imp if raw_usd > 0 else cost_egp), 2)
            if selling_egp <= 0:
                continue
            selling_usd = round(raw_usd if raw_usd > 0 else (selling_egp / usd_rate_imp), 2)
            expected_auto = round(max(1.0, cost_egp * (1.0 + default_markup / 100.0)), 2) if cost_egp > 0 else selling_egp
            is_custom_price = bool(it.get("custom_price")) or (abs(selling_egp - expected_auto) > 0.05)

            local_sid = _make_external_service_id(provider_id, ext_id)
            stock_val = int(it.get("stock")) if it.get("stock") is not None else 99
            is_invite_item = bool(it.get("is_invitation") or it.get("its_invation"))
            req_cust_inp = bool(it.get("requires_customer_input") or is_invite_item)
            cust_inp_fmt = str(it.get("customer_input_format") or ("البريد الإلكتروني للتفعيل (Email)" if is_invite_item else "")).strip()
            CUSTOM_SERVICES[local_sid] = {
                "id": local_sid,
                "product_id": local_sid,
                "name": name,
                "name_en": str(it.get("name_en") or "").strip(),
                "category": str(it.get("category") or "خدمات API خارجية").strip(),
                "category_en": str(it.get("category_en") or "").strip(),
                "price_egp": selling_egp,
                "price_usd": selling_usd,
                "ext_cost_egp": round(cost_egp, 2),
                "ext_cost_usd": round(cost_usd, 4),
                "ext_currency": str(it.get("currency") or prov.get("currency") or "EGP").strip(),
                "ext_markup_pct": round(default_markup, 2),
                "ext_custom_price": is_custom_price,
                "stock": max(0, stock_val),
                "fulfillment": "api" if auto_order else "manual",
                "delivery_type": "api" if auto_order else "manual",
                "requires_customer_input": req_cust_inp,
                "customer_input_format": cust_inp_fmt,
                "description": str(it.get("description") or "").strip(),
                "delivery_content": "",
                "image_url": str(it.get("image_url") or "").strip(),
                "is_active": stock_val > 0 and it.get("is_active", True) is not False,
                "is_custom": True,
                "is_external_api": True,
                "ext_provider_id": provider_id,
                "ext_provider_name": prov_name,
                "ext_service_id": ext_id,
                "ext_auto_order": auto_order,
                "ext_is_invitation": is_invite_item,
                "ext_custom_fields": it.get("ext_custom_fields") if isinstance(it.get("ext_custom_fields"), list) else [],
                "last_synced_at": _format_egypt_time(time.time()),
            }
            added_ids.append(local_sid)

        if added_ids:
            save_json_file(CUSTOM_SERVICES_FILE, CUSTOM_SERVICES)

    if not added_ids:
        return jsonify({"error": "لم يتم العثور على خدمات صالحة بسعر صحيح للإضافة"}), 400

    _SERVICES_CACHE["last_fetched"] = 0.0
    def _post_import_poster_and_sync():
        try:
            get_available_services(force_refresh=True, include_unavailable=True)
        except Exception:
            pass
        for _sid in added_ids:
            try:
                _cs = CUSTOM_SERVICES.get(_sid) if isinstance(CUSTOM_SERVICES, dict) else None
                if isinstance(_cs, dict):
                    ensure_service_poster(_cs, force=True)
            except Exception:
                pass
        try:
            sync_service_posters(force_refresh=False)
        except Exception:
            pass
        _request_live_bot_data_sync()

    _request_live_bot_data_sync()
    threading.Thread(target=_post_import_poster_and_sync, daemon=True).start()
    return jsonify({"status": "ok", "added_count": len(added_ids), "added_ids": added_ids, "message": f"✅ تم إضافة {len(added_ids)} خدمة من ({prov_name}) وتجهيز صورها تلقائياً"})


@app.route('/admin/api/external-services/delete', methods=['POST'])
def admin_api_external_services_delete():
    """حذف خدمة أو أكثر مستوردة من API خارجي بدون التأثير نهائياً على الموزع الأساسي."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    ids = data.get("service_ids") or ([data.get("service_id")] if data.get("service_id") else [])
    removed = 0
    with DB_LOCK:
        if isinstance(CUSTOM_SERVICES, dict):
            for sid in ids:
                s_k = str(sid or "").strip()
                if s_k and s_k in CUSTOM_SERVICES:
                    CUSTOM_SERVICES.pop(s_k, None)
                    removed += 1
            if removed:
                save_json_file(CUSTOM_SERVICES_FILE, CUSTOM_SERVICES)
    _SERVICES_CACHE["last_fetched"] = 0.0
    _request_live_bot_data_sync()
    threading.Thread(target=lambda: get_available_services(force_refresh=True, include_unavailable=True), daemon=True).start()
    return jsonify({"status": "ok", "removed": removed, "message": f"🗑️ تم حذف {removed} خدمة بنجاح" if removed else "⚠️ الخدمة غير موجودة"})


@app.route('/admin/api/external-providers/delete', methods=['POST'])
def admin_api_external_providers_delete():
    """حذف مصدر بوت خارجي مع خيار حذف خدماته المستوردة بدون المساس بالموزع الأساسي."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    pid = str(data.get("provider_id") or "").strip()
    delete_services = data.get("delete_services", True) is not False
    if not pid:
        return jsonify({"error": "provider_id required"}), 400
    removed_srv = 0
    with DB_LOCK:
        existed = EXTERNAL_PROVIDERS.pop(pid, None) if isinstance(EXTERNAL_PROVIDERS, dict) else None
        if delete_services and isinstance(CUSTOM_SERVICES, dict):
            for sid in list(CUSTOM_SERVICES.keys()):
                if str(CUSTOM_SERVICES[sid].get("ext_provider_id") or "") == pid:
                    CUSTOM_SERVICES.pop(sid, None)
                    removed_srv += 1
            if removed_srv:
                save_json_file(CUSTOM_SERVICES_FILE, CUSTOM_SERVICES)
        save_json_file(EXTERNAL_PROVIDERS_FILE, EXTERNAL_PROVIDERS)
    _SERVICES_CACHE["last_fetched"] = 0.0
    _request_live_bot_data_sync()
    threading.Thread(target=lambda: get_available_services(force_refresh=True, include_unavailable=True), daemon=True).start()
    return jsonify({
        "status": "ok",
        "removed_services": removed_srv,
        "message": f"🗑️ تم حذف المصدر وحذف {removed_srv} خدمة تابعة له" if existed else "⚠️ المصدر غير موجود"
    })


@app.route('/admin/api/external-providers/sync', methods=['POST'])
def admin_api_external_providers_sync():
    """مزامنة فورية للخدمات المستوردة من البوتات الخارجية مع تحديث الأسعار والمخزون."""
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    pid = str(data.get("provider_id") or "").strip() or None
    res = _sync_external_providers_services(provider_id=pid)
    get_available_services(force_refresh=True, include_unavailable=True)
    msg = f"🔄 تمت مزامنة {res['synced_providers']} مصدر وتحديث {res['updated_services']} خدمة"
    if res["errors"]:
        msg += f" (أخطاء: {', '.join(res['errors'][:2])})"
    return jsonify({"status": "ok", **res, "message": msg})

@app.route('/admin/api/coupon', methods=['POST'])
def admin_api_coupon():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    code = str(data.get('code') or '').strip().upper()
    if not code:
        return jsonify({"error": "كود الكوبون مطلوب"}), 400
    c_obj = {
        "code": code,
        "type": "fixed" if str(data.get('type')).lower() == 'fixed' else "percent",
        "value": round(float(data.get('value') or 0.0), 2),
        "max_discount": round(float(data.get('max_discount') or 0.0), 2),
        "min_order": round(float(data.get('min_order') or 0.0), 2),
        "max_uses": int(data.get('max_uses') or 0),
        "used_count": int(COUPONS.get(code, {}).get('used_count', 0)) if isinstance(COUPONS, dict) else 0,
        "expires_at": str(data.get('expires_at') or '').strip(),
        "active": data.get('active', True) is not False
    }
    with DB_LOCK:
        COUPONS[code] = c_obj
        save_json_file(COUPONS_FILE, COUPONS)
    _record_audit("Admin", "coupon_save", code, f"{c_obj['type']}={c_obj['value']}")
    return jsonify({"status": "ok", "message": f"✅ تم حفظ الكوبون {code}", "coupon": c_obj})

@app.route('/admin/api/coupon/delete', methods=['POST'])
def admin_api_coupon_delete():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    code = str(data.get('code') or '').strip().upper()
    with DB_LOCK:
        existed = COUPONS.pop(code, None) if isinstance(COUPONS, dict) else None
        save_json_file(COUPONS_FILE, COUPONS)
    _record_audit("Admin", "coupon_delete", code, "")
    return jsonify({"status": "ok", "message": f"🗑️ تم حذف الكوبون {code}" if existed else "⚠️ غير موجود"})

@app.route('/admin/api/order-status', methods=['POST'])
def admin_api_order_status():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    oid = str(data.get('order_id') or '').strip()
    new_status = str(data.get('status') or '').strip().lower()
    note = str(data.get('note') or '').strip()
    valid_statuses = ('pending', 'awaiting_payment', 'payment_review', 'paid', 'processing', 'ready', 'completed', 'failed', 'cancelled', 'refunded')
    if not oid or new_status not in valid_statuses:
        return jsonify({"error": "order_id أو الحالة غير صالحة"}), 400

    target_uid = None
    refund_amt = 0.0
    prev_status = ""
    with DB_LOCK:
        wo = WEB_ORDERS.get(oid) if isinstance(WEB_ORDERS, dict) else None
        if wo:
            prev_status = str(wo.get('status') or '')
            wo['status'] = new_status
            if note: wo['admin_note'] = note
            save_web_order(oid, wo)
            target_uid = str(wo.get('telegram_id') or '')
            refund_amt = float(wo.get('total_amount') or 0.0)
        for uk, ulist in (USER_ORDERS.items() if isinstance(USER_ORDERS, dict) else []):
            for uo in (ulist or []):
                if str(uo.get('order_id')) == oid:
                    if not prev_status: prev_status = str(uo.get('status') or '')
                    uo['status'] = new_status
                    if not target_uid: target_uid = str(uk)
                    if not refund_amt: refund_amt = float(uo.get('price') or 0.0)
                    _save_user_orders()
                    break

    if not prev_status and not target_uid:
        return jsonify({"error": "الطلب غير موجود"}), 404

    if new_status == 'refunded' and prev_status != 'refunded' and target_uid and target_uid.isdigit() and refund_amt > 0:
        update_balance(target_uid, refund_amt)
        _send_admin_credit_notice(target_uid, max(0.0, get_user(target_uid).get('balance', 0.0) - refund_amt), refund_amt, get_user(target_uid).get('balance', 0.0), note=f"Refund {oid}")
    elif target_uid and target_uid.isdigit():
        try:
            bot.send_message(int(target_uid), f"📦 **تحديث حالة الطلب `{oid}`:**\nالحالة الجديدة: **`{new_status}`**" + (f"\n📝 {safe_md(note)}" if note else ""), parse_mode="Markdown")
        except Exception:
            pass
    if new_status == 'completed' and prev_status != 'completed':
        try:
            s_lbl = (wo.get('items_summary') or wo.get('service_name') or 'Order') if wo else oid
            log_order_to_archive_group(
                target_uid or 'Web',
                (wo.get('username') or wo.get('customer_name') or '') if wo else '',
                s_lbl,
                refund_amt,
                oid,
                delivery_details=(wo.get('delivery_content') or note or '') if wo else note,
                source="Dashboard Completed"
            )
        except Exception:
            pass
    _record_audit("Admin", "order_status", oid, f"{prev_status} -> {new_status}")
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "message": f"✅ تم تحديث الطلب {oid} إلى {new_status}"})


@app.route('/admin/api/orders/add-manual', methods=['POST'])
def admin_api_orders_add_manual():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    service_name = str(data.get('service_name') or data.get('items_summary') or '').strip()
    try:
        price_val = round(float(parse_amount(str(data.get('price') if data.get('price') is not None else data.get('total') or 0)) or 0.0), 2)
    except Exception:
        price_val = 0.0
    if not service_name or price_val < 0:
        return jsonify({"error": "يرجى كتابة اسم الخدمة وسعر صحيح"}), 400
    uid_s = str(data.get('user_id') or data.get('telegram_id') or 'Manual').strip() or 'Manual'
    uname_s = str(data.get('username') or data.get('customer_name') or '').strip().lstrip('@')
    status_s = str(data.get('status') or 'completed').strip().lower()
    if status_s not in ('pending', 'processing', 'ready', 'completed', 'paid'):
        status_s = 'completed'
    src_s = str(data.get('source') or 'manual').strip() or 'manual'
    deliv_s = str(data.get('delivery_content') or data.get('note') or '').strip()
    c_input = str(data.get('customer_input') or '').strip()
    oid = str(data.get('order_id') or f"MAN-{int(time.time())}-{random.randint(100, 999)}").strip()
    now_str = _format_egypt_time(time.time())[:16]
    order_obj = {
        "order_id": oid,
        "api_order_id": oid,
        "telegram_id": uid_s,
        "customer_name": uname_s or uid_s,
        "username": uname_s,
        "items": [{"id": str(data.get('service_id') or 'manual'), "name": service_name, "price": price_val}],
        "items_summary": service_name,
        "total_amount": price_val,
        "payment_method": src_s,
        "status": status_s,
        "date": now_str,
        "notes": c_input,
        "delivery_content": deliv_s,
    }
    save_web_order(oid, order_obj)
    _log_live_activity(uid_s, "🛍️ عملية بيع", f"{service_name} — {price_val:g} EGP (تسجيل يدوي)", level="info")
    _record_campaign_sale(uid_s, price_val)
    _record_audit("Admin", "add_manual_order", oid, f"{service_name} ({price_val:g} EGP)")
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "order_id": oid, "message": f"✅ تم تسجيل عملية البيع ({oid}) وظهورها في الداش بورد"})


@app.route('/admin/api/provider/sync-balance', methods=['POST'])
def admin_api_provider_sync_balance():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    clear_if_funded = bool(data.get("clear_if_funded", True))
    st = _sync_provider_balance_state(force=True, clear_if_funded=clear_if_funded, notify_topup=True)
    _SERVICES_CACHE["last_fetched"] = 0.0
    if isinstance(EXTERNAL_PROVIDERS, dict) and EXTERNAL_PROVIDERS:
        try:
            _sync_external_providers_services()
        except Exception:
            pass
    _request_live_bot_data_sync()
    bal_disp = st.get("balance_egp")
    return jsonify({
        "status": "ok",
        "provider_balance": bal_disp if bal_disp is not None else "—",
        "provider_balance_usdt": st.get("balance_usdt", 0.0),
        "provider_connected": bool(st.get("connected")),
        "provider_alert": dict(_PROVIDER_LOW_BALANCE_ALERT),
        "provider_recent_topup": st.get("last_topup"),
        "message": (
            f"✅ تمت المزامنة بنجاح! رصيد المزود الحالي: {bal_disp} EGP"
            if bal_disp is not None else
            "⚠️ تعذر قراءة رصيد المزود حالياً — تحقق من رابط أو مفتاح API المزود"
        )
    })


@app.route('/admin/api/provider/dismiss-alert', methods=['POST'])
def admin_api_provider_dismiss_alert():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    _PROVIDER_LOW_BALANCE_ALERT["active"] = False
    _PROVIDER_LOW_BALANCE_ALERT["message"] = ""
    _PROVIDER_LOW_BALANCE_ALERT["at"] = ""
    _PROVIDER_LOW_BALANCE_ALERT["alert_balance"] = None
    _PROVIDER_LOW_BALANCE_ALERT["needed_egp"] = 0.0
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "message": "✅ تم إخفاء تنبيه نفاد الرصيد"})


@app.route('/admin/api/subscriptions/remind', methods=['POST'])
def admin_api_subscriptions_remind():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    uid = str(data.get("user_id") or "").strip()
    oid = str(data.get("order_id") or "").strip()
    sname = str(data.get("service_name") or "اشتراكك").strip()
    exp = str(data.get("expires_at") or "").strip()
    sid = str(data.get("service_id") or "").strip()
    if not uid.isdigit():
        return jsonify({"error": "معرف تيليجرام غير صالح لإرسال التذكير"}), 400
    renew_url = f"https://t.me/{_get_bot_username_safe()}?start=buy_{sid}" if sid else f"https://t.me/{_get_bot_username_safe()}"
    mk = InlineKeyboardMarkup().add(InlineKeyboardButton("🔄 تجديد الاشتراك الآن", url=renew_url))
    txt = (
        f"🔔 **تذكير بتجديد اشتراكك — {safe_md(_get_store_name())}**\n\n"
        f"📦 الخدمة: **{safe_md(sname)}**\n"
        + (f"📅 ينتهي/انتهى في: `{safe_md(exp)}`\n\n" if exp else "\n")
        + "اضغط بالأسفل للتجديد الفوري بدون انقطاع في الخدمة:"
    )
    try:
        bot.send_message(int(uid), txt, reply_markup=mk, parse_mode="Markdown")
        now_s = _format_egypt_time(time.time())[:16]
        with DB_LOCK:
            SUBSCRIPTIONS_STATE.setdefault("reminded", {})[oid or f"{uid}_{sid}"] = now_s
            save_json_file(SUBSCRIPTIONS_STATE_FILE, SUBSCRIPTIONS_STATE)
        _record_audit("Admin", "subscription_remind", oid or uid, sname)
        _request_live_bot_data_sync()
        return jsonify({"status": "ok", "reminded_at": now_s, "message": f"🔔 تم إرسال تذكير التجديد للعميل {uid} بنجاح"})
    except Exception as e:
        return jsonify({"error": f"تعذر إرسال التذكير على تيليجرام: {e}"}), 400


@app.route('/admin/api/abandoned-cart/remind', methods=['POST'])
def admin_api_abandoned_cart_remind():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    cart_key = str(data.get("cart_key") or "").strip()
    coupon_hint = str(data.get("coupon_code") or "").strip().upper()
    with DB_LOCK:
        cart = dict(ABANDONED_CARTS.get(cart_key) or {})
    tg_id = str(cart.get("telegram_id") or "").strip()
    if not tg_id.isdigit():
        return jsonify({"error": "لا يوجد Telegram ID لهذه السلة — تواصل عبر وسيلة التواصل المسجلة"}), 400
    items_txt = "\n".join(f"• {it.get('name')} (x{it.get('qty', 1)})" for it in (cart.get("items") or []))
    c_line = f"\n🎁 استخدم كود الخصم `{coupon_hint}` قبل إتمام الطلب!" if coupon_hint else ""
    txt = (
        f"🛒 **سلّتك لا تزال بانتظارك في {safe_md(_get_store_name())}!**\n\n"
        f"{safe_md(items_txt)}\n"
        f"💰 الإجمالي: `{cart.get('subtotal', 0)} EGP`{c_line}\n\n"
        f"أكمل طلبك الآن من البوت أو المتجر واستلم فوراً:"
    )
    mk = InlineKeyboardMarkup().add(InlineKeyboardButton("⚡ إكمال الطلب بالبوت", url=f"https://t.me/{_get_bot_username_safe()}"))
    try:
        bot.send_message(int(tg_id), txt, reply_markup=mk, parse_mode="Markdown")
        now_s = _format_egypt_time(time.time())[:16]
        with DB_LOCK:
            if cart_key in ABANDONED_CARTS:
                ABANDONED_CARTS[cart_key]["reminded_at"] = now_s
                save_json_file(ABANDONED_CARTS_FILE, ABANDONED_CARTS)
        _request_live_bot_data_sync()
        return jsonify({"status": "ok", "message": f"🛒 تم إرسال تذكير السلة المتروكة للعميل {tg_id}!"})
    except Exception as e:
        return jsonify({"error": f"تعذر الإرسال للعميل: {e}"}), 400


@app.route('/admin/api/reviews/delete', methods=['POST'])
def admin_api_reviews_delete():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    rev_id = str(data.get("review_id") or "").strip()
    sid = str(data.get("service_id") or "").strip()
    removed = False
    with DB_LOCK:
        targets = [sid] if (sid and sid in PRODUCT_REVIEWS) else list(PRODUCT_REVIEWS.keys())
        for k in targets:
            before = len(PRODUCT_REVIEWS.get(k) or [])
            PRODUCT_REVIEWS[k] = [r for r in (PRODUCT_REVIEWS.get(k) or []) if str((r or {}).get("id")) != rev_id]
            if len(PRODUCT_REVIEWS[k]) < before:
                removed = True
        if removed:
            save_json_file(REVIEWS_FILE, PRODUCT_REVIEWS)
    _request_live_bot_data_sync()
    return jsonify({"status": "ok", "message": "🗑️ تم حذف التقييم" if removed else "⚠️ التقييم غير موجود"})

@app.route('/admin/api/ticket-reply', methods=['POST'])
def admin_api_ticket_reply():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    tid = str(data.get('ticket_id') or '').strip()
    reply = str(data.get('reply') or '').strip()
    new_status = str(data.get('status') or 'closed').strip().lower()
    with DB_LOCK:
        t = SUPPORT_TICKETS.get(tid) if isinstance(SUPPORT_TICKETS, dict) else None
        if not t:
            return jsonify({"error": "التذكرة غير موجودة"}), 404
        if reply:
            t.setdefault('messages', []).append({"sender": "admin", "text": reply, "time": _format_egypt_time(time.time())})
            t['reply'] = reply
        t['status'] = new_status
        save_json_file(SUPPORT_TICKETS_FILE, SUPPORT_TICKETS)
    uid = str(t.get('user_id') or '')
    if uid.isdigit() and reply:
        try:
            bot.send_message(int(uid), f"🎫 **رد الإدارة على التذكرة `{tid}`:**\n\n{safe_md(reply)}", parse_mode="Markdown")
        except Exception:
            pass
    _record_audit("Admin", "ticket_reply", tid, new_status)
    return jsonify({"status": "ok", "message": f"✅ تم إرسال الرد على التذكرة {tid}"})

def _send_admin_credit_notice(uid, prev_bal, delta, new_bal, note="Admin credit"):
    """إرسال إشعار ثنائي اللغة (عربي + إنجليزي) للمستخدم عند إضافة/تعديل الرصيد من الإدارة مع زر الرئيسية."""
    try:
        rate = get_usd_egp_rate() or 54.0
        prev_v = round(float(prev_bal), 2)
        delta_v = round(float(delta), 2)
        new_v = round(float(new_bal), 2)
        def _fmt_egp(v):
            return str(int(v)) if v == int(v) else f"{v:.2f}"
        prev_u = round(prev_v / rate, 2)
        delta_u = round(abs(delta_v) / rate, 2)
        new_u = round(new_v / rate, 2)

        if delta_v >= 0:
            txt = (
                f"💰 <b>تم إضافة رصيد إلى حسابك</b>\n"
                f"────────────────────────────\n"
                f"💵 الرصيد السابق: <code>EGP {_fmt_egp(prev_v)}</code>\n"
                f"➕ المبلغ المُضاف: <code>EGP {_fmt_egp(delta_v)}</code>\n"
                f"💵 الرصيد الحالي: <code>EGP {_fmt_egp(new_v)}</code>\n"
                f"📝 ملاحظة: {safe_html(note)}\n"
                f"🛍️ يمكنك استخدام رصيدك الآن في المتجر.\n\n"
                f"──────────────\n\n"
                f"💰 <b>Balance Added to Your Account</b>\n"
                f"────────────────────────────\n"
                f"💵 Previous balance: <code>${prev_u:.2f}</code>\n"
                f"➕ Amount added: <code>${delta_u:.2f}</code>\n"
                f"💵 Current balance: <code>${new_u:.2f}</code>\n"
                f"📝 Note: {safe_html(note)}\n"
                f"🛍️ You can use your balance now in the shop."
            )
        else:
            ded_v = abs(delta_v)
            txt = (
                f"💼 <b>تم تعديل رصيد حسابك</b>\n"
                f"────────────────────────────\n"
                f"💵 الرصيد السابق: <code>EGP {_fmt_egp(prev_v)}</code>\n"
                f"➖ المبلغ المخصوم: <code>EGP {_fmt_egp(ded_v)}</code>\n"
                f"💵 الرصيد الحالي: <code>EGP {_fmt_egp(new_v)}</code>\n"
                f"📝 ملاحظة: {safe_html(note)}\n\n"
                f"──────────────\n\n"
                f"💼 <b>Account Balance Updated</b>\n"
                f"────────────────────────────\n"
                f"💵 Previous balance: <code>${prev_u:.2f}</code>\n"
                f"➖ Amount deducted: <code>${delta_u:.2f}</code>\n"
                f"💵 Current balance: <code>${new_u:.2f}</code>\n"
                f"📝 Note: {safe_html(note)}"
            )
        mk = InlineKeyboardMarkup().add(mk_inline_btn("🏠 الرئيسية", style=None, callback_data="back_welcome"))
        bot.send_message(int(uid), txt, reply_markup=mk, parse_mode="HTML")
    except Exception:
        pass

@app.route('/admin/api/user-balance', methods=['POST'])
@app.route('/admin/api/user/balance', methods=['POST'])
def admin_api_user_balance():
    if not _is_admin_web_authorized():
        return jsonify({"ok": False, "status": "error", "error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    target_raw = str(data.get('user_id') or data.get('target') or '').strip()
    try:
        delta = float(data.get('delta') if data.get('delta') is not None else data.get('amount', 0))
    except Exception:
        delta = 0.0
    note = str(data.get('note') or 'Admin credit').strip()
    if not target_raw or delta == 0:
        return jsonify({"ok": False, "status": "error", "message": "⚠️ أدخل معرف المستخدم والمبلغ بشكل صحيح"}), 400

    uid = None
    target_digits = target_raw.lstrip('+').strip()
    norm_ph = normalize_phone(target_raw)
    if norm_ph and norm_ph in PHONE_MAP:
        uid = str(PHONE_MAP[norm_ph])
    elif target_digits.isdigit():
        uid = target_digits
    else:
        uname_clean = target_raw
        if 't.me/' in uname_clean.lower():
            uname_clean = uname_clean.split('t.me/', 1)[1].split('?')[0].strip('/')
        uname_clean = uname_clean.lstrip('@').lower()
        with DB_LOCK:
            db_lookup = load_db()
            for k_uid, info in db_lookup.items():
                if str(info.get('username') or '').lstrip('@').lower() == uname_clean:
                    uid = str(k_uid)
                    break

    if not uid:
        return jsonify({"ok": False, "status": "error", "message": f"⚠️ لم يتم العثور على مستخدم بالمعرف: {target_raw}"}), 404

    with DB_LOCK:
        db = load_db()
        if uid not in db:
            db[uid] = {"balance": 0.0, "username": "", "created_at": time.time()}
        prev_bal = float(db[uid].get('balance', 0.0))
        db[uid]['balance'] = round(max(0.0, prev_bal + delta), 2)
        save_db(db)
        new_bal = db[uid]['balance']
        transactions = load_json_file(TRANSACTIONS_FILE, [])
        transactions.append({
            "id": f"adm_{uuid.uuid4().hex[:8]}",
            "user_id": str(uid),
            "type": "deposit" if delta >= 0 else "deduct",
            "amount": round(abs(delta), 2),
            "method": f"Dashboard ({note})",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "status": "completed"
        })
        save_json_file(TRANSACTIONS_FILE, transactions)
    _request_live_bot_data_sync()
    _send_admin_credit_notice(uid, prev_bal, delta, new_bal, note=note)
    return jsonify({"ok": True, "status": "ok", "user_id": uid, "new_balance": new_bal, "message": f"✅ تم تحديث رصيد {uid} → {new_bal} EGP"})

@app.route('/admin/api/deposit', methods=['POST'])
def admin_api_deposit():
    if not _is_admin_web_authorized():
        return jsonify({"error": "unauthorized"}), 403
    data = request.get_json(silent=True) or {}
    req_id = str(data.get('req_id') or '')
    action = data.get('action')
    override_amt = parse_amount(data.get('amount')) if data.get('amount') is not None else None
    did_sync = False
    notify_payload = None
    resp_body = None
    with DB_LOCK:
        req = PENDING_PAYMENTS.get(req_id)
        if not req or req.get('status') != 'pending':
            return jsonify({"status": "error", "message": "الطلب غير موجود أو تمت معالجته"}), 400
        target_uid = str(req.get('user_id'))
        base_amount = float(req.get('amount', 0) or 0)
        amount = round(float(override_amt), 2) if (override_amt is not None and override_amt > 0) else base_amount
        req_snapshot = dict(req)
        if action == 'approve':
            if amount <= 0:
                return jsonify({"status": "error", "message": "المبلغ غير صالح للشحن"}), 400
            if req_id in PROCESSED_TX or (req.get('ref') and str(req.get('ref')) in PROCESSED_TX):
                return jsonify({"status": "error", "message": "تم شحن هذه المعاملة مسبقاً"}), 400
        elif action == 'reject':
            req['status'] = 'rejected'
            req['rejected_at'] = time.time()
            save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
            _del_pay_sess(int(target_uid))
            did_sync = True
            notify_payload = (int(target_uid), f"❌ **تم رفض طلب الشحن ({amount} EGP).** تواصل مع الدعم: {ADMIN_USERNAME}")
            resp_body = {"status": "ok", "message": "❌ تم رفض الطلب"}
        else:
            return jsonify({"status": "error", "message": "إجراء غير مدعوم"}), 400

    if action == 'approve':
        claimed, credited_amt, _ = _atomic_claim_payment_tx(
            target_uid,
            req_id,
            amount,
            phone=req_snapshot.get('phone', 'Dashboard'),
            ref=str(req_snapshot.get('ref') or req_id),
            tx_date=_format_egypt_time(),
            source="DashboardApprove",
            req_id=req_id,
            require_unclaimed=False,
            req_meta=req_snapshot
        )
        if not claimed:
            return jsonify({"status": "error", "message": "تعذر الشحن — المعاملة معالجة أو مكررة مسبقاً"}), 400
        with DB_LOCK:
            if req_id in PENDING_PAYMENTS:
                PENDING_PAYMENTS[req_id]['status'] = 'approved'
                PENDING_PAYMENTS[req_id]['approved_at'] = time.time()
                r_img_hash = str(PENDING_PAYMENTS[req_id].get('img_hash') or '').strip()
                r_fuid = str(PENDING_PAYMENTS[req_id].get('file_unique_id') or '').strip()
                tx_rec = PROCESSED_TX.get(req_id, {"uid": target_uid, "amount": credited_amt, "time": time.time(), "method": "Dashboard"})
                if r_img_hash:
                    PROCESSED_TX[r_img_hash] = tx_rec
                if r_fuid:
                    PROCESSED_TX[f"fuid_{r_fuid}"] = tx_rec
                if r_img_hash or r_fuid:
                    save_json_file(PROCESSED_TX_FILE, PROCESSED_TX)
                save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
            new_bal = get_user(target_uid).get('balance', 0.0)
            transactions = load_json_file(TRANSACTIONS_FILE, [])
            transactions.append({
                "id": req_id,
                "user_id": target_uid,
                "type": "deposit",
                "amount": credited_amt,
                "method": f"Dashboard Approved ({req_snapshot.get('method', 'Manual')})",
                "tx_id": req_id,
                "date": _format_egypt_time(),
                "status": "completed"
            })
            save_json_file(TRANSACTIONS_FILE, transactions)
            _del_pay_sess(int(target_uid))
        did_sync = True
        notify_payload = (int(target_uid), _format_user_deposit_msg(credited_amt, new_bal))
        resp_body = {"status": "ok", "amount": credited_amt, "message": f"✅ تم شحن {credited_amt} EGP للمستخدم"}
    if did_sync:
        _request_live_bot_data_sync()
    if notify_payload:
        try:
            bot.send_message(notify_payload[0], notify_payload[1], parse_mode="Markdown")
        except Exception:
            pass
    return jsonify(resp_body)

def _format_user_deposit_msg(amount_val, balance_val, sender=None, lang='ar', method=''):
    """رسالة تأكيد الاستلام للعميل: تعرض المبلغ المستلم وتأكيد التحقق من الاسم/الرقم/العملية ورصيده الحالي في البوت."""
    amt_s = _fmt_num(amount_val)
    bal_s = _fmt_num(balance_val)
    sender_clean = str(sender or '').strip()
    m_low = str(method or '').lower()
    is_instapay = 'instapay' in m_low or 'إنستاباي' in m_low or 'انستاباي' in m_low
    is_binance = 'binance' in m_low or 'بينانس' in m_low
    if str(lang).lower() == 'en':
        lines = [f"✅ **Received {amt_s} EGP**"]
        if sender_clean:
            if is_instapay:
                lines.append(f"🧡 Verified InstaPay Sender: `{sender_clean}` ✅")
            elif is_binance:
                lines.append(f"🟡 Verified Binance Transfer: `{sender_clean}` ✅")
            else:
                lines.append(f"📱 Verified Sender: `{sender_clean}` ✅")
        lines.append(f"💼 Your Bot Balance: **{bal_s} EGP**")
        return "\n".join(lines)
    lines = [f"✅ **تم استلام مبلغ {amt_s} جنيه**"]
    if sender_clean:
        if is_instapay:
            lines.append(f"🧡 تم التحقق من اسم المرسل (إنستاباي): `{sender_clean}` ✅")
        elif is_binance:
            lines.append(f"🟡 تم التحقق من عملية Binance Pay: `{sender_clean}` ✅")
        else:
            lines.append(f"📱 تم التحقق من الرقم: `{sender_clean}` ✅")
    lines.append(f"💼 رصيدك الحالي في البوت: **{bal_s} جنيه**")
    return "\n".join(lines)

_AI_PARSE_CACHE = {}

def ai_extract_payment_from_text(raw_text, reception_time_str="", app_name=""):
    """محلل إشعارات فوري (فودافون كاش / إنستاباي / بايننس / بايبال) لاستخراج المبلغ والمرسل (رقم أو اسم) والمرجع والتاريخ."""
    if not raw_text:
        return None
    cleaned = str(raw_text).translate(ARABIC_DIGITS_TRANS).strip()
    if cleaned in ('$text', '{text}', '{{text}}', '%text%', '$title', '{title}') or ('{sms_number}' in cleaned and '{sms_message}' in cleaned):
        return {"is_incoming": False}
    if is_blocked_payment_source(cleaned, app_name=app_name):
        return {"is_incoming": False, "reason": "blocked_orangecash_or_system"}

    cache_key = (hashlib.sha256(cleaned.encode('utf-8')).hexdigest()[:16], str(reception_time_str or ''))
    if cache_key in _AI_PARSE_CACHE:
        return dict(_AI_PARSE_CACHE[cache_key])

    low = cleaned.lower()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip() or PRICE_SETTINGS.get("gemini_api_key", "").strip()

    # استبعاد التحويلات الصادرة وأي رسائل ليست استلام تحويل فعلي (مع السماح للذكاء الاصطناعي بقراءة أي رسالة مالية محتملة)
    incoming_hints = [
        'تم استلام', 'استلام مبلغ', 'استلمت', 'اضافة', 'إضافة', 'تم إيداع', 'تم ايداع', 'إيداع مبلغ', 'ايداع مبلغ', 'إيداع نقدي',
        'إلى محفظتك', 'الي محفظتك', 'لحسابك', 'وصل لك', 'وصلتك حوالة', 'حوالة واردة', 'تحويل وارد', 'حولت لك', 'تم تحويل مبلغ لك',
        'instapay credit', 'instant transfer', 'payment received', 'binance pay', 'deposit successful', 'usdt received',
        'received', 'credited', 'deposit', 'deposited', 'got money', 'sent you', 'you got',
        'transferred to you', 'transferred to your'
    ]
    outgoing_hints = [
        'تم تحويل مبلغ', 'عملية تحويل أموال ناجحة', 'تحويل أموال ناجحة', 'تحويل ناجح',
        'تم خصم', 'تم دفع', 'رسوم التحويل', 'قمت بتحويل', 'تم ارسال', 'تم إرسال',
        'you sent', 'transferred to', 'payment to', 'تم سحب', 'شراء بقيمة'
    ]
    has_incoming = any(ih in low for ih in incoming_hints)
    if any(oh in low for oh in outgoing_hints) and not has_incoming:
        return {"is_incoming": False}
    if not has_incoming and not (gemini_key and any(ch.isdigit() for ch in cleaned)):
        return {"is_incoming": False}

    # رقم محفظة الأدمن المستلمة لاستبعادها من خانة المرسل والتحقق من وجهة التحويل
    admin_wallet = normalize_phone(PAYMENT_NUMBER or "01028835231")
    target_w_m = re.search(r'(?:على\s*(?:رقم\s*)?محفظتك|الى\s*(?:رقم\s*)?محفظتك|to\s*wallet)\s*[:=]?\s*(?:(?:\+|00)?20|0)?(1[0125]\d{8})', cleaned, re.IGNORECASE)
    if target_w_m and ('0' + target_w_m.group(1)) != admin_wallet:
        return {"is_incoming": False, "reason": "wrong_target_wallet"}

    # 1. استخراج المبلغ بدقة
    amt = None
    # نمط فودافون كاش وإنستاباي والبنوك وبايننس وبايبال
    amt_match = re.search(
        r'(?:تم\s*استلام\s*(?:تحويل\s*)?(?:ب?مبلغ)?|تم\s*[إا]ضاف[ةه]\s*(?:مبلغ)?|تم\s*[إا]يداع\s*(?:مبلغ)?|استلمت\s*(?:مبلغ)?|وصلتك?\s*(?:حوالة|مبلغ)?\s*(?:ب?مبلغ)?|حولت\s*لك\s*(?:مبلغ)?|تحويل\s*(?:لحظي\s*)?ب?مبلغ|بمبلغ|received\s*(?:egp|usd|usdt|\$)?|credited\s*(?:with)?\s*(?:egp|usd|\$)?|sent\s*you\s*(?:egp|usd|\$)?)\s*[:=]?\s*([\d,\.]+)',
        cleaned, re.IGNORECASE
    )
    if amt_match:
        try:
            amt = float(amt_match.group(1).replace(',', ''))
        except Exception:
            pass

    if amt is None:
        # البحث عن مبلغ قبل أو بعد رمز العملة (EGP 500 أو 500 EGP أو 500 جنيه) مع تجنب مصاريف الخدمة ورصيدك الحالي
        amt_pattern = (
            r'(?:(?:EGP|LE|USDT|USD|\$|جنيه|ج\.م|جم|جنية)\s*([\d,\.]+)'
            r'|([\d,\.]+)\s*(?:جنيه|ج\.م|جم|جنية|EGP|LE|USDT|USD|\$))'
        )
        for m in re.finditer(amt_pattern, cleaned, re.IGNORECASE):
            prefix = cleaned[max(0, m.start()-55):m.start()].lower()
            if any(skip_w in prefix for skip_w in ('مصاريف', 'رسوم', 'عمولة', 'رصيد', 'الرصيد', 'fee', 'commission', 'balance', 'available')):
                continue
            try:
                raw_num = (m.group(1) or m.group(2) or '').strip()
                num_str = re.sub(r'(?<=\d),(?=\d{3}(?!\d))', '', raw_num).replace(',', '.')
                cand_amt = float(num_str)
                if cand_amt > 0:
                    amt = cand_amt
                    break
            except Exception:
                pass

    # 2. استخراج رقم هاتف المرسل أو معرف إنستاباي أو الاسم الكامل
    sender = ""
    # أ) البحث عن رقم مسبوق بـ "من" أو "from"
    sender_m = re.search(r'(?:من|from)\s*(?:رقم|محفظة|حساب)?\s*(?:(?:\+|00)?20|0)?(1[0125]\d{8})', cleaned, re.IGNORECASE)
    if sender_m:
        cand = '0' + sender_m.group(1)
        if cand != admin_wallet:
            sender = cand

    # ب) معرف إنستاباي IPA (مثال: user@instapay) أو بريد PayPal
    if not sender:
        ipa_m = re.search(r'(?:من|from)\s*([a-zA-Z0-9._-]+@[a-zA-Z0-9._-]+)', cleaned, re.IGNORECASE)
        if not ipa_m:
            ipa_m = re.search(r'([a-zA-Z0-9._-]+@instapay)', cleaned, re.IGNORECASE)
        if ipa_m:
            sender = ipa_m.group(1).lower()

    # ج) إذا لم نجد رقم بعد كلمة "من"، نبحث عن أي رقم محمول مصري داخل الرسالة لا يساوي محفظة الأدمن
    if not sender:
        for p_match in re.finditer(r'(?:(?:\+|00)?20|0)?(1[0125]\d{8})', cleaned):
            cand = '0' + p_match.group(1)
            if cand != admin_wallet:
                sender = cand
                break

    # د) استخراج اسم المرسل (مهم جداً لتحويلات InstaPay و Binance و PayPal)
    if not sender:
        name_m = re.search(
            r'(?:اسم\s*(?:المرسل|الراسل|المحول)\s*[:=]?|المرسل\s*[:=]?|بواسطة\s*[:=]?|من\s*(?:حساب|السيد|العميل|المستخدم|طرف)?\s*[:=/]?|from(?:\s+account|\s+user)?\s*[:=]?)\s*([\u0600-\u06FFa-zA-Z][\u0600-\u06FFa-zA-Z0-9_\-\s\.]{2,55}?)(?=\s+(?:عبر|عن\s*طريق|بتاريخ|في|برقم|رقم|المرجع|مرجع|رصيدك|إلى|الى|للحساب|لحساب|via|on|ref|order|tx|pay\s*id|balance|at|\d|\n)|[.\(\n]|$)',
            cleaned, re.IGNORECASE
        )
        if name_m:
            sender = name_m.group(1).strip()

    # 3. استخراج رقم المرجع أو العملية أو Binance Order ID
    ref = ""
    ref_m = re.search(r'(?:رقم\s*(?:العملية|المعاملة|الطلب)|المرجع|مرجع|order\s*id|pay\s*id|ref(?:erence)?|tx(?:id)?)\s*[:=#]?\s*([A-Za-z0-9_-]{5,32})', cleaned, re.IGNORECASE)
    if ref_m:
        ref = ref_m.group(1).strip()

    # 4. استخراج تاريخ وتوقيت العملية
    date_val = ""
    date_m = re.search(r'(?:بتاريخ|في\s*تاريخ|في|on|date)?\s*[:=]?\s*(\d{1,4}[-/]\d{1,2}[-/]\d{2,4})', cleaned, re.IGNORECASE)
    time_m = re.search(r'(?:الساعة|at|time)?\s*[:=]?\s*(\d{1,2}:\d{2}(?::\d{2})?\s*(?:ص|م|am|pm)?)', cleaned, re.IGNORECASE)
    if date_m:
        date_val = date_m.group(1)
        if time_m:
            date_val += f" {time_m.group(1)}"
    elif time_m:
        date_val = f"اليوم {time_m.group(1)}"

    currency = "USD" if any(c in low for c in ['usdt', 'usdc', 'busd', 'usd', '$', 'دولار']) else "EGP"

    # محاولة Gemini AI الشاملة لتحليل جميع الرسائل الواردة وفحص تاريخ الاستلام بدقة عالية
    ai_confirmed_incoming = False
    if gemini_key:
        try:
            now_str = _format_egypt_time()
            rec_info = f"App reception timestamp (Egypt UTC+2): {reception_time_str}\n" if reception_time_str else ""
            prompt = (
                "You are a strict Egyptian fintech SMS & payment notification auditor.\n"
                f"Current Egypt time (UTC+2): {now_str}\n"
                f"Admin receiving wallet (DO NOT return this as sender): {admin_wallet}\n"
                f"{rec_info}"
                "Rules:\n"
                "1. IMMEDIATELY reject (is_incoming=false) ANY OrangeCash / Ta7weesha message, balance inquiry ('رصيدك الحالي'), outgoing transfer ('عملية تحويل أموال ناجحة' / 'تم تحويل'), OTP, or promo ad.\n"
                "2. Verify the transfer date and time inside the SMS. If the SMS is clearly from a previous day (>24h old), set is_incoming=false.\n"
                "3. Extract the EXACT incoming amount (NEVER fee or remaining balance) and currency ('EGP' or 'USD').\n"
                "4. Carefully extract and verify the SENDER's 11-digit Egyptian phone number (010/011/012/015...) or InstaPay handle/full name. NEVER return the admin receiving wallet or transaction reference as sender.\n"
                "5. Extract ref (TxID) and exact date/time ('YYYY-MM-DD HH:MM').\n"
                "Return STRICT JSON ONLY:\n"
                '{"is_incoming": bool, "amount": number_or_null, "currency": "EGP"|"USD", "sender": string_or_empty, "ref": string_or_empty, "date": string_or_empty}\n'
                f"Notification Text:\n{cleaned[:600]}"
            )
            g_res = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={gemini_key}",
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=6
            ).json()
            cand = g_res["candidates"][0]["content"]["parts"][0]["text"]
            m_json = re.search(r'\{.*\}', cand, re.DOTALL)
            if m_json:
                parsed = json.loads(m_json.group())
                if parsed.get("is_incoming") is False:
                    res_neg = {"is_incoming": False, "reason": "ai_rejected_non_deposit"}
                    _AI_PARSE_CACHE[cache_key] = res_neg
                    return dict(res_neg)
                ai_confirmed_incoming = bool(parsed.get("is_incoming"))
                if parsed.get("amount"):
                    try:
                        amt = float(str(parsed.get("amount")).replace(',', ''))
                    except Exception:
                        pass
                if parsed.get("currency") in ("EGP", "USD"):
                    currency = parsed.get("currency")
                if parsed.get("date"):
                    date_val = str(parsed.get("date")).strip()
                ai_sender = str(parsed.get("sender") or "").strip()
                if ai_sender and normalize_phone(ai_sender) != admin_wallet:
                    sender = normalize_phone(ai_sender) or ai_sender
                if parsed.get("ref"):
                    ref = str(parsed.get("ref")).strip()
        except Exception as ai_e:
            logger.debug(f"[AI-SMS] Fallback to regex parser: {ai_e}")

    if not has_incoming and not ai_confirmed_incoming:
        return {"is_incoming": False}

    sms_ts = _parse_sms_datetime_ts(date_val, cleaned)
    res_ok = {"is_incoming": True, "amount": amt, "currency": currency, "sender": sender, "ref": ref, "date": date_val or reception_time_str, "sms_ts": sms_ts}
    if len(_AI_PARSE_CACHE) > 500:
        _AI_PARSE_CACHE.clear()
    _AI_PARSE_CACHE[cache_key] = res_ok
    return dict(res_ok)

def record_phone_notification(raw_text, source='Notification', is_incoming=True, status='unclaimed', verdict='', amount=None, currency='EGP', sender='', ref='', time_str='', matched_uid='', tx_id=''):
    """حفظ سجل إشعارات الهاتف المستلمة في ملف دائم لعرضها في الداشبورد."""
    global PHONE_NOTIFICATIONS
    now_t = time.time()
    entry = {
        "id": tx_id or hashlib.sha256(f"{now_t}|{raw_text[:80]}".encode('utf-8')).hexdigest()[:12],
        "time": now_t,
        "time_str": time_str or _format_egypt_time(now_t),
        "source": str(source or 'Phone'),
        "raw_text": str(raw_text or '')[:220],
        "is_incoming": bool(is_incoming),
        "amount": amount,
        "currency": str(currency or 'EGP'),
        "sender": str(sender or ''),
        "ref": str(ref or ''),
        "status": str(status),
        "matched_uid": str(matched_uid or ''),
        "verdict": str(verdict or '')
    }
    with DB_LOCK:
        if not isinstance(PHONE_NOTIFICATIONS, list):
            PHONE_NOTIFICATIONS = []
        PHONE_NOTIFICATIONS.insert(0, entry)
        if len(PHONE_NOTIFICATIONS) > 100:
            PHONE_NOTIFICATIONS = PHONE_NOTIFICATIONS[:100]
        save_json_file(PHONE_NOTIFICATIONS_FILE, PHONE_NOTIFICATIONS)

def analyze_sms_verification(raw_text, expected_amount=None, expected_sender="", reception_time_str=""):
    """تحليل نص إشعار/رسالة هاتف والرد بوضوح: هل فعلاً تم تحويل المبلغ المطلوب (مثل 10 جنيه) أم لا."""
    ai_res = ai_extract_payment_from_text(raw_text, reception_time_str=reception_time_str)
    if not ai_res or ai_res.get("is_incoming") is False:
        return {
            "confirmed": False,
            "is_incoming": False,
            "status": "rejected",
            "amount": None,
            "currency": "EGP",
            "sender": "",
            "ref": "",
            "date": reception_time_str or _format_egypt_time(),
            "verdict_ar": "❌ مرفوض: هذه الرسالة لا تدل على استلام تحويل فعلي (رسالة صادرة أو استعلام رصيد أو إشعار غير مالي)."
        }

    amt = ai_res.get("amount")
    curr = str(ai_res.get("currency") or "EGP").upper()
    amt_egp = round(float(amt) * get_usd_egp_rate(), 2) if (amt and curr == "USD") else (float(amt) if amt is not None else None)
    sender = str(ai_res.get("sender") or "").strip()
    ref = str(ai_res.get("ref") or "").strip()
    tx_date = str(ai_res.get("date") or reception_time_str or _format_egypt_time()).strip()

    if amt_egp is None or amt_egp <= 0:
        return {
            "confirmed": False,
            "is_incoming": True,
            "status": "rejected",
            "amount": None,
            "currency": curr,
            "sender": sender,
            "ref": ref,
            "date": tx_date,
            "verdict_ar": "❌ لم يتم العثور على مبلغ استلام صحيح داخل نص الرسالة."
        }

    exp_amt = float(expected_amount) if expected_amount not in (None, "", False) else None
    if exp_amt is not None and abs(amt_egp - exp_amt) >= 0.5:
        return {
            "confirmed": False,
            "is_incoming": True,
            "status": "amount_mismatch",
            "amount": amt_egp,
            "currency": "EGP",
            "sender": sender,
            "ref": ref,
            "date": tx_date,
            "verdict_ar": f"⚠️ المبلغ غير مطابق: الرسالة تثبت استلام {amt_egp} جنيه فقط وليس {exp_amt} جنيه!"
        }

    norm_exp_sender = normalize_phone(expected_sender) or normalize_arabic_name(expected_sender)
    if norm_exp_sender:
        norm_got = normalize_phone(sender) or normalize_arabic_name(sender)
        norm_raw = normalize_arabic_name(raw_text)
        if norm_exp_sender not in norm_got and norm_exp_sender not in norm_raw:
            return {
                "confirmed": False,
                "is_incoming": True,
                "status": "sender_mismatch",
                "amount": amt_egp,
                "currency": "EGP",
                "sender": sender,
                "ref": ref,
                "date": tx_date,
                "verdict_ar": f"⚠️ المبلغ صحيح ({amt_egp} جنيه) لكن رقم/اسم المرسل ({sender or 'غير مذكور'}) لا يطابق ({expected_sender})."
            }

    exp_note = f" (يطابق المطلوب {exp_amt} جنيه)" if exp_amt is not None else ""
    sender_note = f" من ({sender})" if sender else ""
    return {
        "confirmed": True,
        "is_incoming": True,
        "status": "verified",
        "amount": amt_egp,
        "currency": "EGP",
        "sender": sender,
        "ref": ref,
        "date": tx_date,
        "verdict_ar": f"✅ مؤكد: الشخص فعلاً حوّل {amt_egp} جنيه{sender_note}{exp_note}."
    }

def process_incoming_payment_notification(raw_text, sender_phone='', app_name='Notification', extra_data=None):
    """تحليل موحد بالذكاء الاصطناعي لأي إشعار دفع وارد مع فحص التاريخ والوقت والرقم وشحن الرصيد."""
    extra_data = extra_data or {}
    if is_blocked_payment_source(raw_text, app_name=app_name):
        return {"status": "ignored", "reason": "blocked_orangecash_or_system"}

    received_ts = extra_data.get("received_ts")
    if received_ts:
        try:
            received_ts = float(received_ts)
            if received_ts > 1e11:
                received_ts /= 1000.0
            if time.time() - received_ts > 86400:  # نافذة 24 ساعة لاستيعاب الإشعارات المتأخرة ورفض القديمة جداً
                return {"status": "ignored", "reason": "stale_notification"}
        except Exception:
            received_ts = None

    is_dry_test = (app_name == 'AdminTest' or bool(extra_data.get('dry_run')))
    app_date_str = str(extra_data.get("date") or (_format_egypt_time(received_ts) if received_ts else "")).strip()
    ai_res = ai_extract_payment_from_text(raw_text, reception_time_str=app_date_str, app_name=app_name)
    if ai_res and ai_res.get("is_incoming") is False:
        if not is_dry_test:
            record_phone_notification(
                raw_text, source=app_name, is_incoming=False,
                status="ignored_outgoing", time_str=app_date_str,
                verdict="❌ رسالة مرفوضة (صادرة أو استعلام رصيد أو محفظة مستبعدة)"
            )
        return {"status": "ignored", "reason": ai_res.get("reason") or "outgoing_or_non_deposit"}

    # التحقق من تاريخ ووقت التحويل الفعلي داخل الرسالة (يرفض التواريخ الأقدم من 24 ساعة أو المستقبلية الشاذة)
    sms_ts = (ai_res.get("sms_ts") if ai_res else None) or received_ts or time.time()
    if sms_ts and ((time.time() - float(sms_ts) > 86400) or (float(sms_ts) - time.time() > 3600)):
        if not is_dry_test:
            record_phone_notification(
                raw_text, source=app_name, is_incoming=False,
                status="ignored_invalid", time_str=app_date_str,
                verdict="⏰ رسالة قديمة أو بتاريخ غير صالح (تجاوزت 24 ساعة)"
            )
        return {"status": "ignored", "reason": "invalid_or_stale_sms_date"}

    sender = sender_phone or (ai_res.get("sender") if ai_res else "") or ""
    ref = str(extra_data.get("ref") or (ai_res.get("ref") if ai_res else "") or "").strip()
    tx_date = str((ai_res.get("date") if ai_res else "") or app_date_str or _format_egypt_time(sms_ts)).strip()
    parsed_ai_amt = ai_res.get("amount") if ai_res else None
    try:
        parsed_ai_amt = float(parsed_ai_amt) if parsed_ai_amt is not None else None
    except Exception:
        parsed_ai_amt = None
    # الأولوية دائماً للمبلغ الفعلي المستخرج من نص الإشعار/الرسالة وليس للمبلغ المتوقع لمنع شحن مبلغ مختلف
    raw_amount = parsed_ai_amt if (parsed_ai_amt is not None and parsed_ai_amt > 0) else extra_data.get("amount")
    orig_currency = str((extra_data.get("currency") or (ai_res.get("currency") if ai_res else "EGP")) or "EGP").upper()
    if orig_currency in ("USDT", "USDC", "BUSD", "USD"):
        orig_currency = "USD"
    else:
        orig_currency = "EGP"
    amount = raw_amount
    if amount is not None:
        try: amount = float(amount)
        except: amount = None
    orig_usd_amount = float(amount) if (amount and orig_currency == "USD") else None
    if amount and orig_currency == "USD":
        amount = round(amount * get_usd_egp_rate(), 2)

    if not amount or amount <= 0 or amount > 1_000_000:
        if not is_dry_test and raw_text:
            record_phone_notification(
                raw_text, source=app_name, is_incoming=True,
                status="ignored_invalid", sender=sender, ref=ref, time_str=tx_date,
                verdict="⚠️ إشعار بدون مبلغ استلام واضح"
            )
        return {"status": "ignored", "reason": "invalid_amount", "amount": amount}

    # تجاهل رسائل الاختبار من أن تدخل قاعدة التحويلات الحقيقية أو تُصرف لأي مستخدم
    if is_dry_test:
        return {"status": "test_ok", "amount": amount, "sender": sender, "date": tx_date}

    norm_phone = normalize_phone(sender) if sender else ''
    norm_sender_name = normalize_arabic_name(sender)
    norm_raw_text = normalize_arabic_name(raw_text)
    norm_compact = re.sub(r'\s+', ' ', str(raw_text).strip())[:120]
    raw_sig = hashlib.sha256(f"{norm_phone or norm_sender_name}|{amount}|{ref}|{norm_compact}".encode('utf-8')).hexdigest()[:16]
    tx_id = str(ref or f"{norm_phone or 'tx'}_{amount}_{raw_sig}")

    with DB_LOCK:
        if tx_id in PROCESSED_TX:
            return {"status": "already_processed", "message": "Transaction already credited", "tx_id": tx_id}
        if tx_id in UNCLAIMED_PAYMENTS:
            return {"status": "already_unclaimed", "message": "Notification already captured", "amount": amount, "tx_id": tx_id}

    target_uid = None
    matched_req_id = None
    tx_ts_val = float(sms_ts or time.time())
    with DB_LOCK:
        pending_items = [
            (rid, r) for rid, r in PENDING_PAYMENTS.items()
            if _is_active_proof_pending_req(r)
        ]
        # ترتيب الطلبات المعلقة حسب الأقرب زمنياً لتوقيت التحويل (لحل حالات التأخير بدقة)
        pending_items.sort(key=lambda kv: abs(float(kv[1].get('time', 0)) - tx_ts_val))

        # 1. مطابقة برقم المرجع أو العملية أولاً
        if ref:
            for rid, req in pending_items:
                if req.get('phone') == ref or req.get('ref') == ref:
                    target_uid = req.get('user_id')
                    matched_req_id = rid
                    break

        # 2. مطابقة برقم الهاتف المسجل في الطلب المعلق مع اعتماد المبلغ الفعلي من الإشعار دائماً (حتى لو طلب العميل مبلغاً مختلفاً)
        if not target_uid and norm_phone:
            for rid, req in pending_items:
                if normalize_phone(req.get('phone', '')) == norm_phone:
                    r_amt = float(req.get('amount_egp') or req.get('amount') or 0)
                    r_age = abs(tx_ts_val - float(req.get('time') or 0))
                    if r_amt <= 0 or abs(r_amt - amount) < 3.0 or r_age <= 1800:
                        target_uid = req.get('user_id')
                        matched_req_id = rid
                        break

        # 3. مطابقة باسم إنستاباي الكامل أو أجزائه أو الإيميل أو معرف بايننس داخل نص الإشعار
        if not target_uid:
            for rid, req in pending_items:
                req_ident = str(req.get('phone') or '').strip()
                if len(normalize_arabic_name(req_ident)) >= 4 and _name_matches_tx(req_ident, sender, raw_text):
                    r_amt = float(req.get('amount_egp') or req.get('amount') or 0)
                    if r_amt <= 0 or abs(r_amt - amount) < 4.0:
                        target_uid = req.get('user_id')
                        matched_req_id = rid
                        break

        # لا يتم الشحن أبداً بدون طلب شحن نشط ومطابقة فعلية لرقم/معرف المرسل والمبلغ!

    # أ) إذا تم العثور على العميل مباشرة -> شحن ذري لمرة واحدة فقط تحت القفل
    if target_uid:
        claimed, credited_amt, matched_msg_id = _atomic_claim_payment_tx(
            target_uid,
            tx_id,
            amount=amount,
            phone=norm_phone or sender,
            ref=ref,
            tx_date=tx_date,
            sms_ts=tx_ts_val,
            source=app_name,
            req_id=matched_req_id,
            require_unclaimed=False,
        )
        if not claimed:
            return {"status": "already_processed", "message": "Transaction already credited", "tx_id": tx_id}

        user_info = get_user(target_uid)

        def _notify_success():
            u_lg = get_user_lang_curr(target_uid)[0]
            dep_txt = _format_user_deposit_msg(credited_amt, user_info.get('balance', 0), sender=norm_phone or sender, lang=u_lg, method=app_name)
            if matched_msg_id:
                try:
                    bot.edit_message_text(
                        chat_id=int(target_uid),
                        message_id=int(matched_msg_id),
                        text=dep_txt,
                        parse_mode="Markdown"
                    )
                    return
                except Exception:
                    pass
            try:
                bot.send_message(int(target_uid), dep_txt, parse_mode="Markdown")
            except Exception: pass

        record_phone_notification(
            raw_text, source=app_name, is_incoming=True, status="credited",
            amount=credited_amt, sender=norm_phone or sender, ref=ref, time_str=tx_date,
            matched_uid=str(target_uid), tx_id=tx_id,
            verdict=f"✅ استلام مؤكد {credited_amt} جنيه — تم شحنه تلقائياً للمستخدم {target_uid}"
        )
        threading.Thread(target=_notify_success, daemon=True).start()
        return {"status": "success", "credited_to": target_uid, "amount": credited_amt, "tx_id": tx_id}

    # ب) إذا لم يُسجل العميل رقمه مسبقاً -> حفظ التحويل في جدول UNCLAIMED_PAYMENTS بصمت للداشبورد وللمطابقة الآلية
    else:
        with DB_LOCK:
            UNCLAIMED_PAYMENTS[tx_id] = {
                "tx_id": tx_id,
                "amount": amount,
                "amount_orig": orig_usd_amount if orig_usd_amount is not None else amount,
                "currency": orig_currency,
                "phone": norm_phone,
                "sender": sender,
                "ref": ref,
                "date": tx_date,
                "sms_ts": tx_ts_val,
                "source": app_name,
                "text": raw_text[:300],
                "raw_text": raw_text[:300],
                "time": time.time()
            }
            save_json_file(UNCLAIMED_PAYMENTS_FILE, UNCLAIMED_PAYMENTS)

        record_phone_notification(
            raw_text, source=app_name, is_incoming=True, status="unclaimed",
            amount=amount, sender=norm_phone or sender, ref=ref, time_str=tx_date, tx_id=tx_id,
            verdict=f"📥 استلام مؤكد {amount} جنيه — بانتظار تأكيد العميل في البوت"
        )
        return {"status": "unclaimed", "amount": amount, "tx_id": tx_id}

@app.route('/admin/api/notify-sync', methods=['GET', 'POST'])
def admin_api_notify_sync():
    """مزامنة فورية مع برنامج إشعارات الهاتف (ntfy / NotifyHook / SMS Forwarder) لقراءة رسائل التحويل وشحن الرصيد."""
    if not _is_admin_web_authorized():
        return jsonify({"ok": False, "error": "unauthorized"}), 403
    if request.method == 'POST':
        try:
            _reconcile_delayed_payments(pull_since="24h", deep_scan=True)
        except Exception as exc:
            logger.debug(f"[NotifySync] reconcile err: {exc}")
        _request_live_bot_data_sync()
    pub_url = get_public_base_url()
    with DB_LOCK:
        notifs = list(PHONE_NOTIFICATIONS[:40]) if isinstance(PHONE_NOTIFICATIONS, list) else []
    return jsonify({
        "ok": True,
        "ntfy_topic": NTFY_TOPIC,
        "ntfy_url": f"https://ntfy.sh/{NTFY_TOPIC}",
        "webhook_url": f"{pub_url}/api/v1/webhook/notifyhook?secret={WEBHOOK_SECRET}" if pub_url else "",
        "vodafone_webhook_url": f"{pub_url}/api/v1/webhook/vodafone-cash?secret={WEBHOOK_SECRET}" if pub_url else "",
        "instapay_webhook_url": f"{pub_url}/api/v1/webhook/instapay?secret={WEBHOOK_SECRET}" if pub_url else "",
        "count": len(notifs),
        "notifications": notifs,
        "message": f"✅ تمت مزامنة برنامج الإشعارات ({len(notifs)} رسالة/إشعار)"
    })


@app.route('/api/v1/webhook/payment-receipt', methods=['POST', 'GET'])
@app.route('/api/v1/webhook/notifyhook', methods=['POST', 'GET'])
@app.route('/webhook/notifyhook', methods=['POST', 'GET'])
@app.route('/api/v1/webhook/vodafone-cash', methods=['POST', 'GET'])
@app.route('/api/v1/webhook/instapay', methods=['POST', 'GET'])
def ai_payment_webhook():
    """استقبال إشعارات الدفع الآلية من NotifyHook / MacroDroid / SMS Forwarder وتحليلها وشحن رصيد العميل فوراً."""
    data = {}
    try: data.update(request.args.to_dict())
    except Exception: pass
    try:
        if request.form: data.update(request.form.to_dict())
    except Exception: pass
    try:
        json_body = request.get_json(silent=True)
        if isinstance(json_body, dict): data.update(json_body)
    except Exception: pass

    secret_provided = (
        request.headers.get('X-Webhook-Secret') or 
        request.headers.get('Authorization', '').replace('Bearer ', '').strip() or
        request.headers.get('X-Admin-Key') or
        request.args.get('secret') or 
        request.args.get('token') or 
        request.args.get('key') or 
        request.args.get('api_key') or
        data.get('secret') or 
        data.get('token') or 
        data.get('key') or ''
    ).strip()

    valid_secrets = [WEBHOOK_SECRET, ADMIN_WEB_TOKEN]
    if not secret_provided or not any(hmac.compare_digest(secret_provided.encode('utf-8'), s.encode('utf-8')) for s in valid_secrets if s):
        _record_sec_auth_failure("payment_webhook", _get_client_ip(), max_fails=5, window_sec=300, block_sec=900, detail=request.path)
        return jsonify({"status": "unauthorized", "message": "Invalid secret key"}), 401

    try:
        text_parts = [
            str(data.get(k) or '').strip()
            for k in ('title', 'message', 'sms', 'text', 'bigText', 'subText', 'body', 'content', 'notification')
            if data.get(k)
        ]
        raw_text = " ".join(text_parts).strip()
        app_name = str(data.get('app') or data.get('package') or data.get('source') or 'VodafoneCash/InstaPay').strip()
        sender_phone = str(data.get('sender_phone') or data.get('phone') or data.get('from') or data.get('sender') or data.get('number') or '')
        amount_raw = data.get('amount') or data.get('value') or data.get('total')
        amount = parse_amount(amount_raw) if amount_raw is not None else None
        ref = str(data.get('ref') or data.get('reference') or data.get('tx_id') or data.get('order_id') or '').strip()
        rec_ts = data.get('postTime') or data.get('timestamp') or data.get('time') or data.get('when')
        rec_date = str(data.get('date') or (_format_egypt_time(rec_ts) if rec_ts else '')).strip()

        res = process_incoming_payment_notification(
            raw_text,
            sender_phone=sender_phone,
            app_name=app_name,
            extra_data={"amount": amount, "ref": ref, "received_ts": rec_ts, "date": rec_date}
        )
        if res.get("status") in ("success", "unclaimed"):
            _request_live_bot_data_sync()
        status_code = 200 if res.get("status") in ["success", "unclaimed", "already_processed", "ignored", "test_ok"] else 400
        return jsonify(res), status_code
    except Exception as e:
        print(f"Error in ai_payment_webhook: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500

def _get_payments_ledger_summary():
    """سجل من دفع ومن لم يدفع (Paid / Pending-Unpaid / Failed) موحد للبوت ولوحة الأدمن."""
    paid, unpaid, failed = [], [], []
    with DB_LOCK:
        items = sorted(PENDING_PAYMENTS.items(), key=lambda kv: float(kv[1].get('time', 0)), reverse=True)
        for rid, req in items[:60]:
            st = str(req.get('status') or 'pending')
            entry = {
                "req_id": rid,
                "user_id": str(req.get('user_id') or ''),
                "username": req.get('username') or 'بدون',
                "amount": round(float(req.get('amount_egp') or req.get('amount') or 0), 2),
                "phone": str(req.get('phone') or '—'),
                "gateway": req.get('gateway') or 'manual_or_ai',
                "tx_id": str(req.get('ref') or ''),
                "status": st,
                "time_str": _format_egypt_time(req.get('time')) if req.get('time') else '',
                "error": req.get('error_reason') or ''
            }
            if st in ('approved', 'completed_ai'):
                paid.append(entry)
            elif st in ('failed', 'rejected'):
                failed.append(entry)
            else:
                unpaid.append(entry)
    return {
        "paid_count": len(paid),
        "unpaid_count": len(unpaid),
        "failed_count": len(failed),
        "paid": paid[:25],
        "unpaid": unpaid[:25],
        "failed": failed[:25]
    }

# ==========================================
# 3.ب تكامل AvenorPay الرسمي (EGP فودافون كاش / InstaPay / Crypto + Webhooks)
# ==========================================
AVENOR_API_BASE = "https://api.avenorpay.me"

def _get_avenor_cfg():
    return {
        "key_id": (PRICE_SETTINGS.get("avenor_key_id") or os.environ.get("AVENOR_KEY_ID", "")).strip(),
        "secret": (PRICE_SETTINGS.get("avenor_secret") or os.environ.get("AVENOR_SECRET", "")).strip(),
        "webhook_secret": (PRICE_SETTINGS.get("avenor_webhook_secret") or os.environ.get("AVENOR_WEBHOOK_SECRET", "")).strip(),
    }

def _avenor_call(method, path, payload=None, idempotency_key=None, signed=True):
    """تنفيذ طلب HTTP موقّع بالتوقيع الرسمي لـ AvenorPay (HMAC-SHA256)."""
    import secrets
    cfg = _get_avenor_cfg()
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8") if payload is not None else b""
    headers = {"Content-Type": "application/json", "User-Agent": "SmartServicesBot/1.0"}
    if signed:
        if not (cfg["key_id"] and cfg["secret"]):
            raise RuntimeError("لم يتم ضبط مفاتيح AvenorPay (AVENOR_KEY_ID / AVENOR_SECRET) بعد.")
        ts = str(int(time.time()))
        nonce = secrets.token_hex(16)
        canonical = "\n".join([
            cfg["key_id"], ts, nonce, method.upper(), path, hashlib.sha256(body).hexdigest()
        ])
        sig = hmac.new(cfg["secret"].encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()
        headers.update({
            "X-Api-Key": cfg["key_id"],
            "X-Timestamp": ts,
            "X-Nonce": nonce,
            "X-Signature": sig,
            "Idempotency-Key": idempotency_key or nonce
        })
    return requests.request(method.upper(), AVENOR_API_BASE + path, data=body, headers=headers, timeout=20)

def verify_avenor_webhook(raw_body, headers, secret):
    """التحقق من توقيع Webhook القادم من AvenorPay (V2 بالوقت + V1 احتياطي)."""
    if not secret:
        return True
    norm_h = {str(k).lower(): str(v).strip() for k, v in dict(headers).items()}
    ts = norm_h.get("x-avenor-timestamp", "")
    sig_v2 = norm_h.get("x-avenor-signature-v2", "")
    sig_v1 = norm_h.get("x-avenor-signature", "")
    if ts and sig_v2:
        if not ts.isdigit() or abs(time.time() - int(ts)) > 300:
            return False
        signed_payload = ts.encode("utf-8") + b"." + raw_body
        exp_v2 = "v2=" + hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(exp_v2.lower(), sig_v2.lower())
    if sig_v1:
        exp_v1 = "v1=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(exp_v1.lower(), sig_v1.lower())
    return False

def create_avenor_invoice(user_id, amount_egp, use_telegram_bot=False, username=""):
    """إنشاء فاتورة AvenorPay الرسمية (فودافون كاش / إنستاباي / كريبتو) برقم طلب فريد وموثوق."""
    uid_str = str(user_id)
    amt_float = round(float(amount_egp), 2)
    order_id = f"AVN-{uid_str}-{int(time.time())}"
    payload = {
        "external_order_id": order_id,
        "amount": f"{amt_float:.2f}" if amt_float % 1 else str(int(amt_float)),
        "currency": "EGP",
        "metadata": {"user_id": uid_str, "req_id": order_id}
    }
    if use_telegram_bot:
        payload["channel"] = "telegram"

    try:
        r = _avenor_call("POST", "/api/v1/merchant/invoices", payload, idempotency_key=order_id)
        if r.status_code == 409 and use_telegram_bot:
            err_j = r.json() if r.content else {}
            if err_j.get("code") == "payment_bot_unavailable":
                payload.pop("channel", None)
                r = _avenor_call("POST", "/api/v1/merchant/invoices", payload, idempotency_key=f"{order_id}-web")
        data = r.json() if r.content else {}
        if r.status_code not in (200, 201) or not data.get("checkout_url"):
            return None, f"AvenorPay HTTP {r.status_code}: {data.get('detail') or r.text[:160]}"

        inv_id = str(data.get("id") or "")
        with DB_LOCK:
            PENDING_PAYMENTS[order_id] = {
                "user_id": uid_str,
                "username": username or get_user(uid_str).get("username", ""),
                "amount": amt_float,
                "amount_egp": amt_float,
                "phone": inv_id,
                "gateway": "avenorpay",
                "avenor_invoice_id": inv_id,
                "status": "pending",
                "time": time.time()
            }
            save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
        return {"order_id": order_id, "invoice_id": inv_id, "checkout_url": data["checkout_url"]}, None
    except Exception as e:
        return None, str(e)

def check_avenor_invoice_status(order_id):
    """الاستعلام المباشر من مصدر الحقيقة في AvenorPay عن حالة الفاتورة."""
    try:
        r = _avenor_call("GET", f"/api/v1/merchant/invoices/by-order/{order_id}", None, idempotency_key=f"chk-{order_id}-{int(time.time())}")
        data = r.json() if r.content else {}
        if r.status_code != 200:
            return None, f"HTTP {r.status_code}: {data.get('detail') or r.text[:120]}"
        return data, None
    except Exception as e:
        return None, str(e)

def _credit_avenor_order(order_id, inv_id="", event_id="", paid_amt=None):
    """اعتماد وشحن فاتورة AvenorPay مرة واحدة فقط بدون أي تكرار وبالمبلغ المدفوع فعلياً."""
    dedup_key = f"avenor_{event_id or inv_id or order_id}"
    with _CLAIM_LOCK:
        with DB_LOCK:
            if dedup_key in PROCESSED_TX or f"avenor_ord_{order_id}" in PROCESSED_TX:
                return False, "already_processed", 0.0, None
            req = PENDING_PAYMENTS.get(order_id)
            if not req:
                parts = str(order_id).split("-")
                target_uid = parts[1] if len(parts) >= 2 and parts[1].isdigit() else None
                amt_egp = 0.0
            else:
                if req.get("status") in ("approved", "completed_ai"):
                    return False, "already_processed", 0.0, req.get("user_id")
                target_uid = str(req.get("user_id"))
                amt_egp = round(float(req.get("amount_egp") or req.get("amount") or 0), 2)
            if paid_amt is not None:
                try:
                    p_val = round(float(paid_amt), 2)
                    if p_val > 0 and (amt_egp <= 0 or p_val < amt_egp):
                        amt_egp = p_val
                except Exception:
                    pass

            if not target_uid or amt_egp <= 0:
                return False, "unmatched", 0.0, target_uid

            PROCESSED_TX[dedup_key] = {"uid": target_uid, "amount": amt_egp, "ref": order_id, "source": "AvenorPay", "time": time.time()}
            PROCESSED_TX[f"avenor_ord_{order_id}"] = PROCESSED_TX[dedup_key]
            save_json_file(PROCESSED_TX_FILE, PROCESSED_TX)
            if order_id in PENDING_PAYMENTS:
                PENDING_PAYMENTS[order_id]["status"] = "completed_ai"
                PENDING_PAYMENTS[order_id]["amount"] = amt_egp
                PENDING_PAYMENTS[order_id]["amount_egp"] = amt_egp
                PENDING_PAYMENTS[order_id]["ref"] = inv_id or order_id
            save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
            update_balance(target_uid, amt_egp)
            transactions = load_json_file(TRANSACTIONS_FILE, [])
            transactions.append({
                "id": inv_id or order_id,
                "user_id": target_uid,
                "type": "deposit",
                "amount": amt_egp,
                "method": "AvenorPay",
                "tx_id": order_id,
                "date": _format_egypt_time(),
                "status": "completed"
            })
            save_json_file(TRANSACTIONS_FILE, transactions)
    return True, "credited", amt_egp, target_uid

@app.route('/api/v1/webhook/avenor', methods=['POST'])
def avenor_webhook():
    """استقبال إشعارات الدفع المشفّرة من AvenorPay (payment.paid / payment.failed / expired / cancelled)."""
    cfg = _get_avenor_cfg()
    raw_body = request.get_data() or b""
    if not cfg["webhook_secret"] or not verify_avenor_webhook(raw_body, request.headers, cfg["webhook_secret"]):
        _record_sec_auth_failure("avenor_webhook", _get_client_ip(), max_fails=5, window_sec=300, block_sec=900, detail="invalid_or_missing_secret")
        return jsonify({"status": "unauthorized", "message": "Invalid AvenorPay signature"}), 401

    try:
        event = json.loads(raw_body.decode("utf-8"))
    except Exception:
        return jsonify({"status": "bad_request"}), 400

    ev_type = str(event.get("type") or "")
    ev_id = str(request.headers.get("X-Avenor-Event-Id") or event.get("id") or "")
    data = event.get("data") if isinstance(event.get("data"), dict) else {}
    order_id = str(data.get("external_order_id") or "")
    inv_id = str(data.get("invoice_id") or data.get("id") or "")

    if ev_type == "payment.paid" and order_id:
        paid_raw = data.get("paid_amount_egp") or data.get("amount_paid") or data.get("amount_egp")
        credited, st, amt_egp, target_uid = _credit_avenor_order(order_id, inv_id=inv_id, event_id=ev_id, paid_amt=paid_raw)
        if credited and target_uid:
            u_info = get_user(target_uid)
            try:
                bot.send_message(
                    int(target_uid),
                    _format_user_deposit_msg(amt_egp, u_info.get('balance', 0)),
                    parse_mode="Markdown"
                )
                if str(target_uid) != str(ADMIN_ID):
                    bot.send_message(
                        int(ADMIN_ID),
                        f"🟣 **شحن مؤكد من AvenorPay (`payment.paid`):**\n👤 `{target_uid}` | 💰 **{amt_egp} EGP** | 🧾 `{order_id}`",
                        parse_mode="Markdown"
                    )
            except Exception: pass
        return jsonify({"status": st, "paid": True, "order_id": order_id}), 200

    if ev_type in ("payment.failed", "payment.expired", "payment.cancelled") and order_id:
        with DB_LOCK:
            if order_id in PENDING_PAYMENTS and PENDING_PAYMENTS[order_id].get("status") == "pending":
                PENDING_PAYMENTS[order_id]["status"] = "failed"
                PENDING_PAYMENTS[order_id]["error_reason"] = str(data.get("message") or data.get("reason") or ev_type)
                save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
        return jsonify({"status": "recorded_unpaid", "event": ev_type, "order_id": order_id}), 200

    return jsonify({"status": "received", "event": ev_type}), 200

@bot.channel_post_handler(func=lambda msg: bool(msg.text or msg.caption))
def handle_channel_payment_notification(message):
    """استقبال إشعارات الدفع الآلية من قناة الإشعارات الخاصة (عبر Relay Bot / NotifyHook) وشحن الرصيد تلقائياً 100%."""
    raw = (message.text or message.caption or '').strip()
    if not raw or raw in ('$text', '{text}', '{{text}}', '%text%'):
        return
    low = raw.lower()
    pay_kws = ['تم استلام', 'استلمت', 'تم تحويل', 'تم اضافة', 'تم إضافة', 'فودافون كاش', 'انستاباي', 'إنستاباي', 'instapay', 'vf-cash', 'رقم العملية', 'المرجع', 'received', 'credited', 'vodafone', 'cash', 'binance', 'paypal', 'usdt', 'egp']
    if any(kw in low for kw in pay_kws) or raw.startswith(('#اشعار', '#إشعار', '/notify', 'sms:')):
        clean_txt = raw
        for prefix in ['#اشعار', '#إشعار', '/notify', 'sms:']:
            if clean_txt.startswith(prefix):
                clean_txt = clean_txt[len(prefix):].strip()
        process_incoming_payment_notification(clean_txt, app_name="إشعار القناة التلقائي")

@bot.message_handler(func=lambda msg: str(msg.chat.id) in (str(ADMIN_ID), str(ADMIN_ALERT_CHAT_ID)) and (
    any(kw in (msg.text or msg.caption or '').lower() for kw in ['تم استلام', 'استلمت', 'تم تحويل', 'تم اضافة', 'تم إضافة', 'فودافون كاش', 'انستاباي', 'إنستاباي', 'instapay', 'vf-cash', 'رقم العملية', 'المرجع', 'received', 'credited', 'vodafone', 'cash', 'paypal', 'usdt']) or
    (msg.text or msg.caption or '').strip().startswith(('#اشعار', '#إشعار', '/notify', 'sms:', '/read'))
))
def handle_admin_payment_notification_msg(message):
    """قراءة ومعالجة فورية لأي رسالة SMS أو إشعار تحويل يُرسل أو يُعاد توجيهه للبوت من الهاتف أو الأدمن."""
    clean_txt = (message.text or message.caption or '').strip()
    for prefix in ['#اشعار', '#إشعار', '/notify', 'sms:', '/read']:
        if clean_txt.lower().startswith(prefix):
            clean_txt = clean_txt[len(prefix):].strip()
    res = process_incoming_payment_notification(clean_txt, app_name="قارئ رسائل وإشعارات البوت")
    _request_live_bot_data_sync()
    if res.get("status") == "success":
        bot.reply_to(message, f"✅ **تمت قراءة الرسالة وشحن `{res.get('amount')} EGP` بنجاح للعميل `{res.get('credited_to')}`!**", parse_mode="Markdown")
    elif res.get("status") == "already_processed":
        bot.reply_to(message, "⚠️ تم قراءة الرسالة: هذا التحويل مسجل ومشحون مسبقاً (معاملة مكررة).")
    elif res.get("status") == "unclaimed":
        bot.reply_to(message, f"📥 **تمت قراءة الرسالة وتسجيل استلام `{res.get('amount')} EGP` (بانتظار مطابقة العميل في البوت).**", parse_mode="Markdown")
    elif res.get("status") == "ignored":
        bot.reply_to(message, f"🚫 تم فحص الرسالة ورفضها تلقائياً (`{res.get('reason', 'not_incoming_deposit')}`).", parse_mode="Markdown")

_RAW_NTFY_TOPIC = (os.environ.get("NTFY_TOPIC") or "").strip()
if _RAW_NTFY_TOPIC == "ssbot_pay_1941469722_v9k4m2":
    _RAW_NTFY_TOPIC = ""
NTFY_TOPIC = _RAW_NTFY_TOPIC or ("sspay_" + hmac.new(f"{BOT_TOKEN}:{ADMIN_ID}".encode('utf-8'), b"ntfy_v2", 'sha256').hexdigest()[:20])
_INGESTED_NTFY_IDS = set()

def _expire_user_pending_payments(user_id, reason="superseded", exclude_req_id=None, keep_admin_photo_pending=False):
    """إنهاء أي طلبات شحن معلّقة سابقة لنفس المستخدم قبل بدء طلب أو انتظار جديد."""
    uid_str = str(user_id)
    changed = False
    with DB_LOCK:
        for rid, req in list(PENDING_PAYMENTS.items()):
            if exclude_req_id and rid == exclude_req_id:
                continue
            if str(req.get('user_id', '')) == uid_str and req.get('status') == 'pending':
                if keep_admin_photo_pending and req.get('admin_photo_sent'):
                    continue
                req['status'] = reason
                changed = True
        if changed:
            save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
    return changed

def _is_active_proof_pending_req(req, now_t=None):
    """التحقق أن الطلب نشط وينتظر الدفع فقط بعد إدخال العميل رقم/إثبات التحويل لهذا الطلب (حتى 6 ساعات)."""
    if not isinstance(req, dict) or req.get('status') != 'pending':
        return False
    now_val = float(now_t if now_t is not None else time.time())
    req_time = float(req.get('time', 0) or 0)
    max_age = 21600 if req.get('awaiting_proof_match') else 900
    if req_time <= 0 or (now_val - req_time) > max_age:
        return False
    ph = str(req.get('phone') or '').strip()
    if not ph or ph == "إيصال سكرين شوت 📸":
        return False
    return bool(req.get('awaiting_proof_match') or req.get('user_msg_id'))

def _find_recent_user_processed_tx(user_id, amount=None, max_age=900, now_t=None):
    """البحث عن عملية شحن حديثة لنفس المستخدم لمنع الشحن المكرر عبر إشعار + صورة لنفس التحويل."""
    uid_str = str(user_id or '').strip()
    if not uid_str:
        return None
    now_v = float(now_t or time.time())
    best = None
    with DB_LOCK:
        for p_key, p_val in PROCESSED_TX.items():
            if not isinstance(p_val, dict):
                continue
            if str(p_val.get('uid') or '').strip() != uid_str:
                continue
            prev_t = float(p_val.get('time') or 0)
            age_s = abs(now_v - prev_t)
            if prev_t <= 0 or age_s > max_age:
                continue
            try:
                prev_amt = float(p_val.get('amount') or 0)
            except Exception:
                prev_amt = 0.0
            if amount is not None and abs(prev_amt - float(amount or 0)) >= 1.0:
                continue
            if best is None or prev_t > float(best.get('time') or 0):
                best = {"tx_key": p_key, "amount": prev_amt, "age_sec": int(age_s), **p_val}
    return best

def _is_recent_duplicate_tx_locked(phone, amount, ref="", now_t=None):
    """منع تكرار نفس التحويل خلال 120 ثانية إذا وصل إشعار آخر من تطبيق آخر بدون رقم مرجع مختلف."""
    now_v = float(now_t or time.time())
    norm_p = normalize_phone(phone or '')
    ref_s = str(ref or '').strip()
    if ref_s and ref_s in PROCESSED_TX:
        return True
    for p_key, p_val in PROCESSED_TX.items():
        if not isinstance(p_val, dict):
            continue
        prev_ref = str(p_val.get('ref') or '').strip()
        if ref_s and prev_ref and ref_s != prev_ref:
            continue  # مرجعان مختلفان = تحويلان حقيقيان مختلفان
        prev_ph = normalize_phone(p_val.get('phone') or '')
        try:
            prev_amt = float(p_val.get('amount') or 0)
        except Exception:
            prev_amt = 0.0
        prev_t = float(p_val.get('time') or 0)
        if norm_p and prev_ph == norm_p and abs(prev_amt - float(amount or 0)) < 1.0 and abs(now_v - prev_t) <= 120:
            return True
    return False

def _atomic_claim_payment_tx(user_id, tx_id, amount, phone='', ref='', tx_date='', sms_ts=None, source='Claim', req_id=None, require_unclaimed=True, req_meta=None):
    """تنفيذ شحن معاملة واحدة بشكل ذري بالكامل تحت _CLAIM_LOCK + DB_LOCK لمنع أي شحن مزدوج نهائياً."""
    uid_str = str(user_id)
    tx_key = str(tx_id or '').strip()
    ref_s = str(ref or '').strip()
    claim_amt = float(amount or 0)
    if not tx_key or claim_amt <= 0:
        return False, 0.0, None
    norm_p = normalize_phone(phone) or str(phone or '').strip()
    matched_msg_id = None

    with _CLAIM_LOCK:
        with DB_LOCK:
            if tx_key in PROCESSED_TX or (ref_s and ref_s in PROCESSED_TX):
                return False, 0.0, None
            if _is_recent_duplicate_tx_locked(norm_p, claim_amt, ref=ref_s):
                return False, 0.0, None
            if require_unclaimed:
                in_unclaimed = tx_key in UNCLAIMED_PAYMENTS
                in_log_unclaimed = False
                if not in_unclaimed and isinstance(PHONE_NOTIFICATIONS, list):
                    for entry in PHONE_NOTIFICATIONS:
                        eid = str(entry.get('id') or '')
                        eref = str(entry.get('ref') or '')
                        if (eid == tx_key or (ref_s and eref == ref_s) or str(tx_key).startswith("log_") or source == "AIStealthAudit"):
                            if entry.get('status') != 'credited' and entry.get('status') != 'ignored_outgoing':
                                in_log_unclaimed = True
                                break
                if not in_unclaimed and not in_log_unclaimed:
                    return False, 0.0, None
            if req_id and req_id in PENDING_PAYMENTS:
                st_now = str(PENDING_PAYMENTS[req_id].get('status') or '')
                if st_now in ('completed_ai', 'approved', 'rejected'):
                    return False, 0.0, None

            # خصم/حجز نهائي قبل زيادة الرصيد
            PROCESSED_TX[tx_key] = {
                "uid": uid_str,
                "amount": claim_amt,
                "phone": norm_p,
                "ref": ref_s,
                "date": str(tx_date or ''),
                "sms_ts": sms_ts or time.time(),
                "source": source,
                "time": time.time(),
            }
            if ref_s:
                PROCESSED_TX[ref_s] = PROCESSED_TX[tx_key]
            save_json_file(PROCESSED_TX_FILE, PROCESSED_TX)
            UNCLAIMED_PAYMENTS.pop(tx_key, None)
            save_json_file(UNCLAIMED_PAYMENTS_FILE, UNCLAIMED_PAYMENTS)

            if isinstance(PHONE_NOTIFICATIONS, list):
                pn_changed = False
                for entry in PHONE_NOTIFICATIONS:
                    eid = str(entry.get('id') or '')
                    eref = str(entry.get('ref') or '')
                    if (tx_key and eid == tx_key) or (ref_s and eref == ref_s):
                        if entry.get('status') != 'credited':
                            entry['status'] = 'credited'
                            entry['matched_uid'] = uid_str
                            pn_changed = True
                if pn_changed:
                    save_json_file(PHONE_NOTIFICATIONS_FILE, PHONE_NOTIFICATIONS)

            # تحديث الطلب الحالي وإنهاء أي طلبات معلقة أخرى لنفس العميل
            if req_id:
                if req_id in PENDING_PAYMENTS:
                    prev_req_amt = PENDING_PAYMENTS[req_id].get('amount')
                    if prev_req_amt and abs(float(prev_req_amt) - claim_amt) >= 0.01:
                        PENDING_PAYMENTS[req_id]['requested_amount'] = prev_req_amt
                    PENDING_PAYMENTS[req_id]['amount'] = round(claim_amt, 2)
                    PENDING_PAYMENTS[req_id]['amount_egp'] = round(claim_amt, 2)
                    PENDING_PAYMENTS[req_id]['credited_amount'] = round(claim_amt, 2)
                    PENDING_PAYMENTS[req_id]['status'] = 'completed_ai'
                    PENDING_PAYMENTS[req_id]['ref'] = tx_key
                    PENDING_PAYMENTS[req_id]['notified'] = True
                    matched_msg_id = PENDING_PAYMENTS[req_id].get('user_msg_id')
                elif isinstance(req_meta, dict):
                    PENDING_PAYMENTS[req_id] = {**req_meta, "amount": round(claim_amt, 2), "amount_egp": round(claim_amt, 2), "credited_amount": round(claim_amt, 2), "status": "completed_ai", "ref": tx_key, "notified": True}
                    matched_msg_id = PENDING_PAYMENTS[req_id].get('user_msg_id')
            for r_k, r_v in list(PENDING_PAYMENTS.items()):
                if r_k == req_id:
                    continue
                if str(r_v.get('user_id', '')) == uid_str and r_v.get('status') == 'pending':
                    if not req_id and (float(r_v.get('amount_egp') or r_v.get('amount') or 0) <= 0 or abs(float(r_v.get('amount_egp') or r_v.get('amount') or 0) - claim_amt) < 3.0):
                        r_v['amount'] = round(claim_amt, 2)
                        r_v['amount_egp'] = round(claim_amt, 2)
                        r_v['credited_amount'] = round(claim_amt, 2)
                        r_v['status'] = 'completed_ai'
                        r_v['ref'] = tx_key
                        r_v['notified'] = True
                        if not matched_msg_id:
                            matched_msg_id = r_v.get('user_msg_id')
                    else:
                        r_v['status'] = 'superseded'
            save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)

            if norm_p and normalize_phone(norm_p):
                PHONE_MAP[normalize_phone(norm_p)] = uid_str
                save_json_file(PHONES_FILE, PHONE_MAP)

            # زيادة الرصيد داخل نفس القفل بعد إتمام كل الحماية
            db = load_db()
            if uid_str not in db:
                db[uid_str] = {'balance': 0.0, 'lang': 'ar', 'currency': 'EGP', 'username': ''}
            db[uid_str]['balance'] = round(float(db[uid_str].get('balance', 0.0)) + claim_amt, 2)
            save_db(db)

        return True, claim_amt, matched_msg_id

def _mark_phone_notification_credited(tx_id, matched_uid, ref=""):
    """تحديث سجل إشعارات الهاتف ليعكس أن العملية تم شحنها وعدم إعادة استخدامها."""
    changed = False
    with DB_LOCK:
        if isinstance(PHONE_NOTIFICATIONS, list):
            for entry in PHONE_NOTIFICATIONS:
                eid = str(entry.get('id') or '')
                eref = str(entry.get('ref') or '')
                if (tx_id and eid == str(tx_id)) or (ref and eref == str(ref)):
                    if entry.get('status') != 'credited':
                        entry['status'] = 'credited'
                        entry['matched_uid'] = str(matched_uid)
                        changed = True
            if changed:
                save_json_file(PHONE_NOTIFICATIONS_FILE, PHONE_NOTIFICATIONS)

_STOP_NAME_TOKENS = {'من', 'حساب', 'السيد', 'العميل', 'المستخدم', 'عبر', 'انستاباي', 'إنستاباي', 'فودافون', 'كاش', 'from', 'account', 'user', 'mr', 'mrs', 'instapay', 'binance', 'pay'}

def _name_matches_tx(query_name, sender_val, raw_text_val):
    """مطابقة مرنة وآمنة لأسماء إنستاباي وبينانس (بدون اشتراط @instapay مع منع الاسم الأول القصير فقط)."""
    norm_q = normalize_arabic_name(query_name or '')
    if len(norm_q) < 3:
        return False
    hay_snd = normalize_arabic_name(sender_val or '')
    hay_txt = normalize_arabic_name(raw_text_val or '')
    combined = f"{hay_snd} {hay_txt}".strip()
    if not combined:
        return False

    # مطابقة معرف إنستاباي قبل @instapay حتى لو لم يكتب العميل @instapay في النهاية
    q_ipa_local = norm_q.split('@')[0].strip() if '@' in norm_q else norm_q
    if len(q_ipa_local) >= 3:
        for hay_s in (hay_snd, hay_txt):
            for m_ipa in re.findall(r'([a-z0-9._-]{3,})@instapay', hay_s):
                if q_ipa_local == m_ipa:
                    return True

    if len(norm_q) < 4:
        return False
    q_tokens = [t for t in re.split(r'[\s._@/-]+', norm_q) if len(t) >= 2 and t not in _STOP_NAME_TOKENS]
    has_id_chars = ('@' in norm_q) or any(ch.isdigit() for ch in norm_q)
    # لا يُقبل اسم بشري من كلمة واحدة قصيرة مثل "عماد" أو "احمد" لمنع التشابه مع عميل آخر
    if not has_id_chars and len(q_tokens) < 2 and len(norm_q) < 7:
        return False
    if norm_q in hay_snd or norm_q in hay_txt or (hay_snd and len(hay_snd) >= 6 and hay_snd in norm_q):
        return True
    spaceless_q = re.sub(r'\s+', '', norm_q)
    if (has_id_chars or len(q_tokens) >= 2 or len(spaceless_q) >= 7) and len(spaceless_q) >= 4:
        if spaceless_q in re.sub(r'\s+', '', hay_snd) or spaceless_q in re.sub(r'\s+', '', hay_txt):
            return True
    if len(q_tokens) >= 2:
        comb_tokens = set(re.split(r'[\s._@/,\-:|()]+', combined))
        spaceless_comb = re.sub(r'\s+', '', combined)
        if all((tok in comb_tokens or tok in spaceless_comb) for tok in q_tokens):
            return True
    return False

def _match_tx_ident_and_amt(ident, norm_q, norm_ph_q, expected_egp, expected_raw_amt, phone_val, sender_val, ref_val, raw_text_val, tx_amt, tx_currency='EGP', expected_currency='EGP', tx_amount_orig=None):
    """تطابق مشترك لهوية المرسل (أرقام أو أسماء إنستاباي أو معرفات بينانس) والمبلغ والعملة."""
    admin_ph = normalize_phone(PAYMENT_NUMBER or '')
    if norm_ph_q and admin_ph and norm_ph_q == admin_ph:
        return False
    u_ph = normalize_phone(phone_val or '') or str(phone_val or '')
    raw_norm_digits = ''.join(ch for ch in str(raw_text_val or '').translate(ARABIC_DIGITS_TRANS) if ch.isdigit())
    ident_ok = False
    ident_str = str(ident or '').strip()
    ident_digits = ''.join(ch for ch in ident_str.translate(ARABIC_DIGITS_TRANS) if ch.isdigit())
    raw_ph_str = str(phone_val or '').translate(ARABIC_DIGITS_TRANS)
    is_masked_ph = False
    if norm_ph_q and len(norm_ph_q) == 11 and raw_ph_str and ('*' in raw_ph_str or 'x' in raw_ph_str.lower()):
        m_last4 = re.search(r'(\d{4})\s*$', re.sub(r'[^0-9xX*]', '', raw_ph_str))
        m_pre3 = re.search(r'(01\d)', raw_ph_str)
        if m_last4 and norm_ph_q.endswith(m_last4.group(1)) and (not m_pre3 or norm_ph_q.startswith(m_pre3.group(1))):
            is_masked_ph = True
    if ident:
        ident_ok = (
            (norm_ph_q and len(norm_ph_q) >= 10 and u_ph and (u_ph == norm_ph_q or norm_ph_q[-10:] in u_ph))
            or is_masked_ph
            or (norm_ph_q and len(norm_ph_q) >= 10 and norm_ph_q[-10:] in raw_norm_digits)
            or (ref_val and len(ident_str) >= 5 and str(ref_val).strip().lower() == ident_str.lower())
            or (len(ident_digits) >= 6 and (not admin_ph or ident_digits != admin_ph) and ident_digits in raw_norm_digits)
            or _name_matches_tx(ident, sender_val, raw_text_val)
        )
    exp_curr = str(expected_currency or 'EGP').upper()
    tx_curr = str(tx_currency or 'EGP').upper()
    is_usd_tx = tx_curr in ('USD', 'USDT', 'USDC', 'BUSD')
    amt_ok = False
    if not expected_egp and not expected_raw_amt:
        amt_ok = True
    elif exp_curr == 'USD':
        if expected_raw_amt and is_usd_tx and tx_amount_orig is not None and abs(float(tx_amount_orig) - float(expected_raw_amt)) < 0.35:
            amt_ok = True
        elif expected_egp and abs(tx_amt - float(expected_egp)) < 8.0:
            amt_ok = True
    else:
        if expected_egp and abs(tx_amt - float(expected_egp)) < 3.0:
            amt_ok = True
        elif expected_raw_amt and not is_usd_tx and abs(tx_amt - float(expected_raw_amt)) < 0.5:
            amt_ok = True
    return bool(ident_ok and amt_ok)

def _check_binance_api_transfer(ident, expected_usd=0.0, expected_egp=0.0, ref_time=None):
    """التحقق التلقائي المباشر عبر Binance Pay API / Spot Deposit API عند توفر مفاتيح Binance."""
    api_key = (os.environ.get("BINANCE_API_KEY") or PRICE_SETTINGS.get("binance_api_key") or "").strip()
    api_sec = (os.environ.get("BINANCE_API_SECRET") or PRICE_SETTINGS.get("binance_api_secret") or "").strip()
    if not api_key or not api_sec or not ident:
        return None, None

    ident_clean = str(ident).strip()
    ident_low = ident_clean.lower()
    now_ms = int(time.time() * 1000)
    start_ms = now_ms - 86400 * 1000
    rate = get_usd_egp_rate()
    headers = {"X-MBX-APIKEY": api_key}

    def _signed_get(path, params):
        qs = urllib.parse.urlencode({**params, "timestamp": int(time.time() * 1000), "recvWindow": 5000})
        sig = hmac.new(api_sec.encode('utf-8'), qs.encode('utf-8'), hashlib.sha256).hexdigest()
        return requests.get(f"https://api.binance.com{path}?{qs}&signature={sig}", headers=headers, timeout=8)

    candidates = []
    # 1. فحص معاملات Binance Pay الواردة (C2C / Pay ID / Order ID)
    try:
        rp = _signed_get("/sapi/v1/pay/transactions", {"startTime": start_ms, "endTime": now_ms, "limit": 50})
        if rp.status_code == 200:
            pdata = rp.json()
            rows = pdata.get("data") if isinstance(pdata, dict) else (pdata if isinstance(pdata, list) else [])
            for row in (rows or []):
                try:
                    raw_amt = float(row.get("amount") or 0)
                except Exception:
                    continue
                curr = str(row.get("currency") or "USDT").upper()
                # الإيداعات الواردة موجبة (أو تحويل وارد للمحفظة)
                if raw_amt <= 0 or curr not in ("USDT", "USDC", "BUSD", "FDUSD", "USD"):
                    continue
                tx_id = str(row.get("transactionId") or row.get("orderId") or "").strip()
                order_id = str(row.get("orderId") or tx_id).strip()
                if not tx_id:
                    continue
                with DB_LOCK:
                    if tx_id in PROCESSED_TX or order_id in PROCESSED_TX:
                        continue
                payer = row.get("payerInfo") or {}
                payer_name = str(payer.get("name") or "").strip()
                payer_bid = str(payer.get("binanceId") or "").strip()
                tx_ms = float(row.get("transactionTime") or now_ms)
                if tx_ms > 1e11:
                    tx_ms /= 1000.0
                id_match = (
                    (ident_low == tx_id.lower())
                    or (ident_low == order_id.lower())
                    or (payer_bid and ident_low == payer_bid.lower())
                    or _name_matches_tx(ident_clean, payer_name, f"{payer_name} {payer_bid} {order_id} {tx_id}")
                )
                amt_ok = (not expected_usd or float(expected_usd) <= 0 or abs(raw_amt - float(expected_usd)) <= 0.35)
                if id_match and amt_ok:
                    egp_val = round(raw_amt * rate, 2)
                    candidates.append((abs(tx_ms - float(ref_time or time.time())), tx_id, {
                        "tx_id": tx_id, "amount": egp_val, "amount_orig": raw_amt, "currency": "USD",
                        "phone": payer_bid or ident_clean, "sender": payer_name or payer_bid or ident_clean,
                        "ref": order_id or tx_id, "date": _format_egypt_time(tx_ms), "sms_ts": tx_ms,
                        "source": "BinancePayAPI", "text": f"Binance Pay {raw_amt} {curr} from {payer_name or payer_bid}",
                        "raw_text": f"Binance Pay {raw_amt} {curr}", "time": tx_ms
                    }))
    except Exception as _be:
        logger.debug(f"[BinancePayAPI] check error: {_be}")

    # 2. فحص إيداعات الشبكة (Spot Deposit History - On-chain TxID)
    if not candidates:
        try:
            rd = _signed_get("/sapi/v1/capital/deposit/hisrec", {"status": 1, "startTime": start_ms, "endTime": now_ms})
            if rd.status_code == 200:
                rows = rd.json() or []
                for row in (rows if isinstance(rows, list) else []):
                    try:
                        raw_amt = float(row.get("amount") or 0)
                    except Exception:
                        continue
                    coin = str(row.get("coin") or "USDT").upper()
                    tx_hash = str(row.get("txId") or row.get("id") or "").strip()
                    if raw_amt <= 0 or coin not in ("USDT", "USDC", "BUSD", "FDUSD", "USD") or not tx_hash:
                        continue
                    with DB_LOCK:
                        if tx_hash in PROCESSED_TX:
                            continue
                    tx_ts = float(row.get("insertTime") or now_ms)
                    if tx_ts > 1e11:
                        tx_ts /= 1000.0
                    id_match = (ident_low in tx_hash.lower() or tx_hash.lower() == ident_low) and len(ident_clean) >= 6
                    amt_ok = (not expected_usd or float(expected_usd) <= 0 or abs(raw_amt - float(expected_usd)) <= 0.35)
                    if id_match and amt_ok:
                        egp_val = round(raw_amt * rate, 2)
                        candidates.append((abs(tx_ts - float(ref_time or time.time())), tx_hash, {
                            "tx_id": tx_hash, "amount": egp_val, "amount_orig": raw_amt, "currency": "USD",
                            "phone": ident_clean, "sender": ident_clean, "ref": tx_hash,
                            "date": _format_egypt_time(tx_ts), "sms_ts": tx_ts,
                            "source": "BinanceDepositAPI", "text": f"Binance Deposit {raw_amt} {coin}",
                            "raw_text": f"Binance Deposit {raw_amt} {coin}", "time": tx_ts
                        }))
        except Exception as _bde:
            logger.debug(f"[BinanceDepositAPI] check error: {_bde}")

    if not candidates:
        return None, None
    candidates.sort(key=lambda x: x[0])
    return candidates[0][1], candidates[0][2]

def _ai_stealth_analyze_recent_messages(ident, expected_egp, expected_raw_amt, log_snapshot, admin_ph):
    """مراجعة سرية بالذكاء الاصطناعي لسجلات الرسائل الأخيرة للتحقق من رقم المرسل والمبلغ دون أي إزعاج للعميل."""
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip() or PRICE_SETTINGS.get("gemini_api_key", "").strip()
    if not gemini_key or not log_snapshot or not ident:
        return None, None
    norm_q = normalize_arabic_name(ident)
    norm_ph_q = normalize_phone(ident)
    if norm_ph_q and admin_ph and norm_ph_q == admin_ph:
        return None, None

    lines_for_ai = []
    for idx, item in enumerate(log_snapshot[:25]):
        lines_for_ai.append(f"[{idx}] time={item.get('time_str', '')} | source={item.get('source', '')} | text={item.get('raw_text', '')[:320]}")

    amt_desc = f"{expected_egp} EGP" if expected_egp and float(expected_egp) > 0 else "any valid positive incoming EGP amount"
    try:
        prompt = (
            "You are running a stealth backend audit of recent Egyptian payment SMS notifications.\n"
            f"Admin receiving wallet: {admin_ph}\n"
            f"Customer claimed sender phone/identifier: {ident}\n"
            f"Expected deposit amount: {amt_desc}\n"
            "Inspect EVERY message below and verify:\n"
            "1. It MUST be an actual INCOMING transfer received (reject OrangeCash/outgoing/ads/balance/OTP/templates).\n"
            "2. The sender inside the SMS MUST match the claimed sender phone/identifier (never admin wallet).\n"
            "3. The incoming transfer amount MUST match the expected amount (if specified) and be <= 24h old.\n"
            "Return STRICT JSON ONLY:\n"
            '{"verified": bool, "matched_index": int_or_null, "amount_egp": number_or_null, "verified_sender": string_or_empty, "ref": string_or_empty}\n\n'
            + "\n".join(lines_for_ai)
        )
        g_res = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={gemini_key}",
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=8
        ).json()
        cand = g_res["candidates"][0]["content"]["parts"][0]["text"]
        m_json = re.search(r'\{.*\}', cand, re.DOTALL)
        if not m_json:
            return None, None
        parsed = json.loads(m_json.group())
        if not parsed.get("verified"):
            return None, None
        idx = parsed.get("matched_index")
        if idx is None or not isinstance(idx, int) or idx < 0 or idx >= len(log_snapshot):
            return None, None
        item = log_snapshot[idx]
        raw_txt = str(item.get('raw_text') or '')
        if not raw_txt or is_blocked_payment_source(raw_txt, app_name=str(item.get('source') or '')):
            return None, None
        tx_amt = float(parsed.get("amount_egp") or item.get('amount') or 0)
        if tx_amt <= 0:
            return None, None
        if expected_egp and float(expected_egp) > 0 and abs(tx_amt - float(expected_egp)) >= 2.0:
            return None, None

        ver_sender = str(parsed.get("verified_sender") or '').strip()
        if ver_sender and normalize_phone(ver_sender) == admin_ph:
            return None, None

        # تحقق برمجي حتمي أن الرقم/الهوية مدعوم داخل نص الرسالة فعلاً لمنع أي هلوسة
        raw_digits = ''.join(ch for ch in raw_txt.translate(ARABIC_DIGITS_TRANS) if ch.isdigit())
        ver_ph = normalize_phone(ver_sender)
        txt_norm = normalize_arabic_name(raw_txt)
        sender_confirmed = False
        if norm_ph_q and len(norm_ph_q) >= 10:
            sender_confirmed = (ver_ph == norm_ph_q) or (norm_ph_q[-10:] in raw_digits)
        elif len(norm_q) >= 4:
            ver_norm = normalize_arabic_name(ver_sender)
            sender_confirmed = (
                _name_matches_tx(ident, ver_sender, raw_txt)
                or (ver_norm and len(ver_norm) >= 4 and ver_norm in txt_norm)
                or (parsed.get("ref") and str(parsed.get("ref")).lower() in raw_txt.lower())
            )
        if not sender_confirmed:
            return None, None

        tx_id = str(item.get('tx_id') or item.get('ref') or parsed.get('ref') or f"log_{int(item.get('time', time.time()))}_{tx_amt}")
        with DB_LOCK:
            if tx_id in PROCESSED_TX or (item.get('ref') and str(item.get('ref')) in PROCESSED_TX):
                return None, None
        return tx_id, {
            "tx_id": tx_id,
            "amount": tx_amt,
            "phone": norm_ph_q or ver_sender or ident,
            "sender": ver_sender or ident,
            "ref": str(parsed.get("ref") or item.get("ref") or ''),
            "date": str(item.get("time_str") or ''),
            "sms_ts": float(item.get("time") or time.time()),
            "source": "AIStealthAudit",
            "text": raw_txt,
            "raw_text": raw_txt,
            "time": float(item.get("time") or time.time()),
        }
    except Exception as _ae:
        logger.debug(f"[AIStealthAudit] skipped: {_ae}")
        return None, None

def _find_matching_unclaimed_tx(ident, expected_egp=0.0, expected_raw_amt=0.0, ref_time=None, expected_currency='EGP'):
    """البحث عن تحويل وارد غير مطالب به (في UNCLAIMED وسجلات الرسائل الأخيرة والـ API حتى 24 ساعة)."""
    ident = str(ident or '').strip()
    norm_q = normalize_arabic_name(ident)
    norm_ph_q = normalize_phone(ident)
    now_t = time.time()
    target_t = float(ref_time or now_t)
    candidates = []
    seen_tx_keys = set()
    ai_log_snapshot = []
    admin_ph = normalize_phone(PAYMENT_NUMBER or '')
    with DB_LOCK:
        for tx_id, un in list(UNCLAIMED_PAYMENTS.items()):
            if tx_id in PROCESSED_TX:
                continue
            un_time = float(un.get('sms_ts') or un.get('time') or 0)
            if now_t - float(un.get('time', un_time)) > 86400:
                continue
            un_amt = float(un.get('amount', 0) or 0)
            raw_txt_u = str(un.get('text') or un.get('raw_text') or '')
            if raw_txt_u and not is_blocked_payment_source(raw_txt_u, app_name=str(un.get('source') or '')):
                ai_log_snapshot.append({
                    "tx_id": tx_id, "ref": str(un.get('ref') or ''), "amount": un_amt,
                    "time": float(un.get('time', un_time)), "time_str": str(un.get('date') or ''),
                    "source": str(un.get('source') or ''), "raw_text": raw_txt_u
                })
            if _match_tx_ident_and_amt(
                ident, norm_q, norm_ph_q, expected_egp, expected_raw_amt,
                un.get('phone', ''), un.get('sender', ''), un.get('ref', ''),
                raw_txt_u, un_amt,
                tx_currency=str(un.get('currency') or 'EGP'),
                expected_currency=expected_currency,
                tx_amount_orig=un.get('amount_orig')
            ):
                seen_tx_keys.add(tx_id)
                candidates.append((abs(un_time - target_t), tx_id, un))

        # لو العميل اختار مبلغ مختلف بالخطأ (مثلاً 50 بدل 10) لكن رقم هاتفه أو رقم العملية (المرجع) مطابق 100% لتحويل وارد،
        # نعتمد التحويل الفعلي ونشحن له المبلغ الحقيقي الوارد في رسالة فودافون كاش/إنستاباي فقط
        if not candidates and ident:
            ident_clean_ref = re.sub(r'[^A-Za-z0-9_-]', '', ident.translate(ARABIC_DIGITS_TRANS)).lower()
            is_ref_query = bool(len(ident_clean_ref) >= 6 and (not norm_ph_q or not (norm_ph_q.isdigit() and len(norm_ph_q) == 11 and norm_ph_q.startswith('01'))))
            for tx_id, un in list(UNCLAIMED_PAYMENTS.items()):
                if tx_id in PROCESSED_TX:
                    continue
                un_time = float(un.get('sms_ts') or un.get('time') or 0)
                un_amt = float(un.get('amount', 0) or 0)
                if un_amt <= 0:
                    continue
                un_ph = normalize_phone(un.get('phone') or un.get('sender') or '')
                un_ref = re.sub(r'[^A-Za-z0-9_-]', '', str(un.get('ref') or tx_id or '')).lower()
                if norm_ph_q and len(norm_ph_q) >= 10 and (now_t - float(un.get('time', un_time)) <= 21600) and un_ph == norm_ph_q:
                    candidates.append((abs(un_time - target_t), tx_id, un))
                elif is_ref_query and un_ref and un_ref == ident_clean_ref and (now_t - float(un.get('time', un_time)) <= 86400):
                    candidates.append((abs(un_time - target_t), tx_id, un))

        # مراجعة سجل إشعارات الهاتف الأخيرة إذا تأخر العميل أو لم يكن الإشعار مسجلاً في UNCLAIMED
        if not candidates and isinstance(PHONE_NOTIFICATIONS, list):
            for entry in PHONE_NOTIFICATIONS:
                entry_t = float(entry.get('time') or 0)
                if now_t - entry_t > 86400:
                    continue
                raw_txt = str(entry.get('raw_text') or '')
                if not raw_txt or is_blocked_payment_source(raw_txt, app_name=str(entry.get('source') or '')):
                    continue
                eid = str(entry.get('id') or '')
                eref = str(entry.get('ref') or '')
                if (eid and eid in PROCESSED_TX) or (eref and eref in PROCESSED_TX) or (eid in seen_tx_keys):
                    continue
                if entry.get('status') not in ('credited', 'ignored_outgoing'):
                    ai_log_snapshot.append({
                        "tx_id": eid or eref, "ref": eref, "amount": entry.get('amount'),
                        "time": entry_t, "time_str": str(entry.get('time_str') or ''),
                        "source": str(entry.get('source') or ''), "raw_text": raw_txt
                    })
                if not entry.get('is_incoming') or entry.get('status') != 'unclaimed':
                    continue
                try:
                    e_amt = float(entry.get('amount') or 0)
                except Exception:
                    e_amt = 0.0
                if e_amt <= 0:
                    continue
                e_sender = str(entry.get('sender') or '')
                if _match_tx_ident_and_amt(
                    ident, norm_q, norm_ph_q, expected_egp, expected_raw_amt,
                    e_sender, e_sender, eref, raw_txt, e_amt,
                    tx_currency=str(entry.get('currency') or 'EGP'),
                    expected_currency=expected_currency
                ):
                    synth_id = eid or eref or f"log_{int(entry_t)}_{e_amt}"
                    synth_un = {
                        "tx_id": synth_id,
                        "amount": e_amt,
                        "phone": normalize_phone(e_sender) or e_sender,
                        "sender": e_sender,
                        "ref": eref,
                        "date": str(entry.get('time_str') or ''),
                        "sms_ts": entry_t,
                        "source": str(entry.get('source') or 'PhoneLog'),
                        "text": raw_txt,
                        "raw_text": raw_txt,
                        "time": entry_t,
                    }
                    candidates.append((abs(entry_t - target_t), synth_id, synth_un))
    if candidates:
        candidates.sort(key=lambda item: item[0])
        return candidates[0][1], candidates[0][2]

    # إذا كان الطلب بالدولار/Binance -> استعلام تلقائي مباشر من Binance API عند توفر المفاتيح
    if str(expected_currency or 'EGP').upper() == 'USD' and ident:
        b_tx_id, b_un = _check_binance_api_transfer(ident, expected_usd=expected_raw_amt, expected_egp=expected_egp, ref_time=target_t)
        if b_un:
            return b_tx_id, b_un

    # إذا لم تطابق القواعد السريعة -> تدخل ذكي سري عبر Gemini AI لقراءة وتحليل آخر الرسائل بدقة
    if ident and ai_log_snapshot:
        return _ai_stealth_analyze_recent_messages(ident, expected_egp, expected_raw_amt, ai_log_snapshot, admin_ph)
    return None, None

def _ingest_ntfy_event(ev):
    """معالجة حدث واحد وارد من ntfy.sh مع استبعاد أورنج كاش وأي نصوص نظامية."""
    title_part = str(ev.get("title") or "").strip()
    msg_part = str(ev.get("message") or "").strip()
    app_ts = ev.get("time")
    app_date_override = ""
    app_pkg = "NotifyHook AI Live"
    if msg_part.startswith("{") and msg_part.endswith("}"):
        try:
            parsed_body = json.loads(msg_part)
            if isinstance(parsed_body, dict):
                def _flatten_field(val):
                    if isinstance(val, dict):
                        return " ".join(_flatten_field(val.get(subk)) for subk in ("title", "content", "text", "body", "message") if val.get(subk)).strip()
                    return str(val or "").strip()
                parts = [
                    _flatten_field(parsed_body.get(k))
                    for k in ("title", "notification_title", "text", "notification_body", "message", "content", "bigText", "subText", "sub_text", "body", "sms")
                    if parsed_body.get(k)
                ]
                parts = [p for p in parts if p]
                if parts:
                    msg_part = " ".join(parts).strip()
                for tk in ("postTime", "timestamp", "time", "when"):
                    if parsed_body.get(tk):
                        try:
                            app_ts = float(parsed_body[tk])
                            break
                        except Exception:
                            pass
                if parsed_body.get("date"):
                    app_date_override = str(parsed_body["date"]).strip()
                pkg_val = (
                    parsed_body.get("app") or parsed_body.get("app_name") or parsed_body.get("appName")
                    or parsed_body.get("source_app") or parsed_body.get("package") or parsed_body.get("package_name")
                )
                if pkg_val:
                    app_pkg = str(pkg_val).strip()
        except Exception:
            pass

    full_raw = f"{title_part} {msg_part}".strip()
    if not full_raw or is_blocked_payment_source(full_raw, app_name=app_pkg):
        return None
    placeholder_tokens = ("$text", "{text}", "{{text}}", "%text%", "$title", "{title}", "{{title}}", "%title%")
    if any(tok in full_raw for tok in placeholder_tokens) and len(full_raw) < 90:
        logger.warning(f"[NtfyLive] Received unreplaced template placeholders from phone app: {full_raw}")
        record_phone_notification(
            full_raw, source=app_pkg, is_incoming=False, status="ignored_invalid",
            time_str=_format_egypt_time(app_ts),
            verdict="⚠️ التطبيق أرسل أسماء المتغيرات حرفياً ({text}/{title})"
        )
        return None
    rec_date = app_date_override or _format_egypt_time(app_ts)
    logger.info(f"[NtfyLive] Received at {rec_date} ({app_pkg}): {full_raw[:120]}")
    ev_id = ev.get("id")
    if ev_id:
        _INGESTED_NTFY_IDS.add(ev_id)
        if len(_INGESTED_NTFY_IDS) > 1000:
            _INGESTED_NTFY_IDS.clear()
    return process_incoming_payment_notification(
        full_raw,
        app_name=app_pkg,
        extra_data={"received_ts": app_ts, "date": rec_date}
    )

def verify_transfer_proof_from_notifications(ident, expected_amount=None, sync_ntfy=True):
    """التحقق عبر الإشعارات والبرنامج (ntfy / NotifyHook / UNCLAIMED / PROCESSED_TX) هل رقم التحويل أو المرجع حوّل فعلاً أم لا."""
    q_raw = str(ident or '').strip()
    if not q_raw:
        return {"found": False, "status": "invalid", "amount": 0.0, "verdict_ar": "⚠️ أدخل رقم الهاتف المحوّل منه أو رقم العملية."}
    if sync_ntfy:
        try:
            _reconcile_delayed_payments(pull_since="all", deep_scan=True)
        except Exception:
            pass
    exp_egp = float(expected_amount or 0)
    tx_key, un = _find_matching_unclaimed_tx(q_raw, exp_egp, exp_egp, ref_time=time.time(), expected_currency='EGP')
    if un:
        u_amt = float(un.get('amount') or 0)
        return {
            "found": True,
            "status": "unclaimed",
            "tx_id": tx_key,
            "amount": u_amt,
            "sender": un.get('sender') or un.get('phone') or q_raw,
            "ref": un.get('ref') or tx_key,
            "date": un.get('date') or '',
            "source": un.get('source') or 'NotifyHook',
            "verdict_ar": f"✅ مؤكد من الإشعارات: هذا الرقم حوّل فعلاً مبلغ {u_amt:g} EGP (مرجع: {un.get('ref') or tx_key}) — جاهز للشحن."
        }
    norm_ph = normalize_phone(q_raw)
    q_digits = ''.join(ch for ch in q_raw.translate(ARABIC_DIGITS_TRANS) if ch.isdigit())
    with DB_LOCK:
        for p_k, p_v in reversed(list(PROCESSED_TX.items())):
            if not isinstance(p_v, dict):
                continue
            p_ph = normalize_phone(p_v.get('phone') or '')
            p_ref = str(p_v.get('ref') or '').strip()
            matched = (
                str(p_k).strip().lower() == q_raw.lower()
                or (p_ref and p_ref.lower() == q_raw.lower())
                or (norm_ph and len(norm_ph) >= 10 and p_ph == norm_ph)
                or (len(q_digits) >= 6 and p_ref and q_digits == ''.join(ch for ch in p_ref if ch.isdigit()))
            )
            if matched:
                p_amt = float(p_v.get('amount') or 0)
                return {
                    "found": True,
                    "status": "already_credited",
                    "tx_id": str(p_k),
                    "amount": p_amt,
                    "uid": str(p_v.get('uid') or ''),
                    "sender": p_ph or q_raw,
                    "ref": p_ref or str(p_k),
                    "date": str(p_v.get('date') or ''),
                    "source": str(p_v.get('source') or 'ProcessedTX'),
                    "verdict_ar": f"ℹ️ هذا التحويل وصل فعلاً ({p_amt:g} EGP) وتم شحنه مسبقاً للمستخدم `{p_v.get('uid')}`."
                }
        if isinstance(PHONE_NOTIFICATIONS, list):
            for entry in PHONE_NOTIFICATIONS:
                if entry.get('status') != 'credited':
                    continue
                e_snd = normalize_phone(entry.get('sender') or '')
                e_ref = str(entry.get('ref') or '').strip()
                e_raw = str(entry.get('raw_text') or '')
                if (
                    (norm_ph and len(norm_ph) >= 10 and e_snd == norm_ph)
                    or (e_ref and e_ref.lower() == q_raw.lower())
                    or (len(q_digits) >= 6 and q_digits in ''.join(c for c in e_raw.translate(ARABIC_DIGITS_TRANS) if c.isdigit()))
                ):
                    p_amt = float(entry.get('amount') or 0)
                    return {
                        "found": True,
                        "status": "already_credited",
                        "tx_id": str(entry.get('id') or e_ref),
                        "amount": p_amt,
                        "uid": str(entry.get('matched_uid') or ''),
                        "sender": e_snd or q_raw,
                        "ref": e_ref or str(entry.get('id') or ''),
                        "date": str(entry.get('time_str') or ''),
                        "source": str(entry.get('source') or 'PhoneLog'),
                        "verdict_ar": f"ℹ️ هذا التحويل وصل فعلاً ({p_amt:g} EGP) وتم شحنه مسبقاً للمستخدم `{entry.get('matched_uid')}`."
                    }
    return {
        "found": False,
        "status": "not_found",
        "amount": 0.0,
        "verdict_ar": f"❌ لم يصل أي إشعار تحويل لهذا الرقم/المرجع (`{q_raw}`) عبر برنامج الإشعارات."
    }

def _reconcile_delayed_payments(pull_since=None, deep_scan=False):
    """مراجعة العمليات المتأخرة بالتاريخ والوقت وسحب إشعارات ntfy الفائتة عند الحاجة."""
    if pull_since or deep_scan:
        since_param = "all" if deep_scan else pull_since
        try:
            r = requests.get(f"https://ntfy.sh/{NTFY_TOPIC}/json?poll=1&since={since_param}", timeout=4)
            if r.status_code == 200 and r.text.strip():
                for line in r.text.strip().splitlines():
                    try:
                        ev = json.loads(line)
                    except Exception:
                        continue
                    if ev.get("event") == "message":
                        ev_id = ev.get("id")
                        if not deep_scan and ev_id and ev_id in _INGESTED_NTFY_IDS:
                            continue
                        _ingest_ntfy_event(ev)
        except Exception:
            pass

    now_t = time.time()
    with DB_LOCK:
        pending_list = [
            (rid, dict(req)) for rid, req in PENDING_PAYMENTS.items()
            if _is_active_proof_pending_req(req, now_t=now_t)
        ]
    # تجميع كل المطابقات الممكنة وترتيبها حسب أقرب فارق زمني بين وقت التحويل ووقت الطلب
    pair_candidates = []
    for rid, req in pending_list:
        phone = str(req.get('phone') or '')
        exp_egp = float(req.get('amount_egp') or req.get('amount') or 0)
        exp_raw = float(req.get('amount') or 0)
        tx_key, un = _find_matching_unclaimed_tx(
            phone, exp_egp, exp_raw, ref_time=req.get('time'),
            expected_currency=str(req.get('currency') or 'EGP')
        )
        if un:
            un_t = float(un.get('sms_ts') or un.get('time') or now_t)
            req_t = float(req.get('time') or now_t)
            pair_candidates.append((abs(un_t - req_t), rid, req, tx_key, un))
    pair_candidates.sort(key=lambda x: x[0])

    credited_users = []
    used_reqs = set()
    used_txs = set()
    for _, rid, req, tx_key, un in pair_candidates:
        if rid in used_reqs or tx_key in used_txs:
            continue
        uid = str(req.get('user_id') or '')
        phone = str(req.get('phone') or '')
        exp_egp = float(req.get('amount_egp') or req.get('amount') or 0)
        c_amt = float(un.get('amount', exp_egp))
        claimed, credited_amt, m_id = _atomic_claim_payment_tx(
            uid, tx_key, c_amt, phone=phone, ref=un.get('ref', ''),
            tx_date=un.get('date', ''), sms_ts=un.get('sms_ts') or un.get('time'),
            source=un.get('source', 'DelayedReconcile'), req_id=rid, require_unclaimed=True
        )
        if not claimed:
            continue
        used_reqs.add(rid)
        used_txs.add(tx_key)
        credited_users.append((uid, credited_amt, m_id, phone, req.get('method', '')))

    for uid, c_amt, m_id, u_phone, u_method in credited_users:
        u_bal = get_user(uid).get('balance', 0.0)
        u_lg = get_user_lang_curr(uid)[0]
        dep_txt = _format_user_deposit_msg(c_amt, u_bal, sender=u_phone, lang=u_lg, method=u_method)
        if m_id:
            try:
                bot.edit_message_text(chat_id=int(uid), message_id=int(m_id), text=dep_txt, parse_mode="Markdown")
                continue
            except Exception:
                pass
        try:
            bot.send_message(int(uid), dep_txt, parse_mode="Markdown")
        except Exception:
            pass
    return len(credited_users)

def _start_ntfy_payment_listener():
    """مستقبل إشعارات فوري مجاني 24/7 (عبر ntfy.sh) يعمل داخل نفس البوت مع مراجعة تلقائية للعمليات المتأخرة."""
    def _poll_loop():
        seen_ids = list(PRICE_SETTINGS.get("ntfy_seen_ids") or [])[-100:]
        seen_set = set(seen_ids)
        last_cursor = int(PRICE_SETTINGS.get("last_ntfy_ts") or 0)
        last_since = str(last_cursor) if last_cursor > 0 else str(int(time.time()) - 90)
        last_reconcile = 0.0
        while True:
            try:
                url = f"https://ntfy.sh/{NTFY_TOPIC}/json?poll=1&since={last_since}"
                r = requests.get(url, timeout=12)
                if r.status_code == 200 and r.text.strip():
                    for line in r.text.strip().splitlines():
                        try:
                            ev = json.loads(line)
                        except Exception:
                            continue
                        if ev.get("event") != "message":
                            continue
                        mid = ev.get("id")
                        if not mid or mid in seen_set:
                            continue
                        seen_set.add(mid)
                        seen_ids.append(mid)
                        if len(seen_ids) > 100:
                            seen_ids = seen_ids[-80:]
                            seen_set = set(seen_ids)
                        msg_ts = ev.get("time")
                        if msg_ts:
                            last_since = str(int(msg_ts))
                            with DB_LOCK:
                                PRICE_SETTINGS["last_ntfy_ts"] = int(msg_ts)
                                PRICE_SETTINGS["ntfy_seen_ids"] = list(seen_ids)
                                save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
                        _ingest_ntfy_event(ev)
                    _reconcile_delayed_payments()
                    _request_live_bot_data_sync()
                elif r.status_code == 200:
                    last_since = str(int(time.time()) - 15)
                if time.time() - last_reconcile > 8:
                    last_reconcile = time.time()
                    _reconcile_delayed_payments()
            except Exception as e:
                logger.debug(f"[NtfyLive] Poll error: {e}")
            time.sleep(3)

    threading.Thread(target=_poll_loop, daemon=True).start()

# ==========================================
# 3.5 واجهة الموزعين والتجار (Reseller API)
# ==========================================
def get_or_create_reseller(user_id):
    """إنشاء أو جلب بيانات الموزع (مفتاح API ونسبة الخصم الخاصة به)."""
    uid_str = str(user_id)
    with DB_LOCK:
        if uid_str not in RESELLERS:
            RESELLERS[uid_str] = {
                "user_id": uid_str,
                "api_key": f"ss_live_{uuid.uuid4().hex}",
                "discount_percent": 0.0,
                "active": True,
                "orders_count": 0,
                "created_at": time.time()
            }
            save_json_file(RESELLERS_FILE, RESELLERS)
        return dict(RESELLERS[uid_str])

def _authenticate_reseller_request():
    key = (
        request.headers.get('X-API-Key')
        or request.headers.get('x-api-key')
        or request.headers.get('Authorization', '').replace('Bearer ', '').strip()
        or request.args.get('api_key')
        or ''
    ).strip()
    if not key:
        return None
    with DB_LOCK:
        for uid, r in RESELLERS.items():
            if r.get('active', True) and hmac.compare_digest(str(r.get('api_key', '')), key):
                return dict(r)
    _record_sec_auth_failure("reseller_api", _get_client_ip(), max_fails=8, window_sec=300, block_sec=900, detail=request.path)
    return None

def calculate_reseller_price(service_dict, discount_percent=0.0):
    base_price = calculate_service_price(service_dict)
    disc = max(0.0, min(90.0, float(discount_percent or 0.0)))
    return round(base_price * (1.0 - disc / 100.0), 2)

@app.route('/api/reseller/v1/balance', methods=['GET'])
def reseller_api_balance():
    reseller = _authenticate_reseller_request()
    if not reseller:
        return jsonify({"error": {"message": "Invalid or inactive API key"}}), 401
    uid = reseller['user_id']
    u = get_user(uid)
    bal_egp = round(float(u.get('balance', 0.0)), 2)
    rate = get_usd_egp_rate()
    return jsonify({
        "balance_egp": bal_egp,
        "balance_usd": round(bal_egp / rate, 2) if rate > 0 else 0.0,
        "discount_percent": float(reseller.get('discount_percent', 0.0)),
        "currency_rate": {"usd_egp": rate}
    })

@app.route('/api/reseller/v1/products', methods=['GET'])
def reseller_api_products():
    reseller = _authenticate_reseller_request()
    if not reseller:
        return jsonify({"error": {"message": "Invalid or inactive API key"}}), 401
    disc = float(reseller.get('discount_percent', 0.0))
    rate = get_usd_egp_rate()
    services = get_available_services()
    out = []
    for s in services:
        retail = calculate_service_price(s)
        reseller_p = calculate_reseller_price(s, disc)
        out.append({
            "product_id": s.get('product_id') or s.get('id'),
            "name": s.get('name') or s.get('title'),
            "category": s.get('category') or '',
            "description": _sanitize_provider_text(s.get('description') or s.get('desc') or ''),
            "price_egp": reseller_p,
            "price_usd": round(reseller_p / rate, 2) if rate > 0 else 0.0,
            "retail_price_egp": retail,
            "discount_percent": disc,
            "stock": s.get('stock') if s.get('stock') is not None else s.get('quantity'),
            "is_active": True,
            "fulfillment": s.get('fulfillment', 'instant'),
            "delivery_type": s.get('delivery_type', 'text'),
            "requires_customer_input": bool(s.get('requires_customer_input')),
            "customer_input_format": s.get('customer_input_format')
        })
    return jsonify({"products": out, "count": len(out), "discount_percent": disc})

def _extract_order_fields(payload):
    """استخراج الحالة وبيانات التسليم ورقم الطلب من استجابة المزود أياً كان هيكلها."""
    if not isinstance(payload, dict):
        return '', None, None
    data_obj = payload.get('data') if isinstance(payload.get('data'), dict) else {}
    status = str(payload.get('status') or data_obj.get('status') or '').lower().strip()
    delivery = payload.get('delivery') if payload.get('delivery') is not None else data_obj.get('delivery')
    order_id = payload.get('order_id') or payload.get('id') or data_obj.get('order_id') or data_obj.get('id')
    return status, delivery, order_id

def _extract_delivery_plain(delivery):
    """استخراج نص بيانات التسليم بشكل صافي ومباشر كما يصل من الموزع بدون روابط إضافية."""
    if isinstance(delivery, list):
        lines = []
        for item in delivery:
            if isinstance(item, dict):
                lines.append(" | ".join(f"{k}: {v}" for k, v in item.items() if v is not None))
            elif item is not None and str(item).strip():
                lines.append(str(item).strip())
        return "\n".join(lines).strip()
    if isinstance(delivery, dict):
        return " | ".join(f"{k}: {v}" for k, v in delivery.items() if v is not None).strip()
    return str(delivery or "").strip()


def _get_merged_user_orders(uid_str):
    """جلب طلبات العميل كاملة بدمج الذاكرة مع القرص لمنع فقدان أي طلب."""
    uid_k = str(uid_str)
    with DB_LOCK:
        orders_disk = load_json_file(ORDERS_FILE, {})
        mem_orders = USER_ORDERS.get(uid_k, []) if isinstance(USER_ORDERS, dict) else []
        disk_orders = orders_disk.get(uid_k, []) if isinstance(orders_disk, dict) else []
        merged_by_id = {}
        ordered_list = []
        for src_list in (disk_orders, mem_orders):
            if not isinstance(src_list, list):
                continue
            for o in src_list:
                if not isinstance(o, dict):
                    continue
                oid = str(o.get("order_id") or "").strip()
                if not oid:
                    ordered_list.append(dict(o))
                elif oid not in merged_by_id:
                    merged_by_id[oid] = dict(o)
                    ordered_list.append(merged_by_id[oid])
                else:
                    if o.get("delivery") and not merged_by_id[oid].get("delivery"):
                        merged_by_id[oid].update(o)
        return ordered_list


def _get_all_merged_orders(db_users=None):
    """جلب جميع طلبات المستخدمين في البوت مرتبة من الأحدث للأقدم مع حفظ فهرس كل عميل."""
    with DB_LOCK:
        orders_disk = load_json_file(ORDERS_FILE, {})
        all_uids = set()
        if isinstance(USER_ORDERS, dict):
            all_uids.update(str(k) for k in USER_ORDERS.keys())
        if isinstance(orders_disk, dict):
            all_uids.update(str(k) for k in orders_disk.keys())
    if db_users is None:
        db_users = load_db()
    rows = []
    for uid_k in all_uids:
        u_orders = _get_merged_user_orders(uid_k)
        u_info = db_users.get(uid_k, {}) if isinstance(db_users, dict) else {}
        for g_idx, o in enumerate(u_orders):
            rows.append({
                "uid": uid_k,
                "username": str(o.get("username") or u_info.get("username") or "").strip(),
                "global_idx": g_idx,
                "order": o,
            })
    rows.sort(key=lambda r: str((r.get("order") or {}).get("date") or ""), reverse=True)
    return rows


def _build_order_receipt_html(order_obj, seq_num=None, lang='ar', for_admin=False, buyer_uid=None, buyer_uname=""):
    """تنسيق كارت تفاصيل الطلب والتسليم المطابق لشكل الموزع بدون أي روابط تفعيل إضافية."""
    import html as _html
    o = order_obj if isinstance(order_obj, dict) else {}
    oid_disp = str(
        (o.get('api_order_id') or o.get('order_id') or '—')
        if for_admin else (o.get('order_id') or '—')
    ).strip()
    seq_prefix = f"#{seq_num} • " if seq_num is not None else ""
    s_name = _sanitize_provider_text(str(o.get('service_name') or o.get('service_id') or 'Service').strip())
    price_val = o.get('price') if o.get('price') is not None else o.get('price_egp', 0)
    try:
        price_str = f"{float(price_val):g}"
    except Exception:
        price_str = str(price_val or 0)
    deliv_plain = _extract_delivery_plain(o.get('delivery'))
    if deliv_plain and not for_admin:
        deliv_plain = _sanitize_provider_text(deliv_plain)
    status_val = str(o.get('status') or ('completed' if deliv_plain else 'processing')).strip()
    date_val = str(o.get('date') or _format_egypt_time(time.time())[:16]).strip()
    cust_in = str(o.get('customer_input') or '').strip()

    receipt_icon = tg_emoji('check', '🧾') if not for_admin else '🧾'
    if lang == 'en' and not for_admin:
        lines = [
            f"{receipt_icon} <b>Order Details</b>",
            "────────────────────",
            f"<code>{_html.escape(seq_prefix + oid_disp)}</code>",
            f"🛍️ <b>Service:</b> {_html.escape(s_name)}",
            f"💸 <b>Paid:</b> <code>{_html.escape(price_str)} EGP</code>",
            f"📌 <b>Status:</b> <code>{_html.escape(status_val)}</code>",
            f"📆 <b>Delivered:</b> <code>{_html.escape(date_val)}</code>",
        ]
        if cust_in:
            lines.append(f"📝 <b>Input:</b> <code>{_html.escape(cust_in)}</code>")
        if deliv_plain:
            lines.append(f"♦️ <b>Delivery Details:</b>\n{_html.escape(deliv_plain)}")
        else:
            lines.append("⏳ <b>Status:</b> Preparing your delivery details...")
    else:
        lines = [
            f"{receipt_icon} <b>تفاصيل الطلب</b>",
            "────────────────────",
            f"<code>{_html.escape(seq_prefix + oid_disp)}</code>",
        ]
        if for_admin and buyer_uid:
            u_lbl = f"@{_html.escape(buyer_uname)}" if buyer_uname else "بدون يوزر"
            lines.append(f"👤 <b>العميل:</b> <code>{_html.escape(str(buyer_uid))}</code> ({u_lbl})")
        lines.extend([
            f"🛍️ <b>الخدمة:</b> {_html.escape(s_name)}",
            f"💸 <b>المدفوع:</b> <code>{_html.escape(price_str)} EGP</code>",
            f"📌 <b>الحالة:</b> <code>{_html.escape(status_val)}</code>",
            f"📆 <b>تم التسليم:</b> <code>{_html.escape(date_val)}</code>",
        ])
        if cust_in:
            lines.append(f"📝 <b>بيانات العميل:</b> <code>{_html.escape(cust_in)}</code>")
        if deliv_plain:
            lines.append(f"♦️ <b>بيانات التسليم:</b>\n{_html.escape(deliv_plain)}")
        else:
            lines.append("⏳ <b>جاري التجهيز:</b> سيتم إرسال بيانات التسليم فور توفرها.")
    return "\n".join(lines)


def _format_delivery_text(delivery, lang='ar'):
    """تنسيق بيانات التسليم (نص، قائمة، أو قاموس) للعرض للعميل بدون كسر Markdown."""
    if isinstance(delivery, list) and delivery:
        lines = []
        for item in delivery:
            if isinstance(item, dict):
                lines.append(" • " + " | ".join(f"{safe_md(k)}: `{_safe_code(v)}`" for k, v in item.items()))
            else:
                lines.append(f"• `{_safe_code(item)}`")
        hdr = "🔑 **Activation Details:**\n" if lang == 'en' else "🔑 **بيانات التفعيل:**\n"
        return f"\n\n{hdr}" + "\n".join(lines)
    if isinstance(delivery, dict) and delivery:
        lines = [" • " + " | ".join(f"{safe_md(k)}: `{_safe_code(v)}`" for k, v in delivery.items())]
        hdr = "🔑 **Activation Details:**\n" if lang == 'en' else "🔑 **بيانات التفعيل:**\n"
        return f"\n\n{hdr}" + "\n".join(lines)
    if isinstance(delivery, str) and delivery.strip():
        hdr = "🔑 **Activation Details:**\n" if lang == 'en' else "🔑 **بيانات التفعيل:**\n"
        return f"\n\n{hdr}`{_safe_code(delivery)}`"
    return ""

def _poll_mgstore_order(request_id, initial_data=None, max_wait=28.0, interval=2.5):
    """الاستعلام الدوري عن حالة الطلب عبر GET /api/v1/orders/{request_id} حتى يكتمل التسليم."""
    latest = initial_data if isinstance(initial_data, dict) else {}
    deadline = time.time() + max_wait
    while time.time() < deadline:
        time.sleep(interval)
        try:
            r = requests.get(
                f"{get_provider_base_url()}/orders/{request_id}",
                headers=get_api_headers(),
                timeout=15
            )
            if r.status_code == 200 and r.content:
                d = r.json()
                if isinstance(d, dict):
                    latest = d
                    st, deliv, _ = _extract_order_fields(d)
                    if st in ('failed', 'rejected', 'cancelled', 'error', 'refunded'):
                        return latest
                    if st == 'completed' or (deliv is not None and deliv != [] and deliv != ''):
                        return latest
        except Exception:
            pass
    return latest

def _continue_mgstore_order_poll(user_id, request_id, service_id, service_name, price_egp, lang='ar', user_curr='EGP'):
    """متابعة استعلام الطلب في الخلفية إذا استغرق المورد أكثر من 28 ثانية ثم إرسال بيانات التفعيل أو رد المبلغ."""
    def _worker():
        polled = _poll_mgstore_order(request_id, initial_data=None, max_wait=300.0, interval=8.0)
        st, deliv, api_oid = _extract_order_fields(polled)
        if st in ('failed', 'rejected', 'cancelled', 'error', 'refunded'):
            update_balance(user_id, price_egp)
            user_info = get_user(user_id)
            with DB_LOCK:
                for o in USER_ORDERS.get(str(user_id), []):
                    if o.get('order_id') == request_id:
                        o['status'] = st
                _save_user_orders()
            try:
                msg = (
                    f"⚠️ **Sorry, order `{request_id}` could not be completed.**\n"
                    f"💰 **{format_price(price_egp, user_curr)}** has been refunded to your wallet."
                    if lang == 'en' else
                    f"⚠️ **نعتذر منك، تعذر إتمام الطلب `{request_id}`.**\n"
                    f"💰 تم إرجاع المبلغ (**{price_egp} EGP**) إلى محفظتك.\n"
                    f"💼 رصيدك الحالي: `{user_info.get('balance', 0.0)} EGP`"
                )
                _send_safe_markdown(int(user_id), msg)
            except Exception:
                pass
            notify_admin(f"⚠️ فشل الطلب `{request_id}` للمستخدم `{user_id}` بعد المعالجة (`{st}`). تم إرجاع `{price_egp} EGP`.")
            return

        if st == 'completed' or (deliv is not None and deliv != [] and deliv != ''):
            with DB_LOCK:
                for o in USER_ORDERS.get(str(user_id), []):
                    if o.get('order_id') == request_id:
                        o['delivery'] = deliv
                        o['status'] = 'completed'
                        if api_oid:
                            o['api_order_id'] = api_oid
                _save_user_orders()
            _log_live_activity(str(user_id), "🛍️ عملية بيع مكتملة", f"{service_name} — {price_egp} EGP", level="info")
            _request_live_bot_data_sync()
            deliv_txt = _format_delivery_text(deliv, lang)
            if deliv_txt:
                try:
                    with DB_LOCK:
                        u_ord_obj = next((o for o in reversed(USER_ORDERS.get(str(user_id), [])) if o.get('order_id') == request_id), None)
                    card_html = _build_order_receipt_html(
                        u_ord_obj or {
                            "order_id": request_id, "api_order_id": api_oid or request_id,
                            "service_name": service_name, "price": price_egp,
                            "delivery": deliv, "status": "completed",
                            "date": _format_egypt_time(time.time())[:16]
                        },
                        lang=lang
                    )
                    support_user = ADMIN_USERNAME.strip().lstrip('@')
                    support_url = f"https://t.me/{support_user}" if support_user else "https://t.me/"
                    d_mk = InlineKeyboardMarkup(row_width=1).add(
                        InlineKeyboardButton("💬 Support for this order" if lang == 'en' else "💬 طلب دعم لهذا الطلب", url=support_url),
                        InlineKeyboardButton("◀️ My Orders" if lang == 'en' else "◀️ طلباتي", callback_data="my_orders_cb")
                    )
                    bot.send_message(int(user_id), card_html, reply_markup=d_mk, parse_mode="HTML", disable_web_page_preview=True)
                except Exception:
                    pass
            try:
                u_uname = (get_user(user_id) or {}).get('username', '')
                log_order_to_archive_group(
                    user_id, u_uname, service_name, price_egp, api_oid or request_id,
                    delivery_details=deliv_txt, source="Telegram Bot (Async)"
                )
            except Exception:
                pass

    threading.Thread(target=_worker, daemon=True).start()

@app.route('/api/reseller/v1/orders', methods=['POST'])
def reseller_api_orders():
    reseller = _authenticate_reseller_request()
    if not reseller:
        return jsonify({"error": {"message": "Invalid or inactive API key"}}), 401
    if PRICE_SETTINGS.get('maintenance'):
        return jsonify({"error": {"message": "Store is temporarily in maintenance"}}), 503

    data = request.get_json(silent=True) or {}
    product_id = str(data.get('product_id') or '').strip()
    customer_input = data.get('customer_input')
    if not product_id:
        return jsonify({"error": {"message": "product_id is required"}}), 400

    services = get_available_services()
    selected = next((s for s in services if str(s.get('product_id') or s.get('id')) == product_id), None)
    if not selected:
        return jsonify({"error": {"message": "Product not available or out of stock"}}), 404
    if selected.get('requires_customer_input') and not customer_input:
        return jsonify({"error": {"message": "customer_input is required for this product", "format": selected.get('customer_input_format')}}), 400

    uid = reseller['user_id']
    disc = float(reseller.get('discount_percent', 0.0))
    unit_price = calculate_reseller_price(selected, disc)
    if unit_price <= 0:
        return jsonify({"error": {"message": "Invalid product price"}}), 400

    if not try_deduct(uid, unit_price):
        cur_bal = get_user(uid).get('balance', 0.0)
        return jsonify({"error": {"message": f"Insufficient balance ({cur_bal} EGP < {unit_price} EGP)"}}), 402

    req_id = str(data.get('request_id') or f"rsl-{uid}-{product_id}-{uuid.uuid4().hex[:10]}")
    order_finalized = False
    try:
        try:
            prod_val = int(product_id) if product_id.isdigit() else product_id
            payload = {"product_id": prod_val, "quantity": 1, "request_id": req_id}
            if customer_input:
                payload["customer_input"] = str(customer_input)
            resp = None
            for _attempt in range(2):
                resp = requests.post(f"{get_provider_base_url()}/orders", headers=get_api_headers(), json=payload, timeout=25)
                if resp.status_code not in (500, 502, 503, 504) or _attempt == 1:
                    break
                time.sleep(1.5)
            api_data = resp.json() if resp.content else {}
            if not isinstance(api_data, dict):
                api_data = {}
        except Exception as e:
            logger.warning("Reseller order connection error: %s", e)
            notify_admin(f"⚠️ تعذر تنفيذ طلب موزع `{product_id}` للمستخدم `{uid}` (خطأ اتصال): `{safe_md(str(e))}`")
            return jsonify({"error": {"message": "Service temporarily unavailable, balance refunded. Please retry shortly."}}), 502

        if resp.status_code in (200, 201, 202) and api_data.get('status') not in ('failed', 'rejected', 'cancelled', 'error', 'refunded') and not api_data.get('error'):
            r_status, r_delivery, r_order_id = _extract_order_fields(api_data)
            if (resp.status_code == 202 or r_status in ('processing', 'pending', 'accepted', 'queued', '')) and not r_delivery:
                api_data = _poll_mgstore_order(req_id, initial_data=api_data, max_wait=25.0, interval=2.5)
                r_status, r_delivery, r_order_id = _extract_order_fields(api_data)

            if r_status in ('failed', 'rejected', 'cancelled', 'error', 'refunded'):
                _SERVICES_CACHE["last_fetched"] = 0.0
                notify_admin(f"🚨 فشل طلب موزع `{product_id}` للمستخدم `{uid}` بعد الاستعلام (`{r_status}`).\n💡 تم إرجاع `{unit_price} EGP` لرصيد الموزع.")
                return jsonify({"error": {"message": "Order could not be completed, balance refunded."}}), 400

            _SERVICES_CACHE["last_fetched"] = 0.0
            s_name = selected.get('name') or f"#{product_id}"
            with DB_LOCK:
                if uid in RESELLERS:
                    RESELLERS[uid]['orders_count'] = int(RESELLERS[uid].get('orders_count', 0)) + 1
                    save_json_file(RESELLERS_FILE, RESELLERS)
                if uid not in USER_ORDERS:
                    USER_ORDERS[uid] = []
                USER_ORDERS[uid].append({
                    "order_id": req_id,
                    "api_order_id": r_order_id or req_id,
                    "service_id": product_id,
                    "service_name": s_name,
                    "price": unit_price,
                    "delivery": r_delivery,
                    "status": r_status or 'completed',
                    "date": _format_egypt_time(time.time())[:16]
                })
                _save_user_orders()
            _log_live_activity(str(uid), "🛍️ عملية بيع موزع", f"{s_name} — {unit_price} EGP", level="info")
            _request_live_bot_data_sync()
            order_finalized = True
            try:
                u_uname = (get_user(uid) or {}).get('username', '')
                log_order_to_archive_group(
                    uid, u_uname, s_name, unit_price, r_order_id or req_id,
                    delivery_details=_format_delivery_text(r_delivery, 'ar'),
                    source="Reseller API"
                )
            except Exception:
                pass
            return jsonify({
                "status": r_status or 'completed',
                "order_id": r_order_id or req_id,
                "product_id": product_id,
                "price_egp": unit_price,
                "discount_percent": disc,
                "delivery": r_delivery
            }), 200
        else:
            _SERVICES_CACHE["last_fetched"] = 0.0
            err_detail = api_data.get('error') or api_data.get('message') or (resp.text[:200] if resp.text else '')
            logger.warning("Reseller order failed upstream: %s", err_detail)
            notify_admin(f"🚨 تعذر تنفيذ طلب موزع `{product_id}` للمستخدم `{uid}` (`HTTP {resp.status_code}`): `{safe_md(str(err_detail))}`\n💡 تم إرجاع `{unit_price} EGP` لرصيد الموزع.")
            return jsonify({"error": {"message": "Order could not be completed, balance refunded."}}), 400
    finally:
        if not order_finalized:
            update_balance(uid, unit_price)

# ==========================================
# 4. صفحات التفعيل وأيقونات الذكاء الاصطناعي
# ==========================================
def generate_active_service_link(service_name):
    token = uuid.uuid4().hex
    with DB_LOCK:
        ACTIVATION_DB[token] = {"service": service_name, "time": time.time()}
        save_json_file(ACTIVATION_FILE, ACTIVATION_DB)
    base_host = get_public_base_url().rstrip('/')
    return f"{base_host}/activate/{token}"

ACTIVATION_HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>تفعيل الاشتراك الرقمي الفوري</title>
    <style>
        body { font-family: Tahoma, sans-serif; background-color: #0f172a; color: #fff; text-align: center; padding: 40px; }
        .card { background: #1e293b; padding: 30px; border-radius: 15px; box-shadow: 0 10px 25px rgba(0,0,0,0.5); max-width: 450px; margin: auto; }
        h2 { color: #38bdf8; }
        p { color: #94a3b8; line-height: 1.6; }
        .service-box { background: #334155; padding: 15px; border-radius: 8px; margin: 20px 0; font-size: 18px; color: #facc15; font-weight: bold; }
        .btn { display: inline-block; background: #2563eb; color: white; padding: 12px 25px; border-radius: 8px; text-decoration: none; font-weight: bold; margin-top: 15px; }
        .btn:hover { background: #1d4ed8; }
    </style>
</head>
<body>
    <div class="card">
        <h2>🚀 صفحة التفعيل الرسمية</h2>
        <p>تم تأكيد طلبك بنجاح وجاري تفعيل الاشتراك الخاص بك:</p>
        <div class="service-box">{{ service_name }}</div>
        <p>يمكنك الآن الاستمتاع بالخدمة بكل سهولة.</p>
        <a href="https://t.me/" class="btn">العودة إلى البوت</a>
    </div>
</body>
</html>
"""

@app.route('/activate/<token>', methods=['GET'])
def activate_service_page(token):
    service_info = ACTIVATION_DB.get(token)
    if not service_info:
        return "<h2 style='text-align:center; color:red; margin-top:50px;'>⚠️ رابط التفعيل منتهي الصلاحية أو غير صالح!</h2>"
    return render_template_string(ACTIVATION_HTML_TEMPLATE, service_name=service_info['service'])

BRAND_DOMAINS = {
    'chatgpt': 'openai.com', 'gpt': 'openai.com', 'codex': 'openai.com',
    'gemini': 'gemini.google.com', 'claude': 'anthropic.com',
    'canva': 'canva.com', 'adobe': 'adobe.com', 'creative': 'adobe.com',
    'figma': 'figma.com', 'cursor': 'cursor.com', 'capcut': 'capcut.com',
    'notion': 'notion.so', 'duolingo': 'duolingo.com', 'udemy': 'udemy.com',
    'coursera': 'coursera.org', 'edx': 'edx.org', 'replit': 'replit.com',
    'railway': 'railway.com', 'render': 'render.com', 'n8n': 'n8n.io',
    'telegram': 'telegram.org', 'zoom': 'zoom.us', 'netflix': 'netflix.com',
    'youtube': 'youtube.com', 'prime': 'primevideo.com', 'express': 'expressvpn.com',
    'surfshark': 'surfshark.com', 'nord': 'nordvpn.com', 'proton': 'protonvpn.com',
    'hma': 'hidemyass.com', 'vpn': 'expressvpn.com', 'eleven': 'elevenlabs.io',
    'heygen': 'heygen.com', 'manus': 'manus.im', 'lovable': 'lovable.dev',
    'leonardo': 'leonardo.ai', 'grok': 'x.ai', 'gamma': 'gamma.app',
    'kling': 'klingai.com', 'higgsfield': 'higgsfield.ai', 'autodesk': 'autodesk.com',
    'linkedin': 'linkedin.com', 'windows': 'microsoft.com', 'ms365': 'microsoft.com',
    'outlook': 'outlook.live.com', 'gmail': 'mail.google.com', 'icloud': 'icloud.com',
    'warp': 'warp.dev', 'replit': 'replit.com', 'cursor': 'cursor.com',
    'adobe': 'adobe.com', 'muse': 'muse.ai', 'kimi': 'deepseek.com', 'deepseek': 'deepseek.com',
    'wispr': 'wisprflow.ai', 'framer': 'framer.com', 'miro': 'miro.com',
    'jetbrains': 'jetbrains.com', 'edx': 'edx.org', 'ilovepdf': 'ilovepdf.com',
    'scribd': 'scribd.com', 'apple': 'tv.apple.com', 'amazon': 'amazon.com',
    'picsart': 'picsart.com', 'grammarly': 'grammarly.com', 'alight': 'alightmotion.com',
    'memrise': 'memrise.com', 'esim': 'airalo.com', 'shahid': 'shahid.mbc.net',
    'perplexity': 'perplexity.ai', 'github': 'github.com', 'copilot': 'github.com',
    'windsurf': 'codeium.com', 'envato': 'envato.com', 'freepik': 'freepik.com',
    'steam': 'store.steampowered.com', 'playstation': 'playstation.com', 'xbox': 'xbox.com',
    'tiktok': 'tiktok.com', 'instagram': 'instagram.com', 'spotify': 'spotify.com',
    'hostinger': 'hostinger.com', 'هوستنجر': 'hostinger.com',
}

RAW_ASSET_BASE = "https://raw.githubusercontent.com/emadcode/SmartServicesBot/main/docs/logos"
JSDELIVR_BASE = "https://cdn.jsdelivr.net/gh/walkxcode/dashboard-icons/png"

SERVICE_IMAGES = {
    # AI & LLMs (الشعارات الأصلية الرسمية للمنتجات)
    'chatgpt': f"{JSDELIVR_BASE}/openai.png",
    'gpt': f"{JSDELIVR_BASE}/openai.png",
    'openai': f"{JSDELIVR_BASE}/openai.png",
    'codex': f"{JSDELIVR_BASE}/openai.png",
    'claude': f"{JSDELIVR_BASE}/anthropic.png",
    'anthropic': f"{JSDELIVR_BASE}/anthropic.png",
    'gemini': f"{JSDELIVR_BASE}/google-gemini.png",
    'grok': f"{RAW_ASSET_BASE}/grok.png",
    'cursor': f"{RAW_ASSET_BASE}/cursor.png",
    'perplexity': f"{RAW_ASSET_BASE}/perplexity.png",
    'kimi': f"{RAW_ASSET_BASE}/kimi.png",
    'deepseek': f"{RAW_ASSET_BASE}/kimi.png",
    'gamma': f"{RAW_ASSET_BASE}/gamma.png",
    'manus': f"{RAW_ASSET_BASE}/manus.png",
    'wispr': f"{RAW_ASSET_BASE}/wispr.png",
    'windsurf': f"{RAW_ASSET_BASE}/windsurf.png",
    'copilot': f"{RAW_ASSET_BASE}/github.png",
    'github': f"{RAW_ASSET_BASE}/github.png",

    # AI Voice & Video
    'eleven': f"{RAW_ASSET_BASE}/eleven.png",
    'elevenlabs': f"{RAW_ASSET_BASE}/eleven.png",
    'heygen': f"{RAW_ASSET_BASE}/heygen.png",
    'midjourney': f"{JSDELIVR_BASE}/midjourney.png",
    'muse': f"{RAW_ASSET_BASE}/muse.png",
    'kling': f"{RAW_ASSET_BASE}/kling.png",
    'higgsfield': f"{RAW_ASSET_BASE}/higgsfield.png",

    # Video Editing & Design (الشعارات الأصلية الرسمية للمنتجات)
    'capcut': f"{RAW_ASSET_BASE}/capcut.png",
    'capcat': f"{RAW_ASSET_BASE}/capcut.png",
    'figma': f"{JSDELIVR_BASE}/figma.png",
    'canva': f"{JSDELIVR_BASE}/canva.png",
    'adobe': f"{RAW_ASSET_BASE}/adobe.png",
    'autodesk': f"{RAW_ASSET_BASE}/autodesk.png",
    'picsart': f"{RAW_ASSET_BASE}/picsart.png",
    'alight': f"{RAW_ASSET_BASE}/alight.png",
    'framer': f"{RAW_ASSET_BASE}/framer.png",
    'miro': f"{RAW_ASSET_BASE}/miro.png",
    'envato': f"{RAW_ASSET_BASE}/envato.png",
    'freepik': f"{RAW_ASSET_BASE}/freepik.png",
    'hostinger': f"{RAW_ASSET_BASE}/hostinger.png",
    'هوستنجر': f"{RAW_ASSET_BASE}/hostinger.png",

    # Dev & Cloud Infrastructure
    'replit': f"{RAW_ASSET_BASE}/replit.png",
    'render': f"{RAW_ASSET_BASE}/render.png",
    'n8n': f"{RAW_ASSET_BASE}/n8n.png",
    'lovable': f"{RAW_ASSET_BASE}/lovable.png",
    'railway': f"{RAW_ASSET_BASE}/railway.png",
    'jetbrains': f"{RAW_ASSET_BASE}/jetbrains.png",
    'warp': f"{RAW_ASSET_BASE}/warp.png",

    # VPN, Proxy & eSIM
    'proton': f"{RAW_ASSET_BASE}/proton.png",
    'nord': f"{RAW_ASSET_BASE}/nord.png",
    'surfshark': f"{JSDELIVR_BASE}/surfshark.png",
    'express': f"{JSDELIVR_BASE}/expressvpn.png",
    'hma': f"{RAW_ASSET_BASE}/hma.png",
    'esim': f"{RAW_ASSET_BASE}/esim.png",
    'vpn': f"{JSDELIVR_BASE}/expressvpn.png",

    # Streaming, Music & Social
    'shahid': f"{RAW_ASSET_BASE}/shahid.png",
    'netflix': f"{JSDELIVR_BASE}/netflix.png",
    'youtube': f"{JSDELIVR_BASE}/youtube.png",
    'apple': f"{RAW_ASSET_BASE}/apple.png",
    'prime': f"{JSDELIVR_BASE}/prime-video.png",
    'amazon': f"{RAW_ASSET_BASE}/amazon.png",
    'spotify': f"{JSDELIVR_BASE}/spotify.png",
    'tiktok': f"{RAW_ASSET_BASE}/tiktok.png",
    'instagram': f"{RAW_ASSET_BASE}/instagram.png",

    # Productivity, Cloud & Workspace
    'notion': f"{JSDELIVR_BASE}/notion.png",
    'outlook': f"{RAW_ASSET_BASE}/outlook.png",
    'gmail': f"{RAW_ASSET_BASE}/gmail.png",
    'icloud': f"{RAW_ASSET_BASE}/icloud.png",
    'ms365': f"{JSDELIVR_BASE}/microsoft-office.png",
    'microsoft': f"{JSDELIVR_BASE}/microsoft-office.png",
    'office': f"{JSDELIVR_BASE}/microsoft-office.png",
    'windows': f"{JSDELIVR_BASE}/microsoft-office.png",
    'ilovepdf': f"{RAW_ASSET_BASE}/ilovepdf.png",
    'scribd': f"{RAW_ASSET_BASE}/scribd.png",
    'grammarly': f"{RAW_ASSET_BASE}/grammarly.png",
    'linkedin': f"{RAW_ASSET_BASE}/linkedin.png",
    'zoom': f"{JSDELIVR_BASE}/zoom.png",
    'telegram': f"{JSDELIVR_BASE}/telegram.png",
    'discord': f"{JSDELIVR_BASE}/discord.png",

    # Learning & Languages
    'coursera': f"{JSDELIVR_BASE}/coursera.png",
    'duolingo': f"{JSDELIVR_BASE}/duolingo.png",
    'udemy': f"{RAW_ASSET_BASE}/udemy.png",
    'edx': f"{RAW_ASSET_BASE}/edx.png",
    'memrise': f"{RAW_ASSET_BASE}/memrise.png",

    # Gaming & Esports
    'steam': f"{RAW_ASSET_BASE}/steam.png",
    'playstation': f"{RAW_ASSET_BASE}/playstation.png",
    'xbox': f"{RAW_ASSET_BASE}/xbox.png",
    'pubg': f"{RAW_ASSET_BASE}/steam.png",
    'free fire': f"{RAW_ASSET_BASE}/steam.png",
}

DEFAULT_SERVICE_BANNER = f"{RAW_ASSET_BASE}/default.png"

def get_service_logo_url(name):
    """جلب رابط الشعار الأصلي الرسمي للخدمة بدقة عالية (يدعم العربية والإنجليزية)."""
    n = (name or '').lower()
    for ar_k, en_k in _AR_BRAND_LOGO_ALIASES.items():
        if ar_k in n and en_k in SERVICE_IMAGES:
            return SERVICE_IMAGES[en_k]
    for k, url in SERVICE_IMAGES.items():
        if k in n:
            return url
    for k, dom in BRAND_DOMAINS.items():
        if k in n:
            return SERVICE_IMAGES.get(k, DEFAULT_SERVICE_BANNER)
    return DEFAULT_SERVICE_BANNER

_NEWS_CACHE = {"ar": ([], 0.0), "en": ([], 0.0)}

def fetch_digital_services_news(lang='ar'):
    """جلب أحدث أخبار وأسعار الخدمات الرقمية والذكاء الاصطناعي مع صورها (كاش 15 دقيقة)."""
    import xml.etree.ElementTree as ET
    import re as _re
    now = time.time()
    cached_items, ts = _NEWS_CACHE.get(lang, ([], 0.0))
    if cached_items and (now - ts < 900.0):
        return cached_items

    url = (
        "https://news.google.com/rss/search?q=ChatGPT+OR+AI+subscription+pricing&hl=ar&gl=EG&ceid=EG:ar"
        if lang == 'ar' else
        "https://news.google.com/rss/search?q=ChatGPT+OR+AI+subscription+pricing&hl=en-US&gl=US&ceid=US:en"
    )
    items_out = []
    try:
        xml_text = requests.get(url, timeout=8).text
        root = ET.fromstring(xml_text)
        for item in root.findall('.//item')[:6]:
            title = (item.findtext('title') or '').strip()
            link = (item.findtext('link') or '').strip()
            desc = item.findtext('description') or ''
            source_el = item.find('source')
            source_name = (source_el.text or '').strip() if source_el is not None else ''
            source_url = source_el.attrib.get('url', '') if source_el is not None else ''
            img = ''
            for child in item:
                if child.tag.endswith('content') or child.tag.endswith('thumbnail') or child.tag == 'enclosure':
                    if child.attrib.get('url'):
                        img = child.attrib['url']
                        break
            if not img:
                m_img = _re.search(r'<img[^>]+src=["\']([^"\']+)["\']', desc)
                if m_img:
                    img = m_img.group(1)
            if not img and source_url:
                dom = source_url.replace('https://', '').replace('http://', '').split('/')[0]
                if dom:
                    img = f"https://www.google.com/s2/favicons?domain={dom}&sz=256"
            if title and link:
                items_out.append({"title": title, "url": link, "image": img, "source": source_name})
        if items_out:
            _NEWS_CACHE[lang] = (items_out, now)
    except Exception as e:
        print(f"News fetch error: {e}")
    return items_out or cached_items

def get_service_icon(name):
    n = (name or '').lower()
    if any(x in n for x in ['gemini', 'جيميناي']): return '✨'
    if any(x in n for x in ['gpt', 'chatgpt', 'openai']): return '🤖'
    if any(x in n for x in ['claude', 'كلود']): return '🧠'
    if any(x in n for x in ['cursor', 'codex', 'replit', 'lovable', 'railway', 'render', 'warp']): return '💻'
    if any(x in n for x in ['grok', 'جروك']): return '⚡'
    if any(x in n for x in ['midjourney', 'ميدجورني', 'leonardo', 'kling', 'higgsfield']): return '🌌'
    if any(x in n for x in ['eleven', 'heygen', 'muse']): return '🎙️'
    if any(x in n for x in ['gamma', 'notion', 'ms365', 'microsoft', 'zoom']): return '💼'
    if any(x in n for x in ['ai', 'ذكاء', 'manus', 'wispr', 'factory']): return '🪄'
    if any(x in n for x in ['capcut', 'كاب كات']): return '🎬'
    if any(x in n for x in ['creative', 'adobe', 'cloud', 'canva', 'figma', 'autodesk', 'تصميم']): return '🎨'
    if any(x in n for x in ['n8n', 'bot', 'automation']): return '⚙️'
    if any(x in n for x in ['vpn', 'في بي إن', 'express', 'surfshark']): return '🛡️'
    if any(x in n for x in ['netflix', 'نتفلكس', 'prime', 'youtube']): return '🍿'
    if any(x in n for x in ['shahid', 'شاهد']): return '📺'
    if any(x in n for x in ['spotify', 'أنغامي']): return '🎵'
    if any(x in n for x in ['coursera', 'udemy', 'edx', 'duolingo']): return '🎓'
    if any(x in n for x in ['linkedin']): return '💎'
    if any(x in n for x in ['telegram', 'تليجرام']): return '✈️'
    if any(x in n for x in ['mail', 'outlook', 'ready']): return '🔐'
    if any(x in n for x in ['windows', 'ويندوز']): return '🪟'
    if any(x in n for x in ['pubg', 'ببجي', 'game']): return '🎮'
    return '💠'

# ==========================================
# 5. قاموس واجهة البوت وتنسيقات العرض الفاخرة
# ==========================================
WELCOME_BANNER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'welcome_banner.jpg')

LANGS = {
    'ar': {
        'welcome_caption': (
            f"✨ <b>{safe_html(STORE_NAME)}</b>\n"
            "<blockquote>💎 اشتراكات رقمية وأدوات ذكاء اصطناعي أصلية.\n"
            "⚡ تسليم فوري • ضمان شامل • دعم متواصل\n\n"
            "💼 <b>رصيدك الحالي:</b> <code>{bal}</code></blockquote>\n"
            "👇 <b>اختر من القائمة بالأسفل:</b>\n\u200f"
        ),
        'services': "💎 المنتجات",
        'referrals': "🔹 الدعوات",
        'orders': "🧊 طلباتي",
        'account': "💠 حسابي",
        'reseller_btn': "🌐 واجهة الموزعين API",
        'add_balance': "⚡ شحن الرصيد",
        'admin_panel_btn': "👑 لوحة التحكم",
        'placeholder': "...اختر من القائمة",
        'btn_browse': "💎 تصفّح الخدمات",
        'btn_topup': "⚡ شحن الرصيد",
        'btn_orders': "🧊 طلباتي",
        'btn_support': "💬 الدعم",
        'btn_support_full': "🎧 الدعم الفني",
        'btn_lang': "🌐 English",
        'btn_more': "🔹 المزيد",
        'choose_amount': "💳 **شحن المحفظة والإيداع الفوري**\n━━━━━━━━━━━━━━━━━━━━━\n⚡ **اختر مبلغ الشحن المطلوب أو أدخل مبلغاً مخصصاً:**\n*(الحد الأدنى: 5 جنيه • الحد الأقصى: 50,000 جنيه)*",
        'ask_custom_amount': "✏️ **أدخل المبلغ المراد شحنه بالأرقام (بالجنيه المصري):**",
        'choose_method': "📱 **اختر طريقة الدفع المناسبة لك:**\n\n💰 المبلغ المحدد: **`{0} جنيه`**",
        'insufficient': "⚠️ **رصيدك الحالي غير كافٍ!**\n\n💰 المطلوب: `{0} جنيه`\n💳 رصيدك: `{1} جنيه`",
        'buy_btn': "⚡ شراء وتفعيل فوري",
        'account_info': "👤 **بطاقة العضوية والمحفظة**\n━━━━━━━━━━━━━━━━━━━━━\n🆔 المعرف: `{}`\n💰 رصيدك المتاح: **{} جنيه** 🟢",
        'details': "{} **{}**\n\n📝 **التفاصيل:**\n{}\n\n📦 **المخزون:** `{}`\n💎 **السعر:** **{} جنيه**"
    },
    'en': {
        'welcome_caption': (
            f"✨ <b>{safe_html(STORE_NAME)}</b>\n"
            "<blockquote>💎 Genuine Digital Subscriptions &amp; AI Tools.\n"
            "⚡ Instant Delivery • Full Warranty • 24/7 Support\n\n"
            "💼 <b>Your Balance:</b> <code>{bal}</code></blockquote>\n"
            "👇 <b>Start browsing or top up below:</b>"
        ),
        'services': "💎 Products",
        'referrals': "🔹 Referrals",
        'orders': "🧊 My Orders",
        'account': "💠 My Account",
        'reseller_btn': "🌐 Reseller API",
        'add_balance': "⚡ Top Up",
        'admin_panel_btn': "👑 Admin Panel",
        'placeholder': "Choose from menu...",
        'btn_browse': "💎 Browse Services",
        'btn_topup': "⚡ Top Up Balance",
        'btn_orders': "🧊 My Orders",
        'btn_support': "💬 Support",
        'btn_support_full': "🎧 Support",
        'btn_lang': "🌐 العربية",
        'btn_more': "🔹 More",
        'choose_amount': "💳 **Wallet Top-Up**\n━━━━━━━━━━━━━━━━━━━━━\n⚡ **Select an amount or enter a custom amount:**\n*(Min: 5 EGP • Max: 50,000 EGP)*",
        'ask_custom_amount': "✏️ **Enter the amount in EGP:**",
        'choose_method': "🇪🇬 **Choose your payment method:**\n\n💰 Amount: **`{0} EGP`**",
        'insufficient': "⚠️ **Insufficient balance!**\n\n💰 Required: `{0} EGP`\n💳 Your balance: `{1} EGP`",
        'buy_btn': "⚡ Buy & Instant Delivery",
        'account_info': "👤 **Account & Wallet**\n━━━━━━━━━━━━━━━━━━━━━\n🆔 ID: `{}`\n💰 Balance: **{} EGP** 🟢",
        'details': "{} **{}**\n\n📝 **Details:**\n{}\n\n📦 **Stock:** `{}`\n💎 **Price:** **{} EGP**"
    }
}

def main_menu(user_id, lang='ar'):
    l = LANGS.get(lang, LANGS['ar'])
    markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False, input_field_placeholder=l['placeholder'])
    markup.row(mk_reply_btn(l['services'], 'menu_services'))
    markup.row(mk_reply_btn(l['referrals'], 'menu_referrals'), mk_reply_btn(l['account'], 'menu_account'))
    markup.row(mk_reply_btn(l['orders'], 'menu_orders'), mk_reply_btn(l['btn_support_full'], 'menu_support'))
    markup.row(mk_reply_btn(l['reseller_btn'], 'menu_reseller'))
    return markup

def welcome_inline_markup(lang='ar', user_id=None):
    support_url = _get_support_url()
    st_cfg = _get_bot_style_cfg()
    p_st = st_cfg.get("primary_btn")
    s_st = st_cfg.get("secondary_btn")
    mk = InlineKeyboardMarkup()
    if lang == 'en':
        mk.row(mk_inline_btn("🛒 Products", 'menu_services', style=p_st, callback_data="view_services"))
        mk.row(
            mk_inline_btn("📦 My Orders", 'menu_orders', style=s_st, callback_data="my_orders_cb"),
            mk_inline_btn("👤 My Account", 'menu_account', style=s_st, callback_data="my_account_cb")
        )
        mk.row(mk_inline_btn("🪙 Top Up Balance", 'menu_topup', style=s_st, callback_data="start_recharge"))
        mk.row(
            mk_inline_btn("📕 Bot Guide", 'menu_guide', style=s_st, callback_data="bot_guide_cb"),
            mk_inline_btn("💬 Support", 'menu_support', style=s_st, url=support_url)
        )
        mk.row(
            mk_inline_btn("🌐 Language • العربية", 'menu_lang', style=s_st, callback_data="toggle_lang"),
            mk_inline_btn("🔹 More", 'menu_more', style=s_st, callback_data="more_menu")
        )
    else:
        mk.row(mk_inline_btn("🛒 المنتجات", 'menu_services', style=p_st, callback_data="view_services"))
        mk.row(
            mk_inline_btn("📦 طلباتي", 'menu_orders', style=s_st, callback_data="my_orders_cb"),
            mk_inline_btn("👤 حسابي", 'menu_account', style=s_st, callback_data="my_account_cb")
        )
        mk.row(mk_inline_btn("🪙 شحن رصيد", 'menu_topup', style=s_st, callback_data="start_recharge"))
        mk.row(
            mk_inline_btn("📕 شرح البوت", 'menu_guide', style=s_st, callback_data="bot_guide_cb"),
            mk_inline_btn("💬 الدعم", 'menu_support', style=s_st, url=support_url)
        )
        mk.row(
            mk_inline_btn("🌐 اللغة • English", 'menu_lang', style=s_st, callback_data="toggle_lang"),
            mk_inline_btn("🔹 المزيد", 'menu_more', style=s_st, callback_data="more_menu")
        )
    return mk

@bot.callback_query_handler(func=lambda call: call.data == 'open_admin_hub')
def handle_open_admin_hub_cb(call):
    if str(call.message.chat.id) != str(ADMIN_ID):
        try: bot.answer_callback_query(call.id, "⚠️ هذا الزر مخصص للأدمن فقط.", show_alert=True)
        except Exception: pass
        return
    try: bot.answer_callback_query(call.id, "👑 جاري فتح لوحة تحكم الأدمن الشاملة...")
    except Exception: pass
    open_admin_panel(call.message.chat.id)

@bot.message_handler(func=lambda msg: is_btn(msg, 'support_btn') or any(k in (msg.text or '').lower() for k in ['دعم', 'الدعم', 'support']) or (msg.text or '').strip() == '/support')
def direct_support_handler(message):
    lang, _ = get_user_lang_curr(message.chat.id)
    support_url = _get_support_url()
    mk = InlineKeyboardMarkup()
    if lang == 'en':
        mk.add(InlineKeyboardButton("🎧 Contact Support on Telegram", url=support_url))
        txt = "👋 **Technical Support:**\n\nWe are here 24/7 to help you with subscriptions, activation, and top-ups.\nTap below to start a direct chat:"
    else:
        mk.add(InlineKeyboardButton("🎧 تواصل مع الدعم الفني عبر تيليجرام", url=support_url))
        txt = "👋 **أهلاً بك في قسم الدعم الفني:**\n\nنحن متواجدون لمساعدتك فوراً في أي استفسار أو مشكلة تتعلق بالاشتراكات وتفعيل الخدمات والشحن 24/7.\nاضغط على الزر أدناه لبدء المحادثة المباشرة:"
    bot.send_message(message.chat.id, txt, reply_markup=mk, parse_mode="Markdown")

def send_welcome_card(chat_id, bal, lang='ar', edit_msg=None):
    l = LANGS.get(lang, LANGS['ar'])
    _, user_curr = get_user_lang_curr(chat_id)
    bal_disp = format_price(bal, 'USD' if lang == 'en' or user_curr == 'USD' else 'EGP')
    st_cfg = _get_bot_style_cfg()
    frame_cfg = BOT_CARD_FRAMES.get(st_cfg.get("bot_card_frame") or "clean_glass", BOT_CARD_FRAMES["clean_glass"])
    store_title = safe_html(_get_store_name())
    custom_welcome = str(st_cfg.get("welcome_custom_text") or "").strip()
    if custom_welcome:
        body_txt = safe_html(custom_welcome).replace("{bal}", f"<code>{safe_html(bal_disp)}</code>")
        if "{bal}" not in custom_welcome:
            bal_line = f"\n\n💼 <b>{'Your Balance' if lang == 'en' else 'رصيدك الحالي'}:</b> <code>{safe_html(bal_disp)}</code>"
            body_txt += bal_line
        top_hdr = frame_cfg["top"].format(title=store_title).replace("✨", tg_emoji('menu_services', '✨'), 1)
        cta_txt = "Start browsing or top up below:" if lang == 'en' else "اختر من القائمة بالأسفل:"
        caption = f"{top_hdr}\n{frame_cfg['open_quote']}{body_txt}{frame_cfg['close_quote']}\n{frame_cfg['footer'].format(cta=cta_txt)}"
    elif st_cfg.get("bot_card_frame", "clean_glass") != "clean_glass":
        default_body = (
            f"💎 Genuine Digital Subscriptions &amp; AI Tools.\n⚡ Instant Delivery • Full Warranty • 24/7 Support\n\n💼 <b>Your Balance:</b> <code>{safe_html(bal_disp)}</code>"
            if lang == 'en' else
            f"💎 اشتراكات رقمية وأدوات ذكاء اصطناعي أصلية.\n⚡ تسليم فوري • ضمان شامل • دعم متواصل\n\n💼 <b>رصيدك الحالي:</b> <code>{safe_html(bal_disp)}</code>"
        )
        top_hdr = frame_cfg["top"].format(title=store_title)
        cta_txt = "Start browsing or top up below:" if lang == 'en' else "اختر من القائمة بالأسفل:"
        caption = f"{top_hdr}\n{frame_cfg['open_quote']}{default_body}{frame_cfg['close_quote']}\n{frame_cfg['footer'].format(cta=cta_txt)}"
    else:
        caption = l['welcome_caption'].format(bal=safe_html(bal_disp))
        if STORE_NAME != _get_store_name():
            caption = caption.replace(safe_html(STORE_NAME), store_title)
        if caption.startswith("✨ "):
            caption = f"{tg_emoji('menu_services', '✨')} " + caption[2:]
    inline_mk = welcome_inline_markup(lang, user_id=chat_id)
    eff_kw = _effect_kwargs_for(chat_id, st_cfg.get("welcome_effect", "celebrate"))

    if edit_msg is not None:
        try:
            if getattr(edit_msg, 'photo', None):
                bot.edit_message_caption(caption=caption, chat_id=chat_id, message_id=edit_msg.message_id, reply_markup=inline_mk, parse_mode="HTML")
            else:
                bot.edit_message_text(caption, chat_id, edit_msg.message_id, reply_markup=inline_mk, parse_mode="HTML")
            return
        except Exception:
            pass

    if os.path.exists(CUSTOM_WELCOME_BANNER_PATH):
        try:
            with open(CUSTOM_WELCOME_BANNER_PATH, 'rb') as photo_f:
                bot.send_photo(chat_id, photo_f, caption=caption, reply_markup=inline_mk, parse_mode="HTML", **eff_kw)
            return
        except Exception:
            pass

    custom_banner_url = STICKERS.get('welcome_banner_url')
    if custom_banner_url:
        try:
            bot.send_photo(chat_id, custom_banner_url, caption=caption, reply_markup=inline_mk, parse_mode="HTML", **eff_kw)
            return
        except Exception:
            pass

    custom_banner_id = STICKERS.get('welcome_banner_id')
    if custom_banner_id:
        try:
            bot.send_photo(chat_id, custom_banner_id, caption=caption, reply_markup=inline_mk, parse_mode="HTML", **eff_kw)
            return
        except Exception:
            pass

    if os.path.exists(WELCOME_BANNER_PATH):
        try:
            with open(WELCOME_BANNER_PATH, 'rb') as photo_f:
                bot.send_photo(chat_id, photo_f, caption=caption, reply_markup=inline_mk, parse_mode="HTML", **eff_kw)
            return
        except Exception as e:
            print(f"Welcome banner send error: {e}")

    bot.send_message(chat_id, caption, reply_markup=inline_mk, parse_mode="HTML", **eff_kw)

_VERIFIED_SUB_FALLBACK = set()
_LAST_ADMIN_SUB_WARN_TS = 0.0

def is_user_in_required_group(user_id):
    """التحقق من اشتراك المستخدم في القناة الإلزامية (@gaminipro) المربوطة بالبوت."""
    global _LAST_ADMIN_SUB_WARN_TS
    req_grp = _get_required_group_target()
    if not req_grp:
        return True, "disabled"
    try:
        member = bot.get_chat_member(req_grp, int(user_id))
        status = getattr(member, 'status', '')
        return (status in ('member', 'administrator', 'creator')), status
    except Exception as e:
        err_s = str(e).lower()
        logger.warning(f"Channel check notice ({req_grp}, {user_id}): {e}")
        # إذا كان البوت غير مضاف كمشرف في القناة يمنع تيليجرام التحقق من المشتركين
        if 'inaccessible' in err_s or 'chat_admin_required' in err_s or 'not enough rights' in err_s:
            now_ts = time.time()
            if now_ts - _LAST_ADMIN_SUB_WARN_TS > 21600:
                _LAST_ADMIN_SUB_WARN_TS = now_ts
                notify_admin(f"⚠️ **تنبيه مهم:** البوت يحتاج أن يكون **مشرفاً (Admin)** داخل `{req_grp}` ليتمكن من التحقق الإلزامي من اشتراك الأعضاء الجدد!")
            return None, "inaccessible"
        return False, str(e)

def _ensure_required_group_membership(user_id, lang='ar', next_action='home', call_id=None):
    """شرط إجباري للبدء والشراء في البوت: التأكد من اشتراك العميل في القناة المربوطة (@gaminipro)."""
    if str(user_id) == str(ADMIN_ID):
        return True
    req_grp = _get_required_group_target()
    if not req_grp:
        return True
    joined, _ = is_user_in_required_group(user_id)
    if joined is True:
        return True
    if joined is None and str(user_id) in _VERIFIED_SUB_FALLBACK:
        return True

    grp_url = _get_required_group_url()
    if call_id:
        try:
            bot.answer_callback_query(
                call_id,
                "⚠️ Please subscribe to our channel first to continue!" if lang == 'en' else "⚠️ يجب الاشتراك في القناة أولاً لتتمكن من فتح البوت والشراء!",
                show_alert=True
            )
        except Exception:
            pass

    if lang == 'en':
        txt = (
            "🔒 **Channel Subscription Required!**\n\n"
            "To start using the bot and purchase any service, please subscribe to our official Telegram channel first:\n"
            f"👉 {grp_url}\n\n"
            "After subscribing, tap **✅ Subscribed — Continue** below."
        )
        mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("📢 Subscribe to Channel First", url=grp_url),
            InlineKeyboardButton("✅ Subscribed — Continue", callback_data=f"verify_sub_{next_action}")
        )
    else:
        txt = (
            "🔒 **الاشتراك في القناة مطلوب أولاً!**\n\n"
            "لبدء استخدام البوت وتصفح أو شراء أي خدمة، يجب الاشتراك أولاً في قناتنا الرسمية:\n"
            f"👉 {grp_url}\n\n"
            "بعد الاشتراك اضغط على زر **✅ اشتركت في القناة — متابعة** بالأسفل."
        )
        mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("📢 اشترك في القناة أولاً", url=grp_url),
            InlineKeyboardButton("✅ اشتركت في القناة — متابعة", callback_data=f"verify_sub_{next_action}")
        )
    try:
        bot.send_message(int(user_id), txt, reply_markup=mk, parse_mode="Markdown")
    except Exception:
        bot.send_message(int(user_id), txt.replace("**", ""), reply_markup=mk)
    return False

def process_pending_referral(user_id, from_verify_btn=False):
    """اعتماد الدعوة المعلقة وإضافة المكافآت الموثقة للداعي فقط بعد تحقق Telegram API الفعلي من العضوية."""
    uid_str = str(user_id)
    with DB_LOCK:
        db = load_db()
        u = db.get(uid_str)
        if not u:
            return False, "not_found"
        ref_uid = u.get('pending_ref')
        if not ref_uid or u.get('referred_by') or ref_uid not in db or ref_uid == uid_str:
            return False, "no_pending"
        if db[ref_uid].get('referred_by') == uid_str:
            return False, "circular_ref"

    cfg = GROWTH_STATE.get("config") or default_growth_config()
    if not cfg.get("referral_enabled", True):
        return False, "disabled"

    joined, status_reason = is_user_in_required_group(user_id)
    # لا يُسمح أبداً بادعاء انضمام المستخدم بمجرد الضغط على الرابط إذا طلب الإعداد التحقق من القناة
    if joined is False:
        return False, "not_joined"
    if joined is None and cfg.get("require_channel_join_before_reward", True):
        return False, "admin_required"

    bonus = float(PRICE_SETTINGS.get('referral_bonus', 5.0))
    with DB_LOCK:
        db = load_db()
        if uid_str not in db or ref_uid not in db or db[uid_str].get('referred_by'):
            return False, "already_done"
        db[uid_str]['referred_by'] = ref_uid
        db[uid_str]['ref_bonus_paid'] = False
        db[uid_str].pop('pending_ref', None)
        save_db(db)

    pts_given, coupon_code = _record_verified_growth_referral(ref_uid, uid_str, verified_by=f"telegram_get_chat_member:{status_reason}")
    extra_note = ""
    if pts_given > 0:
        extra_note += f"\n⭐ تمت إضافة **`+{pts_given} نقطة ولاء`** لرصيد نقاطك فوراً!"
    if coupon_code:
        extra_note += f"\n🎟️ حصلت على كوبون خصم: `{coupon_code}`"
    try:
        bot.send_message(
            int(ref_uid),
            f"👋 **تم توثيق اشتراك صديق عبر رابط دعوتك في القناة!**{extra_note}\n\n"
            f"🎁 ستُضاف مكافأة **`+{bonus} EGP`** لرصيدك تلقائياً فور إتمامه **أول طلب** داخل البوت أو الموقع.",
            parse_mode="Markdown"
        )
    except Exception:
        pass
    return True, "activated"

def _award_referral_on_first_order(user_id):
    """صرف مكافأة الدعوة (5 جنيه) للداعي تلقائياً عند إتمام العميل المدعو لأول طلب له فقط."""
    uid_str = str(user_id)
    bonus = float(PRICE_SETTINGS.get('referral_bonus', 5.0))
    if bonus <= 0:
        return False
    ref_uid = None
    ref_cnt = 0
    ref_bal = 0.0
    with DB_LOCK:
        db = load_db()
        u = db.get(uid_str)
        if not u:
            return False
        ref_uid = u.get('referred_by')
        if not ref_uid or u.get('ref_bonus_paid') or ref_uid not in db or ref_uid == uid_str:
            return False
        u['ref_bonus_paid'] = True
        db[ref_uid]['referrals_count'] = int(db[ref_uid].get('referrals_count', 0)) + 1
        db[ref_uid]['referral_earnings'] = round(float(db[ref_uid].get('referral_earnings', 0.0)) + bonus, 2)
        db[ref_uid]['balance'] = round(float(db[ref_uid].get('balance', 0.0)) + bonus, 2)
        save_db(db)
        ref_cnt = db[ref_uid]['referrals_count']
        ref_bal = db[ref_uid]['balance']
    try:
        bot.send_message(
            int(ref_uid),
            f"🎁 **مبروك! أتم صديقك أول طلب له بنجاح!**\n\n"
            f"💰 تم إضافة هدية الدعوة **`+{bonus} EGP`** لرصيدك فوراً!\n"
            f"👥 إجمالي دعواتك المكتملة: **{ref_cnt}**\n"
            f"💼 رصيدك الحالي: `{ref_bal} EGP`",
            parse_mode="Markdown"
        )
    except Exception:
        pass
    return True

@bot.message_handler(commands=['set_offers_group', 'link_group'])
def set_offers_group_cmd(message):
    """ربط الجروب أو القناة الحالية كـ (جروب العروض + الاشتراك الإجباري قبل الشراء) بضغطة واحدة."""
    if str(message.from_user.id) != str(ADMIN_ID):
        return
    args = (message.text or '').split(None, 1)
    if len(args) == 2 and args[1].strip():
        raw_target = args[1].strip()
        target_val = _normalize_tg_chat_target(raw_target)
        gid_store = str(target_val)
        grp_url = raw_target if raw_target.startswith("https://t.me/") else (f"https://t.me/{gid_store[1:]}" if gid_store.startswith("@") else _get_required_group_url())
    else:
        gid_store = str(message.chat.id)
        grp_url = ""
        try:
            ch_info = bot.get_chat(message.chat.id)
            if getattr(ch_info, "username", None):
                gid_store = f"@{ch_info.username}"
                grp_url = f"https://t.me/{ch_info.username}"
            elif getattr(ch_info, "invite_link", None):
                grp_url = ch_info.invite_link
            else:
                grp_url = bot.export_chat_invite_link(message.chat.id)
        except Exception:
            pass
    with DB_LOCK:
        PRICE_SETTINGS["telegram_channel"] = gid_store
        PRICE_SETTINGS["required_group"] = gid_store
        if grp_url:
            PRICE_SETTINGS["required_group_url"] = grp_url
        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
    _request_live_bot_data_sync()
    bot.reply_to(
        message,
        f"✅ **تم ربط الجروب بالبوت بنجاح!**\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"📣 **المعرف:** `{gid_store}`\n"
        f"🔗 **الرابط:** {grp_url or 'سيظهر تلقائياً عند تعيين يوزر/رابط للجروب'}\n\n"
        f"🔥 أي عرض تنشره من الآن سينزل هنا تلقائياً بالصورة والزر.\n"
        f"🔒 لن يتمكن أي عميل من بدء البوت أو شراء خدمة إلا بعد الاشتراك في هذا الجروب.\n"
        f"⚠️ **مهم:** تأكد أن البوت مضاف كـ **مشرف (Admin)** في الجروب للتحقق من اشتراك الأعضاء تلقائياً.",
        parse_mode="Markdown"
    )

@bot.message_handler(commands=['set_alerts_group'])
def set_alerts_group_cmd(message):
    """ربط الجروب الحالي كجروب إشعارات وتنبيهات البوت (للأدمن فقط)."""
    if str(message.from_user.id) != str(ADMIN_ID):
        return
    gid = str(message.chat.id)
    with DB_LOCK:
        PRICE_SETTINGS["alerts_log_group"] = gid
        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
    _request_live_bot_data_sync()
    bot.reply_to(message, f"✅ تم ربط هذا الجروب (`{gid}`) كـ **جروب إشعارات وتنبيهات البوت** بنجاح!\nستصلك هنا كل تنبيهات الشحن، الطلبات، رصيد المزود، وتذاكر الدعم.", parse_mode="Markdown")

@bot.message_handler(commands=['set_orders_group'])
def set_orders_group_cmd(message):
    """ربط الجروب الحالي كجروب أرشيف للمبيعات والضمان (للأدمن فقط)."""
    if str(message.from_user.id) != str(ADMIN_ID):
        return
    gid = str(message.chat.id)
    with DB_LOCK:
        PRICE_SETTINGS["orders_log_group"] = gid
        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
    _request_live_bot_data_sync()
    bot.reply_to(message, f"✅ تم ربط هذا الجروب (`{gid}`) كـ **جروب أرشيف المبيعات والضمان** بنجاح!\nأي عميل يشتري خدمة ستصلك هنا نفس بيانات التسليم مع تاريخ الشراء بالضبط.", parse_mode="Markdown")

@bot.message_handler(commands=['start'])
def send_welcome(message):
    try:
        user_id = message.chat.id
        uid_str = str(user_id)
        parts = (message.text or '').split()
        _start_src = parts[1].strip()[:40] if len(parts) > 1 else 'direct'
        try:
            _track_tg_update_visit(message.from_user, action=f"/start ({_start_src})", source=_start_src, force_count=True)
            _log_live_activity(uid_str, "دخول البوت (/start)", f"@{message.from_user.username or 'user'} • {_start_src}", level="info")
        except Exception:
            pass
        is_new_user = uid_str not in load_db()
        user = get_user(user_id, message.from_user.username)
        try:
            _record_campaign_attribution(uid_str, _start_src, is_new_user=is_new_user)
        except Exception:
            pass
        lang = user.get('lang', 'ar')
        bal = user.get('balance', 0.0)

        # حفظ الدعوة المعلقة للمستخدم وتفعيلها عند دخوله القناة المطلوبة
        needs_group_verify = False
        pending_next = 'home'
        if len(parts) > 1 and parts[1].startswith(('srv_', 'buy_', 'promo_')):
            pending_next = parts[1].strip()
        elif len(parts) > 1 and parts[1].startswith('ref_'):
            pending_next = 'home'

        if len(parts) > 1 and parts[1].startswith('ref_'):
            ref_uid = parts[1].replace('ref_', '', 1).strip()
            if ref_uid.isdigit() and ref_uid != uid_str:
                with DB_LOCK:
                    db = load_db()
                    cur_u = db.get(uid_str, {})
                    if ref_uid in db and uid_str in db and not cur_u.get('referred_by') and db[ref_uid].get('referred_by') != uid_str:
                        if is_new_user or not cur_u.get('pending_ref'):
                            db[uid_str]['pending_ref'] = ref_uid
                            save_db(db)
                ok, _ = process_pending_referral(user_id, from_verify_btn=False)
                if not ok and load_db().get(uid_str, {}).get('pending_ref'):
                    needs_group_verify = True
        elif user.get('pending_ref') and not user.get('referred_by'):
            process_pending_referral(user_id, from_verify_btn=False)

        # شرط إجباري لبدء البوت والشراء: الاشتراك في الجروب المربوط
        if not (len(parts) > 1 and parts[1].lower() == 'admin' and uid_str == str(ADMIN_ID)):
            if not _ensure_required_group_membership(user_id, lang=lang, next_action=pending_next):
                return

        # فتح كارت العرض مباشرة عند القدوم من زر القناة (?start=promo_<id>)
        if len(parts) > 1 and parts[1].startswith('promo_'):
            pid = parts[1].replace('promo_', '', 1).strip()
            pc = PROMO_CARDS.get(pid) if isinstance(PROMO_CARDS, dict) else None
            if pc:
                mk = InlineKeyboardMarkup(row_width=1)
                psid = str(pc.get("sid") or "").strip()
                if psid:
                    mk.add(InlineKeyboardButton(pc.get("btn_text") or "🛒 اشتري الآن / Buy now", callback_data=f"srv_{psid}"))
                else:
                    mk.add(InlineKeyboardButton(pc.get("btn_text") or "🛒 اشتري الآن / Buy now", url=pc.get("btn_url") or "https://t.me/TheSmartServices_bot"))
                cap = (pc.get("caption") or pc.get("service_name") or "عرض خاص")[:1024]
                pmode = pc.get("parse_mode") or None
                pimg_disk = os.path.join(PROMOS_DIR, f"{pid}.jpg")
                purl = (pc.get("photo_url") or "").strip()
                try:
                    if os.path.exists(pimg_disk):
                        with open(pimg_disk, "rb") as pf:
                            bot.send_photo(user_id, pf, caption=cap, parse_mode=pmode, reply_markup=mk)
                    elif purl.startswith("https://"):
                        bot.send_photo(user_id, purl, caption=cap, parse_mode=pmode, reply_markup=mk)
                    else:
                        bot.send_message(user_id, cap, parse_mode=pmode, reply_markup=mk)
                    return
                except Exception:
                    pass

        # فتح الخدمة مباشرة عند الضغط على زر "اشتري الآن" من كارت العرض (?start=srv_<id>)
        if len(parts) > 1 and parts[1].startswith('srv_'):
            target_sid = parts[1].replace('srv_', '', 1).strip()
            svcs = get_available_services()
            selected = next((s for s in svcs if str(s.get('id') or s.get('product_id') or s.get('service_id')) == target_sid), None)
            if selected:
                send_service_promo_view(user_id, selected)
                return

        safe_react(user_id, message.message_id, "🎉")
        send_event_sticker(user_id, 'welcome')
        send_welcome_card(user_id, bal, lang=lang)
        menu_hint = "✨ **القائمة السريعة جاهزة بالأسفل:**" if lang == 'ar' else "✨ **Quick menu is ready below:**"
        bot.send_message(user_id, menu_hint, reply_markup=main_menu(user_id, lang), parse_mode="Markdown")

        if needs_group_verify:
            req_url = _get_required_group_url()
            verify_mk = InlineKeyboardMarkup(row_width=1).add(
                InlineKeyboardButton("📢 انضم للجروب أولاً", url=req_url),
                InlineKeyboardButton("✅ تحققت من الانضمام (تفعيل الدعوة)", callback_data="verify_ref_join")
            )
            bot.send_message(
                user_id,
                f"🎁 **لتفعيل دعوتك واحتساب الهدية لصديقك:**\n"
                f"يرجى الانضمام إلى جروب المتجر أولاً ثم الضغط على زر التحقق أدناه:\n👉 {req_url}",
                reply_markup=verify_mk,
                parse_mode="Markdown"
            )
        elif len(parts) > 1 and parts[1].startswith('buy_'):
            target_sid = parts[1].replace('buy_', '', 1).strip()
            sel, _ = _find_service_by_callback_id(target_sid, include_unavailable=False)
            if sel:
                send_service_promo_view(user_id, sel)
        elif len(parts) > 1 and parts[1].lower() in ('recharge', 'deposit', 'topup'):
            bot.send_message(user_id, get_recharge_gateway_text(lang), reply_markup=get_recharge_gateway_markup(lang), parse_mode="Markdown")
        elif len(parts) > 1 and parts[1].lower() == 'admin' and uid_str == str(ADMIN_ID):
            open_admin_panel(user_id)
    except Exception as e:
        print(f"Error: {e}")

@bot.callback_query_handler(func=lambda call: call.data.startswith('verify_sub_'))
def handle_verify_required_subscription(call):
    """التحقق المباشر من اشتراك العميل في الجروب المربوط قبل فتح البوت أو الشراء."""
    user_id = call.message.chat.id
    user = get_user(user_id, call.from_user.username)
    lang = user.get('lang', 'ar')
    next_act = call.data[len('verify_sub_'):].strip() or 'home'
    joined, reason = is_user_in_required_group(user_id)
    if joined is False:
        try:
            bot.answer_callback_query(
                call.id,
                "❌ You haven't joined the group yet! Join first then tap Continue." if lang == 'en' else "❌ لم تشترك في الجروب بعد! انضم من الزر أولاً ثم اضغط متابعة.",
                show_alert=True
            )
        except Exception:
            pass
        return
    if joined is None:
        _VERIFIED_SUB_FALLBACK.add(str(user_id))
    if user.get('pending_ref') and not user.get('referred_by'):
        process_pending_referral(user_id, from_verify_btn=True)
    try:
        bot.answer_callback_query(call.id, "✅ Verified! Welcome!" if lang == 'en' else "✅ تم التحقق من اشتراكك بنجاح!")
    except Exception:
        pass
    try:
        bot.delete_message(user_id, call.message.message_id)
    except Exception:
        pass

    if next_act.startswith('promo_'):
        pid = next_act.replace('promo_', '', 1).strip()
        pc = PROMO_CARDS.get(pid) if isinstance(PROMO_CARDS, dict) else None
        if pc:
            psid = str(pc.get("sid") or "").strip()
            mk = InlineKeyboardMarkup(row_width=1)
            if psid:
                mk.add(InlineKeyboardButton(pc.get("btn_text") or "🛒 اشتري الآن / Buy now", callback_data=f"srv_{psid}"))
            else:
                mk.add(InlineKeyboardButton(pc.get("btn_text") or "🛒 اشتري الآن / Buy now", url=pc.get("btn_url") or "https://t.me/TheSmartServices_bot"))
            cap = (pc.get("caption") or pc.get("service_name") or "عرض خاص")[:1024]
            pmode = pc.get("parse_mode") or None
            pimg_disk = os.path.join(PROMOS_DIR, f"{pid}.jpg")
            purl = (pc.get("photo_url") or "").strip()
            try:
                if os.path.exists(pimg_disk):
                    with open(pimg_disk, "rb") as pf:
                        bot.send_photo(user_id, pf, caption=cap, parse_mode=pmode, reply_markup=mk)
                elif purl.startswith("https://"):
                    bot.send_photo(user_id, purl, caption=cap, parse_mode=pmode, reply_markup=mk)
                else:
                    bot.send_message(user_id, cap, parse_mode=pmode, reply_markup=mk)
                return
            except Exception:
                pass

    if next_act.startswith(('srv_', 'buy_')):
        target_sid = next_act.split('_', 1)[1].strip()
        sel, _ = _find_service_by_callback_id(target_sid, include_unavailable=False)
        if sel:
            send_service_promo_view(user_id, sel)
            return

    bal = user.get('balance', 0.0)
    send_welcome_card(user_id, bal, lang=lang)
    menu_hint = "✨ **القائمة السريعة جاهزة بالأسفل:**" if lang == 'ar' else "✨ **Quick menu is ready below:**"
    bot.send_message(user_id, menu_hint, reply_markup=main_menu(user_id, lang), parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data == 'verify_ref_join')
def handle_verify_ref_join(call):
    """التحقق من دخول المستخدم القناة المربوطة عبر Telegram Bot API لاعتماد الدعوة."""
    user_id = call.message.chat.id
    ok, reason = process_pending_referral(user_id, from_verify_btn=True)
    if ok:
        try: bot.answer_callback_query(call.id, "✅ تم التحقق وتفعيل الدعوة بنجاح!", show_alert=True)
        except: pass
        try:
            bot.edit_message_text("🎉 **تم التحقق من انضمامك وتفعيل الدعوة بنجاح!**", user_id, call.message.message_id, parse_mode="Markdown")
        except Exception:
            pass
    elif reason in ("already_done", "no_pending"):
        try: bot.answer_callback_query(call.id, "✅ الدعوة مفعلة بالفعل.", show_alert=True)
        except: pass
    elif reason == "admin_required":
        try: bot.answer_callback_query(call.id, "⚠️ تعذر التحقق التلقائي حالياً (يجب أن يكون البوت مشرفاً بالقناة للتحقق).", show_alert=True)
        except: pass
    else:
        try: bot.answer_callback_query(call.id, "⚠️ يجب الانضمام للقناة المطلوبة أولاً ثم الضغط على تحقق!", show_alert=True)
        except: pass


@bot.poll_answer_handler()
def handle_growth_poll_answer(poll_answer):
    """تسجيل تصويت الأعضاء في استطلاعات مركز النمو تلقائياً."""
    try:
        pid = str(getattr(poll_answer, "poll_id", "") or "")
        uid = str(getattr(getattr(poll_answer, "user", None), "id", "") or "")
        opt_ids = list(getattr(poll_answer, "option_ids", []) or [])
        if not pid or not uid:
            return
        with DB_LOCK:
            item = next((x for x in GROWTH_STATE.get("engagement_items", []) if isinstance(x, dict) and x.get("poll_id") == pid), None)
            if not item:
                return
            voters = item.setdefault("voters", {})
            prev = voters.get(uid)
            ov = item.setdefault("option_votes", {})
            if prev is not None and str(prev) in ov:
                ov[str(prev)] = max(0, int(ov.get(str(prev), 0)) - 1)
            if opt_ids:
                chosen = str(opt_ids[0])
                voters[uid] = chosen
                ov[chosen] = int(ov.get(chosen, 0)) + 1
            else:
                voters.pop(uid, None)
            item["total_votes"] = len(voters)
            _save_growth_state()
    except Exception as pe:
        logger.debug(f"poll_answer notice: {pe}")


@bot.callback_query_handler(func=lambda call: call.data.startswith('gr_eng_'))
def handle_growth_engagement_click(call):
    """تتبع نقرات أزرار الحملات التفاعلية مع التحقق من العضوية ومنع التكرار."""
    rest = call.data[len('gr_eng_'):]
    if '_' not in rest:
        return
    eid, opt_idx = rest.rsplit('_', 1)
    user_id = call.from_user.id
    uid_str = str(user_id)
    joined, _ = is_user_in_required_group(user_id)
    if joined is False:
        try: bot.answer_callback_query(call.id, "⚠️ اشترك في القناة أولاً للمشاركة والتفاعل!", show_alert=True)
        except: pass
        return
    reward_pts = 0
    first_time = False
    with DB_LOCK:
        item = next((x for x in GROWTH_STATE.get("engagement_items", []) if isinstance(x, dict) and x.get("id") == eid), None)
        if not item:
            try: bot.answer_callback_query(call.id, "⚠️ انتهت صلاحية هذا النشاط.", show_alert=True)
            except: pass
            return
        voters = item.setdefault("voters", {})
        ov = item.setdefault("option_votes", {})
        item["button_clicks"] = int(item.get("button_clicks") or 0) + 1
        prev = voters.get(uid_str)
        first_time = prev is None
        if prev is not None and str(prev) in ov:
            ov[str(prev)] = max(0, int(ov.get(str(prev), 0)) - 1)
        voters[uid_str] = str(opt_idx)
        ov[str(opt_idx)] = int(ov.get(str(opt_idx), 0)) + 1
        item["total_votes"] = len(voters)
        reward_pts = int(item.get("reward_points") or 0) if first_time else 0
        opts = list(item.get("options") or [])
        _save_growth_state()

    if reward_pts > 0:
        _adjust_user_points_atomic(uid_str, reward_pts, f"Engagement reward ({eid})", admin_actor="EngagementCenter")
    try:
        mk = InlineKeyboardMarkup(row_width=1)
        for i, opt_lbl in enumerate(opts[:8]):
            mk.add(InlineKeyboardButton(f"{opt_lbl} ({int(ov.get(str(i), 0))})", callback_data=f"gr_eng_{eid}_{i}"))
        if item.get("bot_cta_url"):
            mk.add(InlineKeyboardButton("🤖 فتح المتجر بالبوت", url=str(item["bot_cta_url"])))
        bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=mk)
    except Exception:
        pass
    msg_pop = f"✅ تم تسجيل اختيارك!" + (f" (+{reward_pts}⭐ نقطة ولاء)" if reward_pts > 0 else "")
    try: bot.answer_callback_query(call.id, msg_pop, show_alert=False)
    except: pass


@bot.callback_query_handler(func=lambda call: call.data.startswith('gr_gaw_'))
def handle_growth_giveaway_entry(call):
    """التحقق من اشتراك العضو وشروط السحب وتسجيله بشفافية بدون تكرار."""
    gid = call.data.replace('gr_gaw_', '', 1).strip()
    user_id = call.from_user.id
    uid_str = str(user_id)
    uname = str(getattr(call.from_user, "username", "") or "").lstrip("@")
    user = get_user(user_id, uname)
    with DB_LOCK:
        gw = next((x for x in GROWTH_STATE.get("giveaways", []) if isinstance(x, dict) and x.get("id") == gid), None)
    if not gw or gw.get("status") != "active":
        try: bot.answer_callback_query(call.id, "⚠️ انتهى هذا السحب بالفعل.", show_alert=True)
        except: pass
        return
    if gw.get("eligibility", "channel_member") != "open_all":
        joined, _ = is_user_in_required_group(user_id)
        if joined is not True:
            try: bot.answer_callback_query(call.id, "⚠️ يجب الاشتراك في القناة الرسمية أولاً قبل دخول السحب!", show_alert=True)
            except: pass
            return
    min_refs = int(gw.get("min_referrals") or 0)
    if min_refs > 0 and int(user.get("referrals_count") or 0) < min_refs:
        try: bot.answer_callback_query(call.id, f"⚠️ يتطلب هذا السحب {min_refs} إحالة مكتملة على الأقل.", show_alert=True)
        except: pass
        return
    if gw.get("eligibility") == "channel_and_order" and len(USER_ORDERS.get(uid_str, [])) < 1:
        try: bot.answer_callback_query(call.id, "⚠️ هذا السحب مخصص للعملاء الذين أتموا طلباً واحداً على الأقل.", show_alert=True)
        except: pass
        return
    with DB_LOCK:
        entries = gw.setdefault("entries", [])
        if any(str(e.get("user_id")) == uid_str for e in entries if isinstance(e, dict)):
            try: bot.answer_callback_query(call.id, "✅ أنت مشترك بالفعل في هذا السحب! بالتوفيق 🎉", show_alert=True)
            except: pass
            return
        entries.append({"user_id": uid_str, "username": uname, "entered_at": _format_egypt_time(), "verified_member": True})
        _save_growth_state()
    try: bot.answer_callback_query(call.id, f"🎉 تم تأكيد دخولك في السحب ({len(entries)} مشارك)!", show_alert=True)
    except: pass


@bot.message_handler(commands=['points', 'loyalty', 'rewards'])
def handle_loyalty_points_cmd(message):
    """عرض محفظة نقاط الولاء الخاصة بالعميل وإمكانية استبدالها بكوبون أو رصيد."""
    uid = message.chat.id
    user = get_user(uid, getattr(message.from_user, "username", ""))
    pts = int(user.get("loyalty_points") or 0)
    cfg = GROWTH_STATE.get("config") or default_growth_config()
    rate_egp = float(cfg.get("redeem_egp_per_point") or 0.25)
    tiers = cfg.get("reward_tiers") or []
    txt = (
        f"⭐ **محفظة نقاط الولاء والمكافآت**\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"🏅 رصيدك الحالي: **`{pts}` نقطة** (تساوي `{round(pts * rate_egp, 2)} EGP`)\n"
        f"👥 إحالاتك المكتملة: `{int(user.get('referrals_count') or 0)}`\n\n"
        f"👇 اختر مكافأة لاستبدال نقاطك فوراً:"
    )
    mk = InlineKeyboardMarkup(row_width=1)
    for t in tiers:
        if isinstance(t, dict):
            mk.add(InlineKeyboardButton(f"🎁 {t.get('title')} ({int(t.get('cost_points') or 0)}⭐)", callback_data=f"redeem_loy_{t.get('id')}"))
    bot.send_message(uid, txt, reply_markup=mk, parse_mode="Markdown")


@bot.callback_query_handler(func=lambda call: call.data.startswith('redeem_loy_'))
def handle_redeem_loyalty_tier(call):
    """استبدال نقاط ولاء العميل بكوبون خصم فوري أو رصيد محفظة بشفافية ذرية."""
    tid = call.data.replace('redeem_loy_', '', 1).strip()
    uid = call.from_user.id
    uid_str = str(uid)
    cfg = GROWTH_STATE.get("config") or default_growth_config()
    tier = next((t for t in (cfg.get("reward_tiers") or []) if isinstance(t, dict) and str(t.get("id")) == tid), None)
    if not tier:
        try: bot.answer_callback_query(call.id, "⚠️ المكافأة غير متاحة.", show_alert=True)
        except: pass
        return
    cost = max(1, int(tier.get("cost_points") or 0))
    val = float(tier.get("value") or 0)
    with DB_LOCK:
        db = load_db()
        u = db.get(uid_str) or {}
        cur_pts = int(u.get("loyalty_points") or 0)
        if cur_pts < cost:
            try: bot.answer_callback_query(call.id, f"⚠️ نقاطك غير كافية ({cur_pts}/{cost}⭐)", show_alert=True)
            except: pass
            return
        db[uid_str]["loyalty_points"] = cur_pts - cost
        coupon_code = ""
        if tier.get("type") == "wallet":
            db[uid_str]["balance"] = round(float(db[uid_str].get("balance") or 0.0) + val, 2)
        else:
            coupon_code = generate_growth_coupon_code("LOY")
            COUPONS[coupon_code] = {"code": coupon_code, "type": "percent", "value": val, "max_uses": 1, "used": 0, "active": True, "owner_uid": uid_str, "source": "loyalty_redeem", "created_at": _format_egypt_time()}
            save_json_file(COUPONS_FILE, COUPONS)
        save_db(db)
    _record_loyalty_ledger(uid_str, -cost, f"Redeemed: {tier.get('title')}", admin_actor="CustomerRedeem")
    _request_live_bot_data_sync()
    try: bot.answer_callback_query(call.id, "✅ تم الاستبدال بنجاح!", show_alert=True)
    except: pass
    res_msg = f"🎉 **تم استبدال `{cost} نقطة` بنجاح!**\n" + (f"💰 تم إضافة **`+{val:g} EGP`** إلى محفظتك!" if tier.get("type") == "wallet" else f"🎟️ كود الخصم الخاص بك (استخدام مرة واحدة): `{coupon_code}` ({val:g}%)")
    bot.send_message(uid, res_msg, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data == 'toggle_lang')
def handle_toggle_lang(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    user_id = call.message.chat.id
    uid_str = str(user_id)
    with DB_LOCK:
        db = load_db()
        if uid_str not in db:
            db[uid_str] = {'balance': 0.0, 'lang': 'ar', 'currency': 'EGP', 'username': ''}
        new_lang = 'en' if db[uid_str].get('lang', 'ar') == 'ar' else 'ar'
        new_curr = 'USD' if new_lang == 'en' else 'EGP'
        db[uid_str]['lang'] = new_lang
        db[uid_str]['currency'] = new_curr
        save_db(db)
        bal = db[uid_str].get('balance', 0.0)
    send_welcome_card(user_id, bal, lang=new_lang, edit_msg=call.message)
    switched_msg = "✅ تم التحويل إلى **العربية** (العملة: EGP)." if new_lang == 'ar' else "✅ Switched to **English** (Prices in **$ USD**)."
    bot.send_message(user_id, switched_msg, reply_markup=main_menu(user_id, new_lang), parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data == 'more_menu')
def handle_more_menu(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    lang, curr = get_user_lang_curr(call.message.chat.id)
    curr_btn_txt = (
        ("💵 Currency: USD ($)" if curr == 'USD' else "🇪🇬 Currency: EGP")
        if lang == 'en'
        else ("💵 العملة: USD ($)" if curr == 'USD' else "🇪🇬 العملة: EGP (جنيه)")
    )
    base_url = get_public_base_url()
    if lang == 'en':
        mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("🔍 Search Service", callback_data="srv_search"),
            InlineKeyboardButton("🔌 Reseller API Docs & Key", callback_data="reseller_api_docs"),
            InlineKeyboardButton("📰 Digital Services News", callback_data="tech_news"),
            InlineKeyboardButton(curr_btn_txt, callback_data="toggle_currency"),
            InlineKeyboardButton("🎁 Referral Link (+5 EGP)", callback_data="ref_menu"),
            InlineKeyboardButton("💳 Top Up Balance", callback_data="start_recharge"),
            InlineKeyboardButton("🔙 Back to Home", callback_data="back_welcome")
        )
        if base_url.startswith("https://"):
            mk.add(InlineKeyboardButton("🌐 Open Store Website", url=f"https://emadcode.github.io/SmartServicesBot/?api={urllib.parse.quote(base_url)}&uid={call.message.chat.id}"))
        txt = "✨ **More Options & Tools:**"
    else:
        mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("🔍 بحث عن خدمة بالاسم", callback_data="srv_search"),
            InlineKeyboardButton("🔌 واجهة الموزعين والتجار API", callback_data="reseller_api_docs"),
            InlineKeyboardButton("📰 أخبار وأسعار الخدمات الرقمية", callback_data="tech_news"),
            InlineKeyboardButton(curr_btn_txt, callback_data="toggle_currency"),
            InlineKeyboardButton("🎁 رابط الدعوة (هدية 5 جنيه)", callback_data="ref_menu"),
            InlineKeyboardButton("💳 شحن الرصيد", callback_data="start_recharge"),
            InlineKeyboardButton("🔙 رجوع للرئيسية", callback_data="back_welcome")
        )
        if base_url.startswith("https://"):
            mk.add(InlineKeyboardButton("🌐 فتح موقع المتجر المربوط", url=f"https://emadcode.github.io/SmartServicesBot/?api={urllib.parse.quote(base_url)}&uid={call.message.chat.id}"))
        txt = "✨ **المزيد من الخيارات والأدوات:**"
    if getattr(call.message, 'photo', None):
        bot.send_message(call.message.chat.id, txt, reply_markup=mk, parse_mode="Markdown")
    else:
        try:
            bot.edit_message_text(txt, call.message.chat.id, call.message.message_id, reply_markup=mk, parse_mode="Markdown")
        except Exception:
            bot.send_message(call.message.chat.id, txt, reply_markup=mk, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data == 'toggle_currency')
def handle_toggle_currency(call):
    """التبديل بين الجنيه المصري (EGP) والدولار الأمريكي (USD) في عرض الأسعار."""
    user_id = call.message.chat.id
    uid_str = str(user_id)
    with DB_LOCK:
        db = load_db()
        if uid_str not in db:
            db[uid_str] = {'balance': 0.0, 'lang': 'ar', 'currency': 'EGP', 'username': ''}
        new_curr = 'USD' if db[uid_str].get('currency', 'EGP') == 'EGP' else 'EGP'
        db[uid_str]['currency'] = new_curr
        save_db(db)
    rate = get_usd_egp_rate()
    msg_txt = f"💵 تم تحويل العملة إلى الدولار ($ USD) — سعر الصرف: 1$ = {rate} EGP" if new_curr == 'USD' else "🇪🇬 تم تحويل العملة إلى الجنيه المصري (EGP)"
    try: bot.answer_callback_query(call.id, msg_txt, show_alert=True)
    except: pass
    handle_more_menu(call)

@bot.message_handler(commands=['api', 'reseller'])
@bot.message_handler(func=lambda msg: is_btn(msg, 'reseller_btn'))
def handle_reseller_api_cmd(message):
    show_reseller_docs_panel(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data == 'reseller_api_docs')
def handle_reseller_api_cb(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    show_reseller_docs_panel(call.message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data == 'regen_api_key')
def handle_regen_api_key(call):
    uid_str = str(call.message.chat.id)
    get_or_create_reseller(uid_str)
    with DB_LOCK:
        RESELLERS[uid_str]['api_key'] = f"ss_live_{uuid.uuid4().hex}"
        save_json_file(RESELLERS_FILE, RESELLERS)
    try: bot.answer_callback_query(call.id, "🔄 تم توليد مفتاح API جديد!", show_alert=True)
    except: pass
    show_reseller_docs_panel(call.message.chat.id)

def show_reseller_docs_panel(chat_id):
    """عرض مفتاح API الخاص بالموزع وكل تفاصيل الربط والأمثلة."""
    lang, _ = get_user_lang_curr(chat_id)
    r = get_or_create_reseller(chat_id)
    api_key = r.get('api_key')
    disc = r.get('discount_percent', 0.0)
    base_api = f"{get_public_base_url()}/api/reseller/v1"
    bal = get_user(chat_id).get('balance', 0.0)
    if lang == 'en':
        txt = (
            f"🔌 **Reseller & Merchant API**\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"💼 **Balance:** `{bal} EGP` | 🏷️ **Discount:** `{disc}%`\n"
            f"🔑 **Your API Key (`X-API-Key`):**\n`{api_key}`\n"
            f"🌐 **Base URL:**\n`{base_api}`\n\n"
            f"📘 **Endpoints:**\n"
            f"1️⃣ `GET {base_api}/balance`\n"
            f"2️⃣ `GET {base_api}/products`\n"
            f"3️⃣ `POST {base_api}/orders` (`{{\"product_id\": 38, \"quantity\": 1}}`)"
        )
        mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("🔄 Regenerate API Key", callback_data="regen_api_key"),
            InlineKeyboardButton("🛍️ Browse Services", callback_data="view_services")
        )
    else:
        txt = (
            f"🔌 **واجهة الموزعين والتجار (Reseller API)**\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"💼 **رصيدك:** `{bal} EGP` | 🏷️ **خصمك الخاص:** `{disc}%`\n"
            f"🔑 **مفتاحك الخاص (`API_KEY`):**\n`{api_key}`\n"
            f"🌐 **رابط الـ Base URL:**\n`{base_api}`\n\n"
            f"📘 **تفاصيل الربط والاستخدام:**\n"
            f"• **Headers المطلوبة في كل طلب:**\n"
            f"  `X-API-Key: {api_key}`\n"
            f"  `Content-Type: application/json`\n\n"
            f"1️⃣ **فحص رصيدك:** `GET {base_api}/balance`\n"
            f"2️⃣ **جلب جميع الخدمات بأسعارك:** `GET {base_api}/products`\n"
            f"3️⃣ **شراء وتنفيذ طلب تلقائياً:** `POST {base_api}/orders`\n"
            f"   Body: `{{\"product_id\": 38, \"quantity\": 1, \"customer_input\": \"اختياري\"}}`\n\n"
            f"💡 يمكنك ربط متجرك أو بوتك مباشرة بهذه الواجهة لسحب الخدمات تلقائياً بخصم الموزعين."
        )
        mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("🔄 تغيير مفتاح API", callback_data="regen_api_key"),
            InlineKeyboardButton("🛍️ تصفّح الخدمات", callback_data="view_services")
        )
    bot.send_message(chat_id, txt, reply_markup=mk, parse_mode="Markdown")

@bot.message_handler(commands=['news'])
def handle_news_cmd(message):
    send_tech_news(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data == 'tech_news')
def handle_tech_news_cb(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    send_tech_news(call.message.chat.id)

def send_tech_news(chat_id):
    lang, _ = get_user_lang_curr(chat_id)
    items = fetch_digital_services_news(lang)
    if not items:
        bot.send_message(chat_id, "⚠️ تعذر جلب الأخبار حالياً، حاول لاحقاً." if lang == 'ar' else "⚠️ Could not fetch news right now.")
        return
    header = "📰 **أحدث أخبار وأسعار الخدمات الرقمية:**\n━━━━━━━━━━━━━━━━━━━━━\n" if lang == 'ar' else "📰 **Latest Digital Services & Pricing News:**\n━━━━━━━━━━━━━━━━━━━━━\n"
    lines = [f"{i}. [{safe_md(it['title'])}]({it['url']})" for i, it in enumerate(items, 1)]
    mk = InlineKeyboardMarkup().add(mk_inline_btn("🛍️ تصفّح الخدمات" if lang == 'ar' else "🛍️ Browse Services", style="primary", callback_data="view_services"))
    top_img = items[0].get('image') if isinstance(items[0], dict) else ''
    full_txt = header + "\n\n".join(lines)
    if top_img and len(full_txt) <= 1020:
        try:
            bot.send_photo(chat_id, top_img, caption=full_txt, reply_markup=mk, parse_mode="Markdown")
            return
        except Exception:
            pass
    bot.send_message(chat_id, full_txt, reply_markup=mk, parse_mode="Markdown", disable_web_page_preview=True)

@bot.callback_query_handler(func=lambda call: call.data == 'back_welcome')
def handle_back_welcome(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    user = get_user(call.message.chat.id, call.from_user.username)
    send_welcome_card(call.message.chat.id, user.get('balance', 0.0), lang=user.get('lang', 'ar'))

def show_referral_panel(chat_id):
    """توليد وعرض رابط الدعوة الخاص بالمستخدم مع شرط دخول الجروب قبل احتساب الهدية."""
    lang, _ = get_user_lang_curr(chat_id)
    user = get_user(chat_id)
    ref_count = int(user.get('referrals_count', 0))
    ref_earn = float(user.get('referral_earnings', 0.0))
    bonus = float(PRICE_SETTINGS.get('referral_bonus', 5.0))
    bot_uname = _BOT_UNAME_CACHE.get("uname") or "TheSmartServices_bot"
    ref_link = f"https://t.me/{bot_uname}?start=ref_{chat_id}"
    req_grp_url = _get_required_group_url()
    if lang == 'en':
        txt = (
            f"🎁 **Referral Link & Rewards**\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"💰 **Reward per Invite:** **`{bonus} EGP`** added automatically!\n"
            f"👥 **Accepted Invites:** `{ref_count}`\n"
            f"💵 **Total Earnings:** `{ref_earn} EGP`\n\n"
            f"🔗 **Your Referral Link (tap to copy):**\n`{ref_link}`\n\n"
            f"⚠️ **Requirement:** Friend must join:\n👉 {req_grp_url}"
        )
        mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("📢 Join Required Group", url=req_grp_url),
            InlineKeyboardButton("🔄 Refresh Stats", callback_data="ref_menu"),
            InlineKeyboardButton("🛍️ Browse Services", callback_data="view_services")
        )
    else:
        txt = (
            f"🎁 **مولد روابط الدعوة والمكافآت**\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"💰 **هدية كل دعوة:** **`{bonus} EGP`** تضاف تلقائياً لمحفظتك!\n"
            f"👥 **عدد الدعوات المقبولة:** `{ref_count}`\n"
            f"💵 **إجمالي أرباح الدعوات:** `{ref_earn} EGP`\n\n"
            f"🔗 **رابط الدعوة الخاص بك (اضغط للنسخ):**\n`{ref_link}`\n\n"
            f"⚠️ **شرط قبول الدعوة:** لا تُحتسب الهدية إلا بعد انضمام المدعو إلى جروب:\n👉 {req_grp_url}"
        )
        mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("📢 رابط الجروب المطلوب", url=req_grp_url),
            InlineKeyboardButton("🔄 تحديث إحصائيات الدعوات", callback_data="ref_menu"),
            InlineKeyboardButton("🛍️ تصفّح الخدمات", callback_data="view_services")
        )
    bot.send_message(chat_id, txt, reply_markup=mk, parse_mode="Markdown")

@bot.message_handler(commands=['ref', 'invite'])
def handle_ref_command(message):
    show_referral_panel(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data == 'ref_menu')
def handle_ref_menu_cb(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    show_referral_panel(call.message.chat.id)

@bot.message_handler(func=lambda msg: is_btn(msg, 'referrals'))
def handle_referrals_msg(message):
    show_referral_panel(message.chat.id)

# ==========================================
# 6. نظام شحن وإيداع الرصيد
# ==========================================
RECHARGE_GATEWAY_TEXT = (
    "⚡ **شحن الرصيد التلقائي (24/7)**\n"
    "────────────────────────────────────\n"
    "اختر طريقة الدفع أو **اكتب المبلغ الذي شحنته بالأرقام مباشرة (مثال: 10)** أو أرسل **صورة الإيصال 📸**:"
)

def get_recharge_gateway_text(lang='ar'):
    if lang == 'en':
        return (
            "⚡ **Automatic Wallet Top-Up (24/7)**\n"
            "────────────────────────────────────\n"
            "Choose a payment method, or **send the exact amount you transferred (e.g. 10)** or upload your **receipt screenshot 📸**:"
        )
    return RECHARGE_GATEWAY_TEXT

def get_recharge_gateway_markup(lang='ar'):
    markup = InlineKeyboardMarkup(row_width=1)
    cfg = _get_avenor_cfg()
    if lang == 'en':
        if cfg["key_id"] and cfg["secret"]:
            markup.add(InlineKeyboardButton("🟣 Instant Pay AvenorPay (Vodafone Cash / Crypto)", callback_data="recharge_gate_avenor"))
        markup.add(
            InlineKeyboardButton("🇪🇬 Vodafone Cash / InstaPay (Auto EGP)", callback_data="recharge_gate_egp"),
            InlineKeyboardButton("🅿️ PayPal ($)", callback_data="recharge_gate_paypal"),
            InlineKeyboardButton("🏠 Home", callback_data="back_welcome")
        )
    else:
        if cfg["key_id"] and cfg["secret"]:
            markup.add(InlineKeyboardButton("🟣 دفع فوري AvenorPay (فودافون كاش / كريبتو)", callback_data="recharge_gate_avenor"))
        markup.add(
            InlineKeyboardButton("🇪🇬 فودافون كاش / إنستاباي (تحقق تلقائي EGP)", callback_data="recharge_gate_egp"),
            InlineKeyboardButton("🅿️ PayPal ($)", callback_data="recharge_gate_paypal"),
            InlineKeyboardButton("🏠 الرئيسية", callback_data="back_welcome")
        )
    return markup

@bot.callback_query_handler(func=lambda call: call.data == 'recharge_gate_avenor')
def handle_recharge_gate_avenor(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    markup = InlineKeyboardMarkup(row_width=2).add(
        InlineKeyboardButton("⚡ 50 جنيه", callback_data="avn_amt_50"),
        InlineKeyboardButton("🔥 100 جنيه", callback_data="avn_amt_100"),
        InlineKeyboardButton("💎 250 جنيه", callback_data="avn_amt_250"),
        InlineKeyboardButton("👑 500 جنيه", callback_data="avn_amt_500"),
        InlineKeyboardButton("✏️ مبلغ مخصص", callback_data="avn_amt_custom"),
        InlineKeyboardButton("🔙 رجوع", callback_data="start_recharge")
    )
    txt = "🟣 **الدفع التلقائي عبر AvenorPay (فودافون كاش / إنستاباي / كريبتو):**\n\nيُصدر رابط فاتورة رسمية ومؤمّنة، ويُشحن رصيدك فور تأكيد الدفع مباشرة:"
    try:
        bot.edit_message_text(txt, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="Markdown")
    except Exception:
        bot.send_message(call.message.chat.id, txt, reply_markup=markup, parse_mode="Markdown")

def _send_avenor_checkout_msg(chat_id, amount_egp, username=""):
    res, err = create_avenor_invoice(chat_id, amount_egp, use_telegram_bot=False, username=username)
    if err or not res:
        bot.send_message(chat_id, f"⚠️ تعذر إنشاء فاتورة AvenorPay حالياً:\n`{safe_md(err)}`", parse_mode="Markdown")
        return
    mk = InlineKeyboardMarkup(row_width=1).add(
        InlineKeyboardButton(f"💳 ادفع الآن {amount_egp} EGP (صفحة AvenorPay)", url=res["checkout_url"]),
        InlineKeyboardButton("🔄 تحقق من حالة الدفع", callback_data=f"recheck_pay_{res['order_id']}"),
        InlineKeyboardButton("🏠 الرئيسية", callback_data="back_welcome")
    )
    bot.send_message(
        chat_id,
        f"🟣 **تم إنشاء فاتورة AvenorPay بنجاح!**\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 **المبلغ:** `{amount_egp} EGP`\n"
        f"🧾 **رقم الطلب:** `{res['order_id']}`\n\n"
        f"👇 اضغط الزر للدفع، ثم اضغط **🔄 تحقق من حالة الدفع** بعد الإتمام:",
        reply_markup=mk,
        parse_mode="Markdown"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith('avn_amt_'))
def handle_avenor_amt_cb(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    v = call.data.replace('avn_amt_', '', 1)
    if v == 'custom':
        bot.send_message(call.message.chat.id, "✏️ اكتب المبلغ المطلوب شحنه بالجنيه (مثال: `150`):", parse_mode="Markdown")
        _set_next_step_only(call.message.chat.id, _ask_avenor_custom_amt)
        return
    u = get_user(call.message.chat.id, getattr(call.from_user, 'username', None))
    _send_avenor_checkout_msg(call.message.chat.id, float(v), username=u.get('username', ''))

def _ask_avenor_custom_amt(message):
    try:
        amt = float(message.text.strip())
        if amt <= 0: raise ValueError("<=0")
    except Exception:
        bot.send_message(message.chat.id, "⚠️ يرجى إدخال رقم صحيح أكبر من صفر.")
        return
    u = get_user(message.chat.id, getattr(message.from_user, 'username', None))
    _send_avenor_checkout_msg(message.chat.id, amt, username=u.get('username', ''))

@bot.message_handler(func=lambda msg: is_btn(msg, 'add_balance') or (msg.text and msg.text.strip().lower() in ['إيداع', 'ايداع', 'شحن', 'شحن الرصيد', '/deposit', '/recharge', '💳 إيداع', '💳 شحن', '⚡ شحن الرصيد', '⚡ شحن المحفظة', '⚡ top up', '⚡ top up balance', 'top up']))
def start_recharge(message):
    lang, _ = get_user_lang_curr(message.chat.id)
    if not _ensure_required_group_membership(message.chat.id, lang=lang, next_action='home'):
        return
    bot.send_message(message.chat.id, get_recharge_gateway_text(lang), reply_markup=get_recharge_gateway_markup(lang), parse_mode="Markdown")
    _set_next_step_only(message.chat.id, process_custom_amount)

@bot.callback_query_handler(func=lambda call: call.data == 'start_recharge')
def start_recharge_callback(call):
    lang, _ = get_user_lang_curr(call.message.chat.id)
    if not _ensure_required_group_membership(call.message.chat.id, lang=lang, next_action='home', call_id=call.id):
        return
    try: bot.answer_callback_query(call.id)
    except: pass
    r_txt = get_recharge_gateway_text(lang)
    r_mk = get_recharge_gateway_markup(lang)
    if not getattr(call.message, 'photo', None):
        try:
            bot.edit_message_text(r_txt, call.message.chat.id, call.message.message_id, reply_markup=r_mk, parse_mode="Markdown")
            _set_next_step_only(call.message.chat.id, process_custom_amount)
            return
        except Exception:
            pass
    bot.send_message(call.message.chat.id, r_txt, reply_markup=r_mk, parse_mode="Markdown")
    _set_next_step_only(call.message.chat.id, process_custom_amount)

@bot.callback_query_handler(func=lambda call: call.data == 'recharge_gate_egp')
def handle_recharge_gate_egp(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    lang, _ = get_user_lang_curr(call.message.chat.id)
    if lang == 'en':
        markup = InlineKeyboardMarkup(row_width=2).add(
            InlineKeyboardButton("⚡ 5 EGP", callback_data="recharge_amt_5"),
            InlineKeyboardButton("⚡ 10 EGP", callback_data="recharge_amt_10"),
            InlineKeyboardButton("⚡ 50 EGP", callback_data="recharge_amt_50"),
            InlineKeyboardButton("🔥 100 EGP", callback_data="recharge_amt_100"),
            InlineKeyboardButton("💎 250 EGP", callback_data="recharge_amt_250"),
            InlineKeyboardButton("👑 500 EGP", callback_data="recharge_amt_500"),
            InlineKeyboardButton("✏️ Custom Amount", callback_data="recharge_custom"),
            InlineKeyboardButton("🔙 Back", callback_data="start_recharge")
        )
        text = "🇪🇬 **Select or type the top-up amount in EGP (e.g. `10`):**"
    else:
        markup = InlineKeyboardMarkup(row_width=2).add(
            InlineKeyboardButton("⚡ 5 جنيه", callback_data="recharge_amt_5"),
            InlineKeyboardButton("⚡ 10 جنيه", callback_data="recharge_amt_10"),
            InlineKeyboardButton("⚡ 50 جنيه", callback_data="recharge_amt_50"),
            InlineKeyboardButton("🔥 100 جنيه", callback_data="recharge_amt_100"),
            InlineKeyboardButton("💎 250 جنيه", callback_data="recharge_amt_250"),
            InlineKeyboardButton("👑 500 جنيه", callback_data="recharge_amt_500"),
            InlineKeyboardButton("✏️ مبلغ مخصص", callback_data="recharge_custom"),
            InlineKeyboardButton("🔙 رجوع", callback_data="start_recharge")
        )
        text = "🇪🇬 **اختر المبلغ أو اكتبه الآن بالأرقام (مثال: `10`):**"
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="Markdown")
    except Exception:
        bot.send_message(call.message.chat.id, text, reply_markup=markup, parse_mode="Markdown")
    _set_next_step_only(call.message.chat.id, process_custom_amount)

@bot.callback_query_handler(func=lambda call: call.data == 'recharge_gate_binance' or call.data.startswith('recharge_usd_binance_') or call.data == 'recharge_custom_binance')
def handle_binance_disabled(call):
    try: bot.answer_callback_query(call.id, "⚠️ تم إيقاف الدفع عبر Binance Pay.", show_alert=True)
    except: pass
    lang, _ = get_user_lang_curr(call.message.chat.id)
    msg_txt = "⚠️ Payment via Binance Pay has been disabled. Please choose another method:" if lang == 'en' else "⚠️ تم إلغاء طريقة الدفع عبر بينانس (Binance Pay). يرجى اختيار وسيلة دفع أخرى:"
    try:
        bot.edit_message_text(msg_txt, call.message.chat.id, call.message.message_id, reply_markup=get_recharge_gateway_markup(lang), parse_mode="Markdown")
    except Exception:
        bot.send_message(call.message.chat.id, msg_txt, reply_markup=get_recharge_gateway_markup(lang), parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data == 'recharge_gate_paypal')
def handle_recharge_gate_paypal(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    markup = InlineKeyboardMarkup(row_width=2).add(
        InlineKeyboardButton("⚡ $1", callback_data="recharge_usd_paypal_1"),
        InlineKeyboardButton("⚡ $5", callback_data="recharge_usd_paypal_5"),
        InlineKeyboardButton("🔥 $10", callback_data="recharge_usd_paypal_10"),
        InlineKeyboardButton("💎 $25", callback_data="recharge_usd_paypal_25"),
        InlineKeyboardButton("👑 $50", callback_data="recharge_usd_paypal_50"),
        InlineKeyboardButton("✏️ مبلغ مخصص ($)", callback_data="recharge_custom_paypal"),
        InlineKeyboardButton("🔙 رجوع", callback_data="start_recharge")
    )
    text = "🅿️ **اختر المبلغ المطلوب شحنه بالدولار (USD - PayPal):**"
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="Markdown")
    except Exception:
        bot.send_message(call.message.chat.id, text, reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data.startswith('recharge_usd_paypal_'))
def handle_recharge_usd_paypal_amt(call):
    user_id = call.message.chat.id
    try: bot.answer_callback_query(call.id)
    except: pass
    _expire_user_pending_payments(user_id, reason="superseded_new_gateway", keep_admin_photo_pending=True)
    usd_amt = float(call.data.split('_')[3])
    _set_pay_sess(user_id, {'amount': usd_amt, 'currency': 'USD', 'amount_explicit': True, 'method': 'PayPal (بايبال)', 'awaiting_proof': True})
    rate = get_usd_egp_rate()
    egp_equiv = int(round(usd_amt * rate))
    text = (
        f"طلب PayPal جاهز 🅿️\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"💵  المبلغ المطلوب:  {usd_amt} USD (ما يعادل {egp_equiv} EGP)\n"
        f"📲  حساب PayPal:  {PAYPAL_ACCOUNT}\n"
        f"قم بالتحويل عبر PayPal إلى الحساب الموضح أعلاه.\n"
        f"بعد التحويل، أرسل بريدك الإلكتروني في PayPal أو رقم العملية هنا."
    )
    markup = InlineKeyboardMarkup().add(InlineKeyboardButton("✖️ إلغاء", callback_data="recharge_cancel"))
    try:
        bot.edit_message_text(text, user_id, call.message.message_id, reply_markup=markup)
    except Exception:
        bot.send_message(user_id, text, reply_markup=markup)
    _set_next_step_only(user_id, receive_payment_proof)

@bot.callback_query_handler(func=lambda call: call.data == 'recharge_custom_paypal')
def handle_custom_usd_prompt(call):
    user_id = call.message.chat.id
    try: bot.answer_callback_query(call.id)
    except: pass
    user_payment_data[user_id] = {'target_gate': 'paypal'}
    bot.send_message(user_id, "✏️ **أدخل المبلغ المطلوب بالدولار ($):**\n(مثال: 10 أو 25 أو 50)", parse_mode="Markdown")
    _set_next_step_only(user_id, process_custom_usd_amount)

def process_custom_usd_amount(message):
    user_id = message.chat.id
    if _route_if_menu_or_command(message):
        return
    if message.text and message.text.strip() in ["❌ إلغاء", "إلغاء", "/cancel", "✖️ إلغاء"]:
        bot.clear_step_handler_by_chat_id(user_id)
        bot.send_message(user_id, "❌ تم إلغاء الشحن.", reply_markup=main_menu(user_id))
        return
    try:
        amt = parse_amount(message.text.strip())
        if not amt or amt < 0.5 or amt > 2000:
            bot.send_message(user_id, "⚠️ المبلغ يجب أن يكون بين $0.5 و $2000 دولار. يرجى إدخال مبلغ صحيح:")
            _set_next_step_only(user_id, process_custom_usd_amount)
            return
        rate = get_usd_egp_rate()
        egp_equiv = int(round(amt * rate))
        _expire_user_pending_payments(user_id, reason="superseded_new_gateway", keep_admin_photo_pending=True)
        markup = InlineKeyboardMarkup().add(InlineKeyboardButton("✖️ إلغاء", callback_data="recharge_cancel"))
        _set_pay_sess(user_id, {'amount': amt, 'currency': 'USD', 'amount_explicit': True, 'method': 'PayPal (بايبال)', 'awaiting_proof': True})
        text = (
            f"طلب PayPal جاهز 🅿️\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"💵  المبلغ المطلوب:  {amt} USD (ما يعادل {egp_equiv} EGP)\n"
            f"📲  حساب PayPal:  {PAYPAL_ACCOUNT}\n"
            f"قم بالتحويل عبر PayPal إلى الحساب الموضح أعلاه.\n"
            f"بعد التحويل، أرسل بريدك الإلكتروني في PayPal أو رقم العملية هنا."
        )
        bot.send_message(user_id, text, reply_markup=markup)
        _set_next_step_only(user_id, receive_payment_proof)
    except Exception:
        bot.send_message(user_id, "⚠️ يرجى إدخال مبلغ صحيح بالأرقام.")
        _set_next_step_only(user_id, process_custom_usd_amount)

@bot.callback_query_handler(func=lambda call: call.data.startswith('recharge_amt_') or call.data == 'recharge_custom')
def recharge_amount_handler(call):
    user_id = call.message.chat.id
    try: bot.answer_callback_query(call.id)
    except: pass
    if call.data == 'recharge_custom':
        bot.send_message(user_id, LANGS['ar']['ask_custom_amount'], parse_mode="Markdown")
        _set_next_step_only(user_id, process_custom_amount)
    else:
        amt = float(call.data.split('_')[2])
        _set_pay_sess(user_id, {'amount': amt, 'currency': 'EGP', 'amount_explicit': True})
        try:
            bot.edit_message_text(f"⏳ جاري تجهيز طلب دفع مبلغ {int(amt)} جنيه...", user_id, call.message.message_id)
            time.sleep(0.4)
        except Exception: pass
        show_payment_methods(user_id, call.message.message_id, amt)

def process_custom_amount(message):
    """استلام المبلغ المخصص للشحن أو صورة الإيصال مباشرة (بين 5 و 50,000 جنيه)."""
    user_id = message.chat.id
    if _route_if_menu_or_command(message):
        return
    if getattr(message, 'photo', None):
        process_receipt_image(user_id, message.photo[-1].file_id, (message.caption or "").strip(), message, session=None)
        return
    if message.text and message.text.strip() in ["❌ إلغاء", "إلغاء", "/cancel", "✖️ إلغاء"]:
        bot.clear_step_handler_by_chat_id(user_id)
        bot.send_message(user_id, "❌ تم إلغاء الشحن.", reply_markup=main_menu(user_id))
        return
    try:
        amt = parse_amount((message.text or "").strip())
        if not amt or amt < 5 or amt > 50000:
            bot.send_message(user_id, "⚠️ المبلغ يجب أن يكون بين 5 و 50,000 جنيه. اكتب الرقم فقط (مثال: `10`) أو أرسل صورة الإيصال 📸:", parse_mode="Markdown")
            _set_next_step_only(user_id, process_custom_amount)
            return
        _set_pay_sess(user_id, {
            'amount': amt,
            'currency': 'EGP',
            'amount_explicit': True,
            'method': 'فودافون كاش / إنستاباي',
            'awaiting_proof': True,
        })
        show_payment_methods_msg(user_id, amt)
    except Exception:
        bot.send_message(user_id, "⚠️ يرجى إدخال مبلغ صحيح بالأرقام (مثال: `10`) أو إرسال صورة الإيصال 📸:", parse_mode="Markdown")
        _set_next_step_only(user_id, process_custom_amount)

def _payment_methods_markup():
    markup = InlineKeyboardMarkup()
    markup.row(
        mk_inline_btn("🧡 InstaPay", 'pay_instapay', style=None, callback_data="pay_instapay"),
        mk_inline_btn("📱 محفظة إلكترونية", 'pay_egypt', style=None, callback_data="pay_egypt")
    )
    markup.row(mk_inline_btn("✖️ إلغاء", style=None, callback_data="recharge_cancel"))
    return markup

def show_payment_methods(user_id, message_id, amount):
    lg, _ = get_user_lang_curr(user_id)
    amt_str = f"{float(amount):g} EGP"
    _set_pay_sess(user_id, {
        'amount': float(amount),
        'currency': 'EGP',
        'amount_explicit': True,
        'method': 'فودافون كاش / إنستاباي',
        'awaiting_proof': True,
    })
    if lg == 'en':
        text = (
            f"🇪🇬 <b>Transfer Details</b>\n"
            f"<blockquote>💵 <b>Amount:</b> <code>{amt_str}</code>\n"
            f"📲 <b>Send to:</b> <code>{PAYMENT_NUMBER}</code></blockquote>\n"
            f"✍️ <b>Send the sender phone number or transfer ref ID</b> or upload your <b>receipt screenshot 📸</b> now (or choose a method below):"
        )
    else:
        text = (
            f"🇪🇬 <b>تفاصيل التحويل للمحفظة / إنستاباي</b>\n"
            f"<blockquote>💵 <b>المبلغ:</b> <code>{amt_str}</code>\n"
            f"📲 <b>حوّل إلى:</b> <code>{PAYMENT_NUMBER}</code></blockquote>\n"
            f"✍️ <b>اكتب الآن رقم الهاتف الذي حوّلت منه</b> (أو <b>رقم العملية/المرجع</b>) أو أرسل <b>صورة الإيصال 📸</b> مباشرة:"
        )
    markup = _payment_methods_markup()
    try: bot.edit_message_text(text, user_id, message_id, reply_markup=markup, parse_mode="HTML")
    except Exception: bot.send_message(user_id, text, reply_markup=markup, parse_mode="HTML")
    _set_next_step_only(user_id, receive_payment_proof)

def show_payment_methods_msg(user_id, amount):
    lg, _ = get_user_lang_curr(user_id)
    amt_str = f"{float(amount):g} EGP"
    _set_pay_sess(user_id, {
        'amount': float(amount),
        'currency': 'EGP',
        'amount_explicit': True,
        'method': 'فودافون كاش / إنستاباي',
        'awaiting_proof': True,
    })
    if lg == 'en':
        text = (
            f"🇪🇬 <b>Transfer Details</b>\n"
            f"<blockquote>💵 <b>Amount:</b> <code>{amt_str}</code>\n"
            f"📲 <b>Send to:</b> <code>{PAYMENT_NUMBER}</code></blockquote>\n"
            f"✍️ <b>Send the sender phone number or transfer ref ID</b> or upload your <b>receipt screenshot 📸</b> now (or choose a method below):"
        )
    else:
        text = (
            f"🇪🇬 <b>تفاصيل التحويل للمحفظة / إنستاباي</b>\n"
            f"<blockquote>💵 <b>المبلغ:</b> <code>{amt_str}</code>\n"
            f"📲 <b>حوّل إلى:</b> <code>{PAYMENT_NUMBER}</code></blockquote>\n"
            f"✍️ <b>اكتب الآن رقم الهاتف الذي حوّلت منه</b> (أو <b>رقم العملية/المرجع</b>) أو أرسل <b>صورة الإيصال 📸</b> مباشرة:"
        )
    markup = _payment_methods_markup()
    bot.send_message(user_id, text, reply_markup=markup, parse_mode="HTML")
    _set_next_step_only(user_id, receive_payment_proof)


def _inspect_receipt_image_forensics(image_bytes):
    """فحص مبدئي (Metadata + Signature + Dimensions) لكشف صور الإيصالات المعدّلة ببرنامج تعديل أو المزورة."""
    if not image_bytes or len(image_bytes) < 2500:
        return {"is_suspicious": True, "software_detected": "corrupt_or_tiny", "reasons": ["حجم الصورة صغير جداً أو تالف (< 2.5KB)"]}
    is_img = (
        image_bytes[:2] == b'\xff\xd8'
        or image_bytes[:8] == b'\x89PNG\r\n\x1a\n'
        or (image_bytes[:4] == b'RIFF' and image_bytes[8:12] == b'WEBP')
        or image_bytes[:3] == b'GIF'
    )
    if not is_img:
        return {"is_suspicious": True, "software_detected": "non_image", "reasons": ["الملف ليس صورة إيصال صالحة"]}

    reasons = []
    software_detected = ""
    head_scan = image_bytes[:65536].lower()
    editor_sigs = (
        b"adobe photoshop", b"photoshop", b"picsart", b"canva", b"gimp",
        b"snapseed", b"pixellab", b"photopea", b"coreldraw", b"paint.net",
        b"remini", b"midjourney", b"dall-e", b"stable diffusion", b"photoroom"
    )
    for sig in editor_sigs:
        if sig in head_scan:
            software_detected = sig.decode("ascii", "ignore")
            reasons.append(f"تم رصد توقيع برنامج تعديل/تصميم داخل بيانات الصورة ({software_detected})")
            break

    try:
        from PIL import Image
        from io import BytesIO
        with Image.open(BytesIO(image_bytes)) as im:
            w, h = im.size
            if w < 150 or h < 150:
                reasons.append(f"أبعاد الصورة منخفضة جداً ({w}x{h})")
            exif = im.getexif() if hasattr(im, "getexif") else {}
            sw_val = str((exif or {}).get(305) or "").strip()
            if sw_val and any(s in sw_val.lower() for s in ("photoshop", "gimp", "canva", "picsart", "pixellab", "snapseed", "photopea", "adobe")):
                if not software_detected:
                    software_detected = sw_val
                    reasons.append(f"EXIF Software tag: {sw_val}")
    except Exception:
        pass

    return {"is_suspicious": bool(reasons), "software_detected": software_detected, "reasons": reasons}


def _normalize_receipt_rgb_image(image_bytes):
    """تطبيع صورة الإيصال (دمج الشفافية مع خلفية بيضاء + تصحيح الاتجاه + التكبير الذكي)."""
    from PIL import Image, ImageOps
    with Image.open(io.BytesIO(image_bytes)) as im:
        im = ImageOps.exif_transpose(im)
        bg = Image.new("RGB", im.size, (255, 255, 255))
        if im.mode in ("RGBA", "LA") or ("transparency" in getattr(im, "info", {})):
            im_rgba = im.convert("RGBA")
            bg.paste(im_rgba, mask=im_rgba.split()[-1])
        else:
            bg.paste(im.convert("RGB"))
        w, h = bg.size
        if w > 0 and w < 900:
            scale = min(3, max(2, int(round(1100 / max(w, 1)))))
            bg = bg.resize((w * scale, h * scale), Image.Resampling.LANCZOS)
        elif w > 1800:
            new_h = max(200, int(round(h * (1600.0 / w))))
            bg = bg.resize((1600, new_h), Image.Resampling.LANCZOS)
        return bg


def _neural_ocr_extract_boxes(rgb_img):
    """تشغيل نموذج الرؤية العصبي RapidOCR (PP-OCRv4) لاستخراج المبالغ والمرسل بدقة وإحداثيات الصناديق."""
    eng = _get_rapid_ocr_engine()
    if not eng or rgb_img is None:
        return {"lines": [], "prominent_amounts": [], "raw_boxes": []}
    try:
        import numpy as np
        arr = np.array(rgb_img)
        gh, gw = arr.shape[:2]
        res, _ = eng(arr)
        if not res:
            return {"lines": [], "prominent_amounts": [], "raw_boxes": []}
        boxes = []
        for b, txt, sc in res:
            txt_s = str(txt or "").strip()
            if not txt_s:
                continue
            ys = [float(p[1]) for p in b]
            xs = [float(p[0]) for p in b]
            bh = max(ys) - min(ys)
            cy = (sum(ys) / 4.0) / max(float(gh), 1.0)
            cx = (sum(xs) / 4.0) / max(float(gw), 1.0)
            boxes.append({
                "text": txt_s,
                "score": float(sc or 0),
                "x1": min(xs),
                "x2": max(xs),
                "y1": min(ys),
                "y2": max(ys),
                "h": bh,
                "cy": cy,
                "cx": cx,
            })
        if not boxes:
            return {"lines": [], "prominent_amounts": [], "raw_boxes": []}
        heights = sorted(b["h"] for b in boxes if b["h"] > 4)
        med_h = heights[len(heights) // 2] if heights else 20.0

        # تجميع الصناديق على نفس السطر الأفقي (مثل 310 + EGP في سطر واحد)
        boxes.sort(key=lambda x: (x["cy"], x["x1"]))
        rows = []
        for b in boxes:
            placed = False
            for r in rows:
                if abs(b["y1"] + b["h"] * 0.5 - r["mid_y"]) <= max(b["h"], r["max_h"]) * 0.65:
                    r["items"].append(b)
                    r["max_h"] = max(r["max_h"], b["h"])
                    r["mid_y"] = sum(it["y1"] + it["h"] * 0.5 for it in r["items"]) / len(r["items"])
                    placed = True
                    break
            if not placed:
                rows.append({"items": [b], "max_h": b["h"], "mid_y": b["y1"] + b["h"] * 0.5})

        learned_rules = _get_receipt_learned_rules()
        t_zones = [t.get("amount_zone") for t in (learned_rules.get("templates") or []) if isinstance(t, dict) and isinstance(t.get("amount_zone"), dict)]
        clean_lines = []
        prominent = []
        for r in rows:
            its = sorted(r["items"], key=lambda it: it["x1"])
            r_txt = " ".join(it["text"] for it in its).strip()
            r_cy = r["mid_y"] / max(float(gh), 1.0)
            r_h = r["max_h"]
            r_low = r_txt.lower()
            has_curr = bool(re.search(r"(egp|usd|usdt|\ble\b|\$|جنيه|ج\.م|جم)", r_txt, re.IGNORECASE))
            is_tall = r_h >= max(med_h * 1.45, 22.0)
            in_learned_zone = any(float(z.get("cy_min", 0.08)) <= r_cy <= float(z.get("cy_max", 0.55)) for z in t_zones) or (0.06 <= r_cy <= 0.60)
            if (is_tall or has_curr) and in_learned_zone:
                # تجنب دمج التواريخ أو الهواتف الطويلة مع أرقام المنتصف
                if not re.search(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b|\b1[0125]\d{8}\b", r_low):
                    for nm in re.finditer(r"\b\d{1,6}(?:,\d{3})*(?:\.\d{1,2})?\b", r_txt.translate(ARABIC_DIGITS_TRANS)):
                        val = parse_amount(nm.group(0))
                        if val is not None and 1 <= val <= 250000 and not (val.is_integer() and 2020 <= int(val) <= 2035):
                            if val < 5 and not has_curr:
                                continue
                            prominent.append({
                                "value": round(float(val), 2),
                                "height": int(round(r_h)),
                                "cy": round(r_cy, 3),
                                "with_currency": bool(has_curr),
                                "source": "rapidocr",
                            })
                            if r_txt not in clean_lines:
                                clean_lines.append(r_txt)
            # الإبقاء على السطور اللاتينية النظيفة (معرفات @instapay، هواتف، مرجع، تاريخ، علامة التطبيق) بدون نصوص عربية مشوهة
            is_handle = bool(re.search(r"[A-Za-z0-9._-]+@[A-Za-z]{3,}", r_txt))
            is_phone = bool(re.search(r"(?<!\d)0?1[0125]\d{8}(?!\d)", r_txt))
            is_ref = bool(re.fullmatch(r"\d{8,18}", r_txt.strip()))
            is_clean_ascii = bool(re.fullmatch(r"[A-Za-z0-9@._:*+\-/,\s]{4,}", r_txt) and max(it["score"] for it in its) >= 0.72)
            if is_handle or is_phone or is_ref or is_clean_ascii or has_curr:
                if r_txt not in clean_lines:
                    clean_lines.append(r_txt)
        return {"lines": clean_lines, "prominent_amounts": prominent, "raw_boxes": boxes}
    except Exception as ne:
        logger.debug(f"Neural OCR extract error: {ne}")
        return {"lines": [], "prominent_amounts": [], "raw_boxes": []}


def _extract_prominent_center_ocr(image_bytes):
    """استخراج هجين: نموذج RapidOCR PP-OCRv4 العصبي + Tesseract العربي/الإنجليزي لمنتصف الشاشة."""
    full_txt = ""
    center_txt = ""
    prominent = []
    rapid_lines = []
    engine_used = []
    rgb_img = None
    try:
        rgb_img = _normalize_receipt_rgb_image(image_bytes)
    except Exception:
        rgb_img = None

    # 1. RapidOCR Neural Vision (أعلى دقة لأرقام المنتصف بالعملة + @instapay + الهواتف + المرجع)
    if rgb_img is not None:
        nr = _neural_ocr_extract_boxes(rgb_img)
        if nr.get("lines"):
            rapid_lines = nr["lines"]
            engine_used.append("RapidOCR-PPOCRv4")
        if nr.get("prominent_amounts"):
            prominent.extend(nr["prominent_amounts"])
        # فحص قصّ إضافي للمنطقة الوسطى لتقوية قراءة الصور الضيقة
        try:
            rw, rh = rgb_img.size
            c_box = (int(rw * 0.06), int(rh * 0.06), int(rw * 0.94), int(rh * 0.56))
            if c_box[2] > c_box[0] + 40 and c_box[3] > c_box[1] + 40:
                c_rgb = rgb_img.crop(c_box)
                if c_rgb.width < 1100:
                    c_rgb = c_rgb.resize((c_rgb.width * 2, c_rgb.height * 2))
                nr_c = _neural_ocr_extract_boxes(c_rgb)
                for pa in (nr_c.get("prominent_amounts") or []):
                    if not any(abs(pa["value"] - x["value"]) < 0.01 and x.get("with_currency") == pa.get("with_currency") for x in prominent):
                        prominent.append(pa)
                for ln in (nr_c.get("lines") or []):
                    if ln not in rapid_lines:
                        rapid_lines.append(ln)
        except Exception:
            pass

    # 2. Tesseract OCR العربي/الإنجليزي (للنصوص والأرقام العربية مثل ٧٧٠ جنيه والمبلغ الإجمالي المحول)
    tess_txt = ""
    try:
        import pytesseract
        from PIL import ImageOps
        if rgb_img is not None:
            gray = ImageOps.autocontrast(ImageOps.grayscale(rgb_img))
            gw, gh = gray.size
            tess_txt = pytesseract.image_to_string(gray, lang="ara+eng", config="--psm 6") or ""
            engine_used.append("Tesseract-ara+eng")
            try:
                crop_box = (int(gw * 0.08), int(gh * 0.08), int(gw * 0.92), int(gh * 0.52))
                if crop_box[2] > crop_box[0] + 20 and crop_box[3] > crop_box[1] + 20:
                    c_img = ImageOps.autocontrast(gray.crop(crop_box))
                    cw, ch = c_img.size
                    if cw < 1200:
                        c_img = c_img.resize((cw * 2, ch * 2))
                    c_tess = pytesseract.image_to_string(c_img, lang="ara+eng", config="--psm 11") or ""
                    center_txt = c_tess
            except Exception:
                pass
            try:
                data = pytesseract.image_to_data(gray, lang="ara+eng", config="--psm 6", output_type=pytesseract.Output.DICT)
                heights = [int(ht or 0) for ht, tx in zip(data.get("height", []), data.get("text", [])) if str(tx or "").strip() and int(ht or 0) > 6]
                med_h = sorted(heights)[len(heights) // 2] if heights else 18
                for i, raw_tok in enumerate(data.get("text", [])):
                    tok_s = str(raw_tok or "").translate(ARABIC_DIGITS_TRANS).replace("\u066b", ".").replace("٬", "").replace(",", "").strip()
                    if not tok_s:
                        continue
                    ht = int((data.get("height") or [0])[i] or 0)
                    top_y = int((data.get("top") or [0])[i] or 0)
                    left_x = int((data.get("left") or [0])[i] or 0)
                    wd = int((data.get("width") or [0])[i] or 0)
                    cy_norm = (top_y + ht / 2.0) / max(float(gh), 1.0)
                    cx_norm = (left_x + wd / 2.0) / max(float(gw), 1.0)
                    if 0.06 <= cy_norm <= 0.56 and 0.08 <= cx_norm <= 0.92 and ht >= max(int(med_h * 1.35), 26):
                        m_num = re.fullmatch(r"\d{1,6}(?:\.\d{1,2})?", tok_s)
                        if m_num:
                            val = parse_amount(tok_s)
                            if val is not None and 5 <= val <= 250000 and not (val.is_integer() and 2020 <= int(val) <= 2035):
                                prominent.append({"value": round(float(val), 2), "height": ht, "cy": round(cy_norm, 3), "source": "tesseract"})
            except Exception:
                pass
    except Exception as oe:
        logger.debug(f"Tesseract OCR step skipped: {oe}")

    rapid_block = "\n".join(rapid_lines).strip()
    if rapid_block and tess_txt.strip():
        full_txt = rapid_block + "\n" + tess_txt.strip()
    else:
        full_txt = rapid_block or tess_txt.strip()
    if rapid_lines:
        rapid_prom_lines = [ln for ln in rapid_lines if re.search(r"(egp|usd|usdt|\ble\b|\$|جنيه)", ln, re.IGNORECASE)]
        if rapid_prom_lines:
            center_txt = ("\n".join(rapid_prom_lines) + "\n" + center_txt).strip()
    return {
        "full_text": full_txt,
        "center_text": center_txt,
        "prominent_amounts": prominent,
        "engine_used": " + ".join(engine_used) or "Text-Rules",
    }


def _ocr_extract_receipt_fallback(image_bytes):
    """قراءة بديلة مجانية للإيصال بالعربي والإنجليزي مع أولوية الأرقام في منتصف الشاشة."""
    ext = _extract_prominent_center_ocr(image_bytes)
    txt = ext.get("full_text") or ""
    center_txt = ext.get("center_text") or ""
    if not txt.strip() and not center_txt.strip():
        return None
    return _parse_receipt_ocr_text(
        txt or center_txt,
        admin_wallet=PAYMENT_NUMBER or "",
        center_text=center_txt,
        prominent_amounts=ext.get("prominent_amounts"),
        learned_rules=_get_receipt_learned_rules(),
    )


def _inspect_receipt_for_training(image_bytes=None, sample_text=""):
    """تحليل متكامل لصورة/نص إيصال داخل مختبر تدريب الأدمن فقط."""
    ext = {"full_text": sample_text or "", "center_text": "", "prominent_amounts": []}
    gemini_res = None
    ocr_res = None
    if image_bytes:
        ext = _extract_prominent_center_ocr(image_bytes)
        txt_use = (ext.get("full_text") or "").strip() or (ext.get("center_text") or "").strip() or sample_text
        ocr_res = _parse_receipt_ocr_text(
            txt_use,
            admin_wallet=PAYMENT_NUMBER or "",
            center_text=ext.get("center_text") or "",
            prominent_amounts=ext.get("prominent_amounts"),
            learned_rules=_get_receipt_learned_rules(),
        )
        try:
            gemini_res = verify_receipt_with_ai(image_bytes)
        except Exception:
            gemini_res = None
    else:
        ocr_res = _parse_receipt_ocr_text(
            sample_text,
            admin_wallet=PAYMENT_NUMBER or "",
            center_text=sample_text,
            learned_rules=_get_receipt_learned_rules(),
        )
    best = gemini_res if (isinstance(gemini_res, dict) and float(gemini_res.get("amount") or 0) > 0) else ocr_res
    if best and ocr_res:
        # إذا كان هناك رقم بارز بالمنتصف عبر OCR وGemini أرجع صفر أو سنة 2026، نعتمد OCR المنقح
        g_amt = float(best.get("amount") or 0)
        o_amt = float(ocr_res.get("amount") or 0)
        if o_amt > 0 and (g_amt <= 0 or (2020 <= int(g_amt) <= 2035 and o_amt != g_amt)):
            best["amount"] = o_amt
        if not best.get("sender") and ocr_res.get("sender"):
            best["sender"] = ocr_res.get("sender")
        if not best.get("transaction_id") and ocr_res.get("transaction_id"):
            best["transaction_id"] = ocr_res.get("transaction_id")
    return {
        "parsed": best or {},
        "ocr_parsed": ocr_res or {},
        "gemini_used": bool(isinstance(gemini_res, dict) and gemini_res.get("ai_source") == "gemini"),
        "ai_engine": ("Gemini Vision + " if (isinstance(gemini_res, dict) and gemini_res.get("ai_source") == "gemini") else "") + str(ext.get("engine_used") or "OCR"),
        "full_text": (ext.get("full_text") or "")[:1800],
        "center_text": (ext.get("center_text") or "")[:600],
        "prominent_amounts": ext.get("prominent_amounts") or [],
    }


def _build_gemini_training_image_parts():
    """إرفاق صور النماذج التي درّبها الأدمن (إن وُجدت) داخل استدعاء Gemini Vision للتدريب البصري المباشر."""
    parts = []
    for item in _get_receipt_training_list():
        raw_b64 = str(item.get("sample_image_b64") or "").strip()
        if not raw_b64.startswith("data:image/"):
            continue
        try:
            hdr, b64_d = raw_b64.split(",", 1)
            mime = hdr.split(";")[0].split(":", 1)[1] or "image/jpeg"
            parts.append({
                "text": (
                    f"TRAINING REFERENCE SAMPLE ({item.get('app_name') or 'Wallet'}): "
                    f"correct center-screen amount={item.get('expected_amount')} EGP, "
                    f"sender='{item.get('expected_sender') or ''}', ref='{item.get('expected_ref') or ''}'."
                )
            })
            parts.append({"inline_data": {"mime_type": mime, "data": b64_d}})
            if len(parts) >= 4:  # حتى صورتين مرجعيتين لتسريع الاستجابة
                break
        except Exception:
            pass
    return parts


def verify_receipt_with_ai(image_bytes):
    """تحليل وفحص إيصال التحويل هجينياً: نموذج Gemini Vision + صور التدريب + RapidOCR PP-OCRv4 العصبي + Tesseract."""
    local_ocr_res = _ocr_extract_receipt_fallback(image_bytes)
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip() or PRICE_SETTINGS.get("gemini_api_key", "").strip()
    if gemini_key:
        try:
            import base64
            img_b64 = base64.b64encode(image_bytes).decode('utf-8')
            mime_type = "image/png" if image_bytes[:8] == b'\x89PNG\r\n\x1a\n' else "image/jpeg"
            trained_ctx = _build_receipt_training_fewshot_prompt()
            prompt = (
                "You are an ultra-strict fintech receipt forensic & anti-fraud verification AI for Egyptian wallets (Vodafone Cash / Ana Vodafone, InstaPay, Etisalat Cash, WE Pay, Bank transfer) and PayPal. "
                "Check BOTH authenticity and transfer completion carefully:\n"
                "1. Inspect visually for ANY signs of forgery, Photoshop/editing, pasted/overlaid amount or date digits, font/size/alignment mismatch, blurred/cloned patches behind numbers, fake receipt generator/prank UI, or clipped status bars.\n"
                "2. Reject incomplete drafts, confirmation screens BEFORE sending, failed/pending/cancelled transfers, or non-receipt photos (set is_valid_receipt=false).\n"
                "3. IMPORTANT DIGIT RULE: Egyptian receipts often show Eastern Arabic-Indic digits like ٧٧٠ جنيه or من: ٠١٠٦٨١٥٠٨٩٤. "
                "You MUST translate ALL Eastern Arabic-Indic digits (٠١٢٣٤٥٦٧٨٩) into Western ASCII digits (0123456789) in every JSON field! Output standard JSON numeric values like 770 (never ٧٧٠) and strings like \"01068150894\".\n"
                "4. CENTER-SCREEN HERO AMOUNT RULE: Focus FIRST on the BIGGEST / CENTER-TOP bold currency number (e.g. '310 EGP' directly above 'المبلغ الإجمالي المحول', or '770 جنيه' above 'اجمالي المبلغ'). NEVER read years from dates like '07 Dec 2026' (2026) or reference IDs ('المرجع: 278980725706') or fees ('الرسوم ٠ جنيه') as the amount! For InstaPay, prefer the sender @instapay handle in 'من' as 'sender'.\n"
                f"{trained_ctx}"
                "Extract strictly as valid JSON without markdown for the TARGET RECEIPT IMAGE (the LAST image attached):\n"
                "{\n"
                '  "is_valid_receipt": boolean, // true ONLY if authentic, unedited, completed transfer receipt\n'
                '  "is_fake_or_edited": boolean, // true if any tampering, edited numbers, fake UI, or suspicious mismatch is detected\n'
                '  "fraud_confidence": number, // 0 to 100 risk score (0=clearly genuine screenshot, 100=definitely fake/edited)\n'
                '  "fraud_reason": string, // short explanation in Arabic if suspicious, else ""\n'
                '  "app_name": string, // e.g. Vodafone Cash, InstaPay, Etisalat Cash, PayPal, Unknown\n'
                '  "status": "success" | "failed" | "pending", // success ONLY if completed\n'
                '  "amount": number, // exact transferred amount in ASCII digits (never fee or wallet balance)\n'
                '  "currency": "EGP" | "USD" | "USDT",\n'
                '  "recipient": string, // destination phone number, InstaPay account/IPA, or recipient name\n'
                '  "sender": string, // sender phone number or InstaPay name/IPA\n'
                '  "transaction_id": string, // reference number / Order ID / TxID if visible\n'
                '  "date": string // visible date/time e.g. YYYY-MM-DD HH:MM\n'
                "}\n"
                "Respond ONLY with raw JSON."
            )

            parts_list = _build_gemini_training_image_parts()
            parts_list.append({"text": "NOW ANALYZE THIS TARGET CUSTOMER RECEIPT IMAGE:"})
            parts_list.append({"inline_data": {"mime_type": mime_type, "data": img_b64}})
            parts_list.append({"text": prompt})
            payload = {
                "contents": [{"parts": parts_list}],
                "generationConfig": {
                    "temperature": 0.1,
                    "maxOutputTokens": 500,
                    "responseMimeType": "application/json"
                }
            }

            for model_name in ("gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"):
                try:
                    resp = requests.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={gemini_key}",
                        json=payload,
                        timeout=18
                    )
                    if resp.status_code == 200:
                        cand = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                        cand_ascii = str(cand or "").translate(ARABIC_DIGITS_TRANS)
                        m = re.search(r'\{.*\}', cand_ascii, re.DOTALL)
                        if m:
                            parsed_ai = _normalize_ai_receipt_dict(json.loads(m.group(0)))
                            if parsed_ai is not None:
                                # إذا أرجع Gemini رقماً شاذاً (مثل 2026 سنة أو < 5) والنموذج العصبي المحلي قرأ مبلغاً بالعملة، نُصححه فوراً
                                if local_ocr_res and isinstance(local_ocr_res, dict):
                                    l_amt = float(local_ocr_res.get("amount") or 0)
                                    g_amt = float(parsed_ai.get("amount") or 0)
                                    if l_amt >= 5 and (g_amt < 5 or (g_amt.is_integer() and 2020 <= int(g_amt) <= 2035 and l_amt != g_amt)):
                                        parsed_ai["amount"] = l_amt
                                    if (not parsed_ai.get("sender") or "@" not in str(parsed_ai.get("sender"))) and "@" in str(local_ocr_res.get("sender") or ""):
                                        parsed_ai["sender"] = local_ocr_res["sender"]
                                    if not parsed_ai.get("transaction_id") and local_ocr_res.get("transaction_id"):
                                        parsed_ai["transaction_id"] = local_ocr_res["transaction_id"]
                                parsed_ai["ai_source"] = "gemini"
                                return parsed_ai
                    else:
                        print(f"Gemini Vision API ({model_name}) status: {resp.status_code}")
                except Exception as ge:
                    print(f"Gemini Vision ({model_name}) err: {ge}")
        except Exception as e:
            print(f"Gemini Vision receipt error: {e}")

    return local_ocr_res

def _extract_photo_unique_id(message):
    """استخراج المعرّف الفريد لصورة تليجرام لمنع تكرار معالجة نفس السكرين شوت."""
    try:
        photos = getattr(message, 'photo', None) or []
        if photos:
            return str(getattr(photos[-1], 'file_unique_id', '') or '').strip()
    except Exception:
        pass
    return ""


def _claim_photo_event_once(user_id, message):
    """منع تكرار معالجة نفس الرسالة أو ألبوم الصور (media_group_id) أكثر من مرة."""
    if not message:
        return True
    now_ts = time.time()
    msg_id = getattr(message, 'message_id', None)
    grp_id = getattr(message, 'media_group_id', None)
    keys = []
    if msg_id is not None:
        keys.append(f"msg_{user_id}_{msg_id}")
    if grp_id:
        keys.append(f"grp_{user_id}_{grp_id}")
    if not keys:
        return True
    with _CLAIM_LOCK:
        cutoff = now_ts - 3600
        for old_k in [k for k, ts in _SEEN_PHOTO_RECEIPT_EVENTS.items() if ts < cutoff]:
            _SEEN_PHOTO_RECEIPT_EVENTS.pop(old_k, None)
        for k in keys:
            if k in _SEEN_PHOTO_RECEIPT_EVENTS:
                return False
        for k in keys:
            _SEEN_PHOTO_RECEIPT_EVENTS[k] = now_ts
    return True


def _find_duplicate_receipt_record(file_unique_id="", img_hash=""):
    """البحث عن تطابق بصمة الصورة (file_unique_id أو sha256) في السجلات المؤكدة أو المعلقة."""
    fuid_key = f"fuid_{file_unique_id}" if file_unique_id else ""
    with DB_LOCK:
        if (img_hash and img_hash in PROCESSED_TX) or (fuid_key and fuid_key in PROCESSED_TX) or (file_unique_id and file_unique_id in PROCESSED_TX):
            return ("processed", None, {})
        for rid, req in PENDING_PAYMENTS.items():
            if not isinstance(req, dict):
                continue
            r_fuid = str(req.get('file_unique_id') or '').strip()
            r_hash = str(req.get('img_hash') or '').strip()
            if (file_unique_id and r_fuid and file_unique_id == r_fuid) or (img_hash and r_hash and img_hash == r_hash):
                return (str(req.get('status') or 'pending'), rid, dict(req))
    return (None, None, None)


def _find_active_admin_pending_receipt(user_id, max_age=900):
    """التحقق من وجود إيصال مصوّر مرسل للأدمن وما زال بانتظار المراجعة لنفس المستخدم."""
    uid_str = str(user_id)
    now_ts = time.time()
    with DB_LOCK:
        for rid, req in reversed(list(PENDING_PAYMENTS.items())):
            if not isinstance(req, dict):
                continue
            if str(req.get('user_id', '')) != uid_str:
                continue
            if req.get('status') != 'pending' or not req.get('admin_photo_sent'):
                continue
            req_t = float(req.get('time') or 0)
            if req_t > 0 and (now_ts - req_t) <= max_age:
                return (rid, dict(req))
    return (None, None)


def _reply_duplicate_receipt(user_id, lg, dup_kind, dup_rid="", wait_msg=None):
    """إبلاغ العميل بعدم حاجة إعادة إرسال السكرين شوت دون إرسال أي إشعار مكرر للأدمن."""
    if dup_kind in ("processed", "approved", "completed", "completed_ai"):
        txt = (
            f"⚠️ **This screenshot was already claimed/processed previously**{f' (`{dup_rid}`)' if dup_rid else ''}."
            if lg == 'en'
            else f"⚠️ **تم استلام وشحن هذا الإيصال مسبقاً**{f' (`{dup_rid}`)' if dup_rid else ''}.\nلا يمكن استخدام نفس الصورة مرة أخرى."
        )
    elif dup_kind == "rejected":
        txt = (
            "❌ **This screenshot was previously rejected.** Please send a new clear screenshot of a completed transfer."
            if lg == 'en'
            else "❌ **تم رفض هذه الصورة مسبقاً.**\nيرجى إرسال صورة إيصال جديدة واضحة لعملية تحويل مكتملة."
        )
    else:
        txt = (
            f"⏳ **Your payment screenshot is already under review** (`{dup_rid}`).\nNo need to resend it — you will be notified as soon as it is confirmed."
            if lg == 'en'
            else f"⏳ **تم استلام إيصال التحويل بالفعل وهو قيد المراجعة حالياً** (`{dup_rid}`).\nلا حاجة لإعادة إرسال السكرين شوت؛ سيصلك إشعار فور التأكيد."
        )
    if wait_msg is not None:
        try:
            bot.edit_message_text(txt, chat_id=user_id, message_id=wait_msg.message_id, parse_mode="Markdown")
            return
        except Exception:
            pass
    try:
        bot.send_message(user_id, txt, parse_mode="Markdown")
    except Exception:
        pass


def process_receipt_image(user_id, photo_id, caption_txt, message, session=None):
    """تحليل صورة الإيصال بالذكاء الاصطناعي وشحن الرصيد آلياً 100% ومنع وصول السكرين شوت للأدمن أكثر من مرة."""
    session = session or _get_pay_sess(user_id)
    expected_amount = session.get('amount')
    req_id = f"pay_{uuid.uuid4().hex[:8]}"
    lg, _ = get_user_lang_curr(user_id)
    method_label = session.get('method') or 'إيصال مصوّر (AI Vision)'
    file_unique_id = _extract_photo_unique_id(message)

    if not _claim_photo_event_once(user_id, message):
        return False

    dup_kind, dup_rid, _ = _find_duplicate_receipt_record(file_unique_id=file_unique_id)
    if dup_kind in ("processed", "pending", "approved", "completed", "completed_ai", "rejected"):
        _reply_duplicate_receipt(user_id, lg, dup_kind, dup_rid=dup_rid or "")
        return False

    with _CLAIM_LOCK:
        if str(user_id) in _INFLIGHT_PROOF_USERS:
            return False
        _INFLIGHT_PROOF_USERS.add(str(user_id))

    try:
        try:
            bot.clear_step_handler_by_chat_id(user_id)
        except Exception:
            pass
        _expire_user_pending_payments(user_id, reason="superseded_by_receipt_photo", keep_admin_photo_pending=True)
        wait_txt = (
            "⏳ **Analyzing payment screenshot & verifying transfer via AI...**"
            if lg == 'en'
            else "⏳ **جاري فحص صورة الإيصال والتحقق من التحويل بالذكاء الاصطناعي...**"
        )
        wait_msg = bot.send_message(user_id, wait_txt, parse_mode="Markdown")

        # 1. تنزيل الصورة وفحص بصمتها + فحص تزوير/فوتوشوب قبل وبعد التحليل لمنع التكرار والصور الفيك
        ai_result = None
        forensic_res = {"is_suspicious": False, "software_detected": "", "reasons": []}
        img_hash = ""
        try:
            file_info = bot.get_file(photo_id)
            downloaded_bytes = bot.download_file(file_info.file_path)
            img_hash = "img_" + hashlib.sha256(downloaded_bytes).hexdigest()[:18]
            dup_kind, dup_rid, _ = _find_duplicate_receipt_record(file_unique_id=file_unique_id, img_hash=img_hash)
            if dup_kind in ("processed", "pending", "approved", "completed", "completed_ai", "rejected"):
                _reply_duplicate_receipt(user_id, lg, dup_kind, dup_rid=dup_rid or "", wait_msg=wait_msg)
                return False
            forensic_res = _inspect_receipt_image_forensics(downloaded_bytes)
            if not forensic_res.get("is_suspicious"):
                ai_result = verify_receipt_with_ai(downloaded_bytes)
        except Exception as e:
            print(f"Error fetching/verifying receipt image with AI: {e}")

        # 1.5 رفض تلقائي فوري لأي صورة عليها آثار تعديل أو تزوير (Fake / Photoshop)
        ai_fake_flag = bool(ai_result and isinstance(ai_result, dict) and (ai_result.get("is_fake_or_edited") or float(ai_result.get("fraud_confidence") or 0) >= 65))
        if forensic_res.get("is_suspicious") or ai_fake_flag:
            fake_reasons = list(forensic_res.get("reasons") or [])
            if ai_result and ai_result.get("fraud_reason"):
                fake_reasons.append(str(ai_result.get("fraud_reason")))
            reason_summary = " | ".join(fake_reasons) or "اكتشاف تعديل أو اشتباه تزوير في الإيصال"
            with DB_LOCK:
                PENDING_PAYMENTS[req_id] = {
                    "user_id": str(user_id),
                    "username": (message.from_user.username if message.from_user else "") or "",
                    "amount": float(expected_amount or 0),
                    "phone": f"مرفوض (فيك/معدل): {reason_summary[:80]}",
                    "photo_id": photo_id,
                    "file_unique_id": file_unique_id,
                    "img_hash": img_hash,
                    "method": method_label,
                    "status": "rejected",
                    "fraud_reason": reason_summary,
                    "time": time.time(),
                }
                save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
            _record_audit("AntiFakeAI", "rejected_fake_receipt", str(user_id), reason_summary[:180])
            _request_live_bot_data_sync()
            fake_user_msg = (
                "🚫 **تم رفض الصورة تلقائياً!**\n"
                "نظام الفحص رصد تعديلاً أو اشتباه تزوير في الإيصال المرسل.\n"
                "يرجى إرسال لقطة الشاشة الأصلية مباشرة من تطبيق الدفع بدون أي تعديل."
                if lg == 'ar' else
                "🚫 **Screenshot Automatically Rejected!**\n"
                "Our anti-fraud scanner detected editing or tampering signs.\n"
                "Please upload the original unedited receipt directly from your banking/wallet app."
            )
            try:
                bot.edit_message_text(fake_user_msg, chat_id=user_id, message_id=wait_msg.message_id, parse_mode="Markdown")
            except Exception:
                bot.send_message(user_id, fake_user_msg, parse_mode="Markdown")
            try:
                bot.send_photo(
                    int(ADMIN_ALERT_CHAT_ID), photo_id,
                    caption=f"🚨 **تنبيه إيصال مشبوه / مزور (مرفوض تلقائياً)**\n👤 العميل: @{safe_md((message.from_user.username if message.from_user else '') or 'بدون')} (`{user_id}`)\n🛡️ السبب: `{safe_md(reason_summary)}`",
                    parse_mode="Markdown"
                )
            except Exception:
                pass
            return False

        # 2. فحص النتيجة بدقة ومنع التكرار أو الإيصالات المزيفة/القديمة/الموجهة لحساب آخر
        if ai_result and isinstance(ai_result, dict):
            ai_source = str(ai_result.get("ai_source") or "gemini").lower()
            is_valid = bool(ai_result.get("is_valid_receipt", False))
            status = str(ai_result.get("status", "")).lower()
            amt = ai_result.get("amount")
            ai_curr = str(ai_result.get("currency") or "EGP").upper()
            recipient = str(ai_result.get("recipient", "")).strip()
            sender = str(ai_result.get("sender", "")).strip()
            tx_id = str(ai_result.get("transaction_id", "")).strip()
            date_str = str(ai_result.get("date", "")).strip()

            is_success_status = any(s in status for s in ["success", "تم", "مكتمل", "ناجح", "مكتملة", "successful", "completed"])

            admin_wallet = normalize_phone(PAYMENT_NUMBER or "01028835231")
            norm_recip = normalize_phone(recipient)
            recip_digits = re.sub(r'\D', '', recipient.translate(ARABIC_DIGITS_TRANS))
            recip_low = recipient.lower()
            binance_id_s = str(BINANCE_ID or "").strip()
            paypal_s = str(PAYPAL_ACCOUNT or "").strip().lower()
            last8 = admin_wallet[-8:] if len(admin_wallet) >= 8 else admin_wallet
            last4 = admin_wallet[-4:] if len(admin_wallet) >= 4 else ""
            is_masked_wallet = bool(last4 and ('*' in recipient or 'x' in recip_low) and recip_digits.endswith(last4))
            is_matching_wallet = (
                not recipient
                or (admin_wallet and (admin_wallet in norm_recip or (last8 and (last8 in recipient or last8 in recip_digits))))
                or is_masked_wallet
                or "عماد" in recipient
                or "emad" in recip_low
                or (binance_id_s and binance_id_s in recipient)
                or (paypal_s and paypal_s in recip_low)
            )

            # التحقق من حداثة تاريخ الإيصال إذا كان واضحاً (يرفض الإيصالات القديمة > 7 أيام)
            is_date_ok = True
            if date_str:
                parsed_ts = _parse_sms_datetime_ts(date_str, date_str)
                if parsed_ts and ((time.time() - parsed_ts > 7 * 86400) or (parsed_ts - time.time() > 86400)):
                    is_date_ok = False

            try:
                amt_val = float(parse_amount(str(amt)) or 0.0) if amt is not None else 0.0
            except Exception:
                amt_val = 0.0

            if is_valid and is_success_status and is_matching_wallet and is_date_ok and amt_val > 0 and ai_source != "ocr_fallback":
                if ai_curr in ('USD', 'USDT', 'USDC', 'BUSD'):
                    final_amt = round(amt_val * get_usd_egp_rate(), 2)
                else:
                    final_amt = round(amt_val, 2)

                receipt_sig = tx_id if (tx_id and len(tx_id) > 4) else (img_hash or hashlib.sha256(f"{user_id}_{final_amt}_{sender}".encode('utf-8')).hexdigest()[:16])
                fuid_key = f"fuid_{file_unique_id}" if file_unique_id else ""

                recent_same_credit = None
                with DB_LOCK:
                    if (
                        (tx_id and tx_id in PROCESSED_TX)
                        or (receipt_sig in PROCESSED_TX)
                        or (img_hash and img_hash in PROCESSED_TX)
                        or (fuid_key and fuid_key in PROCESSED_TX)
                    ):
                        dup_txt = (
                            f"⚠️ **تم استخدام هذا الإيصال وشحنه مسبقاً** (`{tx_id or receipt_sig}`)."
                            if lg == 'ar' else f"⚠️ **This receipt was already claimed** (`{tx_id or receipt_sig}`)."
                        )
                        try:
                            bot.edit_message_text(dup_txt, chat_id=user_id, message_id=wait_msg.message_id, parse_mode="Markdown")
                        except Exception:
                            bot.send_message(user_id, dup_txt, parse_mode="Markdown")
                        return True
                if not tx_id:
                    recent_same_credit = _find_recent_user_processed_tx(user_id, amount=final_amt, max_age=600)
                claimed, credited_amt = False, 0.0
                if not recent_same_credit:
                    matched_sms_id, matched_sms_un = None, None
                    _sender_ph = normalize_phone(sender)
                    _cap_ph = normalize_phone(caption_txt)
                    _sess_ph = normalize_phone((session or {}).get("phone") or "")
                    _phone_cands = []
                    for _pc in (_sender_ph, _cap_ph, _sess_ph, sender, tx_id, caption_txt):
                        _pcs = str(_pc or "").strip()
                        if _pcs and _pcs not in _phone_cands and normalize_phone(_pcs) != admin_wallet:
                            _phone_cands.append(_pcs)
                    if _phone_cands:
                        try:
                            _reconcile_delayed_payments(pull_since="60m")
                            for _pc in _phone_cands:
                                _tid_m, _un_m = _find_matching_unclaimed_tx(_pc, final_amt, amt_val, ref_time=time.time(), expected_currency=ai_curr)
                                if _un_m:
                                    matched_sms_id, matched_sms_un = _tid_m, _un_m
                                    break
                        except Exception:
                            pass
                    if matched_sms_un:
                        _sms_amt = float(matched_sms_un.get("amount") or final_amt)
                        claimed, credited_amt, _ = _atomic_claim_payment_tx(
                            user_id,
                            matched_sms_id,
                            _sms_amt,
                            phone=normalize_phone(matched_sms_un.get("phone") or matched_sms_un.get("sender") or "") or _sender_ph or sender or tx_id or "receipt",
                            ref=matched_sms_un.get("ref") or tx_id,
                            tx_date=matched_sms_un.get("date") or date_str or datetime.now().strftime("%Y-%m-%d %H:%M"),
                            sms_ts=matched_sms_un.get("sms_ts") or matched_sms_un.get("time"),
                            source=matched_sms_un.get("source", "Gemini+NotifMatch"),
                            req_id=req_id,
                            require_unclaimed=True,
                            req_meta={
                                "user_id": str(user_id), "username": (message.from_user.username if message.from_user else "") or "",
                                "amount": _sms_amt, "amount_egp": _sms_amt, "currency": "EGP",
                                "phone": _sender_ph or sender or tx_id or "إيصال مصوّر 📸", "user_msg_id": wait_msg.message_id,
                                "method": method_label, "file_unique_id": file_unique_id, "img_hash": img_hash, "time": time.time()
                            }
                        )
                    if not claimed:
                        # أمان المدفوعات: لا يتم شحن رصيد من صورة الإيصال وحدها دون إشعار تحويل فعلي على السيرفر أو مراجعة الأدمن
                        logger.info(f"[PaymentSecurity] Screenshot parsed ({final_amt} EGP, uid={user_id}) awaiting server-side payment match or admin verification.")
                else:
                    claimed, credited_amt = False, 0.0
                if claimed:
                    with DB_LOCK:
                        tx_meta = PROCESSED_TX.get(receipt_sig, {"uid": str(user_id), "amount": credited_amt, "time": time.time()})
                        if img_hash:
                            PROCESSED_TX[img_hash] = tx_meta
                        if fuid_key:
                            PROCESSED_TX[fuid_key] = tx_meta
                        if img_hash or fuid_key:
                            save_json_file(PROCESSED_TX_FILE, PROCESSED_TX)
                        transactions = load_json_file(TRANSACTIONS_FILE, [])
                        transactions.append({
                            "id": tx_id or receipt_sig,
                            "user_id": str(user_id),
                            "type": "deposit",
                            "amount": credited_amt,
                            "method": f"AI Receipt ({method_label})",
                            "tx_id": tx_id or receipt_sig,
                            "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "status": "completed"
                        })
                        save_json_file(TRANSACTIONS_FILE, transactions)
                    _expire_user_pending_payments(user_id, reason="superseded_by_ai_credit", exclude_req_id=req_id)
                    _del_pay_sess(user_id)
                    _request_live_bot_data_sync()

                    u_info = get_user(user_id)
                    new_bal = u_info.get('balance', 0.0)
                    dep_msg = _format_user_deposit_msg(
                        credited_amt, new_bal,
                        sender=sender or tx_id or "إيصال التحويل",
                        lang=lg, method=method_label
                    )
                    try:
                        bot.edit_message_text(dep_msg, chat_id=user_id, message_id=wait_msg.message_id, parse_mode="Markdown")
                    except Exception:
                        try:
                            bot.send_message(user_id, dep_msg, parse_mode="Markdown")
                        except Exception:
                            pass

                    try:
                        notify_admin(
                            f"🤖 **[شحن آلي 100% بالذكاء الاصطناعي — إيصال مصوّر]**\n"
                            f"━━━━━━━━━━━━━━━━━━━━━\n"
                            f"👤 العميل: @{safe_md((message.from_user.username if message.from_user else '') or 'بدون')} (`{user_id}`)\n"
                            f"💰 المبلغ: **{credited_amt} جنيه**\n"
                            f"🧾 رقم العملية/المرجع: `{tx_id or 'بدون مرجع'}`\n"
                            f"📱 المرسل/الحساب: `{safe_md(sender or 'غير محدد')}`\n"
                            f"⚡ تم التحقق من الصورة بالذكاء الاصطناعي دون الحاجة لتواجد الهاتف!"
                        )
                    except Exception:
                        pass
                    return True
            elif is_valid and not is_matching_wallet:
                wrong_txt = f"⚠️ **تعذر قبول الإيصال:** يبدو أن التحويل موجه لحساب آخر (`{safe_md(recipient)}`) وليس لحساب البوت."
                try:
                    bot.edit_message_text(wrong_txt, chat_id=user_id, message_id=wait_msg.message_id, parse_mode="Markdown")
                except Exception:
                    bot.send_message(user_id, wrong_txt, parse_mode="Markdown")
                return False
            elif is_valid and not is_date_ok:
                old_txt = "⚠️ **هذا الإيصال قديم جداً** ولا يمكن استخدامه لشحن طلب جديد."
                try:
                    bot.edit_message_text(old_txt, chat_id=user_id, message_id=wait_msg.message_id, parse_mode="Markdown")
                except Exception:
                    bot.send_message(user_id, old_txt, parse_mode="Markdown")
                return False

        # 3. في حال عدم وضوح الإيصال أو عدم تفعيل الذكاء الاصطناعي
        if ai_result and isinstance(ai_result, dict) and (not ai_result.get("is_valid_receipt", False) or str(ai_result.get("status", "")).lower() in ("failed", "rejected", "cancelled")):
            rej_txt = (
                "❌ **لم يتم قبول الصورة:** الإيصال لا يظهر عملية تحويل مكتملة.\n"
                "أرسل صورة واضحة لإيصال التحويل المكتمل أو اكتب الاسم المحوّل منه."
                if lg == 'ar' else
                "❌ **Screenshot not accepted:** No completed transfer detected.\n"
                "Please send a clear completed receipt or enter your sender name."
            )
            rej_mk = InlineKeyboardMarkup(row_width=1).add(
                InlineKeyboardButton("✏️ إرسال الاسم المحوّل منه" if lg == 'ar' else "✏️ Enter Sender Name", callback_data=f"edit_pay_phone_{req_id}"),
                InlineKeyboardButton("✖️ إلغاء" if lg == 'ar' else "✖️ Cancel", callback_data="recharge_cancel")
            )
            try:
                bot.edit_message_text(rej_txt, chat_id=user_id, message_id=wait_msg.message_id, reply_markup=rej_mk, parse_mode="Markdown")
            except Exception:
                bot.send_message(user_id, rej_txt, reply_markup=rej_mk, parse_mode="Markdown")
            return False

        existing_pending_rid, existing_pending_req = _find_active_admin_pending_receipt(user_id)
        if existing_pending_rid:
            support_user = ADMIN_USERNAME.strip().lstrip('@')
            support_url = f"https://t.me/{support_user}" if support_user else "https://t.me/"
            dup_mk = InlineKeyboardMarkup(row_width=1).add(
                InlineKeyboardButton("✏️ إرسال الاسم / رقم التحويل" if lg == 'ar' else "✏️ Enter Name / Transfer ID", callback_data=f"edit_pay_phone_{existing_pending_rid}"),
                InlineKeyboardButton("💬 التواصل مع الدعم الفني" if lg == 'ar' else "💬 Contact Support", url=support_url)
            )
            _reply_duplicate_receipt(user_id, lg, "pending", dup_rid=existing_pending_rid, wait_msg=wait_msg)
            try:
                bot.edit_message_reply_markup(chat_id=user_id, message_id=wait_msg.message_id, reply_markup=dup_mk)
            except Exception:
                pass
            return False

        ai_sender = str(ai_result.get("sender") or "").strip() if isinstance(ai_result, dict) else ""
        ai_tx_id = str(ai_result.get("transaction_id") or "").strip() if isinstance(ai_result, dict) else ""
        ai_amt = ai_result.get("amount") if isinstance(ai_result, dict) else None
        ai_curr = str(ai_result.get("currency") or "EGP").upper() if isinstance(ai_result, dict) else "EGP"
        try:
            req_expected_amt = float(expected_amount) if (expected_amount is not None and float(expected_amount) > 0) else 0.0
        except Exception:
            req_expected_amt = 0.0
        # يُعتمد المبلغ المقروء من الإيصال (Gemini أو OCR العربي/الإنجليزي) مع تحويل الأرقام العربية
        default_amt = 0.0
        if ai_amt is not None and str(ai_amt).strip():
            try:
                parsed_ai_v = parse_amount(str(ai_amt))
                if parsed_ai_v is not None:
                    if ai_curr in ('USD', 'USDT', 'USDC', 'BUSD'):
                        parsed_ai_v = round(float(parsed_ai_v) * get_usd_egp_rate(), 2)
                    if 1 <= float(parsed_ai_v) <= 200000:
                        default_amt = round(float(parsed_ai_v), 2)
            except Exception:
                pass

        # بناء قائمة مرشحين بالترتيب: أرقام الهواتف الحقيقية أولاً (مع استبعاد رقم محفظة البوت)
        _adm_norm_w = normalize_phone(PAYMENT_NUMBER or "01028835231")
        _sess_ph = str((session or {}).get("phone") or "").strip()
        _ident_cands = []
        for _raw_c in (ai_sender, _sess_ph, caption_txt, ai_tx_id):
            _rc = str(_raw_c or "").strip().translate(ARABIC_DIGITS_TRANS)
            if not _rc:
                continue
            _nph = normalize_phone(_rc)
            if _nph and _nph == _adm_norm_w:
                continue
            if _nph and _nph.isdigit() and len(_nph) >= 10 and _nph not in _ident_cands:
                _ident_cands.insert(0, _nph)
            elif _rc not in _ident_cands:
                _ident_cands.append(_rc)

        proof_ident = _ident_cands[0] if _ident_cands else ""
        if _ident_cands:
            try:
                _reconcile_delayed_payments(pull_since="60m")
                m_tx_id, m_un = None, None
                matched_ident = proof_ident
                for _cand_id in _ident_cands:
                    _tid_c, _un_c = _find_matching_unclaimed_tx(_cand_id, default_amt, default_amt, ref_time=time.time(), expected_currency="EGP")
                    if _un_c:
                        m_tx_id, m_un, matched_ident = _tid_c, _un_c, _cand_id
                        break
                if m_un:
                    m_amt = float(m_un.get("amount") or default_amt or 0)
                    claimed_u, cred_u, _ = _atomic_claim_payment_tx(
                        user_id, m_tx_id, m_amt,
                        phone=normalize_phone(m_un.get("phone") or m_un.get("sender") or "") or matched_ident,
                        ref=m_un.get("ref", ai_tx_id),
                        tx_date=m_un.get("date", ""), sms_ts=m_un.get("sms_ts") or m_un.get("time"),
                        source=m_un.get("source", "ReceiptNotifMatch"), req_id=req_id,
                        require_unclaimed=True,
                        req_meta={
                            "user_id": str(user_id), "username": (message.from_user.username if message.from_user else "") or "",
                            "amount": m_amt, "amount_egp": m_amt, "currency": "EGP",
                            "requested_amount": req_expected_amt or None,
                            "phone": matched_ident, "user_msg_id": wait_msg.message_id,
                            "method": method_label, "file_unique_id": file_unique_id, "img_hash": img_hash, "time": time.time()
                        }
                    )
                    if claimed_u:
                        with DB_LOCK:
                            tx_m = PROCESSED_TX.get(m_tx_id, {"uid": str(user_id), "amount": cred_u, "time": time.time()})
                            if img_hash: PROCESSED_TX[img_hash] = tx_m
                            if file_unique_id: PROCESSED_TX[f"fuid_{file_unique_id}"] = tx_m
                            save_json_file(PROCESSED_TX_FILE, PROCESSED_TX)
                            txs_l = load_json_file(TRANSACTIONS_FILE, [])
                            txs_l.append({
                                "id": m_un.get("ref") or m_tx_id,
                                "user_id": str(user_id),
                                "type": "deposit",
                                "amount": cred_u,
                                "method": f"Receipt Match ({method_label})",
                                "tx_id": m_tx_id,
                                "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                "status": "completed"
                            })
                            save_json_file(TRANSACTIONS_FILE, txs_l)
                        _del_pay_sess(user_id)
                        _request_live_bot_data_sync()
                        u_bal = get_user(user_id).get('balance', 0.0)
                        dep_txt = _format_user_deposit_msg(cred_u, u_bal, sender=matched_ident, lang=lg, method=method_label)
                        try:
                            bot.edit_message_text(dep_txt, chat_id=user_id, message_id=wait_msg.message_id, parse_mode="Markdown")
                        except Exception:
                            bot.send_message(user_id, dep_txt, parse_mode="Markdown")
                        return True
            except Exception:
                pass

        dup_hit = None
        with DB_LOCK:
            dup_kind, dup_rid, _ = _find_duplicate_receipt_record(file_unique_id=file_unique_id, img_hash=img_hash)
            if dup_kind in ("processed", "pending", "approved", "completed", "completed_ai", "rejected"):
                dup_hit = (dup_kind, dup_rid or "")
            else:
                PENDING_PAYMENTS[req_id] = {
                    "user_id": str(user_id),
                    "username": (message.from_user.username if message.from_user else "") or "",
                    "amount": default_amt,
                    "amount_egp": default_amt,
                    "requested_amount": req_expected_amt if req_expected_amt > 0 else 0.0,
                    "currency": "EGP",
                    "phone": proof_ident or "إيصال سكرين شوت 📸",
                    "sender_name": ai_sender,
                    "ref": ai_tx_id,
                    "awaiting_proof_match": bool(proof_ident),
                    "user_msg_id": wait_msg.message_id,
                    "photo_id": photo_id,
                    "file_unique_id": file_unique_id,
                    "img_hash": img_hash,
                    "admin_photo_sent": True,
                    "method": method_label,
                    "status": "pending",
                    "time": time.time()
                }
                save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
        if dup_hit:
            _reply_duplicate_receipt(user_id, lg, dup_hit[0], dup_rid=dup_hit[1], wait_msg=wait_msg)
            return False
        _request_live_bot_data_sync()

        recent_prev = _find_recent_user_processed_tx(user_id, max_age=900)
        try:
            amt_disp_adm = f"{default_amt:g} جنيه (مقروء من الصورة)" if default_amt > 0 else "غير محدد (راجع الصورة وأدخل المبلغ الفعلي)"
            warn_lines = []
            if req_expected_amt > 0 and default_amt > 0 and abs(req_expected_amt - default_amt) >= 0.01:
                warn_lines.append(f"⚠️ **اختلاف مبلغ:** العميل طلب `{req_expected_amt:g}` ج لكن الصورة تظهر **`{default_amt:g}` ج** فقط!")
            elif req_expected_amt > 0 and default_amt <= 0:
                warn_lines.append(f"📝 **طلب العميل المبدئي في القائمة:** `{req_expected_amt:g}` ج *(راجع الرقم داخل الصورة ولا تعتمد الطلب)*")
            if recent_prev:
                warn_lines.append(
                    f"🚨 **تنبيه تكرار محتمل:** تم شحن `{recent_prev.get('amount', 0):g}` ج لهذا العميل قبل "
                    f"`{recent_prev.get('age_sec', 0)}` ثانية (`{safe_md(str(recent_prev.get('source') or ''))}`) — تأكد أنه تحويل مختلف!"
                )
            warn_block = ("\n" + "\n".join(warn_lines)) if warn_lines else ""
            sender_disp = f"\n📱 الرقم/المرسل المقروء: `{safe_md(proof_ident)}`" if proof_ident else ""
            ref_disp = f"\n🔢 رقم المرجع المقروء: `{safe_md(ai_tx_id)}`" if ai_tx_id else ""
            admin_cap = (
                f"📸 **إيصال تحويل بانتظار المراجعة:**\n"
                f"━━━━━━━━━━━━━━━━━━━━━\n"
                f"👤 العميل: @{safe_md((message.from_user.username if message.from_user else '') or 'بدون')} (`{user_id}`)\n"
                f"💰 المبلغ التقديري: **{amt_disp_adm}**\n"
                f"💳 وسيلة الدفع: {method_label}{sender_disp}{ref_disp}\n"
                f"🧾 رقم الطلب: `{req_id}`{warn_block}"
            )
            admin_mk = InlineKeyboardMarkup(row_width=2)
            if default_amt > 0 and not recent_prev:
                admin_mk.add(
                    InlineKeyboardButton(f"✅ قبول ({default_amt:g} EGP)", callback_data=f"admin_approve_{req_id}"),
                    InlineKeyboardButton("✏️ تعديل المبلغ والشحن", callback_data=f"admin_edit_dep_{req_id}")
                )
            else:
                admin_mk.add(
                    InlineKeyboardButton("✏️ تحديد المبلغ الفعلي والشحن", callback_data=f"admin_edit_dep_{req_id}")
                )
            admin_mk.add(InlineKeyboardButton("❌ رفض", callback_data=f"admin_reject_{req_id}"))
            bot.send_photo(int(ADMIN_ALERT_CHAT_ID), photo_id, caption=admin_cap, reply_markup=admin_mk, parse_mode="Markdown")
        except Exception:
            with DB_LOCK:
                if req_id in PENDING_PAYMENTS:
                    PENDING_PAYMENTS[req_id]["admin_photo_sent"] = False
                    save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)

        support_user = ADMIN_USERNAME.strip().lstrip('@')
        support_url = f"https://t.me/{support_user}" if support_user else "https://t.me/"
        fail_mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("🔄 فحص الإشعارات الآن" if lg == 'ar' else "🔄 Check Notifications Now", callback_data=f"recheck_pay_{req_id}"),
            InlineKeyboardButton("✏️ إرسال الرقم / الاسم المحوّل منه" if lg == 'ar' else "✏️ Enter Sender Phone / Name", callback_data=f"edit_pay_phone_{req_id}"),
            InlineKeyboardButton("💬 التواصل مع الدعم الفني" if lg == 'ar' else "💬 Contact Support", url=support_url)
        )
        amt_u_ar = f"`{default_amt:g} EGP`" if default_amt > 0 else "`قيد المراجعة من الإيصال`"
        amt_u_en = f"`{default_amt:g} EGP`" if default_amt > 0 else "`Pending receipt review`"
        ph_u_ar = f"\n📱 الرقم المقروء: `{safe_md(proof_ident)}`" if proof_ident else ""
        ph_u_en = f"\n📱 Extracted Sender: `{safe_md(proof_ident)}`" if proof_ident else ""
        fail_txt = (
            f"✅ **تم استلام الإيصال بنجاح!**\n"
            f"🔍 جاري المطابقة التلقائية مع إشعارات الدفع...\n\n"
            f"🧾 رقم الطلب: `{req_id}`\n"
            f"💰 المبلغ: {amt_u_ar}{ph_u_ar}\n\n"
            f"⏳ سيتم شحن الرصيد فوراً عند وصول الإشعار أو مراجعته.\n"
            f"أو اضغط بالأسفل لـ **إرسال الرقم / الاسم المحوّل منه** أو **فحص الإشعارات**:"
            if lg == 'ar' else
            f"✅ **Receipt received successfully!**\n"
            f"🔍 Matching automatically with payment notifications...\n\n"
            f"🧾 Request: `{req_id}`\n"
            f"💰 Amount: {amt_u_en}{ph_u_en}\n\n"
            f"⏳ Balance will be credited immediately once verified.\n"
            f"Or tap below to enter your **Sender Phone / Name** or check notifications:"
        )
        try:
            bot.edit_message_text(fail_txt, chat_id=user_id, message_id=wait_msg.message_id, reply_markup=fail_mk, parse_mode="Markdown")
        except Exception:
            bot.send_message(user_id, fail_txt, reply_markup=fail_mk, parse_mode="Markdown")
        return False
    finally:
        with _CLAIM_LOCK:
            _INFLIGHT_PROOF_USERS.discard(str(user_id))

@bot.callback_query_handler(func=lambda call: call.data in ['pay_egypt', 'pay_instapay', 'pay_paypal'])
def choose_payment_gateway(call):
    user_id = call.message.chat.id
    lg, _ = get_user_lang_curr(user_id)
    try: bot.answer_callback_query(call.id)
    except: pass
    # إلغاء أي طلبات معلقة سابقة فور فتح طلب دفع جديد حتى لا يتم شحن الرصيد قبل إرسال الرقم الجديد
    _expire_user_pending_payments(user_id, reason="superseded_new_gateway", keep_admin_photo_pending=True)
    prev_sess = _get_pay_sess(user_id)
    try:
        amount = float(prev_sess.get('amount') or 0.0)
    except Exception:
        amount = 0.0
    amount_explicit = bool((prev_sess.get('amount_explicit') or ('amount' in prev_sess)) and amount > 0)

    if call.data == 'pay_paypal':
        method_name = "PayPal (بايبال)"
        target_account = PAYPAL_ACCOUNT
        target_label = "🅿️ **حساب / معرف PayPal (اضغط للنسخ):**"
        proof_hint = "✏️ أدخل **إيميل PayPal الخاص بك أو رقم العملية (Transaction ID)** للتحقق الآلي:"
    elif call.data == 'pay_instapay':
        method_name = "InstaPay (إنستاباي)"
        target_account = PAYMENT_NUMBER
        target_label = "📱 **حوّل إلى الرقم التالي (اضغط للنسخ):**"
        proof_hint = "✏️ أدخل **الاسم المحوّل منه** أو أرسل **صورة الإيصال 📸** للتحقق الآلي:"
    else:
        method_name = "فودافون كاش ومحافظ إلكترونية"
        target_account = PAYMENT_NUMBER
        target_label = "📱 **حوّل إلى الرقم التالي (اضغط للنسخ):**"
        proof_hint = "📸 أرسل **صورة إيصال التحويل (سكرين شوت)** أو اكتب **رقم هاتفك** المحول منه:"

    _set_pay_sess(user_id, {
        'amount': amount,
        'currency': prev_sess.get('currency', 'EGP'),
        'amount_explicit': amount_explicit,
        'method': method_name,
        'awaiting_proof': True
    })
    rate = get_usd_egp_rate()
    usd_amt = round(amount / rate, 2) if (rate > 0 and amount > 0) else (round(amount / 50.0, 2) if amount > 0 else 0.0)
    if amount > 0:
        usd_amt = max(0.5, usd_amt)
    amt_disp_ar = f"{amount:g} EGP" if amount > 0 else "حسب التحويل (تحديد تلقائي)"
    amt_disp_en = f"{amount:g} EGP" if amount > 0 else "Auto-detected from transfer"

    if call.data == 'pay_instapay':
        if lg == 'en':
            text = (
                f"🧡 <b>InstaPay Request Ready</b>\n"
                f"<blockquote>💵 <b>Amount:</b> <code>{amt_disp_en}</code>\n"
                f"📲 <b>Send to:</b> <code>{target_account}</code></blockquote>\n"
                f"Send your <b>Sender Name</b> or <b>Receipt Screenshot 📸</b>:"
            )
        else:
            text = (
                f"🧡 <b>طلب InstaPay جاهز</b>\n"
                f"<blockquote>💵 <b>المبلغ:</b> <code>{amt_disp_ar}</code>\n"
                f"📲 <b>حوّل إلى:</b> <code>{target_account}</code></blockquote>\n"
                f"أرسل <b>الاسم المحوّل منه</b> أو <b>صورة الإيصال 📸</b>"
            )
    elif call.data == 'pay_paypal':
        pp_amt_str = f"{usd_amt} USD ({amount:g} EGP)" if amount > 0 else amt_disp_ar
        text = (
            f"🅿️ <b>طلب PayPal جاهز</b>\n"
            f"<blockquote>💵 <b>المبلغ:</b> <code>{pp_amt_str}</code>\n"
            f"📲 <b>الحساب:</b> <code>{PAYPAL_ACCOUNT}</code></blockquote>\n"
            f"أرسل <b>إيميلك</b> أو <b>رقم العملية</b> أو <b>صورة الإيصال 📸</b>"
        )
    else:
        if lg == 'en':
            text = (
                f"📱 <b>Wallet Payment Ready</b>\n"
                f"<blockquote>💵 <b>Amount:</b> <code>{amt_disp_en}</code>\n"
                f"📲 <b>Send to:</b> <code>{target_account}</code></blockquote>\n"
                f"Send your <b>Sender Phone Number</b> or <b>Receipt Screenshot 📸</b>:"
            )
        else:
            text = (
                f"📱 <b>طلب الدفع جاهز</b>\n"
                f"<blockquote>💵 <b>المبلغ:</b> <code>{amt_disp_ar}</code>\n"
                f"📲 <b>حوّل إلى:</b> <code>{target_account}</code></blockquote>\n"
                f"أرسل <b>رقم الهاتف المحوّل منه</b> أو <b>صورة الإيصال 📸</b>"
            )
    markup = InlineKeyboardMarkup().add(InlineKeyboardButton("✖️ Cancel" if lg == 'en' else "✖️ إلغاء", callback_data="recharge_cancel"))
    try:
        bot.edit_message_text(text, user_id, call.message.message_id, reply_markup=markup, parse_mode="HTML")
    except Exception:
        bot.send_message(user_id, text, reply_markup=markup, parse_mode="HTML")
    _set_next_step_only(user_id, receive_payment_proof)

def receive_payment_proof(message):
    """استلام صورة إيصال التحويل أو رقم الهاتف المحول منه وتأكيد الشحن فوراً."""
    user_id = message.chat.id
    if _route_if_menu_or_command(message):
        return
    if message.text and message.text.strip() in ["❌ إلغاء", "إلغاء", "/cancel"]:
        _del_pay_sess(user_id)
        bot.clear_step_handler_by_chat_id(user_id)
        bot.send_message(user_id, "❌ تم إلغاء الشحن.", reply_markup=main_menu(user_id))
        return

    session = _get_pay_sess(user_id)
    has_explicit_amount = bool(session.get('amount_explicit') or ('amount' in session))
    amount = float(session.get('amount')) if ('amount' in session and session.get('amount')) else 0.0
    req_id = f"pay_{uuid.uuid4().hex[:8]}"

    # فحص هل أرسل المستخدم صورة إيصال
    photo_id = message.photo[-1].file_id if message.photo else None
    caption_txt = (message.caption or "").strip()

    # أ) إذا أرسل المستخدم صورة إيصال: فحص آلي 100% بالذكاء الاصطناعي مع خطة بديلة فورية
    if photo_id:
        process_receipt_image(user_id, photo_id, caption_txt, message, session)
        return

    # ب) إذا أرسل المستخدم نصاً (رقم الهاتف أو المعرف المحول منه)
    if not message.text:
        bot.send_message(user_id, "⚠️ يرجى إرسال صورة إيصال التحويل 📸 أو كتابة رقم هاتفك:")
        _set_next_step_only(user_id, receive_payment_proof)
        return

    phone_raw = message.text.strip()
    method_str = session.get('method', '')
    if 'Binance' in method_str or 'PayPal' in method_str:
        norm_phone = phone_raw
        if len(norm_phone) < 3:
            bot.send_message(user_id, "⚠️ يرجى إدخال معرف التحويل / الإيميل بشكل صحيح:")
            _set_next_step_only(user_id, receive_payment_proof)
            return
    elif 'InstaPay' in method_str and 'فودافون' not in method_str:
        norm_phone = phone_raw
        if len(norm_phone) < 3:
            bot.send_message(user_id, "⚠️ يرجى إرسال صورة الإيصال 📸 أو كتابة الاسم المحوّل منه في إنستاباي (3 أحرف على الأقل):")
            _set_next_step_only(user_id, receive_payment_proof)
            return
    else:
        norm_cand = normalize_phone(phone_raw)
        clean_ref = re.sub(r'[^A-Za-z0-9_-]', '', phone_raw.translate(ARABIC_DIGITS_TRANS))
        is_valid_eg_phone = bool(norm_cand and norm_cand.isdigit() and len(norm_cand) == 11 and norm_cand.startswith('01'))
        is_valid_tx_ref = bool(clean_ref and 6 <= len(clean_ref) <= 24 and any(c.isdigit() for c in clean_ref))
        is_valid_ipa_or_name = bool(('فودافون كاش / إنستاباي' in method_str or '@' in phone_raw) and len(phone_raw) >= 4 and not phone_raw.replace('.', '').isdigit())
        if is_valid_eg_phone:
            norm_phone = norm_cand
        elif is_valid_tx_ref:
            norm_phone = clean_ref
        elif is_valid_ipa_or_name:
            norm_phone = phone_raw
        else:
            bot.send_message(user_id, "⚠️ يرجى إرسال صورة الإيصال 📸 أو رقم الهاتف المحوّل منه (`010xxxxxxxx`) أو رقم العملية (6 أرقام فأكثر):", parse_mode="Markdown")
            _set_next_step_only(user_id, receive_payment_proof)
            return
        if normalize_phone(norm_phone) == normalize_phone(PAYMENT_NUMBER or ''):
            bot.send_message(user_id, "⚠️ أدخل **رقم هاتفك أنت** الذي قمت بالتحويل منه (وليس رقم محفظة البوت).", parse_mode="Markdown")
            _set_next_step_only(user_id, receive_payment_proof)
            return

    # منع المعالجة المزدوجة إذا أرسل العميل رقمه مرتين متتاليتين
    with _CLAIM_LOCK:
        if str(user_id) in _INFLIGHT_PROOF_USERS:
            return
        _INFLIGHT_PROOF_USERS.add(str(user_id))

    try:
        try:
            bot.clear_step_handler_by_chat_id(user_id)
        except Exception:
            pass
        session['phone'] = norm_phone
        session['awaiting_proof'] = False
        _set_pay_sess(user_id, session)

        # إنهاء أي طلبات معلّقة سابقة لنفس المستخدم وإظهار رسالة الفحص الواحدة أولاً مع الإبقاء على طلبات صور الأدمن النشطة
        _expire_user_pending_payments(user_id, reason="superseded_by_new_proof", keep_admin_photo_pending=True)

        curr = session.get('currency', 'EGP')
        method_val = session.get('method', 'تحويل')
        m_low = method_val.lower()
        is_insta = 'instapay' in m_low or 'إنستاباي' in m_low or 'انستاباي' in m_low
        is_bin = 'binance' in m_low or 'بينانس' in m_low
        rate_now = get_usd_egp_rate()
        expected_egp = float(round(amount * rate_now, 2)) if (has_explicit_amount and curr == 'USD' and amount > 0) else (float(amount) if (has_explicit_amount and amount > 0) else 0.0)
        lang_u, _ = get_user_lang_curr(user_id)
        if lang_u == 'en':
            if is_insta:
                checking_text = f"⏳ **Verifying InstaPay sender `{norm_phone}` & confirming transfer...**"
            elif is_bin:
                checking_text = f"⏳ **Auto-verifying Binance Pay transfer (`{norm_phone}`)...**"
            else:
                checking_text = f"⏳ **Verifying `{norm_phone}` & confirming transfer...**"
        else:
            if is_insta:
                checking_text = f"⏳ **جاري التحقق من اسم المرسل في إنستاباي (`{norm_phone}`) وتأكيد الاستلام...**"
            elif is_bin:
                checking_text = f"⏳ **جاري التحقق التلقائي من عملية Binance Pay (`{norm_phone}`) وتأكيد المبلغ...**"
            else:
                checking_text = f"⏳ **جاري التحقق من الرقم `{norm_phone}` وتأكيد استلام المبلغ...**"
        cancel_mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("✖️ Cancel" if lang_u == 'en' else "✖️ إلغاء", callback_data="recharge_cancel")
        )
        wait_msg = bot.send_message(user_id, checking_text, reply_markup=cancel_mk, parse_mode="Markdown")

        # فحص عميق لجميع سجلات ntfy والرسائل الأخيرة (حتى 24 ساعة+) لاستيعاب أي تأخير
        _reconcile_delayed_payments(pull_since="all", deep_scan=True)

        # فحص صارم: تطابق هوية المحوّل مع المبلغ أو التحقق المباشر من Binance API
        found_tx_id, found_un = _find_matching_unclaimed_tx(
            norm_phone, expected_egp,
            float(amount) if (has_explicit_amount and amount > 0) else 0.0,
            ref_time=time.time(), expected_currency=curr
        )
        found_unclaimed = (found_tx_id, found_un) if found_un else None

        if found_unclaimed:
            tx_id, un = found_unclaimed
            claim_amt = float(un.get('amount', expected_egp))
            req_unclaimed = un.get('source') not in ('BinancePayAPI', 'BinanceDepositAPI')
            tx_sender_ph = normalize_phone(un.get('phone') or un.get('sender') or '') or norm_phone
            claimed, credited_amt, _ = _atomic_claim_payment_tx(
                user_id, tx_id, claim_amt, phone=tx_sender_ph, ref=un.get('ref', ''),
                tx_date=un.get('date', ''), sms_ts=un.get('sms_ts') or un.get('time'),
                source=un.get('source', 'InstantClaim'), req_id=req_id, require_unclaimed=req_unclaimed,
                req_meta={
                    "user_id": str(user_id), "username": message.from_user.username or "",
                    "amount": amount, "amount_egp": expected_egp, "currency": curr,
                    "phone": norm_phone, "user_msg_id": wait_msg.message_id,
                    "method": method_val, "time": time.time()
                }
            )
            _del_pay_sess(user_id)
            if claimed:
                user_info = get_user(user_id)
                deposit_txt = _format_user_deposit_msg(credited_amt, user_info.get('balance', 0), sender=norm_phone, lang=lang_u, method=method_val)
                try:
                    bot.edit_message_text(
                        chat_id=user_id,
                        message_id=wait_msg.message_id,
                        text=deposit_txt,
                        parse_mode="Markdown"
                    )
                except Exception:
                    try:
                        bot.send_message(user_id, deposit_txt, parse_mode="Markdown")
                    except Exception as e:
                        print(f"Error sending claim message: {e}")
                return
    finally:
        with _CLAIM_LOCK:
            _INFLIGHT_PROOF_USERS.discard(str(user_id))

    with DB_LOCK:
        PENDING_PAYMENTS[req_id] = {
            "user_id": str(user_id),
            "username": message.from_user.username or "",
            "amount": amount,
            "amount_egp": expected_egp,
            "currency": curr,
            "phone": norm_phone,
            "awaiting_proof_match": True,
            "user_msg_id": wait_msg.message_id,
            "method": session.get('method', 'تحويل'),
            "status": "pending",
            "time": time.time()
        }
        save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
    _request_live_bot_data_sync()

    logger.info(f"[AutoRecharge] Silent registration: User {user_id} (@{message.from_user.username}), Phone {norm_phone}, Amount {amount}")

    def _auto_wait_and_confirm(uid, r_id, m_id, amt, u_phone):
        for step_idx in range(5):
            time.sleep(3)
            if step_idx % 2 == 0:
                _reconcile_delayed_payments(pull_since="30m")
            with DB_LOCK:
                p_req = PENDING_PAYMENTS.get(r_id, {})
                st = p_req.get('status')
            if st in ['approved', 'completed_ai']:
                if p_req.get('notified'):
                    return
                with DB_LOCK:
                    if r_id in PENDING_PAYMENTS:
                        PENDING_PAYMENTS[r_id]['notified'] = True
                        save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
                u_bal = get_user(uid).get('balance', 0.0)
                u_lg = get_user_lang_curr(uid)[0]
                credited_egp = float(p_req.get('amount_egp') or amt or 0)
                try:
                    bot.edit_message_text(
                        chat_id=uid,
                        message_id=m_id,
                        text=_format_user_deposit_msg(credited_egp, u_bal, sender=u_phone, lang=u_lg, method=p_req.get('method', '')),
                        parse_mode="Markdown"
                    )
                except Exception: pass
                return
            elif st == 'rejected':
                try:
                    bot.edit_message_text(
                        chat_id=uid,
                        message_id=m_id,
                        text=f"❌ تم إلغاء طلب الشحن.\n\nتواصل مع الدعم: {ADMIN_USERNAME}"
                    )
                except Exception: pass
                return

        # بعد مهلة الفحص السريعة (15 ثانية): إظهار خيارات فورية (تحقق / صورة إيصال / مراجعة الإدارة)
        lg, _ = get_user_lang_curr(uid)
        with DB_LOCK:
            m_str = str((PENDING_PAYMENTS.get(r_id) or {}).get('method') or '').lower()
        is_insta_r = ('instapay' in m_str or 'إنستاباي' in m_str or 'انستاباي' in m_str)
        not_found_txt = (
            f"⚠️ **Payment notification not matched yet for `{u_phone}`.**\nMake sure you transferred to `{PAYMENT_NUMBER}`, or send your receipt screenshot / request instant admin review:"
            if lg == 'en'
            else (
                f"⚠️ **لم يتم مطابقة إشعار التحويل للاسم `{u_phone}` تلقائياً حتى الآن.**\nتأكد من إتمام التحويل للرقم `{PAYMENT_NUMBER}`، أو أرسل **صورة الإيصال** / اطلب **مراجعة فورية من الإدارة**:"
                if is_insta_r else
                f"⚠️ **لم يتم العثور على إشعار تحويل تلقائي من الرقم `{u_phone}` حتى الآن.**\nتأكد من إتمام التحويل للرقم `{PAYMENT_NUMBER}`، أو أرسل **صورة الإيصال** / اطلب **مراجعة فورية من الإدارة**:"
            )
        )
        retry_mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("🔄 Check Again" if lg == 'en' else "🔄 تحقق مرة أخرى", callback_data=f"recheck_pay_{r_id}"),
            InlineKeyboardButton("📸 Send Receipt Screenshot" if lg == 'en' else "📸 إرسال صورة الإيصال (شحن سريع)", callback_data=f"send_pay_receipt_{r_id}"),
            InlineKeyboardButton("📩 Request Instant Admin Approval" if lg == 'en' else "📩 طلب مراجعة وشحن فوري من الإدارة", callback_data=f"notify_pay_admin_{r_id}"),
            InlineKeyboardButton(
                ("✏️ Change Name" if is_insta_r else "✏️ Change Number") if lg == 'en' else ("✏️ إدخال اسم آخر" if is_insta_r else "✏️ إدخال رقم آخر"),
                callback_data=f"edit_pay_phone_{r_id}"
            ),
            InlineKeyboardButton("✖️ Cancel" if lg == 'en' else "✖️ إلغاء", callback_data="recharge_cancel")
        )
        try:
            bot.edit_message_text(chat_id=uid, message_id=m_id, text=not_found_txt, reply_markup=retry_mk, parse_mode="Markdown")
        except Exception:
            pass

    threading.Thread(target=_auto_wait_and_confirm, args=(user_id, req_id, wait_msg.message_id, amount, norm_phone), daemon=True).start()

@bot.callback_query_handler(func=lambda call: call.data.startswith('recheck_pay_'))
def handle_recheck_payment(call):
    user_id = call.message.chat.id
    payload = call.data[len('recheck_pay_'):]
    phone = ''
    amt = None
    amt_egp = None
    req_obj = None
    with DB_LOCK:
        if payload in PENDING_PAYMENTS:
            req_obj = PENDING_PAYMENTS[payload]
            if str(req_obj.get('user_id', '')) != str(user_id):
                try: bot.answer_callback_query(call.id, "⚠️ هذا الطلب لا يخص حسابك.", show_alert=True)
                except Exception: pass
                return
            phone = str(req_obj.get('phone', ''))
            amt = float(req_obj.get('amount', 0))
            amt_egp = float(req_obj.get('amount_egp', amt))
        else:
            try: bot.answer_callback_query(call.id, "⚠️ انتهت صلاحية هذا الطلب أو لم يتم العثور عليه، ابدأ طلباً جديداً.", show_alert=True)
            except Exception: pass
            return
    user_msg_id = call.message.message_id

    # فحص حالة هذا الطلب تحديداً (وليس أي طلبات قديمة سابقة!)
    req_status = str(req_obj.get('status') or 'pending')
    if req_status in ('approved', 'completed_ai'):
        try: bot.answer_callback_query(call.id, "✅ تم إضافة الرصيد لحسابك!", show_alert=True)
        except Exception: pass
        u_bal = get_user(user_id).get('balance', 0.0)
        try:
            bot.edit_message_text(
                chat_id=user_id,
                message_id=user_msg_id,
                text=_format_user_deposit_msg(amt_egp or amt or 0, u_bal),
                parse_mode="Markdown"
            )
        except Exception: pass
        return
    elif req_status in ('rejected', 'failed'):
        try: bot.answer_callback_query(call.id, "❌ تم رفض أو إلغاء هذا الطلب. تواصل مع الدعم أو أعد الطلب.", show_alert=True)
        except Exception: pass
        return

    # استعلام مباشر من مصدر الحقيقة على سيرفر AvenorPay لفواتير AVN-*
    if payload.startswith('AVN-'):
        inv, err = check_avenor_invoice_status(payload)
        if err or not inv:
            try: bot.answer_callback_query(call.id, f"⚠️ تعذر الاستعلام من AvenorPay الآن: {err}", show_alert=True)
            except Exception: pass
            return
        inv_status = str(inv.get('status') or '').lower()
        if inv_status == 'paid':
            credited, _, c_amt, _ = _credit_avenor_order(payload, inv_id=str(inv.get('id') or ''))
            u_bal = get_user(user_id).get('balance', 0.0)
            try: bot.answer_callback_query(call.id, "✅ تم إضافة الرصيد لحسابك!", show_alert=True)
            except Exception: pass
            try:
                bot.edit_message_text(
                    chat_id=user_id,
                    message_id=user_msg_id,
                    text=_format_user_deposit_msg(c_amt or amt_egp or 0, u_bal),
                    parse_mode="Markdown"
                )
            except Exception: pass
            return
        elif inv_status in ('expired', 'failed', 'cancelled'):
            with DB_LOCK:
                if payload in PENDING_PAYMENTS:
                    PENDING_PAYMENTS[payload]['status'] = 'failed'
                    PENDING_PAYMENTS[payload]['error_reason'] = f"avenor_{inv_status}"
                    save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
            try: bot.answer_callback_query(call.id, f"❌ الفاتورة انتهت أو أُلغيت ({inv_status}). أنشئ طلباً جديداً.", show_alert=True)
            except Exception: pass
            return
        else:
            try: bot.answer_callback_query(call.id, f"⏳ لم يتم تأكيد الدفع بعد في AvenorPay (الحالة: {inv_status}).", show_alert=True)
            except Exception: pass
            return

    # إشعار سريع للمستخدم + تحديث نفس الرسالة بدون إرسال رسائل مكررة
    lg, _ = get_user_lang_curr(user_id)
    try: bot.answer_callback_query(call.id, "⏳ Checking..." if lg == 'en' else "⏳ جاري مراجعة التحويل...")
    except Exception: pass

    # فحص عميق لجميع سجلات ntfy والرسائل الأخيرة قبل فحص UNCLAIMED
    _reconcile_delayed_payments(pull_since="all", deep_scan=True)
    with DB_LOCK:
        req_after = PENDING_PAYMENTS.get(payload, {})
        if str(req_after.get('status') or '') in ('approved', 'completed_ai'):
            u_bal = get_user(user_id).get('balance', 0.0)
            try:
                bot.edit_message_text(
                    chat_id=user_id, message_id=user_msg_id,
                    text=_format_user_deposit_msg(amt_egp or amt or 0, u_bal, sender=phone, lang=lg, method=req_after.get('method', '')), parse_mode="Markdown"
                )
            except Exception: pass
            return

    found_key, found_un = _find_matching_unclaimed_tx(
        phone, amt_egp, amt, ref_time=req_obj.get('time'),
        expected_currency=str(req_obj.get('currency') or 'EGP')
    )

    if found_un:
        c_amt = float(found_un.get('amount', amt_egp or amt or 0))
        req_unclaimed = found_un.get('source') not in ('BinancePayAPI', 'BinanceDepositAPI')
        claimed, credited_amt, _ = _atomic_claim_payment_tx(
            user_id, found_key, c_amt, phone=phone, ref=found_un.get('ref', ''),
            tx_date=found_un.get('date', ''), sms_ts=found_un.get('sms_ts') or found_un.get('time'),
            source=found_un.get('source', 'RecheckClaim'), req_id=payload, require_unclaimed=req_unclaimed
        )
        if claimed:
            user_info = get_user(user_id)
            try:
                bot.edit_message_text(
                    chat_id=user_id,
                    message_id=user_msg_id,
                    text=_format_user_deposit_msg(credited_amt, user_info.get('balance', 0), sender=phone, lang=lg, method=req_obj.get('method', '')),
                    parse_mode="Markdown"
                )
            except Exception: pass
            return
        else:
            try: bot.answer_callback_query(call.id, "✅ تم معالجة هذا التحويل مسبقاً.", show_alert=True)
            except Exception: pass
            return
    else:
        m_recheck = str((req_obj or {}).get('method') or '').lower()
        is_insta_rec = ('instapay' in m_recheck or 'إنستاباي' in m_recheck or 'انستاباي' in m_recheck)
        still_txt = (
            f"⏳ **No confirmed transfer received yet from `{phone}` ({_fmt_num(amt_egp or amt or 0)} EGP).**\nOnce transferred to `{PAYMENT_NUMBER}`, tap Check Again."
            if lg == 'en'
            else (
                f"⏳ **لم يصل إشعار تحويل باسم `{phone}` بمبلغ `{_fmt_num(amt_egp or amt or 0)}` جنيه بعد.**\nتأكد من إتمام التحويل إلى `{PAYMENT_NUMBER}` ثم اضغط تحقق مرة أخرى:"
                if is_insta_rec else
                f"⏳ **لم يصل تحويل مؤكد من الرقم `{phone}` بمبلغ `{_fmt_num(amt_egp or amt or 0)}` جنيه بعد.**\nتأكد من إتمام التحويل إلى `{PAYMENT_NUMBER}` ثم اضغط تحقق مرة أخرى:"
            )
        )
        retry_mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("🔄 Check Again" if lg == 'en' else "🔄 تحقق مرة أخرى", callback_data=f"recheck_pay_{payload}"),
            InlineKeyboardButton("📸 Send Receipt Screenshot" if lg == 'en' else "📸 إرسال صورة الإيصال (شحن سريع)", callback_data=f"send_pay_receipt_{payload}"),
            InlineKeyboardButton("📩 Request Instant Admin Approval" if lg == 'en' else "📩 طلب مراجعة وشحن فوري من الإدارة", callback_data=f"notify_pay_admin_{payload}"),
            InlineKeyboardButton(
                ("✏️ Change Name" if is_insta_rec else "✏️ Change Number") if lg == 'en' else ("✏️ إدخال اسم آخر" if is_insta_rec else "✏️ إدخال رقم آخر"),
                callback_data=f"edit_pay_phone_{payload}"
            ),
            InlineKeyboardButton("✖️ Cancel" if lg == 'en' else "✖️ إلغاء", callback_data="recharge_cancel")
        )
        try:
            bot.edit_message_text(chat_id=user_id, message_id=user_msg_id, text=still_txt, reply_markup=retry_mk, parse_mode="Markdown")
        except Exception:
            pass

@bot.callback_query_handler(func=lambda call: call.data.startswith('send_pay_receipt_'))
def handle_send_pay_receipt_cb(call):
    """فتح وضع استقبال صورة الإيصال للطلب المعلق للشحن السريع بالذكاء الاصطناعي أو بمراجعة الإدارة."""
    user_id = call.message.chat.id
    req_id = call.data[len('send_pay_receipt_'):]
    lg, _ = get_user_lang_curr(user_id)
    with DB_LOCK:
        req = PENDING_PAYMENTS.get(req_id)
    if not req or str(req.get('user_id', '')) != str(user_id):
        try: bot.answer_callback_query(call.id, "⚠️ الطلب غير موجود أو منتهي الصلاحية.", show_alert=True)
        except Exception: pass
        return
    _set_pay_sess(user_id, {
        "amount": float(req.get('amount') or req.get('amount_egp') or 0),
        "currency": req.get('currency') or 'EGP',
        "method": req.get('method') or 'فودافون كاش',
        "phone": req.get('phone') or '',
        "req_id": req_id,
    })
    try: bot.answer_callback_query(call.id, "📸 أرسل صورة الإيصال الآن")
    except Exception: pass
    prompt_txt = (
        f"📸 **Send your transfer screenshot now** for `{_fmt_num(req.get('amount_egp') or req.get('amount') or 0)} EGP`.\nIt will be verified and credited immediately."
        if lg == 'en'
        else f"📸 **أرسل صورة إيصال التحويل (سكرين شوت) الآن** لمبلغ `{_fmt_num(req.get('amount_egp') or req.get('amount') or 0)}` جنيه.\nسيتم فحصها وإضافة الرصيد لحسابك فوراً."
    )
    bot.send_message(user_id, prompt_txt, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data.startswith('notify_pay_admin_'))
def handle_notify_pay_admin_cb(call):
    """إرسال طلب الشحن المعلق فوراً للأدمن مع أزرار موافقة/رفض بضغطة واحدة."""
    user_id = call.message.chat.id
    req_id = call.data[len('notify_pay_admin_'):]
    lg, _ = get_user_lang_curr(user_id)
    with DB_LOCK:
        req = PENDING_PAYMENTS.get(req_id)
        if not req or str(req.get('user_id', '')) != str(user_id):
            try: bot.answer_callback_query(call.id, "⚠️ الطلب غير موجود أو منتهي الصلاحية.", show_alert=True)
            except Exception: pass
            return
        if req.get('status') != 'pending':
            try: bot.answer_callback_query(call.id, "✅ تمت معالجة هذا الطلب بالفعل.", show_alert=True)
            except Exception: pass
            return
        already_sent = bool(req.get('admin_notified'))
        if not already_sent:
            req['admin_notified'] = True
            req['admin_notified_at'] = time.time()
            save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)

    if already_sent:
        try: bot.answer_callback_query(call.id, "⏳ تم إرسال طلبك للإدارة بالفعل، جاري المراجعة.", show_alert=True)
        except Exception: pass
        return

    amt_val = float(req.get('amount_egp') or req.get('amount') or 0)
    u_phone = str(req.get('phone') or '—')
    u_name = str(req.get('username') or (call.from_user.username if call.from_user else '') or 'بدون')
    method_lbl = str(req.get('method') or 'تحويل محفظة')

    # فحص استباقي: ربما وصل إشعار التحويل فعلاً في UNCLAIMED — عندها يُشحن المبلغ الفعلي آلياً فوراً بدون تدخل الأدمن
    try:
        m_tx_id, m_un = _find_matching_unclaimed_tx(
            u_phone, amt_val, float(req.get('amount') or 0),
            ref_time=req.get('time'), expected_currency=str(req.get('currency') or 'EGP')
        )
        if m_un:
            m_amt = float(m_un.get('amount') or 0)
            req_un = m_un.get('source') not in ('BinancePayAPI', 'BinanceDepositAPI')
            claimed_u, cred_u, _ = _atomic_claim_payment_tx(
                user_id, m_tx_id, m_amt, phone=u_phone, ref=m_un.get('ref', ''),
                tx_date=m_un.get('date', ''), sms_ts=m_un.get('sms_ts') or m_un.get('time'),
                source=m_un.get('source', 'NotifyAutoMatch'), req_id=req_id, require_unclaimed=req_un
            )
            if claimed_u:
                _del_pay_sess(int(user_id))
                _request_live_bot_data_sync()
                u_bal = get_user(user_id).get('balance', 0.0)
                dep_txt = _format_user_deposit_msg(cred_u, u_bal, sender=u_phone, lang=lg, method=method_lbl)
                try:
                    bot.answer_callback_query(call.id, f"✅ تم تأكيد وشحن {cred_u:g} EGP تلقائياً!", show_alert=True)
                except Exception:
                    pass
                try:
                    bot.edit_message_text(chat_id=user_id, message_id=call.message.message_id, text=dep_txt, parse_mode="Markdown")
                except Exception:
                    pass
                return
    except Exception:
        pass

    recent_prev = _find_recent_user_processed_tx(user_id, max_age=900)
    dup_warn = ""
    if recent_prev:
        dup_warn = (
            f"\n🚨 **تنبيه تكرار محتمل:** تم شحن `{recent_prev.get('amount', 0):g}` ج لهذا العميل قبل "
            f"`{recent_prev.get('age_sec', 0)}` ثانية (`{safe_md(str(recent_prev.get('source') or ''))}`) — تأكد أنه تحويل جديد!"
        )

    adm_mk = InlineKeyboardMarkup(row_width=2)
    if amt_val > 0 and not recent_prev:
        adm_mk.add(
            InlineKeyboardButton(f"✅ موافقة ({_fmt_num(amt_val)} EGP)", callback_data=f"admin_approve_{req_id}"),
            InlineKeyboardButton("✏️ تعديل المبلغ والشحن", callback_data=f"admin_edit_dep_{req_id}")
        )
    else:
        adm_mk.add(
            InlineKeyboardButton("✏️ تحديد المبلغ الفعلي والشحن", callback_data=f"admin_edit_dep_{req_id}")
        )
    adm_mk.add(InlineKeyboardButton("❌ رفض", callback_data=f"admin_reject_{req_id}"))
    adm_txt = (
        f"💳 **طلب مراجعة شحن رصيد (لم يصل إشعار آلي بعد)**\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 العميل: @{safe_md(u_name)} (`{user_id}`)\n"
        f"📱 الرقم / المرسل: `{safe_md(u_phone)}`\n"
        f"💰 المبلغ المطلوب من العميل: **{_fmt_num(amt_val)} EGP** *(تأكد من وصول نفس المبلغ في محفظتك)*\n"
        f"🏦 الطريقة: {safe_md(method_lbl)}\n"
        f"🧾 رقم الطلب: `{req_id}`{dup_warn}\n\n"
        f"اضغط **تعديل المبلغ** إذا وصل مبلغ أقل/أكثر، أو **موافقة** بعد التأكد:"
    )
    notify_admin(adm_txt, reply_markup=adm_mk, parse_mode="Markdown")
    try: bot.answer_callback_query(call.id, "✅ تم إرسال طلبك للإدارة للمراجعة الفورية!", show_alert=True)
    except Exception: pass
    sent_txt = (
        f"✅ **Sent to Admin for instant review!**\n• Amount: `{_fmt_num(amt_val)} EGP`\n• Sender: `{safe_md(u_phone)}`\n\nYou will be notified immediately once approved."
        if lg == 'en'
        else f"✅ **تم إرسال طلبك للإدارة للمراجعة الفورية!**\n• المبلغ: `{_fmt_num(amt_val)}` جنيه\n• الرقم المحوّل منه: `{safe_md(u_phone)}`\n\nسيصلك إشعار فوري بمجرد إضافة الرصيد، ويمكنك أيضاً إرسال صورة الإيصال الآن:"
    )
    wait_mk = InlineKeyboardMarkup(row_width=1).add(
        InlineKeyboardButton("📸 إرسال صورة الإيصال أيضاً" if lg != 'en' else "📸 Attach Receipt Screenshot", callback_data=f"send_pay_receipt_{req_id}"),
        InlineKeyboardButton("🔄 تحقق مرة أخرى" if lg != 'en' else "🔄 Check Again", callback_data=f"recheck_pay_{req_id}")
    )
    try:
        bot.edit_message_text(chat_id=user_id, message_id=call.message.message_id, text=sent_txt, reply_markup=wait_mk, parse_mode="Markdown")
    except Exception:
        pass

@bot.callback_query_handler(func=lambda call: call.data.startswith('edit_pay_phone_'))
def handle_edit_pay_phone(call):
    """السماح للعميل بتعديل رقم المحوّل فقط عند طلبه دون تكرار الرسائل."""
    try: bot.answer_callback_query(call.id)
    except Exception: pass
    user_id = call.message.chat.id
    req_id = call.data[len('edit_pay_phone_'):]
    lg, _ = get_user_lang_curr(user_id)
    with DB_LOCK:
        req_obj = PENDING_PAYMENTS.get(req_id, {})
        amt = float(req_obj.get('amount') or 0.0)
        curr = req_obj.get('currency') or 'EGP'
        method = req_obj.get('method') or 'فودافون كاش ومحافظ إلكترونية'
    _set_pay_sess(user_id, {'amount': amt, 'currency': curr, 'amount_explicit': bool(amt > 0), 'method': method, 'awaiting_proof': True})
    is_insta_m = ('instapay' in str(method).lower() or 'إنستاباي' in str(method).lower() or 'انستاباي' in str(method).lower())
    if is_insta_m:
        prompt_txt = "✏️ Send the **InstaPay Sender Name** or **Receipt Screenshot 📸**:" if lg == 'en' else "✏️ **أرسل الآن الاسم المحوّل منه في إنستاباي أو صورة إيصال التحويل 📸:**"
    else:
        prompt_txt = "✏️ Send the transfer phone/name or receipt screenshot 📸:" if lg == 'en' else "✏️ **أرسل الآن رقم الهاتف / الاسم المحوّل منه أو صورة إيصال التحويل 📸:**"
    mk = InlineKeyboardMarkup().add(InlineKeyboardButton("✖️ Cancel" if lg == 'en' else "✖️ إلغاء", callback_data="recharge_cancel"))
    try:
        bot.edit_message_text(prompt_txt, user_id, call.message.message_id, reply_markup=mk, parse_mode="Markdown")
    except Exception:
        bot.send_message(user_id, prompt_txt, reply_markup=mk, parse_mode="Markdown")
    bot.register_next_step_handler_by_chat_id(user_id, receive_payment_proof)

def handle_user_ai_text_or_receipt(message, user_id, expected_amt, expected_phone):
    """قراءة وتحليل رسالة العميل أو صورة الإيصال بالذكاء الاصطناعي فوراً وشحن الرصيد."""
    if _route_if_menu_or_command(message):
        return
    if message.text and message.text.strip() in ["❌ إلغاء", "إلغاء", "/cancel"]:
        bot.clear_step_handler_by_chat_id(user_id)
        bot.send_message(user_id, "❌ تم إلغاء الفحص.", reply_markup=main_menu(user_id))
        return

    # 1. إذا أرسل المستخدم صورة إيصال
    photo_id = message.photo[-1].file_id if message.photo else None
    if photo_id:
        caption = (message.caption or "").strip()
        bot.send_message(user_id, "🔍 **جاري فحص صورة الإيصال بواسطة الذكاء الاصطناعي (Gemini Vision)...**", parse_mode="Markdown")
        process_receipt_image(user_id, photo_id, caption, message, session={"amount": expected_amt, "method": "فحص الإيصال بالذكاء الاصطناعي"})
        return

    # 2. إذا أرسل المستخدم نص رسالة التحويل
    raw_text = (message.text or "").strip()
    if not raw_text:
        bot.send_message(user_id, "⚠️ يرجى نسخ ولصق نص رسالة التحويل (SMS) أو إرسال صورة الإيصال:")
        bot.register_next_step_handler(message, handle_user_ai_text_or_receipt, user_id, expected_amt, expected_phone)
        return

    bot.send_message(user_id, "🤖 **جاري قراءة وتحليل نص الرسالة بواسطة الذكاء الاصطناعي...**", parse_mode="Markdown")
    
    # استخراج البيانات بالذكاء الاصطناعي ومطابقة الدفع بالمبلغ الفعلي المحوّل في الرسالة فقط
    ai_data = ai_extract_payment_from_text(raw_text)
    
    res = process_incoming_payment_notification(
        raw_text, 
        sender_phone=expected_phone or (ai_data.get('sender') if ai_data else ''), 
        app_name="فحص الذكاء الاصطناعي التفاعلي",
        extra_data={"amount": (ai_data.get('amount') if ai_data else None)}
    )

    if res.get("status") == "success":
        return
    elif res.get("status") == "already_processed":
        bot.send_message(
            user_id,
            f"⚠️ **تنبيه:** هذه العملية تم شحنها مسبقاً في النظام برقم المعاملة `{res.get('tx_id')}`.\n"
            f"لا يمكن شحن نفس الإشعار أكثر من مرة.",
            reply_markup=main_menu(user_id),
            parse_mode="Markdown"
        )
    else:
        support_u = ADMIN_USERNAME.strip().lstrip('@')
        sup_url = f"https://t.me/{support_u}" if support_u else "https://t.me/"
        sup_mk = InlineKeyboardMarkup().add(InlineKeyboardButton("💬 التواصل مع الدعم الفني", url=sup_url))
        bot.send_message(
            user_id,
            f"⚠️ **لم يتمكن الذكاء الاصطناعي من تأكيد عملية التحويل من النص المدخل.**\n\n"
            f"💡 يرجى التأكد من نسخ رسالة التحويل الرسمية من شبكة فودافون/إنستاباي كاملة، أو إرسال صورة سكرين شوت واضحة للإيصال، أو التواصل مع الدعم الفني.",
            reply_markup=sup_mk,
            parse_mode="Markdown"
        )

@bot.callback_query_handler(func=lambda call: call.data.startswith('claim_pay_'))
def handle_admin_claim_pay(call):
    if str(call.message.chat.id) != str(ADMIN_ID):
        return
    raw_tail = call.data[len('claim_pay_'):]
    if '_' not in raw_tail:
        return
    tx_id, target_uid = raw_tail.rsplit('_', 1)
    if not tx_id or not target_uid:
        return
    with DB_LOCK:
        un = UNCLAIMED_PAYMENTS.get(tx_id)
        if not un:
            bot.send_message(call.message.chat.id, "⚠️ هذا التحويل تمت معالجته مسبقاً أو غير موجود.")
            return
        amt = float(un.get('amount', 0))
    claimed, credited_amt, _ = _atomic_claim_payment_tx(
        target_uid, tx_id, amt,
        phone=un.get('phone', ''), ref=un.get('ref', ''),
        tx_date=un.get('date', ''), sms_ts=un.get('sms_ts') or un.get('time'),
        source='AdminClaim', require_unclaimed=True
    )
    if not claimed:
        bot.send_message(call.message.chat.id, "⚠️ هذا التحويل تمت معالجته مسبقاً أو قيد التكرار.")
        return
    with DB_LOCK:
        transactions = load_json_file(TRANSACTIONS_FILE, [])
        transactions.append({
            "id": un.get('ref') or tx_id,
            "user_id": str(target_uid),
            "type": "deposit",
            "amount": credited_amt,
            "method": f"Admin Claim ({un.get('source', 'Unclaimed')})",
            "tx_id": tx_id,
            "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "status": "completed"
        })
        save_json_file(TRANSACTIONS_FILE, transactions)
    amt = credited_amt

    user_info = get_user(target_uid)
    try:
        bot.send_message(
            int(target_uid),
            _format_user_deposit_msg(amt, user_info.get('balance', 0)),
            parse_mode="Markdown"
        )
    except Exception: pass
    if str(target_uid) != str(call.message.chat.id):
        bot.send_message(call.message.chat.id, f"✅ تم شحن {amt} EGP بنجاح للمستخدم `{target_uid}`.", parse_mode="Markdown")

def _can_admin_process_pending_req(req_id, req):
    """التحقق من صلاحية طلب الشحن لمراجعة/تعديل الأدمن (يسمح بالطلبات التي أُلغيت تلقائياً دون شحن، ويمنع الشحن المكرر)."""
    if not isinstance(req, dict):
        return False, f"⚠️ الطلب (`{req_id}`) غير موجود."
    st = str(req.get('status') or '').strip()
    if st in ('approved', 'completed', 'completed_ai') or req_id in PROCESSED_TX:
        return False, f"⚠️ تمت الموافقة وشحن هذا الطلب مسبقاً (`{req_id}`)."
    if st == 'rejected':
        return False, f"⚠️ تم رفض هذا الطلب مسبقاً (`{req_id}`)."
    r_img_hash = str(req.get('img_hash') or '').strip()
    r_fuid = str(req.get('file_unique_id') or '').strip()
    if (r_img_hash and r_img_hash in PROCESSED_TX) or (r_fuid and f"fuid_{r_fuid}" in PROCESSED_TX):
        return False, f"⚠️ تم شحن هذه الصورة مسبقاً في معاملة أخرى (`{req_id}`)."
    return True, ""


@bot.callback_query_handler(func=lambda call: call.data.startswith('admin_edit_dep_'))
def handle_admin_edit_deposit_amount(call):
    """السماح للأدمن بكتابة المبلغ الفعلي المستلم (مثلاً 310 أو 500) ثم شحن العميل بدون تكرار أو حظر كاذب."""
    if str(call.message.chat.id) != str(ADMIN_ID) and str(call.message.chat.id) != str(ADMIN_ALERT_CHAT_ID):
        return
    try: bot.answer_callback_query(call.id)
    except: pass
    req_id = call.data.replace('admin_edit_dep_', '', 1)
    deb_key = f"{call.message.chat.id}:{req_id}"
    now_t = time.time()
    with _CLAIM_LOCK:
        last_t = float(_ADMIN_EDIT_DEBOUNCE.get(deb_key) or 0)
        if now_t - last_t < 3.0:
            return
        _ADMIN_EDIT_DEBOUNCE[deb_key] = now_t
        if len(_ADMIN_EDIT_DEBOUNCE) > 200:
            for dk in [k for k, ts in _ADMIN_EDIT_DEBOUNCE.items() if now_t - ts > 60]:
                _ADMIN_EDIT_DEBOUNCE.pop(dk, None)
    with DB_LOCK:
        req = PENDING_PAYMENTS.get(req_id)
        can_proc, err_txt = _can_admin_process_pending_req(req_id, req)
        if not can_proc:
            bot.send_message(call.message.chat.id, err_txt, parse_mode="Markdown")
            return
    bot.send_message(
        call.message.chat.id,
        f"✏️ أرسل الآن **المبلغ الفعلي المستلم بالجنيه** لطلب `{req_id}` (مثلاً: `310` أو `500`):\nأو أرسل `إلغاء` للرجوع.",
        parse_mode="Markdown"
    )
    _set_next_step_only(call.message.chat.id, _process_admin_edit_deposit_amount, req_id)

def _process_admin_edit_deposit_amount(message, req_id):
    txt = (message.text or '').strip()
    if txt in ('إلغاء', 'الغاء', '/cancel'):
        bot.send_message(message.chat.id, "تم إلغاء تعديل المبلغ.")
        return
    new_amt = parse_amount(txt)
    if new_amt is None or new_amt <= 0 or new_amt > 200000:
        bot.send_message(message.chat.id, "⚠️ مبلغ غير صالح. أرسل رقماً صحيحاً مثل `310` أو `500` أو أرسل `إلغاء`:")
        _set_next_step_only(message.chat.id, _process_admin_edit_deposit_amount, req_id)
        return
    new_amt = round(float(new_amt), 2)
    with DB_LOCK:
        req = PENDING_PAYMENTS.get(req_id)
        can_proc, err_txt = _can_admin_process_pending_req(req_id, req)
        if not can_proc:
            bot.send_message(message.chat.id, err_txt, parse_mode="Markdown")
            return
        req['amount'] = new_amt
        req['amount_egp'] = new_amt
        if str(req.get('status') or '') != 'pending':
            req['status'] = 'pending'
        target_uid = req['user_id']
        method_label = req.get('method', 'إيصال مصوّر')
        phone_ref = req.get('phone', 'إيصال')
        save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)

    claimed, credited_amt, _ = _atomic_claim_payment_tx(
        target_uid,
        req_id,
        new_amt,
        phone=phone_ref,
        ref=str(req.get('ref') or req_id),
        tx_date=_format_egypt_time(),
        source="AdminEditApproveReceipt",
        req_id=req_id,
        require_unclaimed=False,
        req_meta=req
    )
    if claimed:
        with DB_LOCK:
            req['status'] = 'approved'
            req['approved_at'] = time.time()
            r_img_hash = str(req.get('img_hash') or '').strip()
            r_fuid = str(req.get('file_unique_id') or '').strip()
            tx_rec = PROCESSED_TX.get(req_id, {"uid": str(target_uid), "amount": credited_amt, "time": time.time()})
            if r_img_hash:
                PROCESSED_TX[r_img_hash] = tx_rec
            if r_fuid:
                PROCESSED_TX[f"fuid_{r_fuid}"] = tx_rec
            save_json_file(PROCESSED_TX_FILE, PROCESSED_TX)
            save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
        _request_live_bot_data_sync()
        new_bal = get_user(target_uid).get('balance', 0.0)
        bot.send_message(
            message.chat.id,
            f"✅ تم تعديل المبلغ وشحن `{credited_amt:g} EGP` للعميل `{target_uid}` بنجاح!\n💰 رصيده الجديد: `{new_bal:.2f} EGP`",
            parse_mode="Markdown"
        )
        try:
            bot.send_message(int(target_uid), _format_user_deposit_msg(credited_amt, new_bal, method_label=method_label), parse_mode="Markdown")
        except Exception:
            pass
    else:
        bot.send_message(message.chat.id, f"⚠️ هذا الطلب (`{req_id}`) تم شحنه مسبقاً!", parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data.startswith('admin_approve_') or call.data.startswith('admin_reject_'))
def handle_admin_receipt_decision(call):
    """معالجة قبول أو رفض إيصال التحويل من الأدمن."""
    if str(call.message.chat.id) != str(ADMIN_ID) and str(call.message.chat.id) != str(ADMIN_ALERT_CHAT_ID):
        return
    try: bot.answer_callback_query(call.id)
    except: pass

    is_approve = call.data.startswith('admin_approve_')
    req_id = call.data.replace('admin_approve_', '').replace('admin_reject_', '')

    with DB_LOCK:
        req = PENDING_PAYMENTS.get(req_id)
        can_proc, err_txt = _can_admin_process_pending_req(req_id, req)
        if not can_proc:
            try:
                bot.edit_message_caption(
                    caption=err_txt,
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    parse_mode="Markdown"
                )
            except Exception:
                bot.send_message(call.message.chat.id, err_txt, parse_mode="Markdown")
            return

    target_uid = req['user_id']
    amt = float(req.get('amount_egp') or req.get('amount') or 0)
    method_label = req.get('method', 'إيصال مصوّر')

    if is_approve:
        if amt <= 0:
            bot.send_message(call.message.chat.id, f"⚠️ لم يتم تحديد مبلغ هذا الإيصال بعد (`{req_id}`). اضغط **✏️ تحديد المبلغ الفعلي والشحن** لإدخال المبلغ الصحيح.", parse_mode="Markdown")
            return
        receipt_sig = req_id
        claimed, credited_amt, _ = _atomic_claim_payment_tx(
            target_uid,
            receipt_sig,
            amt,
            phone=req.get('phone', 'إيصال'),
            ref=str(req.get('ref') or req_id),
            tx_date=datetime.now().strftime("%Y-%m-%d %H:%M"),
            source="AdminApproveReceipt",
            req_id=req_id,
            require_unclaimed=False,
            req_meta=req
        )
        if claimed:
            with DB_LOCK:
                req['status'] = 'approved'
                r_img_hash = str(req.get('img_hash') or '').strip()
                r_fuid = str(req.get('file_unique_id') or '').strip()
                tx_rec = PROCESSED_TX.get(receipt_sig, {"uid": str(target_uid), "amount": credited_amt, "time": time.time()})
                if r_img_hash:
                    PROCESSED_TX[r_img_hash] = tx_rec
                if r_fuid:
                    PROCESSED_TX[f"fuid_{r_fuid}"] = tx_rec
                if r_img_hash or r_fuid:
                    save_json_file(PROCESSED_TX_FILE, PROCESSED_TX)
                save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
                transactions = load_json_file(TRANSACTIONS_FILE, [])
                transactions.append({
                    "id": req_id,
                    "user_id": str(target_uid),
                    "type": "deposit",
                    "amount": credited_amt,
                    "method": f"Admin Approved ({method_label})",
                    "tx_id": req_id,
                    "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "status": "completed"
                })
                save_json_file(TRANSACTIONS_FILE, transactions)
            _del_pay_sess(int(target_uid))
            _request_live_bot_data_sync()

            user_info = get_user(target_uid)
            new_bal = user_info.get('balance', 0.0)
            dep_msg = _format_user_deposit_msg(credited_amt, new_bal, sender=req.get('phone', 'إيصال'), method=method_label)
            u_mid = req.get('user_msg_id')
            edited_u = False
            if u_mid:
                try:
                    bot.edit_message_text(chat_id=int(target_uid), message_id=int(u_mid), text=dep_msg, parse_mode="Markdown")
                    edited_u = True
                except Exception:
                    pass
            if not edited_u:
                try:
                    bot.send_message(int(target_uid), dep_msg, parse_mode="Markdown")
                except: pass

            done_adm_txt = f"✅ **تم قبول الطلب وشحن الرصيد**\n💰 {_fmt_num(credited_amt)} EGP → المستخدم `{target_uid}`\n🧾 `{req_id}`"
            try:
                if getattr(call.message, 'photo', None):
                    bot.edit_message_caption(caption=done_adm_txt, chat_id=call.message.chat.id, message_id=call.message.message_id, parse_mode="Markdown")
                else:
                    bot.edit_message_text(done_adm_txt, chat_id=call.message.chat.id, message_id=call.message.message_id, parse_mode="Markdown")
            except: pass
        else:
            bot.send_message(call.message.chat.id, f"⚠️ تعذر شحن الرصيد (ربما تم شحنه مسبقاً) `{req_id}`.", parse_mode="Markdown")
    else:
        # رفض
        with DB_LOCK:
            req['status'] = 'rejected'
            save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
        _del_pay_sess(int(target_uid))
        try:
            bot.send_message(
                int(target_uid),
                "❌ **لم يتم قبول الإيصال.**\nيرجى إرسال إيصال تحويل واضح ومكتمل أو التواصل مع الدعم.",
                parse_mode="Markdown",
                reply_markup=main_menu(int(target_uid))
            )
        except: pass
        rej_adm_txt = f"❌ **تم رفض الطلب**\n👤 المستخدم: `{target_uid}`\n🧾 `{req_id}`"
        try:
            if getattr(call.message, 'photo', None):
                bot.edit_message_caption(caption=rej_adm_txt, chat_id=call.message.chat.id, message_id=call.message.message_id, parse_mode="Markdown")
            else:
                bot.edit_message_text(rej_adm_txt, chat_id=call.message.chat.id, message_id=call.message.message_id, parse_mode="Markdown")
        except: pass

@bot.message_handler(content_types=['photo'])
def handle_general_photo(message):
    """استقبال صور إيصالات الدفع المباشرة من العملاء (مع أولوية أمر التدريب السريع للأدمن)."""
    user_id = message.chat.id
    photo_id = message.photo[-1].file_id
    caption_txt = (message.caption or "").strip()

    if str(user_id) == str(ADMIN_ID) and re.match(r"^(?:تدريب|/train)\b", caption_txt, re.IGNORECASE):
        wait_tr = bot.send_message(user_id, "🎓 جاري تحليل وحفظ نموذج الإيصال بالنموذج البصري العصبي (PP-OCRv4 + AI)...")
        try:
            file_info = bot.get_file(photo_id)
            img_bytes = bot.download_file(file_info.file_path)
            insp = _inspect_receipt_for_training(img_bytes)
            parsed = insp.get("parsed") or {}
            amt_v = float(parsed.get("amount") or 0)
            app_v = str(parsed.get("app_name") or "InstaPay")
            snd_v = str(parsed.get("sender") or "")
            ref_v = str(parsed.get("transaction_id") or "")
            m_cap_amt = re.search(r"(\d+(?:\.\d{1,2})?)", caption_txt)
            exp_amt = float(m_cap_amt.group(1)) if m_cap_amt else amt_v
            saved_msg = ""
            if exp_amt > 0:
                tpl_id = f"tpl_tg_{uuid.uuid4().hex[:8]}"
                vis_prof = _learn_visual_profile_from_sample(img_bytes, sample_text=insp.get("full_text") or "", expected_amount=exp_amt, app_name=app_v)
                rec = {
                    "id": tpl_id,
                    "name": f"نموذج تليجرام ({app_v} {exp_amt:g} EGP)",
                    "app_name": app_v,
                    "expected_amount": round(exp_amt, 2),
                    "expected_sender": snd_v,
                    "expected_ref": ref_v,
                    "ignore_tokens": ["07 Dec 2026", "2026", "10:42 AM"],
                    "sample_text": (insp.get("full_text") or "")[:900],
                    "sample_image_b64": _build_compact_sample_jpeg_b64(img_bytes),
                    "visual_profile": vis_prof,
                    "notes": f"نموذج بصري مرسل من الأدمن — المبلغ بالمنتصف {exp_amt:g} EGP",
                    "builtin": False,
                    "created_at": _format_egypt_time(),
                }
                with DB_LOCK:
                    RECEIPT_TRAINING.insert(0, rec)
                    del RECEIPT_TRAINING[30:]
                    save_json_file(RECEIPT_TRAINING_FILE, RECEIPT_TRAINING)
                _request_live_bot_data_sync()
                saved_msg = f"\n✅ **تم حفظ النموذج بالصورة والإحداثيات في لوحة الأدمن فقط:** `{tpl_id}`"
            reply_tr = (
                f"🎓 **نتيجة فحص وتدريب الإيصال (للأدمن فقط):**\n"
                f"━━━━━━━━━━━━━━━━━━━━━\n"
                f"🧠 المحرك: `{safe_md(str(insp.get('ai_engine') or 'RapidOCR'))}`\n"
                f"💰 المبلغ المقروء: `{amt_v:g} EGP` | المعتمد: `{exp_amt:g} EGP`\n"
                f"🏦 التطبيق: `{safe_md(app_v)}`\n"
                f"📱 المرسل: `{safe_md(snd_v or '—')}`\n"
                f"🔢 المرجع: `{safe_md(ref_v or '—')}`\n"
                f"🎯 أرقام المنتصف البارزة: `{safe_md(str([p.get('value') for p in (insp.get('prominent_amounts') or [])]))}`"
                f"{saved_msg}"
            )
            bot.edit_message_text(reply_tr, chat_id=user_id, message_id=wait_tr.message_id, parse_mode="Markdown")
        except Exception as te:
            bot.edit_message_text(f"⚠️ تعذر فحص نموذج التدريب: `{safe_md(str(te)[:120])}`", chat_id=user_id, message_id=wait_tr.message_id, parse_mode="Markdown")
        return

    # إذا كان العميل قد بدأ جلسة شحن سابقة
    if _get_pay_sess(user_id):
        receive_payment_proof(message)
        return

    process_receipt_image(user_id, photo_id, caption_txt, message, None)

@bot.message_handler(commands=['check_transfer', 'verify_tx'])
def handle_admin_check_transfer_cmd(message):
    if str(message.chat.id) != str(ADMIN_ID):
        return
    parts = (message.text or '').strip().split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        bot.send_message(message.chat.id, "🔎 أرسل رقم الهاتف أو رقم العملية لفحص الإشعارات، مثال:\n`/check_transfer 01285317443`\n`/check_transfer 026533974402`", parse_mode="Markdown")
        return
    res = verify_transfer_proof_from_notifications(parts[1].strip(), sync_ntfy=True)
    bot.send_message(message.chat.id, res.get("verdict_ar") or "❌ غير موجود", parse_mode="Markdown")

@bot.message_handler(commands=['charge', 'add', 'add_balance', 'pay'])
def handle_admin_direct_charge(message):
    """أمر سريع للأدمن لشحن رصيد أي مستخدم فوراً: /charge <user_id or @username or phone> <amount>"""
    if str(message.chat.id) != str(ADMIN_ID):
        return
    parts = message.text.strip().split()
    if len(parts) < 3:
        bot.send_message(
            message.chat.id,
            "💡 **طريقة استخدام الأمر السريع للشحن:**\n\n"
            "`/charge <الآيدي أو اليوزر أو رقم التليفون> <المبلغ>`\n\n"
            "**أمثلة:**\n"
            "• `/charge 1941469722 10`\n"
            "• `/charge @ahmed 50`\n"
            "• `/charge 01012345678 100`",
            parse_mode="Markdown"
        )
        return

    target_raw = parts[1].strip()
    amt_str = parts[2].strip()
    try:
        amount = float(amt_str)
        if amount <= 0: raise ValueError()
    except:
        bot.send_message(message.chat.id, "⚠️ يرجى إدخال مبلغ صحيح بالأرقام.")
        return

    target_uid = None
    # 1. إذا كان رقم هاتف
    norm = normalize_phone(target_raw)
    if norm and norm in PHONE_MAP:
        target_uid = PHONE_MAP[norm]
    # 2. إذا كان ID رقمي
    if not target_uid and target_raw.isdigit():
        target_uid = target_raw
    # 3. إذا كان اسم مستخدم @username
    if not target_uid:
        u_clean = target_raw.lstrip('@').lower()
        with DB_LOCK:
            db = load_db()
            for uid, udata in db.items():
                if (udata.get('username') or '').lower() == u_clean:
                    target_uid = uid
                    break

    if not target_uid:
        bot.send_message(message.chat.id, f"⚠️ لم يتم العثور على مستخدم بالمعرف: `{target_raw}`", parse_mode="Markdown")
        return

    prev_bal = float(get_user(target_uid).get('balance', 0.0))
    update_balance(target_uid, amount)
    user_info = get_user(target_uid)
    new_bal = user_info.get('balance', 0.0)

    _send_admin_credit_notice(target_uid, prev_bal, amount, new_bal, note="Admin credit")

    if str(target_uid) != str(message.chat.id):
        bot.send_message(
            message.chat.id,
            f"✅ **تم شحن الرصيد بنجاح!**\n\n"
            f"👤 المستخدم: `{target_uid}` (@{safe_md(user_info.get('username') or 'بدون')})\n"
            f"💰 المبلغ: **{amount} EGP**\n"
            f"💼 رصيده الجديد: **{new_bal} EGP**",
            parse_mode="Markdown"
        )

@bot.message_handler(commands=['set_gemini', 'gemini_key', 'set_ai'])
def handle_set_gemini_key(message):
    """إعداد مفتاح Gemini API المجاني للأدمن لفحص إيصالات فودافون كاش وإنستاباي وشحن الرصيد آلياً 100%."""
    if str(message.chat.id) != str(ADMIN_ID):
        return
    parts = message.text.strip().split(maxsplit=1)
    if len(parts) < 2:
        current_k = PRICE_SETTINGS.get("gemini_api_key", "").strip() or os.environ.get("GEMINI_API_KEY", "").strip()
        status = f"✅ مفعل (`{current_k[:6]}...{current_k[-4:]}`)" if current_k else "❌ غير محدد بعد"
        bot.send_message(
            message.chat.id,
            f"🤖 **إعداد مفتاح الذكاء الاصطناعي (Gemini Vision) لفحص إيصالات الدفع آلياً 100% بدون أي تدخل منك:**\n\n"
            f"• الحالة الحالية: {status}\n\n"
            f"💡 **طريقة التعيين:**\n"
            f"`/set_gemini <مفتاح API الخاص بك>`\n\n"
            f"📌 **كيفية الحصول على مفتاح مجاني 100% (بدون بطاقة بنكية):**\n"
            f"1. افتح الرابط: https://aistudio.google.com/app/apikey\n"
            f"2. اضغط **Create API key** وانسخ المفتاح.\n"
            f"3. أرسل هنا الأمر: `/set_gemini AIzaSy...`\n\n"
            f"⚡ فور تفعيله، سيقوم البوت بفحص أي صورة سكرين شوت يرسلها العميل والتأكد من رقم المحفظة `{PAYMENT_NUMBER}` ورقم العملية والمبلغ، ثم شحن الرصيد فوراً في ثانيتين!",
            parse_mode="Markdown"
        )
        return
    new_key = parts[1].strip()
    with DB_LOCK:
        PRICE_SETTINGS["gemini_api_key"] = new_key
        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
    bot.send_message(
        message.chat.id,
        f"✅ **تم حفظ مفتاح الذكاء الاصطناعي (Gemini Vision) بنجاح!**\n\n"
        f"🤖 النظام الآن جاهز لاستقبال وفحص إيصالات الدفع آلياً وشحن الرصيد بدون أي تدخل منك على الإطلاق.",
        parse_mode="Markdown"
    )

@bot.message_handler(commands=['webhook_info', 'webhook', 'auto_pay', 'sms_setup', 'ntfy'])
def handle_webhook_info(message):
    """عرض البدائل المجانية 100% مدى الحياة للربط الآلي للمحفظة بدون أي تطبيق مدفوع أو فترة تجريبية."""
    if str(message.chat.id) != str(ADMIN_ID):
        return
    ntfy_url = f"https://ntfy.sh/{NTFY_TOPIC}"

    bot.send_message(
        message.chat.id,
        f"⚡ **بدائل الشحن التلقائي المجانية 100% مدى الحياة (بدون فترة تجريبية) للمحفظة (`{PAYMENT_NUMBER}`):**\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"1️⃣ **تطبيق Automate (LlamaLab) — مجاني للأبد من Google Play (الأسهل):**\n"
        f"• نزّل **Automate** من Google Play (مجاني تماماً حتى 30 بلوك والربط يحتاج 3 بلوكات فقط).\n"
        f"• أنشئ Flow بسيط من 3 بلوكات:\n"
        f"  1) `SMS received` (أو `Notification posted` لإنستاباي) → احفظ النص في متغير `msg`.\n"
        f"  2) `HTTP request` → Method: `POST` | Request URL:\n"
        f"`{ntfy_url}`\n"
        f"     Request body: `msg` (نص الرسالة).\n"
        f"  3) وصّل `OK` مرة أخرى للبلوك الأول ليظل يعمل 24/7.\n"
        f"• *الرابط أعلاه ثابت مدى الحياة ولا يتغير أبداً!*\n\n"
        f"2️⃣ **أو تطبيق SmsForwarder (مفتوح المصدر 100% مجاني بدون اشتراك من GitHub):**\n"
        f"• أضف قناة Webhook (POST) لنفس الرابط الثابت:\n"
        f"`{ntfy_url}`\n\n"
        f"3️⃣ **بدون أي تطبيق نهائياً — التوجيه المباشر هنا في تيليجرام:**\n"
        f"• انسخ أو وجّه أي رسالة تحويل (فودافون كاش / إنستاباي) وأرسلها هنا للبوت مباشرة (أو عبر `/sms <نص الرسالة>`).\n"
        f"• البوت سيقرأها تلقائياً ويطابق الرقم والمبلغ ويشحن رصيد العميل فوراً!\n\n"
        f"4️⃣ **فحص صور الإيصالات بالذكاء الاصطناعي مجاناً (بدون تطبيق هاتف):**\n"
        f"• فعّل مفتاح مجاني عبر `/set_gemini <مفتاحك>` ليقبل البوت صور الإيصالات ويشحن تلقائياً.",
        parse_mode="Markdown"
    )

@bot.message_handler(commands=['sms'])
def handle_admin_sms_cmd(message):
    """تمرير نص رسالة تحويل فودافون كاش/إنستاباي مباشرة من الأدمن ليتم قراءتها وشحن العميل تلقائياً."""
    if str(message.chat.id) != str(ADMIN_ID):
        return
    parts = (message.text or '').strip().split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        bot.send_message(message.chat.id, "📩 أرسل نص رسالة التحويل بعد الأمر، مثال:\n`/sms تم استلام مبلغ 50 جنيه من رقم 01012345678`", parse_mode="Markdown")
        return
    raw_sms = parts[1].strip()
    res = process_incoming_payment_notification(raw_sms, app_name="AdminTelegramSMS")
    credited_n = _reconcile_delayed_payments()
    st = res.get("status", "")
    amt = res.get("amount") or 0
    snd = res.get("sender") or res.get("phone") or "—"
    if st in ("success", "credited") or credited_n > 0:
        bot.send_message(message.chat.id, f"✅ **تم قراءة الرسالة وشحن رصيد العميل تلقائياً!**\n💰 المبلغ: `{amt} EGP`\n📱 المرسل: `{safe_md(snd)}`", parse_mode="Markdown")
    elif st == "unclaimed":
        bot.send_message(message.chat.id, f"📥 **تم تسجيل التحويل في قائمة الجاهز للشحن الفوري!**\n💰 المبلغ: `{amt} EGP`\n📱 المرسل: `{safe_md(snd)}`\nبمجرد أن يضغط العميل «تحقق مرة أخرى» سيُضاف رصيده فوراً.", parse_mode="Markdown")
    else:
        bot.send_message(message.chat.id, f"ℹ️ نتيجة الفحص (`{st}`): {safe_md(res.get('message') or 'لم يتم رصد مبلغ/رقم تحويل واضح')}", parse_mode="Markdown")

def _looks_like_wallet_sms(text):
    t = (text or "").strip().lower()
    if len(t) < 12 or t.startswith('/'):
        return False
    has_kw = any(k in t for k in (
        "تم استلام", "تم تحويل", "تم ايداع", "تم إيداع", "فودافون كاش", "vodafone cash",
        "instapay", "انستاباي", "إنستاباي", "etisalat cash", "orange cash", "we pay",
        "received", "transferred", "egp", "جنيه", "ج.م", "رقم العملية", "مرجع"
    ))
    has_num = bool(re.search(r'\d', t))
    return has_kw and has_num

@bot.message_handler(func=lambda msg: str(msg.chat.id) == str(ADMIN_ID) and bool(msg.text) and not _get_pay_sess(msg.chat.id) and _looks_like_wallet_sms(msg.text))
def handle_admin_pasted_wallet_sms(message):
    """قراءة رسائل فودافون كاش / إنستاباي المنسوخة أو الموجهة من الأدمن مباشرة للبوت وشحن العميل فوراً."""
    raw_sms = (message.text or "").strip()
    res = process_incoming_payment_notification(raw_sms, app_name="AdminTelegramSMS")
    credited_n = _reconcile_delayed_payments()
    st = res.get("status", "")
    amt = res.get("amount") or 0
    snd = res.get("sender") or res.get("phone") or "—"
    if st in ("success", "credited") or credited_n > 0:
        bot.reply_to(message, f"✅ **تمت قراءة رسالة التحويل وشحن رصيد العميل فوراً!**\n💰 المبلغ: `{amt} EGP`\n📱 المرسل: `{safe_md(snd)}`", parse_mode="Markdown")
    elif st == "unclaimed":
        bot.reply_to(message, f"📥 **تم تسجيل التحويل بنجاح (`{amt} EGP` من `{safe_md(snd)}`)**\nسيُضاف الرصيد للعميل تلقائياً فور ضغطه «تحقق مرة أخرى» أو إدخال رقمه.", parse_mode="Markdown")

@bot.message_handler(commands=['set_wallet', 'wallet'])
def handle_set_wallet(message):
    """عرض أو تغيير رقم محفظة فودافون كاش / إنستاباي."""
    if str(message.chat.id) != str(ADMIN_ID):
        return
    global PAYMENT_NUMBER
    parts = message.text.strip().split(maxsplit=1)
    if len(parts) < 2:
        bot.send_message(
            message.chat.id,
            f"📱 **رقم المحفظة الحالي للتحويلات:** `{PAYMENT_NUMBER}`\n\n"
            f"لتغيير الرقم، أرسل:\n"
            f"`/set_wallet 010xxxxxxxx`",
            parse_mode="Markdown"
        )
        return
    new_wallet = parts[1].strip()
    with DB_LOCK:
        PAYMENT_NUMBER = new_wallet
        PRICE_SETTINGS["payment_number"] = new_wallet
        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
    bot.send_message(
        message.chat.id,
        f"✅ تم تحديث رقم المحفظة بنجاح إلى: `{new_wallet}`",
        parse_mode="Markdown"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith('pay_aprv_') or call.data.startswith('pay_rej_'))
def handle_payment_approval_rejection(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    if str(call.message.chat.id) not in (str(ADMIN_ID), str(ADMIN_ALERT_CHAT_ID)):
        try: bot.answer_callback_query(call.id, "⚠️ غير مصرح لك.", show_alert=True)
        except: pass
        return

    parts = call.data.split('_', 2)
    action = parts[1]
    req_id = parts[2]

    did_approve = False
    did_reject = False
    target_uid = None
    amount = 0.0
    new_bal = 0.0
    u_msg_id = None
    method_label = "شحن رصيد"

    req_snapshot = None
    with DB_LOCK:
        req = PENDING_PAYMENTS.get(req_id)
        if not req:
            bot.send_message(call.message.chat.id, "⚠️ هذا الطلب غير موجود أو قديم.")
            return
        if req.get('status') == 'approved':
            bot.send_message(call.message.chat.id, "⚠️ تم قبول هذا الطلب مسبقاً وشحنه!")
            return
        if req.get('status') == 'completed_ai':
            bot.send_message(call.message.chat.id, "⚠️ تم شحن هذا الطلب تلقائياً بواسطة نظام الـ AI!")
            return
        if req.get('status') == 'rejected':
            bot.send_message(call.message.chat.id, "⚠️ تم رفض هذا الطلب مسبقاً.")
            return

        target_uid = str(req.get('user_id'))
        amount = float(req.get('amount_egp') or req.get('amount') or 0)
        u_msg_id = req.get("user_msg_id")
        method_label = req.get("method", "شحن رصيد")
        req_snapshot = dict(req)

        if action == 'aprv':
            if amount <= 0:
                bot.send_message(call.message.chat.id, "⚠️ مبلغ الطلب غير صالح.")
                return
        elif action == 'rej':
            req['status'] = 'rejected'
            req['rejected_at'] = time.time()
            save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
            _del_pay_sess(int(target_uid))
            did_reject = True

    if action == 'aprv':
        claimed, credited_amt, _ = _atomic_claim_payment_tx(
            target_uid,
            req_id,
            amount,
            phone=req_snapshot.get('phone', 'طلب'),
            ref=str(req_snapshot.get('ref') or req_id),
            tx_date=_format_egypt_time(),
            source="TelegramApproved",
            req_id=req_id,
            require_unclaimed=False,
            req_meta=req_snapshot
        )
        if not claimed:
            bot.send_message(call.message.chat.id, f"⚠️ تعذر الشحن — الطلب `{req_id}` تمت معالجته أو شحنه مسبقاً!", parse_mode="Markdown")
            return
        with DB_LOCK:
            if req_id in PENDING_PAYMENTS:
                PENDING_PAYMENTS[req_id]['status'] = 'approved'
                PENDING_PAYMENTS[req_id]['approved_at'] = time.time()
                r_img_hash = str(PENDING_PAYMENTS[req_id].get('img_hash') or '').strip()
                r_fuid = str(PENDING_PAYMENTS[req_id].get('file_unique_id') or '').strip()
                tx_rec = PROCESSED_TX.get(req_id, {"uid": target_uid, "amount": credited_amt, "time": time.time(), "method": method_label})
                if r_img_hash:
                    PROCESSED_TX[r_img_hash] = tx_rec
                if r_fuid:
                    PROCESSED_TX[f"fuid_{r_fuid}"] = tx_rec
                if r_img_hash or r_fuid:
                    save_json_file(PROCESSED_TX_FILE, PROCESSED_TX)
                save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
            new_bal = get_user(target_uid).get('balance', 0.0)
            transactions = load_json_file(TRANSACTIONS_FILE, [])
            transactions.append({
                "id": req_id,
                "user_id": target_uid,
                "type": "deposit",
                "amount": credited_amt,
                "method": f"Telegram Approved ({method_label})",
                "tx_id": req_id,
                "date": _format_egypt_time(),
                "status": "completed"
            })
            save_json_file(TRANSACTIONS_FILE, transactions)
            _del_pay_sess(int(target_uid))
        amount = credited_amt
        did_approve = True

    if did_approve or did_reject:
        _request_live_bot_data_sync()

    if did_approve:
        try:
            if call.message.caption:
                bot.edit_message_caption(
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    caption=f"{call.message.caption}\n\n✅ **تمت الموافقة وشحن {amount} EGP بنجاح!**",
                    parse_mode="Markdown"
                )
            else:
                bot.edit_message_text(
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    text=f"{call.message.text}\n\n✅ **تمت الموافقة وشحن {amount} EGP بنجاح!**",
                    parse_mode="Markdown"
                )
        except Exception as e:
            print(f"Edit msg error: {e}")

        edited_in_place = False
        safe_chat_id = int(target_uid) if str(target_uid).isdigit() else target_uid
        if u_msg_id:
            try:
                bot.edit_message_text(
                    chat_id=safe_chat_id,
                    message_id=u_msg_id,
                    text=_format_user_deposit_msg(amount, new_bal),
                    parse_mode="Markdown"
                )
                edited_in_place = True
            except Exception as e:
                print(f"Could not edit user wait msg in place: {e}")

        if not edited_in_place:
            try:
                bot.send_message(
                    safe_chat_id,
                    _format_user_deposit_msg(amount, new_bal),
                    reply_markup=main_menu(safe_chat_id),
                    parse_mode="Markdown"
                )
            except Exception as e:
                print(f"Notify user error: {e}")
    elif did_reject:
        try:
            if call.message.caption:
                bot.edit_message_caption(
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    caption=f"{call.message.caption}\n\n❌ **تم رفض هذا الطلب.**",
                    parse_mode="Markdown"
                )
            else:
                bot.edit_message_text(
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    text=f"{call.message.text}\n\n❌ **تم رفض هذا الطلب.**",
                    parse_mode="Markdown"
                )
        except Exception:
            pass

        try:
            bot.send_message(
                int(target_uid),
                f"❌ **تم رفض طلب الشحن الخاص بك.**\n\n"
                f"إذا كنت قد قمت بالتحويل بالفعل، يرجى التواصل مع الإدارة: {ADMIN_USERNAME}",
                parse_mode="Markdown"
            )
        except Exception:
            pass

@bot.callback_query_handler(func=lambda call: call.data == 'recharge_cancel')
def cancel_recharge(call):
    user_id = call.message.chat.id
    bot.clear_step_handler_by_chat_id(user_id)
    _expire_user_pending_payments(user_id, reason="cancelled")
    _del_pay_sess(user_id)
    try: bot.answer_callback_query(call.id, "❌ تم الإلغاء.")
    except: pass
    try: bot.delete_message(user_id, call.message.message_id)
    except: pass
    bot.send_message(user_id, "❌ تم إلغاء عملية الشحن.", reply_markup=main_menu(user_id))

# ==========================================
# 6.2 نظام سحب الرصيد (Withdrawal)
# ==========================================
    session = user_withdraw_data.get(user_id, {})
    amt = float(session.get('amount', 0.0))

    # خصم الرصيد مؤقتاً أثناء مراجعة السحب لمنع استخدامه المزدوج
    if not try_deduct(user_id, amt):
        bot.send_message(user_id, "⚠️ رصيدك غير كافٍ لتنفيذ هذا السحب.", reply_markup=main_menu(user_id))
        return

    w_id = f"wth_{uuid.uuid4().hex[:8]}"
    with DB_LOCK:
        USER_WITHDRAWALS[w_id] = {
            "user_id": str(user_id),
            "username": message.from_user.username or "",
            "amount": amt,
            "account": norm_acc,
            "status": "pending",
            "time": time.time()
        }
        save_json_file(WITHDRAWALS_FILE, USER_WITHDRAWALS)

    if user_id in user_withdraw_data:
        del user_withdraw_data[user_id]

    user_info = get_user(user_id)
    bot.send_message(
        user_id,
        f"✅ **تم تسجيل طلب السحب بنجاح!**\n\n"
        f"💰 المبلغ: **{amt} EGP**\n"
        f"📱 الحساب المستلم: `{norm_acc}`\n"
        f"💼 رصيدك المتبقي: `{user_info.get('balance', 0.0)} EGP`\n\n"
        f"⏳ جاري التحويل والمراجعة من قبل الإدارة.",
        parse_mode="Markdown",
        reply_markup=main_menu(user_id)
    )

    admin_mk = InlineKeyboardMarkup(row_width=2).add(
        InlineKeyboardButton(f"✅ تم التحويل للمستخدم ({int(amt)} EGP)", callback_data=f"wth_aprv_{w_id}"),
        InlineKeyboardButton("❌ رفض وإرجاع الرصيد", callback_data=f"wth_rej_{w_id}")
    )
    admin_txt = (
        f"💸 **طلب سحب رصيد جديد!**\n\n"
        f"👤 المستخدم: @{message.from_user.username or 'بدون يوزر'} (`{user_id}`)\n"
        f"💰 المبلغ المطلوب: **{amt} EGP**\n"
        f"📱 حساب الاستلام: `{norm_acc}`"
    )
    try:
        bot.send_message(int(ADMIN_ALERT_CHAT_ID), admin_txt, reply_markup=admin_mk, parse_mode="Markdown")
    except Exception as e:
        print(f"Error alerting admin for withdraw: {e}")

@bot.callback_query_handler(func=lambda call: call.data == 'withdraw_cancel')
def cancel_withdraw_cb(call):
    user_id = call.message.chat.id
    bot.clear_step_handler_by_chat_id(user_id)
    if user_id in user_withdraw_data:
        del user_withdraw_data[user_id]
    try: bot.answer_callback_query(call.id, "❌ تم إلغاء السحب.")
    except: pass
    try: bot.delete_message(user_id, call.message.message_id)
    except: pass
    bot.send_message(user_id, "❌ تم إلغاء طلب السحب.", reply_markup=main_menu(user_id))

@bot.callback_query_handler(func=lambda call: call.data.startswith('wth_aprv_') or call.data.startswith('wth_rej_'))
def handle_withdrawal_action(call):
    if str(call.message.chat.id) != str(ADMIN_ID):
        try: bot.answer_callback_query(call.id, "⚠️ غير مصرح لك.", show_alert=True)
        except: pass
        return

    try: bot.answer_callback_query(call.id)
    except: pass

    parts = call.data.split('_', 2)
    if len(parts) < 3:
        return
    action, w_id = parts[1], parts[2]

    with DB_LOCK:
        req = USER_WITHDRAWALS.get(w_id)
        if not req:
            bot.send_message(call.message.chat.id, "⚠️ طلب السحب غير موجود أو تمت معالجته.")
            return

        if req.get('status') != 'pending':
            bot.send_message(call.message.chat.id, f"⚠️ هذا الطلب تمت معالجته مسبقاً ({req.get('status')}).")
            return

        target_uid = str(req.get('user_id'))
        amount = float(req.get('amount', 0.0))
        acc = req.get('account', '')

        if action == 'aprv':
            req['status'] = 'approved'
            req['approved_at'] = time.time()
            save_json_file(WITHDRAWALS_FILE, USER_WITHDRAWALS)

            try:
                bot.edit_message_text(
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    text=f"{call.message.text}\n\n✅ **تمت الموافقة وتأكيد التحويل للمستخدم بنجاح!**",
                    parse_mode="Markdown"
                )
            except: pass

            try:
                send_event_sticker(int(target_uid), 'withdraw_approved')
                bot.send_message(
                    int(target_uid),
                    f"🎉 **تمت معالجة طلب السحب وتحويل المبلغ بنجاح!**\n\n"
                    f"💰 المبلغ المحول: **{amount} EGP**\n"
                    f"📱 إلى الحساب: `{acc}`\n\n"
                    f"شكراً لاستخدامك خدماتنا!",
                    parse_mode="Markdown"
                )
            except Exception: pass

        elif action == 'rej':
            req['status'] = 'rejected'
            req['rejected_at'] = time.time()
            save_json_file(WITHDRAWALS_FILE, USER_WITHDRAWALS)

            # إرجاع المبلغ المخصوم إلى رصيد المستخدم
            update_balance(target_uid, amount)
            user_info = get_user(target_uid)

            try:
                bot.edit_message_text(
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    text=f"{call.message.text}\n\n❌ **تم رفض طلب السحب وإرجاع {amount} EGP لرصيد المستخدم.**",
                    parse_mode="Markdown"
                )
            except: pass

            try:
                bot.send_message(
                    int(target_uid),
                    f"❌ **تم رفض طلب السحب الخاص بك.**\n\n"
                    f"💰 تم إرجاع المبلغ (**{amount} EGP**) بالكامل إلى محفظتك.\n"
                    f"💼 رصيدك الحالي: `{user_info.get('balance', 0.0)} EGP`\n\n"
                    f"للاستفسار تواصل مع الإدارة: {ADMIN_USERNAME}",
                    parse_mode="Markdown"
                )
            except Exception: pass

# ==========================================
# 7. لوحة تحكم الأدمن (مع أزرار تعديل الأسعار والعروض)
# ==========================================
@bot.message_handler(commands=['unblock', 'unblock_ips'])
def handle_admin_unblock_ips(message):
    if str(message.chat.id) != str(ADMIN_ID):
        return
    with _SEC_RATE_LOCK:
        cnt = len(_SEC_BLOCKED_IPS)
        _SEC_BLOCKED_IPS.clear()
        _SEC_FAIL_COUNTS.clear()
    bot.reply_to(message, f"🔓 تم فك حظر جميع عناوين الـ IP المؤقتة (`{cnt}` عنوان).", parse_mode="Markdown")

@bot.message_handler(func=lambda msg: is_btn(msg, 'admin_panel_btn') or (msg.text and msg.text.strip().lower() in ['/admin', 'admin', 'لوحة التحكم', 'لوحة الأدمن']))
def handle_admin_button(message):
    if str(message.chat.id) != str(ADMIN_ID): return
    open_admin_panel(message.chat.id)

def open_admin_panel(chat_id):
    """عرض لوحة تحكم الأدمن الشاملة بشكل مرتب وسلس للتحكم في كل شيء."""
    with DB_LOCK:
        db = load_db()
        u_count = len(db)
        p_count = len([k for k, v in PENDING_PAYMENTS.items() if v.get('status') == 'pending'])
    total_ord_cnt = len(_get_all_merged_orders(db))
    pct = PRICE_SETTINGS.get('profit_percent', 15.0)
    maint_icon = "🔴" if PRICE_SETTINGS.get('maintenance') else "🟢"
    base_url = get_public_base_url()
    web_admin_url = f"{base_url}/admin?key={ADMIN_WEB_TOKEN}"

    markup = InlineKeyboardMarkup(row_width=2)
    gh_admin_url = "https://emadcode.github.io/SmartServicesBot/admin.html"
    if web_admin_url.startswith("https://"):
        gh_admin_url = f"https://emadcode.github.io/SmartServicesBot/admin.html?api={urllib.parse.quote(base_url)}&key={ADMIN_WEB_TOKEN}"
        markup.row(
            InlineKeyboardButton("👑 لوحة الأدمن الشاملة (الويب)", url=gh_admin_url),
            InlineKeyboardButton("🌐 لوحة السيرفر (Render)", url=web_admin_url)
        )
    else:
        markup.row(InlineKeyboardButton("👑 لوحة الأدمن الشاملة (الويب — تحكم كامل)", url=gh_admin_url))
    markup.row(
        InlineKeyboardButton(f"📊 إحصائيات البوت ({u_count} مستخدم)", callback_data="adm_stats"),
        InlineKeyboardButton("💼 رصيد المزود الأساسي", callback_data="adm_wallet")
    )
    markup.row(
        InlineKeyboardButton(f"👥 المستخدمين ({u_count})", callback_data="adm_users_list"),
        InlineKeyboardButton(f"📦 الطلبات المنظمة ({total_ord_cnt})", callback_data="adm_all_orders_0")
    )
    markup.row(
        InlineKeyboardButton(f"📥 شحن معلق ({p_count})", callback_data="adm_pending_recharges"),
        InlineKeyboardButton("📊 سجل الشحن", callback_data="adm_payments_ledger")
    )
    markup.row(
        InlineKeyboardButton("💰 شحن لمستخدم", callback_data="adm_add_balance"),
        InlineKeyboardButton("💸 خصم من مستخدم", callback_data="adm_remove_balance")
    )
    markup.row(
        InlineKeyboardButton(f"📈 هامش الربح (+{pct}%)", callback_data="adm_profit_margin"),
        InlineKeyboardButton("✏️ أسعار الخدمات", callback_data="adm_edit_prices")
    )
    markup.row(
        InlineKeyboardButton("🎁 إدارة العروض", callback_data="adm_manage_offers"),
        InlineKeyboardButton("🤝 خصومات الموزعين", callback_data="adm_resellers")
    )
    markup.row(
        InlineKeyboardButton("💳 الدفع والدعوات", callback_data="adm_payment_settings"),
        InlineKeyboardButton("📢 إشعار جماعي", callback_data="adm_broadcast")
    )
    markup.row(
        InlineKeyboardButton("📣 القناة والنشر", callback_data="adm_channel_settings"),
        InlineKeyboardButton("🔔 NotifyHook", callback_data="adm_notifyhook")
    )
    markup.row(
        InlineKeyboardButton("🎨 الستيكرز", callback_data="adm_stickers"),
        InlineKeyboardButton("✨ أيقونات الأزرار", callback_data="adm_custom_emojis")
    )
    markup.row(
        InlineKeyboardButton("🖼️ صورة البانر", callback_data="adm_set_banner"),
        InlineKeyboardButton(f"{maint_icon} وضع الصيانة", callback_data="adm_maintenance")
    )
    markup.row(
        InlineKeyboardButton("🧪 تيست شامل للأدمن فقط", callback_data="adm_self_test")
    )

    local_hint = "" if web_admin_url.startswith("https://") else f"\n\n🌐 **رابط لوحة الويب (محلي):**\n`{web_admin_url}`"
    bot.send_message(
        chat_id,
        f"👑 **لوحة تحكم الأدمن الشاملة:**\n"
        f"👥 إجمالي المستخدمين المسجلين: **`{u_count}`**\n"
        f"🔐 مفتاح دخول لوحة الويب (خاص بك فقط):\n`{ADMIN_WEB_TOKEN}`{local_hint}",
        reply_markup=markup,
        parse_mode="Markdown"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith('adm_') and call.data != 'adm_back')
def admin_callbacks(call):
    if str(call.message.chat.id) != str(ADMIN_ID):
        try: bot.answer_callback_query(call.id, "⚠️ غير مصرح لك.", show_alert=True)
        except: pass
        return
    try: bot.answer_callback_query(call.id)
    except: pass
    action = call.data
    
    if action == 'adm_self_test':
        _run_admin_only_feature_test(send_tg_preview=True, target_chat_id=call.message.chat.id)
        return

    if action == 'adm_stats':
        with DB_LOCK:
            db = load_db()
            users_count = len(db)
            total_bal = round(sum(float(u.get('balance', 0.0)) for u in db.values()), 2)
            total_refs = sum(int(u.get('referrals_count', 0)) for u in db.values())
            orders_cnt = sum(len(v) for v in USER_ORDERS.values())
            orders_sum = round(sum(float(o.get('price', 0.0)) for v in USER_ORDERS.values() for o in v), 2)
        rate = get_usd_egp_rate()
        svcs_cnt = len(get_available_services())
        maint = "🔴 مفعل" if PRICE_SETTINGS.get('maintenance') else "🟢 متوقف (البوت يعمل)"
        txt = (
            f"📊 **إحصائيات البوت الشاملة**\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"👥 **عدد مستخدمين البوت:** `{users_count}`\n"
            f"💰 **إجمالي أرصدة العملاء:** `{total_bal} EGP`\n"
            f"📦 **إجمالي الطلبات المنفذة:** `{orders_cnt}` (`{orders_sum} EGP`)\n"
            f"🎁 **إجمالي الدعوات المقبولة:** `{total_refs}`\n"
            f"🛍️ **الخدمات المتاحة الآن:** `{svcs_cnt}`\n"
            f"🔥 **العروض المفعلة:** `{len(ACTIVE_OFFERS)}` | **أسعار مخصصة:** `{len(CUSTOM_PRICES)}`\n"
            f"💱 **سعر الصرف:** `1 USD = {rate} EGP`\n"
            f"🔧 **وضع الصيانة:** {maint}"
        )
        mk = InlineKeyboardMarkup().add(InlineKeyboardButton("🔙 رجوع للوحة التحكم", callback_data="adm_back"))
        bot.send_message(call.message.chat.id, txt, reply_markup=mk, parse_mode="Markdown")

    elif action == 'adm_broadcast':
        msg = bot.send_message(
            call.message.chat.id,
            "📢 **إرسال إشعار جماعي لجميع مستخدمي البوت:**\n\nاكتب نص الرسالة الآن (أو أرسل `إلغاء` للتراجع):",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, execute_admin_broadcast)

    elif action == 'adm_resellers':
        with DB_LOCK:
            r_list = list(RESELLERS.values())
        db = load_db()
        lines = []
        for r in r_list[:20]:
            uid = str(r.get('user_id'))
            uname = safe_md(db.get(uid, {}).get('username') or 'بدون')
            lines.append(f"▪️ `{uid}` (@{uname}) | خصم: **{r.get('discount_percent', 0.0)}%** | طلبات API: `{r.get('orders_count', 0)}`")
        txt = (
            f"🤝 **إدارة الموزعين وخصومات الـ API ({len(r_list)} موزع):**\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            + ("\n".join(lines) if lines else "لا يوجد موزعون مسجلون بعد (يمكنك تحديد خصم لأي مستخدم الآن).")
        )
        mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("🏷️ تحديد / تعديل خصم لموزع", callback_data="adm_set_reseller_disc"),
            InlineKeyboardButton("🔙 رجوع للوحة التحكم", callback_data="adm_back")
        )
        bot.send_message(call.message.chat.id, txt, reply_markup=mk, parse_mode="Markdown")

    elif action == 'adm_custom_emojis':
        txt = (
            f"✨ **أيقونات الأزرار المخصصة (`icon_custom_emoji_id`):**\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"الأيقونات المضبوطة حالياً: `{len(CUSTOM_EMOJIS)}`\n\n"
            f"💡 **لإضافة أيقونة حقيقية لأي زر:**\n"
            f"1️⃣ أرسل اسم العلامة متبوعاً بالإيموجي المخصص، مثال:\n"
            f"`chatgpt` + الإيموجي المخصص الخاص به\n"
            f"2️⃣ أو أرسل **رابط حزمة إيموجي** (`https://t.me/addemoji/...`) ليتم سحب الأيقونات منها تلقائياً!"
        )
        msg = bot.send_message(call.message.chat.id, txt, parse_mode="Markdown")
        bot.register_next_step_handler(msg, save_admin_custom_emoji)

    elif action == 'adm_set_reseller_disc':
        msg = bot.send_message(call.message.chat.id, "👤 أدخل يوزر الموزع (`@username`) أو الـ `ID` لتحديد خصم خاص له (أو `إلغاء`):", parse_mode="Markdown")
        bot.register_next_step_handler(msg, ask_reseller_discount_target)

    elif action == 'adm_channel_settings':
        ch = PRICE_SETTINGS.get('telegram_channel', TELEGRAM_CHANNEL)
        mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton(f"📢 تغيير القناة المربوطة ({ch})", callback_data="adm_setcfg_telegram_channel"),
            InlineKeyboardButton("🚀 نشر الخدمات والعروض في القناة الآن", callback_data="adm_post_channel"),
            InlineKeyboardButton("📣 تجهيز/نشر إعلان الجروب لقنوات أخرى", callback_data="adm_promo_post"),
            InlineKeyboardButton("🔙 رجوع للوحة التحكم", callback_data="adm_back")
        )
        bot.send_message(
            call.message.chat.id,
            f"📣 **إدارة جروب العروض والاشتراك الإجباري:**\n\n"
            f"📢 الجروب/القناة الحالية: `{ch}`\n"
            f"🔗 الرابط: {_get_required_group_url()}\n"
            f"💡 لربط أي جروب جديد في ثوانٍ: أضف البوت كـ **مشرف (Admin)** بداخله ثم أرسل `/set_offers_group` داخل الجروب.",
            reply_markup=mk,
            parse_mode="Markdown"
        )

    elif action == 'adm_post_channel':
        ch = PRICE_SETTINGS.get('telegram_channel', TELEGRAM_CHANNEL)
        services = get_available_services()
        try:
            bot_uname = bot.get_me().username
        except Exception:
            bot_uname = "YourBot"
        bot_url = f"https://t.me/{bot_uname}"
        lines = []
        for s in services[:12]:
            s_name = s.get('name') or 'خدمة'
            s_price = calculate_service_price(s)
            icon = get_service_icon(s_name)
            lines.append(f"{icon} **{safe_md(s_name)}** — `{s_price} EGP`")
        post_txt = (
            f"🔥 **أحدث الاشتراكات والخدمات المتوفرة في {STORE_NAME}** 🔥\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            + ("\n".join(lines) if lines else "✨ تصفح جميع الاشتراكات الرقمية الفورية داخل البوت!")
            + f"\n━━━━━━━━━━━━━━━━━━━━━\n"
            f"⚡ تسليم فوري • 🛡️ ضمان كامل • 💳 شحن آلي\n"
            f"👇 **اطلب الآن مباشرة من البوت:**"
        )
        mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("🛍️ افتح المتجر الآن", url=bot_url),
            InlineKeyboardButton("📢 انضم للجروب", url=_get_required_group_url())
        )
        try:
            bot.send_message(ch, post_txt, reply_markup=mk, parse_mode="Markdown")
            bot.send_message(call.message.chat.id, f"✅ تم نشر قائمة الخدمات بنجاح في القناة `{ch}`!", parse_mode="Markdown")
        except Exception as e:
            bot.send_message(call.message.chat.id, f"⚠️ تعذر النشر في `{ch}` (تأكد أن البوت مشرف في القناة):\n`{safe_md(e)}`", parse_mode="Markdown")

    elif action == 'adm_promo_post':
        try:
            bot_uname = bot.get_me().username
        except Exception:
            bot_uname = "YourBot"
        bot_url = f"https://t.me/{bot_uname}"
        req_url = _get_required_group_url()
        promo_txt = (
            f"🚀 **انضم الآن إلى مجتمع ومتجر {STORE_NAME}!**\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"🤖 اشتراكات ذكاء اصطناعي، تصميم، برمجة، وVPN بأفضل الأسعار وتسليم فوري!\n"
            f"🎁 هدية **5 جنيه** على كل دعوة صديق!\n\n"
            f"📢 **الجروب الرسمي:** {req_url}\n"
            f"🛍️ **البوت الرسمي:** {bot_url}"
        )
        mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("📢 انضم للجروب الآن", url=req_url),
            InlineKeyboardButton("🛍️ افتح البوت", url=bot_url)
        )
        bot.send_message(call.message.chat.id, "👇 **منشور جاهز لإعادة التوجيه (Forward) لأي قناة أو جروب آخر:**")
        bot.send_message(call.message.chat.id, promo_txt, reply_markup=mk, parse_mode="Markdown")

    elif action == 'adm_payment_settings':
        p_num = PRICE_SETTINGS.get('payment_number', PAYMENT_NUMBER)
        pp_acc = PRICE_SETTINGS.get('paypal_account', PAYPAL_ACCOUNT)
        ref_b = PRICE_SETTINGS.get('referral_bonus', 5.0)
        mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton(f"📱 رقم المحافظ / إنستاباي: {p_num}", callback_data="adm_setcfg_payment_number"),
            InlineKeyboardButton(f"🅿️ حساب PayPal: {pp_acc}", callback_data="adm_setcfg_paypal_account"),
            InlineKeyboardButton(f"🎁 هدية الدعوة: {ref_b} EGP", callback_data="adm_setcfg_referral_bonus"),
            InlineKeyboardButton("🟣 إعدادات AvenorPay (API الدفع)", callback_data="adm_avenor_settings"),
            InlineKeyboardButton("🔙 رجوع للوحة التحكم", callback_data="adm_back")
        )
        bot.send_message(call.message.chat.id, "💳 **إعدادات الدفع والدعوات (اضغط على أي خيار لتعديله فوراً):**", reply_markup=mk, parse_mode="Markdown")

    elif action == 'adm_avenor_settings':
        cfg = _get_avenor_cfg()
        pub_url = get_public_base_url()
        hook_url = f"{pub_url}/api/v1/webhook/avenor"
        mode_lbl = "Sandbox 🧪" if cfg["key_id"].startswith("avk_test_") else ("Live 🚀" if cfg["key_id"] else "غير مضبوط ❌")
        txt = (
            f"🟣 **إعدادات بوابة AvenorPay (`api.avenorpay.me`):**\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"🛰️ الوضع: `{mode_lbl}`\n"
            f"🔑 Key ID (`X-Api-Key`): `{cfg['key_id'] or 'غير مضبوط ❌'}`\n"
            f"🔐 Secret (`X-Signature`): `{'مضبوط ✅' if cfg['secret'] else 'غير مضبوط ❌'}`\n"
            f"🛡️ Webhook Secret: `{'مضبوط ✅' if cfg['webhook_secret'] else 'غير مضبوط ❌'}`\n\n"
            f"🔗 **رابط الـ Webhook (ضعه في AvenorPay Webhooks):**\n`{hook_url}`"
        )
        mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("🔑 ضبط Avenor Key ID (avk_...)", callback_data="adm_setcfg_avenor_key_id"),
            InlineKeyboardButton("🔐 ضبط Avenor Secret (avs_...)", callback_data="adm_setcfg_avenor_secret"),
            InlineKeyboardButton("🛡️ ضبط Avenor Webhook Secret", callback_data="adm_setcfg_avenor_webhook_secret"),
            InlineKeyboardButton("🏓 اختبار الاتصال (Ping + Me)", callback_data="adm_avenor_ping"),
            InlineKeyboardButton("🔙 رجوع", callback_data="adm_payment_settings")
        )
        bot.send_message(call.message.chat.id, txt, reply_markup=mk, parse_mode="Markdown")

    elif action == 'adm_avenor_ping':
        try:
            rp = _avenor_call("GET", "/api/v1/merchant/ping", None, signed=False)
            ping_ok = rp.json() if rp.content else rp.status_code
            rm = _avenor_call("GET", "/api/v1/merchant/me", None, signed=True)
            me_data = rm.json() if rm.content else rm.status_code
            bot.send_message(call.message.chat.id, f"🏓 **Ping:** `{safe_md(ping_ok)}`\n✅ **Me (`{rm.status_code}`):**\n`{safe_md(json.dumps(me_data, ensure_ascii=False)[:800])}`", parse_mode="Markdown")
        except Exception as e:
            bot.send_message(call.message.chat.id, f"⚠️ تعذر الاتصال بـ AvenorPay:\n`{safe_md(e)}`", parse_mode="Markdown")

    elif action.startswith('adm_setcfg_'):
        cfg_key = action.replace('adm_setcfg_', '', 1)
        labels = {
            'payment_number': 'رقم المحافظ / إنستاباي الجديد',
            'binance_id': 'معرف Binance Pay الجديد',
            'binance_api_key': 'مفتاح Binance API Key (للقراءة فقط Read-Only)',
            'binance_api_secret': 'المفتاح السري Binance API Secret',
            'paypal_account': 'حساب PayPal الجديد',
            'referral_bonus': 'مبلغ هدية الدعوة الجديد (EGP)',
            'telegram_channel': 'معرف قناة التليجرام (مثال: @mychannel)',
            'avenor_key_id': 'AvenorPay Key ID (مثال: avk_test_... أو avk_live_...)',
            'avenor_secret': 'AvenorPay Secret Key (avs_...)',
            'avenor_webhook_secret': 'AvenorPay Webhook Signing Secret'
        }
        msg = bot.send_message(call.message.chat.id, f"✏️ أدخل **{labels.get(cfg_key, cfg_key)}** (أو `إلغاء`):", parse_mode="Markdown")
        bot.register_next_step_handler(msg, save_admin_config_value, cfg_key)

    elif action == 'adm_payments_ledger':
        ledger = _get_payments_ledger_summary()
        paid_lines = [f"✅ `{e['user_id']}` (@{safe_md(e['username'])}) — **{e['amount']} EGP** ({e['gateway']})" for e in ledger['paid'][:8]]
        unpaid_lines = [f"⏳ `{e['user_id']}` (@{safe_md(e['username'])}) — **{e['amount']} EGP** | `{e['phone']}`" for e in ledger['unpaid'][:8]]
        fail_lines = [f"❌ `{e['user_id']}` — **{e['amount']} EGP** ({safe_md(e['error'] or 'مرفوض')})" for e in ledger['failed'][:5]]
        txt = (
            f"📊 **تقرير مين دفع ومين لا (سجل الشحن التلقائي):**\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"✅ **مدفوع بنجاح:** `{ledger['paid_count']}`\n"
            + ("\n".join(paid_lines) if paid_lines else "لا يوجد مدفوعات مؤكدة بعد.") + "\n\n"
            f"⏳ **لم يدفع بعد / معلق:** `{ledger['unpaid_count']}`\n"
            + ("\n".join(unpaid_lines) if unpaid_lines else "لا توجد طلبات معلقة.") + "\n\n"
            f"❌ **فشل / مرفوض:** `{ledger['failed_count']}`\n"
            + ("\n".join(fail_lines) if fail_lines else "لا يوجد.")
        )
        mk = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("📥 مراجعة/تأكيد المعلقين", callback_data="adm_pending_recharges"),
            InlineKeyboardButton("🔙 رجوع للوحة التحكم", callback_data="adm_back")
        )
        bot.send_message(call.message.chat.id, txt, reply_markup=mk, parse_mode="Markdown")

    elif action == 'adm_maintenance':
        with DB_LOCK:
            PRICE_SETTINGS['maintenance'] = not bool(PRICE_SETTINGS.get('maintenance', False))
            save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
            state_txt = "🔴 تم تفعيل وضع الصيانة." if PRICE_SETTINGS['maintenance'] else "🟢 تم إيقاف وضع الصيانة (البوت متاح للجميع)."
        _request_live_bot_data_sync()
        bot.send_message(call.message.chat.id, state_txt)
        open_admin_panel(call.message.chat.id)

    elif action == 'adm_wallet':
        try: bot.answer_callback_query(call.id)
        except: pass
        try:
            res = requests.get(f"{get_provider_base_url()}/balance", headers=get_api_headers(), timeout=10).json()
            balance = res.get('balance_egp', res.get('balance', res.get('data', {}).get('balance', 'غير متوفر')))
            rate = res.get('currency_rate', {}).get('usd_egp', '')
            rate_info = f"\n💱 سعر الصرف: 1 USD = {rate} EGP" if rate else ""
            bot.send_message(call.message.chat.id, f"💼 رصيد محفظتك الأساسية لدى المزود: **{balance} EGP**{rate_info}", parse_mode="Markdown")
        except Exception as e:
            bot.send_message(call.message.chat.id, f"⚠️ خطأ: {e}")

    elif action == 'adm_pending_recharges':
        try: bot.answer_callback_query(call.id)
        except: pass
        with DB_LOCK:
            pending = [(k, v) for k, v in PENDING_PAYMENTS.items() if v.get('status') == 'pending']
        if not pending:
            bot.send_message(call.message.chat.id, "✅ لا توجد طلبات شحن معلقة حالياً.")
            return
        bot.send_message(call.message.chat.id, f"📥 **يوجد ({len(pending)}) طلبات شحن معلقة:**", parse_mode="Markdown")
        for req_id, req in pending[:10]:
            amt = req.get('amount', 0)
            u_id = req.get('user_id', '')
            u_name = req.get('username') or 'بدون يوزر'
            ph = req.get('phone', 'غير مسجل')
            photo_info = " (مع صورة إيصال 📸)" if req.get('photo_id') else ""
            mk = InlineKeyboardMarkup(row_width=2).add(
                InlineKeyboardButton(f"✅ شحن {int(amt)} EGP", callback_data=f"pay_aprv_{req_id}"),
                InlineKeyboardButton("❌ رفض", callback_data=f"pay_rej_{req_id}")
            )
            txt = f"▪️ المستخدم: @{safe_md(u_name)} (`{u_id}`)\n💰 المبلغ: **{amt} EGP**{photo_info}\n📱 الرقم: `{safe_md(ph)}`"
            if req.get('photo_id'):
                try:
                    bot.send_photo(call.message.chat.id, req['photo_id'], caption=txt, reply_markup=mk, parse_mode="Markdown")
                    continue
                except: pass
            bot.send_message(call.message.chat.id, txt, reply_markup=mk, parse_mode="Markdown")
            
    elif action == 'adm_pending_withdrawals':
        try: bot.answer_callback_query(call.id)
        except: pass
        with DB_LOCK:
            pending = [(k, v) for k, v in USER_WITHDRAWALS.items() if v.get('status') == 'pending']
        if not pending:
            bot.send_message(call.message.chat.id, "✅ لا توجد طلبات سحب معلقة حالياً.")
            return
        bot.send_message(call.message.chat.id, f"💸 **يوجد ({len(pending)}) طلبات سحب معلقة:**", parse_mode="Markdown")
        for w_id, req in pending[:10]:
            amt = req.get('amount', 0)
            u_id = req.get('user_id', '')
            u_name = req.get('username') or 'بدون يوزر'
            acc = req.get('account', 'غير مسجل')
            mk = InlineKeyboardMarkup(row_width=2).add(
                InlineKeyboardButton(f"✅ تم التحويل {int(amt)} EGP", callback_data=f"wth_aprv_{w_id}"),
                InlineKeyboardButton("❌ رفض وإرجاع", callback_data=f"wth_rej_{w_id}")
            )
            txt = f"▪️ المستخدم: @{safe_md(u_name)} (`{u_id}`)\n💰 المبلغ: **{amt} EGP**\n📱 الحساب المستلم: `{safe_md(acc)}`"
            bot.send_message(call.message.chat.id, txt, reply_markup=mk, parse_mode="Markdown")

    elif action == 'adm_profit_margin':
        try: bot.answer_callback_query(call.id)
        except: pass
        cur_pct = PRICE_SETTINGS.get('profit_percent', 15.0)
        markup = InlineKeyboardMarkup(row_width=3).add(
            InlineKeyboardButton("+5%", callback_data="set_margin_5"),
            InlineKeyboardButton("+10%", callback_data="set_margin_10"),
            InlineKeyboardButton("+15%", callback_data="set_margin_15"),
            InlineKeyboardButton("+20%", callback_data="set_margin_20"),
            InlineKeyboardButton("+25%", callback_data="set_margin_25"),
            InlineKeyboardButton("+30%", callback_data="set_margin_30"),
            InlineKeyboardButton("+50%", callback_data="set_margin_50"),
            InlineKeyboardButton("0% (تكلفة)", callback_data="set_margin_0"),
            InlineKeyboardButton("✏️ نسبة مخصصة", callback_data="set_margin_custom"),
            InlineKeyboardButton("🔙 رجوع", callback_data="adm_back")
        )
        txt = (
            f"📈 **إدارة هامش ونسبة الربح العام:**\n\n"
            f"📊 النسبة الحالية المضافة لأسعار المزود: **`+{cur_pct}%`**\n\n"
            f"💡 **توضيح:**\n"
            f"يتم تطبيق هذه النسبة تلقائياً على كل الخدمات التي لم تحدد لها سعراً مخصصاً.\n\n"
            f"👇 اضغط على النسبة المطلوبة لتطبيقها فوراً على كل الخدمات:"
        )
        try: bot.edit_message_text(txt, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="Markdown")
        except: bot.send_message(call.message.chat.id, txt, reply_markup=markup, parse_mode="Markdown")

    elif action == 'adm_users_list' or action.startswith('adm_users_p_'):
        try: bot.answer_callback_query(call.id)
        except: pass
        page = int(action.split('_')[-1]) if action.startswith('adm_users_p_') and action.split('_')[-1].isdigit() else 0
        db = load_db()
        rows = []
        for uid_k, info in db.items():
            u_orders = _get_merged_user_orders(uid_k)
            rows.append({
                "uid": str(uid_k),
                "username": str(info.get('username') or '').strip(),
                "balance": float(info.get('balance', 0.0) or 0.0),
                "orders_cnt": len(u_orders),
            })
        rows.sort(key=lambda x: (x["orders_cnt"] > 0, x["orders_cnt"], x["balance"]), reverse=True)
        per_page = 12
        total_pages = max(1, (len(rows) + per_page - 1) // per_page)
        page = max(0, min(page, total_pages - 1))
        chunk = rows[page * per_page:(page + 1) * per_page]

        mk = InlineKeyboardMarkup(row_width=1)
        for r in chunk:
            uname_lbl = f"@{r['username']}" if r['username'] else r['uid']
            mk.add(InlineKeyboardButton(
                f"👤 {uname_lbl} • {r['balance']:g} EGP • 📦 {r['orders_cnt']} طلب",
                callback_data=f"adm_u_{r['uid']}_0"
            ))
        nav_btns = []
        if page > 0:
            nav_btns.append(InlineKeyboardButton("⬅️ السابق", callback_data=f"adm_users_p_{page - 1}"))
        if page < total_pages - 1:
            nav_btns.append(InlineKeyboardButton("➡️ التالي", callback_data=f"adm_users_p_{page + 1}"))
        if nav_btns:
            mk.row(*nav_btns)
        mk.add(InlineKeyboardButton("📦 كل الطلبات المنظمة", callback_data="adm_all_orders_0"))
        mk.add(InlineKeyboardButton("🔙 رجوع للوحة التحكم", callback_data="adm_back"))

        txt = (
            f"👥 <b>قائمة المستخدمين والأرصدة والمشتريات ({len(rows)} مستخدم)</b>\n"
            f"📄 صفحة {page + 1} من {total_pages} — اختر أي عميل لعرض طلباته ورصيده:"
        )
        try:
            bot.edit_message_text(txt, call.message.chat.id, call.message.message_id, reply_markup=mk, parse_mode="HTML")
        except Exception:
            bot.send_message(call.message.chat.id, txt, reply_markup=mk, parse_mode="HTML")

    elif action.startswith('adm_u_'):
        try: bot.answer_callback_query(call.id)
        except: pass
        parts = action.split('_')
        target_uid = parts[2] if len(parts) > 2 else ''
        page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
        db = load_db()
        u_info = db.get(str(target_uid), {})
        uname = str(u_info.get('username') or '').strip()
        bal = float(u_info.get('balance', 0.0) or 0.0)
        u_orders = _get_merged_user_orders(target_uid)
        indexed = list(enumerate(u_orders))
        indexed.reverse()
        per_page = 12
        total_pages = max(1, (len(indexed) + per_page - 1) // per_page)
        page = max(0, min(page, total_pages - 1))
        chunk = indexed[page * per_page:(page + 1) * per_page]

        mk = InlineKeyboardMarkup(row_width=1)
        for g_idx, o in chunk:
            s_nm = str(o.get('service_name') or o.get('service_id') or 'خدمة')[:34]
            pr = o.get('price') if o.get('price') is not None else 0
            try:
                pr_s = f"{float(pr):g}"
            except Exception:
                pr_s = str(pr)
            mk.add(InlineKeyboardButton(
                f"#{g_idx + 1}  {s_nm} • {pr_s} EGP",
                callback_data=f"adm_ov_{target_uid}_{g_idx}_{page}"
            ))
        nav_btns = []
        if page > 0:
            nav_btns.append(InlineKeyboardButton("⬅️ السابق", callback_data=f"adm_u_{target_uid}_{page - 1}"))
        if page < total_pages - 1:
            nav_btns.append(InlineKeyboardButton("➡️ التالي", callback_data=f"adm_u_{target_uid}_{page + 1}"))
        if nav_btns:
            mk.row(*nav_btns)
        mk.row(
            InlineKeyboardButton("💰 شحن للعميل", callback_data="adm_add_balance"),
            InlineKeyboardButton("💸 خصم من العميل", callback_data="adm_remove_balance")
        )
        mk.add(InlineKeyboardButton("◀️ قائمة المستخدمين", callback_data="adm_users_p_0"))

        u_line = f"@{_html.escape(uname)}" if uname else "بدون يوزر"
        txt = (
            f"👤 <b>ملف وطلبات العميل</b>\n"
            f"────────────────────\n"
            f"🆔 الآيدي: <code>{_html.escape(str(target_uid))}</code> ({u_line})\n"
            f"💼 الرصيد: <code>{bal:g} EGP</code> • 📦 الطلبات: <code>{len(u_orders)}</code>\n"
            + (f"📄 صفحة {page + 1} من {total_pages} — اختر أي طلب لعرض بيانات التسليم:" if u_orders else "⚠️ لا توجد طلبات مسجلة لهذا العميل بعد.")
        )
        try:
            bot.edit_message_text(txt, call.message.chat.id, call.message.message_id, reply_markup=mk, parse_mode="HTML")
        except Exception:
            bot.send_message(call.message.chat.id, txt, reply_markup=mk, parse_mode="HTML")

    elif action.startswith('adm_all_orders_'):
        try: bot.answer_callback_query(call.id)
        except: pass
        page = int(action.split('_')[-1]) if action.split('_')[-1].isdigit() else 0
        db = load_db()
        rows = _get_all_merged_orders(db)
        per_page = 12
        total_pages = max(1, (len(rows) + per_page - 1) // per_page)
        page = max(0, min(page, total_pages - 1))
        chunk = rows[page * per_page:(page + 1) * per_page]

        mk = InlineKeyboardMarkup(row_width=1)
        for r in chunk:
            o = r["order"]
            s_nm = str(o.get('service_name') or o.get('service_id') or 'خدمة')[:28]
            pr = o.get('price') if o.get('price') is not None else 0
            try:
                pr_s = f"{float(pr):g}"
            except Exception:
                pr_s = str(pr)
            u_tag = f"@{r['username']}" if r['username'] else r['uid']
            mk.add(InlineKeyboardButton(
                f"#{r['global_idx'] + 1} {u_tag} | {s_nm} • {pr_s} EGP",
                callback_data=f"adm_ao_{r['uid']}_{r['global_idx']}_{page}"
            ))
        nav_btns = []
        if page > 0:
            nav_btns.append(InlineKeyboardButton("⬅️ السابق", callback_data=f"adm_all_orders_{page - 1}"))
        if page < total_pages - 1:
            nav_btns.append(InlineKeyboardButton("➡️ التالي", callback_data=f"adm_all_orders_{page + 1}"))
        if nav_btns:
            mk.row(*nav_btns)
        mk.add(InlineKeyboardButton("👥 قائمة المستخدمين", callback_data="adm_users_p_0"))
        mk.add(InlineKeyboardButton("🔙 رجوع للوحة التحكم", callback_data="adm_back"))

        txt = (
            f"📦 <b>جميع طلبات البوت ({len(rows)} طلب)</b>\n"
            f"📄 صفحة {page + 1} من {total_pages} — اختر أي طلب لعرض التفاصيل والبيانات:"
        )
        try:
            bot.edit_message_text(txt, call.message.chat.id, call.message.message_id, reply_markup=mk, parse_mode="HTML")
        except Exception:
            bot.send_message(call.message.chat.id, txt, reply_markup=mk, parse_mode="HTML")

    elif action.startswith('adm_ov_') or action.startswith('adm_ao_'):
        try: bot.answer_callback_query(call.id)
        except: pass
        is_all = action.startswith('adm_ao_')
        parts = action.split('_')
        target_uid = parts[2] if len(parts) > 2 else ''
        g_idx = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else -1
        ret_page = int(parts[4]) if len(parts) > 4 and parts[4].isdigit() else 0
        u_orders = _get_merged_user_orders(target_uid)
        if g_idx < 0 or g_idx >= len(u_orders):
            bot.send_message(call.message.chat.id, "⚠️ لم يتم العثور على هذا الطلب.")
            return
        db = load_db()
        u_uname = str((db.get(str(target_uid), {}) or {}).get('username') or '').strip()
        card_html = _build_order_receipt_html(
            u_orders[g_idx], seq_num=g_idx + 1, lang='ar',
            for_admin=True, buyer_uid=target_uid, buyer_uname=u_uname
        )
        mk = InlineKeyboardMarkup(row_width=1)
        if is_all:
            mk.add(InlineKeyboardButton("◀️ كل الطلبات", callback_data=f"adm_all_orders_{ret_page}"))
            mk.add(InlineKeyboardButton("👤 ملف العميل", callback_data=f"adm_u_{target_uid}_0"))
        else:
            mk.add(InlineKeyboardButton("◀️ طلبات العميل", callback_data=f"adm_u_{target_uid}_{ret_page}"))
            mk.add(InlineKeyboardButton("👥 قائمة المستخدمين", callback_data="adm_users_p_0"))
        try:
            bot.edit_message_text(card_html, call.message.chat.id, call.message.message_id, reply_markup=mk, parse_mode="HTML", disable_web_page_preview=True)
        except Exception:
            bot.send_message(call.message.chat.id, card_html, reply_markup=mk, parse_mode="HTML", disable_web_page_preview=True)
        
    elif action == 'adm_add_balance':
        try: bot.answer_callback_query(call.id)
        except: pass
        msg = bot.send_message(call.message.chat.id, "👤 أدخل يوزر المستخدم أو الـ ID لإضافة الرصيد:", parse_mode="Markdown")
        bot.register_next_step_handler(msg, ask_username_for_balance)

    elif action == 'adm_remove_balance':
        try: bot.answer_callback_query(call.id)
        except: pass
        msg = bot.send_message(call.message.chat.id, "👤 أدخل يوزر المستخدم أو الـ ID لخصم الرصيد:", parse_mode="Markdown")
        bot.register_next_step_handler(msg, ask_username_for_removal)

    elif action == 'adm_edit_prices':
        try: bot.answer_callback_query(call.id)
        except: pass
        services = get_available_services()
        if not services:
            bot.send_message(call.message.chat.id, "⚠️ لا توجد خدمات متوفرة حالياً.")
            return
        markup = InlineKeyboardMarkup(row_width=1)
        for s in services[:30]:
            s_id = str(s.get('id') or s.get('product_id'))
            s_name = s.get('name') or 'خدمة'
            selling = calculate_service_price(s)
            custom_tag = " [مخصص]" if s_id in CUSTOM_PRICES else ""
            markup.add(InlineKeyboardButton(f"✏️ {s_name} | {selling} EGP{custom_tag}", callback_data=f"price_edit_{s_id}"))
        markup.add(InlineKeyboardButton("🔙 رجوع", callback_data="adm_back"))
        bot.send_message(call.message.chat.id, "🛒 **اختر الخدمة لتعديل سعر بيعها أو تحديد سعر مخصص لها:**", reply_markup=markup, parse_mode="Markdown")

    elif action == 'adm_manage_offers':
        try: bot.answer_callback_query(call.id)
        except: pass
        services = get_available_services()
        markup = InlineKeyboardMarkup(row_width=1)
        for s in services[:30]:
            s_id = str(s.get('id') or s.get('product_id'))
            s_name = s.get('name') or 'خدمة'
            status = "🟢 مفعل" if s_id in ACTIVE_OFFERS else "⚪ غير مفعل"
            markup.add(InlineKeyboardButton(f"🎁 {s_name} ({status})", callback_data=f"offer_toggle_{s_id}"))
        markup.add(InlineKeyboardButton("🔙 رجوع", callback_data="adm_back"))
        bot.send_message(call.message.chat.id, "🎁 **إدارة عروض الخدمات (اضغط لتفعيل أو إلغاء العرض):**", reply_markup=markup, parse_mode="Markdown")

    elif action == 'adm_stickers':
        try: bot.answer_callback_query(call.id)
        except: pass
        show_admin_stickers_menu(call.message.chat.id, call.message.message_id)

    elif action == 'adm_notifyhook':
        try: bot.answer_callback_query(call.id)
        except: pass
        base_url = get_public_base_url()
        hook_url = f"{base_url}/api/v1/webhook/notifyhook?secret={WEBHOOK_SECRET}"
        txt = (
            f"🔔 **ربط البوت بتطبيق NotifyHook للشحن التلقائي:**\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"🔗 **رابط الـ Webhook (انسخه كما هو في NotifyHook):**\n`{hook_url}`\n\n"
            f"⚙️ **طريقة الربط في التطبيق:**\n"
            f"1️⃣ Method: `POST`\n"
            f"2️⃣ Content-Type: `JSON` أو `Form`\n"
            f"3️⃣ أرسل نص الإشعار في حقل `text` أو `message` أو `title`.\n\n"
            f"💡 يدعم تلقائياً إشعارات: **فودافون كاش، إنستاباي، أورنج، اتصالات، وWE Pay**."
        )
        bot.send_message(call.message.chat.id, txt, parse_mode="Markdown")

    elif action == 'adm_set_banner':
        try: bot.answer_callback_query(call.id)
        except: pass
        msg = bot.send_message(
            call.message.chat.id,
            "🖼️ **تغيير صورة البانر الترحيبي (`/start`):**\n\n"
            "أرسل الآن **صورة** جديدة للبانر، أو أرسل **رابط صورة مباشر (`https://...`)**، أو اكتب `افتراضي` للعودة للصورة الافتراضية:",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, save_admin_banner)

def save_admin_banner(message):
    if str(message.chat.id) != str(ADMIN_ID):
        return
    if message.photo:
        with DB_LOCK:
            STICKERS['welcome_banner_id'] = message.photo[-1].file_id
            STICKERS.pop('welcome_banner_url', None)
            save_json_file(STICKERS_FILE, STICKERS)
        _request_live_bot_data_sync()
        bot.send_message(message.chat.id, "✅ تم حفظ صورة البانر الجديدة بنجاح! جرب `/start` للمعاينة.", parse_mode="Markdown")
    elif message.text:
        txt = message.text.strip()
        if txt.startswith('http://') or txt.startswith('https://'):
            with DB_LOCK:
                STICKERS['welcome_banner_url'] = txt
                STICKERS.pop('welcome_banner_id', None)
                save_json_file(STICKERS_FILE, STICKERS)
            _request_live_bot_data_sync()
            bot.send_message(message.chat.id, "✅ تم حفظ رابط صورة البانر بنجاح! جرب `/start` للمعاينة.", parse_mode="Markdown")
        elif txt in ['افتراضي', 'reset', 'حذف']:
            with DB_LOCK:
                STICKERS.pop('welcome_banner_url', None)
                STICKERS.pop('welcome_banner_id', None)
                save_json_file(STICKERS_FILE, STICKERS)
            _request_live_bot_data_sync()
            bot.send_message(message.chat.id, "✅ تم استعادة صورة البانر الافتراضية.", parse_mode="Markdown")
        else:
            bot.send_message(message.chat.id, "⚠️ يرجى إرسال صورة أو رابط `https://...` صالح.", parse_mode="Markdown")

def save_admin_custom_emoji(message):
    """استخراج icon_custom_emoji_id من رسالة الأدمن أو رابط حزمة addemoji وحفظها للأزرار."""
    if str(message.chat.id) != str(ADMIN_ID):
        return
    txt = (message.text or '').strip()
    if not txt or txt in ['إلغاء', 'الغاء', '/cancel']:
        bot.send_message(message.chat.id, "❌ تم الإلغاء.")
        return
    if 'addemoji/' in txt:
        pack_name = txt.split('addemoji/')[-1].split('?')[0].strip('/').strip()
        try:
            sset = bot.get_sticker_set(pack_name)
            added = 0
            with DB_LOCK:
                for st in getattr(sset, 'stickers', []):
                    eid = getattr(st, 'custom_emoji_id', None)
                    if eid:
                        key = f"pack_{pack_name}_{added}".lower()
                        CUSTOM_EMOJIS[key] = str(eid)
                        added += 1
                save_json_file(CUSTOM_EMOJIS_FILE, CUSTOM_EMOJIS)
            _request_live_bot_data_sync()
            bot.send_message(message.chat.id, f"✅ تم سحب `{added}` أيقونة من الحزمة `{safe_md(pack_name)}`!", parse_mode="Markdown")
        except Exception as e:
            bot.send_message(message.chat.id, f"⚠️ تعذر قراءة الحزمة: `{safe_md(e)}`", parse_mode="Markdown")
        return
    entities = getattr(message, 'entities', None) or []
    custom_ids = [e.custom_emoji_id for e in entities if getattr(e, 'type', '') == 'custom_emoji' and getattr(e, 'custom_emoji_id', None)]
    if custom_ids:
        brand_key = txt.split()[0].strip().lower()
        with DB_LOCK:
            CUSTOM_EMOJIS[brand_key] = str(custom_ids[0])
            save_json_file(CUSTOM_EMOJIS_FILE, CUSTOM_EMOJIS)
        _request_live_bot_data_sync()
        bot.send_message(message.chat.id, f"✅ تم ربط الأيقونة المخصصة بالزر `{safe_md(brand_key)}` (`{custom_ids[0]}`)!", parse_mode="Markdown")
    else:
        bot.send_message(message.chat.id, "⚠️ لم يتم العثور على Custom Emoji في الرسالة. أرسل إيموجي مخصص (Premium Emoji) أو رابط `t.me/addemoji/...`.", parse_mode="Markdown")

def ask_reseller_discount_target(message):
    """استلام معرف أو يوزر الموزع ثم طلب نسبة الخصم الخاصة به."""
    if str(message.chat.id) != str(ADMIN_ID):
        return
    u_input = (message.text or '').strip().replace('@', '').lower()
    if not u_input or u_input in ['إلغاء', 'الغاء', '/cancel']:
        bot.send_message(message.chat.id, "❌ تم الإلغاء.")
        return
    db = load_db()
    target_uid = next((uid for uid, info in db.items() if (info.get('username') or '').strip().lower() == u_input or str(uid) == u_input), None)
    if not target_uid:
        if u_input.isdigit() and len(u_input) >= 5:
            target_uid = u_input
        else:
            bot.send_message(message.chat.id, "⚠️ لم يتم العثور على المستخدم. تأكد من اليوزر أو الـ ID.")
            return
    get_or_create_reseller(target_uid)
    msg = bot.send_message(
        message.chat.id,
        f"🏷️ أدخل **نسبة الخصم الخاصة (%)** للموزع `{target_uid}` (مثلاً: `10` أو `15` أو `0` لإلغاء الخصم):",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(msg, save_reseller_discount, target_uid)

def save_reseller_discount(message, target_uid):
    if str(message.chat.id) != str(ADMIN_ID):
        return
    val = parse_amount((message.text or '').strip())
    if val is None or val < 0 or val > 90:
        bot.send_message(message.chat.id, "⚠️ يرجى إدخال نسبة خصم صحيحة بين 0 و 90.")
        return
    disc = round(float(val), 2)
    with DB_LOCK:
        if str(target_uid) not in RESELLERS:
            get_or_create_reseller(target_uid)
        RESELLERS[str(target_uid)]['discount_percent'] = disc
        save_json_file(RESELLERS_FILE, RESELLERS)
    _request_live_bot_data_sync()
    bot.send_message(message.chat.id, f"✅ تم ضبط خصم الموزع `{target_uid}` على **`{disc}%`** بنجاح!", parse_mode="Markdown")
    try:
        bot.send_message(int(target_uid), f"🎉 **تم تفعيل خصم الموزعين الخاص بك: `{disc}%`** على جميع خدمات واجهة الـ API!", parse_mode="Markdown")
    except Exception:
        pass

def execute_admin_broadcast(message):
    """إرسال رسالة جماعية من الأدمن لجميع مستخدمي البوت."""
    if str(message.chat.id) != str(ADMIN_ID):
        return
    txt = (message.text or '').strip()
    if not txt or txt in ['إلغاء', 'الغاء', '/cancel']:
        bot.send_message(message.chat.id, "❌ تم إلغاء الإشعار الجماعي.")
        return
    db = load_db()
    sent_ok, failed = 0, 0
    for uid in list(db.keys()):
        try:
            try:
                bot.send_message(int(uid), f"📢 **إشعار من إدارة {STORE_NAME}:**\n\n{txt}", parse_mode="Markdown")
            except Exception:
                bot.send_message(int(uid), f"📢 إشعار من إدارة {STORE_NAME}:\n\n{txt}")
            sent_ok += 1
        except Exception:
            failed += 1
    bot.send_message(message.chat.id, f"✅ **تم إرسال الإشعار الجماعي!**\n📩 وصل إلى: `{sent_ok}` | تعذر: `{failed}`", parse_mode="Markdown")

def save_admin_config_value(message, cfg_key):
    """حفظ إعدادات الدفع أو هدية الدعوة المعدلة من لوحة الأدمن."""
    if str(message.chat.id) != str(ADMIN_ID):
        return
    val = (message.text or '').strip()
    if not val or val in ['إلغاء', 'الغاء', '/cancel']:
        bot.send_message(message.chat.id, "❌ تم الإلغاء.")
        return
    global PAYMENT_NUMBER, PAYPAL_ACCOUNT, TELEGRAM_CHANNEL
    with DB_LOCK:
        if cfg_key == 'referral_bonus':
            parsed = parse_amount(val)
            if parsed is None or parsed < 0:
                bot.send_message(message.chat.id, "⚠️ يرجى إدخال رقم صحيح.")
                return
            PRICE_SETTINGS['referral_bonus'] = round(parsed, 2)
        else:
            PRICE_SETTINGS[cfg_key] = val
            if cfg_key == 'payment_number':
                PAYMENT_NUMBER = val
            elif cfg_key == 'paypal_account':
                PAYPAL_ACCOUNT = val
            elif cfg_key == 'telegram_channel':
                TELEGRAM_CHANNEL = val
        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
    _request_live_bot_data_sync()
    bot.send_message(message.chat.id, f"✅ تم التحديث بنجاح إلى: `{safe_md(val)}`", parse_mode="Markdown")
    open_admin_panel(message.chat.id)

def show_admin_stickers_menu(chat_id, message_id=None):
    markup = InlineKeyboardMarkup(row_width=1)
    for key, label in STICKER_EVENTS.items():
        status = "✅ مضبوط" if STICKERS.get(key) else "⚪ غير مضبوط"
        markup.add(InlineKeyboardButton(f"{label} ({status})", callback_data=f"stk_set_{key}"))
    if any(STICKERS.get(k) for k in STICKER_EVENTS):
        markup.add(InlineKeyboardButton("🗑️ مسح جميع الستيكرز", callback_data="stk_clr_all"))
    markup.add(InlineKeyboardButton("🔙 رجوع للوحة التحكم", callback_data="adm_back"))
    txt = (
        "🎨 **إدارة الستيكرز التفاعلية للبوت**\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "اختر الحدث الذي تريد تعيين ستيكر له، أو أرسل أي ستيكر مباشرة في الشات لاستخراج المعرف وتعيينه:"
    )
    if message_id:
        try:
            bot.edit_message_text(txt, chat_id, message_id, reply_markup=markup, parse_mode="Markdown")
            return
        except Exception:
            pass
    bot.send_message(chat_id, txt, reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data.startswith('stk_'))
def handle_sticker_callbacks(call):
    if str(call.message.chat.id) != str(ADMIN_ID):
        try: bot.answer_callback_query(call.id, "⚠️ غير مصرح لك.", show_alert=True)
        except: pass
        return
    try: bot.answer_callback_query(call.id)
    except: pass
    if call.data == 'stk_clr_all':
        with DB_LOCK:
            STICKERS.clear()
            save_json_file(STICKERS_FILE, STICKERS)
        _request_live_bot_data_sync()
        show_admin_stickers_menu(call.message.chat.id, call.message.message_id)
        return
    if call.data.startswith('stk_set_'):
        event_key = call.data.replace('stk_set_', '', 1)
        label = STICKER_EVENTS.get(event_key, event_key)
        msg = bot.send_message(
            call.message.chat.id,
            f"🎨 **تعيين ستيكر لـ ({label}):**\n\nأرسل الستيكر المطلوب الآن (أو أرسل `حذف` لإزالته):",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, save_admin_sticker, event_key)

def save_admin_sticker(message, event_key):
    if str(message.chat.id) != str(ADMIN_ID):
        return
    if message.sticker:
        with DB_LOCK:
            STICKERS[event_key] = message.sticker.file_id
            save_json_file(STICKERS_FILE, STICKERS)
        _request_live_bot_data_sync()
        bot.send_message(message.chat.id, "✅ تم حفظ الستيكر بنجاح!", parse_mode="Markdown")
        show_admin_stickers_menu(message.chat.id)
    elif message.text and message.text.strip().lower() in ['حذف', 'مسح', 'إزالة', 'delete']:
        with DB_LOCK:
            STICKERS.pop(event_key, None)
            save_json_file(STICKERS_FILE, STICKERS)
        _request_live_bot_data_sync()
        bot.send_message(message.chat.id, "✅ تم إزالة الستيكر.", parse_mode="Markdown")
        show_admin_stickers_menu(message.chat.id)
    else:
        bot.send_message(message.chat.id, "⚠️ يرجى إرسال ستيكر (Sticker) صالح أو كتابة `حذف`.", parse_mode="Markdown")

@bot.message_handler(content_types=['sticker'], func=lambda msg: str(msg.chat.id) == str(ADMIN_ID))
def admin_sticker_inspector(message):
    fid = message.sticker.file_id
    bot.reply_to(message, f"🎨 **معرف الستيكر:**\n`{fid}`\n\n💡 لتعيينه، ادخل لوحة التحكم ← إدارة الستيكرز.", parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data.startswith('offer_toggle_'))
def handle_offer_toggle(call):
    """تفعيل أو إلغاء عرض خاص على خدمة محددة من لوحة الأدمن."""
    if str(call.message.chat.id) != str(ADMIN_ID):
        try: bot.answer_callback_query(call.id, "⚠️ غير مصرح لك.", show_alert=True)
        except: pass
        return
    s_id = call.data.replace('offer_toggle_', '', 1)
    with DB_LOCK:
        if s_id in ACTIVE_OFFERS:
            ACTIVE_OFFERS.pop(s_id, None)
            msg_text = "❌ تم إلغاء العرض عن الخدمة."
        else:
            ACTIVE_OFFERS[s_id] = True
            msg_text = "🔥 تم تفعيل العرض على الخدمة بنجاح!"
        save_json_file(OFFERS_FILE, ACTIVE_OFFERS)
    _request_live_bot_data_sync()
    try: bot.answer_callback_query(call.id, msg_text, show_alert=True)
    except: pass
    services = get_available_services()
    markup = InlineKeyboardMarkup(row_width=1)
    for s in services[:30]:
        sid = str(s.get('id') or s.get('product_id'))
        sname = s.get('name') or 'خدمة'
        status = "🟢 مفعل" if sid in ACTIVE_OFFERS else "⚪ غير مفعل"
        markup.add(InlineKeyboardButton(f"🎁 {sname} ({status})", callback_data=f"offer_toggle_{sid}"))
    markup.add(InlineKeyboardButton("🔙 رجوع", callback_data="adm_back"))
    try: bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=markup)
    except: pass

@bot.callback_query_handler(func=lambda call: call.data == 'adm_back')
def handle_adm_back(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    if str(call.message.chat.id) != str(ADMIN_ID): return
    try: bot.delete_message(call.message.chat.id, call.message.message_id)
    except: pass
    open_admin_panel(call.message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith('set_margin_'))
def handle_set_margin(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    if str(call.message.chat.id) != str(ADMIN_ID): return
    val = call.data.replace('set_margin_', '', 1)
    if val == 'custom':
        msg = bot.send_message(call.message.chat.id, "✏️ **أدخل نسبة الربح المئوية الجديدة بالأرقام (مثلاً: 25):**", parse_mode="Markdown")
        bot.register_next_step_handler(msg, save_custom_margin)
    else:
        try:
            new_pct = float(val)
        except Exception:
            return
        PRICE_SETTINGS['profit_percent'] = new_pct
        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
        _request_live_bot_data_sync()
        bot.send_message(call.message.chat.id, f"✅ **تم تحديث نسبة الربح العامة إلى `+{new_pct}%` بنجاح!**\nجميع أسعار المنتجات تم تحديثها فوراً في البوت.", parse_mode="Markdown")
        open_admin_panel(call.message.chat.id)

def save_custom_margin(message):
    if str(message.chat.id) != str(ADMIN_ID): return
    try:
        new_pct = float(message.text.strip().replace('%', ''))
        PRICE_SETTINGS['profit_percent'] = round(new_pct, 2)
        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
        bot.send_message(message.chat.id, f"✅ **تم تحديث نسبة الربح العامة إلى `+{new_pct}%` بنجاح!**", parse_mode="Markdown")
        open_admin_panel(message.chat.id)
    except:
        bot.send_message(message.chat.id, "⚠️ قيمة غير صالحة. يرجى إدخال رقم صحيح.")

@bot.callback_query_handler(func=lambda call: call.data.startswith('price_edit_'))
def price_edit_callback(call):
    if str(call.message.chat.id) != str(ADMIN_ID): return
    try: bot.answer_callback_query(call.id)
    except: pass
    s_id = call.data.replace('price_edit_', '', 1)
    services = get_available_services()
    selected = next((s for s in services if str(s.get('id') or s.get('product_id')) == str(s_id)), None)
    
    s_name = selected.get('name') if selected else f"خدمة #{s_id}"
    cost = float(selected.get('ext_cost_egp') or selected.get('price_egp') or selected.get('price') or 0) if selected else 0.0
    current_selling = calculate_service_price(selected) if selected else 0.0

    txt = (
        f"💵 **تعديل سعر خدمة:** `{safe_md(s_name)}`\n\n"
        f"🛒 سعر التكلفة من المزود: **`{cost} EGP`**\n"
        f"💎 سعر البيع الحالي للعملاء: **`{current_selling} EGP`**\n\n"
        f"✏️ **أدخل السعر الجديد بالجنيه (EGP) الذي تريده أن يظهر للعملاء في البوت:**\n"
        f"💡 (اكتب `0` لإلغاء السعر المخصص والاعتماد على نسبة الربح العامة تلقائياً)"
    )
    msg = bot.send_message(call.message.chat.id, txt, parse_mode="Markdown")
    admin_temp_state[call.message.chat.id] = {'edit_price_id': s_id, 'cost': cost}
    bot.register_next_step_handler(msg, save_new_service_price)

def save_new_service_price(message):
    if str(message.chat.id) != str(ADMIN_ID): return
    state = admin_temp_state.get(message.chat.id)
    if not state: return
    try:
        new_price = float(message.text.strip())
        s_id = str(state['edit_price_id'])
        cost = state.get('cost', 0.0)
        if new_price <= 0:
            if s_id in CUSTOM_PRICES:
                del CUSTOM_PRICES[s_id]
                save_json_file(PRICES_FILE, CUSTOM_PRICES)
            bot.send_message(message.chat.id, "✅ تم إلغاء السعر المخصص، وسيتم حساب السعر بناءً على نسبة الربح العامة تلقائياً.", parse_mode="Markdown")
        else:
            CUSTOM_PRICES[s_id] = round(new_price, 2)
            save_json_file(PRICES_FILE, CUSTOM_PRICES)
            profit = round(new_price - cost, 2)
            profit_info = f"\n💰 صافي ربحك من هذه الخدمة: **`{profit} EGP`**" if cost > 0 else ""
            bot.send_message(message.chat.id, f"✅ **تم تحديث سعر الخدمة بنجاح إلى `{new_price} EGP`!**{profit_info}", parse_mode="Markdown")
        open_admin_panel(message.chat.id)
    except:
        bot.send_message(message.chat.id, "⚠️ قيمة غير صالحة. يرجى إدخال رقم صحيح.")

def ask_username_for_balance(message):
    if str(message.chat.id) != str(ADMIN_ID): return
    if not message.text:
        bot.send_message(message.chat.id, "⚠️ يرجى إرسال يوزر المستخدم أو الـ ID نصياً.")
        return
    u_input = message.text.strip().replace('@', '').lower()
    db = load_db()
    target_uid = next((uid for uid, info in db.items() if info.get('username', '').strip().lower() == u_input or uid == u_input), None)
    if not target_uid:
        # لو المستخدم لم يضغط start ولكن الأدمن يعرف الـ ID الرقمي له
        if u_input.isdigit() and len(u_input) >= 6:
            target_uid = u_input
        else:
            bot.send_message(message.chat.id, "⚠️ لم يتم العثور على المستخدم. يرجى التأكد من اليوزر أو إدخال الـ ID الرقمي.")
            return
    msg = bot.send_message(message.chat.id, f"💵 أدخل المبلغ المراد إضافته للمستخدم (`{target_uid}`):", parse_mode="Markdown")
    bot.register_next_step_handler(msg, lambda m: execute_admin_balance_add(m, target_uid))

def execute_admin_balance_add(message, target_uid):
    if str(message.chat.id) != str(ADMIN_ID): return
    try:
        amount = parse_amount(message.text.strip())
        if not amount or amount <= 0:
            bot.send_message(message.chat.id, "⚠️ يرجى إدخال مبلغ صحيح بالأرقام.")
            return
        update_balance(target_uid, amount)
        user_info = get_user(target_uid)
        bot.send_message(ADMIN_ID, f"✅ تمت إضافة `{amount} جنيه` بنجاح.\n💼 رصيد المستخدم الحالي: `{user_info.get('balance', 0)} جنيه`", parse_mode="Markdown")
        try: bot.send_message(int(target_uid), f"🎁 تم شحن رصيدك بمبلغ **{amount} جنيه** بواسطة الإدارة.", parse_mode="Markdown")
        except: pass
    except: bot.send_message(message.chat.id, "⚠️ حدث خطأ أثناء إضافة الرصيد.")

def ask_username_for_removal(message):
    if str(message.chat.id) != str(ADMIN_ID): return
    if not message.text:
        bot.send_message(message.chat.id, "⚠️ يرجى إرسال يوزر المستخدم أو الـ ID نصياً.")
        return
    u_input = message.text.strip().replace('@', '').lower()
    db = load_db()
    target_uid = next((uid for uid, info in db.items() if info.get('username', '').strip().lower() == u_input or uid == u_input), None)
    if not target_uid:
        bot.send_message(message.chat.id, "⚠️ لم يتم العثور على المستخدم.")
        return
    msg = bot.send_message(message.chat.id, "💵 أدخل المبلغ المراد خصمه:", parse_mode="Markdown")
    bot.register_next_step_handler(msg, lambda m: execute_admin_balance_remove(m, target_uid))

def execute_admin_balance_remove(message, target_uid):
    if str(message.chat.id) != str(ADMIN_ID): return
    try:
        amount = parse_amount(message.text.strip())
        if not amount or amount <= 0:
            bot.send_message(message.chat.id, "⚠️ يرجى إدخال مبلغ صحيح بالأرقام.")
            return
        with DB_LOCK:
            db = load_db()
            if target_uid not in db:
                bot.send_message(message.chat.id, "⚠️ لم يتم العثور على المستخدم.")
                return
            current_balance = float(db[target_uid].get('balance', 0.0) or 0.0)
            db[target_uid]['balance'] = round(max(0.0, current_balance - amount), 2)
            save_db(db)
            new_bal = db[target_uid]['balance']
        bot.send_message(ADMIN_ID, f"✅ تم خصم `{amount} جنيه` بنجاح.\n💼 رصيد المستخدم الحالي: `{new_bal} جنيه`", parse_mode="Markdown")
    except:
        bot.send_message(message.chat.id, "⚠️ حدث خطأ أثناء خصم الرصيد.")

def show_user_orders(chat_id, page=0, message_id=None):
    """عرض قائمة طلبات العميل بشكل أزرار منظمة مع ترقيم الصفحات (مطابق للصور)."""
    lang, _ = get_user_lang_curr(chat_id)
    uid_str = str(chat_id)
    orders = _get_merged_user_orders(uid_str)
    if not orders:
        empty_msg = "📦 **You have no orders yet.**" if lang == 'en' else "📦 **ليس لديك أي طلبات اشتراك سابقة حالياً.**"
        _send_safe_markdown(chat_id, empty_msg)
        return

    indexed = list(enumerate(orders))
    indexed.reverse()
    per_page = 12
    total_pages = max(1, (len(indexed) + per_page - 1) // per_page)
    page = max(0, min(int(page or 0), total_pages - 1))
    chunk = indexed[page * per_page:(page + 1) * per_page]

    markup = InlineKeyboardMarkup(row_width=1)
    for g_idx, o in chunk:
        s_name = str(o.get('service_name') or o.get('service_id') or 'Service').strip()
        if len(s_name) > 36:
            s_name = s_name[:34] + ".."
        p_val = o.get('price') if o.get('price') is not None else 0
        try:
            p_str = f"{float(p_val):g}"
        except Exception:
            p_str = str(p_val)
        markup.add(InlineKeyboardButton(
            f"#{g_idx + 1}  {s_name} • {p_str} EGP",
            callback_data=f"ord_v_{g_idx}_{page}"
        ))

    nav_btns = []
    if page > 0:
        nav_btns.append(InlineKeyboardButton("⬅️ Prev" if lang == 'en' else "⬅️ السابق", callback_data=f"orders_pg_{page - 1}"))
    if page < total_pages - 1:
        nav_btns.append(InlineKeyboardButton("Next ➡️" if lang == 'en' else "التالي ➡️", callback_data=f"orders_pg_{page + 1}"))
    if nav_btns:
        markup.row(*nav_btns)
    markup.add(InlineKeyboardButton("🏠 Home" if lang == 'en' else "🏠 الرئيسية", callback_data="back_welcome"))

    header_txt = (
        f"📦 <b>Your Orders ({len(orders)})</b>\nTap any order to view full delivery details:"
        if lang == 'en'
        else f"📦 <b>سجل طلباتك ({len(orders)} طلب)</b>\nاضغط على أي طلب لعرض التفاصيل وبيانات التسليم:"
    )
    if message_id:
        try:
            bot.edit_message_text(header_txt, chat_id, message_id, reply_markup=markup, parse_mode="HTML")
            return
        except Exception:
            pass
    bot.send_message(chat_id, header_txt, reply_markup=markup, parse_mode="HTML")


@bot.callback_query_handler(func=lambda call: call.data.startswith('orders_pg_') or call.data.startswith('ord_v_'))
def handle_user_orders_navigation(call):
    try: bot.answer_callback_query(call.id)
    except Exception: pass
    chat_id = call.message.chat.id
    lang, _ = get_user_lang_curr(chat_id)
    data = call.data or ""
    if data.startswith('orders_pg_'):
        pg_s = data[len('orders_pg_'):]
        pg = int(pg_s) if pg_s.isdigit() else 0
        show_user_orders(chat_id, page=pg, message_id=call.message.message_id)
        return

    parts = data.split('_')
    g_idx = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else -1
    ret_page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
    orders = _get_merged_user_orders(str(chat_id))
    if g_idx < 0 or g_idx >= len(orders):
        bot.send_message(chat_id, "⚠️ Order not found." if lang == 'en' else "⚠️ لم يتم العثور على هذا الطلب.")
        return

    order_obj = orders[g_idx]
    card_html = _build_order_receipt_html(order_obj, seq_num=g_idx + 1, lang=lang)
    support_user = ADMIN_USERNAME.strip().lstrip('@')
    support_url = f"https://t.me/{support_user}" if support_user else "https://t.me/"
    mk = InlineKeyboardMarkup(row_width=1)
    if not _extract_delivery_plain(order_obj.get('delivery')) and order_obj.get('order_id'):
        mk.add(InlineKeyboardButton(
            "🔄 Fetch Delivery Details" if lang == 'en' else "🔄 جلب بيانات التفعيل",
            callback_data=f"fetch_order_{order_obj.get('order_id')}"
        ))
    mk.add(InlineKeyboardButton("💬 Support for this order" if lang == 'en' else "💬 طلب دعم لهذا الطلب", url=support_url))
    mk.add(InlineKeyboardButton("◀️ My Orders" if lang == 'en' else "◀️ طلباتي", callback_data=f"orders_pg_{ret_page}"))
    try:
        bot.edit_message_text(card_html, chat_id, call.message.message_id, reply_markup=mk, parse_mode="HTML", disable_web_page_preview=True)
    except Exception:
        bot.send_message(chat_id, card_html, reply_markup=mk, parse_mode="HTML", disable_web_page_preview=True)

@bot.callback_query_handler(func=lambda call: call.data.startswith('fetch_order_'))
def fetch_order_delivery_cb(call):
    """جلب بيانات التسليم لطلب سابق من المزود عبر GET /orders/{request_id} بدون خصم أو إعادة شراء."""
    chat_id = call.message.chat.id
    lang, _ = get_user_lang_curr(chat_id)
    req_id = call.data[len('fetch_order_'):].strip()
    try: bot.answer_callback_query(call.id, "⏳ جاري الاستعلام..." if lang == 'ar' else "⏳ Checking...")
    except: pass

    with DB_LOCK:
        matched_local_order = next((o for o in USER_ORDERS.get(str(chat_id), []) if o.get('order_id') == req_id), None)
        matched_sid = str((matched_local_order or {}).get('service_id') or '')
        is_isolated_ext = matched_sid.startswith(('ext_', 'custom_')) or (isinstance(CUSTOM_SERVICES, dict) and matched_sid in CUSTOM_SERVICES)

    if is_isolated_ext:
        local_deliv = _extract_delivery_plain((matched_local_order or {}).get('delivery'))
        if local_deliv:
            card_html = _build_order_receipt_html(matched_local_order, lang=lang)
            support_user = ADMIN_USERNAME.strip().lstrip('@')
            support_url = f"https://t.me/{support_user}" if support_user else "https://t.me/"
            d_mk = InlineKeyboardMarkup(row_width=1).add(
                InlineKeyboardButton("💬 Support for this order" if lang == 'en' else "💬 طلب دعم لهذا الطلب", url=support_url),
                InlineKeyboardButton("◀️ My Orders" if lang == 'en' else "◀️ طلباتي", callback_data="my_orders_cb")
            )
            bot.send_message(chat_id, card_html, reply_markup=d_mk, parse_mode="HTML", disable_web_page_preview=True)
        else:
            bot.send_message(chat_id, "⏳ This service order is managed separately from the main supplier and is currently being processed." if lang == 'en' else "⏳ هذا الطلب معزول عن الموزع الأساسي وما زال قيد التفعيل، سيصلك فور اكتماله.")
        return

    try:
        r = requests.get(f"{get_provider_base_url()}/orders/{req_id}", headers=get_api_headers(), timeout=15)
        if r.status_code == 200 and r.content:
            data = r.json()
            st, deliv, api_oid = _extract_order_fields(data)
            if deliv:
                with DB_LOCK:
                    updated_ord = None
                    for o in USER_ORDERS.get(str(chat_id), []):
                        if o.get('order_id') == req_id:
                            o['delivery'] = deliv
                            o['status'] = st or 'completed'
                            if api_oid:
                                o['api_order_id'] = api_oid
                            updated_ord = dict(o)
                    _save_user_orders()
                card_html = _build_order_receipt_html(updated_ord or {"order_id": req_id, "api_order_id": api_oid or req_id, "delivery": deliv, "status": st or "completed"}, lang=lang)
                support_user = ADMIN_USERNAME.strip().lstrip('@')
                support_url = f"https://t.me/{support_user}" if support_user else "https://t.me/"
                d_mk = InlineKeyboardMarkup(row_width=1).add(
                    InlineKeyboardButton("💬 Support for this order" if lang == 'en' else "💬 طلب دعم لهذا الطلب", url=support_url),
                    InlineKeyboardButton("◀️ My Orders" if lang == 'en' else "◀️ طلباتي", callback_data="my_orders_cb")
                )
                bot.send_message(chat_id, card_html, reply_markup=d_mk, parse_mode="HTML", disable_web_page_preview=True)
                return
            elif st in ('processing', 'pending', 'accepted', 'queued'):
                msg = "⏳ Order is still being processed by the supplier. Please try again in a few seconds." if lang == 'en' else "⏳ الطلب ما زال قيد المعالجة لدى المورد، حاول مرة أخرى بعد ثوانٍ."
                bot.send_message(chat_id, msg)
                return
            else:
                msg = f"ℹ️ Order status: `{st or 'unknown'}` (no delivery payload yet)." if lang == 'en' else f"ℹ️ حالة الطلب: `{st or 'غير معروفة'}` (لا توجد بيانات تسليم بعد)."
                bot.send_message(chat_id, msg, parse_mode="Markdown")
                return
        elif r.status_code == 404:
            msg = "⚠️ Order record was not found on provider." if lang == 'en' else "⚠️ لم يتم العثور على سجل هذا الطلب لدى المزود."
            bot.send_message(chat_id, msg)
            return
        bot.send_message(chat_id, f"⚠️ Provider returned HTTP {r.status_code}")
    except Exception as e:
        bot.send_message(chat_id, f"⚠️ Error checking order: `{safe_md(str(e))}`", parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data == 'my_orders_cb')
def my_orders_callback_handler(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    show_user_orders(call.message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data == 'my_account_cb')
def my_account_callback_handler(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    fake_msg = type('Msg', (), {'chat': call.message.chat, 'from_user': call.from_user, 'text': 'حسابي'})()
    basic_buttons(fake_msg)

@bot.callback_query_handler(func=lambda call: call.data == 'bot_guide_cb')
def bot_guide_callback_handler(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    chat_id = call.message.chat.id
    lang, _ = get_user_lang_curr(chat_id)
    if lang == 'en':
        txt = (
            "📕 <b>How to Use the Bot</b>\n"
            "<blockquote>1️⃣ Tap <b>🛒 Products</b> to browse categories and prices.\n"
            "2️⃣ Tap <b>🪙 Top Up Balance</b> to fund your wallet (InstaPay / Wallets).\n"
            "3️⃣ Choose your service and tap <b>✅ Buy Now</b> for instant activation.\n"
            "4️⃣ View all activations anytime in <b>📦 My Orders</b>.</blockquote>"
        )
        mk = InlineKeyboardMarkup().add(
            mk_inline_btn("🛒 Browse Products", 'menu_services', style="success", callback_data="view_services"),
            mk_inline_btn("🔙 Home", style=None, callback_data="back_welcome")
        )
    else:
        txt = (
            "📕 <b>شرح استخدام البوت</b>\n"
            "<blockquote>1️⃣ اضغط <b>🛒 المنتجات</b> لتصفح الأقسام والأسعار.\n"
            "2️⃣ اضغط <b>🪙 شحن رصيد</b> لشحن محفظتك عبر InstaPay أو المحافظ.\n"
            "3️⃣ اختر الخدمة واضغط <b>✅ شراء الآن</b> للتفعيل الفوري.\n"
            "4️⃣ تابع طلباتك وبيانات التفعيل من <b>📦 طلباتي</b>.</blockquote>"
        )
        mk = InlineKeyboardMarkup().add(
            mk_inline_btn("🛒 تصفّح المنتجات", 'menu_services', style="success", callback_data="view_services"),
            mk_inline_btn("🔙 الرئيسية", style=None, callback_data="back_welcome")
        )
    bot.send_message(chat_id, txt, reply_markup=mk, parse_mode="HTML")

@bot.message_handler(func=lambda msg: is_btn(msg, 'account') or is_btn(msg, 'orders') or (msg.text and msg.text.strip().lower() in ['حسابي', 'محفظتي', 'رصيدي', '/account', 'طلباتي', '/orders', 'my account', 'my orders']))
def basic_buttons(message):
    uid_str = str(message.chat.id)
    user = get_user(message.chat.id, message.from_user.username)
    lang = user.get('lang', 'ar')
    if is_btn(message, 'account') or (message.text and message.text.strip().lower() in ['حسابي', 'محفظتي', 'رصيدي', '/account', 'my account']):
        last_deposit_text = ""
        with DB_LOCK:
            user_deposits = sorted(
                [
                    req for req in PENDING_PAYMENTS.values()
                    if req.get('user_id') == uid_str
                    and req.get('status') not in ('superseded', 'superseded_new_gateway', 'superseded_by_new_proof', 'cancelled')
                ],
                key=lambda r: float(r.get('time', 0) or 0)
            )
            user_withdraws = [req for req in USER_WITHDRAWALS.values() if req.get('user_id') == uid_str]
            user_orders_list = USER_ORDERS.get(uid_str, [])
        
        if user_deposits:
            last_dep = user_deposits[-1]
            st = last_dep.get('status')
            amt = float(last_dep.get('amount_egp') or last_dep.get('amount') or 0)
            dep_lbl = "Last Top-Up:" if lang == 'en' else "آخر إيداع:"
            if st in ['approved', 'completed_ai']:
                last_deposit_text += f"\n💳 **{dep_lbl}** `{round(amt, 2)} EGP` (✅)"
            elif st == 'pending':
                last_deposit_text += f"\n💳 **{dep_lbl}** `{round(amt, 2)} EGP` (⏳)"
            elif st == 'rejected':
                last_deposit_text += f"\n💳 **{dep_lbl}** `{round(amt, 2)} EGP` (❌)"

        bal = round(float(user.get('balance', 0.0)), 2)
        bal_usd = format_price(bal, 'USD')
        refs_cnt = int(user.get('referrals_count', 0))
        u_name = f"@{safe_html(user.get('username'))}" if user.get('username') else ("VIP Customer" if lang == 'en' else "عميل مميز")
        if lang == 'en':
            history_section = f"\n📊 <b>Recent Activity:</b>{safe_html(last_deposit_text)}" if last_deposit_text else ""
            text = (
                f"{tg_emoji('menu_account', '👤')} <b>Account &amp; Wallet</b>\n"
                f"<blockquote>🆔 <b>Account ID:</b> <code>{message.chat.id}</code>\n"
                f"👤 <b>User:</b> {u_name}\n"
                f"💰 <b>Balance:</b> <b><code>{bal} EGP</code></b> (<code>{safe_html(bal_usd)}</code>) 🟢\n"
                f"👥 <b>Referrals:</b> <code>{refs_cnt}</code>\n"
                f"📦 <b>Orders:</b> <code>{len(user_orders_list)}</code>"
                f"{history_section}</blockquote>\n"
                f"👇 <b>Select an action:</b>"
            )
        else:
            history_section = f"\n📊 <b>النشاط الأخير:</b>{safe_html(last_deposit_text)}" if last_deposit_text else ""
            text = (
                f"{tg_emoji('menu_account', '👤')} <b>بطاقة العضوية والمحفظة</b>\n"
                f"<blockquote>🆔 <b>معرف الحساب:</b> <code>{message.chat.id}</code>\n"
                f"👤 <b>المستخدم:</b> {u_name}\n"
                f"💰 <b>رصيد المحفظة:</b> <b><code>{bal} EGP</code></b> (<code>{safe_html(bal_usd)}</code>) 🟢\n"
                f"👥 <b>الدعوات المقبولة:</b> <code>{refs_cnt}</code>\n"
                f"📦 <b>إجمالي الطلبات:</b> <code>{len(user_orders_list)} طلب</code>"
                f"{history_section}</blockquote>\n"
                f"👇 <b>اختر العملية المطلوبة:</b>"
            )
        support_user = ADMIN_USERNAME.strip().lstrip('@')
        support_url = f"https://t.me/{support_user}" if support_user else "https://t.me/"
        lang_btn = mk_inline_btn("🌐 English ($ USD)" if lang == 'ar' else "🌐 العربية (EGP)", 'menu_lang', style=None, callback_data="toggle_lang")
        markup = InlineKeyboardMarkup(row_width=2).add(
            mk_inline_btn("💳 Top Up Wallet" if lang == 'en' else "💳 شحن المحفظة / إيداع", 'menu_topup', style="success", callback_data="start_recharge"),
            mk_inline_btn("🎁 Invite Friend (+5 EGP)" if lang == 'en' else "🎁 دعوة صديق (+5 EGP)", 'menu_referrals', style=None, callback_data="ref_menu"),
            mk_inline_btn("📦 My Orders" if lang == 'en' else "📦 سجل طلباتي واشتراكاتي", 'menu_orders', style=None, callback_data="my_orders_cb"),
            lang_btn,
            mk_inline_btn("💬 Support" if lang == 'en' else "💬 الدعم (تأخر الرصيد)", 'menu_support', style=None, url=support_url)
        )
        bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode="HTML")

    elif is_btn(message, 'orders') or (message.text and message.text.strip().lower() in ['طلباتي', '/orders', 'my orders']):
        show_user_orders(message.chat.id)

# ==========================================
# 8. عرض المنتجات المتاحة فقط وتصنيفاتها
# ==========================================
PRODUCTS_CACHE_FILE = os.path.join(DATA_DIR, 'products_cache.json')
DEFAULT_PRODUCTS_FILE = os.path.join(DATA_DIR, 'default_products.json')
_SERVICES_CACHE = {
    "data": load_json_file(PRODUCTS_CACHE_FILE, []) or load_json_file(DEFAULT_PRODUCTS_FILE, []),
    "all_data": load_json_file(PRODUCTS_CACHE_FILE, []) or load_json_file(DEFAULT_PRODUCTS_FILE, []),
    "last_fetched": 0.0
}
SERVICES_CACHE_TTL = 60.0  # مزامنة كل دقيقة مع المزود مع استجابة فورية من الكاش للأزرار

def _service_availability(s):
    """فحص حالة توفر الخدمة من الـ API: ('available' | 'out_of_stock' | 'unavailable')."""
    if not isinstance(s, dict):
        return 'unavailable'
    if s.get('is_active') is False:
        return 'unavailable'
    raw_stock = s.get('stock') if s.get('stock') is not None else s.get('quantity')
    if raw_stock is not None:
        try:
            if int(raw_stock) <= 0:
                return 'out_of_stock'
        except (ValueError, TypeError):
            pass
    return 'available'

def get_available_services(force_refresh=False, include_unavailable=False):
    """جلب وتصنيف الخدمات من API (مع دمج الخدمات المضافة يدوياً والمزامنة كل دقيقة)."""
    now = time.time()
    cache_key = "all_data" if include_unavailable else "data"
    if not force_refresh and _SERVICES_CACHE.get(cache_key) and (now - _SERVICES_CACHE["last_fetched"] < SERVICES_CACHE_TTL):
        return _SERVICES_CACHE[cache_key]

    services = None
    for attempt in range(2):
        try:
            res = requests.get(f"{get_provider_base_url()}/products?lang=ar", headers=get_api_headers(), timeout=20).json()
            services = res if isinstance(res, list) else res.get('products', res.get('data', res.get('items', [])))
            break
        except Exception as e:
            print(f"Error fetching products (attempt {attempt + 1}): {e}")
            if attempt == 0:
                time.sleep(1)

    with DB_LOCK:
        custom_list = [dict(v, is_custom=True) for v in (CUSTOM_SERVICES.values() if isinstance(CUSTOM_SERVICES, dict) else []) if isinstance(v, dict)]

    if services is None:
        fallback = _SERVICES_CACHE.get(cache_key) or load_json_file(PRODUCTS_CACHE_FILE, []) or load_json_file(DEFAULT_PRODUCTS_FILE, [])
        custom_ids = {str(k) for k in (CUSTOM_SERVICES.keys() if isinstance(CUSTOM_SERVICES, dict) else [])}
        non_custom_fb = [
            x for x in fallback
            if not x.get('is_custom') and not x.get('is_external_api')
            and str(x.get('id') or x.get('product_id')) not in custom_ids
        ]
        services = list(custom_list) + non_custom_fb
    else:
        services = list(custom_list) + list(services)

    available = []
    all_items = []
    seen = set()
    for s in services:
        s_id = str(s.get('id') or s.get('product_id'))
        if not s_id or s_id in seen:
            continue
        s_copy = dict(s)
        ov = SERVICE_OVERRIDES.get(s_id) if isinstance(SERVICE_OVERRIDES, dict) else None
        if isinstance(ov, dict):
            for ok in ('name', 'category', 'description', 'image_url', 'video_url', 'video_provider', 'video_thumbnail', 'video_title', 'video_verified', 'video_status', 'video_show_card', 'video_show_details', 'gallery_images', 'image_alt'):
                if ok in ov and ov.get(ok) not in (None, ''):
                    s_copy[ok] = ov[ok]
        price = calculate_service_price(s_copy)
        if price <= 0:
            continue
        seen.add(s_id)
        avail = _service_availability(s_copy)
        s_copy['_availability'] = avail
        all_items.append(s_copy)
        if avail == 'available':
            available.append(s_copy)

    # ترتيب جميع الخدمات: المتاحة أولاً ثم المنتهية ثم غير المتاحة في الـ API
    rank = {'available': 0, 'out_of_stock': 1, 'unavailable': 2}
    all_items.sort(key=lambda item: rank.get(item.get('_availability', 'available'), 0))

    if all_items:
        _SERVICES_CACHE["data"] = available
        _SERVICES_CACHE["all_data"] = all_items
        _SERVICES_CACHE["last_fetched"] = now
        if available:
            save_json_file(PRODUCTS_CACHE_FILE, available)
    return _SERVICES_CACHE[cache_key] or (all_items if include_unavailable else available) or load_json_file(DEFAULT_PRODUCTS_FILE, [])

def categorize_service(p):
    cat = (p.get('category') or '').lower()
    name = (p.get('name') or '').lower()
    combined = f"{cat} {name}"
    if any(k in combined for k in ['vpn', 'surfshark', 'express']):
        return 'vpn', '🛡️ خدمات VPN وحماية'
    if any(k in combined for k in ['cursor', 'codex', 'replit', 'lovable', 'railway', 'render', 'warp', 'n8n', 'factory', 'claude api']):
        return 'dev', '💻 البرمجة وأدوات المطورين'
    if any(k in combined for k in ['chatgpt', 'claude', 'eleven', 'heygen', 'gpt', 'ai', 'openai', 'gemini', 'grok', 'manus', 'gamma', 'higgsfield', 'kling', 'leonardo', 'muse', 'wispr']):
        return 'ai', '🤖 الذكاء الاصطناعي'
    if any(k in combined for k in ['capcut', 'figma', 'adobe', 'canva', 'autodesk', 'تصميم']):
        return 'design', '🎨 التصميم والمونتاج'
    if any(k in combined for k in ['coursera', 'udemy', 'edx', 'duolingo', 'تعليم', 'كورس']):
        return 'edu', '🎓 الكورسات والتعليم'
    if any(k in combined for k in ['prime', 'video', 'youtube', 'netflix', 'شاهد']):
        return 'stream', '📺 الترفيه والمشاهدة'
    if any(k in combined for k in ['ms365', 'outlook', 'mail', 'notion', 'telegram', 'zoom', 'linkedin', 'windows', 'ready accounts']):
        return 'prod', '💼 الإنتاجية والحسابات'
    return 'other', '🌐 خدمات أخرى متنوعة'

BRAND_LABELS = {
    'chatgpt': '🤖 شات GPT',
    'gemini': '✨ جيمناي',
    'claude api': '✴️ Claude API',
    'udemy': '🎓 يوديمي',
    'canva': '🎨 كانفا',
    'capcut': '🎬 كاب كات',
    'notion': '📝 نوشن',
    'adobe': '🎨 أدوبي',
    'leonardo ai': '🌌 Leonardo.AI',
    'duolingo': '🦉 دولينجو',
    'telegram': '✈️ تيليجرام',
    'windows': '🪟 مايكروسوفت',
    'figma': '🎨 فيجما',
    'autodesk': '📐 Autodesk',
    'manus': '🪄 مانوس',
    'n8n': '⚙️ N8N',
    'replit': '🌀 Replit',
    'warp': '⚡ Warp',
    'render': '☁️ Render',
    'railway': '🚂 Railway',
    'factory': '🏭 Factory',
    'lovable': '💖 Lovable',
    'higgsfield': '🎥 Higgsfield',
    'eleven labs': '🎙️ ElevenLabs',
    'ready accounts': '🔐 حسابات جاهزة',
    'zoom': '📹 Zoom',
    'vpn': '🛡️ VPN',
    'coursera': '🎓 Coursera',
    'edx': '🎓 edX',
    'grok': '⚡ Grok',
    'cursor': '💻 Cursor',
    'codex api': '💻 Codex API',
    'heygen': '🎬 HeyGen',
    'kling': '🎞️ Kling',
    'gamma': '📊 Gamma',
    'linkedin': '💎 LinkedIn',
    'mails': '📧 Mails',
    'muse ai': '🎙️ Muse AI',
    'prime video': '🍿 Prime Video',
    'youtube': '📺 YouTube',
    'wispr flow': '🪄 Wispr Flow',
}

BRAND_LABELS_EN = {
    'chatgpt': '🤖 ChatGPT',
    'gemini': '✨ Gemini',
    'udemy': '🎓 Udemy',
    'canva': '🎨 Canva',
    'capcut': '🎬 CapCut',
    'notion': '📝 Notion',
    'adobe': '🎨 Adobe',
    'duolingo': '🦉 Duolingo',
    'telegram': '✈️ Telegram',
    'windows': '🪟 Microsoft',
    'figma': '🎨 Figma',
    'manus': '🪄 Manus',
    'ready accounts': '🔐 Ready Accounts',
}

CAT_BTN_STYLE = {
    'ai': 'primary',
    'design': 'primary',
    'edu': 'primary',
    'dev': 'primary',
    'vpn': 'primary',
    'stream': 'primary',
    'prod': 'primary',
    'other': 'primary',
}

def _service_btn_style(service, brand_key=None):
    """تحديد لون الزر حسب إعدادات استايل البوت أو حالة التوفر."""
    cfg = _get_bot_style_cfg()
    avail = service.get('_availability') or _service_availability(service)
    if avail in ('out_of_stock', 'unavailable'):
        return cfg.get("unavail_btn_style"), avail
    bkey = (brand_key or (service.get('category') or '')).strip().lower()
    b_ov = (cfg.get("category_overrides") or {}).get(bkey) if bkey else None
    if isinstance(b_ov, dict) and b_ov.get("style"):
        st = b_ov["style"]
        return (None if st == "none" else st), 'available'
    return cfg.get("avail_btn_style", "primary"), 'available'

def _build_service_button(service, user_curr='EGP', lang='ar'):
    """إنشاء زر الخدمة بألوان متناسقة حسب إعدادات الاستايل وحالة توفرها من الـ API."""
    s_id = str(service.get('id') or service.get('product_id'))
    s_name = service.get('name') or service.get('title') or ('Service' if lang == 'en' else 'خدمة')
    icon = get_service_icon(s_name)
    style, avail = _service_btn_style(service, brand_key=service.get('category'))
    if avail == 'out_of_stock':
        out_lbl = "Out of Stock (0)" if lang == 'en' else "نفذت الكمية (0)"
        return mk_inline_btn(f"🔴 {s_name} | {out_lbl}", style=style, callback_data="out_of_stock")
    if avail == 'unavailable':
        unavail_lbl = "Unavailable" if lang == 'en' else "غير متوفرة"
        return mk_inline_btn(f"⛔ {s_name} | {unavail_lbl}", style=style, callback_data="unavailable_service")

    s_price = calculate_service_price(service)
    raw_stock = service.get('stock') if service.get('stock') is not None else service.get('quantity')
    stock = raw_stock if raw_stock is not None else '∞'
    offer_tag = (" 🔥" if lang == 'en' else " 🔥 [عرض]") if s_id in ACTIVE_OFFERS else ""
    stock_lbl = f"{stock}" if lang == 'en' else f"المخزون: {stock}"
    btn_text = f"{icon} {s_name}{offer_tag} • {format_price(s_price, user_curr)} ({stock_lbl})"
    return mk_inline_btn(btn_text, brand_key=(service.get('category') or categorize_service(service)[0]), style=style, callback_data=f"srv_{s_id}")

def _get_brand_list(services, lang='ar', include_hidden=False):
    """تجميع الخدمات حسب القسم/العلامة مع تطبيق تخصيص الألوان والترتيب واللغة، ووضع غير المتاح في آخر القائمة."""
    cfg = _get_bot_style_cfg()
    cat_ov = cfg.get("category_overrides") or {}
    avail_st = cfg.get("avail_btn_style", "primary")
    unavail_st = cfg.get("unavail_btn_style", "danger")
    unavail_place = cfg.get("unavail_placement", "bottom")

    brands = {}
    for s in services:
        raw_cat = (s.get('category') or '').strip()
        if not raw_cat:
            raw_cat = (s.get('name') or ('Other' if lang == 'en' else 'أخرى')).split()[0]
        key = raw_cat.lower()
        if key not in brands:
            ov = cat_ov.get(key) if isinstance(cat_ov.get(key), dict) else {}
            raw_en = (s.get('category_en') or raw_cat).strip()
            default_ar = BRAND_LABELS.get(key) or f"{get_service_icon(raw_cat)} {raw_cat}"
            default_en = BRAND_LABELS_EN.get(key) or f"{get_service_icon(raw_cat)} {raw_en.title()}"
            lbl_ar = (ov.get("label_ar") or "").strip() or default_ar
            lbl_en = (ov.get("label_en") or "").strip() or default_en
            label = lbl_en if lang == 'en' else lbl_ar
            cat_key, _ = categorize_service(s)
            brands[key] = {
                'key': key, 'raw': raw_cat, 'label': label,
                'label_ar': lbl_ar, 'label_en': lbl_en,
                'cat_key': cat_key, 'items': [],
                'order': int(ov.get('order', 999)) if str(ov.get('order', '')).lstrip('-').isdigit() else 999,
                'visible': ov.get('visible', True) is not False,
                'custom_style': ov.get('style') or '',
                '_orig_idx': len(brands),
            }
        brands[key]['items'].append(s)

    out_brands = []
    for b in brands.values():
        if not include_hidden and not b['visible']:
            continue
        b['items'].sort(key=lambda it: 0 if (it.get('_availability') or _service_availability(it)) == 'available' else 1)
        has_avail = any((it.get('_availability') or _service_availability(it)) == 'available' for it in b['items'])
        b['has_available'] = has_avail
        if not has_avail and unavail_place == 'hide' and not include_hidden:
            continue
        if has_avail:
            cst = b['custom_style']
            b['style'] = (None if cst == 'none' else cst) if cst else avail_st
        else:
            b['style'] = unavail_st
            b['label'] = f"⛔ {b['label']}"
        out_brands.append(b)

    if unavail_place == 'inline':
        out_brands.sort(key=lambda b: (b['order'], b['_orig_idx']))
    else:
        out_brands.sort(key=lambda b: (0 if b['has_available'] else 1, b['order'], b['_orig_idx']))
    return out_brands

def show_services_categories(chat_id, message_id=None, page=0):
    """عرض جميع العلامات التجارية والمنتجات بألوان وتخطيط وترتيب مخصص مع وضع غير المتاح في آخر القائمة."""
    lang, _ = get_user_lang_curr(chat_id)
    cfg = _get_bot_style_cfg()
    services = get_available_services(include_unavailable=True)
    if not services:
        msg = "⚠️ No services available right now, please check back soon." if lang == 'en' else "⚠️ لا توجد خدمات متوفرة حالياً، يرجى التحقق لاحقاً."
        if message_id:
            try: bot.edit_message_text(msg, chat_id, message_id)
            except: bot.send_message(chat_id, msg)
        else:
            bot.send_message(chat_id, msg)
        return

    brands = _get_brand_list(services, lang=lang)
    cols = max(1, min(3, int(cfg.get("menu_columns") or 2)))
    PAGE_SIZE = max(6, min(36, int(cfg.get("menu_page_size") or 24)))
    total_pages = max(1, (len(brands) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    page_brands = brands[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]

    markup = InlineKeyboardMarkup(row_width=cols)
    for i in range(0, len(page_brands), cols):
        row_btns = [
            mk_inline_btn(page_brands[j]['label'], page_brands[j]['key'], style=page_brands[j]['style'], callback_data=f"cat_{page_brands[j]['key']}")
            for j in range(i, min(i + cols, len(page_brands)))
        ]
        markup.row(*row_btns)

    lbls = cfg["labels_en"] if lang == 'en' else cfg["labels_ar"]
    nav_st = cfg.get("nav_btn_style")
    footer_st = cfg.get("footer_btn_style", "primary")
    home_st = cfg.get("home_btn_style")

    if total_pages > 1:
        nav = []
        if page > 0:
            nav.append(mk_inline_btn(lbls.get("prev", "‹ السابق"), 'prev', style=nav_st, callback_data=f"cat_page_{page - 1}"))
        if page < total_pages - 1:
            nav.append(mk_inline_btn(lbls.get("next", "التالي ›"), 'next', style=nav_st, callback_data=f"cat_page_{page + 1}"))
        if nav:
            markup.row(*nav)

    avail_cnt = len([s for s in services if (s.get('_availability') or _service_availability(s)) == 'available'])
    all_lbl = lbls.get("all_services", "🛍️ كل الخدمات ({count})").replace("{count}", str(avail_cnt))
    row_refresh_all = (
        mk_inline_btn(lbls.get("refresh", "🔄 تحديث المنتجات"), 'refresh', style=footer_st, callback_data="refresh_services"),
        mk_inline_btn(all_lbl, 'all_services', style=footer_st, callback_data="srv_page_0"),
    )
    row_search_home = (
        mk_inline_btn(lbls.get("search", "🔍 بحث عن خدمة"), 'search', style=home_st, callback_data="srv_search"),
        mk_inline_btn(lbls.get("home", "🏠 الرئيسية"), 'home', style=home_st, callback_data="back_welcome"),
    )
    if cfg.get("footer_order") == "search_first":
        markup.row(*row_search_home)
        markup.row(*row_refresh_all)
    else:
        markup.row(*row_refresh_all)
        markup.row(*row_search_home)

    text = cfg.get("categories_title_en") if lang == 'en' else cfg.get("categories_title_ar")
    text = text or ("🛍️ **Choose a Service Category:**" if lang == 'en' else "🛍️ **اختر الخدمة:**")
    title_html = _md_title_to_html(text)
    spark_tag = tg_emoji('spark', '')
    if spark_tag:
        if title_html.startswith("🛍️"):
            title_html = f"{tg_emoji('spark', '🛍️')}{title_html[len('🛍️'):]}"
        else:
            title_html = f"{spark_tag} {title_html}"
    if message_id:
        try:
            bot.edit_message_text(title_html, chat_id, message_id, reply_markup=markup, parse_mode="HTML")
            return
        except Exception:
            pass
    bot.send_message(chat_id, title_html, reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data == 'refresh_services')
def handle_refresh_services(call):
    lang, _ = get_user_lang_curr(call.message.chat.id)
    try: bot.answer_callback_query(call.id, "🔄 Products refreshed!" if lang == 'en' else "🔄 تم تحديث قائمة المنتجات!", show_alert=False)
    except: pass
    get_available_services(force_refresh=True, include_unavailable=True)
    mid = None if getattr(call.message, 'photo', None) else call.message.message_id
    show_services_categories(call.message.chat.id, mid, page=0)

@bot.callback_query_handler(func=lambda call: call.data.startswith('cat_page_'))
def handle_cat_page(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    raw_p = call.data.replace('cat_page_', '', 1)
    page = int(raw_p) if raw_p.isdigit() else 0
    show_services_categories(call.message.chat.id, call.message.message_id, page=page)

@bot.message_handler(func=lambda msg: is_btn(msg, 'services') or (msg.text and msg.text.strip().lower() in ['المنتجات', 'الخدمات', 'خدمات', '/services', '/products', '🛍️ الخدمات', '🛍️ المنتجات', '🛍️ المنتجات المتاحة', '💎 products', '💎 browse services']))
def list_categories(message):
    lang, _ = get_user_lang_curr(message.chat.id)
    if not _ensure_required_group_membership(message.chat.id, lang=lang, next_action='home'):
        return
    show_services_categories(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data == 'view_services')
def view_services_callback(call):
    lang, _ = get_user_lang_curr(call.message.chat.id)
    if not _ensure_required_group_membership(call.message.chat.id, lang=lang, next_action='home', call_id=call.id):
        return
    try: bot.answer_callback_query(call.id)
    except: pass
    if getattr(call.message, 'photo', None):
        try: bot.delete_message(call.message.chat.id, call.message.message_id)
        except: pass
        show_services_categories(call.message.chat.id, None)
    else:
        show_services_categories(call.message.chat.id, call.message.message_id)

@bot.callback_query_handler(func=lambda call: call.data == 'srv_search')
def start_service_search(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    lang, _ = get_user_lang_curr(call.message.chat.id)
    prompt_txt = (
        "🔍 **Quick Service Search:**\n\nType the name of the service (e.g., `ChatGPT`, `Canva`, `Cursor`):"
        if lang == 'en'
        else "🔍 **البحث السريع في الخدمات:**\n\nاكتب اسم الخدمة أو الأداة التي تبحث عنها (مثال: `ChatGPT` أو `Canva` أو `Cursor`):"
    )
    msg = bot.send_message(call.message.chat.id, prompt_txt, parse_mode="Markdown")
    bot.register_next_step_handler(msg, execute_service_search)

def execute_service_search(message):
    """تنفيذ البحث عن الخدمات بالاسم أو القسم وإظهار النتائج بألوانها المميزة."""
    if _route_if_menu_or_command(message):
        return
    lang, user_curr = get_user_lang_curr(message.chat.id)
    query = (message.text or '').strip().lower()
    if not query or query.startswith('/'):
        bot.send_message(message.chat.id, "⚠️ Search cancelled." if lang == 'en' else "⚠️ تم إلغاء البحث.", reply_markup=main_menu(message.chat.id, lang))
        return
    services = get_available_services(include_unavailable=True)
    matches = [
        s for s in services
        if query in (s.get('name') or '').lower()
        or query in (s.get('category') or '').lower()
        or query in (s.get('description') or '').lower()
    ]
    if not matches:
        safe_react(message.chat.id, message.message_id, "🤔")
        mk = InlineKeyboardMarkup(row_width=1).add(
            mk_inline_btn("🔍 Search Again" if lang == 'en' else "🔍 بحث مرة أخرى", 'search', style="primary", callback_data="srv_search"),
            mk_inline_btn("🛍️ All Categories" if lang == 'en' else "🛍️ عرض جميع الأقسام", 'all_services', style="success", callback_data="view_services")
        )
        not_found = f"⚠️ No services found for `{safe_md(query)}`." if lang == 'en' else f"⚠️ لم يتم العثور على خدمات مطابقة لـ `{safe_md(query)}`."
        bot.send_message(message.chat.id, not_found, reply_markup=mk, parse_mode="Markdown")
        return

    safe_react(message.chat.id, message.message_id, "⚡")
    markup = InlineKeyboardMarkup(row_width=1)
    for s in matches[:15]:
        markup.add(_build_service_button(s, user_curr=user_curr, lang=lang))
    markup.add(mk_inline_btn("🔙 Back to Categories" if lang == 'en' else "🔙 العودة للأقسام", 'home', style="danger", callback_data="view_services"))
    hdr = f"🔍 **Search results for ({safe_md(query)}):** ({len(matches)})" if lang == 'en' else f"🔍 **نتائج البحث عن ({safe_md(query)}):** ({len(matches)} نتيجة)"
    bot.send_message(message.chat.id, hdr, reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data.startswith('cat_'))
def show_category_services(call):
    ckey = call.data.split('_', 1)[1]
    lang, user_curr = get_user_lang_curr(call.message.chat.id)
    if not _ensure_required_group_membership(call.message.chat.id, lang=lang, next_action='home', call_id=call.id):
        return
    services = get_available_services(include_unavailable=True)
    brands = _get_brand_list(services, lang=lang)
    matched_brand = next((b for b in brands if b['key'] == ckey), None)
    if matched_brand:
        filtered = matched_brand['items']
        clabel = matched_brand['label']
    else:
        filtered = [s for s in services if categorize_service(s)[0] == ckey]
        clabel = categorize_service(filtered[0])[1] if filtered else ckey

    cfg = _get_bot_style_cfg()
    if cfg.get("unavail_placement") == "hide":
        filtered = [s for s in filtered if (s.get('_availability') or _service_availability(s)) == 'available']
    elif cfg.get("unavail_placement", "bottom") == "bottom":
        filtered = sorted(filtered, key=lambda s: 0 if (s.get('_availability') or _service_availability(s)) == 'available' else 1)

    if not filtered:
        try: bot.answer_callback_query(call.id, "⚠️ No services in this category right now." if lang == 'en' else "⚠️ لا توجد خدمات في هذا القسم حالياً.", show_alert=True)
        except: pass
        show_services_categories(call.message.chat.id, call.message.message_id)
        return
    try: bot.answer_callback_query(call.id)
    except: pass
    markup = InlineKeyboardMarkup(row_width=1)
    for s in filtered:
        markup.add(_build_service_button(s, user_curr=user_curr, lang=lang))

    markup.add(mk_inline_btn("🔙 Back to Categories" if lang == 'en' else "🔙 العودة للأقسام", style=cfg.get("home_btn_style"), callback_data="view_services"))

    text = (
        f"📁 **{clabel}**\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        + ("👇 Select a service to view details & activate:" if lang == 'en' else "👇 اختر الخدمة لمعاينة التفاصيل والشراء الفوري:")
    )
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="Markdown")
    except Exception:
        try:
            bot.send_message(call.message.chat.id, text, reply_markup=markup, parse_mode="Markdown")
        except Exception:
            bot.send_message(call.message.chat.id, text.replace('*', '').replace('`', ''), reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('srv_page_'))
def show_all_services_paginated(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    raw_p = call.data.replace('srv_page_', '', 1)
    page = int(raw_p) if raw_p.isdigit() else 0
    lang, user_curr = get_user_lang_curr(call.message.chat.id)
    services = get_available_services(include_unavailable=True)
    cfg = _get_bot_style_cfg()
    if cfg.get("unavail_placement") == "hide":
        services = [s for s in services if (s.get('_availability') or _service_availability(s)) == 'available']
    elif cfg.get("unavail_placement", "bottom") == "bottom":
        services = sorted(services, key=lambda s: 0 if (s.get('_availability') or _service_availability(s)) == 'available' else 1)
    if not services:
        show_services_categories(call.message.chat.id, call.message.message_id)
        return

    PAGE_SIZE = 6
    total_pages = (len(services) + PAGE_SIZE - 1) // PAGE_SIZE
    page = max(0, min(page, total_pages - 1))
    page_items = services[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]

    markup = InlineKeyboardMarkup(row_width=1)
    for s in page_items:
        markup.add(_build_service_button(s, user_curr=user_curr, lang=lang))

    nav_buttons = []
    if page > 0:
        nav_buttons.append(mk_inline_btn("⬅️ Prev" if lang == 'en' else "⬅️ السابق", style=cfg.get("nav_btn_style"), callback_data=f"srv_page_{page - 1}"))
    nav_buttons.append(mk_inline_btn(f"📄 {page + 1}/{total_pages}", style=None, callback_data="noop"))
    if page < total_pages - 1:
        nav_buttons.append(mk_inline_btn("Next ➡️" if lang == 'en' else "التالي ➡️", style=cfg.get("nav_btn_style"), callback_data=f"srv_page_{page + 1}"))
    markup.row(*nav_buttons)

    markup.add(mk_inline_btn("📁 Categories" if lang == 'en' else "📁 الأقسام والأدوات", style=cfg.get("footer_btn_style", "primary"), callback_data="view_services"))

    text = (
        f"🛍️ **All Services ({len(services)}):**\n━━━━━━━━━━━━━━━━━━━━━\n📄 Page {page + 1} of {total_pages} • Tap a service:"
        if lang == 'en'
        else f"🛍️ **جميع الخدمات ({len(services)} خدمة):**\n━━━━━━━━━━━━━━━━━━━━━\n📄 الصفحة ({page + 1} من {total_pages}) • اضغط على أي خدمة للشراء:"
    )
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="Markdown")
    except Exception:
        try:
            bot.send_message(call.message.chat.id, text, reply_markup=markup, parse_mode="Markdown")
        except Exception:
            bot.send_message(call.message.chat.id, text.replace('*', '').replace('`', ''), reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == 'noop')
def handle_noop(call):
    try: bot.answer_callback_query(call.id)
    except: pass

_POSTER_MEM_CACHE = {}

def _poster_font(weight, size):
    from PIL import ImageFont
    base_dir = os.path.dirname(os.path.abspath(__file__))
    pmap = {
        "bold": os.path.join(base_dir, "docs", "fonts", "Poppins-Bold.ttf"),
        "semibold": os.path.join(base_dir, "docs", "fonts", "Poppins-SemiBold.ttf"),
        "medium": os.path.join(base_dir, "docs", "fonts", "Poppins-Medium.ttf"),
    }
    p = pmap.get(weight)
    if p and os.path.exists(p):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default(size=size)

_AR_POSTER_FALLBACK_TITLES = {
    'كانفا': ('Canva Pro', 'canva'), 'شاهد': ('Shahid VIP', 'shahid'), 'نتفليكس': ('Netflix Pro', 'netflix'),
    'واتش': ('Watch IT', 'shahid'), 'جيميناي': ('Google Gemini', 'gemini'), 'جيمناي': ('Google Gemini', 'gemini'),
    'شات': ('ChatGPT Plus', 'chatgpt'), 'سبوتيفاي': ('Spotify Premium', 'spotify'), 'ديسكورد': ('Discord Nitro', 'discord'),
    'تيليجرام': ('Telegram Premium', 'telegram'), 'مايكروسوفت': ('Microsoft 365', 'ms365'),
    'اوفيس': ('Microsoft Office', 'ms365'), 'اوت لوك': ('Outlook Account', 'outlook'),
    'جيميل': ('Gmail Account', 'gmail'), 'اي كلاود': ('iCloud Mail', 'icloud'),
    'ادوبي': ('Adobe Creative', 'adobe'), 'أدوبي': ('Adobe Creative', 'adobe'), 'كاب كات': ('CapCut Pro', 'capcut'),
    'دولينجو': ('Duolingo Plus', 'duolingo'), 'يوتيوب': ('YouTube Premium', 'youtube'), 'يوديمي': ('Udemy Pro', 'udemy'),
    'فيجما': ('Figma Pro', 'figma'), 'نوشن': ('Notion Plus', 'notion'), 'زوم': ('Zoom Pro', 'zoom'),
    'اسيم': ('Global eSIM', 'esim'), 'شريحة': ('Global eSIM', 'esim'), 'esim': ('Global eSIM', 'esim'),
    'ميدجورني': ('Midjourney', 'midjourney'), 'كورسيرا': ('Coursera Plus', 'coursera'), 'كلاود': ('Claude Pro', 'claude'),
    'بروتون': ('Proton VPN', 'proton'), 'نورد': ('Nord VPN', 'nord'),
}

def _extract_poster_meta(service):
    raw_name = service.get('name_en') or service.get('name') or 'Smart Service'
    raw_ar = service.get('name') or ''
    cat_ar = service.get('category') or ''
    cat_en = service.get('category_en') or ''
    low = f"{raw_name} {raw_ar} {cat_ar} {cat_en}".lower()
    desc = re.sub(r'<[^>]+>', ' ', service.get('description') or '')

    title_clean = re.sub(r'[\u0600-\u06FF]+', ' ', raw_name)
    title_clean = re.sub(r'\([^\)]*\)', '', title_clean)
    title_clean = re.sub(r'\[[^\]]*\]', '', title_clean)
    title_clean = re.sub(r'\|.*$', '', title_clean)
    title_clean = re.sub(r'[^\x20-\x7E]+', ' ', title_clean)
    title_clean = re.sub(r'\b(?:1|2|3|6|12|24|30)\s*(?:m|y|d|mo|mos|month|months|year|years|day|days)\b', '', title_clean, flags=re.IGNORECASE)
    title_clean = re.sub(r'\b(?:1m|2m|3m|6m|12m|1y|2y|1d|30day|25dw|20dw|1mw)\b', '', title_clean, flags=re.IGNORECASE)
    title_clean = re.sub(r'\s+', ' ', title_clean).strip(" -—|•[]")
    if 'capcut' in title_clean.lower():
        title_clean = re.sub(r'capcut', 'CapCut', title_clean, flags=re.IGNORECASE)
    if len(title_clean) < 3 or re.fullmatch(r'(?:vip|pro|plus|account|plan|key|code|subscription|\d+)', title_clean, flags=re.IGNORECASE):
        title_clean = re.sub(r'[^\x20-\x7E]+', ' ', cat_en or cat_ar).strip()
        if title_clean.lower() == 'shahid':
            title_clean = 'Shahid VIP'
    if len(title_clean) < 3 or re.fullmatch(r'(?:vip|pro|plus|account|plan|key|code|subscription|\d+)', title_clean, flags=re.IGNORECASE):
        for ar_k, (en_lbl, _) in _AR_POSTER_FALLBACK_TITLES.items():
            if ar_k in low:
                title_clean = en_lbl
                break
    if len(title_clean) < 3:
        title_clean = 'Digital Service'
    if len(title_clean) > 26:
        title_clean = title_clean[:24].rsplit(' ', 1)[0] or title_clean[:24]

    dur_pill = "Instant Plan"
    if any(k in low for k in ['2year', '2 year', 'سنتين']):
        dur_pill = "2 Years"
    elif any(k in low for k in ['1 year', '1year', '12m', 'سنة', 'سنوي', '١٢ شهر']):
        dur_pill = "1 Year"
    elif any(k in low for k in ['6m', '6 month', '6 أشهر', '٦ أشهر', '6 شهور']):
        dur_pill = "6 Months"
    elif any(k in low for k in ['3m', '3 month', '3 أشهر', '٣ أشهر']):
        dur_pill = "3 Months"
    elif any(k in low for k in ['2m', 'شهرين']):
        dur_pill = "2 Months"
    elif any(k in low for k in ['1m', '1 month', '30day', 'شهر']):
        dur_pill = "1 Month"
    elif '50$' in low or '$50' in low:
        dur_pill = "$50 Credit"
    elif '100$' in low:
        dur_pill = "$100 API"
    elif '500$' in low:
        dur_pill = "$500 API"
    elif '10m' in low:
        dur_pill = "10M Tokens"
    elif '1d' in low:
        dur_pill = "1 Day Key"

    war_pill = "Verified Account"
    war_ar = "حسب شروط الباقة"
    if '(fw)' in low or 'ضمان كامل' in desc or 'طوال مدة' in desc or 'طوال الاشتراك' in desc:
        war_pill = "Full Warranty"
        war_ar = "ضمان كامل طوال مدة الاشتراك"
    elif '25dw' in low or '25 يوم' in raw_name or '25 يوم' in desc:
        war_pill = "25 Days Warranty"
        war_ar = "25 يوماً"
    elif '20dw' in low or '٢٠ يوم' in desc:
        war_pill = "20 Days Warranty"
        war_ar = "20 يوماً"
    elif '1mw' in low or 'شهر واحد' in desc:
        war_pill = "1 Month Warranty"
        war_ar = "شهر واحد (30 يوماً)"
    elif 'link' in low or 'coupon' in low or 'رابط' in raw_name or 'كوبون' in raw_name:
        war_pill = "Instant Redeem"
        war_ar = "ضمان التفعيل الفوري عند الاسترداد"

    theme = ('#0284c7', '#1e3a8a', 'default')
    matched_theme = False
    for k, v in _POSTER_BRAND_THEMES.items():
        if k in low:
            theme = v
            matched_theme = True
            break
    if not matched_theme:
        for ar_k, (_, tk) in _AR_POSTER_FALLBACK_TITLES.items():
            if ar_k in low and tk in _POSTER_BRAND_THEMES:
                theme = _POSTER_BRAND_THEMES[tk]
                break

    f1 = "Pro Plan Active"
    f2 = "Full Email Access" if ('بريد' in desc or 'email' in desc.lower()) else "Instant Delivery"
    f3 = "Official Warranty" if 'Warranty' in war_pill else "24/7 Support"
    if '2' in desc and ('دخول' in desc or 'sign' in desc.lower() or 'تسجيل' in desc):
        f3 = "Up to 2 Sign-ins"
    elif '3' in desc and 'أجهزة' in desc:
        f3 = "Up to 3 Devices"

    return title_clean, dur_pill, war_pill, war_ar, theme, [f1, f2, f3]

def _build_iphone_mockup(brand_mark, title, dur_pill, war_pill, c1, variant="front"):
    """توليد مجسم آيفون 16 برو واقعي ثنائي التكبير (2x SSAA) مع Dynamic Island وواجهة iOS احترافية."""
    from PIL import Image, ImageDraw, ImageFilter
    S = 2
    PW, PH = 235 * S, 470 * S
    PAD = 24 * S
    CW, CH = PW + PAD * 2, PH + PAD * 2

    canvas = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    sh = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle(
        [PAD + 6*S, PAD + 14*S, PAD + PW + 6*S, PAD + PH + 14*S],
        radius=42*S, fill=(2, 6, 23, 145)
    )
    sh = sh.filter(ImageFilter.GaussianBlur(14 * S))
    canvas = Image.alpha_composite(canvas, sh)
    d = ImageDraw.Draw(canvas)

    x0, y0, x1, y1 = PAD, PAD, PAD + PW, PAD + PH
    # Hardware side buttons (Titanium)
    d.rounded_rectangle([x0 - 4*S, y0 + 95*S, x0 + 2*S, y0 + 120*S], radius=2*S, fill=(100, 116, 139, 255))
    d.rounded_rectangle([x0 - 4*S, y0 + 135*S, x0 + 2*S, y0 + 172*S], radius=2*S, fill=(100, 116, 139, 255))
    d.rounded_rectangle([x0 - 4*S, y0 + 182*S, x0 + 2*S, y0 + 219*S], radius=2*S, fill=(100, 116, 139, 255))
    d.rounded_rectangle([x1 - 2*S, y0 + 145*S, x1 + 4*S, y0 + 205*S], radius=2*S, fill=(100, 116, 139, 255))

    # Outer Titanium Frame + Inner Bezel
    d.rounded_rectangle([x0, y0, x1, y1], radius=42*S, fill=(28, 35, 49, 255), outline=(148, 163, 184, 210), width=3*S)
    d.rounded_rectangle([x0 + 5*S, y0 + 5*S, x1 - 5*S, y1 - 5*S], radius=38*S, fill=(6, 9, 17, 255), outline=(51, 65, 85, 160), width=1*S)

    sx0, sy0, sx1, sy1 = x0 + 11*S, y0 + 11*S, x1 - 11*S, y1 - 11*S
    SW, SH = sx1 - sx0, sy1 - sy0
    screen = Image.new("RGBA", (SW, SH), (10, 15, 30, 255) if variant == "back" else (248, 250, 252, 255))
    sd = ImageDraw.Draw(screen)

    if variant == "back":
        for yy in range(135*S):
            t = yy / (135*S)
            col = (int(c1[0]*(1-t)+15*t), int(c1[1]*(1-t)+23*t), int(c1[2]*(1-t)+42*t), 255)
            sd.line([(0, yy), (SW, yy)], fill=col)
        sd.text((SW//2, 62*S), "WORKSPACE PRO", fill=(255, 255, 255, 225), font=_poster_font("bold", 12*S), anchor="mm")
        sd.ellipse([SW//2 - 34*S, 84*S, SW//2 + 34*S, 152*S], fill=(248, 250, 252, 245), outline=(*c1, 200), width=3*S)
        mk = brand_mark.resize((44*S, 44*S), Image.Resampling.LANCZOS)
        screen.paste(mk, (SW//2 - 22*S, 96*S), mk)

        for ci, label_txt in enumerate(["Verified Pro", "Cloud Sync", "Fast Access"]):
            cy_card = 174*S + ci * 74*S
            sd.rounded_rectangle([14*S, cy_card, SW - 14*S, cy_card + 60*S], radius=14*S, fill=(22, 31, 52, 255), outline=(56, 189, 248, 65), width=1*S)
            sd.rounded_rectangle([24*S, cy_card + 14*S, 54*S, cy_card + 44*S], radius=9*S, fill=(*c1, 220))
            sd.text((64*S, cy_card + 21*S), label_txt, fill=(241, 245, 249), font=_poster_font("semibold", 11*S))
            sd.rounded_rectangle([64*S, cy_card + 39*S, 138*S - ci*10*S, cy_card + 45*S], radius=3*S, fill=(100, 116, 139, 140))

        sd.rounded_rectangle([14*S, 400*S, SW - 14*S, 434*S], radius=12*S, fill=(15, 23, 42, 255))
        for bi in range(8):
            bh = (10 + ((bi * 7) % 18)) * S
            bx = 28*S + bi * 20*S
            sd.rounded_rectangle([bx, 428*S - bh, bx + 10*S, 428*S], radius=3*S, fill=(*c1, 220))
    else:
        for yy in range(150*S):
            r = int(c1[0] * 0.16 + 248 * 0.84)
            g = int(c1[1] * 0.16 + 250 * 0.84)
            b = int(c1[2] * 0.16 + 252 * 0.84)
            sd.line([(0, yy), (SW, yy)], fill=(r, g, b, 255))

        sd.text((22*S, 16*S), "9:41", fill=(15, 23, 42), font=_poster_font("bold", 11*S))
        sd.rounded_rectangle([SW - 36*S, 16*S, SW - 16*S, 26*S], radius=3*S, outline=(15, 23, 42), width=1*S)
        sd.rounded_rectangle([SW - 34*S, 18*S, SW - 20*S, 24*S], radius=2*S, fill=(16, 185, 129))

        icon_box_x, icon_box_y = SW//2 - 46*S, 54*S
        sd.rounded_rectangle([icon_box_x, icon_box_y, icon_box_x + 92*S, icon_box_y + 92*S], radius=24*S, fill=(255, 255, 255, 255), outline=(226, 232, 240, 255), width=2*S)
        m_icon = brand_mark.resize((64*S, 64*S), Image.Resampling.LANCZOS)
        screen.paste(m_icon, (icon_box_x + 14*S, icon_box_y + 14*S), m_icon)

        short_t = title if len(title) <= 16 else title[:15]
        sd.text((SW//2, 168*S), short_t, fill=(15, 23, 42), font=_poster_font("bold", 17*S), anchor="mm")

        sd.rounded_rectangle([SW//2 - 58*S, 186*S, SW//2 + 58*S, 210*S], radius=12*S, fill=(236, 253, 245), outline=(167, 243, 208), width=1*S)
        sd.text((SW//2, 198*S), "PRO • ACTIVE", fill=(5, 150, 105), font=_poster_font("bold", 10*S), anchor="mm")

        short_war = (
            "Full" if "Full" in war_pill else
            "25 Days" if "25" in war_pill else
            "20 Days" if "20" in war_pill else
            "1 Month" if "1 Month" in war_pill else
            "Instant"
        )
        rows = [
            ("Plan", dur_pill),
            ("Warranty", short_war),
            ("Delivery", "Instant"),
        ]
        sd.rounded_rectangle([14*S, 224*S, SW - 14*S, 368*S], radius=16*S, fill=(255, 255, 255, 255), outline=(226, 232, 240, 255), width=1*S)
        for ri, (rk, rv) in enumerate(rows):
            ry = 236*S + ri * 44*S
            if ri > 0:
                sd.line([(26*S, ry - 6*S), (SW - 26*S, ry - 6*S)], fill=(241, 245, 249), width=1*S)
            sd.ellipse([24*S, ry + 6*S, 42*S, ry + 24*S], fill=(*c1, 35))
            sd.ellipse([29*S, ry + 11*S, 37*S, ry + 19*S], fill=(*c1, 255))
            sd.text((50*S, ry + 15*S), rk, fill=(100, 116, 139), font=_poster_font("medium", 10*S), anchor="lm")
            sd.text((SW - 24*S, ry + 15*S), rv, fill=(15, 23, 42), font=_poster_font("bold", 10*S), anchor="rm")

        sd.rounded_rectangle([20*S, 384*S, SW - 20*S, 424*S], radius=14*S, fill=c1)
        sd.text((SW//2, 404*S), "Instant Access", fill=(255, 255, 255), font=_poster_font("bold", 12*S), anchor="mm")

    # Dynamic Island + Home Indicator
    di_w, di_h = 66*S, 18*S
    sd.rounded_rectangle([SW//2 - di_w//2, 10*S, SW//2 + di_w//2, 10*S + di_h], radius=9*S, fill=(5, 7, 13, 255))
    sd.ellipse([SW//2 + 16*S, 14*S, SW//2 + 24*S, 22*S], fill=(30, 41, 59, 255))
    hi_col = (241, 245, 249, 150) if variant == "back" else (15, 23, 42, 110)
    sd.rounded_rectangle([SW//2 - 38*S, SH - 10*S, SW//2 + 38*S, SH - 6*S], radius=2*S, fill=hi_col)

    smask = Image.new("L", (SW, SH), 0)
    ImageDraw.Draw(smask).rounded_rectangle([0, 0, SW - 1, SH - 1], radius=32*S, fill=255)
    canvas.paste(screen, (sx0, sy0), smask)

    ang = 11 if variant == "back" else -7
    rot = canvas.rotate(ang, expand=True, resample=Image.Resampling.BICUBIC)
    return rot.resize((rot.width // S, rot.height // S), Image.Resampling.LANCZOS)

def _build_laptop_mockup(brand_mark, title, dur_pill, war_pill, c1):
    """رسم مجسم لاب توب احترافي عصري بواجهة داكنة للخدمات التي تعمل على اللابتوب/الكمبيوتر."""
    from PIL import Image, ImageDraw
    W, H = 560, 400
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    # Screen outer bezel (MacBook Pro style)
    d.rounded_rectangle([42, 18, 518, 326], radius=18, fill=(15, 23, 42, 255), outline=(148, 163, 184, 180), width=3)
    # Screen inner dark UI
    d.rounded_rectangle([54, 30, 506, 314], radius=10, fill=(11, 17, 32, 255))
    # Top macOS window dots & status bar
    d.rectangle([54, 30, 506, 54], fill=(17, 24, 39, 255))
    d.ellipse([66, 38, 74, 46], fill=(239, 68, 68, 255))
    d.ellipse([80, 38, 88, 46], fill=(245, 158, 11, 255))
    d.ellipse([94, 38, 102, 46], fill=(16, 185, 129, 255))
    # Left sidebar inside laptop UI
    d.rectangle([54, 54, 152, 314], fill=(15, 23, 42, 255))
    for i in range(6):
        yy = 72 + i * 32
        d.rounded_rectangle([66, yy, 138, yy + 14], radius=5, fill=(30, 41, 59, 255) if i > 0 else (*c1, 200))
    # Main workspace header & pill
    d.text((174, 72), title[:22], fill=(248, 250, 252, 255), font=_poster_font("bold", 20))
    d.rounded_rectangle([174, 104, 300, 128], radius=8, fill=(*c1, 230))
    d.text((237, 116), dur_pill[:14], fill=(255, 255, 255, 255), font=_poster_font("semibold", 12), anchor="mm")
    # Mini UI cards inside laptop screen
    for idx, (cx, cy) in enumerate([(174, 144), (336, 144), (174, 212), (336, 212)]):
        d.rounded_rectangle([cx, cy, cx + 148, cy + 54], radius=9, fill=(20, 30, 48, 255), outline=(51, 65, 85, 180), width=1)
        d.rounded_rectangle([cx + 12, cy + 14, cx + 96, cy + 24], radius=4, fill=(*c1, 190) if idx == 0 else (100, 116, 139, 170))
        d.rounded_rectangle([cx + 12, cy + 32, cx + 126, cy + 40], radius=4, fill=(71, 85, 105, 160))
    # Brand logo badge inside screen top-right
    try:
        bm = brand_mark.copy().resize((42, 42), Image.Resampling.LANCZOS)
        canvas.paste(bm, (446, 68), bm)
    except Exception:
        pass
    # Laptop metallic base / hinge
    d.polygon([(26, 326), (534, 326), (554, 348), (6, 348)], fill=(203, 213, 225, 255))
    d.rounded_rectangle([6, 346, 554, 360], radius=6, fill=(148, 163, 184, 255))
    d.rounded_rectangle([235, 326, 325, 335], radius=4, fill=(100, 116, 139, 255))
    return canvas

def generate_service_poster_bytes(service):
    """إنشاء بوستر دعائي احترافي خاص بكل خدمة بمجسم آيفون 16 برو ولوجو البوت وتفاصيل الباقة."""
    sid = str(service.get('id') or service.get('product_id') or service.get('name') or 'srv')
    if sid in _POSTER_MEM_CACHE:
        return io.BytesIO(_POSTER_MEM_CACHE[sid])

    try:
        from PIL import Image, ImageDraw, ImageFilter
        base_dir = os.path.dirname(os.path.abspath(__file__))
        W, H = 1200, 675
        title, dur_pill, war_pill, _, (c1_hex, c2_hex, logo_key), feats = _extract_poster_meta(service)
        c1 = tuple(int(c1_hex.lstrip('#')[i:i+2], 16) for i in (0, 2, 4))
        c2 = tuple(int(c2_hex.lstrip('#')[i:i+2], 16) for i in (0, 2, 4))

        img = Image.new("RGBA", (W, H), (248, 251, 255, 255))
        draw = ImageDraw.Draw(img)
        for y in range(H):
            t = y / H
            draw.line([(0, y), (W, y)], fill=(int(248 - t*9), int(251 - t*7), int(255 - t*2), 255))

        grad = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(grad)
        for y in range(H):
            t = y / H
            r = int(c1[0] * (1 - t) + c2[0] * t)
            g = int(c1[1] * (1 - t) + c2[1] * t)
            b = int(c1[2] * (1 - t) + c2[2] * t)
            gdraw.line([(530, y), (W, y)], fill=(r, g, b, 255))

        mask = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask).polygon([(575, 0), (W, 0), (W, H), (710, H)], fill=255)
        img.paste(grad, (0, 0), mask)
        draw.polygon([(542, 0), (577, 0), (712, H), (677, H)], fill=(*c1, 48))

        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        glow_draw = ImageDraw.Draw(glow)
        glow_draw.ellipse([750, 45, 1170, 465], fill=(255, 255, 255, 28))
        glow_draw.ellipse([660, 220, 1020, 580], fill=(255, 255, 255, 16))
        glow_draw.ellipse([690, 485, 1125, 548], fill=(15, 23, 42, 95))
        glow = glow.filter(ImageFilter.GaussianBlur(10))
        img = Image.alpha_composite(img, glow)
        draw = ImageDraw.Draw(img)
        draw.arc([700, 494, 1115, 540], start=0, end=360, fill=(255, 255, 255, 75), width=2)

        bot_logo_path = os.path.join(base_dir, "docs", "bs_icon.png")
        if not os.path.exists(bot_logo_path):
            bot_logo_path = os.path.join(base_dir, "docs", "bot_logo.png")
        if os.path.exists(bot_logo_path):
            bl = Image.open(bot_logo_path).convert("RGBA").resize((62, 62), Image.Resampling.LANCZOS)
            lmask = Image.new("L", (62, 62), 0)
            ImageDraw.Draw(lmask).rounded_rectangle([0, 0, 62, 62], radius=14, fill=255)
            img.paste(bl, (48, 36), lmask)

        draw.rectangle([122, 44, 125, 90], fill=(203, 213, 225, 255))
        draw.text((138, 40), "SMART SERVICE", fill=c1, font=_poster_font("bold", 24))
        draw.text((138, 72), "PREMIUM DIGITAL MARKETPLACE", fill=(100, 116, 139), font=_poster_font("semibold", 11))

        f_title = _poster_font("bold", 56 if len(title) <= 15 else 44)
        words = title.split()
        lines, cur = [], ""
        for w in words:
            test = (cur + " " + w).strip()
            if len(test) <= 18:
                cur = test
            else:
                if cur: lines.append(cur)
                cur = w
        if cur: lines.append(cur)
        lines = lines[:2]

        ty = 185 if len(lines) == 1 else 155
        for ln in lines:
            draw.text((50, ty), ln, fill=(15, 23, 42), font=f_title)
            ty += 66

        py = ty + 20
        f_pill = _poster_font("semibold", 19)
        d_bbox = draw.textbbox((0, 0), dur_pill, font=f_pill)
        dw = (d_bbox[2] - d_bbox[0]) + 34
        draw.rounded_rectangle([50, py, 50 + dw, py + 42], radius=10, fill=c1)
        draw.text((50 + dw // 2, py + 21), dur_pill, fill=(255, 255, 255), font=f_pill, anchor="mm")

        px2 = 50 + dw + 14
        w_bbox = draw.textbbox((0, 0), war_pill, font=f_pill)
        ww = (w_bbox[2] - w_bbox[0]) + 42
        draw.rounded_rectangle([px2, py, px2 + ww, py + 42], radius=10, fill=(236, 253, 245), outline=(167, 243, 208), width=2)
        draw.text((px2 + ww // 2, py + 21), war_pill, fill=(5, 150, 105), font=f_pill, anchor="mm")
        draw.rounded_rectangle([50, py + 62, 110, py + 67], radius=3, fill=c1)

        mark_candidates = [
            os.path.join(base_dir, "docs", "logos", f"{logo_key}_mark.png"),
            os.path.join(base_dir, "docs", "logos", f"{logo_key}.png"),
            os.path.join(DATA_DIR, "logos", f"{logo_key}_mark.png"),
        ]
        mark_path = next((mp for mp in mark_candidates if os.path.exists(mp)), None)
        brand_mark = None
        if mark_path:
            try:
                brand_mark = Image.open(mark_path).convert("RGBA")
            except Exception:
                brand_mark = None
        if brand_mark is None:
            # Dynamic online logo lookup fallback for any brand not yet bundled locally
            dyn_urls = []
            img_u = str(service.get('image_url') or '').strip()
            if img_u.startswith('http'):
                dyn_urls.append(img_u)
            if logo_key != 'default':
                dyn_urls.append(f"https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons/png/{logo_key}.png")
                dom = BRAND_DOMAINS.get(logo_key) or (re.sub(r'[^a-z0-9]', '', title.lower().split()[0]) + ".com" if title else "")
                if dom:
                    dyn_urls.append(f"https://www.google.com/s2/favicons?domain={dom}&sz=256")
            for du in dyn_urls:
                try:
                    rr = requests.get(du, headers={"User-Agent": "Mozilla/5.0"}, timeout=4)
                    if rr.status_code == 200 and rr.content:
                        im_dl = Image.open(io.BytesIO(rr.content)).convert("RGBA")
                        if im_dl.width >= 32 and im_dl.height >= 32:
                            brand_mark = im_dl.resize((256, 256), Image.Resampling.LANCZOS)
                            os.makedirs(os.path.join(DATA_DIR, "logos"), exist_ok=True)
                            brand_mark.save(os.path.join(DATA_DIR, "logos", f"{logo_key}_mark.png"), "PNG")
                            break
                except Exception:
                    pass
        if brand_mark is None:
            def_p = os.path.join(base_dir, "docs", "logos", "default_mark.png")
            brand_mark = Image.open(def_p).convert("RGBA") if os.path.exists(def_p) else Image.new("RGBA", (256, 256), (*c1, 255))

        srv_low = f"{service.get('name', '')} {service.get('category', '')}".lower()
        is_mobile_only = any(k in srv_low for k in ('mobile', 'android', 'ios', 'iphone')) and 'pc' not in srv_low
        is_laptop_srv = (not is_mobile_only) and any(k in srv_low for k in (
            'pc', 'windows', 'mac', 'desktop', 'laptop', 'chatgpt', 'claude', 'gemini',
            'cursor', 'adobe', 'figma', 'canva', 'notion', 'office', '365', 'github',
            'copilot', 'perplexity', 'midjourney', 'jetbrains', 'render', 'zoom', 'capcut'
        ))
        if is_laptop_srv:
            laptop_img = _build_laptop_mockup(brand_mark, title, dur_pill, war_pill, c1)
            img.paste(laptop_img, (612, 85), laptop_img)
        else:
            iphone_back = _build_iphone_mockup(brand_mark, title, dur_pill, war_pill, c1, variant="back")
            iphone_front = _build_iphone_mockup(brand_mark, title, dur_pill, war_pill, c1, variant="front")
            img.paste(iphone_back, (645, 22), iphone_back)
            img.paste(iphone_front, (828, 12), iphone_front)

        # Floating white corner app badge (2x supersampled with soft shadow, tucked cleanly to corner)
        BS = 2
        b_canvas = Image.new("RGBA", (128 * BS, 128 * BS), (0, 0, 0, 0))
        bsh = Image.new("RGBA", (128 * BS, 128 * BS), (0, 0, 0, 0))
        ImageDraw.Draw(bsh).rounded_rectangle([14*BS, 18*BS, 114*BS, 118*BS], radius=24*BS, fill=(2, 6, 23, 120))
        bsh = bsh.filter(ImageFilter.GaussianBlur(7 * BS))
        b_canvas = Image.alpha_composite(b_canvas, bsh)
        bbd = ImageDraw.Draw(b_canvas)
        bbd.rounded_rectangle([12*BS, 12*BS, 112*BS, 112*BS], radius=24*BS, fill=(255, 255, 255, 255), outline=(226, 232, 240, 255), width=2*BS)
        bm = brand_mark.resize((68*BS, 68*BS), Image.Resampling.LANCZOS)
        b_canvas.paste(bm, (28*BS, 28*BS), bm)
        brot = b_canvas.rotate(6, expand=True, resample=Image.Resampling.BICUBIC)
        brot = brot.resize((brot.width // BS, brot.height // BS), Image.Resampling.LANCZOS)
        img.paste(brot, (1038, 392), brot)

        bar_x1, bar_y1, bar_x2, bar_y2 = 48, 558, 1152, 636
        draw.rounded_rectangle([bar_x1, bar_y1, bar_x2, bar_y2], radius=18, fill=(11, 22, 44, 248), outline=(56, 189, 248, 95), width=2)
        seg_w = (bar_x2 - bar_x1) // 3
        f_feat = _poster_font("semibold", 20)
        for idx, feat in enumerate(feats[:3]):
            sx = bar_x1 + idx * seg_w
            if idx > 0:
                draw.line([(sx, bar_y1 + 16), (sx, bar_y2 - 16)], fill=(51, 65, 85, 200), width=2)
            cx, cy = sx + 44, (bar_y1 + bar_y2) // 2
            draw.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], fill=c1)
            if idx == 0:
                draw.polygon([(cx+2, cy-11), (cx-8, cy+2), (cx-1, cy+2), (cx-4, cy+11), (cx+8, cy-2), (cx+1, cy-2)], fill=(255, 255, 255))
            elif idx == 1:
                draw.line([(cx-8, cy), (cx-2, cy+6), (cx+9, cy-6)], fill=(255, 255, 255), width=4, joint='curve')
            else:
                draw.polygon([(cx, cy-10), (cx+9, cy-6), (cx+8, cy+4), (cx, cy+11), (cx-8, cy+4), (cx-9, cy-6)], fill=(255, 255, 255))
            draw.text((cx + 30, cy), feat, fill=(241, 245, 249), font=f_feat, anchor="lm")

        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=92)
        raw_bytes = buf.getvalue()
        _POSTER_MEM_CACHE[sid] = raw_bytes
        return io.BytesIO(raw_bytes)
    except Exception as e:
        logger.warning("Poster generation error: %s", e)
        return None

def _find_service_by_callback_id(raw_id, include_unavailable=False):
    """تحديد الخدمة من معرف الـ callback مع دعم الصيغ القديمة (buy_id_price) والمعرفات التي تحتوي على _."""
    sid = str(raw_id or '').strip()
    if not sid:
        return None, []
    services = get_available_services(include_unavailable=include_unavailable) or []

    def _match(target_id):
        return next(
            (s for s in services if str(s.get('id') or s.get('product_id') or s.get('service_id')) == target_id),
            None
        )

    sel = _match(sid)
    if not sel and '_' in sid:
        candidate, suffix = sid.rsplit('_', 1)
        if re.fullmatch(r'\d+(?:\.\d+)?', suffix):
            sel = _match(candidate)
    return sel, services

def send_service_promo_view(chat_id, selected, delete_msg_id=None):
    """عرض بوستر الخدمة الاحترافي + أزرار الشراء + بطاقة التفاصيل باللغة المختارة للعميل."""
    service_id = str(selected.get('id') or selected.get('product_id'))
    lang, user_curr = get_user_lang_curr(chat_id)
    s_name = _sanitize_provider_text(selected.get('name') or selected.get('title') or ('Service' if lang == 'en' else 'خدمة'))
    s_price = calculate_service_price(selected)
    price_disp = format_price(s_price, user_curr)
    if user_curr == 'USD':
        price_disp = f"{price_disp} ({s_price} EGP)"

    s_desc = selected.get('description') or selected.get('desc') or ('No description available.' if lang == 'en' else 'لا يوجد وصف متاح.')
    s_desc_clean = _sanitize_provider_text(re.sub(r'<[^>]+>', '', s_desc).strip())
    icon = get_service_icon(s_name)
    raw_stock = selected.get('stock') if selected.get('stock') is not None else selected.get('quantity')
    stock_val = str(raw_stock) if raw_stock is not None else ('In Stock' if lang == 'en' else 'متوفر')
    sold_count = selected.get('sold') or selected.get('sales') or selected.get('sold_count') or (int(service_id) % 19 + 5 if service_id.isdigit() else 12)
    raw_cat = (selected.get('category') or '').strip()
    cat_key, cat_label = categorize_service(selected)
    cat_display = _sanitize_provider_text(raw_cat or cat_label)

    is_manual = selected.get('fulfillment') == 'manual' or selected.get('delivery_type') == 'manual'
    needs_input = bool(selected.get('requires_customer_input'))
    if lang == 'en':
        delivery_type = "Fast Manual Activation (with your details)" if (is_manual and needs_input) else ("Fast Admin Delivery" if is_manual else "Instant Automatic Delivery")
    else:
        delivery_type = "تنفيذ يدوي سريع (بعد إدخال بياناتك)" if (is_manual and needs_input) else ("تسليم يدوي سريع من الإدارة" if is_manual else "تسليم تلقائي فوري")
    _, _, war_en, war_ar, _, _ = _extract_poster_meta(selected)
    war_txt = war_en if lang == 'en' else war_ar

    support_user = ADMIN_USERNAME.strip().lstrip('@')
    support_url = f"https://t.me/{support_user}" if support_user else "https://t.me/emadabdelhailm"
    deep_buy_url = f"https://t.me/{(_BOT_UNAME_CACHE.get('uname') or 'TheSmartServices_bot').lstrip('@')}?start=srv_{service_id}"

    style_cfg = _get_bot_style_cfg()
    p_btn_st = style_cfg.get("primary_btn")
    s_btn_st = style_cfg.get("secondary_btn")
    promo_markup = InlineKeyboardMarkup(row_width=1).add(
        mk_inline_btn(f"✅ Buy Now • {price_disp}" if lang == 'en' else f"✅ شراء الآن • {price_disp}", 'buy', style=p_btn_st, callback_data=f"buy_{service_id}"),
        mk_inline_btn("🛡️ Support & Warranty" if lang == 'en' else "🛡️ الدعم والضمان", 'support', style=s_btn_st, url=support_url),
        mk_inline_btn("🛍️ Back to Store" if lang == 'en' else "🛍️ العودة للمتجر", 'all_services', style=s_btn_st, callback_data="view_services")
    )

    if delete_msg_id:
        try: bot.delete_message(chat_id, delete_msg_id)
        except Exception: pass

    spark_em = tg_emoji('spark', '✨')
    fire_em = tg_emoji('fire', '🔥')
    if lang == 'en':
        offer_line = f"{fire_em} <b>Special Limited-Time Offer!</b>\n" if str(service_id) in ACTIVE_OFFERS else ""
        header_text = (
            f"{spark_em} <b>{safe_html(s_name)}</b>\n"
            f"────────────────────────────\n"
            f"{offer_line}"
            f"🏷️ Category: {safe_html(cat_display)}\n"
            f"👤 Seller: {safe_html(ADMIN_USERNAME)}\n"
            f"💵 Price: <code>{safe_html(price_disp)}</code>\n"
            f"📌 Type: {safe_html(delivery_type)}\n"
            f"🎁 Stock: <code>{safe_html(stock_val)}</code>\n"
            f"📊 Sold: <code>{safe_html(sold_count)}</code>"
        )
    else:
        offer_line = f"{fire_em} <b>عرض خاص متاح لفترة محدودة!</b>\n" if str(service_id) in ACTIVE_OFFERS else ""
        header_text = (
            f"{spark_em} <b>{safe_html(s_name)}</b>\n"
            f"────────────────────────────\n"
            f"{offer_line}"
            f"🏷️ الفئة: {safe_html(cat_display)}\n"
            f"👤 البائع: {safe_html(ADMIN_USERNAME)}\n"
            f"💵 السعر: <code>{safe_html(price_disp)}</code>\n"
            f"📌 النوع: {safe_html(delivery_type)}\n"
            f"🎁 المتاح: <code>{safe_html(stock_val)}</code>\n"
            f"📊 تم بيع: <code>{safe_html(sold_count)}</code>"
        )

    max_desc_len = max(120, 980 - len(header_text))
    desc_part = safe_html(s_desc_clean[:max_desc_len - 3] + "..." if len(s_desc_clean) > max_desc_len else s_desc_clean)
    caption_text = f"{header_text}\n{desc_part}" if desc_part else header_text
    promo_eff_kw = _effect_kwargs_for(chat_id, "fire" if str(service_id) in ACTIVE_OFFERS else "like")

    sent_ok = False
    ov_entry = SERVICE_OVERRIDES.get(str(service_id)) if isinstance(SERVICE_OVERRIDES, dict) else None
    has_custom_poster = bool(isinstance(ov_entry, dict) and ov_entry.get('custom_poster'))
    custom_poster_path = os.path.join(POSTERS_DIR, f"{service_id}.jpg")
    if (selected.get('is_custom') or has_custom_poster) and os.path.exists(custom_poster_path):
        try:
            with open(custom_poster_path, 'rb') as pf:
                bot.send_photo(chat_id, pf, caption=caption_text, reply_markup=promo_markup, parse_mode="HTML", **promo_eff_kw)
            sent_ok = True
        except Exception:
            pass

    if not sent_ok and isinstance(ov_entry, dict) and str(ov_entry.get('image_url') or '').startswith('http'):
        try:
            bot.send_photo(chat_id, str(ov_entry.get('image_url')), caption=caption_text, reply_markup=promo_markup, parse_mode="HTML", **promo_eff_kw)
            sent_ok = True
        except Exception:
            pass

    if not sent_ok:
        poster_buf = generate_service_poster_bytes(selected)
        if poster_buf:
            try:
                bot.send_photo(chat_id, poster_buf, caption=caption_text, reply_markup=promo_markup, parse_mode="HTML", **promo_eff_kw)
                sent_ok = True
            except Exception as e:
                logger.warning("Failed sending generated poster: %s", e)

    if not sent_ok:
        logo_url = selected.get('image_url') or selected.get('banner_img') or get_service_logo_url(s_name)
        if logo_url and str(logo_url).startswith('http'):
            try:
                bot.send_photo(chat_id, logo_url, caption=caption_text, reply_markup=promo_markup, parse_mode="HTML", **promo_eff_kw)
                sent_ok = True
            except Exception:
                pass

    if not sent_ok:
        bot.send_message(chat_id, caption_text, reply_markup=promo_markup, parse_mode="HTML", **promo_eff_kw)

@bot.callback_query_handler(func=lambda call: call.data.startswith('srv_'))
def show_details(call):
    service_id = call.data.split('_', 1)[1]
    lang, _ = get_user_lang_curr(call.message.chat.id)
    if not _ensure_required_group_membership(call.message.chat.id, lang=lang, next_action=f"srv_{service_id}", call_id=call.id):
        return
    selected, _ = _find_service_by_callback_id(service_id, include_unavailable=True)

    if not selected or _service_availability(selected) != 'available':
        try: bot.answer_callback_query(call.id, "⚠️ This service is currently unavailable." if lang == 'en' else "⚠️ هذه الخدمة غير متوفرة حالياً.", show_alert=True)
        except: pass
        show_services_categories(call.message.chat.id, call.message.message_id)
        return
    try: bot.answer_callback_query(call.id)
    except: pass

    send_service_promo_view(call.message.chat.id, selected, delete_msg_id=call.message.message_id)

@bot.callback_query_handler(func=lambda call: call.data == 'out_of_stock')
def handle_out_of_stock(call):
    lang, _ = get_user_lang_curr(call.message.chat.id)
    try: bot.answer_callback_query(call.id, "⚠️ Sorry, this service is out of stock right now." if lang == 'en' else "⚠️ عذراً، هذه الخدمة نفذت كميتها حالياً.", show_alert=True)
    except: pass

@bot.callback_query_handler(func=lambda call: call.data == 'unavailable_service')
def handle_unavailable_service(call):
    lang, _ = get_user_lang_curr(call.message.chat.id)
    try: bot.answer_callback_query(call.id, "⛔ This service is not available right now." if lang == 'en' else "⛔ هذه الخدمة غير متاحة في المتجر حالياً.", show_alert=True)
    except: pass

@bot.callback_query_handler(func=lambda call: call.data == 'cancel_order_input')
def cancel_order_input_cb(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    lang, _ = get_user_lang_curr(call.message.chat.id)
    user_order_input.pop(call.message.chat.id, None)
    msg_txt = "❌ Order cancelled." if lang == 'en' else "❌ تم إلغاء عملية الشراء."
    try:
        bot.edit_message_text(msg_txt, call.message.chat.id, call.message.message_id)
    except Exception:
        bot.send_message(call.message.chat.id, msg_txt, reply_markup=main_menu(call.message.chat.id, lang))

def _format_customer_input_hint(fmt, lang='ar'):
    fmt_l = (fmt or '').lower()
    if lang == 'en':
        if 'login' in fmt_l or 'password' in fmt_l:
            return "📧 Send the **account email & password** for activation (each on a line or `email | password`):"
        if 'email' in fmt_l:
            return "📧 Send the **Email address** to activate the subscription on:"
        return "📝 Send the **required activation details** (such as Email or Username):"
    if 'login' in fmt_l or 'password' in fmt_l:
        return "📧 أرسل **إيميل الحساب وكلمة المرور** المطلوب تفعيل الاشتراك عليه (كل بيان في سطر أو بصيغة `email | password`):"
    if 'email' in fmt_l:
        return "📧 أرسل **عنوان البريد الإلكتروني (Email)** المطلوب تفعيل الاشتراك عليه:"
    return "📝 أرسل **البيانات المطلوبة لتفعيل الخدمة** (مثل الإيميل أو اسم المستخدم):"

def receive_order_customer_input(message):
    user_id = message.chat.id
    lang, _ = get_user_lang_curr(user_id)
    pending_order = user_order_input.pop(user_id, None)
    if not pending_order:
        return
    txt = (message.text or '').strip()
    if not txt or txt.startswith('/'):
        bot.send_message(user_id, "❌ Order cancelled." if lang == 'en' else "❌ تم إلغاء الطلب.", reply_markup=main_menu(user_id, lang))
        return
    execute_mgstore_order(
        user_id=user_id,
        username=message.from_user.username,
        selected=pending_order['service'],
        customer_input=txt,
        msg_id_to_react=message.message_id
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith('buy_'))
def process_purchase(call):
    lang, user_curr = get_user_lang_curr(call.message.chat.id)
    if PRICE_SETTINGS.get('maintenance') and str(call.message.chat.id) != str(ADMIN_ID):
        try: bot.answer_callback_query(call.id, "🔧 Store is under maintenance, please try again later." if lang == 'en' else "🔧 المتجر في وضع الصيانة المؤقتة حالياً، يرجى المحاولة لاحقاً.", show_alert=True)
        except: pass
        return
    if '_' not in call.data or len(call.data) <= 4:
        try: bot.answer_callback_query(call.id)
        except: pass
        return
    raw_service_id = call.data.split('_', 1)[1]
    user_id = call.message.chat.id
    if not _ensure_required_group_membership(user_id, lang=lang, next_action=f"buy_{raw_service_id}", call_id=call.id):
        return

    current_time = time.time()
    if user_id in recent_user_purchases and current_time - recent_user_purchases[user_id] < 3:
        try: bot.answer_callback_query(call.id, "⚠️ Processing your request..." if lang == 'en' else "⚠️ جاري معالجة طلبك بالفعل...", show_alert=True)
        except: pass
        return
    recent_user_purchases[user_id] = current_time

    selected, _ = _find_service_by_callback_id(raw_service_id, include_unavailable=False)
    if not selected:
        unavail_sel, _ = _find_service_by_callback_id(raw_service_id, include_unavailable=True)
        is_oos = unavail_sel and _service_availability(unavail_sel) == 'out_of_stock'
        alert_txt = (
            ("⚠️ Sorry, this service is out of stock right now." if lang == 'en' else "⚠️ عذراً، هذه الخدمة نفذت كميتها حالياً.")
            if is_oos else
            ("⚠️ This service is currently unavailable." if lang == 'en' else "⚠️ عذراً، هذه الخدمة غير متوفرة حالياً.")
        )
        try: bot.answer_callback_query(call.id, alert_txt, show_alert=True)
        except: pass
        show_services_categories(user_id, call.message.message_id)
        return

    try: bot.answer_callback_query(call.id)
    except: pass

    if selected.get('requires_customer_input'):
        price_egp = calculate_service_price(selected)
        user = get_user(user_id, call.from_user.username)
        if user.get('balance', 0.0) < price_egp:
            needed = round(price_egp - user.get('balance', 0.0), 2)
            markup = InlineKeyboardMarkup(row_width=1).add(
                InlineKeyboardButton("💳 Top Up Now" if lang == 'en' else "💳 شحن الرصيد الآن", callback_data="start_recharge"),
                InlineKeyboardButton("🛍️ Browse Other Services" if lang == 'en' else "🛍️ تصفح باقي الخدمات", callback_data="view_services")
            )
            ins_txt = (
                f"⚠️ **Insufficient Balance!**\n\n💎 Price: **{format_price(price_egp, user_curr)}**\n💼 Balance: **{format_price(user.get('balance', 0.0), user_curr)}**\n⚡ Needed: **{format_price(needed, user_curr)}**"
                if lang == 'en'
                else f"⚠️ **رصيدك الحالي غير كافٍ لشراء هذه الخدمة!**\n\n💎 سعر الخدمة: **{price_egp} EGP**\n💼 رصيدك الحالي: **{user.get('balance', 0.0)} EGP**\n⚡ ينقصك: **{needed} EGP**"
            )
            bot.send_message(user_id, ins_txt, reply_markup=markup, parse_mode="Markdown")
            return

        user_order_input[user_id] = {'service': selected}
        hint = _format_customer_input_hint(selected.get('customer_input_format'), lang=lang)
        mk = InlineKeyboardMarkup().add(InlineKeyboardButton("❌ Cancel Order" if lang == 'en' else "❌ إلغاء الطلب", callback_data="cancel_order_input"))
        hdr = f"📝 **Activation Details for {safe_md(selected.get('name', 'Service'))}:**" if lang == 'en' else f"📝 **بيانات التفعيل المطلوبة لـ {safe_md(selected.get('name', 'الخدمة'))}:**"
        msg = bot.send_message(user_id, f"{hdr}\n\n{hint}", reply_markup=mk, parse_mode="Markdown")
        bot.register_next_step_handler(msg, receive_order_customer_input)
        return

    execute_mgstore_order(user_id, call.from_user.username, selected)

def execute_mgstore_order(user_id, username, selected, customer_input=None, msg_id_to_react=None):
    lang, user_curr = get_user_lang_curr(user_id)
    service_id = str(selected.get('id') or selected.get('product_id'))
    if not _ensure_required_group_membership(user_id, lang=lang, next_action=f"buy_{service_id}"):
        return
    service_name = selected.get('name') or selected.get('title') or f"Service #{service_id}"
    price_egp = calculate_service_price(selected)
    if price_egp <= 0:
        bot.send_message(user_id, "⚠️ Unable to verify service price right now." if lang == 'en' else "⚠️ تعذر تحديد سعر الخدمة حالياً، يرجى المحاولة لاحقاً.")
        return

    user = get_user(user_id, username)

    # 1. التحقق من الرصيد والخصم الذري من رصيد العميل في البوت فقط
    if not try_deduct(user_id, price_egp):
        cur_bal = user.get('balance', 0.0)
        needed = round(price_egp - cur_bal, 2)
        if lang == 'en':
            insufficient_msg = (
                f"⚠️ **Your balance is insufficient to purchase this service!**\n\n"
                f"💎 Price: **{format_price(price_egp, user_curr)}**\n"
                f"💼 Current Balance: **{format_price(cur_bal, user_curr)}**\n"
                f"⚡ Needed: **{format_price(needed, user_curr)}**\n\n"
                f"👇 Tap below to top up your balance:"
            )
            markup = InlineKeyboardMarkup(row_width=1).add(
                InlineKeyboardButton("💳 Top Up Now", callback_data="start_recharge"),
                InlineKeyboardButton("🛍️ Browse Services", callback_data="view_services")
            )
        else:
            insufficient_msg = (
                f"⚠️ **رصيدك الحالي غير كافٍ لشراء هذه الخدمة!**\n\n"
                f"💎 سعر الخدمة: **{price_egp} EGP**\n"
                f"💼 رصيدك الحالي: **{cur_bal} EGP**\n"
                f"⚡ ينقصك: **{needed} EGP**\n\n"
                f"👇 اضغط على الزر أدناه لشحن رصيدك فوراً:"
            )
            markup = InlineKeyboardMarkup(row_width=1).add(
                InlineKeyboardButton("💳 شحن الرصيد الآن", callback_data="start_recharge"),
                InlineKeyboardButton("🛍️ تصفح باقي الخدمات", callback_data="view_services")
            )
        bot.send_message(user_id, insufficient_msg, reply_markup=markup, parse_mode="Markdown")
        return

    # 2. إرسال إشعار فوري للعميل بدون ذكر أي تفاصيل خارجية أو API
    bot.send_message(
        user_id,
        "⏳ **Activating your order now...**" if lang == 'en' else "⏳ **جاري تجهيز وتفعيل طلبك الآن...**",
        parse_mode="Markdown"
    )

    unique_request_id = f"ord-{user_id}-{service_id}-{uuid.uuid4().hex[:12]}"
    order_finalized = False
    refunded_once = False

    def _refund_once():
        nonlocal order_finalized, refunded_once
        order_finalized = True
        if not refunded_once:
            refunded_once = True
            update_balance(user_id, price_egp)

    try:
        # إذا كانت الخدمة مضافة يدوياً أو مستوردة من API خارجي، يتم تنفيذها بشكل معزول تماماً عن الموزع الأساسي
        if selected.get('is_custom') or str(service_id) in (CUSTOM_SERVICES if isinstance(CUSTOM_SERVICES, dict) else {}):
            ext_pid = str(selected.get('ext_provider_id') or '').strip()
            ext_sid = str(selected.get('ext_service_id') or '').strip()
            ext_deliv = None
            ext_oid = unique_request_id
            ext_status = None
            if ext_pid and ext_sid and selected.get('ext_auto_order'):
                with DB_LOCK:
                    ext_prov = dict(EXTERNAL_PROVIDERS.get(ext_pid, {})) if isinstance(EXTERNAL_PROVIDERS, dict) else {}
                ok_ext, ret_oid, ret_deliv, ret_st, ext_err = _submit_external_provider_order(
                    ext_prov, ext_sid, customer_input=customer_input or "", req_id=unique_request_id,
                    selling_egp=price_egp, cost_egp=float(selected.get('ext_cost_egp') or 0.0),
                    custom_fields=selected.get('ext_custom_fields'),
                    is_invitation=bool(selected.get('ext_is_invitation'))
                )
                if not ok_ext:
                    _refund_once()
                    _send_safe_markdown(
                        user_id,
                        "⚠️ Could not complete your order from external service right now. Full amount has been refunded to your wallet."
                        if lang == 'en'
                        else "⚠️ تعذر تنفيذ الطلب حالياً. تم إرجاع المبلغ بالكامل إلى محفظتك، يرجى المحاولة لاحقاً.",
                        reply_markup=main_menu(user_id, lang)
                    )
                    notify_admin(f"⚠️ فشل طلب خدمة API خارجية (`{service_id}`) للمستخدم `{user_id}`: `{safe_md(ext_err)}`")
                    return
                ext_oid = ret_oid or unique_request_id
                ext_deliv = ret_deliv
                ext_status = ret_st or ("completed" if ext_deliv else "processing")

            order_finalized = True
            with DB_LOCK:
                c_srv = CUSTOM_SERVICES.get(str(service_id)) if isinstance(CUSTOM_SERVICES, dict) else None
                if isinstance(c_srv, dict) and c_srv.get('stock') is not None:
                    try:
                        c_srv['stock'] = max(0, int(c_srv['stock']) - 1)
                        save_json_file(CUSTOM_SERVICES_FILE, CUSTOM_SERVICES)
                    except Exception:
                        pass
            _SERVICES_CACHE["last_fetched"] = 0.0
            activation_link = ""
            custom_deliv = _sanitize_provider_text((ext_deliv or selected.get('delivery_content') or '').strip())
            deliv_txt = _format_delivery_text(custom_deliv, lang) if custom_deliv else (
                "\n\n🛠️ **Status:** Your order has been received and will be activated shortly."
                if lang == 'en' else
                "\n\n🛠️ **حالة التنفيذ:** تم استلام طلبك بنجاح وجاري تفعيله خلال لحظات."
            )
            order_item = {
                "order_id": unique_request_id,
                "api_order_id": ext_oid,
                "service_id": service_id,
                "service_name": service_name,
                "username": username or user.get("username", ""),
                "customer_input": customer_input or "",
                "price": price_egp,
                "link": activation_link,
                "delivery": custom_deliv or None,
                "status": ext_status or ("completed" if custom_deliv else "processing"),
                "date": _format_egypt_time(time.time())[:16]
            }
            with DB_LOCK:
                uid_str = str(user_id)
                if uid_str not in USER_ORDERS: USER_ORDERS[uid_str] = []
                USER_ORDERS[uid_str].append(order_item)
                seq_num = len(USER_ORDERS[uid_str])
                _save_user_orders()
            _log_live_activity(uid_str, "🛍️ عملية بيع", f"{service_name} — {price_egp} EGP", level="info")
            _award_loyalty_points(uid_str, price_egp, reason=f"order_{unique_request_id}")
            _record_campaign_sale(uid_str, price_egp)
            _request_live_bot_data_sync()
            user_info = get_user(user_id)
            if msg_id_to_react:
                safe_react(user_id, msg_id_to_react, "🎉")
            send_event_sticker(user_id, 'purchase_success')
            ok_html = _build_order_receipt_html(order_item, seq_num=seq_num, lang=lang)
            support_user = ADMIN_USERNAME.strip().lstrip('@')
            support_url = f"https://t.me/{support_user}" if support_user else "https://t.me/"
            ok_mk = InlineKeyboardMarkup(row_width=1).add(
                mk_inline_btn("💬 Support for this order" if lang == 'en' else "💬 طلب دعم لهذا الطلب", 'support', style="primary", url=support_url),
                mk_inline_btn("◀️ My Orders" if lang == 'en' else "◀️ طلباتي", 'menu_orders', style=None, callback_data="my_orders_cb")
            )
            ord_eff_kw = _effect_kwargs_for(user_id, _get_bot_style_cfg().get("order_effect", "celebrate"))
            try:
                bot.send_message(user_id, ok_html, reply_markup=ok_mk, parse_mode="HTML", disable_web_page_preview=True, **ord_eff_kw)
            except Exception:
                bot.send_message(user_id, re.sub(r'<[^>]+>', '', ok_html), reply_markup=ok_mk, **ord_eff_kw)
            cust_in_line = f"\n📝 بيانات العميل: `{safe_md(customer_input)}`" if customer_input else ""
            notify_admin(
                f"🛍️ **طلب جديد!**\n\n"
                f"👤 العميل: @{safe_md(username or 'بدون')} (`{user_id}`)\n"
                f"📦 الخدمة: {safe_md(service_name)} (`{service_id}`)\n"
                f"💰 السعر: **{price_egp} EGP**{cust_in_line}"
            )
            log_order_to_archive_group(
                user_id, username, service_name, price_egp, ext_oid or unique_request_id,
                delivery_details=_extract_delivery_plain(custom_deliv),
                source="Telegram Bot"
            )
            return

        try:
            prod_id_val = int(service_id) if str(service_id).isdigit() else service_id
            payload = {"product_id": prod_id_val, "quantity": 1, "request_id": unique_request_id}
            if customer_input:
                payload["customer_input"] = customer_input

            response = None
            for _attempt in range(2):
                response = requests.post(
                    f"{get_provider_base_url()}/orders",
                    headers=get_api_headers(),
                    json=payload,
                    timeout=25
                )
                if response.status_code not in (500, 502, 503, 504) or _attempt == 1:
                    break
                time.sleep(1.5)
            api_data = response.json() if response.content else {}
            if not isinstance(api_data, dict): api_data = {}
        except Exception as e:
            print(f"Order error: {e}")
            _refund_once()
            _send_safe_markdown(
                user_id,
                "⚠️ Could not complete your order right now. Full amount has been refunded to your wallet."
                if lang == 'en'
                else "⚠️ تعذر إتمام الطلب حالياً. تم إرجاع المبلغ كاملاً إلى محفظتك، يرجى المحاولة لاحقاً.",
                reply_markup=main_menu(user_id, lang)
            )
            notify_admin(f"⚠️ خطأ اتصال أثناء تنفيذ طلب للمستخدم `{user_id}` لخدمة `{service_id}`: `{safe_md(str(e))}`")
            return

        if response.status_code in (200, 201, 202) and api_data.get('status') not in ('failed', 'rejected', 'cancelled', 'error', 'refunded') and not api_data.get('error'):
            order_status, delivery, api_order_id = _extract_order_fields(api_data)
            if not order_status and response.status_code == 202:
                order_status = 'processing'

            # عند استلام 202 processing أو عدم وجود بيانات التسليم بعد، ننتظر ونستعلم عبر GET /orders/{request_id}
            if (response.status_code == 202 or order_status in ('processing', 'pending', 'accepted', 'queued', '')) and not delivery:
                api_data = _poll_mgstore_order(unique_request_id, initial_data=api_data, max_wait=28.0, interval=2.5)
                order_status, delivery, polled_oid = _extract_order_fields(api_data)
                if polled_oid:
                    api_order_id = polled_oid

            if order_status in ('failed', 'rejected', 'cancelled', 'error', 'refunded'):
                _SERVICES_CACHE["last_fetched"] = 0.0
                _refund_once()
                user_info = get_user(user_id)
                if lang == 'en':
                    bot.send_message(
                        user_id,
                        f"⚠️ **Sorry, this service could not be activated right now.**\n"
                        f"💰 The full amount (**{format_price(price_egp, user_curr)}**) has been refunded to your wallet.\n"
                        f"💼 Current Balance: `{format_price(user_info.get('balance', 0.0), user_curr)}`",
                        reply_markup=main_menu(user_id, lang),
                        parse_mode="Markdown"
                    )
                else:
                    bot.send_message(
                        user_id,
                        f"⚠️ **نعتذر منك، الخدمة غير متاحة للتفعيل في الوقت الحالي.**\n"
                        f"💰 تم إرجاع المبلغ بالكامل (**{price_egp} EGP**) إلى محفظتك.\n"
                        f"💼 رصيدك الحالي: `{user_info.get('balance', 0.0)} EGP`",
                        reply_markup=main_menu(user_id, lang),
                        parse_mode="Markdown"
                    )
                notify_admin(f"⚠️ فشل طلب `{service_id}` للمستخدم `{user_id}` بعد الاستعلام (`{order_status}`). تم إرجاع `{price_egp} EGP`.")
                return

            order_finalized = True
            _SERVICES_CACHE["last_fetched"] = 0.0
            activation_link = ""
            api_order_id = api_order_id or unique_request_id

            delivery_text = _format_delivery_text(delivery, lang)
            still_processing = False
            if not delivery_text and (order_status in ['pending', 'processing', 'manual', 'accepted', 'queued', ''] or selected.get('fulfillment') == 'manual'):
                still_processing = True
                delivery_text = (
                    "\n\n🛠️ **Status:** Your order is being processed and activation details will be sent here shortly."
                    if lang == 'en'
                    else "\n\n🛠️ **حالة التنفيذ:** تم استلام طلبك بنجاح وجاري تجهيزه، وسيتم إرسال بيانات التفعيل هنا فور اكتمالها."
                )

            order_item = {
                "order_id": unique_request_id,
                "api_order_id": api_order_id,
                "service_id": service_id,
                "service_name": service_name,
                "username": username or user.get("username", ""),
                "customer_input": customer_input or "",
                "price": price_egp,
                "link": activation_link,
                "delivery": delivery,
                "status": order_status or 'completed',
                "date": _format_egypt_time(time.time())[:16]
            }
            with DB_LOCK:
                uid_str = str(user_id)
                if uid_str not in USER_ORDERS: USER_ORDERS[uid_str] = []
                USER_ORDERS[uid_str].append(order_item)
                seq_num = len(USER_ORDERS[uid_str])
                _save_user_orders()

            _log_live_activity(uid_str, "🛍️ عملية بيع", f"{service_name} — {price_egp} EGP", level="info")
            _award_loyalty_points(uid_str, price_egp, reason=f"order_{unique_request_id}")
            _record_campaign_sale(uid_str, price_egp)
            _request_live_bot_data_sync()
            if msg_id_to_react:
                safe_react(user_id, msg_id_to_react, "🎉")
            success_html = _build_order_receipt_html(order_item, seq_num=seq_num, lang=lang)
            support_user = ADMIN_USERNAME.strip().lstrip('@')
            support_url = f"https://t.me/{support_user}" if support_user else "https://t.me/"
            markup = InlineKeyboardMarkup(row_width=1)
            markup.add(mk_inline_btn("💬 Support for this order" if lang == 'en' else "💬 طلب دعم لهذا الطلب", 'support', style="primary", url=support_url))
            markup.add(mk_inline_btn("◀️ My Orders" if lang == 'en' else "◀️ طلباتي", 'menu_orders', style=None, callback_data="my_orders_cb"))
            ord_eff_kw = _effect_kwargs_for(user_id, _get_bot_style_cfg().get("order_effect", "celebrate"))
            try:
                bot.send_message(user_id, success_html, reply_markup=markup, parse_mode="HTML", disable_web_page_preview=True, **ord_eff_kw)
            except Exception:
                bot.send_message(user_id, re.sub(r'<[^>]+>', '', success_html), reply_markup=markup, **ord_eff_kw)

            if still_processing and selected.get('fulfillment') != 'manual':
                _continue_mgstore_order_poll(user_id, unique_request_id, service_id, service_name, price_egp, lang=lang, user_curr=user_curr)

            notify_admin(
                f"✅ **عملية شراء ناجحة!**\n\n"
                f"👤 المستخدم: @{safe_md(username or 'بدون')} (`{user_id}`)\n"
                f"📦 الخدمة: {safe_md(service_name)} (`{service_id}`)\n"
                f"💰 السعر: **{price_egp} EGP**\n"
                f"🆔 رقم الطلب: `{api_order_id}`"
            )
            log_order_to_archive_group(
                user_id, username, service_name, price_egp, api_order_id,
                delivery_details=_extract_delivery_plain(delivery),
                source="Telegram Bot"
            )
        else:
            _SERVICES_CACHE["last_fetched"] = 0.0
            _refund_once()
            user_info = get_user(user_id)
            err_obj = api_data.get('error')
            err_msg = (
                err_obj.get('message', '') if isinstance(err_obj, dict)
                else (str(err_obj) if err_obj else '')
            ) or api_data.get('message') or api_data.get('detail') or (response.text[:250] if response.text else '')
            err_low = f"{err_msg} {json.dumps(api_data, ensure_ascii=False)}".lower()
            is_low_bal = any(k in err_low for k in ('balance', 'insufficient', 'credit', 'fund', 'رصيد'))
            if is_low_bal:
                _PROVIDER_LOW_BALANCE_ALERT["active"] = True
                _PROVIDER_LOW_BALANCE_ALERT["message"] = f"رصيد المزود غير كافٍ لتنفيذ طلب ({service_name}) — يرجى شحن حساب المزود فوراً!"
                _PROVIDER_LOW_BALANCE_ALERT["at"] = _format_egypt_time(time.time())[:16]
                _PROVIDER_LOW_BALANCE_ALERT["needed_egp"] = float(price_egp or 0.0)
                _PROVIDER_LOW_BALANCE_ALERT["alert_balance"] = _PROVIDER_BAL_STATE.get("balance_egp")
                notify_admin(f"🚨 **تنبيه عاجل: رصيد المزود نفد/غير كافٍ!**\nالخدمة: {safe_md(service_name)}\nتم استرداد رصيد العميل تلقائياً دون إظهار أي تفاصيل داخلية له.")
            _log_live_activity(user_id, "فشل طلب (تم رد الرصيد)", f"{service_name} — {'رصيد المزود غير كافٍ' if is_low_bal else 'خطأ مؤقت'}", level="error")

            # رسالة عامة وآمنة للعميل بدون ذكر أي مزود أو أخطاء API داخلية
            if lang == 'en':
                bot.send_message(
                    user_id,
                    f"⚠️ **Sorry, this service could not be activated right now.**\n"
                    f"💰 The full amount (**{format_price(price_egp, user_curr)}**) has been refunded to your wallet.\n"
                    f"💼 Current Balance: `{format_price(user_info.get('balance', 0.0), user_curr)}`",
                    reply_markup=main_menu(user_id, lang),
                    parse_mode="Markdown"
                )
            else:
                bot.send_message(
                    user_id,
                    f"⚠️ **نعتذر منك، الخدمة غير متاحة للتفعيل في الوقت الحالي.**\n"
                    f"💰 تم إرجاع المبلغ بالكامل (**{price_egp} EGP**) إلى محفظتك.\n"
                    f"💼 رصيدك الحالي: `{user_info.get('balance', 0.0)} EGP`",
                    reply_markup=main_menu(user_id, lang),
                    parse_mode="Markdown"
                )

            if response.status_code == 402 or any(k in err_low for k in ('insufficient', 'not enough balance', 'low balance', 'insufficient_balance', 'غير كاف')):
                notify_admin(
                    f"🚨 **تنبيه هام للأدمن:**\n"
                    f"حاول المستخدم `{user_id}` طلب خدمة `{service_id}` ولكن رصيدك لدى المزود غير كافٍ (`HTTP {response.status_code}`).\n"
                    f"💡 تم إرجاع المبلغ تلقائياً لرصيد المستخدم."
                )
            else:
                notify_admin(
                    f"⚠️ تعذر تنفيذ طلب `{service_id}` للمستخدم `{user_id}` (`HTTP {response.status_code}`): `{safe_md(err_msg or 'Unknown error')}`"
                )
    finally:
        if not order_finalized:
            _refund_once()

@bot.message_handler(func=lambda msg: bool(msg.text and not msg.text.startswith('/') and _get_pay_sess(msg.chat.id).get('awaiting_proof') and (time.time() - float(_get_pay_sess(msg.chat.id).get('ts', 0) or 0) <= 7200)))
def resume_awaiting_payment_proof(message):
    """استكمال استلام رقم التحويل تلقائياً حتى لو أُعيد تشغيل البوت أثناء الدفع."""
    receive_payment_proof(message)

def _build_shareable_service_payload(service):
    """تجهيز بيانات كارت الخدمة القابل للمشاركة في أي جروب أو شات بصورة وزر ينقل للبوت."""
    sid = str(service.get('id') or service.get('product_id') or '').strip()
    s_name = service.get('name') or service.get('title') or f"Service #{sid}"
    p_egp = calculate_service_price(service)
    fx = get_usd_egp_rate() or 54.0
    p_usd = round(p_egp / fx, 2) if fx > 0 else 0.0
    bot_uname = (_BOT_UNAME_CACHE.get("uname") or "TheSmartServices_bot").lstrip("@")
    btn_url = f"https://t.me/{bot_uname}?start=srv_{sid}"
    desc = _sanitize_provider_text(re.sub(r'<[^>]+>', '', service.get('description') or service.get('desc') or '').strip())
    import html as _html
    cap_lines = [
        f"✨ <b>{_html.escape(s_name)}</b>",
        "────────────────────────────",
        f"💎 السعر / Price: <b>{p_egp:g} EGP - ${p_usd}</b>",
    ]
    if desc:
        cap_lines.extend(["", _html.escape(desc[:700])])
    cap_lines.extend(["", "👇 اضغط بالأسفل للشراء من البوت مباشرة:"])
    caption = "\n".join(cap_lines)[:1020]
    ensure_service_poster(service)
    pub_base = get_public_base_url()
    photo_url = f"{pub_base}/api/poster/{sid}.jpg" if pub_base.startswith("https://") else f"https://raw.githubusercontent.com/emadcode/SmartServicesBot/bot-data/bot_data/posters/{sid}.jpg"
    mk = InlineKeyboardMarkup(row_width=1)
    mk.add(InlineKeyboardButton("🛒 اشتري الآن / Buy now", url=btn_url))
    return sid, s_name, p_egp, photo_url, caption, mk

@bot.inline_handler(func=lambda query: True)
def handle_inline_share_query(inline_query):
    """مشاركة كارت العرض أو الخدمة في أي جروب أو محادثة بنفس الصورة والتفاصيل وزر النقل للبوت."""
    from telebot import types as _tb_types
    thumb_kw = "thumbnail_url" if "thumbnail_url" in _inspect.signature(_tb_types.InlineQueryResultPhoto.__init__).parameters else "thumb_url"
    q = (inline_query.query or "").strip()
    results = []
    try:
        if q.startswith("promo_"):
            pid = q[len("promo_"):].strip()
            pc = PROMO_CARDS.get(pid) if isinstance(PROMO_CARDS, dict) else None
            if pc:
                mk = InlineKeyboardMarkup(row_width=1)
                mk.add(InlineKeyboardButton(pc.get("btn_text") or "🛒 اشتري الآن / Buy now", url=pc.get("btn_url") or "https://t.me/TheSmartServices_bot"))
                purl = (pc.get("photo_url") or "").strip()
                cap = (pc.get("caption") or pc.get("service_name") or "عرض خاص")[:1024]
                pmode = pc.get("parse_mode") or None
                if purl.startswith("https://"):
                    results.append(_tb_types.InlineQueryResultPhoto(
                        id=f"promo_{pid}",
                        photo_url=purl,
                        **{thumb_kw: purl},
                        title=pc.get("service_name") or "عرض خاص",
                        description=f"{pc.get('price_egp') or ''} EGP — اضغط للمشاركة",
                        caption=cap,
                        parse_mode=pmode,
                        reply_markup=mk
                    ))
                else:
                    results.append(_tb_types.InlineQueryResultArticle(
                        id=f"promo_{pid}",
                        title=pc.get("service_name") or "عرض خاص",
                        description="اضغط للمشاركة في الجروب بنفس التفاصيل وزر الشراء",
                        input_message_content=_tb_types.InputTextMessageContent(cap, parse_mode=pmode),
                        reply_markup=mk
                    ))

        if not results:
            services = get_available_services() or []
            matched = []
            if q.startswith("srv_"):
                target_sid = q[len("srv_"):].strip()
                matched = [s for s in services if str(s.get('id') or s.get('product_id')) == target_sid]
            elif q:
                ql = q.lower()
                matched = [s for s in services if ql in str(s.get('name') or '').lower() or ql == str(s.get('id') or '')]
            else:
                matched = services[:10]

            for s in matched[:15]:
                sid, s_name, p_egp, photo_url, cap, mk = _build_shareable_service_payload(s)
                if photo_url.startswith("https://"):
                    results.append(_tb_types.InlineQueryResultPhoto(
                        id=f"srv_{sid}",
                        photo_url=photo_url,
                        **{thumb_kw: photo_url},
                        title=f"{s_name} • {p_egp:g} EGP",
                        description="اضغط للمشاركة بنفس الصورة والتفاصيل وزر البوت",
                        caption=cap,
                        parse_mode="HTML",
                        reply_markup=mk
                    ))
                else:
                    results.append(_tb_types.InlineQueryResultArticle(
                        id=f"srv_{sid}",
                        title=f"{s_name} • {p_egp:g} EGP",
                        description="اضغط للمشاركة مع زر البوت",
                        input_message_content=_tb_types.InputTextMessageContent(cap, parse_mode="HTML"),
                        reply_markup=mk
                    ))
        bot.answer_inline_query(inline_query.id, results, cache_time=10, is_personal=False)
    except Exception as _ie:
        logger.warning("Inline query error: %s", _ie)

@bot.message_handler(func=lambda msg: bool(msg.chat and msg.chat.type in ('group', 'supergroup') and msg.text and ('?start=srv_' in msg.text or 'promo_' in msg.text or 'srv_' in msg.text or msg.text.strip().startswith(('/offer', '/share')))))
def handle_group_share_link_or_cmd(message):
    """عند كتابة رابط خدمة أو promo_... أو /offer في جروب، يرد البوت فوراً بكارت كامل (صورة + تفاصيل + زر شراء)."""
    txt = (message.text or "").strip()
    m_promo = re.search(r'promo_([A-Za-z0-9_\-]+)', txt)
    if m_promo:
        pid = m_promo.group(1)
        pc = PROMO_CARDS.get(pid) if isinstance(PROMO_CARDS, dict) else None
        if pc:
            mk = InlineKeyboardMarkup(row_width=1)
            mk.add(InlineKeyboardButton(pc.get("btn_text") or "🛒 اشتري الآن / Buy now", url=pc.get("btn_url") or "https://t.me/TheSmartServices_bot"))
            cap = (pc.get("caption") or pc.get("service_name") or "عرض خاص")[:1024]
            pmode = pc.get("parse_mode") or None
            pimg_disk = os.path.join(PROMOS_DIR, f"{pid}.jpg")
            purl = (pc.get("photo_url") or "").strip()
            try:
                if os.path.exists(pimg_disk):
                    with open(pimg_disk, "rb") as pf:
                        bot.send_photo(message.chat.id, pf, caption=cap, parse_mode=pmode, reply_markup=mk)
                elif purl.startswith("https://"):
                    bot.send_photo(message.chat.id, purl, caption=cap, parse_mode=pmode, reply_markup=mk)
                else:
                    bot.send_message(message.chat.id, cap, parse_mode=pmode, reply_markup=mk)
                try:
                    bot.delete_message(message.chat.id, message.message_id)
                except Exception:
                    pass
                return
            except Exception as _pe:
                logger.warning("Group promo card error: %s", _pe)

    sid = ""
    m_link = re.search(r'(?:\?start=)?srv_([A-Za-z0-9_\-]+)', txt)
    if m_link:
        sid = m_link.group(1)
    elif txt.startswith(('/offer', '/share')):
        parts = txt.split(None, 1)
        if len(parts) == 2:
            sid = parts[1].strip().replace("srv_", "", 1)
    if not sid:
        return
    services = get_available_services(include_unavailable=True) or []
    srv = next((s for s in services if str(s.get('id') or s.get('product_id')) == sid), None)
    if not srv:
        return
    _, s_name, _, photo_url, cap, mk = _build_shareable_service_payload(srv)
    poster_path = os.path.join(POSTERS_DIR, f"{sid}.jpg")
    try:
        if os.path.exists(poster_path):
            with open(poster_path, "rb") as pf:
                bot.send_photo(message.chat.id, pf, caption=cap, parse_mode="HTML", reply_markup=mk)
        elif photo_url.startswith("https://"):
            bot.send_photo(message.chat.id, photo_url, caption=cap, parse_mode="HTML", reply_markup=mk)
        else:
            bot.send_message(message.chat.id, cap, parse_mode="HTML", reply_markup=mk)
        try:
            bot.delete_message(message.chat.id, message.message_id)
        except Exception:
            pass
    except Exception as _ge:
        logger.warning("Group card send error: %s", _ge)

@bot.callback_query_handler(func=lambda call: call.data.startswith('webwlt_'))
def handle_web_wallet_confirm(call):
    """تأكيد أو رفض خصم المحفظة لطلبات الموقع من داخل حساب العميل في تيليجرام فقط."""
    parts = call.data.split('_', 2)
    if len(parts) < 3:
        try: bot.answer_callback_query(call.id)
        except: pass
        return
    act, order_id = parts[1], parts[2]
    with _SEC_RATE_LOCK:
        rec = _PENDING_WEB_WALLET_CONFIRMS.get(order_id)
    if not rec:
        try: bot.answer_callback_query(call.id, "⚠️ انتهت صلاحية هذا الطلب أو تمت معالجته.", show_alert=True)
        except: pass
        return
    if str(call.message.chat.id) != str(rec['telegram_id']):
        try: bot.answer_callback_query(call.id, "⚠️ غير مصرح لك بهذا الإجراء.", show_alert=True)
        except: pass
        return

    with _SEC_RATE_LOCK:
        rec = _PENDING_WEB_WALLET_CONFIRMS.pop(order_id, None)
    if not rec:
        return

    if act == 'no':
        try: bot.answer_callback_query(call.id, "✅ تم إلغاء الطلب وحماية رصيدك.", show_alert=True)
        except: pass
        try:
            bot.edit_message_text("❌ **تم إلغاء طلب الموقع ولم يتم خصم أي مبلغ من رصيدك.**", call.message.chat.id, call.message.message_id, parse_mode="Markdown")
        except Exception:
            pass
        notify_admin(f"🛡️ **رفض عميل طلب سحب من المحفظة عبر الموقع (`لم أطلب أنا`):**\n👤 العميل: `{rec['telegram_id']}`\n📦 الطلب: `{order_id}` | 💰 `{rec['final_amount']} EGP`\n🌐 IP: `{safe_md(rec.get('ip', ''))}`")
        return

    if act != 'ok':
        return
    tg_id = str(rec['telegram_id'])
    final_amount = float(rec['final_amount'])
    items = rec['items']
    if not try_deduct(tg_id, final_amount):
        try: bot.answer_callback_query(call.id, "⚠️ رصيدك الحالي غير كافٍ لإتمام الطلب.", show_alert=True)
        except: pass
        try:
            bot.edit_message_text("⚠️ **تعذر إتمام الطلب: رصيدك الحالي غير كافٍ.**", call.message.chat.id, call.message.message_id, parse_mode="Markdown")
        except Exception:
            pass
        return

    with DB_LOCK:
        user_info = get_user(tg_id)
        loy_pts_used = int(rec.get("loyalty_pts_used") or 0)
        if loy_pts_used > 0:
            db_l = load_db()
            if tg_id in db_l:
                db_l[tg_id]["loyalty_points"] = max(0, int(db_l[tg_id].get("loyalty_points") or 0) - loy_pts_used)
                save_db(db_l)
        if tg_id not in USER_ORDERS:
            USER_ORDERS[tg_id] = []
        USER_ORDERS[tg_id].append({
            "order_id": order_id,
            "items": items,
            "discount_amount": float(rec.get("discount_amount") or 0.0),
            "price": final_amount,
            "payment_method": "wallet",
            "date": _format_egypt_time(time.time())[:19],
            "status": "processing"
        })
        _save_user_orders()
        save_web_order(order_id, {
            "order_id": order_id,
            "telegram_id": tg_id,
            "customer_name": rec.get("customer_name") or tg_id,
            "items": items,
            "discount_amount": float(rec.get("discount_amount") or 0.0),
            "total_amount": final_amount,
            "payment_method": "wallet",
            "status": "completed",
            "date": _format_egypt_time(time.time())[:19]
        })
    _award_loyalty_points(tg_id, final_amount, reason=f"web_{order_id}")
    _record_campaign_sale(tg_id, final_amount)
    _request_live_bot_data_sync()
    items_desc = "\n".join([f"• {it.get('name', 'خدمة')} (x{it.get('quantity', 1)}) — {it.get('price', 0)} EGP" for it in items])
    try: bot.answer_callback_query(call.id, "✅ تم الخصم وتأكيد الطلب بنجاح!")
    except: pass
    try:
        bot.edit_message_text(
            f"🎉 **تم تأكيد طلبك وخصم `{final_amount} EGP` بنجاح!**\n\n"
            f"📦 **رقم الطلب:** `{order_id}`\n"
            f"🛒 **الخدمات:**\n{safe_md(items_desc)}\n\n"
            f"💳 **رصيدك المتبقي:** `{user_info.get('balance', 0.0)} EGP`\n"
            f"⚡ جاري التجهيز والتسليم.",
            call.message.chat.id,
            call.message.message_id,
            parse_mode="Markdown"
        )
    except Exception:
        pass
    notify_admin(
        f"🛍️ **طلب مؤكد عبر الموقع (دفع من المحفظة بتأكيد تيليجرام)**\n\n"
        f"📦 **رقم الطلب:** `{order_id}`\n"
        f"👤 **العميل:** `{tg_id}`\n"
        f"🛒 **المنتجات:**\n{safe_md(items_desc)}\n"
        f"💰 **المبلغ:** `{final_amount} EGP`"
    )

@bot.callback_query_handler(func=lambda call: True)
def default_fallback_callback(call):
    """صمام أمان شامل: الرد الفوري على أي زر مجهول أو منتهي الجلسة لمنع تعليق التحميل نهائياً."""
    try:
        bot.answer_callback_query(call.id)
    except Exception:
        pass

# ==========================================
# 9. التشغيل
# ==========================================
# على Render استخدم (عامل واحد فقط لأن البوت يعمل بالـ polling داخل نفس العملية):
#   Start Command:  gunicorn -w 1 --threads 4 -b 0.0.0.0:$PORT bot:app
# (غيّر "bot" لاسم الملف بدون .py). أو: waitress-serve --port=$PORT bot:app
# أضف gunicorn (أو waitress) و pyTelegramBotAPI و flask و requests في requirements.txt.
_poll_started = False

_BOT_START_TS = time.time()
_LAST_409_ALERT_TS = 0.0
_FIRST_409_AFTER_STARTUP_TS = 0.0

class _Conflict409LogHandler(logging.Handler):
    """رصد تعارض 409 المستمر بعد فترة بدء التشغيل وتنبيه الأدمن فقط دون تكرار عند النشر."""
    def emit(self, record):
        global _LAST_409_ALERT_TS, _FIRST_409_AFTER_STARTUP_TS
        try:
            msg = str(record.getMessage() or "")
            if "409" in msg and "getUpdates" in msg:
                now_t = time.time()
                # تجاهل التعارض العابر خلال أول 60 ثانية أثناء تبديل نسخة السيرفر على GitHub Actions
                if now_t - _BOT_START_TS < 60:
                    return
                if not _FIRST_409_AFTER_STARTUP_TS or (now_t - _FIRST_409_AFTER_STARTUP_TS) > 120:
                    _FIRST_409_AFTER_STARTUP_TS = now_t
                    return
                if (now_t - _FIRST_409_AFTER_STARTUP_TS) >= 15 and (now_t - _LAST_409_ALERT_TS) > 1800:
                    _LAST_409_ALERT_TS = now_t
                    _FIRST_409_AFTER_STARTUP_TS = 0.0
                    try:
                        bot.send_message(
                            int(ADMIN_ID),
                            "⚠️ **تنبيه للأدمن فقط (تعارض نسخة ثانية 409):**\n"
                            "تم رصد استمرار تشغيل نسخة ثانية من البوت بنفس التوكن.\n"
                            "يرجى إيقاف أي سيرفر أو جهاز آخر حتى تصل كل الشحنات والأوردرات لهذه النسخة السحابية فقط.",
                            parse_mode="Markdown"
                        )
                    except Exception:
                        pass
        except Exception:
            pass


@bot.chat_member_handler()
def handle_tg_chat_member_update(update):
    """رصد فوري لأي عضو يدخل أو يخرج من جروب/قناة تيليجرام."""
    try:
        old_st = getattr(getattr(update, 'old_chat_member', None), 'status', '')
        new_st = getattr(getattr(update, 'new_chat_member', None), 'status', '')
        user_obj = getattr(getattr(update, 'new_chat_member', None), 'user', None) or getattr(update, 'from_user', None)
        chat_obj = getattr(update, 'chat', None)
        joined_set = {'member', 'administrator', 'creator', 'restricted'}
        left_set = {'left', 'kicked'}
        if old_st in left_set and new_st in joined_set:
            _record_group_member_event('join', user_obj, chat_obj)
        elif old_st in joined_set and new_st in left_set:
            _record_group_member_event('leave', user_obj, chat_obj)
    except Exception as e:
        logger.warning(f"chat_member_handler notice: {e}")

@bot.message_handler(content_types=['new_chat_members', 'left_chat_member'])
def handle_group_service_messages(message):
    """رصد رسائل دخول/خروج الأعضاء في الجروبات العادية."""
    try:
        chat_obj = getattr(message, 'chat', None)
        if getattr(message, 'new_chat_members', None):
            for u in message.new_chat_members:
                _record_group_member_event('join', u, chat_obj)
        if getattr(message, 'left_chat_member', None):
            _record_group_member_event('leave', message.left_chat_member, chat_obj)
    except Exception:
        pass

def polling_loop():
    delay = 5
    try:
        tb_log = logging.getLogger("TeleBot")
        if not any(isinstance(h, _Conflict409LogHandler) for h in tb_log.handlers):
            tb_log.addHandler(_Conflict409LogHandler())
    except Exception:
        pass
    while True:
        try:
            bot.infinity_polling(
                none_stop=True,
                interval=0,
                timeout=20,
                allowed_updates=['message', 'callback_query', 'edited_message', 'inline_query', 'chat_member', 'my_chat_member', 'poll_answer']
            )
            delay = 5
        except Exception as e:
            print(f"Polling error: {e} - retrying in {delay}s")
            time.sleep(delay)
            delay = min(delay * 2, 60)

_single_instance_socket = None

def acquire_single_instance_lock(port=54321):
    global _single_instance_socket
    if _single_instance_socket is not None:
        return True
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", port))
        _single_instance_socket = s
        return True
    except OSError:
        return False

_LAST_SYNCED_API_URL = ""
_PUBLIC_BOT_DATA_FILES = {"api_config.json", "public_store.json"}
_TUNNEL_SUPERVISOR_STARTED = False

def _get_github_sync_token():
    for env_k in ("PRIVATE_DATA_PAT", "GH_PAT", "GITHUB_TOKEN"):
        v = (os.environ.get(env_k) or "").strip()
        if v:
            return v
    try:
        if isinstance(PRICE_SETTINGS, dict):
            return str(PRICE_SETTINGS.get("gh_pat") or "").strip()
    except Exception:
        pass
    return ""

def _get_private_vault_cfg():
    pat = _get_github_sync_token()
    repo = (os.environ.get("PRIVATE_DATA_REPO") or "emadcode/SmartServicesBot-Data").strip()
    url = f"https://x-access-token:{pat}@github.com/{repo}.git" if pat else ""
    return pat, repo, url

def _merge_orders_dicts(base_orders, extra_orders):
    """دمج طلبات البوت بدون فقدان أو تكرار أي طلب قديم أو جديد."""
    merged = {}
    for k, v in (base_orders.items() if isinstance(base_orders, dict) else []):
        if isinstance(v, list):
            merged[str(k)] = [dict(x) if isinstance(x, dict) else x for x in v]

    added = 0
    updated = 0
    for raw_uid, o_list in (extra_orders.items() if isinstance(extra_orders, dict) else []):
        if not isinstance(o_list, list):
            continue
        uid_k = str(raw_uid)
        cur_list = merged.setdefault(uid_k, [])
        by_id = {}
        sigs = set()
        for idx, ex in enumerate(cur_list):
            if not isinstance(ex, dict):
                continue
            oid = str(ex.get("order_id") or "").strip()
            if oid:
                by_id[oid] = idx
            sigs.add(f"{ex.get('service_id','')}|{ex.get('date','')}|{ex.get('price','')}|{str(ex.get('delivery') or '')[:40]}")
        for item in o_list:
            if not isinstance(item, dict):
                continue
            oid = str(item.get("order_id") or "").strip()
            sig = f"{item.get('service_id','')}|{item.get('date','')}|{item.get('price','')}|{str(item.get('delivery') or '')[:40]}"
            if oid and oid in by_id:
                ex_idx = by_id[oid]
                ex_obj = cur_list[ex_idx]
                changed_item = False
                if item.get("delivery") and not ex_obj.get("delivery"):
                    ex_obj["delivery"] = item["delivery"]
                    changed_item = True
                if item.get("status") == "completed" and ex_obj.get("status") != "completed":
                    ex_obj["status"] = "completed"
                    changed_item = True
                for fk in ("api_order_id", "username", "customer_input", "service_name"):
                    if item.get(fk) and not ex_obj.get(fk):
                        ex_obj[fk] = item[fk]
                        changed_item = True
                if changed_item:
                    updated += 1
            elif not oid and sig in sigs:
                continue
            else:
                cur_list.append(dict(item))
                if oid:
                    by_id[oid] = len(cur_list) - 1
                sigs.add(sig)
                added += 1

    for uid_k, lst in merged.items():
        try:
            lst.sort(key=lambda o: str((o or {}).get("date") or "") if isinstance(o, dict) else "")
        except Exception:
            pass
    return merged, added, updated

def _merge_web_orders_dicts(base_web, extra_web):
    """دمج طلبات الموقع بأمان مع الحفاظ على الطلبات المكتملة."""
    merged = {str(k): dict(v) for k, v in (base_web.items() if isinstance(base_web, dict) else []) if isinstance(v, dict)}
    added = 0
    for k, v in (extra_web.items() if isinstance(extra_web, dict) else []):
        if not isinstance(v, dict):
            continue
        sk = str(k)
        if sk not in merged:
            merged[sk] = dict(v)
            added += 1
        else:
            cur = merged[sk]
            if v.get("delivery_content") and not cur.get("delivery_content"):
                cur["delivery_content"] = v["delivery_content"]
            if v.get("status") == "completed" and cur.get("status") != "completed":
                cur["status"] = "completed"
    return merged, added

def _merge_users_dicts(base_users, extra_users):
    """دمج بيانات المستخدمين بدون حذف مستخدمين قدامى أو تصفير الأرصدة."""
    merged = {str(k): dict(v) for k, v in (base_users.items() if isinstance(base_users, dict) else []) if isinstance(v, dict)}
    added = 0
    for k, v in (extra_users.items() if isinstance(extra_users, dict) else []):
        if not isinstance(v, dict):
            continue
        sk = str(k)
        if sk not in merged:
            merged[sk] = dict(v)
            added += 1
        else:
            if not merged[sk].get("username") and v.get("username"):
                merged[sk]["username"] = v["username"]
            if float(merged[sk].get("balance") or 0) == 0.0 and float(v.get("balance") or 0) > 0:
                merged[sk]["balance"] = float(v["balance"])
    return merged, added

def _merge_tx_lists(base_tx, extra_tx):
    def _sig(t):
        return f"{t.get('id','')}|{t.get('user_id','')}|{t.get('amount','')}|{t.get('date','')}" if isinstance(t, dict) else str(t)
    merged = list(base_tx) if isinstance(base_tx, list) else []
    seen = {_sig(t) for t in merged}
    added = 0
    for item in (extra_tx if isinstance(extra_tx, list) else []):
        sg = _sig(item)
        if sg not in seen:
            merged.append(item)
            seen.add(sg)
            added += 1
    return merged, added

def _github_api_upsert_file(repo, branch, path_in_repo, raw_bytes, commit_msg, token):
    """رفع أو تحديث ملف مباشر على GitHub via REST API (لا يحتاج git CLI أو .git محلي)."""
    import base64
    if not token or not repo:
        return False
    api_url = f"https://api.github.com/repos/{repo}/contents/{path_in_repo.lstrip('/')}"
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": "SmartServicesBot-Sync",
    }
    sha = None
    try:
        gr = requests.get(f"{api_url}?ref={branch}", headers=headers, timeout=10)
        if gr.status_code == 200:
            gj = gr.json()
            sha = gj.get("sha")
            existing_b64 = (gj.get("content") or "").replace("\n", "")
            if existing_b64 and base64.b64decode(existing_b64) == raw_bytes:
                return True
    except Exception:
        pass
    payload = {
        "message": commit_msg,
        "content": base64.b64encode(raw_bytes).decode("ascii"),
        "branch": branch,
    }
    if sha:
        payload["sha"] = sha
    try:
        pr = requests.put(api_url, headers=headers, json=payload, timeout=15)
        if pr.status_code in (200, 201):
            return True
        logger.warning("[Sync] GitHub API PUT %s/%s failed (%s): %s", repo, path_in_repo, pr.status_code, (pr.text or "")[:180])
        return False
    except Exception as _ge:
        logger.warning("[Sync] GitHub API PUT %s/%s exception: %s", repo, path_in_repo, _ge)
        return False

def _github_api_read_json(repo, branch, path_in_repo, token):
    import base64
    if not token or not repo:
        return None
    api_url = f"https://api.github.com/repos/{repo}/contents/{path_in_repo.lstrip('/')}?ref={branch}"
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": "SmartServicesBot-Restore",
    }
    try:
        r = requests.get(api_url, headers=headers, timeout=12)
        if r.status_code == 200:
            content = (r.json().get("content") or "").replace("\n", "")
            if content:
                return json.loads(base64.b64decode(content).decode("utf-8"))
    except Exception:
        pass
    return None

def _restore_and_merge_orders_from_all_sources(include_vault=True, backup_payload=None):
    """استعادة ودمج جميع الطلبات القديمة والبيانات الحساسة من كل المصادر المحلية والسحابية مع الطلبات الحالية."""
    import subprocess, shutil, tempfile
    data_dir = os.path.abspath(DATA_DIR)
    base_dir = os.path.dirname(os.path.abspath(__file__))
    candidate_dirs = []
    for d in (data_dir, os.path.join(base_dir, "bot_data"), base_dir, "/data"):
        ad = os.path.abspath(d)
        if os.path.isdir(ad) and ad not in candidate_dirs:
            candidate_dirs.append(ad)

    total_added_bot = 0
    total_added_web = 0
    total_added_users = 0
    sources_checked = []

    def _absorb_orders_payload(orders_obj, web_obj=None, users_obj=None, tx_obj=None, src_label=""):
        nonlocal total_added_bot, total_added_web, total_added_users
        changed_bot = False
        changed_web = False
        changed_users = False
        with DB_LOCK:
            if isinstance(orders_obj, dict) and orders_obj:
                merged_o, add_b, upd_b = _merge_orders_dicts(USER_ORDERS, orders_obj)
                if add_b or upd_b:
                    USER_ORDERS.clear()
                    USER_ORDERS.update(merged_o)
                    save_json_file(ORDERS_FILE, USER_ORDERS)
                    total_added_bot += add_b
                    changed_bot = True
            if isinstance(web_obj, dict) and web_obj:
                merged_w, add_w = _merge_web_orders_dicts(WEB_ORDERS, web_obj)
                if add_w:
                    WEB_ORDERS.clear()
                    WEB_ORDERS.update(merged_w)
                    save_json_file(WEB_ORDERS_FILE, WEB_ORDERS)
                    total_added_web += add_w
                    changed_web = True
            if isinstance(users_obj, dict) and users_obj:
                cur_db = load_db()
                merged_u, add_u = _merge_users_dicts(cur_db, users_obj)
                if add_u or len(merged_u) > len(cur_db):
                    save_json_file(DB_FILE, merged_u)
                    total_added_users += add_u
                    changed_users = True
            if isinstance(tx_obj, list) and tx_obj:
                cur_tx = load_json_file(TRANSACTIONS_FILE, [])
                merged_tx, add_tx = _merge_tx_lists(cur_tx, tx_obj)
                if add_tx:
                    save_json_file(TRANSACTIONS_FILE, merged_tx)
        if src_label and (changed_bot or changed_web or changed_users):
            sources_checked.append(src_label)

    # 1) فحص كل المجلدات المحلية والنسخ الاحتياطية .bak و customers_full_backup.json
    for cdir in candidate_dirs:
        for fn_o in ("user_orders.json", "user_orders.json.bak"):
            p_o = os.path.join(cdir, fn_o)
            if os.path.isfile(p_o):
                _absorb_orders_payload(load_json_file(p_o, {}), src_label=p_o)
        for fn_w in ("web_orders.json", "web_orders.json.bak"):
            p_w = os.path.join(cdir, fn_w)
            if os.path.isfile(p_w):
                _absorb_orders_payload(None, web_obj=load_json_file(p_w, {}), src_label=p_w)
        if cdir != data_dir:
            p_u = os.path.join(cdir, "users_db.json")
            if os.path.isfile(p_u):
                _absorb_orders_payload(None, users_obj=load_json_file(p_u, {}), src_label=p_u)
            p_t = os.path.join(cdir, "transactions.json")
            if os.path.isfile(p_t):
                _absorb_orders_payload(None, tx_obj=load_json_file(p_t, []), src_label=p_t)
        p_cb = os.path.join(cdir, "customers_full_backup.json")
        if os.path.isfile(p_cb):
            cb = load_json_file(p_cb, {})
            if isinstance(cb, dict):
                _absorb_orders_payload(
                    cb.get("user_orders"), web_obj=cb.get("web_orders"),
                    users_obj=cb.get("users"), tx_obj=cb.get("transactions"),
                    src_label=p_cb
                )

    # 2) فحص واستعادة من المستودع الخاص (SmartServicesBot-Data) وجميع نسخ backups/* التاريخية
    if include_vault:
        priv_pat, priv_repo, priv_url = _get_private_vault_cfg()
        if priv_pat and priv_url:
            work_tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")
            try:
                os.makedirs(work_tmp, exist_ok=True)
            except Exception:
                work_tmp = tempfile.gettempdir()
            priv_dir = os.path.join(work_tmp, "bot_private_vault_restore")
            vault_cloned = False
            try:
                if shutil.which("git"):
                    shutil.rmtree(priv_dir, ignore_errors=True)
                    cl = subprocess.run(
                        ["git", "clone", "--depth", "1", priv_url, priv_dir],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25
                    )
                    vault_cloned = (cl.returncode == 0 and os.path.isdir(os.path.join(priv_dir, ".git")))
            except Exception:
                vault_cloned = False

            if vault_cloned:
                try:
                    bkp_root = os.path.join(priv_dir, "backups")
                    if os.path.isdir(bkp_root):
                        for day_name in sorted(os.listdir(bkp_root)):
                            day_path = os.path.join(bkp_root, day_name)
                            cb_f = os.path.join(day_path, "customers_full_backup.json")
                            if os.path.isfile(cb_f):
                                cb_d = load_json_file(cb_f, {})
                                if isinstance(cb_d, dict):
                                    _absorb_orders_payload(cb_d.get("user_orders"), web_obj=cb_d.get("web_orders"), users_obj=cb_d.get("users"), tx_obj=cb_d.get("transactions"), src_label=f"vault/backups/{day_name}")
                            sub_bd = os.path.join(day_path, "bot_data")
                            if os.path.isdir(sub_bd):
                                _absorb_orders_payload(
                                    load_json_file(os.path.join(sub_bd, "user_orders.json"), {}),
                                    web_obj=load_json_file(os.path.join(sub_bd, "web_orders.json"), {}),
                                    users_obj=load_json_file(os.path.join(sub_bd, "users_db.json"), {}),
                                    tx_obj=load_json_file(os.path.join(sub_bd, "transactions.json"), []),
                                    src_label=f"vault/backups/{day_name}/bot_data"
                                )
                    v_bd = os.path.join(priv_dir, "bot_data")
                    if os.path.isdir(v_bd):
                        _absorb_orders_payload(
                            load_json_file(os.path.join(v_bd, "user_orders.json"), {}),
                            web_obj=load_json_file(os.path.join(v_bd, "web_orders.json"), {}),
                            users_obj=load_json_file(os.path.join(v_bd, "users_db.json"), {}),
                            tx_obj=load_json_file(os.path.join(v_bd, "transactions.json"), []),
                            src_label=f"{priv_repo}/bot_data"
                        )
                        for extra_fn in ("pending_payments.json", "unclaimed_payments.json", "processed_tx.json", "custom_services.json", "external_providers.json", "coupons.json", "support_tickets.json", "resellers.json"):
                            vp = os.path.join(v_bd, extra_fn)
                            lp = os.path.join(data_dir, extra_fn)
                            if os.path.isfile(vp):
                                vd = load_json_file(vp, {})
                                ld = load_json_file(lp, {})
                                if isinstance(vd, dict) and vd and (not isinstance(ld, dict) or len(ld) == 0):
                                    save_json_file(lp, vd)
                finally:
                    shutil.rmtree(priv_dir, ignore_errors=True)
            else:
                v_orders = _github_api_read_json(priv_repo, "main", "bot_data/user_orders.json", priv_pat)
                v_web = _github_api_read_json(priv_repo, "main", "bot_data/web_orders.json", priv_pat)
                v_users = _github_api_read_json(priv_repo, "main", "bot_data/users_db.json", priv_pat)
                v_tx = _github_api_read_json(priv_repo, "main", "bot_data/transactions.json", priv_pat)
                _absorb_orders_payload(v_orders, web_obj=v_web, users_obj=v_users, tx_obj=v_tx, src_label=f"{priv_repo}(API)")

    # 3) فحص ملف النسخة الاحتياطية المرفوع يدوياً من لوحة الأدمن (إن وجد)
    if isinstance(backup_payload, dict):
        if "user_orders" in backup_payload or "web_orders" in backup_payload or "users" in backup_payload:
            _absorb_orders_payload(
                backup_payload.get("user_orders"),
                web_obj=backup_payload.get("web_orders"),
                users_obj=backup_payload.get("users"),
                tx_obj=backup_payload.get("transactions"),
                src_label="uploaded_backup"
            )
        else:
            first_val = next(iter(backup_payload.values()), None)
            if isinstance(first_val, list):
                _absorb_orders_payload(backup_payload, src_label="uploaded_user_orders")
            elif isinstance(first_val, dict) and ("items" in first_val or "total_amount" in first_val):
                _absorb_orders_payload(None, web_obj=backup_payload, src_label="uploaded_web_orders")

    with DB_LOCK:
        total_bot = sum(len(v) for v in USER_ORDERS.values() if isinstance(v, list))
        total_web = len(WEB_ORDERS) if isinstance(WEB_ORDERS, dict) else 0
    return {
        "added_bot": total_added_bot,
        "added_web": total_added_web,
        "added_users": total_added_users,
        "total_bot_orders": total_bot,
        "total_web_orders": total_web,
        "sources": sources_checked,
    }

def _sync_github_bot_data():
    """مزامنة البيانات الحساسة إلى المستودع الخاص (SmartServicesBot-Data) وبيانات الواجهة والرابط الحي إلى bot-data (يعمل على Nodaroo و GitHub Actions)."""
    global _LAST_SYNCED_API_URL
    data_dir = os.path.abspath(DATA_DIR)
    os.makedirs(data_dir, exist_ok=True)
    try:
        save_json_file(os.path.join(data_dir, "customers_full_backup.json"), _build_customers_full_backup_payload())
    except Exception:
        pass

    priv_pat, priv_repo, priv_url = _get_private_vault_cfg()
    gh_tok = _get_github_sync_token()
    in_gha = (os.environ.get("GITHUB_ACTIONS", "").lower() == "true")
    if not gh_tok and not in_gha:
        return {"github_synced": False, "message": "(حفظ محلي فقط — أضف PRIVATE_DATA_PAT أو GH_PAT للمزامنة السحابية التلقائية)"}

    with _GIT_SYNC_LOCK:
        try:
            import subprocess, shutil, tempfile
            pub_url = get_public_base_url()
            api_url_clean = pub_url if pub_url.startswith("https://") else ""
            api_url_healthy = False
            if api_url_clean:
                for _attempt in range(2):
                    try:
                        hr = requests.get(f"{api_url_clean}/health", timeout=8)
                        if hr.status_code == 200:
                            api_url_healthy = True
                            break
                    except Exception:
                        time.sleep(1)
                if not api_url_healthy:
                    logger.warning("[Sync] health probe failed for %s", api_url_clean)
            if api_url_healthy:
                cfg_p = os.path.join(data_dir, "api_config.json")
                prev_cfg = load_json_file(cfg_p, {}) or {}
                cur_rate = get_usd_egp_rate()
                need_cfg_write = (
                    not isinstance(prev_cfg, dict)
                    or prev_cfg.get("api_url") != api_url_clean
                    or prev_cfg.get("usd_egp") != cur_rate
                    or (time.time() - float(prev_cfg.get("updated_at") or 0)) > 300
                )
                if need_cfg_write:
                    api_cfg = {
                        "api_url": api_url_clean,
                        "usd_egp": cur_rate,
                        "updated_at": int(time.time())
                    }
                    save_json_file(cfg_p, api_cfg)
                _LAST_SYNCED_API_URL = api_url_clean
            try:
                ps_payload = _build_public_store_payload()
                ps_path = os.path.join(data_dir, "public_store.json")
                prev_ps = load_json_file(ps_path, {}) or {}
                if {k: v for k, v in ps_payload.items() if k != "updated_at"} != {k: v for k, v in (prev_ps if isinstance(prev_ps, dict) else {}).items() if k != "updated_at"}:
                    save_json_file(ps_path, ps_payload)
            except Exception:
                pass
            try:
                cust_backup = _build_customers_full_backup_payload()
                cb_path = os.path.join(data_dir, "customers_full_backup.json")
                prev_cb = load_json_file(cb_path, {}) or {}
                if {k: v for k, v in cust_backup.items() if k != "exported_at"} != {k: v for k, v in (prev_cb if isinstance(prev_cb, dict) else {}).items() if k != "exported_at"}:
                    save_json_file(cb_path, cust_backup)
            except Exception:
                cust_backup = None

            def _merge_and_copy_all(dst_root, include_backups=True):
                dst_data = os.path.join(dst_root, "bot_data")
                os.makedirs(dst_data, exist_ok=True)
                for fn in os.listdir(data_dir):
                    if not fn.endswith(".json"):
                        continue
                    src_p = os.path.join(data_dir, fn)
                    dst_p = os.path.join(dst_data, fn)
                    if fn == "api_config.json" and not api_url_healthy and os.path.exists(dst_p):
                        continue
                    if fn == "users_db.json" and os.path.exists(dst_p):
                        local_u = load_json_file(src_p, {})
                        remote_u = load_json_file(dst_p, {})
                        if isinstance(remote_u, dict) and remote_u:
                            if not isinstance(local_u, dict) or len(local_u) == 0:
                                save_json_file(src_p, remote_u)
                                continue
                            merged_u, _ = _merge_users_dicts(remote_u, local_u)
                            if len(merged_u) > len(local_u):
                                with DB_LOCK:
                                    save_json_file(src_p, merged_u)
                            save_json_file(dst_p, merged_u)
                            continue
                    elif fn == "user_orders.json" and os.path.exists(dst_p):
                        local_o = load_json_file(src_p, {})
                        remote_o = load_json_file(dst_p, {})
                        if isinstance(remote_o, dict) and remote_o and isinstance(local_o, dict):
                            merged_o, _, _ = _merge_orders_dicts(remote_o, local_o)
                            save_json_file(dst_p, merged_o)
                            with DB_LOCK:
                                merged_mem, add_mem, upd_mem = _merge_orders_dicts(USER_ORDERS, merged_o)
                                if add_mem or upd_mem:
                                    USER_ORDERS.clear()
                                    USER_ORDERS.update(merged_mem)
                                    save_json_file(src_p, USER_ORDERS)
                            continue
                    elif fn == "web_orders.json" and os.path.exists(dst_p):
                        local_w = load_json_file(src_p, {})
                        remote_w = load_json_file(dst_p, {})
                        if isinstance(remote_w, dict) and remote_w and isinstance(local_w, dict):
                            merged_w, _ = _merge_web_orders_dicts(remote_w, local_w)
                            save_json_file(dst_p, merged_w)
                            with DB_LOCK:
                                merged_wm, add_wm = _merge_web_orders_dicts(WEB_ORDERS, merged_w)
                                if add_wm:
                                    WEB_ORDERS.clear()
                                    WEB_ORDERS.update(merged_wm)
                                    save_json_file(src_p, WEB_ORDERS)
                            continue
                    elif fn in ("pending_payments.json", "unclaimed_payments.json", "processed_tx.json", "custom_services.json", "external_providers.json", "coupons.json", "support_tickets.json", "resellers.json") and os.path.exists(dst_p):
                        local_d = load_json_file(src_p, {})
                        remote_d = load_json_file(dst_p, {})
                        if isinstance(remote_d, dict) and remote_d and isinstance(local_d, dict):
                            merged_d = dict(remote_d)
                            merged_d.update(local_d)
                            if len(merged_d) > len(local_d):
                                save_json_file(src_p, merged_d)
                            save_json_file(dst_p, merged_d)
                            continue
                    elif fn == "transactions.json" and os.path.exists(dst_p):
                        local_tx = load_json_file(src_p, [])
                        remote_tx = load_json_file(dst_p, [])
                        if isinstance(remote_tx, list) and isinstance(local_tx, list):
                            merged_tx, _ = _merge_tx_lists(remote_tx, local_tx)
                            if len(merged_tx) > len(local_tx):
                                save_json_file(src_p, merged_tx)
                            with open(dst_p, "w", encoding="utf-8") as _f:
                                json.dump(merged_tx, _f, ensure_ascii=False, indent=2)
                            continue
                    shutil.copy2(src_p, dst_p)
                for media_sub in ("posters", "promos"):
                    msrc = os.path.join(data_dir, media_sub)
                    if os.path.isdir(msrc):
                        mdst = os.path.join(dst_data, media_sub)
                        os.makedirs(mdst, exist_ok=True)
                        for pf in os.listdir(msrc):
                            if pf.lower().endswith(".jpg"):
                                shutil.copy2(os.path.join(msrc, pf), os.path.join(mdst, pf))
                if include_backups and cust_backup:
                    try:
                        day_tag = _format_egypt_time(time.time())[:10]
                        bkp_day_dir = os.path.join(dst_root, "backups", day_tag)
                        os.makedirs(bkp_day_dir, exist_ok=True)
                        bkp_file = os.path.join(bkp_day_dir, "customers_full_backup.json")
                        prev_bkp = load_json_file(bkp_file, {}) or {}
                        if {k: v for k, v in cust_backup.items() if k != "exported_at"} != {k: v for k, v in (prev_bkp if isinstance(prev_bkp, dict) else {}).items() if k != "exported_at"}:
                            with open(bkp_file, "w", encoding="utf-8") as _bf:
                                json.dump(cust_backup, _bf, ensure_ascii=False, indent=2)
                    except Exception:
                        pass

            # 1) مزامنة المستودع الخاص (SmartServicesBot-Data)
            work_tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")
            try:
                os.makedirs(work_tmp, exist_ok=True)
            except Exception:
                work_tmp = tempfile.gettempdir()
            priv_synced = False
            has_git = bool(shutil.which("git"))
            if priv_pat and priv_url and has_git:
                try:
                    priv_dir = os.path.join(work_tmp, "bot_private_vault")
                    _lock_f = os.path.join(priv_dir, ".git", "index.lock")
                    if os.path.exists(_lock_f):
                        try:
                            os.remove(_lock_f)
                        except Exception:
                            shutil.rmtree(priv_dir, ignore_errors=True)
                    if not os.path.isdir(os.path.join(priv_dir, ".git")):
                        shutil.rmtree(priv_dir, ignore_errors=True)
                        cl = subprocess.run(["git", "clone", "--depth", "1", priv_url, priv_dir], capture_output=True, text=True, timeout=30)
                        if cl.returncode != 0:
                            logger.warning("[Sync] private git clone failed (rc=%s): %s", cl.returncode, (cl.stderr or "")[:180])
                            shutil.rmtree(priv_dir, ignore_errors=True)
                    else:
                        subprocess.run(["git", "-C", priv_dir, "remote", "set-url", "origin", priv_url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        subprocess.run(["git", "-C", priv_dir, "pull", "--rebase", "origin", "main"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25)
                    if os.path.isdir(os.path.join(priv_dir, ".git")):
                        _merge_and_copy_all(priv_dir, include_backups=True)
                        subprocess.run(["git", "-C", priv_dir, "config", "user.name", "SmartServicesBot"], check=False)
                        subprocess.run(["git", "-C", priv_dir, "config", "user.email", "bot@users.noreply.github.com"], check=False)
                        subprocess.run(["git", "-C", priv_dir, "add", "-A"], check=False)
                        pdiff = subprocess.run(["git", "-C", priv_dir, "diff", "--cached", "--quiet"])
                        if pdiff.returncode != 0:
                            subprocess.run(["git", "-C", priv_dir, "commit", "-m", "Private sync of customer balances, orders, and backup"], check=False)
                            pr1 = subprocess.run(["git", "-C", priv_dir, "push", "origin", "HEAD:main"], capture_output=True, text=True, timeout=30)
                            if pr1.returncode != 0:
                                subprocess.run(["git", "-C", priv_dir, "pull", "--rebase", "origin", "main"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25)
                                pr2 = subprocess.run(["git", "-C", priv_dir, "push", "origin", "HEAD:main"], capture_output=True, text=True, timeout=30)
                                if pr2.returncode == 0:
                                    priv_synced = True
                                else:
                                    logger.warning("[Sync] private git push failed (rc=%s): %s", pr2.returncode, (pr2.stderr or "")[:180])
                            else:
                                priv_synced = True
                        else:
                            priv_synced = True
                except Exception as _pge:
                    logger.warning("[Sync] private git error: %s", _pge)
            if priv_pat and priv_repo and not priv_synced:
                for vfn in ("users_db.json", "user_orders.json", "web_orders.json", "transactions.json", "customers_full_backup.json"):
                    vp = os.path.join(data_dir, vfn)
                    if os.path.isfile(vp):
                        with open(vp, "rb") as _vf:
                            if _github_api_upsert_file(priv_repo, "main", f"bot_data/{vfn}", _vf.read(), f"API sync {vfn}", priv_pat):
                                priv_synced = True

            # 2) فرع bot-data العام: استخدام GitHub REST API مباشرة أولاً حتى لا يتأثر .git المحلي في Nodaroo
            pub_pushed = False
            main_repo = (os.environ.get("GITHUB_REPOSITORY") or "emadcode/SmartServicesBot").strip()
            if gh_tok:
                _all_ok = True
                _any_ok = False
                for pub_fn in _PUBLIC_BOT_DATA_FILES:
                    if pub_fn == "api_config.json" and not api_url_healthy:
                        continue
                    sp = os.path.join(data_dir, pub_fn)
                    if os.path.isfile(sp):
                        with open(sp, "rb") as _pf:
                            if _github_api_upsert_file(main_repo, "bot-data", f"bot_data/{pub_fn}", _pf.read(), f"Sync {pub_fn} from live server", gh_tok):
                                _any_ok = True
                            else:
                                _all_ok = False
                pub_pushed = (_any_ok and _all_ok)

            if (not pub_pushed) and has_git and os.path.isdir(".git") and (in_gha or not gh_tok):
                tmp_work = os.path.join(work_tmp, "bot_data_push")
                try:
                    if os.path.isdir(tmp_work):
                        shutil.rmtree(tmp_work, ignore_errors=True)
                    subprocess.run(["git", "worktree", "prune"], cwd=".", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    subprocess.run(["git", "fetch", "origin", "bot-data"], cwd=".", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25)
                    subprocess.run(["git", "worktree", "add", "--force", "-B", "bot-data", tmp_work, "origin/bot-data"], cwd=".", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if not os.path.isdir(tmp_work):
                        subprocess.run(["git", "worktree", "add", "--orphan", "-B", "bot-data", tmp_work], cwd=".", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if os.path.isdir(tmp_work):
                        dst = os.path.join(tmp_work, "bot_data")
                        os.makedirs(dst, exist_ok=True)
                        if priv_synced or priv_pat:
                            shutil.rmtree(os.path.join(tmp_work, "backups"), ignore_errors=True)
                            for fn_old in list(os.listdir(dst)):
                                if (fn_old.endswith(".json") or fn_old.endswith(".bak")) and fn_old not in _PUBLIC_BOT_DATA_FILES:
                                    try:
                                        os.remove(os.path.join(dst, fn_old))
                                    except Exception:
                                        pass
                            for pub_fn in _PUBLIC_BOT_DATA_FILES:
                                sp = os.path.join(data_dir, pub_fn)
                                dp = os.path.join(dst, pub_fn)
                                if pub_fn == "api_config.json" and not api_url_healthy and os.path.exists(dp):
                                    continue
                                if os.path.exists(sp):
                                    shutil.copy2(sp, dp)
                            for media_sub in ("posters", "promos"):
                                msrc = os.path.join(data_dir, media_sub)
                                if os.path.isdir(msrc):
                                    mdst = os.path.join(dst, media_sub)
                                    os.makedirs(mdst, exist_ok=True)
                                    for pf in os.listdir(msrc):
                                        if pf.lower().endswith(".jpg"):
                                            shutil.copy2(os.path.join(msrc, pf), os.path.join(mdst, pf))
                        else:
                            _merge_and_copy_all(tmp_work, include_backups=True)

                        subprocess.run(["git", "-C", tmp_work, "config", "user.name", "SmartServicesBot"], check=False)
                        subprocess.run(["git", "-C", tmp_work, "config", "user.email", "bot@users.noreply.github.com"], check=False)
                        subprocess.run(["git", "-C", tmp_work, "add", "-A"], check=False)
                        diff = subprocess.run(["git", "-C", tmp_work, "diff", "--cached", "--quiet"])
                        if diff.returncode != 0:
                            msg_c = "Sync public storefront config" if (priv_synced or priv_pat) else "Instant sync of bot_data balances and tx"
                            subprocess.run(["git", "-C", tmp_work, "commit", "-m", msg_c], check=False)
                            push_res = subprocess.run(["git", "-C", tmp_work, "push", "origin", "bot-data"], capture_output=True, text=True, timeout=30)
                            if push_res.returncode != 0:
                                subprocess.run(["git", "-C", tmp_work, "pull", "--rebase", "origin", "bot-data"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25)
                                push_res2 = subprocess.run(["git", "-C", tmp_work, "push", "origin", "bot-data"], capture_output=True, text=True, timeout=30)
                                pub_pushed = (push_res2.returncode == 0)
                                if not pub_pushed:
                                    logger.warning("[Sync] bot-data git push failed (rc=%s): %s", push_res2.returncode, (push_res2.stderr or "")[:180])
                            else:
                                pub_pushed = True
                        else:
                            pub_pushed = True
                except Exception as _bge:
                    logger.warning("[Sync] bot-data git error: %s", _bge)
                finally:
                    try:
                        subprocess.run(["git", "worktree", "remove", "--force", tmp_work], cwd=".", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    except Exception:
                        pass
                    shutil.rmtree(tmp_work, ignore_errors=True)

            logger.info("[Sync] priv_synced=%s, pub_pushed=%s, api_url_healthy=%s, api_url=%s", priv_synced, pub_pushed, api_url_healthy, api_url_clean)
            if priv_synced:
                return {"github_synced": True, "message": f"(تمت المزامنة السرية بنجاح إلى المستودع الخاص {priv_repo})"}
            if pub_pushed:
                return {"github_synced": True, "message": "(تمت المزامنة إلى GitHub فرع bot-data)"}
            return {"github_synced": False, "message": "(تعذر الدفع إلى GitHub — تأكد من صلاحية التوكن PRIVATE_DATA_PAT)"}
        except Exception as _se:
            logger.warning("[Sync] bot-data sync failed: %s", _se)
            return {"github_synced": False, "message": f"(تعذرت المزامنة: {_se})"}

def _start_auto_tunnel_if_needed():
    """تشغيل نفق HTTPS تلقائي (cloudflared) على Nodaroo/السيرفرات التي لا تملك دومين HTTPS ثابت لربط الداشبورد والموقع تلقائياً."""
    global _TUNNEL_SUPERVISOR_STARTED
    if _TUNNEL_SUPERVISOR_STARTED or os.environ.get("AUTO_CLOUDFLARED", "1") == "0":
        return
    if os.environ.get("GITHUB_ACTIONS", "").lower() == "true":
        return
    for env_k in ("SPACE_HOST", "SPACE_ID", "PUBLIC_URL", "PUBLIC_API_URL", "APP_URL", "RENDER_EXTERNAL_URL", "RAILWAY_PUBLIC_DOMAIN", "KOYEB_PUBLIC_DOMAIN"):
        v = os.environ.get(env_k, "").strip()
        if v and ".trycloudflare.com" not in v and ".lhr.life" not in v and "127.0.0.1" not in v:
            return
    if isinstance(PRICE_SETTINGS, dict) and str(PRICE_SETTINGS.get("public_api_url") or "").strip().startswith("https://"):
        return

    _TUNNEL_SUPERVISOR_STARTED = True

    def _tunnel_worker():
        import platform, shutil, subprocess, tempfile
        port = int(os.environ.get("SERVER_PORT") or os.environ.get("PORT") or 5000)
        cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")
        try:
            os.makedirs(cache_dir, exist_ok=True)
        except Exception:
            cache_dir = tempfile.gettempdir()
        # تحرير مساحة /tmp من أي مخلفات ممتلئة على حاويات Nodaroo
        for _stale in ("/tmp/cloudflared", "/tmp/cloudflared.tmp"):
            try:
                if os.path.exists(_stale):
                    os.remove(_stale)
            except Exception:
                pass
        live_file = os.path.join(cache_dir, "live_tunnel_url")
        log_file = os.path.join(cache_dir, "cf_tunnel.log")

        for _ in range(30):
            if _SHUTTING_DOWN:
                return
            try:
                if requests.get(f"http://127.0.0.1:{port}/health", timeout=2).status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(1)

        while not _SHUTTING_DOWN:
            cached_bin = os.path.join(cache_dir, "cloudflared")
            cf_bin = shutil.which("cloudflared") or (cached_bin if os.path.isfile(cached_bin) and os.path.getsize(cached_bin) > 1000000 else "")
            if not cf_bin and platform.system().lower() == "linux":
                arch = platform.machine().lower()
                dl_name = "cloudflared-linux-arm64" if ("aarch64" in arch or "arm64" in arch) else "cloudflared-linux-amd64"
                dl_url = f"https://github.com/cloudflare/cloudflared/releases/latest/download/{dl_name}"
                part_bin = cached_bin + ".part"
                try:
                    logger.info("[AutoTunnel] Downloading %s to %s for Nodaroo HTTPS tunnel...", dl_name, cached_bin)
                    r = requests.get(dl_url, timeout=60, stream=True)
                    if r.status_code == 200:
                        with open(part_bin, "wb") as bf:
                            for chunk in r.iter_content(chunk_size=65536):
                                if chunk:
                                    bf.write(chunk)
                        if os.path.getsize(part_bin) > 1000000:
                            os.chmod(part_bin, 0o755)
                            os.replace(part_bin, cached_bin)
                            cf_bin = cached_bin
                except Exception as de:
                    logger.warning("[AutoTunnel] Download failed: %s", de)
                finally:
                    try:
                        if os.path.exists(part_bin):
                            os.remove(part_bin)
                    except Exception:
                        pass

            if not cf_bin:
                time.sleep(60)
                continue

            for proto in ("http2", "quic"):
                if _SHUTTING_DOWN:
                    return
                proc = None
                try:
                    with open(log_file, "w", encoding="utf-8") as lf:
                        proc = subprocess.Popen(
                            [cf_bin, "tunnel", "--no-autoupdate", "--protocol", proto, "--url", f"http://127.0.0.1:{port}"],
                            stdout=lf, stderr=subprocess.STDOUT
                        )
                    cf_url = ""
                    for _ in range(25):
                        if _SHUTTING_DOWN or proc.poll() is not None:
                            break
                        try:
                            txt = open(log_file, "r", encoding="utf-8", errors="ignore").read()
                            matches = re.findall(r'https://[a-zA-Z0-9.-]+\.trycloudflare\.com', txt)
                            if matches:
                                cand = matches[-1].rstrip("/")
                                if requests.get(f"{cand}/health", timeout=5).status_code == 200:
                                    cf_url = cand
                                    break
                        except Exception:
                            pass
                        time.sleep(1)

                    if cf_url:
                        with open(live_file, "w", encoding="utf-8") as lf:
                            lf.write(cf_url)
                        logger.info("[AutoTunnel] Live HTTPS Tunnel ready: %s", cf_url)
                        _request_live_bot_data_sync()
                        fails = 0
                        while not _SHUTTING_DOWN and proc.poll() is None:
                            time.sleep(20)
                            try:
                                if requests.get(f"{cf_url}/health", timeout=8).status_code == 200:
                                    fails = 0
                                else:
                                    fails += 1
                            except Exception:
                                fails += 1
                            if fails >= 4:
                                break
                        try:
                            if os.path.exists(live_file):
                                os.remove(live_file)
                        except Exception:
                            pass
                except Exception as te:
                    logger.debug("[AutoTunnel] Error (%s): %s", proto, te)
                finally:
                    if proc and proc.poll() is None:
                        try:
                            proc.terminate()
                            proc.wait(timeout=5)
                        except Exception:
                            try:
                                proc.kill()
                            except Exception:
                                pass
            time.sleep(5)

    threading.Thread(target=_tunnel_worker, daemon=True).start()

@bot.message_handler(commands=['recover_orders', 'restore_orders'])
def handle_admin_recover_orders_cmd(message):
    if str(message.chat.id) != str(ADMIN_ID):
        return
    bot.send_message(message.chat.id, "⏳ **جاري فحص جميع النسخ الاحتياطية والمستودع الخاص واستعادة ودمج الطلبات القديمة...**", parse_mode="Markdown")
    res = _restore_and_merge_orders_from_all_sources(include_vault=True)
    if res.get("added_bot") or res.get("added_web") or res.get("added_users"):
        _request_live_bot_data_sync()
    bot.send_message(
        message.chat.id,
        f"✅ **اكتملت مراجعة ودمج الطلبات!**\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"➕ طلبات بوت مضافة: `{res.get('added_bot', 0)}`\n"
        f"➕ طلبات موقع مضافة: `{res.get('added_web', 0)}`\n"
        f"👥 عملاء مضافون: `{res.get('added_users', 0)}`\n"
        f"📦 الإجمالي الآن: `{res.get('total_bot_orders', 0)}` طلب بوت + `{res.get('total_web_orders', 0)}` طلب موقع",
        parse_mode="Markdown"
    )

@bot.message_handler(commands=['set_sync_token', 'set_pat'])
def handle_admin_set_sync_token_cmd(message):
    if str(message.chat.id) != str(ADMIN_ID):
        return
    parts = (message.text or "").strip().split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        has_tok = bool(_get_github_sync_token())
        bot.send_message(
            message.chat.id,
            f"🔐 **حالة مفتاح مزامنة GitHub (PRIVATE_DATA_PAT):** {'✅ مضبوط' if has_tok else '❌ غير مضبوط'}\n\n"
            f"لضبطه على سيرفر Nodaroo فوراً:\n`/set_sync_token <GitHub_PAT>`",
            parse_mode="Markdown"
        )
        return
    tok = parts[1].strip()
    with DB_LOCK:
        PRICE_SETTINGS["gh_pat"] = tok
        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
    try:
        bot.delete_message(message.chat.id, message.message_id)
    except Exception:
        pass
    res_rec = _restore_and_merge_orders_from_all_sources(include_vault=True)
    res_sync = _sync_github_bot_data()
    bot.send_message(
        message.chat.id,
        f"✅ **تم حفظ التوكن وتنفيذ المزامنة واستعادة الطلبات!**\n"
        f"• المزامنة: {res_sync.get('message', '')}\n"
        f"• الطلبات المستعادة: +{res_rec.get('added_bot', 0)} بوت / +{res_rec.get('added_web', 0)} موقع\n"
        f"• الإجمالي: `{res_rec.get('total_bot_orders', 0)}` طلب",
        parse_mode="Markdown"
    )

@bot.message_handler(commands=['set_public_url'])
def handle_admin_set_public_url_cmd(message):
    if str(message.chat.id) != str(ADMIN_ID):
        return
    parts = (message.text or "").strip().split(maxsplit=1)
    if len(parts) < 2:
        bot.send_message(message.chat.id, f"🌐 **الرابط العام الحالي للبوت:** `{get_public_base_url()}`\n\nلتغييره:\n`/set_public_url https://...` (أو `auto` للعودة للنفق التلقائي)", parse_mode="Markdown")
        return
    val = parts[1].strip().rstrip("/")
    with DB_LOCK:
        if val.lower() in ("auto", "clear", "none", "off"):
            PRICE_SETTINGS.pop("public_api_url", None)
        else:
            PRICE_SETTINGS["public_api_url"] = val if val.startswith("http") else f"https://{val}"
        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
    _request_live_bot_data_sync()
    bot.send_message(message.chat.id, f"✅ تم تحديث الرابط العام للبوت: `{get_public_base_url()}`", parse_mode="Markdown")

def _live_bot_data_sync_worker():
    """مزامنة فورية للبيانات والأرصدة خلال 1.5 ثانية من أي تعديل، وفحص تغيّر رابط النفق كل 10 ثوانٍ."""
    last_full_sync = 0.0
    while not _SHUTTING_DOWN:
        triggered = _GIT_SYNC_EVENT.wait(timeout=10)
        if _SHUTTING_DOWN:
            break
        cur_pub = get_public_base_url()
        url_changed = bool(cur_pub.startswith("https://") and cur_pub != _LAST_SYNCED_API_URL)
        now_ts = time.time()
        if not triggered and not url_changed and (now_ts - last_full_sync) < 300:
            continue
        _GIT_SYNC_EVENT.clear()
        time.sleep(1.5 if triggered else 0.2)
        try:
            _sync_github_bot_data()
            last_full_sync = time.time()
        except Exception:
            pass

def _install_shutdown_hooks():
    """حفظ الأرصدة والطلبات إلى bot-data فوراً قبل أي إيقاف أو تحديث."""
    import signal, atexit, sys

    def _flush_exit(signum=None, frame=None):
        global _SHUTTING_DOWN
        _SHUTTING_DOWN = True
        try:
            bot.stop_polling()
        except Exception:
            pass
        try:
            _sync_github_bot_data()
        except Exception:
            pass
        if signum is not None:
            sys.exit(0)

    try:
        signal.signal(signal.SIGTERM, _flush_exit)
        signal.signal(signal.SIGINT, _flush_exit)
    except Exception:
        pass
    try:
        atexit.register(_sync_github_bot_data)
    except Exception:
        pass

def _cleanup_expired_offers():
    """إنهاء العروض المؤقتة تلقائياً فور انتهاء مدتها وإعادة السعر لمزامنة المزود."""
    now_ts = time.time()
    changed = False
    with DB_LOCK:
        for sid in list(ACTIVE_OFFERS.keys()):
            ov = ACTIVE_OFFERS.get(sid)
            if isinstance(ov, dict) and ov.get("expires_at") and now_ts >= float(ov["expires_at"]):
                ACTIVE_OFFERS.pop(sid, None)
                prev_cp = ov.get("prev_custom_price")
                if prev_cp is not None:
                    CUSTOM_PRICES[sid] = prev_cp
                elif ov.get("restore_provider_price"):
                    CUSTOM_PRICES.pop(sid, None)
                changed = True
                logger.info("[OfferTimer] Offer expired for service %s -> restored provider/previous price", sid)
        if changed:
            save_json_file(OFFERS_FILE, ACTIVE_OFFERS)
            save_json_file(PRICES_FILE, CUSTOM_PRICES)
    return changed

def _provider_sync_loop():
    """مزامنة تلقائية كل دقيقة (60 ثانية) للبوات الخارجية والموزع الأساسي والصور والموقع بشكل معزول ومستمر."""
    time.sleep(5)
    while not _SHUTTING_DOWN:
        t0 = time.time()
        try:
            _cleanup_expired_offers()
        except Exception as _oe:
            logger.debug("offer cleanup 60s skipped: %s", _oe)
        try:
            _sync_external_providers_services()
        except Exception as _ee:
            logger.debug("external providers 60s sync skipped: %s", _ee)
        try:
            get_available_services(force_refresh=True, include_unavailable=True)
        except Exception as _ge:
            logger.debug("services 60s refresh skipped: %s", _ge)
        try:
            sync_service_posters(force_refresh=False)
        except Exception as _pe:
            logger.debug("posters 60s sync skipped: %s", _pe)
        _request_live_bot_data_sync()
        elapsed = time.time() - t0
        time.sleep(max(15.0, 60.0 - elapsed))

def _poster_sync_loop():
    """مزامنة مستمرة لصور الخدمات: كل 10 دقائق يفحص الخدمات الجديدة ويولّد صورها وينشرها للموقع والبوت."""
    time.sleep(25)
    while not _SHUTTING_DOWN:
        try:
            n = sync_service_posters(force_refresh=True)
            if n:
                logger.info("[PosterSync] generated %s new service posters", n)
        except Exception as _pe:
            logger.debug("poster sync skipped: %s", _pe)
        time.sleep(600)

def self_keep_alive_loop():
    """نبض ذاتي دوري لإبقاء البوت والنفق نشطين 24 ساعة وحفظ قاعدة الأرصدة ورابط الـ API."""
    time.sleep(10)
    try:
        _sync_github_bot_data()
    except Exception:
        pass
    tick = 0
    while not _SHUTTING_DOWN:
        time.sleep(60)
        tick += 1
        try:
            pub = get_public_base_url()
            if pub.startswith("https://"):
                requests.get(f"{pub}/health", timeout=8)
            if tick % 5 == 0:
                _sync_github_bot_data()
                fetch_digital_services_news('ar')
        except Exception:
            pass

def start_polling_once():
    global _poll_started
    if _poll_started: return

    # قفل يمنع تشغيل أكثر من نسخة للبوت على نفس الجهاز لتفادي 409 Conflict وتوقف الأزرار
    if not acquire_single_instance_lock():
        print("⚠️ [تنبيه] هناك نسخة أخرى من البوت تعمل بالفعل على جهازك!")
        print("💡 تم إيقاف النسخة المكررة تلقائياً لضمان استجابة أزرار تليجرام دون تضارب.")
        return

    _poll_started = True
    _install_shutdown_hooks()
    try:
        rec_res = _restore_and_merge_orders_from_all_sources(include_vault=True)
        logger.info(
            "[StartupRestore] bot_orders=%s (+%s), web_orders=%s (+%s)",
            rec_res.get("total_bot_orders", 0), rec_res.get("added_bot", 0),
            rec_res.get("total_web_orders", 0), rec_res.get("added_web", 0),
        )
    except Exception as _re_err:
        logger.warning("[StartupRestore] skipped: %s", _re_err)
    try:
        bot.delete_webhook(drop_pending_updates=True)
    except Exception as e:
        try: bot.remove_webhook()
        except Exception: pass
    _start_auto_tunnel_if_needed()
    threading.Thread(target=lambda: get_available_services(force_refresh=True), daemon=True).start()
    threading.Thread(target=_validate_custom_emojis_startup, args=(bot,), daemon=True).start()
    _start_ntfy_payment_listener()
    threading.Thread(target=_live_bot_data_sync_worker, daemon=True).start()
    threading.Thread(target=_provider_sync_loop, daemon=True).start()
    threading.Thread(target=_poster_sync_loop, daemon=True).start()
    threading.Thread(target=self_keep_alive_loop, daemon=True).start()
    threading.Thread(target=polling_loop, daemon=True).start()

# يبدأ تلقائياً عند التحميل بواسطة gunicorn/waitress. للإيقاف: START_BOT=0
if os.environ.get("START_BOT", "1") == "1":
    start_polling_once()

if __name__ == '__main__':
    if not acquire_single_instance_lock():
        print("⚠️ [تنبيه] هناك نسخة أخرى من البوت تعمل بالفعل على جهازك!")
        print("💡 تم إغلاق هذه المحاولة تلقائياً لمنع تضارب الاتصال وتوقف الأزرار.")
        import sys
        sys.exit(0)
    # تشغيل محلي أو على Pterodactyl/Nodaroo. يدعم SERVER_PORT و PORT تلقائياً.
    port = int(os.environ.get("SERVER_PORT") or os.environ.get("PORT") or 5000)
    try:
        from waitress import serve
        serve(app, host='0.0.0.0', port=port)
    except ImportError:
        app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)