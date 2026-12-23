"""Real Payment Reconciliation & Authoritative Credit Ledger (Phase 2).

Strict financial safety guarantees:
- SMS, phone notifications, OCR, screenshots, and Sandbox demo events are NEVER
  accepted as authoritative proof for automatic real wallet credit.
- Observed device transfers from SmartCashGateway (`GET /v1/transfers?source=observed`)
  are stored strictly as `evidence_only` (`observed_unverified` / `mismatch`) and
  explicitly exclude all `demo` events.
- Automatic real credit is permitted ONLY from whitelisted authoritative sources:
    * `avenorpay_signed_webhook_verified` (HMAC-verified webhook cross-checked with AvenorPay API)
    * `avenorpay_verified_api` (direct server-to-server AvenorPay invoice status == paid)
    * `paymob_hmac_webhook` (HMAC-verified Paymob webhook)
- Uses an independent SQLite database (`real_payments_recon.sqlite3`) with atomic
  `BEGIN IMMEDIATE` transactions and `UNIQUE` constraints to guarantee zero duplicate credits.
"""
from __future__ import annotations

import json
import sqlite3
import time
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from threading import RLock

from smart_core import cash_gateway as gw

DB_FILE = "real_payments_recon.sqlite3"
AUTHORITATIVE_SOURCES = frozenset({
    "avenorpay_verified_api",
    "avenorpay_signed_webhook_verified",
    "paymob_hmac_webhook",
})
NON_AUTHORITATIVE_SOURCES = frozenset({
    "sms", "notification", "ocr", "screenshot", "image", "receipt_image", "demo", "ntfy", "manual_claim",
})

_LOCK = RLock()
_LAST_OBS_SYNC_TS = 0.0


def _now_ts() -> int:
    return int(time.time())


