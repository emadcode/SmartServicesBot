"""Bounded coarse location records + Egypt governorates resolver.
No IPs, account IDs or contact fields stored in visit telemetry.
"""
from collections import OrderedDict
import json
import math
import os
from pathlib import Path
import re
import secrets
from threading import RLock
import time
from urllib.parse import unquote

LOCK = RLock()
recent = OrderedDict()

EGYPT_GOVERNORATES = (
    ("CAI", "القاهرة", "Cairo", 30.0444, 31.2357, ("cairo", "القاهره", "قاهره", "nasr city", "مدينه نصر", "maadi", "المعادي", "heliopolis", "مصر الجديده", "new cairo", "التجمع", "helwan", "حلوان", "shoubra", "شبرا", "zamalek", "الزمالك", "mokattam", "المقطم", "shorouk", "الشروق", "madinaty", "مدينتي", "badr", "بدر")),
    ("GIZ", "الجيزة", "Giza", 30.0131, 31.2089, ("giza", "الجيزه", "جيزه", "6th of october", "october", "اكتوبر", "السادس من اكتوبر", "sheikh zayed", "الشيخ زايد", "dokki", "الدقي", "mohandessin", "المهندسين", "haram", "الهرم", "faisal", "فيصل", "imbaba", "امبابه", "agouza", "العجوزه")),
    ("ALX", "الإسكندرية", "Alexandria", 31.2001, 29.9187, ("alexandria", "alex", "الاسكندريه", "اسكندريه", "smouha", "سموحه", "borg el arab", "برج العرب", "agami", "العجمي", "sidi gaber", "سيدي جابر")),
    ("QAL", "القليوبية", "Qalyubia", 30.4660, 31.1848, ("qalyubia", "القليوبيه", "قليوبيه", "banha", "بنها", "obour", "العبور", "shubra el kheima", "شبرا الخيمه", "qalyub", "قليوب", "khanka", "الخانكه")),
    ("SHR", "الشرقية", "Sharqia", 30.5877, 31.5020, ("sharqia", "ash sharqiyah", "الشرقيه", "شرقيه", "zagazig", "الزقازيق", "10th of ramadan", "العاشر من رمضان", "belbeis", "بلبيس", "faqous", "فاقوس")),
    ("DKH", "الدقهلية", "Dakahlia", 31.0409, 31.3785, ("dakahlia", "ad daqahliyah", "الدقهليه", "دقهليه", "mansoura", "المنصوره", "منصوره", "talkha", "طلخا", "mit ghamr", "ميت غمر", "sinbillawin", "السنبلاوين")),
    ("BHR", "البحيرة", "Beheira", 31.0379, 30.4726, ("beheira", "al buhayrah", "البحيره", "بحيره", "damanhur", "دمنهور", "kafr el dawwar", "كفر الدوار", "rashid", "رشيد", "etay el barud", "ايتاي البارود")),
    ("GHR", "الغربية", "Gharbia", 30.7865, 31.0004, ("gharbia", "al gharbiyah", "الغربيه", "غربيه", "tanta", "طنطا", "mahalla", "el mahalla", "المحله", "المحله الكبري", "kafr el zayat", "كفر الزيات", "zefta", "زفتي")),
    ("MNF", "المنوفية", "Monufia", 30.5503, 31.0106, ("monufia", "menoufia", "المنوفيه", "منوفيه", "shibin el kom", "شبين الكوم", "sadat", "السادات", "menouf", "منوف", "ashmoun", "اشمون", "quesna", "قويسنا")),
    ("KFS", "كفر الشيخ", "Kafr El Sheikh", 31.1107, 30.9388, ("kafr el sheikh", "kafr al shaykh", "كفر الشيخ", "desouk", "دسوق", "baltim", "بلطيم", "fuwah", "فوه")),
    ("DMT", "دمياط", "Damietta", 31.4175, 31.8144, ("damietta", "dumyat", "دمياط", "new damietta", "دمياط الجديده", "ras el bar", "راس البر")),
    ("PTS", "بورسعيد", "Port Said", 31.2653, 32.3019, ("port said", "portsaid", "بورسعيد", "بور سعيد", "port fouad", "بورفؤاد")),
    ("ISM", "الإسماعيلية", "Ismailia", 30.5965, 32.2715, ("ismailia", "الاسماعيليه", "اسماعيليه", "fayed", "فايد", "qantara", "القنطره")),
    ("SUZ", "السويس", "Suez", 29.9668, 32.5498, ("suez", "السويس", "سويس", "ain sokhna", "العين السخنه")),
    ("FYM", "الفيوم", "Faiyum", 29.3084, 30.8428, ("faiyum", "fayoum", "الفيوم", "فيوم", "sinnuris", "سنورس", "itsa", "اطسا")),
    ("BNS", "بني سويف", "Beni Suef", 29.0661, 31.0994, ("beni suef", "bani suwayf", "بني سويف", "new beni suef", "الواسطي")),
    ("MNY", "المنيا", "Minya", 28.0871, 30.7618, ("minya", "al minya", "المنيا", "منيا", "mallawi", "ملوي", "samalut", "سمالوط", "beni mazar", "بني مزار")),
    ("ASY", "أسيوط", "Asyut", 27.1809, 31.1837, ("asyut", "assiut", "اسيوط", "abnoub", "ابنوب", "manfalut", "منفلوط", "dairut", "ديروط")),
    ("SHG", "سوهاج", "Sohag", 26.5569, 31.6948, ("sohag", "suhaj", "سوهاج", "girga", "جرجا", "akhmim", "اخميم", "tahta", "طهطا")),
    ("QNA", "قنا", "Qena", 26.1551, 32.7160, ("qena", "qina", "قنا", "nag hammadi", "نجع حمادي", "qous", "قوص")),
    ("LXR", "الأقصر", "Luxor", 25.6872, 32.6396, ("luxor", "الاقصر", "اقصر", "esna", "اسنا", "armant", "ارمنت")),
    ("ASW", "أسوان", "Aswan", 24.0889, 32.8998, ("aswan", "اسوان", "kom ombo", "كوم امبو", "edfu", "ادفو")),
    ("RDS", "البحر الأحمر", "Red Sea", 27.2579, 33.8116, ("red sea", "البحر الاحمر", "hurghada", "الغردقه", "safaga", "سفاجا", "el gouna", "الجونه", "marsa alam", "مرسي علم", "quseir", "القصير")),
    ("MTR", "مطروح", "Matrouh", 31.3543, 27.2373, ("matrouh", "matruh", "مطروح", "marsa matruh", "مرسي مطروح", "alamein", "el alamein", "العلمين", "siwa", "سيوه")),
    ("NSN", "شمال سيناء", "North Sinai", 31.1316, 33.7984, ("north sinai", "شمال سيناء", "arish", "el arish", "العريش", "sheikh zuweid", "الشيخ زويد", "rafah", "رفح")),
    ("SSN", "جنوب سيناء", "South Sinai", 28.2364, 33.6254, ("south sinai", "جنوب سيناء", "sharm el sheikh", "sharm", "شرم الشيخ", "dahab", "دهب", "nuweiba", "نويبع", "el tor", "الطور", "taba", "طابا")),
    ("NVL", "الوادي الجديد", "New Valley", 25.4390, 30.5586, ("new valley", "الوادي الجديد", "kharga", "الخارجه", "dakhla", "الداخله", "farafra", "الفرافره")),
)

