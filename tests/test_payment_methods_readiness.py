import ast
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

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
    def test_paypal_requires_explicit_enabled_setting(self):
        for value, expected in ((False,False),(None,False),("true",False),(True,True)):
            studio=SimpleNamespace(get_recharge_design=lambda _path:{"show_paypal":value})
            scope={"smart_bot_studio":studio,"DATA_DIR":"fixture"}
            self.assertIs(extract("_paypal_new_checkout_enabled",scope)(), expected)

    def test_recharge_design_never_renders_egypt_flag(self):
        from smart_core import bot_studio
        config={"id":"fintech_clean","egp_label":"🇪🇬 فودافون كاش / إنستاباي"}
        for lang in ("ar","en"):
            rendered=bot_studio.render_recharge_menu(config,lang=lang,ntfy_online=True,avenor_online=False)
            self.assertNotIn("🇪🇬",rendered["egp_label"])
        self.assertNotIn("🇪🇬", ast.get_source_segment(Path("bot.py").read_text(encoding="utf8"),
            next(node for node in TREE.body if isinstance(node,ast.FunctionDef) and node.name=="get_recharge_gateway_markup")))

if __name__=='__main__': unittest.main()
