"""Isolated SmartCashGateway (Cloudflare Worker + D1) Sandbox Client & Ledger.

Strict safety guarantees:
- Sandbox-only (`mode='sandbox'`, `allow_real_credit=False` hard-locked).
- NEVER modifies users_db.json or real wallet balances.
- NEVER credits real balance from SMS, notifications, OCR, or screenshots alone.
- Uses an independent SQLite database with atomic UNIQUE constraints and BEGIN IMMEDIATE
  transactions to prevent duplicate demo credits even under concurrent polling.
- Server-only API key storage (env var or chmod-600 file); never returned to browsers.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import sqlite3
import time
import uuid
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from threading import RLock
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter

DEFAULT_BASE_URL = "https://smart-cash-gateway-sandbox.emadcode.workers.dev"
PROVIDERS = ("vodafone", "orange", "etisalat", "we", "instapay", "bank", "binance")

# Exact validation contracts mirrored from emadcode/SmartCashGateway/cloudflare/src/index.mjs
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
ACCOUNT_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
REF_RE = re.compile(r"^[A-Za-z0-9_-]{5,80}$")
SENDER_RE = re.compile(r"^[A-Za-z0-9_@.+-]{3,80}$")
UUID_RE = re.compile(r"^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$")

CONFIG_FILE = "smart_cash_gateway_config.json"
SECRET_FILE = "smart_cash_gateway_secret.json"
DB_FILE = "smart_cash_gateway_sandbox.sqlite3"

UNVERIFIED_REAL_SOURCES = frozenset({"sms", "notification", "ocr", "screenshot", "image", "receipt_image"})
MATCH_FIELDS = ("provider", "account", "ref", "sender", "amount")

_LOCK = RLock()
_LAST_SYNC_TS = 0.0
_SESSION = requests.Session()
_ADAPTER = HTTPAdapter(pool_connections=6, pool_maxsize=6)
_SESSION.mount("https://", _ADAPTER)
_SESSION.mount("http://", _ADAPTER)


def _now_ts() -> int:
    return int(time.time())


def _default_config() -> dict:
    return {
        "base_url": DEFAULT_BASE_URL,
        "enabled": True,
        "default_provider": "vodafone",
        "default_account": "wallet1",
        "mode": "sandbox",
        "allow_real_credit": False,
    }


def validate_https_url(url: str, *, allow_local: bool = False) -> str:
    clean = str(url or "").strip().rstrip("/")
    if not clean:
        raise ValueError("رابط Gateway مطلوب.")
    parsed = urlparse(clean)
    host = (parsed.hostname or "").strip().lower()
    if parsed.username or parsed.password:
        raise ValueError("لا يُسمح بوضع بيانات دخول داخل رابط Gateway.")
    if not host:
        raise ValueError("رابط Gateway غير صالح.")
    if allow_local and host in ("127.0.0.1", "localhost") and parsed.scheme in ("http", "https"):
        return clean
    if parsed.scheme != "https":
        raise ValueError("رابط Gateway يجب أن يبدأ بـ https:// فقط.")
    if host in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("لا يُسمح برابط محلي في إعدادات السيرفر.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError("لا يُسمح بعنوان IP خاص أو داخلي.")
    except ValueError as exc:
        if "لا يُسمح" in str(exc):
            raise
    return clean


def egp_to_piastres(amount_egp) -> int:
    try:
        val = Decimal(str(amount_egp).strip())
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("المبلغ غير صالح.")
    if not val.is_finite() or val <= 0:
        raise ValueError("المبلغ يجب أن يكون أكبر من صفر.")
    piastres = int((val * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if not (1 <= piastres <= 100_000_000):
        raise ValueError("المبلغ خارج النطاق المسموح (0.01 – 1,000,000 EGP).")
    return piastres


def piastres_to_egp(piastres: int) -> float:
    return round(int(piastres or 0) / 100.0, 2)


def _atomic_write_json(path: Path, data: dict, mode_600: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    if mode_600:
        try:
            tmp.chmod(0o600)
        except OSError:
            pass
    tmp.replace(path)


def get_api_key_with_source(data_dir) -> tuple[str, str]:
    for env_name in ("SMART_CASH_GATEWAY_API_KEY", "GATEWAY_API_KEY"):
        val = (os.getenv(env_name) or "").strip()
        if len(val) >= 32:
            return val, "env"
    secret_path = Path(data_dir) / SECRET_FILE
    with _LOCK:
        if secret_path.exists():
            try:
                raw = json.loads(secret_path.read_text(encoding="utf-8"))
                val = str(raw.get("api_key") or "").strip()
                if len(val) >= 32:
                    return val, "server_secret"
            except (OSError, ValueError, TypeError):
                pass
    return "", "none"


def get_api_key(data_dir) -> str:
    return get_api_key_with_source(data_dir)[0]


def save_api_key(data_dir, raw_key: str) -> None:
    val = str(raw_key or "").strip()
    if len(val) < 32:
        raise ValueError("مفتاح GATEWAY_API_KEY يجب أن لا يقل عن 32 حرفاً.")
    if any(ch.isspace() for ch in val):
        raise ValueError("مفتاح GATEWAY_API_KEY لا يجب أن يحتوي مسافات.")
    secret_path = Path(data_dir) / SECRET_FILE
    with _LOCK:
        _atomic_write_json(secret_path, {"api_key": val, "updated_at": _now_ts()}, mode_600=True)


def get_config(data_dir) -> dict:
    cfg = _default_config()
    cfg_path = Path(data_dir) / CONFIG_FILE
    with _LOCK:
        if cfg_path.exists():
            try:
                stored = json.loads(cfg_path.read_text(encoding="utf-8"))
                if isinstance(stored, dict):
                    if stored.get("base_url"):
                        cfg["base_url"] = str(stored["base_url"]).strip().rstrip("/")
                    cfg["enabled"] = bool(stored.get("enabled", False))
                    if stored.get("default_provider") in PROVIDERS:
                        cfg["default_provider"] = stored["default_provider"]
                    if isinstance(stored.get("default_account"), str) and ACCOUNT_RE.match(stored["default_account"].strip()):
                        cfg["default_account"] = stored["default_account"].strip()
            except (OSError, ValueError, TypeError):
                pass
    # Hard-lock sandbox isolation until real verification & explicit production approval.
    cfg["mode"] = "sandbox"
    cfg["allow_real_credit"] = False
    return cfg


def save_config(data_dir, updates: dict, *, allow_local: bool = False) -> dict:
    if not isinstance(updates, dict):
        raise ValueError("صيغة الإعدادات غير صالحة.")
    cfg = get_config(data_dir)
    if "base_url" in updates and str(updates.get("base_url") or "").strip():
        cfg["base_url"] = validate_https_url(updates["base_url"], allow_local=allow_local)
    if "enabled" in updates:
        cfg["enabled"] = bool(updates["enabled"])
    if "default_provider" in updates:
        prov = str(updates.get("default_provider") or "").strip().lower()
        if prov not in PROVIDERS:
            raise ValueError(f"مزوّد غير مدعوم. المسموح: {', '.join(PROVIDERS)}")
        cfg["default_provider"] = prov
    if "default_account" in updates:
        acc = str(updates.get("default_account") or "").strip()
        if not ACCOUNT_RE.match(acc):
            raise ValueError("اسم الحساب/المحفظة يجب أن يكون حروف/أرقام/شرطة فقط (1-40).")
        cfg["default_account"] = acc
    if updates.get("api_key"):
        save_api_key(data_dir, str(updates["api_key"]))
    cfg["mode"] = "sandbox"
    cfg["allow_real_credit"] = False
    with _LOCK:
        _atomic_write_json(Path(data_dir) / CONFIG_FILE, cfg, mode_600=False)
    return get_public_config(data_dir)


def get_public_config(data_dir) -> dict:
    cfg = get_config(data_dir)
    key_val, key_src = get_api_key_with_source(data_dir)
    return {
        "base_url": cfg["base_url"],
        "enabled": cfg["enabled"],
        "default_provider": cfg["default_provider"],
        "default_account": cfg["default_account"],
        "mode": "sandbox",
        "allow_real_credit": False,
        "has_api_key": bool(key_val),
        "key_source": key_src,
        "providers": list(PROVIDERS),
    }


def _db_path(data_dir) -> Path:
    p = Path(data_dir) / DB_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _connect(data_dir) -> sqlite3.Connection:
    conn = sqlite3.connect(str(_db_path(data_dir)), timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS gw_orders (
            external_id TEXT PRIMARY KEY,
            gateway_order_id TEXT UNIQUE,
            customer_id TEXT NOT NULL,
            provider TEXT NOT NULL,
            account TEXT NOT NULL,
            sender TEXT NOT NULL,
            ref TEXT NOT NULL,
            amount_piastres INTEGER NOT NULL CHECK(amount_piastres > 0),
            status TEXT NOT NULL DEFAULT 'pending',
            rejection_reason TEXT NOT NULL DEFAULT '',
            gateway_event_id TEXT,
            evidence_source TEXT NOT NULL DEFAULT '',
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            UNIQUE(provider, account, ref)
        );
        CREATE TABLE IF NOT EXISTS gw_demo_credits (
            credit_key TEXT PRIMARY KEY,
            external_id TEXT UNIQUE NOT NULL,
            gateway_order_id TEXT UNIQUE NOT NULL,
            gateway_event_id TEXT UNIQUE NOT NULL,
            customer_id TEXT NOT NULL,
            amount_piastres INTEGER NOT NULL CHECK(amount_piastres > 0),
            created_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS gw_audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER NOT NULL,
            action TEXT NOT NULL,
            external_id TEXT NOT NULL DEFAULT '',
            gateway_order_id TEXT NOT NULL DEFAULT '',
            customer_id TEXT NOT NULL DEFAULT '',
            provider TEXT NOT NULL DEFAULT '',
            amount_piastres INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT '',
            reason TEXT NOT NULL DEFAULT '',
            details_json TEXT NOT NULL DEFAULT '{}'
        );
        CREATE INDEX IF NOT EXISTS idx_gw_orders_updated ON gw_orders(updated_at DESC);
        CREATE INDEX IF NOT EXISTS idx_gw_audit_ts ON gw_audit_log(ts DESC);
        """
    )
    return conn


