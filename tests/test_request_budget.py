"""Regression checks for Cloudflare request budget optimizations."""
import ast
import fnmatch
import json
import os
from pathlib import Path
import threading
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'bot.py').read_text(encoding='utf-8')
TREE = ast.parse(SOURCE)

class RequestBudgetTests(unittest.TestCase):
    def test_only_dynamic_paths_invoke_functions(self):
        rules = json.loads((ROOT/'docs/_routes.json').read_text())
        def invokes(path):
            return any(fnmatch.fnmatchcase(path, rule) for rule in rules['include']) and not any(fnmatch.fnmatchcase(path, rule) for rule in rules['exclude'])
        for path in ('/api/public/store','/admin/api/mobile-center','/webhook/payment','/health','/activate/123','/p/product','/about','/terms','/privacy','/refund','/warranty'):
            self.assertTrue(invokes(path), path)
        for path in ('/','/admin','/admin.html','/sync.js','/assets/app.js','/logos/image.png','/posters/1.png','/robots.txt','/missing-bot-probe'):
            self.assertFalse(invokes(path), path)
        self.assertTrue((ROOT/'docs/404.html').exists())
        self.assertIn("frame-ancestors 'none'", (ROOT/'docs/_headers').read_text())

    def _load(self, name, processed=None, policy=None):
        namespace = {'os':os,'DB_LOCK':threading.RLock(), 'PROCESSED_TX':processed or {},
                     '_direct_instapay_policy':lambda:policy or {'enabled':True, 'account':'test'},
                     'time':type('Clock', (), {'time':staticmethod(lambda:2000000)}),
                     '_verified_wallet_payer_policy':lambda:[{'uid':'100','account':'test'}],
                     'requests':Mock(), 'logger':Mock()}
        node = next(n for n in TREE.body if isinstance(n,ast.FunctionDef) and n.name==name)
        exec(compile(ast.Module(body=[node],type_ignores=[]),'<test>','exec'), namespace)
        return namespace[name], namespace['requests']

    @unittest.mock.patch.dict(os.environ, {'REAL_PAYMENT_GATEWAY_URL':'https://test.example','REAL_PAYMENT_GATEWAY_API_KEY':'test'})
    def test_direct_idle_no_network_but_bound_request_fetches(self):
        f,r = self._load('_fetch_direct_instapay_candidates')
        self.assertEqual(f({'r':{'status':'pending','user_id':'100'}}),[])
        r.get.assert_not_called()
        f,r = self._load('_fetch_direct_instapay_candidates',{'verified_ip_payer_test':{'uid':'100'}})
        f({'r':{'status':'pending','user_id':'100'}})
        self.assertEqual(r.get.call_count,2)

    @unittest.mock.patch.dict(os.environ, {'REAL_PAYMENT_GATEWAY_URL':'https://test.example','REAL_PAYMENT_GATEWAY_API_KEY':'test'})
    def test_first_direct_checkout_only_fetches_when_current_preclaim(self):
        policy={'enabled':True,'notification_enabled':True,'account':'test','first_checkout_enabled':True,'first_checkout_cutover':1999500}
        f,r=self._load('_fetch_direct_instapay_candidates',policy=policy)
        f({'r':{'status':'pending','user_id':'100'}})
        r.get.assert_not_called()
        req={'status':'pending','user_id':'100','direct_ipa_checkout':True,'direct_ipa_claim':'fixture@instapay',
             'sender_name':'fixture@instapay','receiving_provider':'instapay','receiving_account':'test',
             'time':1999900,'direct_checkout_at':1999900,'expires':2000800}
        f({'r':req})
        self.assertEqual(r.get.call_count,2)

    @unittest.mock.patch.dict(os.environ, {'REAL_PAYMENT_GATEWAY_URL':'https://test.example','REAL_PAYMENT_GATEWAY_API_KEY':'test'})
    def test_wallet_idle_no_network_but_bound_request_fetches(self):
        f,r = self._load('_fetch_verified_wallet_payer_candidates')
        self.assertEqual(f({'r':{'status':'pending','user_id':'200'}}),[])
        r.get.assert_not_called()
        f({'r':{'status':'pending','user_id':'100'}})
        self.assertEqual(r.get.call_count,1)

    def test_verified_poll_and_credit_engine_unchanged(self):
        node=next(n for n in TREE.body if isinstance(n,ast.FunctionDef) and n.name=='_verified_auto_recharge_loop')
        self.assertIn('delay = 8',ast.get_source_segment(SOURCE,node))
        self.assertIn('_run_verified_auto_recharge_cycle()',ast.get_source_segment(SOURCE,node))

if __name__ == '__main__':
    unittest.main()
