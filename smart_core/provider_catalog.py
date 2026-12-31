"""Bounded, authenticated external catalogue retrieval and import approval."""
import hashlib
import hmac
import http.client
import ipaddress
import json
import math
import re
import socket
import ssl
import time
from dataclasses import dataclass
from urllib.parse import urlencode, urlsplit

MAX_BODY = 2 * 1024 * 1024
MAX_IMPORT = 500
PREVIEW_VALID_SECONDS = 15 * 60
# Only provider-returned fields can be imported. Editable selling prices are
# intentionally separate and constrained by the import endpoint.
FIELDS = (
    "ext_id", "name", "name_en", "category", "category_en", "raw_price",
    "currency", "cost_egp", "cost_usd", "stock", "is_active", "description",
    "image_url", "requires_customer_input", "customer_input_format",
    "ext_custom_fields", "its_invation", "is_invitation", "min_quantity",
    "suggested_price_egp", "suggested_price_usd",
)
PROVIDER_FIELDS = ("id", "name", "api_url", "order_url", "api_key", "api_mode",
                   "currency", "markup_percent", "auto_order")


def public_https_address(url, resolver=None, *, allow_query=False):
    """Reject local/private/special targets before dialing; return pinned addresses."""
    try:
        raw = str(url)
        if any(ord(c) < 33 or ord(c) == 127 for c in raw) or len(raw) > 2048:
            raise ValueError
        parsed = urlsplit(raw)
        host = parsed.hostname
        if (parsed.scheme != "https" or not host or parsed.username is not None
                or parsed.password is not None or parsed.fragment or (parsed.query and not allow_query)
                or parsed.port not in (None, 443) or "%" in host
                or chr(92) in parsed.netloc or host.lower().rstrip(".") == "localhost"):
            raise ValueError
        resolver = resolver or socket.getaddrinfo
        addresses = {row[4][0] for row in resolver(host, 443, type=socket.SOCK_STREAM)}
        if not addresses or any(not ipaddress.ip_address(ip).is_global
                                or ipaddress.ip_address(ip).is_multicast
                                or ipaddress.ip_address(ip).is_loopback
                                or ipaddress.ip_address(ip).is_reserved
                                or ipaddress.ip_address(ip).is_link_local
                                for ip in addresses):
            raise ValueError
        return parsed, sorted(addresses)
    except (ValueError, OSError, TypeError):
        raise ValueError("عنوان API يجب أن يكون HTTPS عاماً صالحاً دون بيانات سرية داخل الرابط") from None


@dataclass(frozen=True)
class Response:
    status_code: int
    content: bytes

    def json(self):
        return json.loads(self.content)


def secure_catalog_request(url, *, method="GET", headers=None, params=None,
                           json_body=None, form_body=None, timeout=12, max_body=MAX_BODY, allow_query=False):
    """Direct HTTPS: validated IP pinned to connection, original host used for TLS/SNI.
    Never follow redirects, use proxies, or return internal exception details.
    """
    parsed, addresses = public_https_address(url, allow_query=allow_query)
    max_body = min(int(max_body), 6 * 1024 * 1024)
    if max_body <= 0:
        raise ValueError("Invalid response limit")
    hdr = dict(headers or {})
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    if params:
        path += ("&" if parsed.query else "?") + urlencode(params)
    body = None
    if json_body is not None:
        hdr["Content-Type"] = "application/json"
        body = json.dumps(json_body).encode()
    elif form_body is not None:
        hdr["Content-Type"] = "application/x-www-form-urlencoded"
        body = urlencode(form_body).encode()
    connection = http.client.HTTPSConnection(parsed.hostname, 443, timeout=min(float(timeout), 20),
                                             context=ssl.create_default_context())
    # Override transport dialing, not server_hostname used by HTTPSConnection.
    # A second DNS lookup may no longer return the address vetted above.
    def dial(_host_port, timeout, source_address=None):
        return socket.create_connection((addresses[0], 443), timeout, source_address)
    connection._create_connection = dial
    try:
        connection.request(method, path, body=body, headers=hdr)
        response = connection.getresponse()
        if 300 <= response.status < 400:
            raise ValueError("API redirects are not supported; enter the final HTTPS endpoint")
        raw = response.read(max_body + 1)
        if len(raw) > max_body:
            raise ValueError("API response exceeded the catalogue size limit")
        return Response(response.status, raw)
    except (OSError, http.client.HTTPException):
        raise ValueError("تعذر الاتصال الآمن بعنوان API") from None
    finally:
        connection.close()


def same_origin(old_url, new_url):
    """Retained credentials belong only to their original HTTPS origin."""
    try:
        old, new = urlsplit(old_url), urlsplit(new_url)
        return (old.scheme, old.hostname, old.port or 443) == (new.scheme, new.hostname, new.port or 443) and old.scheme == "https"
    except (TypeError, ValueError):
        return False


