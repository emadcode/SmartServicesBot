# SMART SERVICE — Architecture, Clean Code Map & Developer Guide

> هذا الدليل مصمم لك (ولأي مطور أو وكيل ذكاء اصطناعي) لتفهم بنية المشروع وتصل لأي ميزة أو ملف خلال ثوانٍ دون البحث في آلاف السطور.

---

## 1. خريطة الملفات والوحدات (`Project Layout`)

```
SmartServicesBot/
├── bot.py                     # خادم Flask الموحد + بوت تيليجرام (نقطة التشغيل الأساسية)
├── main.py                    # مُشغّل سريع يفتح bot.py
├── smart_core/                # وحدات منظمة ومعزولة (Clean Core Modules)
│   ├── __init__.py            # تعريف الحزمة
│   ├── storage.py             # القراءة/الكتابة الذرية الآمنة (load_json_file, save_json_file, DB_LOCK)
│   ├── text_utils.py          # الأرقام العربية/المصرية، توقيت القاهرة، وتهريب HTML/Markdown
│   └── catalogs.py            # قواميس الاستايلات (20 ثيم)، الإطارات، الباقات، الستيكرز، الفيديوهات، البراندات
├── docs/                      # الواجهة الأمامية المستضافة على GitHub Pages (وتُخدم أيضاً من /store و /admin)
│   ├── index.html             # المتجر العام للعملاء + رصد زيارات الموقع (reportStorefrontVisit)
│   ├── admin.html             # لوحة تحكم الأدمن الشاملة (متصلة لايف مع البوت + نسخة احتياطية ذكية)
│   ├── sync.js                # SmartSync: اكتشاف رابط النفق السحابي الحي والمزامنة بين التبويبات
│   └── posters/               # بوسترات الخدمات
├── tests/
│   └── verify_system.py       # حزمة اختبارات شاملة قبل أي نشر (Backend + Recharge/OCR + Analytics + Frontend)
└── .github/workflows/
    ├── bot-runner.yml         # تشغيل البوت 24/7 + نفق Cloudflare + مزامنة قاعدة البيانات الخاصة
    └── pages.yml              # نشر مجلد docs/ تلقائياً على GitHub Pages
```

---

## 2. دليل أقسام `bot.py` (`Section Index`)

| القسم | الوصف | ما بداخله |
| :--- | :--- | :--- |
| **0. Imports & Index** | استيراد الوحدات الأساسية | `smart_core.storage`, `smart_core.text_utils`, `smart_core.catalogs` |
| **1. Config & Globals** | تحميل البيئة والملفات | `DATA_DIR`, `PRICE_SETTINGS`, `BOT_CARD_FRAMES`, `_get_store_name()`, `_get_support_url()` |
| **2. Users & Ledger** | إدارة المستخدمين والأرصدة | `get_user`, `update_balance`, `_record_new_bot_user`, `_record_group_member_event`, `_get_live_group_report` |
| **3. Admin & Store APIs** | واجهات HTTP (`/api/*`, `/admin/api/*`) | `/admin/api/state`, `/admin/api/bot-branding`, `/admin/api/bot-style`, `/admin/api/stickers`, `/admin/api/group-report`, `_merge_legacy_and_compute_visits`, `_record_visit_hit` |
| **4. Payment Verification & Avenor** | التحقق الآلي والذكي | `analyze_sms_verification`, `_atomic_claim_payment_tx`, `verify_receipt_with_ai`, Webhook + `ntfy` listener |
| **5. Bot UI & Branding** | رسائل تيليجرام التفاعلية | `send_welcome`, `send_welcome_card` (يدعم الإطارات `BOT_CARD_FRAMES` والترحيب المخصص), `_global_bot_visit_middleware` |
| **6. Top-Up & Withdraw** | خطوات شحن وسحب الرصيد | فودافون كاش / إنستاباي / بينانس / بايبال + فحص الإيصالات |
| **7. Admin TG Hub & Posters** | أوامر الأدمن بالبوت + توليد البوسترات | `open_admin_panel`, `serve_service_poster` |
| **8. Runner & Sync** | حلقة التشغيل والمزامنة | `polling_loop` (يشمل `chat_member` + `my_chat_member`), Cloud Tunnel supervisor |

