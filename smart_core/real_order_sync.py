"""Opt-in, evidence-only mirror of pending customer requests to a separate production Worker.

This module never modifies the user's balance. It deliberately rejects the sandbox
gateway and requires a separate production URL, server key and receiving account aliases.
The persisted bot pending-payments store is the retry queue; remote POSTs are idempotent.
"""
from __future__ import annotations

import os
import re
import time
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from urllib.parse import urlsplit

from smart_core import cash_gateway as gw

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
    raw = str(req.get("provider") or req.get("method") or "").lower()
    if "instapay" in raw or "انستاباي" in raw or "إنستاباي" in raw or "انستا" in raw:
        return "instapay"
    if "vodafone" in raw or "vf-cash" in raw or "فودافون" in raw:
        return "vodafone"
    return ""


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
    if str(req.get("currency") or "EGP").upper() != "EGP":
        return None
    provider = _provider(req)
    if not provider:
        return None
    account = str(config.get("REAL_PAYMENT_" + provider.upper() + "_ACCOUNT") or "").strip()
    if not _ACCOUNT.fullmatch(account):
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
    sender = str(req.get("sender_name") or req.get("phone") or "").strip()
    if sender in ("إيصال سكرين شوت 📸", "إيصال مصوّر 📸"):
        sender = ""
    if len(sender) > 120 or any(ord(c) < 32 or ord(c) == 127 for c in sender):
        sender = ""
    reference = str(req.get("provider_ref") or req.get("external_reference") or "").strip()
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
    def safe_request_time(entry):
        try:
            return float(entry[1].get("time") or 0)
        except (TypeError, ValueError, OverflowError):
            return 0.0

    sorted_reqs = sorted(
        ((str(k), v) for k, v in (pending_payments or {}).items() if isinstance(v, dict)),
        key=safe_request_time,
        reverse=True,
    )
    mirrored, updated, skipped, errors = 0, 0, 0, []
    headers = gw._auth_headers(key)
    for req_id, req in sorted_reqs[:max(1, min(int(max_orders), 100))]:
        converted = build_real_order(req_id, req, env, now=current)
        if converted is None:
            skipped += 1
            continue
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
    return {
        "ok": not errors,
        "enabled": True,
        "mode": "production",
        "evidence_only": True,
        "mirrored": mirrored,
        "statuses_updated": updated,
        "skipped": skipped,
        "errors": errors[:30],
        "real_credit_applied": False,
    }
