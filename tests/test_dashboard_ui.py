"""Run offline without importing the live Telegram bot or starting Flask."""
import ast
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import threading
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import Mock

from smart_core import geo


class DashboardTests(unittest.TestCase):
    def test_human_design(self):
        subprocess.run([sys.executable, "tests/test_dashboard_human_design.py"], check=True)

    def test_browser_logic(self):
        subprocess.run(['node','tests/dashboard_regression.cjs'],check=True)

    def test_live_view_projection(self):
        subprocess.run(['node','tests/live_view_data.cjs'],check=True)

    def test_nora_orb_preserves_existing_controls_and_reduced_motion(self):
        page=Path('docs/admin.html').read_text(encoding='utf8')
        css=Path('docs/assets/nora-orb.css').read_text(encoding='utf8')
        for field in ('ssNoraDialog','ssNoraTalk','ssNoraInterruptBtn','ssNoraOrbControl','ssNoraOrbCanvas','ssNoraMount','ssNoraStateText','ssNoraDragHandle','aiAssistantDrawer','aiDrwMsgs','aiChatInput','aiMicBtn','aiContVoiceChk','aiGoogleVoice'):
            self.assertEqual(len(re.findall(r'\bid="'+field+'"',page)),1,field)
        for handler in ('ssNoraToggleConversation()','ssNoraInterrupt()','toggleAiMicInput()','sendAiChatMessage()'):
            self.assertIn(handler,page)
        self.assertIn('class="nora-orb-svg"',page)
        self.assertIn('ssNoraOrbLevel?.(amp)',page)
        self.assertIn('nora-orb.js?v=2',page)
        self.assertNotIn('class="noor-character-svg"',page)
        self.assertIn('prefers-reduced-motion:reduce',css)
        for state in ('listening','thinking','speaking'):
            self.assertIn('data-state='+state,css)
        self.assertIn('pointer: coarse',page)
        self.assertIn('dialog._returnFocus',page)
        self.assertIn('visualViewport',Path('docs/assets/nora-orb.js').read_text())
        self.assertIn('prefers-reduced-motion:reduce',css)
        self.assertIn('min(368px',css)
        self.assertIn('65dvh',css)
        self.assertIn('ss-nora-full',css)
        self.assertIn('data-theme=dark',css)
        subprocess.run(['node','tests/nora_presentation.cjs'],check=True)

    def test_premium_workspace_contract(self):
        subprocess.run([sys.executable, "tests/test_workspace_premium.py"], check=True)
        subprocess.run(["node", "tests/finance_analytics.cjs"], check=True)

    def test_governorate_lists(self):
        expected = {row[0] for row in geo.EGYPT_GOVERNORATES}
        self.assertEqual(len(expected), 27)
        for page, field in [('index','checkoutGovernorate'),('admin','ordGovFilter')]:
            html = Path('docs/'+page+'.html').read_text(encoding='utf8')
            select = html.split('id="'+field+'"')[1].split('</select>')[0]
            self.assertEqual(set(re.findall('value="([A-Z]+)"',select)),expected)
        for code in expected:
            self.assertEqual(geo.resolve_confirmed_governorate(code)['code'],code)

    def test_private_opt_in(self):
        tree=ast.parse(Path('bot.py').read_text(encoding='utf8'))
        tree.body=[f for f in tree.body if isinstance(f,ast.FunctionDef)
                   and f.name in ('order_location_callback','_gov_token','_add_order_location')]
        for fn in tree.body:
            fn.decorator_list=[]
        order={'order_id':'ord-'+'x'*100,'source':'telegram_bot','price':10,'status':'completed'}
        saved,bot=Mock(),Mock()
        ns=dict(hashlib=hashlib,store_geo=geo,USER_ORDERS={'1':[order]},DB_LOCK=threading.RLock(),
                get_user_lang_curr=lambda uid:('ar','EGP'),bot=bot,_save_user_orders=saved,
                InlineKeyboardMarkup=Mock(),InlineKeyboardButton=lambda text,**kw: Obj(text=text,**kw))
        exec(compile(tree,'bot.py','exec'),ns)
        markup=Mock()
        ns['_add_order_location'](markup,order['order_id'],'ar')
        action=markup.add.call_args.args[0].callback_data
        self.assertLessEqual(len(action.encode()),64)
        def press(choice,uid=1,chat=1):
            msg=Obj(chat=Obj(id=chat,type='private'),message_id=11)
            call=Obj(id=1,from_user=Obj(id=uid),message=msg,data=action.replace(':pick',':'+choice))
            ns['order_location_callback'](call)
        press('pick')
        keys=bot.send_message.call_args.kwargs['reply_markup']
        self.assertEqual(len(keys.add.call_args.args),27)
        press('skip')
        press('XXX')
        press('CAI',2,1)
        press('CAI',2,2)
        saved.assert_not_called()
        self.assertNotIn('governorate_code',order)
        press('CAI')
        saved.assert_called_once()
        self.assertEqual(order['governorate_code'],'CAI')
        self.assertEqual((order['price'],order['status']),(10,'completed'))
        data=geo.governorate_analytics([order,dict(order),{'order_id':'old','total':5}])
        self.assertEqual(data['totals']['located_orders'],1)
        self.assertEqual(data['unknown']['orders'],1)

    def test_voice_routing(self):
        import re
        tree = ast.parse(Path('bot.py').read_text(encoding='utf8'))
        tree.body = [f for f in tree.body if isinstance(f,ast.FunctionDef) and f.name=='admin_api_ai_tts']
        tree.body[0].decorator_list=[]
        route = Mock(return_value=(b'RIFFtest','demo'))
        request=Mock()
        ns=dict(request=request,noor_router=Obj(route=route),DATA_DIR='',PRICE_SETTINGS={},
                re=re,_is_admin_web_authorized=lambda:True,jsonify=lambda **kw:kw)
        exec(compile(tree,'bot.py','exec'),ns)
        for choice,model in [('Salma','ar-EG-SalmaNeural'),('Jenny','en-US-JennyNeural'),('OpenAI_Coral','gpt-4o-mini-tts')]:
            request.get_json.return_value={'text':'التكييف الآن 50 EGP','voice':choice}
            self.assertTrue(ns['admin_api_ai_tts']()['ok'])
            self.assertEqual(route.call_args.kwargs['preferred'],model)
            self.assertEqual(route.call_args.args[-1],'التكييف دلوقتي 50 جنيه')
