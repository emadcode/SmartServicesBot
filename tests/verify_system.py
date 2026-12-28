import os
import io
import re
import sys
import time
import json
import types
import py_compile
import tempfile
import subprocess
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
_TEST_TMP_DIR = tempfile.TemporaryDirectory(prefix="ssbot_verify_")
os.environ["DATA_DIR"] = _TEST_TMP_DIR.name
os.environ.setdefault("BOT_TOKEN", "12345678:TEST_TOKEN_DO_NOT_USE")
os.environ.setdefault("ADMIN_ID", "1941469722")
os.environ.setdefault("PAYMENT_NUMBER", "01028835231")
os.environ["SSBOT_DISABLE_AI_IMAGES"] = "1"
os.environ["SSBOT_DISABLE_DOCS_POSTER_COPY"] = "1"


def check_backend_compile_and_helpers():
    for pyf in (
        "bot.py",
        "smart_core/__init__.py",
        "smart_core/storage.py",
        "smart_core/text_utils.py",
        "smart_core/catalogs.py",
        "smart_core/ecommerce.py",
    ):
        py_compile.compile(os.path.join(ROOT, pyf), doraise=True)
    assert os.path.exists(os.path.join(ROOT, "ARCHITECTURE.md")), "Missing ARCHITECTURE.md developer guide"
    os.environ["START_BOT"] = "0"
    import bot
    import smart_core.catalogs as _sc_cat
    assert bot.BOT_STYLE_PRESETS is _sc_cat.BOT_STYLE_PRESETS
    assert bot.normalize_phone("+201028835231") == "01028835231"
    orig_sh = os.environ.get("SPACE_HOST")
    try:
        os.environ["SPACE_HOST"] = "demo-smartservicesbot.hf.space"
        assert bot.get_public_base_url() == "https://demo-smartservicesbot.hf.space"
    finally:
        if orig_sh is None: os.environ.pop("SPACE_HOST", None)
        else: os.environ["SPACE_HOST"] = orig_sh

    assert bot._extract_pack_name("https://t.me/addemoji/TestPack") == "TestPack"
    assert bot._strip_tg_emoji_tags('<tg-emoji emoji-id="5424972470023104089">🔥</tg-emoji> Hi') == "🔥 Hi"
    assert bot._effect_kwargs_for(12345, "celebrate").get("message_effect_id") == "5046509860389126442"
    assert bot._effect_kwargs_for(-100999, "celebrate") == {}
    assert bot._looks_like_wallet_sms("تم استلام مبلغ 50 جنيه من رقم 01285317443")
    assert not bot._looks_like_wallet_sms("/start")
    assert bot._extract_youtube_id("https://www.youtube.com/watch?v=UIZAiXYceBI") == "UIZAiXYceBI"
    assert bot._extract_youtube_id("https://youtu.be/DQacCB9tDaw") == "DQacCB9tDaw"
    assert bot._extract_youtube_id("Cx2dkpBxst8") == "Cx2dkpBxst8"
    assert bot._extract_youtube_id("bad") == ""
    assert bot._sanitize_media_url("https://example.com/a.jpg") == "https://example.com/a.jpg"
    assert bot._sanitize_media_url("javascript:alert(1)") == ""
    vm_ok = bot._resolve_service_video_meta({"name": "ChatGPT Plus - 1 Month", "category": "AI"})
    assert vm_ok["video_verified"] and vm_ok["video_provider"] == "youtube" and "DQacCB9tDaw" in vm_ok["video_url"]
    vm_ar = bot._resolve_service_video_meta({"name": "دعوة كانفا برو", "category": "التصميم"})
    assert vm_ar["video_verified"] and "0sCTzIGp2QA" in vm_ar["video_url"]
    vm_soon = bot._resolve_service_video_meta({"name": "Unknown Custom Tool XYZ", "category": "Other"})
    assert not vm_soon["video_verified"] and vm_soon["video_status"] == "coming_soon"
    products_doc = json.load(open(os.path.join(ROOT, "docs/products.json"), encoding="utf-8"))
    assert len(products_doc) > 0 and all(p.get("video_url") and p.get("video_status") == "verified" for p in products_doc), "All docs/products.json items must have verified video metadata"

    # Deposit 30 vs 50 regression assertions
    parsed_30 = bot.ai_extract_payment_from_text("VF-Cash\nتم استلام مبلغ 30.00 جنيه من رقم 01012345678 على رقم محفظتك 01028835231.\nرصيدك الحالي: 50.00 جنيه\nرقم العملية: 55667788")
    assert parsed_30 and parsed_30.get("is_incoming") is True and float(parsed_30.get("amount") or 0) == 30.0

    # Orders merge regression assertions (old + new deduplicated, preserving delivery)
    old_o = {"1001": [{"order_id": "ord-old-1", "service_id": "8", "service_name": "ChatGPT", "price": 50, "status": "processing", "date": "2026-11-28 10:00"}]}
    new_o = {"1001": [
        {"order_id": "ord-old-1", "service_id": "8", "service_name": "ChatGPT", "price": 50, "delivery": "key-abc", "status": "completed", "date": "2026-11-28 10:00"},
        {"order_id": "ord-new-2", "service_id": "9", "service_name": "Canva", "price": 30, "status": "completed", "date": "2026-12-05 14:00"},
    ]}
    merged_o, add_cnt, upd_cnt = bot._merge_orders_dicts(old_o, new_o)
    assert len(merged_o["1001"]) == 2 and add_cnt == 1 and upd_cnt == 1
    assert merged_o["1001"][0]["delivery"] == "key-abc"

    print("[PASS] Backend py_compile + helper unit tests")


def _make_test_jpeg_bytes(seed_color=(20, 80, 160), size=(600, 900)):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", size, seed_color)
    dr = ImageDraw.Draw(im)
    for y in range(40, size[1] - 40, 35):
        dr.rectangle([40, y, size[0] - 40, y + 18], fill=((seed_color[0] + y) % 255, (seed_color[1] + y * 2) % 255, 210))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=92)
    raw = buf.getvalue()
    assert len(raw) >= 3000, f"Expected >= 3KB jpeg, got {len(raw)}"
    return raw


