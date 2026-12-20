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
