"""Run offline without importing the live Telegram bot or starting Flask."""
import ast
import hashlib
from pathlib import Path
import re
import subprocess
import threading
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import Mock

from smart_core import geo


class DashboardTests(unittest.TestCase):
    def test_browser_logic(self):
        subprocess.run(['node','tests/dashboard_regression.cjs'],check=True)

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