def check_recharge_and_receipt_regression():
    """End-to-end isolated regression tests for SMS recharge, AI receipt OCR, anti-spoofing, and anti-double-credit."""
    import bot
    with bot.DB_LOCK:
        bot.PENDING_PAYMENTS.clear()
        bot.PROCESSED_TX.clear()
        bot.UNCLAIMED_PAYMENTS.clear()
        bot.PHONE_MAP.clear()
        bot.PHONE_NOTIFICATIONS.clear()
        bot.save_db({})
        bot.save_json_file(bot.TRANSACTIONS_FILE, [])

    sent_log = []
    photo_log = []
    fake_bot = bot.bot
    orig_send = fake_bot.send_message
    orig_edit = fake_bot.edit_message_text
    orig_send_photo = fake_bot.send_photo
    orig_edit_cap = fake_bot.edit_message_caption
    orig_ans = fake_bot.answer_callback_query
    orig_get_file = fake_bot.get_file
    orig_dl_file = fake_bot.download_file
    orig_clear_step = fake_bot.clear_step_handler_by_chat_id
    orig_ai_verify = bot.verify_receipt_with_ai
    orig_reconcile = bot._reconcile_delayed_payments
    orig_sync_req = bot._request_live_bot_data_sync

    fake_files = {}
    _mid = [100]

    def _next_msg(chat_id, text="", reply_markup=None):
        _mid[0] += 1
        sent_log.append((str(chat_id), text, reply_markup))
        return types.SimpleNamespace(message_id=_mid[0], chat=types.SimpleNamespace(id=int(chat_id)), text=text)

    fake_bot.send_message = lambda chat_id, text, **kw: _next_msg(chat_id, text, kw.get("reply_markup"))
    fake_bot.edit_message_text = lambda text="", chat_id=0, message_id=0, **kw: sent_log.append((str(chat_id), text, kw.get("reply_markup")))
    fake_bot.send_photo = lambda chat_id, photo, caption="", **kw: photo_log.append((str(chat_id), caption, kw.get("reply_markup")))
    fake_bot.edit_message_caption = lambda caption="", chat_id=0, message_id=0, **kw: sent_log.append((str(chat_id), caption, kw.get("reply_markup")))
    fake_bot.answer_callback_query = lambda *a, **kw: None
    fake_bot.clear_step_handler_by_chat_id = lambda *a, **kw: None
    fake_bot.get_file = lambda fid: types.SimpleNamespace(file_path=str(fid))
    fake_bot.download_file = lambda fp: fake_files[str(fp)]
    bot._request_live_bot_data_sync = lambda: None

    try:
        uid_sms = "910000001"
        bot.save_db({uid_sms: {"balance": 0.0, "lang": "ar", "currency": "EGP", "username": "u_sms"}})
        # 1) User requested 50 EGP in menu, submitted phone 01012345678, actually sent 30 EGP SMS (balance in SMS = 5000)
        with bot.DB_LOCK:
            bot.PENDING_PAYMENTS["pay_req_50_vs_30"] = {
                "user_id": uid_sms, "amount": 50.0, "amount_egp": 50.0, "currency": "EGP",
                "phone": "01012345678", "awaiting_proof_match": True, "user_msg_id": 501,
                "method": "فودافون كاش", "status": "pending", "time": time.time() - 10
            }
        res1 = bot.process_incoming_payment_notification(
            "VF-Cash\nتم استلام مبلغ 30.00 جنيه من رقم 01012345678 على رقم محفظتك 01028835231.\nرصيدك الحالي: 5000.00 جنيه\nرقم العملية: 99887766"
        )
        assert res1.get("status") == "success" and float(res1.get("amount") or 0) == 30.0, f"Expected 30.0 credit, got {res1}"
        assert bot.get_user(uid_sms)["balance"] == 30.0, "Customer must ONLY get 30.0 (never 50.0 or 5000.0)"
        assert bot.PENDING_PAYMENTS["pay_req_50_vs_30"]["requested_amount"] == 50.0
        assert bot.PENDING_PAYMENTS["pay_req_50_vs_30"]["credited_amount"] == 30.0

        # 2) Duplicate SMS / replay attack with same ref or same phone+amount within 120s must be blocked
        res2 = bot.process_incoming_payment_notification(
            "VF-Cash\nتم استلام مبلغ 30.00 جنيه من رقم 01012345678 على رقم محفظتك 01028835231.\nرصيدك الحالي: 5030.00 جنيه\nرقم العملية: 99887766"
        )
        assert res2.get("status") == "already_processed" and bot.get_user(uid_sms)["balance"] == 30.0

        # 3) Delayed reconcile: SMS arrives FIRST (30.0), user creates pending req asking for 50.0 -> reconcile credits ONLY 30.0
        bot._reconcile_delayed_payments = lambda pull_since=None, deep_scan=False: orig_reconcile(pull_since=None, deep_scan=False)
        uid_del = "910000002"
        res_un = bot.process_incoming_payment_notification(
            "VF-Cash\nتم استلام مبلغ 30.00 جنيه من رقم 01055566677 على رقم محفظتك 01028835231.\nرصيدك الحالي: 6000.00 جنيه\nرقم العملية: 77441122"
        )
        assert res_un.get("status") == "unclaimed" and float(res_un.get("amount") or 0) == 30.0
        with bot.DB_LOCK:
            bot.PENDING_PAYMENTS["pay_del_req"] = {
                "user_id": uid_del, "amount": 50.0, "amount_egp": 50.0, "currency": "EGP",
                "phone": "01055566677", "awaiting_proof_match": True, "user_msg_id": 502,
                "method": "فودافون كاش", "status": "pending", "time": time.time()
            }
        cnt_rec = bot._reconcile_delayed_payments(pull_since=None)
        assert cnt_rec == 1 and bot.get_user(uid_del)["balance"] == 30.0

        # 4) Outgoing & wrong wallet target notifications must be ignored
        res_out = bot.process_incoming_payment_notification("تم تحويل مبلغ 100.00 جنيه إلى رقم 01099999999 بنجاح")
        assert res_out.get("status") == "ignored"
        res_wrong = bot.process_incoming_payment_notification("تم استلام مبلغ 100.00 جنيه من رقم 01011112222 على رقم محفظتك 01099999999 رقم العملية: 11223344")
        assert res_wrong.get("status") == "ignored" and res_wrong.get("reason") == "wrong_target_wallet"

        # 5) Screenshot NEVER auto-credits wallet without matching server-side payment notification
        uid_img = "910000003"
        img_valid = _make_test_jpeg_bytes((25, 110, 190))
        fake_files["f_valid_30"] = img_valid
        bot._reconcile_delayed_payments = lambda *a, **kw: 0
        bot.verify_receipt_with_ai = lambda b: {
            "is_valid_receipt": True, "is_fake_or_edited": False, "fraud_confidence": 5,
            "status": "success", "amount": 30.0, "currency": "EGP",
            "recipient": "01028835231", "sender": "01088877766", "transaction_id": "TXIMG30",
            "date": time.strftime("%Y-%m-%d %H:%M")
        }
        msg_img1 = types.SimpleNamespace(
            message_id=701, media_group_id=None, chat=types.SimpleNamespace(id=int(uid_img)),
            from_user=types.SimpleNamespace(username="u_img"),
            photo=[types.SimpleNamespace(file_id="f_valid_30", file_unique_id="FUID_30_A")]
        )
        ok_img1 = bot.process_receipt_image(uid_img, "f_valid_30", "50", msg_img1, session={"amount": 50.0, "method": "فودافون كاش"})
        assert ok_img1 is False and bot.get_user(uid_img)["balance"] == 0.0, "Payment security: must NOT auto-credit solely from screenshot!"
        pend_img1 = [v for v in bot.PENDING_PAYMENTS.values() if str(v.get("user_id")) == uid_img and v.get("status") == "pending"]
        assert pend_img1 and float(pend_img1[-1]["amount"]) == 30.0, "Must store AI-read amount (30.0) in pending review"
        # Now server-side SMS arrives for 01088877766 (30.0) -> auto-reconciles & credits 30.0 only + locks img_hash/fuid
        res_sms_30 = bot.process_incoming_payment_notification(
            "VF-Cash\nتم استلام مبلغ 30.00 جنيه من رقم 01088877766 على رقم محفظتك 01028835231.\nرقم العملية: TXIMG30"
        )
        assert res_sms_30.get("status") == "success" and bot.get_user(uid_img)["balance"] == 30.0

        # 6) Re-sending same screenshot (or same TXIMG30) is blocked -> balance stays 30.0
        with bot.DB_LOCK:
            bot.PROCESSED_TX["FUID_30_A"] = bot.PROCESSED_TX.get("TXIMG30", {"uid": uid_img, "amount": 30.0})
            bot.PROCESSED_TX["fuid_FUID_30_A"] = bot.PROCESSED_TX.get("TXIMG30", {"uid": uid_img, "amount": 30.0})
        msg_img_dup = types.SimpleNamespace(
            message_id=702, media_group_id=None, chat=types.SimpleNamespace(id=int(uid_img)),
            from_user=types.SimpleNamespace(username="u_img"),
            photo=[types.SimpleNamespace(file_id="f_valid_30", file_unique_id="FUID_30_A")]
        )
        bot.process_receipt_image(uid_img, "f_valid_30", "", msg_img_dup, session={"amount": 50.0, "method": "فودافون كاش"})
        assert bot.get_user(uid_img)["balance"] == 30.0

        # 7) 8216860097 Scenario: user already credited 30.0 via SMS/admin, then sends a NEW screenshot 20s later without distinct tx_id
        img_second = _make_test_jpeg_bytes((40, 130, 80))
        fake_files["f_second_same_amt"] = img_second
        bot.verify_receipt_with_ai = lambda b: {
            "is_valid_receipt": True, "is_fake_or_edited": False, "fraud_confidence": 5,
            "status": "success", "amount": 30.0, "currency": "EGP",
            "recipient": "01028835231", "sender": "01088877766", "transaction_id": "",
            "date": time.strftime("%Y-%m-%d %H:%M")
        }
        photo_log.clear()
        msg_img_repeat = types.SimpleNamespace(
            message_id=703, media_group_id=None, chat=types.SimpleNamespace(id=int(uid_img)),
            from_user=types.SimpleNamespace(username="u_img"),
            photo=[types.SimpleNamespace(file_id="f_second_same_amt", file_unique_id="FUID_30_B")]
        )
        bot.process_receipt_image(uid_img, "f_second_same_amt", "", msg_img_repeat, session={"amount": 30.0, "method": "فودافون كاش"})
        assert bot.get_user(uid_img)["balance"] == 30.0, "Must NOT auto-double-credit when same user received 30.0 moments ago without new tx_id"
        assert photo_log and "تنبيه تكرار محتمل" in photo_log[-1][1]
        kb_data = [btn.callback_data for row in photo_log[-1][2].keyboard for btn in row if btn.callback_data]
        assert not any(c.startswith("admin_approve_") for c in kb_data), f"Must not show 1-click approve on possible duplicate: {kb_data}"

        # 8) Caption / requested-amount spoofing when AI is off (None): user selects 500 + caption "500" -> NO 500 pre-fill, admin_approve blocked!
        uid_spoof = "910000004"
        img_noai = _make_test_jpeg_bytes((90, 60, 140))
        fake_files["f_noai_500"] = img_noai
        bot.verify_receipt_with_ai = lambda b: None
        photo_log.clear()
        msg_spoof = types.SimpleNamespace(
            message_id=704, media_group_id=None, chat=types.SimpleNamespace(id=int(uid_spoof)),
            from_user=types.SimpleNamespace(username="u_spoof"),
            photo=[types.SimpleNamespace(file_id="f_noai_500", file_unique_id="FUID_SPOOF")]
        )
        bot.process_receipt_image(uid_spoof, "f_noai_500", "500", msg_spoof, session={"amount": 500.0, "method": "فودافون كاش"})
        assert photo_log, "Admin photo review must be sent"
        spoof_kb = [btn.callback_data for row in photo_log[-1][2].keyboard for btn in row if btn.callback_data]
        assert not any(c.startswith("admin_approve_") for c in spoof_kb), f"Caption/requested 500 must NEVER create 1-click admin_approve_500 button: {spoof_kb}"
        edit_cb = [c for c in spoof_kb if c.startswith("admin_edit_dep_")][0]
        spoof_req_id = edit_cb.replace("admin_edit_dep_", "")
        assert float(bot.PENDING_PAYMENTS[spoof_req_id]["amount"]) == 0.0
        # Calling admin_approve directly on 0-amount request must refuse to credit
        call_bad = types.SimpleNamespace(id="cb1", data=f"admin_approve_{spoof_req_id}", message=types.SimpleNamespace(chat=types.SimpleNamespace(id=int(bot.ADMIN_ID)), message_id=901, photo=True))
        bot.handle_admin_receipt_decision(call_bad)
        assert bot.get_user(uid_spoof)["balance"] == 0.0
        # Admin enters actual amount 30 via _process_admin_edit_deposit_amount -> credits 30 ONLY
        adm_msg = types.SimpleNamespace(chat=types.SimpleNamespace(id=int(bot.ADMIN_ID)), text="30")
        bot._process_admin_edit_deposit_amount(adm_msg, spoof_req_id)
        assert bot.get_user(uid_spoof)["balance"] == 30.0

        # 9) Suspicious screenshot NEVER shows tamper rejection to customer; goes once to Admin with review buttons
        photo_log.clear()
        sent_log.clear()
        img_fake = _make_test_jpeg_bytes((10, 20, 30)) + b"Adobe Photoshop CC fake"
        fake_files["f_fake"] = img_fake
        msg_fake = types.SimpleNamespace(
            message_id=705, media_group_id=None, chat=types.SimpleNamespace(id=int(uid_spoof)),
            from_user=types.SimpleNamespace(username="u_spoof"),
            photo=[types.SimpleNamespace(file_id="f_fake", file_unique_id="FUID_FAKE")]
        )
        ok_fake = bot.process_receipt_image(uid_spoof, "f_fake", "", msg_fake, session={"amount": 100.0, "method": "فودافون كاش"})
        assert ok_fake is False and bot.get_user(uid_spoof)["balance"] == 30.0
        assert photo_log and len(photo_log) == 1, f"Expected single admin photo review, got {len(photo_log)}"
        fake_kb = [btn.callback_data for row in photo_log[-1][2].keyboard for btn in row if btn.callback_data]
        assert any(c.startswith("admin_reject_") for c in fake_kb), f"Expected reject button for admin: {fake_kb}"
        assert not any("تزوير" in str(m[1]) or "تم رفض الصورة تلقائياً" in str(m[1]) for m in sent_log if m[0] == uid_spoof), f"Must NOT show auto-rejection/tamper message to customer: {sent_log}"
        # Second screenshot while pending must NOT reach admin again
        msg_fake2 = types.SimpleNamespace(
            message_id=706, media_group_id=None, chat=types.SimpleNamespace(id=int(uid_spoof)),
            from_user=types.SimpleNamespace(username="u_spoof"),
            photo=[types.SimpleNamespace(file_id="f_fake2", file_unique_id="FUID_FAKE2")]
        )
        fake_files["f_fake2"] = _make_test_jpeg_bytes((15, 25, 35))
        ok_fake2 = bot.process_receipt_image(uid_spoof, "f_fake2", "", msg_fake2, session={"amount": 100.0, "method": "فودافون كاش"})
        assert ok_fake2 is False and len(photo_log) == 1, f"Duplicate/second screenshot must not reach admin again: {len(photo_log)}"

        # 9b) Customer sends standalone phone number (after screenshot or directly) -> auto-matches phone SMS notification!
        uid_ph_auto = "910000099"
        bot.process_incoming_payment_notification("VF-Cash\nتم استلام مبلغ 29.00 جنيه من رقم 01068161045 على رقم محفظتك 01028835231.\nرقم العملية: 77889911")
        msg_ph_txt = types.SimpleNamespace(
            message_id=707, chat=types.SimpleNamespace(id=int(uid_ph_auto), type="private"),
            from_user=types.SimpleNamespace(id=int(uid_ph_auto), username="u_ph_auto"),
            text="01068161045 دا الرقم المحول منه"
        )
        bot.handle_standalone_sender_phone(msg_ph_txt)
        assert abs(bot.get_user(uid_ph_auto)["balance"] - 29.0) < 0.01, f"Expected auto-credit 29.0 EGP from SMS match, got {bot.get_user(uid_ph_auto)['balance']}"

        # 10) Admin claim_pay atomic idempotency (second click must NOT double credit)
        uid_claim = "910000005"
        res_cl_un = bot.process_incoming_payment_notification("VF-Cash\nتم استلام مبلغ 45.00 جنيه من رقم 01077788899 على رقم محفظتك 01028835231.\nرقم العملية: 66554433")
        assert res_cl_un.get("status") == "unclaimed"
        call_cl = types.SimpleNamespace(id="cb_cl", data=f"claim_pay_{res_cl_un['tx_id']}_{uid_claim}", message=types.SimpleNamespace(chat=types.SimpleNamespace(id=int(bot.ADMIN_ID)), message_id=902))
        bot.handle_admin_claim_pay(call_cl)
        bot.handle_admin_claim_pay(call_cl)
        assert bot.get_user(uid_claim)["balance"] == 45.0

        # 11) notify_pay_admin_ preemptively matches unclaimed 30.0 SMS even when user asked 50.0 -> credits 30.0 only
        uid_ntf = "910000006"
        res_u_30 = bot.process_incoming_payment_notification("VF-Cash\nتم استلام مبلغ 30.00 جنيه من رقم 01033344455 على رقم محفظتك 01028835231.\nرقم العملية: 44332211")
        assert res_u_30.get("status") == "unclaimed"
        with bot.DB_LOCK:
            bot.PENDING_PAYMENTS["pay_ntf_50"] = {
                "user_id": uid_ntf, "amount": 50.0, "amount_egp": 50.0, "currency": "EGP",
                "phone": "01033344455", "method": "فودافون كاش", "status": "pending", "time": time.time()
            }
        sent_log.clear()
        call_ntf = types.SimpleNamespace(
            id="cb_ntf1", data="notify_pay_admin_pay_ntf_50",
            from_user=types.SimpleNamespace(username="u_ntf"),
            message=types.SimpleNamespace(chat=types.SimpleNamespace(id=int(uid_ntf)), message_id=801)
        )
        bot.handle_notify_pay_admin_cb(call_ntf)
        assert bot.get_user(uid_ntf)["balance"] == 30.0

        # 12) notify_pay_admin_ duplicate warning when user already received 30.0 recently -> blocks 1-click approve button
        with bot.DB_LOCK:
            bot.PENDING_PAYMENTS["pay_ntf_dup"] = {
                "user_id": uid_ntf, "amount": 30.0, "amount_egp": 30.0, "currency": "EGP",
                "phone": "01033344455", "method": "فودافون كاش", "status": "pending", "time": time.time()
            }
        sent_log.clear()
        call_ntf_dup = types.SimpleNamespace(
            id="cb_ntf2", data="notify_pay_admin_pay_ntf_dup",
            from_user=types.SimpleNamespace(username="u_ntf"),
            message=types.SimpleNamespace(chat=types.SimpleNamespace(id=int(uid_ntf)), message_id=802)
        )
        bot.handle_notify_pay_admin_cb(call_ntf_dup)
        adm_alerts = [m for m in sent_log if m[0] == str(bot.ADMIN_ALERT_CHAT_ID) or m[0] == str(bot.ADMIN_ID)]
        assert adm_alerts and "تنبيه تكرار محتمل" in adm_alerts[-1][1]
        ntf_kb = [btn.callback_data for row in adm_alerts[-1][2].keyboard for btn in row if btn.callback_data]
        assert not any(c.startswith("admin_approve_") for c in ntf_kb) and bot.get_user(uid_ntf)["balance"] == 30.0

        # 13) pay_aprv_ supersedes other pending reqs of same user AND /admin/api/deposit atomic idempotency
        uid_aprv = "910000007"
        uid_dash = "910000009"
        with bot.DB_LOCK:
            bot.PENDING_PAYMENTS["pay_aprv_once"] = {
                "user_id": uid_aprv, "amount": 30.0, "amount_egp": 30.0, "currency": "EGP",
                "phone": "01099887766", "method": "فودافون كاش", "status": "pending", "time": time.time()
            }
            bot.PENDING_PAYMENTS["pay_aprv_stale"] = {
                "user_id": uid_aprv, "amount": 30.0, "amount_egp": 30.0, "currency": "EGP",
                "phone": "01099887766", "method": "فودافون كاش", "status": "pending", "time": time.time()
            }
            bot.PENDING_PAYMENTS["pay_dash_once"] = {
                "user_id": uid_dash, "amount": 25.0, "amount_egp": 25.0, "currency": "EGP",
                "phone": "01011223344", "method": "إنستاباي", "status": "pending", "time": time.time()
            }
        call_pa = types.SimpleNamespace(id="cb_pa", data="pay_aprv_pay_aprv_once", message=types.SimpleNamespace(chat=types.SimpleNamespace(id=int(bot.ADMIN_ID)), message_id=903, text="req", caption=""))
        bot.handle_payment_approval_rejection(call_pa)
        bot.handle_payment_approval_rejection(call_pa)
        assert bot.get_user(uid_aprv)["balance"] == 30.0
        assert bot.PENDING_PAYMENTS["pay_aprv_stale"]["status"] == "superseded"
        with bot.app.test_client() as cli:
            hdrs = {"X-Admin-Key": bot.ADMIN_WEB_TOKEN}
            r_d1 = cli.post("/admin/api/deposit", json={"req_id": "pay_dash_once", "action": "approve"}, headers=hdrs)
            r_d2 = cli.post("/admin/api/deposit", json={"req_id": "pay_dash_once", "action": "approve"}, headers=hdrs)
            assert r_d1.status_code == 200, f"Expected r_d1=200, got {r_d1.status_code}: {r_d1.get_json()}"
            assert r_d2.status_code == 400, f"Expected r_d2=400, got {r_d2.status_code}: {r_d2.get_json()}"
        assert bot.get_user(uid_dash)["balance"] == 25.0

        # 14) AvenorPay _credit_avenor_order actual paid_amt cap + replay block
        uid_avn = "910000008"
        with bot.DB_LOCK:
            bot.PENDING_PAYMENTS["AVN-910000008-1"] = {
                "user_id": uid_avn, "amount": 50.0, "amount_egp": 50.0, "status": "pending", "time": time.time()
            }
        c_avn1, _, amt_avn1, _ = bot._credit_avenor_order("AVN-910000008-1", inv_id="inv1", event_id="ev1", paid_amt=30.0)
        c_avn2, _, _, _ = bot._credit_avenor_order("AVN-910000008-1", inv_id="inv1", event_id="ev2", paid_amt=30.0)
        assert c_avn1 is True and amt_avn1 == 30.0 and c_avn2 is False
        assert bot.get_user(uid_avn)["balance"] == 30.0

        # 15) Exact user-requested flow: send "10" -> prompts for sender phone -> send "01044455566" -> credits 10 ONLY;
        #     plus receipt photo with Arabic numerals "١٠" & spaced wallet "010 2883 5231" -> credits 10 ONLY
        uid_ten = "910000010"
        bot.save_db({uid_ten: {"balance": 0.0, "lang": "ar", "currency": "EGP", "username": "u_ten"}})
        sent_log.clear()
        msg_10 = types.SimpleNamespace(
            message_id=950, chat=types.SimpleNamespace(id=int(uid_ten)),
            from_user=types.SimpleNamespace(username="u_ten"), text="10"
        )
        bot.process_custom_amount(msg_10)
        assert bot._get_pay_sess(uid_ten)["amount"] == 10.0 and bot._get_pay_sess(uid_ten)["awaiting_proof"] is True
        assert any("اكتب الآن رقم الهاتف" in m[1] for m in sent_log if m[0] == uid_ten)
        res_u_ten = bot.process_incoming_payment_notification("VF-Cash\nتم استلام مبلغ 10.00 جنيه من رقم 01044455566 على رقم محفظتك 01028835231.\nرقم العملية: 10101010")
        assert res_u_ten.get("status") == "unclaimed"
        msg_ph10 = types.SimpleNamespace(
            message_id=951, chat=types.SimpleNamespace(id=int(uid_ten)),
            from_user=types.SimpleNamespace(username="u_ten"), text="01044455566", photo=None, caption=""
        )
        bot.receive_payment_proof(msg_ph10)
        assert bot.get_user(uid_ten)["balance"] == 10.0

        img_ten = _make_test_jpeg_bytes((15, 145, 95))
        fake_files["f_ten_receipt"] = img_ten
        bot.verify_receipt_with_ai = lambda b: {
            "is_valid_receipt": True, "is_fake_or_edited": False, "fraud_confidence": 2,
            "status": "success", "amount": "١٠", "currency": "EGP",
            "recipient": "010 2883 5231", "sender": "01044455566", "transaction_id": "TXIMG10",
            "date": time.strftime("%Y-%m-%d %H:%M")
        }
        msg_ten_img = types.SimpleNamespace(
            message_id=952, media_group_id=None, chat=types.SimpleNamespace(id=int(uid_ten)),
            from_user=types.SimpleNamespace(username="u_ten"),
            photo=[types.SimpleNamespace(file_id="f_ten_receipt", file_unique_id="FUID_TEN_10")]
        )
        ok_ten_no_sms = bot.process_receipt_image(uid_ten, "f_ten_receipt", "50", msg_ten_img, session={"amount": 50.0, "method": "فودافون كاش"})
        assert ok_ten_no_sms is False and bot.get_user(uid_ten)["balance"] == 10.0, "Never approve solely from screenshot"
        res_ten_sms = bot.process_incoming_payment_notification("VF-Cash\nتم استلام مبلغ 10.00 جنيه من رقم 01044455566 على رقم محفظتك 01028835231.\nرقم العملية: TXIMG10")
        assert res_ten_sms.get("status") == "success" and bot.get_user(uid_ten)["balance"] == 20.0

        # 16) Notification/app (_ingest_ntfy_event -> NotifyHook) check by sender phone OR transfer reference,
        #     plus rejecting a fake phone/ref that never transferred
        uid_ntfy_ok = "910000011"
        uid_ntfy_fake = "910000012"
        bot.save_db({
            uid_ntfy_ok: {"balance": 0.0, "lang": "ar", "currency": "EGP", "username": "u_ntfy_ok"},
            uid_ntfy_fake: {"balance": 0.0, "lang": "ar", "currency": "EGP", "username": "u_ntfy_fake"},
        })
        ntfy_payload = json.dumps({
            "title": "Vodafone Cash",
            "content": "تم استلام مبلغ 10.00 جنيه من رقم 01285317443 المسجل بإسم عماد على رقم محفظتك 01028835231.\nرصيدك الحالي: 2605.54 جنيه\nرقم العملية: 026533974402"
        }, ensure_ascii=False)
        ing_res = bot._ingest_ntfy_event({"id": "ev_live_test_1", "time": time.time(), "title": "", "message": ntfy_payload})
        assert ing_res and ing_res.get("status") == "unclaimed" and float(ing_res.get("amount") or 0) == 10.0

        # Check verify_transfer_proof_from_notifications BEFORE claiming: real phone & real ref -> found=True; fake -> found=False
        chk_real_ph = bot.verify_transfer_proof_from_notifications("01285317443", sync_ntfy=False)
        chk_real_ref = bot.verify_transfer_proof_from_notifications("026533974402", sync_ntfy=False)
        chk_fake = bot.verify_transfer_proof_from_notifications("01099988877", sync_ntfy=False)
        assert chk_real_ph["found"] and chk_real_ph["status"] == "unclaimed" and chk_real_ph["amount"] == 10.0
        assert chk_real_ref["found"] and chk_real_ref["status"] == "unclaimed" and chk_real_ref["amount"] == 10.0
        assert (not chk_fake["found"]) and chk_fake["status"] == "not_found" and chk_fake["amount"] == 0.0

        # Fake user submits phone that NEVER transferred -> balance MUST remain 0.0
        bot.process_custom_amount(types.SimpleNamespace(message_id=960, chat=types.SimpleNamespace(id=int(uid_ntfy_fake)), from_user=types.SimpleNamespace(username="u_ntfy_fake"), text="10"))
        bot.receive_payment_proof(types.SimpleNamespace(message_id=961, chat=types.SimpleNamespace(id=int(uid_ntfy_fake)), from_user=types.SimpleNamespace(username="u_ntfy_fake"), text="01099988877", photo=None, caption=""))
        assert bot.get_user(uid_ntfy_fake)["balance"] == 0.0, "Fake sender phone without notification must get 0.0"

        # Real user submits transaction reference number 026533974402 -> matched against notification -> credits 10.0 ONLY
        bot.process_custom_amount(types.SimpleNamespace(message_id=962, chat=types.SimpleNamespace(id=int(uid_ntfy_ok)), from_user=types.SimpleNamespace(username="u_ntfy_ok"), text="50"))
        bot.receive_payment_proof(types.SimpleNamespace(message_id=963, chat=types.SimpleNamespace(id=int(uid_ntfy_ok)), from_user=types.SimpleNamespace(username="u_ntfy_ok"), text="026533974402", photo=None, caption=""))
        assert bot.get_user(uid_ntfy_ok)["balance"] == 10.0, "Transfer ref match must credit exact 10.0 from SMS notification"
        chk_after = bot.verify_transfer_proof_from_notifications("01285317443", sync_ntfy=False)
        assert chk_after["found"] and chk_after["status"] == "already_credited" and chk_after["uid"] == uid_ntfy_ok

        # 17) Switching from start_recharge -> recharge_gate_egp -> preset 5 EGP clears prior step handlers
        #     so entering 01229433024 NEVER triggers duplicate "المبلغ يجب أن يكون بين 5 و 50,000 جنيه" errors
        uid_clr = "910000013"
        bot.save_db({uid_clr: {"balance": 0.0, "lang": "ar", "currency": "EGP", "username": "u_clr"}})
        step_registry = {}
        orig_clear = fake_bot.clear_step_handler_by_chat_id
        orig_reg = fake_bot.register_next_step_handler_by_chat_id
        fake_bot.clear_step_handler_by_chat_id = lambda cid: step_registry.__setitem__(str(cid), [])
        fake_bot.register_next_step_handler_by_chat_id = lambda cid, fn, *a, **kw: step_registry.setdefault(str(cid), []).append(fn)
        try:
            bot.start_recharge(types.SimpleNamespace(chat=types.SimpleNamespace(id=int(uid_clr)), text="⚡ شحن الرصيد"))
            bot.handle_recharge_gate_egp(types.SimpleNamespace(id="cb_g", message=types.SimpleNamespace(chat=types.SimpleNamespace(id=int(uid_clr)), message_id=970)))
            bot.recharge_amount_handler(types.SimpleNamespace(id="cb_5", data="recharge_amt_5", message=types.SimpleNamespace(chat=types.SimpleNamespace(id=int(uid_clr)), message_id=971)))
            handlers_now = step_registry.get(uid_clr, [])
            assert handlers_now == [bot.receive_payment_proof], f"Expected single receive_payment_proof handler, got {handlers_now}"
            sent_log.clear()
            msg_012 = types.SimpleNamespace(message_id=972, chat=types.SimpleNamespace(id=int(uid_clr)), from_user=types.SimpleNamespace(username="u_clr"), text="01229433024", photo=None, caption="")
            for fn in list(handlers_now):
                fn(msg_012)
            assert not any("المبلغ يجب أن يكون بين 5" in m[1] for m in sent_log), f"Got stale amount error: {sent_log}"
            assert bot.get_user(uid_clr)["balance"] == 0.0
        finally:
            fake_bot.clear_step_handler_by_chat_id = orig_clear
            fake_bot.register_next_step_handler_by_chat_id = orig_reg

        print("[PASS] Recharge, AI receipt OCR, ntfy ref/phone check & anti-double-credit tests (17/17)")
    finally:
        fake_bot.send_message = orig_send
        fake_bot.edit_message_text = orig_edit
        fake_bot.send_photo = orig_send_photo
        fake_bot.edit_message_caption = orig_edit_cap
        fake_bot.answer_callback_query = orig_ans
        fake_bot.get_file = orig_get_file
        fake_bot.download_file = orig_dl_file
        fake_bot.clear_step_handler_by_chat_id = orig_clear_step
        bot.verify_receipt_with_ai = orig_ai_verify
        bot._reconcile_delayed_payments = orig_reconcile
        bot._request_live_bot_data_sync = orig_sync_req


def check_visits_branding_and_styles():
    """Verify bot visit tracking, bot/group branding APIs, design packs, frames, and stickers."""
    import base64
    from types import SimpleNamespace
    import bot
    orig_sync_req = bot._request_live_bot_data_sync
    bot._request_live_bot_data_sync = lambda: None
    orig_set_name = getattr(bot.bot, "set_my_name", None)
    orig_set_desc = getattr(bot.bot, "set_my_description", None)
    orig_set_sdesc = getattr(bot.bot, "set_my_short_description", None)
    orig_set_chat_title = getattr(bot.bot, "set_chat_title", None)
    orig_set_chat_desc = getattr(bot.bot, "set_chat_description", None)
    orig_set_chat_photo = getattr(bot.bot, "set_chat_photo", None)
    orig_get_avail = bot.get_available_services
    calls = {"my_name": [], "chat_title": [], "chat_photo": []}
    try:
        bot.bot.set_my_name = lambda name="": calls["my_name"].append(name) or True
        bot.bot.set_my_description = lambda description="": True
        bot.bot.set_my_short_description = lambda short_description="": True
        bot.bot.set_chat_title = lambda cid, title="": calls["chat_title"].append((cid, title)) or True
        bot.bot.set_chat_description = lambda cid, description="": True
        bot.bot.set_chat_photo = lambda cid, photo=None: calls["chat_photo"].append((cid, hasattr(photo, "read"))) or True
        bot.get_available_services = lambda *a, **kw: [{"id": "1", "name": "ChatGPT Plus", "category": "AI", "stock": 5, "price_egp": 250.0}]

        # 1. Bot visit tracking via middleware helper & _record_visit_hit
        u_obj = SimpleNamespace(id=9900011, username="visit_tester", first_name="Visit", last_name="Tester", language_code="ar", is_bot=False)
        bot._BOT_VISIT_DEDUP_TS.pop("9900011", None)
        bot._track_tg_update_visit(u_obj, action="/start (direct)", source="direct", force_count=True)
        v_hit = bot._record_visit_hit("web_abc", is_ping=False, source="web")
        assert v_hit["bot_total"] >= 1 and v_hit["bot_today"] >= 1, f"Unexpected bot visit stats: {v_hit}"

        client = bot.app.test_client()
        hdrs = {"X-Admin-Key": bot.ADMIN_WEB_TOKEN}

        # 2. Bot & group branding update (including base64 photo upload + custom welcome text)
        tiny_png_b64 = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 24).decode("ascii")
        rb = client.post("/admin/api/bot-branding", headers=hdrs, json={
            "store_name": "TEST BRAND STORE",
            "bot_name": "SmartTestBot",
            "bot_short_description": "Best AI & Digital Store",
            "bot_description": "Instant digital delivery 24/7",
            "welcome_custom_text": "أهلاً {bal} في متجر الاختبار",
            "bot_logo_data": tiny_png_b64,
            "welcome_banner_data": tiny_png_b64,
            "required_group": "@gaminipro",
            "group_title": "Gamini Pro Official",
            "group_description": "Official offers & updates",
            "group_photo_data": tiny_png_b64,
        })
        assert rb.status_code == 200 and rb.get_json().get("status") == "ok", f"Branding POST failed: {rb.get_data(as_text=True)}"
        assert calls["my_name"] == ["SmartTestBot"]
        assert len(calls["chat_title"]) == 1 and calls["chat_title"][0][1] == "Gamini Pro Official"
        assert len(calls["chat_photo"]) == 1 and calls["chat_photo"][0][1] is True
        assert bot._get_store_name() == "TEST BRAND STORE"
        assert client.get("/api/public/asset/welcome_banner").status_code == 200
        assert client.get("/api/public/asset/bot_logo").status_code == 200

        # 3. Complete Design Pack + Card Frame + Stickers + Dash Theme/Shape persistence
        rs = client.post("/admin/api/bot-style", headers=hdrs, json={"design_pack": "pack_vip_gold"})
        assert rs.status_code == 200
        bs_cfg = rs.get_json().get("bot_style") or {}
        assert bs_cfg.get("theme") == "luxury_gold" and bs_cfg.get("bot_card_frame") == "vip_gold", f"Design pack not applied: {bs_cfg}"

        rstk = client.post("/admin/api/stickers", headers=hdrs, json={"stickers": {"welcome": "CAACAgIAAxkBAAIBTestSticker"}})
        assert rstk.status_code == 200 and rstk.get_json()["stickers"].get("welcome") == "CAACAgIAAxkBAAIBTestSticker"

        r_app = client.post("/admin/api/site-appearance", headers=hdrs, json={"dash_theme": "emerald_matrix", "dash_shape": "glass_cockpit"})
        assert r_app.status_code == 200 and r_app.get_json().get("dash_theme") == "emerald_matrix"

        # 4. Separated visits + group members + join/leave + new user report
        orig_get_cnt = getattr(bot.bot, "get_chat_member_count", None)
        orig_get_chat = getattr(bot.bot, "get_chat", None)
        bot.bot.get_chat_member_count = lambda cid: 542
        bot.bot.get_chat = lambda cid: SimpleNamespace(title="Gamini Pro Official", description="Offers", username="gaminipro")
        try:
            bot.get_user(9900022, "newbie_99")
            j_u = SimpleNamespace(id=9900033, username="joiner_1", first_name="Ali", last_name="", is_bot=False)
            l_u = SimpleNamespace(id=9900044, username="leaver_1", first_name="Omar", last_name="", is_bot=False)
            ch_obj = SimpleNamespace(id=-1001234, title="Gamini Pro Official", username="gaminipro")
            bot._record_group_member_event("join", j_u, ch_obj)
            bot._record_group_member_event("leave", l_u, ch_obj)
            bot._record_visit_hit("web_visitor_1", is_ping=False, source="web", meta={"page": "المتجر", "device": "كمبيوتر"})
            bot._record_visit_hit("admin_dash", is_ping=True, source="web")

            st_res = client.get("/admin/api/state?refresh=1", headers=hdrs)
            assert st_res.status_code == 200
            st_json = st_res.get_json()
            assert st_json["stats"]["bot_visits_total"] >= 1
            assert st_json["stats"]["web_visits_total"] >= 1
            assert st_json["stats"]["group_member_count"] == 542
            assert st_json["stats"]["group_joins_today"] >= 1
            assert st_json["stats"]["group_leaves_today"] >= 1
            assert st_json["stats"]["new_users_today"] >= 1
            assert len(st_json.get("bot_recent_visits") or []) >= 1
            assert len(st_json.get("web_recent_visits") or []) >= 1
            assert all(w.get("vid") != "admin_dash" for w in (st_json.get("web_recent_visits") or []))
            assert len(st_json.get("daily_traffic_report") or []) == 7
            assert (st_json.get("group_report") or {}).get("member_count") == 542
            assert st_json["bot_recent_visits"][0]["user_id"] == "9900011"
            assert "vip_gold" in (st_json.get("bot_card_frames") or {})
            assert "pack_vip_gold" in (st_json.get("bot_design_packs") or {})
            assert st_json["stickers"].get("welcome") == "CAACAgIAAxkBAAIBTestSticker"
            assert st_json["settings"]["dash_theme"] == "emerald_matrix"
            assert st_json["settings"]["dash_shape"] == "glass_cockpit"
            r_grp = client.get("/admin/api/group-report?refresh=1", headers=hdrs)
            assert r_grp.status_code == 200 and r_grp.get_json()["group_report"]["member_count"] == 542
            adm_page = client.get("/admin").get_data(as_text=True)
            assert "/docs/hero_ai.jpg" in adm_page and "/api/poster/" in adm_page, "Expected rewritten /admin asset paths"

            # 5. Legacy visits + existing DB users merge seamlessly with new hits
            db_pre = bot.load_db()
            for idx_old in range(5):
                db_pre[f"88000{idx_old}"] = {"balance": 10.0, "lang": "ar", "username": f"old_user_{idx_old}"}
            bot.save_db(db_pre)
            leg_v = bot.load_json_file(bot.VISITS_FILE, {})
            leg_v.pop("bot_legacy_base", None)
            leg_v.pop("web_legacy_base", None)
            leg_v["total"] = int(leg_v.get("total", 0)) + 25
            leg_v["daily"]["2026-12-05"] = 12
            bot.save_json_file(bot.VISITS_FILE, leg_v)
            st_merged = client.get("/admin/api/state", headers=hdrs).get_json()
            assert st_merged["stats"]["bot_visits_total"] >= len(db_pre), f"Expected legacy users merged into bot total: {st_merged['stats']}"
            assert st_merged["stats"]["web_visits_total"] >= 13, f"Expected legacy web visits merged: {st_merged['stats']}"
            assert st_merged["stats"]["visits_total"] == st_merged["stats"]["bot_visits_total"] + st_merged["stats"]["web_visits_total"]
            assert any(r.get("entry") == "سابق" for r in st_merged.get("bot_recent_visits") or [])
            print("[PASS] Bot/Web separated visits, legacy merge, group members, joins/leaves, branding & styles tests")
        finally:
            if orig_get_cnt is not None: bot.bot.get_chat_member_count = orig_get_cnt
            if orig_get_chat is not None: bot.bot.get_chat = orig_get_chat
    finally:
        bot._request_live_bot_data_sync = orig_sync_req
        bot.get_available_services = orig_get_avail
        if orig_set_name is not None: bot.bot.set_my_name = orig_set_name
        if orig_set_desc is not None: bot.bot.set_my_description = orig_set_desc
        if orig_set_sdesc is not None: bot.bot.set_my_short_description = orig_set_sdesc
        if orig_set_chat_title is not None: bot.bot.set_chat_title = orig_set_chat_title
        if orig_set_chat_desc is not None: bot.bot.set_chat_description = orig_set_chat_desc
        if orig_set_chat_photo is not None: bot.bot.set_chat_photo = orig_set_chat_photo


