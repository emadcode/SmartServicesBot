"""Verified order-linked product reviews, post-delivery 60m prompt scheduler, and SQL proof counters.

Controlled by REVIEW_ASK_ENABLED (default: "true"; set "false" to stop post-delivery prompts).
"""

import os
import sqlite3
import threading
import time
import uuid

REVIEW_PROMPT_DELAY_SEC = 60 * 60       # 60 minutes after delivery
REVIEW_EDIT_WINDOW_SEC = 7 * 24 * 3600  # Editable for 7 days, then locked
DELIVERED_STATUSES = {"completed", "delivered"}

_REVIEWS_DB_LOCK = threading.RLock()


def is_review_ask_enabled() -> bool:
    """Return True unless REVIEW_ASK_ENABLED is explicitly disabled."""
    val = str(os.environ.get("REVIEW_ASK_ENABLED", "true")).strip().lower()
    return val not in ("0", "false", "no", "off")


def _ensure_parent_dir(db_path: str) -> None:
    parent = os.path.dirname(os.path.abspath(db_path))
    if parent and not os.path.exists(parent):
        os.makedirs(parent, exist_ok=True)


def init_reviews_db(db_path: str) -> None:
    """Additive schema creation for delivered orders and verified reviews."""
    _ensure_parent_dir(db_path)
    with _REVIEWS_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS delivered_orders (
                    order_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    service_id TEXT NOT NULL,
                    service_name TEXT DEFAULT '',
                    first_name TEXT DEFAULT '',
                    delivered_at INTEGER NOT NULL,
                    prompt_sent_at INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_delivered_user_srv ON delivered_orders(user_id, service_id)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_delivered_prompt ON delivered_orders(prompt_sent_at, delivered_at)"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS product_reviews (
                    review_id TEXT PRIMARY KEY,
                    order_id TEXT NOT NULL UNIQUE,
                    service_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    first_name TEXT NOT NULL DEFAULT 'عميل',
                    rating INTEGER NOT NULL,
                    comment TEXT DEFAULT '',
                    photo_url TEXT DEFAULT '',
                    verified INTEGER NOT NULL DEFAULT 1,
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_reviews_service ON product_reviews(service_id, created_at)"
            )
            conn.commit()
        finally:
            conn.close()


def _sanitize_first_name(raw_name: str, fallback_uid: str = "") -> str:
    txt = str(raw_name or "").strip().lstrip("@")
    if txt:
        first = txt.split()[0][:32]
        if first:
            return first
    if fallback_uid:
        return "عميل"
    return "عميل"


def _fmt_ts(ts_val: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(float(ts_val)))


