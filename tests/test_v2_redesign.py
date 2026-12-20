"""Unit checks for SmartServicesBot Dashboard Redesign V2 assets and contracts."""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADMIN_HTML = (ROOT / "docs" / "admin.html").read_text(encoding="utf-8")
TOKENS_CSS = (ROOT / "docs" / "assets" / "v2-tokens.css").read_text(encoding="utf-8")
COMPONENTS_CSS = (ROOT / "docs" / "assets" / "v2-components.css").read_text(encoding="utf-8")
VOICE_JS = (ROOT / "docs" / "assets" / "v2-voice.js").read_text(encoding="utf-8")
NODE = shutil.which("node")


class DashboardV2Tests(unittest.TestCase):
    def test_v2_assets_are_linked_in_admin_html(self):
        for asset in (
            "./assets/v2-tokens.css?v=1",
            "./assets/v2-components.css?v=2",
            "./assets/v2-voice.js?v=1",
            "./assets/desk.css?v=12",
            "./assets/desk.js?v=12",
        ):
            with self.subTest(asset=asset):
                self.assertIn(asset, ADMIN_HTML)

    def test_required_brand_palette_tokens_present(self):
        for hex_code in ("#030405", "#0F1E56", "#6990F2", "#37509D", "#A0ADBC", "#F4F3F7"):
            with self.subTest(hex_code=hex_code):
                self.assertIn(hex_code, TOKENS_CSS)

    def test_light_mode_responsive_and_reduced_motion(self):
        self.assertIn("theme-light", TOKENS_CSS)
        self.assertIn("theme-light", COMPONENTS_CSS)
        self.assertIn("@media (max-width: 1120px)", COMPONENTS_CSS)
        self.assertIn("@media (max-width: 820px)", COMPONENTS_CSS)
        self.assertIn("@media (max-width: 680px)", COMPONENTS_CSS)
        self.assertIn("@media (prefers-reduced-motion: reduce)", COMPONENTS_CSS)

    def test_voice_module_preserves_hooks_and_permissions(self):
        for token in (
            "deskWaveCanvas",
            "deskMicPerm",
            "window.deskVoiceState",
            "navigator.permissions.query",
            "prefers-reduced-motion",
            "ssV3Render",
        ):
            with self.subTest(token=token):
                self.assertIn(token, VOICE_JS)

    @unittest.skipUnless(NODE, "Node.js is required for JavaScript syntax checks")
    def test_v2_and_desk_js_parse(self):
        for script in ("desk.js", "v2-voice.js"):
            with self.subTest(script=script):
                res = subprocess.run(
                    [NODE, "--check", str(ROOT / "docs" / "assets" / script)],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                self.assertEqual(res.returncode, 0, res.stderr)


if __name__ == "__main__":
    unittest.main()
