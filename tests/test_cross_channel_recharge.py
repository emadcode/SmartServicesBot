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
    def test_owner_name_automatically_uses_authenticated_payer_and_receiving_ref(self):
        owner="1234567"
        req={**self.req,"user_id":owner,"phone":"Sample Alpha","sender_phone_claim":"Sample Alpha",
             "owner_self_checkout_at":self.now-20}
        req.pop("photo_id",None)
        args=(owner,"01012345678","wallet1",self.now)
        prepared=ar.prepare_owner_self_name_claim(req,*args)
        self.assertTrue(prepared["owner_self_auto_name"])
        self.assertEqual(prepared["sender_phone_claim"],"01012345678")
        self.assertFalse(prepared.get("receiving_ref"))
        self.assertIsNone(ar.prepare_owner_self_name_claim({**req,"user_id":"other"},*args))
        self.assertIsNone(ar.prepare_owner_self_name_claim({**req,"receipt_review_required":True},*args))
        self.assertIsNone(ar.prepare_owner_self_name_claim({**req,"status":"cancelled"},*args))
        self.assertIsNone(ar.prepare_owner_self_name_claim({**req,"photo_id":"fake"},*args))
        photo={**req,"phone":"","sender_phone_claim":"","photo_id":"checked","sender_name":"Sample Alpha",
               "owner_self_photo_fields_ok":True}
        self.assertIsNotNone(ar.prepare_owner_self_name_claim(photo,*args))
        event={**self.event,"customer":owner,"ref":"000000000123","sender_name":"SAMPLE ALPHA BETA"}
        self.assertTrue(ar.owner_self_recharge_allowed(prepared,event,*args[:3]))
        for bad in ({"occurred":self.now-21},{"sender_name":"Other User"},{"amount":9900},
                    {"device_source_allowed":False},{"customer":"other"},{"source":"notification"}):
            self.assertFalse(ar.owner_self_recharge_allowed(prepared,{**event,**bad},*args[:3]))
        with tempfile.TemporaryDirectory() as d:
            kwargs={"mode":"sandbox","now_ts":self.now,"wallet_allowlist":["wallet1"]}
            self.assertTrue(ar.evaluate_and_process_candidate(d,event,{"fixture_req":prepared},**kwargs)["credited"])
            self.assertFalse(ar.evaluate_and_process_candidate(d,event,{"fixture_req":prepared},**kwargs)["credited"])
            self.assertEqual(ar.get_sandbox_balance_egp(d,owner),100.0)

    def test_owner_self_exact_reference_is_not_a_public_phone_bypass(self):
        owner="1234567"
        req={**self.req,"user_id":owner,"receiving_ref":"000000000123",
             "owner_self_authorized_by":owner,"sender_name_claim":"Sample Alpha"}
        event={**self.event,"customer":owner,"ref":"000000000123","sender_name":"SAMPLE ALPHA BETA"}
        args=(owner,"01012345678","wallet1")
        self.assertTrue(ar.owner_self_recharge_allowed(req,event,*args))
        for bad in ({"user_id":"other"},{"owner_self_authorized_by":"other"},{"receiving_ref":""},
                    {"receipt_review_required":True},{"status":"cancelled"},{"amount_egp":99.0}):
            self.assertFalse(ar.owner_self_recharge_allowed({**req,**bad},event,*args))
        for bad in ({"customer":"other"},{"ref":"000000000124"},{"source":"notification"},
                    {"device_source_allowed":False},{"sender_name":"Different User"},{"sender_name":""},
                    {"account":"other"},{"amount":2000}):
            self.assertFalse(ar.owner_self_recharge_allowed(req,{**event,**bad},*args))
        self.assertFalse(ar.owner_self_recharge_allowed(req,event,"other",args[1],args[2]))
        with tempfile.TemporaryDirectory() as d:
            kwargs={"mode":"sandbox","now_ts":self.now,"wallet_allowlist":["wallet1"]}
            self.assertTrue(ar.evaluate_and_process_candidate(d,event,{"fixture_req":req},**kwargs)["credited"])
            self.assertFalse(ar.evaluate_and_process_candidate(d,event,{"fixture_req":req},**kwargs)["credited"])
            self.assertEqual(ar.get_sandbox_balance_egp(d,owner),100.0)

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
        names = {"_is_wallet_phone_payment", "_payment_retry_uses_number", "_cross_channel_sender_details_needed", "_build_user_payment_pending_view", "handle_recheck_payment"}
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        for f in functions:
            f.decorator_list = []
        class Markup:
            def __init__(self, **kwargs): self.buttons = []
            def add(self, *buttons): self.buttons.extend(buttons); return self
        id_ = "fixture-request"
        insta = {**self.req, "user_id": "101", "phone": "Sample Full Name", "sender_phone_claim": "Sample Full Name"}
        insta.pop("photo_id", None)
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
        self.assertFalse(any("رقم" in label for label, callback in keyboard.buttons))
        self.assertFalse(any(cb.startswith("edit_pay_phone_") for _, cb in keyboard.buttons))
        details_needed = ns["_cross_channel_sender_details_needed"]
        self.assertTrue(details_needed(insta))
        self.assertFalse(details_needed({**insta, "photo_id": "fictional"}))
        self.assertFalse(details_needed({**insta, "receipt_review_required": True}))
        self.assertFalse(details_needed({**insta, "wallet_intent_expires": self.now + 60}))
        self.assertFalse(details_needed({**insta, "status": "cancelled"}))
        self.assertFalse(details_needed({**insta, "sender_phone_claim": "01109876543"}))
        corrected = {**insta, "sender_phone_claim": "01109876543", "phone": "01109876543"}
        self.assertIsNone(mirror.build_real_order(id_, insta, {"REAL_PAYMENT_VODAFONE_ACCOUNT":"wallet1"}, now=self.now))
        self.assertEqual(mirror.build_real_order(id_, corrected, {"REAL_PAYMENT_VODAFONE_ACCOUNT":"wallet1"}, now=self.now)[0]["sender"], "01109876543")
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

    def test_receiver_public_phone_is_not_payer_and_other_candidate_is_processed(self):
        import re
        import threading
        from types import SimpleNamespace
        from unittest.mock import Mock
        src = Path(__file__).resolve().parents[1].joinpath("bot.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        names = {"_payment_phone_equals_receiving_wallet", "_run_verified_auto_recharge_cycle"}
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        matcher = Mock(return_value={"credited": False, "state": "fixture-review"})
        ar_stub = SimpleNamespace(normalize_provider=ar.normalize_provider, normalize_sender=ar.normalize_sender,
                                  is_runtime_kill_switch_paused=lambda _: False, wallet_intent_credit_enabled=lambda: False,
                                  evaluate_and_process_candidate=matcher, STATE_REVIEW_REQUIRED=ar.STATE_REVIEW_REQUIRED)
        receiving_phone = "01012345678"
        bad = {"provider": "vodafone", "account": "fixture-wallet", "sender": "+201012345678", "ref": "fixture-own-number"}
        good = {"provider": "vodafone", "account": "fixture-wallet", "sender": "01109876543", "ref": "fixture-other-customer"}
        ns = {"re": re, "smart_auto_recharge": ar_stub, "PAYMENT_NUMBER": receiving_phone,
              "DATA_DIR": "fixture", "DB_LOCK": threading.RLock(), "PENDING_PAYMENTS": {},
              "os": SimpleNamespace(environ={"REAL_PAYMENT_VODAFONE_ACCOUNT": "fixture-wallet"}),
              "_fetch_verified_production_candidates": lambda: {"ok": True, "candidates": [bad, good]},
              "_fetch_direct_instapay_candidates": lambda _: [],
              "_fetch_verified_wallet_payer_candidates": lambda _: [],
              "_atomic_credit_verified_gateway_balance": Mock(), "_notify_verified_auto_recharge": Mock()}
        exec(compile(ast.Module(body=functions, type_ignores=[]), "bot.py", "exec"), ns)
        same = ns["_payment_phone_equals_receiving_wallet"]
        self.assertTrue(same("٠١٠١٢٣٤٥٦٧٨", receiving_phone))
        self.assertFalse(same("Sample Alpha", receiving_phone))
        self.assertFalse(same("01109876543", receiving_phone))
        result = ns["_run_verified_auto_recharge_cycle"]()
        self.assertEqual(result["processed"], 1)
        matcher.assert_called_once()
        self.assertEqual(matcher.call_args.args[1]["ref"], good["ref"])

    def test_instapay_wallet_checkout_explains_direct_account_difference(self):
        src = Path(__file__).resolve().parents[1].joinpath("bot.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "choose_payment_gateway")
        segment = ast.get_source_segment(src, fn)
        self.assertIn("Electronic Wallet", segment)
        self.assertIn("محفظة إلكترونية", segment)
        self.assertIn("Direct InstaPay account transfers require separate bank verification", segment)
        self.assertIn("registered name or receipt", segment)
        self.assertIn("التحويل المباشر لحساب InstaPay يحتاج تحققًا بنكيًا منفصلًا", segment)
        self.assertIn("'receiving_provider': 'vodafone'", segment)

class WalletIntentRechargeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = self.tmp.name
        self.ts = int(time.time())
        self.rid = "wi_fixture"
        self.intent_id = "12345678-1234-1234-1234-123456789abc"
        self.req = {"user_id": "101", "wallet_intent_id": self.intent_id, "wallet_intent_created": self.ts,
                    "wallet_intent_expires": self.ts+900, "wallet_intent_amount_piastres": 1037,
                    "amount_egp": 10.37, "method": "InstaPay (إنستاباي)", "receiving_provider": "vodafone",
                    "receiving_account": "wallet1", "status": "pending", "intent_claim_name": "Sample Alpha"}
        self.event = {"wallet_intent_id": self.intent_id, "external_id": self.rid, "customer": "101",
                      "intent_created": self.ts, "intent_expires": self.ts+900, "provider": "vodafone",
                      "account": "wallet1", "source": "sms", "device": "fixture-phone",
                      "device_source_allowed": True, "event_id": "fixture-wallet-event", "ref": "FIXTURE-VF-REF",
                      "sender": "01012345678", "sender_name": "SAMPLE ALPHA BETA", "amount": 1037,
                      "occurred": self.ts+30}

    def tearDown(self):
        self.tmp.cleanup()

    def evaluate(self, candidate=None, req=None, **kwargs):
        return ar.evaluate_and_process_candidate(self.data_dir, candidate or self.event,
            {self.rid: req or self.req}, mode="sandbox", wallet_intent_enabled=True,
            wallet_allowlist=["wallet1"], now_ts=self.ts+45, **kwargs)

    def test_reserved_amount_and_authentic_name_credit_once(self):
        res = self.evaluate()
        self.assertTrue(res["credited"], res)
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "101"), 10.37)
        res2 = self.evaluate()
        self.assertTrue(res2.get("duplicate"), res2)
        self.assertFalse(res2.get("credited"))
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "101"), 10.37)

    def test_name_only_wrong_intent_and_old_events_cannot_credit(self):
        for changes in ({"wallet_intent_id": ""}, {"wallet_intent_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"},
                        {"customer": "other"}, {"amount": 1000}, {"occurred": self.ts-1}, {"sender_name": "Other Person"},
                        {"device_source_allowed": False}, {"source": "notification"}, {"source": "screenshot"}):
            with self.subTest(changes=changes):
                self.assertFalse(self.evaluate({**self.event, **changes}).get("credited"))
        self.assertFalse(self.evaluate(req={**self.req, "intent_claim_name": ""}).get("credited"))
        self.assertFalse(self.evaluate(req={**self.req, "status": "cancelled"}).get("credited"))
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "101"), 0)

    def test_production_requires_independent_feature_gate(self):
        from unittest.mock import Mock
        credit = Mock(side_effect=AssertionError("No production credit in test"))
        r = ar.evaluate_and_process_candidate(self.data_dir,self.event,{self.rid:self.req},
            mode="production",auto_credit_env_enabled=True,wallet_intent_enabled=False,credit_fn=credit,now_ts=self.ts+45)
        self.assertEqual(r.get("reason"),"wallet_intent_credit_disabled")
        credit.assert_not_called()

    def test_over_limit_intent_remains_verified_review_not_credit(self):
        req={**self.req,"amount_egp":501.37,"wallet_intent_amount_piastres":50137}
        e={**self.event,"amount":50137}
        r=self.evaluate(e,req)
        self.assertFalse(r.get("credited"),r)
        self.assertEqual(r.get("reason"),"exceeds_per_tx_limit")
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir,"101"),0)

    def test_bot_persists_unique_amount_before_showing_customer_and_reuses_request(self):
        import re
        import threading
        import uuid
        from types import SimpleNamespace
        from unittest.mock import Mock
        src=Path(__file__).resolve().parents[1].joinpath("bot.py").read_text(encoding="utf-8")
        tree=ast.parse(src)
        names={"_begin_wallet_intent_checkout","_find_active_wallet_intent"}
        functions=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
        pending={}
        session={"amount":10,"currency":"EGP"}
        saved=[]
        def set_session(uid, data):
            session.clear();session.update(data)
        def fetch(path, data):
            self.assertEqual(data["requested_amount"],1000)
            return {"ok":True,"external_id":data["external_id"],"customer":"101","provider":"vodafone",
                    "account":"wallet1","requested_amount":1000,"amount":1037,"created":self.ts,"expires":self.ts+900,
                    "status":"issued","intent_id":self.intent_id}
        request=Mock(side_effect=fetch)
        def show(uid,rid,req,mid,**kwargs):
            self.assertIn(rid,pending);self.assertTrue(saved);self.assertEqual(req["amount_egp"],10.37)
            self.assertEqual(req["wallet_intent_id"],self.intent_id)
        ns={"smart_auto_recharge":ar,"_CLAIM_LOCK":threading.RLock(),"_INFLIGHT_PROOF_USERS":set(),
            "DB_LOCK":threading.RLock(),"PENDING_PAYMENTS":pending,"PENDING_PAYMENTS_FILE":"fixture",
            "_get_pay_sess":lambda _:dict(session),"_set_pay_sess":set_session,"_wallet_intent_gateway_request":request,
            "_show_wallet_intent_checkout":Mock(side_effect=show),"_request_live_bot_data_sync":Mock(),
            "save_json_file":lambda *args:saved.append(True),"bot":Mock(),
            "os":SimpleNamespace(environ={"REAL_PAYMENT_VODAFONE_ACCOUNT":"wallet1"}),"re":re,"uuid":uuid,"time":time}
        exec(compile(ast.Module(body=functions,type_ignores=[]),"bot.py","exec"),ns)
        call=SimpleNamespace(message=SimpleNamespace(chat=SimpleNamespace(id=101),message_id=20),from_user=SimpleNamespace(username="fixture"))
        ns["_begin_wallet_intent_checkout"](call)
        self.assertEqual(len(pending),1)
        ns["_begin_wallet_intent_checkout"](call)
        request.assert_called_once()
        self.assertEqual(len(pending),1)

    def test_name_and_receipt_stay_on_same_request_without_legacy_phone_claim(self):
        import re
        import hashlib
        import threading
        from types import SimpleNamespace
        from unittest.mock import Mock
        src=Path(__file__).resolve().parents[1].joinpath("bot.py").read_text(encoding="utf-8")
        names={"receive_wallet_intent_proof","_wallet_intent_claim_ok","_payment_phone_equals_receiving_wallet"}
        functions=[n for n in ast.parse(src).body if isinstance(n,ast.FunctionDef) and n.name in names]
        pending={self.rid:{**self.req,"intent_claim_name":"","intent_claim_attempts":0,"user_msg_id":55}}
        bot=Mock()
        bot.get_file.return_value=SimpleNamespace(file_path="fixture")
        bot.download_file.return_value=b"fictional OCR input, not a real payment"
        ns={"smart_auto_recharge":ar,"re":re,"hashlib":hashlib,"DATA_DIR":self.data_dir,"PAYMENT_NUMBER":"01012345678",
            "DB_LOCK":threading.RLock(),"_CLAIM_LOCK":threading.RLock(),"_INFLIGHT_PROOF_USERS":set(),
            "PENDING_PAYMENTS":pending,"PENDING_PAYMENTS_FILE":"fixture","bot":bot,
            "_route_if_menu_or_command":lambda _:False,"_get_pay_sess":lambda _:{"wallet_intent_req_id":self.rid},
            "_set_pay_sess":Mock(),"_set_next_step_only":Mock(),"_request_live_bot_data_sync":Mock(),
            "save_json_file":Mock(),"get_user_lang_curr":lambda _:("ar","EGP"),
            "_build_user_payment_pending_view":lambda *a,**k:("checking","buttons"),
            "_extract_photo_unique_id":lambda _:"fictional-photo-fingerprint",
            "verify_receipt_with_ai":lambda raw:{"is_valid_receipt":True,"currency":"EGP","amount":10.37,
                "recipient":"01012345678","sender":"Sample Alpha Beta","transaction_id":"DIFFERENT-SENDER-REF"}}
        exec(compile(ast.Module(body=functions,type_ignores=[]),"bot.py","exec"),ns)
        typed=SimpleNamespace(chat=SimpleNamespace(id=101),text="Sample Alpha",photo=[])
        ns["receive_wallet_intent_proof"](typed,self.rid)
        self.assertEqual(pending[self.rid]["intent_claim_name"],"sample alpha")
        self.assertNotIn("sender_phone_claim",pending[self.rid])
        self.assertNotIn("phone",pending[self.rid])
        receipt=SimpleNamespace(chat=SimpleNamespace(id=101),text=None,photo=[SimpleNamespace(file_id="fixture-image")])
        ns["receive_wallet_intent_proof"](receipt,self.rid)
        self.assertEqual(len(pending),1)
        self.assertEqual(pending[self.rid]["photo_id"],"fixture-image")
        self.assertEqual(pending[self.rid]["intent_claim_name"],"sample alpha beta")
        self.assertEqual(pending[self.rid]["amount_egp"],10.37)
        self.assertEqual(pending[self.rid]["status"],"pending")
        bot.send_message.assert_not_called()
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir,"101"),0)

