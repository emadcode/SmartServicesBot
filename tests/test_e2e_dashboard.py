"""Safe isolated tests for confirmed-location Egypt governorate analytics (zero IP guessing)."""
import unittest
from smart_core import geo


class ConfirmedGovernorateAnalyticsTests(unittest.TestCase):
    def test_resolve_confirmed_governorate_never_guesses_from_ip(self):
        # Order carrying ONLY IP telemetry must return None
        ip_only = {
            "order_id": "ORD-IP-1",
            "geo": {"country": "EG", "city": "Alexandria", "lat": 31.2, "lng": 29.9},
        }
        self.assertIsNone(geo.resolve_confirmed_governorate(ip_only))

        # Confirmed code or Arabic/English name resolves cleanly
        self.assertEqual(geo.resolve_confirmed_governorate({"governorate_code": "CAI"})["code"], "CAI")
        self.assertEqual(geo.resolve_confirmed_governorate({"governorate": "الإسكندرية"})["code"], "ALX")
        self.assertEqual(geo.resolve_confirmed_governorate({"shipping_address": "6th of October, Giza"})["code"], "GIZ")
        self.assertEqual(geo.resolve_confirmed_governorate("المنصورة")["code"], "DKH")

    def test_governorate_analytics_all_27_unknown_bucket_and_filters(self):
        orders = [
            {
                "order_id": "O-1",
                "user_id": "u1",
                "governorate_code": "CAI",
                "source": "website",
                "status": "completed",
                "total": 200.0,
                "items_summary": "ChatGPT Plus",
                "date": "2026-12-20 10:00:00",
            },
            {
                "order_id": "O-2",
                "user_id": "u2",
                "governorate": "الجيزة",
                "source": "bot",
                "status": "completed",
                "total": 300.0,
                "items_summary": "Canva Pro",
                "date": "2026-12-20 12:00:00",
            },
            # Duplicate order_id must NOT be double-counted
            {
                "order_id": "O-2",
                "user_id": "u2",
                "governorate": "الجيزة",
                "source": "website",
                "status": "completed",
                "total": 300.0,
                "items_summary": "Canva Pro",
                "date": "2026-12-20 12:00:00",
            },
            # Order WITHOUT confirmed governorate (even with IP geo!) goes to unknown
            {
                "order_id": "O-3",
                "user_id": "u3",
                "geo": {"country": "EG", "city": "Alexandria", "lat": 31.2, "lng": 29.9},
                "source": "website",
                "status": "pending_verification",
                "total": 100.0,
                "items_summary": "CapCut Pro",
                "date": "2026-12-20 14:00:00",
            },
            # Cancelled order excluded from revenue, counted in cancelled_orders
            {
                "order_id": "O-4",
                "user_id": "u1",
                "governorate_code": "CAI",
                "source": "website",
                "status": "cancelled",
                "total": 500.0,
                "items_summary": "ChatGPT Plus",
                "date": "2026-12-19 09:00:00",
            },
        ]

        res = geo.governorate_analytics(orders)
        self.assertEqual(len(res["governorates"]), 27)
        self.assertEqual(res["attribution_policy"], "confirmed_order_address_only")
        self.assertEqual(res["totals"]["orders"], 4)
        self.assertEqual(res["totals"]["located_orders"], 3)
        self.assertEqual(res["totals"]["unknown_orders"], 1)
        self.assertEqual(res["totals"]["revenue"], 600.0)
        self.assertEqual(res["totals"]["cancelled_orders"], 1)
        self.assertEqual(res["totals"]["website_orders"], 3)
        self.assertEqual(res["totals"]["bot_orders"], 1)

        by_code = {g["code"]: g for g in res["governorates"]}
        self.assertEqual(by_code["CAI"]["orders"], 2)
        self.assertEqual(by_code["CAI"]["completed_orders"], 1)
        self.assertEqual(by_code["CAI"]["cancelled_orders"], 1)
        self.assertEqual(by_code["CAI"]["revenue"], 200.0)
        self.assertEqual(by_code["GIZ"]["revenue"], 300.0)
        self.assertEqual(by_code["ALX"]["orders"], 0)  # IP city MUST NOT be guessed!
        self.assertEqual(res["unknown"]["orders"], 1)
        self.assertEqual(res["unknown"]["revenue"], 100.0)

        # Source + status filter
        filt = geo.governorate_analytics(orders, source="website", status="completed")
        self.assertEqual(filt["totals"]["orders"], 1)
        self.assertEqual(filt["totals"]["revenue"], 200.0)

        # Date filter
        dfilt = geo.governorate_analytics(orders, date_from="2026-12-20")
        self.assertEqual(dfilt["totals"]["orders"], 3)
        self.assertEqual(dfilt["totals"]["cancelled_orders"], 0)


