"""Bounded coarse location records. No IPs, account IDs or contact fields."""
from collections import OrderedDict
from datetime import datetime, timezone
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


def point(lat, lng):
    try:
        lat, lng = float(lat), float(lng)
        if math.isfinite(lat) and math.isfinite(lng) and abs(lat)<=90 and abs(lng)<=180:
            return {'lat':round(lat,1), 'lng':round(lng,1)}
    except (TypeError, ValueError):
        pass
    return {}


def capture(headers):
    country = headers.get('X-Store-Country') or headers.get('CF-IPCountry','')
    if not re.fullmatch('[A-Z]{2}',country) or country in ('XX','T1'):
        country = ''
    city = unquote(headers.get('X-Store-City') or headers.get('CF-IPCity','')).strip()[:64]
    coords = point(headers.get('X-Store-Lat') or headers.get('CF-IPLatitude'),
                   headers.get('X-Store-Lng') or headers.get('CF-IPLongitude'))
    return dict(country=country,city=city,**coords)


def visit(folder, headers):
    geo = capture(headers)
    token = secrets.token_urlsafe(20)
    path = Path(folder)/'store_visits.json'
    now = int(time.time())
    with LOCK:
        data = json.loads(path.read_text()) if path.exists() else []
        data.append(dict(geo,ts=now))
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps(data[-5000:],separators=(',',':')))
        temp.replace(path)
        recent[token] = (now,geo)
        while recent and (len(recent)>5000 or next(iter(recent.values()))[0]<now-3600):
            recent.popitem(last=False)
    return token


def checkout(headers, token):
    with LOCK:
        ts, geo = recent.get(str(token)[:60],(0,{}))
    return geo if time.time()-ts<3600 and geo.get('lat') is not None else capture(headers)


def summary(folder):
    path=Path(folder)/'store_visits.json'
    with LOCK:
        data=json.loads(path.read_text()) if path.exists() else []
    return {'visits':data,'hub':point(os.getenv('STORE_HUB_LAT'),os.getenv('STORE_HUB_LNG'))}
