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

    def test_customer_demo_balance_and_sync_pending_orders_throttle(self):
        gw.save_api_key(self.dir, self.key)
        oid = "66666666-6666-4666-8666-666666666666"
        ev_id = "77777777-7777-4777-8777-777777777777"
        remote_pending = {
            "id": oid,
            "external_id": "ord_sync_1",
            "customer": "tg_999",
            "provider": "vodafone",
            "account": "wallet1",
            "sender": "01012345678",
            "ref": "SYNCREF1",
            "amount": 500,
            "status": "pending",
        }
        with patch.object(gw, "_http_call", return_value=FakeResp(200, remote_pending)):
            gw.create_order(
                self.dir,
                external_id="ord_sync_1",
                customer="tg_999",
                provider="vodafone",
                account="wallet1",
                sender="01012345678",
                ref="SYNCREF1",
                amount_egp=5,
            )
        self.assertEqual(gw.get_customer_demo_balance(self.dir, "tg_999")["balance_egp"], 0.0)
        self.assertEqual(gw.get_order(self.dir, external_id="ord_sync_1")["status"], "pending")

        gw._LAST_SYNC_TS = 0.0
        remote_credited = dict(remote_pending, status="demo_credited", event_id=ev_id)
        with patch.object(gw, "_http_call", return_value=FakeResp(200, remote_credited)):
            s1 = gw.sync_pending_orders(self.dir, max_orders=5, min_interval_sec=3.0)
            s2 = gw.sync_pending_orders(self.dir, max_orders=5, min_interval_sec=3.0)
        self.assertTrue(s1["ok"])
        self.assertEqual(s1["synced"], 1)
        self.assertEqual(s1["updated"], [{"external_id": "ord_sync_1", "status": "demo_credited"}])
        self.assertEqual(s2["skipped"], "throttled")
        self.assertEqual(gw.get_customer_demo_balance(self.dir, "tg_999")["balance_egp"], 5.0)
        self.assertFalse(gw.get_customer_demo_balance(self.dir, "tg_999")["real_credit"])

    def test_telegram_sandbox_flow_isolated_from_legacy_payments(self):
        import types
        import importlib.util
        from pathlib import Path

        bot_path = Path(__file__).resolve().parents[1] / "bot.py"
        bot_src = bot_path.read_text(encoding="utf-8")
        # Extract Telegram sandbox section + menu markup without booting polling/Flask
        self.assertIn('callback_data="recharge_gate_sandbox"', bot_src)
        self.assertIn('def _handle_sandbox_sender_input(', bot_src)
        self.assertIn('def _start_sandbox_order_watcher(', bot_src)
        self.assertIn('def handle_sandbox_poll_cb(', bot_src)
        self.assertIn('def handle_sandbox_stop_cb(', bot_src)
        self.assertIn('sync=sync_flag', bot_src)

        # Load isolated helpers from bot.py source by executing only the sandbox block
        start_marker = "# ==================== Telegram SmartCashGateway (Isolated Sandbox) ===================="
        end_marker = "@bot.callback_query_handler(func=lambda call: call.data == 'recharge_gate_binance'"
        block = bot_src[bot_src.index(start_marker):bot_src.index(end_marker)]

        sent_msgs = []
        edited_msgs = []
        answered_cbs = []
        admin_alerts = []
        pending_payments = {}
        users_db = {"555123": {"balance": 0.0}}

        class FakeMsgObj:
            def __init__(self, mid, chat_id, text=""):
                self.message_id = mid
                self.chat = types.SimpleNamespace(id=chat_id)
                self.text = text

        class FakeBot:
            def message_handler(self, **_kw):
                return lambda fn: fn

            def callback_query_handler(self, **_kw):
                return lambda fn: fn

            def send_message(self, chat_id, text, reply_markup=None, parse_mode=None):
                mid = 100 + len(sent_msgs)
                sent_msgs.append({"chat_id": chat_id, "message_id": mid, "text": text, "reply_markup": reply_markup})
                return FakeMsgObj(mid, chat_id, text)

            def edit_message_text(self, text, chat_id, message_id, reply_markup=None, parse_mode=None):
                edited_msgs.append({"chat_id": chat_id, "message_id": message_id, "text": text, "reply_markup": reply_markup})

            def answer_callback_query(self, cid, text="", show_alert=False):
                answered_cbs.append({"cid": cid, "text": text, "show_alert": show_alert})

            def clear_step_handler_by_chat_id(self, _cid):
                pass

        import logging, re, threading, time, uuid
        from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton

        ns = {
            "bot": FakeBot(),
            "smart_cash_gw": gw,
            "DATA_DIR": self.dir,
            "threading": threading,
            "time": time,
            "uuid": uuid,
            "re": re,
            "logger": logging.getLogger("test_sb"),
            "InlineKeyboardMarkup": InlineKeyboardMarkup,
            "InlineKeyboardButton": InlineKeyboardButton,
            "ARABIC_DIGITS_TRANS": str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"),
            "_route_if_menu_or_command": lambda _m: False,
            "_set_next_step_only": lambda *_a, **_kw: None,
            "main_menu": lambda _uid: None,
            "parse_amount": lambda t: float(t),
            "notify_admin": lambda *a, **kw: admin_alerts.append((a, kw)),
            "PENDING_PAYMENTS": pending_payments,
            "USERS_DB": users_db,
        }
        exec(block, ns)

        gw.save_api_key(self.dir, self.key)
        gw.save_config(self.dir, {"enabled": True, "default_provider": "vodafone", "default_account": "wallet1"})

        uid = 555123
        ns["_SANDBOX_PAY_SESSIONS"][uid] = {"amount": 5.0, "provider": "vodafone", "account": "wallet1"}
        created_payloads = []

        def fake_http(method, url, headers=None, json_body=None, timeout=12.0):
            if method == "POST" and url.endswith("/v1/orders"):
                created_payloads.append(json_body)
                return FakeResp(200, {
                    "id": "88888888-8888-4888-8888-888888888888",
                    "external_id": json_body["external_id"],
                    "customer": json_body["customer"],
                    "provider": json_body["provider"],
                    "account": json_body["account"],
                    "sender": json_body["sender"],
                    "ref": json_body["ref"],
                    "amount": json_body["amount"],
                    "status": "pending",
                })
            return FakeResp(404, {"error": "not_found"})

        with patch.object(gw, "_http_call", side_effect=fake_http):
            res = ns["_handle_sandbox_sender_input"](FakeMsgObj(1, uid, "01012345678"), start_watcher=False)

        self.assertTrue(res["ok"])
        self.assertEqual(res["status"], "pending")
        self.assertEqual(len(created_payloads), 1)
        p0 = created_payloads[0]
        self.assertEqual(p0["provider"], "vodafone")
        self.assertEqual(p0["account"], "wallet1")
        self.assertEqual(p0["amount"], 500)
        self.assertEqual(p0["sender"], "01012345678")
        # Legacy system completely untouched
        self.assertEqual(pending_payments, {})
        self.assertEqual(admin_alerts, [])
        self.assertEqual(users_db["555123"]["balance"], 0.0)
        ext_id = p0["external_id"]

        # Watcher polls pending -> demo_credited
        credited_remote = {
            "id": "88888888-8888-4888-8888-888888888888",
            "external_id": ext_id,
            "customer": f"tg_{uid}",
            "provider": "vodafone",
            "account": "wallet1",
            "sender": "01012345678",
            "ref": p0["ref"],
            "amount": 500,
            "status": "demo_credited",
            "event_id": "99999999-9999-4999-8999-999999999999",
        }
        with patch.object(gw, "_http_call", return_value=FakeResp(200, credited_remote)):
            th = ns["_start_sandbox_order_watcher"](uid, sent_msgs[0]["message_id"], ext_id, poll_intervals=(0.01,))
            th.join(timeout=3)
        self.assertTrue(any("✅" in m["text"] and "5.00 EGP" in m["text"] for m in edited_msgs))
        self.assertEqual(users_db["555123"]["balance"], 0.0)

        # Manual re-poll blocks duplicate credit
        call_obj = types.SimpleNamespace(id="cb1", data=f"cg_sb_poll_{ext_id}", message=FakeMsgObj(sent_msgs[0]["message_id"], uid))
        with patch.object(gw, "_http_call", return_value=FakeResp(200, credited_remote)):
            ns["handle_sandbox_poll_cb"](call_obj)
        self.assertEqual(gw.get_customer_demo_balance(self.dir, f"tg_{uid}")["balance_egp"], 5.0)
        self.assertTrue(any("مكرر" in c["text"] for c in answered_cbs))

        # SMS review_required order never credits
        ns["_SANDBOX_PAY_SESSIONS"][uid] = {"amount": 5.0, "provider": "vodafone", "account": "wallet1"}
        sms_oid = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
        with patch.object(gw, "_http_call", side_effect=lambda m, u, **_kw: FakeResp(200, {
            "id": sms_oid, "external_id": _kw["json_body"]["external_id"], "customer": f"tg_{uid}",
            "provider": "vodafone", "account": "wallet1", "sender": "01011112222",
            "ref": _kw["json_body"]["ref"], "amount": 500, "status": "pending",
        })):
            sms_res = ns["_handle_sandbox_sender_input"](FakeMsgObj(2, uid, "01011112222 SMSREF55"), start_watcher=False)
        sms_ext = sms_res["order"]["external_id"]
        with patch.object(gw, "_http_call", return_value=FakeResp(200, {
            "id": sms_oid, "external_id": sms_ext, "customer": f"tg_{uid}",
            "provider": "vodafone", "account": "wallet1", "sender": "01011112222",
            "ref": "SMSREF55", "amount": 500, "status": "review_required",
            "event_id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
        })):
            th2 = ns["_start_sandbox_order_watcher"](uid, sent_msgs[-1]["message_id"], sms_ext, poll_intervals=(0.01,))
            th2.join(timeout=3)
        self.assertTrue(any("review_required" in m["text"] or "SMS" in m["text"] for m in edited_msgs[-1:]))
        self.assertEqual(gw.get_customer_demo_balance(self.dir, f"tg_{uid}")["balance_egp"], 5.0)
        self.assertEqual(users_db["555123"]["balance"], 0.0)

        # Timeout & Error states in watcher
        with patch.object(gw, "_http_call", return_value=FakeResp(200, {
            "id": sms_oid, "external_id": sms_ext, "customer": f"tg_{uid}",
            "provider": "vodafone", "account": "wallet1", "sender": "01011112222",
            "ref": "SMSREF55", "amount": 500, "status": "pending",
        })):
            th3 = ns["_start_sandbox_order_watcher"](uid, sent_msgs[-1]["message_id"], sms_ext, poll_intervals=(0.01,))
            th3.join(timeout=3)
        self.assertIn("⌛", edited_msgs[-1]["text"])

        with patch.object(gw, "_http_call", side_effect=RuntimeError("network_down")):
            th4 = ns["_start_sandbox_order_watcher"](uid, sent_msgs[-1]["message_id"], sms_ext, poll_intervals=(0.01, 0.01, 0.01))
            th4.join(timeout=3)
        self.assertIn("تعذر متابعة الطلب", edited_msgs[-1]["text"])


if __name__ == "__main__":
    unittest.main()
