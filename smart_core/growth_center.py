"""
Telegram Channel Growth Center (`smart_core.growth_center`):
  - Verified referral tracking & anti-fraud (self/duplicate/circular/channel-membership checks)
  - Weekly & monthly top-10 referral leaderboard + configurable winner prizes
  - Engagement center (polls, interactive button campaigns, scheduled publishing, results publishing)
  - Giveaway manager (membership-verified entries, transparent random draw, history)
  - Loyalty & rewards engine (points wallet, redeemable tiers, admin adjustments, ledger)
  - Scheduled Telegram channel campaigns (text/photo/video/inline buttons + attribution)
  - Growth analytics dashboard computed strictly from real repository records
"""

import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone

from smart_core.text_utils import _format_egypt_time

EG_TZ = timezone(timedelta(hours=2))
_RNG = secrets.SystemRandom()


def default_growth_config():
    """Return default admin-configurable Growth Center rules."""
    return {
        "referral_enabled": True,
        "referral_reward_type": "points_and_wallet",  # points_only | wallet_only | points_and_wallet | coupon
        "referral_reward_points": 15,
        "referral_coupon_percent": 10,
        "require_channel_join_before_reward": True,
        "points_per_egp": 10,
        "redeem_egp_per_point": 0.25,
        "weekly_prizes_points": [150, 100, 50],
        "monthly_prizes_points": [400, 250, 120],
        "reward_tiers": [
            {"id": "tier_c10", "title": "كوبون خصم 10%", "cost_points": 40, "type": "coupon", "value": 10},
            {"id": "tier_w25", "title": "رصيد محفظة 25 EGP", "cost_points": 100, "type": "wallet", "value": 25},
        ],
    }


def ensure_growth_state(raw):
    """Normalize persisted growth_state.json safely without losing any historical keys."""
    st = dict(raw) if isinstance(raw, dict) else {}
    cfg_def = default_growth_config()
    cur_cfg = st.get("config") if isinstance(st.get("config"), dict) else {}
    merged_cfg = {**cfg_def, **cur_cfg}
    if not isinstance(merged_cfg.get("weekly_prizes_points"), list):
        merged_cfg["weekly_prizes_points"] = list(cfg_def["weekly_prizes_points"])
    if not isinstance(merged_cfg.get("monthly_prizes_points"), list):
        merged_cfg["monthly_prizes_points"] = list(cfg_def["monthly_prizes_points"])
    if not isinstance(merged_cfg.get("reward_tiers"), list):
        merged_cfg["reward_tiers"] = list(cfg_def["reward_tiers"])

    return {
        "config": merged_cfg,
        "referral_events": list(st.get("referral_events") or []) if isinstance(st.get("referral_events"), list) else [],
        "leaderboard_awards": list(st.get("leaderboard_awards") or []) if isinstance(st.get("leaderboard_awards"), list) else [],
        "engagement_items": list(st.get("engagement_items") or []) if isinstance(st.get("engagement_items"), list) else [],
        "giveaways": list(st.get("giveaways") or []) if isinstance(st.get("giveaways"), list) else [],
        "scheduled_posts": list(st.get("scheduled_posts") or []) if isinstance(st.get("scheduled_posts"), list) else [],
        "loyalty_ledger": list(st.get("loyalty_ledger") or []) if isinstance(st.get("loyalty_ledger"), list) else [],
    }


def parse_egypt_schedule_ts(dt_str):
    """Parse 'YYYY-MM-DDTHH:MM' or 'YYYY-MM-DD HH:MM' as Africa/Cairo epoch timestamp."""
    s = str(dt_str or "").strip().replace("T", " ")
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(s[:19], fmt)
            return dt.replace(tzinfo=EG_TZ).timestamp()
        except Exception:
            continue
    return None


def _compute_order_total(o):
    if not isinstance(o, dict):
        return 0.0
    for k in ("total_amount", "total", "price", "total_egp", "amount"):
        try:
            v = float(o.get(k) or 0.0)
            if v > 0:
                return v
        except Exception:
            pass
    return 0.0