def _log_audit(conn: sqlite3.Connection, action: str, *, external_id: str = "", gateway_order_id: str = "",
               customer_id: str = "", provider: str = "", amount_piastres: int = 0,
               status: str = "", reason: str = "", details: dict | None = None) -> None:
    conn.execute(
        """
        INSERT INTO gw_audit_log(ts, action, external_id, gateway_order_id, customer_id,
                                 provider, amount_piastres, status, reason, details_json)
        VALUES(?,?,?,?,?,?,?,?,?,?)
        """,
        (
            _now_ts(),
            str(action)[:64],
            str(external_id or "")[:80],
            str(gateway_order_id or "")[:80],
            str(customer_id or "")[:80],
            str(provider or "")[:32],
            int(amount_piastres or 0),
            str(status or "")[:40],
            str(reason or "")[:300],
            json.dumps(details or {}, ensure_ascii=False)[:1000],
        ),
    )


def verify_order_match(local_order: dict, remote_order: dict) -> tuple[bool, str]:
    """Exact 5-field match check: provider, account, sender, ref, and integer piastres."""
    if not isinstance(remote_order, dict):
        return False, "invalid_remote_order: استجابة Gateway غير صالحة."
    expected = {
        "provider": str(local_order.get("provider") or ""),
        "account": str(local_order.get("account") or ""),
        "sender": str(local_order.get("sender") or ""),
        "ref": str(local_order.get("ref") or ""),
        "amount": int(local_order.get("amount_piastres") or local_order.get("amount") or 0),
    }
    labels = {
        "provider": "المزوّد",
        "account": "رقم/اسم المحفظة المستلمة",
        "sender": "رقم/معرف المحوّل",
        "ref": "الرقم المرجعي",
        "amount": "المبلغ",
    }
    for field in MATCH_FIELDS:
        rem_val = remote_order.get(field)
        if field == "amount":
            try:
                if int(rem_val) != expected["amount"]:
                    return False, f"amount_mismatch: عدم تطابق {labels[field]} (المتوقع {expected['amount']} قرش / الوارد {rem_val})."
            except (TypeError, ValueError):
                return False, f"amount_mismatch: {labels[field]} غير صالح."
        else:
            if str(rem_val or "") != expected[field]:
                return False, f"{field}_mismatch: عدم تطابق {labels[field]} (المتوقع {expected[field]} / الوارد {rem_val})."
    return True, ""


