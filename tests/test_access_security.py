"""Network-isolated checks for public and authenticated access boundaries."""
import ast
import hashlib
import hmac
import os
from pathlib import Path
import tempfile
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from smart_core.access_security import SlidingRateLimit, client_ip, staff_state, staff_route_allowed
from smart_core.storage import save_json_file, load_json_file, protect_data_directory

ROOT = Path(__file__).resolve().parents[1]
BOT = (ROOT/'bot.py').read_text()
TREE = ast.parse(BOT)

def isolated(fn, scope):
    target = next(n for n in TREE.body if isinstance(n,ast.FunctionDef) and n.name==fn)
    target.decorator_list=[]
    exec(compile(ast.Module(body=[target], type_ignores=[]),'bot.py','exec'),scope)
    return scope[fn]

class AccessSecurityTests(unittest.TestCase):
    def test_rate_window_and_capacity_without_reset(self):
        now=[0]
        l=SlidingRateLimit(2,lambda:now[0])
        self.assertTrue(l.allow('a',2,60))
        self.assertTrue(l.allow('a',2,60))
        self.assertFalse(l.allow('a',2,60))
        self.assertTrue(l.allow('b',1,60))
        self.assertFalse(l.allow('c',1,60))
        self.assertFalse(l.allow('a',2,60))
        now[0]=61
        self.assertTrue(l.allow('c',1,60))
        self.assertTrue(l.allow('a',2,60))

    def test_forwarded_client_ip_requires_trusted_peer(self):
        self.assertEqual(client_ip('203.0.113.8','198.51.100.1','127.0.0.1/32'),'203.0.113.8')
        self.assertEqual(client_ip('127.0.0.1','198.51.100.1','127.0.0.1/32'),'198.51.100.1')
        self.assertEqual(client_ip('127.0.0.1','not-an-ip','127.0.0.1/32'),'127.0.0.1')
        self.assertEqual(client_ip('127.0.0.1','198.51.100.1',''),'127.0.0.1')

    def test_least_privilege_routes(self):
        self.assertTrue(staff_route_allowed('super_admin','/admin/api/settings','POST'))
        self.assertTrue(staff_route_allowed('finance','/admin/api/deposit','POST'))
        self.assertTrue(staff_route_allowed('services','/admin/api/service-price','POST'))
        self.assertTrue(staff_route_allowed('support','/admin/api/ticket-reply','POST'))
        self.assertTrue(staff_route_allowed('readonly','/admin/api/state','GET'))
        for role in ('readonly','support','services','finance','admin','unknown'):
            for endpoint in ('settings','staff-roles','cash-gateway/config','pairing/create','auto-recharge/kill-switch','notify-sync','backup-now','ai-assistant/credentials'):
                self.assertFalse(staff_route_allowed(role,'/admin/api/'+endpoint,'POST'),(role,endpoint))
            self.assertFalse(staff_route_allowed(role,'/admin/api/future-route','GET'))
        self.assertFalse(staff_route_allowed('support','/admin/api/deposit','POST'))
        self.assertFalse(staff_route_allowed('services','/admin/api/user-balance','POST'))

    def test_scoped_state_preserves_owner_and_redacts_staff(self):
        state={'users':[{'user_id':'fixture'}],'orders':[{'total':5}],'pending_deposits':[{'amount':5}],
               'stats':{'users_count':1,'revenue_today':5,'api_key':'fake'},
               'settings':{'store_name':'store','webhook_secret':'fake'},'staff_accounts':[{}],
               'services':[{}],'wallet_ledger':[{}], 'bot_health':{'total_wallet_egp':5}}
        self.assertIs(staff_state(state,'super_admin'),state)
        result=staff_state(state,'readonly')
        self.assertEqual(result['users'],[])
        self.assertNotIn('wallet_ledger',result)
        self.assertNotIn('bot_health',result)
        self.assertNotIn('revenue_today',result['stats'])
        self.assertNotIn('webhook_secret',result['settings'])
        self.assertNotIn('staff_accounts',result)
        self.assertEqual(staff_state(state,'finance')['wallet_ledger'],[{}])
        self.assertNotIn('wallet_ledger',staff_state(state,'services'))
        self.assertEqual(staff_state(state,'support')['pending_deposits'],[])

    def test_actual_auth_function_owner_valid_staff_and_rate_limit(self):
        req=SimpleNamespace(path='/admin/api/settings',method='POST',headers={'X-Admin-Key':'owner-fixture'})
        scope={'request':req,'_get_client_ip':lambda:'192.0.2.1','_is_sec_ip_blocked':lambda ip:False,
               '_get_admin_identity':lambda:('super_admin','owner'),'ADMIN_WEB_TOKEN':'owner-fixture',
               'ADMIN_ACCESS_PIN':'','hmac':hmac,'hashlib':hashlib,'staff_route_allowed':staff_route_allowed,
               '_record_sec_auth_failure':Mock(),'_ADMIN_RATE':SlidingRateLimit(),'abort':Mock(side_effect=RuntimeError('429'))}
        auth=isolated('_is_admin_web_authorized',scope)
        self.assertTrue(auth())
        scope['_get_admin_identity']=lambda:('services','staff')
        req.headers={'X-Admin-Key':'staff-fixture'}
        self.assertFalse(auth())
        req.path='/admin/api/service-price'
        self.assertTrue(auth())
        scope['_ADMIN_RATE']=SimpleNamespace(allow=lambda *a:False)
        with self.assertRaisesRegex(RuntimeError,'429'):auth()
        scope['_ADMIN_RATE']=SlidingRateLimit()
        scope['_is_sec_ip_blocked']=lambda ip:True
        req.headers={'X-Admin-Key':'owner-fixture'}
        req.path='/admin/api/settings'
        self.assertTrue(auth())

    def test_parser_route_is_strictly_dry_and_owner_only(self):
        matcher=Mock(return_value={'status':'test_ok','amount':10})
        check=Mock(return_value=True)
        ns={'_is_admin_web_authorized':check,'jsonify':lambda x:x,'process_incoming_payment_notification':matcher}
        f=isolated('admin_api_notify_parser_test',ns)
        self.assertEqual(f()['status'],'test_ok')
        self.assertEqual(matcher.call_args.kwargs['app_name'],'AdminTest')
        self.assertEqual(matcher.call_args.kwargs['extra_data'],{'dry_run':True})
        check.assert_called_with(required_roles=('super_admin',))
        check.return_value=False;matcher.reset_mock()
        self.assertEqual(f()[1],403)
        matcher.assert_not_called()

    def test_data_file_private_permissions_and_preservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            protect_data_directory(tmp)
            if os.name=='posix':self.assertEqual(Path(tmp).stat().st_mode&0o777,0o700)
            p=Path(tmp)/'users_db.json'
            original={'fixture':{'balance':25}}
            save_json_file(p,original)
            self.assertEqual(load_json_file(p),original)
            save_json_file(p,{})
            self.assertEqual(load_json_file(p),original)
            updated={'fixture':{'balance':25,'notes':'test'}}
            save_json_file(p,updated)
            self.assertEqual(load_json_file(p),updated)
            self.assertEqual(load_json_file(str(p)+'.bak'),original)
            if os.name=='posix':
                self.assertEqual(p.stat().st_mode&0o777,0o600)
                self.assertEqual(Path(str(p)+'.bak').stat().st_mode&0o777,0o600)

    def test_secret_scanner_reports_rule_not_value(self):
        from scripts.check_secrets import inspect
        fake = b'ghp_' + b'A'*36
        hits = list(inspect('fixture.py', fake))
        self.assertEqual(hits,[('github-token','fixture.py',1)])
        self.assertNotIn(fake.decode(),str(hits))
        self.assertEqual(list(inspect('.env',b'KEY=example')),[('private-file','.env',1)])
        self.assertEqual(list(inspect('.env.example',b'KEY=')),[])

    def test_admin_origin_pinned_and_public_pages_exclude_admin(self):
        subprocess.run(["node", "tests/admin_origin_security.cjs"], cwd=ROOT, check=True)
        workflow=(ROOT/".github/workflows/pages.yml").read_text()
        self.assertIn("rm -f /tmp/public-storefront/admin.html", workflow)
        self.assertIn('path: "/tmp/public-storefront"', workflow)
        self.assertIn("pages deploy docs --project-name=smartservicesbot", workflow)

    def test_web_frontend_no_persistent_admin_or_exposed_webhook_key(self):
        html=(ROOT/'docs/admin.html').read_text();sync=(ROOT/'docs/sync.js').read_text()
        for page in (html,sync):
            self.assertNotIn("localStorage.setItem('ss_admin_key'",page)
        self.assertNotIn('STATE.settings.webhook_secret',html)
        self.assertNotIn('notifyhook?secret=',html)
        state=next(n for n in TREE.body if isinstance(n,ast.FunctionDef) and n.name=='admin_api_state')
        state_text=ast.get_source_segment(BOT,state)
        self.assertNotIn('"webhook_secret": WEBHOOK_SECRET',state_text)
        self.assertNotIn('"api_key": str((rv or {}).get("api_key")',state_text)

if __name__=='__main__':
    unittest.main()
