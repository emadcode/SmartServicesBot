import unittest
from pathlib import Path


class GatewayStudioSecurityTest(unittest.TestCase):
    def setUp(self):
        self.bot_src = Path("bot.py").read_text(encoding="utf-8")
        self.admin_html = Path("docs/admin.html").read_text(encoding="utf-8")

    def test_all_gateway_studio_routes_enforce_admin_auth(self):
        routes = [
            "/admin/api/gateway-studio",
            "/admin/api/gateway-studio/sources",
            "/admin/api/gateway-studio/sources/delete",
            "/admin/api/gateway-studio/sources/history",
            "/admin/api/gateway-studio/sources/rollback",
            "/admin/api/gateway-studio/parser-test",
            "/admin/api/gateway-studio/kill-switch",
        ]
        for r in routes:
            idx = self.bot_src.find(f"@app.route('{r}'")
            self.assertGreater(idx, 0, f"Missing route {r}")
            snippet = self.bot_src[idx : idx + 360]
            self.assertIn("_is_admin_web_authorized()", snippet, f"Route {r} missing admin auth check")
            self.assertIn("403", snippet, f"Route {r} missing 403 fail-closed return")

    def test_admin_html_contains_studio_and_safe_escaping(self):
        self.assertIn('id="pgStudioBox"', self.admin_html)
        self.assertIn("loadGatewayStudio", self.admin_html)
        self.assertIn("pgStudioTestParser", self.admin_html)
        self.assertIn("pgStudioToggleKill", self.admin_html)
        self.assertIn("monitoring_only", self.admin_html)
        self.assertNotIn("REAL_PAYMENT_GATEWAY_API_KEY", self.admin_html)


if __name__ == "__main__":
    unittest.main()