def reject_unverified_real_credit(data_dir, source: str, *, external_id: str = "",
                                  customer_id: str = "", amount_piastres: int = 0) -> dict:
    """Explicit guardrail blocking real wallet credits from SMS/receipt images alone."""
    src = str(source or "").strip().lower()
    reason = f"مرفوض أمنياً: لا يمكن إضافة رصيد حقيقي اعتماداً على {src or 'unverified_source'} فقط."
    with _LOCK:
        conn = _connect(data_dir)
        try:
            conn.execute("BEGIN IMMEDIATE")
            _log_audit(
                conn,
                "real_credit_blocked",
                external_id=external_id,
                customer_id=customer_id,
                amount_piastres=amount_piastres,
                status="rejected",
                reason=reason,
                details={"source": src, "allow_real_credit": False},
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
    return {"ok": False, "credited": False, "real_credit": False, "status": "rejected", "reason": reason}


def _http_call(method: str, url: str, *, headers: dict | None = None, json_body: dict | None = None, timeout: float = 12.0):
    return _SESSION.request(
        method,
        url,
        headers=headers or {"User-Agent": "SmartServicesBot-CashGateway/1.0"},
        json=json_body,
        timeout=(5.0, timeout),
        allow_redirects=False,
    )


def _auth_headers(api_key: str) -> dict:
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "SmartServicesBot-CashGateway/1.0",
    }


