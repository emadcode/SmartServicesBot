"""Opt-in, evidence-only mirror of pending customer requests to a separate production Worker.

This module never modifies the user's balance. It deliberately rejects the sandbox
gateway and requires a separate production URL, server key and receiving account aliases.
The persisted bot pending-payments store is the retry queue; remote POSTs are idempotent.
"""
from __future__ import annotations

import os
import re
import time
import json
import tempfile
from pathlib import Path
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from urllib.parse import urlsplit

from smart_core import cash_gateway as gw
from smart_core import auto_recharge as ar

_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
_ACCOUNT = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
_REF = re.compile(r"^[A-Za-z0-9_-]{5,80}$")
_TERMINAL = {
    "approved": "completed",
    "completed_ai": "completed",
    "rejected": "cancelled",
    "superseded": "cancelled",
    "expired": "expired",
    "failed": "requires_review",
    "review_required": "requires_review",
}


def _provider(req: dict) -> str:
    return ar.receiving_provider_for_request(req)

def _money(value) -> int:
    try:
        dec = Decimal(str(value).strip())
        if not dec.is_finite() or dec <= 0:
            return 0
        amount = int((dec * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        return amount if 0 < amount <= 100000000 else 0
    except (ValueError, TypeError, InvalidOperation):
        return 0


def build_real_order(req_id: str, req: dict, config: dict, *, now: int | None = None) -> tuple[dict, str] | None:
    """Return a validated mirror payload and state. No payment status is verified here."""
    if not isinstance(req, dict) or not _ID.fullmatch(str(req_id)):
        return None
    if str(req.get("gateway") or "").lower() == "avenorpay" or str(req_id).startswith("AVN-"):
        return None
    status = str(req.get("status") or "pending").strip().lower()
    if status != "pending" and status not in _TERMINAL:
        return None
    if status == "pending" and req.get("receipt_review_required"):
        return None
    if str(req.get("currency") or "EGP").upper() != "EGP":
        return None
    provider = _provider(req)
    if not provider:
        return None
    account = str(config.get("REAL_PAYMENT_" + provider.upper() + "_ACCOUNT") or "").strip()
    if not _ACCOUNT.fullmatch(account):
        return None
    if req.get("receiving_account") and str(req.get("receiving_account")).strip() != account:
        return None
    customer = str(req.get("user_id") or "").strip()
    if not _ID.fullmatch(customer):
        return None
    amount = _money(req.get("amount_egp") or req.get("amount"))
    if not amount:
        return None
    current = int(now if now is not None else time.time())
    try:
        created = int(float(req.get("time") or 0))
    except (ValueError, TypeError, OverflowError):
        return None
    if created <= 0 or created < current - 86400 * 3 or created > current + 300:
        return None
    expires = created + 3600
    if req.get("manual_wallet_checkout"):
        try:
            expires = int(req.get("expires") or 0)
        except (TypeError, ValueError):
            return None
        if expires != created + 3600 or not ar.manual_wallet_phone(req.get("sender_phone_claim")) or provider != "vodafone":
            return None
    if req.get("direct_ipa_checkout"):
        from smart_core import direct_instapay
        try:
            expires = int(req.get("expires") or 0)
            if expires != created + 900 or provider != "instapay" or not direct_instapay.normalize_ipa(req.get("direct_ipa_claim")) or req.get("direct_ipa_claim") != req.get("sender_name"):
                return None
        except (TypeError, ValueError, OverflowError):
            return None
    cross = ar.is_cross_channel_request(req, provider)
    sender = (ar.cross_channel_sender_phone(req, provider) if cross else
        str(req.get("sender_name") or req.get("phone") or "").strip())
    if req.get("manual_wallet_checkout"):
        sender = ar.manual_wallet_phone(req.get("sender_phone_claim"))
    if cross and not sender:
        return None
    if sender in ("إيصال سكرين شوت 📸", "إيصال مصوّر 📸"):
        sender = ""
    if len(sender) > 120 or any(ord(c) < 32 or ord(c) == 127 for c in sender):
        sender = ""
    reference = (ar.receiving_reference_for_request(req, provider) if cross else
        str(req.get("receiving_ref") or req.get("provider_ref") or req.get("external_reference") or "").strip())
    if reference and not _REF.fullmatch(reference):
        reference = ""
    return {
        "external_id": str(req_id),
        "customer": customer,
        "provider": provider,
        "account": account,
        "sender": sender,
        "ref": reference,
        "amount": amount,
        "created": created,
        "expires": expires,
    }, ("pending" if status == "pending" else _TERMINAL[status])


def sync_pending_orders(pending_payments: dict, *, environ: dict | None = None,
                        http_call=None, max_orders: int = 20, now: int | None = None) -> dict:
    """Mirror payment requests, never authorize or apply customer credit.

    Admin API credentials are distinct from sandbox credentials. The /health
    production-mode assertion protects against accidental sandbox contamination.
    """
    env = os.environ if environ is None else environ
    if str(env.get("REAL_PAYMENT_SYNC_ENABLED") or "") != "1":
        return {"ok": False, "enabled": False, "reason": "disabled", "mirrored": 0}
    key = str(env.get("REAL_PAYMENT_GATEWAY_API_KEY") or "").strip()
    raw_url = str(env.get("REAL_PAYMENT_GATEWAY_URL") or "").strip()
    if len(key) < 32 or not raw_url:
        return {"ok": False, "enabled": True, "reason": "missing_production_configuration", "mirrored": 0}
    try:
        url = gw.validate_https_url(raw_url, allow_local=False)
    except ValueError:
        return {"ok": False, "enabled": True, "reason": "invalid_production_url", "mirrored": 0}
    host = (urlsplit(url).hostname or "").lower()
    if "sandbox" in host:
        return {"ok": False, "enabled": True, "reason": "sandbox_url_refused", "mirrored": 0}
    transport = http_call or gw._http_call
    try:
        health = transport("GET", url + "/health", timeout=8.0)
        status = health.json() if health.status_code == 200 else {}
        if status.get("mode") != "production" or status.get("production_credit") is not False:
            return {"ok": False, "enabled": True, "reason": "production_mode_not_confirmed", "mirrored": 0}
    except Exception:
        return {"ok": False, "enabled": True, "reason": "health_unreachable", "mirrored": 0}
    current = int(now if now is not None else time.time())
    # Select eligible requests before applying the limit. Persist only a non-financial
    # cursor and rotate even when an individual order fails, so old orders are retried.
    cursor_path = env.get("REAL_PAYMENT_SYNC_CURSOR_FILE")
    if not cursor_path and environ is None:
        cursor_path = os.path.join((env.get("DATA_DIR") or "").strip() or ("/data" if os.path.isdir("/data") else "."), "real_payment_mirror_cursor.json")
    cursor = None
    if cursor_path:
        try:
            raw = json.loads(Path(cursor_path).read_text(encoding="utf-8"))
            if isinstance(raw, list) and len(raw) == 2 and isinstance(raw[0], int) and isinstance(raw[1], str):
                cursor = (raw[0], raw[1])
        except (OSError, ValueError, TypeError):
            pass
    eligible, skipped = [], 0
    for req_id, req in (pending_payments or {}).items():
        converted = build_real_order(str(req_id), req, env, now=current)
        if converted is None:
            skipped += 1
        else:
            eligible.append(((converted[0]["created"], str(req_id)), converted))
    eligible.sort(key=lambda entry: entry[0])
    if cursor is not None:
        index = next((i for i, entry in enumerate(eligible) if entry[0] > cursor), 0)
        eligible = eligible[index:] + eligible[:index]
    batch = eligible[:max(1, min(int(max_orders), 100))]
    mirrored, updated, errors = 0, 0, []
    headers = gw._auth_headers(key)
    for key_tuple, converted in batch:
        req_id = key_tuple[1]
        payload, local_status = converted
        try:
            response = transport("POST", url + "/v1/real/orders",
                                 headers=headers, json_body=payload, timeout=12.0)
            if response.status_code != 200:
                errors.append({"req_id": req_id, "stage": "create", "http": response.status_code})
                continue
            mirrored += 1
            if local_status != "pending":
                result = transport("POST", url + "/v1/real/orders/status",
                                   headers=headers,
                                   json_body={"external_id": req_id, "status": local_status},
                                   timeout=12.0)
                if result.status_code == 200:
                    updated += 1
                else:
                    errors.append({"req_id": req_id, "stage": "status", "http": result.status_code})
        except Exception as exc:
            errors.append({"req_id": req_id, "stage": "network", "type": type(exc).__name__})
    cursor_saved = not bool(cursor_path)
    if cursor_path and batch:
        temp_path = None
        try:
            target = Path(cursor_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, delete=False) as temp:
                temp_path = temp.name
                json.dump(list(batch[-1][0]), temp)
                temp.flush()
                os.fsync(temp.fileno())
            os.replace(temp_path, target)
            cursor_saved = True
        except OSError:
            errors.append({"stage": "cursor", "type": "write_failed"})
        finally:
            if temp_path and os.path.exists(temp_path):
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass
    return {
        "ok": not errors,
        "enabled": True,
        "mode": "production",
        "evidence_only": True,
        "mirrored": mirrored,
        "statuses_updated": updated,
        "cursor_saved": cursor_saved,
        "eligible": len(eligible),
        "skipped": skipped,
        "errors": errors[:30],
        "real_credit_applied": False,
    }
