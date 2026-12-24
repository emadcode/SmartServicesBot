import ast
import tempfile
import time
import unittest
from pathlib import Path
from smart_core import auto_recharge as ar
from smart_core import real_order_sync as mirror

class CrossChannelTests(unittest.TestCase):
    def setUp(self):
        self.now = int(time.time())
        self.req = {
            "user_id": "fixture_user", "status": "pending", "method": "InstaPay (إنستاباي)",
            "receiving_provider": "vodafone", "receiving_account": "wallet1",
            "phone": "01012345678", "sender_phone_claim":"01012345678",
            "photo_id":"fictional_photo", "ref":"SENDREF123", "sending_reference":"SENDREF123",
            "amount_egp": 100.0, "time": self.now-10, "currency":"EGP"
        }
        self.event = {"event_id":"fixture_event", "device":"fixture_device",
                      "provider":"vodafone","account":"wallet1","sender":"01012345678",
                      "ref":"RECVREF456","source":"sms","device_source_allowed":True,
                      "amount":10000,"occurred":self.now, "external_id":"fixture_req"}

    def test_cross_channel_mirror_uses_receiving_wallet_not_sending_ref(self):
        env={"REAL_PAYMENT_VODAFONE_ACCOUNT":"wallet1"}
        payload,status=mirror.build_real_order("fixture_req",self.req,env,now=self.now)
        self.assertEqual(status,"pending")
        self.assertEqual((payload["provider"],payload["account"],payload["ref"]),("vodafone","wallet1",""))
        self.assertEqual(payload["sender"],"01012345678")
        orange={**self.req,"receiving_provider":"orange","receiving_account":"orange1"}
        self.assertEqual(mirror.build_real_order("fixture_req",orange,{"REAL_PAYMENT_ORANGE_ACCOUNT":"orange1"},now=self.now)[0]["provider"],"orange")
        direct={**self.req,"receiving_provider":"instapay","receiving_account":"ip_main"}
        self.assertIsNone(mirror.build_real_order("fixture_req",direct,env,now=self.now))

    def test_cross_channel_different_provider_references_credit_once_in_sandbox(self):
        with tempfile.TemporaryDirectory() as d:
            kwargs={"mode":"sandbox","wallet_allowlist":["wallet1"],"now_ts":self.now}
            res=ar.evaluate_and_process_candidate(d,self.event,{"fixture_req":self.req},**kwargs)
            self.assertTrue(res.get("credited"),res)
            self.assertEqual(ar.get_sandbox_balance_egp(d,"fixture_user"),100.0)
            result=ar.evaluate_and_process_candidate(d,self.event,{"fixture_req":self.req},**kwargs)
            self.assertFalse(result.get("credited"),result)
            self.assertEqual(ar.get_sandbox_balance_egp(d,"fixture_user"),100.0)
    def test_names_and_receipts_not_financial_binding(self):
        self.assertTrue(ar.supplementary_name_match("محمد أحمد علي","MOHAMMAD AHMED"))
        self.assertFalse(ar.supplementary_name_match("محمد أحمد","Different Person"))
        with tempfile.TemporaryDirectory() as d:
            only_name={**self.req,"phone":"محمد أحمد علي","sender_phone_claim":"","sender_name":"محمد أحمد علي"}
            self.assertIsNone(mirror.build_real_order("fixture_req",only_name,{"REAL_PAYMENT_VODAFONE_ACCOUNT":"wallet1"},now=self.now))
            res=ar.evaluate_and_process_candidate(d,self.event,{"fixture_req":only_name},mode="sandbox",now_ts=self.now)
            self.assertFalse(res.get("credited"))
            self.assertEqual(ar.get_sandbox_balance_egp(d,"fixture_user"),0)
            wrong={**self.req,"receiving_ref":"DIFFERENT_CANONICAL_REF"}
            self.assertFalse(ar.evaluate_and_process_candidate(d,self.event,{"fixture_req":wrong},mode="sandbox",now_ts=self.now).get("credited"))
            review={**self.req,"receipt_review_required":True}
            self.assertFalse(ar.evaluate_and_process_candidate(d,self.event,{"fixture_req":review},mode="sandbox",now_ts=self.now).get("credited"))
            untrusted={**self.event,"device_source_allowed":False}
            self.assertFalse(ar.evaluate_and_process_candidate(d,untrusted,{"fixture_req":self.req},mode="sandbox",now_ts=self.now).get("credited"))

    def test_receipt_self_fingerprint_can_only_be_excluded_by_current_request(self):
        with tempfile.TemporaryDirectory() as d:
            ar.register_receipt_fingerprint(d,"current",user_id="one",file_unique_id="file1",sha256_hex="a"*64,dhash_hex="b"*16)
            self.assertIsNotNone(ar.find_duplicate_fingerprint(d,file_unique_id="file1"))
            self.assertIsNone(ar.find_duplicate_fingerprint(d,file_unique_id="file1",sha256_hex="a"*64,dhash_hex="b"*16,exclude_req_id="current"))
            ar.register_receipt_fingerprint(d,"other",user_id="two",file_unique_id="file2",sha256_hex="a"*64)
            self.assertEqual(ar.find_duplicate_fingerprint(d,sha256_hex="a"*64,exclude_req_id="current")["req_id"],"other")
    def test_bot_syntax_and_final_duplicate_check(self):
        src=Path(__file__).resolve().parents[1].joinpath("bot.py").read_text(encoding="utf-8")
        tree=ast.parse(src)
        process=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="process_receipt_image")
        self.assertTrue(any(isinstance(n,ast.Call) and any(k.arg=="exclude_req_id" for k in n.keywords) for n in ast.walk(process)))

    def test_orphaned_receipt_recovery_only_reopens_for_review(self):
        import threading
        from types import SimpleNamespace
        src=Path(__file__).resolve().parents[1].joinpath("bot.py").read_text(encoding="utf-8")
        tree=ast.parse(src)
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="_recover_orphaned_cross_channel_receipts")
        orphan={**self.req,"status":"superseded_by_receipt_photo","user_msg_id":55}
        other={**self.req,"user_id":"other","status":"superseded_by_receipt_photo","user_msg_id":56}
        newer={**self.req,"user_id":"other","status":"pending"}
        pending={"original":orphan,"other":other,"newer":newer, "unrelated_completed":{**self.req,"user_id":"1001","status":"completed_ai","amount_egp":5.0,"time":self.now-60}}
        edits=[]
        class Markup:
            def add(self,*args): return self
        ns={"time":time,"DB_LOCK":threading.RLock(),"PENDING_PAYMENTS":pending,
            "smart_auto_recharge":ar,"save_json_file":lambda *args:None,"PENDING_PAYMENTS_FILE":"unused",
            "bot":SimpleNamespace(edit_message_text=lambda *args,**kwargs:edits.append(kwargs)),
            "InlineKeyboardMarkup":Markup,"InlineKeyboardButton":lambda *args,**kwargs:None,
            "logger":SimpleNamespace(warning=lambda *args:None)}
        exec(compile(ast.Module(body=[fn],type_ignores=[]),"bot.py","exec"),ns)
        # use numeric fixture id as Telegram chat id
        orphan["user_id"]="1001"
        ns["_recover_orphaned_cross_channel_receipts"]()
        self.assertEqual(orphan["status"],"pending")
        self.assertTrue(orphan["receipt_review_required"])
        self.assertEqual(other["status"],"superseded_by_receipt_photo")
        self.assertEqual(len(edits),1)
        self.assertEqual(edits[0]["message_id"],55)
        self.assertIsNone(mirror.build_real_order("original",orphan,{"REAL_PAYMENT_VODAFONE_ACCOUNT":"wallet1"},now=self.now))

    def test_cancel_recharge_never_enters_withdrawal_or_deducts_balance(self):
        import threading
        from types import SimpleNamespace
        from unittest.mock import Mock
        src = Path(__file__).resolve().parents[1].joinpath("bot.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "cancel_recharge")
        fn.decorator_list = []
        for withdrawal_sessions in ({}, {101: {"amount": 125.0}}):
            with self.subTest(withdrawal_sessions=withdrawal_sessions):
                expected_withdrawal_sessions = {k: v.copy() for k, v in withdrawal_sessions.items()}
                bot = Mock()
                expire = Mock()
                del_session = Mock()
                deduct = Mock(side_effect=AssertionError("Recharge cancellation attempted a debit"))
                withdrawals = {}
                sandbox_sessions = {101: {"amount": 100}}
                ns = {"bot": bot, "_expire_user_pending_payments": expire, "_del_pay_sess": del_session,
                      "_SANDBOX_LOCK": threading.RLock(), "_SANDBOX_PAY_SESSIONS": sandbox_sessions,
                      "main_menu": lambda _uid: "fixture-menu", "try_deduct": deduct,
                      "USER_WITHDRAWALS": withdrawals, "user_withdraw_data": withdrawal_sessions}
                exec(compile(ast.Module(body=[fn], type_ignores=[]), "bot.py", "exec"), ns)
                call = SimpleNamespace(id="fixture-callback", message=SimpleNamespace(chat=SimpleNamespace(id=101), message_id=7))
                ns["cancel_recharge"](call)
                bot.clear_step_handler_by_chat_id.assert_called_once_with(101)
                expire.assert_called_once_with(101, reason="cancelled")
                del_session.assert_called_once_with(101)
                bot.send_message.assert_called_once_with(101, "❌ تم إلغاء عملية الشحن.", reply_markup="fixture-menu")
                deduct.assert_not_called()
                self.assertEqual(withdrawals, {})
                self.assertEqual(sandbox_sessions, {})
                self.assertEqual(withdrawal_sessions, expected_withdrawal_sessions)

    def test_retry_label_follows_sending_method_and_preserves_request(self):
        import re
        import threading
        from types import SimpleNamespace
        from unittest.mock import Mock
        src = Path(__file__).resolve().parents[1].joinpath("bot.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        names = {"_is_wallet_phone_payment", "_payment_retry_uses_number", "_build_user_payment_pending_view", "handle_recheck_payment"}
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        for f in functions:
            f.decorator_list = []
        class Markup:
            def __init__(self, **kwargs): self.buttons = []
            def add(self, *buttons): self.buttons.extend(buttons); return self
        id_ = "fixture-request"
        insta = {**self.req, "user_id": "101", "phone": "Sample Full Name", "sender_phone_claim": "Sample Full Name"}
        pending = {id_: insta}
        bot = Mock()
        th = Mock()
        mirror_sync = Mock()
        ns = {"re": re, "PENDING_PAYMENTS": pending, "DB_LOCK": threading.RLock(), "bot": bot,
              "threading": SimpleNamespace(Thread=th), "smart_auto_recharge": ar,
              "InlineKeyboardMarkup": Markup,
              "InlineKeyboardButton": lambda label, callback_data: (label, callback_data),
              "get_user_lang_curr": lambda _uid: ("ar", "EGP"),
              "_sync_production_pending_mirror": mirror_sync}
        exec(compile(ast.Module(body=functions, type_ignores=[]), "bot.py", "exec"), ns)
        view = ns["_build_user_payment_pending_view"]
        txt, keyboard = view(id_, lg="ar", has_photo=False)
        self.assertIn(("🔄 إعادة المحاولة", f"recheck_pay_{id_}"), keyboard.buttons)
        self.assertFalse(any("رقم" in label or callback.startswith("edit_pay_phone_") for label, callback in keyboard.buttons))
        self.assertNotIn("تم استلام الإيصال", txt)
        self.assertIn(("🔄 Retry", f"recheck_pay_{id_}"), view(id_, lg="en", has_photo=True)[1].buttons)
        original = insta.copy()
        call = SimpleNamespace(id="fixture", data=f"recheck_pay_{id_}", message=SimpleNamespace(chat=SimpleNamespace(id=101), message_id=88))
        ns["handle_recheck_payment"](call)
        self.assertEqual(pending[id_], original)
        bot.edit_message_text.assert_called_once()
        bot.send_message.assert_not_called()
        th.assert_called_once_with(target=mirror_sync, daemon=True)
        # Cancelled requests cannot be rechecked or re-created with a stale button.
        th.reset_mock()
        pending[id_]["status"] = "cancelled"
        ns["handle_recheck_payment"](call)
        th.assert_not_called()
        pending[id_] = {**self.req, "method": "فودافون كاش ومحافظ إلكترونية", "phone": "01012345678", "sender_phone_claim": "01012345678"}
        _, phone_keyboard = view(id_, lg="ar", has_photo=False)
        self.assertIn(("🔄 إعادة التحقق من الرقم", f"recheck_pay_{id_}"), phone_keyboard.buttons)
        self.assertTrue(any(callback.startswith("edit_pay_phone_") for label, callback in phone_keyboard.buttons))

class SandboxWalletIntentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = self.tmp.name
        self.ts = int(time.time())

    def tearDown(self):
        self.tmp.cleanup()

    def issue(self, uid="fixture-user", name="Sample Alpha Beta", amount=10):
        res = ar.issue_sandbox_wallet_intent(self.data_dir, uid, name, amount,
                                            "vodafone", "fixture-wallet", now_ts=self.ts)
        self.assertTrue(res["ok"], res)
        return res

    def event(self, intent, **updates):
        return {
            "external_id": intent["req_id"], "event_id": "fixture-event-" + intent["req_id"],
            "device": "fictional-phone", "provider": "vodafone", "account": "fixture-wallet",
            "sender": "01012345678", "sender_name": "SAMPLE ALPHA BETA",
            "ref": "FIXTURE-INCOMING-" + intent["req_id"], "amount": intent["amount_piastres"],
            "source": "sms", "device_source_allowed": True, "occurred": self.ts + 60,
            **updates,
        }

    def evaluate(self, intent, candidate=None, receipt=None, **kwargs):
        return ar.evaluate_and_process_candidate(
            self.data_dir, candidate if candidate is not None else self.event(intent),
            {intent["req_id"]: intent["pending"]}, mode="sandbox",
            sandbox_wallet_intent=True, supplemental_receipt=receipt,
            wallet_allowlist=["fixture-wallet"], now_ts=self.ts + 70, **kwargs)

    def test_actual_incoming_evidence_requires_reserved_amount_and_official_name(self):
        intent = self.issue()
        self.assertTrue(1001 <= intent["amount_piastres"] <= 1099)
        receipt = {"amount_egp": intent["payable_egp"], "sender_name": "Sample Alpha",
                   "receiving_account": "fixture-wallet", "transaction_ref": "FICTIONAL-SENDING-REF"}
        res = self.evaluate(intent, receipt=receipt)
        self.assertTrue(res["credited"], res)
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "fixture-user"), intent["payable_egp"])
        duplicate = self.evaluate(intent, receipt=receipt)
        self.assertTrue(duplicate.get("duplicate"), duplicate)
        self.assertFalse(duplicate.get("credited"))
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "fixture-user"), intent["payable_egp"])
        # An altered receipt or new incoming reference cannot credit a consumed intent again.
        again = self.evaluate(intent, self.event(intent, ref="FICTIONAL-OTHER-REF", event_id="other-event"))
        self.assertFalse(again.get("credited"))

    def test_concurrent_reservations_exclusive_and_concurrent_retry_only_once(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=8) as pool:
            reservations = list(pool.map(lambda n: self.issue(uid=f"fixture-user-{n}"), range(8)))
        self.assertEqual(len(set(x["amount_piastres"] for x in reservations)), 8)
        first = reservations[0]
        second = reservations[1]
        other = self.evaluate(first, self.event(first, external_id=second["req_id"]))
        self.assertFalse(other.get("credited"), other)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: self.evaluate(first), range(16)))
        self.assertEqual(sum(bool(x.get("credited")) for x in results), 1)
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, first["pending"]["user_id"]), first["payable_egp"])
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, second["pending"]["user_id"]), 0)

    def test_review_if_no_real_incoming_proof_or_mismatch(self):
        intent = self.issue()
        cases = [
            {"source": "screenshot"},
            {"source": "notification"},
            {"device_source_allowed": False},
            {"sender_name": "Sample Alpha"},  # partial alone never authorizes
            {"sender_name": "Different Person"},
            {"sender_name": ""},
            {"amount": 1000},  # nominal amount instead of the assigned challenge
            {"account": "another-wallet"},
            {"occurred": self.ts - 1},
            {"external_id": "wrong-request"},
        ]
        for change in cases:
            with self.subTest(change=change):
                result = self.evaluate(intent, self.event(intent, **change))
                self.assertFalse(result.get("credited"), result)
        wrong_receipt = {"amount_egp": intent["payable_egp"], "sender_name": "Different Person"}
        self.assertFalse(self.evaluate(intent, receipt=wrong_receipt).get("credited"))
        tampered = {**intent, "pending": {**intent["pending"], "user_id": "another-customer"}}
        self.assertFalse(self.evaluate(tampered).get("credited"))
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "fixture-user"), 0)
        self.assertTrue(self.evaluate(intent).get("credited"))  # screenshot is not required once binding is safe

    def test_cancellation_holds_amount_and_production_gate_is_closed(self):
        from unittest.mock import Mock
        intent = self.issue()
        self.assertTrue(ar.cancel_sandbox_wallet_intent(self.data_dir, intent["req_id"], "fixture-user"))
        self.assertFalse(self.evaluate(intent).get("credited"))
        new_intent = self.issue()
        self.assertNotEqual(new_intent["amount_piastres"], intent["amount_piastres"])
        callback = Mock(side_effect=AssertionError("Real credit must never run"))
        result = ar.evaluate_and_process_candidate(
            self.data_dir, self.event(new_intent), {new_intent["req_id"]: new_intent["pending"]},
            mode="production", auto_credit_env_enabled=True, sandbox_wallet_intent=True,
            credit_fn=callback, now_ts=self.ts + 70)
        self.assertEqual(result.get("reason"), "sandbox_intent_only")
        callback.assert_not_called()
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "fixture-user"), 0)

    def test_range_edges_and_no_double_active_order(self):
        for amount in (5, 500):
            intent = self.issue(uid=f"fixture-edge-{amount}", amount=amount)
            self.assertTrue(500 <= intent["amount_piastres"] <= 50000)
            dup = ar.issue_sandbox_wallet_intent(self.data_dir, f"fixture-edge-{amount}", "Sample Alpha Beta", amount,
                                                  "vodafone", "fixture-wallet", now_ts=self.ts)
            self.assertEqual(dup["reason"], "existing_active_intent")

if __name__=="__main__":
    unittest.main()
