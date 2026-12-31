import unittest
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
from flask import Flask, jsonify
from service_merchandising import service_brand_key, completed_sales_counts


class StoreActivityTests(unittest.TestCase):
    def test_presence(self):
        app = Flask(__name__)
        visitors = {}
        scope = dict(app=app, jsonify=jsonify, DB_LOCK=RLock(),
                     _ACTIVE_BOT_VISITORS=visitors, time=SimpleNamespace(time=lambda: 1000),
                     _is_admin_web_authorized=lambda: False)
        source = Path("bot.py").read_text(encoding="utf-8")
        start = source.index("@app.route('/admin/api/bot-presence'")
        exec(source[start:source.index("@app.route(", start+1)], scope)
        client = app.test_client()
        url = "/admin/api/bot-presence"
        self.assertEqual(client.get(url).status_code, 403)
        scope["_is_admin_web_authorized"] = lambda: True
        self.assertEqual(client.get(url).json["active"], 0)
        visitors.update(bot_101=700, bot_102=699, bot_103=950, bot_104=1001, web_105=999)
        visitors["bot_103"] = 999
        result = client.get(url)
        self.assertEqual(result.json, {"active": 2, "window_seconds": 300, "as_of": 1000, "customers": [{"user_id": "103", "last_interaction_ts": 999}, {"user_id": "101", "last_interaction_ts": 700}]})
        self.assertEqual(result.headers["Cache-Control"], "no-store")
        scope["time"].time = lambda: 1300
        self.assertEqual(client.get(url).json["active"], 1)  # previously future timestamp now in window
        scope["time"].time = lambda: 1302
        self.assertEqual(client.get(url).json["active"], 0)
        visitors.update({f"bot_{i}": 1300 for i in range(1000, 1020)})
        self.assertEqual(client.get(url).json["active"], 20)
        self.assertEqual(len(client.get(url).json["customers"]), 12)
        scope["_is_admin_web_authorized"] = lambda: False
        self.assertNotIn("customers", client.get(url).json)
        self.assertEqual(client.get(url).headers["Cache-Control"],"no-store")

    def test_service_names(self):
        for name, expected in [("Proton VPN Plus", "proton vpn"), ("Canva Pro", "canva"),
                               ("ChatGPT API", "chatgpt api"), ("Codex API", "codex api")]:
            self.assertEqual(service_brand_key({"name": name, "category": "AI"}), expected)

    def test_sales(self):
        web = {"a": {"status": "completed", "items": [{"id": 1}, {"id": 1}, {"id": 2}]}}
        bot = {"u": [{"order_id": "a", "status": "completed", "service_id": 1},
                     {"status": "refunded", "service_id": 1}, {"status": "pending", "service_id": 2},
                     {"status": "completed", "service_id": 2}]}
        self.assertEqual(completed_sales_counts(bot, web), {"1": 2, "2": 2})