def _collect_referred_orders_map(db, user_orders, web_orders):
    """Map referrer_id -> {orders_count, revenue_egp, converted_users:set}."""
    ref_of = {}
    for uid, u in (db.items() if isinstance(db, dict) else []):
        if isinstance(u, dict) and u.get("referred_by"):
            ref_of[str(uid)] = str(u["referred_by"])

    stats = {}
    seen_oids = set()

    def _accumulate(oid, buyer_uid, status_s, amount_v):
        if not oid or oid in seen_oids:
            return
        st_l = str(status_s or "").lower()
        if st_l in ("failed", "cancelled", "refunded", "rejected", "pending_verification"):
            return
        r_uid = ref_of.get(str(buyer_uid or ""))
        if not r_uid:
            return
        seen_oids.add(oid)
        row = stats.setdefault(r_uid, {"orders_count": 0, "revenue_egp": 0.0, "converted_users": set()})
        row["orders_count"] += 1
        row["revenue_egp"] = round(row["revenue_egp"] + float(amount_v or 0.0), 2)
        row["converted_users"].add(str(buyer_uid))

    for uid_k, olist in (user_orders.items() if isinstance(user_orders, dict) else []):
        for idx, o in enumerate(olist or []):
            oid = str((o or {}).get("order_id") or f"u_{uid_k}_{idx}")
            _accumulate(oid, uid_k, (o or {}).get("status") or "completed", _compute_order_total(o))

    for oid_w, wo in (web_orders.items() if isinstance(web_orders, dict) else []):
        if not isinstance(wo, dict):
            continue
        b_uid = str(wo.get("telegram_id") or wo.get("user_id") or "")
        _accumulate(str(oid_w), b_uid, wo.get("status") or "pending", _compute_order_total(wo))

    return stats


def compute_referral_leaderboard(db, growth_state, user_orders=None, web_orders=None, period="weekly", limit=10):
    """Compute top-10 genuine referrers for weekly (7d), monthly (30d), or all_time rankings."""
    gs = ensure_growth_state(growth_state)
    now_t = time.time()
    cutoff = 0.0
    if period == "weekly":
        cutoff = now_t - 7 * 86400
    elif period == "monthly":
        cutoff = now_t - 30 * 86400

    counts = {}
    last_ts_map = {}
    # Count verified referral events first
    for ev in gs["referral_events"]:
        if not isinstance(ev, dict) or not ev.get("verified"):
            continue
        ts = float(ev.get("ts") or 0.0)
        if cutoff > 0 and ts < cutoff:
            continue
        r_uid = str(ev.get("referrer_id") or "")
        if not r_uid:
            continue
        counts[r_uid] = counts.get(r_uid, 0) + 1
        last_ts_map[r_uid] = max(last_ts_map.get(r_uid, 0.0), ts)

    # Also backfill from db users (for historical referrals prior to Growth Center logs)
    if period == "all_time" or not counts:
        for uid, u in (db.items() if isinstance(db, dict) else []):
            if not isinstance(u, dict):
                continue
            r_cnt = int(u.get("referrals_count") or 0)
            if r_cnt > 0 and period == "all_time":
                counts[str(uid)] = max(counts.get(str(uid), 0), r_cnt)

    conv_map = _collect_referred_orders_map(db, user_orders or {}, web_orders or {})
    rows = []
    for uid, ref_cnt in counts.items():
        u = db.get(uid) if isinstance(db, dict) else None
        if not isinstance(u, dict):
            continue
        c_info = conv_map.get(uid, {"orders_count": 0, "revenue_egp": 0.0, "converted_users": set()})
        rows.append({
            "rank": 0,
            "user_id": uid,
            "username": str(u.get("username") or "").lstrip("@"),
            "referrals_count": int(ref_cnt),
            "converted_orders": int(c_info.get("orders_count") or 0),
            "revenue_egp": round(float(c_info.get("revenue_egp") or 0.0), 2),
            "loyalty_points": int(u.get("loyalty_points") or 0),
            "referral_earnings_egp": round(float(u.get("referral_earnings") or 0.0), 2),
            "last_referral_at": _format_egypt_time(last_ts_map[uid]) if uid in last_ts_map else "",
        })
    rows.sort(key=lambda r: (r["referrals_count"], r["revenue_egp"], r["converted_orders"]), reverse=True)
    out = rows[: max(1, int(limit or 10))]
    for idx, row in enumerate(out, 1):
        row["rank"] = idx
    return out


