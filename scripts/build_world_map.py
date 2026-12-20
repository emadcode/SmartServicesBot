"""Render the public-domain Natural Earth land polygons as a compact SVG."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
data = json.loads((ROOT / "ui/world-land.geojson").read_text(encoding="utf-8"))
paths = []
for feature in data["features"]:
    geometry = feature["geometry"]
    polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    for polygon in polygons:
        ring = polygon[0]
        if all(point[1] < -60 for point in ring):
            continue
        points = [(round((lon + 180) * 2, 1), round((85 - max(-65, lat)) * 2, 1)) for lon, lat, *_ in ring]
        if len(points) < 3:
            continue
        paths.append("M" + " ".join(f"{x},{y}" for x, y in points) + "Z")
svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 300">'
       '<title>World land outlines, Natural Earth public domain</title>'
       '<g fill="#263759" stroke="#405476" stroke-width=".65" stroke-linejoin="round">' +
       "".join(f'<path d="{path}"/>' for path in paths) + '</g></svg>')
(ROOT / "docs/world-map.svg").write_text(svg, encoding="utf-8")
