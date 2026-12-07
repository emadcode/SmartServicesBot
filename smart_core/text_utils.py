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


_TEXT_DATE_PAT_1 = re.compile(
    r"\b\d{1,2}\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s*,?\s*\d{2,4}\b",
    re.IGNORECASE,
)
_TEXT_DATE_PAT_2 = re.compile(
    r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}\s*,?\s*\d{2,4}\b",
    re.IGNORECASE,
)
_AR_DATE_PAT = re.compile(
    r"\b\d{1,2}\s+(?:يناير|فبراير|مارس|أبريل|ابريل|مايو|يونيو|يونيه|يوليو|يوليه|أغسطس|اغسطس|سبتمبر|أكتوبر|اكتوبر|نوفمبر|ديسمبر)\s+\d{2,4}\b"
)


def _scrub_receipt_noise(line, extra_ignore_tokens=None):
    """تنظيف السطر من التواريخ والأوقات والرموز غير المالية قبل استخراج المبلغ."""
    s = str(line or "")
    s = _TEXT_DATE_PAT_1.sub(" ", s)
    s = _TEXT_DATE_PAT_2.sub(" ", s)
    s = _AR_DATE_PAT.sub(" ", s)
    s = re.sub(r"\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b", " ", s)
    s = re.sub(r"\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b", " ", s)
    s = re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?\s*(?:am|pm|ص|م)?\b", " ", s, flags=re.IGNORECASE)
    for tok in (extra_ignore_tokens or ()):
        tok_s = str(tok or "").strip()
        if tok_s and len(tok_s) >= 2:
            s = re.sub(re.escape(tok_s), " ", s, flags=re.IGNORECASE)
    return s


