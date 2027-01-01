"""Offline checks of native Telegram welcome payload and safe fallbacks."""
import ast
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import requests

from smart_core.welcome_rich import build_welcome_message, send_native_welcome

PROFILE = dict(lang="ar", first_name="<Guest & friend>", username="@example", user_id="123456789",
               membership="موزع معتمد", balance="495.00 EGP", total_spent="25.00 EGP", count=1188)
MARKUP = Mock()
MARKUP.to_json.return_value = '{"inline_keyboard":[[{"text":"Shop","callback_data":"view_services"}]]}'


class WelcomeTests(unittest.TestCase):
    def response(self, ok=True, code=200, description=""):
        result = Mock(status_code=code)
        result.json.return_value = {"ok": ok, "error_code": code, "description": description}
        return result

    def call(self, post, **kw):
        return send_native_welcome("123:fixture-token", 123, PROFILE, MARKUP, post=post, **kw)

    def test_arabic_native_table_and_safe_literal_values(self):
        rich = build_welcome_message(photo_media="attach://welcome_banner", **PROFILE)
        self.assertTrue(rich["is_rtl"])
        self.assertTrue(rich["skip_entity_detection"])
        self.assertNotIn("html", rich)
        photo, heading, table, note, count = rich["blocks"]
        self.assertEqual(photo["photo"]["media"], "attach://welcome_banner")
        self.assertEqual(heading["text"], "أهلاً بك، <Guest & friend>")
        self.assertTrue(table["is_bordered"])
        self.assertEqual(len(table["cells"]), 5)
        self.assertEqual(table["cells"][0][1]["text"]["text"], "@example")
        self.assertEqual(table["cells"][1][1]["text"]["text"], "123456789")
        self.assertEqual(table["cells"][3][1]["text"]["text"], "495.00 EGP")
        self.assertIn("1,188", count["text"])

    def test_english_table(self):
        rich = build_welcome_message(**dict(PROFILE, lang="en", first_name="Alex", membership="Starter", count=None))
        self.assertFalse(rich["is_rtl"])
        self.assertEqual(rich["blocks"][0]["text"], "Welcome, Alex")
        self.assertEqual([r[0]["text"] for r in rich["blocks"][1]["cells"]],
                         ["Username", "User ID", "Membership", "Balance", "Total spent"])
        self.assertEqual(len(rich["blocks"]), 3)

    def test_multipart_native_single_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "welcome.jpg"
            image.write_bytes(b"fixture")
            def check(url, **kw):
                self.assertEqual(url, "https://api.telegram.org/bot123:fixture-token/sendRichMessage")
                self.assertFalse(kw["allow_redirects"])
                self.assertEqual(kw["files"]["welcome_banner"][1].read(), b"fixture")
                payload = kw["data"]
                self.assertEqual(json.loads(payload["reply_markup"]), json.loads(MARKUP.to_json()))
                self.assertEqual(payload["chat_id"], "123")
                self.assertEqual(payload["message_effect_id"], "effect")
                self.assertNotIn("allow_paid_broadcast", payload)
                self.assertEqual(json.loads(payload["rich_message"])["blocks"][0]["photo"]["media"],
                                 "attach://welcome_banner")
                return self.response()
            call = Mock(side_effect=check)
            self.assertTrue(self.call(call, banner_path=image, message_effect_id="effect"))
            call.assert_called_once()

    def test_edit_rich_message(self):
        call = Mock(return_value=self.response())
        self.assertTrue(self.call(call, edit_message_id=27, photo_source="file-id", message_effect_id="unused"))
        self.assertTrue(call.call_args.args[0].endswith("/editMessageText"))
        self.assertEqual(call.call_args.kwargs["data"]["message_id"], "27")
        self.assertNotIn("message_effect_id", call.call_args.kwargs["data"])

    def test_explicit_rejection_falls_back(self):
        for code in (400, 404):
            call = Mock(return_value=self.response(False, code, "not supported"))
            self.assertFalse(self.call(call))
            call.assert_called_once()

    def test_unchanged_edit_is_already_delivered(self):
        call = Mock(return_value=self.response(False, 400, "Bad Request: message is not modified"))
        self.assertTrue(self.call(call, edit_message_id=12))

    def test_timeout_does_not_resend(self):
        call = Mock(side_effect=requests.ReadTimeout())
        self.assertTrue(self.call(call))
        call.assert_called_once()

    def test_rate_limit_does_not_resend(self):
        call = Mock(return_value=self.response(False, 429))
        self.assertTrue(self.call(call))
        call.assert_called_once()

    def test_groups_and_invalid_token_do_not_send_native_profile(self):
        call = Mock()
        self.assertFalse(send_native_welcome("123:fixture-token", -100, PROFILE, MARKUP, post=call))
        self.assertFalse(send_native_welcome("bad token", 123, PROFILE, MARKUP, post=call))
        call.assert_not_called()

    def test_production_integration_and_wordmark(self):
        base = Path(__file__).resolve().parents[1]
        tree = ast.parse((base / "bot.py").read_text(encoding="utf-8"))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "send_welcome_card")
        calls = [n.func.id for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
        self.assertIn("send_native_welcome", calls)
        self.assertIn("welcome_inline_markup", calls)
        self.assertIn("get_user", calls)
        self.assertIn("_compute_user_total_spent_egp", calls)
        from PIL import Image
        with Image.open(base / "docs" / "assets" / "welcome-v2.jpg") as image:
            self.assertEqual(image.size, (1200, 424))
            self.assertEqual(image.format, "JPEG")


if __name__ == "__main__":
    unittest.main()
