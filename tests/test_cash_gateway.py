"""Unit & Flask integration tests for isolated SmartCashGateway sandbox module."""
import os
import tempfile
import unittest
from unittest.mock import patch

from smart_core import cash_gateway as gw


class FakeResp:
    def __init__(self, status_code, data):
        self.status_code = status_code
        self._data = data

    def json(self):
        return self._data


class CashGatewayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.key = "K" * 48

    def tearDown(self):
        self.tmp.cleanup()

    def test_url_and_key_validation_and_never_leaks_secret(self):
        with self.assertRaises(ValueError):
            gw.validate_https_url("http://smart-cash-gateway-sandbox.emadcode.workers.dev")
        with self.assertRaises(ValueError):
            gw.validate_https_url("https://127.0.0.1/test")
        with self.assertRaises(ValueError):
            gw.validate_https_url("https://user:pass@example.com")
        with self.assertRaises(ValueError):
            gw.save_api_key(self.dir, "too-short")

        with patch.dict(os.environ, {}, clear=True):
            pub = gw.save_config(
                self.dir,
                {
                    "base_url": "https://smart-cash-gateway-sandbox.emadcode.workers.dev",
                    "api_key": self.key,
                    "enabled": True,
                    "default_provider": "vodafone",
                    "default_account": "vc_main",
                    "allow_real_credit": True,  # must be ignored / hard-locked False
                    "mode": "production",       # must be ignored / hard-locked sandbox
                },
            )
            self.assertTrue(pub["has_api_key"])
            self.assertEqual(pub["key_source"], "server_secret")
            self.assertEqual(pub["mode"], "sandbox")
            self.assertFalse(pub["allow_real_credit"])
            self.assertNotIn("api_key", pub)
            self.assertNotIn(self.key, str(pub))

    def test_exact_5_field_match_and_mismatch_rejections(self):
        gw.save_api_key(self.dir, self.key)
        base_remote = {
            "id": "11111111-1111-4111-8111-111111111111",
            "external_id": "ord_1",
            "customer": "u100",
            "provider": "vodafone",
            "account": "vc_main",
            "sender": "01012345678",
            "ref": "REF_0001",
            "amount": 5000,
            "status": "pending",
        }
        with patch.object(gw, "_http_call", return_value=FakeResp(200, base_remote)):
            res = gw.create_order(
                self.dir,
                external_id="ord_1",
                customer="u100",
                provider="vodafone",
                account="vc_main",
                sender="01012345678",
                ref="REF_0001",
                amount_egp=50,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["status"], "pending")
            self.assertFalse(res["real_credit"])

        for field, bad_val in (
            ("amount", 4999),
            ("sender", "01099999999"),
            ("account", "vc_other"),
            ("ref", "REF_WRONG"),
            ("provider", "orange"),
        ):
            tampered = dict(base_remote, **{field: bad_val})
            with self.subTest(mismatch=field), patch.object(gw, "_http_call", return_value=FakeResp(200, tampered)):
                pr = gw.poll_order(self.dir, external_id="ord_1")
                self.assertFalse(pr["ok"])
                self.assertEqual(pr["status"], "rejected")
                self.assertIn(f"{field}_mismatch", pr["rejection_reason"])
                self.assertFalse(pr["demo_credited"])
                self.assertFalse(pr["real_credit"])

    def test_duplicate_demo_credit_prevention_and_sms_block(self):
        gw.save_api_key(self.dir, self.key)
        oid = "22222222-2222-4222-8222-222222222222"
        ev_id = "33333333-3333-4333-8333-333333333333"
        order = {
            "id": oid,
            "external_id": "ord_demo_1",
            "customer": "demo_u1",
            "provider": "instapay",
            "account": "ip_main",
            "sender": "user@instapay",
            "ref": "IPREF_12345",
            "amount": 12550,
            "status": "pending",
        }
        with patch.object(gw, "_http_call", return_value=FakeResp(200, order)):
            gw.create_order(
                self.dir,
                external_id="ord_demo_1",
                customer="demo_u1",
                provider="instapay",
                account="ip_main",
                sender="user@instapay",
                ref="IPREF_12345",
                amount_egp=125.50,
            )

        credited_remote = dict(order, status="demo_credited", event_id=ev_id)
        with patch.object(gw, "_http_call", return_value=FakeResp(200, credited_remote)):
            first = gw.poll_order(self.dir, external_id="ord_demo_1")
            second = gw.poll_order(self.dir, external_id="ord_demo_1")
        self.assertTrue(first["demo_credited"])
        self.assertFalse(first["duplicate_blocked"])
        self.assertFalse(first["real_credit"])
        self.assertFalse(second["demo_credited"])
        self.assertTrue(second["duplicate_blocked"])

        ledger = gw.get_ledger(self.dir)
        self.assertEqual(ledger["demo_total_piastres"], 12550)
        self.assertEqual(ledger["demo_total_egp"], 125.50)

        # SMS/receipt-only must never credit real or demo balance
        sms_oid = "44444444-4444-4444-8444-444444444444"
        sms_order = {
            "id": sms_oid,
            "external_id": "ord_sms_1",
            "customer": "demo_u1",
            "provider": "vodafone",
            "account": "vc_main",
            "sender": "01055556666",
            "ref": "SMSREF_7777",
            "amount": 5000,
            "status": "review_required",
            "event_id": "55555555-5555-4555-8555-555555555555",
        }
        with patch.object(gw, "_http_call", return_value=FakeResp(200, sms_order)):
            sms_res = gw.create_order(
                self.dir,
                external_id="ord_sms_1",
                customer="demo_u1",
                provider="vodafone",
                account="vc_main",
                sender="01055556666",
                ref="SMSREF_7777",
                amount_egp=50,
            )
        self.assertEqual(sms_res["status"], "review_required")
        self.assertFalse(sms_res["demo_credited"])
        self.assertFalse(sms_res["real_credit"])
        self.assertEqual(gw.get_ledger(self.dir)["demo_total_piastres"], 12550)

        blocked = gw.reject_unverified_real_credit(self.dir, "sms", external_id="ord_sms_1", customer_id="demo_u1", amount_piastres=5000)
        self.assertFalse(blocked["credited"])
        self.assertFalse(blocked["real_credit"])


if __name__ == "__main__":
    unittest.main()