class FlaskStagingE2ETests(unittest.TestCase):
    """End-to-end staging tests against real bot.py Flask routes in isolated memory/tempdir."""

    def test_visit_checkout_geo_and_status_flow(self):
        import os
        import tempfile
        from unittest import mock

        with tempfile.TemporaryDirectory(prefix="ssbot_e2e_") as tmp:
            os.environ.setdefault("DATA_DIR", tmp)
            os.environ.setdefault("BOT_TOKEN", "12345678:TEST_TOKEN_DO_NOT_USE")
            os.environ.setdefault("ADMIN_ID", "1941469722")
            os.environ.setdefault("PAYMENT_NUMBER", "01028835231")
            os.environ["START_BOT"] = "0"
            os.environ["SSBOT_DISABLE_AI_IMAGES"] = "1"
            os.environ["SSBOT_DISABLE_DOCS_POSTER_COPY"] = "1"
            import bot
            fake_web_orders = {}
            fake_user_orders = {}
            fake_srv = [
                {
                    "id": "svc_test_1",
                    "name": "Test AI Pro",
                    "selling_price": 150.0,
                    "price_egp": 150.0,
                    "available": True,
                }
            ]

            def _save_wo(oid, rec):
                fake_web_orders[str(oid)] = dict(rec)

            def _get_wo(oid):
                return fake_web_orders.get(str(oid))

            client = bot.app.test_client()

            with (
                mock.patch.object(bot, "DATA_DIR", tmp),
                mock.patch.object(bot, "WEB_ORDERS", fake_web_orders),
                mock.patch.object(bot, "USER_ORDERS", fake_user_orders),
                mock.patch.object(bot, "save_web_order", side_effect=_save_wo),
                mock.patch.object(bot, "get_web_order", side_effect=_get_wo),
                mock.patch.object(bot, "save_json_file"),
                mock.patch.object(bot, "get_available_services", return_value=fake_srv),
                mock.patch.object(bot, "_reconcile_delayed_payments"),
                mock.patch.object(bot, "_find_matching_unclaimed_tx", return_value=(None, None)),
                mock.patch.object(bot, "_request_live_bot_data_sync"),
                mock.patch.object(bot, "notify_admin"),
                mock.patch.object(bot.bot, "send_message"),
                mock.patch.object(bot, "_check_public_rate_limit", return_value=True),
                mock.patch.object(bot, "_SEC_RATE_LOCK"),
            ):
                # 1. Unauthenticated /admin/api/geo must be blocked (403)
                with mock.patch.object(bot, "_is_admin_web_authorized", return_value=False):
                    r_unauth = client.get("/admin/api/geo")
                    self.assertEqual(r_unauth.status_code, 403)

                # 2. Storefront visit records cleanly
                r_visit = client.post(
                    "/api/public/geo-visit",
                    json={},
                    headers={"CF-IPCountry": "EG", "CF-IPCity": "Alexandria", "CF-IPLatitude": "31.2", "CF-IPLongitude": "29.9"},
                )
                self.assertEqual(r_visit.status_code, 200)
                visit_ref = r_visit.get_json().get("visit")
                self.assertTrue(visit_ref)

                # 3. Missing-contact transfer order rejected (400)
                r_bad = client.post(
                    "/api/public/checkout",
                    json={
                        "items": [{"id": "svc_test_1", "quantity": 1}],
                        "payment_method": "vodafone",
                        "customer_name": "",
                        "sender_phone": "",
                    },
                )
                self.assertEqual(r_bad.status_code, 400)
                self.assertEqual(len(fake_web_orders), 0)

                # 4. Confirmed governorate order succeeds and normalizes CAI -> القاهرة
                r_ok = client.post(
                    "/api/public/checkout",
                    json={
                        "items": [{"id": "svc_test_1", "quantity": 1}],
                        "payment_method": "vodafone",
                        "customer_name": "Test Buyer",
                        "sender_phone": "01000000001",
                        "governorate": "CAI",
                        "visit_ref": visit_ref,
                    },
                    headers={"CF-IPCountry": "EG", "CF-IPCity": "Alexandria"},
                )
                self.assertEqual(r_ok.status_code, 200, r_ok.get_data(as_text=True))
                oid_cai = r_ok.get_json()["order_id"]
                self.assertEqual(fake_web_orders[oid_cai]["governorate_code"], "CAI")
                self.assertEqual(fake_web_orders[oid_cai]["governorate"], "القاهرة")

                # 5. Order WITHOUT confirmed governorate (even with CF-IPCity: Alexandria) stays unknown
                r_unk = client.post(
                    "/api/public/checkout",
                    json={
                        "items": [{"id": "svc_test_1", "quantity": 1}],
                        "payment_method": "instapay",
                        "customer_name": "No Gov Buyer",
                        "sender_phone": "01000000002",
                    },
                    headers={"CF-IPCountry": "EG", "CF-IPCity": "Alexandria"},
                )
                self.assertEqual(r_unk.status_code, 200)
                oid_unk = r_unk.get_json()["order_id"]
                self.assertEqual(fake_web_orders[oid_unk]["governorate_code"], "")

                # 6. Admin /admin/api/geo reports CAI=1, ALX=0, unknown=1 (zero IP guessing!)
                with mock.patch.object(bot, "_is_admin_web_authorized", return_value=True):
                    r_geo = client.get("/admin/api/geo")
                    self.assertEqual(r_geo.status_code, 200)
                    data = r_geo.get_json()
                    an = data["analytics"]
                    by_code = {g["code"]: g for g in an["governorates"]}
                    self.assertEqual(by_code["CAI"]["orders"], 1)
                    self.assertEqual(by_code["ALX"]["orders"], 0)
                    self.assertEqual(an["unknown"]["orders"], 1)
                    self.assertEqual(an["totals"]["orders"], 2)
                    self.assertEqual(an["totals"]["website_orders"], 2)

                    # 7. Transition CAI order to completed and verify filter matches authoritative server price
                    fake_web_orders[oid_cai]["status"] = "completed"
                    r_filt = client.get("/admin/api/geo?status=completed&source=website")
                    self.assertEqual(r_filt.status_code, 200)
                    fa = r_filt.get_json()["analytics"]
                    self.assertEqual(fa["totals"]["orders"], 1)
                    self.assertEqual(fa["totals"]["revenue"], float(fake_web_orders[oid_cai]["total_amount"]))
                    self.assertGreater(fa["totals"]["revenue"], 0.0)


if __name__ == "__main__":
    unittest.main()