class ExactWalletCheckoutPresentationTests(unittest.TestCase):
    def test_selected_amount_is_unchanged_and_no_distinct_reservation_by_default(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        src=Path(__file__).resolve().parents[1].joinpath("bot.py").read_text(encoding="utf-8")
        fn=next(n for n in ast.parse(src).body if isinstance(n,ast.FunctionDef) and n.name=="choose_payment_gateway")
        fn.decorator_list=[]
        class Markup:
            def __init__(self,**kwargs): self.buttons=[]
            def add(self,*buttons): self.buttons.extend(buttons);return self
        bot=Mock();begin=Mock();show=Mock();sess=Mock()
        ns={"smart_auto_recharge":SimpleNamespace(wallet_intent_credit_enabled=lambda:True),"time":time,"os":SimpleNamespace(environ={}),
            "bot":bot,"get_user_lang_curr":lambda _:("ar","EGP"),"_get_pay_sess":lambda _:{"amount":10.25,"amount_explicit":True,"currency":"EGP"},
            "_begin_wallet_intent_checkout":begin,"_show_wallet_intent_checkout":show,"_find_active_wallet_intent":lambda _:("",{}),
            "_expire_user_pending_payments":Mock(),"_set_pay_sess":sess,"PAYMENT_NUMBER":"01012345678","PAYPAL_ACCOUNT":"fixture",
            "get_usd_egp_rate":lambda:50,"InlineKeyboardMarkup":Markup,"InlineKeyboardButton":lambda label,callback_data:(label,callback_data),
            "_set_next_step_only":Mock(),"receive_payment_proof":Mock()}
        exec(compile(ast.Module(body=[fn],type_ignores=[]),"bot.py","exec"),ns)
        call=SimpleNamespace(data="pay_instapay",id="click",message=SimpleNamespace(chat=SimpleNamespace(id=101),message_id=5))
        ns["choose_payment_gateway"](call)
        begin.assert_not_called()
        text=bot.edit_message_text.call_args.args[0]
        self.assertIn("10.25 EGP",text)
        self.assertIn("طلب InstaPay جاهز",text)
        self.assertIn("━━━━━━━━",text)
        self.assertNotIn("<blockquote>",text)
        self.assertEqual(sess.call_args.args[1]["amount"],10.25)
        self.assertEqual(bot.edit_message_text.call_args.kwargs["reply_markup"].buttons,[("✖️ إلغاء","recharge_cancel")])
        # Existing issued reservation must not be silently changed or cancelled.
        ns["_find_active_wallet_intent"]=lambda _:("wi-existing",{"amount_egp":10.31})
        ns["choose_payment_gateway"](call)
        show.assert_called_once_with(101,"wi-existing",{"amount_egp":10.31},5,reuse=True)
        begin.assert_not_called()

    def test_existing_reservation_uses_clean_checkout_with_only_cancel_before_payment(self):
        import threading
        from unittest.mock import Mock
        src=Path(__file__).resolve().parents[1].joinpath("bot.py").read_text(encoding="utf-8")
        fn=next(n for n in ast.parse(src).body if isinstance(n,ast.FunctionDef) and n.name=="_show_wallet_intent_checkout")
        class Markup:
            def __init__(self,**kwargs): self.buttons=[]
            def add(self,*buttons): self.buttons.extend(buttons);return self
        req={"amount_egp":10.31,"wallet_intent_expires":int(time.time())+899,"status":"pending"}
        bot=Mock()
        ns={"get_user_lang_curr":lambda _:("ar","EGP"),"time":time,"PAYMENT_NUMBER":"01012345678",
            "InlineKeyboardMarkup":Markup,"InlineKeyboardButton":lambda label,callback_data:(label,callback_data),
            "bot":bot,"DB_LOCK":threading.RLock(),"PENDING_PAYMENTS":{"wi":req},"PENDING_PAYMENTS_FILE":"fixture",
            "save_json_file":Mock(),"_set_pay_sess":Mock(),"_set_next_step_only":Mock(),"receive_wallet_intent_proof":Mock()}
        exec(compile(ast.Module(body=[fn],type_ignores=[]),"bot.py","exec"),ns)
        ns["_show_wallet_intent_checkout"](101,"wi",req,99)
        text=bot.edit_message_text.call_args.args[0]
        self.assertIn("10.31 EGP",text)
        self.assertNotIn("<blockquote>",text)
        self.assertEqual(bot.edit_message_text.call_args.kwargs["reply_markup"].buttons,[("✖️ إلغاء","recharge_cancel")])
        req["intent_claim_name"]="Sample User"
        ns["_show_wallet_intent_checkout"](101,"wi",req,99)
        self.assertTrue(any(v=="recheck_pay_wi" for _,v in bot.edit_message_text.call_args.kwargs["reply_markup"].buttons))

if __name__=="__main__":
    unittest.main()
