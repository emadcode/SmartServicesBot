"""Read-only owner documentation. No private content or credentials in public source."""
import json
import requests

_REPO_API = "https://api.github.com/repos/emadcode/SmartServicesBot-Data"
_REFERENCE_API = _REPO_API + "/contents/architecture/OWNER_REFERENCE.json?ref=main"
_MAX_BYTES = 128 * 1024


def _read_json(get, url, token, accept):
    headers = {"Authorization": "Bearer " + token, "Accept": accept,
               "X-GitHub-Api-Version": "2022-11-28"}
    with get(url, headers=headers, timeout=(3, 8), allow_redirects=False, stream=True) as response:
        if response.status_code != 200:
            raise ValueError("reference_unavailable")
        raw = bytearray()
        for chunk in response.iter_content(chunk_size=8192):
            raw.extend(chunk)
            if len(raw) > _MAX_BYTES:
                raise ValueError("reference_too_large")
    return json.loads(raw.decode("utf-8"))


def load_owner_reference(token, get=None):
    """Only a fixed private file; no user-controlled URLs, path, ref or query."""
    if not token:
        raise ValueError("reference_unavailable")
    get = get or requests.get
    meta = _read_json(get, _REPO_API, token, "application/vnd.github+json")
    if not isinstance(meta, dict) or meta.get("private") is not True or meta.get("has_pages") is not False:
        raise ValueError("reference_not_private")
    doc = _read_json(get, _REFERENCE_API, token, "application/vnd.github.raw+json")
    if not isinstance(doc, dict) or doc.get("schema") != 1:
        raise ValueError("invalid_reference")
    def text(v, limit):
        if not isinstance(v, str) or not v.strip() or len(v) > limit:
            raise ValueError("invalid_reference")
        return v
    sections = doc.get("sections")
    if not isinstance(sections, list) or not 1 <= len(sections) <= 32:
        raise ValueError("invalid_reference")
    cleaned = []
    for section in sections:
        if not isinstance(section, dict):
            raise ValueError("invalid_reference")
        items = section.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= 30:
            raise ValueError("invalid_reference")
        cleaned.append({"title": text(section.get("title"), 160),
                        "items": [text(item, 2000) for item in items]})
    return {"title": text(doc.get("title"), 200), "updated_at": text(doc.get("updated_at"), 40),
            "source_note": text(doc.get("source_note"), 600), "sections": cleaned}
