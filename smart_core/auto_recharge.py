# -*- coding: utf-8 -*-
"""SmartServicesBot — Verified Automatic Balance Recharge & 8-State Lifecycle Engine.

Security & Correctness Guarantees:
1. Explicit 8-state machine on every recharge request:
   PENDING -> RECEIVED -> VERIFYING -> VERIFIED -> CREDITING -> CREDITED
   with deterministic side-exits to REVIEW_REQUIRED or REJECTED.
2. Production real-balance auto-credit is fail-closed behind the explicit flag
   ``AUTO_CREDIT_VERIFIED_GATEWAY_ENABLED=1`` (default ``"0"``).
3. Sandbox testing writes ONLY to isolated ``sandbox_demo_balances`` inside
   ``auto_recharge_ledger.sqlite3`` and NEVER touches real customer balances.
4. Atomic SQLite ``BEGIN IMMEDIATE`` transactions + unique constraints on
   ``credit_key``, ``provider_ref_key``, ``event_id``, and ``req_id`` prevent
   duplicate balance credits across concurrent threads, retries, duplicate SMS,
   duplicate webhooks, and bot restarts.
5. Non-authoritative / unverified evidence (OCR, screenshots, customer claims,
   demo events, missing OS SMS origin, wrong SIM, mismatched amount/wallet, or
   ambiguous multi-customer matches) can NEVER auto-credit.
"""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import threading
import time
import unicodedata
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

LEDGER_FILENAME = "auto_recharge_ledger.sqlite3"
AUTO_CREDIT_ENV_FLAG = "AUTO_CREDIT_VERIFIED_GATEWAY_ENABLED"
ALLOWLIST_REQ_ENV = "AUTO_CREDIT_ALLOWLIST_REQ_IDS"
ALLOWLIST_REF_ENV = "AUTO_CREDIT_ALLOWLIST_REFS"
ALLOWLIST_UID_ENV = "AUTO_CREDIT_ALLOWLIST_USER_IDS"
MAX_TX_EGP_ENV = "AUTO_CREDIT_MAX_TX_EGP"
MAX_DAILY_EGP_ENV = "AUTO_CREDIT_MAX_DAILY_EGP"
GLOBAL_DAILY_EGP_ENV = "AUTO_CREDIT_GLOBAL_DAILY_EGP"
REQ_MIN_EGP_ENV = "RECHARGE_MIN_EGP"
REQ_MAX_EGP_ENV = "RECHARGE_MAX_EGP"
DEFAULT_MAX_TX_EGP = 500
DEFAULT_MAX_DAILY_EGP = 1000
DEFAULT_GLOBAL_DAILY_EGP = 5000
DEFAULT_REQ_MIN_EGP = 5
DEFAULT_REQ_MAX_EGP = 50000

# Exact required 8 states
STATE_PENDING = "PENDING"
STATE_RECEIVED = "RECEIVED"
STATE_VERIFYING = "VERIFYING"
STATE_VERIFIED = "VERIFIED"
STATE_CREDITING = "CREDITING"
STATE_CREDITED = "CREDITED"
STATE_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATE_REJECTED = "REJECTED"

ALL_STATES = (
    STATE_PENDING,
    STATE_RECEIVED,
    STATE_VERIFYING,
    STATE_VERIFIED,
    STATE_CREDITING,
    STATE_CREDITED,
    STATE_REVIEW_REQUIRED,
    STATE_REJECTED,
)

TERMINAL_STATES = frozenset({STATE_CREDITED, STATE_REJECTED})

ALLOWED_TRANSITIONS: Dict[str, frozenset] = {
    STATE_PENDING: frozenset({STATE_PENDING, STATE_RECEIVED, STATE_VERIFYING, STATE_REVIEW_REQUIRED, STATE_REJECTED}),
    STATE_RECEIVED: frozenset({STATE_RECEIVED, STATE_VERIFYING, STATE_REVIEW_REQUIRED, STATE_REJECTED}),
    STATE_VERIFYING: frozenset({STATE_VERIFYING, STATE_VERIFIED, STATE_REVIEW_REQUIRED, STATE_REJECTED}),
    STATE_VERIFIED: frozenset({STATE_VERIFIED, STATE_CREDITING, STATE_REVIEW_REQUIRED, STATE_REJECTED}),
    STATE_CREDITING: frozenset({STATE_CREDITING, STATE_CREDITED, STATE_VERIFIED, STATE_REVIEW_REQUIRED}),
    STATE_CREDITED: frozenset({STATE_CREDITED}),
    STATE_REVIEW_REQUIRED: frozenset({STATE_REVIEW_REQUIRED, STATE_VERIFYING, STATE_CREDITED, STATE_REJECTED}),
    STATE_REJECTED: frozenset({STATE_REJECTED}),
}

SUPPORTED_PROVIDERS = frozenset({"vodafone", "orange", "etisalat", "we", "instapay", "bank"})
TRUSTED_EVENT_SOURCES = frozenset({"sms", "notification"})
BLOCKED_EVIDENCE_SOURCES = frozenset({
    "ocr", "screenshot", "photo", "image", "demo", "synthetic",
    "claim", "manual_claim", "customer_claim", "unverified_webhook",
})

_REF_RE = re.compile(r"^[A-Za-z0-9_-]{5,80}$")
_EG_PHONE_RE = re.compile(r"(?:\+?20|0020)?0?(1[0125]\d{8})$")
_MAX_CREDIT_RETRIES = 3

_DB_LOCKS: Dict[str, threading.RLock] = {}
_DB_LOCKS_GUARD = threading.Lock()


def _lock_for(db_path: str) -> threading.RLock:
    with _DB_LOCKS_GUARD:
        lock = _DB_LOCKS.get(db_path)
        if lock is None:
            lock = threading.RLock()
            _DB_LOCKS[db_path] = lock
        return lock


def is_production_auto_credit_enabled(environ: Optional[Dict[str, str]] = None) -> bool:
    env = os.environ if environ is None else environ
    return str(env.get(AUTO_CREDIT_ENV_FLAG, "0")).strip().lower() in ("1", "true", "yes", "on")


def _csv_env_set(name: str, environ: Optional[Dict[str, str]] = None) -> frozenset:
    env = os.environ if environ is None else environ
    raw = str(env.get(name, "") or "").strip()
    return frozenset(item.strip() for item in raw.split(",") if item.strip())


def is_controlled_test_allowed(
    req_id: str,
    ref: str,
    user_id: str,
    environ: Optional[Dict[str, str]] = None,
) -> bool:
    """True when full production auto-credit is ON, OR when ALL THREE controlled-test
    allowlists (req_id, ref, user_id) are configured and match simultaneously."""
    if is_production_auto_credit_enabled(environ):
        return True
    req_allow = _csv_env_set(ALLOWLIST_REQ_ENV, environ)
    ref_allow = {x.upper() for x in _csv_env_set(ALLOWLIST_REF_ENV, environ)}
    uid_allow = _csv_env_set(ALLOWLIST_UID_ENV, environ)
    if not (req_allow and ref_allow and uid_allow):
        return False
    return (
        str(req_id).strip() in req_allow
        and str(ref).strip().upper() in ref_allow
        and str(user_id).strip() in uid_allow
    )


def has_verified_credit_for_ref(data_dir: str, ref: str, req_id: str = "") -> bool:
    """Check durable SQLite ledger so manual approval can never double-credit a verified tx."""
    ref_clean = str(ref or "").strip().upper()
    req_clean = str(req_id or "").strip()
    if not ref_clean and not req_clean:
        return False
    db_path = _ledger_path(data_dir)
    if not db_path.exists():
        return False
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            row = conn.execute(
                "SELECT 1 FROM verified_credit_ledger WHERE UPPER(tx_id)=? OR (?<>'' AND req_id=?) LIMIT 1",
                (ref_clean, req_clean, req_clean),
            ).fetchone()
            return row is not None
        except Exception:
            return False
        finally:
            conn.close()


def get_auto_credit_limits(environ: Optional[Dict[str, str]] = None, data_dir: str = "") -> Dict[str, int]:
    """Return configured per-tx (default 500 EGP internal), per-customer 24h, and global 24h limits in piastres."""
    env = os.environ if environ is None else environ
    def _parse_piastres(name: str, default_egp: int) -> int:
        raw = str(env.get(name, default_egp)).strip()
        p = amount_to_piastres(raw)
        return p if p > 0 else int(default_egp * 100)
    res = {
        "max_tx_piastres": _parse_piastres(MAX_TX_EGP_ENV, DEFAULT_MAX_TX_EGP),
        "max_daily_piastres": _parse_piastres(MAX_DAILY_EGP_ENV, DEFAULT_MAX_DAILY_EGP),
        "global_daily_piastres": _parse_piastres(GLOBAL_DAILY_EGP_ENV, DEFAULT_GLOBAL_DAILY_EGP),
    }
    if data_dir:
        try:
            db_path = _ledger_path(data_dir)
            if db_path.exists():
                conn = _connect(db_path)
                try:
                    for row in conn.execute("SELECT key, value FROM auto_recharge_settings").fetchall():
                        k, v = str(row["key"]), str(row["value"])
                        p = amount_to_piastres(v)
                        if p > 0 and k in res:
                            res[k] = p
                finally:
                    conn.close()
        except Exception:
            pass
    return res


