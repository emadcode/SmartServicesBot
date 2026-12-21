import io
import os
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

_TEST_TMP_DIR = tempfile.TemporaryDirectory(prefix="ssbot_emoji_vision_")
os.environ.setdefault("DATA_DIR", _TEST_TMP_DIR.name)
os.environ.setdefault("BOT_TOKEN", "12345678:TEST_TOKEN_DO_NOT_USE")
os.environ.setdefault("ADMIN_ID", "1941469722")
os.environ.setdefault("PAYMENT_NUMBER", "01028835231")
os.environ["START_BOT"] = "0"
os.environ["SSBOT_DISABLE_AI_IMAGES"] = "1"
os.environ["SSBOT_DISABLE_DOCS_POSTER_COPY"] = "1"

import bot  # noqa: E402


class _FakeResp:
    def __init__(self, status_code, payload=None, text=""):
        self.status_code = status_code
        self.ok = 200 <= status_code < 300
        self._payload = payload or {}
        self.text = text

    def json(self):
        return self._payload


def _make_png_bytes():
    buf = io.BytesIO()
    Image.new("RGBA", (32, 32), (80, 120, 240, 255)).save(buf, format="PNG")
    return buf.getvalue()


class EmojiVisionTests(unittest.TestCase):
    def test_start_upload_survives_restart_and_reset(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(bot, "WELCOME_UPLOAD_FILE", os.path.join(folder, "upload.json")), patch.object(bot, "CUSTOM_WELCOME_BANNER_PATH", os.path.join(folder, "banner.jpg")):
            raw = _make_png_bytes()
            bot._store_welcome_upload(raw)
            os.remove(bot.CUSTOM_WELCOME_BANNER_PATH)
            bot._restore_welcome_upload()
            with open(bot.CUSTOM_WELCOME_BANNER_PATH, "rb") as photo:
                self.assertEqual(photo.read(), raw)
            bot._store_welcome_upload(None)
            bot._restore_welcome_upload()
            self.assertFalse(os.path.isfile(bot.CUSTOM_WELCOME_BANNER_PATH))

    def test_start_uploads_original_png(self):
        import hashlib
        sent = []
        def capture(chat_id, photo, **kwargs):
            sent.append(hashlib.sha256(photo.read()).hexdigest())
        with patch.dict(bot.STICKERS, {}, clear=True), patch.object(bot.bot, "send_photo", side_effect=capture), patch.dict(bot.PRICE_SETTINGS, {"bot_theme":"smart_grid"}):
            bot.send_welcome_card(1, 0)
            bot.STICKERS["welcome_banner_url"] = bot.START_PHOTO_URL + "?v=dfc1089b"
            with patch.object(bot, "CUSTOM_WELCOME_BANNER_PATH", bot.WELCOME_BANNER_PATH):
                bot.send_welcome_card(1, 0)
        self.assertEqual(sent, ["68e5b369123452881935c8c14af91f9d1fc5ba9826bf01214dbc13c63e2c9a02"] * 2)

    def test_storefront_layout_and_customer_count(self):
        catalog = [{"id":str(i),"name":f"Product {i}","category":f"Brand {i}","stock":8,"_availability":"available"} for i in range(26)]
        with patch.dict(bot.PRICE_SETTINGS, {"bot_theme":"smart_grid"}, clear=True), \
             patch.object(bot, "get_available_services", return_value=catalog), \
             patch.object(bot, "get_user_lang_curr",return_value=("ar","EGP")), \
             patch.object(bot, "get_effective_price_for_user",return_value=150), \
             patch.object(bot, "load_db",return_value={"1":{},"2":{},"-123":{},"metadata":{}}), \
             patch.object(bot, "_store_sales",return_value={"7":12}), \
             patch.object(bot.bot,"send_message") as send:
            bot.show_services_categories(1)
            self.assertIn("2 عميل",send.call_args.args[1])
            rows=send.call_args.kwargs["reply_markup"].keyboard
            self.assertEqual([len(r) for r in rows[:7]],[3]*7)
            self.assertEqual(rows[7][0].callback_data,"srv_7")
            self.assertIn("150",rows[7][0].text)
            self.assertEqual(rows[7][0].style,"success")
            self.assertEqual(rows[0][0].style,"primary")
            self.assertEqual(rows[-2][1].text,"1/2")
            bot.PRICE_SETTINGS.update(menu_columns=1,featured_count=0,show_customer_count=False)
            bot.show_services_categories(1,page=1)
            self.assertNotIn("عميل",send.call_args.args[1])
            self.assertEqual(len(send.call_args.kwargs["reply_markup"].keyboard),7)
            self.assertEqual(Image.open(bot._store_banner("SMART SERVICE",1078)).size,(1200,424))


    def test_service_icon_propagation_and_manual_priority(self):
        product = {"id":"AB12", "name":"Canva Pro"}
        direct, brand, atlas = "555555555501", "555555555502", "555555555503"
        with patch.dict(bot.CUSTOM_EMOJIS, {"srv_ab12":direct, "canva":brand}, clear=True), \
             patch.dict(bot.PRICE_SETTINGS, {"manual_custom_emoji_keys":["srv_ab12","canva"]}), \
             patch.object(bot, "_ATLAS_LOGOS", {}), patch.object(bot,"save_json_file"), \
             patch.object(bot,"get_available_services",return_value=[product]):
            bot._apply_brand_matches_to_services({"canva":atlas})
            self.assertEqual(bot._service_icon("AB12",service=product),direct)
            self.assertEqual(bot._service_icon("other","Canva Pro"),brand)
            card = {"sid":"AB12","service_name":"Canva Pro","service_icon":atlas,
                    "caption":bot._service_tag(atlas)+" Canva Pro"}
            self.assertEqual(bot._promo_caption(card),bot._service_tag(direct)+" Canva Pro")
            self.assertIn(direct,bot._build_channel_safe_markup("شراء","https://t.me/test",sid="AB12").to_json())
            del bot.CUSTOM_EMOJIS["srv_ab12"]
            self.assertEqual(bot._service_icon("AB12","Canva Pro"),brand)
            self.assertNotIn(direct,bot._promo_caption(card))

    def test_prunes_404_models_and_parses_multipart_thinking_response(self):
        png_bytes = _make_png_bytes()
        stickers = [
            types.SimpleNamespace(
                custom_emoji_id=str(500000000000 + i),
                is_animated=(i == 0),
                is_video=False,
                file_id=f"file_{i}",
                thumbnail=types.SimpleNamespace(file_id=f"thumb_{i}"),
            )
            for i in range(40)  # 2 batches of 36 tiles
        ]
        fake_bot = types.SimpleNamespace(
            get_sticker_set=lambda _name: types.SimpleNamespace(stickers=stickers)
        )
        calls = []

        def fake_post(url, json=None, timeout=None):
            calls.append((url, json))
            if "gemini-2.5-flash:" in url:
                return _FakeResp(404, text='{"error":{"message":"no longer available to new users"}}')
            if "gemini-flash-latest:" in url:
                # Batch 1 returns chatgpt -> 0, Batch 2 returns canva -> 1
                batch_no = sum(1 for u, _ in calls if "gemini-flash-latest:" in u)
                text_json = '{"chatgpt": 0}' if batch_no == 1 else '{"canva": 37}'
                return _FakeResp(
                    200,
                    payload={
                        "candidates": [{
                            "content": {
                                "parts": [
                                    {"thought": True, "text": "thinking about logos..."},
                                    {"text": text_json},
                                ]
                            }
                        }]
                    },
                )
            return _FakeResp(500, text="unexpected model")

        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=False), \
             patch.dict(bot.CUSTOM_EMOJIS, {}, clear=True), \
             patch.object(bot, "load_json_file", return_value={}), \
             patch.object(bot, "save_json_file", return_value=True), \
             patch.object(bot, "_get_sticker_thumb_bytes", return_value=png_bytes), \
             patch.object(bot, "_get_live_gemini_models", return_value=["gemini-2.5-flash", "gemini-flash-latest"]), \
             patch.object(bot, "get_available_services", return_value=[]), \
             patch.object(bot.time, "sleep", return_value=None), \
             patch.object(bot.requests, "post", side_effect=fake_post):
            res = bot._analyze_pack_visually_with_ai(fake_bot, "hubxemoji", force=True, apply=True)

            self.assertTrue(res["ok"])
            self.assertEqual(res["matched_count"], 2)
            self.assertEqual(res["matched"]["chatgpt"], "500000000000")
            self.assertEqual(res["matched"]["canva"], "500000000037")
            self.assertEqual(bot.CUSTOM_EMOJIS["chatgpt"], "500000000000")
            self.assertEqual(bot.CUSTOM_EMOJIS["canva"], "500000000037")

        # gemini-2.5-flash must only be tried once (pruned after HTTP 404 on batch 1)
        m25_calls = [u for u, _ in calls if "gemini-2.5-flash:" in u]
        mflash_calls = [u for u, _ in calls if "gemini-flash-latest:" in u]
        self.assertEqual(len(m25_calls), 1)
        self.assertEqual(len(mflash_calls), 2)

        # Ensure generationConfig includes thinkingBudget: 0 and responseMimeType
        gen_cfg = calls[0][1]["generationConfig"]
        self.assertEqual(gen_cfg.get("responseMimeType"), "application/json")
        self.assertEqual(gen_cfg.get("thinkingConfig"), {"thinkingBudget": 0})
        self.assertEqual(gen_cfg.get("maxOutputTokens"), 1500)

    def test_apply_brand_matches_to_services_maps_srv_ids(self):
        services = [
            {"id": "101", "name": "ChatGPT Plus 1 Month", "category": "ChatGPT"},
            {"id": "102", "name": "OpenAI Codex API Credits", "category": "ChatGPT"},
            {"id": "103", "name": "Canva Pro Yearly", "category": "Canva"},
            {"id": "104", "name": "Unrelated Mystery Item", "category": "Other"},
        ]
        matches = {
            "chatgpt": "511111111111",
            "chatgpt api": "522222222222",
            "canva": "533333333333",
            "menu_website": "599999999999",
        }
        eligible = {"511111111111", "522222222222", "533333333333", "599999999999"}
        orig_atlas = dict(bot._ATLAS_LOGOS)
        try:
            with patch.dict(bot.CUSTOM_EMOJIS, {}, clear=True), \
                 patch.object(bot, "save_json_file", return_value=True), \
                 patch.object(bot, "get_available_services", return_value=services):
                updates = bot._apply_brand_matches_to_services(matches, eligible_ids=eligible)
                self.assertEqual(updates, {
                    "srv_101": "511111111111",
                    "srv_102": "522222222222",
                    "srv_103": "533333333333",
                })
                self.assertEqual(bot.CUSTOM_EMOJIS["srv_101"], "511111111111")
                self.assertEqual(bot.CUSTOM_EMOJIS["srv_102"], "522222222222")
                self.assertEqual(bot.CUSTOM_EMOJIS["srv_103"], "533333333333")
                self.assertNotIn("menu_website", bot._ATLAS_LOGOS)
        finally:
            bot._ATLAS_LOGOS = orig_atlas

    def test_vision_map_endpoint_returns_instant_cached_result(self):
        client = bot.app.test_client()
        headers = {"X-Admin-Key": bot.ADMIN_WEB_TOKEN}
        services = [{"id": "201", "name": "ChatGPT Plus", "category": "ChatGPT"}]
        cached_matches = {"chatgpt": "544444444444"}
        orig_atlas = dict(bot._ATLAS_LOGOS)
        try:
            with patch.dict(bot.CUSTOM_EMOJIS, {}, clear=True), \
                 patch.object(bot, "load_json_file", return_value={"hubxemoji": cached_matches}), \
                 patch.object(bot, "save_json_file", return_value=True), \
                 patch.object(bot, "get_available_services", return_value=services), \
                 patch.object(bot, "_request_live_bot_data_sync", return_value=None):
                resp = client.post(
                    "/admin/api/custom-emojis/vision-map",
                    json={"pack": "hubxemoji"},
                    headers=headers,
                )
                data = resp.get_json()
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(data["status"], "ok")
                self.assertTrue(data["cached"])
                self.assertEqual(data["matched_count"], 1)
                self.assertEqual(data["services_matched"], 1)
                self.assertEqual(data["custom_emojis"]["chatgpt"], "544444444444")
                self.assertEqual(data["custom_emojis"]["srv_201"], "544444444444")
        finally:
            bot._ATLAS_LOGOS = orig_atlas

    def test_vision_map_endpoint_runs_async_and_reports_status(self):
        import time
        client = bot.app.test_client()
        headers = {"X-Admin-Key": bot.ADMIN_WEB_TOKEN}
        services = [{"id": "301", "name": "Canva Pro", "category": "Canva"}]
        orig_atlas = dict(bot._ATLAS_LOGOS)
        orig_job = dict(bot._VISION_MAP_JOB)

        def fake_analyze(_bot, pack_name, force=False, apply=True):
            return {"ok": True, "pack": pack_name, "matched": {"canva": "555555555555"}}

        try:
            with bot._VISION_MAP_JOB_LOCK:
                bot._VISION_MAP_JOB.update({
                    "running": False, "done": False, "ok": False, "pack": "",
                    "matched_count": 0, "services_matched": 0, "matched": {},
                    "error": "", "started_at": 0.0, "finished_at": 0.0,
                })
            with patch.dict(bot.CUSTOM_EMOJIS, {"canva": "555555555555"}, clear=True), \
                 patch.object(bot, "load_json_file", return_value={}), \
                 patch.object(bot, "save_json_file", return_value=True), \
                 patch.object(bot, "get_available_services", return_value=services), \
                 patch.object(bot, "_request_live_bot_data_sync", return_value=None), \
                 patch.object(bot, "_analyze_pack_visually_with_ai", side_effect=fake_analyze):
                resp = client.post(
                    "/admin/api/custom-emojis/vision-map",
                    json={"pack": "newpack_test"},
                    headers=headers,
                )
                self.assertEqual(resp.status_code, 200)
                start_data = resp.get_json()
                self.assertEqual(start_data["status"], "running")

                final_data = None
                for _ in range(30):
                    sresp = client.get("/admin/api/custom-emojis/vision-map/status", headers=headers)
                    self.assertEqual(sresp.status_code, 200)
                    final_data = sresp.get_json()
                    if final_data["status"] != "running":
                        break
                    time.sleep(0.05)

                self.assertIsNotNone(final_data)
                self.assertEqual(final_data["status"], "ok")
                self.assertEqual(final_data["matched_count"], 1)
                self.assertEqual(final_data["services_matched"], 1)
                self.assertEqual(final_data["custom_emojis"]["srv_301"], "555555555555")
        finally:
            bot._ATLAS_LOGOS = orig_atlas
            with bot._VISION_MAP_JOB_LOCK:
                bot._VISION_MAP_JOB.clear()
                bot._VISION_MAP_JOB.update(orig_job)

    def test_manual_menu_emoji_edits_persist_and_protect_from_autoload(self):
        client = bot.app.test_client()
        headers = {"X-Admin-Key": bot.ADMIN_WEB_TOKEN}
        orig_ps = dict(bot.PRICE_SETTINGS)
        try:
            with patch.dict(bot.CUSTOM_EMOJIS, {"fire": "588888888888"}, clear=True), \
                 patch.dict(bot.PRICE_SETTINGS, {"manual_custom_emoji_keys": []}, clear=False), \
                 patch.object(bot, "save_json_file", return_value=True), \
                 patch.object(bot, "_request_live_bot_data_sync", return_value=None):
                for key, eid in (
                    ("menu_reseller", "566666666661"),
                    ("menu_referrals", "566666666662"),
                    ("menu_orders", "566666666663"),
                ):
                    r = client.post(
                        "/admin/api/custom-emojis/set-service",
                        json={"key": key, "custom_emoji_id": eid},
                        headers=headers,
                    )
                    self.assertEqual(r.status_code, 200)
                    self.assertEqual(bot.CUSTOM_EMOJIS[key], eid)
                    self.assertEqual(bot._resolve_custom_emoji_id(key), eid)
                    self.assertIn(key, bot.PRICE_SETTINGS["manual_custom_emoji_keys"])

                # Clearing menu_services must return None (NO fallback to 'fire'!)
                rm_srv = client.post(
                    "/admin/api/custom-emojis/set-service",
                    json={"key": "menu_services", "custom_emoji_id": ""},
                    headers=headers,
                )
                self.assertEqual(rm_srv.status_code, 200)
                self.assertIsNone(bot._resolve_custom_emoji_id("menu_services"))

                # Remove menu_orders manually -> must stay cleared & protected
                rm = client.post(
                    "/admin/api/custom-emojis/set-service",
                    json={"key": "menu_orders", "custom_emoji_id": ""},
                    headers=headers,
                )
                self.assertEqual(rm.status_code, 200)
                self.assertNotIn("menu_orders", bot.CUSTOM_EMOJIS)
                self.assertIn("menu_orders", bot.PRICE_SETTINGS["manual_custom_emoji_keys"])

                # Startup autoload must NOT assign pack stickers to ANY menu_* slot
                fake_stickers = [
                    types.SimpleNamespace(custom_emoji_id="577777777771", emoji="🎁", is_animated=True, is_video=False),
                    types.SimpleNamespace(custom_emoji_id="577777777772", emoji="📦", is_animated=True, is_video=False),
                    types.SimpleNamespace(custom_emoji_id="577777777773", emoji="👤", is_animated=True, is_video=False),
                ]
                fake_bot = types.SimpleNamespace(
                    get_sticker_set=lambda _name: types.SimpleNamespace(title="TestPack", stickers=fake_stickers)
                )
                loaded = bot._autoload_premium_emoji_pack(fake_bot, ["test_pack"])
                self.assertEqual(loaded, 3)
                # Manual keys preserved
                self.assertEqual(bot.CUSTOM_EMOJIS["menu_referrals"], "566666666662")
                self.assertEqual(bot.CUSTOM_EMOJIS["menu_reseller"], "566666666661")
                # Cleared & untouched menu keys stay official Telegram (no custom emoji id)
                self.assertNotIn("menu_orders", bot.CUSTOM_EMOJIS)
                self.assertNotIn("menu_account", bot.CUSTOM_EMOJIS)
                self.assertIsNone(bot._resolve_custom_emoji_id("menu_account"))
                self.assertIsNone(bot._resolve_custom_emoji_id("menu_services"))
        finally:
            bot.PRICE_SETTINGS.clear()
            bot.PRICE_SETTINGS.update(orig_ps)

    def test_reset_menu_emojis_endpoint_clears_all_ui_keys_to_official_telegram(self):
        client = bot.app.test_client()
        unauth = client.post("/admin/api/custom-emojis/reset-menu", json={})
        self.assertEqual(unauth.status_code, 403)

        orig_ps = dict(bot.PRICE_SETTINGS)
        try:
            seed_emojis = {
                "menu_services": "511111111111",
                "menu_website": "511111111112",
                "menu_account": "511111111113",
                "menu_reseller": "511111111114",
                "chatgpt": "522222222221",
                "srv_101": "522222222222",
            }
            with patch.dict(bot.CUSTOM_EMOJIS, seed_emojis, clear=True), \
                 patch.dict(bot.PRICE_SETTINGS, {"manual_custom_emoji_keys": ["menu_services", "chatgpt"]}, clear=False), \
                 patch.object(bot, "save_json_file", return_value=True), \
                 patch.object(bot, "_request_live_bot_data_sync", return_value=None):
                resp = client.post(
                    "/admin/api/custom-emojis/reset-menu",
                    json={},
                    headers={"X-Admin-Key": bot.ADMIN_WEB_TOKEN},
                )
                self.assertEqual(resp.status_code, 200)
                data = resp.get_json()
                self.assertEqual(data["status"], "ok")
                self.assertEqual(data["cleared"], 4)
                for mk in ("menu_services", "menu_website", "menu_account", "menu_reseller"):
                    self.assertNotIn(mk, bot.CUSTOM_EMOJIS)
                    self.assertNotIn(mk, bot.PRICE_SETTINGS["manual_custom_emoji_keys"])
                # Brand/service mappings preserved
                self.assertEqual(bot.CUSTOM_EMOJIS["chatgpt"], "522222222221")
                self.assertEqual(bot.CUSTOM_EMOJIS["srv_101"], "522222222222")
                self.assertIn("chatgpt", bot.PRICE_SETTINGS["manual_custom_emoji_keys"])
        finally:
            bot.PRICE_SETTINGS.clear()
            bot.PRICE_SETTINGS.update(orig_ps)

    def test_preview_reply_menu_endpoint_auth_and_send(self):
        client = bot.app.test_client()
        unauth = client.post("/admin/api/custom-emojis/preview-menu", json={"lang": "ar"})
        self.assertEqual(unauth.status_code, 403)

        sent_calls = []

        def fake_send_message(chat_id, text, reply_markup=None, parse_mode=None):
            sent_calls.append((chat_id, text, reply_markup, parse_mode))
            return types.SimpleNamespace(message_id=99)

        with patch.object(bot, "ADMIN_ID", "1941469722"), \
             patch.object(bot.bot, "send_message", side_effect=fake_send_message):
            resp = client.post(
                "/admin/api/custom-emojis/preview-menu",
                json={"lang": "ar"},
                headers={"X-Admin-Key": bot.ADMIN_WEB_TOKEN},
            )
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.get_json()["status"], "ok")
            self.assertEqual(len(sent_calls), 2)
            self.assertEqual(sent_calls[0][0], 1941469722)
            self.assertEqual(sent_calls[1][0], 1941469722)
            self.assertIsNotNone(sent_calls[0][2])
            self.assertIsNotNone(sent_calls[1][2])


if __name__ == "__main__":
    unittest.main()
