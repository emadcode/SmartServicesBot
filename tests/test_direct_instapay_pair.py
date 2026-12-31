import unittest
from smart_core import direct_instapay as ip
class DirectPairTest(unittest.TestCase):
    def setup_case(self):
        now=2000000;pol=dict(enabled=True,account="bank",device="verified-phone",sim=1,suffix="1234",cutover=1999000)
        p={"old":{"status":"approved","manual_reconciled":True,"sender_name":"person@instapay","ref":"aaaa1111","user_id":"u"},
           "new":{"status":"pending","method":"InstaPay","receiving_provider":"vodafone","sender_name":"Person Name","amount_egp":100,"user_id":"u","direct_checkout_at":1999600}}
        d={"aaaa1111":{"source":"AdminManualReconciled","uid":"u","req_id":"old"},ip.ipa_key("person@instapay"):{"source":"AdminVerifiedInstaPayPayer","ipa":"person@instapay","uid":"u","req_id":"old","ref":"aaaa1111","verified_at":1999500}}
        e=[dict(id="bank_event",ref="bbbb2222",source="sms",device_source_allowed=1,provider="instapay",account="bank",device="verified-phone",sim=1,origin="QNB EGYPT",sender="qnbegypt-1234",amount=10000,occurred=1999800,received=1999802)]
        o=[dict(id="app_event",kind="notification_observation",matching_status="unique_pair_review_only",sender_type="ipa",sender="person@instapay",possible_receiving_ref="bbbb2222",provider="instapay",account="bank",device="verified-phone",amount=10000,occurred=1999810,received=1999812)]
        return e,o,p,d,now,pol
    def test_verified_only(self):
        x=self.setup_case();c=ip.candidates(*x);self.assertEqual(len(c),1);self.assertEqual(c[0]["ref"],"bbbb2222");self.assertEqual(c[0]["external_id"],"new")
        self.assertEqual(ip.routed_snapshot(c[0],x[2])["new"]["receiving_provider"],"instapay")
        self.assertEqual(x[2]["new"]["receiving_provider"],"vodafone")
    def test_unknown_wrong_sim_old_duplicate_blocked(self):
        for change in (lambda x:x[3].clear(),lambda x:x[0][0].update(sim=2),lambda x:x[0][0].update(device_source_allowed=0),lambda x:x[5].update(cutover=1999900),lambda x:x[3].update({"scg_ipobs_app_event":{"status":"committed"}}),lambda x:x[1][0].update(matching_status="unlinked_or_ambiguous_review")):
            x=self.setup_case();change(x);self.assertEqual(ip.candidates(*x),[])
    def test_competing_claim_or_reference_free_alert_blocked(self):
        x=self.setup_case();x[2]["other"]=dict(x[2]["new"],user_id="other",sender_name="person@instapay");self.assertEqual(ip.candidates(*x),[])
        x=self.setup_case();x[1][0]["possible_receiving_ref"]=None;self.assertEqual(ip.candidates(*x),[])
    def test_wait_for_pair_window(self):
        x=list(self.setup_case());x[4]=1999850;self.assertEqual(ip.candidates(*x),[])

    def test_full_production_engine_with_fake_credit_and_duplicate(self):
        import os,tempfile
        from unittest.mock import patch
        from smart_core import auto_recharge as engine
        x=self.setup_case(); c=ip.candidates(*x)[0]; snap=ip.routed_snapshot(c,x[2]); calls=[]
        def fake_credit(uid,amount,ref,meta):
            calls.append((uid,amount,ref))
            return {"ok":True,"balance_after":100,"tx_id":ref}
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, {"AUTO_CREDIT_VERIFIED_GATEWAY_ENABLED":"1"}):
            kw=dict(mode="production",auto_credit_env_enabled=True,wallet_allowlist=["bank"],credit_fn=fake_credit,now_ts=x[4])
            first=engine.evaluate_and_process_candidate(td,c,snap,**kw)
            again=engine.evaluate_and_process_candidate(td,c,snap,**kw)
            self.assertTrue(first.get("credited"),first)
            self.assertFalse(again.get("credited"),again)
            self.assertEqual(len(calls),1)
            missing=dict(c,direct_instapay_verified_pair=False)
            rejected=engine.evaluate_and_process_candidate(td,missing,snap,**kw)
            self.assertFalse(rejected.get("credited"))

    def test_two_complete_pairs_for_same_request_review(self):
        x=self.setup_case()
        x[0].append(dict(x[0][0],id="second",ref="cccc3333",occurred=1999650,received=1999652))
        x[1].append(dict(x[1][0],id="second_app",possible_receiving_ref="cccc3333",occurred=1999660,received=1999662))
        self.assertEqual(ip.candidates(*x),[])

