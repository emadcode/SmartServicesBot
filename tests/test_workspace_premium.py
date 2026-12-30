"""Static/contrast contracts for the real workspace, no browser or network."""
from html.parser import HTMLParser
from pathlib import Path
import re, unittest

ROOT=Path(__file__).resolve().parents[1]
PAGE=(ROOT/'docs/admin.html').read_text()
CSS=(ROOT/'docs/assets/workspace-system.css').read_text()
JS=(ROOT/'docs/assets/workspace-system.js').read_text()
NEXT_CSS=(ROOT/'docs/assets/next-console.css').read_text()
NEXT_JS=(ROOT/'docs/assets/next-console.js').read_text()
class LayoutParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.routes=set(); self.tabs=set();self.ids=[];self.bottom=[];self.scripts=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if 'id' in a:self.ids.append(a['id'])
        if a.get('id','').startswith('tab-') and 'section' in a.get('class','').split():self.tabs.add(a['id'][4:])
        if 'data-cc-key' in a:self.routes.add(a['data-cc-key'])
        if 'data-ws-route' in a:self.bottom.append(a['data-ws-route'])
        if tag=='script' and 'src' in a:self.scripts.append(a['src'])
def lum(color):
    if len(color)==4: color='#'+''.join(ch*2 for ch in color[1:])
    rgb=[int(color[i:i+2],16)/255 for i in (1,3,5)]
    return sum(w*(c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4) for c,w in zip(rgb,(.2126,.7152,.0722)))
def ratio(a,b):
    x,y=sorted([lum(a),lum(b)]);return (y+.05)/(x+.05)
class WorkspacePremiumTests(unittest.TestCase):
    def test_all_routes_and_auth_controls(self):
        p=LayoutParser();p.feed(PAGE)
        self.assertGreaterEqual(len(p.tabs),35)
        self.assertEqual(p.tabs-p.routes,set())
        self.assertEqual(p.bottom,['master','orders','deposits','users','more'])
        for id in ('gateKeyInput','authGateErr','wsSignIn','ssV3Top','ssV3Sidebar','wsMobileNav','ccSearch','neonDate','rpObservedTbody','rpCreditsTbody','depBody','ssNoraDialog','wsSnapshotStatus'):
            self.assertEqual(p.ids.count(id),1,id)
        self.assertIn('./assets/workspace-system.js?v=2',p.scripts)
        auth=re.search(r'window.wsSignIn=async function\(\)\{(.*?)\n  \};',JS,re.S).group(1)
        self.assertIn('await window.unlockWithGateKey()',auth)
        self.assertIn('signingIn=true',auth)
    def test_palette_text_and_status_contrast(self):
        light,dark=CSS.split('html[data-theme=dark],body[data-theme=dark]',1)
        dark=dark.split('html,body,#adminWrap',1)[0]
        pairs=[('ink','page'),('ink','surface'),('muted','page'),('muted','surface'),('accent','surface'),('accent','selected'),('on','accent'),('ok','ok-bg'),('warn','warn-bg'),('bad','bad-bg')]
        for mode,source in [('light',light),('dark',dark)]:
            tokens=dict(re.findall(r'--ws-([\w-]+):\s*(#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3})',source))
            for fg,bg in pairs:
                with self.subTest(theme=mode,fg=fg,bg=bg):
                    self.assertGreaterEqual(ratio(tokens[fg],tokens[bg]),4.5)
    def test_next_console_contrast_and_isolation(self):
        self.assertIn('./assets/next-console.css?v=69',PAGE)
        self.assertIn('./assets/next-console.js?v=69',PAGE)
        self.assertNotIn('./assets/operations-studio.css',PAGE)
        self.assertNotIn('./assets/operations-studio.js',PAGE)
        dark,light=NEXT_CSS.split('html[data-theme="light"],html[data-theme="light"]',1)
        light=light.split('html[data-theme] #adminWrap.next-shell',1)[0]
        for mode,source in [('light',light),('dark',dark)]:
            tokens=dict(re.findall(r'--([\w-]+):\s*(#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3})(?=[;\s])',source))
            for fg,bg in [('nx-ink','nx-bg'),('nx-ink','nx-panel'),('nx-muted','nx-panel'),('nx-accent','nx-panel'),('nx-on','nx-accent'),('nx-good','nx-good-bg'),('nx-warn','nx-warn-bg'),('nx-bad','nx-bad-bg'),('nx-ink','nx-selected'),('nx-muted','nx-selected'),('nx-accent','nx-selected'),('nx-muted','nx-rail'),('nx-rail-ink','nx-rail')]:
                with self.subTest(theme=mode,fg=fg,bg=bg):
                    self.assertGreaterEqual(ratio(tokens[fg],tokens[bg]),4.5)
        self.assertIn('grid-template-areas:"metrics chart" "tasks methods"',NEXT_CSS)
        self.assertIn('grid-template-areas:"metrics" "chart" "tasks" "methods"',NEXT_CSS)
        self.assertIn('"metrics metrics" "chart tasks" "chart methods"',NEXT_CSS)
        self.assertIn('nxRouteSearch',NEXT_JS)
        self.assertIn('displayDigits',NEXT_JS)
        self.assertIn('nx-table tr{display:grid',NEXT_CSS)
        self.assertIn('legacy.before(workspace)',NEXT_JS)
        self.assertIn('oldOrderWorkspace.before(nextOrders)',NEXT_JS)
        self.assertNotIn('fetch(',NEXT_JS)
        self.assertNotIn('localStorage',NEXT_JS)
        self.assertIn('window.ssPremiumOffline',NEXT_JS)
        self.assertIn('window.ssNextOrders',NEXT_JS)
        self.assertIn('reviewDialog.showModal()',NEXT_JS)
        self.assertIn('height:auto;max-height:min(350px,60dvh',CSS)
        self.assertIn('flex:0 0 auto;min-height:0;max-height:64px',CSS)
    def test_mobile_and_provenance(self):
        self.assertIn('env(safe-area-inset-bottom',CSS)
        self.assertIn('prefers-reduced-motion:reduce',CSS)
        self.assertIn('aria-modal',JS)
        self.assertIn('Africa/Cairo',JS)
        self.assertIn('window._wsLastFetch = Date.now()',PAGE)
        self.assertIn('previousOffline(lock)',JS)
        self.assertNotIn('fetch(',JS)
        self.assertNotIn('localStorage.setItem(\'ss_admin_key\'',JS)
if __name__=='__main__':unittest.main()