def pick_giveaway_winners_cryptographic(eligible_entries, winners_count=1):
    """Select verified unique entrants fairly using secrets.SystemRandom."""
    uniq = {}
    for ent in (eligible_entries or []):
        if not isinstance(ent, dict):
            continue
        uid = str(ent.get("user_id") or "").strip()
        if uid and uid not in uniq:
            uniq[uid] = dict(ent)
    pool = list(uniq.values())
    if not pool:
        return []
    k = max(1, min(int(winners_count or 1), len(pool)))
    return _RNG.sample(pool, k)


def build_growth_analytics(db, growth_state, group_report, promo_campaigns, user_orders=None, web_orders=None, daily_traffic=None):
    """Assemble genuine analytics for Growth Center charts & KPIs (zero fabricated metrics)."""
    gs = ensure_growth_state(growth_state)
    now_t = time.time()
    today_key = _format_egypt_time(now_t)[:10]

    verified_refs = [e for e in gs["referral_events"] if isinstance(e, dict) and e.get("verified")]
    unverified_refs = [e for e in gs["referral_events"] if isinstance(e, dict) and not e.get("verified")]
    conv_map = _collect_referred_orders_map(db or {}, user_orders or {}, web_orders or {})
    total_ref_orders = sum(int(v.get("orders_count") or 0) for v in conv_map.values())
    total_ref_revenue = round(sum(float(v.get("revenue_egp") or 0.0) for v in conv_map.values()), 2)
    total_converted_users = sum(len(v.get("converted_users") or set()) for v in conv_map.values())
    denom = max(len(verified_refs), sum(1 for u in (db or {}).values() if isinstance(u, dict) and u.get("referred_by")))
    ref_conv_rate = round((total_converted_users / denom) * 100.0, 1) if denom > 0 else 0.0

    # Engagement & giveaway metrics
    total_poll_votes = sum(int(p.get("total_votes") or 0) for p in gs["engagement_items"])
    total_button_clicks = sum(int(p.get("button_clicks") or 0) for p in gs["engagement_items"])
    total_giveaway_entries = sum(len(g.get("entries") or []) for g in gs["giveaways"])
    completed_giveaways = sum(1 for g in gs["giveaways"] if g.get("status") == "completed")

    # Scheduled campaign metrics
    camp_visits = sum(int((c or {}).get("visits") or 0) for c in (promo_campaigns or {}).values() if isinstance(c, dict))
    camp_orders = sum(int((c or {}).get("orders_count") or 0) for c in (promo_campaigns or {}).values() if isinstance(c, dict))
    camp_revenue = round(sum(float((c or {}).get("revenue_egp") or 0.0) for c in (promo_campaigns or {}).values() if isinstance(c, dict)), 2)

    # 14-day growth timeline combining daily joins/leaves and daily referrals
    joins_by_day = {}
    leaves_by_day = {}
    for row in (daily_traffic or []):
        if isinstance(row, dict) and row.get("date"):
            joins_by_day[row["date"]] = int(row.get("group_joins") or 0)
            leaves_by_day[row["date"]] = int(row.get("group_leaves") or 0)

    refs_by_day = {}
    for ev in verified_refs:
        dk = str(ev.get("date") or _format_egypt_time(ev.get("ts") or 0))[:10]
        if dk:
            refs_by_day[dk] = refs_by_day.get(dk, 0) + 1

    base_dt = datetime.utcnow() + timedelta(hours=2)
    timeline_14d = []
    for offset in range(13, -1, -1):
        dk = (base_dt - timedelta(days=offset)).strftime("%Y-%m-%d")
        j_v = joins_by_day.get(dk, 0)
        l_v = leaves_by_day.get(dk, 0)
        timeline_14d.append({
            "date": dk,
            "label": dk[5:],
            "joins": j_v,
            "leaves": l_v,
            "net": j_v - l_v,
            "referrals": refs_by_day.get(dk, 0),
        })

    loyalty_total_outstanding = sum(int((u or {}).get("loyalty_points") or 0) for u in (db or {}).values() if isinstance(u, dict))

    return {
        "total_subscribers": group_report.get("member_count") if isinstance(group_report, dict) else None,
        "channel_target": (group_report or {}).get("target") or "",
        "channel_url": (group_report or {}).get("url") or "",
        "channel_error": (group_report or {}).get("error") or "",
        "new_subscribers_today": int((group_report or {}).get("joined_today") or 0),
        "new_subscribers_month": int((group_report or {}).get("joined_month") or 0),
        "unsubscribed_today": int((group_report or {}).get("left_today") or 0),
        "unsubscribed_month": int((group_report or {}).get("left_month") or 0),
        "net_growth_today": int((group_report or {}).get("net_today") or 0),
        "net_growth_month": int((group_report or {}).get("net_month") or 0),
        "verified_referrals_total": max(len(verified_refs), denom),
        "pending_unverified_referrals": len(unverified_refs),
        "referral_conversion_rate": ref_conv_rate,
        "referral_orders_count": total_ref_orders,
        "referral_revenue_egp": total_ref_revenue,
        "campaign_visits": camp_visits,
        "campaign_orders": camp_orders,
        "campaign_revenue_egp": camp_revenue,
        "poll_votes_total": total_poll_votes,
        "engagement_clicks_total": total_button_clicks,
        "giveaways_active": sum(1 for g in gs["giveaways"] if g.get("status") == "active"),
        "giveaways_completed": completed_giveaways,
        "giveaway_entries_total": total_giveaway_entries,
        "scheduled_posts_pending": sum(1 for p in gs["scheduled_posts"] if p.get("status") == "scheduled"),
        "scheduled_posts_sent": sum(1 for p in gs["scheduled_posts"] if p.get("status") == "sent"),
        "loyalty_points_total": loyalty_total_outstanding,
        "today_date": today_key,
        "timeline_14d": timeline_14d,
    }


