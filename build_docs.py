"""Safe static catalog sync utility for SmartServicesBot GitHub Pages."""
import json
import os
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
DOCS_DIR = os.path.join(ROOT, "docs")
PRODUCTS_OUT = os.path.join(DOCS_DIR, "products.json")
DEFAULT_PRODUCTS = os.path.join(ROOT, "default_products.json")


def sync_products_snapshot(api_url=""):
    services = []
    api_url = (api_url or os.environ.get("STORE_API_URL") or "").strip().rstrip("/")
    if api_url:
        try:
            with urllib.request.urlopen(f"{api_url}/api/public/store", timeout=15) as r:
                payload = json.loads(r.read().decode("utf-8"))
                services = payload.get("services") or []
        except Exception as exc:
            print(f"[WARN] Could not fetch {api_url}: {exc}")

    if not services and os.path.isfile(DEFAULT_PRODUCTS):
        with open(DEFAULT_PRODUCTS, "r", encoding="utf-8") as f:
            data = json.load(f)
            services = data if isinstance(data, list) else data.get("services", [])

    if services:
        with open(PRODUCTS_OUT, "w", encoding="utf-8") as f:
            json.dump(services, f, ensure_ascii=False, indent=2)

    for required in ("index.html", "admin.html", "sync.js"):
        path = os.path.join(DOCS_DIR, required)
        if not os.path.isfile(path):
            raise FileNotFoundError(f"Missing required docs asset: {path}")

    print(f"Synced {len(services)} products -> {PRODUCTS_OUT} (docs/index.html & admin.html preserved)")
    try:
        from generate_sitemap import generate_sitemap
        sm_count, sm_path = generate_sitemap(api_url)
        print(f"Generated {sm_count} sitemap URLs -> {sm_path}")
    except Exception as exc:
        print(f"[WARN] Could not regenerate sitemap.xml: {exc}")


if __name__ == "__main__":
    sync_products_snapshot()