def check_arabic_ocr_and_live_sales():
    import bot
    from smart_core.text_utils import _normalize_ai_receipt_dict, _parse_receipt_ocr_text

    # 1. Bilingual OCR & Arabic-Indic numeral receipt parsing (Ana Vodafone screenshot regression)
    ar_ocr_sample = (
        "لقد تم الدفع بنجاح!\n"
        "٧٧٠ جنيه\n"
        "اجمالي المبلغ\n"
        "من\n"
        "٠١٠٦٨١٥٠٨٩٤\n"
        "إلي\n"
        "٠١٠٢٨٨٣٥٢٣١\n"
        "عماد ع******** ا*** م***\n"
        "الرسوم ٠ جنيه\n"
        "الإجمالي ٧٧٠ جنيه\n"
    )
    parsed_ar = _parse_receipt_ocr_text(ar_ocr_sample, admin_wallet="01028835231")
    assert parsed_ar is not None
    assert parsed_ar["amount"] == 770.0, f"Expected 770.0 from Arabic numerals, got {parsed_ar}"
    assert parsed_ar["sender"] == "01068150894", f"Expected sender 01068150894, got {parsed_ar}"
    assert parsed_ar["recipient"] == "01028835231", f"Expected recipient 01028835231, got {parsed_ar}"
    assert parsed_ar["status"] == "success" and parsed_ar["is_valid_receipt"] is True
    assert parsed_ar["ai_source"] == "ocr_fallback"

    en_ocr_sample = (
        "Transfer Successful!\n"
        "Total Amount: 1,250.50 EGP\n"
        "From: 01099887766\n"
        "To: 01028835231\n"
        "Fees: 0 EGP\n"
        "Ref: VFC998877\n"
    )
    parsed_en = _parse_receipt_ocr_text(en_ocr_sample, admin_wallet="01028835231")
    assert parsed_en["amount"] == 1250.5, f"Expected 1250.5, got {parsed_en}"
    assert parsed_en["sender"] == "01099887766"
    assert parsed_en["transaction_id"] == "VFC998877"

    norm_ai = _normalize_ai_receipt_dict({"amount": "٧٧٠", "sender": "٠١٠٦٨١٥٠٨٩٤", "recipient": "٠١٠٢٨٨٣٥٢٣١"})
    assert norm_ai["amount"] == 770.0 and norm_ai["sender"] == "01068150894"

    # 2. Phone-first matching across 6h window + masked SMS phone
    assert bot._match_tx_ident_and_amt(
        "01068150894", "01068150894", "01068150894", 770, 770,
        "0106***0894", "", "", "تم استلام 770 جنيه من 0106***0894", 770.0
    ) is True

    # 3. process_receipt_image phone-first match (even with non-numeric caption) & admin amount prefill
    class _MsgObj:
        def __init__(self, uid, uname="tester", mid=90):
            self.chat = types.SimpleNamespace(id=uid)
            self.from_user = types.SimpleNamespace(id=uid, username=uname, first_name=uname)
            self.message_id = mid
            self.photo = [types.SimpleNamespace(file_id="ph_ocr_1", file_unique_id="u_ocr_1")]
            self.media_group_id = None

    sent_photos = []
    orig_send_photo = bot.bot.send_photo
    orig_send_msg = bot.bot.send_message
    orig_edit_msg = bot.bot.edit_message_text
    orig_get_file = bot.bot.get_file
    orig_dl_file = bot.bot.download_file
    orig_verify_ai = bot.verify_receipt_with_ai
    orig_reconcile = bot._reconcile_delayed_payments
    orig_sync_req = bot._request_live_bot_data_sync

    try:
        bot.bot.send_message = lambda chat_id, text, **kw: types.SimpleNamespace(message_id=501)
        bot.bot.edit_message_text = lambda *a, **kw: None
        bot.bot.get_file = lambda fid: types.SimpleNamespace(file_path="photos/fake.jpg")
        bot.bot.download_file = lambda p: b"\x89PNG\r\n\x1a\n" + (b"A" * 4096)
        bot.bot.send_photo = lambda cid, ph, caption="", **kw: sent_photos.append(caption)
        bot._reconcile_delayed_payments = lambda *a, **kw: None
        bot._request_live_bot_data_sync = lambda: None
        bot.verify_receipt_with_ai = lambda img_b: dict(parsed_ar)

        # Case A: OCR fallback WITHOUT notification yet -> PENDING_PAYMENTS must prefill 770 & 01068150894
        uid_ocr_a = 8810101
        bot.get_user(uid_ocr_a)
        msg_a = _MsgObj(uid_ocr_a)
        res_a = bot.process_receipt_image(uid_ocr_a, "ph_a1", "لو سمحت شحن", msg_a, session={"amount": 770, "method": "فودافون كاش"})
        assert res_a is False
        assert any("770 جنيه" in c and "01068150894" in c for c in sent_photos), f"Expected 770 & phone in admin caption: {sent_photos}"
        pend_a = [v for v in bot.PENDING_PAYMENTS.values() if str(v.get("user_id")) == str(uid_ocr_a)]
        assert pend_a and pend_a[-1]["amount"] == 770.0 and pend_a[-1]["phone"] == "01068150894"

        # Case B: OCR fallback WITH matching unclaimed phone notification -> instant auto-credit (+770 EGP)!
        uid_ocr_b = 8810102
        bot.get_user(uid_ocr_b)
        bal_before = float(bot.get_user(uid_ocr_b).get("balance") or 0)
        with bot.DB_LOCK:
            bot.UNCLAIMED_PAYMENTS["vfc_ocr_test_770"] = {
                "tx_id": "vfc_ocr_test_770",
                "amount": 770.0,
                "phone": "01068150894",
                "sender": "01068150894",
                "ref": "REF770TEST",
                "source": "PhoneSMS",
                "time": time.time() - 7200,  # 2h ago (> 30m old window, within new 6h window)
                "text": "تم استلام 770 جنيه من 01068150894",
            }
        msg_b = _MsgObj(uid_ocr_b)
        msg_b.photo = [types.SimpleNamespace(file_id="ph_ocr_2", file_unique_id="u_ocr_2")]
        bot.bot.download_file = lambda p: b"\x89PNG\r\n\x1a\n" + (b"B" * 4096)
        res_b = bot.process_receipt_image(uid_ocr_b, "ph_b2", "تمام حولت", msg_b, session={"amount": 770, "method": "فودافون كاش"})
        assert res_b is True, "Expected phone-matched OCR receipt to auto-credit!"
        bal_after = float(bot.get_user(uid_ocr_b).get("balance") or 0)
        assert abs((bal_after - bal_before) - 770.0) < 0.01, f"Expected +770 credit, got {bal_after - bal_before}"

        # 4. Dashboard live sales catch-all: USER_ORDERS missing order_id + /admin/api/orders/add-manual
        with bot.DB_LOCK:
            bot.USER_ORDERS.setdefault("991122", []).append({
                "service_name": "ChatGPT Plus SilentOrderTest",
                "price": 195,
                "status": "completed",
                "date": bot._format_egypt_time(time.time())[:16],
            })
        client = bot.app.test_client()
        hdrs = {"X-Admin-Key": bot.ADMIN_WEB_TOKEN}
        st_pre = client.get("/admin/api/state", headers=hdrs).get_json()
        assert any(o.get("items_summary") == "ChatGPT Plus SilentOrderTest" for o in st_pre.get("orders") or []), "Order missing order_id was dropped!"

        man_resp = client.post(
            "/admin/api/orders/add-manual",
            json={"service_name": "Manual Sale Test", "price": 320, "user_id": "554433"},
            headers=hdrs,
        )
        assert man_resp.status_code == 200 and man_resp.get_json().get("status") == "ok"
        st_post = client.get("/admin/api/state", headers=hdrs).get_json()
        assert any(o.get("items_summary") == "Manual Sale Test" and float(o.get("total") or 0) == 320.0 for o in st_post.get("orders") or [])
        assert any("Manual Sale Test" in (a.get("details") or "") for a in st_post.get("live_activity") or [])

        # 5. Provider balance top-up auto-sync & low-balance alert auto-clear
        orig_req_get = bot.requests.get
        try:
            bot._PROVIDER_BAL_STATE["balance_egp"] = 12.0
            bot._PROVIDER_BAL_STATE["last_checked"] = 0.0
            bot._PROVIDER_LOW_BALANCE_ALERT.update({
                "active": True,
                "message": "رصيد المزود غير كافٍ (ChatGPT)",
                "at": "2026-12-06 16:23",
                "alert_balance": 12.0,
                "needed_egp": 195.0,
            })
            bot.requests.get = lambda *a, **kw: types.SimpleNamespace(
                status_code=200,
                json=lambda: {"balance_egp": 512.0, "balance_usdt": 9.5}
            )
            st_sync = bot._sync_provider_balance_state(force=True, notify_topup=False)
            assert st_sync["balance_egp"] == 512.0
            assert bot._PROVIDER_LOW_BALANCE_ALERT["active"] is False, "Expected low balance alert to clear automatically after top-up!"
            assert (st_sync.get("last_topup") or {}).get("diff") == 500.0
            sync_r = client.post("/admin/api/provider/sync-balance", json={"clear_if_funded": True}, headers=hdrs)
            assert sync_r.status_code == 200 and sync_r.get_json().get("provider_balance") == 512.0
            bot._PROVIDER_LOW_BALANCE_ALERT["active"] = True
            dis_r = client.post("/admin/api/provider/dismiss-alert", json={}, headers=hdrs)
            assert dis_r.status_code == 200 and bot._PROVIDER_LOW_BALANCE_ALERT["active"] is False
        finally:
            bot.requests.get = orig_req_get

        # 6. Promo Campaigns (save with bot+group link, coupon, attribution, sale, publish, delete)
        orig_bot_send = bot.bot.send_message
        try:
            bot._BOT_UNAME_CACHE["uname"] = "TheSmartServices_bot"
            camp_r = client.post(
                "/admin/api/campaigns/save",
                json={
                    "name": "حملة الذكاء الاصطناعي",
                    "slug": "ai_test_camp",
                    "category": "ai",
                    "group_link": "https://t.me/gaminipro",
                    "target_channel": "@ai_egypt_group",
                    "coupon_code": "AITEST15",
                    "discount_percent": 15,
                    "auto_coupon": True,
                },
                headers=hdrs,
            )
            assert camp_r.status_code == 200
            c_data = camp_r.get_json()
            assert c_data.get("status") == "ok" and c_data.get("slug") == "ai_test_camp"
            assert "https://t.me/TheSmartServices_bot?start=ai_test_camp" in c_data["campaign"]["ad_text"]
            assert "https://t.me/gaminipro" in c_data["campaign"]["ad_text"]
            assert "AITEST15" in bot.COUPONS and float(bot.COUPONS["AITEST15"]["value"]) == 15.0

            # Simulate user joining via ?start=ai_test_camp then completing a purchase
            uid_camp = "77445511"
            bot.get_user(uid_camp, "camp_buyer")
            bot._record_campaign_attribution(uid_camp, "ai_test_camp", is_new_user=True)
            bot._record_campaign_sale(uid_camp, 240.0)
            st_c = client.get("/admin/api/state", headers=hdrs).get_json()
            found_c = next((c for c in (st_c.get("promo_campaigns") or []) if c.get("slug") == "ai_test_camp"), None)
            assert found_c is not None and found_c["visits"] >= 1 and found_c["unique_users"] >= 1
            assert found_c["orders_count"] >= 1 and found_c["revenue_egp"] >= 240.0

            sent_pub = []
            bot.bot.send_message = lambda cid, txt, **kw: sent_pub.append((cid, txt, kw.get("reply_markup")))
            pub_r = client.post("/admin/api/campaigns/publish", json={"slug": "ai_test_camp"}, headers=hdrs)
            assert pub_r.status_code == 200 and sent_pub
            assert "https://t.me/gaminipro" in sent_pub[0][1]

            del_c = client.post("/admin/api/campaigns/delete", json={"slug": "ai_test_camp"}, headers=hdrs)
            assert del_c.status_code == 200 and "ai_test_camp" not in bot.PROMO_CAMPAIGNS

            # 7. Suggested Groups Hub actions (add_custom, mark_joined, mark_posted, post_via_bot, remove_custom)
            st_sg = client.get("/admin/api/state", headers=hdrs).get_json()
            assert len(st_sg.get("suggested_groups") or []) >= 15
            assert sum(1 for g in (st_sg.get("suggested_groups") or []) if g.get("kind") == "open_group") >= 15
            add_g = client.post(
                "/admin/api/campaigns/group-action",
                json={"action": "add_custom", "handle": "@test_ai_egypt", "title": "جروب اختبار AI", "category": "ai"},
                headers=hdrs,
            )
            assert add_g.status_code == 200 and any(g["handle"] == "@test_ai_egypt" for g in add_g.get_json()["suggested_groups"])
            mj_g = client.post("/admin/api/campaigns/group-action", json={"action": "mark_joined", "handle": "@test_ai_egypt"}, headers=hdrs)
            assert mj_g.status_code == 200 and next(g for g in mj_g.get_json()["suggested_groups"] if g["handle"] == "@test_ai_egypt")["status"] == "joined"
            mp_g = client.post("/admin/api/campaigns/group-action", json={"action": "mark_posted", "handle": "@test_ai_egypt"}, headers=hdrs)
            assert mp_g.status_code == 200 and "grp_test_ai_egypt" in bot.PROMO_CAMPAIGNS
            sent_pub.clear()
            pb_g = client.post("/admin/api/campaigns/group-action", json={"action": "post_via_bot", "handle": "@gaminipro"}, headers=hdrs)
            assert pb_g.status_code == 200 and pb_g.get_json().get("posted_by_bot") is True and sent_pub
            rm_g = client.post("/admin/api/campaigns/group-action", json={"action": "remove_custom", "handle": "@test_ai_egypt"}, headers=hdrs)
            assert rm_g.status_code == 200 and not any(g["handle"] == "@test_ai_egypt" for g in rm_g.get_json()["suggested_groups"])
        finally:
            bot.bot.send_message = orig_bot_send

        # 8. Complete E-Commerce Upgrade (bundles, qty fix, loyalty, invoices IDOR check, verified reviews, abandoned cart, subscriptions)
        from smart_core.ecommerce import parse_duration_days, calculate_loyalty_award, calculate_loyalty_redemption
        assert parse_duration_days("3 أشهر") == 90 and parse_duration_days("سنة كاملة (12 شهر)") == 365
        assert calculate_loyalty_award(255) == 25
        pts_u, disc_u = calculate_loyalty_redemption(100, 30.0)
        assert pts_u == 60 and disc_u == 15.0  # capped at 50% of 30 EGP

        orig_get_avail = bot.get_available_services
        orig_bot_send2 = bot.bot.send_message
        try:
            bot.get_available_services = lambda include_unavailable=False, force_refresh=False: [
                {"id": "101", "product_id": "101", "name": "ChatGPT Plus 1 Month", "category": "ChatGPT", "price_egp": 200.0, "stock": 5, "duration": "شهر"},
                {"id": "102", "product_id": "102", "name": "CapCut Pro 1 Month", "category": "Capcut", "price_egp": 100.0, "stock": 5, "duration": "شهر"},
            ]
            store_p = client.get("/api/public/store").get_json()
            assert len(store_p.get("bundles") or []) >= 1 and "loyalty_rate" in store_p

            uid_ec = "77990011"
            with bot.DB_LOCK:
                db = bot.load_db()
                db[uid_ec] = {"balance": 1000.0, "loyalty_points": 40, "lang": "ar", "username": "ec_buyer", "referrals_count": 2}
                bot.save_db(db)
                bot.USER_ORDERS[uid_ec] = [{
                    "order_id": "ORD-SUB-1", "service_id": "101", "service_name": "ChatGPT Plus 1 Month",
                    "price": 200.0, "status": "completed", "date": bot._format_egypt_time(time.time() - 27 * 86400)[:16]
                }]

            bot.bot.send_message = lambda *a, **kw: None
            # Abandoned cart save -> cleared on checkout
            ab_r = client.post("/api/public/abandoned-cart", json={"telegram_id": uid_ec, "items": [{"id": "101", "name": "ChatGPT Plus 1 Month", "qty": 2, "price": 200}]})
            assert ab_r.status_code == 200 and uid_ec in bot.ABANDONED_CARTS

            # Checkout with qty=2 and gateway pending_verification
            chk_r = client.post("/api/public/checkout", json={
                "items": [{"id": "101", "qty": 2, "quantity": 2}],
                "payment_method": "vodafone",
                "telegram_id": uid_ec,
                "customer_name": "Ec Buyer",
                "customer_contact": "01011223344",
                "use_loyalty_points": True
            })
            assert chk_r.status_code == 200
            chk_d = chk_r.get_json()
            # 2 * price_egp (with markup/custom) -> verify invoice IDOR protection
            bad_inv = client.get(f"/api/public/invoice/{chk_d['order_id']}?uid=9999999")
            assert bad_inv.status_code == 403
            ok_inv = client.get(f"/api/public/invoice/{chk_d['order_id']}?uid={uid_ec}&format=html")
            assert ok_inv.status_code == 200 and "فاتورة طلب إلكترونية" in ok_inv.get_data(as_text=True)
            assert uid_ec not in bot.ABANDONED_CARTS  # cleared automatically on checkout

            # Verified buyer reviews only: non-buyer 403, real buyer 200
            bad_rev = client.post("/api/public/reviews", json={"telegram_id": "888888", "service_id": "101", "rating": 5, "comment": "fake"})
            assert bad_rev.status_code == 403
            ok_rev = client.post("/api/public/reviews", json={"telegram_id": uid_ec, "service_id": "101", "rating": 5, "comment": "خدمة ممتازة وتسليم سريع"})
            assert ok_rev.status_code == 200
            rev_id = ok_rev.get_json()["review"]["id"]
            revs_list = client.get("/api/public/reviews/101").get_json()
            assert revs_list["count"] >= 1

            # Customer Dashboard summary + Admin remind + review delete
            u_sum = client.get(f"/api/public/user/{uid_ec}").get_json()
            assert u_sum["found"] is True and u_sum["loyalty_points"] == 40 and len(u_sum["subscriptions"]) >= 1
            sub_rem = client.post("/admin/api/subscriptions/remind", json={"user_id": uid_ec, "order_id": "ORD-SUB-1", "service_name": "ChatGPT Plus", "expires_at": "2026-12-10", "service_id": "101"}, headers=hdrs)
            assert sub_rem.status_code == 200
            del_rev = client.post("/admin/api/reviews/delete", json={"review_id": rev_id, "service_id": "101"}, headers=hdrs)
            assert del_rev.status_code == 200
            st_fin = client.get("/admin/api/state", headers=hdrs).get_json()
            assert "reports" in st_fin and "subscriptions" in st_fin and "wallet_transactions" in st_fin
        finally:
            bot.get_available_services = orig_get_avail
            bot.bot.send_message = orig_bot_send2
        print("[PASS] Arabic/English OCR, phone-first matching, live sales, provider sync & promo campaigns tests")
    finally:
        bot.bot.send_photo = orig_send_photo
        bot.bot.send_message = orig_send_msg
        bot.bot.edit_message_text = orig_edit_msg
        bot.bot.get_file = orig_get_file
        bot.bot.download_file = orig_dl_file
        bot.verify_receipt_with_ai = orig_verify_ai
        bot._reconcile_delayed_payments = orig_reconcile
        bot._request_live_bot_data_sync = orig_sync_req


