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
