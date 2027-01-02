import ast
import copy
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from smart_core.referral_links import (referral_link, resolve_referrer, new_referral_nonce,
    referral_payload_owner, referral_url_owner)
from smart_core.profile_rich import build_profile_message

SECRET = "isolated-unit-test-secret"
BOT = "TheSmartServices_bot"
ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "bot.py").read_text()
FUNCS = {n.name: n for n in ast.parse(SOURCE).body if isinstance(n, ast.FunctionDef)}

def payload(link):
    return link.partition("?start=")[2]

class ReferralLinkTests(unittest.TestCase):
    def test_unique_stable_links_and_rotation(self):
        a = referral_link(BOT, "123", secret=SECRET)
        b = referral_link(BOT, "456", secret=SECRET)
        self.assertNotEqual(a, b)
        self.assertEqual(a, referral_link(BOT, "123", secret=SECRET))
        old_nonce = payload(a).split("_")[2]
        c = referral_link(BOT, "123", secret=SECRET, nonce=new_referral_nonce(old_nonce))
        self.assertNotEqual(a, c)
        self.assertEqual(resolve_referrer(payload(a), SECRET), "123")
        self.assertEqual(resolve_referrer(payload(c), SECRET), "123")
        self.assertEqual(resolve_referrer(payload(b), SECRET), "456")
        self.assertEqual(resolve_referrer("ref_123", SECRET), "123")
        huge=referral_link(BOT,"12345678901234567890",secret=SECRET)
        self.assertLessEqual(len(payload(huge)),64)
    def test_forgery_and_malformed_payload_rejected(self):
        p = payload(referral_link(BOT, "123", secret=SECRET))
        self.assertEqual(resolve_referrer(p.replace("ref_123_", "ref_456_"), SECRET), "")
        last = "0" if p[-1] != "0" else "1"
        self.assertEqual(resolve_referrer(p[:-1]+last, SECRET), "")
        self.assertEqual(resolve_referrer(p, "wrong-secret"), "")
        for bad in ("ref_0","ref_-1","ref_0123","ref_abc","ref_123_bad","ref_123_1234_1234","ref_123?x=1"):
            self.assertEqual(resolve_referrer(bad, SECRET), "")
        self.assertEqual(referral_payload_owner(p), "123")
        self.assertEqual(referral_url_owner("https://evil.test/"+p),"")
    def test_compact_profile_uses_signed_link(self):
        link=referral_link(BOT, "123", secret=SECRET)
        for lang in ("ar","en"):
            table=build_profile_message(lang=lang,values={"user_id":"123","referral_link":link})["blocks"][1]
            self.assertEqual(table["cells"][8][1]["text"]["url"],link)
            table=build_profile_message(lang=lang,values={"user_id":"456","referral_link":link})["blocks"][1]
            self.assertEqual(table["cells"][8][1]["text"],"—")
    def test_rotation_callback_changes_only_link_fields(self):
        db = {"123":{"balance":495,"referrals_count":2,"referral_earnings":10,"pending_ref":"456"},
              "456":{"balance":100,"referred_by":"123","ref_bonus_paid":True}}
        baseline = copy.deepcopy(db)
        current_time = [1000.0]
        private = [True]
        bot = SimpleNamespace(answer_callback_query=Mock())
        panel=Mock()
        saved=Mock(side_effect=lambda value: None)
        ns={"BOT_TOKEN":SECRET,"DB_LOCK":threading.RLock(),"load_db":lambda:db,"save_db":saved,
            "_get_bot_username_safe":lambda:BOT,"referral_link":referral_link,"new_referral_nonce":new_referral_nonce,
            "get_user_lang_curr":lambda uid:("ar","EGP"),"private_telegram_actor":lambda c:123 if private[0] else None,
            "time":SimpleNamespace(time=lambda:current_time[0]),"bot":bot,"show_referral_panel":panel}
        funcs=[copy.deepcopy(FUNCS[n]) for n in ("_current_invite_link","handle_ref_rotate_cb")]
        for f in funcs: f.decorator_list=[]
        exec(compile(ast.Module(body=funcs,type_ignores=[]),"<referral>","exec"),ns)
        call=SimpleNamespace(id="test",message=SimpleNamespace(chat=SimpleNamespace(id=123)))
        old=ns["_current_invite_link"](123)
        self.assertEqual(db,baseline)
        private[0]=False
        ns["handle_ref_rotate_cb"](call)
        self.assertEqual(db,baseline)
        private[0]=True
        ns["handle_ref_rotate_cb"](call)
        first=ns["_current_invite_link"](123)
        self.assertNotEqual(old,first)
        self.assertEqual(resolve_referrer(payload(first),SECRET),"123")
        self.assertEqual(resolve_referrer(payload(old),SECRET),"123")
        self.assertEqual(db["456"],baseline["456"])
        self.assertEqual({k:v for k,v in db["123"].items() if k not in ("referral_nonce","referral_rotated_at")},baseline["123"])
        self.assertEqual(saved.call_count,1)
        panel.assert_called_once_with(123,rotated=True)
        ns["handle_ref_rotate_cb"](call)
        self.assertEqual(ns["_current_invite_link"](123),first)
        current_time[0]+=2
        ns["handle_ref_rotate_cb"](call)
        self.assertNotEqual(ns["_current_invite_link"](123),first)
        self.assertEqual(saved.call_count,2)
    def test_same_link_all_surfaces_and_first_purchase_untouched(self):
        for n in ("show_referral_panel","basic_buttons","handle_profile_copy_ref"):
            self.assertIn("_current_invite_link(",ast.get_source_segment(SOURCE,FUNCS[n]))
        self.assertIn('nonce=u.get("referral_nonce")',ast.get_source_segment(SOURCE,FUNCS["public_user_summary"]))
        start=ast.get_source_segment(SOURCE,FUNCS["send_welcome"])
        self.assertIn("resolve_referrer(parts[1], BOT_TOKEN)",start)
        self.assertIn("private_profile_message(message)",start)
        keyboard=ast.get_source_segment(SOURCE,FUNCS["_referral_panel_markup"])
        for v in ("ref_rotate","ref_menu","referral_share_url","CopyTextButton","_profile_icon_id","_detail_ui_emoji_id"):
            self.assertIn(v,keyboard)
        reward=ast.get_source_segment(SOURCE,FUNCS["_award_referral_on_first_order"])
        self.assertIn("_referral_eligible_purchase",reward)
        self.assertIn("ref_bonus_paid",reward)
        self.assertNotIn("referral_nonce",reward)

if __name__=="__main__":
    unittest.main()