def check_frontend_files():
    secret_patterns = (
        r"ghp_[A-Za-z0-9]{20,}",
        r"bk_[A-Za-z0-9]{15,}",
        r"\b\d{8,10}:[A-Za-z0-9_-]{30,}\b",
        r"AIza[A-Za-z0-9_-]{30,}",
    )
    for rel in ("docs/index.html", "docs/admin.html", "docs/sync.js"):
        full = os.path.join(ROOT, rel)
        txt = open(full, encoding="utf-8").read()
        for pat in secret_patterns:
            assert not re.search(pat, txt), f"Secret pattern found in {rel}: {pat}"
        if rel.endswith(".html"):
            ids = re.findall(r"""\bid=['"]([^'"]+)['"]""", txt)
            dups = {k: v for k, v in Counter(ids).items() if v > 1}
            assert not dups, f"Duplicate DOM IDs in {rel}: {dups}"
            scripts = re.findall(r"<script(\s[^>]*)?>([\s\S]*?)</script>", txt, flags=re.I)
            for idx, (attrs, sc) in enumerate(scripts):
                if not sc.strip():
                    continue
                if attrs and "application/ld+json" in attrs.lower():
                    json.loads(sc)
                    continue
                with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
                    tf.write(sc)
                    tp = tf.name
                r = subprocess.run(["node", "--check", tp], capture_output=True, text=True)
                os.unlink(tp)
                assert r.returncode == 0, f"JS syntax error in {rel} script #{idx}: {r.stderr}"
    idx_txt = open(os.path.join(ROOT, "docs/index.html"), encoding="utf-8").read()
    for token in (
        "/api/public/store", "/api/public/checkout", "/api/public/coupon",
        "/api/public/order/", "/api/public/tickets", "srvMaxPrice", "srvDurFilter",
        "openPolicyModal", "applySiteLang", "og:title", "application/ld+json",
        "hubTabOrders", "srvSearchSuggest", "chkStep3",
        "userModeBtn", "mobileNavDrawer", "loadMoreBtn", "prefers-reduced-motion",
        "OFFICIAL_DEMO_VIDEOS", "playSrvDemoVideo", "viewModeToggle", "recentlyViewedWrap", "setViewMode",
        "videoPlayerModalOverlay", "openVideoModal", "closeVideoModal", "card-watch-btn",
        "productDetailPage", "bundlesSectionWrap", "compareModalOverlay", "useLoyaltyChk",
        "openOrderInvoice", "renderInteractiveDemoHtml", "hubTabSubs", "/api/public/reviews",
        "/api/public/abandoned-cart", "/api/public/invoice/",
        "showSrvInteractiveDemo", "pdpCompareBtn", "pdpWishBtn", "copyProductShareLink", "_CURRENT_PDP_ID",
        "_tCat", "_tFrag", "_updateFxBadge", "setCurrency", "_isEn", "smartservicesbot.pages.dev",
        "seoAboutSection", "_updateSeoItemList", "hreflang", "FAQPage",
        "applySiteAppearance", "checkoutTransferredAmount"
    ):
        assert token in idx_txt, f"Missing expected storefront feature: {token}"
    for seo_rel in ("docs/robots.txt", "docs/sitemap.xml", "docs/_headers"):
        seo_path = os.path.join(ROOT, seo_rel)
        assert os.path.isfile(seo_path) and os.path.getsize(seo_path) > 20, f"Missing/empty SEO file: {seo_rel}"
    bot_src = open(os.path.join(ROOT, "bot.py"), encoding="utf-8").read()
    assert "SERVER_PORT" in bot_src and "_get_store_web_url" in bot_src, "Missing SERVER_PORT/_get_store_web_url in bot.py"
    adm_txt = open(os.path.join(ROOT, "docs/admin.html"), encoding="utf-8").read()
    for token in ("renderAdminAnalyticsChart", "savePublicSiteAppearance", "openDashStudioModal", "applyAdminLang", "ovVideoUrl", "ovGalleryUrls", "ovImgAlt", "onOverrideVideoInput", "ovVideoVerified", "ovVideoShowCard", "csVideoUrl", "csVideoWarn", "recoverOldOrders", "importOrdersBackupFile", "botVisitsTableBody", "brandBotName", "brandGroupTitle", "bsCardFrame", "bsDesignPacksGrid", "bsStickersEditorBox", "reconnectServerBtn", "saveBotBranding", "applyBotDesignPack", "saveBotStickers", "/admin/api/bot-branding", "/admin/api/stickers", "emerald_matrix", "glass_cockpit", "stBotVisitsLive", "stWebVisitsLive", "stGroupMembersLive", "webVisitsTableBody", "grpEventsFeed", "newBotUsersFeed", "dailyTrafficTableBody", "refreshGroupReport", "liveSalesFeed", "toggleManualOrderBtn", "submitManualOrder", "/admin/api/orders/add-manual", "_egyptDateKey", "_LAST_ORDER_COUNT", "stProviderBal", "syncProviderBalance", "dismissProviderAlert", "/admin/api/provider/sync-balance", "/admin/api/provider/dismiss-alert", "tabBtn-campaigns", "campAdText", "campGroupUrl", "savePromoCampaign", "publishPromoCampaign", "/admin/api/campaigns/save", "suggestedGroupsSection", "suggestedGroupsGrid", "renderSuggestedGroups", "joinSuggestedGroup", "copyAndOpenSuggestedGroup", "postToSuggestedGroupViaBot", "/admin/api/campaigns/group-action", "tabBtn-finance", "tab-finance", "adminSubsTableBody", "adminAbandonedCartsBody", "adminWalletTxBody", "adminReviewsBody", "exportWalletTxCsv", "/admin/api/subscriptions/remind", "tabBtn-receipt_ai", "tab-receipt_ai", "rtTemplatesBody", "testReceiptTrainingSample", "saveReceiptTrainingTemplate", "/admin/api/receipt-training/test", "/admin/api/receipt-training/save", "tabBtn-growth", "tab-growth", "growthAnalyticsCanvas", "/admin/api/growth/state", "/admin/api/growth/giveaway/create", "/admin/api/growth/engagement/create", "exportGrowthReportCsv", "gcBtn-ai_suggestions", "gcPanel-ai_suggestions", "gcAiSuggestionsGrid", "refreshAiGrowthSuggestions", "publishAiGrowthSuggestion", "/admin/api/growth/ai-suggestions/refresh", "/admin/api/growth/ai-suggestions/publish", "stPhoneIncomeCount", "masterPhoneFeedCard", "masterPhoneFeedBody", "syncPhoneNotificationsNow", "csDistributorBox", "ovDistributorCostBox", "checkDistributorPriceNow", "updateOverrideProfitPreview", "ovIsActive", "/admin/api/distributor-price-check", "/admin/api/notify-sync", "syncPrimaryPricesBtn", "syncPrimaryProviderPricesNow", "primaryPricesSyncStatus", "/admin/api/provider/sync-prices", "pcProfitCalcBox", "pcProfitPctInput", "pcProfitDetailsBox", "offerModal", "ofProfitPct", "ofProfitBreakdownBox", "applyOfferProfitPreset", "outOfStockAlertBanner", "pricesOutOfStockBanner", "srv-out-of-stock", "_isServiceOutOrUnavail", "pcStockWarningBanner", "ofStockWarningBanner", "disableOffersOnOutOfStock", "showOutOfStockServicesOnly", "stOutOfStockSub", "dismissOutOfStockBanner", "ordRenewalsFilterBtn", "toggleOrdersRenewalFilter", "remindOrderCustomerDm", "due_renewals", "bulkPricingControlCard", "applyBulkPricesAll", "/admin/api/prices/bulk", "PRODUCTION_STORE_URL", "الذهاب للموقع", "adminPublicViewMode", "adminPublicCardStyle", "APPEARANCE_UPDATED"):
        assert token in adm_txt, f"Missing expected admin feature: {token}"
    assert "showToast(" not in adm_txt and ", 'GET'" not in adm_txt and ", 'POST'" not in adm_txt, "Invalid api()/showToast usage in admin.html"
    idx_txt = open(os.path.join(ROOT, "docs/index.html"), encoding="utf-8").read()
    assert "reportStorefrontVisit" in idx_txt, "Missing storefront visit reporting in docs/index.html"
    assert "tab-receipt_ai" not in idx_txt and "/admin/api/receipt-training" not in idx_txt, "Receipt training UI must ONLY appear in admin.html!"
    sync_r = subprocess.run(["node", "--check", os.path.join(ROOT, "docs/sync.js")], capture_output=True, text=True)
    assert sync_r.returncode == 0, f"JS syntax error in docs/sync.js: {sync_r.stderr}"
    print("[PASS] Frontend JS syntax, DOM ID uniqueness, API hooks, and secret scan")


def check_center_receipt_ocr_edit_and_training():
    import bot
    import time
    from types import SimpleNamespace
    from smart_core.text_utils import _parse_receipt_ocr_text

    # 1. InstaPay screenshot exact layout: 310 EGP at upper center, date 07 Dec 2026 must NOT become amount=2026!
    instapay_txt = (
        "310 EGP\n"
        "المبلغ الإجمالي المحول\n"
        "من\n"
        "akram1aly@instapay\n"
        "اكرم على محمد سعد\n"
        "إلى انستاباي\n"
        "EMAD A******** A**** M******\n"
        "01028835231\n"
        "278980725706\n"
        "المرجع\n"
        "07 Dec 2026 10:42 AM\n"
        "التاريخ:\n"
        "نفقات المعيشة\n"
        "ملاحظة\n"
        "POWERED BY IPN\n"
    )
    parsed_ip = _parse_receipt_ocr_text(
        instapay_txt,
        admin_wallet="01028835231",
        center_text="310 EGP\nالمبلغ الإجمالي المحول",
        prominent_amounts=[{"value": 310.0, "height": 48, "cy": 0.16}],
    )
    assert parsed_ip is not None and parsed_ip["amount"] == 310.0, f"Expected 310.0 (not 2026!): {parsed_ip}"
    assert parsed_ip["app_name"] == "InstaPay", parsed_ip
    assert parsed_ip["sender"] == "akram1aly@instapay", parsed_ip
    assert parsed_ip["recipient"] == "01028835231", parsed_ip
    assert parsed_ip["transaction_id"] == "278980725706", parsed_ip
    assert parsed_ip["status"] == "success", parsed_ip

    # Even without prominent_amounts hint, year 2026 inside date line must never beat 310 EGP
    parsed_ip_plain = _parse_receipt_ocr_text(instapay_txt, admin_wallet="01028835231")
    assert parsed_ip_plain and parsed_ip_plain["amount"] == 310.0, parsed_ip_plain

    # Isolated RapidOCR-only lines without Arabic labels + stray single-digit "2" noise must STILL parse 310 & ref
    rapid_only_txt = "310 EGP\n2\nakram1aly@instapay\n01028835231\n278980725706\n07 Dec 2026 10:42 AM\nPOWERED BY IPN"
    parsed_rapid = _parse_receipt_ocr_text(
        rapid_only_txt,
        admin_wallet="01028835231",
        prominent_amounts=[{"value": 310.0, "height": 98, "cy": 0.32, "with_currency": True}],
    )
    assert parsed_rapid and parsed_rapid["amount"] == 310.0 and parsed_rapid["transaction_id"] == "278980725706", parsed_rapid
    # Stray "2" without currency must never become 2 EGP!
    assert _parse_receipt_ocr_text("2\n07 Dec 2026 10:42 AM\nPOWERED BY IPN") is None or _parse_receipt_ocr_text("2\n07 Dec 2026\nPOWERED BY IPN")["amount"] == 0.0

    # 2. Admin edit amount on superseded (uncredited) admin photo request + debounce + duplicate block after credit
    req_id = "pay_b4342c9d"
    uid = 999888070
    bot._expire_user_pending_payments(uid, reason="cleanup_pretest")
    with bot.DB_LOCK:
        db_all = bot.load_db()
        db_all[str(uid)] = {"balance": 0.0, "lang": "ar", "currency": "EGP", "username": "test_receipt_u"}
        bot.save_db(db_all)
        bot.PENDING_PAYMENTS[req_id] = {
            "user_id": str(uid),
            "username": "test_receipt_u",
            "amount": 2026.0,
            "amount_egp": 2026.0,
            "currency": "EGP",
            "phone": "akram1aly@instapay",
            "method": "InstaPay",
            "admin_photo_sent": True,
            "status": "superseded_by_new_proof",
            "time": time.time(),
        }
        bot.PROCESSED_TX.pop(req_id, None)
        bot._ADMIN_EDIT_DEBOUNCE.clear()

    # Calling _expire_user_pending_payments with keep_admin_photo_pending=True preserves admin_photo_sent reqs
    bot.PENDING_PAYMENTS[req_id]["status"] = "pending"
    bot._expire_user_pending_payments(uid, reason="superseded_new_gateway", keep_admin_photo_pending=True)
    assert bot.PENDING_PAYMENTS[req_id]["status"] == "pending"

    # Even if status had become superseded_by_new_proof previously, admin_edit_dep_ must work once and debounce duplicates
    bot.PENDING_PAYMENTS[req_id]["status"] = "superseded_by_new_proof"
    sent_msgs = []
    orig_send = bot.bot.send_message
    orig_step = bot.bot.register_next_step_handler_by_chat_id
    orig_ans = bot.bot.answer_callback_query
    try:
        bot.bot.send_message = lambda cid, text, **kw: sent_msgs.append((cid, text))
        bot.bot.register_next_step_handler_by_chat_id = lambda *a, **k: None
        bot.bot.answer_callback_query = lambda *a, **k: None
        fake_call = SimpleNamespace(
            id="cb_edit_1",
            data=f"admin_edit_dep_{req_id}",
            message=SimpleNamespace(chat=SimpleNamespace(id=int(bot.ADMIN_ID)), message_id=501),
        )
        bot.handle_admin_edit_deposit_amount(fake_call)
        bot.handle_admin_edit_deposit_amount(fake_call)  # duplicate tap within 3s must be debounced!
        assert len(sent_msgs) == 1 and "المبلغ الفعلي المستلم" in sent_msgs[0][1], sent_msgs

        # Submit actual amount 310
        fake_msg = SimpleNamespace(chat=SimpleNamespace(id=int(bot.ADMIN_ID)), text="310")
        bot._process_admin_edit_deposit_amount(fake_msg, req_id)
        assert float(bot.get_user(uid)["balance"]) == 310.0, bot.get_user(uid)
        assert bot.PENDING_PAYMENTS[req_id]["status"] == "approved"

        # Now that it IS approved & in PROCESSED_TX, second edit attempt after debounce window must be blocked
        bot._ADMIN_EDIT_DEBOUNCE.clear()
        sent_msgs.clear()
        bot.handle_admin_edit_deposit_amount(fake_call)
        assert len(sent_msgs) == 1 and "مسبقاً" in sent_msgs[0][1], sent_msgs
    finally:
        bot.bot.send_message = orig_send
        bot.bot.register_next_step_handler_by_chat_id = orig_step
        bot.bot.answer_callback_query = orig_ans

    # 3. Admin-only Receipt Training API endpoints (403 unauthorized, 200 authorized)
    cl = bot.app.test_client()
    assert cl.post("/admin/api/receipt-training/save", json={"expected_amount": 310}).status_code == 403
    assert cl.post("/admin/api/receipt-training/test", json={"sample_text": instapay_txt}).status_code == 403
    adm_hdr = {"x-admin-key": bot.ADMIN_WEB_TOKEN}
    r_test = cl.post("/admin/api/receipt-training/test", headers=adm_hdr, json={"sample_text": instapay_txt})
    assert r_test.status_code == 200 and r_test.get_json()["parsed"]["amount"] == 310.0, r_test.get_json()
    import base64
    from PIL import Image
    buf_im = io.BytesIO()
    Image.new("RGBA", (320, 480), (255, 255, 255, 255)).save(buf_im, format="PNG")
    tiny_b64 = "data:image/png;base64," + base64.b64encode(buf_im.getvalue()).decode("ascii")
    r_save = cl.post("/admin/api/receipt-training/save", headers=adm_hdr, json={
        "name": "Test InstaPay 310",
        "app_name": "InstaPay",
        "expected_amount": 310,
        "expected_sender": "akram1aly@instapay",
        "expected_ref": "278980725706",
        "ignore_tokens": "07 Dec 2026, 2026",
        "sample_text": instapay_txt,
        "image_b64": tiny_b64,
    })
    assert r_save.status_code == 200, r_save.get_data(as_text=True)
    tpl_obj = r_save.get_json()["template"]
    assert str(tpl_obj.get("sample_image_b64") or "").startswith("data:image/jpeg;base64,"), tpl_obj
    assert isinstance(tpl_obj.get("visual_profile"), dict) and "amount_zone" in tpl_obj["visual_profile"], tpl_obj
    saved_id = tpl_obj["id"]
    r_del = cl.post("/admin/api/receipt-training/delete", headers=adm_hdr, json={"id": saved_id})
    assert r_del.status_code == 200
    print("[PASS] Center-screen receipt OCR, admin_edit_dep_ fix + debounce, and Admin-only receipt training APIs")