def _extract_error_detail(resp) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict):
            return str(data.get("detail") or data.get("error") or data.get("message") or f"HTTP {resp.status_code}")[:200]
    except Exception:
        pass
    return f"HTTP {resp.status_code}"


def test_connection(data_dir, *, allow_local: bool = False) -> dict:
    cfg = get_config(data_dir)
    base = validate_https_url(cfg["base_url"], allow_local=allow_local)
    api_key, key_src = get_api_key_with_source(data_dir)
    started = time.monotonic()
    try:
        hr = _http_call("GET", f"{base}/health", timeout=10.0)
        h_ms = int((time.monotonic() - started) * 1000)
        if hr.status_code != 200:
            return {"ok": False, "error": f"فشل /health: {_extract_error_detail(hr)}", "latency_ms": h_ms}
        health = hr.json()
        result = {
            "ok": True,
            "base_url": base,
            "latency_ms": h_ms,
            "mode": health.get("mode", "sandbox"),
            "production_credit": bool(health.get("production_credit", False)),
            "has_api_key": bool(api_key),
            "key_source": key_src,
            "auth_ok": False,
            "devices": [],
            "orders_count": 0,
            "events_count": 0,
            "demo_total_piastres": 0,
            "demo_total_egp": 0.0,
        }
        if not api_key:
            result["ok"] = False
            result["error"] = "السيرفر متصل، لكن مفتاح GATEWAY_API_KEY غير مضبوط على السيرفر بعد."
            return result

        ov = _http_call("GET", f"{base}/v1/overview", headers=_auth_headers(api_key), timeout=12.0)
        if ov.status_code != 200:
            result["ok"] = False
            result["error"] = f"فشل التحقق من /v1/overview: {_extract_error_detail(ov)}"
            return result
        ov_data = ov.json()
        result["auth_ok"] = True
        result["devices"] = [
            {"id": d.get("id"), "last_seen": d.get("last_seen"), "stale": bool(d.get("stale"))}
            for d in (ov_data.get("devices") or []) if isinstance(d, dict)
        ]
        result["orders_count"] = len(ov_data.get("orders") or [])
        result["events_count"] = len(ov_data.get("events") or [])
        dtot = int(ov_data.get("demo_total") or 0)
        result["demo_total_piastres"] = dtot
        result["demo_total_egp"] = piastres_to_egp(dtot)
        return result
    except requests.RequestException as exc:
        return {"ok": False, "error": f"تعذر الاتصال بـ Gateway: {type(exc).__name__}"}


