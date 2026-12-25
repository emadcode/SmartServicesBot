"""Unit & security tests for Phase 2 Real Payment Verification & Reconciliation."""
import hashlib
import hmac
import json
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from smart_core import cash_gateway as gw
from smart_core import real_payments as rp


class FakeResp:
    def __init__(self, status_code, data):
        self.status_code = status_code
        self._data = data

    def json(self):
        return self._data


class RealPaymentsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.key = "R" * 48
        gw.save_api_key(self.dir, self.key)

    def tearDown(self):
        self.tmp.cleanup()

    def test_authoritative_credit_blocks_unverified_and_duplicates(self):
        for bad_src in ("sms", "notification", "ocr", "screenshot", "demo", "ntfy", "manual_claim", "unknown"):
            with self.subTest(blocked_source=bad_src):
                r = rp.record_authoritative_credit(
                    self.dir,
                    dedup_key=f"bad_{bad_src}",
                    provider_ref_key=f"ref_{bad_src}",
                    source=bad_src,
                    user_id="1001",
                    order_id="AVN-1001-1",
                    amount_egp=50,
                    currency="EGP",
                )
                self.assertFalse(r["ok"])
                self.assertFalse(r["credited"])
                self.assertEqual(r["reason"], "unverified_source_blocked")

        # Reject non-EGP currency
        rc = rp.record_authoritative_credit(
            self.dir,
            dedup_key="curr_bad",
            provider_ref_key="ref_curr_bad",
            source="avenorpay_verified_api",
            user_id="1001",
            order_id="AVN-1001-USD",
            amount_egp=10,
            currency="USD",
        )
        self.assertFalse(rc["ok"])
        self.assertFalse(rc["credited"])
        self.assertIn("currency_mismatch", rc["reason"])

        # Accept authoritative source ONCE, block duplicates
        r1 = rp.record_authoritative_credit(
            self.dir,
            dedup_key="avn_evt_1",
            provider_ref_key="avenor_ord_AVN-1001-99",
            source="avenorpay_signed_webhook_verified",
            user_id="1001",
            order_id="AVN-1001-99",
            amount_egp=75.50,
            currency="EGP",
        )
        r2 = rp.record_authoritative_credit(
            self.dir,
            dedup_key="avn_evt_2",
            provider_ref_key="avenor_ord_AVN-1001-99",
            source="avenorpay_verified_api",
            user_id="1001",
            order_id="AVN-1001-99",
            amount_egp=75.50,
            currency="EGP",
        )
        self.assertTrue(r1["credited"])
        self.assertFalse(r1["duplicate_blocked"])
        self.assertFalse(r2["credited"])
        self.assertTrue(r2["duplicate_blocked"])

        dash = rp.get_real_transfers_dashboard(self.dir, {})
        self.assertEqual(dash["summary"]["verified_credits_count"], 1)
        self.assertEqual(dash["summary"]["verified_total_egp"], 75.5)

    def test_observed_transfers_exclude_demo_and_never_credit(self):
        fake_payload = {
            "ok": True,
            "transfers": [
                {
                    "id": "11111111-1111-4111-8111-111111111111",
                    "device": "phone-1",
                    "provider": "vodafone",
                    "account": "wallet1",
                    "ref": "REAL_SMS_001",
                    "sender": "01012345678",
                    "amount": 5000,
                    "source": "sms",
                    "occurred": int(time.time()),
                    "received": int(time.time()),
                },
                {
                    "id": "22222222-2222-4222-8222-222222222222",
                    "device": "phone-1",
                    "provider": "vodafone",
                    "account": "wallet1",
                    "ref": "DEMO_SHOULD_DROP",
                    "sender": "01012345678",
                    "amount": 500,
                    "source": "demo",
                    "occurred": int(time.time()),
                    "received": int(time.time()),
                },
                {
                    "id": "33333333-3333-4333-8333-333333333333",
                    "device": "phone-1",
                    "provider": "instapay",
                    "account": "ip_main",
                    "ref": "REAL_MISMATCH_01",
                    "sender": "01055556666",
                    "amount": 4000,
                    "source": "notification",
                    "occurred": int(time.time()),
                    "received": int(time.time()),
                },
            ],
        }
        pending = {
            "pay_ok_1": {"user_id": "2001", "phone": "01012345678", "amount_egp": 50.0, "status": "pending", "time": time.time()},
            "pay_mm_1": {"user_id": "2002", "phone": "01055556666", "amount_egp": 100.0, "status": "pending", "time": time.time()},
        }
        with patch.object(gw, "_http_call", return_value=FakeResp(200, fake_payload)):
            res = rp.reconcile_real_pending_requests(self.dir, pending, sync_remote=True, min_interval_sec=0.0)
        self.assertFalse(res["real_credit_applied"])
        dash = rp.get_real_transfers_dashboard(self.dir, pending)
        refs = [x["ref"] for x in dash["observed_transfers"]]
        self.assertNotIn("DEMO_SHOULD_DROP", refs)
        self.assertEqual(set(refs), {"REAL_SMS_001", "REAL_MISMATCH_01"})
        by_ref = {x["ref"]: x for x in dash["observed_transfers"]}
        self.assertEqual(by_ref["REAL_SMS_001"]["recon_status"], "observed_unverified")
        self.assertFalse(by_ref["REAL_SMS_001"]["verified_financial_proof"])
        self.assertEqual(by_ref["REAL_MISMATCH_01"]["recon_status"], "mismatch")
        self.assertEqual(dash["summary"]["verified_credits_count"], 0)

    def test_three_distinct_transfers_for_one_request_remain_ambiguous(self):
        now = int(time.time())
        rows = [{"id": f"event-{i}", "device": "phone-1",
                 "provider": "vodafone", "account": "wallet1", "ref": f"ref-{i}",
                 "sender": "01012345678", "amount": 500, "source": "sms",
                 "occurred": now, "received": now + i} for i in range(3)]
        pending = {"pay_1": {"user_id": "123", "phone": "01012345678",
                   "amount_egp": 5, "status": "pending", "time": now,
                   "provider": "vodafone", "account": "wallet1"}}
        with patch.object(gw, "_http_call", return_value=FakeResp(200, {"transfers": rows})):
            first = rp.reconcile_real_pending_requests(self.dir, pending, sync_remote=True, min_interval_sec=0)
        second = rp.reconcile_real_pending_requests(self.dir, pending)
        for result in (first, second):
            self.assertFalse(result["real_credit_applied"])
            self.assertEqual(result["linked"], [])
            self.assertEqual(len(result["mismatches"]), 3)
        dashboard = rp.get_real_transfers_dashboard(self.dir, pending)
        self.assertTrue(all(r["matched_req_id"] is None and r["recon_status"] == "mismatch"
                            for r in dashboard["observed_transfers"]))
        self.assertEqual(dashboard["summary"]["verified_credits_count"], 0)

    def test_background_sync_runs_without_admin_opening_dashboard(self):
        source = (Path(__file__).resolve().parents[1] / "bot.py").read_text(encoding="utf-8")
        start = source.index("def _observed_payment_sync_loop():")
        end = source.index("def _build_real_payment_rails_and_blockers():", start)
        calls = []
        ns = {"DATA_DIR": self.dir, "DB_LOCK": threading.RLock(),
              "_SHUTTING_DOWN": False, "PENDING_PAYMENTS": {"pending": {"status": "pending"}}, "PROCESSED_TX": {"fixture-consumed-ref": {"status": "committed"}},
              "os": types.SimpleNamespace(environ={}),
              "smart_cash_gw": types.SimpleNamespace(get_api_key=lambda _: "configured",
                                                       get_config=lambda _: {"enabled": True}),
              "smart_real_pay": types.SimpleNamespace(reconcile_real_pending_requests=lambda *a, **kw:
                 calls.append((a, kw)) or {"sync": {"ok": True}, "real_credit_applied": False}),
              "logger": types.SimpleNamespace(warning=lambda *a: None)}
        def stop(delay):
            self.assertEqual(delay, 30)  # observation-only mirror; financial poll remains at 8s
            ns["_SHUTTING_DOWN"] = True
        ns["time"] = types.SimpleNamespace(sleep=stop)
        exec(source[start:end], ns)
        ns["_observed_payment_sync_loop"]()
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], {"sync_remote": True, "consumed_refs": {"fixture-consumed-ref"}})

    def test_hardened_avenor_webhook_and_credit_from_bot_source(self):
        bot_src = (Path(__file__).resolve().parents[1] / "bot.py").read_text(encoding="utf-8")
        # Confirm dedicated dashboard tab & APIs exist
        admin_html = (Path(__file__).resolve().parents[1] / "docs" / "admin.html").read_text(encoding="utf-8")
        self.assertIn('id="tab-real_transfers"', admin_html)
        self.assertIn('data-cc-key="real_transfers"', admin_html)
        self.assertIn('/admin/api/real-payments/overview', bot_src)
        self.assertIn('/admin/api/real-payments/reconcile', bot_src)

        # Extract Avenor functions cleanly from bot.py
        v_start = bot_src.index("def verify_avenor_webhook(")
        v_end = bot_src.index("def create_avenor_invoice(")
        c_start = bot_src.index("def _credit_avenor_order(")
        c_end = bot_src.index("@app.route('/api/v1/webhook/avenor'")
        code = bot_src[v_start:v_end] + "\n" + bot_src[c_start:c_end]

        balances = {"777": 0.0}
        admin_alerts = []
        pending_payments = {
            "AVN-777-10": {"user_id": "777", "amount": 100.0, "amount_egp": 100.0, "status": "pending"},
            "AVN-777-20": {"user_id": "777", "amount": 50.0, "amount_egp": 50.0, "status": "pending"},
        }
        processed_tx = {}
        ns = {
            "time": time,
            "hmac": hmac,
            "hashlib": hashlib,
            "threading": threading,
            "DB_LOCK": threading.RLock(),
            "_CLAIM_LOCK": threading.RLock(),
            "PROCESSED_TX": processed_tx,
            "PROCESSED_TX_FILE": "p",
            "PENDING_PAYMENTS": pending_payments,
            "PENDING_PAYMENTS_FILE": "pp",
            "TRANSACTIONS_FILE": "tx",
            "DATA_DIR": self.dir,
            "smart_real_pay": rp,
            "safe_md": lambda s: str(s),
            "save_json_file": lambda *_a: None,
            "load_json_file": lambda *_a: [],
            "update_balance": lambda uid, amt: balances.__setitem__(uid, balances.get(uid, 0.0) + amt),
            "notify_admin": lambda msg, **_kw: admin_alerts.append(msg),
            "_format_egypt_time": lambda *_a: "2026-12-22 14:00:00",
            "_format_user_deposit_msg": lambda amt, bal, **_kw: f"+{amt}={bal}",
            "get_user": lambda uid: {"balance": balances.get(str(uid), 0.0)},
            "get_user_lang_curr": lambda _uid: ("ar", "EGP"),
            "_get_avenor_cfg": lambda: {"key_id": "", "secret": ""},
            "check_avenor_invoice_status": lambda _oid: (None, "not_configured"),
            "bot": types.SimpleNamespace(send_message=lambda *_a, **_kw: None),
            "logger": types.SimpleNamespace(warning=lambda *_a: None),
        }
        exec(code, ns)

        # Fail-closed when secret is empty
        self.assertFalse(ns["verify_avenor_webhook"](b"{}", {}, ""))
        # Valid V2 HMAC
        sec = "avenor_test_secret_123456"
        raw = b'{"type":"payment.paid"}'
        ts = str(int(time.time()))
        sig = "v2=" + hmac.new(sec.encode(), ts.encode() + b"." + raw, hashlib.sha256).hexdigest()
        self.assertTrue(ns["verify_avenor_webhook"](raw, {"X-Avenor-Timestamp": ts, "X-Avenor-Signature-V2": sig}, sec))
        self.assertFalse(ns["verify_avenor_webhook"](raw, {"X-Avenor-Timestamp": "1000000000", "X-Avenor-Signature-V2": sig}, sec))

        # Blocks underpayment & notifies admin
        ok_u, st_u, _, _ = ns["_credit_avenor_order"]("AVN-777-10", inv_id="inv1", paid_amt=50.0, currency="EGP", verification_source="avenorpay_verified_api")
        self.assertFalse(ok_u)
        self.assertEqual(st_u, "underpaid_mismatch")
        self.assertEqual(balances["777"], 0.0)
        self.assertTrue(admin_alerts)

        # Blocks non-EGP currency
        ok_c, st_c, _, _ = ns["_credit_avenor_order"]("AVN-777-20", inv_id="inv2", paid_amt=50.0, currency="USD", verification_source="avenorpay_verified_api")
        self.assertFalse(ok_c)
        self.assertEqual(st_c, "currency_mismatch")
        self.assertEqual(balances["777"], 0.0)

        # Blocks unverified source
        ok_s, st_s, _, _ = ns["_credit_avenor_order"]("AVN-777-20", inv_id="inv2", paid_amt=50.0, currency="EGP", verification_source="sms")
        self.assertFalse(ok_s)
        self.assertEqual(st_s, "unverified_source")
        self.assertEqual(balances["777"], 0.0)

        # Credits exact verified EGP amount ONCE (no duplicate, no admin spam)
        alerts_before = len(admin_alerts)
        ok_1, st_1, amt_1, uid_1 = ns["_credit_avenor_order"]("AVN-777-20", inv_id="inv2", event_id="ev2", paid_amt=50.0, currency="EGP", verification_source="avenorpay_signed_webhook_verified")
        ok_2, st_2, _, _ = ns["_credit_avenor_order"]("AVN-777-20", inv_id="inv2", event_id="ev3", paid_amt=50.0, currency="EGP", verification_source="avenorpay_verified_api")
        self.assertTrue(ok_1 and st_1 == "credited" and amt_1 == 50.0 and uid_1 == "777")
        self.assertFalse(ok_2)
        self.assertEqual(st_2, "already_processed")
        self.assertEqual(balances["777"], 50.0)
        self.assertEqual(len(admin_alerts), alerts_before)


    def test_cross_channel_name_evidence_is_review_only_even_when_late(self):
        now = int(time.time())
        observed = {"id": "fixture-name-event", "device": "fixture-phone",
                    "provider": "vodafone", "account": "wallet1", "ref": "RECV_FIXTURE",
                    "sender": "01012345678", "amount": 10000, "source": "sms",
                    "occurred": now, "received": now}
        pending = {"fixture_order": {"user_id": "fixture", "method": "InstaPay (إنستاباي)",
                    "receiving_provider":"vodafone", "receiving_account":"wallet1",
                    "sender_name": "محمد أحمد علي", "phone":"محمد أحمد علي",
                    "sending_reference":"SEND_FIXTURE", "amount_egp":100, "status":"pending", "time":now}}
        with patch.object(gw, "_http_call", return_value=FakeResp(200, {"transfers":[observed]})):
            before = rp.reconcile_real_pending_requests(self.dir, pending, sync_remote=True, min_interval_sec=0)
        self.assertEqual(before["supplementary_name_review_count"], 0)
        with patch.object(gw, "_http_call", return_value=FakeResp(200, {"transfers":[{**observed,"sender_name":"MOHAMMAD AHMED"}]})):
            after = rp.reconcile_real_pending_requests(self.dir, pending, sync_remote=True, min_interval_sec=0)
        self.assertEqual(after["supplementary_name_review_count"],1)
        self.assertEqual(after["linked"],[])
        self.assertFalse(after["real_credit_applied"])
        self.assertEqual(after["name_review_candidates"][0]["request_ids"],["fixture_order"])
        self.assertFalse(after["name_review_candidates"][0]["ambiguous"])
        self.assertFalse(after["name_review_candidates"][0]["verified_financial_proof"])
        view=rp.get_real_transfers_dashboard(self.dir,pending)
        self.assertEqual(len(view["observed_transfers"]),1)
        self.assertIsNone(view["observed_transfers"][0]["matched_req_id"])
        self.assertIn("دليل مساعد",view["observed_transfers"][0]["note"])
        self.assertEqual(view["summary"]["verified_credits_count"],0)
        with patch.object(gw, "_http_call", return_value=FakeResp(200, {"transfers":[{**observed,"sender_name":"MOHAMMAD AHMED"},{**observed,"id":"fixture-second-name","ref":"OTHER_FIXTURE","sender_name":"MOHAMMAD AHMED"}]})):
            two=rp.reconcile_real_pending_requests(self.dir,pending,sync_remote=True,min_interval_sec=0)
        self.assertEqual(len(two["name_review_candidates"]),2)
        self.assertTrue(all(x["ambiguous"] and not x["verified_financial_proof"] for x in two["name_review_candidates"]))
        self.assertFalse(two["real_credit_applied"])
        consumed=rp.reconcile_real_pending_requests(self.dir,pending,consumed_refs={"RECV_FIXTURE","OTHER_FIXTURE"})
        self.assertEqual(consumed["name_review_candidates"],[])

if __name__ == "__main__":
    unittest.main()
