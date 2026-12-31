"""Telegram Mini App initData authentication, signed sessions, and additive identity migration.

All secrets stay strictly on the server (BOT_TOKEN / SESSION_SECRET env vars).
Verified customer sessions are mandatory for sensitive routes.
"""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from urllib.parse import parse_qsl

DEFAULT_MAX_INIT_DATA_AGE_SEC = 24 * 60 * 60  # 24 hours
DEFAULT_SESSION_TTL_SEC = 24 * 60 * 60        # 24 hours

_AUTH_DB_LOCK = threading.RLock()


def is_session_enforced() -> bool:
    """Sensitive customer operations never fall back to a caller-supplied ID."""
    return True


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(s: str) -> bytes:
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode((s + pad).encode("ascii"))


def _get_signing_secret(bot_token: str) -> bytes:
    env_secret = str(os.environ.get("SESSION_SECRET") or "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    tok = str(bot_token or os.environ.get("BOT_TOKEN") or "").strip()
    if not tok:
        raise ValueError("Server signing secret is not configured")
    return hmac.new(b"SmartServicesSessionV1", tok.encode("utf-8"), hashlib.sha256).digest()


def _ensure_parent_dir(db_path: str) -> None:
    parent = os.path.dirname(os.path.abspath(db_path))
    if parent and not os.path.exists(parent):
        os.makedirs(parent, exist_ok=True)


def init_auth_db(db_path: str) -> None:
    """Additive schema setup: creates customer_sessions and customer_identities tables only."""
    _ensure_parent_dir(db_path)
    with _AUTH_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS customer_sessions (
                    jti TEXT PRIMARY KEY,
                    telegram_id TEXT NOT NULL,
                    username TEXT DEFAULT '',
                    first_name TEXT DEFAULT '',
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    revoked INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_customer_sessions_tid ON customer_sessions(telegram_id)"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS customer_identities (
                    telegram_id TEXT PRIMARY KEY,
                    legacy_uid TEXT NOT NULL,
                    verified_at INTEGER NOT NULL DEFAULT 0,
                    source TEXT NOT NULL DEFAULT 'legacy_typed_id',
                    username TEXT DEFAULT '',
                    first_name TEXT DEFAULT ''
                )
                """
            )
            conn.commit()
        finally:
            conn.close()


def migrate_customer_identity_store(db_path: str, users_dict: dict) -> int:
    """Additive migration: maps existing typed-ID customer rows to verified telegram_id keys.

    Never drops or modifies existing user balances, orders, loyalty points, or subscriptions.
    Returns the number of legacy customer IDs ensured in customer_identities.
    """
    init_auth_db(db_path)
    if not isinstance(users_dict, dict):
        return 0
    rows = []
    for raw_uid, u_obj in users_dict.items():
        uid_str = str(raw_uid or "").strip()
        if not uid_str.isdigit():
            continue
        uname = str((u_obj or {}).get("username") or "").lstrip("@") if isinstance(u_obj, dict) else ""
        fname = str((u_obj or {}).get("first_name") or (u_obj or {}).get("name") or "") if isinstance(u_obj, dict) else ""
        rows.append((uid_str, uid_str, 0, "legacy_typed_id", uname[:64], fname[:80]))
    if not rows:
        return 0
    with _AUTH_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            conn.executemany(
                """
                INSERT OR IGNORE INTO customer_identities
                    (telegram_id, legacy_uid, verified_at, source, username, first_name)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.commit()
        finally:
            conn.close()
    return len(rows)


def validate_telegram_init_data(
    init_data_raw: str,
    bot_token: str,
    max_age_sec: int = DEFAULT_MAX_INIT_DATA_AGE_SEC,
    now_ts: float = None,
):
    """Validate Telegram WebApp initData per Telegram's documented HMAC-SHA256 algorithm.

    Returns (True, user_dict, "") on success, or (False, None, error_code) on failure.
    """
    raw = str(init_data_raw or "").strip()
    tok = str(bot_token or "").strip()
    if not raw:
        return False, None, "missing_init_data"
    if not tok:
        return False, None, "server_not_configured"

    # Bound parsing work and reject ambiguous duplicate signed fields.
    if len(raw) > 16384:
        return False, None, "malformed_init_data"
    try:
        pairs = parse_qsl(raw, keep_blank_values=True, max_num_fields=64)
    except ValueError:
        return False, None, "malformed_init_data"
    if not pairs or len({key for key, _ in pairs}) != len(pairs):
        return False, None, "malformed_init_data"

    received_hash = ""
    filtered = []
    kv_map = {}
    for k, v in pairs:
        if k == "hash":
            received_hash = str(v or "").strip().lower()
        else:
            filtered.append((k, v))
            kv_map[k] = v

    if not re.fullmatch(r"[0-9a-f]{64}", received_hash):
        return False, None, "missing_hash"

    filtered.sort(key=lambda item: item[0])
    data_check_string = "\n".join(f"{k}={v}" for k, v in filtered)

    secret_key = hmac.new(b"WebAppData", tok.encode("utf-8"), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(expected_hash, received_hash):
        return False, None, "invalid_hash"

    try:
        auth_date = int(str(kv_map.get("auth_date") or "").strip())
    except Exception:
        return False, None, "invalid_auth_date"

    cur_ts = float(time.time() if now_ts is None else now_ts)
    age = cur_ts - auth_date
    if age > max_age_sec or age < -300:
        return False, None, "expired_init_data"

    user_raw = kv_map.get("user") or ""
    try:
        user_obj = json.loads(user_raw)
    except Exception:
        return False, None, "invalid_user_payload"

    if not isinstance(user_obj, dict):
        return False, None, "invalid_user_payload"

    tg_id = str(user_obj.get("id") or "").strip()
    if not tg_id.isdigit():
        return False, None, "missing_telegram_id"

    return True, {
        "telegram_id": tg_id,
        "username": str(user_obj.get("username") or "").lstrip("@")[:64],
        "first_name": str(user_obj.get("first_name") or "")[:80],
        "last_name": str(user_obj.get("last_name") or "")[:80],
        "auth_date": auth_date,
    }, ""


def create_session_token(
    user_info: dict,
    bot_token: str,
    db_path: str = "",
    ttl_sec: int = DEFAULT_SESSION_TTL_SEC,
) -> dict:
    """Issue a signed HMAC-SHA256 session token and persist it in customer_sessions."""
    tg_id = str(user_info["telegram_id"]).strip()
    uname = str(user_info.get("username") or "")[:64]
    fname = str(user_info.get("first_name") or "")[:80]
    now = int(time.time())
    exp = now + int(ttl_sec)
    jti = secrets.token_urlsafe(16)

    payload = {
        "tid": tg_id,
        "un": uname,
        "fn": fname,
        "jti": jti,
        "iat": now,
        "exp": exp,
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    secret = _get_signing_secret(bot_token)
    sig_b64 = _b64url_encode(hmac.new(secret, payload_b64.encode("ascii"), hashlib.sha256).digest())
    token = f"{payload_b64}.{sig_b64}"

    if db_path:
        init_auth_db(db_path)
        with _AUTH_DB_LOCK:
            conn = sqlite3.connect(db_path, timeout=10)
            try:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO customer_sessions
                        (jti, telegram_id, username, first_name, created_at, expires_at, revoked)
                    VALUES (?, ?, ?, ?, ?, ?, 0)
                    """,
                    (jti, tg_id, uname, fname, now, exp),
                )
                conn.execute(
                    """
                    INSERT INTO customer_identities
                        (telegram_id, legacy_uid, verified_at, source, username, first_name)
                    VALUES (?, ?, ?, 'telegram_init_data', ?, ?)
                    ON CONFLICT(telegram_id) DO UPDATE SET
                        verified_at = excluded.verified_at,
                        source = 'telegram_init_data',
                        username = CASE WHEN excluded.username != '' THEN excluded.username ELSE customer_identities.username END,
                        first_name = CASE WHEN excluded.first_name != '' THEN excluded.first_name ELSE customer_identities.first_name END
                    """,
                    (tg_id, tg_id, now, uname, fname),
                )
                conn.execute("DELETE FROM customer_sessions WHERE expires_at < ?", (now - 86400,))
                conn.commit()
            finally:
                conn.close()

    return {
        "token": token,
        "telegram_id": tg_id,
        "username": uname,
        "first_name": fname,
        "expires_at": exp,
        "expires_in": int(ttl_sec),
    }


def verify_session_token(token: str, bot_token: str, db_path: str = ""):
    """Verify a signed session token and return session dict or None."""
    raw = str(token or "").strip()
    if not raw or len(raw) > 4096 or "." not in raw:
        return None
    parts = raw.split(".")
    if len(parts) != 2:
        return None
    payload_b64, sig_b64 = parts
    try:
        secret = _get_signing_secret(bot_token)
        expected_sig = _b64url_encode(hmac.new(secret, payload_b64.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(expected_sig, sig_b64):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception:
        return None

    if not isinstance(payload, dict):
        return None
    tg_id = str(payload.get("tid") or "").strip()
    try:
        exp = int(payload.get("exp") or 0)
    except (ValueError, TypeError, OverflowError):
        return None
    jti = str(payload.get("jti") or "").strip()
    if not tg_id.isdigit() or not jti or exp <= int(time.time()):
        return None

    if db_path:
        # A signed token alone must not resurrect a missing or revoked session.
        if not os.path.isfile(db_path):
            return None
        try:
            with _AUTH_DB_LOCK:
                conn = sqlite3.connect(db_path, timeout=10)
                try:
                    row = conn.execute(
                        "SELECT revoked, expires_at FROM customer_sessions WHERE jti = ? AND telegram_id = ?",
                        (jti, tg_id),
                    ).fetchone()
                    if not row or int(row[0] or 0) != 0 or int(row[1] or 0) <= int(time.time()):
                        return None
                finally:
                    conn.close()
        except (sqlite3.Error, ValueError, TypeError):
            return None

    return {
        "telegram_id": tg_id,
        "username": str(payload.get("un") or ""),
        "first_name": str(payload.get("fn") or ""),
        "jti": jti,
        "exp": exp,
    }


def extract_bearer_token(flask_request) -> str:
    """Read the session from a header only; never from a logged URL."""
    auth_hdr = str(flask_request.headers.get("Authorization") or "").strip()
    if auth_hdr.lower().startswith("bearer "):
        return auth_hdr[7:].strip()
    hdr_tok = str(flask_request.headers.get("X-Session-Token") or "").strip()
    if hdr_tok:
        return hdr_tok
    return ""


def get_verified_request_session(flask_request, bot_token: str, db_path: str = ""):
    """Verify the request's session token and return the session dict or None."""
    tok = extract_bearer_token(flask_request)
    if not tok:
        return None
    return verify_session_token(tok, bot_token, db_path=db_path)
