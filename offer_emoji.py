"""Formatting and selection of animated Telegram emoji for offer cards."""
import html


def resolve_offer_emoji_tag(bot, requested="", candidates=None, fallback_emoji="🔥", allow_static_fallback=False):
    """Pick the best animated Telegram custom emoji for an offer card without ever blocking publishing.

    Priority:
      1. Explicit `requested` ID (raises ValueError only if non-empty and malformed).
      2. First animated/video custom emoji found in `candidates` (single batched API call).
      3. First valid static custom emoji in `candidates` if `allow_static_fallback=True`.
      4. Standard unicode `fallback_emoji` if none are available or Telegram lookup fails.
    """
    req = str(requested or "").strip()
    if req:
        if not req.isdigit() or len(req) < 10:
            raise ValueError("معرّف الإيموجي يجب أن يكون رقميًا صحيحًا (10 أرقام على الأقل).")
        pool = [req]
    else:
        pool = []
        seen = set()
        for raw in (candidates or []):
            eid = str(raw or "").strip()
            if eid.isdigit() and len(eid) >= 10 and eid not in seen:
                seen.add(eid)
                pool.append(eid)
            if len(pool) >= 20:
                break

    if not pool or not bot:
        return fallback_emoji

    try:
        stickers = bot.get_custom_emoji_stickers(pool) or []
    except Exception:
        return fallback_emoji

    by_id = {str(getattr(s, "custom_emoji_id", "")): s for s in stickers}
    for eid in pool:
        st = by_id.get(eid)
        if st and (getattr(st, "is_animated", False) or getattr(st, "is_video", False)):
            fb = html.escape(str(getattr(st, "emoji", "") or fallback_emoji))
            return f'<tg-emoji emoji-id="{eid}">{fb}</tg-emoji>'

    if allow_static_fallback:
        for eid in pool:
            st = by_id.get(eid)
            if st:
                fb = html.escape(str(getattr(st, "emoji", "") or fallback_emoji))
                return f'<tg-emoji emoji-id="{eid}">{fb}</tg-emoji>'

    return fallback_emoji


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
