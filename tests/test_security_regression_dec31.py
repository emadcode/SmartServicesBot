"""Offline regressions for access control, money validation and webhook binding.

These tests execute extracted production functions with synthetic records; no
Telegram, provider communication, database balance or production action occurs.
"""
import ast
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import threading
import time
from types import SimpleNamespace
from urllib.parse import urlencode
import unittest
from unittest.mock import Mock, patch

import paymob_payments as pm
import telegram_auth as ta
from smart_core.access_security import (
    consume_wallet_confirmation, finite_cent_amount, private_telegram_actor,
    safe_activity_label,
)

TREE = ast.parse(Path("bot.py").read_text(encoding="utf-8"))


def isolated(name, scope):
    fn = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == name)
    fn.decorator_list = []
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "bot.py", "exec"), scope)
    return scope[name]


def call(data, user=11, chat=11, chat_type="private"):
    return SimpleNamespace(data=data, id="fixture", from_user=SimpleNamespace(id=user),
                           message=SimpleNamespace(chat=SimpleNamespace(id=chat,type=chat_type),message_id=1))


class BotAccessTests(unittest.TestCase):
    def test_private_actor_and_wallet_confirmation_one_use(self):
        self.assertEqual(private_telegram_actor(call("x")), "11")
        self.assertIsNone(private_telegram_actor(call("x",user=12)))
        self.assertIsNone(private_telegram_actor(call("x",chat_type="group")))
        records = {"r":{"telegram_id":"11","created_at":100}}
        lock=threading.Lock()
        self.assertIsNone(consume_wallet_confirmation(records,lock,"r","ok","12",101))
        self.assertIsNone(consume_wallet_confirmation(records,lock,"r","other","11",101))
        self.assertIsNone(consume_wallet_confirmation(records,lock,"r","ok","11",1001))
        self.assertIn("r",records)
        self.assertIsNotNone(consume_wallet_confirmation(records,lock,"r","ok","11",999))
        self.assertIsNone(consume_wallet_confirmation(records,lock,"r","ok","11",999))
        for ts in [None,float("nan"),float("inf"),"bad"]:
            records["x"]={"telegram_id":"11","created_at":ts}
            self.assertIsNone(consume_wallet_confirmation(records,lock,"x","ok","11",999))

    def test_actual_delivery_callback_rejects_other_users_without_provider_call(self):
        bot=Mock(); requests=Mock()
        scope=dict(bot=bot,requests=requests,private_telegram_actor=private_telegram_actor,
                   DB_LOCK=threading.RLock(),USER_ORDERS={"22":[{"order_id":"fixture-order","delivery":"private"}]},
                   CUSTOM_SERVICES={},get_user_lang_curr=lambda _:("en","EGP"),logger=Mock())
        fn=isolated("fetch_order_delivery_cb",scope)
        fn(call("fetch_order_fixture-order"))
        fn(call("fetch_order_fixture-order",user=22,chat=11))
        fn(call("fetch_order_fixture-order",user=22,chat=22,chat_type="group"))
        requests.get.assert_not_called()
        self.assertNotIn("private",str(bot.send_message.call_args_list))

    def test_actual_owned_delivery_uses_local_record(self):
        bot=Mock(); requests=Mock()
        requests.get.return_value=SimpleNamespace(status_code=200,content=b"{}",json=lambda:{})
        order={"order_id":"owned/id","service_id":"1"}
        scope=dict(bot=bot,requests=requests,private_telegram_actor=private_telegram_actor,
            DB_LOCK=threading.RLock(),USER_ORDERS={"11":[order]},CUSTOM_SERVICES={},
            get_user_lang_curr=lambda _:("en","EGP"),get_provider_base_url=lambda:"https://fixture.invalid",
            get_api_headers=lambda:{},_extract_order_fields=lambda _:("completed","owned-delivery","provider"),
            _save_user_orders=Mock(),_build_order_receipt_html=lambda o,**k:o["delivery"],
            ADMIN_USERNAME="fixture",InlineKeyboardMarkup=Mock(),InlineKeyboardButton=Mock(),logger=Mock(),
            _award_referral_on_first_order=Mock())
        isolated("_referral_pending_status",scope)
        isolated("fetch_order_delivery_cb",scope)(call("fetch_order_owned/id"))
        self.assertEqual(requests.get.call_args.args[0],"https://fixture.invalid/orders/owned%2Fid")
        self.assertEqual(order["delivery"],"owned-delivery")
        self.assertEqual(bot.send_message.call_args.args[:2],(11,"owned-delivery"))
        scope["_award_referral_on_first_order"].assert_not_called()

    def test_actual_owned_pending_delivery_invokes_reward_after_save(self):
        bot=Mock(); requests=Mock(); award=Mock(); save=Mock()
        requests.get.return_value=SimpleNamespace(status_code=200,content=b"{}",json=lambda:{})
        order={"order_id":"pending-id","service_id":"1","status":"processing","source":"telegram_bot"}
        scope=dict(bot=bot,requests=requests,private_telegram_actor=private_telegram_actor,
            DB_LOCK=threading.RLock(),USER_ORDERS={"11":[order]},CUSTOM_SERVICES={},
            get_user_lang_curr=lambda _:("en","EGP"),get_provider_base_url=lambda:"https://fixture.invalid",
            get_api_headers=lambda:{},_extract_order_fields=lambda _:("completed","owned-delivery","provider"),
            _save_user_orders=save,_build_order_receipt_html=lambda o,**k:o["delivery"],
            ADMIN_USERNAME="fixture",InlineKeyboardMarkup=Mock(),InlineKeyboardButton=Mock(),logger=Mock(),
            _award_referral_on_first_order=award)
        def check_persisted(*args, **kwargs):
            save.assert_called_once()
            self.assertEqual(order["status"], "completed")
        award.side_effect=check_persisted
        isolated("_referral_pending_status",scope)
        isolated("fetch_order_delivery_cb",scope)(call("fetch_order_pending-id"))
        award.assert_called_once_with(11,"pending-id",channel="telegram")

    def test_actual_expired_web_confirmation_never_debits(self):
        debit=Mock()
        scope=dict(private_telegram_actor=private_telegram_actor,consume_wallet_confirmation=consume_wallet_confirmation,
            _PENDING_WEB_WALLET_CONFIRMS={"r":{"telegram_id":"11","created_at":time.time()-3600,"final_amount":10}},
            _SEC_RATE_LOCK=threading.Lock(),time=time,bot=Mock(),try_deduct=debit)
        fn=isolated("handle_web_wallet_confirm",scope)
        fn(call("webwlt_ok_r")); fn(call("webwlt_ok_r",user=12))
        debit.assert_not_called()

    def test_money_rejects_nonfinite_invalid_fraction_and_corrupt_balance(self):
        for value in ("inf","-inf","nan",float("inf"),True,0.001,0,-1):
            self.assertIsNone(finite_cent_amount(value))
        self.assertEqual(finite_cent_amount("499.99"),499.99)
        self.assertEqual(finite_cent_amount(-20,allow_negative=True),-20)
        for balance in (float("inf"),float("nan"),-1):
            data={"11":{"balance":balance}}; save=Mock()
            scope=dict(finite_cent_amount=finite_cent_amount,DB_LOCK=threading.RLock(),
                       load_db=lambda:data,save_db=save,_record_wallet_tx=Mock(),time=time)
            fn=isolated("try_deduct",scope)
            self.assertFalse(fn("11",1))
            self.assertFalse(fn("11",0.001))
            save.assert_not_called()

    def test_analytics_and_legacy_relay(self):
        for text in ("example@example.invalid:password","/charge 123 50","cb:private-reference"):
            self.assertNotIn(text,safe_activity_label(text))
        parser=Mock();ns=dict(os=os,re=re,process_incoming_payment_notification=parser)
        fn=isolated("handle_channel_payment_notification",ns)
        msg=SimpleNamespace(chat=SimpleNamespace(id=-123,type="channel"),text="fixture received",caption="")
        with patch.dict(os.environ,{"PAYMENT_RELAY_CHANNEL_IDS":""}): fn(msg)
        parser.assert_not_called()
        with patch.dict(os.environ,{"PAYMENT_RELAY_CHANNEL_IDS":"-123"}): fn(msg)
        parser.assert_called_once()

    def test_legacy_webhook_rejects_dashboard_credentials_before_processing(self):
        parse=Mock();request=SimpleNamespace(method="POST",headers={"X-Admin-Key":"owner"},
            args={},get_data=Mock(),form={},get_json=Mock(return_value={}),path="/webhook/notifyhook")
        ns=dict(request=request,os=os,hmac=hmac,WEBHOOK_SECRET="dedicated",jsonify=lambda x:x,
                _record_sec_auth_failure=Mock(),_get_client_ip=lambda:"fixture",
                process_incoming_payment_notification=parse)
        with patch.dict(os.environ,{"ALLOW_LEGACY_WEBHOOK_QUERY":"false"}):
            result=isolated("ai_payment_webhook",ns)()
        self.assertEqual(result[1],401)
        request.get_data.assert_not_called()
        parse.assert_not_called()

    def test_review_image_decodes_and_reencodes_only_valid_bounded_photo(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            scope=dict(os=os,re=re,uuid=__import__('uuid'),REVIEW_PHOTOS_DIR=tmp)
            save=isolated("_save_review_photo_bytes",scope)
            self.assertEqual(save(b"not an image","fixture"),"")
            image=io.BytesIO();Image.new("RGB",(30,30),"blue").save(image,format="PNG")
            path=save(image.getvalue(),"fixture")
            self.assertTrue(path.endswith(".jpg"))
            with Image.open(Path(tmp)/path.rsplit("/",1)[-1]) as result:
                self.assertEqual(result.format,"JPEG")

    def test_public_geo_and_cart_do_not_trust_body_identity(self):
        req=SimpleNamespace(method="POST",headers={},get_json=lambda **k:{"telegram_id":"22","items":[]})
        save=Mock(); records={"22":{"items":[{"id":"fixture"}]}}
        scope=dict(request=req, _check_public_rate_limit=lambda *a,**k:True,
            _get_client_ip=lambda:"fixture", get_verified_request_session=lambda *a,**k:None,
            BOT_TOKEN="fixture",CUSTOMER_SESSIONS_DB="fixture",jsonify=lambda *a,**k:a[0] if a else k,
            DB_LOCK=threading.RLock(),ABANDONED_CARTS=records,
            ABANDONED_CARTS_FILE="fixture",save_json_file=save)
        self.assertTrue(isolated("public_abandoned_cart_save",scope)()["skipped"])
        self.assertIn("22",records);save.assert_not_called()
        scope.update(store_geo=SimpleNamespace(visit=lambda *a:"fixture-ref",capture=lambda *a:{"country":"EG"}),
                     DATA_DIR="fixture",_save_user_last_geo=save,logger=Mock())
        isolated("track_store_visit",scope)()
        save.assert_not_called()
        scope["get_verified_request_session"]=lambda *a,**k:{"telegram_id":"11"}
        isolated("track_store_visit",scope)()
        self.assertEqual(save.call_args.args[0],"11")

    def test_safe_image_and_external_transport(self):
        from PIL import Image
        from smart_core.media_security import open_safe_raster
        from smart_core.provider_catalog import public_https_address
        source=io.BytesIO();Image.new("I",(10,10)).save(source,format="TIFF")
        with self.assertRaises(Exception): open_safe_raster(source.getvalue())
        source=io.BytesIO();Image.new("RGB",(30,30)).save(source,format="PNG")
        with self.assertRaises(ValueError):open_safe_raster(source.getvalue(),max_pixels=800)
        def dns(*a,**k):return [(2,1,6,"",("8.8.8.8",443))]
        parsed,_=public_https_address("https://fixture.example/a.png?v=1",resolver=dns,allow_query=True)
        self.assertEqual(parsed.query,"v=1")
        with self.assertRaises(ValueError):public_https_address("https://127.0.0.1/a.png?v=1",resolver=lambda *a,**k:[(2,1,6,"",("127.0.0.1",443))],allow_query=True)


class SessionTests(unittest.TestCase):
    def test_missing_revoked_and_expired_session_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=str(Path(tmp)/"sessions.sqlite")
            user={"telegram_id":"11"}
            session=ta.create_session_token(user,"fixture-secret",db_path=p)
            self.assertEqual(ta.verify_session_token(session["token"],"fixture-secret",db_path=p)["telegram_id"],"11")
            with sqlite3.connect(p) as db: db.execute("UPDATE customer_sessions SET revoked=1")
            self.assertIsNone(ta.verify_session_token(session["token"],"fixture-secret",db_path=p))
            with sqlite3.connect(p) as db: db.execute("DELETE FROM customer_sessions")
            self.assertIsNone(ta.verify_session_token(session["token"],"fixture-secret",db_path=p))
            self.assertIsNone(ta.verify_session_token(session["token"],"fixture-secret",db_path=p+".missing"))
        self.assertEqual(ta.extract_bearer_token(SimpleNamespace(headers={},args={"session":"private"})),"")
        with patch.dict(os.environ,{"SESSION_ENFORCE":"false"}):
            self.assertTrue(ta.is_session_enforced())

    def test_init_data_duplicate_and_oversize_are_rejected(self):
        pairs={"auth_date":str(int(time.time())),"user":json.dumps({"id":11})}
        secret=hmac.new(b"WebAppData",b"fixture-secret",hashlib.sha256).digest()
        digest=hmac.new(secret,"\n".join(f"{k}={v}" for k,v in sorted(pairs.items())).encode(),hashlib.sha256).hexdigest()
        raw=urlencode({**pairs,"hash":digest})
        self.assertTrue(ta.validate_telegram_init_data(raw,"fixture-secret")[0])
        self.assertFalse(ta.validate_telegram_init_data(raw+"&hash="+digest,"fixture-secret")[0])
        self.assertFalse(ta.validate_telegram_init_data("x="+"a"*17000,"fixture-secret")[0])


class PaymobTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=str(Path(self.tmp.name)/"orders.sqlite")
        self.orders={"owned":{"payment_method":"paymob","paymob_order_id":"100","total_amount":50,"status":"awaiting_payment","telegram_id":"11"},
                     "other":{"payment_method":"paymob","paymob_order_id":"200","total_amount":50,"status":"awaiting_payment","telegram_id":"22"}}
        self.tx={"id":"123","order":{"id":"100","merchant_order_id":"owned"},"amount_cents":5000,
                 "currency":"EGP","success":True,"pending":False,"error_occured":False}
        self.req=SimpleNamespace(method="POST",get_json=lambda **_:{"obj":self.tx},args={},headers={})
        self.fulfill=Mock()
        def save(oid,record): self.orders[oid]=dict(record)
        self.scope=dict(request=self.req,jsonify=lambda v:v,extract_paymob_webhook_fields=pm.extract_paymob_webhook_fields,
            verify_paymob_hmac=lambda tx,h:pm.verify_paymob_hmac(tx,h,"fixture"),re=re,
            WEB_ORDERS=self.orders,DB_LOCK=threading.RLock(),PAYMOB_ORDERS_DB=self.db,
            is_webhook_tx_processed=pm.is_webhook_tx_processed,record_webhook_tx=pm.record_webhook_tx,
            finite_cent_amount=finite_cent_amount,save_web_order=save,_format_egypt_time=lambda _:"fixture",time=time,
            smart_real_pay=SimpleNamespace(record_authoritative_credit=Mock()),DATA_DIR=self.tmp.name,
            threading=SimpleNamespace(Thread=self.fulfill),_fulfill_paid_paymob_order=Mock(),logger=Mock())
        self.handler=isolated("public_paymob_webhook",self.scope)
    def sign(self):
        self.req.args={"hmac":pm.compute_paymob_hmac(self.tx,"fixture")}
    def test_unsigned_merchant_id_cannot_select_other_order(self):
        self.sign();self.tx["order"]["merchant_order_id"]="other"
        self.assertEqual(self.handler()[1],409)
        self.assertEqual(self.orders["other"]["status"],"awaiting_payment")
        self.fulfill.assert_not_called()

    def test_signed_paid_order_processed_once(self):
        self.sign()
        self.assertEqual(self.handler()[1],200)
        self.assertEqual(self.orders["owned"]["status"],"paid")
        self.assertTrue(self.handler()[0]["already_processed"])
        self.assertEqual(self.fulfill.call_count,1)

    def test_wrong_currency_or_void_never_fulfills(self):
        self.tx["currency"]="USD";self.sign();self.assertEqual(self.handler()[1],400)
        self.tx["currency"]="EGP";self.tx["is_voided"]=True;self.sign();self.assertEqual(self.handler()[1],400)
        self.fulfill.assert_not_called()

    def test_reservation_only_one_winner(self):
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            wins=list(pool.map(lambda _:pm.record_webhook_tx(self.db,"1","fixture","paid",500),range(8)))
        self.assertEqual(wins.count(True),1)



class Jan2AuthorizationTests(unittest.TestCase):
    def owner_scope(self):
        scope = dict(ADMIN_ID=11, ADMIN_ALERT_CHAT_ID=-100111, bot=Mock())
        isolated("_is_owner_telegram_action", scope)
        return scope

    def test_owner_identity_required_even_in_allowed_alert_group(self):
        scope = self.owner_scope()
        check = scope["_is_owner_telegram_action"]
        self.assertTrue(check(call("x")))
        self.assertTrue(check(call("x",chat=-100111,chat_type="supergroup"),allow_alert_group=True))
        self.assertFalse(check(call("x",user=22,chat=-100111,chat_type="supergroup"),allow_alert_group=True))
        self.assertFalse(check(call("x",chat=-100222,chat_type="supergroup"),allow_alert_group=True))
        self.assertFalse(check(call("x",chat=-100111,chat_type="supergroup")))
        self.assertFalse(check(call("x",user=22,chat=11)))
        self.assertFalse(check(SimpleNamespace(message=SimpleNamespace(chat=SimpleNamespace(id=11,type="private")))))

    def test_actual_admin_handlers_reject_group_member_before_mutation(self):
        for name,data in (
            ("handle_admin_edit_deposit_amount","admin_edit_dep_test"),
            ("handle_admin_receipt_decision","admin_approve_test"),
            ("handle_payment_approval_rejection","pay_aprv_test"),
            ("handle_web_order_admin_decision","webord_aprv_test"),
        ):
            scope=self.owner_scope()
            scope.update(DB_LOCK=threading.RLock(),_atomic_claim_payment_tx=Mock(),save_web_order=Mock(),_set_next_step_only=Mock())
            isolated(name,scope)(call(data,user=22,chat=-100111,chat_type="supergroup"))
            for name2 in ("_atomic_claim_payment_tx","save_web_order","_set_next_step_only"):
                scope[name2].assert_not_called()
    
    def test_actual_admin_amount_entry_private_only(self):
        scope=self.owner_scope()
        scope.update(_atomic_claim_payment_tx=Mock(),save_json_file=Mock())
        fn=isolated("_process_admin_edit_deposit_amount",scope)
        for actor,chat,typ in ((22,-100111,"supergroup"),(11,-100111,"supergroup"),(22,11,"private")):
            fn(SimpleNamespace(from_user=SimpleNamespace(id=actor),chat=SimpleNamespace(id=chat,type=typ),text="100"),"fixture")
        scope["_atomic_claim_payment_tx"].assert_not_called()
        scope["save_json_file"].assert_not_called()

    def test_old_order_button_cannot_change_terminal_order(self):
        scope=self.owner_scope()
        order={"status":"completed","payment_method":"instapay"}
        scope.update(DB_LOCK=threading.RLock(),WEB_ORDERS={"test":order},save_web_order=Mock())
        isolated("handle_web_order_admin_decision",scope)(call("webord_rej_test"))
        self.assertEqual(order["status"],"completed")
        scope["save_web_order"].assert_not_called()

    def test_loyalty_points_consumed_once_under_concurrency(self):
        import concurrent.futures
        db={"11":{"balance":100.0,"loyalty_points":10}}
        save=Mock()
        scope=dict(finite_cent_amount=finite_cent_amount,DB_LOCK=threading.RLock(),
                   load_db=lambda:db,save_db=save,_record_wallet_tx=Mock(),time=time)
        debit=isolated("try_deduct",scope)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda _:debit("11",5,loyalty_points=10),range(20)))
        self.assertEqual(results.count(True),1)
        self.assertEqual(db["11"]["balance"],95)
        self.assertEqual(db["11"]["loyalty_points"],0)
        save.assert_called_once()

    def test_banned_account_and_invalid_points_never_debit(self):
        db={"11":{"balance":100.0,"banned":True,"loyalty_points":10}}
        save=Mock()
        scope=dict(finite_cent_amount=finite_cent_amount,DB_LOCK=threading.RLock(),
                   load_db=lambda:db,save_db=save,_record_wallet_tx=Mock(),time=time)
        debit=isolated("try_deduct",scope)
        self.assertFalse(debit("11",5))
        db["11"]["banned"]=False
        for points in (-1,True,1.5,11):
            self.assertFalse(debit("11",5,loyalty_points=points))
        self.assertEqual(db["11"]["balance"],100)
        save.assert_not_called()
        self.assertTrue(debit("11",5))
        self.assertEqual(db["11"]["balance"],95)

    def test_actual_reseller_credential_only_in_header(self):
        scope=dict(request=SimpleNamespace(headers={},args={"api_key":"fixture-key"},path="/api/reseller/v1/balance"),
                   DB_LOCK=threading.RLock(),RESELLERS={"11":{"active":True,"api_key":"fixture-key","user_id":"11"}},
                   hmac=hmac,_record_sec_auth_failure=Mock(),_get_client_ip=lambda:"fixture")
        fn=isolated("_authenticate_reseller_request",scope)
        self.assertIsNone(fn())
        for headers in ({"X-API-Key":"fixture-key"},{"Authorization":"Bearer fixture-key"}):
            scope["request"].headers=headers
            self.assertEqual(fn()["user_id"],"11")
        scope["request"].headers={"X-API-Key":"é"}
        self.assertIsNone(fn())
        scope["request"].headers={"Authorization":"fixture-key"}
        self.assertIsNone(fn())

    def test_reseller_key_actions_and_purchase_reject_group_context(self):
        scope=dict(private_telegram_actor=private_telegram_actor,bot=Mock(),get_or_create_reseller=Mock(),
                   show_reseller_docs_panel=Mock(),execute_mgstore_order=Mock())
        for name in ("handle_reseller_api_cb","handle_regen_api_key","process_purchase"):
            isolated(name,scope)(call("buy_test",user=22,chat=-100111,chat_type="supergroup"))
        isolated("handle_reseller_api_cmd",scope)(SimpleNamespace(from_user=SimpleNamespace(id=22),chat=SimpleNamespace(id=-100111,type="supergroup")))
        for name in ("get_or_create_reseller","show_reseller_docs_panel","execute_mgstore_order"):
            scope[name].assert_not_called()

    def test_invalid_checkout_and_coupon_inputs_fail_before_side_effects(self):
        req=SimpleNamespace(method="POST",get_json=Mock(),headers={})
        scope=dict(request=req,jsonify=lambda x:x,_check_public_rate_limit=lambda *a,**k:True,
                   _get_client_ip=lambda:"fixture",finite_cent_amount=finite_cent_amount)
        checkout=isolated("public_checkout_api",scope)
        for data in ([],{"payment_method":"paypal","items":[{"id":"1"}]},
                     {"payment_method":"binance","items":[{"id":"1"}]},
                     {"payment_method":"unknown","items":[{"id":"1"}]},
                     {"payment_method":"wallet","items":[3]},
                     {"payment_method":"wallet","items":[{}]*51}):
            req.get_json.return_value=data
            self.assertEqual(checkout()[1],400)
        coupon=isolated("public_coupon_api",scope)
        for data in ({"code":"test","amount":"nan"},{"code":"test","amount":"inf"},
                     {"code":"test","amount":-1}, {"code":"test","amount":"bad"}):
            req.get_json.return_value=data
            self.assertEqual(coupon()[1],400)



