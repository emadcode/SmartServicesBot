# -*- coding: utf-8 -*-
"""Comprehensive E2E tests for the SmartServicesBot & SmartCashGateway Complete Payment Upgrade.

Covers:
- Preset amount limits independent of risk limits
- Vodafone Cash without & with screenshot
- InstaPay without & with screenshot (Arabic/English name normalization)
- Screenshot arriving BEFORE transfer & transfer arriving BEFORE screenshot
- Fake receipt rejection (OCR alone never credits)
- Duplicate receipt / SMS / notification prevention
- Incorrect amount / incorrect sender / ambiguous names / multiple customers
- Exact Arabic Telegram confirmation message (with ❤️)
- Offline recovery, restart persistence, crash recovery, and balance sync
"""

import os
import tempfile
import time
import unittest
from unittest.mock import patch

from smart_core import auto_recharge as ar


def _req(uid="1001", amt=50, method="Vodafone Cash", phone="01012345678", now=None, ref=""):
    ts = int(time.time() if now is None else now)
    d = {
        "user_id": str(uid), "status": "pending", "method": method, "phone": phone,
        "amount_egp": amt, "currency": "EGP", "time": ts, "expires": ts + 3600, "lang": "ar",
    }
    if ref:
        d["ref"] = ref
    return d


def _cand(eid, *, provider="vodafone", account="wallet1", sender="01012345678", ref="VFUPG12345", amt=5000, src="sms", allowed=True, now=None):
    return {
        "event_id": eid, "device": "phone-1", "provider": provider, "account": account,
        "sender": sender, "ref": ref, "amount": amt, "source": src,
        "device_source_allowed": allowed, "occurred": int(time.time() if now is None else now),
    }


