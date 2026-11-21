import os
import telebot
import requests
import json
import urllib.parse
import uuid 
import threading
import time
import hmac
from flask import Flask, render_template_string, request, jsonify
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

# قراءة المتغيرات الأساسية مع قيم احتياطية آمنة
BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip() or "8987750439:AAGqJCL6nrqaxXLlo8a9MEnuQM-WqpcRtbU"
API_KEY = os.environ.get("API_KEY", "").strip() or "mgapi_67heSylTJAq26MI52L0Yl_1xr2Tl1oRg0JCihb-MJ78"
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "").strip() or "smart_services_secret_2026"
BASE_URL = (os.environ.get("BASE_URL", "").strip() or "https://api.mgstore.sbs/api/v1").rstrip('/')

# Render يضبط RENDER_EXTERNAL_URL تلقائياً
RENDER_EXTERNAL_URL = os.environ.get("RENDER_EXTERNAL_URL", "https://your-bot-app.onrender.com")

ADMIN_ID = os.environ.get("ADMIN_ID", "1941469722")  # 👑 الـ ID الخاص بك
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "@emadabdelhailm")
MAIN_BOT_LINK = os.environ.get("MAIN_BOT_LINK", "https://api.mgstore.sbs/api/v1")

PAYMENT_NUMBER = os.environ.get("PAYMENT_NUMBER", "01028835231")

# مجلد الحفظ. على Render اربطه بـ Persistent Disk (مثلاً /data) وإلا الملفات تضيع مع كل نشر
DATA_DIR = os.environ.get("DATA_DIR", "/data" if os.path.isdir("/data") else ".")
os.makedirs(DATA_DIR, exist_ok=True)
DB_FILE = os.path.join(DATA_DIR, 'users_db.json')
PRICES_FILE = os.path.join(DATA_DIR, 'custom_prices.json')
PRICE_SETTINGS_FILE = os.path.join(DATA_DIR, 'price_settings.json')
OFFERS_FILE = os.path.join(DATA_DIR, 'active_offers.json')
PHONES_FILE = os.path.join(DATA_DIR, 'phone_map.json')
ACTIVATION_FILE = os.path.join(DATA_DIR, 'activation_tokens.json')
PENDING_PAYMENTS_FILE = os.path.join(DATA_DIR, 'pending_payments.json')
PROCESSED_TX_FILE = os.path.join(DATA_DIR, 'processed_tx.json')
ORDERS_FILE = os.path.join(DATA_DIR, 'user_orders.json')
WITHDRAWALS_FILE = os.path.join(DATA_DIR, 'user_withdrawals.json')

# ترحيل تلقائي وآمن لأي ملفات موجودة سابقاً في المجلد الرئيسي إلى مجلد البيانات
if os.path.abspath(DATA_DIR) != os.path.abspath("."):
    for _fname in ['users_db.json', 'custom_prices.json', 'price_settings.json', 'active_offers.json', 'phone_map.json', 'activation_tokens.json', 'pending_payments.json', 'processed_tx.json', 'user_orders.json', 'user_withdrawals.json']:
        _old_f = os.path.join(".", _fname)
        _new_f = os.path.join(DATA_DIR, _fname)
        if os.path.exists(_old_f) and not os.path.exists(_new_f):
            try:
                import shutil
                shutil.copy2(_old_f, _new_f)
            except Exception as _e:
                print(f"Migration error for {_fname}: {_e}")

# قفل واحد لكل عمليات القراءة/الكتابة (يمنع تضارب تحديث الأرصدة)
DB_LOCK = threading.RLock()

def load_json_file(filename, default=None):
    if default is None: default = {}
    if not os.path.exists(filename): return default
    try:
        with open(filename, 'r', encoding='utf-8') as f: return json.load(f)
    except Exception: return default

def save_json_file(filename, data):
    # كتابة آمنة: ملف مؤقت ثم استبدال، حتى لا يتلف الملف لو توقف البرنامج أثناء الكتابة
    try:
        with DB_LOCK:
            tmp = filename + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            os.replace(tmp, filename)
    except Exception as e:
        print(f"Save error ({filename}): {e}")

CUSTOM_PRICES = load_json_file(PRICES_FILE, {})
PRICE_SETTINGS = load_json_file(PRICE_SETTINGS_FILE, {'profit_percent': 15.0, 'fixed_markup': 0.0})
ACTIVE_OFFERS = load_json_file(OFFERS_FILE, {})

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

    profit_pct = float(PRICE_SETTINGS.get('profit_percent', 15.0))
    fixed_add = float(PRICE_SETTINGS.get('fixed_markup', 0.0))
    final_price = cost * (1.0 + (profit_pct / 100.0)) + fixed_add
    return round(final_price, 2)

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)

user_payment_data = {}
user_withdraw_data = {}
admin_temp_state = {}
ACTIVATION_DB = load_json_file(ACTIVATION_FILE, {})
PHONE_MAP = load_json_file(PHONES_FILE, {})  # رقم الهاتف -> معرف المستخدم (محفوظ على القرص)
PENDING_PAYMENTS = load_json_file(PENDING_PAYMENTS_FILE, {})  # طلبات الشحن المعلقة
PROCESSED_TX = load_json_file(PROCESSED_TX_FILE, {})  # المعاملات المكتملة لمنع التكرار
USER_ORDERS = load_json_file(ORDERS_FILE, {})  # طلبات واشتراكات المستخدمين
USER_WITHDRAWALS = load_json_file(WITHDRAWALS_FILE, {})  # طلبات السحب
recent_user_purchases = {}

def get_api_headers():
    return {
        "Authorization": f"Bearer {API_KEY}",
        "x-api-key": API_KEY,
        "Content-Type": "application/json",
        "User-Agent": "SmartServicesBot/2.0"
    }

# ==========================================
# 2. قاعدة البيانات الآمنة للأرصدة
# ==========================================
# ملاحظة: DB_FILE مُعرّف بالأعلى داخل DATA_DIR (مثل /data/users_db.json) للحفاظ على الأرصدة عبر Persistent Disk

def load_db():
    return load_json_file(DB_FILE, {})

def save_db(db):
    save_json_file(DB_FILE, db)

def get_user(user_id, username=None):
    with DB_LOCK:
        db = load_db()
        uid_str = str(user_id)
        clean_username = username.strip().replace('@', '').lower() if username else ""

        if uid_str not in db:
            db[uid_str] = {'balance': 0.0, 'lang': 'ar', 'currency': 'EGP', 'username': clean_username}
            save_db(db)
        else:
            if clean_username and db[uid_str].get('username') != clean_username:
                db[uid_str]['username'] = clean_username
                save_db(db)
        return dict(db[uid_str])

ARABIC_DIGITS_TRANS = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')

def parse_amount(text):
    """تحويل أي نص أو رقم (حتى لو بالعربي أو مع رموز عملة) إلى رقم float صحيح."""
    if text is None: return None
    import re
    cleaned = str(text).translate(ARABIC_DIGITS_TRANS).replace(',', '.').strip()
    match = re.search(r'\d+(?:\.\d+)?', cleaned)
    if match:
        try:
            return float(match.group())
        except ValueError:
            return None
    return None

def update_balance(user_id, amount):
    with DB_LOCK:
        db = load_db()
        uid_str = str(user_id)
        if uid_str not in db:
            db[uid_str] = {'balance': 0.0, 'lang': 'ar', 'currency': 'EGP', 'username': ''}
        db[uid_str]['balance'] = round(db[uid_str].get('balance', 0.0) + amount, 2)
        save_db(db)
        return True

def try_deduct(user_id, amount):
    """يخصم المبلغ فقط لو الرصيد يكفي، كله داخل القفل. يرجع True/False."""
    with DB_LOCK:
        db = load_db()
        uid_str = str(user_id)
        if uid_str not in db or db[uid_str].get('balance', 0.0) < amount:
            return False
        db[uid_str]['balance'] = round(db[uid_str]['balance'] - amount, 2)
        save_db(db)
        return True

def normalize_phone(phone):
    """تطهير وتوحيد رقم الهاتف وتحويل الأرقام العربية ودعم معرفات إنستاباي واستخراج الرقم من أي نص مختلط."""
    if not phone: return ""
    import re
    cleaned = str(phone).translate(ARABIC_DIGITS_TRANS).strip()
    
    # 1. استخراج رقم مصري (010, 011, 012, 015) بدقة حتى لو كان محاطاً بنصوص أو مبالغ
    match = re.search(r'(?:(?:\+|00)?20|0)?(1[0125]\d{8})', cleaned)
    if match:
        return '0' + match.group(1)
        
    # 2. إذا كان معرف إنستاباي (IPA مثل name@instapay)
    if '@instapay' in cleaned.lower():
        return cleaned.lower()

    # 3. محاولة تنظيف الأرقام فقط كبديل
    digits = ''.join(ch for ch in cleaned if ch.isdigit())
    if digits.startswith('0020'): digits = digits[4:]
    elif digits.startswith('20') and len(digits) == 12: digits = digits[2:]
    if len(digits) == 10 and digits.startswith('1'): digits = '0' + digits
    return digits or cleaned.lower()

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
        'services': ['المنتجات', 'الخدمات', 'خدمات', '🛍️', '/services', '/products'],
        'account': ['حسابي', 'محفظتي', 'رصيدي', '👤', '/account'],
        'add_balance': ['شحن', 'شحن الرصيد', 'إيداع', 'ايداع', '💳', '/deposit', '/recharge'],
        'orders': ['طلباتي', 'اشتراكاتي', '📦', '/orders'],
        'admin_panel_btn': ['لوحة التحكم', 'الادمن', '👑', '/admin']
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

