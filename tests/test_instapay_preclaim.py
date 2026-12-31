"""First-payment declaration tests: no real provider calls or balance writes."""
import ast
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
from smart_core import direct_instapay as ip, auto_recharge as ar
from test_instapay_notification_only import NotificationOnly

class DirectPreclaim(unittest.TestCase):
    def fixture(self):
        t, o, p, d, now, policy, sources = NotificationOnly().fixture()
        p.pop("prior")
        d.clear()
        ipa=o[0]["sender"]
        p["order"].update(direct_ipa_checkout=True, direct_ipa_claim=ipa, receiving_provider="instapay",
                          receiving_account=policy["account"], time=1999750, expires=2000650, phone=ipa)
        policy.update(first_checkout_enabled=True, first_checkout_cutover=1999600)
        return t,o,p,d,now,policy,sources

    def test_first_notification_requires_explicit_policy_and_exact_preclaim(self):
        x=self.fixture()
        c=ip.notification_candidates(*x)
        self.assertEqual(len(c),1)
        self.assertEqual(c[0]["external_id"],"order")
        self.assertTrue(ip.notification_authorized(c[0], x[2],x[3],x[4],x[5]))
        for mutate in (
            lambda x:x[5].update(first_checkout_enabled=False),
            lambda x:x[5].update(first_checkout_cutover=1999800),
            lambda x:x[2]["order"].pop("direct_ipa_checkout"),
            lambda x:x[2]["order"].update(direct_ipa_claim="wrong@instapay"),
            lambda x:x[2]["order"].update(receiving_account="other"),
            lambda x:x[2]["order"].update(direct_checkout_at=1999950),
            lambda x:x[2]["order"].update(expires=1999800),
            lambda x:x[2]["order"].update(amount_egp=101),
            lambda x:x[2]["order"].update(status="approved"),
            lambda x:x[2].update(other={"status":"pending","user_id":"other","phone":x[1][0]["sender"]}),
            lambda x:x[3].update({ip.ipa_key(x[1][0]["sender"]):{"uid":"other"}}),
            lambda x:x[3].update({ip.notification_amount_alias(x[1][0]["sender"],10000):{"status":"committed"}}),
            lambda x:x[1].append(dict(x[1][0],id="9e556622-1234-4567-bbbb-abcdef123456")),
            lambda x:x[6][0].update(package_name="com.fake.app"),
        ):
            x=self.fixture();mutate(x);self.assertEqual(ip.notification_candidates(*x),[])

    def test_first_notification_atomic_manual_credit_and_replay_guard(self):
        NotificationOnly.test_full_engine_and_atomic_ledger_once_no_double_on_bank_sms(self)

    def test_direct_request_mirror_expiry(self):
        from smart_core import real_order_sync
        x=self.fixture()
        r=x[2]["order"]
        result=real_order_sync.build_real_order("order",r,{"REAL_PAYMENT_INSTAPAY_ACCOUNT":"bank"},now=x[4])
        self.assertEqual(result[0]["expires"],r["expires"])
        self.assertEqual(result[0]["sender"],r["direct_ipa_claim"])
        self.assertIsNone(real_order_sync.build_real_order("order",{**r,"expires":r["expires"]+1},{"REAL_PAYMENT_INSTAPAY_ACCOUNT":"bank"},now=x[4]))

    def test_first_pair_and_notification_conflict(self):
        x=self.fixture()
        t,o,p,d,now,policy,sources=x
        t.append(dict(id="bank_event",ref="bbbb2222",source="sms",device_source_allowed=1,provider="instapay",account="bank",device="phone-fixture",sim=1,origin="QNB EGYPT",sender="qnbegypt-1234",amount=10000,occurred=1999800,received=1999802))
        o[0].update(matching_status="unique_pair_review_only",possible_receiving_ref="bbbb2222",occurred=1999810,received=1999812)
        self.assertEqual(ip.notification_candidates(*x),[])
        self.assertEqual(len(ip.candidates(*x[:-1])),1)
        policy["first_checkout_enabled"]=False
        self.assertEqual(ip.candidates(*x[:-1]),[])

    def test_telegram_registers_before_showing_destination(self):
        tree=ast.parse(Path("bot.py").read_text())
        names={"_direct_ipa_active_request","_start_direct_ipa_checkout","_receive_direct_ipa_address"}
        funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
        pending={}; sessions={101:{"amount":125,"currency":"EGP"}}; saved=[]; shown=[]
        def show(uid,rid,req):
            self.assertIn(rid,pending);self.assertTrue(saved);shown.append((uid,rid,dict(req)))
        class Markup:
            def add(self,*a):return self
        bot=Mock()
        ns=dict(DB_LOCK=threading.RLock(),_CLAIM_LOCK=threading.RLock(),PENDING_PAYMENTS=pending,PROCESSED_TX={},
                PENDING_PAYMENTS_FILE="fixture",smart_auto_recharge=ar,time=NS(time=lambda:1999750),
                uuid=__import__("uuid"),bot=bot,_get_pay_sess=lambda u:dict(sessions.get(u,{})),
                _set_pay_sess=lambda u,v:sessions.__setitem__(u,dict(v)),
                _del_pay_sess=lambda u:sessions.pop(u,None),
                _direct_instapay_policy=lambda:dict(notification_enabled=True,account="bank"),
                _show_direct_ipa_checkout=show,get_user_lang_curr=lambda u:("ar","EGP"),
                _route_if_menu_or_command=lambda m:False,_set_next_step_only=Mock(),receive_payment_proof=Mock(),
                InlineKeyboardMarkup=Markup,InlineKeyboardButton=Mock(),
                save_json_file=lambda path,value:saved.append(dict(value)),_request_live_bot_data_sync=Mock())
        exec(compile(ast.Module(body=funcs,type_ignores=[]),"bot.py","exec"),ns)
        chat=NS(id=101,type="private");user=NS(id=101,username="fixture")
        call=NS(message=NS(chat=chat),from_user=user)
        ns["_start_direct_ipa_checkout"](call)
        self.assertTrue(sessions[101]["direct_ipa_required"])
        self.assertEqual(pending,{})
        ns["_receive_direct_ipa_address"](NS(chat=chat,from_user=user,text="not an address"))
        self.assertEqual(pending,{})
        ns["_receive_direct_ipa_address"](NS(chat=chat,from_user=user,text="Fixture.Payer@InstaPay"))
        self.assertEqual(len(pending),1)
        req=shown[0][2]
        self.assertEqual((req["direct_ipa_claim"],req["amount_egp"],req["receiving_account"]),("fixture.payer@instapay",125,"bank"))
        self.assertIs(req["delayed_pair_recheck"], True)
        self.assertEqual(req["expires"] - req["time"], 900)
        ns["_start_direct_ipa_checkout"](call)
        self.assertEqual(len(pending),1)
        self.assertEqual(shown[0][1],shown[-1][1])
