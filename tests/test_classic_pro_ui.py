"""Unit tests for the Light-Mode-Only SaaS Dashboard, 27-governorate choropleth, and brand logo."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADMIN_HTML = (ROOT / "docs" / "admin.html").read_text(encoding="utf-8")
INDEX_HTML = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
CLASSIC_CSS = (ROOT / "docs" / "assets" / "classic-pro.css").read_text(encoding="utf-8")
CLASSIC_JS = (ROOT / "docs" / "assets" / "classic-pro.js").read_text(encoding="utf-8")
LOGO_SVG = (ROOT / "docs" / "brand_logo.svg").read_text(encoding="utf-8")
EGYPT_JSON = json.loads((ROOT / "docs" / "assets" / "egypt-governorates.json").read_text(encoding="utf-8"))
NODE = shutil.which("node")


class ClassicProDashboardTests(unittest.TestCase):
    def test_cyber_city_completely_removed_and_v3_linked_last(self):
        for obsolete in ("cyber-city.css", "cyber-city.js", "cyber-city.svg"):
            self.assertFalse((ROOT / "docs" / "assets" / obsolete).exists(), f"{obsolete} should be deleted")
        self.assertNotIn("cyber-city.css", ADMIN_HTML)
        self.assertNotIn("cyber-city.js", ADMIN_HTML)
        self.assertIn('<body class="theme-light">', ADMIN_HTML)
        self.assertIn('./assets/classic-pro.css?v=3', ADMIN_HTML)
        self.assertIn('./assets/classic-pro.js?v=3', ADMIN_HTML)
        self.assertGreater(
            ADMIN_HTML.index('./assets/classic-pro.css?v=3'),
            ADMIN_HTML.index('./assets/desk.css?v=13'),
        )
        self.assertGreater(
            ADMIN_HTML.index('./assets/classic-pro.js?v=3'),
            ADMIN_HTML.index('./assets/v2-voice.js?v=2'),
        )

    def test_egypt_27_governorates_polygon_dataset_complete(self):
        govs = EGYPT_JSON.get("governorates", [])
        self.assertEqual(len(govs), 27)
        codes = {g["code"] for g in govs}
        self.assertEqual(len(codes), 27)
        for g in govs:
            self.assertTrue(g["d"].strip(), f"Empty path for {g['code']}")
            self.assertTrue(g["ar"].strip(), f"Empty Arabic name for {g['code']}")
            self.assertTrue(g["en"].strip(), f"Empty English name for {g['code']}")

    def test_storefront_checkout_has_optional_governorate_selector(self):
        self.assertIn('id="checkoutGovernorate"', INDEX_HTML)
        self.assertIn('<option value="CAI">', INDEX_HTML)
        self.assertIn('<option value="NVL">', INDEX_HTML)
        self.assertIn("checkoutGovernorate", INDEX_HTML)

    def test_compact_floating_nora_choropleth_and_order_filters(self):
        self.assertIn("width: min(400px", CLASSIC_CSS)
        self.assertIn("cp-nora-expanded", CLASSIC_CSS)
        self.assertIn("cp-nora-minimized", CLASSIC_CSS)
        self.assertIn("#cpNoraFab", CLASSIC_CSS)
        self.assertIn("cpNoraFab", CLASSIC_JS)
        self.assertIn("egypt-governorates.json", CLASSIC_JS)
        self.assertIn("cpGovDetailPanel", CLASSIC_JS)
        self.assertIn("cpUnknownCard", CLASSIC_JS)
        self.assertIn("ordGovFilter", CLASSIC_JS)
        self.assertIn("ordGovFilter", ADMIN_HTML)
        self.assertIn("ordSourceFilter", ADMIN_HTML)
        self.assertIn("/admin/api/noor-health", CLASSIC_JS)

    def test_brand_logo_svg_and_favicon_wired(self):
        self.assertIn("<svg", LOGO_SVG)
        self.assertIn("ssLeftS", LOGO_SVG)
        self.assertIn("ssRightS", LOGO_SVG)
        self.assertIn('rel="icon" type="image/svg+xml" href="./brand_logo.svg"', ADMIN_HTML)
        self.assertIn('./brand_logo.svg', ADMIN_HTML)

    def test_light_mode_only_responsive_and_reduced_motion(self):
        self.assertIn("color-scheme: light !important", CLASSIC_CSS)
        self.assertIn("enforceLightMode", CLASSIC_JS)
        self.assertIn("tabular-nums", CLASSIC_CSS)
        self.assertIn("@media (max-width: 1120px)", CLASSIC_CSS)
        self.assertIn("@media (max-width: 820px)", CLASSIC_CSS)
        self.assertIn("@media (max-width: 680px)", CLASSIC_CSS)
        self.assertIn("@media (max-width: 480px)", CLASSIC_CSS)
        self.assertIn("@media (prefers-reduced-motion: reduce)", CLASSIC_CSS)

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
