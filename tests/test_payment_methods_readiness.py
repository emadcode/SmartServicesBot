import ast
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from scripts.check_binance_pay_readiness import check

TREE=ast.parse(Path('bot.py').read_text(encoding='utf8'))

def extract(n, scope):
    node=next(node for node in TREE.body if isinstance(node,ast.FunctionDef) and node.name==n)
    node.decorator_list=[]
    exec(compile(ast.Module(body=[node],type_ignores=[]),'bot.py','exec'),scope)
    return scope[n]

class PaymentMethodTests(unittest.TestCase):
    def test_closed_paypal_buttons_have_no_side_effects(self):
        for name in ('handle_recharge_gate_paypal','handle_recharge_usd_paypal_amt','handle_custom_usd_prompt','choose_payment_gateway'):
            deny=Mock()
            scope={'_paypal_new_checkout_enabled':lambda:False,'_reject_disabled_paypal_callback':deny}
            call=SimpleNamespace(data='pay_paypal',message=SimpleNamespace(chat=SimpleNamespace(id=1)))
            extract(name,scope)(call)
            deny.assert_called_once_with(call)
    def test_no_studio_fails_closed(self):
        self.assertFalse(extract('_paypal_new_checkout_enabled',{})())
    def test_disabled_custom_amount_does_not_issue_payment(self):
        bot=Mock()
        scope={'_paypal_new_checkout_enabled':lambda:False,'bot':bot,'get_user_lang_curr':lambda _:('ar','EGP')}
        extract('process_custom_usd_amount',scope)(SimpleNamespace(chat=SimpleNamespace(id=1)))
        bot.clear_step_handler_by_chat_id.assert_called_once_with(1)
        bot.send_message.assert_called_once()
    def test_readiness_checks_permissions_and_recipient(self):
        now=int(time.time()*1000)
        row={'orderType':'C2C','transactionTime':now-1000,'amount':'2.5','currency':'USDT',
             'transactionId':'fixture-1','payerInfo':{'name':'Fixture'},'receiverInfo':{'binanceId':'123456'}}
        def get(_k,_s,path,params):
            if path.endswith('apiRestrictions'):
                return {'enableReading': True,'enableWithdrawals':False,'enableSpotAndMarginTrading':False}
            return {'success': True,'code':'000000','data':[row]}
        self.assertEqual(check('','','123456',get),'missing_read_only_credentials')
        self.assertEqual(check('','b','123456',get),'missing_api_key')
        self.assertEqual(check('a','','123456',get),'missing_api_secret')
        self.assertEqual(check('a','b','123456',get),'read_only_history_and_recipient_observed')
        self.assertEqual(check('a','b','999999',get),'read_only_history_available_recipient_not_yet_observed')
        row['amount']='NaN'
        self.assertEqual(check('a','b','123456',get),'read_only_history_available_recipient_not_yet_observed')
        self.assertEqual(check('a','b','123456',lambda *_:{'enableReading':True,'enableWithdrawals':True}),'unsafe_or_unverified_key_permissions')

if __name__=='__main__': unittest.main()
