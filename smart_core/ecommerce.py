"""
E-commerce domain engine (`smart_core.ecommerce`):
  - Dynamic bundles from real live catalog items (server-verified pricing)
  - Loyalty points calculation & redemption
  - Subscription duration parsing, expiry tracking & renewal alerts
  - Verified-buyer-only reviews validation
  - Order invoices (access-verified) & admin financial reports
"""

import html as _html
import re
import time
from datetime import datetime, timedelta, timezone

from smart_core.text_utils import ARABIC_DIGITS_TRANS, _format_egypt_time

EG_TZ = timezone(timedelta(hours=2))


def parse_duration_days(duration_text, name_text="", default_days=None):
    """تحويل مدة الاشتراك إلى عدد أيام فعلي لحساب تاريخ الانتهاء والتذكير بالتجديد."""
    raw = f"{duration_text or ''} {name_text or ''}".translate(ARABIC_DIGITS_TRANS).lower()
    if any(k in raw for k in ("lifetime", "مدى الحياة", "دائم")):
        return default_days
    m_yr = re.search(r"(\d+)\s*(?:year|years|yr|سنة|سنين|سنه|عام)|\b(\d+)\s*y\b", raw)
    if m_yr:
        return int(m_yr.group(1) or m_yr.group(2)) * 365
    if any(k in raw for k in ("سنة", "سنوي", "1y", "yearly", "annual")):
        return 365
    m_mo = re.search(r"(\d+)\s*(?:month|months|mo|شهر|شهور|اشهر|أشهر)|\b(\d+)\s*m\b", raw)
    if m_mo:
        return int(m_mo.group(1) or m_mo.group(2)) * 30
    if any(k in raw for k in ("شهرين", "2m")):
        return 60
    if any(k in raw for k in ("شهر", "monthly")):
        return 30
    m_wk = re.search(r"(\d+)\s*(?:week|weeks|wk|اسبوع|أسبوع)|\b(\d+)\s*w\b", raw)
    if m_wk:
        return int(m_wk.group(1) or m_wk.group(2)) * 7
    if any(k in raw for k in ("اسبوعين", "أسبوعين")):
        return 14
    if any(k in raw for k in ("اسبوع", "أسبوع", "weekly")):
        return 7
    m_dy = re.search(r"(\d+)\s*(?:day|days|يوم|ايام|أيام)|\b(\d+)\s*d\b", raw)
    if m_dy:
        return int(m_dy.group(1) or m_dy.group(2))
    return default_days


def _parse_order_ts(date_str):
    src = str(date_str or "").strip().translate(ARABIC_DIGITS_TRANS)
    if not src:
        return None
    if "T" in src and len(src) >= 16:
        src_clean = src.replace("T", " ").split(".")[0].rstrip("Z")
    else:
        src_clean = src
    for fmt in (
        "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d",
        "%y-%m-%d %H:%M:%S", "%y-%m-%d %H:%M", "%y-%m-%d",
        "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y",
    ):
        try:
            dt = datetime.strptime(src_clean[:19].strip(), fmt)
            return dt.replace(tzinfo=EG_TZ).timestamp()
        except Exception:
            try:
                dt = datetime.strptime(src_clean.split(" ")[0].strip(), fmt)
                return dt.replace(tzinfo=EG_TZ).timestamp()
            except Exception:
                continue
    return None


def compute_order_renewal(date_str, service_name="", duration_hint="", default_days=30, reminded_map=None, order_id="", now_t=None):
    """حساب تاريخ الشراء وميعاد التجديد المتوقع وعدد الأيام المتبقية لأي طلب عميل."""
    rem = reminded_map if isinstance(reminded_map, dict) else {}
    rem_at = str(rem.get(str(order_id or "")) or "")
    days = parse_duration_days(duration_hint, service_name, default_days=default_days)
    start_ts = _parse_order_ts(date_str)
    if not start_ts or not days or days <= 0:
        return {
            "duration_days": days or (default_days or 0),
            "started_at": str(date_str or "")[:10],
            "renewal_at": "",
            "days_left": None,
            "renewal_status": "",
            "reminded_at": rem_at,
        }
    cur_t = float(now_t) if now_t is not None else time.time()
    exp_ts = start_ts + days * 86400
    days_left = round((exp_ts - cur_t) / 86400.0, 1)
    r_status = "expired" if days_left < 0 else ("expiring_soon" if days_left <= 5 else "active")
    return {
        "duration_days": int(days),
        "started_at": _format_egypt_time(start_ts)[:10],
        "renewal_at": _format_egypt_time(exp_ts)[:10],
        "days_left": days_left,
        "renewal_status": r_status,
        "reminded_at": rem_at,
    }


