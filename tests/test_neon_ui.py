"""Checks for the generated neon workspace and its data helpers."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "ui/neon.js").read_text(encoding="utf-8")
HTML = (ROOT / "docs/admin.html").read_text(encoding="utf-8")
NODE = shutil.which("node")


class NeonTests(unittest.TestCase):
    def test_assets(self):
        self.assertIn('<script id="neonScript">\n' + JS + '\n</script>', HTML)
        self.assertTrue((ROOT / "docs/world-map.svg").is_file())
        for name in ("ccMetrics", "ccChart", "neonOrderDonut", "neonWorld"):
            self.assertEqual(HTML.count('id="' + name + '"'), 1)

    @unittest.skipUnless(NODE, "Node.js is required")
    def test_data_helpers(self):
        harness = """
const assert=require('node:assert/strict');
const ccEl=()=>null;
let ssV3Render=()=>{}, ssV3Select=()=>{};
""" + JS + """
const today=new Date().toISOString().slice(0,10);
const bins=neonBuckets([{date:today,total:25},{date:today,total:15}],7);
assert.equal(bins.length,7);
assert.equal(bins.reduce((n,b)=>n+b.orders,0),2);
assert.equal(bins.reduce((n,b)=>n+b.revenue,0),40);
assert.match(neonSmooth([[0,1],[2,3]]),/^M0 1 C/);
assert.equal(neonNumber(null),'—');
assert.equal(neonSpark([0,0],'#fff'),'');
"""
        run = subprocess.run([NODE, "-"], input=harness, text=True,
                             encoding="utf-8", capture_output=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
