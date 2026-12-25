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
