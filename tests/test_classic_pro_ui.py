"""Unit tests for the Classic Executive SaaS Dashboard theme and brand logo."""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADMIN_HTML = (ROOT / "docs" / "admin.html").read_text(encoding="utf-8")
CLASSIC_CSS = (ROOT / "docs" / "assets" / "classic-pro.css").read_text(encoding="utf-8")
CLASSIC_JS = (ROOT / "docs" / "assets" / "classic-pro.js").read_text(encoding="utf-8")
LOGO_SVG = (ROOT / "docs" / "brand_logo.svg").read_text(encoding="utf-8")
NODE = shutil.which("node")


class ClassicProDashboardTests(unittest.TestCase):
    def test_cyber_city_removed_and_classic_pro_linked_last(self):
        self.assertNotIn("cyber-city.css", ADMIN_HTML)
        self.assertNotIn("cyber-city.js", ADMIN_HTML)
        self.assertIn('./assets/classic-pro.css?v=2', ADMIN_HTML)
        self.assertIn('./assets/classic-pro.js?v=2', ADMIN_HTML)
        self.assertGreater(
            ADMIN_HTML.index('./assets/classic-pro.css?v=2'),
            ADMIN_HTML.index('./assets/desk.css?v=13'),
        )
        self.assertGreater(
            ADMIN_HTML.index('./assets/classic-pro.js?v=2'),
            ADMIN_HTML.index('./assets/v2-voice.js?v=2'),
        )

    def test_compact_floating_nora_and_egypt_map_present(self):
        self.assertIn("width: min(410px", CLASSIC_CSS)
        self.assertIn("cp-nora-expanded", CLASSIC_CSS)
        self.assertIn("#cpNoraFab", CLASSIC_CSS)
        self.assertIn("cpNoraFab", CLASSIC_JS)
        self.assertIn("cpEgyptMap", CLASSIC_JS)
        self.assertIn("cpGovList", CLASSIC_JS)
        self.assertIn("EGYPT_GOVS", CLASSIC_JS)
        self.assertIn("/admin/api/noor-health", CLASSIC_JS)

    def test_brand_logo_svg_and_favicon_wired(self):
        self.assertIn("<svg", LOGO_SVG)
        self.assertIn("ssLeftS", LOGO_SVG)
        self.assertIn("ssRightS", LOGO_SVG)
        self.assertIn('rel="icon" type="image/svg+xml" href="./brand_logo.svg"', ADMIN_HTML)
        self.assertIn('./brand_logo.svg', ADMIN_HTML)

    def test_dark_light_tokens_responsive_and_reduced_motion(self):
        self.assertIn("html body:not(.theme-light)", CLASSIC_CSS)
        self.assertIn("html body.theme-light", CLASSIC_CSS)
        self.assertIn("tabular-nums", CLASSIC_CSS)
        self.assertIn("@media (max-width: 1120px)", CLASSIC_CSS)
        self.assertIn("@media (max-width: 820px)", CLASSIC_CSS)
        self.assertIn("@media (max-width: 680px)", CLASSIC_CSS)
        self.assertIn("@media (max-width: 480px)", CLASSIC_CSS)
        self.assertIn("@media (prefers-reduced-motion: reduce)", CLASSIC_CSS)
        self.assertIn("ss_theme_mode", CLASSIC_JS)

    @unittest.skipUnless(NODE, "Node.js is required for JS syntax verification")
    def test_classic_pro_js_parses(self):
        res = subprocess.run(
            [NODE, "--check", str(ROOT / "docs" / "assets" / "classic-pro.js")],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(res.returncode, 0, res.stderr)


if __name__ == "__main__":
    unittest.main()
