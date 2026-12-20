"""Offline checks for the dashboard layout and its new interactions."""
import json
import re
import shutil
import subprocess
import unittest
from html.parser import HTMLParser
from pathlib import Path

HTML = (Path(__file__).resolve().parents[1] / "docs" / "admin.html").read_text(encoding="utf-8")
NODE = shutil.which("node")


class Elements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.scripts = []
        self.in_script = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "script":
            self.in_script = "src" not in attrs
            if self.in_script:
                self.scripts.append("")

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_script = False

    def handle_data(self, data):
        if self.in_script:
            self.scripts[-1] += data


def function_between(start, end):
    return HTML[HTML.index(start):HTML.index(end, HTML.index(start))]


def run_node(source):
    return subprocess.run([NODE, "-"], input=source, text=True, encoding="utf-8",
                          capture_output=True, timeout=30)


class DashboardLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.elements = Elements()
        cls.elements.feed(HTML)

    def test_new_controls_have_unique_targets(self):
        for key in ("vxOverview", "vxKpis", "vxExtraKpis", "vxPeriodSeg",
                    "ssPendingOrders", "ssPendingDeposits", "ssOpenTickets",
                    "vxRevChart", "vxFinDonut", "aiAssistantDrawer"):
            with self.subTest(key=key):
                self.assertEqual(self.elements.ids.count(key), 1)

    def test_attention_links_and_responsive_layout(self):
        for tab in ("orders", "deposits", "tickets"):
            self.assertIn(f'id="tab-{tab}"', HTML)
            self.assertIn(f"showTabById('{tab}')", HTML)
        self.assertIn('class="ss-page-heading"', HTML)
        self.assertIn("@media(max-width:900px)", HTML)
        self.assertIn("@media(prefers-reduced-motion:reduce)", HTML)

    @unittest.skipUnless(NODE, "Node.js is required for JavaScript checks")
    def test_inline_scripts_parse(self):
        for index, script in enumerate(self.elements.scripts):
            if not script.strip():
                continue
            with self.subTest(script=index):
                result = run_node("new Function(" + json.dumps(script) + ");")
                self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(NODE, "Node.js is required for JavaScript checks")
    def test_attention_render_and_offline_state(self):
        code = function_between("    function ssAttentionValues(", "    function renderHoloOverviewBento(")
        result = run_node("""
const assert = require('node:assert/strict');
const elements = Object.fromEntries(['ssPendingOrders','ssPendingDeposits','ssOpenTickets']
  .map(id => [id, {textContent:'', classList:{toggle(name, on){this.active=on}}}]));
const document = {getElementById: id => elements[id]};
""" + code + """
assert.deepEqual(ssAttentionValues({}, false), [null,null,null]);
assert.deepEqual(ssAttentionValues({}, true), [null,null,null]);
assert.deepEqual(ssAttentionValues({stats:{orders_pending:-1,pending_deposits:NaN},tickets:[]}, true), [null,null,0]);
ssRenderAttention({stats:{orders_pending:3},pending_deposits:[{},{}],tickets:[{status:'closed'}]}, true);
assert.equal(elements.ssPendingOrders.classList.active, true);
assert.equal(elements.ssPendingDeposits.classList.active, true);
assert.equal(elements.ssOpenTickets.classList.active, false);
assert.notEqual(elements.ssPendingOrders.textContent, '—');
ssRenderAttention({}, false);
assert.equal(elements.ssPendingOrders.textContent, '—');
assert.equal(elements.ssPendingOrders.classList.active, false);
""")
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(NODE, "Node.js is required for JavaScript checks")
    def test_period_controls(self):
        code = function_between("    function vxSetPeriod(", "    function vxShowTip(")
        result = run_node("""
const assert = require('node:assert/strict');
let renders = 0;
const VX = {period:'week',offset:0};
const top = {};
const buttons = ['day','week','month','year'].map(p => ({
  getAttribute: () => p, classList:{toggle(name,on){this.active=on}}
}));
const document = {getElementById: () => top, querySelectorAll: () => buttons};
function renderHoloOverviewBento(){renders++}
""" + code + """
vxSetPeriod('month');
assert.equal(VX.period,'month'); assert.equal(top.value,'month');
assert.equal(buttons[2].classList.active,true);
vxShiftPeriod(-1); assert.equal(VX.offset,-1);
vxShiftPeriod(1); vxShiftPeriod(1); assert.equal(VX.offset,0);
vxSetPeriod('invalid'); assert.equal(VX.period,'week');
assert.equal(renders,5);
""")
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(NODE, "Node.js is required for JavaScript checks")
    def test_kpi_render_with_empty_and_populated_data(self):
        code = function_between("    function renderHoloOverviewBento()", "      // 2. Revenue Trends")
        result = run_node("""
const assert = require('node:assert/strict');
const elements = Object.fromEntries(['vxKpis','vxExtraKpis'].map(id => [id,{innerHTML:''}]));
const document = {getElementById: id => elements[id] || null};
const STATE = {stats:{}, orders:[], users:[]};
const _LIVE_SERVER_OK = true, _VX_BAD_ST = new Set(), VX = {period:'week',offset:0};
function ssRenderAttention(){}
function _vxPeriodBounds(){return {startKey:'2026-01-01',endKey:'2026-01-07',prevStartKey:'2025-12-25',prevEndKey:'2025-12-31',days:7}}
function _vxBuckets(){return [{rev:0,created:0,users:0,completed:0}]}
function _vxFmt(n){return String(n)}
function _vxDeltaHtml(){return ''}
function _vxMiniSpark(){return '<svg></svg>'}
""" + code + """
}
renderHoloOverviewBento();
assert.equal((elements.vxKpis.innerHTML.match(/class="vx-kpi"/g)||[]).length,4);
assert.equal((elements.vxExtraKpis.innerHTML.match(/class="vx-kpi"/g)||[]).length,4);
STATE.stats.revenue_total=1234;
STATE.stats.orders_pending=2;
renderHoloOverviewBento();
assert.match(elements.vxKpis.innerHTML,/1234/);
assert.match(elements.vxKpis.innerHTML,/طلبات قيد التنفيذ/);
""")
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(NODE, "Node.js is required for JavaScript checks")
    def test_device_voice_uses_speech_synthesis(self):
        code = function_between("    async function aiSpeakText(", "    function _appendAiMsg(")
        result = run_node("""
const assert = require('node:assert/strict');
let _AI_MUTED=false, _AI_SPEAK_SEQ=0, _AI_SPEAKING=false, spoken;
const ADMIN_KEY='test', API_BASE='test';
function _aiStopAllAudio(){_AI_SPEAK_SEQ++}
function _setNourVisualState(){}
function _getConsistentFallbackVoice(){return {name:'Arabic voice'}}
function SpeechSynthesisUtterance(text){this.text=text}
const window = {speechSynthesis:{speak: u => {spoken=u}}};
const synthPreference = {checked:false};
const document = {getElementById: id => id==='vSynth' ? synthPreference : id==='aiGoogleVoice' ? {value:'browser'} :
  id==='aiVoiceSpeed' ? {value:'0.95'} : id==='aiGlobalAudioEl' ? {} : null};
function api(){throw Error('Cloud voice must not be called')}
""" + code + """
aiSpeakText('صامت').then(() => {
  assert.equal(spoken,undefined);
  synthPreference.checked=true;
  return aiSpeakText('أهلًا بك');
}).then(() => {
  assert.equal(spoken.text,'أهلًا بك');
  assert.equal(spoken.lang,'ar-EG');
  assert.equal(spoken.rate,0.95);
  assert.equal(spoken.pitch,1);
  assert.equal(spoken.voice.name,'Arabic voice');
}).catch(e => {console.error(e); process.exitCode=1});
""")
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(NODE, "Node.js is required for JavaScript checks")
    def test_search_sections_and_keyboard_shortcut(self):
        code = function_between("    function vxSearchSuggest(", "    function vxSetPeriod(")
        result = run_node("""
const assert = require('node:assert/strict');
let keyHandler, focused=false, selected=false, blurred=false, closed=false;
const drop = {innerHTML:'', classList:{add(){},remove(){}}};
const search = {focus(){focused=true}, select(){selected=true}, blur(){blurred=true}};
const buttons = [{id:'tabBtn-orders',querySelector:()=>({textContent:'طلبات العملاء'})}];
const document = {
  getElementById: id => id==='vxSearchDrop' ? drop : search,
  querySelectorAll: q => q.startsWith('#vxSideNav') ? [] : buttons,
  addEventListener: (name, handler) => {if(name==='keydown') keyHandler=handler},
  activeElement: search
};
const STATE = {};
function _vxEsc(s){return s}
function vxCloseAllPops(){closed=true}
""" + code + """
vxSearchSuggest('العملاء');
assert.match(drop.innerHTML,/tabBtn-orders/);
let prevented=false;
keyHandler({ctrlKey:true,key:'k',preventDefault(){prevented=true}});
assert.ok(prevented && focused && selected);
keyHandler({key:'Escape'});
assert.ok(closed && blurred);
""")
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(NODE, "Node.js is required for JavaScript checks")
    def test_tab_navigation_closes_mobile_menu(self):
        code = function_between("    function showTab(name, btn)", "    function openMasterAdminTab(")
        result = run_node("""
const assert = require('node:assert/strict');
function item(){return {active:false,getAttribute(){return 'core'},
  classList:{add(){this.owner.active=true},remove(){this.owner.active=false}}}}
const sections=[item(),item()], tabs=[item(),item()];
for(const x of [...sections,...tabs]) x.classList.owner=x;
sections[0].active=tabs[0].active=true;
const ids={'tab-master':sections[0],'tab-orders':sections[1],
  'tabBtn-master':tabs[0],'tabBtn-orders':tabs[1]};
const document={querySelectorAll:q=>q==='.section'?sections:tabs,
  getElementById:id=>ids[id]||null,querySelector:()=>null};
let menuClosed=false, synced='';
const window={innerWidth:500,scrollY:0,scrollTo(){}};
function toggleMobileSidebar(open){menuClosed=!open}
function vxSyncNavFromTab(tab){synced=tab}
""" + code + """
showTabById('orders');
assert.equal(sections[0].active,false);
assert.equal(sections[1].active,true);
assert.equal(tabs[1].active,true);
assert.equal(synced,'orders');
assert.ok(menuClosed);
""")
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