def build_user_subscriptions(user_orders, web_orders, services_catalog=None, sub_state=None, target_uid=None):
    """استخراج الاشتراكات الحقيقية ذات المدة المحددة وحالة التجديد بدون أي بيانات وهمية."""
    sub_state = sub_state if isinstance(sub_state, dict) else {}
    reminded_map = sub_state.get("reminded") if isinstance(sub_state.get("reminded"), dict) else {}
    srv_dur = {}
    for s in (services_catalog or []):
        if isinstance(s, dict):
            sid = str(s.get("id") or s.get("product_id") or "")
            if sid:
                srv_dur[sid] = str(s.get("duration") or "")

    now_t = time.time()
    subs = []
    seen_oids = set()

    def _push_sub(oid, uid_s, uname, sid, sname, price_val, date_str, status_s):
        if oid in seen_oids:
            return
        if target_uid is not None and str(uid_s) != str(target_uid):
            return
        st_l = str(status_s or "").lower()
        if st_l in ("failed", "cancelled", "refunded", "rejected", "pending_verification"):
            return
        dur_hint = srv_dur.get(str(sid or ""), "")
        days = parse_duration_days(dur_hint, sname)
        if not days or days < 3:
            return
        start_ts = _parse_order_ts(date_str)
        if not start_ts:
            return
        exp_ts = start_ts + days * 86400
        days_left = round((exp_ts - now_t) / 86400.0, 1)
        if days_left < -30:
            return
        sub_status = "expired" if days_left < 0 else ("expiring_soon" if days_left <= 5 else "active")
        seen_oids.add(oid)
        subs.append({
            "order_id": oid,
            "user_id": str(uid_s),
            "username": str(uname or ""),
            "service_id": str(sid or ""),
            "service_name": str(sname or "اشتراك"),
            "price_egp": round(float(price_val or 0.0), 2),
            "duration_days": days,
            "started_at": _format_egypt_time(start_ts)[:10],
            "expires_at": _format_egypt_time(exp_ts)[:10],
            "days_left": days_left,
            "status": sub_status,
            "reminded_at": str(reminded_map.get(oid) or ""),
        })

    for uid_k, olist in (user_orders.items() if isinstance(user_orders, dict) else []):
        for idx, o in enumerate(olist or []):
            if not isinstance(o, dict):
                continue
            oid = str(o.get("order_id") or f"uord_{uid_k}_{idx}")
            _push_sub(
                oid, uid_k, o.get("username") or "", o.get("service_id") or "",
                o.get("service_name") or "", o.get("price") or 0.0,
                o.get("date") or "", o.get("status") or "completed",
            )

    for oid_w, wo in (web_orders.items() if isinstance(web_orders, dict) else []):
        if not isinstance(wo, dict):
            continue
        uid_w = str(wo.get("telegram_id") or "")
        for idx, it in enumerate(wo.get("items") or []):
            if not isinstance(it, dict):
                continue
            _push_sub(
                f"{oid_w}_{idx}", uid_w, wo.get("customer_name") or "", it.get("id") or "",
                it.get("name") or "", float(it.get("price") or 0.0) * int(it.get("quantity") or 1),
                wo.get("date") or "", wo.get("status") or "completed",
            )

    subs.sort(key=lambda x: x["days_left"])
    return subs