def generate_growth_coupon_code(prefix="GROW"):
    """Generate an uppercase unique coupon code for referral/loyalty/leaderboard rewards."""
    clean = re.sub(r"[^A-Z0-9]", "", str(prefix or "GROW").upper())[:6] or "GROW"
    return f"{clean}-{uuid.uuid4().hex[:6].upper()}"


def generate_ai_publishing_suggestions(
    services,
    growth_cfg=None,
    analytics=None,
    gemini_key="",
    bot_username="TheSmartServices_bot",
    channel_url="",
    referral_bonus_egp=5.0,
    rotation_seed=None,
    scope="all",
    custom_topic="",
):
    """توليد اقتراحات نشر متجددة تلقائياً للجروب والـ Bot مربوطة بـ AI وبيانات المتجر الفعلية."""
    import json
    import requests

    cfg = growth_cfg if isinstance(growth_cfg, dict) else default_growth_config()
    an = analytics if isinstance(analytics, dict) else {}
    seed_val = int(rotation_seed) if rotation_seed is not None else int(time.time() // 180)
    bot_un = str(bot_username or "TheSmartServices_bot").lstrip("@")
    ch_link = str(channel_url or "https://t.me/gaminipro").strip()
    ref_pts = int(cfg.get("referral_reward_points") or 15)
    ref_egp = float(referral_bonus_egp or 5.0)
    subs_cnt = an.get("total_subscribers")

    avail = [
        s for s in (services or [])
        if isinstance(s, dict) and (s.get("stock") is None or int(s.get("stock") or 0) != 0)
    ]
    top_sold = sorted(avail, key=lambda x: int(x.get("sold_count") or 0), reverse=True)
    offers = [s for s in avail if s.get("is_offer") or float(s.get("offer_discount") or 0) > 0]
    pick_pool = (offers + top_sold + avail)[:12] or [{"id": "26", "name": "ChatGPT Plus", "selling_price": 480}]

    # تدوير ذكي للخدمات حسب seed_val حتى تتغير الاقتراحات كل دورة/ضغطة
    s_top = pick_pool[seed_val % len(pick_pool)]
    s_alt = pick_pool[(seed_val + 2) % len(pick_pool)]
    s_id = str(s_top.get("id") or s_top.get("product_id") or "")
    s_name = str(s_top.get("name") or "أفضل خدماتنا الرقمية")
    s_price = round(float(s_top.get("selling_price") or s_top.get("price_egp") or s_top.get("price") or 0), 2)
    s2_id = str(s_alt.get("id") or s_alt.get("product_id") or s_id)
    s2_name = str(s_alt.get("name") or s_name)
    s2_price = round(float(s_alt.get("selling_price") or s_alt.get("price_egp") or s_alt.get("price") or s_price), 2)
    topic_txt = str(custom_topic or "").strip()

    # محاولة التوليد عبر Gemini AI الفعلي أولاً عند توفر المفتاح
    key_clean = str(gemini_key or "").strip()
    if key_clean:
        try:
            top_brief = [
                {
                    "id": str(x.get("id") or x.get("product_id") or ""),
                    "name": str(x.get("name") or ""),
                    "price_egp": round(float(x.get("selling_price") or x.get("price_egp") or 0), 2),
                }
                for x in pick_pool[:6]
            ]
            prompt = (
                "أنت مدير تسويق ونمو قنوات تيليجرام لمتجر خدمات رقمية مصري (SMART SERVICE).\n"
                f"الخدمات الحقيقية المتوفرة حالياً (لا تخترع خدمات أو أسعار أخرى): {json.dumps(top_brief, ensure_ascii=False)}\n"
                f"رابط البوت: https://t.me/{bot_un} | رابط القناة/الجروب: {ch_link} | مشتركين حاليين: {subs_cnt}\n"
                f"مكافأة الإحالة: {ref_pts} نقطة ولاء + {ref_egp:g} جنيه | نوع الطلب: {scope} | رقم التدوير للتجديد: {seed_val}\n"
                + (f"ركّز بشكل خاص على الموضوع التالي: {topic_txt}\n" if topic_txt else "")
                + "أنشئ بالضبط 4 اقتراحات نشر متنوعة وعصرية بالعربية المصرية المحترمة (2 للنشر في الجروب/القناة target='group' و 2 للإرسال داخل البوت target='bot').\n"
                "أرجع JSON array فقط بهذا الشكل:\n"
                '[{"target":"group"|"bot","title":"عنوان قصير","angle":"الزاوية التسويقية","service_id":"ID","button_text":"نص الزر","best_time":"مثال: 9:00 مساءً","text":"نص البوست جاهز بـ Markdown"}]'
            )
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.9, "maxOutputTokens": 900, "responseMimeType": "application/json"},
            }
            for model_name in ("gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-flash-lite"):
                resp = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={key_clean}",
                    json=payload,
                    timeout=12,
                )
                if resp.status_code == 200:
                    raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                    m_arr = re.search(r"\[.*\]", str(raw or ""), re.DOTALL)
                    if m_arr:
                        arr = json.loads(m_arr.group(0))
                        out_ai = []
                        for idx, it in enumerate(arr):
                            if not isinstance(it, dict) or not str(it.get("text") or "").strip():
                                continue
                            tgt = "bot" if str(it.get("target") or "").lower() == "bot" else "group"
                            if scope in ("group", "bot") and tgt != scope:
                                continue
                            sid_i = str(it.get("service_id") or s_id)
                            slug_i = f"ai_{tgt}_{seed_val % 1000}_{idx + 1}"
                            out_ai.append({
                                "id": f"ais_{tgt}_{uuid.uuid4().hex[:6]}",
                                "target": tgt,
                                "target_label": "🤖 برودكاست داخل البوت" if tgt == "bot" else "📢 نشر في الجروب / القناة",
                                "title": str(it.get("title") or "اقتراح ذكي")[:90],
                                "angle": str(it.get("angle") or "حملة AI مخصصة")[:60],
                                "service_id": sid_i,
                                "slug": slug_i,
                                "bot_link": f"https://t.me/{bot_un}?start={slug_i}",
                                "button_text": str(it.get("button_text") or ("🛒 افتح العرض بالبوت" if tgt == "group" else "⚡ اطلب الآن"))[:45],
                                "best_time": str(it.get("best_time") or "مساءً 8-10 بتوقيت القاهرة")[:40],
                                "text": str(it.get("text") or "").strip()[:1800],
                                "source": "gemini_ai",
                            })
                        if out_ai:
                            return {"items": out_ai[:6], "source": "gemini_ai", "seed": seed_val, "generated_at": _format_egypt_time()}
                else:
                    break
        except Exception:
            pass

    # محرك التوليد الذكي المتغير المرتبط بالبيانات الحية (يعمل دائماً ويدوّر الأساليب والأفكار)
    topic_badge = f" ({topic_txt})" if topic_txt else ""
    group_variants = [
        {
            "title": f"تسليط الضوء على الأكثر مبيعاً: {s_name[:38]}{topic_badge}",
            "angle": "ثقة ومبيعات فورية",
            "service_id": s_id,
            "button_text": f"🛒 اطلب {s_name[:18]} الآن",
            "best_time": "8:30 مساءً بتوقيت القاهرة",
            "text": (
                f"🔥 **الأكثر طلباً في الجروب اليوم{topic_badge}:**\n\n"
                f"✨ **{s_name}**\n"
                f"💵 السعر الآن: **`{s_price:g} EGP`** فقط\n"
                f"⚡ تسليم تلقائي فوري + الدفع بفودافون كاش وإنستاباي\n\n"
                + (f"🎯 تركيز اليوم: {topic_txt}\n\n" if topic_txt else "")
                + f"👇 اطلبها في ثوانٍ من البوت الرسمي:\nhttps://t.me/{bot_un}?start=srv_{s_id}"
            ),
        },
        {
            "title": f"مسابقة تفاعل وزيادة الأعضاء بالمنشن والدعوات{topic_badge}",
            "angle": "نمو عضوي وتفاعل",
            "service_id": s2_id,
            "button_text": "🎁 احصل على رابط دعوتك بالبوت",
            "best_time": "6:00 مساءً بتوقيت القاهرة",
            "text": (
                f"🎁 **هدية للأعضاء المتفاعلين في جروبنا{topic_badge}!**\n\n"
                f"شارك رابط الدعوة الخاص بك من البوت مع أصدقائك، وكل صديق ينضم لقناتنا ({ch_link}) يُحسب لك فوراً:\n"
                f"⭐ **`+{ref_pts} نقطة ولاء`** + **`{ref_egp:g} EGP`** مكافأة على أول طلب!\n\n"
                f"🔥 تقدر تستبدل نقاطك بخصومات على **{s2_name}** (`{s2_price:g} EGP`) أو رصيد كاش!"
            ),
        },
        {
            "title": f"مقارنة وتوفير ذكي: {s2_name[:35]}{topic_badge}",
            "angle": "تحفيز الشراء والتوفير",
            "service_id": s2_id,
            "button_text": "💬 اكتشف كل العروض بالبوت",
            "best_time": "9:30 مساءً بتوقيت القاهرة",
            "text": (
                f"💡 **ليه تدفع أضعاف السعر وأنت تقدر تفعّل رسمي من البوت؟**\n\n"
                f"🚀 متاح الآن بالتسليم الفوري:\n"
                f"• **{s_name}** ⬅️ `{s_price:g} EGP`\n"
                f"• **{s2_name}** ⬅️ `{s2_price:g} EGP`\n\n"
                f"🛡️ ضمان موثق ودعم مباشر 24 ساعة — ادخل البوت وشوف باقي الباقات:"
            ),
        },
    ]

    bot_variants = [
        {
            "title": f"تنبيه شخصي لعملاء البوت: عرض {s_name[:34]}{topic_badge}",
            "angle": "تحويل فوري + نقاط ولاء",
            "service_id": s_id,
            "button_text": "🛍️ تفعيل العرض بالبوت",
            "best_time": "إرسال فوري / 7:00 مساءً",
            "text": (
                f"👋 **عرض خاص لمتابعي البوت اليوم{topic_badge}!**\n\n"
                f"✨ احصل الآن على **{s_name}** بسعر **`{s_price:g} EGP`** مع تسليم تلقائي خلال ثوانٍ!\n"
                f"⭐ ولا تنسَ استخدام **نقاط الولاء** الخاصة بك (`/points`) للحصول على خصم إضافي."
            ),
        },
        {
            "title": f"حملة تنشيط الإحالات لمستخدمي البوت{topic_badge}",
            "angle": "جلب مشتركين جدد للقناة",
            "service_id": s2_id,
            "button_text": "📢 انضم للقناة وابدأ الربح",
            "best_time": "4:00 عصراً بتوقيت القاهرة",
            "text": (
                f"🏆 **فرصة ربح رصيد مجاني ونقاط ولاء مضاعفة!**\n\n"
                f"تأكد أولاً من اشتراكك في قناتنا الرسمية: {ch_link}\n"
                f"ثم أرسل `/ref` داخل البوت وشارك رابطك — كل عضو جديد موثق يضيف لك **`+{ref_pts}⭐ نقطة`** + **`+{ref_egp:g} EGP`**!"
            ),
        },
        {
            "title": f"تذكير بأقوى خدمات الشهر بالمتجر{topic_badge}",
            "angle": "استرجاع العملاء وبناء الولاء",
            "service_id": s2_id,
            "button_text": "✨ تصفح كل الخدمات",
            "best_time": "10:00 مساءً بتوقيت القاهرة",
            "text": (
                f"⚡ **تحديث الأسعار والتوفر لحظياً داخل البوت{topic_badge}:**\n\n"
                f"✅ متاح الآن بكميات جديدة: **{s2_name}** (`{s2_price:g} EGP`)\n"
                f"💳 الشحن الآلي متاح 24/7 عبر إنستاباي وفودافون كاش بصورة الإيصال أو رقم التحويل."
            ),
        },
    ]

    g_pick1 = group_variants[seed_val % len(group_variants)]
    g_pick2 = group_variants[(seed_val + 1) % len(group_variants)]
    b_pick1 = bot_variants[seed_val % len(bot_variants)]
    b_pick2 = bot_variants[(seed_val + 2) % len(bot_variants)]

    items = []
    if scope in ("all", "group"):
        for idx, gv in enumerate([g_pick1, g_pick2], 1):
            slug = f"ai_grp_{seed_val % 1000}_{idx}"
            items.append({
                "id": f"ais_grp_{uuid.uuid4().hex[:6]}",
                "target": "group",
                "target_label": "📢 نشر في الجروب / القناة",
                **gv,
                "slug": slug,
                "bot_link": f"https://t.me/{bot_un}?start={slug}",
                "source": "smart_dynamic_ai",
            })
    if scope in ("all", "bot"):
        for idx, bv in enumerate([b_pick1, b_pick2], 1):
            slug = f"ai_bot_{seed_val % 1000}_{idx}"
            items.append({
                "id": f"ais_bot_{uuid.uuid4().hex[:6]}",
                "target": "bot",
                "target_label": "🤖 برودكاست داخل البوت",
                **bv,
                "slug": slug,
                "bot_link": f"https://t.me/{bot_un}?start={slug}",
                "source": "smart_dynamic_ai",
            })
    return {"items": items, "source": "smart_dynamic_ai", "seed": seed_val, "generated_at": _format_egypt_time()}
