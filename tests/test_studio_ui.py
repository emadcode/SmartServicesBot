"""Checks for the studio assets and link parsing."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "docs/admin.html").read_text(encoding="utf-8")
CSS = (ROOT / "ui/studio.css").read_text(encoding="utf-8")
JS = (ROOT / "ui/studio.js").read_text(encoding="utf-8")
NODE = shutil.which("node")


class StudioTests(unittest.TestCase):
    def test_assets_embedded(self):
        neon = (ROOT / "ui/neon.css").read_text(encoding="utf-8")
        self.assertIn('<style id="neonStyles">\n' + neon + '\n</style>', HTML)
        self.assertIn('<script id="studioScript">\n' + JS + '\n</script>', HTML)

    @unittest.skipUnless(NODE, "Node.js is required")
    def test_links_and_charts(self):
        harness = """
const assert=require('node:assert/strict');
const window={addEventListener(){}};
const document={querySelector(){return null;}};
const ccEl=()=>null;
let ssV3Select=()=>{},ssV3Render=()=>{},ssNoraSuggestionsFor=()=>[],ssV3Data=null;
""" + JS + """
assert.deepEqual(studioParseLink('https://t.me/addemoji/ExamplePack'),{pack:'ExamplePack'});
assert.deepEqual(studioParseLink('tg://emoji?id=1234567890123456789'),{id:'1234567890123456789'});
assert.equal(studioParseLink('https://example.com/pack'),null);
const today=new Date().toISOString().slice(0,10);
const result=studioBuckets([{date:today,status:'completed'},{date:today,status:'pending'}],7);
assert.deepEqual(result.statuses,[1,0,1,0]);
assert.match(studioChart(result.buckets),/<svg/);
"""
        run = subprocess.run([NODE, "-"], input=harness, text=True, encoding="utf-8",
                             capture_output=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