def build_live_bundles(services):
    """إنشاء باقات حقيقية متكاملة بخصم 10% انطلاقاً من الخدمات المتاحة فعلياً في الكتالوج."""
    avail = [
        s for s in (services or [])
        if isinstance(s, dict)
        and s.get("available", True)
        and float(s.get("price_egp") or 0.0) > 0
        and str(s.get("id") or "").strip()
    ]
    if len(avail) < 2:
        return []

    def _find_by_keys(keys, exclude_ids):
        for s in avail:
            sid = str(s["id"])
            if sid in exclude_ids:
                continue
            hay = f"{s.get('name', '')} {s.get('category', '')} {s.get('cat_label', '')}".lower()
            if any(k in hay for k in keys):
                return s
        return None

    specs = [
        ("bundle_ai_creator", "🚀 باقة صناع المحتوى والذكاء الاصطناعي", "ChatGPT + أدوات التصميم والمونتاج معاً", ["chatgpt", "openai", "gpt"], ["capcut", "figma", "eleven", "canva"], 10),
        ("bundle_dev_pro", "💻 باقة المبرمج المحترف", "Claude / Codex مع استضافة وبيئة التطوير", ["claude", "codex", "replit"], ["render", "replit", "chatgpt"], 10),
        ("bundle_student", "🎓 باقة الطالب والبحث العلمي", "شهادات عالمية + تدقيق لغوي وذكاء اصطناعي", ["coursera", "grammarly"], ["chatgpt", "grammarly", "claude"], 10),
        ("bundle_media", "🎵 باقة الترفيه والاتصالات", "تطبيقات البث والاتصال بأفضل توفير", ["spotify", "shahid"], ["telegram", "vpn", "nord", "proton"], 10),
    ]
    bundles = []
    for bid, title, desc, keys_a, keys_b, disc_pct in specs:
        picked = []
        used_ids = set()
        first = _find_by_keys(keys_a, used_ids)
        if first:
            picked.append(first)
            used_ids.add(str(first["id"]))
        second = _find_by_keys(keys_b, used_ids)
        if second:
            picked.append(second)
            used_ids.add(str(second["id"]))
        if len(picked) == 2:
            orig = round(sum(float(x["price_egp"]) for x in picked), 2)
            disc_amt = round(orig * (disc_pct / 100.0), 2)
            bundles.append({
                "id": bid,
                "title": title,
                "description": desc,
                "discount_percent": disc_pct,
                "original_total": orig,
                "discount_amount": disc_amt,
                "bundle_price": round(orig - disc_amt, 2),
                "items": [
                    {
                        "id": str(x["id"]),
                        "name": str(x.get("name") or ""),
                        "price_egp": float(x["price_egp"]),
                        "logo_url": str(x.get("logo_url") or "./bot_logo.png"),
                    }
                    for x in picked
                ],
            })
    return bundles


def compute_bundle_discount(sanitized_items, bundles):
    """حساب خصم الباقات تلقائياً على السيرفر إذا ضمّت السلة جميع عناصر أي باقة متاحة."""
    cart_qty_map = {}
    for it in (sanitized_items or []):
        sid = str(it.get("id") or "")
        cart_qty_map[sid] = cart_qty_map.get(sid, 0) + int(it.get("quantity") or 1)
    best_disc = 0.0
    matched_bundle_title = ""
    for b in (bundles or []):
        b_ids = [str(bi["id"]) for bi in (b.get("items") or [])]
        if b_ids and all(cart_qty_map.get(bid, 0) >= 1 for bid in b_ids):
            if float(b.get("discount_amount") or 0.0) > best_disc:
                best_disc = float(b["discount_amount"])
                matched_bundle_title = str(b.get("title") or "")
    return round(best_disc, 2), matched_bundle_title


