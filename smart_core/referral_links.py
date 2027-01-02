"""Signed referral links. Rotation changes the displayed link, not earned referrals."""
import hashlib
import hmac
import re
import secrets

_UID = re.compile(r"[1-9][0-9]{0,19}")
_NONCE = re.compile(r"[0-9a-f]{12}")
_PAYLOAD = re.compile(r"ref_([1-9][0-9]{0,19})(?:_([0-9a-f]{12})_([0-9a-f]{24}))?")
_BOT_NAME = re.compile(r"[A-Za-z0-9_]{5,32}")


def _mac(secret, purpose, body):
    key = hmac.new(str(secret).encode(), b"smartservices-referral-v1", hashlib.sha256).digest()
    return hmac.new(key, (purpose + ":" + body).encode(), hashlib.sha256).hexdigest()


def referral_payload_owner(payload):
    match = _PAYLOAD.fullmatch(str(payload or ""))
    return match.group(1) if match else ""


def resolve_referrer(payload, secret):
    """Verify new links; keep pre-existing numeric links working for past shares."""
    match = _PAYLOAD.fullmatch(str(payload or ""))
    if not match:
        return ""
    uid, nonce, tag = match.groups()
    if nonce is None:
        return uid
    if not secret:
        return ""
    expected = _mac(secret, "link", uid + "_" + nonce)[:24]
    return uid if hmac.compare_digest(tag, expected) else ""


def new_referral_nonce(previous=""):
    nonce = secrets.token_hex(6)
    while nonce == previous:
        nonce = secrets.token_hex(6)
    return nonce


def referral_link(bot_name, user_id, *, secret=None, nonce=None):
    name = str(bot_name or "").strip().lstrip("@")
    uid = str(user_id)
    if not _BOT_NAME.fullmatch(name) or not _UID.fullmatch(uid):
        return ""
    code = "ref_" + uid
    if secret:
        # Before a customer's first rotation, derive a stable personalized nonce.
        # No database write is needed merely to view the profile or website.
        chosen = str(nonce or "")
        if not _NONCE.fullmatch(chosen):
            chosen = _mac(secret, "initial", uid)[:12]
        body = uid + "_" + chosen
        code = "ref_" + body + "_" + _mac(secret, "link", body)[:24]
    return f"https://t.me/{name}?start={code}"


def referral_url_owner(url):
    match = re.fullmatch(r"https://t\.me/[A-Za-z0-9_]{5,32}\?start=(ref_[A-Za-z0-9_-]+)", str(url or ""))
    return referral_payload_owner(match.group(1)) if match else ""
