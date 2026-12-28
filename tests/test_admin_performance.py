"""Read-only admin performance contracts, using only synthetic customer orders."""
import ast
import threading
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "bot.py").read_text()
TREE = ast.parse(SOURCE)
HTML = (ROOT / "docs/admin.html").read_text()


class AdminPerformanceTests(unittest.TestCase):
    def test_one_order_snapshot_preserves_merge_and_never_mutates(self):
        fn = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == "_get_merged_user_orders")
        disk = {str(i): [{"order_id": f"{i}-a", "price": 20},
                         {"order_id": f"{i}-b", "price": 15, "delivery": "fixture"},
                         {"price": 1}] for i in range(1000)}
        mem = {str(i): [{"order_id": f"{i}-a", "price": 20, "delivery": "fixture-updated"},
                        {"order_id": f"{i}-b", "price": 15, "delivery": "other"},
                        {"order_id": f"{i}-c", "price": 50}] for i in range(1000)}
        original_disk, original_mem = deepcopy(disk), deepcopy(mem)
        reads = []
        def load(file, default):
            reads.append(file)
            return deepcopy(disk)
        env = {"DB_LOCK": threading.RLock(), "load_json_file": load,
               "ORDERS_FILE": "fixture-orders", "USER_ORDERS": mem}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "<merge>", "exec"), env)
        merge = env["_get_merged_user_orders"]
        expected = merge("7")
        self.assertEqual([x.get("order_id") for x in expected], ["7-a", "7-b", None, "7-c"])
        self.assertEqual(expected[0]["delivery"], "fixture-updated")
        self.assertEqual(expected[1]["delivery"], "fixture")
        reads.clear()
        snapshot = load("fixture-orders", {})
        result = [merge(str(i), orders_disk=snapshot) for i in range(1000)]
        self.assertEqual(result[7], expected)
        self.assertEqual(reads, ["fixture-orders"])
        self.assertEqual(disk, original_disk)
        self.assertEqual(mem, original_mem)
        self.assertEqual(snapshot, original_disk)
        self.assertEqual(len(result), 1000)

    def test_admin_state_uses_single_snapshot_before_user_loop(self):
        fn = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == "admin_api_state")
        calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                 and n.func.id == "_get_merged_user_orders"]
        self.assertEqual(len(calls), 1)
        self.assertEqual(ast.unparse(calls[0].keywords[0].value), "orders_disk_snapshot")
        snapshots = [n for n in ast.walk(fn) if isinstance(n, ast.Assign)
                     and any(isinstance(t, ast.Name) and t.id == "orders_disk_snapshot" for t in n.targets)]
        self.assertEqual(len(snapshots), 1)
        self.assertLess(snapshots[0].lineno, calls[0].lineno)

    def test_browser_does_not_duplicate_provider_background_sync(self):
        self.assertIn("threading.Thread(target=_provider_sync_loop, daemon=True).start()", SOURCE)
        self.assertIn("def _provider_sync_loop()", SOURCE)
        self.assertIn("Manual \"sync now\" and the 15-second authenticated state polling remain.", HTML)
        self.assertNotIn("Auto-sync external API providers every 60 seconds while dashboard is active", HTML)
        self.assertIn("function _renderDeferredAdminRoute(route)", HTML)
        self.assertIn("window.ssClearDeferredAdminRenders?.()", HTML)
        self.assertIn("renderMerchantsDirectory: ['merchants','merchant_prices']", HTML)


if __name__ == "__main__":
    unittest.main()
