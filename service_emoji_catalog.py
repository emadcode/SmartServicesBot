"""Visually reviewed service icons; no guesses from Telegram's emoji labels.

Custom emoji metadata describes its *fallback* glyph, not the picture. A globe
label can conceal a completely unrelated logo. Keep the reviewed IDs separate
from the legacy automatic/admin mappings. Pay/order code does not use this file.
"""
import json
import re
import zipfile
from pathlib import Path

from service_merchandising import service_brand_key

# Each ID below was checked against the actual image and animated/video metadata
# in the installed Telegram emoji sets on 2026-12-31.
LIBRARY_LOGOS = {
    "chatgpt": "5789718607676056093",  # Atlas: OpenAI
    "chatgpt api": "5789718607676056093",
    "codex api": "5789718607676056093",  # OpenAI family
    "gemini": "5875292154556849875",  # HubX
    "capcut": "5789659423026717746",  # Atlas
    "telegram": "5231489647946768652",  # Islomjon
    "outlook": "5791692067839158170",  # Atlas
    "notion": "5789515356938708146",  # Atlas
    "figma": "5791953923405259428",  # Atlas
    "n8n": "5789751288082211317",  # Atlas
    "wispr flow": "5789647629046522490",  # Atlas
    "railway": "5791967499796880382",  # Atlas
    "spotify": "6041704828558647917",  # HubX
    "netflix": "5834889135210374701",  # Atlas
    "youtube": "5429277560557019280",  # Islomjon
    "zoom": "6044230844854313291",  # HubX
    "linkedin": "5789393113579528168",  # Atlas
    "duolingo": "5827897100251176292",  # HubX
    "hostinger": "5789649050680696742",  # Atlas
    "windows": "6046160225768055787",  # HubX
}
# Visually reviewed actual neutral pictures. Never pick an arbitrary sticker
# merely because Telegram calls it a lock, globe, computer, etc.
SEMANTIC_ICONS = {
    "ai": ("6131812903126312195", "🤖"),
    "developer": ("5350374755016909685", "💻"),
    "security": ("5352888345972187597", "🛡"),
    "network": ("5447410659077661506", "🌐"),
    "education": ("5422439311196834318", "💡"),
    "design": ("5395444784611480792", "✏"),
    "audio": ("5294339927318739359", "🎙"),
    "email": ("5253742260054409879", "✉"),
    "video": ("6088983429121055703", "🎬"),  # safe neutral until the reviewed camera is available
    "automation": ("5341715473882955310", "⚙"),
    "analytics": ("5231200819986047254", "📊"),
    "unknown": ("6088983429121055703", "⭐"),
}

# Original, reviewed logos already distributed with SmartServicesBot. The
# fallback glyphs must be unique so sticker reordering cannot mislabel a brand.
PACK_SPECS = {
    "muse ai": ("muse_mark.png", "🧠", "ai"),
    "canva": ("canva_mark.png", "🎨", "design"),
    "claude api": ("claude_mark.png", "✴️", "ai"),
    "grammarly": ("grammarly_mark.png", "✍️", "education"),
    "edx": ("edx_mark.png", "📖", "education"),
    "office": ("ms365_mark.png", "📑", "developer"),
    "autodesk": ("autodesk_mark.png", "📐", "design"),
    "render": ("render_mark.png", "☁️", "network"),
    "surfshark vpn": ("surfshark_mark.png", "🦈", "security"),
    "proton vpn": ("proton_mark.png", "🔐", "security"),
    "express vpn": ("express_mark.png", "🔒", "security"),
    "nord vpn": ("nord_mark.png", "🏔️", "security"),
    "grok": ("grok_mark.png", "⚡", "ai"),
    "coursera": ("coursera_mark.png", "📚", "education"),
    "udemy": ("udemy_mark.png", "🎓", "education"),
    "eleven labs": ("eleven_mark.png", "🎙️", "audio"),
    "shahid": ("shahid_mark.png", "📺", "video"),
    "cursor": ("cursor_mark.png", "⌨️", "developer"),
    "kling": ("kling_mark.png", "🎞️", "video"),
    "lovable": ("lovable_mark.png", "💖", "developer"),
    "higgsfield": ("higgsfield_mark.png", "🎥", "video"),
    "replit": ("replit_mark.png", "💻", "developer"),
    "adobe": ("adobe_mark.png", "🅰️", "design"),
    "manus": ("manus_mark.png", "🪄", "ai"),
    "warp": ("warp_mark.png", "🛠️", "developer"),
    "prime video": ("prime_mark.png", "🍿", "video"),
    "gamma": ("gamma_mark.png", "📊", "analytics"),
    "picsart": ("picsart_mark.png", "🖼️", "design"),
    "heygen": ("heygen_mark.png", "🧑‍💻", "video"),
    "e sim": ("@sim", "📶", "network"),
    "veo": ("@camera", "🎬", "video"),
    "leonardo ai": ("@palette", "🖌️", "design"),
}
ROLE_BY_IDENTITY = {
    **{k: role for k, (_, _, role) in PACK_SPECS.items()},
    "chatgpt": "ai", "chatgpt api": "developer", "codex api": "developer",
    "gemini": "ai", "capcut": "video", "telegram": "network",
    "outlook": "email", "notion": "education", "figma": "design", "n8n": "automation",
    "wispr flow": "audio", "railway": "network", "spotify": "audio",
    "netflix": "video", "youtube": "video", "zoom": "network",
    "linkedin": "analytics", "duolingo": "education", "windows": "developer",
    "hostinger": "network", "vpn": "security", "e sim": "network",
    "factory": "developer", "copilot": "ai", "heygen": "video",
    "leonardo ai": "design", "veo": "video", "digital": "unknown",
    "mails": "email",
}
# Refinements for broad store groups: category navigation stays unchanged.
TITLE_RULES = (
    (r"\bexpress\s*vpn\b", "express vpn"),
    (r"\bnord\s*vpn\b", "nord vpn"),
    (r"\b(?:e\s*sim|esim)\b|شريحة", "e sim"),
    (r"\b(?:microsoft\s*365|ms\s*365|office)\b|اوفيس|أوفيس", "office"),
    (r"\bhostinger\b", "hostinger"),
    (r"\bpicsart\b", "picsart"),
    (r"\bveo\s*3?\b", "veo"),
    (r"\bcopilot\b", "copilot"),
    (r"\bfactory\b", "factory"),
)
# Service-menu category icons must represent the group, not the first item.
PACK_NAME_PREFIX = "ss_service_motion_v1"
ASSET_ZIP = Path(__file__).resolve().parent / "assets" / "service-emoji-v1.zip"


