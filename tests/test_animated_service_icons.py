"""Exercise actual service icon selection without starting or calling Telegram."""
import ast
import hashlib
import html
import re
from pathlib import Path
from threading import RLock
import unittest

from service_merchandising import service_brand_key


NAMES = {
    "_remember_service_animated", "_is_service_animated", "_index_service_animations",
    "_service_animation", "_service_icon", "_service_tag",
    "_resolve_service_brand_key", "categorize_service", "_build_service_button",
}
CONSTANTS = {"_SERVICE_ANIMATIONS", "_SERVICE_ANIMATED_IDS", "_SERVICE_ANIMATED_SYMBOLS",
             "_SERVICE_HINTS", "_SERVICE_GROUP_HINTS"}


def load_resolver():
    source = ast.parse(Path("bot.py").read_text(encoding="utf-8"))
    selected = [n for n in source.body
                if (isinstance(n, ast.FunctionDef) and n.name in NAMES)
                or (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name)
                    and t.id in CONSTANTS for t in n.targets))]
    scope = dict(re=re, hashlib=hashlib, DB_LOCK=RLock(), service_brand_key=service_brand_key,
                 PRICE_SETTINGS={}, _INVALID_CUSTOM_EMOJI_IDS=set(), safe_html=lambda v: html.escape(str(v)))
    mapping = {}
    scope["_resolve_custom_emoji_id"] = lambda k: mapping.get(k) if mapping.get(k) not in scope["_INVALID_CUSTOM_EMOJI_IDS"] else None
    scope["_atlas_logo"] = lambda _: None
    exec(compile(ast.Module(body=selected, type_ignores=[]), "bot.py", "exec"), scope)
    return scope, mapping


def sticker(eid, symbol, moving):
    return (0, moving, "verified_test_pack", 0, symbol, eid)


class AnimatedServiceIconsTests(unittest.TestCase):
    def setUp(self):
        self.scope, self.mapping = load_resolver()
        self.scope["_index_service_animations"]([
            sticker("111111111111", "🤖", True),
            sticker("222222222222", "💻", True),
            sticker("333333333333", "✨", True),
            sticker("444444444444", "✨", False),
            sticker("555555555555", "🛡", True),
        ])

    def icon(self, sid, name, category=""):
        return self.scope["_service_icon"](sid, name, {"id": sid, "name": name, "category": category})

    def test_verified_direct_and_brand_anim_preferred(self):
        self.mapping.update({"srv_26": "444444444444", "chatgpt": "111111111111"})
        self.scope["PRICE_SETTINGS"]["manual_custom_emoji_keys"] = ["srv_26", "chatgpt"]
        self.assertEqual(self.icon("26", "ChatGPT Plus"), "111111111111")
        self.mapping["srv_26"] = "222222222222"
        self.assertEqual(self.icon("26", "ChatGPT Plus"), "222222222222")

    def test_static_logo_replaced_for_display_without_mutating_settings(self):
        self.mapping["srv_26"] = "444444444444"
        self.assertEqual(self.icon("26", "ChatGPT Plus"), "111111111111")
        self.assertEqual(self.mapping["srv_26"], "444444444444")
        self.assertIn('>🤖</tg-emoji>', self.scope["_service_tag"]("111111111111"))

    def test_new_unknown_and_typed_services_get_animation(self):
        for sid, name, expected in (("new", "Unknown product", "333333333333"),
                                    ("dev", "Codex API", "222222222222"),
                                    ("vpn", "Proton VPN", "555555555555")):
            self.assertEqual(self.icon(sid, name), expected)

    def test_rejected_ids_never_selected_and_no_library_preserves_static(self):
        self.scope["_INVALID_CUSTOM_EMOJI_IDS"].add("111111111111")
        self.mapping["chatgpt"] = "111111111111"
        self.assertNotEqual(self.icon("26", "ChatGPT Plus"), "111111111111")
        self.assertEqual(self.scope["_service_tag"]("111111111111"), "")
        self.scope["_SERVICE_ANIMATIONS"] = {}
        self.scope["_SERVICE_ANIMATED_IDS"] = frozenset()
        self.mapping["srv_26"] = "444444444444"
        self.assertEqual(self.icon("26", "ChatGPT Plus"), "444444444444")

    def test_metadata_updates_without_network_or_static_mislabel(self):
        self.scope["_remember_service_animated"]([
            sticker("666666666666", "🎁", True),
            sticker("777777777777", "🎁", False),
        ])
        self.assertTrue(self.scope["_is_service_animated"]("666666666666"))
        self.assertFalse(self.scope["_is_service_animated"]("777777777777"))
        self.assertIn('>🎁</tg-emoji>', self.scope["_service_tag"]("666666666666"))

    def test_store_button_uses_verified_animation_for_all_availability_states(self):
        self.scope.update(
            _strip_service_emojis=lambda name: name,
            _service_btn_style=lambda service, brand_key=None: ("primary", service["availability"]),
            get_effective_price_for_user=lambda *args, **kwargs: 480,
            format_price=lambda value, curr: str(value),
            mk_inline_btn=lambda text, **kwargs: {"text": text, **kwargs},
        )
        for status in ("available", "out_of_stock", "unavailable"):
            service = {"id": "26", "name": "ChatGPT Plus", "stock": 1, "availability": status}
            button = self.scope["_build_service_button"](service)
            self.assertEqual(button["animation_id"], "111111111111")
            self.assertEqual(button["callback_data"], "unavailable_service" if status == "unavailable" else "srv_26")

    def test_deterministic_and_no_fake_ids(self):
        choices = {self.icon("26", "ChatGPT Plus") for _ in range(20)}
        self.assertEqual(choices, {"111111111111"})
        self.assertEqual(self.scope["_service_tag"]('bad"><script>'), "")


if __name__ == "__main__":
    unittest.main()