def check_growth_center_e2e():
    import bot
    from types import SimpleNamespace

    cl = bot.app.test_client()
    assert cl.get("/admin/api/growth/state").status_code == 403
    assert cl.post("/admin/api/growth/config", json={}).status_code == 403
    adm_hdr = {"x-admin-key": bot.ADMIN_WEB_TOKEN}

    # Prepare clean test users
    ref_uid = 999777101
    new_uid = 999777102
    outsider_uid = 999777103
    with bot.DB_LOCK:
        db = bot.load_db()
        db[str(ref_uid)] = {"balance": 10.0, "loyalty_points": 50, "lang": "ar", "username": "top_referrer", "referrals_count": 0}
        db[str(new_uid)] = {"balance": 0.0, "loyalty_points": 0, "lang": "ar", "username": "new_sub", "pending_ref": str(ref_uid)}
        db[str(outsider_uid)] = {"balance": 0.0, "loyalty_points": 0, "lang": "ar", "username": "not_joined_u"}
        bot.save_db(db)

    orig_check = bot.is_user_in_required_group
    orig_send = bot.bot.send_message
    orig_ans = bot.bot.answer_callback_query
    sent_log = []
    try:
        bot.bot.send_message = lambda cid, txt, **kw: sent_log.append((cid, txt)) or SimpleNamespace(message_id=900)
        bot.bot.answer_callback_query = lambda *a, **kw: None

        # 1. Strict referral check: must NEVER approve when channel check is False or None
        bot.is_user_in_required_group = lambda uid: (False, "left")
        ok_f, r_f = bot.process_pending_referral(new_uid, from_verify_btn=True)
        assert not ok_f and r_f == "not_joined", (ok_f, r_f)

        bot.is_user_in_required_group = lambda uid: (None, "inaccessible")
        ok_n, r_n = bot.process_pending_referral(new_uid, from_verify_btn=True)
        assert not ok_n and r_n == "admin_required", (ok_n, r_n)

        # Verified membership -> awards loyalty points & records verified referral
        bot.is_user_in_required_group = lambda uid: ((True, "member") if int(uid) in (ref_uid, new_uid) else (False, "left"))
        ok_v, r_v = bot.process_pending_referral(new_uid, from_verify_btn=False)
        assert ok_v and r_v == "activated", (ok_v, r_v)
        assert int(bot.get_user(ref_uid)["loyalty_points"]) == 65, bot.get_user(ref_uid)
        # Duplicate second verification blocked
        ok_dup, _ = bot.process_pending_referral(new_uid, from_verify_btn=True)
        assert not ok_dup

        # 2. Config update + Weekly Leaderboard & Award Winners
        r_cfg = cl.post("/admin/api/growth/config", headers=adm_hdr, json={
            "referral_reward_points": 20, "weekly_prizes_points": [120, 60]
        })
        assert r_cfg.status_code == 200
        r_lba = cl.post("/admin/api/growth/leaderboard/award", headers=adm_hdr, json={"period": "weekly", "announce": False})
        assert r_lba.status_code == 200 and r_lba.get_json()["awarded"][0]["user_id"] == str(ref_uid), r_lba.get_json()
        assert int(bot.get_user(ref_uid)["loyalty_points"]) == 185  # 65 + 120 winner prize

        # 3. Engagement Center (interactive click + poll answer + results)
        r_eng = cl.post("/admin/api/growth/engagement/create", headers=adm_hdr, json={
            "kind": "interactive", "question": "Best AI tool?", "options": ["ChatGPT", "Claude"],
            "reward_points": 10, "publish_now": False
        })
        assert r_eng.status_code == 200
        eid = r_eng.get_json()["item"]["id"]
        bot.handle_growth_engagement_click(SimpleNamespace(
            id="cb_eng_1", data=f"gr_eng_{eid}_0",
            from_user=SimpleNamespace(id=new_uid, username="new_sub"),
            message=SimpleNamespace(chat=SimpleNamespace(id=int(bot.ADMIN_ID)), message_id=77)
        ))
        # Repeat click doesn't double-award loyalty points
        bot.handle_growth_engagement_click(SimpleNamespace(
            id="cb_eng_2", data=f"gr_eng_{eid}_1",
            from_user=SimpleNamespace(id=new_uid, username="new_sub"),
            message=SimpleNamespace(chat=SimpleNamespace(id=int(bot.ADMIN_ID)), message_id=77)
        ))
        assert int(bot.get_user(new_uid)["loyalty_points"]) == 10

        # 4. Giveaway create -> block outsider -> accept member -> block duplicate -> random draw
        r_gw = cl.post("/admin/api/growth/giveaway/create", headers=adm_hdr, json={
            "title": "Weekly Sub Giveaway", "prize": "ChatGPT 1M", "winners_count": 1,
            "eligibility": "channel_member", "publish_now": False
        })
        assert r_gw.status_code == 200
        gid = r_gw.get_json()["giveaway"]["id"]
        bot.handle_growth_giveaway_entry(SimpleNamespace(
            id="cb_gaw_out", data=f"gr_gaw_{gid}", from_user=SimpleNamespace(id=outsider_uid, username="not_joined_u")
        ))
        bot.handle_growth_giveaway_entry(SimpleNamespace(
            id="cb_gaw_in", data=f"gr_gaw_{gid}", from_user=SimpleNamespace(id=new_uid, username="new_sub")
        ))
        bot.handle_growth_giveaway_entry(SimpleNamespace(
            id="cb_gaw_dup", data=f"gr_gaw_{gid}", from_user=SimpleNamespace(id=new_uid, username="new_sub")
        ))
        gw_obj = next(x for x in bot.GROWTH_STATE["giveaways"] if x["id"] == gid)
        assert len(gw_obj["entries"]) == 1 and gw_obj["entries"][0]["user_id"] == str(new_uid), gw_obj["entries"]
        r_draw = cl.post("/admin/api/growth/giveaway/draw", headers=adm_hdr, json={"id": gid, "announce": False})
        assert r_draw.status_code == 200 and r_draw.get_json()["giveaway"]["winners"][0]["user_id"] == str(new_uid)

        # 5. Loyalty adjust + redemption to coupon
        r_loy = cl.post("/admin/api/growth/loyalty/adjust", headers=adm_hdr, json={"user_id": str(new_uid), "points": 40, "reason": "Test bonus"})
        assert r_loy.status_code == 200 and r_loy.get_json()["new_points"] == 50
        bot.handle_redeem_loyalty_tier(SimpleNamespace(id="cb_red_1", data="redeem_loy_tier_c10", from_user=SimpleNamespace(id=new_uid)))
        assert int(bot.get_user(new_uid)["loyalty_points"]) == 10
        assert any(isinstance(c, dict) and c.get("owner_uid") == str(new_uid) and c.get("source") == "loyalty_redeem" for c in bot.COUPONS.values())

        # 6. Scheduled channel post + background scheduler tick
        r_post = cl.post("/admin/api/growth/campaigns/schedule", headers=adm_hdr, json={
            "title": "Flash Promo", "slug": "ch_test_flash", "text": "Flash deal!", "scheduled_at": "2020-01-01T10:00", "publish_now": False
        })
        assert r_post.status_code == 200
        pid = r_post.get_json()["post"]["id"]
        bot._growth_scheduler_tick()
        post_after = next(x for x in bot.GROWTH_STATE["scheduled_posts"] if x["id"] == pid)
        assert post_after["status"] == "sent" and post_after["sent_count"] == 1, post_after

        # 7. Growth State & Analytics + AI Rotating Suggestions (Group & Bot)
        r_st = cl.get("/admin/api/growth/state", headers=adm_hdr)
        assert r_st.status_code == 200 and "analytics" in r_st.get_json() and "leaderboards" in r_st.get_json()
        assert "ai_suggestions" in r_st.get_json()

        r_ai1 = cl.post("/admin/api/growth/ai-suggestions/refresh", headers=adm_hdr, json={"seed": 1, "scope": "all"})
        r_ai2 = cl.post("/admin/api/growth/ai-suggestions/refresh", headers=adm_hdr, json={"seed": 2, "scope": "all"})
        assert r_ai1.status_code == 200 and r_ai2.status_code == 200
        it1 = r_ai1.get_json()["ai_suggestions"]["items"]
        it2 = r_ai2.get_json()["ai_suggestions"]["items"]
        assert any(x["target"] == "group" for x in it1) and any(x["target"] == "bot" for x in it1), it1
        assert [x["text"] for x in it1] != [x["text"] for x in it2], "Suggestions must rotate when seed increments!"

        r_pub_grp = cl.post("/admin/api/growth/ai-suggestions/publish", headers=adm_hdr, json={
            "target": "group", "text": it1[0]["text"], "title": it1[0]["title"], "slug": "ai_test_grp"
        })
        assert r_pub_grp.status_code == 200
        r_pub_bot = cl.post("/admin/api/growth/ai-suggestions/publish", headers=adm_hdr, json={
            "target": "bot", "text": "Bot preview msg", "preview_admin_only": True
        })
        assert r_pub_bot.status_code == 200
        print("[PASS] Growth Center E2E (referrals, leaderboard, engagement, giveaways, loyalty, scheduler, rotating AI group/bot suggestions)")
    finally:
        bot.is_user_in_required_group = orig_check
        bot.bot.send_message = orig_send
        bot.bot.answer_callback_query = orig_ans


def check_samsshop_external_provider():
    """Verify Samsshop B2B REST API v1 pull, balance, selective EGP/USD import, instant order, invite order, and zero exposed secrets."""
    import json
    from pathlib import Path
    import bot
    adm_hdr = {"x-admin-key": bot.ADMIN_WEB_TOKEN}
    repo_root = Path(__file__).resolve().parent.parent
    orig_get = bot.requests.get
    orig_secure_request = bot.provider_catalog.secure_catalog_request
    orig_public_address = bot.provider_catalog.public_https_address
    orig_post = bot.requests.post
    orig_ensure_poster = getattr(bot, "ensure_service_poster", None)
    orig_provs = dict(bot.EXTERNAL_PROVIDERS) if isinstance(bot.EXTERNAL_PROVIDERS, dict) else {}
    orig_srvs = dict(bot.CUSTOM_SERVICES) if isinstance(bot.CUSTOM_SERVICES, dict) else {}
    captured_requests = []

    class _FakeResp:
        def __init__(self, status_code, data):
            self.status_code = status_code
            self._data = data
            self.content = json.dumps(data).encode("utf-8")

        def json(self):
            return self._data

    def _fake_get(url, headers=None, params=None, timeout=15):
        captured_requests.append(("GET", url, dict(headers or {})))
        if "samsshop.net/api/v1/products" in url:
            assert (headers or {}).get("x-api-key") == "sam_test_dummy_key_000000000000000000000000000000000000000000000000"
            return _FakeResp(200, {
                "success": True,
                "count": 3,
                "products": [
                    {"id": "6a59_instant", "name": "ChatGPT Key 1M", "price": 2.0, "inStock": 15, "available": True, "status": "in_stock", "isInvitation": False, "description": "Instant code"},
                    {"id": "6a59_invite", "name": "Canva Edu Invite 2Y", "price": 0.5, "inStock": 50, "available": True, "status": "in_stock", "isInvitation": True, "description": "Email invite"},
                    {"id": "6a59_soldout", "name": "Sold Out Plan", "price": 5.0, "inStock": 0, "available": False, "status": "out_of_stock", "isInvitation": False, "description": "None"},
                ],
            })
        if "samsshop.net/api/v1/balance" in url:
            return _FakeResp(200, {"success": True, "balance": 12.5})
        return orig_get(url, headers=headers, params=params, timeout=timeout)

    def _fake_post(url, json=None, data=None, headers=None, timeout=25):
        captured_requests.append(("POST", url, dict(headers or {}), json))
        if url.endswith("/api/v1/order") and "samsshop.net" in url:
            assert json == {"productId": "6a59_instant", "quantity": 1}, json
            return _FakeResp(200, {
                "success": True,
                "orderId": "sam_ord_101",
                "productName": "ChatGPT Key 1M",
                "quantity": 1,
                "unitPrice": 2.0,
                "totalCost": 2.0,
                "newBalance": 10.5,
                "deliveredData": ["CODE-ABC-123"],
            })
        if url.endswith("/api/v1/invite") and "samsshop.net" in url:
            assert json and json.get("productId") == "6a59_invite" and json.get("customerEmail") == "buyer@example.com", json
            return _FakeResp(201, {
                "success": True,
                "inviteId": "sam_inv_202",
                "status": "PENDING_CONFIRMATION",
                "message": "Wallet debited. Awaiting admin confirmation.",
            })
        return orig_post(url, json=json, data=data, headers=headers, timeout=timeout)

    from urllib.parse import urlsplit
    bot.provider_catalog.public_https_address = lambda url: (urlsplit(url), ['8.8.8.8'])
    bot.provider_catalog.secure_catalog_request = lambda url, **kw: _fake_get(url, headers=kw.get('headers'), params=kw.get('params'), timeout=kw.get('timeout',15))
    bot.requests.get = _fake_get
    bot.requests.post = _fake_post
    if orig_ensure_poster:
        bot.ensure_service_poster = lambda *a, **kw: None
    try:
        # Preserve an existing provider alongside Samsshop
        bot.EXTERNAL_PROVIDERS["existing_prov_1"] = {"id": "existing_prov_1", "name": "Existing Bot", "api_url": "https://xprostore.store/api/v1"}
        cl = bot.app.test_client()
        r_pull = cl.post("/admin/api/external-providers/pull", headers=adm_hdr, json={
            "source_authorized": True,
            "name": "Samsshop.net (Sam Topup)",
            "api_url": "https://api.samsshop.net/",
            "api_key": "sam_test_dummy_key_000000000000000000000000000000000000000000000000",
            "api_mode": "auto",
            "currency": "auto",
            "markup_percent": 20,
            "auto_order": True,
            "auto_sync": True,
        })
        assert r_pull.status_code == 200, r_pull.get_data(as_text=True)
        j_pull = r_pull.get_json()
        assert j_pull["count"] == 3 and j_pull["wallet_balance"] == "12.5" and j_pull["wallet_currency"] == "USDT", j_pull
        sam_pid = j_pull["provider_id"]
        assert "existing_prov_1" in bot.EXTERNAL_PROVIDERS and sam_pid in bot.EXTERNAL_PROVIDERS
        assert bot.EXTERNAL_PROVIDERS[sam_pid]["order_url"].endswith("/api/v1/order"), bot.EXTERNAL_PROVIDERS[sam_pid]

        by_id = {s["ext_id"]: s for s in j_pull["services"]}
        assert by_id["6a59_instant"]["cost_usd"] == 2.0 and by_id["6a59_instant"]["stock"] == 15
        assert by_id["6a59_invite"]["is_invitation"] is True and by_id["6a59_invite"]["requires_customer_input"] is True
        assert by_id["6a59_soldout"]["stock"] == 0 and by_id["6a59_soldout"]["is_active"] is False

        # Import ONLY selected services using USD & EGP
        r_imp = cl.post("/admin/api/external-services/import", headers=adm_hdr, json={
            "confirm_import": True,
            "provider_id": sam_pid,
            "provider_name": "Samsshop.net (Sam Topup)",
            "auto_order": True,
            "services": [
                {**by_id["6a59_instant"], "selling_price_usd": 3.0},
                {**by_id["6a59_invite"], "selling_price": 45.0, "selling_price_usd": 0.9},
            ],
        })
        assert r_imp.status_code == 200, r_imp.get_data(as_text=True)
        added = r_imp.get_json()["added_ids"]
        assert len(added) == 2 and all(sid in bot.CUSTOM_SERVICES for sid in added)
        inst_cs = next(bot.CUSTOM_SERVICES[sid] for sid in added if bot.CUSTOM_SERVICES[sid]["ext_service_id"] == "6a59_instant")
        inv_cs = next(bot.CUSTOM_SERVICES[sid] for sid in added if bot.CUSTOM_SERVICES[sid]["ext_service_id"] == "6a59_invite")
        assert inst_cs["price_usd"] == 3.0 and inst_cs["price_egp"] > 0
        assert inv_cs["ext_is_invitation"] is True and inv_cs["requires_customer_input"] is True

        # Place instant order -> /api/v1/order
        ok1, oid1, deliv1, st1, err1 = bot._submit_external_provider_order(
            bot.EXTERNAL_PROVIDERS[sam_pid], "6a59_instant", req_id="req_sam_1", is_invitation=False
        )
        assert ok1 and oid1 == "sam_ord_101" and deliv1 == "CODE-ABC-123" and st1 == "completed", (ok1, oid1, deliv1, st1, err1)

        # Place invite order -> /api/v1/invite
        ok2, oid2, deliv2, st2, err2 = bot._submit_external_provider_order(
            bot.EXTERNAL_PROVIDERS[sam_pid], "6a59_invite", customer_input="buyer@example.com", req_id="req_sam_2", is_invitation=True
        )
        assert ok2 and oid2 == "sam_inv_202" and st2 == "processing", (ok2, oid2, deliv2, st2, err2)

        # Transient HTTP 502 auto-retry recovery + persistent HTML 502 safe error handling
        orig_sleep = bot.time.sleep
        bot.time.sleep = lambda *_: None
        try:
            attempt_ctr = {"n": 0}
            class _Html502Resp:
                status_code = 502
                content = b"<html><title>502 Bad Gateway</title></html>"
                def json(self):
                    raise ValueError("Expecting value: line 1 column 1 (char 0)")

            def _flaky_post(url, json=None, data=None, headers=None, timeout=25):
                attempt_ctr["n"] += 1
                if attempt_ctr["n"] == 1:
                    return _Html502Resp()
                return _fake_post(url, json=json, data=data, headers=headers, timeout=timeout)

            bot.requests.post = _flaky_post
            ok_retry, oid_retry, _, _, err_retry = bot._submit_external_provider_order(
                bot.EXTERNAL_PROVIDERS[sam_pid], "6a59_instant", req_id="req_sam_502_ok", is_invitation=False
            )
            assert ok_retry and attempt_ctr["n"] == 2 and oid_retry == "sam_ord_101", (ok_retry, attempt_ctr, err_retry)

            bot.requests.post = lambda *a, **kw: _Html502Resp()
            ok_502, _, _, st_502, err_502 = bot._submit_external_provider_order(
                bot.EXTERNAL_PROVIDERS[sam_pid], "6a59_instant", req_id="req_sam_502_fail", is_invitation=False
            )
            assert (not ok_502) and st_502 == "failed" and "502" in err_502 and "api.samsshop.net" in err_502, (ok_502, st_502, err_502)
        finally:
            bot.time.sleep = orig_sleep
            bot.requests.post = _fake_post

        # Security & Admin UI checks
        with open(repo_root / "docs" / "admin.html", "r", encoding="utf-8") as fh:
            admin_txt = fh.read()
        assert "applySamsshopPreset" in admin_txt and "syncExtRowPrice" in admin_txt and "extPriceUsd_" in admin_txt
        assert "sam_2786" not in admin_txt
        print("[PASS] Samsshop B2B API v1 pull, USDT->EGP/USD conversion, selective import, instant & invite orders, zero exposed key")
    finally:
        bot.provider_catalog.secure_catalog_request = orig_secure_request
        bot.provider_catalog.public_https_address = orig_public_address
        bot.requests.get = orig_get
        bot.requests.post = orig_post
        if orig_ensure_poster:
            bot.ensure_service_poster = orig_ensure_poster
        bot.EXTERNAL_PROVIDERS.clear()
        bot.EXTERNAL_PROVIDERS.update(orig_provs)
        bot.CUSTOM_SERVICES.clear()
        bot.CUSTOM_SERVICES.update(orig_srvs)