def _egp_to_piastres(val) -> int:
    try:
        d = Decimal(str(val).strip())
    except (InvalidOperation, ValueError, TypeError):
        return 0
    if not d.is_finite() or d <= 0:
        return 0
    return int((d * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _piastres_to_egp(p: int) -> float:
    return round(int(p or 0) / 100.0, 2)


def _norm_phone(raw: str) -> str:
    txt = str(raw or "").strip().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    digits = "".join(ch for ch in txt if ch.isdigit())
    if len(digits) == 12 and digits.startswith("20") and digits[2] == "1":
        return "0" + digits[2:]
    if len(digits) == 13 and digits.startswith("00201"):
        return "0" + digits[4:]
    if len(digits) == 10 and digits.startswith("1"):
        return "0" + digits
    return digits if len(digits) == 11 and digits.startswith("01") else txt.lower()


def _db_path(data_dir) -> Path:
    p = Path(data_dir) / DB_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _connect(data_dir) -> sqlite3.Connection:
    conn = sqlite3.connect(str(_db_path(data_dir)), timeout=15.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=15000")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS real_observed_transfers(
            event_id TEXT PRIMARY KEY,
            device TEXT NOT NULL,
            provider TEXT NOT NULL,
            account TEXT NOT NULL,
            ref TEXT NOT NULL,
            sender TEXT NOT NULL,
            amount_piastres INTEGER NOT NULL CHECK(amount_piastres > 0),
            source TEXT NOT NULL CHECK(source IN ('sms', 'notification')),
            sim INTEGER,
            occurred_at INTEGER NOT NULL,
            received_at INTEGER NOT NULL,
            matched_req_id TEXT,
            recon_status TEXT NOT NULL DEFAULT 'observed_unverified',
            note TEXT NOT NULL DEFAULT '',
            synced_at INTEGER NOT NULL,
            UNIQUE(provider, account, ref)
        );
        CREATE INDEX IF NOT EXISTS idx_real_obs_rec ON real_observed_transfers(received_at DESC);

        CREATE TABLE IF NOT EXISTS real_authoritative_credits(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            dedup_key TEXT UNIQUE NOT NULL,
            provider_ref_key TEXT UNIQUE NOT NULL,
            source TEXT NOT NULL,
            user_id TEXT NOT NULL,
            order_id TEXT NOT NULL,
            amount_piastres INTEGER NOT NULL CHECK(amount_piastres > 0),
            currency TEXT NOT NULL DEFAULT 'EGP',
            created_at INTEGER NOT NULL,
            details_json TEXT NOT NULL DEFAULT '{}'
        );
        CREATE INDEX IF NOT EXISTS idx_real_cred_ts ON real_authoritative_credits(created_at DESC);

        CREATE TABLE IF NOT EXISTS real_audit_log(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER NOT NULL,
            action TEXT NOT NULL,
            ref_id TEXT NOT NULL DEFAULT '',
            user_id TEXT NOT NULL DEFAULT '',
            source TEXT NOT NULL DEFAULT '',
            amount_piastres INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT '',
            detail TEXT NOT NULL DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_real_audit_ts ON real_audit_log(ts DESC);
        """
    )
    return conn


def _audit(conn: sqlite3.Connection, action: str, *, ref_id: str = "", user_id: str = "",
           source: str = "", amount_piastres: int = 0, status: str = "", detail: str = "") -> None:
    conn.execute(
        "INSERT INTO real_audit_log(ts, action, ref_id, user_id, source, amount_piastres, status, detail) VALUES(?,?,?,?,?,?,?,?)",
        (_now_ts(), action, str(ref_id), str(user_id), str(source), int(amount_piastres or 0), str(status), str(detail)[:400]),
    )


def record_authoritative_credit(
    data_dir,
    *,
    dedup_key: str,
    provider_ref_key: str,
    source: str,
    user_id: str,
    order_id: str,
    amount_egp,
    currency: str = "EGP",
    details: dict | None = None,
) -> dict:
    """Atomically reserve an authoritative real wallet credit.

    Strictly refuses SMS, notification, OCR, screenshot, demo, or unknown sources.
    """
    src = str(source or "").strip().lower()
    curr = str(currency or "EGP").strip().upper()
    amt_p = _egp_to_piastres(amount_egp)
    dk = str(dedup_key or "").strip()
    prk = str(provider_ref_key or "").strip()
    uid = str(user_id or "").strip()
    oid = str(order_id or "").strip()

    if src in NON_AUTHORITATIVE_SOURCES or src not in AUTHORITATIVE_SOURCES:
        with _LOCK:
            conn = _connect(data_dir)
            try:
                conn.execute("BEGIN IMMEDIATE")
                _audit(
                    conn,
                    "blocked_unverified_credit",
                    ref_id=oid or dk,
                    user_id=uid,
                    source=src or "unknown",
                    amount_piastres=amt_p,
                    status="blocked",
                    detail="ممنوع إضافة رصيد حقيقي من SMS أو إشعار أو صورة أو حدث تجريبي.",
                )
                conn.execute("COMMIT")
            finally:
                conn.close()
        return {
            "ok": False,
            "credited": False,
            "duplicate_blocked": False,
            "reason": "unverified_source_blocked",
            "message": "لا يُقبل الشحن التلقائي الحقيقي إلا من مصدر مالي معتمد (AvenorPay / Paymob).",
        }

    if curr != "EGP":
        return {
            "ok": False,
            "credited": False,
            "duplicate_blocked": False,
            "reason": f"currency_mismatch:{curr}",
            "message": f"عملة غير مطابقة: {curr} (المتوقع EGP).",
        }
    if not dk or not prk or not uid or not oid or amt_p <= 0:
        return {
            "ok": False,
            "credited": False,
            "duplicate_blocked": False,
            "reason": "invalid_credit_fields",
            "message": "بيانات الاعتماد غير مكتملة أو المبلغ غير صالح.",
        }

    with _LOCK:
        conn = _connect(data_dir)
        try:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO real_authoritative_credits(
                    dedup_key, provider_ref_key, source, user_id, order_id,
                    amount_piastres, currency, created_at, details_json
                ) VALUES(?,?,?,?,?,?,?,?,?)
                """,
                (dk, prk, src, uid, oid, amt_p, curr, _now_ts(), json.dumps(details or {}, ensure_ascii=False)),
            )
            inserted = cur.rowcount == 1
            if inserted:
                _audit(
                    conn,
                    "authoritative_credit_reserved",
                    ref_id=oid,
                    user_id=uid,
                    source=src,
                    amount_piastres=amt_p,
                    status="verified_credited",
                    detail=f"تم اعتماد الشحن من مصدر مالي موثق ({src}).",
                )
            else:
                _audit(
                    conn,
                    "duplicate_real_credit_blocked",
                    ref_id=oid,
                    user_id=uid,
                    source=src,
                    amount_piastres=amt_p,
                    status="duplicate_blocked",
                    detail="تم منع تكرار إضافة الرصيد لنفس التحويل/الطلب.",
                )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    return {
        "ok": True,
        "credited": inserted,
        "duplicate_blocked": not inserted,
        "amount_egp": _piastres_to_egp(amt_p),
        "reason": "" if inserted else "duplicate_blocked",
    }


def fetch_observed_transfers(data_dir, *, limit: int = 60, allow_local: bool = False) -> dict:
    """Pull observed real transfers (`sms`/`notification` ONLY — strictly excludes `demo`)."""
    cfg = gw.get_config(data_dir)
    api_key = gw.get_api_key(data_dir)
    if not api_key:
        return {"ok": False, "error": "missing_gateway_api_key", "count": 0}
    try:
        base = gw.validate_https_url(cfg["base_url"], allow_local=allow_local)
    except ValueError as exc:
        return {"ok": False, "error": str(exc), "count": 0}

    lim = max(1, min(100, int(limit or 60)))
    try:
        resp = gw._http_call(
            "GET",
            f"{base}/v1/transfers?source=observed&limit={lim}",
            headers=gw._auth_headers(api_key),
            timeout=12.0,
        )
    except Exception as exc:
        return {"ok": False, "error": f"connection_error:{type(exc).__name__}", "count": 0}

    if resp.status_code != 200:
        return {"ok": False, "error": f"http_{resp.status_code}", "count": 0}

    body = resp.json() or {}
    transfers = body.get("transfers") or []
    now_t = _now_ts()
    saved = 0
    with _LOCK:
        conn = _connect(data_dir)
        try:
            conn.execute("BEGIN IMMEDIATE")
            for tr in transfers:
                if not isinstance(tr, dict):
                    continue
                src = str(tr.get("source") or "").strip().lower()
                # Defense-in-depth: NEVER ingest sandbox demo events into real transfers!
                if src not in ("sms", "notification"):
                    continue
                ev_id = str(tr.get("id") or "").strip()
                prov = str(tr.get("provider") or "").strip().lower()
                acc = str(tr.get("account") or "").strip()
                ref = str(tr.get("ref") or "").strip()
                snd = str(tr.get("sender") or "").strip()
                amt = int(tr.get("amount") or 0)
                if not ev_id or not prov or not acc or not ref or amt <= 0:
                    continue
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO real_observed_transfers(
                        event_id, device, provider, account, ref, sender, amount_piastres,
                        source, sim, occurred_at, received_at, recon_status, note, synced_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,'observed_unverified','دليل مرصود فقط — بانتظار مصدر مالي معتمد أو مراجعة الأدمن.',?)
                    """,
                    (
                        ev_id,
                        str(tr.get("device") or ""),
                        prov,
                        acc,
                        ref,
                        snd,
                        amt,
                        src,
                        tr.get("sim"),
                        int(tr.get("occurred") or now_t),
                        int(tr.get("received") or now_t),
                        now_t,
                    ),
                )
                if cur.rowcount == 1:
                    saved += 1
                    _audit(
                        conn,
                        "observed_transfer_ingested",
                        ref_id=ref,
                        source=src,
                        amount_piastres=amt,
                        status="observed_unverified",
                        detail=f"رُصد تحويل ({prov}/{acc}) من {snd} — غير موثّق مالياً (ممنوع الشحن التلقائي).",
                    )
            conn.execute("COMMIT")
        finally:
            conn.close()
    return {"ok": True, "fetched": len(transfers), "newly_saved": saved, "error": ""}


def reconcile_real_pending_requests(data_dir, pending_payments: dict, *, sync_remote: bool = False,
                                    min_interval_sec: float = 4.0, allow_local: bool = False) -> dict:
    """Link active real top-up requests with observed SmartCashGateway SMS/notification evidence.

    NEVER credits real balances! Output is purely for evidence & admin review triage.
    """
    global _LAST_OBS_SYNC_TS
    sync_res = None
    if sync_remote:
        now_m = time.monotonic()
        with _LOCK:
            should_sync = (now_m - _LAST_OBS_SYNC_TS) >= float(min_interval_sec)
            if should_sync:
                _LAST_OBS_SYNC_TS = now_m
        if should_sync:
            sync_res = fetch_observed_transfers(data_dir, limit=60, allow_local=allow_local)

    linked = []
    mismatches = []
    now_t = _now_ts()

    active_reqs = []
    for rid, req in (pending_payments or {}).items():
        if not isinstance(req, dict):
            continue
        if str(req.get("gateway") or "").lower() == "avenorpay" or str(rid).startswith("AVN-"):
            continue
        if str(req.get("status") or "") not in ("pending", "completed_ai", "approved"):
            continue
        req_ts = float(req.get("time") or 0)
        if req_ts > 0 and (now_t - req_ts) > 86400 * 3:
            continue
        active_reqs.append((str(rid), dict(req)))

    with _LOCK:
        conn = _connect(data_dir)
        try:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute("SELECT * FROM real_observed_transfers ORDER BY received_at DESC LIMIT 120").fetchall()
            for row in rows:
                ev_id = row["event_id"]
                obs_snd = _norm_phone(row["sender"])
                obs_ref = str(row["ref"] or "").strip().lower()
                obs_amt = int(row["amount_piastres"])
                obs_status = row["recon_status"]
                matched_rid = None
                new_status = obs_status
                note = row["note"]

                # A name/phone/ref is a hint, never financial proof. Resolve only a
                # unique, exact-amount candidate from the correct receiving rail.
                identity_hits = []
                candidates = []
                for candidate_id, candidate in active_reqs:
                    candidate_time = float(candidate.get("time") or 0)
                    if candidate_time <= 0 or abs(int(row["occurred_at"]) - candidate_time) > 3600:
                        continue
                    requested_provider = str(candidate.get("provider") or candidate.get("payment_provider") or "").strip().lower()
                    requested_account = str(candidate.get("account") or candidate.get("receiving_account") or "").strip()
                    if requested_provider and requested_provider != row["provider"]:
                        continue
                    if requested_account and requested_account != row["account"]:
                        continue
                    candidate_phone = _norm_phone(candidate.get("phone") or candidate.get("sender_name") or "")
                    candidate_ref = str(candidate.get("ref") or "").strip().lower()
                    identity_ok = bool(
                        (obs_ref and candidate_ref and obs_ref == candidate_ref)
                        or (obs_snd and candidate_phone and obs_snd == candidate_phone)
                    )
                    if not identity_ok:
                        continue
                    identity_hits.append((candidate_id, candidate))
                    candidate_amount = _egp_to_piastres(candidate.get("amount_egp") or candidate.get("amount") or 0)
                    if candidate_amount == obs_amt:
                        candidates.append((candidate_id, candidate))

                if len(candidates) != 1:
                    if len(candidates) > 1:
                        reason = "Ambiguous exact-amount candidates; manual reconciliation required."
                        status = "mismatch"
                    elif identity_hits:
                        reason = "Identity matched but the requested amount differs; manual reconciliation required."
                        status = "mismatch"
                    else:
                        reason = "No unique matching payment request."
                        status = "observed_unverified"
                    if row["matched_req_id"] is not None or obs_status != status or row["note"] != reason:
                        conn.execute(
                            "UPDATE real_observed_transfers SET matched_req_id=NULL, recon_status=?, note=?, synced_at=? WHERE event_id=?",
                            (status, reason, now_t, ev_id),
                        )
                    if status == "mismatch":
                        mismatches.append({"event_id": ev_id, "reason": reason})
                    continue

                rid, req = candidates[0]
                # A single customer order cannot be silently paired with two different
                # observed transfers. Mark both observations for manual review.
                reused = conn.execute(
                    "SELECT event_id FROM real_observed_transfers WHERE matched_req_id=? AND event_id<>?",
                    (rid, ev_id),
                ).fetchall()
                if reused:
                    reason = "Multiple observed transfers matched one request; manual review required."
                    conn.execute(
                        "UPDATE real_observed_transfers SET matched_req_id=NULL, recon_status='mismatch', note=?, synced_at=? WHERE event_id=?",
                        (reason, now_t, ev_id),
                    )
                    conn.execute(
                        "UPDATE real_observed_transfers SET matched_req_id=NULL, recon_status='mismatch', note=?, synced_at=? WHERE matched_req_id=?",
                        (reason, now_t, rid),
                    )
                    mismatches.append({"event_id": ev_id, "req_id": rid, "reason": reason})
                    continue

                matched_rid = rid
                new_status = "observed_unverified"
                req_st = str(req.get("status") or "pending")
                note = (
                    "الطلب شُحن سابقاً؛ رسالة الهاتف ليست تحققاً مالياً مستقلاً."
                    if req_st in ("completed_ai", "approved")
                    else "مطابقة دليل مرصود فقط؛ لا تُضاف أموال بدون تحقق مزود معتمد أو مراجعة الأدمن."
                )
                linked.append({
                    "event_id": ev_id, "req_id": rid,
                    "user_id": str(req.get("user_id") or ""),
                    "status": new_status,
                })

                if matched_rid and (matched_rid != row["matched_req_id"] or new_status != obs_status):
                    conn.execute(
                        "UPDATE real_observed_transfers SET matched_req_id=?, recon_status=?, note=?, synced_at=? WHERE event_id=?",
                        (matched_rid, new_status, note, now_t, ev_id),
                    )
                    _audit(
                        conn,
                        f"recon_{new_status}",
                        ref_id=matched_rid,
                        source=row["source"],
                        amount_piastres=obs_amt,
                        status=new_status,
                        detail=note,
                    )
            conn.execute("COMMIT")
        finally:
            conn.close()

    return {
        "ok": True,
        "sync": sync_res,
        "linked": linked,
        "mismatches": mismatches,
        "real_credit_applied": False,
    }


def get_observed_match_hint(data_dir, *, sender: str = "", ref: str = "", amount_egp=0) -> dict | None:
    """Return read-only SmartCashGateway observed SMS/notification match hint for admin alerts."""
    snd = _norm_phone(sender)
    rf = str(ref or "").strip().lower()
    amt_p = _egp_to_piastres(amount_egp)
    if not snd and not rf:
        return None
    with _LOCK:
        conn = _connect(data_dir)
        try:
            rows = conn.execute("SELECT * FROM real_observed_transfers ORDER BY received_at DESC LIMIT 80").fetchall()
        finally:
            conn.close()
    for r in rows:
        if (rf and str(r["ref"]).strip().lower() == rf) or (snd and _norm_phone(r["sender"]) == snd):
            amt_ok = (amt_p <= 0) or (int(r["amount_piastres"]) == amt_p)
            return {
                "event_id": r["event_id"],
                "provider": r["provider"],
                "account": r["account"],
                "sender": r["sender"],
                "ref": r["ref"],
                "amount_egp": _piastres_to_egp(int(r["amount_piastres"])),
                "source": r["source"],
                "amount_matches": amt_ok,
                "verified_financial_proof": False,
            }
    return None


def get_real_transfers_dashboard(
    data_dir,
    pending_payments: dict,
    *,
    sync: bool = False,
    rails_status: dict | None = None,
    blockers: list[str] | None = None,
    limit: int = 80,
    allow_local: bool = False,
) -> dict:
    recon = reconcile_real_pending_requests(data_dir, pending_payments, sync_remote=sync, allow_local=allow_local) if sync else None
    lim = max(1, min(200, int(limit or 80)))
    with _LOCK:
        conn = _connect(data_dir)
        try:
            obs_rows = [
                {
                    **dict(r),
                    "amount_egp": _piastres_to_egp(int(r["amount_piastres"])),
                    "verified_financial_proof": False,
                }
                for r in conn.execute("SELECT * FROM real_observed_transfers ORDER BY received_at DESC LIMIT ?", (lim,)).fetchall()
            ]
            cred_rows = [
                {
                    **dict(r),
                    "amount_egp": _piastres_to_egp(int(r["amount_piastres"])),
                }
                for r in conn.execute("SELECT * FROM real_authoritative_credits ORDER BY created_at DESC LIMIT ?", (lim,)).fetchall()
            ]
            audit_rows = [
                {
                    **dict(r),
                    "amount_egp": _piastres_to_egp(int(r["amount_piastres"])),
                }
                for r in conn.execute("SELECT * FROM real_audit_log ORDER BY id DESC LIMIT ?", (lim,)).fetchall()
            ]
            total_verified_p = int(conn.execute("SELECT COALESCE(SUM(amount_piastres), 0) AS s FROM real_authoritative_credits").fetchone()["s"])
            counts_obs = {r["recon_status"]: int(r["c"]) for r in conn.execute("SELECT recon_status, COUNT(*) AS c FROM real_observed_transfers GROUP BY recon_status").fetchall()}
        finally:
            conn.close()

    return {
        "ok": True,
        "evidence_only_policy": True,
        "sandbox_excluded": True,
        "synced_at": _now_ts(),
        "recon": recon,
        "rails_status": rails_status or {},
        "blockers": blockers or [],
        "summary": {
            "observed_count": len(obs_rows),
            "observed_unverified": counts_obs.get("observed_unverified", 0),
            "mismatch_count": counts_obs.get("mismatch", 0),
            "verified_credits_count": len(cred_rows),
            "verified_total_egp": _piastres_to_egp(total_verified_p),
        },
        "observed_transfers": obs_rows,
        "verified_credits": cred_rows,
        "audit_log": audit_rows,
    }