class ChannelOfferTests(unittest.TestCase):
    def scope(self):
        bot=Mock()
        scope=dict(bot=bot,re=re,safe_html=lambda x:x,_service_icon_identity=lambda *a:"chatgpt",
                   _service_visual_fallback=lambda _:"🤖",
                   _strip_tg_emoji_tags=lambda s:re.sub(r'<tg-emoji[^>]*>(.*?)</tg-emoji>',r'\1',s),
                   _is_channel_chat=lambda _:True,_strip_leading_btn_emoji=lambda s:s,
                   InlineKeyboardButton=Mock(),InlineKeyboardMarkup=Mock(),logger=Mock())
        isolated("_channel_offer_fallback",scope)
        isolated("_confirm_channel_offer_emoji",scope)
        return scope

    def test_channel_keeps_accepted_service_emoji(self):
        scope=self.scope()
        sent=SimpleNamespace(chat=SimpleNamespace(type="channel"),message_id=1,caption="offer",
            caption_entities=[SimpleNamespace(type="custom_emoji",custom_emoji_id="12345678901")])
        scope["_confirm_channel_offer_emoji"](-1001,sent,'<tg-emoji emoji-id="12345678901">😁</tg-emoji> ChatGPT',
                            "HTML","Buy","https://t.me/fixture","1","ChatGPT","12345678901")
        scope["bot"].edit_message_caption.assert_not_called()
        scope["bot"].send_photo.assert_not_called()

    def test_channel_stripped_service_emoji_fallback_edits_same_message(self):
        scope=self.scope()
        sent=SimpleNamespace(chat=SimpleNamespace(type="channel"),message_id=123,caption="😁 ChatGPT",caption_entities=[])
        scope["_confirm_channel_offer_emoji"](-1001,sent,'<tg-emoji emoji-id="12345678901">😁</tg-emoji> ChatGPT',
                            "HTML","Buy","https://t.me/fixture","1","ChatGPT","12345678901")
        params=scope["bot"].edit_message_caption.call_args.kwargs
        self.assertEqual(params["message_id"],123)
        self.assertEqual(params["caption"],"🤖 ChatGPT")
        scope["bot"].send_message.assert_not_called()
        scope["bot"].send_photo.assert_not_called()


if __name__=="__main__":
    unittest.main()