def check_ai_service_posters_and_sync():
    """Verify AI image generation for saved & unsaved services + bulk poster sync endpoint + admin.html UI controls."""
    from pathlib import Path
    from PIL import Image
    import bot
    adm_hdr = {"x-admin-key": bot.ADMIN_WEB_TOKEN}
    repo_root = Path(__file__).resolve().parent.parent
    orig_get = bot.requests.get
    orig_disable = os.environ.pop("SSBOT_DISABLE_AI_IMAGES", None)
    orig_srvs = dict(bot.CUSTOM_SERVICES) if isinstance(bot.CUSTOM_SERVICES, dict) else {}

    # Build a synthetic high-res studio artwork JPEG to simulate Pollinations Flux response
    buf_ai = io.BytesIO()
    Image.new("RGB", (640, 360), (24, 145, 225)).save(buf_ai, format="JPEG", quality=90)
    fake_ai_bytes = buf_ai.getvalue()
    seen_prompts = []

    class _FakeImgResp:
        def __init__(self, status_code, content):
            self.status_code = status_code
            self.content = content

    def _fake_get(url, headers=None, params=None, timeout=15):
        if "image.pollinations.ai/prompt/" in url:
            seen_prompts.append(url)
            return _FakeImgResp(200, fake_ai_bytes)
        return orig_get(url, headers=headers, params=params, timeout=timeout)

    bot.requests.get = _fake_get
    try:
        # 1) Direct AI image generation for an unsaved service preview
        cl = bot.app.test_client()
        assert cl.post("/admin/api/posters/generate-ai", json={"name": "Canva Edu 2Y"}).status_code == 403
        r_prev = cl.post("/admin/api/posters/generate-ai", headers=adm_hdr, json={
            "name": "Canva Edu Invite 2 Years",
            "category": "التصميم",
            "prompt": "pastel 3d studio creative orb",
        })
        assert r_prev.status_code == 200, r_prev.get_data(as_text=True)
        j_prev = r_prev.get_json()
        assert j_prev["preview_only"] is True and j_prev["image_data"].startswith("data:image/jpeg;base64,"), j_prev
        assert len(seen_prompts) >= 1 and any("pastel" in u for u in seen_prompts), seen_prompts

        # 2) Save a custom service and generate/sync its AI poster
        sid = "c_ai_poster_test"
        bot.CUSTOM_SERVICES[sid] = {
            "id": sid, "product_id": sid, "name": "ChatGPT Pro Team",
            "category": "AI", "price_egp": 250.0, "stock": 10, "is_active": True, "is_custom": True,
        }
        bot._SERVICES_CACHE["last_fetched"] = 0.0
        r_gen = cl.post("/admin/api/posters/generate-ai", headers=adm_hdr, json={"service_id": sid})
        assert r_gen.status_code == 200, r_gen.get_data(as_text=True)
        j_gen = r_gen.get_json()
        assert j_gen["service_id"] == sid and j_gen["ai_engine"] == "pollinations_ai", j_gen
        assert j_gen.get("image_data", "").startswith("data:image/jpeg;base64,"), "Expected instant base64 image_data preview"
        p_file = os.path.join(bot.POSTERS_DIR, f"{sid}.jpg")
        assert os.path.exists(p_file) and os.path.getsize(p_file) > 5000
        meta = bot._load_poster_ai_meta()
        assert meta.get(sid, {}).get("ai_generated") is True, meta

        # 2b) Arabic prompt style rotation + clean title extraction (no orphan '6' in Amazon Prime Video 6 أشهر)
        prime_title, _, _, _, _, _ = bot._extract_poster_meta({"name": "Amazon Prime Video — 6 أشهر", "category": "Prime Video"})
        assert prime_title == "Amazon Prime Video", prime_title
        ar_p = bot._build_service_ai_prompt({"name": "Amazon Prime Video — 6 أشهر"}, custom_prompt="اعمل صوره غيرها بستايل جديد", refresh_seed=True)
        assert not re.search(r"[\u0600-\u06FF]", ar_p) and "obsidian" in ar_p.lower() or "studio" in ar_p.lower(), ar_p
        assert any("width=768&height=432" in u for u in seen_prompts), seen_prompts

        # 2c) Gemini Image API (native 200 inlineData + 429 fallback to Gemini 3.5 prompt director)
        import base64
        orig_post_fn = bot.requests.post
        orig_gkey = bot.PRICE_SETTINGS.get("gemini_api_key", "") if isinstance(bot.PRICE_SETTINGS, dict) else ""
        try:
            bot.PRICE_SETTINGS["gemini_api_key"] = "AQ.TEST_DUMMY_GEMINI_KEY_000"
            bot._GEMINI_IMG_QUOTA_COOLDOWN_UNTIL = 0.0
            fake_b64 = base64.b64encode(fake_ai_bytes).decode("ascii")
            bot.requests.post = lambda url, **kw: type("R", (), {
                "status_code": 200,
                "json": lambda s=None: {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/jpeg", "data": fake_b64}}]}}]},
            })() if "flash-image" in url else orig_post_fn(url, **kw)
            im_g, eng_g, _ = bot._fetch_ai_artwork_image({"id": "g1", "name": "Netflix"}, refresh_seed=True)
            assert im_g is not None and eng_g.startswith("gemini_ai"), eng_g

            bot._GEMINI_IMG_QUOTA_COOLDOWN_UNTIL = 0.0
            def _post_429_then_35(url, **kw):
                if "flash-image" in url:
                    return type("R", (), {"status_code": 429, "json": lambda s=None: {}})()
                if "gemini-3.5-flash-lite" in url:
                    return type("R", (), {"status_code": 200, "json": lambda s=None: {"candidates": [{"content": {"parts": [{"text": "ultra sleek glowing cyberpunk 3d prism over dark obsidian velvet canvas"}]}}]}})()
                return orig_post_fn(url, **kw)
            bot.requests.post = _post_429_then_35
            im_d, eng_d, p_d = bot._fetch_ai_artwork_image({"id": "g2", "name": "Netflix"}, custom_prompt="اعمل ستايل جديد", refresh_seed=True)
            assert im_d is not None and eng_d == "gemini_directed+pollinations_ai" and "cyberpunk 3d prism" in p_d, (eng_d, p_d)
        finally:
            bot.requests.post = orig_post_fn
            bot._GEMINI_IMG_QUOTA_COOLDOWN_UNTIL = 0.0
            if isinstance(bot.PRICE_SETTINGS, dict):
                bot.PRICE_SETTINGS["gemini_api_key"] = orig_gkey

        # 3) Sync endpoint (inline small sync) + sync-status endpoint
        r_sync = cl.post("/admin/api/posters/sync", headers=adm_hdr, json={
            "force_all": False, "use_ai": True, "sync_providers": False, "inline": True
        })
        assert r_sync.status_code == 200 and "total" in r_sync.get_json(), r_sync.get_json()
        r_st = cl.get("/admin/api/posters/sync-status", headers=adm_hdr)
        assert r_st.status_code == 200 and int(r_st.get_json()["ai_posters_count"]) >= 1

        # 4) Verify cache-buster query on _poster_public_url & admin UI tokens
        pub_u = bot._poster_public_url(sid)
        assert "?v=" in pub_u, pub_u
        admin_txt = open(repo_root / "docs" / "admin.html", "r", encoding="utf-8").read()
        for tok in (
            "syncServicesAndAiPosters", "generateSingleServiceAiPoster", "generateOverrideAiPoster",
            "generateCustomFormAiPoster", "/admin/api/posters/sync", "/admin/api/posters/generate-ai",
            "srvCatFilter", "srvSourceFilter", "srvGridWrap", "toggleSrvViewMode"
        ):
            assert tok in admin_txt, f"Missing UI token {tok}"
        print("[PASS] AI poster generation (preview + saved service), bulk poster sync, meta tracking & UI hooks")
    finally:
        bot.requests.get = orig_get
        if orig_disable is not None:
            os.environ["SSBOT_DISABLE_AI_IMAGES"] = orig_disable
        else:
            os.environ["SSBOT_DISABLE_AI_IMAGES"] = "1"
        bot.CUSTOM_SERVICES.clear()
        bot.CUSTOM_SERVICES.update(orig_srvs)


def check_arabic_category_and_detailed_delivery():
    """Verify external services never expose 'خدمات API خارجية' and raw English specs format into detailed MGStore-style Arabic."""
    import bot
    netflix_srv = {
        "id": "ext_sam1_nf1",
        "product_id": "ext_sam1_nf1",
        "name": "Netflix Shared admin account",
        "category": "خدمات API خارجية",
        "price_egp": 150.0,
        "stock": 9,
        "fulfillment": "api",
        "is_custom": True,
        "is_external_api": True,
        "ext_auto_order": True,
        "description": (
            "this is netflix admin account\n"
            "u will get email and password and login links\n"
            "1 month full warranty\n"
            "vpn maybe required\n"
            "this is full account and you can create upto 5 profiles\n"
            "account shared with 1 customer\n"
            "use at key at\n"
            "https://royalkeys.cc/"
        ),
    }
    clean_cat = bot._infer_customer_category(netflix_srv["name"], netflix_srv["category"], netflix_srv["description"])
    assert "api" not in clean_cat.lower() and "خارجية" not in clean_cat and "الترفيه" in clean_cat, clean_cat

    ar_desc = bot._format_customer_service_description(netflix_srv, lang="ar")
    assert "خدمات api" not in ar_desc.lower()
    for expected_piece in ("ضمان كامل", "التسليم", "البريد الإلكتروني", "كلمة المرور", "5 بروفايلات", "عميل واحد", "VPN", "https://royalkeys.cc/"):
        assert expected_piece in ar_desc, f"Missing '{expected_piece}' in formatted Arabic description:\n{ar_desc}"

    sent_captions = []
    orig_send_photo = bot.bot.send_photo
    orig_send_msg = bot.bot.send_message
    orig_svcs = dict(bot.CUSTOM_SERVICES) if isinstance(bot.CUSTOM_SERVICES, dict) else {}
    try:
        bot.CUSTOM_SERVICES[netflix_srv["id"]] = dict(netflix_srv)
        bot._SERVICES_CACHE["last_fetched"] = 0.0
        bot.bot.send_photo = lambda cid, photo, caption="", **kw: sent_captions.append(caption)
        bot.bot.send_message = lambda cid, text, **kw: sent_captions.append(text)
        bot.send_service_promo_view(int(bot.ADMIN_ID), netflix_srv)
        assert sent_captions, "No Telegram promo view sent"
        cap = sent_captions[-1]
        assert "خدمات API خارجية" not in cap, cap
        assert "الترفيه والمشاهدة" in cap and "التسليم:" in cap and "الضمان:" in cap, cap
        assert "https://royalkeys.cc/" in cap and "ضمان كامل" in cap, cap

        pub = bot._build_public_store_payload()
        pub_nf = next(x for x in pub["services"] if x["id"] == netflix_srv["id"])
        assert "خدمات API خارجية" not in pub_nf["category"] and "الترفيه" in pub_nf["category"], pub_nf
        assert "البريد الإلكتروني" in pub_nf["description"] and "https://royalkeys.cc/" in pub_nf["description"]
        print("[PASS] Clean customer categories (no 'خدمات API خارجية') + detailed Arabic delivery & usage formatting")
    finally:
        bot.bot.send_photo = orig_send_photo
        bot.bot.send_message = orig_send_msg
        bot.CUSTOM_SERVICES.clear()
        bot.CUSTOM_SERVICES.update(orig_svcs)


def check_phone_finance_feed_and_distributor_check():
    """Verify phone incoming finance notifications summary, notify-sync, distributor price lookup, and pre-publish draft toggle."""
    import bot
    orig_notifs = list(bot.PHONE_NOTIFICATIONS) if isinstance(bot.PHONE_NOTIFICATIONS, list) else []
    orig_svcs = dict(bot.CUSTOM_SERVICES) if isinstance(bot.CUSTOM_SERVICES, dict) else {}
    orig_ov = dict(bot.SERVICE_OVERRIDES) if isinstance(bot.SERVICE_OVERRIDES, dict) else {}
    orig_sync_req = bot._request_live_bot_data_sync
    orig_reconcile = bot._reconcile_delayed_payments
    orig_get_avail = bot.get_available_services
    bot._request_live_bot_data_sync = lambda: None
    bot._reconcile_delayed_payments = lambda *a, **kw: None
    try:
        with bot.DB_LOCK:
            bot.PHONE_NOTIFICATIONS.clear()
        now_d = bot._format_egypt_time(time.time())
        bot.record_phone_notification(
            "تم استلام مبلغ 150.00 جنيه من 01012345678",
            source="Vodafone Cash", is_incoming=True, status="unclaimed",
            amount=150.0, sender="01012345678", time_str=now_d, tx_id="tx_inc_1",
            verdict="📥 استلام 150 جنيه"
        )
        bot.record_phone_notification(
            "تم استلام مبلغ 150.00 جنيه من 01012345678",
            source="Vodafone Cash", is_incoming=True, status="credited",
            amount=150.0, sender="01012345678", time_str=now_d, tx_id="tx_inc_1", matched_uid="112233",
            verdict="✅ تم شحن 150 جنيه للعميل 112233"
        )
        bot.record_phone_notification(
            "تم تحويل مبلغ 50.00 جنيه من محفظتك",
            source="Vodafone Cash", is_incoming=False, status="ignored_outgoing",
            amount=50.0, sender="", time_str=now_d, tx_id="tx_out_1",
            verdict="🚫 صادر مرفوض"
        )
        bot.record_phone_notification(
            "Instant Transfer received 250 EGP via InstaPay",
            source="InstaPay", is_incoming=True, status="unclaimed",
            amount=250.0, sender="user@instapay", time_str=now_d, tx_id="tx_inc_2",
            verdict="📥 استلام 250 جنيه"
        )
        summary = bot._build_phone_notifications_summary(bot.PHONE_NOTIFICATIONS, {})
        assert summary["incoming_count"] == 2, f"Expected deduplicated 2 incoming notifications, got {summary}"
        assert abs(summary["incoming_total_egp"] - 400.0) < 0.01, summary
        assert abs(summary["today_incoming_egp"] - 400.0) < 0.01, summary
        assert summary["credited_count"] == 1, summary

        # Add a sample service & check distributor lookup + pre-publish draft toggle
        sample_srv = {
            "id": "dist_test_901",
            "product_id": "dist_test_901",
            "name": "ChatGPT Plus Team Pro",
            "category": "الذكاء الاصطناعي",
            "price_egp": 200.0,
            "ext_cost_egp": 160.0,
            "ext_provider_name": "Samsshop.net (Test)",
            "stock": 12,
            "is_custom": True,
            "is_active": True,
        }
        with bot.DB_LOCK:
            bot.CUSTOM_SERVICES[sample_srv["id"]] = dict(sample_srv)
        bot._SERVICES_CACHE["last_fetched"] = 0.0

        client = bot.app.test_client()
        hdrs = {"X-Admin-Key": bot.ADMIN_WEB_TOKEN}
        r_sync = client.post("/admin/api/notify-sync", headers=hdrs, json={})
        assert r_sync.status_code == 200 and r_sync.get_json().get("ok") is True
        sj = r_sync.get_json()
        assert sj["summary"]["incoming_count"] == 2 and sj["summary"]["incoming_total_egp"] == 400.0, sj

        r_chk = client.post("/admin/api/distributor-price-check", headers=hdrs, json={
            "query": "ChatGPT Plus Team Pro",
            "selling_price": 220.0
        })
        assert r_chk.status_code == 200
        cj = r_chk.get_json()
        assert cj["ok"] and cj["found"] and cj["best_match"], cj
        bm = cj["best_match"]
        assert bm["id"] == "dist_test_901" and abs(bm["cost_egp"] - 160.0) < 0.01 and bm["cost_usd"] > 0 and abs(bm["profit_egp"] - 60.0) < 0.01, bm

        r_chk_multi = client.post("/admin/api/distributor-price-check", headers=hdrs, json={
            "query": "ChatGPT Plus",
            "selling_price": 220.0
        }).get_json()
        assert r_chk_multi["ok"] and any(m["id"] == "dist_test_901" for m in (r_chk_multi.get("matches") or [])), r_chk_multi

        # Pre-publish visibility override (draft -> hidden from customer-facing list, visible in admin state)
        r_hide = client.post("/admin/api/service-override", headers=hdrs, json={
            "service_id": "dist_test_901",
            "is_active": False,
            "price_egp": 215.0
        })
        assert r_hide.status_code == 200
        cust_svcs = bot.get_available_services(force_refresh=True, include_unavailable=False)
        assert not any(str(s.get("id")) == "dist_test_901" for s in cust_svcs), "Draft service leaked to customer view!"
        st_j = client.get("/admin/api/state", headers=hdrs).get_json()
        assert st_j["phone_summary"]["incoming_count"] == 2
        assert st_j["stats"]["phone_incoming_total_egp"] == 400.0
        adm_srv = next(x for x in st_j["services"] if x["id"] == "dist_test_901")
        assert adm_srv["is_active"] is False and abs(adm_srv["cost"] - 160.0) < 0.01 and adm_srv["cost_usd"] > 0, adm_srv
        print("[PASS] Phone incoming financial feed, notify-sync, distributor price lookup & draft pre-publish toggle")
    finally:
        bot._request_live_bot_data_sync = orig_sync_req
        bot._reconcile_delayed_payments = orig_reconcile
        bot.get_available_services = orig_get_avail
        with bot.DB_LOCK:
            bot.PHONE_NOTIFICATIONS.clear()
            bot.PHONE_NOTIFICATIONS.extend(orig_notifs)
            bot.CUSTOM_SERVICES.clear()
            bot.CUSTOM_SERVICES.update(orig_svcs)
            bot.SERVICE_OVERRIDES.clear()
            bot.SERVICE_OVERRIDES.update(orig_ov)
        bot._SERVICES_CACHE["last_fetched"] = 0.0


def check_primary_price_sync_and_offer_profit():
    """Verify /admin/api/provider/sync-prices diff tracking & /admin/api/offer 40% profit breakdown + restore on disable."""
    import bot
    orig_get_avail = bot.get_available_services
    orig_sync_bal = bot._sync_provider_balance_state
    orig_sync_req = bot._request_live_bot_data_sync
    orig_post_grp = bot._post_offer_to_group
    orig_bcast = bot._broadcast_offer_personalized
    orig_offers = dict(bot.ACTIVE_OFFERS) if isinstance(bot.ACTIVE_OFFERS, dict) else {}
    orig_cprices = dict(bot.CUSTOM_PRICES) if isinstance(bot.CUSTOM_PRICES, dict) else {}
    orig_cache_all = list(bot._SERVICES_CACHE.get("all_data") or [])
    orig_cache_data = list(bot._SERVICES_CACHE.get("data") or [])
    try:
        bot._request_live_bot_data_sync = lambda: None
        bot._post_offer_to_group = lambda *a, **kw: None
        bot._broadcast_offer_personalized = lambda *a, **kw: None
        bot._sync_provider_balance_state = lambda **kw: {"balance_egp": 500.0, "balance_usdt": 10.0, "connected": True}

        bot._SERVICES_CACHE["all_data"] = [{"id": "77", "product_id": "77", "name": "Cursor Pro Test", "price_egp": 100.0, "stock": 5, "_availability": "available"}]
        bot._SERVICES_CACHE["data"] = list(bot._SERVICES_CACHE["all_data"])
        updated_catalog = [{"id": "77", "product_id": "77", "name": "Cursor Pro Test", "price_egp": 125.0, "stock": 8, "_availability": "available"}]
        bot.get_available_services = lambda force_refresh=False, include_unavailable=False: list(updated_catalog)

        client = bot.app.test_client()
        hdrs = {"X-Admin-Key": bot.ADMIN_WEB_TOKEN}
        r_sp = client.post("/admin/api/provider/sync-prices", headers=hdrs, json={"sync_external": False})
        assert r_sp.status_code == 200
        spj = r_sp.get_json()
        assert spj["status"] == "ok" and spj["primary_services_count"] == 1 and spj["changed_count"] == 1, spj
        assert abs(spj["changed_prices"][0]["old_cost"] - 100.0) < 0.01 and abs(spj["changed_prices"][0]["new_cost"] - 125.0) < 0.01, spj

        # Activate +40% profit offer above distributor cost (125 * 1.40 = 175.0 EGP, net profit +50.0 EGP)
        r_of = client.post("/admin/api/offer", headers=hdrs, json={
            "service_id": "77",
            "action": "on",
            "profit_percent": 40,
            "discount_percent": 0,
            "notify_users": False,
        })
        assert r_of.status_code == 200
        ofj = r_of.get_json()
        assert ofj["status"] == "ok" and abs(ofj["cost_egp"] - 125.0) < 0.01, ofj
        assert abs(ofj["offer_price"] - 175.0) < 0.01 and abs(ofj["net_profit_egp"] - 50.0) < 0.01 and abs(ofj["net_profit_pct"] - 40.0) < 0.1, ofj
        assert abs(bot.CUSTOM_PRICES.get("77", 0) - 175.0) < 0.01

        # Disable offer -> cleanly restores CUSTOM_PRICES state
        r_off = client.post("/admin/api/offer", headers=hdrs, json={"service_id": "77", "action": "off"})
        assert r_off.status_code == 200 and "77" not in bot.ACTIVE_OFFERS
        assert "77" not in bot.CUSTOM_PRICES

        # Out-of-stock guard: block offer activation when stock == 0 unless explicitly forced
        oos_cat = [{"id": "78", "product_id": "78", "name": "Empty Stock Srv", "price_egp": 90.0, "stock": 0, "_availability": "out_of_stock"}]
        bot.get_available_services = lambda force_refresh=False, include_unavailable=False: list(oos_cat)
        st_oos = client.get("/admin/api/state", headers=hdrs).get_json()
        assert st_oos["services"][0]["is_out_of_stock"] is True, st_oos["services"][0]
        r_blk = client.post("/admin/api/offer", headers=hdrs, json={"service_id": "78", "action": "on", "profit_percent": 40})
        assert r_blk.status_code == 400 and r_blk.get_json().get("out_of_stock") is True, r_blk.get_data(as_text=True)
        r_force = client.post("/admin/api/offer", headers=hdrs, json={"service_id": "78", "action": "on", "profit_percent": 40, "allow_out_of_stock": True, "notify_users": False})
        assert r_force.status_code == 200
        client.post("/admin/api/offer", headers=hdrs, json={"service_id": "78", "action": "off"})
        print("[PASS] Primary provider sync-prices diffing, +40% offer profit breakdown, & out-of-stock offer guard")
    finally:
        bot.get_available_services = orig_get_avail
        bot._sync_provider_balance_state = orig_sync_bal
        bot._request_live_bot_data_sync = orig_sync_req
        bot._post_offer_to_group = orig_post_grp
        bot._broadcast_offer_personalized = orig_bcast
        with bot.DB_LOCK:
            bot.ACTIVE_OFFERS.clear()
            bot.ACTIVE_OFFERS.update(orig_offers)
            bot.CUSTOM_PRICES.clear()
            bot.CUSTOM_PRICES.update(orig_cprices)
        bot._SERVICES_CACHE["all_data"] = orig_cache_all
        bot._SERVICES_CACHE["data"] = orig_cache_data


def check_order_renewals_and_private_dm_remind():
    """Verify per-order purchase/renewal calculation (1M/3M/7D/default) & private DM renewal reminder endpoint."""
    import bot
    from smart_core.ecommerce import compute_order_renewal, parse_duration_days

    assert parse_duration_days("", "ChatGPT Plus 1M") == 30
    assert parse_duration_days("", "YouTube Premium 3M") == 90
    assert parse_duration_days("", "Super Grok 7D") == 7
    assert parse_duration_days("", "NordVPN — 3 شهور") == 90

    r_info = compute_order_renewal("2026-11-10 12:00:00", "ChatGPT Plus 1M", default_days=30, reminded_map={"ord_dm_1": "2026-12-08 10:00"}, order_id="ord_dm_1", now_t=1796720000.0)
    assert r_info["started_at"] == "2026-11-10" and r_info["renewal_at"] == "2026-12-10" and r_info["duration_days"] == 30, r_info
    assert r_info["reminded_at"] == "2026-12-08 10:00" and r_info["renewal_status"] in ("expiring_soon", "active", "expired"), r_info

    orig_uo = dict(bot.USER_ORDERS) if isinstance(bot.USER_ORDERS, dict) else {}
    orig_wo = dict(bot.WEB_ORDERS) if isinstance(bot.WEB_ORDERS, dict) else {}
    orig_send_msg = bot.bot.send_message
    orig_sync_req = bot._request_live_bot_data_sync
    sent_dms = []
    try:
        bot._request_live_bot_data_sync = lambda: None
        bot.bot.send_message = lambda cid, txt, **kw: sent_dms.append((cid, txt, kw))
        db_snap = bot.load_db()
        db_snap["99887766"] = {"balance": 50.0, "lang": "ar", "username": "renewal_buyer"}
        bot.save_db(db_snap)
        with bot.DB_LOCK:
            bot.USER_ORDERS["99887766"] = [{
                "order_id": "ord_ren_bot_1",
                "username": "renewal_buyer",
                "service_id": "26",
                "service_name": "ChatGPT Plus 1M",
                "price": 450.0,
                "status": "completed",
                "date": "2026-11-10 14:00:00",
            }]
        client = bot.app.test_client()
        hdrs = {"X-Admin-Key": bot.ADMIN_WEB_TOKEN}
        st_res = client.get("/admin/api/state", headers=hdrs).get_json()
        ord_row = next(o for o in st_res["orders"] if o["order_id"] == "ord_ren_bot_1")
        assert ord_row["started_at"] == "2026-11-10" and ord_row["renewal_at"] == "2026-12-10" and ord_row["duration_days"] == 30 and ord_row["can_remind_dm"] is True, ord_row

        # Send DM reminder by username resolution & include started_at/expires_at
        r_dm = client.post("/admin/api/subscriptions/remind", headers=hdrs, json={
            "user_id": "@renewal_buyer",
            "username": "renewal_buyer",
            "order_id": "ord_ren_bot_1",
            "service_name": "ChatGPT Plus 1M",
            "started_at": "2026-11-10",
            "expires_at": "2026-12-10",
            "service_id": "26",
        })
        assert r_dm.status_code == 200 and r_dm.get_json().get("status") == "ok", r_dm.get_data(as_text=True)
        assert sent_dms and sent_dms[-1][0] == 99887766, sent_dms
        assert "2026-11-10" in sent_dms[-1][1] and "2026-12-10" in sent_dms[-1][1] and "ChatGPT Plus 1M" in sent_dms[-1][1], sent_dms[-1][1]
        print("[PASS] Per-order renewal date calculation & private Telegram DM reminder dispatch")
    finally:
        bot.bot.send_message = orig_send_msg
        bot._request_live_bot_data_sync = orig_sync_req
        with bot.DB_LOCK:
            bot.USER_ORDERS.clear()
            bot.USER_ORDERS.update(orig_uo)
            bot.WEB_ORDERS.clear()
            bot.WEB_ORDERS.update(orig_wo)


def check_unified_website_bot_pricing_sync():
    """Verify /admin/api/service-price and /admin/api/prices/bulk synchronize Bot + Public Storefront immediately."""
    import bot
    orig_get_avail = bot.get_available_services
    orig_sync_req = bot._request_live_bot_data_sync
    orig_cprices = dict(bot.CUSTOM_PRICES) if isinstance(bot.CUSTOM_PRICES, dict) else {}
    orig_cservices = dict(bot.CUSTOM_SERVICES) if isinstance(bot.CUSTOM_SERVICES, dict) else {}
    orig_pset = dict(bot.PRICE_SETTINGS) if isinstance(bot.PRICE_SETTINGS, dict) else {}
    try:
        sync_calls = []
        bot._request_live_bot_data_sync = lambda: sync_calls.append(1)
        sample_pool = [
            {"id": "81", "product_id": "81", "name": "Cursor Pro Test", "category": "💻 البرمجة وأدوات المطورين", "price_egp": 100.0, "stock": 5, "_availability": "available"},
            {"id": "ext_s1_9", "product_id": "ext_s1_9", "name": "Netflix Test", "category": "📺 الترفيه والمشاهدة", "price_egp": 150.0, "ext_cost_egp": 100.0, "is_custom": True, "is_external_api": True, "stock": 5, "_availability": "available"},
        ]
        bot.CUSTOM_SERVICES["ext_s1_9"] = dict(sample_pool[1])
        bot.get_available_services = lambda force_refresh=False, include_unavailable=False: [
            (dict(sample_pool[0])),
            dict(bot.CUSTOM_SERVICES.get("ext_s1_9", sample_pool[1])),
        ]

        client = bot.app.test_client()
        hdrs = {"X-Admin-Key": bot.ADMIN_WEB_TOKEN}

        # 1. Single service custom price updates both Bot calculate_service_price & public storefront payload
        r1 = client.post("/admin/api/service-price", headers=hdrs, json={"service_id": "81", "price": 199.5})
        assert r1.status_code == 200 and abs(r1.get_json()["selling_price"] - 199.5) < 0.01, r1.get_data(as_text=True)
        pub1 = client.get("/api/public/store").get_json()
        p81 = next(x for x in pub1["services"] if x["id"] == "81")
        assert abs(p81["price_egp"] - 199.5) < 0.01 and abs(bot.calculate_service_price(sample_pool[0]) - 199.5) < 0.01, p81
        assert len(sync_calls) >= 1

        # 2. Bulk global pricing +40% with clear_individual updates BOTH primary + external API services & Website/Bot
        r2 = client.post("/admin/api/prices/bulk", headers=hdrs, json={
            "profit_percent": 40,
            "fixed_markup": 0,
            "clear_individual": True,
            "apply_to_custom_api": True,
        })
        assert r2.status_code == 200 and r2.get_json().get("updated_count") == 2, r2.get_data(as_text=True)
        pub2 = client.get("/api/public/store").get_json()
        p81_b = next(x for x in pub2["services"] if x["id"] == "81")
        p_ext_b = next(x for x in pub2["services"] if x["id"] == "ext_s1_9")
        assert abs(p81_b["price_egp"] - 140.0) < 0.01 and abs(bot.calculate_service_price(sample_pool[0]) - 140.0) < 0.01, p81_b
        assert abs(p_ext_b["price_egp"] - 140.0) < 0.01, p_ext_b
        # 3. Store web URL helper never falls back to github.io
        orig_swu = os.environ.get("STORE_WEB_URL")
        os.environ["STORE_WEB_URL"] = "https://emadcode.github.io/SmartServicesBot"
        try:
            assert bot._get_store_web_url() == "https://smartservicesbot.pages.dev"
            assert "smartservicesbot.pages.dev" in bot._build_store_web_link(lang="en", user_id=123)
        finally:
            if orig_swu is None: os.environ.pop("STORE_WEB_URL", None)
            else: os.environ["STORE_WEB_URL"] = orig_swu
        print("[PASS] Unified Website <-> Bot pricing sync & bulk percentage pricing control")
    finally:
        bot.get_available_services = orig_get_avail
        bot._request_live_bot_data_sync = orig_sync_req
        with bot.DB_LOCK:
            bot.CUSTOM_PRICES.clear()
            bot.CUSTOM_PRICES.update(orig_cprices)
            bot.CUSTOM_SERVICES.clear()
            bot.CUSTOM_SERVICES.update(orig_cservices)
            bot.PRICE_SETTINGS.clear()
            bot.PRICE_SETTINGS.update(orig_pset)
        bot._SERVICES_CACHE["last_fetched"] = 0.0


def check_site_appearance_auto_poster_and_minimal_payment_ux():
    import bot
    client = bot.app.test_client()
    hdrs = {"X-Admin-Key": bot.ADMIN_WEB_TOKEN}
    orig_pset = dict(bot.PRICE_SETTINGS) if isinstance(bot.PRICE_SETTINGS, dict) else {}
    orig_cservices = dict(bot.CUSTOM_SERVICES) if isinstance(bot.CUSTOM_SERVICES, dict) else {}
    orig_send_msg = bot.bot.send_message
    orig_sync_req = bot._request_live_bot_data_sync
    orig_get_avail = bot.get_available_services
    sent_admin_msgs = []
    try:
        bot._request_live_bot_data_sync = lambda: None
        bot.bot.send_message = lambda chat_id, text, **kw: sent_admin_msgs.append((str(chat_id), text, kw))

        # 1. Full site-appearance control propagates to public store
        r_app = client.post("/admin/api/site-appearance", headers=hdrs, json={
            "site_theme": "cyber_neon",
            "site_layout": "marketplace_pro",
            "site_view_mode": "list",
            "site_card_style": "glass_card",
            "site_accent_color": "#10b981",
            "site_show_news": False,
        })
        assert r_app.status_code == 200
        pub = client.get("/api/public/store").get_json()
        app_pub = pub.get("site_appearance") or {}
        assert app_pub.get("site_theme") == "cyber_neon"
        assert app_pub.get("site_view_mode") == "list"
        assert app_pub.get("site_card_style") == "glass_card"
        assert app_pub.get("site_show_news") is False

        # 2. Custom service immediately gets generated poster image
        test_sid = "c_autoposter_test"
        r_cs = client.post("/admin/api/custom-service", headers=hdrs, json={
            "id": test_sid, "name": "AutoPoster Pro 1M", "price_egp": 250, "category": "AI"
        })
        assert r_cs.status_code == 200
        cs_saved = (r_cs.get_json() or {}).get("service") or {}
        assert cs_saved.get("image_url") == f"/api/poster/{test_sid}.jpg", cs_saved

        # 3. Web checkout notifies Admin with service+price+sender+transferred amount, hides details from user
        bot.get_available_services = lambda force_refresh=False, include_unavailable=False: [
            {"id": test_sid, "product_id": test_sid, "name": "AutoPoster Pro 1M", "price_egp": 250.0, "stock": 5}
        ]
        r_chk = client.post("/api/public/checkout", json={
            "items": [{"id": test_sid, "quantity": 1}],
            "payment_method": "vodafone",
            "customer_name": "Ali Test",
            "sender_phone": "01098765432",
            "transferred_amount": 250.0,
        })
        assert r_chk.status_code == 200
        j_chk = r_chk.get_json()
        assert j_chk.get("hide_details") is True and "جاري التحقق" in (j_chk.get("message") or ""), j_chk
        assert any("01098765432" in t and "250" in t and "AutoPoster Pro" in t for (_, t, _) in sent_admin_msgs), sent_admin_msgs

        # 4. Bot customer pending view has zero OCR/order leaks
        u_txt, u_mk = bot._build_user_payment_pending_view("pay_demo123", lg="ar", has_photo=True)
        for forbidden in ("فحص الإشعارات", "المبلغ المقروء", "الرقم المقروء", "pay_demo123"):
            assert forbidden not in u_txt, u_txt
        btn_texts = [b.text for row in u_mk.keyboard for b in row]
        assert any("إعادة التحقق" in bt for bt in btn_texts), btn_texts
        assert not any("فحص الإشعارات" in bt for bt in btn_texts), btn_texts

        # 5. Bot-controlled global, per-merchant & per-brand reseller discounts apply to both Bot & API
        orig_res = dict(bot.RESELLERS) if isinstance(bot.RESELLERS, dict) else {}
        try:
            bot._apply_global_reseller_discount(10)
            bot.PRICE_SETTINGS["reseller_brand_discounts"] = {"chatgpt": 20}
            r_rec = bot.get_or_create_reseller("99112233")
            assert float(r_rec.get("discount_percent") or 0) == 10.0, r_rec
            sample_cgpt = {"id": "26", "product_id": "26", "name": "ChatGPT Plus 1M", "price_egp": 500.0, "is_custom": True}
            sample_other = {"id": "77", "product_id": "77", "name": "Replit Core 1M", "price_egp": 200.0, "is_custom": True}
            assert abs(bot.get_effective_price_for_user(sample_cgpt, "99112233") - 400.0) < 0.01
            assert abs(bot.get_effective_price_for_user(sample_other, "99112233") - 180.0) < 0.01
            assert abs(bot.get_effective_price_for_user(sample_cgpt, "88887777") - 500.0) < 0.01
            bot.get_available_services = lambda force_refresh=False, include_unavailable=False: [sample_cgpt, sample_other]
            rp = client.get("/api/reseller/v1/products", headers={"X-API-Key": r_rec["api_key"]})
            assert rp.status_code == 200
            r_prods = {p["product_id"]: p for p in rp.get_json()["products"]}
            assert abs(r_prods["26"]["price_egp"] - 400.0) < 0.01 and abs(r_prods["77"]["price_egp"] - 180.0) < 0.01

            # 6. Per-customer global all-services discount (regular user, Bot + Website Checkout + public user summary)
            cust_uid = "77445566"
            bot._apply_customer_discount_value(cust_uid, 25, notify_user=False)
            assert abs(bot.get_effective_price_for_user(sample_cgpt, cust_uid) - 375.0) < 0.01
            assert abs(bot.get_effective_price_for_user(sample_other, cust_uid) - 150.0) < 0.01
            r_u = client.get(f"/api/public/user/{cust_uid}")
            assert r_u.status_code == 200 and abs(float(r_u.get_json().get("custom_discount_percent") or 0) - 25.0) < 0.01
            r_wchk = client.post("/api/public/checkout", json={
                "items": [{"id": "77", "name": "Replit Core 1M", "quantity": 1}],
                "payment_method": "vodafone_cash",
                "telegram_id": cust_uid,
                "customer_name": "CustTest",
                "customer_contact": "01012345678",
                "transferred_amount": 150.0,
            })
            assert r_wchk.status_code == 200
            j_wchk = r_wchk.get_json()
            assert j_wchk.get("success") is True and j_wchk.get("order_id") in bot.WEB_ORDERS, j_wchk
            assert abs(float(bot.WEB_ORDERS[j_wchk["order_id"]]["total_amount"]) - 150.0) < 0.01, bot.WEB_ORDERS[j_wchk["order_id"]]
            bot._apply_customer_discount_value(cust_uid, 0, notify_user=False)
            assert abs(bot.get_effective_price_for_user(sample_other, cust_uid) - 200.0) < 0.01

            # 7. public_api_url included in public_store & connection resilience tokens in frontends
            ps_check = bot._build_public_store_payload()
            assert "public_api_url" in ps_check
            sync_src = open(os.path.join(ROOT, "docs/sync.js"), encoding="utf-8").read()
            for tok in ("cdn.jsdelivr.net", "public_api_url", "timeoutMs"):
                assert tok in sync_src, f"Missing sync.js token: {tok}"
            adm_src2 = open(os.path.join(ROOT, "docs/admin.html"), encoding="utf-8").read()
            for tok in ("_applyDiscoveredApiUrl", "isBackendAuth", "body ? 28000 : 20000", "_isStaticHostingUrl", "upstream_transient_"):
                assert tok in adm_src2, f"Missing admin.html resilience token: {tok}"
            idx_src2 = open(os.path.join(ROOT, "docs/index.html"), encoding="utf-8").read()
            for tok in ("let API_BASE", "snap.public_api_url"):
                assert tok in idx_src2, f"Missing index.html resilience token: {tok}"

            # 8. Bot open_admin_panel renders cleanly (no NameError) and always carries ADMIN_WEB_TOKEN
            sent_panels = []
            orig_get_pub = bot.get_public_base_url
            bot.bot.send_message = lambda cid, txt, **kw: sent_panels.append((cid, txt, kw.get("reply_markup")))
            try:
                bot.get_public_base_url = lambda: "https://unit-tunnel.trycloudflare.com"
                bot.open_admin_panel(bot.ADMIN_ID)
                bot.get_public_base_url = lambda: "http://127.0.0.1:5000"
                bot.open_admin_panel(bot.ADMIN_ID)
            finally:
                bot.get_public_base_url = orig_get_pub
            assert len(sent_panels) == 2
            url_https = sent_panels[0][2].keyboard[0][0].url
            url_local = sent_panels[1][2].keyboard[0][0].url
            assert "smartservicesbot.pages.dev/admin?" in url_https and "api=https%3A%2F%2Funit-tunnel.trycloudflare.com" in url_https and "key=" not in url_https, url_https
            assert url_local.endswith("/admin") and "key=" not in url_local, url_local
            assert bot.ADMIN_WEB_TOKEN in sent_panels[0][1], "Token should remain in private Telegram text only"
            assert "_isStaticHostUrl" in sync_src, "Missing static host guard in sync.js"

            # 9. Permanent API URL, Dashboard all/single product discounts, and isolated Reseller Report
            rsl_docs_msgs = []
            bot.bot.send_message = lambda cid, txt, **kw: rsl_docs_msgs.append(txt)
            bot.show_reseller_docs_panel("99112233")
            assert rsl_docs_msgs and "smartservicesbot.pages.dev/api/reseller/v1" in rsl_docs_msgs[0], rsl_docs_msgs
            assert "permanent_api_url" in bot._build_public_store_payload()

            # Single-product discount for one customer via /admin/api/discounts/apply
            r_ds1 = client.post("/admin/api/discounts/apply", json={
                "target": "user", "user_id": "55667788", "scope": "single", "service_id": "77", "discount_percent": 30
            }, headers=hdrs)
            assert r_ds1.status_code == 200 and abs(bot.get_effective_price_for_user(sample_other, "55667788") - 140.0) < 0.01
            assert abs(bot.get_effective_price_for_user(sample_cgpt, "55667788") - 500.0) < 0.01
            r_ds0 = client.post("/admin/api/discounts/apply", json={
                "target": "user", "user_id": "55667788", "scope": "single", "service_id": "77", "discount_percent": 0
            }, headers=hdrs)
            assert r_ds0.status_code == 200 and abs(bot.get_effective_price_for_user(sample_other, "55667788") - 200.0) < 0.01

            # Retail discount across ALL products + clear back to original
            r_ret_all = client.post("/admin/api/discounts/apply", json={
                "target": "retail", "scope": "all", "discount_percent": 20
            }, headers=hdrs)
            assert r_ret_all.status_code == 200
            assert abs(bot.calculate_service_price(sample_cgpt) - 400.0) < 0.01
            assert abs(bot.calculate_service_price(sample_other) - 160.0) < 0.01
            client.post("/admin/api/discounts/apply", json={"target": "retail", "scope": "all", "discount_percent": 0}, headers=hdrs)
            assert abs(bot.calculate_service_price(sample_cgpt) - 500.0) < 0.01

            # Isolated reseller_report separates reseller orders from normal customer orders
            with bot.DB_LOCK:
                bot.USER_ORDERS.setdefault("99112233", []).append({
                    "order_id": "rsl-99112233-77-test1",
                    "api_order_id": "prov-rsl-77",
                    "source": "reseller_api",
                    "is_reseller_order": True,
                    "reseller_discount": 10.0,
                    "service_id": "77",
                    "service_name": "Replit Core 1M",
                    "price": 180.0,
                    "delivery": "key-rsl-123",
                    "status": "completed",
                    "date": bot._format_egypt_time(time.time())[:16],
                })
                bot.USER_ORDERS.setdefault("44445555", []).append({
                    "order_id": "ord-regular-4444",
                    "service_id": "26",
                    "service_name": "ChatGPT Plus 1M",
                    "price": 500.0,
                    "status": "completed",
                    "date": bot._format_egypt_time(time.time())[:16],
                })
            st_rep = client.get("/admin/api/state", headers=hdrs).get_json()
            rrep = st_rep.get("reseller_report") or {}
            rep_oids = [o.get("order_id") for o in (rrep.get("orders") or [])]
            assert "rsl-99112233-77-test1" in rep_oids, rep_oids
            assert "ord-regular-4444" not in rep_oids, rep_oids
            assert int(rrep.get("total_orders") or 0) >= 1 and float(rrep.get("total_revenue_egp") or 0) >= 180.0

            adm_src3 = open(os.path.join(ROOT, "docs/admin.html"), encoding="utf-8").read()
            for tok in (
                "discountManagerCard", "resellerOrdersReportSection", "applyDashboardDiscount",
                "renderResellerOrdersReport", "exportResellerOrdersCsv",
                "dashNavGroupBar", "filterDashTabGroup", "merchantsDirectoryCard",
                "renderMerchantsDirectory", "dailyBackupCard", "runDailyFullBackupNow", "provider_balance_error",
                "tab-reseller_orders", "tab-discounts", "tab-merchants", "tab-phone_feed", "tab-backups",
                "stProviderWalletsStrip", "selectProviderBalanceSource"
            ):
                assert tok in adm_src3, f"Missing admin.html UI token: {tok}"
            assert os.path.isfile(os.path.join(ROOT, "docs/_worker.js")) and os.path.isfile(os.path.join(ROOT, "docs/_routes.json"))
            assert os.path.isfile(os.path.join(ROOT, ".github/workflows/daily-backup.yml"))

            # 11. Multi-provider wallets & select-balance-source switching
            merged_st = bot._build_provider_stats_merge(
                {"provider_balance": 28348.7, "provider_balance_usdt": 501.75, "provider_api_connected": True},
                [{"id": "extp_00e123", "name": "XProStore API", "api_url": "https://xprostore.store/api/v1", "wallet_balance": "58.14", "wallet_currency": "EGP", "last_sync_ok": True}],
            )
            assert abs(float(merged_st["provider_balance"]) - 58.14) < 0.01, merged_st
            assert merged_st["preferred_balance_provider"] == "extp_00e123"
            r_sel = client.post("/admin/api/provider/select-balance-source", json={"provider_id": "primary"}, headers=hdrs)
            assert r_sel.status_code == 200 and bot.PRICE_SETTINGS.get("preferred_balance_provider") == "primary"

            # 10. Balance sync fix (_merge_users_dicts prefer_extra + provider balance error/USDT fallback + daily full backup)
            merged_live, _ = bot._merge_users_dicts(
                {"u1": {"balance": 100.0, "username": "old"}, "u_vault_only": {"balance": 45.0, "username": "v"}},
                {"u1": {"balance": 25.0, "username": "live", "per_service_discounts": {"77": 15}}},
                prefer_extra=True,
            )
            assert abs(float(merged_live["u1"]["balance"]) - 25.0) < 0.01 and abs(float(merged_live["u_vault_only"]["balance"]) - 45.0) < 0.01
            assert merged_live["u1"]["per_service_discounts"].get("77") == 15

            orig_prov_get = bot.requests.get
            try:
                bot.requests.get = lambda *a, **kw: types.SimpleNamespace(status_code=500, content=b"", json=lambda: {})
                st_err = bot._sync_provider_balance_state(force=True, notify_topup=False)
                assert st_err.get("connected") is False and "HTTP 500" in str(st_err.get("last_error") or ""), st_err

                bot.requests.get = lambda *a, **kw: types.SimpleNamespace(
                    status_code=200, content=b'{"data":{"balance_usdt":10,"currency_rate":{"usd_egp":54.0}}}',
                    json=lambda: {"data": {"balance_usdt": 10, "currency_rate": {"usd_egp": 54.0}}}
                )
                st_ok = bot._sync_provider_balance_state(force=True, notify_topup=False)
                assert st_ok.get("connected") is True and abs(float(st_ok.get("balance_egp") or 0) - 540.0) < 0.01, st_ok
            finally:
                bot.requests.get = orig_prov_get

            # Reseller per_reseller recent_orders & full daily backup endpoint
            per_r = rrep.get("per_reseller") or []
            r_99 = next((x for x in per_r if str(x.get("user_id")) == "99112233"), None)
            assert r_99 and any(ro.get("order_id") == "rsl-99112233-77-test1" for ro in (r_99.get("recent_orders") or [])), r_99

            r_bkp = client.post("/admin/api/backup/full-daily", json={}, headers=hdrs)
            assert r_bkp.status_code == 200 and r_bkp.get_json().get("ok") is True, r_bkp.get_json()
            dbk = r_bkp.get_json().get("daily_backup") or {}
            assert dbk.get("last_date") and float(dbk.get("zip_size_kb") or 0) > 0, dbk

            # 12. SaaS Dashboard Backend Telemetry: Analytics + Real Latency Monitoring + Smart Alerts + UI tokens
            r_saas = client.get("/admin/api/state", headers=hdrs)
            assert r_saas.status_code == 200
            sd = r_saas.get_json() or {}
            an = sd.get("analytics") or {}
            ov = an.get("overview") or {}
            assert "revenue_total" in ov and "net_profit_egp" in ov and "total_cost_egp" in ov, ov
            assert isinstance((an.get("timeframes") or {}).get("daily"), list) and len(an["timeframes"]["daily"]) >= 14
            assert isinstance(an.get("tx_breakdown"), dict) and isinstance(an.get("customer_growth"), list)
            assert isinstance(sd.get("api_monitoring"), list) and len(sd["api_monitoring"]) >= 1
            assert isinstance(sd.get("smart_alerts"), list)

            orig_ping_get = bot.requests.get
            try:
                bot.requests.get = lambda *a, **kw: types.SimpleNamespace(
                    status_code=200, content=b'{"balance_egp": 321.5, "balance_usdt": 6.4}',
                    json=lambda: {"balance_egp": 321.5, "balance_usdt": 6.4}
                )
                r_ping = client.post("/admin/api/monitoring/ping", json={}, headers=hdrs)
                assert r_ping.status_code == 200
                pj = r_ping.get_json() or {}
                assert pj.get("status") == "ok" and isinstance(pj.get("providers"), list) and len(pj["providers"]) >= 1
                assert pj["providers"][0].get("response_ms") is not None
            finally:
                bot.requests.get = orig_ping_get

            import re as _re_dom
            from collections import Counter as _DomCounter
            dom_ids = _re_dom.findall(r'id=["\']([^"\']+)["\']', adm_src3)
            dup_dom = {k: v for k, v in _DomCounter(dom_ids).items() if v > 1}
            assert not dup_dom, f"Duplicate DOM IDs in docs/admin.html: {dup_dom}"
            for saas_tok in (
                "saasSidebar", "sidebarCollapseBtn", "saasWidgetBoard", "saasConfirmModal",
                "smartAlertsBellBtn", "tab-api_monitor", "tabBtn-api_monitor", "pingApiMonitoringNow",
                "renderApiMonitoringPanel", "renderSmartAlertsCenter", "exportAnalyticsData"
            ):
                assert saas_tok in adm_src3, f"Missing SaaS token in admin.html: {saas_tok}"

            from html.parser import HTMLParser as _DomParser
            _sec_cnt, _bad_nest, _stk = 0, [], []
            class _NestChk(_DomParser):
                def handle_starttag(self, tag, attrs):
                    if tag == "div":
                        d = dict(attrs)
                        _stk.append((self.getpos()[0], d.get("id", ""), d.get("class", "")))
                def handle_endtag(self, tag):
                    nonlocal _sec_cnt
                    if tag == "div" and _stk:
                        ln, i, c = _stk.pop()
                        dp = len(_stk)
                        if "section" in c.split():
                            _sec_cnt += 1
                            if dp != 2:
                                _bad_nest.append((i, dp, ln, self.getpos()[0]))
                        elif "saas-main" in c.split() and dp != 1:
                            _bad_nest.append(("saas-main", dp, ln, self.getpos()[0]))
                        elif i == "adminWrap" and dp != 0:
                            _bad_nest.append(("adminWrap", dp, ln, self.getpos()[0]))
            _NestChk(convert_charrefs=False).feed(adm_src3)
            assert _sec_cnt == 24 and not _bad_nest, f"DOM nesting mismatch: sec={_sec_cnt} bad={_bad_nest}"
        finally:
            with bot.DB_LOCK:
                bot.RESELLERS.clear(); bot.RESELLERS.update(orig_res)
        print("[PASS] Site Studio appearance, auto-posters, minimal customer checkout & Bot UX")
    finally:
        bot.bot.send_message = orig_send_msg
        bot._request_live_bot_data_sync = orig_sync_req
        bot.get_available_services = orig_get_avail
        with bot.DB_LOCK:
            bot.PRICE_SETTINGS.clear(); bot.PRICE_SETTINGS.update(orig_pset)
            bot.CUSTOM_SERVICES.clear(); bot.CUSTOM_SERVICES.update(orig_cservices)
            bot.CUSTOM_SERVICES.pop("c_autoposter_test", None)


def check_primary_distributor_full_details():
    """Verify full primary distributor details (description, delivery, duration, warranty, input, variants) appear identically in Bot & Dashboard."""
    import bot
    client = bot.app.test_client()
    hdrs = {"X-Admin-Key": bot.ADMIN_ACCESS_PIN or bot.ADMIN_WEB_TOKEN or ""}
    orig_get_avail = bot.get_available_services
    orig_send_photo = bot.bot.send_photo
    orig_send_msg = bot.bot.send_message
    orig_ov = dict(bot.SERVICE_OVERRIDES) if isinstance(bot.SERVICE_OVERRIDES, dict) else {}

    eleven_srv = {
        "id": "42",
        "product_id": 42,
        "name": "ElevenLabs Creator — 1 Year",
        "raw_name": "ElevenLabs Creator — 1 Year",
        "category": "Eleven Labs",
        "raw_category": "Eleven Labs",
        "price_egp": 850.0,
        "price_usdt": 15.04,
        "stock": 7,
        "is_active": True,
        "fulfillment": "manual",
        "delivery_type": "manual",
        "requires_customer_input": True,
        "customer_input_format": "email@example.com",
        "variants": [{"name": "Creator 1 Year"}],
        "sold": 19,
        "description": "<blockquote><b>اشتراك ElevenLabs Creator لمدة سنة</b>\nاحصل على <b>131,000 كريدت شهريًا</b> على بريدك.</blockquote>\n📋 ضمان كامل طوال مدة الاشتراك",
        "raw_description": "<blockquote><b>اشتراك ElevenLabs Creator لمدة سنة</b>\nاحصل على <b>131,000 كريدت شهريًا</b> على بريدك.</blockquote>\n📋 ضمان كامل طوال مدة الاشتراك",
    }
    long_line = "هذا تفصيل دقيق رقم {} من الموزع الأساسي يشمل الشروط والضمان والتشغيل المباشر.\n"
    long_desc = "".join(long_line.format(i) for i in range(1, 22)) + "END_MARKER_FULL_DIST_DETAILS"
    long_srv = {
        "id": "28",
        "product_id": 28,
        "name": "Capcut Pro 6M (FW)",
        "raw_name": "Capcut Pro 6M (FW)",
        "category": "Capcut",
        "raw_category": "Capcut",
        "price_egp": 300.0,
        "stock": 14,
        "is_active": True,
        "fulfillment": "instant",
        "delivery_type": "account",
        "description": long_desc,
        "raw_description": long_desc,
    }
    try:
        # 1) Bilingual primary distributor description preserved verbatim cleanly (not overwritten by boilerplate)
        cleaned = bot._format_customer_service_description(eleven_srv, lang="ar")
        assert "131,000 كريدت شهريًا" in cleaned and "<blockquote>" not in cleaned and "\n" in cleaned, cleaned
        assert "جاهز وموثوق — متاح الآن" not in cleaned, cleaned

        # 2) Bot promo view displays full specs + sends full continuation for >900-char distributor description
        sent_msgs = []
        bot.bot.send_photo = lambda cid, ph, caption="", **kw: sent_msgs.append(("photo", caption, kw.get("reply_markup")))
        bot.bot.send_message = lambda cid, text, **kw: sent_msgs.append(("msg", text, kw.get("reply_markup")))

        bot.send_service_promo_view(int(bot.ADMIN_ID), eleven_srv)
        assert sent_msgs and "ElevenLabs Creator" in sent_msgs[-1][1], sent_msgs[-1]
        cap1 = sent_msgs[-1][1]
        for tok in ("Eleven Labs", "سنة كاملة", "email@example.com", "131,000 كريدت", "ضمان كامل"):
            assert tok in cap1, f"Missing '{tok}' in Bot card:\n{cap1}"

        sent_msgs.clear()
        bot.send_service_promo_view(int(bot.ADMIN_ID), long_srv)
        joined = "\n".join(m[1] for m in sent_msgs)
        assert "END_MARKER_FULL_DIST_DETAILS" in joined, f"Long primary distributor description was truncated! Messages:\n{joined}"
        assert "بيانات حساب" in sent_msgs[0][1] and sent_msgs[-1][2] is not None, sent_msgs

        # 3) Admin API state exports all primary distributor detail fields
        bot.get_available_services = lambda force_refresh=False, include_unavailable=False: [dict(eleven_srv), dict(long_srv)]
        r_st = client.get("/admin/api/state", headers=hdrs)
        assert r_st.status_code == 200
        svcs = (r_st.get_json() or {}).get("services") or []
        el_out = next(x for x in svcs if str(x.get("id")) == "42")
        assert el_out.get("raw_category") == "Eleven Labs", el_out
        assert el_out.get("raw_name") == "ElevenLabs Creator — 1 Year", el_out
        assert "131,000 كريدت" in (el_out.get("provider_description") or ""), el_out
        assert el_out.get("requires_customer_input") is True and el_out.get("customer_input_format") == "email@example.com", el_out
        assert "سنة كاملة" in (el_out.get("duration") or "") and "ضمان" in (el_out.get("warranty") or ""), el_out
        assert el_out.get("delivery_label") and el_out.get("sold_count") == 19, el_out

        # 4) Dashboard HTML includes distributor detail UI helpers & reference box
        adm_html = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "admin.html"), "r", encoding="utf-8").read()
        for tok in ("_renderDistDetailsHtml", "_cleanDistDescText", "toggleSrvDescExpand", "copyRawDescToOverride", "ovDistSpecsBox", "ovDistRawDesc"):
            assert tok in adm_html, f"Missing distributor UI token in docs/admin.html: {tok}"
        print("[PASS] Primary distributor exact details preserved in Bot + Admin API + Dashboard UI")
    finally:
        bot.get_available_services = orig_get_avail
        bot.bot.send_photo = orig_send_photo
        bot.bot.send_message = orig_send_msg
        with bot.DB_LOCK:
            bot.SERVICE_OVERRIDES.clear()
            bot.SERVICE_OVERRIDES.update(orig_ov)