@app.route('/api/v1/webhook/payment-receipt', methods=['POST', 'GET'])
def ai_payment_webhook():
    import re
    # دعم التحقق من السر من الهيدر، أو الرابط، أو جسم الطلب (للتوافق مع MacroDroid / Tasker / SMS Forwarder)
    data = request.get_json(silent=True) or {}
    secret_provided = (
        request.headers.get('X-Webhook-Secret') or 
        request.headers.get('Authorization', '').replace('Bearer ', '').strip() or
        request.args.get('secret') or 
        request.args.get('token') or 
        data.get('secret') or 
        data.get('token') or ''
    )
    if not hmac.compare_digest(str(secret_provided).strip().encode('utf-8'), WEBHOOK_SECRET.encode('utf-8')):
        return jsonify({"status": "unauthorized", "message": "Invalid secret"}), 401

    try:
        raw_text = str(data.get('message') or data.get('sms') or data.get('text') or data.get('body') or data.get('content') or '')
        
        # استخراج رقم هاتف المرسل
        sender_phone = str(data.get('sender_phone') or data.get('phone') or data.get('from') or data.get('sender') or data.get('number') or '')
        
        # استخراج المبلغ
        amount_raw = data.get('amount') or data.get('value') or data.get('total')
        amount = parse_amount(amount_raw) if amount_raw is not None else None

        # لو كانت الرسالة نصية خام من فودافون كاش أو إنستاباي، نستخرج منها البيانات تلقائياً بالذكاء النمطي
        if raw_text:
            cleaned_text = raw_text.translate(ARABIC_DIGITS_TRANS)
            if not sender_phone:
                phone_match = re.search(r'(?:رقم\s*|من\s*|محفظة\s*|from\s*)?(01[0125]\d{8})', cleaned_text)
                if phone_match:
                    sender_phone = phone_match.group(1)
            if amount is None:
                amt_match = re.search(r'(?:مبلغ|قيمة|بمبلغ|amount)\s*[:=]?\s*([\d\.]+)', cleaned_text, re.IGNORECASE)
                if not amt_match:
                    amt_match = re.search(r'([\d\.]+)\s*(?:جنيه|جم|EGP|LE)', cleaned_text, re.IGNORECASE)
                if amt_match:
                    try: amount = float(amt_match.group(1))
                    except: pass

        if not amount or amount <= 0 or amount > 1_000_000:
            return jsonify({"status": "ignored", "reason": "invalid_amount"}), 400

        norm_phone = normalize_phone(sender_phone)
        
        # معرف المعاملة لمنع التكرار (Idempotency)
        tx_id = str(data.get('tx_id') or data.get('reference') or data.get('id') or f"{norm_phone}_{amount}_{int(time.time() // 180)}")
        with DB_LOCK:
            if tx_id in PROCESSED_TX:
                return jsonify({"status": "already_processed", "message": "Transaction already credited"}), 200

        # البحث عن صاحب الرقم
        target_uid = find_user_by_phone(norm_phone) if norm_phone else None
        
        # لو مش مربوط في PHONE_MAP، نبحث في الطلبات المعلقة عن نفس الرقم
        if not target_uid and norm_phone:
            with DB_LOCK:
                pending_disk = load_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)
                for req_id, req in reversed(list(pending_disk.items())):
                    if req.get('status') == 'pending' and normalize_phone(req.get('phone', '')) == norm_phone:
                        target_uid = req.get('user_id')
                        break

        # إذا وُجد المستخدم
        if target_uid:
            update_balance(target_uid, amount)
            user_info = get_user(target_uid)

            with DB_LOCK:
                PROCESSED_TX[tx_id] = {"uid": str(target_uid), "amount": amount, "phone": norm_phone, "time": time.time()}
                save_json_file(PROCESSED_TX_FILE, PROCESSED_TX)
                
                # تحديث أي طلبات معلقة لهذا المستخدم
                for req_id, req in PENDING_PAYMENTS.items():
                    if req.get('user_id') == str(target_uid) and req.get('status') == 'pending':
                        req['status'] = 'completed_ai'
                save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)

            # إشعار المستخدم فوراً
            try:
                bot.send_message(
                    int(target_uid),
                    f"🎉 **تم التحقق من التحويل بنجاح وشحن الرصيد تلقائياً!**\n\n"
                    f"💰 المبلغ المضاف: **{amount} EGP**\n"
                    f"💼 رصيدك الحالي: **{user_info.get('balance', 0)} EGP**\n\n"
                    f"🛍️ يمكنك الآن استعراض الخدمات والاشتراك مباشرة.",
                    parse_mode="Markdown"
                )
            except Exception: pass

            # إشعار الأدمن
            try:
                bot.send_message(
                    int(ADMIN_ID),
                    f"🤖 **إشعار شحن آلي (AI Webhook):**\n"
                    f"👤 المستخدم: `{target_uid}` (@{user_info.get('username') or 'بدون يوزر'})\n"
                    f"💰 المبلغ المضاف: **{amount} EGP**\n"
                    f"📱 الرقم المحول: `{norm_phone}`",
                    parse_mode="Markdown"
                )
            except Exception: pass

            return jsonify({"status": "success", "credited_to": target_uid, "amount": amount}), 200

        else:
            # وصل مبلغ ولكن الرقم غير مسجل لأي مستخدم
            try:
                bot.send_message(
                    int(ADMIN_ID),
                    f"⚠️ **وصل تحويل مالي لم يُربط بحساب أي مستخدم:**\n"
                    f"💰 المبلغ: **{amount} EGP**\n"
                    f"📱 الرقم: `{norm_phone or 'غير محدد'}`\n"
                    f"📝 نص الإشعار: `{raw_text[:150]}`\n\n"
                    f"💡 يمكنك شحنه يدوياً للمستخدم من لوحة الأدمن.",
                    parse_mode="Markdown"
                )
            except Exception: pass
            return jsonify({"status": "unmatched_user", "amount": amount, "sender_phone": norm_phone}), 200

    except Exception as e:
        print(f"Webhook error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500

# ==========================================
# 4. صفحات التفعيل وأيقونات الذكاء الاصطناعي
# ==========================================
def generate_active_service_link(service_name):
    token = uuid.uuid4().hex
    with DB_LOCK:
        ACTIVATION_DB[token] = {"service": service_name, "time": time.time()}
        save_json_file(ACTIVATION_FILE, ACTIVATION_DB)
    base_host = RENDER_EXTERNAL_URL.rstrip('/')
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

def get_service_icon(name):
    n = name.lower()
    if any(x in n for x in ['gemini', 'جيميناي']): return '✨'
    if any(x in n for x in ['gpt', 'chatgpt', 'openai']): return '🤖'
    if any(x in n for x in ['claude', 'كلود']): return '🧠'
    if any(x in n for x in ['midjourney', 'ميدجورني']): return '🌌'
    if any(x in n for x in ['ai', 'ذكاء', 'manus']): return '🪄'
    if any(x in n for x in ['capcut', 'كاب كات']): return '🎬'
    if any(x in n for x in ['creative', 'adobe', 'cloud', 'canva', 'تصميم']): return '🎨'
    if any(x in n for x in ['n8n', 'bot', 'automation']): return '⚡'
    if any(x in n for x in ['vpn', 'في بي إن', 'express']): return '🛡️'
    if any(x in n for x in ['netflix', 'نتفلكس']): return '🍿'
    if any(x in n for x in ['shahid', 'شاهد']): return '📺'
    if any(x in n for x in ['spotify', 'أنغامي']): return '🎵'
    if any(x in n for x in ['pubg', 'ببجي', 'game']): return '🎮'
    return '💠'

# ==========================================
# 5. قاموس واجهة البوت وتنسيقات العرض الفاخرة
# ==========================================
LANGS = {
    'ar': {
        'welcome': (
            "🌟 **مرحباً بك في متجر الاشتراكات الرقمية الذكي** 🌟\n"
            "━━━━━━━━━━━━━━━━━━━━━\n"
            "⚡ **وجهتك الأولى لأفضل الاشتراكات والحسابات الأصلية:**\n\n"
            "🤖 **أدوات الذكاء الاصطناعي:** ChatGPT Plus, Claude, ElevenLabs\n"
            "🛡️ **برامج VPN والحماية:** ExpressVPN, Surfshark\n"
            "🎨 **التصميم والمونتاج:** Adobe Creative Cloud, CapCut Pro, Figma\n"
            "📺 **المشاهدة والترفيه:** Prime Video, YouTube Premium\n"
            "🎓 **المنصات التعليمية:** Coursera, Udemy, edX\n"
            "💼 **حسابات الإنتاجية:** Microsoft 365, Notion, Outlook\n"
            "━━━━━━━━━━━━━━━━━━━━━\n"
            "✨ **لماذا تختار متجرنا؟**\n"
            "🚀 **تسليم وسحب فوري** مباشر في الشات بمجرد الطلب\n"
            "🛡️ **ضمان كامل ومستمر** على جميع المنتجات\n"
            "💳 **شحن محفظة فوري وآلي** عبر فودافون كاش و InstaPay\n"
            "👨‍💼 **دعم فني مباشر ومتابعة مستمرة**\n"
            "━━━━━━━━━━━━━━━━━━━━━\n"
            "👇 **اختر ما تحتاجه من القائمة أدناه للبدء:**"
        ),
        'services': "🛍️ المنتجات المتاحة", 
        'orders': "📦 طلباتي", 
        'account': "👤 حسابي ومحفظتي", 
        'add_balance': "💳 شحن الرصيد",
        'admin_panel_btn': "👑 لوحة التحكم",
        'choose_amount': "💳 **شحن المحفظة والإيداع الفوري**\n━━━━━━━━━━━━━━━━━━━━━\n⚡ **اختر مبلغ الشحن المطلوب أو أدخل مبلغاً مخصصاً:**\n*(الحد الأدنى: 10 EGP • الحد الأقصى: 50,000 EGP)*",
        'ask_custom_amount': "✏️ **أدخل المبلغ المراد شحنه بالأرقام (بالجنيه المصري EGP):**",
        'choose_method': "🇪🇬 **اختر طريقة الدفع المناسبة لك:**\n\n💰 المبلغ المحدد: **`{0} EGP`**",
        'insufficient': "⚠️ **رصيدك الحالي غير كافٍ!**\n\n💰 المطلوب: `{0} EGP`\n💳 رصيدك: `{1} EGP`",
        'buy_btn': "⚡ شراء وسحب فوري",
        'account_info': "👤 **بطاقة العضوية والمحفظة**\n━━━━━━━━━━━━━━━━━━━━━\n🆔 المعرف: `{}`\n💰 رصيدك المتاح: **{} EGP** 🟢",
        'details': "{} **{}**\n\n📝 **التفاصيل:**\n{}\n\n📦 **المخزون:** `{}`\n💎 **السعر:** **{} EGP**"
    }
}

def main_menu(user_id, lang='ar'):
    l = LANGS.get(lang, LANGS['ar'])
    markup = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.row(KeyboardButton(l['services']), KeyboardButton(l['account']))
    markup.row(KeyboardButton(l['add_balance']), KeyboardButton(l['orders']))
    if str(user_id) == str(ADMIN_ID):
        markup.row(KeyboardButton(l['admin_panel_btn']))
    return markup

@bot.message_handler(commands=['start'])
def send_welcome(message):
    try:
        user_id = message.chat.id
        get_user(user_id, message.from_user.username)
        bot.reply_to(message, LANGS['ar']['welcome'], reply_markup=main_menu(user_id), parse_mode="Markdown")
    except Exception as e:
        print(f"Error: {e}")

# ==========================================
# 6. نظام شحن وإيداع الرصيد
# ==========================================
@bot.message_handler(func=lambda msg: is_btn(msg, 'add_balance') or (msg.text and msg.text.strip().lower() in ['إيداع', 'ايداع', 'شحن', 'شحن الرصيد', '/deposit', '/recharge', '💳 إيداع', '💳 شحن']))
def start_recharge(message):
    markup = InlineKeyboardMarkup(row_width=2).add(
        InlineKeyboardButton("⚡ 50 EGP", callback_data="recharge_amt_50"),
        InlineKeyboardButton("🔥 100 EGP", callback_data="recharge_amt_100"),
        InlineKeyboardButton("💎 250 EGP", callback_data="recharge_amt_250"),
        InlineKeyboardButton("👑 500 EGP", callback_data="recharge_amt_500"),
        InlineKeyboardButton("✏️ مبلغ مخصص", callback_data="recharge_custom"),
        InlineKeyboardButton("❌ إلغاء", callback_data="recharge_cancel")
    )
    bot.send_message(message.chat.id, LANGS['ar']['choose_amount'], reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data == 'start_recharge')
def start_recharge_callback(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    markup = InlineKeyboardMarkup(row_width=2).add(
        InlineKeyboardButton("⚡ 50 EGP", callback_data="recharge_amt_50"),
        InlineKeyboardButton("🔥 100 EGP", callback_data="recharge_amt_100"),
        InlineKeyboardButton("💎 250 EGP", callback_data="recharge_amt_250"),
        InlineKeyboardButton("👑 500 EGP", callback_data="recharge_amt_500"),
        InlineKeyboardButton("✏️ مبلغ مخصص", callback_data="recharge_custom"),
        InlineKeyboardButton("❌ إلغاء", callback_data="recharge_cancel")
    )
    try:
        bot.edit_message_text(LANGS['ar']['choose_amount'], call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="Markdown")
    except:
        bot.send_message(call.message.chat.id, LANGS['ar']['choose_amount'], reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data.startswith('recharge_amt_') or call.data == 'recharge_custom')
def recharge_amount_handler(call):
    user_id = call.message.chat.id
    try: bot.answer_callback_query(call.id)
    except: pass
    if call.data == 'recharge_custom':
        msg = bot.send_message(user_id, LANGS['ar']['ask_custom_amount'], parse_mode="Markdown")
        bot.register_next_step_handler(msg, process_custom_amount)
    else:
        amt = float(call.data.split('_')[2])
        user_payment_data[user_id] = {'amount': amt}
        show_payment_methods(user_id, call.message.message_id, amt)

def process_custom_amount(message):
    user_id = message.chat.id
    if message.text and message.text.strip() in ["❌ إلغاء", "إلغاء", "/cancel"]:
        bot.clear_step_handler_by_chat_id(user_id)
        bot.send_message(user_id, "❌ تم إلغاء الشحن.", reply_markup=main_menu(user_id))
        return
    try:
        amt = parse_amount(message.text.strip())
        if not amt or amt < 10 or amt > 50000:
            bot.send_message(user_id, "⚠️ المبلغ يجب أن يكون بين 10 و 50,000 EGP. يرجى إدخال مبلغ صحيح:")
            bot.register_next_step_handler(message, process_custom_amount)
            return
        user_payment_data[user_id] = {'amount': amt}
        show_payment_methods_msg(user_id, amt)
    except:
        bot.send_message(user_id, "⚠️ يرجى إدخال مبلغ صحيح بالأرقام.")
        bot.register_next_step_handler(message, process_custom_amount)

def show_payment_methods(user_id, message_id, amount):
    text = LANGS['ar']['choose_method'].format(amount)
    markup = InlineKeyboardMarkup(row_width=2).add(
        InlineKeyboardButton("🇪🇬 فودافون كاش ومحافظ", callback_data="pay_egypt"),
        InlineKeyboardButton("💳 InstaPay (إنستاباي)", callback_data="pay_instapay"),
        InlineKeyboardButton("❌ إلغاء", callback_data="recharge_cancel")
    )
    try: bot.edit_message_text(text, user_id, message_id, reply_markup=markup, parse_mode="Markdown")
    except: bot.send_message(user_id, text, reply_markup=markup, parse_mode="Markdown")

def show_payment_methods_msg(user_id, amount):
    text = LANGS['ar']['choose_method'].format(amount)
    markup = InlineKeyboardMarkup(row_width=2).add(
        InlineKeyboardButton("🇪🇬 فودافون كاش ومحافظ", callback_data="pay_egypt"),
        InlineKeyboardButton("💳 InstaPay (إنستاباي)", callback_data="pay_instapay"),
        InlineKeyboardButton("❌ إلغاء", callback_data="recharge_cancel")
    )
    bot.send_message(user_id, text, reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data in ['pay_egypt', 'pay_instapay'])
def choose_payment_gateway(call):
    user_id = call.message.chat.id
    try: bot.answer_callback_query(call.id)
    except: pass
    # استرجاع المبلغ أو اعتماد 50 كقيمة افتراضية حتى لا تفشل الجلسة أبداً
    amount = user_payment_data.get(user_id, {}).get('amount', 50.0)
    method_name = "InstaPay (إنستاباي)" if call.data == 'pay_instapay' else "فودافون كاش ومحافظ إلكترونية"
    user_payment_data[user_id] = {'amount': amount, 'method': method_name}

    instapay_hint = "\n💡 يمكنك التحويل على إنستاباي برقم الهاتف مباشرة." if call.data == 'pay_instapay' else ""

    text = (
        f"🛒 **طلب إيداع وشحن الرصيد ({method_name})**\n\n"
        f"💵 المبلغ المطلوب: `{int(amount)} EGP`\n"
        f"📱 حوّل إلى الرقم التالي (اضغط للنسخ):\n👉 `{PAYMENT_NUMBER}`{instapay_hint}\n\n"
        f"⚠️ **لتأكيد الإيداع وإضافة الرصيد فوراً:**\n"
        f"1️⃣ أدخل **رقم هاتفك** (أو معرف إنستاباي) الذي قمت بالتحويل منه للتحقق الآلي.\n"
        f"2️⃣ أو أرسل **صورة إيصال التحويل (سكرين شوت)** وسيقوم المشرف بتأكيدها فوراً!"
    )
    markup = InlineKeyboardMarkup().add(InlineKeyboardButton("❌ إلغاء", callback_data="recharge_cancel"))
    try:
        bot.delete_message(user_id, call.message.message_id)
    except: pass
    msg = bot.send_message(user_id, text, reply_markup=markup, parse_mode="Markdown")
    bot.register_next_step_handler(msg, receive_payment_proof)

def receive_payment_proof(message):
    user_id = message.chat.id
    if message.text and message.text.strip() in ["❌ إلغاء", "إلغاء", "/cancel"]:
        if user_id in user_payment_data:
            del user_payment_data[user_id]
        bot.clear_step_handler_by_chat_id(user_id)
        bot.send_message(user_id, "❌ تم إلغاء الشحن.", reply_markup=main_menu(user_id))
        return

    session = user_payment_data.get(user_id, {})
    amount = session.get('amount', 50.0)
    req_id = f"pay_{uuid.uuid4().hex[:8]}"

    # الحالة 1: المستخدم أرسل صورة إيصال التحويل (سكرين شوت)
    if message.photo:
        file_id = message.photo[-1].file_id
        # استخراج الهاتف أو المعرف من الكابشن إن وُجد
        caption_phone = normalize_phone(message.caption) if message.caption else ""
        recorded_phone = caption_phone or session.get('phone', 'غير محدد')
        if caption_phone:
            session['phone'] = caption_phone
            with DB_LOCK:
                PHONE_MAP[caption_phone] = str(user_id)
                save_json_file(PHONES_FILE, PHONE_MAP)

        with DB_LOCK:
            PENDING_PAYMENTS[req_id] = {
                "user_id": str(user_id),
                "username": message.from_user.username or "",
                "amount": amount,
                "phone": recorded_phone,
                "method": session.get('method', 'تحويل'),
                "photo_id": file_id,
                "status": "pending",
                "time": time.time()
            }
            save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)

        bot.send_message(
            user_id,
            "✅ **تم استلام صورة إيصال التحويل بنجاح!**\n\n"
            "⏳ جاري مراجعة الإيصال من الإدارة وسيتم إضافة المبلغ لرصيدك خلال دقائق قليلة.",
            parse_mode="Markdown",
            reply_markup=main_menu(user_id)
        )

        admin_markup = InlineKeyboardMarkup(row_width=2).add(
            InlineKeyboardButton(f"✅ تأكيد وشحن ({int(amount)} EGP)", callback_data=f"pay_aprv_{req_id}"),
            InlineKeyboardButton("❌ رفض الإيصال", callback_data=f"pay_rej_{req_id}")
        )
        caption = (
            f"🧾 **إيصال تحويل جديد من مستخدم!**\n\n"
            f"👤 المستخدم: @{message.from_user.username or 'بدون يوزر'} (`{user_id}`)\n"
            f"💵 المبلغ: **{int(amount)} EGP**\n"
            f"💳 الطريقة: {session.get('method', 'تحويل')}\n"
            f"📱 الرقم/المعرف: `{recorded_phone}`"
        )
        try:
            bot.send_photo(int(ADMIN_ID), file_id, caption=caption, reply_markup=admin_markup, parse_mode="Markdown")
        except Exception as e:
            print(f"Error sending photo to admin: {e}")
        return

    # الحالة 2: المستخدم أرسل نصاً (رقم الهاتف أو معرف إنستاباي)
    if not message.text:
        bot.send_message(user_id, "⚠️ يرجى إدخال رقم هاتفك كتابةً أو إرسال صورة إيصال التحويل:")
        bot.register_next_step_handler(message, receive_payment_proof)
        return

    phone_raw = message.text.strip()
    norm_phone = normalize_phone(phone_raw)
    if not norm_phone or len(norm_phone) < 4:
        bot.send_message(user_id, "⚠️ يرجى إدخال رقم هاتف صحيح (مثل 010xxxxxxxx) أو معرف إنستاباي، أو إرسال صورة الإيصال:")
        bot.register_next_step_handler(message, receive_payment_proof)
        return

    if user_id in user_payment_data:
        user_payment_data[user_id]['phone'] = norm_phone

    with DB_LOCK:
        PHONE_MAP[norm_phone] = str(user_id)
        save_json_file(PHONES_FILE, PHONE_MAP)

        PENDING_PAYMENTS[req_id] = {
            "user_id": str(user_id),
            "username": message.from_user.username or "",
            "amount": amount,
            "phone": norm_phone,
            "method": session.get('method', 'تحويل'),
            "status": "pending",
            "time": time.time()
        }
        save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)

    bot.send_message(
        user_id,
        f"📱 **تم تسجيل رقمك (`{norm_phone}`) بنجاح!**\n\n"
        f"💵 المبلغ: **{int(amount)} EGP**\n"
        f"⏳ **النظام الآلي يراقب وصول التحويل الآن وسيتم الشحن فوراً.**\n\n"
        f"📸 **لتسريع الشحن:** يمكنك أيضاً إرسال صورة إيصال التحويل (سكرين شوت) الآن مباشرة في الشات.",
        parse_mode="Markdown",
        reply_markup=main_menu(user_id)
    )

    admin_markup = InlineKeyboardMarkup(row_width=2).add(
        InlineKeyboardButton(f"✅ شحن فوري ({int(amount)} EGP)", callback_data=f"pay_aprv_{req_id}"),
        InlineKeyboardButton("❌ رفض", callback_data=f"pay_rej_{req_id}")
    )
    admin_msg = (
        f"📥 **طلب شحن رصيد جديد (في الانتظار):**\n\n"
        f"👤 المستخدم: @{message.from_user.username or 'بدون يوزر'} (`{user_id}`)\n"
        f"💵 المبلغ: **{int(amount)} EGP**\n"
        f"📱 رقم المحول: `{norm_phone}`\n"
        f"💳 الطريقة: {session.get('method', 'تحويل')}"
    )
    try:
        bot.send_message(int(ADMIN_ID), admin_msg, reply_markup=admin_markup, parse_mode="Markdown")
    except Exception as e:
        print(f"Error alerting admin: {e}")

