"""Regression tests for visually reviewed brand and semantic selection."""
import ast
import html
import re
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock
import zipfile

from service_emoji_catalog import (
    ASSET_ZIP, LIBRARY_LOGOS, PACK_SPECS, SEMANTIC_ICONS,
    choose_icon, service_identity, visual_fallback, validate_pack, ensure_service_pack,
)

NAMES = {"_remember_service_animated", "_is_service_animated", "_index_service_animations",
         "_service_icon_identity", "_service_animation", "_category_icon", "_service_button_label",
         "_service_icon", "_service_tag", "_build_service_button"}
CONSTANTS = {"_SERVICE_ANIMATED_IDS", "_SERVICE_ANIMATED_SYMBOLS",
             "_REVIEWED_SERVICE_PACK_IDS", "_SERVICE_IDENTITY_CACHE"}


def resolver():
    source = ast.parse(Path("bot.py").read_text(encoding="utf-8"))
    selected = [n for n in source.body if
                (isinstance(n, ast.FunctionDef) and n.name in NAMES)
                or (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in CONSTANTS for t in n.targets))]
    scope = dict(re=re, DB_LOCK=RLock(), _INVALID_CUSTOM_EMOJI_IDS=set(),
                 _choose_reviewed_service_icon=choose_icon, _service_identity=service_identity,
                 _service_visual_fallback=visual_fallback, safe_html=lambda v: html.escape(str(v)),
                 # Legacy mapping must not be consulted for service icons.
                 _resolve_custom_emoji_id=Mock(return_value="123456789012"),
                 _atlas_logo=Mock(return_value="123456789012"))
    exec(compile(ast.Module(body=selected, type_ignores=[]), "bot.py", "exec"), scope)
    scope["_index_service_animations"]([(0, True, "reviewed", 0, "🌐", eid) for eid in
        set(LIBRARY_LOGOS.values()) | {v[0] for v in SEMANTIC_ICONS.values()} | {"123456789012"}])
    return scope


def generated_pack():
    return {k: str(1234567800000000 + i) for i,k in enumerate(PACK_SPECS)}


def sticker_set():
    return SimpleNamespace(stickers=[SimpleNamespace(custom_emoji_id=eid, is_video=True, emoji=PACK_SPECS[key][1])
                                    for key,eid in reversed(list(generated_pack().items()))])


