import ast
import copy
import pathlib
import unittest
from smart_core.payment_archive import classify_request, partition_requests, payment_summary, ARCHIVE_AGE_SECONDS

ROOT = pathlib.Path(__file__).resolve().parents[1]
NOW = 200000
OLD = NOW - ARCHIVE_AGE_SECONDS - 1

class TestArchive(unittest.TestCase):
    def test_pending_never_archived_or_cancelled(self):
        p = {
            "unknown": {"status":"pending","time":OLD},
            "proof": {"status":"pending","time":OLD,"photo_id":"fixture"},
            "manual": {"status":"pending","time":NOW,"amount":110,"silent_dashboard_review":True},
            "zero": {"status":"pending","time":OLD,"amount":0},
        }
        before = copy.deepcopy(p)
        result = partition_requests(p,NOW)
        self.assertEqual({k for k,_ in result["pending"]},set(p))
        self.assertFalse(result["archive"])
        self.assertEqual(before,p)

    def test_old_paid_view_and_ambiguous_history(self):
        p = {
            "paid": {"status":"approved","time":OLD,"photo_id":"fixture"},
            "recent": {"status":"completed_ai","time":NOW},
            "rejected": {"status":"rejected","time":OLD,"photo_id":"fixture"},
            "cancelled": {"status":"cancelled","time":OLD},
            "superseded": {"status":"superseded_by_receipt_photo","time":OLD,"img_hash":"fixture"},
            "unknown": {"status":"unknown","time":OLD},
        }
        before=copy.deepcopy(p)
        fmt=lambda k,v:{"req_id":k,"status":v["status"]}
        out=payment_summary(p,fmt,NOW,"archive")
        self.assertEqual(out["paid_count"],2)
        self.assertEqual(out["failed_count"],1)
        self.assertEqual(out["archived_count"],1)
        self.assertEqual(out["history_count"],4)
        self.assertEqual(out["cancelled_now"],0)
        self.assertEqual(out["unpaid_count"],0)
        self.assertEqual(out["rows"],[{"req_id":"paid","status":"approved"}])
        history=payment_summary(p,fmt,NOW,"history")
        self.assertEqual({x["req_id"] for x in history["rows"]},{"rejected","cancelled","superseded","unknown"})
        self.assertEqual(before,p)

    def test_all_counts_and_pagination(self):
        p={str(i):{"status":"approved","time":OLD-i} for i in range(82)}
        p["old_pending"]={"status":"pending","time":OLD-10000}
        out=payment_summary(p,lambda k,v:{"req_id":k},NOW,"archive",4)
        self.assertEqual(out["total_requests"],83)
        self.assertEqual(out["paid_count"],82)
        self.assertEqual(out["archived_count"],82)
        self.assertEqual(out["pending_count"],1)
        self.assertEqual(out["page_count"],4)
        self.assertEqual(len(out["rows"]),7)
        self.assertEqual(out["pending"][0]["req_id"],"old_pending")

    def test_invalid_time_stays_unarchived(self):
        for bad in ("x",float("nan"),None,NOW+1):
            self.assertEqual(classify_request({"status":"approved","time":bad},NOW),"paid")

    def test_route_and_ui_read_only(self):
        source=ast.parse((ROOT/"bot.py").read_text(encoding="utf8"))
        route=next(n for n in source.body if isinstance(n,ast.FunctionDef) and n.name=="admin_api_payments_ledger")
        code=ast.unparse(route)
        self.assertIn("_is_admin_web_authorized",code)
        self.assertIn("methods=['GET']",code)
        self.assertIn("private, no-store",code)
        summary=next(n for n in source.body if isinstance(n,ast.FunctionDef) and n.name=="_get_payments_ledger_summary")
        code=ast.unparse(summary)
        for bad in ("save_json_file","PROCESSED_TX","add_balance"):
            self.assertNotIn(bad,code)
        html=(ROOT/"docs/admin.html").read_text(encoding="utf8")
        self.assertIn("api('/admin/api/payments-ledger?view=",html)
        self.assertIn("read_only_archive",html)
        self.assertNotIn("لم يدفع بعد (معلق)",html)
        self.assertIn("line.textContent =",html)