def calculate_loyalty_award(paid_egp):
    """منح نقطة ولاء واحدة مقابل كل 10 جنيه مدفوعة فعلياً."""
    try:
        v = float(paid_egp or 0.0)
        return max(0, int(v // 10.0))
    except Exception:
        return 0


def calculate_loyalty_redemption(available_points, order_amount_egp):
    """حساب خصم نقاط الولاء (1 نقطة = 0.25 EGP، بحد أقصى 50% من قيمة الطلب)."""
    try:
        pts = max(0, int(available_points or 0))
        amt = max(0.0, float(order_amount_egp or 0.0))
    except Exception:
        return 0, 0.0
    if pts <= 0 or amt <= 0:
        return 0, 0.0
    max_egp_disc = round(amt * 0.5, 2)
    max_usable_pts = int(max_egp_disc / 0.25)
    used_pts = min(pts, max_usable_pts)
    disc_egp = round(used_pts * 0.25, 2)
    return used_pts, disc_egp


def can_user_review_service(uid_str, service_id, user_orders, web_orders):
    """التحقق الصارم من أن العميل قام فعلاً بشراء هذا المنتج قبل السماح له بالتقييم."""
    uid_clean = str(uid_str or "").strip()
    sid_clean = str(service_id or "").strip()
    if not uid_clean or not sid_clean:
        return False, ""
    for o in (user_orders.get(uid_clean, []) if isinstance(user_orders, dict) else []):
        if not isinstance(o, dict):
            continue
        st = str(o.get("status") or "completed").lower()
        if st in ("failed", "cancelled", "refunded", "rejected"):
            continue
        if str(o.get("service_id") or "") == sid_clean:
            return True, str(o.get("order_id") or "")
        for it in (o.get("items") or []):
            if isinstance(it, dict) and str(it.get("id") or "") == sid_clean:
                return True, str(o.get("order_id") or "")
    for oid_w, wo in (web_orders.items() if isinstance(web_orders, dict) else []):
        if not isinstance(wo, dict):
            continue
        if str(wo.get("telegram_id") or "") != uid_clean:
            continue
        st = str(wo.get("status") or "").lower()
        if st in ("failed", "cancelled", "refunded", "rejected", "pending_verification"):
            continue
        for it in (wo.get("items") or []):
            if isinstance(it, dict) and str(it.get("id") or "") == sid_clean:
                return True, str(oid_w)
    return False, ""


def compute_order_timeline(status):
    """بناء خط زمني لتتبع مراحل تنفيذ الطلب في لوحة العميل والفاتورة."""
    st = str(status or "pending").lower()
    if st in ("cancelled", "failed", "refunded", "rejected"):
        return [
            {"key": "created", "label": "تم تسجيل الطلب", "done": True},
            {"key": "cancelled", "label": f"حالة الطلب: {st}", "done": True, "error": True},
        ]
    paid_done = st in ("paid", "processing", "ready", "completed")
    proc_done = st in ("processing", "ready", "completed")
    comp_done = st in ("completed",)
    return [
        {"key": "created", "label": "تم إنشاء الطلب", "done": True},
        {"key": "payment", "label": "تأكيد الدفع على السيرفر", "done": paid_done},
        {"key": "provisioning", "label": "تجهيز وتفعيل الخدمة", "done": proc_done},
        {"key": "delivered", "label": "مكتمل وتم التسليم", "done": comp_done},
    ]


def render_order_invoice_html(inv):
    """إنشاء فاتورة ضريبية/إلكترونية احترافية جاهزة للطباعة والحفظ كـ PDF."""
    oid = _html.escape(str(inv.get("order_id") or ""))
    store = _html.escape(str(inv.get("store_name") or "SMART SERVICE"))
    date_s = _html.escape(str(inv.get("date") or ""))
    cust = _html.escape(str(inv.get("customer_label") or "Customer"))
    pay_m = _html.escape(str(inv.get("payment_method") or "wallet"))
    st = _html.escape(str(inv.get("status") or "pending"))
    rows = ""
    for it in (inv.get("items") or []):
        nm = _html.escape(str(it.get("name") or "خدمة رقمية"))
        qty = int(it.get("quantity") or 1)
        pr = round(float(it.get("price") or 0.0), 2)
        rows += f"<tr><td>{nm}</td><td>{qty}</td><td>{pr:g} EGP</td><td>{round(pr * qty, 2):g} EGP</td></tr>"
    total_s = f"{round(float(inv.get('total_amount') or 0.0), 2):g} EGP"
    disc_val = round(float(inv.get("discount_amount") or 0.0), 2)
    disc_row = f"<p><b>الخصم / النقاط:</b> -{disc_val:g} EGP</p>" if disc_val > 0 else ""
    return f"""<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>Invoice {oid}</title>
<style>body{{font-family:system-ui,-apple-system,sans-serif;background:#f8fafc;color:#0f172a;padding:24px}}
.box{{max-width:720px;margin:0 auto;background:#fff;border:1px solid #cbd5e1;border-radius:14px;padding:28px}}
h1{{margin:0 0 6px;color:#0ea5e9;font-size:22px}}table{{width:100%;border-collapse:collapse;margin:16px 0}}
th,td{{border-bottom:1px solid #e2e8f0;padding:10px;text-align:right;font-size:14px}}th{{background:#f1f5f9}}
.tot{{font-size:20px;font-weight:800;color:#059669}}.btn{{background:#0ea5e9;color:#fff;border:0;padding:9px 16px;border-radius:8px;cursor:pointer}}
@media print{{.btn{{display:none}}body{{background:#fff;padding:0}}.box{{border:0}}}}</style></head>
<body><div class="box"><div style="display:flex;justify-content:space-between;align-items:center">
<div><h1>🧾 فاتورة طلب إلكترونية — {store}</h1><div>رقم الفاتورة / الطلب: <b>{oid}</b></div></div>
<button class="btn" onclick="window.print()">🖨️ طباعة / حفظ PDF</button></div>
<hr style="border:0;border-top:1px solid #e2e8f0;margin:14px 0">
<p><b>العميل:</b> {cust} &nbsp;|&nbsp; <b>التاريخ:</b> {date_s}</p>
<p><b>وسيلة الدفع:</b> {pay_m} &nbsp;|&nbsp; <b>حالة الطلب:</b> {st}</p>
<table><thead><tr><th>الخدمة</th><th>الكمية</th><th>سعر الوحدة</th><th>الإجمالي</th></tr></thead><tbody>{rows}</tbody></table>
{disc_row}<div class="tot">الإجمالي المدفوع: {total_s}</div>
<p style="font-size:12px;color:#64748b;margin-top:18px">تم إصدار هذه الفاتورة إلكترونياً من {store}. لأي دعم تواصل عبر البوت الرسمي.</p>
</div></body></html>"""