@bot.message_handler(content_types=['photo'])
def handle_general_photo(message):
    """التقاط صور إيصالات التحويل المرسلة من المستخدم في أي وقت."""
    user_id = message.chat.id
    recent_req = None
    with DB_LOCK:
        for r_id, req in reversed(list(PENDING_PAYMENTS.items())):
            if req.get('user_id') == str(user_id) and req.get('status') == 'pending':
                recent_req = (r_id, req)
                break

    if recent_req or user_id in user_payment_data:
        r_id, req = recent_req if recent_req else (f"pay_{uuid.uuid4().hex[:8]}", {})
        amount = req.get('amount') or user_payment_data.get(user_id, {}).get('amount', 50.0)
        file_id = message.photo[-1].file_id

        with DB_LOCK:
            if r_id not in PENDING_PAYMENTS:
                PENDING_PAYMENTS[r_id] = {
                    "user_id": str(user_id),
                    "username": message.from_user.username or "",
                    "amount": amount,
                    "phone": user_payment_data.get(user_id, {}).get('phone', 'غير محدد'),
                    "status": "pending",
                    "time": time.time()
                }
            PENDING_PAYMENTS[r_id]['photo_id'] = file_id
            save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)

        bot.send_message(user_id, "✅ **تم استلام صورة الإيصال بنجاح!**\n⏳ جاري مراجعتها وتأكيد الشحن فوراً.", parse_mode="Markdown")

        admin_markup = InlineKeyboardMarkup(row_width=2).add(
            InlineKeyboardButton(f"✅ تأكيد وشحن ({int(amount)} EGP)", callback_data=f"pay_aprv_{r_id}"),
            InlineKeyboardButton("❌ رفض الإيصال", callback_data=f"pay_rej_{r_id}")
        )
        caption = (
            f"🧾 **إيصال دفع وارد من مستخدم!**\n\n"
            f"👤 المستخدم: @{message.from_user.username or 'بدون يوزر'} (`{user_id}`)\n"
            f"💵 المبلغ: **{int(amount)} EGP**\n"
            f"📱 الرقم المسجل: `{req.get('phone', user_payment_data.get(user_id, {}).get('phone', 'غير محدد'))}`"
        )
        try:
            bot.send_photo(int(ADMIN_ID), file_id, caption=caption, reply_markup=admin_markup, parse_mode="Markdown")
        except Exception as e:
            print(f"Error forwarding photo to admin: {e}")
    else:
        bot.send_message(user_id, "📸 **إذا كنت تريد شحن رصيدك:**\nيرجى الضغط على زر 💳 **شحن الرصيد** من القائمة أولاً واختيار المبلغ ثم إرسال الإيصال.", reply_markup=main_menu(user_id))

