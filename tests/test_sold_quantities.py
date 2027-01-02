"""Regression tests for the public product card's recorded sales counter."""
import ast
import html
import os
from pathlib import Path
import re
from threading import RLock
from types import SimpleNamespace
import unittest

from service_merchandising import completed_sales_counts
from smart_core.service_details import build_details, stock_limit


class SoldQuantitiesTests(unittest.TestCase):
    def test_counts_each_unit_once_across_bot_web_and_manual(self):
        web = {
            "cart": {"status": "completed", "items": [
                {"id": "26", "quantity": 3}, {"id": "26", "qty": "2"},
                {"id": "other", "quantity": 4}]},
            "offbot": {"status": "completed", "quantity": 5, "items": [
                {"id": "26", "quantity": 5}]},
            "pending": {"status": "pending", "items": [{"id": "26", "quantity": 99}]},
            "returned": {"status": "refunded", "items": [{"id": "26", "quantity": 9}]},
        }
        bot = {"customer": [
            {"order_id": "cart", "status": "completed", "service_id": "26", "quantity": 3},
            {"order_id": "returned", "status": "completed", "service_id": "26", "quantity": 9},
            {"order_id": "bot-only", "status": "delivered", "service_id": "26"},
            {"order_id": "legacy", "status": "success", "product_id": "26", "qty": 2},
            {"order_id": "bot-cart", "status": "completed", "items": [
                {"service_id": "26", "quantity": 3}, {"product_id": "other", "quantity": 2}]},
            {"status": "failed", "service_id": "26", "quantity": 5},
        ]}
        self.assertEqual(completed_sales_counts(bot, web), {"26": 16, "other": 6})

    def test_legacy_missing_quantity_and_invalid_quantities(self):
        web = {
            "legacy": {"status": "completed", "service_id": "26"},
            "legacy-line": {"status": "completed", "quantity": 4, "items": [{"id": "26"}]},
            "invalid": {"status": "completed", "items": [
                {"id": "26", "quantity": 0}, {"id": "26", "quantity": -5},
                {"id": "26", "quantity": "oops"}, {"id": "26", "quantity": 1.5},
                {"id": "26", "quantity": True}, {"id": "26", "quantity": float("inf")},
            ]},
        }
        self.assertEqual(completed_sales_counts({}, web), {"26": 5})
        self.assertEqual(completed_sales_counts({}, {}), {})

    def test_duplicate_status_and_fallback(self):
        web = {
            "reversed": {"status": "completed", "items": [{"id": "26", "quantity": 8}]},
            "pending-mirror": {"status": "processing", "items": [{"id": "26", "quantity": 2}]},
            "missing-items": {"status": "completed"},
        }
        bot = {"u": [
            {"order_id": "reversed", "status": "cancelled", "service_id": "26"},
            {"order_id": "pending-mirror", "status": "completed", "items": [{"id": "other", "quantity": 2}]},
            {"order_id": "missing-items", "status": "completed", "service_id": "26"},
        ]}
        self.assertEqual(completed_sales_counts(bot, web), {"26": 1, "other": 2})


class Markup:
    def __init__(self, **kwargs):
        pass
    def add(self, *args):
        return self
    def row(self, *args):
        return self


class ProductCardTests(unittest.TestCase):
    def test_real_card_uses_local_units_in_both_languages_and_updates(self):
        # Execute the actual production card function without starting Telegram
        # or contacting providers. Capture the actual native rich-message table.
        source = ast.parse(Path("bot.py").read_text(encoding="utf-8"))
        nodes = [n for n in source.body if isinstance(n, ast.FunctionDef)
                 and n.name in {"_store_sales", "send_service_promo_view", "_service_detail_kind"}]
        sales = {"x": [{"order_id": f"o{i}", "status": "completed", "service_id": "26"}
                       for i in range(30)]}
        messages = []
        scope = dict(
            DB_LOCK=RLock(), USER_ORDERS=sales, WEB_ORDERS={},
            completed_sales_counts=completed_sales_counts,
            get_user_lang_curr=lambda _: (scope["lang"], "EGP"),
            _sanitize_provider_text=lambda x: x, calculate_service_price=lambda _: 480,
            get_effective_price_for_user=lambda *a, **k: 480,
            format_price=lambda *a: "480 EGP",
            _format_customer_service_description=lambda *a, **k: "",
            get_service_icon=lambda _: "", _service_availability=lambda _: "available",
            categorize_service=lambda _: ("chatgpt", "ChatGPT"),
            _infer_customer_category=lambda *a: "ChatGPT",
            _provider_delivery_label=lambda *a, **k: "instant",
            _extract_poster_meta=lambda _: ("", "", "", "", "", ""),
            _provider_duration_label=lambda *a, **k: "30 days",
            ADMIN_USERNAME="@owner", _BOT_UNAME_CACHE={}, _get_bot_style_cfg=lambda: {},
            _service_icon=lambda *a: None, _service_icon_identity=lambda *a: "chatgpt",
            _service_visual_fallback=lambda _: "🤖", InlineKeyboardMarkup=Markup,
            mk_inline_btn=lambda *a, **k: None, _service_tag=lambda _: "",
            tg_emoji=lambda k, fallback: fallback, ACTIVE_OFFERS={},
            safe_html=lambda x: html.escape(str(x)), re=re, os=os,
            _effect_kwargs_for=lambda *a: {}, SERVICE_OVERRIDES={}, POSTERS_DIR="/not-used",
            generate_service_poster_bytes=lambda *a, **k: None,
            get_service_logo_url=lambda _: None,
            stock_limit=stock_limit, build_details=build_details, BOT_TOKEN="test",
            _detail_ui_emoji_id=lambda _: None,
            _detail_markup=lambda *a, **k: Markup(),
            send_native_details=lambda token, chat, rich, mk, **kw: (messages.append(rich) or "accepted"),
            bot=SimpleNamespace(send_message=lambda chat, msg, **kw: messages.append(msg)),
        )
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "bot.py", "exec"), scope)
        service = {"id": "26", "name": "ChatGPT Plus", "stock": 1, "sold": 12,
                   "sales": 999, "sold_count": 999}
        def sold_value(label):
            table = next(b for b in messages[-1]["blocks"] if b["type"] == "table")
            for label_cell, value_cell in table["cells"]:
                text = label_cell["text"]
                if text == label or (isinstance(text, list) and text[-1] == label):
                    return value_cell["text"]
            self.fail(f"Missing sales row: {label}")
        for lang, label in (("ar", "تم بيع"), ("en", "Sold")):
            scope["lang"] = lang
            scope["send_service_promo_view"](1, service)
            self.assertEqual(sold_value(label), "30")
        sales["x"].append({"order_id": "new", "status": "completed",
                           "service_id": "26", "quantity": 3})
        scope["send_service_promo_view"](1, service)
        self.assertEqual(sold_value("Sold"), "33")
        scope["send_service_promo_view"](1, {"id": "new_product", "stock": 4, "sold": 999})
        self.assertEqual(sold_value("Sold"), "0")


if __name__ == "__main__":
    unittest.main()
