"""No network, live credentials, payment or database access in this fixture."""
import ast
import json
import re
import socket
import threading
import time
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from smart_core import provider_catalog as pc

ROOT = Path(__file__).resolve().parents[1]
TREE = ast.parse((ROOT / 'bot.py').read_text())

def isolated(fn, scope):
    target = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == fn)
    target.decorator_list = []
    exec(compile(ast.Module(body=[target], type_ignores=[]), 'bot.py', 'exec'), scope)
    return scope[fn]

def dns(*addresses):
    return lambda *_args, **_kw: [(socket.AF_INET6 if ':' in ip else socket.AF_INET,
        socket.SOCK_STREAM, 6, '', (ip, 443)) for ip in addresses]

class ProviderCatalogTests(unittest.TestCase):
    def test_public_https_blocks_private_mixed_and_bad_url(self):
        for url in ('http://catalog.example/services', 'https://localhost/',
                    'https://catalog.example:8443/api', 'https://user:pass@catalog.example/api',
                    'https://catalog.example/api?token=fixture', 'https://catalog.example/api#x'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                pc.public_https_address(url, resolver=dns('8.8.8.8'))
        for addresses in (('127.0.0.1',), ('10.0.0.1',), ('169.254.169.254',),
                          ('100.64.0.1',), ('::1',), ('fc00::1',), ('::ffff:127.0.0.1',),
                          ('8.8.8.8','10.0.0.1'), ('224.0.0.1',), ()):
            with self.subTest(addresses=addresses), self.assertRaises(ValueError):
                pc.public_https_address('https://catalog.example/api', resolver=dns(*addresses))
        parsed, addresses = pc.public_https_address('https://catalog.example/api', resolver=dns('8.8.8.8'))
        self.assertEqual(parsed.hostname, 'catalog.example')
        self.assertEqual(addresses, ['8.8.8.8'])

    def test_secure_request_pins_address_and_refuses_redirect(self):
        conn = Mock()
        conn.getresponse.return_value = SimpleNamespace(status=200, read=lambda n: b'{"services":[]}')
        with patch.object(pc.socket, 'getaddrinfo', dns('8.8.8.8')), \
                patch.object(pc.http.client, 'HTTPSConnection', return_value=conn) as ctor, \
                patch.object(pc.socket, 'create_connection') as dial:
            resp = pc.secure_catalog_request('https://catalog.example/api', params={'limit': 10})
            self.assertEqual(resp.json(), {'services': []})
            self.assertEqual(ctor.call_args.args[0], 'catalog.example')
            conn._create_connection(('catalog.example',443), 10)
            dial.assert_called_once_with(('8.8.8.8',443),10,None)
            self.assertEqual(conn.request.call_args.args[:2], ('GET','/api?limit=10'))
            conn.getresponse.return_value = SimpleNamespace(status=302, read=Mock())
            with self.assertRaises(ValueError):
                pc.secure_catalog_request('https://catalog.example/api')
            conn.getresponse.return_value.read.assert_not_called()
            conn.getresponse.return_value = SimpleNamespace(status=200, read=lambda n: b'x'*n)
            with self.assertRaises(ValueError):
                pc.secure_catalog_request('https://catalog.example/api')

    def setUp(self):
        self.row = dict(ext_id='item_01',name='Service',category='Category',
                        cost_egp=50.0,cost_usd=1.0,raw_price=1.0,currency='USD',
                        stock=3,is_active=True,description='A service',image_url='',
                        suggested_price_egp=60.0,suggested_price_usd=1.2)
        self.provider = dict(id='extp_one',name='Fixture provider',api_url='https://catalog.example/api',
                             order_url='https://catalog.example/orders',api_key='fixture-only',
                             api_mode='rest',currency='USD',markup_percent=20.0,auto_order=False)
        self.secret='non-production-fixture'
        self.signed=dict(self.row,preview_proof=pc.sign_preview(self.secret,self.provider,self.row))

    def test_browser_number_roundtrip_and_edit_allowed(self):
        browser_row={k:(int(v) if isinstance(v,float) and v.is_integer() else v) for k,v in self.signed.items()}
        browser_row.update(selling_price=65.0,selling_price_usd=1.3)
        cleaned=pc.verified_preview_row(self.secret,self.provider,browser_row)
        self.assertEqual(cleaned['selling_price'],65.0)
        self.assertEqual(cleaned['cost_egp'],50.0)

    def test_reject_unsigned_changed_expired_wrong_provider_and_nonfinite(self):
        edits = [
            dict(self.signed, preview_proof=''),
            dict(self.signed, cost_egp=1),
            dict(self.signed, ext_id='other'),
            dict(self.signed, stock=99),
            dict(self.signed, description='changed'),
            dict(self.signed, selling_price=float('nan')),
            dict(self.signed, selling_price=-1),
        ]
        for row in edits:
            with self.subTest(row=row.get('ext_id')),self.assertRaises(ValueError):
                pc.verified_preview_row(self.secret,self.provider,row)
        with self.assertRaises(ValueError):
            pc.verified_preview_row(self.secret,dict(self.provider,auto_order=True),self.signed)
        with self.assertRaises(ValueError):
            pc.verified_preview_row(self.secret,self.provider,self.signed,now=time.time()+901)

    def test_import_route_atomic_and_owner_only(self):
        req=SimpleNamespace(get_json=lambda **_: None)
        catalogue={'manual':{'name':'Preserve existing'}}
        role=['super_admin']
        save=Mock()
        scope=dict(request=req,jsonify=lambda v:v,_is_admin_web_authorized=lambda:True,
            _get_admin_identity=lambda:(role[0],'fixture'),provider_catalog=pc,
            time=time, uuid=uuid,re=re, DB_LOCK=threading.RLock(),
            EXTERNAL_PROVIDERS={'extp_one':self.provider},CUSTOM_SERVICES=catalogue,
            ADMIN_WEB_TOKEN=self.secret,get_usd_egp_rate=lambda:50,
            CUSTOM_SERVICES_FILE='fixture',save_json_file=save,
            _format_egypt_time=lambda _:'fixture',
            _infer_customer_category=lambda *_:'Category',_format_customer_service_description=lambda d,**_:d['description'],
            _SERVICES_CACHE={},_request_live_bot_data_sync=Mock(),
            threading=SimpleNamespace(Thread=Mock()))
        scope['_make_external_service_id']=isolated('_make_external_service_id',scope)
        importer=isolated('admin_api_external_services_import',scope)
        payload=dict(provider_id='extp_one',confirm_import=True,services=[self.signed])
        req.get_json=lambda **_:dict(payload,confirm_import=False)
        self.assertEqual(importer()[1],400)
        req.get_json=lambda **_:payload
        role[0]='services'
        self.assertEqual(importer()[1],403)
        role[0]='super_admin'
        bad=dict(self.signed,cost_egp=1)
        req.get_json=lambda **_:dict(payload,services=[self.signed,bad])
        self.assertEqual(importer()[1],400)
        self.assertEqual(set(catalogue),{'manual'})
        req.get_json=lambda **_:dict(payload,auto_order=True,services=[self.signed])
        result=importer()
        self.assertEqual(result['added_count'],1)
        imported=catalogue[result['added_ids'][0]]
        self.assertEqual(imported['fulfillment'],'manual') # payload cannot change provider mode
        self.assertEqual(imported['ext_cost_egp'],50)
        self.assertEqual(catalogue['manual'],{'name':'Preserve existing'})
        self.assertEqual(importer()[1],409)
        save.assert_called_once()

    def test_export_requires_valid_schema_and_no_sensitive_fields(self):
        row=dict(id='example-1',name='Demo',price=50.0,currency='EGP',stock=3)
        self.assertEqual(pc.validate_export({'services':[row]}), [row])
        for invalid in ([dict(row,api_key='secret')],[dict(row,stock=-1)],[dict(row,price=float('inf'))],
                        [dict(row,currency='BTC')],[row,row],[],[dict(row,stock=True)]):
            with self.subTest(case=invalid), self.assertRaises(ValueError):
                pc.validate_export(invalid)

    def test_export_pull_never_contacts_supplier_or_publishes_services(self):
        req=SimpleNamespace(get_json=lambda **_:dict(source_authorized=True,catalog_export=[
            dict(id='example-1',name='Demo',price=50,currency='EGP',stock=3)],name='File source',
            auto_order=True,auto_sync=True,api_key='not-used'))
        providers={}
        catalogue={}
        live=Mock(side_effect=AssertionError('must not call external provider'))
        scope=dict(request=req,jsonify=lambda v:v,_is_admin_web_authorized=lambda:True,
                   _get_admin_identity=lambda:('super_admin','fixture'),provider_catalog=pc,
                   EXTERNAL_PROVIDERS=providers,CUSTOM_SERVICES=catalogue,DB_LOCK=threading.RLock(),
                   time=time,uuid=uuid,re=re,ADMIN_WEB_TOKEN=self.secret,get_usd_egp_rate=lambda:50,
                   EXTERNAL_PROVIDERS_FILE='fixture-providers',save_json_file=Mock(),
                   _request_live_bot_data_sync=Mock(),_format_egypt_time=lambda _:'fixture',
                   _clean_ext_api_key=lambda k:str(k or ''),_fetch_external_api_catalog=live,
                   _fetch_external_wallet=live,_infer_customer_category=lambda *_:'Demo')
        scope['_parse_ext_price_and_curr']=isolated('_parse_ext_price_and_curr',scope)
        scope['_normalize_external_catalog_items']=isolated('_normalize_external_catalog_items',scope)
        scope['_make_external_service_id']=isolated('_make_external_service_id',scope)
        pull=isolated('admin_api_external_providers_pull',scope)
        result=pull()
        self.assertEqual(result['count'],1)
        self.assertNotIn('not-used',json.dumps(result))
        live.assert_not_called()
        self.assertEqual(catalogue,{})
        saved=providers[result['provider_id']]
        self.assertEqual(saved['api_mode'],'export')
        self.assertEqual(saved['api_url'],'')
        self.assertEqual(saved['api_key'],'')
        self.assertFalse(saved['auto_order'])
        self.assertFalse(saved['auto_sync'])
        self.assertEqual(pc.verified_preview_row(self.secret,saved,result['services'][0])['cost_egp'],50)

    def test_existing_key_cannot_be_reused_on_new_origin_and_no_fetch_occurs(self):
        req=SimpleNamespace(get_json=lambda **_:dict(source_authorized=True,provider_id='extp_one',
            api_url='https://new.example/api',api_key=''))
        live=Mock(side_effect=AssertionError('must not call external provider'))
        scope=dict(request=req,jsonify=lambda v:v,_is_admin_web_authorized=lambda:True,
                   _get_admin_identity=lambda:('super_admin','fixture'),provider_catalog=pc,
                   EXTERNAL_PROVIDERS={'extp_one':self.provider}, _clean_ext_api_key=lambda k:str(k or ''),
                   _fetch_external_api_catalog=live,_fetch_external_wallet=live)
        pull=isolated('admin_api_external_providers_pull',scope)
        self.assertEqual(pull()[1],400)
        req.get_json=lambda **_:dict(source_authorized=True,provider_id='extp_one',api_url='https://new.example/api',
                                    api_key=self.provider['api_key'])
        self.assertEqual(pull()[1],400)
        live.assert_not_called()
        self.assertTrue(pc.same_origin('https://catalog.example/api','https://catalog.example:443/products'))
        self.assertFalse(pc.same_origin('https://catalog.example/api','http://catalog.example/api'))
        self.assertFalse(pc.same_origin('https://catalog.example/api','https://catalog.example:8443/api'))

    def test_normalized_catalogue_never_imports_provider_image_urls(self):
        scope=dict(re=re,provider_catalog=pc,_infer_customer_category=lambda *_:'Demo')
        scope['_parse_ext_price_and_curr']=isolated('_parse_ext_price_and_curr',scope)
        normalize=isolated('_normalize_external_catalog_items',scope)
        for img in ('http://127.0.0.1/private','https://169.254.169.254/token','https://catalog.example/redirect',
                    'javascript:alert(1)','data:image/svg+xml,bad'):
            rows=normalize([dict(id='test',name='Example',price=10,currency='EGP',stock=1,image_url=img)])
            self.assertEqual(rows[0]['image_url'],'')
        self.assertTrue(pc.contains_credential({'nested':['prefix: test-key']},'test-key'))
        self.assertFalse(pc.contains_credential({'id':'test-item'},'test-key'))

    def test_provider_metadata_is_plain_display_text(self):
        self.assertEqual(pc.display_text('<img onerror="x">'), '‹img onerror=”x”›')
        self.assertFalse(pc.valid_external_id("x' onclick='alert(1)"))
        self.assertTrue(pc.valid_external_id('service:123-4'))

if __name__ == '__main__':
    unittest.main()