---

## 3. واجهات الـ API الرئيسية (`Endpoints Reference`)

### أ) واجهات عامة للمتجر (`docs/index.html`)
- `GET /health` — فحص حيوية السيرفر وزمن الاستجابة.
- `GET /api/public/store` — المنتجات، الأسعار، العروض، الأخبار، وثيم/تخطيط الموقع.
- `POST|GET /api/public/visit` — تسجيل زيارات الموقع الحقيقية فقط (مفصولة عن زيارات البوت وعن `admin_dash`).
- `GET /api/public/asset/<welcome_banner|bot_logo>` — تقديم شعار البوت وبانر الترحيب المخصص.
- `GET /api/public/user/<uid>` / `POST /api/public/checkout` / `POST /api/public/coupon` / `POST /api/public/tickets`.

### ب) واجهات الأدمن المحمية (`_is_admin_web_authorized()`)
- `GET /admin/api/state` — كل بيانات الداشبورد + `bot_recent_visits` + `web_recent_visits` + `group_report` + `daily_traffic_report`.
- `GET /admin/api/group-report?refresh=1` — تحديث مباشر لعدد أعضاء جروب تيليجرام وسجل الدخول والخروج والأعضاء الجدد.
- `GET|POST /admin/api/bot-branding` — تعديل اسم/وصف/بايو/بانر/شعار البوت + عنوان/وصف/صورة الجروب المربوط عبر Telegram API.
- `POST /admin/api/bot-style` — تطبيق 20 استايل، 5 إطارات، أو 5 باقات تصميم كاملة بنقرة واحدة + ألوان وأعمدة القوائم.
- `GET|POST /admin/api/stickers` & `/import-pack` & `/test` — إدارة واستيراد حزم الستيكرز `t.me/addstickers/...`.
- `GET|POST /admin/api/custom-emojis` & `/import-pack` & `/verify` — إدارة الإيموجيات المتحركة المخصصة.
- `POST /admin/api/site-appearance` — حفظ ثيم وشكل الموقع العام والداشبورد سحابياً (`dash_theme`, `dash_shape`, `site_theme`, `site_layout`).

---

## 4. ملفات البيانات المشتركة (`DATA_DIR / bot_data/`)
- `users_db.json` — أرصدة المستخدمين، اللغة، تاريخ الانضمام (`joined_at`).
- `site_visits.json` — الزيارات المفصولة (`bot_daily`/`bot_total`/`bot_legacy_base`/`bot_recent` و `web_daily`/`web_total`/`web_legacy_base`/`web_recent`).
- `group_stats.json` — حركات دخول وخروج جروب تيليجرام اليومية/الشهرية وسجل الأعضاء الجدد.
- `price_settings.json` — إعدادات الأرباح، البوابات، البراند، التصميمات، وثيم الداشبورد/المتجر.
- `stickers.json` & `custom_emojis.json` — الستيكرز التفاعلية والإيموجيات المخصصة.

---

## 5. أين تعدّل عند الحاجة؟ (`Quick Edit Guide`)
- **تغيير أو إضافة استايل / باقة تصميم للبوت / إيموجي / فيديو منتج:** عدّل مباشرة في [smart_core/catalogs.py](smart_core/catalogs.py).
- **تعديل تنظيف أرقام الهواتف أو الأرقام العربية أو توقيت مصر:** عدّل في [smart_core/text_utils.py](smart_core/text_utils.py).
- **تعديل نظام الحفظ الاحتياطي للملفات:** عدّل في [smart_core/storage.py](smart_core/storage.py).
- **تعديل واجهة الداشبورد أو الأقسام:** راجع فهرس `<script>` في أعلى [docs/admin.html](docs/admin.html).
- **فحص شامل قبل أي رفع (`push`):** شغّل الأمر التالي وتأكد من طباعة `ALL_SYSTEM_VERIFICATION_TESTS_PASSED`:
  ```powershell
  python -B tests/verify_system.py
  ```