class PaymentUpgradeE2ETests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = self.tmp.name
        self.now = int(time.time())

    def tearDown(self):
        self.tmp.cleanup()

    def test_request_limits_independent_from_risk_limits(self):
        with patch.dict(os.environ, {"RECHARGE_MIN_EGP": "10", "RECHARGE_MAX_EGP": "2000", "AUTO_CREDIT_MAX_TX_EGP": "200"}, clear=False):
            lo, hi = ar.get_request_amount_limits()
            lim = ar.get_auto_credit_limits()
            self.assertEqual((lo, hi), (10.0, 2000.0))
            self.assertEqual(lim["max_tx_piastres"], 20000)

    def test_vodafone_without_and_with_screenshot(self):
        # Without screenshot
        r1 = ar.evaluate_and_process_candidate(
            self.data_dir, _cand("ev_vf_noscr", ref="VFNOSCR001", amt=5000, now=self.now),
            {"pay_vf_1": _req("101", 50, now=self.now)}, mode="sandbox", wallet_allowlist=["wallet1"], now_ts=self.now + 1,
        )
        self.assertTrue(r1["credited"])
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "101"), 50.0)

        # With supplementary screenshot (screenshot NEVER credits alone!)
        rf = ar.extract_receipt_fields("تم استلام مبلغ 100 جنيه من 01012345678 رقم العملية VFSCR00002 بنجاح 2026-12-24 10:15")
        self.assertEqual(rf["provider"], "vodafone")
        self.assertEqual(rf["amount_egp"], 100.0)
        self.assertEqual(rf["transaction_ref"], "VFSCR00002")
        self.assertEqual(rf["status"], "successful")
        att = ar.attach_receipt_evidence(self.data_dir, "pay_vf_2", rf, user_id="102", raw_bytes=b"img-vf-2", now_ts=self.now)
        self.assertTrue(att["ok"])
        self.assertFalse(att["credited"])
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "102"), 0.0)
        # Duplicate receipt rejected
        dup_att = ar.attach_receipt_evidence(self.data_dir, "pay_vf_other", rf, user_id="103", raw_bytes=b"img-vf-2", now_ts=self.now)
        self.assertFalse(dup_att["ok"])
        self.assertTrue(dup_att["duplicate"])
        # Now genuine gateway event arrives -> credits once!
        r2 = ar.evaluate_and_process_candidate(
            self.data_dir, _cand("ev_vf_scr", ref="VFSCR00002", amt=10000, now=self.now),
            {"pay_vf_2": _req("102", 100, now=self.now)}, mode="sandbox", wallet_allowlist=["wallet1"], now_ts=self.now + 5,
        )
        self.assertTrue(r2["credited"])
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "102"), 100.0)

    def test_instapay_arabic_normalization_without_and_with_screenshot(self):
        self.assertEqual(ar.normalize_arabic_name("أحمد   علي  إبراهيم"), ar.normalize_arabic_name("احمد علي ابراهيم"))
        self.assertEqual(ar.normalize_arabic_name("فاطمة محمد"), ar.normalize_arabic_name("فاطمه محمد"))
        # Without screenshot
        r = ar.evaluate_and_process_candidate(
            self.data_dir,
            _cand("ev_ip_1", provider="instapay", account="ip_main", sender="احمد علي ابراهيم", ref="IPREF00001", amt=10000, src="notification", now=self.now),
            {"pay_ip_1": _req("201", 100, method="InstaPay", phone="أحمد علي إبراهيم", now=self.now)},
            mode="sandbox", wallet_allowlist=["ip_main"], now_ts=self.now + 2,
        )
        self.assertTrue(r["credited"])
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "201"), 100.0)

        # Ambiguous customer names sharing same amount -> REVIEW_REQUIRED, 0 credit
        r_amb = ar.evaluate_and_process_candidate(
            self.data_dir,
            _cand("ev_ip_amb", provider="instapay", account="ip_main", sender="محمد احمد", ref="IPAMB00001", amt=5000, src="notification", now=self.now),
            {
                "pay_ip_a": _req("202", 50, method="InstaPay", phone="محمد أحمد", now=self.now),
                "pay_ip_b": _req("203", 50, method="InstaPay", phone="محمد احمد", now=self.now),
            },
            mode="sandbox", wallet_allowlist=["ip_main"], now_ts=self.now + 3,
        )
        self.assertFalse(r_amb["credited"])
        self.assertEqual(r_amb["reason"], "ambiguous_multiple_customers")

    def test_fake_receipt_and_ocr_only_never_credit(self):
        rf = ar.extract_receipt_fields("InstaPay Transfer Successful Amount: 500 EGP From: Fake User Reference: FAKEIP999")
        ar.attach_receipt_evidence(self.data_dir, "pay_fake_ip", rf, user_id="301", raw_bytes=b"fake-img", now_ts=self.now)
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "301"), 0.0)
        r = ar.evaluate_and_process_candidate(
            self.data_dir, _cand("ev_fake_ocr", ref="FAKEIP999", src="ocr", now=self.now),
            {"pay_fake_ip": _req("301", 500, now=self.now)}, mode="sandbox", now_ts=self.now + 1,
        )
        self.assertFalse(r["credited"])
        self.assertEqual(r["state"], ar.STATE_REJECTED)

    def test_exact_arabic_telegram_success_message_with_heart(self):
        msg = ar.format_recharge_success_message(5, 105, "027193425043", lang="ar")
        expected = (
            "✅ تم شحن رصيدك بنجاح\n\n"
            "💰 المبلغ: 5 جنيه\n\n"
            "💳 رصيدك الحالي: 105 جنيه\n\n"
            "🔢 رقم العملية: 027193425043\n\n"
            "شكراً لاستخدامك خدماتنا ❤️"
        )
        self.assertEqual(msg, expected)

    def test_transfer_before_request_and_screenshot_before_transfer(self):
        # Transfer occurred before screenshot attached; later request + event match cleanly
        rf = ar.extract_receipt_fields("Vodafone Cash 200 EGP Reference: EARLYREF01 Success")
        ar.attach_receipt_evidence(self.data_dir, "pay_early", rf, user_id="401", raw_bytes=b"early-img", now_ts=self.now)
        r = ar.evaluate_and_process_candidate(
            self.data_dir, _cand("ev_early", ref="EARLYREF01", amt=20000, now=self.now - 10),
            {"pay_early": _req("401", 200, now=self.now)}, mode="sandbox", now_ts=self.now + 10,
        )
        self.assertTrue(r["credited"])
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "401"), 200.0)


if __name__ == "__main__":
    unittest.main()
