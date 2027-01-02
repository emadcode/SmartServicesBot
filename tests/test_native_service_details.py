import ast
import json
import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import requests
from smart_core.service_details import (build_details, classic_details, custom_emoji, parse_quantity_callback,
                                        send_native_details, service_token, stock_limit, stock_notice)

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "bot.py").read_text()
TREE = ast.parse(SOURCE)
FUNCS = {n.name:n for n in TREE.body if isinstance(n, ast.FunctionDef)}

def fake_response(code, **body):
    return SimpleNamespace(status_code=code, json=lambda: body)

class DetailsTests(unittest.TestCase):
    def setUp(self):
        self.profile = dict(lang="ar", title="ChatGPT <b>Plus</b>", icon="123456789012345",
                            alternative="🤖", rows=[("السعر", "450 EGP"), ("المخزون", "10")],
                            description="<a href='https://evil.invalid'>literal</a>", footer="الكمية 1",
                            row_icons={"السعر": ("123456789012345", "💰")})
        self.mk = SimpleNamespace(to_json=lambda: '{"inline_keyboard":[]}')
    def test_native_layout(self):
        rich = build_details(**self.profile)
        self.assertTrue(rich["is_rtl"])
        self.assertTrue(rich["skip_entity_detection"])
        self.assertEqual([b["type"] for b in rich["blocks"]], ["heading","table","details","paragraph"])
        self.assertTrue(rich["blocks"][1]["is_bordered"])
        self.assertEqual(rich["blocks"][0]["text"][0]["custom_emoji_id"], self.profile["icon"])
        self.assertEqual(rich["blocks"][2]["blocks"][0]["text"], self.profile["description"])
        self.assertFalse(rich["blocks"][2].get("is_open", False))
    def test_fallback_and_english(self):
        p = {**self.profile,"lang":"en"}
        rich = build_details(**p, use_custom=False)
        self.assertFalse(rich["is_rtl"])
        self.assertEqual(rich["blocks"][0]["text"][0], "🤖")
        plain = classic_details(**p)
        self.assertIn("&lt;a href", plain)
        self.assertIn("<blockquote expandable>", plain)
        self.assertNotIn("<a href=", plain)
    def test_qty_bounds_and_tokens(self):
        token = service_token("custom_long_id_" * 25)
        self.assertEqual(parse_quantity_callback(f"sdq:{token}:5"), (token,5))
        self.assertEqual(parse_quantity_callback(f"sdq:{token}:pick"), (token,"pick"))
        for bad in [f"sdq:{token}:0",f"sdq:{token}:11",f"sdq:{token}:-1",f"sdq:{token}:2.5","sdq:foo:2"]:
            self.assertIsNone(parse_quantity_callback(bad))
        for val, result in [(None,1),(0,0),(1,1),(5,5),(999,10),(-1,0),(float("inf"),1),("bad",1)]:
            self.assertEqual(stock_limit(val), result)
    def test_native_transport(self):
        post = Mock(return_value=fake_response(200,ok=True))
        self.assertEqual(send_native_details("123:abc", 42, build_details(**self.profile), self.mk, post=post), "accepted")
        self.assertTrue(post.call_args.args[0].endswith("/sendRichMessage"))
        self.assertIn("rich_message",post.call_args.kwargs["data"])
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        post.reset_mock()
        self.assertEqual(send_native_details("123:abc",42,build_details(**self.profile),self.mk,edit_message_id=99,post=post),"accepted")
        self.assertTrue(post.call_args.args[0].endswith("/editMessageText"))
        self.assertEqual(post.call_args.kwargs["data"]["message_id"],"99")
        post.reset_mock()
        self.assertEqual(send_native_details("123:abc",-42,build_details(**self.profile),self.mk,post=post),"rejected")
        post.assert_not_called()
    def test_ambiguity_never_replays(self):
        for response in [fake_response(429,ok=False,error_code=429),fake_response(500,ok=False,error_code=500)]:
            post=Mock(return_value=response)
            self.assertEqual(send_native_details("123:abc",42,{},self.mk,post=post),"uncertain")
            post.assert_called_once()
        post=Mock(side_effect=requests.ReadTimeout())
        self.assertEqual(send_native_details("123:abc",42,{},self.mk,post=post),"uncertain")
        post.assert_called_once()
        post=Mock(return_value=fake_response(400,ok=False,error_code=400,description="Unsupported"))
        self.assertEqual(send_native_details("123:abc",42,{},self.mk,post=post),"rejected")
    def test_stock_quote(self):
        tag='<tg-emoji emoji-id="123456789012345">🤖</tg-emoji>'
        card=stock_notice('<b>Claude</b>',tag,"5 قطعة","450 EGP")
        self.assertIn(tag,card)
        self.assertIn("&lt;b&gt;Claude&lt;/b&gt;",card)
        self.assertIn("<blockquote>",card)
        self.assertIn("5 قطعة",card)
        self.assertIn("450 EGP",card)
    def test_presentation_only(self):
        for name in ("handle_service_detail_quantity","send_service_promo_view","_detail_markup"):
            calls={n.func.id for n in ast.walk(FUNCS[name]) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)}
            self.assertFalse(calls & {"try_deduct","update_balance","execute_mgstore_order","process_purchase","_record_purchase_transaction"})
        handler=ast.get_source_segment(SOURCE,FUNCS["handle_service_detail_quantity"])
        self.assertIn("private_telegram_actor(call)",handler)
        self.assertIn("choice > stock_limit(stock)",handler)
        self.assertIn("_ensure_required_group_membership",handler)
    def test_stock_alert_preserves_price(self):
        src=ast.get_source_segment(SOURCE,FUNCS["admin_api_promo_card"])
        self.assertIn("not is_stock_notice and bool",src)
        self.assertIn("not is_stock_notice and not photo_bytes",src)
        self.assertIn("_find_service_by_callback_id(sid, include_unavailable=True)",src)
        self.assertIn("calculate_service_price(stock_service)",src)
        self.assertIn("stock_notice(service_name",src)
        add=ast.get_source_segment(SOURCE,FUNCS["admin_api_custom_service"])
        self.assertIn("stock_val > int(previous_stock or 0)",add)
        self.assertIn("_send_owner_stock_notice(srv_obj)",add)
    def test_markup_quantities_and_actions(self):
        class Markup:
            def __init__(self, **kw): self.rows=[]
            def row(self,*buttons): self.rows.append(buttons);return self
        def button(text, *args, **kwargs): return {"text":text,**kwargs}
        namespace=dict(InlineKeyboardMarkup=Markup,InlineKeyboardButton=button,mk_inline_btn=button,
            _service_visual_fallback=lambda _: "🤖",_service_icon_identity=lambda *a: "chatgpt",
            stock_limit=stock_limit,service_token=service_token,_service_availability=lambda s: s["availability"],
            _detail_ui_emoji_id=lambda key: "123456789012345",
            _build_store_web_link=lambda **kw:"https://smartservicesbot.pages.dev"+kw["path"],
            ADMIN_USERNAME="owner",urllib=__import__("urllib.parse"))
        node=FUNCS["_detail_markup"]
        exec(compile(ast.Module(body=[node],type_ignores=[]),"<test>","exec"),namespace)
        f=namespace["_detail_markup"]
        s={"id":"abc_1","stock":3,"availability":"available"}
        one=f(123,s,"ar","12345678901",1)
        self.assertEqual([b["text"] for b in one.rows[0]],["• 1x","2x","3x","🔢"])
        self.assertTrue(any(b.get("callback_data")=="buy_abc_1" for row in one.rows for b in row))
        multi=f(123,s,"ar","12345678901",3)
        self.assertFalse(any(b.get("callback_data","").startswith("buy_") for row in multi.rows for b in row))
        self.assertTrue(any("qty=3&qty_product=abc_1" in b.get("url","") for row in multi.rows for b in row))
        s["availability"]="out_of_stock"
        oos=f(123,s,"ar","12345678901",1)
        self.assertEqual(oos.rows[0][0]["callback_data"],"notify_stock_abc_1")
        self.assertFalse(any(b.get("callback_data","").startswith("buy_") for row in oos.rows for b in row))
    def test_reviewed_animated_ui_assets(self):
        assignment=next(n for n in TREE.body if isinstance(n,ast.Assign) and any(
            isinstance(t,ast.Name) and t.id=="_DETAIL_REVIEWED_UI_ICONS" for t in n.targets))
        mapping=ast.literal_eval(assignment.value)
        self.assertEqual(len(mapping),14)
        self.assertEqual(mapping["price"],"5224257782013769471")
        self.assertEqual(mapping["stock"],"5877695304723078888")
        self.assertEqual(mapping["shield"],"5877480625077756974")
        self.assertNotEqual(mapping["price"],mapping["stock_price"])
        ns={"_DETAIL_REVIEWED_UI_ICONS":mapping,"_is_service_animated":lambda eid: eid==mapping["price"]}
        exec(compile(ast.Module(body=[FUNCS["_detail_ui_emoji_id"]],type_ignores=[]),"<test>","exec"),ns)
        self.assertEqual(ns["_detail_ui_emoji_id"]("price"),mapping["price"])
        self.assertIsNone(ns["_detail_ui_emoji_id"]("shield"))
        self.assertIsNone(ns["_detail_ui_emoji_id"]("unknown"))
        for pack in ("BirthdayCollection","NewsEmoji","atlas_store_2_by_Atlas_Storebot"):
            self.assertIn(f'"{pack}"',SOURCE)
        native=build_details(**self.profile,about_icon=mapping["about"],footer_icon=mapping["rocket"])
        self.assertEqual(native["blocks"][2]["summary"][0]["custom_emoji_id"],mapping["about"])
        self.assertEqual(native["blocks"][3]["text"][0]["custom_emoji_id"],mapping["rocket"])
        fallback=build_details(**self.profile,about_icon=mapping["about"],footer_icon=mapping["rocket"],use_custom=False)
        self.assertEqual(fallback["blocks"][2]["summary"][0],"📦")
        self.assertEqual(fallback["blocks"][3]["text"][0],"🚀")
    def test_web_quantity_preselection(self):
        page=(ROOT/"docs/index.html").read_text()
        self.assertIn("detailQtyParams.get('qty_product') === String(s.id)",page)
        self.assertIn("detailQtyRaw <= 10",page)
        self.assertIn("Number(s.stock) >= detailQty",page)
        self.assertEqual(page.count("addToCart(${inlineJsArg(s.id)}, event, ${detailQty})"),3)
        self.assertIn("if(addToCart(${inlineJsArg(s.id)}, event, ${detailQty}))",page)

if __name__=="__main__":
    unittest.main()
