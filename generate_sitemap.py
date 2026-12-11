"""Generate docs/sitemap.xml from the live SmartServicesBot store catalog."""

from datetime import datetime, timezone
import json
import os
from urllib.parse import quote
import urllib.request
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.abspath(__file__))
DOCS_DIR = os.path.join(ROOT, "docs")
SITEMAP_OUT = os.path.join(DOCS_DIR, "sitemap.xml")
SITE_ORIGIN = "https://smartservicesbot.pages.dev"
DEFAULT_STORE_API = f"{SITE_ORIGIN}/api/public/store"


def fetch_live_services(store_url: str = "") -> list:
    url = (store_url or os.environ.get("STORE_API_URL") or DEFAULT_STORE_API).strip()
    if not url.endswith("/api/public/store"):
        url = url.rstrip("/") + "/api/public/store"
    req = urllib.request.Request(url, headers={"User-Agent": "SmartServicesBot-SitemapGen/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    services = payload.get("services") if isinstance(payload, dict) else payload
    if not isinstance(services, list) or not services:
        raise RuntimeError(f"Live catalog returned zero services from {url}")
    return services


def build_url_block(loc: str, ar_href: str, en_href: str, lastmod: str, changefreq: str, priority: str) -> str:
    return (
        "  <url>\n"
        f"    <loc>{escape(loc)}</loc>\n"
        f"    <lastmod>{escape(lastmod)}</lastmod>\n"
        f"    <changefreq>{escape(changefreq)}</changefreq>\n"
        f"    <priority>{escape(priority)}</priority>\n"
        f'    <xhtml:link rel="alternate" hreflang="ar" href="{escape(ar_href)}" />\n'
        f'    <xhtml:link rel="alternate" hreflang="en" href="{escape(en_href)}" />\n'
        f'    <xhtml:link rel="alternate" hreflang="x-default" href="{escape(ar_href)}" />\n'
        "  </url>"
    )


def generate_sitemap(store_url: str = "", out_path: str = SITEMAP_OUT) -> tuple[int, str]:
    services = fetch_live_services(store_url)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    blocks = [
        build_url_block(f"{SITE_ORIGIN}/", f"{SITE_ORIGIN}/", f"{SITE_ORIGIN}/?lang=en", today, "daily", "1.0"),
        build_url_block(f"{SITE_ORIGIN}/?lang=en", f"{SITE_ORIGIN}/", f"{SITE_ORIGIN}/?lang=en", today, "daily", "0.9"),
    ]
    seen_ids = set()
    for srv in services:
        if not isinstance(srv, dict):
            continue
        sid = str(srv.get("id") or "").strip()
        if not sid or sid in seen_ids:
            continue
        seen_ids.add(sid)
        prod_ar = f"{SITE_ORIGIN}/p/{quote(sid, safe='')}"
        prod_en = f"{prod_ar}?lang=en"
        blocks.append(build_url_block(prod_ar, prod_ar, prod_en, today, "daily", "0.8"))

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
        '        xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
        + "\n".join(blocks)
        + "\n</urlset>\n"
    )
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(xml)
    return len(blocks), out_path


if __name__ == "__main__":
    count, path = generate_sitemap()
    print(f"Generated {count} URLs -> {path}")