def record_order_delivered(
    db_path: str,
    order_id: str,
    user_id: str,
    service_id: str,
    service_name: str = "",
    first_name: str = "",
    delivered_at: float = None,
    mark_prompt_already_sent: bool = False,
) -> bool:
    """Record a delivered order so a single post-delivery prompt fires 60 minutes later."""
    oid = str(order_id or "").strip()
    uid = str(user_id or "").strip()
    sid = str(service_id or "").strip()
    if not oid or not uid or not db_path:
        return False
    ts = int(time.time() if delivered_at is None else delivered_at)
    prompt_ts = ts if mark_prompt_already_sent else 0
    fname = _sanitize_first_name(first_name, uid)
    init_reviews_db(db_path)
    with _REVIEWS_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            conn.execute(
                """
                INSERT OR IGNORE INTO delivered_orders
                    (order_id, user_id, service_id, service_name, first_name, delivered_at, prompt_sent_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (oid, uid, sid, str(service_name or "")[:120], fname, ts, prompt_ts),
            )
            conn.commit()
        finally:
            conn.close()
    return True


def sync_historical_delivered_orders(db_path: str, user_orders: dict, web_orders: dict, users_db: dict = None) -> int:
    """Additive backfill of historical delivered orders (marks prompt_sent_at so old orders are not spammed)."""
    init_reviews_db(db_path)
    users_map = users_db if isinstance(users_db, dict) else {}
    rows = []
    now_ts = int(time.time())

    if isinstance(user_orders, dict):
        for uid_k, olist in user_orders.items():
            uid = str(uid_k or "").strip()
            if not uid or not isinstance(olist, list):
                continue
            u_obj = users_map.get(uid, {}) if isinstance(users_map.get(uid), dict) else {}
            fname = _sanitize_first_name(u_obj.get("first_name") or u_obj.get("name") or "", uid)
            for o in olist:
                if not isinstance(o, dict):
                    continue
                st = str(o.get("status") or ("completed" if o.get("delivery") else "")).strip().lower()
                if st not in DELIVERED_STATUSES and not o.get("delivery"):
                    continue
                oid = str(o.get("order_id") or "").strip()
                sid = str(o.get("service_id") or ((o.get("items") or [{}])[0]).get("id") or "").strip()
                if oid and sid:
                    rows.append((oid, uid, sid, str(o.get("service_name") or "")[:120], fname, now_ts, now_ts))

    if isinstance(web_orders, dict):
        for oid_w, wo in web_orders.items():
            if not isinstance(wo, dict):
                continue
            st = str(wo.get("status") or "").strip().lower()
            if st not in DELIVERED_STATUSES:
                continue
            uid = str(wo.get("telegram_id") or "").strip()
            if not uid.isdigit():
                continue
            u_obj = users_map.get(uid, {}) if isinstance(users_map.get(uid), dict) else {}
            fname = _sanitize_first_name(wo.get("customer_name") or u_obj.get("first_name") or "", uid)
            first_item = (wo.get("items") or [{}])[0] if isinstance(wo.get("items"), list) and wo.get("items") else {}
            sid = str(first_item.get("id") or wo.get("service_id") or "").strip()
            if oid_w and sid:
                rows.append((str(oid_w), uid, sid, str(first_item.get("name") or "")[:120], fname, now_ts, now_ts))

    if not rows:
        return 0
    with _REVIEWS_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            conn.executemany(
                """
                INSERT OR IGNORE INTO delivered_orders
                    (order_id, user_id, service_id, service_name, first_name, delivered_at, prompt_sent_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.commit()
        finally:
            conn.close()
    return len(rows)


def claim_due_review_prompts(db_path: str, delay_sec: int = REVIEW_PROMPT_DELAY_SEC, now_ts: float = None) -> list:
    """Atomically claim delivered orders >= delay_sec old that have never been asked and have no review."""
    if not db_path or not os.path.exists(db_path):
        return []
    cur_ts = int(time.time() if now_ts is None else now_ts)
    cutoff = cur_ts - int(delay_sec)
    with _REVIEWS_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            rows = conn.execute(
                """
                SELECT d.order_id, d.user_id, d.service_id, d.service_name, d.first_name
                FROM delivered_orders d
                LEFT JOIN product_reviews r ON r.order_id = d.order_id
                WHERE d.prompt_sent_at = 0
                  AND d.delivered_at <= ?
                  AND r.order_id IS NULL
                ORDER BY d.delivered_at ASC
                LIMIT 50
                """,
                (cutoff,),
            ).fetchall()
            if not rows:
                return []
            oids = [(cur_ts, r[0]) for r in rows]
            conn.executemany("UPDATE delivered_orders SET prompt_sent_at = ? WHERE order_id = ?", oids)
            conn.commit()
            return [
                {
                    "order_id": r[0],
                    "user_id": r[1],
                    "service_id": r[2],
                    "service_name": r[3],
                    "first_name": r[4],
                }
                for r in rows
            ]
        finally:
            conn.close()


def get_delivered_order(db_path: str, order_id: str):
    oid = str(order_id or "").strip()
    if not oid or not db_path:
        return None
    init_reviews_db(db_path)
    with _REVIEWS_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            row = conn.execute(
                "SELECT order_id, user_id, service_id, service_name, first_name, delivered_at FROM delivered_orders WHERE order_id = ?",
                (oid,),
            ).fetchone()
            if not row:
                return None
            return {
                "order_id": row[0],
                "user_id": row[1],
                "service_id": row[2],
                "service_name": row[3],
                "first_name": row[4],
                "delivered_at": int(row[5] or 0),
            }
        finally:
            conn.close()


def find_delivered_order_for_user_service(db_path: str, user_id: str, service_id: str) -> str:
    """Find a delivered order ID for (user_id, service_id), preferring one not yet reviewed."""
    uid = str(user_id or "").strip()
    sid = str(service_id or "").strip()
    if not uid or not sid or not db_path:
        return ""
    init_reviews_db(db_path)
    with _REVIEWS_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            unreviewed = conn.execute(
                """
                SELECT d.order_id
                FROM delivered_orders d
                LEFT JOIN product_reviews r ON r.order_id = d.order_id
                WHERE d.user_id = ? AND d.service_id = ? AND r.order_id IS NULL
                ORDER BY d.delivered_at DESC
                LIMIT 1
                """,
                (uid, sid),
            ).fetchone()
            if unreviewed:
                return str(unreviewed[0])
            any_row = conn.execute(
                "SELECT order_id FROM delivered_orders WHERE user_id = ? AND service_id = ? ORDER BY delivered_at DESC LIMIT 1",
                (uid, sid),
            ).fetchone()
            return str(any_row[0]) if any_row else ""
        finally:
            conn.close()


def submit_order_review(
    db_path: str,
    order_id: str,
    user_id: str,
    service_id: str,
    rating: int,
    comment: str = "",
    photo_url: str = "",
    first_name: str = "",
    allow_edit: bool = False,
    now_ts: float = None,
):
    """Create (or edit within 7 days) a single verified review bound to a delivered order."""
    oid = str(order_id or "").strip()
    uid = str(user_id or "").strip()
    sid = str(service_id or "").strip()
    cur_ts = int(time.time() if now_ts is None else now_ts)
    try:
        stars = max(1, min(5, int(rating)))
    except Exception:
        stars = 5
    clean_comment = str(comment or "").strip()[:500]
    clean_photo = str(photo_url or "").strip()[:300]

    init_reviews_db(db_path)
    with _REVIEWS_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            d_row = conn.execute(
                "SELECT order_id, user_id, service_id, first_name FROM delivered_orders WHERE order_id = ?",
                (oid,),
            ).fetchone() if oid else None

            if not d_row:
                return False, "order_not_delivered", "التقييم متاح فقط للطلبات التي تم تسليمها فعلياً.", 403
            if str(d_row[1]) != uid:
                return False, "forbidden_order", "لا يمكنك تقييم طلب لا يخص حسابك.", 403
            real_sid = sid or str(d_row[2])
            if sid and str(d_row[2]) and str(d_row[2]) != sid:
                return False, "service_mismatch", "الطلب لا يطابق هذا المنتج.", 400

            fname = _sanitize_first_name(first_name or d_row[3], uid)
            existing = conn.execute(
                "SELECT review_id, created_at, comment, photo_url FROM product_reviews WHERE order_id = ?",
                (oid,),
            ).fetchone()
            if existing:
                rev_id, created_at, old_comment, old_photo = existing
                if not allow_edit:
                    return False, "duplicate_review", "تم إرسال تقييم لهذا الطلب مسبقاً.", 409
                if cur_ts - int(created_at or 0) > REVIEW_EDIT_WINDOW_SEC:
                    return False, "review_locked", "انتهت مهلة تعديل التقييم (7 أيام) وتم قفله.", 403
                new_comment = clean_comment if clean_comment else str(old_comment or "")
                new_photo = clean_photo if clean_photo else str(old_photo or "")
                conn.execute(
                    """
                    UPDATE product_reviews
                    SET rating = ?, comment = ?, photo_url = ?, updated_at = ?
                    WHERE review_id = ?
                    """,
                    (stars, new_comment, new_photo, cur_ts, rev_id),
                )
                conn.commit()
                return True, {
                    "id": rev_id,
                    "order_id": oid,
                    "service_id": real_sid,
                    "first_name": fname,
                    "author": fname,
                    "rating": stars,
                    "comment": new_comment,
                    "photo_url": new_photo,
                    "verified": True,
                    "created_at": _fmt_ts(created_at),
                    "updated_at": _fmt_ts(cur_ts),
                    "ts": cur_ts,
                }, "✅ تم تحديث تقييمك الموثق بنجاح!", 200

            rev_id = f"rev_{uuid.uuid4().hex[:10]}"
            conn.execute(
                """
                INSERT INTO product_reviews
                    (review_id, order_id, service_id, user_id, first_name, rating, comment, photo_url, verified, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (rev_id, oid, real_sid, uid, fname, stars, clean_comment, clean_photo, cur_ts, cur_ts),
            )
            conn.commit()
            return True, {
                "id": rev_id,
                "order_id": oid,
                "service_id": real_sid,
                "first_name": fname,
                "author": fname,
                "rating": stars,
                "comment": clean_comment,
                "photo_url": clean_photo,
                "verified": True,
                "created_at": _fmt_ts(cur_ts),
                "ts": cur_ts,
            }, "✅ تم نشر تقييمك الموثق بنجاح! شكراً لمشاركتك.", 200
        finally:
            conn.close()


def get_service_reviews(db_path: str, service_id: str = "all") -> dict:
    """Return real average rating, count, and sanitized customer reviews (first name only)."""
    sid_clean = str(service_id or "").strip()
    if not db_path or not os.path.exists(db_path):
        return {"service_id": sid_clean, "count": 0, "avg_rating": 0.0, "reviews": []}
    init_reviews_db(db_path)
    now_ts = int(time.time())
    with _REVIEWS_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            if sid_clean == "all":
                rows = conn.execute(
                    """
                    SELECT review_id, order_id, service_id, first_name, rating, comment, photo_url, verified, created_at, updated_at
                    FROM product_reviews
                    WHERE verified = 1
                    ORDER BY created_at DESC
                    LIMIT 50
                    """
                ).fetchall()
                agg = conn.execute(
                    "SELECT COUNT(*), AVG(rating) FROM product_reviews WHERE verified = 1"
                ).fetchone()
            else:
                rows = conn.execute(
                    """
                    SELECT review_id, order_id, service_id, first_name, rating, comment, photo_url, verified, created_at, updated_at
                    FROM product_reviews
                    WHERE service_id = ? AND verified = 1
                    ORDER BY created_at DESC
                    LIMIT 50
                    """,
                    (sid_clean,),
                ).fetchall()
                agg = conn.execute(
                    "SELECT COUNT(*), AVG(rating) FROM product_reviews WHERE service_id = ? AND verified = 1",
                    (sid_clean,),
                ).fetchone()
        finally:
            conn.close()

    total_count = int((agg[0] if agg else 0) or 0)
    avg_rating = round(float(agg[1]), 1) if (agg and agg[1] is not None and total_count > 0) else 0.0
    out_revs = [
        {
            "id": r[0],
            "order_id": r[1],
            "service_id": r[2],
            "first_name": r[3] or "عميل",
            "author": r[3] or "عميل",
            "rating": int(r[4] or 5),
            "comment": r[5] or "",
            "photo_url": r[6] or "",
            "verified": bool(r[7]),
            "created_at": _fmt_ts(r[8] or 0),
            "ts": int(r[8] or 0),
            "editable": (now_ts - int(r[8] or 0)) <= REVIEW_EDIT_WINDOW_SEC,
        }
        for r in rows
    ]
    return {"service_id": sid_clean, "count": total_count, "avg_rating": avg_rating, "reviews": out_revs}


def get_proof_stats_sql(db_path: str) -> dict:
    """Compute real database counts (delivered orders & reviewed products) directly via SQL."""
    empty = {
        "delivered_orders_count": 0,
        "reviewed_products_count": 0,
        "reviews_count": 0,
        "delivered_by_service": {},
        "ratings_by_service": {},
    }
    if not db_path:
        return empty
    init_reviews_db(db_path)
    with _REVIEWS_DB_LOCK:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            delivered_orders_count = int(
                (conn.execute("SELECT COUNT(DISTINCT order_id) FROM delivered_orders").fetchone() or [0])[0] or 0
            )
            reviewed_products_count = int(
                (conn.execute("SELECT COUNT(DISTINCT service_id) FROM product_reviews WHERE verified = 1").fetchone() or [0])[0] or 0
            )
            reviews_count = int(
                (conn.execute("SELECT COUNT(*) FROM product_reviews WHERE verified = 1").fetchone() or [0])[0] or 0
            )
            deliv_rows = conn.execute(
                "SELECT service_id, COUNT(DISTINCT order_id) FROM delivered_orders GROUP BY service_id"
            ).fetchall()
            rate_rows = conn.execute(
                "SELECT service_id, COUNT(*), ROUND(AVG(rating), 1) FROM product_reviews WHERE verified = 1 GROUP BY service_id"
            ).fetchall()
        finally:
            conn.close()

    return {
        "delivered_orders_count": delivered_orders_count,
        "reviewed_products_count": reviewed_products_count,
        "reviews_count": reviews_count,
        "delivered_by_service": {str(r[0]): int(r[1] or 0) for r in deliv_rows if r[0]},
        "ratings_by_service": {str(r[0]): (int(r[1] or 0), float(r[2] or 0.0)) for r in rate_rows if r[0]},
    }