def reconcile_order(data_dir, external_id: str, remote_order: dict, *, evidence_source: str = "") -> dict:
    """Strictly verify 5 fields and atomically credit ONLY the isolated demo ledger if eligible."""
    with _LOCK:
        conn = _connect(data_dir)
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM gw_orders WHERE external_id=?", (external_id,)).fetchone()
            if not row:
                conn.execute("ROLLBACK")
                return {"ok": False, "status": "not_found", "error": "الطلب غير مسجل محلياً."}
            local = dict(row)
            now_t = _now_ts()
            rem_id = str(remote_order.get("id") or local.get("gateway_order_id") or "")
            rem_status = str(remote_order.get("status") or "").strip().lower()
            rem_event_id = str(remote_order.get("event_id") or "").strip()
            src = str(evidence_source or remote_order.get("evidence_source") or local.get("evidence_source") or "").strip().lower()

            ok_match, mismatch_reason = verify_order_match(local, remote_order)
            if not ok_match:
                conn.execute(
                    "UPDATE gw_orders SET status='rejected', rejection_reason=?, gateway_order_id=COALESCE(NULLIF(?, ''), gateway_order_id), updated_at=? WHERE external_id=?",
                    (mismatch_reason, rem_id, now_t, external_id),
                )
                _log_audit(
                    conn, "match_rejected", external_id=external_id, gateway_order_id=rem_id,
                    customer_id=local["customer_id"], provider=local["provider"],
                    amount_piastres=local["amount_piastres"], status="rejected", reason=mismatch_reason,
                )
                conn.execute("COMMIT")
                return {
                    "ok": False, "status": "rejected", "rejection_reason": mismatch_reason,
                    "demo_credited": False, "duplicate_blocked": False, "real_credit": False,
                    "order": _row_to_public(conn.execute("SELECT * FROM gw_orders WHERE external_id=?", (external_id,)).fetchone()),
                }

            if rem_status == "review_required":
                reason = "ملاحظة SMS/إشعار فقط — يحتاج مراجعة يدوية وممنوع إضافة رصيد حقيقي."
                conn.execute(
                    "UPDATE gw_orders SET status='review_required', rejection_reason=?, gateway_event_id=?, evidence_source=?, gateway_order_id=?, updated_at=? WHERE external_id=?",
                    (reason, rem_event_id or None, src or "sms_or_notification", rem_id, now_t, external_id),
                )
                _log_audit(
                    conn, "review_required_no_credit", external_id=external_id, gateway_order_id=rem_id,
                    customer_id=local["customer_id"], provider=local["provider"],
                    amount_piastres=local["amount_piastres"], status="review_required", reason=reason,
                    details={"event_id": rem_event_id, "real_credit": False},
                )
                conn.execute("COMMIT")
                return {
                    "ok": True, "status": "review_required", "rejection_reason": reason,
                    "demo_credited": False, "duplicate_blocked": False, "real_credit": False,
                    "order": _row_to_public(conn.execute("SELECT * FROM gw_orders WHERE external_id=?", (external_id,)).fetchone()),
                }

            if rem_status == "demo_credited":
                if not UUID_RE.match(rem_event_id):
                    reason = "invalid_event_id: لا يوجد معرف حدث صالح من Gateway لإثبات المطابقة التجريبية."
                    conn.execute(
                        "UPDATE gw_orders SET status='rejected', rejection_reason=?, updated_at=? WHERE external_id=?",
                        (reason, now_t, external_id),
                    )
                    _log_audit(
                        conn, "credit_rejected_missing_event", external_id=external_id, gateway_order_id=rem_id,
                        customer_id=local["customer_id"], provider=local["provider"],
                        amount_piastres=local["amount_piastres"], status="rejected", reason=reason,
                    )
                    conn.execute("COMMIT")
                    return {
                        "ok": False, "status": "rejected", "rejection_reason": reason,
                        "demo_credited": False, "duplicate_blocked": False, "real_credit": False,
                    }
                if src in UNVERIFIED_REAL_SOURCES:
                    reason = "sms_source_blocked: تم منع الإضافة لأن مصدر الحدث SMS/إيصال غير موثق."
                    conn.execute(
                        "UPDATE gw_orders SET status='review_required', rejection_reason=?, updated_at=? WHERE external_id=?",
                        (reason, now_t, external_id),
                    )
                    _log_audit(
                        conn, "real_credit_blocked", external_id=external_id, gateway_order_id=rem_id,
                        customer_id=local["customer_id"], provider=local["provider"],
                        amount_piastres=local["amount_piastres"], status="review_required", reason=reason,
                    )
                    conn.execute("COMMIT")
                    return {
                        "ok": False, "status": "review_required", "rejection_reason": reason,
                        "demo_credited": False, "duplicate_blocked": False, "real_credit": False,
                    }

                credit_key = f"{local['provider']}:{local['account']}:{local['ref']}"
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO gw_demo_credits(
                        credit_key, external_id, gateway_order_id, gateway_event_id,
                        customer_id, amount_piastres, created_at
                    ) VALUES(?,?,?,?,?,?,?)
                    """,
                    (credit_key, external_id, rem_id, rem_event_id, local["customer_id"], local["amount_piastres"], now_t),
                )
                inserted = cur.rowcount == 1
                conn.execute(
                    "UPDATE gw_orders SET status='demo_credited', rejection_reason='', gateway_event_id=?, evidence_source=?, gateway_order_id=?, updated_at=? WHERE external_id=?",
                    (rem_event_id, src or "demo", rem_id, now_t, external_id),
                )
                if inserted:
                    _log_audit(
                        conn, "demo_credited", external_id=external_id, gateway_order_id=rem_id,
                        customer_id=local["customer_id"], provider=local["provider"],
                        amount_piastres=local["amount_piastres"], status="demo_credited",
                        reason="تمت إضافة الرصيد التجريبي المنفصل فقط بعد تطابق جميع الحقول الخمسة.",
                        details={"event_id": rem_event_id, "real_credit": False},
                    )
                else:
                    _log_audit(
                        conn, "duplicate_credit_blocked", external_id=external_id, gateway_order_id=rem_id,
                        customer_id=local["customer_id"], provider=local["provider"],
                        amount_piastres=local["amount_piastres"], status="demo_credited",
                        reason="تم منع تكرار إضافة الرصيد (الطلب/المرجع مُسجّل مسبقاً).",
                        details={"event_id": rem_event_id, "duplicate_blocked": True},
                    )
                conn.execute("COMMIT")
                return {
                    "ok": True,
                    "status": "demo_credited",
                    "rejection_reason": "" if inserted else "تم منع تكرار إضافة الرصيد — العملية مسجلة مسبقاً.",
                    "demo_credited": inserted,
                    "duplicate_blocked": not inserted,
                    "real_credit": False,
                    "order": _row_to_public(conn.execute("SELECT * FROM gw_orders WHERE external_id=?", (external_id,)).fetchone()),
                }

            new_status = rem_status if rem_status in ("pending", "expired") else local["status"]
            reason = "انتهت صلاحية طلب الشحن." if new_status == "expired" else ""
            conn.execute(
                "UPDATE gw_orders SET status=?, rejection_reason=?, gateway_order_id=?, updated_at=? WHERE external_id=?",
                (new_status, reason, rem_id, now_t, external_id),
            )
            _log_audit(
                conn, "order_polled", external_id=external_id, gateway_order_id=rem_id,
                customer_id=local["customer_id"], provider=local["provider"],
                amount_piastres=local["amount_piastres"], status=new_status, reason=reason,
            )
            conn.execute("COMMIT")
            return {
                "ok": True, "status": new_status, "rejection_reason": reason,
                "demo_credited": False, "duplicate_blocked": False, "real_credit": False,
                "order": _row_to_public(conn.execute("SELECT * FROM gw_orders WHERE external_id=?", (external_id,)).fetchone()),
            }
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()


def _row_to_public(row) -> dict | None:
    if row is None:
        return None
    d = dict(row)
    d["amount_egp"] = piastres_to_egp(d["amount_piastres"])
    d["real_credit"] = False
    return d


def create_order(data_dir, *, external_id: str, customer: str, provider: str,
                 account: str, sender: str, ref: str,
                 amount_egp=None, amount_piastres: int | None = None,
                 allow_local: bool = False) -> dict:
    ext = str(external_id or "").strip()
    cust = str(customer or "").strip()
    prov = str(provider or "").strip().lower()
    acc = str(account or "").strip()
    snd = str(sender or "").strip()
    rf = str(ref or "").strip()

    if not ID_RE.match(ext):
        raise ValueError("معرّف الطلب external_id غير صالح (1-80 حرف/رقم/_/-).")
    if not ID_RE.match(cust):
        raise ValueError("معرّف العميل customer غير صالح (1-80 حرف/رقم/_/-).")
    if prov not in PROVIDERS:
        raise ValueError(f"المزوّد غير مدعوم. المتاح: {', '.join(PROVIDERS)}")
    if not ACCOUNT_RE.match(acc):
        raise ValueError("المحفظة المستلمة account غير صالحة (1-40).")
    if not SENDER_RE.match(snd):
        raise ValueError("رقم/معرّف المحوّل sender غير صالح (3-80).")
    if not REF_RE.match(rf):
        raise ValueError("الرقم المرجعي ref غير صالح (5-80).")

    if amount_piastres is None:
        piastres = egp_to_piastres(amount_egp)
    else:
        piastres = int(amount_piastres)
        if not (1 <= piastres <= 100_000_000):
            raise ValueError("المبلغ بالقروش خارج النطاق المسموح.")

    cfg = get_config(data_dir)
    base = validate_https_url(cfg["base_url"], allow_local=allow_local)
    api_key = get_api_key(data_dir)
    if not api_key:
        raise ValueError("مفتاح GATEWAY_API_KEY غير مضبوط على السيرفر.")

    payload = {
        "external_id": ext,
        "customer": cust,
        "provider": prov,
        "account": acc,
        "sender": snd,
        "ref": rf,
        "amount": piastres,
    }
    resp = _http_call("POST", f"{base}/v1/orders", headers=_auth_headers(api_key), json_body=payload, timeout=14.0)
    if resp.status_code != 200:
        err_msg = _extract_error_detail(resp)
        with _LOCK:
            conn = _connect(data_dir)
            try:
                conn.execute("BEGIN IMMEDIATE")
                _log_audit(
                    conn, "create_order_rejected", external_id=ext, customer_id=cust,
                    provider=prov, amount_piastres=piastres, status="rejected",
                    reason=f"رفض Gateway ({resp.status_code}): {err_msg}",
                    details={"account": acc, "ref": rf, "http_status": resp.status_code},
                )
                conn.execute("COMMIT")
            finally:
                conn.close()
        return {"ok": False, "status": "rejected", "http_status": resp.status_code,
                "rejection_reason": f"رفض Gateway ({resp.status_code}): {err_msg}", "real_credit": False}

    remote = resp.json()
    gw_id = str(remote.get("id") or "")
    now_t = _now_ts()

    with _LOCK:
        conn = _connect(data_dir)
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT INTO gw_orders(
                    external_id, gateway_order_id, customer_id, provider, account, sender, ref,
                    amount_piastres, status, rejection_reason, created_at, updated_at
                ) VALUES(?,?,?,?,?,?,?,?,'pending','',?,?)
                ON CONFLICT(external_id) DO UPDATE SET
                    gateway_order_id=excluded.gateway_order_id,
                    updated_at=excluded.updated_at
                """,
                (ext, gw_id, cust, prov, acc, snd, rf, piastres, now_t, now_t),
            )
            _log_audit(
                conn, "order_created", external_id=ext, gateway_order_id=gw_id,
                customer_id=cust, provider=prov, amount_piastres=piastres,
                status=str(remote.get("status") or "pending"),
                reason="تم تسجيل طلب الشحن في Sandbox Gateway.",
            )
            conn.execute("COMMIT")
        except sqlite3.IntegrityError as exc:
            conn.execute("ROLLBACK")
            return {"ok": False, "status": "rejected", "rejection_reason": f"تعارض محلي في المرجع/الطلب: {exc}", "real_credit": False}
        finally:
            conn.close()

    return reconcile_order(data_dir, ext, remote)


