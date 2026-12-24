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

if __name__=="__main__":
    unittest.main()