_NORM_RE = re.compile(r'[\u064B-\u065F\u0670]+')


def _norm(val):
    s = str(val or '').strip().lower()
    if not s:
        return ''
    s = _NORM_RE.sub('', s)
    s = (s.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
          .replace('ة', 'ه').replace('ى', 'ي'))
    s = s.replace('محافظه ', '').replace('governorate', '').strip()
    return re.sub(r'\s+', ' ', s)


def _gov_obj(row):
    code, ar, en, lat, lng, _aliases = row
    return {'code': code, 'ar': ar, 'en': en, 'lat': lat, 'lng': lng}


def resolve_governorate(geo_dict=None, text=None):
    """Resolve an Egyptian governorate from city/text aliases or EG coordinates."""
    g = geo_dict if isinstance(geo_dict, dict) else {}
    country = str(g.get('country') or '').strip().upper()
    haystacks = [_norm(g.get('city')), _norm(text)]
    for h in haystacks:
        if not h:
            continue
        for row in EGYPT_GOVERNORATES:
            _code, ar, en, _lat, _lng, aliases = row
            if _norm(ar) == h or _norm(en) == h:
                return _gov_obj(row)
            for al in aliases:
                nal = _norm(al)
                if nal and (nal == h or (len(nal) >= 4 and nal in h)):
                    return _gov_obj(row)

    lat, lng = g.get('lat'), g.get('lng')
    try:
        flat, flng = float(lat), float(lng)
        has_coords = math.isfinite(flat) and math.isfinite(flng)
    except (TypeError, ValueError):
        flat = flng = 0.0
        has_coords = False

    if has_coords and (country == 'EG' or (21.5 <= flat <= 32.0 and 24.5 <= flng <= 37.0)):
        if country and country != 'EG':
            return None
        best = min(
            EGYPT_GOVERNORATES,
            key=lambda row: (row[3] - flat) ** 2 + ((row[4] - flng) * math.cos(math.radians(flat))) ** 2,
        )
        return _gov_obj(best)
    return None