@bot.callback_query_handler(func=lambda call: call.data.startswith('pay_aprv_') or call.data.startswith('pay_rej_'))
def handle_payment_approval_rejection(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    if str(call.message.chat.id) != str(ADMIN_ID):
        try: bot.answer_callback_query(call.id, "⚠️ غير مصرح لك.", show_alert=True)
        except: pass
        return

    action = call.data.split('_')[1]
    req_id = call.data.split('_')[2]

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

        target_uid = str(req.get('user_id'))
        amount = float(req.get('amount', 0))

        if action == 'aprv':
            req['status'] = 'approved'
            req['approved_at'] = time.time()
            save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)

            update_balance(target_uid, amount)
            user_info = get_user(target_uid)
            new_bal = user_info.get('balance', 0.0)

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

            try:
                bot.send_message(
                    int(target_uid),
                    f"🎉 **تم تأكيد عملية الدفع وشحن رصيدك بنجاح!**\n\n"
                    f"💰 المبلغ المضاف: **{amount} EGP**\n"
                    f"💼 رصيدك الحالي: **{new_bal} EGP**\n\n"
                    f"🛍️ يمكنك الآن استعراض الخدمات والاشتراك مباشرة.",
                    parse_mode="Markdown"
                )
            except Exception as e:
                print(f"Notify user error: {e}")

        elif action == 'rej':
            req['status'] = 'rejected'
            req['rejected_at'] = time.time()
            save_json_file(PENDING_PAYMENTS_FILE, PENDING_PAYMENTS)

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
            except Exception: pass

            try:
                bot.send_message(
                    int(target_uid),
                    f"❌ **تم رفض طلب الشحن الخاص بك.**\n\n"
                    f"إذا كنت قد قمت بالتحويل بالفعل، يرجى التواصل مع الإدارة: {ADMIN_USERNAME}",
                    parse_mode="Markdown"
                )
            except Exception: pass

