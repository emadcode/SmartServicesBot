"""Paymob Egypt payment gateway integration, HMAC-SHA512 verification, and idempotency store.

All credentials are read strictly from server environment variables:
  - PAYMOB_ENABLED               (default: "true"; set "false" to hide/disable without redeploy)
  - PAYMOB_API_KEY               (Paymob merchant API key)
  - PAYMOB_INTEGRATION_ID_CARD   (Paymob card/Fawry integration ID)
  - PAYMOB_INTEGRATION_ID_WALLET (Paymob mobile wallet integration ID)
  - PAYMOB_HMAC_SECRET           (Paymob webhook HMAC-SHA512 secret)
  - PAYMOB_IFRAME_ID             (Optional: Paymob iframe ID for hosted card checkout)
"""

import hashlib
import hmac
import os
import re
import sqlite3
import threading
import time
import requests

PAYMOB_API_BASE = "https://accept.paymob.com/api"

# Paymob's documented alphabetical list of 20 fields concatenated for HMAC-SHA512 verification.
PAYMOB_HMAC_FIELDS = (
    ("amount_cents",),
    ("created_at",),
    ("currency",),
    ("error_occured",),
    ("has_parent_transaction",),
    ("id",),
    ("integration_id",),
    ("is_3d_secure",),
    ("is_auth",),
    ("is_capture",),
    ("is_refunded",),
    ("is_standalone_payment",),
    ("is_voided",),
    ("order", "id"),
    ("owner",),
    ("pending",),
    ("source_data", "pan"),
    ("source_data", "sub_type"),
    ("source_data", "type"),
    ("success",),
)

_PAYMOB_DB_LOCK = threading.RLock()


def is_paymob_enabled() -> bool:
    """Return True unless PAYMOB_ENABLED is explicitly disabled in environment."""
    val = str(os.environ.get("PAYMOB_ENABLED", "true")).strip().lower()
    return val not in ("0", "false", "no", "off")


def get_paymob_config() -> dict:
    """Read Paymob credentials strictly from environment variables."""
    return {
        "api_key": str(os.environ.get("PAYMOB_API_KEY") or "").strip(),
        "integration_id_card": str(os.environ.get("PAYMOB_INTEGRATION_ID_CARD") or "").strip(),
        "integration_id_wallet": str(os.environ.get("PAYMOB_INTEGRATION_ID_WALLET") or "").strip(),
        "hmac_secret": str(os.environ.get("PAYMOB_HMAC_SECRET") or "").strip(),
        "iframe_id": str(os.environ.get("PAYMOB_IFRAME_ID") or "").strip(),
    }


def is_paymob_configured() -> bool:
    cfg = get_paymob_config()
    return bool(cfg["api_key"] and (cfg["integration_id_card"] or cfg["integration_id_wallet"]) and cfg["hmac_secret"])


def _ensure_parent_dir(db_path: str) -> None:
    parent = os.path.dirname(os.path.abspath(db_path))
    if parent and not os.path.exists(parent):
        os.makedirs(parent, exist_ok=True)


