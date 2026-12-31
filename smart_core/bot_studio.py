# -*- coding: utf-8 -*-
"""SmartServicesBot — Complete Visual Bot Studio V2 Engine.

Includes:
- 30 distinct, Telegram-supported complete presets across 18 bot stages.
- 10 customer profile/membership layouts with 17 configurable fields.
- Universal button schema (official Telegram styles: default/primary/success/danger)
  and validated action allowlist (no arbitrary code or unsafe URLs).
- Safe HTML formatting & variable escaping (Telegram 4096-char limit enforced).
- Persistent SQLite store (WAL + BEGIN IMMEDIATE) with drafts, atomic publishing,
  version history, diff, rollback, import/export, media metadata, and audit logs.
- Zero secret exposure. Visual settings NEVER alter payment verification or balances.
"""

from __future__ import annotations

import copy
import html
import json
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DB_FILENAME = "bot_studio.sqlite3"
TELEGRAM_MAX_LEN = 4096

ALL_STAGES = (
    "main_menu",
    "profile",
    "membership_wallet",
    "recharge_menu",
    "amount_selection",
    "method_selection",
    "payment_instructions",
    "sender_info",
    "receipt_submission",
    "payment_verification",
    "success",
    "failed",
    "manual_review",
    "cancelled",
    "services",
    "orders",
    "referrals",
    "settings",
)

STAGE_GROUPS = {
    "main": ("main_menu", "settings"),
    "profile": ("profile", "membership_wallet"),
    "payment": (
        "recharge_menu", "amount_selection", "method_selection",
        "payment_instructions", "sender_info", "receipt_submission",
        "payment_verification", "success", "failed", "manual_review", "cancelled",
    ),
    "commerce": ("services", "orders", "referrals"),
}

ALLOWED_VARS = (
    "amount",
    "currency",
    "wallet_number",
    "receiver_name",
    "sender_name",
    "sender_phone",
    "transaction_id",
    "customer_name",
    "customer_balance",
    "bot_username",
    "support_username",
    "user_id",
    "username",
    "membership_level",
    "total_spent",
    "total_orders",
    "referral_link",
)

ALLOWED_BUTTON_STYLES = frozenset({"default", "primary", "success", "danger"})
ALLOWED_BUTTON_ACTIONS = frozenset({
    "open_menu", "open_profile", "recharge", "view_services", "view_orders",
    "open_subscriptions", "open_referrals", "copy_text", "open_url",
    "contact_support", "change_language", "return", "cancel", "info_page",
})

PROFILE_LAYOUTS = (
    "membership_wallet",
    "professional_table",
    "branded_banner",
    "minimal_profile",
    "premium_membership",
    "compact_arabic",
    "classic_profile",
    "fintech_wallet",
    "detailed_summary",
    "custom_profile",
)

PROFILE_LAYOUT_LABELS_AR = {
    "membership_wallet": "بطاقة العضوية والمحفظة",
    "professional_table": "جدول احترافي مرتب",
    "branded_banner": "بانر بهوية المتجر",
    "minimal_profile": "بسيط وهادئ",
    "premium_membership": "عضوية فاخرة VIP",
    "compact_arabic": "عربي مختصر",
    "classic_profile": "كلاسيكي تيليجرام",
    "fintech_wallet": "محفظة فينتك حديثة",
    "detailed_summary": "ملخص حساب مفصّل",
    "custom_profile": "تخصيص حر",
}

STAGE_LABELS_AR = {
    "main_menu": "القائمة الرئيسية",
    "profile": "حسابي (الملف)",
    "membership_wallet": "بطاقة المحفظة",
    "recharge_menu": "قائمة الشحن",
    "amount_selection": "اختيار المبلغ",
    "method_selection": "طريقة الدفع",
    "payment_instructions": "تفاصيل التحويل",
    "sender_info": "بيانات المحوّل",
    "receipt_submission": "إرفاق الإيصال",
    "payment_verification": "جاري التحقق",
    "success": "نجاح الشحن",
    "failed": "فشل التحقق",
    "manual_review": "مراجعة يدوية",
    "cancelled": "إلغاء العملية",
    "services": "المتجر والخدمات",
    "orders": "طلباتي",
    "referrals": "الإحالات",
    "settings": "الإعدادات",
}

DEFAULT_PROFILE_FIELDS = [
    {"key": "username", "label_ar": "اسم المستخدم", "label_en": "Username", "enabled": True, "copyable": True, "order": 1},
    {"key": "user_id", "label_ar": "رقم المعرّف", "label_en": "User ID", "enabled": True, "copyable": True, "order": 2},
    {"key": "display_name", "label_ar": "الاسم", "label_en": "Display Name", "enabled": False, "copyable": False, "order": 3},
    {"key": "membership_level", "label_ar": "العضوية", "label_en": "Membership", "enabled": True, "copyable": False, "order": 4},
    {"key": "balance", "label_ar": "الرصيد", "label_en": "Balance", "enabled": True, "copyable": True, "order": 5},
    {"key": "balance_usd", "label_ar": "الرصيد ($)", "label_en": "Balance (USD)", "enabled": False, "copyable": False, "order": 6},
    {"key": "total_deposits", "label_ar": "إجمالي الإيداعات", "label_en": "Total Deposits", "enabled": False, "copyable": False, "order": 7},
    {"key": "total_spent", "label_ar": "إجمالي المشتريات", "label_en": "Total Spent", "enabled": True, "copyable": False, "order": 8},
    {"key": "total_orders", "label_ar": "عدد الطلبات", "label_en": "Total Orders", "enabled": True, "copyable": False, "order": 9},
    {"key": "active_subscriptions", "label_ar": "الاشتراكات النشطة", "label_en": "Active Subscriptions", "enabled": False, "copyable": False, "order": 10},
    {"key": "accepted_referrals", "label_ar": "الإحالات المقبولة", "label_en": "Accepted Referrals", "enabled": False, "copyable": False, "order": 11},
    {"key": "referral_earnings", "label_ar": "أرباح الإحالات", "label_en": "Referral Earnings", "enabled": False, "copyable": False, "order": 12},
    {"key": "registered_at", "label_ar": "تاريخ التسجيل", "label_en": "Registered", "enabled": False, "copyable": False, "order": 13},
    {"key": "last_activity", "label_ar": "آخر نشاط", "label_en": "Last Activity", "enabled": False, "copyable": False, "order": 14},
    {"key": "last_deposit", "label_ar": "آخر إيداع", "label_en": "Last Deposit", "enabled": False, "copyable": False, "order": 15},
    {"key": "deposit_status", "label_ar": "حالة آخر إيداع", "label_en": "Deposit Status", "enabled": False, "copyable": False, "order": 16},
    {"key": "referral_link", "label_ar": "رابط الإحالة", "label_en": "Referral Link", "enabled": False, "copyable": True, "order": 17},
]

_VAR_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")
_ALLOWED_MEDIA_TYPES = frozenset({"logo", "welcome_banner", "profile_banner", "payment_banner", "service_image", "membership_badge", "promo_image", "custom_emoji"})