def governorates_summary(orders=None, visits=None):
    """Aggregate real completed orders and visits by Egyptian governorate."""
    buckets = {}

    def _ensure(gov):
        code = gov['code']
        if code not in buckets:
            buckets[code] = {
                'code': code,
                'ar': gov['ar'],
                'en': gov['en'],
                'lat': gov['lat'],
                'lng': gov['lng'],
                'orders': 0,
                'revenue': 0.0,
                'visits': 0,
                'last_order_at': '',
                'last_service': '',
                'sources': {},
            }
        return buckets[code]

    for o in (orders or []):
        if not isinstance(o, dict):
            continue
        gov = resolve_governorate(o.get('geo'), o.get('location_text'))
        if not gov:
            continue
        b = _ensure(gov)
        b['orders'] += 1
        try:
            amt = float(o.get('total') if o.get('total') is not None else (o.get('amount') if o.get('amount') is not None else o.get('price', 0)))
        except (TypeError, ValueError):
            amt = 0.0
        b['revenue'] = round(b['revenue'] + max(0.0, amt), 2)
        dt = str(o.get('date') or '')
        if dt >= b['last_order_at']:
            b['last_order_at'] = dt
            svc = str(o.get('items_summary') or o.get('service') or o.get('service_name') or '').strip()
            if svc:
                b['last_service'] = svc[:80]
        src = str(o.get('source') or 'website').strip().lower()
        b['sources'][src] = b['sources'].get(src, 0) + 1

    for v in (visits or []):
        if not isinstance(v, dict):
            continue
        gov = resolve_governorate(v)
        if not gov:
            continue
        b = _ensure(gov)
        b['visits'] += 1

    out = list(buckets.values())
    out.sort(key=lambda x: (-x['orders'], -x['visits'], x['ar']))
    return out


_GOV_BY_CODE = {row[0]: row for row in EGYPT_GOVERNORATES}


def _match_text_governorate(text):
    raw = str(text or '').strip()
    if not raw:
        return None
    upper = raw.upper()
    if upper in _GOV_BY_CODE:
        return _gov_obj(_GOV_BY_CODE[upper])
    h = _norm(raw)
    if not h:
        return None
    for row in EGYPT_GOVERNORATES:
        _code, ar, en, _lat, _lng, aliases = row
        if _norm(ar) == h or _norm(en) == h:
            return _gov_obj(row)
        for al in aliases:
            nal = _norm(al)
            if nal and (nal == h or (len(nal) >= 4 and nal in h)):
                return _gov_obj(row)
    return None