def contains_credential(payload, credential):
    if not credential:
        return False
    if isinstance(payload, str):
        return str(credential) in payload
    if isinstance(payload, dict):
        return any(contains_credential(k, credential) or contains_credential(v, credential)
                   for k, v in payload.items())
    if isinstance(payload, (list, tuple)):
        return any(contains_credential(v, credential) for v in payload)
    return False


def finite_number(value, *, maximum=1_000_000_000, minimum=0):
    if isinstance(value, bool):
        raise ValueError("invalid numeric value")
    result = float(value)
    if not math.isfinite(result) or not minimum <= result <= maximum:
        raise ValueError("invalid numeric value")
    return result


def _canonical(value):
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return int(value)
    if isinstance(value, dict):
        return {k: _canonical(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical(v) for v in value]
    return value


def display_text(value, limit=4096):
    # Imported provider data is plain text, never HTML, JavaScript or a URL.
    # Convert delimiter characters to visible typographic equivalents since
    # older catalogue surfaces render names/descriptions in markup templates.
    return str(value or "").translate(str.maketrans({
        "<": "‹", ">": "›", "&": "＆", '"': "”", "'": "’", chr(92): "∖", "`": "ˋ",
    }))[:limit]


def valid_external_id(value):
    return bool(re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}", str(value or "")))


def validate_export(export):
    """Accept an owner's documented catalogue export only, without credentials or URLs."""
    if isinstance(export, dict) and set(export) == {"services"}:
        export = export["services"]
    if not isinstance(export, list) or not 1 <= len(export) <= MAX_IMPORT:
        raise ValueError("ملف JSON يجب أن يحتوي على قائمة خدمات من 1 إلى 500 خدمة")
    allowed = {"id", "name", "price", "currency", "stock", "category", "description"}
    required = {"id", "name", "price", "currency", "stock"}
    ids = set()
    clean = []
    for item in export:
        if (not isinstance(item, dict) or not required <= item.keys() <= allowed
                or not valid_external_id(item.get("id"))
                or str(item["id"]) in ids or not isinstance(item["name"], str)
                or not item["name"].strip() or len(item["name"]) > 160
                or not isinstance(item.get("currency"), str) or item.get("currency") not in {"EGP", "USD"}
                or not isinstance(item["stock"], int) or isinstance(item["stock"], bool)):
            raise ValueError("بيانات الملف غير مطابقة؛ يلزم id وname وprice وcurrency وstock بدون مفاتيح أو روابط")
        if any(k in item and (not isinstance(item[k], str) or len(item[k]) > 4096)
               for k in ("description", "category")):
            raise ValueError("invalid text field")
        finite_number(item["stock"], maximum=1_000_000)
        finite_number(item["price"], minimum=0.01)
        ids.add(str(item["id"]))
        clean.append({k: item[k] for k in allowed if k in item})
    return clean


def _digest(secret, provider, row, expires):
    payload = [
        {k: provider.get(k) for k in PROVIDER_FIELDS},
        {k: row.get(k) for k in FIELDS},
        expires,
    ]
    packed = json.dumps(_canonical(payload), sort_keys=True, ensure_ascii=True,
                        separators=(",", ":"), allow_nan=False).encode()
    return hmac.new(str(secret).encode(), b"provider-catalog-preview-v1:" + packed, hashlib.sha256).hexdigest()


def sign_preview(secret, provider, row, now=None):
    expires = int(time.time() if now is None else now) + PREVIEW_VALID_SECONDS
    return f"{expires}.{_digest(secret, provider, row, expires)}"


def verified_preview_row(secret, provider, row, now=None):
    """Return signed source data and validated seller-only overrides; fail closed."""
    if not isinstance(row, dict) or not provider:
        raise ValueError("invalid source or service")
    try:
        expires_text, supplied = str(row.get("preview_proof", "")).split(".", 1)
        expires = int(expires_text)
        current = int(time.time() if now is None else now)
        if expires < current or expires > current + PREVIEW_VALID_SECONDS:
            raise ValueError
        if not hmac.compare_digest(supplied, _digest(secret, provider, row, expires)):
            raise ValueError
        clean = {k: row.get(k) for k in FIELDS}
        for key in ("cost_egp", "cost_usd", "raw_price", "stock",
                    "suggested_price_egp", "suggested_price_usd"):
            clean[key] = finite_number(clean[key])
        for key in ("selling_price", "selling_price_usd"):
            if row.get(key) is not None:
                clean[key] = finite_number(row[key])
        clean["custom_price"] = row.get("custom_price") is True
        return clean
    except (TypeError, ValueError, OverflowError):
        raise ValueError("انتهت المعاينة أو تغيرت بياناتها؛ اسحب الخدمات مجدداً") from None
