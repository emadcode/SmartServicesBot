import unittest
from types import SimpleNamespace

from offer_emoji import animated_offer_emoji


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


if __name__ == '__main__':
    unittest.main()