def poll_order(data_dir, *, gateway_order_id: str | None = None, external_id: str | None = None,
               allow_local: bool = False) -> dict:
    with _LOCK:
        conn = _connect(data_dir)
        try:
            if external_id:
                row = conn.execute("SELECT * FROM gw_orders WHERE external_id=?", (external_id,)).fetchone()
            elif gateway_order_id:
                row = conn.execute("SELECT * FROM gw_orders WHERE gateway_order_id=?", (gateway_order_id,)).fetchone()
            else:
                row = None
        finally:
            conn.close()

    if not row:
        raise ValueError("الطلب غير موجود في سجل Sandbox المحلي.")
    local = dict(row)
    gw_id = str(local.get("gateway_order_id") or gateway_order_id or "").strip()
    if not UUID_RE.match(gw_id):
        raise ValueError("معرّف طلب Gateway غير صالح.")

    cfg = get_config(data_dir)
    base = validate_https_url(cfg["base_url"], allow_local=allow_local)
    api_key = get_api_key(data_dir)
    if not api_key:
        raise ValueError("مفتاح GATEWAY_API_KEY غير مضبوط على السيرفر.")

    resp = _http_call("GET", f"{base}/v1/orders/{gw_id}", headers=_auth_headers(api_key), timeout=12.0)
    if resp.status_code != 200:
        err_msg = _extract_error_detail(resp)
        with _LOCK:
            conn = _connect(data_dir)
            try:
                conn.execute("BEGIN IMMEDIATE")
                _log_audit(
                    conn, "poll_failed", external_id=local["external_id"], gateway_order_id=gw_id,
                    customer_id=local["customer_id"], provider=local["provider"],
                    amount_piastres=local["amount_piastres"], status="error",
                    reason=f"فشل متابعة الطلب ({resp.status_code}): {err_msg}",
                )
                conn.execute("COMMIT")
            finally:
                conn.close()
        return {"ok": False, "status": "error", "http_status": resp.status_code,
                "rejection_reason": f"فشل متابعة الطلب ({resp.status_code}): {err_msg}", "real_credit": False}

    return reconcile_order(data_dir, local["external_id"], resp.json())


