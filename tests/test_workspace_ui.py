"""Offline verification of the embedded workspace and Nora controls."""
from html.parser import HTMLParser
from pathlib import Path
import json
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "docs/admin.html").read_text(encoding="utf-8")
JS = (ROOT / "ui/dashboard-workspace.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui/dashboard-workspace.css").read_text(encoding="utf-8")
NODE = shutil.which("node")


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.destinations = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if "ss-nav-item" in a.get("class", "") and "data-vx-key" in a:
            self.destinations.append(a["data-vx-key"])


class WorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = Page()
        cls.page.feed(HTML)

    def test_embedded_sources_are_current(self):
        self.assertIn('<style id="ssWorkspaceStyles">\n' + CSS + '\n</style>', HTML)
        self.assertIn('<script id="ssWorkspaceScript">\n' + JS + '\n</script>', HTML)

    def test_navigation_targets_exist(self):
        custom = {"website", "payments", "automation", "notifications", "monitoring"}
        for key in self.page.destinations:
            with self.subTest(key=key):
                if key in {"nora", "reports"}:
                    continue
                target = "tab-" + key if key in custom else "tabBtn-" + key
                self.assertEqual(self.page.ids.count(target), 1)
        for key in ("ssNoraDialog", "ssNoraMount", "ssNoraTalk", "ssNoraStateText"):
            self.assertEqual(self.page.ids.count(key), 1)

    def test_responsive_and_reduced_motion_rules(self):
        self.assertIn("@media(max-width:650px)", CSS)
        self.assertIn("100dvh", CSS)
        self.assertIn("prefers-reduced-motion", CSS)
        self.assertIn("body.theme-light", CSS)

    @unittest.skipUnless(NODE, "Node.js is required")
    def test_voice_state_and_interrupt_threshold(self):
        harness = """
const assert = require('node:assert/strict');
const dialog={open:false,dataset:{}}, label={textContent:''}, loop={checked:false};
const document={readyState:'loading',addEventListener(){},
  getElementById:id=>({ssNoraDialog:dialog,ssNoraStateText:label,aiContVoiceChk:loop})[id]};
""" + JS + """
assert.equal(ssNoraRms(new Float32Array([0,0])),0);
assert.equal(ssNoraRms(new Float32Array([1,-1])),1);
assert.equal(ssNoraShouldInterrupt(.08,.01,5),true);
assert.equal(ssNoraShouldInterrupt(.08,.01,4),false);
assert.equal(ssNoraShouldInterrupt(.04,.01,8),false);
assert.match(ssNoraSuggestionsFor('orders')[0],/الطلبات/);
assert.equal(ssNoraSuggestionsFor('unknown').length,3);
ssNoraSetState('thinking');
assert.equal(dialog.dataset.state,'thinking');
ssNoraSetState('unknown');
assert.equal(dialog.dataset.state,'idle');
"""
        result = subprocess.run([NODE, "-"], input=harness, text=True, encoding="utf-8",
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(NODE, "Node.js is required")
    def test_navigation_dispatch(self):
        harness = """
const assert=require('node:assert/strict');
let action='';
const document={readyState:'loading',addEventListener(){},
 getElementById:id=>({click(){action=id}})};
function toggleAiAssistantDrawer(open){action='nora:'+open}
function vxNavGo(tab,anchor){action=tab+':'+anchor}
function showTab(tab){action=tab}
""" + JS + """
ssNavigate('orders'); assert.equal(action,'tabBtn-orders');
ssNavigate('website'); assert.equal(action,'website');
ssNavigate('nora'); assert.equal(action,'nora:true');
ssNavigate('reports'); assert.equal(action,'master:vxAnalyticsSection');
"""
        result = subprocess.run([NODE, "-"], input=harness, text=True, encoding="utf-8",
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
