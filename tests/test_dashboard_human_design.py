"""Visual identity contract, readable status colors, and all navigation preserved."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / 'docs/assets/smart-saas.css').read_text()
PAGE = (ROOT / 'docs/admin.html').read_text()

def luminance(color):
    color = color.lstrip('#')
    rgb = [int(color[i:i+2],16)/255 for i in (0,2,4)]
    return sum(w * (c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4)
               for c,w in zip(rgb,(.2126,.7152,.0722)))

def contrast(a,b):
    x,y=sorted([luminance(a),luminance(b)])
    return (y+.05)/(x+.05)

class HumanDesignTests(unittest.TestCase):
    def test_text_contrast(self):
        light,dark = CSS.split('html[data-theme="dark"]',1)
        dark = dark.split('#ssThemeToggle',1)[0]
        pairs = [('ink','bg'),('ink','surface'),('ink-2','surface'),('muted','surface'),('muted','bg'),
                 ('accent','surface'),('on-fill','accent'),('warn','warn-soft'),('bad','bad-soft'),
                 ('ok','ok-soft'),('ink-2','warn-soft'),('accent','accent-soft')]
        for name,text in [('light',light),('dark',dark)]:
            tokens=dict(re.findall(r'--ss-([\w-]+):\s*(#[\da-fA-F]{6})(?=;)',text))
            if name=='light':tokens['on-fill']='#ffffff'
            for fg,bg in pairs:
                with self.subTest(mode=name,fg=fg,bg=bg):
                    self.assertGreaterEqual(contrast(tokens[fg],tokens[bg]),4.5)

    def test_priority_and_preservation(self):
        overview=PAGE.split('id="ssV3Overview"',1)[1].split('</main>',1)[0]
        self.assertLess(overview.index('id="ccMetrics"'),overview.index('id="ccOrders"'))
        # Graphite prioritizes real chart/transaction/review panels and keeps older details reachable.
        self.assertLess(overview.index('id="paOpsBoard"'),overview.index('id="paLiveDetails"'))
        self.assertLess(overview.index('id="ssV3Analytics"'),overview.index('id="paTransfers"'))
        self.assertLess(overview.index('id="paTransfers"'),overview.index('id="ccOrders"'))
        for id in ('paRevenue','paOrders','paReview','paReviewList','paHealthState','paLiveDetails','ssLiveView','ssPresence','ccChart'):
            self.assertEqual(overview.count('id="'+id+'"'),1,id)
        self.assertIn('id="gateKeyInput"',PAGE)
        self.assertIn('onclick="wsSignIn()"',PAGE)
        self.assertIn('await window.unlockWithGateKey()', (ROOT / 'docs/assets/workspace-system.js').read_text())
        self.assertIn('class="ws-auth-context"',PAGE)
        for id in ('ssEgyptSection','ssGovList','ssActList','neonPopular','ssExecKpis','neonOrderDonut'):
            self.assertIn('id="'+id+'"',overview)
        for name in ('deposits','payments','real_transfers','users','orders','finance','prices','nora'):
            self.assertIn('data-cc-key="'+name+'"',PAGE)
        self.assertNotIn('radial-gradient',CSS)
        self.assertIn('prefers-reduced-motion:reduce',CSS)

if __name__=='__main__':unittest.main()
