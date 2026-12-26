"""Verified payer app observation tests; mock ledger only, no real balance mutations."""
import ast, os, tempfile, threading, time
from pathlib import Path
import unittest
from unittest.mock import patch
from smart_core import direct_instapay as ip, auto_recharge as engine

class NotificationOnly(unittest.TestCase):
    def fixture(self):
        now=2000000
        pol=dict(enabled=True,account="bank",device="phone-fixture",sim=1,suffix="1234",cutover=1999000,
                 notification_enabled=True,notification_cutover=1999500,notification_source="source-fixture")
        ipa="payer.fixture@instapay"
        p={"prior":{"status":"approved","manual_reconciled":True,"sender_name":ipa,"ref":"aaaa1111","user_id":"u"},
           "order":{"status":"pending","method":"InstaPay","receiving_provider":"vodafone","sender_name":ipa,"amount_egp":100,"user_id":"u","direct_checkout_at":1999750}}
        d={"aaaa1111":{"source":"AdminManualReconciled","uid":"u","req_id":"prior"},
           ip.ipa_key(ipa):{"source":"AdminVerifiedInstaPayPayer","ipa":ipa,"uid":"u","req_id":"prior","ref":"aaaa1111","verified_at":1999700}}
        obs=[dict(id="9e556622-1234-4567-aaaa-abcdef123456",kind="notification_observation",matching_status="unlinked_or_ambiguous_review",
                  sender_type="ipa",sender=ipa,possible_receiving_ref=None,provider="instapay",account="bank",device="phone-fixture",
                  source_id="source-fixture",amount=10000,occurred=1999900,received=1999902)]
        sources=[dict(id="source-fixture",enabled=True,provider="instapay",source_type="notification",receiving_account="bank",
                      package_name="com.egyptianbanks.instapay",signer_sha256="a"*64,verification_mode="monitoring_only")]
        return [],obs,p,d,now,pol,sources

    def test_eligible_wifi_without_sms(self):
        x=self.fixture(); c=ip.notification_candidates(*x)
        self.assertEqual(len(c),1)
        self.assertEqual(c[0]["source"],"notification")
        self.assertTrue(c[0]["ref"].startswith("IPOBS_"))
        self.assertTrue(ip.notification_authorized(c[0],x[2],x[3],x[4],x[5]))
        self.assertEqual(ip.routed_snapshot(c[0],x[2])["order"]["receiving_provider"],"instapay")

    def test_first_time_unverified_wrong_source_stale_and_disabled_rejected(self):
        changes=[
            lambda x:x[3].clear(),
            lambda x:x[5].update(notification_enabled=False),
            lambda x:x[5].update(notification_cutover=1999950),
            lambda x:x[6][0].update(enabled=False),
            lambda x:x[6][0].update(signer_sha256=""),
            lambda x:x[6][0].update(package_name="com.fake.app"),
            lambda x:x[1][0].update(source_id="other"),
            lambda x:x[1][0].update(device="bad"),
            lambda x:x[1][0].update(account="other"),
            lambda x:x[1][0].update(sender_type="name"),
            lambda x:x[1][0].update(occurred=1999700,received=1999701),
            lambda x:x[1][0].update(amount=50001),
            lambda x:x[2]["order"].update(sender_name="Payer Fixture"),
            lambda x:x[2]["order"].update(direct_checkout_at=1999950),
            lambda x:x[2]["order"].update(status="approved"),
            lambda x:x[2]["order"].update(receipt_review_required=True),
        ]
        for change in changes:
            x=self.fixture();change(x);self.assertEqual(ip.notification_candidates(*x),[])

    def test_delay_bank_ambiguity_repeated_notification_and_replay_rejected(self):
        x=list(self.fixture());x[4]=1999910;self.assertEqual(ip.notification_candidates(*x),[])
        x=self.fixture();x[0].append(dict(provider="instapay",account="bank",amount=10000,occurred=1999890));self.assertEqual(ip.notification_candidates(*x),[])
        x=self.fixture();x[1].append(dict(x[1][0],id="11aa2222-1234-4567-aaaa-abcdef123456",occurred=1999905));self.assertEqual(ip.notification_candidates(*x),[])
        x=self.fixture();x[2]["competing"]=dict(x[2]["order"],user_id="other");self.assertEqual(ip.notification_candidates(*x),[])
        x=self.fixture();x[3][ip.notification_amount_alias(x[1][0]["sender"],10000)]={"status":"committed"};self.assertEqual(ip.notification_candidates(*x),[])
        x=self.fixture();x[2]["prior"].update(method="InstaPay",amount_egp=100);self.assertEqual(ip.notification_candidates(*x),[])

    def test_full_engine_and_atomic_ledger_once_no_double_on_bank_sms(self):
        x=self.fixture(); c=ip.notification_candidates(*x)[0]; snap=ip.routed_snapshot(c,x[2]);calls=[]
        def cb(uid,amount,ref,meta):calls.append((uid,amount,ref));return {"ok":True,"balance_after":amount,"tx_id":ref}
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{"DIRECT_INSTAPAY_NOTIFY_ONLY_ENABLED":"1"}):
            kw=dict(mode="production",auto_credit_env_enabled=True,wallet_allowlist=["bank"],credit_fn=cb,now_ts=x[4])
            self.assertTrue(engine.evaluate_and_process_candidate(td,c,snap,**kw).get("credited"))
            self.assertFalse(engine.evaluate_and_process_candidate(td,c,snap,**kw).get("credited"))
            self.assertEqual(len(calls),1)
        # Exercise actual bot callback under locks using only in-memory data.
        tree=ast.parse((Path(__file__).resolve().parents[1]/"bot.py").read_text(encoding="utf-8"))
        wanted={"_has_verified_wallet_ledger_entry","_ensure_deposit_tx_and_pending_finalized","_atomic_credit_verified_gateway_balance"}
        nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in wanted]
        st={"bal":0,"txs":[]}
        ns={"time":type("Clock",(),{"time":staticmethod(lambda:x[4])}),"_CLAIM_LOCK":threading.RLock(),"DB_LOCK":threading.RLock(),
            "PROCESSED_TX":x[3],"PROCESSED_TX_FILE":"p","PENDING_PAYMENTS":x[2],"PENDING_PAYMENTS_FILE":"r","TRANSACTIONS_FILE":"t","WALLET_LEDGER":[],
            "smart_auto_recharge":engine,"_direct_instapay_policy":lambda:x[5],"get_user":lambda u:{"balance":st["bal"]},"_format_egypt_time":lambda:"fixture",
            "load_json_file":lambda p,d:list(st["txs"]),"save_json_file":lambda p,v:st.update(txs=list(v)) if p=="t" else None,"_request_live_bot_data_sync":lambda:None}
        def update(uid,amount,**kw):
            st["bal"]+=amount
            ns["WALLET_LEDGER"].append(dict(customer_id=uid,operation_type=kw["op_type"],reason=kw["reason"],amount=amount,timestamp=x[4]))
            return True
        ns["update_balance"]=update
        exec(compile(ast.Module(body=nodes,type_ignores=[]),"bot.py","exec"),ns)
        meta=dict(req_id="order",provider="instapay",event_id=c["event_id"],credit_key="fixture_key",direct_instapay_evidence=c)
        credit=ns["_atomic_credit_verified_gateway_balance"]
        # Manual credit after checkout but before the push must suppress the fallback.
        ns["WALLET_LEDGER"].append(dict(customer_id="u",operation_type="balance_update",amount=100,timestamp=1999800))
        self.assertFalse(credit("u",100,c["ref"],meta)["ok"])
        self.assertEqual(st["bal"],0)
        ns["WALLET_LEDGER"].clear()
        self.assertTrue(credit("u",100,c["ref"],meta)["ok"])
        self.assertFalse(credit("u",100,c["ref"],meta)["ok"])
        self.assertEqual(st["bal"],100)
        self.assertEqual(len(st["txs"]),1)
        self.assertEqual(ns["PROCESSED_TX"][ip.notification_amount_alias(c["direct_ipa"],10000)]["source"],"SmartCashGatewayVerifiedNotification")
        # Bank pair arriving later cannot re-credit same observation, even via another request.
        x[2]["another"]=dict(x[2]["order"],status="pending",sender_name=c["direct_ipa"],direct_checkout_at=1999750)
        bank=dict(id="bank_event",ref="bbbb2222",source="sms",device_source_allowed=1,provider="instapay",account="bank",device="phone-fixture",sim=1,origin="QNB EGYPT",sender="qnbegypt-1234",amount=10000,occurred=1999900,received=1999902)
        o=dict(x[1][0],matching_status="unique_pair_review_only",possible_receiving_ref="bbbb2222")
        self.assertEqual(ip.candidates([bank],[o],x[2],x[3],2000100,x[5]),[])

    def test_production_env_gate(self):
        x=self.fixture();c=ip.notification_candidates(*x)[0]
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{"DIRECT_INSTAPAY_NOTIFY_ONLY_ENABLED":"0"}):
            r=engine.evaluate_and_process_candidate(td,c,ip.routed_snapshot(c,x[2]),mode="production",auto_credit_env_enabled=True,credit_fn=lambda *a:{"ok":True},now_ts=x[4])
            self.assertFalse(r.get("credited"))
