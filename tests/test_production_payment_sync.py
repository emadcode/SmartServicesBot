"""Regression checks for production request mirroring and fail-closed notification credit."""
import ast
import time
import tempfile
import unittest
from pathlib import Path

from smart_core import real_order_sync


class FakeResp:
    def __init__(self, code, value):
        self.status_code = code
        self.value = value

    def json(self):
        return self.value


class FakeGateway:
    def __init__(self, mode="production", order_code=200):
        self.mode, self.order_code = mode, order_code
        self.calls = []

    def __call__(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs.get("json_body")))
        if url.endswith("/health"):
            return FakeResp(200, {"mode": self.mode, "production_credit": False})
        if url.endswith("/v1/real/orders"):
            return FakeResp(self.order_code, {"ok": self.order_code == 200})
        if url.endswith("/v1/real/orders/status"):
            return FakeResp(200, {"ok": True, "production_credit": False})
        return FakeResp(404, {})


class ProductionMirrorTests(unittest.TestCase):
    def setUp(self):
        self.now = int(time.time())
        self.env = {
            "REAL_PAYMENT_SYNC_ENABLED": "1",
            "REAL_PAYMENT_GATEWAY_URL": "https://gateway-prod.example.com",
            "REAL_PAYMENT_GATEWAY_API_KEY": "K" * 48,
            "REAL_PAYMENT_VODAFONE_ACCOUNT": "wallet1",
            "REAL_PAYMENT_INSTAPAY_ACCOUNT": "ip_main",
        }
        self.pending = {
            "pay_safetest01": {
                "user_id": "1001",
                "status": "pending",
                "method": "Vodafone Cash",
                "phone": "01012345678",
                "amount_egp": 5,
                "currency": "EGP",
                "time": self.now,
            }
        }

    def test_requires_explicit_production_mode_and_distinct_key(self):
        gateway = FakeGateway()
        off = dict(self.env, REAL_PAYMENT_SYNC_ENABLED="0")
        self.assertEqual(real_order_sync.sync_pending_orders(self.pending, environ=off,
                                                               http_call=gateway)["reason"], "disabled")
        self.assertFalse(gateway.calls)
        unsafe = dict(self.env, REAL_PAYMENT_GATEWAY_URL="https://smart-cash-gateway-sandbox.emadcode.workers.dev")
        self.assertEqual(real_order_sync.sync_pending_orders(self.pending, environ=unsafe,
                                                               http_call=gateway)["reason"], "sandbox_url_refused")
        self.assertFalse(gateway.calls)
        missing = dict(self.env, REAL_PAYMENT_GATEWAY_API_KEY="")
        self.assertEqual(real_order_sync.sync_pending_orders(self.pending, environ=missing,
                                                               http_call=gateway)["reason"], "missing_production_configuration")
        not_production = FakeGateway(mode="sandbox")
        rejected = real_order_sync.sync_pending_orders(self.pending, environ=self.env,
                                                        http_call=not_production, now=self.now)
        self.assertEqual(rejected["reason"], "production_mode_not_confirmed")
        self.assertEqual(len(not_production.calls), 1)

    def test_evidence_only_request_mirroring_without_credit(self):
        gateway = FakeGateway()
        result = real_order_sync.sync_pending_orders(self.pending, environ=self.env,
                                                      http_call=gateway, now=self.now)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["mirrored"], 1)
        self.assertFalse(result["real_credit_applied"])
        payload = gateway.calls[1][2]
        self.assertEqual(payload["external_id"], "pay_safetest01")
        self.assertEqual(payload["amount"], 500)
        self.assertEqual(payload["provider"], "vodafone")
        self.assertEqual(payload["account"], "wallet1")
        self.assertEqual(payload["ref"], "")
        self.assertEqual(payload["sender"], "01012345678")
        self.assertNotIn("approved", payload)
        self.assertNotIn("amount_egp", payload)

    def test_instapay_full_name_without_receipt_and_terminal_state(self):
        gateway = FakeGateway()
        pending = {
            "pay_insta123": {
                "user_id": "1002",
                "status": "approved",
                "method": "InstaPay",
                "sender_name": "محمد أحمد علي",
                "amount": "20.50",
                "time": self.now,
            }
        }
        result = real_order_sync.sync_pending_orders(pending, environ=self.env,
                                                      http_call=gateway, now=self.now)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["statuses_updated"], 1)
        self.assertEqual(gateway.calls[1][2]["sender"], "محمد أحمد علي")
        self.assertEqual(gateway.calls[1][2]["amount"], 2050)
        self.assertEqual(gateway.calls[2][2]["status"], "completed")

    def test_rejects_bad_amount_and_unknown_receiving_rail(self):
        wrong = dict(self.pending["pay_safetest01"], amount_egp="inf")
        self.assertIsNone(real_order_sync.build_real_order("pay_safetest01", wrong,
                                                            self.env, now=self.now))
        wrong["amount_egp"] = 5
        wrong["method"] = "unrecognized provider"
        self.assertIsNone(real_order_sync.build_real_order("pay_safetest01", wrong,
                                                            self.env, now=self.now))

    def test_persistent_cursor_rotates_old_and_new_eligible_requests(self):
        pending = {
            f"pay_{i:04d}": dict(self.pending["pay_safetest01"], time=self.now - 100 + i)
            for i in range(9)
        }
        pending["unrelated"] = {"time": self.now, "method": "not supported"}
        with tempfile.TemporaryDirectory() as directory:
            env = dict(self.env, REAL_PAYMENT_SYNC_CURSOR_FILE=str(Path(directory)/"cursor.json"))
            seen = set()
            for _ in range(3):
                gateway = FakeGateway()
                result = real_order_sync.sync_pending_orders(pending,environ=env,http_call=gateway,max_orders=3,now=self.now)
                self.assertTrue(result["ok"])
                self.assertTrue(result["cursor_saved"])
                seen.update(body["external_id"] for _,url,body in gateway.calls if url.endswith("/v1/real/orders"))
            self.assertEqual(seen,set(pending)-{"unrelated"})


class LegacyCreditGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = (Path(__file__).resolve().parents[1] / "bot.py").read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.src)

    def test_observed_notification_handler_has_no_balance_credit_calls(self):
        func = next(node for node in self.tree.body if isinstance(node, ast.FunctionDef)
                    and node.name == "process_incoming_payment_notification")
        called = [node.func.id for node in ast.walk(func)
                  if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)]
        self.assertNotIn("_atomic_claim_payment_tx", called)
        self.assertNotIn("update_balance", called)
        self.assertNotIn("save_db", called)

    def test_legacy_credit_helper_blocks_non_admin_sources(self):
        func = next(node for node in self.tree.body if isinstance(node, ast.FunctionDef)
                    and node.name == "_atomic_claim_payment_tx")
        module = ast.Module(body=[func], type_ignores=[])
        ast.fix_missing_locations(module)
        namespace = {}
        exec(compile(module, "bot.py", "exec"), namespace)
        for source in ("Notification", "PhoneSMSAutoMatch", "BinancePayAPI",
                       "ReceiptNotifMatch", "DelayedReconcile", "AutoPhone", "Claim"):
            with self.subTest(source=source):
                self.assertEqual(namespace["_atomic_claim_payment_tx"](
                    "1001", "event123", 100, source=source), (False, 0.0, None))


if __name__ == "__main__":
    unittest.main()
