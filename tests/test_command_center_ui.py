"""Verify the command center assets and data helpers without a server."""
from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "docs/admin.html").read_text(encoding="utf-8")
CSS = (ROOT / "ui/command-center.css").read_text(encoding="utf-8")
JS = (ROOT / "ui/command-center.js").read_text(encoding="utf-8")
NODE = shutil.which("node")


class Elements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if "data-cc-key" in attrs:
            self.links.append(attrs["data-cc-key"])


class CommandCenterTests(unittest.TestCase):
    def test_embedded_assets(self):
        self.assertIn('<style id="ccStyles">\n' + CSS + '\n</style>', HTML)
        self.assertIn('<script id="ccScript">\n' + JS + '\n</script>', HTML)
        self.assertIn('class="wrap saas-shell ss-v3-app"', HTML)

    def test_shell_and_navigation(self):
        page = Elements()
        page.feed(HTML)
        for key in ("ssV3Sidebar", "ssV3Top", "ssV3Overview", "ccMetrics", "ccChart", "ccOrders"):
            self.assertEqual(page.ids.count(key), 1, key)
        self.assertTrue({"master", "nora", "orders", "users", "finance", "settings"} <= set(page.links))
        self.assertEqual(len(page.links), len(set(page.links)))

    @unittest.skipUnless(NODE, "Node.js is required")
    def test_series_and_chart(self):
        harness = """
const assert=require('node:assert/strict');
const document={addEventListener(){},querySelector(){return null;}};
""" + JS + """
const today=new Date().toISOString().slice(0,10);
const buckets=ssV3Series([{date:today,total:25},{date:today,total:10}],7);
assert.equal(buckets.length,7);
assert.equal(buckets.reduce((a,b)=>a+b.value,0),35);
assert.equal(ssV3Series([],30).length,10);
assert.equal(ssV3Series([],365).length,12);
assert.match(ssV3Chart(buckets), /<svg/);
assert.doesNotMatch(ssV3Chart(ssV3Series([],7)), /NaN|Infinity/);
"""
        result = subprocess.run([NODE, "-"], input=harness, text=True, encoding="utf-8",
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
