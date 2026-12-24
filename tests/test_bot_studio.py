# -*- coding: utf-8 -*-
"""Tests for Bot Studio: all 12 presets, all 12 stages, variable escaping,
atomic publish, rollback, protected accounts confirmation, and audit log."""

import tempfile
import unittest

from smart_core import bot_studio as bs


class BotStudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_all_12_presets_and_12_stages_valid_and_render(self):
        presets = bs.list_presets()
        self.assertEqual(len(presets), 12)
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
                    })
                    self.assertNotIn("<script>", r["text"])
                    self.assertLessEqual(len(r["text"]), bs.TELEGRAM_MAX_LEN)

    def test_invalid_variable_rejected(self):
        tpl = bs.list_presets()[0]
        tpl["stages"]["success"]["text"] += " {{bot_token}}"
        ok, reason = bs.validate_template(tpl)
        self.assertFalse(ok)
        self.assertEqual(reason, "invalid_variable:bot_token")

    def test_draft_publish_history_and_rollback(self):
        p1 = bs.PRESETS["minimal"]
        d = bs.save_draft(self.data_dir, p1, note="draft test", actor="emad")
        self.assertTrue(d["ok"])
        pub = bs.publish_template(self.data_dir, p1, note="live minimal", actor="emad")
        self.assertTrue(pub["ok"])
        self.assertEqual(bs.get_active_template(self.data_dir, kind="published")["preset_id"], "minimal")
        p2 = bs.PRESETS["premium"]
        pub2 = bs.publish_template(self.data_dir, p2, note="live premium", actor="emad")
        self.assertTrue(pub2["ok"])
        self.assertEqual(bs.get_active_template(self.data_dir, kind="published")["preset_id"], "premium")
        rb = bs.rollback_to_version(self.data_dir, pub["version_id"], actor="emad")
        self.assertTrue(rb["ok"])
        self.assertEqual(bs.get_active_template(self.data_dir, kind="published")["preset_id"], "minimal")
        self.assertGreaterEqual(len(bs.list_history(self.data_dir)), 3)
        self.assertGreaterEqual(len(bs.get_audit_log(self.data_dir)), 4)

    def test_payment_accounts_require_confirmation_and_never_enable_verified_auto(self):
        accs = bs.get_payment_accounts(self.data_dir)
        self.assertGreaterEqual(len(accs), 8)
        accs[0]["receiver_number"] = "01012345678"
        accs[1]["verified_auto"] = True  # attempt privilege escalation via UI metadata
        self.assertFalse(bs.save_payment_accounts(self.data_dir, accs, confirmed=False)["ok"])
        ok = bs.save_payment_accounts(self.data_dir, accs, actor="emad", confirmed=True)
        self.assertTrue(ok["ok"])
        saved = bs.get_payment_accounts(self.data_dir)
        self.assertEqual(saved[0]["receiver_number"], "01012345678")
        # Visual settings must NEVER set verified_auto=True!
        self.assertTrue(all(a["verified_auto"] is False for a in saved))


if __name__ == "__main__":
    unittest.main()
