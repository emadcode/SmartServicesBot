import ast
import tempfile
import time
import unittest
from pathlib import Path

from smart_core import auto_recharge as ar


def _load_policy_helper(bot_src: str, data_dir: str):
    tree = ast.parse(bot_src)
    fn_node = next(
        n for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name == "_should_send_admin_approval_for_amount"
    )
    mod = ast.Module(body=[fn_node], type_ignores=[])
    ns = {"smart_auto_recharge": ar, "DATA_DIR": data_dir}
    exec(compile(mod, "bot.py", "exec"), ns)
    return ns["_should_send_admin_approval_for_amount"]


class NoAdminApprovalUnder500Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = self.tmp.name
        ar.init_db(self.data_dir)
        self.bot_src = Path("bot.py").read_text(encoding="utf-8")
        self.policy_fn = _load_policy_helper(self.bot_src, self.data_dir)

    def tearDown(self):
        self.tmp.cleanup()

    def test_central_policy_matrix_5_100_499_500_501_1000(self):
        # Unverified payments of ANY amount MUST NEVER generate Telegram admin approval requests
        for amt in (0, 5, 100, 499, 500, 501, 1000):
            self.assertFalse(self.policy_fn(amt, is_verified=False), f"unverified {amt} must be blocked")

        # Verified payments <= 500 EGP inclusive MUST NEVER generate Telegram admin approval requests
        for amt in (5, 100, 499, 500):
            self.assertFalse(self.policy_fn(amt, is_verified=True), f"verified {amt} must stay silent")

        # Verified payments > 500 EGP generate admin approval request
        for amt in (500.01, 501, 1000):
            self.assertTrue(self.policy_fn(amt, is_verified=True), f"verified {amt} must request approval")

    def test_every_admin_approval_button_builder_in_bot_py_is_gated(self):
        tree = ast.parse(self.bot_src)
        parents = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parents[child] = parent

        def is_gated(node):
            cur = node
            while cur in parents:
                par = parents[cur]
                if isinstance(par, ast.If):
                    test_src = ast.unparse(par.test)
                    if "_should_send_admin_approval_for_amount(" in test_src:
                        return True
                cur = par
            return False

        hits = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "callback_data":
                        val = ast.unparse(kw.value)
                        if any(tok in val for tok in ("admin_approve_", "admin_edit_dep_", "admin_reject_")):
                            hits.append((node.lineno, val, is_gated(node)))
        self.assertGreaterEqual(len(hits), 10, f"Expected all approval button nodes, got {len(hits)}")
        ungated = [h for h in hits if not h[2]]
        self.assertEqual(ungated, [], f"Found unguarded admin approval buttons in bot.py: {ungated}")

    def test_notify_admin_returns_message_and_dedups_over_limit(self):
        idx = self.bot_src.find("def notify_admin(")
        snippet = self.bot_src[idx: idx + 500]
        self.assertIn("return bot.send_message(", snippet)
        self.assertIn("admin_over_limit_sent", self.bot_src)
        self.assertIn("AUTO_CREDIT_NOTIFY_ADMIN_SUCCESS\", \"0\"", self.bot_src)

    def test_clean_waiting_message_text(self):
        tree = ast.parse(self.bot_src)
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_build_user_payment_pending_view")
        snippet = ast.get_source_segment(self.bot_src, fn)
        self.assertIn('txt = "⏳ جاري التحقق من التحويل..."', snippet)
        self.assertIn('txt = "⏳ Checking transfer..."', snippet)

    def test_e2e_request_before_and_after_transfer_5_to_1000(self):
        ts = ar.cairo_day_start_ts() + 3600
        # 5, 100, 499, 500 EGP auto-credit with zero admin review
        for i, amt in enumerate((5, 100, 499, 500)):
            ref = f"SILENT_{amt}"
            rid = f"req_{ref}"
            cand = {
                "external_id": rid, "event_id": f"ev_{ref}",
                "provider": "vodafone", "account": "wallet1",
                "sender": "01285317443", "ref": ref, "amount": amt * 100,
                "source": "sms", "origin": "VF-Cash", "sim": 1,
                "device": "phone-1", "device_source_allowed": True,
                "occurred": ts + i, "received": ts + i + 2,
            }
            pend = {
                rid: {
                    "user_id": f"u_{amt}", "provider": "vodafone", "account": "wallet1",
                    "sender": "01285317443", "phone": "01285317443", "ref": ref,
                    "amount_egp": float(amt), "amount_piastres": amt * 100,
                    "status": "pending", "created": ts + i - 30, "time": ts + i - 30, "expires": ts + i + 3000,
                }
            }
            res = ar.evaluate_and_process_candidate(self.data_dir, cand, pend, mode="sandbox", now_ts=ts + i + 3)
            self.assertTrue(res["credited"], res)
            self.assertEqual(res["state"], ar.STATE_CREDITED)
            self.assertNotIn(ref, res["message"])
            # Repeated submission produces duplicate=True, credited=False
            dup = ar.evaluate_and_process_candidate(self.data_dir, cand, pend, mode="sandbox", now_ts=ts + i + 5)
            self.assertTrue(dup.get("duplicate"))
            self.assertFalse(dup.get("credited"))

        # 501 and 1000 EGP -> REVIEW_REQUIRED exceeds_per_tx_limit
        for amt in (501, 1000):
            ref = f"OVER_{amt}"
            rid = f"req_{ref}"
            cand = {
                "external_id": rid, "event_id": f"ev_{ref}",
                "provider": "vodafone", "account": "wallet1",
                "sender": "01285317443", "ref": ref, "amount": amt * 100,
                "source": "sms", "origin": "VF-Cash", "sim": 1,
                "device": "phone-1", "device_source_allowed": True,
                "occurred": ts, "received": ts + 2,
            }
            pend = {
                rid: {
                    "user_id": f"u_over_{amt}", "provider": "vodafone", "account": "wallet1",
                    "sender": "01285317443", "phone": "01285317443", "ref": ref,
                    "amount_egp": float(amt), "amount_piastres": amt * 100,
                    "status": "pending", "created": ts - 30, "time": ts - 30, "expires": ts + 3000,
                }
            }
            res = ar.evaluate_and_process_candidate(self.data_dir, cand, pend, mode="sandbox", now_ts=ts + 3)
            self.assertFalse(res["credited"])
            self.assertEqual(res["reason"], "exceeds_per_tx_limit")


if __name__ == "__main__":
    unittest.main()
