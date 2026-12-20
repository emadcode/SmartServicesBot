"""Formatting and selection of animated Telegram emoji for offer cards."""
import html


def animated_offer_emoji(bot, requested, default):
    """Resolve a selected emoji before any offer changes or publication."""
    emoji_id = str(requested or default or "").strip()
    if not emoji_id.isdigit() or len(emoji_id) < 10:
        raise ValueError("اختر إيموجي تيليجرام متحركًا للعرض أولًا.")
    try:
        stickers = bot.get_custom_emoji_stickers([emoji_id])
    except Exception as exc:
        raise ValueError("تعذر التحقق من الإيموجي لدى تيليجرام.") from exc
    sticker = next((s for s in stickers if str(getattr(s, "custom_emoji_id", "")) == emoji_id), None)
    if not sticker or not (getattr(sticker, "is_animated", False) or getattr(sticker, "is_video", False)):
        raise ValueError("الإيموجي المحدد غير متحرك أو غير متاح. اختر إيموجيًا متحركًا.")
    fallback = html.escape(str(getattr(sticker, "emoji", "") or "✨"))
    return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'
