"""Fail the release review for new advisories in the pinned production stack.

The only temporary exception is the upstream unresolved ImageMath advisory,
which does not match our raster decode/resize operations. Recheck by Jan 15.
No installed code is executed during this scan.
"""
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "requirements-production.txt"
packages = []
for line in LOCK.read_text().splitlines():
    match = re.fullmatch(r"([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+-]+)", line.strip())
    if match:
        packages.append(match.groups())
    elif line.strip() and not line.startswith("#"):
        raise SystemExit("Invalid production dependency pin")
if not packages:
    raise SystemExit("Missing production dependency pins")
body = {"queries": [{"package": {"ecosystem": "PyPI", "name": name}, "version": version}
                    for name, version in packages]}
req = urllib.request.Request("https://api.osv.dev/v1/querybatch", data=json.dumps(body).encode(),
    headers={"Content-Type":"application/json","User-Agent":"SmartServicesBot-security-review"})
with urllib.request.urlopen(req, timeout=30) as resp:
    results = json.load(resp).get("results", [])
if len(results) != len(packages):
    raise SystemExit("Incomplete dependency advisory report")
failures = []
for (name, version), result in zip(packages, results):
    for advisory in result.get("vulns", []):
        aid = advisory["id"]
        if name.lower() == "pillow" and version == "13.0.0" and aid == "GHSA-rr9w-vmjp-9cg9" and datetime.now(timezone.utc).date() <= date(2027, 1, 15):
            # Pillow's ImageMath operation is not used in application code.
            app = [ROOT / "bot.py", *list((ROOT / "smart_core").glob("*.py"))]
            if not any("ImageMath" in p.read_text() for p in app):
                print("Temporary upstream exception: pillow", version, aid)
                continue
        failures.append((name, version, aid))
for finding in failures:
    print("Dependency advisory:", *finding)
print(f"{len(packages)} pinned packages checked; {len(failures)} non-exempt advisories")
raise SystemExit(bool(failures))
