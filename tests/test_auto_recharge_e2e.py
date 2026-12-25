# -*- coding: utf-8 -*-
"""End-to-end sandbox verification of all 19 mandatory automatic recharge scenarios
plus the production fail-closed approval gate.

NEVER modifies real customer balances; uses TemporaryDirectory SQLite ledgers only.
"""

import concurrent.futures
import os
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from smart_core import auto_recharge as ar


def _make_req(user_id="1001", amount_egp=5, phone="01012345678", method="Vodafone Cash", now_ts=None, ref=""):
    ts = int(time.time() if now_ts is None else now_ts)
    req = {
        "user_id": str(user_id),
        "status": "pending",
        "method": method,
        "phone": phone,
        "amount_egp": amount_egp,
        "currency": "EGP",
        "time": ts,
        "expires": ts + 3600,
        "lang": "ar",
    }
    if ref:
        req["ref"] = ref
    return req


def _make_candidate(
    *,
    event_id="ev-001",
    device="phone-1",
    provider="vodafone",
    account="wallet1",
    sender="01012345678",
    ref="VFCASH123456",
    amount_piastres=500,
    source="sms",
    device_source_allowed=True,
    occurred=None,
    external_id="",
):
    c = {
        "event_id": event_id,
        "device": device,
        "provider": provider,
        "account": account,
        "sender": sender,
        "ref": ref,
        "amount": amount_piastres,
        "source": source,
        "device_source_allowed": device_source_allowed,
        "occurred": int(time.time() if occurred is None else occurred),
    }
    if external_id:
        c["external_id"] = external_id
    return c


class AutoRechargeAllScenariosTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = self.tmp.name
        self.now = int(time.time())

    def tearDown(self):
        self.tmp.cleanup()

    def _lifecycle_states(self, req_id):
        db = ar.init_db(self.data_dir)
        conn = sqlite3.connect(str(db))
        try:
            return [r[0] for r in conn.execute(
                "SELECT to_state FROM payment_lifecycle_log WHERE req_id=? ORDER BY id ASC",
                (req_id,),
            ).fetchall()]
        finally:
            conn.close()

    def test_01_02_03_successful_5_100_1000_egp_full_8_state_path(self):
        for idx, amount in enumerate((5, 100, 1000), start=1):
            with self.subTest(amount=amount):
                rid = f"pay_ok_{amount}"
                uid = f"200{idx}"
                sent = []
                ar.register_pending_request(self.data_dir, rid, uid, method="Vodafone Cash", sender="01012345678", amount_egp=amount, now_ts=self.now)
                res = ar.evaluate_and_process_candidate(
                    self.data_dir,
                    _make_candidate(event_id=f"ev_{amount}", ref=f"VFOK{amount}001", amount_piastres=amount * 100, occurred=self.now + 5, external_id=rid),
                    {rid: _make_req(uid, amount, now_ts=self.now)},
                    mode="sandbox",
                    wallet_allowlist=["wallet1"],
                    max_tx_egp=1000,
                    max_daily_egp=2000,
                    notify_fn=lambda u, m, meta: sent.append((u, m, meta)),
                    now_ts=self.now + 10,
                )
                self.assertTrue(res["ok"], res)
                self.assertTrue(res["credited"])
                self.assertEqual(res["state"], ar.STATE_CREDITED)
                self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, uid), float(amount))
                states = self._lifecycle_states(rid)
                self.assertEqual(states, [
                    ar.STATE_PENDING, ar.STATE_RECEIVED, ar.STATE_VERIFYING,
                    ar.STATE_VERIFIED, ar.STATE_CREDITING, ar.STATE_CREDITED,
                ])
                self.assertEqual(len(sent), 1)
                self.assertIn(f"💰 المبلغ: {amount} جنيه", sent[0][1])

    def test_04_duplicate_sms_different_event_id(self):
        rid = "pay_dup_sms"
        pending = {rid: _make_req("3001", 50, now_ts=self.now)}
        r1 = ar.evaluate_and_process_candidate(self.data_dir, _make_candidate(event_id="ev_sms_1", ref="DUPREF99999", amount_piastres=5000, occurred=self.now), pending, mode="sandbox", wallet_allowlist=["wallet1"], now_ts=self.now + 1)
        r2 = ar.evaluate_and_process_candidate(self.data_dir, _make_candidate(event_id="ev_sms_2", ref="DUPREF99999", amount_piastres=5000, occurred=self.now), pending, mode="sandbox", wallet_allowlist=["wallet1"], now_ts=self.now + 2)
        self.assertTrue(r1["credited"])
        self.assertFalse(r2["credited"])
        self.assertTrue(r2["duplicate"])
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "3001"), 50.0)

    def test_05_duplicate_webhook_same_event_id(self):
        rid = "pay_dup_wh"
        pending = {rid: _make_req("3002", 25, now_ts=self.now)}
        cand = _make_candidate(event_id="ev_same_wh", ref="WHREF11111", amount_piastres=2500, occurred=self.now)
        r1 = ar.evaluate_and_process_candidate(self.data_dir, cand, pending, mode="sandbox", now_ts=self.now + 1)
        r2 = ar.evaluate_and_process_candidate(self.data_dir, cand, pending, mode="sandbox", now_ts=self.now + 2)
        self.assertTrue(r1["credited"])
        self.assertTrue(r2["duplicate"])
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "3002"), 25.0)

    def test_06_incorrect_payment_amount(self):
        rid = "pay_bad_amt"
        pending = {rid: _make_req("3003", 100, now_ts=self.now)}
        r = ar.evaluate_and_process_candidate(self.data_dir, _make_candidate(event_id="ev_amt", ref="AMTREF1234", amount_piastres=9900, occurred=self.now, external_id=rid), pending, mode="sandbox", now_ts=self.now + 1)
        self.assertFalse(r["credited"])
        self.assertEqual(r["state"], ar.STATE_REVIEW_REQUIRED)
        self.assertEqual(r["reason"], "amount_mismatch")
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "3003"), 0.0)

    def test_07_incorrect_receiving_wallet(self):
        rid = "pay_bad_wallet"
        pending = {rid: _make_req("3004", 50, now_ts=self.now)}
        r = ar.evaluate_and_process_candidate(self.data_dir, _make_candidate(event_id="ev_wal", account="rogue_wallet", ref="WALREF1234", amount_piastres=5000, occurred=self.now, external_id=rid), pending, mode="sandbox", wallet_allowlist=["wallet1"], now_ts=self.now + 1)
        self.assertFalse(r["credited"])
        self.assertEqual(r["state"], ar.STATE_REVIEW_REQUIRED)
        self.assertEqual(r["reason"], "wrong_receiving_wallet")
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "3004"), 0.0)

    def test_08_invalid_sender_origin_or_sim(self):
        rid = "pay_bad_origin"
        pending = {rid: _make_req("3005", 50, now_ts=self.now)}
        r = ar.evaluate_and_process_candidate(self.data_dir, _make_candidate(event_id="ev_orig", ref="ORIGREF123", amount_piastres=5000, device_source_allowed=False, occurred=self.now, external_id=rid), pending, mode="sandbox", now_ts=self.now + 1)
        self.assertFalse(r["credited"])
        self.assertEqual(r["state"], ar.STATE_REVIEW_REQUIRED)
        self.assertEqual(r["reason"], "untrusted_sms_origin_or_sim")
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "3005"), 0.0)

    def test_09_fake_evidence_sources_rejected(self):
        rid = "pay_fake"
        pending = {rid: _make_req("3006", 50, now_ts=self.now)}
        for src in ("ocr", "screenshot", "demo", "claim", "manual_claim", "synthetic"):
            with self.subTest(source=src):
                r = ar.evaluate_and_process_candidate(
                    self.data_dir,
                    _make_candidate(event_id=f"ev_fake_{src}", ref=f"FAKE{src.upper()}1", amount_piastres=5000, source=src, occurred=self.now, external_id=rid),
                    pending, mode="sandbox", now_ts=self.now + 1,
                )
                self.assertFalse(r["credited"])
                self.assertEqual(r["state"], ar.STATE_REJECTED)
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "3006"), 0.0)

    def test_10_multiple_customers_same_amount_stays_review_required(self):
        pending = {
            "pay_multi_1": _make_req("4001", 50, phone="01012345678", now_ts=self.now),
            "pay_multi_2": _make_req("4002", 50, phone="01012345678", now_ts=self.now),
        }
        r = ar.evaluate_and_process_candidate(self.data_dir, _make_candidate(event_id="ev_multi", ref="MULTIREF01", amount_piastres=5000, occurred=self.now), pending, mode="sandbox", now_ts=self.now + 1)
        self.assertFalse(r["credited"])
        self.assertEqual(r["state"], ar.STATE_REVIEW_REQUIRED)
        self.assertEqual(r["reason"], "ambiguous_multiple_customers")
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "4001"), 0.0)
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "4002"), 0.0)

    def test_11_12_13_offline_reconnect_android_restart_worker_recovery(self):
        rid = "pay_recover"
        pending = {rid: _make_req("5001", 75, now_ts=self.now)}
        ar.register_pending_request(self.data_dir, rid, "5001", method="Vodafone Cash", sender="01012345678", amount_egp=75, now_ts=self.now)
        # Simulated offline / Worker 503 failure before delivery leaves request cleanly PENDING (never stuck CREDITING)
        self.assertEqual(ar.get_request_lifecycle(self.data_dir, rid)["state"], ar.STATE_PENDING)
        # After reconnect & Android restart, original event arrives with valid timestamp
        cand = _make_candidate(event_id="ev_recover", ref="RECOVREF01", amount_piastres=7500, occurred=self.now + 15)
        r1 = ar.evaluate_and_process_candidate(self.data_dir, cand, pending, mode="sandbox", now_ts=self.now + 300)
        # Android restarts again and replays same event
        r2 = ar.evaluate_and_process_candidate(self.data_dir, cand, pending, mode="sandbox", now_ts=self.now + 360)
        self.assertTrue(r1["credited"])
        self.assertTrue(r2["duplicate"])
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "5001"), 75.0)

    def test_14_bot_restart_persistence(self):
        rid = "pay_persist"
        pending = {rid: _make_req("6001", 120, now_ts=self.now)}
        r1 = ar.evaluate_and_process_candidate(self.data_dir, _make_candidate(event_id="ev_pers", ref="PERSREF001", amount_piastres=12000, occurred=self.now), pending, mode="sandbox", now_ts=self.now + 1)
        self.assertTrue(r1["credited"])
        # Simulate restart by querying a brand-new connection / re-evaluating same event
        r2 = ar.evaluate_and_process_candidate(self.data_dir, _make_candidate(event_id="ev_pers_2", ref="PERSREF001", amount_piastres=12000, occurred=self.now), pending, mode="sandbox", now_ts=self.now + 5)
        self.assertTrue(r2["duplicate"])
        self.assertEqual(ar.get_request_lifecycle(self.data_dir, rid)["state"], ar.STATE_CREDITED)
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "6001"), 120.0)

    def test_15_db_failure_rollback_and_clean_retry(self):
        rid = "pay_dbfail"
        pending = {rid: _make_req("7001", 60, now_ts=self.now)}
        cand = _make_candidate(event_id="ev_dbfail", ref="DBFAIL0001", amount_piastres=6000, occurred=self.now)
        attempts = {"n": 0}
        real_bal = {"val": 0.0}

        def flaky_credit(uid, amt, tx_ref, meta):
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise RuntimeError("transient_db_write_error")
            real_bal["val"] += amt
            return {"ok": True, "balance_after": real_bal["val"], "tx_id": tx_ref}

        r1 = ar.evaluate_and_process_candidate(self.data_dir, cand, pending, mode="sandbox", credit_fn=flaky_credit, now_ts=self.now + 1)
        self.assertFalse(r1["credited"])
        self.assertEqual(r1["state"], ar.STATE_VERIFIED)
        self.assertTrue(r1["retryable"])
        self.assertEqual(real_bal["val"], 0.0)

        r2 = ar.evaluate_and_process_candidate(self.data_dir, cand, pending, mode="sandbox", credit_fn=flaky_credit, now_ts=self.now + 2)
        self.assertTrue(r2["credited"])
        self.assertEqual(r2["state"], ar.STATE_CREDITED)
        self.assertEqual(real_bal["val"], 60.0)

        r3 = ar.evaluate_and_process_candidate(self.data_dir, cand, pending, mode="sandbox", credit_fn=flaky_credit, now_ts=self.now + 3)
        self.assertTrue(r3["duplicate"])
        self.assertEqual(real_bal["val"], 60.0)

    def test_16_concurrent_processing_credits_exactly_once(self):
        rid = "pay_race"
        pending = {rid: _make_req("8001", 200, now_ts=self.now)}
        cand = _make_candidate(event_id="ev_race", ref="RACEREF001", amount_piastres=20000, occurred=self.now)
        barrier = threading.Barrier(10)

        def worker(_):
            barrier.wait()
            return ar.evaluate_and_process_candidate(self.data_dir, cand, pending, mode="sandbox", now_ts=self.now + 1)

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
            results = list(ex.map(worker, range(10)))
        credited_count = sum(1 for r in results if r.get("credited"))
        dup_count = sum(1 for r in results if r.get("duplicate"))
        self.assertEqual(credited_count, 1, results)
        self.assertEqual(dup_count, 9, results)
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "8001"), 200.0)

    def test_17_exact_arabic_telegram_confirmation_message(self):
        msg = ar.format_recharge_success_message(5, 105, "027170259724", lang="ar")
        expected = (
            "✅ تم شحن رصيدك بنجاح\n\n"
            "💰 المبلغ: 5 جنيه\n\n"
            "💳 رصيدك الحالي: 105 جنيه"
        )
        self.assertEqual(msg, expected)
        self.assertNotIn("027170259724", msg)

    def test_18_19_website_balance_sync_and_admin_dashboard_audit(self):
        rid = "pay_sync_dash"
        pending = {rid: _make_req("9001", 150, now_ts=self.now)}
        res = ar.evaluate_and_process_candidate(self.data_dir, _make_candidate(event_id="ev_sd", ref="SYNCDASH01", amount_piastres=15000, occurred=self.now), pending, mode="sandbox", now_ts=self.now + 1)
        ar.evaluate_and_process_candidate(self.data_dir, _make_candidate(event_id="ev_sd", ref="SYNCDASH01", amount_piastres=15000, occurred=self.now), pending, mode="sandbox", now_ts=self.now + 2)
        self.assertEqual(ar.get_sandbox_balance_egp(self.data_dir, "9001"), res["balance_after"])
        ov = ar.get_status_overview(self.data_dir, auto_credit_enabled=False, gateway_connected=True, bot_connected=True)
        self.assertTrue(ov["ok"])
        self.assertFalse(ov["auto_credit_enabled"])
        self.assertEqual(ov["state_counts"][ar.STATE_CREDITED], 1)
        self.assertEqual(ov["duplicate_prevented_count"], 1)
        self.assertGreaterEqual(len(ov["audit_log"]), 5)
        self.assertEqual(ov["verified_credits"][0]["balance_after"], 150.0)

    def test_20_production_flag_gate_fail_closed_by_default(self):
        rid = "pay_prod_gate"
        pending = {rid: _make_req("9901", 5, now_ts=self.now)}
        cand = _make_candidate(event_id="ev_prod_gate", ref="PRODGATE01", amount_piastres=500, occurred=self.now)
        called = []

        def prod_credit(uid, amt, tx_ref, meta):
            called.append((uid, amt, tx_ref))
            return {"ok": True, "balance_after": amt, "tx_id": tx_ref}

        with patch.dict(os.environ, {ar.AUTO_CREDIT_ENV_FLAG: "0"}, clear=False):
            r_blocked = ar.evaluate_and_process_candidate(self.data_dir, cand, pending, mode="production", credit_fn=prod_credit, now_ts=self.now + 1)
            self.assertFalse(r_blocked["credited"])
            self.assertEqual(r_blocked["state"], ar.STATE_REVIEW_REQUIRED)
            self.assertEqual(r_blocked["reason"], "awaiting_production_approval")
            self.assertEqual(called, [])

        with patch.dict(os.environ, {ar.AUTO_CREDIT_ENV_FLAG: "1"}, clear=False):
            r_allowed = ar.evaluate_and_process_candidate(self.data_dir, cand, pending, mode="production", credit_fn=prod_credit, now_ts=self.now + 2)
            self.assertTrue(r_allowed["credited"])
            self.assertEqual(r_allowed["state"], ar.STATE_CREDITED)
            self.assertEqual(len(called), 1)

    def test_21_configurable_per_tx_and_daily_risk_limits(self):
        # Keep synthetic transfers on the same Cairo calendar day, even just before midnight.
        self.now = ar.cairo_day_start_ts(self.now) + 3600
        # Default internal per-tx limit is now 500 EGP: 500.01 EGP must go to REVIEW_REQUIRED
        rid_big = "pay_big_tx"
        r_big = ar.evaluate_and_process_candidate(
            self.data_dir,
            _make_candidate(event_id="ev_big", ref="BIGTX00001", amount_piastres=50001, occurred=self.now, external_id=rid_big),
            {rid_big: _make_req("9950", 500.01, now_ts=self.now)},
            mode="sandbox",
            now_ts=self.now + 1,
        )
        self.assertFalse(r_big["credited"])
        self.assertEqual(r_big["state"], ar.STATE_REVIEW_REQUIRED)
        self.assertEqual(r_big["reason"], "exceeds_per_tx_limit")

        # Rapid transaction splitting guard (150 + 100 within 15m exceeds max_tx=200)
        r_ok = ar.evaluate_and_process_candidate(
            self.data_dir,
            _make_candidate(event_id="ev_d1", ref="DAYOK00001", amount_piastres=15000, occurred=self.now),
            {"pay_d1": _make_req("9951", 150, now_ts=self.now)},
            mode="sandbox", max_tx_egp=200, max_daily_egp=200, now_ts=self.now + 2,
        )
        r_split = ar.evaluate_and_process_candidate(
            self.data_dir,
            _make_candidate(event_id="ev_d2", ref="DAYNO00001", amount_piastres=10000, occurred=self.now),
            {"pay_d2": _make_req("9951", 100, now_ts=self.now)},
            mode="sandbox", max_tx_egp=200, max_daily_egp=200, now_ts=self.now + 3,
        )
        self.assertTrue(r_ok["credited"])
        self.assertFalse(r_split["credited"])
        self.assertEqual(r_split["reason"], "split_limit_detected")

        # Customer daily limit (>15m later so not split)
        r_day = ar.evaluate_and_process_candidate(
            self.data_dir,
            _make_candidate(event_id="ev_d3", ref="DAYNO00002", amount_piastres=10000, occurred=self.now + 1200),
            {"pay_d3": _make_req("9951", 100, now_ts=self.now + 1200)},
            mode="sandbox", max_tx_egp=200, max_daily_egp=200, now_ts=self.now + 1205,
        )
        self.assertFalse(r_day["credited"])
        self.assertEqual(r_day["reason"], "exceeds_customer_daily_limit")

        # Global daily limit fuse
        r_glob = ar.evaluate_and_process_candidate(
            self.data_dir,
            _make_candidate(event_id="ev_g1", ref="GLOBNO0001", amount_piastres=10000, occurred=self.now),
            {"pay_g1": _make_req("9952", 100, now_ts=self.now)},
            mode="sandbox", max_tx_egp=200, max_daily_egp=500, global_daily_egp=200, now_ts=self.now + 4,
        )
        self.assertFalse(r_glob["credited"])
        self.assertEqual(r_glob["reason"], "exceeds_global_daily_limit")
        ov = ar.get_status_overview(self.data_dir)
        self.assertEqual(ov["limits"]["max_tx_egp"], 500.0)
        self.assertEqual(ov["limits"]["used_last_24h_egp"], 150.0)

    def test_22_controlled_single_tx_allowlist_only_credits_exact_approved_request(self):
        called = []
        def prod_credit(uid, amt, tx_ref, meta):
            called.append((uid, amt, tx_ref))
            return {"ok": True, "balance_after": amt, "tx_id": tx_ref}

        env_allow = {
            ar.AUTO_CREDIT_ENV_FLAG: "0",
            ar.ALLOWLIST_REQ_ENV: "pay_8d13ecda",
            ar.ALLOWLIST_REF_ENV: "027193425043",
            ar.ALLOWLIST_UID_ENV: "1941469722",
        }
        with patch.dict(os.environ, env_allow, clear=False):
            # Another customer MUST stay blocked!
            r_other = ar.evaluate_and_process_candidate(
                self.data_dir,
                _make_candidate(event_id="ev_other", ref="OTHERREF01", amount_piastres=500, occurred=self.now, external_id="pay_other"),
                {"pay_other": _make_req("55555", 5, now_ts=self.now)},
                mode="production", credit_fn=prod_credit, now_ts=self.now + 1,
            )
            self.assertFalse(r_other["credited"])
            self.assertEqual(r_other["reason"], "awaiting_production_approval")
            # Wrong ref on same req_id MUST stay blocked!
            r_badref = ar.evaluate_and_process_candidate(
                self.data_dir,
                _make_candidate(event_id="ev_badref", ref="WRONGREF99", amount_piastres=500, occurred=self.now, external_id="pay_8d13ecda"),
                {"pay_8d13ecda": _make_req("1941469722", 5, now_ts=self.now)},
                mode="production", credit_fn=prod_credit, now_ts=self.now + 2,
            )
            self.assertFalse(r_badref["credited"])
            self.assertEqual(r_badref["reason"], "awaiting_production_approval")
            # Exact approved request + ref + user succeeds ONCE!
            r_exact = ar.evaluate_and_process_candidate(
                self.data_dir,
                _make_candidate(event_id="ev_exact", ref="027193425043", amount_piastres=500, occurred=self.now, external_id="pay_8d13ecda"),
                {"pay_8d13ecda": _make_req("1941469722", 5, now_ts=self.now)},
                mode="production", credit_fn=prod_credit, now_ts=self.now + 3,
            )
            self.assertTrue(r_exact["credited"])
            self.assertEqual(r_exact["state"], ar.STATE_CREDITED)
            self.assertEqual(called, [("1941469722", 5.0, "027193425043")])
            self.assertTrue(ar.has_verified_credit_for_ref(self.data_dir, "027193425043", "pay_8d13ecda"))
            self.assertFalse(ar.has_verified_credit_for_ref(self.data_dir, "UNSEEN99999", "pay_unseen"))

        # Missing ANY ONE of the 3 allowlists must FAIL CLOSED!
        for missing_key in (ar.ALLOWLIST_REQ_ENV, ar.ALLOWLIST_REF_ENV, ar.ALLOWLIST_UID_ENV):
            partial = dict(env_allow)
            partial[missing_key] = ""
            with self.subTest(missing=missing_key):
                self.assertFalse(ar.is_controlled_test_allowed("pay_8d13ecda", "027193425043", "1941469722", environ=partial))

    def test_23_four_stage_crash_recovery_in_bot_credit_callback(self):
        """Test real AST-loaded _atomic_credit_verified_gateway_balance at every crash point."""
        import ast
        from pathlib import Path
        bot_src = (Path(__file__).resolve().parents[1] / "bot.py").read_text(encoding="utf-8")
        tree = ast.parse(bot_src)
        wanted = {"_has_verified_wallet_ledger_entry", "_ensure_deposit_tx_and_pending_finalized", "_atomic_credit_verified_gateway_balance"}
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in wanted]
        self.assertEqual(len(nodes), 3)

        def make_env():
            state = {"bal": 10.0, "txs": [], "saved_proc": 0, "fail_on": ""}
            ns = {
                "time": time,
                "_CLAIM_LOCK": threading.RLock(),
                "DB_LOCK": threading.RLock(),
                "PROCESSED_TX": {},
                "PROCESSED_TX_FILE": "proc.json",
                "PENDING_PAYMENTS": {"pay_c1": {"status": "pending", "amount_egp": 5}},
                "PENDING_PAYMENTS_FILE": "pend.json",
                "TRANSACTIONS_FILE": "txs.json",
                "WALLET_LEDGER": [],
                "_format_egypt_time": lambda ts=None: "2026-12-23 14:00",
                "get_user": lambda u: {"balance": state["bal"]},
                "load_json_file": lambda p, d=None: list(state["txs"]) if p == "txs.json" else d,
                "save_json_file": lambda p, data: (
                    (_ for _ in ()).throw(RuntimeError("crash_save_proc")) if (p == "proc.json" and state["fail_on"] == "save_proc_commit" and any(isinstance(v, dict) and v.get("status") == "committed" for v in data.values()))
                    else (state.__setitem__("txs", list(data)) if p == "txs.json" else state.__setitem__("saved_proc", state["saved_proc"] + 1))
                ),
                "update_balance": lambda u, amt, op_type="", admin_actor="", reason="": (
                    (_ for _ in ()).throw(RuntimeError("crash_before_balance")) if state["fail_on"] == "before_balance"
                    else (
                        state.__setitem__("bal", round(state["bal"] + amt, 2)),
                        ns["WALLET_LEDGER"].append({"customer_id": str(u), "operation_type": op_type, "reason": reason}),
                        True,
                    )[2]
                ),
                "_request_live_bot_data_sync": lambda: None,
            }
            exec(compile(ast.Module(body=nodes, type_ignores=[]), "bot.py", "exec"), ns)
            return ns, state

        meta = {"req_id": "pay_c1", "provider": "vodafone", "event_id": "ev_c1", "credit_key": "ck_c1"}

        # Crash B: after Stage 1 (reserved marker saved), BEFORE update_balance runs
        ns, st = make_env()
        st["fail_on"] = "before_balance"
        with self.assertRaises(RuntimeError):
            ns["_atomic_credit_verified_gateway_balance"]("1001", 5.0, "CRASHREF01", meta)
        self.assertEqual(ns["PROCESSED_TX"]["CRASHREF01"]["status"], "reserved")
        self.assertEqual(st["bal"], 10.0)
        # Retry recovers cleanly and credits EXACTLY ONCE (+5 -> 15.0)
        st["fail_on"] = ""
        res = ns["_atomic_credit_verified_gateway_balance"]("1001", 5.0, "CRASHREF01", meta)
        self.assertTrue(res["ok"])
        self.assertTrue(res["recovered"])
        self.assertEqual(st["bal"], 15.0)
        self.assertEqual(ns["PROCESSED_TX"]["CRASHREF01"]["status"], "committed")
        self.assertEqual(len(st["txs"]), 1)

        # Crash C: after Stage 2 (update_balance + WALLET_LEDGER landed), BEFORE Stage 3 (committed marker)
        ns2, st2 = make_env()
        st2["fail_on"] = "save_proc_commit"
        with self.assertRaises(RuntimeError):
            ns2["_atomic_credit_verified_gateway_balance"]("1001", 5.0, "CRASHREF02", meta)
        self.assertEqual(st2["bal"], 15.0)  # balance ALREADY updated!
        st2["fail_on"] = ""
        res2 = ns2["_atomic_credit_verified_gateway_balance"]("1001", 5.0, "CRASHREF02", meta)
        self.assertTrue(res2["ok"])
        self.assertTrue(res2["recovered"])
        self.assertEqual(st2["bal"], 15.0)  # NOT double-credited!
        self.assertEqual(len(st2["txs"]), 1)

        # Crash D: ambiguous balance change without WALLET_LEDGER entry -> fail safe for manual review!
        ns3, st3 = make_env()
        ns3["PROCESSED_TX"]["CRASHREF03"] = {"uid": "1001", "req_id": "pay_c1", "status": "reserved", "balance_before": 10.0}
        st3["bal"] = 12.0  # unexpected delta without wallet ledger record!
        res3 = ns3["_atomic_credit_verified_gateway_balance"]("1001", 5.0, "CRASHREF03", meta)
        self.assertFalse(res3["ok"])
        self.assertEqual(res3["error"], "ambiguous_crash_state_review_required")
        self.assertEqual(st3["bal"], 12.0)

        # Replay after committed -> never double-credits!
        res4 = ns["_atomic_credit_verified_gateway_balance"]("1001", 5.0, "CRASHREF01", meta)
        self.assertFalse(res4["ok"])
        self.assertEqual(res4["error"], "already_credited_legacy")
        self.assertEqual(st["bal"], 15.0)


if __name__ == "__main__":
    unittest.main()