def run_synthetic_test_recharge(data_dir, *, customer: str = "sandbox_demo_user",
                                provider: str | None = None, account: str | None = None,
                                sender: str = "01099998888", amount_egp=25,
                                allow_local: bool = False) -> dict:
    cfg = get_config(data_dir)
    suffix = f"{_now_ts()}_{uuid.uuid4().hex[:6]}"
    ext_id = f"sb_test_{suffix}"
    ref_code = f"TSTREF_{uuid.uuid4().hex[:10].upper()}"
    created = create_order(
        data_dir,
        external_id=ext_id,
        customer=customer,
        provider=provider or cfg["default_provider"],
        account=account or cfg["default_account"],
        sender=sender,
        ref=ref_code,
        amount_egp=amount_egp,
        allow_local=allow_local,
    )
    if not created.get("ok"):
        return created
    polled = poll_order(data_dir, external_id=ext_id, allow_local=allow_local)
    polled["test_order_id"] = ext_id
    polled["test_ref"] = ref_code
    polled["gateway_order_id"] = (polled.get("order") or {}).get("gateway_order_id", "")
    polled["note"] = "تم إنشاء طلب شحن تجريبي والتحقق منه عبر POST /v1/orders و GET /v1/orders/{id} بدون لمس الرصيد الحقيقي."
    return polled


