import copy
import json
import tempfile
import unittest
from smart_core import verified_wallet_payer as v
from smart_core import auto_recharge as ar

class WalletPayerTests(unittest.TestCase):
    def setUp(self):
        self.now=1800001000
        self.b=dict(uid='90001', phone='01211111111', name='Example Payer', req_id='request-one', ref='123456789012', initial_amount=2500, account='wallet-test', device='test-phone', sim=1, verified_at=self.now-10)
        self.bind=v.policy(json.dumps([self.b]),'wallet-test','01022222222')
        self.req=dict(user_id='90001',amount=25,amount_egp=25,currency='EGP',receiving_provider='vodafone',method='InstaPay',status='pending',sender_name='example payer',sender_phone_claim='',direct_checkout_at=self.now-150, time=self.now-80,sending_reference='999999999999',img_hash='imagehash-test')
        self.event=dict(id='event-one',provider='vodafone',account='wallet-test',device='test-phone',sim=1,origin='VF-Cash',source='sms',device_source_allowed=1,sender='01211111111',sender_name='EXAMPLE PAYER',sender_phone='01211111111',amount=2500,ref='123456789012',occurred=self.now-100,received=self.now-95)
        self.pending={'request-one':self.req}
    def get(self, events=None,pending=None,processed=None,now=None,bindings=None):
        return v.candidates([self.event] if events is None else events,self.pending if pending is None else pending,{} if processed is None else processed,self.now if now is None else now,self.bind if bindings is None else bindings)
    def test_exact_initial_and_real_engine(self):
        c=self.get()[0]; route=v.routed_snapshot(c,self.pending); self.assertTrue(v.still_authorized(c,self.pending,{},self.now,self.bind));self.assertEqual(route['request-one']['receiving_ref'],self.event['ref']);self.assertEqual(self.req['sender_phone_claim'],'')
        calls=[]
        with tempfile.TemporaryDirectory() as d:
            out=ar.evaluate_and_process_candidate(d,c,route,mode='production',auto_credit_env_enabled=True,wallet_allowlist=['wallet-test'],max_tx_egp=500,max_daily_egp=1000,global_daily_egp=5000,now_ts=self.now,credit_fn=lambda u,a,r,m: calls.append((u,a,r)) or {'ok':True,'balance_after':25,'tx_id':r})
            self.assertTrue(out.get('credited'),out); self.assertEqual(calls,[('90001',25,'123456789012')]); self.assertFalse(ar.evaluate_and_process_candidate(d,c,route,mode='production',auto_credit_env_enabled=True,now_ts=self.now,credit_fn=lambda *a: self.fail('duplicate credit')).get('credited'))
    def test_unknown_or_wrong_source_rejected(self):
        for field,value in [('sender','01233333333'),('sender_name','Different Person'),('sim',2),('origin','Untrusted'),('device_source_allowed',0),('account','wrong'),('source','notification'),('ref','123456789013'),('amount',2501)]:
            self.assertEqual(self.get(events=[dict(self.event,**{field:value})]),[], field)
        self.assertEqual(self.get(bindings=[]),[])
    def test_ambiguity_and_duplicate(self):
        p=dict(self.pending,other=dict(self.req,user_id='999'))
        self.assertEqual(self.get(pending=p),[])
        self.assertEqual(self.get(events=[self.event,self.event]),[])
        for key in [self.event['ref'],'scg_ref_vodafone_'+self.event['ref'],'request-one',self.req['sending_reference'],self.req['img_hash']]:
            self.assertEqual(self.get(processed={key:{'status':'committed'}}),[])
    def test_future_only_after_initial_committed(self):
        event=dict(self.event,ref='123456789016',id='event-two',occurred=self.now+100,received=self.now+105)
        req=dict(self.req,direct_checkout_at=self.now+30,time=self.now+120,sending_reference='newref',img_hash='newhash')
        p={'request-two':req}; mark={'source':'SmartCashGatewayVerifiedSMS','uid':'90001','req_id':'request-one','status':'committed','amount':25}
        self.assertEqual(self.get(events=[event],pending=p,now=self.now+120),[])
        self.assertEqual(len(self.get(events=[event],pending=p,processed={self.b['ref']:mark},now=self.now+120)),1)
        self.assertEqual(self.get(events=[event],pending={'request-two':dict(req,user_id='999')},processed={self.b['ref']:mark},now=self.now+120),[])
        self.assertEqual(self.get(events=[event],pending=p,processed={self.b['ref']:mark},now=self.now+2000),[])
    def test_manual_credit_guard(self):
        entry=dict(customer_id='90001',amount=25,timestamp=self.now-50,operation_type='balance_update')
        self.assertTrue(v.has_unlinked_credit([entry],'90001',2500,self.event['occurred'],self.event['ref'],'request-one'))
        self.assertFalse(v.has_unlinked_credit([dict(entry,timestamp=self.now-200)],'90001',2500,self.event['occurred'],self.event['ref'],'request-one'))
    def test_registered_ipa_is_supplementary_to_verified_phone(self):
        b=dict(self.b,ipa='example.payer@instapay')
        self.assertEqual(self.get(pending={'request-one':dict(self.req,sender_name='example.payer@instapay')}),[])
        bindings=v.policy(json.dumps([b]),'wallet-test','01022222222')
        self.assertEqual(len(self.get(pending={'request-one':dict(self.req,sender_name='example.payer@instapay')},bindings=bindings)),1)
        self.assertEqual(self.get(pending={'request-one':dict(self.req,sender_name='attacker@instapay')},bindings=bindings),[])
        self.assertEqual(self.get(events=[dict(self.event,sender='01233333333')],pending={'request-one':dict(self.req,sender_name='example.payer@instapay')},bindings=bindings),[])

    def test_policy_conflict(self):
        self.assertEqual(v.policy(json.dumps([self.b,dict(self.b,uid='999')]),'wallet-test','01022222222'),[])

if __name__ == '__main__': unittest.main()