def resolve_confirmed_governorate(order_or_value):
    """Resolve an Egyptian governorate STRICTLY from confirmed order address/governorate fields.

    Never guesses purchase location from IP telemetry (geo.lat, geo.lng, CF-IPCity).
    Returns None when no confirmed governorate is present.
    """
    if isinstance(order_or_value, str):
        return _match_text_governorate(order_or_value)
    if not isinstance(order_or_value, dict):
        return None
    for field in ('governorate_code', 'governorate', 'shipping_governorate', 'shipping_address', 'address'):
        val = order_or_value.get(field)
        if not val:
            continue
        matched = _match_text_governorate(val)
        if matched:
            return matched
    return None


def _norm_order_source(src):
    s = str(src or '').strip().lower()
    if s in ('website', 'web', 'store', 'storefront'):
        return 'website'
    if s in ('telegram_bot', 'bot', 'tg', 'telegram'):
        return 'telegram_bot'
    if s in ('reseller_api', 'reseller', 'api'):
        return 'reseller_api'
    if s in ('external_manual', 'manual', 'offbot', 'off_bot'):
        return 'external_manual'
    return 'unknown'


def _norm_status_bucket(status):
    s = str(status or '').strip().lower()
    if s in ('completed', 'delivered', 'paid'):
        return 'completed'
    if s in ('cancelled', 'canceled', 'refunded', 'failed'):
        return 'cancelled'
    return 'pending'


def _order_amount(o):
    for key in ('total', 'total_amount', 'amount', 'price'):
        v = o.get(key)
        if v is not None and v != '':
            try:
                return max(0.0, float(v))
            except (TypeError, ValueError):
                return 0.0
    return 0.0