def update_auto_credit_limits(
    data_dir: str,
    *,
    max_tx_egp: Any,
    max_daily_egp: Optional[Any] = None,
    global_daily_egp: Optional[Any] = None,
    admin_actor: str = "admin",
) -> Dict[str, Any]:
    """Admin-only validated update for internal auto-approval threshold with full audit log."""
    cur = get_auto_credit_limits(data_dir=data_dir)
    tx_p = amount_to_piastres(max_tx_egp)
    day_p = amount_to_piastres(max_daily_egp) if max_daily_egp is not None else cur["max_daily_piastres"]
    glob_p = amount_to_piastres(global_daily_egp) if global_daily_egp is not None else cur["global_daily_piastres"]
    if tx_p < 500 or tx_p > 10000000:
        return {"ok": False, "error": "max_tx_out_of_range"}
    if day_p < tx_p or glob_p < day_p:
        return {"ok": False, "error": "limits_order_invalid"}
    ts = int(time.time())
    db_path = init_db(data_dir)
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            for k, p_val in (
                ("max_tx_piastres", tx_p),
                ("max_daily_piastres", day_p),
                ("global_daily_piastres", glob_p),
            ):
                conn.execute(
                    "INSERT INTO auto_recharge_settings(key, value, updated_by, updated_at) VALUES (?,?,?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_by=excluded.updated_by, updated_at=excluded.updated_at",
                    (k, f"{p_val / 100.0:.2f}", str(admin_actor or "admin")[:64], ts),
                )
            conn.execute(
                "INSERT INTO security_events(event_type, severity, actor, detail, created_at) VALUES (?,?,?,?,?)",
                ("auto_credit_limits_updated", "high", str(admin_actor or "admin")[:64],
                 f"max_tx={tx_p/100:.2f} max_daily={day_p/100:.2f} global_daily={glob_p/100:.2f}", ts),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
    return {
        "ok": True,
        "max_tx_egp": round(tx_p / 100.0, 2),
        "max_daily_egp": round(day_p / 100.0, 2),
        "global_daily_egp": round(glob_p / 100.0, 2),
    }


def is_runtime_kill_switch_paused(data_dir: str) -> bool:
    """Instant runtime emergency stop persisted in SQLite (no bot restart required)."""
    if not data_dir:
        return False
    db_path = _ledger_path(data_dir)
    if not db_path.exists():
        return False
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            row = conn.execute(
                "SELECT value FROM auto_recharge_settings WHERE key='auto_credit_runtime_paused'"
            ).fetchone()
            return bool(row and str(row["value"]).strip() in ("1", "true", "yes"))
        except Exception:
            return False
        finally:
            conn.close()


def set_runtime_kill_switch(data_dir: str, paused: bool, *, admin_actor: str = "admin") -> Dict[str, Any]:
    ts = int(time.time())
    db_path = init_db(data_dir)
    val = "1" if paused else "0"
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT INTO auto_recharge_settings(key, value, updated_by, updated_at) VALUES (?,?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_by=excluded.updated_by, updated_at=excluded.updated_at",
                ("auto_credit_runtime_paused", val, str(admin_actor or "admin")[:64], ts),
            )
            conn.execute(
                "INSERT INTO security_events(event_type, severity, actor, detail, created_at) VALUES (?,?,?,?,?)",
                ("runtime_kill_switch_paused" if paused else "runtime_kill_switch_resumed", "high",
                 str(admin_actor or "admin")[:64], f"paused={val}", ts),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
    return {"ok": True, "runtime_paused": bool(paused), "updated_at": ts}


def record_security_event(data_dir: str, event_type: str, *, severity: str = "medium", actor: str = "", detail: str = "") -> None:
    try:
        db_path = init_db(data_dir)
        with _lock_for(str(db_path)):
            conn = _connect(db_path)
            try:
                conn.execute(
                    "INSERT INTO security_events(event_type, severity, actor, detail, created_at) VALUES (?,?,?,?,?)",
                    (_sanitize_reason(event_type)[:64], str(severity or "medium")[:16], _sanitize_reason(actor)[:64], _sanitize_reason(detail), int(time.time())),
                )
            finally:
                conn.close()
    except Exception:
        pass


def get_security_overview(data_dir: str, *, gateway_connected: bool = False, failed_logins: int = 0) -> Dict[str, Any]:
    db_path = init_db(data_dir)
    lim = get_auto_credit_limits(data_dir=data_dir)
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            dup_cnt = int((conn.execute("SELECT COUNT(*) AS n FROM payment_lifecycle_log WHERE reason='duplicate_credit_prevented'").fetchone() or {"n": 0})["n"])
            susp_cnt = int((conn.execute("SELECT COUNT(*) AS n FROM payment_lifecycle WHERE state='REVIEW_REQUIRED' AND reason IN ('untrusted_sms_origin_or_sim','wrong_receiving_wallet','amount_mismatch','ambiguous_multiple_customers','exceeds_per_tx_limit','exceeds_customer_daily_limit','exceeds_global_daily_limit','split_limit_detected')").fetchone() or {"n": 0})["n"])
            rej_cnt = int((conn.execute("SELECT COUNT(*) AS n FROM payment_lifecycle WHERE state='REJECTED'").fetchone() or {"n": 0})["n"])
            pend_adm = int((conn.execute("SELECT COUNT(*) AS n FROM payment_lifecycle WHERE state='REVIEW_REQUIRED'").fetchone() or {"n": 0})["n"])
            sec_rows = [dict(r) for r in conn.execute("SELECT event_type, severity, actor, detail, created_at FROM security_events ORDER BY id DESC LIMIT 30").fetchall()]
            return {
                "ok": True,
                "gateway_connected": bool(gateway_connected),
                "auto_credit_enabled": is_production_auto_credit_enabled(),
                "runtime_paused": is_runtime_kill_switch_paused(data_dir),
                "internal_max_tx_egp": round(lim["max_tx_piastres"] / 100.0, 2),
                "internal_max_daily_egp": round(lim["max_daily_piastres"] / 100.0, 2),
                "internal_global_daily_egp": round(lim["global_daily_piastres"] / 100.0, 2),
                "suspicious_count": susp_cnt,
                "duplicate_count": dup_cnt,
                "rejected_count": rej_cnt,
                "pending_manual_approvals": pend_adm,
                "failed_admin_logins": int(failed_logins or 0),
                "security_events": sec_rows,
            }
        finally:
            conn.close()


def get_request_amount_limits(environ: Optional[Dict[str, str]] = None) -> Tuple[float, float]:
    """Configurable min/max customer recharge REQUEST amounts, independent of auto-credit risk caps."""
    env = os.environ if environ is None else environ
    def _parse_egp(name: str, default_val: float) -> float:
        try:
            v = float(str(env.get(name, default_val)).strip())
            return v if v > 0 else float(default_val)
        except (TypeError, ValueError):
            return float(default_val)
    lo = _parse_egp(REQ_MIN_EGP_ENV, DEFAULT_REQ_MIN_EGP)
    hi = _parse_egp(REQ_MAX_EGP_ENV, DEFAULT_REQ_MAX_EGP)
    return (lo, max(lo, hi))


def _ledger_path(data_dir: str) -> Path:
    base = Path(data_dir or ".")
    base.mkdir(parents=True, exist_ok=True)
    return base / LEDGER_FILENAME


def _connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=30.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=15000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(data_dir: str) -> Path:
    db_path = _ledger_path(data_dir)
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS payment_lifecycle (
                    req_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    state TEXT NOT NULL,
                    provider TEXT NOT NULL DEFAULT '',
                    account TEXT NOT NULL DEFAULT '',
                    sender TEXT NOT NULL DEFAULT '',
                    ref TEXT NOT NULL DEFAULT '',
                    amount_piastres INTEGER NOT NULL DEFAULT 0,
                    event_id TEXT NOT NULL DEFAULT '',
                    credit_key TEXT NOT NULL DEFAULT '',
                    reason TEXT NOT NULL DEFAULT '',
                    mode TEXT NOT NULL DEFAULT 'sandbox',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL,
                    credited_at INTEGER,
                    notified_at INTEGER
                );
                CREATE INDEX IF NOT EXISTS idx_lifecycle_state ON payment_lifecycle(state, updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_lifecycle_user ON payment_lifecycle(user_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS payment_lifecycle_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    req_id TEXT NOT NULL,
                    from_state TEXT NOT NULL,
                    to_state TEXT NOT NULL,
                    reason TEXT NOT NULL DEFAULT '',
                    event_id TEXT NOT NULL DEFAULT '',
                    actor TEXT NOT NULL DEFAULT 'engine',
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_lifecycle_log_req ON payment_lifecycle_log(req_id, id DESC);

                CREATE TABLE IF NOT EXISTS verified_credit_ledger (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    credit_key TEXT NOT NULL UNIQUE,
                    provider_ref_key TEXT NOT NULL UNIQUE,
                    event_id TEXT NOT NULL UNIQUE,
                    req_id TEXT NOT NULL UNIQUE,
                    user_id TEXT NOT NULL,
                    amount_piastres INTEGER NOT NULL,
                    mode TEXT NOT NULL,
                    balance_after REAL NOT NULL DEFAULT 0,
                    tx_id TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sandbox_demo_balances (
                    user_id TEXT PRIMARY KEY,
                    balance_piastres INTEGER NOT NULL DEFAULT 0,
                    updated_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS receipt_evidence (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    req_id TEXT NOT NULL,
                    user_id TEXT NOT NULL DEFAULT '',
                    provider TEXT NOT NULL DEFAULT '',
                    amount_piastres INTEGER NOT NULL DEFAULT 0,
                    sender_name TEXT NOT NULL DEFAULT '',
                    sender_phone TEXT NOT NULL DEFAULT '',
                    receiving_account TEXT NOT NULL DEFAULT '',
                    tx_ref TEXT NOT NULL DEFAULT '',
                    receipt_hash TEXT NOT NULL DEFAULT '',
                    datetime_str TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'supplementary_only',
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_receipt_req ON receipt_evidence(req_id, id DESC);
                CREATE INDEX IF NOT EXISTS idx_receipt_ref ON receipt_evidence(tx_ref);

                CREATE TABLE IF NOT EXISTS auto_recharge_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_by TEXT NOT NULL DEFAULT 'system',
                    updated_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS security_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL DEFAULT 'medium',
                    actor TEXT NOT NULL DEFAULT '',
                    detail TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_sec_events_ts ON security_events(created_at DESC);

                CREATE TABLE IF NOT EXISTS receipt_fingerprints (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    req_id TEXT NOT NULL,
                    user_id TEXT NOT NULL DEFAULT '',
                    file_unique_id TEXT NOT NULL DEFAULT '',
                    sha256 TEXT NOT NULL DEFAULT '',
                    dhash TEXT NOT NULL DEFAULT '',
                    tx_ref TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rfp_fuid ON receipt_fingerprints(file_unique_id);
                CREATE INDEX IF NOT EXISTS idx_rfp_sha ON receipt_fingerprints(sha256);
                CREATE INDEX IF NOT EXISTS idx_rfp_ref ON receipt_fingerprints(tx_ref);

                CREATE TABLE IF NOT EXISTS notification_outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    dedup_key TEXT NOT NULL UNIQUE,
                    req_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    message TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL,
                    sent_at INTEGER
                );
                CREATE INDEX IF NOT EXISTS idx_outbox_status ON notification_outbox(status, id ASC);

                CREATE TABLE IF NOT EXISTS admin_approval_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    req_id TEXT NOT NULL,
                    chat_id TEXT NOT NULL,
                    message_id INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at INTEGER NOT NULL,
                    cleaned_at INTEGER,
                    UNIQUE(req_id, chat_id, message_id)
                );
                CREATE INDEX IF NOT EXISTS idx_aam_req ON admin_approval_messages(req_id, status);
                """
            )
        finally:
            conn.close()
    return db_path


def _fmt_egp(val: Any) -> str:
    try:
        dec = Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if dec == int(dec):
            return str(int(dec))
        return f"{dec:.2f}".rstrip("0").rstrip(".")
    except (InvalidOperation, ValueError, TypeError):
        return "0"


def cairo_day_start_ts(now_ts: Optional[int] = None) -> int:
    """Return UTC epoch timestamp of 00:00:00 Africa/Cairo for the given instant."""
    from datetime import datetime, timezone
    ts = int(time.time() if now_ts is None else now_ts)
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo("Africa/Cairo")
        dt = datetime.fromtimestamp(ts, tz=tz)
        midnight = dt.replace(hour=0, minute=0, second=0, microsecond=0)
        return int(midnight.timestamp())
    except Exception:
        # Egypt fallback (UTC+2) if tzdata is absent in minimal container
        utc = datetime.fromtimestamp(ts, tz=timezone.utc)
        local_day_start = utc.replace(hour=0, minute=0, second=0, microsecond=0)
        return int(local_day_start.timestamp()) - 7200


def compute_image_dhash(image_bytes: bytes) -> str:
    """Compute 64-bit grayscale difference hash (16 hex chars) for resized/cropped dup detection."""
    if not image_bytes:
        return ""
    try:
        import io
        from PIL import Image
        from smart_core.media_security import open_safe_raster
        with open_safe_raster(image_bytes) as im:
            im = im.convert("L").resize((9, 8))
            pixels = list(im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata())
        bits = 0
        for row in range(8):
            off = row * 9
            for col in range(8):
                bits = (bits << 1) | (1 if pixels[off + col] > pixels[off + col + 1] else 0)
        return f"{bits:016x}"
    except Exception:
        return ""


def hamming_distance_hex(h1: str, h2: str) -> int:
    if not h1 or not h2 or len(h1) != len(h2):
        return 999
    try:
        return (int(h1, 16) ^ int(h2, 16)).bit_count()
    except Exception:
        return 999


def register_receipt_fingerprint(
    data_dir: str,
    req_id: str,
    *,
    user_id: str = "",
    file_unique_id: str = "",
    sha256_hex: str = "",
    dhash_hex: str = "",
    tx_ref: str = "",
    status: str = "pending",
    now_ts: Optional[int] = None,
) -> None:
    db_path = init_db(data_dir)
    ts = int(time.time() if now_ts is None else now_ts)
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            conn.execute(
                """INSERT INTO receipt_fingerprints(
                    req_id, user_id, file_unique_id, sha256, dhash, tx_ref, status, created_at
                ) VALUES (?,?,?,?,?,?,?,?)""",
                (
                    str(req_id).strip(),
                    str(user_id).strip(),
                    str(file_unique_id).strip(),
                    str(sha256_hex).strip().lower(),
                    str(dhash_hex).strip().lower(),
                    str(tx_ref).strip().lower(),
                    str(status or "pending").strip(),
                    ts,
                ),
            )
            conn.commit()
        finally:
            conn.close()


def mark_receipt_fingerprint_status(data_dir: str, req_id: str, status: str) -> None:
    if not req_id:
        return
    db_path = init_db(data_dir)
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            conn.execute(
                "UPDATE receipt_fingerprints SET status=? WHERE req_id=?",
                (str(status).strip(), str(req_id).strip()),
            )
            conn.commit()
        finally:
            conn.close()


def find_duplicate_fingerprint(
    data_dir: str,
    *,
    file_unique_id: str = "",
    sha256_hex: str = "",
    dhash_hex: str = "",
    tx_ref: str = "",
    hamming_threshold: int = 6,
    exclude_req_id: str = "",
) -> Optional[Dict[str, Any]]:
    """Detect repeated, renamed, resized, cropped, or cross-customer duplicate receipts.

    NOTE: Supplementary duplicate-detection signal only — NEVER financial proof.
    Never exposes another customer's identity in customer-facing replies.
    """
    db_path = init_db(data_dir)
    fuid = str(file_unique_id or "").strip()
    sha = str(sha256_hex or "").strip().lower()
    dh = str(dhash_hex or "").strip().lower()
    ref_l = str(tx_ref or "").strip().lower()
    exclude = str(exclude_req_id or "").strip()
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            if fuid:
                row = conn.execute(
                    "SELECT req_id, user_id, status, 'file_unique_id' AS match_kind FROM receipt_fingerprints WHERE file_unique_id=? AND (?='' OR req_id<>?) ORDER BY id DESC LIMIT 1",
                    (fuid, exclude, exclude),
                ).fetchone()
                if row:
                    return dict(row)
            if sha:
                row = conn.execute(
                    "SELECT req_id, user_id, status, 'sha256' AS match_kind FROM receipt_fingerprints WHERE sha256=? AND (?='' OR req_id<>?) ORDER BY id DESC LIMIT 1",
                    (sha, exclude, exclude),
                ).fetchone()
                if row:
                    return dict(row)
            if ref_l and len(ref_l) >= 5:
                row = conn.execute(
                    "SELECT req_id, user_id, status, 'tx_ref' AS match_kind FROM receipt_fingerprints WHERE tx_ref=? AND (?='' OR req_id<>?) ORDER BY id DESC LIMIT 1",
                    (ref_l, exclude, exclude),
                ).fetchone()
                if row:
                    return dict(row)
            if dh and len(dh) == 16:
                rows = conn.execute(
                    "SELECT req_id, user_id, status, dhash, tx_ref FROM receipt_fingerprints WHERE dhash<>'' AND (?='' OR req_id<>?) ORDER BY id DESC LIMIT 500",
                    (exclude, exclude),
                ).fetchall()
                for r in rows:
                    if hamming_distance_hex(dh, str(r["dhash"])) <= hamming_threshold:
                        stored_ref = str(r["tx_ref"] or "").strip().lower()
                        # dHash is strictly supplementary: NEVER reject a legitimate independent
                        # transfer that carries a genuinely different transaction reference!
                        if ref_l and len(ref_l) >= 5 and stored_ref and len(stored_ref) >= 5 and ref_l != stored_ref:
                            continue
                        return {
                            "req_id": r["req_id"],
                            "user_id": r["user_id"],
                            "status": r["status"],
                            "match_kind": "perceptual_dhash",
                        }
            return None
        finally:
            conn.close()


def enqueue_notification_once(
    data_dir: str,
    dedup_key: str,
    req_id: str,
    user_id: str,
    message: str,
    now_ts: Optional[int] = None,
) -> bool:
    """Insert a customer notification into durable outbox once; returns False if already queued/sent."""
    db_path = init_db(data_dir)
    ts = int(time.time() if now_ts is None else now_ts)
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            cur = conn.execute(
                """INSERT OR IGNORE INTO notification_outbox(
                    dedup_key, req_id, user_id, message, status, attempts, created_at
                ) VALUES (?,?,?,?, 'pending', 0, ?)""",
                (str(dedup_key), str(req_id), str(user_id), str(message), ts),
            )
            conn.commit()
            return bool(cur.rowcount)
        finally:
            conn.close()


def mark_notification_sent(data_dir: str, dedup_key: str, ok: bool, now_ts: Optional[int] = None) -> None:
    db_path = init_db(data_dir)
    ts = int(time.time() if now_ts is None else now_ts)
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            if ok:
                conn.execute(
                    "UPDATE notification_outbox SET status='sent', attempts=attempts+1, sent_at=? WHERE dedup_key=?",
                    (ts, str(dedup_key)),
                )
            else:
                conn.execute(
                    "UPDATE notification_outbox SET attempts=attempts+1 WHERE dedup_key=?",
                    (str(dedup_key),),
                )
            conn.commit()
        finally:
            conn.close()


def record_admin_approval_message(data_dir: str, req_id: str, chat_id: Any, message_id: int, now_ts: Optional[int] = None) -> None:
    if not req_id or not message_id:
        return
    db_path = init_db(data_dir)
    ts = int(time.time() if now_ts is None else now_ts)
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            conn.execute(
                """INSERT OR IGNORE INTO admin_approval_messages(
                    req_id, chat_id, message_id, status, created_at
                ) VALUES (?,?,?, 'active', ?)""",
                (str(req_id), str(chat_id), int(message_id), ts),
            )
            conn.commit()
        finally:
            conn.close()


def pop_active_admin_approval_messages(data_dir: str, req_id: str, now_ts: Optional[int] = None) -> list:
    if not req_id:
        return []
    db_path = init_db(data_dir)
    ts = int(time.time() if now_ts is None else now_ts)
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            rows = conn.execute(
                "SELECT chat_id, message_id FROM admin_approval_messages WHERE req_id=? AND status='active'",
                (str(req_id),),
            ).fetchall()
            if rows:
                conn.execute(
                    "UPDATE admin_approval_messages SET status='cleaned', cleaned_at=? WHERE req_id=? AND status='active'",
                    (ts, str(req_id)),
                )
                conn.commit()
            return [(r["chat_id"], int(r["message_id"])) for r in rows]
        finally:
            conn.close()


def format_recharge_success_message(
    amount_egp: Any,
    balance_egp: Any,
    tx_id: Any = "",
    lang: str = "ar",
) -> str:
    """Clean customer confirmation — intentionally omits internal refs & gateway diagnostics."""
    amt_s = _fmt_egp(amount_egp)
    bal_s = _fmt_egp(balance_egp)
    if str(lang).lower() == "en":
        return (
            f"✅ Balance recharged successfully\n\n"
            f"💰 Amount: {amt_s} EGP\n\n"
            f"💳 Current balance: {bal_s} EGP"
        )
    return (
        f"✅ تم شحن رصيدك بنجاح\n\n"
        f"💰 المبلغ: {amt_s} جنيه\n\n"
        f"💳 رصيدك الحالي: {bal_s} جنيه"
    )


def format_lifecycle_status_message(state: str, req_id: str, reason: str = "", lang: str = "ar") -> str:
    """Customer-friendly non-stuck status message for every lifecycle state."""
    st = str(state or STATE_PENDING).upper()
    if str(lang).lower() == "en":
        mapping_en = {
            STATE_PENDING: f"⏳ Request `{req_id}` registered — waiting for transfer confirmation.",
            STATE_RECEIVED: f"📥 Transfer signal received for `{req_id}` — starting verification.",
            STATE_VERIFYING: f"🔍 Verifying transfer details for `{req_id}`...",
            STATE_VERIFIED: f"✔️ Transfer verified for `{req_id}` — preparing balance credit.",
            STATE_CREDITING: f"💳 Crediting your balance for `{req_id}`...",
            STATE_CREDITED: f"✅ Recharge `{req_id}` completed.",
            STATE_REVIEW_REQUIRED: f"🛡️ Request `{req_id}` requires quick manual review by support.",
            STATE_REJECTED: f"❌ Request `{req_id}` was rejected.",
        }
        return mapping_en.get(st, mapping_en[STATE_PENDING])
    mapping_ar = {
        STATE_PENDING: f"⏳ تم تسجيل طلبك `{req_id}` — في انتظار وصول تأكيد التحويل.",
        STATE_RECEIVED: f"📥 تم رصد إشعار التحويل لطلب `{req_id}` — جاري بدء التحقق.",
        STATE_VERIFYING: f"🔍 جاري التحقق من بيانات التحويل لطلب `{req_id}`...",
        STATE_VERIFIED: f"✔️ تم التحقق من التحويل لطلب `{req_id}` — جاري تجهيز إضافة الرصيد.",
        STATE_CREDITING: f"💳 جاري إضافة الرصيد لحسابك لطلب `{req_id}`...",
        STATE_CREDITED: f"✅ تم شحن رصيدك للطلب `{req_id}` بنجاح.",
        STATE_REVIEW_REQUIRED: f"🛡️ تم استلام طلبك `{req_id}` وتحويله للمراجعة اليدوية السريعة لضمان الأمان.",
        STATE_REJECTED: f"❌ تم رفض الطلب `{req_id}`.",
    }
    return mapping_ar.get(st, mapping_ar[STATE_PENDING])


def normalize_provider(raw: Any) -> str:
    s = str(raw or "").strip().lower()
    if not s:
        return ""
    if any(k in s for k in ("vodafone", "فودافون", "vf")):
        return "vodafone"
    if any(k in s for k in ("orange", "أورنج", "اورنج")):
        return "orange"
    if any(k in s for k in ("etisalat", "e&", "اتصالات")):
        return "etisalat"
    if any(k in s for k in ("we pay", "wepay", "وي باي")) or s == "we":
        return "we"
    if any(k in s for k in ("instapay", "إنستاباي", "انستاباي")):
        return "instapay"
    if any(k in s for k in ("bank", "بنك", "cib", "nbe", "ahly")):
        return "bank"
    return s if s in SUPPORTED_PROVIDERS else ""


# These exact labels are used by the shared PAYMENT_NUMBER wallet checkout.
# Free-form InstaPay labels and explicit direct routes are NOT remapped.
_WALLET_CHECKOUT_LABELS = frozenset({
    "instapay (إنستاباي)", "فودافون كاش / إنستاباي", "فودافون كاش ومحافظ إلكترونية",
})

def safe_timestamp(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError, OverflowError):
        return 0.0

def receiving_provider_for_request(req: Dict[str, Any]) -> str:
    explicit = str(req.get("receiving_provider") or "").strip().lower()
    if explicit:
        return explicit if explicit in SUPPORTED_PROVIDERS else ""
    method = str(req.get("method") or "").strip().lower()
    if method in _WALLET_CHECKOUT_LABELS and not req.get("gateway"):
        return "vodafone"
    return normalize_provider(req.get("provider") or method)

def is_cross_channel_request(req: Dict[str, Any], receiving: str = "") -> bool:
    dest = receiving or receiving_provider_for_request(req)
    method = str(req.get("method") or "").strip().lower()
    sending = normalize_provider(req.get("sending_provider") or method)
    return bool(dest and ((sending and sending != dest) or
        (dest == "vodafone" and method == "فودافون كاش / إنستاباي")))

def cross_channel_sender_phone(req: Dict[str, Any], receiving: str) -> str:
    # Receipt OCR/name/ref fields are never promoted into a verified phone claim.
    raw = req.get("sender_phone_claim")
    if not raw and not (req.get("photo_id") or req.get("file_unique_id") or req.get("img_hash") or req.get("receipt_processing")):
        raw = req.get("phone")
    phone = normalize_sender(receiving, raw)
    return phone if re.fullmatch(r"01[0125]\d{8}", phone or "") else ""

def prepare_owner_self_name_claim(req, owner_id, receiving_phone, receiving_account, now_ts):
    """Only the primary authenticated Telegram owner may use their own registered payer number."""
    owner = str(owner_id or "").strip()
    account = str(receiving_account or "").strip()
    phone = normalize_sender("vodafone", receiving_phone)
    if (not isinstance(req, dict) or not owner.isdigit() or not account
            or not re.fullmatch(r"01[0125][0-9]{8}", phone or "")
            or str(req.get("user_id") or "") != owner or req.get("status") != "pending"
            or req.get("receipt_review_required") or req.get("receipt_processing")
            or req.get("wallet_intent_id") or req.get("wallet_intent_expires")
            or req.get("owner_self_authorized_by") or req.get("receiving_ref")
            or receiving_provider_for_request(req) != "vodafone" or not is_cross_channel_request(req, "vodafone")
            or cross_channel_sender_phone(req, "vodafone")
            or str(req.get("currency") or "EGP").upper() != "EGP"
            or amount_to_piastres(req.get("amount_egp")) < 500):
        return None
    try:
        proof_at = int(float(req.get("time") or 0))
        checkout_at = int(float(req.get("owner_self_checkout_at") or 0))
    except (ValueError, TypeError, OverflowError):
        return None
    if not 0 <= now_ts - proof_at <= 900:
        return None
    if checkout_at and not (checkout_at <= proof_at <= checkout_at + 900):
        return None
    if req.get("photo_id") or req.get("img_hash") or req.get("file_unique_id"):
        if req.get("owner_self_photo_fields_ok") is not True:
            return None
        name = str(req.get("sender_name") or "").strip()
    else:
        name = str(req.get("sender_phone_claim") or req.get("phone") or "").strip()
    if len(name) > 120 or not supplementary_name_match(name, name):
        return None
    # A unique signed Worker event still has to match the independently known
    # payer phone, name, amount, canonical reference and bounded time window.
    return {**req,"phone":phone,"sender_phone_claim":phone,"sender_name_claim":name,
            "receiving_account":account,"owner_self_authorized_by":owner,
            "owner_self_auto_name":True,"owner_self_proof_at":proof_at,
            "owner_self_window_start":checkout_at or max(0,proof_at-120),
            "owner_self_window_end":checkout_at+900 if checkout_at else proof_at+120}


def owner_self_recharge_allowed(req, candidate, owner_id, receiving_phone, receiving_account):
    """Primary-owner exact receiving-reference claim; never a general self-phone bypass."""
    owner = str(owner_id or "").strip()
    dest = str(receiving_account or "").strip()
    if not isinstance(req, dict) or not isinstance(candidate, dict) or not owner.isdigit() or not dest:
        return False
    if (str(req.get("user_id") or "") != owner or str(req.get("owner_self_authorized_by") or "") != owner
            or str(candidate.get("customer") or "") != owner or req.get("status") != "pending"
            or req.get("receipt_review_required") or req.get("wallet_intent_id")
            or receiving_provider_for_request(req) != "vodafone" or not is_cross_channel_request(req, "vodafone")
            or str(req.get("receiving_account") or "") != dest):
        return False
    ref = str(candidate.get("ref") or "")
    pinned_ref = str(req.get("receiving_ref") or req.get("owner_self_matched_ref") or "")
    phone = normalize_sender("vodafone", receiving_phone)
    if not re.fullmatch(r"[0-9]{12}", ref) or not re.fullmatch(r"01[0125][0-9]{8}", phone or ""):
        return False
    if pinned_ref:
        if pinned_ref != ref:
            return False
    elif req.get("owner_self_auto_name") is True:
        try:
            lo=int(req.get("owner_self_window_start") or 0)
            hi=int(req.get("owner_self_window_end") or 0)
            occurred=int(candidate.get("occurred") or 0)
        except (ValueError,TypeError,OverflowError):
            return False
        if not (0 < lo <= occurred <= hi and 0 <= hi-lo <= 900):
            return False
    else:
        return False
    if (candidate.get("source") != "sms"
            or candidate.get("device_source_allowed") is not True
            or normalize_provider(candidate.get("provider")) != "vodafone"
            or str(candidate.get("account") or "") != dest or not candidate.get("event_id")
            or not candidate.get("device") or cross_channel_sender_phone(req, "vodafone") != phone
            or normalize_sender("vodafone", candidate.get("sender")) != phone
            or amount_to_piastres(req.get("amount_egp")) != _candidate_amount_piastres(candidate)):
        return False
    # A registered name is supplementary to the exact receiving reference and authenticated owner.
    return supplementary_name_match(req.get("sender_name_claim"), candidate.get("sender_name"))


def receiving_reference_for_request(req: Dict[str, Any], receiving: str) -> str:
    if is_cross_channel_request(req, receiving):
        return str(req.get("receiving_ref") or "").strip()
    return str(req.get("receiving_ref") or req.get("ref") or req.get("tx_ref") or "").strip()

def normalize_arabic_name(raw: Any) -> str:
    """Normalize Arabic and English names for InstaPay matching (never sole proof)."""
    s = unicodedata.normalize("NFC", str(raw or "")).strip()
    if not s:
        return ""
    # Remove Arabic diacritics (tashkeel) and tatweel
    s = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", s)
    # Unify Arabic letter variants
    s = (
        s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
         .replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    )
    return re.sub(r"\s+", " ", s).strip().lower()


def supplementary_name_match(left: Any, right: Any) -> bool:
    """Review hint only: normalized/partial names, never financial authorization."""
    translit = dict(zip("ابتثجحخدذرزسشصضطظعغفقكلمنهوي", (
        "a","b","t","th","g","h","kh","d","z","r","z","s","sh","s","d","t","z",
        "a","gh","f","k","k","l","m","n","h","w","y")))
    def tokens(value):
        normalized = normalize_arabic_name(value)
        if not normalized or any(ch.isdigit() for ch in normalized) or "@" in normalized:
            return set()
        words = re.findall(r"[^\W\d_]+", normalized, flags=re.UNICODE)
        result = set()
        for word in words:
            latin = "".join(translit.get(ch, ch) for ch in word)
            latin = re.sub(r"^(?:el|al)(?=.{3,})", "", latin)
            consonants = re.sub(r"[aeiouy]", "", latin)
            consonants = re.sub(r"(.)\1+", r"\1", consonants)
            if len(consonants) >= 2:
                result.add(consonants)
        return result
    a, b = tokens(left), tokens(right)
    # At least two distinct matching tokens, and one name is a subset of the other.
    return len(a & b) >= 2 and (a <= b or b <= a)

def normalize_sender(provider: str, raw: Any) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    # Convert Arabic-Indic digits to ASCII
    s = s.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    if provider == "instapay":
        return normalize_arabic_name(s)
    compact = re.sub(r"[\s\-()]", "", s)
    m = _EG_PHONE_RE.fullmatch(compact)
    if m:
        return "0" + m.group(1)
    return compact.lower()


def extract_receipt_fields(raw_text: Any) -> Dict[str, Any]:
    """Parse Arabic/English payment receipt OCR text into structured supplementary fields.

    SECURITY: Extracted receipt fields are SUPPLEMENTARY EVIDENCE ONLY and must
    NEVER trigger a financial credit on their own.
    """
    raw = str(raw_text or "").strip()
    if not raw:
        return {"valid": False, "provider": "", "amount_egp": 0.0, "amount_piastres": 0, "sender_name": "", "sender_phone": "", "receiving_account": "", "transaction_ref": "", "datetime_str": "", "status": "empty"}
    text = raw.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,"))
    low = text.lower()
    provider = normalize_provider(text)
    if not provider:
        if any(k in low for k in ("instapay", "ipn", "إنستاباي", "انستاباي")):
            provider = "instapay"
        elif any(k in low for k in ("vodafone", "vf-cash", "فودافون")):
            provider = "vodafone"
        elif any(k in low for k in ("orange", "أورنج", "اورنج")):
            provider = "orange"
        elif any(k in low for k in ("etisalat", "e&", "اتصالات")):
            provider = "etisalat"
        elif any(k in low for k in ("we pay", "wepay", "وي باي")):
            provider = "we"
        elif any(k in low for k in ("bank", "بنك", "cib", "nbe", "banque")):
            provider = "bank"

    amt_m = re.search(r"(?:amount|المبلغ|مبلغ|قيمة)?\s*[:#]?\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?|[0-9]+(?:\.[0-9]{1,2})?)\s*(?:egp|le|l\.e\.?|جنيه|ج\.م|جم)", text, re.I)
    amt_str = amt_m.group(1).replace(",", "") if amt_m else ""
    amt_p = amount_to_piastres(amt_str) if amt_str else 0

    ref_m = re.search(r"(?:رقم\s*العملية|الرقم\s*المرجعي|رقم\s*المرجع|transaction\s*(?:id|ref(?:erence)?)|reference\s*(?:id|no|number)?|ref\s*(?:id|no)?)\s*[:#]?\s*([A-Za-z0-9_-]{5,80})", text, re.I)
    tx_ref = ref_m.group(1).strip() if ref_m else ""

    phone_m = re.search(r"(?:\+?20|0020)?(01[0125]\d{8})", re.sub(r"[\s\-]", "", text))
    sender_phone = phone_m.group(1) if phone_m else ""

    name_m = re.search(r"(?:from|sender|المرسل|اسم\s*المرسل|من)\s*[:：]?\s*([\u0600-\u06FFA-Za-z]+(?:[ '\-][\u0600-\u06FFA-Za-z]+){1,5})", text, re.I)
    sender_name = normalize_arabic_name(name_m.group(1)) if name_m else ""

    recv_m = re.search(r"(?:to|recipient|account|إلى|الى|المستلم|حساب\s*الاستلام)\s*[:：]?\s*([A-Za-z0-9_@.\-+]{3,80})", text, re.I)
    receiving_account = recv_m.group(1).strip() if recv_m else ""

    dt_m = re.search(r"(\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}(?:\s+\d{1,2}:\d{2})?)", text)
    dt_str = dt_m.group(1).strip() if dt_m else ""

    status = "unknown"
    if any(k in low for k in ("success", "successful", "completed", "ناجحة", "بنجاح", "تم بنجاح", "مكتملة", "تمت العملية", "تم استلام")):
        status = "successful"
    elif any(k in low for k in ("failed", "declined", "rejected", "فشل", "فشلت", "مرفوضة")):
        status = "failed"
    elif any(k in low for k in ("pending", "processing", "قيد التنفيذ", "معلقة")):
        status = "pending"

    return {
        "valid": bool(amt_p > 0 or tx_ref),
        "provider": provider,
        "amount_egp": round(amt_p / 100.0, 2),
        "amount_piastres": amt_p,
        "sender_name": sender_name,
        "sender_phone": sender_phone,
        "receiving_account": receiving_account,
        "transaction_ref": tx_ref,
        "datetime_str": dt_str,
        "status": status,
        "evidence_only": True,
    }


def attach_receipt_evidence(
    data_dir: str,
    req_id: str,
    receipt_fields: Dict[str, Any],
    *,
    user_id: str = "",
    raw_bytes: bytes = b"",
    now_ts: Optional[int] = None,
) -> Dict[str, Any]:
    """Store supplementary OCR receipt evidence (NEVER triggers credit on its own)."""
    ts = int(time.time() if now_ts is None else now_ts)
    db_path = init_db(data_dir)
    rf = dict(receipt_fields or {})
    r_hash = hashlib.sha256(raw_bytes or f"{rf.get('provider')}|{rf.get('transaction_ref')}|{rf.get('amount_piastres')}".encode("utf-8")).hexdigest()[:32]
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            dup = conn.execute("SELECT id, req_id FROM receipt_evidence WHERE receipt_hash=? OR (?<>'' AND UPPER(tx_ref)=UPPER(?)) LIMIT 1", (r_hash, str(rf.get("transaction_ref") or ""), str(rf.get("transaction_ref") or ""))).fetchone()
            if dup is not None:
                return {"ok": False, "duplicate": True, "existing_req_id": str(dup["req_id"]), "credited": False}
            conn.execute(
                """INSERT INTO receipt_evidence(
                    req_id, user_id, provider, amount_piastres, sender_name, sender_phone,
                    receiving_account, tx_ref, receipt_hash, datetime_str, status, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    str(req_id), str(user_id), str(rf.get("provider") or ""),
                    int(rf.get("amount_piastres") or 0), _mask_sender(str(rf.get("sender_name") or "")),
                    _mask_sender(str(rf.get("sender_phone") or "")), str(rf.get("receiving_account") or ""),
                    str(rf.get("transaction_ref") or ""), r_hash, str(rf.get("datetime_str") or ""),
                    "supplementary_only", ts,
                ),
            )
            return {"ok": True, "duplicate": False, "credited": False, "evidence_only": True, "receipt_hash": r_hash}
        finally:
            conn.close()


def amount_to_piastres(value: Any) -> int:
    try:
        dec = Decimal(str(value).strip())
        if not dec.is_finite() or dec <= 0:
            return 0
        return int((dec * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError, TypeError):
        return 0


def _sanitize_reason(reason: Any) -> str:
    s = str(reason or "").strip()
    # Keep short safe codes only; never leak secrets/tokens
    if len(s) > 160:
        s = s[:160]
    s = re.sub(r"(?i)(bearer\s+\S+|sk_[A-Za-z0-9_-]+|key[=:]\S+)", "[REDACTED]", s)
    return s


def _mask_sender(sender: str) -> str:
    s = str(sender or "").strip()
    if not s:
        return ""
    if len(s) <= 4:
        return "***"
    if s.isdigit() and len(s) >= 10:
        return s[:3] + "****" + s[-3:]
    return s[:2] + "***" + s[-2:]


def _write_transition(
    conn: sqlite3.Connection,
    req_id: str,
    to_state: str,
    *,
    user_id: str = "",
    provider: str = "",
    account: str = "",
    sender: str = "",
    ref: str = "",
    amount_piastres: int = 0,
    event_id: str = "",
    credit_key: str = "",
    reason: str = "",
    mode: str = "sandbox",
    actor: str = "engine",
    now_ts: Optional[int] = None,
) -> Tuple[bool, str]:
    ts = int(time.time() if now_ts is None else now_ts)
    if to_state not in ALL_STATES:
        raise ValueError(f"Invalid lifecycle state: {to_state}")
    row = conn.execute("SELECT state, attempts FROM payment_lifecycle WHERE req_id=?", (req_id,)).fetchone()
    if row is None:
        from_state = STATE_PENDING
        conn.execute(
            """INSERT INTO payment_lifecycle(
                req_id, user_id, state, provider, account, sender, ref,
                amount_piastres, event_id, credit_key, reason, mode, attempts,
                created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                req_id, str(user_id), to_state, provider, account, _mask_sender(sender),
                ref, int(amount_piastres), event_id, credit_key, _sanitize_reason(reason),
                mode, 0, ts, ts,
            ),
        )
    else:
        from_state = str(row["state"])
        if to_state not in ALLOWED_TRANSITIONS.get(from_state, frozenset()):
            return False, from_state
        # Prevent rewriting a CREDITED record to anything else
        if from_state == STATE_CREDITED and to_state != STATE_CREDITED:
            return False, from_state
        conn.execute(
            """UPDATE payment_lifecycle
               SET state=?, provider=CASE WHEN ?!='' THEN ? ELSE provider END,
                   account=CASE WHEN ?!='' THEN ? ELSE account END,
                   sender=CASE WHEN ?!='' THEN ? ELSE sender END,
                   ref=CASE WHEN ?!='' THEN ? ELSE ref END,
                   amount_piastres=CASE WHEN ?>0 THEN ? ELSE amount_piastres END,
                   event_id=CASE WHEN ?!='' THEN ? ELSE event_id END,
                   credit_key=CASE WHEN ?!='' THEN ? ELSE credit_key END,
                   reason=?, mode=?, updated_at=?
               WHERE req_id=?""",
            (
                to_state,
                provider, provider,
                account, account,
                _mask_sender(sender), _mask_sender(sender),
                ref, ref,
                int(amount_piastres), int(amount_piastres),
                event_id, event_id,
                credit_key, credit_key,
                _sanitize_reason(reason), mode, ts, req_id,
            ),
        )
    if row is None or from_state != to_state or reason:
        conn.execute(
            """INSERT INTO payment_lifecycle_log(
                req_id, from_state, to_state, reason, event_id, actor, created_at
            ) VALUES (?,?,?,?,?,?,?)""",
            (req_id, from_state, to_state, _sanitize_reason(reason), event_id, actor, ts),
        )
    return True, to_state


def register_pending_request(
    data_dir: str,
    req_id: str,
    user_id: str,
    *,
    method: str = "",
    account: str = "",
    sender: str = "",
    ref: str = "",
    amount_egp: Any = 0,
    mode: str = "sandbox",
    now_ts: Optional[int] = None,
) -> Dict[str, Any]:
    db_path = init_db(data_dir)
    provider = normalize_provider(method)
    amt_p = amount_to_piastres(amount_egp)
    norm_s = normalize_sender(provider, sender)
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute("SELECT state FROM payment_lifecycle WHERE req_id=?", (str(req_id),)).fetchone()
            if existing is None:
                _write_transition(
                    conn, str(req_id), STATE_PENDING,
                    user_id=str(user_id), provider=provider, account=str(account or ""),
                    sender=norm_s, ref=str(ref or "").strip(), amount_piastres=amt_p,
                    reason="request_registered", mode=mode, actor="bot", now_ts=now_ts,
                )
            conn.execute("COMMIT")
            return get_request_lifecycle(data_dir, req_id) or {}
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()


def transition_request_state(
    data_dir: str,
    req_id: str,
    to_state: str,
    *,
    reason: str = "",
    event_id: str = "",
    actor: str = "engine",
    now_ts: Optional[int] = None,
) -> Tuple[bool, str]:
    db_path = init_db(data_dir)
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            ok, st = _write_transition(
                conn, str(req_id), to_state,
                event_id=event_id, reason=reason, actor=actor, now_ts=now_ts,
            )
            conn.execute("COMMIT")
            return ok, st
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()


def get_request_lifecycle(data_dir: str, req_id: str) -> Optional[Dict[str, Any]]:
    db_path = init_db(data_dir)
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            row = conn.execute("SELECT * FROM payment_lifecycle WHERE req_id=?", (str(req_id),)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def get_sandbox_balance_egp(data_dir: str, user_id: str) -> float:
    db_path = init_db(data_dir)
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            row = conn.execute(
                "SELECT balance_piastres FROM sandbox_demo_balances WHERE user_id=?",
                (str(user_id),),
            ).fetchone()
            return round((int(row["balance_piastres"]) if row else 0) / 100.0, 2)
        finally:
            conn.close()


def _provider_ref_key(provider: str, account: str, ref: str) -> str:
    raw = f"{provider.lower()}|{account.lower()}|{ref.strip().upper()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:40]


def _make_credit_key(mode: str, provider_ref_key: str, req_id: str) -> str:
    raw = f"{mode}|{provider_ref_key}|{req_id}"
    return "cr_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _candidate_amount_piastres(candidate: Dict[str, Any]) -> int:
    if "amount" in candidate and isinstance(candidate["amount"], int) and not isinstance(candidate["amount"], bool):
        return candidate["amount"] if candidate["amount"] > 0 else 0
    if "amount_piastres" in candidate:
        try:
            v = int(candidate["amount_piastres"])
            return v if v > 0 else 0
        except (TypeError, ValueError):
            return 0
    return amount_to_piastres(candidate.get("amount_egp"))


def _validate_candidate_evidence(
    candidate: Dict[str, Any],
    *,
    wallet_allowlist: Optional[Iterable[str]] = None,
    now_ts: int,
) -> Tuple[bool, str, Dict[str, Any]]:
    """Validate all non-order security properties of a gateway candidate event."""
    source = str(candidate.get("source") or "sms").strip().lower()
    if source in BLOCKED_EVIDENCE_SOURCES or source not in TRUSTED_EVENT_SOURCES:
        return False, f"untrusted_source:{source or 'empty'}", {}

    event_id = str(candidate.get("event_id") or candidate.get("id") or "").strip()
    if not event_id:
        return False, "missing_event_id", {}

    device = str(candidate.get("device") or "").strip()
    if not device:
        return False, "unauthenticated_device", {}

    if candidate.get("device_source_allowed") is not True:
        return False, "untrusted_sms_origin_or_sim", {}

    provider = normalize_provider(candidate.get("provider"))
    if provider not in SUPPORTED_PROVIDERS:
        return False, f"unsupported_provider:{candidate.get('provider') or 'empty'}", {}

    account = str(candidate.get("account") or "").strip()
    if not account:
        return False, "missing_receiving_wallet", {}
    if wallet_allowlist is not None:
        allowed_set = {str(w).strip().lower() for w in wallet_allowlist if str(w).strip()}
        if allowed_set and account.lower() not in allowed_set:
            return False, "wrong_receiving_wallet", {}

    ref = str(candidate.get("ref") or "").strip()
    if not _REF_RE.fullmatch(ref):
        return False, "invalid_transaction_ref", {}

    sender = normalize_sender(provider, candidate.get("sender"))
    if not sender:
        return False, "invalid_sender", {}

    amount_p = _candidate_amount_piastres(candidate)
    if amount_p <= 0:
        return False, "invalid_amount", {}

    try:
        occurred = int(candidate.get("occurred") or 0)
    except (TypeError, ValueError):
        occurred = 0
    if occurred <= 0 or occurred > now_ts + 300 or occurred < now_ts - 86400 * 7:
        return False, "invalid_timestamp", {}

    return True, "ok", {
        "event_id": event_id,
        "device": device,
        "source": source,
        "provider": provider,
        "account": account,
        "ref": ref,
        "sender": sender,
        "amount_piastres": amount_p,
        "occurred": occurred,
        "provider_ref_key": _provider_ref_key(provider, account, ref),
    }


def wallet_intent_credit_enabled(environ: Optional[Dict[str, str]] = None) -> bool:
    env = os.environ if environ is None else environ
    return str(env.get("AUTO_CREDIT_WALLET_INTENT_ENABLED") or "").strip() == "1"


def _match_wallet_intent_candidate(norm, candidate, pending_requests, now_ts):
    """Match a Worker-issued exclusive prepayment amount, never a name-only claim.

    All fields are from the trusted receiving event and immutable server-issued
    reservation, cross-checked against the customer-owned pending request. Names
    (including normalized partial/transliterated matches) are supplemental only.
    """
    rid = str(candidate.get("external_id") or "").strip()
    intent_id = str(candidate.get("wallet_intent_id") or "").strip()
    req = (pending_requests or {}).get(rid)
    if not isinstance(req, dict) or not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", intent_id):
        return [], "missing_wallet_intent"
    if req.get("wallet_intent_id") != intent_id or str(candidate.get("customer") or "") != str(req.get("user_id") or ""):
        return [], "wallet_intent_identity_mismatch"
    if req.get("status") != "pending" or req.get("receipt_review_required"):
        return [], "wallet_intent_not_pending"
    if norm["source"] != "sms" or candidate.get("device_source_allowed") is not True or norm["provider"] not in {"vodafone", "orange", "etisalat", "we"}:
        return [], "wallet_intent_untrusted_source"
    if receiving_provider_for_request(req) != norm["provider"] or str(req.get("receiving_account") or "") != norm["account"]:
        return [], "wallet_intent_receiving_mismatch"
    if not is_cross_channel_request(req, norm["provider"]):
        return [], "wallet_intent_wrong_method"
    try:
        issued = int(candidate["intent_created"])
        expires = int(candidate["intent_expires"])
        if issued != int(req.get("wallet_intent_created") or 0) or expires != int(req.get("wallet_intent_expires") or 0):
            return [], "wallet_intent_window_mismatch"
        if not issued <= int(norm["occurred"]) <= expires or now_ts > expires + 604800:
            return [], "wallet_intent_outside_window"
        if int(req.get("wallet_intent_amount_piastres") or 0) != norm["amount_piastres"] or amount_to_piastres(req.get("amount_egp")) != norm["amount_piastres"]:
            return [], "wallet_intent_amount_mismatch"
    except (ValueError, TypeError, KeyError):
        return [], "invalid_wallet_intent"
    claimed = normalize_arabic_name(req.get("intent_claim_name"))
    official = normalize_arabic_name(candidate.get("sender_name"))
    if not claimed or not official or not supplementary_name_match(claimed, official):
        return [], "wallet_intent_name_review"
    return [(rid, req)], "ok"


def manual_wallet_phone(value, receiving_phone=""):
    """A typed number is a claim, never independent proof of ownership or payment."""
    raw = str(value or "").translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")).strip()
    if not re.fullmatch(r"(?:(?:\+20|0020|20|0)?1[0125][0-9]{8})", raw):
        return ""
    phone = normalize_sender("vodafone", raw)
    return phone if re.fullmatch(r"01[0125][0-9]{8}", phone or "") and phone != normalize_sender("vodafone", receiving_phone) else ""


def manual_wallet_conflict(pending, phone, amount_piastres, now_ts, exclude=""):
    """Never reserve the same sender/amount against overlapping customer requests."""
    for rid, req in (pending or {}).items():
        if str(rid) == str(exclude) or not isinstance(req, dict) or req.get("status") not in ("pending", "waiting", "received", "verifying"):
            continue
        if receiving_provider_for_request(req) != "vodafone":
            continue
        if safe_timestamp(req.get("expires") or (safe_timestamp(req.get("time")) + 3600)) < now_ts:
            continue
        other = normalize_sender("vodafone", req.get("sender_phone_claim") or req.get("phone"))
        if amount_to_piastres(req.get("amount_egp") or req.get("amount")) != amount_piastres:
            continue
        if other == phone or (not manual_wallet_phone(other) and (req.get("photo_id") or req.get("receipt_review_required"))):
            return True
    return False


def manual_wallet_candidate_matches(req, norm, now_ts):
    """Strict prepayment time and exact amount/phone/account for newly created wallet orders."""
    if req.get("status") != "pending" or req.get("receipt_review_required"):
        return False
    return bool(norm.get("provider") == "vodafone" and norm.get("source") == "sms"
                and req.get("receiving_account") == norm.get("account")
                and manual_wallet_phone(req.get("sender_phone_claim")) == norm.get("sender")
                and amount_to_piastres(req.get("amount_egp")) == norm.get("amount_piastres")
                and 0 < safe_timestamp(req.get("time")) <= norm.get("occurred", 0) <= safe_timestamp(req.get("expires"))
                and now_ts <= safe_timestamp(req.get("expires")))


def _find_matching_pending_requests(
    norm: Dict[str, Any],
    pending_requests: Dict[str, Dict[str, Any]],
    *,
    now_ts: int,
    candidate: Optional[Dict[str, Any]] = None,
) -> Tuple[List[Tuple[str, Dict[str, Any]]], str]:
    """Return all active pending requests matching provider + amount + sender (+ ref if provided)."""
    exact_matches: List[Tuple[str, Dict[str, Any]]] = []
    any_amount_mismatch = False
    for rid, req in (pending_requests or {}).items():
        if not isinstance(req, dict) or req.get("wallet_intent_id"):
            continue
        status = str(req.get("status") or "pending").strip().lower()
        if status not in ("pending", "waiting", "received", "verifying") or req.get("receipt_review_required"):
            continue
        if req.get("manual_wallet_checkout") and not manual_wallet_candidate_matches(req, norm, now_ts):
            continue
        req_prov = receiving_provider_for_request(req)
        if req_prov and req_prov != norm["provider"]:
            continue
        expected_account = str(req.get("receiving_account") or "").strip()
        if expected_account and expected_account != norm["account"]:
            continue
        req_created = int(req.get("time") or req.get("created") or 0)
        req_expires = int(req.get("expires") or (req_created + 3600 if req_created > 0 else now_ts + 3600))
        if req_expires < now_ts:
            # An independently matched bank SMS + app observation may arrive
            # after checkout expiry. Never extend unpaired or generic payments.
            from .direct_instapay import delayed_pair_window
            if not (candidate and candidate.get("direct_instapay_verified_pair") is True
                    and norm["provider"] == "instapay" and norm["source"] == "sms"
                    and str(candidate.get("external_id")) == str(rid)
                    and candidate.get("observation_id") and candidate.get("direct_ipa")
                    and delayed_pair_window(req, candidate["direct_ipa"], norm["account"], norm["occurred"], now_ts)):
                continue
        if req_created > 0 and norm["occurred"] < (req_created - 300):
            continue
        cross_channel = is_cross_channel_request(req, req_prov)
        req_sender = (cross_channel_sender_phone(req, norm["provider"]) if cross_channel else
            normalize_sender(norm["provider"], req.get("phone") or req.get("sender") or req.get("sender_name") or ""))
        req_ref = receiving_reference_for_request(req, norm["provider"])
        sender_ok = bool(req_sender and req_sender == norm["sender"])
        ref_ok = bool(req_ref and req_ref.upper() == norm["ref"].upper())
        # Cross-channel routing NEVER grants eligibility from payer name,
        # screenshot, payer reference, amount or timestamp by itself.
        if cross_channel and not sender_ok:
            continue
        if not (sender_ok or ref_ok):
            continue
        if req_ref and not ref_ok:
            continue
        req_amt_p = amount_to_piastres(req.get("amount_egp")) if req.get("amount_egp") is not None else _candidate_amount_piastres(req)
        if req_amt_p != norm["amount_piastres"]:
            any_amount_mismatch = True
            continue
        exact_matches.append((str(rid), req))
    if not exact_matches and any_amount_mismatch:
        return [], "amount_mismatch"
    return exact_matches, "ok"


def evaluate_and_process_candidate(
    data_dir: str,
    candidate: Dict[str, Any],
    pending_requests: Dict[str, Dict[str, Any]],
    *,
    mode: str = "sandbox",
    auto_credit_env_enabled: Optional[bool] = None,
    wallet_allowlist: Optional[Iterable[str]] = None,
    max_tx_egp: Optional[float] = None,
    max_daily_egp: Optional[float] = None,
    global_daily_egp: Optional[float] = None,
    credit_fn: Optional[Callable[[str, float, str, Dict[str, Any]], Dict[str, Any]]] = None,
    notify_fn: Optional[Callable[[str, str, Dict[str, Any]], Any]] = None,
    now_ts: Optional[int] = None,
    wallet_intent_enabled: Optional[bool] = None,
) -> Dict[str, Any]:
    """Evaluate a gateway candidate event and drive the full 8-state lifecycle atomically.

    In ``mode='sandbox'``: credits isolated ``sandbox_demo_balances`` only.
    In ``mode='production'``: requires ``auto_credit_env_enabled=True`` (defaults to
    reading ``AUTO_CREDIT_VERIFIED_GATEWAY_ENABLED`` env var, which defaults to False).
    """
    ts = int(time.time() if now_ts is None else now_ts)
    mode_norm = str(mode or "sandbox").strip().lower()
    if mode_norm not in ("sandbox", "production"):
        return {"ok": False, "state": STATE_REJECTED, "reason": "invalid_mode", "credited": False}

    if mode_norm == "production" and is_runtime_kill_switch_paused(data_dir):
        return {
            "ok": False,
            "state": STATE_REVIEW_REQUIRED,
            "reason": "runtime_kill_switch_paused",
            "credited": False,
            "req_id": str(candidate.get("external_id") or ""),
        }

    env_enabled = is_production_auto_credit_enabled() if auto_credit_env_enabled is None else bool(auto_credit_env_enabled)
    db_path = init_db(data_dir)

    valid, reason, norm = _validate_candidate_evidence(
        candidate, wallet_allowlist=wallet_allowlist, now_ts=ts
    )
    if not valid:
        # If linked to a specific external_id, mark it REVIEW_REQUIRED / REJECTED safely
        ext_id = str(candidate.get("external_id") or "").strip()
        if ext_id and ext_id in (pending_requests or {}):
            target_state = STATE_REJECTED if reason.startswith("untrusted_source:") else STATE_REVIEW_REQUIRED
            with _lock_for(str(db_path)):
                conn = _connect(db_path)
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    _write_transition(
                        conn, ext_id, target_state,
                        user_id=str(pending_requests[ext_id].get("user_id") or ""),
                        event_id=str(candidate.get("event_id") or ""),
                        reason=reason, mode=mode_norm, actor="verifier", now_ts=ts,
                    )
                    conn.execute("COMMIT")
                finally:
                    conn.close()
        return {"ok": False, "state": STATE_REJECTED if reason.startswith("untrusted_source:") else STATE_REVIEW_REQUIRED, "reason": reason, "credited": False}

    # Ref-less app observations are allowed only through an explicitly enabled,
    # dedicated callback that rechecks authorization under the authoritative ledger lock.
    notification_path = (candidate.get("direct_instapay_notification_only") is True and norm["source"]=="notification"
                         and os.environ.get("DIRECT_INSTAPAY_NOTIFY_ONLY_ENABLED")=="1"
                         and candidate.get("notification_source_active") is True)
    paired_path = candidate.get("direct_instapay_verified_pair") is True and norm["source"]=="sms"
    if mode_norm=="production" and norm["provider"]=="instapay" and not ((paired_path or notification_path) and candidate.get("observation_id") and candidate.get("direct_ipa")):
        return {"ok":False,"state":STATE_REVIEW_REQUIRED,"reason":"direct_instapay_verified_pair_required","credited":False}

    is_wallet_intent = bool(candidate.get("wallet_intent_id"))
    allow_intent = wallet_intent_credit_enabled() if wallet_intent_enabled is None else bool(wallet_intent_enabled)
    if is_wallet_intent:
        if not allow_intent:
            return {"ok": False, "state": STATE_REVIEW_REQUIRED, "reason": "wallet_intent_credit_disabled", "credited": False}
        matches, match_reason = _match_wallet_intent_candidate(norm, candidate, pending_requests, ts)
    else:
        matches, match_reason = _find_matching_pending_requests(norm, pending_requests, now_ts=ts, candidate=candidate)
    # Also respect explicit external_id pinning if provided and present
    pinned_ext = str(candidate.get("external_id") or "").strip()
    if len(matches) == 0:
        if pinned_ext and pinned_ext in (pending_requests or {}):
            with _lock_for(str(db_path)):
                conn = _connect(db_path)
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    _write_transition(
                        conn, pinned_ext, STATE_REVIEW_REQUIRED,
                        user_id=str(pending_requests[pinned_ext].get("user_id") or ""),
                        provider=norm["provider"], account=norm["account"],
                        sender=norm["sender"], ref=norm["ref"],
                        amount_piastres=norm["amount_piastres"],
                        event_id=norm["event_id"],
                        reason=match_reason if match_reason != "ok" else "no_matching_pending_request",
                        mode=mode_norm, actor="matcher", now_ts=ts,
                    )
                    conn.execute("COMMIT")
                finally:
                    conn.close()
        return {
            "ok": False,
            "state": STATE_REVIEW_REQUIRED,
            "reason": match_reason if match_reason != "ok" else "no_matching_pending_request",
            "credited": False,
            "event_id": norm["event_id"],
        }

    # Uniqueness check: multiple distinct customers (or multiple orders) MUST go to REVIEW_REQUIRED
    if len(matches) > 1:
        with _lock_for(str(db_path)):
            conn = _connect(db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                for m_rid, m_req in matches:
                    _write_transition(
                        conn, m_rid, STATE_REVIEW_REQUIRED,
                        user_id=str(m_req.get("user_id") or ""),
                        provider=norm["provider"], account=norm["account"],
                        sender=norm["sender"], ref=norm["ref"],
                        amount_piastres=norm["amount_piastres"],
                        event_id=norm["event_id"],
                        reason="ambiguous_multiple_customers",
                        mode=mode_norm, actor="matcher", now_ts=ts,
                    )
                conn.execute("COMMIT")
            finally:
                conn.close()
        return {
            "ok": False,
            "state": STATE_REVIEW_REQUIRED,
            "reason": "ambiguous_multiple_customers",
            "credited": False,
            "event_id": norm["event_id"],
            "candidate_count": len(matches),
        }

    req_id, req = matches[0]
    if req.get("manual_wallet_checkout") and (pinned_ext != req_id or str(candidate.get("customer") or "") != str(req.get("user_id") or "")):
        return {"ok": False, "state": STATE_REVIEW_REQUIRED, "reason": "manual_wallet_candidate_binding_mismatch", "credited": False}
    user_id = str(req.get("user_id") or "").strip()
    if not user_id:
        return {"ok": False, "state": STATE_REVIEW_REQUIRED, "reason": "missing_user_id", "credited": False}

    credit_key = _make_credit_key(mode_norm, norm["provider_ref_key"], req_id)
    amount_egp = round(norm["amount_piastres"] / 100.0, 2)

    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE")

            # Duplicate check against persistent ledger (event_id, provider_ref_key, credit_key, req_id)
            dup = conn.execute(
                """SELECT req_id, user_id, balance_after, tx_id, mode
                   FROM verified_credit_ledger
                   WHERE credit_key=? OR provider_ref_key=? OR event_id=? OR req_id=?
                   LIMIT 1""",
                (credit_key, norm["provider_ref_key"], norm["event_id"], req_id),
            ).fetchone()
            if dup is not None:
                dup_reason = "duplicate_credit_prevented"
                conn.execute(
                    """INSERT INTO payment_lifecycle_log(
                        req_id, from_state, to_state, reason, event_id, actor, created_at
                    ) VALUES (?,?,?,?,?,?,?)""",
                    (req_id, STATE_CREDITED, STATE_CREDITED, dup_reason, norm["event_id"], "dedup", ts),
                )
                conn.execute("COMMIT")
                return {
                    "ok": True,
                    "state": STATE_CREDITED,
                    "duplicate": True,
                    "credited": False,
                    "reason": dup_reason,
                    "req_id": dup["req_id"],
                    "user_id": dup["user_id"],
                    "tx_id": dup["tx_id"],
                    "balance_after": float(dup["balance_after"]),
                    "amount_egp": amount_egp,
                    "mode": dup["mode"],
                }

            # Ensure initial PENDING row exists, then advance RECEIVED -> VERIFYING -> VERIFIED
            cur = conn.execute("SELECT state, attempts FROM payment_lifecycle WHERE req_id=?", (req_id,)).fetchone()
            if cur is None:
                _write_transition(
                    conn, req_id, STATE_PENDING,
                    user_id=user_id, provider=norm["provider"], account=norm["account"],
                    sender=norm["sender"], ref=norm["ref"], amount_piastres=norm["amount_piastres"],
                    reason="request_registered", mode=mode_norm, actor="engine", now_ts=ts,
                )
            _write_transition(
                conn, req_id, STATE_RECEIVED,
                user_id=user_id, provider=norm["provider"], account=norm["account"],
                sender=norm["sender"], ref=norm["ref"], amount_piastres=norm["amount_piastres"],
                event_id=norm["event_id"], reason="gateway_event_received",
                mode=mode_norm, actor="gateway", now_ts=ts,
            )
            _write_transition(
                conn, req_id, STATE_VERIFYING,
                user_id=user_id, provider=norm["provider"], account=norm["account"],
                sender=norm["sender"], ref=norm["ref"], amount_piastres=norm["amount_piastres"],
                event_id=norm["event_id"], reason="validating_origin_wallet_amount_uniqueness",
                mode=mode_norm, actor="verifier", now_ts=ts,
            )
            _write_transition(
                conn, req_id, STATE_VERIFIED,
                user_id=user_id, provider=norm["provider"], account=norm["account"],
                sender=norm["sender"], ref=norm["ref"], amount_piastres=norm["amount_piastres"],
                event_id=norm["event_id"], credit_key=credit_key,
                reason="all_checks_passed", mode=mode_norm, actor="verifier", now_ts=ts,
            )

            # Production safety gate: fail-closed unless full flag ON OR explicit controlled-test allowlist matches
            if mode_norm == "production" and not (
                env_enabled or is_controlled_test_allowed(req_id, norm["ref"], user_id)
            ):
                _write_transition(
                    conn, req_id, STATE_REVIEW_REQUIRED,
                    user_id=user_id, event_id=norm["event_id"], credit_key=credit_key,
                    reason="awaiting_production_approval", mode=mode_norm, actor="gate", now_ts=ts,
                )
                conn.execute("COMMIT")
                return {
                    "ok": False,
                    "state": STATE_REVIEW_REQUIRED,
                    "reason": "awaiting_production_approval",
                    "credited": False,
                    "req_id": req_id,
                    "user_id": user_id,
                    "amount_egp": amount_egp,
                    "mode": mode_norm,
                }

            # Configurable internal risk limits (default 5-500 EGP/tx, 1000/day, 5000 global/day in Africa/Cairo)
            limits = get_auto_credit_limits(data_dir=data_dir)
            min_tx_p = 500  # 5.00 EGP internal minimum
            max_tx_p = amount_to_piastres(max_tx_egp) if max_tx_egp is not None else limits["max_tx_piastres"]
            max_day_p = amount_to_piastres(max_daily_egp) if max_daily_egp is not None else limits["max_daily_piastres"]
            global_day_p = amount_to_piastres(global_daily_egp) if global_daily_egp is not None else limits["global_daily_piastres"]
            cutoff_cairo_day = cairo_day_start_ts(ts)
            cust_24h_row = conn.execute(
                "SELECT COALESCE(SUM(amount_piastres), 0) AS s, COUNT(*) AS c FROM verified_credit_ledger WHERE user_id=? AND mode=? AND created_at>=?",
                (user_id, mode_norm, cutoff_cairo_day),
            ).fetchone()
            cust_15m_row = conn.execute(
                "SELECT COALESCE(SUM(amount_piastres), 0) AS s, COUNT(*) AS c FROM verified_credit_ledger WHERE user_id=? AND mode=? AND created_at>=?",
                (user_id, mode_norm, ts - 900),
            ).fetchone()
            glob_24h_row = conn.execute(
                "SELECT COALESCE(SUM(amount_piastres), 0) AS s FROM verified_credit_ledger WHERE mode=? AND created_at>=?",
                (mode_norm, cutoff_cairo_day),
            ).fetchone()
            cust_24h_p = int(cust_24h_row["s"]) if cust_24h_row else 0
            cust_15m_p = int(cust_15m_row["s"]) if cust_15m_row else 0
            cust_15m_c = int(cust_15m_row["c"]) if cust_15m_row else 0
            glob_24h_p = int(glob_24h_row["s"]) if glob_24h_row else 0
            limit_reason = ""
            if norm["amount_piastres"] < min_tx_p:
                limit_reason = "below_min_auto_limit"
            elif max_tx_p > 0 and norm["amount_piastres"] > max_tx_p:
                limit_reason = "exceeds_per_tx_limit"
            elif max_tx_p > 0 and cust_15m_c >= 1 and (cust_15m_p + norm["amount_piastres"]) > max_tx_p:
                # Rapid transaction-splitting guard (multiple rapid transfers exceeding single-tx limit)
                limit_reason = "split_limit_detected"
            elif max_day_p > 0 and (cust_24h_p + norm["amount_piastres"]) > max_day_p:
                limit_reason = "exceeds_customer_daily_limit"
            elif global_day_p > 0 and (glob_24h_p + norm["amount_piastres"]) > global_day_p:
                limit_reason = "exceeds_global_daily_limit"
            if limit_reason:
                _write_transition(
                    conn, req_id, STATE_REVIEW_REQUIRED,
                    user_id=user_id, event_id=norm["event_id"], credit_key=credit_key,
                    reason=limit_reason, mode=mode_norm, actor="risk_limit", now_ts=ts,
                )
                conn.execute("COMMIT")
                return {
                    "ok": False,
                    "state": STATE_REVIEW_REQUIRED,
                    "reason": limit_reason,
                    "credited": False,
                    "req_id": req_id,
                    "user_id": user_id,
                    "amount_egp": amount_egp,
                    "mode": mode_norm,
                }

            # Move VERIFIED -> CREDITING inside atomic lock
            cur_attempts = int((conn.execute("SELECT attempts FROM payment_lifecycle WHERE req_id=?", (req_id,)).fetchone() or {"attempts": 0})["attempts"]) + 1
            conn.execute("UPDATE payment_lifecycle SET attempts=? WHERE req_id=?", (cur_attempts, req_id))
            _write_transition(
                conn, req_id, STATE_CREDITING,
                user_id=user_id, event_id=norm["event_id"], credit_key=credit_key,
                reason=f"credit_attempt_{cur_attempts}", mode=mode_norm, actor="creditor", now_ts=ts,
            )

            # Commit reservation? Better: execute sandbox credit inside same SQLite tx;
            # for production external credit_fn, commit CREDITING first so state is durable,
            # then call credit_fn, then finalize CREDITED or revert to VERIFIED/REVIEW_REQUIRED.
            if mode_norm == "sandbox" and credit_fn is None:
                conn.execute(
                    """INSERT INTO sandbox_demo_balances(user_id, balance_piastres, updated_at)
                       VALUES (?, ?, ?)
                       ON CONFLICT(user_id) DO UPDATE SET
                           balance_piastres = sandbox_demo_balances.balance_piastres + excluded.balance_piastres,
                           updated_at = excluded.updated_at""",
                    (user_id, norm["amount_piastres"], ts),
                )
                bal_row = conn.execute(
                    "SELECT balance_piastres FROM sandbox_demo_balances WHERE user_id=?",
                    (user_id,),
                ).fetchone()
                new_balance_egp = round(int(bal_row["balance_piastres"]) / 100.0, 2)
                tx_id = norm["ref"]
                conn.execute(
                    """INSERT INTO verified_credit_ledger(
                        credit_key, provider_ref_key, event_id, req_id, user_id,
                        amount_piastres, mode, balance_after, tx_id, created_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (credit_key, norm["provider_ref_key"], norm["event_id"], req_id, user_id,
                     norm["amount_piastres"], mode_norm, new_balance_egp, tx_id, ts),
                )
                conn.execute("UPDATE payment_lifecycle SET credited_at=? WHERE req_id=?", (ts, req_id))
                _write_transition(
                    conn, req_id, STATE_CREDITED,
                    user_id=user_id, event_id=norm["event_id"], credit_key=credit_key,
                    reason="sandbox_demo_credited", mode=mode_norm, actor="creditor", now_ts=ts,
                )
                conn.execute("COMMIT")
                credited_now = True
            else:
                conn.execute("COMMIT")
                credited_now = False
        except sqlite3.IntegrityError:
            conn.execute("ROLLBACK")
            return {
                "ok": True,
                "state": STATE_CREDITED,
                "duplicate": True,
                "credited": False,
                "reason": "duplicate_credit_prevented",
                "req_id": req_id,
                "user_id": user_id,
            }
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    # External credit callback path (used in production when enabled, or E2E DB-failure tests)
    if not credited_now:
        if credit_fn is None:
            transition_request_state(data_dir, req_id, STATE_REVIEW_REQUIRED, reason="missing_credit_callback", event_id=norm["event_id"])
            return {"ok": False, "state": STATE_REVIEW_REQUIRED, "reason": "missing_credit_callback", "credited": False, "req_id": req_id}
        try:
            credit_meta = {"req_id": req_id, "event_id": norm["event_id"], "credit_key": credit_key, "mode": mode_norm, "provider": norm["provider"]}
            if is_wallet_intent:
                credit_meta["wallet_intent_id"] = candidate["wallet_intent_id"]
            if req.get("manual_wallet_checkout"):
                credit_meta["manual_wallet_evidence"] = dict(norm)
            cb_res = credit_fn(user_id, amount_egp, norm["ref"], credit_meta)
            if not isinstance(cb_res, dict) or not cb_res.get("ok"):
                raise RuntimeError(str((cb_res or {}).get("error") or "credit_callback_failed"))
            new_balance_egp = float(cb_res.get("balance_after", 0.0))
            tx_id = str(cb_res.get("tx_id") or norm["ref"])
        except Exception as exc:
            # Roll back cleanly from CREDITING -> VERIFIED (or REVIEW_REQUIRED after max retries)
            err_code = f"credit_failed:{type(exc).__name__}"
            with _lock_for(str(db_path)):
                conn = _connect(db_path)
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    att_row = conn.execute("SELECT attempts FROM payment_lifecycle WHERE req_id=?", (req_id,)).fetchone()
                    att_n = int(att_row["attempts"]) if att_row else 1
                    fallback_st = STATE_REVIEW_REQUIRED if att_n >= _MAX_CREDIT_RETRIES else STATE_VERIFIED
                    _write_transition(
                        conn, req_id, fallback_st,
                        user_id=user_id, event_id=norm["event_id"], credit_key=credit_key,
                        reason=err_code, mode=mode_norm, actor="creditor", now_ts=ts,
                    )
                    conn.execute("COMMIT")
                finally:
                    conn.close()
            return {
                "ok": False,
                "state": fallback_st,
                "reason": err_code,
                "credited": False,
                "req_id": req_id,
                "user_id": user_id,
                "retryable": fallback_st == STATE_VERIFIED,
            }

        with _lock_for(str(db_path)):
            conn = _connect(db_path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """INSERT INTO verified_credit_ledger(
                        credit_key, provider_ref_key, event_id, req_id, user_id,
                        amount_piastres, mode, balance_after, tx_id, created_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (credit_key, norm["provider_ref_key"], norm["event_id"], req_id, user_id,
                     norm["amount_piastres"], mode_norm, new_balance_egp, tx_id, ts),
                )
                conn.execute("UPDATE payment_lifecycle SET credited_at=? WHERE req_id=?", (ts, req_id))
                _write_transition(
                    conn, req_id, STATE_CREDITED,
                    user_id=user_id, event_id=norm["event_id"], credit_key=credit_key,
                    reason="verified_auto_credited", mode=mode_norm, actor="creditor", now_ts=ts,
                )
                conn.execute("COMMIT")
            except sqlite3.IntegrityError:
                conn.execute("ROLLBACK")
                return {
                    "ok": True,
                    "state": STATE_CREDITED,
                    "duplicate": True,
                    "credited": False,
                    "reason": "duplicate_credit_prevented",
                    "req_id": req_id,
                }
            finally:
                conn.close()

    lang = str(req.get("lang") or "ar").lower()
    message_text = format_recharge_success_message(amount_egp, new_balance_egp, tx_id, lang=lang)
    outbox_key = f"credit_ok:{credit_key}"
    should_notify = enqueue_notification_once(data_dir, outbox_key, req_id, user_id, message_text, now_ts=ts)
    notified = False
    if should_notify and callable(notify_fn):
        try:
            notify_fn(user_id, message_text, {"req_id": req_id, "tx_id": tx_id, "amount_egp": amount_egp, "balance_after": new_balance_egp, "mode": mode_norm})
            notified = True
            mark_notification_sent(data_dir, outbox_key, True, now_ts=ts)
            with _lock_for(str(db_path)):
                conn = _connect(db_path)
                try:
                    conn.execute("UPDATE payment_lifecycle SET notified_at=? WHERE req_id=?", (ts, req_id))
                    conn.commit()
                finally:
                    conn.close()
        except Exception:
            mark_notification_sent(data_dir, outbox_key, False, now_ts=ts)
            notified = False
    mark_receipt_fingerprint_status(data_dir, req_id, "credited")

    return {
        "ok": True,
        "state": STATE_CREDITED,
        "duplicate": False,
        "credited": True,
        "req_id": req_id,
        "user_id": user_id,
        "tx_id": tx_id,
        "amount_egp": amount_egp,
        "balance_after": new_balance_egp,
        "mode": mode_norm,
        "message": message_text,
        "notified": notified,
    }


def get_status_overview(
    data_dir: str,
    *,
    auto_credit_enabled: Optional[bool] = None,
    mode: str = "sandbox_or_gated",
    gateway_connected: bool = False,
    bot_connected: bool = True,
    limit: int = 40,
) -> Dict[str, Any]:
    db_path = init_db(data_dir)
    enabled = is_production_auto_credit_enabled() if auto_credit_enabled is None else bool(auto_credit_enabled)
    lim = max(1, min(100, int(limit or 40)))
    with _lock_for(str(db_path)):
        conn = _connect(db_path)
        try:
            counts = {st: 0 for st in ALL_STATES}
            for row in conn.execute("SELECT state, COUNT(*) AS n FROM payment_lifecycle GROUP BY state").fetchall():
                st = str(row["state"])
                if st in counts:
                    counts[st] = int(row["n"])
            dup_row = conn.execute(
                "SELECT COUNT(*) AS n FROM payment_lifecycle_log WHERE reason='duplicate_credit_prevented'"
            ).fetchone()
            ledger_rows = conn.execute(
                "SELECT req_id, user_id, amount_piastres, mode, balance_after, tx_id, created_at "
                "FROM verified_credit_ledger ORDER BY id DESC LIMIT ?",
                (lim,),
            ).fetchall()
            recent_items = conn.execute(
                "SELECT req_id, user_id, state, provider, account, sender, ref, amount_piastres, "
                "event_id, reason, mode, attempts, updated_at, credited_at "
                "FROM payment_lifecycle ORDER BY updated_at DESC LIMIT ?",
                (lim,),
            ).fetchall()
            audit_rows = conn.execute(
                "SELECT req_id, from_state, to_state, reason, event_id, actor, created_at "
                "FROM payment_lifecycle_log ORDER BY id DESC LIMIT ?",
                (lim,),
            ).fetchall()
            lim_cfg = get_auto_credit_limits()
            glob_row = conn.execute(
                "SELECT COALESCE(SUM(amount_piastres), 0) AS s FROM verified_credit_ledger WHERE created_at>=?",
                (int(time.time()) - 86400,),
            ).fetchone()
            return {
                "ok": True,
                "mode": mode,
                "auto_credit_flag": AUTO_CREDIT_ENV_FLAG,
                "auto_credit_enabled": enabled,
                "gateway_connected": bool(gateway_connected),
                "bot_connected": bool(bot_connected),
                "limits": {
                    "max_tx_egp": round(lim_cfg["max_tx_piastres"] / 100.0, 2),
                    "max_daily_egp": round(lim_cfg["max_daily_piastres"] / 100.0, 2),
                    "global_daily_egp": round(lim_cfg["global_daily_piastres"] / 100.0, 2),
                    "used_last_24h_egp": round((int(glob_row["s"]) if glob_row else 0) / 100.0, 2),
                },
                "state_counts": counts,
                "duplicate_prevented_count": int(dup_row["n"]) if dup_row else 0,
                "verified_credit_count": len(ledger_rows),
                "recent_items": [dict(r) for r in recent_items],
                "audit_log": [dict(r) for r in audit_rows],
                "verified_credits": [dict(r) for r in ledger_rows],
            }
        finally:
            conn.close()