def check_off_bot_service_logging_with_cost_and_analytics():
    """Verify off-bot completed service logging with cost, profit, notes, edit, delete, and SaaS analytics inclusion."""
    import bot
    client = bot.app.test_client()
    hdrs = {"X-Admin-Key": bot.ADMIN_ACCESS_PIN or bot.ADMIN_WEB_TOKEN or ""}
    orig_web = dict(bot.WEB_ORDERS) if isinstance(bot.WEB_ORDERS, dict) else {}
    orig_get_avail = bot.get_available_services
    created_oid = None
    try:
        bot.get_available_services = lambda force_refresh=False, include_unavailable=False: []
        with bot.DB_LOCK:
            bot.WEB_ORDERS.clear()

        # 1) Create off-bot completed service with base_cost, extra_fees, supplier, warranty, duration & full details
        r_add = client.post("/admin/api/orders/add-manual", headers=hdrs, json={
            "service_name": "Claude Pro Team — OffBot",
            "category": "🤖 الذكاء الاصطناعي",
            "supplier_name": "موزع خاص VIP",
            "warranty": "ضمان كامل 90 يوم",
            "quantity": 1,
            "price": 650.0,
            "base_cost": 390.0,
            "extra_fees": 20.0,
            "duration_days": 90,
            "payment_method": "instapay",
            "user_id": "Ahmed_Client",
            "customer_contact": "01055544433",
            "delivery_content": "invite-sent@client.com",
            "notes": "تم التنفيذ عبر مورد خاص بضمان 90 يوم",
        })
        assert r_add.status_code == 200, r_add.get_data(as_text=True)
        ja = r_add.get_json() or {}
        assert ja.get("status") == "ok" and ja.get("cost_egp") == 410.0 and ja.get("profit_egp") == 240.0, ja
        created_oid = ja["order_id"]

        # 2) Verify /admin/api/state includes off-bot base_cost, extra_fees, supplier_name, warranty, profit, renewal_at & analytics totals
        r_st = client.get("/admin/api/state", headers=hdrs)
        assert r_st.status_code == 200
        sd = r_st.get_json() or {}
        ord_row = next(o for o in (sd.get("orders") or []) if o.get("order_id") == created_oid)
        assert ord_row["is_off_bot"] is True and ord_row["source"] == "external_manual", ord_row
        assert ord_row["cost"] == 410.0 and ord_row["base_cost"] == 390.0 and ord_row["extra_fees"] == 20.0 and ord_row["profit"] == 240.0, ord_row
        assert ord_row["supplier_name"] == "موزع خاص VIP" and ord_row["warranty"] == "ضمان كامل 90 يوم", ord_row
        assert ord_row["duration_days"] == 90 and ord_row["renewal_at"], ord_row
        assert "مورد خاص" in (ord_row.get("notes") or "") and ord_row.get("category") == "🤖 الذكاء الاصطناعي", ord_row

        ov = (sd.get("analytics") or {}).get("overview") or {}
        assert float(ov.get("revenue_total") or 0) >= 650.0, ov
        assert float(ov.get("total_cost_egp") or 0) >= 410.0, ov
        assert float(ov.get("net_profit_egp") or 0) >= 240.0, ov

        # 3) Edit off-bot entry -> updates cost & profit
        r_ed = client.post("/admin/api/orders/add-manual", headers=hdrs, json={
            "edit_order_id": created_oid,
            "service_name": "Claude Pro Team — OffBot",
            "category": "🤖 الذكاء الاصطناعي",
            "price": 700.0,
            "cost": 400.0,
            "duration_days": 0,
            "notes": "تحديث السعر والتكلفة",
        })
        assert r_ed.status_code == 200 and (r_ed.get_json() or {}).get("profit_egp") == 300.0, r_ed.get_json()

        # 4) Non-manual order cannot be deleted by delete-manual; off-bot manual CAN be deleted cleanly
        bot.WEB_ORDERS["WEB_REAL_1"] = {"order_id": "WEB_REAL_1", "items_summary": "Real", "total_amount": 50, "status": "completed", "date": "2026-12-10"}
        r_bad_del = client.post("/admin/api/orders/delete-manual", headers=hdrs, json={"order_id": "WEB_REAL_1"})
        assert r_bad_del.status_code == 400, r_bad_del.get_json()

        r_del = client.post("/admin/api/orders/delete-manual", headers=hdrs, json={"order_id": created_oid})
        assert r_del.status_code == 200 and created_oid not in bot.WEB_ORDERS, r_del.get_json()

        # 5) Check Admin UI HTML controls exist
        adm_html = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "admin.html"), "r", encoding="utf-8").read()
        for tok in ("moCost", "moNotes", "moProfitLive", "moDurationDays", "editManualOrder", "deleteManualOrder", "openExternalSaleForm", "external_manual", "tab-offbot", "tabBtn-offbot", "renderOffbotTab", "submitOffbotForm", "obProfitLive", "obBaseCost", "obExtraFees", "obSupplier", "obWarranty", "exportOffbotCsv"):
            assert tok in adm_html, f"Missing off-bot UI token in admin.html: {tok}"
        print("[PASS] Off-bot service logging (cost, net profit, details, edit/delete, SaaS analytics)")
    finally:
        bot.get_available_services = orig_get_avail
        with bot.DB_LOCK:
            bot.WEB_ORDERS.clear()
            bot.WEB_ORDERS.update(orig_web)
            bot.save_json_file(bot.WEB_ORDERS_FILE, bot.WEB_ORDERS)


