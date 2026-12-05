import os
import re
import sys
import json
import py_compile
import tempfile
import subprocess
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def check_backend_compile_and_helpers():
    bot_path = os.path.join(ROOT, "bot.py")
    py_compile.compile(bot_path, doraise=True)
    os.environ["START_BOT"] = "0"
    import bot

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
        "videoPlayerModalOverlay", "openVideoModal", "closeVideoModal", "card-watch-btn"
    ):
        assert token in idx_txt, f"Missing expected storefront feature: {token}"
    for seo_rel in ("docs/robots.txt", "docs/sitemap.xml"):
        seo_path = os.path.join(ROOT, seo_rel)
        assert os.path.isfile(seo_path) and os.path.getsize(seo_path) > 20, f"Missing/empty SEO file: {seo_rel}"
    bot_src = open(os.path.join(ROOT, "bot.py"), encoding="utf-8").read()
    assert "SERVER_PORT" in bot_src, "Missing SERVER_PORT fallback in bot.py"
    adm_txt = open(os.path.join(ROOT, "docs/admin.html"), encoding="utf-8").read()
    for token in ("renderAdminAnalyticsChart", "savePublicSiteAppearance", "openDashStudioModal", "applyAdminLang", "ovVideoUrl", "ovGalleryUrls", "ovImgAlt", "onOverrideVideoInput", "ovVideoVerified", "ovVideoShowCard", "csVideoUrl", "csVideoWarn", "recoverOldOrders", "importOrdersBackupFile"):
        assert token in adm_txt, f"Missing expected admin feature: {token}"
    sync_r = subprocess.run(["node", "--check", os.path.join(ROOT, "docs/sync.js")], capture_output=True, text=True)
    assert sync_r.returncode == 0, f"JS syntax error in docs/sync.js: {sync_r.stderr}"
    print("[PASS] Frontend JS syntax, DOM ID uniqueness, API hooks, and secret scan")


if __name__ == "__main__":
    check_backend_compile_and_helpers()
    check_frontend_files()
    print("ALL_SYSTEM_VERIFICATION_TESTS_PASSED")
