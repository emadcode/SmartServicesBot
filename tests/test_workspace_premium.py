"""Static/contrast contracts for the real workspace, no browser or network."""
from html.parser import HTMLParser
from pathlib import Path
import re, unittest

ROOT=Path(__file__).resolve().parents[1]
PAGE=(ROOT/'docs/admin.html').read_text()
CSS=(ROOT/'docs/assets/workspace-system.css').read_text()
JS=(ROOT/'docs/assets/workspace-system.js').read_text()
STUDIO_CSS=(ROOT/'docs/assets/operations-studio.css').read_text()
STUDIO_JS=(ROOT/'docs/assets/operations-studio.js').read_text()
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
        self.assertIn('./assets/workspace-system.js?v=1',p.scripts)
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
    def test_studio_contrast_and_compact_assistant(self):
        light,dark=STUDIO_CSS.split('html[data-theme="dark"],html[data-theme="dark"]',1)
        for mode,source in [('light',light),('dark',dark.split('html #adminWrap',1)[0])]:
            tokens=dict(re.findall(r'--([\w-]+):\s*(#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3})(?=[;\s])',source))
            for fg,bg in [('ws-ink','ws-page'),('ws-ink','ws-surface'),('ws-muted','ws-surface'),('ws-accent','ws-surface'),('ws-accent','ws-selected'),('ws-on','ws-accent'),('ws-ok','ws-ok-bg'),('ws-warn','ws-warn-bg'),('ws-bad','ws-bad-bg'),('studio-rail-text','studio-rail'),('studio-rail-active-text','studio-rail-active')]:
                with self.subTest(theme=mode,fg=fg,bg=bg):
                    self.assertGreaterEqual(ratio(tokens[fg],tokens[bg]),4.5)
            if mode=='dark':
                for fg,bg in [('ws-ink','ws-page'),('ws-ink','ws-surface'),('ws-muted','ws-surface'),('studio-feature-ink','studio-statement'),('studio-feature-muted','studio-statement'),('studio-feature-accent','studio-statement')]:
                    self.assertGreaterEqual(ratio(tokens[fg],tokens[bg]),7.0 if fg!='studio-feature-accent' else 4.5)
        self.assertIn('"statement statement inspector" "attention attention inspector" "trend methods inspector" "health health health"',STUDIO_CSS)
        self.assertIn('"statement" "attention" "trend" "methods" "health"',STUDIO_CSS)
        self.assertIn('height:auto;max-height:min(350px,60dvh',CSS)
        self.assertIn('flex:0 0 auto;min-height:0;max-height:64px',CSS)
        self.assertNotIn('fetch(',STUDIO_JS)
        self.assertNotIn('localStorage',STUDIO_JS)
        self.assertIn("window.ssV3Navigate('deposits')",STUDIO_JS)
        self.assertIn('dialog.showModal()',STUDIO_JS)
        self.assertIn('window.ssStudioOffline',STUDIO_JS)
        self.assertRegex(STUDIO_CSS,r'\.studio-operations-list \{\s*grid-area:attention;display:flex;flex-direction:column')
        self.assertIn('.studio-operations-list>*{grid-area:auto!important',STUDIO_CSS)
        self.assertIn('grid-template-areas:"lead" "attention" "metrics" "trend" "methods" "health"',STUDIO_CSS)
        self.assertIn('grid-template-columns:minmax(0,1fr)!important',STUDIO_CSS)
        self.assertIn('grid-template-columns:minmax(0,1fr) minmax(84px,.8fr) 48px!important',STUDIO_CSS)
        self.assertIn('grid-template-areas:"statement trend trend" "focus methods methods" "attention attention inspector" "health health health"',STUDIO_CSS)
        self.assertIn('grid-template-areas:"statement" "focus" "trend" "methods" "attention" "health"',STUDIO_CSS)
        self.assertIn('window.ssStudioOrders',STUDIO_JS)
        for bg in ['#92adff','#f1a16d','#f7cf78','#79d7a2']:
            self.assertGreaterEqual(ratio('#151723',bg),7.0)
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
