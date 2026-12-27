"""Single-Shell Architecture, Security Hygiene, Light/Dark Theme, and 27-Governorate Audit Tests."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADMIN_HTML = (ROOT / "docs" / "admin.html").read_text(encoding="utf-8")
INDEX_HTML = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
SAAS_CSS = (ROOT / "docs" / "assets" / "smart-saas.css").read_text(encoding="utf-8")
SAAS_JS = (ROOT / "docs" / "assets" / "smart-saas.js").read_text(encoding="utf-8")
SYNC_JS = (ROOT / "docs" / "sync.js").read_text(encoding="utf-8")
PROXY_JS = (ROOT / "functions" / "[[path]].js").read_text(encoding="utf-8")
EGYPT_JSON = json.loads((ROOT / "docs" / "assets" / "egypt-governorates.json").read_text(encoding="utf-8"))
NODE = shutil.which("node")


class SingleShellDashboardTests(unittest.TestCase):
    def test_exactly_one_shell_sidebar_header_overview_and_no_duplicate_ids(self):
        self.assertEqual(len(re.findall(r'<aside\s+id="ssV3Sidebar"', ADMIN_HTML)), 1)
        self.assertEqual(len(re.findall(r'<header\s+id="ssV3Top"', ADMIN_HTML)), 1)
        self.assertEqual(len(re.findall(r'<main\s+id="ssV3Overview"', ADMIN_HTML)), 1)
        self.assertEqual(len(re.findall(r'<dialog\s+id="ssNoraDialog"', ADMIN_HTML)), 1)

        # Zero duplicate shells or world map
        for removed in (
            'id="saasSidebar"',
            'id="vxTopNav"',
            'class="topbar"',
            'id="dashNavGroupBar"',
            'id="vxOverview"',
            'id="saasWidgetBoard"',
            'id="neonWorld"',
            'id="experienceMapAsset"',
            'world-map.svg',
        ):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, ADMIN_HTML)

        # Balanced <div> / </div> inside #ssV3Overview (prevents trapping map/cards in sales-trends grid)
        m = re.search(r'<main\s+id="ssV3Overview"[^>]*>([\s\S]*?)</main>', ADMIN_HTML)
        self.assertIsNotNone(m)
        ov_html = m.group(1)
        opens = len(re.findall(r'<div\b[^>]*>', ov_html))
        closes = len(re.findall(r'</div>', ov_html))
        self.assertEqual(opens, closes, f"Unbalanced divs in #ssV3Overview: opens={opens}, closes={closes}")

        # Zero duplicate HTML IDs across the entire document
        ids = re.findall(r'\bid="([^"]+)"', ADMIN_HTML)
        dups = [k for k, v in Counter(ids).items() if v > 1]
        self.assertEqual(dups, [], f"Duplicate HTML IDs found: {dups}")

    def test_single_unified_design_system_and_obsolete_files_deleted(self):
        self.assertIn('./assets/smart-saas.css?v=15', ADMIN_HTML)
        self.assertIn('./assets/smart-saas.js?v=12', ADMIN_HTML)
        for obsolete in (
            "v2-tokens.css",
            "v2-components.css",
            "desk.css",
            "desk.js",
            "v2-voice.js",
            "classic-pro.css",
            "classic-pro.js",
            "cyber-city.css",
            "cyber-city.js",
            "cyber-city.svg",
        ):
            with self.subTest(obsolete=obsolete):
                self.assertFalse((ROOT / "docs" / "assets" / obsolete).exists())
                self.assertNotIn(obsolete, ADMIN_HTML)
        for style_id in ("vxThemeStyles", "enterpriseSaasTokens", "neonStyles", "ccStyles", "orbitLayout", "studio-ui"):
            self.assertNotIn(f'id="{style_id}"', ADMIN_HTML)

    def test_persisted_theme_and_dark_mode_toggle_present(self):
        self.assertIn("document.documentElement.dataset.theme = dashboardPreference() || 'dark';", ADMIN_HTML)
        self.assertIn('id="ssThemeToggle"', ADMIN_HTML)
        self.assertIn('[data-theme="light"]', SAAS_CSS)
        self.assertIn('[data-theme="dark"]', SAAS_CSS)
        self.assertIn("ss_theme_mode", ADMIN_HTML)

    def test_no_sensitive_config_or_fake_online_defaults_in_unauth_html(self):
        for secret_or_fake in (
            "01028835231",
            "1941469722",
            "emadabdelhailm",
            "متصل سحابياً",
            "متصل ومزامن",
            "متصل لحظياً بين الموقع والبوت",
            "Live Database Connected",
        ):
            with self.subTest(item=secret_or_fake):
                self.assertNotIn(secret_or_fake, ADMIN_HTML)
        self.assertIsNone(re.search(r'AIzaSy[A-Za-z0-9_-]{10,}', ADMIN_HTML), "Real Gemini API key found!")
        self.assertIn('data-state="offline"', ADMIN_HTML)

    def test_no_unguarded_missing_get_element_by_id_calls(self):
        existing = set(re.findall(r'\bid="([^"]+)"', ADMIN_HTML))
        bad = []
        for m in re.finditer(r"document\.getElementById\(\s*['\"]([A-Za-z0-9_\-]+)['\"]\s*\)\.", ADMIN_HTML):
            eid = m.group(1)
            if eid not in existing:
                bad.append((ADMIN_HTML.count("\n", 0, m.start()) + 1, eid))
        self.assertEqual(bad, [], f"Unguarded missing getElementById calls: {bad}")

    def test_egypt_27_governorates_and_storefront_governorate_field(self):
        govs = EGYPT_JSON.get("governorates", [])
        self.assertEqual(len(govs), 27)
        self.assertEqual(len({g["code"] for g in govs}), 27)
        self.assertIn('id="ssEgyptSection"', ADMIN_HTML)
        self.assertIn('id="ordGovFilter"', ADMIN_HTML)
        self.assertIn('id="ordSourceFilter"', ADMIN_HTML)
        self.assertIn('id="checkoutGovernorate"', INDEX_HTML)

    def test_nora_human_ai_voice_priority_and_acceptance(self):
        import base64
        import os
        import tempfile
        from unittest.mock import patch
        from smart_core import noor

        noor_src = (ROOT / "smart_core" / "noor.py").read_text(encoding="utf-8")
        self.assertIn("'speech':['eleven_multilingual_v2','gpt-4o-mini-tts','Aoede','ar-EG-SalmaNeural']", noor_src)
        self.assertIn("voice_settings=dict(stability=0.42", noor_src)
        self.assertIn("def speech(model, token, timeout, text, emotion='idle', fast=False):", noor_src)
        bot_src = (ROOT / "bot.py").read_text(encoding="utf-8")
        self.assertIn("'auto', 'eleven_multilingual_v2', 'eleven_flash_v2_5', 'gpt-4o-mini-tts'", bot_src)
        self.assertIn("voice_mode", bot_src)
        self.assertIn('option value="auto"', ADMIN_HTML)
        self.assertIn('option value="eleven_multilingual_v2"', ADMIN_HTML)
        self.assertIn("handleNoraHandsFreeSpeech", ADMIN_HTML)
        self.assertIn("ssNoraWakeBtn", SAAS_JS)
        local_src = (ROOT / "smart_core" / "local_speech.py").read_text(encoding="utf-8")
        self.assertIn("beam_size=1", local_src)
        self.assertIn("vad_filter=True", local_src)
        for token in ('id="noraElevenKey"', 'id="noraOpenaiKey"', 'id="noraFallbackActions"', 'saveNoraVoiceKeys', 'openNoraKeySettings'):
            with self.subTest(token=token):
                self.assertIn(token, ADMIN_HTML)

        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {}, clear=True):
            # Missing key diagnosis
            self.assertEqual(noor.diagnose_speech(folder, {}, 'eleven_multilingual_v2', 'ar-EG-SalmaNeural'),
                             ('missing_key', 'ELEVENLABS'))
            self.assertEqual(noor.diagnose_speech(folder, {}, 'Aoede', 'Aoede'), (None, None))
            self.assertEqual(noor.diagnose_speech(folder, {}, None, 'ar-EG-SalmaNeural'), (None, None))

            # Explicit preferred overrides saved server preference and records error reason on fallback
            noor.preferences(folder, {'speech': 'ar-EG-SalmaNeural'})
            quota_err = ValueError('quota')
            quota_err.status_code = 429
            with patch.object(noor, 'speech', side_effect=[quota_err, b'RIFF' + b'x' * 200]) as mocked_speech:
                audio, engine = noor.route('speech', folder, {'gemini_api_key': 'test-key'}, 'أهلا', preferred='Aoede')
                self.assertTrue(audio.startswith(b'RIFF'))
                self.assertEqual(engine, 'ar-EG-SalmaNeural')
                self.assertEqual(mocked_speech.call_args_list[0].args[0], 'Aoede')
                self.assertEqual(noor.diagnose_speech(folder, {'gemini_api_key': 'test-key'}, 'Aoede', engine),
                                 ('quota', 'GEMINI'))

            # Gemini TTS extracts inlineData when parts[0] is text and falls back on 404
            err_404 = ValueError('not found')
            err_404.status_code = 404
            fake_pcm = base64.b64encode(b'\x00\x00' * 120).decode()
            with patch.object(noor, 'google', side_effect=[
                err_404,
                [{'text': 'note'}, {'inlineData': {'data': fake_pcm}}],
            ]) as mocked_google:
                wav = noor.speech('Aoede', 'test-key', 10, 'أهلاً يا عماد')
                self.assertTrue(wav.startswith(b'RIFF'))
                self.assertEqual([c.args[0] for c in mocked_google.call_args_list],
                                 ['gemini-2.5-flash-preview-tts', 'gemini-2.5-flash-tts'])

            # ElevenLabs fast mode uses eleven_flash_v2_5 + low-latency mp3_22050_32 and retries multilingual on 404
            fake_resp = type('R', (), {'content': b'ID3' + b'x' * 200})()
            with patch.object(noor, 'post', side_effect=[err_404, fake_resp]) as mocked_post:
                mp3 = noor.speech('eleven_multilingual_v2', 'el-key', 10, 'أهلاً', fast=True)
                self.assertTrue(mp3.startswith(b'ID3'))
                first_url, first_json = mocked_post.call_args_list[0].args[0], mocked_post.call_args_list[0].kwargs['json']
                self.assertIn('optimize_streaming_latency=3&output_format=mp3_22050_32', first_url)
                self.assertEqual(first_json['model_id'], 'eleven_flash_v2_5')
                self.assertEqual(mocked_post.call_args_list[1].kwargs['json']['model_id'], 'eleven_multilingual_v2')

            # route(..., fast=True) tries eleven_flash_v2_5 first when no explicit preference is set
            noor.preferences(folder, {'speech': 'auto'})
            with patch.object(noor, 'speech', return_value=b'ID3' + b'x' * 200) as mocked_speech:
                audio, engine = noor.route('speech', folder, {'elevenlabs_api_key': 'el-key'}, 'أهلاً', fast=True)
                self.assertEqual(engine, 'eleven_flash_v2_5')
                self.assertTrue(mocked_speech.call_args.kwargs['fast'])

    def test_security_headers_noopener_and_ai_brain_fallback(self):
        import os
        import tempfile
        from unittest.mock import patch
        from smart_core import noor

        # Proxy security headers for both admin & storefront
        for hdr in ('Strict-Transport-Security', 'X-Content-Type-Options', 'Referrer-Policy', 'Permissions-Policy'):
            self.assertIn(hdr, PROXY_JS)

        # Zero target="_blank" without rel="noopener" across admin.html & index.html (supports multi-line tags)
        for name, src in (('admin.html', ADMIN_HTML), ('index.html', INDEX_HTML)):
            bad = [
                " ".join(m.group(0).split())[:120]
                for m in re.finditer(r'<a\b[^>]*>', src, re.I)
                if re.search(r'\btarget\s*=\s*["\']_blank["\']', m.group(0), re.I)
                and 'noopener' not in m.group(0).lower()
            ]
            self.assertEqual(bad, [], f"{name} has target=_blank missing rel=noopener: {bad}")

        # Bot uses x-goog-api-key header (not URL query key) and rate-limits public cart/visit
        bot_src = (ROOT / "bot.py").read_text(encoding="utf-8")
        self.assertIn('headers={"x-goog-api-key": new_key}', bot_src)
        self.assertIn('_check_public_rate_limit("pub_abandoned_cart"', bot_src)
        self.assertIn('_check_public_rate_limit("pub_visit"', bot_src)

        # Nora brain cascades from 404 to gemini-2.5-flash & caches working model
        noor._WORKING_GEMINI_BRAIN = None
        err_404 = ValueError('not found')
        err_404.status_code = 404
        with patch.object(noor, 'google', side_effect=[err_404, [{'text': 'أهلاً يا عماد'}]]) as mg:
            out = noor.brain('gemini-3.5-flash-lite', 'test-key', 10, 'hi')
            self.assertEqual(out, 'أهلاً يا عماد')
            self.assertEqual(mg.call_args_list[1].args[0], 'gemini-2.5-flash')
            self.assertEqual(noor._WORKING_GEMINI_BRAIN, 'gemini-2.5-flash')
        noor._WORKING_GEMINI_BRAIN = None

        # Nora brain fails over from Timeout on gemini-2.5-flash to gemini-2.0-flash and caches it
        import requests as _req
        noor._WORKING_GEMINI_BRAIN = None
        with patch.object(noor, 'google', side_effect=[_req.Timeout('slow'), [{'text': 'جاهزة'}]]) as mg:
            out = noor.brain('gemini-2.5-flash', 'test-key', 20, 'hi')
            self.assertEqual(out, 'جاهزة')
            self.assertEqual([c.args[0] for c in mg.call_args_list], ['gemini-2.5-flash', 'gemini-2.0-flash'])
            self.assertEqual(noor._WORKING_GEMINI_BRAIN, 'gemini-2.0-flash')
        noor._WORKING_GEMINI_BRAIN = None

        # Groq falls back from empty/None content on openai/gpt-oss-20b to llama-3.3-70b-versatile
        r_empty = type('R', (), {'json': lambda s: {'choices': [{'message': {'content': None}}]}})()
        r_ok = type('R', (), {'json': lambda s: {'choices': [{'message': {'content': 'تمام'}}]}})()
        with patch.object(noor, 'post', side_effect=[r_empty, r_ok]) as mp:
            self.assertEqual(noor.brain('groq', 'gsk_test', 10, 'hi'), 'تمام')
            self.assertEqual(mp.call_args_list[1].kwargs['json']['model'], 'llama-3.3-70b-versatile')

    def test_stable_production_proxy_and_strict_admin_cors(self):
        self.assertIn("PRODUCTION_API_URL", PROXY_JS)
        self.assertIn("/api/proxy-status", PROXY_JS)
        self.assertIn("isAllowedAdminOrigin", PROXY_JS)
        self.assertIn("Vary", PROXY_JS)
        self.assertIn("https://smartservicesbot.pages.dev", SYNC_JS)

    @unittest.skipUnless(NODE, "Node.js required for JS syntax verification")
    def test_all_external_and_inline_scripts_parse(self):
        for p in (
            ROOT / "docs" / "assets" / "smart-saas.js",
            ROOT / "docs" / "sync.js",
        ):
            res = subprocess.run([NODE, "--check", str(p)], capture_output=True, text=True, timeout=15)
            self.assertEqual(res.returncode, 0, f"{p}: {res.stderr}")

        # Verify every inline <script> block in docs/admin.html
        blocks = re.findall(r'<script(?:\s+id="([^"]*)")?\s*>([\s\S]*?)</script>', ADMIN_HTML)
        self.assertGreater(len(blocks), 0)
        with tempfile.TemporaryDirectory() as tmp:
            for idx, (sid, code) in enumerate(blocks):
                if not code.strip():
                    continue
                fp = Path(tmp) / f"inline_{idx}_{sid or 'main'}.js"
                fp.write_text(code, encoding="utf-8")
                res = subprocess.run([NODE, "--check", str(fp)], capture_output=True, text=True, timeout=15)
                self.assertEqual(res.returncode, 0, f"Inline script {sid or idx} failed: {res.stderr}")


if __name__ == "__main__":
    unittest.main()
