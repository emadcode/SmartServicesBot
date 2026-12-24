# -*- coding: utf-8 -*-
"""Regression test for the real 5 EGP Vodafone Cash reference collision:
- Old historical event 027194160353 (consumed or outside window) must NEVER match new request pay_bb80560b.
- Fresh event 027206784148 arriving 6s before pay_bb80560b must match uniquely.
- Two fresh unconsumed 5 EGP events from same sender in the same window must report ambiguous=True.
"""

import tempfile
import time
import unittest

from smart_core import real_payments as rp


class ReferenceCollisionGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def _insert_event(self, ev_id, ref, sender, amount_p, occurred_at, provider="vodafone", account="wallet1"):
        conn = rp._connect(self.dir)
        try:
            conn.execute(
                """INSERT INTO real_observed_transfers
                   (event_id, device, provider, account, ref, sender, amount_piastres, source, sim, occurred_at, received_at, synced_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (ev_id, "phone-1", provider, account, ref, sender, amount_p, "sms", 1, int(occurred_at), int(occurred_at) + 5, int(occurred_at) + 5),
            )
            conn.commit()
        finally:
            conn.close()

    def test_historical_ref_never_matches_new_request(self):
        now_t = int(time.time())
        # Old transfer from 30 minutes ago (027194160353)
        self._insert_event("ev_old", "027194160353", "01285317443", 500, now_t - 1800)
        # Fresh transfer 6 seconds before request creation (027206784148)
        self._insert_event("ev_new", "027206784148", "01285317443", 500, now_t - 6)

        hint = rp.get_observed_match_hint(
            self.dir,
            sender="01285317443",
            ref="",
            amount_egp=5,
            req_created_at=now_t,
            req_expires_at=now_t + 3600,
            consumed_refs={"027194160353"},
        )
        self.assertIsNotNone(hint)
        self.assertEqual(hint["ref"], "027206784148")
        self.assertFalse(hint.get("ambiguous", False))
        self.assertFalse(hint["verified_financial_proof"])

    def test_two_fresh_same_sender_events_are_ambiguous(self):
        now_t = int(time.time())
        self._insert_event("ev_a", "027206784148", "01285317443", 500, now_t - 10)
        self._insert_event("ev_b", "027206789999", "01285317443", 500, now_t + 15)

        hint = rp.get_observed_match_hint(
            self.dir,
            sender="01285317443",
            ref="",
            amount_egp=5,
            req_created_at=now_t,
            req_expires_at=now_t + 3600,
        )
        self.assertIsNotNone(hint)
        self.assertTrue(hint.get("ambiguous"))
        self.assertEqual(hint.get("ref"), "")
        self.assertEqual(hint.get("ambiguous_count"), 2)

    def test_explicit_ref_never_falls_back_to_sender_only(self):
        now_t = int(time.time())
        self._insert_event("ev_other", "027194160353", "01285317443", 500, now_t - 5)

        hint = rp.get_observed_match_hint(
            self.dir,
            sender="01285317443",
            ref="027206784148",
            amount_egp=5,
            req_created_at=now_t,
            req_expires_at=now_t + 3600,
        )
        self.assertIsNone(hint)


if __name__ == "__main__":
    unittest.main()