DEFAULT_PAYMENT_ACCOUNTS = [
    {"id": "vodafone", "name_ar": "فودافون كاش", "name_en": "Vodafone Cash", "receiver_number": "", "receiver_name": "", "address": "", "wallet_id": "wallet1", "instructions_ar": "حوّل المبلغ بالضبط ثم أرسل رقم المحوّل.", "min_egp": 5, "max_egp": 50000, "presets": [10, 50, 100, 200, 500, 1000], "enabled": True, "order": 1, "verified_auto": True},
    {"id": "instapay", "name_ar": "إنستاباي", "name_en": "InstaPay", "receiver_number": "", "receiver_name": "", "address": "", "wallet_id": "ip_main", "instructions_ar": "حوّل عبر إنستاباي ثم اكتب اسمك بالكامل كما يظهر بالتطبيق.", "min_egp": 5, "max_egp": 50000, "presets": [10, 50, 100, 200, 500, 1000], "enabled": True, "order": 2, "verified_auto": False},
    {"id": "orange", "name_ar": "أورنج كاش", "name_en": "Orange Cash", "receiver_number": "", "receiver_name": "", "address": "", "wallet_id": "", "instructions_ar": "حوّل المبلغ ثم أرسل رقم المحوّل.", "min_egp": 5, "max_egp": 50000, "presets": [10, 50, 100, 200, 500, 1000], "enabled": False, "order": 3, "verified_auto": False},
    {"id": "etisalat", "name_ar": "إي آند كاش", "name_en": "e& Cash", "receiver_number": "", "receiver_name": "", "address": "", "wallet_id": "", "instructions_ar": "حوّل المبلغ ثم أرسل رقم المحوّل.", "min_egp": 5, "max_egp": 50000, "presets": [10, 50, 100, 200, 500, 1000], "enabled": False, "order": 4, "verified_auto": False},
    {"id": "we", "name_ar": "وي باي", "name_en": "WE Pay", "receiver_number": "", "receiver_name": "", "address": "", "wallet_id": "", "instructions_ar": "حوّل المبلغ ثم أرسل رقم المحوّل.", "min_egp": 5, "max_egp": 50000, "presets": [10, 50, 100, 200, 500, 1000], "enabled": False, "order": 5, "verified_auto": False},
    {"id": "bank", "name_ar": "تحويل بنكي", "name_en": "Bank Transfer", "receiver_number": "", "receiver_name": "", "address": "", "wallet_id": "", "instructions_ar": "أرسل تفاصيل التحويل للمراجعة.", "min_egp": 100, "max_egp": 50000, "presets": [100, 200, 500, 1000], "enabled": False, "order": 6, "verified_auto": False},
    {"id": "binance", "name_ar": "Binance Pay", "name_en": "Binance Pay", "receiver_number": "", "receiver_name": "", "address": "", "wallet_id": "", "instructions_ar": "أرسل معرف العملية بعد الدفع.", "min_egp": 50, "max_egp": 50000, "presets": [50, 100, 200, 500, 1000], "enabled": False, "order": 7, "verified_auto": False},
    {"id": "usdt_bep20", "name_ar": "USDT BEP20", "name_en": "USDT BEP20", "receiver_number": "", "receiver_name": "", "address": "", "wallet_id": "", "instructions_ar": "تحويل على شبكة BEP20 فقط.", "min_egp": 50, "max_egp": 50000, "presets": [50, 100, 200, 500, 1000], "enabled": False, "order": 8, "verified_auto": False},
]


def _make_stages(
    *,
    sep: str,
    prefix: str,
    ok: str,
    money: str,
    card: str,
    pin: str,
    warn: str,
    err: str,
    cancel: str,
    bold: bool = True,
    btn_style: str = "emoji",
    quote: bool = False,
) -> Dict[str, Dict[str, Any]]:
    def b(text: str) -> str:
        return f"<b>{text}</b>" if bold else text

    def btn(icon: str, label: str) -> str:
        return label if btn_style == "none" else f"{icon} {label}".strip()

    s = f"\n{sep}\n" if sep else "\n"
    prof_body = (
        f"اسم المستخدم: <code>{{{{username}}}}</code>\n"
        f"المعرّف: <code>{{{{user_id}}}}</code>\n"
        f"العضوية: {{{{membership_level}}}}\n"
        f"الرصيد: <code>{{{{customer_balance}}}} {{{{currency}}}}</code>\n"
        f"إجمالي المشتريات: {{{{total_spent}}}} {{{{currency}}}}"
    )
    if quote:
        prof_body = f"<blockquote>{prof_body}</blockquote>"
    return {
        "main_menu": {
            "text": f"{prefix}{b('أهلاً بك يا {{customer_name}}')}{s}{prof_body}",
            "buttons": [[btn("🛒", "المتجر والخدمات")], [btn(money, "المحفظة"), btn("👤", "حسابي"), btn("🎁", "الإحالات")], [btn("📦", "طلباتي"), btn("💬", "الدعم")]],
        },
        "profile": {
            "text": f"{prefix}{b('ملف العميل')}{s}{prof_body}\n<i>اضغط على أي قيمة لنسخها.</i>",
            "buttons": [[btn(money, "شحن الرصيد"), btn("📦", "طلباتي")], [btn("🏠", "القائمة الرئيسية")]],
        },
        "membership_wallet": {
            "text": f"{prefix}{b('بطاقة العضوية والمحفظة')}{s}{card} العضوية: {b('{{membership_level}}')}\n{money} الرصيد: <code>{{{{customer_balance}}}} {{{{currency}}}}</code>\n📦 الطلبات: {{{{total_orders}}}}",
            "buttons": [[btn(money, "شحن الرصيد")], [btn("🔙", "رجوع")]],
        },
        "recharge_menu": {
            "text": f"{prefix}{b('شحن الرصيد')}{s}اختر طريقة الدفع المناسبة لك:",
            "buttons": [[btn("💳", "دفع مصري")], [btn("🟡", "USDT BEP20"), btn("🔶", "Binance Pay")], [btn(cancel, "إلغاء")]],
        },
        "amount_selection": {
            "text": f"{prefix}{b('اختيار المبلغ')}{s}اختر مبلغ الشحن أو اكتب المبلغ بالأرقام:",
            "buttons": [
                [btn("⚡", "10 {{currency}}"), btn("⚡", "50 {{currency}}")],
                [btn("🔥", "100 {{currency}}"), btn("💎", "200 {{currency}}")],
                [btn("👑", "500 {{currency}}"), btn("🚀", "1000 {{currency}}")],
                [btn("✏️", "مبلغ مخصص")],
                [btn(cancel, "إلغاء")],
            ],
        },
        "method_selection": {
            "text": f"{prefix}{b('طريقة الدفع — {{amount}} {{currency}}')}{s}اختر قناة التحويل:",
            "buttons": [[btn("💛", "InstaPay"), btn("📱", "محفظة إلكترونية")], [btn(cancel, "إلغاء")]],
        },
        "payment_instructions": {
            "text": f"{prefix}{b('تفاصيل التحويل')}{s}{money} المبلغ المطلوب: {b('{{amount}} {{currency}}')}\n{pin} حساب الاستلام: <code>{{{{wallet_number}}}}</code>\nالاسم: {{{{receiver_name}}}}",
            "buttons": [[btn("📤", "أرسلت التحويل")], [btn(cancel, "إلغاء")]],
        },
        "sender_info": {
            "text": f"{prefix}{b('بيانات المحوّل')}{s}اكتب رقم الهاتف المحوّل منه (أو اسمك بالكامل في إنستاباي):",
            "buttons": [[btn(cancel, "إلغاء")]],
        },
        "receipt_submission": {
            "text": f"{prefix}{b('إرفاق الإيصال (اختياري)')}{s}يمكنك إرسال صورة الإيصال كدليل مساعد لتسريع المطابقة.",
            "buttons": [[btn("⏭", "تخطي ومتابعة")], [btn(cancel, "إلغاء")]],
        },
        "payment_verification": {
            "text": f"{prefix}{b('جاري التحقق')}{s}طلبك قيد الفحص الآن — المبلغ: {b('{{amount}} {{currency}}')}\nالمرسل: {{{{sender_phone}}}}",
            "buttons": [[btn(cancel, "إلغاء")]],
        },
        "success": {
            "text": f"{ok} {b('تم شحن رصيدك بنجاح')}\n\n{money} المبلغ: {{{{amount}}}} جنيه\n\n{card} رصيدك الحالي: {{{{customer_balance}}}} جنيه\n\n{pin} رقم العملية: {{{{transaction_id}}}}\n\nشكراً لاستخدامك خدماتنا",
            "buttons": [[btn("🛒", "العودة للمتجر")], [btn(money, "شحن مرة أخرى")]],
        },
        "failed": {
            "text": f"{err} {b('تعذر تأكيد الدفع')}{s}لم يتم العثور على تحويل مطابق لبياناتك.\nتواصل مع الدعم: {{{{support_username}}}}",
            "buttons": [[btn("🔁", "إعادة المحاولة")], [btn("💬", "الدعم")]],
        },
        "manual_review": {
            "text": f"{warn} {b('قيد المراجعة السريعة')}{s}تم استلام طلبك بمبلغ {{{{amount}}}} {{{{currency}}}} وتحويله للمراجعة لضمان الأمان.",
            "buttons": [[btn("💬", "الدعم")]],
        },
        "cancelled": {
            "text": f"{cancel} {b('تم إلغاء عملية الشحن')}{s}يمكنك البدء من جديد في أي وقت.",
            "buttons": [[btn("🏠", "القائمة الرئيسية")]],
        },
        "services": {
            "text": f"{prefix}{b('المتجر والخدمات')}{s}اختر القسم المطلوب لتصفح المنتجات المتاحة:",
            "buttons": [[btn("🤖", "الذكاء الاصطناعي"), btn("🎨", "التصميم")], [btn("🔐", "VPN"), btn("🏠", "القائمة الرئيسية")]],
        },
        "orders": {
            "text": f"{prefix}{b('طلباتي')}{s}إجمالي الطلبات المكتملة: {b('{{total_orders}}')}",
            "buttons": [[btn("🛒", "طلب جديد")], [btn("🏠", "القائمة الرئيسية")]],
        },
        "referrals": {
            "text": f"{prefix}{b('نظام الإحالات')}{s}شارك رابطك واحصل على مكافآت:\n<code>{{{{referral_link}}}}</code>",
            "buttons": [[btn("🏠", "القائمة الرئيسية")]],
        },
        "settings": {
            "text": f"{prefix}{b('الإعدادات')}{s}يمكنك تغيير اللغة أو التواصل مع الدعم: {{{{support_username}}}}",
            "buttons": [[btn("🌐", "العربية / English")], [btn("🏠", "القائمة الرئيسية")]],
        },
    }


