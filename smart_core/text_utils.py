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


def _normalize_ai_receipt_dict(raw_obj):
    """تطبيع مخرجات قراءة الإيصال وتحويل الأرقام العربية إلى إنجليزية بشكل موثوق."""
    if not isinstance(raw_obj, dict):
        return None
    out = dict(raw_obj)
    for k in ("sender", "recipient", "transaction_id", "date", "currency", "app_name", "status", "fraud_reason"):
        if out.get(k) is not None:
            s = str(out[k]).translate(ARABIC_DIGITS_TRANS).strip()
            if k in ("sender", "recipient") and re.search(r"(?:(?:\+|00)?20|0)?1[0125]\d{8}", s) and "@" not in s:
                s = normalize_phone(s)
            out[k] = s
    amt_raw = out.get("amount")
    if amt_raw is not None and not isinstance(amt_raw, (int, float)):
        parsed = parse_amount(str(amt_raw))
        out["amount"] = parsed if parsed is not None else 0
    return out


def _parse_receipt_ocr_text(raw_text, admin_wallet=""):
    """تحليل نص إيصال مستخرج عبر OCR ودعم الأرقام العربية والإنجليزية (فودافون كاش/إنستاباي/إلخ)."""
    txt = str(raw_text or "").translate(ARABIC_DIGITS_TRANS)
    txt = txt.replace("\u066b", ".").replace("٬", ",").replace("،", ",")
    if not txt.strip():
        return None

    low = txt.lower()
    norm_low = normalize_arabic_name(txt)
    norm_admin = normalize_phone(admin_wallet) if admin_wallet else ""
    lines = [ln.strip() for ln in re.split(r"[\r\n]+", txt) if ln.strip()]

    # 1. استخراج أرقام الموبايل المصرية مع تمييز المرسل (من) والمستلم (إلى)
    phone_pat = re.compile(r"(?<!\d)(?:(?:\+|00)?20|0)?(1[0125]\d{8})(?!\d)")
    found_phones = []
    for m in phone_pat.finditer(txt):
        p = "0" + m.group(1)
        if p not in found_phones:
            found_phones.append(p)

    sender = ""
    recipient = ""
    for idx, ln in enumerate(lines):
        ln_norm = normalize_arabic_name(ln)
        ctx = ln + (" " + lines[idx + 1] if idx + 1 < len(lines) else "")
        pm = phone_pat.search(ln) or (phone_pat.search(lines[idx + 1]) if idx + 1 < len(lines) else None)
        if not pm:
            continue
        ph = "0" + pm.group(1)
        is_from = bool(re.search(r"(?:^|\s)(من|المرسل|محول من|from|sender)(?:\s|:|$)", ln_norm))
        is_to = bool(re.search(r"(?:^|\s)(الي|إلى|إلي|الى|المستلم|to|recipient)(?:\s|:|$)", ln_norm))
        if is_to and not recipient:
            recipient = ph
        elif is_from and not sender:
            sender = ph
        elif norm_admin and ph == norm_admin and not recipient:
            recipient = ph

    if norm_admin and norm_admin in found_phones and not recipient:
        recipient = norm_admin
    if not sender:
        for ph in found_phones:
            if ph != recipient and (not norm_admin or ph != norm_admin):
                sender = ph
                break

    # 2. استخراج المبلغ المحول فقط مع تجاهل سطور الرسوم والرصيد
    fee_or_bal_kw = ("رسوم", "الرسوم", "fee", "fees", "رصيد", "الرصيد", "متبقي", "balance", "charge")
    total_or_amt_kw = ("اجمالي", "الإجمالي", "الاجمالي", "المبلغ", "تم تحويل", "تم الدفع", "تحويل مبلغ", "amount", "total", "sent", "paid")
    candidates = []
    for idx, ln in enumerate(lines):
        ln_norm = normalize_arabic_name(ln)
        if any(k in ln_norm for k in fee_or_bal_kw):
            continue
        # إزالة أرقام الموبايل وتواريخ YYYY/MM/DD قبل استخراج الأرقام المالية
        scrubbed = phone_pat.sub(" ", ln)
        scrubbed = re.sub(r"\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b", " ", scrubbed)
        scrubbed = re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?\b", " ", scrubbed)
        has_curr = bool(re.search(r"(جنيه|ج\.م|جم|egp|usd|usdt|\ble\b|\$)", scrubbed, re.IGNORECASE))
        has_total = any(k in ln_norm for k in total_or_amt_kw)
        prev_norm = normalize_arabic_name(lines[idx - 1]) if idx > 0 else ""
        next_norm = normalize_arabic_name(lines[idx + 1]) if idx + 1 < len(lines) else ""
        ctx_total = has_total or any(k in prev_norm or k in next_norm for k in ("اجمالي المبلغ", "الاجمالي", "تم الدفع", "amount", "total"))
        for nm in re.finditer(r"\b\d{1,6}(?:,\d{3})*(?:\.\d{1,2})?\b", scrubbed):
            val = parse_amount(nm.group(0))
            if val is None or val < 1 or val > 250000:
                continue
            score = 0
            if has_curr:
                score += 3
            if ctx_total:
                score += 2
            if "الاجمالي" in ln_norm or "اجمالي" in ln_norm:
                score += 2
            candidates.append((score, float(val)))

    amt_val = 0.0
    if candidates:
        candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
        amt_val = round(candidates[0][1], 2)

    # 3. استخراج رقم المرجع وحالة العملية واسم التطبيق
    tx_id = ""
    ref_m = re.search(r"(?:مرجع|المرجع|رقم العملية|رقم الطلب|ref(?:erence)?|trx(?:\s*id)?|tx\s*id|order\s*id)\s*[:#]?\s*([A-Za-z0-9_-]{6,26})", txt, re.IGNORECASE)
    if ref_m:
        cand_ref = ref_m.group(1)
        if cand_ref not in found_phones:
            tx_id = cand_ref

    is_failed = any(k in norm_low or k in low for k in ("فشل", "ملغي", "ملغى", "مرفوض", "failed", "cancelled", "declined", "rejected"))
    is_success = any(k in norm_low or k in low for k in (
        "تم الدفع بنجاح", "تم التحويل بنجاح", "تم بنجاح", "عمليه ناجحه", "عملية ناجحة",
        "بنجاح", "successful", "completed", "paid successfully", "transfer successful"
    ))

    app_name = "Unknown"
    if "instapay" in low or "انستاباي" in norm_low:
        app_name = "InstaPay"
    elif "vodafone" in low or "فودافون" in norm_low or "كاش" in norm_low:
        app_name = "Vodafone Cash"
    elif "etisalat" in low or "اتصالات" in norm_low:
        app_name = "Etisalat Cash"
    elif "we pay" in low:
        app_name = "WE Pay"
    elif "paypal" in low:
        app_name = "PayPal"
    elif "binance" in low:
        app_name = "Binance"

    curr = "USD" if any(k in low for k in ("usd", "usdt", "$")) else "EGP"
    if amt_val <= 0 and not sender and not tx_id:
        return None

    return _normalize_ai_receipt_dict({
        "is_valid_receipt": bool((is_success or (amt_val > 0 and (sender or recipient))) and not is_failed),
        "is_fake_or_edited": False,
        "fraud_confidence": 0,
        "fraud_reason": "",
        "app_name": app_name,
        "status": "failed" if is_failed else ("success" if is_success else "pending"),
        "amount": amt_val,
        "currency": curr,
        "recipient": recipient,
        "sender": sender,
        "transaction_id": tx_id,
        "date": "",
        "ai_source": "ocr_fallback",
    })
