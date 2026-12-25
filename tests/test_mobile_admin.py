import ast, copy, unittest, threading
from pathlib import Path
from types import SimpleNamespace
from smart_core.mobile_admin import project

class MobileAdminTest(unittest.TestCase):
    def setUp(self):
        self.u={'101':{'username':'sample','full_name':'Sample User','balance':53.25,'api_key':'NEVER_EXPOSE','password':'NEVER_EXPOSE'},'102':{'username':'another','balance':0}}
        self.p={'req1':{'user_id':'101','status':'completed_ai','amount_egp':25,'ref':'ABCDEF123456','time':1800000000},'req2':{'user_id':'102','status':'pending','amount_egp':50,'time':1800000001,'sender_name':'Another User','raw_sms':'NEVER_EXPOSE'}}
        self.t=[{'user_id':'101','type':'deposit','status':'completed','amount':25,'tx_id':'ABCDEF123456','req_id':'req1'}]
        self.x={'ABCDEF123456':{'uid':'101','req_id':'req1','source':'SmartCashGatewayVerifiedSMS','amount':25,'status':'committed','ref':'ABCDEF123456'}}
        self.l=[{'customer_id':'101','operation_type':'auto_recharge_verified','amount':25,'reason':'Verified SMS vodafone ref=ABCDEF123456 req=req1'}]
    def query(self,**kwargs):return project(self.u,self.p,self.t,self.x,self.l,now=1800000010,**kwargs)
    def test_actual_verified_and_pending(self):
        result=self.query(); by={x['req_id']:x for x in result['rows']};self.assertEqual(by['req1']['financial_status'],'credited_auto');self.assertEqual(by['req1']['balance_egp'],53.25);self.assertFalse(by['req1']['review_available']);self.assertEqual(by['req2']['financial_status'],'pending');self.assertTrue(by['req2']['review_available']);self.assertNotIn('NEVER_EXPOSE',str(result))
    def test_duplicate_or_legacy_not_auto(self):
        self.l+=copy.deepcopy(self.l);self.assertEqual(self.query(query='req1')['rows'][0]['financial_status'],'conflict_review');self.l=[];self.assertEqual(self.query(query='req1')['rows'][0]['financial_status'],'recorded_review')
    def test_unlinked_manual_credit_disables_review_approval(self):
        self.t.append({'user_id':'102','type':'deposit','status':'completed','amount':50,'id':'manual','date':1800000010})
        r=self.query(query='req2')['rows'][0];self.assertEqual(r['financial_status'],'possible_credit_review');self.assertFalse(r['review_available'])

    def test_manual_recorded(self):
        self.x['ABCDEF123456']['source']='DashboardApprove';self.l=[];self.assertEqual(self.query(query='req1')['rows'][0]['financial_status'],'recorded_manual')
    def test_read_only_and_paginated(self):
        before=copy.deepcopy((self.u,self.p,self.t,self.x,self.l));p=self.query(view='customers',limit=1);self.assertEqual(p['total'],2);self.assertEqual(len(p['rows']),1);self.assertTrue(p['has_more']);self.assertEqual(self.query(view='customers',query='@sample')['rows'][0]['user_id'],'101');self.assertNotIn('NEVER_EXPOSE',str(p));self.assertEqual(before,(self.u,self.p,self.t,self.x,self.l))
    def test_endpoint_requires_owner_and_is_read_only(self):
        t=ast.parse(Path('bot.py').read_text(encoding='utf-8'));fn=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='admin_api_mobile_center');fn.decorator_list=[]
        class Response(dict):
            def __init__(self,d):super().__init__(d);self.headers={}
        auth=[]
        ns={'jsonify':Response,'_is_admin_web_authorized':lambda required_roles: auth.append(required_roles) or False,'load_db':lambda:self.fail('private data read without authorization')}
        exec(compile(ast.Module(body=[fn],type_ignores=[]),'bot.py','exec'),ns)
        response,status=ns['admin_api_mobile_center']();self.assertEqual(status,403);self.assertEqual(auth,[('super_admin',)]);self.assertEqual(response.headers['Cache-Control'],'private, no-store')
        ns.update(_is_admin_web_authorized=lambda required_roles:True,DB_LOCK=threading.RLock(),load_db=lambda:self.u,load_json_file=lambda *a:self.t,TRANSACTIONS_FILE='fake',PENDING_PAYMENTS=self.p,PROCESSED_TX=self.x,WALLET_LEDGER=self.l,request=SimpleNamespace(args={'view':'deposits'}),time=SimpleNamespace(time=lambda:1800000010))
        response=ns['admin_api_mobile_center']();self.assertTrue(response['ok']);self.assertEqual(response.headers['Cache-Control'],'private, no-store')

    def test_invalid_view(self):
        with self.assertRaises(ValueError):self.query(view='other')

if __name__=='__main__':unittest.main()
