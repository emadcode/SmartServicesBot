# -*- coding: utf-8 -*-
"""Production security hardening regression tests (internal 500 EGP threshold,
splitting guard, admin limit audit, and customer-UI non-disclosure)."""

import tempfile
import time
import unittest
from pathlib import Path

from smart_core import auto_recharge as ar


def _req(uid="5001", amt=5, now=None):
    ts = int(time.time() if now is None else now)
    return {
        "user_id": str(uid), "status": "pending", "method": "Vodafone Cash",
        "phone": "01012345678", "amount_egp": amt, "currency": "EGP",
        "time": ts, "expires": ts + 3600, "lang": "ar",
    }


def _cand(eid, ref, amt_p, now=None, *, src="sms", allowed=True):
    return {
        "event_id": eid, "device": "phone-1", "provider": "vodafone",
        "account": "wallet1", "sender": "01012345678", "ref": ref,
        "amount": amt_p, "source": src, "device_source_allowed": allowed,
        "occurred": int(time.time() if now is None else now),
    }


class SecurityHardening500EgpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = self.tmp.name
        self.now = int(time.time())

    def tearDown(self):
        self.tmp.cleanup()

    def test_minimum_499_and_boundary_amounts_5_49999_500_50001_501_1000(self):
        # Customer request min is 5 EGP; 4.99 is below minimum request limit
        lo, hi = ar.get_request_amount_limits()
        self.assertLess(4.99, lo)
        self.assertGreaterEqual(1000.0, lo)
        self.assertLessEqual(1000.0, hi)

        # Eligible (<= 500 EGP): 5, 499.99, 500
        for idx, (amt, amt_p) in enumerate(((5, 500), (499.99, 49999), (500, 50000)), start=1):
            with self.subTest(eligible=amt):
                r = ar.evaluate_and_process_candidate(
                    self.data_dir, _cand(f"ev_ok_{idx}", f"OK500REF{idx}", amt_p, now=self.now),
                    {f"pay_ok_{idx}": _req(f"600{idx}", amt, now=self.now)},
                    mode="sandbox", now_ts=self.now + 1,
                )
                self.assertTrue(r["credited"], r)
                self.assertEqual(r["state"], ar.STATE_CREDITED)

        # Above internal threshold (> 500 EGP): 500.01, 501, 1000 -> REVIEW_REQUIRED
        for idx, (amt, amt_p) in enumerate(((500.01, 50001), (501, 50100), (1000, 100000)), start=1):
            with self.subTest(above_threshold=amt):
                r = ar.evaluate_and_process_candidate(
                    self.data_dir, _cand(f"ev_hi_{idx}", f"HI500REF{idx}", amt_p, now=self.now),
                    {f"pay_hi_{idx}": _req(f"700{idx}", amt, now=self.now)},
                    mode="sandbox", now_ts=self.now + 1,
                )
                self.assertFalse(r["credited"], r)
                self.assertEqual(r["state"], ar.STATE_REVIEW_REQUIRED)
                self.assertEqual(r["reason"], "exceeds_per_tx_limit")

    def test_transaction_splitting_300_plus_250_blocked_for_review(self):
        r1 = ar.evaluate_and_process_candidate(
            self.data_dir, _cand("ev_sp1", "SPLITREF01", 30000, now=self.now),
            {"pay_sp1": _req("8001", 300, now=self.now)}, mode="sandbox", now_ts=self.now + 1,
        )
        r2 = ar.evaluate_and_process_candidate(
            self.data_dir, _cand("ev_sp2", "SPLITREF02", 25000, now=self.now + 10),
            {"pay_sp2": _req("8001", 250, now=self.now + 10)}, mode="sandbox", now_ts=self.now + 12,
        )
        self.assertTrue(r1["credited"])
        self.assertFalse(r2["credited"])
        self.assertEqual(r2["reason"], "split_limit_detected")

    def test_expired_request_rejected_from_auto_credit(self):
        req = _req("8010", 50, now=self.now - 7200)
        req["expires"] = self.now - 3600
        r = ar.evaluate_and_process_candidate(
            self.data_dir, _cand("ev_exp", "EXPREF0001", 5000, now=self.now - 10),
            {"pay_exp": req}, mode="sandbox", now_ts=self.now,
        )
        self.assertFalse(r["credited"])
        self.assertEqual(r["state"], ar.STATE_REVIEW_REQUIRED)

    def test_admin_threshold_update_validation_and_audit_log(self):
        bad1 = ar.update_auto_credit_limits(self.data_dir, max_tx_egp=1, admin_actor="adm")
        self.assertFalse(bad1["ok"])
        bad2 = ar.update_auto_credit_limits(self.data_dir, max_tx_egp=1500, max_daily_egp=1000, admin_actor="adm")
        self.assertFalse(bad2["ok"])
        ok = ar.update_auto_credit_limits(self.data_dir, max_tx_egp=500, max_daily_egp=1000, global_daily_egp=5000, admin_actor="emad")
        self.assertTrue(ok["ok"])
        sec = ar.get_security_overview(self.data_dir, gateway_connected=True, failed_logins=2)
        self.assertEqual(sec["internal_max_tx_egp"], 500.0)
        self.assertEqual(sec["failed_admin_logins"], 2)
        self.assertTrue(any(e["event_type"] == "auto_credit_limits_updated" for e in sec["security_events"]))

    def test_internal_500_threshold_not_disclosed_in_customer_recharge_buttons(self):
        src = (Path(__file__).resolve().parents[1] / "bot.py").read_text(encoding="utf-8")
        self.assertIn('callback_data="recharge_amt_1000"', src)
        self.assertNotIn("أقصى مبلغ للشحن التلقائي 500", src)
        self.assertNotIn("maximum auto-approval 500", src.lower())

    def test_runtime_kill_switch_stops_production_auto_credit_immediately(self):
        self.assertFalse(ar.is_runtime_kill_switch_paused(self.data_dir))
        ar.set_runtime_kill_switch(self.data_dir, True, admin_actor="emad")
        self.assertTrue(ar.is_runtime_kill_switch_paused(self.data_dir))
        res = ar.evaluate_and_process_candidate(
            self.data_dir, _cand("ev_ks", "KSREF00001", 500, now=self.now),
            {"pay_ks": _req("9009", 5, now=self.now)},
            mode="production", auto_credit_env_enabled=True, now_ts=self.now + 1,
        )
        self.assertFalse(res["credited"])
        self.assertEqual(res["reason"], "runtime_kill_switch_paused")
        ar.set_runtime_kill_switch(self.data_dir, False, admin_actor="emad")
        self.assertFalse(ar.is_runtime_kill_switch_paused(self.data_dir))


if __name__ == "__main__":
    unittest.main()
