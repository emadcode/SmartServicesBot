import unittest
from types import SimpleNamespace

from offer_emoji import animated_offer_emoji, resolve_offer_emoji_tag


class FakeBot:
    def __init__(self, stickers):
        self.stickers = stickers

    def get_custom_emoji_stickers(self, ids):
        return self.stickers


class OfferEmojiTests(unittest.TestCase):
    def test_animated_and_escaped(self):
        sticker = SimpleNamespace(custom_emoji_id='12345678901', is_animated=True, emoji='<')
        self.assertEqual(animated_offer_emoji(FakeBot([sticker]), '12345678901', ''),
                         '<tg-emoji emoji-id="12345678901">&lt;</tg-emoji>')

    def test_video_default(self):
        sticker = SimpleNamespace(custom_emoji_id='12345678901', is_video=True, emoji='✨')
        self.assertIn('12345678901', animated_offer_emoji(FakeBot([sticker]), '', '12345678901'))

    def test_static_missing_and_invalid(self):
        static = SimpleNamespace(custom_emoji_id='12345678901', is_animated=False, is_video=False)
        for stickers, selected in [([static], '12345678901'), ([], '12345678901'), ([], '<bad>')]:
            with self.subTest(selected=selected, stickers=stickers):
                with self.assertRaises(ValueError):
                    animated_offer_emoji(FakeBot(stickers), selected, '')

    def test_resolve_offer_emoji_tag_auto_picks_animated_and_never_blocks(self):
        static = SimpleNamespace(custom_emoji_id='11111111111', is_animated=False, is_video=False, emoji='🟦')
        anim = SimpleNamespace(custom_emoji_id='22222222222', is_animated=True, is_video=False, emoji='🔥')
        # Empty requested ID auto-skips static and picks animated candidate
        tag = resolve_offer_emoji_tag(FakeBot([static, anim]), '', ['11111111111', '22222222222'], fallback_emoji='🔥')
        self.assertEqual(tag, '<tg-emoji emoji-id="22222222222">🔥</tg-emoji>')
        # Static allowed fallback (used for brand icon next to product name)
        stag = resolve_offer_emoji_tag(FakeBot([static]), '', ['11111111111'], fallback_emoji='', allow_static_fallback=True)
        self.assertEqual(stag, '<tg-emoji emoji-id="11111111111">🟦</tg-emoji>')
        # Empty candidates or failing Telegram API falls back gracefully without raising
        self.assertEqual(resolve_offer_emoji_tag(FakeBot([]), '', [], fallback_emoji='🔥'), '🔥')
        class BoomBot:
            def get_custom_emoji_stickers(self, ids): raise RuntimeError('network')
        self.assertEqual(resolve_offer_emoji_tag(BoomBot(), '', ['22222222222'], fallback_emoji='🔥'), '🔥')
        # Explicit malformed ID still raises ValueError
        with self.assertRaises(ValueError):
            resolve_offer_emoji_tag(FakeBot([]), '<bad>', ['22222222222'])


if __name__ == '__main__':
    unittest.main()
