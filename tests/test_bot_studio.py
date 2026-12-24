# -*- coding: utf-8 -*-
"""Tests for Bot Studio V2: 30 presets x 18 stages (540 renders), XSS escaping,
4096-char limit, button style/action/URL validation, 10 profile layouts x 17 fields,
version diff, rollback, media HTTPS validation, and protected payment accounts."""

import tempfile
import unittest

from smart_core import bot_studio as bs


class BotStudioV2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_all_30_presets_and_18_stages_valid_and_render(self):
        presets = bs.list_presets()
        self.assertEqual(len(presets), 30)
        self.assertEqual(len(bs.ALL_STAGES), 18)
        rendered_count = 0
        for p in presets:
            with self.subTest(preset=p["id"]):
                ok, reason = bs.validate_template(p)
                self.assertTrue(ok, reason)
                for stage in bs.ALL_STAGES:
                    r = bs.render_stage(p, stage, {
                        "amount": "50", "currency": "EGP",
                        "customer_name": "<script>alert(1)</script>",
                        "transaction_id": "027193425043",
                        "customer_balance": "150",
                        "user_id": "100000001",
                        "username": "@tester",
                    })
                    self.assertNotIn("<script>", r["text"])
                    self.assertLessEqual(len(r["text"]), bs.TELEGRAM_MAX_LEN)
                    rendered_count += 1
        self.assertEqual(rendered_count, 540)

    def test_invalid_variable_and_oversized_text_rejected(self):
        tpl = bs.list_presets()[0]
        tpl["stages"]["success"]["text"] += " {{bot_token}}"
        ok, reason = bs.validate_template(tpl)
        self.assertFalse(ok)
        self.assertEqual(reason, "invalid_variable:bot_token")

        tpl2 = bs.list_presets()[0]
        tpl2["stages"]["main_menu"]["text"] = "A" * (bs.TELEGRAM_MAX_LEN + 10)
        ok2, reason2 = bs.validate_template(tpl2)
        self.assertFalse(ok2)
        self.assertEqual(reason2, "text_too_long:main_menu")

    def test_button_style_action_and_url_validation(self):
        ok, _ = bs.validate_button_meta({"text": "Pay", "style": "success", "action": "recharge"})
        self.assertTrue(ok)
        ok_url, _ = bs.validate_button_meta({"text": "Site", "style": "primary", "action": "open_url", "url": "https://smartservicesbot.pages.dev"})
        self.assertTrue(ok_url)

        bad_style, rs = bs.validate_button_meta({"text": "X", "style": "neon_rainbow", "action": "open_menu"})
        self.assertFalse(bad_style)
        self.assertIn("invalid_button_style", rs)

        bad_action, ra = bs.validate_button_meta({"text": "X", "style": "default", "action": "eval_shell"})
        self.assertFalse(bad_action)
        self.assertIn("invalid_button_action", ra)

        bad_url, ru = bs.validate_button_meta({"text": "X", "style": "default", "action": "open_url", "url": "javascript:alert(1)"})
        self.assertFalse(bad_url)
        self.assertEqual(ru, "insecure_button_url")

    def test_draft_publish_diff_history_and_rollback(self):
        p1 = bs.PRESETS["minimal"]
        d = bs.save_draft(self.data_dir, p1, note="draft test", actor="emad")
        self.assertTrue(d["ok"])
        pub = bs.publish_template(self.data_dir, p1, note="live minimal", actor="emad")
        self.assertTrue(pub["ok"])
        self.assertEqual(bs.get_active_template(self.data_dir, kind="published")["preset_id"], "minimal")

        p2 = bs.PRESETS["vip_membership"]
        pub2 = bs.publish_template(self.data_dir, p2, note="live vip", actor="emad")
        self.assertTrue(pub2["ok"])
        self.assertEqual(bs.get_active_template(self.data_dir, kind="published")["preset_id"], "vip_membership")

        diff = bs.diff_versions(self.data_dir, pub["version_id"], pub2["version_id"])
        self.assertTrue(diff["ok"])
        self.assertGreater(len(diff["changed_stages"]), 0)

        rb = bs.rollback_to_version(self.data_dir, pub["version_id"], actor="emad")
        self.assertTrue(rb["ok"])
        self.assertEqual(bs.get_active_template(self.data_dir, kind="published")["preset_id"], "minimal")
        self.assertGreaterEqual(len(bs.list_history(self.data_dir)), 3)
        self.assertGreaterEqual(len(bs.get_audit_log(self.data_dir)), 4)

    def test_profile_config_10_layouts_and_17_fields(self):
        self.assertEqual(len(bs.PROFILE_LAYOUTS), 10)
        self.assertEqual(len(bs.DEFAULT_PROFILE_FIELDS), 17)
        bad = bs.save_profile_config(self.data_dir, {"layout": "hacked_layout", "fields": bs.DEFAULT_PROFILE_FIELDS})
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["error"], "invalid_profile_layout")

        fields = [dict(f) for f in bs.DEFAULT_PROFILE_FIELDS]
        fields[0]["label_ar"] = "اليوزر"
        fields[2]["enabled"] = True
        saved = bs.save_profile_config(self.data_dir, {"layout": "membership_wallet", "fields": fields}, actor="emad")
        self.assertTrue(saved["ok"])
        loaded = bs.get_profile_config(self.data_dir)
        self.assertEqual(loaded["layout"], "membership_wallet")
        self.assertEqual(len(loaded["fields"]), 17)
        self.assertEqual(loaded["fields"][0]["label_ar"], "اليوزر")

    def test_render_profile_card_all_10_layouts_html_safe_no_markdown_leak(self):
        vals = {
            "username": "@sample_user",
            "user_id": "100000001",
            "membership_level": "VIP",
            "balance": "341.0 EGP",
            "total_spent": "120.0 EGP",
            "total_orders": "1 طلب",
            "last_deposit": "5.0 EGP (مرفوض ❌)",
            "display_name": "<script>x</script>",
        }
        fields = [dict(f) for f in bs.DEFAULT_PROFILE_FIELDS]
        for f in fields:
            if f["key"] in ("last_deposit", "display_name"):
                f["enabled"] = True
        for layout in bs.PROFILE_LAYOUTS:
            out_ar = bs.render_profile_card({"layout": layout, "fields": fields}, vals, lang="ar")
            out_en = bs.render_profile_card({"layout": layout, "fields": fields}, vals, lang="en")
            for out in (out_ar, out_en):
                self.assertNotIn("<script>", out)
                self.assertNotIn("**", out)
                self.assertNotIn("`", out)
                self.assertIn("341.0 EGP", out)
                self.assertLessEqual(len(out), bs.TELEGRAM_MAX_LEN)

    def test_media_library_requires_https(self):
        bad = bs.add_media_asset(self.data_dir, {"kind": "logo", "title": "Logo", "url": "http://insecure.example/a.png"})
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["error"], "https_url_required")

        ok = bs.add_media_asset(self.data_dir, {"kind": "profile_banner", "title": "Banner", "url": "https://smartservicesbot.pages.dev/banner.png"}, actor="emad")
        self.assertTrue(ok["ok"])
        items = bs.get_media_library(self.data_dir)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["kind"], "profile_banner")

    def test_payment_accounts_require_confirmation_and_never_enable_verified_auto(self):
        accs = bs.get_payment_accounts(self.data_dir)
        self.assertGreaterEqual(len(accs), 8)
        accs[0]["receiver_number"] = "01012345678"
        accs[1]["verified_auto"] = True
        self.assertFalse(bs.save_payment_accounts(self.data_dir, accs, confirmed=False)["ok"])
        ok = bs.save_payment_accounts(self.data_dir, accs, actor="emad", confirmed=True)
        self.assertTrue(ok["ok"])
        saved = bs.get_payment_accounts(self.data_dir)
        self.assertEqual(saved[0]["receiver_number"], "01012345678")
        self.assertTrue(all(a["verified_auto"] is False for a in saved))


if __name__ == "__main__":
    unittest.main()