def governorate_analytics(orders=None, *, date_from=None, date_to=None, product=None, status=None, source=None):
    """Aggregate orders across all 27 Egyptian governorates using confirmed addresses only.

    Orders lacking a confirmed governorate are reported separately under `unknown`
    (never guessed from IP headers).
    """
    df = str(date_from or '').strip()[:10]
    dt_to = str(date_to or '').strip()[:10]
    prod_q = str(product or '').strip().lower()
    status_q = str(status or '').strip().lower()
    source_q = _norm_order_source(source) if str(source or '').strip() else ''

    all_products = set()
    buckets = {}
    for code, ar, en, lat, lng, _aliases in EGYPT_GOVERNORATES:
        buckets[code] = {
            'code': code,
            'ar': ar,
            'en': en,
            'lat': lat,
            'lng': lng,
            'orders': 0,
            'completed_orders': 0,
            'pending_orders': 0,
            'cancelled_orders': 0,
            'revenue': 0.0,
            '_rev_orders': 0,
            '_customers': set(),
            '_products': {},
            'aov': 0.0,
            'sales_pct': 0.0,
            'sources': {'website': 0, 'telegram_bot': 0, 'reseller_api': 0, 'external_manual': 0, 'unknown': 0},
            'top_products': [],
            'last_order_at': '',
        }

    unknown = {
        'orders': 0,
        'completed_orders': 0,
        'pending_orders': 0,
        'cancelled_orders': 0,
        'revenue': 0.0,
        '_rev_orders': 0,
        '_customers': set(),
        'aov': 0.0,
        'sales_pct': 0.0,
        'sources': {'website': 0, 'telegram_bot': 0, 'reseller_api': 0, 'external_manual': 0, 'unknown': 0},
    }

    seen_oids = set()
    total_customers = set()
    total_orders = total_completed = total_pending = total_cancelled = 0
    total_revenue = 0.0
    total_rev_orders = 0
    located_orders = 0
    src_totals = {'website': 0, 'telegram_bot': 0, 'reseller_api': 0, 'external_manual': 0, 'unknown': 0}

    for o in (orders or []):
        if not isinstance(o, dict):
            continue
        oid = str(o.get('order_id') or '').strip()
        if oid:
            if oid in seen_oids:
                continue
            seen_oids.add(oid)

        item_name = str(o.get('items_summary') or o.get('service_name') or o.get('service') or '').strip()
        if item_name:
            all_products.add(item_name[:80])

        o_date_full = str(o.get('date') or '').strip()
        o_day = o_date_full[:10]
        if df and (not o_day or o_day < df):
            continue
        if dt_to and (not o_day or o_day > dt_to):
            continue
        if prod_q and prod_q not in item_name.lower():
            continue

        o_status_raw = str(o.get('status') or '').strip().lower()
        o_bucket = _norm_status_bucket(o_status_raw)
        if status_q and status_q not in ('all', ''):
            if status_q in ('completed', 'pending', 'cancelled'):
                if o_bucket != status_q:
                    continue
            elif o_status_raw != status_q:
                continue

        o_src = _norm_order_source(o.get('source') or o.get('order_source'))
        if source_q and source_q != 'unknown' and o_src != source_q:
            continue
        if source_q == 'unknown' and str(source or '').strip().lower() == 'unknown' and o_src != 'unknown':
            continue

        amt = _order_amount(o)
        is_rev = o_bucket != 'cancelled'
        cust_key = str(o.get('user_id') or o.get('telegram_id') or o.get('customer_contact') or o.get('sender_phone') or '').strip()
        if cust_key.lower() in ('guest', ''):
            cust_key = f'ord:{oid}' if oid else ''

        total_orders += 1
        src_totals[o_src] = src_totals.get(o_src, 0) + 1
        if o_bucket == 'completed':
            total_completed += 1
        elif o_bucket == 'cancelled':
            total_cancelled += 1
        else:
            total_pending += 1
        if is_rev:
            total_revenue += amt
            total_rev_orders += 1
        if cust_key:
            total_customers.add(cust_key)

        gov = resolve_confirmed_governorate(o)
        if gov and gov['code'] in buckets:
            located_orders += 1
            b = buckets[gov['code']]
            b['orders'] += 1
            b['sources'][o_src] = b['sources'].get(o_src, 0) + 1
            if o_bucket == 'completed':
                b['completed_orders'] += 1
            elif o_bucket == 'cancelled':
                b['cancelled_orders'] += 1
            else:
                b['pending_orders'] += 1
            if is_rev:
                b['revenue'] = round(b['revenue'] + amt, 2)
                b['_rev_orders'] += 1
            if cust_key:
                b['_customers'].add(cust_key)
            if o_date_full >= b['last_order_at']:
                b['last_order_at'] = o_date_full
            if item_name:
                p_key = item_name[:64]
                p_rec = b['_products'].get(p_key) or {'name': p_key, 'count': 0, 'revenue': 0.0}
                p_rec['count'] += 1
                if is_rev:
                    p_rec['revenue'] = round(p_rec['revenue'] + amt, 2)
                b['_products'][p_key] = p_rec
        else:
            unknown['orders'] += 1
            unknown['sources'][o_src] = unknown['sources'].get(o_src, 0) + 1
            if o_bucket == 'completed':
                unknown['completed_orders'] += 1
            elif o_bucket == 'cancelled':
                unknown['cancelled_orders'] += 1
            else:
                unknown['pending_orders'] += 1
            if is_rev:
                unknown['revenue'] = round(unknown['revenue'] + amt, 2)
                unknown['_rev_orders'] += 1
            if cust_key:
                unknown['_customers'].add(cust_key)

    total_revenue = round(total_revenue, 2)
    denom_val = total_revenue if total_revenue > 0 else float(total_orders)

    gov_out = []
    for b in buckets.values():
        b['customers'] = len(b.pop('_customers'))
        rev_o = b.pop('_rev_orders')
        b['aov'] = round(b['revenue'] / rev_o, 2) if rev_o > 0 else 0.0
        num_val = b['revenue'] if total_revenue > 0 else float(b['orders'])
        b['sales_pct'] = round((num_val / denom_val) * 100, 1) if denom_val > 0 else 0.0
        prods = sorted(b.pop('_products').values(), key=lambda x: (-x['revenue'], -x['count']))
        b['top_products'] = prods[:3]
        gov_out.append(b)
    gov_out.sort(key=lambda x: (-x['revenue'], -x['orders'], x['ar']))

    unknown['customers'] = len(unknown.pop('_customers'))
    u_rev_o = unknown.pop('_rev_orders')
    unknown['aov'] = round(unknown['revenue'] / u_rev_o, 2) if u_rev_o > 0 else 0.0
    u_num = unknown['revenue'] if total_revenue > 0 else float(unknown['orders'])
    unknown['sales_pct'] = round((u_num / denom_val) * 100, 1) if denom_val > 0 else 0.0

    return {
        'governorates': gov_out,
        'unknown': unknown,
        'totals': {
            'orders': total_orders,
            'completed_orders': total_completed,
            'pending_orders': total_pending,
            'cancelled_orders': total_cancelled,
            'revenue': total_revenue,
            'customers': len(total_customers),
            'aov': round(total_revenue / total_rev_orders, 2) if total_rev_orders > 0 else 0.0,
            'located_orders': located_orders,
            'unknown_orders': unknown['orders'],
            'website_orders': src_totals['website'],
            'bot_orders': src_totals['telegram_bot'],
            'reseller_orders': src_totals['reseller_api'],
            'external_manual_orders': src_totals['external_manual'],
        },
        'products': sorted(all_products)[:60],
        'attribution_policy': 'confirmed_order_address_only',
    }


