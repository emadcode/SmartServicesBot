import ast
import datetime
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import requests
from smart_core.profile_rich import (build_profile_message, member_since, private_profile_message,
    referral_link, referral_share_url, send_native_profile)

ROOT=Path(__file__).resolve().parents[1]
SOURCE=(ROOT/"bot.py").read_text()
TREE=ast.parse(SOURCE)
FUNCS={n.name:n for n in TREE.body if isinstance(n,ast.FunctionDef)}

class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.values=dict(username="@example",user_id="123",membership_level="🌱 Starter",
            balance="25 EGP",total_spent="12 EGP",total_orders="3",accepted_referrals="2",
            referral_earnings="7 EGP",registered_at="2026-12-01",
            referral_link="https://t.me/TheSmartServices_bot?start=ref_123")
        self.markup=SimpleNamespace(to_json=lambda:"{\"inline_keyboard\":[]}")
    def test_native_profile_table(self):
        for lang in ("ar","en"):
            rich=build_profile_message(lang=lang,values=self.values,photo_media="attach://profile_banner")
            self.assertEqual(rich["is_rtl"],lang=="ar")
            self.assertTrue(rich["skip_entity_detection"])
            photo,heading,table,footer=rich["blocks"]
            self.assertEqual(photo["photo"]["media"],"attach://profile_banner")
            self.assertTrue(table["is_bordered"])
            self.assertTrue(table["is_compact"])
            self.assertEqual(len(table["cells"]),9)
            entries=[r[1]["text"] for r in table["cells"]]
            self.assertEqual(entries[6]["text"],"7 EGP")
            self.assertEqual(entries[8]["url"],self.values["referral_link"])
            self.assertEqual(entries[8]["type"],"url")
            self.assertLess(len(entries[8]["text"]),18)
            self.assertEqual(footer["type"],"footer")
            self.assertEqual(entries[2],"🌱 Starter")
            self.assertEqual(footer["text"]["type"],"italic")
    def test_compact_link_matches_owner_and_zero_is_preserved(self):
        for suspect in ("https://example.com/ref_123","https://t.me/TheSmartServices_bot?start=ref_999",""):
            rich=build_profile_message(lang="ar",values={**self.values,"referral_link":suspect,"accepted_referrals":0})
            table=rich["blocks"][1]
            self.assertEqual(table["cells"][8][1]["text"],"—")
            self.assertEqual(table["cells"][5][1]["text"]["text"],"0")
        for lang in ("ar","en"):
            rich=build_profile_message(lang=lang,values=self.values)
            table=rich["blocks"][1]
            self.assertTrue(all(len(row[0]["text"])<=12 for row in table["cells"]))
            self.assertEqual(table["cells"][0][1]["text"]["text"],self.values["username"])
    def test_no_data_in_banner_or_other_account(self):
        a=build_profile_message(lang="ar",values={**self.values,"username":"<b>literal</b>"})
        self.assertEqual(a["blocks"][1]["cells"][0][1]["text"]["text"],"<b>literal</b>")
        self.assertNotIn("photo",[b["type"] for b in a["blocks"]])
        good=SimpleNamespace(chat=SimpleNamespace(id=123,type="private"),from_user=SimpleNamespace(id=123))
        self.assertTrue(private_profile_message(good))
        for cid,typ,actor in [(999,"private",123),(-99,"group",123),(123,"supergroup",123),(-123,"private",-123)]:
            self.assertFalse(private_profile_message(SimpleNamespace(chat=SimpleNamespace(id=cid,type=typ),from_user=SimpleNamespace(id=actor))))
    def test_referral_and_join_date(self):
        self.assertEqual(member_since({"joined_at":"2026-12-01 09:00"}),"2026-12-01")
        self.assertEqual(member_since({"created_at":"2026-11-20"}),"2026-11-20")
        self.assertEqual(member_since({"joined_ts":1234},lambda x:"2026-11-20 01:00"),"2026-11-20")
        self.assertEqual(member_since({}),"")
        self.assertEqual(member_since({"joined_at":"2026-02-30"}),"")
        link=referral_link("TheSmartServices_bot",123)
        self.assertTrue(link.endswith("?start=ref_123"))
        self.assertEqual(referral_link("evil.invalid",-123),"")
        self.assertTrue(referral_share_url(link,"ar").startswith("https://t.me/share/url?"))
        self.assertIn("%3Fstart%3Dref_123",referral_share_url(link,"ar"))
    def test_send_photo_and_no_duplicate_on_timeout(self):
        with tempfile.NamedTemporaryFile() as f:
            f.write(b"sample");f.flush()
            post=Mock(return_value=SimpleNamespace(status_code=200,json=lambda:{"ok":True}))
            self.assertTrue(send_native_profile("123:abc",123,values=self.values,lang="ar",markup=self.markup,banner_path=f.name,post=post))
            self.assertIn("profile_banner",post.call_args.kwargs["files"])
            self.assertTrue(post.call_args.args[0].endswith("/sendRichMessage"))
            self.assertFalse(post.call_args.kwargs["allow_redirects"])
        post=Mock(side_effect=requests.ReadTimeout())
        self.assertTrue(send_native_profile("123:abc",123,values=self.values,lang="ar",markup=self.markup,post=post))
        post.assert_called_once()
        post=Mock(return_value=SimpleNamespace(status_code=400,json=lambda:{"ok":False,"error_code":400}))
        self.assertFalse(send_native_profile("123:abc",123,values=self.values,lang="ar",markup=self.markup,post=post))
        post.reset_mock()
        self.assertFalse(send_native_profile("123:abc",-123,values=self.values,lang="ar",markup=self.markup,post=post))
        post.assert_not_called()
    def test_existing_data_actions_and_guards(self):
        f=ast.get_source_segment(SOURCE,FUNCS["basic_buttons"])
        self.assertIn("private_profile_message(message)",f)
        self.assertIn('user.get("referral_earnings", 0)',f)
        self.assertNotIn("refs_cnt * 5",f)
        self.assertIn("smart_bot_studio.render_profile_card",f)
        self.assertIn("send_native_profile(",f)
        for name in ("handle_profile_view","handle_profile_copy_ref","handle_profile_settings","my_account_callback_handler"):
            s=ast.get_source_segment(SOURCE,FUNCS[name])
            self.assertIn("private_telegram_actor(call)",s)
        mk=ast.get_source_segment(SOURCE,FUNCS["_profile_markup"])
        for cb in ("my_orders_cb","ref_menu","profile_settings","profile_view:rich","profile_view:simple","back_welcome"):
            self.assertIn(cb,mk)
        self.assertNotIn("start_recharge",mk)
        self.assertNotIn("menu_support",mk)
        settings=ast.get_source_segment(SOURCE,FUNCS["handle_profile_settings"])
        self.assertIn("start_recharge",settings)
        self.assertIn("menu_support",settings)
        self.assertLess(mk.index("my_orders_cb"),mk.index("profile_settings"))
        self.assertLess(mk.index("profile_settings"),mk.index("profile_view:rich"))
        self.assertLess(mk.index("profile_view:simple"),mk.index("back_welcome"))
        self.assertIn("CopyTextButton",mk)
        self.assertIn("referral_share_url",mk)
        view=ast.get_source_segment(SOURCE,FUNCS["handle_profile_view"])
        self.assertIn('db[uid]["profile_simple_view"]',view)
        self.assertNotIn("update_balance",view)
        self.assertNotIn("try_deduct",view)
    def test_reviewed_animated_profile_icons(self):
        mapping=next(n for n in TREE.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="_PROFILE_REVIEWED_ICONS" for t in n.targets))
        icons=ast.literal_eval(mapping.value)
        self.assertEqual(set(icons),{"orders","referral","share","copy","settings","switch","back_ar","back_en"})
        self.assertEqual(len(set(icons.values())),8)
        ns={"_PROFILE_REVIEWED_ICONS":icons,"_is_service_animated":lambda eid:eid in icons.values()}
        exec(compile(ast.Module(body=[FUNCS["_profile_icon_id"]],type_ignores=[]),"<profile>","exec"),ns)
        for key,eid in icons.items():
            self.assertEqual(ns["_profile_icon_id"](key),eid)
            self.assertIsNone(ns["_profile_icon_id"](key,False))
        ns["_is_service_animated"]=lambda eid:False
        self.assertIsNone(ns["_profile_icon_id"]("settings"))
        markup=ast.get_source_segment(SOURCE,FUNCS["_profile_markup"])
        for key in ("orders","referral","share","copy","settings","switch","back_ar","back_en"):
            self.assertIn('"'+key+'"',markup)
        self.assertIn("animation_id=_profile_icon_id",markup)
    def test_banners(self):
        from PIL import Image
        for lang in ("ar","en"):
            im=Image.open(ROOT/"assets"/f"profile_banner_{lang}.jpg")
            self.assertEqual(im.size,(1200,424))
            self.assertEqual(im.format,"JPEG")
            self.assertLess((ROOT/"assets"/f"profile_banner_{lang}.jpg").stat().st_size,150000)

if __name__=="__main__":unittest.main()