def get_customer_demo_balance(data_dir, customer_id: str) -> dict:
    cust = str(customer_id or "").strip()
    if not cust:
        return {"customer_id": "", "balance_piastres": 0, "balance_egp": 0.0, "real_credit": False}
    with _LOCK:
        conn = _connect(data_dir)
        try:
            row = conn.execute(
                "SELECT COALESCE(SUM(amount_piastres), 0) AS s FROM gw_demo_credits WHERE customer_id=?",
                (cust,),
            ).fetchone()
            total_p = int(row["s"] or 0) if row else 0
        finally:
            conn.close()
    return {
        "customer_id": cust,
        "balance_piastres": total_p,
        "balance_egp": piastres_to_egp(total_p),
        "real_credit": False,
    }


def get_order(data_dir, *, external_id: str | None = None, gateway_order_id: str | None = None) -> dict | None:
    with _LOCK:
        conn = _connect(data_dir)
        try:
            if external_id:
                row = conn.execute("SELECT * FROM gw_orders WHERE external_id=?", (str(external_id).strip(),)).fetchone()
            elif gateway_order_id:
                row = conn.execute("SELECT * FROM gw_orders WHERE gateway_order_id=?", (str(gateway_order_id).strip(),)).fetchone()
            else:
                row = None
        finally:
            conn.close()
    return _row_to_public(row)


def sync_pending_orders(data_dir, *, max_orders: int = 5, min_interval_sec: float = 3.0,
                        allow_local: bool = False) -> dict:
    """Rate-limited background/dashboard sync for recent pending Sandbox orders."""
    global _LAST_SYNC_TS
    if not get_api_key(data_dir):
        return {"ok": False, "synced": 0, "skipped": "no_api_key", "updated": []}
    now_mono = time.monotonic()
    with _LOCK:
        if (now_mono - _LAST_SYNC_TS) < float(min_interval_sec):
            return {"ok": True, "synced": 0, "skipped": "throttled", "updated": []}
        _LAST_SYNC_TS = now_mono
        cutoff = _now_ts() - 7200
        lim = max(1, min(20, int(max_orders or 5)))
        conn = _connect(data_dir)
        try:
            rows = conn.execute(
                "SELECT external_id, status FROM gw_orders WHERE status='pending' AND created_at>=? ORDER BY updated_at ASC LIMIT ?",
                (cutoff, lim),
            ).fetchall()
        finally:
            conn.close()
    updated = []
    synced = 0
    for r in rows:
        ext_id = str(r["external_id"])
        try:
            res = poll_order(data_dir, external_id=ext_id, allow_local=allow_local)
            synced += 1
            new_st = str(res.get("status") or "pending")
            if new_st != "pending":
                updated.append({"external_id": ext_id, "status": new_st})
        except Exception:
            continue
    return {"ok": True, "synced": synced, "skipped": "", "updated": updated}


def get_ledger(data_dir, limit: int = 100, *, sync: bool = False, allow_local: bool = False) -> dict:
    sync_info = None
    if sync:
        try:
            sync_info = sync_pending_orders(data_dir, max_orders=5, allow_local=allow_local)
        except Exception as exc:
            sync_info = {"ok": False, "synced": 0, "error": type(exc).__name__}
    lim = max(1, min(300, int(limit or 100)))
    with _LOCK:
        conn = _connect(data_dir)
        try:
            orders = [_row_to_public(r) for r in conn.execute("SELECT * FROM gw_orders ORDER BY updated_at DESC LIMIT ?", (lim,)).fetchall()]
            audit = []
            for r in conn.execute("SELECT * FROM gw_audit_log ORDER BY id DESC LIMIT ?", (lim,)).fetchall():
                d = dict(r)
                d["amount_egp"] = piastres_to_egp(d["amount_piastres"])
                audit.append(d)
            demo_rows = conn.execute("SELECT customer_id, SUM(amount_piastres) AS total_p FROM gw_demo_credits GROUP BY customer_id ORDER BY total_p DESC").fetchall()
            demo_balances = [
                {"customer_id": r["customer_id"], "balance_piastres": int(r["total_p"]), "balance_egp": piastres_to_egp(int(r["total_p"]))}
                for r in demo_rows
            ]
            total_demo_p = int(conn.execute("SELECT COALESCE(SUM(amount_piastres), 0) AS s FROM gw_demo_credits").fetchone()["s"])
            counts_rows = conn.execute("SELECT status, COUNT(*) AS c FROM gw_orders GROUP BY status").fetchall()
            counts = {r["status"]: int(r["c"]) for r in counts_rows}
        finally:
            conn.close()
    return {
        "ok": True,
        "mode": "sandbox",
        "allow_real_credit": False,
        "synced_at": _now_ts(),
        "sync_info": sync_info,
        "demo_total_piastres": total_demo_p,
        "demo_total_egp": piastres_to_egp(total_demo_p),
        "demo_balances": demo_balances,
        "counts": counts,
        "orders": orders,
        "audit_log": audit,
    }
