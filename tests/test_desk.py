import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from smart_core import geo, noor


class DeskTests(unittest.TestCase):
    def test_missing_coordinates(self):
        self.assertNotIn('lat', geo.checkout({}, None))
        self.assertFalse(geo.point('nan', 0))
        self.assertFalse(geo.point(91, 0))

    def test_coarse_location_and_privacy(self):
        with TemporaryDirectory() as folder:
            token = geo.visit(folder, {'CF-IPLatitude':'30.046', 'CF-IPLongitude':'31.237',
                                       'CF-IPCity':'Test%20City', 'CF-IPCountry':'EG'})
            location = geo.checkout({}, token)
            self.assertEqual(location, dict(country='EG', city='Test City', lat=30, lng=31.2))
            rows = geo.summary(folder)['visits']
            self.assertEqual(set(rows[0]), set(location) | {'ts'})
            self.assertNotIn(token, json.dumps(rows))

    def test_settings_allowlist(self):
        with TemporaryDirectory() as folder:
            noor.preferences(folder, {'speech':'Kore'})
            with self.assertRaises(ValueError):
                noor.preferences(folder, {'api_key':'invalid'})
            self.assertEqual(noor.preferences(folder)['speech'], 'Kore')
            self.assertEqual([x.name for x in Path(folder).iterdir()], ['noor_providers.json'])

    def test_provider_fallback(self):
        with TemporaryDirectory() as folder, patch.dict(os.environ, {}, clear=True):
            with patch.object(noor, 'brain', side_effect=[ValueError(), 'reply']):
                result = noor.route('brain', folder, {'gemini_api_key':'test','openai_api_key':'test'}, 'hello')
                self.assertEqual(result, ('reply','gpt-4o-mini'))

    def test_stt_error_contract_and_routing_order(self):
        root = Path(__file__).resolve().parents[1]
        bot_src = (root / 'bot.py').read_text(encoding='utf-8')
        html_src = (root / 'docs' / 'admin.html').read_text(encoding='utf-8')
        noor_src = (root / 'smart_core' / 'noor.py').read_text(encoding='utf-8')
        local_src = (root / 'smart_core' / 'local_speech.py').read_text(encoding='utf-8')
        proxy_src = (root / 'functions' / '[[path]].js').read_text(encoding='utf-8')

        self.assertIn("jsonify(ok=False,error='خدمة تفريغ الصوت غير متاحة حالياً، راجع إعدادات نور'),424", bot_src)
        self.assertNotIn("jsonify(ok=False,error='خدمة تفريغ الصوت غير متاحة، راجع إعدادات نور'),503", bot_src)
        self.assertIn("data.error?.message", html_src)
        self.assertIn("js.error?.message", html_src)
        self.assertIn("'listen':['groq','whisper-1','deepgram','gemini','local-whisper']", noor_src)
        self.assertIn("return text or '[silence]'", local_src)
        self.assertIn("!ct.includes('application/json')", proxy_src)

    def test_egypt_governorate_resolution_and_summary(self):
        self.assertEqual(geo.resolve_governorate({'country': 'EG', 'city': 'Nasr City'})['code'], 'CAI')
        self.assertEqual(geo.resolve_governorate({'country': 'EG', 'city': '6th of October'})['code'], 'GIZ')
        self.assertEqual(geo.resolve_governorate({'country': 'EG', 'city': 'المنصورة'})['code'], 'DKH')
        self.assertEqual(geo.resolve_governorate({'country': 'EG', 'lat': 31.2, 'lng': 29.9})['code'], 'ALX')
        self.assertIsNone(geo.resolve_governorate({'country': 'US', 'city': 'New York', 'lat': 40.7, 'lng': -74.0}))

        orders = [
            {'geo': {'country': 'EG', 'city': 'Cairo'}, 'total': 400, 'date': '2026-12-21 10:00:00', 'items_summary': 'ChatGPT Plus', 'source': 'website'},
            {'geo': {'country': 'EG', 'city': 'Nasr City'}, 'total': 250, 'date': '2026-12-21 11:00:00', 'items_summary': 'Canva Pro', 'source': 'telegram_bot'},
            {'geo': {'country': 'EG', 'city': 'Alexandria'}, 'total': 300, 'date': '2026-12-21 09:00:00', 'items_summary': 'Claude API', 'source': 'website'},
            {'geo': {'country': 'US', 'city': 'Miami'}, 'total': 999, 'date': '2026-12-21 08:00:00', 'items_summary': 'Other'},
        ]
        visits = [
            {'country': 'EG', 'city': 'Cairo', 'ts': 1700000000},
            {'country': 'EG', 'city': 'Alexandria', 'ts': 1700000001},
            {'country': 'EG', 'city': 'Tanta', 'ts': 1700000002},
        ]
        summary = geo.governorates_summary(orders, visits)
        self.assertEqual(len(summary), 3)
        self.assertEqual(summary[0]['code'], 'CAI')
        self.assertEqual(summary[0]['orders'], 2)
        self.assertEqual(summary[0]['revenue'], 650.0)
        self.assertEqual(summary[0]['visits'], 1)
        self.assertEqual(summary[0]['sources'], {'website': 1, 'telegram_bot': 1})
        self.assertEqual(summary[1]['code'], 'ALX')
        self.assertEqual(summary[2]['code'], 'GHR')
        self.assertEqual(summary[2]['orders'], 0)
        self.assertEqual(summary[2]['visits'], 1)
