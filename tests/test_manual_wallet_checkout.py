import ast
import tempfile
import unittest
from pathlib import Path
from smart_core import auto_recharge as ar
from smart_core import real_order_sync as mirror

class ManualWalletCheckoutTests(unittest.TestCase):
    def setUp(self):
        self.now=1800001000
        self.phone="01012345678"
        self.req=dict(user_id="fixture-user",status="pending",method="فودافون كاش ومحافظ إلكترونية",receiving_provider="vodafone",receiving_account="wallet1",phone=self.phone,sender_phone_claim=self.phone,amount_egp=430,amount=430,currency="EGP",time=self.now-10,expires=self.now+3590,manual_wallet_checkout=True)
        self.event=dict(external_id="fixture-order",customer="fixture-user",event_id="fixture-event",device="fixture-phone",provider="vodafone",account="wallet1",sender=self.phone,ref="123456789012",source="sms",device_source_allowed=True,amount=43000,occurred=self.now,received=self.now)
    def test_exact_sender_and_mirror(self):
        for phone in ("01012345678","+201012345678","٠١٠١٢٣٤٥٦٧٨"):
            self.assertEqual(ar.manual_wallet_phone(phone,"01211111111"),self.phone)
        for phone in ("010123456789","123456789012","Name 01012345678","01012345678 123","01211111111"):
            self.assertFalse(ar.manual_wallet_phone(phone,"01211111111"))
        payload,state=mirror.build_real_order("fixture-order",{**self.req,"sender_name":"Some name","photo_id":"photo"}, {"REAL_PAYMENT_VODAFONE_ACCOUNT":"wallet1"}, now=self.now)
        self.assertEqual((payload["sender"],payload["amount"],payload["created"],payload["expires"],state),(self.phone,43000,self.now-10,self.now+3590,"pending"))
    def verify(self, event=None, pending=None, calls=None, data=None):
        calls=[] if calls is None else calls
        return ar.evaluate_and_process_candidate(data,event or self.event,pending or {"fixture-order":self.req},mode="production",auto_credit_env_enabled=True,wallet_allowlist=["wallet1"],max_tx_egp=500,max_daily_egp=1000,global_daily_egp=5000,now_ts=self.now,credit_fn=lambda u,a,r,m: calls.append((u,a,r,m)) or {"ok":True,"balance_after":430,"tx_id":r})
    def test_430_paid_once_only_after_authorized_event(self):
        with tempfile.TemporaryDirectory() as d:
            calls=[]
            self.assertTrue(self.verify(calls=calls,data=d)["credited"])
            self.assertEqual(calls[0][:3],("fixture-user",430,"123456789012"))
            self.assertIn("manual_wallet_evidence",calls[0][3])
            self.assertFalse(self.verify(calls=calls,data=d).get("credited"))
            self.assertEqual(len(calls),1)
    def test_mismatch_and_historical_events_never_credit(self):
        for bad in (dict(customer="other"),dict(external_id="other"),dict(sender="01211111111"),dict(amount=42999),dict(occurred=self.now-11),dict(source="notification"),dict(device_source_allowed=False),dict(account="other")):
            with tempfile.TemporaryDirectory() as d:
                calls=[]
                self.assertFalse(self.verify(event={**self.event,**bad},calls=calls,data=d).get("credited"),bad)
                self.assertEqual(calls,[])
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(self.verify(pending={"fixture-order":self.req,"other":{**self.req,"user_id":"other"}},data=d).get("credited"))
    def test_pending_guard_and_expiry(self):
        self.assertTrue(ar.manual_wallet_conflict({"other":self.req},self.phone,43000,self.now))
        self.assertFalse(ar.manual_wallet_conflict({"other":self.req},self.phone,43000,self.now,exclude="other"))
        self.assertFalse(ar.manual_wallet_conflict({"other":{**self.req,"status":"approved"}},self.phone,43000,self.now))
        self.assertTrue(ar.manual_wallet_conflict({"photo":{**self.req,"phone":"receipt","sender_phone_claim":"","photo_id":"proof"}},self.phone,43000,self.now))
        self.assertFalse(ar.manual_wallet_conflict({"other":{**self.req,"expires":self.now-1}},self.phone,43000,self.now))
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(self.verify(pending={"fixture-order":{**self.req,"status":"cancelled"}},data=d).get("credited"))
    def test_telegram_manual_entry_creates_order_before_display(self):
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        import threading
        import uuid
        import time
        from pathlib import Path
        tree=ast.parse(Path("bot.py").read_text())
        names={"_start_manual_wallet_checkout","_receive_manual_wallet_number","_manual_wallet_active_request"}
        funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
        pending={}; sessions={101:{"amount":430,"currency":"EGP","amount_explicit":True,"choose_wallet_method":True}}
        bot=Mock(); shown=[]
        class Markup:
            def add(self,*a):return self
        def save(path,value):
            # Record that the real request was persisted, not just displayed.
            saved.append(dict(value))
        saved=[]
        def show(uid,rid,req,*args):
            self.assertIn(rid,pending)
            self.assertTrue(saved)
            shown.append((uid,rid,dict(req)))
        ns=dict(smart_auto_recharge=ar,time=time,uuid=uuid,DB_LOCK=threading.RLock(),_CLAIM_LOCK=threading.Lock(),
                os=NS(environ={"REAL_PAYMENT_VODAFONE_ACCOUNT":"wallet1"}),
                PENDING_PAYMENTS=pending,PENDING_PAYMENTS_FILE="pending-test",PAYMENT_NUMBER="01211111111",
                bot=bot,get_user_lang_curr=lambda uid:("ar","EGP"),_get_pay_sess=lambda uid:dict(sessions.get(uid,{})),
                _set_pay_sess=lambda uid,d:sessions.__setitem__(uid,dict(d)),_del_pay_sess=lambda uid:sessions.pop(uid,None),
                _show_manual_wallet_checkout=show,_route_if_menu_or_command=lambda msg:False,_set_next_step_only=Mock(),
                receive_payment_proof=Mock(),InlineKeyboardMarkup=Markup,InlineKeyboardButton=Mock(),
                save_json_file=save,_request_live_bot_data_sync=Mock(),threading=NS(Thread=Mock()),_sync_production_pending_mirror=Mock())
        exec(compile(ast.Module(body=funcs,type_ignores=[]),"bot.py","exec"),ns)
        call=NS(message=NS(chat=NS(id=101,type="private"),message_id=7),from_user=NS(id=101,username="fixture"))
        ns["_start_manual_wallet_checkout"](call)
        self.assertTrue(sessions[101]["manual_wallet_number_required"])
        self.assertNotIn("01211111111",bot.edit_message_text.call_args.args[0])
        ns["_receive_manual_wallet_number"](NS(chat=call.message.chat,from_user=call.from_user,text="01012345678"))
        self.assertEqual(len(shown),1)
        req=shown[0][2]
        self.assertEqual((req["sender_phone_claim"],req["amount_egp"],req["receiving_account"]),("01012345678",430,"wallet1"))
        self.assertTrue(req["manual_wallet_checkout"])
        self.assertEqual(len(pending),1)
        self.assertEqual(sessions[101]["manual_wallet_req_id"],shown[0][1])
        # Re-clicking the method reuses the same order, never opens a second one.
        ns["_start_manual_wallet_checkout"](call)
        self.assertEqual(len(pending),1)
        self.assertEqual(shown[-1][1],shown[0][1])

    def test_wiring_and_atomic_guard(self):
        tree=ast.parse(Path("bot.py").read_text())
        def fn(name):return next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
        choose=ast.unparse(fn("choose_payment_gateway"))
        self.assertIn("_start_manual_wallet_checkout(call)",choose)
        self.assertIn("manual_wallet_number_required",ast.unparse(fn("_start_manual_wallet_checkout")))
        proof=ast.unparse(fn("receive_payment_proof"))
        self.assertIn("_receive_manual_wallet_number(message)",proof)
        self.assertIn("_receive_manual_wallet_followup",proof)
        handler=ast.unparse(fn("_receive_manual_wallet_number"))
        self.assertLess(handler.index("save_json_file(PENDING_PAYMENTS_FILE"),handler.index("_show_manual_wallet_checkout"))
        guard=ast.unparse(fn("_atomic_credit_verified_gateway_balance"))
        self.assertIn("manual_wallet_candidate_matches",guard)
        self.assertIn("has_unlinked_credit",guard)
        expiry=ast.unparse(fn("_expire_user_pending_payments"))
        self.assertIn("manual_wallet_checkout",expiry)

if __name__=="__main__":unittest.main()
