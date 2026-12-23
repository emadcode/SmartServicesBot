"""Regression: slow phone reconciliation must not leave Telegram verifying forever."""
import ast
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

BOT = Path(__file__).resolve().parents[1] / "bot.py"


class VerificationTimeout(unittest.TestCase):
    def test_request_persisted_before_worker_and_network_runs_separately(self):
        source = BOT.read_text(encoding="utf-8")
        tree = ast.parse(source)
        handler = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "receive_payment_proof")
        worker = next(n for n in ast.walk(handler) if isinstance(n, ast.FunctionDef) and n.name == "_auto_wait_and_confirm")
        self.assertLess(source.index("PENDING_PAYMENTS[req_id] = {", source.index("def receive_payment_proof(")), source.index("def _auto_wait_and_confirm("))
        bot = Mock()
        bot.edit_message_text.side_effect = RuntimeError("edit unavailable")
        deferred = []
        class DeferredThread:
            def __init__(self, target, daemon): self.target = target
            def start(self): deferred.append(self.target)
        ns = {
            "threading": SimpleNamespace(Thread=DeferredThread),
            "time": SimpleNamespace(sleep=lambda _: None),
            "DB_LOCK": threading.RLock(),
            "PENDING_PAYMENTS": {"r": {"status": "pending", "admin_notified": True}},
            "get_user_lang_curr": lambda _: ("ar", "EGP"),
            "_find_active_admin_pending_receipt": lambda *a, **kw: (None, None),
            "_build_user_payment_pending_view": lambda *a, **kw: ("registered", None),
            "bot": bot,
            "logger": Mock(),
        }
        # Extract only the bounded worker; never import or run the live bot.
        exec(compile(ast.Module(body=[worker], type_ignores=[]), str(BOT), "exec"), ns)
        ns["_auto_wait_and_confirm"](1, "r", 2, 5, "01000000000")
        self.assertEqual(len(deferred), 1)
        bot.edit_message_text.assert_called_once()
        bot.send_message.assert_called_once()
        self.assertEqual(bot.send_message.call_args.args[:2], (1, "registered"))
        self.assertEqual(ns["PENDING_PAYMENTS"]["r"]["status"], "pending")


if __name__ == "__main__":
    unittest.main()
