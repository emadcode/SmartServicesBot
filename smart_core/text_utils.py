"""
Text formatting, phone/Arabic normalization, amount parsing, and time helpers (`smart_core.text_utils`).
"""

import html as _html
import re
from datetime import datetime, timedelta, timezone

ARABIC_DIGITS_TRANS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

BLOCKED_WALLET_HINTS = (
    "orangecash", "orange cash", "اورنج كاش", "اورنچ كاش", "اورانج كاش",
    "ta7weesha", "تحويشة", "myo.orange.eg", "messages is doing work",
)


def safe_html(text):
    """تهريب أحرف HTML الخاصة لعرض آمن في رسائل تيليجرام."""
    return _html.escape(str(text or ""), quote=False)


def safe_md(text):
    """تنظيف النصوص الديناميكية من رموز Markdown التي قد تكسر تنسيق رسائل تيليجرام."""
    if text is None:
        return ""
    s = str(text)
    for ch in ("_", "*", "`", "["):
        s = s.replace(ch, f"\\{ch}")
    return s


def _safe_code(text):
    """تنظيف النصوص الموضوعة داخل backticks في Markdown."""
    if text is None:
        return ""
    return str(text).replace("`", "'").strip()


def _fmt_num(val):
    try:
        v = round(float(val or 0), 2)
        return str(int(v)) if v.is_integer() else str(v)
    except Exception:
        return str(val or 0)


def parse_amount(text):
    """تحويل أي نص أو رقم (حتى لو بالعربي أو مع فواصل الآلاف أو رموز عملة) إلى رقم float صحيح."""
    if text is None:
        return None
    cleaned = str(text).translate(ARABIC_DIGITS_TRANS).replace("\u066b", ".").replace("٬", ",").replace("،", ",").strip()
    match = re.search(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:[.,]\d+)?", cleaned)
    if not match:
        return None
    num_str = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", match.group()).replace(",", ".")
    try:
        return float(num_str)
    except ValueError:
        return None


def normalize_phone(phone):
    """تطهير وتوحيد رقم الهاتف وتحويل الأرقام العربية ودعم معرفات إنستاباي."""
    if not phone:
        return ""
    cleaned = str(phone).translate(ARABIC_DIGITS_TRANS).strip()
    match = re.search(r"(?:(?:\+|00)?20|0)?(1[0125]\d{8})", cleaned)
    if match:
        return "0" + match.group(1)
    if "@instapay" in cleaned.lower():
        return cleaned.lower()
    digits = "".join(ch for ch in cleaned if ch.isdigit())
    if digits.startswith("0020"):
        digits = digits[4:]
    elif digits.startswith("20") and len(digits) == 12:
        digits = digits[2:]
    if len(digits) == 10 and digits.startswith("1"):
        digits = "0" + digits
    return digits or cleaned.lower()


def normalize_arabic_name(text):
    """تطبيع الأسماء العربية والإنجليزية لتسهيل مطابقة أسماء إنستاباي بدقة."""
    if not text:
        return ""
    s = str(text).strip().lower()
    s = re.sub(r"[\u064B-\u065F\u0670]", "", s)
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    s = s.replace("ة", "ه").replace("ى", "ي").replace("ئ", "ي").replace("ؤ", "و")
    return re.sub(r"\s+", " ", s).strip()


def is_blocked_payment_source(raw_text, app_name=""):
    """منع معالجة إشعارات أورنج كاش وتطبيقات النظام غير المالية تماماً."""
    combined = normalize_arabic_name(f"{app_name} {raw_text}")
    return any(normalize_arabic_name(h) in combined for h in BLOCKED_WALLET_HINTS)


def _format_egypt_time(ts=None):
    """تحويل التوقيت إلى توقيت مصر المحلي (UTC+2) بدقة."""
    eg_tz = timezone(timedelta(hours=2))
    if ts is not None:
        try:
            t_val = float(ts)
            if t_val > 1e11:
                t_val /= 1000.0
            return datetime.fromtimestamp(t_val, tz=eg_tz).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            pass
    return datetime.now(tz=eg_tz).strftime("%Y-%m-%d %H:%M:%S")


def _parse_sms_datetime_ts(date_str="", raw_text=""):
    """تحليل التاريخ والوقت داخل نص الرسالة بتوقيت مصر (UTC+2) للتحقق من الحداثة والترتيب الزمني."""
    eg_tz = timezone(timedelta(hours=2))
    src = f"{date_str or ''} {raw_text or ''}".translate(ARABIC_DIGITS_TRANS).strip()
    if not src:
        return None
    d_m = re.search(r"(\d{1,4})[-/](\d{1,2})[-/](\d{1,4})", src)
    t_m = re.search(r"(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(ص|م|am|pm)?", src, re.IGNORECASE)
    if not d_m:
        return None
    try:
        a, b, c = int(d_m.group(1)), int(d_m.group(2)), int(d_m.group(3))
        if a > 1900:
            y, m, d = a, b, c
        elif c > 1900:
            d, m, y = a, b, c
        elif 24 <= a <= 39 and 1 <= b <= 12 and 1 <= c <= 31:
            y, m, d = 2000 + a, b, c
        elif 24 <= c <= 39 and 1 <= b <= 12 and 1 <= a <= 31:
            d, m, y = a, b, 2000 + c
        else:
            return None
        hh = int(t_m.group(1)) if t_m else 12
        mm = int(t_m.group(2)) if t_m else 0
        ss = int(t_m.group(3) or 0) if t_m else 0
        ampm = (t_m.group(4) or "").lower() if t_m else ""
        if ampm in ("pm", "م") and hh < 12:
            hh += 12
        elif ampm in ("am", "ص") and hh == 12:
            hh = 0
        return datetime(y, m, d, hh, mm, ss, tzinfo=eg_tz).timestamp()
    except Exception:
        return None


def _sanitize_media_url(url):
    u = str(url or "").strip()
    if not u:
        return ""
    if u.lower().startswith(("https://", "http://", "./", "/api/", "/posters/")):
        return u[:500]
    return ""


def _extract_youtube_id(url_or_id):
    val = str(url_or_id or "").strip()
    if not val:
        return ""
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", val):
        return val
    m = re.search(r"(?:youtu\.be/|youtube\.com/(?:watch\?v=|embed/|shorts/))([A-Za-z0-9_-]{11})", val)
    return m.group(1) if m else ""
