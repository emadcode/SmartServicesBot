"""Read-only history and archive display. No financial or request state mutation."""
import math
import time
ARCHIVE_AGE_SECONDS = 86400
PAID_STATES = {"approved", "completed", "completed_ai"}
FAILED_STATES = {"failed", "rejected"}
REVIEW_MARKERS = (
    "phone", "sender_name", "sending_reference", "ref", "photo_id", "file_unique_id",
    "img_hash", "awaiting_proof_match", "admin_photo_sent", "admin_notified",
    "wallet_intent_id", "receipt_review_required", "verification_source",
    "silent_dashboard_review", "verification_reason", "recovery_reason",
    "gateway_ref", "transaction_ref", "payment_ref",
)

def safe_number(value):
    try:
        result = float(value or 0)
        return result if math.isfinite(result) else 0.0
    except (TypeError, ValueError, OverflowError):
        return 0.0

def classify_request(req, now):
    status = str(req.get("status") or "unknown")
    timestamp = safe_number(req.get("time"))
    old = timestamp > 0 and now - timestamp >= ARCHIVE_AGE_SECONDS
    if status == "pending":
        return "pending"
    if status in PAID_STATES:
        return "archive" if old else "paid"
    # Preserve all rejected, cancelled, and superseded records as historical evidence.
    # Even a cancelled/rejected status does not independently prove nonpayment.
    if status in FAILED_STATES and not old:
        return "failed"
    return "history"

def partition_requests(requests, now=None):
    now = time.time() if now is None else safe_number(now)
    groups = {name: [] for name in ("pending", "paid", "failed", "archive", "history")}
    rows = [(str(rid), req) for rid, req in requests.items() if isinstance(req, dict)]
    rows.sort(key=lambda item: (safe_number(item[1].get("time")), item[0]), reverse=True)
    for rid, req in rows:
        groups[classify_request(req, now)].append((rid, req))
    return groups

def payment_summary(requests, entry_for, now=None, view="", page=1, page_size=25):
    groups = partition_requests(requests, now=now)
    all_rows = [row for rows in groups.values() for row in rows]
    pending_count = len(groups["pending"])
    summary = {
        "paid_count": sum(str(r.get("status")) in PAID_STATES for _, r in all_rows),
        "failed_count": sum(str(r.get("status")) in FAILED_STATES for _, r in all_rows),
        "pending_count": pending_count,
        "unpaid_count": pending_count,  # compatibility alias for pending review, not proof of nonpayment
        "archived_count": len(groups["archive"]),
        "history_count": len(groups["history"]),
        "total_requests": len(all_rows),
        "cancelled_now": 0,
        "archive_age_hours": 24,
        "read_only_archive": True,
    }
    for name in ("paid", "pending", "failed"):
        summary[name] = [entry_for(rid, req) for rid, req in groups[name][:page_size]]
    summary["unpaid"] = list(summary["pending"])
    if view in ("archive", "history"):
        rows = groups[view]
        try:
            page = max(1, int(page))
        except (TypeError, ValueError, OverflowError):
            page = 1
        page_count = max(1, (len(rows) + page_size - 1) // page_size)
        page = min(page, page_count)
        first = (page - 1) * page_size
        summary.update(view=view, page=page, page_count=page_count,
                       rows=[entry_for(rid, req) for rid, req in rows[first:first + page_size]])
    return summary
