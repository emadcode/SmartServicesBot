"""Referral rewards: isolated tests of production functions, no live bot or balances."""
import ast
import copy
import logging
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
BOT_AST = ast.parse((ROOT / "bot.py").read_text(encoding="utf-8"))
SEC_AST = ast.parse((ROOT / "smart_core" / "access_security.py").read_text(encoding="utf-8"))
NAMES = {"_referral_pending_status", "_referral_purchase_recorded", "_referral_eligible_purchase",
         "_award_referral_on_first_order", "_extract_delivery_plain", "save_web_order", "show_referral_panel"}
CODE = compile(ast.Module(body=[n for n in BOT_AST.body if isinstance(n, ast.FunctionDef) and n.name in NAMES]
                                + [n for n in SEC_AST.body if isinstance(n, ast.FunctionDef) and n.name == "finite_cent_amount"],
                          type_ignores=[]), "<production referral functions>", "exec")


class ReferralTests(unittest.TestCase):
    def setUp(self):
        self.db = {"100": {"balance": 20.0, "referrals_count": 1, "referral_earnings": 5.0},
                   "200": {"balance": 0.0, "referred_by": "100", "ref_bonus_paid": False}}
        self.orders, self.web, self.tx, self.messages = {}, {}, [], []
        self.namespace = dict(DB_LOCK=threading.RLock(), USER_ORDERS=self.orders, WEB_ORDERS=self.web,
                              TRANSACTIONS_FILE="test_transactions.json", WEB_ORDERS_FILE="test_web_orders.json",
                              PRICE_SETTINGS={"referral_bonus": 5.0}, logger=logging.getLogger("test.referrals"),
                              load_db=lambda: copy.deepcopy(self.db), save_db=self.save_db,
                              load_json_file=lambda *_: copy.deepcopy(self.tx),
                              save_json_file=lambda *_: None, _request_live_bot_data_sync=lambda: None,
                              log_order_to_archive_group=lambda *_a, **_kw: None,
                              _format_egypt_time=lambda: "2027-01-01 10:00:00",
                              bot=SimpleNamespace(send_message=lambda *a, **kw: self.messages.append((a, kw))))
        exec(CODE, self.namespace)
        self.award = self.namespace["_award_referral_on_first_order"]

    def save_db(self, db):
        self.db = copy.deepcopy(db)

    def native(self, status="completed", amount=25.0, *, order_id="ord-new", owner="200",
               transaction=True, tx_type="purchase", tx_amount=None, source="telegram_bot", **extra):
        self.orders.setdefault(owner, []).append(dict(order_id=order_id, source=source, status=status,
                                                       price=amount, **extra))
        if transaction:
            self.tx.append(dict(order_id=order_id, user_id=owner, type=tx_type, status="completed",
                                amount=amount if tx_amount is None else tx_amount))
        return order_id

    def website(self, method="wallet", status="completed", amount=25.0, *, order_id="web-new",
                transaction=True, owner="200", **extra):
        self.web[order_id] = dict(order_id=order_id, telegram_id=owner, payment_method=method,
                                  status=status, total_amount=amount, **extra)
        if transaction:
            self.tx.append(dict(order_id=order_id, user_id=owner, type="purchase",
                                status="completed", amount=amount))
        return order_id

    def assert_unpaid(self):
        self.assertEqual(self.db["100"]["balance"], 20.0)
        self.assertEqual(self.db["100"]["referrals_count"], 1)
        self.assertFalse(self.db["200"].get("ref_bonus_paid"))
        self.assertEqual(self.messages, [])

    def assert_paid_once(self, order_id, channel):
        self.assertEqual(self.db["100"]["balance"], 25.0)
        self.assertEqual(self.db["100"]["referrals_count"], 2)
        self.assertEqual(self.db["100"]["referral_earnings"], 10.0)
        self.assertEqual(self.db["200"]["balance"], 0.0)
        self.assertTrue(self.db["200"]["ref_bonus_paid"])
        self.assertEqual(self.db["200"]["ref_bonus_order_id"], order_id)
        self.assertEqual(self.db["200"]["ref_bonus_channel"], channel)
        self.assertEqual(len(self.messages), 1)

    def test_native_completed(self):
        oid = self.native()
        self.assertTrue(self.award("200", oid, channel="telegram"))
        self.assert_paid_once(oid, "telegram")

    def test_website_wallet_completed(self):
        oid = self.website()
        self.assertTrue(self.award("200", oid, channel="website"))
        self.assert_paid_once(oid, "website")

    def test_website_save_completed_invokes_reward(self):
        oid = self.website()
        self.namespace["save_web_order"](oid, self.web[oid])
        self.assert_paid_once(oid, "website")

    def test_website_save_before_purchase_ledger_no_reward_then_confirm(self):
        oid = self.website(transaction=False)
        self.namespace["save_web_order"](oid, self.web[oid])
        self.assert_unpaid()
        self.tx.append(dict(order_id=oid, user_id="200", type="purchase", status="completed", amount=25))
        self.assertTrue(self.award("200", oid, channel="website"))
        self.assert_paid_once(oid, "website")

    def test_delayed_native_pending_then_completed(self):
        oid = self.native("processing")
        self.assertFalse(self.award("200", oid, channel="telegram"))
        self.assert_unpaid()
        self.orders["200"][0]["status"] = "completed"
        self.assertTrue(self.award("200", oid, channel="telegram"))
        self.assert_paid_once(oid, "telegram")

    def test_duplicate_and_cross_channel_concurrency(self):
        native, site = self.native(), self.website()
        with ThreadPoolExecutor(max_workers=12) as pool:
            outcomes = list(pool.map(lambda i: self.award("200", native if i % 2 else site,
                                                           channel="telegram" if i % 2 else "website"), range(40)))
        self.assertEqual(sum(outcomes), 1)
        first = self.db["200"]["ref_bonus_order_id"]
        self.assert_paid_once(first, "telegram" if first == native else "website")

    def test_previously_paid_invite_never_recredited(self):
        self.db["200"]["ref_bonus_paid"] = True
        self.assertFalse(self.award("200", self.native(), channel="telegram"))
        self.assertEqual(self.db["100"]["balance"], 20.0)
        self.assertEqual(self.messages, [])

    def test_no_qualifying_order(self):
        self.assertFalse(self.award("200", "missing", channel="telegram"))
        self.assert_unpaid()

    def test_membership_pending_does_not_qualify(self):
        self.db["200"].pop("referred_by")
        self.db["200"]["pending_ref"] = "100"
        self.assertFalse(self.award("200", self.native(), channel="telegram"))
        self.assert_unpaid()

    def test_invalid_prices(self):
        for i, price in enumerate((0, -5, float("nan"), float("inf"), True, 10.001)):
            oid = self.native(amount=price, order_id=f"invalid-{i}")
            self.assertFalse(self.award("200", oid, channel="telegram"))
        self.assert_unpaid()

    def test_nonfinal_and_reversed_statuses(self):
        for i, status in enumerate(("pending", "processing", "paid", "ready", "failed", "cancelled", "refunded", "error")):
            oid = self.native(status, order_id=f"state-{i}")
            self.assertFalse(self.award("200", oid, channel="telegram"))
        self.assert_unpaid()

    def test_refunded_marker_excludes_completed_order(self):
        self.assertFalse(self.award("200", self.native(refunded_at="time"), channel="telegram"))
        self.assert_unpaid()

    def test_wrong_ledger_type_or_amount(self):
        self.assertFalse(self.award("200", self.native(tx_type="deposit"), channel="telegram"))
        self.assertFalse(self.award("200", self.native(order_id="wrong", tx_amount=1), channel="telegram"))
        self.assert_unpaid()

    def test_wrong_owner_or_missing_ledger(self):
        oid = self.native(owner="300")
        self.assertFalse(self.award("200", oid, channel="telegram"))
        self.assertFalse(self.award("200", self.native(order_id="no-ledger", transaction=False), channel="telegram"))
        self.assert_unpaid()

    def test_manual_external_sale_not_eligible(self):
        oid = self.website(is_off_bot=True, order_source="external_manual")
        self.assertFalse(self.award("200", oid, channel="website"))
        self.assert_unpaid()

    def test_transfer_requires_bound_telegram_identity(self):
        oid = self.website(method="instapay", transaction=False)
        self.assertFalse(self.award("200", oid, channel="website"))
        self.web[oid]["referral_customer_id"] = "300"
        self.assertFalse(self.award("200", oid, channel="website"))
        self.web[oid]["referral_customer_id"] = "200"
        self.assertTrue(self.award("200", oid, channel="website"))
        self.assert_paid_once(oid, "website")

    def test_transfer_pending_even_if_bound_never_rewarded(self):
        oid = self.website(method="vodafone", status="pending_verification", transaction=False,
                           referral_customer_id="200")
        self.assertFalse(self.award("200", oid, channel="website"))
        self.assert_unpaid()

    def test_no_self_or_circular_referral(self):
        oid = self.native()
        self.db["200"]["referred_by"] = "200"
        self.assertFalse(self.award("200", oid, channel="telegram"))
        self.db["200"]["referred_by"] = "100"
        self.db["100"]["referred_by"] = "200"
        self.assertFalse(self.award("200", oid, channel="telegram"))
        self.assert_unpaid()

    def test_failed_persistence_no_success_notice(self):
        self.namespace["save_db"] = lambda _: None
        self.assertFalse(self.award("200", self.native(), channel="telegram"))
        self.assert_unpaid()

    def test_provider_success_requires_delivery_for_noncanonical_status(self):
        oid = self.native("success")
        self.assertFalse(self.award("200", oid, channel="telegram"))
        self.orders["200"][0]["delivery"] = "fixture"
        self.assertTrue(self.award("200", oid, channel="telegram"))
        self.assert_paid_once(oid, "telegram")

    def test_native_completion_hooks_present(self):
        by_name = {n.name:n for n in BOT_AST.body if isinstance(n, ast.FunctionDef)}
        for name, expected in (("execute_mgstore_order", 2), ("_continue_mgstore_order_poll", 1),
                               ("fetch_order_delivery_cb", 1), ("admin_api_order_status", 1),
                               ("handle_web_wallet_confirm", 1), ("save_web_order", 1)):
            calls = [n for n in ast.walk(by_name[name]) if isinstance(n, ast.Call)
                     and isinstance(n.func, ast.Name) and n.func.id == "_award_referral_on_first_order"]
            self.assertEqual(len(calls), expected, name)

    def test_copy_in_both_languages(self):
        class Button:
            def __init__(self, text, **kw): self.text, self.kw = text, kw
        class Markup:
            def __init__(self, **kw): self.buttons = []
            def add(self, *buttons): self.buttons.extend(buttons); return self
        self.namespace.update(InlineKeyboardMarkup=Markup, InlineKeyboardButton=Button,
                              get_user=lambda uid: self.db[str(uid)], _BOT_UNAME_CACHE={"uname": "Example_bot"},
                              _get_required_group_url=lambda: "https://t.me/example")
        for lang, phrase in (("ar", "أول عملية شراء ناجحة"), ("en", "first successful purchase")):
            self.namespace["get_user_lang_curr"] = lambda _uid: (lang, "EGP")
            self.namespace["show_referral_panel"](100)
            self.assertIn(phrase, self.messages[-1][0][1])
            self.assertIn("5 EGP", self.messages[-1][0][1])
            self.assertEqual([b.kw.get("callback_data") for b in self.messages[-1][1]["reply_markup"].buttons],
                             [None, "ref_menu", "view_services"])


if __name__ == "__main__":
    unittest.main()