PRESET_DEFINITIONS: List[Dict[str, Any]] = [
    {"id": "classic_telegram", "name_ar": "تيليجرام الكلاسيكي", "name_en": "Classic Telegram", "sep": "━━━━━━━━━━━━", "prefix": "🔹 ", "ok": "✅", "money": "💰", "card": "💳", "pin": "🔢", "warn": "🛡️", "err": "❌", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": False},
    {"id": "minimal", "name_ar": "بسيط Minimal", "name_en": "Minimal", "sep": "──────────", "prefix": "", "ok": "✓", "money": "", "card": "", "pin": "#", "warn": "!", "err": "×", "cancel": "×", "bold": False, "btn_style": "none", "quote": False},
    {"id": "professional", "name_ar": "احترافي Professional", "name_en": "Professional", "sep": "────────────────", "prefix": "▪ ", "ok": "✅", "money": "💵", "card": "💼", "pin": "🔖", "warn": "⚠️", "err": "⛔", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": True},
    {"id": "premium_green", "name_ar": "أخضر بريميوم", "name_en": "Premium Green", "sep": "────────────", "prefix": "🟢 ", "ok": "✅", "money": "💚", "card": "💳", "pin": "🔢", "warn": "🛡️", "err": "❌", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": True},
    {"id": "modern_blue", "name_ar": "أزرق عصري", "name_en": "Modern Blue", "sep": "┄┄┄┄┄┄┄┄┄┄┄┄", "prefix": "🔵 ", "ok": "✅", "money": "💎", "card": "💳", "pin": "🧾", "warn": "🛡️", "err": "❌", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": True},
    {"id": "luxury_gold", "name_ar": "ذهبي فاخر", "name_en": "Luxury Gold", "sep": "✦ ───────── ✦", "prefix": "👑 ", "ok": "✅", "money": "🏆", "card": "💳", "pin": "🔐", "warn": "🛡️", "err": "❌", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": True},
    {"id": "cyber_dark", "name_ar": "سايبر داكن", "name_en": "Cyber Dark", "sep": "▓▓▓▓▓▓▓▓▓▓", "prefix": "◈ ", "ok": "✅", "money": "⚡", "card": "💳", "pin": "#", "warn": "🛡️", "err": "⛔", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": False},
    {"id": "compact_arabic", "name_ar": "عربي مختصر", "name_en": "Compact Arabic", "sep": "", "prefix": "", "ok": "✅", "money": "💰", "card": "💳", "pin": "#", "warn": "⏳", "err": "❌", "cancel": "✖", "bold": True, "btn_style": "emoji", "quote": False},
    {"id": "clean_arabic", "name_ar": "عربي نظيف", "name_en": "Clean Arabic", "sep": "────────────", "prefix": "• ", "ok": "✅", "money": "💰", "card": "💳", "pin": "🔢", "warn": "🛡", "err": "✖", "cancel": "رجوع", "bold": True, "btn_style": "emoji", "quote": True},
    {"id": "fintech_wallet", "name_ar": "محفظة فينتك", "name_en": "Fintech Wallet", "sep": "┄┄┄┄┄┄┄┄┄┄┄┄", "prefix": "◈ ", "ok": "✅", "money": "💰", "card": "💳", "pin": "🧾", "warn": "🛡️", "err": "⚠️", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": True},
    {"id": "professional_table", "name_ar": "جدول احترافي", "name_en": "Professional Table", "sep": "────────────────", "prefix": "📋 ", "ok": "✅", "money": "💰", "card": "💳", "pin": "🔢", "warn": "🛡️", "err": "❌", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": True},
    {"id": "membership_card", "name_ar": "بطاقة العضوية", "name_en": "Membership Card", "sep": "════════════", "prefix": "🎖 ", "ok": "✅", "money": "💰", "card": "💳", "pin": "🔐", "warn": "🛡️", "err": "❌", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": True},
    {"id": "branded_profile", "name_ar": "ملف بهوية المتجر", "name_en": "Branded Profile", "sep": "━━━━━━━━━━━━", "prefix": "✨ ", "ok": "✅", "money": "💰", "card": "💳", "pin": "🔢", "warn": "🛡️", "err": "❌", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": True},
    {"id": "business", "name_ar": "أعمال Business", "name_en": "Business", "sep": "━━━━━━━━━━━━━━━━", "prefix": "▸ ", "ok": "✅", "money": "💼", "card": "💳", "pin": "🔖", "warn": "⚠️", "err": "⛔", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": False},
    {"id": "express_payment", "name_ar": "دفع سريع Express", "name_en": "Express Payment", "sep": "⚡────────⚡", "prefix": "⚡ ", "ok": "✅", "money": "💰", "card": "💳", "pin": "⚡", "warn": "⏳", "err": "❌", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": False},
    {"id": "modern_cards", "name_ar": "بطاقات Modern Cards", "name_en": "Modern Cards", "sep": "════════════════", "prefix": "▣ ", "ok": "☑️", "money": "💰", "card": "💳", "pin": "📌", "warn": "🛡️", "err": "❗", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": True},
    {"id": "no_emoji", "name_ar": "بدون إيموجي", "name_en": "No Emoji", "sep": "----------", "prefix": "", "ok": "[تم]", "money": "-", "card": "-", "pin": "#", "warn": "[مراجعة]", "err": "[خطأ]", "cancel": "إلغاء", "bold": True, "btn_style": "none", "quote": False},
    {"id": "icon_based", "name_ar": "أيقونات Icon Based", "name_en": "Icon Based", "sep": "▫️▫️▫️▫️▫️", "prefix": "🔹 ", "ok": "🟢", "money": "💸", "card": "🏦", "pin": "🆔", "warn": "🟡", "err": "🔴", "cancel": "⚫", "bold": True, "btn_style": "emoji", "quote": False},
    {"id": "elegant", "name_ar": "أنيق Elegant", "name_en": "Elegant", "sep": "───────────", "prefix": "✧ ", "ok": "✅", "money": "💎", "card": "💳", "pin": "◦", "warn": "🛡️", "err": "✖", "cancel": "✖", "bold": True, "btn_style": "emoji", "quote": True},
    {"id": "corporate", "name_ar": "مؤسسي Corporate", "name_en": "Corporate", "sep": "────────────────", "prefix": "■ ", "ok": "✔", "money": "💰", "card": "💳", "pin": "ID", "warn": "!", "err": "✖", "cancel": "إلغاء", "bold": True, "btn_style": "none", "quote": False},
    {"id": "smart_commerce", "name_ar": "تجارة ذكية", "name_en": "Smart Commerce", "sep": "••••••••••", "prefix": "🛍 ", "ok": "✅", "money": "💰", "card": "💳", "pin": "🧾", "warn": "🛡️", "err": "❌", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": False},
    {"id": "service_marketplace", "name_ar": "سوق الخدمات", "name_en": "Service Marketplace", "sep": "━━━━━━━━━━━━", "prefix": "🏪 ", "ok": "✅", "money": "💵", "card": "💳", "pin": "#", "warn": "🛡️", "err": "❌", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": False},
    {"id": "subscription_center", "name_ar": "مركز الاشتراكات", "name_en": "Subscription Center", "sep": "┄┄┄┄┄┄┄┄┄", "prefix": "🔁 ", "ok": "✅", "money": "💰", "card": "🪪", "pin": "🔑", "warn": "🛡️", "err": "❌", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": True},
    {"id": "rewards_club", "name_ar": "نادي المكافآت", "name_en": "Rewards Club", "sep": "★ ───────── ★", "prefix": "🎁 ", "ok": "✅", "money": "🪙", "card": "💳", "pin": "⭐", "warn": "🛡️", "err": "❌", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": False},
    {"id": "vip_membership", "name_ar": "عضوية VIP", "name_en": "VIP Membership", "sep": "❖ ───────── ❖", "prefix": "💎 ", "ok": "✅", "money": "💰", "card": "👑", "pin": "🔐", "warn": "🛡️", "err": "❌", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": True},
    {"id": "simple_store", "name_ar": "متجر بسيط", "name_en": "Simple Store", "sep": "_________", "prefix": "🛒 ", "ok": "✅", "money": "💰", "card": "💳", "pin": "#", "warn": "⏳", "err": "❌", "cancel": "رجوع", "bold": True, "btn_style": "emoji", "quote": False},
    {"id": "detailed_account", "name_ar": "حساب مفصّل", "name_en": "Detailed Account", "sep": "────────────────", "prefix": "📊 ", "ok": "✅", "money": "💰", "card": "💳", "pin": "🧾", "warn": "🛡️", "err": "❌", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": True},
    {"id": "mobile_first", "name_ar": "موبايل أولاً", "name_en": "Mobile First", "sep": "──────", "prefix": "", "ok": "✅", "money": "💰", "card": "💳", "pin": "#", "warn": "⏳", "err": "❌", "cancel": "✖", "bold": True, "btn_style": "emoji", "quote": False},
    {"id": "modern_minimal", "name_ar": "حديث مبسّط", "name_en": "Modern Minimal", "sep": "· · · · · ·", "prefix": "○ ", "ok": "✓", "money": "$", "card": "▢", "pin": "#", "warn": "!", "err": "×", "cancel": "×", "bold": False, "btn_style": "none", "quote": False},
    {"id": "custom_starter", "name_ar": "قالب مخصص للبدء", "name_en": "Custom Starter", "sep": "━━━━━━━━━━━━", "prefix": "", "ok": "✅", "money": "💰", "card": "💳", "pin": "🔢", "warn": "🛡️", "err": "❌", "cancel": "✖️", "bold": True, "btn_style": "emoji", "quote": False},
]

PRESETS: Dict[str, Dict[str, Any]] = {
    p["id"]: {
        "id": p["id"],
        "name_ar": p["name_ar"],
        "name_en": p["name_en"],
        "separator": p["sep"],
        "bold": p["bold"],
        "profile_layout": "professional_table" if p["id"] in ("professional_table", "detailed_account") else ("membership_wallet" if p["id"] in ("membership_card", "vip_membership", "fintech_wallet") else "branded_banner"),
        "stages": _make_stages(
            sep=p["sep"], prefix=p["prefix"], ok=p["ok"], money=p["money"],
            card=p["card"], pin=p["pin"], warn=p["warn"], err=p["err"],
            cancel=p["cancel"], bold=p["bold"], btn_style=p["btn_style"], quote=p["quote"],
        ),
    }
    for p in PRESET_DEFINITIONS
}

DEFAULT_PRESET_ID = "fintech_wallet"

_LOCKS: Dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


def _lock_for(db_path: str) -> threading.RLock:
    with _LOCKS_GUARD:
        lk = _LOCKS.get(db_path)
        if lk is None:
            lk = threading.RLock()
            _LOCKS[db_path] = lk
        return lk


def _db_path(data_dir: str) -> Path:
    base = Path(data_dir or ".")
    base.mkdir(parents=True, exist_ok=True)
    return base / DB_FILENAME


def _connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=20.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


def init_db(data_dir: str) -> Path:
    path = _db_path(data_dir)
    with _lock_for(str(path)):
        conn = _connect(path)
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS bot_studio_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind TEXT NOT NULL,
                    preset_id TEXT NOT NULL,
                    template_json TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    actor TEXT NOT NULL DEFAULT 'admin',
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_bs_kind ON bot_studio_versions(kind, id DESC);

                CREATE TABLE IF NOT EXISTS bot_studio_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_by TEXT NOT NULL DEFAULT 'admin',
                    updated_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS bot_studio_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    action TEXT NOT NULL,
                    actor TEXT NOT NULL DEFAULT 'admin',
                    detail TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL
                );
                """
            )
            if conn.execute("SELECT 1 FROM bot_studio_versions WHERE kind='published' LIMIT 1").fetchone() is None:
                ts = int(time.time())
                conn.execute(
                    "INSERT INTO bot_studio_versions(kind, preset_id, template_json, note, actor, created_at) VALUES (?,?,?,?,?,?)",
                    ("published", DEFAULT_PRESET_ID, json.dumps(PRESETS[DEFAULT_PRESET_ID], ensure_ascii=False), "Default Fintech Wallet preset", "system", ts),
                )
            if conn.execute("SELECT 1 FROM bot_studio_meta WHERE key='payment_accounts'").fetchone() is None:
                conn.execute(
                    "INSERT INTO bot_studio_meta(key, value, updated_by, updated_at) VALUES (?,?,?,?)",
                    ("payment_accounts", json.dumps(DEFAULT_PAYMENT_ACCOUNTS, ensure_ascii=False), "system", int(time.time())),
                )
            if conn.execute("SELECT 1 FROM bot_studio_meta WHERE key='profile_config'").fetchone() is None:
                conn.execute(
                    "INSERT INTO bot_studio_meta(key, value, updated_by, updated_at) VALUES (?,?,?,?)",
                    ("profile_config", json.dumps({"layout": "professional_table", "fields": DEFAULT_PROFILE_FIELDS}, ensure_ascii=False), "system", int(time.time())),
                )
        finally:
            conn.close()
    return path


def list_presets() -> List[Dict[str, Any]]:
    return [copy.deepcopy(PRESETS[p["id"]]) for p in PRESET_DEFINITIONS]


def validate_button_meta(btn: Dict[str, Any]) -> Tuple[bool, str]:
    style = str(btn.get("style") or "default")
    if style not in ALLOWED_BUTTON_STYLES:
        return False, f"invalid_button_style:{style}"
    action = str(btn.get("action") or "open_menu")
    if action not in ALLOWED_BUTTON_ACTIONS:
        return False, f"invalid_button_action:{action}"
    if action == "open_url":
        url = str(btn.get("url") or "").strip()
        if not url.lower().startswith("https://"):
            return False, "insecure_button_url"
    return True, "ok"


def validate_template(template: Dict[str, Any]) -> Tuple[bool, str]:
    if not isinstance(template, dict):
        return False, "invalid_template_object"
    stages = template.get("stages")
    if not isinstance(stages, dict) or not stages:
        return False, "missing_stages"
    for stage_key in ALL_STAGES:
        st = stages.get(stage_key)
        if not isinstance(st, dict):
            return False, f"missing_stage:{stage_key}"
        txt = str(st.get("text") or "")
        if len(txt) > TELEGRAM_MAX_LEN:
            return False, f"text_too_long:{stage_key}"
        for m in _VAR_RE.finditer(txt):
            if m.group(1) not in ALLOWED_VARS:
                return False, f"invalid_variable:{m.group(1)}"
        btns = st.get("buttons")
        if btns is not None:
            if not isinstance(btns, list) or len(btns) > 12:
                return False, f"invalid_buttons:{stage_key}"
            for row in btns:
                if not isinstance(row, list) or len(row) > 4:
                    return False, f"invalid_button_row:{stage_key}"
                for item in row:
                    if isinstance(item, dict):
                        ok, why = validate_button_meta(item)
                        if not ok:
                            return False, why
    return True, "ok"


def render_stage(template: Dict[str, Any], stage: str, variables: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if stage not in ALL_STAGES:
        stage = "recharge_menu"
    st = ((template or {}).get("stages") or {}).get(stage) or PRESETS[DEFAULT_PRESET_ID]["stages"][stage]
    raw_text = str(st.get("text") or "")
    raw_vars = variables or {}

    def _replace(match: re.Match) -> str:
        key = match.group(1)
        if key not in ALLOWED_VARS:
            return ""
        return html.escape(str(raw_vars.get(key, "") or ""), quote=False)

    rendered_text = _VAR_RE.sub(_replace, raw_text)[:TELEGRAM_MAX_LEN]
    rendered_buttons: List[List[str]] = []
    for row in (st.get("buttons") or []):
        r_out = []
        for b in row:
            lbl = b.get("text", "") if isinstance(b, dict) else str(b or "")
            r_out.append(_VAR_RE.sub(_replace, lbl)[:64])
        if r_out:
            rendered_buttons.append(r_out)
    return {"stage": stage, "text": rendered_text, "buttons": rendered_buttons, "parse_mode": "HTML"}


def get_active_template(data_dir: str, *, kind: str = "published") -> Dict[str, Any]:
    try:
        path = init_db(data_dir)
        with _lock_for(str(path)):
            conn = _connect(path)
            try:
                row = conn.execute(
                    "SELECT id, preset_id, template_json, note, actor, created_at FROM bot_studio_versions WHERE kind=? ORDER BY id DESC LIMIT 1",
                    (kind,),
                ).fetchone()
                if row is None and kind == "draft":
                    row = conn.execute(
                        "SELECT id, preset_id, template_json, note, actor, created_at FROM bot_studio_versions WHERE kind='published' ORDER BY id DESC LIMIT 1"
                    ).fetchone()
                if row is not None:
                    tpl = json.loads(row["template_json"])
                    if validate_template(tpl)[0]:
                        return {"version_id": int(row["id"]), "kind": kind, "preset_id": str(row["preset_id"]), "note": str(row["note"]), "actor": str(row["actor"]), "created_at": int(row["created_at"]), "template": tpl}
            finally:
                conn.close()
    except Exception:
        pass
    return {"version_id": 0, "kind": "fallback", "preset_id": DEFAULT_PRESET_ID, "note": "Fallback", "actor": "system", "created_at": int(time.time()), "template": copy.deepcopy(PRESETS[DEFAULT_PRESET_ID])}


def save_draft(data_dir: str, template: Dict[str, Any], *, note: str = "", actor: str = "admin") -> Dict[str, Any]:
    ok, reason = validate_template(template)
    if not ok:
        return {"ok": False, "error": reason}
    path = init_db(data_dir)
    ts = int(time.time())
    preset_id = str(template.get("id") or "custom_starter")
    with _lock_for(str(path)):
        conn = _connect(path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("INSERT INTO bot_studio_versions(kind, preset_id, template_json, note, actor, created_at) VALUES (?,?,?,?,?,?)", ("draft", preset_id, json.dumps(template, ensure_ascii=False), str(note or "")[:200], str(actor or "admin")[:64], ts))
            conn.execute("INSERT INTO bot_studio_audit(action, actor, detail, created_at) VALUES (?,?,?,?)", ("save_draft", str(actor or "admin")[:64], f"preset={preset_id}", ts))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
    return {"ok": True, "preset_id": preset_id, "saved_at": ts}


def publish_template(data_dir: str, template: Dict[str, Any], *, note: str = "", actor: str = "admin") -> Dict[str, Any]:
    ok, reason = validate_template(template)
    if not ok:
        return {"ok": False, "error": reason}
    path = init_db(data_dir)
    ts = int(time.time())
    preset_id = str(template.get("id") or "custom_starter")
    with _lock_for(str(path)):
        conn = _connect(path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute("SELECT id FROM bot_studio_versions WHERE kind='published' ORDER BY id DESC LIMIT 1").fetchone()
            if cur is not None:
                conn.execute("UPDATE bot_studio_versions SET kind='archive' WHERE id=?", (int(cur["id"]),))
            new_cur = conn.execute("INSERT INTO bot_studio_versions(kind, preset_id, template_json, note, actor, created_at) VALUES (?,?,?,?,?,?)", ("published", preset_id, json.dumps(template, ensure_ascii=False), str(note or "")[:200], str(actor or "admin")[:64], ts))
            conn.execute("INSERT INTO bot_studio_audit(action, actor, detail, created_at) VALUES (?,?,?,?)", ("publish_template", str(actor or "admin")[:64], f"version={new_cur.lastrowid} preset={preset_id}", ts))
            conn.execute("COMMIT")
            return {"ok": True, "version_id": int(new_cur.lastrowid), "preset_id": preset_id, "published_at": ts}
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()


def rollback_to_version(data_dir: str, version_id: int, *, actor: str = "admin") -> Dict[str, Any]:
    path = init_db(data_dir)
    with _lock_for(str(path)):
        conn = _connect(path)
        try:
            row = conn.execute("SELECT template_json FROM bot_studio_versions WHERE id=?", (int(version_id),)).fetchone()
            if row is None:
                return {"ok": False, "error": "version_not_found"}
            tpl = json.loads(row["template_json"])
        finally:
            conn.close()
    return publish_template(data_dir, tpl, note=f"Rollback to v{version_id}", actor=actor)


def diff_versions(data_dir: str, v1_id: int, v2_id: int) -> Dict[str, Any]:
    path = init_db(data_dir)
    with _lock_for(str(path)):
        conn = _connect(path)
        try:
            r1 = conn.execute("SELECT preset_id, template_json FROM bot_studio_versions WHERE id=?", (int(v1_id),)).fetchone()
            r2 = conn.execute("SELECT preset_id, template_json FROM bot_studio_versions WHERE id=?", (int(v2_id),)).fetchone()
            if not r1 or not r2:
                return {"ok": False, "error": "version_not_found"}
            t1, t2 = json.loads(r1["template_json"]), json.loads(r2["template_json"])
            changed = [s for s in ALL_STAGES if (t1.get("stages") or {}).get(s) != (t2.get("stages") or {}).get(s)]
            return {"ok": True, "v1": int(v1_id), "v2": int(v2_id), "changed_stages": changed}
        finally:
            conn.close()


def list_history(data_dir: str, limit: int = 25) -> List[Dict[str, Any]]:
    path = init_db(data_dir)
    with _lock_for(str(path)):
        conn = _connect(path)
        try:
            return [dict(r) for r in conn.execute("SELECT id, kind, preset_id, note, actor, created_at FROM bot_studio_versions WHERE kind IN ('published','archive') ORDER BY id DESC LIMIT ?", (max(1, min(50, int(limit or 25))),)).fetchall()]
        finally:
            conn.close()


def get_profile_config(data_dir: str) -> Dict[str, Any]:
    path = init_db(data_dir)
    with _lock_for(str(path)):
        conn = _connect(path)
        try:
            row = conn.execute("SELECT value FROM bot_studio_meta WHERE key='profile_config'").fetchone()
            if row:
                data = json.loads(row["value"])
                if isinstance(data, dict):
                    return data
        finally:
            conn.close()
    return {"layout": "professional_table", "fields": copy.deepcopy(DEFAULT_PROFILE_FIELDS)}


def save_profile_config(data_dir: str, config: Dict[str, Any], *, actor: str = "admin") -> Dict[str, Any]:
    layout = str((config or {}).get("layout") or "professional_table")
    if layout not in PROFILE_LAYOUTS:
        return {"ok": False, "error": "invalid_profile_layout"}
    allowed_keys = {f["key"] for f in DEFAULT_PROFILE_FIELDS}
    fields_in = (config or {}).get("fields") or DEFAULT_PROFILE_FIELDS
    cleaned = []
    for idx, f in enumerate(fields_in, start=1):
        if not isinstance(f, dict) or str(f.get("key") or "") not in allowed_keys:
            continue
        cleaned.append({
            "key": str(f["key"]),
            "label_ar": str(f.get("label_ar") or "")[:40],
            "label_en": str(f.get("label_en") or "")[:40],
            "enabled": bool(f.get("enabled", True)),
            "copyable": bool(f.get("copyable", False)),
            "order": int(f.get("order") or idx),
        })
    cleaned.sort(key=lambda x: x["order"])
    payload = {"layout": layout, "fields": cleaned}
    path = init_db(data_dir)
    ts = int(time.time())
    with _lock_for(str(path)):
        conn = _connect(path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("INSERT INTO bot_studio_meta(key, value, updated_by, updated_at) VALUES (?,?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_by=excluded.updated_by, updated_at=excluded.updated_at", ("profile_config", json.dumps(payload, ensure_ascii=False), str(actor)[:64], ts))
            conn.execute("INSERT INTO bot_studio_audit(action, actor, detail, created_at) VALUES (?,?,?,?)", ("update_profile_config", str(actor)[:64], f"layout={layout} fields={len(cleaned)}", ts))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
    return {"ok": True, "profile_config": payload}


def get_payment_accounts(data_dir: str) -> List[Dict[str, Any]]:
    path = init_db(data_dir)
    with _lock_for(str(path)):
        conn = _connect(path)
        try:
            row = conn.execute("SELECT value FROM bot_studio_meta WHERE key='payment_accounts'").fetchone()
            if row:
                data = json.loads(row["value"])
                if isinstance(data, list):
                    return data
        finally:
            conn.close()
    return copy.deepcopy(DEFAULT_PAYMENT_ACCOUNTS)


def save_payment_accounts(data_dir: str, accounts: List[Dict[str, Any]], *, actor: str = "admin", confirmed: bool = False) -> Dict[str, Any]:
    if not confirmed:
        return {"ok": False, "error": "confirmation_required"}
    if not isinstance(accounts, list) or not accounts:
        return {"ok": False, "error": "invalid_accounts"}
    allowed_ids = {a["id"] for a in DEFAULT_PAYMENT_ACCOUNTS}
    cleaned = []
    for item in accounts:
        if not isinstance(item, dict) or str(item.get("id") or "") not in allowed_ids:
            continue
        cleaned.append({
            "id": str(item["id"]),
            "name_ar": str(item.get("name_ar") or "")[:40],
            "name_en": str(item.get("name_en") or "")[:40],
            "receiver_number": str(item.get("receiver_number") or "")[:40],
            "receiver_name": str(item.get("receiver_name") or "")[:80],
            "address": str(item.get("address") or "")[:120],
            "wallet_id": str(item.get("wallet_id") or "")[:40],
            "instructions_ar": str(item.get("instructions_ar") or "")[:240],
            "min_egp": max(1, float(item.get("min_egp") or 5)),
            "max_egp": max(5, float(item.get("max_egp") or 50000)),
            "presets": [int(x) for x in (item.get("presets") or [10, 50, 100, 200, 500, 1000])][:8],
            "enabled": bool(item.get("enabled", False)),
            "order": int(item.get("order") or 99),
            "verified_auto": False,  # Visual settings can NEVER unlock financial verification!
        })
    path = init_db(data_dir)
    ts = int(time.time())
    with _lock_for(str(path)):
        conn = _connect(path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("INSERT INTO bot_studio_meta(key, value, updated_by, updated_at) VALUES (?,?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_by=excluded.updated_by, updated_at=excluded.updated_at", ("payment_accounts", json.dumps(cleaned, ensure_ascii=False), str(actor)[:64], ts))
            conn.execute("INSERT INTO bot_studio_audit(action, actor, detail, created_at) VALUES (?,?,?,?)", ("update_payment_accounts", str(actor)[:64], f"count={len(cleaned)}", ts))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
    return {"ok": True, "count": len(cleaned), "updated_at": ts}


def get_media_library(data_dir: str) -> List[Dict[str, Any]]:
    path = init_db(data_dir)
    with _lock_for(str(path)):
        conn = _connect(path)
        try:
            row = conn.execute("SELECT value FROM bot_studio_meta WHERE key='media_library'").fetchone()
            if row:
                data = json.loads(row["value"])
                if isinstance(data, list):
                    return data
        finally:
            conn.close()
    return []


def add_media_asset(data_dir: str, asset: Dict[str, Any], *, actor: str = "admin") -> Dict[str, Any]:
    kind = str((asset or {}).get("kind") or "promo_image")
    url = str((asset or {}).get("url") or "").strip()
    if kind not in _ALLOWED_MEDIA_TYPES:
        return {"ok": False, "error": "invalid_media_kind"}
    if not url.lower().startswith("https://"):
        return {"ok": False, "error": "https_url_required"}
    items = get_media_library(data_dir)
    entry = {"id": f"med_{int(time.time()*1000)}", "kind": kind, "url": url[:400], "title": str((asset or {}).get("title") or "")[:80], "enabled": bool((asset or {}).get("enabled", True))}
    items.insert(0, entry)
    items = items[:100]
    path = init_db(data_dir)
    ts = int(time.time())
    with _lock_for(str(path)):
        conn = _connect(path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("INSERT INTO bot_studio_meta(key, value, updated_by, updated_at) VALUES (?,?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_by=excluded.updated_by, updated_at=excluded.updated_at", ("media_library", json.dumps(items, ensure_ascii=False), str(actor)[:64], ts))
            conn.execute("INSERT INTO bot_studio_audit(action, actor, detail, created_at) VALUES (?,?,?,?)", ("add_media_asset", str(actor)[:64], f"kind={kind}", ts))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
    return {"ok": True, "asset": entry}


def render_profile_card(
    profile_config: Optional[Dict[str, Any]],
    values: Dict[str, Any],
    *,
    lang: str = "ar",
    title: Optional[str] = None,
) -> str:
    """Render a Telegram-safe HTML profile card strictly from authoritative values.

    Never emits raw Markdown (`**` or backticks) and escapes all dynamic values.
    """
    cfg = profile_config if isinstance(profile_config, dict) else {}
    layout = str(cfg.get("layout") or "professional_table")
    if layout not in PROFILE_LAYOUTS:
        layout = "professional_table"
    raw_fields = cfg.get("fields") if isinstance(cfg.get("fields"), list) else DEFAULT_PROFILE_FIELDS
    allowed_keys = {f["key"] for f in DEFAULT_PROFILE_FIELDS}
    fields = [
        f for f in raw_fields
        if isinstance(f, dict) and str(f.get("key") or "") in allowed_keys and bool(f.get("enabled", False))
    ]
    fields.sort(key=lambda x: int(x.get("order") or 99))
    if not fields:
        fields = [f for f in DEFAULT_PROFILE_FIELDS if f["enabled"]]

    icon_map = {
        "username": "👤",
        "user_id": "🆔",
        "display_name": "📝",
        "membership_level": "🏅",
        "balance": "💰",
        "balance_usd": "💵",
        "total_deposits": "📥",
        "total_spent": "🛒",
        "total_orders": "📦",
        "active_subscriptions": "🔁",
        "accepted_referrals": "👥",
        "referral_earnings": "🎁",
        "registered_at": "📅",
        "last_activity": "🕒",
        "last_deposit": "💳",
        "deposit_status": "📊",
        "referral_link": "🔗",
    }

    default_titles_ar = {
        "membership_wallet": "👤 <b>بطاقة العضوية والمحفظة</b>",
        "professional_table": "📋 <b>بيانات حسابك</b>",
        "branded_banner": "✨ <b>ملف العميل</b>",
        "minimal_profile": "<b>حسابي</b>",
        "premium_membership": "👑 <b>بطاقة العضوية المميزة</b>",
        "compact_arabic": "👤 <b>ملفي</b>",
        "classic_profile": "👤 <b>معلومات الحساب</b>",
        "fintech_wallet": "◈ <b>المحفظة الرقمية</b>",
        "detailed_summary": "📊 <b>الملخص الكامل للحساب</b>",
        "custom_profile": "👤 <b>حسابي</b>",
    }
    default_titles_en = {
        "membership_wallet": "👤 <b>Membership &amp; Wallet</b>",
        "professional_table": "📋 <b>Account Summary</b>",
        "branded_banner": "✨ <b>Customer Profile</b>",
        "minimal_profile": "<b>Profile</b>",
        "premium_membership": "👑 <b>VIP Membership Card</b>",
        "compact_arabic": "👤 <b>My Account</b>",
        "classic_profile": "👤 <b>Account Info</b>",
        "fintech_wallet": "◈ <b>Digital Wallet</b>",
        "detailed_summary": "📊 <b>Detailed Account Summary</b>",
        "custom_profile": "👤 <b>Account</b>",
    }
    hdr = title or (default_titles_en.get(layout) if lang == "en" else default_titles_ar.get(layout)) or "<b>حسابي</b>"

    lines: List[str] = []
    use_icons = layout not in ("minimal_profile", "classic_profile")
    for f in fields:
        key = str(f["key"])
        val_raw = values.get(key, "")
        if val_raw is None or str(val_raw).strip() == "":
            continue
        lbl = str(f.get("label_en") if lang == "en" else f.get("label_ar") or key)
        lbl_safe = html.escape(lbl, quote=False)
        val_safe = html.escape(str(val_raw), quote=False)
        is_copy = bool(f.get("copyable", False))
        val_fmt = f"<code>\u200E{val_safe}\u200E</code>" if is_copy else f"<b>{val_safe}</b>"
        ic = f"{icon_map.get(key, '•')} " if use_icons else ""
        if layout == "professional_table":
            lines.append(f"{ic}<b>{lbl_safe}</b>   {val_fmt}")
        elif layout == "compact_arabic":
            lines.append(f"{ic}{lbl_safe}: {val_fmt}")
        elif layout == "minimal_profile":
            lines.append(f"{lbl_safe} — {val_fmt}")
        elif layout == "fintech_wallet":
            lines.append(f"• {ic}{lbl_safe}: {val_fmt}")
        else:
            lines.append(f"{ic}<b>{lbl_safe}:</b> {val_fmt}")

    body = "\n".join(lines)
    sep_map = {
        "premium_membership": "✦ ───────── ✦\n",
        "classic_profile": "━━━━━━━━━━━━\n",
        "fintech_wallet": "┄┄┄┄┄┄┄┄┄┄┄┄\n",
        "branded_banner": "────────────\n",
        "detailed_summary": "────────────────\n",
    }
    use_quote = layout in ("membership_wallet", "professional_table", "premium_membership", "fintech_wallet", "detailed_summary", "branded_banner", "custom_profile")
    hint = "<i>Tap any value to copy it.</i>" if lang == "en" else "<i>اضغط على أي قيمة لنسخها.</i>"
    cta = "👇 <b>Select an action:</b>" if lang == "en" else "👇 <b>اختر العملية المطلوبة:</b>"

    if use_quote:
        result = f"{hdr}\n{sep_map.get(layout, '')}<blockquote>{body}</blockquote>\n{hint}\n{cta}"
    elif layout == "compact_arabic":
        result = f"{hdr}\n{body}\n{cta}"
    else:
        result = f"{hdr}\n{sep_map.get(layout, '')}{body}\n\n{hint}\n{cta}"
    return result[:TELEGRAM_MAX_LEN]


RECHARGE_DESIGNS: List[Dict[str, Any]] = [
    {"id": "fintech_clean", "name_ar": "فينتك نظيف", "title_ar": "💳 شحن المحفظة", "subtitle_ar": "اختر طريقة الدفع أو اكتب المبلغ مباشرة بالأرقام (مثال: 50):", "sep": "┄┄┄┄┄┄┄┄┄┄┄┄", "quote": True, "show_status": True, "show_receipt_hint": True, "btn_layout": "stack", "egp_label": "فودافون كاش / إنستاباي", "paypal_label": "🅿️ PayPal ($)", "home_label": "🏠 الرئيسية", "egp_style": "success", "paypal_style": "primary", "home_style": "default", "show_paypal": False},
    {"id": "classic_telegram", "name_ar": "كلاسيكي تيليجرام", "title_ar": "⚡ شحن الرصيد", "subtitle_ar": "اختر قناة الدفع المناسبة لك أو أرسل المبلغ بالأرقام:", "sep": "━━━━━━━━━━━━", "quote": False, "show_status": True, "show_receipt_hint": True, "btn_layout": "stack", "egp_label": "فودافون كاش / إنستاباي", "paypal_label": "🅿️ PayPal ($)", "home_label": "🏠 القائمة الرئيسية", "egp_style": "primary", "paypal_style": "default", "home_style": "default", "show_paypal": False},
    {"id": "minimal_modern", "name_ar": "بسيط وحديث", "title_ar": "شحن الرصيد", "subtitle_ar": "اختر وسيلة الدفع أو اكتب المبلغ.", "sep": "──────────", "quote": False, "show_status": True, "show_receipt_hint": False, "btn_layout": "pair", "egp_label": "دفع مصري (ج.م)", "paypal_label": "PayPal ($)", "home_label": "رجوع", "egp_style": "default", "paypal_style": "default", "home_style": "default", "show_paypal": False},
    {"id": "compact_arabic", "name_ar": "عربي مختصر", "title_ar": "💰 شحن سريع", "subtitle_ar": "اختر الطريقة أو اكتب المبلغ:", "sep": "", "quote": False, "show_status": True, "show_receipt_hint": False, "btn_layout": "pair", "egp_label": "ج.م (كاش/إنستا)", "paypal_label": "🅿️ PayPal", "home_label": "🔙 الرئيسية", "egp_style": "success", "paypal_style": "primary", "home_style": "default", "show_paypal": False},
    {"id": "premium_gold", "name_ar": "ذهبي فاخر VIP", "title_ar": "👑 بوابة شحن الرصيد", "subtitle_ar": "شحن آمن وموثّق — اختر طريقتك المفضلة أو اكتب المبلغ:", "sep": "✦ ───────── ✦", "quote": True, "show_status": True, "show_receipt_hint": True, "btn_layout": "stack", "egp_label": "💎 فودافون كاش / إنستاباي", "paypal_label": "🅿️ PayPal ($)", "home_label": "🏠 الرئيسية", "egp_style": "success", "paypal_style": "primary", "home_style": "default", "show_paypal": False},
    {"id": "emerald_card", "name_ar": "بطاقة خضراء عصرية", "title_ar": "🟢 إضافة رصيد للمحفظة", "subtitle_ar": "اختر طريقة الدفع المتاحة أو اكتب المبلغ:", "sep": "────────────", "quote": True, "show_status": True, "show_receipt_hint": True, "btn_layout": "stack", "egp_label": "دفع مصري (EGP)", "paypal_label": "🌐 PayPal (USD)", "home_label": "↩️ عودة", "egp_style": "success", "paypal_style": "default", "home_style": "default", "show_paypal": False},
    {"id": "royal_blue", "name_ar": "أزرق احترافي", "title_ar": "🔵 مركز المدفوعات", "subtitle_ar": "يرجى اختيار وسيلة الدفع أو كتابة قيمة الإيداع بالأرقام:", "sep": "────────────────", "quote": True, "show_status": True, "show_receipt_hint": True, "btn_layout": "pair", "egp_label": "📱 محافظ / إنستاباي", "paypal_label": "🅿️ PayPal ($)", "home_label": "🏠 الرئيسية", "egp_style": "primary", "paypal_style": "primary", "home_style": "default", "show_paypal": False},
    {"id": "cyber_dark", "name_ar": "سايبر داكن تقني", "title_ar": "◈ Smart Pay Gateway", "subtitle_ar": "اختر قناة الشحن أو أدخل المبلغ مباشرة:", "sep": "▓▓▓▓▓▓▓▓▓▓", "quote": True, "show_status": True, "show_receipt_hint": False, "btn_layout": "stack", "egp_label": "⚡ EGP | Vodafone / InstaPay", "paypal_label": "◈ USD | PayPal", "home_label": "✖ إغلاق", "egp_style": "primary", "paypal_style": "default", "home_style": "danger", "show_paypal": False},
    {"id": "business_corp", "name_ar": "رسمي ومؤسسي", "title_ar": "▪ إيداع رصيد في الحساب", "subtitle_ar": "اختر وسيلة التحويل المعتمدة أو أدخل المبلغ المطلوب إيداعه:", "sep": "━━━━━━━━━━━━━━━━", "quote": False, "show_status": True, "show_receipt_hint": True, "btn_layout": "stack", "egp_label": "تحويل محلي — فودافون كاش / إنستاباي", "paypal_label": "تحويل دولي — PayPal ($)", "home_label": "العودة للقائمة الرئيسية", "egp_style": "success", "paypal_style": "primary", "home_style": "default", "show_paypal": False},
    {"id": "steps_guide", "name_ar": "خطوات مرقّمة واضحة", "title_ar": "🧾 خطوات شحن الرصيد", "subtitle_ar": "1️⃣ اختر طريقة الدفع بالأسفل\n2️⃣ حوّل المبلغ المطلوب\n3️⃣ أدخل رقم المحوّل (أو أرفق الإيصال)", "sep": "────────────", "quote": True, "show_status": True, "show_receipt_hint": False, "btn_layout": "stack", "egp_label": "ابدأ الشحن (جنيه مصري)", "paypal_label": "🅿️ الشحن عبر PayPal ($)", "home_label": "🏠 الرئيسية", "egp_style": "success", "paypal_style": "primary", "home_style": "default", "show_paypal": False},
    {"id": "cards_grid", "name_ar": "أزرار مزدوجة منظمة", "title_ar": "💼 محفظتك — شحن فوري", "subtitle_ar": "اختر طريقة الدفع المناسبة لك أو اكتب المبلغ بالأرقام (مثال: 100):", "sep": "════════════", "quote": True, "show_status": True, "show_receipt_hint": True, "btn_layout": "pair", "egp_label": "مصري (EGP)", "paypal_label": "🅿️ PayPal ($)", "home_label": "🏠 القائمة الرئيسية", "egp_style": "success", "paypal_style": "primary", "home_style": "default", "show_paypal": False},
    {"id": "instant_express", "name_ar": "دفع سريع Express", "title_ar": "⚡ شحن فوري للمحفظة", "subtitle_ar": "اكتب المبلغ مباشرة (مثال: 50) أو اختر القناة:", "sep": "⚡────────⚡", "quote": False, "show_status": True, "show_receipt_hint": True, "btn_layout": "pair", "egp_label": "⚡ كاش / إنستاباي", "paypal_label": "🅿️ PayPal", "home_label": "🔙 رجوع", "egp_style": "success", "paypal_style": "default", "home_style": "default", "show_paypal": False},
    {"id": "clean_quote", "name_ar": "إطار اقتباس أنيق", "title_ar": "✨ شحن رصيد حسابك", "subtitle_ar": "جميع طلبات الشحن محمية وتُراجع بدقة.\nاختر وسيلة الدفع بالأسفل للبدء:", "sep": "", "quote": True, "show_status": True, "show_receipt_hint": True, "btn_layout": "stack", "egp_label": "فودافون كاش / إنستاباي", "paypal_label": "🅿️ PayPal ($)", "home_label": "🏠 الرئيسية", "egp_style": "success", "paypal_style": "primary", "home_style": "default", "show_paypal": False},
    {"id": "no_emoji_pro", "name_ar": "رسمي بدون إيموجي", "title_ar": "شحن الرصيد", "subtitle_ar": "اختر طريقة الدفع أو اكتب المبلغ بالأرقام مباشرة (مثال: 10):", "sep": "----------", "quote": False, "show_status": True, "show_receipt_hint": False, "btn_layout": "stack", "egp_label": "فودافون كاش / إنستاباي (EGP)", "paypal_label": "PayPal (USD)", "home_label": "الرئيسية", "egp_style": "primary", "paypal_style": "default", "home_style": "default", "show_paypal": False},
    {"id": "friendly_warm", "name_ar": "ودّي وسهل للمبتدئين", "title_ar": "أهلاً! عايز تشحن رصيدك؟ 💳", "subtitle_ar": "ولا يهمك، اختار الطريقة اللي تريحك بالأسفل أو اكتب المبلغ بالأرقام وهنساعدك خطوة بخطوة:", "sep": "─────────────", "quote": True, "show_status": True, "show_receipt_hint": True, "btn_layout": "stack", "egp_label": "فودافون كاش أو إنستاباي", "paypal_label": "🅿️ الدفع عبر PayPal ($)", "home_label": "🏠 رجوع للرئيسية", "egp_style": "success", "paypal_style": "primary", "home_style": "default", "show_paypal": False},
]
RECHARGE_DESIGNS_BY_ID: Dict[str, Dict[str, Any]] = {d["id"]: d for d in RECHARGE_DESIGNS}
DEFAULT_RECHARGE_DESIGN_ID = "fintech_clean"


def list_recharge_designs() -> List[Dict[str, Any]]:
    return [copy.deepcopy(d) for d in RECHARGE_DESIGNS]


def get_recharge_design(data_dir: str) -> Dict[str, Any]:
    path = init_db(data_dir)
    with _lock_for(str(path)):
        conn = _connect(path)
        try:
            row = conn.execute("SELECT value FROM bot_studio_meta WHERE key='recharge_design'").fetchone()
            if row:
                data = json.loads(row["value"])
                if isinstance(data, dict) and data.get("id"):
                    return data
        finally:
            conn.close()
    return copy.deepcopy(RECHARGE_DESIGNS_BY_ID[DEFAULT_RECHARGE_DESIGN_ID])


def save_recharge_design(data_dir: str, config: Dict[str, Any], *, actor: str = "admin") -> Dict[str, Any]:
    if not isinstance(config, dict):
        return {"ok": False, "error": "invalid_recharge_design"}
    did = str(config.get("id") or DEFAULT_RECHARGE_DESIGN_ID)
    if did not in RECHARGE_DESIGNS_BY_ID and did != "custom":
        return {"ok": False, "error": "invalid_recharge_design_id"}
    base = copy.deepcopy(RECHARGE_DESIGNS_BY_ID.get(did) or RECHARGE_DESIGNS_BY_ID[DEFAULT_RECHARGE_DESIGN_ID])
    btn_layout = str(config.get("btn_layout") or base["btn_layout"])
    if btn_layout not in ("stack", "pair"):
        btn_layout = "stack"

    def _clean_style(val: Any, fallback: str) -> str:
        s = str(val or fallback)
        return s if s in ALLOWED_BUTTON_STYLES else fallback

    cleaned = {
        "id": did,
        "name_ar": str(config.get("name_ar") or base.get("name_ar") or "تصميم مخصص")[:60],
        "title_ar": str(config.get("title_ar") if config.get("title_ar") is not None else base["title_ar"])[:120],
        "subtitle_ar": str(config.get("subtitle_ar") if config.get("subtitle_ar") is not None else base["subtitle_ar"])[:400],
        "sep": str(config.get("sep") if config.get("sep") is not None else base["sep"])[:40],
        "quote": bool(config.get("quote", base["quote"])),
        "show_status": bool(config.get("show_status", True)),
        "show_receipt_hint": bool(config.get("show_receipt_hint", True)),
        "btn_layout": btn_layout,
        "egp_label": (str(config.get("egp_label") or base["egp_label"]).replace("🇪🇬", "").strip() or base["egp_label"])[:64],
        "paypal_label": str(config.get("paypal_label") or base["paypal_label"])[:64],
        "home_label": str(config.get("home_label") or base["home_label"])[:64],
        "egp_style": _clean_style(config.get("egp_style"), base["egp_style"]),
        "paypal_style": _clean_style(config.get("paypal_style"), base["paypal_style"]),
        "home_style": _clean_style(config.get("home_style"), base["home_style"]),
        "show_paypal": bool(config.get("show_paypal", False)),
    }
    path = init_db(data_dir)
    ts = int(time.time())
    with _lock_for(str(path)):
        conn = _connect(path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT INTO bot_studio_meta(key, value, updated_by, updated_at) VALUES (?,?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_by=excluded.updated_by, updated_at=excluded.updated_at",
                ("recharge_design", json.dumps(cleaned, ensure_ascii=False), str(actor)[:64], ts),
            )
            conn.execute(
                "INSERT INTO bot_studio_audit(action, actor, detail, created_at) VALUES (?,?,?,?)",
                ("update_recharge_design", str(actor)[:64], f"design={did} layout={btn_layout}", ts),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
    return {"ok": True, "recharge_design": cleaned}


def render_recharge_menu(
    design_cfg: Optional[Dict[str, Any]],
    *,
    lang: str = "ar",
    ntfy_online: bool = False,
    avenor_online: bool = False,
) -> Dict[str, Any]:
    """Render Telegram HTML-safe recharge menu strictly preserving honest live status."""
    cfg = design_cfg if isinstance(design_cfg, dict) and design_cfg.get("id") else RECHARGE_DESIGNS_BY_ID[DEFAULT_RECHARGE_DESIGN_ID]
    if lang == "en":
        if ntfy_online:
            status_txt = "🟢 Auto-verification is online"
        elif avenor_online:
            status_txt = "🟣 Instant AvenorPay / Transfer Review"
        else:
            status_txt = "⏳ Auto-check on notice + Manual review"
        title_html = "💳 <b>Wallet Top-Up</b>"
        body_html = "Choose a payment method or send the exact amount you transferred (e.g. 50)."
        receipt_line = "\n<i>You can also upload a receipt screenshot.</i>" if cfg.get("show_receipt_hint", True) else ""
    else:
        if ntfy_online:
            status_txt = "🟢 التحقق التلقائي متصل الآن"
        elif avenor_online:
            status_txt = "🟣 دفع فوري AvenorPay / فحص التحويل"
        else:
            status_txt = "⏳ فحص تلقائي عند وصول الإشعار + مراجعة يدوية"
        title_html = f"<b>{html.escape(str(cfg.get('title_ar') or 'شحن الرصيد'), quote=False)}</b>"
        body_html = html.escape(str(cfg.get("subtitle_ar") or ""), quote=False)
        receipt_line = "\n<i>يمكنك أيضاً إرسال صورة الإيصال لتسريع المطابقة.</i>" if cfg.get("show_receipt_hint", True) else ""

    sep = str(cfg.get("sep") or "").strip()
    sep_line = f"{html.escape(sep, quote=False)}\n" if sep else ""
    status_line = f"{status_txt}\n" if cfg.get("show_status", True) else ""
    inner = f"{status_line}{body_html}{receipt_line}"
    if cfg.get("quote", False):
        text = f"{title_html}\n{sep_line}<blockquote>{inner}</blockquote>"
    else:
        text = f"{title_html}\n{sep_line}{inner}"

    egp_lbl = str(cfg.get("egp_label") or "فودافون كاش / إنستاباي").replace("🇪🇬", "").strip() or "فودافون كاش / إنستاباي"
    if lang == "en":
        egp_lbl = "Vodafone Cash / InstaPay (Auto)" if ntfy_online else "Vodafone Cash / InstaPay"
    elif ntfy_online and "تلقائي" not in egp_lbl:
        egp_lbl = f"{egp_lbl}"
    paypal_lbl = str(cfg.get("paypal_label") or "🅿️ PayPal ($)")
    home_lbl = "🏠 Home" if lang == "en" else str(cfg.get("home_label") or "🏠 الرئيسية")

    return {
        "text": text[:TELEGRAM_MAX_LEN],
        "parse_mode": "HTML",
        "btn_layout": "pair" if cfg.get("btn_layout") == "pair" else "stack",
        "egp_label": egp_lbl[:64],
        "paypal_label": paypal_lbl[:64],
        "home_label": home_lbl[:64],
        "egp_style": str(cfg.get("egp_style") or "success"),
        "paypal_style": str(cfg.get("paypal_style") or "primary"),
        "home_style": str(cfg.get("home_style") or "default"),
        "show_paypal": bool(cfg.get("show_paypal", False)),
    }


def get_audit_log(data_dir: str, limit: int = 30) -> List[Dict[str, Any]]:
    path = init_db(data_dir)
    with _lock_for(str(path)):
        conn = _connect(path)
        try:
            return [dict(r) for r in conn.execute("SELECT action, actor, detail, created_at FROM bot_studio_audit ORDER BY id DESC LIMIT ?", (max(1, min(100, int(limit or 30))),)).fetchall()]
        finally:
            conn.close()