class AnimatedServiceIconsTests(TestCase):
    def setUp(self):
        self.scope = resolver()
        self.generated = generated_pack()
        self.scope["_REVIEWED_SERVICE_PACK_IDS"] = self.generated
        self.scope["_remember_service_animated"]([(0, True, "pack", 0, PACK_SPECS[k][1], v)
                                                  for k,v in self.generated.items()])

    def icon(self, name, cat=""):
        return self.scope["_service_icon"]("1", name, {"id":"1","name":name,"category":cat})

    def test_screenshot_regression_brands(self):
        for name, expected in {
            "ChatGPT Plus": LIBRARY_LOGOS["chatgpt"], "Capcut 1 Month": LIBRARY_LOGOS["capcut"],
            "Telegram channels": LIBRARY_LOGOS["telegram"], "Outlook ready": LIBRARY_LOGOS["outlook"],
            "Zoom Pro": LIBRARY_LOGOS["zoom"], "Wispr Flow Pro": LIBRARY_LOGOS["wispr flow"],
            "VPN 1 month": SEMANTIC_ICONS["security"][0], "Autodesk Admin": self.generated["autodesk"],
            "Surfshark VPN": self.generated["surfshark vpn"], "Proton VPN": self.generated["proton vpn"],
            "Render Hosting": self.generated["render"], "Express VPN": self.generated["express vpn"],
            "NordVPN": self.generated["nord vpn"], "Canva Pro": self.generated["canva"],
            "Claude API": self.generated["claude api"], "E SIM": self.generated["e sim"],
        }.items():
            with self.subTest(name=name): self.assertEqual(self.icon(name), expected)
        self.scope["_resolve_custom_emoji_id"].assert_not_called()
        self.scope["_atlas_logo"].assert_not_called()

    def test_group_not_first_product(self):
        self.assertEqual(self.scope["_category_icon"]("vpn"), SEMANTIC_ICONS["security"][0])
        self.assertNotEqual(self.scope["_category_icon"]("vpn"), self.icon("Express VPN"))
        self.assertEqual(self.scope["_category_icon"]("digital"), SEMANTIC_ICONS["unknown"][0])

    def test_refine_product_without_changing_navigation(self):
        for name,key in [("Hostinger Unlimited","hostinger"),("Picsart Pro","picsart"),
                         ("Veo3 credits","veo"),("Microsoft Office","office"),
                         ("Windows 11 Pro","windows"),("شريحة Esim","e sim")]:
            self.assertEqual(service_identity({"name":name,"category":"digital"}),key)

    def test_fail_closed_and_ignore_misleading_fallback(self):
        self.scope["_REVIEWED_SERVICE_PACK_IDS"] = {}
        self.assertEqual(self.icon("Surfshark VPN"), SEMANTIC_ICONS["security"][0])
        self.scope["_INVALID_CUSTOM_EMOJI_IDS"].add(LIBRARY_LOGOS["telegram"])
        self.assertNotEqual(self.icon("Telegram"), LIBRARY_LOGOS["telegram"])
        self.scope["_SERVICE_ANIMATED_IDS"] = frozenset()
        self.assertIsNone(self.icon("Telegram"))
        self.assertEqual(self.scope["_service_button_label"]("VPN", "vpn", None),"🛡 VPN")
        self.assertEqual(self.scope["_service_tag"]('bad"><script>'),"")

    def test_consistency_on_category_product_and_sold_out(self):
        self.scope.update(_strip_service_emojis=lambda name:name,
            _service_btn_style=lambda s,brand_key=None:("primary",s["availability"]),
            get_effective_price_for_user=lambda *a,**k:480,
            format_price=lambda value,curr:str(value),
            mk_inline_btn=lambda text,**kw:{"text":text,**kw})
        for state in ("available","out_of_stock","unavailable"):
            item={"id":"26","name":"ChatGPT Plus","stock":1,"availability":state}
            btn=self.scope["_build_service_button"](item)
            self.assertEqual(btn["animation_id"],LIBRARY_LOGOS["chatgpt"])
            self.assertNotIn("brand_key",btn)
            self.assertEqual(btn["callback_data"],"unavailable_service" if state=="unavailable" else "srv_26")
        self.assertEqual(self.scope["_service_icon"]("26"), LIBRARY_LOGOS["chatgpt"])

    def test_pack_reordering_and_wrong_sticker_rejected(self):
        pack=sticker_set()
        self.assertEqual(validate_pack(pack),self.generated)
        pack.stickers[0].is_video=False
        with self.assertRaises(ValueError):validate_pack(pack)
        pack=sticker_set(); pack.stickers[0].emoji=pack.stickers[1].emoji
        with self.assertRaises(ValueError):validate_pack(pack)

    def test_existing_pack_read_only(self):
        bot=Mock()
        bot.get_me.return_value=SimpleNamespace(username="test_bot")
        bot.get_sticker_set.return_value=sticker_set()
        post=Mock()
        self.assertEqual(ensure_service_pack(bot,123,post),self.generated)
        post.assert_not_called()

    def test_new_pack_created_only_on_confirmed_absence(self):
        class Missing(Exception):
            error_code=400
            description="Bad Request: STICKERSET_INVALID"
        bot=Mock(token="test-token")
        bot.get_me.return_value=SimpleNamespace(username="test_bot")
        bot.get_sticker_set.side_effect=[Missing(),sticker_set()]
        post=Mock();post.return_value.json.return_value={"ok":True}
        self.assertEqual(ensure_service_pack(bot,123,post),self.generated)
        self.assertEqual(post.call_count,1)
        self.assertEqual(len(post.call_args.kwargs["files"]),len(PACK_SPECS))
        bot.get_sticker_set.side_effect=TimeoutError()
        post.reset_mock()
        with self.assertRaises(TimeoutError): ensure_service_pack(bot,123,post)
        post.assert_not_called()

    def test_all_video_assets_bounded(self):
        with zipfile.ZipFile(ASSET_ZIP) as z:
            self.assertEqual(set(z.namelist()),{k+".webm" for k in PACK_SPECS})
            for info in z.infolist():
                self.assertLessEqual(info.file_size,256*1024)
                self.assertEqual(z.read(info.filename)[:4],b"\x1a\x45\xdf\xa3")
