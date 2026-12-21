"""Tests for dynamic price-bearing product posters and cached Telegram health endpoint."""
import importlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SCRATCH = Path(r"C:\Users\Emad Coder\.gemini\antigravity\brain\e0a7b963-3117-465a-a0e7-c3331406f4a0\scratch")


class DynamicPricePostersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="ss_price_posters_")
        cls._old_disable_ai = os.environ.get("SSBOT_DISABLE_AI_IMAGES")
        cls._old_disable_copy = os.environ.get("SSBOT_DISABLE_DOCS_POSTER_COPY")
        os.environ["SSBOT_DISABLE_AI_IMAGES"] = "1"
        os.environ["SSBOT_DISABLE_DOCS_POSTER_COPY"] = "1"
        import bot as bot_mod
        cls.bot_mod = bot_mod
        cls._orig_posters_dir = bot_mod.POSTERS_DIR
        cls._orig_prices_file = bot_mod._POSTER_PRICES_FILE
        cls._orig_meta_file = bot_mod._POSTER_AI_META_FILE
        cls._orig_custom_prices = dict(bot_mod.CUSTOM_PRICES)
        cls._orig_offers = dict(bot_mod.ACTIVE_OFFERS)
        cls._orig_custom_svcs = dict(bot_mod.CUSTOM_SERVICES) if isinstance(bot_mod.CUSTOM_SERVICES, dict) else {}
        bot_mod.POSTERS_DIR = cls._tmp.name
        bot_mod._POSTER_PRICES_FILE = os.path.join(cls._tmp.name, ".poster_prices.json")
        bot_mod._POSTER_AI_META_FILE = os.path.join(cls._tmp.name, "ai_posters_meta.json")
        bot_mod._POSTER_MEM_CACHE.clear()

    @classmethod
    def tearDownClass(cls):
        b = cls.bot_mod
        b.POSTERS_DIR = cls._orig_posters_dir
        b._POSTER_PRICES_FILE = cls._orig_prices_file
        b._POSTER_AI_META_FILE = cls._orig_meta_file
        b.CUSTOM_PRICES.clear()
        b.CUSTOM_PRICES.update(cls._orig_custom_prices)
        b.ACTIVE_OFFERS.clear()
        b.ACTIVE_OFFERS.update(cls._orig_offers)
        if isinstance(b.CUSTOM_SERVICES, dict):
            b.CUSTOM_SERVICES.clear()
            b.CUSTOM_SERVICES.update(cls._orig_custom_svcs)
        b._POSTER_MEM_CACHE.clear()
        if cls._old_disable_ai is None:
            os.environ.pop("SSBOT_DISABLE_AI_IMAGES", None)
        else:
            os.environ["SSBOT_DISABLE_AI_IMAGES"] = cls._old_disable_ai
        if cls._old_disable_copy is None:
            os.environ.pop("SSBOT_DISABLE_DOCS_POSTER_COPY", None)
        else:
            os.environ["SSBOT_DISABLE_DOCS_POSTER_COPY"] = cls._old_disable_copy
        cls._tmp.cleanup()

    def test_price_change_updates_poster_bytes_and_preserves_base_artwork(self):
        b = self.bot_mod
        sid = "test_price_srv_1"
        svc = {"id": sid, "name": "ChatGPT Plus — شهر", "category": "الذكاء الاصطناعي", "price_egp": 250}
        b.CUSTOM_PRICES[sid] = 250
        b.ACTIVE_OFFERS.pop(sid, None)

        buf1 = b.generate_service_poster_bytes(svc, use_ai=False)
        raw1 = buf1.getvalue()
        im1 = Image.open(io.BytesIO(raw1))
        self.assertEqual(im1.size, (1200, 675))

        # Save clean sample for visual inspection
        if SCRATCH.exists():
            (SCRATCH / "sample_poster_250.jpg").write_bytes(raw1)

        # Now update price + mark as offer -> bytes MUST change cleanly
        b.CUSTOM_PRICES[sid] = 399
        b.ACTIVE_OFFERS[sid] = {"discount_percent": 20}
        svc2 = dict(svc, price_egp=399, old_price_egp=499, is_offer=True)
        buf2 = b.generate_service_poster_bytes(svc2, use_ai=False)
        raw2 = buf2.getvalue()
        im2 = Image.open(io.BytesIO(raw2))
        self.assertEqual(im2.size, (1200, 675))
        self.assertNotEqual(raw1, raw2, "Poster bytes must change when service price changes!")

        if SCRATCH.exists():
            (SCRATCH / "sample_poster_399_offer.jpg").write_bytes(raw2)

        # Verify custom base artwork is preserved without double-stamping
        base_img = Image.new("RGBA", (1200, 675), (30, 41, 59, 255))
        b._save_poster_base_and_stamped("test_base_srv", base_img, {"id": "test_base_srv", "name": "Canva Pro", "price_egp": 120}, price_override=120)
        self.assertTrue(os.path.exists(b._poster_base_path("test_base_srv")))
        base_before = Path(b._poster_base_path("test_base_srv")).read_bytes()
        stamped_a = b.generate_service_poster_bytes({"id": "test_base_srv", "name": "Canva Pro", "price_egp": 150}, use_ai=False, price_override=150).getvalue()
        stamped_b = b.generate_service_poster_bytes({"id": "test_base_srv", "name": "Canva Pro", "price_egp": 220}, use_ai=False, price_override=220).getvalue()
        self.assertNotEqual(stamped_a, stamped_b)
        self.assertEqual(base_before, Path(b._poster_base_path("test_base_srv")).read_bytes())

    def test_poster_endpoint_updates_live_and_noor_health_cached(self):
        b = self.bot_mod
        sid = "test_ep_srv"
        b.CUSTOM_SERVICES[sid] = {"id": sid, "product_id": sid, "name": "Adobe Creative Cloud", "category": "تصميم", "price_egp": 300, "is_active": True}
        b.CUSTOM_PRICES[sid] = 300
        b.ACTIVE_OFFERS.pop(sid, None)
        b._POSTER_MEM_CACHE.clear()

        client = b.app.test_client()
        r1 = client.get(f"/api/poster/{sid}.jpg")
        self.assertEqual(r1.status_code, 200)
        self.assertIn("max-age=60", r1.headers.get("Cache-Control", ""))
        b1 = r1.data

        # Change price and fetch again — must auto-update bytes & fingerprint
        b.CUSTOM_PRICES[sid] = 450
        r2 = client.get(f"/api/poster/{sid}.jpg")
        self.assertEqual(r2.status_code, 200)
        b2 = r2.data
        self.assertNotEqual(b1, b2)
        self.assertTrue(b._load_poster_prices_map().get(sid, "").startswith("450.00|"))

        # Test noor-health auth & caching (use real no-arg signature matching TeleBot.get_me)
        unauth = client.get("/admin/api/noor-health")
        self.assertEqual(unauth.status_code, 403)
        b._TG_HEALTH_CACHE["ok"] = False
        b._TG_HEALTH_CACHE["ts"] = 0.0
        fake_me = type("BotInfo", (), {"id": 123456, "username": "SmartServicesTestBot"})()
        with patch.object(b, "_is_admin_web_authorized", return_value=True), \
             patch.object(b.bot, "get_me", return_value=fake_me) as mock_me:
            h1 = client.get("/admin/api/noor-health")
            h2 = client.get("/admin/api/noor-health")
            self.assertEqual(h1.status_code, 200)
            j1 = h1.get_json()
            self.assertTrue(j1["telegram"])
            self.assertEqual(j1["bot_username"], "SmartServicesTestBot")
            self.assertTrue(h2.get_json()["telegram"])
            mock_me.assert_called_once_with()

    def test_offer_preview_query_params_render_without_mutating_stored_price(self):
        b = self.bot_mod
        sid = "test_preview_offer_srv"
        b.CUSTOM_SERVICES[sid] = {"id": sid, "product_id": sid, "name": "Surfshark VPN — شهرين", "category": "VPN", "price_egp": 250, "is_active": True}
        b.CUSTOM_PRICES[sid] = 250
        b.ACTIVE_OFFERS.pop(sid, None)
        b._POSTER_MEM_CACHE.clear()

        client = b.app.test_client()
        r_base = client.get(f"/api/poster/{sid}.jpg")
        r_prev = client.get(f"/api/poster/{sid}.jpg?p=325.24&o=450&offer=1")
        r_prev2 = client.get(f"/api/poster/{sid}.jpg?p=199&o=300&offer=1")
        self.assertEqual(r_base.status_code, 200)
        self.assertEqual(r_prev.status_code, 200)
        self.assertEqual(r_prev2.status_code, 200)
        self.assertIn("no-store", r_prev.headers.get("Cache-Control", ""))
        self.assertNotEqual(r_base.data, r_prev.data)
        self.assertNotEqual(r_prev.data, r_prev2.data)
        # Stored DB price MUST remain untouched during preview!
        self.assertEqual(b.CUSTOM_PRICES[sid], 250)
        if SCRATCH.exists():
            (SCRATCH / "sample_surfshark_325.jpg").write_bytes(r_prev.data)


if __name__ == "__main__":
    unittest.main()