@bot.callback_query_handler(func=lambda call: call.data == 'recharge_cancel')
def cancel_recharge(call):
    user_id = call.message.chat.id
    bot.clear_step_handler_by_chat_id(user_id)
    if user_id in user_payment_data:
        del user_payment_data[user_id]
    try: bot.answer_callback_query(call.id, "❌ تم الإلغاء.")
    except: pass
    try: bot.delete_message(user_id, call.message.message_id)
    except: pass
    bot.send_message(user_id, "❌ تم إلغاء عملية الشحن.", reply_markup=main_menu(user_id))

# ==========================================
# 6.2 نظام سحب الرصيد (Withdrawal)
# ==========================================
@bot.message_handler(func=lambda msg: msg.text and msg.text.strip().lower() in ['سحب', 'سحب الرصيد', 'طلب سحب', '/withdraw', '💸 سحب', '💸 سحب الرصيد'])
def start_withdraw_msg(message):
    initiate_withdraw(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data == 'start_withdraw')
def start_withdraw_callback(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    initiate_withdraw(call.message.chat.id)

def initiate_withdraw(user_id):
    user = get_user(user_id)
    bal = float(user.get('balance', 0.0))
    if bal < 10.0:
        bot.send_message(
            user_id,
            f"⚠️ **رصيدك الحالي ({bal} EGP) أقل من الحد الأدنى للسحب (10 EGP).**\n\n"
            f"💡 يمكنك استخدام رصيدك مباشرة في شراء وتفعيل الخدمات الرقمية.",
            parse_mode="Markdown"
        )
        return

    text = (
        f"💸 **طلب سحب الرصيد:**\n\n"
        f"💼 رصيدك المتاح للسحب: **`{bal} EGP`**\n"
        f"💵 الحد الأدنى للسحب: `10 EGP`\n\n"
        f"✏️ **أدخل المبلغ المراد سحبه بالجنيه المصري:**"
    )
    markup = InlineKeyboardMarkup().add(InlineKeyboardButton("❌ إلغاء", callback_data="withdraw_cancel"))
    msg = bot.send_message(user_id, text, reply_markup=markup, parse_mode="Markdown")
    bot.register_next_step_handler(msg, process_withdraw_amount)

def process_withdraw_amount(message):
    user_id = message.chat.id
    if message.text and message.text.strip() in ["❌ إلغاء", "إلغاء", "/cancel"]:
        bot.clear_step_handler_by_chat_id(user_id)
        bot.send_message(user_id, "❌ تم إلغاء طلب السحب.", reply_markup=main_menu(user_id))
        return

    user = get_user(user_id)
    bal = float(user.get('balance', 0.0))
    amt = parse_amount(message.text.strip() if message.text else "")
    if not amt or amt < 10.0 or amt > bal:
        msg = bot.send_message(
            user_id,
            f"⚠️ يرجى إدخال مبلغ صحيح بين `10` و `{bal} EGP`:\n(أو اكتب 'إلغاء' للتراجع)",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, process_withdraw_amount)
        return

    user_withdraw_data[user_id] = {'amount': amt}
    text = (
        f"📱 **تحويل مبلغ: `{amt} EGP`**\n\n"
        f"✏️ **أدخل رقم المحفظة (فودافون كاش / أورنج / اتصالات / وي) أو معرف إنستاباي المراد استلام المبلغ عليه:**"
    )
    markup = InlineKeyboardMarkup().add(InlineKeyboardButton("❌ إلغاء", callback_data="withdraw_cancel"))
    msg = bot.send_message(user_id, text, reply_markup=markup, parse_mode="Markdown")
    bot.register_next_step_handler(msg, process_withdraw_account)

def process_withdraw_account(message):
    user_id = message.chat.id
    if message.text and message.text.strip() in ["❌ إلغاء", "إلغاء", "/cancel"]:
        if user_id in user_withdraw_data:
            del user_withdraw_data[user_id]
        bot.clear_step_handler_by_chat_id(user_id)
        bot.send_message(user_id, "❌ تم إلغاء طلب السحب.", reply_markup=main_menu(user_id))
        return

    account_raw = message.text.strip() if message.text else ""
    norm_acc = normalize_phone(account_raw)
    if not norm_acc or len(norm_acc) < 4:
        msg = bot.send_message(user_id, "⚠️ يرجى إدخال رقم هاتف صحيح أو معرف إنستاباي صالح للاستلام:")
        bot.register_next_step_handler(msg, process_withdraw_account)
        return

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
        bot.send_message(int(ADMIN_ID), admin_txt, reply_markup=admin_mk, parse_mode="Markdown")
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

    parts = call.data.split('_')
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
@bot.message_handler(func=lambda msg: is_btn(msg, 'admin_panel_btn'))
def handle_admin_button(message):
    if str(message.chat.id) != str(ADMIN_ID): return
    open_admin_panel(message.chat.id)

def open_admin_panel(chat_id):
    with DB_LOCK:
        p_count = len([k for k, v in PENDING_PAYMENTS.items() if v.get('status') == 'pending'])
        w_count = len([k for k, v in USER_WITHDRAWALS.items() if v.get('status') == 'pending'])
    pct = PRICE_SETTINGS.get('profit_percent', 15.0)
    markup = InlineKeyboardMarkup(row_width=1).add(
        InlineKeyboardButton("💼 فحص رصيد المزود الأساسي", callback_data="adm_wallet"),
        InlineKeyboardButton(f"📥 طلبات الشحن المعلقة ({p_count})", callback_data="adm_pending_recharges"),
        InlineKeyboardButton(f"💸 طلبات السحب المعلقة ({w_count})", callback_data="adm_pending_withdrawals"),
        InlineKeyboardButton("👥 عرض المستخدمين والأرصدة", callback_data="adm_users_list"),
        InlineKeyboardButton("💰 شحن رصيد لمستخدم يدوياً", callback_data="adm_add_balance"),
        InlineKeyboardButton("💸 خصم رصيد من مستخدم", callback_data="adm_remove_balance"),
        InlineKeyboardButton(f"📈 نسبة وهامش الربح العام (+{pct}%)", callback_data="adm_profit_margin"),
        InlineKeyboardButton("✏️ تعديل سعر خدمة محددة", callback_data="adm_edit_prices"),
        InlineKeyboardButton("🎁 إدارة العروض والخصومات", callback_data="adm_manage_offers")
    )
    bot.send_message(chat_id, "👑 **لوحة تحكم الأدمن الشاملة:**", reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data.startswith('adm_'))
def admin_callbacks(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    if str(call.message.chat.id) != str(ADMIN_ID):
        try: bot.answer_callback_query(call.id, "⚠️ غير مصرح لك.", show_alert=True)
        except: pass
        return
    action = call.data
    
    if action == 'adm_wallet':
        try: bot.answer_callback_query(call.id)
        except: pass
        try:
            res = requests.get(f"{BASE_URL}/balance", headers=get_api_headers(), timeout=10).json()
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
            txt = f"▪️ المستخدم: @{u_name} (`{u_id}`)\n💰 المبلغ: **{amt} EGP**{photo_info}\n📱 الرقم: `{ph}`"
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
            txt = f"▪️ المستخدم: @{u_name} (`{u_id}`)\n💰 المبلغ: **{amt} EGP**\n📱 الحساب المستلم: `{acc}`"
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

    elif action == 'adm_users_list':
        try: bot.answer_callback_query(call.id)
        except: pass
        db = load_db()
        text = "👥 **قائمة المستخدمين والأرصدة:**\n\n"
        for uid, info in db.items():
            text += f"▪️ `{uid}` | @{info.get('username')} | **{info.get('balance', 0.0)} جنيه**\n"
        bot.send_message(call.message.chat.id, text[:4000], parse_mode="Markdown")
        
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

@bot.callback_query_handler(func=lambda call: call.data.startswith('offer_toggle_'))
def handle_offer_toggle(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    if str(call.message.chat.id) != str(ADMIN_ID):
        try: bot.answer_callback_query(call.id, "⚠️ غير مصرح لك.", show_alert=True)
        except: pass
        return
    s_id = call.data.split('_')[2]
    if s_id in ACTIVE_OFFERS:
        ACTIVE_OFFERS.remove(s_id)
        msg_text = "❌ تم إلغاء العرض عن الخدمة."
    else:
        ACTIVE_OFFERS.add(s_id)
        msg_text = "🔥 تم تفعيل العرض على الخدمة بنجاح!"
    save_json_file(OFFERS_FILE, list(ACTIVE_OFFERS))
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
    val = call.data.split('_')[2]
    if val == 'custom':
        msg = bot.send_message(call.message.chat.id, "✏️ **أدخل نسبة الربح المئوية الجديدة بالأرقام (مثلاً: 25):**", parse_mode="Markdown")
        bot.register_next_step_handler(msg, save_custom_margin)
    else:
        new_pct = float(val)
        PRICE_SETTINGS['profit_percent'] = new_pct
        save_json_file(PRICE_SETTINGS_FILE, PRICE_SETTINGS)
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
    s_id = call.data.split('_')[2]
    services = get_available_services()
    selected = next((s for s in services if str(s.get('id') or s.get('product_id')) == str(s_id)), None)
    
    s_name = selected.get('name') if selected else f"خدمة #{s_id}"
    cost = float(selected.get('price_egp') or selected.get('price') or 0) if selected else 0.0
    current_selling = calculate_service_price(selected) if selected else 0.0

    txt = (
        f"💵 **تعديل سعر خدمة:** `{s_name}`\n\n"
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
            current_balance = db[target_uid].get('balance', 0.0)
            db[target_uid]['balance'] = round(max(0.0, current_balance - amount), 2)
            save_db(db)
        bot.send_message(ADMIN_ID, f"✅ تم خصم `{amount} جنيه` بنجاح.\n💼 رصيد المستخدم الحالي: `{db[target_uid]['balance']} جنيه`", parse_mode="Markdown")
    except:
        bot.send_message(message.chat.id, "⚠️ حدث خطأ أثناء خصم الرصيد.")

def show_user_orders(chat_id):
    uid_str = str(chat_id)
    with DB_LOCK:
        orders_disk = load_json_file(ORDERS_FILE, USER_ORDERS)
        orders = orders_disk.get(uid_str, [])
    if not orders:
        bot.send_message(chat_id, "📦 **ليس لديك أي طلبات اشتراك سابقة حالياً.**", parse_mode="Markdown")
    else:
        text = "📦 **قائمة طلباتك واشتراكاتك السابقة:**\n\n"
        markup = InlineKeyboardMarkup(row_width=1)
        for idx, o in enumerate(reversed(orders[-5:]), 1):
            text += f"▫️ **طلب #{idx}** | الخدمة: `{o.get('service_id')}` | السعر: `{o.get('price')} EGP`\n📅 `{o.get('date')}`\n\n"
            if o.get('link'):
                markup.add(InlineKeyboardButton(f"🚀 فتح رابط تفعيل طلب #{idx}", url=o.get('link')))
        bot.send_message(chat_id, text, reply_markup=markup if markup.keyboard else None, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data == 'my_orders_cb')
def my_orders_callback_handler(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    show_user_orders(call.message.chat.id)

@bot.message_handler(func=lambda msg: is_btn(msg, 'account') or is_btn(msg, 'orders') or (msg.text and msg.text.strip().lower() in ['حسابي', 'محفظتي', 'رصيدي', '/account', 'طلباتي', '/orders']))
def basic_buttons(message):
    uid_str = str(message.chat.id)
    user = get_user(message.chat.id, message.from_user.username)
    if is_btn(message, 'account') or (message.text and message.text.strip().lower() in ['حسابي', 'محفظتي', 'رصيدي', '/account']):
        # البحث عن حالة آخر عملية إيداع وسحب للمستخدم
        last_deposit_text = ""
        with DB_LOCK:
            user_deposits = [req for req in PENDING_PAYMENTS.values() if req.get('user_id') == uid_str]
            user_withdraws = [req for req in USER_WITHDRAWALS.values() if req.get('user_id') == uid_str]
            user_orders_list = USER_ORDERS.get(uid_str, [])
        
        if user_deposits:
            last_dep = user_deposits[-1]
            st = last_dep.get('status')
            amt = last_dep.get('amount')
            if st in ['approved', 'completed_ai']:
                last_deposit_text += f"\n💳 **آخر إيداع:** `{amt} EGP` (✅ مكتمل)"
            elif st == 'pending':
                last_deposit_text += f"\n💳 **آخر إيداع:** `{amt} EGP` (⏳ قيد المراجعة)"
            elif st == 'rejected':
                last_deposit_text += f"\n💳 **آخر إيداع:** `{amt} EGP` (❌ مرفوض)"

        if user_withdraws:
            last_wth = user_withdraws[-1]
            w_st = last_wth.get('status')
            w_amt = last_wth.get('amount')
            if w_st == 'approved':
                last_deposit_text += f"\n💸 **آخر سحب:** `{w_amt} EGP` (✅ تم التحويل)"
            elif w_st == 'pending':
                last_deposit_text += f"\n💸 **آخر سحب:** `{w_amt} EGP` (⏳ قيد المراجعة)"
            elif w_st == 'rejected':
                last_deposit_text += f"\n💸 **آخر سحب:** `{w_amt} EGP` (❌ مرفوض)"

        bal = user.get('balance', 0.0)
        u_name = f"@{user.get('username')}" if user.get('username') else "عميل مميز"
        history_section = f"\n\n📊 **النشاط الأخير:**{last_deposit_text}" if last_deposit_text else ""

        text = (
            f"👤 **بطاقة العضوية والمحفظة**\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"🆔 **معرف الحساب:** `{message.chat.id}`\n"
            f"👤 **المستخدم:** {u_name}\n"
            f"💰 **رصيد المحفظة:** **`{bal} EGP`** 🟢\n"
            f"📦 **إجمالي الطلبات:** `{len(user_orders_list)} طلب`"
            f"{history_section}\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"👇 **اختر العملية المطلوبة:**"
        )
        markup = InlineKeyboardMarkup(row_width=2).add(
            InlineKeyboardButton("💳 شحن المحفظة / إيداع", callback_data="start_recharge"),
            InlineKeyboardButton("💸 طلب سحب الرصيد", callback_data="start_withdraw"),
            InlineKeyboardButton("📦 سجل طلباتي واشتراكاتي", callback_data="my_orders_cb")
        )
        bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode="Markdown")

    elif is_btn(message, 'orders') or (message.text and message.text.strip().lower() in ['طلباتي', '/orders']):
        show_user_orders(message.chat.id)

# ==========================================
# 8. عرض المنتجات المتاحة فقط وتصنيفاتها
# ==========================================
_SERVICES_CACHE = {"data": [], "last_fetched": 0.0}
SERVICES_CACHE_TTL = 30.0  # 30 ثانية لتوفير استجابة فورية فائقة السرعة للأزرار

def get_available_services(force_refresh=False):
    """جلب وتصفية الخدمات لعرض المتاح فقط في المخزون والمفعل وبسعر صحيح (مع كاش سريع للأزرار)."""
    now = time.time()
    if not force_refresh and _SERVICES_CACHE["data"] and (now - _SERVICES_CACHE["last_fetched"] < SERVICES_CACHE_TTL):
        return _SERVICES_CACHE["data"]

    try:
        res = requests.get(f"{BASE_URL}/products?lang=ar", headers=get_api_headers(), timeout=12).json()
        services = res if isinstance(res, list) else res.get('products', res.get('data', res.get('items', [])))
    except Exception as e:
        print(f"Error fetching products: {e}")
        return _SERVICES_CACHE["data"] or []

    available = []
    seen = set()
    for s in services:
        if s.get('is_active') is False:
            continue
        raw_stock = s.get('stock') if s.get('stock') is not None else s.get('quantity')
        if raw_stock is not None:
            try:
                if int(raw_stock) <= 0:
                    continue
            except (ValueError, TypeError):
                pass
        s_id = str(s.get('id') or s.get('product_id'))
        price = calculate_service_price(s)
        if price <= 0:
            continue
        if s_id not in seen:
            seen.add(s_id)
            available.append(s)

    _SERVICES_CACHE["data"] = available
    _SERVICES_CACHE["last_fetched"] = now
    return available

def categorize_service(p):
    cat = (p.get('category') or '').lower()
    name = (p.get('name') or '').lower()
    combined = f"{cat} {name}"
    if any(k in combined for k in ['vpn', 'surfshark', 'express']):
        return 'vpn', '🛡️ خدمات VPN وحماية'
    if any(k in combined for k in ['ms365', 'outlook', 'mail', 'notion', 'autodesk', 'telegram']):
        return 'prod', '💼 الإنتاجية والأوفيس'
    if any(k in combined for k in ['chatgpt', 'claude', 'eleven', 'heygen', 'gpt', 'ai', 'openai']):
        return 'ai', '🤖 الذكاء الاصطناعي'
    if any(k in combined for k in ['capcut', 'figma', 'adobe', 'canva', 'تصميم']):
        return 'design', '🎨 التصميم والمونتاج'
    if any(k in combined for k in ['coursera', 'udemy', 'edx', 'تعليم', 'كورس']):
        return 'edu', '🎓 الكورسات والتعليم'
    if any(k in combined for k in ['prime', 'video', 'youtube', 'netflix', 'شاهد']):
        return 'stream', '📺 الترفيه والمشاهدة'
    return 'other', '🌐 خدمات أخرى متنوعة'

def show_services_categories(chat_id, message_id=None):
    services = get_available_services()
    if not services:
        msg = "⚠️ لا توجد خدمات متوفرة في المخزون حالياً، يرجى التحقق لاحقاً."
        if message_id:
            try: bot.edit_message_text(msg, chat_id, message_id)
            except: bot.send_message(chat_id, msg)
        else:
            bot.send_message(chat_id, msg)
        return

    cat_counts = {}
    cat_names = {}
    for s in services:
        ckey, clabel = categorize_service(s)
        cat_counts[ckey] = cat_counts.get(ckey, 0) + 1
        cat_names[ckey] = clabel

    markup = InlineKeyboardMarkup(row_width=1)
    for ckey, clabel in cat_names.items():
        count = cat_counts[ckey]
        markup.add(InlineKeyboardButton(f"{clabel} ({count})", callback_data=f"cat_{ckey}"))

    markup.add(InlineKeyboardButton(f"🌟 عرض جميع الخدمات المتاحة ({len(services)})", callback_data="srv_page_0"))

    text = (
        f"🛍️ **متجر الاشتراكات والخدمات الرقمية:**\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"💎 جميع الخدمات المعروضة **متوفرة بالمخزون وجاهزة للتسليم والسحب الفوري**.\n"
        f"👇 **اختر القسم المطلوب لتصفح الاشتراكات:**"
    )
    if message_id:
        try:
            bot.edit_message_text(text, chat_id, message_id, reply_markup=markup, parse_mode="Markdown")
            return
        except: pass
    bot.send_message(chat_id, text, reply_markup=markup, parse_mode="Markdown")

@bot.message_handler(func=lambda msg: is_btn(msg, 'services') or (msg.text and msg.text.strip().lower() in ['المنتجات', 'الخدمات', 'خدمات', '/services', '/products', '🛍️ الخدمات', '🛍️ المنتجات', '🛍️ المنتجات المتاحة']))
def list_categories(message):
    show_services_categories(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data == 'view_services')
def view_services_callback(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    show_services_categories(call.message.chat.id, call.message.message_id)

@bot.callback_query_handler(func=lambda call: call.data.startswith('cat_'))
def show_category_services(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    ckey = call.data.split('_')[1]
    services = get_available_services()
    filtered = [s for s in services if categorize_service(s)[0] == ckey]

    if not filtered:
        try: bot.answer_callback_query(call.id, "⚠️ لا توجد خدمات في هذا القسم حالياً.", show_alert=True)
        except: pass
        show_services_categories(call.message.chat.id, call.message.message_id)
        return

    _, clabel = categorize_service(filtered[0])
    markup = InlineKeyboardMarkup(row_width=1)
    for s in filtered:
        s_id = str(s.get('id') or s.get('product_id'))
        s_name = s.get('name') or s.get('title') or 'خدمة'
        s_price = calculate_service_price(s)
        raw_stock = s.get('stock') if s.get('stock') is not None else s.get('quantity')
        stock = raw_stock if raw_stock is not None else '∞'
        icon = get_service_icon(s_name)
        offer_tag = " 🔥 [عرض]" if s_id in ACTIVE_OFFERS else ""
        btn_text = f"{icon} {s_name}{offer_tag} | {s_price} EGP | 🟢 {stock}"
        markup.add(InlineKeyboardButton(btn_text, callback_data=f"srv_{s_id}"))

    markup.add(InlineKeyboardButton("🔙 العودة للأقسام", callback_data="view_services"))

    text = (
        f"📁 **{clabel}**\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"👇 اختر الخدمة لمعاينة التفاصيل والسحب الفوري:"
    )
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="Markdown")
    except:
        bot.send_message(call.message.chat.id, text, reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data.startswith('srv_page_'))
def show_all_services_paginated(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    page = int(call.data.split('_')[2])
    services = get_available_services()
    if not services:
        show_services_categories(call.message.chat.id, call.message.message_id)
        return

    PAGE_SIZE = 6
    total_pages = (len(services) + PAGE_SIZE - 1) // PAGE_SIZE
    page = max(0, min(page, total_pages - 1))
    page_items = services[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]

    markup = InlineKeyboardMarkup(row_width=1)
    for s in page_items:
        s_id = str(s.get('id') or s.get('product_id'))
        s_name = s.get('name') or s.get('title') or 'خدمة'
        s_price = calculate_service_price(s)
        raw_stock = s.get('stock') if s.get('stock') is not None else s.get('quantity')
        stock = raw_stock if raw_stock is not None else '∞'
        icon = get_service_icon(s_name)
        offer_tag = " 🔥 [عرض]" if s_id in ACTIVE_OFFERS else ""
        btn_text = f"{icon} {s_name}{offer_tag} | {s_price} EGP | 🟢 {stock}"
        markup.add(InlineKeyboardButton(btn_text, callback_data=f"srv_{s_id}"))

    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton("⬅️ السابق", callback_data=f"srv_page_{page - 1}"))
    nav_buttons.append(InlineKeyboardButton(f"📄 {page + 1}/{total_pages}", callback_data="noop"))
    if page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton("التالي ➡️", callback_data=f"srv_page_{page + 1}"))
    markup.row(*nav_buttons)

    markup.add(InlineKeyboardButton("📁 تصفح حسب الأقسام", callback_data="view_services"))

    text = (
        f"🛍️ **جميع الخدمات المتاحة حالياً ({len(services)} خدمة):**\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"📄 الصفحة ({page + 1} من {total_pages}) • اضغط على أي خدمة للشراء:"
    )
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="Markdown")
    except:
        bot.send_message(call.message.chat.id, text, reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data == 'noop')
def handle_noop(call):
    try: bot.answer_callback_query(call.id)
    except: pass

@bot.callback_query_handler(func=lambda call: call.data.startswith('srv_'))
def show_details(call):
    try: bot.answer_callback_query(call.id)
    except: pass
    service_id = call.data.split('_')[1]
    services = get_available_services()
    selected = next((s for s in services if str(s.get('id') or s.get('product_id')) == str(service_id)), None)

    if not selected:
        try: bot.answer_callback_query(call.id, "⚠️ هذه الخدمة غير متوفرة حالياً.", show_alert=True)
        except: pass
        show_services_categories(call.message.chat.id, call.message.message_id)
        return

    s_name = selected.get('name') or selected.get('title') or 'خدمة'
    s_price = calculate_service_price(selected)
    s_desc = selected.get('description') or selected.get('desc') or 'لا يوجد وصف متاح.'
    s_desc_clean = s_desc.replace('<blockquote>', '').replace('</blockquote>', '').strip()
    icon = get_service_icon(s_name)
    raw_stock = selected.get('stock') if selected.get('stock') is not None else selected.get('quantity')
    stock_text = f"🟢 متوفر تسليم فوري ({raw_stock} قطعة)" if raw_stock is not None else "🟢 متوفر تسليم فوري"
    _, cat_label = categorize_service(selected)

    offer_badge = "🔥 **[هذه الخدمة عليها عرض خاص لفترة محدودة!]**\n\n" if str(service_id) in ACTIVE_OFFERS else ""
    text = (
        f"✨━━━━━━━━━━━━━━━━━━✨\n"
        f"{icon} **{s_name}**\n"
        f"✨━━━━━━━━━━━━━━━━━━✨\n\n"
        f"{offer_badge}"
        f"📋 **القسم:** {cat_label}\n"
        f"📦 **حالة المخزون:** `{stock_text}`\n"
        f"💎 **سعر الاشتراك:** **`{s_price} EGP`**\n\n"
        f"📝 **الوصف والتفاصيل:**\n{s_desc_clean}\n\n"
        f"✨━━━━━━━━━━━━━━━━━━✨\n"
        f"⚡ **التسليم وسحب الخدمة يتم تلقائياً وفوراً بمجرد الضغط على الشراء.**"
    )

    markup = InlineKeyboardMarkup(row_width=1).add(
        InlineKeyboardButton(f"⚡ شراء وسحب فوري — {s_price} EGP", callback_data=f"buy_{service_id}_{s_price}"),
        InlineKeyboardButton("🔙 رجوع لقائمة الخدمات", callback_data="view_services")
    )

    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="Markdown")
    except:
        bot.send_message(call.message.chat.id, text, reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data == 'out_of_stock')
def handle_out_of_stock(call):
    try: bot.answer_callback_query(call.id, "⚠️ عذراً، الكمية نفذت.", show_alert=True)
    except: pass

@bot.callback_query_handler(func=lambda call: call.data.startswith('buy_'))
def process_purchase(call):
    try: bot.answer_callback_query(call.id)
    except: pass

    parts = call.data.split('_')
    if len(parts) < 3: return
    service_id, price_str = parts[1], parts[2]
    try: price_egp = float(price_str)
    except: return
    user_id = call.message.chat.id

    current_time = time.time()
    if user_id in recent_user_purchases and current_time - recent_user_purchases[user_id] < 3:
        try: bot.answer_callback_query(call.id, "⚠️ جاري معالجة طلبك بالفعل...", show_alert=True)
        except: pass
        return
    recent_user_purchases[user_id] = current_time

    user = get_user(user_id, call.from_user.username)

    # 1. التحقق من الرصيد والخصم الذري
    if not try_deduct(user_id, price_egp):
        cur_bal = user.get('balance', 0.0)
        needed = round(price_egp - cur_bal, 2)
        insufficient_msg = (
            f"⚠️ **رصيدك الحالي غير كافٍ لشراء وسحب هذه الخدمة!**\n\n"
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

    # 2. إرسال إشعار فوري بأن الطلب جاري
    bot.send_message(user_id, "⏳ **جاري الاتصال بالمزود وسحب الخدمة فوراً...**", parse_mode="Markdown")

    unique_request_id = f"ord-{user_id}-{service_id}-{uuid.uuid4().hex[:12]}"
    payload = {"product_id": int(service_id), "quantity": 1, "request_id": unique_request_id}

    try:
        response = requests.post(
            f"{BASE_URL}/orders",
            headers=get_api_headers(),
            json=payload,
            timeout=25
        )
        api_data = response.json() if response.content else {}
        if not isinstance(api_data, dict): api_data = {}
    except Exception as e:
        update_balance(user_id, price_egp)
        print(f"Order error: {e}")
        bot.send_message(user_id, "⚠️ تعذر الاتصال بنظام المزود. تم إرجاع المبلغ كاملاً إلى محفظتك. يرجى المحاولة لاحقاً.")
        try: bot.send_message(int(ADMIN_ID), f"⚠️ خطأ اتصال أثناء تنفيذ طلب للمستخدم {user_id} لخدمة {service_id}: {e}")
        except: pass
        return

    if response.status_code in [200, 201] and api_data.get('status') != 'failed':
        activation_link = generate_active_service_link(service_id)

        delivery = api_data.get('delivery')
        delivery_text = ""
        if isinstance(delivery, list) and delivery:
            lines = []
            for item in delivery:
                if isinstance(item, dict):
                    lines.append(" • " + " | ".join(f"{k}: `{v}`" for k, v in item.items()))
                else:
                    lines.append(f"• `{item}`")
            delivery_text = "\n\n🔑 **بيانات التفعيل المسحوبة:**\n" + "\n".join(lines)
        elif isinstance(delivery, str) and delivery.strip():
            delivery_text = f"\n\n🔑 **بيانات التفعيل:**\n`{delivery.strip()}`"

        order_item = {
            "order_id": unique_request_id,
            "service_id": service_id,
            "price": price_egp,
            "link": activation_link,
            "delivery": delivery,
            "date": time.strftime("%Y-%m-%d %H:%M")
        }
        with DB_LOCK:
            uid_str = str(user_id)
            if uid_str not in USER_ORDERS: USER_ORDERS[uid_str] = []
            USER_ORDERS[uid_str].append(order_item)
            save_json_file(ORDERS_FILE, USER_ORDERS)

        user_info = get_user(user_id)
        success_text = (
            f"🎉 **تم الطلب بنجاح وسحب الخدمة فوراً!**\n\n"
            f"💰 المبلغ المخصوم: **{price_egp} EGP**\n"
            f"💼 رصيدك المتبقي: `{user_info.get('balance', 0.0)} EGP`"
            f"{delivery_text}\n\n"
            f"🔗 **صفحة التفعيل المباشرة:**\n`{activation_link}`"
        )
        markup = InlineKeyboardMarkup(row_width=1).add(
            InlineKeyboardButton("🚀 فتح صفحة التفعيل", url=activation_link),
            InlineKeyboardButton("🛍️ تصفح المزيد من الخدمات", callback_data="view_services")
        )
        bot.send_message(user_id, success_text, reply_markup=markup, parse_mode="Markdown")

        try:
            bot.send_message(
                int(ADMIN_ID),
                f"✅ **عملية شراء وسحب ناجحة!**\n\n"
                f"👤 المستخدم: @{call.from_user.username or 'بدون'} (`{user_id}`)\n"
                f"📦 الخدمة: `{service_id}`\n"
                f"💰 السعر: **{price_egp} EGP**\n"
                f"🆔 رقم الطلب: `{unique_request_id}`"
            )
        except: pass
    else:
        update_balance(user_id, price_egp)
        user_info = get_user(user_id)
        err_msg = api_data.get('error', {}).get('message', '') if isinstance(api_data.get('error'), dict) else api_data.get('message', '')

        if response.status_code == 402 or 'insufficient' in err_msg.lower():
            bot.send_message(
                user_id,
                f"⚠️ **نعتذر منك، الخدمة قيد التحديث لدى المزود حالياً.**\n"
                f"💰 تم إرجاع المبلغ بالكامل (**{price_egp} EGP**) إلى محفظتك.\n"
                f"💼 رصيدك الحالي: `{user_info.get('balance', 0.0)} EGP`",
                reply_markup=main_menu(user_id),
                parse_mode="Markdown"
            )
            try:
                bot.send_message(
                    int(ADMIN_ID),
                    f"🚨 **تنبيه هام للأدمن:**\n"
                    f"حاول المستخدم `{user_id}` سحب خدمة `{service_id}` ولكن **رصيد محفظتك الأساسية لدى المزود غير كافٍ**!\n"
                    f"👉 يرجى شحن محفظتك لدى MGStore لتنفيذ الطلبات تلقائياً.\n"
                    f"💡 تم إرجاع المبلغ تلقائياً لرصيد المستخدم."
                )
            except: pass
        else:
            bot.send_message(
                user_id,
                f"⚠️ تعذر إتمام الطلب: `{err_msg or 'خطأ في معالجة الخدمة'}`\n"
                f"💰 تم إرجاع المبلغ بالكامل (**{price_egp} EGP**) إلى رصيدك.\n"
                f"💼 رصيدك الحالي: `{user_info.get('balance', 0.0)} EGP`",
                reply_markup=main_menu(user_id),
                parse_mode="Markdown"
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

def polling_loop():
    delay = 5
    while True:
        try:
            bot.infinity_polling(none_stop=True, interval=0, timeout=20)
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

def start_polling_once():
    global _poll_started
    if _poll_started: return

    # قفل يمنع تشغيل أكثر من نسخة للبوت على نفس الجهاز لتفادي 409 Conflict وتوقف الأزرار
    if not acquire_single_instance_lock():
        print("⚠️ [تنبيه] هناك نسخة أخرى من البوت تعمل بالفعل على جهازك!")
        print("💡 تم إيقاف النسخة المكررة تلقائياً لضمان استجابة أزرار تليجرام دون تضارب.")
        return

    _poll_started = True
    try:
        bot.delete_webhook(drop_pending_updates=True)
    except Exception as e:
        try: bot.remove_webhook()
        except Exception: pass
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
    # تشغيل محلي فقط. للإنتاج استخدم gunicorn/waitress كما بالأعلى.
    port = int(os.environ.get("PORT", 5000))
    try:
        from waitress import serve
        serve(app, host='0.0.0.0', port=port)
    except ImportError:
        app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)