def point(lat, lng):
    try:
        lat, lng = float(lat), float(lng)
        if math.isfinite(lat) and math.isfinite(lng) and abs(lat) <= 90 and abs(lng) <= 180:
            return {'lat': round(lat, 1), 'lng': round(lng, 1)}
    except (TypeError, ValueError):
        pass
    return {}


def capture(headers):
    country = headers.get('X-Store-Country') or headers.get('CF-IPCountry', '')
    if not re.fullmatch('[A-Z]{2}', country) or country in ('XX', 'T1'):
        country = ''
    city = unquote(headers.get('X-Store-City') or headers.get('CF-IPCity', '')).strip()[:64]
    coords = point(headers.get('X-Store-Lat') or headers.get('CF-IPLatitude'),
                   headers.get('X-Store-Lng') or headers.get('CF-IPLongitude'))
    return dict(country=country, city=city, **coords)


def visit(folder, headers):
    geo = capture(headers)
    token = secrets.token_urlsafe(20)
    path = Path(folder) / 'store_visits.json'
    now = int(time.time())
    with LOCK:
        data = json.loads(path.read_text()) if path.exists() else []
        data.append(dict(geo, ts=now))
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps(data[-5000:], separators=(',', ':')))
        temp.replace(path)
        recent[token] = (now, geo)
        while recent and (len(recent) > 5000 or next(iter(recent.values()))[0] < now - 3600):
            recent.popitem(last=False)
    return token


def checkout(headers, token):
    with LOCK:
        ts, geo = recent.get(str(token)[:60], (0, {}))
    return geo if time.time() - ts < 3600 and geo.get('lat') is not None else capture(headers)


def summary(folder):
    path = Path(folder) / 'store_visits.json'
    with LOCK:
        data = json.loads(path.read_text()) if path.exists() else []
    return {'visits': data, 'hub': point(os.getenv('STORE_HUB_LAT'), os.getenv('STORE_HUB_LNG'))}