def test_user_requested_fixes():
    import bot
    client = bot.app.test_client()
    hdrs = {"X-Admin-Key": bot.ADMIN_WEB_TOKEN}

    orig_send_msg = bot.bot.send_message
    orig_edit_msg = bot.bot.edit_message_text
    orig_send_photo = bot.bot.send_photo
    orig_get_file = bot.bot.get_file
    orig_dl_file = bot.bot.download_file
    orig_verify_ai = bot.verify_receipt_with_ai
    orig_reconcile = bot._reconcile_delayed_payments
    orig_clear_step = bot.bot.clear_step_handler_by_chat_id

    admin_photos = []
    sent_msgs = []
    fake_files = {}
    try:
        bot.bot.send_message = lambda cid, text, **kw: (sent_msgs.append((str(cid), text)) or types.SimpleNamespace(message_id=9001))
        bot.bot.edit_message_text = lambda text, chat_id=None, message_id=None, **kw: types.SimpleNamespace(message_id=message_id or 9001)
        bot.bot.send_photo = lambda cid, photo, **kw: (admin_photos.append((str(cid), photo, kw.get("caption", ""))) or types.SimpleNamespace(message_id=9002))
        bot.bot.get_file = lambda fid: types.SimpleNamespace(file_path=fid)
        bot.bot.download_file = lambda fp: fake_files[fp]
        bot.bot.clear_step_handler_by_chat_id = lambda cid: None
        bot._reconcile_delayed_payments = lambda *a, **kw: 0
        bot.verify_receipt_with_ai = lambda b: None

        # 1. Single screenshot submission & single admin delivery while pending
        uid_s = "988776601"
        bot._expire_user_pending_payments(uid_s, reason="test_reset")
        fake_files["f_once_1"] = _make_test_jpeg_bytes((30, 90, 150))
        fake_files["f_once_2"] = _make_test_jpeg_bytes((60, 120, 180))
        m1 = types.SimpleNamespace(message_id=101, media_group_id=None, chat=types.SimpleNamespace(id=int(uid_s)), from_user=types.SimpleNamespace(username="u_once"), photo=[types.SimpleNamespace(file_id="f_once_1", file_unique_id="FUID_ONCE_1")])
        m2 = types.SimpleNamespace(message_id=102, media_group_id=None, chat=types.SimpleNamespace(id=int(uid_s)), from_user=types.SimpleNamespace(username="u_once"), photo=[types.SimpleNamespace(file_id="f_once_2", file_unique_id="FUID_ONCE_2")])
        bot._set_pay_sess(int(uid_s), {"amount": 50.0, "method": "فودافون كاش", "awaiting_proof": True})
        bot.process_receipt_image(int(uid_s), "f_once_1", "", m1, bot._get_pay_sess(int(uid_s)))
        assert len(admin_photos) == 1, f"Expected 1 admin photo, got {len(admin_photos)}"
        assert not bot._get_pay_sess(int(uid_s)), "Payment session must clear after admin photo sent"
        bot.process_receipt_image(int(uid_s), "f_once_2", "", m2, None)
        assert len(admin_photos) == 1, f"Duplicate pending screenshot must not reach admin again: {len(admin_photos)}"

        # 2. Guaranteed balance deduction & no resurrection from old backups
        uid_d = "988776602"
        with bot.DB_LOCK:
            db = bot.load_db()
            db[uid_d] = {"balance": 50.0, "username": "u_deduct", "lang": "ar", "currency": "EGP", "balance_updated_at": time.time() - 10}
            bot.save_db(db)
        assert bot.try_deduct(uid_d, 50.0) is True
        assert float(bot.get_user(uid_d)["balance"]) == 0.0
        merged_res, _ = bot._merge_users_dicts(bot.load_db(), {uid_d: {"balance": 50.0, "username": "u_deduct"}}, prefer_extra=False)
        assert float(merged_res[uid_d]["balance"]) == 0.0, f"Zero balance must not resurrect from older backup: {merged_res[uid_d]}"

        # 3. Auto-credit from multiline NotifyHook phone notification via PHONE_MAP
        uid_n = "988776603"
        assert bot._is_valid_phone_or_ipa("إيصال سكرين شوت 📸") is False
        assert bot._is_valid_phone_or_ipa("01099887766") is True
        with bot.DB_LOCK:
            db = bot.load_db()
            db[uid_n] = {"balance": 10.0, "username": "u_notif", "lang": "ar", "currency": "EGP"}
            bot.save_db(db)
            bot.PHONE_MAP["01099887766"] = uid_n
            bot.save_json_file(bot.PHONES_FILE, bot.PHONE_MAP)
        multiline_json = '{\n"title":"\n",\n"content":"\nتم استلام مبلغ 75.00 جنيه من رقم 01099887766 المسجل بإسم عميل على رقم محفظتك 01028835231.\nرقم العملية: 55443322"\n}'
        ev_res = bot._ingest_ntfy_event({"id": "ev_auto_75", "event": "message", "time": int(time.time()), "message": multiline_json})
        assert ev_res and ev_res.get("status") == "success", f"Expected auto-credit success, got {ev_res}"
        assert abs(float(bot.get_user(uid_n)["balance"]) - 85.0) < 0.01

        # 4. Silent admin deduction vs customer-visible addition
        uid_a = "988776604"
        with bot.DB_LOCK:
            db = bot.load_db()
            db[uid_a] = {"balance": 100.0, "username": "u_silent", "lang": "ar", "currency": "EGP"}
            bot.save_db(db)
        sent_msgs.clear()
        r_sub = client.post("/admin/api/user-balance", headers=hdrs, json={"user_id": uid_a, "delta": -20})
        assert r_sub.status_code == 200 and abs(float(r_sub.get_json()["new_balance"]) - 80.0) < 0.01
        assert not [m for m in sent_msgs if m[0] == uid_a], f"Admin deduction must be silent: {sent_msgs}"
        r_pub = client.get(f"/api/public/user/{uid_a}")
        assert r_pub.status_code == 200
        assert not any(t.get("type") in ("deduct", "admin_deduct") for t in (r_pub.get_json() or {}).get("transactions", []))

        sent_msgs.clear()
        r_add = client.post("/admin/api/user-balance", headers=hdrs, json={"user_id": uid_a, "delta": 15})
        assert r_add.status_code == 200 and abs(float(r_add.get_json()["new_balance"]) - 95.0) < 0.01
        assert any(m[0] == uid_a and "إضافة رصيد" in m[1] for m in sent_msgs), f"Admin addition must notify user: {sent_msgs}"

        # 5. Customer lookup by name only (balance, orders & full details)
        uid_c = "988776605"
        with bot.DB_LOCK:
            db = bot.load_db()
            db[uid_c] = {"balance": 120.0, "username": "ahmed_cust", "full_name": "أحمد محمد علي", "lang": "ar", "currency": "EGP"}
            bot.save_db(db)
            bot.USER_ORDERS[uid_c] = [{"order_id": "ord-lookup-1", "service_id": "26", "service_name": "ChatGPT Plus", "price": 120.0, "status": "completed", "date": "2026-12-11 10:00", "delivery": "acc@test.com"}]
            bot._save_user_orders()
        matches = bot._search_customers("احمد")
        assert any(m["id"] == uid_c for m in matches), f"Name search failed: {matches}"
        r_lk = client.get("/admin/api/customer/lookup?q=احمد", headers=hdrs)
        assert r_lk.status_code == 200
        lk_j = r_lk.get_json() or {}
        assert lk_j.get("count", 0) >= 1 and lk_j.get("customer") and float(lk_j["customer"]["balance"]) == 120.0
        assert any(o.get("service_name") == "ChatGPT Plus" for o in lk_j["customer"].get("orders", []))
        r_dt = client.get(f"/admin/api/customer/{uid_c}", headers=hdrs)
        assert r_dt.status_code == 200 and (r_dt.get_json() or {}).get("customer", {}).get("full_name") == "أحمد محمد علي"
        print("[PASS] User-requested fixes (single screenshot, balance deduction, auto notif credit, silent admin deduct, name lookup)")
    finally:
        bot.bot.send_message = orig_send_msg
        bot.bot.edit_message_text = orig_edit_msg
        bot.bot.send_photo = orig_send_photo
        bot.bot.get_file = orig_get_file
        bot.bot.download_file = orig_dl_file
        bot.verify_receipt_with_ai = orig_verify_ai
        bot._reconcile_delayed_payments = orig_reconcile
        bot.bot.clear_step_handler_by_chat_id = orig_clear_step


if __name__ == "__main__":
    check_backend_compile_and_helpers()
    check_recharge_and_receipt_regression()
    check_visits_branding_and_styles()
    check_arabic_ocr_and_live_sales()
    check_center_receipt_ocr_edit_and_training()
    check_growth_center_e2e()
    check_samsshop_external_provider()
    check_ai_service_posters_and_sync()
    check_arabic_category_and_detailed_delivery()
    check_phone_finance_feed_and_distributor_check()
    check_primary_price_sync_and_offer_profit()
    check_order_renewals_and_private_dm_remind()
    check_unified_website_bot_pricing_sync()
    check_site_appearance_auto_poster_and_minimal_payment_ux()
    check_primary_distributor_full_details()
    check_off_bot_service_logging_with_cost_and_analytics()
    test_user_requested_fixes()
    check_frontend_files()
    _TEST_TMP_DIR.cleanup()
    print("ALL_SYSTEM_VERIFICATION_TESTS_PASSED")