class DelayedPairTest(unittest.TestCase):
    def fixture(self):
        # Brand-new exact predeclared IPA, no historical payer registration.
        now = 2000000
        ipa = "fixture.payer@instapay"
        pol = dict(enabled=True,account="bank",device="fixture-phone",sim=1,suffix="1234",
                   cutover=1990000,first_checkout_enabled=True,first_checkout_cutover=1990000)
        start = now - 3600
        event = start + 120
        p = {"new":dict(status="pending",method="InstaPay",user_id="u",receiving_provider="instapay",
                        receiving_account="bank",sender_name=ipa,phone=ipa,direct_ipa_claim=ipa,
                        direct_ipa_checkout=True,delayed_pair_recheck=True,currency="EGP",
                        amount_egp=480,time=start,direct_checkout_at=start,expires=start+900)}
        e = [dict(id="bank_event",ref="bbbb2222",source="sms",device_source_allowed=1,
                  provider="instapay",account="bank",device="fixture-phone",sim=1,origin="QNB EGYPT",
                  sender="qnbegypt-1234",amount=48000,occurred=event,received=now-125)]
        o = [dict(id="app_event",kind="notification_observation",matching_status="unique_pair_review_only",
                  sender_type="ipa",sender=ipa,possible_receiving_ref="bbbb2222",provider="instapay",
                  account="bank",device="fixture-phone",amount=48000,occurred=event+2,received=event+4)]
        return e,o,p,{},now,pol

    def test_delayed_signed_pair_rechecked_after_checkout_expiry(self):
        x=self.fixture()
        self.assertTrue(ip.has_eligible_checkout(x[2],x[3],x[5],x[4]))
        c=ip.candidates(*x)
        self.assertEqual(len(c),1)
        self.assertEqual(c[0]["external_id"],"new")
        snap=ip.routed_snapshot(c[0],x[2])
        self.assertEqual(snap["new"]["expires"],x[2]["new"]["expires"])
        import tempfile
        from smart_core import auto_recharge as ar
        calls=[]
        def fake_credit(uid,amount,ref,meta):
            calls.append((uid,amount,ref))
            return {"ok":True,"balance_after":480,"tx_id":ref}
        with tempfile.TemporaryDirectory() as td:
            kw=dict(mode="production",auto_credit_env_enabled=True,wallet_allowlist=["bank"],credit_fn=fake_credit,now_ts=x[4])
            first=ar.evaluate_and_process_candidate(td,c[0],snap,**kw)
            self.assertTrue(first.get("credited"),first)
            self.assertFalse(ar.evaluate_and_process_candidate(td,c[0],snap,**kw).get("credited"))
            self.assertEqual(calls,[("u",480.0,"bbbb2222")])

    def test_late_pair_fail_closed(self):
        changes=[
            lambda x:x[2]["new"].pop("delayed_pair_recheck"),
            lambda x:x[2]["new"].update(status="cancelled"),
            lambda x:x[2]["new"].update(status="approved"),
            lambda x:x[2]["new"].update(receipt_review_required=True),
            lambda x:x[2]["new"].update(sender_name="Other Name"),
            lambda x:x[2]["new"].update(direct_checkout_at=x[0][0]["occurred"]+27),
            lambda x:x[0][0].update(occurred=x[2]["new"]["expires"]+1),
            lambda x:x[1][0].update(occurred=x[2]["new"]["expires"]+1),
            lambda x:x[0][0].update(received=x[4]-10),
            lambda x:x[0][0].update(device_source_allowed=0),
            lambda x:x[0][0].update(sim=2),
            lambda x:x[0][0].update(ref="cccc3333"),
            lambda x:x[1][0].update(matching_status="unlinked_or_ambiguous_review"),
            lambda x:x[3].update({"bbbb2222":{"status":"committed"}}),
            lambda x:x[2].update(other=dict(x[2]["new"],user_id="other")),
            lambda x:x[2]["new"].update(amount_egp=501),
            lambda x:x[0].extend([{}]*99),
        ]
        for change in changes:
            x=self.fixture();change(x)
            with self.subTest(change=change):
                self.assertEqual(ip.candidates(*x),[])
        x=list(self.fixture());x[4]+=86400
        self.assertFalse(ip.has_eligible_checkout(x[2],x[3],x[5],x[4]))
        self.assertEqual(ip.candidates(*x),[])

    def test_manual_credit_and_duplicate_under_actual_lock(self):
        import ast, threading
        from pathlib import Path
        from smart_core import auto_recharge as ar
        x=self.fixture();c=ip.candidates(*x)[0]
        tree=ast.parse((Path(__file__).resolve().parents[1]/"bot.py").read_text(encoding="utf-8"))
        wanted={"_has_verified_wallet_ledger_entry","_ensure_deposit_tx_and_pending_finalized","_atomic_credit_verified_gateway_balance"}
        nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in wanted]
        st={"bal":0,"txs":[]}
        ns={"time":type("Clock",(),{"time":staticmethod(lambda:x[4])}),"_CLAIM_LOCK":threading.RLock(),"DB_LOCK":threading.RLock(),
            "PROCESSED_TX":x[3],"PROCESSED_TX_FILE":"p","PENDING_PAYMENTS":x[2],"PENDING_PAYMENTS_FILE":"r","TRANSACTIONS_FILE":"t","WALLET_LEDGER":[],
            "smart_auto_recharge":ar,"_direct_instapay_policy":lambda:x[5],"get_user":lambda u:{"balance":st["bal"]},"_format_egypt_time":lambda:"fixture",
            "load_json_file":lambda p,d:list(st["txs"]),"save_json_file":lambda p,v:st.update(txs=list(v)) if p=="t" else None,"_request_live_bot_data_sync":lambda:None}
        def update(uid,amount,**kw):
            st["bal"]+=amount
            ns["WALLET_LEDGER"].append(dict(customer_id=uid,operation_type=kw["op_type"],reason=kw["reason"],amount=amount,timestamp=x[4]))
            return True
        ns["update_balance"]=update
        exec(compile(ast.Module(body=nodes,type_ignores=[]),"bot.py","exec"),ns)
        credit=ns["_atomic_credit_verified_gateway_balance"]
        meta=dict(req_id="new",provider="instapay",event_id=c["event_id"],credit_key="fx",direct_instapay_evidence=c)
        # Existing manual credit while the original notification is delayed.
        ns["WALLET_LEDGER"].append(dict(customer_id="u",operation_type="balance_update",amount=480,timestamp=x[4]-600))
        result=credit("u",480,c["ref"],meta)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"],"direct_payer_or_ledger_conflict")
        self.assertEqual(st["bal"],0)
        ns["WALLET_LEDGER"].clear()
        self.assertTrue(credit("u",480,c["ref"],meta)["ok"])
        self.assertFalse(credit("u",480,c["ref"],meta)["ok"])
        self.assertEqual(st["bal"],480)

    def test_expired_checkout_poll_is_bounded_and_throttled(self):
        import ast, os, threading
        from pathlib import Path
        from unittest.mock import Mock, patch
        x=self.fixture()
        clock={"now":x[4]}
        tree=ast.parse((Path(__file__).resolve().parents[1]/"bot.py").read_text(encoding="utf-8"))
        node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="_fetch_direct_instapay_candidates")
        requests=Mock()
        def response(url, **kwargs):
            r=Mock()
            r.json.return_value={"ok":True,"mode":"production","transfers":x[0],"notification_observations":x[1]}
            return r
        requests.get.side_effect=response
        ns={"os":os,"DB_LOCK":threading.RLock(),"PROCESSED_TX":x[3],
            "_direct_instapay_policy":lambda:x[5],
            "time":type("Clock",(),{"time":staticmethod(lambda:clock["now"])}),
            "requests":requests,"logger":Mock()}
        exec(compile(ast.Module(body=[node],type_ignores=[]),"bot.py","exec"),ns)
        f=ns["_fetch_direct_instapay_candidates"]
        with patch.dict(os.environ,{"REAL_PAYMENT_GATEWAY_URL":"https://fixture.example","REAL_PAYMENT_GATEWAY_API_KEY":"fixture"}):
            self.assertEqual(len(f(x[2])),1)
            self.assertEqual(requests.get.call_count,2)
            self.assertEqual(f(x[2]),[])
            self.assertEqual(requests.get.call_count,2)
            clock["now"]+=60
            self.assertEqual(len(f(x[2])),1)
            self.assertEqual(requests.get.call_count,4)
            clock["now"]+=86400
            self.assertEqual(f(x[2]),[])
            self.assertEqual(requests.get.call_count,4)
