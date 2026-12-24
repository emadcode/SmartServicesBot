import io
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from PIL import Image, ImageDraw

from smart_core import auto_recharge as ar


def _make_receipt_png(size=(240, 360), accent=(20, 120, 80), shift=0):
    img = Image.new("RGB", size, (245, 247, 250))
    draw = ImageDraw.Draw(img)
    draw.rectangle([16 + shift, 20, size[0] - 16, 80], fill=accent)
    draw.rectangle([20, 110, size[0] - 20, 145], fill=(40, 40, 50))
    draw.rectangle([20, 170, size[0] - 60, 200], fill=(120, 130, 140))
    draw.rectangle([20, 230, size[0] - 40, 270], fill=(220, 225, 230))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _cand(ref, amount_egp, event_id=None, account="wallet1", provider="vodafone", sender="01012345678", now_ts=None):
    ts = int(time.time() if now_ts is None else now_ts)
    return {
        "external_id": f"req_{ref}",
        "event_id": event_id or f"ev_{ref}",
        "provider": provider,
        "account": account,
        "sender": sender,
        "ref": ref,
        "amount": int(round(amount_egp * 100)),
        "source": "sms",
        "origin": "VF-Cash",
        "sim": 1,
        "device": "phone-1",
        "device_source_allowed": True,
        "occurred": ts - 10,
        "received": ts - 5,
    }


def _pending(ref, amount_egp, user_id="u1", account="wallet1", provider="vodafone", sender="01012345678", now_ts=None):
    ts = int(time.time() if now_ts is None else now_ts)
    return {
        f"req_{ref}": {
            "user_id": user_id,
            "provider": provider,
            "account": account,
            "sender": sender,
            "phone": sender,
            "ref": ref,
            "amount_egp": float(amount_egp),
            "amount_piastres": int(round(amount_egp * 100)),
            "currency": "EGP",
            "status": "pending",
            "created": ts - 60,
            "time": ts - 60,
            "expires": ts + 3000,
        }
    }


class CompletePaymentUpgradeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = self.tmp.name
        ar.init_db(self.data_dir)

    def tearDown(self):
        self.tmp.cleanup()

    def test_clean_customer_success_message_hides_internal_details(self):
        msg_ar = ar.format_recharge_success_message(50, 125.5, "INTERNAL_REF_999", lang="ar")
        self.assertEqual(
            msg_ar,
            "✅ تم شحن رصيدك بنجاح\n\n💰 المبلغ: 50 جنيه\n\n💳 رصيدك الحالي: 125.5 جنيه",
        )
        self.assertNotIn("INTERNAL_REF_999", msg_ar)
        self.assertNotIn("رقم العملية", msg_ar)
        msg_en = ar.format_recharge_success_message(50, 125.5, "INTERNAL_REF_999", lang="en")
        self.assertNotIn("INTERNAL_REF_999", msg_en)

    def test_amount_boundaries_4_5_100_499_500_501_1000(self):
        ts = ar.cairo_day_start_ts() + 3600
        # 4 EGP -> below minimum (5 EGP)
        r4 = ar.evaluate_and_process_candidate(
            self.data_dir, _cand("REF004", 4, now_ts=ts), _pending("REF004", 4, user_id="u_4", now_ts=ts),
            mode="sandbox", now_ts=ts,
        )
        self.assertFalse(r4["credited"])
        self.assertEqual(r4["reason"], "below_min_auto_limit")

        # 5, 100, 499, 500 EGP -> each eligible & auto-credited (distinct users to avoid splitting guard)
        for i, amt in enumerate((5, 100, 499, 500)):
            ref = f"REF_OK_{amt}"
            res = ar.evaluate_and_process_candidate(
                self.data_dir,
                _cand(ref, amt, now_ts=ts + i),
                _pending(ref, amt, user_id=f"u_{amt}", now_ts=ts + i),
                mode="sandbox",
                now_ts=ts + i,
            )
            self.assertTrue(res["credited"], f"{amt} EGP should auto-credit, got {res}")
            self.assertEqual(res["balance_after"], float(amt))

        # 501 and 1000 EGP -> require admin approval
        for amt in (501, 1000):
            ref = f"REF_HI_{amt}"
            res = ar.evaluate_and_process_candidate(
                self.data_dir,
                _cand(ref, amt, now_ts=ts),
                _pending(ref, amt, user_id=f"u_{amt}", now_ts=ts),
                mode="sandbox",
                now_ts=ts,
            )
            self.assertFalse(res["credited"])
            self.assertEqual(res["state"], ar.STATE_REVIEW_REQUIRED)
            self.assertEqual(res["reason"], "exceeds_per_tx_limit")

    def test_two_legitimate_identical_transfers_both_succeed_separately(self):
        ts = ar.cairo_day_start_ts() + 7200
        # Two separate 50 EGP transfers 20 minutes apart (beyond 15m split window) with different refs
        p1 = _pending("IND_REF_1", 50, user_id="u_ind", now_ts=ts)
        p2 = _pending("IND_REF_2", 50, user_id="u_ind", now_ts=ts + 1200)
        r1 = ar.evaluate_and_process_candidate(self.data_dir, _cand("IND_REF_1", 50, now_ts=ts), p1, mode="sandbox", now_ts=ts)
        r2 = ar.evaluate_and_process_candidate(self.data_dir, _cand("IND_REF_2", 50, now_ts=ts + 1200), p2, mode="sandbox", now_ts=ts + 1200)
        self.assertTrue(r1["credited"])
        self.assertTrue(r2["credited"])
        self.assertEqual(r2["balance_after"], 100.0)

    def test_rapid_splitting_above_500_is_blocked(self):
        ts = ar.cairo_day_start_ts() + 10800
        r1 = ar.evaluate_and_process_candidate(self.data_dir, _cand("SPL_1", 300, now_ts=ts), _pending("SPL_1", 300, user_id="u_spl", now_ts=ts), mode="sandbox", now_ts=ts)
        r2 = ar.evaluate_and_process_candidate(self.data_dir, _cand("SPL_2", 250, now_ts=ts + 60), _pending("SPL_2", 250, user_id="u_spl", now_ts=ts + 60), mode="sandbox", now_ts=ts + 60)
        self.assertTrue(r1["credited"])
        self.assertFalse(r2["credited"])
        self.assertEqual(r2["reason"], "split_limit_detected")

    def test_daily_customer_limit_uses_cairo_boundary(self):
        day_start = ar.cairo_day_start_ts()
        # 500 at 01:00, 500 at 02:00 = 1000 EGP OK; 50 at 03:00 = blocked
        for idx, (ref, amt) in enumerate((("DAILY_REF_1", 500), ("DAILY_REF_2", 500), ("DAILY_REF_3", 50))):
            ts = day_start + 3600 * (idx + 1)
            res = ar.evaluate_and_process_candidate(
                self.data_dir, _cand(ref, amt, now_ts=ts), _pending(ref, amt, user_id="u_day", now_ts=ts),
                mode="sandbox", now_ts=ts,
            )
            if idx < 2:
                self.assertTrue(res["credited"])
            else:
                self.assertFalse(res["credited"])
                self.assertEqual(res["reason"], "exceeds_customer_daily_limit")

    def test_concurrent_retries_credit_once_and_notify_once(self):
        ts = ar.cairo_day_start_ts() + 4000
        sent = []
        lock = threading.Lock()

        def notify(uid, text, meta):
            with lock:
                sent.append((uid, text))

        c = _cand("CONC_REF", 50, now_ts=ts)
        p = _pending("CONC_REF", 50, user_id="u_conc", now_ts=ts)
        results = []

        def worker():
            results.append(ar.evaluate_and_process_candidate(self.data_dir, c, p, mode="sandbox", notify_fn=notify, now_ts=ts))

        threads = [threading.Thread(target=worker) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(sum(1 for r in results if r.get("credited")), 1)
        self.assertEqual(len(sent), 1)
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "u_conc"), 50.0)

    def test_perceptual_dhash_catches_resized_and_cross_customer_duplicate_receipt(self):
        orig = _make_receipt_png((240, 360))
        resized_img = Image.open(io.BytesIO(orig)).resize((180, 270))
        buf = io.BytesIO()
        resized_img.save(buf, format="JPEG", quality=80)
        resized = buf.getvalue()

        dh_orig = ar.compute_image_dhash(orig)
        dh_resized = ar.compute_image_dhash(resized)
        self.assertEqual(len(dh_orig), 16)
        self.assertLessEqual(ar.hamming_distance_hex(dh_orig, dh_resized), 6)

        ar.register_receipt_fingerprint(
            self.data_dir, "pay_orig", user_id="cust_a",
            file_unique_id="fuid_1", sha256_hex="a" * 64, dhash_hex=dh_orig, tx_ref="txdup123", status="credited",
        )
        # Different user, different file_unique_id, different SHA-256, resized JPEG copy!
        hit = ar.find_duplicate_fingerprint(
            self.data_dir, file_unique_id="fuid_2", sha256_hex="b" * 64, dhash_hex=dh_resized,
        )
        self.assertIsNotNone(hit)
        self.assertEqual(hit["match_kind"], "perceptual_dhash")
        self.assertEqual(hit["status"], "credited")

        # Edited / slightly cropped copy from another customer without ref -> still flagged
        orig_im = Image.open(io.BytesIO(orig))
        cropped_im = orig_im.crop((6, 6, orig_im.width - 6, orig_im.height - 6)).resize((240, 360))
        cbuf = io.BytesIO()
        cropped_im.save(cbuf, format="PNG")
        dh_cropped = ar.compute_image_dhash(cbuf.getvalue())
        hit_crop = ar.find_duplicate_fingerprint(
            self.data_dir, file_unique_id="fuid_crop", sha256_hex="c" * 64, dhash_hex=dh_cropped,
        )
        self.assertIsNotNone(hit_crop)

        # CRITICAL: Same app UI template (similar dHash) BUT genuinely DIFFERENT tx_ref -> MUST NOT be blocked!
        non_hit = ar.find_duplicate_fingerprint(
            self.data_dir,
            file_unique_id="fuid_legit_2",
            sha256_hex="d" * 64,
            dhash_hex=dh_resized,
            tx_ref="legit_new_ref_999",
        )
        self.assertIsNone(non_hit)

        # Exact same tx_ref with completely different image -> MUST STILL be blocked!
        ref_hit = ar.find_duplicate_fingerprint(
            self.data_dir,
            file_unique_id="fuid_edit_img",
            sha256_hex="e" * 64,
            dhash_hex="ffffffffffffffff",
            tx_ref="txdup123",
        )
        self.assertIsNotNone(ref_hit)
        self.assertEqual(ref_hit["match_kind"], "tx_ref")

    def test_admin_approval_message_tracking_and_cleanup(self):
        ar.record_admin_approval_message(self.data_dir, "pay_501", 999001, 42)
        first = ar.pop_active_admin_approval_messages(self.data_dir, "pay_501")
        self.assertEqual(first, [("999001", 42)])
        # Second pop must be empty (idempotent)
        second = ar.pop_active_admin_approval_messages(self.data_dir, "pay_501")
        self.assertEqual(second, [])

    def test_bot_silent_admin_default_and_clean_messages(self):
        src = Path("bot.py").read_text(encoding="utf-8")
        self.assertIn('os.environ.get("AUTO_CREDIT_NOTIFY_ADMIN_SUCCESS", "0")', src)
        self.assertNotIn('os.environ.get("AUTO_CREDIT_NOTIFY_ADMIN_SUCCESS", "1")', src)
        self.assertIn("⏳ جاري التحقق من التحويل...", src)
        self.assertIn("✅ تم شحن هذا التحويل بالفعل.", src)
        self.assertIn("_cleanup_stale_admin_approval_messages", src)


if __name__ == "__main__":
    unittest.main()