def service_identity(data):
    name = str(data.get("name") or data.get("title") or "").casefold()
    for pattern, key in TITLE_RULES:
        if re.search(pattern, name):
            return key
    return service_brand_key(data, "unknown") or "unknown"


def role_for(identity):
    return ROLE_BY_IDENTITY.get(identity, "unknown")


def visual_fallback(identity):
    return SEMANTIC_ICONS[role_for(identity)][1]


def choose_icon(identity, moving, generated):
    """Return moving *reviewed* logo or moving reviewed semantic fallback."""
    for source, icon in (
        ("library_logo", LIBRARY_LOGOS.get(identity)),
        ("service_symbol" if PACK_SPECS.get(identity, ("",))[0].startswith("@") else "service_logo", generated.get(identity)),
        ("service_symbol", generated.get("veo") if role_for(identity) == "video" else None),
        ("semantic", SEMANTIC_ICONS[role_for(identity)][0]),
        ("neutral", SEMANTIC_ICONS["unknown"][0]),
    ):
        if icon and moving(icon):
            return icon, source
    return None, "unicode"


def _glyph(symbol):
    return str(symbol or "").replace("\ufe0f", "")


def validate_pack(sticker_set):
    expected = {_glyph(v[1]): k for k, v in PACK_SPECS.items()}
    if len(expected) != len(PACK_SPECS):
        raise ValueError("Non-unique sticker identifiers")
    icons = {}
    for sticker in getattr(sticker_set, "stickers", []) or []:
        key = expected.get(_glyph(getattr(sticker, "emoji", "")))
        eid = str(getattr(sticker, "custom_emoji_id", "") or "")
        if not key or key in icons or not getattr(sticker, "is_video", False) or not re.fullmatch(r"[0-9]{10,22}", eid):
            raise ValueError("Unexpected sticker metadata")
        icons[key] = eid
    if set(icons) != set(PACK_SPECS) or len(set(icons.values())) != len(icons):
        raise ValueError("Incomplete service pack")
    return icons


def ensure_service_pack(bot, owner_id, http_post):
    """Read existing versioned pack, or create exactly once if Telegram says absent.

    No deleting or modifying existing packs, no guessed index mapping, no tokens
    returned or logged. A failure leaves safe reviewed semantic fallbacks.
    """
    username = str(getattr(bot.get_me(), "username", "") or "").lower()
    if not re.fullmatch(r"[a-z0-9_]{5,32}", username):
        raise ValueError("Unexpected bot username")
    pack = f"{PACK_NAME_PREFIX}_by_{username}"
    try:
        return validate_pack(bot.get_sticker_set(pack))
    except Exception as exc:
        # Only a definitive missing-set error allows creation.
        if getattr(exc, "error_code", None) != 400 or "STICKERSET_INVALID" not in str(getattr(exc, "description", "" )).upper():
            raise
    if not owner_id or not str(owner_id).isdigit() or not getattr(bot, "token", ""):
        raise ValueError("Sticker owner or credential unavailable")
    files, metadata = {}, []
    with zipfile.ZipFile(ASSET_ZIP) as archive:
        for i, (key, (_, symbol, _)) in enumerate(PACK_SPECS.items()):
            raw = archive.read(key + ".webm")
            if not 0 < len(raw) <= 256 * 1024 or raw[:4] != b"\x1a\x45\xdf\xa3":
                raise ValueError("Invalid service animation asset")
            field = f"emoji{i}"
            files[field] = (field + ".webm", raw, "video/webm")
            metadata.append({"sticker": "attach://" + field, "format": "video", "emoji_list": [symbol]})
    # Only Telegram's official Bot API, no user or payment records.
    try:
        response = http_post(
            f"https://api.telegram.org/bot{bot.token}/createNewStickerSet",
            data={"user_id": str(owner_id), "name": pack, "title": "SmartService · Service Icons",
                  "sticker_type": "custom_emoji", "stickers": json.dumps(metadata, ensure_ascii=False)},
            files=files, timeout=60,
        )
        if not response.json().get("ok"):
            raise RuntimeError("Telegram declined service sticker pack")
    except Exception:
        # Avoid exposing the bot token in requests exception URLs.
        raise RuntimeError("Service sticker pack upload failed") from None
    return validate_pack(bot.get_sticker_set(pack))
