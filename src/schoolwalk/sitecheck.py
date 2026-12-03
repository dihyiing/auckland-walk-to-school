"""Aerial clips of the top crossing hotspots, for a desk check of what is on the ground.

Usage:
  uv run python -m schoolwalk.sitecheck [N]   # writes data/interim/sitecheck/NN_<road>.jpg

Imagery: Auckland Council's public aerial basemap (2024-25 urban, about 7 cm), keyless; the
same imagery is LINZ layer 121752, CC BY 4.0.
Clips stay in data/ (not published). Each clip is CLIP_M square, centred on the crossing
point; the red ring marks the 30 m search radius used for crashes and AT assets.
"""

from __future__ import annotations

import re
import sys
from io import BytesIO

import geopandas as gpd
import pandas as pd
from PIL import Image, ImageDraw

from .fetch import session
from .paths import INTERIM, OUTPUTS

AERIAL = "https://mapspublic.aklc.govt.nz/arcgis/rest/services/Basemap/AerialBasemap/MapServer/export"
CLIP_M = 90
PX = 900


def run(n: int = 40) -> None:
    h = pd.read_csv(OUTPUTS / "route_unprotected_crossings.csv").head(n)
    pts = gpd.GeoSeries(gpd.points_from_xy(h.lon, h.lat), crs=4326).to_crs(2193)
    out = INTERIM / "sitecheck"
    out.mkdir(parents=True, exist_ok=True)
    for i, (row, p) in enumerate(zip(h.itertuples(), pts), 1):
        half = CLIP_M / 2
        bbox = f"{p.x - half},{p.y - half},{p.x + half},{p.y + half}"
        r = session.get(AERIAL, params={"bbox": bbox, "bboxSR": 2193, "imageSR": 2193, "size": f"{PX},{PX}",
                                        "format": "jpg", "f": "image"}, timeout=120)
        if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image"):
            print(f"  {i}: no image ({r.status_code})")
            continue
        im = Image.open(BytesIO(r.content)).convert("RGB")
        d = ImageDraw.Draw(im)
        c, k = PX / 2, PX / CLIP_M  # pixels per metre
        d.ellipse([c - 30 * k, c - 30 * k, c + 30 * k, c + 30 * k], outline=(255, 0, 0), width=2)
        d.ellipse([c - 4, c - 4, c + 4, c + 4], outline=(255, 0, 0), width=2)
        slug = re.sub(r"[^A-Za-z0-9]+", "-", str(row.busy_road))[:30].strip("-")
        im.save(out / f"{i:02d}_{slug}.jpg", quality=85)
    print(f"wrote clips to {out}")


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else 40)