def init_paymob_db(db_path: str) -> None:
    """Additive SQLite schema for checkout idempotency and webhook deduplication."""
    _ensure_parent_dir(db_path)
    with _PAYMOB_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS paymob_idempotency (
                    idempotency_key TEXT PRIMARY KEY,
                    order_id TEXT NOT NULL,
                    paymob_order_id TEXT DEFAULT '',
                    iframe_url TEXT DEFAULT '',
                    amount_cents INTEGER NOT NULL,
                    created_at INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS paymob_webhook_events (
                    transaction_id TEXT PRIMARY KEY,
                    order_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    amount_cents INTEGER NOT NULL DEFAULT 0,
                    processed_at INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_paymob_wh_order ON paymob_webhook_events(order_id)"
            )
            conn.commit()
        finally:
            conn.close()


def get_idempotent_order(db_path: str, idempotency_key: str):
    key = str(idempotency_key or "").strip()[:128]
    if not key or not db_path:
        return None
    init_paymob_db(db_path)
    with _PAYMOB_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            row = conn.execute(
                "SELECT order_id, paymob_order_id, iframe_url, amount_cents, created_at FROM paymob_idempotency WHERE idempotency_key = ?",
                (key,),
            ).fetchone()
            if not row:
                return None
            return {
                "idempotency_key": key,
                "order_id": row[0],
                "paymob_order_id": row[1],
                "iframe_url": row[2],
                "amount_cents": int(row[3] or 0),
                "created_at": int(row[4] or 0),
            }
        finally:
            conn.close()


def save_idempotent_order(
    db_path: str,
    idempotency_key: str,
    order_id: str,
    paymob_order_id: str,
    iframe_url: str,
    amount_cents: int,
) -> None:
    key = str(idempotency_key or "").strip()[:128]
    if not key or not db_path:
        return
    init_paymob_db(db_path)
    with _PAYMOB_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            conn.execute(
                """
                INSERT OR REPLACE INTO paymob_idempotency
                    (idempotency_key, order_id, paymob_order_id, iframe_url, amount_cents, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (key, str(order_id), str(paymob_order_id or ""), str(iframe_url or ""), int(amount_cents), int(time.time())),
            )
            conn.commit()
        finally:
            conn.close()


def is_webhook_tx_processed(db_path: str, tx_id: str) -> bool:
    tid = str(tx_id or "").strip()
    if not tid or not db_path:
        return False
    init_paymob_db(db_path)
    with _PAYMOB_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            row = conn.execute(
                "SELECT 1 FROM paymob_webhook_events WHERE transaction_id = ?",
                (tid,),
            ).fetchone()
            return bool(row)
        finally:
            conn.close()


def record_webhook_tx(db_path: str, tx_id: str, order_id: str, status: str, amount_cents: int = 0) -> bool:
    tid = str(tx_id or "").strip()
    if not tid or not db_path:
        return False
    init_paymob_db(db_path)
    with _PAYMOB_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            result = conn.execute(
                """
                INSERT OR IGNORE INTO paymob_webhook_events
                    (transaction_id, order_id, status, amount_cents, processed_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (tid, str(order_id), str(status), int(amount_cents or 0), int(time.time())),
            )
            conn.commit()
            return result.rowcount == 1
        finally:
            conn.close()


def _serialize_hmac_value(val) -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return "true" if val else "false"
    return str(val)


def compute_paymob_hmac(tx_obj: dict, hmac_secret: str) -> str:
    """Compute Paymob's documented HMAC-SHA512 digest over the 20 transaction fields."""
    if not isinstance(tx_obj, dict) or not hmac_secret:
        return ""
    parts = []
    for path in PAYMOB_HMAC_FIELDS:
        cur = tx_obj
        for key in path:
            cur = cur.get(key) if isinstance(cur, dict) else None
        parts.append(_serialize_hmac_value(cur))
    concat = "".join(parts)
    return hmac.new(hmac_secret.encode("utf-8"), concat.encode("utf-8"), hashlib.sha512).hexdigest()


def verify_paymob_hmac(tx_obj: dict, received_hmac: str, hmac_secret: str = None) -> bool:
    """Constant-time verification of Paymob webhook HMAC-SHA512 signature."""
    secret = get_paymob_config()["hmac_secret"] if hmac_secret is None else str(hmac_secret or "").strip()
    recv = str(received_hmac or "").strip().lower()
    if not secret or not re.fullmatch(r"[0-9a-f]{128}", recv):
        return False
    expected = compute_paymob_hmac(tx_obj, secret)
    if not expected:
        return False
    return hmac.compare_digest(expected, recv)


def create_paymob_payment(
    order_id: str,
    amount_cents: int,
    items: list,
    customer_name: str = "Customer",
    customer_contact: str = "",
    paymob_channel: str = "card",
    timeout_sec: int = 15,
) -> dict:
    """Create a Paymob order and payment key via Paymob Accept API and return the iframe URL.

    amount_cents MUST be computed on the server in piastres (EGP * 100).
    """
    cfg = get_paymob_config()
    api_key = cfg["api_key"]
    channel = str(paymob_channel or "card").strip().lower()
    integration_id_raw = cfg["integration_id_wallet"] if channel == "wallet" and cfg["integration_id_wallet"] else (cfg["integration_id_card"] or cfg["integration_id_wallet"])
    if not api_key or not integration_id_raw:
        raise RuntimeError("Paymob environment variables are not configured (PAYMOB_API_KEY / PAYMOB_INTEGRATION_ID_CARD)")

    try:
        integration_id = int(integration_id_raw)
    except Exception as exc:
        raise RuntimeError("Invalid Paymob integration ID") from exc

    cents = int(amount_cents)
    if cents <= 0:
        raise ValueError("Invalid payment amount in piastres")

    # 1. Authenticate -> auth_token
    auth_res = requests.post(
        f"{PAYMOB_API_BASE}/auth/tokens",
        json={"api_key": api_key},
        timeout=timeout_sec,
    )
    auth_res.raise_for_status()
    auth_token = (auth_res.json() or {}).get("token")
    if not auth_token:
        raise RuntimeError("Paymob auth token missing")

    # 2. Register order on Paymob
    paymob_items = [
        {
            "name": str(it.get("name") or "Digital Service")[:60],
            "amount_cents": str(int(round(float(it.get("price") or 0) * 100))),
            "description": str(it.get("name") or "Digital Service")[:100],
            "quantity": str(int(it.get("quantity") or 1)),
        }
        for it in (items or [])
    ]
    ord_res = requests.post(
        f"{PAYMOB_API_BASE}/ecommerce/orders",
        json={
            "auth_token": auth_token,
            "delivery_needed": "false",
            "amount_cents": str(cents),
            "currency": "EGP",
            "merchant_order_id": str(order_id),
            "items": paymob_items,
        },
        timeout=timeout_sec,
    )
    ord_res.raise_for_status()
    paymob_order_id = str((ord_res.json() or {}).get("id") or "")
    if not paymob_order_id:
        raise RuntimeError("Paymob order creation failed")

    # 3. Request payment key
    name_parts = (str(customer_name or "Smart Customer").strip() or "Smart Customer").split()
    first_name = name_parts[0][:40]
    last_name = (" ".join(name_parts[1:]) if len(name_parts) > 1 else "User")[:40]
    phone = str(customer_contact or "+201000000000").strip() or "+201000000000"
    billing_data = {
        "apartment": "NA",
        "email": "customer@smartservicesbot.pages.dev",
        "floor": "NA",
        "first_name": first_name,
        "street": "NA",
        "building": "NA",
        "phone_number": phone,
        "shipping_method": "NA",
        "postal_code": "NA",
        "city": "Cairo",
        "country": "EG",
        "last_name": last_name,
        "state": "Cairo",
    }
    pk_res = requests.post(
        f"{PAYMOB_API_BASE}/acceptance/payment_keys",
        json={
            "auth_token": auth_token,
            "amount_cents": str(cents),
            "expiration": 3600,
            "order_id": paymob_order_id,
            "billing_data": billing_data,
            "currency": "EGP",
            "integration_id": integration_id,
        },
        timeout=timeout_sec,
    )
    pk_res.raise_for_status()
    payment_key = (pk_res.json() or {}).get("token")
    if not payment_key:
        raise RuntimeError("Paymob payment key missing")

    iframe_id = cfg["iframe_id"]
    if iframe_id:
        iframe_url = f"{PAYMOB_API_BASE}/acceptance/iframes/{iframe_id}?payment_token={payment_key}"
    else:
        iframe_url = f"{PAYMOB_API_BASE}/acceptance/iframes?payment_token={payment_key}"

    return {
        "paymob_order_id": paymob_order_id,
        "payment_key": payment_key,
        "iframe_url": iframe_url,
        "amount_cents": cents,
    }


def extract_paymob_webhook_fields(payload: dict) -> dict:
    """Normalize a Paymob transaction callback payload (supports both {obj: {...}} and flat dict)."""
    obj = payload.get("obj") if isinstance(payload, dict) and isinstance(payload.get("obj"), dict) else (payload if isinstance(payload, dict) else {})
    order_node = obj.get("order") if isinstance(obj.get("order"), dict) else {}
    data_node = obj.get("data") if isinstance(obj.get("data"), dict) else {}
    return {
        "tx_obj": obj,
        "transaction_id": str(obj.get("id") or "").strip(),
        "paymob_order_id": str(order_node.get("id") or "").strip(),
        "merchant_order_id": str(order_node.get("merchant_order_id") or obj.get("merchant_order_id") or "").strip(),
        "amount_cents": int(obj.get("amount_cents") or 0),
        "currency": str(obj.get("currency") or "").upper(),
        "is_refunded": str(obj.get("is_refunded")).lower() == "true",
        "is_voided": str(obj.get("is_voided")).lower() == "true",
        "auth_only": str(obj.get("is_auth")).lower() == "true" and str(obj.get("is_capture")).lower() != "true",
        "success": bool(obj.get("success") is True or str(obj.get("success")).lower() == "true"),
        "pending": bool(obj.get("pending") is True or str(obj.get("pending")).lower() == "true"),
        "error_occured": bool(obj.get("error_occured") is True or str(obj.get("error_occured")).lower() == "true"),
        "failure_reason": str(data_node.get("message") or obj.get("txn_response_code") or ("payment_declined" if not obj.get("success") else "")).strip()[:200],
    }
