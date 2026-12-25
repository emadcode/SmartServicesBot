import unittest
from smart_core.manual_reconcile import plan_reconciliation

class ManualReconciliationTest(unittest.TestCase):
    def fixture(self):
        p={'r':{'user_id':'c','status':'pending','amount_egp':110,'sender_name':'test.sender@instapay','sending_reference':'123456789012','time':1766669610}}
        t=[{'id':'adm_abcd1234','user_id':'c','amount':110,'type':'deposit','status':'completed','method':'Admin Telegram Credit','date':'2025-12-25 13:45:10'}]
        l=[{'customer_id':'c','amount':110,'status':'completed','operation_type':'balance_update','timestamp':'2025-12-25 15:45:10'}]
        e=[{'id':'e','ref':'abcd1234','source':'sms','provider':'instapay','origin':'QNB EGYPT','amount':11000,'sim':1,'device':'test-phone','account':'test-account','occurred':1766669600}]
        o=[{'device':'test-phone','account':'test-account','provider':'instapay','sender_type':'ipa','sender':'test.sender@instapay','amount':11000,'possible_receiving_ref':'abcd1234','occurred':1766669619}]
        return p,t,l,{},e,o
    def test_plan_does_not_mutate_balances_or_data(self):
        import copy
        a=self.fixture();before=copy.deepcopy(a)
        res=plan_reconciliation(*a,'abcd1234','123456789012','adm_abcd1234')
        self.assertTrue(res['ok'],res);self.assertEqual(a,before)
        self.assertIn('abcd1234',res['aliases']);self.assertIn('123456789012',res['aliases'])
    def test_collision_blocks(self):
        a=self.fixture();a[3]['abcd1234']={'source':'other'}
        self.assertEqual(plan_reconciliation(*a,'abcd1234','123456789012','adm_abcd1234')['reason'],'reference_already_used')
    def test_wrong_user_or_missing_ledger_blocks(self):
        a=self.fixture();a[2].clear()
        self.assertEqual(plan_reconciliation(*a,'abcd1234','123456789012','adm_abcd1234')['reason'],'authoritative_ledger_not_unique')
    def test_ambiguous_observation_blocks(self):
        a=self.fixture();a[5].append(dict(a[5][0]))
        self.assertFalse(plan_reconciliation(*a,'abcd1234','123456789012','adm_abcd1234')['ok'])