def _parse_receipt_ocr_text(raw_text, admin_wallet="", center_text="", prominent_amounts=None, learned_rules=None):
    """تحليل نص إيصال مستخرج عبر OCR مع أولوية الأرقام بمنتصف الشاشة ودعم @instapay والنماذج المدرّبة."""
    txt = str(raw_text or "").translate(ARABIC_DIGITS_TRANS)
    txt = txt.replace("\u066b", ".").replace("٬", ",").replace("،", ",")
    if not txt.strip():
        return None

    low = txt.lower()
    norm_low = normalize_arabic_name(txt)
    norm_admin = normalize_phone(admin_wallet) if admin_wallet else ""
    rules = learned_rules if isinstance(learned_rules, dict) else {}
    extra_ignores = [str(x).translate(ARABIC_DIGITS_TRANS).strip() for x in (rules.get("ignore_tokens") or []) if str(x or "").strip()]
    lines = [ln.strip() for ln in re.split(r"[\r\n]+", txt) if ln.strip()]

    # 1. استخراج أرقام الموبايل المصرية ومعرفات @instapay مع تمييز المرسل (من) والمستلم (إلى)
    phone_pat = re.compile(r"(?<!\d)(?:(?:\+|00)?20|0)?(1[0125]\d{8})(?!\d)")
    ipa_pat = re.compile(r"\b([A-Za-z0-9._-]{2,45}@(?:instapay|ibn|bank|vodafone|etisalat|orange|wepay|[a-z]{3,14}))\b", re.IGNORECASE)
    found_phones = []
    for m in phone_pat.finditer(txt):
        p = "0" + m.group(1)
        if p not in found_phones:
            found_phones.append(p)

    sender = ""
    recipient = ""
    found_ipas = []
    for idx, ln in enumerate(lines):
        ln_norm = normalize_arabic_name(ln)
        is_from_ctx = bool(re.search(r"(?:^|\s)(من|المرسل|محول من|from|sender)(?:\s|:|$)", ln_norm))
        is_to_ctx = bool(re.search(r"(?:^|\s)(الي|إلى|إلي|الى|المستلم|to|recipient)(?:\s|:|$)", ln_norm))
        for im in ipa_pat.finditer(ln):
            ipa = im.group(1).strip()
            if ipa.lower() not in [x.lower() for x in found_ipas]:
                found_ipas.append(ipa)
            if is_to_ctx and not recipient:
                recipient = ipa
            elif is_from_ctx and not sender:
                sender = ipa

        pm = phone_pat.search(ln) or (phone_pat.search(lines[idx + 1]) if idx + 1 < len(lines) else None)
        if pm:
            ph = "0" + pm.group(1)
            if is_to_ctx and not recipient:
                recipient = ph
            elif is_from_ctx and not sender:
                sender = ph
            elif norm_admin and ph == norm_admin and not recipient:
                recipient = ph

    if norm_admin and norm_admin in found_phones and not recipient:
        recipient = norm_admin
    if not sender and found_ipas:
        for ipa in found_ipas:
            if not recipient or ipa.lower() != recipient.lower():
                sender = ipa
                break
    if not sender:
        for ph in found_phones:
            if ph != recipient and (not norm_admin or ph != norm_admin):
                sender = ph
                break

    # استخراج المبالغ البارزة من منتصف الشاشة / أعلى الخطوط (Center Hero Region)
    center_vals = set()
    c_txt = str(center_text or "").translate(ARABIC_DIGITS_TRANS).replace("\u066b", ".").replace("٬", ",").replace("،", ",").strip()
    if c_txt:
        for cln in re.split(r"[\r\n]+", c_txt):
            cln_norm = normalize_arabic_name(cln)
            if any(k in cln_norm for k in ("رسوم", "الرسوم", "fee", "fees", "التاريخ", "تاريخ", "date", "المرجع", "مرجع", "ref", "reference")):
                continue
            c_sc = phone_pat.sub(" ", cln)
            c_sc = _scrub_receipt_noise(c_sc, extra_ignores)
            for nm in re.finditer(r"\b\d{1,6}(?:,\d{3})*(?:\.\d{1,2})?\b", c_sc):
                cv = parse_amount(nm.group(0))
                if cv is not None and 1 <= cv <= 250000:
                    center_vals.add(round(float(cv), 2))

    prominent_vals = set()
    prominent_currency_vals = set()
    for pa in (prominent_amounts or []):
        try:
            pv = float(pa.get("value") if isinstance(pa, dict) else pa)
            if 1 <= pv <= 250000:
                rpv = round(pv, 2)
                prominent_vals.add(rpv)
                if isinstance(pa, dict) and pa.get("with_currency"):
                    prominent_currency_vals.add(rpv)
        except Exception:
            pass

    # 2. استخراج المبلغ المحول فقط مع تجاهل سطور الرسوم والرصيد والتواريخ والمرجع
    fee_or_bal_kw = (
        "رسوم", "الرسوم", "fee", "fees", "رصيد", "الرصيد", "متبقي", "balance", "charge",
        "التاريخ", "تاريخ", "date", "الوقت", "time", "المرجع", "مرجع", "رقم المرجع",
        "رقم العمليه", "رقم العملية", "reference", "ref no", "trx", "transaction id", "order id"
    )
    total_or_amt_kw = (
        "المبلغ الإجمالي المحول", "المبلغ الاجمالي المحول", "اجمالي المبلغ", "الاجمالي", "الإجمالي",
        "المبلغ", "تم تحويل", "تم الدفع", "تحويل مبلغ", "amount", "total", "sent", "paid"
    )
    curr_adj_pat = re.compile(
        r"(?:(\d{1,6}(?:,\d{3})*(?:\.\d{1,2})?)\s*(?:جنيه|ج\.م|جم|egp|usd|usdt|\ble\b|\$)"
        r"|(?:جنيه|ج\.م|جم|egp|usd|usdt|\$)\s*(\d{1,6}(?:,\d{3})*(?:\.\d{1,2})?))",
        re.IGNORECASE,
    )
    candidates = []
    total_lines = max(len(lines), 1)
    for idx, ln in enumerate(lines):
        ln_norm = normalize_arabic_name(ln)
        if any(k in ln_norm for k in fee_or_bal_kw):
            continue
        # إزالة أرقام الموبايل والتواريخ والأوقات قبل استخراج الأرقام المالية
        scrubbed = phone_pat.sub(" ", ln)
        scrubbed = _scrub_receipt_noise(scrubbed, extra_ignores)
        if not scrubbed.strip():
            continue
        adj_matches = set()
        for am in curr_adj_pat.finditer(scrubbed):
            av = parse_amount(am.group(1) or am.group(2))
            if av is not None:
                adj_matches.add(round(float(av), 2))
        has_curr = bool(re.search(r"(جنيه|ج\.م|جم|egp|usd|usdt|\ble\b|\$)", scrubbed, re.IGNORECASE))
        has_total = any(k in ln_norm for k in total_or_amt_kw)
        prev_norm = normalize_arabic_name(lines[idx - 1]) if idx > 0 else ""
        next_norm = normalize_arabic_name(lines[idx + 1]) if idx + 1 < len(lines) else ""
        ctx_total = has_total or any(k in prev_norm or k in next_norm for k in ("المبلغ الاجمالي", "اجمالي المبلغ", "الاجمالي", "تم الدفع", "amount", "total"))
        in_top_center_half = idx <= int(total_lines * 0.55)
        for nm in re.finditer(r"\b\d{1,6}(?:,\d{3})*(?:\.\d{1,2})?\b", scrubbed):
            val = parse_amount(nm.group(0))
            if val is None or val < 1 or val > 250000:
                continue
            rval = round(float(val), 2)
            is_adj = rval in adj_matches
            in_prom = rval in prominent_vals
            in_prom_curr = rval in prominent_currency_vals
            in_ctr = rval in center_vals
            # تجاهل أرقام السنوات الميلادية (2020-2035) ما لم تكن ملاصقة لعملة أو بارزة بخط كبير في منتصف الشاشة
            if float(val).is_integer() and 2020 <= int(val) <= 2035 and not is_adj and not in_prom:
                continue
            # منع التقاط رقم مفرد عشوائي (< 5) مثل 1 أو 2 من شريط الحالة أو أجزاء الأرقام إذا لم يكن ملاصقاً لعملة
            if val < 5 and not is_adj and not in_prom_curr:
                continue
            score = 0
            if in_prom_curr:
                score += 12
            elif in_prom:
                score += 8
            if in_ctr:
                score += 6
            if is_adj:
                score += 5
            elif has_curr:
                score += 3
            if ctx_total:
                score += 3
            if "الاجمالي" in ln_norm or "اجمالي" in ln_norm or "الاجمالي المحول" in next_norm:
                score += 2
            if in_top_center_half:
                score += 1
            if score < 3 and not has_curr and not ctx_total and not in_prom:
                continue
            candidates.append((score, int(in_prom_curr), int(in_prom), int(in_ctr), int(is_adj), -idx, float(val)))

    amt_val = 0.0
    if candidates:
        candidates.sort(key=lambda x: (x[0], x[1], x[2], x[3], x[4], x[5], x[6]), reverse=True)
        amt_val = round(candidates[0][6], 2)

    # 3. استخراج رقم المرجع وحالة العملية واسم التطبيق (بما فيها أرقام المرجع قبل/بعد كلمة المرجع)
    tx_id = ""
    ref_line_kw = ("المرجع", "مرجع", "رقم العمليه", "رقم العملية", "رقم المرجع", "reference", "ref", "trx", "transaction", "order id")
    for idx, ln in enumerate(lines):
        ln_norm = normalize_arabic_name(ln)
        if any(k in ln_norm for k in ref_line_kw):
            joined_ctx = ln + " " + (lines[idx - 1] if idx > 0 else "") + " " + (lines[idx + 1] if idx + 1 < len(lines) else "")
            rm = re.search(r"\b(\d{8,18})\b", joined_ctx)
            if rm and rm.group(1) not in found_phones:
                tx_id = rm.group(1)
                break
    if not tx_id:
        ref_m = re.search(r"(?:مرجع|المرجع|رقم العملية|رقم الطلب|ref(?:erence)?|trx(?:\s*id)?|tx\s*id|order\s*id)\s*[:#]?\s*([A-Za-z0-9_-]{6,26})", txt, re.IGNORECASE)
        if ref_m:
            cand_ref = ref_m.group(1)
            if cand_ref not in found_phones:
                tx_id = cand_ref
    if not tx_id:
        for ln in lines:
            if re.fullmatch(r"\d{10,16}", ln.strip()) and not phone_pat.search(ln.strip()):
                tx_id = ln.strip()
                break

    is_failed = any(k in norm_low or k in low for k in ("فشل", "ملغي", "ملغى", "مرفوض", "failed", "cancelled", "declined", "rejected"))
    is_success = any(k in norm_low or k in low for k in (
        "تم الدفع بنجاح", "تم التحويل بنجاح", "تم بنجاح", "عمليه ناجحه", "عملية ناجحة",
        "بنجاح", "successful", "completed", "paid successfully", "transfer successful"
    )) or bool(amt_val > 0 and tx_id and ("@instapay" in low or "powered by ipn" in low))

    app_name = "Unknown"
    if "instapay" in low or "انستاباي" in norm_low or "powered by ipn" in low or "المبلغ الاجمالي المحول" in norm_low:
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
