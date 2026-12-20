from pathlib import Path
import shutil
import subprocess
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "ui/neon-experience.js").read_text(encoding="utf-8")
NODE = shutil.which("node")


class ExperienceTests(unittest.TestCase):
    def test_assets_and_hooks(self):
        ET.parse(ROOT / "docs/nora-avatar.svg")
        html = (ROOT / "docs/admin.html").read_text(encoding="utf-8")
        self.assertIn('<script id="experienceScript">\n' + JS + '\n</script>', html)
        self.assertNotIn("if (m) toggleAiAssistantDrawer(true);", html)
        self.assertIn("if(spoken)window.deskHeard(spoken)", html)
        self.assertIn("Neon local command response", html)

    @unittest.skipUnless(NODE, "Node.js is required")
    def test_purchase_locations(self):
        helpers = JS[:JS.index("function experienceWorld")]
        program = helpers + """
const assert=require('node:assert/strict');
assert.equal(experienceCountry('eg'),'EG');
assert.equal(experienceCountry('غير معروف'),null);
const purchases=experiencePurchases({users:[{id:1,country_code:'EG'}],
 orders:[{order_id:'a',user_id:1,status:'completed',total:20},
         {order_id:'b',status:'completed'},{order_id:'c',status:'pending'}]});
assert.equal(purchases.length,2);
assert.equal(purchases[0].country,'EG');
assert.equal(purchases[1].country,null);
"""
        result = subprocess.run([NODE, "-"], input=program, text=True, encoding="utf-8",
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
