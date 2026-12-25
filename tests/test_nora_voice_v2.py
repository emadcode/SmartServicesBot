# -*- coding: utf-8 -*-
"""Tests for Nora AI Voice V2: multilingual auto-detect, voice catalog (male+female),
profile validation, privacy default, real p50/p95 telemetry, binary streaming TTS,
and fail-closed ephemeral realtime session broker."""

import tempfile
import unittest
from unittest.mock import patch

from smart_core import noor


class NoraVoiceV2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_voice_catalog_has_male_and_female_and_12_languages(self):
        genders = {v["gender"] for v in noor.VOICE_CATALOG}
        self.assertIn("female", genders)
        self.assertIn("male", genders)
        self.assertEqual(len(noor.SUPPORTED_LANGUAGES), 12)
        codes = {l["code"] for l in noor.SUPPORTED_LANGUAGES}
        for c in ("ar-EG", "ar", "en", "fr", "de", "es", "it", "tr", "ru", "zh", "ja", "hi"):
            self.assertIn(c, codes)

    def test_voice_profile_validation_and_privacy_default(self):
        prof = noor.voice_profile(self.dir, {
            "voice": "ar-EG-ShakirNeural",
            "speed": 1.15,
            "dialect": "egyptian",
            "response_length": "short",
            "default_language": "auto",
            "personality": "technical",
            "mode": "low_cost",
            "store_raw_audio": True,  # must ALWAYS be forced False!
        })
        self.assertEqual(prof["voice"], "ar-EG-ShakirNeural")
        self.assertEqual(prof["speed"], 1.15)
        self.assertFalse(prof["store_raw_audio"])

        with self.assertRaises(ValueError):
            noor.voice_profile(self.dir, {"voice": "evil_voice"})
        with self.assertRaises(ValueError):
            noor.voice_profile(self.dir, {"speed": 4.0})

    def test_explicit_style_learning_is_bounded_and_durable(self):
        prof = noor.learn_conversation_preferences(self.dir, "خلي ردودك قصيرة")
        self.assertEqual(prof["response_length"], "short")
        self.assertEqual(noor.learn_conversation_preferences(self.dir, "خلي صوتك هادي")["speed"], 0.95)
        self.assertIsNone(noor.learn_conversation_preferences(self.dir, "خلي رصيد العميل 500"))
        self.assertEqual(noor.voice_profile(self.dir)["speed"], 0.95)
        self.assertFalse(noor.voice_profile(self.dir)["store_raw_audio"])
        self.assertIsNone(noor.quick_social_reply("ازيك افتحي الطلبات"))
        self.assertIn("عماد", noor.quick_social_reply("ازيك؟"))

    def test_gemini_auto_uses_verified_lite_model(self):
        with patch.object(noor, 'credentials', return_value={}), patch.object(noor, 'available', side_effect=lambda name, cfg: name == 'GEMINI'), patch.object(noor, 'brain', return_value='OK') as brain:
            answer, engine = noor.route('brain', self.dir, {}, 'test', max_tokens=200)
            self.assertEqual((answer, engine), ('OK', 'gemini-3.5-flash-lite'))
            self.assertEqual(brain.call_args.args[0], 'gemini-3.5-flash-lite')

    def test_gemini_retired_model_falls_back_to_lite(self):
        err = ValueError('provider failed')
        err.status_code = 404
        with patch.object(noor, '_WORKING_GEMINI_BRAIN', None), patch.object(noor, 'google', side_effect=[err, [{'text':'OK'}]]) as google:
            self.assertEqual(noor.brain('gemini-2.5-flash', 'fake', 20, 'test'), 'OK')
            self.assertEqual([c.args[0] for c in google.call_args_list], ['gemini-2.5-flash','gemini-3.5-flash-lite'])

    def test_deepgram_uses_multilingual_auto_detect(self):
        fake_resp = type("R", (), {"json": lambda self: {"results": {"channels": [{"alternatives": [{"transcript": "hello world"}]}]}}})()
        with patch.object(noor, "post", return_value=fake_resp) as m:
            txt = noor.listen("deepgram", "dg-test", 5, b"\x00" * 32, "audio/webm")
        self.assertEqual(txt, "hello world")
        self.assertIn("detect_language=true", m.call_args.args[0])
        self.assertNotIn("language=ar", m.call_args.args[0])

    def test_real_latency_telemetry_p50_p95(self):
        for v in (100, 200, 300, 400, 1000):
            noor.record_latency("stt_ms", v)
        st = noor.get_latency_stats()["stt_ms"]
        self.assertGreaterEqual(st["count"], 5)
        self.assertIsNotNone(st["p50_ms"])
        self.assertIsNotNone(st["p95_ms"])

    def test_stream_speech_falls_back_cleanly_to_binary_generator(self):
        with patch.object(noor, "route", return_value=(b"ID3" + b"x" * 200, "ar-EG-SalmaNeural")):
            gen, mime, engine = noor.stream_speech(self.dir, {}, "أهلاً بك", preferred="ar-EG-SalmaNeural")
            chunks = list(gen)
        self.assertEqual(mime, "audio/mpeg")
        self.assertEqual(engine, "ar-EG-SalmaNeural")
        self.assertTrue(b"".join(chunks).startswith(b"ID3"))

    def test_realtime_session_broker_fails_closed_without_key(self):
        with patch.dict("os.environ", {}, clear=True):
            r_oa = noor.create_realtime_session_info(self.dir, {}, provider="openai_realtime")
            self.assertFalse(r_oa["ok"])
            self.assertEqual(r_oa["error"], "missing_key")
            r_gm = noor.create_realtime_session_info(self.dir, {}, provider="gemini_live")
            self.assertFalse(r_gm["ok"])
            self.assertEqual(r_gm["error"], "missing_key")


if __name__ == "__main__":
    unittest.main()
